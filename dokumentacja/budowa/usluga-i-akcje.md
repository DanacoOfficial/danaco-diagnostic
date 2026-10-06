# Obszar usluga-i-akcje — weryfikacja i dokończenie

Worktree: `/danaco/cache/konta/admin/tmp/diagnostyka-dokonczenie/usluga-i-akcje/diagnostyka`
Gałąź: `diagnostyka-dokonczenie-usluga-i-akcje` (od `diagnostyka-dokonczenie` 12c79c4)
Ostatni commit: `5c6bc0a`. Testy: 230 OK (2 pominięte).

## Co zastałem

Kod obszaru (`serwer.py`, `uwierzytelnianie.py`, `akcje.py`, `sasiedzi.py`, `dziennik.py`, `stan.py`,
`usluga.py`, `sprawdzenie.py`, `__main__.py`) jest kompletny, zgodny z kontraktem i dodatkowymi wymaganiami
właściciela, bez atrap i cichego połykania wyjątków. Punkt wyjścia: 219 testów OK. Znalezione sprawy:

1. **Hałas `runuser` w dzienniku (potwierdzony dowodem).** Usługa produkcyjna (PID 4151414) nasłuchuje na
   `127.0.0.1:9180` i `10.77.0.2:9180` i co 15 s zostawia w dzienniku parę wpisów
   `pam_unix(runuser:session): session opened/closed for user admin`.
   Dowód: `journalctl -u danaco-diagnostyka.service` — wpisy co 15 s.
   **Przyczyna źródłowa:** interfejs `wg-danaco` nie istnieje (`ip addr show wg-danaco` → „does not exist”,
   brak adresów 10.77.x, polecenie `wg` niezainstalowane — WireGuard nie został jeszcze postawiony przez zespół
   siec-i-haslo). Przez `IP_FREEBIND` usługa poprawnie dowiązuje `10.77.0.2:9180`, ale nikt nie dociera do tego
   adresu, a HTTP do sąsiada `10.77.0.1:9180` nie ma trasy. Kod poprawnie próbuje najpierw HTTP
   (`_stan_przez_http`), ono zawodzi i spada na jedyną działającą drogę — SSH (`_stan_przez_ssh`), które przez
   `runuser` otwiera sesję PAM co odpytanie. Dowód HTTP: `GET http://10.77.0.1:9180/api/zdrowie` i
   `…10.77.0.2:9180…` → timeout; `GET http://127.0.0.1:9180/api/zdrowie` → OK. Czyli to nie błąd preferencji dróg
   (HTTP jest już pierwsze), lecz skutek braku WG; problemem jest hałas PAM z `runuser`.

2. **Brak testów jednostkowych modułu `sasiedzi.py`.** Droga SSH (`_stan_przez_ssh`, `_polecenie_przez_ssh`) nie
   była pokryta żadnym testem (jedynie droga HTTP w `test_usluga.TestDwochSerwerow`).

3. **Drobny nieporządek w `test_usluga.py`.** Klasa `TestZatrzymaniaSygnalem` była zdefiniowana za blokiem
   `if __name__ == "__main__"`. Pod `discover` działa, ale łamie konwencję.

## Co zmieniłem

- `app/diagnostyka/sasiedzi.py` (commit `d881b95`): zapasową drogę SSH uruchamiam przez
  `setpriv --reuid <konto> --regid <konto> --init-groups ssh …` zamiast `runuser -u <konto> -- ssh …`
  (nowa funkcja `ssh_jako`). `setpriv` zmienia tożsamość procesu bez otwierania sesji PAM, więc znika hałas
  `pam_unix`. HTTP przez WG pozostaje drogą pierwszą; SSH to nadal tylko zapas. Zmiana dotyczy obu wywołań
  (pobranie stanu sąsiada i przekazanie podpisanego polecenia).
- `app/testy/test_sasiedzi.py` (commit `d881b95`, nowy plik, 11 testów): wybór drogi HTTP vs SSH, utrwalenie
  użycia `setpriv` (brak `runuser`), obie drogi zawodzą, niepasujący serwer w odpowiedzi SSH, brak aliasu,
  odporność pętli na błąd, przekazanie polecenia drogą SSH i timeout.
- `app/testy/test_usluga.py` (commit `5c6bc0a`): przeniesiony strażnik `__main__` na koniec pliku.

