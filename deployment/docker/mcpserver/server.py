import asyncio
import json
from fastmcp import FastMCP
from typing import Any, Optional, List, Union

# Import your updated tools
import tools.dns_tools.dns_tools as dns
import tools.dns_tools.passive_domain_enumeration as passive_domain_enumeration
import tools.dns_tools.active_domain_enumeration as active_domain_enumeration
import tools.web_tools.httpx_tools as httpx
import tools.port_scanner.port_scanner as naabu
import tools.vuln_scanner.nuclei_tools as nuclei
import tools.recon_tools.katana_tools as katana
import tools.recon_tools.uncover_tools as uncover
import tools.recon_tools.alterx_tools as alterx
import tools.port_scanner.nmap_tools as nmap
import tools.recon_tools.subfinder_tools as subfinder
import tools.dns_tools.amass_tools as amass

DEFAULT_RATE_LIMIT = 50
MAX_RATE_LIMIT = 500
DEFAULT_THREADS = 10
MAX_THREADS = 200
DEFAULT_WEB_THREADS = 50
MAX_INTERNET_SEARCH_LIMIT = 1000


def _response(data: Any = None, error: Optional[str] = None) -> str:
    """Standardized response wrapper for all nodes."""
    if error:
        return json.dumps({"error": error})
    return json.dumps({"data": data})


def _normalize_int(value: Optional[int], default: int, min_value: int, max_value: int) -> int:
    try:
        normalized = value
    except (TypeError, ValueError):
        return default
    return max(min_value, min(normalized, max_value))


async def _safe_tool(tool_name: str, func, *args, **kwargs) -> str:
    try:
        result = func(*args, **kwargs)
        if asyncio.iscoroutine(result):
            result = await result

        # Tools now natively return dictionaries, but MCP needs JSON strings
        if isinstance(result, dict):
            return json.dumps(result, indent=2)
        elif isinstance(result, str):
            return result
        return json.dumps(result, indent=2)
    except Exception as exc:
        return _response(error=f"{tool_name} failed: {exc}")

# tasks=True enables the background queue engine globally
mcp = FastMCP("Astatine", tasks=True)


# Domain lookup is usually very fast, so we can leave it as a standard sync/async tool
@mcp.tool()
async def domain_lookup(target: str) -> str:
    """Get domain, ASN, and IP information for a given target string."""
    if not target:
        return _response(error="No target provided.")
    return await _safe_tool("domain_lookup", dns.rdap_query, target)


@mcp.tool()
async def dns_query(target: str, record_type: list = None) -> str:
    """
    Perform a DNS query for a given target.
    - 'target': The domain name to query.
    - 'record_type': A list of DNS record types to query (e.g., ['A', 'MX', 'TXT']). Defaults to all.
    """
    record_type = record_type or ["ALL"]
    if not target:
        return _response(error="No target provided.")
    return await _safe_tool("dns_query", dns.dns_query, target, record_type)


# --- LONG RUNNING RECON TASKS (Queue Enabled) ---

@mcp.tool(task=True)
async def active_subdomain_enumeration(target: str, wordlist: str = "SMALL", rate_limit: int = 50,
                                       threads: int = 10) -> str:
    """
    Performs an active DNS bruteforce and scrape on a target domain.
    - 'target': The domain name to bruteforce.
    - 'wordlist': Size of wordlist ('SMALL', 'MEDIUM', 'LARGE', 'JHADDIX', 'HTTP_ARCHIVE').
    - 'rate_limit': Max requests per second.
    - 'threads': Number of concurrent threads.
    """
    if not target:
        return _response(error="No target provided.")
    return await _safe_tool("active_subdomain_enumeration", active_domain_enumeration.active_domain_enumeration, target,
                            threads, rate_limit, wordlist)


@mcp.tool(task=True)
async def passive_subdomain_discovery(target: str) -> str:
    """
    Discover subdomains for a given target domain safely without active probing.
    - 'target': The domain to discover subdomains for.
    """
    if not target:
        return _response(error="No target provided.")
    return await _safe_tool("passive_subdomain_enumeration", passive_domain_enumeration.passive_domain_enumeration,
                            target)


@mcp.tool(task=True)
async def web_probe(
        targets: Union[str, List[str]], ports: str = None, threads: int = 50,
        rate_limit: int = 150, tech_detect: bool = True, timeout: int = 600
) -> str:
    """
    Perform HTTP probing to identify live web servers and technologies using httpx.
    - 'targets': A single URL/domain or a list of domains.
    - 'ports': Specific ports to probe (e.g., '80,443,8080').
    - 'tech_detect': Enable Wappalyzer-based technology detection.
    """
    if not targets:
        return _response(error="No targets provided.")
    return await _safe_tool("web_probe", httpx.httpx_probe, targets, ports, threads, rate_limit, tech_detect, timeout)


@mcp.tool(task=True)
async def port_scan(
        target: str, ports: str = None, rate_limit: int = 1000,
        scan_type: str = "s", passive: bool = False, exclude_ports: str = None
) -> str:
    """
    Perform high-speed port scanning using naabu.
    - 'target': The target domain or IP.
    - 'ports': Ports to scan (e.g., '80,443', '1-65535'). Defaults to top 100.
    - 'scan_type': 's' for SYN Scan (Requires Root), 'c' for Connect Scan.
    - 'passive': Extract ports from 3rd party APIs without sending packets.
    """
    if not target:
        return _response(error="No target provided.")
    return await _safe_tool("port_scan", naabu.naabu_scan, target, ports, rate_limit, scan_type, passive, exclude_ports)


