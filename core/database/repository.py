"""
Astatine Database Repository

This module implements the Data Access Layer (DAL) for the Astatine platform.
It provides a collection of functions to interact with the PostgreSQL database,
abstracting away raw SQL queries and managing data persistence for projects,
investigations, messages, and metrics.
"""

import logging
import json
from typing import List, Optional, Dict, Any
from core.database.db import get_db_connection
from core.schema.schema import Message, PentestScope, ExecutionPlan, ExecutionStep, WorkflowMetrics, Status, PentestInputProfile

logger = logging.getLogger(__name__)

# --- Project CRUD ---

def create_project(client_id: str, name: str, description: Optional[str] = None) -> str:
    """Creates a new project and returns its UUID."""
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO PROJECTS (client_id, name, description) VALUES (%s, %s, %s) RETURNING id",
                    (client_id, name, description)
                )
                project_id = cur.fetchone()[0]
            conn.commit()
            return str(project_id)
    except Exception as e:
        logger.error(f"Error creating project: {e}")
        raise

def list_projects_for_user(user_id: str) -> List[Dict[str, Any]]:
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT p.id, p.name, p.description, p.created_at, pu.user_role 
                    FROM PROJECTS p
                    JOIN PROJECT_USERS pu ON p.id = pu.project_id
                    WHERE pu.user_id = %s
                    ORDER BY p.created_at DESC
                    """,
                    (user_id,)
                )
                rows = cur.fetchall()
                return [
                    {
                        "id": str(r[0]),
                        "name": r[1],
                        "description": r[2],
                        "created_at": r[3].isoformat(),
                        "user_role": r[4]
                    } for r in rows
                ]
    except Exception as e:
        logger.error(f"Error listing projects for user: {e}")
        return []

def check_user_project_access(user_id: str, project_id: str) -> bool:
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT 1 FROM PROJECT_USERS WHERE user_id = %s AND project_id = %s",
                    (user_id, project_id)
                )
                return cur.fetchone() is not None
    except Exception as e:
        logger.error(f"Error checking project access: {e}")
        return False

# --- Project Users Management ---

def add_user_to_project(project_id: str, user_id: str, role: str = 'READER'):
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO PROJECT_USERS (project_id, user_id, user_role) VALUES (%s, %s, %s) ON CONFLICT (project_id, user_id) DO UPDATE SET user_role = EXCLUDED.user_role",
                    (project_id, user_id, role)
                )
            conn.commit()
    except Exception as e:
        logger.error(f"Error adding user to project: {e}")
        raise

def remove_user_from_project(project_id: str, user_id: str):
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM PROJECT_USERS WHERE project_id = %s AND user_id = %s",
                    (project_id, user_id)
                )
            conn.commit()
    except Exception as e:
        logger.error(f"Error removing user from project: {e}")
        raise

def list_project_users(project_id: str) -> List[Dict[str, Any]]:
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT u.id, u.username, u.email, pu.user_role 
                    FROM USERS u
                    JOIN PROJECT_USERS pu ON u.id = pu.user_id
                    WHERE pu.project_id = %s
                    """,
                    (project_id,)
                )
                rows = cur.fetchall()
                return [
                    {
                        "id": str(r[0]),
                        "username": r[1],
                        "email": r[2],
                        "user_role": r[3]
                    } for r in rows
                ]
    except Exception as e:
        logger.error(f"Error listing project users: {e}")
        return []

# --- Investigation CRUD ---

def list_investigations_for_project(project_id: str) -> List[Dict[str, Any]]:
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT id, name, status, current_node, created_at FROM INVESTIGATIONS WHERE project_id = %s ORDER BY created_at DESC",
                    (project_id,)
                )
                rows = cur.fetchall()
                return [
                    {
                        "id": str(r[0]),
                        "name": r[1],
                        "status": r[2],
                        "current_node": r[3],
                        "created_at": r[4].isoformat()
                    } for r in rows
                ]
    except Exception as e:
        logger.error(f"Error listing investigations: {e}")
        return []

def create_investigation(project_id: str, name: str) -> str:
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO INVESTIGATIONS (project_id, name) VALUES (%s, %s) RETURNING id",
                    (project_id, name)
                )
                investigation_id = cur.fetchone()[0]
            conn.commit()
            return str(investigation_id)
    except Exception as e:
        logger.error(f"Error creating investigation: {e}")
        raise

def delete_investigation(investigation_id: str):
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM INVESTIGATIONS WHERE id = %s", (investigation_id,))
            conn.commit()
    except Exception as e:
        logger.error(f"Error deleting investigation: {e}")
        raise

