import copy
import hashlib
import json
import re
import sqlite3
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from pydantic import BaseModel

load_dotenv(".env", override=True)
load_dotenv("agent_studio/.env", override=True)

from agent_studio.workflow_generator import generate_workflow_from_prompt
from agent_studio.sandbox_and_mcp import (  # noqa: E402
    discover_mcp_tools,
    execute_mcp_tool,
    load_mcp_servers,
    save_mcp_servers,
)
from agent_studio.agent import (  # noqa: E402
    AVAILABLE_MODELS,
    DEFAULT_MODEL,
    DEMO_SCENARIOS,
    MODEL_PRICING_PER_1M,
    STARTER_WORKFLOWS,
    TOOL_REGISTRY,
    compile_workflow,
    safe_state_dict,
)

try:
    from google.adk.sessions.sqlite_session_service import SqliteSessionService
    SESSION_BACKEND = "sqlite"
except Exception:
    SqliteSessionService = None
    SESSION_BACKEND = "memory"

WORKFLOWS_DIR = Path("workflows")
# Migrate legacy db names if present
if Path("netpulse_audit.db").exists() and not Path("studio_audit.db").exists():
    try:
        Path("netpulse_audit.db").rename("studio_audit.db")
    except Exception:
        pass
if Path("netpulse_sessions.db").exists() and not Path("studio_sessions.db").exists():
    try:
        Path("netpulse_sessions.db").rename("studio_sessions.db")
    except Exception:
        pass

AUDIT_DB_PATH = Path("studio_audit.db") if Path("studio_audit.db").exists() or not Path("netpulse_audit.db").exists() else Path("netpulse_audit.db")
SESSION_DB_PATH = "studio_sessions.db" if Path("studio_sessions.db").exists() or not Path("netpulse_sessions.db").exists() else "netpulse_sessions.db"
APP_NAME = "agent_studio"
USER_ID = "studio_lead"
DEFAULT_WF_ID = "isp_core_change_control"


def slugify_wf_id(raw: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_]+", "_", (raw or "").strip().lower()).strip("_")
    if not slug:
        slug = f"workflow_{uuid.uuid4().hex[:6]}"
    return f"wf_{slug}" if slug[0].isdigit() else slug


DELETED_MARKER = WORKFLOWS_DIR / ".deleted.json"


def _load_deleted_ids() -> set[str]:
    if not DELETED_MARKER.exists():
        return set()
    try:
        return set(json.loads(DELETED_MARKER.read_text(encoding="utf-8")))
    except Exception:
        return set()


def _mark_deleted_id(wf_id: str) -> None:
    WORKFLOWS_DIR.mkdir(parents=True, exist_ok=True)
    deleted = _load_deleted_ids()
    deleted.add(wf_id)
    DELETED_MARKER.write_text(json.dumps(sorted(deleted)), encoding="utf-8")


def seed_starter_workflows() -> None:
    WORKFLOWS_DIR.mkdir(parents=True, exist_ok=True)
    deleted = _load_deleted_ids()
    for wf in STARTER_WORKFLOWS:
        if wf["id"] in deleted:
            continue
        path = WORKFLOWS_DIR / f"{wf['id']}.json"
        if not path.exists():
            data = copy.deepcopy(wf)
            data.setdefault("updated_at", datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))
            path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def list_all_workflows() -> list[dict[str, Any]]:
    seed_starter_workflows()
    items = []
    for p in sorted(WORKFLOWS_DIR.glob("*.json")):
        try:
            wf = json.loads(p.read_text(encoding="utf-8"))
            wf_id = wf.get("id") or p.stem
            items.append({
                "id": wf_id,
                "name": wf.get("name") or wf_id,
                "description": wf.get("description") or "",
                "mode": wf.get("mode", "custom_studio"),
                "is_builtin": bool(wf.get("is_builtin", False)),
                "node_count": 8 if wf.get("mode") == "enterprise_dag" else len(wf.get("nodes", [])),
                "edge_count": 12 if wf.get("mode") == "enterprise_dag" else len(wf.get("edges", [])),
                "models": sorted({n.get("model", DEFAULT_MODEL) for n in wf.get("nodes", []) if n.get("model")}),
                "node_types": sorted({n.get("type", "agent") for n in wf.get("nodes", [])}),
                "default_prompt": wf.get("default_prompt") or DEMO_SCENARIOS[0]["prompt"],
                "updated_at": wf.get("updated_at", "--"),
            })
        except Exception:
            continue
    return items


