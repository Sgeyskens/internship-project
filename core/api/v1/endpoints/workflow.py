import logging
import io
from typing import List, Dict
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from fastapi.responses import StreamingResponse
from core.api.models import StatusResponse
from core.api.security import get_current_user
from core.api.state import workflow
from core.schema.schema import WorkflowMetrics, ExecutionPlan
from markdown_pdf import Section, MarkdownPdf

logger = logging.getLogger(__name__)
router = APIRouter()

@router.post("/{investigation_id}/start", status_code=202, dependencies=[Depends(get_current_user)])
async def start_workflow(investigation_id: str, background_tasks: BackgroundTasks, current_user: dict = Depends(get_current_user)) -> Dict[str, str]:
    from core.api.state import get_state, workflow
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
    if state.get("workflow_running", False):
        raise HTTPException(status_code=409, detail="Workflow already running or queued.")

    state["workflow_running"] = True
    background_tasks.add_task(workflow, investigation_id)
    return {"status": "success", "message": "Workflow started in background"}


@router.get("/{investigation_id}/status", response_model=StatusResponse, status_code=200, dependencies=[Depends(get_current_user)])
async def get_status(investigation_id: str, current_user: dict = Depends(get_current_user)) -> StatusResponse:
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
    status = state.get("status")
    current_node = "idle"
    if hasattr(status, "current_node"):
        current_node = status.current_node
    elif isinstance(status, dict):
        current_node = status.get("current_node", "idle")
    return StatusResponse(current_node=current_node)


@router.get("/{investigation_id}/metrics", response_model=List[WorkflowMetrics], status_code=200, dependencies=[Depends(get_current_user)])
async def get_metrics(investigation_id: str, current_user: dict = Depends(get_current_user)) -> List[WorkflowMetrics]:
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
    return state.get("metrics", [])


@router.get("/{investigation_id}/plan", response_model=ExecutionPlan, status_code=200, dependencies=[Depends(get_current_user)])
async def get_plan(investigation_id: str, current_user: dict = Depends(get_current_user)) -> ExecutionPlan:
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
    plan = state.get("plan")
    if plan is None or not plan.step:
        raise HTTPException(status_code=404, detail="No execution plan has been generated yet.")
    return plan

@router.get("/{investigation_id}/report", status_code=200, dependencies=[Depends(get_current_user)])
async def get_report(investigation_id: str, current_user: dict = Depends(get_current_user)) -> Dict[str, str]:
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
    report_md = state.get("report")
    if not report_md:
        raise HTTPException(status_code=404, detail="Report not generated yet.")
    return {"report": report_md}

@router.get("/{investigation_id}/report/pdf", status_code=200, dependencies=[Depends(get_current_user)])
async def get_report_pdf(investigation_id: str, current_user: dict = Depends(get_current_user)):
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
    report_md = state.get("report")
    if not report_md:
        raise HTTPException(status_code=404, detail="Report not generated yet.")

    try:
        # Convert Markdown to PDF
        # Disable TOC to avoid "bad hierarchy level" crashes with non-sequential headers
        pdf = MarkdownPdf()
        pdf.add_section(Section(report_md, toc=False))
        
        # Save to buffer
        buf = io.BytesIO()
        pdf.save(buf)
        buf.seek(0)
        
        return StreamingResponse(
            buf, 
            media_type="application/pdf",
            headers={"Content-Disposition": f"attachment; filename=astatine_report_{investigation_id}.pdf"}
        )
    except Exception as e:
        logger.error(f"Error generating PDF: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error generating PDF: {str(e)}")
