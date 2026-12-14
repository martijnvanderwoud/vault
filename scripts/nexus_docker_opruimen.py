#!/usr/bin/python3
"""Ruimt oude tags van onze Docker-images op in Nexus (docker-repo op sonatype.pompkracht.nl).

Gebruik: nexus_docker_opruimen.py [--image NAAM] [--uitvoeren] [--max N]
Zonder --uitvoeren toont het script alleen het plan en verwijdert niets. Met --uitvoeren verwijdert
het hooguit N tags (standaard 20), de oudste eerst. Met --image kijkt het naar één image,
bijvoorbeeld pompkracht/cata.

Per image blijven staan:
- de nieuwste productieversie (hoogste `X.Y.Z`) en de versie daarvoor, elk met al hun `X.Y.Z-rc.N`;
- alle release candidates van versies boven de nieuwste productieversie (die kunnen op staging staan);
- `latest`, altijd;
- de bekende uitzonderingen in BEKEND (tags buiten het schema die we kennen);
- elke tag waarvan de manifest-digest ook bij een tag hoort die blijft.
Alle andere `X.Y.Z`- en `X.Y.Z-rc.N`-tags gaan weg. Een onbekende tag buiten het schema blijft staan en
is een aandachtspunt. In Nexus is elke tag een eigen component met één manifest-asset; het script
verwijdert per component (dus per tag) en controleert na elke verwijdering dat de andere tags van
het image er nog zijn. Is er een andere tag verdwenen, dan stopt het. De Nexus-taken "Docker cleanup
artifacts" en "Cleanup blob store" maken de ruimte daarna vrij. Zie gebieden/werk/pompkracht/onderhoud/docker-images-opruimen/.
De servicegebruiker komt uit ~/vault/.env en wordt nooit getoond.
"""
import argparse
import collections
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nexus import componenten, verwijder  # noqa: E402

REPO = 'docker-repo'
PRODUCTIE = re.compile(r'^(\d+)\.(\d+)\.(\d+)$')
RC = re.compile(r'^(\d+)\.(\d+)\.(\d+)-rc\.(\d+)$')
BEWAREN = 2

# Tags buiten het schema die we kennen: ze blijven altijd staan en staan alleen in de tekst
# (Martijn, 07-12-2026). Een nieuwe onbekende tag is wel een aandachtspunt.
BEKEND = {
    ('pompkracht/argocd', '3.1.7_4.6.10'): 'tag buiten het schema, bekend sinds 07-12-2026',
    ('pompkracht/diis', 'buildcache'): 'buildcache van de diis-build',
}


class Fout(Exception):
    """Iets in docker-repo is niet zoals het script verwacht."""


Tag = collections.namedtuple('Tag', 'image tag component_id digest gemaakt')
Image = collections.namedtuple('Image', 'naam tags blijft weg onbekend')


def tag_van(component):
    """Een component (één tag) als Tag. Precies één manifest-asset met digest en tijd, anders Fout."""
    naam, versie = component['name'], component['version']
    assets = component.get('assets') or []
    if len(assets) != 1:
        raise Fout('%s:%s heeft %d assets, verwacht 1 manifest' % (naam, versie, len(assets)))
    asset = assets[0]
    if asset.get('path') != '/v2/%s/manifests/%s' % (naam, versie):
        raise Fout('%s:%s heeft onverwacht asset-pad %s' % (naam, versie, asset.get('path')))
    digest = (asset.get('checksum') or {}).get('sha256')
    gemaakt = asset.get('blobCreated')
    if not digest or not gemaakt:
        raise Fout('%s:%s mist digest of blobCreated' % (naam, versie))
    return Tag(naam, versie, component['id'], digest, gemaakt)


def versie(tag):
    """(major, minor, patch) van een productie- of RC-tag, anders None."""
    m = PRODUCTIE.match(tag) or RC.match(tag)
    return tuple(int(d) for d in m.groups()[:3]) if m else None


def plan(naam, tags):
    """Verdeelt de tags van één image in (blijft, weg, onbekend): blijft en weg zijn lijsten van
    (Tag, reden), onbekend een lijst van Tag (buiten het schema en niet in BEKEND)."""
    productie = sorted({versie(t.tag) for t in tags if PRODUCTIE.match(t.tag)}, reverse=True)
    bewaard = set(productie[:BEWAREN])
    hoogste = productie[0] if productie else None
    blijft, kandidaten, onbekend = [], [], []
    for t in tags:
        v = versie(t.tag)
        if t.tag == 'latest':
            blijft.append((t, 'latest'))
        elif (naam, t.tag) in BEKEND:
            blijft.append((t, 'bekende uitzondering: ' + BEKEND[(naam, t.tag)]))
        elif v is None:
            onbekend.append(t)
        elif v in bewaard:
            blijft.append((t, 'productieversie %s' % '.'.join(map(str, v)) + (
                ' (nieuwste)' if v == hoogste else ' (vorige)')))
        elif RC.match(t.tag) and (hoogste is None or v > hoogste):
            blijft.append((t, 'RC boven de nieuwste productieversie'))
        else:
            kandidaten.append(t)
    # Onbekende tags blijven ook staan, dus hun digest telt mee.
    digests = {t.digest: t.tag for t, _ in blijft}
    digests.update({t.digest: t.tag for t in onbekend})
    weg = []
    for t in kandidaten:
        if t.digest in digests:
            blijft.append((t, 'zelfde digest als %s, die blijft' % digests[t.digest]))
        else:
            weg.append((t, ''))
    return blijft, weg, onbekend


