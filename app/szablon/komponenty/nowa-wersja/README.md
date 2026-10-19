# nowa-wersja

## Cel
Wykrywanie nowej wersji programu i przeładowanie strony.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/komunikacja.js`, `wspolne/pakiet-na-zadanie.js`, `wspolne/uruchomienie.js`, `komponenty/pasek-wierzch`,
  `komponenty/telefon`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `AKTUALIZACJA`
  - `wersjaStrony()` — Wersja tej strony (wstawiona przy składaniu) albo null, gdy nieznana; porównują ją z wersją usługi pakiety na żądanie.
  - `zarejestrujBlokadePrzeladowania(blokada)`
  - `zglosNowaWersje(wersja)` — Pakiet na żądanie przyniósł inną wersję programu niż ta strona: strona prosi o odświeżenie tą samą drogą co wykrycie nowej wersji.
  - `async sprawdzWersjeProgramu(poPowrocie)` — Wersję programu porównuje z tą, którą zwraca usługa ze strony, z której pochodzi ta strona (lekka trasa /api/zdrowie).
  - `przygotujSprawdzanieWersji()`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `nowa-wersja-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `nowa-wersja.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
