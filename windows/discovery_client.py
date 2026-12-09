"""Standalone bounded DNS-SD browser for the Windows client. No HTTPS or credentials."""
import ipaddress
import json
import re
import sys
import threading
import time
from urllib.parse import urlsplit

SERVICE = '_kidontrack._tcp.local.'
NETWORKS = tuple(ipaddress.ip_network(n) for n in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16'))


def private_ipv4(raw):
    try:
        ip=ipaddress.IPv4Address(raw)
        return any(ip in n for n in NETWORKS)
    except (ValueError,TypeError):
        return False


def hint(properties, addresses, port):
    if properties.get(b'v')!=b'1' or type(port) is not int or not 1<=port<=65535:
        return None
    raw=properties.get(b'origin')
    if not isinstance(raw,bytes) or len(raw)>240:
        return None
    try:
        value=raw.decode('ascii')
        if not re.fullmatch(r'https://[A-Za-z0-9.-]+(?::[0-9]{1,5})?',value):
            return None
        parsed=urlsplit(value)
        if (parsed.port or 443)!=port or parsed.port==0:
            return None
        host=parsed.hostname
        private={str(ipaddress.IPv4Address(x)) for x in addresses if private_ipv4(x)}
        if not private:
            return None
        if private_ipv4(host):
            if host not in private:
                return None
        elif not (host.endswith('.local') or host.endswith('.home.arpa')):
            return None
        elif not all(re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?',label) for label in host.split('.')):
            return None
        return 'https://'+host+(':'+str(port) if port!=443 else '')
    except (ValueError,TypeError,AttributeError):
        return None


class Names:
    """Bounded callback state; never resolve from the network callback thread."""
    def __init__(self):
        self.lock=threading.Lock()
        self.names=set()

    def add_service(self,zc,kind,name):
        with self.lock:
            if kind==SERVICE and len(self.names)<16 and len(name)<=256:
                self.names.add(name)

    update_service=add_service

    def remove_service(self,zc,kind,name):
        with self.lock:
            if kind==SERVICE:
                self.names.discard(name)

    def snapshot(self):
        with self.lock:
            return sorted(self.names)


def browse(interfaces, *, factory=None, browser_factory=None, clock=time.monotonic, sleep=time.sleep):
    if (not isinstance(interfaces,list) or not 1<=len(interfaces)<=8
            or not all(isinstance(x,str) and private_ipv4(x) for x in interfaces)):
        raise ValueError('Select private IPv4 interfaces')
    if factory is None or browser_factory is None:
        from zeroconf import Zeroconf, ServiceBrowser, IPVersion
        factory=lambda ips:Zeroconf(interfaces=ips,ip_version=IPVersion.V4Only)
        browser_factory=lambda zc,listener:ServiceBrowser(zc,SERVICE,listener=listener)
    listener=Names()
    zc=factory(sorted(set(interfaces)))
    try:
        browser=browser_factory(zc,listener)
        try:
            deadline=clock()+8
            sleep(4)
            found=set()
            for name in listener.snapshot():
                remaining=int((deadline-clock())*1000)
                if remaining<=0:
                    break
                info=zc.get_service_info(SERVICE,name,timeout=min(500,remaining))
                if info:
                    value=hint(info.properties,info.parsed_addresses(),info.port)
                    if value:
                        found.add(value)
            return sorted(found)
        finally:
            browser.cancel()
    finally:
        zc.close()


def main():
    try:
        if sys.argv[1:] == ['--check-zeroconf']:
            from windows.discovery_runtime import report
            print(json.dumps(report()),flush=True)
            return 0
        raw=sys.stdin.readline(2049)
        if len(raw)>2048:
            raise ValueError('Input too long')
        print(json.dumps(browse(json.loads(raw))),flush=True)
        return 0
    except Exception:
        # Never echo advertisements or local network details.
        return 1


if __name__=='__main__':
    raise SystemExit(main())
