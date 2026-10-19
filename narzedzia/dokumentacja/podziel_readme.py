#!/usr/bin/env python3
"""Podział `README.md` korzenia na dokumenty tematyczne po nagłówkach, bez utraty treści (projekt architektury, rozdz. E.2).

Mapa „nagłówek dawnego README → dokument” jest tabelą w `narzedzia/dokumentacja/README.md` (między znacznikami
`<!-- mapa-naglowkow: poczatek -->` i `<!-- mapa-naglowkow: koniec -->`). Każdy nagłówek dawnego README ma w niej jeden wiersz: ścieżkę
nagłówka (tytuły nadrzędnych nagłówków od drugiego poziomu, rozdzielone znakiem „›”), dokument docelowy i poziom nagłówka w dokumencie.

Skrót treści to suma kontrolna wszystkich wierszy tekstu bez nagłówków i bez pustych wierszy, po zwinięciu białych znaków i posortowaniu
wierszy. Nie zależy więc od kolejności ani od poziomów nagłówków, a wykrywa każdy zgubiony, zdublowany albo zmieniony wiersz.
Skrót dawnego README zapisuje `app/testy/dokumentacja/readme-przed-podzialem.sha256` (skrót i zatwierdzenie, z którego pochodzi tekst).

Użycie (z korzenia repozytorium, systemowym `/usr/bin/python3`, tylko biblioteka standardowa):
    podziel_readme.py --skrot [PLIK]   wypisuje skrót treści pliku (domyślnie `README.md` z drzewa roboczego)
    podziel_readme.py --sprawdz        dawne README z gita: skrót zgodny z plikiem, mapa obejmuje każdy nagłówek raz, podział nie gubi treści
    podziel_readme.py --wykonaj        zapisuje `README.md` i dokumenty z podziału dawnego README (istniejących dokumentów nie nadpisuje)
    podziel_readme.py --roznice        wiersze dawnego README, których nie ma w dzisiejszych dokumentach z mapy, i odwrotnie
"""

import argparse
import collections
import hashlib
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

KORZEN_REPOZYTORIUM = Path(__file__).resolve().parents[2]
PLIK_MAPY = Path(__file__).resolve().parent / "README.md"
PLIK_SKROTU = KORZEN_REPOZYTORIUM / "app" / "testy" / "dokumentacja" / "readme-przed-podzialem.sha256"
ZNACZNIK_POCZATKU = "<!-- mapa-naglowkow: poczatek -->"
ZNACZNIK_KONCA = "<!-- mapa-naglowkow: koniec -->"
ROZDZIELNIK_SCIEZKI = " › "
WZOR_NAGLOWKA = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*$")
WZOR_OGRODZENIA = re.compile(r"^[ \t]*(```|~~~)")
DOKUMENT_KORZENIA = "README.md"


class BladPodzialu(Exception):
    """Mapa nie pasuje do README albo podział gubi treść."""


@dataclass(frozen=True)
class Fragment:
    """Nagłówek z tekstem do następnego nagłówka (dowolnego poziomu)."""

    poziom: int
    tytul: str
    sciezka: str
    tresc: tuple[str, ...]


@dataclass(frozen=True)
class WpisMapy:
    sciezka: str
    dokument: str
    poziom: int


def wiersze_poza_ogrodzeniami(tekst: str):
    """Pary (wiersz, czy należy do bloku kodu); wiersze z ogrodzeniem ``` należą do bloku."""
    w_bloku = False
    for wiersz in tekst.split("\n"):
        if WZOR_OGRODZENIA.match(wiersz):
            w_bloku = not w_bloku
            yield wiersz, True
        else:
            yield wiersz, w_bloku


