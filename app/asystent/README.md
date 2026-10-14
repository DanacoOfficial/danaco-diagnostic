# app/asystent

## Cel
Zasoby asystenta AI diagnostyki: domyślna instrukcja systemowa. Konfiguracja Code CLI asystenta (program, argumenty, ustawienia, MCP, zmienne,
własna polityka zamiast `/etc/claude-code`, konto i limit czasu jednostki) nie leży w programie: daje ją miejsce `diagnostic/asystent`
w repozytorium `/<serwer>/danaco-config` (katalog `danaco-code-cli-config/danaco-diagnostic/asystent`, profil wzorcowy `asystent-aplikacji`),
złożone poleceniem `danaco-code-cli render diagnostic/asystent` do `/<serwer>/danaco-services/code-cli/miejsca/diagnostic/asystent`.

## Kto korzysta
`danaco_diagnostic/asystent.py`: składa instrukcję z okna ustawień (miejsce ma `tresc.zrodlo: aplikacja`), przy każdym pytaniu pobiera wiersz
polecenia `danaco-code-cli command diagnostic/asystent` (`danaco_diagnostic/asystent_miejsce.py`) i dokłada do niego plik instrukcji, sesję
rozmowy, katalog konfiguracji Claude Code (`data/asystent/konfiguracja`) oraz katalog roboczy jednostki. Gdy polecenia miejsca nie da się
pobrać (brak złożenia na serwerze, błąd polecenia, niezgodne konto), asystent zgłasza błąd w rozmowie i w dzienniku usługi i nie startuje.
`danaco_diagnostic/asystent_proces.py`: uruchamia program z argumentami i zmiennymi otrzymanymi od usługi.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | admin | tak |
| `instrukcja.txt` | domyślna instrukcja systemowa asystenta (wzór; działająca kopia leży w `data/asystent/instrukcja.txt`, patrz README programu): część stała, wiersz `__SYSTEM_PROMPT_DYNAMIC_BOUNDARY__` i część zależna od rozmowy (`{konto}`, `{serwery}`, `{plik_stanu}`, `{lista_napraw}`) | admin | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie.
