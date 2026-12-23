(() => {
  let zoomLevel = 1,
    connectMode = false,
    connectSource = null,
    selectedStudioNode = null;

  function toast(msg, kind = "info") {
    const stack = document.getElementById("toastStack");
    if (!stack) return;
    const el = document.createElement("div");
    el.className = `toast ${kind}`;
    el.textContent = msg;
    stack.appendChild(el);
    setTimeout(() => {
      el.style.opacity = "0";
      setTimeout(() => el.remove(), 250);
    }, 3200);
  }
  function showConfirmModal(title, msg, onOk) {
    const bd = document.getElementById("confirmModal");
    if (!bd) return onOk();
    document.getElementById("modalTitle").textContent = title;
    document.getElementById("modalMsg").textContent = msg;
    bd.classList.remove("hidden");
    document.getElementById("modalCancel").onclick = () =>
      bd.classList.add("hidden");
    document.getElementById("modalOk").onclick = () => {
      bd.classList.add("hidden");
      onOk();
    };
  }

  const origErr = window.showError;
  window.showError = (msg) => {
    if (origErr) origErr(msg);
    if (msg) toast(msg, "err");
  };
  const origCopy = window.copyText;
  window.copyText = async (txt, btn) => {
    if (origCopy) await origCopy(txt, btn);
    toast("Copied to clipboard", "ok");
  };

  window.deleteWorkflow = (wfId) => {
    const wf = (window.workflowsList || []).find((x) => x.id === wfId);
    showConfirmModal(
      "Delete Workflow",
      `Delete "${wf?.name || wfId}"?`,
      async () => {
        const r = await fetch(`/api/workflows/${wfId}`, { method: "DELETE" });
        if (!r.ok)
          return window.showError((await r.json()).detail || "Delete failed");
        toast("Workflow deleted", "ok");
        await window.loadWorkflowList();
        if (window.activeWf?.id === wfId && window.workflowsList?.length)
          await window.loadActiveWorkflow(window.workflowsList[0].id);
      },
    );
  };

  function formatStructuredCard(agentId) {
    const out = document.getElementById(`out-${agentId}`);
    if (!out || out.dataset.formatted) return;
    const raw = (out.textContent || "").trim();
    if (!raw || (!raw.startsWith("{") && !raw.startsWith("```"))) return;
    let obj;
    try {
      obj = JSON.parse(raw.replace(/^```(?:json)?\s*|\s*```$/g, "").trim());
    } catch {
      return;
    }
    if (!obj || typeof obj !== "object") return;
    out.dataset.formatted = "1";
    out.dataset.rawJson = JSON.stringify(obj, null, 2);

    const pills = [];
    if (obj.disposition)
      pills.push(
        `<span class="sp-pill ${obj.disposition === "APPROVE" ? "ok" : obj.disposition === "REJECT" ? "bad" : "warn"}">${obj.disposition}</span>`,
      );
    if (obj.blast_radius_risk)
      pills.push(
        `<span class="sp-pill ${obj.blast_radius_risk === "LOW" ? "ok" : obj.blast_radius_risk === "HIGH" ? "bad" : "warn"}">Blast Risk: ${obj.blast_radius_risk}</span>`,
      );
    if (typeof obj.headroom_compliant === "boolean")
      pills.push(
        `<span class="sp-pill ${obj.headroom_compliant ? "ok" : "bad"}">N+1 Headroom: ${obj.headroom_compliant ? "PASS" : "FAIL"}</span>`,
      );
    if (typeof obj.security_rpki_compliant === "boolean")
      pills.push(
        `<span class="sp-pill ${obj.security_rpki_compliant ? "ok" : "bad"}">RPKI &amp; Scrubbing: ${obj.security_rpki_compliant ? "PASS" : "FAIL"}</span>`,
      );
    if (obj.recommended_circuit)
      pills.push(
        `<span class="sp-pill ok">Recommended: ${obj.recommended_circuit}</span>`,
      );
    if (obj.subscribers_impacted)
      pills.push(
        `<span class="sp-pill warn">${Number(obj.subscribers_impacted).toLocaleString()} Subscribers</span>`,
      );

    const bullets = [
      ...(obj.critical_risks || []),
      ...(obj.key_findings || []),
      ...(obj.failure_reasons || []),
    ];
    const summary =
      obj.redundancy_impact_summary ||
      obj.engineering_rationale ||
      obj.sla_summary ||
      "";
    out.innerHTML = `<div class="struct-wrap"><div class="struct-pills">${pills.join("")}</div>${summary ? `<div>${summary}</div>` : ""}${bullets.length ? `<ul class="struct-list">${bullets.map((b) => `<li>${b}</li>`).join("")}</ul>` : ""}<button class="raw-toggle" onclick="const r=this.nextElementSibling;r.classList.toggle('hidden');this.textContent=r.classList.contains('hidden')?'Show Raw JSON':'Hide Raw JSON';">Show Raw JSON</button><pre class="raw-json hidden">${out.dataset.rawJson.replace(/</g, "&lt;")}</pre></div>`;
  }

  function renderRedlineTable(st) {
    const panel = document.getElementById("redlinePanel");
    if (!panel) return;
    const m = st?.metrics || {};
    if (!m.current_circuit) {
      panel.classList.add("hidden");
      return;
    }
    const alt = m.best_deterministic_alternative,
      rem = st?.remediation || {};
    const altCkt = rem.recommended_circuit || alt?.circuit_id;
    const altOpex = rem.annual_opex_usd ?? alt?.annual_opex_usd;
    const altCap = rem.capacity_gbps ?? alt?.capacity_gbps;
    const altSla = rem.sla_uptime_pct ?? alt?.sla_uptime_pct;
    const altUtil = altCap
      ? ((m.peak_traffic_gbps / altCap) * 100).toFixed(1)
      : null;
    const altMargin =
      altUtil != null ? (70 - Number(altUtil)).toFixed(1) : null;
    const altSav = alt?.annual_savings_vs_current_usd;

    panel.classList.remove("hidden");
    panel.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
        <strong style="font-size:14.5px;">Side-by-Side MOP &amp; Architecture Redline (${m.change_id} · ${m.target_device})</strong>
        <span style="font-size:12px;color:var(--muted);">Peak Load: <strong>${m.peak_traffic_gbps} Gbps</strong> · Policy: ≤70% Util &amp; ≥99.99% SLA</span>
      </div>
      <table>
        <thead><tr><th>Network Attribute</th><th>Baseline (${m.current_circuit})</th><th>Proposed (${m.proposed_circuit})</th>${altCkt ? `<th>Remediated Design (${altCkt})</th>` : ""}</tr></thead>
        <tbody>
          <tr><td><strong>Annual Circuit OpEx</strong></td><td>$${Number(m.current_annual_opex_usd).toLocaleString()}/yr</td><td>$${Number(m.proposed_annual_opex_usd).toLocaleString()}/yr</td>${altCkt ? `<td>$${Number(altOpex).toLocaleString()}/yr</td>` : ""}</tr>
          <tr><td><strong>Annual OpEx Savings</strong></td><td>$0 / yr (Baseline)</td><td><span class="${m.annual_savings_usd >= 0 ? "cell-good" : "cell-bad"}">$${Number(m.annual_savings_usd).toLocaleString()}/yr</span></td>${altCkt ? `<td><span class="cell-good">${altSav != null ? `$${Number(altSav).toLocaleString()}/yr` : "Compliant ROI"}</span></td>` : ""}</tr>
          <tr><td><strong>Peak Util &amp; Headroom</strong></td><td>N+1 Baseline</td><td><span class="${m.headroom_margin_pct >= 0 ? "cell-good" : "cell-bad"}">${m.utilization_pct}% util (${m.headroom_margin_pct >= 0 ? "+" : ""}${m.headroom_margin_pct}% margin)</span></td>${altCkt ? `<td><span class="cell-good">${altUtil}% util (+${altMargin}% margin)</span></td>` : ""}</tr>
          <tr><td><strong>RPKI &amp; DDoS Scrubbing</strong></td><td>Enforced</td><td><span class="${m.rpki_bgp_valid && m.ddos_scrubbing_protected ? "cell-good" : "cell-bad"}">${m.rpki_bgp_valid && m.ddos_scrubbing_protected ? "PROTECTED" : "UNFILTERED / EXPOSED"}</span></td>${altCkt ? `<td><span class="cell-good">RPKI + INLINE SCRUB</span></td>` : ""}</tr>
          <tr><td><strong>SLA &amp; Diversity</strong></td><td>N+1 Diverse</td><td><span class="${m.sla_uptime_pct >= 99.99 && m.diverse_conduit ? "cell-good" : "cell-bad"}">${m.sla_uptime_pct}% · ${m.redundancy_tier}</span></td>${altCkt ? `<td><span class="cell-good">${altSla}% · N+1 Diverse</span></td>` : ""}</tr>
        </tbody>
      </table>`;
  }

  const origSnap = window.applyStateSnapshot;
  window.applyStateSnapshot = (st) => {
    if (origSnap) origSnap(st);
    renderRedlineTable(st);
  };

  function setViewMode(mode) {
    document
      .getElementById("segExec")
      ?.classList.toggle("active", mode === "exec");
    document
      .getElementById("segTrace")
      ?.classList.toggle("active", mode === "trace");
    document
      .getElementById("runPipeline")
      ?.classList.toggle("hidden", mode === "exec");
  }

  async function refreshPending() {
    try {
      const data = await (await fetch("/api/pending")).json();
      document.getElementById("pendingCount").textContent = data.count || 0;
      document
        .getElementById("pendingPill")
        ?.classList.toggle("hidden", !data.count);
      const dr = document.getElementById("pendingDrawer");
      if (dr) {
        dr.innerHTML =
          `<div style="display:flex;justify-content:space-between;align-items:center;"><strong>⏸ Pending Approvals (${data.count})</strong><button class="btn-copy" onclick="document.getElementById('pendingDrawer').classList.add('hidden')">Close</button></div>` +
          (data.pending || [])
            .map(
              (p) =>
                `<div class="pending-item"><div><strong>${p.run_id || "--"}</strong> (${p.workflow_name || p.workflow_id}) · <em>${(p.trigger_prompt || "").substring(0, 60)}...</em> · <span style="color:var(--muted);">${p.created_at}</span></div><button class="btn btn-green" style="padding:5px 11px;font-size:12px;" onclick="window.AegisUX.openSession('${p.session_id}')">Review &amp; Sign →</button></div>`,
            )
            .join("");
      }
    } catch {}
  }

  async function openSession(sid) {
    const r = await fetch(`/api/sessions/${sid}`);
    if (!r.ok) return toast("Session not found", "err");
    const data = await r.json();
    document.getElementById("pendingDrawer")?.classList.add("hidden");
    await window.loadActiveWorkflow(data.workflow_id);
    window.switchTab("run");
    window.resetRunUI();
    window.applyStateSnapshot(data.state);
    const map = {
      topology_blast_analyst: data.state.topology_parsed,
      network_compliance_auditor: data.state.compliance_parsed,
      path_remediation_architect: data.state.remediation,
      sla_capacity_risk_engine: data.state.metrics,
      mop_commit_executor: data.state.certificate,
    };
    Object.entries(map).forEach(([id, obj]) => {
      if (obj && Object.keys(obj).length) {
        const out = document.getElementById(`out-${id}`);
        if (out) {
          out.textContent = JSON.stringify(obj);
          formatStructuredCard(id);
        }
        document.getElementById(`card-${id}`)?.classList.remove("is-collapsed");
        window.setNodeState(id, "done");
      }
    });
    if (data.pending_interrupt) {
      window.AegisUX.onEvent({ type: "hitl_pause", ...data.pending_interrupt });
      window.dispatchEvent(
        new CustomEvent("aegis-restore-pause", {
          detail: data.pending_interrupt,
        }),
      );
      toast(
        `Restored CAB session ${data.state?.metrics?.change_id || ""}`,
        "ok",
      );
    } else
      toast(
        `Loaded audit record ${data.state?.metrics?.change_id || ""}`,
        "info",
      );
  }

  const origAudit = window.loadAudit;
  window.loadAudit = async () => {
    if (origAudit) await origAudit();
    const data = await (await fetch("/api/audit")).json(),
      rows = document.querySelectorAll("#auditBody tr");
    (data.records || []).forEach((rec, i) => {
      if (rows[i]) {
        rows[i].title = "Click to open session";
        rows[i].onclick = () => openSession(rec.session_id);
      }
    });
  };

  function validateStudioGraph() {
    const wf = window.editingWf,
      pill = document.getElementById("preflightPill");
    if (!wf || !pill || wf.mode === "enterprise_dag") return;
    const edges = wf.edges || [],
      nodes = (wf.nodes || []).map((n) => n.id),
      targets = new Set(edges.map((e) => e.target));
    const orphans = nodes.filter((id) => !targets.has(id));
    if (!edges.some((e) => e.source === "START")) {
      pill.className = "preflight-pill warn";
      pill.textContent = "⚠ Missing START edge";
    } else if (orphans.length) {
      pill.className = "preflight-pill warn";
      pill.textContent = `⚠ Unlinked: ${orphans.join(", ")}`;
    } else {
      pill.className = "preflight-pill ok";
      pill.textContent = "✓ Graph Validated";
    }
  }
  function markUnsaved(flag) {
    document.getElementById("unsavedPill")?.classList.toggle("hidden", !flag);
  }

  function renderSelectedBar() {
    const topDel = document.getElementById("topDelNodeBtn");
    if (topDel) {
      const valid = Boolean(
        selectedStudioNode &&
        selectedStudioNode !== "START" &&
        (window.editingWf?.nodes || []).some(
          (n) => n.id === selectedStudioNode,
        ),
      );
      topDel.disabled = !valid;
      topDel.textContent = valid
        ? `🗑 Delete "${selectedStudioNode}"`
        : "🗑 Delete Node";
    }
    const bar = document.getElementById("studioSelectedBar");
    if (!bar) return;
    if (!selectedStudioNode || selectedStudioNode === "START") {
      bar.innerHTML = `<span style="color:#94a3b8;">Tip: Click any node on the graph above to connect, edit, or delete it.</span>`;
      return;
    }
    const idx = (window.editingWf?.nodes || []).findIndex(
      (n) => n.id === selectedStudioNode,
    );
    if (idx === -1) {
      selectedStudioNode = null;
      renderSelectedBar();
      return;
    }
    bar.innerHTML = `
      <div>Selected Node: <strong style="color:#60a5fa;">${selectedStudioNode}</strong></div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;">
        <button class="dag-chip" onclick="window.AegisUX.startConnectFrom('${selectedStudioNode}')">🔗 Connect from ${selectedStudioNode}</button>
        <button class="dag-chip" onclick="document.querySelectorAll('#configAgents .card')[${idx}]?.scrollIntoView({behavior:'smooth',block:'center'})">✎ Jump to Card</button>
        <button class="btn-danger" style="padding:4px 10px;font-size:11.5px;" onclick="window.removeStudioNode(${idx})">🗑 Delete Node</button>
      </div>`;
  }

  function startConnectFrom(srcId) {
    connectMode = true;
    connectSource = srcId;
    window._studioPickSrc = srcId;
    const cm = document.getElementById("connectModeBtn");
    if (cm) {
      cm.classList.add("active");
      cm.textContent = `✕ Cancel (${srcId} → Pick Target)`;
    }
    const fSel = document.getElementById("edgeFromSel");
    if (fSel) fSel.value = srcId;
    window.renderStudioPreview();
    toast(`Source "${srcId}" selected — click Target node on graph`);
  }

  const origDraw = window.drawDynamicGraph;
  window.drawDynamicGraph = (svgId, wf, idPrefix = "cdag-") => {
    if (origDraw) origDraw(svgId, wf, idPrefix);
    if (svgId === "studioDagSvg") {
      validateStudioGraph();
      if (!connectMode && selectedStudioNode) {
        document
          .getElementById(`sdag-${selectedStudioNode}`)
          ?.classList.add("selected-node");
      }
      renderSelectedBar();
      document
        .getElementById(svgId)
        ?.querySelectorAll(".dag-node")
        .forEach((g) => {
          const nid = g.id ? g.id.replace(/^sdag-/, "") : "START";
          g.onclick = () => {
            if (!connectMode) {
              selectedStudioNode = nid;
              if (nid !== "START") {
                const fSel = document.getElementById("edgeFromSel");
                if (fSel) fSel.value = nid;
              }
              window.renderStudioPreview();
              return;
            }
            const cmBtn = document.getElementById("connectModeBtn");
            if (!connectSource) {
              startConnectFrom(nid);
              return;
            }
            if (nid === "START" || nid === connectSource) {
              toast(
                "Target cannot be START or same as Source. Cancelled.",
                "err",
              );
            } else if (
              (window.editingWf.edges || []).some(
                (e) => e.source === connectSource && e.target === nid,
              )
            ) {
              toast(`Edge ${connectSource} → ${nid} already exists`, "err");
            } else {
              window.editingWf.edges.push({
                source: connectSource,
                target: nid,
              });
              window._lastNewEdge = `${connectSource}->${nid}`;
              const tSel = document.getElementById("edgeToSel");
              if (tSel) tSel.value = nid;
              selectedStudioNode = nid;
              window.renderConfigView();
              markUnsaved(true);
              toast(`Connected ${connectSource} → ${nid}`, "ok");
              setTimeout(() => {
                window._lastNewEdge = null;
                window.renderStudioPreview();
              }, 1500);
            }
            connectMode = false;
            connectSource = null;
            window._studioPickSrc = null;
            if (cmBtn) {
              cmBtn.classList.remove("active");
              cmBtn.textContent = "🔗 Connect Nodes";
            }
            window.renderStudioPreview();
          };
        });
    }
  };

  const origSave = window.saveStudioWorkflow;
  window.saveStudioWorkflow = async (andRun) => {
    if (origSave) await origSave(andRun);
    markUnsaved(false);
    toast("Workflow compiled & saved!", "ok");
  };

  function injectToolbars() {
    [
      ["enterpriseDagWrapper", "dagSvg"],
      ["customDagWrapper", "customDagSvg"],
      ["studioPreviewWrapper", "studioDagSvg"],
    ].forEach(([wId, sId]) => {
      const wrap = document.getElementById(wId),
        svg = document.getElementById(sId);
      if (!wrap || !svg || wrap.querySelector(".dag-toolbar")) return;
      const vp = document.createElement("div");
      vp.className = "dag-viewport";
      svg.parentNode.insertBefore(vp, svg);
      vp.appendChild(svg);
      const bar = document.createElement("div");
      bar.className = "dag-toolbar";
      if (wId === "studioPreviewWrapper")
        bar.innerHTML = `<span id="preflightPill" class="preflight-pill ok">✓ Ready</span><button class="dag-chip" id="connectModeBtn">🔗 Connect Nodes</button>`;
      bar.innerHTML += `<button class="dag-chip" data-z="-0.15">－</button><button class="dag-chip" data-z="0">Fit</button><button class="dag-chip" data-z="0.15">＋</button><button class="dag-chip" data-fs="1">⛶ Fullscreen</button>`;
      wrap.querySelector(".dag-header").appendChild(bar);
      bar.querySelectorAll("[data-z]").forEach(
        (b) =>
          (b.onclick = () => {
            const d = Number(b.dataset.z);
            zoomLevel =
              d === 0 ? 1 : Math.max(0.6, Math.min(1.7, zoomLevel + d));
            svg.style.transform = `scale(${zoomLevel})`;
          }),
      );
      bar.querySelector("[data-fs]").onclick = () =>
        wrap.classList.toggle("fullscreen");
      const cm = bar.querySelector("#connectModeBtn");
      if (cm)
        cm.onclick = () => {
          connectMode = !connectMode;
          connectSource = null;
          window._studioPickSrc = null;
          cm.classList.toggle("active", connectMode);
          cm.textContent = connectMode
            ? "✕ Cancel (Pick Source)"
            : "🔗 Connect Nodes";
          window.renderStudioPreview();
        };
    });
  }

  function wrapBtn(fn, id) {
    const o = window[fn];
    if (o)
      window[fn] = async (...a) => {
        const b = document.getElementById(id);
        b?.classList.add("is-loading");
        try {
          return await o(...a);
        } finally {
          b?.classList.remove("is-loading");
        }
      };
  }

  window.AegisUX = {
    setViewMode,
    openSession,
    refreshPending,
    toast,
    markUnsaved,
    startConnectFrom,
    setSelectedNode: (id) => {
      selectedStudioNode = id;
      renderSelectedBar();
    },
    getSelectedNode: () => selectedStudioNode,
    togglePending: () =>
      document.getElementById("pendingDrawer")?.classList.toggle("hidden"),
    onReset: () =>
      document.getElementById("redlinePanel")?.classList.add("hidden"),
    onEvent(evt) {
      if (evt.type === "node_complete") formatStructuredCard(evt.agent);
      if (evt.type === "done") {
        document
          .querySelectorAll('[id^="out-"]')
          .forEach((el) => formatStructuredCard(el.id.replace("out-", "")));
        refreshPending();
      }
    },
  };

  document.addEventListener("DOMContentLoaded", () => {
    injectToolbars();
    refreshPending();
    wrapBtn("runAnalysis", "runBtn");
    wrapBtn("resumeHitl", "resumeBtn");
    wrapBtn("runEvalSuite", "evalBtn");
    document.getElementById("prompt")?.addEventListener("keydown", (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
        e.preventDefault();
        window.runAnalysis();
      }
    });
    document
      .getElementById("view-config")
      ?.addEventListener("input", () => markUnsaved(true));
    document.getElementById("view-config")?.addEventListener("change", () => {
      markUnsaved(true);
      validateStudioGraph();
    });
  });
})();
