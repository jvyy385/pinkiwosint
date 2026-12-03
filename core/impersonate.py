"""Requêtes à empreinte TLS navigateur, pour franchir les murs anti-bot."""

import asyncio
import threading
from typing import Callable, Literal, Optional

from curl_cffi import requests as cffi

from pinkiwosint.core.helpers import get_global_timeout, get_proxy
from pinkiwosint.core.result import Result

DEFAULT_IMPERSONATE = "chrome"
DEFAULT_TIMEOUT = 15.0

_sessions: dict[tuple, cffi.Session] = {}
_locks: dict[tuple, threading.Lock] = {}
_warmed: set[tuple] = {}
_guard = threading.Lock()


def _timeout() -> float:
    value = get_global_timeout()
    return value if value is not None else DEFAULT_TIMEOUT


def _session(impersonate: str, proxy: Optional[str], warmup_url: Optional[str]) -> cffi.Session:
    key = (impersonate, proxy)
    warm_key = (*key, warmup_url)
    with _guard:
        session = _sessions.get(key)
        if session is None:
            session = cffi.Session(
                impersonate=impersonate,  # type: ignore[arg-type]
                proxies={"http": proxy, "https": proxy} if proxy else None,
            )
            _sessions[key] = session
        lock = _locks.setdefault(key, threading.Lock())

    if warmup_url and warm_key not in _warmed:
        with lock:
            if warm_key not in _warmed:
                # Un warm-up bloqué (403) pose quand même le cookie de clearance.
                session.get(warmup_url, timeout=_timeout())
                _warmed.add(warm_key)
    return session


def impersonate_request(
    url: str,
    method: Literal["GET", "POST"] = "GET",
    warmup_url: Optional[str] = None,
    impersonate: str = DEFAULT_IMPERSONATE,
    **kwargs,
) -> cffi.Response:
    session = _session(impersonate, get_proxy(), warmup_url)
    kwargs.setdefault("timeout", _timeout())
    kwargs.setdefault("allow_redirects", False)
    return session.request(method, url, **kwargs)


def get_warm_session(impersonate: str = DEFAULT_IMPERSONATE, warmup_url: Optional[str] = None):
    return _session(impersonate, get_proxy(), warmup_url)


def get_impersonate_timeout() -> float:
    return _timeout()


async def impersonate_request_async(url: str, *args, **kwargs) -> cffi.Response:
    return await asyncio.to_thread(impersonate_request, url, *args, **kwargs)


def impersonate_validate(
    url: str,
    func: Callable[[cffi.Response], Result],
    warmup_url: Optional[str] = None,
    impersonate: str = DEFAULT_IMPERSONATE,
    show_url: Optional[str] = None,
    **kwargs,
) -> Result:
    display_url = show_url or url
    try:
        return func(impersonate_request(url, warmup_url=warmup_url, impersonate=impersonate, **kwargs)).update(
            url=display_url
        )
    except Exception as exc:
        return Result.error(exc, url=display_url)