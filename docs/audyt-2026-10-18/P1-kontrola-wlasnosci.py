#!/usr/bin/env python3
"""Kontrola rozłączności własności plików (P1-plan-naprawczy.md §9).

Sprawdza:
1. każdy plik z `git ls-tree -r b630fe5` występuje w `P1-wlasnosc-plikow.tsv` dokładnie raz, a TSV nie zawiera plików spoza drzewa;
2. blok „Istniejące w repozytorium (stan HEAD)” każdego briefu `P1-pakiety/Wnn.md` równa się zbiorowi plików pakietu z TSV;
3. bloki „Pliki po fali 1” briefów fali 2 (W11–W19) są parami rozłączne (`**` = katalog, `*` = wzorzec, `! ścieżka` = wyłączenie);
4. opcjonalnie (`--galaz <gałąź> --pakiet Wnn [--baza <SHA>]`): `git diff --name-only <baza>...<gałąź>` mieści się w liście pakietu
   (pliki HEAD + „Nowe pliki” + „Pliki po fali 1” + szkielety `__init__.py` + raport `P2-raporty/Wnn.md`).

Uruchomienie: `python3 docs/audyt-2026-10-18/P1-kontrola-wlasnosci.py [--galaz nazwa --pakiet W05 [--baza SHA]]`. Kod wyjścia 0 = bez naruszeń.
"""
from __future__ import annotations

import argparse
import csv
import fnmatch
import re
import subprocess
import sys
from pathlib import Path

AUDYT = Path(__file__).resolve().parent
REPO = AUDYT.parents[1]
TSV = AUDYT / "P1-wlasnosc-plikow.tsv"
PAKIETY = AUDYT / "P1-pakiety"
BAZA = "b630fe5"
DOZWOLONE_PAKIETY = {f"W{n:02d}" for n in range(1, 21)} | {"nikt"}
NAGLOWEK_HEAD = "### Istniejące w repozytorium (stan HEAD `b630fe5`)"
NAGLOWEK_FALA2 = "### Pliki po fali 1"
NAGLOWEK_NOWE = "### Nowe pliki (tworzysz)"
ZNACZNIK_BRAK = "(brak"
FALA2 = {f"W{n:02d}" for n in range(11, 20)}


def git(*argumenty: str) -> list[str]:
    wynik = subprocess.run(["git", "-C", str(REPO), *argumenty], check=True, capture_output=True, text=True)
    return [w for w in wynik.stdout.splitlines() if w]


def wczytaj_tsv() -> tuple[dict[str, str], list[str]]:
    bledy: list[str] = []
    wlasnosc: dict[str, str] = {}
    with TSV.open(encoding="utf-8") as plik:
        czytnik = csv.DictReader(plik, delimiter="\t")
        if czytnik.fieldnames != ["sciezka", "pakiet"]:
            bledy.append(f"TSV: nagłówek {czytnik.fieldnames!r} zamiast ['sciezka', 'pakiet']")
        for numer, wiersz in enumerate(czytnik, start=2):
            sciezka, pakiet = wiersz["sciezka"], wiersz["pakiet"]
            if pakiet not in DOZWOLONE_PAKIETY:
                bledy.append(f"TSV:{numer}: nieznany pakiet {pakiet!r} dla {sciezka}")
            if sciezka in wlasnosc:
                bledy.append(f"TSV:{numer}: {sciezka} występuje drugi raz (pierwszy: {wlasnosc[sciezka]})")
            wlasnosc[sciezka] = pakiet
    return wlasnosc, bledy


def blok_po_naglowku(tekst: str, naglowek: str) -> list[str] | None:
    """Zwraca wiersze pierwszego bloku ```…``` po wierszu zaczynającym się od `naglowek` (None, gdy brak nagłówka)."""
    wiersze = tekst.splitlines()
    try:
        start = next(i for i, w in enumerate(wiersze) if w.startswith(naglowek))
    except StopIteration:
        return None
    w_bloku = False
    wynik: list[str] = []
    for w in wiersze[start + 1 :]:
        if w.startswith("```"):
            if w_bloku:
                return wynik
            w_bloku = True
            continue
        if w_bloku:
            wynik.append(w)
    return wynik


def oczysc_wpis(wiersz: str) -> str:
    """Ścieżka bez komentarza: tnie na dwóch spacjach albo ` (`; `<opis>` → `*`."""
    wpis = wiersz.strip()
    for separator in ("  ", " ("):
        if separator in wpis:
            wpis = wpis.split(separator, 1)[0]
    return re.sub(r"<[^>]*>", "*", wpis).strip()


