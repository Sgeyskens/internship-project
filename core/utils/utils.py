"""
Astatine Shared Utilities

This module contains a collection of reusable helper functions used across the 
Astatine platform, including file handling, message management, LLM invocation wrappers,
and tool execution logic.
"""

import copy
import logging
import json
from typing import List, Union, Optional, Iterable, Type, Any, TypeVar, Tuple
from pathlib import Path

import inspect
import jsonschema
from jsonschema.exceptions import ValidationError as JsonSchemaValidationError
from pydantic import ValidationError as PydanticValidationError

from pydantic import BaseModel
import tiktoken
from core.schema.schema import Message, ExecutionStep
from urllib.parse import urlparse

from core.utils.mcp_client import MCPClient

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def banner():
    """Returns the ASCII art banner for the Astatine platform."""
    ascii_art = r""" 
      ______               __                 __      __                     
     /      \             |  \               |  \    |  \                    
    |  $$$$$$\  _______  _| $$_     ______  _| $$_    \$$ _______    ______  
    | $$__| $$ /       \|   $$ \   |      \|   $$ \  |  \|       \  /      \ 
    | $$    $$|  $$$$$$$ \$$$$$$    \$$$$$$\\$$$$$$  | $$| $$$$$$$\|  $$$$$$\
    | $$$$$$$$ \$$    \   | $$ __  /      $$ | $$ __ | $$| $$  | $$| $$    $$
    | $$  | $$ _\$$$$$$\  | $$|  \|  $$$$$$$ | $$|  \| $$| $$  | $$| $$$$$$$$
    | $$  | $$|       $$   \$$  $$ \$$    $$  \$$  $$| $$| $$  | $$ \$$     \
     \$$   \$$ \$$$$$$$     \$$$$   \$$$$$$$   \$$$$  \$$ \$$   \$$  \$$$$$$$
    """

    return ascii_art


def check_file(paths: Union[Iterable[Path], Path] = Path("core/files/scope.txt")) -> List[bool]:
    """
    Checks if one or more files exist at the given paths.

    Args:
        paths: A single Path object or an iterable of Path objects to check.

    Returns:
        A list of booleans indicating whether each file exists.
    """
    # Ensure paths is always an iterable for the loop
    path_iterable: Iterable[Path] = [paths] if isinstance(paths, Path) else paths

    results = []
    for path in path_iterable:
        try:
            if path.is_file():
                logger.info(f"File found at: {path}")
                results.append(True)
            else:
                logger.warning(f"File not found at: {path}")
                results.append(False)
        except Exception as e:
            logger.error(f"An error occurred while checking for file {path}: {e}")
            results.append(False)

    return results


def read_file_content(path: Path = Path("core/files/scope.txt")) -> Optional[str]:
    """
    Reads and returns the content of a specific file if it exists.

    Args:
        path: The directory path where the file is located.
    Returns:
        The content of the file as a string if it exists and can be read, 
        or None if the file is not found, file is empty, or an error occurs.
    """
    try:
        if not path.is_file():
            logger.warning(f"File '{path.name}' not found at: {path}")
            return None

        if path.stat().st_size == 0:
            logger.warning(f"File '{path.name}' is empty at: {path}")
            return None

        logger.info(f"Reading file '{path.name}' from: {path}")
        return path.read_text()
    except Exception as e:
        logger.error(f"An error occurred while reading file {path.name} in {path.parent}: {e}")
        return None


# 2. The Cleaned Reducer
def add_messages(left: Union[List[Message], Message, None], right: Union[List[Message], Message, None]) -> List[Message]:
    """
    A pure Python reducer that perfectly mimics LangChain's add_messages,
    using Message objects instead of standard dictionaries.
    """

    # We only need to coerce to a list now.
    # Pydantic guarantees every object has an ID, so we deleted the manual injection.
    def _coerce_to_list(msgs: Union[List[Message], Message, None]) -> List[Message]:
        if msgs is None:
            return []
        return [msgs] if not isinstance(msgs, list) else msgs

    left_msgs = _coerce_to_list(left)
    right_msgs = _coerce_to_list(right)

    # Merge logic (Upsert and Delete)
    merged_by_id = {msg.id: msg for msg in left_msgs}

    for msg in right_msgs:
        merged_by_id[msg.id] = msg

    return list(merged_by_id.values())

