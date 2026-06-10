import json
import logging
from datetime import datetime, timezone
from typing import Dict, Any
from fastapi import APIRouter, Depends
from core.api.security import get_current_user

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)
router = APIRouter()

@router.get("/state", tags=["debug"], status_code=200, dependencies=[Depends(get_current_user)])
async def get_all_states() -> Dict[str, Any]:
    from core.api.state import active_states
    
    output = {}
    for inv_id, state in active_states.items():
        serializable_state = {}
        for k, v in state.items():
            if isinstance(v, (dict, list, str, int, float, bool, type(None))):
                serializable_state[k] = v
            elif hasattr(v, 'model_dump_json'):
                try:
                    serializable_state[k] = json.loads(v.model_dump_json())
                except (TypeError, json.JSONDecodeError):
                    serializable_state[k] = f"Non-serializable object of type {type(v).__name__}"
            else:
                serializable_state[k] = f"Non-serializable object of type {type(v).__name__}"
        output[inv_id] = serializable_state
    return output
