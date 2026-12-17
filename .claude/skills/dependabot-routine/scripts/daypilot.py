#!/usr/bin/python3
"""DayPilot Pro React bijwerken in een DayPilot-run van de Dependabot-routine (PKP-974).

  daypilot.py notities <huidig> <nieuw> --licentie-tot JJJJ-MM-DD
      De release notes van elke release na <huidig> tot en met <nieuw>, als tekst, met datum en
      link. Eindigt met exit 2 als <nieuw> na het einde van het onderhoudsabonnement is uitgebracht.

  daypilot.py ophalen <versie> --uit <map>
      Downloadt de release met het token (DAYPILOT_TOKEN in ~/vault/.env), herverpakt hem met
      `scripts/repack-daypilot.mjs` uit de working copy (de huidige map) als
      @pompkracht/daypilot-pro-react, en zet de tarball in <map>. Vergelijkt de licentieovereenkomst
      met die in node_modules.

Het token staat in de download-URL en wordt nooit getoond. Elke fout eindigt met exit 1 en een
melding: nooit stil overslaan.
"""
import argparse
import hashlib
import html
import os
import re
import subprocess
import sys
import tarfile
import urllib.request
from datetime import date, datetime
from html.parser import HTMLParser
from pathlib import Path

PAKKET = 'daypilot-pro-react'
SITE = 'https://javascript.daypilot.org'
HISTORIE = SITE + '/history/'
DOWNLOAD = 'https://npm.daypilot.org/' + PAKKET + '/%s/%s.tar.gz'
LICENTIE = 'LicenseAgreement.pdf'
REPACK = Path('scripts/repack-daypilot.mjs')


def fout(melding):
    print('FOUT: ' + melding, file=sys.stderr)
    sys.exit(1)


def versie_tuple(versie):
    if not re.fullmatch(r'\d+\.\d+\.\d+', versie or ''):
        fout('onverwachte DayPilot-versie: %r (verwacht zoals 2026.4.7188)' % versie)
    return tuple(int(d) for d in versie.split('.'))


def lezen(url):
    try:
        verzoek = urllib.request.Request(url, headers={'User-Agent': 'dependabot-routine'})
        return urllib.request.urlopen(verzoek, timeout=30).read().decode('utf-8', errors='replace')
    except OSError as e:
        fout('%s niet te lezen: %s' % (url, e))


# --- notities ---------------------------------------------------------------------------------

def releases():
    """{versie: (datum, url)} uit de historie: `<a href="/daypilot-pro-for-javascript-2026-4-7188/" …>…</a> December 15, 2026`."""
    tekst = lezen(HISTORIE)
    gevonden = {}
    for pad, versie, datum in re.findall(
            r'<a href="(/daypilot-pro-for-javascript-[\d-]+/)"[^>]*>DayPilot Pro for JavaScript ([\d.]+)</a>\s*'
            r'([A-Z][a-z]+ \d{1,2}, \d{4})', tekst):
        gevonden[versie] = (datetime.strptime(datum, '%B %d, %Y').date(), SITE + pad)
    if not gevonden:
        fout('geen releases gevonden op %s: is de pagina veranderd?' % HISTORIE)
    return gevonden


class Hoofdtekst(HTMLParser):
    """De tekst binnen <main>, zonder scripts en styles, met een regel per blok."""

    BLOK = {'p', 'li', 'h1', 'h2', 'h3', 'h4', 'pre', 'div', 'tr', 'br'}

    def __init__(self):
        super().__init__()
        self.diepte = 0
        self.overslaan = 0
        self.delen = []

    def handle_starttag(self, tag, attrs):
        if tag == 'main':
            self.diepte += 1
        elif tag in ('script', 'style'):
            self.overslaan += 1
        if self.diepte and tag in self.BLOK:
            self.delen.append('\n')
        if self.diepte and tag in ('h2', 'h3'):
            self.delen.append('#' * int(tag[1]) + ' ')
        if self.diepte and tag == 'li':
            self.delen.append('- ')

    def handle_endtag(self, tag):
        if tag == 'main':
            self.diepte -= 1
        elif tag in ('script', 'style'):
            self.overslaan -= 1
        if self.diepte and tag in self.BLOK:
            self.delen.append('\n')

    def handle_data(self, data):
        if self.diepte and not self.overslaan:
            self.delen.append(data)

    def tekst(self):
        regels = (re.sub(r'\s+', ' ', r).strip() for r in ''.join(self.delen).split('\n'))
        return '\n'.join(r for r in regels if r)


