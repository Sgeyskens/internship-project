import logging
from datetime import timedelta, datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordRequestForm

from core.api.models import Token
from core.api.security import (
    get_user_from_db, verify_password, create_access_token, 
    store_session_in_db, ACCESS_TOKEN_EXPIRE_MINUTES
)

logger = logging.getLogger(__name__)
router = APIRouter()

@router.post("/token", response_model=Token)
async def login_for_access_token(request: Request, form_data: OAuth2PasswordRequestForm = Depends()):
    user = get_user_from_db(form_data.username)
    if not user or not verify_password(form_data.password, user["password_hash"]):
        raise HTTPException(
            status_code=401,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
        
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    expire_datetime = datetime.now(timezone.utc) + access_token_expires
    
    access_token = create_access_token(
        data={"sub": user["username"]}, expires_delta=access_token_expires
    )
    
    # Store session in DB
    client_host = request.client.host if getattr(request, 'client', None) else None
    user_agent = request.headers.get("user-agent")
    
    # Needs timezone awareness for postgres TIMESTAMPTZ
    expire_datetime_tz = expire_datetime.replace(tzinfo=timezone.utc)
    
    store_session_in_db(
        user_id=user["id"], 
        token=access_token, 
        expires_at=expire_datetime_tz,
        ip_address=client_host,
        user_agent=user_agent
    )
    
    return {"access_token": access_token, "token_type": "bearer"}
