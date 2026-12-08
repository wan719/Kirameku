"""Bound login work per trusted source on the current single-worker API."""

from collections import OrderedDict
from math import ceil
from threading import Lock
from time import monotonic

from fastapi import HTTPException, Request

ATTEMPT_LIMIT = 10
WINDOW_SECONDS = 60
MAX_SOURCES = 4096

_attempts: OrderedDict[str, tuple[float, int]] = OrderedDict()
_lock = Lock()


def limit_login_attempts(request: Request) -> None:
    source = request.client.host if request.client else "unknown"
    with _lock:
        now = monotonic()
        while _attempts and next(iter(_attempts.values()))[0] <= now:
            _attempts.popitem(last=False)

        if source in _attempts:
            deadline, count = _attempts[source]
            if count < ATTEMPT_LIMIT:
                _attempts[source] = (deadline, count + 1)
                return
        elif len(_attempts) < MAX_SOURCES:
            _attempts[source] = (now + WINDOW_SECONDS, 1)
            return
        else:
            deadline = next(iter(_attempts.values()))[0]

        raise HTTPException(
            status_code=429,
            detail="登录尝试过于频繁，请稍后再试",
            headers={"Retry-After": str(max(1, ceil(deadline - now)))},
        )
