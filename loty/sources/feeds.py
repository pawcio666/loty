"""Portale z okazjami (RSS) i Reddit."""

from __future__ import annotations

import base64
import html
import re
import time

import feedparser

from ..config import secret
from ..http import HttpError, client, get, get_json

PRICE_RE = re.compile(r"(\d{1,2}[  ]?\d{3}|\d{2,4})(?:[,.]\d{2})?\s?(?:zł|zl|pln)\b", re.I)


def _clean(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def extract_price(text: str) -> float | None:
    prices = [float(m.group(1).replace(" ", "").replace(" ", "")) for m in PRICE_RE.finditer(text)]
    prices = [p for p in prices if p >= 10]
    return min(prices) if prices else None


def rss(name: str, url: str) -> list[dict]:
    raw = get(url, name="feeds").content
    parsed = feedparser.parse(raw)
    if parsed.bozo and not parsed.entries:
        raise HttpError(f"{name}: niepoprawny RSS")
    items = []
    for e in parsed.entries[:40]:
        published = e.get("published_parsed") or e.get("updated_parsed")
        items.append({
            "id": e.get("id") or e.get("link"),
            "source": name,
            "title": _clean(e.get("title", "")),
            "summary": _clean(e.get("summary", ""))[:400],
            "url": e.get("link", ""),
            "published": time.strftime("%Y-%m-%dT%H:%M:%SZ", published) if published else None,
        })
    return items


_reddit_token: str | None = None


def _reddit_oauth() -> str | None:
    global _reddit_token
    cid, csec = secret("REDDIT_CLIENT_ID"), secret("REDDIT_CLIENT_SECRET")
    if not (cid and csec):
        return None
    if _reddit_token is None:
        auth = base64.b64encode(f"{cid}:{csec}".encode()).decode()
        r = client("reddit").post(
            "https://www.reddit.com/api/v1/access_token",
            data={"grant_type": "client_credentials"},
            headers={"Authorization": f"Basic {auth}", "User-Agent": "loty-deal-finder/1.0"},
        )
        _reddit_token = r.json().get("access_token")
    return _reddit_token


def reddit_available() -> bool:
    """Reddit blokuje anonimowe pobieranie (404/429), więc bez klucza API pomijamy."""
    return bool(secret("REDDIT_CLIENT_ID") and secret("REDDIT_CLIENT_SECRET"))


def reddit(sub: str) -> list[dict]:
    token = _reddit_oauth()
    if token:
        data = get_json(
            f"https://oauth.reddit.com/r/{sub}/new",
            params={"limit": "30"},
            headers={"Authorization": f"Bearer {token}", "User-Agent": "loty-deal-finder/1.0"},
            name="reddit",
        )
        out = []
        for child in data.get("data", {}).get("children", []):
            p = child["data"]
            out.append({
                "id": p["name"],
                "source": f"Reddit r/{sub}",
                "title": p.get("title", ""),
                "summary": _clean(p.get("selftext", ""))[:400],
                "url": "https://www.reddit.com" + p.get("permalink", ""),
                "published": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(p.get("created_utc", 0))),
            })
        return out
    # bez klucza – RSS (Reddit często odpowiada 429)
    return rss(f"Reddit r/{sub}", f"https://www.reddit.com/r/{sub}/new/.rss")
