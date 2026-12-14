# ⏳ The Data Time-Machine

> **Augmented Analytics Platform** — Interactive time-series forecasting, what-if scenario simulation, automated data quality scoring, and AI-generated executive insights built with **Flask**, **Prophet**, **LangChain**, and **Plotly.js**.

![Python](https://img.shields.io/badge/Python-3.11%2B-blue?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-REST%20API-black?logo=flask&logoColor=white)
![Prophet](https://img.shields.io/badge/Forecasting-Prophet-orange)
![LangChain](https://img.shields.io/badge/GenAI-LangChain-green)
![Docker](https://img.shields.io/badge/Docker-Gunicorn-2496ED?logo=docker&logoColor=white)

---

## 📸 Screenshots

### Temporal Forecast & Scenario Comparison
Interactive baseline vs. what-if forecast curves with 80% confidence bands and the **Time-Travel Navigator** slider.

![Temporal Forecast and Scenario Chart](docs/screenshots/forecast-and-scenario-chart.png)

### KPI Summary & Automated Data Quality Report
Real-time KPI cards paired with an automated preprocessing report (missing values, duplicates, IQR outliers, monthly gaps, and quality score out of 100).

![KPI Cards and Data Quality Report](docs/screenshots/kpi-and-data-quality.png)

### What-If Simulator & AI Business Insight
Plain-English scenario simulation with real-time parameter parsing, session history, and executive narratives powered by LangChain (OpenAI / Ollama / built-in template fallback).

![What-If Simulator and AI Business Insight](docs/screenshots/what-if-and-ai-insight.png)

---

## 🚀 Key Features

- **📈 Time-Series Forecasting (`forecasting.py`)** — Fits Facebook Prophet models with yearly seasonality and 80% confidence intervals (`yhat`, `yhat_lower`, `yhat_upper`, `trend`).
- **🧪 What-If Scenario Engine (`scenario_engine.py`)** — Parses plain-English scenarios (e.g., *"What if raw material cost increases by 15%?"*) via rule-based keyword/percentage extraction, applies factor-weighted adjustments, and re-runs Prophet forecasts to compute scenario delta.
- **🤖 AI Business Narratives (`llm_engine.py`)** — Uses LangChain with **OpenAI (`gpt-3.5-turbo`)** or local **Ollama**, plus an automatic template fallback when no API key is configured.
- **🔬 Data Quality Analyzer (`data_loader.py`)** — Auto-detects date/value columns, removes nulls and duplicate dates, filters statistical outliers (IQR method), interpolates missing monthly gaps, and scores dataset health (`0–100`).
- **📄 Branded PDF Reports (`pdf_exporter.py`)** — Exports KPIs, scenario summaries, AI narratives, and chart snapshots as downloadable PDFs via ReportLab.
- **🔐 JWT Authentication & Saved Scenarios (`auth.py`, `models.py`)** — User registration/login with `bcrypt` password hashing, SQLAlchemy persistence, and user-scoped saved scenarios.
- **🐳 Production Ready (`Dockerfile`, `docker-compose.yml`)** — Non-root container (`appuser`), Gunicorn WSGI server, security headers, rate limiting (`Flask-Limiter`), and `/api/health` readiness endpoint.

---

## 🛠️ Tech Stack

| Layer | Technologies |
|---|---|
| **Backend** | Python, Flask, Flask-CORS, Flask-Limiter, Gunicorn |
| **Forecasting & Data** | Prophet, Pandas, NumPy |
| **GenAI** | LangChain (`langchain-openai`, `langchain-community` / Ollama) |
| **Database & Auth** | SQLAlchemy (SQLite), PyJWT, bcrypt |
| **Reporting & UI** | ReportLab, Plotly.js, HTML5, CSS3, Vanilla JS |
| **DevOps & Testing** | Docker, Docker Compose, Pytest |

---

## ⚡ Quick Start (Local)

### Prerequisites
- Python 3.10+ (3.11+ recommended)
- `pip`

```bash
# 1. Clone the repository
git clone https://github.com/vijaymmp/Augmented-Analytics-Platform.git
cd Augmented-Analytics-Platform

# 2. Create and activate a virtual environment
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # Mac / Linux

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment variables
copy .env.example .env         # Windows (use `cp` on Mac/Linux)
# Edit .env and set FLASK_SECRET_KEY (and OPENAI_API_KEY or LLM_PROVIDER=ollama)

# 5. Run the application
python app.py
```

Open **http://localhost:5000** in your browser.

---

## 🐳 Docker (Production)

```bash
# Build and start with Docker Compose
docker-compose up --build

# Stop containers
docker-compose down
```

The container runs **Gunicorn** (2 workers, 4 threads) as a non-root user (`appuser`) with a built-in `HEALTHCHECK` against `/api/health`.

---

## ⚙️ Environment Variables

Copy `.env.example` to `.env` and configure:

| Variable | Required | Description |
|---|---|---|
| `FLASK_SECRET_KEY` | ✅ | Secret key used for Flask sessions & JWT signing |
| `LLM_PROVIDER` | ✅ | `openai`, `ollama`, or `template` |
| `OPENAI_API_KEY` | Optional | OpenAI API key (can also be supplied via UI Settings) |
| `OLLAMA_BASE_URL` | Optional | Ollama server URL (default: `http://localhost:11434`) |
| `OLLAMA_MODEL` | Optional | Ollama model name (default: `llama3`) |
| `SQLALCHEMY_DATABASE_URI` | Optional | Database URI (default: `sqlite:///timemachine.db`) |
| `FLASK_DEBUG` | Optional | `True` for development, `False` for production |
| `PORT` | Optional | Server port (default: `5000`) |

> ⚠️ **Never commit `.env` or real API keys.** `.env` is excluded via `.gitignore`.

---

## 📡 API Reference

### Health & Datasets
| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/health` | Service health check |
| `GET` | `/api/datasets` | List available datasets |
| `GET` | `/api/datasets/<name>/meta` | Get dataset metadata |
| `GET` | `/api/data-quality/<name>` | Run data quality analysis |
| `POST` | `/api/upload` | Upload a CSV file (max 10 MB) |

### Forecasting, Scenarios & Reports
| Method | Endpoint | Rate Limit | Description |
|---|---|---|---|
| `POST` | `/api/forecast` | 30/min | Run Prophet baseline forecast |
| `POST` | `/api/scenario` | 30/min | Apply what-if scenario and re-forecast |
| `POST` | `/api/parse-scenario` | — | Parse plain-English scenario parameters |
| `POST` | `/api/narrative` | 10/min | Generate AI business narrative |
| `POST` | `/api/export-pdf` | 10/min | Export branded PDF report |

### Authentication & Saved Scenarios
| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `POST` | `/api/auth/register` | Public | Register a new user |
| `POST` | `/api/auth/login` | Public | Authenticate and receive JWT |
| `GET` | `/api/auth/me` | JWT | Get current authenticated user |
| `POST` | `/api/scenarios/save` | JWT | Save a scenario snapshot |
| `GET` | `/api/scenarios/saved` | JWT | List user's saved scenarios |
| `DELETE` | `/api/scenarios/saved/<id>` | JWT | Delete a saved scenario |

---

## 🧪 Running Tests

```bash
pip install pytest pytest-flask
pytest tests/ -v
```

---

## 📁 Project Structure

```text
Augmented-Analytics-Platform/
├── app.py                     # Flask app, middleware, health check, API routes
├── auth.py                    # JWT authentication & saved-scenario endpoints
├── data_loader.py             # CSV auto-normalization, cleaning & quality scoring
├── forecasting.py             # Prophet time-series forecasting engine
├── scenario_engine.py         # Rule-based what-if parser & scenario simulation
├── llm_engine.py              # LangChain (OpenAI / Ollama) + template fallback
├── pdf_exporter.py            # ReportLab PDF report generator
├── models.py                  # SQLAlchemy User & SavedScenario models
├── Dockerfile                 # Multi-layer production image (Gunicorn + healthcheck)
├── docker-compose.yml         # Container orchestration config
├── requirements.txt           # Python dependencies
├── .env.example               # Sample environment configuration
├── docs/
│   └── screenshots/           # Application UI screenshots
├── sample_data/               # Built-in sample CSV datasets
├── static/                    # CSS & modular frontend JS files
├── templates/
│   └── index.html             # Single-page analytics dashboard
└── tests/
    └── test_app.py            # Pytest test suite
```

---

## 📄 License

MIT License — free to use, modify, and distribute.
