"""Configuration de scan, chargement des modules, proxys et validation de cible."""

import asyncio
import functools
import importlib.util
import inspect
import json
import os
import random
import re
import threading
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any, Callable, Dict, List, Optional

import httpx

# Partie locale non quotée, hôte pointé, TLD alphabétique.
EMAIL_RE = re.compile(
    r"[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+(?:\.[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+)*"
    r"@(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63}"
)

# Sites qui préviennent la cible (reset de mot de passe, etc.).
LOUD_MODULES: Dict[str, List[str]] = {
    "user": [],
    "email": [
        "ravelry", "leetcode", "netflix", "made.porn", "flirtbate", "flirtic",
        "tutvused", "meetnfly", "date24", "svenvaher", "babestation", "flipkart",
        "ama", "buymeacoffee", "luarocks", "uniscore", "finch", "slowly",
        "heyjapan", "bnrlanguages", "bunpo", "hellochinese", "hanzii",
        "programminghub", "talkpal", "memrise", "duocards", "speakly", "linga",
        "dragongroot", "hoichoi", "fantasia", "couplejoy", "asafeer", "weverse",
        "cambly", "superlive", "medium", "cv.ee", "cv.lv", "cvkeskus",
        "cvonline.lt", "cvmarket.lv", "cvmarket.lt", "jobs.cz", "pulser",
        "hercul", "payhip", "jetpunk", "weawow", "talkme", "locanto",
    ],
}

EMAIL_DOMAIN_SCOPES: Dict[str, tuple[str, ...]] = {
    "global": ("gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "live.com",
               "yahoo.com", "icloud.com", "me.com", "proton.me", "protonmail.com",
               "pm.me", "aol.com", "gmx.com", "fastmail.com", "zoho.com",
               "tutanota.com", "tuta.com", "hey.com", "hushmail.com", "mailbox.org",
               "posteo.de", "startmail.com", "mailfence.com"),
    "france": ("orange.fr", "wanadoo.fr", "free.fr", "sfr.fr", "laposte.net", "bbox.fr"),
    "belgium": ("skynet.be", "proximus.be", "telenet.be", "voo.be"),
    "switzerland": ("bluewin.ch", "hispeed.ch", "sunrise.ch", "gmx.ch"),
    "canada": ("shaw.ca", "rogers.com", "sympatico.ca", "videotron.ca", "telus.net"),
    "uk": ("btinternet.com", "talktalk.net", "virginmedia.com", "sky.com", "hotmail.co.uk"),
    "germany": ("web.de", "gmx.de", "t-online.de", "freenet.de", "arcor.de"),
    "spain": ("telefonica.net", "movistar.es", "terra.es", "orange.es"),
    "italy": ("libero.it", "virgilio.it", "alice.it", "tin.it", "poste.it"),
    "portugal": ("sapo.pt", "iol.pt", "clix.pt"),
    "netherlands": ("ziggo.nl", "kpnmail.nl", "planet.nl", "xs4all.nl", "live.nl"),
    "poland": ("wp.pl", "onet.pl", "op.pl", "interia.pl", "o2.pl"),
    "usa": ("comcast.net", "verizon.net", "att.net", "cox.net", "charter.net"),
    "brazil": ("uol.com.br", "bol.com.br", "terra.com.br", "ig.com.br"),
    "japan": ("yahoo.co.jp", "docomo.ne.jp", "ezweb.ne.jp", "nifty.com"),
    "korea": ("naver.com", "daum.net", "hanmail.net", "nate.com"),
    "india": ("rediffmail.com", "indiatimes.com", "sify.com"),
    "australia": ("bigpond.com", "optusnet.com.au", "iinet.net.au", "tpg.com.au"),
}

CONFIG_PATH = Path(__file__).parent.parent / "config.json"


@dataclass(frozen=True)
class ScanConfig:
    allow_loud: bool = False
    no_nsfw: bool = False
    show_all: bool = False
    verbose: bool = False
    timeout: Optional[float] = None


_global_timeout: Optional[float] = None


def set_global_timeout(timeout: Optional[float]) -> None:
    global _global_timeout
    _global_timeout = timeout


def get_global_timeout() -> Optional[float]:
    return _global_timeout


def is_valid_email(email: str) -> bool:
    if not email or len(email) > 254:
        return False
    local, _, domain = email.rpartition("@")
    if len(local) > 64 or len(domain) > 253:
        return False
    return bool(EMAIL_RE.fullmatch(email))


def parse_email_domain_scopes(value: str) -> tuple[str, ...]:
    requested = tuple(s.strip().lower() for s in value.split(",") if s.strip())
    unknown = [s for s in requested if s != "all" and s not in EMAIL_DOMAIN_SCOPES]
    if unknown:
        raise ValueError(
            f"Scope inconnu '{unknown[0]}'. Valides : all, {', '.join(sorted(EMAIL_DOMAIN_SCOPES))}"
        )
    seen: set[str] = set()
    domains: list[str] = []
    for scope in requested:
        for name in (EMAIL_DOMAIN_SCOPES if scope == "all" else (scope,)):
            for domain in EMAIL_DOMAIN_SCOPES[name]:
                if domain not in seen:
                    seen.add(domain)
                    domains.append(domain)
    return tuple(domains)


def get_site_name(module: ModuleType) -> str:
    name = module.__name__.split(".")[-1].capitalize().replace("_", ".")
    return "X (Twitter)" if name == "X" else name


@functools.lru_cache(maxsize=None)
def load_modules(category_path: Path) -> List[ModuleType]:
    modules: List[ModuleType] = []
    for file in sorted(category_path.glob("*.py")):
        if file.name == "__init__.py":
            continue
        spec = importlib.util.spec_from_file_location(file.stem, str(file))
        if spec is None or spec.loader is None:
            continue
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        modules.append(module)
    return modules