def rozwin_nawiasy(wpis: str) -> list[str]:
    """`a/{b,c}.py` → `a/b.py`, `a/c.py` (zagnieżdżenia po kolei; komentarze w nawiasach okrągłych usunięte)."""
    wpis = re.sub(r"\s*\([^()]*\)", "", wpis)
    dopasowanie = re.search(r"\{([^{}]*)\}", wpis)
    if not dopasowanie:
        return [wpis.strip()]
    przed, po = wpis[: dopasowanie.start()], wpis[dopasowanie.end() :]
    wynik: list[str] = []
    for czesc in dopasowanie.group(1).split(","):
        wynik.extend(rozwin_nawiasy(przed + czesc.strip() + po))
    return wynik


def wpisy_fali2(blok: list[str]) -> tuple[list[str], set[str]]:
    wzorce: list[str] = []
    wylaczenia: set[str] = set()
    for wiersz in blok:
        wpis = oczysc_wpis(wiersz)
        if not wpis or wpis.startswith(ZNACZNIK_BRAK):
            continue
        if wpis.startswith("!"):
            wylaczenia.add(wpis.lstrip("! ").strip())
        else:
            wzorce.extend(rozwin_nawiasy(wpis))
    return wzorce, wylaczenia


def ma_wzorzec(wpis: str) -> bool:
    return "*" in wpis


def pasuje(wzorzec: str, sciezka: str) -> bool:
    """Dopasowanie ścieżki do wzorca: `katalog/**` obejmuje wszystko poniżej, `*` nie przechodzi przez `/`."""
    if wzorzec.endswith("/**"):
        return sciezka == wzorzec[:-3] or sciezka.startswith(wzorzec[:-3] + "/")
    if not ma_wzorzec(wzorzec):
        return sciezka == wzorzec
    regularny = "".join(".*" if czesc == "**" else re.escape(czesc).replace(r"\*", "[^/]*") for czesc in re.split(r"(\*\*)", wzorzec))
    return re.fullmatch(regularny, sciezka) is not None


def moga_sie_pokrywac(a: str, b: str) -> bool:
    """Czy istnieje ścieżka pasująca do obu wzorców (przybliżenie po segmentach)."""
    if not ma_wzorzec(a) and not ma_wzorzec(b):
        return a == b
    if not ma_wzorzec(b):
        return pasuje(a, b)
    if not ma_wzorzec(a):
        return pasuje(b, a)
    sa, sb = a.split("/"), b.split("/")
    for x, y in zip(sa, sb):
        if x == "**" or y == "**":
            return True
        if ma_wzorzec(x) and ma_wzorzec(y):
            continue
        if ma_wzorzec(x) and not fnmatch.fnmatchcase(y, x):
            return False
        if ma_wzorzec(y) and not fnmatch.fnmatchcase(x, y):
            return False
        if not ma_wzorzec(x) and not ma_wzorzec(y) and x != y:
            return False
    return len(sa) == len(sb)


def sprawdz_drzewo_i_tsv(wlasnosc: dict[str, str]) -> list[str]:
    bledy: list[str] = []
    drzewo = set(git("ls-tree", "-r", "--name-only", BAZA))
    for sciezka in sorted(drzewo - set(wlasnosc)):
        bledy.append(f"drzewo {BAZA}: {sciezka} nie ma właściciela w TSV")
    for sciezka in sorted(set(wlasnosc) - drzewo):
        bledy.append(f"TSV: {sciezka} nie istnieje w drzewie {BAZA}")
    return bledy


def sprawdz_briefy(wlasnosc: dict[str, str]) -> tuple[list[str], dict[str, tuple[list[str], set[str]]]]:
    bledy: list[str] = []
    fala2: dict[str, tuple[list[str], set[str]]] = {}
    pakiety_tsv = {p for p in wlasnosc.values() if p != "nikt"}
    briefy = sorted(PAKIETY.glob("W*.md"))
    for brief in briefy:
        pakiet = brief.stem
        tekst = brief.read_text(encoding="utf-8")
        blok = blok_po_naglowku(tekst, NAGLOWEK_HEAD)
        if blok is None:
            bledy.append(f"{brief.name}: brak nagłówka „{NAGLOWEK_HEAD}”")
            continue
        w_briefie = {oczysc_wpis(w) for w in blok if w.strip() and not w.strip().startswith(ZNACZNIK_BRAK)}
        w_tsv = {s for s, p in wlasnosc.items() if p == pakiet}
        for sciezka in sorted(w_tsv - w_briefie):
            bledy.append(f"{brief.name}: {sciezka} jest w TSV ({pakiet}), a nie ma go w bloku HEAD briefu")
        for sciezka in sorted(w_briefie - w_tsv):
            bledy.append(f"{brief.name}: {sciezka} jest w bloku HEAD briefu, a TSV przypisuje go do {wlasnosc.get(sciezka, 'nikogo/nieistniejący')}")
        if pakiet in FALA2:
            blok2 = blok_po_naglowku(tekst, NAGLOWEK_FALA2)
            if blok2 is None:
                bledy.append(f"{brief.name}: pakiet fali 2 bez bloku „{NAGLOWEK_FALA2}”")
            else:
                fala2[pakiet] = wpisy_fali2(blok2)
    for pakiet in sorted(pakiety_tsv - {b.stem for b in briefy}):
        bledy.append(f"TSV przypisuje pliki pakietowi {pakiet}, a nie ma briefu P1-pakiety/{pakiet}.md")
    return bledy, fala2


