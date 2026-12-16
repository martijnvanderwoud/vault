#!/usr/bin/python3
"""Offline tests voor Loes (PKI-1166): parsers, normalisatie, overlap, gemiste runs en pods, en wanneer
er een sessie start. Zonder SSH en zonder model.

    /usr/bin/python3 -I ~/vault/scripts/loes/test_loes.py

De voorbeelden bovenaan zijn nagemaakt naar de opmaak in de broncode. De klasse `Echt` gebruikt
regels uit de echte logs van productie (`loes_runner.py --dry-run --opslaan MAP`, 2026-12-07),
met de tijd van kubectl in de tijdzone van de node.
"""
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import loes_runner  # noqa: E402
import logs  # noqa: E402
import parsers  # noqa: E402

EIGEN = ['nl.pompkracht.']


def k(tijd, regel):
    """Een regel zoals `kubectl logs --timestamps` hem geeft."""
    return '2026-12-07T%sZ %s' % (tijd, regel)


SPRING = [
    k('12:00:00.100000001', '2026-12-07T13:00:00.100+01:00  INFO 1 --- [cata] [           main] '
                            'o.s.b.w.e.tomcat.TomcatWebServer         : Tomcat started on port 8080 (http)'),
    k('12:00:01.200000000', '2026-12-07T13:00:01.200+01:00 ERROR 1 --- [cata] [nio-8080-exec-3] '
                            '[                                                 ] '
                            'o.a.c.c.C.[.[.[/].[dispatcherServlet]    : Servlet.service() for servlet '
                            '[dispatcherServlet] threw exception'),
    k('12:00:01.200000100', 'java.lang.IllegalStateException: Kandidaat 4f1c2a9e-1b2c-4d5e-8f90-123456789abc niet gevonden'),
    k('12:00:01.200000200', '\tat org.springframework.web.servlet.FrameworkServlet.service(FrameworkServlet.java:885)'),
    k('12:00:01.200000300', '\tat nl.pompkracht.cata.kandidaat.KandidaatService.lambda$zoek$3(KandidaatService.java:142)'),
    k('12:00:01.200000400', '\tat nl.pompkracht.cata.kandidaat.KandidaatController.get(KandidaatController.java:51)'),
    k('12:00:02.000000000', '2026-12-07 13:00:02.000  WARN 1 --- [   scheduling-1] n.p.cata.sync.Synchronisatie   '
                            '           : Synchronisatie van 17 items duurde 5321 ms'),
]
LOGBACK = [
    k('12:00:00.000000000', '2026-12-07 12:00:00.000 [io-compute-3] INFO  n.p.n.service.Mailer - Mail verstuurd'),
    k('12:00:01.000000000', '2026-12-07 12:00:01.000 [io-compute-blocker-1] ERROR n.p.n.integration.Smtp - '
                            'Versturen mislukt na 3 pogingen'),
    k('12:00:01.000000500', 'java.net.ConnectException: Connection refused'),
    k('12:00:01.000000600', '\tat nl.pompkracht.notifications.integration.Smtp.send(Smtp.scala:88)'),
]
TSLOG = [
    k('12:00:00.000000000', '\x1b[2m2026-12-07 12:00:00.000\x1b[0m\tINFO\tdist/server.js:23\tStarting API with PID 1'),
    k('12:00:01.000000000', '2026-12-07 12:00:01.000\tERROR\t/app/dist/messaging/kafka-api.js:77\t'
                            'Exception while handling message with correlation id 8c1d9f2e-0a1b-4c2d-9e3f-0123456789ab'),
    k('12:00:01.000000100', 'error stack:'),
    k('12:00:01.000000200', '  • kafka-api.js\thandleMessage'),
    k('12:00:01.000000300', '\t/app/dist/messaging/kafka-api.js:70'),
    k('12:00:02.000000000', '{"level":"ERROR","timestamp":"2026-12-07T12:00:02.000Z","logger":"kafkajs",'
                            '"message":"[Connection] Connection timeout","broker":"kafka:9092"}'),
]
NEXTJS = [
    k('12:00:00.000000000', '[2026-12-07T12:00:00.000Z] GET /3f2a9c1d-1111-4222-8333-444455556666'),
    k('12:00:00.100000000', 'WARN: Profile presentation not found with id 3f2a9c1d-1111-4222-8333-444455556666'),
    k('12:00:00.200000000', 'ERROR: Error retrieving profile presentation with id 3f2a9c1d-1111-4222-8333-444455556666 '
                            'TypeError: fetch failed'),
    k('12:00:00.200000100', '    at async ProfilePresentationPage (/app/.next/server/app/[profile-presentation-id]/page.js:1:2345)'),
    k('12:00:00.200000200', '    at node:internal/deps/undici/undici:13502:13'),
    k('12:00:00.300000000', '[2026-12-07T12:00:00.300Z] profile-picture presentationId=abc size=12.0KB rss=150.2MB'),
    k('12:00:00.400000000', ' ⨯ Error: Failed to find Server Action "00ab12cd34". This request might be from an older deployment.'),
    k('12:00:00.500000000', 'INFO: Access expired with total sharing days 14 for presentation id 1'),
]


