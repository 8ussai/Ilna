import threading
import time
from collections import deque

from fastapi import HTTPException, Request, status

# the detail of a 429; the frontend looks for the status, not this text
TOO_MANY_TRIES = "Too many tries"

# key -> (window in seconds, times of the tries within it); kept in memory, since the backend is one process
_tries: dict[str, tuple[int, deque[float]]] = {}
_lock = threading.Lock()
# old keys are dropped at most this often, so the table doesn't grow forever
_PRUNE_EVERY_SEC = 60
_last_prune = 0.0


# the visitor's address. Behind the Cloudflare tunnel every request comes from localhost, so Cloudflare's header
# is used; the server only listens on 127.0.0.1, so nobody can send that header past Cloudflare
def client_ip(request: Request) -> str:
    forwarded = request.headers.get("cf-connecting-ip", "").strip()
    if forwarded:
        return forwarded
    return request.client.host if request.client else "unknown"


# the tries of key still inside its window; the caller holds _lock
def _recent(key: str, window_sec: int, now: float) -> deque[float]:
    entry = _tries.get(key)
    if entry is None:
        entry = (window_sec, deque())
        _tries[key] = entry
    tries = entry[1]
    while tries and now - tries[0] >= window_sec:
        tries.popleft()
    return tries


# drops keys with no tries left in their window; the caller holds _lock
def _prune(now: float) -> None:
    global _last_prune
    if now - _last_prune < _PRUNE_EVERY_SEC:
        return
    _last_prune = now
    for key in [k for k, (window, tries) in _tries.items() if not tries or now - tries[-1] >= window]:
        del _tries[key]


# the 429 for a key that's full, with the seconds until its oldest try leaves the window
def _too_many(tries: deque[float], window_sec: int, now: float) -> HTTPException:
    retry_after = max(1, int(window_sec - (now - tries[0])) + 1)
    return HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail=TOO_MANY_TRIES,
        headers={"Retry-After": str(retry_after)},
    )


# raises 429 if key already had `limit` tries in the last `window_sec` seconds, without counting a new one
def check(key: str, limit: int, window_sec: int) -> None:
    now = time.monotonic()
    with _lock:
        tries = _recent(key, window_sec, now)
        if len(tries) >= limit:
            raise _too_many(tries, window_sec, now)


# counts one try against key
def record(key: str, window_sec: int) -> None:
    now = time.monotonic()
    with _lock:
        _recent(key, window_sec, now).append(now)
        _prune(now)


# check, then counts the try: for limits where every try counts, not only failed ones
def hit(key: str, limit: int, window_sec: int) -> None:
    now = time.monotonic()
    with _lock:
        tries = _recent(key, window_sec, now)
        if len(tries) >= limit:
            raise _too_many(tries, window_sec, now)
        tries.append(now)
        _prune(now)


# forgets key's tries, e.g. an account's failed logins once the right password is given
def clear(key: str) -> None:
    with _lock:
        _tries.pop(key, None)
