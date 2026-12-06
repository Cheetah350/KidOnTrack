"""Require a successful Android instrumentation result, including expected test count."""
import argparse
from pathlib import Path
import re


def verify(output, count):
    if count <= 0:
        raise ValueError('Positive expected test count required')
    codes = re.findall(r'^INSTRUMENTATION_CODE: (-?\d+)\s*$', output, re.M)
    summaries = re.findall(r'^OK \((\d+) tests?\)\s*$', output, re.M)
    if codes != ['-1'] or summaries != [str(count)] or re.search(
            r'FAILURES!!!|INSTRUMENTATION_FAILED|INSTRUMENTATION_ABORTED|INSTRUMENTATION_RESULT: shortMsg=', output):
        raise RuntimeError('Android instrumentation did not complete the exact expected suite')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log', type=Path)
    parser.add_argument('--count', required=True, type=int)
    args = parser.parse_args()
    verify(args.log.read_text(), args.count)
    print(f'Android instrumentation: {args.count} tests passed')
