"""Google Flights – agreguje praktycznie wszystkie linie (LOT, Wizz, Lufthansa, Emirates...).

To ta sama baza, którą pokazują Kayak/Skyscanner, więc służy jako ich zamiennik.
Zapytanie budujemy biblioteką fast-flights, a odpowiedź parsujemy sami (odporniej).
"""

from __future__ import annotations

import json
import time

from fast_flights import FlightQuery, create_query
from selectolax.lexbor import LexborHTMLParser

from ..http import HttpError, get
from ..models import Leg, Offer

URL = "https://www.google.com/travel/flights"
# Zgoda na cookies (w UE Google inaczej pokazuje ekran zgody zamiast wyników)
CONSENT = {"Cookie": "SOCS=CAESHAgBEhJnd3NfMjAyMzA4MTAtMF9SQzIaAmVuIAEaBgiAo_CmBg; CONSENT=YES+"}

_last_call = 0.0


def _throttle(seconds=2.0):
    global _last_call
    wait = _last_call + seconds - time.time()
    if wait > 0:
        time.sleep(wait)
    _last_call = time.time()


def _hm(v) -> str:
    v = [*(v or []), None, None]
    return f"{v[0] or 0:02d}:{v[1] or 0:02d}"


def _ymd(v) -> str:
    return f"{v[0]:04d}-{v[1]:02d}-{v[2]:02d}"


def search(origin: str, dest: str, date: str, return_date: str | None = None,
           max_stops: int | None = None, currency="PLN") -> list[Offer]:
    flights = [FlightQuery(date=date, from_airport=origin, to_airport=dest)]
    if return_date:
        flights.append(FlightQuery(date=return_date, from_airport=dest, to_airport=origin))
    q = create_query(
        flights=flights,
        trip="round-trip" if return_date else "one-way",
        currency=currency,
        language="pl",
        max_stops=max_stops,
    )
    _throttle()
    html = get(URL, params=q.params(), headers=CONSENT, name="google").text
    node = LexborHTMLParser(html).css_first(r"script.ds\:1")
    if node is None:
        raise HttpError("Google Flights: brak danych w odpowiedzi (blokada lub zmiana strony)")
    js = node.text()
    raw = js.split("data:", 1)[1].rsplit(",", 1)[0]
    if raw.endswith("errorHasStatus: true"):
        return []
    payload = json.loads(raw)

    offers: list[Offer] = []
    for block_idx in (2, 3):  # 2 = "najlepsze", 3 = pozostałe
        block = payload[block_idx] if len(payload) > block_idx else None
        if not block or not block[0]:
            continue
        for item in block[0]:
            try:
                offer = _parse_item(item, origin, dest, date, return_date, q.url(), currency)
            except (IndexError, TypeError, KeyError):
                continue
            if offer:
                offers.append(offer)
    # usuwamy duplikaty (ten sam zestaw lotów)
    seen, unique = set(), []
    for o in sorted(offers, key=lambda o: o.price):
        sig = tuple((leg.flight_no, leg.depart) for leg in o.legs)
        if sig not in seen:
            seen.add(sig)
            unique.append(o)
    return unique


def _parse_item(item, origin, dest, date, return_date, url, currency) -> Offer | None:
    flight = item[0]
    price_info = item[1][0] if item[1] else None
    if not price_info or len(price_info) < 2 or not price_info[1]:
        return None
    price = float(price_info[1])
    legs = []
    for s in flight[2]:
        carrier = s[22] if len(s) > 22 and s[22] else [None, "", None, ""]
        legs.append(Leg(
            origin=s[3],
            destination=s[6],
            depart=f"{_ymd(s[20])}T{_hm(s[8])}",
            arrive=f"{_ymd(s[21])}T{_hm(s[10])}",
            carrier=carrier[3] or "",
            flight_no=f"{carrier[0] or ''}{carrier[1] or ''}",
        ))
    if not legs:
        return None
    return Offer(
        source="google",
        origin=legs[0].origin,
        destination=legs[-1].destination,
        price=price,
        depart=legs[0].depart,
        return_date=return_date,
        currency=currency,
        stops=len(legs) - 1,
        airlines=list(dict.fromkeys(flight[1] or [])),
        legs=legs,
        url=url,
        note="cena za całą podróż" if return_date else "",
    )
