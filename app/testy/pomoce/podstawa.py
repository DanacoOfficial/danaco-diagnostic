"""Wspólne pomoce testów: ustawienia próbne, fałszywe drzewo /proc, fałszywy zegar i moduł hasła w katalogu tymczasowym."""

import hashlib
import json
import os
import secrets
import shlex
import tempfile
import time
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from danaco_diagnostic.kontekst import Kontekst
from danaco_diagnostic.ustawienia import Ustawienia, z_slownika

from . import konta_systemowe, srodowisko

HASLO_PROBNE = "probne-haslo-123"
PRZESTRZEN_HOSTA = "pid:[4026531836]"


def model_dostepow_probny(**terminal: Any) -> Any:
    """Model dostępów z wartości startowych programu (`diagnostic-config/dostepy.json`) ze zmienionymi polami terminala."""
    from danaco_diagnostic import dostepy, dostepy_akcje

    dane = json.loads(dostepy_akcje._tekst_startowy())
    dane["terminal"].update(terminal)
    return dostepy.z_danych(dane)


def ustawienia_probne(katalog: Path, **nadpisania: Any) -> Ustawienia:
    dane: dict[str, Any] = {
        "serwer": "danaco-nexus",
        "wyjscie": str(katalog / "wyjscie"),
        "port": 18999,
        "nasluch": ["127.0.0.1"],
        "serwer_akcji": "danaco-nexus",
        "adresy_strony": ["http://127.0.0.1:18999"],
        "sasiedzi": [],
        "haslo_modul": None,
        "srodowiska_kod": None,
        "kosz": str(katalog / "kosz"),
        "sesje": str(katalog / "sesje"),
        "konfiguracje_claude": [],
        "klucz_serwerow": str(katalog / "klucz"),
        "katalog_stanu": str(katalog / "stan"),
        "profil": str(katalog / "wlasciciel.json"),
        "siec": {"monitoring_json": None},
        # Testy nie dotykają prawdziwej konfiguracji Code CLI ani procesów: przechwytywanie wyłączone, ścieżki w katalogu testu.
        "danaco_config": {
            "korzen": str(katalog / "danaco-config"), "magazyn": str(katalog / "code-cli"), "program": str(katalog / "danaco-code-cli"),
            "katalogi_kodu": [str(katalog / "projekty")], "przechwytywanie": False,
        },
    }
    dane.update(nadpisania)
    asystent = dane.get("asystent")
    if isinstance(asystent, dict) and asystent.get("wlaczony") and "uzytkownik" not in asystent:
        # Konto asystenta nie ma wartości domyślnej w programie (ustawia je ekran Dostępy); testy podają konto próbne jawnie.
        dane["asystent"] = {**asystent, "uzytkownik": konta_systemowe.KONTO_ASYSTENTA}
    return z_slownika(dane)


def polecenie_miejsca_probne(katalog_miejsca: Path, program: Path, konto: str = konta_systemowe.KONTO_ASYSTENTA, cleanup_dni: int = 30) -> dict[str, Any]:
    """Wynik `danaco-code-cli polecenie diagnostic/asystent` w kształcie konfiguracji złożonej profilu `asystent-aplikacji` (z plikiem ustawień miejsca)."""
    katalog_miejsca.mkdir(parents=True, exist_ok=True)
    (katalog_miejsca / "ustawienia.json").write_text(json.dumps({"permissions": {"defaultMode": "bypassPermissions"}, "autoMemoryEnabled": False,
                                                                 "cleanupPeriodDays": cleanup_dni, "model": "claude-opus-5-5"}), encoding="utf-8")
    return {
        "miejsce": "diagnostic/asystent",
        "program": str(program),
        "argumenty": ["-p", "--output-format", "stream-json", "--verbose", "--include-partial-messages", "--permission-prompts", "none", "--disable-slash-commands",
                      "--system-prompt-snapshot", "off", "--model", "claude-opus-5-5", "--effort", "medium", "--setting-sources", "",
                      "--settings", str(katalog_miejsca / "ustawienia.json"), "--tools", "Read,Edit,Write,Glob,Grep,Bash,WebSearch,ToolSearch",
                      "--permission-mode", "bypassPermissions", "--max-turns", "40", "--mcp-config", str(katalog_miejsca / "mcp.json"), "--strict-mcp-config"],
        "zmienne": {"DISABLE_AUTOUPDATER": "1", "MCP_TIMEOUT": "60000", "DANACO_PROFILE": "diagnostic/asystent", "CLAUDE_CODE_PROJECT_DIR_NAME": "diagnostic-asystent",
                    "CLAUDE_CONFIG_DIR": "<katalog konfiguracji miejsca>"},
        "jednostka": [f"User={konto}", f"BindReadOnlyPaths={katalog_miejsca / 'polityka'}:/etc/claude-code", "RuntimeMaxSec=930"],
    }


