import httpx

from pinkiwosint.core.helpers import load_config
from pinkiwosint.core.version import load_local_version

PYPI_URL = "https://pypi.org/pypi/pinkiwosint/json"


def check_for_updates() -> None:
    if not load_config().get("auto_update_status", True):
        return
    local, _ = load_local_version()
    try:
        remote = httpx.get(PYPI_URL, timeout=4).json()["info"]["version"]
    except Exception:
        return
    if remote != local:
        print(f"\n[!] Nouvelle version disponible : {remote} (locale : {local}) — lance `pinkiwosint -U`")