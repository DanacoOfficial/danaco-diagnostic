# Raport weryfikacji: nowy interfejs danaco-diagnostic

| Pole | Wartość |
|---|---|
| Gałąź | `danaco-diagnostic-interfejs`, worktree `/danaco/cache/konta/admin/tmp/danaco-diagnostic-interfejs/glowny` |
| Sprawdzane | `700856a` (wykonawca) na `39bb84a` i `4fb11e8` |
| Commity weryfikatora | `d71df1d` (tabele, nagłówek, długie słowa, swap, teksty, testy), `4c7c9b2` (spacja nierozdzielająca w rozmiarach) |
| Testy końcowe | `unittest`: 287 testów, OK (pominięte 2: przeglądarkowy bez zmiennej, `test_wireguard` wymagający roota); `DANACO_TESTY_PRZEGLADARKA=1 … -p test_strona_przegladarka.py`: OK (170 s); pełny przebieg scenariuszy: 121 sprawdzeń, 0 nieudanych (wcześniej 118; axe-core uruchomiony) |
| Rozmiar `index.html` | 729 150 B ze stanem próbnym; 800 357 B w wariancie pesymistycznym (pełny dzisiejszy stan danaco-nexus z nowymi polami użyty dla obu serwerów); limit 1 200 000 B |
| Zrzuty | `dokumentacja/interfejs/zrzuty/weryfikacja-*.png` (35 plików: stan po poprawkach, `weryfikacja-przed-*` sprzed poprawek, `weryfikacja-wzor-danaco-group-1366.png`) |
| Data | 05.10.2026 |

## Werdykt
Strona nadaje się do wdrożenia. Podsumowanie wykonawcy było prawdziwe co do testów, ale jego testy nie widziały
głównej wady: przy prawdziwych danych (długie nazwy kontenerów i usług z danaco-nexus) tabele wystawały poza obszar
treści, a `#tresc { overflow-x: clip }` ucinał je niewidocznie — kolumna „Działanie” znikała przy prawej krawędzi,
czyli dokładnie to, na co skarżył się właściciel w uwadze 1. Usterka blokująca i cztery istotne są naprawione,
poprawki sprawdzone na prawdziwej przeglądarce, testy rozszerzone tak, że na szablonie sprzed poprawek nie przechodzą
(8 nieudanych sprawdzeń), a na poprawionym przechodzą.

## Dane do weryfikacji
- **Stan ciężki**: prawdziwy stan danaco-nexus zebrany jednorazowo poleceniem `stan` z worktree (tylko odczyt, własne
  ustawienia w `$TMPDIR/diagnostyka-proby/weryfikator`, bez portu i bez usługi) plus dołożone pozycje: 13 sesji Claude
  (w tym nazwy po 110 znaków), 46 procesów z poleceniami do 1000 znaków, 32 pozycje swap, 50 usług, 31 kontenerów,
  40 grup pamięci, 12 alarmów (w tym z długą ścieżką bez miejsc podziału), drugi serwer z 12 alarmami.
- **Na żywo**: atrapa API z testów (`stub-api.cjs`) na 127.0.0.1:18977; strona z `file://`.
- Narzędzia (w `$TMPDIR/weryfikacja`, poza repozytorium): audyt układu 4 szerokości × 2 motywy × 51 tras (przycięte
  i wystające elementy, nakładanie, długość list i stron), przegląd szerokości 440–1960 px co 40 px, pomiar nagłówka
  1000–1500 px co 20 px, zbiór wszystkich widocznych tekstów i dymków z 74 tras, pomiar długich zadań przy odświeżaniu.

## Usterki