def zapisz_mock_code_cli(katalog: Path, polecenie: dict[str, Any] | None = None, kod: int = 0, blad: str = "") -> Path:
    """Mock polecenia `danaco-code-cli`: wypisuje zapisany wynik `polecenie` (albo komunikat na stderr z kodem wyjścia) i dopisuje argumenty
    każdego wywołania do `wywolania.txt`. Kolejne wywołanie tej funkcji z tym samym katalogiem zmienia odpowiedź mocka."""
    katalog.mkdir(parents=True, exist_ok=True)
    (katalog / "wynik.json").write_text(json.dumps(polecenie, ensure_ascii=False) if polecenie is not None else "", encoding="utf-8")
    (katalog / "blad.txt").write_text(blad, encoding="utf-8")
    skrypt = katalog / "danaco-code-cli"
    k = shlex.quote(str(katalog))
    skrypt.write_text(f'#!/bin/sh\nprintf "%s\\n" "$*" >> {k}/wywolania.txt\ncat {k}/blad.txt >&2\n[ {int(kod)} -eq 0 ] && cat {k}/wynik.json\nexit {int(kod)}\n', encoding="utf-8")
    skrypt.chmod(0o755)
    return skrypt


def wznowienie(parametry: dict[str, Any]) -> bool:
    """Czy proces asystenta wznawia sesję Code CLI (`--resume` w argumentach złożonych przez usługę)."""
    return "--resume" in parametry["argumenty"]


def sesja_cli(parametry: dict[str, Any]) -> str:
    argumenty = parametry["argumenty"]
    return argumenty[argumenty.index("--resume" if "--resume" in argumenty else "--session-id") + 1]


def zapisz_modul_hasla(katalog: Path, haslo: str | None = HASLO_PROBNE) -> Path:
    """Moduł z funkcjami `wczytaj` i `zgodne` jak w haslo.py, czytający skrót z katalogu testu (scrypt z małym kosztem)."""
    skrot = katalog / "skrot"
    if haslo is not None:
        sol = secrets.token_bytes(16)
        wynik = hashlib.scrypt(haslo.encode(), salt=sol, n=16, r=8, p=1, maxmem=64 * 1024 * 1024, dklen=32)
        skrot.write_text(json.dumps({"n": 16, "r": 8, "p": 1, "sol": sol.hex(), "skrot": wynik.hex()}), encoding="utf-8")
    sciezka = katalog / "haslo_probne.py"
    sciezka.write_text(
        f'''import hashlib, hmac, json

PLIK_SKROTU = {str(skrot)!r}


def wczytaj():
    try:
        with open(PLIK_SKROTU, encoding="utf-8") as plik:
            return json.load(plik)
    except FileNotFoundError:
        return None


def zgodne(haslo, zapis):
    wynik = hashlib.scrypt(haslo.encode(), salt=bytes.fromhex(zapis["sol"]), n=zapis["n"], r=zapis["r"], p=zapis["p"], maxmem=64 * 1024 * 1024, dklen=32)
    return hmac.compare_digest(wynik, bytes.fromhex(zapis["skrot"]))


MIN_DLUGOSC = 8
ROZESLANO = []


def zapisz(haslo, tylko_nowe):
    import os
    sol = os.urandom(16)
    wynik = hashlib.scrypt(haslo.encode(), salt=sol, n=16, r=8, p=1, maxmem=64 * 1024 * 1024, dklen=32)
    with open(PLIK_SKROTU, "w", encoding="utf-8") as plik:
        json.dump({{"n": 16, "r": 8, "p": 1, "sol": sol.hex(), "skrot": wynik.hex()}}, plik)
    return True


def rozeslij():
    ROZESLANO.append(1)
    return []
''',
        encoding="utf-8",
    )
    return sciezka


