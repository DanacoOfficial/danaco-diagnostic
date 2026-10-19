"""Pary klas CSS, których wygląd zależy od kolejności arkuszy w stronie (A07-02), i powtórzenia reguł ogólnych w arkuszach komponentów (A07-08).

Reguły komponentów leżą w jednej warstwie, więc gdy dwie klasy z różnych arkuszy stoją na jednym elemencie i obie ustawiają tę samą
właściwość inną wartością, wygrywa arkusz późniejszy w `index.html`. Test wylicza takie pary (z wyłączeniem rozstrzygniętych regułą
o obu klasach, np. `.dziennik-zadania.blok-polecenia`) i porównuje je z listą zamierzonych par w `kaskada-pary.json`: nowa para
albo zmiana istniejącej to czerwony test, dopóki ktoś świadomie nie zmieni listy (zapadka).

Drugi zestaw pilnuje, żeby reguły ogólne (`.tylko-czytnik`, `[hidden]`, obrys fokusu, typografia etykiet) stały w `style/podstawa.css` i `style/motyw.css`,
a arkusze komponentów ich nie powielały; dzisiejsze powtórzenia w arkuszach, które nie przeszły jeszcze na zmienne motywu, są zamrożone (liczba ma tylko maleć).
"""

import json
import re
import unittest
from pathlib import Path

SZABLON = Path(__file__).resolve().parents[3] / "szablon"
LISTA_PAR = Path(__file__).resolve().parent / "kaskada-pary.json"
WZOR_KLASY = re.compile(r"\.(-?[_a-zA-Z][\w-]*)")
POMIJANE_CZESCI = ("zrodlo", "edytor", "terminal")
ARKUSZ_PODSTAWY = "style/podstawa.css"
ARKUSZ_MOTYWU = "style/motyw.css"
MAKSYMALNIE_PAR_ZAMIERZONYCH = 14
# Wzorzec „tylko dla czytnika” (`clip-path: inset(50%)`) poza `.tylko-czytnik`: tekst plakietki stanu połączenia znika wizualnie tylko w zakresie szerokości
# nagłówka (zapytanie o kontener), więc nie może dostać klasy bezwarunkowej.
WYJATKI_WZORCA_TYLKO_CZYTNIK = frozenset({"komponenty/stan-polaczenia/stan-polaczenia.css"})
# Powtórzenia, które zostały po scaleniu fali 2: dwa obrysy fokusu w `dostepy.css` są uzasadnione (obrys na torze przełącznika i na opakowaniu segmentu,
# a nie na elemencie z fokusem); literału rozmiaru etykiety nie ma już nigdzie. Liczba ma tylko maleć.
MAKSYMALNIE_POWTORZONYCH_OBRYSOW_FOKUSU = 2
MAKSYMALNIE_ETYKIET_Z_LITERALEM_ROZMIARU = 0
WZOR_OBRYSU_FOKUSU = re.compile(r"outline:\s*2px solid var\(--fokus\)")
WZOR_ETYKIETY_Z_LITERALEM = re.compile(r"font:\s*600\s+0\.6875rem")


def arkusze_w_kolejnosci() -> list[str]:
    tekst = (SZABLON / "index.html").read_text(encoding="utf-8")
    return re.findall(r'<link rel="stylesheet" href="([^"]+)">', tekst)


def tresc_arkuszy() -> dict[str, str]:
    """Treść arkuszy strony w kolejności `index.html`: ścieżka względem szablonu → tekst."""
    return {arkusz: (SZABLON / arkusz).read_text(encoding="utf-8") for arkusz in arkusze_w_kolejnosci()}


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

    def test_zamierzonych_par_jest_najwyzej_tyle_co_w_planie(self) -> None:
        self.assertLessEqual(len(json.loads(LISTA_PAR.read_text(encoding="utf-8"))["pary"]), MAKSYMALNIE_PAR_ZAMIERZONYCH)


