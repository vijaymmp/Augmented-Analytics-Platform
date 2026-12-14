/**
 * charts.js — Plotly.js chart rendering module
 * Handles: baseline forecast, confidence band, scenario overlay
 */

const Charts = (() => {
  const CHART_ID = 'forecastChart';
  let _baseData = null;
  let _scenarioData = null;

  const COLORS = {
    baseline:       '#6366f1',
    baselineFill:   'rgba(99,102,241,0.12)',
    scenario:       '#f59e0b',
    scenarioFill:   'rgba(245,158,11,0.10)',
    hist:           '#06b6d4',
    grid:           'rgba(255,255,255,0.05)',
    text:           '#8b99b3',
    bg:             'rgba(0,0,0,0)',
    paperBg:        'rgba(0,0,0,0)',
  };

  const LAYOUT_BASE = {
    paper_bgcolor: COLORS.paperBg,
    plot_bgcolor:  COLORS.bg,
    font: { family: "'Inter', sans-serif", color: COLORS.text, size: 12 },
    margin: { t: 10, r: 20, b: 50, l: 60 },
    hovermode: 'x unified',
    showlegend: false,
    xaxis: {
      gridcolor: COLORS.grid,
      linecolor: 'rgba(255,255,255,0.08)',
      tickfont:  { color: COLORS.text },
      type: 'date',
      rangeslider: { visible: false },
    },
    yaxis: {
      gridcolor: COLORS.grid,
      linecolor: 'rgba(255,255,255,0.08)',
      tickfont:  { color: COLORS.text },
      zeroline: false,
    },
    hoverlabel: {
      bgcolor: 'rgba(13,22,40,0.95)',
      bordercolor: 'rgba(99,102,241,0.5)',
      font: { family: "'Inter', sans-serif", size: 13 },
    },
    transition: { duration: 600, easing: 'cubic-in-out' },
  };

  const PLOTLY_CONFIG = {
    displayModeBar: true,
    modeBarButtonsToRemove: ['select2d', 'lasso2d', 'autoScale2d', 'hoverCompareCartesian'],
    displaylogo: false,
    responsive: true,
  };

  /**
   * Build traces from forecast API response.
   */
  function _buildTraces(forecastResult) {
    const hist = forecastResult.historical;
    const fc   = forecastResult.forecast;
    const lastHistDate = hist[hist.length - 1].ds;

    // Split forecast into "fitted" (over historical) and "future"
    const futureFc = fc.filter(r => r.ds > lastHistDate);

    const dates_fc  = fc.map(r => r.ds);
    const upper_fc  = fc.map(r => r.yhat_upper);
    const lower_fc  = fc.map(r => r.yhat_lower);

    const traces = [
      // Confidence band (upper + lower shading)
      {
        x: [...dates_fc, ...dates_fc.slice().reverse()],
        y: [...upper_fc, ...lower_fc.slice().reverse()],
        fill: 'toself',
        fillcolor: COLORS.baselineFill,
        line: { color: 'transparent' },
        type: 'scatter',
        mode: 'none',
        showlegend: false,
        hoverinfo: 'skip',
        name: 'Confidence Band',
      },
      // Historical actual
      {
        x: hist.map(r => r.ds),
        y: hist.map(r => r.y),
        type: 'scatter',
        mode: 'lines+markers',
        name: 'Actual',
        line: { color: COLORS.hist, width: 2.5, dash: 'solid' },
        marker: { size: 5, color: COLORS.hist },
        hovertemplate: '<b>Actual</b>: %{y:,.0f}<extra></extra>',
      },
      // Forecast line (future only)
      {
        x: futureFc.map(r => r.ds),
        y: futureFc.map(r => r.yhat),
        type: 'scatter',
        mode: 'lines',
        name: 'Forecast',
        line: { color: COLORS.baseline, width: 2.5, dash: 'dot' },
        hovertemplate: '<b>Forecast</b>: %{y:,.0f}<extra></extra>',
      },
      // All-forecast line for smooth continuity
      {
        x: dates_fc,
        y: fc.map(r => r.yhat),
        type: 'scatter',
        mode: 'lines',
        name: 'Trend',
        line: { color: COLORS.baseline, width: 1.5 },
        opacity: 0.3,
        hoverinfo: 'skip',
        showlegend: false,
      },
    ];

    return traces;
  }

  /**
   * Render the baseline forecast chart.
   */
  function renderForecastChart(forecastResult) {
    _baseData = forecastResult;
    _scenarioData = null;

    const el = document.getElementById(CHART_ID);
    document.getElementById('chartEmptyState').style.display = 'none';
    el.style.display = 'block';

    const traces = _buildTraces(forecastResult);

    Plotly.newPlot(CHART_ID, traces, { ...LAYOUT_BASE }, PLOTLY_CONFIG).then(() => {
      // Animate in
      el.style.opacity = '0';
      requestAnimationFrame(() => {
        el.style.transition = 'opacity 0.5s ease';
        el.style.opacity = '1';
      });
    });

    document.getElementById('chartLegend').hidden = false;
    document.getElementById('legendScenario').hidden = true;
  }

  /**
   * Overlay a scenario forecast on the existing chart.
   */
  function overlayScenario(scenarioResult) {
    _scenarioData = scenarioResult;
    if (!_baseData) return;

    const scFc = scenarioResult.scenario_forecast;
    const lastHistDate = _baseData.historical[_baseData.historical.length - 1].ds;
    const futureScFc = scFc.filter(r => r.ds > lastHistDate);

    const scenarioTraces = [
      // Scenario confidence band
      {
        x: [...scFc.map(r => r.ds), ...scFc.map(r => r.ds).reverse()],
        y: [...scFc.map(r => r.yhat_upper), ...scFc.map(r => r.yhat_lower).reverse()],
        fill: 'toself',
        fillcolor: COLORS.scenarioFill,
        line: { color: 'transparent' },
        type: 'scatter',
        mode: 'none',
        hoverinfo: 'skip',
        name: 'Scenario Band',
        showlegend: false,
      },
      // Scenario forecast line
      {
        x: futureScFc.map(r => r.ds),
        y: futureScFc.map(r => r.yhat),
        type: 'scatter',
        mode: 'lines',
        name: 'Scenario',
        line: { color: COLORS.scenario, width: 2.5, dash: 'dashdot' },
        hovertemplate: '<b>Scenario</b>: %{y:,.0f}<extra></extra>',
      },
    ];

    // Re-render base then add scenario
    const baseLine = _buildTraces(_baseData);
    Plotly.react(CHART_ID, [...baseLine, ...scenarioTraces], { ...LAYOUT_BASE }, PLOTLY_CONFIG);

    document.getElementById('legendScenario').hidden = false;
  }

  /**
   * Zoom/pan chart to a specific time point index.
   */
  function zoomToTimePoint(forecastRecords, index) {
    if (!forecastRecords || forecastRecords.length === 0) return;
    const allDates = forecastRecords.map(r => r.ds);
    const windowSize = Math.max(6, Math.floor(forecastRecords.length * 0.35));
    const start = Math.max(0, index - Math.floor(windowSize / 2));
    const end   = Math.min(allDates.length - 1, start + windowSize);

    Plotly.relayout(CHART_ID, {
      'xaxis.range': [allDates[start], allDates[end]],
    });
  }

  /**
   * Reset chart to full view.
   */
  function resetZoom() {
    Plotly.relayout(CHART_ID, { 'xaxis.autorange': true });
  }

  return { renderForecastChart, overlayScenario, zoomToTimePoint, resetZoom };
})();
