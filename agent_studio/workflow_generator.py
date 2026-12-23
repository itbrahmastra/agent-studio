import json
import re
import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field
from google.adk import Agent
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from .agent import AVAILABLE_MODELS, DEFAULT_MODEL, TOOL_REGISTRY, compile_workflow, sanitize_identifier
from .sandbox_and_mcp import load_mcp_servers


class GenNodeSpec(BaseModel):
    id: str = Field(description="Short snake_case node identifier, e.g. bgp_auditor")
    type: Literal["agent", "join", "hitl", "router", "transform"] = "agent"
    model: str = DEFAULT_MODEL
    description: str = ""
    instruction: str = Field(description="Detailed instruction for agent, approval prompt for hitl, python script for transform/router, empty for join")
    tools: list[str] = Field(default_factory=list)
    mcp_servers: list[str] = Field(default_factory=list)
    output_key: str = ""


class GenEdgeSpec(BaseModel):
    source: str = Field(description="'START' or an existing node id")
    target: str = Field(description="An existing node id (never 'START')")
    when: str = Field(default="", description="Optional route condition matching the output of a router node.")


class GeneratedWorkflowSpec(BaseModel):
    id: str = Field(description="Short snake_case workflow id")
    name: str
    description: str
    default_prompt: str = Field(description="A concrete sample prompt to test this workflow")
    nodes: list[GenNodeSpec]
    edges: list[GenEdgeSpec]


def _normalize_config(raw: dict[str, Any]) -> dict[str, Any]:
    valid_mcps = {s["id"] for s in load_mcp_servers() if s.get("enabled", True)}
    wf_id = re.sub(r"[^a-z0-9_]+", "_", str(raw.get("id") or "ai_workflow").lower()).strip("_") or f"ai_wf_{uuid.uuid4().hex[:4]}"
    if wf_id[0].isdigit():
        wf_id = f"wf_{wf_id}"

    nodes_out, seen_ids = [], set()
    for i, n in enumerate(raw.get("nodes") or []):
        nid = sanitize_identifier(n.get("id") or f"node_{i+1}")
        if nid in seen_ids or nid == "START":
            nid = f"{nid}_{i+1}"
        seen_ids.add(nid)
        ntype = str(n.get("type") or "agent").lower()
        if ntype not in ("agent", "join", "hitl", "router", "transform"):
            ntype = "agent"
        model = str(n.get("model") or DEFAULT_MODEL).strip()
        if model not in AVAILABLE_MODELS:
            model = DEFAULT_MODEL
        node_dict: dict[str, Any] = {
            "id": nid,
            "type": ntype,
            "description": str(n.get("description") or "").strip(),
            "instruction": "" if ntype == "join" else str(n.get("instruction") or "Analyze the input and summarize clearly.").strip(),
        }
        if ntype == "agent":
            node_dict["model"] = model
            node_dict["tools"] = [t for t in (n.get("tools") or []) if t in TOOL_REGISTRY]
            node_dict["mcp_servers"] = [m for m in (n.get("mcp_servers") or []) if m in valid_mcps]
            node_dict["output_key"] = sanitize_identifier(n.get("output_key") or f"{nid}_out")
        nodes_out.append(node_dict)

    if not nodes_out:
        raise ValueError("Generated workflow contained zero nodes.")

    # Convert {var} references safely: valid output_keys become optional {var?}, unknown keys become <var>
    valid_out_keys = {n["output_key"] for n in nodes_out if n.get("output_key")}
    for n in nodes_out:
        if n.get("instruction"):
            n["instruction"] = re.sub(
                r"\{+([a-zA-Z_][a-zA-Z0-9_]*)\??\}+",
                lambda m: f"{{{m.group(1)}?}}" if m.group(1) in valid_out_keys else f"<{m.group(1)}>",
                n["instruction"],
            )

    edges_out, seen_edges = [], set()
    for e in raw.get("edges") or []:
        src = "START" if e.get("source") == "START" else sanitize_identifier(e.get("source", ""))
        tgt = sanitize_identifier(e.get("target", ""))
        when = str(e.get("when", "")).strip()
        edge_key = (src, tgt, when)
        if (src == "START" or src in seen_ids) and tgt in seen_ids and src != tgt and edge_key not in seen_edges:
            seen_edges.add(edge_key)
            edge_dict = {"source": src, "target": tgt}
            if when:
                edge_dict["when"] = when
            edges_out.append(edge_dict)

    if not any(e["source"] == "START" for e in edges_out):
        edges_out.insert(0, {"source": "START", "target": nodes_out[0]["id"]})

    return {
        "id": f"{wf_id}_{uuid.uuid4().hex[:4]}",
        "name": str(raw.get("name") or "AI Generated Workflow").strip(),
        "description": str(raw.get("description") or "").strip(),
        "mode": "custom_studio",
        "is_builtin": False,
        "default_prompt": str(raw.get("default_prompt") or "Run analysis.").strip(),
        "nodes": nodes_out,
        "edges": edges_out,
    }


