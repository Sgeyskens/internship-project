# Astatine Pro

Astatine is a sophisticated, AI-driven automated penetration testing platform. It leverages the Model Context Protocol (MCP) to orchestrate security tools and perform structured, multi-stage penetration tests from scoping to final reporting.

## 🚀 Key Features

- **AI-Driven Workflows:** Automated state-machine based workflow: Scoping -> Validation -> Planning -> Execution -> Reporting.
- **MCP Integration:** Decoupled architecture using Model Context Protocol (MCP) to run security tools (Nmap, Nuclei, Amass, etc.).
- **Human-in-the-Loop (HITL):** Interactive chat interface for refining pentest input profiles and strategy.
- **Enterprise-Grade Architecture:** Scalable FastAPI backend with a PostgreSQL database for persistent state and detailed metrics.
- **Multi-Cloud/Local Deployment:** Ready-to-use Docker Compose and Kubernetes configurations with automated SSL management.

## 📁 Project Structure

```text
.
├── core/                # Central Logic & Backend
│   ├── api/             # FastAPI Backend & Workflow Engine
│   ├── nodes/           # AI Workflow Nodes (Parser, Planner, Execution, etc.)
│   ├── database/        # PostgreSQL Integration & Repository Pattern
│   ├── schema/          # Pydantic Models & Domain Objects
│   └── utils/           # Shared Utilities & MCP Clients
├── frontend/            # Web User Interface
│   ├── pro-ui/          # Modern "Pro" Dashboard (Main UI)
│   └── test-ui/         # Simplified Debugging UI
├── mcp-server/          # Model Context Protocol Tool Server
│   └── tools/           # Security Tool Implementations
├── deployment/          # Infrastructure Configuration
│   ├── docker/          # Docker Compose Environment
│   └── kubernetes/      # K8s manifests (Deployments, Services, ConfigMaps)
└── main.py              # Application Entry Point
```

## 🛠 Architecture & Data Flow

1.  **Input:** Users define the raw target scope (domains, IPs, etc.) via the Frontend.
2.  **Analysis:** The **Scope Parser** and **Scope Validator** nodes structure and verify the assets.
3.  **Refinement:** The AI agent engages in a chat loop for any required human clarification.
4.  **Planning:** The **Planner Node** generates a strategic execution plan.
5.  **Execution:** The **Execution Node** executes steps by calling tools on the **MCP Server**.
6.  **Reporting:** The **Reporter Node** synthesizes all findings into a Markdown report.

## 🚦 Getting Started

### Prerequisites

- Python 3.12+
- Docker & Docker Compose
- Kubernetes Cluster (Optional)

### Installation

1.  Clone the repository:
    ```bash
    git clone https://github.com/your-repo/astatine.git
    cd astatine
    ```

2.  Set up environment variables:
    ```bash
    cp .env.example .env
    # Edit .env with your LLM API keys and database credentials
    ```

3.  Deploy with Docker:
    ```bash
    docker-compose up -d
    ```

## 📘 Documentation

For detailed information on specific components, please refer to the READMEs in their respective directories:

- [Backend & Workflow (core/api)](core/api/README.md)
- [AI Nodes (core/nodes)](core/nodes/README.md)
- [MCP Server (mcp-server)](mcp-server/README.md)
- [Deployment Guide (deployment)](deployment/README.md)

## ⚖️ License

Private / Confidential. See LICENSE for details.
