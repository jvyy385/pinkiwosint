"""Affichage de données non fiables sans laisser le terminal être piloté."""

import re

_CONTROLS = re.compile(
    r"\x1b\[[0-?]*[ -/]*[@-~]"
    r"|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)"
    r"|\x1b[@-Z\\-_]"
    r"|[\x00-\x08\x0b-\x1f\x7f]"
    r"|[\u0080-\u009f]"
    r"|[\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]"
)


def strip_terminal_controls(value: object) -> str:
    return _CONTROLS.sub("", str(value))


def rich_safe(value: object) -> str:
    from rich.markup import escape

    return escape(strip_terminal_controls(value))


def scanning_description(target: object, site: object | None = None) -> str:
    label = rich_safe(target)
    if site is None:
        return f"[cyan]Scan de {label}..."
    return f"[cyan]Scan de {label}... ({rich_safe(site)})"