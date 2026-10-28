# file-editor

## Cel
Widok edytora plików w pakiecie na żądanie `file-editor`: karty otwartych plików (`?karta=`), tryb tylko do odczytu z powodem, podgląd różnic przed zapisem, zapis jako czynność z potwierdzeniem (kopia poprzedniej wersji w koszu, suma SHA-256 po zapisie, wpis w historii, hasło dla plików chronionych), wykrycie zmiany pliku na dysku w trakcie edycji (konflikt), formatowanie i kontrola JSON i YAML, skrót `Ctrl+S` jako przygotowanie zapisu. Edytor kodu (CodeMirror), szkic niezapisanych zmian i pytanie przy wyjściu zostają w programie głównym (`components/editor`).

## Kto korzysta
- Trasa `#/serwer/<serwer>/edycja/<ścieżka>` (rejestr tras: `lazyPackage: "file-editor"`, `loader: "fileEditorView"`); program główny woła pakiet przez `components/editor/editor.js` (`mountFileEditor`, `prepareFileSave`).
- API: `/api/file-editor/state|prepare|save|format` (zaplecze: `danaco_diagnostic/file_editor.py` i `file_editor_service.py`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | danaco-official | tak |
| `file-editor.js` | widok, okno zapisu, karty, sprawdzanie zmian pliku, formatowanie | danaco-official | tak |
| `file-editor-model.js` | logika bez DOM (karty, tryb odczytu, podsumowanie podglądu, komunikaty); testy w node | danaco-official | tak |
| `file-editor.css` | style kart, plakietek i okna zapisu | danaco-official | tak |

## Sprzątanie
Karty plików leżą w pamięci karty przeglądarki (`sessionStorage`, do 12 na serwer) i znikają z jej zamknięciem; nic nie przyrasta po stronie serwera poza wpisami historii i kopiami poprzednich wersji w koszu.
