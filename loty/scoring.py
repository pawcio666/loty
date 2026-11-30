"""Ocena, czy oferta jest okazją."""

from __future__ import annotations

from . import geo
from .config import load
from .models import Offer
from .storage import PriceHistory


def thresholds(km: int | None) -> tuple[float, float] | None:
    if km is None:
        return None
    for band in load()["okazje"]["progi_km"]:
        if km <= band["do_km"]:
            return band["dobra"], band["super"]
    return None


def score(offer: Offer, history: PriceHistory | None) -> Offer:
    """Uzupełnia offer.level ('', 'dobra', 'super') i offer.reasons."""
    cfg = load()["okazje"]
    offer.distance_km = offer.distance_km or geo.distance_km(offer.origin, offer.destination)
    per_dir = offer.price_per_direction
    levels = []

    t = thresholds(offer.distance_km)
    if t:
        good, great = t
        if per_dir <= great:
            levels.append("super")
            offer.reasons.append(f"≤ {great:.0f} zł/kierunek na {offer.distance_km} km")
        elif per_dir <= good:
            levels.append("dobra")
            offer.reasons.append(f"≤ {good:.0f} zł/kierunek na {offer.distance_km} km")

    if history is not None:
        med, n = history.median(offer.route_key)
        if med and n >= cfg["min_obserwacji"]:
            drop = 1 - offer.price / med
            if drop >= cfg["spadek_super"]:
                levels.append("super")
            elif drop >= cfg["spadek_dobra"]:
                levels.append("dobra")
            if drop >= cfg["spadek_dobra"]:
                offer.reasons.append(f"{drop:.0%} taniej niż zwykle ({med:.0f} zł)")
        prev_min = history.previous_min(offer.route_key)
        if prev_min and n >= cfg["min_obserwacji"] and offer.price < prev_min * 0.95:
            offer.reasons.append(f"najniższa cena od {n} dni (było min. {prev_min:.0f} zł)")
            if not levels:
                levels.append("dobra")

    offer.level = "super" if "super" in levels else ("dobra" if levels else "")
    return offer


def rank(offer: Offer) -> float:
    """Im mniejsza liczba, tym lepsza okazja (do sortowania)."""
    km = offer.distance_km or 1000
    bonus = {"super": 0.5, "dobra": 0.8}.get(offer.level, 1.0)
    return offer.price_per_direction / max(km, 300) * bonus
