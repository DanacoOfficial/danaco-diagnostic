<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Schemat konfiguracji miejsca Code CLI (docelowy, po przebudowie)

Stan: obowiązujący, wdrożony 11.10.2026 (przełączenie składania miejsc na ten układ ok. 15:11). Powstał jako propozycja sesji 2e61e2b8 uzgodniona z sesją e12d41a6 jako format,
w który piszą katalog opcji Code CLI i panel Diagnostic. Miejsce składa się z ośmiu plików obowiązkowych (`miejsce`, `zmienne`, `ustawienia`, `flagi`, `narzedzia`, `hooki`, `skille`,
`instrukcja`) i opcjonalnego dziewiątego, `polityka.json`; do tego opcjonalny katalog `agenci/` i plik `roznice-ze-startem.md`.
Zmiany schematu tylko w tym pliku; kod składania (`code-cli/profiles.py`) i panel czytają go jako wzorzec. Rysunek drzewa i przepływu: `schemat-drzewa-konfiguracji.md`.

## Zasady

1. Każde miejsce ma **pełną, samodzielną konfigurację** we własnym katalogu. Brak dziedziczenia w czasie składania: wspólne
   profile (`profile/`) przestają być źródłem i zostają wyłącznie szablonami, z których panel zakłada nowe miejsce.
2. Wszystko z wykazu opcji Code CLI jest ustawialne z panelu dla każdego miejsca (zasada właściciela z 11.10). Wartości z szablonu
   i zalecenia to tylko wartości startowe.
3. Każda pozycja żyje w dokładnie jednym pliku. Walidator składania odrzuca tę samą rzecz podaną w dwóch plikach (np. `hooks` w
   `ustawienia.json`, `env` w `ustawienia.json`, `--model` we `flagi.json`).
4. Pozycje zabronione w wykazie (`code-cli-config-index.json`, blokady) walidator odrzuca w każdym pliku.
5. Brak pliku = brak ustawień tej grupy (Code CLI użyje domyślnych). Brak klucza = wartość domyślna Code CLI. `null` = jawne usunięcie
   wartości odziedziczonej ze środowiska procesu (zmienne) albo z polityki serwera (ustawienia).

## Układ katalogów (`danaco-config`)

```
danaco-config/
  danaco-code-cli-config/
    danaco-<projekt>-config/            jeden katalog na projekt (wlasciciel, pilot, lynx, console, diagnostic,
      <miejsce>/                        e-kancelaria, lex-pl, lex, nexus); w nim jeden katalog na konfigurację modelu
        profile.json
        zmienne.json
        ustawienia.json
        flagi.json
        narzedzia.json
        hooki.json
        skille.json
        instrukcja.json
        polityka.json                   opcjonalny (polityka zarządzana miejsca)
        agenci/<nazwa>.md               opcjonalny (własne definicje agentów miejsca)
        roznice-ze-startem.md           opis różnic względem wartości startowych katalogu
    kontrola-kont/<serwer>.json         kontrola kont Claude — część wspólna Code CLI, nie konfiguracja modelu
    szablony/<szablon>/                 te same pliki co miejsce; tylko wartości startowe dla panelu
    opcje/code-cli.json                 katalog zmiennych i opcji Code CLI (czyta go walidator i panel)
    managed/<serwer>/                   polityka zarządzana serwera (wdrażana do /etc/claude-code)
    code-cli/                           skrypt danaco-code-cli, składanie, nakładka, walidator-ustawien/
  danaco-system-prompt-config/
    <projekt>/<miejsce>/instrukcja.md   treść instrukcji systemowej miejsca (podstawa)
    wspolne/<nazwa>.md                  bloki współdzielone (np. zasady serwera), wskazywane z instrukcja.json
  danaco-mcp-programs-config/           serwery MCP (dziś danaco-mcp-config) i przydziały programów
  danaco-server-config/                 hooki, guardy, zasady serwera, systemd
```

## Pliki miejsca

