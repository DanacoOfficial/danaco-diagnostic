"""Wyścigi z dowiązaniami w operacjach eksploratora i kosza: inne konto podmienia człon ścieżki na dowiązanie między sprawdzeniem
a operacją. Każdy test wstrzykuje podmianę w miejscu, w którym operacja przechodzi od sprawdzenia do działania (hak w funkcji,
którą operacja wtedy woła), i sprawdza, że katalog obcy (za dowiązaniem) został nietknięty.

Dowiązanie obecne w ścieżce już w chwili żądania jest rozwijane (tak działał i działa eksplorator); chronione jest to, że operacja
dotyczy dokładnie tego, co sprawdzono. Testy z `realpath_z_podmiana` dotyczą okna między rozwiązaniem ścieżki a otwarciem katalogu
(po poprawce dowiązanie podstawione w tym oknie to odmowa). `TestFunkcjiPomocniczych` sprawdza wspólne funkcje względem deskryptora.
"""

import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from danaco_diagnostic import archiwum_zip, dyski_szczegoly, eksplorator as e, konta_bezpieczenstwo as kb, kopiowanie as k, kosz_wpisy
from danaco_diagnostic.dostep import BladDostepu
from danaco_diagnostic.domeny.pliki import pliki_krytyczne
from danaco_diagnostic.eksplorator import BladPliku, ZasadyKosza
from danaco_diagnostic.wspolne import sciezki
from danaco_diagnostic.uwierzytelnianie import BladAkcji

from .podstawa import PrzypadekZKatalogiem, ustawienia_probne
from .test_dostep import PodstawaDostepu, wiersz_klucza
from .test_dostep_klucz import ZSshKeygen
from .test_konta_bezpieczenstwo import PodstawaUsuwania
from .test_kosz_wpisy import PodstawaKosza, nazwa_wpisu

PRAWDZIWE_REALPATH = os.path.realpath
PRAWDZIWE_LEXISTS = os.path.lexists
PRAWDZIWE_RUN = subprocess.run
PRAWDZIWE_USUN_WPIS = e.usun_wpis


def _kod(funkcja, *argumenty, **nazwane) -> str:
    try:
        funkcja(*argumenty, **nazwane)
    except BladPliku as odmowa:
        return odmowa.kod
    return "brak-odmowy"


def _zawartosc(katalog: Path) -> dict[str, str]:
    wynik = {}
    for sciezka in sorted(katalog.rglob("*")):
        wzgledna = str(sciezka.relative_to(katalog))
        wynik[wzgledna] = "katalog" if sciezka.is_dir() and not sciezka.is_symlink() else sciezka.read_bytes().decode("utf-8", "replace")
    return wynik


class PodstawaWyscigow(PrzypadekZKatalogiem):
    """`praca` to katalog, na którym działa operacja; `obcy` to katalog, do którego prowadzi podstawione dowiązanie (miejsce,
    którego operacja nie może zmienić). Oba mają wpis `plik`, więc przekierowanie od razu widać.

    Oba leżą w katalogu `wspolny` z zapisem dla grupy i innych kont (0777 bez sticky): inne konto mogłoby w nim podmienić `praca` na
    dowiązanie, więc `nazwy_zmienia_tylko_zaufany` daje False i nakładka rm dostaje próbkę zamiast ścieżki tekstowej. Założenie jest
    zapisane jawnie w katalogu testu, bo inaczej zależałoby od katalogu tymczasowego i konta (jako root w `/tmp` wszyscy przodkowie
    są zaufani i te same testy padały)."""

    def setUp(self) -> None:
        super().setUp()
        self.wspolny = self.katalog / "wspolny"
        self.wspolny.mkdir(mode=0o777)
        os.chmod(self.wspolny, 0o777)
        self.praca = self.wspolny / "praca"
        self.obcy = self.wspolny / "obcy"
        self.stary = self.wspolny / "praca.stary"
        for katalog, tresc in ((self.praca, "mój"), (self.obcy, "cudzy")):
            (katalog / "pod").mkdir(parents=True)
            (katalog / "plik").write_text(tresc, encoding="utf-8")
        self.kosz = self.katalog / "kosz"
        self.kosz.mkdir()
        self.nakladka = self.katalog / "rm-kosz"
        self.nakladka.write_text(
            f'#!/bin/sh\n[ "$1" = -r ] && [ "$2" = -- ] || exit 9\nexec mv -- "$3" "{self.kosz}/2026-10-10T00-00-00-$$-1_$(basename "$3")"\n',
            encoding="utf-8")
        self.nakladka.chmod(0o755)
        self.zasady = ZasadyKosza(self.nakladka)
        self.obcy_przed = _zawartosc(self.obcy)
        self.podmieniono = False

    def podmien(self) -> None:
        """Konto z prawem zapisu do katalogu nadrzędnego zamienia `praca` na dowiązanie do `obcy`."""
        if not self.podmieniono:
            self.podmieniono = True
            os.rename(self.praca, self.stary)
            os.symlink(self.obcy, self.praca)

    def assertObcyNietkniety(self) -> None:
        self.assertTrue(self.podmieniono, "hak nie podmienił katalogu")
        self.assertEqual(_zawartosc(self.obcy), self.obcy_przed)

    def realpath_z_podmiana(self, cel: Path):
        """`os.path.realpath`, które podmienia katalog tuż po rozwiązaniu ścieżki prowadzącej do `cel` (przed otwarciem). Operacja
        działa wtedy w podkatalogu `pod`, bo podmieniony człon musi być pośredni (ostatni otwierano już z `O_NOFOLLOW`)."""

        def realpath(sciezka, *argumenty, **nazwane):
            wynik = PRAWDZIWE_REALPATH(sciezka, *argumenty, **nazwane)
            if not self.podmieniono and isinstance(wynik, str) and (wynik == str(cel) or wynik.startswith(str(cel) + "/")):
                self.podmien()
            return wynik

        return mock.patch("os.path.realpath", side_effect=realpath)

    def nakladka_z_podmiana(self):
        """`subprocess.run`, które podmienia katalog tuż przed uruchomieniem nakładki rm (po wszystkich sprawdzeniach)."""

        def run(polecenie, *argumenty, **nazwane):
            if polecenie and polecenie[0] in (str(self.nakladka), "/usr/bin/rm"):
                self.podmien()
            return PRAWDZIWE_RUN(polecenie, *argumenty, **nazwane)

        return mock.patch("subprocess.run", side_effect=run)


