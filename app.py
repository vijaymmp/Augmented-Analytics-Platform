import os
import secrets
import logging
import io
from flask import Flask, request, jsonify, render_template, send_file
from flask_cors import CORS
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from dotenv import load_dotenv

load_dotenv()

from models import db
from auth import register_auth_routes
from data_loader import get_available_datasets, get_dataset_meta
from forecasting import run_forecast
from scenario_engine import parse_scenario, apply_scenario
from llm_engine import generate_narrative

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY") or secrets.token_hex(32)
app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv(
    "SQLALCHEMY_DATABASE_URI", "sqlite:///timemachine.db"
)
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024  # 10 MB max CSV upload

CORS(app)
db.init_app(app)

# ── Rate Limiter ──────────────────────────────────────────────────────────────
limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=["200 per hour", "50 per minute"],
    storage_uri="memory://",
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), "sample_data")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# ── Create DB tables on startup ───────────────────────────────────────────────
with app.app_context():
    db.create_all()

# ── Register auth + saved-scenario routes ─────────────────────────────────────
register_auth_routes(app)


# ─────────────────────────────────────────────────────────────────────────────
# UI Route
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html")


# ─────────────────────────────────────────────────────────────────────────────
# Health Check (for Docker / load-balancer readiness probes)
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/api/health", methods=["GET"])
def health_check():
    return jsonify({"status": "healthy", "service": "data-time-machine"})


# ─────────────────────────────────────────────────────────────────────────────
# Security Headers Middleware
# ─────────────────────────────────────────────────────────────────────────────

@app.after_request
def set_security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


# ─────────────────────────────────────────────────────────────────────────────
# Global Error Handlers
# ─────────────────────────────────────────────────────────────────────────────

@app.errorhandler(404)
def not_found(e):
    if request.path.startswith("/api/"):
        return jsonify({"success": False, "error": "Endpoint not found"}), 404
    return render_template("index.html"), 404


@app.errorhandler(500)
def internal_error(e):
    logger.exception("Unhandled server error")
    return jsonify({"success": False, "error": "Internal server error"}), 500


# ─────────────────────────────────────────────────────────────────────────────
# API: Datasets
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/api/datasets", methods=["GET"])
def api_datasets():
    try:
        return jsonify({"success": True, "datasets": get_available_datasets()})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/datasets/<dataset_name>/meta", methods=["GET"])
def api_dataset_meta(dataset_name):
    try:
        return jsonify({"success": True, "meta": get_dataset_meta(dataset_name)})
    except FileNotFoundError as e:
        return jsonify({"success": False, "error": str(e)}), 404
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500



# ─────────────────────────────────────────────────────────────────────────────
# API: Data Quality Report
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/api/data-quality/<dataset_name>", methods=["GET"])
def api_data_quality(dataset_name):
    """Return a data quality report for a given dataset."""
    try:
        from data_loader import get_data_quality_report
        report = get_data_quality_report(dataset_name)
        return jsonify({"success": True, "report": report})
    except FileNotFoundError as e:
        return jsonify({"success": False, "error": str(e)}), 404
    except Exception as e:
        logger.exception("Data quality error")
        return jsonify({"success": False, "error": str(e)}), 500


# ─────────────────────────────────────────────────────────────────────────────
# API: CSV Upload
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/api/upload", methods=["POST"])
def api_upload():
    """
    Upload a CSV file. Saves to sample_data/ and returns the new dataset id.
    Accepts multipart/form-data with field 'file'.
    """
    if "file" not in request.files:
        return jsonify({"success": False, "error": "No file field in request"}), 400

    f = request.files["file"]
    if not f.filename or not f.filename.endswith(".csv"):
        return jsonify({"success": False, "error": "Only .csv files are accepted"}), 400

    # Sanitize filename
    safe_name = "".join(c if c.isalnum() or c in "._-" else "_" for c in f.filename)
    if not safe_name.endswith(".csv"):
        safe_name += ".csv"

    save_path = os.path.join(UPLOAD_FOLDER, safe_name)
    f.save(save_path)

    dataset_id = safe_name.replace(".csv", "")
    try:
        meta = get_dataset_meta(dataset_id)
        return jsonify({"success": True, "dataset_id": dataset_id, "meta": meta})
    except Exception as e:
        os.remove(save_path)
        return jsonify({"success": False,
                        "error": f"File saved but could not parse: {e}"}), 422


# ─────────────────────────────────────────────────────────────────────────────
# API: Forecast
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/api/forecast", methods=["POST"])
@limiter.limit("30 per minute")
def api_forecast():
    body       = request.get_json(force=True) or {}
    dataset    = body.get("dataset", "sales_data")
    periods    = int(body.get("periods", 12))
    freq       = body.get("freq", "MS")
    auto_clean = bool(body.get("auto_clean", True))

    if periods < 1 or periods > 60:
        return jsonify({"success": False, "error": "periods must be 1–60"}), 400
    try:
        return jsonify({"success": True, **run_forecast(dataset, periods=periods, freq=freq, auto_clean=auto_clean)})
    except FileNotFoundError as e:
        return jsonify({"success": False, "error": str(e)}), 404
    except Exception as e:
        logger.exception("Forecast error")
        return jsonify({"success": False, "error": str(e)}), 500


