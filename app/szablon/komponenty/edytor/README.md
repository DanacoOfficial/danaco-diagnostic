# edytor

## Cel
Edytor plików: edytor kodu ładowany przy otwarciu pliku, szkic niezapisanych zmian i pytanie przy opuszczaniu edytora.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/rysowanie-widoku.js`, `wspolne/uruchomienie.js`, `wspolne/widoki.js`, `komponenty/eksplorator`,
  `komponenty/nowa-wersja`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `szkicDoPrzywrocenia(t, dane)`
  - `edycjaNiezapisana()`
  - `zamontujEdytor(t)`
  - `zapytajOWyjscieZEdytora(cel, przezCofniecie)`
  - `widokEdycji(t)`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `edytor-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `edytor.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `edytor.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
