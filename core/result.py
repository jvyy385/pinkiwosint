"""Modèle de résultat d'un scan et ses rendus (console, JSON, CSV)."""

import csv
import io
import json
from enum import Enum

from colorama import Fore, Style

from pinkiwosint.core.helpers import ScanConfig
from pinkiwosint.core.terminal import strip_terminal_controls

CSV_FIELDS = ["username", "category", "site_name", "status", "url", "extra", "media", "reason"]

_FORMULA_CHARS = ("=", "+", "-", "@", "\t", "\r", "\n")


def _csv_safe(value):
    """Neutralise l'injection de formules dans un tableur."""
    if value is None:
        return value
    text = str(value)
    return "'" + text if text.lstrip().startswith(_FORMULA_CHARS) else value


def indent_block(text: str, level: int, keep_first: bool = False) -> str:
    if level <= 0 or not text:
        return text
    pad = " " * level
    lines = text.splitlines()
    if keep_first and lines:
        return lines[0] + "\n" + "\n".join(pad + line for line in lines[1:])
    return "\n".join(pad + line for line in lines)


def humanize_exception(exc: Exception) -> str:
    msg = str(exc).lower()
    table = (
        ("10054", "Connexion fermée par le serveur distant"),
        ("11001", "Nom d'hôte non résolu"),
        ("errno 7", "Pas de connexion ou échec DNS"),
        ("no address associated with hostname", "Pas de connexion ou échec DNS"),
        ("errno 101", "Réseau injoignable"),
        ("network is unreachable", "Réseau injoignable"),
        ("curl: (28)", "Délai de connexion dépassé (essaie un VPN)"),
        ("connection timed out", "Délai de connexion dépassé (essaie un VPN)"),
    )
    for needle, label in table:
        if needle in msg:
            return label
    return str(exc)


class Status(Enum):
    TAKEN = 0
    AVAILABLE = 1
    ERROR = 2
    SKIPPED = 3

    def to_label(self, is_email: bool = False) -> str:
        if self is Status.ERROR:
            return "Error"
        if self is Status.SKIPPED:
            return "Skipped"
        if is_email:
            return "Registered" if self is Status.TAKEN else "Not Registered"
        return "Found" if self is Status.TAKEN else "Not Found"

    def __str__(self) -> str:
        return self.to_label()


