#!/usr/bin/python3
"""Vrije dagen met datum uit data/vrije-dagen.csv, voor de andere scripts.

Een regel heeft `datum`, optioneel `tot` (meer dagen) en `half` (ja: een halve dag). Elke werkdag
(ma t/m vr) van datum t/m tot telt als 1 dag = 5,6 u (28 / 5), een halve dag als 2,8 u. Vaste waarde,
los van het weektarget en de planning (zie gebieden/weekplanning/weekplanning-beslissingen.md).

Per weekgebaseerd jaar zijn er 35 vrije dagen (196 u). Vanaf 2027 staan alle vrije dagen van het jaar in de
CSV; wat er van de 35 nog geen datum heeft, is ook gereserveerd (dagen_zonder_datum). Voor 2026 kan dat niet:
de vrije dagen van voor november 2026 staan niet in de CSV.

Gebruik: vrije_dagen.py [--peildatum JJJJ-MM-DD]  toont de vrije dagen, wat er na de peildatum nog met datum
gereserveerd is en per jaar vanaf 2027 de dagen zonder datum.
"""
import argparse
import csv
import os
from datetime import date, timedelta

VRIJE_DAGEN = os.path.expanduser('~/vault/data/vrije-dagen.csv')
UREN_PER_DAG = 5.6
VRIJE_DAGEN_PER_JAAR = 35
EERSTE_VOLLEDIGE_JAAR = 2027
WEEKDAGEN = ['ma', 'di', 'wo', 'do', 'vr', 'za', 'zo']


def lees(pad=VRIJE_DAGEN):
    """Per vrije werkdag (datum, deel, omschrijving), op datum gesorteerd; deel is 1 of 0,5."""
    dagen = []
    with open(pad, newline='') as f:
        for r in csv.DictReader(f):
            begin = date.fromisoformat(r['datum'])
            eind = date.fromisoformat(r['tot']) if r.get('tot') else begin
            deel = 0.5 if (r.get('half') or '').strip() else 1
            dag = begin
            while dag <= eind:
                if dag.weekday() < 5:
                    dagen.append((dag, deel, r['omschrijving']))
                dag += timedelta(days=1)
    return sorted(dagen)


def vrije_dagen(vanaf, tot):
    """Vrije werkdagen van vanaf t/m tot als {datum: 1 of 0,5}."""
    return {dag: deel for dag, deel, _ in lees() if vanaf <= dag <= tot}


def dagen_met_datum(iso_jaar):
    """Alle vrije dagen met datum in het weekgebaseerde jaar, ook de voorbije."""
    return sum(deel for dag, deel, _ in lees() if dag.isocalendar().year == iso_jaar)


def dagen_zonder_datum(iso_jaar):
    """Vrije dagen van het weekgebaseerde jaar die nog geen datum hebben: 35 min de dagen met datum, of 0 als er
    35 of meer een datum hebben. Ook 0 voor de jaren waarvan de CSV niet volledig is (voor 2027)."""
    if iso_jaar < EERSTE_VOLLEDIGE_JAAR:
        return 0
    return max(0, VRIJE_DAGEN_PER_JAAR - dagen_met_datum(iso_jaar))


def nog_gereserveerd_uren(peildatum, tot=None):
    """Gereserveerde vrije uren met datum na de peildatum (de peildatum zelf telt niet mee), desgewenst t/m tot."""
    return sum(deel for dag, deel, _ in lees() if dag > peildatum and (tot is None or dag <= tot)) * UREN_PER_DAG


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--peildatum', type=date.fromisoformat, default=date.today())
    args = ap.parse_args()
    for dag, deel, omschrijving in lees():
        print('%s %s  %-4s %s' % (WEEKDAGEN[dag.weekday()], dag.strftime('%d-%m-%Y'), 'half' if deel < 1 else '', omschrijving))
    print('Nog gereserveerd met datum na %s: %.1f u' % (args.peildatum, nog_gereserveerd_uren(args.peildatum)))
    for iso_jaar in sorted({dag.isocalendar().year for dag, _, _ in lees()}):
        if iso_jaar >= EERSTE_VOLLEDIGE_JAAR:
            print('Vrije dagen %d: %g met datum, %g zonder datum (budget %d)' % (
                iso_jaar, dagen_met_datum(iso_jaar), dagen_zonder_datum(iso_jaar), VRIJE_DAGEN_PER_JAAR))


if __name__ == '__main__':
    main()
