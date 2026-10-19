# Architektura
Jak jest zbudowany program i jak go rozbudowywać: warstwy i reguły zależności, domeny, zasady kodu, język i nazwy oraz instrukcje „jak dodać…” (domenę, trasę, akcję,
podpolecenie, komponent strony, pole ustawień). Projekt, z którego wynikają te zasady, z pełnym uzasadnieniem i tabelą przeniesienia modułów, jest w audycie:
[Projekt architektury](../docs/audyt-2026-10-18/P0-projekt-architektury.md); zasady wykonania zmian: [Plan naprawy](../docs/audyt-2026-10-18/P1-plan-naprawczy.md).
Decyzje, na których opierają się zasady: [Decyzje właściciela](decyzje-wlasciciela.md).

## Warstwy i zależności
Kod programu leży w `app/danaco_diagnostic/`. Moduł importuje tylko „w dół”: z warstwy o niższym albo równym numerze.

| Warstwa | Pakiet | Zawartość | Może importować |
|---|---|---|---|
| 0 | `rdzen/` | błędy, dziennik, zapis atomowy, kontekst próbki, czas, teksty polskie, uruchamianie poleceń, maskowanie sekretów, uprawnienia procesu, pamięć procesu, opis akcji, adresy IP, wersja | tylko `rdzen` i bibliotekę standardową |
| 1 | `ustawienia/` | model ustawień, wartości domyślne, walidacja po domenach, wczytanie | warstwę 0 |
| 2 | `wspolne/`, `interfejs/` | dostęp do systemu bez wiedzy o domenach (systemd, Caddy, DNS, WireGuard, ACL, git, SMTP, bezpieczne ścieżki, zasady kosza) i wiedza o Danaco (obiekty krytyczne, opisy usług, harmonogramy, klucze dostępu kont); składanie strony | warstwy 0–1 i własną |
| 3 | `zbieracze/` | sekcje stanu serwera, trend, alarmy, złożenie stanu | warstwy 0–2 i własną |
| 4 | `domeny/<domena>/` | logika jednej dziedziny: odczyty na żądanie, akcje, wątki domeny, pliki danych domeny | warstwy 0–3, własną domenę bez ograniczeń; inne domeny wyłącznie przez ich `__init__.py` |
| 5 | `akcje/` | rejestr akcji i odczytów, orkiestracja (`Akcje`), polecenia podpisane, historia napraw | warstwy 0–4 |
| 6 | `http/` | serwery HTTP, obsługa żądania, rejestr tras, błędy i limity, trasy po domenach | warstwy 0–5 |
| 7 | `usluga/`, `polecenia/` | kompozycja współpracowników, cykl życia wątków, polecenia wiersza poleceń | wszystko |

Reguły:
1. Import tylko w dół; w warstwie 4 między domenami tylko przez `__init__.py` domeny docelowej; cykli na poziomie modułów nie ma. Pilnują tego `testy/architektura/test_warstwy.py`
   (graf importów z drzewa składni, macierz dozwolonych kierunków) i `test_cykle.py`; obie mają zamrożone dzisiejsze naruszenia, a lista nie rośnie.
2. Zależność „w górę” jest dozwolona tylko przez wstrzyknięcie wywołania do `Kontekst` (`rdzen/kontekst.py`) albo przez konstruktor współpracownika w kompozycji usługi.
3. Każdy podpakiet ma `__init__.py` z docstringiem (jedno zdanie: co to za warstwa albo domena), a domena dodatkowo `KODY_BLEDOW` i `__all__`. Nazwy prywatne modułu (`_nazwa`)
   nie są importowane z innego pakietu.
4. Moduł zna tylko swoją domenę danych: pliki w `data/<domena>/` i w katalogu sekretów zapisuje wyłącznie moduł domeny (nie warstwa HTTP, nie usługa).

