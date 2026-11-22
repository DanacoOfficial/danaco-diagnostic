<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# config-polityka

## Cel
Okno „Polityka serwera” w zakładce Danaco Config: edycja polityki zarządzanej Code CLI serwera (`danaco-code-cli-config/managed/<serwer>/managed-settings.json`): zmienne środowiska,
język odpowiedzi, wykluczenia plików CLAUDE.md i hooki (D-15, D-44, D-45). Zabezpieczenia: zmienne zabronione w katalogu Code CLI i wzorce sekretów są odrzucane, hooki chronione
(guardy i hooki sesji) są zablokowane, nowy hook musi mieć program z `/usr/local/sbin` i wiersz w manifeście, a przed zapisem polityka przechodzi wdrożenie próbne. Wdrożenie do
`/etc/claude-code` jest osobnym krokiem z oknem potwierdzenia (jeden przycisk, D-48).

## Kto korzysta
- Moduły importujące: `components/config-resources`.
- Publiczny interfejs (eksporty): `trescPolityki(raport)`.
- Dane: `GET /api/danaco-config/polityka-serwera?serwer=`, `POST /api/danaco-config/podglad-zasobu` (rodzaj `polityka-serwera`), akcje `zapisz-zasob-konfiguracji` i `wdroz-polityke-serwera`.
- Punkty styku: klasy z przedrostkiem `config-polityka-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-managed-settings.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-managed-settings.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
