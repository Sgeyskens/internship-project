import asyncio
import ipaddress
import json
import logging
import re
from typing import Any, Dict, List, Optional, Union

import dns.resolver
import requests

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

DEFAULT_DNS_RECORDS: List[str] = ["A", "AAAA", "NS", "CNAME", "MX", "TXT", "SOA", "SRV", "CAA"]

# Validation Regex
DOMAIN_RE = re.compile(r"^(?=.{1,253}$)(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+[A-Za-z0-9]{2,63}$")
ASN_RE = re.compile(r"^(?:AS)?(\d{1,12})$", re.IGNORECASE)

RDAP_OVERRIDES = {
    "be": "https://rdap.dnsbelgium.be",
    "eu": "https://rdap.eurid.eu",
    "uk": "https://rdap.nominet.uk",
    "co.uk": "https://rdap.nominet.uk",
    "ai": "https://rdap.nic.ai",
    "io": "https://rdap.nic.io",
}


def _response(data: Any = None, error: Optional[str] = None) -> Dict[str, Any]:
    """Standardized response wrapper."""
    return {"error": error} if error else {"data": data}


def is_valid_domain(domain: str) -> bool:
    if not isinstance(domain, str):
        return False
    return bool(DOMAIN_RE.match(domain.strip().lower()))


def is_valid_asn(asn: str) -> bool:
    if not isinstance(asn, str):
        return False
    return bool(ASN_RE.match(asn.strip().upper()))


def normalize_asn(asn: str) -> str:
    asn_clean = asn.strip().upper()
    return asn_clean[2:] if asn_clean.startswith("AS") else asn_clean


# ─────────────────────────────────────────────────────────────
# DNS LOOKUP
# ─────────────────────────────────────────────────────────────

async def dns_query(domain: str, record_types: List[str]) -> Dict[str, Any]:
    domain_clean = domain.strip().lower() if isinstance(domain, str) else ""
    if not is_valid_domain(domain_clean):
        return _response(error="Invalid domain format.")

    types = [r.strip().upper() for r in record_types if isinstance(r, str) and r.strip()]
    if not types:
        return _response(error="No DNS record types provided.")

    if "ALL" in types:
        types = DEFAULT_DNS_RECORDS

    results = {}
    for record_type in types:
        try:
            # Wrap the blocking DNS query in a thread so it doesn't freeze the async loop
            answers = await asyncio.to_thread(dns.resolver.resolve, domain_clean, record_type)
            results[record_type] = [r.to_text() for r in answers]
        except Exception as exc:
            results[record_type] = _response(error=str(exc))

    return _response(data={"domain": domain_clean, "records": results})


# ─────────────────────────────────────────────────────────────
# WHOIS LOOKUP
# ─────────────────────────────────────────────────────────────

async def whois_lookup(target: str, timeout: int = 15) -> Dict[str, Any]:
    """Perform a WHOIS lookup asynchronously."""
    target_clean = target.strip() if isinstance(target, str) else ""
    if not target_clean:
        return _response(error="WHOIS query target is empty.")

    try:
        logger.info(f"Running WHOIS fallback for {target_clean}...")
        process = await asyncio.create_subprocess_exec(
            "whois", target_clean,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )

        try:
            stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=timeout)
        except asyncio.TimeoutError:
            process.kill()
            return _response(error=f"WHOIS query timed out after {timeout}s.")

        decoded_out = stdout.decode('utf-8', errors="ignore").strip()
        decoded_err = stderr.decode('utf-8', errors="ignore").strip()

        if process.returncode != 0:
            return _response(error=decoded_err or "WHOIS lookup failed.")

        return _response(data={"source": "whois", "output": decoded_out})

    except FileNotFoundError:
        return _response(error="WHOIS binary not found on system.")
    except Exception as exc:
        return _response(error=f"WHOIS: {str(exc)}")


# ─────────────────────────────────────────────────────────────
# RDAP LOOKUP HELPERS
# ─────────────────────────────────────────────────────────────

async def _get_rdap_bootstrap_url(tld: str) -> Union[str, Dict[str, Any], None]:
    try:
        # Wrap the blocking Requests call in a thread
        response = await asyncio.to_thread(requests.get, "https://data.iana.org/rdap/dns.json", timeout=8)
        bootstrap = response.json()
        for service in bootstrap.get("services", []):
            tlds, urls = service
            if tld in tlds and isinstance(urls, list) and len(urls) > 0:
                return urls[0].rstrip("/")
    except Exception as exc:
        return _response(error=f"RDAP_BOOTSTRAP: {str(exc)}")
    return None