def notities(args):
    huidig, nieuw = versie_tuple(args.huidig), versie_tuple(args.nieuw)
    if nieuw <= huidig:
        fout('%s is niet nieuwer dan %s' % (args.nieuw, args.huidig))
    alle = releases()
    if args.nieuw not in alle:
        fout('%s staat niet in %s' % (args.nieuw, HISTORIE))
    tussen = sorted((v for v in alle if huidig < versie_tuple(v) <= nieuw), key=versie_tuple)
    print('Releases na %s tot en met %s: %s' % (args.huidig, args.nieuw, ', '.join(tussen)))
    for versie in tussen:
        datum, url = alle[versie]
        parser = Hoofdtekst()
        parser.feed(lezen(url))
        tekst = parser.tekst()
        if not tekst:
            fout('geen tekst in <main> op %s: is de pagina veranderd?' % url)
        print('\n=== %s (%s) %s ===\n%s' % (versie, datum.isoformat(), url, html.unescape(tekst)))
    datum = alle[args.nieuw][0]
    tot = date.fromisoformat(args.licentie_tot)
    if datum > tot:
        print('\nBUITEN_LICENTIE: %s is uitgebracht op %s, na het einde van het onderhoudsabonnement (%s).'
              % (args.nieuw, datum.isoformat(), tot.isoformat()))
        sys.exit(2)
    print('\nBINNEN_LICENTIE: %s is uitgebracht op %s, het onderhoudsabonnement loopt tot %s.'
          % (args.nieuw, datum.isoformat(), tot.isoformat()))


# --- ophalen ----------------------------------------------------------------------------------

def token():
    path = Path.home() / 'vault' / '.env'
    for regel in reversed(path.read_text(encoding='utf-8').splitlines()):
        if regel.startswith('DAYPILOT_TOKEN='):
            waarde = regel.split('=', 1)[1].strip()
            if waarde:
                return waarde
    fout('DAYPILOT_TOKEN ontbreekt of is leeg in ~/vault/.env')


def licentiecode(inhoud):
    """De versie van de licentieovereenkomst, zoals `DAYPILOT-20261201`, of None."""
    codes = set(re.findall(rb'DAYPILOT-\d{8}', inhoud))
    return codes.pop().decode() if len(codes) == 1 else None


def ophalen(args):
    versie_tuple(args.versie)
    if not REPACK.exists():
        fout('%s ontbreekt: draai dit in de root van portal-employee-ui' % REPACK)
    oud_pdf = Path('node_modules') / PAKKET / LICENTIE
    if not oud_pdf.exists():
        fout('%s ontbreekt: draai eerst `npm ci`' % oud_pdf)
    uit = Path(args.uit).expanduser().resolve()
    if not uit.is_dir():
        fout('%s is geen map' % uit)
    geheim = token()
    url = DOWNLOAD % (geheim, args.versie)
    # TMPDIR: het repack-script zet de tarball in een tijdelijke map daaronder, dus in <map>.
    p = subprocess.run(['node', str(REPACK), url], capture_output=True, text=True,
                       env=dict(os.environ, TMPDIR=str(uit)))
    uitvoer = (p.stdout + p.stderr).replace(geheim, '<token>')
    if p.returncode != 0:
        fout('repack-daypilot mislukte (exit %d):\n%s' % (p.returncode, uitvoer.strip()))
    m = re.search(r'^Repacked tarball: (.+)$', p.stdout, re.M)
    if not m:
        fout('geen regel `Repacked tarball:` in de uitvoer van repack-daypilot:\n' + uitvoer.strip())
    tarball = Path(m.group(1).strip())
    if tarball.name != 'daypilot-pro-react-%s.tgz' % args.versie:
        fout('de herverpakte tarball is %s, verwacht daypilot-pro-react-%s.tgz' % (tarball.name, args.versie))
    with tarfile.open(tarball) as tar:
        nieuw = tar.extractfile('package/' + LICENTIE).read()
    oud = oud_pdf.read_bytes()
    print('Tarball: %s' % tarball)
    print('sha256: %s' % hashlib.sha256(tarball.read_bytes()).hexdigest())
    gewijzigd = hashlib.sha256(oud).digest() != hashlib.sha256(nieuw).digest()
    print('Licentieovereenkomst: %s (%s -> %s)' % (
        'GEWIJZIGD' if gewijzigd else 'ongewijzigd', licentiecode(oud) or 'onbekend', licentiecode(nieuw) or 'onbekend'))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='commando', required=True)
    n = sub.add_parser('notities')
    n.add_argument('huidig')
    n.add_argument('nieuw')
    n.add_argument('--licentie-tot', required=True)
    o = sub.add_parser('ophalen')
    o.add_argument('versie')
    o.add_argument('--uit', required=True)
    args = parser.parse_args()
    notities(args) if args.commando == 'notities' else ophalen(args)


main()