class TestWyscigowZapisu(PodstawaWyscigow):
    def test_zapis_nie_nadpisze_pliku_za_katalogiem_podmienionym_po_sprawdzeniu_wersji(self) -> None:
        wersja = e.wersja_pliku(os.stat(self.praca / "plik"))
        oryginal = e._katalog_lub_brak

        def podmien_i_otworz(stos, sciezka):
            self.podmien()
            return oryginal(stos, sciezka)

        with mock.patch.object(e, "_katalog_lub_brak", podmien_i_otworz):
            _kod(e.zapisz, str(self.praca / "plik"), "nowa treść".encode(), wersja)
        self.assertObcyNietkniety()
        self.assertEqual((self.stary / "plik").read_text(encoding="utf-8"), "mój")

    def test_plik_krytyczny_rozpoznany_w_katalogu_faktycznego_zapisu(self) -> None:
        """Katalog podmieniony po rozwiązaniu ścieżki, a przed jego otwarciem: o pliku krytycznym (sprawdzenie programem
        narzędziowym) decyduje katalog, do którego zapis faktycznie idzie, nie tekst ścieżki sprzed podmiany."""
        oryginal = e._katalog_lub_brak

        def podmien_i_otworz(stos, sciezka):
            self.podmien()
            return oryginal(stos, sciezka)

        krytyczne = (("sudoers", re.compile("^" + re.escape(str(self.obcy)) + "/")),)
        with mock.patch.object(e, "_katalog_lub_brak", podmien_i_otworz), mock.patch.object(pliki_krytyczne, "KRYTYCZNE", krytyczne), \
                mock.patch.object(e, "_sprawdz_krytyczny", side_effect=BladPliku("walidacja-nieudana", "Program odrzucił zmianę")) as sprawdz:
            kod = _kod(e.zapisz, str(self.praca / "nowy.txt"), b"x", None)
        self.assertObcyNietkniety()
        self.assertEqual(kod, "walidacja-nieudana")
        sprawdz.assert_called_once()

    def test_wyslany_plik_krytyczny_rozpoznany_w_katalogu_faktycznego_zapisu(self) -> None:
        """Jak przy zapisie z edytora: o sprawdzeniu programem narzędziowym decyduje katalog, do którego wysłany plik faktycznie trafia."""
        oryginal = e._katalog_lub_brak

        def podmien_i_otworz(stos, sciezka):
            self.podmien()
            return oryginal(stos, sciezka)

        krytyczne = (("sudoers", re.compile("^" + re.escape(str(self.obcy)) + "/")),)
        with mock.patch.object(e, "_katalog_lub_brak", podmien_i_otworz), mock.patch.object(pliki_krytyczne, "KRYTYCZNE", krytyczne), \
                mock.patch.object(e, "_sprawdz_krytyczny", side_effect=BladPliku("walidacja-nieudana", "Program odrzucił zmianę")) as sprawdz:
            kod = _kod(e.wyslij, str(self.praca), "nowy.txt", 1, False, io.BytesIO(b"x"))
        self.assertObcyNietkniety()
        self.assertEqual(kod, "walidacja-nieudana")
        sprawdz.assert_called_once()

    def test_wysylanie_nie_trafi_do_katalogu_podmienionego_po_rozwiazaniu(self) -> None:
        with self.realpath_z_podmiana(self.praca / "pod"):
            _kod(e.wyslij, str(self.praca / "pod"), "nowy.bin", 3, False, io.BytesIO(b"abc"))
        self.assertObcyNietkniety()

    def test_nadpisanie_przez_dowiazanie_bierze_prawa_pliku_faktycznie_nadpisywanego(self) -> None:
        """Dowiązanie przepięte między odczytem pliku docelowego a otwarciem jego katalogu: nowy plik nie może dostać praw
        i właściciela innego pliku niż ten, który zastępuje."""
        (self.praca / "plik").chmod(0o666)
        cudzy = self.obcy / "plik"
        cudzy.chmod(0o600)
        os.symlink(self.praca / "plik", self.praca / "link")
        link = str(self.praca / "link")

        def realpath(sciezka, *argumenty, **nazwane):
            if not self.podmieniono and str(sciezka).endswith("/link"):
                self.podmieniono = True
                os.unlink(link)
                os.symlink(cudzy, link)
            return PRAWDZIWE_REALPATH(sciezka, *argumenty, **nazwane)

        with mock.patch("os.path.realpath", side_effect=realpath):
            _kod(e.wyslij, str(self.praca), "link", 3, True, io.BytesIO(b"abc"))
        self.assertTrue(self.podmieniono)
        self.assertEqual(stat.S_IMODE(os.stat(cudzy).st_mode), 0o600)

    def test_nowy_katalog_nie_powstanie_w_katalogu_podmienionym_po_rozwiazaniu(self) -> None:
        with self.realpath_z_podmiana(self.praca / "pod"):
            _kod(e.katalog, str(self.praca / "pod" / "nowy"))
        self.assertObcyNietkniety()


class TestWyscigowZmianyNazwy(PodstawaWyscigow):
    def test_zmiana_nazwy_nie_nadpisze_wpisu_utworzonego_po_sprawdzeniu(self) -> None:
        zajety = self.praca / "zajety"

        def lexists(sciezka):
            wynik = PRAWDZIWE_LEXISTS(sciezka)
            if not self.podmieniono and str(sciezka).endswith("/zajety"):
                self.podmieniono = True
                zajety.write_text("utworzony przez inne konto", encoding="utf-8")
            return wynik

        with mock.patch("os.path.lexists", side_effect=lexists):
            kod = _kod(e.zmien_nazwe, str(self.praca / "plik"), "zajety")
        self.assertTrue(self.podmieniono)
        self.assertEqual(kod, "istnieje")
        self.assertEqual(zajety.read_text(encoding="utf-8"), "utworzony przez inne konto")
        self.assertEqual((self.praca / "plik").read_text(encoding="utf-8"), "mój")



class TestWyscigowUsuwania(PodstawaWyscigow):
    def test_nakladka_kosza_nie_dostanie_sciezki_przez_podmieniony_katalog(self) -> None:
        with self.nakladka_z_podmiana():
            _kod(e.usun, str(self.praca / "plik"), self.zasady)
        self.assertObcyNietkniety()
        self.assertEqual(sorted(p.name for p in self.stary.iterdir()), ["plik", "pod"])

    def test_trwale_usuniecie_dotyczy_sprawdzonego_wpisu(self) -> None:
        with self.nakladka_z_podmiana():
            e.usun(str(self.praca / "plik"), ZasadyKosza(None), trwale=True)
        self.assertObcyNietkniety()
        self.assertFalse((self.stary / "plik").exists())


