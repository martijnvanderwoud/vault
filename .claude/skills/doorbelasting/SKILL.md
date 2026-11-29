---
name: doorbelasting
description: Belast na een Ziggo- of Vodafone-factuur het privé- en het White Sun-deel door - zet de factuur aan Familie van der Woud - de Jonge en die aan White Sun Qigong met de vaste bedragen als conceptfactuur in Acumulus, haalt na mijn akkoord de PDF's op naar Google Drive, zet de mail aan Franca met de PDF als concept in Gmail en boekt de White Sun-factuur als uitgave in Franca's Acumulus (via inkoopfactuur). Gebruik deze skill zodra ik vraag om de Ziggo- of Vodafone-factuur te verdelen, te verrekenen of door te belasten, de Ziggo- of Vodafone-facturen voor de familie of White Sun te maken, of een gepauzeerde doorbelasting af te maken, ook als ik het woord skill niet gebruik. Niet voor het boeken van de Ziggo- of Vodafone-factuur zelf (dat is inkoopfactuur).
allowed-tools: Bash(/usr/bin/python3 -I ~/vault/scripts/acumulus.py*), Bash(ls*), Bash(cp*), Bash(shasum*), Read, Write, mcp__claude_ai_Gmail__search_threads, mcp__claude_ai_Gmail__get_thread, mcp__claude_ai_Gmail__create_draft
---

# Abonnementen doorbelasten

