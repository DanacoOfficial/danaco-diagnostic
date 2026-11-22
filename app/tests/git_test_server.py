# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Serwer próbny strony „Git” dla testów przeglądarkowych: prawdziwy kod odczytów i akcji (`git_api`, `git_actions`) na tymczasowych repozytoriach dwóch „serwerów”.

Serwer HTTP w osobnym wątku odpowiada na trzy trasy, które przeglądarkowy serwer próbny API (`browser/stub-git.cjs`) przekazuje dalej:
`POST /odczyt` (jak `/api/zarzadzanie/odczyt`), `POST /przygotuj` i `POST /wykonaj` (jak `/api/akcje/przygotuj` i `/api/akcje/wykonaj`, z tokenem i hasłem).
Zmiany są prawdziwe (commit, scalenie, push do lokalnego repozytorium gołego), więc scenariusz może sprawdzić skutek poleceniem `/_git`.
Żadne prawdziwe repozytorium i żadna sieć nie są używane.
"""

from __future__ import annotations

import json
import secrets
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from danaco_diagnostic import actions, git_actions, management_reads
from danaco_diagnostic.context import Kontekst
from danaco_diagnostic.authentication import BladAkcji

from .git_helpers import ENV, git, konto_biezace, zapisz, zatwierdz
from .base import HASLO_PROBNE, ustawienia_probne

SERWERY = ("danaco-server", "danaco-nexus")
SERWER_PANELU = "danaco-server"


class KontekstProbny:
    zrodlo_zadania = "10.77.0.10"


def _bare(katalog: Path) -> None:
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(katalog)], check=True, env=ENV)


def _klon(zdalne: Path, cel: Path) -> None:
    cel.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "clone", "-q", str(zdalne), str(cel)], check=True, env=ENV, capture_output=True)
    git(cel, "checkout", "-q", "-B", "main")


def _projekt(korzen: Path, nazwa: str, pliki: dict[str, str]) -> Path:
    zdalne = korzen / "zdalne" / f"{nazwa}.git"
    _bare(zdalne)
    klon = korzen / "projekty" / nazwa / "repository"
    _klon(zdalne, klon)
    zatwierdz(klon, "Pierwsza wersja projektu", **pliki)
    zatwierdz(klon, "Dodaj narzędzia pomocnicze", **{"app__util.py": "def dodaj(a, b):\n    return a + b\n\n\ndef odejmij(a, b):\n    return a - b\n"})
    zatwierdz(klon, "Dopisz przewodnik", **{"docs__guide.md": "# Przewodnik\n\nOpis użycia programu.\n"})
    git(klon, "push", "-q", "origin", "main")
    git(klon, "fetch", "-q", "origin")
    return klon


def _robocze(korzen: Path, nazwa: str, pliki: dict[str, str]) -> Path:
    zdalne = korzen / "zdalne" / f"{nazwa}.git"
    _bare(zdalne)
    klon = korzen / "konta" / "danaco-nexus-agent" / "tmp" / f"{nazwa}-repo" / "r"
    _klon(zdalne, klon)
    zatwierdz(klon, "Początek", **pliki)
    git(klon, "push", "-q", "origin", "main")
    git(klon, "fetch", "-q", "origin")
    return klon


MAIN_PY = "import sys\n\n\ndef main(argv):\n    print('start')\n    return 0\n\n\nif __name__ == '__main__':\n    sys.exit(main(sys.argv))\n"


def zbuduj(korzen: Path) -> dict[str, dict[str, str]]:
    """Repozytoria obu serwerów; zwraca ścieżki klonów po identyfikatorach (do sprawdzeń skutków)."""
    sciezki: dict[str, dict[str, str]] = {s: {} for s in SERWERY}
    for serwer in SERWERY:
        (korzen / serwer).mkdir(parents=True, exist_ok=True)
    # danaco-server: projekt z niezatwierdzonymi zmianami i dwiema gałęziami, klon roboczy agenta z trzema commitami przed main.
    projekt = _projekt(korzen / "danaco-server", "demo-app", {"README.md": "# Demo\n", "app__main.py": MAIN_PY})
    git(projekt, "checkout", "-q", "-b", "feature/panel", "origin/main")
    zatwierdz(projekt, "Dodaj panel", **{"app__panel.py": "def panel():\n    return 'panel'\n"})
    zatwierdz(projekt, "Popraw panel", **{"app__panel.py": "def panel():\n    return 'panel v2'\n"})
    git(projekt, "checkout", "-q", "-b", "agent/porzadki", "origin/main")
    zatwierdz(projekt, "Posprzątaj README", **{"README.md": "# Demo\n\nPorządki.\n"})
    git(projekt, "push", "-q", "origin", "agent/porzadki")
    git(projekt, "checkout", "-q", "main")
    zapisz(projekt, "app/main.py", MAIN_PY.replace("print('start')", "print('start')\n    print('koniec')"))
    zapisz(projekt, "app/nowy.py", "VALUE = 1\n")
    (projekt / "docs" / "guide.md").unlink()
    sciezki["danaco-server"]["projekt-demo-app"] = str(projekt)
    robocze = _robocze(korzen / "danaco-server", "git", {"README.md": "# Git\n", "app__git.py": "def git():\n    return 1\n"})
    git(robocze, "checkout", "-q", "-b", "feature/git")
    zatwierdz(robocze, "Dodaj odczyty", **{"app__reads.py": "def read():\n    return []\n"})
    zatwierdz(robocze, "Dodaj widok", **{"app__view.py": "def view():\n    return 'widok'\n"})
    zatwierdz(robocze, "Dodaj testy", **{"app__test_git.py": "def test_git():\n    assert True\n"})
    git(robocze, "checkout", "-q", "main")
    zapisz(robocze, "notatki.txt", "Notatki agenta\n")
    sciezki["danaco-server"]["robocze-git"] = str(robocze)
    # danaco-nexus: klon roboczy z jednym commitem i zmianami oraz czysty projekt.
    nx = _robocze(korzen / "danaco-nexus", "nexus", {"README.md": "# Nexus\n", "app__nx.py": "x = 1\n"})
    git(nx, "checkout", "-q", "-b", "feature/nexus")
    zatwierdz(nx, "Zmień nx", **{"app__nx.py": "x = 2\ny = 3\n"})
    zapisz(nx, "app/nx.py", "x = 2\ny = 4\n")
    sciezki["danaco-nexus"]["robocze-nexus"] = str(nx)
    czysty = _projekt(korzen / "danaco-nexus", "czysty", {"README.md": "# Czysty\n"})
    sciezki["danaco-nexus"]["projekt-czysty"] = str(czysty)
    return sciezki


def ustawienia_serwerow(korzen: Path) -> dict[str, Any]:
    wynik = {}
    for serwer in SERWERY:
        baza = korzen / serwer
        git_cfg = {"projects_root": str(baza / "projekty"), "work_roots": [str(baza / "konta" / "danaco-nexus-agent" / "tmp")], "owner": konto_biezace(),
                   "ssh_key_dir": str(korzen / "klucze")}
        wynik[serwer] = ustawienia_probne(korzen / "ustawienia" / serwer, serwer=serwer, serwer_akcji=SERWER_PANELU, git_repositories=git_cfg)
    return wynik


class SerwerGit(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, korzen: Path) -> None:
        self.sciezki = zbuduj(korzen)
        self.ustawienia = ustawienia_serwerow(korzen)
        self.tokeny: dict[str, tuple[str, str, dict[str, Any]]] = {}
        self.blokada = threading.Lock()
        self.wywolania: list[dict[str, Any]] = []
        super().__init__(("127.0.0.1", 0), _Obsluga)

    @property
    def adres(self) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}"

    # --- trasy ---------------------------------------------------------------------------------------------------------

    def odczyt(self, tresc: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        serwer, nazwa = tresc.get("serwer"), tresc.get("odczyt")
        if serwer not in self.ustawienia or nazwa not in management_reads.ODCZYTY:
            return 400, {"ok": False, "kod": "zle-zadanie", "komunikat": "Nieznany odczyt."}
        self.wywolania.append({"typ": "odczyt", "serwer": serwer, "odczyt": nazwa})
        try:
            return 200, {"ok": True, **management_reads.odczytaj(Kontekst(self.ustawienia[serwer]), nazwa, tresc.get("parametry"))}
        except BladAkcji as blad:
            return 409, {"ok": False, "kod": blad.kod, "komunikat": blad.komunikat}

    def przygotuj(self, tresc: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        serwer, akcja = tresc.get("serwer"), tresc.get("akcja")
        if serwer not in self.ustawienia or akcja not in git_actions.AKCJE:
            return 400, {"ok": False, "kod": "akcja-nieznana", "komunikat": "Nieznana akcja."}
        try:
            cel = git_actions.waliduj_cel(akcja, tresc.get("cel"))
            opis = actions._opis_przygotowania(*git_actions.przygotuj(KontekstProbny(), self.ustawienia[serwer], akcja, cel))
        except BladAkcji as blad:
            return 409, {"ok": False, "kod": blad.kod, "komunikat": blad.komunikat}
        token = "git-token-" + secrets.token_hex(6)
        self.tokeny[token] = (serwer, akcja, cel)
        self.wywolania.append({"typ": "przygotuj", "serwer": serwer, "akcja": akcja})
        return 200, {"ok": True, "token": token, **opis, "wygasa_s": 120}

    def wykonaj(self, tresc: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        wpis = self.tokeny.pop(tresc.get("token"), None)
        if wpis is None:
            return 409, {"ok": False, "kod": "token-niewazny", "komunikat": "Czas na potwierdzenie minął albo to potwierdzenie zostało już użyte."}
        serwer, akcja, cel = wpis
        u = self.ustawienia[serwer]
        if serwer == SERWER_PANELU and git_actions.wymaga_hasla(u, akcja, cel) and tresc.get("haslo") != HASLO_PROBNE:
            return 403, {"ok": False, "kod": "zle-haslo", "komunikat": "Hasło jest nieprawidłowe."}
        self.wywolania.append({"typ": "wykonaj", "serwer": serwer, "akcja": akcja, "haslo": bool(tresc.get("haslo"))})
        try:
            with self.blokada:
                return 200, {"ok": True, **git_actions.wykonaj(KontekstProbny(), u, akcja, cel)}
        except BladAkcji as blad:
            return 409, {"ok": False, "kod": blad.kod, "komunikat": blad.komunikat}

    def git(self, tresc: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        """Odczyt stanu repozytorium do sprawdzeń skutków: tylko polecenia tylko do odczytu."""
        argumenty = tresc.get("args") or []
        if not argumenty or argumenty[0] not in ("log", "rev-parse", "status", "show", "ls-remote", "for-each-ref", "diff"):
            return 400, {"ok": False}
        katalog = Path(self.sciezki[tresc["serwer"]][tresc["repo"]]) if tresc.get("repo") else Path(tresc["katalog"])
        return 200, {"ok": True, "wyjscie": git(katalog, *argumenty)}

    def wywolania_licznik(self) -> list[dict[str, Any]]:
        return list(self.wywolania)


class _Obsluga(BaseHTTPRequestHandler):
    server: SerwerGit

    def log_message(self, *_: Any) -> None:
        return

    def _odpowiedz(self, kod: int, tresc: dict[str, Any]) -> None:
        dane = json.dumps(tresc, ensure_ascii=False).encode("utf-8")
        self.send_response(kod)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(dane)))
        self.end_headers()
        self.wfile.write(dane)

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/_wywolania":
            self._odpowiedz(200, {"wywolania": self.server.wywolania_licznik()})
        elif self.path == "/_sciezki":
            self._odpowiedz(200, self.server.sciezki)
        else:
            self._odpowiedz(404, {"ok": False})

    def do_POST(self) -> None:  # noqa: N802
        dlugosc = int(self.headers.get("Content-Length") or 0)
        try:
            tresc = json.loads(self.rfile.read(dlugosc) or b"{}")
        except ValueError:
            self._odpowiedz(400, {"ok": False, "kod": "zle-zadanie", "komunikat": "Niepoprawny JSON."})
            return
        trasy = {"/odczyt": self.server.odczyt, "/przygotuj": self.server.przygotuj, "/wykonaj": self.server.wykonaj, "/_git": self.server.git}
        obsluga = trasy.get(self.path)
        if obsluga is None:
            self._odpowiedz(404, {"ok": False})
            return
        try:
            kod, odpowiedz = obsluga(tresc)
        except Exception as blad:  # noqa: BLE001 — błąd serwera próbnego ma być widoczny w scenariuszu, nie zawieszać żądania
            kod, odpowiedz = 500, {"ok": False, "kod": "blad-serwera-probnego", "komunikat": f"{type(blad).__name__}: {blad}"}
        self._odpowiedz(kod, odpowiedz)
