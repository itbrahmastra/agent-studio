import ast
import asyncio
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any
from google.adk.tools.tool_context import ToolContext

MCP_CONFIG_PATH = Path("mcp_servers.json")

DEFAULT_MCP_SERVERS = [
    {
        "id": "isp_srlg_finops_mcp",
        "name": "ISP SRLG, 95th-Pct FinOps & PeeringDB (External MCP)",
        "transport": "stdio",
        "command": sys.executable,
        "args": ["external_net_mcp.py"],
        "url": "",
        "headers": {},
        "allowed_tools": [
            "check_srlg_conduit_diversity",
            "forecast_95th_transit_overage",
            "lookup_peeringdb_asn",
        ],
        "enabled": True,
    }
]

BLOCKED_MODULES = {"os", "sys", "subprocess", "socket", "shutil", "pathlib", "ctypes", "importlib", "http", "urllib", "requests"}
BLOCKED_CALLS = {"eval", "exec", "compile", "__import__", "open", "input"}


def _validate_sandbox_ast(code: str) -> str | None:
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return f"SyntaxError: {exc}"
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root in BLOCKED_MODULES:
                    return f"Blocked import for security: '{root}'"
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if root in BLOCKED_MODULES:
                return f"Blocked import for security: '{root}'"
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in BLOCKED_CALLS:
                return f"Blocked builtin call for security: '{node.func.id}()'"
    return None


def _execute_isolated_python(code: str) -> dict[str, Any]:
    err = _validate_sandbox_ast(code)
    if err:
        return {"status": "security_blocked", "reason": err}
    t0 = time.perf_counter()
    with tempfile.TemporaryDirectory() as tmpdir:
        script_path = Path(tmpdir) / "sandbox_task.py"
        script_path.write_text(code, encoding="utf-8")
        try:
            proc = subprocess.run(
                [sys.executable, "-I", "-S", str(script_path)],
                cwd=tmpdir,
                env={},
                capture_output=True,
                text=True,
                timeout=5,
            )
            return {
                "status": "executed" if proc.returncode == 0 else "runtime_error",
                "returncode": proc.returncode,
                "stdout": proc.stdout[:4000],
                "stderr": proc.stderr[:2000],
                "execution_ms": int((time.perf_counter() - t0) * 1000),
            }
        except subprocess.TimeoutExpired:
            return {"status": "timeout", "reason": "Sandbox execution exceeded 5s limit."}


def run_python_sandbox(code: str, purpose: str, tool_context: ToolContext) -> dict[str, Any]:
    """Execute Python code in an isolated sandbox ONLY after explicit human user approval."""
    if not tool_context.tool_confirmation:
        tool_context.request_confirmation(
            hint=f"Sandbox Python Execution Requested: {purpose}",
            payload={"code": code, "purpose": purpose},
        )
        return {"status": "awaiting_user_approval", "purpose": purpose}

    if not tool_context.tool_confirmation.confirmed:
        return {"status": "rejected_by_user", "reason": "Human reviewer denied sandbox code execution."}

    payload = tool_context.tool_confirmation.payload or {}
    approved_code = str(payload.get("approved_code") or code)
    return _execute_isolated_python(approved_code)


def load_mcp_servers() -> list[dict[str, Any]]:
    if not MCP_CONFIG_PATH.exists():
        MCP_CONFIG_PATH.write_text(json.dumps(DEFAULT_MCP_SERVERS, indent=2), encoding="utf-8")
        return list(DEFAULT_MCP_SERVERS)
    return json.loads(MCP_CONFIG_PATH.read_text(encoding="utf-8"))


def save_mcp_servers(servers: list[dict[str, Any]]) -> None:
    MCP_CONFIG_PATH.write_text(json.dumps(servers, indent=2), encoding="utf-8")


def _make_toolset(cfg: dict[str, Any]):
    try:
        from google.adk.tools.mcp_tool import McpToolset
        from google.adk.tools.mcp_tool.mcp_session_manager import StdioConnectionParams, StreamableHTTPConnectionParams
        from mcp import StdioServerParameters
    except ImportError as exc:
        raise RuntimeError("Missing MCP support. Run: pip install 'google-adk[mcp]' mcp") from exc

    if cfg.get("transport") == "http":
        conn = StreamableHTTPConnectionParams(
            url=str(cfg.get("url", "")).strip(),
            headers=cfg.get("headers") or {},
            timeout=15,
        )
    else:
        conn = StdioConnectionParams(
            server_params=StdioServerParameters(
                command=str(cfg.get("command", sys.executable)).strip(),
                args=list(cfg.get("args") or []),
            ),
            timeout=15,
        )
    allowed = cfg.get("allowed_tools") or None
    return McpToolset(connection_params=conn, tool_filter=allowed if allowed else None)


def build_node_mcp_toolsets(mcp_ids: list[str] | None) -> list[Any]:
    if not mcp_ids:
        return []
    reg = {s["id"]: s for s in load_mcp_servers() if s.get("enabled", True)}
    toolsets = []
    for mid in mcp_ids:
        if mid in reg:
            toolsets.append(_make_toolset(reg[mid]))
    return toolsets


async def discover_mcp_tools(cfg: dict[str, Any]) -> list[dict[str, str]]:
    toolset = _make_toolset({**cfg, "allowed_tools": None})
    try:
        tools = await asyncio.wait_for(toolset.get_tools(), timeout=15)
        return [{"name": t.name, "description": (t.description or "").strip()} for t in tools]
    finally:
        try:
            await toolset.close()
        except Exception:
            pass

async def execute_mcp_tool(cfg: dict[str, Any], tool_name: str, args: dict[str, Any]) -> Any:
    toolset = _make_toolset({**cfg, "allowed_tools": [tool_name]})
    try:
        tools = await asyncio.wait_for(toolset.get_tools(), timeout=15)
        for t in tools:
            if t.name == tool_name:
                res = await asyncio.wait_for(t(args), timeout=30)
                return res
        raise ValueError(f"Tool {tool_name} not found in MCP server")
    finally:
        try:
            await toolset.close()
        except Exception:
            pass
