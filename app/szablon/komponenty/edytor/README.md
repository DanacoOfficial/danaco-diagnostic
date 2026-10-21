# edytor

## Cel
Edytor plików w programie głównym: edytor kodu ładowany przy otwarciu pliku, szkic niezapisanych zmian (także karty edytora), pytanie przy opuszczaniu edytora i skrót `Ctrl+S`, który zleca zapis pakietowi `file-editor`. Widok edycji (karty, podgląd różnic, zapis z potwierdzeniem) jest w pakiecie na żądanie `komponenty/file-editor`.

## Kto korzysta
- Moduły importujące: `komponenty/eksplorator/eksplorator.js`, `komponenty/kosz/kosz.js`, `komponenty/nowa-wersja/nowa-wersja.js`, `wspolne/historia-przegladarki.js`, `wspolne/rysowanie-widoku.js`, `wspolne/uruchomienie.js`.
- Publiczny interfejs (eksporty): `szkicDoPrzywrocenia`, `przywrocSzkic`, `odrzucSzkic`, `edycjaNiezapisana`, `kartaEdytora`, `zaladujPakietEdytora`, `zamontujEdytor`, `zapytajOWyjscieZEdytora`, `widokEdycji` (pakiet `file-editor`).
- Punkty styku: klasy z przedrostkiem `edytor-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `edytor.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `edytor.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
