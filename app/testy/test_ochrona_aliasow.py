"""Ochrona katalogów po obiekcie: ten sam katalog pod innym aliasem (montowanie wiązane, dowiązanie) jest chroniony tak samo.

Prawdziwe montowanie wiązane wymaga roota, więc scenariusz z montowaniem idzie w osobnej przestrzeni nazw użytkownika
i montowań (`unshare -Urm`) i jest pomijany, gdy system jej nie daje. Pozostałe testy podstawiają drugi punkt montowania:
dwa osobne katalogi, którym podmieniona `tozsamosc` przypisuje tę samą tożsamość, co oryginałom.
"""

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from unittest import mock

from danaco_diagnostic import eksplorator as e
from danaco_diagnostic import kopiowanie as k
from danaco_diagnostic import kosz_wpisy, uprawnienia
from danaco_diagnostic.eksplorator import BladPliku, ZasadyKosza

from .podstawa import PrzypadekZKatalogiem

KATALOG_APLIKACJI = str(Path(__file__).resolve().parent.parent)
SCENARIUSZ_MONTOWANIA = """
import json, subprocess, sys
sys.path.insert(0, sys.argv[1])
from unittest import mock
from danaco_diagnostic import eksplorator as e
korzen = sys.argv[2]
subprocess.run(["mount", "--bind", korzen + "/danaco-nexus", korzen + "/danaco"], check=True)
subprocess.run(["mount", "--bind", korzen + "/danaco-nexus/danaco-services", korzen + "/home/lustro-uslug"], check=True)
wynik = {}
with mock.patch.object(e, "KORZEN_SYSTEMU", korzen):
    for nazwa, sciezka in (("usluga", "/danaco/danaco-services/usluga"), ("projekty", "/danaco/danaco-projects"),
                           ("lustro", "/home/lustro-uslug"), ("projekt", "/danaco/danaco-projects/projekt")):
        try:
            e.zmien_nazwe(korzen + sciezka, "inna-nazwa")
            wynik[nazwa] = "zmieniono"
        except e.BladPliku as odmowa:
            wynik[nazwa] = odmowa.kod
print(json.dumps(wynik))
"""


def _kod(funkcja, *argumenty, **nazwane) -> str:
    try:
        funkcja(*argumenty, **nazwane)
    except BladPliku as odmowa:
        return odmowa.kod
    return "brak-odmowy"


class PodstawaAliasow(PrzypadekZKatalogiem):
    """Fałszywy katalog główny serwera: `danaco-nexus` z usługami i projektami, `usr`, a obok drugi punkt montowania `danaco`."""

    def setUp(self) -> None:
        super().setUp()
        self.korzen = self.katalog / "korzen"
        self.oryginalne = {
            "serwer": self.korzen / "danaco-nexus",
            "uslugi": self.korzen / "danaco-nexus" / "danaco-services",
            "usluga": self.korzen / "danaco-nexus" / "danaco-services" / "usluga",
            "projekty": self.korzen / "danaco-nexus" / "danaco-projects",
            "projekt": self.korzen / "danaco-nexus" / "danaco-projects" / "projekt",
            "usr": self.korzen / "usr",
            "biblioteki": self.korzen / "usr" / "lib",
            "biblioteka": self.korzen / "usr" / "lib" / "modul",
        }
        for sciezka in self.oryginalne.values():
            sciezka.mkdir(parents=True)
        (self.korzen / "home").mkdir()
        self.alias = self.korzen / "danaco"
        self.alias_zrodlo = {
            self.alias: self.oryginalne["serwer"],
            self.alias / "danaco-services": self.oryginalne["uslugi"],
            self.alias / "danaco-services" / "usluga": self.oryginalne["usluga"],
            self.alias / "danaco-projects": self.oryginalne["projekty"],
            self.alias / "danaco-projects" / "projekt": self.oryginalne["projekt"],
        }
        for alias in self.alias_zrodlo:
            alias.mkdir(parents=True, exist_ok=True)
        zalozenie = mock.patch.object(e, "KORZEN_SYSTEMU", str(self.korzen))
        zalozenie.start()
        self.addCleanup(zalozenie.stop)

    @contextlib.contextmanager
    def drugi_punkt_montowania(self, dodatkowe: dict[Path, Path] | None = None) -> Iterator[None]:
        """Katalogi z `alias_zrodlo` (i `dodatkowe`) mają tożsamość swoich oryginałów, jak przy montowaniu wiązanym."""
        oryginal = e.tozsamosc
        mapa = {oryginal(os.stat(alias)): oryginal(os.stat(zrodlo)) for alias, zrodlo in {**self.alias_zrodlo, **(dodatkowe or {})}.items()}
        with mock.patch.object(e, "tozsamosc", lambda st: mapa.get(oryginal(st), oryginal(st))):
            yield


