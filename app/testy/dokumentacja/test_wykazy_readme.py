"""Wykazy w README zgodne z katalogami (plan naprawy §2.10, ustalenie A10-37): tabela „Wykaz” wymienia dokładnie to, co leży w katalogu, kolumna
„Kto tworzy” mówi „administrator” (nie „admin”), a mapa dokumentów w README korzenia obejmuje każdy dokument z `dokumentacja/`.

Wykaz zgodny z katalogiem sprawdzany jest w każdym README repozytorium poza `docs/` (archiwum raportów) i katalogami pakietów zewnętrznych; wyjątek
to README, których wykaz opisuje pliki powstające na serwerem (`data/`, `data/kontrole/`, `logs/`) — dla nich sprawdzana jest tylko kolumna „Kto tworzy”.
Mapa dokumentów w README korzenia obejmuje każdy dokument z `dokumentacja/`."""

import re
import unittest
from pathlib import Path

from . import KORZEN_REPOZYTORIUM

POMIJANE = frozenset({".git", ".ruff_cache", "__pycache__", "node_modules", ".DS_Store"})
# Katalogi, których README nie podlegają sprawdzeniu wykazu: pakiety zewnętrzne (`zrodlo/`) i archiwum raportów audytu (`docs/`, do przeniesienia w fali 3).
POMIJANE_README = frozenset({"zrodlo", "docs"})
README_WOBEC_KATALOGU = (
    "README.md", "app/README.md", "narzedzia/README.md", "narzedzia/dokumentacja/README.md", "app/testy/dokumentacja/README.md",
)
# Wykaz opisuje pliki powstające na serwerze (dane usługi, wyniki monitorów, dziennik akcji), których nie ma w repozytorium.
README_TYLKO_KTO_TWORZY = ("data/README.md", "data/kontrole/README.md", "logs/README.md")
# Wpisy wykazu, które opisują coś spoza katalogu albo plik powstający dopiero na serwerze.
WYJATKI_WYKAZU: dict[str, frozenset[str]] = {
    "README.md": frozenset({"index.html"}),
    "app/README.md": frozenset({"../pyproject.toml", "WERSJA"}),
}
# Dokumenty, których nie wymienia mapa dokumentów w README korzenia (mapa obejmuje wszystko poza samym wykazem).
POZA_MAPA: frozenset[str] = frozenset({"dokumentacja/README.md"})


def czytaj(sciezka: str) -> str:
    return (KORZEN_REPOZYTORIUM / sciezka).read_text(encoding="utf-8")


def wiersze_wykazu(tekst: str) -> list[list[str]] | None:
    """Wiersze tabeli z sekcji „## Wykaz” (komórki bez znaków `|` brzegowych); None, gdy README nie ma tej sekcji."""
    wiersze = tekst.splitlines()
    if "## Wykaz" not in wiersze:
        return None
    wynik: list[list[str]] = []
    for wiersz in wiersze[wiersze.index("## Wykaz") + 1:]:
        if wiersz.startswith("## "):
            break
        if not wiersz.startswith("|") or wiersz.startswith("|---") or wiersz.startswith("| Plik"):
            continue
        wynik.append([komorka.strip() for komorka in wiersz.strip().strip("|").split("|")])
    return wynik


def nazwy_wykazu(wiersze: list[list[str]]) -> list[str]:
    """Nazwy plików i katalogów z pierwszej kolumny (w znakach `` ` ``; końcowy `/` katalogu odcięty)."""
    return [nazwa.rstrip("/") for wiersz in wiersze for nazwa in re.findall(r"`([^`]+)`", wiersz[0])]


def zawartosc_katalogu(katalog: Path) -> set[str]:
    return {p.name for p in katalog.iterdir() if p.name not in POMIJANE}


def readme_repozytorium() -> list[str]:
    """Ścieżki wszystkich `README.md` repozytorium, których wykaz ma być zgodny z katalogiem (bez `docs/`, pakietów zewnętrznych i README z plikami serwera)."""
    wynik = []
    for p in KORZEN_REPOZYTORIUM.rglob("README.md"):
        czesci = p.relative_to(KORZEN_REPOZYTORIUM).parts
        if (POMIJANE | POMIJANE_README) & set(czesci[:-1]):
            continue
        sciezka = "/".join(czesci)
        if sciezka not in README_TYLKO_KTO_TWORZY:
            wynik.append(sciezka)
    return sorted(wynik)


def readme_dokumentacji() -> list[str]:
    return sorted(p.relative_to(KORZEN_REPOZYTORIUM).as_posix() for p in (KORZEN_REPOZYTORIUM / "dokumentacja").rglob("README.md") if not POMIJANE & set(p.parts))


