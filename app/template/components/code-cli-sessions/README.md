<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# sesje-claude

## Cel
Sesje Claude: procesy ze stanu, sesje zapisane na dysku, opis i przebieg rozmowy oraz przejęcie.

## Kto korzysta
- Moduły importujące: `components/disks/disks.js`, `components/repair-window/repair-window.js`, `components/details/details.js`, `common/areas-registry.js`, `common/view-rendering.js`.
- Publiczny interfejs (eksporty): `AKCJA_ZAKONCZ_SESJE`, `RODZAJE_SESJI_CLAUDE`, `sesjeClaude`, `nazwaSesji`, `procesSesji`, `adresSesjiZapisanej`, `pobierzSesjeClaude`, `tekstSesjiClaude`, `wierszSesjiClaude`, `tekstRodzajuSesji`, `sciezkaRodzica`, `przyciskiSesjiClaude`, `ocenaObszaruSesje`, `trescSesje` i inne.
- Punkty styku: klasy z przedrostkiem `sesje-claude-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `code-cli-sessions.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `code-cli-sessions.js` | moduł ES komponentu | administrator | tak |
| `sessions-view.js` | widok obszaru „Sesje Claude” (pakiet „obszary”): sesje serwera, link do #/sesje | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