async def generate_workflow_from_prompt(user_prompt: str) -> dict[str, Any]:
    tools_desc = "\n".join(f"- {k}: {(fn.__doc__ or '').strip()}" for k, fn in TOOL_REGISTRY.items())
    mcps_desc = "\n".join(
        f"- {s['id']} ({s['name']}): tools={s.get('allowed_tools')}"
        for s in load_mcp_servers() if s.get("enabled", True)
    ) or "- None"

    architect_instruction = (
        "You are a Principal Google ADK 2.0 Workflow Architect.\n"
        "Design a clean, runnable multi-agent workflow DAG matching the user's request.\n\n"
        f"Available Models: {', '.join(AVAILABLE_MODELS)} (prefer gemini-3.8-flash for standard tasks, "
        "gemini-3.5-flash-lite for fast extraction, gemini-4-hydrogen for complex synthesis/remediation).\n"
        "Available Built-in Tools (use ONLY if relevant to the user's domain; leave tools=[] for general knowledge/creative tasks):\n"
        f"{tools_desc}\n"
        "Available External MCP Servers (attach IDs to node.mcp_servers only if relevant):\n"
        f"{mcps_desc}\n\n"
        "ADK 2.0 Graph Rules:\n"
        "1. Node types: 'agent' (LLM), 'join' (JoinNode barrier to merge 2+ parallel branches), 'hitl' (human sign-off gate), 'router' (conditional branch based on script output), 'transform' (zero-token deterministic data shaping via python).\n"
        "2. For 'router' nodes, output edge conditions using the 'when' field to map the exact script output to a target node.\n"
        "3. Every workflow MUST start with at least one edge from 'START'.\n"
        "3. Parallel fan-out: create multiple edges with the same 'source' (e.g., START -> a, START -> b). "
        "Whenever 2+ parallel branches merge back together, route them into a 'join' node before the final summary node.\n"
        "4. Set a unique snake_case 'output_key' on every 'agent' node, and reference upstream outputs in downstream "
        "synthesis instructions using {key_name?} syntax (e.g. {step1_out?}).\n"
        "5. Keep node IDs short snake_case (3-28 chars). Always provide a concrete 'default_prompt' to run the generated workflow."
    )

    architect = Agent(
        name="workflow_architect_ai",
        model=DEFAULT_MODEL,
        instruction=lambda _ctx: architect_instruction,
        output_schema=GeneratedWorkflowSpec,
        output_key="generated_workflow",
    )
    sess_svc = InMemorySessionService()
    runner = Runner(agent=architect, app_name="wf_generator", session_service=sess_svc)

    last_err = None
    prompt_msg = f"Design an ADK 2.0 workflow for:\n{user_prompt}"
    for _ in range(2):
        sid = f"gen-{uuid.uuid4().hex[:8]}"
        await sess_svc.create_session(app_name="wf_generator", user_id="architect", session_id=sid)
        txt = ""
        async for ev in runner.run_async(
            user_id="architect",
            session_id=sid,
            new_message=types.Content(role="user", parts=[types.Part(text=prompt_msg)]),
        ):
            if ev.content and ev.content.parts:
                for p in ev.content.parts:
                    if p.text and not getattr(p, "thought", False):
                        txt += p.text
        sess = await sess_svc.get_session(app_name="wf_generator", user_id="architect", session_id=sid)
        raw = (sess.state or {}).get("generated_workflow") if sess else None
        if not isinstance(raw, dict):
            cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt.strip(), flags=re.DOTALL).strip()
            raw = json.loads(cleaned)
        try:
            cfg = _normalize_config(raw)
            compile_workflow(cfg)
            return cfg
        except Exception as exc:
            last_err = exc
            prompt_msg = f"Previous graph failed ADK 2.0 validation ({exc}). Fix the edges/nodes and regenerate for:\n{user_prompt}"
    raise ValueError(f"Could not generate valid workflow: {last_err}")
