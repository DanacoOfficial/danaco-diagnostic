# freshness

## Cel
Świeżość odczytu i odświeżanie w stałym miejscu każdej strony (prawy górny róg szkieletu): kropka stanu (bieżący odczyt, odczyt ręczny, nieaktualny odczyt, brak połączenia), format „odczyt sprzed 8 s” albo „dziś 11:57” i przycisk ⟳ z etykietą „Odśwież”. Stany i format liczy `wspolne/freshness-model.js`, etykiety daje `wspolne/labels.js`.

## Kto korzysta
- Moduły importujące: `komponenty/naglowek-strony/naglowek-strony.js`.
- Publiczny interfejs (eksporty): `freshnessIndicator`, `sharedStateFreshness`.
- Punkty styku: klasy z przedrostkiem `freshness-` należą wyłącznie do tego komponentu; przycisk ma atrybut `data-akcja="refresh"`, a wskaźnik `data-stan-odczytu` (selektory testów).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `freshness.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `freshness.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