def wyznacz_fragmenty(tekst: str) -> list[Fragment]:
    """Fragmenty README w kolejności tekstu. Tekst przed pierwszym nagłówkiem jest błędem (nie ma dokąd go przenieść)."""
    fragmenty: list[Fragment] = []
    nadrzedne: list[tuple[int, str]] = []
    biezacy: tuple[int, str, str] | None = None
    tresc: list[str] = []

    def zamknij() -> None:
        if biezacy is not None:
            wiersze = list(tresc)
            while wiersze and not wiersze[-1].strip():
                wiersze.pop()
            fragmenty.append(Fragment(biezacy[0], biezacy[1], biezacy[2], tuple(wiersze)))

    for wiersz, w_bloku in wiersze_poza_ogrodzeniami(tekst):
        dopasowanie = None if w_bloku else WZOR_NAGLOWKA.match(wiersz)
        if dopasowanie is None:
            if biezacy is None and wiersz.strip():
                raise BladPodzialu(f"Tekst przed pierwszym nagłówkiem: {wiersz[:60]!r}")
            tresc.append(wiersz)
            continue
        zamknij()
        poziom, tytul = len(dopasowanie.group(1)), dopasowanie.group(2)
        while nadrzedne and nadrzedne[-1][0] >= poziom:
            nadrzedne.pop()
        # Nagłówek pierwszego poziomu jest tytułem całego README, więc nie wchodzi do ścieżek nagłówków niższych poziomów.
        sciezka = ROZDZIELNIK_SCIEZKI.join([*(t for p, t in nadrzedne if p > 1), tytul])
        nadrzedne.append((poziom, tytul))
        biezacy = (poziom, tytul, sciezka)
        tresc = []
    zamknij()
    return fragmenty


def normalizuj_tresc(tekst: str) -> list[str]:
    """Wiersze tekstu bez nagłówków (poza blokami kodu) i bez pustych, ze zwiniętymi białymi znakami."""
    wynik: list[str] = []
    for wiersz, w_bloku in wiersze_poza_ogrodzeniami(tekst):
        if not w_bloku and WZOR_NAGLOWKA.match(wiersz):
            continue
        zwiniety = " ".join(wiersz.split())
        if zwiniety:
            wynik.append(zwiniety)
    return wynik


def skrot_wierszy(wiersze: list[str]) -> str:
    return hashlib.sha256("\n".join(sorted(wiersze)).encode("utf-8")).hexdigest()


def skrot_tresci(*teksty: str) -> str:
    """Skrót wszystkich wierszy treści podanych tekstów (nagłówki i puste wiersze pominięte, kolejność nieistotna)."""
    wiersze: list[str] = []
    for tekst in teksty:
        wiersze += normalizuj_tresc(tekst)
    return skrot_wierszy(wiersze)


def wczytaj_mape(tekst: str) -> list[WpisMapy]:
    """Wiersze tabeli między znacznikami mapy: `| ścieżka nagłówka | dokument | poziom |`."""
    if ZNACZNIK_POCZATKU not in tekst or ZNACZNIK_KONCA not in tekst:
        raise BladPodzialu("W README narzędzia brakuje znaczników mapy nagłówków.")
    blok = tekst.split(ZNACZNIK_POCZATKU, 1)[1].split(ZNACZNIK_KONCA, 1)[0]
    wpisy: list[WpisMapy] = []
    for wiersz in blok.splitlines():
        komorki = [k.strip() for k in wiersz.strip().strip("|").split("|")]
        if not wiersz.strip().startswith("|") or len(komorki) != 3 or komorki[2] in ("Poziom", "") or set(komorki[0]) <= set("-: "):
            continue
        if not komorki[2].isdigit():
            raise BladPodzialu(f"Poziom nagłówka w mapie nie jest liczbą: {wiersz!r}")
        wpisy.append(WpisMapy(komorki[0], komorki[1].strip("`"), int(komorki[2])))
    return wpisy


