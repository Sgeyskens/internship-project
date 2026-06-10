import os
import logging
import psycopg2
from psycopg2 import pool
from contextlib import contextmanager
from dotenv import load_dotenv

# Configure logging
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()

# --- Database Connection Pool ---
# Using a connection pool is more efficient than creating new connections for every request.
try:
    connection_pool = psycopg2.pool.SimpleConnectionPool(
        minconn=1,
        maxconn=10,
        user=os.getenv("POSTGRES_USER"),
        password=os.getenv("POSTGRES_PASSWORD"),
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=os.getenv("POSTGRES_PORT", "5432"),
        database=os.getenv("POSTGRES_DB", "astatine")
    )
    if connection_pool:
        logger.info("Database connection pool created successfully.")
except (Exception, psycopg2.DatabaseError) as error:
    logger.error(f"Error while creating PostgreSQL connection pool: {error}")
    connection_pool = None

@contextmanager
def get_db_connection():
    """
    Get a connection from the pool and handle closing/releasing it.
    This is a context manager, so it can be used with a 'with' statement.
    """
    if connection_pool is None:
        logger.error("Connection pool is not available.")
        raise ConnectionError("Database connection pool is not initialized.")
    
    conn = None
    try:
        conn = connection_pool.getconn()
        logger.debug("Acquired a database connection from the pool.")
        yield conn
    except Exception as e:
        logger.error(f"Error acquiring connection from pool: {e}")
        raise
    finally:
        if conn:
            connection_pool.putconn(conn)
            logger.debug("Released the database connection back to the pool.")

def close_connection_pool():
    """Closes all connections in the pool."""
    if connection_pool:
        connection_pool.closeall()
        logger.info("Database connection pool closed.")
