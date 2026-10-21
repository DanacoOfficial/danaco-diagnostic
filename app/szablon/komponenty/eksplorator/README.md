# eksplorator

## Cel
Eksplorator plików serwera. W programie głównym zostają żądania do usługi i lista katalogu (`eksplorator.js`); widok — pasek akcji w szkielecie strony („Wyślij pliki” i „Więcej ▾”),
lista na `data-table` z filtrami (`filter-list`: szukaj, typ, rozmiar, data), Właściwości w `detail-panel` (`?panel=<nazwa>`) i wszystkie czynności w oknach `confirm` — jest w pakiecie na żądanie `files`.

## Kto korzysta
- Moduły importujące `eksplorator.js`: `komponenty/dyski/dyski.js`, `komponenty/edytor/edytor.js`, `komponenty/element-sciezki/element-sciezki.js`, `komponenty/file-editor/file-editor.js`, `komponenty/historia-napraw/historia-napraw.js`, `komponenty/kopie/kopie.js`, `komponenty/kosz/kosz.js`, `komponenty/maszyny/maszyny.js`, `komponenty/poczta/poczta.js`, `komponenty/procesy/procesy.js`, `komponenty/przywracanie-kopii/przywracanie-kopii.js`, `komponenty/shared-files/shared-files.js`, `komponenty/uprawnienia/uprawnienia.js`, `komponenty/wlasciwosci/wlasciwosci.js`, `komponenty/zadania/zadania.js`, `wspolne/rysowanie-widoku.js`, `wspolne/widoki.js`, `wspolne/zarzadzanie.js`.
- Publiczny interfejs `eksplorator.js` (eksporty): `rodzicSciezki`, `polaczSciezke`, `bladApi`, `zapytaniePlikow`, `pobierzListe`, `odswiezListe`, `pobierzPlik`, `bladKopii`, `LIMIT_EDYCJI_B`, `widokPliki` (szkielet widoku z pakietu `files`), `przewinDoWskazanegoPliku`, `ROZSZERZENIA_OBRAZOW`, `wczytajPodglad`, `otworzPodgladPdf`, `wczytajEdycje`, `trescEdytora`.
- Pakiet `files` (`eksplorator-widok.js`, `eksplorator-operacje.js`, `../wlasciwosci/wlasciwosci-panel.js`) eksportuje `filesView`.
- Punkty styku: klasy z przedrostkiem `eksplorator-` należą wyłącznie do tego komponentu; selektory testów to atrybuty `data-files` (`page`, `path`, `name`, `message`, `upload-progress`, `upload-input`, `drop-zone`, `new-entry`, `go-to`, `operation-form`, `search-results`) i `data-akcja` (`files-upload`, `files-bulk-*`, `files-operation-*`, `files-search-*`, `files-props-*`, `panel-*`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `eksplorator.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `eksplorator.js` | moduł ES w programie głównym: żądania `/api/pliki/*`, lista katalogu, podgląd obrazu, wczytanie pliku do edytora, szkielet `widokPliki` | administrator | tak |
| `eksplorator-widok.js` | moduł ES pakietu `files`: widok katalogu (szkielet, `Resource`, `filter-list`, `data-table`, `detail-panel`, formularze wpisów) | administrator | tak |
| `eksplorator-operacje.js` | moduł ES pakietu `files`: czynności na plikach z oknami `confirm` (do kosza, zmiana nazwy, nowy katalog, wysyłanie, pobieranie, kopiowanie, przenoszenie, ZIP) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
