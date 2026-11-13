#!/usr/bin/env bash
# Buduje app/template/editor/editor.js i licenses.txt w katalogu tymczasowym, bez node_modules w repozytorium.
set -euo pipefail

zrodlo="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
wynik="$(dirname "$zrodlo")"
praca="$(mktemp -d "${TMPDIR:?Brak TMPDIR}/edytor-build.XXXXXX")"

trap 'rm -rf "$praca"' EXIT

cp "$zrodlo/package.json" "$zrodlo/package-lock.json" "$zrodlo/wejscie.js" "$zrodlo/zbuduj.mjs" "$praca/"
cd "$praca"
npm ci --no-audit --no-fund
DANACO_EDYTOR_WYNIK="$wynik" node build.mjs
echo "Zbudowano: $wynik/edytor.js"
