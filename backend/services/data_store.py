from pathlib import Path
from threading import Lock
from typing import Any, Dict
import joblib

from services.data_processing import (
    compute_analytics_aggregations,
    compute_dashboard_summary,
    process_dataset,
)
from services.ml_models import forecast_future_hours, train_and_evaluate_models

_LOCK = Lock()
_CACHE: Dict[str, Any] = {}


def _cache_is_fresh(cache_file: Path, source_file: Path) -> bool:
    return (
        cache_file.exists()
        and source_file.exists()
        and cache_file.stat().st_mtime >= source_file.stat().st_mtime
    )


def get_app_state(data_file_path: str | Path, model_dir: str | Path) -> Dict[str, Any]:
    """Load preprocessed dataset, aggregations, and trained ML results with disk & memory caching."""
    data_path = Path(data_file_path)
    models_path = Path(model_dir)
    models_path.mkdir(parents=True, exist_ok=True)

    cache_file = models_path / "pipeline_state.joblib"

    with _LOCK:
        if _CACHE.get("loaded"):
            return _CACHE

        if _cache_is_fresh(cache_file, data_path):
            saved = joblib.load(cache_file)
            required_models = [
                models_path / "linear_regression.joblib",
                models_path / "random_forest.joblib",
            ]
            if all(p.exists() for p in required_models):
                _CACHE.update(saved)
                _CACHE["loaded"] = True
                return _CACHE

        hourly_df, dataset_stats = process_dataset(data_path)
        dashboard_summary = compute_dashboard_summary(hourly_df)
        analytics_data = compute_analytics_aggregations(hourly_df)
        ml_results = train_and_evaluate_models(hourly_df, models_path)

        # Normalize datetimes in metrics to ISO strings for JSON serialization
        serialized_metrics = []
        for m in ml_results["metrics"]:
            entry = dict(m)
            for dt_key in ("train_start", "train_end", "test_start", "test_end"):
                if entry.get(dt_key) is not None and hasattr(entry[dt_key], "isoformat"):
                    entry[dt_key] = entry[dt_key].isoformat()
            serialized_metrics.append(entry)

        best_model = next((m for m in serialized_metrics if m["is_best"]), serialized_metrics[0])
        default_forecasts = {
            name: forecast_future_hours(hourly_df, model_name=name, model_dir=models_path, horizon=24)
            for name in ("naive_persistence", "linear_regression", "random_forest")
        }

        state_payload = {
            "hourly_df": hourly_df,
            "dataset_stats": dataset_stats,
            "dashboard_summary": dashboard_summary,
            "analytics": analytics_data,
            "metrics": serialized_metrics,
            "best_model": best_model,
            "test_predictions": ml_results["test_predictions"],
            "feature_importance": ml_results["feature_importance"],
            "default_forecasts": default_forecasts,
        }

        joblib.dump(state_payload, cache_file, compress=3)
        _CACHE.update(state_payload)
        _CACHE["loaded"] = True
        return _CACHE
