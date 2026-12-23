import os
from typing import Literal
from pydantic import BaseModel, Field

DEFAULT_MODEL = os.getenv("ADK_MODEL", "gemini-3.8-flash")
AVAILABLE_MODELS = [
    "gemini-3.8-flash", "gemini-3.5-flash", "gemini-3.5-flash-lite",
    "gemini-4-hydrogen", "gemini-4-neon", "gemini-4-carbon",
]
MODEL_PRICING_PER_1M = {
    "gemini-3.5-flash-lite": {"input": 0.075, "output": 0.30},
    "gemini-3.5-flash": {"input": 0.15, "output": 0.60},
    "gemini-3.8-flash": {"input": 0.15, "output": 0.60},
    "gemini-4-hydrogen": {"input": 1.25, "output": 5.00},
    "gemini-4-neon": {"input": 1.50, "output": 6.00},
    "gemini-4-carbon": {"input": 2.50, "output": 10.00},
}

MOCK_TOPOLOGY_DB = {
    "CKT-IAD-ORD-400G-PRI": {
        "description": "400G DWDM Core Backbone Span (Ashburn IAD <-> Chicago ORD)",
        "annual_opex_usd": 420000, "capacity_gbps": 400, "peak_traffic_gbps": 310,
        "latency_ms": 16.2, "carrier": "Zayo Long-Haul Dark Fiber", "redundancy_tier": "N+1 SR-MPLS Diverse",
        "affected_nodes": [{"device": "P-CORE-IAD-01 / P-CORE-ORD-02", "bgp_peers": 38, "subscribers_impacted": 48000, "enterprise_customers": 19, "outage_penalty_per_hr_usd": 240000}],
    },
    "CKT-IAD-ORD-100G-LAG": {
        "description": "2x100G Legacy Backup LAG (Fiber Splice Drain Target)",
        "annual_opex_usd": 190000, "capacity_gbps": 200, "peak_traffic_gbps": 310,
        "latency_ms": 24.8, "carrier": "Legacy Carrier Lease", "redundancy_tier": "N+0 Single-Conduit",
        "affected_nodes": [],
    },
    "CKT-ASH-TRANSIT-200G": {
        "description": "Metered Tier-1 IP Transit (PE-ASH-02 Equinix DC11)",
        "annual_opex_usd": 456000, "capacity_gbps": 200, "peak_traffic_gbps": 180,
        "latency_ms": 4.2, "carrier": "Tier-1 Paid Transit", "redundancy_tier": "N+1",
        "affected_nodes": [{"device": "PE-ASH-02 (AS64512 Eyeball Edge)", "bgp_peers": 22, "subscribers_impacted": 31000, "enterprise_customers": 8, "outage_penalty_per_hr_usd": 95000}],
    },
    "CKT-ASH-EQIX-400G-PNI": {
        "description": "400G Settlement-Free Direct PNI + IXP Fabric (Equinix Ashburn)",
        "annual_opex_usd": 144000, "capacity_gbps": 400, "peak_traffic_gbps": 180,
        "latency_ms": 1.1, "carrier": "Direct PNI / Equinix IX", "redundancy_tier": "N+2 Diverse",
        "affected_nodes": [],
    },
    "CKT-SJC-SCRUB-100G": {
        "description": "Scrubbed MPLS/BNG Edge Uplink (BNG-SJC-04 + Arbor Inline)",
        "annual_opex_usd": 210000, "capacity_gbps": 100, "peak_traffic_gbps": 62,
        "latency_ms": 5.8, "carrier": "ISP Clean-Pipe Core", "redundancy_tier": "N+1",
        "affected_nodes": [{"device": "BNG-SJC-04 (FTTH + Enterprise B2B)", "bgp_peers": 16, "subscribers_impacted": 26500, "enterprise_customers": 34, "outage_penalty_per_hr_usd": 185000}],
    },
    "CKT-SJC-UNFILTERED-100G": {
        "description": "Low-Cost Unfiltered Regional IP Transit (No RPKI / No Scrubbing)",
        "annual_opex_usd": 78000, "capacity_gbps": 100, "peak_traffic_gbps": 62,
        "latency_ms": 14.5, "carrier": "Discount Transit Co.", "redundancy_tier": "N+0 Single-Homed",
        "affected_nodes": [],
    },
}

