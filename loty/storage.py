"""Proste pliki JSON jako baza danych (łatwo commitować w GitHub Actions)."""

import json
import statistics
from datetime import date, datetime, timedelta

from . import DATA, DOCS_DATA


def read(name: str, default, folder=DATA):
    path = folder / name
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return default


def write(name: str, data, folder=DATA, compact=False) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    if compact:
        text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    else:
        text = json.dumps(data, ensure_ascii=False, indent=1)
    path.write_text(text, encoding="utf-8")


def write_public(name: str, data) -> None:
    write(name, data, folder=DOCS_DATA)


class PriceHistory:
    """Dzienne minimum ceny dla każdej trasy: {klucz: {"RRMMDD": cena}}."""

    KEEP_DAYS = 45

    def __init__(self):
        self.data: dict[str, dict[str, float]] = read("history.json", {})
        self.today = date.today().strftime("%y%m%d")
        # stan sprzed dzisiejszego skanu – żeby dzisiejsze ceny nie zaniżały mediany
        self._baseline = {k: [p for d, p in v.items() if d != self.today] for k, v in self.data.items()}

    def add(self, key: str, price: float) -> None:
        day = self.data.setdefault(key, {})
        if self.today not in day or price < day[self.today]:
            day[self.today] = round(price)

    def median(self, key: str) -> tuple[float | None, int]:
        prices = self._baseline.get(key, [])
        if not prices:
            return None, 0
        return statistics.median(prices), len(prices)

    def previous_min(self, key: str) -> float | None:
        prices = self._baseline.get(key, [])
        return min(prices) if prices else None

    def save(self) -> None:
        cutoff = (date.today() - timedelta(days=self.KEEP_DAYS)).strftime("%y%m%d")
        pruned = {}
        for key, days in self.data.items():
            kept = {d: p for d, p in days.items() if d >= cutoff}
            if kept:
                pruned[key] = dict(sorted(kept.items()))
        write("history.json", pruned, compact=True)


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")
