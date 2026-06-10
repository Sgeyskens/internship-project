import asyncio
import json
import logging
from asyncio import Semaphore

import aiodns
from typing import Any, Dict, Optional, List, Iterable, Tuple, Set

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Constants
DEFAULT_RATE_LIMIT:int = 50
MAX_RATE_LIMIT:int = 600
DEFAULT_THREADS:int = 10
MAX_THREADS:int  = 200
CONCURRENT_SUBPROCESS_LIMIT:int = 7  # Don't overwhelm the CPU/IO
CONCURRENT_DNS_LIMIT: int = 500       # Limit simultaneous DNS queries

# Semaphores for resource management
process_semaphore: Semaphore = asyncio.Semaphore(CONCURRENT_SUBPROCESS_LIMIT)
dns_semaphore: Semaphore = asyncio.Semaphore(CONCURRENT_DNS_LIMIT)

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


async def _run_recon_tool_wrapper(command: List[str], timeout: int = 300) -> Set[str]:
    """Wrapper to maintain compatibility with existing amass/recon flows returning Set[str]"""
    tool_name = command[0]
    async with process_semaphore:
        logger.info(f"Running: {tool_name}")
        stdout_text, stderr_text, returncode = await _run_recon_tool(command, timeout)
        
        if returncode != 0:
            return set()
            
        if not stdout_text:
            return set()
            
        return {line.strip() for line in stdout_text.split('\n') if line.strip()}


async def _run_amass_pipeline(target: str) -> Set[str]:
    """Sequential Amass execution."""
    # enum can be slow, so we provide a longer timeout
    check_command = ["amass", "db", "-names", "-d", target]
    existing_data = await _run_recon_tool_wrapper(check_command)
    if not existing_data:
        await _run_recon_tool_wrapper(["amass", "enum", "-d", target, "-silent", "-nocolor"], timeout=600)
    return await _run_recon_tool_wrapper(["amass", "subs", "-names", "-d", target, "-nocolor"])


async def verify_domains(domains: Iterable[str], resolver: aiodns.DNSResolver) -> List[Dict[str, Any]]:
    """Resolves domains and returns a list of dictionaries with fqdn and resolver status."""

    async def _check_single_domain(domain: str) -> Dict[str, Any]:
        async with dns_semaphore:
            try:
                response = await resolver.query_dns(domain, 'A')

                # WILDCARD FILTER: Robust extraction
                resolved_ips = set()
                if hasattr(response, 'host'):
                    resolved_ips.add(response.host)
                elif hasattr(response, 'addresses'):
                    resolved_ips.update(response.addresses)
                elif hasattr(response, '__iter__'):
                    for record in response:
                        resolved_ips.add(getattr(record, 'host', str(record)))

                return {"fqdn": domain, "resolver": True}

            except aiodns.error.DNSError as e:
                code = e.args[0]
                if code == 1:
                    return {"fqdn": domain, "resolver": True}
                elif code == 4:
                    return {"fqdn": domain, "resolver": False}
                return {"fqdn": domain, "resolver": False}
            except Exception:
                return {"fqdn": domain, "resolver": False}

    # Gather all the tasks
    tasks = [_check_single_domain(d) for d in domains]
    results = await asyncio.gather(*tasks)

    # Return the list of dictionaries directly
    return list(results)


async def passive_domain_enumeration(target: str) -> Dict[str, Any]:
    if not target:
        return _response(error="No target provided.")

    # Define tools in a structured map
    tools = {
        "subfinder": ["subfinder", "-d", target, "-silent"],
        "github": ["github-subdomains", "-d", target, "-raw"],
        "assetfinder": ["assetfinder", "--subs-only", target],
        "chaos": ["chaos", "-d", target, "-silent"],
        "findomain": ["findomain", "-t", target, "-q"],
    }

    logger.info(f"Starting passive enumeration for {target}...")
    resolver = aiodns.DNSResolver(nameservers=['1.1.1.1', '8.8.8.8', '1.0.0.1', '8.8.4.4'])

    # Create tasks
    tasks = [asyncio.create_task(_run_recon_tool_wrapper(cmd)) for cmd in tools.values()]
    tasks.append(asyncio.create_task(_run_amass_pipeline(target)))

    all_subs = set()
    verified_data = []

    # Gather results
    for completed_task in asyncio.as_completed(tasks):
        try:
            tool_subs = await completed_task
            if not tool_subs:
                continue

            # Filter to only domains we haven't seen yet to avoid redundant DNS lookups
            new_subs = tool_subs - all_subs
            all_subs.update(new_subs)

            if new_subs:
                logger.info(f"Tool finished. Verifying {len(new_subs)} newly discovered subdomains...")
                batch_results = await verify_domains(new_subs, resolver)

                verified_data.extend(batch_results)

        except Exception as e:
            logger.error(f"A tool task failed unexpectedly: {e}")

    if not all_subs:
        return _response(error="No subdomains found.")

    logger.info(
        f"Scan complete. Total unique discovered: {len(all_subs)}. Total alive: {sum(1 for v in verified_data if v.get('resolver'))}")

    return _response(data=verified_data)

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("target")
    args = parser.parse_args()

    try:
        result = asyncio.run(passive_domain_enumeration(args.target))
        print(json.dumps(result, indent=2))
    except KeyboardInterrupt:
        logger.info("Scan interrupted by user.")