"""
Astatine Workflow Engine & State Management

This module implements the central state machine and workflow orchestration logic.
It manages the progression of a penetration test through various stages (Nodes),
handles persistence via the repository, and manages real-time state for active investigations.

Key Components:
- active_states: In-memory cache of AstatineState objects.
- workflow(): The main asynchronous loop driving the penetration test.
- process_node_result(): Standardized handling of AI node outputs.
"""

import json
import logging
import asyncio
import os
from typing import Optional, Any, List, Dict
from core.schema.schema import (
    AstatineState, PentestScope, PentestInputProfile, Status, Message, ExecutionPlan, WorkflowMetrics, ExecutionStep
)
from core.nodes.scope_parser_node import scope_parser_node
from core.nodes.scope_validator_node import scope_validator_node
from core.nodes.input_node import input_node
from core.nodes.execution_node import execution_node
from core.nodes.planner_node import planner_node
from core.nodes.reporter_node import reporter_node
import core.utils.utils as utils
import core.database.repository as repo

logger = logging.getLogger(__name__)

# ============================================================================
# Global State Management
# ============================================================================

# Map investigation_id -> AstatineState (Active in-memory state)
active_states: Dict[str, AstatineState] = {}

# Map investigation_id -> asyncio.Event (Used for Human-in-the-loop synchronization)
human_input_events: Dict[str, asyncio.Event] = {}

def get_state(investigation_id: str) -> AstatineState:
    """
    Retrieves the current state for an investigation.
    If the state is not in memory, it attempts to load it from the database.
    """
    if investigation_id not in active_states:
        load_state_from_db(investigation_id)
    return active_states[investigation_id]

def get_human_input_event(investigation_id: str) -> asyncio.Event:
    """
    Retrieves or creates an asyncio.Event used to signal human input
    for a specific investigation (HITL phase).
    """
    if investigation_id not in human_input_events:
        human_input_events[investigation_id] = asyncio.Event()
    return human_input_events[investigation_id]

# ============================================================================
# Persistence Helpers
# ============================================================================

def load_state_from_db(investigation_id: str) -> None:
    """
    Loads the full application state from the PostgreSQL database.
    If no state exists, a fresh initial state is created.
    """
    global active_states
    
    db_state = repo.load_full_state(investigation_id)
    if db_state:
        active_states[investigation_id] = db_state
        logger.info(f"Successfully loaded state for investigation {investigation_id}")
    else:
        # Initialize fresh state if not found
        active_states[investigation_id] = {
            "messages": [],
            "raw_scope": "",
            "parsed_scope": PentestScope(),
            "input_profile": PentestInputProfile(),
            "plan": ExecutionPlan(step=[]),
            "tool_execution_history": [],
            "status": Status(current_node="idle"),
            "metrics": [],
            "report": "",
            "workflow_running": False
        }
        logger.info(f"Initialized fresh state for investigation {investigation_id}")

# ============================================================================
# Workflow Helper Functions
# ============================================================================

def update_status(investigation_id: str, node_name: str, error: Optional[str] = None) -> None:
    """
    Updates the current active node and persists the status to the database.
    This is used for real-time UI updates on the frontend.
    """
    state = get_state(investigation_id)
    status = Status(current_node=node_name, error=error)
    state["status"] = status
    
    repo.update_investigation_status(
        investigation_id,
        status="running" if state.get("workflow_running") else "idle" if not error else "error",
        current_node=node_name,
        error_message=error
    )


def handle_node_error(investigation_id: str, node_name: str, error: Exception) -> None:
    """
    Logs and handles exceptions that occur during Node execution.
    Updates the investigation status to 'error' state.
    """
    error_msg = str(error)
    logger.error(f"Failed in {node_name} for investigation {investigation_id}: {error_msg}")
    update_status(investigation_id, "error", error_msg)
    raise ValueError(f"Failed in {node_name}: {error_msg}")


def validate_metrics(investigation_id: str, metrics: Optional[WorkflowMetrics], node_name: str) -> None:
    """
    Ensures that token usage metrics were correctly captured during node execution.
    """
    if metrics is None:
        error_msg = f"Failed to calculate token usage in {node_name}."
        logger.error(error_msg)
        update_status(investigation_id, "error", error_msg)
        raise ValueError(error_msg)


def process_node_result(investigation_id: str, result: Any, node_name: str) -> tuple:
    """
    Standardized processor for Node results.
    Unpacks (data, metrics), validates metrics, and persists them to the database.
    """
    if isinstance(result, ValueError):
        handle_node_error(investigation_id, node_name, result)

    data, metrics = result
    validate_metrics(investigation_id, metrics, node_name)
    
    state = get_state(investigation_id)
    state["metrics"].append(metrics)
    repo.save_metrics(investigation_id, metrics)

    return data, metrics

# ============================================================================
# Core Workflow Orchestrator
# ============================================================================

