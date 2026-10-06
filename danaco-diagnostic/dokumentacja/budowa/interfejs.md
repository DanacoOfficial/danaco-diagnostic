# Budowa — obszar interfejs (weryfikacja i dokończenie)

Data: 04.10.2026. Worktree: `/danaco/cache/konta/admin/tmp/diagnostyka-dokonczenie/interfejs`.
Gałąź: `diagnostyka-dokonczenie-interfejs` (odgałęziona od `diagnostyka-dokonczenie` 12c79c4).
Ostatni commit: **8110878** „diagnostyka: audyt dostępności axe-core w teście strony w przeglądarce”.

## 1. Co zastałem

Obszar był w dużej mierze gotowy i poprawny. Pliki w zakresie: `app/szablon/index.html` (3620 wierszy,
HTML+CSS+JS w jednym pliku, bez zasobów zewnętrznych), `app/diagnostyka/strona.py` (generator z osadzaniem
stanu i polityką treści), `app/testy/test_strona.py` (19 testów), `app/testy/test_strona_przegladarka.py`
(Playwright, pomijany bez `DANACO_TESTY_PRZEGLADARKA=1`), `app/testy/przegladarka/{scenariusze,stub-api}.cjs`,
`app/testy/stan_probny.py`.

Stan wyjściowy testów: `219 OK, 2 pominięte` (pominięte: test przeglądarkowy i jeszcze jeden wolny test).

### Usterki znalezione w kodzie obszaru
Brak. Kod strony i generatora jest poprawny; renderowanie, osadzanie stanu, polityka treści, uzgadnianie
drzewa DOM, dymki (focus i hover), siatki z nawigacją strzałkami, okna akcji, tryby połączenia — wszystko
działa zgodnie z kontraktem i wymaganiami właściciela.

### Jedyna luka w weryfikacji (nie w kodzie)
Zatwierdzony test przeglądarkowy `scenariusze.cjs` NIE zawierał kontroli axe-core, mimo że dostępność bez
naruszeń axe to wiążące wymaganie właściciela (nr 2). Poprzednik sprawdził axe tylko w plikach roboczych
(`robocze/.../interfejs/t8-axe.cjs`), poza repozytorium — więc kryterium nie było weryfikowane powtarzalnie.

### Pomyłka konfiguracji mojej próby (NIE usterka kodu) — udokumentowana, bo może zmylić
Przy pierwszym uruchomieniu własnej instancji `GET /` zwracał 503 „stan-niegotowy”, a `index.html` nie
powstawał. Przyczyna: `Ustawienia.katalog_aplikacji = <wyjscie>/app`, więc usługa czyta szablon z
`<wyjscie>/app/szablon/index.html`. W mojej próbie nie było tam programu (instalator umieszcza go tam w
produkcji; poprzednik robił w swojej instancji dowiązanie `wyjscie/app/szablon/index.html`). Po dodaniu
dowiązania `wyjscie/app -> <worktree>/app` `GET /` = 200 `text/html`, a `index.html` zapisuje się w ≤60 s.
Dowód w dzienniku: `zrodlo=strona blad=FileNotFoundError ... wyjscie/app/szablon/index.html`. To pułapka
konfiguracji instancji próbnej, nie błąd generatora — `strona.wygeneruj` na żywym stanie daje poprawny HTML
(289 874 znaków).

## 2. Co zmieniłem

Zmiany wyłącznie w moim zakresie, dodatkowe (nic nie usunięto, nic z działającego kodu nie przepisano):

- `app/testy/przegladarka/scenariusze.cjs` — dodany `scenariuszDostepnosc`: wstrzykuje axe-core i sprawdza
  brak naruszeń WCAG (wcag2a/aa, wcag21a/aa, wcag22aa, best-practice) na stronie w motywie jasnym i ciemnym
  oraz w oknie potwierdzenia naprawy. Scenariusz pomija się łagodnie (komunikat `POMIN`), gdy biblioteki
  axe-core nie ma — nie wywraca testu tam, gdzie jej brak.