class TestWyscigowKopiowania(PodstawaWyscigow):
    """Zamiana istniejącego wpisu w katalogu docelowym wysyła go do kosza; katalog podmieniony tuż przed nakładką nie może skierować
    jej do wpisu w innym katalogu. Wiele zaznaczonych wpisów to kolejne operacje na każdym z nich (przeniesienie, kopiowanie) albo
    jedno archiwum z parametrem `nazwy`."""

    def setUp(self) -> None:
        super().setUp()
        # Kopiowanie i pakowanie potrzebują prywatnego katalogu roboczego, którego program nie tworzy na tmpfs ani w nakładce.
        typ = subprocess.run(["stat", "-f", "-c", "%T", str(self.katalog)], capture_output=True, text=True, check=False).stdout.strip()
        if typ in kosz_wpisy.SYSTEMY_PLIKOW_BEZ_KATALOGU_ROBOCZEGO:
            self.skipTest(f"Katalog tymczasowy leży na systemie plików {typ}, na którym program nie tworzy katalogu roboczego (ustaw TMPDIR na zwykły dysk).")
        self.zrodla = self.katalog / "zrodla"
        self.zrodla.mkdir()
        for nazwa in ("plik", "drugi"):
            (self.zrodla / nazwa).write_text("nowy " + nazwa, encoding="utf-8")
            (self.praca / nazwa).write_text("stary " + nazwa, encoding="utf-8")
            (self.obcy / nazwa).write_text("cudzy " + nazwa, encoding="utf-8")
        self.obcy_przed = _zawartosc(self.obcy)

    def cofnij_podmiane(self) -> None:
        if self.podmieniono:
            os.unlink(self.praca)
            os.rename(self.stary, self.praca)
            self.podmieniono = False

    def wiele_z_zamiana(self, operacja) -> None:
        for nazwa in ("plik", "drugi"):
            self.cofnij_podmiane()
            with self.nakladka_z_podmiana():
                _kod(operacja, {"sciezka": str(self.zrodla / nazwa), "katalog": str(self.praca), "konflikt": "zamien"}, self.zasady, [])
            self.assertObcyNietkniety()

    def test_przeniesienie_wielu_z_zamiana(self) -> None:
        self.wiele_z_zamiana(k.przenies)

    def test_kopiowanie_wielu_z_zamiana(self) -> None:
        self.wiele_z_zamiana(k.kopiuj)

    def test_pakowanie_zaznaczonych_z_zamiana(self) -> None:
        (self.praca / "archiwum.zip").write_text("stare archiwum", encoding="utf-8")
        (self.obcy / "archiwum.zip").write_text("cudze archiwum", encoding="utf-8")
        self.obcy_przed = _zawartosc(self.obcy)
        parametry = {"sciezka": str(self.zrodla), "nazwy": ["plik", "drugi"], "katalog": str(self.praca), "nazwa": "archiwum.zip", "konflikt": "zamien"}
        with self.nakladka_z_podmiana():
            _kod(archiwum_zip.spakuj, parametry, self.zasady, [])
        self.assertObcyNietkniety()

    def test_cel_podmieniony_po_rozwiazaniu(self) -> None:
        pod = str(self.praca / "pod")
        for operacja, parametry in ((k.przenies, {"sciezka": str(self.zrodla / "plik"), "katalog": pod, "nazwa": "przeniesiony"}),
                                    (k.kopiuj, {"sciezka": str(self.zrodla / "drugi"), "katalog": pod, "nazwa": "skopiowany"}),
                                    (archiwum_zip.spakuj, {"sciezka": str(self.zrodla), "nazwy": ["drugi"], "katalog": pod})):
            with self.subTest(operacja=operacja.__name__):
                # Każda operacja sprawdzana osobno: bez poprawki wcześniejsza zostawia ślad w katalogu obcym (albo zabiera źródło).
                self.cofnij_podmiane()
                self.obcy_przed = _zawartosc(self.obcy)
                with self.realpath_z_podmiana(self.praca / "pod"):
                    _kod(operacja, parametry, self.zasady, [])
                self.assertObcyNietkniety()