def output_format(model_class: Type[BaseModel]) -> str:
    """
    Takes a Pydantic model class and generates formatting instructions 
    for an LLM to output JSON matching that schema.
    
    Args:
        model_class: A Pydantic BaseModel class (not an instance).
        
    Returns:
        A string containing instructions and the JSON schema.
    """
    if not issubclass(model_class, BaseModel):
        raise TypeError("Expected a Pydantic BaseModel class.")

    # Get the schema representation of the model
    # Using model_json_schema() for Pydantic v2
    if hasattr(model_class, "model_json_schema"):
        raw_schema = model_class.model_json_schema()
    else:
        # Fallback for older Pydantic versions
        # Note: Suppress IDE warnings as we handle both v1 and v2
        raw_schema = model_class.schema()  # type: ignore

    # Create a copy to avoid altering the original
    schema = copy.deepcopy(raw_schema)

    def prune_schema(obj: Any) -> Any:
        if isinstance(obj, dict):
            # Keys that Pydantic auto-generates but the LLM doesn't need
            # (Keep 'description' as it helps the LLM understand intent)
            keys_to_remove = ["title", "default"]
            for key in keys_to_remove:
                obj.pop(key, None)

            # Recursively clean the rest of the dictionary
            return {k: prune_schema(v) for k, v in obj.items()}
        elif isinstance(obj, list):
            return [prune_schema(item) for item in obj]
        return obj

    reduced_schema = prune_schema(schema)

    # Ensure json in context is well-formed with double quotes.
    schema_str = json.dumps(reduced_schema, ensure_ascii=False, separators=(',', ':'))

    instructions = (
        "You are a strict data extraction system. You must output a raw JSON object "
        "that adheres exactly to the following JSON schema.\n\n"
        f"SCHEMA:\n{schema_str}\n\n"
        "CRITICAL RULES:\n"
        "1. Output ONLY valid JSON. Absolutely no conversational text.\n"
        "2. Do NOT wrap the JSON in Markdown code blocks (e.g., no ```json).\n"
        "3. Ensure all required fields are populated correctly."
    )

    return instructions


def extract_response_text(response) -> str | None:
    content = getattr(response, "content", None)
    if isinstance(content, str):
        content = content.strip()
    if content:
        return content
    try:
        blocks = getattr(response, "content_blocks", None)
        if blocks:
            if isinstance(blocks, list):
                return "\n".join(block if isinstance(block, str) else json.dumps(block) for block in blocks)
            return str(blocks)
    except Exception:
        pass
    return None


def extract_token_usage(response) -> dict:
    """
    Extracts token usage metrics from an LLM response if available.
    """
    usage = {
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0
    }

    # Check response_metadata (Common in newer LangChain versions)
    metadata = getattr(response, "response_metadata", {})
    if "token_usage" in metadata:
        tu = metadata["token_usage"]
        usage["prompt_tokens"] = tu.get("prompt_tokens", 0)
        usage["completion_tokens"] = tu.get("completion_tokens", 0)
        usage["total_tokens"] = tu.get("total_tokens", 0)
        return usage

    # Fallback checks depending on specific provider implementation
    usage_metadata = getattr(response, "usage_metadata", {})
    if usage_metadata and isinstance(usage_metadata, dict):
        usage["prompt_tokens"] = usage_metadata.get("input_tokens", 0)
        usage["completion_tokens"] = usage_metadata.get("output_tokens", 0)
        usage["total_tokens"] = usage_metadata.get("total_tokens", 0)
        return usage

    return usage