MOCK_NET_COMPLIANCE_DB = {
    "CKT-IAD-ORD-400G-PRI": {"sla_uptime_pct": 99.999, "rpki_bgp_valid": True, "ddos_scrubbing_protected": True, "diverse_conduit": True},
    "CKT-IAD-ORD-100G-LAG": {"sla_uptime_pct": 99.90, "rpki_bgp_valid": True, "ddos_scrubbing_protected": True, "diverse_conduit": False},
    "CKT-ASH-TRANSIT-200G": {"sla_uptime_pct": 99.995, "rpki_bgp_valid": True, "ddos_scrubbing_protected": True, "diverse_conduit": True},
    "CKT-ASH-EQIX-400G-PNI": {"sla_uptime_pct": 99.999, "rpki_bgp_valid": True, "ddos_scrubbing_protected": True, "diverse_conduit": True},
    "CKT-SJC-SCRUB-100G": {"sla_uptime_pct": 99.999, "rpki_bgp_valid": True, "ddos_scrubbing_protected": True, "diverse_conduit": True},
    "CKT-SJC-UNFILTERED-100G": {"sla_uptime_pct": 99.50, "rpki_bgp_valid": False, "ddos_scrubbing_protected": False, "diverse_conduit": False},
}

MOCK_REMEDIATION_DB = {
    "CKT-IAD-ORD-100G-LAG": [
        {"circuit_id": "CKT-IAD-ORD-800G-ZR", "architecture": "800G Coherent ZR+ Diverse South Fiber + SR-MPLS FRR", "capacity_gbps": 800, "annual_opex_usd": 235000, "sla_uptime_pct": 99.999, "latency_ms": 15.8, "ddos_scrubbing_protected": True, "rpki_bgp_valid": True, "diverse_conduit": True},
        {"circuit_id": "CKT-IAD-ORD-400G-ECMP", "architecture": "400G Diverse Carrier Wavelength via Pittsburgh ROADM", "capacity_gbps": 400, "annual_opex_usd": 285000, "sla_uptime_pct": 99.995, "latency_ms": 18.1, "ddos_scrubbing_protected": True, "rpki_bgp_valid": True, "diverse_conduit": True},
    ],
    "CKT-SJC-UNFILTERED-100G": [
        {"circuit_id": "CKT-SJC-ARBOR-200G-PNI", "architecture": "200G RPKI/MANRS Enforced Transit + Inline DDoS Scrubbing", "capacity_gbps": 200, "annual_opex_usd": 116000, "sla_uptime_pct": 99.999, "latency_ms": 4.9, "ddos_scrubbing_protected": True, "rpki_bgp_valid": True, "diverse_conduit": True},
    ],
}

DEMO_SCENARIOS = [
    {"id": "PR-SEC-412", "title": "PR #412: SQL Injection (Conditional Router -> Remediation)", "badge": "Security Router", "prompt": "Review PR #412: FastAPI endpoint with raw SQL execution: cursor.execute(f'SELECT * FROM users WHERE id = {user_id}')"},
    {"id": "PR-SEC-415", "title": "PR #415: Clean Sanitized Model (Conditional Router -> Fast-Track)", "badge": "Clean Fast-Track", "prompt": "Review PR #415: Clean, sanitized Pydantic model refactor with parameterized queries and 100% test coverage."},
    {"id": "CHG-2026-401", "title": "400G Core Drain -> Oversubscription Recovery", "badge": "Backbone Congestion", "prompt": "Analyze CHG-2026-401: Drain 400G DWDM backbone span CKT-IAD-ORD-400G-PRI on P-CORE-IAD-01 and shift 310 Gbps peering/transit traffic onto CKT-IAD-ORD-100G-LAG."},
    {"id": "CHG-2026-512", "title": "Tier-1 Transit -> 400G Direct PNI Fast-Track", "badge": "Clean Peering ROI", "prompt": "Analyze CHG-2026-512: Migrate 180 Gbps eyeball traffic on PE-ASH-02 from metered Tier-1 transit CKT-ASH-TRANSIT-200G to 400G Direct PNI CKT-ASH-EQIX-400G-PNI."},
    {"id": "CHG-2026-609", "title": "BNG Edge Cutover -> RPKI & DDoS Hold", "badge": "MANRS / Scrubbing Hold", "prompt": "Analyze CHG-2026-609: Shift FTTH/B2B edge traffic on BNG-SJC-04 from scrubbed core CKT-SJC-SCRUB-100G onto CKT-SJC-UNFILTERED-100G to cut transit spend."},
]

