"""Powiadomienia na telefon: Web Push z aplikacji Loty (główne), opcjonalnie Telegram / ntfy.

Sekrety (GitHub Secrets albo plik .env):
  VAPID_PRIVATE_KEY + zmienna PUSH_SUBSCRIPTIONS – powiadomienia z panelu Loty (patrz push.py)
  TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID           – opcjonalnie: bot od @BotFather
  NTFY_TOPIC                                     – opcjonalnie: temat w aplikacji ntfy
"""

from __future__ import annotations

import html
from datetime import datetime

from . import geo, push
from .config import load, secret
from .http import client
from .models import Offer

FLAGS = {"super": "🔥🔥", "dobra": "✈️", "": "✈️"}


def configured() -> bool:
    return bool(push.configured() or (secret("TELEGRAM_BOT_TOKEN") and secret("TELEGRAM_CHAT_ID")) or secret("NTFY_TOPIC"))


def is_quiet_hours() -> bool:
    q = load().get("cisza_nocna") or {}
    if not q:
        return False
    h = datetime.now().astimezone().hour
    start, end = q["od"], q["do"]
    return h >= start or h < end if start > end else start <= h < end


def _fmt_dt(iso: str | None) -> str:
    if not iso:
        return ""
    try:
        dt = datetime.fromisoformat(iso)
    except ValueError:
        return iso
    days = ["pon", "wt", "śr", "czw", "pt", "sob", "niedz"]
    s = f"{days[dt.weekday()]} {dt:%d.%m}"
    return s + (f" {dt:%H:%M}" if len(iso) > 10 else "")


def format_offer(o: Offer) -> tuple[str, str]:
    """Zwraca (tytuł, treść HTML) dla oferty."""
    dest = o.dest_name or geo.city(o.destination)
    orig = geo.city(o.origin)
    title = f"{FLAGS[o.level]} {o.price:.0f} zł  {orig} → {dest}"
    lines = []
    if o.is_return:
        lines.append(f"🗓 {_fmt_dt(o.depart)} ⇄ {_fmt_dt(o.return_date)}  (tam i z powrotem)")
    else:
        lines.append(f"🗓 {_fmt_dt(o.depart)}  (w jedną stronę)")
    if o.stops:
        via = ", ".join(leg.destination for leg in o.legs[:-1]) if o.legs else ""
        lines.append(f"🔁 przesiadki: {o.stops}" + (f" ({via})" if via else ""))
    if o.airlines:
        lines.append("🛫 " + ", ".join(o.airlines[:3]))
    for r in o.reasons[:3]:
        lines.append("• " + r)
    if o.note:
        lines.append("ℹ️ " + o.note)
    return title, "\n".join(lines)


def send(title: str, body: str, url: str | None = None, loud: bool = True) -> bool:
    ok = False
    token, chat = secret("TELEGRAM_BOT_TOKEN"), secret("TELEGRAM_CHAT_ID")
    if token and chat:
        text = f"<b>{html.escape(title)}</b>\n{html.escape(body)}"
        if url:
            text += f'\n\n<a href="{html.escape(url, quote=True)}">👉 Zobacz / rezerwuj</a>'
        r = client("notify").post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={
                "chat_id": chat,
                "text": text[:4000],
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
                "disable_notification": not loud,
            },
        )
        ok = r.status_code == 200
        if not ok:
            print(f"[notify] Telegram błąd {r.status_code}: {r.text[:200]}")
    topic = secret("NTFY_TOPIC")
    if topic:
        payload = {"topic": topic, "title": title, "message": body,
                   "priority": 5 if loud and title.startswith("🔥") else (4 if loud else 2)}
        if url:
            payload["click"] = url
            payload["actions"] = [{"action": "view", "label": "Zobacz", "url": url}]
        r = client("notify").post("https://ntfy.sh/", json=payload)
        ok = ok or r.status_code == 200
        if r.status_code != 200:
            print(f"[notify] ntfy błąd {r.status_code}: {r.text[:200]}")
    if push.configured():
        ok = push.send(title, body, url, loud=loud) or ok
    if not configured():
        print(f"[notify] (brak konfiguracji) {title}\n{body}\n{url or ''}\n")
    return ok


def send_offer(o: Offer) -> bool:
    title, body = format_offer(o)
    loud = o.level == "super" or not is_quiet_hours()
    return send(title, body, o.url, loud=loud)
