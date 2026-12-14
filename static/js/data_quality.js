/**
 * data_quality.js — Fetch and render data quality report
 */

const DataQuality = (() => {
    let _report = null;
    let _expanded = false;

    /* ── Fetch quality report ─────────────────────────────────── */
    async function fetchReport(datasetId) {
        const section = document.getElementById('qualitySection');
        const subtitle = document.getElementById('qualitySubtitle');
        if (!section) return;

        section.hidden = false;
        subtitle.textContent = 'Analysing dataset…';
        document.getElementById('qualityScoreNum').textContent = '…';
        document.getElementById('qualityLabelBadge').textContent = '';

        try {
            const res = await fetch(`/api/data-quality/${datasetId}`);
            const data = await res.json();
            if (!data.success) throw new Error(data.error);
            _report = data.report;
            _render(_report);
        } catch (e) {
            subtitle.textContent = 'Could not load quality report';
            console.error('Quality report error:', e);
        }
    }

    /* ── Render report ────────────────────────────────────────── */
    function _render(r) {
        // Header
        document.getElementById('qualitySubtitle').textContent =
            `${r.label} · ${r.total_rows} rows · ${r.start_date} → ${r.end_date}`;

        // Score
        document.getElementById('qualityScoreNum').textContent = r.quality_score;

        // Label badge
        const badge = document.getElementById('qualityLabelBadge');
        badge.textContent = r.quality_label;
        badge.className = 'quality-label-badge ' + _labelClass(r.quality_score);

        // Stats grid
        const stats = document.getElementById('qualityStats');
        stats.innerHTML = [
            { label: 'Total Rows', value: r.total_rows, bad: false },
            {
                label: 'Missing Values', value: r.null_values + r.null_dates,
                bad: (r.null_values + r.null_dates) > 0
            },
            { label: 'Duplicates', value: r.duplicates, bad: r.duplicates > 0 },
            { label: 'Outliers', value: r.outliers, bad: r.outliers > 0 },
            { label: 'Month Gaps', value: r.missing_gaps, bad: r.missing_gaps > 0 },
            { label: 'After Clean', value: r.clean_rows, bad: false, good: true },
        ].map(s => `
      <div class="quality-stat-card">
        <div class="quality-stat-label">${s.label}</div>
        <div class="quality-stat-value ${s.bad && s.value > 0 ? 'bad' : s.good ? 'good' : ''}">${s.value}</div>
      </div>`).join('');

        // Issues list
        const issuesEl = document.getElementById('qualityIssues');
        if (r.issues && r.issues.length > 0) {
            issuesEl.innerHTML = r.issues.map(issue =>
                `<div class="quality-issue-item">${issue}</div>`
            ).join('');
        } else {
            issuesEl.innerHTML = '<div class="quality-clean-ok">✅ Data looks clean — no issues found!</div>';
        }

        // Auto-expand if issues exist
        if (r.needs_cleaning && !_expanded) _toggle();
    }

    function _labelClass(score) {
        if (score >= 90) return 'excellent';
        if (score >= 70) return 'good';
        if (score >= 50) return 'fair';
        return 'poor';
    }

    /* ── Toggle expand/collapse ───────────────────────────────── */
    function _toggle() {
        const body = document.getElementById('qualityBody');
        const chevron = document.getElementById('qualityChevron');
        _expanded = !_expanded;
        body.hidden = !_expanded;
        chevron.classList.toggle('open', _expanded);
    }

    /* ── Is auto-clean enabled? ───────────────────────────────── */
    function isAutoClean() {
        return document.getElementById('autoCleanToggle')?.checked ?? true;
    }

    /* ── Init ─────────────────────────────────────────────────── */
    function init() {
        document.getElementById('qualityToggle')?.addEventListener('click', _toggle);
    }

    return { init, fetchReport, isAutoClean, getReport: () => _report };
})();