Draai vanuit `~/vault`. Achtergrond: [[acumulus]] (API, script, vaste id's, valkuilen),
[[facturen-archief]], en per abonnement een notitie met de verdeling, de vaste bedragen, wanneer
opnieuw rekenen en de mailtekst:

| Abonnement | Notitie | `<abonnement>` in bestandsnamen |
|---|---|---|
| Ziggo (internet en tv) | [[ziggo-doorbelasting]] | `ziggo` |
| Vodafone Family (vier nummers) | [[vodafone-doorbelasting]] | `vodafone` |

Lees eerst de notitie van het abonnement: daar staan de klanten, titels, regels, verwachte
totalen, het controlebedrag en de mailtekst die je hieronder nodig hebt.

Uitgangspunt: voer alleen uit wat hieronder of in de notitie als regel staat. Een situatie zonder
regel leg je aan mij voor met wat je ziet. Ga nooit om een fout van het script heen.

## Regels

- **Vaste bedragen** uit de notitie. Reken ze niet opnieuw uit. Wijkt het excl.-btw-totaal van
  de leveranciersfactuur af van het controlebedrag in de notitie, dan stop je en leg je het voor:
  dan maken we samen een nieuwe berekening, en die leg je vast in de notitie.
- Totalen en btw komen uit de uitvoer van `acumulus.py factuur`. Reken nooit zelf.
- **Alleen concepten.** Ik kijk ze na en maak ze zelf definitief. De mail is ook een concept.
- **Betaalstatus niet betaald.** Zet geen `paymentstatus` in het bestand, tenzij ik het zeg. Het
  script stuurt hem mee, maar Acumulus bewaart hem niet bij een concept: ik moet hem bij het
  nakijken zelf zetten (stap 4).
- **Lees `.env` niet.**
- Fout in een concept: pas het databestand aan, ik verwijder het oude concept, en dan maak je
  een nieuw. Een concept aanpassen kan niet via de API.

## 1. Leveranciersfactuur vinden

Neem de nieuwste factuur van het abonnement, of de factuur die ik noem:

```bash
ls ~/"Mijn Drive/crimsoncricket-documents/inkoop/<JJJJ>/" | grep -i <Ziggo|Vodafone>
```

Staat hij er niet, dan is hij nog niet ingeboekt: zeg dat ik eerst de inkoopfactuur moet laten
boeken en stop. Lees de PDF met de Read-tool en noteer het factuurnummer, het totaal excl. btw en
de periode van de maandelijkse kosten. De periodemaand `<JJJJ-MM>` is de maand van die periode.

Controleer dat er nog niet is doorbelast:

- `data/facturen/<JJJJ-MM>-<abonnement>-familie.json` en `...-<abonnement>-white-sun.json`
  bestaan nog niet. Bestaan ze wel, ga dan verder bij `Hervatten`.
- Geen bestand heeft het factuurnummer van de leverancier al in `bronnen`.

## 2. Databestanden schrijven

Schrijf beide bestanden naar het voorbeeld van de vorige maand (`ls data/facturen/ | grep
<abonnement>`), met klant, titel en regels uit de notitie. Pas alleen de periode (in de titel of
in de regels, zoals de notitie zegt) en de bestandsnaam van de leveranciersfactuur in `bronnen`
aan; laat `conceptid` en `factuurnummer` weg. Geen `issuedate`: Acumulus neemt dan vandaag.

```json
{
  "contactid": 72640,
  "template": 2982,
  "costcenter": 9410,
  "description": "Vodafone Family - november 2026",
  "bronnen": ["Vodafone-320238769553.pdf"],
  "regels": [
    {"product": "Family Member", "unitprice": "12.81", "vatrate": 21, "quantity": 1}
  ]
}
```

## 3. Testen en concepten maken

```bash
/usr/bin/python3 -I ~/vault/scripts/acumulus.py factuur data/facturen/<JJJJ-MM>-<abonnement>-familie.json --test
/usr/bin/python3 -I ~/vault/scripts/acumulus.py factuur data/facturen/<JJJJ-MM>-<abonnement>-white-sun.json --test
```

Geen fouten en de totalen uit de notitie? Draai beide zonder `--test` en zet elk `conceptid` uit
de uitvoer als `"conceptid": <id>` in het bijbehorende databestand.

## 4. Stoppunt: ik kijk de concepten na

Geef me per concept klant, regels, totaal en conceptid, en wat ik moet nakijken: titel,
factuurdatum, sjabloon Standaard, kostenplaats Algemeen, en **betaalstatus: zelf op niet betaald
zetten**. Wacht tot ik zeg dat de facturen definitief zijn.

## 5. PDF's ophalen

```bash
/usr/bin/python3 -I ~/vault/scripts/acumulus.py pdf <conceptid>
```

Voor beide concepten. Lees elke PDF met de Read-tool en controleer klant, titel, regels en totaal
tegen het databestand. Zet `"factuurnummer": "<nummer>"` in het databestand.

## 6. Concept-mail aan Franca

Alleen voor White Sun Qigong; de familiefactuur wordt niet verstuurd. Onderwerp en tekst staan in
de notitie.

De PDF gaat als bijlage mee via een bestandsreferentie. Een pad in `~/Mijn Drive` werkt daarvoor
niet; kopieer de PDF eerst naar je scratchpad-directory:

```bash
cp ~/"Mijn Drive/crimsoncricket-documents/verkoop/<JJJJ>/Factuur_<nummer>.pdf" <scratchpad>/
shasum -a 256 <scratchpad>/Factuur_<nummer>.pdf
```

Maak met `create_draft` (claude.ai Gmail, zakelijk account) een concept aan
`franca@whitesunqigong.nl`, met als bijlage `content`
`sha256:<hash>:<volledig pad in de scratchpad>`, `filename` `Factuur_<nummer>.pdf` en `mimeType`
`application/pdf`. Lukt de bijlage niet, maak het concept dan zonder en zeg me dat ik
`Factuur_<nummer>.pdf` zelf moet bijvoegen, met het volledige pad.

## 7. Inboeken bij White Sun

Alleen de White Sun-factuur. Volg de skill `inkoopfactuur` voor administratie White Sun Qigong,
met als bron mijn eigen factuur `verkoop/<JJJJ>/Factuur_<nummer>.pdf` (leverancier
`The-Crimson-Cricket`) en de titel van de factuur als omschrijving. Die skill heeft een eigen
stoppunt voor het voorstel; boek pas na mijn akkoord.

## Hervatten

Bestaan de databestanden al, dan per bestand:

- **Geen `conceptid`**: ga verder bij stap 3.
- **Wel een `conceptid`, geen `factuurnummer`**: vraag of de factuur definitief is en ga verder
  bij stap 5.
- **Wel een `factuurnummer`** (White Sun): kijk in Gmail of er al een concept of verzonden mail
  met dat nummer is. Zo niet, ga verder bij stap 6. Bestaat
  `data/uitgaven/white-sun/The-Crimson-Cricket-<nummer>.json` niet of zonder `entryid`, ga dan
  verder bij stap 7.

## Antwoord

Kort, in het Nederlands: beide factuurnummers en totalen uit de uitvoer, de paden van de PDF's,
de link naar het concept in Gmail (met of zonder bijlage) en het boekstuknummer in Franca's
Acumulus.
