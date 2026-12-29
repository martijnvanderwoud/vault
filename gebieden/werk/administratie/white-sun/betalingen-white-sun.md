---
description: Betalingen op de Knab-rekening van White Sun Qigong (Franca) verwerken in Acumulus - werkwijze in het kort, beslissingen per soort transactie en het logboek per sessie; de stappen staan in de skill betalingen-white-sun
tags: [werk, administratie, acumulus, white-sun]
---

# Betalingen White Sun verwerken

Franca's zakelijke rekening staat bij Knab (NL11 KNAB 0776 5411 61, in Acumulus rekening 227201).
Ik download een transactieoverzicht (CSV) uit Knab en importeer het in Acumulus. Daarna staat
in Acumulus een lijst mutaties die verwerkt moeten worden. Zie ook [[acumulus]].

## Werkwijze

De skill `betalingen-white-sun` (`.claude/skills/betalingen-white-sun/SKILL.md`) beschrijft de
stappen. Kort:

1. Martijn downloadt het Knab-overzicht (CSV) naar `~/Downloads` en importeert het in Acumulus.
   De lijst met mutaties die verwerkt moeten worden, is niet op te vragen via de API.
2. Claude leest de CSV met `scripts/knab.py` en haalt de openstaande facturen op met
   `acumulus.py --administratie white-sun openstaand`.
3. Per transactie samen beslissen. Voor lessen die zonder factuur betaald zijn, zet Claude na
   akkoord een definitieve factuur klaar (`producten`, `relatie`, `factuur`); Martijn accepteert in
   Acumulus de match.
4. Bekende betalers staan in `data/betalers-white-sun.json`, de facturen in
   `data/facturen/white-sun/`.

## Soorten transacties

- **Betaling van een inkoopfactuur** (afschrijving, bedrag en leverancier gelijk aan een
  onbetaalde inkoopfactuur op Knab): Acumulus vindt de match zelf als je op de mutatie klikt.
  Met de verwerklink staat de factuur in één klik op betaald, op de juiste datum. Martijn doet dit
  zelf in Acumulus; Claude bevestigt alleen de match.
- **Betaling van een les zonder factuur** (iDEAL/Wero via KNAB, omschrijving als "les Jaartraject
  van …", "les buiten van …", of een directe overboeking zoals "… proefles"): het bedrag past bij
  een standaard product, bijv. 5,00 = *Qigong | les buiten - abonnement* (voor wie een abonnement
  heeft, zoals het jaartraject), 15,00 = *Qigong | les buiten*, 10,00 = *Qigong | Proefles*. Zondag
  is de buitenles. Martijn maakte hiervoor met de hand een factuur vanuit de relatie: omschrijving
  "Qigong", het product als regel, factuurdatum vandaag, niet betaald. Daarna vindt Acumulus bij
  de mutatie de match en klikt hij op verwerken.
  Nieuw (2026-11-22): Claude zet de facturen klaar via de API, meteen definitief, na akkoord op
  een tabel met relatie, product en bedrag. Martijn accepteert daarna alleen de matches.
  Factuurgegevens: sjabloon White Sun Qigong (133249), kostenplaats Algemeen (10213), rekening Knab
  (227201). Een regel kan in de API niet naar een standaard product verwijzen: omschrijving, prijs
  exclusief btw en btw worden uit `picklist_products` overgenomen.

- **Uitbetaling van Mollie** (bijschrijving van Stichting Mollie Payments, omschrijving "REF
  T…"): een interne overboeking van rekening Mollie (227282) naar Knab. Martijn klikt op de
  mutatie, kiest "interne overboeking" en de vanafrekening Mollie. Er hoeft niets klaargezet te
  worden. De Membirds-facturen die via Mollie worden betaald, staan op rekening Mollie en horen
  niet bij deze verwerking.
- **Betaling van een seizoensreeks** (overboeking met een voornaam en een lesdag in de
  omschrijving, zoals "maandagavond Jolanda" of "Lieke Woensdag 2027", voor 112,00 of 140,00): een
  factuur met *Qigong | Seizoensreeks 60 min* (112,00) of *90 min* (140,00), net als een les zonder
  factuur. Is iemand halverwege ingestapt, dan betaalt die alleen de resterende lessen (een reeks is
  7 lessen, 60 min = 7 × 16,00). 2/7 kan niet als aantal: de API rondt het aantal af op twee
  decimalen (zie [[acumulus]]). Besloten 2026-11-29: een regel "Qigong | Seizoensreeks 60 min (2
  van 7 lessen)" met als aantal het aantal lessen en als prijs 16,00 incl. btw per les (13,2231
  excl.). Leg het aantal lessen voor als de omschrijving het niet zegt.
