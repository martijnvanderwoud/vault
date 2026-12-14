---
description: "Debbie-run rostering-api, gestart 2026-12-14 19:33: done (RPAAS-556)"
agent: "debbie"
status: "done"
onderwerp: "rostering-api"
issue: "RPAAS-556"
session_id: "d18ac5ab-7124-4f0c-9615-a7d1f3bc37ce"
started: "2026-12-14T19:33:34+01:00"
ended: "2026-12-14T19:35:34+01:00"
aandacht:
  - "#112 red: @apollo/server 6.0.0 needs graphql ^17.1.0. Proposal: upgrade apollo 6, graphql 17 and express5 2 together"
  - "#113 red: @as-integrations/express5 2.0.0 needs @apollo/server ^6.0.0. Proposal: handle together with #112"
  - "Latest @apollo/server now allows graphql 17. Proposal: remove the graphql major ignore from dependabot.yml"
  - "@apollo/server 6.0.0 no longer pins @graphql-tools/utils (GHSA-c4qx-w738-7hr3). The fix needs the breaking apollo 6 upgrade. Proposal: remove that section from the project file afterwards"
prs:
  - "#112@aab1ddc"
  - "#113@f7968f6"
model: "claude-opus-5-5"
kosten: 0.85
beurten: 40
geweigerd: 0
log: "~/dependabot-runs/.logs/2026-w51-rostering-api-2.jsonl"
issue_state: "In Progress"
---
# Debbie-run rostering-api

PR's bij de start: #112@aab1ddc #113@f7968f6.
