"""
Astatine Planner Node

This node is responsible for generating tactical steps for the penetration test.
It analyzes the current PentestInputProfile, the previous execution history, and
the available tools from the MCP server to decide on the next strategic move.
"""

import logging
from typing import Tuple, Union
from pathlib import Path
from asyncio import to_thread
from core.utils.providers import create_llm_instance
from core.utils.config import current_llm_config, MCPToolConfig
from core.schema.schema import StrategicStep, Message, WorkflowMetrics, PentestInputProfile, AstatineState
import core.utils.utils as utils

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


async def planner_node(state: AstatineState, config_path: str) -> Union[Tuple[StrategicStep, WorkflowMetrics], ValueError]:
    """
    Invokes the LLM to generate a StrategicStep.
    
    Args:
        state: The current AstatineState.
        config_path: Path to the mcp_server.json configuration file.
        
    Returns:
        A tuple of (StrategicStep, WorkflowMetrics) on success, or a ValueError on failure.
    """
    # 1. Initialize mcp_clients at the top so the 'finally' block can always access it
    mcp_clients = []

    try:
        logger.info("Starting planner node")
        
        pentest_input_profile = state.get("input_profile")
        execution_plan = state.get("plan")
        if pentest_input_profile is None or not isinstance(pentest_input_profile, PentestInputProfile):
            logger.error("Invalid or missing message list passed to planner node")
            return ValueError("Invalid or missing message list passed to planner node")

        logger.info(f"Using LLM Provider: {current_llm_config.provider}")
        llm = create_llm_instance(current_llm_config)

        prompt_path = Path(r'/app/core/nodes/prompts/PlannerPrompt.md')
        system_prompt = utils.read_file_content(prompt_path)

        if not system_prompt:
            return ValueError("Could not read the system prompt file.")

        mcp_tools = []
        if config_path:
            logger.info(f"Requesting available tools from MCP server defined in {config_path}")
            # 2. This populates the active clients
            mcp_tools, mcp_clients = await MCPToolConfig.get_all_tools(config_path)
        else:
            logger.info("No MCP server defined")

        logger.info("Invoking Scope Planner LLM with automatic validation")
        input_msg = Message(role="human",
                            content=f"InputProfile: {pentest_input_profile} \n\n Available Tools: {mcp_tools if mcp_tools else 'None'} \n\n Previous executed steps: {execution_plan}")

        # Call the reusable validation utility
        invocation_result = await to_thread(
            utils.invoke_llm_with_validation,
                llm=llm,
                system_prompt=system_prompt,
                user_input=input_msg,
                output_schema_class=StrategicStep,
                max_retries=3
        )

        strategic_step, raw_token_usage = invocation_result

        metrics = WorkflowMetrics(
            node_origin="planner_node",
            input_tokens=raw_token_usage.get("prompt_tokens", 0),
            output_tokens=raw_token_usage.get("completion_tokens", 0),
        )
        logger.info(
            f"LLM Token Usage for Planning: Input: {metrics.input_tokens}, Output: {metrics.output_tokens}, Total: {metrics.total_tokens}")

        return strategic_step, metrics

    except Exception as e:
        logger.error(f"Unexpected error in planner node: {e}", exc_info=True)
        return ValueError(f"Unexpected error in planner node: {e}")

    finally:
        # 3. CRITICAL FIX: Always clean up dangling connections before the node exits
        if mcp_clients:
            logger.info(f"Cleaning up {len(mcp_clients)} active MCP connections...")
            for client in mcp_clients:
                # Assuming client has the disconnect() method we built earlier
                if hasattr(client, 'disconnect'):
                    await client.disconnect()