- `app/testy/test_strona_przegladarka.py` — ustawia zmienną `AXE_CORE` na ścieżkę `axe.min.js`, szukając jej
  w katalogu modułów Node (`axe-core/axe.min.js` lub `@axe-core/cli/node_modules/axe-core/axe.min.js`); gdy
  nie znajdzie, test działa jak dotąd (axe pominięty).

Commit: **8110878** (2 pliki, +49/-1).

## 3. Jak sprawdziłem (polecenia i wyniki)

- Pełny zestaw: `cd <worktree>/diagnostyka && PYTHONPYCACHEPREFIX=$TMPDIR/pycache /usr/bin/python3 -m unittest
  discover -s app/testy -t app` → **219 OK, 2 pominięte**.
- Test przeglądarkowy (zatwierdzony) z przeglądarką: `DANACO_TESTY_PRZEGLADARKA=1
  NODE_PATH=/danaco/programy/kod/node/lib/node_modules ... -m unittest ... test_strona_przegladarka.py` →
  **OK** (26,7 s). Procesy node/chromium: 22 przed i 22 po — bez pozostawionych procesów.
- Pominięcie bez przeglądarki: bez `DANACO_TESTY_PRZEGLADARKA` → `skipped`; komunikat wskazuje, jak włączyć.
- Bezpośredni przebieg `scenariusze.cjs` (stan próbny): **50 OK, 0 BŁĄD**, w tym nowe:
  `dostępność: strona w motywie jasnym/ciemnym bez naruszeń axe-core`, `dostępność: okno potwierdzenia
  naprawy bez naruszeń axe-core` — wszystkie OK.
- Własna instancja usługi (kod z worktree) na `127.0.0.1:18984`, ustawienia w
  `$TMPDIR/diagnostyka-proby/interfejs`, hasło próbne (kopia z instancji poprzednika; prawdziwego
  `/etc/danaco/haslo` nie czytałem):
  - nasłuch wyłącznie `127.0.0.1:18984` (`ss -ltnp`);
  - `GET /api/zdrowie` 200 (`akcje_mozliwe:true`), `GET /api/stan` i `/api/stan/lokalny` 200, wszystkie 12
    sekcji zebrane z żywego systemu (32 wątki, procesor ~16%, czas zbierania ~440 ms);
  - `GET /` 200 `text/html` z nagłówkiem `Content-Security-Policy: frame-ancestors 'none'`; nagłówki
    `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`;
  - `index.html` zapisany w katalogu wyjścia w ≤60 s (289 KB);
  - brak sekretów w `index.html`: wzorce `ghp_`, `xox-`, `AKIA[0-9A-Z]{12}`, `CLAUDE_CODE_OAUTH_TOKEN` = 0;
    27 trafień `sk-` to fałszywe trafienia z nazw klas CSS (`przyci`+`sk-`: `przycisk-glowny`,
    `przycisk-niebezpieczny` itp.).
- Zrzuty ekranu (Playwright, Chromium bez okna) w
  `/danaco/projekty/danaco-serwer-config/danaco-diagnostic/dokumentacja/dowody/interfejs/`:
  - `widok-pulpit-1366-jasny/ciemny`, `widok-tablet-820-jasny`, `widok-telefon-400-jasny/ciemny` — brak
    poziomego przewijania na każdej szerokości (szer. treści = szer. okna), axe **BEZ NARUSZEŃ** w każdym;
  - `okno-zakoncz-proces` (ryzyko średnie w kolorze, „Czy można cofnąć: Częściowo”, odliczanie, pole hasła
    z dymkiem), `okno-restart-serwera` (drugie potwierdzenie — pole nazwy serwera, ryzyko wysokie),
    `okno-pomocy` — axe BEZ NARUSZEŃ;
  - `proces-krytyczny-blokada` (wskaźnik blokady z wyjaśnieniem), `widok-bez-polaczenia` (baner z godziną
    stanu i „Naprawy są wyłączone”), `widok-na-zywo-usluga` (żywe dane z instancji 18984).
