"""Exécution des scans : concurrence, progression et helpers HTTP."""

import asyncio
import inspect
import concurrent.futures
import threading
from pathlib import Path
from types import ModuleType
from typing import Callable, Dict, List, Optional, Set, Union

import httpx
from colorama import Fore, Style
from rich.progress import BarColumn, MofNCompleteColumn, Progress, SpinnerColumn, TextColumn

from pinkiwosint.core import limits
from pinkiwosint.core.helpers import (
    ScanConfig,
    find_category,
    get_global_timeout,
    get_proxy,
    get_scan_func,
    get_site_name,
    is_loud,
    load_categories,
    load_modules,
)
from pinkiwosint.core.result import Result
from pinkiwosint.core.terminal import scanning_description

MAX_CONCURRENT_REQUESTS = 60
_executor = concurrent.futures.ThreadPoolExecutor(max_workers=max(MAX_CONCURRENT_REQUESTS * 2, 250))


def set_concurrency(value: int) -> None:
    global MAX_CONCURRENT_REQUESTS, _executor
    value = limits.check_concurrency(value)
    MAX_CONCURRENT_REQUESTS = value
    _executor = concurrent.futures.ThreadPoolExecutor(max_workers=max(value * 2, 250))


async def _worker(module, target, sem, configs, is_email, on_start=None, cat_override=None) -> Result:
    async with sem:
        site = get_site_name(module)
        if on_start:
            on_start(site)
        func = get_scan_func(module)
        meta = {
            "site_name": site.capitalize(),
            "username": target,
            "category": cat_override or find_category(module) or "Unknown",
            "is_email": is_email,
        }
        if not func:
            return Result.error(f"{site} n'expose aucune fonction validate_", **meta)
        if not configs.allow_loud and is_loud(site, is_email):
            return Result.skipped().update(**meta)

        budget = (get_global_timeout() or 15.0) + 10.0
        try:
            if inspect.iscoroutinefunction(func):
                result = await asyncio.wait_for(func(target), timeout=budget)
            else:
                loop = asyncio.get_running_loop()
                result = await asyncio.wait_for(
                    loop.run_in_executor(_executor, func, target), timeout=budget
                )
        except asyncio.TimeoutError:
            result = Result.error(f"Module interrompu après {budget}s")
        except Exception as exc:
            result = Result.error(exc)
        return result.update(**meta)


async def _batch(modules, target, configs, is_email, printed_cats=None, cat_override=None, sem=None):
    if not modules:
        return []
    sem = sem or asyncio.Semaphore(MAX_CONCURRENT_REQUESTS)
    printed_cats = printed_cats if printed_cats is not None else set()

    grouped: Dict[str, List[ModuleType]] = {}
    for module in modules:
        grouped.setdefault((cat_override or find_category(module) or "Unknown").capitalize(), []).append(module)

    results: List[Result] = []
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        MofNCompleteColumn(),
        TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
        transient=True,
    ) as progress:
        task = progress.add_task(scanning_description(target), total=len(modules))
        pending = []
        for cat, cat_modules in grouped.items():
            tasks = []
            for module in cat_modules:
                job = asyncio.create_task(
                    _worker(module, target, sem, configs, is_email,
                            on_start=lambda s: progress.update(task, description=scanning_description(target, s)),
                            cat_override=cat)
                )
                job.add_done_callback(lambda _: progress.advance(task))
                tasks.append(job)
            pending.append((cat, tasks))

        for cat, tasks in pending:
            if configs.show_all and cat not in printed_cats:
                print(f"\n{Fore.MAGENTA}== {cat.upper()} =={Style.RESET_ALL}")
                printed_cats.add(cat)
            for coro in asyncio.as_completed(tasks):
                result = await coro
                if result.is_visible(configs):
                    label = result.category or cat
                    if label not in printed_cats:
                        print(f"\n{Fore.MAGENTA}== {label.upper()} =={Style.RESET_ALL}")
                        printed_cats.add(label)
                result.show(configs)
                results.append(result)
    return results


def _run(modules, target, configs, is_email, cat_override=None, printed=None) -> List[Result]:
    return asyncio.run(_batch(modules, target, configs, is_email, printed or set(), cat_override))


def run_user_module(module: Union[ModuleType, List[ModuleType]], username: str, configs: ScanConfig):
    return _run([module] if isinstance(module, ModuleType) else list(module), username, configs, False)


def run_user_category(category_path: Path, username: str, configs: ScanConfig):
    name = category_path.stem.capitalize()
    printed = {name} if configs.show_all else set()
    if configs.show_all:
        print(f"\n{Fore.MAGENTA}== {name.upper()} =={Style.RESET_ALL}")
    return _run(load_modules(category_path), username, configs, False, name, printed)


def run_user_full(username: str, configs: ScanConfig):
    printed: Set[str] = set()
    results: List[Result] = []
    sem = asyncio.Semaphore(MAX_CONCURRENT_REQUESTS)
    pairs = [(c.capitalize(), load_modules(p)) for c, p in load_categories(no_nsfw=configs.no_nsfw).items()]
    for cat, modules in pairs:
        results.extend(asyncio.run(_batch(modules, username, configs, False, printed, cat, sem)))
    return results


# --- HTTP partagé par les validateurs -------------------------------------

_clients: Dict[tuple, httpx.Client] = {}
_client_lock = threading.Lock()


def get_client(use_http2: bool, proxy: Optional[str], verify: bool = True) -> httpx.Client:
    key = (use_http2, proxy, verify)
    with _client_lock:
        if key not in _clients:
            _clients[key] = httpx.Client(http2=use_http2, proxy=proxy, verify=verify)
    return _clients[key]


def make_request(url: str, **kwargs) -> httpx.Response:
    """GET (ou autre) avec en-têtes de navigateur et timeout global."""
    kwargs.setdefault("headers", {
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Encoding": "gzip, deflate",
        "Accept-Language": "en-US,en;q=0.9",
        "sec-fetch-dest": "document",
    })
    kwargs.pop("show_url", None)

    timeout = get_global_timeout()
    if timeout is not None:
        kwargs["timeout"] = timeout
    else:
        kwargs.setdefault("timeout", 5.0)

    proxy = kwargs.pop("proxy", None) or get_proxy()
    method = kwargs.pop("method", "GET")
    http2 = kwargs.pop("http2", False)
    verify = kwargs.pop("verify", True)
    return get_client(http2, proxy, verify).request(method.upper(), url, **kwargs)


def generic_validate(url: str, func: Callable[[httpx.Response], Result], **kwargs) -> Result:
    display_url = kwargs.get("show_url")
    try:
        return func(make_request(url, **kwargs)).update(url=display_url)
    except Exception as exc:
        return Result.error(exc, url=display_url)


def status_validate(url: str, available, taken, **kwargs) -> Result:
    def inner(response: httpx.Response) -> Result:
        code = response.status_code

        def hit(value):
            return code in value if isinstance(value, list) else code == value

        if hit(available) and hit(taken):
            return Result.error("Correspondance de statut ambiguë.")
        if hit(available):
            return Result.available()
        if hit(taken):
            return Result.taken()
        return Result.error(f"[{code}] Statut inattendu.")

    return generic_validate(url, inner, **kwargs)