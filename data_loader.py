import pandas as pd
import numpy as np
import os

DATASETS_DIR = os.path.join(os.path.dirname(__file__), "sample_data")


# ── Public Functions ──────────────────────────────────────────────────────────

def get_available_datasets():
    """Return a list of available dataset names."""
    datasets = []
    if os.path.exists(DATASETS_DIR):
        for f in sorted(os.listdir(DATASETS_DIR)):
            if f.endswith(".csv"):
                name = f.replace(".csv", "")
                datasets.append({
                    "id":    name,
                    "label": name.replace("_", " ").title(),
                    "file":  f,
                })
    return datasets


def load_dataset(dataset_name: str, auto_clean: bool = True) -> pd.DataFrame:
    """
    Load a CSV dataset and return a Prophet-ready DataFrame.
    If auto_clean=True, applies smart preprocessing automatically.
    """
    filepath = os.path.join(DATASETS_DIR, f"{dataset_name}.csv")
    if not os.path.exists(filepath):
        raise FileNotFoundError(f"Dataset '{dataset_name}' not found at {filepath}")

    df = pd.read_csv(filepath)
    df = _normalize_columns(df)
    df["ds"] = pd.to_datetime(df["ds"], errors="coerce")
    df["y"]  = pd.to_numeric(df["y"], errors="coerce")
    df = df.dropna(subset=["ds", "y"])
    df = df.sort_values("ds").reset_index(drop=True)

    if auto_clean:
        df, _ = clean_dataset(df)

    return df[["ds", "y"]]


def get_data_quality_report(dataset_name: str) -> dict:
    """
    Load a dataset WITHOUT cleaning, analyse it, and return a full quality report.
    Also returns the cleaned version for comparison.
    """
    filepath = os.path.join(DATASETS_DIR, f"{dataset_name}.csv")
    if not os.path.exists(filepath):
        raise FileNotFoundError(f"Dataset '{dataset_name}' not found")

    raw = pd.read_csv(filepath)
    raw = _normalize_columns(raw)
    raw["ds"] = pd.to_datetime(raw["ds"], errors="coerce")
    raw["y"]  = pd.to_numeric(raw["y"], errors="coerce")
    raw = raw.sort_values("ds").reset_index(drop=True)

    # Run cleaning and collect issues
    cleaned, issues = clean_dataset(raw.copy())

    # Build report
    total_rows    = len(raw)
    null_dates    = int(raw["ds"].isna().sum())
    null_values   = int(raw["y"].isna().sum())
    duplicates    = int(raw.duplicated(subset=["ds"]).sum())
    outlier_count = _count_outliers(raw.dropna(subset=["y"]))

    # Missing month gaps
    valid_dates = raw["ds"].dropna().dt.to_period("M")
    if len(valid_dates) > 1:
        all_months  = pd.period_range(valid_dates.min(), valid_dates.max(), freq="M")
        gap_count   = max(0, len(all_months) - len(valid_dates.unique()))
    else:
        gap_count = 0

    quality_score = _compute_quality_score(
        total_rows, null_dates, null_values, duplicates, outlier_count, gap_count
    )

    report = {
        "dataset":        dataset_name,
        "label":          dataset_name.replace("_", " ").title(),
        "total_rows":     total_rows,
        "clean_rows":     len(cleaned),
        "null_dates":     null_dates,
        "null_values":    null_values,
        "duplicates":     duplicates,
        "outliers":       outlier_count,
        "missing_gaps":   gap_count,
        "quality_score":  quality_score,
        "quality_label":  _quality_label(quality_score),
        "issues":         issues,
        "needs_cleaning": len(issues) > 0,
        "start_date":     cleaned["ds"].min().strftime("%Y-%m-%d") if len(cleaned) else "N/A",
        "end_date":       cleaned["ds"].max().strftime("%Y-%m-%d") if len(cleaned) else "N/A",
        "min_value":      round(float(cleaned["y"].min()), 2) if len(cleaned) else 0,
        "max_value":      round(float(cleaned["y"].max()), 2) if len(cleaned) else 0,
        "mean_value":     round(float(cleaned["y"].mean()), 2) if len(cleaned) else 0,
    }
    return report


