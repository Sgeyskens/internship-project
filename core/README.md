# Astatine Core

The `core` directory is the heart of the Astatine platform, containing the backend logic, data models, database integration, and AI workflow nodes.

## 📁 Subdirectories

- **[`api/`](api/README.md)**: FastAPI implementation and the central `workflow` state machine.
- **[`nodes/`](nodes/README.md)**: Specialized AI-driven task handlers (Parser, Planner, Execution, etc.).
- **`database/`**: Persistence layer using PostgreSQL and a repository pattern.
- **`schema/`**: Central Pydantic models and domain objects used throughout the system.
- **`utils/`**: Shared helper functions for LLM interaction, MCP connectivity, and file handling.
- **`files/`**: Storage for static assets like the application logo and default scope files.

## 🏗 Key Patterns

### State Management
The system uses a unified `AstatineState` object (defined in `schema/schema.py`) to track the entire lifecycle of an investigation. This state is cached in memory for active sessions and persisted to the database via `database/repository.py`.

### AI Orchestration
Astatine follows a "Chain of Thought" and "State Machine" approach. Instead of a single large prompt, the logic is broken down into discrete **Nodes**. Each node has a specific responsibility and its own optimized system prompt.

### Model Context Protocol (MCP)
The platform is decoupled from specific security tools via MCP. The backend acts as an MCP Client, discovering and invoking tools provided by the `mcp-server`.

## 🔒 Shared Logic

- **LLM Abstraction**: `utils/providers.py` allows switching between different AI models (Gemini, OpenAI, etc.) via configuration.
- **Validation**: `utils/utils.py` contains logic for automatically validating and retrying LLM outputs against Pydantic schemas.
