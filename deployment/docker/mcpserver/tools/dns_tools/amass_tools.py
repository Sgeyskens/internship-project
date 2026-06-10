import subprocess
import json
import logging
from typing import List, Optional, Dict, Any

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def amass_scan(
    target: str,
    config_path: str,
    mode: str = "passive",
    ports: Optional[List[int]] = None,
    timeout: int = 10
) -> Dict[str, Any]:
    """
    Performs subdomain enumeration using amass.
    - 'target': The domain to scan.
    - 'config_path': Path to the amass config file.
    - 'mode': 'passive', 'active', or 'intel'.
    - 'ports': List of ports to check for active mode.
    - 'timeout': Timeout in minutes for the scan.
    """
    command = [
        "amass", "enum",
        "-d", target,
        "-config", config_path,
        "-timeout", str(timeout)
    ]

    if mode == "passive":
        command.append("-passive")
    elif mode == "active":
        command.append("-active")
        if ports:
            command.extend(["-p", ",".join(map(str, ports))])
    
    command.append("-json") # Output as JSON lines

    try:
        logger.info(f"Executing command: {' '.join(command)}")
        result = subprocess.run(command, capture_output=True, text=True, check=False)

        if result.returncode != 0:
            error_message = f"Amass scan failed. Exit code: {result.returncode}. Stderr: {result.stderr.strip()}"
            logger.error(error_message)
            return {"error": error_message, "subdomains": []}

        subdomains = []
        for line in result.stdout.strip().split('\n'):
            if not line:
                continue
            try:
                data = json.loads(line)
                if "name" in data:
                    subdomains.append(data["name"])
            except json.JSONDecodeError:
                logger.warning(f"Could not parse JSON line from amass output: {line}")

        unique_subdomains = sorted(list(set(subdomains)))
        logger.info(f"Amass scan for {target} completed. Found {len(unique_subdomains)} unique subdomains.")
        
        return {"subdomains": unique_subdomains}

    except FileNotFoundError:
        error_msg = "The 'amass' command was not found. Please ensure Amass is installed and accessible in the system's PATH."
        logger.error(error_msg)
        return {"error": error_msg, "subdomains": []}
    except Exception as e:
        error_msg = f"An unexpected error occurred while running the amass scan: {e}"
        logger.error(error_msg, exc_info=True)
        return {"error": error_msg, "subdomains": []}
