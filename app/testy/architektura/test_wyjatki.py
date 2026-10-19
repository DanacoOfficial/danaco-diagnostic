"""Szerokie przechwytywanie błędów (projekt architektury, rozdz. B.5): `except Exception`, `except BaseException` i goły `except:` wolno
stosować tylko na granicach (pętla wątku, `bezpiecznie()`, HTTP, polecenia), z komentarzem `# noqa: BLE001 — powód`. Dziś jest ich
tyle, ile poniżej (62 po fali 1, w tym 12 w `serwer.py`, `usluga.py` i `akcje.py`, które fala 2 rozbija); liczba ma tylko maleć (zapadka).
Docelowo kilkanaście, wszystkie na granicach; lista miejsc zamiast liczby wejdzie w fali 3, gdy te obsługi przestaną się przenosić między plikami."""

import ast
import unittest
from pathlib import Path

KORZEN_PAKIETU = Path(__file__).resolve().parents[2] / "danaco_diagnostic"
LIMIT_SZEROKICH_WYJATKOW = 62
SZEROKIE = {"Exception", "BaseException"}


def szerokie_wyjatki(korzen: Path = KORZEN_PAKIETU) -> list[str]:
    """Miejsca (`ścieżka:wiersz`) szerokich obsług wyjątków w pakiecie."""
    miejsca = []
    for sciezka in sorted(korzen.rglob("*.py")):
        if "__pycache__" in sciezka.parts:
            continue
        for wezel in ast.walk(ast.parse(sciezka.read_text(encoding="utf-8"))):
            if isinstance(wezel, ast.ExceptHandler) and _szeroki(wezel.type):
                miejsca.append(f"{sciezka.relative_to(korzen).as_posix()}:{wezel.lineno}")
    return miejsca


def _szeroki(typ: ast.expr | None) -> bool:
    if typ is None:
        return True
    if isinstance(typ, ast.Name):
        return typ.id in SZEROKIE
    if isinstance(typ, ast.Tuple):
        return any(isinstance(e, ast.Name) and e.id in SZEROKIE for e in typ.elts)
    return False


class TestSzerokichWyjatkow(unittest.TestCase):
    def test_liczba_szerokich_obslug_wyjatkow_nie_rosnie(self) -> None:
        miejsca = szerokie_wyjatki()
        self.assertLessEqual(len(miejsca), LIMIT_SZEROKICH_WYJATKOW,
                             f"Szerokich obsług wyjątków jest {len(miejsca)}, dopuszczalnie {LIMIT_SZEROKICH_WYJATKOW}. Przechwytuj konkretny wyjątek "
                             "(`BladZrodla`, `OSError`…); szeroko wolno tylko na granicy. Ostatnie miejsca:\n" + "\n".join(miejsca[-10:]))

    def test_wykrywanie_obejmuje_krotki_i_gole_except(self) -> None:
        zrodlo = "try:\n    pass\nexcept (OSError, Exception):\n    pass\ntry:\n    pass\nexcept:\n    pass\ntry:\n    pass\nexcept OSError:\n    pass\n"
        drzewo = ast.parse(zrodlo)
        obslugi = [w for w in ast.walk(drzewo) if isinstance(w, ast.ExceptHandler)]
        self.assertEqual([_szeroki(w.type) for w in sorted(obslugi, key=lambda w: w.lineno)], [True, True, False])


if __name__ == "__main__":
    unittest.main()
