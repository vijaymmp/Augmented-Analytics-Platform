"""
Unit tests for The Data Time-Machine
Run with:  pytest tests/ -v
"""
import pytest
import os
import sys
import io
import pandas as pd

# ── Bootstrap: make sure project root is on path ─────────────────────────────
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import app as flask_app
from data_loader import (
    load_dataset, get_available_datasets, get_data_quality_report,
    clean_dataset, _normalize_columns, _remove_outliers,
)
from forecasting import run_forecast
from scenario_engine import parse_scenario, apply_scenario, SCENARIO_FACTORS


# ─────────────────────────────────────────────────────────────────────────────
# Fixtures
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def client():
    """Configured Flask test client."""
    flask_app.config["TESTING"] = True
    flask_app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///:memory:"
    with flask_app.test_client() as c:
        with flask_app.app_context():
            from models import db
            db.create_all()
        yield c


@pytest.fixture
def sample_df():
    """Minimal synthetic Prophet-ready DataFrame (24 monthly rows)."""
    dates = pd.date_range("2022-01-01", periods=24, freq="MS")
    values = [100 + i * 5 + (i % 3) * 10 for i in range(24)]
    return pd.DataFrame({"ds": dates, "y": values})


# ─────────────────────────────────────────────────────────────────────────────
# data_loader tests
# ─────────────────────────────────────────────────────────────────────────────

class TestDataLoader:

    def test_get_available_datasets_returns_list(self):
        datasets = get_available_datasets()
        assert isinstance(datasets, list)

    def test_get_available_datasets_have_required_keys(self):
        datasets = get_available_datasets()
        for ds in datasets:
            assert "id" in ds
            assert "label" in ds
            assert "file" in ds

    def test_load_dataset_sales_data(self):
        df = load_dataset("sales_data")
        assert isinstance(df, pd.DataFrame)
        assert "ds" in df.columns
        assert "y" in df.columns
        assert len(df) > 0

    def test_load_dataset_nonexistent_raises(self):
        with pytest.raises(FileNotFoundError):
            load_dataset("nonexistent_dataset_xyz")

    def test_load_dataset_returns_sorted(self):
        df = load_dataset("sales_data")
        assert df["ds"].is_monotonic_increasing

    def test_normalize_columns_already_correct(self, sample_df):
        result = _normalize_columns(sample_df)
        assert "ds" in result.columns
        assert "y" in result.columns

    def test_normalize_columns_renames_date_sales(self):
        df = pd.DataFrame({"date": pd.date_range("2022-01", periods=5, freq="MS"),
                           "sales": [10, 20, 30, 40, 50]})
        result = _normalize_columns(df)
        assert "ds" in result.columns
        assert "y" in result.columns

    def test_clean_dataset_removes_nulls(self, sample_df):
        dirty = sample_df.copy()
        dirty.loc[0, "y"] = None
        cleaned, issues = clean_dataset(dirty)
        assert cleaned["y"].isna().sum() == 0
        assert any("missing" in i.lower() or "null" in i.lower() or "🗑️" in i
                   for i in issues)

    def test_clean_dataset_removes_duplicates(self, sample_df):
        dirty = pd.concat([sample_df, sample_df.iloc[:3]], ignore_index=True)
        cleaned, issues = clean_dataset(dirty)
        assert cleaned["ds"].duplicated().sum() == 0

    def test_remove_outliers_does_not_remove_clean_data(self, sample_df):
        result = _remove_outliers(sample_df)
        # Normal data should have very few/no outliers removed
        assert len(result) >= len(sample_df) * 0.8

    def test_data_quality_report_structure(self):
        report = get_data_quality_report("sales_data")
        required_keys = ["dataset", "total_rows", "quality_score",
                         "quality_label", "issues", "null_values", "duplicates"]
        for key in required_keys:
            assert key in report, f"Missing key: {key}"

    def test_data_quality_score_range(self):
        report = get_data_quality_report("sales_data")
        assert 0 <= report["quality_score"] <= 100


# ─────────────────────────────────────────────────────────────────────────────
# forecasting tests
# ─────────────────────────────────────────────────────────────────────────────

class TestForecasting:

    def test_run_forecast_returns_expected_keys(self):
        result = run_forecast("sales_data", periods=6)
        expected = ["historical", "forecast", "trend_direction",
                    "growth_rate", "confidence_width",
                    "last_historical_value", "last_forecast_value"]
        for key in expected:
            assert key in result, f"Missing key: {key}"

    def test_run_forecast_historical_not_empty(self):
        result = run_forecast("sales_data", periods=6)
        assert len(result["historical"]) > 0

    def test_run_forecast_forecast_length(self):
        result = run_forecast("sales_data", periods=6)
        # forecast includes historical + future rows
        assert len(result["forecast"]) >= 6

    def test_run_forecast_trend_direction_valid(self):
        result = run_forecast("sales_data", periods=6)
        assert result["trend_direction"] in ("up", "down", "flat")

    def test_run_forecast_confidence_width_positive(self):
        result = run_forecast("sales_data", periods=6)
        assert result["confidence_width"] >= 0

    def test_run_forecast_invalid_dataset_raises(self):
        with pytest.raises(FileNotFoundError):
            run_forecast("no_such_dataset", periods=6)

    def test_forecast_records_have_date_and_value(self):
        result = run_forecast("sales_data", periods=3)
        for record in result["historical"]:
            assert "ds" in record
            assert "y" in record


