/**
 * app.js — Main application orchestrator v2.0
 * Wires all modules: Charts, TimeSlider, ScenarioPanel, Auth, SavedScenarios
 * + new features: CSV Upload, OpenAI Key Settings, Export PDF
 */

(() => {
    /* ── State ───────────────────────────────────────────────── */
    const state = {
        currentDataset: null,
        forecastResult: null,
        scenarioResult: null,
        lastNarrative: null,
        periods: 12,
        freq: 'MS',
        // Settings
        llmProvider: sessionStorage.getItem('dtm_provider') || 'template',
        openaiKey: sessionStorage.getItem('dtm_api_key') || '',
    };

    /* ── DOM refs ─────────────────────────────────────────────── */
    const $ = id => document.getElementById(id);
    const datasetSelect = $('datasetSelect');
    const periodsInput = $('periodsInput');
    const runForecastBtn = $('runForecastBtn');
    const runScenarioBtn = $('runScenarioBtn');
    const genInsightBtn = $('generateInsightBtn');
    const loadingOverlay = $('loadingOverlay');

    /* ── Helpers ──────────────────────────────────────────────── */
    function showLoading(text = 'Analyzing temporal data…') {
        loadingOverlay.querySelector('.loading-text').textContent = text;
        loadingOverlay.hidden = false;
    }
    function hideLoading() { loadingOverlay.hidden = true; }

    function fmt(num) {
        return Number(num).toLocaleString('en-US', { maximumFractionDigits: 1 });
    }

    function narrativeHeaders() {
        const h = { 'Content-Type': 'application/json' };
        const key = state.openaiKey || sessionStorage.getItem('dtm_api_key') || '';
        if (key) h['X-OpenAI-Key'] = key;
        if (Auth.isLoggedIn()) h['Authorization'] = `Bearer ${Auth.getToken()}`;
        return h;
    }

    function updateKPIs(forecastResult) {
        $('kpiBaseValueNum').textContent = fmt(forecastResult.last_historical_value);
        $('kpiForecastValueNum').textContent = fmt(forecastResult.last_forecast_value);
        $('kpiGrowthNum').textContent = `${forecastResult.growth_rate > 0 ? '+' : ''}${forecastResult.growth_rate.toFixed(1)}%`;
        const dir = forecastResult.trend_direction;
        $('kpiTrendIcon').textContent = dir === 'up' ? '📈' : dir === 'down' ? '📉' : '➡️';
        $('kpiTrendText').textContent = dir.charAt(0).toUpperCase() + dir.slice(1);
        document.querySelectorAll('.kpi-value').forEach((el, i) => {
            el.style.animation = 'none'; void el.offsetHeight;
            el.style.animation = `kpi-enter 0.5s cubic-bezier(0.16,1,0.3,1) ${i * 0.08}s both`;
        });
    }

    function updateScenarioDeltaKPI(scenarioResult) {
        const card = $('kpiScenarioDelta');
        card.style.display = 'flex';
        const delta = scenarioResult.delta_pct;
        $('kpiScenarioDeltaNum').textContent = `${delta > 0 ? '+' : ''}${delta.toFixed(1)}%`;
        const valueEl = card.querySelector('.kpi-value');
        valueEl.style.background = delta >= 0
            ? 'linear-gradient(135deg, #10b981 0%, #06b6d4 100%)'
            : 'linear-gradient(135deg, #f43f5e 0%, #f59e0b 100%)';
        valueEl.style.webkitBackgroundClip = 'text';
        valueEl.style.webkitTextFillColor = 'transparent';
        valueEl.style.backgroundClip = 'text';
    }

    /* ── Refresh dataset dropdown ─────────────────────────────── */
    async function loadDatasets(selectId = null) {
        try {
            const res = await fetch('/api/datasets');
            const data = await res.json();
            if (!data.success) throw new Error(data.error);
            datasetSelect.innerHTML = data.datasets.map(d =>
                `<option value="${d.id}">${d.label}</option>`
            ).join('');
            const target = selectId || (data.datasets[0] && data.datasets[0].id);
            if (target) {
                datasetSelect.value = target;
                state.currentDataset = target;
                DataQuality.fetchReport(target);
            }
        } catch (err) {
            datasetSelect.innerHTML = '<option value="">Error loading datasets</option>';
            console.error('Dataset load error:', err);
        }
    }

    /* ── Run forecast ─────────────────────────────────────────── */
    async function runForecast() {
        state.currentDataset = datasetSelect.value;
        state.periods = Math.max(3, Math.min(36, parseInt(periodsInput.value, 10) || 12));
        periodsInput.value = state.periods;
        if (!state.currentDataset) return;

        showLoading('Running Prophet forecast…');
        runForecastBtn.disabled = true;
        try {
            const res = await fetch('/api/forecast', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    dataset: state.currentDataset,
                    periods: state.periods,
                    freq: state.freq,
                    auto_clean: DataQuality.isAutoClean(),
                }),
            });
            const data = await res.json();
            if (!data.success) throw new Error(data.error);

            state.forecastResult = data;
            state.scenarioResult = null;
            state.lastNarrative = null;
            updateKPIs(data);
            Charts.renderForecastChart(data);

            const lastHistDs = data.historical[data.historical.length - 1].ds;
            const sliderRecords = [
                ...data.historical.map(r => ({ ds: r.ds, yhat: r.y, isHistorical: true })),
                ...data.forecast.filter(r => r.ds > lastHistDs),
            ];
            TimeSlider.init(sliderRecords);

            const label = datasetSelect.options[datasetSelect.selectedIndex]?.text || state.currentDataset;
            $('chartSubtitle').textContent = `${label} — ${state.periods}-month forecast`;
            runScenarioBtn.disabled = false;
            $('kpiScenarioDelta').style.display = 'none';
            $('exportPdfBtn').disabled = false;
            ScenarioPanel.resetNarrativePlaceholder();

            // Show API key hint if provider is template
            const hint = $('narrativeKeyHint');
            if (hint) hint.hidden = (state.openaiKey.length > 0);

        } catch (err) {
            alert(`Forecast error: ${err.message}`);
            console.error(err);
        } finally {
            hideLoading();
            runForecastBtn.disabled = false;
        }
    }

    /* ── Run scenario ─────────────────────────────────────────── */
    async function runScenario() {
        const text = $('scenarioInput').value.trim();
        if (!text) { $('scenarioInput').focus(); return; }
        if (!state.forecastResult) { alert('Please run a forecast first.'); return; }

        showLoading('Simulating what-if scenario…');
        runScenarioBtn.disabled = true;
        try {
            const res = await fetch('/api/scenario', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    dataset: state.currentDataset,
                    periods: state.periods,
                    freq: state.freq,
                    auto_clean: DataQuality.isAutoClean(),
                    natural_language: text,
                }),
            });
            const data = await res.json();
            if (!data.success) throw new Error(data.error);
            state.scenarioResult = data;
            ScenarioPanel.setLastScenarioResult(data);
            Charts.overlayScenario(data);
            updateScenarioDeltaKPI(data);
            const deltaStr = `${data.delta_pct > 0 ? '+' : ''}${data.delta_pct.toFixed(1)}%`;
            ScenarioPanel.addToHistory(text, deltaStr, data);
            genInsightBtn.disabled = false;
        } catch (err) {
            alert(`Scenario error: ${err.message}`);
            console.error(err);
        } finally {
            hideLoading();
            runScenarioBtn.disabled = false;
        }
    }

    /* ── Generate AI narrative ────────────────────────────────── */
    async function generateInsight() {
        const sr = ScenarioPanel.getLastScenarioResult();
        if (!sr || !state.forecastResult) return;

        showLoading('Generating AI narrative…');
        genInsightBtn.disabled = true;
        const label = datasetSelect.options[datasetSelect.selectedIndex]?.text || state.currentDataset;
        const p = sr.parsed_params || sr.params || {};
        try {
            const res = await fetch('/api/narrative', {
                method: 'POST',
                headers: narrativeHeaders(),
                body: JSON.stringify({
                    dataset_label: label,
                    base_value: sr.base_last_value,
                    scenario_last_value: sr.scenario_last_value,
                    delta_pct: sr.delta_pct,
                    trend_direction: state.forecastResult.trend_direction,
                    scenario_description: p.raw_text || $('scenarioInput').value.trim(),
                    factor: p.factor || 'sales',
                    change_pct: p.change || 0.1,
                    direction: p.direction || 'increase',
                    provider: state.llmProvider,
                }),
            });
            const data = await res.json();
            if (!data.success) throw new Error(data.error);
            state.lastNarrative = data.narrative;
            ScenarioPanel.renderNarrativeTyping(data.narrative);
            ScenarioPanel.renderNarrativeMeta(data.provider);
        } catch (err) {
            alert(`Narrative error: ${err.message}`);
            console.error(err);
        } finally {
            hideLoading();
            genInsightBtn.disabled = false;
        }
    }

    /* ── Export PDF ───────────────────────────────────────────── */
    async function exportPdf() {
        if (!state.forecastResult) return;
        showLoading('Generating PDF report…');
        $('exportPdfBtn').disabled = true;
        try {
            // Capture Plotly chart as base64 PNG
            let chartB64 = null;
            try {
                const chartEl = document.getElementById('forecastChart');
                if (chartEl && window.Plotly) {
                    const url = await Plotly.toImage(chartEl, { format: 'png', width: 900, height: 420 });
                    chartB64 = url.split(',')[1]; // strip data:image/png;base64,
                }
            } catch (e) { console.warn('Chart capture failed:', e); }

            const label = datasetSelect.options[datasetSelect.selectedIndex]?.text || state.currentDataset;
            const fr = state.forecastResult;
            const sr = state.scenarioResult;

            const body = {
                dataset_label: label,
                kpis: {
                    base_value: fr.last_historical_value,
                    forecast_value: fr.last_forecast_value,
                    growth_rate: fr.growth_rate,
                    trend_direction: fr.trend_direction,
                },
                scenario_text: sr ? ($('scenarioInput').value.trim()) : '',
                delta_pct: sr ? sr.delta_pct : 0,
                narrative: state.lastNarrative || '',
                chart_image_b64: chartB64,
            };

            const res = await fetch('/api/export-pdf', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(body),
            });

            if (!res.ok) {
                const err = await res.json();
                throw new Error(err.error || 'PDF export failed');
            }

            const blob = await res.blob();
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url; a.download = `data_time_machine_${label.replace(/\s+/g, '_')}.pdf`;
            a.click(); URL.revokeObjectURL(url);
        } catch (err) {
            alert(`PDF export error: ${err.message}`);
            console.error(err);
        } finally {
            hideLoading();
            $('exportPdfBtn').disabled = false;
        }
    }

    /* ── CSV Upload ───────────────────────────────────────────── */
    function initUpload() {
        const uploadBtn = $('uploadCsvBtn');
        const fileInput = $('csvFileInput');
        const modal = $('uploadModal');
        const modalClose = $('uploadModalClose');
        const dropZone = $('dropZone');
        const dropInput = $('dropZoneInput');
        const status = $('uploadStatus');

        if (!uploadBtn) return;

        const showModal = () => modal.classList.add('active');
        const hideModal = () => { modal.classList.remove('active'); status.hidden = true; };

        uploadBtn.addEventListener('click', showModal);
        modalClose.addEventListener('click', hideModal);
        modal.addEventListener('click', e => { if (e.target === modal) hideModal(); });

        dropZone.addEventListener('click', () => dropInput.click());
        dropZone.addEventListener('dragover', e => { e.preventDefault(); dropZone.classList.add('drag-over'); });
        dropZone.addEventListener('dragleave', () => dropZone.classList.remove('drag-over'));
        dropZone.addEventListener('drop', e => {
            e.preventDefault(); dropZone.classList.remove('drag-over');
            const f = e.dataTransfer.files[0];
            if (f) uploadFile(f);
        });
        dropInput.addEventListener('change', () => {
            if (dropInput.files[0]) uploadFile(dropInput.files[0]);
        });

        async function uploadFile(file) {
            if (!file.name.endsWith('.csv')) {
                showStatus('error', '❌ Only .csv files are supported');
                return;
            }
            showStatus('', '⏳ Uploading…');
            const form = new FormData();
            form.append('file', file);
            try {
                const res = await fetch('/api/upload', { method: 'POST', body: form });
                const data = await res.json();
                if (!data.success) throw new Error(data.error);
                showStatus('success', `✅ "${data.meta.label}" uploaded! ${data.meta.rows} rows, ${data.meta.start_date} → ${data.meta.end_date}`);
                await loadDatasets(data.dataset_id);
                setTimeout(hideModal, 2000);
            } catch (err) {
                showStatus('error', `❌ ${err.message}`);
            }
        }

        function showStatus(type, msg) {
            status.hidden = false;
            status.className = `upload-status ${type}`;
            status.textContent = msg;
        }
    }

    /* ── Settings Modal ───────────────────────────────────────── */
    function initSettings() {
        const btn = $('settingsBtn');
        const modal = $('settingsModal');
        const closeBtn = $('settingsModalClose');
        const keyInput = $('apiKeyInput');
        const saveBtn = $('saveSettingsBtn');
        const eyeBtn = $('toggleKeyVisibility');

        if (!btn) return;

        // Restore saved values
        if (keyInput) keyInput.value = state.openaiKey;

        // Highlight active provider
        $('apiKeyGroup').style.opacity = state.llmProvider === 'template' ? '0.4' : '1';
        document.querySelectorAll('#providerToggle .toggle-btn').forEach(b => {
            b.classList.toggle('active', b.dataset.provider === state.llmProvider);
            b.addEventListener('click', () => {
                document.querySelectorAll('#providerToggle .toggle-btn').forEach(x => x.classList.remove('active'));
                b.classList.add('active');
                state.llmProvider = b.dataset.provider;
                $('apiKeyGroup').style.opacity = state.llmProvider === 'template' ? '0.4' : '1';
            });
        });

        btn.addEventListener('click', () => modal.classList.add('active'));
        closeBtn.addEventListener('click', () => modal.classList.remove('active'));
        modal.addEventListener('click', e => { if (e.target === modal) modal.classList.remove('active'); });

        eyeBtn?.addEventListener('click', () => {
            keyInput.type = keyInput.type === 'password' ? 'text' : 'password';
        });

        saveBtn.addEventListener('click', () => {
            state.openaiKey = (keyInput.value || '').trim();
            sessionStorage.setItem('dtm_api_key', state.openaiKey);
            sessionStorage.setItem('dtm_provider', state.llmProvider);
            modal.classList.remove('active');
            saveBtn.textContent = '✅ Saved!';
            setTimeout(() => { saveBtn.textContent = 'Save Settings'; }, 2000);
            // Hide hint if key provided
            const hint = $('narrativeKeyHint');
            if (hint) hint.hidden = state.openaiKey.length > 0;
        });

        // Link from hint inside narrative panel
        $('openSettingsFromHint')?.addEventListener('click', () => modal.classList.add('active'));
    }

    /* ── Saved scenarios: provide current data ────────────────── */
    function getCurrentScenarioData() {
        const sr = ScenarioPanel.getLastScenarioResult();
        if (!sr) return null;
        return {
            dataset: state.currentDataset,
            scenarioText: $('scenarioInput').value.trim(),
            deltaPct: sr.delta_pct,
            narrative: state.lastNarrative || '',
        };
    }

    /* ── Time slider event ────────────────────────────────────── */
    window.addEventListener('timePointChanged', (e) => {
        if (state.forecastResult)
            Charts.zoomToTimePoint(state.forecastResult.forecast, e.detail.index);
    });

    /* ── Wire events ──────────────────────────────────────────── */
    function wireEvents() {
        runForecastBtn.addEventListener('click', runForecast);
        runScenarioBtn.addEventListener('click', runScenario);
        genInsightBtn.addEventListener('click', generateInsight);
        $('exportPdfBtn')?.addEventListener('click', exportPdf);

        datasetSelect.addEventListener('change', () => {
            state.currentDataset = datasetSelect.value;
            DataQuality.fetchReport(datasetSelect.value);
        });
        $('clearScenarioBtn')?.addEventListener('click', () => { $('scenarioInput').value = ''; $('scenarioParsed').hidden = true; });

        $('scenarioInput')?.addEventListener('keydown', e => {
            if (e.key === 'Enter' && e.ctrlKey) { e.preventDefault(); runScenario(); }
        });
    }

    /* ── Boot ─────────────────────────────────────────────────── */
    async function init() {
        ScenarioPanel.init();
        DataQuality.init();
        wireEvents();
        initSettings();
        initUpload();
        Auth.init();
        SavedScenarios.initSaveButton(getCurrentScenarioData);

        await loadDatasets();
        if (state.currentDataset) setTimeout(runForecast, 300);
    }

    document.addEventListener('DOMContentLoaded', init);
})();
