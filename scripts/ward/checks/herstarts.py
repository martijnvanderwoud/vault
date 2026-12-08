"""Herstartcheck: herstarts van containers in het productiecluster, elk uur (PKI-1172).

Elk uur `sudo -n k3s kubectl get pods -A -o json` op de server-node van het cluster (`server` in de
referentie), over SSH, zoals de check `pvc`. `restartCount` telt over het hele leven van een pod, dus
de check kijkt naar de toename sinds de vorige run. Daarvoor houdt hij een geschiedenis bij (de
runner bewaart die in `~/.ward/status/herstarts-geschiedenis.json`): per container de laatst geziene
`restartCount`, en elke herstart die hij gezien heeft, met tijd, reden en exitcode. Kubernetes bewaart
alleen de laatste beëindiging van een container: herstart een container twee keer tussen twee runs,
dan is de reden van de eerste verloren. Die herstart telt dan als `reden verloren`, nooit stil.

Een herstart heet naar wat stabiel is: namespace, workload (de eigenaar van de pod, niet de podnaam),
container, reden en exitcode, zoals `kube-system/openstack-cloud-controller-manager/
openstack-cloud-controller-manager/Error/1`. Die sleutel is ook het subject van een bevinding, zodat
elke bevinding een eigen subject heeft en de fingerprint alleen verandert bij een nieuwe herstart.

- **Bekende herstarts** staan in de referentie (`bekend`), elk met een reden, een logpatroon, een
  maximum en een periode. Tot het maximum: niets. Erboven: `warn`, fingerprint `boven verwacht`,
  zonder aantal.
- **Elke nieuwe bekende herstart wordt gecontroleerd:** de check haalt meteen de laatste regels van
  de vorige instantie op (`kubectl logs --previous`, ze zijn weg na de volgende herstart) en zoekt het
  patroon (`log`, een reguliere expressie, zonder onderscheid tussen hoofd- en kleine letters). Staat
  het er niet in, of zijn de logs niet op te halen, dan is het `warn`, fingerprint `niet bevestigd`
  met de tijd: dezelfde sleutel zegt alleen dat de exitcode gelijk is, niet de oorzaak.
- **Onbekende herstarts** zijn altijd `warn`, met de tijd van de laatste in de fingerprint: elke
  nieuwe is een nieuwe melding. Zo ook een herstart met een verloren reden, en een herstart die niet
  aan een workload toe te schrijven is.
- **`OOMKilled`** is altijd `warn`, ook als de sleutel bekend is, met de tijd in de fingerprint.
- **Een golf** (herstarts in minstens `golf.workloads` workloads, met telkens hooguit `golf.minuten`
  ertussen) is één
  bevinding op subject `golf`, niet een per container. De herstarts in een golf tellen verder niet
  mee, behalve een `OOMKilled`.
- **Herstel:** een bevinding is weg na 24 uur zonder nieuwe herstart van die sleutel (of golf).
- Subject `<cluster>` (de clusternaam): `ok` met een samenvatting, of `warn` als de server-node niet
  antwoordt of de uitvoer niet te lezen is. Dan beoordeelt de check de geschiedenis zonder nieuwe
  gegevens, zodat bestaande bevindingen niet onterecht als herstel gelden.

De eerste run (nog geen geschiedenis) legt alleen de huidige tellers vast en geeft een inventaris
van alle containers met herstarts terug; de runner schrijft die in `meldingen/`, zonder sessie met
Ward. Daaruit kies ik met de hand de bekende herstarts voor de referentie.

De details beginnen met de fingerprint, daarna `` | `` en de informatie, zoals bij `pvc`.
"""
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone

import ssh

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                                'loes'))
import logs  # noqa: E402  (scripts/loes/logs.py: tijden van kubectl lezen)

NAAM = 'herstarts'
GESCHIEDENIS = True  # check(hosts, referentie, vorige) geeft (uitkomsten, geschiedenis, inventaris)
KUBECTL = 'sudo -n k3s kubectl get pods -A -o json'
SCHEIDING = ' | '
HERSTEL = timedelta(hours=24)
BEWAREN = timedelta(days=31)  # zo lang blijven herstarts in de geschiedenis
PERIODE = re.compile(r'^([1-9][0-9]*)([hd])$')
MAX_PERIODE = timedelta(days=30)
GOLF = 'golf'
VERLOREN = '?'  # reden van een herstart waarvan Kubernetes de beëindiging niet meer heeft
STAART = 300  # regels van de vorige instantie waarin het logpatroon moet staan


