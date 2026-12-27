"""A sliding one-minute window per user for interpretation requests.

Kept in the process: the API runs as one instance. The count restarts when the instance does, which is acceptable for
a cost guard. The size of the window comes from ai_settings (search_rate_per_minute).
"""
import math
import time
from collections import deque

_seen: dict = {}


def retry_after(user, per_minute, now=None):
    """0 when the request may go ahead (it is then counted), otherwise the whole seconds to wait."""
    if per_minute <= 0:
        return 60
    now = time.monotonic() if now is None else now
    window = _seen.setdefault(user, deque())
    while window and now - window[0] >= 60:
        window.popleft()
    if len(window) >= per_minute:
        return max(1, math.ceil(60 - (now - window[0])))
    window.append(now)
    return 0
