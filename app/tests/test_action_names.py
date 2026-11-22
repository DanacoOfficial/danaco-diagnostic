# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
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

from danaco_diagnostic import actions, updates, server
from danaco_diagnostic.interface_assembly import zloz_szablon

KATALOG_PAKIETU = Path(actions.__file__).resolve().parent
SZABLON = KATALOG_PAKIETU.parent / "template" / "index.html"
NAZWA = r"[a-z0-9]+(?:[.-][a-z0-9]+)+"
# Miejsca z nazwą akcji z czasu działania i źródło ich nazw: `akcje.AKCJE`, `aktualizacje.AKCJE_ZADAN`, trasy w `server.py`
# (wyrażenia regularne niżej) albo odczyt dziennika i pola spoza dziennika (reguła Cloudflare, historia).
MIEJSCA_NAZW_DYNAMICZNYCH = frozenset({
    ("actions.py", "_zapisz"), ("actions.py", "_przygotuj_zdalnie"), ("actions.py", "_wykonaj_zdalnie"), ("actions.py", "przygotuj"),
    ("updates.py", "wykonaj_zadanie"), ("assistant.py", "_propozycja"), ("assistant.py", "zapisz_wpisy"),
    ("cloudflare_mail.py", "_regula_widok"), ("repair_history.py", "_zamknij_serie"), ("path_history.py", "wpisy_dla_sciezki"),
    ("server.py", "_pliki_zmiana"), ("server.py", "_punkt_zmiana"), ("server.py", "_przeslij_pobranie"), ("server.py", "_kosz_zmiana"),
    ("server.py", "_dziennik_poczty"), ("server.py", "_dziennik_asystenta"), ("server.py", "_dziennik_akcji"), ("server.py", "_config_hooki_zapis"),
    # Zastosowanie dostępów: stałe WDROZ i ZASTOSUJ modułu (kanał podpisany do drugiego serwera i wpis dziennika z wątku w tle).
    ("accesses_actions.py", "_zastosuj"), ("accesses_actions.py", "praca"),
    # Drukarka: wpis o końcu zadania w tle (kopia, przywrócenie) z nazwą akcji, która je uruchomiła (`printer_actions.AKCJE`).
    ("printer_actions.py", "_audit_task"),
    # Git: wpis historii czynności (`git_journal`) ma własny rodzaj czynności (commit, merge, push…), a nie nazwę akcji panelu (`git_actions.AKCJE`).
    ("git_actions.py", "_journal"),
    # Kolejka napraw: zdarzenia dziennika z akcją pozycji, akcja cofająca zapisana w pozycji i przebieg odtworzony z pozycji (nazwy akcji istniejących).
    ("repair_queue.py", "_zdarzenie"), ("repair_queue_actions.py", "_cofnij"), ("repair_queue_actions.py", "porazka"), ("repair_verification.py", "przebieg_z_pozycji"),
    # Chmura: wpis historii zmian DNS z nazwą akcji z czasu działania i akcja odwrotna zbudowana z wpisu (nazwy są w `cloud_dns.ACTION_*`, a lista w `cloud_dns_actions.AKCJE`).
    ("cloud_dns_actions.py", "wykonaj"), ("cloud_dns.py", "inverse"),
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
    """Nazwy stałe z argumentów `akcja=` i kluczy `"akcja"` oraz miejsca (plik, najbliższa funkcja) z nazwą z czasu działania."""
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

    for plik in sorted(KATALOG_PAKIETU.glob("*.py")):
        przejdz(ast.parse(plik.read_text(encoding="utf-8")), plik.name, "<moduł>")
    return stale, dynamiczne


def nazwy_w_kodzie() -> set[str]:
    nazwy = set(actions.AKCJE) | set(updates.AKCJE_ZADAN.values()) | akcje_w_drzewie_skladni()[0]
    kod_serwera = Path(server.__file__).read_text(encoding="utf-8")
    nazwy |= {"pliki-" + o for o in re.findall(r'_pliki_zmiana\("([a-z-]+)"', kod_serwera)}
    nazwy |= {"pliki-" + o for o in re.findall(r'partial\(self\._pliki_wpis, "([a-z-]+)", [A-Z_]+, True\)', kod_serwera)}
    nazwy |= {"kopie-" + o for o in re.findall(r'partial\(self\._punkt_zmiana, "([a-z-]+)"', kod_serwera)}
    nazwy |= {"config-hooki-" + o for o in re.findall(r'partial\(self\._config_hooki_zapis, "([a-z0-9-]+)"', kod_serwera)}
    nazwy |= set(re.findall(r'(?:_dziennik_asystenta|_zmiana_asystenta|_kosz_zmiana)\("([a-z-]+)"', kod_serwera))
    nazwy |= set(re.findall(r'_przeslij_pobranie\([^,]+, "([a-z-]+)"\)', kod_serwera))
    nazwy |= {"poczta-" + o for o in (*server.OPERACJE_POCZTY_ZMIANY, *server.OPERACJE_ODCZYTU_CUDZEJ_POCZTY)}
    nazwy |= {"poczta-cloudflare-" + o for o in server.OPERACJE_CLOUDFLARE}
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
        self.assertEqual(sorted(akcje_w_drzewie_skladni()[1] - MIEJSCA_NAZW_DYNAMICZNYCH), [])


if __name__ == "__main__":
    unittest.main()
