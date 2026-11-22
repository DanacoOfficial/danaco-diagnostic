# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Pomoce testów zakładki Danaco Config: próbne repozytorium konfiguracji z git, próbny magazyn Code CLI i mock polecenia `danaco-code-cli`.

Mock składa konfigurację miejsca według tej samej umowy plików co prawdziwy program (profile.json i sekcje tresc/ na wejściu, pliki
złożone i odcisk.json z skrótami na wyjściu), odrzuca te same typy błędów (model spoza katalogu, brak instrukcji) i zachowuje się
zależnie od plików sterujących w `magazyn/sterowanie/` (nieudana próba, nieudane cofnięcie, nieudana kontrola). Każde wywołanie trafia
do `magazyn/wywolania.txt`, więc testy sprawdzają, co usługa uruchomiła.
"""

import hashlib
import json
import subprocess
import textwrap
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from danaco_diagnostic import config_recognition, explorer, code_cli_stages
from danaco_diagnostic.context import SRODOWISKO_POLECEN
from danaco_diagnostic.outside_sandbox import POLECENIE_POZA_SANDBOX

MODELE = [
    {"nazwa": "claude-opus-5-5", "od_wersji": "2.1.289", "wysilki": ["low", "medium", "high", "xhigh", "max"]},
    {"nazwa": "claude-sonnet-5-5", "od_wersji": "2.1.289", "wysilki": ["low", "medium", "high", "xhigh", "max"]},
    {"nazwa": "claude-haiku-5-5", "od_wersji": "2.1.293", "wysilki": ["low", "medium"]},
]
NARZEDZIA = ["Bash", "Edit", "Glob", "Grep", "Read", "ToolSearch", "WebSearch", "Write"]
MIEJSCE_ASYSTENT = {
    "nazwa": "Asystent programu diagnostycznego",
    "rodzaj": "asystent-aplikacji",
    "serwery": ["danaco-nexus", "danaco-server"],
    "konto": "admin",
    "wersja": "produkcja",
    "model": "claude-opus-5-5",
    "wysilek": "medium",
    "limity": {"czas_s": 900, "kroki": 40},
    "uprawnienia": {"tryb": "bypassPermissions", "potwierdzenia": "rozmowa"},
    "narzedzia": ["Read", "Edit", "Write", "Glob", "Grep", "Bash"],
    "mcp": ["danaco-programs"],
    "hooki": [],
    "skille": [],
    "agenci": {"wbudowani": False, "rownolegle": 10},
    "terytorium": {"zakres": "serwer", "komputer": False},
    "programy": {"dziedziny": [], "programy": [], "wszystkie": True},
    "konta": ["konto-1", "konto-2"],
    "pamiec": {"dni": 30, "automatyczna": False},
    "polityka": "wlasna",
    "tresc": {"zrodlo": "repozytorium"},
    "zmienne": {},
}
def zaufany_katalog_testu(przypadek: unittest.TestCase) -> None:
    """Katalog testu leży w drzewie z zapisem dla grupy, więc kontrola zaufanych ścieżek repozytorium (`eksplorator`) jest w teście spełniona z założenia."""
    zaufany = mock.patch.object(explorer, "nazwy_zmienia_tylko_zaufany", return_value=True)
    zaufany.start()
    przypadek.addCleanup(zaufany.stop)


SZKIELET_SEKCJI = "# {nazwa}\n\n> Opis sekcji {nazwa}.\n"

MOCK = '''#!/usr/bin/env python3
"""Mock danaco-code-cli do testów usługi diagnostycznej (polecenia: render, rollback, pin, check)."""
import hashlib, json, os, shutil, sys
from pathlib import Path

MAGAZYN = Path(__ARG_MAGAZYN__)
argumenty = sys.argv[1:]
repozytorium = Path(__ARG_REPOZYTORIUM__)
katalog = MAGAZYN
while argumenty and argumenty[0].startswith("--"):
    opcja = argumenty.pop(0)
    wartosc = argumenty.pop(0)
    if opcja == "--repository":
        repozytorium = Path(wartosc)
    elif opcja == "--store":
        katalog = Path(wartosc)
with open(MAGAZYN / "wywolania.txt", "a", encoding="utf-8") as plik:
    plik.write(" ".join(sys.argv[1:]) + "\\n")
sterowanie = MAGAZYN / "sterowanie"


def blad(tekst):
    print("danaco-code-cli: " + tekst, file=sys.stderr)
    sys.exit(1)


def skrot(tresc):
    return hashlib.sha256(tresc.encode()).hexdigest()


polecenie = argumenty[0]
if polecenie == "render":
    projekt, nazwa = argumenty[1].split("/")
    plik = repozytorium / f"danaco-{projekt}" / nazwa / "profile.json"
    if not plik.is_file():
        blad(f"brak pliku miejsca {plik}")
    pola = json.loads(plik.read_text(encoding="utf-8"))
    modele = {m["nazwa"] for m in json.loads((repozytorium / "options" / "modele.json").read_text(encoding="utf-8"))}
    if pola["model"] not in modele:
        blad(f"{argumenty[1]}: model {pola['model']!r} spoza katalogu opcji")
    sekcje = {}
    for s in ("tozsamosc", "instrukcja", "zasady", "styl", "produkt"):
        sciezka = repozytorium / f"danaco-{projekt}" / nazwa / "tresc" / f"{s}.md"
        if sciezka.is_file():
            tresc = "\\n".join(w for w in sciezka.read_text(encoding="utf-8").splitlines() if not w.startswith("# ") and not w.startswith(">")).strip()
            if tresc:
                sekcje[s] = tresc
    if pola.get("tresc", {}).get("zrodlo", "repozytorium") == "repozytorium" and not sekcje:
        blad(f"{argumenty[1]}: instrukcja pusta: żadna sekcja tresc/*.md nie ma treści (uzupełnia właściciel)")
    if "--check" in argumenty:
        print(f"{argumenty[1]}: poprawne (8 plików, Claude 2.1.296 produkcja)")
        sys.exit(0)
    cel = katalog / "profiles" / projekt / nazwa
    pliki = {
        "ustawienia.json": json.dumps({"model": pola["model"], "uprawnienia": pola["uprawnienia"]["tryb"]}, ensure_ascii=False) + "\\n",
        "mcp.json": json.dumps({"mcpServers": {n: {"args": [str(repozytorium.parent) + "/mcp"]} for n in pola["mcp"]}}) + "\\n",
        "zmienne.txt": f"DANACO_PROFILE={argumenty[1]}\\n",
        "polecenie.json": json.dumps({
            "miejsce": argumenty[1], "program": str(katalog / "bin" / ("danaco-official-engine-" + {"produkcja": "production", "przedsionek": "staging"}.get(pola['wersja'], pola['wersja']))),
            "argumenty": ["-p", "--model", pola["model"], "--setting-sources", "", "--settings", str(cel / "ustawienia.json")],
            "zmienne": {"DANACO_PROFILE": argumenty[1]},
        }, ensure_ascii=False) + "\\n",
        "jednostka.conf": f"User={pola['konto']}\\n",
        "przydzial.json": json.dumps(pola.get("programy", {})) + "\\n",
        "polityka/managed-settings.json": "{}\\n",
    }
    if sekcje:
        pliki["instructions.txt"] = "\\n\\n".join(sekcje.values()) + "\\n"
    pliki["odcisk.json"] = json.dumps({
        "miejsce": argumenty[1], "rewizja": "", "wersja_claude": "2.1.296", "elementy": {"model": f"własny: {pola['model']}"},
        "do_uzupelnienia": [], "pliki": {n: skrot(t) for n, t in sorted(pliki.items())},
    }, ensure_ascii=False) + "\\n"
    domyslny = katalog == MAGAZYN
    if domyslny and (sterowanie / "proba-niezgodna").exists():
        print(f"{argumenty[1]}: próba niezgodna, przywrócono poprzednią wersję:", file=sys.stderr)
        print("  model 'inny' zamiast oczekiwanego", file=sys.stderr)
        sys.exit(1)
    nowy = cel.parent / (nazwa + ".nowy")
    if nowy.exists():
        shutil.rmtree(nowy)
    for n, t in pliki.items():
        (nowy / n).parent.mkdir(parents=True, exist_ok=True)
        (nowy / n).write_text(t, encoding="utf-8")
    if cel.exists():
        shutil.rmtree(cel)
    nowy.rename(cel)
    print(f"{argumenty[1]}: zastosowane ({cel})")
elif polecenie in ("rollback", "pin", "check"):
    if (sterowanie / f"{polecenie}-niepowodzenie").exists():
        blad(f"{polecenie} nie powiodło się (mock)")
    print(f"{polecenie} {' '.join(argumenty[1:])}: ok")
else:
    blad("nieznane polecenie")
'''


def zapisz_json(sciezka: Path, dane: Any) -> None:
    sciezka.parent.mkdir(parents=True, exist_ok=True)
    sciezka.write_text(json.dumps(dane, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def serializuj_miejsce(pola: dict[str, Any]) -> str:
    """Plik miejsca w układzie repozytorium (jeden wiersz na pole najwyższego poziomu)."""
    return "{\n" + ",\n".join(f"  {json.dumps(k, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False)}" for k, v in pola.items()) + "\n}\n"


def git(katalog: Path, *argumenty: str) -> str:
    wynik = subprocess.run(
        ["git", "-C", str(katalog), "-c", "user.name=Test", "-c", "user.email=test@example.org", "-c", "commit.gpgsign=false", *argumenty],
        capture_output=True, text=True, check=True,
    )
    return wynik.stdout


def zbuduj_repozytorium(katalog: Path, miejsca: dict[str, dict[str, Any]] | None = None, tresc: dict[str, dict[str, str]] | None = None) -> Path:
    """Próbne `danaco-config` z `danaco-code-cli-config` (opcje, profil, miejsca) jako repozytorium git na gałęzi main z jednym zatwierdzeniem."""
    korzen = katalog / "danaco-config"
    repozytorium = korzen / "danaco-code-cli-config"
    zapisz_json(repozytorium / "options" / "modele.json", MODELE)
    zapisz_json(repozytorium / "options" / "narzedzia.json", NARZEDZIA)
    zapisz_json(repozytorium / "options" / "mcp" / "danaco-programy.json", {"type": "stdio", "command": "/usr/bin/python3", "args": ["{danaco_config}/mcp.py"]})
    zapisz_json(repozytorium / "profile" / "asystent-aplikacji" / "profil.json", {"opis": "Rozmowa użytkownika aplikacji z modelem.", "argumenty": ["-p"], "ustawienia": {}})
    (repozytorium / "README.md").write_text("# konfiguracja\n", encoding="utf-8")
    for identyfikator, pola in (miejsca if miejsca is not None else {"diagnostic/asystent": MIEJSCE_ASYSTENT}).items():
        projekt, nazwa = identyfikator.split("/")
        katalog_miejsca = repozytorium / f"danaco-{projekt}" / nazwa
        katalog_miejsca.mkdir(parents=True, exist_ok=True)
        (katalog_miejsca / "profile.json").write_text(serializuj_miejsce(pola), encoding="utf-8")
        for sekcja in ("tozsamosc", "instrukcja", "zasady", "styl", "produkt"):
            tekst_sekcji = (tresc or {}).get(identyfikator, {}).get(sekcja)
            (katalog_miejsca / "tresc").mkdir(exist_ok=True)
            (katalog_miejsca / "tresc" / f"{sekcja}.md").write_text(SZKIELET_SEKCJI.format(nazwa=sekcja.capitalize()) + (f"\n{tekst_sekcji}\n" if tekst_sekcji else ""), encoding="utf-8")
    subprocess.run(["git", "init", "--quiet", "--initial-branch=main", str(korzen)], check=True)
    git(korzen, "add", "-A")
    git(korzen, "commit", "--quiet", "-m", "Stan początkowy")
    return korzen


def program_etapu(etap: str) -> str:
    """Nazwa dowiązania etapu w `bin/` magazynu dla etapu nazwanego w danych dowolną ze znanych nazw."""
    return code_cli_stages.PRZEDROSTEK_PROGRAMU + code_cli_stages.NAZWY_ETAPU[code_cli_stages.kanoniczny(etap)][0]


def zbuduj_magazyn(magazyn: Path, wersja_produkcji: str = "2.1.296") -> None:
    (magazyn / "bin").mkdir(parents=True, exist_ok=True)
    (magazyn / "sterowanie").mkdir(exist_ok=True)
    for etap in ("przedsionek", "produkcja"):
        (magazyn / "bin" / program_etapu(etap)).symlink_to(f"../wersje/{wersja_produkcji}/claude")


def zapisz_mock(sciezka: Path, magazyn: Path, repozytorium: Path) -> Path:
    tresc = MOCK.replace("__ARG_MAGAZYN__", repr(str(magazyn))).replace("__ARG_REPOZYTORIUM__", repr(str(repozytorium)))
    sciezka.write_text(textwrap.dedent(tresc), encoding="utf-8")
    sciezka.chmod(0o755)
    return sciezka


def wywolania(magazyn: Path) -> list[str]:
    plik = magazyn / "wywolania.txt"
    return plik.read_text(encoding="utf-8").splitlines() if plik.exists() else []


def wykonawca_lokalny(argv: list[str], czas_s: float) -> tuple[int, str]:
    """Wykonawca poleceń `Kontekst` do testów: uruchamia polecenie bez `systemd-run` i bez powłoki, ze stdout i stderr w jednym tekście."""
    if argv[:4] == ["sh", "-c", 'exec "$@" 2>&1', "sh"]:
        argv = argv[4:]
    if argv[: len(POLECENIE_POZA_SANDBOX)] == list(POLECENIE_POZA_SANDBOX):
        argv = argv[len(POLECENIE_POZA_SANDBOX):]
    wynik = subprocess.run(argv, capture_output=True, text=True, timeout=czas_s, env={**SRODOWISKO_POLECEN, "HOME": "/nonexistent"}, check=False)
    return wynik.returncode, wynik.stdout + wynik.stderr


def skrot_tekstu(tekst: str) -> str:
    return hashlib.sha256(tekst.encode("utf-8")).hexdigest()


def zloz_stan(magazyn: Path, projekt: str, miejsce: str, pola: dict[str, Any], zmien: dict[str, str] | None = None, polityka: str = "{}\n") -> Path:
    """Konfiguracja złożona miejsca w magazynie (jak po `zloz`); `zmien` nadpisuje treść wybranych plików już po policzeniu skrótów odcisku."""
    katalog = magazyn / "profiles" / projekt / miejsce
    identyfikator = f"{projekt}/{miejsce}"
    program = str(magazyn / "bin" / program_etapu(pola['wersja']))
    ustawienia = str(katalog / "ustawienia.json")
    argumenty = ["-p", "--output-format", "stream-json", "--model", pola["model"]]
    if pola.get("wysilek"):
        argumenty += ["--effort", pola["wysilek"]]
    argumenty += ["--setting-sources", "", "--settings", ustawienia, "--tools", ",".join(pola["narzedzia"]), "--permission-mode", pola["uprawnienia"]["tryb"]]
    if pola.get("tresc", {}).get("zrodlo", "repozytorium") == "repozytorium":
        argumenty += ["--system-prompt-file", str(katalog / "instructions.txt")]
    if pola["mcp"]:
        argumenty += ["--mcp-config", str(katalog / "mcp.json")]
    argumenty.append("--strict-mcp-config")
    zmienne = {"DANACO_PROFILE": identyfikator, "CLAUDE_CODE_PROJECT_DIR_NAME": f"{projekt}-{miejsce}", "CLAUDE_CONFIG_DIR": "<katalog konfiguracji miejsca>",
               "CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS": "10"}
    pliki = {
        "ustawienia.json": "{}\n", "mcp.json": "{}\n", "zmienne.txt": "x=1\n", "jednostka.conf": f"User={pola['konto']}\n", "przydzial.json": "{}\n",
        "polityka/managed-settings.json": polityka, "instructions.txt": "Instrukcja.\n",
        "polecenie.json": json.dumps({"miejsce": identyfikator, "program": program, "argumenty": argumenty, "zmienne": zmienne}, ensure_ascii=False) + "\n",
    }
    for nazwa, tresc in pliki.items():
        plik = katalog / nazwa
        plik.parent.mkdir(parents=True, exist_ok=True)
        plik.write_text(tresc, encoding="utf-8")
    zapisz_json(katalog / "odcisk.json", {
        "miejsce": identyfikator, "rewizja": "", "wersja_claude": "2.1.296", "elementy": {"model": f"własny: {pola['model']}", "tryb uprawnień": f"własny: {pola['uprawnienia']['tryb']}"},
        "do_uzupelnienia": [], "pliki": {n: skrot_tekstu(t) for n, t in sorted(pliki.items())},
    })
    for nazwa, tresc in (zmien or {}).items():
        (katalog / nazwa).write_text(tresc, encoding="utf-8")
    return katalog


def uruchomienie_z_polecenia(
    katalog_zlozony: Path, magazyn: Path, serwer: str = "danaco-nexus", start: float = 1_800_000_000.0, pid: int = 5000, **nadpisania: Any,
) -> dict[str, Any]:
    """Rekord uruchomienia (jak z `config_rozpoznanie.rozpoznaj`) dokładnie według wiersza polecenia konfiguracji złożonej; `nadpisania` zmieniają dane procesu
    (`argv`, `zmienne`, `exe`, `konto`, `cgroup`, `uwierzytelnienie`, `managed_settings_digest`, `przodek_claude`)."""
    polecenie = json.loads((katalog_zlozony / "polecenie.json").read_text(encoding="utf-8"))
    zmienne = {k: v for k, v in polecenie["zmienne"].items() if not v.startswith("<")}
    zmienne["CLAUDE_CONFIG_DIR"] = "/dane/konfiguracja-miejsca"
    dane = config_recognition.DaneProcesu(
        pid=pid, ppid=1, start=str(pid * 10), start_s=start, uid=1001, konto="admin", exe=str(magazyn / "wersje" / "2.1.296" / "claude"),
        argv=[polecenie["program"], *polecenie["argumenty"]], cwd="/srv/projekt", cgroup="/system.slice/danaco-diagnostic.service", zmienne=zmienne,
        uwierzytelnienie="token-oauth",
        managed_settings_digest=json.loads((katalog_zlozony / "odcisk.json").read_text(encoding="utf-8"))["pliki"].get("polityka/managed-settings.json"),
    )
    for nazwa, wartosc in nadpisania.items():
        setattr(dane, nazwa, wartosc)
    rekord = config_recognition.rozpoznaj(dane, serwer, str(magazyn), ("danaco-tester.", "danaco-proba-miejsca."), "/dane/asystent", "boot-test")
    assert rekord is not None
    return rekord
