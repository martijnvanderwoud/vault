# Persoonlijke agentic OS

Obsidian-vault voor dagelijkse werk- en privézaken: urenregistratie, terugkerende
taken, lijsten en kennis. Claude Code werkt hier als assistent.

## Mapstructuur

- `inbox/` ongesorteerde input
- `dagboek/` daily notes: `dagboek/JJJJ/JJJJ-MM-DD.md`
- `gebieden/` werk (`werk/`), privé (`prive/`) en andere domeinen; een lopend plan staat als
  `<onderwerp>-plan.md` in de map van zijn onderwerp
- `gebieden/agents/` autonome agents: één notitie per agent, de afspraak voor run-notities
  (`agent-runs.md`), het gegenereerde `dashboard.md` en de documentatie van dashboard en watcher
  (`agents-dashboard/`)
- `gebieden/tools/` tools en koppelingen (MCP's, scripts): hoe Claude ze gebruikt, en hoe ze zijn opgezet en onderhouden
- `lijsten/` boeken, bewaarplekken, ideeën
- `data/` gestructureerde data (CSV, JSON)
- `scripts/` deterministische helpers
- `.claude/skills/` skills (komen later)

Achtergrond, beslissingen en roadmap van de vault: `gebieden/vault/`. Hoe je met mij werkt en waar
je van afblijft: `gebieden/vault/werkafspraken.md` (lees die bij vragen over wat je zelf mag doen).

## Conventies

- Elke notitie heeft YAML-frontmatter met minimaal `description` (één regel) en
  optioneel `tags`.
- Eén onderwerp per notitie. Bestandsnamen in kebab-case, houd ze stabiel
  (hernoem niet zonder reden: links breken).
- Links tussen notities als `[[notitie]]`.
- Cijfers (uren, bedragen) nooit uit het hoofd rekenen: altijd via een script in
  `scripts/` op data in `data/`.
- Geen paden van deze machine (`/Users/martijn/…`) in settings, skills, scripts of notities:
  gebruik `~/`, een relatief pad of `$HOME`. Uitzonderingen alleen waar het technisch niet anders
  kan, en dan met de reden erbij.
- Antwoord in het Nederlands.

## Gegenereerde bestanden

- `index.md` in elke map is gegenereerd door `scripts/build_index.py`.
  Nooit met de hand bewerken: het script overschrijft ze.
- `gebieden/agents/dashboard.md` is gegenereerd door `scripts/agent_dashboard.py` (de watcher
  draait het). Niet met de hand bewerken, en het staat niet in git.
- Hooks (`.claude/settings.json`): na elke Write/Edit wordt `build_index.py`
  gedraaid; bij SessionEnd worden de indexen herbouwd en wordt automatisch
  gecommit (geen push).
- Commit je zelf, vanuit de vault of vanuit een projectsessie met `--add-dir ~/vault`,
  draai dan eerst `python3 ~/vault/scripts/build_index.py` en neem gewijzigde
  `index.md`-bestanden mee in de commit. De hooks van de vault draaien niet mee in een
  projectsessie, dus anders gaat de commit met een verouderde index de deur uit.

## Geheimen

- API-sleutels staan in `.env` (niet in git); `.env.example` toont de namen.
- Lees `.env` niet zelf uit (dat blokkeert een deny-regel). Scripts in `scripts/` lezen de
  sleutels zelf en tonen ze nooit. YouTrack-commands, zoals een issue op een bord zetten:
  `/usr/bin/python3 -I ~/vault/scripts/youtrack_command.py <issue> "<command>"`.
