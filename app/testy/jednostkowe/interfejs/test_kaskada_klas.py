"""Pary klas CSS, których wygląd zależy od kolejności arkuszy w stronie (A07-02).

Reguły komponentów leżą w jednej warstwie, więc gdy dwie klasy z różnych arkuszy stoją na jednym elemencie i obie ustawiają tę samą
właściwość inną wartością, wygrywa arkusz późniejszy w `index.html`. Test wylicza takie pary (z wyłączeniem rozstrzygniętych regułą
o obu klasach, np. `.dziennik-zadania.blok-polecenia`) i porównuje je z listą zamierzonych par w `kaskada-pary.json`: nowa para
albo zmiana istniejącej to czerwony test, dopóki ktoś świadomie nie zmieni listy (zapadka).
"""

import json
import re
import unittest
from pathlib import Path

SZABLON = Path(__file__).resolve().parents[3] / "szablon"
LISTA_PAR = Path(__file__).resolve().parent / "kaskada-pary.json"
WZOR_KLASY = re.compile(r"\.(-?[_a-zA-Z][\w-]*)")
POMIJANE_CZESCI = ("zrodlo", "edytor", "terminal")


def arkusze_w_kolejnosci() -> list[str]:
    tekst = (SZABLON / "index.html").read_text(encoding="utf-8")
    return re.findall(r'<link rel="stylesheet" href="([^"]+)">', tekst)


def _deklaracje(tresc: str) -> dict[str, str]:
    wynik: dict[str, str] = {}
    for deklaracja in tresc.split(";"):
        if ":" in deklaracja:
            nazwa, wartosc = deklaracja.split(":", 1)
            wynik[nazwa.strip()] = wartosc.strip()
    return wynik