class TestOchronyKatalogowDanaco(PodstawaAliasow):
    def test_oryginaly_sa_chronione_a_zwykly_projekt_nie(self) -> None:
        for chroniony in ("serwer", "uslugi", "usluga", "projekty"):
            with self.subTest(chroniony=chroniony):
                self.assertEqual(_kod(e._chroniona, str(self.oryginalne[chroniony])), "sciezka-chroniona")
        e._chroniona(str(self.oryginalne["projekt"]))

    def test_alias_jako_drugi_punkt_montowania_jest_chroniony_przy_zmianie_nazwy_i_usuwaniu(self) -> None:
        with self.drugi_punkt_montowania():
            for sciezka in (self.alias / "danaco-services", self.alias / "danaco-services" / "usluga", self.alias / "danaco-projects"):
                with self.subTest(sciezka=str(sciezka)):
                    self.assertEqual(_kod(e.zmien_nazwe, str(sciezka), "inna"), "sciezka-chroniona")
                    self.assertEqual(_kod(e.usun, str(sciezka), ZasadyKosza(None), True), "sciezka-chroniona")
                    self.assertEqual(_kod(e._chroniona, str(sciezka)), "sciezka-chroniona")
                    self.assertTrue(sciezka.exists())

    def test_alias_nie_chroni_zwyklych_wpisow_projektu(self) -> None:
        with self.drugi_punkt_montowania():
            e.zmien_nazwe(str(self.alias / "danaco-projects" / "projekt"), "inny")
        self.assertTrue((self.alias / "danaco-projects" / "inny").exists())

    def test_dowiazanie_do_katalogu_serwera_jest_chronione(self) -> None:
        os.symlink(self.oryginalne["serwer"], self.korzen / "home" / "skrot")
        for nazwa in ("danaco-services", "danaco-projects"):
            with self.subTest(nazwa=nazwa):
                self.assertEqual(_kod(e.zmien_nazwe, str(self.korzen / "home" / "skrot" / nazwa), "inna"), "sciezka-chroniona")
        self.assertEqual(_kod(e.zmien_nazwe, str(self.korzen / "home" / "skrot" / "danaco-services" / "usluga"), "inna"), "sciezka-chroniona")
        e.zmien_nazwe(str(self.korzen / "home" / "skrot" / "danaco-projects" / "projekt"), "inny")

    def test_alias_poddrzewa_usr_i_alias_samego_chronionego_wpisu(self) -> None:
        os.symlink(self.oryginalne["usr"], self.korzen / "home" / "uzr")
        self.assertEqual(_kod(e.zmien_nazwe, str(self.korzen / "home" / "uzr" / "lib" / "modul"), "inna"), "sciezka-chroniona")
        lustro = self.korzen / "home" / "lustro"
        lustro.mkdir()
        with self.drugi_punkt_montowania({lustro: self.oryginalne["usluga"]}):
            self.assertEqual(_kod(e.zmien_nazwe, str(lustro), "inna"), "sciezka-chroniona")

    def test_dowiazanie_na_poziomie_serwera_nie_poszerza_ochrony(self) -> None:
        """`/danaco-cache` → `/danaco-server/danaco-cache` na danaco-server: cel jest chroniony jako wpis katalogu serwera, ale jego zawartość nie."""
        (self.oryginalne["serwer"] / "danaco-cache" / "tmp").mkdir(parents=True)
        os.symlink(self.oryginalne["serwer"] / "danaco-cache", self.korzen / "danaco-cache")
        zbior = e.zbior_chronionych()
        self.assertEqual(len(zbior.korzenie_danaco), 1)
        self.assertEqual(_kod(e.zmien_nazwe, str(self.oryginalne["serwer"] / "danaco-cache"), "inna"), "sciezka-chroniona")
        e._chroniona(str(self.oryginalne["serwer"] / "danaco-cache" / "tmp"))

    def test_przeniesienie_chronionego_katalogu_przez_alias_jest_odrzucone(self) -> None:
        cel = self.korzen / "home" / "cel"
        cel.mkdir()
        with self.drugi_punkt_montowania():
            odmowa = _kod(k.przenies, {"sciezka": str(self.alias / "danaco-services" / "usluga"), "katalog": str(cel)}, ZasadyKosza(None), [])
        self.assertEqual(odmowa, "sciezka-chroniona")
        self.assertTrue(self.oryginalne["usluga"].is_dir())

    def test_uprawnienia_chronionego_katalogu_przez_alias_sa_odrzucone(self) -> None:
        zasady = uprawnienia.Zasady()
        with self.drugi_punkt_montowania():
            odmowa = _kod(uprawnienia.otworz_cel, str(self.alias / "danaco-services" / "usluga"), zasady)
            self.assertEqual(odmowa, "uprawnienia-systemowe")
            deskryptor, _ = uprawnienia.otworz_cel(str(self.alias / "danaco-projects" / "projekt"), zasady)
            os.close(deskryptor)

    def test_uprawnienia_wylaczonego_katalogu_przez_alias_sa_odrzucone(self) -> None:
        wylaczony = self.oryginalne["projekt"]
        zasady = uprawnienia.Zasady(wylaczone=(str(wylaczony),))
        with self.drugi_punkt_montowania():
            self.assertEqual(_kod(uprawnienia.otworz_cel, str(self.alias / "danaco-projects" / "projekt"), zasady), "uprawnienia-systemowe")


