import json
from pathlib import Path

VERSION_FILE = Path(__file__).parent.parent / "version.json"


def load_local_version() -> tuple[str, str]:
    try:
        data = json.loads(VERSION_FILE.read_text(encoding="utf-8"))
        return data.get("version", "n/a"), data.get("version_type", "local")
    except FileNotFoundError:
        return "n/a", "file_missing"
    except json.JSONDecodeError:
        return "n/a", "json_error"
    except Exception:
        return "n/a", "error"