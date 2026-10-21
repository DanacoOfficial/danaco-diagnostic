# obszary

## Cel
Panel obszarów serwera (etap C3c): wybór serwera (równe kafelki z nazwą w jednym wierszu i znacznikiem alarmów jak w menu) i spis obszarów w pięciu grupach zgodnych z menu A′ (Sprzęt, System, Łączność, Bezpieczeństwo, Utrzymanie),
z nazwami pozycji jak w menu i znacznikami liczby uwag. Strony scalone w menu (Naprawy w Centrum napraw) nie mają własnej pozycji, a ich stan podnosi pozycję.

## Kto korzysta
- Moduły importujące: `komponenty/strona-obszaru/strona-obszaru.js`.
- Publiczny interfejs (eksporty): `panelObszarow`.
- Model bez DOM: `obszary-model.js` (grupy obszarów z rejestru tras, nazwy z menu, strony scalone, kafelki dla `tile-group` strony serwera; testy w `testy/modele_js/obszary-model.test.mjs`). Obszary spoza zakładek Serwery i Utrzymanie mają stałe miejsce: Kosz — Utrzymanie, Sesje i Agenci — System, Witryny Caddy — Łączność.
- Punkty styku: klasy z przedrostkiem `obszary-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach; selektory testów `data-grupa`, `data-obszar`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `obszary.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `obszary.js` | moduł ES komponentu | administrator | tak |
| `obszary-model.js` | grupy, nazwy i kafelki obszarów bez DOM | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
