"""Każda akcja, którą usługa zapisuje w dzienniku akcji, ma czytelną nazwę w historii napraw (`NAZWY_AKCJI` w szablonie strony).

Nazwy akcji są zbierane z kodu usługi: zamknięta lista akcji naprawczych, stałe w argumencie `akcja=` i w kluczu `"akcja"` (także
obie gałęzie wyrażenia warunkowego; odczyt drzewa składni, nie tekstu) oraz nazwy składane z przedrostka i operacji trasy (pliki,
kopie, poczta, asystent, kosz). Miejsca, gdzie nazwa akcji powstaje w czasie działania, są zamkniętą listą: nowe takie miejsce
wymaga dopisania sposobu zbierania jego nazw. Nowa akcja bez nazwy na stronie pokazałaby się w historii jako „Inne działanie”,
więc ten test wymaga dopisania nazwy razem z akcją.
"""

import ast
import re
import unittest
from pathlib import Path

from danaco_diagnostic import akcje, aktualizacje
from danaco_diagnostic.http.trasy import poczta
from danaco_diagnostic.skladanie_interfejsu import zloz_szablon

KATALOG_PAKIETU = Path(akcje.__file__).resolve().parent.parent
SZABLON = KATALOG_PAKIETU.parent / "szablon" / "index.html"
NAZWA = r"[a-z0-9]+(?:-[a-z0-9]+)+"
# Funkcje z nazwą akcji z czasu działania (zamknięta lista; nowe takie miejsce wymaga dopisania sposobu zbierania jego nazw) i źródło ich nazw:
# `akcje.AKCJE`, `aktualizacje.AKCJE_ZADAN`, trasy w `http/trasy/` (wyrażenia regularne niżej) albo odczyt dziennika i pola spoza dziennika
# (reguła Cloudflare, historia). Lista po nazwach funkcji, nie plików: moduły przechodzą w tej iteracji do podpakietów (`domeny/…`) i zmieniają nazwy,
# a skan obejmuje cały pakiet. Dziś leżą w: `akcje/wykonanie.py` (_zapisz), `akcje/zdalnie.py` (przygotuj_zdalnie, wykonaj_zdalnie, odczyt_zdalny),
# `aktualizacje.py` (wykonaj_zadanie),
# `asystent.py` (_propozycja, zapisz_wpisy), `cloudflare_poczta.py` (_regula_widok), `historia_napraw.py` (_zamknij_serie), `historia_sciezki.py`
# (wpisy_dla_sciezki), `http/trasy/` (zmiana_pliku, _punkt_zmiana, przeslij_pobranie, _kosz_zmiana, _dziennik_poczty, _dziennik_asystenta, _dziennik_akcji,
# _config_hooki_zapis) i `domeny/dostepy/akcje.py` (_zastosuj, praca — stałe WDROZ i ZASTOSUJ: kanał podpisany do sąsiada i wpis dziennika z wątku w tle).
FUNKCJE_Z_NAZWA_DYNAMICZNA = frozenset({
    "_zapisz", "przygotuj_zdalnie", "wykonaj_zdalnie", "odczyt_zdalny", "przygotuj", "wykonaj_zadanie", "_propozycja", "zapisz_wpisy", "_regula_widok", "_zamknij_serie",
    "wpisy_dla_sciezki", "zmiana_pliku", "_punkt_zmiana", "przeslij_pobranie", "_kosz_zmiana", "_dziennik_poczty", "_dziennik_asystenta", "_dziennik_akcji",
    "_config_hooki_zapis", "_zastosuj", "praca",
})


def nazwy_na_stronie() -> set[str]:
    tekst = zloz_szablon(SZABLON)
    poczatek = tekst.index("const NAZWY_AKCJI = {")
    blok = tekst[poczatek:tekst.index("\n};", poczatek)]
    return set(re.findall(rf'"({NAZWA})":', blok))


def _stale_wyrazenia(wyrazenie: ast.expr) -> set[str] | None:
    """Wszystkie możliwe wartości wyrażenia złożonego ze stałych i wyrażeń warunkowych; None, gdy wartość powstaje w czasie działania."""
    if isinstance(wyrazenie, ast.Constant) and isinstance(wyrazenie.value, str):
        return {wyrazenie.value}
    if isinstance(wyrazenie, ast.IfExp):
        tak, nie = _stale_wyrazenia(wyrazenie.body), _stale_wyrazenia(wyrazenie.orelse)
        return None if tak is None or nie is None else tak | nie
    return None


def _wyrazenia_akcji(wezel: ast.AST) -> list[ast.expr]:
    if isinstance(wezel, ast.Call):
        return [k.value for k in wezel.keywords if k.arg == "akcja"]
    if isinstance(wezel, ast.Dict):
        return [v for k, v in zip(wezel.keys, wezel.values, strict=True) if isinstance(k, ast.Constant) and k.value == "akcja"]
    return []


