# Astatine Deployment Guide

This directory contains configuration and orchestration manifests for deploying the Astatine platform in various environments.

## 🐳 Docker Deployment (Recommended for Development/Small Teams)

The Docker setup uses a multi-container architecture with isolated networks and automated SSL management.

### Services:
- **`astatine-api`**: FastAPI backend and workflow engine.
- **`astatine-db`**: PostgreSQL 18 database for persistent state.
- **`mcp-server`**: Model Context Protocol tool server.
- **`astatine-web`**: Nginx reverse proxy handling TLS termination and static assets.
- **`astatine-certbot`**: Automated Let's Encrypt certificate management.
- **`astatine-permission-fixer`**: Initializer to handle volume permissions and dummy certificates.

### Quick Start:
1.  Configure your `.env` file (see `.env.example`).
2.  Start the stack:
    ```bash
    cd deployment/docker
    docker-compose up -d
    ```

### SSL/TLS Management:
The stack automatically generates self-signed "dummy" certificates for initial boot. If `CERTBOT_EMAIL` and `CERTBOT_DOMAIN` are provided in `.env`, the `certbot` service will attempt to acquire valid Let's Encrypt certificates.

## ☸️ Kubernetes Deployment (Production-Grade)

The Kubernetes manifests provide a highly available and scalable setup.

### Manifests:
- **`namespace.yaml`**: Creates the `astatine` namespace.
- **`postgres.yaml`**: StatefulSet and Service for the database.
- **`api.yaml`**: Deployment and Service for the backend.
- **`mcp-server.yaml`**: Deployment for the tool server.
- **`frontend.yaml`**: Nginx Deployment for the UI.
- **`ingress.yaml`**: Ingress rules for external access.
- **`configmap.yaml` / `secret.yaml`**: Centralized configuration and sensitive data.
- **`frontend-assets.yaml`**: ConfigMap containing the embedded HTML/JS/CSS for the frontend.

### Deployment Order:
1. `kubectl apply -f deployment/kubernetes/namespace.yaml`
2. `kubectl apply -f deployment/kubernetes/secret.yaml`
3. `kubectl apply -f deployment/kubernetes/configmap.yaml`
4. `kubectl apply -f deployment/kubernetes/postgres-config.yaml`
5. `kubectl apply -f deployment/kubernetes/postgres.yaml`
6. `kubectl apply -f deployment/kubernetes/mcp-config.yaml`
7. `kubectl apply -f deployment/kubernetes/mcp-server.yaml`
8. `kubectl apply -f deployment/kubernetes/api.yaml`
9. `kubectl apply -f deployment/kubernetes/frontend-assets.yaml`
10. `kubectl apply -f deployment/kubernetes/frontend.yaml`
11. `kubectl apply -f deployment/kubernetes/ingress.yaml`

## 🔒 Security Best Practices

- **Network Isolation**: Backend services (DB, MCP) are only accessible via the internal Docker network or internal ClusterIPs in K8s.
- **Non-Root Users**: All containers are configured to run with specific non-root UIDs.
- **Read-Only Filesystems**: Many services use `read_only: true` with targeted `tmpfs` mounts to minimize the attack surface.
- **Security Options**: `no-new-privileges:true` is applied to prevent privilege escalation.
