"""README każdego katalogu (plan naprawy §2.10, projekt architektury rozdz. E.2): plik `README.md` z nagłówkami „Cel”, „Kto korzysta”,
„Wykaz” i „Sprzątanie”. Dotyczy katalogów repozytorium z plikami (śledzonymi albo nowymi, niepomijanymi przez `.gitignore`), poza
`__pycache__`, `node_modules`, `.git` i `zrodlo/` (pakiety zewnętrzne). Dzisiejsze braki są zamrożone poniżej: lista ma tylko maleć (zapadka).
Bez repozytorium git (kopia samego kodu) testy tej grupy są pomijane."""

import subprocess
import unittest
from pathlib import Path

REPOZYTORIUM = Path(__file__).resolve().parents[3]
NAGLOWKI = ("## Cel", "## Kto korzysta", "## Wykaz", "## Sprzątanie")
POMIJANE_KATALOGI = frozenset({"__pycache__", "node_modules", ".git", ".ruff_cache", "zrodlo"})
# Katalogi bez kompletnego README po fali 1: `app/testy/modele_js` (README założy relokacja testów w fali 3, W21) i `docs/` (archiwizacja
# w fali 3, W23). Komponenty `config-zmienne-danaco` i `uwierzytelnienia` mają już komplet, więc zniknęły z listy.
BRAKI_ZAMROZONE = frozenset({
    "app/testy/modele_js",
    "docs",
    "docs/audyt-2026-10-18",
    "docs/audyt-2026-10-18/P1-pakiety",
    "docs/audyt-2026-10-18/P2-raporty",
})


def pliki_repozytorium() -> list[str] | None:
    """Ścieżki plików repozytorium (śledzone i nowe nieignorowane); None, gdy nie ma repozytorium git albo programu `git`."""
    try:
        wynik = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=REPOZYTORIUM, capture_output=True, text=True, check=False)
    except OSError:
        return None
    return wynik.stdout.splitlines() if wynik.returncode == 0 else None


def katalogi_z_plikami(pliki: list[str]) -> set[str]:
    katalogi: set[str] = set()
    for sciezka in pliki:
        czesci = Path(sciezka).parts[:-1]
        if POMIJANE_KATALOGI & set(czesci):
            continue
        katalogi.update("/".join(czesci[:i]) for i in range(1, len(czesci) + 1))
    return katalogi


def problem_readme(katalog: str) -> str | None:
    """Opis braku (nieobecny plik albo brakujące nagłówki); None, gdy README jest kompletne."""
    plik = REPOZYTORIUM / katalog / "README.md"
    if not plik.is_file():
        return "brak README.md"
    wiersze = plik.read_text(encoding="utf-8").splitlines()
    brakujace = [n for n in NAGLOWKI if n not in wiersze]
    return "brakuje nagłówków: " + ", ".join(brakujace) if brakujace else None


class TestReadmeKatalogow(unittest.TestCase):
    def setUp(self) -> None:
        self.pliki = pliki_repozytorium()
        if self.pliki is None:
            self.skipTest("Brak repozytorium git (albo programu git), więc nie wiadomo, które katalogi należą do repozytorium.")

    def test_kazdy_katalog_ma_kompletne_readme_poza_zamrozonymi_brakami(self) -> None:
        braki = {k: p for k in sorted(katalogi_z_plikami(self.pliki)) if (p := problem_readme(k))}
        nowe = sorted(f"{k}: {p}" for k, p in braki.items() if k not in BRAKI_ZAMROZONE)
        self.assertEqual(nowe, [], "Katalog bez kompletnego README (Cel / Kto korzysta / Wykaz / Sprzątanie):\n" + "\n".join(nowe))

    def test_zamrozone_braki_to_katalogi_repozytorium(self) -> None:
        katalogi = katalogi_z_plikami(self.pliki)
        for katalog in sorted(BRAKI_ZAMROZONE):
            with self.subTest(katalog=katalog):
                if katalog in katalogi:  # katalog mógł zniknąć po przeniesieniu — wtedy wpis jest zbędny, ale nie przeszkadza
                    self.assertIsNotNone(problem_readme(katalog), "README jest już kompletne — usuń katalog z BRAKI_ZAMROZONE")

    def test_nowe_katalogi_pakietu_z_pliku_tego_pakietu_maja_readme(self) -> None:
        for katalog in ("app/danaco_diagnostic/rdzen", "app/danaco_diagnostic/ustawienia", "app/danaco_diagnostic/wspolne", "app/testy/architektura",
                        "app/testy/kontraktowe", "app/testy/pomoce", "narzedzia", "narzedzia/architektura"):
            with self.subTest(katalog=katalog):
                self.assertIsNone(problem_readme(katalog))

    def test_rozpoznawanie_naglowkow_i_pomijanych_katalogow(self) -> None:
        self.assertEqual(katalogi_z_plikami(["a/b/c.py", "a/__pycache__/x.pyc", "n/node_modules/p/i.js", "z/zrodlo/k/f.md", "plik.md"]), {"a", "a/b"})


if __name__ == "__main__":
    unittest.main()
