import asyncio
import json
import logging
from asyncio import Semaphore
from typing import Any, Dict, List, Optional, Tuple

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Alterx is fast, but combinatorial explosions can lock up CPU threads.
CONCURRENT_ALTERX_LIMIT: int = 5
process_semaphore: Semaphore = asyncio.Semaphore(CONCURRENT_ALTERX_LIMIT)


def _response(data: Any = None, error: Optional[str] = None) -> Dict[str, Any]:
    """Standardized response wrapper for all nodes."""
    return {"error": error} if error else {"data": data}


async def _run_recon_tool(command: List[str], timeout: int = 300, input_data: Optional[bytes] = None) -> Tuple[str, str, int]:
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
            return "", f"Generation timed out after {timeout} seconds.", -1

        stdout_text = stdout.decode('utf-8', errors="replace").strip() if stdout else ""
        stderr_text = stderr.decode('utf-8', errors="replace").strip() if stderr else ""

        return stdout_text, stderr_text, process.returncode

    except FileNotFoundError:
        logger.error(f"Tool '{tool_name}' not found.")
        return "", f"'{tool_name}' binary not found. Is it installed and in your PATH?", -1
    except Exception as e:
        logger.error(f"Unexpected error with {tool_name}: {e}")
        return "", f"Unexpected error: {str(e)}", -1


async def alterx_generate(
        targets: List[str],
        enrich: bool = False,
        pattern: str = None,
        payload: str = None,
        limit: int = 100000,
        timeout: int = 300
) -> Dict[str, Any]:
    """
    Advanced Subdomain Permutation Generator using Alterx.
    """
    if not targets:
        return _response(error="No targets provided.")

    # Join targets with newline to feed into stdin
    input_str = "\n".join([t.strip() for t in targets if t.strip()])

    command = ["alterx", "-silent"]

    # Advanced Flags
    if enrich:
        command.append("-enrich")
    if pattern:
        command.extend(["-pattern", pattern])
    if payload:
        command.extend(["-payload", payload])
    if limit and limit > 0:
        command.extend(["-limit", str(limit)])

    async with process_semaphore:
        logger.info(f"Starting Alterx permutation generation for {len(targets)} base targets...")

        stdout_text, stderr_text, returncode = await _run_recon_tool(command, timeout, input_str.encode())

        if returncode == -1 and not stdout_text:
            return _response(error=stderr_text)

        if returncode != 0 and stderr_text:
            return _response(error=f"Alterx error: {stderr_text}")

        if not stdout_text:
            return _response(data=[])

        # Split lines safely
        results = [line.strip() for line in stdout_text.splitlines() if line.strip()]

        logger.info(f"Alterx generated {len(results)} permutations.")
        return _response(data=results)


if __name__ == "__main__":
    import argparse
    import sys

    parser = argparse.ArgumentParser(description="Advanced Asynchronous Alterx Permutator")

    # We allow the user to provide a file of targets, or pipe them via stdin
    parser.add_argument("-l", "--list", type=str, help="File containing base target subdomains")
    parser.add_argument("-en", "--enrich", action="store_true", help="Enable context-aware enrichment")
    parser.add_argument("-p", "--pattern", type=str, help="Custom permutation pattern")
    parser.add_argument("-payload", type=str, help="Custom payloads (e.g., word=words.txt)")
    parser.add_argument("--limit", type=int, default=100000,
                        help="Max results to prevent RAM exhaustion (Default: 100,000)")
    parser.add_argument("--timeout", type=int, default=300, help="Max execution time in seconds")

    args = parser.parse_args()

    # Read targets from file, or fallback to stdin (so it chains nicely in bash)
    target_list = []
    if args.list:
        try:
            with open(args.list, 'r') as f:
                target_list = f.readlines()
        except Exception as e:
            logger.error(f"Failed to read target file: {e}")
            sys.exit(1)
    elif not sys.stdin.isatty():
        target_list = sys.stdin.readlines()
    else:
        logger.error("No targets provided. Provide a file with -l or pipe targets via stdin.")
        sys.exit(1)

    try:
        result = asyncio.run(
            alterx_generate(
                targets=target_list,
                enrich=args.enrich,
                pattern=args.pattern,
                payload=args.payload,
                limit=args.limit,
                timeout=args.timeout
            )
        )
        print(json.dumps(result, indent=2))
    except KeyboardInterrupt:
        logger.info("Generation interrupted by user.")