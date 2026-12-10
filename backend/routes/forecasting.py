from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Dict, List
import joblib
import pandas as pd
from flask import Blueprint, current_app, jsonify, request
from sqlalchemy.dialects.postgresql import insert as pg_insert

from database import HourlyConsumption, ModelMetric, Prediction, db
from services.ml_models import FEATURE_COLUMNS, forecast_future_hours

forecasting_bp = Blueprint("forecasting", __name__)

VALID_MODELS = {"naive_persistence", "linear_regression", "random_forest"}
_FEATURE_IMPORTANCE_CACHE: Dict[str, float] | None = None


def _get_default_model_name() -> str:
    best = ModelMetric.query.filter_by(is_best=True).first()
    if best and best.model_name in VALID_MODELS:
        return best.model_name
    lowest = ModelMetric.query.order_by(ModelMetric.rmse.asc()).first()
    if lowest and lowest.model_name in VALID_MODELS:
        return lowest.model_name
    return "random_forest"


def _get_recent_hourly_rows(limit: int = 240) -> List[HourlyConsumption]:
    rows = (
        HourlyConsumption.query.order_by(HourlyConsumption.timestamp.desc())
        .limit(limit)
        .all()
    )
    rows.reverse()
    return rows


def _format_recent_history(rows: List[HourlyConsumption], tail: int = 24) -> List[Dict]:
    return [
        {
            "timestamp": r.timestamp.isoformat(),
            "global_active_power": round(float(r.global_active_power), 4),
        }
        for r in rows[-tail:]
    ]


def _query_actual_vs_predicted(test_limit: int = 168) -> List[Dict]:
    latest_ts_subq = (
        db.session.query(Prediction.timestamp)
        .filter(Prediction.split == "test")
        .distinct()
        .order_by(Prediction.timestamp.desc())
        .limit(test_limit)
        .subquery()
    )

    rows = (
        Prediction.query.filter(
            Prediction.split == "test",
            Prediction.timestamp.in_(db.session.query(latest_ts_subq.c.timestamp)),
        )
        .order_by(Prediction.timestamp.asc())
        .all()
    )

    grouped: Dict[str, Dict] = defaultdict(dict)
    for row in rows:
        ts_iso = row.timestamp.isoformat()
        grouped[ts_iso]["timestamp"] = ts_iso
        if row.actual_power is not None:
            grouped[ts_iso]["actual_power"] = round(float(row.actual_power), 4)
        grouped[ts_iso][row.model_name] = round(float(row.predicted_power), 4)

    return [grouped[k] for k in sorted(grouped.keys())]


def _upsert_forecast_predictions(model_name: str, predictions: List[Dict]) -> None:
    """Persist forecast rows into PostgreSQL without deleting existing records."""
    now = datetime.utcnow()
    records = [
        {
            "timestamp": pd.to_datetime(item["timestamp"]).to_pydatetime(),
            "model_name": model_name,
            "actual_power": None,
            "predicted_power": float(item["predicted_power"]),
            "split": "forecast",
            "created_at": now,
        }
        for item in predictions
    ]
    if not records:
        return

    stmt = pg_insert(Prediction).values(records)
    stmt = stmt.on_conflict_do_update(
        constraint="uq_predictions_ts_model_split",
        set_={
            "predicted_power": stmt.excluded.predicted_power,
            "created_at": stmt.excluded.created_at,
        },
    )
    db.session.execute(stmt)
    db.session.commit()


def _get_feature_importance(model_dir: Path) -> Dict[str, float]:
    global _FEATURE_IMPORTANCE_CACHE
    if _FEATURE_IMPORTANCE_CACHE is not None:
        return _FEATURE_IMPORTANCE_CACHE

    rf_path = Path(model_dir) / "random_forest.joblib"
    if not rf_path.exists():
        return {}

    rf_model = joblib.load(rf_path)
    if not hasattr(rf_model, "feature_importances_"):
        return {}

    _FEATURE_IMPORTANCE_CACHE = {
        col: round(float(val), 4)
        for col, val in zip(FEATURE_COLUMNS, rf_model.feature_importances_)
    }
    return _FEATURE_IMPORTANCE_CACHE


