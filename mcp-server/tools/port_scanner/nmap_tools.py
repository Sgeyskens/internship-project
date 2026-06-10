import asyncio
import logging
import xml.etree.ElementTree as ET
from asyncio import Semaphore
from typing import Any, Dict, Optional, Tuple, List

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

CONCURRENT_NMAP_LIMIT: int = 3
process_semaphore: Semaphore = asyncio.Semaphore(CONCURRENT_NMAP_LIMIT)


def _response(data: Any = None, error: Optional[str] = None) -> Dict[str, Any]:
    return {"error": error} if error else {"data": data}


async def _run_recon_tool(command: List[str], timeout: int = 900, input_data: Optional[bytes] = None) -> Tuple[str, str, int]:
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


async def nmap_scan(
        target: str, ports: str = None, service_detection: bool = True,
        os_detection: bool = False, script: str = None, udp: bool = False,
        aggressive: bool = False, timing: int = 3, min_rate: int = None,
        timeout: int = 900
) -> Dict[str, Any]:
    """
    Advanced Nmap Network Scanner.
    """
    if not target:
        return _response(error="No target provided.")

    target_clean = target.strip()
    command = ["nmap", "-oX", "-", target_clean, "-Pn", f"-T{timing}"]

    if ports: command.extend(["-p", ports])
    if service_detection and not aggressive: command.append("-sV")
    if os_detection and not aggressive: command.append("-O")
    if script: command.extend(["--script", script])
    if udp: command.append("-sU")
    if aggressive: command.append("-A")
    if min_rate: command.extend(["--min-rate", str(min_rate)])

    async with process_semaphore:
        logger.info(f"Starting advanced Nmap scan on {target_clean}...")
        
        stdout_text, stderr_text, returncode = await _run_recon_tool(command, timeout)

        if returncode == -1 and not stdout_text:
            return _response(error=stderr_text)

        if returncode != 0 and stderr_text:
            if "root" in stderr_text.lower():
                return _response(error="UDP, OS Detection, or Aggressive scans require root/sudo privileges.")
            return _response(error=f"Nmap error: {stderr_text}")

        if not stdout_text: return _response(error="Nmap completed but returned no output.")

        try:
            # ADVANCED XML PARSING
            root = ET.fromstring(stdout_text)
            hosts = []

            for host in root.findall('host'):
                address_elem = host.find('address')
                status_elem = host.find('status')

                host_data = {
                    "address": address_elem.get('addr') if address_elem is not None else "unknown",
                    "status": status_elem.get('state') if status_elem is not None else "unknown",
                    "os_matches": [],
                    "traceroute": [],
                    "ports": []
                }

                # Extract OS Detection Guesses
                os_elem = host.find('os')
                if os_elem is not None:
                    for osmatch in os_elem.findall('osmatch'):
                        host_data["os_matches"].append({
                            "name": osmatch.get('name'),
                            "accuracy": osmatch.get('accuracy') + "%"
                        })

                # Extract Traceroute Hops
                trace_elem = host.find('trace')
                if trace_elem is not None:
                    for hop in trace_elem.findall('hop'):
                        host_data["traceroute"].append({
                            "ttl": hop.get('ttl'),
                            "ip": hop.get('ipaddr'),
                            "rtt": hop.get('rtt', 'unknown') + "ms",
                            "hostname": hop.get('host', 'unknown')
                        })

                # Extract Ports & Scripts
                ports_elem = host.find('ports')
                if ports_elem is not None:
                    for port in ports_elem.findall('port'):
                        state_elem = port.find('state')
                        service_elem = port.find('service')

                        version_str = ""
                        if service_elem is not None:
                            product = service_elem.get('product', '')
                            version = service_elem.get('version', '')
                            extrainfo = service_elem.get('extrainfo', '')
                            version_str = f"{product} {version} {extrainfo}".strip()

                        p_data = {
                            "port": port.get('portid'),
                            "protocol": port.get('protocol'),
                            "state": state_elem.get('state') if state_elem is not None else "unknown",
                            "service": service_elem.get('name') if service_elem is not None else "unknown",
                            "version": version_str,
                            "scripts": [{"id": s.get('id'), "output": s.get('output', '').strip()} for s in
                                        port.findall('script')]
                        }
                        host_data["ports"].append(p_data)

                hosts.append(host_data)

            return _response(data=hosts)

        except ET.ParseError as e:
            return _response(error=f"XML Parse Error: {str(e)}")
        except Exception as exc:
            return _response(error=f"Unexpected error: {str(exc)}")


if __name__ == "__main__":
    import argparse, json

    parser = argparse.ArgumentParser(description="Advanced Asynchronous Nmap Scanner")
    parser.add_argument("target", help="The target IP or domain")
    parser.add_argument("-p", "--ports", type=str, help="Ports to scan")
    parser.add_argument("--disable-sv", action="store_true", help="Disable service version detection")
    parser.add_argument("-O", "--os", action="store_true", help="Enable OS detection (Requires Root)")
    parser.add_argument("-sU", "--udp", action="store_true", help="Enable UDP scanning (Requires Root)")
    parser.add_argument("-A", "--aggressive", action="store_true",
                        help="Aggressive mode (OS, Version, Scripts, Traceroute)")
    parser.add_argument("-T", "--timing", type=int, choices=[0, 1, 2, 3, 4, 5], default=3, help="Timing template (0-5)")
    parser.add_argument("--min-rate", type=int, help="Minimum packet send rate")

    args = parser.parse_args()

    result = asyncio.run(nmap_scan(
        target=args.target, ports=args.ports, service_detection=not args.disable_sv,
        os_detection=args.os, udp=args.udp, aggressive=args.aggressive,
        timing=args.timing, min_rate=args.min_rate
    ))
    print(json.dumps(result, indent=2))