def reguly(css: str) -> tuple[dict[str, dict[str, str]], dict[frozenset[str], set[str]]]:
    """Reguły jednoklasowe (`.a {…}` → właściwości) i dwuklasowe (`.a.b {…}` → nazwy właściwości) jednego arkusza; bloki `@` są spłaszczane."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    jednoklasowe: dict[str, dict[str, str]] = {}
    dwuklasowe: dict[frozenset[str], set[str]] = {}
    for dopasowanie in re.finditer(r"([^{}@;]+)\{([^{}]*)\}", css):
        selektory, tresc = dopasowanie.group(1).strip(), dopasowanie.group(2)
        if not selektory:
            continue
        wlasciwosci = _deklaracje(tresc)
        for selektor in (s.strip() for s in selektory.split(",")):
            if re.fullmatch(r"\.(-?[_a-zA-Z][\w-]*)", selektor):
                jednoklasowe.setdefault(selektor[1:], {}).update(wlasciwosci)
            elif re.fullmatch(r"(\.-?[_a-zA-Z][\w-]*){2}", selektor):
                dwuklasowe.setdefault(frozenset(WZOR_KLASY.findall(selektor)), set()).update(wlasciwosci)
    return jednoklasowe, dwuklasowe


def pary_klas_na_elementach() -> dict[tuple[str, str], str]:
    """Pary klas występujące razem w jednym atrybucie `klasa`/`class` modułów i fragmentów HTML (z przykładowym plikiem)."""
    pary: dict[tuple[str, str], str] = {}
    for plik in sorted(list(SZABLON.rglob("*.js")) + list(SZABLON.rglob("*.html"))):
        wzgledna = plik.relative_to(SZABLON).as_posix()
        if any(czesc in plik.parts for czesc in POMIJANE_CZESCI):
            continue
        tekst = plik.read_text(encoding="utf-8")
        for dopasowanie in re.finditer(r'(?:klasa|class)\s*(?:=|:)\s*(\[[^\]]*\]|"[^"]*")', tekst):
            klasy = sorted({k for napis in re.findall(r'"([^"]*)"', dopasowanie.group(1)) for k in napis.split()})
            for i, a in enumerate(klasy):
                for b in klasy[i + 1:]:
                    pary.setdefault((a, b), wzgledna)
    return pary


def pary_zalezne_od_kolejnosci() -> list[dict]:
    kolejnosc = arkusze_w_kolejnosci()
    jednoklasowe: dict[str, list[tuple[str, dict[str, str]]]] = {}
    rozstrzygniete: dict[frozenset[str], set[str]] = {}
    for arkusz in kolejnosc:
        jedno, dwu = reguly((SZABLON / arkusz).read_text(encoding="utf-8"))
        for klasa, wlasciwosci in jedno.items():
            jednoklasowe.setdefault(klasa, []).append((arkusz, wlasciwosci))
        for para, nazwy in dwu.items():
            rozstrzygniete.setdefault(para, set()).update(nazwy)
    wynik: dict[tuple, dict] = {}
    for (a, b), przyklad in pary_klas_na_elementach().items():
        for arkusz_a, wl_a in jednoklasowe.get(a, []):
            for arkusz_b, wl_b in jednoklasowe.get(b, []):
                if arkusz_a == arkusz_b:
                    continue
                sporne = sorted(w for w in set(wl_a) & set(wl_b) if wl_a[w] != wl_b[w] and w not in rozstrzygniete.get(frozenset((a, b)), set()))
                if sporne:
                    pozniejszy = arkusz_b if kolejnosc.index(arkusz_b) > kolejnosc.index(arkusz_a) else arkusz_a
                    wynik.setdefault((a, b, arkusz_a, arkusz_b), {"klasy": [a, b], "arkusze": sorted([arkusz_a, arkusz_b]), "wlasciwosci": sporne, "wygrywa": pozniejszy, "przyklad": przyklad})
    return sorted(wynik.values(), key=lambda p: (p["klasy"], p["arkusze"]))


def _klucz(para: dict) -> tuple:
    return (tuple(para["klasy"]), tuple(para["arkusze"]), tuple(para["wlasciwosci"]))


class TestKaskadyKlas(unittest.TestCase):
    def test_pary_klas_zalezne_od_kolejnosci_arkuszy_sa_na_liscie_zamierzonych(self) -> None:
        zamierzone = json.loads(LISTA_PAR.read_text(encoding="utf-8"))["pary"]
        wyliczone = pary_zalezne_od_kolejnosci()
        nowe = [p for p in wyliczone if _klucz(p) not in {_klucz(z) for z in zamierzone}]
        zniknely = [z for z in zamierzone if _klucz(z) not in {_klucz(p) for p in wyliczone}]
        opis = lambda p: f".{p['klasy'][0]} + .{p['klasy'][1]} ({', '.join(p['wlasciwosci'])}; {' vs '.join(p['arkusze'])})"  # noqa: E731
        self.assertEqual([opis(p) for p in nowe], [], "Nowa para klas zależna od kolejności arkuszy: rozstrzygnij ją regułą o obu klasach albo dopisz świadomie do kaskada-pary.json.")
        self.assertEqual([opis(p) for p in zniknely], [], "Para z kaskada-pary.json już nie występuje: usuń ją z listy.")

    def test_para_dziennika_zadania_z_blokiem_polecen_jest_rozstrzygnieta_regula(self) -> None:
        # A07-02: `pre.blok-polecenia.dziennik-zadania` dostaje odstęp i tło dziennika niezależnie od kolejności `<link>`.
        klasy = {tuple(p["klasy"]) for p in pary_zalezne_od_kolejnosci()}
        self.assertNotIn(("blok-polecenia", "dziennik-zadania"), klasy)
        _, dwu = reguly((SZABLON / "komponenty/dziennik-zadania/dziennik-zadania.css").read_text(encoding="utf-8"))
        self.assertEqual(dwu[frozenset(("dziennik-zadania", "blok-polecenia"))], {"margin", "padding", "background"})

    def test_lista_zamierzonych_par_ma_dokladnie_te_pola_i_jest_posortowana(self) -> None:
        dane = json.loads(LISTA_PAR.read_text(encoding="utf-8"))
        self.assertEqual(sorted(dane), ["opis", "pary"])
        for para in dane["pary"]:
            self.assertEqual(sorted(k for k in para if k != "uwaga"), ["arkusze", "klasy", "przyklad", "wlasciwosci", "wygrywa"])
        self.assertEqual(dane["pary"], sorted(dane["pary"], key=lambda p: (p["klasy"], p["arkusze"])))


if __name__ == "__main__":
    unittest.main()
