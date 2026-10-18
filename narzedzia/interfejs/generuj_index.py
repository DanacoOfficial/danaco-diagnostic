"""Generator wpisów montujących `index.html` z `manifest.json`.

Między znacznikami `<!-- arkusze: generowane z manifest.json -->` … `<!-- /arkusze -->` wpisuje wiersze `<link rel="stylesheet">`,
a między `<!-- moduly: generowane z manifest.json -->` … `<!-- /moduly -->` wiersze `<script type="module">` — w kolejności z manifestu,
po rozwiązaniu nazw komponentów na pliki (komponent bez arkusza albo modułu jest pomijany). Wygenerowany `index.html` jest zatwierdzany
w repozytorium, więc walidator interfejsu, przeglądarka otwierająca szablon wprost i narzędzie zrzutów widzą zwykły plik; test
`testy/kontraktowe/test_index_z_manifestu.py` pilnuje, żeby plik równał się wynikowi generatora.

Użycie (z korzenia repozytorium): `python3 -m narzedzia.interfejs.generuj_index` (zapisuje `app/szablon/index.html`),
`python3 -m narzedzia.interfejs.generuj_index --sprawdz` (tylko porównuje; kod wyjścia 1 przy różnicy), `--katalog <szablon>` dla innego katalogu szablonu.
"""

import argparse
import re
import sys
from pathlib import Path

KORZEN_REPOZYTORIUM = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KORZEN_REPOZYTORIUM / "app"))

from danaco_diagnostic.interfejs import manifest as manifest_interfejsu  # noqa: E402 — pakiet programu leży w app/, poza katalogiem narzędzi

KATALOG_SZABLONU = KORZEN_REPOZYTORIUM / "app" / "szablon"
NAZWA_INDEKSU = "index.html"
ZNACZNIKI = {
    "arkusze": ("<!-- arkusze: generowane z manifest.json -->", "<!-- /arkusze -->"),
    "moduly": ("<!-- moduly: generowane z manifest.json -->", "<!-- /moduly -->"),
}


class BladGenerowania(ValueError):
    pass


def wiersze_arkuszy(sciezki: tuple[str, ...]) -> list[str]:
    return [f'<link rel="stylesheet" href="{sciezka}">' for sciezka in sciezki]


def wiersze_modulow(sciezki: tuple[str, ...]) -> list[str]:
    return [f'<script type="module" src="{sciezka}"></script>' for sciezka in sciezki]


def wstaw_blok(tekst: str, nazwa: str, wiersze: list[str]) -> str:
    """Zastępuje treść między znacznikami bloku `nazwa` podanymi wierszami (znaczniki zostają, każdy wiersz osobno)."""
    poczatek, koniec = ZNACZNIKI[nazwa]
    wzorzec = re.compile(re.escape(poczatek) + r"\n(.*?)" + re.escape(koniec) + r"\n", re.DOTALL)
    dopasowania = list(wzorzec.finditer(tekst))
    if len(dopasowania) != 1:
        raise BladGenerowania(f"{NAZWA_INDEKSU}: znaczniki bloku „{nazwa}” występują {len(dopasowania)} razy zamiast raz.")
    blok = poczatek + "\n" + "".join(w + "\n" for w in wiersze) + koniec + "\n"
    return tekst[:dopasowania[0].start()] + blok + tekst[dopasowania[0].end():]


def wygeneruj(katalog_szablonu: Path) -> str:
    """Treść `index.html` z blokami arkuszy i modułów wypełnionymi według manifestu (reszta pliku bez zmian)."""
    rozwiazany = manifest_interfejsu.rozwiaz(katalog_szablonu)
    tekst = (katalog_szablonu / NAZWA_INDEKSU).read_text(encoding="utf-8")
    tekst = wstaw_blok(tekst, "arkusze", wiersze_arkuszy(rozwiazany.arkusze))
    return wstaw_blok(tekst, "moduly", wiersze_modulow(rozwiazany.moduly))


def main(argumenty: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python3 -m narzedzia.interfejs.generuj_index", description="Wpisy arkuszy i modułów index.html z manifest.json.")
    parser.add_argument("--sprawdz", action="store_true", help="tylko porównaj index.html z wynikiem generatora (kod wyjścia 1 przy różnicy)")
    parser.add_argument("--katalog", type=Path, default=KATALOG_SZABLONU, help="katalog szablonu (domyślnie app/szablon)")
    opcje = parser.parse_args(argumenty)
    plik = opcje.katalog / NAZWA_INDEKSU
    obecny = plik.read_text(encoding="utf-8")
    nowy = wygeneruj(opcje.katalog)
    if opcje.sprawdz:
        if obecny != nowy:
            print(f"{plik} różni się od wyniku generatora: uruchom python3 -m narzedzia.interfejs.generuj_index.", file=sys.stderr)
            return 1
        print(f"{plik} zgodny z manifestem.", file=sys.stderr)
        return 0
    if obecny == nowy:
        print(f"{plik} bez zmian.", file=sys.stderr)
    else:
        plik.write_text(nowy, encoding="utf-8")
        print(f"Zapisano {plik}.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
