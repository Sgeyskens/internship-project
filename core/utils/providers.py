import logging
from typing import Any

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def create_llm_instance(config_class: Any, mime_type: str = None) -> Any:
    """
    Creates and returns a LangChain LLM instance based on the provided configuration.
    Uses getattr() safely to handle missing attributes on the config object without crashing.
    """
    provider = getattr(config_class, "provider", "").lower()

    # Safe class name extraction
    class_name = config_class.__class__.__name__ if hasattr(config_class, "__class__") else "Unknown"
    logger.debug(f"Creating LLM instance for provider: {provider}, config_class: {class_name}")

    if provider == "vertex-ai":
        try:
            from langchain_google_genai import ChatGoogleGenerativeAI, HarmCategory, HarmBlockThreshold

            project = getattr(config_class, "project", None)
            location = getattr(config_class, "location", "global")
            model = getattr(config_class, "model", "gemini-1.5-flash")
            temperature = getattr(config_class, "temperature", 0.7)
            max_tokens = getattr(config_class, "max_output_tokens", None)
            if not project:
                raise ValueError("GOOGLE_CLOUD_PROJECT environment variable or config not set.")

            if not getattr(config_class, "model", None):
                logger.info("No model specified, using default model 'gemini-1.5-flash'")
            if not getattr(config_class, "location", None):
                logger.info("No location specified, using default location 'global'")

            logger.info(f"Initializing Vertex AI LLM (model: {model}, project: {project}, location: {location})")

            # Inside your create_llm_instance function:
            safety_settings = {
                HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT: HarmBlockThreshold.BLOCK_NONE,
                HarmCategory.HARM_CATEGORY_HATE_SPEECH: HarmBlockThreshold.BLOCK_NONE,
                HarmCategory.HARM_CATEGORY_HARASSMENT: HarmBlockThreshold.BLOCK_NONE,
                HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT: HarmBlockThreshold.BLOCK_NONE,
            }

            llm = ChatGoogleGenerativeAI(
                project=project,
                location=location,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
                # Additional useful parameters
                top_p=getattr(config_class, "top_p", None),
                top_k=getattr(config_class, "top_k", None),
                streaming=getattr(config_class, "streaming", False),
                safety_settings=safety_settings,
            )

            return llm

        except ImportError:
            logger.error(
                "langchain-google-genai is not installed. Please install it with 'pip install langchain-google-genai'")
            raise
        except Exception as e:
            logger.error(f"Error initializing Vertex AI LLM: {e}")
            raise

    elif provider == "gemini":
        try:
            from langchain_google_genai import ChatGoogleGenerativeAI

            api_key = getattr(config_class, "api_key", None)
            model = getattr(config_class, "model", "gemini-1.5-flash")
            temperature = getattr(config_class, "temperature", 0.7)
            max_tokens = getattr(config_class, "max_output_tokens", None)

            if not api_key:
                logger.error("GOOGLE_API_KEY environment variable or config not set.")
                raise ValueError("GOOGLE_API_KEY is missing.")

            if not getattr(config_class, "model", None):
                logger.info("No model specified, using default model 'gemini-1.5-flash'")

            logger.info(f"Initializing Gemini LLM (model: {model})")

            llm = ChatGoogleGenerativeAI(
                api_key=api_key,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
                # Additional useful parameters
                top_p=getattr(config_class, "top_p", None),
                top_k=getattr(config_class, "top_k", None),
                streaming=getattr(config_class, "streaming", False)
            )

            return llm

        except ImportError:
            logger.error(
                "langchain-google-genai is not installed. Please install it with 'pip install langchain-google-genai'")
            raise
        except Exception as e:
            logger.error(f"Error initializing Gemini LLM: {e}")
            raise

    elif provider == "openai":
        try:
            from langchain_openai import ChatOpenAI

            api_key = getattr(config_class, "api_key", None)
            model = getattr(config_class, "model", "gpt-4o-mini")  # Updated default to modern cheaper model
            temperature = getattr(config_class, "temperature", 0.7)
            max_tokens = getattr(config_class, "max_tokens", None)

            if not api_key:
                logger.error("OPENAI_API_KEY environment variable or config not set.")
                raise ValueError("OPENAI_API_KEY is missing.")

            if not getattr(config_class, "model", None):
                logger.warning("No model specified, using default model 'gpt-4o-mini'")

            logger.info(f"Initializing OpenAI LLM (model: {model})")

            llm = ChatOpenAI(
                api_key=api_key,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
                # Additional useful parameters
                model_kwargs={
                    "top_p": getattr(config_class, "top_p", 1.0),
                    "frequency_penalty": getattr(config_class, "frequency_penalty", 0.0),
                    "presence_penalty": getattr(config_class, "presence_penalty", 0.0),
                },
                streaming=getattr(config_class, "streaming", False)
            )
            return llm

        except ImportError:
            logger.error("langchain-openai is not installed. Please install it with 'pip install langchain-openai'")
            raise
        except Exception as e:
            logger.error(f"Error initializing OpenAI LLM: {e}")
            raise

    elif provider == "custom":
        try:
            from langchain_openai import ChatOpenAI

            api_key = getattr(config_class, "api_key", "dummy-key")  # Some local servers need any string
            model = getattr(config_class, "model", "custom-model")
            temperature = getattr(config_class, "temperature", 0.7)
            max_tokens = getattr(config_class, "max_tokens", None)
            base_url = getattr(config_class, "base_url", None)

            if not base_url:
                logger.error("base_url config not set for custom provider.")
                raise ValueError("base_url is required for custom OpenAI-compatible providers.")

            if not getattr(config_class, "model", None):
                logger.info(f"No model specified, using default model '{model}'")

            logger.info(f"Initializing Custom/Local OpenAI-compatible LLM (model: {model}, base_url: {base_url})")

            llm = ChatOpenAI(
                api_key=api_key,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
                base_url=base_url,
                # Useful for Ollama / vLLM etc.
                streaming=getattr(config_class, "streaming", False),
                model_kwargs={
                    "top_p": getattr(config_class, "top_p", 1.0),
                }
            )
            return llm

        except ImportError:
            logger.error("langchain-openai is not installed. Please install it with 'pip install langchain-openai'")
            raise
        except Exception as e:
            logger.error(f"Error initializing Custom LLM: {e}")
            raise

    else:
        error_msg = f"Unknown or unsupported provider: '{provider}'"
        logger.error(error_msg)
        raise ValueError(error_msg)