def load_workflow(wf_id: str | None = None) -> dict[str, Any]:
    seed_starter_workflows()
    target_id = slugify_wf_id(wf_id or DEFAULT_WF_ID)
    path = WORKFLOWS_DIR / f"{target_id}.json"
    if not path.exists():
        if wf_id:
            raise HTTPException(status_code=404, detail=f"Workflow '{wf_id}' not found.")
        path = sorted(WORKFLOWS_DIR.glob("*.json"))[0]
    wf = json.loads(path.read_text(encoding="utf-8"))
    wf["id"] = wf.get("id") or path.stem
    return wf


def save_workflow(wf_id: str, config: dict[str, Any]) -> dict[str, Any]:
    WORKFLOWS_DIR.mkdir(parents=True, exist_ok=True)
    clean_id = slugify_wf_id(wf_id)
    data = copy.deepcopy(config)
    data["id"] = clean_id
    data["workflow_name"] = clean_id
    data["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    (WORKFLOWS_DIR / f"{clean_id}.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data


def init_audit_db() -> None:
    with sqlite3.connect(AUDIT_DB_PATH) as conn:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS studio_audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT UNIQUE,
                workflow_id TEXT, workflow_name TEXT, run_id TEXT,
                trigger_prompt TEXT, metadata_json TEXT,
                disposition TEXT, approved_by TEXT, rationale TEXT,
                total_tokens INTEGER, estimated_cost_usd REAL, duration_ms INTEGER, status TEXT, created_at TEXT
            )"""
        )
        conn.commit()


def upsert_audit_record(record: dict[str, Any]) -> None:
    with sqlite3.connect(AUDIT_DB_PATH) as conn:
        conn.execute(
            """INSERT INTO studio_audit_log (
                session_id, workflow_id, workflow_name, run_id, trigger_prompt, metadata_json,
                disposition, approved_by, rationale,
                total_tokens, estimated_cost_usd, duration_ms, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(session_id) DO UPDATE SET
                disposition=excluded.disposition, approved_by=excluded.approved_by, rationale=excluded.rationale,
                metadata_json=excluded.metadata_json,
                total_tokens=excluded.total_tokens, estimated_cost_usd=excluded.estimated_cost_usd,
                duration_ms=excluded.duration_ms, status=excluded.status""",
            (
                record.get("session_id"), record.get("workflow_id"), record.get("workflow_name"),
                record.get("run_id"), record.get("trigger_prompt"), record.get("metadata_json"),
                record.get("disposition"), record.get("approved_by"), record.get("rationale"),
                record.get("total_tokens", 0), record.get("estimated_cost_usd", 0.0), record.get("duration_ms", 0),
                record.get("status", "PAUSED"), record.get("created_at"),
            ),
        )
        conn.commit()


def create_session_service():
    if SqliteSessionService is not None:
        try:
            return SqliteSessionService(db_path=SESSION_DB_PATH)
        except Exception:
            pass
    return InMemorySessionService()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_audit_db()
    seed_starter_workflows()
    yield


app = FastAPI(title="Agent Studio · Multi-Agent Workflow Control Plane", lifespan=lifespan)
Path("static").mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory="static"), name="static")


@app.middleware("http")
async def no_cache_ui(request, call_next):
    resp = await call_next(request)
    if request.url.path == "/" or request.url.path.startswith("/static/"):
        resp.headers["Cache-Control"] = "no-store"
    return resp


session_service = create_session_service()
_runner_cache: dict[str, Runner] = {}


def get_cached_runner(config: dict) -> Runner:
    if any(n.get("mcp_servers") for n in config.get("nodes", [])):
        return Runner(agent=compile_workflow(config), app_name=APP_NAME, session_service=session_service)
    key = hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()
    if key not in _runner_cache:
        wf = compile_workflow(config)
        if len(_runner_cache) > 20:
            _runner_cache.clear()
        _runner_cache[key] = Runner(agent=wf, app_name=APP_NAME, session_service=session_service)
    return _runner_cache[key]


def _estimate_cost(model_name: str, in_tok: int, out_tok: int) -> float:
    rates = MODEL_PRICING_PER_1M.get(model_name, {"input": 0.15, "output": 0.60})
    return round((in_tok / 1_000_000) * rates["input"] + (out_tok / 1_000_000) * rates["output"], 6)


def _node_model_map(config: dict) -> dict[str, str]:
    models = dict(config.get("models", {}))
    for n in config.get("nodes", []):
        if n.get("id") and n.get("model"):
            models[n["id"]] = n["model"]
    return models


class ChangeRequest(BaseModel):
    prompt: str
    workflow_id: str = DEFAULT_WF_ID


class ResumeRequest(BaseModel):
    session_id: str
    interrupt_id: str
    action: str = "APPROVE"
    approver: str = "NOC Lead"
    rationale: str = ""
    selected_circuit: str = ""
    workflow_id: str | None = None
    confirmed: bool = True
    interrupt_type: str = "request_input"
    invocation_id: str | None = None
    approved_code: str | None = None


@app.get("/")
async def serve_ui():
    return FileResponse("index.html")


@app.get("/.well-known/agent.json")
async def a2a_agent_card():
    wfs = list_all_workflows()
    return JSONResponse({
        "name": "Agent Studio · Multi-Agent Workflow Control Plane",
        "version": "2.3.0",
        "capabilities": {"streaming": True, "humanInTheLoop": True, "mcpConnectors": True, "sandboxApproval": True},
        "skills": [{"id": w["id"], "name": w["name"], "description": w["description"]} for w in wfs],
    })


@app.get("/api/meta")
async def get_metadata():
    return {
        "tools": [{"name": k, "description": (fn.__doc__ or "").strip()} for k, fn in TOOL_REGISTRY.items()],
        "models": AVAILABLE_MODELS,
        "scenarios": DEMO_SCENARIOS,
        "session_backend": SESSION_BACKEND,
    }


@app.get("/api/workflows")
async def api_list_workflows():
    return {"workflows": list_all_workflows()}


from agent_studio.exporter import export_workflow_to_python

@app.get("/api/workflows/{wf_id}/export")
async def api_export_workflow(wf_id: str):
    wf = load_workflow(wf_id)
    code = export_workflow_to_python(wf)
    return {"code": code}

@app.get("/api/workflows/{wf_id}")
async def api_get_workflow(wf_id: str):
    return load_workflow(wf_id)


class GenerateWorkflowRequest(BaseModel):
    prompt: str


@app.post("/api/workflows/generate")
async def api_generate_workflow(req: GenerateWorkflowRequest):
    if not req.prompt.strip():
        raise HTTPException(status_code=400, detail="Prompt cannot be empty.")
    try:
        wf = await generate_workflow_from_prompt(req.prompt.strip())
        return {"status": "generated", "workflow": wf}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/workflows")
async def api_create_workflow(config: dict):
    wf_id = slugify_wf_id(config.get("id") or config.get("name") or f"wf_{uuid.uuid4().hex[:5]}")
    if (WORKFLOWS_DIR / f"{wf_id}.json").exists():
        wf_id = f"{wf_id}_{uuid.uuid4().hex[:4]}"
    config["id"] = wf_id
    try:
        compile_workflow(config)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"ADK 2.0 Graph Error: {exc}") from exc
    return {"status": "created", "workflow": save_workflow(wf_id, config)}


@app.put("/api/workflows/{wf_id}")
async def api_update_workflow(wf_id: str, config: dict):
    clean_id = slugify_wf_id(wf_id)
    config["id"] = clean_id
    try:
        compile_workflow(config)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"ADK 2.0 Graph Error: {exc}") from exc
    _runner_cache.clear()
    return {"status": "saved", "workflow": save_workflow(clean_id, config)}


@app.post("/api/workflows/{wf_id}/clone")
async def api_clone_workflow(wf_id: str):
    src = load_workflow(wf_id)
    new_id = slugify_wf_id(f"{src['id']}_copy_{uuid.uuid4().hex[:4]}")
    cloned = copy.deepcopy(src)
    cloned["name"] = f"{src.get('name', src['id'])} (Copy)"
    cloned["is_builtin"] = False
    return {"status": "cloned", "workflow": save_workflow(new_id, cloned)}


@app.delete("/api/workflows/{wf_id}")
async def api_delete_workflow(wf_id: str):
    if len(list_all_workflows()) <= 1:
        raise HTTPException(status_code=400, detail="Cannot delete the last remaining workflow.")
    clean_id = slugify_wf_id(wf_id)
    target = next(
        (
            f for f in WORKFLOWS_DIR.glob("*.json")
            if f.stem in (wf_id, clean_id) or json.loads(f.read_text(encoding="utf-8")).get("id") == wf_id
        ),
        None,
    )
    if not target:
        raise HTTPException(status_code=404, detail="Workflow not found.")
    _mark_deleted_id(wf_id)
    _mark_deleted_id(target.stem)
    target.unlink()
    _runner_cache.clear()
    return {"status": "deleted", "id": wf_id}


@app.get("/api/mcp")
async def api_list_mcp():
    return {"servers": load_mcp_servers()}


@app.post("/api/mcp")
async def api_save_mcp(cfg: dict):
    servers = [s for s in load_mcp_servers() if s["id"] != cfg.get("id")]
    servers.append(cfg)
    save_mcp_servers(servers)
    return {"status": "saved", "server": cfg}


@app.delete("/api/mcp/{mcp_id}")
async def api_delete_mcp(mcp_id: str):
    save_mcp_servers([s for s in load_mcp_servers() if s["id"] != mcp_id])
    return {"status": "deleted"}


@app.post("/api/mcp/{mcp_id}/discover")
async def api_discover_mcp(mcp_id: str):
    srv = next((s for s in load_mcp_servers() if s["id"] == mcp_id), None)
    if not srv:
        raise HTTPException(status_code=404, detail="MCP server not found")
    try:
        tools = await discover_mcp_tools(srv)
        return {"tools": tools}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/mcp/{mcp_id}/execute/{tool_name}")
async def api_execute_mcp_tool(mcp_id: str, tool_name: str, payload: dict):
    srv = next((s for s in load_mcp_servers() if s["id"] == mcp_id), None)
    if not srv:
        raise HTTPException(status_code=404, detail="MCP server not found")
    try:
        res = await execute_mcp_tool(srv, tool_name, payload)
        return {"result": str(res) if not isinstance(res, dict) else res}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/pending")
async def get_pending_approvals():
    with sqlite3.connect(AUDIT_DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT session_id, workflow_id, workflow_name, run_id, trigger_prompt, created_at "
            "FROM studio_audit_log WHERE status = 'PAUSED_HITL' ORDER BY id DESC LIMIT 20"
        ).fetchall()
    return {"count": len(rows), "pending": [dict(r) for r in rows]}


@app.get("/api/sessions/{session_id}")
async def get_session_snapshot(session_id: str):
    with sqlite3.connect(AUDIT_DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT * FROM studio_audit_log WHERE session_id = ?", (session_id,)).fetchone()
    audit_rec = dict(row) if row else None
    sess = await session_service.get_session(app_name=APP_NAME, user_id=USER_ID, session_id=session_id)
    if not sess and not audit_rec:
        raise HTTPException(status_code=404, detail="Session not found.")
    state = safe_state_dict(sess.state) if sess else {}
    pending_interrupt = None
    if audit_rec and audit_rec.get("status") == "PAUSED_HITL" and sess:
        for ev in getattr(sess, "events", []) or []:
            for fc in (ev.get_function_calls() or []) if hasattr(ev, "get_function_calls") else []:
                if fc.name == "adk_request_input":
                    raw_msg = (fc.args or {}).get("message", "")
                    try:
                        parsed = json.loads(raw_msg) if isinstance(raw_msg, str) else raw_msg
                    except Exception:
                        parsed = {"raw_message": raw_msg}
                    pending_interrupt = {"session_id": session_id, "interrupt_id": fc.id or "cab_signoff", "agent": ev.author or "cab_signoff_gate", "payload": parsed}
    return {
        "session_id": session_id,
        "workflow_id": state.get("workflow_id") or (audit_rec or {}).get("workflow_id") or DEFAULT_WF_ID,
        "audit": audit_rec,
        "pending_interrupt": pending_interrupt,
        "state": {
            "metrics": state.get("deterministic_metrics", {}),
            "gatekeeper": state.get("gatekeeper_summary", {}),
            "remediation": state.get("remediation_parsed", {}),
            "certificate": state.get("mop_certificate", {}),
            "topology_parsed": state.get("topology_parsed", {}),
            "compliance_parsed": state.get("compliance_parsed", {}),
        },
    }


OUTPUTS_DIR = Path("outputs")


class SaveOutputRequest(BaseModel):
    filename_base: str
    workflow_id: str
    final_stage_id: str
    markdown: str
    raw_text: str
    bundle_json: str


@app.post("/api/outputs/save")
async def api_save_output(req: SaveOutputRequest):
    OUTPUTS_DIR.mkdir(exist_ok=True)
    safe_base = re.sub(r"[^a-zA-Z0-9_.-]+", "_", req.filename_base).strip("._") or "workflow_output"
    md_path = OUTPUTS_DIR / f"{safe_base}.md"
    json_path = OUTPUTS_DIR / f"{safe_base}.json"
    md_path.write_text(req.markdown, encoding="utf-8")
    json_path.write_text(req.bundle_json, encoding="utf-8")
    return {"status": "saved", "saved_md": str(md_path), "saved_json": str(json_path)}


@app.get("/api/outputs")
async def api_list_outputs():
    OUTPUTS_DIR.mkdir(exist_ok=True)
    files = []
    for p in sorted(OUTPUTS_DIR.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
        if p.is_file():
            st = p.stat()
            files.append({
                "name": p.name,
                "size_bytes": st.st_size,
                "modified_at": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(st.st_mtime)),
            })
    return {"files": files[:30]}


@app.get("/api/outputs/{filename}")
async def api_download_output(filename: str):
    if not re.match(r"^[A-Za-z0-9_.-]+$", filename):
        raise HTTPException(status_code=400, detail="Invalid filename")
    path = (OUTPUTS_DIR / Path(filename).name).resolve()
    if not path.exists() or path.parent != OUTPUTS_DIR.resolve():
        raise HTTPException(status_code=404, detail="Output file not found")
    return FileResponse(path, filename=path.name)


@app.get("/api/audit")
async def get_audit_log():
    with sqlite3.connect(AUDIT_DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT * FROM studio_audit_log ORDER BY id DESC LIMIT 50").fetchall()
    return {"records": [dict(r) for r in rows]}


async def _stream_runner(runner: Runner, config: dict, session_id: str, message: types.Content, invocation_id: str | None = None):
    model_map = _node_model_map(config)
    executed_nodes, node_start_ts = [], {}
    total_tokens, total_cost, paused_interrupt = 0, 0.0, None

    def _sse(p: dict) -> str:
        return f"data: {json.dumps(p)}\n\n"

    yield _sse({"type": "session", "session_id": session_id, "workflow_id": config.get("id"), "mode": config.get("mode", "custom_studio")})
    try:
        run_kw: dict[str, Any] = {"user_id": USER_ID, "session_id": session_id, "new_message": message}
        if invocation_id:
            run_kw["invocation_id"] = invocation_id
        async for event in runner.run_async(**run_kw):
            author = event.author or "workflow"
            now = time.perf_counter()
            if author not in executed_nodes and author not in ("workflow", "user"):
                executed_nodes.append(author)
                node_start_ts[author] = now
                yield _sse({"type": "node_start", "agent": author})

            for fc in event.get_function_calls() or []:
                if fc.name == "adk_request_confirmation":
                    tc = (fc.args or {}).get("toolConfirmation", {})
                    orig = (fc.args or {}).get("originalFunctionCall", {})
                    paused_interrupt = {
                        "interrupt_id": fc.id,
                        "invocation_id": event.invocation_id,
                        "agent": author,
                        "tool": orig.get("name"),
                        "args": orig.get("args", {}),
                        "hint": tc.get("hint", ""),
                        "payload": tc.get("payload", {}),
                    }
                    yield _sse({"type": "sandbox_approval", "session_id": session_id, **paused_interrupt})
                elif fc.name == "adk_request_input":
                    raw_msg = (fc.args or {}).get("message", "")
                    try:
                        parsed = json.loads(raw_msg) if isinstance(raw_msg, str) else raw_msg
                    except Exception:
                        parsed = {"raw_message": raw_msg}
                    paused_interrupt = {"interrupt_id": fc.id or "cab_signoff", "agent": author, "payload": parsed}
                    yield _sse({"type": "hitl_pause", "session_id": session_id, **paused_interrupt})
                else:
                    yield _sse({"type": "tool", "agent": author, "tool": fc.name, "args": fc.args})

            for fr in event.get_function_responses() or []:
                resp = fr.response or {}
                if isinstance(resp, dict) and resp.get("status") == "policy_blocked":
                    yield _sse({"type": "policy_guard", "agent": author, "tool": fr.name, "verdict": "BLOCKED", "reason": resp.get("reason")})
                else:
                    yield _sse({"type": "tool_result", "agent": author, "tool": fr.name, "result": resp})

            usage = getattr(event, "usage_metadata", None)
            if usage:
                in_t = int(getattr(usage, "prompt_token_count", 0) or 0)
                out_t = int(getattr(usage, "candidates_token_count", 0) or 0)
                if in_t or out_t:
                    m_name = model_map.get(author, DEFAULT_MODEL)
                    cost = _estimate_cost(m_name, in_t, out_t)
                    total_tokens += in_t + out_t
                    total_cost = round(total_cost + cost, 6)
                    yield _sse({"type": "usage", "agent": author, "model": m_name, "input_tokens": in_t, "output_tokens": out_t, "cost_usd": cost, "total_tokens": total_tokens, "total_cost_usd": total_cost})

            if event.content and event.content.parts:
                for part in event.content.parts:
                    if part.text and not getattr(part, "thought", False):
                        yield _sse({"type": "message", "agent": author, "text": part.text})

            if author in node_start_ts:
                yield _sse({"type": "node_complete", "agent": author, "elapsed_ms": int((time.perf_counter() - node_start_ts[author]) * 1000)})

        sess = await session_service.get_session(app_name=APP_NAME, user_id=USER_ID, session_id=session_id)
        st = safe_state_dict(sess.state) if sess else {}
        metrics = st.get("deterministic_metrics", {})
        cert = st.get("mop_certificate", {})
        gate = st.get("gatekeeper_summary", {})
        rem = st.get("remediation_parsed", {})

        yield _sse({"type": "state_snapshot", "state": {"metrics": metrics, "gatekeeper": gate, "remediation": rem, "certificate": cert, "policy_checks": st.get("policy_checks", [])}})
        metadata_json = json.dumps({"metrics": metrics, "gatekeeper": gate, "remediation": rem, "certificate": cert})
        run_duration_ms = int((time.perf_counter() - node_start_ts.get(executed_nodes[0], time.perf_counter())) * 1000) if executed_nodes else 0
        upsert_audit_record({
            "session_id": session_id,
            "workflow_id": config.get("id"),
            "workflow_name": config.get("name"),
            "run_id": cert.get("certificate_id") or config.get("id", "WF-RUN"),
            "trigger_prompt": message.parts[0].text if message.parts else "",
            "metadata_json": metadata_json,
            "disposition": cert.get("disposition") or ("AWAITING APPROVAL" if paused_interrupt else gate.get("route", "COMPLETED")),
            "approved_by": cert.get("approved_by", "Pending" if paused_interrupt else "Automated"),
            "rationale": cert.get("rationale", ""),
            "total_tokens": total_tokens,
            "estimated_cost_usd": total_cost,
            "duration_ms": run_duration_ms,
            "status": "PAUSED_HITL" if paused_interrupt else "COMPLETED",
            "created_at": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()),
        })
        yield _sse({"type": "done", "session_id": session_id, "paused": bool(paused_interrupt), "executed_nodes": executed_nodes, "total_tokens": total_tokens, "total_cost_usd": total_cost})
    except Exception as exc:
        yield _sse({"type": "error", "message": str(exc)})


@app.post("/api/analyze")
async def analyze_change(req: ChangeRequest):
    config = load_workflow(req.workflow_id)
    try:
        runner = get_cached_runner(config)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid workflow: {exc}") from exc
    sid = str(uuid.uuid4())
    await session_service.create_session(app_name=APP_NAME, user_id=USER_ID, session_id=sid, state={"workflow_id": config["id"]})
    msg = types.Content(role="user", parts=[types.Part(text=req.prompt)])
    return StreamingResponse(_stream_runner(runner, config, sid, msg), media_type="text/event-stream")


@app.post("/api/resume")
async def resume_change(req: ResumeRequest):
    existing = await session_service.get_session(app_name=APP_NAME, user_id=USER_ID, session_id=req.session_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Session not found.")
    wf_id = req.workflow_id or (existing.state or {}).get("workflow_id") or DEFAULT_WF_ID
    config = load_workflow(wf_id)
    runner = get_cached_runner(config)
    if req.interrupt_type == "tool_confirmation":
        resp = {"confirmed": req.confirmed, "payload": {"approved_code": req.approved_code} if req.approved_code is not None else {}}
        msg = types.Content(role="user", parts=[types.Part(function_response=types.FunctionResponse(id=req.interrupt_id, name="adk_request_confirmation", response=resp))])
        return StreamingResponse(_stream_runner(runner, config, req.session_id, msg, invocation_id=req.invocation_id), media_type="text/event-stream")
    payload = json.dumps({"action": req.action, "approver": req.approver, "rationale": req.rationale, "selected_circuit": req.selected_circuit})
    msg = types.Content(role="user", parts=[types.Part(function_response=types.FunctionResponse(id=req.interrupt_id, name="adk_request_input", response={"result": payload}))])
    return StreamingResponse(_stream_runner(runner, config, req.session_id, msg), media_type="text/event-stream")


class EvalAssertion(BaseModel):
    state_key: str
    expected_value: str
    match_type: str = "exact"

class EvalTestCase(BaseModel):
    id: str
    prompt: str
    assertions: list[EvalAssertion]

class RunEvalRequest(BaseModel):
    workflow_id: str
    test_cases: list[EvalTestCase]

@app.post("/api/eval")
async def run_reliability_eval(req: RunEvalRequest):
    wf_config = load_workflow(req.workflow_id)
    runner = get_cached_runner(wf_config)
    results = []
    for tc in req.test_cases:
        sid = f"eval-{tc.id}-{uuid.uuid4().hex[:6]}"
        await session_service.create_session(app_name=APP_NAME, user_id=USER_ID, session_id=sid)
        t0 = time.perf_counter()
        try:
            async for _ in runner.run_async(user_id=USER_ID, session_id=sid, new_message=types.Content(role="user", parts=[types.Part(text=tc.prompt)])):
                pass
            sess_obj = await session_service.get_session(app_name=APP_NAME, user_id=USER_ID, session_id=sid)
            st = safe_state_dict(sess_obj.state) if sess_obj else {}
            tc_res = {"scenario": tc.id, "prompt": tc.prompt, "assertions": [], "error": None, "latency_ms": int((time.perf_counter() - t0) * 1000)}
            all_pass = True
            for a in tc.assertions:
                val = st
                for k in a.state_key.split("."):
                    if isinstance(val, dict):
                        val = val.get(k, "")
                    else:
                        val = ""
                actual = str(val)
                if a.match_type == "exact":
                    ok = actual == a.expected_value
                elif a.match_type == "contains":
                    ok = a.expected_value in actual
                elif a.match_type == "regex":
                    ok = bool(re.search(a.expected_value, actual))
                else:
                    ok = False
                tc_res["assertions"].append({"key": a.state_key, "expected": a.expected_value, "actual": actual, "passed": ok})
                if not ok:
                    all_pass = False
            tc_res["passed"] = all_pass
            results.append(tc_res)
        except Exception as exc:
            results.append({"scenario": tc.id, "prompt": tc.prompt, "passed": False, "error": str(exc), "latency_ms": int((time.perf_counter() - t0) * 1000)})
    return {"total": len(results), "passed": sum(1 for r in results if r.get("passed")), "results": results}


class OptimizeRequest(BaseModel):
    workflow_id: str
    failed_results: list[dict]

@app.post("/api/eval/optimize")
async def optimize_workflow_prompts(req: OptimizeRequest):
    wf = load_workflow(req.workflow_id)
    if not req.failed_results:
        return {"status": "no_optimization_needed"}
    
    # We create an ad-hoc Agent to act as the Meta-Optimizer
    from google.adk import Agent
    import json
    
    optimizer = Agent(
        name="meta_optimizer",
        model="gemini-3.8-flash",
        instruction="You are an expert AI workflow architect. Analyze the workflow definition and the failed evaluation assertions. Rewrite the 'instruction' fields of the nodes to fix the failures. Return ONLY valid JSON matching the format of the provided nodes array."
    )
    
    prompt = f"Original Nodes:\n{json.dumps(wf.get('nodes', []), indent=2)}\n\nFailed Evals:\n{json.dumps(req.failed_results, indent=2)}\n\nOutput only the updated JSON array of nodes."
    
    try:
        from google.adk.runners import Runner
        from google.adk import Workflow
        wf_opt = Workflow(name="opt", edges=[("START", optimizer)])
        ev = await Runner(wf_opt).run(prompt)
        raw_out = ev.output
        if "```json" in raw_out:
            raw_out = raw_out.split("```json")[1].split("```")[0]
        elif "```" in raw_out:
            raw_out = raw_out.split("```")[1].split("```")[0]
            
        updated_nodes = json.loads(raw_out.strip())
        
        # Merge updates
        node_map = {n["id"]: n for n in updated_nodes if "id" in n}
        for n in wf["nodes"]:
            if n["id"] in node_map and "instruction" in node_map[n["id"]]:
                n["instruction"] = node_map[n["id"]]["instruction"]
                
        wf["updated_at"] = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())
        path = WORKFLOWS_DIR / f"{req.workflow_id}.json"
        path.write_text(json.dumps(wf, indent=2), encoding="utf-8")
        
        return {"status": "optimized", "workflow": wf}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Optimization failed: {exc}")