# ─────────────────────────────────────────────────────────────────────────────
# scenario_engine tests
# ─────────────────────────────────────────────────────────────────────────────

class TestScenarioEngine:

    def test_parse_scenario_detects_increase(self):
        result = parse_scenario("What if sales increase by 20%?")
        assert result["direction"] == "increase"
        assert abs(result["change"] - 0.20) < 0.001

    def test_parse_scenario_detects_decrease(self):
        result = parse_scenario("What if raw material cost drops by 15%?")
        assert result["direction"] == "decrease"
        assert abs(result["change"] - 0.15) < 0.001

    def test_parse_scenario_detects_factor(self):
        result = parse_scenario("marketing spend increases by 10%")
        assert result["factor"] == "marketing_spend"

    def test_parse_scenario_defaults_percentage(self):
        result = parse_scenario("revenue goes up")
        assert result["change"] == 0.10  # default

    def test_parse_scenario_returns_raw_text(self):
        text = "demand increases by 5%"
        result = parse_scenario(text)
        assert result["raw_text"] == text

    def test_parse_scenario_all_required_keys(self):
        result = parse_scenario("price goes up by 10%")
        for key in ["factor", "change", "direction", "raw_text"]:
            assert key in result

    def test_scenario_factors_have_series_effect(self):
        for key, meta in SCENARIO_FACTORS.items():
            assert "series_effect" in meta, f"Missing series_effect for: {key}"
            assert "type" in meta
            assert "impact" in meta

    def test_apply_scenario_returns_baseline_and_scenario(self):
        result = apply_scenario("sales_data",
                                {"factor": "sales", "change": 0.10,
                                 "direction": "increase"}, periods=6)
        assert "baseline_forecast" in result
        assert "scenario_forecast" in result
        assert "delta_pct" in result

    def test_apply_scenario_increase_raises_value(self):
        result = apply_scenario("sales_data",
                                {"factor": "sales", "change": 0.20,
                                 "direction": "increase"}, periods=3)
        assert result["scenario_last_value"] > result["base_last_value"]

    def test_apply_scenario_decrease_lowers_value(self):
        result = apply_scenario("sales_data",
                                {"factor": "sales", "change": 0.20,
                                 "direction": "decrease"}, periods=3)
        assert result["scenario_last_value"] < result["base_last_value"]


# ─────────────────────────────────────────────────────────────────────────────
# Flask API tests
# ─────────────────────────────────────────────────────────────────────────────

