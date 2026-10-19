# app/danaco_diagnostic/domeny/pliki

## Cel
Domena plików (warstwa 4): operacje eksploratora na serwerze (lista, odczyt i zapis, nowy katalog, zmiana nazwy, usuwanie do kosza,
pobieranie, wysyłanie, szukanie), kosz w eksploratorze (wpisy i operacje), przenoszenie i kopiowanie, pakowanie do ZIP, właściwości
i uprawnienia wpisów, punkty przywracania (kopie Veeam), katalog startowy terminala i historia zmian ścieżki. Wszystkie operacje
działają jako `danaco-diagnostic pliki <operacja> -` (lokalnie przez `systemd-run`, na innym serwerze Danaco przez SSH — zleca to serwer naprawczy
przez wykonawcę zdalnego z `serwery/zdalne.py`) w jednym łańcuchu wykonawców operacji (`lancuch.py`). Kody błędów domeny ze statusami HTTP: `KODY_BLEDOW`
w `__init__.py`.
Prymitywy ścieżek (`Katalog`, `otworz_katalog`, obiekty krytyczne, zapis obok, odmowy z błędów systemu) i zasady kosza leżą w warstwie 2
(`wspolne/sciezki.py`, `wspolne/zasady_kosza.py`); `eksplorator` je reeksportuje dla klientów dawnej ścieżki.

## Kto korzysta
- `polecenia/pliki.py` (podpolecenie `pliki`, przez łańcuch z `lancuch.py`), trasy `/api/pliki/*`, `/api/kosz/*`, `/api/kopie/punkt/*` w `http/trasy/` (`pliki.py`,
  `kosz.py`, `kopie.py`, `uprawnienia.py`), `usluga/kompozycja.py` (`PlikiSerwerow` z `serwerow.py`: wykonanie operacji na serwerze), moduły zarządzania (`dyski_szczegoly`, `konta_bezpieczenstwo`, `danaco_code_cli_sessions`, `git_repozytorium`,
  `repozytorium_konfiguracji`, `klucze_ssh`) — w fali 1 przez aliasy w korzeniu pakietu (`danaco_diagnostic.eksplorator`,
  `danaco_diagnostic.kosz_wpisy`, …), w fali 3 wprost z `domeny.pliki`.
- Testy: `app/testy/test_eksplorator*.py`, `test_kosz_wpisy.py`, `test_kopiowanie.py`, `test_archiwum_zip.py`, `test_wlasciwosci*.py`,
  `test_uprawnienia*.py`, `test_punkty_kopii.py`, `test_kopie_punkty_api.py`, `test_katalog_terminala*.py`, `test_historia_sciezki.py`,
  `test_ochrona_aliasow.py`, `test_wyscigi_dowiazan.py`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `__init__.py` | docstring domeny, `KODY_BLEDOW` (warstwa 4) | administrator | tak |
| `eksplorator.py` | operacje eksploratora (`lista`, `tekst`, `zapisz`, `katalog`, `zmien_nazwe`, `usun`, `pobierz`, `wyslij`, `szukaj`), punkt wejścia `main`/`wykonaj`; reeksport prymitywów z `wspolne` (warstwa 4) | administrator | tak |
| `pliki_krytyczne.py` | rozpoznanie plików krytycznych (sudoers, sshd, fstab, Caddy, jednostki systemd), ich oznaczanie na liście katalogu i sprawdzenie nowej treści programem narzędziowym przed podmianą — przy zapisie z edytora i przy wysyłaniu pliku (warstwa 4) | administrator | tak |
| `kosz_wpisy.py` | kosz: korzenie koszy, wpisy, lista i rozmiary, czas zniknięcia, montowania, prywatny katalog roboczy, kopiowanie drzewa obok celu (warstwa 4) | administrator | tak |
| `kosz_operacje.py` | kosz: przywracanie z konfliktami nazw, usuwanie, opróżnianie paczkami, wpis dziennika paczki, `wykonaj` z ochroną kosza przed zmianami (warstwa 4) | administrator | tak |
| `kopiowanie.py` | przenoszenie i kopiowanie wpisu do katalogu na tym samym serwerze z konfliktami nazw jak w koszu (warstwa 4) | administrator | tak |
| `archiwum_zip.py` | pakowanie pliku lub katalogu do ZIP pod nazwą tymczasową, dowiązania jako dowiązania (warstwa 4) | administrator | tak |
| `wlasciwosci.py` | właściwości wpisu z `lstat`, rozmiar katalogu na żądanie, suma SHA-256; składa wykonawców przenoszenia, kopiowania i pakowania (warstwa 4) | administrator | tak |
| `uprawnienia.py` | właściciel, grupa, prawa i dodatkowe prawa (ACL), także dla zawartości katalogu, z podglądem zmian i ostrzeżeniami o skutkach (warstwa 4) | administrator | tak |
| `podglady_uprawnien.py` | jednorazowe tokeny podglądu zmiany uprawnień (zmiana tylko z parametrami z podglądu; w pamięci usługi) (warstwa 4) | administrator | tak |
| `punkty_kopii.py` | punkty przywracania Veeam: montowanie tylko do odczytu, przywracanie pliku lub katalogu, porównanie (warstwa 4) | administrator | tak |
| `katalog_terminala.py` | sprawdzenie katalogu startowego terminala (operacja `katalog-terminala`, tylko odczyt) (warstwa 4) | administrator | tak |
| `historia_sciezki.py` | historia zmian jednej ścieżki z dziennika akcji (wpisy `pliki-*` i `kosz-*`) (warstwa 4) | administrator | tak |
| `serwerow.py` | adapter plików nad wykonawcą zdalnym (`serwery/zdalne.py`): listy operacji do odczytu i z limitem życia jednostki, wysyłanie strumieniem; polecenia, pobrania z jednorazowymi tokenami i kody wyjścia obsługuje wykonawca (warstwa 4) | administrator | tak |
| `lancuch.py` | łańcuch wykonawców operacji podpolecenia `pliki` (`zbuduj_wykonawce(ustawienia)`: kosz, uprawnienia, właściwości, punkty kopii, katalog terminala, repozytorium konfiguracji), dawniej w `__main__.polecenie_pliki`; dodaje pakiet W12 (warstwa 4) | administrator | tak |

## Sprzątanie
Nic nie przyrasta: moduły nie piszą własnych plików danych. Kosz zapisuje nakładka rm serwera i czyści zadanie zaplanowane serwera;
pliki tymczasowe zapisu (`.danaco-zapis-*`, `.danaco-wysylanie-*`, `.danaco-pakowanie-*`) i prywatny katalog roboczy kopii
(`.danaco-diagnostic-robocze`) znikają po operacji; montowania punktów kopii zamyka operacja `punkt-sprzatnij`.
