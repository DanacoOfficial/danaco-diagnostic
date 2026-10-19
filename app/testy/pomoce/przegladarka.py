"""Wspólny kod testów przeglądarkowych: scenariusze Playwright (Node.js) w Chromium na serwerze próbnym API (`przegladarka/stub-api.cjs`).

Plik `test_*_przegladarka.py` ma kilka wierszy: klasa dziedziczy po `PrzypadekPrzegladarkowy` i w atrybucie `scenariusz` podaje nazwę
pliku z `przegladarka/`. Resztę robi ten moduł: pominięcie testu bez Node.js, modułu `playwright`, Chromium albo zmiennej
`DANACO_TESTY_PRZEGLADARKA=1`, wybór katalogu z modułami Node (lokalna instalacja z `package.json`, `NODE_PATH`, katalog serwera),
gniazdo serwera próbnego otwarte przez test (port nie może zostać przejęty przez równoległy przebieg), pliki stanu w katalogu
tymczasowym, uruchomienie scenariuszy we własnej sesji procesów i sprawdzenie kodu wyjścia (3 = brak przeglądarki → pominięcie).

Test dziedziczący importuje ten moduł jako całość (`from .pomoce import przegladarka`), a nie klasę bazową po nazwie: klasa wczytana do
przestrzeni nazw modułu testowego zostałaby uznana przez `unittest` za osobny test.
"""

import contextlib
import json
import os
import shutil
import signal
import socket
import subprocess
import tempfile
import unittest
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, ClassVar

from danaco_diagnostic.strona import wygeneruj

from .stan_probny import stan_zbiorczy, szczegoly_stron

KATALOG_TESTOW = Path(__file__).resolve().parents[1]
KATALOG_APLIKACJI = KATALOG_TESTOW.parent
KATALOG_SCENARIUSZY = KATALOG_TESTOW / "przegladarka"
SZABLON = KATALOG_APLIKACJI / "szablon" / "index.html"
PACZKA_NODE = KATALOG_TESTOW / "package.json"
LOKALNE_MODULY_NODE = KATALOG_TESTOW / "node_modules"
ZMIENNA_WLACZAJACA = "DANACO_TESTY_PRZEGLADARKA"
ZMIENNA_POKAZUJACA_WYJSCIE = "DANACO_POKAZ_WYJSCIE"
KOD_BRAK_PRZEGLADARKI = 3
LIMIT_SCENARIUSZY_S = 900
# Zapas: miejsca instalacji na danaco-nexus; używane, gdy w `app/testy` nie zrobiono `npm ci`, a `NODE_PATH` nie wskazuje modułów.
MODULY_SERWERA = "/danaco-nexus/danaco-programs/kod/node/lib/node_modules"
PRZEGLADARKI = "/danaco-nexus/danaco-cache/playwright"
SKRYPTY_AXE = (("axe-core", "axe.min.js"), ("@axe-core", "cli", "node_modules", "axe-core", "axe.min.js"))


def wymagane_moduly_node() -> dict[str, str]:
    """Moduły Node testów przeglądarkowych z `package.json` (`devDependencies`): nazwa → przypięta wersja. Bez pliku zostaje sam `playwright`."""
    try:
        return dict(json.loads(PACZKA_NODE.read_text(encoding="utf-8")).get("devDependencies", {}))
    except (OSError, ValueError):
        return {"playwright": ""}


def kandydaci_modulow_node() -> list[Path]:
    """Katalogi, w których szukać modułów Node, od najważniejszego: instalacja z `package.json`, wpisy `NODE_PATH`, katalog serwera."""
    z_zmiennej = [Path(wpis) for wpis in os.environ.get("NODE_PATH", "").split(os.pathsep) if wpis]
    return [LOKALNE_MODULY_NODE, *z_zmiennej, Path(MODULY_SERWERA)]


def moduly_node() -> Path | None:
    """Pierwszy katalog z modułem `playwright` (zob. `kandydaci_modulow_node`); None, gdy żaden go nie ma."""
    return next((katalog for katalog in kandydaci_modulow_node() if (katalog / "playwright").is_dir()), None)