### `profile.json` — tożsamość i uruchomienie
```json
{
  "nazwa": "Sesja aplikacji konta admin",
  "opis": "…",
  "serwery": ["danaco-server", "danaco-nexus"],
  "konto": "admin",
  "uruchomienie": "aplikacja | terminal | usluga | wsadowe",
  "wersja": "produkcja | przedsionek",
  "model": "claude-opus-4-6",
  "wysilek": "low | medium | high | max",
  "limity": {"czas_s": 0, "tury": 0, "podagenci_rownolegle": 0},
  "terytorium": {"zakres": "serwer | projekt", "zapis": [], "odczyt": [], "ukryte": [], "komputer": false},
  "izolacja": {"bwrap": false, "ukryj_polityke_anthropic": true},
  "zrodla_ustawien": [],
  "konta_modelu": ["account-1"],
  "pamiec": {"dni": 30, "automatyczna": false},
  "jednostka": {"nazwy": ["danaco-lynx-ai.service"], "zainstaluj": true}
}
```
`model` i `wysilek` trafiają do flag `--model`/`--effort` przez składanie (nie podaje się ich we `flagi.json`). `limity.tury` trafia do `--max-turns` (nie podaje się jej we `flagi.json`).
Kod dopuszcza dodatkowe pola opisowe: `opis` (tekst), `szablon` (nazwa szablonu, z którego założono miejsce) i `wyjatek` (uzasadnienie świadomego odstępstwa od szablonu).

### `zmienne.json` — zmienne środowiska Code CLI
```json
{
  "ustaw": {"CLAUDE_CODE_ATTRIBUTION_HEADER": "0", "DISABLE_AUTOUPDATER": "1"},
  "usun": ["CLAUDE_CODE_OAUTH_TOKEN"]
}
```
`ustaw`: wartości zawsze tekstowe. `usun`: zmienne odziedziczone ze środowiska procesu (aplikacji, usługi, PAM), które
składanie ma wyczyścić przed startem Code CLI. Nazwy z wykazu (zmienne Code CLI i ogólne).

### `ustawienia.json` — klucze ustawień Code CLI (plik `--settings`)
Klucze dokładnie w schemacie ustawień Code CLI (np. `permissions`, `attribution`, `enabledPlugins`, `disableBundledSkills`,
`skillOverrides`, `cleanupPeriodDays`, `autoMemoryEnabled`, `disableAutoMode`, `statusLine`). Bez `hooks` (→ `hooki.json`)
i bez `env` (→ `zmienne.json`). Wartość `null` usuwa klucz przejęty z polityki serwera.
```json
{
  "attribution": {"commit": "Co-Authored-By: Danaco Code CLI <support@danaco-group.pl>", "pr": "Przygotowane w Danaco Code CLI"},
  "permissions": {"allow": [], "deny": ["Agent(general-purpose)"], "ask": [], "defaultMode": "bypassPermissions"},
  "disableAutoMode": "disable"
}
```

### `flagi.json` — flagi wiersza poleceń Code CLI
```json
{
  "ustaw": {"--verbose": true, "--output-format": "stream-json"},
  "usun_z_aplikacji": {"--plugin-dir": "/.claude/remote/plugins/"}
}
```
`ustaw`: flaga → `true` (bez wartości) albo tekst. Flagi, które składanie wylicza samo z innych plików, są tu zabronione:
`--model`, `--effort`, `--system-prompt-file`, `--append-system-prompt-file`, `--settings`, `--mcp-config`, `--plugin-dir`,
`--add-dir`, `--tools`, `--allowedTools`, `--disallowedTools`. `usun_z_aplikacji`: flagi, które dokłada aplikacja Claude,
a nakładka ma je wyciąć (wartość = przedrostek wartości do dopasowania albo `true` = zawsze).

### `narzedzia.json` — narzędzia wbudowane i MCP
```json
{
  "wbudowane": ["Agent", "Bash", "Edit", "Glob", "Grep", "Read", "Write"],
  "mcp": ["mcp__danaco-programs__lista", "mcp__danaco-programs__opis", "mcp__danaco-programs__uruchom"],
  "mcp_tylko_z_miejsca": true,
  "mcp_aplikacji": [],
  "laczniki_claudeai": false,
  "programy": {"wszystkie": false, "dziedziny": ["kod"], "programy": []}
}
```
`wbudowane` → `--tools`; `mcp` → `mcp.json` miejsca (serwery z `danaco-mcp-programs-config/serwery.tsv`) i
`permissions.allow`/`deny` (składanie dopisuje zakazy pozostałych narzędzi tych serwerów); `programy` → przydział serwera
`danaco-programs`. Pusta lista `wbudowane` = sesja bez narzędzi wbudowanych.