async def get_rdap_endpoint(target: str, target_type: str) -> Union[str, Dict[str, Any], None]:
    if target_type == "domain":
        domain = target.strip().lower()
        if domain.endswith(".co.uk"):
            return RDAP_OVERRIDES["co.uk"]
        tld = domain.split(".")[-1]

        if tld in RDAP_OVERRIDES:
            return RDAP_OVERRIDES[tld]

        return await _get_rdap_bootstrap_url(tld)

    if target_type in {"ip", "autnum"}:
        fallback_endpoints = {
            "ip": "https://rdap.arin.net/registry",
            "autnum": "https://rdap.arin.net/registry",
        }

        try:
            response = await asyncio.to_thread(requests.get, "https://data.iana.org/rdap.json", timeout=8)
            if response.status_code == 200:
                bootstrap = response.json()
                for service in bootstrap.get("services", []):
                    types, urls = service
                    if target_type in types and urls:
                        return urls[0].rstrip("/")
            return fallback_endpoints[target_type]
        except Exception:
            return fallback_endpoints[target_type]

    return None


# ─────────────────────────────────────────────────────────────
# RDAP LOOKUP
# ─────────────────────────────────────────────────────────────

async def rdap_lookup(target: str, target_type: str) -> Dict[str, Any]:
    endpoint = await get_rdap_endpoint(target, target_type)

    if isinstance(endpoint, dict) and "error" in endpoint:
        return _response(error=endpoint["error"])
    if not endpoint:
        return _response(error=f"No RDAP endpoint available for '{target_type}'.")

    target_clean = target.strip()

    if target_type == "domain":
        url = f"{endpoint}/domain/{target_clean}"
    elif target_type == "ip":
        url = f"{endpoint}/ip/{target_clean}"
    elif target_type == "autnum":
        url = f"{endpoint}/autnum/{normalize_asn(target_clean)}"
    else:
        return _response(error=f"Unknown RDAP type '{target_type}'.")

    try:
        logger.info(f"Querying RDAP: {url}")
        response = await asyncio.to_thread(requests.get, url, timeout=10)
        if response.status_code != 200:
            return _response(error=f"RDAP HTTP {response.status_code} for {url}")
        return _response(data={"source": "rdap", "url": url, "payload": response.json()})
    except requests.RequestException as exc:
        return _response(error=f"RDAP request failed: {exc}")
    except ValueError:
        return _response(error="RDAP returned invalid JSON.")


# ─────────────────────────────────────────────────────────────
# MAIN QUERY ROUTER
# ─────────────────────────────────────────────────────────────

async def rdap_query(target: str) -> Dict[str, Any]:
    """Fully awaited pipeline to route string targets correctly."""
    if not isinstance(target, str) or not target.strip():
        return _response(error="No target provided. Specify an IP, domain, ASN, or entity.")

    candidate = target.strip()

    if is_valid_asn(candidate):
        return await rdap_lookup(candidate, "autnum")

    try:
        ipaddress.ip_address(candidate)
        return await rdap_lookup(candidate, "ip")
    except ValueError:
        pass

    if is_valid_domain(candidate):
        rdap_result = await rdap_lookup(candidate.lower(), "domain")
        if "error" not in rdap_result:
            return rdap_result

        # Fallback to WHOIS if RDAP fails (Awaited properly!)
        whois_result = await whois_lookup(candidate)
        if "error" not in whois_result:
            return _response(data={"source": "whois", "target": candidate, "whois": whois_result["data"]})

        return _response(
            error=f"Lookup failed. RDAP Error: {rdap_result.get('error')} | WHOIS Error: {whois_result.get('error')}")

    return _response(error="Invalid target format. Provide IP, domain, entity, or ASN.")


# ─────────────────────────────────────────────────────────────
# CLI ENTRY POINT
# ─────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="DNS, RDAP, and WHOIS query tool.")
    parser.add_argument("target", help="The target domain, IP, or ASN")
    parser.add_argument("--dns", action="store_true", help="Perform a DNS lookup instead of RDAP/WHOIS")

    args = parser.parse_args()

    try:
        if args.dns:
            # Replaced synchronous input() with asyncio.run
            result = asyncio.run(dns_query(args.target, ["ALL"]))
        else:
            result = asyncio.run(rdap_query(args.target))

        print(json.dumps(result, indent=2))

    except KeyboardInterrupt:
        logger.info("Scan interrupted by user.")