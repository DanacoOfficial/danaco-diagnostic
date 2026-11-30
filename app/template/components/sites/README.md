<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# witryny

## Cel
Obszar „Witryny” serwera (`#/serwer/<serwer>/witryny`): witryny i certyfikaty serwera WWW oraz sprawdzenia odnośników. Widok to metryki (`fact-list`), filtr kategorii certyfikatu w adresie (`filter-list`), tabela „Witryny Caddy” (`data-table`) z wierszem rozwijanym i sekcja „Ustawienia Caddy” z czynnościami „Sprawdź ustawienia” i „Przeładuj Caddy” przez okno potwierdzenia/naprawy.

## Kto korzysta
- Moduły importujące: `components/visits/visits.js`, `components/pages/pages.js`, `common/areas-registry.js`.
- Publiczny interfejs (eksporty `sites.js`, program główny): `daneWitryn`, `ocenaObszaruWitryny`, `trescWitryny` (wejście do widoku w pakiecie `platforms`), `WITRYNY_ODCZYT_CADDY`, `witrynyLinkiWitryny`, `witrynyLinkiCelu`, `witrynyLinkiAkcjaTeraz`, `witrynyLinkiKrokWizyty`, `witrynyLinkiWizyty` (dane odnośników: `{id, label, href, external}`). Widok: `sites-view.js` (`witrynyObszarView`).
- Punkty styku: klasy z przedrostkiem `witryny-` i wspólne `platforms-*`; arkusza własnego nie ma (style bierze z klocków i z pakietu platforms).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `sites.js` | moduł ES w programie głównym: rejestry odczytów i zarządzania, ocena obszaru, odnośniki | administrator | tak |
| `sites-view.js` | widok obszaru na klockach (pakiet na żądanie `platforms`) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