def ontleed(formaat, regels):
    gelezen, fouten = logs.regels_lezen('\n'.join(regels))
    assert not fouten, fouten
    return parsers.ontleden(formaat, gelezen)


class Parsers(unittest.TestCase):
    def test_spring(self):
        entries, herkend = ontleed('spring', SPRING)
        self.assertEqual(herkend, 3)
        self.assertEqual([e.level for e in entries], ['INFO', 'ERROR', 'WARN'])
        fout = entries[1]
        self.assertEqual(fout.logger, 'o.a.c.c.C.[.[.[/].[dispatcherServlet]')
        self.assertEqual(len(fout.regels), 5)
        self.assertEqual(parsers.bovenste_frame(fout, EIGEN), 'nl.pompkracht.cata.kandidaat.KandidaatService.lambda$zoek$<n>')
        self.assertEqual(entries[2].logger, 'n.p.cata.sync.Synchronisatie')  # oude opmaak zonder [app]

    def test_logback(self):
        entries, herkend = ontleed('logback', LOGBACK)
        self.assertEqual((herkend, [e.level for e in entries]), (2, ['INFO', 'ERROR']))
        self.assertEqual(parsers.bovenste_frame(entries[1], EIGEN), 'nl.pompkracht.notifications.integration.Smtp.send')

    def test_tslog_en_kafkajs(self):
        entries, herkend = ontleed('tslog', TSLOG)
        self.assertEqual(herkend, 3)  # de INFO met kleurcodes telt ook
        self.assertEqual([e.level for e in entries], ['INFO', 'ERROR', 'ERROR'])
        self.assertEqual(entries[2].logger, 'kafkajs')
        id_, velden = parsers.fingerprint('rostering-api', entries[1], EIGEN)
        self.assertEqual(velden['logger'], '/app/dist/messaging/kafka-api.js')
        self.assertEqual(velden['bericht'], 'Exception while handling message with correlation id <uuid>')
        self.assertEqual(velden['frame'], '/app/dist/messaging/kafka-api.js')

    def test_nextjs(self):
        entries, herkend = ontleed('nextjs', NEXTJS)
        self.assertEqual([e.level for e in entries], ['WARN', 'ERROR', 'ERROR', 'INFO'])
        self.assertEqual(len(entries[1].regels), 3)  # requestlog daarna hoort er niet bij
        self.assertEqual(entries[2].logger, 'next.js')
        self.assertEqual(parsers.fingerprint('ppu', entries[1], EIGEN)[1]['frame'],
                         'async ProfilePresentationPage (/app/.next/server/app/[profile-presentation-id]/page.js)')

    def test_normalisatie_geeft_dezelfde_fingerprint(self):
        a = parsers.Entry('WARN', '', 'Profile presentation not found with id 3f2a9c1d-1111-4222-8333-444455556666')
        b = parsers.Entry('WARN', '', 'Profile presentation not found with id 9e8d7c6b-aaaa-4bbb-8ccc-ddddeeeeffff')
        c = parsers.Entry('WARN', '', 'Profile presentation not found with id Xy12abCD34efGH56ij78')
        self.assertEqual(parsers.fingerprint('ppu', a, EIGEN)[0], parsers.fingerprint('ppu', b, EIGEN)[0])
        self.assertEqual(parsers.fingerprint('ppu', a, EIGEN)[1]['bericht'].replace('<uuid>', '<id>'),
                         parsers.fingerprint('ppu', c, EIGEN)[1]['bericht'])
        self.assertEqual(parsers.normaliseren('Duurde 5321 ms om 2026-12-07T13:00:01.2+01:00 voor a@b.nl, hash deadbeef12'),
                         'Duurde <n> ms om <tijd> voor <email>, hash <hex>')

    def test_regelnummer_telt_niet(self):
        a, _ = ontleed('spring', SPRING)
        andere = [r.replace('KandidaatService.java:142', 'KandidaatService.java:150') for r in SPRING]
        b, _ = ontleed('spring', andere)
        self.assertEqual(parsers.fingerprint('cata', a[1], EIGEN)[0], parsers.fingerprint('cata', b[1], EIGEN)[0])

    def test_onbekend_formaat(self):
        self.assertEqual(ontleed('spring', LOGBACK)[1], 0)

    def test_tijd(self):
        self.assertEqual(logs.tijd_lezen('2026-12-07T12:00:01.2Z') % logs.NS, 200000000)
        self.assertEqual(logs.tijd_schrijven(logs.tijd_lezen('2026-12-07T12:00:01.999999999Z')), '2026-12-07T12:00:01Z')
        self.assertEqual(logs.tijd_lezen('2026-12-07T13:00:01+01:00'), logs.tijd_lezen('2026-12-07T12:00:01Z'))
        with self.assertRaises(ValueError):
            logs.tijd_lezen('2026-12-07 12:00:01')
        self.assertEqual(logs.regels_lezen('zonder tijd\n')[1], ['zonder tijd'])

    def test_veilige_namen(self):
        with self.assertRaises(ValueError):
            logs.logs_commando('prd-1', 'pod; rm -rf /', 'c')
        self.assertEqual(logs.logs_commando('prd-1', 'cata-1', 'web-app', logs.tijd_lezen('2026-12-07T12:00:01.5Z'), True),
                         'sudo -n k3s kubectl logs -n prd-1 cata-1 -c web-app --timestamps '
                         '--since-time=2026-12-07T12:00:01Z --previous')


