"""Automatyczne skanowanie (uruchamiane przez GitHub Actions w nocy i w dzień)."""

from __future__ import annotations

import calendar
import traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta

from . import ai_digest, geo, notify, scoring, storage
from .config import load
from .models import Offer
from .sources import charters, feeds, google, ryanair, travelpayouts
from .storage import PriceHistory, now_iso


# ----------------------------------------------------------------- pomocnicze

def month_windows(months: int) -> list[tuple[str, str]]:
    """[(od, do), ...] – od jutra do końca miesiąca, potem pełne miesiące."""
    start = date.today() + timedelta(days=1)
    out = []
    y, m = start.year, start.month
    for i in range(months):
        last = date(y, m, calendar.monthrange(y, m)[1])
        first = start if i == 0 else date(y, m, 1)
        out.append((first.isoformat(), last.isoformat()))
        m += 1
        if m > 12:
            y, m = y + 1, 1
    return out


class Health:
    """Śledzi, które źródła działają; ostrzega po 3 porażkach z rzędu."""

    def __init__(self):
        self.state = storage.read("source_health.json", {})
        self.run: dict[str, dict] = {}

    def ok(self, source: str, n: int = 0):
        r = self.run.setdefault(source, {"ok": 0, "err": 0, "items": 0, "errors": []})
        r["ok"] += 1
        r["items"] += n

    def fail(self, source: str, err: Exception | str):
        r = self.run.setdefault(source, {"ok": 0, "err": 0, "items": 0, "errors": []})
        r["err"] += 1
        if len(r["errors"]) < 3:
            r["errors"].append(str(err)[:200])

    def finish(self, send_alerts: bool):
        for source, r in self.run.items():
            s = self.state.setdefault(source, {"streak": 0, "warned": False})
            if r["ok"] == 0 and r["err"] > 0:
                s["streak"] += 1
                if s["streak"] >= 3 and not s["warned"] and send_alerts:
                    notify.send(f"⚠️ Źródło {source} nie działa",
                                f"3 skany z rzędu bez danych. Ostatni błąd:\n{r['errors'][0] if r['errors'] else '?'}",
                                loud=False)
                    s["warned"] = True
            else:
                if s.get("warned") and send_alerts:
                    notify.send(f"✅ Źródło {source} znów działa", "", loud=False)
                s.update(streak=0, warned=False)
        storage.write("source_health.json", self.state)


class Alerts:
    """Pamięta wysłane powiadomienia (cooldown) i loguje je do statystyk godzin."""

    def __init__(self):
        self.state = storage.read("alerts.json", {})
        self.log = storage.read("alerts_log.json", [], folder=storage.DOCS_DATA)
        self.cooldown = timedelta(days=load()["okazje"]["cooldown_dni"])

    def should_send(self, key: str, price: float) -> bool:
        prev = self.state.get(key)
        if not prev:
            return True
        if datetime.fromisoformat(prev["at"]) < datetime.now().astimezone() - self.cooldown:
            return True
        return price < prev["price"] * 0.9

    def mark(self, key: str, price: float, title: str, level: str, kind: str):
        at = now_iso()
        self.state[key] = {"at": at, "price": price}
        self.log.append({"at": at, "title": title, "level": level, "kind": kind})

    def save(self):
        cutoff = (datetime.now().astimezone() - timedelta(days=60)).isoformat()
        self.state = {k: v for k, v in self.state.items() if v["at"] >= cutoff}
        storage.write("alerts.json", self.state)
        storage.write("alerts_log.json", self.log[-500:], folder=storage.DOCS_DATA)


# ----------------------------------------------------------------- pełny skan

