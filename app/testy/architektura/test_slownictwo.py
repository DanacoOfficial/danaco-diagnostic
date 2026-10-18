"""Słownictwo (słownik nazw z projektu architektury, rozdz. B.3, i z planu naprawy, §2.1): polskie nazwy w kodzie, bez słów zakazanych.

1. Angielskie słowa z listy (`get`, `set`, `read`, …) jako całe wyrazy w publicznych nazwach funkcji, klas, metod i stałych pakietu.
   Dziś jest ich kilkadziesiąt; liczba, osobno dla każdego słowa, ma tylko maleć (zapadka). Cudze nazwy (haki biblioteki standardowej,
   polecenia jądra) są wyłączone. Nazwy prywatne (`_x`) nie są sprawdzane.
2. Słowa zakazane z decyzji właściciela z 17.10.2026 w kodzie, testach, dokumentach i interfejsie (`app`, `dokumentacja`, `README.md`),
   poza cudzymi nazwami z listy wyjątków (to samo polecenie kontrolne, co w planie naprawy). Liczba wierszy ma tylko maleć.
3. Identyfikatory pakietu bez znaków diakrytycznych.

Wzorce słów zakazanych są zapisane z klasami znaków (`[i]`), żeby ten plik sam ich nie zawierał."""

import ast
import collections
import re
import unittest
from pathlib import Path

REPOZYTORIUM = Path(__file__).resolve().parents[3]
KORZEN_PAKIETU = REPOZYTORIUM / "app" / "danaco_diagnostic"

SLOWA_ANGIELSKIE = frozenset({"get", "set", "read", "write", "build", "validate", "state", "engine", "check", "run", "list", "config"})
# Nazwy narzucone przez cudze API: haki `socketserver` i `http.server` (`do_*`), polecenia WireGuard w jądrze.
CUDZE_NAZWY = frozenset({"get_request", "WG_CMD_GET_DEVICE"})
CUDZE_PRZEDROSTKI = ("do_",)
# Liczba trafień na słowo z początku fali 1 (nazwy publiczne bez cudzych).
ANGIELSKIE_ZAMROZONE = {
    "build": 2, "check": 1, "config": 10, "engine": 4, "get": 1, "list": 1, "read": 5, "run": 1, "set": 2, "state": 1, "validate": 7,
}

WZOR_ZAKAZANYCH = re.compile(r"s[i]lnik|\bbr[a]m[aąęy]\b|po[śs]rednik", re.IGNORECASE)
WYJATKI_ZAKAZANYCH = re.compile(
    "|".join([
        "hook_rules", "rozpoznawan", "ustawia_s[i]lnik", "wersja_s[i]lnika", "domyslna_s[i]lnika", "ekancelaria-s[i]lnik", "funkcja-s[i]lnik-panel",
        "/s[i]lnik/", "code-cli-config-index", "dziennik-rozbudowy", "audyt-2026-10", "docs/audyt", "danaco-code-cli-config/audyt",
        "danaco-code-cli-config/przekazanie", "danaco-code-cli-config/plan-audytu", "zrodla/buduj", "P1-plan-naprawczy",
    ]),
    re.IGNORECASE,
)
KORZENIE_DOKUMENTOW = ("app", "dokumentacja", "README.md")
ROZSZERZENIA_DOKUMENTOW = frozenset({".py", ".js", ".css", ".html", ".md", ".cjs", ".mjs", ".json"})
POMIJANE_KATALOGI = frozenset({"node_modules", "__pycache__", ".git", ".ruff_cache"})
# Liczba wierszy ze słowami zakazanymi (poza wyjątkami) na początku fali 1; maleje wraz z poprawkami w pakietach prac.
LIMIT_WIERSZY_ZAKAZANYCH = 201


def slowa_nazwy(nazwa: str) -> list[str]:
    """Człony nazwy: `snake_case`, `PascalCase`, `WIELKIE_LITERY` → małe litery."""
    wynik: list[str] = []
    for czesc in nazwa.split("_"):
        wynik += [s.lower() for s in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", czesc)]
    return wynik


def nazwy_publiczne(zrodlo: str) -> list[str]:
    """Publiczne nazwy najwyższego poziomu modułu: funkcje, klasy, ich metody i przypisania (stałe, aliasy)."""
    nazwy: list[str] = []
    for wezel in ast.parse(zrodlo).body:
        if isinstance(wezel, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            nazwy.append(wezel.name)
            if isinstance(wezel, ast.ClassDef):
                nazwy += [m.name for m in wezel.body if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))]
        elif isinstance(wezel, ast.Assign):
            nazwy += [c.id for c in wezel.targets if isinstance(c, ast.Name)]
        elif isinstance(wezel, ast.AnnAssign) and isinstance(wezel.target, ast.Name):
            nazwy.append(wezel.target.id)
    return [n for n in nazwy if not n.startswith("_") and n not in CUDZE_NAZWY and not n.startswith(CUDZE_PRZEDROSTKI)]


def pliki_pakietu() -> list[Path]:
    return [p for p in sorted(KORZEN_PAKIETU.rglob("*.py")) if "__pycache__" not in p.parts]


