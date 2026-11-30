<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Zamknięcie zaległości — faza F-B1 (październik 2026)

## Metryka
| Pole | Wartość |
|---|---|
| Cel | wynik diagnoz i dowody zaległości Z01–Z11, Z15, Z40–Z43 z planu części B (program diagnostic) |
| Autor | agent wykonawczy części B (zlecenie koordynatora) |
| Data | 14.10.2026 |
| Gałąź | `naprawy-2026-10` (od `main` ef4994c) |
| Zakres | opis i dowody; kod zmian jest w commitach `Zxx: …` tej gałęzi |

Pozycje zapisane niżej mają po jednym wpisie; wpis podaje stan, dowód i (gdy dotyczy) to, co zostaje poza programem.

## Z15, Z43 — pamięć usługi na danaco-nexus (87,4 %)
**Stan 14.10.2026 ok. 09:50 UTC** (`systemctl show danaco-diagnostic -p MemoryCurrent -p MemoryMax`, `memory.stat` grupy kontrolnej):

| Serwer | MemoryCurrent | MemoryMax | Udział | z tego pamięć procesów (`anon`) | z tego pamięć podręczna plików (`file`) |
|---|---|---|---|---|---|
| danaco-nexus | 722 MB | 805 MB | 89,7 % | 113 MB (14 %) | 595 MB (82 %), prawie cała nieaktywna |
| danaco-server | 231 MB | 805 MB | 28,7 % | — | — |

**Przyczyna:** wysoki odczyt na danaco-nexus to pamięć podręczna plików naliczana do grupy kontrolnej usługi (odczyt dzienników i baz przez usługę), a nie pamięć procesu. Proces główny ma RSS 141 MB (`smaps_rollup`: anonimowa 110 MB). Jądro zwalnia tę pamięć samo przed limitem: `memory.events` ma `max 0`, `oom 0`, `oom_kill 0`. Odczyt `MemoryCurrent` bez odjęcia pamięci podręcznej wskazuje więc ryzyko, którego nie ma.

**Wniosek dla kontroli po wydaniu (F-B4):** próg ostrzeżenia i powrotu automatycznego liczyć od pamięci procesów (`anon` + jądro z `memory.stat`), nie od `MemoryCurrent`; pamięć podręczną plików pokazywać osobno.
**Poza programem:** `MemoryMax=768 MiB` w jednostce usługi jest ustawieniem serwera (repozytorium konfiguracji); zmiana limitu nie należy do tej fazy.

## Z09 — poczta wysyłkowa: nadawca
**Stan 14.10.2026:** nadawca ustalony — `noreply@danaco-group.pl` przez `mail.danaco-group.pl:587` (STARTTLS). Serwer poczty Stalwart działa na danaco-server (`danaco-mail-server.service` aktywna; nasłuch 25, 465, 587; API zarządzania 127.0.0.1:2580). Wysyła tylko serwer naprawczy; hasło nadawcy jest w pliku 0600 (`poczta.haslo`) w katalogu sekretów, wartość nie jest zapisana w repozytorium ani tutaj.
**Dowód:** `ss -Hltn` na danaco-server pokazuje porty 25, 465, 587 i 127.0.0.1:2580; `getent hosts mail.danaco-group.pl` → 193.70.46.37; `diagnostic-config/ustawienia-danaco-server.json` (klucz `poczta`). Dawny opis „Stalwart na danaco-system” w `rozbudowa.md` poprawiony.

## Z07 — pomiar czasu na stronie (`/_o.js`), faza 2
**Stan 14.10.2026, kontrola na żywo (bez logowania):**

| Witryna | `/_o.js` | Znacznik w stronie głównej |
|---|---|---|
| danaco-group.pl (przekierowanie na www) | 200, `text/javascript`, 11 393 B | tak (`<script src="/_o.js" defer>`) |
| danaco-lex.pl | 200, 11 393 B | tak |
| danaco-nexus.pl | 200, 11 393 B | tak |
| nexus.danaco-nexus.pl | 200, 11 393 B | tak (2 trafienia) |
| e-kancelaria.app | 200, 5 301 B (własny skrypt) | brak w HTML — ładowany po zgodzie na cookies analityczne (skrypt zaczyna się od komentarza o zgodzie) |

**Dowód z planu:** `curl -s -L https://danaco-group.pl/ | grep -c _o.js` → 1 (bez `-L` strona odpowiada 301 na adres z `www`).
**Nie sprawdzone:** odczyt pomiaru w statystykach obszaru „Strony” — wymaga zalogowanej sesji właściciela (przeglądanie statystyk jest za logowaniem). Wydania witryn są poza programem.