class TestOchronyKatalogowProgramow(PodstawaAliasow):
    """Katalog programów to szafka z narzędziami: chroniony jest cały jego układ, także pod aliasem `/danaco`."""

    def setUp(self) -> None:
        super().setUp()
        self.programy = self.oryginalne["serwer"] / "danaco-programs"
        self.bin = self.programy / "bin"
        self.program = self.programy / "kod" / "python"
        self.program.mkdir(parents=True)
        self.bin.mkdir()
        self.alias_programow = self.alias / "danaco-programs"
        (self.alias_programow / "bin").mkdir(parents=True)
        (self.alias_programow / "kod" / "python").mkdir(parents=True)
        self.lustra = {
            self.alias_programow: self.programy,
            self.alias_programow / "bin": self.bin,
            self.alias_programow / "kod" / "python": self.program,
        }

    def test_wpisy_programow_sa_chronione_pod_oryginalna_sciezka(self) -> None:
        for sciezka in (self.bin, self.programy / "kod", self.program):
            with self.subTest(sciezka=str(sciezka)):
                self.assertEqual(_kod(e.zmien_nazwe, str(sciezka), "inna"), "sciezka-chroniona")
                self.assertEqual(_kod(e.usun, str(sciezka), ZasadyKosza(None), True), "sciezka-chroniona")
                self.assertTrue(sciezka.exists())

    def test_wpisy_programow_sa_chronione_pod_aliasem(self) -> None:
        with self.drugi_punkt_montowania(self.lustra):
            for sciezka in (self.alias_programow / "bin", self.alias_programow / "kod", self.alias_programow / "kod" / "python"):
                with self.subTest(sciezka=str(sciezka)):
                    self.assertEqual(_kod(e.zmien_nazwe, str(sciezka), "inna"), "sciezka-chroniona")
                    self.assertEqual(_kod(e.usun, str(sciezka), ZasadyKosza(None), True), "sciezka-chroniona")
                    self.assertEqual(_kod(e._chroniona, str(sciezka)), "sciezka-chroniona")
                    self.assertTrue(sciezka.exists())


