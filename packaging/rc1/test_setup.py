"""Hosted Linux acceptance of the fresh-install helper. Synthetic inputs only."""
import errno
import os
import subprocess
import pty
import select
import signal
import sys
import time

def run_setup(inputs, expected_exit, expected_output):
    pid, fd = pty.fork()
    if pid == 0:
        os.execvp('sudo', ['sudo', 'bash', 'setup.sh'])
    output = bytearray()
    sent = 0
    deadline = time.monotonic() + 180
    try:
        while True:
            if time.monotonic() > deadline:
                os.kill(pid, signal.SIGKILL)
                os.waitpid(pid, 0)
                raise AssertionError('Setup exceeded the test timeout')
            if not select.select([fd], [], [], 0.2)[0]:
                continue
            try:
                chunk = os.read(fd, 8192)
            except OSError as exc:
                if exc.errno == errno.EIO:
                    break
                raise
            if not chunk:
                break
            output.extend(chunk)
            if sent < len(inputs):
                prompt, answer = inputs[sent]
                if prompt in output:
                    os.write(fd, answer+b'\n')
                    sent += 1
        _, status = os.waitpid(pid, 0)
        code = os.waitstatus_to_exitcode(status)
        if code != expected_exit or sent != len(inputs) or expected_output not in output:
            safe = bytes(output).replace(b'OnlySyntheticFixture2026!', b'[fixture password]')
            print(safe.decode(errors='replace'), file=sys.stderr)
            raise AssertionError((code, sent))
    finally:
        os.close(fd)

if __name__ == '__main__':
    os.chdir(sys.argv[1])
    run_setup([(b'Exact private HTTPS origin',b'https://fixture.example.invalid'),
               (b'Type YES',b'YES'),
               (b'Mot de passe',b'OnlySyntheticFixture2026!'),
               (b'Confirmer',b'OnlySyntheticFixture2026!')],0,b'Open https://fixture.example.invalid')
    run_setup([],1,b'Existing .env or data found')
    assert subprocess.check_output(['sudo','cat','.env'],text=True) == (
        'MYROUTINE_BIND=127.0.0.1\nMYROUTINE_PORT=8088\nMYROUTINE_SECURE_COOKIE=true\n'
        'MYROUTINE_ORIGIN=https://fixture.example.invalid\n')
    print('Fresh installer and overwrite refusal: PASS')
