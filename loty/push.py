"""Powiadomienia Web Push – prosto do aplikacji Loty na telefonie (bez Telegrama).

Jak to działa:
  1. Para kluczy VAPID: publiczny w docs/push.json (panel), prywatny w sekrecie VAPID_PRIVATE_KEY.
  2. Telefon w panelu klika "Włącz powiadomienia" – przeglądarka tworzy subskrypcję, a panel
     zapisuje ją w zmiennej repozytorium PUSH_SUBSCRIPTIONS (lista JSON, można mieć kilka urządzeń).
  3. Skaner w GitHub Actions szyfruje wiadomość i wysyła ją do każdej subskrypcji.
"""

from __future__ import annotations

import base64
import json
import os

from . import ROOT
from .config import secret

PUBLIC_FILE = ROOT / "docs" / "push.json"


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def subscriptions() -> list[dict]:
    raw = secret("PUSH_SUBSCRIPTIONS")
    if not raw:
        return []
    try:
        subs = json.loads(raw)
    except json.JSONDecodeError:
        print("[push] PUSH_SUBSCRIPTIONS nie jest poprawnym JSON-em")
        return []
    if isinstance(subs, dict):
        subs = [subs]
    return [s for s in subs if isinstance(s, dict) and s.get("endpoint") and s.get("keys")]


def configured() -> bool:
    return bool(secret("VAPID_PRIVATE_KEY") and subscriptions())


def _subject() -> str:
    repo = os.environ.get("GITHUB_REPOSITORY")
    return f"https://github.com/{repo}" if repo else "mailto:loty@example.com"


def send(title: str, body: str, url: str | None = None, loud: bool = True, tag: str | None = None) -> bool:
    """Wysyła powiadomienie na wszystkie zapisane urządzenia. Zwraca True, jeśli choć jedno doszło."""
    from pywebpush import WebPushException, webpush

    key = secret("VAPID_PRIVATE_KEY")
    if not key:
        return False
    payload = json.dumps({
        "title": title,
        "body": body,
        "url": url or "",
        "tag": tag or "",
        "silent": not loud,
    }, ensure_ascii=False)
    ok = False
    for sub in subscriptions():
        name = sub.get("device") or sub["endpoint"][:40]
        try:
            webpush(
                subscription_info={"endpoint": sub["endpoint"], "keys": sub["keys"]},
                data=payload,
                vapid_private_key=key,
                vapid_claims={"sub": _subject()},  # nowy słownik za każdym razem (biblioteka dopisuje "aud")
                ttl=24 * 3600,
                timeout=15,
                headers={"Urgency": "high" if loud else "normal"},
            )
            ok = True
        except WebPushException as e:
            status = getattr(e.response, "status_code", None)
            if status in (404, 410):
                print(f"[push] subskrypcja wygasła ({name}) – włącz powiadomienia ponownie w panelu")
            else:
                print(f"[push] błąd wysyłki ({name}): {e}")
        except Exception as e:
            print(f"[push] błąd wysyłki ({name}): {e}")
    return ok


def generate_keys() -> str:
    """Tworzy parę kluczy VAPID. Publiczny zapisuje do docs/push.json, prywatny do .env.

    Zwraca ścieżkę pliku .env. Klucza prywatnego nie wypisujemy na ekran.
    """
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

    priv = ec.generate_private_key(ec.SECP256R1())
    private_b64 = _b64url(priv.private_numbers().private_value.to_bytes(32, "big"))
    public_b64 = _b64url(priv.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint))

    PUBLIC_FILE.write_text(json.dumps({"vapidPublicKey": public_b64}, indent=1) + "\n", encoding="utf-8")

    env = ROOT / ".env"
    lines = env.read_text(encoding="utf-8").splitlines() if env.exists() else []
    lines = [l for l in lines if not l.startswith("VAPID_PRIVATE_KEY=")]
    lines.append(f"VAPID_PRIVATE_KEY={private_b64}")
    env.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.environ["VAPID_PRIVATE_KEY"] = private_b64
    return str(env)
