import os
from functools import lru_cache

import yaml

from . import ROOT


@lru_cache
def load() -> dict:
    path = os.environ.get("LOTY_CONFIG", ROOT / "config.yaml")
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def secret(name: str) -> str | None:
    """Sekrety tylko ze zmiennych środowiskowych (GitHub Secrets / plik .env)."""
    value = os.environ.get(name, "").strip()
    return value or None


def load_dotenv() -> None:
    """Minimalny loader pliku .env do uruchamiania lokalnie."""
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
