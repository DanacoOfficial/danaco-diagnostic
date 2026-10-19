"""Katalog komponentów interfejsu: nazwa komponentu → jego katalog w `szablon/komponenty/`.

Nazwa komponentu (ostatni człon ścieżki katalogu) jest jedyną tożsamością komponentu: klasy CSS z przedrostkiem `<nazwa>-`, kontener
`data-komponent="<nazwa>"`, fragment `<nazwa>.html`, wpisy `komponent:<nazwa>` w `manifest.json`. Katalogi mogą leżeć płasko
(`komponenty/<nazwa>/`, stan dzisiejszy) albo w grupach (`komponenty/<grupa>/<nazwa>/`, po przegrupowaniu); dwa katalogi o tej samej
nazwie albo katalog komponentu bez `README.md` to błąd szablonu.
"""

from dataclasses import dataclass
from pathlib import Path

KATALOG_KOMPONENTOW = "komponenty"
ROZSZERZENIA_KOMPONENTU = (".css", ".js", ".html")


class BladKatalogu(ValueError):
    """Szablon strony jest uszkodzony: komponenty nie dają się jednoznacznie odwzorować."""


@dataclass(frozen=True)
class Komponent:
    nazwa: str
    katalog: Path

    def plik(self, rozszerzenie: str) -> Path | None:
        """Plik komponentu o danym rozszerzeniu (`.css`, `.js`, `.html`) albo None, gdy komponent go nie ma."""
        sciezka = self.katalog / f"{self.nazwa}{rozszerzenie}"
        return sciezka if sciezka.is_file() else None

    @property
    def grupa_katalogu(self) -> str | None:
        """Nazwa katalogu grupy, w którym leży komponent (`komponenty/<grupa>/<nazwa>/`), albo None dla układu płaskiego (`komponenty/<nazwa>/`)."""
        return None if self.katalog.parent.name == KATALOG_KOMPONENTOW else self.katalog.parent.name

    def sciezka_wzgledna(self, korzen: Path, rozszerzenie: str) -> str | None:
        """Ścieżka pliku komponentu względem katalogu szablonu (z ukośnikami `/`), do wpisu `<link>`/`<script>` albo None."""
        plik = self.plik(rozszerzenie)
        return plik.relative_to(korzen).as_posix() if plik is not None else None


def _jest_komponentem(katalog: Path) -> bool:
    return any((katalog / f"{katalog.name}{rozszerzenie}").is_file() for rozszerzenie in ROZSZERZENIA_KOMPONENTU)


def zbuduj(korzen: Path) -> dict[str, Komponent]:
    """Słownik nazwa → komponent dla katalogu szablonu `korzen` (zawierającego `komponenty/`).

    Przegląda `komponenty/*/` i `komponenty/*/*/`: katalog jest komponentem, gdy ma plik `<nazwa>.css`, `<nazwa>.js` albo `<nazwa>.html`;
    katalog bez takich plików, ale z podkatalogami-komponentami, jest grupą. Powtórzona nazwa albo brak `README.md` to `BladKatalogu`."""
    katalog_komponentow = korzen / KATALOG_KOMPONENTOW
    if not katalog_komponentow.is_dir():
        raise BladKatalogu(f"Szablon strony jest uszkodzony: brak katalogu {KATALOG_KOMPONENTOW}/ w {korzen}.")
    komponenty: dict[str, Komponent] = {}
    bledy: list[str] = []

    def dodaj(katalog: Path) -> None:
        if katalog.name in komponenty:
            bledy.append(f"dwa katalogi komponentu „{katalog.name}”: {komponenty[katalog.name].katalog.relative_to(korzen)} i {katalog.relative_to(korzen)}")
            return
        if not (katalog / "README.md").is_file():
            bledy.append(f"komponent „{katalog.name}” nie ma README.md")
        komponenty[katalog.name] = Komponent(katalog.name, katalog)

    for pierwszy in sorted(p for p in katalog_komponentow.iterdir() if p.is_dir()):
        if _jest_komponentem(pierwszy):
            dodaj(pierwszy)
            continue
        podkatalogi = sorted(p for p in pierwszy.iterdir() if p.is_dir() and _jest_komponentem(p))
        if not podkatalogi:
            bledy.append(f"katalog {pierwszy.relative_to(korzen)} nie jest ani komponentem, ani grupą komponentów")
        for drugi in podkatalogi:
            dodaj(drugi)
    if bledy:
        raise BladKatalogu("Szablon strony jest uszkodzony: " + "; ".join(bledy) + ".")
    return komponenty
