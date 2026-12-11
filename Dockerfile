FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends nginx libnginx-mod-http-brotli-filter \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_ROOT_USER_ACTION=ignore \
    MPLCONFIGDIR=/tmp/matplotlib

WORKDIR /app
COPY pyproject.toml README.md LICENSE NOTICE.md ./
COPY meteogram meteogram
RUN pip install . && useradd meteogram
COPY site.toml docker/nginx.conf docker/start.sh ./

USER meteogram
STOPSIGNAL SIGQUIT
EXPOSE 8000
# Everything the container writes goes to /tmp, so the root filesystem can be read-only.
CMD ["/app/start.sh"]
