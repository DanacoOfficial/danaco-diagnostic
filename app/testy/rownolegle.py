"""Równoległe uruchamianie testów: każda klasa testów jednostkowych w osobnym procesie, a pliki testów przeglądarkowych
w kilku procesach naraz (scenariusze dzielone przez wspólną kolejkę `przegladarka/kolejka.cjs`, każdy proces z własnym
portem, katalogiem tymczasowym i serwerem próbnym). Testy są odkrywane po pakietach, a pliki przeglądarkowe w całym drzewie
`testy/` (także w podkatalogach), więc przeniesienie testów do podkatalogów nie wymaga zmian w tym pliku.

Użycie (z katalogu `app`):
  /usr/bin/python3 -m testy.rownolegle jednostkowe|przegladarkowe|wszystkie [--procesy N] [--pakiet testy.jednostkowe.domeny.pliki]
  /usr/bin/python3 -m testy.rownolegle --wykaz-readme [--zapisz]   (wykaz plików w README z docstringów modułów)
Kod wyjścia: 0 wszystko przeszło, 1 któraś grupa nie przeszła albo przekroczyła limit czasu.
"""

import argparse
import ast
import contextlib
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

# Wczytanie testów do podziału na grupy nie zostawia plików .pyc w drzewie (jak PYTHONDONTWRITEBYTECODE w grupach).
sys.dont_write_bytecode = True
KATALOG_APLIKACJI = Path(__file__).resolve().parents[1]
KATALOG_TESTOW = Path(__file__).resolve().parent
PYTHON = sys.executable or "/usr/bin/python3"
LIMIT_GRUPY_S = 900
MIN_PROCESOW_PRZEGLADARKI = 4
WATKI_NA_GRUPE_PRZEGLADARKI = 2
POMIJANE_KATALOGI = frozenset({"__pycache__", "node_modules", ".ruff_cache"})
# Liczba procesów na plik testów przeglądarkowych, dobrana do sumy czasu jego scenariuszy; klucz to nazwa modułu bez ścieżki, więc przeniesienie pliku
# do podkatalogu niczego tu nie zmienia. Każdy plik, którego scenariusze idą wspólną kolejką (`przejmij(` w `przegladarka/*.cjs`), ma tu wpis, także z jednym
# procesem, a każdy klucz wskazuje istniejący plik — pilnuje tego `test_rownolegle.py`; plik bez wpisu (np. bez kolejki) działa w jednym procesie.
PROCESY_PRZEGLADARKI = {
    "test_strona_przegladarka": 8,
    "test_asystent_przegladarka": 4,
    "test_aktualizacja_przegladarka": 3,
    "test_procesy_dyski_przegladarka": 3,
    "test_sciezki_przegladarka": 2,
    "test_danaco_config_przegladarka": 2,
    "test_repozytorium_konfiguracji_przegladarka": 2,
    "test_alarmy_dzialania_przegladarka": 1,
    "test_bezpieczenstwo_przegladarka": 1,
    "test_config_code_cli_przegladarka": 1,
    "test_danaco_code_cli_sessions_przegladarka": 1,
    "test_dostepnosc_tras_przegladarka": 1,
    "test_historia_napraw_przegladarka": 1,
    "test_kontenery_maszyny_przegladarka": 1,
    "test_kosz_kopie_aktualizacje_przegladarka": 1,
    "test_narzedzia_napraw_przegladarka": 1,
    "test_uslugi_dzienniki_przegladarka": 1,
    "test_witryny_linki_przegladarka": 1,
}


@dataclass
class Grupa:
    nazwa: str
    cel: str
    srodowisko: dict[str, str] = field(default_factory=dict)
    waga: int = 0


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


def _nazwa_modulu(plik: Path, katalog_aplikacji: Path) -> str:
    """Nazwa z kropkami modułu w pliku `plik` (np. `testy.przegladarkowe.test_strona_przegladarka`)."""
    return ".".join(plik.relative_to(katalog_aplikacji).with_suffix("").parts)


def _w_pakiecie(modul: str, pakiet: str | None) -> bool:
    return pakiet is None or modul == pakiet or modul.startswith(pakiet + ".")


