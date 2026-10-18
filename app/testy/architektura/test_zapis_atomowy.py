"""Zapis plików stanu, danych i sekretów (projekt architektury, rozdz. B.7): wyłącznie przez `rdzen/pliki.py` (`zapisz_atomowo`,
`zapisz_atomowo_w_katalogu`; plik tymczasowy, `fsync`, podmiana). Bezpośrednie `write_text(`, `write_bytes(` i `open(…, "w")` poza tym modułem
są dziś w kilkunastu miejscach; lista jest zamrożona i ma tylko maleć (zapadka). Moduł jest rozpoznawany po dawnej nazwie (patrz `test_warstwy`)."""

import ast
import collections
import unittest

from .test_warstwy import wczytaj_narzedzie

# Identyfikator modułu → liczba bezpośrednich zapisów plików (stan z początku fali 1).
ZAPISY_ZAMROZONE = {
    "__main__": 1, "akcje": 1, "aktualizacje": 1, "config_instrukcje": 2, "config_zapis": 1, "dyski_szczegoly": 2, "eksplorator": 1,
    "geolokalizacja": 2, "konta_bezpieczenstwo": 1, "strony": 1, "strony_historia": 1,
}
MODUL_ZAPISU_ATOMOWEGO = "rdzen.pliki"
TRYBY_ZAPISU = set("wax+")


def _tryb_zapisu(wywolanie: ast.Call) -> bool:
    """Czy `open(...)` / `Path.open(...)` otwiera do zapisu (tryb tekstowy podany literałem)."""
    funkcja = wywolanie.func
    numer = 1 if isinstance(funkcja, ast.Name) else 0
    tryb = None
    if len(wywolanie.args) > numer and isinstance(wywolanie.args[numer], ast.Constant):
        tryb = wywolanie.args[numer].value
    for slowo in wywolanie.keywords:
        if slowo.arg == "mode" and isinstance(slowo.value, ast.Constant):
            tryb = slowo.value.value
    return isinstance(tryb, str) and bool(TRYBY_ZAPISU & set(tryb))


def zapisy_w_zrodle(zrodlo: str) -> int:
    liczba = 0
    for wezel in ast.walk(ast.parse(zrodlo)):
        if not isinstance(wezel, ast.Call):
            continue
        funkcja = wezel.func
        if isinstance(funkcja, ast.Attribute) and funkcja.attr in ("write_text", "write_bytes"):
            liczba += 1
        elif (isinstance(funkcja, ast.Name) and funkcja.id == "open") or (isinstance(funkcja, ast.Attribute) and funkcja.attr == "open"):
            liczba += _tryb_zapisu(wezel)
    return liczba


class TestZapisuAtomowego(unittest.TestCase):
    def test_bezposrednie_zapisy_plikow_poza_modulem_zapisu_atomowego_nie_przybywaja(self) -> None:
        g = wczytaj_narzedzie()
        moduly = g.wczytaj_moduly()
        ident = g.identyfikatory(moduly)
        zapisy: collections.Counter[str] = collections.Counter()
        for nazwa, modul in moduly.items():
            if modul.alias_dla or nazwa == MODUL_ZAPISU_ATOMOWEGO:
                continue
            zapisy[ident[nazwa]] += zapisy_w_zrodle(modul.sciezka.read_text(encoding="utf-8"))
        nowe = sorted(f"{m}: {n} (dopuszczalnie {ZAPISY_ZAMROZONE.get(m, 0)})" for m, n in zapisy.items() if n > ZAPISY_ZAMROZONE.get(m, 0))
        self.assertEqual(nowe, [], "Zapis pliku poza `rdzen/pliki.py`: użyj `zapisz_atomowo` albo `zapisz_atomowo_w_katalogu`:\n" + "\n".join(nowe))

    def test_wykrywanie_zapisow(self) -> None:
        self.assertEqual(zapisy_w_zrodle("p.write_text('x')\np.write_bytes(b'x')\nopen(p, 'w')\nopen(p, mode='ab')\np.open('w')\n"), 5)
        self.assertEqual(zapisy_w_zrodle("open(p)\nopen(p, 'r')\nopen(p, 'rb')\np.open('r')\np.read_text()\nopen(p, tryb)\n"), 0)


if __name__ == "__main__":
    unittest.main()