@functools.lru_cache(maxsize=None)
def load_categories(is_email: bool = False, no_nsfw: bool = False) -> Dict[str, Path]:
    root = Path(__file__).resolve().parent.parent / ("email_scan" if is_email else "user_scan")
    categories: Dict[str, Path] = {}
    if not root.is_dir():
        return categories
    for subfolder in sorted(root.iterdir()):
        if subfolder.is_dir() and "__" not in subfolder.name:
            if no_nsfw and subfolder.name == "adult":
                continue
            categories[subfolder.name] = subfolder.resolve()
    return categories


def is_loud(name: str, is_email: bool = False) -> bool:
    return name.lower() in LOUD_MODULES["email" if is_email else "user"]


def get_scan_func(module: ModuleType) -> Optional[Callable[[str], Any]]:
    for attr in dir(module):
        if attr.startswith("validate_"):
            func = getattr(module, attr)
            if inspect.isfunction(func) or inspect.iscoroutinefunction(func):
                return func
    return None


def find_module(name: str, is_email: bool = False, no_nsfw: bool = False) -> List[ModuleType]:
    wanted = name.lower()
    return [
        module
        for path in load_categories(is_email, no_nsfw).values()
        for module in load_modules(path)
        if module.__name__.split(".")[-1].lower() == wanted
    ]


def find_category(module: ModuleType) -> str | None:
    path = getattr(module, "__file__", None)
    if not path:
        return None
    return Path(path).parent.name.capitalize()


async def _check_proxy(proxy: str, timeout: int) -> Optional[str]:
    try:
        async with httpx.AsyncClient(proxy=proxy, timeout=timeout) as client:
            response = await client.get("https://www.gstatic.com/generate_204")
            if response.status_code in (200, 204):
                return proxy
    except Exception:
        pass
    return None


def validate_proxies(proxy_list: List[str], timeout: int = 5, max_workers: int = 50) -> List[str]:
    """Garde les proxys capables de joindre gstatic en TLS complet."""

    async def runner() -> List[str]:
        sem = asyncio.Semaphore(max_workers)
        ok: List[str] = []

        async def worker(proxy: str):
            async with sem:
                if await _check_proxy(proxy, timeout):
                    ok.append(proxy)

        await asyncio.gather(*(worker(p) for p in proxy_list))
        return ok

    return asyncio.run(runner())


class ProxyManager:
    """Rotation de proxys, thread-safe."""

    def __init__(self, proxy_file: Optional[str] = None, proxies: Optional[list[str]] = None):
        self.proxies: list[str] = []
        self._index = 0
        self._lock = threading.Lock()
        if proxies is not None:
            self._from_lines(proxies)
        elif proxy_file is not None:
            self._from_file(proxy_file)
        else:
            raise ValueError("proxy_file ou proxies requis")
        if not self.proxies:
            raise ValueError("Aucun proxy valide")

    def _from_lines(self, lines) -> None:
        for line in lines:
            line = line.strip()
            if line and not line.startswith("#"):
                self.proxies.append(line if "://" in line else "http://" + line)

    def _from_file(self, proxy_file: str) -> None:
        try:
            with open(proxy_file, encoding="utf-8") as handle:
                self._from_lines(handle.readlines())
        except FileNotFoundError as exc:
            raise FileNotFoundError(f"Fichier de proxys introuvable : {proxy_file}") from exc

    def get_next_proxy(self) -> Optional[str]:
        if not self.proxies:
            return None
        with self._lock:
            proxy = self.proxies[self._index]
            self._index = (self._index + 1) % len(self.proxies)
            return proxy

    def get_random_proxy(self) -> Optional[str]:
        return random.choice(self.proxies) if self.proxies else None

    def count(self) -> int:
        return len(self.proxies)


_proxy_manager: Optional[ProxyManager] = None


def set_proxy_manager(proxy_file: Optional[str] = None, proxies: Optional[list[str]] = None) -> None:
    global _proxy_manager
    _proxy_manager = (
        ProxyManager(proxy_file=proxy_file, proxies=proxies)
        if (proxy_file or proxies is not None)
        else None
    )


def get_proxy() -> Optional[str]:
    return _proxy_manager.get_next_proxy() if _proxy_manager else None


def get_proxy_count() -> int:
    return _proxy_manager.count() if _proxy_manager else 0


USER_AGENTS = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/144.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/144.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/144.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:147.0) Gecko/20100101 Firefox/147.0",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 19_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/19.0 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (Linux; Android 15; Pixel 9 Pro) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/144.0.0.0 Mobile Safari/537.36",
)


def get_random_user_agent() -> str:
    return random.choice(USER_AGENTS)


def _config_path(path: str | Path | None = None) -> Path:
    if path:
        return Path(path)
    for var in ("PINKIWOSINT_CONFIG", "USER_PINKIWOSINT_CONFIG", "USER_SCANNER_CONFIG"):
        if os.environ.get(var):
            return Path(os.environ[var])
    return CONFIG_PATH


def load_config(path: str | Path | None = None) -> dict:
    cp = _config_path(path)
    if cp.exists():
        try:
            return json.loads(cp.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    default = {
        "auto_update_status": True,
        "auto_hudson_prompt": True,
        "auto_loud_single_module_prompt": True,
    }
    cp.parent.mkdir(parents=True, exist_ok=True)
    cp.write_text(json.dumps(default, indent=2), encoding="utf-8")
    return default


def save_config_value(key: str, value: Any, path: str | Path | None = None) -> None:
    cp = _config_path(path)
    content = load_config(path)
    content[key] = value
    cp.parent.mkdir(parents=True, exist_ok=True)
    cp.write_text(json.dumps(content, indent=2), encoding="utf-8")