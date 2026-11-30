<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# app/assistant

## Cel
Zasoby asystenta AI diagnostyki: domyślna instrukcja systemowa. Konfiguracja Code CLI asystenta (program, argumenty, ustawienia, MCP, zmienne,
własna polityka zamiast `/etc/claude-code`, konto i limit czasu jednostki) nie leży w programie: daje ją miejsce `danaco-official/asystent`
w repozytorium `/<serwer>/danaco-config` (katalog `danaco-code-cli-config/danaco-official-config/asystent`, profil wzorcowy `asystent-aplikacji`),
złożone poleceniem `danaco-code-cli render danaco-official/asystent` do `/<serwer>/danaco-services/code-cli/profiles/danaco-official/asystent`.

## Kto korzysta
`danaco_diagnostic/assistant.py`: składa instrukcję z okna ustawień (miejsce ma `tresc.zrodlo: aplikacja`), przy każdym pytaniu pobiera wiersz
polecenia `danaco-code-cli command danaco-official/asystent` (`danaco_diagnostic/assistant_profile.py`) i dokłada do niego plik instrukcji, sesję
rozmowy, katalog konfiguracji Claude Code (`data/asystent/konfiguracja`) oraz katalog roboczy jednostki. Gdy polecenia miejsca nie da się
pobrać (brak złożenia na serwerze, błąd polecenia, niezgodne konto), asystent zgłasza błąd w rozmowie i w dzienniku usługi i nie startuje.
`danaco_diagnostic/assistant_process.py`: uruchamia program z argumentami i zmiennymi otrzymanymi od usługi.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | danaco-official | tak |
| `instructions.txt` | domyślna instrukcja systemowa asystenta (wzór; działająca kopia leży w `data/asystent/instrukcja.txt`, patrz README programu): część stała, wiersz `__SYSTEM_PROMPT_DYNAMIC_BOUNDARY__` i część zależna od rozmowy (`{konto}`, `{serwery}`, `{plik_stanu}`, `{lista_napraw}`) | danaco-official | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie.
