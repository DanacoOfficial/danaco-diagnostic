# Raport budowy: nowy interfejs danaco-diagnostic

| Pole | Wartość |
|---|---|
| Gałąź | `danaco-diagnostic-interfejs` (od `main` `5a35fca`), worktree `/danaco/cache/konta/admin/tmp/danaco-diagnostic-interfejs/glowny` |
| Commity | `4fb11e8` (teksty redaktora, scalone jako fast-forward), `39bb84a` (pola stanu), `700856a` (nowy interfejs) |
| Testy | `unittest`: 287 testów, OK (pominięte 2: przeglądarkowy bez zmiennej i `test_wireguard` wymagający roota); test przeglądarkowy (`DANACO_TESTY_PRZEGLADARKA=1 … -p test_strona_przegladarka.py`): OK, 118 sprawdzeń |
| Rozmiar `index.html` | 696 753 B ze stanem próbnym; 697 503 B z dzisiejszym stanem produkcyjnym (bez nowych pól, szacunkowo +25–45 KB po wdrożeniu); limit 1 200 000 B |
| Zrzuty | `dokumentacja/interfejs/zrzuty/{pulpit,serwer,procesy,szczegoly-procesu,uslugi,okno-naprawy}-{400,1366,1920}-{jasny,ciemny}.png` (36 plików) |
| Data | 04.10.2026 |

## Co zrobione

### Strona (`app/szablon/index.html`, przebudowana w całości)
- **Podstrony z adresem `#`**: pulpit `#/`, serwer, 13 obszarów (kolejność ze specyfikacji 4.3; pamięć z podwidokami
  `grupy`, `procesy`, `swap`), szczegóły procesu, usługi, kontenera, maszyny, sesji Claude, alarmu i grupy pamięci, pomoc
  z pięcioma rozdziałami, „Nie ma takiej strony”. Każde przejście to prawdziwy link `<a href="#/…">`.
- **Historia**: każdy wpis historii trzyma w `history.state` przewinięcie, filtry i stan „Pokaż więcej” (zapis
  `replaceState` bez adresu, więc działa z `file://`). „Wstecz” i „naprzód” przywracają je dokładnie. Okruszki na każdej
  podstronie, link „Wróć” na szczegółach (cofa historię albo prowadzi do listy, gdy szczegóły były wejściem).
  Po przejściu fokus trafia na `h1`, a czytnik ekranu dostaje ogłoszenie „Otwarto: …”.
- **Przejścia**: wejście głębiej, wstecz i obok (240 ms), wyłączone przy `prefers-reduced-motion`; odświeżenie co 5 s
  uzgadnia drzewo bez animacji, bez zabierania fokusu i bez zwijania list.
- **Liczby obszaru na górze** (rząd statystyk w stylu `.statblock` witryny), część z nich to linki do obszaru albo filtra.
- **„Pokaż więcej”**: 10 + 20 (usługi i kontenery 15 + 25, połączenia sieciowe 6 + 20), „Pokaż wszystkie (N)”,
  „Zwiń listę”, licznik „Widoczne 10 z 45 pozycji”, fokus na pierwszym nowym wierszu.
- **Tabele bez przycinania**: kolumny P1–P4 chowane według szerokości tabeli (container queries), kolumna „Działanie”
  zawsze widoczna, poniżej 560 px wiersze stają się kartami; druga linia komórki (PID i polecenie, opis usługi) nie
  wyznacza szerokości tabeli (`width: 0; min-width: 100%`), pełna treść jest w dymku i na stronie szczegółów.
  Nawigacja strzałkami pomija ukryte komórki.
- **Wygląd danaco-group.pl**: tokeny z `styles.css` (prymitywy pod nazwami witryny, semantyka po polsku), biały papier,
  kremowe pasmo nagłówka strony ze znakiem wodnym szewronu na pulpicie, karta „W skrócie”, złoty nadtytuł z kreską,
  granatowe przyciski bez zaokrągleń, szewron » na kafelkach (żółty po najechaniu), granatowa stopka z białym logo,
  okrągłe przyciski ikon 44 px w nagłówku, kreska aktywnej zakładki. Motyw ciemny na ciemnych tokenach witryny.
  Kroje Plus Jakarta Sans, Manrope i DM Sans (oba podzbiory, polskie znaki) osadzone jako `data:`.
- **Teksty**: wszystkie pozycje z `teksty-strony.md` (dymki `OPISY`, nagłówki kolumn, puste listy, okno naprawy,
  pomoc, stopka, baner); słowa „awaria” nie ma na żadnej trasie (sprawdza to scenariusz).
- **Zachowane**: osadzony stan i praca z `file://`, połączenie i odświeżanie, baner połączenia, okno naprawy (fazy,
  odliczanie, ponowienie po złym haśle, blokada, restart serwera z nazwą), blokady procesów chronionych, dymki z
  klawiatury, budowanie DOM wyłącznie przez `h()`/`s()` (dane jako tekst, bez `innerHTML`), motyw w `localStorage`.
