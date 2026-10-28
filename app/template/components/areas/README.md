# obszary

## Cel
Panel obszarów serwera: lista obszarów z licznikami uwag i przełącznik serwera.

## Kto korzysta
- Moduły importujące: `components/area-page/area-page.js`.
- Publiczny interfejs (eksporty): `panelObszarow`.
- Punkty styku: klasy z przedrostkiem `obszary-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `areas.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `areas.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