def collect_ryanair(health: Health) -> list[Offer]:
    cfg = load()
    windows = month_windows(cfg["horyzont_miesiecy"])
    stay = cfg["pobyt_dni"]
    jobs = []
    for origin in cfg["lotniska_pl"]:
        for a, b in windows:
            jobs.append(("ow", origin, a, b))
            jobs.append(("rt", origin, a, b))

    def run(job):
        kind, origin, a, b = job
        try:
            if kind == "ow":
                res = ryanair.cheapest_one_way(origin, a, b)
            else:
                res = ryanair.cheapest_round_trip(origin, a, b, stay["od"], stay["do"])
            health.ok("Ryanair", len(res))
            return res
        except Exception as e:
            health.fail("Ryanair", f"{origin} {a}: {e}")
            return []

    out = []
    with ThreadPoolExecutor(max_workers=3) as ex:
        for res in ex.map(run, jobs):
            out.extend(res)
    return out


def collect_travelpayouts(health: Health) -> list[Offer]:
    if not travelpayouts.available():
        return []
    cfg = load()
    months = [a[:7] for a, _ in month_windows(cfg["horyzont_miesiecy"])]
    out = []
    for origin in ["WAW", "KRK", "KTW", "GDN", "WRO", "POZ", "WMI", "RZE"]:
        for month in months:
            for one_way in (True, False):
                try:
                    res = travelpayouts.cheapest_from(origin, month, one_way)
                    health.ok("Travelpayouts", len(res))
                    out.extend(res)
                except Exception as e:
                    health.fail("Travelpayouts", e)
    return out