class TestPowtorzenArkuszy(unittest.TestCase):
    """Reguły ogólne stoją w warstwach ogólnych raz; arkusze komponentów ich nie kopiują (A07-08)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.arkusze = tresc_arkuszy()

    def test_klasa_tylko_czytnik_jest_zdefiniowana_raz_w_podstawie(self) -> None:
        wzor = re.compile(r"(?:^|[,}\s])\.tylko-czytnik\s*[,{]")
        gdzie = {arkusz: len(wzor.findall(tresc)) for arkusz, tresc in self.arkusze.items() if wzor.search(tresc)}
        self.assertEqual(gdzie, {ARKUSZ_PODSTAWY: 1})

    def test_wzorzec_tylko_dla_czytnika_nie_jest_kopiowany_do_komponentow(self) -> None:
        kopie = {arkusz for arkusz, tresc in self.arkusze.items() if "clip-path: inset(50%)" in tresc} - {ARKUSZ_PODSTAWY}
        self.assertEqual(kopie - WYJATKI_WZORCA_TYLKO_CZYTNIK, set(), "Użyj klasy `tylko-czytnik` (jak `tabela.js` dla nagłówka tabeli w kartach) zamiast własnej kopii wzorca.")

    def test_atrybut_hidden_ma_jedna_regule_w_podstawie(self) -> None:
        wzor = re.compile(r"\[hidden\]\s*\{\s*display:\s*none")
        gdzie = {arkusz for arkusz, tresc in self.arkusze.items() if wzor.search(tresc)}
        self.assertEqual(gdzie, {ARKUSZ_PODSTAWY})

    def test_obrys_fokusu_z_podstawy_nie_przybywa_w_arkuszach_komponentow(self) -> None:
        # Globalne `:focus-visible` daje obrys 2 px w kolorze `--fokus`; reguła komponentu ma zmieniać tylko `outline-offset` albo kolor obramowania.
        razem = sum(len(WZOR_OBRYSU_FOKUSU.findall(tresc)) for arkusz, tresc in self.arkusze.items() if arkusz != ARKUSZ_PODSTAWY)
        self.assertLessEqual(razem, MAKSYMALNIE_POWTORZONYCH_OBRYSOW_FOKUSU, "Obrys fokusu jest już w `:focus-visible` w podstawa.css — w komponencie zostaw sam `outline-offset`.")
        self.assertEqual(len(WZOR_OBRYSU_FOKUSU.findall(self.arkusze[ARKUSZ_PODSTAWY])), 1)

    def test_typografia_etykiet_czyta_zmienne_motywu(self) -> None:
        motyw, podstawa = self.arkusze[ARKUSZ_MOTYWU], self.arkusze[ARKUSZ_PODSTAWY]
        self.assertEqual(re.findall(r"--rozmiar-etykiety:\s*([^;]+);", motyw), ["0.75rem"], "Rozmiar etykiet to 0,75 rem (D-37) i jest zapisany raz.")
        self.assertEqual(re.findall(r"--odstep-etykiety:\s*([^;]+);", motyw), ["0.12em"])
        self.assertIsNotNone(re.search(r"\.k-etykieta\s*\{[^}]*var\(--rozmiar-etykiety\)[^}]*var\(--odstep-etykiety\)", podstawa), ".k-etykieta czyta rozmiar i odstęp ze zmiennych motywu")
        literaly = sum(len(WZOR_ETYKIETY_Z_LITERALEM.findall(tresc)) for tresc in self.arkusze.values())
        self.assertLessEqual(literaly, MAKSYMALNIE_ETYKIET_Z_LITERALEM_ROZMIARU, "Etykieta ma czytać `var(--rozmiar-etykiety)`, a nie własny literał rozmiaru.")

    def test_nadtytul_i_wstep_maja_nazwy_glowne_i_alias_do_fali_3(self) -> None:
        podstawa = self.arkusze[ARKUSZ_PODSTAWY]
        self.assertIsNotNone(re.search(r"\.k-nadtytul,\s*\.k-kicker\s*\{", podstawa), "nadtytuł: nazwa główna i alias")
        self.assertIsNotNone(re.search(r"\.k-wstep,\s*\.k-lead\s*\{", podstawa), "wstęp: nazwa główna i alias")


if __name__ == "__main__":
    unittest.main()