- **Halfjaarabonnement** (bijv. "Halfjaar abonnement Ineke"): *Qigong | 3 seizoensreeksen | 21
  lessen | 60 min - per maand* (52,50 per maand, 6 maanden). In één keer betaald mag: factuur met het
  product als regel en aantal 6 (besloten 2026-12-29, Ineke van der Voort, 315,00).
- **Eén rit van een rittenkaart** (bijv. "Les vrijdag" voor 23,00 = 20% van een 5-rittenkaart 90
  min van 115,00): factuur met het product zelf en aantal 0,2. Een breuk die precies in twee
  decimalen past, kan wel als aantal (besloten 2026-12-06, Saskia Langbroek).
- **Proefles voor een vriendin van een leerling**: een leerling neemt soms een vriendin mee en
  betaalt dan 10,00. Met Franca is afgesproken dat dit tegen proeflestarief mag: factuur met
  *Qigong | Proefles* op de leerling (2026-11-29, Tal de Vaal, omschrijving alleen "van T.M. de
  Vaal").
- **Privéopname** (periodieke overboeking "Salaris" naar de gezamenlijke rekening van Franca en
  Martijn): Martijn boekt hem zelf als privéopname (besloten 2026-12-06).
- **Bankkosten** (Knab, "Kosten betaalverzoek …" of "Pakketkosten"): Martijn boekt ze zelf
  (besloten 2026-12-06).
- **Creditcard-incasso** (periodieke incasso "… betreffende uw creditcard ICS-klantnummer …"):
  een interne overboeking tussen Knab en rekening Creditcard. Martijn boekt hem zelf (besloten
  2026-12-06). De inkoopfacturen die met de creditcard betaald zijn, staan op rekening Creditcard
  en horen niet bij deze verwerking.
- **Les vergoed door werkgever**: Jennifer Colajezzi staat als contactpersoon bij Stichting Woonin
  (haar werkgever, die de les soms vergoedt). Haar lessen gaan op de stichting.

## Logboek

### 2026-11-22: overzicht 16-11-2026 t/m 22-11-2026

Negen transacties. Openstaand op dat moment: 7 verkoopfacturen (5 op rekening Mollie voor
Membirds-bestellingen, 1 op Knab voor Stichting Woonin en 1 op Mollie voor Nelette Brouwer)
en 3 inkoopfacturen (Brand it Up 419,87, Centrum voor Zijn 193,60, The Crimson Cricket 18,54).

| # | Datum | Bedrag | Tegenpartij | Omschrijving | Beslissing |
|---|---|---|---|---|---|
| 1 | 16-11 | -193,60 | Centrum voor Zijn | RF9055TAH3SS | Betaling inkoopfactuur 63605862 (huur cursusruimte oktober); Martijn verwerkt via de verwerklink |
| 2 | 16-11 | +5,00 | KNAB (iDEAL/Wero) | les Jaartraject van Hr MJJ Gauthier | Factuur 20260315 gemaakt door Claude (definitief, niet betaald); Martijn heeft de match geaccepteerd |
| 3 | 16-11 | +5,00 | KNAB (iDEAL/Wero) | les Jaartraject van Mw HE Tollenaar | Factuur 20260317 gemaakt door Claude (definitief, niet betaald); Martijn heeft de match geaccepteerd |
| 4 | 16-11 | +15,00 | KNAB (iDEAL/Wero) | les buiten van P.A.J. de Korte e/o I. de Korte-Grundlehner | Factuur 20260313 gemaakt door Claude (definitief, niet betaald); Martijn heeft de match geaccepteerd |
| 5 | 16-11 | +5,00 | KNAB (iDEAL/Wero) | les Jaartraject van T.M. de Vaal | Factuur 20260314 gemaakt door Claude (definitief, niet betaald); Martijn heeft de match geaccepteerd |
| 6 | 16-11 | +5,00 | KNAB (iDEAL/Wero) | les Jaartraject van B OTT | Factuur 20260316 gemaakt door Claude (definitief, niet betaald); Martijn heeft de match geaccepteerd |
| 7 | 16-11 | +15,00 | KNAB (iDEAL/Wero) | les buiten van SM Van Ipkens | Factuur 20260318 gemaakt door Claude (definitief, niet betaald); Martijn heeft de match geaccepteerd |
| 8 | 17-11 | +10,00 | J.L.M. Ulrich e/o A.R. van Korlaar | Leonne proefles | Nieuwe relatie Leonne van Korlaar (11170681, geen e-mail); factuur 20260319 gemaakt door Claude |
| 9 | 18-11 | +41,87 | Stichting Mollie Payments | REF T19287849.2611.02, T19287849.2611.0 | Interne overboeking Mollie naar Knab; Martijn boekt die zelf vanuit de mutatie |

### 2026-11-29: overzicht 22-11-2026 t/m 29-11-2026

Acht transacties. Openstaand op dat moment: 5 verkoopfacturen (4 op rekening Mollie voor
Membirds-bestellingen, 1 op Knab voor Stichting Woonin 297,00) en 3 inkoopfacturen (Brand it Up
419,87, The Crimson Cricket 18,54 Ziggo, The Crimson Cricket 15,50 Vodafone).

| # | Datum | Bedrag | Tegenpartij | Omschrijving | Beslissing |
|---|---|---|---|---|---|
| 1 | 22-11 | -18,54 | The Crimson Cricket Internet Services | 20260086 | Betaling inkoopfactuur 63633227 (Ziggo Internet); Martijn verwerkt via de verwerklink |
| 2 | 23-11 | +15,00 | KNAB (iDEAL/Wero) | les buiten van JL COLAJEZZI | Jennifer Colajezzi, contactpersoon bij Stichting Woonin (haar werkgever vergoedt de les soms); op Martijns aanwijzing op de stichting. Factuur 20260323 (15,00) gemaakt door Claude. Let op: ook 20260310 (297,00) staat open voor Woonin |
| 3 | 23-11 | +5,00 | KNAB (iDEAL/Wero) | les Jaartraject van B OTT | Factuur 20260324 (5,00) gemaakt door Claude |
| 4 | 23-11 | +10,00 | KNAB (iDEAL/Wero) | van T.M. de Vaal | Leerling neemt soms een vriendin mee, met Franca afgesproken tegen proeflestarief. Factuur 20260325 (Proefles, 10,00) gemaakt door Claude |
| 5 | 23-11 | +32,00 | C.M. van der Voort en/of B.S.G. Greeven | Ineke woensdag, TRIODOS/NL/20261 | Ingestapt in een lopende seizoensreeks: 2 van de 7 lessen (2 × 16,00). Eerste factuur 20260326 met aantal 0,28571 werd 32,48 (de API rondt af op 0,29). Martijn heeft die en de twee facturen erna verwijderd. Opnieuw 20260326 gemaakt door Claude: 2 lessen × 16,00 incl. btw = 32,00 |
| 6 | 25-11 | +214,28 | Stichting Mollie Payments | REF T19287849.2611.03, T19287849.2611.0 | Interne overboeking Mollie naar Knab; Martijn boekt die zelf vanuit de mutatie |
| 7 | 25-11 | +112,00 | Mw HGJ Koelman | maandagavond Jolanda | Nieuwe seizoensreeks. Factuur 20260327 (Seizoensreeks 60 min, 112,00) gemaakt door Claude |
| 8 | 26-11 | +112,00 | A.J.M. Ypma | Lieke Woensdag 2027, 20261126161704TR | Nieuwe seizoensreeks. Factuur 20260328 (Seizoensreeks 60 min, 112,00) gemaakt door Claude |

Martijn heeft alle acht mutaties in Acumulus verwerkt (matches, verwerklink, interne overboeking).

### 2026-12-06: overzicht 29-11-2026 t/m 06-12-2026

Elf transacties. Openstaand op dat moment: 6 verkoopfacturen (5 op rekening Mollie voor
Membirds-bestellingen, 1 op Knab voor Stichting Woonin 297,00) en 4 inkoopfacturen (The Crimson
Cricket 15,50 Vodafone, Google Cloud 13,60, Karbonkel 81,68 en Anthropic 18,00 op Creditcard).

| # | Datum | Bedrag | Tegenpartij | Omschrijving | Beslissing |
|---|---|---|---|---|---|
| 1 | 29-11 | -15,50 | The Crimson Cricket Internet Services | 20260088 | Betaling inkoopfactuur 63670961 (Vodafone november); Martijn verwerkt via de verwerklink |
| 2 | 30-11 | +10,00 | Mw JJ Kirpensteijn | Proefles jolanda | Nieuwe relatie Jolanda Kirpensteijn (11189007); factuur 20260331 (Proefles, 10,00) gemaakt door Claude |
| 3 | 30-11 | +10,00 | C.L.M. Greeven e/o S.J. Tilma-Greev | Carla Proefles | Nieuwe relatie Carla Greeven (11189008); factuur 20260332 (Proefles, 10,00) gemaakt door Claude |
| 4 | 01-12 | -1000,00 | Mw FE de Jonge, Hr MAE van der Woud | Salaris | Privéopname; Martijn boekt zelf |
| 5 | 01-12 | -2,70 | KNAB | Kosten betaalverzoek november 2026 | Bankkosten; Martijn boekt zelf |
| 6 | 01-12 | -81,68 | Karbonkel | factuur 2026-57 | Betaling inkoopfactuur 63691917 (huur cursusruimte november); Martijn verwerkt via de verwerklink |
| 7 | 01-12 | -7,00 | Knab | Pakketkosten | Bankkosten; Martijn boekt zelf |
| 8 | 02-12 | -18,00 | Jonge | Incasso nov 2026 creditcard ICS | Interne overboeking tussen Knab en Creditcard; Martijn boekt zelf |
| 9 | 02-12 | +156,54 | Stichting Mollie Payments | REF T19287849.2612.01, T19287849.2612.0 | Interne overboeking Mollie naar Knab; Martijn boekt zelf |
| 10 | 03-12 | +23,00 | S. Langbroek | Les vrijdag, 20261203140126TR | Saskia Langbroek (9784471), één rit van een 5-rittenkaart 90 min; factuur 20260333 (aantal 0,2, 23,00) gemaakt door Claude |
| 11 | 04-12 | -13,60 | White Sun Qigong | APPS COMMERCE:whitesunqigong.nl:GG1, GG104M9058 | Betaling inkoopfactuur 63691931 (Google Workspace, incasso op naam White Sun Qigong); Martijn verwerkt via de verwerklink |

### 2026-12-13: overzicht 08-12-2026 t/m 13-12-2026

Vijf transacties. Openstaand op dat moment: 7 verkoopfacturen (6 op rekening Mollie voor
Membirds-bestellingen, 1 op Knab voor Stichting Woonin 297,00) en 2 inkoopfacturen (MemBirds
121,00, Centrum voor Zijn 290,40).

| # | Datum | Bedrag | Tegenpartij | Omschrijving | Beslissing |
|---|---|---|---|---|---|
| 1 | 08-12 | -121,00 | White Sun Qigong (Stichting Mollie Payments) | No. MB2026-00020100, SD77-5051-4195-7 | Betaling inkoopfactuur 63782836 (MemBirds, incasso via Mollie); Martijn verwerkt via de verwerklink |
| 2 | 08-12 | +112,00 | Mw MJA de Bruijn | Marjan + woensdag | Nieuwe seizoensreeks. Koppeling naar Marjan de Bruijn (11077500) opgeslagen; factuur 20260340 (Seizoensreeks 60 min, 112,00) gemaakt door Claude |
| 3 | 09-12 | +298,53 | Stichting Mollie Payments | REF T19287849.2612.02, T19287849.2612.0 | Interne overboeking Mollie naar Knab; Martijn boekt zelf |
| 4 | 10-12 | +297,00 | Stichting Woonin | Betaling 20260310, TR0026-0403133 | Betaling verkoopfactuur 20260310 (Rooted To Rise, 297,00); Martijn verwerkt de match |
| 5 | 10-12 | -290,40 | Centrum voor Zijn | fRF11EQCVQX7 | Betaling inkoopfactuur 63770144 (huur cursusruimte november); Martijn verwerkt via de verwerklink |

### 2026-12-20: overzicht 16-12-2026 t/m 20-12-2026

Twee transacties. Openstaand op dat moment: 6 verkoopfacturen (alle op rekening Mollie voor
Membirds-bestellingen) en 1 inkoopfactuur (Centrum voor Zijn 96,80, huur cursusruimte december).

| # | Datum | Bedrag | Tegenpartij | Omschrijving | Beslissing |
|---|---|---|---|---|---|
| 1 | 16-12 | +148,07 | Stichting Mollie Payments | REF T19287849.2612.03, T19287849.2612.0 | Interne overboeking Mollie naar Knab; Martijn boekt zelf |
| 2 | 18-12 | +10,00 | R G DE ROOS | Robert proefles | Nieuwe relatie Robert de Roos (11207226); factuur 20260342 (Proefles, 10,00) gemaakt door Claude |

### 2026-12-29: overzicht 19-12-2026 t/m 29-12-2026

Acht transacties. Openstaand op dat moment: 7 verkoopfacturen (alle op rekening Mollie voor
Membirds-bestellingen) en 4 inkoopfacturen (Centrum voor Zijn 96,80, The Crimson Cricket 18,54
Ziggo, Karbonkel 54,45, The Crimson Cricket 15,50 Vodafone).

| # | Datum | Bedrag | Tegenpartij | Omschrijving | Beslissing |
|---|---|---|---|---|---|
| 1 | 19-12 | -96,80 | Centrum voor Zijn | RF27MQNRUEP3 | Betaling inkoopfactuur 63826154 (huur cursusruimte december); Martijn verwerkt via de verwerklink |
| 2 | 21-12 | -18,54 | The Crimson Cricket Internet Services | 20260095 | Betaling inkoopfactuur 63840577 (Ziggo Internet, doorbelast); Martijn verwerkt via de verwerklink |
| 3 | 23-12 | +112,00 | J.S.B. Feenstra | Jacqueline + maandag | Nieuwe seizoensreeks. Koppeling naar Jacqueline Feenstra (9247822) opgeslagen; factuur 20260346 (Seizoensreeks 60 min, 112,00) gemaakt door Claude |
| 4 | 23-12 | +407,42 | Stichting Mollie Payments | REF T19287849.2612.04, T19287849.2612.0 | Interne overboeking Mollie naar Knab; Martijn boekt zelf |
| 5 | 23-12 | -54,45 | Karbonkel | Factuurnummer: 2026-64 | Betaling inkoopfactuur 63854918 (huur cursusruimte december); Martijn verwerkt via de verwerklink |
| 6 | 27-12 | +112,00 | Mw Y Verbeek | Yolande maandag lessen vanaf 4 jan 2027 | Nieuwe seizoensreeks. Koppeling naar Yolande Verbeek (11078523) opgeslagen; factuur 20260347 (Seizoensreeks 60 min, 112,00) gemaakt door Claude |
| 7 | 28-12 | +315,00 | C.M. van der Voort en/of B.S.G. Greeven | Halfjaar abonnement Ineke, TRIODOS/NL/20261 | Halfjaarabonnement (3 seizoensreeksen, 21 lessen, 60 min, 52,50 per maand), in één keer betaald. Nieuw product 2186112 aangemaakt door Claude; factuur 20260348 (6 × per maand, 315,00) gemaakt door Claude |
| 8 | 29-12 | -15,50 | The Crimson Cricket Internet Services | 20260097 | Betaling inkoopfactuur 63893073 (Vodafone Family december, doorbelast); Martijn verwerkt via de verwerklink |
