"""Disposable emulator DNS: one synthetic IPv4 answer, never forward queries."""
import os
import socket
import struct

HOST = 'fixture.home.arpa'
ADDRESS = '10.0.2.2'  # Android emulator alias for the host loopback.


def answer(packet):
    if not 17 <= len(packet) <= 512:
        return None
    ident, flags, count, an, ns, ar = struct.unpack_from('!6H', packet)
    if flags & 0xF800 or count != 1 or an or ns:
        return None
    i, labels = 12, []
    while i < len(packet):
        n = packet[i]
        i += 1
        if n == 0:
            break
        if n > 63 or i + n > len(packet):
            return None
        labels.append(packet[i:i+n].lower())
        i += n
    if i + 4 > len(packet):
        return None
    kind, cls = struct.unpack_from('!HH', packet, i)
    question = packet[12:i+4]
    known = labels == HOST.encode().split(b'.') and cls == 1
    hit = known and kind == 1
    # NOERROR/NODATA for AAAA; NXDOMAIN for every unrelated name.
    header = struct.pack('!6H', ident, 0x8180 | (0 if known else 3), 1, int(hit), 0, 0)
    record = (b'\xc0\x0c' + struct.pack('!HHIH', 1, 1, 30, 4) + socket.inet_aton(ADDRESS)) if hit else b''
    return header + question + record


def serve():
    # Only the standard hosted-runner script calls this. Drop sudo privileges
    # immediately after binding the loopback DNS socket; no forwarding or logs.
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind(('127.0.0.1', 53))
        if os.getuid() == 0:
            uid, gid = int(os.environ['SUDO_UID']), int(os.environ['SUDO_GID'])
            if uid == 0 or gid == 0:
                raise RuntimeError('Non-root runner required')
            os.setgroups([])
            os.setgid(gid)
            os.setuid(uid)
        print('Fixture DNS ready', flush=True)
        while True:
            packet, peer = sock.recvfrom(513)
            reply = answer(packet)
            if reply is not None:
                sock.sendto(reply, peer)


if __name__ == '__main__':
    serve()
