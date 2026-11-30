"""Baza lotnisk (nazwy, kraje, współrzędne) do liczenia odległości.

Źródło: OurAirports (domena publiczna). Pobierana raz i zapisywana w data/airports.json.
"""

import csv
import io
import json
import math
from functools import lru_cache

from . import DATA
from .http import get

OURAIRPORTS_CSV = "https://davidmegginson.github.io/ourairports-data/airports.csv"
CACHE = DATA / "airports.json"

PL_NAMES = {
    "WAW": "Warszawa Chopin", "WMI": "Warszawa Modlin", "KRK": "Kraków", "KTW": "Katowice",
    "GDN": "Gdańsk", "WRO": "Wrocław", "POZ": "Poznań", "RZE": "Rzeszów", "LUZ": "Lublin",
    "SZZ": "Szczecin", "BZG": "Bydgoszcz", "LCJ": "Łódź", "SZY": "Olsztyn-Mazury",
    "RDO": "Radom", "IEG": "Zielona Góra",
}


def _build_cache() -> dict:
    text = get(OURAIRPORTS_CSV, retries=2).text
    out = {}
    for row in csv.DictReader(io.StringIO(text)):
        code = (row.get("iata_code") or "").strip()
        if len(code) != 3 or row["type"] not in ("large_airport", "medium_airport", "small_airport"):
            continue
        if row["type"] == "small_airport" and row.get("scheduled_service") != "yes":
            continue
        out[code] = [
            row["municipality"] or row["name"],
            row["iso_country"],
            round(float(row["latitude_deg"]), 3),
            round(float(row["longitude_deg"]), 3),
        ]
    DATA.mkdir(exist_ok=True)
    CACHE.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return out


@lru_cache
def airports() -> dict:
    if CACHE.exists():
        return json.loads(CACHE.read_text(encoding="utf-8"))
    try:
        return _build_cache()
    except Exception as e:  # brak sieci – działamy bez odległości
        print(f"[geo] nie udało się pobrać bazy lotnisk: {e}")
        return {}


def city(code: str) -> str:
    if code in PL_NAMES:
        return PL_NAMES[code]
    a = airports().get(code)
    return a[0] if a else code


def country(code: str) -> str:
    a = airports().get(code)
    return a[1] if a else ""


def distance_km(a: str, b: str) -> int | None:
    db = airports()
    if a not in db or b not in db:
        return None
    lat1, lon1 = map(math.radians, db[a][2:4])
    lat2, lon2 = map(math.radians, db[b][2:4])
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return int(2 * 6371 * math.asin(math.sqrt(h)))