| Nr | Waga | Usterka | Dowód | Stan |
|---|---|---|---|---|
| U1 | blokująca | Tabele wystawały poza obszar treści, a nadmiar był ucinany bez przewijania: kolumna „Działanie” z przyciskiem niewidoczna, kolumna „Proces” ściśnięta do 84 px z łamaniem w środku słowa („chrom e”, „stalwa rt”). Swap przy 640–920, 1120–1240, 1440–1480 px; „Procesy” przy 640–680, 840–920, 1200–1240 px; maszyny przy 640–680 px. Przyczyna: wspólne progi `@container` (1000/760/560 px) nie uwzględniają treści, a plakietki, przyciski i nagłówki kolumn nie zawijają się. | `weryfikacja-przed-swap-820-jasny.png` (ucięte „DZIAŁANIE” i „ZAKOŃCZ”); pomiar: `820 swap: tabela 805 px w opakowaniu 754 px, Proces=84, Rola=213, Działanie=125`; `840 procesy: tabela 850 > 773` | naprawiona (`d71df1d`) |
| U2 | istotna | Kolumna „Należy do” obcinana do dwóch wierszy z wielokropkiem przy każdej szerokości: „Usługa danaco-…”, „Kontener nexus-…” — nie wiadomo, do czego należy proces. | `weryfikacja-przed-swap-1366-jasny.png`, `weryfikacja-przed-najwieksze-procesy-1366-ciemny.png` | naprawiona (`d71df1d`) |
| U3 | istotna | Widok swap: kolumna „Pamięć” pokazywała ponownie wartość swap („238 MiB / RAM 11 MiB” w obu kolumnach) — błędne dane. | ten sam zrzut; scenariusz na starym szablonie: `["700 MiBRAM 250 MiB","700 MiBRAM 250 MiB"]` | naprawiona (`d71df1d`) |
| U4 | istotna | Nagłówek aplikacji przy 1024–1260 px: plakietka „Na żywo” nachodziła na przyciski, godzina danych ucięta, przy 1040–1080 px poziome przewijanie całej strony. | `weryfikacja-przed-naglowek-1040-jasny.png`; pomiar: `1040 {"nakladki":3,"poza":true,"przewijanie":true}` … `1240 {"nakladki":1}` | naprawiona (`d71df1d`) |
| U5 | istotna | Przy 400 px długie słowa (ścieżki) w tytule i opisie strony oraz w kartach alarmów nie łamały się i były ucinane przy prawej krawędzi (pulpit, strona serwera, alarmy, szczegóły alarmu). | `weryfikacja-przed-alarm-400-jasny.png`; audyt: `p.alarm-tekst right=470`, `#tytul-widoku right=647` | naprawiona (`d71df1d`) |
| U6 | istotna | Testy nie wykrywały U1–U5: stan próbny miał wyłącznie krótkie nazwy, scenariusz układu sprawdzał 4 szerokości, a sprawdzenie szerokości dokumentu nie widzi treści uciętej przez `overflow-x: clip`. | zielony test wykonawcy przy usterkach widocznych na zrzutach | naprawiona (`d71df1d`) |
| D1 | drobna | Przy `prefers-reduced-motion` klasa animacji wejścia zostawała na `#widok` na stałe (brak `animationend`). | `50/300/1000 ms: wejscie-glebiej` | naprawiona |
| D2 | drobna | Podwójna kropka: „Działa od 4 dni 9 godz..” (usługa, kontener). | zbiór tekstów | naprawiona |
| D3 | drobna | „Wszystkie 120 procesów działa, jak powinny.” — niezgodność liczby. | zbiór tekstów (danaco-server) | naprawiona |
| D4 | drobna | Dymki: „pomarańczowy”, pomoc i paleta: „bursztynowy”. | zbiór tekstów | naprawiona |
| D5 | drobna | Link do kosza wersalikami psuł jednostkę i ścieżkę: „298 MIB NA DYSKU /DANACO”. | zbiór tekstów | naprawiona |
| D6 | drobna | Skrót „pp” przy zmianie pamięci (ostatnia godzina) — niejasny. | zbiór tekstów | naprawiona („pkt proc.”) |
| D7 | drobna | Brak spacji między liczbą a jednostką w tekście dla czytnika („0stron/s”, „2,6ms”). | zbiór tekstów | naprawiona |
| D8 | drobna | Po zezwoleniu na zawijanie podpisów pod liczbami rozmiar łamał się między liczbą a jednostką („17 / MiB”). | zrzut kontrolny po pierwszej poprawce | naprawiona (`4c7c9b2`, spacja nierozdzielająca w `bajty()`) |
| D9 | drobna | Czas w tekstach z Pythona ma skrót „h” („od 3 dni 12 h”), w skrypcie strony „godz.”. | zbiór tekstów | nienaprawiona — zmiana w `kontekst.czas_trwania` wymaga przejrzenia wszystkich zdań kończonych kropką (ryzyko „godz..”); do decyzji |

