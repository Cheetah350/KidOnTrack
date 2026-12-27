"""Exercise the actual guided shell path without root, a Docker socket or family data."""
import hashlib
import os
from pathlib import Path
import pty
import re
import shutil
import subprocess

from kidontrack import db, installation


def test_guided_compose_in_private_terminal(tmp_path, monkeypatch):
    folder = Path(__file__).resolve().parents[1]
    shutil.copyfile(folder / 'packaging/rc1/setup.sh', tmp_path / 'setup.sh')
    fake = tmp_path / 'bin'
    fake.mkdir()
    for name, body in {
        'id': 'echo 0',
        'chown': 'test "$1" = 10001:10001',
        'uname': 'if [ "$1" = -m ]; then echo x86_64; else echo Linux; fi',
        'docker': """case "$*" in
            "container inspect kidontrack") exit 1 ;;
            *Architecture*) echo amd64/linux ;;
            *Labels*) cat COMMIT.txt ;;
            *Id*) cat IMAGE-ID.txt ;;
            *init-admin*) exit 7 ;;
            *) echo "$*" >>commands ;;
        esac""",
    }.items():
        tool = fake / name
        tool.write_text('#!/bin/sh\n' + body + '\n')
        tool.chmod(0o700)
    for name, content in [('COMMIT.txt', 'a'*40), ('IMAGE-ID.txt', 'sha256:'+'1'*64),
                          ('kidontrack-v0.9RC1-amd64.tar', 'fixture')]:
        (tmp_path / name).write_text(content)
    (tmp_path / 'SHA256SUMS').write_text(hashlib.sha256(b'fixture').hexdigest() + '  kidontrack-v0.9RC1-amd64.tar\n')
    env = dict(os.environ, PATH=str(fake) + ':/usr/bin:/bin')
    monkeypatch.setattr(db, 'DB', tmp_path / 'data/myroutine.sqlite3')
    master, slave = pty.openpty()
    try:
        proc = subprocess.Popen(['bash', 'setup.sh', '--guided'], cwd=tmp_path, env=env,
                                stdin=slave, stdout=slave, stderr=slave)
        os.write(master, b'https://family.example.test\nYES\n')
        assert proc.wait(timeout=10) == 0
        output = os.read(master, 8192)
        code, = re.findall(rb'[0-9a-f]{64}', output)
        assert installation.read_marker() == hashlib.sha256(code).hexdigest()
        assert b'https://family.example.test/#setup' in output
        assert code not in (tmp_path / '.env').read_bytes() + (tmp_path / 'commands').read_bytes()
        assert 'compose up -d --no-build' in (tmp_path / 'commands').read_text()
        assert subprocess.call(['bash', 'setup.sh', '--guided'], cwd=tmp_path, env=env,
                               stdin=slave, stdout=slave, stderr=slave, timeout=5) == 1
        assert installation.read_marker() == hashlib.sha256(code).hexdigest()
    finally:
        os.close(slave)
        os.close(master)