async def workflow(investigation_id: str) -> None:
    """
    The main workflow engine. Orchestrates the full penetration testing lifecycle.
    
    Phases:
    1. Scope Parsing: Converts raw user input into structured assets.
    2. Scope Validation: Verifies ownership and accessibility of assets.
    3. HITL (Human-in-the-loop): Interactive chat loop to refine the pentest profile.
    4. Planning & Execution: Iterative loop that generates a plan and executes it via MCP.
    5. Reporting: Final synthesis of all findings into a Markdown report.
    """
    state = get_state(investigation_id)
    event = get_human_input_event(investigation_id)

    try:
        # Validate initial state
        if not state.get("raw_scope"):
            raise ValueError("No scope found in State.")

        # Step 1: Parse Scope
        update_status(investigation_id, "scope_parser")
        parsed_scope_result = await asyncio.to_thread(scope_parser_node, state)
        parsed_scope, metrics = process_node_result(investigation_id, parsed_scope_result, "scope_parser")
        state["parsed_scope"] = parsed_scope
        repo.save_scope(investigation_id, parsed_scope)

        # Step 2: Validate Scope
        update_status(investigation_id, "scope_validator")
        validated_scope_result = await asyncio.to_thread(scope_validator_node, state)
        validated_scope, metrics = process_node_result(investigation_id, validated_scope_result, "scope_validator")
        state["parsed_scope"] = validated_scope
        repo.save_scope(investigation_id, validated_scope)

        update_status(investigation_id, "idle")
        logger.info(f"Successfully parsed and validated scope for {investigation_id}.")

        # Step 3: Chat Loop (HITL)
        while True:
            logger.info(f"Waiting for human input for {investigation_id}...")
            update_status(investigation_id, "waiting_for_human")

            event.clear()
            await event.wait() # Waits for signal from the Chat API endpoint

            update_status(investigation_id, "input_node")
            result = await asyncio.to_thread(input_node, state)

            return_message, metrics = process_node_result(investigation_id, result, "input_node")

            if isinstance(return_message, dict):
                tool_calls = return_message.get("tool_calls", [])
            else:
                tool_calls = getattr(return_message, "tool_calls", [])

            # Check if LLM decided to move forward by generating a PentestInputProfile
            if tool_calls:
                tool_call = tool_calls[0]

                if tool_call.get('name') == 'PentestInputProfile':
                    logger.info("LLM successfully called PentestInputProfile. Extracting payload...")
                    tool_args = tool_call.get('args', {})

                    try:
                        profile_object = PentestInputProfile(**tool_args)
                        state["input_profile"] = profile_object
                        repo.update_investigation_data(investigation_id, input_profile=profile_object.model_dump())
                        logger.info("Successfully saved validated PentestInputProfile to state.")
                        break  # Exit the HITL loop

                    except Exception as e:
                        logger.warning(f"Failed to instantiate PentestInputProfile: {e}")
                        error_msg = f"Your tool call arguments failed validation: {e}. Please fix them."

                        current_messages = state.get("messages", [])
                        new_msgs = [Message(role="ai", content=str(return_message)), Message(role="ai", content=error_msg)]
                        state["messages"] = utils.add_messages(current_messages, new_msgs)
                        for msg in new_msgs:
                            repo.save_message(investigation_id, msg)
                        continue

            ai_msg = Message(role="ai", content=str(return_message))
            state["messages"] = utils.add_messages(state.get("messages", []), ai_msg)
            repo.save_message(investigation_id, ai_msg)
            logger.info(f"Successfully received user message for {investigation_id}.")
            update_status(investigation_id, "waiting_for_human")

        # Step 4: Iterative Planning & Execution
        mcp_config_path = os.getenv(
            "MCP_CONFIG_PATH",
            "/app/mcp_server.json"
        )
        for i in range(10): # Limit to 10 iterations to prevent runaway
            logger.info(f"Iteration: {i}")
            
            # Step 4a: Plan Execution
            update_status(investigation_id, "planner_node")
            planner_result = await planner_node(state, mcp_config_path)

            strategic_step, metrics = process_node_result(investigation_id, planner_result, "planner_node")

            # Step 4b: Execute strategic step via MCP
            update_status(investigation_id, "execution_node")
            
            if "plan" not in state:
                state["plan"] = ExecutionPlan(step=[])
            state["plan"].step.append(strategic_step)
            
            execution_result = await execution_node(strategic_step, state, mcp_config_path)

            execution_steps, metrics = process_node_result(investigation_id, execution_result, "execution_node")
            
            # Update state with fully detailed results
            state["plan"].step[-1] = execution_steps
            
            # Persist execution results
            if isinstance(execution_steps, list):
                for step in execution_steps:
                    repo.save_execution_step(investigation_id, step)
            else:
                repo.save_execution_step(investigation_id, execution_steps)
            
            logger.info(f"Success: {state.get('plan')}")

        # Step 5: Final Reporting
        update_status(investigation_id, "reporter_node")
        reporter_result = await reporter_node(state)
        report, metrics = process_node_result(investigation_id, reporter_result, "reporter_node")
        state["report"] = report
        repo.update_investigation_data(investigation_id, report=report)
        logger.info(f"Successfully generated report for {investigation_id}.")

    except Exception as e:
        logger.error(f"Error in workflow for {investigation_id}: {str(e)}", exc_info=True)
        update_status(investigation_id, "error", str(e))
    finally:
        state["workflow_running"] = False
        update_status(investigation_id, "idle")

