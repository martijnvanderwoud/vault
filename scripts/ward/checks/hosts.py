"""Hostcheck: de hostlijst uit ~/.ssh/config (de `Host`-regels zonder wildcard) tegenover de hosts in
de referentie.

`warn` bij een host die erbij komt (niet in de referentie) of die uit de config verdwijnt. De
referentie pas ik bewust met de hand aan, nooit automatisch. Maakt geen SSH-verbinding.
"""
import ssh

NAAM = 'hosts'


def check(hosts, referentie):
    """{host: (uitkomst, details)} voor de hostlijst tegenover de hosts uit de referentie."""
    result = {}
    for host in hosts:
        result[host] = ('ok', 'in de referentie') if host in referentie else (
            'warn', 'nieuwe host, niet in de referentie')
    for host in referentie:
        if host not in hosts:
            result[host] = ('warn', 'ontbreekt in %s' % ssh.SSH_CONFIG)
    return result