## Poprawki (co i dlaczego)
- **Dopasowanie tabel** (`dopasujTabele`): po każdym rysowaniu, zmianie rozmiaru okna i wczytaniu krojów każda tabela
  sprawdza, czy mieści się w swoim miejscu i czy kolumna z nazwą nie jest ściśnięta (poniżej 18rem albo 30% tabeli).
  Jeśli nie — chowa P4, potem P3; gdy mimo to wystaje, przechodzi w karty (dotychczas karty tylko poniżej 560 px).
  Progi `@container` zostały jako domyślna gęstość. Kolumna z nazwą ma min. 11rem, „Należy do” 12rem bez obcinania,
  plakietki nie zawijają się w tabeli (w kartach tak), podpisy pod liczbami mogą się zawijać. `overflow-x: auto` na
  opakowaniu tabeli jako bezpiecznik: gdyby coś jeszcze wystawało, da się przewinąć zamiast tracić treść.
  Odświeżanie co 5 s nie wydłużyło się: brak długich zadań (> 50 ms) przy 46–50 rozwiniętych wierszach; pełne dopasowanie
  po zmianie rozmiaru ok. 12 ms.
- **Nagłówek**: pełna nawigacja od 1280 px (niżej przycisk menu, menu pokazuje strony i obszary serwera), podpis
  „Stan serwerów” obok logo od 1440 px. Pomiar 1000–1500 px co 20 px z dwoma dwucyfrowymi znacznikami alarmów: bez nakładania.
- **Długie słowa**: siatka pasma nagłówka i lista alarmów mają kolumnę `minmax(0, 1fr)`, tytuł, opis strony i teksty
  alarmów `overflow-wrap: anywhere`.
- **Swap**: „Na dysku (swap)” pokazuje swap, „Pamięć” — RAM; opis kolumny poprawiony.
- **Teksty**: D2–D7 jak w tabeli; funkcja `zKropka` dla zdań z czasem.
- **Testy**: stan próbny ma 14 głównych procesów kontenerów o nazwach jak na danaco-nexus
  (`nexus-one2-przedsionek-account-sync-N`), listę swap 15 pozycji i alarm dysku z 50-znakową ścieżką bez miejsc podziału.
  Scenariusz układu sprawdza dodatkowo: treść wychodzącą poza ekran (także uciętą przez `clip`), kolumnę z nazwą
  węższą niż 150 px, nakładanie i wychodzenie poza ekran elementów nagłówka, szerokości 560, 640, 720, 1040, 1120,
  1200, 1240 i 1460 px po zmianie rozmiaru okna oraz wartości RAM i swap w widoku swap. Na szablonie `700856a`
  scenariusz kończy się 8 nieudanymi sprawdzeniami, na poprawionym — bez błędów.