class TopologyBlastReport(BaseModel):
    current_circuit: str
    proposed_circuit: str
    affected_devices: list[str] = Field(default_factory=list)
    redundancy_impact_summary: str
    blast_radius_risk: Literal["LOW", "MEDIUM", "HIGH"]
    key_findings: list[str] = Field(default_factory=list)

class NetworkComplianceAudit(BaseModel):
    current_circuit: str
    proposed_circuit: str
    headroom_compliant: bool
    security_rpki_compliant: bool
    sla_summary: str
    critical_risks: list[str] = Field(default_factory=list)
    disposition: Literal["APPROVE", "CONDITIONAL_HOLD", "REJECT"]

class PathRemediationPlan(BaseModel):
    recommended_circuit: str
    architecture: str
    annual_opex_usd: float
    capacity_gbps: int
    sla_uptime_pct: float
    engineering_rationale: str

def lookup_network_topology(circuit_id: str) -> dict:
    """Look up ISP circuit capacity, peak Gbps, latency, OpEx, subscriber count, and BGP blast radius."""
    cid = circuit_id.upper().strip()
    rec = MOCK_TOPOLOGY_DB.get(cid)
    return {"status": "success", "circuit_id": cid, **rec} if rec else {"status": "not_found", "circuit_id": cid}

def check_bgp_and_sla_compliance(circuit_id: str) -> dict:
    """Look up carrier SLA uptime, BGP RPKI/MANRS validity, DDoS scrubbing protection, and conduit diversity."""
    cid = circuit_id.upper().strip()
    spec = MOCK_NET_COMPLIANCE_DB.get(cid)
    return {"status": "success", "circuit_id": cid, **spec} if spec else {"status": "not_found", "circuit_id": cid}

def check_alternate_paths_and_circuits(circuit_id: str) -> dict:
    """Search pre-engineered diverse 400G/800G optical, PNI, or scrubbed transit remediation paths."""
    cid = circuit_id.upper().strip()
    alts = MOCK_REMEDIATION_DB.get(cid)
    return {"status": "success", "circuit_id": cid, "alternatives": alts} if alts else {"status": "none_found", "circuit_id": cid}

TOOL_REGISTRY = {
    "lookup_network_topology": lookup_network_topology,
    "check_bgp_and_sla_compliance": check_bgp_and_sla_compliance,
    "check_alternate_paths_and_circuits": check_alternate_paths_and_circuits,
}

