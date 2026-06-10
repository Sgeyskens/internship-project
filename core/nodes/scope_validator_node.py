import logging
from pathlib import Path
from typing import Union, Tuple

from core.schema.schema import PentestScope, ScopeValidationResult, WorkflowMetrics, AstatineState, Message
from core.utils.providers import create_llm_instance
from core.utils.config import current_llm_config
import core.utils.utils as utils

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def scope_validator_node(state: AstatineState) -> Union[
    Tuple[PentestScope, WorkflowMetrics], ValueError]:
    """
    Validates a previously parsed scope against the raw user input to ensure no data was missed.
    
    Args:
        state: The overall state containing the raw_scope and parsed_scope.
        
    Returns:
        A tuple containing the validated/corrected PentestScope and the WorkflowMetrics, 
        or a ValueError if parsing/validation fails.
    """
    try:
        logger.info("Starting scope validator node")
        
        raw_scope = state.get("raw_scope")
        parsed_scope = state.get("parsed_scope")

        if not raw_scope or not isinstance(raw_scope, str) or not raw_scope.strip():
            logger.error("Raw scope is missing, empty, or invalid")
            return ValueError("Raw scope is missing, empty, or invalid")

        if parsed_scope is None or not isinstance(parsed_scope, PentestScope):
            logger.error("Parsed scope is missing or not a PentestScope instance")
            return ValueError("Parsed scope is missing or not a PentestScope instance")

        logger.info(f"Using LLM Provider: {current_llm_config.provider}")
        llm = create_llm_instance(current_llm_config)

        prompt_path = Path(r'/app/core/nodes/prompts/ScopeValidatorPrompt.md')
        system_prompt = utils.read_file_content(prompt_path)

        if not system_prompt:
            logger.error("Could not read the system prompt file.")
            return ValueError("Could not read the system prompt file.")

        user_input = Message(role="ai",content=f"Raw Scope:\n{raw_scope}\n\nParsed Scope Draft:\n{parsed_scope.model_dump_json()}")
        logger.info("Invoking Scope Validator LLM")

        # Call the reusable validation utility
        invocation_result = utils.invoke_llm_with_validation(
            llm=llm,
            system_prompt=system_prompt,
            user_input=user_input,
            output_schema_class=ScopeValidationResult,
            max_retries=3
        )

        # Handle retries exhausted / utility failure
        if isinstance(invocation_result, ValueError):
            return invocation_result

        # Unpack success
        validation_output, raw_token_usage = invocation_result

        # Determine the final scope based on the LLM's assessment
        final_scope = parsed_scope
        if validation_output.has_passed_scope_inspection:
            logger.info("LLM determined original scope is completely valid. Proceeding without changes.")
        else:
            logger.warning("LLM detected missing or incorrect data. Applying corrected scope.")
            logger.warning(f"Feedback of the llm: {validation_output.reasoning}")
            if validation_output.corrected_scope:
                final_scope = validation_output.corrected_scope
            else:
                logger.error("LLM flagged scope as invalid but failed to provide a corrected scope!")
                return ValueError("LLM flagged scope as invalid but failed to provide a corrected scope.")

        # Record metrics
        metrics = WorkflowMetrics(
            node_origin="scope_validator_node",
            input_tokens=raw_token_usage.get("prompt_tokens", 0),
            output_tokens=raw_token_usage.get("completion_tokens", 0),
        )

        logger.info(
            f"Validator Node Token Usage: Input: {metrics.input_tokens}, Output: {metrics.output_tokens}, Total: {metrics.total_tokens}")

        return final_scope, metrics

    except Exception as e:
        logger.error(f"Unexpected error in scope validator node: {e}", exc_info=True)
        return ValueError(f"Unexpected error in scope validator node: {e}")
