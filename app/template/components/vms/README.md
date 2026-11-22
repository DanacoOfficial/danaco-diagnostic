<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# maszyny

## Cel
Obszar „Maszyny wirtualne”: strefy, start w strefie i pobranie wyników przed zatrzymaniem.

## Kto korzysta
- Moduły importujące: `components/updates/updates.js`, `components/assistant/assistant.js`, `components/repair-history/repair-history.js`, `components/repair-window/repair-window.js`, `components/details/details.js`, `common/areas-registry.js`.
- Publiczny interfejs (eksporty): `STANY_MASZYN`, `strefy`, `maszynyStrefy`, `ryzykoMaszyny`, `przyciskMaszyny`, `przyciskUruchomMaszyne`, `ocenaObszaruMaszyny`, `trescMaszyny`, `kontekstAkcjiSerwera`.
- Punkty styku: klasy z przedrostkiem `maszyny-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `vms.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `vms.js` | moduł ES komponentu | administrator | tak |
| `vms-view.js` | widok obszaru „Maszyny wirtualne” (pakiet „obszary”): strefy jako fakty, lista maszyn, „Pobierz”, zatrzymanie | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
