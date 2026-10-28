# dymek

## Cel
Dymki z opisami przy najechaniu i przy fokusie z klawiatury oraz opisy elementów z katalogu opisów.

## Kto korzysta
- Moduły importujące: `components/assistant/assistant.js`, `components/editor/editor.js`, `components/trash/trash.js`, `components/vms/vms.js`, `components/visits/visits.js`, `components/repair-window/repair-window.js`, `components/table/table.js`, `components/ribbon/ribbon.js`, `components/chart/chart.js`, `common/browser-history.js`, `common/view-rendering.js`.
- Publiczny interfejs (eksporty): `dymek`, `opisZRejestru`, `pokazDymek`, `ukryjDymek`, `odswiezDymek`.
- Punkty styku: klasy z przedrostkiem `dymek-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `tooltip.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `tooltip.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
