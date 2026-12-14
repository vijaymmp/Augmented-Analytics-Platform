/**
 * time_slider.js — Temporal Slider component
 * Manages the time-travel navigator and emits timePointChanged events.
 */

const TimeSlider = (() => {
    let _forecastRecords = [];
    let _slider = null;
    let _initialized = false;

    function _fmt(dateStr) {
        const d = new Date(dateStr + 'T00:00:00');
        return d.toLocaleDateString('en-US', { year: 'numeric', month: 'short' });
    }

    function _updateTrack(pct) {
        if (_slider) {
            _slider.style.setProperty('--pct', pct + '%');
        }
    }

    function _onSliderInput() {
        const idx = parseInt(_slider.value, 10);
        const record = _forecastRecords[idx];
        if (!record) return;

        const dateLabel = _fmt(record.ds);
        document.getElementById('sliderDateDisplay').textContent = dateLabel;
        document.getElementById('bubbleForecastValue').textContent =
            Number(record.yhat).toLocaleString('en-US', { maximumFractionDigits: 0 });

        const pct = (idx / Math.max(_forecastRecords.length - 1, 1)) * 100;
        _updateTrack(pct);

        // Dispatch custom event for app.js to pick up
        window.dispatchEvent(new CustomEvent('timePointChanged', { detail: { index: idx, record } }));
    }

    /**
     * Initialize the slider with forecast data.
     * @param {Array} forecastRecords - full forecast array from API (historical + future)
     */
    function init(forecastRecords) {
        _forecastRecords = forecastRecords;
        _slider = document.getElementById('temporalSlider');

        const section = document.getElementById('sliderSection');
        section.hidden = false;

        _slider.min = 0;
        _slider.max = forecastRecords.length - 1;

        // Start slider at last historical point
        const firstFutureIdx = forecastRecords.findIndex(r => r.isHistorical === false || (!r.isHistorical && r.yhat_lower !== undefined));
        const lastHistIdx = firstFutureIdx > 0 ? firstFutureIdx - 1 : Math.floor(forecastRecords.length * 0.5);
        const startIdx = Math.min(Math.max(lastHistIdx, 0), forecastRecords.length - 1);
        _slider.value = startIdx;

        // Set tick labels
        document.getElementById('sliderTickStart').textContent = _fmt(forecastRecords[0].ds);
        document.getElementById('sliderTickEnd').textContent = _fmt(forecastRecords[forecastRecords.length - 1].ds);

        // Update display for initial position
        const initRecord = forecastRecords[startIdx];
        document.getElementById('sliderDateDisplay').textContent = _fmt(initRecord.ds);
        document.getElementById('bubbleForecastValue').textContent =
            Number(initRecord.yhat).toLocaleString('en-US', { maximumFractionDigits: 0 });
        _updateTrack((startIdx / (forecastRecords.length - 1)) * 100);

        // Wire events (only once)
        if (!_initialized) {
            _slider.addEventListener('input', _onSliderInput);
            _initialized = true;
        }
    }

    /**
     * Programmatically move slider to an index.
     */
    function seekTo(index) {
        if (!_slider) return;
        _slider.value = index;
        _onSliderInput();
    }

    return { init, seekTo };
})();
