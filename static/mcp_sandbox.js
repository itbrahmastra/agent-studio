(() => {
  let mcpServers = [];
  let pendingSandbox = null;

  async function loadMcpServers() {
    mcpServers = (await (await fetch("/api/mcp")).json()).servers || [];
    window.mcpServersList = mcpServers;
    return mcpServers;
  }

  async function renderMcpTab() {
    await loadMcpServers();
    const listEl = document.getElementById("mcpList");
    if (!listEl) return;
    listEl.innerHTML = mcpServers
      .map(
        (s) => `
      <div class="wf-card">
        <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px;">
          <div>
            <strong style="font-size:15px;">${s.name}</strong>
            <div style="font-size:11.5px;color:var(--muted);"><code>${s.id}</code> · ${s.transport.toUpperCase()}</div>
          </div>
          <span class="badge ${s.enabled ? "det" : ""}">${s.enabled ? "ENABLED" : "DISABLED"}</span>
        </div>
        <div style="font-size:12px;color:var(--muted);word-break:break-all;">
          ${s.transport === "http" ? `URL: <code>${s.url}</code>` : `CMD: <code>${s.command} ${(s.args || []).join(" ")}</code>`}
        </div>
        <div style="font-size:12px;"><strong>Allowed Tools:</strong> ${(s.allowed_tools || []).join(", ") || "All discovered tools"}</div>
        <div id="mcp-disc-${s.id}" style="font-size:12px;"></div>
        <div class="wf-actions">
          <button class="btn" style="padding:6px 12px;font-size:12px;" onclick="window.AegisMCP.discover('${s.id}', this)">🔍 Discover Tools</button>
          <button class="btn btn-secondary" style="padding:6px 12px;font-size:12px;" onclick="window.AegisMCP.toggle('${s.id}')">${s.enabled ? "Disable" : "Enable"}</button>
          <button class="btn-danger" onclick="window.AegisMCP.remove('${s.id}')">Delete</button>
        </div>
      </div>`,
      )
      .join("");
  }

  async function addMcpServer() {
    const id = document.getElementById("mcpNewId").value.trim();
    const name = document.getElementById("mcpNewName").value.trim() || id;
    const transport = document.getElementById("mcpNewTransport").value;
    const url = document.getElementById("mcpNewUrl").value.trim();
    const cmd = document.getElementById("mcpNewCmd").value.trim();
    const args = document
      .getElementById("mcpNewArgs")
      .value.trim()
      .split(/\s+/)
      .filter(Boolean);
    const allowed = document
      .getElementById("mcpNewTools")
      .value.split(",")
      .map((x) => x.trim())
      .filter(Boolean);
    if (!id) return window.showError("MCP Server ID is required");
    const r = await fetch("/api/mcp", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        id,
        name,
        transport,
        url,
        command: cmd,
        args,
        allowed_tools: allowed,
        enabled: true,
      }),
    });
    if (!r.ok)
      return window.showError((await r.json()).detail || "Save failed");
    window.AegisUX?.toast?.(`Added MCP connector "${id}"`, "ok");
    renderMcpTab();
  }

  async function discover(id, btn) {
    const out = document.getElementById(`mcp-disc-${id}`);
    if (btn) btn.classList.add("is-loading");
    out.textContent = "Connecting to MCP server...";
    try {
      const r = await fetch(`/api/mcp/${id}/discover`, { method: "POST" });
      const data = await r.json();
      if (!r.ok) {
        out.innerHTML = `<span style="color:var(--red);">${data.detail}</span>`;
        return;
      }
      out.innerHTML =
        `<div class="sp-pill ok" style="margin-bottom:8px;">✓ Discovered ${data.tools.length} tools</div>` +
        data.tools
          .map(
            (
              t,
            ) => `<div style="margin-top:4px;padding:8px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:6px;">
          <div style="font-weight:700;">${t.name}</div>
          <div style="font-size:11px;color:var(--muted);margin-bottom:6px;">${t.description}</div>
          <textarea id="mcp-args-${id}-${t.name}" rows="2" placeholder='{"arg": "value"}' style="font-family:monospace;font-size:11px;margin-bottom:6px;"></textarea>
          <button class="btn btn-secondary" style="font-size:11px;padding:4px 8px;" onclick="window.AegisMCP.executeTool('${id}', '${t.name}')">▶ Execute Tool</button>
          <pre id="mcp-res-${id}-${t.name}" style="font-size:11px;color:var(--blue);margin-top:6px;display:none;white-space:pre-wrap;"></pre>
        </div>`,
          )
          .join("");
    } finally {
      if (btn) btn.classList.remove("is-loading");
    }
  }

  async function executeTool(id, toolName) {
    const argsEl = document.getElementById(`mcp-args-${id}-${toolName}`);
    const resEl = document.getElementById(`mcp-res-${id}-${toolName}`);
    let args = {};
    try {
      if (argsEl.value.trim()) args = JSON.parse(argsEl.value.trim());
    } catch (e) {
      resEl.style.display = "block";
      resEl.style.color = "var(--red)";
      resEl.textContent = "Invalid JSON arguments";
      return;
    }
    resEl.style.display = "block";
    resEl.style.color = "var(--text)";
    resEl.textContent = "Executing...";
    try {
      const r = await fetch(`/api/mcp/${id}/execute/${toolName}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(args),
      });
      const data = await r.json();
      if (!r.ok) throw new Error(data.detail || "Execution failed");
      resEl.textContent =
        typeof data.result === "object"
          ? JSON.stringify(data.result, null, 2)
          : data.result;
    } catch (e) {
      resEl.style.color = "var(--red)";
      resEl.textContent = e.message;
    }
  }

  async function toggle(id) {
    const srv = mcpServers.find((s) => s.id === id);
    if (!srv) return;
    srv.enabled = !srv.enabled;
    await fetch("/api/mcp", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(srv),
    });
    renderMcpTab();
  }

  async function remove(id) {
    await fetch(`/api/mcp/${id}`, { method: "DELETE" });
    window.AegisUX?.toast?.(`Removed MCP "${id}"`, "info");
    renderMcpTab();
  }

  // Inject External MCP checkboxes into Workflow Studio cards
  const origRenderCfg = window.renderConfigView;
  window.renderConfigView = async function () {
    if (!mcpServers.length) await loadMcpServers();
    if (origRenderCfg) origRenderCfg();
    const cards = document.querySelectorAll("#configAgents .card");
    (window.editingWf?.nodes || []).forEach((node, idx) => {
      if (
        (node.type || "agent") !== "agent" ||
        !cards[idx] ||
        cards[idx].querySelector(".mcp-box")
      )
        return;
      const wrap = document.createElement("div");
      wrap.className = "field mcp-box";
      wrap.innerHTML = "<label>External MCP Servers</label>";
      const box = document.createElement("div");
      mcpServers.forEach((s) => {
        const lbl = document.createElement("label");
        lbl.style.cssText =
          "display:flex;gap:8px;font-size:12.5px;margin-bottom:4px;";
        const cb = document.createElement("input");
        cb.type = "checkbox";
        cb.checked = (node.mcp_servers || []).includes(s.id);
        cb.onchange = (e) => {
          node.mcp_servers = node.mcp_servers || [];
          if (e.target.checked && !node.mcp_servers.includes(s.id))
            node.mcp_servers.push(s.id);
          if (!e.target.checked)
            node.mcp_servers = node.mcp_servers.filter((x) => x !== s.id);
          window.AegisUX?.markUnsaved?.(true);
        };
        lbl.append(cb, `${s.name} (${s.id})`);
        box.appendChild(lbl);
      });
      wrap.appendChild(box);
      cards[idx].appendChild(wrap);
    });
  };

  async function decideSandbox(confirmed) {
    if (!pendingSandbox) return;
    const panel = document.getElementById("sandboxPanel");
    const code = document.getElementById("sandboxCodeEdit").value;
    const btn = document.getElementById(
      confirmed ? "sandboxApproveBtn" : "sandboxRejectBtn",
    );
    btn?.classList.add("is-loading");
    const payload = {
      session_id: pendingSandbox.session_id,
      interrupt_id: pendingSandbox.interrupt_id,
      invocation_id: pendingSandbox.invocation_id,
      interrupt_type: "tool_confirmation",
      confirmed,
      approved_code: confirmed ? code : null,
      workflow_id: window.activeWf?.id,
      action: confirmed ? "APPROVE" : "REJECT",
      approver: "Security Reviewer",
    };
    try {
      panel?.classList.add("hidden");
      window.setNodeState(pendingSandbox.agent, confirmed ? "active" : "done");
      pendingSandbox = null;
      const res = await fetch("/api/resume", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!res.ok)
        return window.showError(
          (await res.json()).detail || "Sandbox resume failed",
        );
      await window.consumeSseStream(res);
    } finally {
      btn?.classList.remove("is-loading");
    }
  }

  window.AegisMCP = {
    renderMcpTab,
    addMcpServer,
    discover,
    toggle,
    remove,
    decideSandbox,
    executeTool,
    onReset: () => {
      pendingSandbox = null;
      document.getElementById("sandboxPanel")?.classList.add("hidden");
    },
    onEvent(evt) {
      if (evt.type === "sandbox_approval") {
        pendingSandbox = evt;
        window.setNodeState(evt.agent, "paused");
        const p = document.getElementById("sandboxPanel");
        if (!p) return;
        p.classList.remove("hidden");
        document.getElementById("sandboxPurpose").textContent =
          evt.payload?.purpose || evt.hint || "Python calculation requested";
        document.getElementById("sandboxCodeEdit").value =
          evt.payload?.code || evt.args?.code || "";
        document.getElementById("sandboxAgentBadge").textContent =
          `Agent: ${evt.agent}`;
      }
    },
  };

  document.addEventListener("DOMContentLoaded", loadMcpServers);
})();