class TestWyscigowKosza(PodstawaKosza):
    """Przywracanie i usuwanie z kosza: katalog pośredni kosza (prawa grupy) albo katalog docelowy podmieniony po sprawdzeniu."""

    def setUp(self) -> None:
        super().setUp()
        self.obcy = self.katalog / "obcy"
        self.obcy.mkdir()
        self.podmieniono = False

    def stan_obcego(self) -> dict[str, str]:
        return _zawartosc(self.obcy)

    def test_przywracanie_nie_trafi_do_katalogu_podmienionego_po_sprawdzeniu(self) -> None:
        wpis = self.wpis(self.zrodlo, "plik.txt", "z kosza")
        przed = self.stan_obcego()
        oryginal = kosz_wpisy.sciezki_jednego_montowania

        def sprawdz_i_podmien(*argumenty):
            wynik = oryginal(*argumenty)
            self.podmieniono = True
            os.rename(self.zrodlo, self.katalog / "zrodlo.stary")
            os.symlink(self.obcy, self.zrodlo)
            return wynik

        with mock.patch.object(kosz_wpisy, "sciezki_jednego_montowania", side_effect=sprawdz_i_podmien):
            self.przywroc(wpis)
        self.assertTrue(self.podmieniono)
        self.assertEqual(self.stan_obcego(), przed)
        self.assertEqual((self.katalog / "zrodlo.stary" / "plik.txt").read_text(encoding="utf-8"), "z kosza")

    def podmien_katalog_kosza(self, wpis: Path) -> None:
        """Konto z prawem zapisu do katalogu pośredniego kosza zamienia katalog wpisu na dowiązanie do `obcy`, w którym leży wpis
        o tej samej nazwie."""
        (self.obcy / wpis.name).write_text("cudzy", encoding="utf-8")
        self.podmieniono = True
        os.rename(wpis.parent, wpis.parent.with_name(wpis.parent.name + ".stary"))
        os.symlink(self.obcy, wpis.parent)

    def odczyt_z_podmiana(self, wpis: Path):
        oryginal = kosz_wpisy.odczytaj_wpis

        def odczytaj_i_podmien(*argumenty):
            wynik = oryginal(*argumenty)
            self.podmien_katalog_kosza(wpis)
            return wynik

        return mock.patch.object(kosz_wpisy, "odczytaj_wpis", side_effect=odczytaj_i_podmien)

    def test_usuwanie_z_kosza_nie_przejdzie_przez_podmieniony_katalog_kosza(self) -> None:
        wpis = self.wpis(self.zrodlo / "k", "plik.txt")
        with self.odczyt_z_podmiana(wpis):
            wynik = kosz_wpisy.usun_z_kosza({"wpisy": [str(wpis)]}, self.kosz)["wyniki"][0]
        self.assertTrue(self.podmieniono)
        self.assertNotEqual(wynik["status"], "usunieto")
        self.assertEqual((self.obcy / wpis.name).read_text(encoding="utf-8"), "cudzy")

    def test_przywracanie_nie_wyjmie_wpisu_spoza_kosza(self) -> None:
        wpis = self.wpis(self.zrodlo / "k", "plik.txt")
        with self.odczyt_z_podmiana(wpis):
            wynik = self.przywroc(wpis)[0]
        self.assertTrue(self.podmieniono)
        self.assertNotEqual(wynik["status"], "przywrocono")
        self.assertEqual((self.obcy / wpis.name).read_text(encoding="utf-8"), "cudzy")

    def oproznij(self) -> dict[str, dict]:
        return {w["wpis"]: w for w in kosz_wpisy.oproznij(self.kosz)["wyniki"]}

    def test_oproznianie_nie_przejdzie_przez_katalog_kosza_podmieniony_po_odczycie(self) -> None:
        wpis = self.wpis(self.zrodlo / "k", "plik.txt")
        with self.odczyt_z_podmiana(wpis):
            wynik = self.oproznij()[str(wpis)]
        self.assertTrue(self.podmieniono)
        self.assertNotEqual(wynik["status"], "usunieto")
        self.assertEqual((self.obcy / wpis.name).read_text(encoding="utf-8"), "cudzy")

    def test_oproznianie_z_katalogiem_kosza_podmienionym_tuz_przed_rm_usuwa_tylko_wpis_kosza(self) -> None:
        """Katalog pośredni kosza podmieniony po otwarciu i sprawdzeniu katalogu wpisu, tuż przed `rm`: usunięty jest wpis kosza
        (teraz w katalogu przemianowanym), a wpis o tej samej nazwie za dowiązaniem zostaje."""
        wpis = self.wpis(self.zrodlo / "k", "plik.txt")
        drugi = self.wpis(self.zrodlo / "k", "drugi.txt")

        def run(polecenie, *argumenty, **nazwane):
            if polecenie and polecenie[0] == "/usr/bin/rm" and not self.podmieniono:
                self.podmien_katalog_kosza(wpis)
                (self.obcy / drugi.name).write_text("cudzy", encoding="utf-8")
            return PRAWDZIWE_RUN(polecenie, *argumenty, **nazwane)

        with mock.patch("subprocess.run", side_effect=run):
            wyniki = self.oproznij()
        self.assertTrue(self.podmieniono)
        self.assertEqual({wyniki[str(w)]["status"] for w in (wpis, drugi)}, {"usunieto"})
        self.assertEqual({p.name: p.read_text(encoding="utf-8") for p in self.obcy.iterdir()}, {wpis.name: "cudzy", drugi.name: "cudzy"})
        self.assertEqual(list(wpis.parent.with_name(wpis.parent.name + ".stary").iterdir()), [])


class TestWyscigowUsunieciaKataloguZPomiaru(PodstawaWyscigow):
    """„Usuń do kosza” z pomiaru katalogów: katalog pośredni podmieniony na dowiązanie po sprawdzeniach (ochrona, montowania, kosz),
    a przed usunięciem. Usunięcie dotyczy katalogu sprawdzonego albo kończy się odmową; katalog za dowiązaniem zostaje."""

    def setUp(self) -> None:
        super().setUp()
        for katalog, tresc in ((self.praca, "mój"), (self.obcy, "cudzy")):
            (katalog / "pod" / "projekt").mkdir()
            (katalog / "pod" / "projekt" / "dane.txt").write_text(tresc, encoding="utf-8")
        self.obcy_przed = _zawartosc(self.obcy)
        self.ustawienia = ustawienia_probne(self.katalog)
        for zalozenie in (mock.patch.object(dyski_szczegoly, "zasady_kosza", return_value=self.zasady),
                          mock.patch.object(e, "nazwy_zmienia_tylko_zaufany", return_value=False)):
            zalozenie.start()
            self.addCleanup(zalozenie.stop)

    def test_katalog_podmieniony_po_sprawdzeniu_nie_kieruje_usuniecia_do_obcego(self) -> None:
        oryginal = dyski_szczegoly._sprawdz_katalog_do_usuniecia

        def sprawdz_i_podmien(*argumenty):
            wynik = oryginal(*argumenty)
            self.podmien()
            return wynik

        with mock.patch.object(dyski_szczegoly, "_sprawdz_katalog_do_usuniecia", side_effect=sprawdz_i_podmien):
            try:
                dyski_szczegoly.wykonaj(None, self.ustawienia, dyski_szczegoly.USUN_KATALOG, {"sciezka": str(self.praca / "pod" / "projekt")})
            except BladAkcji:
                pass
        self.assertObcyNietkniety()
        sprawdzony = self.stary / "pod" / "projekt"
        w_koszu = [p for p in self.kosz.rglob("*projekt") if p.is_dir()]
        self.assertTrue(sprawdzony.is_dir() or len(w_koszu) == 1)
        for katalog in [sprawdzony] if sprawdzony.is_dir() else w_koszu:
            self.assertEqual((katalog / "dane.txt").read_text(encoding="utf-8"), "mój")


