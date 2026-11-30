"""Wyszukiwanie na żądanie: konkretne daty, elastyczne terminy, przesiadki."""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from . import geo, scoring
from .config import load
from .models import Offer
from .sources import google, ryanair, travelpayouts
from .storage import now_iso
from .transfers import via_hubs

# Kolejność lotnisk przy ograniczonej liczbie zapytań do Google
MAIN_PL = ["WAW", "KRK", "KTW", "GDN", "WRO", "POZ", "WMI", "RZE"]
MAX_GOOGLE_QUERIES = 14


def _origins(z: str) -> list[str]:
    z = z.strip().upper()
    if z in ("PL", "POLSKA", "*", ""):
        return list(load()["lotniska_pl"])
    codes = [c.strip() for c in z.replace(";", ",").split(",") if c.strip()]
    bad = [c for c in codes if not re.fullmatch(r"[A-Z]{3}", c)]
    if bad or not codes:
        raise ValueError(f"Niepoprawny kod lotniska: {', '.join(bad) or z!r} (użyj 3 liter, np. BCN)")
    return codes[:10]


def _dates(day: str, flex: int) -> list[str]:
    d = date.fromisoformat(day)
    return [(d + timedelta(days=i)).isoformat() for i in range(-flex, flex + 1) if d + timedelta(days=i) >= date.today()]


def run(z: str, do: str, data: str, powrot: str | None = None, elastycznie: int = 0,
        przesiadki: bool = True, max_przesiadek: int | None = None) -> dict:
    origins = _origins(z)
    dests = _origins(do)
    elastycznie = max(0, min(int(elastycznie), 7))
    days = _dates(data, elastycznie)
    if powrot and powrot < data:
        raise ValueError("Data powrotu jest wcześniejsza niż wylotu")
    stay = (date.fromisoformat(powrot) - date.fromisoformat(data)).days if powrot else None
    errors: list[str] = []
    offers: list[Offer] = []

    # 1) Ryanair – ceny dzień po dniu (tanio, pokrywa wszystkie lotniska)
    def ryanair_route(o: str, d: str) -> list[Offer]:
        out = []
        try:
            if d not in ryanair.routes_from(o):
                return out
            months = {x[:7] for x in days}
            fares = {f["day"]: f for m in months for f in ryanair.per_day(o, d, m)}
            back = {}
            if stay is not None:
                back_days = {(date.fromisoformat(x) + timedelta(days=stay)).isoformat() for x in days}
                back = {f["day"]: f for m in {b[:7] for b in back_days} for f in ryanair.per_day(d, o, m)}
            for day in days:
                f = fares.get(day)
                if not f:
                    continue
                if stay is not None:
                    bday = (date.fromisoformat(day) + timedelta(days=stay)).isoformat()
                    b = back.get(bday)
                    if not b:
                        continue
                    out.append(Offer(source="ryanair", origin=o, destination=d, price=round(f["price"] + b["price"], 2),
                                     depart=f["depart"], return_date=b["depart"], airlines=["Ryanair"],
                                     url=ryanair.booking_url(o, d, day, bday)))
                else:
                    out.append(Offer(source="ryanair", origin=o, destination=d, price=f["price"], depart=f["depart"],
                                     airlines=["Ryanair"], url=ryanair.booking_url(o, d, day)))
        except Exception as e:
            errors.append(f"Ryanair {o}→{d}: {e}")
        return out

    pairs = [(o, d) for o in origins for d in dests if o != d]
    with ThreadPoolExecutor(max_workers=6) as ex:
        for res in ex.map(lambda p: ryanair_route(*p), pairs):
            offers.extend(res)

    # 2) Google Flights – wszystkie linie, także z przesiadkami
    google_origins = [o for o in MAIN_PL if o in origins] + [o for o in origins if o not in MAIN_PL]
    queries = [(o, d, day) for day in days for o in google_origins for d in dests if o != d]
    if len(queries) > MAX_GOOGLE_QUERIES:
        errors.append(f"Google: sprawdzono {MAX_GOOGLE_QUERIES} z {len(queries)} kombinacji (limit) – "
                      f"zawęź lotniska lub daty, by sprawdzić wszystkie")
    for o, d, day in queries[:MAX_GOOGLE_QUERIES]:
        ret = (date.fromisoformat(day) + timedelta(days=stay)).isoformat() if stay is not None else None
        try:
            offers.extend(google.search(o, d, day, ret, max_stops=max_przesiadek)[:15])
        except Exception as e:
            errors.append(f"Google {o}→{d} {day}: {e}")

    # 3) Własne przesiadki przez huby (tylko w jedną stronę)
    if przesiadki and stay is None:
        hub_pairs = [(o, d, day) for o in origins for d in dests for day in days if o != d][:30]
        with ThreadPoolExecutor(max_workers=4) as ex:
            for res in ex.map(lambda p: via_hubs(*p, errors=errors), hub_pairs):
                offers.extend(res[:5])

    if max_przesiadek is not None:
        offers = [o for o in offers if o.stops <= max_przesiadek]

    # porządki: nazwy, ocena, sortowanie, deduplikacja
    seen, unique = set(), []
    for o in sorted(offers, key=lambda o: o.price):
        # ten sam lot z dwóch źródeł (np. Ryanair i Google) – zostaje tańszy
        sig = (o.origin, o.destination, o.depart, (o.return_date or "")[:10], o.stops,
               tuple(leg.destination for leg in o.legs[:-1]))
        if sig in seen:
            continue
        seen.add(sig)
        o.dest_name = o.dest_name or geo.city(o.destination)
        scoring.score(o, None)
        unique.append(o)

    return {
        "mode": "route",
        "query": {"z": z, "do": do, "data": data, "powrot": powrot, "elastycznie": elastycznie,
                  "przesiadki": przesiadki, "max_przesiadek": max_przesiadek},
        "created": now_iso(),
        "count": len(unique),
        "results": [o.to_dict() for o in unique[:150]],
        "errors": errors[:30],
    }