class TestKoszaPoObiekcie(PodstawaAliasow):
    def setUp(self) -> None:
        super().setUp()
        self.kosz = self.katalog / "kosz"
        self.kosz.mkdir()
        (self.kosz / "stary").write_text("x")
        self.lustro_kosza = self.katalog / "lustro-kosza"
        self.lustro_kosza.mkdir()
        (self.lustro_kosza / "stary").write_text("x")
        self.alias_zrodlo = {self.lustro_kosza: self.kosz, self.lustro_kosza / "stary": self.kosz / "stary"}
        self.korzenie = [kosz_wpisy.Korzen(str(self.kosz), "/")]

    def zasady(self) -> ZasadyKosza:
        return ZasadyKosza(None, korzenie_kosza=kosz_wpisy.tozsamosci_koszy(self.korzenie))

    def test_drugi_punkt_montowania_kosza_jest_tylko_do_odczytu_dla_wszystkich_operacji(self) -> None:
        with self.drugi_punkt_montowania():
            zasady = self.zasady()
            cel = str(self.lustro_kosza / "plik")
            self.assertEqual(_kod(e.zapisz, cel, b"x", None, None, zasady), "kosz-tylko-odczyt")
            self.assertEqual(_kod(e.katalog, cel, zasady), "kosz-tylko-odczyt")
            self.assertEqual(_kod(e.zmien_nazwe, str(self.lustro_kosza / "stary"), "inny", zasady), "kosz-tylko-odczyt")
            self.assertEqual(_kod(e.usun, str(self.lustro_kosza / "stary"), zasady, True), "kosz-tylko-odczyt")
            self.assertEqual(_kod(e.wyslij, str(self.lustro_kosza), "nowy.txt", 1, False, mock.Mock(read=lambda _n: b"x"), zasady), "kosz-tylko-odczyt")
            self.assertEqual(sorted(p.name for p in self.kosz.iterdir()), ["stary"])

    def test_dowiazanie_do_kosza_jest_tylko_do_odczytu(self) -> None:
        os.symlink(self.kosz, self.katalog / "skrot")
        zasady = self.zasady()
        self.assertEqual(_kod(e.zapisz, str(self.katalog / "skrot" / "plik"), b"x", None, None, zasady), "kosz-tylko-odczyt")
        self.assertEqual(_kod(e.zmien_nazwe, str(self.katalog / "skrot" / "stary"), "inny", zasady), "kosz-tylko-odczyt")

    def test_zapis_przez_dowiazanie_do_pliku_w_koszu_jest_odrzucony(self) -> None:
        os.symlink(self.kosz / "stary", self.katalog / "do-starego")
        st = os.stat(self.kosz / "stary")
        wersja = e.wersja_pliku(st)
        self.assertEqual(_kod(e.zapisz, str(self.katalog / "do-starego"), b"nowy", wersja, None, self.zasady()), "kosz-tylko-odczyt")
        self.assertEqual((self.kosz / "stary").read_text(), "x")

    def test_poza_koszem_rozpoznaje_alias_kosza(self) -> None:
        with self.drugi_punkt_montowania():
            self.assertTrue(kosz_wpisy.w_koszu(str(self.lustro_kosza / "stary"), self.korzenie))
            self.assertTrue(kosz_wpisy.w_koszu(str(self.lustro_kosza), self.korzenie))
            self.assertFalse(kosz_wpisy.w_koszu(str(self.katalog / "inne"), self.korzenie))
            self.assertEqual(_kod(k.poza_koszem, str(self.lustro_kosza / "stary"), self.korzenie), "kosz-tylko-odczyt")

    def test_kopiowanie_z_aliasu_kosza_jest_odrzucone(self) -> None:
        cel = self.katalog / "cel"
        cel.mkdir()
        with self.drugi_punkt_montowania():
            odmowa = _kod(k.kopiuj, {"sciezka": str(self.lustro_kosza / "stary"), "katalog": str(cel)}, ZasadyKosza(None), self.korzenie)
            self.assertEqual(odmowa, "kosz-tylko-odczyt")
            odmowa = _kod(k.kopiuj, {"sciezka": str(self.katalog / "cel"), "katalog": str(self.lustro_kosza)}, ZasadyKosza(None), self.korzenie)
            self.assertEqual(odmowa, "kosz-tylko-odczyt")

    def test_wykonaj_przekazuje_tozsamosci_koszy_operacjom(self) -> None:
        przekazane: list[frozenset] = []

        def podglad(operacja, parametry, zasady, wejscie, wyjscie):
            przekazane.append(zasady.korzenie_kosza)

        with mock.patch.object(e, "wykonaj", podglad):
            kosz_wpisy.wykonaj("katalog", {"sciezka": str(self.katalog / "nowy")}, ZasadyKosza(None), mock.Mock(), mock.Mock(), glowny_kosz=self.kosz)
        self.assertEqual(przekazane, [kosz_wpisy.tozsamosci_koszy(kosz_wpisy.znajdz_korzenie(self.kosz))])
        self.assertTrue(przekazane[0])