class Echt(unittest.TestCase):
    """Regels uit de echte logs van productie."""

    def test_tijd_in_tijdzone_van_de_node(self):
        regels, fouten = logs.regels_lezen('2026-12-01T15:51:59.823358005+01:00 x\n')
        self.assertEqual((fouten, regels[0][0]), ([], logs.tijd_lezen('2026-12-01T14:51:59.823358005Z')))
        self.assertEqual(logs.tijd_lezen('2026-07-01T15:00:00+02:00'), logs.tijd_lezen('2026-07-01T13:00:00Z'))

    def test_overgang_naar_wintertijd(self):
        # 25-10-2026: om 03:00 zomertijd gaat de klok naar 02:00 wintertijd; 02:30 komt twee keer voor.
        eerste = logs.tijd_lezen('2026-10-25T02:30:00.000000001+02:00')
        tweede = logs.tijd_lezen('2026-10-25T02:30:00.000000001+01:00')
        self.assertEqual(tweede - eerste, 3600 * logs.NS)
        self.assertNotEqual(logs.sleutel('p', 'c', eerste, 'x'), logs.sleutel('p', 'c', tweede, 'x'))
        self.assertEqual(logs.tijd_schrijven(tweede), '2026-10-25T01:30:00Z')

    def test_spring_afgekapte_threadnaam(self):
        regels = ['2026-12-01T15:51:59.823358005+01:00 2026-12-01T14:51:59.823Z  INFO 1 --- [Pompkracht-ATS] '
                  '[agaProcessor]-0] o.a.e.TrackingEventProcessor             : Worker assigned to segment Segment[0/0]',
                  '2026-12-03T13:38:39.760239811+01:00 2026-12-03T12:38:39.731Z ERROR 1 --- [nio-8080-exec-1] '
                  'o.a.c.c.C.[.[.[/].[dispatcherServlet]    : Servlet.service() for servlet [dispatcherServlet] '
                  'in context with path [] threw exception',
                  '2026-12-03T13:38:39.760276004+01:00 ',
                  '2026-12-03T13:38:39.760280071+01:00 org.springframework.security.authentication.'
                  'AuthenticationServiceException: An error occurred while attempting to decode the Jwt',
                  '2026-12-03T13:38:39.760304775+01:00 \tat org.springframework.security.oauth2.server.resource.'
                  'authentication.JwtAuthenticationProvider.getJwt(JwtAuthenticationProvider.java:109) ~[x.jar:7.1.2]']
        entries, herkend = parsers.ontleden('spring', logs.regels_lezen('\n'.join(regels))[0])
        self.assertEqual([(e.level, e.logger) for e in entries],
                         [('INFO', 'o.a.e.TrackingEventProcessor'), ('ERROR', 'o.a.c.c.C.[.[.[/].[dispatcherServlet]')])
        self.assertEqual(len(entries[1].regels), 4)

    def test_tslog_productie(self):
        regels = ['2026-12-01T15:57:56.623073444+01:00 2026-12-01 14:57:56.622\tERROR\tdist/server.js:58\tThis '
                  'operation has been blocked as a potential Cross-Site Request Forgery (CSRF).',
                  '2026-12-01T15:36:51.832634728+01:00 (node:1) TimeoutNegativeWarning: -1796135811832 is a negative number.']
        entries, herkend = parsers.ontleden('tslog', logs.regels_lezen('\n'.join(regels))[0])
        self.assertEqual((herkend, entries[0].level), (1, 'ERROR'))
        self.assertEqual(parsers.fingerprint('rostering-api', entries[0], EIGEN)[1]['logger'], 'dist/server.js')

    def test_notifications_drie_formaten(self):
        regels = ['2026-12-04T01:32:18.812+01:00 2026-12-04 00:32:18.812 [esdb-client-b1f3a209] INFO  '
                  'i.kurrent.dbclient.ConnectionService - Connection to endpoint [kurrentdb-notifications:2113] created ',
                  '2026-12-04T01:32:18.900+01:00 \tsasl.login.class = null',
                  '2026-12-04T01:32:19.193131057+01:00 Dec 04, 2026 12:32:19 AM io.opentelemetry.common.impl.'
                  'ApiUsageLogger logUsageIssue',
                  '2026-12-04T01:32:19.193174354+01:00 WARNING: OpenTelemetry API usage issue detected.',
                  '2026-12-04T01:33:08.420+01:00 timestamp=2026-12-04T00:33:08.420669307Z level=WARN '
                  'thread=#zio-fiber-1 message="SSE stream \\"x\\" failed for recipient '
                  'c9d6f08b-d75a-442f-803e-24dcc2f39b16" location=nl.pompkracht.notifications.Sse.stream '
                  'file=Sse.scala line=56']
        entries, herkend = parsers.ontleden(['logback', 'logfmt', 'jul'], logs.regels_lezen('\n'.join(regels))[0])
        self.assertEqual([(e.level, e.logger) for e in entries],
                         [('INFO', 'i.kurrent.dbclient.ConnectionService'),
                          ('WARN', 'io.opentelemetry.common.impl.ApiUsageLogger'),
                          ('WARN', 'nl.pompkracht.notifications.Sse.stream')])
        self.assertEqual(len(entries[0].regels), 2)  # de kafka-configuratie hoort bij de INFO
        self.assertEqual(parsers.normaliseren(entries[2].bericht), 'SSE stream "x" failed for recipient <uuid>')
        with self.assertRaises(ValueError):
            parsers.formaten_van(['nextjs', 'spring'])

    def test_nextjs_requestlog_en_eigen_fouten(self):
        regels = ['2026-12-06T14:27:15.649+01:00 [2026-12-06T13:27:15.649Z] GET /api/health/live',
                  '2026-12-06T14:27:19.607+01:00 [2026-12-06T13:27:19.607Z] POST /',
                  '2026-12-06T14:27:19.608+01:00 Error: The Server Reference ID did not match the expected format. '
                  'Received "x".',
                  '2026-12-06T14:27:19.609+01:00 Read more: https://nextjs.org/docs/messages/failed-to-find-server-action',
                  '2026-12-06T14:27:19.610+01:00     at Object.get (.next/server/chunks/[root-of-the-server]'
                  '__15bjnu5yieigz._.js:2:2682)',
                  '2026-12-06T14:27:19.630+01:00 [2026-12-06T13:27:19.630Z] POST /']
        entries, herkend = parsers.ontleden('nextjs', logs.regels_lezen('\n'.join(regels))[0])
        self.assertEqual(herkend, 4)  # drie regels requestlog en de fout
        self.assertEqual([(e.level, e.logger, len(e.regels)) for e in entries], [('ERROR', 'next.js', 3)])
        _, velden = parsers.fingerprint('profile-presentation-ui', entries[0], EIGEN)
        self.assertEqual(velden['frame'], 'Object.get (.next/server/chunks/[root-of-the-server]__<hash>._.js)')
        alleen_requestlog, herkend = parsers.ontleden('nextjs', logs.regels_lezen(regels[0])[0])
        self.assertEqual((alleen_requestlog, herkend), ([], 1))  # geen 'logformaat niet herkend'

    def test_eigen_normalisatie(self):
        # Zoals in data/loes/config.json: paden van scanners worden <id>, echte presentaties (uuid) niet.
        config = loes_runner.config_lezen(loes_runner.CONFIG)
        extra = config['apps']['profile-presentation-ui']['normalisaties']
        bericht = 'No verification code found in query parameters with presentation id %s'

        def fp(i):
            return parsers.fingerprint('profile-presentation-ui', parsers.Entry('WARN', '', bericht % i), EIGEN, extra)

        scanners = {fp(i)[0] for i in ('.env', 'local-config%252ephp', 'BDKR28WP.php',
                                       '3f2a9c1d-1111-4222-8333-444455556666.html')}
        echt = {fp(i)[0] for i in ('3f2a9c1d-1111-4222-8333-444455556666', '9E8D7C6B-AAAA-4BBB-8CCC-DDDDEEEEFFFF')}
        self.assertEqual((len(scanners), len(echt)), (1, 1))
        self.assertNotEqual(scanners, echt)
        self.assertEqual(scanners, {'5262d2e1df5a'})  # de genegeerde fingerprint van de scanners
        self.assertTrue(fp('3f2a9c1d-1111-4222-8333-444455556666')[1]['bericht'].endswith('presentation id <uuid>'))

    def test_server_reference_id_van_scanners(self):
        # Zoals in data/loes/config.json: elk verzonnen Server Action-ID geeft dezelfde fingerprint.
        config = loes_runner.config_lezen(loes_runner.CONFIG)
        extra = config['apps']['profile-presentation-ui']['normalisaties']

        def fp(i):
            regels = ['2026-12-14T08:58:22.024+01:00 Error: The Server Reference ID did not match the expected '
                      'format. Received "%s".' % i,
                      '2026-12-14T08:58:22.025+01:00     at Object.get (.next/server/chunks/[root-of-the-server]'
                      '__15bjnu5yieigz._.js:2:2682)']
            entries, _ = parsers.ontleden('nextjs', logs.regels_lezen('\n'.join(regels))[0])
            return parsers.fingerprint('profile-presentation-ui', entries[0], EIGEN, extra)[0]

        self.assertEqual({fp(i) for i in ('x', 'z34fdde3ab', 'abc', '')}, {'166f608a59de'})  # genegeerd

    def test_server_action_met_verkeerde_origin(self):
        # Next.js logt de oorzaak zonder level, vlak voor de algemene fout, die ook van scanners komt.
        oorzaken = ['`x-forwarded-host` header with value `a.example` does not match `origin` header with value '
                    '`b.example` from a forwarded Server Actions request. Aborting the action.',
                    '`host` header with value `a.example` does not match `origin` header with value '
                    '`b.example` from a forwarded Server Actions request. Aborting the action.',
                    '`x-forwarded-host` or `host` headers are not provided. One of these is needed to compare the '
                    '`origin` header from a forwarded Server Actions request. Aborting the action.']
        fps = set()
        for oorzaak in oorzaken:
            entries, herkend = ontleed('nextjs', [
                k('12:00:00.000000000', oorzaak),
                k('12:00:00.100000000', 'Error: Invalid Server Actions request.'),
                k('12:00:00.100000100', '    at ignore-listed frames')])
            self.assertEqual(herkend, 2)
            self.assertEqual([(e.level, e.logger, len(e.regels)) for e in entries],
                             [('ERROR', 'next.js', 1), ('ERROR', 'next.js', 2)])
            self.assertEqual(entries[0].bericht, oorzaak)
            oorzaak_fp, fout_fp = [parsers.fingerprint('profile-presentation-ui', e, EIGEN)[0] for e in entries]
            self.assertEqual(fout_fp, '756b35b0b4a0')  # afgehandeld, dus de oorzaak moet een eigen melding geven
            fps.add(oorzaak_fp)
        self.assertEqual(len(fps), 3)
        self.assertNotIn('756b35b0b4a0', fps)

    def test_podnaam_van_jobrunr(self):
        # Zoals in data/loes/config.json: JobRunr noemt de pod, en die heeft na elke herstart een andere naam.
        config = loes_runner.config_lezen(loes_runner.CONFIG)
        extra = config['apps']['insights']['normalisaties']

        def fps(pod, server):
            berichten = ['An unrecoverable error occurred. Shutting down BackgroundJobServer (%s - %s)...',
                         'Error when signalling that BackgroundJobServer (%s - %s) stopped']
            return sorted(parsers.fingerprint('insights', parsers.Entry(
                'ERROR', 'org.jobrunr.server.ServerZooKeeper', b % (pod, server)), EIGEN, extra)[0] for b in berichten)

        oud = fps('web-app-insights-fbd54c44-x8zzv', 'c4491f27-7469-4cdf-9d6e-f23ccf5a5b1c')
        self.assertEqual(oud, fps('web-app-insights-85d9b46b66-vcsvk', '638e20c8-d30d-48ad-b289-16f4d836c386'))
        self.assertEqual(oud, ['594b089d1027', '7b83a9d3d8c0'])  # afgehandeld