def count_tokens_tiktoken(text: str, model_name: str = "gpt-4o") -> int:
    """
    Counts the number of tokens in a given string using tiktoken.
    Falls back to cl100k_base if the exact model encoding isn't found.
    """
    try:
        try:
            encoding = tiktoken.encoding_for_model(model_name)
        except KeyError:
            # Fallback to the standard encoding for modern OpenAI models
            encoding = tiktoken.get_encoding("cl100k_base")
        return len(encoding.encode(text))
    except Exception as e:
        logger.warning(f"Failed to count tokens with tiktoken: {e}")
        return 0


T = TypeVar('T', bound=BaseModel)

NATIVE_STRUCTURED_OUTPUT_PROVIDERS = {"openai", "gemini", "anthropic"}

VALIDATION_RETRY_MESSAGE_TEMPLATE = (
    "YOUR PREVIOUS ATTEMPT FAILED VALIDATION WITH THIS ERROR:\n"
    "{error}\n"
    "PLEASE FIX THE JSON TO MATCH THE SCHEMA EXACTLY. "
    "DO NOT RETURN ANYTHING EXCEPT VALID JSON."
)


def _build_system_prompt(system_prompt: str, output_schema_class: Type[T], use_native_structured_output: bool) -> str:
    if use_native_structured_output:
        logger.debug("Using native structured output. Schema instructions will be handled by provider integration.")
        return system_prompt

    logger.debug("Using manual JSON validation fallback. Appended schema instructions to system prompt.")
    return f"{system_prompt}\n\n{output_format(output_schema_class)}"


def _build_retry_messages(
        current_system_prompt: str,
        user_input: Message,
        last_error: str,
        last_response_text: str,
        attempt_number: int,
) -> list[tuple[str, str]]:
    messages = [
        ("system", current_system_prompt),
        (user_input.role, user_input.content),
    ]

    if last_error and last_response_text:
        logger.info(
            f"Adding validation retry feedback to attempt {attempt_number}. "
            f"Previous error length: {len(last_error)} chars, "
            f"previous response length: {len(last_response_text)} chars"
        )
        messages.append(("ai", last_response_text))
        messages.append(("human", VALIDATION_RETRY_MESSAGE_TEMPLATE.format(error=last_error)))

    return messages


def _add_token_usage(total_usage: dict, prompt_tokens: int = 0, completion_tokens: int = 0) -> None:
    total_usage["prompt_tokens"] += prompt_tokens
    total_usage["completion_tokens"] += completion_tokens
    total_usage["total_tokens"] += prompt_tokens + completion_tokens


def _strip_markdown_json_fence(response_text: str) -> str:
    cleaned_text = response_text.strip()

    if cleaned_text.startswith("```json"):
        cleaned_text = cleaned_text[7:]
    elif cleaned_text.startswith("```"):
        cleaned_text = cleaned_text[3:]

    if cleaned_text.endswith("```"):
        cleaned_text = cleaned_text[:-3]

    return cleaned_text.strip()


def _extract_raw_message_text(raw_message: Any) -> str:
    if not raw_message:
        return ""

    if getattr(raw_message, "content", None):
        return raw_message.content

    return str(raw_message)