def sprawdz_mape(fragmenty: list[Fragment], mapa: list[WpisMapy]) -> None:
    """Każdy nagłówek README ma dokładnie jeden wiersz mapy, a w mapie nie ma nagłówków spoza README; dokument zaczyna się tytułem."""
    sciezki = [f.sciezka for f in fragmenty]
    powtorzone_w_readme = sorted(s for s, ile in collections.Counter(sciezki).items() if ile > 1)
    if powtorzone_w_readme:
        raise BladPodzialu("Powtórzona ścieżka nagłówka w README: " + "; ".join(powtorzone_w_readme))
    w_mapie = collections.Counter(w.sciezka for w in mapa)
    powtorzone = sorted(s for s, ile in w_mapie.items() if ile > 1)
    brakujace = [s for s in sciezki if s not in w_mapie]
    zbedne = sorted(s for s in w_mapie if s not in set(sciezki))
    if powtorzone or brakujace or zbedne:
        raise BladPodzialu("Mapa nagłówków niezgodna z README:\n" + "\n".join(
            [f"  powtórzony wiersz mapy: {s}" for s in powtorzone] + [f"  nagłówek bez wiersza mapy: {s}" for s in brakujace]
            + [f"  wiersz mapy bez nagłówka w README: {s}" for s in zbedne]))
    poziomy = {w.sciezka: w for w in mapa}
    dokumenty_z_tytulem: set[str] = set()
    for fragment in fragmenty:
        wpis = poziomy[fragment.sciezka]
        if not 1 <= wpis.poziom <= 6:
            raise BladPodzialu(f"Poziom nagłówka poza 1–6: {fragment.sciezka}")
        if wpis.dokument not in dokumenty_z_tytulem and wpis.poziom != 1:
            raise BladPodzialu(f"Dokument {wpis.dokument} nie zaczyna się nagłówkiem pierwszego poziomu ({fragment.sciezka}).")
        dokumenty_z_tytulem.add(wpis.dokument)


def zloz_dokumenty(fragmenty: list[Fragment], mapa: list[WpisMapy]) -> dict[str, str]:
    """Dokumenty z podziału: ścieżka względem korzenia repozytorium → tekst (fragmenty w kolejności README, nagłówki na poziomach z mapy)."""
    sprawdz_mape(fragmenty, mapa)
    poziomy = {w.sciezka: w for w in mapa}
    czesci: dict[str, list[str]] = {}
    for fragment in fragmenty:
        wpis = poziomy[fragment.sciezka]
        wiersze = ["#" * wpis.poziom + " " + fragment.tytul, *fragment.tresc]
        czesci.setdefault(wpis.dokument, []).append("\n".join(wiersze))
    return {dokument: "\n\n".join(c) + "\n" for dokument, c in czesci.items()}


def dawne_readme() -> tuple[str, str]:
    """Skrót z pliku i tekst dawnego README z gita (zatwierdzenie zapisane obok skrótu)."""
    tresc = PLIK_SKROTU.read_text(encoding="utf-8").split()
    if len(tresc) != 2 or ":" not in tresc[1]:
        raise BladPodzialu(f"{PLIK_SKROTU.name}: oczekiwano wiersza `<skrót> <zatwierdzenie>:README.md`.")
    wynik = subprocess.run(["git", "show", tresc[1]], cwd=KORZEN_REPOZYTORIUM, capture_output=True, check=False)
    if wynik.returncode != 0:
        raise BladPodzialu(f"Brak {tresc[1]} w repozytorium git: {wynik.stderr.decode('utf-8', 'replace').strip()}")
    return tresc[0], wynik.stdout.decode("utf-8")


def sprawdz() -> list[str]:
    """Komunikaty o niezgodnościach (pusta lista = wszystko zgodne)."""
    skrot_zapisany, dawne = dawne_readme()
    problemy: list[str] = []
    if skrot_tresci(dawne) != skrot_zapisany:
        problemy.append("Skrót treści dawnego README z gita różni się od zapisanego w pliku .sha256.")
    mapa = wczytaj_mape(PLIK_MAPY.read_text(encoding="utf-8"))
    dokumenty = zloz_dokumenty(wyznacz_fragmenty(dawne), mapa)
    if skrot_tresci(*dokumenty.values()) != skrot_zapisany:
        problemy.append("Suma treści dokumentów z podziału różni się od treści dawnego README.")
    return problemy