class TestWyscigowUsunieciaKonta(PodstawaUsuwania):
    """Usunięcie konta: katalog nadrzędny katalogu domowego podmieniony na dowiązanie w trakcie `userdel` (po sprawdzeniu katalogu
    domowego, przed przeniesieniem go do kosza). Do kosza nie trafia katalog za dowiązaniem."""

    def setUp(self) -> None:
        super().setUp()
        self.nakladka.write_text(f'#!/bin/sh\n[ "$1" = -r ] && [ "$2" = -- ] || exit 9\nexec mv -- "$3" "{self.kosz}/2026-10-10T00-00-00-$$-1_$(basename "$3")"\n',
                                 encoding="utf-8")
        self.domy = self.korzen / "home"
        self.obcy = self.katalog / "obcy-domy"
        (self.obcy / "jan").mkdir(parents=True)
        (self.obcy / "jan" / "plik").write_text("cudzy", encoding="utf-8")
        self.obcy_przed = _zawartosc(self.obcy)
        self.podmieniono = False
        for zalozenie in (mock.patch.object(e, "usun_wpis", PRAWDZIWE_USUN_WPIS), mock.patch.object(e, "nazwy_zmienia_tylko_zaufany", return_value=False)):
            zalozenie.start()
            self.addCleanup(zalozenie.stop)

    def symuluj(self, argv: list[str]) -> tuple[int, str] | None:
        wynik = super().symuluj(argv)
        if argv[0] == "userdel" and not self.podmieniono:
            self.podmieniono = True
            os.rename(self.domy, self.domy.with_name("home.stary"))
            os.symlink(self.obcy, self.domy)
        return wynik

    def test_katalog_domowy_za_podmienionym_katalogiem_nadrzednym_nie_trafia_do_kosza(self) -> None:
        token = self.przygotuj(kb.USUN, {"konto": "jan"})["token"]
        try:
            self.wykonaj(token)
        except BladAkcji:
            pass
        self.assertTrue(self.podmieniono)
        self.assertEqual(_zawartosc(self.obcy), self.obcy_przed)
        w_koszu = [p for p in self.kosz.iterdir() if p.name.endswith("_jan")]
        sprawdzony = self.domy.with_name("home.stary") / "jan"
        self.assertTrue(sprawdzony.is_dir() or len(w_koszu) == 1)
        self.assertTrue(((w_koszu[0] if w_koszu else sprawdzony) / ".ssh" / "authorized_keys").is_file())

    def test_bez_podmiany_katalog_domowy_trafia_do_kosza_przez_usun_wpis(self) -> None:
        """Ta sama droga bez podmiany (prawdziwe `usun_wpis` z katalogu otwartego przed `userdel`): katalog domowy jest w koszu."""
        self.podmieniono = True
        token = self.przygotuj(kb.USUN, {"konto": "jan"})["token"]
        wynik = self.wykonaj(token)
        self.assertEqual(wynik["szczegoly"]["katalog_domowy"], "/home/jan")
        w_koszu = [p for p in self.kosz.iterdir() if p.name.endswith("_jan")]
        self.assertEqual(len(w_koszu), 1)
        self.assertTrue((w_koszu[0] / ".ssh" / "authorized_keys").is_file())
        self.assertFalse(os.path.lexists(self.domy / "jan"))
        self.assertEqual(_zawartosc(self.obcy), self.obcy_przed)


class TestWyscigowDodaniaKlucza(ZSshKeygen, PodstawaDostepu):
    """Dopisanie klucza: katalog nadrzędny katalogu domowego podmieniony na dowiązanie między sprawdzeniem klucza (odczyt pliku konta)
    a zapisem. Zapis nie trafia do pliku kluczy za dowiązaniem."""

    def test_zapis_nie_trafi_do_authorized_keys_za_podmienionym_katalogiem_nadrzednym(self) -> None:
        domy = self.katalog / "domy"
        obcy = self.katalog / "obcy-domy"
        (obcy / "danaco-agent" / ".ssh").mkdir(parents=True)
        obcy_plik = obcy / "danaco-agent" / ".ssh" / "authorized_keys"
        obcy_plik.write_text("tresc-obcego-pliku\n", encoding="utf-8")
        przed = self.konta["danaco-agent"].plik_kluczy.read_bytes()
        oryginal = self.dostep.sprawdz_nowy_klucz

        def sprawdz_i_podmien(*argumenty):
            wynik = oryginal(*argumenty)
            os.rename(domy, self.katalog / "domy.stary")
            os.symlink(obcy, domy)
            return wynik

        with mock.patch.object(self.dostep, "sprawdz_nowy_klucz", side_effect=sprawdz_i_podmien), self.assertRaises(BladDostepu) as kontekst:
            self.dostep.dodaj_klucz("danaco-agent", wiersz_klucza(9, "nowy"))
        self.assertIn("dowiązaniem symbolicznym", str(kontekst.exception))
        self.assertEqual(obcy_plik.read_text(encoding="utf-8"), "tresc-obcego-pliku\n")
        self.assertEqual(sorted(p.name for p in obcy_plik.parent.iterdir()), ["authorized_keys"])
        self.assertEqual((self.katalog / "domy.stary" / "danaco-agent" / ".ssh" / "authorized_keys").read_bytes(), przed)


