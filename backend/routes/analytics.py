from typing import Dict, List, Optional
from flask import Blueprint, jsonify, request
from sqlalchemy import case, func

from database import HourlyConsumption, db

analytics_bp = Blueprint("analytics", __name__)

VALID_GRANULARITIES = {"hourly", "daily", "weekly", "monthly", "all"}
DAY_NAMES = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]


def _query_hourly_series(limit: int = 168) -> List[Dict]:
    rows = (
        HourlyConsumption.query.order_by(HourlyConsumption.timestamp.desc())
        .limit(limit)
        .all()
    )
    rows.reverse()
    return [
        {
            "period": row.timestamp.isoformat(),
            "avg_power_kw": round(float(row.global_active_power), 4),
            "peak_power_kw": round(float(row.global_active_power), 4),
            "total_energy_kwh": round(float(row.global_active_power), 4),
        }
        for row in rows
    ]


def _query_bucket_series(trunc_unit: str, fmt: str, limit: Optional[int] = None) -> List[Dict]:
    bucket = func.date_trunc(trunc_unit, HourlyConsumption.timestamp).label("period")
    query = (
        db.session.query(
            bucket,
            func.avg(HourlyConsumption.global_active_power).label("avg_power_kw"),
            func.max(HourlyConsumption.global_active_power).label("peak_power_kw"),
            func.sum(HourlyConsumption.global_active_power).label("total_energy_kwh"),
        )
        .group_by(bucket)
        .order_by(bucket.asc())
    )
    rows = query.all()
    if limit is not None:
        rows = rows[-limit:]

    return [
        {
            "period": row.period.strftime(fmt),
            "avg_power_kw": round(float(row.avg_power_kw), 4),
            "peak_power_kw": round(float(row.peak_power_kw), 4),
            "total_energy_kwh": round(float(row.total_energy_kwh), 2),
        }
        for row in rows
    ]


def _query_diurnal_profile() -> List[Dict]:
    hour_col = func.extract("hour", HourlyConsumption.timestamp).label("hour")
    dow_col = func.extract("dow", HourlyConsumption.timestamp).label("dow")

    rows = (
        db.session.query(
            hour_col,
            func.avg(
                case(
                    (dow_col.in_([0, 6]), None),
                    else_=HourlyConsumption.global_active_power,
                )
            ).label("weekday_kw"),
            func.avg(
                case(
                    (dow_col.in_([0, 6]), HourlyConsumption.global_active_power),
                    else_=None,
                )
            ).label("weekend_kw"),
        )
        .group_by(hour_col)
        .order_by(hour_col.asc())
        .all()
    )

    by_hour = {int(r.hour): r for r in rows}
    return [
        {
            "hour": hour,
            "weekday_kw": (
                round(float(by_hour[hour].weekday_kw), 4)
                if hour in by_hour and by_hour[hour].weekday_kw is not None
                else 0.0
            ),
            "weekend_kw": (
                round(float(by_hour[hour].weekend_kw), 4)
                if hour in by_hour and by_hour[hour].weekend_kw is not None
                else 0.0
            ),
        }
        for hour in range(24)
    ]


def _query_day_of_week() -> List[Dict]:
    dow_col = func.extract("dow", HourlyConsumption.timestamp).label("dow")
    rows = (
        db.session.query(
            dow_col,
            func.avg(HourlyConsumption.global_active_power).label("avg_power_kw"),
            func.sum(HourlyConsumption.global_active_power).label("total_energy_kwh"),
        )
        .group_by(dow_col)
        .all()
    )
    by_dow = {int(r.dow): r for r in rows}
    # Monday (1) through Sunday (0)
    return [
        {
            "day": DAY_NAMES[d],
            "avg_power_kw": round(float(by_dow[d].avg_power_kw), 4) if d in by_dow else 0.0,
            "total_energy_kwh": round(float(by_dow[d].total_energy_kwh), 2) if d in by_dow else 0.0,
        }
        for d in (1, 2, 3, 4, 5, 6, 0)
    ]


def _query_sub_metering() -> Dict:
    totals = db.session.query(
        func.sum(HourlyConsumption.sub_metering_1 * 60.0 / 1000.0),
        func.sum(HourlyConsumption.sub_metering_2 * 60.0 / 1000.0),
        func.sum(HourlyConsumption.sub_metering_3 * 60.0 / 1000.0),
        func.sum(HourlyConsumption.other_consumption * 60.0 / 1000.0),
    ).one()

    return {
        "kitchen_kwh": round(float(totals[0] or 0.0), 2),
        "laundry_kwh": round(float(totals[1] or 0.0), 2),
        "hvac_water_heater_kwh": round(float(totals[2] or 0.0), 2),
        "other_kwh": round(float(totals[3] or 0.0), 2),
    }


@analytics_bp.route("/analytics", methods=["GET"])
def get_analytics():
    """Return hourly, daily, weekly, and monthly consumption analytics from PostgreSQL."""
    granularity = request.args.get("granularity", "all").lower()
    if granularity not in VALID_GRANULARITIES:
        return (
            jsonify(
                {
                    "status": "error",
                    "error": f"Invalid granularity '{granularity}'. Must be one of {sorted(VALID_GRANULARITIES)}.",
                }
            ),
            400,
        )

    limit = request.args.get("limit", type=int)
    if limit is not None and limit < 1:
        return jsonify({"status": "error", "error": "limit must be a positive integer."}), 400

    row_count = db.session.query(func.count(HourlyConsumption.id)).scalar() or 0
    if row_count == 0:
        return (
            jsonify(
                {
                    "status": "error",
                    "error": "No hourly consumption records found in PostgreSQL.",
                }
            ),
            503,
        )

    if granularity == "all":
        return (
            jsonify(
                {
                    "status": "ok",
                    "hourly": _query_hourly_series(limit or 168),
                    "daily": _query_bucket_series("day", "%Y-%m-%d", limit),
                    "weekly": _query_bucket_series("week", "%Y-%m-%d", limit),
                    "monthly": _query_bucket_series("month", "%Y-%m", limit),
                    "diurnal_profile": _query_diurnal_profile(),
                    "day_of_week": _query_day_of_week(),
                    "sub_metering": _query_sub_metering(),
                }
            ),
            200,
        )

    if granularity == "hourly":
        series = _query_hourly_series(limit or 168)
    else:
        fmt = "%Y-%m" if granularity == "monthly" else "%Y-%m-%d"
        trunc = {"daily": "day", "weekly": "week", "monthly": "month"}[granularity]
        series = _query_bucket_series(trunc, fmt, limit)

    return (
        jsonify(
            {
                "status": "ok",
                "granularity": granularity,
                "count": len(series),
                "data": series,
            }
        ),
        200,
    )