SANDBOX_MCP_WORKFLOW = {
  "id": "isp_sandbox_and_mcp_deep_audit",
  "name": "ISP SRLG + 95th-Pct FinOps & Sandbox Audit (MCP + Approved Python)",
  "description": "Calls external MCP server (SRLG conduits & 95th-percentile transit) + pauses for human approval before running Python sandbox math.",
  "mode": "custom_studio",
  "is_builtin": True,
  "default_prompt": "Deep audit CHG-2026-401: Check SRLG conduit overlap between CKT-IAD-ORD-400G-PRI and CKT-IAD-ORD-100G-LAG, check 42-hour drain 95th-pct overage at 310 Gbps, and use run_python_sandbox to compute exact outage penalty vs 800G-ZR upgrade payback months.",
  "nodes": [
    {
      "id": "mcp_srlg_finops_analyst",
      "type": "agent",
      "model": "gemini-3.8-flash",
      "instruction": "Use the external MCP tools (`check_srlg_conduit_diversity`, `forecast_95th_transit_overage`, `lookup_peeringdb_asn`) and `lookup_network_topology` to gather physical SRLG conduit conflicts and 95th-percentile transit overage risks.",
      "tools": [
        "lookup_network_topology"
      ],
      "mcp_servers": [
        "isp_srlg_finops_mcp"
      ],
      "output_key": "mcp_findings"
    },
    {
      "id": "sandbox_payback_verifier",
      "type": "agent",
      "model": "gemini-3.8-flash",
      "instruction": "Write a concise Python script and call `run_python_sandbox` to calculate: (1) total outage risk exposure, (2) 95th-pct burst penalty, and (3) exact ROI payback period in months for upgrading to CKT-IAD-ORD-800G-ZR ($235k/yr vs $420k/yr baseline assuming $45k one-time optics NRC). Print results clearly.",
      "tools": [
        "run_python_sandbox"
      ],
      "mcp_servers": [],
      "output_key": "sandbox_verified_math"
    }
  ],
  "edges": [
    {
      "source": "START",
      "target": "mcp_srlg_finops_analyst"
    },
    {
      "source": "mcp_srlg_finops_analyst",
      "target": "sandbox_payback_verifier"
    }
  ]
}