class TestBrakuWyscigu(PodstawaAliasow):
    """Sprawdzenie i operacja idą przez ten sam otwarty katalog: podmiana katalogu na dowiązanie po sprawdzeniu niczego nie przekieruje."""

    def setUp(self) -> None:
        super().setUp()
        self.a = self.katalog / "a"
        self.b = self.katalog / "b"
        for katalog, tresc in ((self.a, "a"), (self.b, "b")):
            katalog.mkdir()
            (katalog / "plik").write_text(tresc)

    def podmien_a_na_dowiazanie_do_b(self) -> None:
        os.rename(self.a, self.katalog / "a.stary")
        os.symlink(self.b, self.a)

    def test_zmiana_nazwy_dotyczy_katalogu_sprawdzonego(self) -> None:
        oryginal = e.odmow_chronionemu

        def sprawdz_i_podmien(katalog, nazwa):
            wynik = oryginal(katalog, nazwa)
            self.podmien_a_na_dowiazanie_do_b()
            return wynik

        with mock.patch.object(e, "odmow_chronionemu", sprawdz_i_podmien):
            e.zmien_nazwe(str(self.a / "plik"), "nowy")
        self.assertTrue((self.katalog / "a.stary" / "nowy").exists())
        self.assertEqual(sorted(p.name for p in self.b.iterdir()), ["plik"])

    def test_usuwanie_wykrywa_podmiane_sciezki_po_sprawdzeniu(self) -> None:
        oryginal = e.odmow_chronionemu

        def sprawdz_i_podmien(katalog, nazwa):
            wynik = oryginal(katalog, nazwa)
            self.podmien_a_na_dowiazanie_do_b()
            return wynik

        with mock.patch.object(e, "odmow_chronionemu", sprawdz_i_podmien):
            self.assertEqual(_kod(e.usun, str(self.a / "plik"), ZasadyKosza(None), True), "plik-zmieniony")
        self.assertEqual((self.b / "plik").read_text(), "b")

    def test_zapis_idzie_do_otwartego_katalogu(self) -> None:
        oryginal = e._katalog_lub_brak

        def otworz_i_podmien(stos, sciezka):
            wynik = oryginal(stos, sciezka)
            self.podmien_a_na_dowiazanie_do_b()
            return wynik

        with mock.patch.object(e, "_katalog_lub_brak", otworz_i_podmien):
            e.zapisz(str(self.a / "nowy.txt"), "treść".encode(), None)
        self.assertTrue((self.katalog / "a.stary" / "nowy.txt").exists())
        self.assertFalse((self.b / "nowy.txt").exists())

    def test_zapis_w_miejscu_nie_idzie_przez_podmieniona_nazwe(self) -> None:
        plik = self.a / "plik"
        os.link(plik, self.katalog / "druga-nazwa")
        wzor = os.stat(plik)
        os.rename(plik, self.a / "plik.stary")
        os.symlink(self.b / "plik", plik)
        self.assertEqual(_kod(e._zapisz_obok, str(plik), io.BytesIO(b"x"), 1, wzor, "proba"), "plik-zmieniony")
        os.unlink(plik)
        os.mkfifo(plik)
        self.assertEqual(_kod(e._zapisz_obok, str(plik), io.BytesIO(b"x"), 1, wzor, "proba"), "plik-zmieniony")
        self.assertEqual((self.b / "plik").read_text(), "b")
        self.assertEqual((self.a / "plik.stary").read_text(), "a")

    def test_nowy_katalog_powstaje_w_otwartym_katalogu(self) -> None:
        oryginal = e._katalog_lub_brak

        def otworz_i_podmien(stos, sciezka):
            wynik = oryginal(stos, sciezka)
            self.podmien_a_na_dowiazanie_do_b()
            return wynik

        with mock.patch.object(e, "_katalog_lub_brak", otworz_i_podmien):
            e.katalog(str(self.a / "nowy"))
        self.assertTrue((self.katalog / "a.stary" / "nowy").is_dir())
        self.assertFalse((self.b / "nowy").exists())

    def test_przenoszenie_sprawdza_zrodlo_jeszcze_raz_tuz_przed_ruchem(self) -> None:
        cel = self.katalog / "cel"
        cel.mkdir()
        oryginal = k._potwierdz_zrodlo_przed_ruchem

        def zamien_wpis(zrodlo):
            os.rename(self.a / "plik", self.a / "plik.stary")
            (self.a / "plik").write_text("inny wpis")
            oryginal(zrodlo)

        with mock.patch.object(k, "_potwierdz_zrodlo_przed_ruchem", zamien_wpis):
            self.assertEqual(_kod(k.przenies, {"sciezka": str(self.a / "plik"), "katalog": str(cel)}, ZasadyKosza(None), []), "plik-zmieniony")
        self.assertEqual(list(cel.iterdir()), [])


