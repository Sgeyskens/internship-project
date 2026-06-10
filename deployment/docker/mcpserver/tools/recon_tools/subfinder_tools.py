import asyncio
import json
import logging
from asyncio import Semaphore
from typing import Any, Dict, Optional, Tuple, List

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Subfinder is lightweight on CPU but heavy on network/API limits.
CONCURRENT_SUBFINDER_LIMIT: int = 5
process_semaphore: Semaphore = asyncio.Semaphore(CONCURRENT_SUBFINDER_LIMIT)


def _response(data: Any = None, error: Optional[str] = None) -> Dict[str, Any]:
    """Standardized response wrapper for all nodes."""
    return {"error": error} if error else {"data": data}


async def _run_recon_tool(command: List[str], timeout: int = 600, input_data: Optional[bytes] = None) -> Tuple[str, str, int]:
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
            return "", f"Scan timed out after {timeout} seconds.", -1

        stdout_text = stdout.decode('utf-8', errors="replace").strip() if stdout else ""
        stderr_text = stderr.decode('utf-8', errors="replace").strip() if stderr else ""

        return stdout_text, stderr_text, process.returncode

    except FileNotFoundError:
        logger.error(f"Tool '{tool_name}' not found.")
        return "", f"'{tool_name}' binary not found. Is it in your PATH?", -1
    except Exception as e:
        logger.error(f"Unexpected error with {tool_name}: {e}")
        return "", f"Unexpected error: {str(e)}", -1


async def subfinder_scan(
        target: str, threads: int = 10, rate_limit: int = None,
        all_sources: bool = False, recursive: bool = False, no_wildcards: bool = True,
        timeout: int = 600
) -> Dict[str, Any]:
    """
    Advanced Passive Subdomain Discovery using Subfinder.
    """
    if not target:
        return _response(error="No target provided.")

    target_clean = target.strip()

    command = [
        "subfinder",
        "-d", target_clean,
        "-silent",
        "-json",  # JSON output for clean parsing
    ]

    # Performance Flags
    if threads: command.extend(["-t", str(threads)])
    if rate_limit: command.extend(["-rl", str(rate_limit)])

    # Advanced Discovery Flags
    if all_sources: command.append("-all")
    if recursive: command.append("-recursive")
    if no_wildcards: command.append("-nW")

    async with process_semaphore:
        logger.info(f"Starting Subfinder scan on {target_clean}...")

        stdout_text, stderr_text, returncode = await _run_recon_tool(command, timeout)

        if returncode == -1 and not stdout_text:
            return _response(error=stderr_text)

        # Subfinder sometimes writes warnings to stderr but still succeeds.
        # We only error out if return code is non-zero AND we got no stdout data.
        if returncode != 0 and not stdout_text:
            return _response(error=f"Subfinder error: {stderr_text}")

        if not stdout_text:
            return _response(data=[])

        # Parse JSON results
        results = []
        for line in stdout_text.splitlines():
            line = line.strip()
            if line:
                try:
                    results.append(json.loads(line))
                except json.JSONDecodeError:
                    continue

        logger.info(f"Subfinder discovered {len(results)} subdomains for {target_clean}.")
        return _response(data=results)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Advanced Asynchronous Subfinder Scanner")
    parser.add_argument("target", help="The domain to scan (e.g., example.com)")
    parser.add_argument("-t", "--threads", type=int, default=10, help="Number of concurrent threads")
    parser.add_argument("-rl", "--rate-limit", type=int, help="Maximum requests per second")
    parser.add_argument("-all", "--all-sources", action="store_true",
                        help="Use all sources (slower but more comprehensive)")
    parser.add_argument("-r", "--recursive", action="store_true", help="Use recursive subdomain finding")
    parser.add_argument("--allow-wildcards", action="store_true", help="Do NOT filter out wildcard subdomains")
    parser.add_argument("--timeout", type=int, default=600, help="Max execution time in seconds (default: 600)")

    args = parser.parse_args()

    try:
        result = asyncio.run(
            subfinder_scan(
                target=args.target,
                threads=args.threads,
                rate_limit=args.rate_limit,
                all_sources=args.all_sources,
                recursive=args.recursive,
                no_wildcards=not args.allow_wildcards,  # Invert logic to match the function
                timeout=args.timeout
            )
        )
        print(json.dumps(result, indent=2))
    except KeyboardInterrupt:
        logger.info("Scan interrupted by user.")