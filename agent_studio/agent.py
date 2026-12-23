import json
import re
from datetime import datetime, timezone
from typing import Any
from pydantic import BaseModel
from google.adk import Agent, Context, Event, Workflow
from google.adk.events import RequestInput
from google.adk.tools.tool_context import ToolContext
from google.adk.workflow import JoinNode, START, node

from .sandbox_and_mcp import build_node_mcp_toolsets, run_python_sandbox, _execute_isolated_python
from .catalog import (  # noqa: F401
    AVAILABLE_MODELS, DEFAULT_MODEL, DEMO_SCENARIOS, MOCK_NET_COMPLIANCE_DB,
    MOCK_REMEDIATION_DB, MOCK_TOPOLOGY_DB, MODEL_PRICING_PER_1M, STARTER_WORKFLOWS,
    TOOL_REGISTRY, NetworkComplianceAudit, PathRemediationPlan, TopologyBlastReport,
    check_alternate_paths_and_circuits, check_bgp_and_sla_compliance, lookup_network_topology,
)

TOOL_REGISTRY["run_python_sandbox"] = run_python_sandbox
DEFAULT_WORKFLOW_CONFIG = STARTER_WORKFLOWS[0]

def general_before_tool_guardrail(tool: Any, args: dict[str, Any], tool_context: ToolContext) -> dict | None:
    if tool.name.startswith("commit_") and not tool_context.state.get("human_approved"):
        return {"status": "policy_blocked", "reason": "Commit blocked: missing human approval."}
    checks = list(tool_context.state.get("policy_checks", []))
    checks.append({"tool": tool.name, "args": args, "verdict": "ALLOWED", "timestamp": datetime.now(timezone.utc).isoformat()})
    tool_context.state["policy_checks"] = checks
    return None

def _safe_parse_json(val: Any) -> dict[str, Any]:
    if isinstance(val, BaseModel):
        return val.model_dump()
    if isinstance(val, dict):
        return val
    if isinstance(val, str):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", val.strip(), flags=re.DOTALL).strip()
        try:
            parsed = json.loads(text)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass
    return {}

def _extract_change_entities(prompt: str) -> dict[str, str]:
    chg_m = re.search(r"(CHG-\d{4}-\d{3,4}|INC-\d{4}-\d{3,4})", prompt, re.IGNORECASE)
    ckts = re.findall(r"(CKT-[A-Za-z0-9-]+)", prompt, re.IGNORECASE)
    dev_m = re.search(r"((?:P-CORE|PE|BNG|CR|SW|FW)-[A-Za-z0-9-]+)", prompt, re.IGNORECASE)
    return {
        "change_id": chg_m.group(1).upper() if chg_m else "CHG-ISP-001",
        "current_circuit": ckts[0].upper() if len(ckts) >= 1 else "CKT-IAD-ORD-400G-PRI",
        "proposed_circuit": ckts[1].upper() if len(ckts) >= 2 else "CKT-IAD-ORD-100G-LAG",
        "device_id": dev_m.group(1).upper() if dev_m else "P-CORE-IAD-01",
        "raw_prompt": prompt,
    }

