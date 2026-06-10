import os
import hashlib
import logging
from datetime import datetime, timezone, timedelta
from typing import Optional
from jose import JWTError, jwt
from passlib.context import CryptContext
from fastapi import HTTPException, Depends
from fastapi.security import OAuth2PasswordBearer
from core.database.db import get_db_connection

logger = logging.getLogger(__name__)

SECRET_KEY = os.getenv("API_SECRET_KEY", os.getenv("SECRET_KEY", "a_very_secret_key_that_should_be_changed"))
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("API_JWT_EXPIRY", os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", 30)))

# Use Argon2 for password hashing
pwd_context = CryptContext(schemes=["argon2"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/token")

def verify_password(plain_password, hashed_password):
    return pwd_context.verify(plain_password, hashed_password)

def get_password_hash(password):
    return pwd_context.hash(password)

def get_user_from_db(username: str):
    """Fetch user from PostgreSQL database."""
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT id, username, password_hash, role, active FROM USERS WHERE username = %s",
                    (username,)
                )
                user_row = cur.fetchone()
                if user_row:
                    return {
                        "id": str(user_row[0]),
                        "username": user_row[1],
                        "password_hash": user_row[2],
                        "role": user_row[3],
                        "active": user_row[4]
                    }
    except Exception as e:
        logger.error(f"Error fetching user from database: {e}")
    return None

def store_session_in_db(user_id: str, token: str, expires_at: datetime, ip_address: Optional[str], user_agent: Optional[str]):
    """Store the hash of the token in the database for tracking."""
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO USER_SESSIONS (user_id, session_token_hash, expires_at, ip_address, user_agent)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (user_id, token_hash, expires_at, ip_address, user_agent)
                )
            conn.commit()
    except Exception as e:
        logger.error(f"Error storing session in database: {e}")
        raise

def is_session_valid_in_db(token: str) -> bool:
    """Check if the token hash exists and is not revoked in the database."""
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT is_revoked, expires_at FROM USER_SESSIONS
                    WHERE session_token_hash = %s
                    """,
                    (token_hash,)
                )
                row = cur.fetchone()
                if row:
                    is_revoked = row[0]
                    expires_at = row[1]
                    # Ensure timezone awareness for comparison
                    if expires_at.tzinfo is None:
                        expires_at = expires_at.replace(tzinfo=timezone.utc)
                    now_utc = datetime.now(timezone.utc)
                    return not is_revoked and expires_at > now_utc
    except Exception as e:
        logger.error(f"Error validating session in database: {e}")
    return False

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    to_encode = data.copy()
    now_utc = datetime.now(timezone.utc)
    if expires_delta:
        expire = now_utc + expires_delta
    else:
        expire = now_utc + timedelta(minutes=15)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

async def get_current_user(token: str = Depends(oauth2_scheme)):
    credentials_exception = HTTPException(
        status_code=401,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    
    # 1. Validate JWT signature and expiration
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception
        
    # 2. Check Database for token validity (Not revoked)
    if not is_session_valid_in_db(token):
        raise HTTPException(status_code=401, detail="Session revoked or expired")
    
    # 3. Get User Details
    user = get_user_from_db(username)
    if user is None or not user.get("active", True):
        raise credentials_exception
        
    return user

async def get_current_admin_user(current_user: dict = Depends(get_current_user)):
    if current_user.get("role") != "ADMIN":
        raise HTTPException(
            status_code=403, detail="The user doesn't have enough privileges"
        )
    return current_user

def init_default_admin():
    """Create a default admin user if no users exist in the database."""
    username = os.getenv("DEFAULT_ADMIN_USERNAME", "admin")
    password = os.getenv("DEFAULT_ADMIN_PASSWORD", "admin")
    email = os.getenv("DEFAULT_ADMIN_EMAIL", "admin@example.com")

    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                # Check if the user already exists
                cur.execute("SELECT 1 FROM USERS WHERE username = %s OR email = %s", (username, email))
                if cur.fetchone():
                    logger.info(f"Default admin user '{username}' already exists.")
                    return

                # Create the default admin
                hashed_password = get_password_hash(password)
                cur.execute(
                    """
                    INSERT INTO USERS (username, email, password_hash, role)
                    VALUES (%s, %s, %s, 'ADMIN')
                    """,
                    (username, email, hashed_password)
                )
                conn.commit()
                logger.info(f"Successfully created default admin user: {username}")
    except Exception as e:
        logger.error(f"Error initializing default admin: {e}")
