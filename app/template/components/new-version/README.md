<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# nowa-wersja

## Cel
Wykrywanie nowej wersji programu i przeładowanie strony. Przycisk „Odśwież teraz” przeładowuje od razu, gdy nic nie trwa; gdy przeładowanie zniszczyłoby niezapisaną pracę (formularz klocka `form`, plik, terminal, rozmowa), pyta w oknie `confirm` (ryzyko średnie, „Czy da się cofnąć: Nie”).

## Kto korzysta
- Moduły importujące: `components/top-bar/top-bar.js`, `components/phone/phone.js`, `common/communication.js`, `common/launch.js`.
- Publiczny interfejs (eksporty): `AKTUALIZACJA`, `sprawdzWersjeProgramu`, `przygotujSprawdzanieWersji`.
- Punkty styku: klasy z przedrostkiem `nowa-wersja-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `new-version.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
