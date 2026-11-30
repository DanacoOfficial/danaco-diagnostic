# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Równoległe uruchamianie testów: każda klasa testów jednostkowych w osobnym procesie, a pliki testów przeglądarkowych
w kilku procesach naraz (scenariusze dzielone przez wspólną kolejkę `browser/queue.cjs`, każdy proces z własnym
portem, katalogiem tymczasowym i serwerem próbnym).

Klasa testów z atrybutem `SEKWENCYJNA = True` (kontraktem testu jest czas ścienny) działa dopiero po części równoległej, kolejno.

Użycie (z katalogu `app`): /usr/bin/python3 -m tests.parallel jednostkowe|przegladarkowe|wszystkie [--procesy N]
Kod wyjścia: 0 wszystko przeszło, 1 któraś grupa nie przeszła albo przekroczyła limit czasu.
"""

import argparse
import contextlib
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

# Wczytanie testów do podziału na grupy nie zostawia plików .pyc w drzewie (jak PYTHONDONTWRITEBYTECODE w grupach).
sys.dont_write_bytecode = True
KATALOG_APLIKACJI = Path(__file__).resolve().parents[1]
KATALOG_TESTOW = Path(__file__).resolve().parent
PYTHON = sys.executable or "/usr/bin/python3"
LIMIT_GRUPY_S = 900
# Klasa testów z tym atrybutem ustawionym na True (`SEKWENCYJNA = True`) działa po części równoległej, sama jedna naraz.
ATRYBUT_SEKWENCYJNY = "SEKWENCYJNA"
# Pliki testów przeglądarkowych: dawna końcówka „_przegladarka” i angielska „_browser” (nowe pliki mają nazwy po angielsku).
SUFIKSY_PRZEGLADARKOWE = ("_przegladarka", "_browser")
MIN_PROCESOW_PRZEGLADARKI = 4
WATKI_NA_GRUPE_PRZEGLADARKI = 2
# Liczba procesów na plik testów przeglądarkowych, dobrana do sumy czasu jego scenariuszy (pliki spoza listy: jeden proces).
PROCESY_PRZEGLADARKI = {
    "test_page_browser": 8,
    "test_assistant_browser": 4,
    "test_update_browser": 3,
    "test_paths_browser": 2,
    "test_processes_disks_browser": 3,
    "test_danaco_config_browser": 2,
    "test_configuration_repository_browser": 2,
    "test_repair_queue_browser": 2,
    "test_page_height_browser": 3,
}


@dataclass
class Grupa:
    nazwa: str
    cel: str
    srodowisko: dict[str, str] = field(default_factory=dict)
    waga: int = 0
    # Grupa, której kontraktem jest czas (np. pierwsza strona w limicie): działa kolejno, po części równoległej, na spokojniejszym serwerze.
    sekwencyjna: bool = False


@dataclass
class Wynik:
    grupa: Grupa
    kod: int
    wyjscie: str
    czas_s: float
    przekroczony: bool = False

    def liczba(self, rodzaj: str) -> int:
        dopasowanie = re.search(rf"\b{rodzaj}=(\d+)", self.wyjscie[-300:])
        return int(dopasowanie.group(1)) if dopasowanie else 0

    @property
    def testy(self) -> int:
        dopasowanie = re.search(r"^Ran (\d+) tests? in", self.wyjscie, re.MULTILINE)
        return int(dopasowanie.group(1)) if dopasowanie else 0


def _wszystkie_testy(zestaw: unittest.TestSuite):
    for element in zestaw:
        if isinstance(element, unittest.TestSuite):
            yield from _wszystkie_testy(element)
        else:
            yield element


def grupy_jednostkowe() -> list[Grupa]:
    """Klasy testów ze wszystkich modułów poza przeglądarkowymi; moduł, którego nie da się wczytać, jest grupą sam w sobie
    (jego uruchomienie pokaże błąd importu)."""
    zestaw = unittest.defaultTestLoader.discover(str(KATALOG_TESTOW), top_level_dir=str(KATALOG_APLIKACJI))
    grupy: dict[str, Grupa] = {}
    for test in _wszystkie_testy(zestaw):
        if type(test).__name__ == "_FailedTest":
            modul = cel = test._testMethodName
        else:
            modul = type(test).__module__
            cel = f"{modul}.{type(test).__qualname__}"
        if modul.endswith(SUFIKSY_PRZEGLADARKOWE):
            continue
        if cel not in grupy:
            plik = KATALOG_APLIKACJI / (modul.replace(".", "/") + ".py")
            grupy[cel] = Grupa(cel, cel, waga=plik.stat().st_size if plik.is_file() else 0, sekwencyjna=bool(getattr(type(test), ATRYBUT_SEKWENCYJNY, False)))
    # Najpierw klasy z największych modułów: długie grupy nie zostają na koniec, gdy reszta procesów już stoi.
    return sorted(grupy.values(), key=lambda g: -g.waga)


def grupy_przegladarkowe(kolejki: Path) -> list[Grupa]:
    grupy = []
    for plik in sorted(p for sufiks in SUFIKSY_PRZEGLADARKOWE for p in KATALOG_TESTOW.glob(f"test_*{sufiks}.py")):
        modul = plik.stem
        procesy = PROCESY_PRZEGLADARKI.get(modul, 1)
        kolejka = kolejki / modul
        kolejka.mkdir()
        for numer in range(1, procesy + 1):
            srodowisko = {"DANACO_TESTY_PRZEGLADARKA": "1"}
            if procesy > 1:
                srodowisko["DANACO_KOLEJKA"] = str(kolejka)
            grupy.append(Grupa(f"{modul} [{numer}/{procesy}]", f"tests.{modul}", srodowisko))
    return grupy


def uruchom_grupe(grupa: Grupa) -> Wynik:
    """Grupa działa we własnej sesji, a po końcu (także po przekroczeniu czasu) cała jej grupa procesów jest kończona."""
    srodowisko = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", **grupa.srodowisko)
    poczatek = time.monotonic()
    with tempfile.TemporaryFile("w+", encoding="utf-8") as wyjscie:
        proces = subprocess.Popen([PYTHON, "-m", "unittest", grupa.cel], cwd=KATALOG_APLIKACJI, env=srodowisko, stdin=subprocess.DEVNULL,
                                  stdout=wyjscie, stderr=subprocess.STDOUT, start_new_session=True)
        przekroczony = False
        try:
            kod = proces.wait(timeout=LIMIT_GRUPY_S)
        except subprocess.TimeoutExpired:
            przekroczony = True
            kod = -1
        finally:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(proces.pid, signal.SIGKILL)
            proces.wait()
        wyjscie.seek(0)
        return Wynik(grupa, kod, wyjscie.read(), time.monotonic() - poczatek, przekroczony)


def uruchom(grupy: list[Grupa], procesy: int, etap: str) -> bool:
    poczatek = time.monotonic()
    rownolegle = [g for g in grupy if not g.sekwencyjna]
    kolejno = [g for g in grupy if g.sekwencyjna]
    with ThreadPoolExecutor(max_workers=max(1, procesy)) as wykonawca:
        wyniki = list(wykonawca.map(uruchom_grupe, rownolegle))
    wyniki += [uruchom_grupe(grupa) for grupa in kolejno]
    czas = time.monotonic() - poczatek
    nieudane = [w for w in wyniki if w.kod != 0]
    for wynik in nieudane:
        print(f"\n=== {wynik.grupa.nazwa}: " + (f"przekroczony limit {LIMIT_GRUPY_S} s" if wynik.przekroczony else f"kod wyjścia {wynik.kod}"), flush=True)
        print(wynik.wyjscie.rstrip()[-20000:], flush=True)
    # Zwięzły wykaz nieudanych sprawdzeń tuż przed podsumowaniem: narzędzie wydania pokazuje tylko koniec wyjścia.
    for wynik in nieudane:
        bledy = [w for w in wynik.wyjscie.splitlines() if w.startswith(("BŁĄD", "FAIL:", "ERROR:", "AssertionError", "TimeoutError"))]
        print(f"--- {wynik.grupa.nazwa}: " + ("; ".join(w[:400] for w in bledy[:10]) or "brak wierszy BŁĄD/FAIL"), flush=True)
    razem = sum(w.testy for w in wyniki)
    pominiete = sum(w.liczba("skipped") for w in wyniki)
    najdluzsze = ", ".join(f"{w.grupa.nazwa} {w.czas_s:.0f} s" for w in sorted(wyniki, key=lambda w: -w.czas_s)[:3])
    kolejno_opis = f" + {len(kolejno)} kolejno" if kolejno else ""
    print(f"{etap}: {razem} testów w {len(grupy)} grupach ({procesy} naraz{kolejno_opis}), {czas:.0f} s; pominięte: {pominiete}; "
          f"najdłuższe: {najdluzsze}; " + (f"NIEUDANE grupy: {len(nieudane)} ({', '.join(w.grupa.nazwa for w in nieudane)})" if nieudane else "OK"), flush=True)
    return not nieudane


def procesy_przegladarki(liczba_grup: int) -> int:
    """Ile grup przeglądarkowych naraz: tyle, ile pozwalają wolne wątki procesora (każda grupa to Chromium i usługa próbna),
    najmniej `MIN_PROCESOW_PRZEGLADARKI`. Przy obciążonym serwerze wszystkie grupy naraz przekraczały czasy oczekiwania scenariuszy
    w przypadkowych miejscach. Grupy jednego pliku dzielą kolejkę scenariuszy, więc mniejsza liczba procesów nie gubi scenariuszy."""
    watki = os.cpu_count() or 4
    wolne = watki - os.getloadavg()[0]
    return max(1, min(liczba_grup, max(MIN_PROCESOW_PRZEGLADARKI, int(wolne // WATKI_NA_GRUPE_PRZEGLADARKI))))


def main() -> None:
    parser = argparse.ArgumentParser(prog="python3 -m tests.parallel", description="Równoległe testy danaco-diagnostic.")
    parser.add_argument("etap", choices=["jednostkowe", "przegladarkowe", "wszystkie"])
    parser.add_argument("--procesy", type=int, default=max(2, (os.cpu_count() or 4) // 2), help="ile grup testów jednostkowych naraz")
    parser.add_argument("--procesy-przegladarki", type=int, default=None,
                        help="ile grup testów przeglądarkowych naraz (domyślnie według wolnych wątków procesora)")
    argumenty = parser.parse_args()
    ok = True
    if argumenty.etap in ("jednostkowe", "wszystkie"):
        ok = uruchom(grupy_jednostkowe(), argumenty.procesy, "Testy jednostkowe")
    if ok and argumenty.etap in ("przegladarkowe", "wszystkie"):
        with tempfile.TemporaryDirectory(prefix="danaco-kolejka-") as kolejki:
            grupy = grupy_przegladarkowe(Path(kolejki))
            procesy = argumenty.procesy_przegladarki or procesy_przegladarki(len(grupy))
            ok = uruchom(grupy, procesy, "Testy przeglądarkowe")
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
