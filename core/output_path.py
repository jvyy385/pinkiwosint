"""Chemins d'export confinés au répertoire choisi par l'appelant."""

import re
import unicodedata
from pathlib import Path

_UNSAFE = re.compile(r"[^A-Za-z0-9._-]+")


def slug_target(target: str, limit: int = 48) -> str:
    text = unicodedata.normalize("NFKC", str(target))
    text = text.replace("/", "_").replace("\\", "_")
    text = _UNSAFE.sub("_", text).strip("._")
    while ".." in text:
        text = text.replace("..", "_")
    text = text.strip("._")
    return text[:limit] or "target"


def export_path_for_target(
    *, requested: str | None, target: str, index: int, multiple: bool, default_ext: str
) -> Path:
    if requested and not multiple:
        return Path(requested)

    if requested:
        req = Path(requested)
        root, stem, ext = req.parent, req.stem or "report", req.suffix or f".{default_ext}"
        filename = f"{stem}_{index:03d}_{slug_target(target)}{ext}"
    else:
        root = Path.cwd()
        slug = slug_target(target)
        filename = (
            f"report_{index:03d}_{slug}.{default_ext}"
            if multiple
            else f"{slug}_report.{default_ext}"
        )

    if filename != Path(filename).name or filename in {".", ".."}:
        raise ValueError(f"Chemin d'export refusé : {filename!r}")

    base = root.resolve()
    candidate = (base / filename).resolve()
    try:
        candidate.relative_to(base)
    except ValueError as exc:
        raise ValueError(f"Export hors de {base} refusé") from exc
    return candidate