def collect_watchlist(health: Health) -> list[Offer]:
    """Obserwowane trasy przez Google Flights. Terminy rotują między skanami."""
    cfg = load()
    n = cfg.get("probki_terminow", 4)
    horizon = cfg["horyzont_miesiecy"] * 30
    seed = date.today().toordinal() * 7 + datetime.now().hour
    out = []
    for w in cfg.get("obserwowane", []):
        step = max(horizon // n, 1)
        for i in range(n):
            offset = 7 + (i * step + seed * 3) % horizon
            day = date.today() + timedelta(days=offset)
            ret = (day + timedelta(days=w["powrot_dni"])).isoformat() if w.get("powrot_dni") else None
            try:
                res = google.search(w["z"], w["do"], day.isoformat(), ret)
                health.ok("Google Flights", len(res))
            except Exception as e:
                health.fail("Google Flights", f"{w['z']}→{w['do']}: {e}")
                continue
            if not res:
                continue
            best = res[0]
            if best.price <= w["max_cena"]:
                best.level = "super" if best.price <= w["max_cena"] * 0.8 else "dobra"
                best.reasons.append(f"poniżej Twojego limitu {w['max_cena']} zł")
            out.append(best)
    return out


def full_scan(send_alerts: bool = True) -> dict:
    cfg = load()
    health = Health()
    history = PriceHistory()
    alerts = Alerts()

    offers = collect_ryanair(health) + collect_travelpayouts(health)
    watch = collect_watchlist(health)

    # najlepsza oferta na trasę i miesiąc wylotu
    best: dict[tuple, Offer] = {}
    for o in offers + watch:
        k = (o.route_key, o.depart[:7])
        if k not in best or o.price < best[k].price:
            best[k] = o

    # ocena względem historii (przed dopisaniem dzisiejszych cen)
    for o in best.values():
        if o.dest_name == "":
            o.dest_name = geo.city(o.destination)
        if not o.level:  # watchlist już oceniona limitem
            scoring.score(o, history)
        else:
            o.distance_km = geo.distance_km(o.origin, o.destination)
    for o in best.values():
        history.add(o.route_key, o.price)

    deals = sorted((o for o in best.values() if o.level), key=lambda o: (o.level != "super", scoring.rank(o)))
    # najtańsze kierunki osobno dla każdego miesiąca wylotu (panel filtruje po miesiącu)
    by_month: dict[str, list[Offer]] = {}
    for o in sorted(best.values(), key=scoring.rank):
        by_month.setdefault(o.depart[:7], []).append(o)
    cheapest = [o for m in sorted(by_month) for o in by_month[m][:80]]

    # powiadomienia
    sent = 0
    skipped = 0
    limit = cfg["okazje"]["max_powiadomien_na_skan"]
    for o in deals:
        key = f"{o.route_key}-{o.depart[:7]}"
        if not alerts.should_send(key, o.price):
            continue
        if sent >= limit:
            skipped += 1
            continue
        title, _ = notify.format_offer(o)
        if send_alerts:
            notify.send_offer(o)
            alerts.mark(key, o.price, title, o.level, "lot")
        sent += 1
    if skipped and send_alerts:
        notify.send(f"➕ {skipped} kolejnych okazji", "Zobacz je w panelu (zakładka Okazje).", loud=False)

    health.finish(send_alerts)
    history.save()
    alerts.save()
    storage.write_public("deals.json", {
        "updated": now_iso(),
        "deals": [o.to_dict() for o in deals[:250]],
        "cheapest": [o.to_dict() for o in cheapest],
    })
    _write_status("pelny", health)
    return {"offers": len(offers), "routes": len(best), "deals": len(deals), "sent": sent}


# ----------------------------------------------------------------- RSS + czartery

def _feed_flags(item: dict, polish_source: bool) -> dict:
    cfg = load()
    text = f"{item['title']} {item['summary']}".lower()
    item["priority"] = any(k.lower() in text for k in cfg["slowa_priorytet"])
    item["poland"] = polish_source or any(k.lower() in text for k in cfg["slowa_polska"])
    item["price"] = feeds.extract_price(item["title"]) or feeds.extract_price(item["summary"])
    title = item["title"].lower() + " "
    item["flight"] = any(w in title for w in FLIGHT_WORDS) and not any(w in title for w in NOT_FLIGHT)
    return item


FLIGHT_WORDS = ["lot ", "loty", "lotów", "lotu", "bilet", "przelot", "flight", "fare", "✈", "ryanair", "wizz", "czarter"]
NOT_FLIGHT = ["/pokój", "/noc", "nocleg", "all inclusive", "hotel", "resort", "pakiet"]


def feeds_scan(send_alerts: bool = True) -> dict:
    cfg = load()
    health = Health()
    alerts = Alerts()
    seen: list[str] = storage.read("feeds_seen.json", [])
    seen_set = set(seen)
    first_run = not seen
    feed = storage.read("feed.json", {"items": []}, folder=storage.DOCS_DATA)["items"]

    new_items = []
    for f in cfg.get("kanaly_rss", []):
        try:
            items = feeds.rss(f["nazwa"], f["url"])
            health.ok(f["nazwa"], len(items))
        except Exception as e:
            health.fail(f["nazwa"], e)
            continue
        for it in items:
            if it["id"] not in seen_set:
                new_items.append(_feed_flags(it, f.get("polski", False)))

    rcfg = cfg.get("reddit") or {}
    required = [w.lower() for w in rcfg.get("wymagane_slowa", [])]
    for sub in rcfg.get("suby", []) if feeds.reddit_available() else []:
        try:
            items = feeds.reddit(sub)
            health.ok("Reddit", len(items))
        except Exception as e:
            health.fail("Reddit", f"r/{sub}: {e}")
            continue
        for it in items:
            if it["id"] in seen_set:
                continue
            it = _feed_flags(it, False)
            text = f"{it['title']} {it['summary']}".lower()
            if it["priority"] or any(w in text for w in required) or sub.lower() == "errorfares":
                new_items.append(it)
            else:
                seen.append(it["id"])  # nieistotne – nie pokazuj więcej

    for it in new_items:
        seen.append(it["id"])
        it["found"] = now_iso()
    feed = new_items + feed

    # agent AI: streszcza nowe wpisy (i uzupełnia starsze bez streszczenia) do postaci "gotowców"
    try:
        n = ai_digest.enrich(feed[:80])
        if n:
            health.ok("Agent AI", n)
    except Exception as e:
        health.fail("Agent AI", e)

    sent = 0
    for it in new_items:
        relevant = it["poland"]
        cheap = it["price"] is not None and it["price"] <= cfg["rss_max_cena"]
        ai = it.get("ai")
        if ai:
            # agent AI ocenił wpis – ufamy jego werdyktowi i konkretnym cenom
            ai_cheap = any(0 < d["price_pln"] <= cfg["rss_max_cena"] for d in ai["deals"])
            it["hot"] = bool(ai["is_flight_deal"] and (ai["verdict"] == "super" or (ai["verdict"] == "dobra" and ai_cheap)
                                                        or it["priority"]))
        else:
            it["hot"] = bool(it["priority"] or (relevant and cheap and it["flight"]))
        if it["hot"] and not first_run and send_alerts:
            if ai:
                title, body = ai_digest.notification(it)
                loud = ai["verdict"] == "super" or it["priority"] or not notify.is_quiet_hours()
            else:
                icon = "🚨" if it["priority"] else "📰"
                price = f" · {it['price']:.0f} zł" if it["price"] else ""
                title, body = f"{icon} {it['source']}{price}", it["title"]
                loud = it["priority"] or not notify.is_quiet_hours()
            notify.send(title, body, it["url"], loud=loud)
            alerts.mark(f"rss-{it['id']}", it["price"] or 0, title, "super" if loud else "dobra", "rss")
            sent += 1
    # czartery
    charter_items = charters_scan(health, alerts, send_alerts and not first_run) if cfg.get("czartery", {}).get("rainbow") else []

    health.finish(send_alerts)
    alerts.save()
    storage.write("feeds_seen.json", seen[-3000:])
    storage.write_public("feed.json", {"updated": now_iso(), "items": feed[:200]})
    if charter_items:
        storage.write_public("charters.json", {"updated": now_iso(), "items": charter_items})
    _write_status("rss", health)
    return {"new": len(new_items), "sent": sent, "charters": len(charter_items)}


def charters_scan(health: Health, alerts: Alerts, send_alerts: bool) -> list[dict]:
    cfg = load()["czartery"]
    try:
        items = charters.rainbow()
        health.ok("Rainbow czartery", len(items))
    except Exception as e:
        health.fail("Rainbow czartery", e)
        return []
    prev = storage.read("charters_prev.json", {})
    for it in items:
        p = prev.get(it["slug"])
        it["prev_price"] = p
        drop = (1 - it["price"] / p) if p else 0
        it["drop"] = round(drop, 3)
        hot = it["price"] <= cfg["max_cena"] or drop >= cfg["spadek_powiadomienie"]
        key = f"rainbow-{it['slug']}"
        if hot and alerts.should_send(key, it["price"]):
            title = f"🏖 Czarter {it['name']} ({it['country']}) od {it['price']:.0f} zł"
            body = f"Rainbow – sam przelot. {it['type']}".strip()
            if p and drop > 0:
                body += f"\nSpadek z {p:.0f} zł (−{drop:.0%})"
            if send_alerts:
                notify.send(title, body, it["url"], loud=not notify.is_quiet_hours())
                alerts.mark(key, it["price"], title, "dobra", "czarter")
        prev[it["slug"]] = it["price"]
    storage.write("charters_prev.json", prev)
    return sorted(items, key=lambda x: x["price"])


def _write_status(mode: str, health: Health):
    status = storage.read("status.json", {}, folder=storage.DOCS_DATA)
    status[f"last_{mode}"] = now_iso()
    sources = status.setdefault("sources", {})
    for name, r in health.run.items():
        sources[name] = {"ok": r["err"] == 0 or r["ok"] > 0, "items": r["items"], "errors": r["errors"], "at": now_iso()}
    storage.write_public("status.json", status)


def safe(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except Exception:
        traceback.print_exc()
        notify.send("❌ Błąd skanera lotów", traceback.format_exc()[-1500:], loud=False)
        raise
