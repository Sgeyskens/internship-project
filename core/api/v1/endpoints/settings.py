import logging
from typing import Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Body
from core.api.models import LLMSettings
from core.api.security import get_current_user
from core.utils.config import current_llm_config

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

router = APIRouter()

@router.post("/llm", status_code=200, dependencies=[Depends(get_current_user)])
async def set_llm_settings(request: LLMSettings = Body(...)) -> Dict[str, Any]:
    from core.api.state import active_states
    
    any_running = any(s.get("workflow_running", False) for s in active_states.values())
    if any_running:
        raise HTTPException(status_code=409, detail="Cannot change LLM settings while a workflow is running.")
    try:
        update_data = request.model_dump(exclude_unset=True)
        current_llm_config.update_from_dict(update_data)

        return {
            "status": "success",
            "message": f"LLM settings updated. Current provider: {current_llm_config.provider}",
            "updated_fields": list(update_data.keys())
        }
    except Exception as e:
        logger.error(f"Error updating LLM settings: {e}")
        raise HTTPException(status_code=500, detail="Failed to update LLM configuration.")


@router.get("/llm", response_model=LLMSettings, status_code=200, dependencies=[Depends(get_current_user)])
async def get_llm_settings() -> LLMSettings:
    return LLMSettings(
        provider=current_llm_config.provider,
        api_key=current_llm_config.api_key,
        model=current_llm_config.model,
        temperature=current_llm_config.temperature,
        max_tokens=current_llm_config.max_tokens,
        top_p=current_llm_config.top_p,
        top_k=current_llm_config.top_k,
        base_url=current_llm_config.base_url,
        project=current_llm_config.project,
        location=current_llm_config.location
    )
