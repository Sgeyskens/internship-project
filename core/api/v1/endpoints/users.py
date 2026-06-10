import logging
from typing import List
from fastapi import APIRouter, Depends, HTTPException
from core.api.models import UserResponse, UserCreate, UserUpdate
from core.api.security import (
    get_current_admin_user, get_password_hash
)
from core.database.db import get_db_connection

logger = logging.getLogger(__name__)
router = APIRouter()

@router.post("", response_model=UserResponse, status_code=201)
async def create_user(
    user_in: UserCreate, 
    current_user: dict = Depends(get_current_admin_user)
):
    """
    Create a new user. Only available to admins.
    """
    try:
        # Check if username or email already exists
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT 1 FROM USERS WHERE username = %s OR email = %s",
                    (user_in.username, user_in.email)
                )
                if cur.fetchone():
                    raise HTTPException(
                        status_code=400, 
                        detail="Username or email already registered"
                    )
                
                # Create the user
                hashed_password = get_password_hash(user_in.password)
                cur.execute(
                    """
                    INSERT INTO USERS (username, email, password_hash, role)
                    VALUES (%s, %s, %s, %s)
                    RETURNING id, username, email, role, active
                    """,
                    (user_in.username, user_in.email, hashed_password, user_in.role.upper())
                )
                new_user = cur.fetchone()
                conn.commit()
                
                return UserResponse(
                    id=str(new_user[0]),
                    username=new_user[1],
                    email=new_user[2],
                    role=new_user[3],
                    active=new_user[4]
                )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating user: {e}")
        raise HTTPException(status_code=500, detail="Internal server error while creating user")

@router.get("", response_model=List[UserResponse])
async def list_users(
    skip: int = 0,
    limit: int = 100,
    current_user: dict = Depends(get_current_admin_user)
):
    """
    List all users. Only available to admins.
    """
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT id, username, email, role, active FROM USERS ORDER BY created_at DESC LIMIT %s OFFSET %s",
                    (limit, skip)
                )
                users = cur.fetchall()
                
                return [
                    UserResponse(
                        id=str(u[0]),
                        username=u[1],
                        email=u[2],
                        role=u[3],
                        active=u[4]
                    ) for u in users
                ]
    except Exception as e:
        logger.error(f"Error listing users: {e}")
        raise HTTPException(status_code=500, detail="Internal server error while listing users")

@router.get("/{user_id}", response_model=UserResponse)
async def get_user(
    user_id: str,
    current_user: dict = Depends(get_current_admin_user)
):
    """
    Get a specific user. Only available to admins.
    """
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT id, username, email, role, active FROM USERS WHERE id = %s",
                    (user_id,)
                )
                user = cur.fetchone()
                if not user:
                    raise HTTPException(status_code=404, detail="User not found")
                
                return UserResponse(
                    id=str(user[0]),
                    username=user[1],
                    email=user[2],
                    role=user[3],
                    active=user[4]
                )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting user: {e}")
        raise HTTPException(status_code=500, detail="Internal server error while getting user")

@router.put("/{user_id}", response_model=UserResponse)
async def update_user(
    user_id: str,
    user_in: UserUpdate,
    current_user: dict = Depends(get_current_admin_user)
):
    """
    Update a specific user. Only available to admins.
    """
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                # Check if user exists
                cur.execute(
                    "SELECT id, username, email, role, active, password_hash FROM USERS WHERE id = %s",
                    (user_id,)
                )
                user = cur.fetchone()
                if not user:
                    raise HTTPException(status_code=404, detail="User not found")
                
                # Check email collision if email is being updated
                if user_in.email and user_in.email != user[2]:
                    cur.execute("SELECT 1 FROM USERS WHERE email = %s", (user_in.email,))
                    if cur.fetchone():
                        raise HTTPException(status_code=400, detail="Email already registered")
                
                # Prepare update
                updates = []
                params = []
                
                if user_in.email is not None:
                    updates.append("email = %s")
                    params.append(user_in.email)
                    
                if user_in.role is not None:
                    updates.append("role = %s")
                    params.append(user_in.role.upper())
                    
                if user_in.active is not None:
                    updates.append("active = %s")
                    params.append(user_in.active)
                    
                if user_in.password is not None:
                    updates.append("password_hash = %s")
                    params.append(get_password_hash(user_in.password))
                    
                if not updates:
                    return UserResponse(
                        id=str(user[0]),
                        username=user[1],
                        email=user[2],
                        role=user[3],
                        active=user[4]
                    )
                
                query = f"UPDATE USERS SET {', '.join(updates)} WHERE id = %s RETURNING id, username, email, role, active"
                params.append(user_id)
                
                cur.execute(query, tuple(params))
                updated_user = cur.fetchone()
                conn.commit()
                
                return UserResponse(
                    id=str(updated_user[0]),
                    username=updated_user[1],
                    email=updated_user[2],
                    role=updated_user[3],
                    active=updated_user[4]
                )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating user: {e}")
        raise HTTPException(status_code=500, detail="Internal server error while updating user")

@router.delete("/{user_id}", status_code=204)
async def delete_user(
    user_id: str,
    current_user: dict = Depends(get_current_admin_user)
):
    """
    Delete a specific user. Only available to admins.
    """
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                # Check if user exists
                cur.execute("SELECT id FROM USERS WHERE id = %s", (user_id,))
                if not cur.fetchone():
                    raise HTTPException(status_code=404, detail="User not found")
                
                if str(current_user["id"]) == user_id:
                     raise HTTPException(status_code=400, detail="Cannot delete your own admin account")
                
                cur.execute("DELETE FROM USERS WHERE id = %s", (user_id,))
                conn.commit()
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting user: {e}")
        raise HTTPException(status_code=500, detail="Internal server error while deleting user")