def get_or_create_default_investigation(user_id: Optional[str] = None) -> str:
    """
    Ensures a default client, project, and investigation exist.
    If user_id is provided, ensures they are linked to the project.
    Returns the investigation_id.
    """
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                # 1. Get or create default client
                cur.execute("SELECT id FROM CLIENTS WHERE name = 'Default Client'")
                client_row = cur.fetchone()
                if client_row:
                    client_id = client_row[0]
                else:
                    cur.execute("INSERT INTO CLIENTS (name, description) VALUES ('Default Client', 'System default client') RETURNING id")
                    client_id = cur.fetchone()[0]

                # 2. Get or create default project
                cur.execute("SELECT id FROM PROJECTS WHERE name = 'Default Project' AND client_id = %s", (client_id,))
                project_row = cur.fetchone()
                if project_row:
                    project_id = project_row[0]
                else:
                    cur.execute("INSERT INTO PROJECTS (name, description, client_id) VALUES ('Default Project', 'System default project', %s) RETURNING id", (client_id,))
                    project_id = cur.fetchone()[0]

                # 3. Ensure user has access if user_id is provided
                if user_id:
                    cur.execute("INSERT INTO PROJECT_USERS (project_id, user_id, user_role) VALUES (%s, %s, 'ADMIN') ON CONFLICT DO NOTHING", (project_id, user_id))

                # 4. Get or create default investigation
                cur.execute("SELECT id FROM INVESTIGATIONS WHERE project_id = %s ORDER BY created_at DESC LIMIT 1", (project_id,))
                investigation_row = cur.fetchone()
                if investigation_row:
                    investigation_id = investigation_row[0]
                else:
                    cur.execute("INSERT INTO INVESTIGATIONS (project_id, name) VALUES (%s, 'Initial Investigation') RETURNING id", (project_id,))
                    investigation_id = cur.fetchone()[0]

                conn.commit()
                return str(investigation_id)
    except Exception as e:
        logger.error(f"Error in get_or_create_default_investigation: {e}")
        raise

def update_investigation_status(investigation_id: str, status: str, current_node: str, error_message: Optional[str] = None):
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE INVESTIGATIONS SET status = %s, current_node = %s, error_message = %s WHERE id = %s",
                    (status, current_node, error_message, investigation_id)
                )
            conn.commit()
    except Exception as e:
        logger.error(f"Error updating investigation status: {e}")

def update_investigation_data(investigation_id: str, raw_scope: Optional[str] = None, input_profile: Optional[Dict] = None, report: Optional[str] = None):
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                updates = []
                params = []
                if raw_scope is not None:
                    updates.append("raw_scope = %s")
                    params.append(raw_scope)
                if input_profile is not None:
                    updates.append("input_profile = %s")
                    params.append(json.dumps(input_profile))
                if report is not None:
                    updates.append("report = %s")
                    params.append(report)
                
                if updates:
                    params.append(investigation_id)
                    query = f"UPDATE INVESTIGATIONS SET {', '.join(updates)} WHERE id = %s"
                    cur.execute(query, tuple(params))
            conn.commit()
    except Exception as e:
        logger.error(f"Error updating investigation data: {e}")

# --- Message CRUD ---

def save_message(investigation_id: str, message: Message):
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO MESSAGE_HISTORY (investigation_id, sender_type, message, metadata)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (investigation_id, message.role, message.content, json.dumps({"id": message.id, "tool_calls": message.tool_calls}))
                )
            conn.commit()
    except Exception as e:
        logger.error(f"Error saving message: {e}")

def load_messages(investigation_id: str) -> List[Message]:
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT sender_type, message, metadata FROM MESSAGE_HISTORY WHERE investigation_id = %s ORDER BY created_at ASC",
                    (investigation_id,)
                )
                rows = cur.fetchall()
                messages = []
                for row in rows:
                    meta = row[2] if isinstance(row[2], dict) else json.loads(row[2])
                    messages.append(Message(
                        id=meta.get("id"),
                        role=row[0],
                        content=row[1],
                        tool_calls=meta.get("tool_calls")
                    ))
                return messages
    except Exception as e:
        logger.error(f"Error loading messages: {e}")
        return []

# --- Scope CRUD ---

def save_scope(investigation_id: str, scope: PentestScope):
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                white_list = [json.loads(t.model_dump_json()) for t in (scope.white_list or [])]
                black_list = [json.loads(t.model_dump_json()) for t in (scope.black_list or [])]
                time_constraints = json.loads(scope.global_time_constraints.model_dump_json()) if scope.global_time_constraints else None

                cur.execute(
                    """
                    INSERT INTO SCOPE (investigation_id, white_list, black_list, global_time_constraints)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT (investigation_id) DO UPDATE SET
                        white_list = EXCLUDED.white_list,
                        black_list = EXCLUDED.black_list,
                        global_time_constraints = EXCLUDED.global_time_constraints
                    """,
                    (investigation_id, json.dumps(white_list), json.dumps(black_list), json.dumps(time_constraints))
                )
            conn.commit()
    except Exception as e:
        logger.error(f"Error saving scope: {e}")

