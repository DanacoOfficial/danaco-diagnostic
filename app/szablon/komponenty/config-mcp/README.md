# config-mcp

## Cel
Okno „Narzędzia MCP i programy” w zakładce Danaco Config: właściciel wybiera z list, które serwery MCP i które ich narzędzia są dostępne w sesji miejsca (`narzedzia.json`: `mcp`,
`mcp_aplikacji`, `mcp_tylko_z_miejsca`) oraz które dziedziny i programy katalogu widzi serwer „danaco-programs” (`programy`) — decyzje Danaco Official o zarządzaniu wyborem z list i ustawianiu wszystkiego z interfejsu. Zmiana przechodzi podgląd
(`config-podglad-zasobu`), okno potwierdzenia z jednym przyciskiem (decyzja Danaco Official o braku wpisywania potwierdzeń) i zapis z próbą złożenia miejsca.

## Kto korzysta
- Moduły importujące: `komponenty/config-zasoby`.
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
