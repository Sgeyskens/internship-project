# Astatine MCP Tool Server

The `mcp-server` implements the **Model Context Protocol (MCP)** to provide the Astatine AI agent with a standardized interface to real-world security tools. It uses the `FastMCP` framework and communicates over **SSE (Server-Sent Events)**.

## 🛠 Available Tools

The server wraps and exposes several industry-standard security tools:

| Tool Category | Tool Name | Description |
| :--- | :--- | :--- |
| **DNS/Recon** | `domain_lookup` | RDAP and ASN information gathering. |
| | `dns_query` | Perform targeted DNS record lookups. |
| | `passive_subdomain_discovery` | Safe subdomain discovery via 3rd party APIs. |
| | `active_subdomain_enumeration` | Active DNS bruteforcing. |
| **Scanning** | `port_scan` | High-speed port discovery using **Naabu**. |
| | `network_scan` | Deep service and OS interrogation using **Nmap**. |
| | `vulnerability_scan` | Template-based scanning using **Nuclei**. |
| **Web** | `web_probe` | Live web server identification via **Httpx**. |
| | `web_crawl` | Endpoint discovery and JS parsing using **Katana**. |
| **Intelligence** | `internet_search` | Shodan/Censys/Fofa lookups via **Uncover**. |

## 🚀 Key Features

- **Standardized Output**: All tools return a consistent JSON schema (`{"data": ..., "error": ...}`).
- **Asynchronous Execution**: Tools are implemented as async functions to handle concurrent requests.
- **Background Tasks**: Long-running recon tasks (like Amass or deep scans) are executed in a global background queue.
- **Rate Limiting**: Built-in protection to prevent overwhelming target networks or hitting API limits.

## ➕ Adding New Tools

To add a new tool to the Astatine platform:

1.  **Implement the Wrapper**: Add a new Python script in `mcp-server/tools/` that handles the tool's execution and parses its output into a dictionary.
2.  **Import & Register**: Import your wrapper in `mcp-server/server.py`.
3.  **Define the MCP Tool**: Use the `@mcp.tool()` decorator:

```python
@mcp.tool(task=True) # Use task=True for long-running processes
async def my_new_tool(target: str, param: int = 10) -> str:
    """
    Clear description of what the tool does for the LLM.
    - 'target': The primary target.
    - 'param': An optional configuration parameter.
    """
    return await _safe_tool("my_new_tool", my_wrapper_func, target, param)
```

## 🚥 Running the Server

The server is exposed via SSE on port 5000:

```bash
python mcp-server/server.py
```