class TestAPIEndpoints:

    def test_index_returns_200(self, client):
        resp = client.get("/")
        assert resp.status_code == 200

    def test_api_datasets_returns_list(self, client):
        resp = client.get("/api/datasets")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["success"] is True
        assert isinstance(data["datasets"], list)

    def test_api_dataset_meta_valid(self, client):
        resp = client.get("/api/datasets/sales_data/meta")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["success"] is True
        assert "rows" in data["meta"]

    def test_api_dataset_meta_invalid_returns_404(self, client):
        resp = client.get("/api/datasets/no_such_one/meta")
        assert resp.status_code == 404

    def test_api_data_quality_valid(self, client):
        resp = client.get("/api/data-quality/sales_data")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["success"] is True
        assert "quality_score" in data["report"]

    def test_api_forecast_valid(self, client):
        resp = client.post("/api/forecast",
                           json={"dataset": "sales_data", "periods": 6})
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["success"] is True
        assert "forecast" in data

    def test_api_forecast_bad_periods_returns_400(self, client):
        resp = client.post("/api/forecast",
                           json={"dataset": "sales_data", "periods": 999})
        assert resp.status_code == 400

    def test_api_scenario_valid(self, client):
        resp = client.post("/api/scenario", json={
            "dataset": "sales_data",
            "periods": 6,
            "natural_language": "What if demand increases by 10%?",
        })
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["success"] is True
        assert "delta_pct" in data

    def test_api_scenario_no_input_returns_400(self, client):
        resp = client.post("/api/scenario",
                           json={"dataset": "sales_data", "periods": 6})
        assert resp.status_code == 400

    def test_api_parse_scenario_valid(self, client):
        resp = client.post("/api/parse-scenario",
                           json={"natural_language": "sales drop by 5%"})
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["success"] is True
        assert "params" in data

    def test_api_parse_scenario_empty_returns_400(self, client):
        resp = client.post("/api/parse-scenario",
                           json={"natural_language": ""})
        assert resp.status_code == 400

    def test_api_upload_no_file_returns_400(self, client):
        resp = client.post("/api/upload", data={})
        assert resp.status_code == 400

    def test_auth_register_and_login(self, client):
        # Register
        resp = client.post("/api/auth/register",
                           json={"username": "testuser99", "password": "secret123"})
        assert resp.status_code == 201
        data = resp.get_json()
        assert data["success"] is True
        assert "token" in data

        # Login
        resp2 = client.post("/api/auth/login",
                            json={"username": "testuser99", "password": "secret123"})
        assert resp2.status_code == 200
        assert resp2.get_json()["success"] is True

    def test_auth_login_wrong_password(self, client):
        client.post("/api/auth/register",
                    json={"username": "testuser88", "password": "rightpass"})
        resp = client.post("/api/auth/login",
                           json={"username": "testuser88", "password": "wrongpass"})
        assert resp.status_code == 401

    def test_auth_register_duplicate_username(self, client):
        client.post("/api/auth/register",
                    json={"username": "dupuser", "password": "pass123"})
        resp = client.post("/api/auth/register",
                           json={"username": "dupuser", "password": "pass123"})
        assert resp.status_code == 409

    def test_auth_me_without_token_returns_401(self, client):
        resp = client.get("/api/auth/me")
        assert resp.status_code == 401

    def test_health_check(self, client):
        resp = client.get("/api/health")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["status"] == "healthy"

    def test_messy_data_quality_score_and_outlier_removal(self):
        report = get_data_quality_report("messy_sales_data")
        assert 0 < report["quality_score"] < 100
        assert report["outliers"] >= 1
        cleaned = load_dataset("messy_sales_data", auto_clean=True)
        assert cleaned["y"].max() < 50000

    def test_apply_scenario_cost_decrease_raises_value(self):
        result = apply_scenario(
            "sales_data",
            {"factor": "raw_material_cost", "change": 0.15, "direction": "decrease"},
            periods=3,
        )
        assert result["multiplier_applied"] > 1.0
        assert result["delta_pct"] > 0

    def test_api_narrative_template_mode(self, client):
        resp = client.post("/api/narrative", json={
            "dataset_label": "Sales Data",
            "base_value": 1000.0,
            "scenario_last_value": 1150.0,
            "delta_pct": 15.0,
            "trend_direction": "up",
            "scenario_description": "What if demand increases by 15%?",
            "factor": "demand",
            "change_pct": 0.15,
            "direction": "increase",
            "provider": "template",
        })
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["success"] is True
        assert data["provider"] == "template_fallback"
        assert len(data["narrative"]) > 20

    def test_api_narrative_missing_fields_returns_400(self, client):
        resp = client.post("/api/narrative", json={"dataset_label": "Sales Data"})
        assert resp.status_code == 400

    def test_api_export_pdf_returns_valid_pdf(self, client):
        resp = client.post("/api/export-pdf", json={
            "dataset_label": "Sales & Revenue",
            "kpis": {
                "base_value": 100.0,
                "forecast_value": 125.0,
                "growth_rate": 25.0,
                "trend_direction": "up",
            },
            "scenario_text": "Demand +15% & price < 100",
            "delta_pct": 15.0,
            "narrative": "Revenue grew > 10% & margins improved.",
        })
        assert resp.status_code == 200
        assert resp.mimetype == "application/pdf"
        assert resp.data.startswith(b"%PDF")

    def test_saved_scenarios_crud_flow(self, client):
        reg = client.post("/api/auth/register",
                          json={"username": "cruduser1", "password": "password123"})
        assert reg.status_code == 201
        token = reg.get_json()["token"]
        headers = {"Authorization": f"Bearer {token}"}

        save_resp = client.post("/api/scenarios/save", headers=headers, json={
            "dataset": "sales_data",
            "scenario_text": "Sales increase by 10%",
            "delta_pct": 10.0,
            "narrative": "Positive outlook.",
        })
        assert save_resp.status_code == 201
        sc_id = save_resp.get_json()["scenario"]["id"]

        list_resp = client.get("/api/scenarios/saved", headers=headers)
        assert list_resp.status_code == 200
        ids = [s["id"] for s in list_resp.get_json()["scenarios"]]
        assert sc_id in ids

        del_resp = client.delete(f"/api/scenarios/saved/{sc_id}", headers=headers)
        assert del_resp.status_code == 200

        list_after = client.get("/api/scenarios/saved", headers=headers)
        ids_after = [s["id"] for s in list_after.get_json()["scenarios"]]
        assert sc_id not in ids_after

    def test_api_upload_valid_and_cleanup(self, client):
        csv_content = b"date,sales\n2023-01-01,100\n2023-02-01,120\n2023-03-01,140\n"
        data = {"file": (io.BytesIO(csv_content), "pytest_temp_upload.csv")}
        try:
            resp = client.post("/api/upload", data=data, content_type="multipart/form-data")
            assert resp.status_code == 200
            body = resp.get_json()
            assert body["success"] is True
            assert body["dataset_id"] == "pytest_temp_upload"
            assert body["meta"]["rows"] == 3
        finally:
            uploaded_path = os.path.join(
                os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                "sample_data", "pytest_temp_upload.csv"
            )
            if os.path.exists(uploaded_path):
                os.remove(uploaded_path)

    def test_api_upload_rejects_non_csv(self, client):
        data = {"file": (io.BytesIO(b"hello"), "not_csv.txt")}
        resp = client.post("/api/upload", data=data, content_type="multipart/form-data")
        assert resp.status_code == 400
