import asyncio
import json
import logging
import sys
from asyncio import Semaphore
from typing import Any, Dict, List, Optional, Union, Tuple

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Limit concurrent httpx processes to protect network interfaces
CONCURRENT_HTTPX_LIMIT: int = 5
process_semaphore: Semaphore = asyncio.Semaphore(CONCURRENT_HTTPX_LIMIT)


def _response(data: Any = None, error: Optional[str] = None) -> Dict[str, Any]:
    """
    Standardized response wrapper.
    MUST return a Dict so it integrates with the rest of the async pipeline!
    """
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
            return "", f"Probe timed out after {timeout} seconds.", -1

        stdout_text = stdout.decode('utf-8', errors="replace").strip() if stdout else ""
        stderr_text = stderr.decode('utf-8', errors="replace").strip() if stderr else ""

        return stdout_text, stderr_text, process.returncode

    except FileNotFoundError:
        logger.error(f"Tool '{tool_name}' not found.")
        return "", f"'{tool_name}' binary not found. Is it in your PATH?", -1
    except Exception as e:
        logger.error(f"Unexpected error with {tool_name}: {e}")
        return "", f"Unexpected error: {str(e)}", -1


async def httpx_probe(
        targets: Union[str, List[str]], ports: str = None, threads: int = 50,
        rate_limit: int = 150, tech_detect: bool = True, timeout: int = 600
) -> Dict[str, Any]:
    """
    Advanced HTTP Probing using httpx.
    """
    if not targets:
        return _response(error="No targets provided.")

    # Normalize targets into a newline-separated string for stdin
    if isinstance(targets, str):
        input_str = targets.strip()
    else:
        input_str = "\n".join([t.strip() for t in targets if t.strip()])

    if not input_str:
        return _response(error="Target list is empty.")

    # Base command with advanced data extraction flags
    command = [
        "pd-httpx",
        "-silent",
        "-json",  # Clean JSON output
        "-title",  # Extract page title
        "-status-code",  # HTTP Status (200, 403, etc.)
        "-content-length",  # Crucial for detecting anomalies
        "-content-type",  # Identifies JSON APIs vs HTML
        "-cname",  # Great for finding subdomain takeovers
        "-ip",  # Resolves the IP behind the domain
        "-follow-redirects",  # Follow 301/302 redirects
    ]

    if tech_detect: command.append("-tech-detect")
    if ports: command.extend(["-p", ports])
    if threads: command.extend(["-t", str(threads)])
    if rate_limit: command.extend(["-rl", str(rate_limit)])

    async with process_semaphore:
        target_count = len(input_str.split('\n'))
        logger.info(f"Starting httpx probe on {target_count} target(s)...")

        stdout_text, stderr_text, returncode = await _run_recon_tool(command, timeout, input_str.encode())

        if returncode == -1 and not stdout_text:
            return _response(error=stderr_text)

        if returncode != 0 and stderr_text:
            return _response(error=f"Httpx error: {stderr_text}")

        if not stdout_text:
            return _response(data=[])

        # Parse JSONL (JSON Lines) safely
        results = []
        for line in stdout_text.splitlines():
            line = line.strip()
            if line:
                try:
                    results.append(json.loads(line))
                except json.JSONDecodeError:
                    continue

        logger.info(f"Httpx found {len(results)} live web servers.")
        return _response(data=results)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Advanced Asynchronous Httpx Prober")
    parser.add_argument("-u", "--url", type=str, help="Single target URL or Domain")
    parser.add_argument("-l", "--list", type=str, help="File containing a list of subdomains")
    parser.add_argument("-p", "--ports", type=str, help="Custom ports to scan (e.g., '80,443,8080')")
    parser.add_argument("-t", "--threads", type=int, default=50, help="Concurrent threads (default: 50)")
    parser.add_argument("-rl", "--rate-limit", type=int, default=150, help="Max requests per second (default: 150)")
    parser.add_argument("--no-tech", action="store_true", help="Disable Wappalyzer technology detection")
    parser.add_argument("--timeout", type=int, default=600, help="Max execution time in seconds (default: 600)")

    args = parser.parse_args()

    # Smart Input Handling: File, Single URL, or Stdin Piping
    target_list = []
    if args.list:
        try:
            with open(args.list, 'r') as f:
                target_list = f.readlines()
        except Exception as e:
            logger.error(f"Failed to read target file: {e}")
            sys.exit(1)
    elif args.url:
        target_list = [args.url]
    elif not sys.stdin.isatty():
        target_list = sys.stdin.readlines()
    else:
        logger.error("No targets provided. Use -u, -l, or pipe targets via stdin.")
        sys.exit(1)

    try:
        # Run the async loop
        result = asyncio.run(
            httpx_probe(
                targets=target_list,
                ports=args.ports,
                threads=args.threads,
                rate_limit=args.rate_limit,
                tech_detect=not args.no_tech,
                timeout=args.timeout
            )
        )

        # Finally, dump the dictionary to JSON format for the terminal output
        print(json.dumps(result, indent=2))
    except KeyboardInterrupt:
        logger.info("Probe interrupted by user.")