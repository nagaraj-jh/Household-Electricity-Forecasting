from pathlib import Path
from typing import Dict, List, Optional, Tuple
import numpy as np
import pandas as pd

NUMERIC_COLUMNS = [
    "Global_active_power",
    "Global_reactive_power",
    "Voltage",
    "Global_intensity",
    "Sub_metering_1",
    "Sub_metering_2",
    "Sub_metering_3",
]

DAY_ORDER = [
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
]


def load_raw_data(file_path: str | Path) -> Tuple[pd.DataFrame, Dict]:
    """Load and clean the raw UCI household power consumption dataset efficiently."""
    path = Path(file_path)
    if not path.exists() or path.stat().st_size < 100:
        raise FileNotFoundError(
            f"Valid UCI dataset not found at {path}. Please place household_power_consumption.txt there."
        )

    df = pd.read_csv(
        path,
        sep=";",
        na_values=["?", "", "nan", "NaN", "NA"],
        dtype={"Date": "string", "Time": "string"},
        low_memory=False,
    )
    raw_rows = int(len(df))

    df["timestamp"] = pd.to_datetime(
        df["Date"] + " " + df["Time"],
        format="%d/%m/%Y %H:%M:%S",
        errors="coerce",
    )
    df = df.dropna(subset=["timestamp"]).drop(columns=["Date", "Time"])

    for col in NUMERIC_COLUMNS:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    # Mask physically invalid readings as NaN
    df.loc[df["Global_active_power"] < 0, "Global_active_power"] = np.nan
    df.loc[df["Global_reactive_power"] < 0, "Global_reactive_power"] = np.nan
    df.loc[df["Voltage"] <= 0, "Voltage"] = np.nan
    df.loc[df["Global_intensity"] < 0, "Global_intensity"] = np.nan
    for sm_col in ("Sub_metering_1", "Sub_metering_2", "Sub_metering_3"):
        df.loc[df[sm_col] < 0, sm_col] = np.nan

    missing_or_invalid_rows = int(df[NUMERIC_COLUMNS].isna().any(axis=1).sum())

    # Drop records missing the primary consumption target before hourly aggregation
    df = df.dropna(subset=["Global_active_power"]).sort_values("timestamp")

    # Compute un-metered active energy per minute (Wh): (kW * 1000 / 60) - sum(sub_meterings)
    sub_sum = (
        df["Sub_metering_1"].fillna(0.0)
        + df["Sub_metering_2"].fillna(0.0)
        + df["Sub_metering_3"].fillna(0.0)
    )
    df["other_consumption"] = np.maximum(
        (df["Global_active_power"] * 1000.0 / 60.0) - sub_sum,
        0.0,
    )

    stats = {
        "source_file": path.name,
        "raw_rows": raw_rows,
        "missing_or_invalid_rows": missing_or_invalid_rows,
    }
    return df, stats


