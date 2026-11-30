# Instrukcja uruchomienia – krok po kroku

Zajmie ok. 20–30 minut, robisz to raz. Potrzebujesz:
- komputera z folderem `loty` (ten folder),
- telefonu: **Android z Chrome** albo **iPhone z iOS 16.4 lub nowszym** (Safari),
- darmowego konta na **github.com**,
- *(opcjonalnie, dla agenta AI)* konta na **console.anthropic.com** z doładowaniem (np. 5 $).

> 🔒 W folderze jest plik `.env` z Twoim **prywatnym kluczem powiadomień**. Nie wysyłaj go nikomu.
> Program sam pilnuje, żeby nie trafił na GitHuba (plik `.gitignore`).

---

## Krok 1. Konto GitHub
Wejdź na **github.com → Sign up** i załóż konto. Zapamiętaj swój **login**, bo będzie w adresie aplikacji.

## Krok 2. Wyślij projekt na GitHub (program GitHub Desktop)
1. Pobierz i zainstaluj **GitHub Desktop**: <https://desktop.github.com>. Przy pierwszym uruchomieniu zaloguj się kontem GitHub.
2. Menu **File → Add local repository… → Choose…** i wskaż folder `C:\Users\Paweł\Desktop\loty` → **Add repository**.
3. Pojawi się komunikat, że to nie jest repozytorium. Kliknij link **create a repository**.
4. W oknie *Create a repository*:
   - **Name:** `loty`
   - **Git ignore:** `None`, **License:** `None`
   - odznacz *Initialize this repository with a README*
   - kliknij **Create repository**.
5. Kliknij **Publish repository** (u góry) → **ODZNACZ „Keep this code private”** → **Publish repository**.
   *(Publiczne repozytorium = darmowe i nielimitowane GitHub Actions oraz strona aplikacji. Tokeny i klucze trzymasz w sekretach, które nie są widoczne publicznie.)*
6. Sprawdź na `https://github.com/<login>/loty`, że lista plików **nie zawiera** `.env`.

## Krok 3. Sekrety (klucze) w GitHubie
Na stronie repozytorium: **Settings → Secrets and variables → Actions → New repository secret**.

| Nazwa | Skąd wziąć wartość |
|---|---|
| `VAPID_PRIVATE_KEY` | Otwórz plik `.env` z folderu `loty` w Notatniku i skopiuj **tylko to, co jest po** `VAPID_PRIVATE_KEY=` |
| `ANTHROPIC_API_KEY` *(agent AI)* | console.anthropic.com → **Billing** (doładuj) → **API Keys → Create Key** → skopiuj (pokazuje się tylko raz) |
| `TRAVELPAYOUTS_TOKEN` *(opcjonalnie)* | travelpayouts.com → rejestracja → program Aviasales → API token (dodatkowe linie w „Dokądkolwiek”) |

💰 **Koszt agenta AI:** ustawiony jest model `claude-haiku-5-5`, ok. 0,10 zł dziennie (ok. 3 zł miesięcznie).
Doładowanie 5 $ wystarczy na wiele miesięcy. Jeśli gotowce będą niedokładne, w pliku `config.yaml` → `agent_ai: model:`
wpisz `claude-sonnet-5-5` (ok. 2 zł dziennie). Możesz kliknąć plik na github.com, potem ołówek ✏️ i **Commit changes**.
Bez klucza wszystko inne działa, tylko zakładka „Gotowce” będzie pusta.

## Krok 4. Strona aplikacji (GitHub Pages)
**Settings → Pages** → *Source:* **Deploy from a branch** → *Branch:* **main**, folder **/docs** → **Save**.
Po 1–2 minutach aplikacja będzie pod adresem **`https://<login>.github.io/loty/`**.

## Krok 5. Pierwsze uruchomienie skanerów
Zakładka **Actions** w repozytorium. Jeśli zobaczysz przycisk *I understand my workflows…*, kliknij go.
1. Po lewej **Skan lotów → Run workflow → Run workflow**. Po ok. 2–4 min pojawi się zielony ✓.
2. To samo dla **Portale i czartery**.

Dalej wszystko dzieje się samo: loty 6× na dobę, portale co 30 minut.

