# shared-files

## Cel
Widok „Repozytorium plików” (`#/pliki-wspolne`) w pakiecie na żądanie `shared-files`: katalogi wspólnego magazynu plików Danaco z ustawień usługi (`pliki_wspolne.katalogi`) ze stanem i liczbami, szukanie po nazwie i treści, ulubione, wysyłanie pliku z limitem rozmiaru i bez nadpisywania. Przeglądanie i pobieranie idą przez istniejący eksplorator plików (linki, `/api/pliki/pobierz`).

## Kto korzysta
- Trasa `#/pliki-wspolne` (rejestr tras: `lazyPackage: "shared-files"`, `loader: "sharedFilesView"`).
- API: `/api/shared-files/overview|search|favorite` i `/api/pliki/wyslij?wspolne=<id>` (zaplecze: `danaco_diagnostic/shared_files.py`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | danaco-official | tak |
| `shared-files.js` | widok: karty katalogów, formularz szukania, wyniki, ulubione, wysyłanie | danaco-official | tak |
| `shared-files-model.js` | logika bez DOM (stan katalogu, komunikaty wyników, adres → formularz, kontrola pliku); testy w node | danaco-official | tak |
| `shared-files.css` | style kart i wyników | danaco-official | tak |

## Sprzątanie
Ulubione to plik `data/pliki-wspolne/ulubione.json` usługi (najwyżej `pliki_wspolne.maks_ulubionych` wpisów); nic innego nie przyrasta.
