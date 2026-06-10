# Astatine Workflow Nodes

The `core/nodes` directory contains specialized AI-driven components (Nodes) that perform specific tasks within the penetration testing lifecycle. Each node is typically an asynchronous function that takes the current state and returns structured data along with token usage metrics.

## 🧩 Node Catalog

### 1. Scope Parser (`scope_parser_node.py`)
- **Responsibility**: Converts raw, unstructured user input (text blobs, lists of domains/IPs) into a structured `PentestScope` object.
- **AI Logic**: Uses an LLM to identify asset types (domain, IP, CIDR, etc.) and extract them accurately.

### 2. Scope Validator (`scope_validator_node.py`)
- **Responsibility**: Verifies the validity and ownership of the structured scope.
- **AI Logic**: Checks for broad or sensitive targets and ensures they align with the intended pentest boundaries.

### 3. Input Node (`input_node.py`)
- **Responsibility**: Manages the Human-in-the-Loop (HITL) chat interaction.
- **AI Logic**: Analyzes the scope and engages the user to gather context, define intent, and finalize the `PentestInputProfile`.

### 4. Planner Node (`planner_node.py`)
- **Responsibility**: Strategizes the next tactical move in the penetration test.
- **AI Logic**: Evaluates the `PentestInputProfile`, available tools from the **MCP Server**, and previous execution history to generate a `StrategicStep`.

### 5. Execution Node (`execution_node.py`)
- **Responsibility**: Executes the plan by calling actual security tools.
- **Logic**: Uses the LLM to select the best tool and arguments for a `StrategicStep`, connects to the MCP Server, runs the tool, and records detailed `ExecutionStep` results.

### 6. Reporter Node (`reporter_node.py`)
- **Responsibility**: Synthesizes the entire engagement into a final deliverable.
- **AI Logic**: Analyzes all execution history, metrics, and findings to generate a professional Markdown report.

## 🛠 Reusable Logic

Nodes leverage common utilities in `core/utils/` for:
- **LLM Invocation**: Standardized wrappers for different providers (Gemini, OpenAI, etc.).
- **Validation**: Automatic Pydantic validation of LLM outputs with retry logic.
- **MCP Interaction**: Discovery and execution of tools via the Model Context Protocol.
