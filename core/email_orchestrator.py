"""Variante e-mail de l'orchestrateur."""

import asyncio
from pathlib import Path
from typing import List, Union

from pinkiwosint.core.helpers import ScanConfig, load_categories, load_modules
from pinkiwosint.core.orchestrator import _batch, set_concurrency
from pinkiwosint.core.result import Result


def set_email_concurrency(value: int) -> None:
    set_concurrency(value)


def _run(modules, target, configs, cat_override=None, printed=None) -> List[Result]:
    return asyncio.run(_batch(modules, target, configs, True, printed or set(), cat_override))


def run_email_module_batch(module: Union[object, List[object]], email: str, configs: ScanConfig):
    return _run([module] if not isinstance(module, list) else module, email, configs)


def run_email_category_batch(category_path: Path, email: str, configs: ScanConfig):
    name = category_path.stem.capitalize()
    printed = {name} if configs.show_all else set()
    if configs.show_all:
        print(f"\n== {name.upper()} ==")
    return _run(load_modules(category_path), email, configs, name, printed)


def run_email_full_batch(email: str, configs: ScanConfig):
    results: List[Result] = []
    printed: set = set()
    sem = asyncio.Semaphore(25)
    for cat, path in load_categories(is_email=True, no_nsfw=configs.no_nsfw).items():
        results.extend(asyncio.run(_batch(load_modules(path), email, configs, True, printed, cat.capitalize(), sem)))
    return results