<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# file-editor

## Cel
Widok edytora plików w pakiecie na żądanie `file-editor`, złożony ze wspólnych klocków widoków: akcja główna „Zapisz” i „Więcej ▾” (formatowanie, porównanie z kopią, pobranie, Właściwości, wyjście do katalogu, zamknięcie karty i pozostałych) w szkielecie strony, karty otwartych plików (`?karta=`) na `page-tabs` (znacznik ● przy niezapisanych zmianach), wczytywanie i błąd odczytu przez `Resource`, tryb tylko do odczytu z powodem, zapis jako czynność w oknie `confirm` (różnice, kopia poprzedniej wersji w koszu, suma SHA-256 po zapisie, ryzyko i odwracalność, hasło dla plików chronionych, osobna zgoda na zapis bez kopii), konflikt zmiany pliku na dysku jako osobne potwierdzenie „Porównaj i zapisz”, formatowanie i kontrola JSON i YAML, skrót `Ctrl+S` jako przygotowanie zapisu. Edytor kodu (CodeMirror), szkic niezapisanych zmian i pytanie przy wyjściu zostają w programie głównym (`components/editor`).

## Kto korzysta
- Trasa `#/serwer/<serwer>/edycja/<ścieżka>` (rejestr tras: `lazyPackage: "file-editor"`, `loader: "fileEditorView"`); program główny woła pakiet przez `components/editor/editor.js` (`mountFileEditor`, `prepareFileSave`).
- API: `/api/file-editor/state|prepare|save|format` (zaplecze: `danaco_diagnostic/file_editor.py` i `file_editor_service.py`) oraz, dla plików większych niż 2 MiB (odpowiedź `za-duzy` na pełny odczyt), `/api/file-editor/chunked/open|read|search|line|begin|chunk|prepare|save|cancel` (zaplecze: `file_editor_chunked.py` i `file_editor_chunked_service.py`).
- Klocki: `confirm` (okno zapisu), `page-tabs`, `resource-state`, `fact-list`; pole hasła i różnice dopisuje do okna `fileEditorExtras` (klocek `confirm` nie ma slotu na treść — zgłoszenie do klocka).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | danaco-official | tak |
| `file-editor.js` | widok, akcje szkieletu, karty, okno zapisu, sprawdzanie zmian pliku, formatowanie | danaco-official | tak |
| `file-editor-model.js` | logika bez DOM (karty, tryb odczytu, podsumowanie podglądu, komunikaty); testy w node | danaco-official | tak |
| `file-editor-chunked.js` | tryb porcjowy dla plików większych niż 2 MiB (do 1 GiB): okno fragmentu, nawigacja, przejście do wiersza i przesunięcia, szukanie, łaty, zapis z porcjami surowych bajtów do 8 MiB i oknem potwierdzenia, podgląd szesnastkowy plików binarnych | danaco-official | tak |
| `file-editor-chunked-model.js` | logika trybu porcjowego bez DOM (okno, łaty, plan odczytu bez nakładania, podział na porcje po granicy znaku, przesunięcia, zakończenia wierszy, komunikaty); testy w node | danaco-official | tak |
| `file-editor.css` | style okna zapisu (szerokość, różnice, pole hasła), plakietek i paska trybu porcjowego | danaco-official | tak |

## Sprzątanie
Karty plików leżą w pamięci karty przeglądarki (`sessionStorage`, do 12 na serwer) i znikają z jej zamknięciem; nic nie przyrasta po stronie serwera poza wpisami historii i kopiami poprzednich wersji w koszu. Zapis w trybie porcjowym zostawia tymczasowy plik z nową treścią w `data/editor-duzy/<sesja>` usługi (do 1 GiB na sesję) tylko do zapisu, anulowania, błędu albo wygaśnięcia sesji (domyślnie 10 minut od ostatniej porcji); osierocone katalogi usługa usuwa przy starcie. Niezapisane łaty trybu porcjowego leżą w pamięci strony (do 64 MiB) i znikają z jej zamknięciem.
