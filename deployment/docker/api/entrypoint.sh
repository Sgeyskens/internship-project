#!/bin/bash
set -e

# Default values if not set
HOST=${HOST:-0.0.0.0}
PORT=${PORT:-8000}

# Check if SSL certificates are provided and exist
if [ -n "$SSL_CERT_FILE" ] && [ -n "$SSL_KEY_FILE" ] && [ -f "$SSL_CERT_FILE" ] && [ -f "$SSL_KEY_FILE" ]; then
    echo "Starting Uvicorn with SSL support..."
    exec uvicorn core.api.main:app \
        --host "$HOST" \
        --port "$PORT" \
        --ssl-certfile "$SSL_CERT_FILE" \
        --ssl-keyfile "$SSL_KEY_FILE" \
        --proxy-headers \
        --forwarded-allow-ips="*"
else
    echo "Starting Uvicorn without SSL..."
    exec uvicorn core.api.main:app \
        --host "$HOST" \
        --port "$PORT" \
        --proxy-headers \
        --forwarded-allow-ips="*"
fi