class TestFunkcjiPomocniczych(PodstawaWyscigow):
    """Wspólne funkcje działające względem deskryptora katalogu (`otworz_katalog`, `usun_wpis`, `usun_trwale`)."""

    def test_tryb_bez_dowiazan_odmawia_kazdego_dowiazania(self) -> None:
        os.symlink(self.obcy, self.katalog / "dowiazanie")
        with mock.patch.object(sciezki, "_otworz_od_korzenia", wraps=sciezki._otworz_od_korzenia):
            self.assertEqual(_kod(e.otworz_katalog, mock.MagicMock(), str(self.katalog / "dowiazanie"), rozwin_dowiazania=False), "dowiazanie")
        with e.contextlib.ExitStack() as stos:
            self.assertEqual(e.otworz_katalog(stos, str(self.katalog / "dowiazanie")).rzeczywista, str(self.obcy))
            self.assertEqual(e.otworz_katalog(stos, str(self.praca / ".." / "obcy"), rozwin_dowiazania=False).rzeczywista, str(self.obcy))

    def test_usun_trwale_nie_podaza_za_dowiazaniem(self) -> None:
        os.symlink(self.obcy, self.praca / "link")
        with e.contextlib.ExitStack() as stos:
            wynik = e.usun_trwale(e.otworz_katalog(stos, str(self.praca)), "link")
        self.assertEqual(wynik.returncode, 0)
        self.assertFalse(os.path.lexists(self.praca / "link"))
        self.assertEqual(_zawartosc(self.obcy), self.obcy_przed)

    def test_do_kosza_przez_probke_z_nazwa_nadana_przez_nakladke(self) -> None:
        wynik = e.usun(str(self.praca / "plik"), self.zasady)
        self.assertEqual(wynik, {"sciezka": str(self.praca / "plik"), "kosz": True})
        wpisy = [p.name for p in self.kosz.iterdir()]
        self.assertEqual(len(wpisy), 1)
        self.assertRegex(wpisy[0], r"^2026-10-10T00-00-00-\d+-1_plik$")
        self.assertEqual([p.name for p in self.praca.iterdir()], ["pod"])

    def test_sciezka_dla_nakladki_tylko_gdy_nikt_inny_nie_zmieni_katalogow(self) -> None:
        widziane = []

        def run(polecenie, *argumenty, **nazwane):
            widziane.append(polecenie[-1])
            return PRAWDZIWE_RUN(polecenie, *argumenty, **nazwane)

        with mock.patch.object(e, "nazwy_zmienia_tylko_zaufany", return_value=True), mock.patch("subprocess.run", side_effect=run):
            e.usun(str(self.praca / "plik"), self.zasady)
        self.assertEqual(widziane, [str(self.praca / "plik")])
        with e.contextlib.ExitStack() as stos, mock.patch.object(e, "_konta_zaufane", return_value=frozenset({0})):
            self.assertFalse(e.nazwy_zmienia_tylko_zaufany(e.otworz_katalog(stos, str(self.obcy))))

    def test_probka_przemianowana_przez_inne_konto_nie_wskazuje_kosza(self) -> None:
        def run(polecenie, *argumenty, **nazwane):
            probka = Path(polecenie[-1])
            probka.rename(probka.with_name(probka.name + "-inna"))
            return PRAWDZIWE_RUN(polecenie, *argumenty, **nazwane)

        with mock.patch("subprocess.run", side_effect=run):
            self.assertEqual(_kod(e.usun, str(self.praca / "plik"), self.zasady), "usuwanie-nieudane")
        self.assertEqual((self.praca / "plik").read_text(encoding="utf-8"), "mój")
        self.assertEqual(list(self.kosz.iterdir()), [])

    def test_przerwana_nakladka_nie_zostawia_probki(self) -> None:
        """Nakładka przerwana (limit czasu) przed przeniesieniem próbki i po nim: próbki nie ma ani obok wpisu, ani w koszu."""
        for po_przeniesieniu in (False, True):
            def run(polecenie, *argumenty, po_przeniesieniu=po_przeniesieniu, **nazwane):
                if po_przeniesieniu:
                    PRAWDZIWE_RUN(polecenie, *argumenty, **nazwane)
                raise subprocess.TimeoutExpired(polecenie, 1)

            with self.subTest(po_przeniesieniu=po_przeniesieniu), mock.patch("subprocess.run", side_effect=run):
                self.assertEqual(_kod(e.usun, str(self.praca / "plik"), self.zasady), "usuwanie-nieudane")
                self.assertEqual(sorted(p.name for p in self.praca.iterdir()), ["plik", "pod"])
                self.assertEqual(list(self.kosz.iterdir()), [])

    def test_kosz_na_innym_dysku_bez_bezpiecznej_drogi_pyta_o_trwale_usuniecie(self) -> None:
        inny_dysk = ZasadyKosza(self.nakladka, korzenie_kosza=frozenset({(os.stat(self.kosz).st_dev + 1, 1)}))
        self.assertEqual(_kod(e.usun, str(self.praca / "plik"), inny_dysk), "bez-kosza")
        self.assertTrue((self.praca / "plik").exists())
        self.assertEqual(e.usun(str(self.praca / "plik"), inny_dysk, trwale=True)["kosz"], False)
        self.assertFalse((self.praca / "plik").exists())

    def test_punkt_montowania_nie_trafia_do_kosza_przez_probke(self) -> None:
        with mock.patch.object(e, "punkt_montowania", return_value=True):
            self.assertEqual(_kod(e.usun, str(self.praca / "plik"), self.zasady), "usuwanie-nieudane")
        self.assertTrue((self.praca / "plik").exists())

    def test_katalog_wpisu_z_zapisem_dla_innych_nie_jest_zaufany(self) -> None:
        """O zaufaniu decyduje także sam katalog wpisu (pierwszy ze statów), nie tylko przodkowie: zapis dla grupy albo innych bez sticky
        pozwala podmienić wpis między sprawdzeniem a nakładką; ze sticky chroni tylko wpis zaufanego konta."""
        def katalog(tryb: int) -> SimpleNamespace:
            return SimpleNamespace(st_uid=0, st_mode=stat.S_IFDIR | tryb)

        zaufani = [katalog(0o755), katalog(0o755)]
        wpis_roota, wpis_obcy = SimpleNamespace(st_uid=0, st_mode=stat.S_IFREG | 0o644), SimpleNamespace(st_uid=1000, st_mode=stat.S_IFREG | 0o644)
        przypadki = [(0o755, None, True), (0o755, wpis_obcy, True), (0o777, None, False), (0o777, wpis_roota, False), (0o775, wpis_roota, False),
                     (0o1777, wpis_roota, True), (0o1777, wpis_obcy, False), (0o1777, None, False)]
        with mock.patch.object(e, "_konta_zaufane", return_value=frozenset({0})):
            for tryb, wpis, oczekiwane in przypadki:
                with self.subTest(tryb=oct(tryb), wpis=wpis and wpis.st_uid), mock.patch.object(e, "_staty_przodkow", return_value=[katalog(tryb), *zaufani]):
                    self.assertEqual(e.nazwy_zmienia_tylko_zaufany(e.Katalog(-1, "/x"), wpis), oczekiwane)
            for przodek in (SimpleNamespace(st_uid=1000, st_mode=stat.S_IFDIR | 0o755), katalog(0o777)):
                with mock.patch.object(e, "_staty_przodkow", return_value=[katalog(0o755), przodek, zaufani[0]]):
                    self.assertFalse(e.nazwy_zmienia_tylko_zaufany(e.Katalog(-1, "/x"), wpis_roota))
        for tryb in (0o777, 0o775):
            otwarty = self.katalog / f"otwarty-{tryb:o}"
            otwarty.mkdir(mode=tryb)
            os.chmod(otwarty, tryb)
            (otwarty / "plik").write_text("x", encoding="utf-8")
            with e.contextlib.ExitStack() as stos:
                self.assertFalse(e.nazwy_zmienia_tylko_zaufany(e.otworz_katalog(stos, str(otwarty)), os.lstat(otwarty / "plik")), oct(tryb))

    def test_wpis_w_katalogu_z_zapisem_dla_innych_idzie_do_kosza_przez_probke(self) -> None:
        otwarty = self.katalog / "otwarty"
        otwarty.mkdir(mode=0o777)
        os.chmod(otwarty, 0o777)
        (otwarty / "plik").write_text("x", encoding="utf-8")
        widziane = []

        def run(polecenie, *argumenty, **nazwane):
            widziane.append(polecenie[-1])
            return PRAWDZIWE_RUN(polecenie, *argumenty, **nazwane)

        with mock.patch("subprocess.run", side_effect=run):
            self.assertEqual(e.usun(str(otwarty / "plik"), self.zasady), {"sciezka": str(otwarty / "plik"), "kosz": True})
        self.assertEqual(len(widziane), 1)
        self.assertTrue(os.path.basename(widziane[0]).startswith(e.PRZEDROSTEK_PROBKI_KOSZA), widziane)
        self.assertFalse((otwarty / "plik").exists())
        self.assertEqual([p.name.rpartition("_")[2] for p in self.kosz.iterdir()], ["plik"])

    def test_wpis_zamieniony_tuz_przed_przeniesieniem_wraca_i_jest_odmowa(self) -> None:
        def run(polecenie, *argumenty, **nazwane):
            wynik = PRAWDZIWE_RUN(polecenie, *argumenty, **nazwane)
            os.rename(self.praca / "plik", self.katalog / "odlozony")
            (self.praca / "plik").write_text("podstawiony", encoding="utf-8")
            return wynik

        with mock.patch("subprocess.run", side_effect=run):
            self.assertEqual(_kod(e.usun, str(self.praca / "plik"), self.zasady), "plik-zmieniony")
        self.assertEqual(list(self.kosz.iterdir()), [])
        self.assertEqual((self.praca / "plik").read_text(encoding="utf-8"), "podstawiony")


