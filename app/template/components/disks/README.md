<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# dyski

## Cel
Obszar „Dyski”: punkty montowania, największe katalogi, macierze RAID i zdrowie dysków.

## Kto korzysta
- Moduły importujące: `components/dashboard/dashboard.js`, `components/tutorial/tutorial.js`, `components/server-page/server-page.js`, `common/areas-registry.js`.
- Publiczny interfejs (eksporty): `dyskiPosortowane`, `ocenaObszaruDyski`, `trescDyski`.
- Punkty styku: klasy z przedrostkiem `dyski-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `disks.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `disks.js` | moduł ES komponentu | administrator | tak |
| `disks-view.js` | widok obszaru „Dyski” (pakiet „obszary”): dyski, macierze, zdrowie, montowania, pomiar katalogów | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
