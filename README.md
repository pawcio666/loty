# ✈️ Loty – osobisty łowca tanich lotów

Skanuje loty ze **wszystkich polskich lotnisk**, wykrywa prawdziwe okazje i wysyła je jako
powiadomienia **prosto z aplikacji Loty** na telefonie. Działa w chmurze (GitHub Actions), a panel
instalujesz na telefonie jak zwykłą aplikację.

## Zakładki aplikacji

| Zakładka | Co tam jest |
|---|---|
| **✈️ Okazje** | okazje wykryte przez skaner + „najtańsze kierunki” z ostatniego skanu |
| **📰 Z sieci** | **✨ Gotowce**: agent AI czyta wpisy z portali i zostawia same konkrety: dokąd, skąd, za ile, kiedy, do kiedy, link. Do tego surowe wpisy i czartery Rainbow |
| **🔎 Szukaj** | **🌍 Dokądkolwiek** (podajesz kiedy, program mówi dokąd najtaniej) albo **📍 Konkretne miejsce** (daty ± dni, przesiadki, łączenie biletów) |
| **📊 Info** | włączanie powiadomień, stan źródeł, statystyka godzin okazji, połączenie z GitHub |

## Źródła

| Źródło | Co daje | Jak często |
|---|---|---|
| **Ryanair** (API strony) | najtańszy lot do każdego kierunku z 15 polskich lotnisk, 6 mies. do przodu | 6× na dobę + wyszukiwania |
| **Google Flights** | wszystkie linie (LOT, Wizz Air, Lufthansa, Emirates…), przesiadki; te same dane co Kayak/Skyscanner | obserwowane trasy + wyszukiwania |
| **Własne przesiadki** | łączenie 2 tanich biletów przez huby (Bergamo, Stansted, Charleroi…), jak Kiwi | przy wyszukiwaniu |
| **Travelpayouts / Aviasales** *(opcjonalnie)* | ceny innych linii (np. Wizz Air) w trybie „dokądkolwiek” | 6× na dobę + wyszukiwania |
| **Fly4free, Wakacyjni Piraci, Pepper, Travelfree** + **agent AI** | okazje wyłapane przez ludzi, streszczone do gotowców | co 30 min |
| **Reddit** *(opcjonalnie, z kluczem)* | r/ErrorFares, r/Shoestring i inne | co 30 min |
| **Rainbow – bilety czarterowe** | ceny samych przelotów czarterowych + spadki | co 30 min |

**Czego nie ma i dlaczego:** Skyscanner i Kayak nie mają publicznego API i blokują boty. Kiwi przyjmuje
partnerów API tylko na zaproszenie. Google Flights pokrywa te same linie, a łączenie biletów robi moduł
przesiadek. Wizz Air zablokował swoje API, więc jego loty przychodzą przez Google Flights
(i Aviasales, jeśli dodasz token).

## Kiedy coś jest „okazją”

1. **Progi za kilometr** (`config.yaml → okazje.progi_km`), skalibrowane na prawdziwych danych:
   zwykła najniższa cena Ryanaira to ~65 zł, więc okazją jest dopiero cena poniżej albo tania daleka trasa.
2. **Spadek względem historii.** Ceny każdej trasy są zapisywane codziennie. Po kilku dniach program
   wykrywa spadki o 40% i więcej.
3. **Twoje limity** dla obserwowanych tras (np. Nowy Jork < 1800 zł).
4. **Werdykt agenta AI** dla wpisów z portali („super” / „dobra”) i słowa typu „błąd cenowy”.

`super` = głośne powiadomienie nawet w nocy, `dobra` = w nocy po cichu (`cisza_nocna`).

## Harmonogram

Skan lotów: **~00:10, ~02:30, ~05:00, ~07:30, ~12:00, ~18:30** (czasu polskiego). Portale: co 30 minut.
Linie wrzucają nowe taryfy po północy i w nocy (wtedy najczęściej pojawiają się błędy cenowe), a promocje
zwykle startują rano. To heurystyka, więc zakładka **Info** zbiera statystykę, o których godzinach
naprawdę trafiały się okazje. Po kilku tygodniach możesz przestawić godziny w `.github/workflows/scan.yml`.

---

## Uruchomienie (raz, ok. 20 min)

Krok po kroku z obrazkami: patrz plik **[INSTRUKCJA.md](INSTRUKCJA.md)**.

W skrócie:
1. Repozytorium **publiczne** `loty` na GitHubie (np. przez GitHub Desktop).
2. **Secrets** (Settings → Secrets and variables → Actions):
   `VAPID_PRIVATE_KEY` (z pliku `.env`), `ANTHROPIC_API_KEY` (agent AI),
   opcjonalnie `TRAVELPAYOUTS_TOKEN`, `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET`.
3. **Pages**: Settings → Pages → branch `main`, folder `/docs`.
4. **Token** fine-grained tylko do repo `loty`: Actions R/W, Variables R/W, Contents R.
5. Telefon: otwórz `https://<login>.github.io/loty/`, dodaj do ekranu głównego,
   Info → wklej token → **Włącz powiadomienia** → **Wyślij test**.

## Uruchamianie na komputerze

```powershell
py -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python -m loty panel                                           # panel na http://localhost:8765
.\.venv\Scripts\python -m loty dokadkolwiek PL 2027-02-01 2027-02-28 --pobyt 2-4  # dokąd najtaniej
.\.venv\Scripts\python -m loty szukaj KTW TFS 2027-02-15 --elastycznie 2
.\.venv\Scripts\python -m loty skanuj --tryb pelny --bez-powiadomien
.\.venv\Scripts\python -m loty test-powiadomien
```

## Dostosowanie
Wszystko w `config.yaml`: progi okazji, obserwowane trasy, huby przesiadkowe, portale RSS, słowa-klucze,
cisza nocna, limit powiadomień, **model agenta AI** (`agent_ai.model`).

## Koszty
GitHub Actions i Pages: **0 zł** (repozytorium publiczne). Agent AI płatny wg zużycia w
console.anthropic.com. Ustawiony jest `claude-haiku-5-5`: ok. 0,10 zł dziennie, ok. 3 zł miesięcznie
(szacunek przy 30–40 wpisach dziennie). Gdyby gotowce były niedokładne, w `config.yaml` przełącz na
`claude-sonnet-5-5` (ok. 2 zł/dzień) albo `claude-opus-5-5` (ok. 4 zł/dzień). Bez klucza wszystko działa, tylko bez gotowców.

## Gdy coś przestanie działać
Ryanair, Google i portale czasem zmieniają strony. Po 3 nieudanych skanach z rzędu program **sam wysyła
ostrzeżenie** („⚠️ Źródło X nie działa”), a zakładka **Info** pokazuje stan każdego źródła.

## Struktura
```
config.yaml              ustawienia
loty/sources/            Ryanair, Google Flights, Travelpayouts, RSS/Reddit, czartery
loty/ai_digest.py        agent AI – gotowce z wpisów na portalach
loty/transfers.py        własne przesiadki (łączenie biletów)
loty/search.py           wyszukiwanie: konkretne miejsce + dokądkolwiek
loty/scoring.py          ocena okazji
loty/scan.py             automatyczne skany
loty/push.py, notify.py  powiadomienia (Web Push z aplikacji; opcjonalnie Telegram/ntfy)
docs/                    aplikacja (PWA) + dane dla niej
data/                    historia cen i stan (zapisywane przez GitHub Actions)
.github/workflows/       harmonogram w chmurze
```