@forecasting_bp.route("/forecast", methods=["GET", "POST"])
def forecast_consumption():
    """Retrieve stored forecasts (GET) or generate and persist forecasts (POST) using PostgreSQL."""
    default_model = _get_default_model_name()

    if request.method == "POST":
        payload = request.get_json(silent=True)
        if payload is None and request.data:
            return jsonify({"status": "error", "error": "Invalid JSON request body."}), 400
        payload = payload or {}
        model_name = payload.get("model", default_model)
        raw_horizon = payload.get("horizon", 24)
        raw_test_limit = payload.get("test_limit", 168)
    else:
        model_name = request.args.get("model", default_model)
        raw_horizon = request.args.get("horizon", 24)
        raw_test_limit = request.args.get("test_limit", 168)

    if model_name not in VALID_MODELS:
        return (
            jsonify(
                {
                    "status": "error",
                    "error": f"Invalid model '{model_name}'. Must be one of {sorted(VALID_MODELS)}.",
                }
            ),
            400,
        )

    try:
        horizon = int(raw_horizon)
        test_limit = int(raw_test_limit)
    except (TypeError, ValueError):
        return (
            jsonify({"status": "error", "error": "horizon and test_limit must be integers."}),
            400,
        )

    if horizon < 1 or horizon > 168:
        return (
            jsonify({"status": "error", "error": "horizon must be between 1 and 168 hours."}),
            400,
        )
    if test_limit < 24 or test_limit > 720:
        return (
            jsonify({"status": "error", "error": "test_limit must be between 24 and 720 hours."}),
            400,
        )

    recent_rows = _get_recent_hourly_rows(limit=240)
    if not recent_rows:
        return (
            jsonify({"status": "error", "error": "No hourly consumption records found in PostgreSQL."}),
            503,
        )

    if request.method == "POST":
        if len(recent_rows) < 169:
            return (
                jsonify(
                    {
                        "status": "error",
                        "error": "Insufficient hourly history in PostgreSQL for lag features.",
                    }
                ),
                400,
            )
        hourly_df = pd.DataFrame(
            [
                {
                    "timestamp": r.timestamp,
                    "global_active_power": r.global_active_power,
                    "voltage": r.voltage,
                    "sub_metering_3": r.sub_metering_3,
                }
                for r in recent_rows
            ]
        )
        predictions = forecast_future_hours(
            hourly_df,
            model_name=model_name,
            model_dir=current_app.config["MODEL_DIR"],
            horizon=horizon,
        )
        _upsert_forecast_predictions(model_name, predictions)
    else:
        stored_rows = (
            Prediction.query.filter_by(model_name=model_name, split="forecast")
            .order_by(Prediction.timestamp.asc())
            .limit(horizon)
            .all()
        )
        predictions = [
            {
                "timestamp": r.timestamp.isoformat(),
                "predicted_power": round(float(r.predicted_power), 4),
            }
            for r in stored_rows
        ]
        if len(predictions) < horizon and len(recent_rows) >= 169:
            hourly_df = pd.DataFrame(
                [
                    {
                        "timestamp": r.timestamp,
                        "global_active_power": r.global_active_power,
                        "voltage": r.voltage,
                        "sub_metering_3": r.sub_metering_3,
                    }
                    for r in recent_rows
                ]
            )
            predictions = forecast_future_hours(
                hourly_df,
                model_name=model_name,
                model_dir=current_app.config["MODEL_DIR"],
                horizon=horizon,
            )

    if not predictions:
        return (
            jsonify({"status": "error", "error": "No forecast predictions available in PostgreSQL."}),
            503,
        )

    return (
        jsonify(
            {
                "status": "ok",
                "model_name": model_name,
                "horizon": horizon,
                "next_hour_prediction": predictions[0],
                "predictions": predictions,
                "recent_history": _format_recent_history(recent_rows, tail=24),
                "actual_vs_predicted": _query_actual_vs_predicted(test_limit),
            }
        ),
        200,
    )


@forecasting_bp.route("/model-metrics", methods=["GET"])
def get_model_metrics():
    """Return MAE and RMSE evaluation metrics for all models from PostgreSQL."""
    rows = ModelMetric.query.order_by(ModelMetric.rmse.asc()).all()
    if not rows:
        return (
            jsonify({"status": "error", "error": "No model metrics found in PostgreSQL."}),
            503,
        )

    best_row = next((r for r in rows if r.is_best), rows[0])
    models = [
        {
            "model_name": r.model_name,
            "mae": round(float(r.mae), 4),
            "rmse": round(float(r.rmse), 4),
            "train_rows": int(r.train_rows),
            "test_rows": int(r.test_rows),
            "train_start": r.train_start.isoformat() if r.train_start else None,
            "train_end": r.train_end.isoformat() if r.train_end else None,
            "test_start": r.test_start.isoformat() if r.test_start else None,
            "test_end": r.test_end.isoformat() if r.test_end else None,
            "is_best": bool(r.is_best),
        }
        for r in rows
    ]

    return (
        jsonify(
            {
                "status": "ok",
                "best_model": best_row.model_name,
                "models": models,
                "feature_importance": _get_feature_importance(current_app.config["MODEL_DIR"]),
            }
        ),
        200,
    )
