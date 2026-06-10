# Astatine Pro | Technical Specification & Architecture

This document provides a deep technical dive into the architecture, design patterns, and implementation details of the Astatine platform.

---

## 1. System Philosophy
Astatine is designed as a **Stateful AI Orchestrator** for offensive security. Unlike traditional "agentic" systems that rely on long, monolithic prompts, Astatine decomposes the penetration testing lifecycle into a discrete **asynchronous state machine**. This ensures deterministic transitions, reliable data persistence, and clear human-in-the-loop (HITL) integration.

## 2. Core Architecture

### 2.1 The Workflow Engine (`core/api/state.py`)
The heart of the system is an asynchronous loop that manages the `AstatineState`.
- **State Pattern**: The `AstatineState` (Pydantic) stores the cumulative knowledge of an investigation (messages, scope, plan, metrics, report).
- **Node-Based Execution**: Each stage of the pentest is a "Node". Nodes are isolated functions that receive a snapshot of the state and return structured updates.
- **Concurrency**: Nodes that perform heavy LLM reasoning or tool execution are offloaded to threads or managed via `asyncio` to prevent blocking the FastAPI event loop.
- **HITL Synchronization**: The chat phase uses `asyncio.Event` to pause the workflow until a user provides input via the API.

### 2.2 Model Context Protocol (MCP) Implementation
Astatine leverages MCP to decouple AI logic from security tools.
- **MCP Client (`core/utils/mcp_client.py`)**: A custom implementation that connects to tool servers via SSE. It handles tool discovery, schema mapping, and secure execution.
- **MCP Server (`mcp-server/server.py`)**: Built on `FastMCP`.
    - **SSE Transport**: Exposed on port 5000.
    - **Task Queue**: Long-running recon tools use a background queue (`tasks=True`) to prevent timeouts and allow for status tracking.
    - **Tool Wrapping**: Security binaries (nmap, nuclei) are wrapped in Python sub-processes with standardized JSON output parsing.

## 3. Data Layer

### 3.1 Persistence Pattern
- **PostgreSQL**: Used for all persistent storage.
- **JSONB Integration**: The `INVESTIGATIONS`, `SCOPE`, and `EXECUTION_PLAN` tables use JSONB columns to store complex Pydantic models directly, allowing for schema flexibility without migrations for every AI model change.
- **Repository Layer (`core/database/repository.py`)**: A clean abstraction that handles connection pooling (`psycopg2`) and maps database rows to domain objects.

### 3.2 Database Schema Highlights
- `PROJECTS`: Multi-tenant root container.
- `INVESTIGATIONS`: The main execution context. Stores the current node and error states.
- `MESSAGE_HISTORY`: Full audit trail of AI/Human interactions.
- `WORKFLOW_METRICS`: Granular token usage tracking (Input/Output/Total) per node.

## 4. AI Node Specification

| Node | Input | Logic | Output |
| :--- | :--- | :--- | :--- |
| **Scope Parser** | Raw Text | Zero-shot NER for asset identification. | `PentestScope` |
| **Validator** | `PentestScope` | Ownership & boundary verification. | Validated `PentestScope` |
| **Planner** | `InputProfile` + History | Tactical decision making + tool selection. | `StrategicStep` |
| **Execution** | `StrategicStep` | MCP Tool invocation + Result parsing. | `List[ExecutionStep]` |
| **Reporter** | Full History | Multi-document synthesis & Markdown formatting. | Final Report (MD) |

### 4.1 LLM Interaction Pattern
All nodes use a standardized `invoke_llm_with_validation` utility.
- **Schema Enforcement**: Uses JSON-mode/Function-calling to force the LLM to adhere to Pydantic schemas.
- **Retry Logic**: Implements a 3-retry backoff on schema validation failures.
- **Token Tracking**: Automatically captures tiktoken-accurate metrics for every call.

## 5. Infrastructure & Deployment

### 5.1 Docker Stack
- **Network Isolation**: 
    - `internal`: For API <-> DB <-> MCP communication (No external access).
    - `external`: For Nginx <-> API communication.
- **Security Hardening**:
    - All services run as non-root (UID 1000-1002).
    - Root filesystems are `read_only` where possible.
    - `no-new-privileges` enabled.
- **Automated TLS**: A specialized `certbot` container manages the ACME flow and signals Nginx to reload via a shared volume mount and Docker socket signals.

### 5.2 Kubernetes Manifests
- **StatefulSet**: Ensures stable network identity and volume binding for the PostgreSQL instance.
- **ConfigMap-Based Frontend**: Static assets are mounted directly from a ConfigMap into the Nginx container, allowing for "Code-as-Config" UI updates without image rebuilds.

## 6. Frontend Implementation (`frontend/pro-ui`)
- **Vanilla Architecture**: Built with modern Vanilla JS to avoid framework overhead and ensure longevity.
- **SSE/Polling**: Uses a dual-path approach—SSE for real-time logs (future) and aggressive polling for state transitions.
- **Theme Engine**: CSS Variable-based theme switching (Light/Dark) with persistence in `localStorage`.

## 7. Security Implementation
- **Authentication**: OAuth2 Password Flow + JWT.
- **CORS**: Strict origin validation parsed from environment variables.
- **SSL/TLS**: Mandatory TLS for all external and internal (API-DB) traffic using Let's Encrypt or internal CAs.
- **RBAC**: Access to projects is strictly controlled via the `PROJECT_USERS` join table.