class Result:
    """Verdict d'un site pour une cible, plus les métadonnées récoltées."""

    def __init__(self, status: Status, reason: str | Exception | None = None, **kwargs):
        self.status = status
        self.reason = reason
        self.username: str | None = None
        self.site_name: str | None = None
        self.category: str | None = None
        self.url = ""
        self.extra: dict[str, str | bool | int] = {}
        self.media: dict[str, str] = {}
        self.is_email = False
        self.update(**kwargs)

    def update(self, **kwargs):
        for field in ("username", "site_name", "category", "is_email", "url"):
            if kwargs.get(field) is not None:
                setattr(self, field, kwargs[field])

        for key, value in (kwargs.get("extra") or {}).items():
            if value is None or (isinstance(value, str) and not value.strip()):
                continue
            clean = key.strip().rstrip(":").strip().replace(" ", "_").lower()
            if clean:
                self.extra[clean] = value if isinstance(value, (bool, int)) else str(value)

        for key, value in (kwargs.get("media") or {}).items():
            if value is not None and str(value).strip():
                self.media[key.strip().lower()] = str(value).strip()

        return self

    @classmethod
    def taken(cls, reason=None, **kwargs):
        return cls(Status.TAKEN, reason, **kwargs)

    @classmethod
    def available(cls, reason=None, **kwargs):
        return cls(Status.AVAILABLE, reason, **kwargs)

    @classmethod
    def error(cls, reason=None, **kwargs):
        return cls(Status.ERROR, reason, **kwargs)

    @classmethod
    def skipped(cls, reason=None, **kwargs):
        return cls(Status.SKIPPED, reason, **kwargs)

    @classmethod
    def from_number(cls, index: int, reason=None):
        try:
            return cls(Status(index), reason)
        except ValueError:
            return cls(Status.ERROR, "Statut invalide.")

    def to_number(self) -> int:
        return self.status.value

    def has_reason(self) -> bool:
        return self.reason is not None

    def get_reason(self) -> str:
        if self.status is Status.SKIPPED and self.reason is None:
            return "Prévient la cible par e-mail de réinitialisation"
        if self.reason is None:
            return ""
        if isinstance(self.reason, str):
            return self.reason
        return f"{type(self.reason).__name__}: {humanize_exception(self.reason)}"

    def as_dict(self) -> dict:
        return {
            "status": self.status.to_label(self.is_email),
            "reason": self.get_reason(),
            "username": self.username,
            "site_name": self.site_name,
            "category": self.category,
            "url": self.url,
            "extra": self.extra,
            "media": self.media,
            "is_email": self.is_email,
        }

    def to_dict(self) -> dict:
        data = self.as_dict()
        if self.is_email:
            data["email"] = data.pop("username")
        data.pop("is_email", None)
        return data

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=4, ensure_ascii=False)

    def to_csv(self) -> str:
        data = self.as_dict()
        for key in ("extra", "media"):
            data[key] = "; ".join(f"{k}: {v}" for k, v in data.get(key, {}).items())
        data.pop("is_email")
        data = {k: _csv_safe(v) for k, v in data.items()}
        buf = io.StringIO()
        csv.DictWriter(buf, fieldnames=CSV_FIELDS, lineterminator="").writerow(data)
        return buf.getvalue()

    def is_found(self) -> bool:
        return self.status is Status.TAKEN

    def is_visible(self, configs: ScanConfig | None = None) -> bool:
        if configs and configs.show_all:
            return True
        return self.status in (Status.TAKEN, Status.SKIPPED)

    def _color(self) -> str:
        if self.status is Status.ERROR:
            return Fore.YELLOW
        if self.status is Status.SKIPPED:
            return Fore.WHITE
        return Fore.GREEN if self.status is Status.TAKEN else Fore.RED

    def _icon(self) -> str:
        return {
            Status.ERROR: "[!]",
            Status.SKIPPED: "[~]",
            Status.TAKEN: "[+]",
            Status.AVAILABLE: "[-]",
        }[self.status]

    def get_console_output(self, configs: ScanConfig | None = None) -> str:
        color = self._color()
        site = strip_terminal_controls(self.site_name)
        url = (
            f" {Fore.WHITE}[{strip_terminal_controls(self.url)}]{color}"
            if (configs and configs.verbose) and self.url
            else ""
        )
        handle = f" ({strip_terminal_controls(self.username)})" if self.username else ""
        reason = indent_block(
            f" ({strip_terminal_controls(self.get_reason())})", 12, True
        ) if self.has_reason() else ""

        details = ""
        items = list(self.extra.items()) + list(self.media.items())
        for index, (key, value) in enumerate(items):
            branch = "└──" if index == len(items) - 1 else "├──"
            value = strip_terminal_controls(value)
            if len(value.splitlines()) > 1:
                value = "\n" + indent_block(value, 12)
            details += f"\n{' ' * 6}{Fore.CYAN}{branch} {strip_terminal_controls(key)}: {value}"

        return (
            f"  {color}{self._icon()} {site}{url} {handle}: "
            f"{self.status.to_label(self.is_email)}{reason}{details}{Style.RESET_ALL}"
        )

    def show(self, configs: ScanConfig):
        if self.is_visible(configs):
            print(self.get_console_output(configs))
        return self

    def __str__(self) -> str:
        return self.get_reason()

    def __eq__(self, other):
        if isinstance(other, Status):
            return self.status is other
        if isinstance(other, Result):
            return self.status is other.status
        if isinstance(other, int):
            return self.to_number() == other
        return NotImplemented