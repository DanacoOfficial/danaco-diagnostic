# Raport obszaru zbieranie-systemu (wykonawca, 04.10.2026)

Gałąź: `diagnostyka-dokonczenie-zbieranie-systemu` (worktree `/danaco/cache/konta/admin/tmp/diagnostyka-dokonczenie/zbieranie-systemu`).
Ostatni commit: `58c4026`. Testy: 219 OK, 2 pominięte (przeglądarkowy i test hasła z prawdziwym modułem — oba poza tym obszarem).
Zakres: `kontekst, ustawienia, pliki, system, procesy, oczyszczanie, sesje, kosz, trend` + `diagnostic-config/ustawienia-danaco-*.json` i ich testy.

## 1. Co zastałem

Kod obszaru był napisany i zasadniczo poprawny. Weryfikacja na żywych danych obu serwerów potwierdziła trafność
wszystkich sekcji. Znaleziona jedna usterka spójności (port) wymagająca zmiany; reszta to zgodności potwierdzone dowodami.

### Usterka: rozjazd portu repozytorium vs wdrożenie
- Dowód: `ss -ltnp` na nexusie — usługa nasłuchuje na `127.0.0.1:9180` i `10.77.0.2:9180`; na danaco-server `127.0.0.1:9180` i `10.77.0.1:9180`.
- Dowód: reguła UFW `/etc/ufw/user.rules` — `allow tcp 9180 ... in_wg-danaco` (komentarz hex = „danaco-diagnostyka”).
- Dowód: wdrożony `app/diagnostyka/ustawienia.py` i `diagnostic-config/*.json` mają 9180.
- Przyczyna (z dziennika `journalctl -t danaco-diagnostyka`): usługa produkcyjna startowała 03.10 o 15:57–16:03 UTC na porcie 8960, a o 23:03 UTC została przestawiona na 9180 — już po zakończeniu orkiestracji (16:25 UTC), więc była to świadoma decyzja operatora, nie artefakt budowy. Repozytorium pozostało na 8960 (potwierdza to też rozdz. „Do zrobienia” w `diagnostyka/README.md`, pkt 1: „Ujednolicić repozytorium z wdrożeniem”).
- Decyzja: ujednoliciłem repozytorium „z tym, co ma działać” = 9180 (zgodnie z poleceniem zadania).

## 2. Co zmieniłem (commit 58c4026)

- `app/diagnostyka/ustawienia.py`: domyślny `port` 8960 → 9180 (pole dataclass i domyślna w `z_slownika`), domyślne `adresy_strony` → `http://127.0.0.1:9180`.
- `diagnostic-config/ustawienia-danaco-nexus.json`, `ustawienia-danaco-server.json`: `port` i wszystkie `adresy_strony` oraz adresy `sasiedzi` 8960 → 9180 (teraz zgodne co do wartości z plikami wdrożonymi w katalogu wyjścia obu serwerów).
- `app/testy/test_ustawienia.py`: asercja domyślnego portu 8960 → 9180 (jedyny test, który łamała zmiana; pozostałe 8960 w testach to jawne wartości w ustawieniach próbnych, nie wartości domyślne — bez zmian).

Zmiana minimalna i celowa; brak zmian w innych modułach — nie były potrzebne.

## 3. Jak sprawdziłem (polecenia i wyniki)

Instancja/odczyt: jednorazowy `python3 -m diagnostyka --ustawienia <proba> stan` z pakietu tej gałęzi; na żywym `/proc`, bez nasłuchu. Porównanie z narzędziami systemowymi.