## Krok 6. Token dla aplikacji na telefonie
Dzięki niemu aplikacja może uruchamiać wyszukiwanie i zapisać Twój telefon do powiadomień.
Najwygodniej zrób ten krok **na telefonie**, wtedy nie musisz przenosić tokenu.

github.com → Twój awatar (prawy górny róg) → **Settings → Developer settings** (na dole) →
**Personal access tokens → Fine-grained tokens → Generate new token**:
- **Token name:** `Loty telefon`
- **Expiration:** najdłuższy dostępny (np. 1 rok); po wygaśnięciu po prostu wygenerujesz nowy
- **Repository access:** *Only select repositories* → `loty`
- **Permissions → Repository permissions:**
  - **Actions:** Read and write
  - **Variables:** Read and write
  - **Contents:** Read-only
- **Generate token** → skopiuj (zaczyna się od `github_pat_`).

## Krok 7. Aplikacja na telefonie + powiadomienia
1. Otwórz **`https://<login>.github.io/loty/`**
   - **Android (Chrome):** menu ⋮ → **Zainstaluj aplikację** / **Dodaj do ekranu głównego**
   - **iPhone (Safari):** przycisk Udostępnij → **Do ekranu początkowego**. Potem **otwórz Loty z ikonki**,
     bo na iPhonie powiadomienia działają tylko w aplikacji dodanej do ekranu.
2. W aplikacji wejdź w **📊 Info**, przewiń do **Połączenie z GitHub**:
   repozytorium wpisze się samo (`login/loty`), wklej token → **Zapisz**.
3. Na górze Info: **🔔 Włącz powiadomienia** → **Zezwól**.
   Powinno pojawić się „✅ Powiadomienia włączone”.
4. Kliknij **Wyślij test**. W ciągu ok. 1 minuty przyjdzie „✈️ Test – Loty działa!”.

Gotowe 🎉

---

## Jak korzystać
- **✈️ Okazje:** u góry wybierz **miesiąc wylotu**. „Najtańsze kierunki” pokazują najtańsze miejsca w tym miesiącu.
- **🔎 Szukaj → 🌍 Dokądkolwiek:** wybierz skąd, miesiąc lub zakres dat i rodzaj wyjazdu, a dostaniesz listę miejsc od najtańszego.
  W chmurze wyszukiwanie trwa 1–3 min.
- **🔎 Szukaj → 📍 Konkretne miejsce:** konkretne daty ± dni, przesiadki i łączenie tanich biletów.
- **📰 Z sieci → ✨ Gotowce:** streszczone okazje z portali: dokąd, za ile, kiedy, link.

## Gdy coś nie działa
| Objaw | Co zrobić |
|---|---|
| Test powiadomienia nie przychodzi | Actions → **Test powiadomień** → otwórz ostatni przebieg i przeczytaj komunikat. „brak PUSH_SUBSCRIPTIONS” → włącz powiadomienia ponownie; „brak VAPID_PRIVATE_KEY” → sprawdź sekret z kroku 3. |
| Android: brak dźwięku/powiadomień | Ustawienia telefonu → Aplikacje → Chrome → Powiadomienia: włączone; wyłącz oszczędzanie baterii dla Chrome. |
| „GitHub odrzucił zapytanie (401/403/404)” | Token wygasł albo ma złe uprawnienia (krok 6) lub zła nazwa repozytorium w Info. |
| Pusta zakładka „Gotowce” | Brak `ANTHROPIC_API_KEY` albo środków na koncie Anthropic. Actions → **Portale i czartery** → log, linie zaczynające się od `[ai]`. |
| Skan startuje później niż o pełnej godzinie | GitHub przy dużym obciążeniu opóźnia harmonogram o 5–30 min. To normalne. |
| Przyszło „⚠️ Źródło X nie działa” | Strona zmieniła format. Pozostałe źródła działają dalej. |

**Wyciek klucza z `.env`?** Usuń `docs/push.json`, uruchom `python -m loty klucze-push`, wpisz nowy
`VAPID_PRIVATE_KEY` w sekretach, wyślij zmiany (GitHub Desktop → Commit → Push) i włącz powiadomienia ponownie na telefonie.