def invoke_llm_with_validation(
        llm: Any,
        system_prompt: str,
        user_input: Message,
        output_schema_class: Type[T],
        max_retries: int = 3,
) -> Tuple[T, dict]:
    """
    Invokes an LLM, validates the JSON against Pydantic, and handles stateful retries.
    """
    from core.utils.config import current_llm_config
    import json
    from pydantic import ValidationError

    provider = current_llm_config.provider
    model = current_llm_config.model
    schema_name = output_schema_class.__name__
    use_native_structured_output = provider in NATIVE_STRUCTURED_OUTPUT_PROVIDERS

    logger.info(
        "Preparing validated LLM invocation. "
        f"Provider: {provider}, "
        f"Model: {model}, "
        f"Schema: {schema_name}, "
        f"Native structured output: {use_native_structured_output}, "
        f"Max retries: {max_retries}"
    )

    current_system_prompt = _build_system_prompt(
        system_prompt,
        output_schema_class,
        use_native_structured_output,
    )

    last_error = ""
    last_response_text = ""
    total_usage = {
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
    }

    structured_llm = None
    if use_native_structured_output:
        logger.debug(f"Binding structured output schema: {schema_name}")
        structured_llm = llm.with_structured_output(
            output_schema_class,
            include_raw=True,
        )

    for attempt in range(max_retries):
        attempt_number = attempt + 1
        logger.info(
            f"Invoking LLM for schema {schema_name} "
            f"(Attempt {attempt_number}/{max_retries})"
        )

        messages = _build_retry_messages(
            current_system_prompt,
            user_input,
            last_error,
            last_response_text,
            attempt_number,
        )

        try:
            prompt_text = "\n".join(message_content for _, message_content in messages)
            approx_prompt_tokens = count_tokens_tiktoken(prompt_text, model)

            logger.info(
                f"Attempt {attempt_number} prompt prepared. "
                f"Messages: {len(messages)}, "
                f"Approx prompt tokens: {approx_prompt_tokens}"
            )

            if use_native_structured_output and structured_llm:
                logger.info(f"Attempt {attempt_number} using native structured output invocation.")

                response = structured_llm.invoke(messages)
                raw_message = response.get("raw")
                parsed_object = response.get("parsed")
                parsing_error = response.get("parsing_error")
                prompt_feedback = response

                last_response_text = _extract_raw_message_text(raw_message)

                logger.info(
                    f"Attempt {attempt_number} received native structured response. "
                    f"Raw response length: {len(last_response_text)} chars, "
                    f"Parsed object present: {parsed_object is not None}, "
                    f"Parsing error present: {parsing_error is not None}"
                )

                if parsing_error:
                    last_error = str(parsing_error)
                    logger.warning(f"Attempt {attempt_number} failed schema validation: {last_error}")

                    approx_completion_tokens = count_tokens_tiktoken(last_response_text, model)
                    _add_token_usage(total_usage, approx_prompt_tokens, approx_completion_tokens)

                elif parsed_object:
                    parsed_json = parsed_object.model_dump_json()
                    approx_completion_tokens = count_tokens_tiktoken(parsed_json, model)
                    _add_token_usage(total_usage, approx_prompt_tokens, approx_completion_tokens)
                    return parsed_object, total_usage

                else:
                    # --- ZERO-LENGTH SILENT FAILURE CHECK (NATIVE) ---
                    finish_reason = "UNKNOWN"
                    if hasattr(raw_message, "response_metadata"):
                        finish_reason = raw_message.response_metadata.get("finish_reason", "UNKNOWN")

                    if len(last_response_text.strip()) == 0:
                        last_error = (
                            f"Silent Failure: LLM returned 0 characters. Finish Reason: '{finish_reason}'. "
                            "Likely causes: 1) Safety filters triggered mid-generation. "
                            "2) Recitation/Copyright filter blocked the output. "
                            "3) The model crashed trying to force the context into the requested schema."
                        )
                    else:
                        last_error = "API returned an empty response or could not parse it into the object."

                    logger.warning(f"Attempt {attempt_number} failed: {last_error}")
                    _add_token_usage(total_usage, prompt_tokens=approx_prompt_tokens)

            else:
                logger.info(f"Attempt {attempt_number} using manual JSON parsing fallback invocation.")

                response = llm.invoke(messages)
                attempt_usage = extract_token_usage(response)

                raw_response_text = getattr(response, "content", str(response))
                last_response_text = raw_response_text

                # --- ZERO-LENGTH SILENT FAILURE CHECK (FALLBACK) ---
                if len(raw_response_text.strip()) == 0:
                    finish_reason = "UNKNOWN"
                    if hasattr(response, "response_metadata"):
                        finish_reason = response.response_metadata.get("finish_reason", "UNKNOWN")

                    last_error = (
                        f"Silent Failure: LLM returned 0 characters. Finish Reason: '{finish_reason}'. "
                        "Likely causes: 1) Safety filters triggered mid-generation. "
                        "2) Recitation/Copyright filter blocked the output. "
                        "3) The model crashed trying to force the context into the requested schema."
                    )
                    logger.warning(f"Attempt {attempt_number} {last_error}")

                    # Add tokens and skip straight to the next retry (bypassing JSON parsing entirely)
                    provider_prompt_tokens = attempt_usage.get("prompt_tokens", approx_prompt_tokens)
                    _add_token_usage(total_usage, provider_prompt_tokens, 0)
                    continue

                logger.info(
                    f"Attempt {attempt_number} received raw LLM response. "
                    f"Raw response length: {len(raw_response_text)} chars."
                )

                cleaned_text = _strip_markdown_json_fence(raw_response_text)

                if attempt_usage.get("total_tokens", 0) == 0:
                    approx_completion_tokens = count_tokens_tiktoken(cleaned_text, model)
                    _add_token_usage(total_usage, approx_prompt_tokens, approx_completion_tokens)
                else:
                    provider_prompt_tokens = attempt_usage.get("prompt_tokens", 0)
                    provider_completion_tokens = attempt_usage.get("completion_tokens", 0)
                    _add_token_usage(total_usage, provider_prompt_tokens, provider_completion_tokens)

                try:
                    json_data = json.loads(cleaned_text)
                    validated_data = output_schema_class.model_validate(json_data)
                    return validated_data, total_usage

                except json.JSONDecodeError as e:
                    last_error = f"Invalid JSON format. Expected a raw JSON object, but got a syntax error: {e}"
                    logger.warning(f"Attempt {attempt_number} failed JSON decoding: {e}")

                except ValidationError as e:
                    last_error = f"Schema validation failed. The JSON structure is incorrect:\n{e}"
                    logger.warning(
                        f"Attempt {attempt_number} failed schema validation: {e.error_count()} errors found.")

        except Exception as e:
            logger.error(f"Unexpected API error during LLM invocation on attempt {attempt_number}: {e}", exc_info=True)
            last_error = f"An unexpected API error occurred: {e}"
            last_response_text = ""

    error_msg = (
        f"Failed to parse response into valid {schema_name} after {max_retries} attempts. "
        f"Last error: {last_error}"
    )
    logger.error(error_msg)
    raise ValueError(error_msg)


