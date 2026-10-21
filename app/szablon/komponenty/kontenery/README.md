# kontenery

## Cel
Obszar „Kontenery”: stan kontenerów, uruchamianie, zatrzymywanie, restart, wstrzymywanie i wznawianie, usuwanie (także działającego, po zatrzymaniu), dziennik oraz woluminy i katalogi.

## Kto korzysta
- Moduły importujące: `komponenty/okno-naprawy/okno-naprawy.js`, `komponenty/samouczek/samouczek.js`, `komponenty/szczegoly/szczegoly.js`, `wspolne/rejestr-obszarow.js`, `wspolne/zarzadzanie.js`.
- Publiczny interfejs (eksporty): `STANY_KONTENEROW`, `ZDROWIE_KONTENEROW`, `kontenery`, `zlyKodKontenera`, `problemKontenera`, `plakietkaStanuKontenera`, `ocenaObszaruKontenery`, `trescKontenery`, `pobierzMontowania`, `sekcjaMontowanKontenera`, `panelKontenera`, `dziennikKontenera`, `pobierzDziennikKontenera`, `sekcjaDziennikaKontenera`.
- Punkty styku: klasy z przedrostkiem `kontenery-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `kontenery.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `kontenery.js` | moduł ES komponentu | administrator | tak |
| `containers-view.js` | widok obszaru „Kontenery” (pakiet „obszary”): lista, szczegóły z woluminami, filtr projektu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
