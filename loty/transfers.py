"""Własne przesiadki: łączenie dwóch tanich biletów przez lotnisko-hub (jak Kiwi).

UWAGA: to osobne bilety – przy opóźnieniu pierwszego lotu przewoźnik nie
gwarantuje przesiadki. Dlatego domyślnie zostawiamy min. 3 h zapasu.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from .config import load
from .models import Leg, Offer
from .sources import ryanair


def _months(day: str, extra_days: int) -> set[str]:
    d = datetime.fromisoformat(day)
    return {d.strftime("%Y-%m"), (d + timedelta(days=extra_days)).strftime("%Y-%m")}


def via_hubs(origin: str, dest: str, day: str, errors: list[str] | None = None) -> list[Offer]:
    cfg = load()["przesiadki"]
    min_h, max_h = cfg["min_przesiadka_h"], cfg["max_przesiadka_h"]
    try:
        from_origin = ryanair.routes_from(origin)
    except Exception as e:
        if errors is not None:
            errors.append(f"przesiadki {origin}: {e}")
        return []

    results: list[Offer] = []
    for hub in cfg["huby"]:
        if hub in (origin, dest) or hub not in from_origin:
            continue
        try:
            if dest not in ryanair.routes_from(hub):
                continue
            first = [f for m in _months(day, 0) for f in ryanair.per_day(origin, hub, m) if f["day"] == day]
            if not first:
                continue
            leg1 = first[0]
            arrive1 = datetime.fromisoformat(leg1["arrive"])
            seconds = []
            for m in _months(day, 1):
                seconds.extend(ryanair.per_day(hub, dest, m))
        except Exception as e:
            if errors is not None:
                errors.append(f"przesiadki przez {hub}: {e}")
            continue
        for leg2 in seconds:
            if not leg2["depart"]:
                continue
            gap = (datetime.fromisoformat(leg2["depart"]) - arrive1).total_seconds() / 3600
            if min_h <= gap <= max_h:
                total = leg1["price"] + leg2["price"]
                overnight = leg2["depart"][:10] != leg1["arrive"][:10]
                results.append(Offer(
                    source="przesiadka",
                    origin=origin,
                    destination=dest,
                    price=round(total, 2),
                    depart=leg1["depart"],
                    stops=1,
                    airlines=["Ryanair"],
                    legs=[
                        Leg(origin, hub, leg1["depart"], leg1["arrive"], "Ryanair"),
                        Leg(hub, dest, leg2["depart"], leg2["arrive"], "Ryanair"),
                    ],
                    url=ryanair.booking_url(origin, hub, leg1["depart"]),
                    note=(f"2 osobne bilety: {origin}→{hub} {leg1['price']:.0f} zł + "
                          f"{hub}→{dest} {leg2['price']:.0f} zł, przesiadka {gap:.0f} h"
                          + (" (nocna – nocleg lub noc na lotnisku)" if overnight else "")),
                ))
    return sorted(results, key=lambda o: o.price)
