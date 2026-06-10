#!/bin/bash
set -e

# Wait for Nginx to be ready (it will solve the ACME challenge)
echo "Waiting for Nginx to be ready on port 8080..."
until curl -s http://nginx:8080/health > /dev/null; do
  sleep 5
done

STAGING_ARG=""
if [ "$LETSENCRYPT_STAGING" = "true" ]; then
  STAGING_ARG="--staging"
fi

# We need to handle comma-separated domains
IFS=',' read -ra ADDR <<< "$CERTBOT_DOMAINS"
DOMAIN_ARGS=""
for i in "${ADDR[@]}"; do
  DOMAIN_ARGS="$DOMAIN_ARGS -d $i"
done

# Request certificate
echo "Requesting certificate for $CERTBOT_DOMAINS..."
certbot certonly --webroot -w /var/www/certbot \
  $STAGING_ARG \
  --email "$CERTBOT_EMAIL" \
  --agree-tos --no-eff-email \
  --keep-until-expiring \
  --non-interactive \
  $DOMAIN_ARGS

# Export certificates to the shared volume
# We assume the certificate is issued for the first domain in the list
FIRST_DOMAIN=$(echo $CERTBOT_DOMAIN)

if [ -f "/etc/letsencrypt/live/$FIRST_DOMAIN/fullchain.pem" ]; then
    echo "Exporting certificates for $FIRST_DOMAIN..."
    
    # Nginx
    cp "/etc/letsencrypt/live/$FIRST_DOMAIN/fullchain.pem" /var/certs/server.crt
    cp "/etc/letsencrypt/live/$FIRST_DOMAIN/privkey.pem" /var/certs/server.key
    chown 101:101 /var/certs/server.crt /var/certs/server.key
    chmod 644 /var/certs/server.crt
    chmod 600 /var/certs/server.key

    # Postgres
    cp "/etc/letsencrypt/live/$FIRST_DOMAIN/fullchain.pem" /var/certs/pg_server.crt
    cp "/etc/letsencrypt/live/$FIRST_DOMAIN/privkey.pem" /var/certs/pg_server.key
    chown 999:999 /var/certs/pg_server.crt /var/certs/pg_server.key
    chmod 644 /var/certs/pg_server.crt
    chmod 600 /var/certs/pg_server.key
    
    # API
    cp "/etc/letsencrypt/live/$FIRST_DOMAIN/fullchain.pem" /var/certs/cert.pem
    cp "/etc/letsencrypt/live/$FIRST_DOMAIN/privkey.pem" /var/certs/key.pem
    chown 1000:1000 /var/certs/cert.pem /var/certs/key.pem
    chmod 644 /var/certs/cert.pem
    chmod 600 /var/certs/key.pem
    
    echo "Certificates issued and exported successfully."
else
    echo "Error: Certificate files not found at /etc/letsencrypt/live/$FIRST_DOMAIN/"
    exit 1
fi

# Renewal loop
while true; do
  echo "Sleeping for $RENEWAL_INTERVAL seconds before next renewal check..."
  sleep "$RENEWAL_INTERVAL"
  echo "Checking for renewal..."
  certbot renew $STAGING_ARG
  
  # Export again
  cp "/etc/letsencrypt/live/$FIRST_DOMAIN/fullchain.pem" /var/certs/server.crt
  cp "/etc/letsencrypt/live/$FIRST_DOMAIN/privkey.pem" /var/certs/server.key
  chown 101:101 /var/certs/server.crt /var/certs/server.key
  chmod 644 /var/certs/server.crt
  chmod 600 /var/certs/server.key

  cp "/etc/letsencrypt/live/$FIRST_DOMAIN/fullchain.pem" /var/certs/pg_server.crt
  cp "/etc/letsencrypt/live/$FIRST_DOMAIN/privkey.pem" /var/certs/pg_server.key
  chown 999:999 /var/certs/pg_server.crt /var/certs/pg_server.key
  chmod 644 /var/certs/pg_server.crt
  chmod 600 /var/certs/pg_server.key

  cp "/etc/letsencrypt/live/$FIRST_DOMAIN/fullchain.pem" /var/certs/cert.pem
  cp "/etc/letsencrypt/live/$FIRST_DOMAIN/privkey.pem" /var/certs/key.pem
  chown 1000:1000 /var/certs/cert.pem /var/certs/key.pem
  chmod 644 /var/certs/cert.pem
  chmod 600 /var/certs/key.pem
  
  # Reload Nginx to pick up new certs
  echo "Reloading Nginx..."
  docker exec astatine-web nginx -s reload || echo "Failed to reload Nginx"
done
