# Agent Studio · Multi-Agent Workflow Control Plane

[![License: PolyForm Noncommercial 1.0.0](https://img.shields.io/badge/License-PolyForm%20Noncommercial%201.0.0-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![Google ADK 2.0](https://img.shields.io/badge/Google%20ADK-2.0-brightgreen.svg)](https://github.com/google/agent-development-kit)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688.svg)](https://fastapi.tiangolo.com)

**Agent Studio** is a general-purpose, autonomous multi-agent workflow orchestration and visual control plane powered by **Google Agent Development Kit (ADK 2.0)** and **FastAPI**. It empowers engineers, developers, and researchers to design, configure, observe, and share multi-agent Directed Acyclic Graphs (DAGs) in action—from complex enterprise operations to scientific research, creative synthesis, and automated code execution.

---

## What is Agent Studio?

Agent Studio provides an end-to-end environment for building and running autonomous multi-agent systems:

- **Compose & Configure Multi-Agent DAGs**: Visually construct workflows with sequential pipelines, parallel fan-out/fan-in barriers (`JoinNode`), and conditional policy routing. Assign models (Gemini Flash, Flash-Lite, Pro), custom system prompts, and tools per node.
- **See Agents in Action**: Watch live execution across interactive animated DAG graphs, real-time Server-Sent Events (SSE) streaming per agent stage, latency waterfall charts, and comprehensive token consumption & model inference cost tracking.
- **Share Workflows with Others**: Export and import complete workflow configurations as portable JSON files with a single click. Easily clone, share, and collaborate with team members on custom agent pipelines.
- **Model Context Protocol (MCP) Integration**: Connect external tools dynamically across any remote HTTP or local Stdio MCP server (e.g., custom APIs, databases, PeeringDB, Playwright, cloud infra).
- **Sandboxed Python Execution with Human-in-the-Loop (HITL) Gate**: Run code in an isolated zero-trust sandbox (no network/FS/secrets) with a **Man-in-the-Middle approval gate** where human reviewers can inspect, edit, approve, or reject scripts before execution.
- **Natural Language Workflow Synthesizer**: Describe any desired workflow in plain English, and Gemini will automatically architect a valid, executable multi-agent DAG.
- **Rich Domain Templates Included**: Comes out-of-the-box with templates spanning ISP NOC network engineering, physics education (Newton's Laws), and sandbox audit pipelines.

---

## Key Highlights

### 1. Visual Multi-Agent DAG Studio
- **Graph Topology Builder**: Add, edit, connect, or delete agent nodes and dependency edges dynamically.
- **Heterogeneous Model Routing**: Mix and match models across nodes—use lightweight 0-token math or fast Flash models for extraction, and advanced reasoning models for complex synthesis.
- **Barrier Join Nodes**: Fan out into parallel worker agents and join their contextual outputs at synchronization barriers before proceeding.

### 2. Live Telemetry & Observability
- **Real-Time SSE Streaming**: Stream agent thoughts, intermediate tool invocations, and responses stage-by-stage as they occur.
- **Cost & Latency Waterfall**: Instant per-node token accounting, wall-clock latency profiling, and estimated API inference cost calculation.
- **Interactive DAG Animation**: Visual pulsing indicators, active glow states, and edge flow animations that reflect live execution state.

### 3. Share & Export Workflows
- **JSON Import / Export**: Download any workflow as a `.json` definition, or upload a JSON file to instantly load and run it.
- **Multi-Format Export**: Export execution outputs as structured Markdown, Plaintext, or JSON bundles, or save directly to server staging folders.
- **Verification Certificates**: Issue cryptographically committed execution certificates for mission-critical sign-offs.

### 4. Model Context Protocol (MCP) Tool Integration
- **Universal Transports**: Supports both local `stdio` subprocesses and remote `http` streaming MCP connectors.
- **Dynamic Tool Discovery**: Query live MCP endpoints to inspect registered tools, parameters, and documentation.
- **Node-Level Allowlisting**: Selectively attach specific MCP tools to individual agents in your workflow.

### 5. Sandboxed Code Execution & Human Approval Gate
- **AST Security Validation**: Analyzes generated Python scripts before execution, blocking dangerous imports (`os`, `sys`, `socket`, `subprocess`) and forbidden calls (`eval`, `exec`, `open`).
- **Human-in-the-Loop (Man-in-the-Middle) Gate**: The workflow automatically pauses when code execution is requested. The operator can view the agent's intent, edit the script in-browser, and choose to approve or reject the run.
- **Governance Sign-Off Gates**: Native Google ADK `RequestInput` integration allows workflows to pause for managerial or technical approval with full rationale logging.

---

## Repository Structure

```text
.
├── external_net_mcp.py       # Reference FastMCP service demonstrating external MCP tools
├── index.html                # Single-page visual control plane & interactive DAG console
├── LICENSE                   # PolyForm Noncommercial License 1.0.0
├── mcp_servers.json          # Configuration registry for external MCP connectors
├── agent_studio/             # Core multi-agent orchestration package
│   ├── agent.py              # Google ADK workflow compiler, node runners & guardrails
│   ├── catalog.py            # Built-in workflows, topology databases & model pricing
│   ├── sandbox_and_mcp.py    # MCP tool discovery, execution & secure Python sandbox
│   ├── workflow_generator.py # Natural language prompt-to-DAG synthesis engine
│   └── .env.example          # Environment variables template
├── README.md                 # Project documentation
├── requirements.txt          # Python dependencies
├── server.py                 # FastAPI backend server with SSE streaming & REST APIs
├── static/                   # Static UI assets & interactive visualizers
│   ├── ai_generator.js       # Natural language workflow generation UI logic
│   ├── export_final.js       # Output export & report staging logic
│   ├── mcp_sandbox.js        # MCP server manager and sandbox testing UI
│   ├── pro_ux.css            # Extended visual styling
│   ├── pro_ux.js             # Extended UI interaction handling
│   ├── ux.css                # Base UI styles
│   ├── ux.js                 # Base UI interaction handling
│   ├── viz.css               # Interactive DAG visualizer styling
│   └── viz.js                # DAG layout and rendering engine
├── up.py                     # Convenience runner script
└── workflows/                # Ready-to-run multi-agent workflow definitions (JSON)
    ├── fast_circuit_opex_triage.json
    ├── isp_core_change_control.json
    ├── isp_ftth_bng_cutover.json
    ├── isp_peering_ddos_triage.json
    ├── isp_sandbox_and_mcp_deep_audit.json
    ├── isp_transit_opex_triage.json
    ├── netpulse_noc_change_control.json
    └── noc_bgp_incident_triage.json
```

---

## Getting Started

### Prerequisites

- **Python 3.11+**
- A **Google Gemini API Key** (from [Google AI Studio](https://aistudio.google.com/)) or a **Google Cloud Vertex AI** project.

### Installation

1. **Clone the repository**:
   ```bash
   git clone https://github.com/itbrahmastra/agent-studio.git
   cd agent-studio
   ```

2. **Create and activate a virtual environment**:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   # On Windows: .venv\Scripts\activate
   ```

3. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure environment variables**:
   Copy the example `.env` file and supply your credentials:
   ```bash
   cp agent_studio/.env.example agent_studio/.env
   ```

   - **Using Google AI Studio**:
     ```env
     GOOGLE_GENAI_USE_VERTEXAI=FALSE
     GOOGLE_API_KEY=your-gemini-api-key
     ADK_MODEL=gemini-2.5-flash
     ```
   - **Using Google Cloud Vertex AI**:
     ```env
     GOOGLE_GENAI_USE_VERTEXAI=TRUE
     GOOGLE_CLOUD_PROJECT=your-gcp-project-id
     GOOGLE_CLOUD_LOCATION=us-central1
     ADK_MODEL=gemini-2.5-flash
     ```

---

## Running the Application

### 1. Start the Agent Studio Web Control Plane

Run using `uvicorn`:
```bash
uvicorn server:app --reload --port 8000
```
Or use the convenience launcher:
```bash
python up.py
```

Open your browser and navigate to:
```text
http://localhost:8000
```

### 2. (Optional) Run the Reference External MCP Server

To test live Model Context Protocol (MCP) integrations:
```bash
python external_net_mcp.py
```
This starts an MCP service on `http://127.0.0.1:8765/sse` that can be queried and orchestrated directly from Agent Studio's **MCP & Sandbox** panel.

---

## Built-In Workflows & Examples

Agent Studio includes rich example workflows that demonstrate various multi-agent patterns:

| Workflow Name | Multi-Agent Pattern | Description |
| :--- | :--- | :--- |
| **Newton's 3 Laws** | Parallel Fan-Out + JoinNode + ASCII Art | 9-node workflow with parallel law explainers, real-world examples, a JoinNode barrier, and an ASCII synthesizer. |
| **Sandbox & MCP Deep Audit** | Tool Integration + HITL Sandbox | Discovers tools from external MCP servers, generates Python validation scripts, and pauses for human approval. |
| **ISP Core Change Control** | Hybrid 7-Stage Pipeline + HITL | Multi-stage enterprise engineering DAG with topology analysis, RPKI/SLA audits, path remediation, and approval gate. |
| **FTTH BNG Cutover** | Parallel Access Cutover | Coordinates subscriber migration between broadband network gateways with zero session disruption. |
| **Peering DDoS Triage** | Security & Incident Response | Detects transit anomalies, engages mitigation scrubbing centers, and calculates cost impacts. |
| **Transit OPEX Optimization** | Financial Engineering | Compares transit providers, calculates annual OPEX savings, and verifies SLA margins. |

---

## Citing Agent Studio

If you use Agent Studio in your research or projects, please cite us:

```bibtex
@misc{agentstudio2026,
  title={{Agent Studio: Multi-Agent Workflow Orchestration and Visual Control Plane}},
  author={itbrahmastra},
  year={2026},
  howpublished={\url{https://github.com/itbrahmastra/agent-studio}},
  url={https://github.com/itbrahmastra/agent-studio}
}
```

---

## License

This project is licensed under the **PolyForm Noncommercial License 1.0.0** ([LICENSE](LICENSE)).

### Non-Commercial Use Only

- **Permitted**: Personal projects, educational use, academic research, evaluation, testing, and non-commercial demonstration.
- **Prohibited**: Any commercial use, for-profit operation, hosting as a paid service, selling, licensing, or incorporating into commercial software without prior written authorization from the copyright holder.

For questions, commercial licensing inquiries, or feedback:
- **Author**: itbrahmastra
- **Email**: [itbrahmastra@gmail.com](mailto:itbrahmastra@gmail.com)
