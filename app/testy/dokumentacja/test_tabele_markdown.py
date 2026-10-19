"""Kształt tabel Markdown w dokumentach pakietu dokumentacji: każdy wiersz tabeli ma tyle komórek, ile jej nagłówek.

Liczenie jak na GitHubie: znak `|` dzieli komórki także wewnątrz fragmentu kodu, chyba że poprzedza go ukośnik (`\\|`). Wiersz z nadmiarową
komórką rozsypuje tabelę przy wyświetlaniu. Sprawdzane są dokumenty, które edytuje pakiet dokumentacji: README korzenia, `app/` i `data/`,
dokumenty tematyczne w `dokumentacja/`, README w `dokumentacja/**`, opisy w `narzedzia/` i w tym katalogu testów."""

import unittest
from pathlib import Path

from . import KORZEN_REPOZYTORIUM

POMIJANE = frozenset({".git", "node_modules", "__pycache__", ".ruff_cache"})


def dokumenty() -> list[Path]:
    wynik = [KORZEN_REPOZYTORIUM / "README.md", KORZEN_REPOZYTORIUM / "app" / "README.md", KORZEN_REPOZYTORIUM / "data" / "README.md"]
    wynik += sorted((KORZEN_REPOZYTORIUM / "dokumentacja").glob("*.md"))
    wynik += sorted(p for p in (KORZEN_REPOZYTORIUM / "dokumentacja").rglob("README.md") if not POMIJANE & set(p.parts))
    wynik += sorted(p for p in (KORZEN_REPOZYTORIUM / "narzedzia").rglob("*.md") if not POMIJANE & set(p.parts))
    wynik.append(KORZEN_REPOZYTORIUM / "app" / "testy" / "dokumentacja" / "README.md")
    return list(dict.fromkeys(wynik))


def liczba_komorek(wiersz: str) -> int:
    return len(wiersz.replace("\\|", "\x01").strip().strip("|").split("|"))


def niezgodne_wiersze(tekst: str) -> list[tuple[int, int, int]]:
    """Trójki (numer wiersza, liczba komórek, liczba komórek nagłówka) dla wierszy tabeli o innej szerokości niż jej nagłówek (poza blokami kodu)."""
    wynik: list[tuple[int, int, int]] = []
    w_kodzie = False
    w_tabeli = False
    szerokosc = 0
    for numer, wiersz in enumerate(tekst.splitlines(), start=1):
        if wiersz.lstrip().startswith(("```", "~~~")):
            w_kodzie = not w_kodzie
        if w_kodzie:
            continue
        if wiersz.startswith("|"):
            komorek = liczba_komorek(wiersz)
            if not w_tabeli:
                w_tabeli, szerokosc = True, komorek
            elif komorek != szerokosc:
                wynik.append((numer, komorek, szerokosc))
        else:
            w_tabeli = False
    return wynik


class TestKsztaltuTabel(unittest.TestCase):
    def test_wykrywa_nadmiarowa_komorke_i_ucieczke_pionowej_kreski(self) -> None:
        tekst = "| a | b |\n|---|---|\n| `x|y` | 1 |\n| `x\\|y` | 2 |\n\n```\n| nie | tabela | wiersz |\n```\n"
        self.assertEqual(niezgodne_wiersze(tekst), [(3, 3, 2)])

    def test_tabele_w_dokumentach_maja_stala_szerokosc(self) -> None:
        pliki = dokumenty()
        self.assertGreater(len(pliki), 25)
        problemy = [
            f"{p.relative_to(KORZEN_REPOZYTORIUM).as_posix()}:{n}: {k} komórek zamiast {s}"
            for p in pliki
            for n, k, s in niezgodne_wiersze(p.read_text(encoding="utf-8"))
        ]
        self.assertEqual(problemy, [], "Wiersze tabel o innej szerokości niż nagłówek:\n" + "\n".join(problemy))


if __name__ == "__main__":
    unittest.main()