def akcje_w_drzewie_skladni() -> tuple[set[str], set[tuple[str, str]]]:
    """Nazwy stałe z argumentów `akcja=` i kluczy `"akcja"` oraz miejsca (plik względem pakietu, najbliższa funkcja) z nazwą z czasu działania;
    skan obejmuje cały pakiet razem z podpakietami (`domeny/…`)."""
    stale: set[str] = set()
    dynamiczne: set[tuple[str, str]] = set()

    def przejdz(wezel: ast.AST, plik: str, funkcja: str) -> None:
        if isinstance(wezel, (ast.FunctionDef, ast.AsyncFunctionDef)):
            funkcja = wezel.name
        for wyrazenie in _wyrazenia_akcji(wezel):
            wartosci = _stale_wyrazenia(wyrazenie)
            if wartosci is None:
                dynamiczne.add((plik, funkcja))
            else:
                stale.update(w for w in wartosci if re.fullmatch(NAZWA, w))
        for dziecko in ast.iter_child_nodes(wezel):
            przejdz(dziecko, plik, funkcja)

    for plik in sorted(KATALOG_PAKIETU.rglob("*.py")):
        przejdz(ast.parse(plik.read_text(encoding="utf-8")), plik.relative_to(KATALOG_PAKIETU).as_posix(), "<moduł>")
    return stale, dynamiczne


def nazwy_w_kodzie() -> set[str]:
    nazwy = set(akcje.AKCJE) | set(aktualizacje.AKCJE_ZADAN.values()) | akcje_w_drzewie_skladni()[0]
    kod_tras = "\n".join(plik.read_text(encoding="utf-8") for plik in sorted((KATALOG_PAKIETU / "http" / "trasy").glob("*.py")))
    nazwy |= {"pliki-" + o for o in re.findall(r'zmiana_pliku\(z, "([a-z-]+)"', kod_tras)}
    nazwy |= {"pliki-" + o for o in re.findall(r'\("/api/pliki/[a-z/]+", "([a-z-]+)", [A-Z_]+, True\)', kod_tras)}
    nazwy |= {"kopie-" + o for o in re.findall(r'\("/api/kopie/punkt/[a-z/]+", "([a-z-]+)", [A-Z_]+\)', kod_tras)}
    nazwy |= {"config-hooki-" + o for o in re.findall(r'"([a-z0-9-]+)"', re.search(r"OPERACJE_HOOKOW = \(([^)]*)\)", kod_tras).group(1))}
    nazwy |= set(re.findall(r'(?:_dziennik_asystenta|_zmiana_asystenta|_kosz_zmiana)\(z, "([a-z-]+)"', kod_tras))
    nazwy |= set(re.findall(r'przeslij_pobranie\(z, [^,]+, "([a-z-]+)"\)', kod_tras))
    nazwy |= {"poczta-" + o for o in (*poczta.OPERACJE_POCZTY_ZMIANY, *poczta.OPERACJE_ODCZYTU_CUDZEJ_POCZTY)}
    nazwy |= {"poczta-cloudflare-" + o for o in poczta.OPERACJE_CLOUDFLARE}
    return nazwy


class TestNazwAkcji(unittest.TestCase):
    def test_kazda_akcja_dziennika_ma_nazwe_na_stronie(self) -> None:
        kod = nazwy_w_kodzie()
        self.assertGreater(len(kod), 60)
        for oczekiwana in ("asystent-polecenie", "sprawdz-dostep", "porzadek-procesow", "uruchom-usluge", "kosz-usun", "pliki-spakuj", "kopie-punkt-montuj"):
            self.assertIn(oczekiwana, kod)
        self.assertEqual(sorted(kod - nazwy_na_stronie()), [])

    def test_akcje_zakladki_danaco_config_maja_nazwy_na_stronie(self) -> None:
        akcje_config = {"config-podglad", "zapisz-konfiguracje-miejsca", "cofnij-zmiane-konfiguracji", "opublikuj-konfiguracje", "wdroz-konfiguracje-miejsca",
                        "wroc-wersje-code-cli", "przypnij-wersje-code-cli"}
        self.assertLessEqual(akcje_config, nazwy_w_kodzie())
        self.assertLessEqual(akcje_config, nazwy_na_stronie())

    def test_nazwa_z_obu_galezi_wyrazenia_warunkowego(self) -> None:
        self.assertTrue({"wylaczenie-serwera", "wlaczenie-serwera"} <= nazwy_w_kodzie())

    def test_miejsca_nazw_dynamicznych_sa_znane(self) -> None:
        dynamiczne = akcje_w_drzewie_skladni()[1]
        self.assertEqual(sorted((plik, funkcja) for plik, funkcja in dynamiczne if funkcja not in FUNKCJE_Z_NAZWA_DYNAMICZNA), [])
        self.assertIn(("domeny/dostepy/akcje.py", "_zastosuj"), dynamiczne, "skan obejmuje podpakiety domen")

    def test_nazwy_z_przeniesionych_modulow_sa_zbierane(self) -> None:
        self.assertTrue({"dodanie-serwera", "usuniecie-serwera"} <= nazwy_w_kodzie(), "moduł w `domeny/serwery/` jest skanowany")


if __name__ == "__main__":
    unittest.main()