## Jak sprawdziłem

**Naprawa SSH (na żywo, konto admin):**
- `setpriv --reuid admin --regid admin --init-groups ssh -G danaco-server` → `user admin`,
  `identityfile ~/.ssh/serwery_ed25519` (ta sama tożsamość co `runuser`).
- `setpriv … id` nie zostawia wpisu `pam_unix`, `runuser -u admin -- id` zostawia (porównanie w dzienniku).
- Z minimalnym środowiskiem usługi (bez `HOME`):
  `env -i LC_ALL=C PATH=… setpriv … ssh … danaco-server true` → kod 0;
  `… ssh … danaco-server "cat /run/danaco-diagnostyka/stan.json"` → zwraca stan danaco-server (serwer=danaco-server).

**Akcje na własnej instancji próbnej** (port `127.0.0.1:18983`, hasło próbne, katalog
`$TMPDIR/diagnostyka-proby/usluga-i-akcje`, nasłuch potwierdzony `ss` — tylko `127.0.0.1:18983`):
- Brak sekretów w `GET /api/stan` (72 KB; wzorce `CLAUDE_CODE_OAUTH_TOKEN`, `sk-`, `ghp_`, `xox`, `AKIA`,
  `BEGIN`, `skrot`, `sol` — brak trafień).
- `przygotuj` dla wszystkich akcji ma komplet pól wymagania nr 2: `opis`, `skutek`, `ostrzezenia`, `ryzyko`
  (niskie/srednie/wysokie), `ryzyko_opis`, `odwracalne` (tak/nie/czesciowo), `cofniecie`, `szczegoly`,
  `potwierdzenie_dodatkowe`, `wygasa_s`=120.
- Odmowy: obce `Origin` → 403 `zrodlo-niedozwolone`; brak hasła → 400 `zle-zadanie`; zmyślony/zużyty token → 403
  `token-niewazny`; nieznana akcja → 400 `akcja-nieznana`; wstrzyknięcia (`pid` tekst/ujemny, `start` nie-cyfry,
  nadmiarowe pole, `jednostka` ze średnikiem/`.timer`/`../`) → 400 `zle-zadanie`; `ssh.service` → 409
  `cel-niedozwolony`; PID 1 → 409 `cel-niedozwolony` („To pierwszy proces systemu (systemd)…”).
- Wymaganie nr 1: zwykły, świeży proces z żywym rodzicem (nie sierota/zombie) daje się zakończyć pojedynczo
  (ryzyko `srednie`, SIGTERM, kod dziecka −15). Sierota (usunięty katalog roboczy) — ryzyko `niskie`, zakończony.
  Procesy krytyczne mają `blokada` z wyjaśnieniem (`ocen_zakonczenie`: PID 1, wątek jądra/PID 2, własna usługa,
  usługa chroniona, aktywna sesja Claude; zombie → akcja na rodzicu).
- `restart-uslugi` na jednostce `systemd-run` o unikalnej nazwie (`danaco-proba-*.service`) → „została
  zrestartowana i działa”.
- `zwolnij-pamiec-podreczna` (raz, prawdziwe `drop_caches=3`): „było 77,0 GiB, jest 48,1 GiB”.
- `restart-serwera`: ryzyko `wysokie`, `potwierdzenie_dodatkowe.wpisz`=`danaco-nexus`; przy złym potwierdzeniu →
  400 `potwierdzenie-niezgodne`, `systemctl list-jobs` bez zaplanowanego restartu (reboot NIE wykonany).
- Limit prób: 5 błędnych haseł z jednego adresu → 6. i 7. próba 429 `za-duzo-prob` z polem `odblokowanie` (ISO).
- Dziennik: `journalctl -t danaco-diagnostyka` ma wpisy `przygotuj`/`haslo`/`za-duzo-prob` (błędne hasło na
  poziomie ostrzeżenia), `logs/akcje-RRRR-MM.jsonl` ma odpowiadające wpisy. Zero wystąpień hasła w dzienniku i
  pliku.
- Polecenia podpisane między serwerami (HMAC, okno 30 s, nonce, ochrona przed powtórzeniem, odbiór tylko od
  serwera naprawczego) oraz dwie usługi po HTTP — pokryte testami (`test_uwierzytelnianie`, `test_akcje`,
  `test_serwer.TestPoleceniaWewnetrznych`, `test_usluga.TestDwochSerwerow`).
