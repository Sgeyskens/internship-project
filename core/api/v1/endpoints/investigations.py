import logging
from typing import List
from fastapi import APIRouter, Depends, HTTPException, Body
from core.api.models import InvestigationCreate, InvestigationResponse
from core.api.security import get_current_user
import core.database.repository as repo

logger = logging.getLogger(__name__)
router = APIRouter()

@router.get("/{project_id}", response_model=List[InvestigationResponse])
async def list_investigations(project_id: str, current_user: dict = Depends(get_current_user)):
    if not repo.check_user_project_access(current_user["id"], project_id):
        raise HTTPException(status_code=403, detail="Access denied to this project")
    return repo.list_investigations_for_project(project_id)

@router.post("/{project_id}", response_model=InvestigationResponse, status_code=201)
async def create_investigation(project_id: str, payload: InvestigationCreate = Body(...), current_user: dict = Depends(get_current_user)):
    if not repo.check_user_project_access(current_user["id"], project_id):
        raise HTTPException(status_code=403, detail="Access denied to this project")
    
    investigation_id = repo.create_investigation(project_id, payload.name)
    
    # Return the created investigation
    invs = repo.list_investigations_for_project(project_id)
    for i in invs:
        if i["id"] == investigation_id:
            return i
    raise HTTPException(status_code=500, detail="Investigation created but could not be retrieved")

@router.delete("/{investigation_id}", status_code=204)
async def delete_investigation(investigation_id: str, current_user: dict = Depends(get_current_user)):
    # Need to check access via project
    try:
        with repo.get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT project_id FROM INVESTIGATIONS WHERE id = %s", (investigation_id,))
                row = cur.fetchone()
                if not row:
                    raise HTTPException(status_code=404, detail="Investigation not found")
                project_id = str(row[0])
                
        if not repo.check_user_project_access(current_user["id"], project_id):
            raise HTTPException(status_code=403, detail="Access denied to this investigation")
            
        repo.delete_investigation(investigation_id)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in delete_investigation: {e}")
        raise HTTPException(status_code=500, detail=str(e))
