import re
import logging
from data_loader import load_dataset
from forecasting import run_forecast

logger = logging.getLogger(__name__)

SCENARIO_FACTORS = {
    "raw_material_cost":    {"type": "cost",    "impact": "negative", "series_effect": -1.0},
    "production_cost":      {"type": "cost",    "impact": "negative", "series_effect": -1.0},
    "operating_cost":       {"type": "cost",    "impact": "negative", "series_effect": -1.0},
    "revenue":              {"type": "revenue", "impact": "positive", "series_effect":  1.0},
    "sales":                {"type": "revenue", "impact": "positive", "series_effect":  1.0},
    "demand":               {"type": "demand",  "impact": "positive", "series_effect":  1.0},
    "marketing_spend":      {"type": "demand",  "impact": "positive", "series_effect":  0.6},
    "price":                {"type": "revenue", "impact": "positive", "series_effect":  0.8},
    "interest_rate":        {"type": "cost",    "impact": "negative", "series_effect": -0.5},
    "inflation":            {"type": "cost",    "impact": "negative", "series_effect": -0.7},
    "customer_acquisition": {"type": "demand",  "impact": "positive", "series_effect":  0.5},
}


def parse_scenario(natural_language: str) -> dict:
    """Parse a natural-language what-if scenario into structured parameters."""
    text = natural_language.lower().strip()

    if any(w in text for w in ["increase", "rise", "grow", "up", "higher", "boost", "surge"]):
        direction = "increase"
    elif any(w in text for w in ["decrease", "fall", "drop", "down", "lower", "reduce", "cut", "decline"]):
        direction = "decrease"
    else:
        direction = "increase"

    pct_match = re.search(r"(\d+(?:\.\d+)?)\s*%", text)
    change_pct = float(pct_match.group(1)) / 100 if pct_match else 0.10

    detected_factor = "sales"
    for factor_key in SCENARIO_FACTORS:
        words = factor_key.replace("_", " ")
        if words in text or factor_key in text:
            detected_factor = factor_key
            break

    keyword_map = {
        "cost":     "raw_material_cost",
        "material": "raw_material_cost",
        "profit":   "revenue",
        "income":   "revenue",
        "growth":   "sales",
        "spend":    "marketing_spend",
        "rate":     "interest_rate",
    }
    if detected_factor == "sales":
        for kw, factor in keyword_map.items():
            if kw in text:
                detected_factor = factor
                break

    return {
        "factor": detected_factor,
        "change": change_pct,
        "direction": direction,
        "raw_text": natural_language,
    }


def apply_scenario(
    dataset_name: str,
    params: dict,
    periods: int = 12,
    freq: str = "MS",
    auto_clean: bool = True,
) -> dict:
    """Apply a what-if scenario to the dataset and re-run the forecast."""
    import pandas as pd
    from prophet import Prophet

    baseline = run_forecast(dataset_name, periods=periods, freq=freq, auto_clean=auto_clean)
    df = load_dataset(dataset_name, auto_clean=auto_clean)

    factor = params.get("factor", "sales")
    change = params.get("change", 0.10)
    direction = params.get("direction", "increase")

    factor_meta = SCENARIO_FACTORS.get(factor, {"series_effect": 1.0})
    series_effect = factor_meta["series_effect"]

    if direction == "increase":
        multiplier = 1 + (change * series_effect)
    else:
        multiplier = 1 - (change * series_effect)
    multiplier = max(0.01, multiplier)

    df_modified = df.copy()
    df_modified["y"] = df_modified["y"] * multiplier

    logging.getLogger("prophet").setLevel(logging.WARNING)
    logging.getLogger("cmdstanpy").setLevel(logging.WARNING)

    model = Prophet(
        yearly_seasonality=True,
        weekly_seasonality=False,
        daily_seasonality=False,
        interval_width=0.80,
        changepoint_prior_scale=0.05,
    )
    model.fit(df_modified)
    future = model.make_future_dataframe(periods=periods, freq=freq)
    forecast_df = model.predict(future)

    scenario_forecast = []
    for _, row in forecast_df.iterrows():
        scenario_forecast.append({
            "ds": row["ds"].strftime("%Y-%m-%d"),
            "yhat": round(float(row["yhat"]), 2),
            "yhat_lower": round(float(row["yhat_lower"]), 2),
            "yhat_upper": round(float(row["yhat_upper"]), 2),
        })

    base_last = baseline["last_forecast_value"]
    scen_last_val = float(forecast_df["yhat"].iloc[-1])
    delta = scen_last_val - base_last
    delta_pct = (delta / abs(base_last)) * 100 if base_last != 0 else 0

    return {
        "baseline_forecast": baseline["forecast"],
        "scenario_forecast": scenario_forecast,
        "params": params,
        "multiplier_applied": round(multiplier, 4),
        "delta": round(delta, 2),
        "delta_pct": round(delta_pct, 2),
        "base_last_value": round(base_last, 2),
        "scenario_last_value": round(scen_last_val, 2),
    }