CONFIG = {'server': 'x', 'namespace': 'prd-1', 'overlap_minuten': 5, 'eigen_pakketten': EIGEN,
          'apps': {'cata': {'release': 'web-app-cata', 'formaat': 'spring', 'repo': 'cata', 'normalisaties': []},
                   'ppu': {'release': 'profile-presentation-ui', 'formaat': 'nextjs', 'repo': 'profile-presentation-ui',
                           'normalisaties': []}}}


def pod(naam, release, container, herstarts=0):
    return {'metadata': {'name': naam, 'labels': {logs.LABEL: release}},
            'spec': {'containers': [{'name': container}]},
            'status': {'containerStatuses': [{'name': container, 'restartCount': herstarts}]}}


def bron(pods, logs_):
    return logs.BestandBron({'pods': {'items': pods}, 'logs': {k: '\n'.join(v) for k, v in logs_.items()}})


def draai(b, status):
    run, fout = loes_runner.ophalen(b, CONFIG, status)
    assert fout is None, fout
    fps, per_uur = loes_runner.fingerprints(run, CONFIG)
    nieuw = loes_runner.nieuwe_fingerprints(fps, {}, status)
    return run, fps, nieuw, loes_runner.status_bijwerken(status, run, fps, {}), per_uur


class Runs(unittest.TestCase):
    LEEG = {'containers': {}, 'fingerprints': {}}

    def test_overlap_zonder_dubbelen(self):
        pods = [pod('cata-1', 'web-app-cata', 'web-app'), pod('ppu-1', 'profile-presentation-ui', 'ppu')]
        run, fps, nieuw, status, per_uur = draai(bron(pods, {'cata-1/web-app': SPRING, 'ppu-1/ppu': NEXTJS}), self.LEEG)
        self.assertEqual(len(nieuw), 5)  # cata ERROR en WARN, ppu WARN, ERROR en ⨯
        self.assertEqual(sum(fp['aantal'] for fp in fps.values()), 5)
        self.assertEqual(per_uur, {'2026-12-07T12Z': {fp: 1 for fp in fps}})
        self.assertEqual(run.problemen, [])
        # Volgende run: dezelfde regels (de overlap) en één nieuwe herhaling van de WARN.
        meer = SPRING + [k('12:03:00.000000000', '2026-12-07T13:03:00.000+01:00  WARN 1 --- [cata] [   scheduling-1] '
                                                 'n.p.cata.sync.Synchronisatie : Synchronisatie van 9 items duurde 12 ms')]
        run2, fps2, nieuw2, status2, _ = draai(bron(pods, {'cata-1/web-app': meer, 'ppu-1/ppu': NEXTJS}), status)
        self.assertEqual(nieuw2, [])
        self.assertEqual([fp['aantal'] for fp in fps2.values()], [1])
        self.assertEqual(run2.per_app['cata']['regels'], 1)
        warn = next(iter(fps2))
        self.assertEqual(status2['fingerprints'][warn]['totaal'], 2)

    def test_gemiste_run_haalt_in_vanaf_laatste_regel(self):
        pods = [pod('cata-1', 'web-app-cata', 'web-app')]
        _, _, _, status, _ = draai(bron(pods, {'cata-1/web-app': SPRING[:1]}), self.LEEG)
        later = SPRING[:1] + [k('15:%02d:00.000000000' % m, '2026-12-07T16:%02d:00.000+01:00 ERROR 1 --- [cata] '
                                '[x] n.p.cata.Iets : Nieuw probleem %d' % (m, m)) for m in range(3)]
        b = bron(pods, {'cata-1/web-app': later})
        with mock.patch.object(b, 'logs', wraps=b.logs) as aanroep:
            run, fps, nieuw, _, _ = draai(b, status)
        sinds = aanroep.call_args.args[3]
        self.assertEqual(logs.tijd_schrijven(sinds), '2026-12-07T11:55:00Z')  # laatste regel min 5 minuten
        self.assertEqual((len(nieuw), run.per_app['cata']['regels'], run.per_app['cata']['ERROR']), (1, 3, 3))

    def test_pod_weg_nieuwe_pod_en_herstart(self):
        pods = [pod('cata-1', 'web-app-cata', 'web-app'), pod('ppu-1', 'profile-presentation-ui', 'ppu')]
        _, _, _, status, _ = draai(bron(pods, {'cata-1/web-app': SPRING[:1], 'ppu-1/ppu': NEXTJS[:1]}), self.LEEG)
        pods2 = [pod('cata-2', 'web-app-cata', 'web-app'), pod('ppu-1', 'profile-presentation-ui', 'ppu', herstarts=1)]
        logs2 = {'cata-2/web-app': SPRING, 'ppu-1/ppu': NEXTJS[:1], 'ppu-1/ppu/vorige': NEXTJS}
        run, fps, nieuw, status2, _ = draai(bron(pods2, logs2), status)
        self.assertEqual(len(run.gemist), 1)
        self.assertIn('cata-1/web-app', run.gemist[0])
        self.assertEqual(len(nieuw), 5)  # cata-2 helemaal opgehaald, de vorige instantie van ppu ook
        self.assertEqual(sorted(status2['containers']), ['cata-2/web-app', 'ppu-1/ppu'])
        self.assertEqual(status2['containers']['ppu-1/ppu']['herstarts'], 1)

    def test_problemen(self):
        pods = [pod('cata-1', 'web-app-cata', 'web-app')]
        run, _, _, status, _ = draai(bron(pods, {'cata-1/web-app': LOGBACK}), self.LEEG)
        self.assertEqual(run.problemen, ['ppu: geen pods', 'cata: logformaat niet herkend'])
        run, _, _, status2, _ = draai(bron(pods, {}), status)
        self.assertIn('cata: logs niet op te halen', run.problemen)
        self.assertEqual(status2['containers'], status['containers'])  # oude stand blijft

    def test_pods_niet_op_te_halen(self):
        class Kapot:
            def pods(self, *a):
                return 255, '', 'ssh: connect to host x: Operation timed out'
        self.assertEqual(loes_runner.ophalen(Kapot(), CONFIG, self.LEEG)[0], None)

    def test_negeren_vraagt_een_reden(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'negeren.json'
            path.write_text(json.dumps([{'fingerprint': 'abc', 'reden': ' '}]))
            with self.assertRaises(ValueError):
                loes_runner.negeren_lezen(path)


class LogUitlezen(unittest.TestCase):
    def test_permission_denied_met_tekst(self):
        events = [
            {'type': 'system', 'subtype': 'permission_denied', 'tool_name': 'Bash', 'message': 'Permission denied'},
            {'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': 't1', 'name': loes_runner.SEND}]}},
            {'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': 't1', 'is_error': False}]}},
            {'type': 'result', 'is_error': False, 'result': 'LOES_STATUS: done'},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / 'log.jsonl'
            log.write_text('\n'.join(json.dumps(e) for e in events) + '\nstderr-regel\n')
            result, mails = loes_runner.log_uitlezen(log)
        self.assertEqual((result['result'], mails), ('LOES_STATUS: done', [True]))