## Sprawdzenia (wynik)
| Obszar | Jak | Wynik |
|---|---|---|
| Uwaga 1: szerokość, ucięcia | audyt 400/820/1366/1920 × jasny/ciemny × 51 tras; przegląd 440–1960 co 40 px | po poprawkach: 0 wystających tabel, 0 ukrytych przycisków działania, 0 przyciętych komórek, kolumna z nazwą ≥ 150 px w trybie tabeli, 0 nakładań; jedyne komórki > 5 wierszy to celowo przesadne 110-znakowe nazwy sesji przy 760–1360 px (naturalne zawijanie nazwy) |
| Uwaga 2: długie listy | audyt list na wszystkich trasach | każda tabela powyżej startu ma „Pokaż kolejne N” / „Pokaż wszystkie (N)” / „Zwiń listę” i licznik; żadna strona nie przekracza 8 ekranów; statystyki obszaru na górze |
| Uwaga 3: teksty | 1 840 wierszy widocznego tekstu i wszystkie dymki z 74 tras; teksty okien napraw w `akcje.py` | profesjonalne, zrozumiałe, polskie znaki; słowa „awaria” brak w interfejsie (zostało w wartościach kontraktu i komentarzach); poprawione D2–D7; opisy usług po angielsku pochodzą z systemd (dane) |
| Uwaga 4: wygląd danaco-group.pl | zrzut https://www.danaco-group.pl 1366 px obok pulpitu i strony serwera | ta sama rodzina: biały papier, kremowe pasmo z szewronem, złoty nadtytuł z kreską, cienki krój nagłówków, granatowe prostokątne przyciski i obrysowe wersalikami, ostre kafelki z szewronem », karta „W skrócie” z promieniem 16 px, granatowa stopka z białym logo, logo witryny w obu motywach; paleta z `styles.css` |
| Uwaga 5: wielopoziomowość | ręcznie i scenariusze | pulpit → serwer → obszar → szczegóły (proces, usługa, kontener, maszyna, sesja, alarm, grupa), okruszki, „Wróć”, „wstecz/naprzód” z przewinięciem i filtrami, bezpośrednie wejście z `file://` na każdy poziom, także alarm z ukośnikiem w identyfikatorze (`dysk:/mnt/…`) |
| Stan osadzony, `file://`, na żywo | scenariusze, ręcznie | działa; baner „Bez połączenia” z godziną stanu, naprawy wyłączone z powodem |
| Okna napraw | scenariusze + zrzuty 400/1200 px | ryzyko w kolorze i słowie, „Czy można cofnąć”, hasło, wpisanie nazwy serwera przy restarcie, blokada z godziną, ponowienie po złym haśle; teksty z `akcje.py` rzeczowe |
| XSS, dane uszkodzone | scenariusze (zatrute dane na wszystkich trasach, 120 uszkodzonych stanów) | bez wykonania kodu i bez błędów skryptu |
| Dostępność | axe-core (WCAG 2.0–2.2 A/AA + dobre praktyki) w scenariuszach na 11 stronach × 3 warianty + okno | 0 naruszeń, także po poprawkach |
| Wydajność | długie zadania podczas 3 odświeżeń na 5 trasach z rozwiniętymi listami | 0 zadań > 50 ms |
| Standardy kodu | przegląd szablonu i diffu | bez zewnętrznych zasobów (jedyny adres to przestrzeń nazw SVG), bez `innerHTML`/`eval`, jedyny `console.error` to celowe zgłoszenie błędu budowy sekcji (używane przez test odporności), komentarze wyjaśniają „dlaczego”; CSP ze skrótami skryptu i stylu, `font-src data:` |
| Wdrożenie zasobów | `danaco-diagnostic-zainstaluj` | `rsync` całego `app/` (także `szablon/zasoby/`), wdrożenie zdalne przez `tar app …` — kroje i logo trafią na oba serwery |

## Rejestr decyzji weryfikatora
| Nr | Decyzja | Uzasadnienie | Odwracalna |
|---|---|---|---|
| W1 | Dopasowanie tabel w skrypcie zamiast kolejnych progów `@container`. | Progi są wspólne dla tabel o różnej treści; przy prawdziwych danych żadna stała para progów nie usuwała wystawania przy wszystkich szerokościach. | tak |
| W2 | Pełna nawigacja w nagłówku od 1280 px, podpis „Stan serwerów” od 1440 px. | Pomiar: przy znacznikach alarmów obu serwerów nawigacja z podpisem mieści się dopiero od ok. 1280 px. | tak |
| W3 | Plakietki ról i stanów w tabeli nie zawijają się (zaokrąglony kształt rozpadał się w „kleks”); zamiast tego chowane są kolumny niższego priorytetu. | Czytelność plakietki ważniejsza niż liczba kolumn. | tak |
| W4 | `h` vs „godz.” (D9) zostawione. | Zmiana dotyka wielu zdań w Pythonie i wymaga osobnego przeglądu. | — |
| W5 | Przy 1366 px w widoku swap kolumna „Proces” ma minimum 11rem, a polecenie w drugiej linii jest krótkie („/bin/o…”). | Nazwa procesu widoczna w całości, pełne polecenie na stronie procesu; kolumna „Rola” (P2) zostaje. | tak |

