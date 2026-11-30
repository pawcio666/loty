"""Ryanair – publiczne (nieoficjalne) endpointy, z których korzysta ich strona."""

from __future__ import annotations

from functools import lru_cache

from ..http import HttpError, get_json
from ..models import Leg, Offer

BASE = "https://www.ryanair.com/api"


def booking_url(origin: str, dest: str, date_out: str, date_in: str | None = None) -> str:
    url = (
        "https://www.ryanair.com/pl/pl/trip/flights/select?adults=1&teens=0&children=0&infants=0"
        f"&dateOut={date_out[:10]}&originIata={origin}&destinationIata={dest}"
    )
    if date_in:
        return url + f"&dateIn={date_in[:10]}&isReturn=true"
    return url + "&isReturn=false"


@lru_cache
def routes_from(airport: str) -> frozenset[str]:
    """Kody lotnisk, do których Ryanair lata z danego lotniska."""
    try:
        data = get_json(f"{BASE}/views/locate/searchWidget/routes/pl/airport/{airport}")
    except HttpError as e:
        if "404" in str(e):  # Ryanair nie obsługuje tego lotniska
            return frozenset()
        raise
    return frozenset(r["arrivalAirport"]["code"] for r in data if r.get("operator") == "FR")


def _offer_from_fare(fare: dict, *, with_return: bool) -> Offer:
    out = fare["outbound"]
    dep, arr = out["departureAirport"], out["arrivalAirport"]
    price = fare["summary"]["price"]["value"] if "summary" in fare else out["price"]["value"]
    legs = [Leg(dep["iataCode"], arr["iataCode"], out["departureDate"][:16], out["arrivalDate"][:16], "Ryanair", out.get("flightNumber", ""))]
    ret = None
    if with_return and fare.get("inbound"):
        inn = fare["inbound"]
        ret = inn["departureDate"][:16]
        legs.append(Leg(inn["departureAirport"]["iataCode"], inn["arrivalAirport"]["iataCode"], ret, inn["arrivalDate"][:16], "Ryanair", inn.get("flightNumber", "")))
    return Offer(
        source="ryanair",
        origin=dep["iataCode"],
        destination=arr["iataCode"],
        price=float(price),
        depart=out["departureDate"][:16],
        return_date=ret,
        currency=out["price"]["currencyCode"],
        dest_name=arr.get("city", {}).get("name") or arr["name"],
        dest_country=arr.get("countryName", ""),
        airlines=["Ryanair"],
        legs=legs,
        url=booking_url(dep["iataCode"], arr["iataCode"], out["departureDate"], ret),
    )


def cheapest_one_way(origin: str, date_from: str, date_to: str, currency="PLN") -> list[Offer]:
    """Najtańszy lot w jedną stronę do KAŻDEGO kierunku z lotniska w danym przedziale dat."""
    data = get_json(
        f"{BASE}/farfnd/v4/oneWayFares",
        params={
            "departureAirportIataCode": origin,
            "outboundDepartureDateFrom": date_from,
            "outboundDepartureDateTo": date_to,
            "currency": currency,
            "market": "pl-pl",
            "adultPaxCount": "1",
        },
    )
    return [_offer_from_fare(f, with_return=False) for f in data.get("fares", [])]


def cheapest_round_trip(origin: str, date_from: str, date_to: str, stay_min: int, stay_max: int, currency="PLN") -> list[Offer]:
    """Najtańsze wycieczki tam i z powrotem do każdego kierunku."""
    from datetime import date, timedelta

    inbound_to = (date.fromisoformat(date_to) + timedelta(days=stay_max)).isoformat()
    data = get_json(
        f"{BASE}/farfnd/v4/roundTripFares",
        params={
            "departureAirportIataCode": origin,
            "outboundDepartureDateFrom": date_from,
            "outboundDepartureDateTo": date_to,
            "inboundDepartureDateFrom": date_from,
            "inboundDepartureDateTo": inbound_to,
            "durationFrom": str(stay_min),
            "durationTo": str(stay_max),
            "currency": currency,
            "market": "pl-pl",
            "adultPaxCount": "1",
        },
    )
    return [_offer_from_fare(f, with_return=True) for f in data.get("fares", [])]


@lru_cache(maxsize=512)
def per_day(origin: str, dest: str, month: str, currency="PLN") -> tuple[dict, ...]:
    """Najtańszy lot każdego dnia miesiąca (month = 'YYYY-MM').

    Zwraca krotkę słowników: {day, depart, arrive, price}.
    """
    data = get_json(
        f"{BASE}/farfnd/v4/oneWayFares/{origin}/{dest}/cheapestPerDay",
        params={"outboundMonthOfDate": f"{month}-01", "currency": currency},
    )
    out = []
    for f in data.get("outbound", {}).get("fares", []):
        if f.get("unavailable") or f.get("soldOut") or not f.get("price"):
            continue
        out.append({
            "day": f["day"],
            "depart": (f.get("departureDate") or "")[:16],
            "arrive": (f.get("arrivalDate") or "")[:16],
            "price": float(f["price"]["value"]),
        })
    return tuple(out)
