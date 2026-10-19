"""Rejestr modułów akcji (`akcje/rejestr.py`): każdy moduł domeny spełnia protokół `ModulAkcji`, nazwy akcji się nie powtarzają, a listy specjalne
(`AKCJE_ODCZYTU`, `AKCJE_JEDNOCZESNE_POJEDYNCZO`, `TYLKO_LOKALNIE`, `SEKRETY`, `WALIDATORY_CELU`) powstają wyłącznie z modułów rejestru.

Pełną listę nazw akcji i ich przynależność do list specjalnych zamraża `kontraktowe/test_lista_akcji.py` (`kontrakt/akcje.json`); tu jest budowa rejestru
i zgodność modułów z protokołem. Protokół ma `AKCJE` jako krotkę nazw (a nie słownik opisów): opis akcji zależy od celu i stanu serwera, więc
powstaje dopiero w `przygotuj` jako `OpisAkcji`.
"""

import ast
import inspect
import re
import unittest
from pathlib import Path
from unittest import mock

from danaco_diagnostic import akcje
from danaco_diagnostic.akcje import cele, rejestr
from danaco_diagnostic.akcje.rejestr import REJESTR, ModulAkcji
from danaco_diagnostic.domeny.serwery import polaczenia
from danaco_diagnostic.uwierzytelnianie import BladAkcji

KORZEN_PAKIETU = Path(akcje.__file__).resolve().parent.parent
WZOR_NAZWY_AKCJI = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
LISTY_OPCJONALNE = ("ODCZYTU", "POJEDYNCZO", "LOKALNE")
# Pakiety (poza `domeny`), z których `akcje/` może importować: pozostałe nazwy w korzeniu pakietu to aliasy zgodności (etap 1 migracji).
DOZWOLONE_PAKIETY_IMPORTU = {"domeny", "rdzen", "zbieracze", "wspolne", "ustawienia", "uwierzytelnianie"}


def nazwa_modulu(modul: object) -> str:
    return modul.__name__.removeprefix("danaco_diagnostic.")


class TestProtokoluModulow(unittest.TestCase):
    def test_kazdy_modul_rejestru_spelnia_protokol(self) -> None:
        for modul in REJESTR:
            with self.subTest(modul=nazwa_modulu(modul)):
                self.assertIsInstance(modul, ModulAkcji)

    def test_modul_rejestru_lezy_w_domenie_a_nie_w_aliasie_z_korzenia(self) -> None:
        for modul in REJESTR:
            with self.subTest(modul=nazwa_modulu(modul)):
                sciezka = Path(modul.__file__).resolve().relative_to(KORZEN_PAKIETU)
                self.assertEqual(sciezka.parts[0], "domeny", f"{sciezka} nie jest modułem domeny")

    def test_rejestr_bez_powtorzonego_modulu(self) -> None:
        self.assertEqual(len({id(modul) for modul in REJESTR}), len(REJESTR))

    def test_nazwy_akcji_modulu_to_niepusta_krotka_unikalnych_nazw(self) -> None:
        for modul in REJESTR:
            with self.subTest(modul=nazwa_modulu(modul)):
                self.assertIsInstance(modul.AKCJE, tuple)
                self.assertTrue(modul.AKCJE)
                self.assertEqual(len(set(modul.AKCJE)), len(modul.AKCJE))
                for akcja in modul.AKCJE:
                    self.assertRegex(akcja, WZOR_NAZWY_AKCJI)
                    self.assertEqual(akcja, WZOR_NAZWY_AKCJI.fullmatch(akcja).group(0))

    def test_listy_opcjonalne_modulu_sa_podzbiorem_jego_akcji(self) -> None:
        for modul in REJESTR:
            for lista in LISTY_OPCJONALNE:
                with self.subTest(modul=nazwa_modulu(modul), lista=lista):
                    self.assertLessEqual(set(getattr(modul, lista, ())), set(modul.AKCJE))

    def test_sygnatury_funkcji_protokolu(self) -> None:
        """Walidator dostaje (akcja, cel), a przygotowanie i wykonanie (kontekst, ustawienia, akcja, cel); przygotowanie zwraca `OpisAkcji`."""
        for modul in REJESTR:
            with self.subTest(modul=nazwa_modulu(modul)):
                self.assertEqual(len(inspect.signature(modul.waliduj_cel).parameters), 2)
                self.assertEqual(len(inspect.signature(modul.przygotuj).parameters), 4)
                self.assertEqual(len(inspect.signature(modul.wykonaj).parameters), 4)
                zwracany = inspect.signature(modul.przygotuj).return_annotation
                self.assertEqual(getattr(zwracany, "__name__", zwracany), "OpisAkcji")

    def test_walidator_odrzuca_cel_ktory_nie_jest_slownikiem(self) -> None:
        for akcja, modul in rejestr.MODULY.items():
            for cel in ("tekst", 123, ["x"]):
                with self.subTest(akcja=akcja, cel=cel), self.assertRaises(BladAkcji) as kontekst:
                    modul.waliduj_cel(akcja, cel)
                self.assertEqual(kontekst.exception.kod, "zle-zadanie")


