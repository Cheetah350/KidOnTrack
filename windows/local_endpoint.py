"""Shared, dependency-free validation for local HTTPS endpoints."""
import ipaddress
import re
from urllib.parse import urlsplit


PRIVATE = tuple(ipaddress.ip_network(x) for x in (
    '127.0.0.0/8', '10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16',
    '::1/128', 'fc00::/7'))


def endpoint(origin, bind):
    if not isinstance(origin, str) or not isinstance(bind, str):
        raise ValueError('Invalid endpoint')
    if not re.fullmatch(r'https://[A-Za-z0-9.:\[\]-]+', origin):
        raise ValueError('A canonical HTTPS origin without a path is required')
    url = urlsplit(origin)
    if not url.hostname or url.username or url.password or url.path or url.query or url.fragment:
        raise ValueError('A canonical HTTPS origin without a path is required')
    if url.netloc.endswith(':'):
        raise ValueError('Invalid port')
    port = 443 if url.port is None else url.port
    if not 1 <= port <= 65535:
        raise ValueError('Invalid port')
    address = ipaddress.ip_address(bind)
    if not any(address.version == n.version and address in n for n in PRIVATE):
        raise ValueError('Select a private LAN or loopback bind address')
    try:
        host_ip = ipaddress.ip_address(url.hostname)
    except ValueError:
        host_ip = None
    if host_ip is not None and host_ip != address:
        raise ValueError('The HTTPS address must match the selected bind IP')
    if url.hostname == 'localhost' and not address.is_loopback:
        raise ValueError('localhost requires a loopback bind')
    if host_ip is None:
        labels = url.hostname.split('.')
        if len(url.hostname) > 253 or not all(
                re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', label)
                for label in labels):
            raise ValueError('Invalid DNS name')
    return url, address, host_ip