def load_scope(investigation_id: str) -> Optional[PentestScope]:
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT white_list, black_list, global_time_constraints FROM SCOPE WHERE investigation_id = %s",
                    (investigation_id,)
                )
                row = cur.fetchone()
                if row:
                    # row[0], row[1], row[2] are already dicts/lists from psycopg2's JSONB handling
                    return PentestScope(
                        white_list=row[0] or [],
                        black_list=row[1] or [],
                        global_time_constraints=row[2]
                    )
    except Exception as e:
        logger.error(f"Error loading scope: {e}")
    return None

# --- Execution Plan CRUD ---

def save_execution_step(investigation_id: str, step: ExecutionStep):
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                target_json = step.target.model_dump()
                tool_args_json = step.tool_args or {}
                result_json = step.result or {}

                cur.execute(
                    """
                    INSERT INTO EXECUTION_PLAN (investigation_id, step_id, name, description, target, phase, tool_name, tool_args, result)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (investigation_id, step.stepid, step.name, step.description, json.dumps(target_json), step.kill_chain_phase, step.tool_name, json.dumps(tool_args_json), json.dumps(result_json))
                )
            conn.commit()
    except Exception as e:
        logger.error(f"Error saving execution step: {e}")

def load_execution_plan(investigation_id: str) -> ExecutionPlan:
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT step_id, name, description, target, phase, tool_name, tool_args, result FROM EXECUTION_PLAN WHERE investigation_id = %s ORDER BY step_id ASC",
                    (investigation_id,)
                )
                rows = cur.fetchall()
                steps = []
                for row in rows:
                    steps.append(ExecutionStep(
                        stepid=row[0],
                        name=row[1],
                        description=row[2],
                        target=row[3], # JSONB is already a dict
                        kill_chain_phase=row[4],
                        tool_name=row[5],
                        tool_args=row[6], # JSONB is already a dict
                        result=row[7]  # JSONB is already a dict
                    ))
                return ExecutionPlan(step=steps)
    except Exception as e:
        logger.error(f"Error loading execution plan: {e}")
        return ExecutionPlan(step=[])

# --- Metrics CRUD ---

def save_metrics(investigation_id: str, metrics: WorkflowMetrics):
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO WORKFLOW_METRICS (investigation_id, node_origin, input_tokens, output_tokens, total_tokens)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (investigation_id, metrics.node_origin, metrics.input_tokens, metrics.output_tokens, metrics.total_tokens)
                )
            conn.commit()
    except Exception as e:
        logger.error(f"Error saving metrics: {e}")

def load_metrics(investigation_id: str) -> List[WorkflowMetrics]:
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT node_origin, input_tokens, output_tokens, total_tokens FROM WORKFLOW_METRICS WHERE investigation_id = %s ORDER BY created_at ASC",
                    (investigation_id,)
                )
                rows = cur.fetchall()
                metrics_list = []
                for row in rows:
                    metrics_list.append(WorkflowMetrics(
                        node_origin=row[0],
                        input_tokens=row[1],
                        output_tokens=row[2],
                        total_tokens=row[3]
                    ))
                return metrics_list
    except Exception as e:
        logger.error(f"Error loading metrics: {e}")
        return []

# --- Full State Load ---

def load_full_state(investigation_id: str) -> Dict[str, Any]:
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT status, current_node, error_message, raw_scope, input_profile, report FROM INVESTIGATIONS WHERE id = %s",
                    (investigation_id,)
                )
                row = cur.fetchone()
                if not row:
                    return {}
                
                status_str = row[0]
                current_node = row[1]
                error = row[2]
                raw_scope = row[3]
                input_profile_data = row[4]
                report = row[5]

                return {
                    "status": Status(current_node=current_node, error=error),
                    "raw_scope": raw_scope or "",
                    "input_profile": PentestInputProfile(**input_profile_data) if input_profile_data else PentestInputProfile(),
                    "report": report or "",
                    "workflow_running": status_str == "running",
                    "messages": load_messages(investigation_id),
                    "parsed_scope": load_scope(investigation_id) or PentestScope(),
                    "plan": load_execution_plan(investigation_id),
                    "metrics": load_metrics(investigation_id)
                }
    except Exception as e:
        logger.error(f"Error loading full state: {e}")
        return {}