### `hooki.json` — hooki
```json
{
  "z_polityki_serwera": true,
  "pomijane": ["danaco-jezyk-hook", "danaco-secrets-hook:zasada"],
  "dodatkowe": {
    "SessionStart": [{"matcher": "", "polecenie": "/usr/local/sbin/danaco-…", "limit_s": 10}]
  }
}
```
`z_polityki_serwera`: przejęcie hooków z `danaco-server-config` dla serwera; kod dopuszcza też obiekt (dawna forma „własna polityka” w szablonach zbudowanych z profili) —
w miejscach docelowych polityka leży w `polityka.json`, a podanie jej w obu miejscach naraz jest błędem walidacji; `pomijane` → `DANACO_SKIPPED_HOOKS`;
`dodatkowe`: zdarzenia z wykazu (33), polecenia wyłącznie z `/usr/local/sbin` lub repozytorium `danaco-server-config`.

### `skille.json` — skille, polecenia właściciela, agenci
```json
{
  "skille": ["standardy-nazewnictwa"],
  "polecenia": ["polecenia"],
  "bez_skilli": ["diagnostyka"],
  "skille_wbudowane": false,
  "wtyczki_aplikacji": false,
  "agenci": ["rozpoznanie-kodu", "planowanie", "wykonawca"],
  "agenci_wbudowani": false
}
```
`skille` i `agenci` → plugin miejsca (`--plugin-dir`), `polecenia` → katalog `--add-dir`. Definicje agentów leżą w
katalogu miejsca `agenci/<nazwa>.md` (jeśli są własne) albo w szablonie, z którego je skopiowano.

### `instrukcja.json` — instrukcja systemowa
```json
{
  "sposob": "zastap | dopisz",
  "przez": "flaga | hook",
  "podstawa": "danaco-system-prompt-config/wlasciciel/admin-aplikacja/instrukcja.md",
  "bloki": ["danaco-server-config/rules/session-rules/danaco-server.md"],
  "dopisek_wlasciciela": "",
  "dla_podagentow": true
}
```
Składanie skleja `podstawa` + `bloki` + `dopisek_wlasciciela` w `instrukcja.txt` miejsca. `zastap` → `--system-prompt-file`
(blok tożsamości `system[0]` zostaje — wymaga go API przy logowaniu subskrypcją; tego nie da się wyłączyć).

### `polityka.json` — polityka zarządzana miejsca (opcjonalny, dopisany 11.10 po porównaniu układów)
Klucze ustawień Code CLI na poziomie polityki zarządzanej miejsca (składanie → `polityka/managed-settings.json` wyniku, tak jak
dawne `polityka` profilu przy `polityka: wlasna`). Pozycje polityki nie mogą być nadpisane przez użytkownika ani aplikację.
```json
{"env": {"DISABLE_AUTOUPDATER": "1"}, "language": "polski", "permissions": {"defaultMode": "bypassPermissions"}}
```
Brak pliku = pusta polityka miejsca. Ta sama pozycja w `polityka.json` i `ustawienia.json` jest błędem walidacji (bez wyjątków; wcześniejszy wyjątek dla `permissions.defaultMode` usunięto). Tryb uprawnień (`permissions.defaultMode`) ma jedno źródło: `ustawienia.json`, a gdy go tam brak — `polityka.json`; składanie bierze wartość z pierwszego z tych plików, który ją zawiera.

## Pozycje wyliczane przez składanie (zabronione w plikach „surowych”)
Uzgodnione z sesją e12d41a6 (11.10). Każda z nich ma jedno źródło; podana wprost w innym pliku jest błędem walidacji.