class TestMontowaniaWiazanego(PodstawaAliasow):
    """Prawdziwe montowanie wiązane w przestrzeni nazw użytkownika i montowań (bez roota)."""

    def test_montowanie_wiazane_katalogu_serwera_i_usluga_pod_innym_katalogiem(self) -> None:
        if shutil.which("unshare") is None or shutil.which("mount") is None:
            self.skipTest("brak unshare albo mount")
        proba = subprocess.run(["unshare", "-Urm", "true"], capture_output=True, check=False, timeout=30)
        if proba.returncode != 0:
            self.skipTest("system nie pozwala na przestrzeń nazw montowań bez roota")
        (self.korzen / "home" / "lustro-uslug").mkdir()
        wynik = subprocess.run(["unshare", "-Urm", sys.executable, "-I", "-c", SCENARIUSZ_MONTOWANIA, KATALOG_APLIKACJI, str(self.korzen)],
                               capture_output=True, text=True, check=False, timeout=60)
        self.assertEqual(wynik.returncode, 0, wynik.stderr)
        self.assertEqual(json.loads(wynik.stdout), {"usluga": "sciezka-chroniona", "projekty": "sciezka-chroniona", "lustro": "sciezka-chroniona",
                                                    "projekt": "zmieniono"})
        self.assertTrue(self.oryginalne["usluga"].is_dir())