def problemy_wykazu(sciezka_readme: str, wyjatki: frozenset[str] = frozenset()) -> list[str]:
    """Różnice między wykazem README a zawartością jego katalogu (pliki i katalogi bezpośrednio w nim)."""
    wiersze = wiersze_wykazu(czytaj(sciezka_readme))
    if wiersze is None:
        return [f"{sciezka_readme}: brak sekcji „## Wykaz”"]
    wpisy = nazwy_wykazu(wiersze)
    katalog = (KORZEN_REPOZYTORIUM / sciezka_readme).parent
    istniejace = zawartosc_katalogu(katalog)
    problemy = [f"{sciezka_readme}: brak w wykazie: {nazwa}" for nazwa in sorted(istniejace - set(wpisy))]
    problemy += [f"{sciezka_readme}: wykaz wymienia nieistniejące: {nazwa}" for nazwa in sorted(set(wpisy) - istniejace - wyjatki)]
    powtorzone = sorted({n for n in wpisy if wpisy.count(n) > 1})
    return problemy + [f"{sciezka_readme}: powtórzony wpis wykazu: {nazwa}" for nazwa in powtorzone]


def problemy_kto_tworzy(sciezka_readme: str) -> list[str]:
    wiersze = wiersze_wykazu(czytaj(sciezka_readme)) or []
    return [
        f"{sciezka_readme}: w kolumnie „Kto tworzy” stoi „admin” zamiast „administrator”: {wiersz[0]}"
        for wiersz in wiersze
        if len(wiersz) >= 3 and re.search(r"\badmin\b", wiersz[2])
    ]


class TestParsowania(unittest.TestCase):
    def test_wykaz_i_nazwy(self) -> None:
        tekst = "# X\n## Wykaz\n| Plik/katalog | Rola | Kto tworzy | Trwały |\n|---|---|---|---|\n| `a.md`, `b/` | r | administrator | tak |\n| `c.py` | r | admin | nie |\n## Sprzątanie\n| `d` | x |\n"
        wiersze = wiersze_wykazu(tekst)
        self.assertEqual(nazwy_wykazu(wiersze), ["a.md", "b", "c.py"])
        self.assertIsNone(wiersze_wykazu("# X\n## Cel\n"))

    def test_admin_w_kolumnie_kto_tworzy_to_problem_a_administrator_nie(self) -> None:
        self.assertIsNotNone(re.search(r"\badmin\b", "admin (sesja 1)"))
        self.assertIsNone(re.search(r"\badmin\b", "administrator (sesja 1)"))


class TestWykazowREADME(unittest.TestCase):
    def test_wykaz_jest_zgodny_z_katalogiem(self) -> None:
        problemy: list[str] = []
        for readme in sorted({*README_WOBEC_KATALOGU, *readme_dokumentacji()}):
            problemy += problemy_wykazu(readme, WYJATKI_WYKAZU.get(readme, frozenset()))
        self.assertEqual(problemy, [], "Wykaz README niezgodny z katalogiem:\n" + "\n".join(problemy))

    def test_kazde_readme_repozytorium_ma_wykaz_zgodny_z_katalogiem(self) -> None:
        """Uogólnienie (A10-37): także README katalogów kodu, testów i komponentów wymieniają dokładnie to, co leży w ich katalogu."""
        readme = readme_repozytorium()
        self.assertGreater(len(readme), 200)
        problemy: list[str] = []
        for sciezka in readme:
            problemy += problemy_wykazu(sciezka, WYJATKI_WYKAZU.get(sciezka, frozenset()))
        self.assertEqual(problemy, [], "Wykaz README niezgodny z katalogiem:\n" + "\n".join(problemy))

    def test_kolumna_kto_tworzy_mowi_administrator(self) -> None:
        problemy: list[str] = []
        for readme in (*README_WOBEC_KATALOGU, *README_TYLKO_KTO_TWORZY, *readme_dokumentacji()):
            problemy += problemy_kto_tworzy(readme)
        self.assertEqual(problemy, [], "\n".join(problemy))

    def test_dokumentacja_ma_readme_katalogow_z_dokumentami(self) -> None:
        readme = readme_dokumentacji()
        self.assertIn("dokumentacja/README.md", readme)
        self.assertGreater(len(readme), 5)


class TestMapyDokumentow(unittest.TestCase):
    def test_readme_korzenia_odsyla_do_kazdego_dokumentu_dokumentacji(self) -> None:
        tekst = czytaj("README.md")
        dokumenty = [p.relative_to(KORZEN_REPOZYTORIUM).as_posix() for p in sorted((KORZEN_REPOZYTORIUM / "dokumentacja").glob("*.md"))]
        dokumenty += [f"dokumentacja/{p.name}/README.md" for p in sorted((KORZEN_REPOZYTORIUM / "dokumentacja").iterdir()) if p.is_dir() and (p / "README.md").is_file()]
        brak = [d for d in dokumenty if d not in POZA_MAPA and f"]({d})" not in tekst]
        self.assertGreater(len(dokumenty), 20)
        self.assertEqual(brak, [], "Dokument bez wiersza w mapie dokumentów README korzenia")

    def test_dokumentacja_readme_wymienia_kazdy_dokument(self) -> None:
        nazwy = set(nazwy_wykazu(wiersze_wykazu(czytaj("dokumentacja/README.md")) or []))
        dokumenty = {p.name for p in (KORZEN_REPOZYTORIUM / "dokumentacja").iterdir() if p.name not in POMIJANE}
        self.assertEqual(sorted(dokumenty - nazwy), [])


if __name__ == "__main__":
    unittest.main()
