---
description: Hoe we de applicaties van Pompkracht noemen in berichten en gesprekken (Employee UI, Worker UI), ook richting Hendrik - niet vertalen naar medewerkersomgeving of werknemersportaal
tags: [pompkracht, communicatie]
---

# Namen van de applicaties

Bij Pompkracht noemen we de frontends van het portal bij hun Engelse naam, ook in Nederlandse
tekst. Hendrik gebruikt dezelfde namen. Vertaal ze dus niet, ook niet in een niet-technisch
bericht.

| Naam | Repo | Niet zo noemen |
| --- | --- | --- |
| Employee UI | `portal-employee-ui` | medewerkersomgeving |
| Worker UI | `portal-worker-ui` | werknemersportaal |

Verwijs naar een pagina in de Employee UI met het menupad, bijvoorbeeld Tarieven > Prijsafspraken:
de pagina's hebben zelf meestal geen titel. Het menu staat in `src/epics/layoutEpics.ts` van
`portal-employee-ui`.
