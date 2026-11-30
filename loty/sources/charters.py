"""Czartery – Rainbow (r.pl) sprzedaje same bilety na loty czarterowe."""

from __future__ import annotations

import html
import re

from ..http import get

RAINBOW_URL = "https://r.pl/bilety-czarterowe"

_BLOCK = re.compile(r'<a href="(/bilety-czarterowe/[^"]+)"[^>]*data-test-id="r-bloczek-czartery:(\d+)"(.*?)</a>', re.S)


def _field(block: str, name: str, idx: str) -> str:
    m = re.search(rf'<(\w+)[^>]*data-test-id="r-typography:bloczek-czartery:{name}:{idx}"[^>]*>(.*?)</\1>', block, re.S)
    if not m:
        return ""
    text = re.sub(r"<[^>]+>", "", m.group(2))
    return html.unescape(text).strip()


def rainbow() -> list[dict]:
    page = get(RAINBOW_URL, name="charters").text
    out = []
    for href, idx, block in _BLOCK.findall(page):
        price_txt = _field(block, "cena", idx)
        m = re.search(r"(\d[\d\s]*)\s*zł", price_txt)
        if not m:
            continue
        out.append({
            "source": "rainbow",
            "slug": href.rsplit("/", 2)[-2] + "/" + href.rsplit("/", 1)[-1],
            "name": _field(block, "tytul", idx),
            "country": _field(block, "panstwo", idx),
            "type": _field(block, "typ-lotu", idx),
            "price": float(m.group(1).replace(" ", "").replace("\xa0", "")),
            "url": "https://r.pl" + href,
        })
    if not out:
        raise RuntimeError("Rainbow: nie znaleziono ofert (zmiana strony?)")
    return out
