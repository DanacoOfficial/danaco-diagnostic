<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# config-mcp

## Cel
Okno „Narzędzia MCP i programy” w zakładce Danaco Config: właściciel wybiera z list, które serwery MCP i które ich narzędzia są dostępne w sesji miejsca (`narzedzia.json`: `mcp`,
`mcp_aplikacji`, `mcp_tylko_z_miejsca`) oraz które dziedziny i programy katalogu widzi serwer „danaco-programs” (`programy`). Zmiana przechodzi podgląd
(`config-podglad-zasobu`), okno potwierdzenia z jednym przyciskiem i zapis z próbą złożenia miejsca.

## Kto korzysta
- Moduły importujące: `components/config-resources`.
- Publiczny interfejs (eksporty): `trescMcp(raport)`.
- Dane: `GET /api/danaco-config/mcp?id=` (serwery z rejestru i serwery aplikacji, wybór bieżący), `GET /api/danaco-config/programy` (dziedziny i programy katalogu z danaco-nexus),
  `POST /api/danaco-config/podglad-zasobu` (rodzaj `mcp`).
- Punkty styku: klasy z przedrostkiem `config-mcp-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-mcp.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-mcp.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
