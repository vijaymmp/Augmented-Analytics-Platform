import pandas as pd
import numpy as np
from prophet import Prophet
from data_loader import load_dataset
import logging

logging.getLogger("prophet").setLevel(logging.WARNING)
logging.getLogger("cmdstanpy").setLevel(logging.WARNING)


def run_forecast(
    dataset_name: str, periods: int = 12, freq: str = "MS", auto_clean: bool = True
) -> dict:
    """
    Run a Prophet forecast on the given dataset.
    Returns historical data, forecast, trend direction, growth rate, confidence width.
    """
    df = load_dataset(dataset_name, auto_clean=auto_clean)

    model = Prophet(
        yearly_seasonality=True,
        weekly_seasonality=False,
        daily_seasonality=False,
        interval_width=0.80,
        changepoint_prior_scale=0.05,
    )
    model.fit(df)

    future = model.make_future_dataframe(periods=periods, freq=freq)
    forecast_df = model.predict(future)

    last_historical = df["ds"].max()
    hist_df = forecast_df[forecast_df["ds"] <= last_historical]
    fut_df = forecast_df[forecast_df["ds"] > last_historical]

    last_hist_val = float(df["y"].iloc[-1])
    last_fut_val = float(fut_df["yhat"].iloc[-1]) if len(fut_df) > 0 else last_hist_val
    growth_rate = ((last_fut_val - last_hist_val) / abs(last_hist_val)) * 100 if last_hist_val != 0 else 0

    if growth_rate > 1:
        trend_direction = "up"
    elif growth_rate < -1:
        trend_direction = "down"
    else:
        trend_direction = "flat"

    avg_conf_width = float((fut_df["yhat_upper"] - fut_df["yhat_lower"]).mean()) if len(fut_df) > 0 else 0

    return {
        "historical": _df_to_records(df, ["ds", "y"]),
        "forecast": _forecast_to_records(forecast_df),
        "trend_direction": trend_direction,
        "growth_rate": round(growth_rate, 2),
        "confidence_width": round(avg_conf_width, 2),
        "last_historical_value": round(last_hist_val, 2),
        "last_forecast_value": round(last_fut_val, 2),
        "periods": periods,
        "freq": freq,
    }


def _df_to_records(df: pd.DataFrame, cols: list) -> list:
    result = []
    for _, row in df[cols].iterrows():
        record = {}
        for col in cols:
            val = row[col]
            if hasattr(val, "strftime"):
                record[col] = val.strftime("%Y-%m-%d")
            else:
                record[col] = round(float(val), 2) if not pd.isna(val) else None
        result.append(record)
    return result


def _forecast_to_records(forecast_df: pd.DataFrame) -> list:
    cols = ["ds", "yhat", "yhat_lower", "yhat_upper", "trend"]
    result = []
    for _, row in forecast_df[cols].iterrows():
        result.append({
            "ds": row["ds"].strftime("%Y-%m-%d"),
            "yhat": round(float(row["yhat"]), 2),
            "yhat_lower": round(float(row["yhat_lower"]), 2),
            "yhat_upper": round(float(row["yhat_upper"]), 2),
            "trend": round(float(row["trend"]), 2),
        })
    return result