# Katalog domyślny dla narzędzi, które czytają moduł jak dawniej (`zrzuty_ekranu.py`): znaleziony albo katalog serwera.
MODULY_NODE = str(moduly_node() or MODULY_SERWERA)


def srodowisko_node(moduly: Path) -> dict[str, str]:
    """Środowisko procesu scenariuszy: `NODE_PATH` na `moduly`, katalog przeglądarek, skrypt `axe-core` (jeśli jest; bez niego sprawdzenia dostępności się pomijają)."""
    srodowisko = dict(os.environ, NODE_PATH=str(moduly))
    srodowisko.setdefault("PLAYWRIGHT_BROWSERS_PATH", PRZEGLADARKI)
    if "AXE_CORE" not in srodowisko:
        for czesci in SKRYPTY_AXE:
            if (kandydat := moduly.joinpath(*czesci)).is_file():
                srodowisko["AXE_CORE"] = str(kandydat)
                break
    return srodowisko


def wymagaj_przegladarki(przypadek: unittest.TestCase) -> tuple[str, dict[str, str]]:
    """Pomija test, gdy nie włączono go zmienną `DANACO_TESTY_PRZEGLADARKA=1` albo brakuje programu `node` lub modułu `playwright`;
    inaczej zwraca ścieżkę programu `node` i środowisko dla scenariuszy."""
    if os.environ.get(ZMIENNA_WLACZAJACA) != "1":
        przypadek.skipTest(f"Test przeglądarkowy jest wolny; uruchom z {ZMIENNA_WLACZAJACA}=1.")
    wezel = shutil.which("node")
    moduly = moduly_node()
    if wezel is None or moduly is None:
        przypadek.skipTest("Brak programu node albo modułu playwright.")
    return wezel, srodowisko_node(moduly)


def pomin_bez_chromium(przypadek: unittest.TestCase) -> None:
    """Pomija test, gdy Playwright nie znalazł przeglądarki Chromium (scenariusze kończą się wtedy kodem `KOD_BRAK_PRZEGLADARKI`)."""
    przypadek.skipTest("Brak przeglądarki Chromium dla Playwright (sprawdź PLAYWRIGHT_BROWSERS_PATH).")


def uruchom_proces_scenariuszy(polecenie: list[str], srodowisko: dict[str, str], katalog: Path, gniazdo: socket.socket | None = None) -> tuple[int, str]:
    """Scenariusze działają we własnej sesji, a po ich końcu (także po przekroczeniu czasu) cała grupa procesów jest kończona,
    żeby serwer próbny nie został w systemie; wyjście idzie do pliku, bo potok trzymany przez taki proces zawiesiłby czekanie na wynik.
    Serwer próbny dostaje gniazdo nasłuchujące otwarte przez test: port wolny w chwili wyboru, a potem zwolniony, mógłby przejąć
    równoległy przebieg testów i scenariusze rozmawiałyby z cudzym serwerem."""
    dziennik = katalog / "scenariusze.log"
    with dziennik.open("w", encoding="utf-8") as plik:
        deskryptory = () if gniazdo is None else (gniazdo.fileno(),)
        proces = subprocess.Popen([*polecenie, *map(str, deskryptory)], env=srodowisko, stdout=plik, stderr=subprocess.STDOUT,
                                  start_new_session=True, pass_fds=deskryptory)
        try:
            kod = proces.wait(timeout=LIMIT_SCENARIUSZY_S)
        finally:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(proces.pid, signal.SIGKILL)
            proces.wait()
    return kod, dziennik.read_text(encoding="utf-8")


def zapisz_json(sciezka: Path, dane: Any) -> None:
    sciezka.write_text(json.dumps(dane, ensure_ascii=False), encoding="utf-8")


def zapisz_pliki_podstawowe(katalog: Path, stan: dict[str, Any], teraz: datetime) -> None:
    """Pliki, które czyta serwer próbny każdego scenariusza: `stan.json`, `szczegoly-stron.json` i strona `zywa.html` ze stanem osadzonym w szablonie."""
    zapisz_json(katalog / "stan.json", stan)
    zapisz_json(katalog / "szczegoly-stron.json", szczegoly_stron(teraz))
    (katalog / "zywa.html").write_text(wygeneruj(stan, SZABLON), encoding="utf-8")


