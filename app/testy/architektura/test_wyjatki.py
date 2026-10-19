"""Wyjątki programu (projekt architektury, rozdz. B.5).

1. Szerokie przechwytywanie błędów: `except Exception`, `except BaseException` i goły `except:` wolno stosować tylko na granicach (pętla wątku,
   `bezpiecznie()`, HTTP, polecenia), z komentarzem `# noqa: BLE001 — powód`. Po fali 1 i zapisie atomowym historii alarmów jest ich 61 (65 w stanie
   wyjściowym zapadki), w tym 11 w `serwer.py`, `usluga.py` i `akcje.py`, które fala 2 rozbija; liczba ma tylko maleć (zapadka). Docelowo kilkanaście,
   wszystkie na granicach; lista miejsc zamiast liczby wejdzie w fali 3, gdy te obsługi przestaną się przenosić między plikami.
2. Jedna hierarchia: klasy wyjątków dziedziczą z `BladProgramu` (`rdzen/bledy.py`). Klasy spoza niej są zamrożone z powodem poniżej i ich
   przybywać nie może; wyjątek domeny, który kończy w odpowiedzi HTTP, dziedziczy z `BladAkcji`."""

import ast
import unittest
import warnings
from pathlib import Path

KORZEN_PAKIETU = Path(__file__).resolve().parents[2] / "danaco_diagnostic"
PLIK_HIERARCHII = "rdzen/bledy.py"
KORZEN_HIERARCHII = "BladProgramu"
LIMIT_SZEROKICH_WYJATKOW = 61
SZEROKIE = {"Exception", "BaseException"}
WYJATKI_WBUDOWANE = frozenset({"Exception", "BaseException", "ValueError", "RuntimeError", "OSError", "KeyError", "TypeError", "LookupError", "ArithmeticError"})
# Klasa wyjątku poza hierarchią `BladProgramu` → powód. Błąd wewnętrzny modułu (łapany w nim samym) może zostać; wyjątek, który wychodzi poza
# moduł jako odmowa dla strony, ma dziedziczyć z `BladAkcji` (do W11 należy `BladToo`).
POZA_HIERARCHIA_ZAMROZONE = {
    "BladToo": "do W11: odmowa rdzenia Danaco Too, tłumaczona na odpowiedź w trasach — ma dziedziczyć z `BladAkcji`",
    "BladCbor": "wewnętrzny błąd dekodera CBOR (WebAuthn), łapany w `klucze_dostepu`",
    "BladKatalogu": "błąd katalogu komponentów interfejsu (narzędzie składania strony), poza odpowiedziami API",
    "BladManifestu": "błąd manifestu interfejsu (narzędzie składania strony), poza odpowiedziami API",
    "BladBazy": "wewnętrzny błąd czytnika bazy MMDB (domena odwiedzin), łapany w geolokalizacji",
    "BladPobierania": "wewnętrzny błąd pobierania bazy geolokalizacji (domena odwiedzin)",
    "BladSearchConsole": "wewnętrzny błąd klienta Search Console (domena odwiedzin)",
    "BladGoogle": "wewnętrzny błąd klienta rozpoznawania mowy Google (domena asystenta)",
    "BladDns": "wewnętrzny błąd zapytania DNS (`wspolne/dns_publiczny.py`)",
    "AclNieobslugiwane": "wewnętrzny sygnał modułu list ACL (system plików bez ACL), łapany przez wołających",
    "AclUszkodzone": "wewnętrzny błąd formatu atrybutu ACL (`ValueError`), łapany przez wołających",
    "NiebezpiecznaSciezka": "wewnętrzny błąd zapisu kluczy SSH konta (`OSError` z komunikatem po polsku), tłumaczony na odmowę w module kluczy",
    "NieobslugiwanyHarmonogram": "wewnętrzny błąd opisu harmonogramu po polsku (`ValueError`), łapany w opisach zadań",
    "BladPliku": "inna klasa o tej nazwie: błąd treści pliku kontroli aplikacji (`zbieracze/kontrole_zewnetrzne.py`), nie odmowa operacji na plikach",
}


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