def _wczytaj_pakiet(pakiet: str | None, katalog_testow: Path, katalog_aplikacji: Path) -> unittest.TestSuite:
    """Testy pakietu (`testy.jednostkowe.domeny.pliki`), modułu (`testy.test_akcje`) albo całego drzewa `testy/`, gdy nie podano pakietu."""
    wczytywacz = unittest.defaultTestLoader
    if pakiet is None:
        return wczytywacz.discover(str(katalog_testow), top_level_dir=str(katalog_aplikacji))
    zaczyn = katalog_aplikacji.joinpath(*pakiet.split("."))
    if zaczyn.is_dir():
        return wczytywacz.discover(str(zaczyn), top_level_dir=str(katalog_aplikacji))
    if zaczyn.with_suffix(".py").is_file():
        return wczytywacz.loadTestsFromName(pakiet)
    raise SystemExit(f"Nieznany pakiet testów: {pakiet} (oczekiwany katalog albo plik .py w {katalog_aplikacji}).")


def grupy_jednostkowe(pakiet: str | None = None, katalog_testow: Path = KATALOG_TESTOW, katalog_aplikacji: Path = KATALOG_APLIKACJI) -> list[Grupa]:
    """Klasy testów z pakietów `testy/` (płaskie moduły, `jednostkowe/**`, `kontraktowe/`, `architektura/`…) poza przeglądarkowymi; moduł, którego nie da się
    wczytać, jest grupą sam w sobie (jego uruchomienie pokaże błąd importu). Kolejność jest stała: najpierw największe moduły, równe po nazwie."""
    grupy: dict[str, Grupa] = {}
    for test in _wszystkie_testy(_wczytaj_pakiet(pakiet, katalog_testow, katalog_aplikacji)):
        if type(test).__name__ == "_FailedTest":
            modul = cel = test._testMethodName
        else:
            modul = type(test).__module__
            cel = f"{modul}.{type(test).__qualname__}"
        if modul.endswith("_przegladarka") or not _w_pakiecie(modul, pakiet):
            continue
        if cel not in grupy:
            plik = katalog_aplikacji / (modul.replace(".", "/") + ".py")
            grupy[cel] = Grupa(cel, cel, waga=plik.stat().st_size if plik.is_file() else 0)
    # Najpierw klasy z największych modułów: długie grupy nie zostają na koniec, gdy reszta procesów już stoi.
    return sorted(grupy.values(), key=lambda g: (-g.waga, g.nazwa))


def pliki_przegladarkowe(katalog_testow: Path = KATALOG_TESTOW) -> Iterator[Path]:
    """Pliki `test_*_przegladarka.py` w całym drzewie `testy/` (także w podkatalogach), bez `node_modules`, w stałej kolejności."""
    for katalog, podkatalogi, pliki in os.walk(katalog_testow):
        podkatalogi[:] = sorted(p for p in podkatalogi if p not in POMIJANE_KATALOGI)
        for nazwa in sorted(pliki):
            if nazwa.startswith("test_") and nazwa.endswith("_przegladarka.py"):
                yield Path(katalog) / nazwa


def grupy_przegladarkowe(kolejki: Path, pakiet: str | None = None, katalog_testow: Path = KATALOG_TESTOW, katalog_aplikacji: Path = KATALOG_APLIKACJI) -> list[Grupa]:
    grupy = []
    for plik in pliki_przegladarkowe(katalog_testow):
        cel = _nazwa_modulu(plik, katalog_aplikacji)
        if not _w_pakiecie(cel, pakiet):
            continue
        procesy = PROCESY_PRZEGLADARKI.get(plik.stem, 1)
        kolejka = kolejki / plik.stem
        kolejka.mkdir()
        for numer in range(1, procesy + 1):
            srodowisko = {"DANACO_TESTY_PRZEGLADARKA": "1"}
            if procesy > 1:
                srodowisko["DANACO_KOLEJKA"] = str(kolejka)
            grupy.append(Grupa(f"{plik.stem} [{numer}/{procesy}]", cel, srodowisko))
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
    with ThreadPoolExecutor(max_workers=max(1, procesy)) as wykonawca:
        wyniki = list(wykonawca.map(uruchom_grupe, grupy))
    czas = time.monotonic() - poczatek
    nieudane = [w for w in wyniki if w.kod != 0]
    for wynik in nieudane:
        print(f"\n=== {wynik.grupa.nazwa}: " + (f"przekroczony limit {LIMIT_GRUPY_S} s" if wynik.przekroczony else f"kod wyjścia {wynik.kod}"), flush=True)
        print(wynik.wyjscie.rstrip()[-20000:], flush=True)
    razem = sum(w.testy for w in wyniki)
    pominiete = sum(w.liczba("skipped") for w in wyniki)
    najdluzsze = ", ".join(f"{w.grupa.nazwa} {w.czas_s:.0f} s" for w in sorted(wyniki, key=lambda w: -w.czas_s)[:3])
    print(f"{etap}: {razem} testów w {len(grupy)} grupach ({procesy} naraz), {czas:.0f} s; pominięte: {pominiete}; "
          f"najdłuższe: {najdluzsze}; " + (f"NIEUDANE grupy: {len(nieudane)} ({', '.join(w.grupa.nazwa for w in nieudane)})" if nieudane else "OK"), flush=True)
    return not nieudane