class Sessies(unittest.TestCase):
    """De runner als geheel, met --invoer en een tijdelijke statusmap; de sessie met Loes is nagemaakt."""

    def main(self, tmp, invoer, negeren, gelukt=True, afgehandeld=()):
        (Path(tmp) / 'negeren.json').write_text(json.dumps(negeren))
        (Path(tmp) / 'afgehandeld.json').write_text(json.dumps(list(afgehandeld)))
        (Path(tmp) / 'config.json').write_text(json.dumps(CONFIG))
        (Path(tmp) / 'invoer.json').write_text(json.dumps(invoer))
        sessie = mock.Mock(return_value=(gelukt, 'melding' if gelukt else 'geen mail verstuurd', {'notitie': 'x'}))
        argv = ['loes_runner.py', '--invoer', str(Path(tmp) / 'invoer.json'), '--status', str(Path(tmp) / 'status')]
        with mock.patch.object(loes_runner, 'NEGEREN', Path(tmp) / 'negeren.json'), \
                mock.patch.object(loes_runner, 'AFGEHANDELD', Path(tmp) / 'afgehandeld.json'), \
                mock.patch.object(loes_runner, 'CONFIG', Path(tmp) / 'config.json'), \
                mock.patch.object(loes_runner, 'LOCK', Path(tmp) / 'lock'), \
                mock.patch.object(loes_runner, 'loes_starten', sessie), \
                mock.patch.object(loes_runner.agentruns, 'melden'), \
                mock.patch.object(sys, 'argv', argv), redirect_stdout(io.TextIOWrapper(io.BytesIO())), \
                self.assertRaises(SystemExit):
            loes_runner.main()
        return sessie

    def invoer(self, regels):
        return {'pods': {'items': [pod('cata-1', 'web-app-cata', 'web-app'),
                                   pod('ppu-1', 'profile-presentation-ui', 'ppu')]},
                'logs': {'cata-1/web-app': '\n'.join(regels), 'ppu-1/ppu': NEXTJS[0]}}

    def test_een_sessie_en_daarna_niet(self):
        with tempfile.TemporaryDirectory() as tmp:
            eerste = self.main(tmp, self.invoer(SPRING), [])
            self.assertEqual(eerste.call_count, 1)
            self.assertEqual(len(eerste.call_args.args[1]), 2)  # beide fingerprints in één sessie
            self.assertEqual(self.main(tmp, self.invoer(SPRING), []).call_count, 0)
            tellingen = (Path(tmp) / 'status/tellingen.jsonl').read_text().splitlines()
            self.assertEqual(len(tellingen), 2)

    def test_genegeerd_start_nooit_een_sessie(self):
        entries, _ = ontleed('spring', SPRING)
        negeren = [{'fingerprint': parsers.fingerprint('cata', e, EIGEN)[0], 'reden': 'test'} for e in entries[1:]]
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(self.main(tmp, self.invoer(SPRING), negeren).call_count, 0)

    def openstaand(self, tmp, negeren=(), afgehandeld=()):
        status = json.loads((Path(tmp) / 'status/status.json').read_text())
        return [fp for fp, _ in loes_runner.openstaand(status, {r['fingerprint']: r for r in negeren},
                                                        {r['fingerprint']: r for r in afgehandeld})]

    def test_gemeld_blijft_openstaan_tot_afgehandeld(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.main(tmp, self.invoer(SPRING), [])
            status = json.loads((Path(tmp) / 'status/status.json').read_text())
            fps = sorted(status['fingerprints'])
            self.assertEqual([status['fingerprints'][fp]['melding'] for fp in fps], ['x', 'x'])  # de notitie van de nagemaakte sessie
            self.main(tmp, self.invoer(SPRING), [])  # volgende run: niets nieuw, maar nog open
            self.assertEqual(sorted(self.openstaand(tmp)), fps)
            negeren = [{'fingerprint': fps[0], 'reden': 'ruis'}]
            afgehandeld = [{'fingerprint': fps[1], 'notitie': 'issue PKI-1'}]
            self.assertEqual(self.openstaand(tmp, negeren), [fps[1]])
            self.assertEqual(self.openstaand(tmp, negeren, afgehandeld), [])

    def test_zowel_genegeerd_als_afgehandeld(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'afgehandeld.json'
            path.write_text(json.dumps([{'fingerprint': 'abc', 'notitie': 'issue'}]))
            with self.assertRaises(ValueError):
                loes_runner.afgehandeld_lezen(path, {'abc': {'fingerprint': 'abc', 'reden': 'ruis'}})
            path.write_text(json.dumps([{'fingerprint': 'def', 'notitie': ''}]))
            with self.assertRaises(ValueError):
                loes_runner.afgehandeld_lezen(path, {})

    def test_mislukte_sessie_probeert_opnieuw(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(self.main(tmp, self.invoer(SPRING), [], gelukt=False).call_count, 1)
            self.assertFalse((Path(tmp) / 'status/status.json').exists())
            self.assertEqual(self.main(tmp, self.invoer(SPRING), []).call_count, 1)


if __name__ == '__main__':
    unittest.main()
