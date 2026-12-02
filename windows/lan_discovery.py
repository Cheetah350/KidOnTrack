"""Temporary, opt-in DNS-SD advertisement. Hints are not identity credentials."""
import argparse
import ipaddress
import secrets
import signal
import socket
import sys
import threading

from windows.local_endpoint import endpoint

SERVICE = '_kidontrack._tcp.local.'
DURATION = 120
LAN4 = tuple(ipaddress.ip_network(n) for n in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16'))


def advertisement(origin, bind):
    url, address, host_ip = endpoint(origin, bind)
    if not any(address.version == n.version and address in n for n in LAN4):
        raise ValueError('Discovery requires a private IPv4 LAN interface')
    if host_ip is None and not url.hostname.endswith(('.local','.home.arpa')):
        raise ValueError('Discovery requires a local DNS name or private IPv4 address')
    canonical = 'https://' + url.hostname
    if url.port not in (None,443):
        canonical += ':' + str(url.port)
    if len(canonical.encode('ascii')) > 240:
        raise ValueError('Discovery origin is too long')
    return str(address), url.port or 443, {b'v':b'1',b'origin':canonical.encode('ascii')}


def announce(origin, bind, stopped=None, *, duration=DURATION, factory=None, info_factory=None):
    """No network until invoked explicitly. Never advertises credentials or a pairing URL."""
    address, port, props = advertisement(origin,bind)
    if type(duration) is not int or not 1<=duration<=DURATION:
        raise ValueError('Invalid discovery duration')
    if factory is None or info_factory is None:
        from zeroconf import Zeroconf, ServiceInfo, IPVersion
        factory = lambda ip: Zeroconf(interfaces=[ip], ip_version=IPVersion.V4Only)
        info_factory = ServiceInfo
    stopped = stopped if stopped is not None else threading.Event()
    tag = secrets.token_hex(5)
    info = info_factory(SERVICE, 'KidOnTrack-'+tag+'.'+SERVICE,
                        addresses=[ipaddress.ip_address(address).packed], port=port,
                        properties=props, server='kot-'+tag+'.local.',
                        host_ttl=30, other_ttl=30)
    zc = factory(address)
    try:
        zc.register_service(info)
        try:
            stopped.wait(duration)
        finally:
            zc.unregister_service(info)
    finally:
        zc.close()



def require_local_interface(address):
    # A bind-only probe sends no packets. Avoid announcing on an address
    # belonging to another host or the container's internal bridge.
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.bind((address, 0))


def main(argv=None, *, publish=announce, check_interface=require_local_interface):
    """Host-side, foreground helper; no server or container changes."""
    parser = argparse.ArgumentParser(description='Announce a local HTTPS origin temporarily.')
    parser.add_argument('--origin', required=True)
    parser.add_argument('--bind', required=True, help='Private IPv4 address on this host')
    parser.add_argument('--duration', type=int, default=DURATION)
    args = parser.parse_args(argv)
    stopped = threading.Event()
    previous = {}
    try:
        address, _, _ = advertisement(args.origin, args.bind)
        if not 1 <= args.duration <= DURATION:
            raise ValueError('Invalid discovery duration')
        check_interface(address)
        # Graceful stop on Ctrl-C and termination, including host shutdown.
        for sig in (signal.SIGINT, signal.SIGTERM):
            previous[sig] = signal.signal(sig, lambda *_: stopped.set())
        publish(args.origin, address, stopped, duration=args.duration)
        return 0
    except Exception:
        print('Discovery unavailable; verify the selected host interface, origin and optional zeroconf installation.', file=sys.stderr)
        return 1
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)


if __name__ == '__main__':
    raise SystemExit(main())
