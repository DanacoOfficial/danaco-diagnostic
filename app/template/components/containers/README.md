<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# kontenery

## Cel
Obszar „Kontenery”: stan kontenerów, uruchamianie, zatrzymywanie, restart, wstrzymywanie i wznawianie, usuwanie (także działającego, po zatrzymaniu), dziennik oraz woluminy i katalogi.

## Kto korzysta
- Moduły importujące: `components/repair-window/repair-window.js`, `components/tutorial/tutorial.js`, `components/details/details.js`, `common/areas-registry.js`, `common/management.js`.
- Publiczny interfejs (eksporty): `STANY_KONTENEROW`, `ZDROWIE_KONTENEROW`, `kontenery`, `zlyKodKontenera`, `problemKontenera`, `plakietkaStanuKontenera`, `ocenaObszaruKontenery`, `trescKontenery`, `pobierzMontowania`, `sekcjaMontowanKontenera`, `panelKontenera`, `dziennikKontenera`, `pobierzDziennikKontenera`, `sekcjaDziennikaKontenera`.
- Punkty styku: klasy z przedrostkiem `kontenery-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `containers.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `containers.js` | moduł ES komponentu | administrator | tak |
| `containers-view.js` | widok obszaru „Kontenery” (pakiet „obszary”): lista, szczegóły z woluminami, filtr projektu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