- Pełny zestaw: `cd … && PYTHONPYCACHEPREFIX=$TMPDIR/pycache /usr/bin/python3 -m unittest discover -s app/testy
  -t app` → Ran 230 tests, OK (skipped=2).
- Po pracy instancja próbna zatrzymana: brak procesu, port 18983 zamknięty, brak pozostałych celów
  (`pgrep`, `ss`, brak jednostek `danaco-proba-*`).

## Czego nie sprawdzono i dlaczego

- Nie dotykałem wdrożenia produkcyjnego (usługa, `/etc/*`, `/danaco/wymiana/.../diagnostyka`, instalator na
  prawdziwych ścieżkach) — zgodnie z zasadami; wdrożenie należy do agenta końcowego.
- `zatrzymaj-maszyne` na żywej maszynie — niewymagane w tym obszarze (walidacja i wykonanie pokryte
  `test_akcje.TestMaszyn`); uruchamianie prawdziwej strefy pominąłem, by nie ruszać cudzych maszyn.
- Realnej drogi HTTP między serwerami przez WireGuard nie dało się sprawdzić — `wg-danaco` jeszcze nie istnieje
  (sprawdzone odczytem). Logikę wyboru HTTP→SSH pokrywa `test_sasiedzi`.
- `wg` (narzędzie WireGuard) nie jest zainstalowane; nie instalowałem (strażnik pakietów, poza zakresem).

## Dla agenta końcowego

1. **Zmiana mechanizmu SSH wymaga aktualizacji dokumentów (nie moich plików).**
   - Kontrakt `wspolne/kontrakt.md` rozdz. 7 opisuje drogę zapasową jako
     `runuser -u admin -- ssh …`. Po tej naprawie jest to
     `setpriv --reuid admin --regid admin --init-groups ssh …`. Uzasadnienie: `runuser` otwiera sesję PAM i
     zaśmieca dziennik co 15 s; `setpriv` daje tę samą tożsamość bez sesji PAM. Zaktualizuj opis w kontrakcie
     i w `README.md` programu (rozdział „Stan i API”/opis dróg między serwerami), jeśli wspomina `runuser`.
   - Wymaga to obecności `setpriv` (pakiet `util-linux`, standardowo jest) na obu serwerach. Jednostka usługi
     działa jako root bez `NoNewPrivileges`/ograniczeń capabilities — sprawdzone w szablonie; `setpriv` potrzebuje
     CAP_SETUID/SETGID (root ma). Jeśli ktoś doda `NoNewPrivileges=yes`, zepsuje to i `setpriv`, i `runuser`.

2. **Rozjazd wdrożenia (do naprawy przy wdrożeniu).** Usługa produkcyjna działa na porcie **9180**, a repozytorium
   i kontrakt mówią **8960**; we wdrożeniu jest plik `app/WERSJA`, którego nie ma w repo, a wdrożony kod nie
   zawiera zmian z `12c79c4`. Agent końcowy powinien wdrożyć spójny kod i ustawienia (port, `adresy_strony`,
   `nasluch`, `sasiedzi[].adresy`) — rozbieżność portu między nasłuchem a adresem sąsiada sama w sobie zepsułaby
   drogę HTTP nawet po postawieniu WG.

3. **WireGuard warunkuje drogę HTTP.** Dopóki `wg-danaco` nie istnieje, sąsiad jest odpytywany wyłącznie przez
   SSH (teraz już bez hałasu PAM). Po postawieniu WG przez zespół siec-i-haslo droga HTTP włączy się sama przy
   najbliższym odpytaniu (co 15 s), bez zmian w kodzie. Warto wtedy potwierdzić
   `GET http://10.77.0.1:<port>/api/stan/lokalny` z nexusa i w sekcji sieci `droga: wireguard`.

4. **`zwolnij-pamiec-podreczna` bywa wolne.** Na nexusie (ok. 107 GiB cache) zapis `drop_caches=3` trwał
   kilkadziesiąt sekund (dłużej niż typowy timeout przeglądarki ~20 s); sama akcja kończy się poprawnie, a serwer
   HTTP znosi rozłączenie klienta (`BrokenPipeError` łapany). Obszar `strona`/agent końcowy: ta jedna akcja
   potrzebuje hojnego (albo braku) limitu po stronie strony i wyraźnego stanu „w toku”.
