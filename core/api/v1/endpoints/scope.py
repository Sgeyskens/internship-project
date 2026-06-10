import json
import logging
from typing import Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Body
from core.api.models import RawScopePayload, ScopeResponse
from core.api.security import get_current_user
from core.schema.schema import PentestScope

logger = logging.getLogger(__name__)
router = APIRouter()

@router.post("/{investigation_id}/add", status_code=201, dependencies=[Depends(get_current_user)])
async def add_scope(investigation_id: str, payload: RawScopePayload = Body(...), current_user: dict = Depends(get_current_user)) -> ScopeResponse:
    import core.database.repository as repo
    from core.api.state import get_state
    
    # Access check
    with repo.get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT project_id FROM INVESTIGATIONS WHERE id = %s", (investigation_id,))
            row = cur.fetchone()
            if not row: raise HTTPException(status_code=404, detail="Investigation not found")
            project_id = str(row[0])
    
    if not repo.check_user_project_access(current_user["id"], project_id):
        raise HTTPException(status_code=403, detail="Access denied")

    state = get_state(investigation_id)
    if state.get("workflow_running", False):
        raise HTTPException(status_code=409, detail="Cannot edit scope while workflow is running.")
    try:
        scope = payload.text
        if not scope or not scope.strip():
            raise HTTPException(status_code=400, detail="Scope cannot be empty")

        logger.info(f"Received scope for {investigation_id}: '{scope[:50]}{'...' if len(scope) > 50 else ''}'")
        state["raw_scope"] = scope
        repo.update_investigation_data(investigation_id, raw_scope=scope)
            
        return ScopeResponse(data=len(scope))
    except HTTPException: raise
    except Exception as e:
        logger.error(f"Error processing scope: {str(e)}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.post("/{investigation_id}/edit", status_code=200, dependencies=[Depends(get_current_user)])
async def edit_scope(investigation_id: str, payload: PentestScope = Body(...), current_user: dict = Depends(get_current_user)) -> Dict[str, str]:
    import core.database.repository as repo
    from core.api.state import get_state

    # Access check
    with repo.get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT project_id FROM INVESTIGATIONS WHERE id = %s", (investigation_id,))
            row = cur.fetchone()
            if not row: raise HTTPException(status_code=404, detail="Investigation not found")
            project_id = str(row[0])
    
    if not repo.check_user_project_access(current_user["id"], project_id):
        raise HTTPException(status_code=403, detail="Access denied")

    state = get_state(investigation_id)
    if state.get("workflow_running", False):
        raise HTTPException(status_code=409, detail="Cannot edit scope while workflow is running.")
    try:
        state["parsed_scope"] = payload
        repo.save_scope(investigation_id, payload)
        return {"status": "success", "message": "Parsed scope updated successfully"}
    except Exception as e:
        logger.error(f"Error editing scope: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to validate and save scope: {str(e)}")

@router.get("/{investigation_id}", status_code=200, dependencies=[Depends(get_current_user)])
async def get_scope(investigation_id: str, current_user: dict = Depends(get_current_user)) -> Dict[str, Any]:
    import core.database.repository as repo
    from core.api.state import get_state

    # Access check
    with repo.get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT project_id FROM INVESTIGATIONS WHERE id = %s", (investigation_id,))
            row = cur.fetchone()
            if not row: raise HTTPException(status_code=404, detail="Investigation not found")
            project_id = str(row[0])
    
    if not repo.check_user_project_access(current_user["id"], project_id):
        raise HTTPException(status_code=403, detail="Access denied")

    state = get_state(investigation_id)
    scope = state.get("raw_scope")
    if scope is None:
        raise HTTPException(status_code=404, detail="No scope has been defined yet.")

    parsed = state.get("parsed_scope")
    parsed_json = None

    if parsed:
        if isinstance(parsed, tuple):
            parsed_json = json.loads(parsed[0].model_dump_json())
        elif hasattr(parsed, 'model_dump_json'):
            parsed_json = json.loads(parsed.model_dump_json())

    return {"raw_scope": scope, "parsed_scope": parsed_json}
