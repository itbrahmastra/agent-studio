(() => {
  const PRESETS = [
    'Build a 4-stage BGP security audit with parallel RPKI check + PeeringDB MCP lookup, a JoinNode, and a CAB approval gate',
    'Create a 3-step capacity & cost analyzer that pulls topology and uses run_python_sandbox to compute 12-month ROI',
    'Design a 5-node parallel pros vs cons architecture review with a JoinNode and final executive verdict',
  ];

  async function generateWorkflow() {
    const inp = document.getElementById('aiWfPrompt');
    const btn = document.getElementById('aiGenBtn');
    const prompt = (inp?.value || '').trim();
    if (!prompt) return window.showError('Describe the workflow you want AI to build.');

    btn?.classList.add('is-loading');
    if (btn) btn.disabled = true;
    window.showError('');
    try {
      const res = await fetch('/api/workflows/generate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ prompt }),
      });
      const data = await res.json();
      if (!res.ok) return window.showError(data.detail || 'Workflow generation failed');

      window.editingWf = data.workflow;
      window.isNewWorkflow = true;
      window.AegisUX?.setSelectedNode?.(null);
      window.switchTab('config');
      window.AegisUX?.markUnsaved?.(true);
      window.AegisUX?.toast?.(`✨ AI generated "${data.workflow.name}"! Review & click Save & Run →`, 'ok');
    } finally {
      btn?.classList.remove('is-loading');
      if (btn) btn.disabled = false;
    }
  }

  document.addEventListener('DOMContentLoaded', () => {
    const box = document.getElementById('aiPresetChips');
    if (box) {
      box.innerHTML = PRESETS.map((p, i) =>
        `<button class="btn-copy" style="padding:4px 10px;" data-p="${i}">✨ Idea ${i + 1}</button>`
      ).join('');
      box.querySelectorAll('button').forEach(b => {
        b.onclick = () => { document.getElementById('aiWfPrompt').value = PRESETS[Number(b.dataset.p)]; };
      });
    }
    document.getElementById('aiWfPrompt')?.addEventListener('keydown', e => {
      if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') { e.preventDefault(); generateWorkflow(); }
    });
  });

  window.AegisGen = { generateWorkflow };
})();
