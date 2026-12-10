from typing import Dict
import pandas as pd
from sqlalchemy import func, text

from database import DatasetMetadata, HourlyConsumption, ModelMetric, Prediction, db
from services.data_processing import process_dataset
from services.ml_models import forecast_future_hours, train_and_evaluate_models


def _bulk_insert(table, records: list[dict], chunk_size: int = 5000) -> None:
    if not records:
        return
    for i in range(0, len(records), chunk_size):
        db.session.execute(table.insert(), records[i : i + chunk_size])


def _get_table_counts() -> Dict[str, int]:
    return {
        "hourly_consumption": int(db.session.query(func.count(HourlyConsumption.id)).scalar() or 0),
        "model_metrics": int(db.session.query(func.count(ModelMetric.id)).scalar() or 0),
        "predictions": int(db.session.query(func.count(Prediction.id)).scalar() or 0),
        "dataset_metadata": int(db.session.query(func.count(DatasetMetadata.id)).scalar() or 0),
    }


def sync_all_to_postgres(app, horizon: int = 24, replace: bool = False) -> Dict:
    """Load real UCI dataset, aggregate hourly, train models, and persist to PostgreSQL."""
    with app.app_context():
        db.create_all()

        existing_counts = _get_table_counts()
        if any(existing_counts.values()) and not replace:
            return {
                "status": "skipped",
                "reason": "Existing PostgreSQL data preserved; pass --replace to overwrite.",
                "existing_counts": existing_counts,
            }

        hourly_df, stats = process_dataset(app.config["DATA_FILE_PATH"])
        training_result = train_and_evaluate_models(hourly_df, app.config["MODEL_DIR"])

        if replace and any(existing_counts.values()):
            db.session.execute(
                text(
                    "TRUNCATE TABLE predictions, model_metrics, hourly_consumption, dataset_metadata RESTART IDENTITY"
                )
            )

        # Normalize ISO timestamps back to Python datetimes for ORM DateTime columns
        meta_payload = {
            **stats,
            "start_timestamp": pd.to_datetime(stats["start_timestamp"]).to_pydatetime(),
            "end_timestamp": pd.to_datetime(stats["end_timestamp"]).to_pydatetime(),
        }
        db.session.add(DatasetMetadata(**meta_payload))

        hourly_records = [
            {
                "timestamp": row.timestamp.to_pydatetime() if hasattr(row.timestamp, "to_pydatetime") else row.timestamp,
                "global_active_power": float(row.global_active_power),
                "global_reactive_power": None if pd.isna(row.global_reactive_power) else float(row.global_reactive_power),
                "voltage": None if pd.isna(row.voltage) else float(row.voltage),
                "global_intensity": None if pd.isna(row.global_intensity) else float(row.global_intensity),
                "sub_metering_1": None if pd.isna(row.sub_metering_1) else float(row.sub_metering_1),
                "sub_metering_2": None if pd.isna(row.sub_metering_2) else float(row.sub_metering_2),
                "sub_metering_3": None if pd.isna(row.sub_metering_3) else float(row.sub_metering_3),
                "other_consumption": None if pd.isna(row.other_consumption) else float(row.other_consumption),
                "reading_count": int(row.reading_count),
            }
            for row in hourly_df.itertuples(index=False)
        ]
        _bulk_insert(HourlyConsumption.__table__, hourly_records)

        for metric in training_result["metrics"]:
            db.session.add(ModelMetric(**metric))

        test_preds_df = training_result["test_predictions"]
        prediction_records = []
        for row in test_preds_df.itertuples(index=False):
            ts = row.timestamp.to_pydatetime() if hasattr(row.timestamp, "to_pydatetime") else row.timestamp
            actual = float(row.actual_power)
            for model_name in ("naive_persistence", "linear_regression", "random_forest"):
                prediction_records.append(
                    {
                        "timestamp": ts,
                        "model_name": model_name,
                        "actual_power": actual,
                        "predicted_power": float(getattr(row, model_name)),
                        "split": "test",
                    }
                )

        for model_name in ("naive_persistence", "linear_regression", "random_forest"):
            fc_list = forecast_future_hours(
                hourly_df,
                model_name=model_name,
                model_dir=app.config["MODEL_DIR"],
                horizon=horizon,
            )
            for item in fc_list:
                prediction_records.append(
                    {
                        "timestamp": pd.to_datetime(item["timestamp"]).to_pydatetime(),
                        "model_name": model_name,
                        "actual_power": None,
                        "predicted_power": float(item["predicted_power"]),
                        "split": "forecast",
                    }
                )

        _bulk_insert(Prediction.__table__, prediction_records)
        db.session.commit()

        return {
            "status": "synced",
            "metadata": stats,
            "metrics": training_result["metrics"],
            "hourly_inserted": len(hourly_records),
            "predictions_inserted": len(prediction_records),
        }