def invoke_llm_with_tool(llm: Any, system_prompt: str, user_input: Any, tools: List[Any], max_retries: int = 3) -> \
Tuple[Any, dict]:
    """
    Invokes an LLM equipped with tools, validates the tool calls polymorphically
    (Pydantic or JSON Schema), and handles stateful retries.
    """
    last_error = ""
    total_usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}

    tool_names = [t.get("name") if isinstance(t, dict) else getattr(t, "__name__", str(t)) for t in tools]
    logger.info(f"Preparing LLM invocation with {len(tools)} tools: {tool_names}. Max retries: {max_retries}")

    # Bind the tools to the LLM.
    llm_with_tools = llm.bind_tools(tools)

    for attempt in range(1, max_retries + 1):
        logger.info(f"Invoking LLM (Attempt {attempt}/{max_retries})")

        messages = [
            ("system", system_prompt),
            (user_input.role, user_input.content)
        ]

        # Inject the feedback from the previous failed attempt
        if last_error:
            logger.info(f"Attempt {attempt}: Injecting previous validation error feedback into prompt.")
            messages.append(("human",
                             f"YOUR PREVIOUS TOOL CALL FAILED VALIDATION:\n{last_error}\nPLEASE FIX THE ARGUMENTS TO MATCH THE SCHEMA EXACTLY."))

        try:
            # Invoke the model
            response = llm_with_tools.invoke(messages)

            # --- Token Math ---
            # Assuming extract_token_usage exists in your utils
            try:
                attempt_usage = extract_token_usage(response)
                if attempt_usage.get("total_tokens", 0) > 0:
                    total_usage["prompt_tokens"] += attempt_usage.get("prompt_tokens", 0)
                    total_usage["completion_tokens"] += attempt_usage.get("completion_tokens", 0)
                    total_usage["total_tokens"] += attempt_usage.get("total_tokens", 0)
            except Exception as e:
                logger.warning(f"Attempt {attempt}: Failed to extract token usage: {e}")

            # --- 1. CHECK FOR RAW PARSING ERRORS (LangChain built-in) ---
            if hasattr(response, "invalid_tool_calls") and response.invalid_tool_calls:
                last_error = f"The LLM generated malformed JSON for the tool call: {response.invalid_tool_calls}"
                logger.warning(f"Attempt {attempt} generated malformed tool calls. Retrying...")
                continue

            # --- 2. POLYMORPHIC TOOL VALIDATION ---
            validation_errors = []

            # Safely extract tool_calls whether response is a dict or an object
            tool_calls = response.get("tool_calls", []) if isinstance(response, dict) else getattr(response,
                                                                                                   "tool_calls", [])

            if not tool_calls:
                logger.info(f"Attempt {attempt} succeeded, but the LLM elected NOT to call any tools.")
                return response, total_usage

            logger.info(f"Attempt {attempt}: LLM generated {len(tool_calls)} tool call(s). Validating schemas...")

            for tool_call in tool_calls:
                tool_name = tool_call.get("name")
                tool_args = tool_call.get("args", {})

                matching_tool = None
                is_dict_tool = False

                # 1. Safely locate the matching tool regardless of its type
                for t in tools:
                    if isinstance(t, dict):
                        if t.get("name") == tool_name:
                            matching_tool = t
                            is_dict_tool = True
                            break
                    elif inspect.isclass(t):  # Catches Pydantic models
                        if t.__name__ == tool_name:
                            matching_tool = t
                            is_dict_tool = False
                            break

                # 2. Route to the correct validator
                if matching_tool:
                    if is_dict_tool:
                        # Validate MCP/Dictionary Tools
                        try:
                            schema = matching_tool.get("input_schema", {})
                            jsonschema.validate(instance=tool_args, schema=schema)
                            logger.info(f"Tool '{tool_name}' passed MCP JSON Schema validation.")
                        except JsonSchemaValidationError as e:
                            logger.warning(f"Tool '{tool_name}' failed MCP validation: {e.message}")
                            validation_errors.append(f"Tool '{tool_name}' failed schema validation: {e.message}")
                    else:
                        # Validate Pydantic Class Tools
                        try:
                            # Strict safety guard to prevent 'NoneType object is not callable'
                            if matching_tool is None or not callable(matching_tool):
                                err_msg = f"System Error: Tool '{tool_name}' matched but is not callable."
                                logger.error(f"CRITICAL: {err_msg}")
                                validation_errors.append(err_msg)
                                continue

                            safe_args = tool_args if tool_args is not None else {}
                            matching_tool(**safe_args)
                            logger.info(f"Tool '{tool_name}' passed Pydantic validation.")
                        except PydanticValidationError as e:
                            logger.warning(f"Tool '{tool_name}' failed Pydantic validation ({e.error_count()} errors).")
                            validation_errors.append(f"Tool '{tool_name}' failed Pydantic validation:\n{e}")
                else:
                    logger.warning(f"Attempt {attempt}: LLM hallucinated an unknown tool -> '{tool_name}'")
                    validation_errors.append(f"You hallucinated an unknown tool: '{tool_name}'.")

            # If any tool failed validation, trigger the retry
            if validation_errors:
                last_error = "\n".join(validation_errors)
                logger.warning(f"Attempt {attempt} failed tool validation. Prompting LLM to self-correct.")
                continue

            # --- SUCCESS! ---
            logger.info(f"Success! Model made {len(tool_calls)} valid tool calls on attempt {attempt}.")
            return response, total_usage

        except Exception as e:
            logger.error(f"Unexpected API error during LLM tool invocation on attempt {attempt}: {e}", exc_info=True)
            last_error = f"An unexpected API error occurred: {e}"

    # Complete Failure
    error_msg = f"Failed to successfully invoke LLM with valid tool calls after {max_retries} attempts. Last error: {last_error}"
    logger.error(error_msg)
    raise ValueError(error_msg)