# ─────────────────────────────────────────────────────────────────────────────
# API: Scenario (What-If)
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/api/scenario", methods=["POST"])
@limiter.limit("30 per minute")
def api_scenario():
    body             = request.get_json(force=True) or {}
    dataset          = body.get("dataset", "sales_data")
    periods          = int(body.get("periods", 12))
    freq             = body.get("freq", "MS")
    auto_clean       = bool(body.get("auto_clean", True))
    natural_language = body.get("natural_language", "")

    if periods < 1 or periods > 60:
        return jsonify({"success": False, "error": "periods must be 1–60"}), 400

    if "params" in body:
        params = body["params"]
        params.setdefault("raw_text", natural_language)
    elif natural_language:
        params = parse_scenario(natural_language)
    else:
        return jsonify({"success": False, "error": "Provide 'natural_language' or 'params'"}), 400

    try:
        result = apply_scenario(dataset, params, periods=periods, freq=freq, auto_clean=auto_clean)
        return jsonify({"success": True, **result, "parsed_params": params})
    except FileNotFoundError as e:
        return jsonify({"success": False, "error": str(e)}), 404
    except Exception as e:
        logger.exception("Scenario error")
        return jsonify({"success": False, "error": str(e)}), 500


# ─────────────────────────────────────────────────────────────────────────────
# API: Narrative (LLM) — reads optional X-OpenAI-Key header
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/api/narrative", methods=["POST"])
@limiter.limit("10 per minute")
def api_narrative():
    body     = request.get_json(force=True) or {}
    required = ["dataset_label", "base_value", "scenario_last_value", "delta_pct",
                "trend_direction", "scenario_description", "factor", "change_pct", "direction"]
    missing = [k for k in required if k not in body]
    if missing:
        return jsonify({"success": False, "error": f"Missing fields: {missing}"}), 400

    # Read per-request OpenAI key from header (UI Settings modal)
    api_key_override = request.headers.get("X-OpenAI-Key", "").strip() or None
    provider_override = (body.get("provider") or "").strip() or None

    try:
        result = generate_narrative(
            dataset_label       = body["dataset_label"],
            base_value          = float(body["base_value"]),
            scenario_last_value = float(body["scenario_last_value"]),
            delta_pct           = float(body["delta_pct"]),
            trend_direction     = body["trend_direction"],
            scenario_description= body["scenario_description"],
            factor              = body["factor"],
            change_pct          = float(body["change_pct"]),
            direction           = body["direction"],
            api_key_override    = api_key_override,
            provider_override   = provider_override,
        )
        return jsonify({"success": True, **result})
    except Exception as e:
        logger.exception("Narrative error")
        return jsonify({"success": False, "error": str(e)}), 500


# ─────────────────────────────────────────────────────────────────────────────
# API: Parse scenario
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/api/parse-scenario", methods=["POST"])
def api_parse_scenario():
    body             = request.get_json(force=True) or {}
    natural_language = body.get("natural_language", "")
    if not natural_language:
        return jsonify({"success": False, "error": "Provide 'natural_language'"}), 400
    return jsonify({"success": True, "params": parse_scenario(natural_language)})


# ─────────────────────────────────────────────────────────────────────────────
# API: Export PDF
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/api/export-pdf", methods=["POST"])
@limiter.limit("10 per minute")
def api_export_pdf():
    """
    Generate and return a branded PDF report.
    Body: {
        dataset_label, kpis: {base_value, forecast_value, growth_rate, trend_direction},
        scenario_text, delta_pct, narrative,
        chart_image_b64   (optional, base64 PNG from Plotly.toImage)
    }
    """
    try:
        from pdf_exporter import generate_pdf
    except ImportError as e:
        return jsonify({"success": False, "error": f"PDF module unavailable: {e}"}), 500

    body = request.get_json(force=True) or {}
    try:
        pdf_bytes = generate_pdf(
            dataset_label   = body.get("dataset_label", "Dataset"),
            kpis            = body.get("kpis", {}),
            scenario_text   = body.get("scenario_text", ""),
            delta_pct       = float(body.get("delta_pct", 0)),
            narrative       = body.get("narrative", ""),
            chart_image_b64 = body.get("chart_image_b64", None),
        )
        return send_file(
            io.BytesIO(pdf_bytes),
            mimetype="application/pdf",
            as_attachment=True,
            download_name="data_time_machine_report.pdf",
        )
    except Exception as e:
        logger.exception("PDF export error")
        return jsonify({"success": False, "error": str(e)}), 500


# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    port  = int(os.getenv("PORT", 5000))
    debug = os.getenv("FLASK_DEBUG", "True").lower() == "true"
    print(f"\n🚀 The Data Time-Machine is running at http://localhost:{port}\n")
    app.run(host="0.0.0.0", port=port, debug=debug)
