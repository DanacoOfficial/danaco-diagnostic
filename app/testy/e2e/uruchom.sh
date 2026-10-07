#!/bin/bash
# Test od początku do końca WDROŻONEJ wersji (uruchamiać po wdrożeniu): usługa próbna z zainstalowanego programu
# (root, osobny port i katalog roboczy) + scenariusz Playwright na prawdziwych serwerach. Operacje na plikach idą przez
# zainstalowaną nakładkę danaco-diagnostic tego i drugiego serwera, więc kod strony i serwerów jest ten sam.
# Uruchamia konto admin z sudo; katalog roboczy testu i jednostka systemd są usuwane na końcu.
# Użycie: testy/e2e/uruchom.sh [katalog-na-zrzuty]
set -euo pipefail
APLIKACJA=${DANACO_E2E_APLIKACJA:-/danaco-diagnostic/app}
ZRZUTY=${1:-${TMPDIR:-/tmp}}
PORT=9195
JEDNOSTKA=danaco-diagnostic-e2e
# Katalog roboczy próbnej usługi: przedsionek projektu (przy wydaniu) albo katalog tymczasowy.
ROBOCZY=$(mktemp -d "${DANACO_E2E_KATALOG:-${TMPDIR:-/tmp}}/danaco-e2e.XXXXXX")
chmod 0755 "$ROBOCZY"

sprzatanie() {
	sudo -n systemctl stop "$JEDNOSTKA" 2>/dev/null || true
	sudo -n systemctl reset-failed "$JEDNOSTKA" 2>/dev/null || true
	# Pliki usługi próbnej należą do roota: przejmuje je konto testu, a rm przenosi katalog do kosza (zasada serwera).
	sudo -n chown -R "$(id -u):$(id -g)" -- "${ROBOCZY:?}"
	rm -r -- "${ROBOCZY:?}"
}
trap sprzatanie EXIT

sudo -n systemd-run --quiet --unit="$JEDNOSTKA" --collect --working-directory="$APLIKACJA" \
	-E PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 "$APLIKACJA/testy/e2e/usluga_probna.py" "$ROBOCZY" "$PORT"
for _ in $(seq 1 120); do
	if /usr/bin/python3 -c "import urllib.request,sys; urllib.request.urlopen('http://127.0.0.1:$PORT/', timeout=2)" 2>/dev/null; then
		break
	fi
	sleep 1
done
NODE_PATH=${NODE_PATH:-/danaco/programy/kod/node/lib/node_modules} PLAYWRIGHT_BROWSERS_PATH=${PLAYWRIGHT_BROWSERS_PATH:-/danaco/cache/playwright} \
	node "$APLIKACJA/testy/e2e/scenariusz.cjs" "$ROBOCZY" "$PORT" "$ZRZUTY"
