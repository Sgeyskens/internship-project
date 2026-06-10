import asyncio
import json
import logging
from asyncio import Semaphore
from typing import Any, Dict, List, Optional, Tuple

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Nuclei is extremely heavy on network I/O and RAM.
# Limit parallel scans to prevent crashing the host system.
CONCURRENT_NUCLEI_LIMIT: int = 2
process_semaphore: Semaphore = asyncio.Semaphore(CONCURRENT_NUCLEI_LIMIT)


def _response(data: Any = None, error: Optional[str] = None) -> Dict[str, Any]:
    """Standardized response wrapper for all nodes."""
    return {"error": error} if error else {"data": data}


import os


async def _run_recon_tool(command: List[str], timeout: int = 3600, input_data: Optional[bytes] = None) -> Tuple[
    str, str, int]:
    """Runs a recon tool uniformly, handling timeouts and I/O."""
    tool_name = command[0]

    # Copy the current environment and ensure a writable HOME directory exists.
    # This prevents Go-based tools like Nuclei from trying to write to /.config
    env = os.environ.copy()
    if not env.get("HOME") or env.get("HOME") == "/":
        env["HOME"] = "/tmp"

    try:
        process = await asyncio.create_subprocess_exec(
            *command,
            stdin=asyncio.subprocess.PIPE if input_data else None,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=env  # Pass the modified environment here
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

async def nuclei_scan(
        target: str, severity: str = None, tags: str = None, exclude_tags: str = "fuzz,dos",
        templates: str = None, rate_limit: int = 150, concurrency: int = 25,
        headers: List[str] = None, timeout: int = 3600
) -> Dict[str, Any]:
    """
    Advanced Vulnerability Scanning using Nuclei.
    """
    if not target:
        return _response(error="No target provided.")

    target_clean = target.strip()

    # Base command for JSON Lines output
    command = [
        "nuclei",
        "-target", target_clean,
        "-silent",
        "-jsonl",
    ]

    # Performance and Safety Limits
    if rate_limit: command.extend(["-rl", str(rate_limit)])
    if concurrency: command.extend(["-c", str(concurrency)])

    # Template Filtering
    if severity: command.extend(["-s", severity])
    if tags: command.extend(["-tags", tags])
    if exclude_tags: command.extend(["-etags", exclude_tags])
    if templates: command.extend(["-t", templates])

    # Custom Authentication Headers
    if headers:
        for header in headers:
            command.extend(["-H", header])

    async with process_semaphore:
        logger.info(f"Starting Nuclei vulnerability scan on {target_clean}...")

        stdout_text, stderr_text, returncode = await _run_recon_tool(command, timeout)

        if returncode == -1 and not stdout_text:
            return _response(error=stderr_text)

        if returncode != 0 and stderr_text:
            return _response(error=f"Nuclei error: {stderr_text}")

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

        logger.info(f"Nuclei scan complete. Found {len(results)} potential vulnerabilities/info points.")
        return _response(data=results)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Advanced Asynchronous Nuclei Vulnerability Scanner")
    parser.add_argument("target", help="The target URL or IP (e.g., https://example.com)")
    parser.add_argument("-s", "--severity", type=str, help="Filter by severity (e.g., 'critical,high,medium,low,info')")
    parser.add_argument("-tags", type=str, help="Filter by tags (e.g., 'cve,xss,sqli')")
    parser.add_argument("-etags", "--exclude-tags", type=str, default="fuzz,dos",
                        help="Tags to exclude (default: fuzz,dos)")
    parser.add_argument("-t", "--templates", type=str, help="Specific template or directory to run")
    parser.add_argument("-rl", "--rate-limit", type=int, default=150, help="Maximum requests per second (default: 150)")
    parser.add_argument("-c", "--concurrency", type=int, default=25, help="Templates to run in parallel (default: 25)")
    parser.add_argument("-H", "--header", action="append", help="Custom headers (can be used multiple times)")
    parser.add_argument("--timeout", type=int, default=3600, help="Max execution time in seconds (default: 3600)")

    args = parser.parse_args()

    try:
        result = asyncio.run(
            nuclei_scan(
                target=args.target,
                severity=args.severity,
                tags=args.tags,
                exclude_tags=args.exclude_tags,
                templates=args.templates,
                rate_limit=args.rate_limit,
                concurrency=args.concurrency,
                headers=args.header,
                timeout=args.timeout
            )
        )
        print(json.dumps(result, indent=2))
    except KeyboardInterrupt:
        logger.info("Scan interrupted by user.")