from pathlib import Path
from flask import Blueprint, current_app, jsonify
from sqlalchemy import func

from database import (
    DatasetMetadata,
    HourlyConsumption,
    ModelMetric,
    Prediction,
    check_db_connection,
    db,
)

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.route("/health", methods=["GET"])
def health_check():
    """Return backend service health, dataset readiness, and PostgreSQL status."""
    data_path = Path(current_app.config["DATA_FILE_PATH"])
    dataset_present = data_path.exists() and data_path.stat().st_size > 100
    db_status = check_db_connection()

    if not dataset_present or not db_status.get("connected"):
        return (
            jsonify(
                {
                    "status": "degraded",
                    "service": "household-electricity-forecasting",
                    "dataset_present": dataset_present,
                    "database": db_status,
                }
            ),
            503,
        )

    return (
        jsonify(
            {
                "status": "ok",
                "service": "household-electricity-forecasting",
                "dataset_present": True,
                "database": db_status,
            }
        ),
        200,
    )


@dashboard_bp.route("/dashboard", methods=["GET"])
def get_dashboard():
    """Return total, average, maximum consumption, peak hour, and KPIs from PostgreSQL."""
    meta = DatasetMetadata.query.order_by(DatasetMetadata.id.desc()).first()
    agg = db.session.query(
        func.sum(HourlyConsumption.global_active_power),
        func.avg(HourlyConsumption.global_active_power),
        func.max(HourlyConsumption.global_active_power),
        func.avg(HourlyConsumption.voltage),
    ).one()

    if not meta or agg[0] is None:
        return (
            jsonify(
                {
                    "status": "error",
                    "error": "PostgreSQL tables are empty. Run sync-db to populate dataset records.",
                }
            ),
            503,
        )

    peak_row = HourlyConsumption.query.order_by(
        HourlyConsumption.global_active_power.desc(),
        HourlyConsumption.timestamp.asc(),
    ).first()
    latest_row = HourlyConsumption.query.order_by(HourlyConsumption.timestamp.desc()).first()

    best_model = ModelMetric.query.filter_by(is_best=True).first()
    if not best_model:
        best_model = ModelMetric.query.order_by(ModelMetric.rmse.asc()).first()

    next_hour_fc = None
    if best_model:
        next_hour_fc = (
            Prediction.query.filter_by(model_name=best_model.model_name, split="forecast")
            .order_by(Prediction.timestamp.asc())
            .first()
        )

    return (
        jsonify(
            {
                "status": "ok",
                "total_consumption_kwh": round(float(agg[0]), 2),
                "average_consumption_kw": round(float(agg[1]), 4),
                "maximum_consumption_kw": round(float(agg[2]), 4),
                "peak_hour": peak_row.timestamp.isoformat() if peak_row else None,
                "average_voltage": round(float(agg[3]), 2) if agg[3] is not None else 0.0,
                "latest_timestamp": latest_row.timestamp.isoformat() if latest_row else None,
                "latest_consumption_kw": (
                    round(float(latest_row.global_active_power), 4) if latest_row else None
                ),
                "dataset": {
                    "source_file": meta.source_file,
                    "raw_rows": int(meta.raw_rows),
                    "missing_or_invalid_rows": int(meta.missing_or_invalid_rows),
                    "hourly_rows": int(meta.hourly_rows),
                    "start_timestamp": meta.start_timestamp.isoformat(),
                    "end_timestamp": meta.end_timestamp.isoformat(),
                },
                "best_model": (
                    {
                        "model_name": best_model.model_name,
                        "mae": round(float(best_model.mae), 4),
                        "rmse": round(float(best_model.rmse), 4),
                    }
                    if best_model
                    else None
                ),
                "next_hour_forecast": (
                    {
                        "timestamp": next_hour_fc.timestamp.isoformat(),
                        "predicted_power": round(float(next_hour_fc.predicted_power), 4),
                        "model_name": next_hour_fc.model_name,
                    }
                    if next_hour_fc
                    else None
                ),
            }
        ),
        200,
    )
