import asyncio
import json
import logging
from asyncio import Semaphore
from typing import Any, Dict, Optional, Tuple, List

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

CONCURRENT_NAABU_LIMIT: int = 5
process_semaphore: Semaphore = asyncio.Semaphore(CONCURRENT_NAABU_LIMIT)


def _response(data: Any = None, error: Optional[str] = None) -> Dict[str, Any]:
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
        return "", f"'{tool_name}' binary not found.", -1
    except Exception as e:
        logger.error(f"Unexpected error with {tool_name}: {e}")
        return "", f"Unexpected error: {str(e)}", -1


async def naabu_scan(
        target: str, ports: str = None, rate_limit: int = 1000,
        scan_type: str = "s", passive: bool = False, exclude_ports: str = None,
        retries: int = 1, timeout: int = 600
) -> Dict[str, Any]:
    """
    Advanced Naabu Port Scanner.
    """
    if not target:
        return _response(error="No target provided.")

    target_clean = target.strip()
    command = ["naabu", "-host", target_clean, "-silent", "-json"]

    if passive:
        # Passive mode ignores port definitions and active scanning flags
        command.append("-passive")
    else:
        # Active Scanning Flags
        command.extend(["-s", scan_type])
        command.extend(["-retries", str(retries)])

        if ports:
            command.extend(["-p", ports])
        else:
            command.extend(["-top-ports", "100"])

        if rate_limit: command.extend(["-rate", str(rate_limit)])
        if exclude_ports: command.extend(["-exclude-ports", exclude_ports])

    async with process_semaphore:
        scan_mode = "Passive API" if passive else f"Active ({'SYN' if scan_type == 's' else 'Connect'})"
        logger.info(f"Starting Naabu {scan_mode} scan on {target_clean}...")

        stdout_text, stderr_text, returncode = await _run_recon_tool(command, timeout)

        if returncode == -1 and not stdout_text:
            return _response(error=stderr_text)

        if returncode != 0 and stderr_text:
            if "libpcap" in stderr_text.lower() or "root" in stderr_text.lower():
                return _response(
                    error="Naabu SYN scanning requires root/sudo. Use '-s c' for connect scan instead.")
            return _response(error=f"Naabu error: {stderr_text}")

        if not stdout_text: return _response(data=[])

        results = []
        for line in stdout_text.splitlines():
            line = line.strip()
            if line:
                try:
                    results.append(json.loads(line))
                except json.JSONDecodeError:
                    continue

        return _response(data=results)


if __name__ == "__main__":
    import argparse, json

    parser = argparse.ArgumentParser(description="Advanced Asynchronous Naabu Scanner")
    parser.add_argument("target", help="Target IP or domain")
    parser.add_argument("-p", "--ports", type=str, help="Ports to scan (e.g., '80,443', '1-65535')")
    parser.add_argument("-r", "--rate", type=int, default=1000, help="Packets per second rate limit")
    parser.add_argument("-s", "--scan-type", type=str, choices=['s', 'c'], default='s',
                        help="'s' for SYN, 'c' for Connect")
    parser.add_argument("--passive", action="store_true", help="Perform passive port discovery (No active packets)")
    parser.add_argument("-ep", "--exclude-ports", type=str, help="Ports to exclude")
    parser.add_argument("--retries", type=int, default=1, help="Number of connection retries")

    args = parser.parse_args()

    result = asyncio.run(naabu_scan(
        target=args.target, ports=args.ports, rate_limit=args.rate,
        scan_type=args.scan_type, passive=args.passive,
        exclude_ports=args.exclude_ports, retries=args.retries
    ))
    print(json.dumps(result, indent=2))