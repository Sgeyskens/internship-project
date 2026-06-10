import logging
from typing import List
from fastapi import APIRouter, Depends, HTTPException, Body
from core.api.models import ProjectCreate, ProjectResponse, ProjectUserResponse
from core.api.security import get_current_user, get_current_admin_user
import core.database.repository as repo

logger = logging.getLogger(__name__)
router = APIRouter()

@router.get("", response_model=List[ProjectResponse])
async def list_projects(current_user: dict = Depends(get_current_user)):
    return repo.list_projects_for_user(current_user["id"])

@router.post("", response_model=ProjectResponse, status_code=201)
async def create_project(payload: ProjectCreate = Body(...), current_user: dict = Depends(get_current_user)):
    # 1. Get default client (for now)
    client_id = repo.get_or_create_default_investigation(current_user["id"]) # This helper ensures client/project exists
    # Actually let's use a more direct way if we want custom project names
    try:
        # We need a client_id. For now, let's just use the one from the default investigation.
        # A better way would be repo.get_default_client_id()
        with repo.get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT id FROM CLIENTS LIMIT 1")
                row = cur.fetchone()
                client_id = str(row[0]) if row else None
        
        if not client_id:
             client_id = repo.get_or_create_default_investigation(current_user["id"])
             # Fetch it again
             with repo.get_db_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT id FROM CLIENTS LIMIT 1")
                    client_id = str(cur.fetchone()[0])

        project_id = repo.create_project(client_id, payload.name, payload.description)
        repo.add_user_to_project(project_id, current_user["id"], 'ADMIN')
        
        # Return the created project
        projects = repo.list_projects_for_user(current_user["id"])
        for p in projects:
            if p["id"] == project_id:
                return p
        raise HTTPException(status_code=500, detail="Project created but could not be retrieved")
    except Exception as e:
        logger.error(f"Error in create_project: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/{project_id}/users", response_model=List[ProjectUserResponse])
async def list_users_in_project(project_id: str, current_user: dict = Depends(get_current_user)):
    if not repo.check_user_project_access(current_user["id"], project_id):
        raise HTTPException(status_code=403, detail="Access denied to this project")
    return repo.list_project_users(project_id)

@router.post("/{project_id}/users", status_code=201)
async def add_user_to_project(project_id: str, user_id: str = Body(..., embed=True), role: str = Body('READER', embed=True), current_user: dict = Depends(get_current_user)):
    # Only admins of the project or system admins can add users
    # For now, just check project access
    if not repo.check_user_project_access(current_user["id"], project_id):
         raise HTTPException(status_code=403, detail="Access denied to this project")
    
    repo.add_user_to_project(project_id, user_id, role)
    return {"status": "success"}

@router.delete("/{project_id}/users/{user_id}", status_code=204)
async def remove_user_from_project(project_id: str, user_id: str, current_user: dict = Depends(get_current_user)):
    if not repo.check_user_project_access(current_user["id"], project_id):
         raise HTTPException(status_code=403, detail="Access denied to this project")
    
    repo.remove_user_from_project(project_id, user_id)