def przygotuj_katalog(katalog: Path, port: int) -> dict[str, Any]:
    """Domyślne dane scenariuszy: stan zbiorczy ze stanu próbnego z adresem strony na porcie serwera próbnego (zwracany do dalszego użycia)."""
    teraz = datetime.now(timezone.utc)
    stan = stan_zbiorczy([f"http://127.0.0.1:{port}"], teraz)
    zapisz_pliki_podstawowe(katalog, stan, teraz)
    return stan


def uruchom_scenariusze(przypadek: unittest.TestCase, scenariusz: str | Path, przygotuj: Callable[[Path, int], object] = przygotuj_katalog) -> None:
    """Uruchamia plik scenariuszy (nazwa w `przegladarka/` albo ścieżka) z danymi z `przygotuj(katalog, port)` i sprawdza, że kończy się kodem 0.

    Kod 3 (brak przeglądarki) pomija test. `DANACO_POKAZ_WYJSCIE=1` wypisuje wyjście scenariuszy także po sukcesie."""
    wezel, srodowisko = wymagaj_przegladarki(przypadek)
    plik = scenariusz if isinstance(scenariusz, Path) else KATALOG_SCENARIUSZY / scenariusz
    with socket.create_server(("127.0.0.1", 0)) as gniazdo, tempfile.TemporaryDirectory() as tmp:
        port = gniazdo.getsockname()[1]
        katalog = Path(tmp)
        przygotuj(katalog, port)
        kod, wyjscie = uruchom_proces_scenariuszy([wezel, str(plik), str(katalog), str(port)], srodowisko, katalog, gniazdo)
    if kod == KOD_BRAK_PRZEGLADARKI:
        pomin_bez_chromium(przypadek)
    if os.environ.get(ZMIENNA_POKAZUJACA_WYJSCIE) == "1":
        print(wyjscie)
    przypadek.assertEqual(kod, 0, wyjscie)


class PrzypadekPrzegladarkowy(unittest.TestCase):
    """Test jednego pliku scenariuszy z `przegladarka/`: podklasa podaje `scenariusz`, a gdy scenariusze potrzebują dodatkowych plików
    obok stanu — nadpisuje `przygotuj_katalog` (wywołując wersję bazową) albo `stan`."""

    scenariusz: ClassVar[str] = ""
    teraz: datetime  # chwila, z której powstają wszystkie pliki danych jednego przebiegu (podklasy liczą z niej wiek wpisów, np. `porzadek_probny(self.teraz)`)

    def stan(self, adresy: list[str], teraz: datetime) -> dict[str, Any]:
        return stan_zbiorczy(adresy, teraz)

    def przygotuj_katalog(self, katalog: Path, port: int) -> dict[str, Any]:
        """Zapisuje pliki podstawowe i zwraca stan, z którego powstały (podklasy dopisują obok własne pliki z tej samej chwili `self.teraz`)."""
        self.teraz = datetime.now(timezone.utc)
        stan = self.stan([f"http://127.0.0.1:{port}"], self.teraz)
        zapisz_pliki_podstawowe(katalog, stan, self.teraz)
        return stan

    def test_scenariusze_w_chromium(self) -> None:
        if not self.scenariusz:
            self.skipTest("Klasa bazowa: nie podano pliku scenariuszy.")
        uruchom_scenariusze(self, self.scenariusz, self.przygotuj_katalog)


class PrzypadekZDanymiDanacoConfig(PrzypadekPrzegladarkowy):
    """Scenariusze zakładki Danaco Config i repozytorium konfiguracji: obok stanu leżą odpowiedzi API liczone prawdziwym kodem zaplecza
    (`dane_config.py`); odpowiedzi repozytorium powstają razem, bo trasy serwera próbnego są wspólne."""

    def przygotuj_katalog(self, katalog: Path, port: int) -> dict[str, Any]:
        from . import dane_config  # import leniwy: moduł ładuje pół zaplecza Danaco Config

        stan = super().przygotuj_katalog(katalog, port)
        dane_config.zapisz_dane(katalog, self.teraz.timestamp(), katalog / "budowa")
        return stan