def _compute_network_metrics(chg_ctx: dict[str, str]) -> dict[str, Any]:
    cur_cid, prop_cid = chg_ctx["current_circuit"], chg_ctx["proposed_circuit"]
    cur_topo, prop_topo = MOCK_TOPOLOGY_DB.get(cur_cid, {}), MOCK_TOPOLOGY_DB.get(prop_cid, {})
    prop_comp = MOCK_NET_COMPLIANCE_DB.get(prop_cid, {})
    blast = (cur_topo.get("affected_nodes") or [{}])[0]

    peak_gbps = float(cur_topo.get("peak_traffic_gbps", 100.0))
    prop_cap = max(1.0, float(prop_topo.get("capacity_gbps", 100.0)))
    util_pct = round((peak_gbps / prop_cap) * 100.0, 1)
    headroom_margin_pct = round(70.0 - util_pct, 1)

    cur_opex = float(cur_topo.get("annual_opex_usd", 0.0))
    prop_opex = float(prop_topo.get("annual_opex_usd", 0.0))
    annual_savings = round(cur_opex - prop_opex, 2)
    latency_delta = round(float(prop_topo.get("latency_ms", 0.0)) - float(cur_topo.get("latency_ms", 0.0)), 1)

    sla_pct = float(prop_comp.get("sla_uptime_pct", 99.0))
    rpki_ok = bool(prop_comp.get("rpki_bgp_valid", False))
    ddos_ok = bool(prop_comp.get("ddos_scrubbing_protected", False))
    diverse = bool(prop_comp.get("diverse_conduit", False))
    outage_penalty = int(blast.get("outage_penalty_per_hr_usd", 100000))

    failures = []
    if headroom_margin_pct < 0:
        failures.append(f"Capacity breach: {prop_cid} runs at {util_pct}% (>70% N+1 ceiling, {headroom_margin_pct}% margin)")
    if not diverse:
        failures.append("Diversity violation: single-conduit / N+0 SPOF risk")
    if not ddos_ok or not rpki_ok:
        failures.append("Carrier security violation: missing RPKI ROA filtering or inline DDoS scrubbing")
    if sla_pct < 99.99:
        failures.append(f"SLA breach: {sla_pct}% < 99.99% carrier floor")

    best_alt = None
    for alt in MOCK_REMEDIATION_DB.get(prop_cid, []):
        alt_util = round((peak_gbps / max(1.0, float(alt["capacity_gbps"]))) * 100.0, 1)
        alt_margin = round(70.0 - alt_util, 1)
        if alt_margin >= 0 and alt.get("ddos_scrubbing_protected") and alt.get("rpki_bgp_valid") and alt.get("diverse_conduit"):
            best_alt = {
                **alt,
                "utilization_pct": alt_util,
                "headroom_margin_pct": alt_margin,
                "annual_savings_vs_current_usd": round(cur_opex - float(alt["annual_opex_usd"]), 2),
            }
            break

    return {
        "change_id": chg_ctx["change_id"], "current_circuit": cur_cid, "proposed_circuit": prop_cid,
        "target_device": blast.get("device", chg_ctx["device_id"]),
        "bgp_peers_impacted": int(blast.get("bgp_peers", 0)),
        "subscribers_impacted": int(blast.get("subscribers_impacted", 0)),
        "enterprise_customers": int(blast.get("enterprise_customers", 0)),
        "outage_penalty_per_hr_usd": outage_penalty,
        "peak_traffic_gbps": peak_gbps, "proposed_capacity_gbps": prop_cap, "utilization_pct": util_pct,
        "headroom_margin_pct": headroom_margin_pct,
        "current_annual_opex_usd": cur_opex, "proposed_annual_opex_usd": prop_opex,
        "annual_savings_usd": annual_savings, "latency_delta_ms": latency_delta,
        "sla_uptime_pct": sla_pct, "rpki_bgp_valid": rpki_ok, "ddos_scrubbing_protected": ddos_ok, "diverse_conduit": diverse,
        "redundancy_tier": prop_topo.get("redundancy_tier", "Unknown"),
        "hard_gate_passed": len(failures) == 0, "failure_reasons": failures, "best_deterministic_alternative": best_alt,
    }

@node()
def change_intake_parser(node_input: Any, ctx: Context) -> Event:
    prompt = str(node_input or "")
    chg_ctx = _extract_change_entities(prompt)
    ctx.state.update({"change_context": chg_ctx, "cab_human_approved": False, "policy_checks": []})
    summary = f"ISP Change: {chg_ctx['change_id']} | Current: {chg_ctx['current_circuit']} | Proposed: {chg_ctx['proposed_circuit']} | Node: {chg_ctx['device_id']}\nPrompt: {prompt}"
    return Event(output=summary, state={"change_context": chg_ctx, "cab_human_approved": False})

@node()
def sla_capacity_risk_engine(node_input: Any, ctx: Context) -> dict[str, Any]:
    chg_ctx = ctx.state.get("change_context") or _extract_change_entities(str(node_input or ""))
    metrics = _compute_network_metrics(chg_ctx)
    ctx.state["deterministic_metrics"] = metrics
    return metrics

