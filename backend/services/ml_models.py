from pathlib import Path
from typing import Dict, List, Tuple
import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

FEATURE_COLUMNS = [
    "lag_1h",
    "lag_2h",
    "lag_3h",
    "lag_24h",
    "lag_168h",
    "rolling_mean_24h",
    "rolling_std_24h",
    "hour_sin",
    "hour_cos",
    "day_of_week",
    "is_weekend",
    "month",
    "voltage_lag_1h",
    "sub_metering_3_lag_1h",
]


def build_supervised_features(hourly_df: pd.DataFrame) -> pd.DataFrame:
    """Create strictly causal lag, rolling, and calendar features for next-hour forecasting."""
    df = hourly_df.copy()
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    df = df.sort_values("timestamp").drop_duplicates(subset=["timestamp"]).set_index("timestamp")

    # Reindex to strict 1-hour grid so lags never jump across sensor outage gaps
    grid = df.asfreq("1h")

    features = pd.DataFrame(index=grid.index)
    power = grid["global_active_power"]

    features["lag_1h"] = power.shift(1)
    features["lag_2h"] = power.shift(2)
    features["lag_3h"] = power.shift(3)
    features["lag_24h"] = power.shift(24)
    features["lag_168h"] = power.shift(168)
    features["rolling_mean_24h"] = power.shift(1).rolling(window=24, min_periods=24).mean()
    features["rolling_std_24h"] = power.shift(1).rolling(window=24, min_periods=24).std()

    hours = grid.index.hour
    features["hour_sin"] = np.sin(2 * np.pi * hours / 24.0)
    features["hour_cos"] = np.cos(2 * np.pi * hours / 24.0)
    features["day_of_week"] = grid.index.dayofweek
    features["is_weekend"] = (grid.index.dayofweek >= 5).astype(int)
    features["month"] = grid.index.month

    features["voltage_lag_1h"] = grid["voltage"].shift(1)
    features["sub_metering_3_lag_1h"] = grid["sub_metering_3"].shift(1)
    features["target"] = power

    supervised = features.dropna().reset_index().rename(columns={"index": "timestamp"})
    return supervised


def _evaluate(y_true: np.ndarray, y_pred: np.ndarray) -> Tuple[float, float]:
    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(np.sqrt(mean_squared_error(y_true, y_pred)))
    return mae, rmse


def train_and_evaluate_models(
    hourly_df: pd.DataFrame,
    model_dir: str | Path,
    train_ratio: float = 0.8,
) -> Dict:
    """Train naive persistence, Linear Regression, and Random Forest models chronologically."""
    model_path = Path(model_dir)
    model_path.mkdir(parents=True, exist_ok=True)

    supervised = build_supervised_features(hourly_df)
    split_idx = int(len(supervised) * train_ratio)

    train_df = supervised.iloc[:split_idx].copy()
    test_df = supervised.iloc[split_idx:].copy()

    X_train = train_df[FEATURE_COLUMNS]
    y_train = train_df["target"].to_numpy()
    X_test = test_df[FEATURE_COLUMNS]
    y_test = test_df["target"].to_numpy()

    # 1. Naive persistence baseline: y_hat(t) = y(t - 1h)
    naive_pred = X_test["lag_1h"].to_numpy()
    naive_mae, naive_rmse = _evaluate(y_test, naive_pred)

    # 2. Linear Regression
    lr_pipeline = Pipeline(
        [
            ("scaler", StandardScaler()),
            ("model", LinearRegression()),
        ]
    )
    lr_pipeline.fit(X_train, y_train)
    lr_pred = np.clip(lr_pipeline.predict(X_test), 0.0, None)
    lr_mae, lr_rmse = _evaluate(y_test, lr_pred)
    joblib.dump(lr_pipeline, model_path / "linear_regression.joblib")

    # 3. Random Forest Regressor
    rf_model = RandomForestRegressor(
        n_estimators=100,
        max_depth=14,
        min_samples_leaf=5,
        random_state=42,
        n_jobs=-1,
    )
    rf_model.fit(X_train, y_train)
    rf_pred = np.clip(rf_model.predict(X_test), 0.0, None)
    rf_mae, rf_rmse = _evaluate(y_test, rf_pred)
    joblib.dump(rf_model, model_path / "random_forest.joblib")

    metrics_list = [
        {"model_name": "naive_persistence", "mae": naive_mae, "rmse": naive_rmse},
        {"model_name": "linear_regression", "mae": lr_mae, "rmse": lr_rmse},
        {"model_name": "random_forest", "mae": rf_mae, "rmse": rf_rmse},
    ]
    best_model = min(metrics_list, key=lambda m: m["rmse"])["model_name"]

    split_info = {
        "train_rows": int(len(train_df)),
        "test_rows": int(len(test_df)),
        "train_start": train_df["timestamp"].min().to_pydatetime(),
        "train_end": train_df["timestamp"].max().to_pydatetime(),
        "test_start": test_df["timestamp"].min().to_pydatetime(),
        "test_end": test_df["timestamp"].max().to_pydatetime(),
    }

    for m in metrics_list:
        m.update(split_info)
        m["is_best"] = m["model_name"] == best_model

    predictions_df = pd.DataFrame(
        {
            "timestamp": test_df["timestamp"].to_numpy(),
            "actual_power": y_test,
            "naive_persistence": naive_pred,
            "linear_regression": lr_pred,
            "random_forest": rf_pred,
        }
    )

    feature_importance = dict(
        zip(FEATURE_COLUMNS, [float(v) for v in rf_model.feature_importances_])
    )

    return {
        "metrics": metrics_list,
        "test_predictions": predictions_df,
        "feature_importance": feature_importance,
    }