Decyzji nieodwracalnych nie było. Kopii plików nie tworzyłem.

## Bariery
Hook programów wymagał odczytu opisu `rsync`, `java` i `ln` (słowa w wyrażeniach `grep`/ścieżkach) — po odczycie
`opis` polecenia przeszły. Kopia witryny `$TMPDIR/witryna-danaco-group` została już wyczyszczona z `$TMPDIR`;
porównanie zrobiłem z żywą witryną. Innych barier nie było.

## Procesy i pliki robocze
Atrapa API (127.0.0.1:18977) zatrzymana; `ss -ltnp 'sport = :18977'` pusty, `ps` bez moich procesów (atrapa, Playwright,
`danaco_diagnostic`). Pliki robocze (`$TMPDIR/weryfikacja`, `$TMPDIR/diagnostyka-proby/weryfikator` z prawdziwym stanem
serwera) usunięte po pracy. Narzędzia audytu nie trafiły do repozytorium; ich najważniejsze sprawdzenia są teraz
w scenariuszu układu (`problemyUkladu`).

## Obserwacje poza zakresem
- Kafelek serwera na pulpicie powtarza ocenę dwa razy (plakietka „Wymaga reakcji” i duży werdykt „Wymaga reakcji”).
- Na stronach szczegółów z wysoką kartą „W skrócie” lewa kolumna pasma jest wyśrodkowana pionowo, nad „Wróć” zostaje
  pusta przestrzeń (`align-items: center` w `.z-karta`).
- Witryna danaco-group.pl przy 1366 px łamie pozycję menu „O NAS” na dwa wiersze (zgłoszenie dla jej opiekunów; wykonawca
  zgłosił też problem przy 400 px).

## Dla wdrożenia
1. Scalić gałąź `danaco-diagnostic-interfejs` (`4c7c9b2`) do `main` — zawiera `4fb11e8`, `39bb84a`, `700856a`, `d71df1d`, `4c7c9b2`.
2. Przed wdrożeniem: `PYTHONPYCACHEPREFIX=$TMPDIR/pycache /usr/bin/python3 -m unittest discover -s app/testy -t app`
   oraz to samo z `DANACO_TESTY_PRZEGLADARKA=1 … -p test_strona_przegladarka.py` (ok. 3 min).
3. Wdrożenie instalatorem na oba serwery (kopiuje całe `app/`, w tym `app/szablon/zasoby/` — bez nich `strona.py`
   zgłosi „brak zasobu”). Nowe pola stanu pojawią się po restarcie usługi; strona toleruje ich brak u starej usługi
   na drugim serwerze, `wersja_kontraktu` bez zmian.
4. Po wdrożeniu sprawdzić na żywo przy szerokości okna właściciela: `#/serwer/danaco-nexus/pamiec/swap`
   i `#/serwer/danaco-nexus/procesy` (kolumna „Działanie” widoczna, „Należy do” w całości), pulpit przy 1024–1280 px
   (przycisk menu, bez nakładania), plik `K:\danaco-diagnostic\index.html` otwarty z dysku.
5. Do decyzji: D9 (skrót „h” w tekstach z Pythona), B1/B2 z raportu wykonawcy (słownictwo, brak panelu obszarów na
   stronach szczegółów) — weryfikacja nie znalazła w nich wad, panel zastępują okruszki, „Wróć” i „Powiązane”.
