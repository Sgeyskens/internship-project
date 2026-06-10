import logging
from fastapi import APIRouter, Depends, HTTPException, Body
from core.api.models import ChatRequest, ChatResponse
from core.api.security import get_current_user
from core.schema.schema import Message
import core.utils.utils as utils

logger = logging.getLogger(__name__)
router = APIRouter()

@router.post("/{investigation_id}", response_model=ChatResponse, status_code=202, dependencies=[Depends(get_current_user)])
async def chat(investigation_id: str, request: ChatRequest = Body(...), current_user: dict = Depends(get_current_user)) -> ChatResponse:
    from core.api.state import get_state, get_human_input_event
    import core.database.repository as repo
    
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
    event = get_human_input_event(investigation_id)

    current_status = state.get("status", {})
    current_node = current_status.current_node if hasattr(current_status, "current_node") else ("current_node", "idle")

    if state.get("workflow_running", False) and current_node != "waiting_for_human":
        raise HTTPException(status_code=409, detail="Workflow is running and not waiting for human input.")
    try:
        if request.message:
            human_msg = Message(role="human", content=request.message)
            state["messages"] = utils.add_messages(state.get("messages", []), human_msg)
            repo.save_message(investigation_id, human_msg)
            logger.info(f"Successfully received user message for {investigation_id}.")

        event.set()
        return ChatResponse(messages=state.get("messages", []))

    except HTTPException: raise
    except Exception as e:
        logger.error(f"Error processing message: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get("/{investigation_id}", response_model=ChatResponse, status_code=200, dependencies=[Depends(get_current_user)])
async def get_chat_history(investigation_id: str, current_user: dict = Depends(get_current_user)) -> ChatResponse:
    from core.api.state import get_state
    import core.database.repository as repo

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
    return ChatResponse(messages=state.get("messages", []))
