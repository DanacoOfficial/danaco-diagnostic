# panel-nawigacji

## Cel
Panel ze wszystkimi stronami programu wysuwany pod nagłówkiem.

## Kto korzysta
- Moduły importujące: `komponenty/naglowek/naglowek.js`, `wspolne/historia-przegladarki.js`.
- Publiczny interfejs (eksporty): `OPISY_OBSZAROW_PANELU`, `serwerPanelu`, `terminalDlaPanelu`, `rysujPanel`, `panelOtwarty`, `zamknijPanel`, `przygotujPanelNawigacji`.
- Punkty styku: klasy z przedrostkiem `panel-nawigacji-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `panel-nawigacji.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `panel-nawigacji.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