class TestSkladaniaList(unittest.TestCase):
    def test_zadna_akcja_nie_jest_w_dwoch_modulach(self) -> None:
        nazwy = [akcja for modul in REJESTR for akcja in modul.AKCJE]
        self.assertEqual(len(nazwy), len(set(nazwy)))
        self.assertEqual(len(rejestr.MODULY), len(nazwy))

    def test_kolizja_nazw_miedzy_modulami_konczy_sie_bledem_z_nazwami_modulow(self) -> None:
        kopia = mock.Mock(spec=REJESTR[0], AKCJE=REJESTR[0].AKCJE)
        kopia.__name__ = "kopia"
        with self.assertRaises(RuntimeError) as kontekst:
            rejestr._po_akcjach((REJESTR[0], kopia))
        self.assertIn(REJESTR[0].AKCJE[0], str(kontekst.exception))
        self.assertIn(REJESTR[0].__name__, str(kontekst.exception))

    def test_akcje_to_akcje_modulow_i_akcje_wewnetrzne(self) -> None:
        self.assertEqual(sorted(rejestr.AKCJE), sorted((*(a for m in REJESTR for a in m.AKCJE), *rejestr.AKCJE_WEWNETRZNE)))
        self.assertEqual(sorted(rejestr.AKCJE_WEWNETRZNE), ["odswiez-stan-kosza"])

    def test_listy_specjalne_to_suma_ogloszen_modulow_i_wyjatkow_rejestru(self) -> None:
        self.assertEqual(
            sorted(rejestr.AKCJE_ODCZYTU), sorted((*(a for m in REJESTR for a in getattr(m, "ODCZYTU", ())), *rejestr.AKCJE_WEWNETRZNE)),
        )
        self.assertEqual(
            sorted(rejestr.AKCJE_JEDNOCZESNE_POJEDYNCZO),
            sorted((*(a for m in REJESTR for a in getattr(m, "POJEDYNCZO", ())), *rejestr.POJEDYNCZO_BEZ_OGLOSZENIA)),
        )
        self.assertEqual(rejestr.TYLKO_LOKALNIE, frozenset(a for m in REJESTR for a in getattr(m, "LOKALNE", ())))

    def test_akcje_polaczen_sa_zgloszone_przez_ich_modul(self) -> None:
        """Etap 2d: odczyt i naprawa połączeń nie są już wpisane w `Akcje`, tylko ogłoszone przez `domeny/serwery/polaczenia.py`."""
        self.assertIs(rejestr.MODULY[polaczenia.AKCJA_TESTU], polaczenia)
        self.assertIs(rejestr.MODULY[polaczenia.AKCJA_NAPRAWY], polaczenia)
        self.assertIn(polaczenia.AKCJA_TESTU, rejestr.AKCJE_ODCZYTU)
        self.assertIn(polaczenia.AKCJA_NAPRAWY, rejestr.AKCJE_JEDNOCZESNE_POJEDYNCZO)

    def test_walidatory_obejmuja_wszystkie_akcje_takze_wewnetrzne(self) -> None:
        self.assertEqual(sorted(rejestr.WALIDATORY_CELU), sorted(rejestr.AKCJE))
        self.assertEqual(rejestr.WALIDATORY_CELU["odswiez-stan-kosza"]({}), {})
        with self.assertRaises(BladAkcji) as kontekst:
            rejestr.WALIDATORY_CELU["odswiez-stan-kosza"]({"x": 1})
        self.assertEqual(kontekst.exception.kod, "zle-zadanie")

    def test_walidator_rejestru_to_walidator_modulu_z_nazwa_akcji(self) -> None:
        for akcja, modul in rejestr.MODULY.items():
            with self.subTest(akcja=akcja):
                walidator = rejestr.WALIDATORY_CELU[akcja]
                self.assertIs(walidator.func, modul.waliduj_cel)
                self.assertEqual(walidator.args, (akcja,))

    def test_walidator_polaczen_przyjmuje_jedno_polaczenie_albo_wszystkie(self) -> None:
        walidator = rejestr.WALIDATORY_CELU[polaczenia.AKCJA_NAPRAWY]
        self.assertEqual(walidator({"polaczenie": "tunel"}), {"polaczenie": "tunel"})
        self.assertEqual((walidator({}), walidator(None)), ({}, {}))
        for cel in ({"polaczenie": "Zły Cel!"}, {"inne": 1}, {"polaczenie": "tunel", "x": 1}, {"polaczenie": 5}):
            with self.subTest(cel=cel), self.assertRaises(BladAkcji) as kontekst:
                walidator(cel)
            self.assertEqual(kontekst.exception.kod, "zle-zadanie")

    def test_sekrety_dotycza_akcji_rejestru(self) -> None:
        self.assertLessEqual(set(rejestr.SEKRETY), set(rejestr.AKCJE))
        for akcja, walidator in rejestr.SEKRETY.items():
            with self.subTest(akcja=akcja):
                self.assertTrue(callable(walidator))

    def test_listy_pakietu_akcje_sa_listami_rejestru(self) -> None:
        """`danaco_diagnostic.akcje.*` (fasada) pokazuje te same obiekty, co rejestr: nic nie składa list po swojemu."""
        for nazwa in ("AKCJE", "AKCJE_ODCZYTU", "AKCJE_JEDNOCZESNE_POJEDYNCZO", "TYLKO_LOKALNIE", "SEKRETY", "WALIDATORY_CELU"):
            with self.subTest(lista=nazwa):
                self.assertIs(getattr(akcje, nazwa), getattr(rejestr, nazwa))


