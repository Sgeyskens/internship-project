import logging
from typing import Tuple, Union
from pathlib import Path
from asyncio import to_thread
from core.utils.providers import create_llm_instance
from core.utils.config import current_llm_config
from core.schema.schema import WorkflowMetrics, ExecutionPlan, AstatineState
import core.utils.utils as utils

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


async def reporter_node(state: AstatineState) -> Union[Tuple[str, WorkflowMetrics], ValueError]:
    try:
        logger.info("Starting reporter node")
        
        execution_plan = state.get("plan")
        pentest_input_profile = state.get("input_profile")

        if execution_plan is None or not isinstance(execution_plan, ExecutionPlan):
            logger.error("Invalid or missing execution_plan passed to reporter node")
            return ValueError("Invalid or missing execution_plan passed to reporter node")

        logger.info(f"Using LLM Provider: {current_llm_config.provider}")
        llm = create_llm_instance(current_llm_config)

        prompt_path = Path(r'/app/core/nodes/prompts/ReporterPrompt.md')
        system_prompt = utils.read_file_content(prompt_path)

        if not system_prompt:
            return ValueError("Could not read the system prompt file.")

        logger.info("Invoking Reporter LLM")
        
        # We use a string output, so we don't need the structured output validator.
        # Instead, we just invoke the LLM directly.
        messages = [
            ("system", system_prompt),
            ("human", f"ExecutionPlan: {execution_plan.model_dump_json()}\n\nPentestInputProfile: {pentest_input_profile.model_dump_json()}")
        ]
        
        invocation_result = await to_thread(llm.invoke, messages)

        # Extract markdown string
        report_markdown = utils.extract_response_text(invocation_result)
        
        if not report_markdown:
            return ValueError("LLM failed to generate a report.")

        # Extract token usage
        raw_token_usage = utils.extract_token_usage(invocation_result)

        metrics = WorkflowMetrics(
            node_origin="reporter_node",
            input_tokens=raw_token_usage.get("prompt_tokens", 0),
            output_tokens=raw_token_usage.get("completion_tokens", 0),
        )
        logger.info(
            f"LLM Token Usage for Reporting: Input: {metrics.input_tokens}, Output: {metrics.output_tokens}, Total: {metrics.total_tokens}")

        return report_markdown, metrics

    except Exception as e:
        logger.error(f"Unexpected error in reporter node: {e}", exc_info=True)
        return ValueError(f"Unexpected error in reporter node: {e}")

