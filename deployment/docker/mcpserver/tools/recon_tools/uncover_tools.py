import asyncio
import json
import logging
from asyncio import Semaphore
from typing import Any, Dict, Optional, Tuple, List

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Uncover hits 3rd-party APIs (Shodan, Censys, FOFA).
# Limit concurrency to strictly protect your API keys from rate-limit bans.
CONCURRENT_UNCOVER_LIMIT: int = 3
process_semaphore: Semaphore = asyncio.Semaphore(CONCURRENT_UNCOVER_LIMIT)


def _response(data: Any = None, error: Optional[str] = None) -> Dict[str, Any]:
    """Standardized response wrapper for all nodes."""
    return {"error": error} if error else {"data": data}


async def _run_recon_tool(command: List[str], timeout: int = 120, input_data: Optional[bytes] = None) -> Tuple[str, str, int]:
    """Runs a recon tool uniformly, handling timeouts and I/O."""
    tool_name = command[0]
    
    try:
        process = await asyncio.create_subprocess_exec(
            *command,
            stdin=asyncio.subprocess.PIPE if input_data else None,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )

        try:
            stdout, stderr = await asyncio.wait_for(
                process.communicate(input=input_data), 
                timeout=timeout
            )
        except asyncio.TimeoutError:
            process.kill()
            logger.error(f"Tool '{tool_name}' timed out after {timeout}s")
            return "", f"API request timed out after {timeout} seconds.", -1

        stdout_text = stdout.decode('utf-8', errors="replace").strip() if stdout else ""
        stderr_text = stderr.decode('utf-8', errors="replace").strip() if stderr else ""

        return stdout_text, stderr_text, process.returncode

    except FileNotFoundError:
        logger.error(f"Tool '{tool_name}' not found.")
        return "", f"'{tool_name}' binary not found. Is it in your PATH?", -1
    except Exception as e:
        logger.error(f"Unexpected error with {tool_name}: {e}")
        return "", f"Unexpected error: {str(e)}", -1


async def uncover_search(
        query: str, engines: str = "shodan,censys", limit: int = 100,
        retries: int = 2, rate_limit: int = None, timeout: int = 120
) -> Dict[str, Any]:
    """
    Advanced Exposed Asset Search using Uncover.
    """
    if not query:
        return _response(error="No query provided.")

    target_query = query.strip()

    command = [
        "uncover",
        "-q", target_query,
        "-e", engines,
        "-limit", str(limit),
        "-retries", str(retries),
        "-silent",
        "-json",  # Enforce JSON output for clean parsing
    ]

    if rate_limit:
        command.extend(["-rl", str(rate_limit)])

    async with process_semaphore:
        logger.info(f"Starting Uncover search on [{engines}] for query: '{target_query}'...")

        stdout_text, stderr_text, returncode = await _run_recon_tool(command, timeout)

        if returncode == -1 and not stdout_text:
            return _response(error=stderr_text)

        if returncode != 0 and stderr_text:
            # Catch specific API Key errors for better debugging
            if "no api key" in stderr_text.lower() or "unauthorized" in stderr_text.lower():
                return _response(error="API Key Error: Please check your ~/.config/uncover/provider-config.yaml")
            return _response(error=f"Uncover error: {stderr_text}")

        if not stdout_text:
            return _response(data=[])

        # Parse JSON results safely
        results = []
        for line in stdout_text.splitlines():
            line = line.strip()
            if line:
                try:
                    results.append(json.loads(line))
                except json.JSONDecodeError:
                    continue

        logger.info(f"Uncover found {len(results)} assets.")
        return _response(data=results)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Advanced Asynchronous Uncover OSINT Search")
    parser.add_argument("query", help="The search query (e.g., 'title:\"dashboard\"')")
    parser.add_argument("-e", "--engines", type=str, default="shodan,censys",
                        help="Comma-separated engines (e.g., shodan,fofa,censys,hunter)")
    parser.add_argument("-l", "--limit", type=int, default=100, help="Maximum results to return (default: 100)")
    parser.add_argument("--retries", type=int, default=2, help="Number of API retries on failure")
    parser.add_argument("-rl", "--rate-limit", type=int, help="Maximum API requests per minute")
    parser.add_argument("--timeout", type=int, default=120, help="Max execution time in seconds (default: 120)")

    args = parser.parse_args()

    try:
        result = asyncio.run(
            uncover_search(
                query=args.query,
                engines=args.engines,
                limit=args.limit,
                retries=args.retries,
                rate_limit=args.rate_limit,
                timeout=args.timeout
            )
        )
        print(json.dumps(result, indent=2))
    except KeyboardInterrupt:
        logger.info("Search interrupted by user.")