class TestRozsylaniaAkcji(unittest.TestCase):
    def test_przygotuj_i_wykonaj_trafiaja_do_modulu_akcji(self) -> None:
        k, u, cel = object(), object(), {"polaczenie": "tunel"}
        with mock.patch.object(polaczenia, "przygotuj", return_value="opis") as przygotuj, \
                mock.patch.object(polaczenia, "wykonaj", return_value={"komunikat": "ok"}) as wykonaj:
            self.assertEqual(rejestr.przygotuj(k, u, polaczenia.AKCJA_NAPRAWY, cel), "opis")
            self.assertEqual(rejestr.wykonaj(k, u, polaczenia.AKCJA_NAPRAWY, cel), {"komunikat": "ok"})
        przygotuj.assert_called_once_with(k, u, polaczenia.AKCJA_NAPRAWY, cel)
        wykonaj.assert_called_once_with(k, u, polaczenia.AKCJA_NAPRAWY, cel)

    def test_nieznana_akcja_nie_ma_modulu(self) -> None:
        with self.assertRaises(KeyError):
            rejestr.wykonaj(object(), object(), "akcja-ktorej-nie-ma", {})

    def test_wymaga_hasla_pyta_modul_tylko_gdy_go_ma(self) -> None:
        z_ogloszeniem = [m for m in REJESTR if hasattr(m, "wymaga_hasla")]
        bez_ogloszenia = [m for m in REJESTR if not hasattr(m, "wymaga_hasla")]
        self.assertTrue(z_ogloszeniem and bez_ogloszenia)
        akcja = bez_ogloszenia[0].AKCJE[0]
        self.assertFalse(rejestr.wymaga_hasla(object(), akcja, {}))
        modul = z_ogloszeniem[0]
        with mock.patch.object(modul, "wymaga_hasla", return_value=True) as pyta:
            self.assertTrue(rejestr.wymaga_hasla("ustawienia", modul.AKCJE[0], {"a": 1}))
        pyta.assert_called_once_with("ustawienia", modul.AKCJE[0], {"a": 1})
        self.assertFalse(rejestr.wymaga_hasla(object(), "akcja-ktorej-nie-ma", {}))


