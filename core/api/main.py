"""
Astatine API Entry Point

This module initializes the FastAPI application, configures middleware (CORS, Proxy Headers),
and includes the API routers. It also manages the application lifespan for startup/shutdown tasks.
"""

import os
import logging
import json
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware
from typing import List

from core.api.v1.api import api_router
from core.api.security import init_default_admin

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Handles application startup and shutdown events.
    Currently initializes the default administrator if one doesn't exist.
    """
    # Startup logic
    init_default_admin()
    
    yield
    # Shutdown logic (optional)

app = FastAPI(
    title="Astatine API",
    description="API for the Astatine automated penetration testing platform",
    version=os.getenv("VERSION", "0.1.0"),
    lifespan=lifespan
)

# HTTPS Support: Trust proxy headers (X-Forwarded-Proto, etc.) when running behind a reverse proxy
app.add_middleware(ProxyHeadersMiddleware, trusted_hosts="*")

# Helper to parse CORS environment variables
def parse_cors_var(var_name: str, default_value: str) -> List[str]:
    """
    Parses CORS configuration from environment variables.
    Supports both comma-separated strings and JSON-formatted lists.
    """
    raw_val = os.getenv(f"API_CORS_{var_name}", os.getenv(f"CORS_ALLOW_{var_name}", os.getenv(f"CORS_{var_name}", default_value)))
    try:
        if raw_val.startswith("[") and raw_val.endswith("]"):
            return json.loads(raw_val)
        return raw_val.split(",")
    except Exception:
        return default_value.split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=parse_cors_var("ORIGINS", "*"),
    allow_credentials=os.getenv("API_CORS_CREDENTIALS", os.getenv("CORS_ALLOW_CREDENTIALS", "true")).lower() in ("true", "1"),
    allow_methods=parse_cors_var("METHODS", "GET,POST,PUT,DELETE,OPTIONS"),
    allow_headers=parse_cors_var("HEADERS", "*"),
)

# Include API Router for versioned endpoints
app.include_router(api_router, prefix="/api/v1")

@app.get("/health", tags=["system"])
async def health_check():
    """
    Global health check endpoint for monitoring and load balancers.
    Returns the current status and timestamp.
    """
    from datetime import datetime, timezone
    return {"status": "healthy", "timestamp": datetime.now(timezone.utc).isoformat()}
