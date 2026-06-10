import os
import logging
import json
from dataclasses import dataclass, field
from typing import Optional, Dict, Any, List, Tuple, Union
from core.utils.mcp_client import MCPClient

from dotenv import load_dotenv
logger = logging.getLogger(__name__)

# Load environment variables from .env file BEFORE reading any config
load_dotenv()

@dataclass
class LLMConfig:
    """
    Data class to hold the configuration for Language Models.
    Values are automatically loaded from environment variables initially.
    """
    provider: str = os.getenv("LLM_PROVIDER", "openai").lower()
    model: str = os.getenv("LLM_MODEL", os.getenv("VERTEX_MODEL", "gpt-4o-mini"))
    temperature: float = float(os.getenv("LLM_TEMPERATURE", 0.7))
    max_tokens: Optional[int] = int(os.getenv("LLM_MAX_TOKENS", 5000))
    top_p: float = float(os.getenv("LLM_TOP_P", 1.0))
    top_k: Optional[int] = int(os.getenv("LLM_TOP_K", 40)) if os.getenv("LLM_TOP_K") else None
    streaming: bool = os.getenv("LLM_STREAMING", "false").lower() == "true"
    
    # Provider-specific settings
    api_key: Optional[str] = os.getenv("LLM_API_KEY")
    base_url: Optional[str] = os.getenv("LLM_BASE_URL")
    
    # Google Cloud-specific settings
    project: Optional[str] = os.getenv("GOOGLE_CLOUD_PROJECT")
    location: str = os.getenv("GOOGLE_CLOUD_LOCATION", "global")
    
    @classmethod
    def load_from_env(cls) -> 'LLMConfig':
        """
        Creates an LLMConfig instance populated entirely from environment variables.
        """
        config = cls()
        logger.debug(f"Loaded LLM config for provider: {config.provider}")
        return config

    def update_from_dict(self, data: Dict[str, Any]) -> None:
        """
        Dynamically updates the configuration values from a dictionary (e.g., API payload).
        Only updates attributes that already exist on the class.
        """
        for key, value in data.items():
            if hasattr(self, key):
                # Optionally add type casting here if needed, but since Pydantic 
                # usually validates the API payload, 'value' should already be the correct type
                setattr(self, key, value)
                logger.debug(f"Updated LLMConfig.{key} = {value}")
            else:
                logger.warning(f"Attempted to update unknown config attribute: {key}")
                
        logger.info(f"LLM configuration updated. New provider: {self.provider}, model: {self.model}")

# Create a singleton instance that can be imported and used anywhere
current_llm_config = LLMConfig.load_from_env()

@dataclass
class MCPToolConfig:
    server_name: str = "localhost"
    description: Optional[str] = None
    transport_type: str = "stdio"
    enabled: bool = True

    # STDIO Transport
    stdio_command: Optional[str] = None
    stdio_args: List[str] = field(default_factory=list)
    stdio_env: Dict[str, str] = field(default_factory=dict)

    # SSE Transport
    sse_url: Optional[str] = None
    sse_auth_type: Optional[str] = None
    sse_auth_token: Optional[str] = None
    sse_headers: Dict[str, str] = field(default_factory=dict)

    # Resiliency
    timeout: int = 15000
    max_retries: int = 3
    retry_delay: int = 1000
    capabilities_sync: Dict = field(default_factory=dict)

    @classmethod
    def from_dict(cls, name: str, data: dict) -> "MCPToolConfig":
        """Maps a dictionary directly into the Dataclass."""
        return cls(
            server_name=name,
            description=data.get("description"),
            transport_type=data.get("transport_type", "stdio").lower(),
            enabled=data.get("enabled", True),

            stdio_command=data.get("stdio_command"),
            stdio_args=data.get("stdio_args", []),
            stdio_env=data.get("stdio_env", {}),

            sse_url=data.get("sse_url"),
            sse_auth_type=data.get("sse_auth_type"),
            sse_auth_token=data.get("sse_auth_token"),
            sse_headers=data.get("sse_headers", {}),

            timeout=int(data.get("timeout", 15000)),
            max_retries=int(data.get("max_retries", 3)),
            retry_delay=int(data.get("retry_delay", 1000)),
            capabilities_sync=data.get("capabilities_sync", {})
        )

    @classmethod
    def load_all_from_json(cls, filepath: str) -> List["MCPToolConfig"]:
        """Reads the mcp_servers.json file and returns a list of configs."""
        try:
            with open(filepath, 'r') as f:
                config_data = json.load(f)
        except FileNotFoundError:
            logger.error(f"MCP Config file not found at {filepath}")
            return []
        except json.JSONDecodeError:
            logger.error(f"Invalid JSON format in {filepath}")
            return []

        servers_dict = config_data.get("mcpServers", {})
        loaded_servers = []

        # Iterate through the JSON and convert each entry into a Python object
        for server_name, server_data in servers_dict.items():
            if server_data.get("enabled", True):
                config_obj = cls.from_dict(name=server_name, data=server_data)
                loaded_servers.append(config_obj)
            else:
                logger.info(f"Skipping MCP server '{server_name}' (disabled in config).")

        return loaded_servers
    @classmethod
    async def get_all_tools(cls, filepath: str) -> Tuple[List[Dict[str, Any]], List[MCPClient]]:
        """Loads configs from JSON, connects to servers, and aggregates all tools."""
        mcp_configs = cls.load_all_from_json(filepath)
        active_clients = []
        all_tools = []

        for config in mcp_configs:
            client = MCPClient()
            try:
                if config.enabled:
                    if config.transport_type == "stdio":
                        await client.connect_stdio(
                            command=config.stdio_command,
                            args=config.stdio_args,
                            env=config.stdio_env
                        )
                    elif config.transport_type == "sse":
                        await client.connect_sse(url=config.sse_url)

                    if client.is_connected:
                        server_tools = await client.get_tools()
                        # Convert MCP Tool objects to dicts for the LLM
                        for tool in server_tools:
                            all_tools.append({
                                "name": tool.name,
                                "description": tool.description,
                                "input_schema": tool.inputSchema
                            })
                        active_clients.append(client)
                        logger.info(f"Connected and fetched tools from MCP server: {config.server_name}")

            except Exception as e:
                logger.error(f"Failed to initialize MCP server {config.server_name}: {e}")
                # Continue to next server instead of failing entirely
                continue

        return all_tools, active_clients