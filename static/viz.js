(() => {
  const SVG_NS = "http://www.w3.org/2000/svg";
  const ENT_EDGES = [
    ["START", "change_intake_parser", "M68,108 C88,108 94,108 112,108"],
    [
      "change_intake_parser",
      "topology_blast_analyst",
      "M225,98 C248,98 246,42 268,42",
    ],
    [
      "change_intake_parser",
      "network_compliance_auditor",
      "M225,108 C246,108 248,108 268,108",
    ],
    [
      "change_intake_parser",
      "sla_capacity_risk_engine",
      "M225,118 C248,118 246,174 268,174",
    ],
    [
      "topology_blast_analyst",
      "analysis_join",
      "M412,42 C432,42 430,96 448,96",
    ],
    [
      "network_compliance_auditor",
      "analysis_join",
      "M412,108 C430,108 430,108 448,108",
    ],
    [
      "sla_capacity_risk_engine",
      "analysis_join",
      "M412,174 C432,174 430,120 448,120",
    ],
    [
      "analysis_join",
      "noc_gatekeeper_router",
      "M525,108 C540,108 542,108 556,108",
    ],
    [
      "noc_gatekeeper_router",
      "path_remediation_architect",
      "M617,84 C638,44 670,42 710,42",
    ],
    [
      "noc_gatekeeper_router",
      "cab_signoff_gate",
      "M676,108 C726,108 748,108 792,108",
    ],
    [
      "path_remediation_architect",
      "cab_signoff_gate",
      "M860,42 C884,42 850,65 850,82",
    ],
    [
      "cab_signoff_gate",
      "mop_commit_executor",
      "M906,108 C920,108 924,108 938,108",
    ],
  ];
  let runStartTs = 0,
    tasks = {},
    tickerId = null;

  function bindNodeClicks(svg) {
    svg.querySelectorAll(".dag-node[id]").forEach((g) => {
      g.onclick = () => {
        const agentId = g.id.replace(/^(dag-|cdag-|sdag-)/, "");
        const card = document.getElementById(`card-${agentId}`);
        if (!card) return;
        card.classList.remove("is-collapsed");
        card.scrollIntoView({ behavior: "smooth", block: "center" });
        card.classList.remove("card-spotlight");
        void card.offsetWidth;
        card.classList.add("card-spotlight");
      };
    });
  }

  function upgradeEnterpriseSvg() {
    const svg = document.getElementById("dagSvg");
    if (!svg) return;
    [...svg.querySelectorAll("path.dag-edge")].forEach((p, i) => {
      const s = ENT_EDGES[i];
      if (!s) return;
      p.setAttribute("d", s[2]);
      p.dataset.from = s[0];
      p.dataset.to = s[1];
    });
    bindNodeClicks(svg);
  }

  const origDraw = window.drawDynamicGraph;
  window.drawDynamicGraph = function (svgId, wf, idPrefix = "cdag-") {
    if (origDraw) origDraw(svgId, wf, idPrefix);
    const svg = document.getElementById(svgId);
    if (!svg || !wf) return;
    const edges = wf.edges || [];
    [...svg.querySelectorAll("path.dag-edge")].forEach((p, idx) => {
      const m = (p.getAttribute("d") || "").match(
        /^M([\d.]+),([\d.]+)\s+L([\d.]+),([\d.]+)$/,
      );
      if (m) {
        const [, x1, y1, x2, y2] = m.map(Number),
          mx = (x1 + x2) / 2;
        p.setAttribute(
          "d",
          `M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}`,
        );
      }
      if (edges[idx]) {
        p.dataset.from = edges[idx].source;
        p.dataset.to = edges[idx].target;
      }
    });
    bindNodeClicks(svg);
  };

  function getActiveSvg() {
    const ent = document.getElementById("enterpriseDagWrapper");
    return ent && !ent.classList.contains("hidden")
      ? document.getElementById("dagSvg")
      : document.getElementById("customDagSvg");
  }

  function setIncomingEdges(agentId, cls) {
    const svg = getActiveSvg();
    if (!svg) return;
    svg.querySelectorAll(`path.dag-edge[data-to="${agentId}"]`).forEach((p) => {
      p.classList.remove("edge-flow", "edge-done", "edge-skipped");
      if (cls) p.classList.add(cls);
      if (cls === "edge-flow" && !p._pkt) {
        const c = document.createElementNS(SVG_NS, "circle");
        c.setAttribute("r", "4");
        c.setAttribute("class", "dag-packet");
        const a = document.createElementNS(SVG_NS, "animateMotion");
        a.setAttribute("dur", "0.85s");
        a.setAttribute("repeatCount", "indefinite");
        a.setAttribute("path", p.getAttribute("d"));
        c.appendChild(a);
        svg.appendChild(c);
        p._pkt = c;
      } else if (cls !== "edge-flow" && p._pkt) {
        p._pkt.remove();
        p._pkt = null;
      }
    });
  }

  function clearPackets() {
    document.querySelectorAll(".dag-packet").forEach((el) => el.remove());
    document.querySelectorAll("path.dag-edge").forEach((p) => {
      p._pkt = null;
      p.classList.remove("edge-flow", "edge-done", "edge-skipped");
    });
  }

  function nodeKind(id) {
    if (
      [
        "change_intake_parser",
        "sla_capacity_risk_engine",
        "noc_gatekeeper_router",
        "mop_commit_executor",
      ].includes(id)
    )
      return "det";
    return id.includes("cab") || id.includes("hitl") || id.includes("approval")
      ? "hitl"
      : "llm";
  }

  function renderGantt() {
    const panel = document.getElementById("ganttPanel"),
      list = Object.values(tasks);
    if (!panel || !list.length) return;
    panel.classList.remove("hidden");
    const now = Math.max(200, performance.now() - runStartTs),
      maxEnd = Math.max(now, ...list.map((t) => t.endMs || now));
    const sum = list.reduce(
      (a, t) => a + (t.durationMs || (t.endMs || now) - t.startMs),
      0,
    );
    const wall = Math.max(1, Math.max(...list.map((t) => t.endMs || now)));
    panel.innerHTML =
      `<div class="gantt-head"><span><strong>PARALLEL EXECUTION WATERFALL</strong> · Wall: ${Math.round(wall)} ms · Total Node Time: ${Math.round(sum)} ms</span><span class="gantt-speedup">${(sum / wall).toFixed(2)}× Parallel Speedup</span></div>` +
      list
        .map((t) => {
          const end = t.endMs ?? now,
            dur = t.durationMs ?? Math.max(20, Math.round(end - t.startMs));
          return `<div class="gantt-row"><div class="gantt-label" onclick="document.getElementById('card-${t.id}')?.scrollIntoView({behavior:'smooth',block:'center'})">${t.id}</div><div class="gantt-track"><div class="gantt-bar ${t.kind} ${t.endMs == null ? "running" : ""}" style="left:${Math.min(96, (t.startMs / maxEnd) * 100).toFixed(1)}%;width:${Math.max(1.5, ((end - t.startMs) / maxEnd) * 100).toFixed(1)}%;"></div></div><div class="gantt-ms">${dur} ms</div></div>`;
        })
        .join("");
  }

  window.AegisViz = {
    getRunStartTs() {
      return runStartTs;
    },
    onReset() {
      if (tickerId) clearInterval(tickerId);
      tickerId = null;
      clearPackets();
      tasks = {};
      runStartTs = performance.now();
      document.getElementById("ganttPanel")?.classList.add("hidden");
    },
    onEvent(evt) {
      if (!runStartTs) runStartTs = performance.now();
      if (evt.type === "session") {
        if (tickerId) clearInterval(tickerId);
        tickerId = setInterval(renderGantt, 120);
      } else if (["node_start", "tool", "message"].includes(evt.type)) {
        const id = evt.agent;
        if (!id || id === "workflow" || id === "user") return;
        if (!tasks[id]) {
          tasks[id] = {
            id,
            kind: nodeKind(id),
            startMs: performance.now() - runStartTs,
            endMs: null,
            durationMs: null,
          };
          setIncomingEdges(id, "edge-flow");
          renderGantt();
        }
      } else if (evt.type === "node_complete") {
        const t = tasks[evt.agent];
        if (t) {
          t.durationMs = evt.elapsed_ms;
          t.endMs = Math.max(
            t.startMs + evt.elapsed_ms,
            performance.now() - runStartTs,
          );
          setIncomingEdges(evt.agent, "edge-done");
          renderGantt();
        }
      } else if (evt.type === "hitl_pause") {
        if (tickerId) clearInterval(tickerId);
        setIncomingEdges(evt.agent, "edge-done");
        renderGantt();
      } else if (evt.type === "done") {
        if (tickerId) clearInterval(tickerId);
        clearPackets();
        const svg = getActiveSvg();
        svg?.querySelectorAll("path.dag-edge").forEach((p) => {
          if (tasks[p.dataset.to]) p.classList.add("edge-done");
          else if (!evt.paused) p.classList.add("edge-skipped");
        });
        renderGantt();
      }
    },
  };
  document.addEventListener("DOMContentLoaded", upgradeEnterpriseSvg);
})();