## Z08 — powiadomienie push na telefon: scenariusz odbioru
**Stan:** mechanizm jest wydany (Web Push, VAPID, osobny stan wysyłek od e-maila) i pokryty testami jednostkowymi (`test_powiadomienia_push.py`, `test_powiadomienia_alarmow.py`); odbioru na prawdziwym telefonie właściciela nikt nie sprawdził. Sprawdzić może tylko Danaco Official, bo wymaga urządzenia.

**Scenariusz odbioru (około 5 minut):**
1. Na telefonie otwórz `https://diagnostyka.danaco-group.pl`, zaloguj się (hasło i odcisk palca albo kod z e-maila).
2. iPhone (iOS 16.4 lub nowszy): „Udostępnij” → „Dodaj do ekranu początkowego”, otwórz aplikację z ekranu początkowego (w przeglądarce powiadomienia nie działają). Android (Chrome): menu → „Zainstaluj aplikację”.
3. W aplikacji: Profil → sekcja „Telefon i powiadomienia” → „Włącz powiadomienia na tym urządzeniu” → zezwól w oknie systemu.
4. Dotknij „Wyślij próbne powiadomienie”. **Oczekiwane:** w ciągu kilku sekund powiadomienie na ekranie blokady.
5. Dotknij powiadomienia. **Oczekiwane:** aplikacja otwiera się na stronie diagnostyki.
6. W liście urządzeń widać ten telefon; „Usuń” kasuje subskrypcję (kolejna próbka nie dociera).

**Potwierdzenie dla Danaco Official:** wynik kroków 4 i 5 (dotarło / nie dotarło, czas). Gdy nie dotarło: sprawdź, że urządzenie jest na liście (krok 6), a w dzienniku akcji nie ma błędu wysyłki. Dalszy kanał (Danaco Too) należy do części C.

## Z40 — odmowa zapisu instrukcji `console/kanal-glowny` (13.10, 22:13Z i 22:15Z)
**Przyczyna ustalona z dziennika akcji i stanu alarmów:** zapis przechodzi po stronie panelu (akcja `zapisz-zasob-konfiguracji` — „ok”), ale próba uruchomienia Code CLI po zmianie kończy się „Code CLI nie wysłał zdarzenia system/init”, więc panel cofa zmianę (odmowa `blad-wykonania`, poprzednia wersja zostaje). Ten sam objaw ma test wersji Code CLI 2.1.299 w staging (alarm krytyczny `config:wersje:niezaliczona:krytyczny` od 14.10 03:30Z): `console/kanal-glowny`, `danaco-official/agent-desktop`, `danaco-official/agent-terminal` — Code CLI w próbie nie wysyła `system/init`.
**Wniosek:** to nie błąd zapisu instrukcji w panelu, tylko niezaliczona próba uruchomienia Code CLI (wersja 2.1.299 / środowisko próby); panel zachowuje się zgodnie z założeniem (cofnięcie z komunikatem). Poprawka leży poza programem: w Code CLI albo w proxy kont modelu.
**Dowód:** `GET /api/akcje/dziennik` (22:13:03Z, 22:15:37Z), `GET /api/stan` (alarm `config:wersje:niezaliczona:krytyczny`). Zapis instrukcji z panelu odzyska działanie po wycofaniu przypięcia wersji albo naprawie próby; nie sprawdzono ponownym zapisem (zapis zmienia konfigurację miejsca).

## Z41 — „zmienione poza panelem” (13.10, 18:40Z)
**Przyczyna:** zapis konfiguracji miejsca jest wstrzymany, gdy w katalogu miejsca w repozytorium konfiguracji są niezatwierdzone zmiany z zewnątrz (odmowa `cel-niedozwolony`). **Zmiana w tej fazie:** komunikat odmowy wymienia pliki i rodzaj zmiany (do 5), więc właściciel widzi, czego dotyczy odmowa. **Zostaje:** przycisk „zatwierdź i zapisz” (zatwierdzenie cudzych zmian z poziomu panelu wraz z różnicami) — wymaga decyzji, czy panel ma zatwierdzać cudze zmiany w repozytorium konfiguracji, i testu przeglądarkowego na danaco-nexus.

