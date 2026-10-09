#!/usr/bin/env bash
# Konfiguracja Code CLI asystenta diagnostyki: generator profili z danaco-code-cli-config → nakładka asystenta →
# walidator (z `claude doctor` wskazanej binarki) → lista kontrolna wdrożenia.
#
#   app/asystent/konfiguracja-cli/generuj.sh
#   CODE_CLI_CONFIG=<repozytorium> CLAUDE_BIN=<binarka> WERSJA_CLI=2.1.289 app/asystent/konfiguracja-cli/generuj.sh
#
# Wynik: baza/ (surowe wyjście generatora), ustawienia.json i zmienne.txt (czyta je usługa), kontrola/raport.md.
set -euo pipefail
TU="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
KONFIGURACJA="${CODE_CLI_CONFIG:-/danaco-nexus/danaco-config/danaco-code-cli-config}"
CLI="${CLAUDE_BIN:-/danaco-nexus/danaco-services/code-cli/bin/claude-przedsionek}"
[ -d "$KONFIGURACJA/skills/scripts" ] || { echo "Brak repozytorium danaco-code-cli-config: $KONFIGURACJA (CODE_CLI_CONFIG)" >&2; exit 2; }
WERSJA="${WERSJA_CLI:-$("$CLI" --version | cut -d' ' -f1)}"
python3 "$KONFIGURACJA/skills/scripts/generuj_ustawienia.py" --profil kod --nazwa asystent --serwer-mcp danaco-programy \
    --model claude-opus-5-5 --modele claude-opus-5-5 --max-effort high --ttl 1h --jezyk polski \
    --retencja-dni 30 --wersja "$WERSJA" --cli "$CLI" --wyjscie "$TU/baza"
python3 "$TU/naloz.py"
python3 "$KONFIGURACJA/skills/scripts/waliduj_ustawienia.py" "$TU/ustawienia.json" --rodzaj flaga --wersja "$WERSJA" --cli "$CLI"
python3 "$KONFIGURACJA/skills/scripts/waliduj_ustawienia.py" "$TU/../zarzadzane/managed-settings.json" --rodzaj managed --wersja "$WERSJA" --cli "$CLI"
mkdir -p "$TU/kontrola"
# Sześć punktów BRAK (U01, U02, U05, U06, S01, S04) to świadome odstępstwa od zalecenia opracowania: pełne uprawnienia asystenta (decyzja właściciela).
cd "$TU"
python3 "$KONFIGURACJA/skills/bezpieczenstwo-wdrozenia/scripts/lista_kontrolna.py" --profil usluga --ustawienia ustawienia.json \
    --flagi flagi.txt --zmienne zmienne.txt --markdown kontrola/raport.md || true
