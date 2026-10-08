"""Dyski na żądanie: montowania systemów plików i pomiar największych katalogów (`du`) w tle.

Pomiar katalogu bywa długi, więc działa jako osobna jednostka systemd z niskim priorytetem i limitem czasu, a wynik
zapisuje do pliku w /run. Dzięki temu zostaje także wtedy, gdy zapytanie o niego idzie do drugiego serwera przez SSH.
"""

import contextlib
import fcntl
import json
import os
import re
import secrets
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from .kontekst import BladZrodla, Kontekst, iso
from .uwierzytelnianie import BladAkcji

KATALOG_POMIAROW = "run/danaco-diagnostic/du"
LIMIT_POMIARU_S = 90
POPRAWKA_JEDNOSTKI_S = 15
MAKS_WIEK_PLIKU_POMIARU_S = 3600
INTERWAL_SPRZATANIA_S = 600.0
PLIK_ZAMKA = ".zamek"
MAKS_WPISOW_WYNIKU = 40
MAKS_MONTOWAN = 200
MAKS_DLUGOSC_SCIEZKI = 400
LIMIT_POLECENIA_S = 15.0
WZOR_IDENTYFIKATORA = re.compile(r"^[0-9a-f]{12}$")
KONIEC = "#koniec "
SYSTEMY_WIRTUALNE = frozenset({
    "proc", "sysfs", "cgroup", "cgroup2", "devtmpfs", "devpts", "securityfs", "debugfs", "tracefs", "configfs", "fusectl", "pstore", "bpf",
    "mqueue", "hugetlbfs", "autofs", "binfmt_misc", "efivarfs", "nsfs", "rpc_pipefs", "selinuxfs", "fuse.gvfsd-fuse",
})
PREFIKSY_POMIJANE = ("/var/lib/docker/", "/run/docker/", "/run/netns/", "/run/user/", "/run/credentials/", "/snap/")


def _liczba(wartosc: Any) -> int | None:
    return wartosc if isinstance(wartosc, int) and not isinstance(wartosc, bool) else None


def _splaszcz(wezly: list[dict[str, Any]]) -> list[dict[str, Any]]:
    wynik: list[dict[str, Any]] = []
    for wezel in wezly:
        wynik.append(wezel)
        wynik += _splaszcz(wezel.get("children") or [])
    return wynik


def odczytaj_montowania(k: Kontekst, _: dict[str, Any] | None = None) -> dict[str, Any]:
    try:
        kod, tekst = k.uruchom(["findmnt", "-J", "-b", "-o", "TARGET,SOURCE,FSTYPE,OPTIONS,SIZE,USED,AVAIL,USE%"], LIMIT_POLECENIA_S)
        dane = json.loads(tekst) if kod == 0 else None
    except BladZrodla as blad:
        raise BladAkcji("blad-wykonania", str(blad)) from blad
    except ValueError:
        dane = None
    if not isinstance(dane, dict):
        raise BladAkcji("blad-wykonania", "Nie udało się odczytać listy montowań (findmnt).")
    montowania, pominiete = [], 0
    for wezel in _splaszcz(dane.get("filesystems") or []):
        cel, typ = str(wezel.get("target", "")), str(wezel.get("fstype", ""))
        if cel.startswith(PREFIKSY_POMIJANE):
            pominiete += 1
            continue
        opcje = str(wezel.get("options", ""))
        rozmiar = _liczba(wezel.get("size"))
        uzyte = _liczba(wezel.get("used"))
        montowania.append({
            "cel": cel, "zrodlo": str(wezel.get("source", "")), "typ": typ, "opcje": opcje, "tylko_odczyt": "ro" in opcje.split(","),
            "wirtualny": typ in SYSTEMY_WIRTUALNE, "rozmiar_b": rozmiar, "uzyte_b": uzyte, "wolne_b": _liczba(wezel.get("avail")),
            "uzycie_proc": round(100 * uzyte / rozmiar, 1) if rozmiar and uzyte is not None else None,
        })
    return {"montowania": montowania[:MAKS_MONTOWAN], "pominiete": pominiete, "pobrano": iso(k.teraz_unix())}


