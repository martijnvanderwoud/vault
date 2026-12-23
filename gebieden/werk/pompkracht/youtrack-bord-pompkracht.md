---
description: Het Pompkracht Kanban Board in YouTrack - swimlanes, welke issue types hoofdissue en subtaak zijn, en waar staat hoe je een issue op het bord zet
tags: [werk, pompkracht, youtrack]
---

# YouTrack-bord van Pompkracht

Board `Pompkracht Kanban Board`, sprint `Kanban workflow`. Alle Pompkracht-projecten staan erop
(zie [[youtrack-projecten]] voor het project per repo, en `pompkracht-infra` met key `PKI`).

## Issue types

Het bord heeft swimlanes. Een swimlane is altijd een issue van het type:

- `Maintenance`: onderhoud, zoals de Dependabot-upgrades of een aanpassing van CI-workflows
- `Support`
- `Feature`
- `Bug`

Een hoofdissue met subtaken krijgt dus een van deze vier types, anders komt het niet als swimlane
op het bord. De subtaken eronder zijn `Task`, ook als ze in een ander project staan dan het
hoofdissue.

Een losse issue zonder subtaken krijgt het type `Task`, ook als het inhoudelijk onderhoud is. Een
swimlane zonder subtaken werkt niet prettig op het bord. Vastgelegd op 20-11-2026, na PKI-1142
(eerst als `Maintenance` aangemaakt).

Uitzondering: een issue voor een codewijziging in een applicatie komt in een swimlane, ook als het er
maar één is. Het krijgt dan een hoofdissue (bij onderhoud van het type `Maintenance`), met de `Task`
als subtaak eronder. Een issue dat eerst alleen uitzoekwerk is, blijft een losse `Task` tot blijkt dat
er een codewijziging nodig is. Dan krijgt het alsnog een hoofdissue en wordt het daar de subtaak van.
Vastgelegd op 16-12-2026, bij PI-218 en PI-216 (meteen een swimlane) en PI-217 (eerst een losse
`Task`, dezelfde dag onder PI-221 gezet toen de codewijziging nodig bleek).

Claude maakte daarna opnieuw een losse `Task` voor een codewijziging (PKP-1084, 4 spaties in de
employee UI; op 22-12-2026 alsnog onder `Maintenance` PKP-1085 gezet). Sindsdien staat deze regel
ook in de globale `~/.claude/CLAUDE.md`, zodat Claude hem bij elk nieuw issue ziet en niet alleen
als hij deze notitie leest.

## Op het bord zetten

`create_issue` van de YouTrack-MCP zet een issue niet op het bord. Hoe het wel gaat, met het command
voor dit bord: [[youtrack-op-bord-zetten]].

## Repositories in de titel

In een project met meerdere repo's (zie [[youtrack-projecten]]) noemt de samenvatting van een
subtaak de repo (`portal-employee-ui: ...`), maar die van het hoofdissue niet: dat is de titel van de
swimlane, en repo-namen maken die alleen maar lang. De beschrijving noemt de repo('s) wel, ook bij
het hoofdissue. Vastgelegd op 23-12-2026, bij PKP-1089 (eerst met
`portal-ui-common, portal-employee-ui:` in de titel).
