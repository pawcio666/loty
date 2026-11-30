"""Wspólny klient HTTP udający przeglądarkę Chrome (mniej blokad)."""

import json
import time

from primp import Client

UA_HEADERS = {"Accept-Language": "pl-PL,pl;q=0.9,en;q=0.8"}

_clients: dict[str, Client] = {}


def client(name: str = "default", **kwargs) -> Client:
    if name not in _clients:
        _clients[name] = Client(
            impersonate="chrome_145",
            impersonate_os="windows",
            cookie_store=True,
            referer=True,
            timeout=30,
            **kwargs,
        )
    return _clients[name]


class HttpError(RuntimeError):
    pass


def get(url: str, *, params=None, headers=None, name="default", retries=2, **kw):
    last = None
    for attempt in range(retries + 1):
        try:
            r = client(name, **kw).get(url, params=params, headers={**UA_HEADERS, **(headers or {})})
            if r.status_code == 429 or r.status_code >= 500:
                last = HttpError(f"HTTP {r.status_code} dla {url}")
                time.sleep(2 + attempt * 3)
                continue
            if r.status_code >= 400:
                raise HttpError(f"HTTP {r.status_code} dla {url}")
            return r
        except HttpError:
            raise
        except Exception as e:  # sieć, timeout
            last = e
            time.sleep(1 + attempt * 2)
    raise HttpError(str(last))


def get_json(url: str, **kw):
    r = get(url, **kw)
    try:
        return json.loads(r.text)
    except json.JSONDecodeError as e:
        raise HttpError(f"Niepoprawny JSON z {url}: {r.text[:120]!r}") from e


def post_json(url: str, payload: dict, *, headers=None, name="default"):
    r = client(name).post(url, json=payload, headers={**UA_HEADERS, **(headers or {})})
    if r.status_code >= 400:
        raise HttpError(f"HTTP {r.status_code} dla {url}: {r.text[:200]}")
    return json.loads(r.text) if r.text else {}