# ---------------------------------------------------------------- DOKĄDKOLWIEK

def parse_stay(pobyt: str | None) -> tuple[int, int] | None:
    """'3-7' -> (3, 7); '' / None -> lot w jedną stronę."""
    if not pobyt or not str(pobyt).strip():
        return None
    m = re.fullmatch(r"\s*(\d{1,2})\s*(?:-\s*(\d{1,2}))?\s*", str(pobyt))
    if not m:
        raise ValueError("Długość pobytu podaj jako liczbę dni, np. 3-7")
    a = int(m.group(1))
    b = int(m.group(2) or a)
    if not (1 <= a <= b <= 30):
        raise ValueError("Pobyt musi mieścić się w 1-30 dni")
    return a, b


def anywhere(z: str, od: str, do: str, pobyt: str | None = None, max_cena: float | None = None,
             z_polski_tez: bool = False) -> dict:
    """Najtańsze kierunki z wybranych lotnisk w przedziale dat – miejsce dopasowane do ceny."""
    origins = _origins(z)
    d1, d2 = date.fromisoformat(od), date.fromisoformat(do)
    d1 = max(d1, date.today() + timedelta(days=1))
    if d2 < d1:
        raise ValueError("Koniec zakresu dat jest wcześniejszy niż początek")
    if (d2 - d1).days > 185:
        raise ValueError("Zakres dat może mieć maksymalnie 6 miesięcy")
    stay = parse_stay(pobyt)
    errors: list[str] = []

    # Ryanair przyjmuje zakresy dat; dzielimy na okna do 31 dni
    windows, cur = [], d1
    while cur <= d2:
        end = min(cur + timedelta(days=30), d2)
        windows.append((cur.isoformat(), end.isoformat()))
        cur = end + timedelta(days=1)

    def run(job):
        origin, a, b = job
        try:
            if stay:
                return ryanair.cheapest_round_trip(origin, a, b, stay[0], stay[1])
            return ryanair.cheapest_one_way(origin, a, b)
        except Exception as e:
            if "404" not in str(e):
                errors.append(f"Ryanair {origin}: {e}")
            return []

    offers: list[Offer] = []
    with ThreadPoolExecutor(max_workers=4) as ex:
        for res in ex.map(run, [(o, a, b) for o in origins for a, b in windows]):
            offers.extend(res)

    # Aviasales (inne linie, m.in. Wizz Air) – jeśli jest token
    if travelpayouts.available():
        months = sorted({(d1 + timedelta(days=i)).strftime("%Y-%m") for i in range((d2 - d1).days + 1)})
        for origin in [o for o in MAIN_PL if o in origins]:
            for month in months:
                try:
                    for o in travelpayouts.cheapest_from(origin, month, one_way=stay is None):
                        if not (od <= o.depart[:10] <= do):
                            continue
                        if stay and o.return_date:
                            n = (date.fromisoformat(o.return_date[:10]) - date.fromisoformat(o.depart[:10])).days
                            if not (stay[0] <= n <= stay[1]):
                                continue
                        offers.append(o)
                except Exception as e:
                    errors.append(f"Aviasales {origin} {month}: {e}")

    pl = set(load()["lotniska_pl"])
    best: dict[str, Offer] = {}
    alternatives: dict[str, set[str]] = {}
    for o in offers:
        if not z_polski_tez and o.destination in pl:
            continue  # loty krajowe pomijamy – chodzi o wyjazd
        alternatives.setdefault(o.destination, set()).add(o.origin)
        if o.destination not in best or o.price < best[o.destination].price:
            best[o.destination] = o

    results = []
    for dest, o in best.items():
        if max_cena and o.price > max_cena:
            continue
        o.dest_name = o.dest_name or geo.city(dest)
        scoring.score(o, None)
        others = sorted(alternatives[dest] - {o.origin})
        if others:
            o.reasons.append("też z: " + ", ".join(others[:6]))
        results.append(o)
    results.sort(key=lambda o: o.price)

    return {
        "mode": "anywhere",
        "query": {"z": z, "od": od, "do": do, "pobyt": pobyt or "", "max_cena": max_cena},
        "created": now_iso(),
        "count": len(results),
        "results": [o.to_dict() for o in results[:200]],
        "errors": errors[:30],
    }