- Dostępność wskaźnika blokady z klawiatury (sprawdzone w przeglądarce): wskaźnik krytycznego procesu to
  `<span class="blokada">` bez `tabindex`, ale leży w komórce siatki z `tabindex="-1"` i własnym `data-opis`;
  fokus komórki (strzałkami w siatce) pokazuje dymek z pełnym powodem, a pełny powód jest też w tekście dla
  czytnika (`.tylko-czytnik`). Wymaganie nr 2 (opis dostępny z klawiatury) — spełnione.
- XSS: zatwierdzony `scenariuszDanychNiepelnychIZatrutych` wstrzykuje `<img onerror>` i `<script>` w nazwy
  procesów/usług i potwierdza, że dane są wyświetlane dosłownie (`window.__xss` niezdefiniowane, 0 obrazów,
  13 sekcji) — przechodzi.

## 4. Czego nie sprawdzono i dlaczego

- Pełnego wykonania akcji (`wykonaj` z prawdziwym hasłem) na żywej instancji — pełny przepływ akcji (puste
  hasło, złe hasło z nowym tokenem, sukces, blokada po 5 próbach, wygaśnięcie tokenu, utrata połączenia,
  odpowiedź nie-JSON, błąd 500) jest w zatwierdzonym `scenariuszOkienNaprawy` na wiernym serwerze próbnym i
  przechodzi; na instancji na żywo sprawdziłem tylko krok `przygotuj` (okno z opisem) bez wpisywania hasła.
- `restart-serwera` — zgodnie z planem tylko do kroku potwierdzenia i odrzucenia złej nazwy (bez wykonania).
- Dotyk na fizycznym urządzeniu — tylko emulacja; obsługa dotyku (dymek po dotknięciu) jest w kodzie i
  testach poprzednika.

## 5. Dla agenta końcowego

- Zmiany README, kontraktu ani plików spoza mojego obszaru NIE są potrzebne. Nie dotykałem `index.html`,
  `strona.py`, `test_strona.py`, `stan_probny.py` — są poprawne.
- Nowy audyt axe-core w teście przeglądarkowym działa, gdy dostępna jest biblioteka `axe-core`. Na nexusie
  jest ona pod `@axe-core/cli/node_modules/axe-core/axe.min.js` (wersja 4.13.0) w
  `/danaco/programy/kod/node/lib/node_modules`. Test Pythona wskazuje ją automatycznie przez `NODE_PATH`;
  bez biblioteki scenariusz axe pomija się łagodnie (test dalej przechodzi).
- Wdrożenie: `Ustawienia.katalog_aplikacji = <wyjscie>/app`, więc szablon MUSI być w
  `<wyjscie>/app/szablon/index.html` (instalator umieszcza tam program). To nie wymaga zmiany kodu —
  odnotowuję, bo przy ręcznym uruchomieniu usługi poza instalatorem trzeba o tym pamiętać.
- Obserwacje poza moim zakresem (do przekazania właściwym obszarom; NIE naprawiałem):
  - Na żywym nexusie wiele jednostek `run-pNNNN-iNNNN.service` w stanie „awaria” pokazuje się jako
    ostrzeżenia (11 szt. w próbie). To jednorazowe zakończone jednostki `systemd-run`; uzupełnienia kontraktu
    mówią „zakończone jednorazowe usługi systemowe pomijane”, a te zakończone błędem są pokazywane. Obszar
    `zbieranie-uslug`/`alarmy` — do rozważenia, czy to nie szum.
  - Dziennik usługi (jako root) notuje `zrodlo=siec.wireguard blad=PermissionError opis="[Errno 1] błąd
    netlink"` oraz `zrodlo=alarmy.uslugi blad=KeyError opis='jednostka'` i sporadyczny
    `zrodlo=uslugi blad=BladPolecenia ... systemctl nie odpowiedziało w ciągu 15 s`. Sekcje degradują się
    łagodnie (interfejs pokazuje komunikat po polsku), ale to usterki w obszarach `siec`, `alarmy`,
    `zbieranie-uslug` — poza interfejsem.

Po pracy zatrzymałem wszystkie swoje procesy: brak nasłuchu na `127.0.0.1:18984`, brak procesów instancji i
pomocniczych (potwierdzone `ss -ltnp` i `ps`). Pliki robocze w `$TMPDIR/diagnostyka-proby` (czyszczone
automatycznie).
