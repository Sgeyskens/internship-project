import asyncio
import json
import logging
import aiodns
import uuid
from asyncio import Semaphore
from typing import Any, Dict, Optional, List, Set, Tuple, Iterable

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

DEFAULT_RATE_LIMIT: int = 50
MAX_RATE_LIMIT: int = 600
DEFAULT_THREADS: int = 10
MAX_THREADS: int = 200
CONCURRENT_SUBPROCESS_LIMIT: int = 7
CONCURRENT_DNS_LIMIT: int = 100
TIME_OUT: int = 600

process_semaphore: Semaphore = asyncio.Semaphore(CONCURRENT_SUBPROCESS_LIMIT)
dns_semaphore: Semaphore = asyncio.Semaphore(CONCURRENT_DNS_LIMIT)


def _response(data: Any = None, error: Optional[str] = None) -> Dict[str, Any]:
    return {"error": error} if error else {"data": data}


def _normalize_int(value: Optional[int], default: int, min_val: int, max_val: int) -> int:
    try:
        val = int(value) if value is not None else default
        return max(min_val, min(val, max_val))
    except (TypeError, ValueError):
        return default


async def _run_recon_tool(command: List[str], timeout: int = 600, input_data: Optional[bytes] = None) -> Tuple[
    str, str, int]:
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


async def _run_recon_tool_wrapper(command: List[str], timeout: int = TIME_OUT) -> Set[str]:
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
    check_command = ["amass", "db", "-names", "-d", target]
    existing_data = await _run_recon_tool_wrapper(check_command, TIME_OUT)
    if not existing_data:
        await _run_recon_tool_wrapper(["amass", "enum", "-active", "-d", target, "-brute", "-silent", "-nocolor"],
                                      timeout=TIME_OUT)
    return await _run_recon_tool_wrapper(["amass", "subs", "-names", "-d", target, "-nocolor"])


async def detect_wildcard_ips(target: str, resolver: aiodns.DNSResolver) -> Set[str]:
    """Queries impossible subdomains to capture wildcard IP addresses."""
    wildcard_ips = set()
    random_subs = [f"{uuid.uuid4().hex[:10]}.{target}" for _ in range(2)]

    for sub in random_subs:
        try:
            response = await resolver.query_dns(sub, 'A')

            # ROBUST EXTRACTION: Handles both single objects and lists dynamically
            if hasattr(response, 'host'):
                wildcard_ips.add(response.host)
            elif hasattr(response, 'addresses'):
                wildcard_ips.update(response.addresses)
            elif hasattr(response, '__iter__'):
                for record in response:
                    wildcard_ips.add(getattr(record, 'host', str(record)))

        except aiodns.error.DNSError:
            pass  # NXDOMAIN (No wildcard)

    if wildcard_ips:
        logger.warning(f"[*] Wildcard detected! Blacklisting IPs: {wildcard_ips}")

    return wildcard_ips


async def verify_domains(domains: Iterable[str], resolver: aiodns.DNSResolver, wildcard_ips: Set[str]) -> List[
    Dict[str, Any]]:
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

                # Check against wildcard blacklist
                if resolved_ips.intersection(wildcard_ips):
                    return {"fqdn": domain, "resolver": False}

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

    return list(results)


async def active_domain_enumeration(target: str, threads: Optional[int] = None, rate_limit: Optional[int] = None,
                                    wordlist: str = None) -> Dict[str, Any]:
    if not target:
        return _response(error="No target provided.")

    rl = _normalize_int(rate_limit, DEFAULT_RATE_LIMIT, 1, MAX_RATE_LIMIT)
    th = _normalize_int(threads, DEFAULT_THREADS, 1, MAX_THREADS)

    # Base active tools (No wordlist required)
    tools = {
        "cero": ["cero", target, "--silent"],
        "katana": ["katana", "-u", f"https://{target}", "-silent", "-f", "fqdn"],
    }

    # Safely handle the wordlist and add DNSX if requested
    if wordlist:
        match wordlist.upper():
            case "SMALL":
                location = "/app/wordlists/directory-list-2.3-small.txt"
            case "MEDIUM":
                location = "/app/wordlists/directory-list-2.3-medium.txt"
            case "LARGE":
                location = "/app/wordlists/directory-list-2.3-large.txt"
            case "JHADDIX":
                location = "/app/wordlists/dns-Jhaddix.txt"
            case "HTTP_ARCHIVE":
                location = "/app/wordlists/httparchive_subdomains_2026_02_27.txt"
            case _:
                location = "/app/wordlists/directory-list-2.3-small.txt"

        tools["dnsx"] = ["dnsx", "-d", target, "-w", location, "-silent", "-wt", "3", "-rl", str(rl), "-t", str(th)]

    logger.info(f"Starting active enumeration for {target}...")

    resolver = aiodns.DNSResolver(nameservers=['1.1.1.1', '8.8.8.8'])
    blacklisted_ips = await detect_wildcard_ips(target, resolver)

    tasks = [asyncio.create_task(_run_recon_tool_wrapper(cmd)) for cmd in tools.values()]
    tasks.append(asyncio.create_task(_run_amass_pipeline(target)))

    all_subs = set()
    verified_data = []

    for completed_task in asyncio.as_completed(tasks):
        try:
            tool_subs = await completed_task
            if not tool_subs:
                continue

            # --- NEW SCOPE FILTERING ---
            # Drops everything that isn't the target or a subdomain of the target.
            scoped_subs = {
                sub for sub in tool_subs
                if sub == target or sub.endswith("." + target)
            }

            new_subs = scoped_subs - all_subs
            all_subs.update(new_subs)
            # ---------------------------

            if new_subs:
                logger.info(f"Batch completed. Verifying {len(new_subs)} newly discovered subdomains...")
                batch_results = await verify_domains(new_subs, resolver, blacklisted_ips)
                verified_data.extend(batch_results)

        except Exception as e:
            logger.error(f"A tool task failed unexpectedly: {e}")

    if not all_subs:
        return _response(error="No subdomains found.")

    logger.info(
        f"Active Scan complete. Total unique discovered: {len(all_subs)}. Total alive: {sum(1 for v in verified_data if v.get('resolver'))}")

    return _response(data=verified_data)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("target")
    parser.add_argument("--threads", type=int)
    parser.add_argument("--rate-limit", type=int)
    parser.add_argument("--wordlist", type=str, help="SMALL, MEDIUM, LARGE, JHADDIX, or HTTP_ARCHIVE")
    args = parser.parse_args()

    try:
        result = asyncio.run(active_domain_enumeration(args.target, args.threads, args.rate_limit, args.wordlist))
        print(json.dumps(result, indent=2))
    except KeyboardInterrupt:
        logger.info("Scan interrupted by user.")