def angielskie_slowa_w_nazwach() -> collections.Counter[str]:
    licznik: collections.Counter[str] = collections.Counter()
    for plik in pliki_pakietu():
        for nazwa in nazwy_publiczne(plik.read_text(encoding="utf-8")):
            licznik.update(s for s in slowa_nazwy(nazwa) if s in SLOWA_ANGIELSKIE)
    return licznik


def wiersze_ze_slowami_zakazanymi() -> list[str]:
    """Wiersze (`ścieżka:numer`) ze słowami zakazanymi poza wyjątkami, jak w poleceniu kontrolnym z planu naprawy."""
    wynik: list[str] = []
    for korzen in KORZENIE_DOKUMENTOW:
        poczatek = REPOZYTORIUM / korzen
        pliki = [poczatek] if poczatek.is_file() else sorted(poczatek.rglob("*")) if poczatek.is_dir() else []
        for plik in pliki:
            if plik.suffix not in ROZSZERZENIA_DOKUMENTOW or not plik.is_file() or POMIJANE_KATALOGI & set(plik.parts):
                continue
            try:
                tekst = plik.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            sciezka = plik.relative_to(REPOZYTORIUM).as_posix()
            for numer, wiersz in enumerate(tekst.splitlines(), 1):
                if WZOR_ZAKAZANYCH.search(wiersz) and not WYJATKI_ZAKAZANYCH.search(f"{sciezka}:{numer}:{wiersz}"):
                    wynik.append(f"{sciezka}:{numer}")
    return wynik


class TestAngielskichSlow(unittest.TestCase):
    def test_slowa_angielskie_w_nazwach_publicznych_nie_przybywaja(self) -> None:
        obecne = angielskie_slowa_w_nazwach()
        nowe = sorted(f"{slowo}: {ile} (dopuszczalnie {ANGIELSKIE_ZAMROZONE.get(slowo, 0)})" for slowo, ile in obecne.items() if ile > ANGIELSKIE_ZAMROZONE.get(slowo, 0))
        self.assertEqual(nowe, [], "Angielskie słowo w nazwie publicznej: użyj polskiej nazwy (słownik w planie naprawy, §2.1):\n" + "\n".join(nowe))

    def test_podzial_nazw_na_czlony(self) -> None:
        self.assertEqual(slowa_nazwy("read_json"), ["read", "json"])
        self.assertEqual(slowa_nazwy("RuleEngine"), ["rule", "engine"])
        self.assertEqual(slowa_nazwy("WG_CMD_GET_DEVICE"), ["wg", "cmd", "get", "device"])
        self.assertEqual(slowa_nazwy("wczytaj_liste"), ["wczytaj", "liste"])

    def test_cale_wyrazy_a_nie_podciagi_i_nazwy_prywatne_sa_pomijane(self) -> None:
        zrodlo = "def zestaw(): pass\ndef _get_x(): pass\ndef lista(): pass\nclass Konfiguracja:\n    def get_value(self): pass\nSTATE = 1\ndo_GET = 2\n"
        nazwy = nazwy_publiczne(zrodlo)
        trafienia = [s for n in nazwy for s in slowa_nazwy(n) if s in SLOWA_ANGIELSKIE]
        self.assertEqual(trafienia, ["get", "state"])


class TestSlowZakazanych(unittest.TestCase):
    def test_liczba_wierszy_ze_slowami_zakazanymi_nie_rosnie(self) -> None:
        wiersze = wiersze_ze_slowami_zakazanymi()
        self.assertLessEqual(len(wiersze), LIMIT_WIERSZY_ZAKAZANYCH,
                             f"Wierszy ze słowami zakazanymi jest {len(wiersze)}, dopuszczalnie {LIMIT_WIERSZY_ZAKAZANYCH}. Ostatnie:\n" + "\n".join(wiersze[-10:]))

    def test_wyjatki_obejmuja_cudze_nazwy_a_wzorzec_lapie_odmiany(self) -> None:
        slowo = "s" + "i" + "lnik"
        self.assertTrue(WZOR_ZAKAZANYCH.search(f"nowy {slowo} reguł"))
        self.assertTrue(WZOR_ZAKAZANYCH.search("Połączenie przez po" + "ś" + "rednika"))
        self.assertTrue(WYJATKI_ZAKAZANYCH.search(f"x.py:1:ustawia_{slowo}"))
        self.assertTrue(WYJATKI_ZAKAZANYCH.search("x.py:1:moduł rozpoznawania mowy"))
        self.assertFalse(WYJATKI_ZAKAZANYCH.search(f"x.py:1:nasz {slowo}"))


class TestIdentyfikatorowASCII(unittest.TestCase):
    def test_identyfikatory_pakietu_nie_maja_znakow_diakrytycznych(self) -> None:
        zle = []
        for plik in pliki_pakietu():
            for wezel in ast.walk(ast.parse(plik.read_text(encoding="utf-8"))):
                nazwa = getattr(wezel, "name", None) or getattr(wezel, "id", None) or (wezel.arg if isinstance(wezel, ast.arg) else None)
                if isinstance(nazwa, str) and not nazwa.isascii():
                    zle.append(f"{plik.relative_to(KORZEN_PAKIETU).as_posix()}: {nazwa}")
        self.assertEqual(zle, [])


if __name__ == "__main__":
    unittest.main()
