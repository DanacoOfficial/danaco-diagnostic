<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# polaczenia

## Cel
Obszar serwera „Połączenia”: test na żywo wszystkich połączeń serwera (SSH i sieć prywatna do drugiego serwera, tunel WireGuard, komputer właściciela,
serwer SSH, DNS, GitHub, Caddy, Danaco Too: API, WebSocket lokalny i publiczny) z wynikiem i czasem, „Napraw wszystkie” jednym kliknięciem
i naprawa pojedyncza. Naprawa idzie akcją `napraw-polaczenia` (przygotuj → okno skutków → wykonaj): usługa testuje, naprawia z zamkniętej listy
(`danaco_diagnostic/connections.py`, `NAPRAWY`), testuje ponownie i oddaje dziennik kroków, który widok pokazuje w bloku „Ostatnia naprawa”.

## Kto korzysta
- Moduły importujące: `common/areas-registry.js` importuje `connections-loading.js` (obszar `polaczenia`, trasa `#/serwer/<serwer>/polaczenia`); widok `connections.js` jest w pakiecie na żądanie `obszary`.
- Publiczny interfejs (eksporty): `testujPolaczenia(serwer, wymus)`, `wynikTestuPolaczen(serwer)`, `ocenaObszaruPolaczenia(ctx)`, `trescPolaczeniaLadowanie(ctx)` (ładowanie) i `trescPolaczenia(ctx)` (pakiet `obszary`).
- Punkty styku: `POST /api/polaczenia/testuj` (`{serwer}`), akcja `napraw-polaczenia` (`cel` `{}` albo `{polaczenie}`); klasy z przedrostkiem `polaczenia-`; kolory tylko ze zmiennych motywu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `connections-loading.js` | wynik testu w pamięci strony, ocena kafla, ładowanie widoku z pakietu `obszary` (program główny) | administrator | tak |
| `connections.js` | widok obszaru (pakiet `obszary`) | administrator | tak |
| `connections.css` | arkusz stylów obszaru (w `index.html`) | administrator | tak |
| `connections.js` | widok na wspólnych klockach (data-table, filter-list, confirm, section, fact-list, Resource); ładowany z pakietu „obszary” | administrator | tak |

## Sprzątanie
Nic nie przyrasta; wynik testu i dziennik ostatniej naprawy żyją tylko w pamięci otwartej strony.