def zapisz_klucz(katalog: Path) -> Path:
    sciezka = katalog / "klucz"
    sciezka.write_text(secrets.token_hex(32) + "\n", encoding="utf-8")
    sciezka.chmod(0o600)
    return sciezka


class FalszywyZegar:
    def __init__(self, start: float = 1000.0) -> None:
        self.teraz = start

    def __call__(self) -> float:
        return self.teraz

    def przesun(self, sekundy: float) -> None:
        self.teraz += sekundy


class FalszywyProc:
    """Drzewo /proc w katalogu tymczasowym: wystarcza do testów odczytu procesów, pamięci, procesora i dysków."""

    def __init__(self, katalog: Path, czas_rozruchu: int | None = None) -> None:
        self.korzen = katalog / "proc"
        self.korzen.mkdir(parents=True, exist_ok=True)
        self.czas_rozruchu = czas_rozruchu if czas_rozruchu is not None else int(time.time()) - 1_000_000
        (self.korzen / "stat").write_text(f"cpu  100 0 100 800 0 0 0 0 0 0\ncpu0 50 0 50 400 0 0 0 0 0 0\ncpu1 50 0 50 400 0 0 0 0 0 0\nbtime {self.czas_rozruchu}\n", encoding="utf-8")
        self.dodaj(1, "systemd", ppid=0, argv=["/sbin/init"], cgroup="/init.scope", cwd="/", start=10)

    def dodaj(
        self, pid: int, comm: str = "program", stan: str = "S", ppid: int = 1, uid: int = 1000, argv: list[str] | None = None,
        cgroup: str = "/user.slice/user-1000.slice/session-1.scope", cwd: str | None = "/home/x", start: int = 1000,
        ticki: int = 0, flagi: int = 0, watki: int = 1, pss_kb: int = 0, swap_kb: int = 0,
        srodowisko: dict[str, str] | None = None, ns_pid: int | None = None, przestrzen: str = PRZESTRZEN_HOSTA,
    ) -> Path:
        katalog = self.korzen / str(pid)
        katalog.mkdir(parents=True, exist_ok=True)
        pola = [stan, str(ppid), str(pid), str(pid), "0", "-1", str(flagi), "0", "0", "0", "0", str(ticki), "0", "0", "0", "20", "0", str(watki), "0", str(start), "0", "0"]
        (katalog / "stat").write_text(f"{pid} ({comm}) {' '.join(pola)}\n", encoding="utf-8")
        status = f"Name:\t{comm}\nUid:\t{uid}\t{uid}\t{uid}\t{uid}\n"
        if ns_pid is not None:
            status += f"NSpid:\t{pid}\t{ns_pid}\n"
        (katalog / "status").write_text(status, encoding="utf-8")
        (katalog / "cmdline").write_bytes(b"".join(a.encode() + b"\0" for a in (argv or [])))
        (katalog / "cgroup").write_text(f"0::{cgroup}\n", encoding="utf-8")
        (katalog / "environ").write_bytes(b"".join(f"{k}={v}".encode() + b"\0" for k, v in (srodowisko or {}).items()))
        (katalog / "smaps_rollup").write_text(f"Rss: {pss_kb} kB\nPss: {pss_kb} kB\nSwap: {swap_kb} kB\nSwapPss: {swap_kb} kB\n", encoding="utf-8")
        for nazwa in ("cwd",):
            sciezka = katalog / nazwa
            if sciezka.is_symlink() or sciezka.exists():
                sciezka.unlink()
            if cwd is not None:
                os.symlink(cwd, sciezka)
        (katalog / "ns").mkdir(exist_ok=True)
        ns = katalog / "ns" / "pid"
        if ns.is_symlink():
            ns.unlink()
        os.symlink(przestrzen, ns)
        return katalog

    def usun(self, pid: int) -> None:
        import shutil
        shutil.rmtree(self.korzen / str(pid))

    def zapisz(self, nazwa: str, tresc: str) -> None:
        (self.korzen / nazwa).write_text(tresc, encoding="utf-8")


