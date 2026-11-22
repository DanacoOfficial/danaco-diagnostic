#!/bin/bash
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Test od początku do końca wersji programu (staging): usługa próbna z katalogu wersji (root, osobny port i katalog
# roboczy) + scenariusz Playwright na prawdziwych serwerach. Na pozostałych serwerach testowana wersja działa z kopii
# w /tmp (z ustawieniami tamtego serwera uzupełnionymi o pola nowej wersji), więc cały test sprawdza nowy kod.
# Bez DANACO_E2E_APLIKACJA sprawdza wersję zainstalowaną. Uruchamia konto danaco-official z sudo; katalog roboczy, kopie na
# serwerach i jednostka systemd są usuwane na końcu.
# Port i nazwę jednostki zmieniają DANACO_E2E_PORT i DANACO_E2E_JEDNOSTKA (próby poza wydaniem, bez kolizji z nim).
# DANACO_E2E_SCENARIUSZ=<plik.cjs> uruchamia własny scenariusz zamiast scenario.cjs (te same argumenty; dowody i pomiary kontem próbnym
# z pliku <katalog-roboczy>/konto-probne — klucz roli „dowody”, tylko odczyt, ważny do końca usługi próbnej, najwyżej 24 h).
# Użycie: tests/e2e/run.sh [katalog-na-zrzuty]
set -euo pipefail
# Domyślnie wersja zainstalowana: w katalogu usług serwera (/<serwer>/danaco-services/danaco-diagnostic), przed przeniesieniem
# w katalogu głównym serwera (/<serwer>/danaco-diagnostic), a na serwerze bez niego w /danaco-services.
ZAINSTALOWANA=/$(hostname -s)/danaco-services/danaco-diagnostic/app
[ -d "$ZAINSTALOWANA" ] || ZAINSTALOWANA=/$(hostname -s)/danaco-diagnostic/app
[ -d "$ZAINSTALOWANA" ] || ZAINSTALOWANA=/danaco-services/danaco-diagnostic/app
# Żywe ustawienia serwera (root): katalog sekretów pod katalogiem głównym albo /etc/danaco/danaco-diagnostic.
# shellcheck disable=SC2016  # wykonuje powłoka roota danego serwera
# Plik nazywa się settings.json; dawna nazwa ustawienia.json to ostatni kandydat dla drugiego serwera, którego instalator jej jeszcze nie przemianował.
WYBOR_USTAWIEN='for u in /etc/danaco/secrets/danaco-diagnostic/settings.json /etc/danaco/danaco-diagnostic/settings.json /etc/danaco/secrets/danaco-diagnostic/ustawienia.json /etc/danaco/danaco-diagnostic/ustawienia.json; do [ -e "$u" ] && break; done'
APLIKACJA=${DANACO_E2E_APLIKACJA:-$ZAINSTALOWANA}
# Wartości startowe jadą do drugiego serwera razem z app/ (w programie zainstalowanym są w app/diagnostic-config/).
KOPIOWANE=(app)
[ ! -d "$APLIKACJA/../diagnostic-config" ] || KOPIOWANE+=(diagnostic-config)
ZRZUTY=${1:-${TMPDIR:-/tmp}}
PORT=${DANACO_E2E_PORT:-9195}
JEDNOSTKA=${DANACO_E2E_JEDNOSTKA:-danaco-diagnostic-e2e}
# Jedna usługa próbna na jednostkę: drugie wydanie (z innej sesji albo konta) czeka na koniec pierwszego, zamiast nie wystartować
# i w sprzątaniu zatrzymać cudzą usługę. Blokada jest zakładana przed pułapką sprzątania; do flock wystarcza deskryptor do odczytu.
BLOKADA=/run/lock/$JEDNOSTKA.lock
[ -e "$BLOKADA" ] || (umask 000 && : >> "$BLOKADA")
exec 9<"$BLOKADA"
if ! flock -n 9; then
	echo "Staging ($JEDNOSTKA) jest zajęty przez inne wydanie — czekam na jego koniec…" >&2
	flock -w 1800 9 || { echo "BŁĄD staging ($JEDNOSTKA) zajęty dłużej niż 30 minut"; exit 1; }
fi
# Katalog roboczy próbnej usługi: staging projektu (przy wydaniu) albo katalog tymczasowy.
ROBOCZY=$(mktemp -d "${DANACO_E2E_KATALOG:-${TMPDIR:-/tmp}}/danaco-e2e.XXXXXX")
chmod 0755 "$ROBOCZY"

# Serwery z listy produkcji (niewyłączone, z dostępem SSH), na których test działa na plikach.
mapfile -t SERWERY < <(sudo -n sh -c "$WYBOR_USTAWIEN; exec /usr/bin/python3 -I -c \"\$0\" \"\$u\"" "import json,sys; d=json.load(open(sys.argv[1])); print('\n'.join(s['ssh'] for s in d.get('sasiedzi', []) if s.get('ssh') and not s.get('wylaczony')))")
ZDALNY="/tmp/danaco-staging-$(basename "$ROBOCZY")"
# Kontrola lekka (DANACO_E2E_LEKKI=1, `danaco-diagnostic-release wydaj --bez-testow`): usługa próbna z kodu wersji wstaje, odpowiada na
# /api/zdrowie i podaje stronę (200); bez kopii wersji na drugie serwery i bez scenariusza w przeglądarce.
[ "${DANACO_E2E_LEKKI:-0}" != 1 ] || SERWERY=()

sprzatanie() {
	local alias proba=""
	[ ! -f "$ROBOCZY/katalog-probny" ] || proba=$(cat "$ROBOCZY/katalog-probny")
	if [[ "$proba" =~ ^/tmp/danaco-e2e-[0-9]+$ ]]; then
		# Katalog próbny zostaje tylko, gdy test przerwał się przed jego usunięciem ze strony.
		if [ -e "$proba" ]; then
			{ sudo -n chown -R "$(id -u):$(id -g)" -- "$proba" && rm -r -- "$proba"; } || echo "UWAGA: nie udało się usunąć $proba" >&2
		fi
		for alias in "${SERWERY[@]}"; do
			ssh -o BatchMode=yes "$alias" "[ ! -e $proba ] || { sudo -n chown -R \$(id -u):\$(id -g) $proba && bash -lc 'rm -r -- $proba'; }" \
				|| echo "UWAGA: nie udało się usunąć $proba na $alias" >&2
		done
	fi
	for alias in "${SERWERY[@]}"; do
		# Kopia wersji ma katalogi tylko do odczytu (jak w wersje/): najpierw zapis, potem rm tamtego serwera.
		if ! ssh -o BatchMode=yes "$alias" "sudo -n chown -R \$(id -u):\$(id -g) $ZDALNY && chmod -R u+w $ZDALNY && bash -lc 'rm -r -- $ZDALNY'"; then
			echo "UWAGA: nie udało się usunąć $ZDALNY na $alias" >&2
		fi
	done
	sudo -n systemctl stop "$JEDNOSTKA" 2>/dev/null || true
	sudo -n systemctl reset-failed "$JEDNOSTKA" 2>/dev/null || true
	# Pliki usługi próbnej należą do roota: przejmuje je konto testu, a rm przenosi katalog do kosza (zasada serwera).
	sudo -n chown -R "$(id -u):$(id -g)" -- "${ROBOCZY:?}"
	rm -r -- "${ROBOCZY:?}"
}
trap sprzatanie EXIT

# Kopia na drugim serwerze ma własną, pustą bazę odwiedzin: z produkcyjną test widziałby prawdziwe wizyty zamiast próbnych.
for alias in "${SERWERY[@]}"; do
	ssh -o BatchMode=yes "$alias" "sudo -n install -d -m 0700 $ZDALNY"
	tar -C "$APLIKACJA/.." --exclude='__pycache__' -c "${KOPIOWANE[@]}" | ssh -o BatchMode=yes "$alias" "sudo -n tar -x --no-same-owner -C $ZDALNY"
	ssh -o BatchMode=yes "$alias" "sudo -n sh -c '$WYBOR_USTAWIEN; exec python3 -I -c \"\$0\" \"\$u\" \"\$1\"' 'import json,os,sys; d=json.load(open(sys.argv[1])); z=sys.argv[2]; s=next((p for p in (z+\"/diagnostic-config\", z+\"/app/diagnostic-config\") if os.path.isdir(p)), z)+\"/ustawienia-\"+d[\"serwer\"]+\".json\"; [d.setdefault(k,v) for k,v in (json.load(open(s)).items() if os.path.exists(s) else []) if k!=\"katalog_logow\"]; d.setdefault(\"odwiedziny\",{})[\"katalog_danych\"]=z+\"/odwiedziny\"; json.dump(d,open(z+\"/settings.json\",\"w\"))' $ZDALNY"
done

sudo -n systemd-run --quiet --unit="$JEDNOSTKA" --collect --working-directory="$APLIKACJA" \
	-E PYTHONDONTWRITEBYTECODE=1 -E DANACO_E2E_ZDALNY="$ZDALNY" /usr/bin/python3 "$APLIKACJA/tests/e2e/sample_service.py" "$ROBOCZY" "$PORT"
WSTALA=0
for _ in $(seq 1 120); do
	if /usr/bin/python3 -c "import urllib.request,sys; urllib.request.urlopen('http://127.0.0.1:$PORT/', timeout=2)" 2>/dev/null; then
		WSTALA=1
		break
	fi
	# Usługa próbna padła przy starcie (np. brak pliku ustawień po zmianie nazwy): nie ma na co czekać.
	systemctl is-active --quiet "$JEDNOSTKA" || break
	sleep 1
done
if [ "$WSTALA" != 1 ]; then
	# Bez tego scenariusz zgłaszał tylko „page.goto: net::ERR_CONNECTION_REFUSED”; przyczyna jest w dzienniku jednostki.
	echo "BŁĄD usługa próbna ($JEDNOSTKA) nie wstała na porcie $PORT — ostatnie wpisy jej dziennika:"
	sudo -n journalctl -q --no-pager -u "$JEDNOSTKA" --since "-3min" -n 25 -o cat 2>/dev/null | sed 's/^/      /' || true
	exit 1
fi
if [ "${DANACO_E2E_LEKKI:-0}" = 1 ]; then
	# Wiersze „OK” i „BŁĄD” czyta `danaco-diagnostic-release` tak samo jak ze scenariusza; kod wyjścia 1 przy każdym błędzie.
	/usr/bin/python3 - "$PORT" <<'PY'
import json
import sys
import urllib.request

port, kod = sys.argv[1], 0


def sprawdz(opis, ok, szczegoly=""):
    global kod
    print(("OK    " if ok else "BŁĄD ") + opis + (" — " + szczegoly if szczegoly else ""), flush=True)
    kod = kod if ok else 1


try:
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/zdrowie", timeout=10) as odpowiedz:
        zdrowie = json.load(odpowiedz)
        sprawdz("usługa próbna wstała i odpowiada na /api/zdrowie", odpowiedz.status == 200 and zdrowie.get("ok") is True, "wersja " + str(zdrowie.get("wersja_programu")))
except Exception as blad:  # noqa: BLE001 — każdy błąd to wynik kontroli, nie awaria skryptu
    sprawdz("usługa próbna wstała i odpowiada na /api/zdrowie", False, f"{type(blad).__name__}: {blad}")
try:
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=10) as odpowiedz:
        sprawdz("strona główna daje 200 i ma treść", odpowiedz.status == 200 and len(odpowiedz.read(8192)) > 1000)
except Exception as blad:  # noqa: BLE001
    sprawdz("strona główna daje 200 i ma treść", False, f"{type(blad).__name__}: {blad}")
sys.exit(kod)
PY
	exit $?
fi
NODE_PATH=${NODE_PATH:-/danaco-nexus/danaco-programs/code/node/lib/node_modules} PLAYWRIGHT_BROWSERS_PATH=${PLAYWRIGHT_BROWSERS_PATH:-/danaco-nexus/danaco-cache/browsers/playwright} \
	node "${DANACO_E2E_SCENARIUSZ:-$APLIKACJA/tests/e2e/scenario.cjs}" "$ROBOCZY" "$PORT" "$ZRZUTY"