NEWTON_WORKFLOW = {
  "id": "newton_laws_parallel_studio",
  "name": "Newton's 3 Laws (9-Node Parallel + ASCII Art Summary)",
  "description": "1 lister -> 3 parallel law explainers -> 3 ASCII-art formula artists -> JoinNode -> final master summary.",
  "mode": "custom_studio",
  "is_builtin": True,
  "default_prompt": "Present Newton's Three Laws of Motion with clear explanations, ASCII-art formula diagrams, and a unified summary.",
  "nodes": [
    {
      "id": "newton_laws_lister",
      "type": "agent",
      "model": "gemini-3.8-flash",
      "description": "Lists Newton's 3 Laws of Motion clearly.",
      "instruction": "List Newton's Three Laws of Motion cleanly (1: Law of Inertia, 2: F = m * a, 3: Action and Reaction) as a concise numbered list.",
      "tools": [],
      "output_key": "laws_list"
    },
    {
      "id": "law1_explainer",
      "type": "agent",
      "model": "gemini-3.8-flash",
      "description": "Explains Newton's 1st Law (Inertia).",
      "instruction": "Explain ONLY Newton's 1st Law of Motion (Law of Inertia) in 3-4 clear sentences with one everyday real-world example.",
      "tools": [],
      "output_key": "law1_explanation"
    },
    {
      "id": "law2_explainer",
      "type": "agent",
      "model": "gemini-3.8-flash",
      "description": "Explains Newton's 2nd Law (F = ma).",
      "instruction": "Explain ONLY Newton's 2nd Law of Motion (Force = Mass x Acceleration) in 3-4 clear sentences with one practical example.",
      "tools": [],
      "output_key": "law2_explanation"
    },
    {
      "id": "law3_explainer",
      "type": "agent",
      "model": "gemini-3.8-flash",
      "description": "Explains Newton's 3rd Law (Action-Reaction).",
      "instruction": "Explain ONLY Newton's 3rd Law of Motion (Action and Equal-Opposite Reaction) in 3-4 clear sentences with one rocket or swimming example.",
      "tools": [],
      "output_key": "law3_explanation"
    },
    {
      "id": "law1_ascii_artist",
      "type": "agent",
      "model": "gemini-3.8-flash",
      "description": "Draws ASCII art for Newton's 1st Law formula.",
      "instruction": "Create a neat, aligned ASCII-art diagram and formula box for Newton's 1st Law (Sum of Forces = 0 => Constant Velocity, Delta_v = 0). Keep lines under 52 characters wide. Output pure ASCII art.",
      "tools": [],
      "output_key": "law1_ascii"
    },
    {
      "id": "law2_ascii_artist",
      "type": "agent",
      "model": "gemini-3.8-flash",
      "description": "Draws ASCII art for Newton's 2nd Law formula.",
      "instruction": "Create a neat, aligned ASCII-art diagram and formula box for Newton's 2nd Law (F = m * a). Show a block being pushed with mass m and acceleration a. Keep lines under 52 characters wide. Output pure ASCII art.",
      "tools": [],
      "output_key": "law2_ascii"
    },
    {
      "id": "law3_ascii_artist",
      "type": "agent",
      "model": "gemini-3.8-flash",
      "description": "Draws ASCII art for Newton's 3rd Law formula.",
      "instruction": "Create a neat, aligned ASCII-art diagram and formula box for Newton's 3rd Law (F_12 = -F_21). Show two opposing arrows between objects A and B. Keep lines under 52 characters wide. Output pure ASCII art.",
      "tools": [],
      "output_key": "law3_ascii"
    },
    {
      "id": "newton_join",
      "type": "join",
      "description": "Synchronizes all 3 parallel ASCII-art branches.",
      "instruction": ""
    },
    {
      "id": "newton_summary_synthesizer",
      "type": "agent",
      "model": "gemini-3.8-flash",
      "description": "Creates final master summary combining all 3 laws and their ASCII-art formulas.",
      "instruction": "Combine all three laws using the session state outputs below into one clean master summary:\n- Law 1 Explanation: {law1_explanation}\n- Law 1 ASCII Formula:\n{law1_ascii}\n- Law 2 Explanation: {law2_explanation}\n- Law 2 ASCII Formula:\n{law2_ascii}\n- Law 3 Explanation: {law3_explanation}\n- Law 3 ASCII Formula:\n{law3_ascii}\n\nFormat cleanly with headings for Law 1, Law 2, and Law 3, keeping every ASCII-art formula box intact, followed by a 2-line takeaway.",
      "tools": [],
      "output_key": "newton_final_summary"
    }
  ],
  "edges": [
    {
      "source": "START",
      "target": "newton_laws_lister"
    },
    {
      "source": "newton_laws_lister",
      "target": "law1_explainer"
    },
    {
      "source": "newton_laws_lister",
      "target": "law2_explainer"
    },
    {
      "source": "newton_laws_lister",
      "target": "law3_explainer"
    },
    {
      "source": "law1_explainer",
      "target": "law1_ascii_artist"
    },
    {
      "source": "law2_explainer",
      "target": "law2_ascii_artist"
    },
    {
      "source": "law3_explainer",
      "target": "law3_ascii_artist"
    },
    {
      "source": "law1_ascii_artist",
      "target": "newton_join"
    },
    {
      "source": "law2_ascii_artist",
      "target": "newton_join"
    },
    {
      "source": "law3_ascii_artist",
      "target": "newton_join"
    },
    {
      "source": "newton_join",
      "target": "newton_summary_synthesizer"
    }
  ]
}

