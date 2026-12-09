"""Read-only local diagnostic for the replaceable DNS-SD library."""
import sys
from importlib.metadata import version


def report():
    # Diagnostic only: do not leave bytecode in a package being inspected.
    sys.dont_write_bytecode = True
    import zeroconf
    from zeroconf import IPVersion, ServiceBrowser, ServiceInfo, Zeroconf

    info = ServiceInfo('_kidontrack._tcp.local.', 'Probe._kidontrack._tcp.local.',
                       port=443, properties={b'v': b'1'}, server='probe.local.')
    return {'distribution': version('zeroconf'), 'library': zeroconf.__version__,
            'service_info': bool(IPVersion.V4Only and ServiceBrowser and Zeroconf
                                 and info.port == 443 and info.properties.get(b'v') == b'1')}