class TestImportowPakietuAkcje(unittest.TestCase):
    """Kryterium odbioru C.6: pakiet `akcje/` sięga po moduły ich nowymi ścieżkami, nie przez aliasy zgodności z korzenia pakietu."""

    def importy_pakietu(self) -> list[tuple[str, int, str | None, list[str]]]:
        wynik = []
        for plik in sorted((KORZEN_PAKIETU / "akcje").glob("*.py")):
            for wezel in ast.walk(ast.parse(plik.read_text(encoding="utf-8"))):
                if isinstance(wezel, ast.ImportFrom):
                    wynik.append((plik.name, wezel.level, wezel.module, [a.name for a in wezel.names]))
        return wynik

    def test_zadnego_importu_wprost_z_korzenia_pakietu(self) -> None:
        for plik, poziom, modul, nazwy in self.importy_pakietu():
            with self.subTest(plik=plik, modul=modul, nazwy=nazwy):
                self.assertFalse(poziom == 2 and modul is None, "`from .. import <alias>` sięga po alias zgodności")

    def test_importy_z_nadrzednego_pakietu_tylko_z_dozwolonych_podpakietow(self) -> None:
        for plik, poziom, modul, _ in self.importy_pakietu():
            if poziom == 2 and modul is not None:
                with self.subTest(plik=plik, modul=modul):
                    self.assertIn(modul.split(".")[0], DOZWOLONE_PAKIETY_IMPORTU)


class TestRozmiaruWykonania(unittest.TestCase):
    def test_wykonanie_ma_najwyzej_400_wierszy(self) -> None:
        """A01-08: klasa `Akcje` nie rośnie z powrotem w skład modułów; nowe akcje dopisuje się w modułach domen i w `REJESTR`."""
        wiersze = len((KORZEN_PAKIETU / "akcje" / "wykonanie.py").read_text(encoding="utf-8").splitlines())
        self.assertLessEqual(wiersze, 400)

    def test_wykonanie_nie_zawiera_tresci_akcji_domen(self) -> None:
        """Dispatch idzie przez rejestr: w `Akcje` nie ma metod zależnych od konkretnej akcji (dawne `_przygotuj_*`, `_wykonaj_*`)."""
        nazwy = {nazwa for nazwa in dir(akcje.Akcje) if nazwa.startswith(("_przygotuj_", "_wykonaj_", "_napraw_", "_plan_"))}
        self.assertEqual(nazwy, set())

    def test_cele_pusty_jest_jedynym_walidatorem_akcji_wewnetrznej(self) -> None:
        self.assertIs(rejestr.WALIDATORY_CELU["odswiez-stan-kosza"], cele.cel_pusty)


if __name__ == "__main__":
    unittest.main()
