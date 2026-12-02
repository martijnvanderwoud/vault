---
description: Creditcardbetalingen van White Sun Qigong (Franca) - inkoopfacturen in buitenlandse valuta die gearchiveerd zijn maar pas geboekt worden als het eurobedrag van het creditcardafschrift bekend is
tags: [werk, administratie, acumulus, white-sun]
---

# Creditcardbetalingen White Sun

Franca betaalt buitenlandse leveranciers (abonnementen, online cursussen) met de creditcard. In
Acumulus is dat rekening Creditcard (`accountnumber` 227929), zie [[acumulus]]. Een factuur in
dollars boeken we met het eurobedrag dat echt is afgeschreven, zoals bij Long White Cloud Qigong
($195, geboekt als €172,06). Die factuur kan dus pas geboekt worden als het creditcardafschrift
binnen is. Tot dan staat hij hieronder, en het boeken gaat via de skill `inkoopfactuur`.

## Wacht op afschrift

### Holden QiGong L47BP1NY-0001

- Gearchiveerd op 2026-12-02: `inkoop/2026/Holden-QiGong-L47BP1NY-0001.pdf` in het archief van
  White Sun ([[facturen-archief]]).
- Factuurdatum 2026-12-02, "Video Class Subscription - Annual Plan" (2 dec 2026 tot 2 dec 2027),
  US$ 347,00, nog te betalen ("Online betalen").
- **Besluit btw (2026-12-02):** zakelijk, levering van buiten de EU: `"vatrate": 0`, `"vattype": 4`.
  Dat er geen btw op de factuur staat en geen btw-nummers (niet van Holden en niet van Franca),
  maakt het geen particuliere aankoop: een dienst van buiten de EU aan een ondernemer is btw
  verlegd, Franca geeft hem aan in rubriek 4a en trekt hem af in 5b.
- **Relatie:** aangemaakt op 2026-12-02 met `acumulus.py leverancier`: Holden QiGong, contactid
  11184366 (`data/relaties/white-sun/Holden-QiGong.json`).
- **Boeking:** naar het voorbeeld van Long White Cloud Qigong (contactid 9619050):
  kostensoort 15 (Cursussen/seminars/studiereizen), kostenplaats 10213 (Algemeen), rekening
  227929 (Creditcard).
- **Besluit gemengde kosten (2026-12-02):** net als bij Long White Cloud de gemengde-kostenregel
  toepassen: Acumulus zet zelf 20% op privé (`disablelimiteddeduction` staat standaard aan, zie
  [[acumulus]]). Na het boeken controleren dat excl. 80% van incl. is.
- **Nog nodig:** het afgeschreven eurobedrag van het creditcardafschrift.
