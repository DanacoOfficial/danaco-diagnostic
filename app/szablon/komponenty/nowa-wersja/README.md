# nowa-wersja

## Cel
Wykrywanie nowej wersji programu i przeładowanie strony.

## Kto korzysta
- Moduły importujące: `komponenty/pasek-wierzch/pasek-wierzch.js`, `komponenty/telefon/telefon.js`, `wspolne/komunikacja.js`, `wspolne/pakiet-na-zadanie.js`, `wspolne/uruchomienie.js`.
- Publiczny interfejs (eksporty): `AKTUALIZACJA`, `sprawdzWersjeProgramu`, `przygotujSprawdzanieWersji`, `wersjaStrony()` (wersja tej strony albo null), `zglosNowaWersje(wersja)`
  (pakiet na żądanie z inną wersją programu), `zarejestrujBlokadePrzeladowania(fn)` — rejestr blokad samoczynnego przeładowania: komponent z formularzem zgłasza funkcję zwracającą prawdę,
  gdy ma niezapisane zmiany (rejestracje komponentów w fali 2). Samoczynna próba przeładowania co 5 s, gdy czeka nowa wersja.
- Punkty styku: klasy z przedrostkiem `nowa-wersja-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `nowa-wersja.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