- **Historia napraw**: `GET /api/akcje/dziennik` na pulpicie („Ostatnie naprawy”, 5 wpisów) i w obszarze Naprawy
  (10 + 20), co 60 s, gdy widok jest otwarty; bez połączenia zdanie z wyjaśnieniem.

### Generator i zasoby
- `app/szablon/zasoby/` (z `README.md`): 6 plików `.woff2`, licencje OFL trzech krojów, logo w dwóch motywach,
  znak 64 px (ikona karty), szewron z witryny.
- `strona.py`: `wstaw_zasoby()` zamienia `zasob:<plik>` na `data:` przed liczeniem skrótu stylu (pamięć podręczna
  w procesie po ścieżce, rozmiarze i czasie zmiany; brak pliku → `ValueError` „brak zasobu …”); polityka: `font-src data:`.

### Dane (`39bb84a`, kontrakt wersji 1, uzupełnienie)
- Proces: `polecenie_pelne` (do 1000 znaków, zamaskowane), `katalog_roboczy`, `ppid`, `rodzic_nazwa`, `watki`, `potomne`,
  `cpu_10min_proc`, `rola`, `blokada_rodzaj`; sesja Claude: `blokada_rodzaj`; grupa pamięci: `procesy_lista` (do 5).
- Usługa: `wynik`, `kod_wyjscia`, `sygnal`, `uruchomiono`, `zakonczono`, `wyzwalacze`, `typ`, `restart_polityka`
  (te same wywołanie `systemctl show`, dopisane właściwości `ExecMain*` i `Restart`).
- Kontener: `porty`, `restart_polityka`, `utworzono`, `oom`, `blad` (zamaskowany), `polecenie` (zamaskowane, do 300 znaków).
- Alarm: `id` (`obszar:klucz:poziom`) i `rada` dla każdej reguły.
- Testy nowych pól w `test_procesy`, `test_uslugi`, `test_kontenery`, `test_alarmy`, `test_oczyszczanie`; stan próbny
  uzupełniony (45 procesów, polecenie ponad 900 znaków, usługa z timerem i kodem wyjścia, kontener z portami, alarmy z `id` i `rada`,
  25 usług). Opis pól w `README.md`, rozdział „Stan i API”.

### Testy przeglądarkowe (przepisane)
13 scenariuszy, 118 sprawdzeń: stan z pliku; 30 tras z pliku i na żywo (tytuł, brak surowych wartości, brak słowa „awaria”,
brak naruszeń CSP); przejścia, okruszki, fokus, „wstecz” ×3 z przywróceniem przewinięcia, filtra i liczby wierszy,
„naprzód”, „Wróć”; ograniczony ruch; „Pokaż więcej” 10 → 30 → 45 → 10 i odporność na odświeżenie; układ 400, 820, 1366
i 1920 px w obu motywach (brak poziomego przewijania, brak przyciętych komórek, kolumna działań w tabeli, karty przy
400 px) na 9 trasach; kroje (oba podzbiory wczytane); dymki i rejestr opisów, siatka, menu, panel obszarów na telefonie,
klawisz `?`; wszystkie fazy okna naprawy; okno każdej z sześciu napraw z różnych stron; restart serwera; historia napraw;
XSS na wszystkich trasach (także w adresach linków); dane niepełne; element znikający między odświeżeniami; 120
uszkodzonych stanów na wszystkich trasach; axe-core (WCAG 2.0–2.2 A/AA i dobre praktyki) na 11 stronach w trzech
wariantach (jasny 1366, ciemny 1366, jasny 400) i w oknie naprawy — bez naruszeń. Atrapa API dostała `/api/akcje/dziennik`.

## Rejestr decyzji

