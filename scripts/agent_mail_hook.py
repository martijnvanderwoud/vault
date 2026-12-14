#!/usr/bin/python3
"""PreToolUse-hook voor de Gmail-tools van een headless agent (Ward, Loes): alleen mail aan mij.

    agent_mail_hook.py AGENT

AGENT is de naam van de agent, voor de redenen in een weigering; zonder naam weigert de hook alles.
De agent leest uitvoer van hosts of logs, en een allowlist bepaalt niet aan wie `send_message`
mailt. Daarom weigert deze hook elke Gmail-tool behalve `send_message`, en `send_message` zodra `to`, `cc` of
`bcc` een ander adres bevat dan ONTVANGER, `to` leeg is of er een `draftId` is (een concept wordt
verstuurd zoals het is, met zijn eigen ontvangers). Een reply in een bestaande thread weigert hij
ook. Bij een fout in de invoer weigert hij, nooit stil doorlaten.
Achtergrond: gebieden/werk/pompkracht/bewaking/ward-bewaking/ward-bewaking-logboek.md, stap 3 en 9, en
gebieden/werk/pompkracht/bewaking/loes-logbewaking/loes-logbewaking-beslissingen.md.
"""
import json
import sys

ONTVANGER = 'martijn@crimsoncricket.nl'
SEND = 'mcp__claude_ai_Gmail__send_message'


def bezwaar(invoer, agent):
    """Waarom deze tool-aanroep niet mag, of None als hij mag."""
    tool = invoer.get('tool_name')
    if tool != SEND:
        return '%s mag alleen %s gebruiken, niet %s' % (agent, SEND, tool)
    velden = invoer.get('tool_input') or {}
    for veld in ('draftId', 'replyThreadId', 'replyToMessageId'):
        if velden.get(veld):
            return '%s verstuurt geen concept en antwoordt niet in een thread (%s)' % (agent, veld)
    if not velden.get('to'):
        return '`to` ontbreekt'
    for veld in ('to', 'cc', 'bcc'):
        adressen = velden.get(veld) or []
        if isinstance(adressen, str):
            adressen = [adressen]
        anders = [a for a in adressen if str(a).strip().lower() != ONTVANGER]
        if anders:
            return '%s mailt alleen aan %s, niet aan %s (%s)' % (agent, ONTVANGER, ', '.join(map(str, anders)), veld)
    return None


def main():
    try:
        if len(sys.argv) != 2 or not sys.argv[1].strip():
            raise ValueError('gebruik: agent_mail_hook.py AGENT')
        reden = bezwaar(json.load(sys.stdin), sys.argv[1])
    except Exception as e:  # onleesbare invoer: weigeren
        reden = 'hook kon de invoer niet lezen: %s' % e
    if reden:
        json.dump({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                          'permissionDecisionReason': reden}}, sys.stdout)


if __name__ == '__main__':
    main()