def forecast_future_hours(
    hourly_df: pd.DataFrame,
    model_name: str,
    model_dir: str | Path,
    horizon: int = 24,
) -> List[Dict]:
    """Generate recursive hourly forecasts starting after the latest observed hour."""
    if horizon < 1 or horizon > 168:
        raise ValueError("Horizon must be between 1 and 168 hours.")

    df = hourly_df.copy()
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    df = df.sort_values("timestamp").drop_duplicates(subset=["timestamp"]).set_index("timestamp")
    grid = df.asfreq("1h")

    # Fill any tiny gaps only at the tail using forward-fill on the history window
    power_series = grid["global_active_power"].ffill()
    last_voltage = float(grid["voltage"].dropna().iloc[-1])
    last_sub3 = float(grid["sub_metering_3"].dropna().iloc[-1])
    last_ts = power_series.index.max()

    model = None
    if model_name != "naive_persistence":
        model_file = Path(model_dir) / f"{model_name}.joblib"
        if not model_file.exists():
            raise FileNotFoundError(f"Trained model not found: {model_file}")
        model = joblib.load(model_file)

    history = power_series.copy()
    forecasts: List[Dict] = []

    for step in range(1, horizon + 1):
        target_ts = last_ts + pd.Timedelta(hours=step)
        lag_1 = float(history.loc[target_ts - pd.Timedelta(hours=1)])
        lag_2 = float(history.loc[target_ts - pd.Timedelta(hours=2)])
        lag_3 = float(history.loc[target_ts - pd.Timedelta(hours=3)])
        lag_24 = float(history.loc[target_ts - pd.Timedelta(hours=24)])
        lag_168 = float(history.loc[target_ts - pd.Timedelta(hours=168)])

        window_24 = history.loc[
            target_ts - pd.Timedelta(hours=24) : target_ts - pd.Timedelta(hours=1)
        ]
        roll_mean = float(window_24.mean())
        roll_std = float(window_24.std(ddof=1)) if len(window_24) > 1 else 0.0

        if model_name == "naive_persistence":
            pred = lag_1
        else:
            row = pd.DataFrame(
                [
                    {
                        "lag_1h": lag_1,
                        "lag_2h": lag_2,
                        "lag_3h": lag_3,
                        "lag_24h": lag_24,
                        "lag_168h": lag_168,
                        "rolling_mean_24h": roll_mean,
                        "rolling_std_24h": roll_std,
                        "hour_sin": float(np.sin(2 * np.pi * target_ts.hour / 24.0)),
                        "hour_cos": float(np.cos(2 * np.pi * target_ts.hour / 24.0)),
                        "day_of_week": int(target_ts.dayofweek),
                        "is_weekend": int(target_ts.dayofweek >= 5),
                        "month": int(target_ts.month),
                        "voltage_lag_1h": last_voltage,
                        "sub_metering_3_lag_1h": last_sub3,
                    }
                ]
            )[FEATURE_COLUMNS]
            pred = float(max(0.0, model.predict(row)[0]))

        history.loc[target_ts] = pred
        forecasts.append(
            {
                "timestamp": target_ts.isoformat(),
                "predicted_power": round(pred, 4),
            }
        )

    return forecasts