## Z42 — `plik-zmieniony` 46× w 5 minut (13.10, 18:22–18:27Z)
**Dane z dziennika:** wszystkie 46 odmów to `pliki-zapisz` na danaco-nexus, z jednego adresu właściciela, na plikach repozytorium konfiguracji (`danaco-code-cli-config/danaco-official/{diagnostic-terminal,agent-desktop,admin-desktop}/tresc/*.md`; najczęściej `diagnostic-terminal/tresc/instrukcja.md` 17×, `agent-desktop/tresc/tozsamosc.md` 14×).
**Mechanizm:** wersja pliku do wykrywania konfliktu to `mtime-ctime-inode-rozmiar` (`eksplorator.wersja_pliku`); jakakolwiek zmiana pliku po otwarciu (także przez inną sesję agenta zapisującą instrukcje w tym samym repozytorium, a także operacje gita przepisujące plik z tą samą treścią) daje odmowę, a ponowne kliknięcie „Zapisz” bez ponownego otwarcia daje kolejną — stąd seria.
**Nie ustalono:** który proces zmieniał pliki w tych minutach (dziennik nie zapisuje autora zmiany pliku).
**Zostaje (propozycja):** (1) komunikat z różnicami między wersją otwartą a bieżącą i przycisk „Wczytaj bieżącą wersję” zamiast powtarzania zapisu; (2) wersja pliku repozytorium konfiguracji liczona z treści (skrót), żeby ponowny zapis tej samej treści nie dawał odmowy. Oba wymagają zmiany interfejsu i testu przeglądarkowego na danaco-nexus.

## Z35 — rozjazd klonów repozytorium konfiguracji
**Stan 14.10.2026:** HEAD repozytorium konfiguracji jest identyczny na obu serwerach: `04229a5f9b4a31e7893350b1de760e0b39b54c75` (`git rev-parse HEAD` na danaco-server i przez `ssh` na danaco-nexus), drzewa robocze czyste (`git status --short` puste). Rozjazdu nie ma — pozycja zamknięta odczytem.
**Zostaje:** `wdroz-konfiguracje-miejsca` prawdziwą drogą z panelu (wymaga zalogowanej sesji) i alarm rozjazdu — faza F-B6.

## Z10 — potwierdzenie przywracania do miejsc systemowych
**Zamknięta:** zastąpiona oknem skutków R-08 w commitach `943399f` i `2db3a0c` (oba w `main`).

## Z01 — przywracanie plików z kopii (etap 5): weryfikacja i staging
**Stan:** kod jest w `main` od 09.10 (`d43ff41`, `94a984c`), na produkcji działa sześć tras `POST /api/kopie/punkt/{stan,montuj,odmontuj,przywroc/podglad,przywroc,porownaj}`. Status w `rozbudowa.md` poprawiony (Z11).

**Pokrycie testami dziś:**
- jednostkowe `test_punkty_kopii.py` — 78 testów w dziewięciu klasach (polecenia agenta, tylko do odczytu, montowanie, sprzątanie po bezczynności, ochrona punktu, przywracanie z podglądem, porównanie, stan bez montowania, pętla usługi), na zastępczym wykonawcy `veeamconfig`;
- przeglądarkowe `scenariusze.cjs`, sekcja „Kopie zapasowe: restore points…” — 45 sprawdzeń „kopie: …” na atrapie API (lista punktów, uwaga o retencji, podgląd różnic, porównanie notatek, przywracanie z widoku pliku).

**Brakuje (stąd Z01 nie jest zamknięte):** scenariusza w teście staging (`testy/e2e/scenariusz.cjs`, dziś 42 sprawdzenia bez przywracania), który wykona prawdziwy ciąg: montowanie punktu → podgląd → przywrócenie pliku do katalogu próbnego → porównanie treści → odmontowanie. Projekt scenariusza:
1. usługa próbna (`usluga_probna.py`) podstawia wykonawcę `veeamconfig` zastępczym, który „montuje” punkt jako katalog w `<katalog_danych>/punkty-kopii/montaz/` z jednym plikiem i jego starszą wersją — bez dotykania prawdziwego agenta Veeam i bez `sudo`;
2. scenariusz woła przez zalogowaną stronę `POST /api/kopie/punkt/montuj`, `.../przywroc/podglad`, `.../przywroc` i sprawdza treść przywróconego pliku w `/tmp/danaco-e2e-<czas>`;
3. oczekiwana liczba sprawdzeń w `ostatni-test/dziennik.txt` = 42 + 5.
Scenariusza nie dopisano w tej fazie: test staging uruchamia się tylko w narzędziu wydania (Chromium, `sudo`, `systemd-run` — danaco-nexus), więc nie dało się go sprawdzić przed commitem, a nieprzetestowany scenariusz mógłby zatrzymać wydanie.
**Dowód z planu (`AD`: `punkt-przywroc` ok na obu serwerach):** nie wykonano — wymaga zalogowanej sesji właściciela i prawdziwego punktu kopii.