def aggregate_hourly(df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate minute-level observations into hourly consumption readings."""
    indexed = df.set_index("timestamp")
    counts = indexed["Global_active_power"].resample("1h").count().rename("reading_count")

    agg_cols = NUMERIC_COLUMNS + ["other_consumption"]
    hourly = indexed[agg_cols].resample("1h").mean()
    hourly["reading_count"] = counts

    # Retain only hours with >= 1 valid observation (never fabricate missing outages)
    hourly = hourly[hourly["reading_count"] > 0].dropna(subset=["Global_active_power"])
    hourly = hourly.reset_index()

    hourly = hourly.rename(
        columns={
            "Global_active_power": "global_active_power",
            "Global_reactive_power": "global_reactive_power",
            "Voltage": "voltage",
            "Global_intensity": "global_intensity",
            "Sub_metering_1": "sub_metering_1",
            "Sub_metering_2": "sub_metering_2",
            "Sub_metering_3": "sub_metering_3",
        }
    )
    return hourly


def process_dataset(file_path: str | Path) -> Tuple[pd.DataFrame, Dict]:
    """Run the full preprocessing pipeline from raw UCI file to hourly DataFrame."""
    raw_df, stats = load_raw_data(file_path)
    hourly_df = aggregate_hourly(raw_df)

    stats["hourly_rows"] = int(len(hourly_df))
    stats["start_timestamp"] = hourly_df["timestamp"].min().isoformat()
    stats["end_timestamp"] = hourly_df["timestamp"].max().isoformat()
    return hourly_df, stats


def compute_dashboard_summary(hourly_df: pd.DataFrame) -> Dict:
    """Compute total, average, maximum consumption and peak hour from hourly readings."""
    power = hourly_df["global_active_power"]
    peak_idx = power.idxmax()
    peak_row = hourly_df.loc[peak_idx]
    latest_row = hourly_df.iloc[-1]

    return {
        "total_consumption_kwh": round(float(power.sum()), 2),
        "average_consumption_kw": round(float(power.mean()), 4),
        "maximum_consumption_kw": round(float(peak_row["global_active_power"]), 4),
        "peak_hour": pd.to_datetime(peak_row["timestamp"]).isoformat(),
        "average_voltage": round(float(hourly_df["voltage"].mean()), 2),
        "latest_timestamp": pd.to_datetime(latest_row["timestamp"]).isoformat(),
        "latest_consumption_kw": round(float(latest_row["global_active_power"]), 4),
    }


def _format_agg_rows(df: pd.DataFrame, period_fmt: Optional[str] = None) -> List[Dict]:
    records = []
    for idx, row in df.iterrows():
        period_str = idx.strftime(period_fmt) if period_fmt else idx.isoformat()
        records.append(
            {
                "period": period_str,
                "avg_power_kw": round(float(row["mean"]), 4),
                "peak_power_kw": round(float(row["max"]), 4),
                "total_energy_kwh": round(float(row["sum"]), 2),
            }
        )
    return records


def compute_analytics_aggregations(
    hourly_df: pd.DataFrame,
    hourly_limit: int = 168,
) -> Dict:
    """Compute hourly, daily, weekly, monthly, diurnal, day-of-week, and sub-metering stats."""
    ts_df = hourly_df.copy()
    ts_df["timestamp"] = pd.to_datetime(ts_df["timestamp"])
    indexed = ts_df.set_index("timestamp").sort_index()

    recent_hourly = indexed.tail(hourly_limit)
    hourly_series = [
        {
            "period": idx.isoformat(),
            "avg_power_kw": round(float(row["global_active_power"]), 4),
            "peak_power_kw": round(float(row["global_active_power"]), 4),
            "total_energy_kwh": round(float(row["global_active_power"]), 4),
        }
        for idx, row in recent_hourly.iterrows()
    ]

    daily_agg = indexed["global_active_power"].resample("D").agg(["mean", "max", "sum"]).dropna()
    weekly_agg = indexed["global_active_power"].resample("W").agg(["mean", "max", "sum"]).dropna()
    monthly_agg = indexed["global_active_power"].resample("ME").agg(["mean", "max", "sum"]).dropna()

    # Diurnal weekday vs weekend
    ts_df["hour"] = ts_df["timestamp"].dt.hour
    ts_df["is_weekend"] = ts_df["timestamp"].dt.dayofweek >= 5
    diurnal = (
        ts_df.groupby(["hour", "is_weekend"])["global_active_power"]
        .mean()
        .unstack()
        .reindex(range(24))
        .fillna(0.0)
    )
    diurnal_profile = [
        {
            "hour": int(hour),
            "weekday_kw": round(float(diurnal.loc[hour, False]), 4),
            "weekend_kw": round(float(diurnal.loc[hour, True]), 4),
        }
        for hour in range(24)
    ]

    # Day-of-week profile
    ts_df["day_name"] = ts_df["timestamp"].dt.day_name()
    dow_agg = (
        ts_df.groupby("day_name")["global_active_power"]
        .agg(["mean", "sum"])
        .reindex(DAY_ORDER)
        .fillna(0.0)
    )
    day_of_week = [
        {
            "day": day,
            "avg_power_kw": round(float(dow_agg.loc[day, "mean"]), 4),
            "total_energy_kwh": round(float(dow_agg.loc[day, "sum"]), 2),
        }
        for day in DAY_ORDER
    ]

    # Sub-metering energy breakdown (convert mean Wh/min in each hour -> kWh/hour via * 60 / 1000)
    sub_metering = {
        "kitchen_kwh": round(float(ts_df["sub_metering_1"].sum() * 60.0 / 1000.0), 2),
        "laundry_kwh": round(float(ts_df["sub_metering_2"].sum() * 60.0 / 1000.0), 2),
        "hvac_water_heater_kwh": round(float(ts_df["sub_metering_3"].sum() * 60.0 / 1000.0), 2),
        "other_kwh": round(float(ts_df["other_consumption"].sum() * 60.0 / 1000.0), 2),
    }

    return {
        "hourly": hourly_series,
        "daily": _format_agg_rows(daily_agg, "%Y-%m-%d"),
        "weekly": _format_agg_rows(weekly_agg, "%Y-%m-%d"),
        "monthly": _format_agg_rows(monthly_agg, "%Y-%m"),
        "diurnal_profile": diurnal_profile,
        "day_of_week": day_of_week,
        "sub_metering": sub_metering,
    }
