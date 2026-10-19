# Integracja — raport integratora końcowego (po fali 2)

Gałąź `naprawa/integracja`, baza `bc3f414` (stan po scaleniu W01–W19), 2026-10-19. Pracowałem wyłącznie w drzewie `/home/user/wt/integracja`; bez pushu, `rebase`,
`--amend`, `stash` i `reset --hard`, bez wyłączania i usuwania testów, bez zmian plików `testy/kontraktowe/kontrakt/*.json`.

Stan wyjściowy: czerwone były 3 testy architektury (`test_slownictwo`, `test_warstwy`, `test_zapis_atomowy`), a testy cykli, rozmiarów, słownictwa i wyjątków
ostrzegały „obniż / zaostrz / usuń wpis”; do tego testy po zmianie nazw komponentów narzędzi (`test_konta_modelu`, `test_koszty`, `test_kaskada_klas`),
`test_konfiguracja_api` oraz dwa sprawdzenia scenariusza raportu w `danaco-config.cjs`. Stan końcowy: 68 testów architektury zielonych bez ostrzeżeń o zapadkach, 48 kontraktowych zielonych (1 pominięty) przy niezmienionych plikach `kontrakt/*.json`, `ruff check app`
bez błędów, wszystkie 21 plików testów przeglądarkowych zielone w Chromium (w tym `test_strona_przegladarka`: 996 sprawdzeń), 170 modułów testów powiązanych ze zmianami
(4408 testów, każdy moduł w osobnym procesie) zielonych poza jednym znanym błędem środowiskowym (`test_usuniecie_katalogu`: w kontenerze nie ma `/etc/ssh`). Z `axe-core` 4.13.0 przechodzą też wszystkie audyty dostępności (`test_dostepnosc_tras`: 57 tras przy 1366 px i 9 przy 390 px, jasny i ciemny).

## 1. Zrobione

32 commity po `bc3f414` (bez commitu z tym raportem), w kolejności wykonania:

- **B — zapadki** (6 commitów): importy `BladAkcji` z `rdzen.bledy` w siedmiu modułach fali 2, polska nazwa przedrostka poleceń poza piaskownicą, koniec leniwych
  reeksportów zbieraczy i zapasu sekcji `danaco_config`, zapis wyciszeń przez `zapisz_atomowo`, `__all__` czterech domen, przeliczone zapadki (sekcja 4).
- **A — zgłoszenia między pakietami** (sekcja 2): W15 B1–B7, C i `zrzuty_ekranu`; W18 6.1–6.2, 6.4–6.5, 6.8 a–d; W16 5.1–5.5; W12 5.1–5.8; W13, W17 i W19 (README domen,
  `__all__`, testy, README testów kontraktowych i `kontrakt/`); W14 5.2 (instalator kopiuje `dokumentacja/`) i 5.8 (16 README zgodnych z `ls`); zgłoszenia fali 1, których nikt nie
  wprowadził (W04, W05, W07, W09).
- **C — README**: `app/danaco_diagnostic/README.md` opisuje stan po fali 2 (pakiety `akcje/`, `http/`, `usluga/`, `polecenia/`; 175 aliasów zgodnych z `ls`); wykaz
  testów (`--wykaz-readme`) zgodny z docstringami; test wykazów obejmuje każde README repozytorium.
- **D — kontrola** (sekcja 5) wykryła cztery luki połączenia pakietów i jeden test losowy, naprawione osobnymi commitami (szczegóły w sekcji 6): polecenie
  `danaco-diagnostic stan` straciło sekcję `danaco_config` po usunięciu zapasu ze zbieraczy (35e9179), scenariusz zarządzania usługami szukał w oknie naprawy klasy
  `dziennik-bledu`, którą usunęło zgłoszenie W09 (79c5d6e), tabela tunelu w Dostępie wystawała poza okno 400 px przy etykietach 12 px (12acb01), raport miejsc chował
  kolumny „Program” i „Konta Claude” już przy 1366 px (a4eeeaf; czerwone już w bazie), a test zombie w `test_akcje` przechodził losowo (815b25b). Audyt `axe-core`
  uruchomiony po raz pierwszy na scalonym drzewie pokazał jedną znaną wadę (dymek otwierany po przejściu, W18 6.8b), którą zamyka eaa4235.

