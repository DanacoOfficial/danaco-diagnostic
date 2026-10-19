"""Odsyłacze względne w dokumentach Markdown repozytorium (poza `docs/`, które jest archiwum): `[tekst](ścieżka#kotwica)` wskazuje istniejący
plik albo katalog, a kotwica — istniejący nagłówek dokumentu docelowego (kotwice jak na GitHubie: małe litery, bez znaków interpunkcyjnych,
spacje zamienione na myślniki, powtórzone nagłówki z przyrostkiem `-1`, `-2`).

Pomijane są odsyłacze z adresem (`https:`, `mailto:`), odsyłacze wewnątrz bloków i fragmentów kodu oraz dokumenty, których treści pakiet
dokumentacji nie zmienia (`ZAMROZONE_DOKUMENTY`, decyzja D-48: dane i raporty Code CLI zostają bez zmian). Lista tych dokumentów
ma tylko maleć: odsyłacz zepsuty w innym dokumencie jest błędem testu.
"""

import re
import unittest
from pathlib import Path

from . import KORZEN_REPOZYTORIUM

POMIJANE_KATALOGI = frozenset({".git", "node_modules", "__pycache__", ".ruff_cache", "zrodlo"})
KATALOGI_ARCHIWUM = frozenset({"docs"})  # archiwum audytów: raporty odwołują się do stanu sprzed zmian
ZAMROZONE_DOKUMENTY: frozenset[str] = frozenset()  # uzupełniane tylko dla dokumentów, których nikt nie edytuje (patrz opis modułu)

WZOR_OGRODZENIA = re.compile(r"^\s*(```|~~~)")
WZOR_NAGLOWKA = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
WZOR_ODSYLACZA = re.compile(r"(?<!\!)\[(?P<tekst>[^\]\n]*)\]\((?P<cel>[^)\s]+)(?:\s+\"[^\"]*\")?\)")
WZOR_KODU_W_WIERSZU = re.compile(r"`[^`\n]*`")
WZOR_ZNACZNIKA_HTML = re.compile(r"<[^>\n]+>")
WZOR_ODSYLACZA_W_NAGLOWKU = re.compile(r"\[([^\]]*)\]\([^)]*\)")


def kotwica(tekst_naglowka: str) -> str:
    """Kotwica nagłówka według GitHuba: znaczniki Markdown znikają, litery (także polskie) i cyfry zostają, spacje stają się myślnikami."""
    tekst = WZOR_ODSYLACZA_W_NAGLOWKU.sub(r"\1", tekst_naglowka)
    tekst = WZOR_ZNACZNIKA_HTML.sub("", tekst)
    tekst = tekst.replace("`", "").replace("*", "").lower()
    tekst = re.sub(r"[^\w\s-]", "", tekst)
    return tekst.strip().replace(" ", "-")


def wiersze_poza_kodem(tekst: str) -> list[tuple[int, str]]:
    """Wiersze dokumentu (numer od 1) bez bloków kodu ogrodzonych ``` albo ~~~ i bez komentarzy HTML."""
    wynik: list[tuple[int, str]] = []
    w_bloku = False
    w_komentarzu = False
    for numer, wiersz in enumerate(tekst.splitlines(), start=1):
        if WZOR_OGRODZENIA.match(wiersz):
            w_bloku = not w_bloku
            continue
        if w_bloku:
            continue
        if w_komentarzu:
            if "-->" in wiersz:
                w_komentarzu = False
            continue
        if "<!--" in wiersz and "-->" not in wiersz:
            w_komentarzu = True
            continue
        wynik.append((numer, wiersz))
    return wynik


def naglowki_dokumentu(tekst: str) -> set[str]:
    """Kotwice wszystkich nagłówków dokumentu (z przyrostkami powtórzeń jak na GitHubie)."""
    liczniki: dict[str, int] = {}
    wynik: set[str] = set()
    for _, wiersz in wiersze_poza_kodem(tekst):
        dopasowanie = WZOR_NAGLOWKA.match(wiersz)
        if not dopasowanie:
            continue
        podstawa = kotwica(dopasowanie.group(2))
        n = liczniki.get(podstawa, 0)
        liczniki[podstawa] = n + 1
        wynik.add(podstawa if n == 0 else f"{podstawa}-{n}")
    return wynik


def odsylacze_dokumentu(tekst: str) -> list[tuple[int, str]]:
    """Pary (numer wiersza, cel) odsyłaczy `[…](cel)` poza kodem; cele z adresem (`https:`, `mailto:`) są pomijane."""
    wynik: list[tuple[int, str]] = []
    for numer, wiersz in wiersze_poza_kodem(tekst):
        for dopasowanie in WZOR_ODSYLACZA.finditer(WZOR_KODU_W_WIERSZU.sub("", wiersz)):
            cel = dopasowanie.group("cel")
            if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", cel):
                continue
            wynik.append((numer, cel))
    return wynik


