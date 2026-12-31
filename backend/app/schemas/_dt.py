from datetime import datetime, timezone


def as_utc(v):
    """Databases such as SQLite return naive datetimes; every stored timestamp is UTC."""
    if isinstance(v, datetime) and v.tzinfo is None:
        return v.replace(tzinfo=timezone.utc)
    return v
