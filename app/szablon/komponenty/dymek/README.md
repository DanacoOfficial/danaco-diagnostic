# dymek

## Cel
Dymki z opisami przy najechaniu i przy fokusie z klawiatury oraz opisy elementów z katalogu opisów.

## Kto korzysta
- Moduły importujące: `komponenty/asystent/asystent.js`, `komponenty/edytor/edytor.js`, `komponenty/kosz/kosz.js`, `komponenty/maszyny/maszyny.js`, `komponenty/odwiedziny/odwiedziny.js`, `komponenty/okno-naprawy/okno-naprawy.js`, `komponenty/tabela/tabela.js`, `komponenty/wstega/wstega.js`, `komponenty/wykres/wykres.js`, `wspolne/historia-przegladarki.js`, `wspolne/rysowanie-widoku.js`.
- Publiczny interfejs (eksporty): `dymek`, `opisZRejestru`, `pokazDymek`, `ukryjDymek`, `odswiezDymek`, `przywrocDymek` (D-1.1).
- Dymek wskazany w otwartym oknie leży w tym oknie; gdy okno zamyka się albo przerysowuje treść (`replaceChildren`), `przywrocDymek` (wołana z zamknięcia okna, `odswiezDymek`, `ustawDymek` i zdarzenia `close`) wraca z elementem `#dymek` do `document.body` (zgłoszenie #33).
- Punkty styku: klasy z przedrostkiem `dymek-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `dymek.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `dymek.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
