FROM python:3.14-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    gcc \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy pyproject.toml
COPY pyproject.toml .

# Install dependencies
RUN pip install --no-cache-dir .

# Copy the core code
COPY ./core ./core

# Copy the entrypoint script
COPY deployment/docker/api/entrypoint.sh /usr/local/bin/entrypoint.sh
RUN chmod +x /usr/local/bin/entrypoint.sh

# Create a non-root user to run the app
RUN addgroup --system --gid 1000 appgroup && \
    adduser --system --uid 1000 --ingroup appgroup appuser

# Create cache and log directories with correct permissions
RUN mkdir -p /app/.cache /app/logs && \
    chown -R appuser:appgroup /app

# The Magic Fix: Strip Windows carriage returns (\r) and set permissions
RUN sed -i 's/\r$//' /usr/local/bin/entrypoint.sh && \
    chmod +x /usr/local/bin/entrypoint.sh

USER appuser

EXPOSE 8000


# Start FastAPI application using the entrypoint
ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