# ==========================================
# 1. HELPER FUNCTIONS
# ==========================================

def _normalize_domain(value: str) -> str:
    """Standardizes domain strings for comparison."""
    return value.strip().lower()


def _match_domain_scope(target_value: str, scope_value: str) -> bool:
    """Safely evaluates exact domain matches and wildcard domains."""
    target_value = _normalize_domain(target_value)
    scope_value = _normalize_domain(scope_value)

    if scope_value == "*":
        return True

    if scope_value.startswith("*."):
        wildcard_root = scope_value[2:]
        # Matches the root domain itself OR any valid subdomain
        return target_value == wildcard_root or target_value.endswith(f".{wildcard_root}")

    return target_value == scope_value


def _parse_endpoint_hostname(endpoint: str) -> str | None:
    """Extracts just the hostname from a full URL, ignoring ports and paths."""
    try:
        parsed = urlparse(endpoint)
        if parsed.hostname:
            return parsed.hostname.lower()
    except Exception:
        pass
    return None


def _extract_ports(data: dict) -> set:
    """Safely extracts network ports into a set for fast comparison."""
    network_context = data.get("network_context") or data.get("network") or {}
    port = network_context.get("port")

    if isinstance(port, list):
        return set(port)
    if port is not None:
        return {port}
    return set()


