#!/bin/bash
# Test od początku do końca wersji programu (przedsionek): usługa próbna z katalogu wersji (root, osobny port i katalog
# roboczy) + scenariusz Playwright na prawdziwych serwerach. Na pozostałych serwerach testowana wersja działa z kopii
# w /tmp (z ustawieniami tamtego serwera uzupełnionymi o pola nowej wersji), więc cały test sprawdza nowy kod.
# Bez DANACO_E2E_APLIKACJA sprawdza wersję zainstalowaną. Uruchamia konto admin z sudo; katalog roboczy, kopie na
# serwerach i jednostka systemd są usuwane na końcu.
# Użycie: testy/e2e/uruchom.sh [katalog-na-zrzuty]
set -euo pipefail
APLIKACJA=${DANACO_E2E_APLIKACJA:-/danaco-diagnostic/app}
ZRZUTY=${1:-${TMPDIR:-/tmp}}
PORT=9195
JEDNOSTKA=danaco-diagnostic-e2e
# Katalog roboczy próbnej usługi: przedsionek projektu (przy wydaniu) albo katalog tymczasowy.
ROBOCZY=$(mktemp -d "${DANACO_E2E_KATALOG:-${TMPDIR:-/tmp}}/danaco-e2e.XXXXXX")
chmod 0755 "$ROBOCZY"

# Serwery z listy produkcji (niewyłączone, z dostępem SSH), na których test działa na plikach.
mapfile -t SERWERY < <(sudo -n /usr/bin/python3 -I -c "import json; d=json.load(open('/etc/danaco/danaco-diagnostic/ustawienia.json')); print('\n'.join(s['ssh'] for s in d.get('sasiedzi', []) if s.get('ssh') and not s.get('wylaczony')))")
ZDALNY="/tmp/danaco-przedsionek-$(basename "$ROBOCZY")"

sprzatanie() {
	local alias
	for alias in "${SERWERY[@]}"; do
		ssh -o BatchMode=yes "$alias" "sudo -n chown -R \$(id -u):\$(id -g) $ZDALNY 2>/dev/null; bash -lc 'rm -rf -- $ZDALNY'" || true
	done
	sudo -n systemctl stop "$JEDNOSTKA" 2>/dev/null || true
	sudo -n systemctl reset-failed "$JEDNOSTKA" 2>/dev/null || true
	# Pliki usługi próbnej należą do roota: przejmuje je konto testu, a rm przenosi katalog do kosza (zasada serwera).
	sudo -n chown -R "$(id -u):$(id -g)" -- "${ROBOCZY:?}"
	rm -r -- "${ROBOCZY:?}"
}
trap sprzatanie EXIT

for alias in "${SERWERY[@]}"; do
	ssh -o BatchMode=yes "$alias" "sudo -n install -d -m 0700 $ZDALNY"
	tar -C "$APLIKACJA/.." --exclude='__pycache__' -c app diagnostic-config | ssh -o BatchMode=yes "$alias" "sudo -n tar -x --no-same-owner -C $ZDALNY"
	ssh -o BatchMode=yes "$alias" "sudo -n python3 -I -c 'import json,sys; d=json.load(open(\"/etc/danaco/danaco-diagnostic/ustawienia.json\")); s=sys.argv[1]+\"/diagnostic-config/ustawienia-\"+d[\"serwer\"]+\".json\"; import os; [d.setdefault(k,v) for k,v in (json.load(open(s)).items() if os.path.exists(s) else [])]; json.dump(d,open(sys.argv[1]+\"/ustawienia.json\",\"w\"))' $ZDALNY"
done

sudo -n systemd-run --quiet --unit="$JEDNOSTKA" --collect --working-directory="$APLIKACJA" \
	-E PYTHONDONTWRITEBYTECODE=1 -E DANACO_E2E_ZDALNY="$ZDALNY" /usr/bin/python3 "$APLIKACJA/testy/e2e/usluga_probna.py" "$ROBOCZY" "$PORT"
for _ in $(seq 1 120); do
	if /usr/bin/python3 -c "import urllib.request,sys; urllib.request.urlopen('http://127.0.0.1:$PORT/', timeout=2)" 2>/dev/null; then
		break
	fi
	sleep 1
done
NODE_PATH=${NODE_PATH:-/danaco/programy/kod/node/lib/node_modules} PLAYWRIGHT_BROWSERS_PATH=${PLAYWRIGHT_BROWSERS_PATH:-/danaco/cache/playwright} \
	node "$APLIKACJA/testy/e2e/scenariusz.cjs" "$ROBOCZY" "$PORT" "$ZRZUTY"
