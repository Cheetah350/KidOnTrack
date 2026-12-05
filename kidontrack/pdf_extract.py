"""Bounded private document text extraction in a short-lived child process."""
import io
import sys

MEMORY_LIMIT = 110 * 1024 * 1024
CPU_SECONDS = 8


def _windows_limits():
    """Assign this worker to a restricted Job before reading untrusted input.

    Keep the non-inheritable Job handle open until process exit. Assignment
    failure (including an incompatible outer Job) must abort extraction.
    """
    import ctypes as c
    from ctypes import wintypes as w

    class Basic(c.Structure):
        _fields_ = [('process_time', c.c_int64), ('job_time', c.c_int64),
                    ('flags', w.DWORD), ('min_ws', c.c_size_t),
                    ('max_ws', c.c_size_t), ('active_processes', w.DWORD),
                    ('affinity', c.c_size_t), ('priority', w.DWORD),
                    ('scheduling', w.DWORD)]

    class Extended(c.Structure):
        _fields_ = [('basic', Basic), ('io', c.c_uint64 * 6),
                    ('process_memory', c.c_size_t), ('job_memory', c.c_size_t),
                    ('peak_process_memory', c.c_size_t), ('peak_job_memory', c.c_size_t)]

    kernel = c.WinDLL('kernel32', use_last_error=True)
    kernel.CreateJobObjectW.argtypes = [c.c_void_p, w.LPCWSTR]
    kernel.CreateJobObjectW.restype = w.HANDLE
    kernel.SetInformationJobObject.argtypes = [w.HANDLE, c.c_int, c.c_void_p, w.DWORD]
    kernel.SetInformationJobObject.restype = w.BOOL
    kernel.GetCurrentProcess.argtypes = []
    kernel.GetCurrentProcess.restype = w.HANDLE
    kernel.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
    kernel.AssignProcessToJobObject.restype = w.BOOL
    kernel.CloseHandle.argtypes = [w.HANDLE]
    kernel.CloseHandle.restype = w.BOOL
    job = kernel.CreateJobObjectW(None, None)
    if not job:
        raise c.WinError(c.get_last_error())
    limits = Extended()
    # PROCESS_TIME | ACTIVE_PROCESS | PROCESS_MEMORY | KILL_ON_JOB_CLOSE
    limits.basic.flags = 0x2 | 0x8 | 0x100 | 0x2000
    limits.basic.process_time = CPU_SECONDS * 10_000_000  # 100 ns units
    limits.basic.active_processes = 1
    limits.process_memory = MEMORY_LIMIT
    if not kernel.SetInformationJobObject(job, 9, c.byref(limits), c.sizeof(limits)) or not kernel.AssignProcessToJobObject(job, kernel.GetCurrentProcess()):
        error = c.get_last_error()
        kernel.CloseHandle(job)
        raise c.WinError(error)
    return job


def apply_limits():
    if sys.platform == 'win32':
        return _windows_limits()
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_LIMIT, MEMORY_LIMIT))
    resource.setrlimit(resource.RLIMIT_CPU, (CPU_SECONDS, CPU_SECONDS + 1))


def main():
    # Do not parse anything if the platform cannot enforce its limits.
    job = apply_limits()
    from pypdf import PdfReader
    raw = sys.stdin.buffer.read(5_000_001)
    if len(raw) > 5_000_000:
        raise ValueError('File limit')
    reader = PdfReader(io.BytesIO(raw), strict=True)
    if reader.is_encrypted or len(reader.pages) > 30:
        raise ValueError('PDF limit')
    length = 0
    for page in reader.pages:
        text = (page.extract_text() or '') + '\n'
        length += len(text)
        if length > 500_000:
            raise ValueError('Text limit')
        sys.stdout.buffer.write(text.encode('utf-8'))
    sys.stdout.buffer.flush()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
