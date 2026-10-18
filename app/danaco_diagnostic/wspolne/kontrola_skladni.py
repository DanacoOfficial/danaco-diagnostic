"""Kontrola składni treści pliku przed zapisem: JSON, YAML, TOML, Python oraz skrypty bash i sh.

Treść jest tylko analizowana, nigdy wykonywana. Rodzaj pliku wynika z rozszerzenia, a dla plików bez rozszerzenia z wiersza
`#!`. Plik innego rodzaju przechodzi tylko kontrolę kodowania (UTF-8, bez bajtów zerowych). Brak biblioteki YAML (pakiet systemowy
`python3-yaml`, zależność opcjonalna) albo powłoki na serwerze nie blokuje zapisu: kontrola jest wtedy zgłoszona jako pominięta,
z powodem, żeby strona mogła o tym poinformować.
"""

import ast
import json
import re
import shutil
import subprocess
import tomllib
from typing import Any

LIMIT_POWLOKI_S = 10
KATALOGI_PROGRAMOW = "/usr/local/bin:/usr/bin:/bin"
ROZSZERZENIA = {
    ".json": "json", ".yml": "yaml", ".yaml": "yaml", ".toml": "toml", ".py": "python", ".sh": "bash", ".bash": "bash",
}
POWLOKI = {"bash": "bash", "sh": "sh", "dash": "sh"}
MAKS_KOMUNIKATU = 600
# Początek wiersza komunikatu powłoki: nazwa programu (także ze ścieżką, np. `/usr/bin/bash: `), po której stoi dwukropek.
WZOR_PRZEDROSTKA_POWLOKI = re.compile(r"^(?:\S*/)?(?:ba|da)?sh: ", re.MULTILINE)


def rodzaj_kontroli(sciezka: str, tresc: bytes) -> str | None:
    """Nazwa kontroli dla pliku (`json`, `yaml`, `toml`, `python`, `bash`, `sh`) albo None, gdy plik nie ma kontroli składni."""
    nazwa = sciezka.rsplit("/", 1)[-1]
    z_rozszerzenia = ROZSZERZENIA.get("." + nazwa.rsplit(".", 1)[1].lower()) if "." in nazwa.lstrip(".") else None
    if z_rozszerzenia not in (None, "bash"):
        return z_rozszerzenia
    # Skrypt `.sh` z wierszem `#!/bin/sh` sprawdza się powłoką sh, bo bash przepuściłby składnię, której sh nie zna.
    return _z_interpretera(tresc) or z_rozszerzenia


def _z_interpretera(tresc: bytes) -> str | None:
    pierwszy = tresc[:200].split(b"\n", 1)[0].decode("utf-8", errors="replace")
    slowa = pierwszy[2:].split() if pierwszy.startswith("#!") else []
    if not slowa:
        return None
    interpreter = slowa[1] if slowa[0].endswith("/env") and len(slowa) > 1 else slowa[0]
    nazwa_interpretera = interpreter.rsplit("/", 1)[-1]
    if nazwa_interpretera.startswith("python"):
        return "python"
    return POWLOKI.get(nazwa_interpretera)


def _wynik(rodzaj: str | None, ok: bool, komunikat: str | None = None, wiersz: int | None = None, kolumna: int | None = None,
           pominieta: str | None = None) -> dict[str, Any]:
    wynik: dict[str, Any] = {"rodzaj": rodzaj, "ok": ok}
    if komunikat:
        wynik["komunikat"] = komunikat[:MAKS_KOMUNIKATU]
    if wiersz is not None:
        wynik["wiersz"] = wiersz
    if kolumna is not None:
        wynik["kolumna"] = kolumna
    if pominieta:
        wynik["pominieta"] = pominieta
    return wynik


def _json(tekst: str) -> dict[str, Any]:
    try:
        json.loads(tekst)
    except json.JSONDecodeError as blad:
        return _wynik("json", False, blad.msg, blad.lineno, blad.colno)
    except RecursionError:
        return _wynik("json", False, "Zbyt głębokie zagnieżdżenie.")
    return _wynik("json", True)


