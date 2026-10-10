# edytor

## Cel
Edytor plików: edytor kodu ładowany przy otwarciu pliku, szkic niezapisanych zmian i pytanie przy opuszczaniu edytora.

## Kto korzysta
- Moduły importujące: `komponenty/eksplorator/eksplorator.js`, `komponenty/kosz/kosz.js`, `komponenty/nowa-wersja/nowa-wersja.js`, `wspolne/historia-przegladarki.js`, `wspolne/rysowanie-widoku.js`, `wspolne/uruchomienie.js`.
- Publiczny interfejs (eksporty): `szkicDoPrzywrocenia`, `edycjaNiezapisana`, `zamontujEdytor`, `zapytajOWyjscieZEdytora`, `widokEdycji`.
- Punkty styku: klasy z przedrostkiem `edytor-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `edytor.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `edytor.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
