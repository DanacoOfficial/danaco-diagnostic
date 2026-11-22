<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# config-podagenci

## Cel
Okno „Podagenci w tle” w zakładce Danaco Config: edycja konfiguracji podagentów w tle (`danaco-server-config/hooks/work-mode/agenci.json`), którą serwer MCP
`danaco-agents` czyta przy każdym uruchomieniu podagenta: model domyślny i wymuszony dla każdego typu podagenta oraz limity i czasy w granicach podanych
przez usługę. Konta, wzorce miejsc, lista modeli, polecenie Code CLI i katalog tokenów kont są pokazane tylko do odczytu. Zapis przechodzi podgląd i okno
potwierdzenia; drugi serwer dostaje zmianę po publikacji.

## Kto korzysta
- Moduły importujące: `components/config-resources`.
- Publiczny interfejs (eksporty): `trescPodagentow(raport)`.
- Dane: `GET /api/danaco-config/podagenci`, `POST /api/danaco-config/podglad-zasobu` (rodzaj `podagenci`), akcja `zapisz-zasob-konfiguracji`.
- Punkty styku: klasy z przedrostkiem `config-podagenci-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-subagents.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-subagents.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
