#!/usr/bin/python3
"""Offline tests voor de runner van Ward (PKI-1171): fingerprints en veranderingen per check, de check
`hosts`, lock en status per check, en de runner met nagemaakte uitkomsten. En de check `herstarts`
(PKI-1172) met nagemaakte uitvoer van kubectl, en de check `certificaten` (PKI-1156) met nagemaakte
uitvoer van kubectl en openssl, en de drempels per PVC (PKI-1173), en de check `bareos`
(PKI-1182) met nagemaakte uitvoer van bconsole, en de check `certificaten-publiek` (PKI-1181) met
nagemaakte ingresses en verbindingen. Zonder SSH en zonder model.

    /usr/bin/python3 -I ~/vault/scripts/ward/test_ward.py
"""
import io
import json
import os
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nagaan  # noqa: E402
import ward_runner  # noqa: E402
from checks import bareos, certificaten, herstarts, hosts, pvc, schijf  # noqa: E402
from checks import certificaten_publiek as publiek  # noqa: E402

os.environ['TZ'] = 'Europe/Amsterdam'  # de fingerprints van herstarts hebben de lokale tijd
time.tzset()

RUNNER = Path(__file__).resolve().parent / 'ward_runner.py'

SCHIJF_WARN = ('warn', '75% of meer: 80% van / gebruikt, 9.1 GB vrij')
SCHIJF_WARN_HOGER = ('warn', '75% of meer: 83% van / gebruikt, 7.4 GB vrij')
SCHIJF_ALARM = ('alarm', '90% of meer: 92% van / gebruikt, 3.0 GB vrij')
PVC_WARN = ('warn', '80% of meer: prd-1/data-nexus | prd-1/data-nexus 85% (20.7 GB vrij)')
PVC_WARN_HOGER = ('warn', '80% of meer: prd-1/data-nexus | prd-1/data-nexus 87% (17.9 GB vrij)')
PVC_TWEE = ('warn', '80% of meer: prd-1/data-nexus; 80% of meer: prd-1/db | '
                    'prd-1/data-nexus 85% (20.7 GB vrij); prd-1/db 81% (1.9 GB vrij)')


class Fingerprint(unittest.TestCase):
    def test_ok_alleen_de_uitkomst(self):
        self.assertEqual(ward_runner.fingerprint('schijf', 'ok', '41% van / gebruikt'), ('ok', ''))

    def test_onbereikbaar_zonder_foutmelding(self):
        for naam in ('cpu', 'schijf', 'pvc'):
            self.assertEqual(ward_runner.fingerprint(naam, 'warn', 'onbereikbaar: Connection timed out'),
                             ('warn', 'onbereikbaar'))

    def test_schijf_alleen_de_band(self):
        self.assertEqual(ward_runner.fingerprint('schijf', *SCHIJF_WARN), ('warn', '75% of meer'))
        self.assertEqual(schijf.fingerprint('uitvoer van df niet te lezen (exit 1): x'),
                         'uitvoer van df niet te lezen (exit 1): x')

    def test_pvc_het_deel_voor_de_scheiding(self):
        self.assertEqual(ward_runner.fingerprint('pvc', *PVC_WARN), ('warn', '80% of meer: prd-1/data-nexus'))
        self.assertEqual(pvc.fingerprint('naam onbekend: pvc-1 | pvc-1 staat niet in kubectl get pv'),
                         'naam onbekend: pvc-1')

    def test_zonder_fingerprint_de_hele_reden(self):
        self.assertEqual(ward_runner.fingerprint('cpu', 'warn', 'ander CPU-model: X, verwacht Y'),
                         ('warn', 'ander CPU-model: X, verwacht Y'))


class Veranderingen(unittest.TestCase):
    """Hetzelfde gedrag als voor PKI-1171, nu per check."""

    def test_zelfde_band_is_geen_verandering(self):
        self.assertEqual(ward_runner.veranderingen('schijf', {'a': list(SCHIJF_WARN)}, {'a': SCHIJF_WARN_HOGER}), {})
        self.assertEqual(ward_runner.veranderingen('pvc', {'a': list(PVC_WARN)}, {'a': PVC_WARN_HOGER}), {})

    def test_andere_band_of_bevinding_is_een_verandering(self):
        self.assertEqual(ward_runner.veranderingen('schijf', {'a': list(SCHIJF_WARN)}, {'a': SCHIJF_ALARM}),
                         {'a': [list(SCHIJF_WARN), list(SCHIJF_ALARM)]})
        self.assertIn('a', ward_runner.veranderingen('pvc', {'a': list(PVC_WARN)}, {'a': PVC_TWEE}))

    def test_herstel_naar_ok(self):
        self.assertEqual(ward_runner.veranderingen('schijf', {'a': list(SCHIJF_ALARM)}, {'a': ('ok', '41%')}),
                         {'a': [list(SCHIJF_ALARM), ['ok', '41%']]})

    def test_nieuw_subject_telt_als_vorige_ok(self):
        self.assertEqual(ward_runner.veranderingen('cpu', {}, {'a': ('ok', 'x'), 'b': ('warn', 'onbereikbaar: y')}),
                         {'b': [['ok', ''], ['warn', 'onbereikbaar: y']]})

    def test_verdwenen_subject_telt_als_nu_ok(self):
        self.assertEqual(ward_runner.veranderingen('hosts', {'a': ['warn', 'nieuwe host, niet in de referentie']}, {}),
                         {'a': [['warn', 'nieuwe host, niet in de referentie'], ['ok', '']]})

    def test_onbereikbaar_met_andere_foutmelding_is_geen_verandering(self):
        self.assertEqual(ward_runner.veranderingen('cpu', {'a': ['warn', 'onbereikbaar: timeout']},
                                                   {'a': ('warn', 'onbereikbaar: refused')}), {})


class Prompt(unittest.TestCase):
    """De echte prompt.md: een losse `$` erin laat elke sessie met Ward crashen (moet `$$` zijn)."""

    def test_sjabloon_invullen_voor_elke_check(self):
        moment = datetime(2026, 12, 15, 11, 7, tzinfo=timezone.utc)
        for naam in ward_runner.PER_NAAM:
            for test in (False, True):
                with self.subTest(naam=naam, test=test):
                    tekst = ward_runner.prompt(naam, {'a': ('warn', 'kapot')}, {'a': (['ok', ''], ['warn', 'kapot'])},
                                               ward_runner.MELDINGEN / 'x.md', moment, test)
                    self.assertIn('--dry-run --alleen %s`' % naam, tekst)
                    self.assertIn('`N=...; $N`', tekst)


class Hosts(unittest.TestCase):
    def test_nieuw_en_ontbrekend(self):
        self.assertEqual(hosts.check(['a', 'c'], ['a', 'b']), {
            'a': ('ok', 'in de referentie'), 'c': ('warn', 'nieuwe host, niet in de referentie'),
            'b': ('warn', 'ontbreekt in %s' % hosts.ssh.SSH_CONFIG)})


class SshLock(unittest.TestCase):
    """Twee checks die tegelijk draaien, gaan om de beurt over SSH (PKI-1171: tegelijk waren het te veel
    verbindingen voor de HAProxy-hosts)."""

    def test_om_de_beurt(self):
        import threading
        import time
        import ssh
        bezig, max_bezig, slot = [0], [0], threading.Lock()

        def uitvoeren(host, commando):
            with slot:
                bezig[0] += 1
                max_bezig[0] = max(max_bezig[0], bezig[0])
            time.sleep(0.05)
            with slot:
                bezig[0] -= 1
            return 0, 'ok', ''

        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(ssh, 'SSH_LOCK', Path(tmp) / 'ssh.lock'), \
                mock.patch.object(ssh, 'uitvoeren', uitvoeren), \
                mock.patch.object(ssh, 'sleutels_laden'):
            checks = [threading.Thread(target=ssh.op_alle, args=(['a', 'b', 'c'], 'x')) for _ in range(2)]
            for t in checks:
                t.start()
            for t in checks:
                t.join()
        self.assertEqual(max_bezig[0], 3, 'binnen een check alle hosts tegelijk, nooit twee checks samen')


class SleutelsLaden(unittest.TestCase):
    ssh = hosts.ssh
    """Sleutels uit de keychain in de agent vóór SSH (2026-12-19), met nagemaakte ssh-add en ssh-keygen."""
    CONFIG = 'Host a\n  IdentityFile ~/.ssh/a\nHost b\n  IdentityFile ~/.ssh/b\nHost *\n  UseKeychain yes\n'

    def laden(self, agent, na_laden):
        """`agent` zijn de vingerafdrukken vóór, `na_laden` die na `ssh-add --apple-load-keychain`."""
        aanroepen = []

        def run(cmd, **kwargs):
            aanroepen.append(cmd[1:])
            if cmd[0] == hosts.ssh.SSH_KEYGEN:
                return SimpleNamespace(returncode=0, stdout='256 SHA256:%s x (ED25519)\n' % Path(cmd[2]).stem,
                                       stderr='')
            if cmd[1] == '--apple-load-keychain':
                agent[:] = na_laden
                return SimpleNamespace(returncode=0, stdout='', stderr='')
            if not agent:
                return SimpleNamespace(returncode=1, stdout='The agent has no identities.\n', stderr='')
            return SimpleNamespace(returncode=0, stdout=''.join('256 SHA256:%s x (ED25519)\n' % v for v in agent),
                                   stderr='')

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(hosts.ssh.subprocess, 'run', side_effect=run):
            config = Path(tmp) / 'config'
            config.write_text(self.CONFIG)
            hosts.ssh.sleutels_laden(config)
        return [a for a in aanroepen if a == ['--apple-load-keychain']]

    def test_al_in_de_agent_laadt_niets(self):
        self.assertEqual(self.laden(['a', 'b'], []), [])

    def test_lege_agent_laadt_uit_de_keychain(self):
        self.assertEqual(self.laden([], ['a', 'b']), [['--apple-load-keychain']])

    def test_niet_te_laden_is_een_fout(self):
        with self.assertRaisesRegex(RuntimeError, 'niet uit de keychain te laden: .*/b'):
            self.laden(['a'], ['a'])

    def test_geen_agent_is_een_fout(self):
        with mock.patch.object(hosts.ssh.subprocess, 'run',
                               return_value=SimpleNamespace(returncode=2, stdout='', stderr='no agent')), \
                self.assertRaisesRegex(RuntimeError, 'geen ssh-agent'):
            hosts.ssh.in_agent()