def _nazwa_bazy(baza: ast.expr) -> str | None:
    if isinstance(baza, ast.Name):
        return baza.id
    return baza.attr if isinstance(baza, ast.Attribute) else None


def klasy_wyjatkow_poza_hierarchia(zrodla: dict[str, str]) -> dict[str, list[str]]:
    """Nazwa klasy wyjątku → ścieżki plików z jej definicją, dla definicji spoza hierarchii `BladProgramu`.

    Wyjątek to klasa, której łańcuch baz (po nazwach, w obrębie podanych źródeł) dochodzi do wbudowanego wyjątku; należy do hierarchii, gdy dochodzi
    do `BladProgramu` albo jest zdefiniowana w `rdzen/bledy.py`. Dwie klasy o tej samej nazwie w różnych plikach są oceniane osobno; klasy
    prywatne (`_Nazwa`) są wewnętrzne dla modułu i nie podlegają inwentarzowi."""
    definicje = [(sciezka, wezel.name, {n for n in map(_nazwa_bazy, wezel.bases) if n})
                 for sciezka, zrodlo in zrodla.items() for wezel in ast.walk(ast.parse(zrodlo)) if isinstance(wezel, ast.ClassDef)]
    bazy: dict[str, set[str]] = {}
    for _, nazwa, bazy_klasy in definicje:
        bazy.setdefault(nazwa, set()).update(bazy_klasy)
    rodzina = {KORZEN_HIERARCHII} | {nazwa for sciezka, nazwa, _ in definicje if sciezka == PLIK_HIERARCHII}
    w_hierarchii = {i for i, (sciezka, _, _) in enumerate(definicje) if sciezka == PLIK_HIERARCHII}
    zmiana = True
    while zmiana:
        zmiana = False
        for i, (_, nazwa, bazy_klasy) in enumerate(definicje):
            if i not in w_hierarchii and bazy_klasy & rodzina:
                w_hierarchii.add(i)
                rodzina.add(nazwa)
                zmiana = True

    def wyjatek(nazwa: str, odwiedzone: frozenset[str] = frozenset()) -> bool:
        return nazwa in WYJATKI_WBUDOWANE or (nazwa not in odwiedzone and any(wyjatek(b, odwiedzone | {nazwa}) for b in bazy.get(nazwa, ())))

    poza: dict[str, list[str]] = {}
    for i, (sciezka, nazwa, _) in enumerate(definicje):
        if i not in w_hierarchii and not nazwa.startswith("_") and wyjatek(nazwa):
            poza.setdefault(nazwa, []).append(sciezka)
    return {nazwa: sorted(pliki) for nazwa, pliki in sorted(poza.items())}


def zrodla_pakietu(korzen: Path = KORZEN_PAKIETU) -> dict[str, str]:
    return {p.relative_to(korzen).as_posix(): p.read_text(encoding="utf-8") for p in sorted(korzen.rglob("*.py")) if "__pycache__" not in p.parts}


class TestSzerokichWyjatkow(unittest.TestCase):
    def test_liczba_szerokich_obslug_wyjatkow_nie_rosnie(self) -> None:
        miejsca = szerokie_wyjatki()
        self.assertLessEqual(len(miejsca), LIMIT_SZEROKICH_WYJATKOW,
                             f"Szerokich obsług wyjątków jest {len(miejsca)}, dopuszczalnie {LIMIT_SZEROKICH_WYJATKOW}. Przechwytuj konkretny wyjątek "
                             "(`BladZrodla`, `OSError`…); szeroko wolno tylko na granicy. Ostatnie miejsca:\n" + "\n".join(miejsca[-10:]))
        if len(miejsca) < LIMIT_SZEROKICH_WYJATKOW:  # mniej jest dozwolone; ostrzeżenie przypomina o obniżeniu limitu
            warnings.warn(f"Szerokich obsług wyjątków jest {len(miejsca)}, a limit to {LIMIT_SZEROKICH_WYJATKOW}: obniż LIMIT_SZEROKICH_WYJATKOW.", stacklevel=1)

    def test_wykrywanie_obejmuje_krotki_i_gole_except(self) -> None:
        zrodlo = "try:\n    pass\nexcept (OSError, Exception):\n    pass\ntry:\n    pass\nexcept:\n    pass\ntry:\n    pass\nexcept OSError:\n    pass\n"
        drzewo = ast.parse(zrodlo)
        obslugi = [w for w in ast.walk(drzewo) if isinstance(w, ast.ExceptHandler)]
        self.assertEqual([_szeroki(w.type) for w in sorted(obslugi, key=lambda w: w.lineno)], [True, True, False])


