/**
 * saved_scenarios.js — Saved Scenarios panel (requires auth)
 */

const SavedScenarios = (() => {
    let _scenarios = [];

    /* ── Load from API ────────────────────────────────────────── */
    async function load() {
        if (!Auth.isLoggedIn()) { _render([]); return; }
        try {
            const res = await fetch("/api/scenarios/saved", { headers: Auth.authHeaders() });
            const data = await res.json();
            if (data.success) { _scenarios = data.scenarios; _render(_scenarios); }
        } catch (e) { console.error("Saved scenarios load error", e); }
    }

    /* ── Save current scenario ────────────────────────────────── */
    async function save(dataset, scenarioText, deltaPct, narrative) {
        if (!Auth.isLoggedIn()) { Auth.showModal("login"); return; }
        const res = await fetch("/api/scenarios/save", {
            method: "POST",
            headers: Auth.authHeaders(),
            body: JSON.stringify({
                dataset, scenario_text: scenarioText,
                delta_pct: deltaPct, narrative
            }),
        });
        const data = await res.json();
        if (data.success) {
            _scenarios.unshift(data.scenario);
            _render(_scenarios);
            _flashSaveBtn();
        } else {
            alert("Save failed: " + (data.error || "Unknown error"));
        }
    }

    /* ── Delete ───────────────────────────────────────────────── */
    async function _delete(id) {
        const res = await fetch(`/api/scenarios/saved/${id}`, {
            method: "DELETE", headers: Auth.authHeaders(),
        });
        const data = await res.json();
        if (data.success) {
            _scenarios = _scenarios.filter(s => s.id !== id);
            _render(_scenarios);
        }
    }

    /* ── Clear local ──────────────────────────────────────────── */
    function clear() { _scenarios = []; _render([]); }

    function _escapeHtml(str) {
        const div = document.createElement("div");
        div.textContent = str ?? "";
        return div.innerHTML;
    }

    /* ── Render ───────────────────────────────────────────────── */
    function _render(list) {
        const section = document.getElementById("savedScenariosSection");
        const listEl = document.getElementById("savedScenariosList");
        const badge = document.getElementById("savedCountBadge");
        if (!section || !listEl) return;

        if (list.length === 0) {
            section.hidden = true;
            return;
        }
        section.hidden = false;
        if (badge) badge.textContent = list.length;

        listEl.innerHTML = "";
        list.forEach((sc, i) => {
            const isPos = sc.delta_pct >= 0;
            const li = document.createElement("li");
            li.className = "saved-item";
            li.style.animationDelay = `${i * 0.04}s`;
            const dsLabel = _escapeHtml(sc.dataset.replace(/_/g, " ").replace(/\b\w/g, l => l.toUpperCase()));
            const safeText = _escapeHtml(sc.scenario_text);
            li.innerHTML = `
        <div class="saved-item-body">
          <span class="saved-item-dataset">${dsLabel}</span>
          <span class="saved-item-text" title="${safeText}">${safeText}</span>
          <span class="saved-item-date">${new Date(sc.created_at).toLocaleDateString()}</span>
        </div>
        <div class="saved-item-actions">
          <span class="delta-badge ${isPos ? "delta-pos" : "delta-neg"}">${isPos ? "+" : ""}${sc.delta_pct.toFixed(1)}%</span>
          <button class="saved-delete-btn" data-id="${sc.id}" title="Delete">✕</button>
        </div>
      `;
            li.querySelector(".saved-item-body").addEventListener("click", () => {
                document.getElementById("scenarioInput").value = sc.scenario_text;
                document.getElementById("scenarioInput").dispatchEvent(new Event("input"));
            });
            li.querySelector(".saved-delete-btn").addEventListener("click", e => {
                e.stopPropagation();
                _delete(sc.id);
            });
            listEl.appendChild(li);
        });
    }

    function _flashSaveBtn() {
        const btn = document.getElementById("saveScenarioBtn");
        if (!btn) return;
        btn.textContent = "✅ Saved!";
        setTimeout(() => { btn.innerHTML = '<span>💾</span> Save'; }, 2000);
    }

    /* ── Init save button ─────────────────────────────────────── */
    function initSaveButton(getScenarioDataFn) {
        const btn = document.getElementById("saveScenarioBtn");
        if (!btn) return;
        btn.addEventListener("click", () => {
            const data = getScenarioDataFn();
            if (!data) { alert("Run a scenario first before saving."); return; }
            save(data.dataset, data.scenarioText, data.deltaPct, data.narrative);
        });
    }

    return { load, save, clear, initSaveButton };
})();