class PerCheck(unittest.TestCase):
    """Lock, status en run-notitie per check, en twee checks die elkaar niet raken."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        for naam, waarde in (('LOCKS', self.tmp / 'locks'), ('RUNS', self.tmp / 'runs'),
                             ('MELDINGEN', self.tmp / 'meldingen'), ('LOGS', self.tmp / 'logs'), ('METINGEN', self.tmp)):
            patcher = mock.patch.object(ward_runner, naam, waarde)
            patcher.start()
            self.addCleanup(patcher.stop)
        for naam in ('melden',):
            patcher = mock.patch.object(ward_runner.agentruns, naam)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = mock.patch.object(ward_runner.subprocess, 'run')  # geen build_index.py
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_lock_per_check(self):
        cpu = ward_runner.lock_nemen('cpu')
        self.assertIsNotNone(cpu)
        schijf_lock = ward_runner.lock_nemen('schijf')
        self.assertIsNotNone(schijf_lock, 'een andere check mag tegelijk draaien')
        self.assertIsNone(ward_runner.lock_nemen('cpu'), 'dezelfde check niet twee keer')
        cpu.close()
        weer = ward_runner.lock_nemen('cpu')
        self.assertIsNotNone(weer)
        weer.close()
        schijf_lock.close()

    def args(self, **extra):
        return SimpleNamespace(**dict({'dry_run': False, 'referentie': ward_runner.REFERENTIE, 'model': 'x'}, **extra))

    def verwerken(self, naam, nagemaakt, ward=(True, '~/melding', {'model': 'x', 'log': 'l', 'notitie': 'n'})):
        with mock.patch.object(ward_runner, 'ward_starten', return_value=ward) as starten, \
                redirect_stdout(io.StringIO()):
            code = ward_runner.check_verwerken(naam, self.args(), nagemaakt, self.tmp / 'status')
        return code, starten

    def test_status_en_run_notitie_per_check(self):
        nagemaakt = {'cpu': {'a': ['ok', 'Cascadelake']}, 'schijf': {'a': list(SCHIJF_WARN)}}
        code, starten = self.verwerken('schijf', nagemaakt)
        self.assertEqual(code, 1)
        self.assertEqual(starten.call_args.args[0], 'schijf')
        self.assertEqual(starten.call_args.args[2], {'a': [['ok', ''], list(SCHIJF_WARN)]})
        self.assertFalse((self.tmp / 'status/cpu.json').exists(), 'schijf raakt de status van cpu niet')
        self.assertEqual(json.loads((self.tmp / 'status/schijf.json').read_text())['uitkomsten'],
                         {'a': list(SCHIJF_WARN)})
        fm, _ = ward_runner.agentruns.notitie_lezen(self.tmp / 'runs/ward-schijf.md')
        self.assertEqual((fm['status'], fm['aandacht']), ('done', ['a: warn, 75% of meer']))
        self.assertFalse((self.tmp / 'runs/ward-cpu.md').exists())

        code, starten = self.verwerken('cpu', nagemaakt)
        self.assertEqual(code, 0)
        starten.assert_not_called()
        self.assertTrue((self.tmp / 'status/cpu.json').exists())

        # Dezelfde band bij de volgende run: geen sessie.
        code, starten = self.verwerken('schijf', dict(nagemaakt, schijf={'a': list(SCHIJF_WARN_HOGER)}))
        starten.assert_not_called()

    def test_mislukte_sessie_laat_de_status_staan(self):
        nagemaakt = {'cpu': {'a': ['alarm', 'avx512vbmi aanwezig']}}
        code, _ = self.verwerken('cpu', nagemaakt, ward=(False, 'geen mail verstuurd', {'model': 'x', 'log': 'l',
                                                                                         'notitie': 'n'}))
        self.assertEqual(code, 2)
        self.assertFalse((self.tmp / 'status/cpu.json').exists())
        fm, _ = ward_runner.agentruns.notitie_lezen(self.tmp / 'runs/ward-cpu.md')
        self.assertEqual(fm['status'], 'failed')
        self.assertEqual(fm['resume'], 'launchctl kickstart gui/$(id -u)/nl.crimsoncricket.ward-cpu')

    def test_fout_in_een_check_wordt_failed(self):
        with mock.patch.object(ward_runner, 'draaien', side_effect=RuntimeError('kapot')), \
                redirect_stdout(io.StringIO()), mock.patch('sys.stderr', io.StringIO()):
            code = ward_runner.check_verwerken('pvc', self.args(), None, self.tmp / 'status')
        self.assertEqual(code, ward_runner.FOUT)
        fm, _ = ward_runner.agentruns.notitie_lezen(self.tmp / 'runs/ward-pvc.md')
        self.assertEqual((fm['status'], fm['reason']), ('failed', 'RuntimeError: kapot'))

    def run_lezen(self, naam):
        return ward_runner.agentruns.notitie_lezen(self.tmp / ('runs/ward-%s.md' % naam))[0]

    def op_status(self, naam, status):
        path = self.tmp / ('runs/ward-%s.md' % naam)
        fm, tekst = ward_runner.agentruns.notitie_lezen(path)
        ward_runner.agentruns.notitie_schrijven(path, dict(fm, status=status), tekst)

    def schijf(self, **uitkomsten):
        self.verwerken('schijf', {'schijf': {s: list(v) for s, v in uitkomsten.items()}})
        return self.run_lezen('schijf')

    def test_afgehandeld_blijft_zonder_nieuw_punt(self):
        self.assertEqual(self.schijf(a=SCHIJF_WARN, b=SCHIJF_WARN)['status'], 'done')
        self.op_status('schijf', 'resolved')
        for _ in range(2):
            self.assertEqual(self.schijf(a=SCHIJF_WARN_HOGER, b=SCHIJF_WARN)['status'], 'resolved')
        fm = self.schijf(a=SCHIJF_WARN, b=('ok', '41%'))
        self.assertEqual((fm['status'], fm['aandacht']), ('resolved', ['a: warn, 75% of meer']))
        # b is hersteld en dus niet meer afgehandeld: komt hij terug, dan is hij nieuw.
        self.assertEqual(self.schijf(a=SCHIJF_WARN, b=SCHIJF_WARN)['status'], 'done')

    def test_nieuw_punt_of_alles_ok_is_weer_done(self):
        for daarna in ({'a': SCHIJF_WARN, 'b': SCHIJF_WARN}, {'a': SCHIJF_ALARM}, {'a': ('ok', '41%')}):
            with self.subTest(daarna=daarna):
                self.schijf(a=SCHIJF_WARN)
                self.op_status('schijf', 'resolved')
                fm = self.schijf(**daarna)
                self.assertEqual(fm['status'], 'done')
                self.assertNotIn('afgehandeld', fm)

    def test_afgehandeld_overleeft_een_mislukte_run(self):
        self.schijf(a=SCHIJF_WARN)
        self.op_status('schijf', 'resolved')
        with mock.patch.object(ward_runner, 'draaien', side_effect=RuntimeError('kapot')), \
                redirect_stdout(io.StringIO()), mock.patch('sys.stderr', io.StringIO()):
            ward_runner.check_verwerken('schijf', self.args(), None, self.tmp / 'status')
        self.assertEqual(self.run_lezen('schijf')['status'], 'failed', 'een fout blijft zichtbaar')
        self.assertEqual(self.schijf(a=SCHIJF_WARN)['status'], 'resolved')

    def test_terugzetten_op_done_maakt_het_ongedaan(self):
        self.schijf(a=SCHIJF_WARN)
        self.op_status('schijf', 'resolved')
        self.schijf(a=SCHIJF_WARN)
        self.op_status('schijf', 'done')
        self.assertEqual(self.schijf(a=SCHIJF_WARN)['status'], 'done')

    def test_tweede_run_van_dezelfde_check_stopt(self):
        lock = ward_runner.lock_nemen('cpu')
        try:
            code, starten = self.verwerken('cpu', {'cpu': {'a': ['alarm', 'x']}})
        finally:
            lock.close()
        self.assertIsNone(code)
        starten.assert_not_called()

    def test_onleesbare_status_is_een_fout(self):
        path = self.tmp / 'status/cpu.json'
        path.parent.mkdir(parents=True)
        path.write_text('{kapot')
        with self.assertRaises(ValueError):
            ward_runner.status_lezen(path)
        self.assertEqual(ward_runner.status_lezen(self.tmp / 'status/schijf.json'), {})

    def test_melding_heeft_de_check_in_de_naam(self):
        eerste, _ = ward_runner.nieuwe_notitie('2026-12-07', 'cpu')
        self.assertEqual(eerste.name, 'ward-2026-12-07-cpu.md')
        eerste.parent.mkdir(parents=True, exist_ok=True)
        eerste.write_text('x')
        self.assertEqual(ward_runner.nieuwe_notitie('2026-12-07', 'cpu')[0].name, 'ward-2026-12-07-cpu-2.md')
        self.assertEqual(ward_runner.nieuwe_notitie('2026-12-07', 'schijf')[0].name, 'ward-2026-12-07-schijf.md')


# --- herstarts (PKI-1172) --------------------------------------------------------------------------

T0 = datetime(2026, 12, 7, 9, 0, tzinfo=timezone.utc)  # 10:00 in Amsterdam
HERSTARTS_REF = {'cluster': 'pompkracht-prd', 'server': 'srv', 'golf': {'workloads': 3, 'minuten': 5},
                 'bekend': {'kube-system/occm/occm/Error/1': {
                     'reden': 'leader election na API-hapering', 'log': 'leader ?election lost|failed to renew lease',
                     'max': 2, 'periode': '7d'}}}
LEADER = 'E1201 05:19:21.369015 1 leaderelection.go:297] failed to renew lease kube-system/occm: context deadline exceeded'
OCCM = 'kube-system/occm/occm/Error/1'
IAM_OOM = 'prd-1/iam/iam/OOMKilled/137'


def kubectl_tijd(moment):
    return moment.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def pod(ns, naam, uid, eigenaar, containers, labels=None):
    """Een pod zoals in `kubectl get pods -o json`. `containers`: [(naam, herstarts, (reden, exit, moment)
    of None)]. `eigenaar`: (kind, naam) of None."""
    return {'metadata': {'namespace': ns, 'name': naam, 'uid': uid, 'labels': labels or {},
                         'creationTimestamp': '2026-09-01T00:00:00Z',
                         'ownerReferences': [{'kind': eigenaar[0], 'name': eigenaar[1], 'controller': True}]
                         if eigenaar else []},
            'spec': {'containers': [{'name': c[0], 'resources': {'limits': {'memory': '512Mi'}}} for c in containers]},
            'status': {'containerStatuses': [
                dict({'name': c[0], 'restartCount': c[1]},
                     lastState={'terminated': {'reason': c[2][0], 'exitCode': c[2][1],
                                               'finishedAt': kubectl_tijd(c[2][2])}} if c[2] else {})
                for c in containers]}}


def iam(herstarts=0, laatste=None, uid='u-iam', naam='iam-5f7d-abcde'):
    return pod('prd-1', naam, uid, ('ReplicaSet', 'iam-5f7d'), [('iam', herstarts, laatste)],
               {'pod-template-hash': '5f7d'})


def occm(herstarts=0, laatste=None):
    return pod('kube-system', 'occm-x1', 'u-occm', ('DaemonSet', 'occm'), [('occm', herstarts, laatste)])


def operator(naam, herstarts=0, laatste=None):
    return pod('kube-system', '%s-0' % naam, 'u-%s' % naam, ('StatefulSet', naam), [(naam, herstarts, laatste)])


class Herstarts(unittest.TestCase):
    """De check `herstarts` zonder SSH: elke run de nagemaakte pods van dat moment."""

    def run_check(self, pods, vorige, nu, returncode=0, ref=None, vorige_logs=None):
        """`vorige_logs`: (returncode, stdout) van `kubectl logs --previous`, standaard met leader election."""
        self.commando_s = []

        def op_alle(hosts, commando):
            self.commando_s.append(commando)
            if 'get pods' in commando:
                return {'srv': (returncode, json.dumps({'items': pods}), 'ssh: connect timed out' if returncode else '')}
            code, stdout = vorige_logs or (0, 'regel\n%s\nStopped leading\n' % LEADER)
            return {'srv': (code, stdout, 'Error from server (NotFound): pod weg' if code else '')}

        with mock.patch.object(herstarts.ssh, 'op_alle', side_effect=op_alle):
            return herstarts.check(['srv'], ref or HERSTARTS_REF, vorige, nu=nu)

    def eerste(self, pods):
        uitkomsten, geschiedenis, inventaris = self.run_check(pods, None, T0)
        self.assertIsNotNone(inventaris)
        return geschiedenis

    def fp(self, uitkomsten, subject):
        return ward_runner.fingerprint('herstarts', *uitkomsten[subject])

    def test_workload_van_de_eigenaar(self):
        self.assertEqual(herstarts.workload(iam()), 'iam')
        self.assertEqual(herstarts.workload(occm()), 'occm')
        self.assertEqual(herstarts.workload(operator('psmdb')), 'psmdb')
        job = pod('prd-1', 'backup-29421180-x', 'u', ('Job', 'backup-29421180'), [('b', 0, None)])
        self.assertEqual(herstarts.workload(job), 'backup')
        self.assertIsNone(herstarts.workload(pod('prd-1', 'los', 'u', None, [('c', 0, None)])))
        rs_zonder_hash = pod('prd-1', 'x-1', 'u', ('ReplicaSet', 'x'), [('c', 0, None)], {'pod-template-hash': 'zz'})
        self.assertIsNone(herstarts.workload(rs_zonder_hash))

    def test_eerste_run_maakt_een_inventaris_en_meldt_niets(self):
        oud = T0 - timedelta(days=6)
        uitkomsten, geschiedenis, inventaris = self.run_check(
            [iam(3, ('OOMKilled', 137, oud)), occm(51, ('Error', 1, oud)), operator('psmdb', 0)], None, T0)
        self.assertEqual(list(uitkomsten), ['pompkracht-prd'])
        self.assertEqual(uitkomsten['pompkracht-prd'][0], 'ok')
        self.assertEqual(geschiedenis['herstarts'], [])
        self.assertEqual(geschiedenis['tellers']['u-occm/occm']['herstarts'], 51)
        self.assertIn('`%s` | 51 |' % OCCM, inventaris)
        self.assertIn(IAM_OOM, inventaris.split('## OOMKilled')[1])

    def test_onbekende_herstart_meldt_altijd(self):
        g = self.eerste([iam(0)])
        t1 = T0 + timedelta(hours=1)
        uitkomsten, g, _ = self.run_check([iam(1, ('Error', 2, t1 - timedelta(minutes=10)))], g, t1)
        self.assertEqual(self.fp(uitkomsten, 'prd-1/iam/iam/Error/2'), ('warn', 'onbekend, laatste 2026-12-07 10:50'))
        t2 = t1 + timedelta(hours=1)
        volgende, g, _ = self.run_check([iam(2, ('Error', 2, t2 - timedelta(minutes=5)))], g, t2)
        self.assertIn('prd-1/iam/iam/Error/2', ward_runner.veranderingen(
            'herstarts', {s: list(v) for s, v in uitkomsten.items()}, volgende), 'elke nieuwe is een nieuwe melding')

    def test_bekende_herstart_pas_boven_het_maximum(self):
        g = self.eerste([occm(10)])
        uitkomsten = {}
        reeks = []
        for n in range(1, 5):
            nu = T0 + timedelta(hours=n)
            vorige = uitkomsten
            uitkomsten, g, _ = self.run_check([occm(10 + n, ('Error', 1, nu - timedelta(minutes=20)))], g, nu)
            reeks.append((uitkomsten, vorige))
        self.assertNotIn(OCCM, reeks[0][0], '1 van max 2')
        self.assertNotIn(OCCM, reeks[1][0], '2 van max 2')
        self.assertEqual(self.fp(reeks[2][0], OCCM), ('warn', 'boven verwacht'))
        self.assertIn('3 in 7d (verwacht hooguit 2', reeks[2][0][OCCM][1])
        self.assertIn('4 in 7d', reeks[3][0][OCCM][1])
        self.assertEqual(ward_runner.veranderingen('herstarts', {s: list(v) for s, v in reeks[2][0].items()},
                                                   reeks[3][0]), {}, 'een uur later 4 keer: geen nieuwe mail')

    def test_oom_altijd_en_elke_keer_nieuw(self):
        g = self.eerste([iam(0)])
        t1 = T0 + timedelta(minutes=30)
        uitkomsten, g, _ = self.run_check([iam(1, ('OOMKilled', 137, T0 + timedelta(minutes=14)))], g, t1)
        self.assertEqual(self.fp(uitkomsten, IAM_OOM), ('warn', 'OOMKilled 2026-12-07 10:14'))
        self.assertIn('geheugenlimiet 512Mi', uitkomsten[IAM_OOM][1])
        t2 = T0 + timedelta(hours=1, minutes=5)
        volgende, g, _ = self.run_check([iam(2, ('OOMKilled', 137, T0 + timedelta(hours=1, minutes=2)))], g, t2)
        self.assertEqual(self.fp(volgende, IAM_OOM), ('warn', 'OOMKilled 2026-12-07 11:02'))

    def test_bekende_herstart_bevestigd_door_de_log(self):
        g = self.eerste([occm(10)])
        t1 = T0 + timedelta(hours=1)
        uitkomsten, g, _ = self.run_check([occm(11, ('Error', 1, T0 + timedelta(minutes=20)))], g, t1)
        self.assertNotIn(OCCM, uitkomsten)
        self.assertIn('kubectl logs -n kube-system occm-x1 -c occm --timestamps --previous --tail=300',
                      self.commando_s[-1])
        self.assertEqual(g['herstarts'][-1]['controle'], {'bevestigd': True, 'regel': LEADER})

    def test_bekende_herstart_zonder_het_patroon_meldt(self):
        g = self.eerste([occm(10)])
        t1 = T0 + timedelta(hours=1)
        uitkomsten, g, _ = self.run_check([occm(11, ('Error', 1, T0 + timedelta(minutes=20)))], g, t1,
                                          vorige_logs=(0, 'panic: runtime error: nil pointer\n'))
        self.assertEqual(self.fp(uitkomsten, OCCM), ('warn', 'niet bevestigd, laatste 2026-12-07 10:20'))
        self.assertIn('panic: runtime error', uitkomsten[OCCM][1])

    def test_bekende_herstart_zonder_logs_meldt(self):
        g = self.eerste([occm(10)])
        uitkomsten, g, _ = self.run_check([occm(11, ('Error', 1, T0 + timedelta(minutes=20)))], g,
                                          T0 + timedelta(hours=1), vorige_logs=(1, ''))
        self.assertEqual(self.fp(uitkomsten, OCCM), ('warn', 'niet bevestigd, laatste 2026-12-07 10:20'))
        self.assertIn('logs niet op te halen (exit 1)', uitkomsten[OCCM][1])

    def test_onbekende_herstart_haalt_geen_logs_op(self):
        g = self.eerste([iam(0)])
        self.run_check([iam(1, ('Error', 2, T0 + timedelta(minutes=20)))], g, T0 + timedelta(hours=1))
        self.assertEqual([c for c in self.commando_s if 'logs' in c], [])

    def test_bekende_herstart_zonder_logpatroon_laat_de_runner_falen(self):
        ref = dict(HERSTARTS_REF, bekend={OCCM: {'reden': 'x', 'max': 1, 'periode': '7d'}})
        with self.assertRaisesRegex(ValueError, 'logpatroon'):
            self.run_check([], None, T0, ref=ref)
        ref = dict(HERSTARTS_REF, bekend={OCCM: {'reden': 'x', 'log': 'leader (', 'max': 1, 'periode': '7d'}})
        with self.assertRaisesRegex(ValueError, 'niet te lezen'):
            self.run_check([], None, T0, ref=ref)

    def test_oom_kan_niet_bekend_zijn(self):
        ref = dict(HERSTARTS_REF, bekend={IAM_OOM: {'reden': 'x', 'log': 'x', 'max': 5, 'periode': '7d'}})
        with self.assertRaises(ValueError):
            self.run_check([], None, T0, ref=ref)

    def test_bekende_herstart_zonder_reden_laat_de_runner_falen(self):
        ref = dict(HERSTARTS_REF, bekend={OCCM: {'log': 'x', 'max': 2, 'periode': '7d'}})
        with self.assertRaisesRegex(ValueError, 'geen reden'):
            self.run_check([], None, T0, ref=ref)

    def test_herstel_na_24_uur_zonder_herstart(self):
        g = self.eerste([iam(0)])
        t1 = T0 + timedelta(hours=1)
        uitkomsten, g, _ = self.run_check([iam(1, ('Error', 2, T0 + timedelta(minutes=30)))], g, t1)
        self.assertIn('prd-1/iam/iam/Error/2', uitkomsten)
        later, g, _ = self.run_check([iam(1, ('Error', 2, T0 + timedelta(minutes=30)))], g, t1 + timedelta(hours=23))
        self.assertIn('prd-1/iam/iam/Error/2', later)
        weer_ok, g, _ = self.run_check([iam(1, ('Error', 2, T0 + timedelta(minutes=30)))], g, t1 + timedelta(hours=24))
        self.assertEqual(list(weer_ok), ['pompkracht-prd'])
        self.assertEqual(len(g['herstarts']), 1, 'de herstart blijft in de geschiedenis voor de periode')

    def test_golf_is_een_bevinding(self):
        namen = ['psmdb', 'trust', 'elastic']
        g = self.eerste([occm(10)] + [operator(n) for n in namen] + [iam(0)])
        golf = T0 + timedelta(minutes=19)
        pods = ([occm(11, ('Error', 1, golf))] + [operator(n, 1, ('Error', 1, golf + timedelta(seconds=i)))
                                                  for i, n in enumerate(namen)]
                + [iam(1, ('OOMKilled', 137, golf + timedelta(seconds=3)))])
        uitkomsten, g, _ = self.run_check(pods, g, T0 + timedelta(hours=1))
        self.assertEqual(self.fp(uitkomsten, 'golf'), ('warn', 'golf 2026-12-07 10:19'))
        self.assertIn('5 herstarts in 5 workloads', uitkomsten['golf'][1])
        self.assertIn(IAM_OOM, uitkomsten, 'een OOMKilled meldt ook in een golf')
        self.assertEqual(sorted(uitkomsten), sorted(['pompkracht-prd', 'golf', IAM_OOM]),
                         'de operators in de golf niet apart')

    def test_lange_golf_blijft_een_golf(self):
        namen = ['a', 'b', 'c', 'd']
        g = self.eerste([operator(n) for n in namen])
        start = T0 + timedelta(minutes=10)
        pods = [operator(n, 1, ('Error', 1, start + timedelta(minutes=3 * i))) for i, n in enumerate(namen)]
        uitkomsten, g, _ = self.run_check(pods, g, T0 + timedelta(hours=1))
        self.assertEqual(self.fp(uitkomsten, 'golf'), ('warn', 'golf 2026-12-07 10:10'))
        self.assertIn('4 herstarts in 4 workloads', uitkomsten['golf'][1], '9 minuten, telkens 3 ertussen')

    def test_init_container_na_herstart_van_de_pod(self):
        def mongo(n, opnieuw=None):
            p = pod('prd-1', 'mongodb-iam-0', 'u-m', ('StatefulSet', 'mongodb-iam'), [('mongodb', n, None)])
            p['status']['initContainerStatuses'] = [dict(
                {'name': 'mongodb-init', 'restartCount': n},
                state={'terminated': {'reason': 'Completed', 'exitCode': 0, 'startedAt': kubectl_tijd(opnieuw),
                                      'finishedAt': kubectl_tijd(opnieuw + timedelta(seconds=20))}} if opnieuw else {})]
            return p
        g = self.eerste([mongo(0)])
        uitkomsten, g, _ = self.run_check([mongo(1, T0 + timedelta(minutes=7))], g, T0 + timedelta(hours=1))
        self.assertEqual(self.fp(uitkomsten, 'prd-1/mongodb-iam/mongodb-init/Completed/0'),
                         ('warn', 'onbekend, laatste 2026-12-07 10:07'))
        self.assertIn('prd-1/mongodb-iam/mongodb/?/None', uitkomsten, 'zonder lastState blijft de gewone container verloren')

    def test_verloren_reden(self):
        g = self.eerste([iam(0)])
        t1 = T0 + timedelta(hours=1)
        uitkomsten, g, _ = self.run_check([iam(2, ('Error', 2, T0 + timedelta(minutes=50)))], g, t1)
        self.assertEqual(self.fp(uitkomsten, 'prd-1/iam/iam/?/None'), ('warn', 'reden verloren, laatste 2026-12-07 11:00'))
        self.assertIn('prd-1/iam/iam/Error/2', uitkomsten)

    def test_vervangen_pod_telt_bij_dezelfde_workload(self):
        g = self.eerste([iam(4)])
        t1 = T0 + timedelta(hours=1)
        nieuw = iam(1, ('Error', 2, T0 + timedelta(minutes=40)), uid='u-iam-2', naam='iam-5f7d-fghij')
        uitkomsten, g, _ = self.run_check([nieuw], g, t1)
        self.assertIn('prd-1/iam/iam/Error/2', uitkomsten)
        self.assertNotIn('u-iam/iam', g['tellers'], 'de oude pod is uit de tellers')

    def test_niet_toe_te_schrijven(self):
        los = lambda n, l: pod('prd-1', 'los', 'u-los', None, [('c', n, l)])  # noqa: E731
        g = self.eerste([los(0, None)])
        uitkomsten, g, _ = self.run_check([los(1, ('Error', 1, T0 + timedelta(minutes=5)))], g, T0 + timedelta(hours=1))
        self.assertEqual(self.fp(uitkomsten, 'prd-1/los/c/Error/1'),
                         ('warn', 'niet toe te schrijven, laatste 2026-12-07 10:05'))

    def test_onbereikbaar_houdt_de_bevindingen(self):
        g = self.eerste([iam(0)])
        t1 = T0 + timedelta(hours=1)
        uitkomsten, g, _ = self.run_check([iam(1, ('Error', 2, T0 + timedelta(minutes=30)))], g, t1)
        zonder, g2, inventaris = self.run_check([], g, t1 + timedelta(hours=1), returncode=255)
        self.assertEqual(self.fp(zonder, 'pompkracht-prd'), ('warn', 'onbereikbaar'))
        self.assertEqual(zonder['prd-1/iam/iam/Error/2'], uitkomsten['prd-1/iam/iam/Error/2'])
        self.assertIs(g2, g, 'zonder gegevens blijft de geschiedenis')
        self.assertIsNone(inventaris)

    def test_onleesbare_uitvoer(self):
        with mock.patch.object(herstarts.ssh, 'op_alle', return_value={'srv': (0, '{kapot', '')}):
            uitkomsten, g, _ = herstarts.check(['srv'], HERSTARTS_REF, {'tellers': {}, 'herstarts': [],
                                                                       'laatste_run': '2026-12-07T08:00:00Z'}, nu=T0)
        self.assertEqual(uitkomsten['pompkracht-prd'][0], 'warn')
        self.assertIn('niet te lezen', uitkomsten['pompkracht-prd'][1])

    def test_gedaalde_teller(self):
        g = self.eerste([iam(3)])
        uitkomsten, _, _ = self.run_check([iam(1)], g, T0 + timedelta(hours=1))
        self.assertEqual(self.fp(uitkomsten, 'pompkracht-prd'), ('warn', 'tellers niet te volgen'))


class HerstartsInDeRunner(PerCheck):
    """Geschiedenis en inventaris via check_verwerken."""

    def draai(self, pods, dry_run=False):
        uitvoer = {'srv': (0, json.dumps({'items': pods}), '')}
        referentie = self.tmp / 'baseline.json'
        referentie.write_text(json.dumps({'herstarts': HERSTARTS_REF}))
        with mock.patch.object(herstarts.ssh, 'op_alle', return_value=uitvoer), \
                mock.patch.object(ward_runner.ssh, 'hosts', return_value=['srv']), \
                mock.patch.object(ward_runner, 'ward_starten',
                                  return_value=(True, '~/m', {'model': 'x', 'log': 'l', 'notitie': 'n'})) as starten, \
                redirect_stdout(io.StringIO()) as uit:
            code = ward_runner.check_verwerken('herstarts', self.args(dry_run=dry_run, referentie=referentie), None,
                                               self.tmp / 'status')
        return code, starten, uit.getvalue()

    def test_dry_run_schrijft_niets(self):
        code, starten, uit = self.draai([iam(2, ('Error', 2, T0))], dry_run=True)
        self.assertEqual(code, 0)
        self.assertIn('inventaris (niet geschreven)', uit)
        self.assertFalse((self.tmp / 'status/herstarts-geschiedenis.json').exists())
        self.assertFalse((self.tmp / 'meldingen').exists())

    def test_eerste_run_inventaris_daarna_een_melding(self):
        code, starten, uit = self.draai([iam(2, ('Error', 2, T0))])
        self.assertEqual(code, 0)
        starten.assert_not_called()
        self.assertTrue((self.tmp / 'status/herstarts-geschiedenis.json').exists())
        melding = list((self.tmp / 'meldingen').glob('ward-*-herstarts.md'))
        self.assertEqual(len(melding), 1)
        self.assertIn('inventaris', melding[0].read_text())

        nu = datetime.now(timezone.utc)
        code, starten, uit = self.draai([iam(3, ('OOMKilled', 137, nu - timedelta(minutes=3)))])
        self.assertEqual(code, 1)
        self.assertIn(IAM_OOM, starten.call_args.args[2])
        g = json.loads((self.tmp / 'status/herstarts-geschiedenis.json').read_text())
        self.assertEqual([h['reden'] for h in g['herstarts']], ['OOMKilled'])

    def test_geschiedenis_ook_als_ward_mislukt(self):
        self.draai([iam(0)])
        nu = datetime.now(timezone.utc)
        uitvoer = {'srv': (0, json.dumps({'items': [iam(1, ('Error', 2, nu))]}), '')}
        referentie = self.tmp / 'baseline.json'
        with mock.patch.object(herstarts.ssh, 'op_alle', return_value=uitvoer), \
                mock.patch.object(ward_runner.ssh, 'hosts', return_value=['srv']), \
                mock.patch.object(ward_runner, 'ward_starten', return_value=(False, 'geen mail', {'model': 'x',
                                  'log': 'l', 'notitie': 'n'})), redirect_stdout(io.StringIO()):
            ward_runner.check_verwerken('herstarts', self.args(referentie=referentie), None, self.tmp / 'status')
        g = json.loads((self.tmp / 'status/herstarts-geschiedenis.json').read_text())
        self.assertEqual(len(g['herstarts']), 1)
        self.assertNotIn('prd-1/iam/iam/Error/2', ward_runner.status_lezen(self.tmp / 'status/herstarts.json'),
                         'de status blijft, dus de volgende run start Ward opnieuw')

    def test_onleesbare_geschiedenis_is_een_fout(self):
        path = self.tmp / 'status/herstarts-geschiedenis.json'
        path.parent.mkdir(parents=True)
        path.write_text('{kapot')
        with self.assertRaises(ValueError):
            ward_runner.geschiedenis_lezen(path)
        self.assertIsNone(ward_runner.geschiedenis_lezen(self.tmp / 'status/niets.json'))


CERT_REF = {'warn': 25, 'alarm': 7, 'clusters': {
    'pompkracht-dev': {'server': 'dev-srv', 'endpoints': ['staging/kurrentdb-notifications:2113']},
    'pompkracht-prd': {'server': 'prd-srv', 'endpoints': ['prd-1/kurrentdb-notifications:2113', 'prd-1/ander:443']}}}
CERT_NU = datetime(2026, 12, 14, 9, 0, tzinfo=timezone.utc)
DEV = 'pompkracht-dev/staging/kurrentdb-notifications:2113'
PRD = 'pompkracht-prd/prd-1/kurrentdb-notifications:2113'
ANDER = 'pompkracht-prd/prd-1/ander:443'


def cert_uit(endpoint, *pods):
    """Uitvoer voor één endpoint, met per pod (naam, uitvoer van openssl x509)."""
    return '### %s\n' % endpoint + ''.join('POD %s %s \n' % pod for pod in pods)


def na(dagen):
    """`notAfter=` zoals openssl hem schrijft, `dagen` (en een uur) na CERT_NU."""
    datum = CERT_NU + timedelta(days=dagen, hours=1)
    return 'notAfter=%s %2d %s GMT' % (certificaten.MAANDEN[datum.month - 1], datum.day,
                                       datum.strftime('%H:%M:%S %Y'))


class Certificaten(unittest.TestCase):
    """De check `certificaten` zonder SSH: per server-node nagemaakte uitvoer."""

    def run_check(self, uitvoer, hosts_=('dev-srv', 'prd-srv'), ref=None):
        """`uitvoer`: {server: (returncode, stdout, stderr)}."""
        self.commando_s = {}

        def op_alle(hosts, commando):
            self.assertEqual(len(hosts), 1)
            self.commando_s[hosts[0]] = commando
            return {hosts[0]: uitvoer[hosts[0]]}

        with mock.patch.object(certificaten.ssh, 'op_alle', side_effect=op_alle):
            return certificaten.check(list(hosts_), ref or CERT_REF, nu=CERT_NU)

    def prd(self, *pods_per_endpoint):
        return {'dev-srv': (0, cert_uit('staging/kurrentdb-notifications:2113', ('kurrentdb-notifications-0', na(50))), ''),
                'prd-srv': (0, ''.join(pods_per_endpoint), '')}

    def test_banden(self):
        uitkomsten = self.run_check(self.prd(
            cert_uit('prd-1/kurrentdb-notifications:2113', ('kurrentdb-notifications-0', na(20))),
            cert_uit('prd-1/ander:443', ('ander-0', na(3)))))
        self.assertEqual(uitkomsten[DEV], ('ok', 'kurrentdb-notifications-0: nog 50 dagen, tot 2027-02-02 10:00 UTC'))
        self.assertEqual(uitkomsten[PRD][0], 'warn')
        self.assertEqual(certificaten.fingerprint(uitkomsten[PRD][1]), 'minder dan 25 dagen: kurrentdb-notifications-0')
        self.assertIn('nog 20 dagen', uitkomsten[PRD][1])
        self.assertEqual(uitkomsten[ANDER][0], 'alarm')
        self.assertEqual(certificaten.fingerprint(uitkomsten[ANDER][1]), 'minder dan 7 dagen: ander-0')

    def test_verlopen(self):
        uitkomsten = self.run_check(self.prd(
            cert_uit('prd-1/kurrentdb-notifications:2113', ('kurrentdb-notifications-0', na(-14))),
            cert_uit('prd-1/ander:443', ('ander-0', na(40)))))
        self.assertEqual(uitkomsten[PRD][0], 'alarm')
        self.assertEqual(certificaten.fingerprint(uitkomsten[PRD][1]), 'verlopen: kurrentdb-notifications-0')

    def test_ander_aantal_dagen_in_dezelfde_band_is_geen_verandering(self):
        vorige = self.run_check(self.prd(cert_uit('prd-1/kurrentdb-notifications:2113', ('kurrentdb-notifications-0', na(20))),
                                         cert_uit('prd-1/ander:443', ('ander-0', na(40)))))
        nu = self.run_check(self.prd(cert_uit('prd-1/kurrentdb-notifications:2113', ('kurrentdb-notifications-0', na(19))),
                                     cert_uit('prd-1/ander:443', ('ander-0', na(39)))))
        self.assertNotEqual(vorige[PRD], nu[PRD])
        self.assertEqual(ward_runner.veranderingen('certificaten', vorige, nu), {})
        nog_later = self.run_check(self.prd(cert_uit('prd-1/kurrentdb-notifications:2113', ('kurrentdb-notifications-0', na(6))),
                                            cert_uit('prd-1/ander:443', ('ander-0', na(38)))))
        self.assertEqual(list(ward_runner.veranderingen('certificaten', nu, nog_later)), [PRD])

    def test_elke_pod_telt(self):
        uitkomsten = self.run_check(self.prd(
            cert_uit('prd-1/kurrentdb-notifications:2113', ('kurrentdb-notifications-0', na(50)),
                     ('kurrentdb-notifications-1', na(10))),
            cert_uit('prd-1/ander:443', ('ander-0', na(40)))))
        self.assertEqual(uitkomsten[PRD][0], 'warn')
        self.assertEqual(certificaten.fingerprint(uitkomsten[PRD][1]), 'minder dan 25 dagen: kurrentdb-notifications-1')

    def test_nooit_ok_zonder_datum(self):
        uitkomsten = self.run_check(self.prd(
            cert_uit('prd-1/kurrentdb-notifications:2113',
                     ('kurrentdb-notifications-0', 'Could not read certificate from <stdin> Unable to load certificate')),
            '### prd-1/ander:443\n'))
        self.assertEqual(uitkomsten[PRD][0], 'warn')
        self.assertEqual(certificaten.fingerprint(uitkomsten[PRD][1]), 'certificaat niet te lezen: kurrentdb-notifications-0')
        self.assertEqual(uitkomsten[ANDER], ('warn', 'geen pods klaar achter de service'))

    def test_kubectl_fout(self):
        uitkomsten = self.run_check(self.prd(
            '### prd-1/kurrentdb-notifications:2113\nKUBECTL Error from server (NotFound): endpoints not found \n',
            cert_uit('prd-1/ander:443', ('ander-0', na(40)))))
        self.assertEqual(certificaten.fingerprint(uitkomsten[PRD][1]), 'pods niet op te halen')
        self.assertEqual(uitkomsten[ANDER][0], 'ok')

    def test_regel_zonder_ip_is_een_bevinding(self):
        # Zo kwam de deprecation-waarschuwing van `kubectl get endpoints` er eerst in, als pod `v1`.
        uitkomsten = self.run_check(self.prd(
            cert_uit('prd-1/kurrentdb-notifications:2113', ('kurrentdb-notifications-0', na(50)))
            + 'REGEL Warning: v1 Endpoints is deprecated,,\n',
            cert_uit('prd-1/ander:443', ('ander-0', na(40)))))
        self.assertEqual(uitkomsten[PRD][0], 'warn')
        self.assertEqual(certificaten.fingerprint(uitkomsten[PRD][1]), 'regel van kubectl niet te lezen')

    def test_endpoint_ontbreekt_in_de_uitvoer(self):
        uitkomsten = self.run_check(self.prd(cert_uit('prd-1/ander:443', ('ander-0', na(40)))))
        self.assertEqual(uitkomsten[PRD], ('warn', 'geen uitvoer voor dit endpoint'))

    def test_onbereikbaar_en_onbekende_server(self):
        uitkomsten = self.run_check({'dev-srv': (255, '', 'ssh: connect to host x: Connection timed out')},
                                    hosts_=('dev-srv',))
        self.assertEqual(uitkomsten[DEV], ('warn', 'onbereikbaar: ssh: connect to host x: Connection timed out'))
        self.assertEqual(ward_runner.fingerprint('certificaten', *uitkomsten[DEV]), ('warn', 'onbereikbaar'))
        self.assertEqual(uitkomsten[PRD][0], 'warn')
        self.assertIn('prd-srv staat niet in', uitkomsten[PRD][1])
        self.assertNotIn('prd-srv', self.commando_s)

    def test_commando_per_cluster_met_zijn_endpoints(self):
        self.run_check(self.prd(cert_uit('prd-1/kurrentdb-notifications:2113', ('kurrentdb-notifications-0', na(50))),
                                cert_uit('prd-1/ander:443', ('ander-0', na(40)))))
        self.assertTrue(self.commando_s['prd-srv'].endswith(
            'geserveerd prd-1 kurrentdb-notifications 2113; geserveerd prd-1 ander 443'))
        self.assertTrue(self.commando_s['dev-srv'].endswith('geserveerd staging kurrentdb-notifications 2113'))
        sh = subprocess.run(['/bin/sh', '-n', '-c', self.commando_s['prd-srv']], capture_output=True, text=True)
        self.assertEqual(sh.returncode, 0, sh.stderr)

    def test_onveilig_endpoint_laat_de_runner_falen(self):
        for endpoint in ('prd-1/x:2113; rm -rf /', 'prd-1/x', 'Prd-1/x:1', 'prd-1/x:0', 'prd-1/x:70000'):
            ref = json.loads(json.dumps(CERT_REF))
            ref['clusters']['pompkracht-prd']['endpoints'] = [endpoint]
            with self.assertRaises(ValueError, msg=endpoint):
                self.run_check(self.prd(), ref=ref)

    def test_drempels_en_lege_referentie(self):
        for aanpassing in ({'warn': 7, 'alarm': 25}, {'alarm': 0}, {'clusters': {}}):
            with self.assertRaises(ValueError, msg=aanpassing):
                self.run_check(self.prd(), ref=dict(CERT_REF, **aanpassing))

    def test_datum_lezen(self):
        self.assertEqual(certificaten.datum_lezen('notAfter=Jan  3 08:26:43 2027 GMT'),
                         datetime(2027, 1, 3, 8, 26, 43, tzinfo=timezone.utc))
        self.assertIsNone(certificaten.datum_lezen('notAfter=Foo  3 08:26:43 2027 GMT'))
        self.assertIsNone(certificaten.datum_lezen('Unable to load certificate'))


class CertificatenPubliek(unittest.TestCase):
    """De check `certificaten-publiek` (PKI-1181) zonder SSH en zonder netwerk."""
    HOSTS = ['prd-srv', 'shared-srv']
    A, B, C = 'prd/a.example.nl', 'prd/b.example.nl', 'shared/c.example.nl'

    def ref(self, **anders):
        return dict({'warn': 25, 'alarm': 7, 'clusters': {
            'prd': {'server': 'prd-srv', 'issuer': 'pk-infra', 'hostnamen': ['a.example.nl', 'b.example.nl']},
            'shared': {'server': 'shared-srv', 'issuer': 'infra', 'hostnamen': ['c.example.nl']}}}, **anders)

    @staticmethod
    def ingress(issuer, *namen, **spec):
        return {'metadata': {'namespace': 'prd-1', 'name': 'x', 'annotations': {publiek.ANNOTATIE: issuer} if issuer else None},
                'spec': spec or {'rules': [{'host': n} for n in namen], 'tls': [{'hosts': list(namen)}]}}

    def check(self, dagen=None, prd=None, shared=None, hosts_=None, ref=None):
        """`dagen` is {hostnaam: dagen, exception of lijst daarvan per poging}, standaard 60."""
        uitvoer = {'prd-srv': prd or [self.ingress('pk-infra', 'a.example.nl', 'b.example.nl')],
                   'shared-srv': shared or [self.ingress('infra', 'c.example.nl')]}
        self.pogingen = []

        def verbinden(hostnaam):
            self.pogingen.append(hostnaam)
            waarde = (dagen or {}).get(hostnaam, 60)
            if isinstance(waarde, list):
                waarde = waarde.pop(0)
            if isinstance(waarde, Exception):
                raise waarde
            return CERT_NU + timedelta(days=waarde, hours=1)

        def op_alle(servers, commando):
            self.assertEqual(commando, publiek.COMMANDO)
            return {s: uitvoer[s] if isinstance(uitvoer[s], tuple) else (0, json.dumps({'items': uitvoer[s]}), '')
                    for s in servers}

        with mock.patch.object(publiek.ssh, 'op_alle', side_effect=op_alle), \
                mock.patch.object(publiek, 'verbinden', side_effect=verbinden), \
                mock.patch.object(publiek.time, 'sleep'):
            return publiek.check(self.HOSTS if hosts_ is None else hosts_, ref or self.ref(), nu=CERT_NU)

    @staticmethod
    def verificatie(code, tekst):
        fout = ssl.SSLCertVerificationError(1, tekst)
        fout.verify_code, fout.verify_message = code, tekst
        return fout

    def test_alles_ok(self):
        uitkomsten = self.check()
        self.assertEqual({u for u, _ in uitkomsten.values()}, {'ok'})
        self.assertEqual(set(uitkomsten), {'prd/ingresses', 'shared/ingresses', self.A, self.B, self.C})
        self.assertEqual(uitkomsten[self.A][1], 'nog 60 dagen, tot 2027-02-12 10:00 UTC')

    def test_banden(self):
        for dagen, verwacht, fp in ((25, 'ok', None), (24, 'warn', 'minder dan 25 dagen'), (7, 'warn', 'minder dan 25 dagen'),
                                    (6, 'alarm', 'minder dan 7 dagen'), (-2, 'alarm', 'verlopen')):
            uitkomst, details = self.check({'a.example.nl': dagen})[self.A]
            self.assertEqual(uitkomst, verwacht, dagen)
            if fp:
                self.assertEqual(publiek.fingerprint(details), fp)

    def test_zelfde_band_is_geen_verandering(self):
        for was, nu, veranderd in ((60, 40, False), (24, 20, False), (25, 24, True), (7, 6, True)):
            vorige, uitkomsten = self.check({'a.example.nl': was}), self.check({'a.example.nl': nu})
            self.assertEqual(bool(ward_runner.veranderingen(publiek.NAAM, vorige, uitkomsten)), veranderd, (was, nu))

    def test_fout_in_de_controle_is_alarm_zonder_tweede_poging(self):
        for code, fp in ((10, 'verlopen'), (62, 'verkeerde hostnaam'), (20, 'niet vertrouwd')):
            uitkomst, details = self.check({'a.example.nl': self.verificatie(code, 'reden')})[self.A]
            self.assertEqual((uitkomst, publiek.fingerprint(details)), ('alarm', fp))
            self.assertEqual(self.pogingen.count('a.example.nl'), 1)

    def test_geen_verbinding(self):
        for fout, fp in ((socket.gaierror(8, 'not known'), 'onbereikbaar'), (socket.timeout('timed out'), 'onbereikbaar'),
                         (ssl.SSLError(1, 'handshake failure'), 'TLS-verbinding mislukt')):
            uitkomst, details = self.check({'a.example.nl': fout})[self.A]
            self.assertEqual((uitkomst, publiek.fingerprint(details)), ('warn', fp))
        self.assertEqual(self.check({'a.example.nl': [socket.timeout('timed out'), 60]})[self.A][0], 'ok')
        self.assertEqual(self.pogingen.count('a.example.nl'), 2)

    def test_nieuwe_hostnaam(self):
        prd = [self.ingress('pk-infra', 'a.example.nl', 'b.example.nl', 'nieuw.example.nl', '*.example.nl')]
        uitkomsten = self.check(prd=prd)
        self.assertEqual(uitkomsten['prd/nieuw.example.nl'],
                         ('warn', 'nieuwe hostnaam, niet in de referentie | nog 60 dagen, tot 2027-02-12 10:00 UTC'))
        self.assertEqual(uitkomsten['prd/*.example.nl'][0], 'warn')
        self.assertNotIn('*.example.nl', self.pogingen)
        uitkomst, details = self.check({'nieuw.example.nl': 3}, prd=prd)['prd/nieuw.example.nl']
        self.assertEqual((uitkomst, publiek.fingerprint(details)),
                         ('alarm', 'minder dan 7 dagen; nieuwe hostnaam, niet in de referentie'))

    def test_verdwenen_hostnaam(self):
        for prd in ([self.ingress('pk-infra', 'a.example.nl')],
                    [self.ingress('pk-infra', 'a.example.nl'), self.ingress('infra', 'b.example.nl'),
                     self.ingress(None, 'b.example.nl')]):  # andere of geen issuer
            for dagen in (60, self.verificatie(20, 'reden')):
                uitkomst, details = self.check({'b.example.nl': dagen}, prd=prd)[self.B]
                self.assertEqual((uitkomst, publiek.fingerprint(details)),
                                 ('warn', 'geen ingress met deze hostnaam en issuer'))

    def test_hostnaam_zonder_tls_telt_mee(self):
        prd = [self.ingress('pk-infra', rules=[{'host': 'a.example.nl'}, {'host': 'b.example.nl'}, {}])]
        self.assertEqual(self.check(prd=prd)[self.B][0], 'ok')

    def test_ingresses_niet_te_lezen(self):
        geen_naam = json.dumps({'items': [self.ingress('pk-infra', rules=[{}])]})
        for prd, fp in (((255, '', 'timeout'), 'onbereikbaar: timeout'), ((1, '', 'geen API'), 'ingresses niet op te halen'),
                        ((0, '', ''), 'ingresses niet te lezen'), ((0, '{}', ''), 'ingresses niet te lezen'),
                        ((0, geen_naam, ''), 'ingresses niet te lezen')):
            uitkomsten = self.check({'a.example.nl': 3}, prd=prd)
            self.assertEqual((uitkomsten['prd/ingresses'][0], publiek.fingerprint(uitkomsten['prd/ingresses'][1])), ('warn', fp))
            self.assertEqual(uitkomsten[self.A][0], 'alarm')  # de meting gaat door
            self.assertEqual(uitkomsten[self.B][0], 'ok')  # en geldt niet als verdwenen
            self.assertEqual(uitkomsten['shared/ingresses'][0], 'ok')

    def test_geen_ingresses_is_geen_ok(self):
        uitkomsten = self.check(prd=(0, '{"items": []}', ''))
        self.assertEqual({uitkomsten[s][0] for s in (self.A, self.B)}, {'warn'})

    def test_onbekende_server(self):
        uitkomsten = self.check(hosts_=['shared-srv'])
        self.assertIn('prd-srv staat niet in', uitkomsten['prd/ingresses'][1])
        self.assertEqual(uitkomsten[self.A][0], 'ok')

    def test_ongeldige_referentie_is_een_fout(self):
        def cluster(**anders):
            return {'clusters': {'prd': dict(self.ref()['clusters']['prd'], **anders)}}
        for aanpassing in ({'warn': 7, 'alarm': 25}, {'alarm': 0}, {'clusters': {}}, cluster(hostnamen=[]), cluster(issuer=''),
                           cluster(hostnamen=['a.nl', 'a.nl']), cluster(hostnamen=['a.nl; x']), cluster(hostnamen=['*.a.nl'])):
            with self.assertRaises(ValueError, msg=aanpassing):
                self.check(ref=self.ref(**aanpassing))

    def test_echte_referentie(self):
        referentie = json.loads(ward_runner.REFERENTIE.read_text())
        deel = referentie[publiek.NAAM]
        publiek.referentie_controleren(deel)
        self.assertEqual({c: d['issuer'] for c, d in deel['clusters'].items()},
                         {'pompkracht-dev': 'pk-infra', 'pompkracht-prd': 'pk-infra', 'shared-hosting': 'infra'})
        self.assertLessEqual({d['server'] for d in deel['clusters'].values()}, set(referentie['hosts']))

    def test_nagaan_alleen_hostnamen_uit_de_referentie(self):
        with mock.patch.object(nagaan.certificaten_publiek, 'geserveerd', return_value='subject=x\n') as geserveerd, \
                redirect_stdout(io.StringIO()):
            self.assertEqual(nagaan.publiek(['pompkracht.nl']), 0)
            for argumenten in (['example.com'], [], ['pompkracht.nl', 'x']):
                with self.assertRaises(SystemExit):
                    nagaan.publiek(argumenten)
        geserveerd.assert_called_once_with('pompkracht.nl')


class PvcEigenDrempels(unittest.TestCase):
    """Drempels per PVC (PKI-1173), met nagemaakte uitvoer van df en kubectl."""
    BAREOS = 'prd-1/backups-bareos-storage-0'
    SLEUTEL = 'prd/' + BAREOS
    HOSTS = ['prd-k3s-0', 'shared-k3s-0']
    PV = {'prd-k3s-0': {'pvc-a1': BAREOS, 'pvc-a2': 'prd-1/db'}, 'shared-k3s-0': {'pvc-b1': BAREOS}}

    def check(self, gebruik, per_pvc=None, kubectl=None):
        """`gebruik` is {pv: procent}, `kubectl` vervangt de uitvoer per server."""
        def op_alle(hosts_, commando):
            if commando == pvc.KUBECTL:
                return {h: (kubectl or {}).get(h) or (0, ''.join(
                    '%s %s\n' % (pv, naam.replace('/', ' ')) for pv, naam in self.PV[h].items()), '') for h in hosts_}
            self.assertEqual(commando, pvc.DF)
            return {h: (0, 'Filesystem 1024-blocks Used Available Capacity Mounted on\n' + ''.join(
                '/dev/sdb 100 0 1000000 %d%% /var/lib/kubelet/pods/x/volumes/kubernetes.io~csi/%s/mount\n' % (
                    gebruik[pv], pv) for pv in self.PV[h] if pv in gebruik), '') for h in hosts_}
        referentie = {'warn': 80, 'alarm': 90, 'clusters': {'prd': 'prd-k3s-0', 'shared': 'shared-k3s-0'}}
        if per_pvc is not None:
            referentie['per_pvc'] = per_pvc
        with mock.patch.object(pvc.ssh, 'op_alle', side_effect=op_alle):
            return pvc.check(self.HOSTS, referentie)

    def eigen(self, gebruik, **kwargs):
        return self.check(gebruik, {self.SLEUTEL: {'warn': 90, 'alarm': 95}}, **kwargs)

    def test_zonder_per_pvc_gelden_de_standaarddrempels(self):
        self.assertEqual(self.check({'pvc-a1': 85})['prd-k3s-0'][0], 'warn')

    def test_banden_van_de_eigen_drempels(self):
        for procent, verwacht, band in ((89, 'ok', None), (90, 'warn', 90), (94, 'warn', 90), (95, 'alarm', 95)):
            uitkomst, details = self.eigen({'pvc-a1': procent})['prd-k3s-0']
            self.assertEqual(uitkomst, verwacht, procent)
            if band:
                self.assertEqual(pvc.fingerprint(details), '%d%% of meer: %s' % (band, self.BAREOS))

    def test_andere_pvc_op_dezelfde_node_houdt_de_standaard(self):
        uitkomst, details = self.eigen({'pvc-a1': 85, 'pvc-a2': 85})['prd-k3s-0']
        self.assertEqual((uitkomst, pvc.fingerprint(details)), ('warn', '80% of meer: prd-1/db'))

    def test_zelfde_naam_in_een_ander_cluster_houdt_de_standaard(self):
        uitkomsten = self.eigen({'pvc-a1': 85, 'pvc-b1': 85})
        self.assertEqual(uitkomsten['prd-k3s-0'][0], 'ok')
        self.assertEqual(uitkomsten['shared-k3s-0'][0], 'warn')

    def test_schommelen_binnen_de_band_is_geen_verandering(self):
        for was, nu, veranderd in ((73, 83, False), (83, 73, False), (91, 94, False), (89, 90, True), (94, 95, True)):
            vorige, uitkomsten = self.eigen({'pvc-a1': was}), self.eigen({'pvc-a1': nu})
            self.assertEqual(bool(ward_runner.veranderingen('pvc', vorige, uitkomsten)), veranderd, (was, nu))

    def test_ongeldige_override_is_een_fout(self):
        goed = {'warn': 90, 'alarm': 95}
        for sleutel, drempels, fout in (
                (self.SLEUTEL, {'warn': 95, 'alarm': 95}, 'moet onder alarm'),
                (self.SLEUTEL, {'warn': 96, 'alarm': 95}, 'moet onder alarm'),
                (self.SLEUTEL, {'warn': 90}, 'precies warn en alarm'),
                (self.SLEUTEL, dict(goed, alram=95), 'precies warn en alarm'),
                (self.BAREOS, goed, 'cluster/namespace/naam'),
                ('dev/' + self.BAREOS, goed, 'niet in pvc.clusters')):
            with self.assertRaisesRegex(ValueError, fout):
                self.check({}, {sleutel: drempels})

    def test_override_voor_een_onbekende_pvc_is_warn(self):
        uitkomsten = self.check({'pvc-a1': 10}, {'prd/prd-1/weg': {'warn': 90, 'alarm': 95}})
        self.assertEqual(uitkomsten['prd/prd-1/weg'][0], 'warn')
        self.assertIn('niet in kubectl get pv', uitkomsten['prd/prd-1/weg'][1])
        self.assertEqual(uitkomsten['prd-k3s-0'][0], 'ok')
        self.assertNotIn(self.SLEUTEL, self.eigen({}))  # wel in kubectl get pv, niet gemount

    def test_override_niet_te_controleren_is_warn(self):
        uitkomst, details = self.eigen({}, kubectl={'prd-k3s-0': (1, '', 'geen API')})[self.SLEUTEL]
        self.assertEqual((uitkomst, pvc.fingerprint(details)), ('warn', 'eigen drempels niet te controleren'))
        self.assertIn('geen API', details)

    def test_echte_referentie(self):
        referentie = json.loads(ward_runner.REFERENTIE.read_text())['pvc']
        self.assertEqual(pvc.per_pvc_lezen(referentie)['pompkracht-prd'], {self.BAREOS: {'warn': 90, 'alarm': 95}})


def pools_uit(**pools):
    """Uitvoer van `list pools` in bconsole, met de aantallen per pool."""
    lijn = '+--------+---------+---------+------------+\n'
    return ('Connecting to Director localhost:9101\nEnter a period to cancel a command.\nlist pools\n' + lijn
            + '| poolid | name    | numvols | maxvols    |\n' + lijn
            + ''.join('| %6d | %s | %s | 0 |\n' % (i, naam, format(n, ',')) for i, (naam, n) in enumerate(pools.items(), 1))
            + lijn)


class Bareos(unittest.TestCase):
    """De check `bareos` (PKI-1182) zonder SSH."""
    A, B = 'prd/prd-1/scratch-pool', 'shared/prd-1/scratch-pool'

    def ref(self, **anders):
        deel = dict({'namespace': 'prd-1', 'warn': 20, 'alarm': 10}, **anders)
        return {'clusters': {'prd': dict(deel, server='prd-srv'), 'shared': dict(deel, server='shared-srv')}}

    def check(self, prd, shared=None, hosts_=('prd-srv', 'shared-srv'), ref=None):
        """`prd` en `shared` zijn (returncode, stdout, stderr), of alleen stdout."""
        uitvoer = {'prd-srv': prd, 'shared-srv': shared or pools_uit(Scratch=400, HourlyPool=100)}
        with mock.patch.object(bareos.ssh, 'op_alle', side_effect=lambda hosts, commando: {
                h: (0, uitvoer[h], '') if isinstance(uitvoer[h], str) else uitvoer[h] for h in hosts}):
            uitkomsten, self.metingen = bareos.check(list(hosts_), ref or self.ref())
            return uitkomsten

    def test_gemeten_stand_van_15_december(self):
        self.assertEqual(self.check(pools_uit(Scratch=192, HourlyPool=200, MonthlyPool=109)), {
            self.A: ('ok', '38.3% van de volumes in Scratch (192 van 501)'),
            self.B: ('ok', '80.0% van de volumes in Scratch (400 van 500)')})

    def test_banden(self):
        for vrij, verwacht, fp in ((100, 'ok', None), (99, 'warn', 20), (50, 'warn', 20), (49, 'alarm', 10), (0, 'alarm', 10)):
            uitkomst, details = self.check(pools_uit(Scratch=vrij, HourlyPool=500 - vrij))[self.A]
            self.assertEqual(uitkomst, verwacht, vrij)
            if fp:
                self.assertEqual(bareos.fingerprint(details), 'minder dan %d%% in Scratch' % fp)

    def test_schommelen_binnen_de_band_is_geen_verandering(self):
        for was, nu, veranderd in ((192, 300, False), (90, 60, False), (101, 99, True), (51, 49, True)):
            vorige, uitkomsten = (self.check(pools_uit(Scratch=n, HourlyPool=500 - n)) for n in (was, nu))
            self.assertEqual(bool(ward_runner.veranderingen('bareos', vorige, uitkomsten)), veranderd, (was, nu))

    def test_duizendtallen(self):
        self.assertEqual(bareos.pools_lezen(pools_uit(Scratch=1200, HourlyPool=3)), {'Scratch': 1200, 'HourlyPool': 3})

    def test_nooit_ok_zonder_meting(self):
        for stdout, reden in (('', 'geen tabel'), ('Connection refused', 'Connection refused'),
                              (pools_uit(HourlyPool=5), 'geen pool Scratch'), (pools_uit(Scratch=0), 'nul volumes'),
                              (pools_uit(Scratch=5).replace('numvols', 'volumes'), 'geen kolommen'),
                              (pools_uit(Scratch=5).replace('| 5 |', '| x |'), 'niet te lezen')):
            uitkomst, details = self.check(stdout or (0, '', ''))[self.A]
            self.assertEqual((uitkomst, bareos.fingerprint(details)), ('warn', 'uitvoer van bconsole niet te lezen'))
            self.assertIn(reden, details)

    def test_metingen_per_pool(self):
        self.check(pools_uit(Scratch=192, MonthlyPool=109))
        self.assertEqual(self.metingen, [('prd', 'prd-1', 'MonthlyPool', 109), ('prd', 'prd-1', 'Scratch', 192),
                                         ('shared', 'prd-1', 'HourlyPool', 100), ('shared', 'prd-1', 'Scratch', 400)])

    def test_fout_in_een_cluster_raakt_het_andere_niet(self):
        uitkomsten = self.check((255, '', 'Connection timed out'))
        self.assertEqual({m[0] for m in self.metingen}, {'shared'})  # geen nul voor wat niet gemeten is
        self.assertEqual(uitkomsten[self.A], ('warn', 'onbereikbaar: Connection timed out'))
        self.assertEqual(uitkomsten[self.B][0], 'ok')
        uitkomst, details = self.check((1, '', 'deployments.apps "bareos-director" not found'))[self.A]
        self.assertEqual((uitkomst, bareos.fingerprint(details)), ('warn', 'pools niet op te halen'))
        self.assertIn('not found', details)
        self.assertIn('staat niet in', self.check('', hosts_=['shared-srv'])[self.A][1])

    def test_ongeldige_referentie_is_een_fout(self):
        for anders in ({'warn': 10}, {'alarm': 25}, {'alarm': 0}, {'warn': 100}, {'namespace': 'prd-1; id'}):
            with self.assertRaises(ValueError):
                self.check('', ref=self.ref(**anders))
        with self.assertRaises(ValueError):
            bareos.check([], {'clusters': {}})

    def test_commando_komt_heel_aan_in_de_shell(self):
        script = 'sudo() { for a; do echo "$a"; done; }; ' + bareos.commando('prd-1')
        uit = subprocess.run(['/bin/sh', '-c', script], capture_output=True, text=True, check=True).stdout
        self.assertEqual(uit.splitlines()[-3:], ['sh', '-c', "echo 'list pools' | bconsole"])

    def test_echte_referentie(self):
        referentie = json.loads(ward_runner.REFERENTIE.read_text())
        servers = {d['server'] for d in referentie['bareos']['clusters'].values()}
        self.assertEqual(servers, {'pompkracht-prd-k3s-0', 'shared-hosting-k3s-0'})
        self.assertLessEqual(servers, set(referentie['hosts']))


class MetingenInDeRunner(PerCheck):
    """De CSV met het verloop (PKI-1182)."""

    def draai(self, uitvoer=None, **args):
        uitvoer = uitvoer or (0, pools_uit(Scratch=400, MonthlyPool=100), '')
        with mock.patch.object(bareos.ssh, 'op_alle', side_effect=lambda hosts, _: {h: uitvoer for h in hosts}), \
                mock.patch.object(ward_runner.ssh, 'hosts', return_value=['pompkracht-prd-k3s-0', 'shared-hosting-k3s-0']), \
                mock.patch.object(ward_runner, 'ward_starten', return_value=(False, 'x', {'model': 'x', 'log': 'l', 'notitie': 'n'})), \
                redirect_stdout(io.StringIO()), mock.patch('sys.stderr', io.StringIO()):
            return ward_runner.check_verwerken('bareos', self.args(**args), None, self.tmp / 'status')

    @property
    def csv(self):
        return self.tmp / 'bareos-volumes.csv'

    def test_elke_echte_run_komt_eronder(self):
        self.assertEqual(self.draai(), 0)
        self.assertEqual(self.draai((0, pools_uit(Scratch=10, MonthlyPool=490), '')), 2)  # ook als Ward mislukt
        regels = self.csv.read_text().splitlines()
        self.assertEqual(regels[0], 'tijdstip,cluster,namespace,pool,volumes')
        self.assertEqual([r.split(',', 1)[1] for r in regels[1:]], [
            '%s,prd-1,%s,%d' % (cluster, pool, n) for aantallen in ((100, 400), (490, 10))
            for cluster in ('pompkracht-prd', 'shared-hosting') for pool, n in zip(('MonthlyPool', 'Scratch'), aantallen)])

    def test_niet_bij_een_dry_run_test_of_zonder_meting(self):
        self.draai(dry_run=True)
        andere = self.tmp / 'ref.json'
        andere.write_text(ward_runner.REFERENTIE.read_text())
        self.draai(referentie=andere)
        self.draai((255, '', 'timeout'))
        self.assertFalse(self.csv.exists())

    def test_andere_kolommen_is_een_fout(self):
        self.csv.write_text('datum,iets\n')
        self.assertEqual(self.draai(), ward_runner.FOUT)
        self.assertEqual(self.csv.read_text(), 'datum,iets\n')


class Runner(unittest.TestCase):
    """De runner als proces, met --dry-run en nagemaakte uitkomsten."""

    def draai(self, *args):
        with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f:
            json.dump({'cpu': {'a': ['ok', 'Cascadelake']}, 'schijf': {'a': list(SCHIJF_WARN)},
                       'pvc': {'n': list(PVC_WARN)}}, f)
        self.addCleanup(os.unlink, f.name)
        return subprocess.run([sys.executable, '-I', str(RUNNER), '--dry-run', '--uitkomsten', f.name, *args],
                              capture_output=True, text=True)

    def test_alle_checks_uit_het_bestand(self):
        result = self.draai()
        self.assertEqual(result.returncode, 1, result.stderr)
        for regel in ('cpu: 1 ok', 'schijf: 1 warn', 'pvc: 1 warn', 'veranderd: a: ok -> warn'):
            self.assertIn(regel, result.stdout)

    def test_alleen_een_check(self):
        result = self.draai('--alleen', 'cpu')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('cpu: 1 ok', result.stdout)
        self.assertNotIn('schijf', result.stdout)

    def test_check_niet_in_het_bestand(self):
        result = self.draai('--alleen', 'hosts')
        self.assertEqual(result.returncode, 2)
        self.assertIn('geen uitkomsten voor hosts', result.stderr)


if __name__ == '__main__':
    unittest.main()