@node()
def noc_gatekeeper_router(node_input: Any, ctx: Context) -> Event:
    joined = node_input if isinstance(node_input, dict) else {}
    topo_out = _safe_parse_json(joined.get("topology_blast_analyst") or ctx.state.get("topology_blast_report"))
    comp_out = _safe_parse_json(joined.get("network_compliance_auditor") or ctx.state.get("compliance_brief"))
    metrics = ctx.state.get("deterministic_metrics") or joined.get("sla_capacity_risk_engine") or {}
    comp_disp = str(comp_out.get("disposition", "")).upper()
    needs_recovery = (not metrics.get("hard_gate_passed", False)) or (comp_disp in ("REJECT", "CONDITIONAL_HOLD"))
    route = "NEEDS_ALTERNATIVE" if needs_recovery else "READY_FOR_SIGNOFF"
    gatekeeper_summary = {
        "route": route, "hard_gate_passed": bool(metrics.get("hard_gate_passed", False)),
        "llm_compliance_disposition": comp_disp or "UNKNOWN", "failure_reasons": metrics.get("failure_reasons", []),
        "recommended_action": "Triggering Path Remediation Architect for compliant diverse ISP architecture." if needs_recovery else "All capacity headroom, RPKI/MANRS, and carrier SLA gates passed. Fast-tracking to CAB MOP Sign-Off.",
    }
    ctx.state.update({"gatekeeper_summary": gatekeeper_summary, "topology_parsed": topo_out, "compliance_parsed": comp_out})
    brief = f"Change {metrics.get('change_id')} Route: {route}. Proposed: {metrics.get('proposed_circuit')}. Flags: {'; '.join(metrics.get('failure_reasons', [])) or 'None'}."
    return Event(output=brief, route=route, state={"gatekeeper_summary": gatekeeper_summary})

@node()
def cab_signoff_gate(node_input: Any, ctx: Context):
    metrics = ctx.state.get("deterministic_metrics", {})
    gate = ctx.state.get("gatekeeper_summary", {})
    rem = _safe_parse_json(ctx.state.get("remediation_plan")) or _safe_parse_json(node_input)
    if rem:
        ctx.state["remediation_parsed"] = rem
    best_alt = metrics.get("best_deterministic_alternative") or {}
    rec_ckt = rem.get("recommended_circuit") or best_alt.get("circuit_id") or metrics.get("proposed_circuit")
    payload = {
        "change_id": metrics.get("change_id"), "route_taken": gate.get("route"),
        "proposed_circuit": metrics.get("proposed_circuit"), "recommended_circuit": rec_ckt,
        "failure_reasons": metrics.get("failure_reasons", []),
        "annual_savings_usd": best_alt.get("annual_savings_vs_current_usd") if rec_ckt != metrics.get("proposed_circuit") and best_alt else metrics.get("annual_savings_usd"),
    }
    return RequestInput(interrupt_id="cab_signoff", message=json.dumps(payload), response_schema=str)