Dawne nazwy modułów, które leżą bezpośrednio w `app/danaco_diagnostic/`, to aliasy zgodności (pierwszy wiersz docstringu: „Alias zgodności…” i wskazanie nowej ścieżki): nowy kod importuje
nowe ścieżki, a aliasy znikną po przepisaniu importów (pozycja w [zadłużeniu](zaleglosci.md#zadłużenie-z-iteracji-18102026)). Test `testy/architektura/test_aliasy.py` pilnuje, że treść aliasu jest zgodna ze wzorem i że alias
wskazuje przeniesiony moduł.

## Domeny
Każda domena odpowiada za jedną dziedzinę i za jej kontrakt zewnętrzny (trasy, akcje, podpolecenia, pliki danych). Opis modułów domeny: `README.md` w jej katalogu.

| Domena (`domeny/…`) | Odpowiada za |
|---|---|
| `wlasciciel` | hasło, sesje strony, jednorazowe klucze akcji, podpisy między serwerami, logowanie dwuetapowe, klucze dostępu urządzeń (WebAuthn), profil, subskrypcje push, adresy logowań |
| `serwery` | inne serwery Danaco (stan, polecenia podpisane, SSH), wspólny wykonawca lokalnie i przez SSH, dodawanie i usuwanie serwerów, test i naprawa połączeń, tunel |
| `pliki` | eksplorator, kosz, kopiowanie, pakowanie, właściwości, uprawnienia, punkty przywracania z kopii, katalog terminala, historia ścieżki, łańcuch wykonawcy operacji |
| `zarzadzanie` | konta serwera, zapora, Fail2ban, porty Dockera, kontenery, witryny Caddy, dziennik systemowy, dyski na żądanie, lista procesów, usługi systemd, zadania zaplanowane, klucze SSH i dostęp, maszyny wirtualne, sesje Code CLI, klucze dostępu GitHuba |
| `aktualizacje` | zadanie instalacji aktualizacji, akcje aktualizacji, wstrzymanie pakietów |
| `alarmy` | wyciszenia alarmów, powiadomienia e-mail i push o alarmach |
| `strony` | sprawdzanie stron i usług firmy, cele, sondy, historia dostępności, „Sprawdź teraz” |
| `odwiedziny` | zbieranie z dzienników Caddy, baza SQLite, klasyfikacja ruchu, lokalizacja, Search Console, zapytania |
| `poczta` | klient Stalwart, operacje na poczcie, przekazywanie w Cloudflare, wykonanie na serwerze poczty |
| `asystent` | proces Code CLI asystenta, rozmowy, załączniki, ustawienia, mowa |
| `terminal` | terminal w przeglądarce: PTY, konsole z modelu dostępów, wznawianie |
| `repozytorium_konfiguracji` | podgląd, historia, edycja, cofanie i wdrożenie plików `/<serwer>/danaco-config` |
| `konfiguracja_code_cli` | zaplecze zakładki Danaco Config: miejsca, zasoby, uruchomienia i zgodność, hooki, wersje Code CLI, synchronizacja, publikacja |
| `konta_modelu` | konta modelu Danaco Official, klucze dostępu, reguły przełączania, logowanie do subskrypcji |
| `koszty` | agregacja kosztów, cennik, limity ze schematu, alarmy przy 80 % i 100 % |
| `zlecenia` | Centrum zleceń: odczyt stanu agentów, akcje, nadzór |
| `wydania` | wydania ze strony: stan, kontrola, podgląd, postęp, zadania `systemd-run` |
| `dostepy` | model dostępów, klucze, skutki w danaco-config, połączenie z komputerem właściciela |
| `danaco_too` | stan rdzenia Danaco Too, akcje, rozmowa |

Nazwy ścieżek API i pól JSON zostają tam, gdzie są angielskie (kontrakt zewnętrzny, decyzja D-04): polskie są nazwy pakietów, modułów, funkcji i klas, które je obsługują.

## Zasady kodu
- **Rozmiar.** Cel: moduł do 600 wierszy (granica 800), funkcja do 60 wierszy treści i złożoności 12, klasa do 25 metod publicznych, moduł trasy HTTP do 300 wierszy. Raport `testy/architektura/test_rozmiary.py`
  pokazuje przekroczenia z listą wyjątków i terminem podziału; reguły `C901` i `PLR0915` są w `pyproject.toml` wyłączone z komentarzem (decyzja D-08).
- **Błędy.** Jedna hierarchia w `rdzen/bledy.py`: `BladProgramu` z polami `kod`, `komunikat`, `dodatkowe`, a od niej `BladAkcji` (odmowa widoczna dla klienta), `BladZrodla`, `BladPolecenia`, `BladLimituCzasu`,
  `BladUstawien`; wyjątki domen (np. `BladPliku`) dziedziczą z `BladAkcji`. Kody błędów należą do domen (`KODY_BLEDOW` w `__init__.py` domeny); spis wszystkich: [Kontrakt API](kontrakt-api.md#kody-błędów).
  Komunikat wyjątku jest po polsku i nadaje się dla właściciela; szczegóły techniczne idą do dziennika przez `dziennik.blad_zrodla(zrodlo, blad)`, nigdy do odpowiedzi HTTP.
  `except Exception` wolno tylko na granicach (pętla wątku, `bezpiecznie()` zbieracza, obsługa HTTP, wiersz poleceń) z komentarzem `# noqa: BLE001 — powód`; pilnuje `test_wyjatki.py`.
- **Dziennik.** `rdzen/dziennik.py` to jeden obiekt `dziennik`. Wpisy dziennika akcji (`dziennik.akcja`, plik `akcje-RRRR-MM.jsonl`) piszą tylko warstwa akcji i moduły akcji domen; trasa HTTP woła tylko serwis domeny.
- **Zapis atomowy.** Każdy zapis pliku stanu, danych albo sekretów idzie przez `rdzen/pliki.py` (`zapisz_atomowo`, `zapisz_atomowo_w_katalogu`). Nowy kod nie używa `write_text` ani `open(…, "w")` dla plików danych;
  pilnuje `test_zapis_atomowy.py`.
- **Żywe ustawienia.** Współpracownicy usługi dostają ustawienia przez jeden obiekt „ustawień żywych” z kompozycji usługi, nie przez własne kopie, więc zmiana ustawień jest widoczna bez ponownego składania.
- **Zależności.** Tylko biblioteka standardowa Pythona; `cryptography` i PyYAML wyłącznie jako zależności opcjonalne z importem leniwym (decyzja D-12).
- **Kontrakt zewnętrzny.** Ścieżki API, format stanu, lista i nazwy akcji, podpolecenia, pola ustawień, nazwy plików w katalogach sekretów, danych i stanu, jednostki systemd, polecenia instalatora i narzędzia wydań,
  pola JSON odpowiedzi są zamrożone w `app/testy/kontraktowe/kontrakt/`. Zmiana kontraktu to zmiana pliku kontraktu w tym samym zatwierdzeniu, z opisem w dokumentacji.

## Interfejs
Strona leży w `app/szablon/`: `index.html` jest punktem montowania (metadane, kontenery `data-komponent` i dwa bloki wygenerowane z manifestu), `manifest.json` jest jedynym źródłem kolejności arkuszy
i modułów oraz składu pakietów na żądanie, `komponenty/<nazwa>/` to komponenty (arkusz, moduł ES, opis, czasem fragment `.html`), `wspolne/` to moduły wspólne, `style/` to motyw, podstawa i układ.
Pakiety zewnętrzne (edytor kodu, terminal) leżą w `edytor/` i `terminal/`. Opis katalogu: `app/szablon/README.md`; opis komponentów: `app/szablon/komponenty/README.md`.
- **Nazwa komponentu** jest jego jedyną tożsamością: klasy CSS z przedrostkiem `<nazwa>-`, kontener `data-komponent="<nazwa>"`, fragment `<nazwa>.html`, wpisy w manifeście. Nazwy są unikalne w całym drzewie.
- **Kaskada.** Przy równej specyficzności wygrywa arkusz wpisany później. Kolejność arkuszy jest jawna i testowana (`kontrakt/kaskada.json`, `test_kolejnosc_kaskady.py`); komponent rozszerzający cudzy element stoi po nim
  i zmienia wygląd zmienną CSS, nie regułą na cudzej klasie.
- **Importy.** Moduły podstawowe nie importują komponentów; komponenty domenowe importują moduły podstawowe i własne pliki. Grupy komponentów zapisane są w polu `grupa` manifestu (decyzja D-05).
- **Teksty** dla właściciela są po polsku, bez żargonu, w słowniku z części „Język i nazwy”; słowniczek nazw elementów strony: [Obsługa strony](obsluga-strony.md#słowniczek).

## Testy
Testy leżą w `app/testy/`; nowe powstają w podkatalogach według tego, co sprawdzają (opis układu: `app/testy/README.md`).
- `jednostkowe/<warstwa albo domena>/` — testy modułów; `pomoce/` — wspólne podstawy, atrapy i dane próbne (decyzja D-45: „atrapa”).
- `kontraktowe/` — kod porównany z plikami zamrożonymi w `kontrakt/`; `architektura/` — warstwy, cykle, rozmiary, słownictwo, wyjątki, zapis atomowy, README katalogów, aliasy.
- `dokumentacja/` — zgodność dokumentacji z repozytorium: podział README, tabele z kontraktu, odsyłacze, wykazy README ([opis](../app/testy/dokumentacja/README.md)).
- `przegladarka/` i `e2e/` — scenariusze w przeglądarce i test od początku do końca na usłudze próbnej; `modele_js/` — logika modułów strony bez DOM.
- Przed zatwierdzeniem: `ruff check app` bez błędów i testy zmienianych modułów; przed wydaniem pełny przebieg `cd app && /usr/bin/python3 -m testy.rownolegle jednostkowe`.

## Język i nazwy
Wszystko po polsku, identyfikatory bez znaków diakrytycznych. Angielskie zostają tylko nazwy własne i cudze API (Code CLI, Caddy, systemd, WebAuthn, OAuth, GitHub, Stalwart, Cloudflare, MMDB, Search Console, pola
cudzych formatów JSON, zmienne środowiska cudzych programów) oraz kontrakt zewnętrzny (decyzja D-04). Trzy słowa wskazane decyzją D-123 nie występują w tekstach dla właściciela ani we własnych identyfikatorach;
ich wzorce i lista cudzych nazw, które są wyjątkami, leżą w `testy/architektura/test_slownictwo.py` (zapisane tak, żeby sam test ich nie zawierał). Teksty dla właściciela są krótkie i bez żargonu;
dokumentacja opisuje stan bieżący: bez komentarzy-dzienników z datami, bez kodów planów (zamiast nich „(decyzja D-…)”).

| Zamiast | Piszemy | Decyzja |
|---|---|---|
| „drugi serwer”, „oba serwery” | „inny serwer Danaco”, „pozostałe serwery”, „sąsiad” | — |
| „serwer akcji” | „serwer naprawczy” (ustawienie nadal `serwer_akcji`) | D-31 |
| „jednostka” w tekstach dla właściciela | „usługa”, „element systemu” | — |
| „timer”, „czasomierz” | „harmonogram”, „zadanie zaplanowane”; „timer” tylko jako nazwa jednostki systemd | D-22 |
| „token” | „klucz dostępu”; „hasło dostępu” tylko dla haseł kont | D-35 |
| „commit”, „push”, „rewizja” | „zatwierdzenie”, „wysłanie do GitHuba”, „wersja zmiany” | D-23 |
| „przedsionek” | „staging” | D-23 |
| „restore point” | „punkt przywracania” | D-43 |
| „wolumen” | „wolumin” | D-40 |
| „restart” | „ponowne uruchomienie” | — |
| „Uwaga” (poziom bursztynowy) | „Ostrzeżenie” | D-32 |
| „panel” jako cały program | „strona” (to, co widzi właściciel) albo „program”; „panel” tylko panel nawigacji i panel asystenta | D-31 |
| „admin”, „administrator” | konto `danaco-official`, „właściciel”; „administrator” tylko w kolumnie „Kto tworzy” README | D-31, D-125 |
| „mock”, „stub” | „atrapa” | D-45 |
| „CPU”, „swap” | „procesor”, „pamięć zapasowa” | — |
| „więzienie” (Fail2ban) | „reguła Fail2ban” | — |
| „akcja”, „działanie”, „czynność” | „naprawa” — akcja z listy przez okno skutków; „działanie” — kolumna z przyciskami; „akcja” tylko w kodzie | D-33 |
| „Danaco Diagnostyka”, „pulpit stanu serwerów” | „Stan serwerów Danaco” (tytuł, manifest, powiadomienia); „usługa diagnostyki” dla procesu | D-30 |

Konta: `danaco-official` (właściciel), `danaco-diagnostic-agent` (asystent panelu), `danaco-agent` (sesje agentów); `danaco-diagnostic` to wyłącznie nazwa programu i usługi (decyzja D-125).

## Jak dodać…
Po każdej zmianie: `ruff check app`, testy zmienianego modułu oraz `cd app && /usr/bin/python3 -m unittest testy.dokumentacja testy.architektura.test_readme_katalogow -q` i
`python3 narzedzia/dokumentacja/tabela_tras.py --sprawdz`.

### Domenę
1. Katalog `app/danaco_diagnostic/domeny/<nazwa>/` (nazwa po polsku, bez znaków diakrytycznych) z `__init__.py`: docstring z jednym zdaniem, `KODY_BLEDOW: dict[str, HTTPStatus]` i `__all__` z nazwami modułów,
   bez importów modułów domeny (cykle).
2. `README.md` katalogu z sekcjami „Cel”, „Kto korzysta”, „Wykaz” (kolumny: plik, rola z warstwą, kto tworzy — „administrator”, trwały) i „Sprzątanie”; sprawdza go `test_readme_katalogow`.
3. Moduły importują warstwy 0–3 i własną domenę; inne domeny tylko przez ich `__init__.py`; zależność od wyższych warstw przez wstrzyknięcie do `Kontekst`.
4. Pliki danych domeny mają nazwy jako stałe modułu domeny i są zapisywane przez zapis atomowy; trwałe pliki dopisz do `data/README.md`.
5. Testy w `app/testy/jednostkowe/domeny/<nazwa>/` (z `__init__.py` i README); dopisz domenę do tabeli w tym dokumencie.

### Trasę HTTP
1. Funkcja trasy w module warstwy HTTP dla tej domeny (`http/trasy/<domena>.py`) przyjmuje opis żądania i zwraca odpowiedź; zarejestruj ją w rejestrze tras z deklaracją: metoda, wzór ścieżki,
   wymaganie sesji (brak, wymagana, wymagana bez przedłużenia, zalogowany opcjonalnie), kontrola `Origin` strony, limit treści i dostępność dla konta próbnego („dowody”). Trasa tylko woła serwis domeny.
2. Błędy zgłaszaj wyjątkiem z kodem z `KODY_BLEDOW` domeny; nowy kod to nowy wiersz tej tabeli ze statusem HTTP.
3. Kontrakt: `python3 narzedzia/kontrakt/trasy_api.py --zapisz` odświeża `trasy-api.json`, kody błędów odświeżasz w `kody-bledow.json`; testy: `cd app && /usr/bin/python3 -m unittest discover -s testy/kontraktowe -t . -q`.
4. Dokumentacja: grupa tras w `narzedzia/dokumentacja/opisy-kontraktu.json` (`grupy_tras`), potem `python3 narzedzia/dokumentacja/tabela_tras.py --zapisz`; zachowanie trasy opisz w dokumencie tematycznym
   ([Kontrakt API](kontrakt-api.md) tylko dla tabel i zasad wspólnych).

### Akcję
1. Moduł akcji domeny (`domeny/<domena>/akcje.py` albo `<temat>_akcje.py`) wystawia `AKCJE` (nazwy), `OPISY`, funkcję wykonania, opcjonalnie `WALIDATORY_CELU`; opis skutków i ryzyko akcja wylicza z żywych danych
   w przygotowaniu (okno potwierdzenia pokazuje je właścicielowi, decyzja D-119).
2. Wpisz moduł do rejestru akcji (`akcje/rejestr.py`); dziennik akcji pisze moduł akcji, nie trasa.
3. Kontrakt: odśwież `akcje.json` (patrz docstring `testy/kontraktowe/test_lista_akcji.py`); `test_nazwy_akcji` pilnuje spójności nazw w całym pakiecie.
4. Dokumentacja: domena i opis akcji w `opisy-kontraktu.json` (`akcje`), `tabela_tras.py --zapisz`, reguły i przebieg w [Akcje](akcje.md). Akcja, która ma działać na innym serwerze Danaco, idzie podpisanym poleceniem
   ([Akcje › Akcje na innym serwerze](akcje.md#akcje-na-innym-serwerze)).
5. Strona: przycisk w komponencie obszaru otwiera okno naprawy; tytuł okna i tekst skutku są po polsku (D-33).

### Podpolecenie programu
1. Moduł podpolecenia w `polecenia/` z definicją parsera (nazwa, argumenty, wybory, opis w `pomoc`) i funkcją wykonania; dopisz go do wykazu `POLECENIA`.
2. Kontrakt: odśwież `podpolecenia.json` (patrz docstring `testy/kontraktowe/test_podpolecenia.py`); tabela w [Kontrakt API](kontrakt-api.md#podpolecenia-programu) powstaje z niego sama (`tabela_tras.py --zapisz`).
3. Podpolecenie wywoływane na innym serwerze Danaco musi być wpisane w sudoers konta zdalnego ([Ekran „Dostępy”](ekran-dostepy.md)).

### Komponent strony
1. Katalog `app/szablon/komponenty/<nazwa>/` (`kebab-case`, po polsku): `<nazwa>.js` (moduł ES), `<nazwa>.css`, opcjonalnie `<nazwa>.html` ze stałymi znacznikami, `README.md` (Cel, Kto korzysta, Wykaz, Sprzątanie).
2. Wpisy w `app/szablon/manifest.json`: `arkusze` i `moduly` (jako `komponent:<nazwa>`), `kontenery` (gdy `index.html` ma kontener `data-komponent`), `pakiety_na_zadanie` (gdy komponent ładuje się dopiero po wejściu na trasę),
   `zaleznosci_kaskady` (gdy rozszerza cudzy element).
3. `python3 -m narzedzia.interfejs.generuj_index` z korzenia repozytorium przepisuje bloki w `index.html`; kolejność arkuszy i modułów skopiuj do `app/testy/kontraktowe/kontrakt/kaskada.json` w tym samym zatwierdzeniu.
4. Trasa widoku i wpis w nawigacji w modułach wspólnych; teksty według słownika z części „Język i nazwy”; zmiana wyglądu cudzego elementu tylko zmienną CSS.
5. Testy przeglądarkowe w `app/testy/przegladarka/`; opis komponentu w [Obsługa strony](obsluga-strony.md).

### Pole ustawień
1. Pole w modelu ustawień (`ustawienia/model.py`), wartość domyślna (`ustawienia/domyslne.py`) i walidacja w module sekcji; pole bez wartości domyślnej tylko wtedy, gdy brak wartości ma zatrzymać funkcję (jak `asystent.uzytkownik`).
2. Kontrakt: `cd app && /usr/bin/python3 -m testy.kontraktowe.test_ustawienia_pola --zapisz`; wartości startowe serwerów w `diagnostic-config/`.
3. Dokumentacja: znaczenie pola w [Ustawienia](ustawienia.md) (ręczna tabela „Znaczenie pól”; test sprawdza, że każde pole najwyższego poziomu ma opis).
