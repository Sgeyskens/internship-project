import logging
from pathlib import Path
from typing import Union, Tuple
from datetime import datetime
from core.utils.providers import create_llm_instance
from core.utils.config import current_llm_config
import core.utils.utils as utils
from core.schema.schema import PentestScope, WorkflowMetrics, AstatineState, Message

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def scope_parser_node(state: AstatineState) -> Union[Tuple[PentestScope, WorkflowMetrics], ValueError]:
    """
    Extract and normalize scope constraints.

    Reads scope from the state, normalizes text, and parses
    into a structured whitelist / blacklist format.

    Args:
        state: The overall state containing the raw scope.

    Returns:
        Tuple[PentestScope, WorkflowMetrics]: The parsed scope and the token usage metrics.
        
    Raises:
        ValueError: If the input is invalid or parsing fails after retries.
    """
    try:
        logger.info("Starting scope parser node")
        
        scope = state.get("raw_scope")

        if scope is None or not isinstance(scope, str):
            logger.error("Invalid or missing scope passed to scope parser node")
            return ValueError("Invalid or missing scope passed to scope parser node")

        if scope.strip() == "":
            logger.error("The scope can not be empty.")
            return ValueError("The scope can not be empty.")

        logger.info(f"Using LLM Provider: {current_llm_config.provider}")
        llm = create_llm_instance(current_llm_config)

        prompt_path = Path(r'/app/core/nodes/prompts/ScopeParserPrompt.md')
        system_prompt = utils.read_file_content(prompt_path)

        if not system_prompt:
            return ValueError("Could not read the system prompt file.")

        logger.info("Invoking Scope Parser LLM with automatic validation")
        msg_scope = Message(role="human", content=scope)
        # Use our new reusable utility function to handle LLM invocation, retry logic, and validation!
        invocation_result = utils.invoke_llm_with_validation(
            llm=llm,
            system_prompt=system_prompt.replace("{current_time}", datetime.now().isoformat()),
            user_input=msg_scope,
            output_schema_class=PentestScope,
            max_retries=3
        )

        # Check if the utility returned a ValueError (e.g., failed all retries)
        if isinstance(invocation_result, ValueError):
            return invocation_result

        # Unpack the successful result
        parsed_scope, raw_token_usage = invocation_result

        # Convert the raw dictionary from the utility into our Pydantic WorkflowMetrics model
        metrics = WorkflowMetrics(
            node_origin="scope_parser_node",
            input_tokens=raw_token_usage.get("prompt_tokens", 0),
            output_tokens=raw_token_usage.get("completion_tokens", 0),
            # total_tokens is calculated automatically by the model_validator in WorkflowMetrics
        )

        logger.info(
            f"LLM Token Usage for Scope Parsing: Input: {metrics.input_tokens}, Output: {metrics.output_tokens}, Total: {metrics.total_tokens}")

        return parsed_scope, metrics

    except Exception as e:
        logger.error(f"Unexpected error in scope parser node: {e}", exc_info=True)
        return ValueError(f"Unexpected error in scope parser node: {e}")

