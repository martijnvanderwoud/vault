---
description: Hoe Claude een YouTrack-issue op een agile board zet - create_issue van de YouTrack-MCP doet dat niet, een command via scripts/youtrack_command.py wel
tags: [tools, youtrack]
---

# YouTrack-issue op een bord zetten

`create_issue` van de YouTrack-MCP zet een issue niet op een bord. Dat gaat met een command:

```bash
/usr/bin/python3 -I ~/vault/scripts/youtrack_command.py <issue-id> "add Board <board> <sprint>"
```

Voor het Pompkracht-bord ([[youtrack-bord-pompkracht]]; lees daar eerst welke issue types en
swimlane een issue krijgt: een codewijziging in een applicatie komt altijd in een swimlane):

```bash
/usr/bin/python3 -I ~/vault/scripts/youtrack_command.py <issue-id> "add Board Pompkracht Kanban Board Kanban workflow"
```

Voor het project SH (shared hosting) is er het Shared Hosting Kanban Board, zonder sprint:

```bash
/usr/bin/python3 -I ~/vault/scripts/youtrack_command.py <issue-id> "add Board Shared Hosting Kanban Board"
```

Zet het hoofdissue en elke subtaak er apart op. Controleer het met `search_issues`:
`has: {Board <board>} issue ID: <issue-id>`, zoals `has: {Board Pompkracht Kanban Board} issue ID: <issue-id>`.
