FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends nginx libnginx-mod-http-brotli-filter \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_ROOT_USER_ACTION=ignore \
    MPLCONFIGDIR=/tmp/matplotlib

WORKDIR /app
# Only the dependencies are installed, and before the source is copied: a source change
# then reuses this layer. The package itself runs from /app (PYTHONPATH).
COPY pyproject.toml ./
RUN python -c "import tomllib; \
        print(*tomllib.load(open('pyproject.toml', 'rb'))['project']['dependencies'], sep='\n')" \
        > /tmp/requirements.txt \
    && pip install -r /tmp/requirements.txt \
    && rm /tmp/requirements.txt \
    && useradd meteogram
COPY meteogram meteogram
COPY README.md LICENSE NOTICE.md site.toml docker/nginx.conf docker/start.sh ./

USER meteogram
STOPSIGNAL SIGQUIT
EXPOSE 8000
# Everything the container writes goes to /tmp, so the root filesystem can be read-only.
CMD ["/app/start.sh"]
