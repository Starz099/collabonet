"""One rule for dates a user picks: they may not be in the past. Raise 422 so the client can show the message."""
from datetime import UTC, datetime, timedelta
from fastapi import HTTPException

# A picker rounds to the minute and clocks differ a little, so "now" is allowed this much slack.
SLACK = timedelta(seconds=60)
# An all-day entry is stored as local midnight. The user's day may be a day behind or ahead of UTC.
ALL_DAY_SLACK = timedelta(days=1)
# Nothing a user schedules is planned further out than this. It stops typos such as the year 3026 or 9999.
MAX_AHEAD = timedelta(days=5 * 365)


def not_past(moment, message, *, all_day=False):
    """moment is None (field left empty) or a timezone-aware datetime. Raises 422 when it is already over."""
    if moment is None:
        return
    now = datetime.now(UTC)
    if moment < now - (ALL_DAY_SLACK if all_day else SLACK):
        raise HTTPException(422, message)
    if moment > now + MAX_AHEAD:
        raise HTTPException(422, "The date is more than 5 years away.")


def day_not_past(day, message):
    """day is None or a date. Today is allowed."""
    if day is None:
        return
    today = datetime.now(UTC).date()
    if day < today - timedelta(days=1):
        raise HTTPException(422, message)
    if day > today + MAX_AHEAD:
        raise HTTPException(422, "The date is more than 5 years away.")


def changed_not_past(new, old, message, *, all_day=False):
    """Edits may keep a stored value untouched, so only a changed value is checked."""
    if new != old:
        not_past(new, message, all_day=all_day)

