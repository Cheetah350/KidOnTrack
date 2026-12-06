import socket
import struct

import pytest
from android_q2_dns import answer, HOST, ADDRESS


def query(name=HOST, kind=1, cls=1, flags=0x100):
    return (struct.pack('!6H', 123, flags, 1, 0, 0, 0) +
            b''.join(bytes([len(part)]) + part.encode() for part in name.split('.')) +
            b'\0' + struct.pack('!HH', kind, cls))


def test_exact_a_record():
    reply = answer(query(HOST.upper()))
    assert struct.unpack_from('!6H', reply) == (123, 0x8180, 1, 1, 0, 0)
    assert reply[-4:] == socket.inet_aton(ADDRESS)


def test_no_ipv6_or_external_resolution():
    assert struct.unpack_from('!6H', answer(query(kind=28)))[1:4] == (0x8180, 1, 0)
    for name in ['example.com', HOST+'.example', 'other.home.arpa']:
        assert struct.unpack_from('!6H', answer(query(name)))[1:4] == (0x8183, 1, 0)
    assert struct.unpack_from('!6H', answer(query(cls=3)))[1:4] == (0x8183, 1, 0)
    malformed_labels = query()[:12] + b'\x0cfixture.home\x04arpa\0\x00\x01\x00\x01'
    assert struct.unpack_from('!6H', answer(malformed_labels))[1:4] == (0x8183, 1, 0)


@pytest.mark.parametrize('bad', [b'', query()[:15], query()[:-1], query(flags=0x8000),
                                 query()[:12]+b'\xc0\x0c\x00\x01\x00\x01', b'x'*513])
def test_malformed_packet(bad):
    assert answer(bad) is None
