import os
import jwt
import bcrypt
import logging
from datetime import datetime, timedelta, timezone
from functools import wraps
from flask import request, jsonify, current_app, has_app_context
from models import db, User, SavedScenario

logger = logging.getLogger(__name__)
SECRET_KEY = os.getenv("FLASK_SECRET_KEY") or "dev-secret-key-change-me"
TOKEN_EXPIRY_HOURS = 72


def _get_secret_key() -> str:
    """Return active Flask secret key so JWT signing stays consistent with app.py."""
    if has_app_context() and current_app.secret_key:
        return current_app.secret_key
    return SECRET_KEY


# ── JWT Helpers ──────────────────────────────────────────────────────────────

def _make_token(user_id: int) -> str:
    payload = {
        "sub": str(user_id),  # PyJWT >=2.8 requires sub to be a string
        "iat": datetime.now(timezone.utc),
        "exp": datetime.now(timezone.utc) + timedelta(hours=TOKEN_EXPIRY_HOURS),
    }
    return jwt.encode(payload, _get_secret_key(), algorithm="HS256")


def _decode_token(token: str):
    return jwt.decode(token, _get_secret_key(), algorithms=["HS256"])


def jwt_required(f):
    """Decorator: protect a route with JWT auth. Injects current_user."""
    @wraps(f)
    def decorated(*args, **kwargs):
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return jsonify({"success": False, "error": "Missing or invalid token"}), 401
        token = auth_header[7:]
        try:
            payload = _decode_token(token)
            user = db.session.get(User, int(payload["sub"]))
            if not user:
                return jsonify({"success": False, "error": "User not found"}), 401
            request.current_user = user
        except jwt.ExpiredSignatureError:
            return jsonify({"success": False, "error": "Token expired"}), 401
        except jwt.InvalidTokenError:
            return jsonify({"success": False, "error": "Invalid token"}), 401
        return f(*args, **kwargs)
    return decorated


def jwt_optional(f):
    """Decorator: parse JWT if present but don't require it."""
    @wraps(f)
    def decorated(*args, **kwargs):
        request.current_user = None
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            try:
                payload = _decode_token(auth_header[7:])
                request.current_user = db.session.get(User, int(payload["sub"]))
            except Exception:
                pass
        return f(*args, **kwargs)
    return decorated


# ── Auth Routes (registered in app.py) ─────────────────────────────────────

def register_auth_routes(app):
    @app.route("/api/auth/register", methods=["POST"])
    def auth_register():
        body = request.get_json(force=True) or {}
        username = (body.get("username") or "").strip()
        password = (body.get("password") or "").strip()

        if not username or not password:
            return jsonify({"success": False, "error": "Username and password required"}), 400
        if len(username) < 3:
            return jsonify({"success": False, "error": "Username must be at least 3 chars"}), 400
        if len(password) < 6:
            return jsonify({"success": False, "error": "Password must be at least 6 chars"}), 400
        if User.query.filter_by(username=username).first():
            return jsonify({"success": False, "error": "Username already taken"}), 409

        pw_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
        user = User(username=username, password_hash=pw_hash)
        db.session.add(user)
        db.session.commit()

        token = _make_token(user.id)
        return jsonify({"success": True, "token": token, "user": user.to_dict()}), 201

    @app.route("/api/auth/login", methods=["POST"])
    def auth_login():
        body = request.get_json(force=True) or {}
        username = (body.get("username") or "").strip()
        password = (body.get("password") or "").strip()

        user = User.query.filter_by(username=username).first()
        if not user or not bcrypt.checkpw(password.encode(), user.password_hash.encode()):
            return jsonify({"success": False, "error": "Invalid username or password"}), 401

        token = _make_token(user.id)
        return jsonify({"success": True, "token": token, "user": user.to_dict()})

    @app.route("/api/auth/me", methods=["GET"])
    @jwt_required
    def auth_me():
        return jsonify({"success": True, "user": request.current_user.to_dict()})

    @app.route("/api/scenarios/save", methods=["POST"])
    @jwt_required
    def save_scenario():
        body = request.get_json(force=True) or {}
        sc = SavedScenario(
            user_id       = request.current_user.id,
            dataset       = body.get("dataset", ""),
            scenario_text = body.get("scenario_text", ""),
            delta_pct     = float(body.get("delta_pct", 0)),
            narrative     = body.get("narrative", ""),
        )
        db.session.add(sc)
        db.session.commit()
        return jsonify({"success": True, "scenario": sc.to_dict()}), 201

    @app.route("/api/scenarios/saved", methods=["GET"])
    @jwt_required
    def get_saved_scenarios():
        scenarios = (SavedScenario.query
                     .filter_by(user_id=request.current_user.id)
                     .order_by(SavedScenario.created_at.desc())
                     .limit(20).all())
        return jsonify({"success": True,
                        "scenarios": [s.to_dict() for s in scenarios]})

    @app.route("/api/scenarios/saved/<int:sc_id>", methods=["DELETE"])
    @jwt_required
    def delete_saved_scenario(sc_id):
        sc = SavedScenario.query.filter_by(
            id=sc_id, user_id=request.current_user.id).first()
        if not sc:
            return jsonify({"success": False, "error": "Not found"}), 404
        db.session.delete(sc)
        db.session.commit()
        return jsonify({"success": True})
