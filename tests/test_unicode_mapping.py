import json
from pathlib import Path
import runpy

import pytest

V = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'scripts/verify_unicode_mapping.py'))
FIXTURE = b'''# IdnaMappingTable-8.0.0.txt
0000..0040 ; disallowed # comment
0041 ; mapped ; 0061
0042..00AC ; valid
00AD ; ignored ;
00AE..10FFFF ; valid ; ; NV8
'''


def test_exact_mapping_generation_and_source_version(tmp_path):
    source = tmp_path / 'source.txt'
    mapping = tmp_path / 'mapping.json'
    source.write_bytes(FIXTURE)
    expected = b'[[[0,64],"disallowed"],[[65,65],"mapped",[97]],[[66,172],"valid"],[[173,173],"ignored",[]],[[174,1114111],"valid",[],"NV8"]]'
    mapping.write_bytes(expected)
    result = V['verify'](source, mapping, '8.0.0')
    assert result['relation'] == 'exact-generator-output'
    with pytest.raises(ValueError, match='version'):
        V['verify'](source, mapping, '7.0.0')
    mapping.write_bytes(expected + b'\n')
    with pytest.raises(ValueError, match='exact npm mapping'):
        V['verify'](source, mapping, '8.0.0')
    mapping.write_bytes(expected)
    source.write_bytes(FIXTURE.replace(b'0061', b'0062'))
    with pytest.raises(ValueError, match='exact npm mapping'):
        V['verify'](source, mapping, '8.0.0')


@pytest.mark.parametrize('bad', [
    FIXTURE.replace(b'0042..00AC', b'0043..00AC'),
    FIXTURE.replace(b'0042..00AC', b'0041..00AC'),
    FIXTURE.replace(b'10FFFF', b'10FFFE'),
    FIXTURE.replace(b'0061', b'110000'),
    FIXTURE.replace(b'mapped', b'unknown'),
])
def test_reject_incomplete_or_invalid_mapping(bad):
    with pytest.raises(ValueError):
        V['generate'](bad)
