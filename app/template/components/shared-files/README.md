<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# shared-files

## Cel
Widok „Repozytorium plików” (`#/pliki-wspolne`) w pakiecie na żądanie `shared-files`, na wspólnych klockach: przegląd jako `Resource`, katalogi wspólnego magazynu plików Danaco z ustawień usługi (`pliki_wspolne.katalogi`), wyniki szukania po nazwie i treści (wiersz rozwijany z fragmentami) i ulubione jako `data-table` (akcje wiersza widoczne także na 400 px), akcja główna „Szukaj” i „Wyślij do: <katalog>” w szkielecie strony. Wysyłanie pliku (z limitem rozmiaru i bez nadpisywania) idzie przez okno `confirm`, dodanie i zdjęcie z ulubionych przez `undoableAction`. Przeglądanie i pobieranie idą przez istniejący eksplorator plików (linki, `/api/pliki/pobierz`).

## Kto korzysta
- Trasa `#/pliki-wspolne` (rejestr tras: `lazyPackage: "shared-files"`, `loader: "sharedFilesView"`); stan szukania w adresie (`?q=`, `?panel=` = katalog).
- API: `/api/shared-files/overview|search|favorite` i `/api/pliki/wyslij?wspolne=<id>` (zaplecze: `danaco_diagnostic/shared_files.py`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | danaco-official | tak |
| `shared-files.js` | widok: tabele katalogów, wyników i ulubionych, formularz szukania, wysyłanie | danaco-official | tak |
| `shared-files-model.js` | logika bez DOM (stan katalogu, komunikaty wyników, adres → formularz, kontrola pliku); testy w node | danaco-official | tak |
| `shared-files.css` | style formularza szukania i wyników | danaco-official | tak |

## Sprzątanie
Ulubione to plik `data/pliki-wspolne/ulubione.json` usługi (najwyżej `pliki_wspolne.maks_ulubionych` wpisów); nic innego nie przyrasta.