def _extract_paths(data: dict) -> set:
    """Safely extracts HTTP resources into a set for fast comparison."""
    resource = (data.get("http_context") or {}).get("resource")

    if isinstance(resource, list):
        return set(resource)
    if resource:
        return {resource}
    return set()


def _extract_http_methods(data: dict) -> set:
    """Safely extracts HTTP methods into a normalized uppercase set."""
    method = (data.get("http_context") or {}).get("method")

    if isinstance(method, list):
        return {str(item).upper() for item in method if item}
    if method:
        return {str(method).upper()}
    return set()


def _to_dict(value):
    """
    Convert supported target-like values into dictionaries.

    Supports plain dictionaries and Pydantic-style objects.
    """
    if isinstance(value, dict):
        return value

    if hasattr(value, "model_dump"):
        return value.model_dump()

    return {}


def _context_matches(requested_context, allowed_context):
    """
    Returns True when every field declared in allowed_context matches the
    corresponding field in requested_context.

    If the whitelist does not define a context, it does not restrict that context.
    """
    if not allowed_context:
        return True

    if not isinstance(requested_context, dict):
        return False

    for key, allowed_value in allowed_context.items():
        if requested_context.get(key) != allowed_value:
            return False

    return True


def _target_matches_whitelist_rule(target, whitelist_rule):
    """
    A target is allowed when:
    - the main target value matches
    - the whitelist network_context, if present, matches
    - the whitelist http_context, if present, matches
    """
    target_dict = _to_dict(target)
    rule_dict = _to_dict(whitelist_rule)

    target_value = target_dict.get("value") or target_dict.get("start")
    rule_value = rule_dict.get("value") or rule_dict.get("start")

    if target_value != rule_value:
        return False

    if not _context_matches(
        target_dict.get("network_context"),
        rule_dict.get("network_context"),
    ):
        return False

    if not _context_matches(
        target_dict.get("http_context"),
        rule_dict.get("http_context"),
    ):
        return False

    return True


