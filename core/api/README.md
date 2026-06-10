# Astatine Core API

The `core/api` directory contains the FastAPI-based backend and the central workflow engine for the Astatine platform.

## 🏗 Component Overview

- **`main.py`**: The application entry point. Configures FastAPI, middleware (CORS, security headers), and includes versioned API routers.
- **`state.py`**: The central **Workflow Engine**. It implements the state machine that orchestrates the penetration testing lifecycle by calling various specialized nodes.
- **`security.py`**: Handles authentication (OAuth2 with JWT), user management, and default administrator initialization.
- **`models.py`**: Contains Pydantic models for API requests and responses.
- **`v1/`**: Directory for versioned API endpoints, organized by resource (investigations, workflow, scope, chat, settings, users).

## 🔄 Workflow Logic

The workflow engine in `state.py` manages a stateful process for each investigation:

1.  **Scope Initialization**: Raw input is parsed into structured assets using the `scope_parser_node`.
2.  **Asset Validation**: Ownership and scope boundaries are verified via the `scope_validator_node`.
3.  **Human-in-the-Loop (HITL)**: An interactive chat session allows the user to refine the `PentestInputProfile` (strategy and intent).
4.  **Strategic Iterations**:
    - The `planner_node` generates a tactical step.
    - The `execution_node` performs the step by interacting with the **MCP Server**.
    - Results are stored and fed back into the next planning iteration.
5.  **Final Reporting**: All findings are synthesized into a comprehensive Markdown report by the `reporter_node`.

## 🔒 Security

- **JWT Authentication**: Secure stateless authentication using JSON Web Tokens.
- **Role-Based Access Control (RBAC)**: Projects and investigations are scoped to authorized users.
- **Secrets Management**: Sensitive data (API keys, etc.) is handled via environment variables and securely stored.

## 🚦 Running the API

The API is typically run via `uvicorn` (often within a Docker container):

```bash
uvicorn core.api.main:app --host 0.0.0.0 --port 8000
```
