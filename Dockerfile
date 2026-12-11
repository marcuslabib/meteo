FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_ROOT_USER_ACTION=ignore

WORKDIR /app
COPY pyproject.toml README.md LICENSE NOTICE.md ./
COPY meteogram meteogram
RUN pip install . && useradd --create-home meteogram
COPY site.toml .

USER meteogram
# Builds matplotlib's font cache once here instead of at every container start.
RUN python -c "import matplotlib.pyplot"

# http.server exits cleanly on SIGINT but, as PID 1, ignores the default SIGTERM.
STOPSIGNAL SIGINT
EXPOSE 8000
# Serves the charts that did build even if a location failed. Restart to refresh them.
CMD ["sh", "-c", "python -m meteogram.site --config site.toml --out /tmp/site; exec python -m http.server --directory /tmp/site 8000"]
