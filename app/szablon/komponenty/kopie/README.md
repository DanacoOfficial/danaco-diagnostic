# kopie

## Cel
Obszar „Kopie”: stan kopii zapasowych, starsze sesje i dziennik sesji kopii.

## Kto korzysta
- Moduły importujące: `komponenty/aktualizacje/aktualizacje.js`, `wspolne/rejestr-obszarow.js`.
- Publiczny interfejs (eksporty): `ocenaObszaruKopie`, `odczytyNaZadanieDostepne`, `stronaOdczytu`, `pobierzStroneOdczytu`, `trescKopie`.
- Punkty styku: klasy z przedrostkiem `kopie-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `kopie.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `kopie.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
