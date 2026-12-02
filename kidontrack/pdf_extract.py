"""Bounded private document text extraction in an isolated short-lived child process."""
import sys,io,resource
resource.setrlimit(resource.RLIMIT_AS,(110*1024*1024,110*1024*1024))
resource.setrlimit(resource.RLIMIT_CPU,(8,9))
from pypdf import PdfReader
raw=sys.stdin.buffer.read(5_000_001)
if len(raw)>5_000_000:raise ValueError('File limit')
r=PdfReader(io.BytesIO(raw),strict=True)
if r.is_encrypted or len(r.pages)>30:raise ValueError('PDF limit')
length=0
for p in r.pages:
    text=p.extract_text() or '';length+=len(text)
    if length>500_000:raise ValueError('Text limit')
    print(text)
