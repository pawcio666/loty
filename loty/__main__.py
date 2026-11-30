"""Użycie:
  python -m loty skanuj [--tryb pelny|rss] [--bez-powiadomien]
  python -m loty szukaj KRK BCN 2027-02-12 [--powrot 2027-02-19] [--elastycznie 2] [--bez-przesiadek]
  python -m loty szukaj PL TFS 2027-02-12 --elastycznie 3      (PL = cała Polska)
  python -m loty dokadkolwiek PL 2027-02-01 2027-02-28 --pobyt 2-4 --max-cena 300
  python -m loty panel                                          (panel na http://localhost:8765)
  python -m loty test-powiadomien
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

from .config import load_dotenv


def main(argv=None):
    load_dotenv()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="loty", description="Łowca tanich lotów")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("skanuj", help="automatyczne skanowanie okazji")
    s.add_argument("--tryb", choices=["pelny", "rss"], default="pelny")
    s.add_argument("--bez-powiadomien", action="store_true")

    q = sub.add_parser("szukaj", help="wyszukaj loty w konkretnych datach")
    q.add_argument("z", help="lotnisko wylotu, kilka po przecinku albo PL")
    q.add_argument("do", help="lotnisko docelowe (kod IATA), kilka po przecinku")
    q.add_argument("data", help="data wylotu RRRR-MM-DD")
    q.add_argument("--powrot", help="data powrotu RRRR-MM-DD")
    q.add_argument("--elastycznie", type=int, default=0, help="± tyle dni")
    q.add_argument("--bez-przesiadek", action="store_true", help="tylko loty bezpośrednie")
    q.add_argument("--max-przesiadek", default="", help="maks. liczba przesiadek (puste = dowolnie)")
    q.add_argument("--zapisz", help="zapisz wynik do docs/data/searches/<id>.json")
    q.add_argument("--powiadom", action="store_true", help="wyślij top wyniki na telefon")
    q.add_argument("--json", action="store_true")

    w = sub.add_parser("dokadkolwiek", help="najtańsze kierunki w przedziale dat (miejsce pod cenę)")
    w.add_argument("z", help="lotnisko wylotu, kilka po przecinku albo PL")
    w.add_argument("od", help="wylot najwcześniej RRRR-MM-DD")
    w.add_argument("do", help="wylot najpóźniej RRRR-MM-DD")
    w.add_argument("--pobyt", default="", help="tam i z powrotem: dni pobytu, np. 2-3 albo 7 (puste = w jedną stronę)")
    w.add_argument("--max-cena", default="", help="maksymalna cena w zł")
    w.add_argument("--zapisz", help="zapisz wynik do docs/data/searches/<id>.json")
    w.add_argument("--powiadom", action="store_true", help="wyślij top wyniki na telefon")
    w.add_argument("--json", action="store_true")

    sub.add_parser("panel", help="lokalny panel w przeglądarce")
    sub.add_parser("test-powiadomien", help="wyślij testowe powiadomienie")
    sub.add_parser("klucze-push", help="wygeneruj klucze VAPID do powiadomień z panelu (jednorazowo)")

    a = p.parse_args(argv)

    if a.cmd == "skanuj":
        from . import scan
        fn = scan.full_scan if a.tryb == "pelny" else scan.feeds_scan
        print(scan.safe(fn, send_alerts=not a.bez_powiadomien))

    elif a.cmd in ("szukaj", "dokadkolwiek"):
        from . import notify, search, storage
        try:
            if a.cmd == "szukaj":
                max_stops = 0 if a.bez_przesiadek else (int(a.max_przesiadek) if str(a.max_przesiadek).strip() else None)
                res = search.run(a.z, a.do, a.data, a.powrot or None, a.elastycznie,
                                 przesiadki=max_stops != 0, max_przesiadek=max_stops)
                title = f"🔎 {a.z} → {a.do}, {a.data}"
            else:
                max_cena = float(a.max_cena) if str(a.max_cena).strip() else None
                res = search.anywhere(a.z, a.od, a.do, a.pobyt or None, max_cena)
                title = f"🌍 Dokądkolwiek z {a.z}, {a.od} – {a.do}"
        except ValueError as e:
            # błędne dane z formularza – zapisz komunikat, żeby panel go pokazał
            res = {"query": vars(a), "count": 0, "results": [], "errors": [f"Błąd: {e}"]}
            title = "Błąd wyszukiwania"
            print(f"Błąd: {e}")
        if a.zapisz:
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", a.zapisz):
                raise SystemExit("Niepoprawne id wyszukiwania")
            res["id"] = a.zapisz
            folder = storage.DOCS_DATA / "searches"
            storage.write(f"{a.zapisz}.json", res, folder=folder)
            for old in sorted(folder.glob("*.json"), key=lambda p: p.stat().st_mtime)[:-20]:
                old.unlink()  # trzymamy 20 ostatnich wyszukiwań
        if a.powiadom:
            top = res["results"][:5]
            body = "\n".join(
                f"{r['price']:.0f} zł  {r['origin']}→{r.get('dest_name') or r['destination']}  "
                f"{r['depart'][:16].replace('T', ' ')}" + (f" ({r['stops']} przes.)" if r["stops"] else "")
                for r in top
            ) or "Brak wyników."
            notify.send(title, body, top[0]["url"] if top else None, loud=True)
        if a.json:
            print(json.dumps(res, ensure_ascii=False, indent=1))
        else:
            _print_results(res)

    elif a.cmd == "panel":
        from .server import serve
        serve()

    elif a.cmd == "test-powiadomien":
        from . import notify, push
        if not notify.configured():
            print("Brak konfiguracji powiadomień.")
            if not push.subscriptions():
                print("- brak PUSH_SUBSCRIPTIONS: włącz powiadomienia w panelu (Info → Powiadomienia)")
            if not os.environ.get("VAPID_PRIVATE_KEY"):
                print("- brak sekretu VAPID_PRIVATE_KEY")
            return 1
        print(f"Urządzenia z włączonymi powiadomieniami: {len(push.subscriptions())}")
        ok = notify.send("✈️ Test – Loty działa!", "Tak będą wyglądać powiadomienia o okazjach. Dotknij, aby otworzyć.",
                         None, loud=True)
        print("Wysłano." if ok else "Nie udało się – szczegóły powyżej.")
        return 0 if ok else 1

    elif a.cmd == "klucze-push":
        from . import push
        if push.PUBLIC_FILE.exists() and os.environ.get("VAPID_PRIVATE_KEY"):
            print("Klucze już istnieją (docs/push.json i VAPID_PRIVATE_KEY w .env).")
            print("Nowe klucze unieważnią włączone powiadomienia – jeśli na pewno, usuń docs/push.json i uruchom ponownie.")
            return 1
        env = push.generate_keys()
        print(f"Klucz publiczny: docs/push.json\nKlucz prywatny zapisany w: {env} (VAPID_PRIVATE_KEY) – skopiuj go do GitHub Secrets.")
    return 0


def _print_results(res: dict):
    print(f"\nZnaleziono {res['count']} ofert\n")
    for r in res["results"][:30]:
        when = r["depart"][:16].replace("T", " ")
        back = f" ⇄ {r['return_date'][:10]}" if r.get("return_date") else ""
        stops = f"{r['stops']} przes." if r["stops"] else "bezpośr."
        via = ""
        if r["stops"] and r.get("legs"):
            via = " przez " + ",".join(l["destination"] for l in r["legs"][:-1])
        flag = {"super": "🔥", "dobra": "★"}.get(r["level"], " ")
        name = f" {r['dest_name']}" if r.get("dest_name") else ""
        print(f"{flag} {r['price']:>7.0f} zł  {r['origin']}→{r['destination']}{name}  {when}{back}  "
              f"{stops}{via}  [{r['source']}] {', '.join(r['airlines'][:2])}")
    for e in res["errors"]:
        print("  ! " + e)


if __name__ == "__main__":
    sys.exit(main())
