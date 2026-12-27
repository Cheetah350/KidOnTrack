FROM node:22-bookworm-slim@sha256:be979e5523c76fa4d5ca4ebd3099078f220aa47ec39c48ad5b5df9314debd6eb AS ocr
WORKDIR /build
COPY scripts/vendor-ocr.sh ./
COPY scripts/ocr ./ocr
RUN bash vendor-ocr.sh /vendor/tesseract

# AMD64 remains the legacy NAS target; ARM64 is tested independently in CI.
FROM python:3.13-slim-bookworm@sha256:f0fa218d5b06f9b9235024fa061cde2cb141f726de52134471053d2d9b5324a3 AS runtime
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 MYROUTINE_DATA=/app/data TZ=Europe/Brussels
WORKDIR /app
COPY requirements.txt requirements-validated.txt ./
RUN pip install --no-cache-dir --only-binary=:all: --no-binary=http-ece -r requirements.txt -c requirements-validated.txt && pip check \
 && mkdir -p /app/data && chown -R 10001:10001 /app/data
COPY LICENSE THIRD-PARTY-NOTICES.md ./
COPY licenses ./licenses
LABEL org.opencontainers.image.licenses="AGPL-3.0-only"
COPY kidontrack ./kidontrack
COPY windows/__init__.py windows/local_tls.py windows/local_endpoint.py ./windows/
COPY --from=ocr /vendor/tesseract ./kidontrack/static/vendor/tesseract
RUN chmod a+r /app/LICENSE /app/THIRD-PARTY-NOTICES.md && chmod -R a+rX /app/kidontrack /app/licenses /app/windows
USER 10001:10001
EXPOSE 8080
HEALTHCHECK --interval=60s --timeout=8s --start-period=30s --retries=3 CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/api/health',timeout=5).close()"
CMD ["python","-m","uvicorn","kidontrack.app:app","--host","0.0.0.0","--port","8080","--workers","1","--no-proxy-headers","--no-access-log"]

# Default local NAS/Pi target remains non-root, with no privileged entrypoint.
FROM runtime AS default
