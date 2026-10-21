# file-editor

## Cel
Widok edytora plików w pakiecie na żądanie `file-editor`, złożony ze wspólnych klocków widoków: akcja główna „Zapisz” i „Więcej ▾” (formatowanie, porównanie z kopią, pobranie, Właściwości, wyjście do katalogu, zamknięcie karty i pozostałych) w szkielecie strony, karty otwartych plików (`?karta=`) na `page-tabs` (znacznik ● przy niezapisanych zmianach), wczytywanie i błąd odczytu przez `Resource`, tryb tylko do odczytu z powodem, zapis jako czynność w oknie `confirm` (różnice, kopia poprzedniej wersji w koszu, suma SHA-256 po zapisie, ryzyko i odwracalność, hasło dla plików chronionych, osobna zgoda na zapis bez kopii), konflikt zmiany pliku na dysku jako osobne potwierdzenie „Porównaj i zapisz”, formatowanie i kontrola JSON i YAML, skrót `Ctrl+S` jako przygotowanie zapisu. Edytor kodu (CodeMirror), szkic niezapisanych zmian i pytanie przy wyjściu zostają w programie głównym (`komponenty/edytor`).

## Kto korzysta
- Trasa `#/serwer/<serwer>/edycja/<ścieżka>` (rejestr tras: `lazyPackage: "file-editor"`, `loader: "fileEditorView"`); program główny woła pakiet przez `komponenty/edytor/edytor.js` (`mountFileEditor`, `prepareFileSave`).
- API: `/api/file-editor/state|prepare|save|format` (zaplecze: `danaco_diagnostic/file_editor.py` i `file_editor_service.py`).
- Klocki: `confirm` (okno zapisu), `page-tabs`, `resource-state`, `fact-list`; pole hasła i różnice dopisuje do okna `fileEditorExtras` (klocek `confirm` nie ma slotu na treść — zgłoszenie do klocka).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | danaco-official | tak |
| `file-editor.js` | widok, akcje szkieletu, karty, okno zapisu, sprawdzanie zmian pliku, formatowanie | danaco-official | tak |
| `file-editor-model.js` | logika bez DOM (karty, tryb odczytu, podsumowanie podglądu, komunikaty); testy w node | danaco-official | tak |
| `file-editor.css` | style okna zapisu (szerokość, różnice, pole hasła) i plakietek | danaco-official | tak |

## Sprzątanie
Karty plików leżą w pamięci karty przeglądarki (`sessionStorage`, do 12 na serwer) i znikają z jej zamknięciem; nic nie przyrasta po stronie serwera poza wpisami historii i kopiami poprzednich wersji w koszu.
