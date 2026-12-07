#!/usr/bin/python3
"""Offline tests voor de runner van Ward (PKI-1171): fingerprints en veranderingen per check, de check
`hosts`, lock en status per check, en de runner met nagemaakte uitkomsten. Zonder SSH en zonder model.

    /usr/bin/python3 -I ~/vault/scripts/ward/test_ward.py
"""
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ward_runner  # noqa: E402
from checks import hosts, pvc, schijf  # noqa: E402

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
                mock.patch.object(ssh, 'uitvoeren', uitvoeren):
            checks = [threading.Thread(target=ssh.op_alle, args=(['a', 'b', 'c'], 'x')) for _ in range(2)]
            for t in checks:
                t.start()
            for t in checks:
                t.join()
        self.assertEqual(max_bezig[0], 3, 'binnen een check alle hosts tegelijk, nooit twee checks samen')


class PerCheck(unittest.TestCase):
    """Lock, status en run-notitie per check, en twee checks die elkaar niet raken."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        for naam, waarde in (('LOCKS', self.tmp / 'locks'), ('RUNS', self.tmp / 'runs'),
                             ('MELDINGEN', self.tmp / 'meldingen'), ('LOGS', self.tmp / 'logs')):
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
