# Astatine Docker Deployment

This directory contains the Docker Compose configuration for running the full Astatine stack in a containerized environment. This setup is optimized for security, scalability, and ease of use, including automated SSL certificate management.

## 🏗 Architecture

The stack consists of the following services:

1.  **`astatine-web` (Nginx)**: The entry point. Handles TLS termination, serves static frontend files, and proxies requests to the API.
2.  **`astatine-api` (FastAPI)**: The core backend and workflow engine.
3.  **`astatine-db` (PostgreSQL)**: Stores project data, investigation states, and execution history.
4.  **`mcp-server`**: Executes security tools via the Model Context Protocol.
5.  **`astatine-certbot`**: Manages Let's Encrypt certificates and performs automatic renewals.
6.  **`astatine-permission-fixer`**: A one-time init container that ensures correct file permissions on shared volumes.

## 🚦 Getting Started

### 1. Prerequisites
- Docker Engine 24.0+
- Docker Compose V2

### 2. Configuration
Copy the `.env.example` file and customize it for your environment:

```bash
cp .env.example .env
```

**Crucial Variables:**
- `CERTBOT_DOMAIN`: Your primary domain (e.g., `astatine.example.com`).
- `CERTBOT_EMAIL`: Contact email for Let's Encrypt.
- `API_SECRET_KEY`: A strong, unique string for JWT signing.
- `POSTGRES_ROOT_PASSWORD`: Admin password for the database.
- `LETSENCRYPT_STAGING`: Set to `true` for initial testing to avoid rate limits.

### 3. Launch
Start the entire stack in detached mode:

```bash
docker-compose up -d
```

## 🔐 SSL & Certificates

### Initial Boot
On the first run, the `astatine-permission-fixer` generates self-signed "dummy" certificates. This allows Nginx and the API to start immediately while `certbot` negotiates valid certificates with Let's Encrypt.

### Production Certificates
Once the stack is up, `certbot` will perform the ACME challenge. If successful, valid certificates will replace the dummy ones, and Nginx will be reloaded automatically.

### Renewals
The `astatine-certbot` container remains running and checks for renewals every 24 hours. If a certificate is within 30 days of expiration, it is renewed, and all dependent services are signaled to reload.

## 📂 Persistence

The following volumes are used to ensure data persists across container restarts:
- `astatine-pgdata`: PostgreSQL database files.
- `letsencrypt-data`: Let's Encrypt account information and production certificates.
- `letsencrypt-certs`: A shared volume containing the active `.pem` and `.crt/.key` files used by all services.

## 🛠 Troubleshooting

**Check container status:**
```bash
docker-compose ps
```

**View logs for a specific service:**
```bash
docker-compose logs -f api
```

**Manual renewal check:**
```bash
docker-compose exec certbot certbot renew
```

**Database Access (from host):**
```bash
docker-compose exec postgres psql -U astatine -d astatine
```
