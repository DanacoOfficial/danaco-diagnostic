# panel-nawigacji

## Cel
Panel ze wszystkimi stronami programu wysuwany pod nagłówkiem.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/uruchomienie.js`, `komponenty/naglowek`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `OPISY_OBSZAROW_PANELU`
  - `serwerPanelu()` — Serwer, którego obszary pokazuje panel: wybrany w panelu, inaczej z bieżącej trasy, inaczej pierwszy.
  - `terminalDlaPanelu(serwer, poz, biezacy)` — Terminal działa na wybranym w panelu serwerze, więc stoi w temacie „Serwery” w kolumnie wyboru serwera (pod przeglądem, nie wydłuża najwyższej kolumny); nie ma go przy serwerach wyłączonych.
  - `rysujPanel(model)`
  - `panelOtwarty()`
  - `zamknijPanel(zFokusem)`
  - `przygotujPanelNawigacji()`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `panel-nawigacji-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `panel-nawigacji.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `panel-nawigacji.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
