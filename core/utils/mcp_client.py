import logging
import asyncio
from typing import Dict, Any, List, Optional
from contextlib import AsyncExitStack

from mcp import ClientSession
from mcp.client.stdio import stdio_client, StdioServerParameters
from mcp.client.sse import sse_client
import mcp.types as types

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class MCPClient:
    def __init__(self):
        self.session: Optional[ClientSession] = None
        self.is_connected = False
        # AsyncExitStack manages the dynamic lifecycles of context managers
        self.exit_stack = AsyncExitStack()

    async def connect_stdio(self, command: str, args: List[str] = None, env: Dict[str, str] = None):
        """Connects to an MCP server using stdio (running a local process)."""
        if args is None:
            args = []

        logger.info(f"Connecting to MCP via stdio: {command} {' '.join(args)}")

        params_kwargs = {"command": command, "args": args}
        if env is not None:
            params_kwargs["env"] = env

        server_params = StdioServerParameters(**params_kwargs)

        try:
            # Use the exit stack to enter the context safely
            cm = stdio_client(server_params)
            read_stream, write_stream = await self.exit_stack.enter_async_context(cm)

            await self._init_session(read_stream, write_stream)
            logger.info("Successfully connected to MCP Server via stdio.")

        except Exception as e:
            logger.error(f"Failed to connect to MCP stdio server: {e}")
            raise

    async def connect_sse(self, url: str):
        """Connects to a remote MCP server via Server-Sent Events (HTTP)."""
        logger.info(f"Connecting to MCP via SSE: {url}")

        try:
            # Use the exit stack to enter the context safely
            cm = sse_client(url)
            read_stream, write_stream = await self.exit_stack.enter_async_context(cm)

            await self._init_session(read_stream, write_stream)
            logger.info("Successfully connected to MCP Server via SSE.")

        except Exception as e:
            logger.error(f"Failed to connect to MCP SSE server at {url}: {e}")
            raise

    async def _init_session(self, read_stream, write_stream):
        """Internal helper to initialize the MCP ClientSession over established streams."""
        # Wrap the ClientSession in the exit stack so its background tasks are managed
        self.session = await self.exit_stack.enter_async_context(
            ClientSession(read_stream, write_stream)
        )

        # Now we can safely initialize
        await self.session.initialize()
        self.is_connected = True

    async def disconnect(self):
        """Cleanly disconnects the MCP session and shuts down the streams/process."""
        logger.info("Closing MCP session and cleaning up streams...")

        self.is_connected = False
        self.session = None

        # This single command safely unrolls and exits every context manager
        # (stdio/sse client AND the ClientSession) in the correct order, without task crashes.
        await self.exit_stack.aclose()

        logger.info("MCP Client disconnected.")

    async def get_tools(self) -> List[types.Tool]:
        """Returns a list of tools available on the connected MCP server."""
        if not self.session:
            raise RuntimeError("Not connected to an MCP server.")

        logger.info("Requesting available tools from MCP server...")
        try:
            result = await self.session.list_tools()
            tools_list = result.tools
            tool_names = [tool.name for tool in tools_list]
            logger.info(f"Successfully retrieved {len(tools_list)} tools from MCP server: {tool_names}")

            return tools_list
        except Exception as e:
            logger.error(f"Failed to retrieve tools from MCP server: {e}", exc_info=True)
            raise

    async def call_tool(self, name: str, arguments: Dict[str, Any]) -> types.CallToolResult:
        """Executes a specific tool on the MCP server."""
        if not self.session:
            raise RuntimeError("Not connected to an MCP server.")

        logger.info(f"Calling MCP Tool: {name}")
        return await self.session.call_tool(name, arguments)