def _toml(tekst: str) -> dict[str, Any]:
    try:
        tomllib.loads(tekst)
    except tomllib.TOMLDecodeError as blad:
        return _wynik("toml", False, str(blad))
    return _wynik("toml", True)


def _python(tekst: str, nazwa: str) -> dict[str, Any]:
    try:
        ast.parse(tekst, filename=nazwa)
    except SyntaxError as blad:
        return _wynik("python", False, blad.msg, blad.lineno, blad.offset)
    except (ValueError, RecursionError, MemoryError) as blad:
        return _wynik("python", False, str(blad) or type(blad).__name__)
    return _wynik("python", True)


def _yaml(tekst: str) -> dict[str, Any]:
    try:
        import yaml
    except ImportError:
        return _wynik("yaml", True, pominieta="Plik YAML bez kontroli składni (brak pakietu python3-yaml).")
    try:
        for _ in yaml.safe_load_all(tekst):
            pass
    except yaml.YAMLError as blad:
        znacznik = getattr(blad, "problem_mark", None)
        opis = getattr(blad, "problem", None) or str(blad)
        return _wynik("yaml", False, opis, znacznik.line + 1 if znacznik else None, znacznik.column + 1 if znacznik else None)
    return _wynik("yaml", True)


def bez_przedrostka_powloki(opis: str) -> str:
    """Komunikat powłoki bez nazwy programu na początku wiersza (`bash: line 3: …` → `line 3: …`); ścieżki w środku komunikatu zostają."""
    return WZOR_PRZEDROSTKA_POWLOKI.sub("", opis)


def _powloka(rodzaj: str, tresc: bytes) -> dict[str, Any]:
    program = shutil.which(rodzaj, path=KATALOGI_PROGRAMOW)
    if program is None:
        return _wynik(rodzaj, True, pominieta=f"Na tym serwerze nie ma powłoki {rodzaj}, więc składnia nie została sprawdzona.")
    try:
        wynik = subprocess.run([program, "-n"], input=tresc, capture_output=True, timeout=LIMIT_POWLOKI_S, check=False,
                               env={"LC_ALL": "C.UTF-8", "PATH": KATALOGI_PROGRAMOW})
    except subprocess.TimeoutExpired:
        return _wynik(rodzaj, False, f"Sprawdzenie składni trwało ponad {LIMIT_POWLOKI_S} s.")
    if wynik.returncode == 0:
        return _wynik(rodzaj, True)
    return _wynik(rodzaj, False, bez_przedrostka_powloki(wynik.stderr.decode("utf-8", errors="replace").strip()))


def sprawdz(sciezka: str, tresc: bytes) -> dict[str, Any]:
    """Wynik kontroli: `rodzaj` (None, gdy plik nie ma kontroli składni), `ok`, a przy błędzie `komunikat`, `wiersz` i `kolumna`
    (gdy znane). Pole `pominieta` zawiera powód, gdy kontroli nie dało się wykonać na tym serwerze."""
    if b"\x00" in tresc:
        return _wynik(None, False, "Plik zawiera bajt zerowy, więc nie jest tekstem.")
    try:
        tekst = tresc.decode("utf-8")
    except UnicodeDecodeError as blad:
        return _wynik(None, False, f"Plik nie jest poprawnym UTF-8 (bajt {blad.start}).")
    rodzaj = rodzaj_kontroli(sciezka, tresc)
    if rodzaj is None:
        return _wynik(None, True)
    if rodzaj == "json":
        return _json(tekst)
    if rodzaj == "toml":
        return _toml(tekst)
    if rodzaj == "python":
        return _python(tekst, sciezka)
    if rodzaj == "yaml":
        return _yaml(tekst)
    return _powloka(rodzaj, tresc)
