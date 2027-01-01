#!/bin/sh
# Builds the site once, then serves it; restart the container for a new forecast. With
# QUIT_AFTER_SECONDS set, it quits after that time, so that a restart policy restarts it.

config=/app/site.toml
# An inline config comes as a variable: Compose cannot put a file into a read-only container.
if [ -n "${SITE_TOML:-}" ]; then
    config=/tmp/site.toml
    printf '%s\n' "$SITE_TOML" > "$config"
fi

python -m meteogram.site --config "$config" --out /tmp/site
status=$?
# 1 means some locations failed: serve the others. Anything else, like a bad config, is fatal.
if [ "$status" -gt 1 ]; then
    exit "$status"
fi
if [ -n "${QUIT_AFTER_SECONDS:-}" ]; then
    # $$ is this shell, which nginx replaces below: the signal asks nginx to quit.
    (sleep "$QUIT_AFTER_SECONDS" && kill -QUIT $$) &
fi
exec nginx -e stderr -c /app/nginx.conf