def tags_per_image(image=None):
    """{image: [Tag]} voor alle images in docker-repo (of alleen `image`)."""
    params = {'name': image} if image else {}
    per_image = collections.defaultdict(list)
    for c in componenten(REPO, **params):
        if image and c['name'] != image:
            continue
        per_image[c['name']].append(tag_van(c))
    return per_image


def opruimplan(image=None):
    """Het plan voor alle images in docker-repo (of alleen `image`).

    Geeft (images, te_verwijderen): images is een lijst van Image, te_verwijderen een lijst van Tag,
    de oudste (blobCreated) eerst."""
    per_image = tags_per_image(image)
    if image and image not in per_image:
        raise SystemExit('Image %s staat niet in %s' % (image, REPO))
    images, te_verwijderen = [], []
    for naam in sorted(per_image):
        tags = per_image[naam]
        blijft, weg, onbekend = plan(naam, tags)
        images.append(Image(naam, tags, blijft, weg, onbekend))
        te_verwijderen += [t for t, _ in weg]
    return images, sorted(te_verwijderen, key=lambda t: t.gemaakt)


class AndereTagVerdwenen(Exception):
    """Na het verwijderen van een tag is ook een andere tag van het image verdwenen."""


def verwijderen(images, te_verwijderen, maximum):
    """Verwijdert hooguit `maximum` tags uit te_verwijderen, de oudste eerst, en geeft elke
    verwijderde Tag terug. Daarna controleert het dat precies die tag weg is en de andere tags van het
    image er nog zijn; anders volgt AndereTagVerdwenen (na het teruggeven van die tag)."""
    over = {i.naam: {t.tag for t in i.tags} for i in images}
    for t in te_verwijderen[:maximum]:
        verwijder(t.component_id)
        verwacht = over[t.image] - {t.tag}
        na = {x.tag for x in tags_per_image(t.image).get(t.image, [])}
        over[t.image] = na
        yield t
        if t.tag in na:
            raise AndereTagVerdwenen('%s:%s staat er na het verwijderen nog' % (t.image, t.tag))
        if na != verwacht:
            raise AndereTagVerdwenen('na het verwijderen van %s:%s zijn ook %s verdwenen' % (
                t.image, t.tag, ', '.join(sorted(verwacht - na))) if verwacht - na else
                'na het verwijderen van %s:%s staan er onverwachte tags: %s' % (
                t.image, t.tag, ', '.join(sorted(na - verwacht))))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--image', help='alleen dit image, bijvoorbeeld pompkracht/cata')
    ap.add_argument('--uitvoeren', action='store_true', help='verwijder de tags ook echt uit Nexus')
    ap.add_argument('--max', type=int, default=20, help='hooguit zoveel tags verwijderen (standaard 20)')
    args = ap.parse_args()

    images, te_verwijderen = opruimplan(args.image)
    print('Images in %s: %d%s' % (REPO, len(images), '' if args.uitvoeren else ' (alleen plan)'))
    for i in images:
        print('\n%s: %d tags, %d blijven, %d weg%s' % (i.naam, len(i.tags), len(i.blijft), len(i.weg),
                                                       ', %d onbekend' % len(i.onbekend) if i.onbekend else ''))
        for t, reden in sorted(i.blijft, key=lambda r: r[0].gemaakt):
            print('  blijft    %-16s %s  %s  %s' % (t.tag, t.gemaakt[:10], t.digest[:12], reden))
        for t in i.onbekend:
            print('  onbekend  %-16s %s  %s  blijft staan, aandachtspunt' % (t.tag, t.gemaakt[:10], t.digest[:12]))
        for t, _ in sorted(i.weg, key=lambda r: r[0].gemaakt):
            print('  weg       %-16s %s  %s' % (t.tag, t.gemaakt[:10], t.digest[:12]))
    print('\nTotaal: %d blijven, %d weg, %d onbekend' % (
        sum(len(i.blijft) for i in images), len(te_verwijderen), sum(len(i.onbekend) for i in images)))

    if not args.uitvoeren:
        return
    aantal = min(args.max, len(te_verwijderen))
    print('\nVerwijderen: %d van %d (--max %d)' % (aantal, len(te_verwijderen), args.max))
    try:
        for nummer, t in enumerate(verwijderen(images, te_verwijderen, args.max), 1):
            print('  %3d. verwijderd: %s:%s' % (nummer, t.image, t.tag), flush=True)
    except AndereTagVerdwenen as e:
        raise SystemExit('Gestopt: %s' % e)
    print('Klaar: %d verwijderd, %d blijven over voor een volgende run.' % (aantal, len(te_verwijderen) - aantal))


if __name__ == '__main__':
    main()
