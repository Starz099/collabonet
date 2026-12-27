"""Dates a user sets may not be in the past (modules/workspace/dates.py)."""
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import HTTPException

from modules.workspace.dates import changed_not_past, day_not_past, not_past


def test_empty_value_is_allowed():
    not_past(None, "x")
    day_not_past(None, "x")


def test_past_moment_is_refused_and_future_is_allowed():
    now = datetime.now(UTC)
    not_past(now + timedelta(hours=1), "x")
    not_past(now - timedelta(seconds=30), "x")  # inside the one minute slack
    with pytest.raises(HTTPException) as caught:
        not_past(now - timedelta(minutes=5), "in the past")
    assert caught.value.status_code == 422 and caught.value.detail == "in the past"


def test_all_day_entry_may_start_today_in_any_timezone():
    local_midnight = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(hours=8)
    not_past(local_midnight, "x", all_day=True)
    with pytest.raises(HTTPException):
        not_past(datetime.now(UTC) - timedelta(days=3), "x", all_day=True)


def test_day_not_past():
    today = datetime.now(UTC).date()
    day_not_past(today, "x")
    day_not_past(today + timedelta(days=30), "x")
    with pytest.raises(HTTPException):
        day_not_past(today - timedelta(days=10), "x")


def test_unchanged_stored_value_is_not_rechecked():
    old = datetime.now(UTC) - timedelta(days=2)
    changed_not_past(old, old, "x")
    with pytest.raises(HTTPException):
        changed_not_past(old - timedelta(days=1), old, "x")


def test_dates_more_than_five_years_away_are_refused():
    with pytest.raises(HTTPException):
        not_past(datetime.now(UTC) + timedelta(days=6 * 365), "x")
    with pytest.raises(HTTPException):
        day_not_past(datetime.now(UTC).date() + timedelta(days=6 * 365), "x")