@node()
def mop_commit_executor(node_input: Any, ctx: Context) -> Event:
    raw = node_input["result"] if isinstance(node_input, dict) and "result" in node_input else node_input
    d = _safe_parse_json(raw) if isinstance(raw, str) else (raw if isinstance(raw, dict) else {})
    action = str(d.get("action", "APPROVE")).upper()
    metrics, rem = ctx.state.get("deterministic_metrics", {}), ctx.state.get("remediation_parsed", {})
    best_alt = metrics.get("best_deterministic_alternative") or {}
    sel = str(d.get("selected_circuit", "")).strip() or (
        (rem.get("recommended_circuit") or best_alt.get("circuit_id") or metrics.get("proposed_circuit", "")) if action == "APPROVE_ALTERNATIVE"
        else (metrics.get("current_circuit", "") if action == "REJECT_CHANGE" else metrics.get("proposed_circuit", ""))
    )
    disp = {"APPROVE_ALTERNATIVE": "APPROVED WITH REMEDIATED ISP PATH", "APPROVE_AS_IS": "APPROVED (CAB OVERRIDE)", "REJECT_CHANGE": "REJECTED — HOLD IN PRODUCTION"}.get(action, action)
    ctx.state["cab_human_approved"] = action != "REJECT_CHANGE"
    cert = {
        "certificate_id": f"MOP-{metrics.get('change_id', 'CHG')}-{datetime.now(timezone.utc).strftime('%H%M%S')}",
        "change_id": metrics.get("change_id"), "device": metrics.get("target_device"),
        "baseline_circuit": metrics.get("current_circuit"), "final_selected_circuit": sel,
        "disposition": disp, "action_code": action,
        "approved_by": str(d.get("approver", "VP Network Operations")).strip(),
        "rationale": str(d.get("rationale", "Reviewed and authorized via Human-in-the-Loop approval.")).strip(),
        "committed_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    ctx.state["mop_certificate"] = cert
    return Event(output=json.dumps(cert, indent=2), state={"mop_certificate": cert})

def sanitize_identifier(raw: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_]", "_", (raw or "").strip())
    if not cleaned or cleaned[0].isdigit():
        cleaned = f"agent_{cleaned}"
    return "agent_user" if cleaned.lower() == "user" else cleaned

def build_enterprise_dag(config: dict | None = None) -> Workflow:
    cfg = config or DEFAULT_WORKFLOW_CONFIG
    overrides, models = {n["id"]: n for n in cfg.get("nodes", [])}, cfg.get("models", {})
    def _cfg(aid: str, fb_model: str, fb_inst: str, fb_tools: list):
        n = overrides.get(aid, {})
        tools = [TOOL_REGISTRY[t] for t in n.get("tools", []) if t in TOOL_REGISTRY] + build_node_mcp_toolsets(n.get("mcp_servers")) or fb_tools
        return {"name": aid, "model": (n.get("model") or models.get(aid) or fb_model).strip(), "description": n.get("description", ""), "instruction": n.get("instruction") or fb_inst, "tools": tools + build_node_mcp_toolsets(n.get("mcp_servers")), "before_tool_callback": general_before_tool_guardrail}

    topo_agent = Agent(**_cfg("topology_blast_analyst", DEFAULT_MODEL, DEFAULT_WORKFLOW_CONFIG["nodes"][0]["instruction"], [lookup_network_topology]), output_schema=TopologyBlastReport, output_key="topology_blast_report")
    comp_agent = Agent(**_cfg("network_compliance_auditor", DEFAULT_MODEL, DEFAULT_WORKFLOW_CONFIG["nodes"][1]["instruction"], [check_bgp_and_sla_compliance]), output_schema=NetworkComplianceAudit, output_key="compliance_brief")
    rem_agent = Agent(**_cfg("path_remediation_architect", "gemini-4-hydrogen", DEFAULT_WORKFLOW_CONFIG["nodes"][2]["instruction"], [check_alternate_paths_and_circuits]), output_schema=PathRemediationPlan, output_key="remediation_plan")
    join_node = JoinNode(name="analysis_join")
    return Workflow(
        name=sanitize_identifier(cfg.get("id") or cfg.get("workflow_name", "isp_core_change_control")),
        edges=[
            (START, change_intake_parser, (topo_agent, comp_agent, sla_capacity_risk_engine), join_node, noc_gatekeeper_router),
            (noc_gatekeeper_router, {"NEEDS_ALTERNATIVE": rem_agent, "READY_FOR_SIGNOFF": cab_signoff_gate, "__DEFAULT__": cab_signoff_gate}),
            (rem_agent, cab_signoff_gate),
            (cab_signoff_gate, mop_commit_executor),
        ],
    )

def safe_state_dict(state: Any) -> dict[str, Any]:
    if state is None:
        return {}
    if hasattr(state, "to_dict"):
        try:
            return state.to_dict()
        except Exception:
            pass
    if isinstance(state, dict):
        return state
    try:
        return {k: state.get(k) for k in state}
    except Exception:
        return {}


def compile_workflow(config: dict) -> Workflow:
    if config.get("mode", "custom_studio") == "enterprise_dag":
        return build_enterprise_dag(config)
    nodes, edges_cfg = config.get("nodes") or [], config.get("edges") or []
    if not nodes or not edges_cfg:
        raise ValueError("Workflow requires at least one node and one edge from START.")
    node_map: dict[str, Any] = {"START": START}
    for n in nodes:
        nid = sanitize_identifier(n.get("id", ""))
        if nid in node_map:
            raise ValueError(f"Duplicate node ID: '{nid}'")
        ntype = (n.get("type") or "agent").lower()
        if ntype == "join":
            node_map[nid] = JoinNode(name=nid)
        elif ntype == "hitl":
            msg = n.get("instruction") or f"Human approval required at {nid}"
            def _mk(node_id: str, prompt_msg: str):
                @node(name=node_id)
                def _hitl(node_input: Any, ctx: Context):
                    return RequestInput(interrupt_id=f"{node_id}_signoff", message=json.dumps({"node_id": node_id, "summary": str(node_input)[:600], "prompt": prompt_msg}), response_schema=str)
                return _hitl
            node_map[nid] = _mk(nid, msg)
        elif ntype in ("transform", "code", "python"):
            script = n.get("instruction") or "print(str(node_input))"
            out_key = sanitize_identifier(n.get("output_key", ""))
            def _mk_transform(node_id: str, py_script: str, state_key: str):
                @node(name=node_id)
                def _tf(node_input: Any, ctx: Context) -> Event:
                    inp_str = str(node_input or "")
                    state_dict = safe_state_dict(ctx.state)
                    ctx_json = json.dumps({"node_input": inp_str, "state": {k: str(v) for k, v in state_dict.items()}})
                    py_code = f"import json\n_ctx = json.loads({repr(ctx_json)})\nnode_input = _ctx['node_input']\nstate = _ctx['state']\n" + py_script
                    res = _execute_isolated_python(py_code)
                    out_text = (res.get("stdout") or res.get("reason") or inp_str).strip()
                    st_update = {f"{node_id}_result": out_text}
                    if state_key:
                        st_update[state_key] = out_text
                    return Event(output=out_text, state=st_update)
                return _tf
            node_map[nid] = _mk_transform(nid, script, out_key)
        elif ntype == "router":
            script = n.get("instruction") or "print('__DEFAULT__')"
            def _mk_router(node_id: str, py_script: str):
                @node(name=node_id)
                def _rt(node_input: Any, ctx: Context) -> Event:
                    inp_str = str(node_input or "")
                    state_dict = safe_state_dict(ctx.state)
                    ctx_json = json.dumps({"node_input": inp_str, "state": {k: str(v) for k, v in state_dict.items()}})
                    py_code = f"import json\n_ctx = json.loads({repr(ctx_json)})\nnode_input = _ctx['node_input']\nstate = _ctx['state']\n" + py_script
                    res = _execute_isolated_python(py_code)
                    stdout = (res.get("stdout") or "").strip()
                    route_out = stdout.split("\n")[-1].strip() if stdout else "__DEFAULT__"
                    return Event(output=f"Branching route: {route_out}", route=route_out)
                return _rt
            node_map[nid] = _mk_router(nid, script)
        else:
            tools = [TOOL_REGISTRY[t] for t in n.get("tools", []) if t in TOOL_REGISTRY] + build_node_mcp_toolsets(n.get("mcp_servers"))
            kw = {"name": nid, "model": (n.get("model") or DEFAULT_MODEL).strip(), "description": n.get("description", ""), "instruction": (n.get("instruction") or "Analyze the provided input and follow instructions.").strip(), "tools": tools + build_node_mcp_toolsets(n.get("mcp_servers")), "before_tool_callback": general_before_tool_guardrail}
            if n.get("output_key"):
                kw["output_key"] = sanitize_identifier(n["output_key"])
            node_map[nid] = Agent(**kw)
    grouped, has_start = {}, False
    for e in edges_cfg:
        src = "START" if e.get("source") == "START" else sanitize_identifier(e.get("source", ""))
        tgt = sanitize_identifier(e.get("target", ""))
        when = str(e.get("when", "")).strip()
        if src == "START":
            has_start = True
        if src not in node_map or tgt not in node_map or tgt == "START" or src == tgt:
            raise ValueError(f"Invalid edge: {src} -> {tgt}")
        if src not in grouped:
            grouped[src] = {}
        if when:
            grouped[src][when] = tgt
        else:
            if "__default__" not in grouped[src]:
                grouped[src]["__default__"] = []
            if tgt not in grouped[src]["__default__"]:
                grouped[src]["__default__"].append(tgt)
    if not has_start:
        raise ValueError("At least one edge must start from 'START'.")
    
    compiled_edges = []
    for s, tgts in grouped.items():
        if len(tgts) == 1 and "__default__" in tgts:
            default_list = tgts["__default__"]
            compiled_edges.append((node_map[s], node_map[default_list[0]] if len(default_list) == 1 else tuple(node_map[t] for t in default_list)))
        else:
            route_dict = {}
            for k, v in tgts.items():
                if k == "__default__":
                    route_dict["__DEFAULT__"] = node_map[v[0]] if len(v) == 1 else tuple(node_map[t] for t in v)
                else:
                    route_dict[k] = node_map[v]
            if "__DEFAULT__" not in route_dict and route_dict:
                route_dict["__DEFAULT__"] = next(iter(route_dict.values()))
            compiled_edges.append((node_map[s], route_dict))
    return Workflow(name=sanitize_identifier(config.get("id") or config.get("workflow_name", "custom_isp_workflow")), edges=compiled_edges)

root_agent = compile_workflow(DEFAULT_WORKFLOW_CONFIG)
