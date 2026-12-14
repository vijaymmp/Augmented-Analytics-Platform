from flask_sqlalchemy import SQLAlchemy
from datetime import datetime, timezone

db = SQLAlchemy()


class User(db.Model):
    __tablename__ = "users"
    id            = db.Column(db.Integer, primary_key=True)
    username      = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    created_at    = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    scenarios     = db.relationship("SavedScenario", backref="user", lazy=True,
                                    cascade="all, delete-orphan")

    def to_dict(self):
        return {"id": self.id, "username": self.username,
                "created_at": self.created_at.isoformat()}


class SavedScenario(db.Model):
    __tablename__ = "saved_scenarios"
    id            = db.Column(db.Integer, primary_key=True)
    user_id       = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    dataset       = db.Column(db.String(100))
    scenario_text = db.Column(db.Text)
    delta_pct     = db.Column(db.Float)
    narrative     = db.Column(db.Text)
    created_at    = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    def to_dict(self):
        return {
            "id":            self.id,
            "dataset":       self.dataset,
            "scenario_text": self.scenario_text,
            "delta_pct":     self.delta_pct,
            "narrative":     self.narrative,
            "created_at":    self.created_at.isoformat(),
        }
