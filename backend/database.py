from datetime import datetime
from typing import Dict
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import inspect, text

db = SQLAlchemy()


class HourlyConsumption(db.Model):
    """Hourly aggregated electricity consumption readings."""

    __tablename__ = "hourly_consumption"

    id = db.Column(db.Integer, primary_key=True)
    timestamp = db.Column(db.DateTime, unique=True, nullable=False, index=True)
    global_active_power = db.Column(db.Float, nullable=False)
    global_reactive_power = db.Column(db.Float)
    voltage = db.Column(db.Float)
    global_intensity = db.Column(db.Float)
    sub_metering_1 = db.Column(db.Float)
    sub_metering_2 = db.Column(db.Float)
    sub_metering_3 = db.Column(db.Float)
    other_consumption = db.Column(db.Float)
    reading_count = db.Column(db.Integer, nullable=False, default=60)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class ModelMetric(db.Model):
    """Evaluation metrics for forecasting models."""

    __tablename__ = "model_metrics"

    id = db.Column(db.Integer, primary_key=True)
    model_name = db.Column(db.String(64), unique=True, nullable=False)
    mae = db.Column(db.Float, nullable=False)
    rmse = db.Column(db.Float, nullable=False)
    train_rows = db.Column(db.Integer, nullable=False)
    test_rows = db.Column(db.Integer, nullable=False)
    train_start = db.Column(db.DateTime)
    train_end = db.Column(db.DateTime)
    test_start = db.Column(db.DateTime)
    test_end = db.Column(db.DateTime)
    is_best = db.Column(db.Boolean, nullable=False, default=False)
    trained_at = db.Column(db.DateTime, default=datetime.utcnow)


class Prediction(db.Model):
    """Actual vs predicted electricity consumption and future forecasts."""

    __tablename__ = "predictions"

    id = db.Column(db.Integer, primary_key=True)
    timestamp = db.Column(db.DateTime, nullable=False)
    model_name = db.Column(db.String(64), nullable=False)
    actual_power = db.Column(db.Float)
    predicted_power = db.Column(db.Float, nullable=False)
    split = db.Column(db.String(20), nullable=False, default="test")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    __table_args__ = (
        db.UniqueConstraint("timestamp", "model_name", "split", name="uq_predictions_ts_model_split"),
        db.Index("idx_predictions_model_split_ts", "model_name", "split", "timestamp"),
    )


class DatasetMetadata(db.Model):
    """Metadata recorded during dataset ingestion."""

    __tablename__ = "dataset_metadata"

    id = db.Column(db.Integer, primary_key=True)
    source_file = db.Column(db.String(255), nullable=False)
    raw_rows = db.Column(db.Integer, nullable=False)
    missing_or_invalid_rows = db.Column(db.Integer, nullable=False)
    hourly_rows = db.Column(db.Integer, nullable=False)
    start_timestamp = db.Column(db.DateTime, nullable=False)
    end_timestamp = db.Column(db.DateTime, nullable=False)
    loaded_at = db.Column(db.DateTime, default=datetime.utcnow)


def init_db(app) -> None:
    """Initialize SQLAlchemy with the Flask app and create missing ORM tables."""
    db.init_app(app)
    with app.app_context():
        try:
            db.create_all()
        except Exception as exc:
            app.logger.warning("Database table initialization deferred (%s)", type(exc).__name__)


def check_db_connection() -> Dict:
    """Safely verify PostgreSQL connectivity and list existing tables without exposing credentials."""
    try:
        db.session.execute(text("SELECT 1"))
        inspector = inspect(db.engine)
        tables = sorted(inspector.get_table_names())
        return {
            "connected": True,
            "name": db.engine.url.database,
            "tables": tables,
        }
    except Exception as exc:
        db.session.rollback()
        return {
            "connected": False,
            "name": db.engine.url.database if db.engine else None,
            "tables": [],
            "error_type": type(exc).__name__,
        }