| Plik, w którym pozycja jest zabroniona | Pozycja | Jedyne źródło |
|---|---|---|
| `flagi.json` | `--model`, `--effort` | `miejsce.model`, `miejsce.wysilek` |
| `flagi.json` | `--system-prompt`, `--system-prompt-file`, `--append-system-prompt`, `--append-system-prompt-file`, `--append-subagent-system-prompt`, `--append-subagent-system-prompt-file` | `instrukcja.json` |
| `flagi.json` | `--settings` | wynik składania |
| `flagi.json` | `--mcp-config`, `--strict-mcp-config` | `narzedzia.mcp`, `narzedzia.mcp_tylko_z_miejsca` |
| `flagi.json` | `--plugin-dir`, `--add-dir`, `--agents` | `skille.json` |
| `flagi.json` | `--tools`, `--allowedTools`, `--disallowedTools` | `narzedzia.wbudowane`, `narzedzia.mcp` |
| `flagi.json` | `--setting-sources` | `miejsce.zrodla_ustawien` (lista spośród `user`, `project`, `local`; pusta = żadne) |
| `flagi.json` | `--permission-mode`, `--dangerously-skip-permissions`, `--allow-dangerously-skip-permissions` | `ustawienia.permissions.defaultMode` |
| `ustawienia.json` | `model`, `effortLevel` | `miejsce.model`, `miejsce.wysilek` |
| `ustawienia.json` | `cleanupPeriodDays`, `autoMemoryEnabled` | `miejsce.pamiec` |
| `ustawienia.json` | `disableBundledSkills`, `enabledPlugins` | `skille.json` |
| `ustawienia.json` | `disableClaudeAiConnectors` | `narzedzia.laczniki_claudeai` |
| `ustawienia.json` | `permissions.allow`/`deny` z wpisami `mcp__*` | `narzedzia.mcp` (pozostałe reguły permissions zostają w ustawieniach) |
| `ustawienia.json` | `hooks`, `env` | `hooki.json`, `zmienne.json` |
| `zmienne.json` | `ENABLE_CLAUDEAI_MCP_SERVERS` | `narzedzia.laczniki_claudeai` |
| `zmienne.json` | `CLAUDE_CODE_DISABLE_BUNDLED_SKILLS` | `skille.skille_wbudowane` |
| `zmienne.json` | `DANACO_SKIPPED_HOOKS` | `hooki.pomijane` |
| `zmienne.json` | `DANACO_PROFILE` | identyfikator miejsca |
| `zmienne.json` | `ANTHROPIC_MODEL`, `CLAUDE_CODE_EFFORT_LEVEL` | `miejsce.model`, `miejsce.wysilek` |

Pozycje zabronione całkowicie i wartości zakazane czyta walidator z katalogu `danaco-code-cli-config/opcje/code-cli.json` (`pozycje[]` z `zabronione: true` oraz `zakazane_wartosci`); katalog powstaje z
`diagnostic-config/code-cli-config-index.json` (`zalecenie.decyzja == "zabronione"`). Dawny zapas `opcje/silnik.json` jest odcinany od kodu i do usunięcia w fazie 4. Wartość zakazana w dozwolonej
pozycji: `CLAUDE_CODE_EXTRA_BODY` z kluczem `system` (blokuje start sesji przy logowaniu subskrypcją).

## Wynik składania (`danaco-services/code-cli/profiles/<projekt>/<miejsce>/`)
Bez zmian w nazwach: `polecenie.json` (program, argumenty, zmienne, usuń, flagi aplikacji), `ustawienia.json`, `mcp.json`,
`instrukcja.txt`, `wtyczka/`, `profil/`, `przydzial.json`, `odcisk.json`. Nakładka w `code-cli` (zastępstwo uruchamiacza)
czyta wyłącznie `polecenie.json`.

## Mapowanie z obecnego układu
| Dziś | Docelowo |
|---|---|
| `profile/<p>/profil.json` `zmienne`, `profile.json` `zmienne` | `zmienne.json` `ustaw` |
| `ustawienia` (profil i miejsce) | `ustawienia.json` |
| `argumenty`, `sekcja_aplikacji` (flagi_wymuszone/usuwane) | `flagi.json` |
| `narzedzia_wbudowane`, `narzedzia_mcp`, `mcp_*`, `laczniki_claudeai`, `programy` | `narzedzia.json` |
| `hooki_pomijane`, `z_polityki_serwera` (hooks) | `hooki.json` |
| `skille`, `polecenia`, `bez_skilli`, `skille_wbudowane`, `wtyczki_aplikacji`, `agenci*` | `skille.json` |
| `instrukcja_systemowa`, `instrukcja_przez`, `podstawa_instrukcji`, `zasady_serwera`, `zasady_dla_podagentow` | `instrukcja.json` |
| `dziedziczy`, `sklada`, `nakladka`, `wymaga` | znikają (brak dziedziczenia) |
| miejsca `*/kontrola-kont` | `kontrola-kont/<serwer>.json` |
| `danaco-e-kancelaria/lexarena-{runda,skrypt,ocena}` | jedno miejsce `danaco-e-kancelaria-config/lexarena` |