### danaco-nexus (703 procesy — przypadek złożony)
- Pamięć: `razem_b` = `free -b` total (134647836672) co do bajta; `podreczna_b` = Buffers+Cached+SReclaimable = 120922677248 vs `free` buff/cache 120923770880 w tej samej chwili (różnica < 2 MB = dryf); swap, dostępne — zgodne.
- Procesor/PSI: parser `_psi` identyczny z surowym `/proc/pressure/*` (np. memory some/full avg10 0.71/0.71, io some/full avg10 26.61/26.01). Wcześniejszy pozorny rozjazd (1,11 vs 0,02) to wyłącznie dryf między próbkami.
- Dyski: `/` 50,5% vs `df` 62%→Use% liczy z rezerwą; moje `uzyte/(uzyte+wolne)` daje 50,5% (df bez rezerwy ~51%); `/danaco` 80,3% vs 81%, inody 14,6% vs 15% — zgodne; `/boot/efi` (vfat) inody `null` obsłużone.
- Procesy: `liczba` 701 vs żywe 694–703 (dryf); zombie `setup.sh` (PID 544240, rodzic `minio` PID 544015, kontener `nexus-minio-1`) — wykryty, `rodzic.skutek` = „zakończenie zatrzyma cały kontener”, `rodzic.akcje` = `[zakoncz-proces]`, sam zombie `akcje` = `[]`. Zgodne z kontraktem 4.4 i wymaganiem właściciela.
- Grupy pamięci: `stan.py` scala je pod `pamiec.grupy` (40), `pamiec.najwieksze` (30), `pamiec.najwieksze_swap`, `procesor.najwiecej` (10) — zgodnie z kontraktem i `uzupelnienia-api.md`; wartości sum PSS sensowne (np. `session-13409.scope` 45 procesów, 2771 MB).
- Sieroty (pozytywny test na żywo): `sleep` z usuniętym katalogiem roboczym (`cwd` = „… (deleted)”, w `session-*.scope`) sklasyfikowany jako sierota, powód „Katalog roboczy procesu został usunięty…”, `akcje` = `[zakoncz-proces]`, `ryzyko` = niskie. Cel testowy zabity po teście.
- Koszt CPU próbki: 450 ms (user+sys) przy 703 procesach, czas rzeczywisty 380 ms — poniżej celu 0,5 s/10 s.

### Oczyszczanie sekretów (wymaganie właściciela)
- W żywym `stan.json` nexusa: 0 trafień wzorców `CLAUDE_CODE_OAUTH_TOKEN|sk-…|gh[pousr]_…|AKIA…|eyJ….…` (grep). Jednocześnie 7 procesów ma `CLAUDE_CODE_OAUTH_TOKEN` w `environ` — sekret istnieje, ale nie przecieka (czytane tylko 4 nazwane zmienne). Maskowanie działa: w jedynym poleceniu z sekretem widać `… --token-file •••`.

### danaco-server (409 procesów — przypadek prosty, przez `ssh danaco-server`)
- Pakiet skopiowany do `$TMPDIR` danaco-server, `stan` uruchomiony lokalnie, katalog testowy usunięty po pracy.
- Pamięć razem = `free` total (67007164416) co do bajta; dyski `/` 61,8% vs `df` 62%, `/danaco` 69,0% vs 69%, inody 72,6% vs 73%; `liczba` procesów 409 = żywe 409 (dokładnie); brak zombie/sierot (zgodne z rozpoznaniem).
- `maszyny` = `{dostepne:false, powod:"Ten serwer nie obsługuje maszyn wirtualnych…"}`, `sesje.claude` = `[]`, `sesje.katalogi` = `[]` — brak stref i brak `/danaco/sesje` obsłużone łagodnie, bez błędu.
- Kosz (moja zmieniona `kosz.py`): uruchomiony jako **root** (jak usługa) daje `rozmiar_b` = 13045239258 — **co do bajta** równy `sudo du -sb /danaco/kosz`. `wpisy` = 526 (wpisy najwyższego poziomu z prefiksem czasu; `find`-em całego drzewa 628, bo zagnieżdżone w już policzonych nie są liczone podwójnie — zgodne z projektem). `najstarszy` 2026-09-27 zgodny z nazwami w koszu. Uwaga: uruchomiony jako admin (nie root) zaniża rozmiar o nieczytelne poddrzewa root (9,96 GB) — usługa działa jako root, więc produkcyjnie jest dokładna.

