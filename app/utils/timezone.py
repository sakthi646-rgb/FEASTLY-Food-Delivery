from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo

from flask import current_app


def get_app_timezone() -> ZoneInfo:
    """Return configured ZoneInfo (defaults to Asia/Kolkata)."""
    tz_name = "Asia/Kolkata"
    try:
        tz_name = current_app.config.get("APP_TIMEZONE", "Asia/Kolkata")
    except RuntimeError:
        pass
    return ZoneInfo(tz_name)


def now_ist() -> datetime:
    """Return current timezone-aware datetime in APP_TIMEZONE (Asia/Kolkata)."""
    return datetime.now(get_app_timezone())


def utc_now_naive() -> datetime:
    """Return current UTC datetime as naive UTC for MySQL DATETIME columns."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def utc_to_ist(dt: datetime | None) -> datetime | None:
    """Convert a naive UTC or aware datetime into Asia/Kolkata timezone."""
    if dt is None:
        return None
    tz = get_app_timezone()
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(tz)


def is_within_operating_hours(
    opening_time: time | None,
    closing_time: time | None,
    check_time: time | None = None,
) -> bool:
    """Determine if a restaurant is open at check_time (supports across-midnight hours)."""
    if opening_time is None or closing_time is None:
        return True
    current = check_time or now_ist().time()
    if opening_time == closing_time:
        return True
    if opening_time < closing_time:
        return opening_time <= current <= closing_time
    # Across midnight (e.g., 18:00 to 03:00)
    return current >= opening_time or current <= closing_time
