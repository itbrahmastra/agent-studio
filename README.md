# Agent Studio · NetPulse Control Plane

[![License: PolyForm Noncommercial 1.0.0](https://img.shields.io/badge/License-PolyForm%20Noncommercial%201.0.0-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![Google ADK 2.0](https://img.shields.io/badge/Google%20ADK-2.0-brightgreen.svg)](https://github.com/google/agent-development-kit)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688.svg)](https://fastapi.tiangolo.com)

**Agent Studio (NetPulse Control Plane)** is an autonomous ISP Network Operations Center (NOC) and Network Engineering multi-agent workflow orchestration platform. Powered by **Google Agent Development Kit (ADK 2.0)** and **FastAPI**, it provides an interactive visual control plane for designing, evaluating, testing, and executing mission-critical autonomous network workflows with strict policy guardrails.

---

## Key Highlights

- **Multi-Agent Directed Acyclic Graph (DAG) Engine**: Orchestrate multi-stage workflows with sequential, parallel, and fan-out/join dependencies.
- **Automated ISP Engineering & Risk Assessment**:
  - **Topology & Blast Radius Analysis**: Real-time traffic, peering, and downstream impact calculation.
  - **Compliance & Protocol Validation**: Automated BGP, RPKI, route hijacking, and SLA margin validation.
  - **Financial Impact Modeling**: OPEX cost delta and outage penalty projection.
  - **Automated Remediation & MOP**: Method of Procedure generation with pre/post-check scripts and rollback configurations.
- **Human-in-the-Loop & Policy Guardrails**:
  - Pre-tool validation enforcing change identifiers and format policies.
  - Change Advisory Board (CAB) approval gating before high-impact configuration commits.
  - Cryptographic verification certificate generation.
- **Model Context Protocol (MCP) & Python Sandbox**:
  - Dynamic discovery and runtime tool invocation across external MCP servers.
  - Isolated Python sandbox for mathematical verification, latency simulations, and SLA checks.
- **Natural Language Workflow Synthesizer**:
  - Generate full multi-stage DAG configurations directly from natural language engineering prompts.
- **Real-Time Observability & Telemetry**:
  - Live Server-Sent Events (SSE) streaming per workflow stage.
  - Comprehensive token consumption, wall-clock latency, and model inference cost metrics.
  - Current vs. Proposed network state visual diffing.
  - Export capabilities for MOP markdown, full run logs, and signed JSON audit packages.

---

## Repository Structure

```text
.
├── external_net_mcp.py       # Reference FastMCP service for external network tools
├── index.html                # Single-page visual control plane & interactive DAG console
├── LICENSE                   # PolyForm Noncommercial License 1.0.0
├── mcp_servers.json          # Configuration file for external MCP servers
├── plm_eco_demo/             # Core multi-agent orchestration package
│   ├── agent.py              # Google ADK workflow compiler, node runners & guardrails
│   ├── catalog.py            # Network topology, mock DBs, starter workflows & pricing models
│   ├── sandbox_and_mcp.py    # MCP tool discovery, execution & secure Python sandbox
│   ├── workflow_generator.py # Natural language prompt-to-DAG synthesis engine
│   └── .env.example          # Environment variables template
├── README.md                 # Project documentation
├── requirements.txt          # Python dependencies
├── server.py                 # FastAPI backend server with SSE streaming & REST APIs
├── static/                   # Static UI assets & interactive visualizers
│   ├── ai_generator.js       # Natural language workflow generation UI logic
│   ├── export_final.js       # MOP, certificate, and audit bundle export logic
│   ├── mcp_sandbox.js        # MCP server manager and sandbox testing UI
│   ├── pro_ux.css            # Extended visual styling
│   ├── pro_ux.js             # Extended UI interaction handling
│   ├── ux.css                # Base UI styles
│   ├── ux.js                 # Base UI interaction handling
│   ├── viz.css               # Interactive DAG visualizer styling
│   └── viz.js                # DAG layout and rendering engine
├── up.py                     # Convenience runner script
└── workflows/                # Ready-to-run ISP and NOC operational workflows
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
   cp plm_eco_demo/.env.example plm_eco_demo/.env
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

## Built-In Workflows

| Workflow Name | Focus Area | Description |
| :--- | :--- | :--- |
| **ISP Core Change Control** | Backbone Engineering | Validates 400G core router migration, calculates blast radius, audits RPKI/SLA compliance, and drafts certified MOP. |
| **FTTH BNG Cutover** | Access Network | Manages subscriber migration between Broadband Network Gateways (BNG) with zero session disruption. |
| **Peering DDoS Triage** | Security & Transit | Detects transit anomalies, engages scrubbing centers, and calculates mitigation costs. |
| **NOC BGP Incident Triage** | Route Health | Diagnoses routing leaks, flapping BGP sessions, and invalid route origin authorizations. |
| **Transit OPEX Optimization** | Financial Engineering | Compares transit providers, calculates annual OPEX savings, and verifies SLA margins. |
| **Sandbox & MCP Deep Audit** | Extensibility | Runs Python sandbox calculations and executes queries across connected MCP tools. |

---

## License

This project is licensed under the **PolyForm Noncommercial License 1.0.0** ([LICENSE](LICENSE)).

### Non-Commercial Use Only

- **Permitted**: Personal projects, educational use, academic research, evaluation, testing, and non-commercial demonstration.
- **Prohibited**: Any commercial use, for-profit operation, hosting as a paid service, selling, licensing, or incorporating into commercial software without prior written authorization from the copyright holder.

For questions, commercial licensing inquiries, or feedback:
- **Author**: itbrahmastra
- **Email**: [itbrahmastra@gmail.com](mailto:itbrahmastra@gmail.com)
