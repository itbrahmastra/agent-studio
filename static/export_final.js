(() => {
  let stageText = {};
  let lastSnapshot = {};
  let lastExecuted = [];
  let savedFiles = [];
  let selectedTarget = "__FINAL__";

  function cleanText(val) {
    return (val || "").trim();
  }

  function getStagesList() {
    const stages = [];
    const seen = new Set();
    const order = [...lastExecuted];
    document.querySelectorAll('#runPipeline [id^="out-"]').forEach((el) => {
      const id = el.id.replace("out-", "");
      if (!order.includes(id)) order.push(id);
    });

    for (const id of order) {
      if (seen.has(id)) continue;
      let txt = cleanText(stageText[id]);
      if (!txt) {
        const el = document.getElementById(`out-${id}`);
        txt = cleanText(el?.dataset?.rawJson || el?.textContent);
      }
      if (txt) {
        seen.add(id);
        stages.push({ id, text: txt });
      }
    }
    if (
      lastSnapshot?.certificate?.certificate_id &&
      !seen.has("mop_certificate")
    ) {
      stages.push({
        id: "mop_certificate",
        text: JSON.stringify(lastSnapshot.certificate, null, 2),
      });
    }
    return stages;
  }

  function resolveSelection() {
    const stages = getStagesList();
    if (!stages.length)
      return { mode: "none", id: "empty", text: "", stages: [] };

    if (selectedTarget === "__ALL__") {
      return {
        mode: "all",
        id: "all_stages",
        stages,
        text: stages
          .map((s, i) => `===== STAGE ${i + 1}: ${s.id} =====\n${s.text}`)
          .join("\n\n"),
      };
    }

    if (selectedTarget === "__FINAL__") {
      const last = stages[stages.length - 1];
      return { mode: "single", id: last.id, text: last.text, stages: [last] };
    }

    const found =
      stages.find((s) => s.id === selectedTarget) || stages[stages.length - 1];
    return { mode: "single", id: found.id, text: found.text, stages: [found] };
  }

  function formatBodyMd(txt) {
    if (txt.startsWith("{")) {
      try {
        return "```json\n" + JSON.stringify(JSON.parse(txt), null, 2) + "\n```";
      } catch {}
    }
    return txt;
  }

  function buildMarkdown(sel) {
    const wfName = window.activeWf?.name || "Workflow";
    const prompt = cleanText(document.getElementById("prompt")?.value);
    const header = [
      `# ${wfName} — ${sel.mode === "all" ? "All Stages Output" : `Stage Output (${sel.id})`}`,
      `- **Workflow ID:** ${window.activeWf?.id || "custom"}`,
      `- **Exported At:** ${new Date().toISOString()}`,
      prompt ? `- **Prompt:** ${prompt}` : "",
      "",
      "---",
      "",
    ]
      .filter((x) => x !== null)
      .join("\n");

    if (sel.mode === "all") {
      const sections = sel.stages
        .map(
          (s, i) => `## Stage ${i + 1}: \`${s.id}\`\n\n${formatBodyMd(s.text)}`,
        )
        .join("\n\n---\n\n");
      return `${header}${sections}\n`;
    }
    return `${header}## Stage: \`${sel.id}\`\n\n${formatBodyMd(sel.text)}\n`;
  }

  function buildJson(sel) {
    const stageMap = {};
    sel.stages.forEach((s) => {
      stageMap[s.id] = s.text;
    });
    return JSON.stringify(
      {
        workflow_id: window.activeWf?.id || "custom",
        workflow_name: window.activeWf?.name || "Workflow",
        exported_at: new Date().toISOString(),
        prompt: cleanText(document.getElementById("prompt")?.value),
        selection: sel.mode === "all" ? "all_stages" : sel.id,
        output: sel.mode === "all" ? stageMap : sel.text,
        stages: stageMap,
        state_snapshot: lastSnapshot,
      },
      null,
      2,
    );
  }

  function downloadFile(filename, content, mime) {
    const blob = new Blob([content], { type: mime });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    window.AegisUX?.toast?.(`Downloaded ${filename}`, "ok");
  }

  function fileBase(stageId) {
    const wf = (window.activeWf?.id || "workflow").replace(
      /[^a-zA-Z0-9_-]/g,
      "_",
    );
    const st = (stageId || "output").replace(/[^a-zA-Z0-9_-]/g, "_");
    const ts = new Date().toISOString().replace(/[:.]/g, "-").slice(0, 19);
    return `${wf}_${st}_${ts}`;
  }

  function exportFinal(ext, overrideStageId = null) {
    if (overrideStageId) selectedTarget = overrideStageId;
    const sel = resolveSelection();
    if (!sel.text)
      return window.showError(
        "No stage output available yet. Run a workflow first.",
      );
    const base = fileBase(sel.id);
    if (ext === "md")
      downloadFile(
        `${base}.md`,
        buildMarkdown(sel),
        "text/markdown;charset=utf-8",
      );
    else if (ext === "txt")
      downloadFile(`${base}.txt`, sel.text, "text/plain;charset=utf-8");
    else if (ext === "json")
      downloadFile(
        `${base}.json`,
        buildJson(sel),
        "application/json;charset=utf-8",
      );
  }

  async function saveToServer(btn) {
    const sel = resolveSelection();
    if (!sel.text) return window.showError("No stage output available yet.");
    btn?.classList.add("is-loading");
    try {
      const res = await fetch("/api/outputs/save", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          filename_base: fileBase(sel.id),
          workflow_id: window.activeWf?.id || "custom",
          final_stage_id: sel.id,
          markdown: buildMarkdown(sel),
          raw_text: sel.text,
          bundle_json: buildJson(sel),
        }),
      });
      const data = await res.json();
      if (!res.ok) return window.showError(data.detail || "Save failed");
      window.AegisUX?.toast?.(`Saved to ${data.saved_md}`, "ok");
      await refreshSavedOutputs();
    } finally {
      btn?.classList.remove("is-loading");
    }
  }

  async function refreshSavedOutputs() {
    try {
      const data = await (await fetch("/api/outputs")).json();
      savedFiles = data.files || [];
      const cnt = document.getElementById("savedOutCount");
      if (cnt) cnt.textContent = savedFiles.length;
      const list = document.getElementById("savedOutputsList");
      if (list) {
        list.innerHTML = savedFiles.length
          ? savedFiles
              .map(
                (f) => `
              <div class="pending-item">
                <div><code>outputs/${f.name}</code> <span style="color:var(--muted);">(${(f.size_bytes / 1024).toFixed(1)} KB · ${f.modified_at})</span></div>
                <a class="btn btn-secondary" style="padding:4px 10px;font-size:12px;text-decoration:none;" href="/api/outputs/${encodeURIComponent(f.name)}" download="${f.name}">⬇ Download</a>
              </div>`,
              )
              .join("")
          : '<div style="font-size:12.5px;color:var(--muted);margin-top:6px;">No files saved to outputs/ yet.</div>';
      }
    } catch {}
  }

  function injectPerCardDownloadButtons() {
    document.querySelectorAll("#runPipeline .card").forEach((card) => {
      const id = card.id.replace("card-", "");
      const row = card.querySelector(".pill-row");
      if (!row || row.querySelector(".btn-dl-stage")) return;
      const dl = document.createElement("button");
      dl.className = "btn-copy btn-dl-stage";
      dl.title = `Download ${id} output (.md)`;
      dl.textContent = "⬇";
      dl.onclick = (e) => {
        e.stopPropagation();
        exportFinal("md", id);
      };
      row.insertBefore(dl, row.children[1] || null);
    });
  }

  function updateSelectionMeta() {
    const sel = resolveSelection();
    const metaEl = document.getElementById("exportCharMeta");
    if (metaEl)
      metaEl.textContent = `${sel.text.length.toLocaleString()} chars`;
  }

  function renderExportBar() {
    const bar = document.getElementById("finalExportBar");
    if (!bar) return;
    const stages = getStagesList();
    if (!stages.length) {
      bar.classList.add("hidden");
      return;
    }

    injectPerCardDownloadButtons();
    const finalStage = stages[stages.length - 1];
    const options = [
      `<option value="__FINAL__">Final Stage: ${finalStage.id} (${finalStage.text.length.toLocaleString()} chars)</option>`,
      `<option value="__ALL__">All Stages Combined (${stages.length} stages)</option>`,
      ...stages.map(
        (s, i) =>
          `<option value="${s.id}">Stage ${i + 1}: ${s.id} (${s.text.length.toLocaleString()} chars)</option>`,
      ),
    ].join("");

    bar.classList.remove("hidden");
    bar.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;">
        <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
          <strong style="font-size:14px;color:var(--green);">✔ Outputs Ready</strong>
          <select id="exportStageSelect" style="width:auto;min-width:250px;padding:6px 10px;font-size:12.5px;font-weight:600;">${options}</select>
          <span id="exportCharMeta" style="font-size:12px;color:var(--muted);"></span>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
          <button class="btn" style="padding:6px 12px;font-size:12px;" onclick="window.AegisExport.exportFinal('md')">⬇ Export .MD</button>
          <button class="btn btn-secondary" style="padding:6px 12px;font-size:12px;" onclick="window.AegisExport.exportFinal('txt')">⬇ Export .TXT</button>
          <button class="btn btn-secondary" style="padding:6px 12px;font-size:12px;" onclick="window.AegisExport.exportFinal('json')">⬇ Export .JSON</button>
          <button class="btn btn-green" style="padding:6px 12px;font-size:12px;" onclick="window.AegisExport.saveToServer(this)">💾 Save to outputs/</button>
          <button class="btn btn-secondary" style="padding:6px 12px;font-size:12px;" onclick="document.getElementById('savedOutputsDrawer')?.classList.toggle('hidden')">📁 Saved (<span id="savedOutCount">${savedFiles.length}</span>)</button>
        </div>
      </div>
      <div id="savedOutputsDrawer" class="hidden" style="margin-top:10px;padding-top:10px;border-top:1px solid var(--border);">
        <strong style="font-size:12.5px;">Saved Files in <code>outputs/</code></strong>
        <div id="savedOutputsList"></div>
      </div>`;

    const selEl = document.getElementById("exportStageSelect");
    if (selEl) {
      if ([...selEl.options].some((o) => o.value === selectedTarget))
        selEl.value = selectedTarget;
      else selectedTarget = "__FINAL__";
      selEl.onchange = (e) => {
        selectedTarget = e.target.value;
        updateSelectionMeta();
      };
    }
    updateSelectionMeta();
    refreshSavedOutputs();
  }

  const origSnap = window.applyStateSnapshot;
  window.applyStateSnapshot = function (st) {
    if (origSnap) origSnap(st);
    lastSnapshot = st || {};
    setTimeout(renderExportBar, 50);
  };

  const origRenderCC = window.renderCommandCenter;
  window.renderCommandCenter = function () {
    if (origRenderCC) origRenderCC();
    injectPerCardDownloadButtons();
  };

  window.AegisExport = {
    exportFinal,
    saveToServer,
    onReset() {
      stageText = {};
      lastSnapshot = {};
      lastExecuted = [];
      selectedTarget = "__FINAL__";
      document.getElementById("finalExportBar")?.classList.add("hidden");
    },
    onEvent(evt) {
      if (evt.type === "message" && evt.agent) {
        stageText[evt.agent] = (stageText[evt.agent] || "") + evt.text;
      } else if (evt.type === "state_snapshot") {
        lastSnapshot = evt.state || {};
      } else if (evt.type === "done") {
        lastExecuted = evt.executed_nodes || [];
        if (!evt.paused) renderExportBar();
      }
    },
  };

  document.addEventListener("DOMContentLoaded", () => {
    refreshSavedOutputs();
    injectPerCardDownloadButtons();
  });
})();
