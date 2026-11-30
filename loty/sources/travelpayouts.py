"""Travelpayouts / Aviasales Data API – darmowe po rejestracji (sekret TRAVELPAYOUTS_TOKEN).

Ceny z cache (wyszukiwania użytkowników Aviasales z ostatnich ~48h). Świetne do
wykrywania okazji "dokądkolwiek", także linii innych niż Ryanair.
"""

from __future__ import annotations

from ..config import secret
from ..http import get_json
from ..models import Offer

API = "https://api.travelpayouts.com/aviasales/v3/prices_for_dates"


def available() -> bool:
    return bool(secret("TRAVELPAYOUTS_TOKEN"))


def cheapest_from(origin: str, month: str, one_way: bool = True, currency="PLN") -> list[Offer]:
    data = get_json(
        API,
        params={
            "origin": origin,
            "departure_at": month,
            "one_way": "true" if one_way else "false",
            "currency": currency.lower(),
            "sorting": "price",
            "limit": "200",
            "direct": "false",
        },
        headers={"X-Access-Token": secret("TRAVELPAYOUTS_TOKEN") or ""},
    )
    offers = []
    for r in data.get("data", []):
        link = r.get("link", "")
        offers.append(Offer(
            source="travelpayouts",
            origin=r["origin_airport"] if r.get("origin_airport") else r["origin"],
            destination=r["destination_airport"] if r.get("destination_airport") else r["destination"],
            price=float(r["price"]),
            depart=(r.get("departure_at") or "")[:16],
            return_date=(r.get("return_at") or "")[:16] or None,
            currency=currency,
            stops=int(r.get("transfers") or 0),
            airlines=[r["airline"]] if r.get("airline") else [],
            url=f"https://www.aviasales.com{link}" if link.startswith("/") else link,
            note="cena z cache Aviasales – sprawdź aktualność",
        ))
    return offers