def procesy_przegladarki(liczba_grup: int) -> int:
    """Ile grup przeglądarkowych naraz: tyle, ile pozwalają wolne wątki procesora (każda grupa to Chromium i usługa próbna),
    najmniej `MIN_PROCESOW_PRZEGLADARKI`. Przy obciążonym serwerze wszystkie grupy naraz przekraczały czasy oczekiwania scenariuszy
    w przypadkowych miejscach. Grupy jednego pliku dzielą kolejkę scenariuszy, więc mniejsza liczba procesów nie gubi scenariuszy."""
    watki = os.cpu_count() or 4
    wolne = watki - os.getloadavg()[0]
    return max(1, min(liczba_grup, max(MIN_PROCESOW_PRZEGLADARKI, int(wolne // WATKI_NA_GRUPE_PRZEGLADARKI))))


# --- Wykaz plików w README (A10-09): wiersze powstają z pierwszego zdania docstringu modułu, nie są pisane ręcznie ---

NAGLOWEK_TABELI_WYKAZU = "| Plik/katalog | Rola | Kto tworzy | Trwały |\n|---|---|---|---|"
POCZATEK_WYKAZU = ("<!-- Wiersze poniżej generuje `python3 -m testy.rownolegle --wykaz-readme --zapisz` z pierwszego zdania docstringu każdego modułu; "
                   "opis zmienia się w docstringu, nie tutaj. -->")
KONIEC_WYKAZU = "<!-- koniec wykazu -->"
OPISY_PLIKOW_INNYCH = {
    "README.md": "ten opis",
    "modele_js": "pliki `*.test.mjs` modeli widoków bez DOM (`config-model`, `konfiguracja-model`, `roznice-model`, pamięć odczytów), uruchamiane w Node przez `test_modele_js.py`",
    "package.json": "zależności Node testów przeglądarkowych (Playwright, axe-core) w przypiętych wersjach; instalacja: `npm ci` w tym katalogu",
    "package-lock.json": "dokładne wersje modułów Node z `package.json` (zapisuje `npm install`, odtwarza `npm ci`)",
}
SKROTY_W_ZDANIACH = frozenset({"np", "tzn", "itd", "itp", "tj", "tzw", "ok", "zob", "wg", "nr", "m.in", "pt", "ang", "godz"})
MAKS_DLUGOSC_OPISU = 600
POCZATEK_ZDANIA = re.compile(r"[A-ZĄĆĘŁŃÓŚŹŻ„“\"'`(\[]")
PREFIKS_BEZ_DOCSTRINGU = "Bez opisu w module; klasy testów: "


def pierwsze_zdanie(tekst: str) -> str:
    """Pierwsze zdanie tekstu zapisanego w jednym wierszu: do pierwszej kropki, po której zaczyna się nowe zdanie (kropki w skrótach i liczbach nie kończą zdania)."""
    zwarty = re.sub(r"\s+", " ", tekst).strip()
    for dopasowanie in re.finditer(r"\.(?= )", zwarty):
        koniec = dopasowanie.end()
        slowo = re.search(r"([\w.]+)\.$", zwarty[:koniec])
        if slowo and slowo.group(1).lower() in SKROTY_W_ZDANIACH:
            continue
        nastepny = zwarty[koniec:].lstrip()
        if nastepny and POCZATEK_ZDANIA.match(nastepny):
            return zwarty[:koniec]
    return zwarty


def _przytnij(opis: str) -> str:
    if len(opis) <= MAKS_DLUGOSC_OPISU:
        return opis
    return opis[:MAKS_DLUGOSC_OPISU].rsplit(" ", 1)[0].rstrip(",;:") + " …"


def nazwa_czytelna(nazwa_klasy: str) -> str:
    """`TestZapisuSubskrypcji` → „zapisu subskrypcji” (człony CamelCase bez przedrostka `Test`)."""
    czlony = re.findall(r"[A-ZĄĆĘŁŃÓŚŹŻ][a-ząćęłńóśźż0-9]*|[a-ząćęłńóśźż0-9]+", nazwa_klasy.removeprefix("Test"))
    return " ".join(c.lower() for c in czlony) or nazwa_klasy


def opis_modulu(plik: Path) -> tuple[str, bool]:
    """Opis modułu Pythona i znacznik, czy pochodzi z docstringu modułu. Bez docstringu: pierwsze zdanie docstringu pierwszej klasy, a gdy go nie ma —
    lista klas testów (wiersz jawnie zaznaczony jako brak opisu, żeby właściciel dopisał docstring)."""
    drzewo = ast.parse(plik.read_text(encoding="utf-8"))
    if docstring := ast.get_docstring(drzewo):
        return _przytnij(pierwsze_zdanie(docstring)), True
    klasy = [w for w in drzewo.body if isinstance(w, ast.ClassDef)]
    for klasa in klasy:
        if opis := ast.get_docstring(klasa):
            return _przytnij(pierwsze_zdanie(opis)), False
    testowe = [k.name for k in klasy if k.name.startswith("Test")] or [k.name for k in klasy]
    if not testowe:
        return "Bez opisu w module.", False
    nazwy = ", ".join(nazwa_czytelna(k) for k in testowe[:5]) + (" …" if len(testowe) > 5 else "")
    return _przytnij(PREFIKS_BEZ_DOCSTRINGU + nazwy + "."), False


def opis_katalogu(katalog: Path) -> str:
    """Opis podkatalogu: pierwsze zdanie docstringu jego `__init__.py`, a bez niego pierwsze zdanie sekcji „Cel” jego README."""
    init = katalog / "__init__.py"
    if init.is_file() and (docstring := ast.get_docstring(ast.parse(init.read_text(encoding="utf-8")))):
        return _przytnij(pierwsze_zdanie(docstring))
    readme = katalog / "README.md"
    if katalog.name in OPISY_PLIKOW_INNYCH and not readme.is_file():
        return OPISY_PLIKOW_INNYCH[katalog.name]
    if readme.is_file():
        wiersze = readme.read_text(encoding="utf-8").splitlines()
        if "## Cel" in wiersze:
            akapit: list[str] = []
            for wiersz in wiersze[wiersze.index("## Cel") + 1:]:
                if wiersz.startswith("#") or (not wiersz.strip() and akapit):
                    break
                if wiersz.strip():
                    akapit.append(wiersz.strip())
            if akapit:
                return _przytnij(pierwsze_zdanie(" ".join(akapit)))
    return "Bez opisu."


def wpisy_wykazu(katalog: Path) -> list[tuple[str, str, bool]]:
    """Wpisy katalogu (bez rekurencji): nazwa, opis i znacznik opisu z docstringu. README pierwsze, potem reszta alfabetycznie; podkatalogi z ukośnikiem."""
    wpisy: list[tuple[str, str, bool]] = []
    for sciezka in sorted(katalog.iterdir(), key=lambda p: (p.name != "README.md", p.name)):
        if sciezka.name in POMIJANE_KATALOGI or sciezka.name.startswith("."):
            continue
        if sciezka.is_dir():
            if any(sciezka.iterdir()):
                wpisy.append((sciezka.name + "/", opis_katalogu(sciezka), True))
        elif sciezka.suffix == ".py":
            opis, z_docstringu = opis_modulu(sciezka)
            wpisy.append((sciezka.name, opis, z_docstringu))
        elif sciezka.name in OPISY_PLIKOW_INNYCH:
            wpisy.append((sciezka.name, OPISY_PLIKOW_INNYCH[sciezka.name], True))
    return wpisy


def wykaz_markdown(katalog: Path) -> str:
    """Blok wykazu: komentarz o generowaniu, tabela i znacznik końca."""
    wiersze = [f"| `{nazwa}` | {opis.replace('|', chr(92) + '|')} | administrator | tak |" for nazwa, opis, _ in wpisy_wykazu(katalog)]
    return "\n".join([POCZATEK_WYKAZU, NAGLOWEK_TABELI_WYKAZU, *wiersze, KONIEC_WYKAZU])


def wstaw_wykaz(tekst_readme: str, wykaz: str) -> str:
    """README z blokiem wykazu zamienionym na `wykaz`: od komentarza początkowego do końcowego, a gdy ich jeszcze nie ma — cała treść sekcji „Wykaz”."""
    wiersze = tekst_readme.split("\n")
    if "## Wykaz" not in wiersze:
        raise ValueError("README nie ma sekcji „## Wykaz”.")
    poczatek = wiersze.index("## Wykaz") + 1
    nastepna = next((i for i in range(poczatek, len(wiersze)) if wiersze[i].startswith("## ")), len(wiersze))
    if KONIEC_WYKAZU in wiersze[poczatek:nastepna]:
        pierwszy = next(i for i in range(poczatek, nastepna) if wiersze[i].startswith("<!-- Wiersze poniżej generuje"))
        ostatni = wiersze.index(KONIEC_WYKAZU, pierwszy)
        return "\n".join([*wiersze[:pierwszy], *wykaz.split("\n"), *wiersze[ostatni + 1:]])
    return "\n".join([*wiersze[:poczatek], *wykaz.split("\n"), "", *wiersze[nastepna:]])


def odswiez_wykaz(readme: Path, zapisz: bool = False) -> bool:
    """Czy wykaz w README zgadza się z docstringami modułów katalogu README; z `zapisz=True` poprawia plik."""
    obecny = readme.read_text(encoding="utf-8")
    nowy = wstaw_wykaz(obecny, wykaz_markdown(readme.parent))
    if zapisz and nowy != obecny:
        readme.write_text(nowy, encoding="utf-8")
    return nowy == obecny


READMY_Z_WYKAZEM = (KATALOG_TESTOW / "README.md", KATALOG_TESTOW / "pomoce" / "README.md")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python3 -m testy.rownolegle", description="Równoległe testy danaco-diagnostic.")
    parser.add_argument("etap", nargs="?", choices=["jednostkowe", "przegladarkowe", "wszystkie"])
    parser.add_argument("--procesy", type=int, default=max(2, (os.cpu_count() or 4) // 2), help="ile grup testów jednostkowych naraz")
    parser.add_argument("--procesy-przegladarki", type=int, default=None,
                        help="ile grup testów przeglądarkowych naraz (domyślnie według wolnych wątków procesora)")
    parser.add_argument("--pakiet", default=None, help="tylko ten pakiet albo moduł testów, np. testy.jednostkowe.domeny.pliki albo testy.test_akcje")
    parser.add_argument("--wykaz-readme", action="store_true", help="zamiast testów: sprawdź (z --zapisz: popraw) wykaz plików w README testów i pomocy")
    parser.add_argument("--zapisz", action="store_true", help="z --wykaz-readme: zapisz poprawiony wykaz")
    argumenty = parser.parse_args()
    if argumenty.wykaz_readme:
        aktualne = [odswiez_wykaz(readme, argumenty.zapisz) for readme in READMY_Z_WYKAZEM]
        for readme, ok in zip(READMY_Z_WYKAZEM, aktualne, strict=True):
            print(f"{readme.relative_to(KATALOG_APLIKACJI)}: " + ("wykaz zgodny z docstringami" if ok else ("wykaz poprawiony" if argumenty.zapisz else "wykaz NIEAKTUALNY")))
        raise SystemExit(0 if argumenty.zapisz or all(aktualne) else 1)
    if argumenty.etap is None:
        parser.error("podaj etap (jednostkowe, przegladarkowe, wszystkie) albo --wykaz-readme")
    ok = True
    if argumenty.etap in ("jednostkowe", "wszystkie"):
        ok = uruchom(grupy_jednostkowe(argumenty.pakiet), argumenty.procesy, "Testy jednostkowe")
    if ok and argumenty.etap in ("przegladarkowe", "wszystkie"):
        with tempfile.TemporaryDirectory(prefix="danaco-kolejka-") as kolejki:
            grupy = grupy_przegladarkowe(Path(kolejki), argumenty.pakiet)
            procesy = argumenty.procesy_przegladarki or procesy_przegladarki(len(grupy))
            ok = uruchom(grupy, procesy, "Testy przeglądarkowe")
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