def validate_target_against_scope(target, scope):
    """
    Validate a target against the scope whitelist.

    Returns:
        tuple[bool, str]
    """
    scope_dict = _to_dict(scope)
    whitelist = scope_dict.get("white_list", [])

    for whitelist_rule in whitelist:
        if _target_matches_whitelist_rule(target, whitelist_rule):
            return True, "Target is permitted by whitelist."

    target_dict = _to_dict(target)
    target_value = target_dict.get("value") or target_dict.get("start") or str(target)

    network_context = target_dict.get("network_context") or {}
    http_context = target_dict.get("http_context") or {}

    port = network_context.get("port", "Unspecified")
    resource = http_context.get("resource", "Unspecified")

    if port == "Unspecified":
        port_text = "Unspecified (Blanket Scan)"
    else:
        port_text = str(port)

    if resource == "Unspecified":
        path_text = "Unspecified (Root)"
    else:
        path_text = str(resource)

    return (
        False,
        f"[REJECTED BY WHITELIST] -> Target: '{target_value}' "
        f"(Type: unknown) | Port(s): {port_text} | Path(s): {path_text}. "
        "Reason: This target, or the specific ports/paths requested, are not permitted by the authorized whitelist rules."
    )


def filter_and_format_targets(profile_payload, scope):
    """
    Validates profile targets against the provided scope.

    Always returns the same shape:
        (
            {"targets": valid_targets},
            is_valid,
            message
        )

    Where:
        - valid_targets contains only targets allowed by the scope.
        - is_valid is True only when every requested target is valid.
        - message contains either a success message or detailed rejection information.
    """
    targets = profile_payload.get("targets", []) if isinstance(profile_payload, dict) else []

    if not targets:
        return {"targets": []}, True, "Targets are valid."

    valid_targets = []
    rejected_details = []

    for target in targets:
        is_valid, reason = validate_target_against_scope(target, scope)

        if is_valid:
            valid_targets.append(target)
            continue

        target_dict = _to_dict(target)
        target_value = target_dict.get("value") or target_dict.get("start") or str(target)

        rejected_details.append(
            f"- Target: {target_value}\n"
            f"  Reason: {reason}"
        )

    if not rejected_details:
        return {"targets": valid_targets}, True, "Targets are valid."

    message = (
        "Your current target list includes one or more items that are not permitted by the current scope.\n\n"
        "The following targets were rejected by the security validator:\n"
        f"{chr(10).join(rejected_details)}\n\n"
        "Please remove these targets, replace them with scope-compliant targets, or update your request to only scan "
        "permitted ports."
    )

    return {"targets": valid_targets}, False, message


async def execute_tool(tool_name: str, tool_args: dict, mcp_clients: List[MCPClient]) -> Any:
    """
    Attempts to call a specific tool via the provided active MCP clients.
    """
    if not tool_name:
        logger.warning("No tool name provided to execute_tool.")
        return "No tool name provided."

    for mcp_client in mcp_clients:
        if mcp_client.is_connected:
            try:
                available_tools = await mcp_client.get_tools()
                # available_tools is a list of Tool objects; check if tool_name exists
                if any(tool.name == tool_name for tool in available_tools):
                    logger.info(f"Executing tool '{tool_name}' via MCP client...")
                    result = await mcp_client.call_tool(tool_name, tool_args)
                    return result
            except Exception as e:
                logger.error(f"Error calling tool '{tool_name}' on MCP client: {e}")

    error_msg = f"Failed to execute tool '{tool_name}': Tool not found or all clients failed."
    logger.warning(error_msg)
    return error_msg