class TestHierarchiiWyjatkow(unittest.TestCase):
    def test_klasy_wyjatkow_poza_hierarchia_nie_przybywaja(self) -> None:
        poza = klasy_wyjatkow_poza_hierarchia(zrodla_pakietu())
        nowe = sorted(f"{nazwa} ({', '.join(pliki)})" for nazwa, pliki in poza.items() if nazwa not in POZA_HIERARCHIA_ZAMROZONE)
        self.assertEqual(nowe, [], "Nowa klasa wyjątku poza hierarchią `BladProgramu`: dziedzicz z `BladAkcji` (odmowa dla strony), `BladZrodla` "
                                  "(źródło danych) albo `BladUstawien`, a zasadny wyjątek wewnętrzny modułu uzasadnij na liście POZA_HIERARCHIA_ZAMROZONE:\n" + "\n".join(nowe))

    def test_zamrozone_klasy_maja_powod(self) -> None:
        for nazwa, powod in POZA_HIERARCHIA_ZAMROZONE.items():
            with self.subTest(klasa=nazwa):
                self.assertTrue(powod.strip())

    def test_wyjatki_domen_z_odpowiedzi_api_naleza_do_hierarchii(self) -> None:
        poza = klasy_wyjatkow_poza_hierarchia(zrodla_pakietu())
        for nazwa in ("BladAkcji", "BladKosztow", "BladZlecen", "BladWydania", "BladMiejsca", "BladDostepu", "BladTunelu", "BladMaszyn", "BladNetlink"):
            with self.subTest(klasa=nazwa):
                self.assertNotIn(nazwa, poza, f"{nazwa} wypadła z hierarchii")
        self.assertEqual(poza.get("BladPliku"), ["zbieracze/kontrole_zewnetrzne.py"], "klasa `BladPliku` z rdzenia należy do hierarchii, inna o tej nazwie nie")

    def test_wykrywanie_hierarchii_na_probnych_zrodlach(self) -> None:
        zrodla = {
            "rdzen/bledy.py": "class BladProgramu(Exception): pass\nclass BladAkcji(BladProgramu): pass\n",
            "a.py": "from .rdzen.bledy import BladAkcji\nclass BladA(BladAkcji): pass\nclass BladB(BladA): pass\nclass BladC(ValueError): pass\n"
                    "class BladD(BladC): pass\nclass Zwykla: pass\nclass BladE(Zwykla): pass\n",
            "b.py": "from .rdzen import bledy\nclass BladF(bledy.BladAkcji): pass\n",
        }
        self.assertEqual(klasy_wyjatkow_poza_hierarchia(zrodla), {"BladC": ["a.py"], "BladD": ["a.py"]})
        zrodla = {"rdzen/bledy.py": "class BladProgramu(Exception): pass\nclass BladPliku(BladProgramu): pass\n", "c.py": "class BladPliku(ValueError): pass\nclass _Wewn(OSError): pass\n"}
        self.assertEqual(klasy_wyjatkow_poza_hierarchia(zrodla), {"BladPliku": ["c.py"]})


if __name__ == "__main__":
    unittest.main()
