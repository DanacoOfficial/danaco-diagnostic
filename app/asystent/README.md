# app/asystent

## Cel
Zasoby asystenta AI diagnostyki: domyślna instrukcja systemowa. Konfiguracja Code CLI asystenta (program, argumenty, ustawienia, narzędzia Danaco (MCP),
zmienne, własna polityka zamiast `/etc/claude-code`, konto i limit czasu jednostki) nie leży w programie: daje ją miejsce `danaco-official/asystent`
w repozytorium `/<serwer>/danaco-config` (katalog `danaco-code-cli-config/danaco-official-config/asystent`, profil wzorcowy `asystent-aplikacji`),
złożone na serwerze do `/<serwer>/danaco-services/code-cli/profiles/danaco-official/asystent`. Program przy każdym pytaniu pobiera gotowy wiersz polecenia
tego miejsca poleceniem `danaco-code-cli command danaco-official/asystent`. Proces asystenta pracuje na koncie z ustawienia `asystent.uzytkownik`
(w instalacji Danaco `danaco-diagnostic-agent`: własne konto asystenta z pełnym `sudo` bez hasła); konto w jednostce miejsca (`User=`) musi być to samo,
inaczej asystent nie startuje i zgłasza błąd konfiguracji.

## Kto korzysta
- `danaco_diagnostic/domeny/asystent/usluga.py` (dawna ścieżka `danaco_diagnostic/asystent.py`): składa instrukcję z okna ustawień (miejsce ma
  `tresc.zrodlo: aplikacja`), przy każdym pytaniu pobiera wiersz polecenia miejsca (`domeny/asystent/miejsce.py`) i dokłada do niego plik instrukcji, sesję
  rozmowy, katalog konfiguracji Claude Code (`data/asystent/konfiguracja`) oraz katalog roboczy jednostki. Gdy polecenia miejsca nie da się pobrać (brak złożenia
  na serwerze, błąd polecenia, niezgodne konto), asystent zgłasza błąd w rozmowie i w dzienniku usługi i nie startuje. Ścieżka tego katalogu jest liczona od
  `usluga.py` (`ZASOBY_ASYSTENTA`), a test instrukcji domyślnej sprawdza, że wskazuje ten plik.
- `danaco_diagnostic/domeny/asystent/proces.py`: uruchamia program z argumentami i zmiennymi otrzymanymi od usługi.
- Instrukcja mówi modelowi o serwerze narzędzi Danaco `danaco-programs` (katalog programów Danaco); instrukcję zapisaną przez właściciela z dawną nazwą
  `danaco-programy` program poprawia przy składaniu (`usluga.instrukcja`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `instrukcja.txt` | domyślna instrukcja systemowa asystenta (wzór; działająca kopia leży w `data/asystent/instrukcja.txt` i jest edytowana w oknie „Ustawienia asystenta” z historią wersji): część stała, wiersz `__SYSTEM_PROMPT_DYNAMIC_BOUNDARY__` i część zależna od rozmowy (`{konto}`, `{serwery}`, `{plik_stanu}`, `{lista_napraw}`) | administrator | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie.
