"""Bornes des options numériques, partagées par la CLI et le serveur MCP."""

import math
import sys
from typing import Any, Optional

MAX_SECONDS = 3600.0
MAX_CONCURRENCY = 500
MAX_CROSS_DEPTH = 5
MAX_CROSS_SWEEP = 20
MAX_CROSS_CALLS = 4000


def check_int(name: str, value: Any, minimum: int, maximum: Optional[int] = None) -> int:
    if isinstance(value, bool):
        raise ValueError(f"Valeur {name} invalide : {value!r}")
    if isinstance(value, float):
        if not value.is_integer():
            raise ValueError(f"Valeur {name} invalide : {value!r}")
        value = int(value)
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Valeur {name} invalide : {value!r}") from exc
    if number < minimum:
        raise ValueError(f"{name} doit valoir au moins {minimum}, reçu {number}")
    if maximum is not None and number > maximum:
        raise ValueError(f"{name} doit valoir au plus {maximum}, reçu {number}")
    return number


def check_seconds(name: str, value: Any, *, allow_zero: bool) -> float:
    if isinstance(value, bool):
        raise ValueError(f"Valeur {name} invalide : {value!r}")
    try:
        seconds = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Valeur {name} invalide : {value!r}") from exc
    if not math.isfinite(seconds):
        raise ValueError(f"{name} doit être un nombre fini de secondes")
    if seconds < 0 or (seconds == 0 and not allow_zero):
        bound = "au moins 0" if allow_zero else "supérieur à 0"
        raise ValueError(f"{name} doit être {bound} seconde(s)")
    if seconds > MAX_SECONDS:
        raise ValueError(f"{name} doit valoir au plus {MAX_SECONDS:g} secondes")
    return seconds


def check_stop(value: Any) -> int:
    return check_int("stop", value, 1, sys.maxsize)


def check_delay(value: Any) -> float:
    return check_seconds("delay", value, allow_zero=True)


def check_timeout(value: Any) -> float:
    return check_seconds("timeout", value, allow_zero=False)


def check_concurrency(value: Any) -> int:
    return check_int("concurrency", value, 1, MAX_CONCURRENCY)


def check_cross_depth(value: Any) -> int:
    return check_int("cross depth", value, 1, MAX_CROSS_DEPTH)


def check_cross_sweep(value: Any) -> int:
    return check_int("cross sweep", value, 0, MAX_CROSS_SWEEP)