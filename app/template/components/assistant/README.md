<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# asystent

## Cel
Asystent AI: panel boczny, pływający pasek z polem pytania, dyktowaniem i rozmową głosową, rozmowa z modelem i jego propozycje napraw.

## Kto korzysta
- Moduły importujące: `components/header/header.js`, `components/new-version/new-version.js`, `components/top-bar/top-bar.js`, `components/connection-state/connection-state.js`, `components/assistant-settings/assistant-settings.js`, `common/launch.js`.
- Publiczny interfejs (eksporty): `ASYST_KROK_PRZESUNIECIA`, `ASYST_LIMITY`, `ASYST_SZEROKOSC`, `ASYST_DYKTOWANIE_MIN_B`, `ASYST_ZALACZNIKI`, `ASYST_PARAMETR_ROZMOWY`, `ASYST_BLEDY`, `ASYST`, `asystZapiszUstawienia`, `zamaskujTekst`, `asystSkroc`, `asystPlanujKontekst`, `asystZadanie`, `asystBlad` i inne.
- Punkty styku: klasy z przedrostkiem `asystent-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `assistant.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `assistant.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