```text
eaa4235 Integracja: po programowym fokusie na tytule widoku dymek jest zamykany, więc opis obszaru nie otwiera się sam (zgłoszenie W18 6.8b)
815b25b Integracja: test zombie w test_akcje czeka na zakończenie dziecka przez waitid zamiast pętli ze snem (test przechodził losowo)
0539e5f Integracja: bez zbędnych białych znaków po usunięciu leniwych reeksportów i w wierszu serwer.py README pakietu
a4eeeaf Integracja: kolumna „Ostatnie użycie” w raporcie miejsc ma priorytet 4 (przy etykietach 12 px kolumny Program i Konta Claude znikały już przy 1366 px)
12acb01 Integracja: nagłówki tabeli tunelu w Dostępie zawijają się poniżej 480 px (etykiety 12 px poszerzyły tabelę poza okno przy 400 px)
79c5d6e Integracja: scenariusz zarządzania usługami czyta dziennik błędu startu po nazwie dostępności, nie po klasie-widmie (A07-06)
fbb4e14 Integracja: przycisk zapisu z wdrożeniem nie mówi „na oba” i rozbieranie ścieżki miejsca daje pełną nazwę projektu (zgłoszenia W04 do W07)
35e9179 Integracja: polecenie `stan` samo wstrzykuje sekcję `danaco_config` (po usunięciu zapasu ze zbieraczy)
ce35617 Integracja: README i komentarz domeny wlasciciel mówią, że BladAkcji jest w rdzen/bledy.py, a uwierzytelnianie tylko go reeksportuje
cef1688 Integracja: trasy narzędzi nie tłumaczą ręcznie wyjątków wydań, zleceń i kosztów — są już odmową BladAkcji (zgłoszenie W19 6.5); README testów o liście modułów z łatką root
ac13f44 Integracja: dokumentacja opisuje pętle okresowe usługi, samokontrolę PyYAML i atomowy zapis strony (zgłoszenie W12 5.6)
a9c5e8b Integracja: wykazy README zgodne z katalogami w testach jednostkowych i komponentach; test wykazów obejmuje każde README repozytorium (zgłoszenie W14 5.8, A10-37)
83e085f Integracja: README pakietu danaco_diagnostic opisuje stan po fali 2 (akcje/, http/, usluga/, polecenia/ istnieją; wykaz aliasów zgodny z ls, bez sekcji o modułach czekających na rozbicie)
48e8c6c Integracja: zgłoszenia fali 1 niewprowadzone wcześniej — karta Brak łączności w komponencie alarm (A07-26), stała liczba miejsc w kolumnie procesora (A07-22), klasa-widmo w oknie naprawy (A07-06), publiczne nazwy montowań w usuwaniu katalogu (A03-24), README uruchomień i hooków (zgłoszenia W09, W05, W07)
51d32d1 Integracja: instalator kopiuje na serwer dokumenty tematyczne dokumentacja/*.md (kopiowanie lokalne i zdalne, przenies_wpisy, czyszczenie dawnego katalogu) i ma testy w trybie próbnym (zgłoszenie W14 5.2, A10-37)
6f872c5 Integracja: dokumentacja opisuje wykonawcę zdalnego i polecenia na innych serwerach, nazwy modułów akcji po rozbiciu (zgłoszenie W17 5.8, W13)
4ba78d2 Integracja: README domen i pakietów odsyłają do usluga/, polecenia/, http/trasy/ i zbieraczy bez reeksportów; wiersze zadania_szczegoly i polaczenia (zgłoszenia W13, W17, W12)
ef2b274 Integracja: README testów kontraktowych i plików kontraktu z wykazem wszystkich testów i plików (zgłoszenie W19 6.8)
9c72c73 Integracja: test_konfiguracja_api oczekuje domyślnego adresu autora git z kodu (zgłoszenie W19 6.7)
4c3b41b Integracja: README domen i pakietów opisują usługę, polecenia i zbieracze po rozbiciu (zgłoszenia W12 5.1-5.8: zlecenia, terminal, dostepy, konfiguracja_code_cli, koszty, repozytorium_konfiguracji, strony, wlasciciel, asystent, odwiedziny, interfejs, zbieracze, ustawienia)
4d24729 Integracja: wyścigi w scenariuszach sciezki.cjs i sesje-claude.cjs, import stałych przeglądarki w zrzutach ekranu, README testów i narzędzi (zgłoszenia W18 6.4, 6.8 c-d, W15 B6)
0c3f133 Integracja: udawaj_root w siedmiu modułach testów, lista MODULY_Z_LATKA_ROOT pusta, komentarze o dawnej łatce globalnej (zgłoszenia W18 6.1 i 6.2)
4c6ef2c Integracja: README komponentów i dokumentacja obsługi strony po zmianach W16 (opisy klas, zmienne etykiet, bloki generowane od nowa)
619714f Integracja: plakietka ryzyka naprawy jako wariant plakietki, bez własnych reguł okna naprawy; martwa gałąź pomoc-uklad usunięta (zgłoszenia W16 5.1 i 5.4, A07-27)
d31e654 Integracja: arkusze komponentów bez właściciela czytają etykiety ze zmiennych motywu i obrys fokusu z podstawy; zapadki testu obniżone do 0 i 2 (zgłoszenie W16 5.3)
bf8b337 Integracja: testy zaplecza, kaskady i e2e z nowymi nazwami komponentów narzędzi (zgłoszenia W15 B1, B3, B4, B5)
bca1a21 Integracja: zapadki architektury po fali 2 (warstwy, cykle, rozmiary, zapisy plików, szerokie wyjątki, słownictwo) zgodne ze stanem faktycznym
c497ef7 Integracja: __all__ domen aktualizacje, zarzadzanie, serwery i pliki obejmuje nowe moduły fali 2 (zgłoszenia W13, W17, W12)
85d6613 Integracja: zapis wyciszeń alarmów przez zapisz_atomowo (zgłoszenie W19 6.1, A03-21)
4068155 Integracja: koniec leniwych reeksportów w zbieraczach aktualizacji i wyciszeń oraz zapasu sekcji danaco_config (zgłoszenia W13 i W19; rozcina dwa cykle)
87fe2fe Integracja: polska nazwa przedrostka poleceń uruchamianych poza piaskownicą (zapadka słownictwa: angielskie „run” w nazwie publicznej)
c111971 Integracja: nowe moduły fali 2 importują BladAkcji z rdzen.bledy (usuwa 7 naruszeń warstw; zalecenie W19, W13)
```

