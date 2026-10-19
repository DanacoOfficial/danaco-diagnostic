# app/danaco_diagnostic/interfejs

## Cel
Warstwa 2 (interfejs): wszystko, co zamienia katalog `app/szablon/` w jedną stronę gotową do wysłania przeglądarce — bez wiedzy
o domenach programu. Składanie komponentów według `szablon/manifest.json` (jeden `<style>`, jeden skrypt programu, pakiety na żądanie),
generowanie strony z osadzonym stanem i polityką treści (skróty SHA-256), pliki aplikacji instalowanej (manifest PWA, service worker,
ikony) oraz pakiety edytora i terminala. Importuje tylko `rdzen`/korzeń pakietu (`pliki`, `ustawienia`, `wersja_programu`).

## Kto korzysta
`serwer.py` (trasy `GET /`, `/api/pakiet`, pliki aplikacji, pakiety edytora i terminala), `usluga/kompozycja.py` (`Strona`, `Aplikacja`),
`polecenia/strona.py` (podpolecenie `strona`), `polecenia/sprawdzenie.py` (kontrola szablonu), `releases.py` (kontrola rozmiaru strony),
`narzedzia/interfejs/generuj_index.py` (wpisy `index.html` z manifestu), testy `testy/test_strona.py`, `testy/test_skladanie_interfejsu.py`,
`testy/test_pakiety_na_zadanie.py`, `testy/kontraktowe/test_index_z_manifestu.py`, `testy/kontraktowe/test_kolejnosc_kaskady.py`,
`testy/jednostkowe/interfejs/*`. Dawne ścieżki `danaco_diagnostic/{skladanie_interfejsu,strona,aplikacja}.py` to aliasy tożsamościowe
(etap 1 migracji, usuwane w fali 3).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `__init__.py` | opis warstwy i lista modułów | administrator | tak |
| `katalog_komponentow.py` | warstwa 2: skanuje `komponenty/*/` i `komponenty/*/*/`, buduje słownik nazwa → katalog komponentu; błąd przy dwu katalogach o tej samej nazwie i przy komponencie bez `README.md`; `Komponent.grupa_katalogu` podaje grupę z nazwy katalogu nadrzędnego (po przegrupowaniu) | administrator | tak |
| `manifest.py` | warstwa 2: odczyt i sprawdzenie `szablon/manifest.json` (`wczytaj`), rozwiązanie wpisów `komponent:<nazwa>` na ścieżki arkuszy, modułów i pakietów na żądanie (`rozwiaz`; komponenty bez arkusza albo modułu pomijane); pole `grupa` (14 dozwolonych nazw w `GRUPY`, każdy komponent ma dokładnie jedną grupę zgodną z katalogiem nadrzędnym, gdy komponent leży w grupie) | administrator | tak |
| `skladanie.py` | warstwa 2: składa arkusze w jeden `<style>`, moduły ES w jeden skrypt w kolejności wczytywania i pakiety na żądanie (`zloz_szablon`, `zloz_pakiet`) według manifestu; wypełnia kontenery fragmentami `.html`; wynik pamięta do zmiany plików interfejsu (odciski sprawdzane co `ODSTEP_ODCISKOW_S`, składanie pod jedną blokadą); `PAKIETY_NA_ZADANIE` to widok pakietów z manifestu programu | administrator | tak |
| `strona.py` | warstwa 2: `wygeneruj` — strona z zasobami jako `data:`, osadzonym stanem, wersją programu i polityką treści ze skrótami skryptu, stylu oraz pakietów edytora i terminala (`zbuduj_polityke`); `polityka_strony` odczytuje politykę z gotowej strony dla nagłówka HTTP; `Strona` zapisuje plik atomowo | administrator | tak |
| `aplikacja.py` | warstwa 2: pliki aplikacji instalowanej (`PLIKI`: manifest PWA, service worker z wersją programu, ikony) i pakiety edytora oraz terminala ze skrótem SHA-256 do nagłówka ETag; nieznany adres to `KeyError` | administrator | tak |

## Sprzątanie
Nic nie jest tworzone na dysku poza plikiem strony zapisywanym przez `Strona.zapisz` (atomowo, w katalogu wyjścia usługi). Pamięci składania żyją w procesie.