class PrzypadekZKatalogiem(unittest.TestCase):
    """Przypadek testowy z katalogiem tymczasowym usuwanym po teście."""

    def setUp(self) -> None:
        # Rejestrowane jako pierwsze, więc wykonywane jako ostatnie: łatka włączona przez `start()` bez `addCleanup(stop)` przeżyłaby test
        # i zmieniała wynik następnych (A10-08), więc taki test kończy się błędem, a łatka jest zatrzymywana.
        self.addCleanup(self._sprawdz_nieszczelne_latki, srodowisko.aktywne_latki())
        self._katalog = tempfile.TemporaryDirectory(prefix="diag-test-", dir=os.environ.get("TMPDIR") or None)
        self.addCleanup(self._katalog.cleanup)
        self.katalog = Path(self._katalog.name)
        # Katalog tymczasowy konta ma domyślne ACL (np. konto usługi), które katalog testu by dziedziczył; testy uprawnień
        # zakładają czysty katalog bez ACL, więc dziedziczone wpisy są zdejmowane.
        for atrybut in ("system.posix_acl_default", "system.posix_acl_access"):
            try:
                os.removexattr(self.katalog, atrybut)
            except OSError:
                pass
        os.chmod(self.katalog, 0o700)
        # Konta Danaco z ustawień i danych próbnych (właściciel, asystent panelu, agent) nie istnieją na maszynie testów: ich wpisy są udawane
        # (UID/GID procesu, katalogi domowe w osobnym katalogu tymczasowym, żeby nie zaśmiecać katalogu testu).
        domy = tempfile.TemporaryDirectory(prefix="diag-domy-", dir=os.environ.get("TMPDIR") or None)
        self.addCleanup(domy.cleanup)
        self.domy_kont = Path(domy.name)
        self.addCleanup(konta_systemowe.udawaj_brakujace_konta(korzen_domow=self.domy_kont).close)
        # Testy nie mają prawa zapisu w korzeniach prawdziwych montowań, więc prywatny katalog roboczy kopii zakłada się w katalogu testu.
        zalozenie = mock.patch("danaco_diagnostic.kosz_wpisy._korzen_systemu_plikow",
                               side_effect=lambda rzeczywisty, _urzadzenie: str(self.katalog) if rzeczywisty.startswith(str(self.katalog)) else None)
        zalozenie.start()
        self.addCleanup(zalozenie.stop)

    def _sprawdz_nieszczelne_latki(self, przed: list[Any]) -> None:
        zostawione = srodowisko.zatrzymaj_nowe_latki(przed)
        if zostawione:
            raise AssertionError("Test zostawił aktywne łatki (dodaj `self.addCleanup(latka.stop)`): " + ", ".join(zostawione))

    def kontekst(self, ustawienia: Ustawienia | None = None, proc: FalszywyProc | None = None, poprzednia: dict | None = None, **pola: Any) -> Kontekst:
        wybrane = ustawienia or ustawienia_probne(self.katalog)
        if proc is not None:
            pola["proc"] = proc.korzen
        return Kontekst(wybrane, poprzednia if poprzednia is not None else {}, **pola)
