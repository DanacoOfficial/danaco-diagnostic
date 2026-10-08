#!/usr/bin/env bash
# Buduje app/szablon/terminal/terminal.js i licencje.txt w katalogu tymczasowym, bez node_modules w repozytorium.
set -euo pipefail

zrodlo="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
wynik="$(dirname "$zrodlo")"
praca="$(mktemp -d "${TMPDIR:?Brak TMPDIR}/terminal-build.XXXXXX")"

trap 'rm -rf "$praca"' EXIT

cp "$zrodlo/package.json" "$zrodlo/package-lock.json" "$zrodlo/wejscie.js" "$zrodlo/styl-csp.js" "$zrodlo/zbuduj.mjs" "$praca/"
cd "$praca"
npm ci --no-audit --no-fund
DANACO_TERMINAL_WYNIK="$wynik" node zbuduj.mjs
echo "Zbudowano: $wynik/terminal.js"
