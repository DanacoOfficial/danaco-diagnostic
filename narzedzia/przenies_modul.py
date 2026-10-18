#!/usr/bin/python3
"""Przeniesienie modułu Pythona do podpakietu z aliasem tożsamościowym w dawnej ścieżce (etap 1 migracji, P1 §2.3).

Użycie (z korzenia repozytorium):
  python3 narzedzia/przenies_modul.py <podpakiet> <moduł>[=<nowa_nazwa>] [<moduł>...] [--etap przeniesienie|alias|oba]
                                      [--korzen-pakietu app/danaco_diagnostic]

Etap `przeniesienie`: `git mv <pakiet>/<moduł>.py <pakiet>/<podpakiet>/<nowa_nazwa>.py` (podpakiet musi już mieć `__init__.py`).
Etap `alias`: w dawnej ścieżce powstaje alias zgodności (podmiana w `sys.modules`, więc `from . import x`, `import pakiet.x`
i `mock.patch("pakiet.x.y")` działają bez zmian), a importy względne przeniesionego modułu są przepisane: moduł z tego samego
podpakietu zostaje za jedną kropką, wszystko inne dostaje kropkę więcej (`from .kontekst import …` → `from ..kontekst import …`).
Domyślnie oba etapy po kolei; dwa osobne commity (najpierw sam `git mv`) zachowują historię pliku dla `git log --follow`.
Moduły z `__file__` są wypisywane do ręcznego sprawdzenia ścieżek liczonych od pliku.
"""

import argparse
import ast
import re
import subprocess
import sys
from pathlib import Path

ALIAS = '''"""Alias zgodności: moduł przeniesiony do `{nowa}` (etap 1 migracji)."""
import sys as _sys

from .{podpakiet} import {nazwa} as _modul

_sys.modules[__name__] = _modul
'''


def git(korzen: Path, *argumenty: str) -> None:
    subprocess.run(["git", "-C", str(korzen), *argumenty], check=True)


def przepisz_importy(tresc: str, sasiedzi: set[str]) -> str:
    """Importy względne (`from .x import`, `from . import x`) po przeniesieniu o jeden poziom w głąb: do modułów z `sasiedzi`
    (ten sam podpakiet) jedną kropką, do reszty korzenia pakietu dwiema."""
    drzewo = ast.parse(tresc)
    wiersze = tresc.splitlines(keepends=True)
    zamiany: list[tuple[int, int, str]] = []
    for wezel in ast.walk(drzewo):
        if not isinstance(wezel, ast.ImportFrom) or wezel.level != 1:
            continue
        poczatek, koniec = wezel.lineno - 1, wezel.end_lineno
        if wezel.module:
            kropki = "." if wezel.module.split(".")[0] in sasiedzi else ".."
            tekst = "".join(wiersze[poczatek:koniec])
            nowy = re.sub(r"^(\s*from\s+)\.", r"\g<1>" + kropki, tekst, count=1)
        else:
            wlasne = [a for a in wezel.names if a.name in sasiedzi]
            obce = [a for a in wezel.names if a.name not in sasiedzi]
            czesci = []
            if wlasne:
                czesci.append("from . import " + ", ".join(a.name + (f" as {a.asname}" if a.asname else "") for a in wlasne))
            if obce:
                czesci.append("from .. import " + ", ".join(a.name + (f" as {a.asname}" if a.asname else "") for a in obce))
            wciecie = re.match(r"\s*", wiersze[poczatek]).group(0)
            nowy = "".join(f"{wciecie}{czesc}\n" for czesc in czesci)
        zamiany.append((poczatek, koniec, nowy))
    for poczatek, koniec, nowy in sorted(zamiany, reverse=True):
        wiersze[poczatek:koniec] = [nowy]
    return "".join(wiersze)


def przenies(korzen: Path, pakiet: Path, podpakiet: str, stary: str, nowy: str) -> None:
    zrodlo = pakiet / f"{stary}.py"
    cel = pakiet / podpakiet / f"{nowy}.py"
    if not (pakiet / podpakiet / "__init__.py").is_file():
        raise SystemExit(f"Podpakiet {pakiet / podpakiet} nie ma __init__.py — załóż go z docstringiem warstwy.")
    if not zrodlo.is_file():
        raise SystemExit(f"Nie ma modułu {zrodlo}.")
    git(korzen, "mv", str(zrodlo.relative_to(korzen)), str(cel.relative_to(korzen)))
    print(f"przeniesiono {zrodlo.relative_to(korzen)} → {cel.relative_to(korzen)}")


def alias(korzen: Path, pakiet: Path, podpakiet: str, stary: str, nowy: str) -> None:
    cel = pakiet / podpakiet / f"{nowy}.py"
    if not cel.is_file():
        raise SystemExit(f"Nie ma przeniesionego modułu {cel}.")
    sasiedzi = {p.stem for p in (pakiet / podpakiet).glob("*.py") if p.stem != "__init__"}
    tresc = cel.read_text(encoding="utf-8")
    nowa_tresc = przepisz_importy(tresc, sasiedzi)
    if nowa_tresc != tresc:
        cel.write_text(nowa_tresc, encoding="utf-8")
        print(f"poprawiono importy w {cel.relative_to(korzen)}")
    if "__file__" in tresc:
        print(f"UWAGA: {cel.relative_to(korzen)} liczy ścieżki od __file__ — sprawdź głębokość (parents[n]).")
    stary_plik = pakiet / f"{stary}.py"
    stary_plik.write_text(ALIAS.format(nowa=f"{podpakiet}/{nowy}.py", podpakiet=podpakiet, nazwa=nowy), encoding="utf-8")
    git(korzen, "add", str(stary_plik.relative_to(korzen)), str(cel.relative_to(korzen)))
    print(f"alias {stary_plik.relative_to(korzen)} → {podpakiet}.{nowy}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Przeniesienie modułu do podpakietu z aliasem zgodności w dawnej ścieżce.")
    parser.add_argument("podpakiet", help="nazwa podpakietu (np. rdzen, wspolne, domeny.pliki)")
    parser.add_argument("moduly", nargs="+", metavar="modul[=nowa_nazwa]")
    parser.add_argument("--etap", choices=("przeniesienie", "alias", "oba"), default="oba")
    parser.add_argument("--korzen-pakietu", default="app/danaco_diagnostic", help="katalog pakietu względem korzenia repozytorium")
    argumenty = parser.parse_args()
    korzen = Path(subprocess.run(["git", "rev-parse", "--show-toplevel"], check=True, capture_output=True, text=True).stdout.strip())
    pakiet = korzen / argumenty.korzen_pakietu
    podpakiet = argumenty.podpakiet.replace(".", "/")
    pary = [(m.split("=")[0], m.split("=")[-1]) for m in argumenty.moduly]
    for stary, nowy in pary:
        if argumenty.etap in ("przeniesienie", "oba"):
            przenies(korzen, pakiet, podpakiet, stary, nowy)
    for stary, nowy in pary:
        if argumenty.etap in ("alias", "oba"):
            alias(korzen, pakiet, podpakiet, stary, nowy)


if __name__ == "__main__":
    sys.exit(main())
