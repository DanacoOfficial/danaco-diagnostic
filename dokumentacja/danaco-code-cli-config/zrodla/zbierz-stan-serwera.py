# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Obecny stan konfiguracji Code CLI jednego serwera: zmienne, flagi i klucze ustawień każdego złożonego miejsca
oraz polityki zarządzanej. Wynik JSON na stdout. Uruchamiany przez sudo na danym serwerze."""
import json, sys
from pathlib import Path

SERWER = Path("/etc/hostname").read_text().strip()
MAGAZYN = Path(f"/{SERWER}/danaco-services/code-cli/profiles")
POLITYKA = Path(f"/{SERWER}/danaco-config/danaco-code-cli-config/managed/{SERWER}/managed-settings.json")


def flagi(argumenty):
    wynik, i = {}, 0
    while i < len(argumenty):
        a = argumenty[i]
        if a.startswith("--"):
            nastepny = argumenty[i + 1] if i + 1 < len(argumenty) else None
            if nastepny is not None and not nastepny.startswith("--"):
                wynik[a] = nastepny; i += 2; continue
            wynik[a] = True
        i += 1
    return wynik


miejsca = {}
for plik in sorted(MAGAZYN.glob("*/*/polecenie.json")):
    nazwa = f"{plik.parent.parent.name}/{plik.parent.name}"
    polecenie = json.loads(plik.read_text(encoding="utf-8"))
    ustawienia = {}
    sciezka = polecenie.get("ustawienia")
    if sciezka and Path(sciezka).is_file():
        ustawienia = json.loads(Path(sciezka).read_text(encoding="utf-8"))
    miejsca[nazwa] = {
        "zmienne": polecenie.get("zmienne", {}),
        "flagi": flagi(polecenie.get("argumenty", [])),
        "flagi_wymuszone_aplikacji": (polecenie.get("aplikacja") or {}).get("flagi_wymuszone", {}),
        "ustawienia": ustawienia,
    }
polityka = json.loads(POLITYKA.read_text(encoding="utf-8")) if POLITYKA.is_file() else {}
json.dump({"serwer": SERWER, "polityka_zarzadzana": polityka, "miejsca": miejsca}, sys.stdout, ensure_ascii=False, indent=1)
