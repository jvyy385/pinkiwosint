#!/usr/bin/env python3
"""Porte les modules de scan depuis kaifcodec/user-scanner (MIT) vers pinkiwosint.

Lance-le une seule fois, depuis la racine du dépôt :

    python tools/port_upstream.py

Il télécharge user_scan/, email_scan/, mcp/ et les modules de cœur optionnels,
réécrit `user_scanner` -> `pinkiwosint` et dépose le résultat dans le package.
Les fichiers de cœur déjà écrits à la main ne sont jamais écrasés.
"""

from __future__ import annotations

import json
import re
import sys
import urllib.request
from pathlib import Path

REPO = "kaifcodec/user-scanner"
BRANCH = "main"
API_TREE = f"https://api.github.com/repos/{REPO}/git/trees/{BRANCH}?recursive=1"
RAW = f"https://raw.githubusercontent.com/{REPO}/{BRANCH}/"

# Cœur optionnel : uniquement ces fichiers sont repris dans core/.
CORE_EXTRAS = {
    "user_scanner/core/cross_scan.py",
    "user_scanner/core/pivots.py",
    "user_scanner/core/confidence.py",
    "user_scanner/core/hudson.py",
    "user_scanner/core/pdf_generator.py",
}

# Ne jamais écraser le cœur réécrit à la main.
CORE_PROTECTED = {
    "helpers", "result", "engine", "orchestrator", "formatter", "terminal",
    "limits", "patterns", "output_path", "version", "loud_prompt",
    "impersonate", "email_orchestrator",
}

PREFIXES = ("user_scanner/user_scan/", "user_scanner/email_scan/", "user_scanner/mcp/")


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "pinkiwosint-porter"})
    with urllib.request.urlopen(req, timeout=45) as resp:
        return resp.read()


def wanted(path: str) -> bool:
    if not path.endswith(".py"):
        return False
    if path in CORE_EXTRAS:
        return True
    return path.startswith(PREFIXES)


def rewrite(text: str) -> str:
    text = text.replace("user_scanner", "pinkiwosint")
    text = text.replace("USER_SCANNER_", "PINKIWOSINT_")
    return text


def target_path(repo_path: str) -> Path:
    return Path(repo_path.replace("user_scanner/", "pinkiwosint/", 1))


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    print(f"[*] Arbre distant : {REPO}@{BRANCH}")
    try:
        tree = json.loads(get(API_TREE))
    except Exception as exc:
        print(f"[x] Impossible de lire l'arbre : {exc}")
        return 1

    paths = [n["path"] for n in tree.get("tree", []) if n["type"] == "blob" and wanted(n["path"])]
    if not paths:
        print("[x] Aucun module trouvé (limite de l'API GitHub atteinte ?)")
        return 1

    print(f"[*] {len(paths)} fichiers à porter")

    written = skipped = failed = 0
    for repo_path in paths:
        dest = root / target_path(repo_path)
        if (
            dest.parent.name == "core"
            and dest.stem in CORE_PROTECTED
            and dest.exists()
        ):
            skipped += 1
            continue
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(rewrite(get(RAW + repo_path).decode("utf-8")), encoding="utf-8")
            written += 1
        except Exception as exc:
            print(f"  [!] {repo_path} : {exc}")
            failed += 1

    # __init__.py pour chaque dossier du package.
    for folder in (root / "pinkiwosint").rglob("*"):
        if folder.is_dir() and "__pycache__" not in folder.parts:
            init = folder / "__init__.py"
            if not init.exists():
                init.write_text("", encoding="utf-8")

    print(f"\n[+] {written} fichiers portés, {skipped} protégés, {failed} en échec")
    return 0 if failed == 0 else 2


if __name__ == "__main__":
    sys.exit(main())