def roznice() -> tuple[list[str], list[str]]:
    """(wiersze tylko w dawnym README, wiersze tylko w dzisiejszych dokumentach z mapy); porównanie wielozbiorów wierszy."""
    _, dawne = dawne_readme()
    mapa = wczytaj_mape(PLIK_MAPY.read_text(encoding="utf-8"))
    obecne: list[str] = []
    for dokument in dict.fromkeys(w.dokument for w in mapa):
        plik = KORZEN_REPOZYTORIUM / dokument
        if plik.is_file():
            obecne += normalizuj_tresc(plik.read_text(encoding="utf-8"))
    dawne_wiersze = collections.Counter(normalizuj_tresc(dawne))
    obecne_wiersze = collections.Counter(obecne)
    return sorted((dawne_wiersze - obecne_wiersze).elements()), sorted((obecne_wiersze - dawne_wiersze).elements())


def wykonaj() -> list[str]:
    """Zapisuje dokumenty z podziału dawnego README; zwraca ścieżki zapisanych plików. Istniejących dokumentów nie nadpisuje,
    a `README.md` zastępuje tylko wtedy, gdy ma jeszcze treść dawnego README."""
    skrot_zapisany, dawne = dawne_readme()
    dokumenty = zloz_dokumenty(wyznacz_fragmenty(dawne), wczytaj_mape(PLIK_MAPY.read_text(encoding="utf-8")))
    zapisane: list[str] = []
    for dokument, tekst in dokumenty.items():
        plik = KORZEN_REPOZYTORIUM / dokument
        if plik.exists():
            nietkniete = dokument == DOKUMENT_KORZENIA and skrot_tresci(plik.read_text(encoding="utf-8")) == skrot_zapisany
            if not nietkniete:
                raise BladPodzialu(f"{dokument} już istnieje i nie jest dawnym README — podział wykonano wcześniej.")
        plik.parent.mkdir(parents=True, exist_ok=True)
        plik.write_text(tekst, encoding="utf-8")
        zapisane.append(dokument)
    return zapisane


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    grupa = parser.add_mutually_exclusive_group(required=True)
    grupa.add_argument("--skrot", nargs="?", const="README.md", metavar="PLIK", help="wypisz skrót treści pliku (domyślnie README.md)")
    grupa.add_argument("--sprawdz", action="store_true", help="sprawdź mapę i podział dawnego README z gita")
    grupa.add_argument("--wykonaj", action="store_true", help="zapisz dokumenty z podziału dawnego README")
    grupa.add_argument("--roznice", action="store_true", help="wypisz wiersze dawnego README bez odpowiednika w dzisiejszych dokumentach i odwrotnie")
    opcje = parser.parse_args(argv)
    try:
        if opcje.skrot is not None:
            sciezka = Path(opcje.skrot)
            print(skrot_tresci((sciezka if sciezka.is_absolute() else KORZEN_REPOZYTORIUM / sciezka).read_text(encoding="utf-8")))
        elif opcje.sprawdz:
            problemy = sprawdz()
            for problem in problemy:
                print(problem, file=sys.stderr)
            if not problemy:
                print("Podział dawnego README zgodny z mapą; suma treści równa skrótowi z pliku.")
            return 1 if problemy else 0
        elif opcje.wykonaj:
            for dokument in wykonaj():
                print(dokument)
        else:
            tylko_dawne, tylko_obecne = roznice()
            print(f"Wiersze tylko w dawnym README: {len(tylko_dawne)}")
            print(*("- " + w for w in tylko_dawne), sep="\n")
            print(f"Wiersze tylko w dzisiejszych dokumentach: {len(tylko_obecne)}")
            print(*("+ " + w for w in tylko_obecne), sep="\n")
    except (BladPodzialu, OSError) as blad:
        print(f"podziel_readme: {blad}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
