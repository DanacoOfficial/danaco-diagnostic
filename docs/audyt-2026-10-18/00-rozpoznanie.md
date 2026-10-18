# Rozpoznanie programu danaco-diagnostic — stan 18.10.2026 (commit 240fe30)

Dokument wejściowy dla projektanta architektury, dziesięciu audytorów, planisty naprawy i wykonawców.
Zawiera mapę programu zebraną z repozytorium (bez dostępu do serwerów produkcyjnych).

## 1. Co to jest
Usługa diagnostyki serwerów Danaco (danaco-nexus, danaco-server, danaco-system, danaco-web, danaco-data): zbiera stan serwera co 10 s,
serwuje API HTTP i jednoplikową stronę `index.html` (PWA) pod `https://diagnostyka.danaco-group.pl`, wykonuje „naprawy” z zamkniętej
listy, daje eksplorator plików, terminal w przeglądarce, asystenta AI (Claude Code), zarządzanie serwerem (konta, zapora, dzienniki,
kontenery, witryny Caddy, poczta Stalwart, Cloudflare), statystyki odwiedzin witryn, zaplecze zakładki „Danaco Config”
(konfiguracja Code CLI w repozytorium `danaco-config`), wydania, koszty, zlecenia, dostępy, „Danaco Too”.

Stos: Python 3.13 **wyłącznie ze standardowej biblioteki** (bez zależności), `ThreadingHTTPServer`, systemd, Caddy jako proxy HTTPS
(gniazdo uniksowe), SSH między serwerami (podpisane polecenia), front-end: czyste moduły ES + CSS składane przez Pythona do jednego pliku
(bez bundlera; CodeMirror 6 i xterm.js jako osobne pakiety budowane esbuildem), testy: `unittest` + Playwright (`.cjs`).
Linter: ruff (`ruff.toml`, 130 znaków). Język kodu, komentarzy, identyfikatorów i interfejsu: polski (bez znaków diakrytycznych w identyfikatorach).

## 2. Rozmiar
| Obszar | Pliki | Wiersze |
|---|---|---|
| `app/danaco_diagnostic/` (zaplecze) | 182 `.py` | 58 814 |
| `app/szablon/komponenty/` (interfejs) | 126 katalogów: 118 `.js`, 110 `.css`, 9 `.html`, 126 `README.md` | 33 808 |
| `app/szablon/wspolne/`, `style/`, `aplikacja/`, `edytor/`, `terminal/`, `zasoby/` | — | ok. 9 800 |
| `app/testy/` | 204 `.py` + 40 `.cjs` + 4 `.mjs` | 74 597 |
| `app/danaco-diagnostic-zainstaluj` (bash), `-wydanie` (python), `-release-job` | 3 | ok. 1 900 |
| `README.md` (korzeń) | 1 | 1 700 wierszy, 258 KB |
| `diagnostic-config/` | 13 | 33 467 (w tym `code-cli-config-index.json` 31 208) |
| `docs/`, `dokumentacja/` | 10 + 96 | 966 + 39 543 |

Historia: 50 commitów (autorzy: „Danaco Agent” 37, „Danaco Diagnostic (asystent)” 12, „Danaco Admin” 1); kod powstał w całości
w sesjach agentów w ciągu ok. 12 dni (06–17.10.2026), etapami dopisywanymi do istniejących plików.

## 3. Układ katalogów
```
app/
  danaco_diagnostic/      182 płaskich modułów w jednym pakiecie (bez podpakietów)
  szablon/
    index.html            punkt montowania: 122 <link>, 83 <script type=module>, kontenery data-komponent
    komponenty/<nazwa>/   <nazwa>.css + <nazwa>.js (+ .html) + README.md; 126 katalogów
    wspolne/              30 modułów ES: stałe, trasy, rejestr obszarów, komunikacja, rysowanie, modele config/konfiguracja
    style/                motyw.css, podstawa.css, uklad.css
    aplikacja/            manifest, service-worker.js, ikony
    edytor/, terminal/    pakiety CodeMirror 6 i xterm.js (zbudowane + źródło + licencje)
    zasoby/               kroje pisma, logo
  testy/                  204 testów unittest (płasko), przegladarka/ (Playwright), e2e/, modele_js/, pomiar/
  systemd/                szablony jednostek
  asystent/               domyślna instrukcja systemowa asystenta
  pomiar/o.js             skrypt pomiaru czasu na stronach witryn
  danaco-diagnostic-zainstaluj | -wydanie | -release-job
diagnostic-config/        wartości startowe ustawień serwerów, schematy JSON, indeks Code CLI
docs/                     audyty z 11.10 (e1–e6), zaległości
dokumentacja/             rozbudowa.md (1 249 wierszy dziennika), kontrakty, konfiguracja Code CLI
data/, logs/              tylko README (zawartość powstaje na serwerze)
```