## 2. Zgłoszenia wprowadzone

Dla pewności sprawdziłem mechanicznie wszystkie 164 bloki ` ```diff ` z raportów W01–W19 poleceniem `git apply --check` (w przód i wstecz) na końcowym drzewie: 63 są
już w drzewie (łatka pasuje wstecz), 3 są celowo niewprowadzone (sekcja 3), a 98 nie pasuje co do wiersza (pliki przeniesione w fali 2, skrócone różnice, README
przepisane przy odtwarzaniu wykazów). Dla tych 98 porównałem dodane i usunięte wiersze łatki z całym repozytorium i przejrzałem ręcznie wszystkie, w których wiersz
usuwany nadal jest w drzewie albo dodanego nie ma nigdzie. Wynik: intencja jest w drzewie w innej postaci (nowe nazwy po przeniesieniu modułów, brzmienie tekstów
uzgodnione przez właściciela pliku), zastąpiła ją decyzja właściciela, wprowadziłem ją na końcu (dwie zmiany W04 → W07 w tabeli) albo pominąłem z powodem
(sekcja 3). Pozostałe zgłoszenia bez bloku `diff` (polecenia `sed`, opisy) sprawdziłem ręcznie.

| Źródło | Plik(i) | Wynik |
|---|---|---|
| W19 §5, W13 (BladAkcji w rdzeniu) | `domeny/aktualizacje/akcje.py`, `serwery/polaczenia.py`, `serwery/zdalne.py`, `zarzadzanie/{dostep,maszyny,procesy,serwer}_akcje.py` | import `BladAkcji` z `rdzen.bledy`; −7 naruszeń warstw (c111971) |
| zapadka słownictwa (A05, angielskie „run”) | `wspolne/poza_sandbox.py`, `zarzadzanie/zadania_akcje.py`, `test_akcje_zadan.py` | `PRZEDROSTEK_URUCHOMIENIA_POZA_PIASKOWNICA` (87fe2fe) |
| W13 „Dwa cykle z fali 1”, W19 6.2–6.4, W12 | `zbieracze/{__init__,aktualizacje,wyciszenia_alarmow}.py`, `domeny/aktualizacje/zadanie.py`, `rdzen/kontekst.py`, `usluga/kompozycja.py`, `test_aktualizacje.py` | koniec `NAZWY_Z_DOMENY` / `__getattr__` i zapasu `_konfiguracja_code_cli`; rozcina 2 cykle (4068155) |
| W19 6.1 (A03-21) | `domeny/alarmy/wyciszenia_akcje.py` | zapis wyciszeń przez `zapisz_atomowo(…, 0o600)` (85d6613) |
| W13 „`__all__` pakietów domen”, W17 5.2–5.3, W12 | `domeny/{aktualizacje,zarzadzanie,serwery,pliki}/__init__.py` | `__all__` obejmuje moduły fali 2 (c497ef7) |
| W19 §7, W13 (zapadki) | `testy/architektura/*` | sekcja 4 (bca1a21) |
| W15 B1, B3, B4, B5 | `kaskada-pary.json`, `test_{koszty,zlecenia,konta_modelu,config_hooks}.py`, `e2e/scenariusz.cjs`, `dokumentacja/ekran-dostepy.md` | nowe nazwy komponentów narzędzi (bf8b337) |
| W15 B2, B7, C | `test_readme_katalogow.py`, `narzedzia-napraw.cjs`, `stub-api.cjs`, `scenariusze.cjs` | były już w drzewie (łatki pasują wstecz) |
| W11 5.2, 5.3, 5.5, 5.6 | `test_nazwy_akcji.py`, `test_asystent_api.py`, `domeny/wydania/wydania.py`, `test_wydania.py`, `domeny/danaco_too/{__init__,README}` | były już w drzewie (pasują wstecz albo w równoważnej postaci) |
| W15 B5 (`narzedzia/README.md`), B6, W18 6.4 | `narzedzia/README.md`, `przegladarka/README.md`, `zrzuty_ekranu.py` | wykaz katalogów narzędzi, wiersz `danaco-config.cjs`, import stałych przeglądarki (4d24729) |
| W16 5.3 (2×sed) | 21 arkuszy `komponenty/*/*.css`, `test_kaskada_klas.py` | etykiety ze zmiennych motywu, obrys fokusu z podstawy; zapadki 12 → 0 i 30 → 2 (d31e654) |
| W16 5.1, 5.4, A07-27 | `plakietka.{js,css}`, `okno-naprawy.css`, `wspolne/{dla-obszarow,rysowanie-widoku}.js`, `scenariusze.cjs` | plakietka ryzyka jako wariant `plakietka`; martwa gałąź `pomoc-uklad` usunięta (619714f) |
| W16 5.2, 5.5 | README komponentów, `wspolne/README.md`, `dokumentacja/obsluga-strony.md` | opisy klas i zmienne etykiet, bloki generowane od nowa (4c6ef2c) |
| W18 6.1, 6.2 | `test_{sprawdzenie,odczyty_zarzadzania,sasiedzi,witryny_caddy,mowa_google,odwiedziny_api,asystent_diagnoza}.py`, `pomoce/srodowisko.py`, komentarze w `sasiedzi.py`, `uslugi_akcje.py` | `udawaj_root()` w `setUp`; `MODULY_Z_LATKA_ROOT` pusta (0c3f133) |
| W18 6.5, 6.8c–d | `dokumentacja/instalacja-i-wydania.md`, `sciezki.cjs`, `sesje-claude.cjs` | zdanie o uruchamianiu testów; czekanie na odświeżenie listy i na oba odczyty (4d24729) |
| W18 6.8a | `stan-polaczenia.css` | tekst plakietki chowany poniżej 480 px; trafiło do commitu d31e654 przez zbyt szeroki wzorzec plików (sekcja 6, punkt 3) |
| W18 6.8b (bez gotowej łatki; decyzja W15/W16 nie zapadła) | `wspolne/rysowanie-widoku.js` | po programowym fokusie na tytule widoku dymek jest zamykany (`ukryjDymek()`): opis obszaru nie otwiera się sam, więc nie wisi poza znacznikami strony; `test_dostepnosc_tras_przegladarka` z `axe-core` zielony (57 tras przy 1366 px i 9 przy 390 px, jasny i ciemny) |
| W12 5.1–5.3, 5.8; W17 5.3; W13 | README domen: `zlecenia`, `terminal`, `dostepy`, `konfiguracja_code_cli`, `koszty`, `repozytorium_konfiguracji`, `strony`, `wlasciciel`, `asystent`, `odwiedziny`, `pliki`, `serwery`, `zarzadzanie`, `aktualizacje`, `alarmy`, `poczta`; `interfejs/`, `ustawienia/`, `zbieracze/`, `akcje/`, `http/` | opis usługi, poleceń i zbieraczy po rozbiciu; `graf_importow.py` zna docelowe ścieżki (4c3b41b, 4ba78d2, ce35617) |
| W12 5.4–5.5 | `interfejs/README.md`, `testy/jednostkowe/{polecenia,usluga}/README.md`, `testy/jednostkowe/usluga/__init__.py` | były w drzewie (łatki pasują wstecz) |
| W12 5.6 | `dokumentacja/instalacja-i-wydania.md` | pętle okresowe usługi, samokontrola PyYAML, atomowy zapis strony (ac13f44) |
| W17 5.8, W13 | `dokumentacja/{akcje,bezpieczenstwo,kontrakt-api,zarzadzanie-serwerem}.md` | wykonawca zdalny, polecenia na innych serwerach, nazwy modułów akcji po rozbiciu (6f872c5) |
| W19 6.5 | `http/trasy/narzedzia.py`, `testy/README.md` | trasy nie tłumaczą ręcznie wyjątków wydań, zleceń i kosztów; usunięty nieużywany import (cef1688) |
| W19 6.7 | `test_konfiguracja_api.py` | domyślny adres autora git z kodu (9c72c73) |
| W19 6.8, W15 B5 | `testy/kontraktowe/README.md`, `kontrakt/README.md`, `narzedzia/README.md` | wykaz wszystkich testów i plików (ef2b274) |
| W14 5.2 (decyzja W19) | `danaco-diagnostic-zainstaluj`, `test_instalator_uklad.py`, `README.md`, `dokumentacja/instalacja-i-wydania.md` | kopiowanie `dokumentacja/*.md` (lokalne i zdalne), `przenies_wpisy`, czyszczenie dawnego katalogu; 2 testy w trybie próbnym `--korzen` (51d32d1) |
| W14 5.8, A10-37 (16 README niezgodnych z `ls`) | `szablon/komponenty/README.md`, `testy/jednostkowe/{README,domeny,domeny/konfiguracja_code_cli,domeny/zarzadzanie}/README.md`, `testy/jednostkowe/http/__init__.py`, `logs/README.md`, `test_wykazy_readme.py`; reszta z 16 poprawiona w wierszach powyżej (README testów, kontraktowych, pakietu, narzędzi, przeglądarkowych) | wykazy zgodne z `ls`; test obejmuje każde README repozytorium (ponad 200), a pliki powstające na serwerze (`logs/`, `data/kontrole/`) mają wyjątek „kto tworzy” (a9c5e8b) |
| W14 5.1, 5.3–5.5 | instalator, README pakietu, `serwer.py`, `test_readme_katalogow.py` | były w drzewie albo zastąpione przez README pakietu (83e085f) |
| C (polecenie integratora) | `app/danaco_diagnostic/README.md` | stan po fali 2, 175 aliasów z grafu, bez sekcji „czekają na rozbicie” (83e085f) |
| W09 (A07-26, A07-22, A07-06), W05 (A03-24), W07 (README) — fala 1 | `alarm.js`, `pulpit.js`, `procesy.js`, `okno-naprawy.js`, `dyski_szczegoly.py`, `test_usuniecie_katalogu.py`, README uruchomień i hooków | karta „Brak łączności” w komponencie `alarm`, stała liczba miejsc w kolumnie procesora, klasa-widmo w oknie naprawy (z tego powstała luka z sekcji 6, punkt 1), publiczne nazwy montowań (48e8c6c) |
| W04 → W07 (fala 1) | `config-edycja.js`, `test_pakiety_na_zadanie.py`, `git_zapis.py`, `skutki.py`, `test_config_git_projekty.py` | „Zapisz i wdróż na wszystkich serwerach” zamiast „na oba”; `rozbierz_plik_miejsca` daje pełną nazwę projektu `danaco-official` (fbb4e14) |
| polecenie `stan` (skutek W13/W19) | `polecenia/stan.py`, `jednostkowe/polecenia/test_main.py` | kontekst obu próbek dostaje `sekcja_konfiguracji_code_cli` jak w usłudze (35e9179) |
| kontrola D (luki połączenia pakietów) | `scenariusze.cjs`, `tabela-plikow.css`, `dostep.js`, `config-raport.js`, `test_akcje.py` | sekcja 6 (79c5d6e, 12acb01, a4eeeaf, 815b25b) |
| kontrola D (`git diff --check`) | `zbieracze/{aktualizacje,wyciszenia_alarmow}.py`, README pakietu | zbędne białe znaki (0539e5f) |

## 3. Zgłoszenia pominięte

| Źródło | Co | Powód |
|---|---|---|
| W11 5.1 (D-04), W04 | kody `cel-zajety` i `dziennik-cofania` w `http/bledy.py` i `kody-bledow.json` | zmiana kontraktu zewnętrznego; polecenie integracji ją zabrania |
| W14 5.6 (W12) | tekst pomocy podpolecenia `asystent` bez słowa „token” | wymaga zmiany `kontrakt/podpolecenia.json` (kontrakt zewnętrzny) |
| W10 6.1 | format komunikatu cofnięcia („Cofnięcie rewizji” → „Cofnięcie zmiany”) | W10 oznaczył „do zastosowania po decyzji właściciela”; zmienia tekst zapisywany w historii repozytoriów serwerów |
| W12 „Pakiet 6 plików” | `MonitorStron.petla` → `Petla`, `usluga/watki.py`, `test_strony.py`, `test_watki.py`, `test_usluga.py` | fala 3 (W21) |
| W12 5.9 | zapasy potoku zasobów i rodzaju `dostepy` (cykl `config_zasoby` ↔ `dostepy_akcje`) | fala 3: zapas znika razem z poprawką `test_dostepy` i `test_config_zasoby`; wpis w `cykle.json` zostaje do W21 |
| W17 5.4, 5.6, 5.7, 5.9; W18 6.3 | `OdczytySerwerow` na `WykonawcaZdalny`, wspólna instancja wykonawcy, `KOD_ODMOWY`, `FalszywePolaczenie` w `test_sasiedzi.py` | fala 3 (W21) albo opcjonalne według autora |
| W11 5.7, 5.8, 5.10 | import z `http/serwer.py` w `usluga/__init__.py`, wpisy dziennika z tras do serwisów domen, odniesienia do `serwer.py` w README | „nie jest pilne”; część przepisania importów i usunięcia pliku zgodności `serwer.py` w fali 3 |
| W04 → W19 | prefiks „Obiekt krytyczny” → „Element krytyczny” | W19 odrzucił: dziewięć asercji w pięciu pakietach i JS naraz; fala 3 |
| W16 5.6, 5.7 | konsumenci `k-kicker` i `k-lead` (aliasy zostają), kopie ISO w zapleczu kopii | fala 3 (W09, W21) i W13/W02 |
| W13 (informacyjnie) | `liczba_z_parametru`, `nakladka` jako funkcje wspólne; `akcje._opis_przygotowania` w pomocach testów | fala 3 |
| W10 5.10 | stałe kont w `test_asystent.py` do `pomoce/konta_systemowe.py` | fala 3 (podstawy asystenta) |
| W19 §8 | sprzątanie `DAWNY_PLIK_USTAWIEN_CLI` | po wydaniu z krokiem instalatora (W21) |

## 4. Zapadki (przed → po)

| Test / zapadka | Przed | Po |
|---|---|---|
| `test_warstwy` — naruszenia macierzy warstw | 135 faktycznych, 130 zamrożonych (czerwony) | 125 faktycznych = 125 zamrożonych; grupy `REEKSPORT_ZBIERACZY` (2) i `SEKCJA_KONFIGURACJI` (1) usunięte, `BLAD_AKCJI` 74 → 73, `WSTRZYKNIECIA` 3 → 2, `MIEDZY_DOMENAMI` 32 → 31, `SASIEDZI` 6 → 7 (adaptery wykonawcy zdalnego importują `domeny.serwery.zdalne`; do W21) |
| `cykle.json` | 5 wpisów (w grafie 4 cykle, jeden wpis nieaktualny) | 2 wpisy, oba do W21: `adresy_wlasciciela` ↔ `odwiedziny_klasyfikacja`, `config_zasoby` ↔ `dostepy_akcje` |
| `test_rozmiary` — `WYJATKI_ROZMIARU` | wpisy `serwer` (2026 wierszy) i `akcje` (1255) przy już podzielonych modułach (ostrzeżenie „zaostrz”) | wpisy usunięte; zostają trzy, wszystkie do fali 3: `asystent` (1263 wiersze), `odwiedziny_zbieranie` (1151) i `uprawnienia` (890); 20 modułów 600–800 wierszy tylko jako informacja |
| `test_zapis_atomowy` | `ZAPISY_ZAMROZONE`: `__main__`, `akcje`; `WLASNE_KOPIE_ZAMROZONE`: `domeny.alarmy.wyciszenia_akcje` (czerwony) | wpisy usunięte; dodany `domeny.zarzadzanie.serwer_akcje` (zasadny: zapis do `drop_caches`) |
| `test_wyjatki` | `LIMIT_SZEROKICH_WYJATKOW` 61 (stan 58), `BladToo` poza hierarchią | 57 (stan 57); `BladToo` dziedziczy z `BladAkcji` i jest w teście hierarchii |
| `test_slownictwo` | `LIMIT_WIERSZY_ZAKAZANYCH` 9 (stan 4), `PRZEDROSTEK_SYSTEMD_RUN` (czerwony) | 4; nazwa polska |
| `test_kaskada_klas` | obrysy fokusu 30, etykiety z literałem rozmiaru 12 | 2 (uzasadnione w `dostepy.css`) i 0 |
| `test_srodowisko_testow` — `MODULY_Z_LATKA_ROOT` | 7 modułów | 0 |

## 5. Wynik kontroli

Polecenia z katalogu repozytorium (`ruff`, generatory) i z `app/` (testy).

| Polecenie | Wynik |
|---|---|
| `ruff check app` | All checks passed! |
| `cd app && /usr/bin/python3 -m unittest discover -s testy/architektura -t . -q` | 68 testów OK, bez ostrzeżeń „obniż / zaostrz / usuń wpis”; zostaje ostrzeżenie informacyjne o 20 modułach 600–800 wierszy (w bazie: 3 testy czerwone) |
| `cd app && /usr/bin/python3 -m unittest discover -s testy/kontraktowe -t . -q` | 48 testów OK (1 pominięty); `git diff --name-only bc3f414..HEAD -- app/testy/kontraktowe/kontrakt` nie zawiera żadnego pliku `.json` |
| `python3 narzedzia/interfejs/generuj_index.py --sprawdz` | `app/szablon/index.html` zgodny z manifestem |
| `python3 narzedzia/dokumentacja/tabela_tras.py --sprawdz` | tabele w dokumentach równe wynikowi generatorów |
| `python3 narzedzia/interfejs/readme_komponentow.py --sprawdz` | README komponentów zgodne z kodem i manifestem (127 plików) |
| `cd app && python3 -m testy.rownolegle --wykaz-readme` | wykazy w `testy/README.md` i `testy/pomoce/README.md` zgodne z docstringami |
| `node --check` na 14 zmienionych plikach `.js` i `.cjs` | bez błędów |
| `cd app && /usr/bin/python3 -m unittest testy.test_strona testy.test_skladanie_interfejsu testy.test_szablon_funkcje testy.test_pakiety_na_zadanie -q` | 55 testów OK |
| 170 modułów testów powiązanych ze zmienionymi plikami (po odwołaniach do plików i ich dawnych nazw, razem ze zmienionymi testami), każdy w osobnym procesie jako root | 4408 testów; 168 modułów zielonych. `test_usuniecie_katalogu`: 1 błąd (podkatalog `/etc/ssh`, którego kontener nie ma) — znany środowiskowy. `test_akcje`: raz czerwony (losowy test zombie), po poprawce 815b25b 57 testów OK i 25 z 25 przebiegów samego testu |
| `unittest discover -s testy/jednostkowe -t .` i `-s testy/dokumentacja -t .` | 200 testów OK i 55 testów OK |
| `test_sprawdzenie`, `test_odczyty_zarzadzania`, `test_sasiedzi`, `test_witryny_caddy`, `test_mowa_google`, `test_odwiedziny_api`, `test_asystent_diagnoza`, `test_srodowisko_testow` jako konto `claude` (bez roota) | 7 z 8 OK; `test_sprawdzenie.test_root_nie_moze_byc_kontem_asystenta` czyta `/root/.ssh/config` i bez roota kończy się `PermissionError` (znane: W18 6.1; ten sam błąd był z dawną globalną łatką) |
| testy przeglądarkowe, 21 plików po jednym, Chromium z `/opt/pw-browsers`, bez `axe-core` (przebieg przed poprawką W18 6.8b) | wszystkie OK po poprawkach z sekcji 6 (czasy: aktualizacja 110 s, alarmy_dzialania 54 s, asystent 198 s, bezpieczenstwo 12 s, config_code_cli 12 s, danaco_code_cli_sessions 8 s, danaco_config 85 s, dostepnosc_tras 2 s (pomijany bez axe-core), historia_napraw 17 s, kontenery_maszyny 17 s, kosz_kopie_aktualizacje 13 s, narzedzia_napraw 14 s, pomiar 20 s, procesy_dyski 36 s, repozytorium_konfiguracji 16 s, sciezki 19 s, strona 405 s (996 × OK), terminal 23 s, uslugi_dzienniki 16 s, witryny_linki 7 s, zrzuty_ekranu 83 s). W pierwszym przebiegu czerwone były `danaco_config` (2 sprawdzenia, już w bazie) i `strona` (3 sprawdzenia, sekcja 6) |
| te same 21 plików z `axe-core` 4.13.0 (`AXE_CORE`, wersja z `package-lock.json`, zainstalowana poza drzewem) | wszystkie OK po poprawce W18 6.8b. Przed nią czerwony był tylko `test_dostepnosc_tras` (4 sprawdzenia, wyłącznie reguła `region` na `#dymek`: 57 tras przy 1366 px i trasa „sesje” przy 390 px, dokładnie jak w opisie W18); `test_strona` z audytami: OK (458 s). Po poprawce `test_dostepnosc_tras` 123 s, OK: 57 tras przy 1366 px i 9 przy 390 px, jasny i ciemny, bez naruszeń; pozostałe 20 plików z audytami po poprawce także OK (m.in. `strona` 444 s, `asystent` 209 s, `danaco_config` 95 s) |
| `git diff --check bc3f414` | pusty |
| słowa zakazane (wzorzec z P1 §6.2 pkt 4) w plikach zmienionych od bazy | 0 plików |
| stopki commitów | wszystkie commity mają `Co-Authored-By` i `Claude-Session`, a tematy zaczynają się od „Integracja: ” |

## 6. Uwagi

1. **Cztery luki wykryte w kontroli D (naprawione osobnymi commitami).**
   - `danaco-diagnostic stan`: po usunięciu zapasu `_konfiguracja_code_cli` ze zbieraczy (W13, W19) sekcję `danaco_config` dostarcza tylko kompozycja usługi, a polecenie
     `polecenia/stan.py` budowało `Kontekst` bez dostawcy i pokazywałoby sekcję jako niedostępną. Kontekst obu próbek składa teraz `_kontekst_probki`; test
     w `jednostkowe/polecenia/test_main.py` (35e9179).
   - Klasa `dziennik-bledu`: zgłoszenie W09 (A07-06) usunęło z okna naprawy klasę bez reguły CSS, ale `scenariuszZarzadzaniaUslugami` używał jej jako uchwytu. Scenariusz czekał
     30 s na nieistniejący element i przerywał się, a przerwany zostawiał stan, który psuł następny scenariusz (logowanie). Selektor to teraz
     `pre[aria-label="Ostatnie wpisy dziennika usługi"]`; klasa-widmo nie wraca (79c5d6e).
   - Tabela tunelu w Dostępie przy 400 px: po ujednoliceniu rozmiaru etykiet (W16 5.3, 11 → 12 px) nagłówki bez zawijania poszerzyły tabelę poza okno (`scenariuszUkladu`).
     Modyfikator `tabela-plikow-zawijana` zawija nagłówki poniżej 480 px; inne tabele plików bez zmian (12acb01).
   - Raport miejsc przy 1366 px (czerwone już w bazie): ta sama przyczyna. Pomiar w Chromium: z etykietami 11 px tabela mieściła się w trybie „bez-p4”, z 12 px przechodziła
     na „bez-p3” i chowała „Program”, „Konta Claude” i „Ostatnie użycie”, więc dwa sprawdzenia `danaco-config.cjs` nie widziały modelu, kont ani wersji programu.
     „Ostatnie użycie” ma teraz priorytet 4 (znika razem z „Treścią”); szersze okna pokazują wszystko jak dotąd (a4eeeaf).
   Żadnej z tych luk nie widział żaden pakiet z osobna: każdy był zielony we własnym drzewie, a zawodziło dopiero połączenie. Dlatego po scaleniu warto uruchamiać
   testy przeglądarkowe w całości, nie tylko jednostkowe.
2. **Test zombie w `test_akcje`.** `test_zombie_nie_da_sie_zakonczyc_a_rodzic_tak` przechodził losowo (w bazie i w tym drzewie 6–7 z 10 przebiegów): testy akcji podmieniają
   `time.sleep` w całym procesie, więc pętla czekająca na stan „Z” kończyła się natychmiast. W01 opisał go jako niestabilny „pod obciążeniem” i środowiskowy. Teraz czeka
   `os.waitid(… WNOWAIT)` na wyjście dziecka bez zbierania jego statusu; 25 z 25 przebiegów zielonych (815b25b).
3. **Pomyłka w commicie d31e654.** Polecenie `sed` ze zgłoszenia W16 5.3 (obrys fokusu) działa na `*/*.css`; `git add` z tym wzorcem objął też `stan-polaczenia.css`, w którym
   leżała już zmiana W18 6.8a (tekst plakietki chowany poniżej 480 px). Zmiana W18 6.8a weszła więc do commitu o innym temacie; bez `--amend` nie dało się tego poprawić.
4. **Zmiany widoczne dla użytkownika, do potwierdzenia przez właściciela interfejsu:** „Zapisz i wdróż na wszystkich serwerach” (zamiast „na oba”), kolumna „Ostatnie użycie”
   w raporcie miejsc znika już w oknie 1366 px razem z „Treścią”, nagłówki tabeli tunelu zawijają się na telefonie, a opis obszaru z dymka nie otwiera się sam po przejściu
   do widoku z klawiatury (nadal pokazuje się po najechaniu myszą).
5. **Do decyzji (sekcja 3):** kody `cel-zajety` i `dziennik-cofania` oraz tekst pomocy podpolecenia `asystent` (kontrakt zewnętrzny), format komunikatu cofnięcia (W10 6.1),
   prefiks „Element krytyczny” (W04, dziewięć asercji naraz).
6. **Dobór testów jednostkowych.** Nie uruchamiałem pełnego zestawu równoległego. Moduły testów wybrałem po odwołaniach do zmienionych plików i do ich dawnych nazw
   (aliasów), razem ze zmienionymi plikami testów; każdy moduł szedł w osobnym procesie. Dodatkowo cztery katalogi `discover`: `jednostkowe`, `dokumentacja`,
   `architektura`, `kontraktowe`.
