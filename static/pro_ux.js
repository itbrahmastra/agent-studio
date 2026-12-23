(() => {
  let cmdIndex = 0,
    cmdItems = [];

  function applyTheme(t) {
    const dark = t === "dark";
    document.body.classList.toggle("theme-dark", dark);
    localStorage.setItem("agent_studio_theme", dark ? "dark" : "light");
    const b = document.getElementById("themeToggleBtn");
    if (b) b.textContent = dark ? "☀ Light" : "🌙 Dark";
  }
  function toggleTheme() {
    applyTheme(
      document.body.classList.contains("theme-dark") ? "light" : "dark",
    );
  }

  function collapseAllCards() {
    document.querySelectorAll("#runPipeline .card").forEach((c) => {
      c.classList.add("is-collapsed");
      const hdr = c.querySelector(".card-header");
      if (hdr && !hdr._cb) {
        hdr._cb = true;
        hdr.onclick = (e) => {
          if (!e.target.closest("button")) c.classList.toggle("is-collapsed");
        };
      }
    });
  }
  const origCC = window.renderCommandCenter;
  window.renderCommandCenter = () => {
    if (origCC) origCC();
    collapseAllCards();
  };

  function addToolPill(agentId, toolName, args) {
    const c = document.getElementById(`tools-${agentId}`);
    if (!c) return;
    c.querySelectorAll(".tool-log:not(.guard)").forEach((el) => {
      if (el.textContent.includes(toolName)) el.remove();
    });
    const d = document.createElement("details");
    d.className = "tool-pill";
    d.dataset.tool = toolName;
    d.dataset.pending = "1";
    d.innerHTML = `<summary><span>⚡ ${toolName}</span><span class="tool-pill-meta"><span class="tp-badge ok">🛡 Guardrail OK</span><span class="tp-badge wait tp-status">Running...</span></span></summary><div class="tool-pill-body"><strong>Request Args</strong><pre>${JSON.stringify(args || {}, null, 2)}</pre><strong>Network Telemetry Response</strong><pre class="tool-resp-body">Waiting...</pre></div>`;
    c.appendChild(d);
  }
  function resolveToolPill(agentId, toolName, result) {
    const c = document.getElementById(`tools-${agentId}`);
    if (!c) return;
    const pills = [
      ...c.querySelectorAll(
        `details.tool-pill[data-tool="${toolName}"][data-pending="1"]`,
      ),
    ];
    const p = pills[pills.length - 1];
    if (!p) return;
    delete p.dataset.pending;
    const st = p.querySelector(".tp-status");
    if (st) {
      st.className = "tp-badge ok tp-status";
      st.textContent = "✓ Returned";
    }
    const rb = p.querySelector(".tool-resp-body");
    if (rb) rb.textContent = JSON.stringify(result || {}, null, 2);
  }

  function renderGatekeeperChecklist(st) {
    const out = document.getElementById("out-noc_gatekeeper_router"),
      m = st?.metrics || {},
      g = st?.gatekeeper || {};
    if (!out || !g.route || !m.current_circuit) return;
    document
      .getElementById("card-noc_gatekeeper_router")
      ?.classList.remove("is-collapsed");
    const capOk = Number(m.headroom_margin_pct) >= 0;
    const divOk = Boolean(m.diverse_conduit);
    const secOk = Boolean(m.rpki_bgp_valid && m.ddos_scrubbing_protected);
    const slaOk = Number(m.sla_uptime_pct) >= 99.99;
    out.innerHTML = `
      <div class="gate-checklist">
        <div class="gate-rule ${capOk ? "pass" : "fail"}"><span>${capOk ? "✓" : "✗"} N+1 Utilization ≤ 70%</span><strong>${m.utilization_pct}% (${m.headroom_margin_pct >= 0 ? "+" : ""}${m.headroom_margin_pct}% headroom)</strong></div>
        <div class="gate-rule ${divOk ? "pass" : "fail"}"><span>${divOk ? "✓" : "✗"} Diverse Fiber Conduit (No SPOF)</span><strong>${m.redundancy_tier}</strong></div>
        <div class="gate-rule ${secOk ? "pass" : "fail"}"><span>${secOk ? "✓" : "✗"} BGP RPKI ROA &amp; DDoS Scrubbing</span><strong>${secOk ? "ENFORCED" : "EXPOSED"}</strong></div>
        <div class="gate-rule ${slaOk ? "pass" : "fail"}"><span>${slaOk ? "✓" : "✗"} Carrier SLA ≥ 99.99%</span><strong>${m.sla_uptime_pct}%</strong></div>
        <div style="font-size:12px;padding-top:4px;"><strong>Route:</strong> <span class="sp-pill ${g.route === "NEEDS_ALTERNATIVE" ? "warn" : "ok"}">${g.route}</span></div>
      </div>`;
  }
  const origSnap = window.applyStateSnapshot;
  window.applyStateSnapshot = (st) => {
    if (origSnap) origSnap(st);
    renderGatekeeperChecklist(st);
  };

  function buildCommands() {
    const cmds = [];
    (window.meta?.scenarios || []).forEach((sc) =>
      cmds.push({
        label: `Run ${sc.id}: ${sc.title}`,
        tag: "Scenario",
        run: async () => {
          await window.loadActiveWorkflow("isp_core_change_control");
          window.switchTab("run");
          document.getElementById("prompt").value = sc.prompt;
          window.runAnalysis();
        },
      }),
    );
    (window.workflowsList || []).forEach((w) => {
      cmds.push({
        label: `Open & Run: ${w.name}`,
        tag: "Workflow",
        run: () => window.runWorkflowFromList(w.id),
      });
      cmds.push({
        label: `Edit in Studio: ${w.name}`,
        tag: "Studio",
        run: () => window.editWorkflowFromList(w.id),
      });
    });
    cmds.push(
      { label: "Toggle Dark / Light Theme", tag: "Theme", run: toggleTheme },
      {
        label: "Create New ISP Workflow",
        tag: "Studio",
        run: () => window.createNewWorkflow(),
      },
      {
        label: "Go to Workflows Library",
        tag: "Nav",
        run: () => window.switchTab("workflows"),
      },
      {
        label: "Go to NOC / Design Command Center",
        tag: "Nav",
        run: () => window.switchTab("run"),
      },
      {
        label: "Go to Change Audit Ledger",
        tag: "Nav",
        run: () => window.switchTab("audit"),
      },
      {
        label: "Go to Reliability Evals",
        tag: "Nav",
        run: () => window.switchTab("eval"),
      },
      {
        label: "Export MOP Brief PDF (Print)",
        tag: "Export",
        run: () => window.print(),
      },
    );
    return cmds;
  }
  function renderCmdList() {
    const q = (document.getElementById("cmdInput")?.value || "").toLowerCase();
    cmdItems = buildCommands().filter(
      (c) =>
        c.label.toLowerCase().includes(q) || c.tag.toLowerCase().includes(q),
    );
    cmdIndex = Math.max(0, Math.min(cmdIndex, cmdItems.length - 1));
    const list = document.getElementById("cmdList");
    if (!list) return;
    list.innerHTML =
      cmdItems
        .map(
          (c, i) =>
            `<div class="cmd-item ${i === cmdIndex ? "selected" : ""}" data-idx="${i}"><span>${c.label}</span><span class="cmd-tag">${c.tag}</span></div>`,
        )
        .join("") ||
      '<div style="padding:14px;color:var(--muted);">No matches</div>';
    list
      .querySelectorAll(".cmd-item")
      .forEach((el) => (el.onclick = () => execCmd(Number(el.dataset.idx))));
  }
  function execCmd(i) {
    const it = cmdItems[i];
    document.getElementById("cmdPalette")?.classList.add("hidden");
    if (it) it.run();
  }
  function openCmdPalette() {
    const bd = document.getElementById("cmdPalette");
    if (!bd) return;
    bd.classList.remove("hidden");
    const inp = document.getElementById("cmdInput");
    inp.value = "";
    cmdIndex = 0;
    renderCmdList();
    inp.focus();
  }

  window.AegisProUX = {
    toggleTheme,
    openCmdPalette,
    onReset: collapseAllCards,
    onEvent(evt) {
      if (
        evt.agent &&
        ["node_start", "tool", "message", "hitl_pause"].includes(evt.type)
      )
        document
          .getElementById(`card-${evt.agent}`)
          ?.classList.remove("is-collapsed");
      if (evt.type === "tool") addToolPill(evt.agent, evt.tool, evt.args);
      if (evt.type === "tool_result")
        resolveToolPill(evt.agent, evt.tool, evt.result);
    },
  };

  document.addEventListener("DOMContentLoaded", () => {
    applyTheme(
      localStorage.getItem("agent_studio_theme") ||
        localStorage.getItem("netpulse_theme") ||
        "dark",
    );
    collapseAllCards();
    document.addEventListener("keydown", (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        openCmdPalette();
      } else if (
        !document.getElementById("cmdPalette")?.classList.contains("hidden")
      ) {
        if (e.key === "Escape")
          document.getElementById("cmdPalette")?.classList.add("hidden");
        else if (e.key === "ArrowDown") {
          e.preventDefault();
          cmdIndex = Math.min(cmdItems.length - 1, cmdIndex + 1);
          renderCmdList();
        } else if (e.key === "ArrowUp") {
          e.preventDefault();
          cmdIndex = Math.max(0, cmdIndex - 1);
          renderCmdList();
        } else if (e.key === "Enter") {
          e.preventDefault();
          execCmd(cmdIndex);
        }
      }
    });
    document.getElementById("cmdInput")?.addEventListener("input", () => {
      cmdIndex = 0;
      renderCmdList();
    });
    document.getElementById("cmdPalette")?.addEventListener("click", (e) => {
      if (e.target.id === "cmdPalette")
        document.getElementById("cmdPalette")?.classList.add("hidden");
    });
  });
})();
