import io
from pathlib import Path
import runpy
import tarfile

import pytest

M = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'scripts/stage_vapid_source.py'))


def test_exact_upstream_source_archive(tmp_path):
    payload = {'LICENSE': b'fixture notice', 'py_vapid/__init__.py': b'# synthetic\n'}
    expected = {name: M['blob'](raw) for name, raw in payload.items()}
    by_blob = {M['blob'](raw): raw for raw in payload.values()}
    archive = tmp_path / 'fixture.tar.gz'
    M['archive_tree'](archive, by_blob.__getitem__, expected)
    M['verify_archive'](archive, expected)
    again = tmp_path / 'again.tar.gz'
    M['archive_tree'](again, by_blob.__getitem__, expected)
    assert archive.read_bytes() == again.read_bytes()
    with pytest.raises(ValueError, match='Incomplete'):
        M['verify_archive'](archive, {**expected, 'pyproject.toml': M['blob'](b'fixture')})
    with pytest.raises(ValueError, match='differ'):
        M['verify_archive'](archive, {**expected, 'LICENSE': M['blob'](b'changed')})


@pytest.mark.parametrize('bad', ['extra', 'duplicate', 'symlink'])
def test_unexpected_source_member_refused(tmp_path, bad):
    archive = tmp_path / 'fixture.tar.gz'
    content = b'fixture'
    expected = {'LICENSE': M['blob'](content)}
    with tarfile.open(archive, 'w:gz') as t:
        info = tarfile.TarInfo(M['PREFIX'] + 'LICENSE')
        info.size = len(content)
        t.addfile(info, io.BytesIO(content))
        info = tarfile.TarInfo(M['PREFIX'] + ('LICENSE' if bad != 'extra' else 'extra'))
        if bad == 'symlink':
            info.type = tarfile.SYMTYPE
            info.linkname = '../LICENSE'
        t.addfile(info)
    with pytest.raises(ValueError, match='Unexpected'):
        M['verify_archive'](archive, expected)
