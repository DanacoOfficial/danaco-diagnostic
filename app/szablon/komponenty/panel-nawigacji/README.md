# panel-nawigacji

## Cel
Panel ze wszystkimi stronami programu wysuwany pod nagłówkiem. Siedem tematów i ich strony (opisy obszarów, grupy serwera Stan / Usługi / Utrzymanie / Pliki / Bezpieczeństwo) dostarcza rejestr tras `wspolne/route-registry.js` przez `modelNawigacji` w `komponenty/naglowek`; opisy w panelu są jednowierszowe (pełny tekst w dymku), żeby panel mieścił się w oknie 900 px.

## Kto korzysta
- Moduły importujące: `komponenty/naglowek/naglowek.js`, `wspolne/historia-przegladarki.js`.
- Publiczny interfejs (eksporty): `serwerPanelu`, `terminalDlaPanelu`, `rysujPanel`, `panelOtwarty`, `zamknijPanel`, `przygotujPanelNawigacji`.
- Punkty styku: klasy z przedrostkiem `panel-nawigacji-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `panel-nawigacji.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `panel-nawigacji.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
