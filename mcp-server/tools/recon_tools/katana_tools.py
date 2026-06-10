import asyncio
import json
import logging
from asyncio import Semaphore
from typing import Any, Dict, List, Optional, Tuple

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Web crawling is CPU and Memory intensive, especially in headless mode.
CONCURRENT_KATANA_LIMIT: int = 3
process_semaphore: Semaphore = asyncio.Semaphore(CONCURRENT_KATANA_LIMIT)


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
            return "", f"Crawl timed out after {timeout} seconds.", -1

        stdout_text = stdout.decode('utf-8', errors="replace").strip() if stdout else ""
        stderr_text = stderr.decode('utf-8', errors="replace").strip() if stderr else ""

        return stdout_text, stderr_text, process.returncode

    except FileNotFoundError:
        logger.error(f"Tool '{tool_name}' not found.")
        return "", f"'{tool_name}' binary not found. Is it in your PATH?", -1
    except Exception as e:
        logger.error(f"Unexpected error with {tool_name}: {e}")
        return "", f"Unexpected error: {str(e)}", -1


async def katana_crawl(
        target: str, depth: int = 2, concurrent: int = 10, rate_limit: int = None,
        headless: bool = False, js_crawl: bool = True, filter_extensions: str = "jpg,jpeg,png,gif,pdf,svg,mp4,zip",
        timeout: int = 600
) -> Dict[str, Any]:
    """
    Advanced Web Spidering using Katana.
    """
    if not target:
        return _response(error="No target provided.")

    target_clean = target.strip()

    # Ensure the target has a scheme (Katana prefers it)
    if not target_clean.startswith("http"):
        target_clean = f"https://{target_clean}"

    command = [
        "katana",
        "-u", target_clean,
        "-silent",
        "-json",
        "-d", str(depth),
        "-c", str(concurrent),
    ]

    # Advanced Flags
    if headless: command.append("-hl")
    if js_crawl: command.append("-jc")
    if rate_limit: command.extend(["-rl", str(rate_limit)])
    if filter_extensions: command.extend(["-ef", filter_extensions])

    async with process_semaphore:
        mode = "Headless" if headless else "Standard"
        logger.info(f"Starting {mode} Katana crawl on {target_clean} (Depth: {depth})...")

        stdout_text, stderr_text, returncode = await _run_recon_tool(command, timeout)

        if returncode == -1 and not stdout_text:
            return _response(error=stderr_text)

        # Handle Chrome/Chromium missing errors for Headless mode
        if returncode != 0 and stderr_text:
            if "executable file not found" in stderr_text.lower():
                return _response(error="Headless mode failed: Chrome/Chromium is not installed on this system.")
            return _response(error=f"Katana error: {stderr_text}")

        if not stdout_text: return _response(data=[])

        results = []
        for line in stdout_text.splitlines():
            line = line.strip()
            if line:
                try:
                    results.append(json.loads(line))
                except json.JSONDecodeError:
                    continue

        logger.info(f"Katana discovered {len(results)} endpoints.")
        return _response(data=results)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Advanced Asynchronous Katana Web Crawler")
    parser.add_argument("target", help="The target URL to crawl (e.g., https://example.com)")
    parser.add_argument("-d", "--depth", type=int, default=2, help="Maximum depth to crawl (default: 2)")
    parser.add_argument("-c", "--concurrent", type=int, default=10, help="Concurrent requests per domain")
    parser.add_argument("-rl", "--rate-limit", type=int, help="Maximum requests per second")
    parser.add_argument("-hl", "--headless", action="store_true", help="Enable headless browser for JS rendering")
    parser.add_argument("--no-js", action="store_true", help="Disable parsing JS files for endpoints")
    parser.add_argument("-ef", "--exclude-ext", type=str, default="jpg,jpeg,png,gif,pdf,svg,mp4,zip",
                        help="Extensions to skip")
    parser.add_argument("--timeout", type=int, default=600, help="Max execution time in seconds (default: 600)")

    args = parser.parse_args()

    try:
        result = asyncio.run(
            katana_crawl(
                target=args.target,
                depth=args.depth,
                concurrent=args.concurrent,
                rate_limit=args.rate_limit,
                headless=args.headless,
                js_crawl=not args.no_js,  # Invert the disable flag
                filter_extensions=args.exclude_ext,
                timeout=args.timeout
            )
        )
        print(json.dumps(result, indent=2))
    except KeyboardInterrupt:
        logger.info("Crawl interrupted by user.")