def clean_dataset(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """
    Apply smart cleaning to a DataFrame. Returns (cleaned_df, list_of_issues_found).

    Steps:
      1. Drop rows with null ds or y
      2. Remove duplicate dates (keep last)
      3. Remove statistical outliers (IQR method)
      4. Fill missing monthly gaps via interpolation
      5. Sort by date
    """
    issues = []
    df = df.copy()

    # 1. Drop nulls
    null_count = int(df["ds"].isna().sum() + df["y"].isna().sum())
    if null_count:
        df = df.dropna(subset=["ds", "y"])
        issues.append(f"🗑️ Removed {null_count} rows with missing values")

    # 2. Remove duplicates (keep last value for same date)
    dup_count = int(df.duplicated(subset=["ds"]).sum())
    if dup_count:
        df = df.drop_duplicates(subset=["ds"], keep="last")
        issues.append(f"🔁 Removed {dup_count} duplicate date rows")

    # 3. Outlier removal (IQR method — skip only on tiny series)
    if len(df) >= 6:
        before = len(df)
        df = _remove_outliers(df)
        removed = before - len(df)
        if removed:
            issues.append(f"📊 Removed {removed} statistical outliers (IQR method)")

    # 4. Fill missing monthly gaps via linear interpolation
    df = df.sort_values("ds").reset_index(drop=True)
    if len(df) >= 3:
        df, gaps_filled = _fill_monthly_gaps(df)
        if gaps_filled:
            issues.append(f"🔗 Filled {gaps_filled} missing month(s) via linear interpolation")

    # 5. Final sort
    df = df.sort_values("ds").reset_index(drop=True)

    return df[["ds", "y"]], issues


def get_dataset_meta(dataset_name: str) -> dict:
    """Return metadata about a dataset (after basic load, no deep clean)."""
    df = load_dataset(dataset_name, auto_clean=False)
    return {
        "name":       dataset_name,
        "label":      dataset_name.replace("_", " ").title(),
        "rows":       len(df),
        "start_date": df["ds"].min().strftime("%Y-%m-%d"),
        "end_date":   df["ds"].max().strftime("%Y-%m-%d"),
        "min_value":  round(float(df["y"].min()), 2),
        "max_value":  round(float(df["y"].max()), 2),
        "mean_value": round(float(df["y"].mean()), 2),
    }


# ── Private Helpers ───────────────────────────────────────────────────────────

def _normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Auto-detect and rename date + value columns to 'ds' and 'y'."""
    cols = [c.lower().strip() for c in df.columns]
    rename_map = {}

    if "ds" in cols and "y" in cols:
        df.columns = [c.lower().strip() for c in df.columns]
        return df

    for cand in ["date", "month", "period", "time", "datetime", "ds", "week"]:
        if cand in cols:
            rename_map[df.columns[cols.index(cand)]] = "ds"
            break

    for cand in ["sales", "value", "revenue", "y", "metric", "amount",
                 "demand", "quantity", "price", "gdp", "index"]:
        if cand in cols:
            orig = df.columns[cols.index(cand)]
            if orig not in rename_map:
                rename_map[orig] = "y"
            break

    if "y" not in rename_map.values():
        for col in df.columns:
            if col not in rename_map and pd.api.types.is_numeric_dtype(df[col]):
                rename_map[col] = "y"
                break

    df = df.rename(columns=rename_map)
    return df


def _remove_outliers(df: pd.DataFrame, factor: float = 2.5) -> pd.DataFrame:
    """Remove extreme outliers using IQR method. Keeps data realistic."""
    q1  = df["y"].quantile(0.25)
    q3  = df["y"].quantile(0.75)
    iqr = q3 - q1
    lower = q1 - factor * iqr
    upper = q3 + factor * iqr
    return df[(df["y"] >= lower) & (df["y"] <= upper)].reset_index(drop=True)


def _fill_monthly_gaps(df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """Detect and fill missing months using linear interpolation."""
    df["period"] = df["ds"].dt.to_period("M")
    all_periods  = pd.period_range(df["period"].min(), df["period"].max(), freq="M")
    existing     = set(df["period"])
    missing      = [p for p in all_periods if p not in existing]

    if not missing:
        df = df.drop(columns=["period"])
        return df, 0

    # Build full date index and interpolate
    full_dates = pd.DataFrame({
        "ds": [p.to_timestamp() for p in all_periods]
    })
    merged = full_dates.merge(df[["ds", "y"]], on="ds", how="left")
    merged["y"] = merged["y"].interpolate(method="linear", limit_direction="both")
    return merged[["ds", "y"]], len(missing)


def _count_outliers(df: pd.DataFrame, factor: float = 2.5) -> int:
    if len(df) < 4:
        return 0
    q1, q3 = df["y"].quantile(0.25), df["y"].quantile(0.75)
    iqr = q3 - q1
    mask = (df["y"] < q1 - factor * iqr) | (df["y"] > q3 + factor * iqr)
    return int(mask.sum())


def _compute_quality_score(total, null_d, null_v, dups, outliers, gaps) -> int:
    """Compute a data quality score 0–100."""
    if total == 0:
        return 0
    penalty = 0.0
    penalty += (null_d  + null_v) / max(total, 1) * 30
    penalty += dups               / max(total, 1) * 20
    penalty += outliers           / max(total, 1) * 25
    penalty += min(gaps, total)   / max(total, 1) * 25
    return max(0, min(100, round(100 - penalty)))


def _quality_label(score: int) -> str:
    if score >= 90: return "Excellent 🟢"
    if score >= 70: return "Good 🟡"
    if score >= 50: return "Fair 🟠"
    return "Poor 🔴"