def sprawdz_rozlacznosc_fali2(fala2: dict[str, tuple[list[str], set[str]]]) -> list[str]:
    bledy: list[str] = []
    pakiety = sorted(fala2)
    for i, px in enumerate(pakiety):
        wzorce_x, wyl_x = fala2[px]
        for py in pakiety[i + 1 :]:
            wzorce_y, wyl_y = fala2[py]
            for a in wzorce_x:
                for b in wzorce_y:
                    if not moga_sie_pokrywac(a, b):
                        continue
                    if (not ma_wzorzec(b) and b in wyl_x) or (not ma_wzorzec(a) and a in wyl_y):
                        continue
                    bledy.append(f"fala 2: {px} „{a}” i {py} „{b}” mogą wskazywać ten sam plik")
    return bledy


def sprawdz_galaz(galaz: str, pakiet: str, baza: str, wlasnosc: dict[str, str], fala2: dict[str, tuple[list[str], set[str]]]) -> list[str]:
    bledy: list[str] = []
    brief = PAKIETY / f"{pakiet}.md"
    tekst = brief.read_text(encoding="utf-8")
    dozwolone: list[str] = [s for s, p in wlasnosc.items() if p == pakiet]
    dozwolone.append(f"docs/audyt-2026-10-18/P2-raporty/{pakiet}.md")
    for wiersz in blok_po_naglowku(tekst, NAGLOWEK_NOWE) or []:
        wpis = oczysc_wpis(wiersz)
        if wpis:
            dozwolone.extend(rozwin_nawiasy(wpis))
    wylaczenia: set[str] = set()
    if pakiet in fala2:
        wzorce, wylaczenia = fala2[pakiet]
        dozwolone.extend(wzorce)
    for sciezka in git("diff", "--name-only", f"{baza}...{galaz}"):
        if sciezka in wylaczenia:
            bledy.append(f"{galaz}: {sciezka} jest wyłączony z listy {pakiet}")
            continue
        if sciezka.endswith("/__init__.py"):
            continue  # szkielet §2.8 — identyczna treść u wszystkich
        if any(pasuje(w, sciezka) for w in dozwolone):
            continue
        bledy.append(f"{galaz}: {sciezka} nie należy do pakietu {pakiet} (właściciel w TSV: {wlasnosc.get(sciezka, 'brak — nowy plik spoza listy')})")
    return bledy


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--galaz", help="gałąź wykonawcy do porównania z bazą")
    parser.add_argument("--pakiet", help="pakiet (Wnn) właściciela gałęzi")
    parser.add_argument("--baza", default=BAZA, help=f"baza porównania gałęzi (domyślnie {BAZA}; dla fali 2 SHA po scaleniu fali 1)")
    argumenty = parser.parse_args()
    if bool(argumenty.galaz) != bool(argumenty.pakiet):
        parser.error("--galaz i --pakiet podaje się razem")

    wlasnosc, bledy = wczytaj_tsv()
    bledy += sprawdz_drzewo_i_tsv(wlasnosc)
    bledy_briefow, fala2 = sprawdz_briefy(wlasnosc)
    bledy += bledy_briefow
    bledy += sprawdz_rozlacznosc_fali2(fala2)
    if argumenty.galaz:
        bledy += sprawdz_galaz(argumenty.galaz, argumenty.pakiet, argumenty.baza, wlasnosc, fala2)

    liczby: dict[str, int] = {}
    for pakiet in wlasnosc.values():
        liczby[pakiet] = liczby.get(pakiet, 0) + 1
    print("Pliki w TSV:", len(wlasnosc), "| według pakietów:", ", ".join(f"{p} {liczby[p]}" for p in sorted(liczby)))
    print("Briefy fali 2 z blokiem „Pliki po fali 1”:", ", ".join(f"{p} ({len(fala2[p][0])} wpisów)" for p in sorted(fala2)))
    if bledy:
        print(f"\nNARUSZENIA ({len(bledy)}):")
        for blad in bledy:
            print(" -", blad)
        return 1
    print("Kontrola rozłączności: bez naruszeń.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
