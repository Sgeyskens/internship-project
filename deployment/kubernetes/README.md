# Astatine Kubernetes Deployment

This directory contains the Kubernetes manifests required to deploy Astatine in a production-grade cluster. The deployment is organized into a dedicated namespace with segregated configurations and secrets.

## 🏗 Cluster Requirements

- **Kubernetes 1.27+**
- **Ingress Controller**: (e.g., Nginx Ingress or Traefik)
- **Cert-Manager**: For automated SSL certificate management (recommended).
- **Storage Class**: A default storage class must be available for dynamic volume provisioning (used by PostgreSQL).

## 🚦 Deployment Steps

Follow this order to ensure all dependencies are met:

### 1. Namespace & Security
```bash
kubectl apply -f namespace.yaml
kubectl apply -f secret.yaml        # Update with your encoded secrets first!
kubectl apply -f google-creds-secret.yaml
```

### 2. Configuration
```bash
kubectl apply -f configmap.yaml
kubectl apply -f postgres-config.yaml
kubectl apply -f mcp-config.yaml
```

### 3. Database Layer
The database uses a `StatefulSet` to ensure stable identity and persistent storage.
```bash
kubectl apply -f postgres.yaml
```

### 4. Application Services
```bash
kubectl apply -f mcp-server.yaml
kubectl apply -f api.yaml
```

### 5. Frontend & Access
```bash
kubectl apply -f frontend-assets.yaml # Contains embedded HTML/JS
kubectl apply -f frontend.yaml
kubectl apply -f ingress.yaml
```

## 🛠 Management & Operations

### Updating the Frontend
The frontend code is embedded in the `frontend-assets` ConfigMap. To update the UI without rebuilding images:
1. Modify the local `frontend/pro-ui/` files.
2. Update the `frontend-assets.yaml` manifest.
3. Apply the change: `kubectl apply -f frontend-assets.yaml`.
4. The frontend pods will pick up the changes via the shared volume mount (may require a pod restart if not using a sidecar reloader).

### Scaling
The API and MCP-Server can be scaled horizontally:
```bash
kubectl scale deployment astatine-api --replicas=3 -n astatine
```

### Database Backups
A cronjob is defined in `postgres-config.yaml` to handle automated logical backups to the `/backups` volume.

## 🔒 Security Configuration

- **NetworkPolicies**: (Recommended) Implement network policies to restrict traffic between namespaces.
- **Secrets**: Ensure `secret.yaml` is never committed to version control without encryption (e.g., SOPS or SealedSecrets).
- **Cert-Manager**: The `cluster-issuer.yaml` is provided as a template for Let's Encrypt integration via cert-manager.

## 🔍 Monitoring
Logs can be viewed using standard kubectl commands:
```bash
kubectl logs -l app=astatine-api -n astatine -f
```