def _katalog(k: Kontekst) -> Path:
    return k.korzen / KATALOG_POMIAROW


def _sprzatnij(katalog: Path, teraz: float) -> None:
    for wzorzec in ("*.txt", "*.meta"):
        for plik in katalog.glob(wzorzec):
            try:
                if teraz - plik.stat().st_mtime > MAKS_WIEK_PLIKU_POMIARU_S:
                    plik.unlink()
            except OSError:
                continue


def _pomiar_trwa(katalog: Path, identyfikator: str, start: float, teraz: float) -> bool:
    try:
        wynik = (katalog / f"{identyfikator}.txt").read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        wynik = ""
    except OSError:
        return False
    return KONIEC not in wynik and teraz - start < LIMIT_POMIARU_S + POPRAWKA_JEDNOSTKI_S


def _odczytaj_opis(katalog: Path, identyfikator: str) -> dict[str, Any]:
    return json.loads((katalog / f"{identyfikator}.meta").read_text(encoding="utf-8"))


def _trwa_inny_pomiar(katalog: Path, teraz: float) -> bool:
    for meta in katalog.glob("*.meta"):
        try:
            if _pomiar_trwa(katalog, meta.stem, float(_odczytaj_opis(katalog, meta.stem).get("start", 0)), teraz):
                return True
        except (OSError, ValueError):
            continue
    return False


def _sciezka(k: Kontekst, wartosc: Any) -> str:
    if not isinstance(wartosc, str) or not wartosc.startswith("/") or len(wartosc) > MAKS_DLUGOSC_SCIEZKI or not wartosc.isprintable():
        raise BladAkcji("sciezka-niepoprawna", "Ścieżka katalogu jest niepoprawna.")
    znormalizowana = os.path.normpath(wartosc)
    if znormalizowana.startswith("//"):
        znormalizowana = "/" + znormalizowana.lstrip("/")
    if not (k.korzen / znormalizowana.lstrip("/")).is_dir():
        raise BladAkcji("nie-katalog", "Tej ścieżki nie ma na serwerze albo nie jest katalogiem.")
    return znormalizowana


def sprzatnij_okresowo(k: Kontekst) -> None:
    """Usuwa stare wyniki pomiarów przy pierwszej próbce stanu po starcie usługi, a potem co kilka minut."""
    ostatnio = k.poprzednia.get("pomiary_sprzatnieto")
    if ostatnio is not None and time.monotonic() - ostatnio < INTERWAL_SPRZATANIA_S:
        return
    k.poprzednia["pomiary_sprzatnieto"] = time.monotonic()
    _sprzatnij(_katalog(k), time.time())