## 4. Zaplecze (Python) — jak działa
- Wejście: `__main__.py` (argparse, 15 podpoleceń: `usluga`, `stan`, `strona`, `wykonaj-podpisane`, `pliki`, `poczta`, `zadania-szczegoly`,
  `zarzadzanie-odczyt`, `aktualizuj`, `odwiedziny`, `koszty`, `dostep-komputera`, `asystent`, `sprawdz`, `code-cli-sessions-dry-run`).
- `usluga.py` — klasa `Usluga` (bóg-obiekt): tworzy ~25 współpracowników (Akcje, Logowanie, Strona, PlikiSerwerow, Odwiedziny, Asystent,
  Terminale, PocztaSerwerow, DanacoConfigUslugi, PowiadomieniaPush, DodawanieSerwerow, MonitorStron…), wątki zbierania stanu,
  odpytywania sąsiadów, generowania strony, watchdog systemd, dwa serwery HTTP (TCP + gniazdo Caddy).
- `serwer.py` (1 952 wiersze) — jedna klasa `Obsluga(BaseHTTPRequestHandler)` z ~170 metodami tras; tablica `_trasy()` budowana przy
  każdym żądaniu (140 wierszy); 150 kodów błędów → HTTPStatus w jednym słowniku; limity rozmiarów wpisane jako stałe z komentarzami o Caddy.
- `stan.py` — składa próbkę z ~20 zbieraczy (`procesy`, `uslugi`, `kontenery`, `maszyny`, `siec`, `sesje`, `kosz`, `kopie`, `zadania`,
  `aktualizacje`, `zdrowie_dyskow`, `config_raport`…) przez `Kontekst` (dataclass z `poprzednia` jako pamięcią między próbkami).
- `akcje.py` (1 254) — zamknięta lista napraw, podpisy między serwerami, przygotowanie/wykonanie z oknem skutków.
- `uwierzytelnianie.py`, `logowanie.py`, `klucze_dostepu.py` (WebAuthn, własny dekoder CBOR), `profil.py`, `poczta.py`, `powiadomienia_push.py`.
- `eksplorator.py` (1 412), `kosz_wpisy.py`, `kopiowanie.py`, `archiwum_zip.py`, `wlasciwosci.py`, `uprawnienia.py`, `acl_posix.py`, `punkty_kopii.py` —
  operacje na plikach uruchamiane przez SSH na serwerze docelowym (`danaco-diagnostic pliki <operacja> -`), łańcuch dekoratorów „wykonawca”.
- `config_*.py` (33 moduły, ok. 11 000 wierszy) — zaplecze zakładki Danaco Config: katalog miejsc Code CLI, zapis do repozytorium git,
  hooki (`hook_engine.py`), MCP, polityka, instrukcje, wersje, zmienne Danaco, konta, rozpoznanie sesji; nazwy angielsko-polskie
  (`config_hooks` vs `config_hooki_zainstalowane`, `costs`, `orders`, `releases`, `limits`, `accounts`).
- `odwiedziny_*.py` — statystyki odwiedzin witryn z dzienników Caddy (SQLite, MMDB, GeoIP, Search Console).
- `asystent*.py`, `mowa_*.py` — asystent AI przez proces Claude Code (`systemd-run`), mowa Google, rozmowy, załączniki.
- Konwencje nośne: `BladAkcji(kod, komunikat)` jako wyjątek domenowy; `dziennik` globalny singleton; `Kontekst.wykonawca` do poleceń bez
  powłoki; `lambda: self.ustawienia` jako sposób na gorące przeładowanie ustawień; pliki JSON zapisywane atomowo.

Największe fan-in: `kontekst` (96 importów), `uwierzytelnianie` (83), `ustawienia` (83), `dziennik` (39), `eksplorator` (32).
Fan-out: `usluga` 30, `__main__` 19, `asystent` 15, `serwer` 12. Brak podpakietów; nazwy modułów po polsku z wyjątkiem ok. 20 angielskich.

## 5. Interfejs (przeglądarka) — jak działa
- Jedna strona `#/…` z routerem w `wspolne/trasy.js` i `widoki.js`; stan strony w globalnym obiekcie `app` (`stale.js`); odświeżanie co 5 s
  (`komunikacja.js`); widok budowany jako drzewo DOM z tekstów (`drzewo-dom.js`) i uzgadniany (`uzgadnianie.js`) z zachowaniem fokusu.
- Obszary serwera (26 w `rejestr-obszarow.js`): alarmy, procesor, pamięć, dyski, usługi, zadania, automatyzacje, kontenery, procesy,
  maszyny, sieć, połączenia, sesje Claude, kosz, kopie, aktualizacje, dostęp, uwierzytelnienia, konta, zapora, dzienniki, witryny,
  Danaco Too, trend, centrum napraw, naprawy. Każdy eksportuje `ocenaObszaruX(ctx)` i `trescX(ctx)`.
