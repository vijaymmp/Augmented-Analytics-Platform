/**
 * scenario_panel.js — What-If Scenario Panel
 * Handles: prompt chips, textarea, parse preview, history log,
 *          and the AI narrative typing animation.
 */

const ScenarioPanel = (() => {
    const MAX_HISTORY = 5;
    let _history = [];
    let _lastScenarioResult = null;
    let _typingTimeout = null;

    /* ── Prompt Chips ───────────────────────────────────────── */
    function initChips() {
        document.querySelectorAll('.prompt-chip').forEach(chip => {
            chip.addEventListener('click', () => {
                const prompt = chip.dataset.prompt;
                document.getElementById('scenarioInput').value = prompt;
                _triggerParsePreview(prompt);
                document.getElementById('scenarioInput').focus();
            });
        });
    }

    /* ── Parse Preview ──────────────────────────────────────── */
    function _triggerParsePreview(text) {
        if (!text.trim()) {
            document.getElementById('scenarioParsed').hidden = true;
            return;
        }
        fetch('/api/parse-scenario', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ natural_language: text }),
        })
            .then(r => r.json())
            .then(data => {
                if (!data.success) return;
                const p = data.params;
                const pEl = document.getElementById('scenarioParsed');
                document.getElementById('parsedFactor').textContent =
                    `📌 ${p.factor.replace(/_/g, ' ')}`;
                document.getElementById('parsedChange').textContent =
                    `📊 ${(p.change * 100).toFixed(0)}%`;
                document.getElementById('parsedDirection').textContent =
                    `${p.direction === 'increase' ? '⬆️' : '⬇️'} ${p.direction}`;
                pEl.hidden = false;
            })
            .catch(() => {/* silently fail parse preview */ });
    }

    function initParseDebounce() {
        const ta = document.getElementById('scenarioInput');
        let timer;
        ta.addEventListener('input', () => {
            clearTimeout(timer);
            timer = setTimeout(() => _triggerParsePreview(ta.value), 600);
        });
    }

    /* ── History ─────────────────────────────────────────────── */
    function addToHistory(scenarioText, deltaStr, result) {
        _history.unshift({ text: scenarioText, delta: deltaStr, result });
        if (_history.length > MAX_HISTORY) _history.pop();
        _renderHistory();
        document.getElementById('historySection').hidden = false;
    }

    function _renderHistory() {
        const list = document.getElementById('historyList');
        list.innerHTML = '';
        _history.forEach((item, i) => {
            const li = document.createElement('li');
            li.className = 'history-item';
            const isPos = parseFloat(item.delta) >= 0;

            const textSpan = document.createElement('span');
            textSpan.className = 'history-item-text';
            textSpan.title = item.text;
            textSpan.textContent = item.text;

            const badgeSpan = document.createElement('span');
            badgeSpan.className = `delta-badge ${isPos ? 'delta-pos' : 'delta-neg'}`;
            badgeSpan.textContent = item.delta;

            li.appendChild(textSpan);
            li.appendChild(badgeSpan);
            li.style.animationDelay = `${i * 0.05}s`;
            li.addEventListener('click', () => {
                document.getElementById('scenarioInput').value = item.text;
                _triggerParsePreview(item.text);
            });
            list.appendChild(li);
        });
    }

    /* ── Store last scenario result (for narrative) ─────────── */
    function setLastScenarioResult(result) {
        _lastScenarioResult = result;
    }

    function getLastScenarioResult() {
        return _lastScenarioResult;
    }

    /* ── Clear ───────────────────────────────────────────────── */
    function clear() {
        document.getElementById('scenarioInput').value = '';
        document.getElementById('scenarioParsed').hidden = true;
        document.getElementById('generateInsightBtn').disabled = true;
        _lastScenarioResult = null;
        resetNarrativePlaceholder();
    }

    /* ── Narrative: typing animation ─────────────────────────── */
    function renderNarrativeTyping(text) {
        const box = document.getElementById('narrativeOutput');
        box.classList.add('active');
        box.innerHTML = '<p class="narrative-text"></p>';
        const p = box.querySelector('.narrative-text');

        clearTimeout(_typingTimeout);
        let i = 0;

        const cursor = document.createElement('span');
        cursor.className = 'narrative-cursor';

        function type() {
            if (i < text.length) {
                p.textContent = text.slice(0, i + 1);
                p.appendChild(cursor);
                i++;
                // Vary typing speed slightly for realism
                const delay = (i % 7 === 0) ? 40 : 15;
                _typingTimeout = setTimeout(type, delay);
            } else {
                p.textContent = text; // Remove cursor when done
            }
        }
        type();
    }

    function resetNarrativePlaceholder() {
        clearTimeout(_typingTimeout);
        const box = document.getElementById('narrativeOutput');
        box.classList.remove('active');
        box.innerHTML = `
      <div class="narrative-placeholder">
        <div class="narrative-placeholder-icon">✨</div>
        <p>Run a scenario first, then click <strong>Generate Insight</strong> to receive an AI-powered business narrative.</p>
      </div>
    `;
        document.getElementById('narrativeMeta').hidden = true;
    }

    function renderNarrativeMeta(provider) {
        const badge = document.getElementById('providerBadge');
        const time = document.getElementById('narrativeTime');
        badge.textContent = provider === 'template_fallback' ? '📝 Template' : `🤖 ${provider.toUpperCase()}`;
        time.textContent = new Date().toLocaleTimeString();
        document.getElementById('narrativeMeta').hidden = false;
    }

    /* ── Init ────────────────────────────────────────────────── */
    function init() {
        initChips();
        initParseDebounce();
        document.getElementById('clearScenarioBtn').addEventListener('click', clear);
    }

    return {
        init,
        addToHistory,
        setLastScenarioResult,
        getLastScenarioResult,
        renderNarrativeTyping,
        renderNarrativeMeta,
        resetNarrativePlaceholder,
        clear,
    };
})();