### Spójność klasyfikacji z akcje.py (polecenie zadania)
- `akcje.py` (`_znajdz_proces`, linie 258–269) waliduje `zakoncz-proces` wyłącznie przez `procesy.ocen_zakonczenie` i odrzuca tylko gdy `not ocena.dozwolone`. To ta sama funkcja, która w `procesy.py` ustawia pola `akcje`/`blokada`/`krytyczny`. **Brak rozjazdu kodu** między polem `akcje` w stanie a walidacją akcji.
- Procesy krytyczne blokowane (potwierdzone testami `test_procesy.py` i na żywo): PID 1, wątki jądra, własna usługa diagnostyki i jej przodkowie, usługi chronione (`ssh/sshd/docker/containerd/systemd-*` → m.in. `systemd-journald`), aktywna sesja Claude. Każdy proces ma w stanie albo `akcje:[zakoncz-proces]`, albo `blokada` z pełnym zdaniem — zgodnie z wymaganiem właściciela nr 1.

Pełny zestaw testów po zmianie: `cd diagnostyka && PYTHONPYCACHEPREFIX=$TMPDIR/pycache /usr/bin/python3 -m unittest discover -s app/testy -t app` → 219 OK, 2 pominięte.

## 4. Czego nie sprawdzono i dlaczego

- Akcja `zakoncz-proces` z hasłem i tokenem (pełny przepływ API) — to obszar `usluga-i-akcje`/`strona`; tu zweryfikowano jedynie dane wejściowe (pola procesu) i spójność walidacji.
- Monitoring sieci (`siec.monitoring_sieci`) — poza obszarem (siec.py w `zbieranie-uslug`).
- „Wiszące” (stan D) na żywo pokazywały wyłącznie moje własne, chwilowe procesy `grep` — w jednorazowym poleceniu `stan` dwie próbki dzieli 1 s, nie 10 s; w usłudze interwał próbki to 10 s (zgodnie z kontraktem), więc klasyfikacja ≥10 s jest spełniona dopiero w usłudze. To cecha polecenia CLI `stan` (`__main__`, obszar `usluga-i-akcje`), nie usterka.

## 5. Dla agenta końcowego

- **Kontrakt i plan (do odczytu, nie zmieniałem):** `wspolne/kontrakt.md` (rozdz. 1, 2, 5) i `plan.md` nadal mówią o porcie **8960**. Repozytorium i wdrożenie są teraz na **9180**. Zaktualizuj kontrakt/plan do 9180 (pole „Port”, `adresy_strony`, reguła UFW, rozdz. 8 API) przy domykaniu.
- **README.md programu (obszar `zbieranie-uslug`, nie zmieniałem):** zawiera 8960 w opisie (wiersze ~33, 86, 104, 118, 224) oraz w rozdz. „Stan i API”. Wymaga ujednolicenia na 9180 przez właściciela tego pliku. Punkt „Ujednolicić repozytorium z wdrożeniem” z README jest w tej części spełniony (`diagnostic-config/` i domyślne w kodzie = 9180).
- **Rozbieżność kontrakt vs wymaganie właściciela nr 1 (opisuję, nie zmieniam):** kontrakt rozdz. 6 ogranicza `zakoncz-proces` do „sieroty/zapomniane/zatrzymane/rodzic zombie”. Wymaganie właściciela nr 1 rozszerza to na **każdy** proces niekrytyczny. Kod (zarówno `procesy.ocen_zakonczenie`, jak i `akcje.py`) realizuje wymaganie właściciela — są spójne między sobą. Zaktualizuj tekst kontraktu rozdz. 6, by nie wprowadzał w błąd.
- **Obserwacja spoza zakresu (sasiedzi.py, obszar `usluga-i-akcje`):** w dzienniku obu serwerów co ~15 s pojawiają się pary `pam_unix runuser … user admin` — zbieranie stanu sąsiada idzie prawdopodobnie drogą zapasową SSH (`runuser -u admin ssh`) mimo działającego WireGuard (9180 nasłuchuje na adresie WG). Warto sprawdzić kolejność dróg w `sasiedzi.py` (najpierw HTTP po WG, potem SSH), by nie zaśmiecać dziennika.
- **Wdrożenie:** wartości w `diagnostic-config/ustawienia-danaco-*.json` są zgodne z już wdrożonymi; ponowna instalacja nie zmieni portu. Kroków wdrożeniowych nie wykonywałem (zakaz dotykania produkcji).
- **Ryzyka:** brak po mojej stronie. Zmiana portu jest wyłącznie zrównaniem repozytorium z działającym stanem.