def dokumenty_markdown(korzen: Path) -> list[Path]:
    wynik: list[Path] = []
    for sciezka in sorted(korzen.rglob("*.md")):
        wzgledna = sciezka.relative_to(korzen)
        if POMIJANE_KATALOGI & set(wzgledna.parts) or wzgledna.parts[0] in KATALOGI_ARCHIWUM:
            continue
        wynik.append(sciezka)
    return wynik


def problemy_odsylaczy(korzen: Path, dokumenty: list[Path] | None = None, zamrozone: frozenset[str] = ZAMROZONE_DOKUMENTY) -> list[str]:
    """Opisy zepsutych odsyłaczy: brak pliku albo katalogu docelowego, brak nagłówka w dokumencie docelowym."""
    kotwice: dict[Path, set[str]] = {}
    problemy: list[str] = []
    for dokument in dokumenty if dokumenty is not None else dokumenty_markdown(korzen):
        wzgledna = dokument.relative_to(korzen).as_posix()
        if wzgledna in zamrozone:
            continue
        for numer, cel in odsylacze_dokumentu(dokument.read_text(encoding="utf-8")):
            sciezka_celu, _, kotwica_celu = cel.partition("#")
            docelowy = dokument if not sciezka_celu else (dokument.parent / sciezka_celu).resolve()
            if sciezka_celu and not docelowy.exists():
                problemy.append(f"{wzgledna}:{numer}: brak pliku {sciezka_celu}")
                continue
            if kotwica_celu and docelowy.is_file() and docelowy.suffix == ".md":
                if docelowy not in kotwice:
                    kotwice[docelowy] = naglowki_dokumentu(docelowy.read_text(encoding="utf-8"))
                if kotwica_celu not in kotwice[docelowy]:
                    problemy.append(f"{wzgledna}:{numer}: brak nagłówka #{kotwica_celu} w {docelowy.relative_to(korzen).as_posix()}")
    return problemy


class TestKotwic(unittest.TestCase):
    def test_kotwica_jak_na_githubie(self) -> None:
        self.assertEqual(kotwica("Hasło, logowanie i profil"), "hasło-logowanie-i-profil")
        self.assertEqual(kotwica("Pakiety strony (`/api/pakiet`)"), "pakiety-strony-apipakiet")
        self.assertEqual(kotwica("Wejście z Caddy"), "wejście-z-caddy")
        self.assertEqual(kotwica("Zmienne_środowiska i **tryb**"), "zmienne_środowiska-i-tryb")
        self.assertEqual(kotwica("Zob. [Akcje](akcje.md) — dalej"), "zob-akcje--dalej")

    def test_powtorzone_naglowki_dostaja_przyrostek(self) -> None:
        self.assertEqual(naglowki_dokumentu("# A\n## Dane\n## Dane\n## Dane\n"), {"a", "dane", "dane-1", "dane-2"})

    def test_naglowki_i_odsylacze_w_blokach_kodu_sa_pomijane(self) -> None:
        tekst = "# A\n```sh\n# nie nagłówek\n[x](brak.md)\n```\n<!-- [y](brak.md)\n# komentarz -->\nTekst z `[z](brak.md)` i [ok](#a).\n"
        self.assertEqual(naglowki_dokumentu(tekst), {"a"})
        self.assertEqual(odsylacze_dokumentu(tekst), [(8, "#a")])

    def test_odsylacze_z_adresem_sa_pomijane(self) -> None:
        self.assertEqual(odsylacze_dokumentu("[a](https://example.org/x#y) [b](mailto:a@b.pl) [c](dok.md#sekcja)"), [(1, "dok.md#sekcja")])


class TestOdsylaczy(unittest.TestCase):
    def test_wykrywa_brak_pliku_i_brak_naglowka(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory(prefix="odsylacze-") as katalog:
            korzen = Path(katalog)
            (korzen / "dok").mkdir()
            (korzen / "dok" / "a.md").write_text("# A\n## Część\nZob. [b](b.md#cel) [c](b.md#brak) [d](nie-ma.md) [e](#część) [f](../dok/)\n", encoding="utf-8")
            (korzen / "dok" / "b.md").write_text("# B\n## Cel\n", encoding="utf-8")
            self.assertEqual(
                problemy_odsylaczy(korzen),
                ["dok/a.md:3: brak nagłówka #brak w dok/b.md", "dok/a.md:3: brak pliku nie-ma.md"],
            )

    def test_zamrozony_dokument_nie_jest_sprawdzany(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory(prefix="odsylacze-") as katalog:
            korzen = Path(katalog)
            (korzen / "a.md").write_text("[x](brak.md)\n", encoding="utf-8")
            self.assertEqual(problemy_odsylaczy(korzen, zamrozone=frozenset({"a.md"})), [])

    def test_wszystkie_odsylacze_dokumentow_wskazuja_istniejace_pliki_i_naglowki(self) -> None:
        dokumenty = dokumenty_markdown(KORZEN_REPOZYTORIUM)
        self.assertGreater(len(dokumenty), 30)
        problemy = problemy_odsylaczy(KORZEN_REPOZYTORIUM, dokumenty)
        self.assertEqual(problemy, [], "Zepsute odsyłacze w dokumentach:\n" + "\n".join(problemy))


if __name__ == "__main__":
    unittest.main()