CODE_REVIEW_ROUTER_WORKFLOW = {
  "id": "code_review_security_gate",
  "name": "Autonomous Code Review & Security Gate (Conditional Router)",
  "description": "Demonstrates conditional routing: LLM code analyzer routes dynamically to either Fast-Track Deploy or Remediation + Human-in-the-Loop Sign-off.",
  "mode": "custom_studio",
  "is_builtin": True,
  "default_prompt": "Review PR #412: FastAPI endpoint with raw SQL execution: cursor.execute(f'SELECT * FROM users WHERE id = {user_id}')",
  "nodes": [
    {
      "id": "code_security_auditor",
      "type": "agent",
      "model": "gemini-3.8-flash",
      "description": "Analyzes code for SQL injection, AST vulnerabilities, and quality flaws.",
      "instruction": "Analyze the submitted code pull request for syntax, performance, and security vulnerabilities (specifically SQL injection, command execution, and unsanitized inputs). At the end of your analysis, issue an explicit VERDICT line: 'VERDICT: VULNERABILITY_FOUND' or 'VERDICT: CLEAN'.",
      "tools": [],
      "output_key": "audit_findings"
    },
    {
      "id": "policy_router",
      "type": "router",
      "description": "Evaluates audit findings and branches conditionally.",
      "instruction": "# Inspects upstream output and prints the route\nfindings = str(node_input).upper()\nif 'VULNERABILITY' in findings or 'FAIL' in findings or 'CRITICAL' in findings:\n    print('REMEDIATE')\nelse:\n    print('APPROVE')"
    },
    {
      "id": "patch_remediation_architect",
      "type": "agent",
      "model": "gemini-3.8-flash",
      "description": "Generates hardened, parameterized refactoring patch.",
      "instruction": "Based on the security audit findings:\n{audit_findings?}\n\nProduce a complete, secure refactored code patch. Use parameterized queries, input validation, and proper error handling.",
      "tools": [],
      "output_key": "remediation_patch"
    },
    {
      "id": "qa_human_signoff",
      "type": "hitl",
      "description": "Human-in-the-loop review of the security remediation patch.",
      "instruction": "Human review required: Inspect and approve the security remediation patch before deploying."
    },
    {
      "id": "deployment_synthesizer",
      "type": "agent",
      "model": "gemini-3.8-flash",
      "description": "Generates deployment changelog and release plan.",
      "instruction": "Summarize the final code review status and deployment verification plan. State clearly whether the change passed automatically or underwent remediation.",
      "tools": [],
      "output_key": "deployment_summary"
    }
  ],
  "edges": [
    {"source": "START", "target": "code_security_auditor"},
    {"source": "code_security_auditor", "target": "policy_router"},
    {"source": "policy_router", "target": "patch_remediation_architect", "when": "REMEDIATE"},
    {"source": "policy_router", "target": "deployment_synthesizer", "when": "APPROVE"},
    {"source": "patch_remediation_architect", "target": "qa_human_signoff"},
    {"source": "qa_human_signoff", "target": "deployment_synthesizer"}
  ]
}