| Nr | Decyzja | Uzasadnienie | Odwracalna |
|---|---|---|---|
| B1 | Przy rozbieżności słownika specyfikacji (8.2) i redaktora przyjąłem pojęcia redaktora: „Zakończ nadrzędny”, „Działanie”, „Zakończony” (zombie), „Pozostawiony”, „Bezczynny po próbach”, „Wstrzymany”, „Ciągłe restarty”, „Kontrola działania: Przechodzi / Nie przechodzi / Trwa / Brak”, kolumna „Ocena”, PID w drugiej linii zamiast kolumny. | Teksty z Pythona (już scalone) używają słownika redaktora; jedno pojęcie — jedno słowo. Do potwierdzenia przez główną sesję. | tak |
| B2 | Strony szczegółów nie mają bocznego panelu obszarów (mają okruszki, „Wróć” i blok „Powiązane”). | Przy 1366 px panel 264 px + kolumna 360 px zostawiały na treść ok. 540 px; pełne polecenie byłoby nieczytelne. | tak |
| B3 | Kafelki obszarów przy 1920 px w 4 kolumnach, nie 5. | Treść ma maksymalnie 1560 px (`--page-max` witryny), 5 kolumn dawało zbyt wąskie kafelki. | tak |
| B4 | Margines strony `clamp(16px, 4vw, 72px)` zamiast `clamp(20px, …)`, logo 20 px wysokości poniżej 480 px (specyfikacja: 26 px). | Przy 400 px nagłówek z logo, plakietką połączenia i trzema przyciskami 44 px inaczej się nie mieści. | tak |
| B5 | `#tresc { overflow-x: clip }`. | Trwająca animacja wejścia (`translateX(16px)`) chwilowo dawała poziome przewijanie; `clip` nie psuje przyklejania. | tak |
| B6 | Rada alarmu tunelu i vRack wspólna („Serwery łączą się teraz zapasowo przez SSH…”); rada kosza: opróżnia się sam, natychmiastowe opróżnienie zleca właściciel. | Brzmienie zgodne z 8.4 i ze słownikiem redaktora. | tak |
| B7 | Historia napraw pokazuje wpisy `wykonanie` oraz odrzucone hasła; wpisy `przygotuj` są pomijane. | Przygotowanie niczego nie zmienia; lista ma pokazywać naprawy. | tak |
| B8 | Kontenery nie mają kolumny „Działanie”; na stronie kontenera przycisk „Zakończ główny proces” (gdy proces jest w danych) albo polecenie `docker restart`. | Kontrakt nie ma akcji na kontenerach (specyfikacja 7.3/7.4). | tak |
| B9 | Komunikat znikniętej pozycji jednym zdaniem redaktora („Tej pozycji już nie ma na serwerze — mogła się zakończyć po ostatnim odświeżeniu.”), z ostatnio widzianymi danymi i bez przycisków napraw. | Zgodne z 6.16 i teksty-strony 5. | tak |
| B10 | Tematy commitów z polskimi znakami. | Instrukcja pracy wymaga polszczyzny z pełnymi znakami; wcześniejsze commity programu były bez znaków. | — |

Decyzji nieodwracalnych nie było. Kopii plików nie tworzyłem.

## Czego nie zrobiono i dlaczego
- **Wdrożenie** (instalator, restart usługi, katalog `/danaco-diagnostic`) — poza rolą; robi je główna sesja.
- **Nowy punkt API szczegółów** na żądanie (specyfikacja 14) — niepotrzebny przy obecnym rozmiarze stanu.
- **Dzienniki usług i kontenerów** — świadomie pominięte (sekrety); strony podają polecenie do terminala.
- **Pole `rola` dla procesów spoza list** — nie dotyczy (strona szczegółów działa dla procesów z list w stanie).

## Bariery
Hook programów zablokował raz polecenie z `tee` (wymóg odczytu opisu); po odczycie `opis tee` polecenie przeszło.
Innych barier nie było. Instancji próbnej usługi nie uruchamiałem — wystarczyła atrapa API z testów (port 127.0.0.1,
zatrzymana po każdym przebiegu; sprawdzone `ss -ltnp` i `pgrep`: nic nie zostało).

## Obserwacje poza zakresem
- `oczysc_polecenie` ma teraz parametr `maks`; dziennik akcji i pozostałe miejsca nadal używają domyślnych 200 znaków.
- Witryna danaco-group.pl przy 400 px przewija się poziomo i ma zgniecione logo (za projektantem) — do zgłoszenia jej opiekunom.
- W dzisiejszym stanie produkcyjnym brak nowych pól (stara usługa): strona działa, a sekcje z nowymi danymi są ukryte.

## Dla weryfikatora
1. `cd /danaco/cache/konta/admin/tmp/danaco-diagnostic-interfejs/glowny/danaco-diagnostic && PYTHONPYCACHEPREFIX=$TMPDIR/pycache /usr/bin/python3 -m unittest discover -s app/testy -t app`
   oraz to samo z `DANACO_TESTY_PRZEGLADARKA=1 … -p test_strona_przegladarka.py` (ok. 2,5 min). Pojedyncze scenariusze:
   zmienna `DANACO_SCENARIUSZE=scenariuszUkladu,scenariuszDostepnosc` (opis w `app/testy/przegladarka/README.md`).
2. Podgląd ręczny: wygeneruj stronę ze stanem próbnym (`danaco_diagnostic.strona.wygeneruj(testy.stan_probny.stan_zbiorczy([...]), app/szablon/index.html)`)
   i otwórz z dysku; bez usługi strona pokazuje stan z pliku i wyłączone naprawy.
3. Warto sprawdzić wzrokiem: pulpit i stronę serwera przy 1366 px (zgodność z `wzor-1366-struktura.png`: pasmo krem,
   karta „W skrócie”, nadtytuł, przyciski), tabele procesów przy 820 px (chowanie kolumn), karty przy 400 px, motyw ciemny.
4. Rozbieżności słownika (B1) i układ szczegółów (B2) wymagają akceptacji głównej sesji.
5. Zgodność z kontraktem: strona toleruje brak nowych pól; usługa po wdrożeniu dodaje je bez zmiany `wersja_kontraktu`.
