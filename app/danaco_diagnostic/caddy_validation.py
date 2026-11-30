# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Czytelny opis wyniku `caddy validate`: plik i wiersz z błędem, opis po polsku i oryginalny komunikat Caddy.

Caddy wypisuje dziennik JSON i na końcu jeden wiersz `Error: …` z przedrostkami etapów (`adapting config using caddyfile:`,
`loading new config:`); miejsce błędu podaje jako `plik:wiersz` albo `line N`. Opis po polsku powstaje tylko dla znanych
komunikatów; pozostałe zostają w brzmieniu Caddy.
"""

import json
import re
from pathlib import Path
from typing import Any

from .cleanup import oczysc_tekst

MAKS_DLUGOSC_KOMUNIKATU = 300
PRZEDROSTKI_ETAPOW = ("adapting config using caddyfile:", "adapting config:", "loading new config:", "loading initial config:", "loading config:")
MIEJSCE_W_PLIKU = re.compile(r"(?P<plik>[^\s:,'\"\[\]]+):(?P<wiersz>\d+)(?=[:,\s]|$)")
ROZSZERZENIA_PLIKOW_CADDY = ("Caddyfile", ".caddy", ".caddyfile")
MIEJSCE_WIERSZ = re.compile(r"\bline (?P<wiersz>\d+)\b")
# Brzmienie komunikatów sprawdzone na Caddy 2.11 (`caddy validate` na plikach próbnych); kolejność ma znaczenie, bo pierwszy pasujący wygrywa.
OPISY_BLEDOW = (
    (re.compile(r"parsing caddyfile tokens for '([^']+)': unrecognized subdirective ([^\s,]+)"), "nieznana poddyrektywa „{1}” w dyrektywie „{0}”"),
    (re.compile(r"parsing caddyfile tokens for '([^']+)': too few arguments"), "za mało argumentów dyrektywy „{0}”"),
    (re.compile(r"[Ww]rong argument count or unexpected line ending after '([^']*)'"), "zła liczba argumentów albo przedwczesny koniec wiersza po „{0}”"),
    (re.compile(r"unrecognized directive: (\S+)"), "nieznana dyrektywa „{0}”"),
    (re.compile(r"unrecognized global option: (\S+)"), "nieznana opcja globalna „{0}”"),
    (re.compile(r"File to import not found: ([^,]+)"), "nie ma pliku do wczytania (import) {0}"),
    (re.compile(r"ambiguous site definition: (\S+)"), "adres {0} jest zdefiniowany w więcej niż jednej witrynie"),
    (re.compile(r"syntax error: unexpected token '([^']*)', expecting '([^']*)'"), "błąd składni: nieoczekiwany element „{0}”, oczekiwano „{1}”"),
    (re.compile(r"subject does not qualify for certificate: '([^']*)'"), "„{0}” nie jest poprawnym adresem witryny; zwykle to nadmiarowa klamra zamykająca"),
)
LANCUCH_IMPORTOW = re.compile(r"\s*import chain:? \[[^\]]*\]\s*$")


def _wiersz_bledu(tekst: str) -> str:
    """Wiersz `Error: …`, a bez niego ostatni wpis dziennika JSON z poziomem błędu albo ostatni niepusty wiersz."""
    wiersze = [w.strip() for w in tekst.splitlines() if w.strip()]
    for wiersz in reversed(wiersze):
        if wiersz.startswith("Error:"):
            return wiersz.removeprefix("Error:").strip()
    for wiersz in reversed(wiersze):
        try:
            wpis = json.loads(wiersz)
        except ValueError:
            return wiersz
        if isinstance(wpis, dict) and wpis.get("level") in ("error", "fatal"):
            return " ".join(str(wpis[k]) for k in ("msg", "error") if wpis.get(k))
    return ""


def _bez_przedrostkow(tekst: str) -> str:
    zmiana = True
    while zmiana:
        zmiana = False
        for przedrostek in PRZEDROSTKI_ETAPOW:
            if tekst.startswith(przedrostek):
                tekst, zmiana = tekst.removeprefix(przedrostek).strip(), True
    return tekst


def _plik_bezwzgledny(plik: str, plik_ustawien: str | None) -> str | None:
    """Ścieżka pliku z błędem; względną nazwę głównego pliku ustawień zamienia na jego pełną ścieżkę, inne względne pomija."""
    if plik.startswith("/"):
        return plik
    if plik_ustawien and plik == Path(plik_ustawien).name:
        return plik_ustawien
    return None


def opis_bledu(tekst: str, plik_ustawien: str | None = None) -> dict[str, Any]:
    """Opis błędu walidacji: `komunikat` (gotowe zdanie), `opis` (po polsku albo None), `plik`, `wiersz` i `tekst_caddy`."""
    tekst_caddy = oczysc_tekst(LANCUCH_IMPORTOW.sub("", _bez_przedrostkow(_wiersz_bledu(tekst))), MAKS_DLUGOSC_KOMUNIKATU)
    if not tekst_caddy:
        return {"komunikat": "Caddy nie podał opisu błędu.", "opis": None, "plik": None, "wiersz": None, "tekst_caddy": None}
    plik, wiersz = None, None
    # „host:port” w treści błędu nie jest miejscem w pliku: liczy się tylko ścieżka bezwzględna albo nazwa pliku Caddy.
    miejsca = [m for m in MIEJSCE_W_PLIKU.finditer(tekst_caddy) if m.group("plik").startswith("/") or m.group("plik").endswith(ROZSZERZENIA_PLIKOW_CADDY)]
    if miejsca:
        plik, wiersz = _plik_bezwzgledny(miejsca[0].group("plik"), plik_ustawien), int(miejsca[0].group("wiersz"))
    elif (miejsce := MIEJSCE_WIERSZ.search(tekst_caddy)) is not None:
        wiersz = int(miejsce.group("wiersz"))
    opis = next((wzor.format(*(g.strip() for g in d.groups())) for wyrazenie, wzor in OPISY_BLEDOW if (d := wyrazenie.search(tekst_caddy))), None)
    if plik:
        miejsce = f"Plik {plik}" + (f", wiersz {wiersz}" if wiersz else "")
    else:
        miejsce = f"Wiersz {wiersz}" if wiersz else ""
    zdanie = f"{miejsce}: {opis}" if miejsce and opis else (miejsce or (opis[0].upper() + opis[1:] if opis else ""))
    return {"komunikat": f"{zdanie}. Komunikat Caddy: {tekst_caddy}" if zdanie else f"Komunikat Caddy: {tekst_caddy}", "opis": opis, "plik": plik, "wiersz": wiersz, "tekst_caddy": tekst_caddy}