class TestKoszaPrzezDeskryptory(PodstawaKosza):
    def test_usuwanie_z_kosza_przez_wpisy_kosza_i_nazwe_wpisu(self) -> None:
        wpis = self.wpis(self.zrodlo, "plik.txt")
        self.assertEqual(kosz_wpisy.usun_z_kosza({"wpisy": [str(wpis)]}, self.kosz)["wyniki"][0]["status"], "usunieto")
        self.assertFalse(wpis.exists())
        self.assertEqual(nazwa_wpisu("plik.txt"), wpis.name)


class TestPrzywracaniaNaInnyDysk(PodstawaKosza):
    """Brakujący katalog źródłowy wolno odtworzyć tylko na dysku kosza (mock dwóch systemów plików przez podmianę `st_dev`)."""

    def urzadzenie(self, fd: int) -> int:
        return 1 if os.readlink(f"/proc/{os.getpid()}/fd/{fd}").startswith(str(self.kosz)) else 2

    def test_brakujacy_katalog_na_innym_dysku_niz_kosz_to_odmowa(self) -> None:
        wpis = self.wpis(self.zrodlo / "brak" / "glebiej", "plik.txt", "z kosza")
        with mock.patch.object(kosz_wpisy, "_urzadzenie", side_effect=self.urzadzenie):
            wynik = self.przywroc(wpis)[0]
        self.assertEqual((wynik["status"], wynik["kod"]), ("blad", "inny-dysk"))
        self.assertIn("zakładanie go poza dyskiem kosza jest zablokowane. Utwórz ten katalog", wynik["komunikat"])
        self.assertFalse((self.zrodlo / "brak").exists())
        self.assertTrue(wpis.exists())

    def test_brak_katalogu_pod_niezamontowanym_punktem_montowania_mowi_o_dysku(self) -> None:
        fstab = self.katalog / "fstab"
        fstab.write_text(f"# dyski\n/dev/sdz1 {self.zrodlo / 'brak'} ext4 defaults 0 2\n", encoding="utf-8")
        wpis = self.wpis(self.zrodlo / "brak" / "glebiej", "plik.txt", "z kosza")
        with mock.patch.object(kosz_wpisy, "_urzadzenie", side_effect=self.urzadzenie), mock.patch.object(kosz_wpisy, "PLIK_FSTAB", fstab):
            wynik = self.przywroc(wpis)[0]
        self.assertEqual(wynik["kod"], "inny-dysk")
        self.assertIn(f"dysk {self.zrodlo / 'brak'} nie jest teraz zamontowany. Podłącz ten dysk", wynik["komunikat"])
        self.assertTrue(wpis.exists())

    def test_istniejacy_katalog_na_innym_dysku_i_brakujacy_na_tym_samym(self) -> None:
        istniejacy = self.wpis(self.zrodlo, "a.txt", "a")
        with mock.patch.object(kosz_wpisy, "_urzadzenie", side_effect=self.urzadzenie):
            self.assertEqual(self.przywroc(istniejacy)[0]["status"], "przywrocono")
        brakujacy = self.wpis(self.zrodlo / "nowy", "b.txt", "b")
        self.assertEqual(self.przywroc(brakujacy)[0]["status"], "przywrocono")
        self.assertEqual((self.zrodlo / "nowy" / "b.txt").read_text(encoding="utf-8"), "b")


class TestZasadKoszaProgramu(PodstawaWyscigow):
    """`danaco-diagnostic pliki` (ten sam łańcuch wykonawców co na serwerze): zamiana przy przenoszeniu, kopiowaniu, pakowaniu
    i przywracaniu usuwa obecny wpis przez `usun_wpis`, więc reguły kosza muszą nieść tożsamości koszy także dla tych operacji."""

    def test_zamiana_przy_przenoszeniu_nie_wyniesie_wpisu_poza_kosz(self) -> None:
        from danaco_diagnostic import __main__ as program

        zrodla = self.katalog / "zrodla"
        zrodla.mkdir()
        (zrodla / "plik").write_text("nowy", encoding="utf-8")
        # Nakładka, której katalog w koszu ktoś przekierował (np. dowiązaniem w katalogu pośrednim kosza) do katalogu obcego.
        self.nakladka.write_text(f'#!/bin/bash\nWYJATKI=()\nexec mv -- "$3" "{self.obcy}/2026-10-10T00-00-00-$$-1_$(basename "$3")"\n', encoding="utf-8")
        ustawienia = ustawienia_probne(self.katalog, kosz=str(self.kosz), rm_kosz=str(self.nakladka))
        argumenty = program.zbuduj_parser().parse_args(["pliki", "przenies", "-"])
        parametry = {"sciezka": str(zrodla / "plik"), "katalog": str(self.praca), "konflikt": "zamien"}
        bledy = io.BytesIO()
        with (mock.patch("sys.stdin", mock.Mock(buffer=io.BytesIO(json.dumps(parametry).encode("utf-8") + b"\n"))),
              mock.patch("sys.stdout", mock.Mock(buffer=io.BytesIO())), mock.patch("sys.stderr", mock.Mock(buffer=bledy))):
            kod = program.polecenie_pliki(ustawienia, argumenty)
        self.assertEqual(kod, e.KOD_ODMOWY)
        self.assertEqual(json.loads(bledy.getvalue())["kod"], "usuwanie-nieudane")
        self.assertEqual(_zawartosc(self.obcy), self.obcy_przed)
        self.assertEqual((self.praca / "plik").read_text(encoding="utf-8"), "mój")
        self.assertEqual((zrodla / "plik").read_text(encoding="utf-8"), "nowy")


