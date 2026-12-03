"""API bibliothèque : un Result par module, sans sortie console."""

import asyncio
import concurrent.futures
import inspect
from types import ModuleType
from typing import List

from pinkiwosint.core.helpers import (
    ScanConfig,
    find_category,
    get_scan_func,
    get_site_name,
    is_loud,
    load_categories,
    load_modules,
)
from pinkiwosint.core.result import Result

_executor = concurrent.futures.ThreadPoolExecutor(max_workers=60)


def _categories(is_email: bool, configs: ScanConfig):
    return load_categories(is_email=is_email, no_nsfw=configs.no_nsfw)


async def check(module: ModuleType, target: str, configs: ScanConfig | None = None) -> Result:
    configs = configs or ScanConfig()
    is_email = "email_scan" in getattr(module, "__file__", "")
    site = get_site_name(module)
    category = find_category(module) or ("Email" if is_email else "Username")
    meta = {"site_name": site, "username": target, "category": category, "is_email": is_email}

    if (configs.no_nsfw and category.lower() == "adult") or (
        not configs.allow_loud and is_loud(site, is_email)
    ):
        return Result.skipped().update(**meta)

    func = getattr(module, f"validate_{module.__name__.split('.')[-1]}", None) or get_scan_func(module)
    if not func:
        return Result.error("Fonction validate_ absente").update(**meta)

    try:
        if inspect.iscoroutinefunction(func):
            result = await func(target)
        else:
            result = await asyncio.get_running_loop().run_in_executor(_executor, func, target)
    except Exception as exc:
        result = Result.error(exc)
    return result.update(**meta)


async def check_category(category_name: str, target: str, is_email: bool = True,
                         configs: ScanConfig | None = None) -> List[Result]:
    categories = _categories(is_email, configs or ScanConfig())
    path = next((p for n, p in categories.items() if n.lower() == category_name.lower()), None)
    if not path:
        raise ValueError(f"Catégorie '{category_name}' inconnue")
    return list(await asyncio.gather(*(check(m, target, configs) for m in load_modules(path))))


async def check_all(target: str, is_email: bool = True, configs: ScanConfig | None = None) -> List[Result]:
    results: List[Result] = []
    for name in _categories(is_email, configs or ScanConfig()):
        results.extend(await check_category(name, target, is_email, configs))
    return results