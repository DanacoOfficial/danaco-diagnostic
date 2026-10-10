# element-sciezki

## Cel
Pełna ścieżka pliku albo katalogu z działaniami (kopiowanie, otwarcie w eksploratorze, edytorze i terminalu).

## Kto korzysta
- Moduły importujące: `komponenty/dostep/dostep.js`, `komponenty/dyski/dyski.js`, `komponenty/historia-napraw/historia-napraw.js`, `komponenty/konta/konta.js`, `komponenty/kontenery/kontenery.js`, `komponenty/maszyny/maszyny.js`, `komponenty/procesy/procesy.js`, `komponenty/szczegoly/szczegoly.js`, `komponenty/witryny/witryny.js`, `komponenty/zadania/zadania.js`.
- Publiczny interfejs (eksporty): `elementSciezki`.
- Punkty styku: klasy z przedrostkiem `element-sciezki-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `element-sciezki.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `element-sciezki.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