SCENARIUSZ_ALIASU = """
import json, os, subprocess, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from danaco_diagnostic import eksplorator as e, kosz_wpisy
korzen = Path(sys.argv[2])
subprocess.run(["mount", "--bind", str(korzen / "dysk"), str(korzen / "alias")], check=True)
zasady = kosz_wpisy.zasady_z_koszami(e.ZasadyKosza(korzen / "rm-kosz"), kosz_wpisy.znajdz_korzenie(korzen / "dysk" / "kosz"))
wynik = {}
for nazwa, zaufany in (("probka", False), ("sciezka", True)):
    e.nazwy_zmienia_tylko_zaufany = (lambda katalog, z=zaufany: z)
    wynik[nazwa] = e.usun(str(korzen / "alias" / "proj" / nazwa), zasady)
wynik["kosz"] = sorted(str(p.relative_to(korzen / "dysk" / "kosz")) for p in (korzen / "dysk" / "kosz").rglob("*") if p.is_file())
wynik["probki"] = [str(p) for p in korzen.rglob(".danaco-kosz-probka-*")] + [str(p) for p in korzen.rglob("*_.danaco-kosz-probka-*")]
wynik["proj_po_usunieciu"] = sorted(p.name for p in (korzen / "dysk" / "proj").iterdir())
wpisy = [str(p) for p in (korzen / "dysk" / "kosz").rglob("*") if p.is_file()]
wynik["przywrocenie"] = sorted([w["status"], w.get("cel")] for w in kosz_wpisy.przywroc({"wpisy": wpisy}, korzen / "dysk" / "kosz", zasady)["wyniki"])
print(json.dumps(wynik))
"""


class TestKoszaPrzezMontowanieKosza(PrzypadekZKatalogiem):
    """Katalog na dysku kosza pod innym montowaniem (alias `/danaco` obok `/danaco-nexus`): wpis trafia do kosza przemianowaniem przez
    montowanie kosza, w koszu zapisana jest ścieżka rzeczywista, przywrócenie wraca na miejsce, a pusta próbka nigdzie nie zostaje."""

    def nakladka(self, kosz: Path) -> Path:
        plik = self.katalog / "rm-kosz"
        plik.write_text(f'''#!/bin/sh
[ "$1" = -r ] && [ "$2" = -- ] || exit 9
PELNA="$(realpath -s -- "$3")"
CEL="{kosz}$(dirname -- "$PELNA")"
mkdir -p -- "$CEL" && exec mv -- "$PELNA" "$CEL/2026-10-10T00-00-00-$$-1_$(basename -- "$PELNA")"
''', encoding="utf-8")
        plik.chmod(0o755)
        return plik

    def test_alias_w_prywatnej_przestrzeni_montowan(self) -> None:
        if shutil.which("unshare") is None or shutil.which("mount") is None:
            self.skipTest("brak unshare albo mount")
        if subprocess.run(["unshare", "-Urm", "true"], capture_output=True, check=False, timeout=30).returncode != 0:
            self.skipTest("system nie pozwala na przestrzeń nazw montowań bez roota")
        dysk = self.katalog / "dysk"
        (dysk / "proj").mkdir(parents=True)
        (dysk / "kosz").mkdir()
        (self.katalog / "alias").mkdir()
        for nazwa in ("probka", "sciezka"):
            (dysk / "proj" / nazwa).write_text(nazwa, encoding="utf-8")
        self.nakladka(dysk / "kosz")
        aplikacja = str(Path(__file__).resolve().parent.parent)
        wynik = subprocess.run(["unshare", "-Urm", sys.executable, "-I", "-c", SCENARIUSZ_ALIASU, aplikacja, str(self.katalog)],
                               capture_output=True, text=True, check=False, timeout=60)
        self.assertEqual(wynik.returncode, 0, wynik.stderr)
        dane = json.loads(wynik.stdout)
        self.assertEqual((dane["probka"]["kosz"], dane["sciezka"]["kosz"]), (True, True))
        self.assertEqual(dane["probki"], [])
        katalog_w_koszu = str(dysk / "proj").lstrip("/")
        self.assertEqual(dane["kosz"], [f"{katalog_w_koszu}/2026-10-10T00-00-00-{n}" for n in sorted(
            p.split("2026-10-10T00-00-00-", 1)[1] for p in dane["kosz"])])
        self.assertEqual(sorted(p.rsplit("_", 1)[1] for p in dane["kosz"]), ["probka", "sciezka"])
        self.assertEqual(dane["proj_po_usunieciu"], [])
        self.assertEqual(dane["przywrocenie"], [["przywrocono", str(dysk / "proj" / n)] for n in ("probka", "sciezka")])
        self.assertEqual({p.name: p.read_text(encoding="utf-8") for p in (dysk / "proj").iterdir()}, {"probka": "probka", "sciezka": "sciezka"})

    def test_bez_montowania_kosza_probka_nie_powstaje(self) -> None:
        kosz = self.katalog / "kosz"
        kosz.mkdir()
        (self.katalog / "plik").write_text("x", encoding="utf-8")
        zasady = kosz_wpisy.zasady_z_koszami(ZasadyKosza(self.nakladka(kosz)), kosz_wpisy.znajdz_korzenie(kosz))
        # Katalog, którego członów nie zmieni inne konto, dałby nakładce ścieżkę tekstową; test dotyczy drogi przez próbkę.
        with mock.patch.object(e, "nazwy_zmienia_tylko_zaufany", return_value=False), mock.patch.object(e, "_montowania_koszy", return_value=set()), \
                mock.patch("subprocess.run") as uruchom:
            self.assertEqual(_kod(e.usun, str(self.katalog / "plik"), zasady), "bez-kosza")
        uruchom.assert_not_called()
        self.assertEqual(list(kosz.iterdir()), [])
        self.assertEqual(sorted(p.name for p in self.katalog.iterdir()), ["kosz", "plik", "rm-kosz"])