- Poza obszarami: pulpit, strona serwera, profil, logowanie, eksplorator + edytor (okno), terminal, kosz (okno), właściwości, uprawnienia,
  przywracanie kopii, poczta, odwiedziny, asystent (panel + okno + ustawienia 1 463 wierszy), Danaco Config (zakładka z ~25 kart `config-*`),
  repozytorium konfiguracji (`konfiguracja-*`), wydania, koszty, zlecenia, dostępy, hooki (część ładowana na żądanie przez `/api/pakiet`).
- CSS: `@layer aplikacja`, zmienne motywu, klasy z przedrostkiem komponentu (walidator `danaco-straznik-interfejsu` poza repozytorium);
  kolejność `<link>` w `index.html` jest znacząca (kaskada), co dokumentacja sama nazywa odtworzeniem dawnego jednego arkusza.
- Składanie: `skladanie_interfejsu.py` skleja CSS i moduły ES w jeden `<style>` i jeden `<script>`; CSP z `unsafe-inline`.

## 6. Testy i narzędzia
- `cd app && /usr/bin/python3 -m unittest discover -s testy -t .` (sekwencyjnie ok. 133 s na serwerze; `testy/rownolegle.py` równolegle).
- Testy przeglądarkowe: Playwright z atrapami API (`przegladarka/stub-*.cjs`), zrzuty ekranu, e2e ze staging.
- `ruff check app`: **12 błędów** w `main` (E741 ×2, F401 ×3, RUF100 ×4, E402, B017 ×2) — linter nie jest częścią bramki.
- `noqa`: 40; `except Exception/BaseException`: 65; jeden cudzy `TODO` (xterm).
- Wydania: `danaco-diagnostic-wydanie` (walidator interfejsu → testy → wersja → staging → produkcja → kontrola → rollback).

## 7. Reguły właściciela i konwencje (obowiązują audyt i naprawę)
- Całość po polsku: nazwy, komentarze, komunikaty, dokumentacja; identyfikatory bez ogonków. Angielskie nazwy modułów/funkcji to odstępstwo.
- Zakazane słowa w tekstach dla właściciela (decyzje Danaco Official): „silnik” (poza cudzymi nazwami Code CLI i rozpoznawaniem mowy),
  „brama”, „pośrednik” (17.10.2026); zamiast nich: „Code CLI”, „proxy kont modelu”, „proxy HTTP”, „broker stref”.
- Bez żargonu w tekstach interfejsu (`dokumentacja/danaco-code-cli-config/zrodla/zasady-prostego-jezyka.md`).
- Potwierdzenia bez przepisywania słów (R-08); każda naprawa przez okno skutków; naprawy tylko z serwera naprawczego (`serwer_akcji`).
- Każdy katalog ma `README.md` w układzie: Cel / Kto korzysta / Wykaz (tabela Plik, Rola, Kto tworzy, Trwały) / Sprzątanie.
- Commity po polsku, w stylu „Obszar: co zmieniono (powód)”.
- Program nie może dostać zależności spoza biblioteki standardowej Pythona (działa z `/usr/bin/python3` na serwerach).

## 8. Pierwsze spostrzeżenia (do zweryfikowania przez audyt)
1. Jeden płaski pakiet 182 modułów bez warstw: zbieracze stanu, akcje, HTTP, pliki, konfiguracja Code CLI, asystent, odwiedziny, poczta —
   wszystko obok siebie; granice domen widać tylko po przedrostkach nazw (`config_`, `odwiedziny_`, `asystent_`, `dostepy_`).
2. `serwer.py` i `usluga.py` jako centra wszystkiego (ok. 170 tras w jednej klasie, bóg-obiekt usługi z 25 polami).
3. Mieszanka języków w nazwach (`config_hooks` / `config_hooki_zainstalowane`, `costs`, `orders`, `releases`, `limits`, `accounts`, `validate_schema`,
   `read_documents`, `set_kill_switch`) — niezgodna z regułą „wszystko po polsku”.
4. `README.md` korzenia (258 KB) pełni rolę specyfikacji, kontraktu API, instrukcji i dziennika decyzji naraz.
5. Testy płasko w jednym katalogu (204 pliki), duże atrapy (`stub-api.cjs`), kolejność `<link>` w `index.html` jako ukryta zależność.
6. Lint nieczysty na `main`; brak `pyproject`/`package.json` w korzeniu; narzędzia (walidator interfejsu) leżą poza repozytorium.
7. Zakładka Danaco Config (33 moduły zaplecza + ~30 komponentów) to osobny produkt wrośnięty w diagnostykę.
