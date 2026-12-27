"""Require a successful Android instrumentation result, including expected test count."""
import argparse
from pathlib import Path
import re


def failure_summary(output):
    """Report only fixed test names, known exception categories and source line numbers."""
    names = ('testLifecyclePhase', 'testCanonicalIdentity', 'testMalformedResponses', 'testFreshSignedSetup', 'testSignedLoaderRecovery')
    ran = [name for name in names if 'INSTRUMENTATION_STATUS: test=' + name in output]
    errors = [name for name in ('AssertionFailedError', 'NullPointerException', 'SecurityException',
               'IllegalStateException', 'IllegalArgumentException', 'ClassNotFoundException',
               'NoClassDefFoundError', 'VerifyError', 'NoSuchMethodError', 'OutOfMemoryError',
               'IOException', 'RuntimeException', 'AssertionError', 'Resources$NotFoundException',
               'IllegalAccessError', 'UnsatisfiedLinkError', 'NoSuchFieldError', 'ExceptionInInitializerError', 'Process crashed', 'shortMsg=')
              if name in output]
    locations = re.findall(r'\b(NativeSignedSetupDeviceTest|NativeAuthResponseDeviceTest|MainActivity|'
                           r'NativeShellWeb|NativeAssociatedDeviceTest|VerifiedShellStore)\.java:([0-9]{1,5})\b', output)
    return 'tests ' + ','.join(ran) + ' / errors ' + ','.join(errors) + ' / lines ' + ','.join(
        dict.fromkeys(name + '#' + line for name, line in locations[:10]))


def verify(output, count):
    if count <= 0:
        raise ValueError('Positive expected test count required')
    codes = re.findall(r'^INSTRUMENTATION_CODE: (-?\d+)\s*$', output, re.M)
    summaries = re.findall(r'^OK \((\d+) tests?\)\s*$', output, re.M)
    if codes != ['-1'] or summaries != [str(count)] or re.search(
            r'FAILURES!!!|INSTRUMENTATION_FAILED|INSTRUMENTATION_ABORTED|INSTRUMENTATION_RESULT: shortMsg=', output):
        raise RuntimeError('Android instrumentation did not complete the exact expected suite. ' + failure_summary(output))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log', type=Path)
    parser.add_argument('--count', required=True, type=int)
    args = parser.parse_args()
    try:
        verify(args.log.read_text(), args.count)
    except RuntimeError as error:
        print(f'::error::{error}', flush=True)
        raise
    print(f'Android instrumentation: {args.count} tests passed')