@contextlib.contextmanager
def _zamek_pomiaru(katalog: Path) -> Iterator[None]:
    """Dwa jednoczesne starty pomiaru nie mogą oba uznać, że żaden nie trwa: sprawdzenie i zapis opisu idą pod wspólnym zamkiem."""
    with open(katalog / PLIK_ZAMKA, "a", encoding="utf-8") as plik:
        fcntl.flock(plik, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(plik, fcntl.LOCK_UN)


def _przygotuj_katalog(katalog: Path) -> None:
    katalog.mkdir(parents=True, exist_ok=True)
    # Wyniki zawierają ścieżki katalogów serwera, więc czyta je wyłącznie konto usługi.
    katalog.chmod(0o700)


def rozpocznij_pomiar(k: Kontekst, parametry: dict[str, Any] | None) -> dict[str, Any]:
    sciezka = _sciezka(k, (parametry or {}).get("sciezka"))
    katalog = _katalog(k)
    _przygotuj_katalog(katalog)
    teraz = k.teraz_unix()
    _sprzatnij(katalog, time.time())
    identyfikator = secrets.token_hex(6)
    opis_pomiaru = katalog / f"{identyfikator}.meta"
    plik = f"/{KATALOG_POMIAROW}/{identyfikator}.txt"
    skrypt = f'timeout {LIMIT_POMIARU_S} du -x -B1 --max-depth=1 -- "$1"; echo "{KONIEC}$?"'
    with _zamek_pomiaru(katalog):
        if _trwa_inny_pomiar(katalog, teraz):
            raise BladAkcji("cel-niedozwolony", "Inny pomiar katalogu już trwa. Poczekaj na jego koniec.")
        opis_pomiaru.write_text(json.dumps({"sciezka": sciezka, "start": teraz}), encoding="utf-8")
        try:
            kod, _ = k.uruchom([
                "systemd-run", "--quiet", "--collect", f"--unit=danaco-diagnostic-du-{identyfikator}", "--description=danaco-diagnostic: pomiar katalogu",
                f"--property=StandardOutput=file:{plik}", "--property=StandardError=null", "--property=Nice=19", "--property=IOSchedulingClass=idle",
                f"--property=RuntimeMaxSec={LIMIT_POMIARU_S + POPRAWKA_JEDNOSTKI_S}", "--", "sh", "-c", skrypt, "sh", sciezka,
            ], LIMIT_POLECENIA_S)
        except BladZrodla as blad:
            opis_pomiaru.unlink(missing_ok=True)
            raise BladAkcji("blad-wykonania", str(blad)) from blad
        if kod != 0:
            opis_pomiaru.unlink(missing_ok=True)
            raise BladAkcji("blad-wykonania", "Nie udało się uruchomić pomiaru katalogu.")
    return {"id": identyfikator, "sciezka": sciezka, "limit_s": LIMIT_POMIARU_S}


def odczytaj_wynik_pomiaru(k: Kontekst, parametry: dict[str, Any] | None) -> dict[str, Any]:
    identyfikator = (parametry or {}).get("id")
    if not isinstance(identyfikator, str) or not WZOR_IDENTYFIKATORA.fullmatch(identyfikator):
        raise BladAkcji("zle-zadanie", "Identyfikator pomiaru jest niepoprawny.")
    katalog = _katalog(k)
    try:
        opis = _odczytaj_opis(katalog, identyfikator)
        try:
            tekst = (katalog / f"{identyfikator}.txt").read_text(encoding="utf-8", errors="replace")
        except FileNotFoundError:
            tekst = ""
    except (OSError, ValueError) as blad:
        raise BladAkcji("nie-ma", "Tego pomiaru nie ma już na serwerze. Uruchom go jeszcze raz.") from blad
    sciezka = opis["sciezka"]
    wpisy: list[dict[str, Any]] = []
    kod_konca = None
    for wiersz in tekst.splitlines():
        if wiersz.startswith(KONIEC):
            kod_konca = wiersz.removeprefix(KONIEC).strip()
            continue
        rozmiar, _, nazwa = wiersz.partition("\t")
        if rozmiar.isdigit() and nazwa:
            wpisy.append({"sciezka": nazwa, "rozmiar_b": int(rozmiar)})
    razem = next((w["rozmiar_b"] for w in wpisy if w["sciezka"] == sciezka), None)
    podkatalogi = sorted((w for w in wpisy if w["sciezka"] != sciezka), key=lambda w: w["rozmiar_b"], reverse=True)
    trwa = kod_konca is None and _pomiar_trwa(katalog, identyfikator, float(opis.get("start", 0)), k.teraz_unix())
    return {
        "id": identyfikator, "sciezka": sciezka, "trwa": trwa, "przerwany": kod_konca == "124" or (kod_konca is None and not trwa),
        "razem_b": razem, "bezposrednio_b": None if razem is None else max(0, razem - sum(w["rozmiar_b"] for w in podkatalogi)),
        "wpisy": podkatalogi[:MAKS_WPISOW_WYNIKU], "pobrano": iso(k.teraz_unix()),
    }