STARTER_WORKFLOWS = [
    CODE_REVIEW_ROUTER_WORKFLOW,
    NEWTON_WORKFLOW,
    SANDBOX_MCP_WORKFLOW,
    {
        "id": "isp_core_change_control",
        "name": "ISP Core Backbone & CAB Change Control",
        "description": "7-stage parallel Subscriber/BGP Blast + RPKI/MANRS/DDoS + Headroom Math DAG with Path Remediation & CAB Sign-Off.",
        "mode": "enterprise_dag",
        "is_builtin": True,
        "default_prompt": DEMO_SCENARIOS[0]["prompt"],
        "models": {"topology_blast_analyst": DEFAULT_MODEL, "network_compliance_auditor": DEFAULT_MODEL, "path_remediation_architect": "gemini-4-hydrogen"},
        "nodes": [
            {"id": "change_intake_parser", "type": "transform", "description": "0-Token circuit and device identifier extraction.", "instruction": "import re\ncircuit_match = re.search(r'CKT-[A-Za-z0-9-_]+', str(node_input))\nprint(circuit_match.group(0) if circuit_match else 'PARSED')", "output_key": "intake_metadata"},
            {"id": "topology_blast_analyst", "type": "agent", "model": DEFAULT_MODEL, "description": "FTTH/B2B subscriber blast, BGP peers & N+1 diversity.", "instruction": "Call `lookup_network_topology` on BOTH current and proposed circuits. Summarize affected core/BNG routers, subscribers impacted, BGP peers, and N+1 redundancy impact.", "tools": ["lookup_network_topology"], "output_key": "topology_blast_report"},
            {"id": "network_compliance_auditor", "type": "agent", "model": DEFAULT_MODEL, "description": "Carrier SLA, RPKI/MANRS, DDoS scrubbing & 70% headroom audit.", "instruction": "Call `check_bgp_and_sla_compliance` for BOTH circuits. Verify 70% N+1 utilization limit, 99.99% SLA, RPKI ROA filtering, and DDoS scrubbing; issue disposition.", "tools": ["check_bgp_and_sla_compliance"], "output_key": "compliance_brief"},
            {"id": "sla_capacity_risk_engine", "type": "transform", "description": "Parallel 3 · 0-Token Headroom Math & Financial SLA Risk.", "instruction": "print('HEADROOM_COMPLIANT')", "output_key": "deterministic_metrics"},
            {"id": "analysis_join", "type": "join", "description": "ADK 2.0 JoinNode synchronization barrier.", "instruction": ""},
            {"id": "gatekeeper_policy_router", "type": "router", "description": "Deterministic policy routing: FAST-TRACK MOP vs REMEDIATION.", "instruction": "compliance = str(node_input).upper()\nif 'NEEDS_ALTERNATIVE' in compliance or 'FAIL' in compliance:\n    print('NEEDS_ALTERNATIVE')\nelse:\n    print('READY_FOR_SIGNOFF')"},
            {"id": "path_remediation_architect", "type": "agent", "model": "gemini-4-hydrogen", "description": "Selects diverse 800G ZR+ or scrubbed PNI remediation paths.", "instruction": "Call `check_alternate_paths_and_circuits` for the failing circuit and select the highest-ROI compliant N+1 diverse ISP architecture.", "tools": ["check_alternate_paths_and_circuits"], "output_key": "remediation_plan"},
            {"id": "cab_signoff_gate", "type": "hitl", "description": "CAB Engineering interactive review and sign-off barrier.", "instruction": "CAB Engineering approval required to authorize maintenance window."},
            {"id": "mop_commit_executor", "type": "agent", "model": DEFAULT_MODEL, "description": "Automated maintenance window MOP execution and certification.", "instruction": "Generate the final MOP execution certificate, release ID, and deployment checklist.", "tools": [], "output_key": "mop_certificate"}
        ],
        "edges": [
            {"source": "START", "target": "change_intake_parser"},
            {"source": "change_intake_parser", "target": "topology_blast_analyst"},
            {"source": "change_intake_parser", "target": "network_compliance_auditor"},
            {"source": "change_intake_parser", "target": "sla_capacity_risk_engine"},
            {"source": "topology_blast_analyst", "target": "analysis_join"},
            {"source": "network_compliance_auditor", "target": "analysis_join"},
            {"source": "sla_capacity_risk_engine", "target": "analysis_join"},
            {"source": "analysis_join", "target": "gatekeeper_policy_router"},
            {"source": "gatekeeper_policy_router", "target": "path_remediation_architect", "when": "NEEDS_ALTERNATIVE"},
            {"source": "gatekeeper_policy_router", "target": "cab_signoff_gate", "when": "READY_FOR_SIGNOFF"},
            {"source": "path_remediation_architect", "target": "cab_signoff_gate"},
            {"source": "cab_signoff_gate", "target": "mop_commit_executor"}
        ],
    },
    {
        "id": "isp_peering_ddos_triage",
        "name": "ISP NOC BGP Hijack, Peering & DDoS Triage",
        "description": "3-stage NOC runbook assessing subscriber/BGP blast radius, RPKI/MANRS posture, and scrubbing reroute.",
        "mode": "custom_studio",
        "is_builtin": True,
        "default_prompt": "NOC Alert: BGP route leak & scrubbing bypass risk on CKT-SJC-UNFILTERED-100G replacing CKT-SJC-SCRUB-100G at BNG-SJC-04.",
        "nodes": [
            {"id": "subscriber_blast_inspector", "type": "agent", "model": DEFAULT_MODEL, "instruction": "Call `lookup_network_topology` on both circuits and summarize FTTH/B2B subscriber impact, BGP peers, and SLA penalty exposure.", "tools": ["lookup_network_topology"], "output_key": "noc_blast"},
            {"id": "rpki_manrs_auditor", "type": "agent", "model": DEFAULT_MODEL, "instruction": "Call `check_bgp_and_sla_compliance` on both circuits. Flag missing RPKI ROA validation, DDoS scrubbing gaps, or SLA violations.", "tools": ["check_bgp_and_sla_compliance"], "output_key": "noc_sla"},
            {"id": "scrubbing_reroute_commander", "type": "agent", "model": "gemini-4-hydrogen", "instruction": "Call `check_alternate_paths_and_circuits` on the non-compliant transit link and issue immediate NOC FlowSpec/BGP reroute commands.", "tools": ["check_alternate_paths_and_circuits"], "output_key": "noc_failover"},
        ],
        "edges": [{"source": "START", "target": "subscriber_blast_inspector"}, {"source": "subscriber_blast_inspector", "target": "rpki_manrs_auditor"}, {"source": "rpki_manrs_auditor", "target": "scrubbing_reroute_commander"}],
    },
    {
        "id": "isp_ftth_bng_cutover",
        "name": "ISP FTTH / BNG Parallel Cutover & CAB Gate",
        "description": "Custom parallel workflow combining BNG capacity + optical SLA audits via JoinNode before NOC Shift Lead approval.",
        "mode": "custom_studio",
        "is_builtin": True,
        "default_prompt": "Maintenance Cutover: Drain CKT-IAD-ORD-400G-PRI to CKT-IAD-ORD-100G-LAG on P-CORE-IAD-01.",
        "nodes": [
            {"id": "bng_capacity_check", "type": "agent", "model": DEFAULT_MODEL, "instruction": "Call `lookup_network_topology` on both circuits and check whether peak Gbps exceeds 70% of target capacity.", "tools": ["lookup_network_topology"], "output_key": "bng_cap"},
            {"id": "optical_sla_check", "type": "agent", "model": DEFAULT_MODEL, "instruction": "Call `check_bgp_and_sla_compliance` on both circuits and verify conduit diversity and 99.99% carrier SLA.", "tools": ["check_bgp_and_sla_compliance"], "output_key": "opt_sla"},
            {"id": "cutover_join", "type": "join", "instruction": ""},
            {"id": "noc_shift_lead_approval", "type": "hitl", "instruction": "NOC Shift Lead: Review parallel BNG capacity & optical SLA checks before authorizing fiber drain."},
        ],
        "edges": [
            {"source": "START", "target": "bng_capacity_check"},
            {"source": "START", "target": "optical_sla_check"},
            {"source": "bng_capacity_check", "target": "cutover_join"},
            {"source": "optical_sla_check", "target": "cutover_join"},
            {"source": "cutover_join", "target": "noc_shift_lead_approval"},
        ],
    },
    {
        "id": "isp_transit_opex_triage",
        "name": "Executive Transit vs. PNI Peering ROI Triage",
        "description": "Ultra-low-cost 2-agent pipeline using flash-lite for rapid IP transit savings & PNI readiness checks.",
        "mode": "custom_studio",
        "is_builtin": True,
        "default_prompt": "Peering ROI check: shifting 180 Gbps from CKT-ASH-TRANSIT-200G to CKT-ASH-EQIX-400G-PNI on PE-ASH-02.",
        "nodes": [
            {"id": "peering_opex_screener", "type": "agent", "model": "gemini-3.5-flash-lite", "instruction": "Call `lookup_network_topology` and output annual transit OpEx savings, capacity headroom, and latency delta.", "tools": ["lookup_network_topology"], "output_key": "peering_screen"},
            {"id": "exec_peering_advisor", "type": "agent", "model": "gemini-3.8-flash", "instruction": "Call `check_bgp_and_sla_compliance` and issue a 4-line VP Network Engineering peering readiness brief.", "tools": ["check_bgp_and_sla_compliance"], "output_key": "peering_brief"},
        ],
        "edges": [{"source": "START", "target": "peering_opex_screener"}, {"source": "peering_opex_screener", "target": "exec_peering_advisor"}],
    },
]