# --- Tijd ----------------------------------------------------------------------------------------

def tijd_lezen(tekst):
    """Een tijd van kubectl (`2026-12-01T04:19:03Z`) als datetime in UTC."""
    ns = logs.tijd_lezen(tekst)
    return datetime.fromtimestamp(ns // logs.NS, tz=timezone.utc)


def iso(moment):
    return moment.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def lokaal(moment):
    """Lokale tijd op de minuut, voor fingerprints en details."""
    return moment.astimezone().strftime('%Y-%m-%d %H:%M')


def periode_lezen(tekst):
    m = PERIODE.match(str(tekst))
    if not m:
        raise ValueError('herstarts: periode %r niet te lezen, verwacht zoals 7d of 12h' % (tekst,))
    duur = timedelta(**{'hours' if m.group(2) == 'h' else 'days': int(m.group(1))})
    if duur > MAX_PERIODE:
        raise ValueError('herstarts: periode %s langer dan %d dagen (zo lang blijft de geschiedenis)' % (
            tekst, MAX_PERIODE.days))
    return duur


# --- Referentie ----------------------------------------------------------------------------------

def referentie_lezen(referentie):
    """De referentie gecontroleerd: een bekende herstart zonder reden laat de runner falen."""
    for veld in ('cluster', 'server', 'golf', 'bekend'):
        if veld not in referentie:
            raise ValueError('herstarts: %s ontbreekt in de referentie' % veld)
    golf = referentie['golf']
    if not (isinstance(golf.get('workloads'), int) and golf['workloads'] >= 2
            and isinstance(golf.get('minuten'), int) and golf['minuten'] >= 1):
        raise ValueError('herstarts: golf moet workloads (>= 2) en minuten (>= 1) hebben: %r' % (golf,))
    bekend = {}
    for sleutel, waarde in referentie['bekend'].items():
        if len(sleutel.split('/')) != 5:
            raise ValueError('herstarts: bekende herstart %r is geen namespace/workload/container/reden/exitcode'
                             % sleutel)
        if sleutel.split('/')[3] == 'OOMKilled':
            raise ValueError('herstarts: %s: OOMKilled wordt altijd gemeld en kan niet bekend zijn' % sleutel)
        if not str(waarde.get('reden') or '').strip():
            raise ValueError('herstarts: bekende herstart %s heeft geen reden' % sleutel)
        if not isinstance(waarde.get('max'), int) or waarde['max'] < 0:
            raise ValueError('herstarts: bekende herstart %s heeft geen geldig max' % sleutel)
        if not str(waarde.get('log') or '').strip():
            raise ValueError('herstarts: bekende herstart %s heeft geen logpatroon (log)' % sleutel)
        try:
            patroon = re.compile(waarde['log'], re.IGNORECASE)
        except re.error as e:
            raise ValueError('herstarts: logpatroon van %s niet te lezen: %s' % (sleutel, e)) from e
        bekend[sleutel] = dict(waarde, duur=periode_lezen(waarde.get('periode')), patroon=patroon)
    return {'cluster': referentie['cluster'], 'server': referentie['server'], 'golf': golf, 'bekend': bekend}


# --- Pods lezen ----------------------------------------------------------------------------------

def workload(item):
    """De naam van de workload van een pod, of None als die niet vast te stellen is. Een ReplicaSet
    van een Deployment heet `<deployment>-<pod-template-hash>`; een Job van een CronJob heet
    `<cronjob>-<geplande minuut>`."""
    meta = item['metadata']
    eigenaars = [o for o in meta.get('ownerReferences') or [] if o.get('controller')]
    if len(eigenaars) != 1:
        return None
    soort, naam = eigenaars[0]['kind'], eigenaars[0]['name']
    if soort in ('StatefulSet', 'DaemonSet'):
        return naam
    if soort == 'ReplicaSet':
        hash_ = (meta.get('labels') or {}).get('pod-template-hash')
        if hash_ and naam.endswith('-' + hash_):
            return naam[:-len(hash_) - 1]
        return None
    if soort == 'Job':
        m = re.match(r'^(.+)-[0-9]{8,}$', naam)
        return m.group(1) if m else naam
    return None


def pods_lezen(tekst):
    """[{uid, namespace, pod, workload, containers: [{naam, herstarts, laatste, limiet}]}] uit
    `kubectl get pods -A -o json`, met de gewone en de init-containers. `laatste` is de laatste
    beëindiging (reden, exitcode, tijd) of None. Een init-container die opnieuw draaide na een herstart
    van de pod, heeft geen `lastState`; dan telt zijn huidige `state.terminated`, met `startedAt` als
    tijd (toen draaide hij opnieuw). Een veld dat er moet zijn en ontbreekt, is een fout."""
    pods = []
    for item in json.loads(tekst)['items']:
        meta, spec, status = item['metadata'], item.get('spec') or {}, item.get('status') or {}
        limieten = {c['name']: ((c.get('resources') or {}).get('limits') or {}).get('memory')
                    for c in (spec.get('containers') or []) + (spec.get('initContainers') or [])}
        containers = []
        statussen = ([(s, False) for s in status.get('containerStatuses') or []]
                     + [(s, True) for s in status.get('initContainerStatuses') or []])
        for s, init in statussen:
            beeindigd = (s.get('lastState') or {}).get('terminated')
            tijd = beeindigd and beeindigd.get('finishedAt')
            if not tijd and init:
                beeindigd = (s.get('state') or {}).get('terminated')
                tijd = beeindigd and (beeindigd.get('startedAt') or beeindigd.get('finishedAt'))
            laatste = None
            if tijd:
                laatste = {'reden': beeindigd.get('reason') or 'zonder reden', 'exitcode': beeindigd.get('exitCode'),
                           'tijd': iso(tijd_lezen(tijd))}
            containers.append({'naam': s['name'], 'herstarts': int(s['restartCount']), 'laatste': laatste,
                               'limiet': limieten.get(s['name'])})
        pods.append({'uid': meta['uid'], 'namespace': meta['namespace'], 'pod': meta['name'],
                     'workload': workload(item), 'gestart': meta.get('creationTimestamp'), 'containers': containers})
    return pods


def sleutel(namespace, workload_, container, reden, exitcode):
    return '%s/%s/%s/%s/%s' % (namespace, workload_, container, reden, exitcode)


# --- Herstarts vinden ----------------------------------------------------------------------------

def tellers(pods):
    return {'%s/%s' % (p['uid'], c['naam']): {'pod': '%s/%s' % (p['namespace'], p['pod']), 'herstarts': c['herstarts']}
            for p in pods for c in p['containers']}


def herstarts_vinden(pods, vorige_tellers, nu):
    """(nieuwe herstarts, problemen): elke toename van `restartCount` sinds de vorige run. De laatste
    krijgt reden, exitcode en tijd van de laatste beëindiging; de eerdere zijn verloren (reden `?`,
    geen tijd, `gezien` is het moment van deze run)."""
    nieuw, problemen = [], []
    for p in pods:
        for c in p['containers']:
            id_ = '%s/%s' % (p['uid'], c['naam'])
            was = vorige_tellers.get(id_, {}).get('herstarts', 0)
            toename = c['herstarts'] - was
            if toename < 0:
                problemen.append('herstarts van %s/%s/%s gedaald van %d naar %d' % (
                    p['namespace'], p['pod'], c['naam'], was, c['herstarts']))
                continue
            if toename == 0:
                continue
            basis = {'namespace': p['namespace'], 'workload': p['workload'], 'pod': p['pod'],
                     'container': c['naam'], 'gezien': iso(nu)}
            laatste = c['laatste']
            verloren = toename - (1 if laatste else 0)
            for _ in range(verloren):
                nieuw.append(dict(basis, reden=VERLOREN, exitcode=None, tijd=None))
            if laatste:
                nieuw.append(dict(basis, reden=laatste['reden'], exitcode=laatste['exitcode'], tijd=laatste['tijd'],
                                  **({'limiet': c['limiet']} if laatste['reden'] == 'OOMKilled' else {})))
    return nieuw, problemen


def moment(herstart):
    return tijd_lezen(herstart['tijd'] or herstart['gezien'])


def wie(herstart):
    """De workload, of de pod als die niet toe te schrijven is."""
    return '%s/%s' % (herstart['namespace'], herstart['workload'] or herstart['pod'])


def golven_vinden(herstarts, golf):
    """[[herstart]]: groepen herstarts met een bekende tijd, met telkens hooguit `minuten` tussen twee
    opeenvolgende, in minstens `workloads` workloads. Gemeten vanaf de vorige herstart, niet vanaf de
    eerste: een node-herstart duurt soms langer dan `minuten` en blijft zo één golf."""
    met_tijd = sorted((h for h in herstarts if h['tijd']), key=moment)
    groepen, groep = [], []
    for h in met_tijd:
        if groep and moment(h) - moment(groep[-1]) > timedelta(minutes=golf['minuten']):
            groepen.append(groep)
            groep = []
        groep.append(h)
    if groep:
        groepen.append(groep)
    return [g for g in groepen if len({wie(h) for h in g}) >= golf['workloads']]


# --- Bekende herstarts controleren ---------------------------------------------------------------

def vorige_logs_commando(h):
    return logs.logs_commando(h['namespace'], h['pod'], h['container'], vorige=True) + ' --tail=%d' % STAART


def controleren(nieuw, instellingen, server):
    """Zet bij elke nieuwe herstart van een bekende sleutel `controle`: {'bevestigd': bool, 'regel': de
    regel met het patroon, of waarom niet}. Elke herstart een eigen aanroep, met de gedeelde SSH-lock;
    herstarts zijn zeldzaam."""
    for h in nieuw:
        bekend = instellingen['bekend'].get(subject_van(h)) if h['workload'] else None
        if bekend is None:
            continue
        returncode, stdout, stderr = ssh.op_alle([server], vorige_logs_commando(h))[server]
        if returncode != 0:
            h['controle'] = {'bevestigd': False, 'regel': 'logs niet op te halen (exit %d): %s' % (
                returncode, logs.laatste_regel(stderr, stdout))}
            continue
        gevonden = next((r for r in stdout.splitlines() if bekend['patroon'].search(r)), None)
        h['controle'] = ({'bevestigd': True, 'regel': gevonden.strip()[:300]} if gevonden else
                         {'bevestigd': False, 'regel': 'patroon %r niet in de laatste %d regels; laatste regel: %s' % (
                             bekend['log'], STAART, logs.laatste_regel(stdout))})


# --- Beoordelen ----------------------------------------------------------------------------------

def subject_van(h):
    if h['workload'] is None:
        return sleutel(h['namespace'], h['pod'], h['container'], h['reden'], h['exitcode'])
    return sleutel(h['namespace'], h['workload'], h['container'], h['reden'], h['exitcode'])


def bevinding(fingerprint_, informatie):
    return 'warn', '%s%s%s' % (fingerprint_, SCHEIDING, informatie)


def pods_tekst(lijst):
    return ', '.join(sorted({h['pod'] for h in lijst}))


def beoordelen(herstarts, instellingen, nu):
    """{subject: (uitkomst, details)} voor alles dat niet `ok` is, uit de geschiedenis van herstarts."""
    result = {}
    sinds = nu - HERSTEL
    golven = golven_vinden(herstarts, instellingen['golf'])
    in_golf = {id(h) for g in golven for h in g}
    recente_golven = [g for g in golven if moment(g[-1]) > sinds]
    if recente_golven:
        g = recente_golven[-1]
        result[GOLF] = bevinding('golf %s' % lokaal(moment(g[0])), '%d herstarts in %d workloads tussen %s en %s '
                                 '(%d golf/golven in 24 uur): %s' % (
                                     len(g), len({wie(h) for h in g}), lokaal(moment(g[0])), lokaal(moment(g[-1])),
                                     len(recente_golven), ', '.join(sorted({subject_van(h) for h in g}))))

    per_subject = {}
    for h in herstarts:
        per_subject.setdefault(subject_van(h), []).append(h)
    for subject, lijst in sorted(per_subject.items()):
        reden = lijst[0]['reden']
        if reden == 'OOMKilled':
            recent = [h for h in lijst if moment(h) > sinds]
        else:
            recent = [h for h in lijst if moment(h) > sinds and id(h) not in in_golf]
        if not recent:
            continue
        laatste = max(recent, key=moment)
        if reden == 'OOMKilled':
            result[subject] = bevinding('OOMKilled %s' % lokaal(moment(laatste)), '%d keer in 24 uur, geheugenlimiet %s, '
                                        'pod %s' % (len(recent), laatste.get('limiet') or 'geen', pods_tekst(recent)))
        elif lijst[0]['workload'] is None:
            result[subject] = bevinding('niet toe te schrijven, laatste %s' % lokaal(moment(laatste)),
                                        '%d keer in 24 uur; pod %s heeft geen workload (Deployment, StatefulSet, '
                                        'DaemonSet of Job) als eigenaar' % (len(recent), laatste['pod']))
        elif reden == VERLOREN:
            result[subject] = bevinding('reden verloren, laatste %s' % lokaal(moment(laatste)),
                                        '%d keer in 24 uur vaker herstart dan de laatste beëindiging laat zien, pod %s'
                                        % (len(recent), pods_tekst(recent)))
        elif subject not in instellingen['bekend']:
            result[subject] = bevinding('onbekend, laatste %s' % lokaal(moment(laatste)),
                                        '%d keer in 24 uur, pod %s' % (len(recent), pods_tekst(recent)))
        else:
            bekend = instellingen['bekend'][subject]
            # Zonder controle (de sleutel kwam later in de referentie) is hij ook niet bevestigd.
            onbevestigd = [h for h in recent if not (h.get('controle') or {}).get('bevestigd')]
            in_periode = [h for h in lijst if moment(h) > nu - bekend['duur'] and id(h) not in in_golf
                          and (h.get('controle') or {}).get('bevestigd')]
            if onbevestigd:
                l = max(onbevestigd, key=moment)
                result[subject] = bevinding('niet bevestigd, laatste %s' % lokaal(moment(l)), '%d keer in 24 uur '
                                            'zonder bevestiging dat het %s is: %s; pod %s' % (
                                                len(onbevestigd), bekend['reden'],
                                                (l.get('controle') or {}).get('regel', 'niet gecontroleerd'),
                                                pods_tekst(onbevestigd)))
            elif len(in_periode) > bekend['max']:
                result[subject] = bevinding('boven verwacht', '%d in %s (verwacht hooguit %d: %s), laatste %s, pod %s' % (
                    len(in_periode), bekend['periode'], bekend['max'], bekend['reden'], lokaal(moment(laatste)),
                    pods_tekst(recent)))
    return result


def fingerprint(details):
    """Wat telt als verandering: het deel voor de scheiding."""
    return details.partition(SCHEIDING)[0]


# --- Inventaris ----------------------------------------------------------------------------------

def inventaris(pods, instellingen, nu):
    """Markdown met alle containers met herstarts, voor de eerste run."""
    regels, laatste = [], []
    for p in sorted(pods, key=lambda p: (p['namespace'], p['workload'] or p['pod'], p['pod'])):
        for c in p['containers']:
            if not c['herstarts']:
                continue
            l = c['laatste']
            s = sleutel(p['namespace'], p['workload'] or '(geen workload: %s)' % p['pod'], c['naam'],
                        l['reden'] if l else VERLOREN, l['exitcode'] if l else None)
            regels.append('| `%s` | %d | `%s` | %s | %s |' % (
                s, c['herstarts'], p['pod'], p['gestart'] or '?', lokaal(tijd_lezen(l['tijd'])) if l else '-'))
            if l:
                laatste.append({'namespace': p['namespace'], 'workload': p['workload'], 'pod': p['pod'],
                                'container': c['naam'], 'reden': l['reden'], 'exitcode': l['exitcode'],
                                'tijd': l['tijd'], 'gezien': iso(nu)})
    oom = sorted(r for r in regels if '/OOMKilled/' in r)
    golven = golven_vinden(laatste, instellingen['golf'])
    tekst = ['De eerste run van de check `herstarts` op `%s` (%s). De runner legt alleen de huidige tellers '
             'vast: vanaf de volgende run telt elke herstart. Hieronder alle containers met herstarts, met de '
             'sleutel van hun **laatste** beëindiging (eerdere redenen bewaart Kubernetes niet). Kies hieruit de '
             'bekende herstarts voor `herstarts.bekend` in `data/ward/baseline.json`, elk met een reden, een '
             'maximum en een periode.' % (instellingen['cluster'], nu.astimezone().replace(microsecond=0).isoformat()),
             '', '## Containers met herstarts', '']
    if regels:
        tekst += ['| Sleutel (laatste beëindiging) | Herstarts | Pod | Pod sinds | Laatste beëindiging |',
                  '| --- | --- | --- | --- | --- |'] + regels
    else:
        tekst.append('Geen.')
    tekst += ['', '## OOMKilled als laatste beëindiging', ''] + (oom or ['Geen.'])
    tekst += ['', '## Golven in de laatste beëindigingen', '',
              'Minstens %d workloads, met telkens hooguit %d minuten ertussen:' % (instellingen['golf']['workloads'],
                                                            instellingen['golf']['minuten']), '']
    for g in golven:
        tekst.append('- %s tot %s: %d containers in %d workloads (%s)' % (
            lokaal(moment(g[0])), lokaal(moment(g[-1])), len(g), len({wie(h) for h in g}),
            ', '.join(sorted({wie(h) for h in g}))))
    if not golven:
        tekst.append('Geen.')
    return '\n'.join(tekst) + '\n'


# --- De check ------------------------------------------------------------------------------------

def check(hosts, referentie, vorige, nu=None):
    """(uitkomsten, geschiedenis, inventaris). `vorige` is de geschiedenis van de vorige run, of None
    bij de eerste run. Zonder bruikbare uitvoer blijft de geschiedenis zoals hij was."""
    nu = nu or datetime.now(timezone.utc)
    instellingen = referentie_lezen(referentie)
    cluster, server = instellingen['cluster'], instellingen['server']
    oude_herstarts = (vorige or {}).get('herstarts', [])

    def zonder_gegevens(reden):
        return dict({cluster: ('warn', reden)}, **beoordelen(oude_herstarts, instellingen, nu)), vorige, None

    if server not in hosts:
        return zonder_gegevens('server-node %s staat niet in %s' % (server, ssh.SSH_CONFIG))
    returncode, stdout, stderr = ssh.op_alle([server], KUBECTL)[server]
    if returncode == 255:
        return zonder_gegevens('onbereikbaar: %s' % logs.laatste_regel(stderr))
    if returncode != 0:
        return zonder_gegevens('kubectl op %s gaf exit %d: %s' % (server, returncode, logs.laatste_regel(stderr, stdout)))
    try:
        pods = pods_lezen(stdout)
    except (ValueError, KeyError, TypeError) as e:
        return zonder_gegevens('uitvoer van kubectl niet te lezen: %s: %s' % (type(e).__name__, e))

    containers = sum(len(p['containers']) for p in pods)
    if vorige is None:
        geschiedenis = {'laatste_run': iso(nu), 'tellers': tellers(pods), 'herstarts': []}
        met = sum(1 for p in pods for c in p['containers'] if c['herstarts'])
        return ({cluster: ('ok', 'eerste run: %d pods, %d containers, %d met herstarts; zie de inventaris' % (
            len(pods), containers, met))}, geschiedenis, inventaris(pods, instellingen, nu))

    nieuw, problemen = herstarts_vinden(pods, vorige['tellers'], nu)
    controleren(nieuw, instellingen, server)
    herstarts = [h for h in oude_herstarts + nieuw if moment(h) > nu - BEWAREN]
    geschiedenis = {'laatste_run': iso(nu), 'tellers': tellers(pods), 'herstarts': herstarts}
    if problemen:
        samenvatting = ('warn', 'tellers niet te volgen%s%s' % (SCHEIDING, '; '.join(problemen)))
    else:
        samenvatting = ('ok', '%d pods, %d containers, %d nieuwe herstarts sinds %s' % (
            len(pods), containers, len(nieuw), lokaal(tijd_lezen(vorige['laatste_run']))))
    return dict({cluster: samenvatting}, **beoordelen(herstarts, instellingen, nu)), geschiedenis, None