@mcp.tool(task=True)
async def vulnerability_scan(
        target: str, severity: str = None, tags: str = None, exclude_tags: str = "fuzz,dos",
        templates: str = None, rate_limit: int = 150, headers: List[str] = None
) -> str:
    """
    Perform template-based vulnerability scanning using nuclei.
    - 'target': The target URL, domain, or IP.
    - 'severity': Filter templates by severity (e.g., 'critical,high').
    - 'tags': Filter templates by tags (e.g., 'cve,lfi,xss').
    - 'exclude_tags': Tags to ignore (Defaults to fuzz,dos to stay safe).
    - 'headers': Custom authentication headers (e.g., ["Authorization: Bearer token"]).
    """
    if not target:
        return _response(error="No target provided.")
    return await _safe_tool("vulnerability_scan", nuclei.nuclei_scan, target, severity, tags, exclude_tags, templates,
                            rate_limit, 25, headers)


@mcp.tool(task=True)
async def web_crawl(
        target: str, depth: int = 2, concurrent: int = 10, rate_limit: int = 50,
        headless: bool = False, js_crawl: bool = True
) -> str:
    """
    Crawl web apps to discover hidden endpoints and API routes using katana.
    - 'target': The target URL to crawl.
    - 'headless': Enable headless browser mode to render Javascript (React/Vue).
    - 'js_crawl': Parse JS files to extract hidden endpoints.
    """
    if not target:
        return _response(error="No target provided.")
    return await _safe_tool("web_crawl", katana.katana_crawl, target, depth, concurrent, rate_limit, headless, js_crawl)


@mcp.tool(task=True)
async def internet_search(query: str, engines: str = "shodan,censys", limit: int = 100) -> str:
    """
    Search for exposed assets across the internet using uncover.
    - 'query': The search query (e.g., 'apache', 'title:"dashboard"').
    - 'engines': Comma-separated engines (shodan, censys, fofa, zoomeye).
    - 'limit': Max results.
    """
    if not query:
        return _response(error="No query provided.")
    return await _safe_tool("internet_search", uncover.uncover_search, query, engines, limit)


@mcp.tool(task=True)
async def subdomain_permutations(
        targets: List[str], enrich: bool = True, pattern: str = None, limit: int = 100000
) -> str:
    """
    Generate intelligent subdomain permutations using alterx.
    - 'targets': List of known subdomains.
    - 'enrich': Automatically extract contextual words from the input targets.
    - 'pattern': Custom permutation pattern (e.g., '{{word}}-{{suffix}}.{{tld}}').
    - 'limit': Max permutations to generate.
    """
    if not targets:
        return _response(error="No targets provided.")
    return await _safe_tool("subdomain_permutations", alterx.alterx_generate, targets, enrich, pattern, None, limit)


@mcp.tool(task=True)
async def network_scan(
        target: str, ports: str = None, service_detection: bool = True,
        os_detection: bool = False, script: str = None, udp: bool = False,
        aggressive: bool = False
) -> str:
    """
    Perform deep network interrogation using nmap.
    - 'target': Target IP or domain.
    - 'service_detection': Extract precise software versions (-sV).
    - 'os_detection': Guess operating system (-O) [Requires Root].
    - 'udp': Scan UDP ports (-sU) [Requires Root].
    - 'aggressive': Enable OS, Version, Scripts, and Traceroute (-A) [Requires Root].
    """
    if not target:
        return _response(error="No target provided.")
    return await _safe_tool("network_scan", nmap.nmap_scan, target, ports, service_detection, os_detection, script, udp,
                            aggressive)


@mcp.tool(task=True)
async def advanced_passive_subdomain_discovery(
        target: str, threads: int = 10, rate_limit: int = None,
        all_sources: bool = False, recursive: bool = False, no_wildcards: bool = True,
        timeout: int = 600
) -> str:
    """
    Advanced Passive Subdomain Discovery using Subfinder.
    - 'target': The domain to scan.
    - 'threads': Number of concurrent threads.
    - 'rate_limit': Maximum requests per second.
    - 'all_sources': Use all sources (slower but more comprehensive).
    - 'recursive': Use recursive subdomain finding.
    - 'no_wildcards': Filter out wildcard subdomains.
    - 'timeout': Max execution time in seconds.
    """
    if not target:
        return _response(error="No target provided.")
    return await _safe_tool("advanced_passive_subdomain_discovery", subfinder.subfinder_scan, target, threads,
                            rate_limit, all_sources, recursive, no_wildcards, timeout)


@mcp.tool(task=True)
async def amass_subdomain_discovery(
        target: str, config_path: str = "/amass/config.yaml", mode: str = "passive", 
        ports: List[int] = None, timeout: int = 10
) -> str:
    """
    Perform deep DNS enumeration and network mapping using Amass.
    - 'target': The domain to scan.
    - 'config_path': Path to the amass config file.
    - 'mode': 'passive', 'active', or 'intel'.
    - 'ports': List of ports to check for active mode.
    - 'timeout': Timeout in minutes for the scan.
    """
    if not target:
        return _response(error="No target provided.")
    return await _safe_tool("amass_subdomain_discovery", amass.amass_scan, target, config_path, mode, ports, timeout)


if __name__ == "__main__":
    print("Security Recon MCP server running on http://0.0.0.0:5000")
    mcp.run(transport='sse', host="0.0.0.0", port=5000)