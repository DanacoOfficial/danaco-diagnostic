# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import errno
import io
import os
import stat
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from danaco_diagnostic import disk_details, explorer, account_security, trash_entries, danaco_code_cli_sessions
from danaco_diagnostic.explorer import BladPliku, ZasadyKosza

from .base import PrzypadekZKatalogiem, ustawienia_probne

ZNACZNIK = "2026-10-07T05-39-29-1064238-22578"
kosz_wpisy_uruchom = trash_entries._uruchom
usun_trwale = explorer.usun_trwale


def nazwa_wpisu(nazwa: str, znacznik: str = ZNACZNIK) -> str:
    return f"{znacznik}_{nazwa}"


class PodstawaKosza(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.kosz = self.katalog / "kosz"
        self.zrodlo = self.katalog / "zrodlo"
        self.kosz.mkdir()
        self.zrodlo.mkdir()
        self.nakladka = self.katalog / "rm-kosz"
        self.nakladka.write_text(
            f'#!/bin/sh\n[ "$1" = -r ] && [ "$2" = -- ] || exit 9\nmv -- "$3" "{self.kosz}/2026-10-07T11-00-00-$$-1_$(basename "$3")"\n', encoding="utf-8")
        self.nakladka.chmod(0o755)
        self.zasady = ZasadyKosza(self.nakladka)
        for zalozenie in (mock.patch.object(trash_entries, "_montowania_dyskow", return_value=[]),
                          mock.patch.object(trash_entries, "nastepne_czyszczenie", return_value=1791409500),
                          mock.patch.object(trash_entries, "_wiek_wpisu_s", return_value=86400)):
            zalozenie.start()
            self.addCleanup(zalozenie.stop)

    def wpis(self, katalog_zrodlowy: Path, nazwa: str, tresc: str | None = "x", znacznik: str = ZNACZNIK) -> Path:
        """Wpis w koszu odwzorowujący `katalog_zrodlowy` (plik z treścią albo katalog, gdy `tresc` to None)."""
        miejsce = self.kosz / str(katalog_zrodlowy).lstrip("/")
        miejsce.mkdir(parents=True, exist_ok=True)
        sciezka = miejsce / nazwa_wpisu(nazwa, znacznik)
        if tresc is None:
            sciezka.mkdir()
        else:
            sciezka.write_text(tresc, encoding="utf-8")
        return sciezka

    def przywroc(self, *wpisy: Path, konflikt: str = "zapytaj") -> list[dict]:
        return trash_entries.przywroc({"wpisy": [str(w) for w in wpisy], "konflikt": konflikt}, self.kosz, self.zasady)["wyniki"]


class TestRozbieraniaNazw(PodstawaKosza):
    def test_nazwa_oryginalna_z_nazwy_wpisu(self) -> None:
        self.assertEqual(trash_entries.rozbierz_nazwe(nazwa_wpisu("plik.txt")), "plik.txt")
        self.assertEqual(trash_entries.rozbierz_nazwe(nazwa_wpisu("a_b_c d")), "a_b_c d")
        self.assertEqual(trash_entries.rozbierz_nazwe(nazwa_wpisu(".ukryty")), ".ukryty")

    def test_to_nie_wpis(self) -> None:
        for nazwa in ("README.md", "trash-config", "2026-10-07T05-39-29_plik", "2026-10-07T05-39-29-1-2-plik", "2026-13-45T05-39-29-1-2_x",
                      "2026-10-07T05-39-29-1-2_", "x2026-10-07T05-39-29-1-2_x"):
            with self.subTest(nazwa=nazwa):
                self.assertIsNone(trash_entries.rozbierz_nazwe(nazwa))

    def test_termin_znikniecia_to_pierwsze_czyszczenie_po_dobie(self) -> None:
        nastepne = 1791409500
        doba = 86400
        self.assertEqual(trash_entries.termin_znikniecia(nastepne - 3600, doba, nastepne), nastepne + doba)
        self.assertEqual(trash_entries.termin_znikniecia(nastepne - doba - 3600, doba, nastepne), nastepne)
        self.assertEqual(trash_entries.termin_znikniecia(nastepne - doba - 120, doba, nastepne), nastepne)
        self.assertEqual(trash_entries.termin_znikniecia(nastepne - doba + 10, doba, nastepne), nastepne + doba)
        self.assertEqual(trash_entries.termin_znikniecia(nastepne, doba, nastepne), nastepne + 2 * doba)
        self.assertIsNone(trash_entries.termin_znikniecia(nastepne, doba, None))


class TestListy(PodstawaKosza):
    def test_lista_odwzorowuje_katalog_zrodlowy_i_pomija_nie_wpisy(self) -> None:
        plik = self.wpis(Path("/danaco-nexus/danaco-services/danaco-diagnostic/config"), "a_b.conf", "abc")
        katalog = self.wpis(Path("/danaco-projects/x"), "projekt", None)
        (katalog / "w-srodku").write_text("1", encoding="utf-8")
        os.symlink("/etc/passwd", self.kosz / nazwa_wpisu("link"))
        (self.kosz / "README.md").write_text("opis", encoding="utf-8")
        (self.kosz / "trash-config").mkdir()
        wpis_w_wpisie = katalog / nazwa_wpisu("zagniezdzony")
        wpis_w_wpisie.write_text("x", encoding="utf-8")
        wynik = trash_entries.lista(self.kosz, self.zasady)
        self.assertTrue(wynik["dostepny"])
        self.assertEqual(wynik["korzenie"], [str(self.kosz)])
        self.assertEqual(wynik["nastepne_czyszczenie"], "2026-10-07T21:45:00Z")
        po_sciezce = {w["sciezka"]: w for w in wynik["wpisy"]}
        self.assertEqual(set(po_sciezce), {str(plik), str(katalog), str(self.kosz / nazwa_wpisu("link"))})
        opis = po_sciezce[str(plik)]
        self.assertEqual((opis["nazwa"], opis["katalog_zrodlowy"], opis["zrodlo"], opis["typ"]), ("a_b.conf", "/danaco-nexus/danaco-services/danaco-diagnostic/config", "/danaco-nexus/danaco-services/danaco-diagnostic/config/a_b.conf", "plik"))
        self.assertEqual(opis["usunieto"], "2026-10-07T05:39:29Z")
        # Termin liczy się od zmiany i-węzła (plik powstał przed chwilą), więc zależy od pory uruchomienia testu.
        nastepne = int(datetime(2026, 10, 7, 21, 45, tzinfo=timezone.utc).timestamp())
        self.assertEqual(opis["wygasa"], trash_entries._iso(trash_entries.termin_znikniecia(plik.lstat().st_ctime, 24 * 3600, nastepne)))
        self.assertGreater(opis["rozmiar"], 0)
        self.assertEqual(po_sciezce[str(katalog)]["typ"], "katalog")
        self.assertIsNone(po_sciezce[str(katalog)]["rozmiar"])
        dowiazanie = po_sciezce[str(self.kosz / nazwa_wpisu("link"))]
        self.assertEqual((dowiazanie["typ"], dowiazanie["cel"], dowiazanie["katalog_zrodlowy"]), ("dowiazanie", "/etc/passwd", "/"))

    def test_lista_najnowsze_najpierw_i_kosz_na_dysku(self) -> None:
        dysk = self.katalog / "dysk"
        (dysk / ".danaco-kosz" / "srv" / "dane").mkdir(parents=True)
        na_dysku = dysk / ".danaco-kosz" / "srv" / "dane" / nazwa_wpisu("raport.csv", "2026-10-07T09-00-00-5-5")
        na_dysku.write_text("1", encoding="utf-8")
        starszy = self.wpis(Path("/tmp/x"), "stary", "1", "2026-10-06T09-00-00-5-5")
        nowszy = self.wpis(Path("/tmp/x"), "nowy", "1", "2026-10-07T10-00-00-5-5")
        with mock.patch.object(trash_entries, "_montowania_dyskow", return_value=[("/dev/test", str(dysk))]):
            wynik = trash_entries.lista(self.kosz, self.zasady)
        self.assertEqual([w["sciezka"] for w in wynik["wpisy"]], [str(nowszy), str(na_dysku), str(starszy)])
        zdysku = wynik["wpisy"][1]
        self.assertEqual(zdysku["zrodlo"], str(dysk / "srv" / "dane" / "raport.csv"))
        self.assertEqual(wynik["korzenie"], [str(self.kosz), str(dysk / ".danaco-kosz")])

    def test_kosz_niedostepny_bez_nakladki_albo_katalogu(self) -> None:
        self.assertFalse(trash_entries.lista(self.kosz, ZasadyKosza(None))["dostepny"])
        self.assertFalse(trash_entries.lista(self.katalog / "brak", self.zasady)["dostepny"])

    def test_dowiazanie_w_koszu_nie_jest_przechodzone(self) -> None:
        poza = self.katalog / "poza"
        poza.mkdir()
        (poza / nazwa_wpisu("obcy")).write_text("x", encoding="utf-8")
        os.symlink(poza, self.kosz / "pozornie-katalog")
        self.assertEqual(trash_entries.lista(self.kosz, self.zasady)["wpisy"], [])

    def test_rozmiary_katalogow_liczone_osobno(self) -> None:
        katalog = self.wpis(Path("/a"), "k", None)
        (katalog / "plik").write_bytes(b"x" * 10000)
        plik = self.wpis(Path("/a"), "p", "y")
        wynik = trash_entries.rozmiary({"sciezki": [str(katalog), str(plik), str(self.kosz / "nie-wpis"), "/etc/hostname"]}, self.kosz)["rozmiary"]
        self.assertGreaterEqual(wynik[str(katalog)], 10000)
        self.assertGreater(wynik[str(plik)], 0)
        self.assertIsNone(wynik[str(self.kosz / "nie-wpis")])
        self.assertIsNone(wynik["/etc/hostname"])


class TestOdczytuWpisu(PodstawaKosza):
    def kod(self, tekst: str) -> str:
        with self.assertRaises(BladPliku) as kontekst:
            trash_entries.odczytaj_wpis(tekst, trash_entries.znajdz_korzenie(self.kosz))
        return kontekst.exception.kod

    def test_wpis_poprawny(self) -> None:
        sciezka = self.wpis(self.zrodlo, "plik.txt")
        wpis = trash_entries.odczytaj_wpis(str(sciezka), trash_entries.znajdz_korzenie(self.kosz))
        self.assertEqual((wpis.nazwa, wpis.katalog_zrodlowy, wpis.zrodlo), ("plik.txt", str(self.zrodlo), str(self.zrodlo / "plik.txt")))

    def test_ucieczka_poza_kosz_odrzucona(self) -> None:
        sciezka = self.wpis(self.zrodlo, "plik.txt")
        obcy = self.katalog / nazwa_wpisu("obcy")
        obcy.write_text("x", encoding="utf-8")
        for zla in (str(self.kosz / ".." / obcy.name), str(self.kosz) + "/../" + obcy.name, str(obcy), "/etc/passwd", str(self.kosz),
                    str(sciezka.parent), str(self.kosz / "nie-wpis")):
            with self.subTest(zla=zla):
                self.assertEqual(self.kod(zla), "poza-koszem")

    def test_dowiazanie_w_drodze_odrzucone(self) -> None:
        poza = self.katalog / "poza"
        poza.mkdir()
        (poza / nazwa_wpisu("obcy")).write_text("x", encoding="utf-8")
        os.symlink(poza, self.kosz / "dowiazany")
        self.assertEqual(self.kod(str(self.kosz / "dowiazany" / nazwa_wpisu("obcy"))), "poza-koszem")

    def test_wnetrze_wpisu_to_nie_wpis(self) -> None:
        katalog = self.wpis(self.zrodlo, "k", None)
        (katalog / nazwa_wpisu("w-srodku")).write_text("x", encoding="utf-8")
        self.assertEqual(self.kod(str(katalog / nazwa_wpisu("w-srodku"))), "poza-koszem")

    def test_wpis_ktory_zniknal(self) -> None:
        self.assertEqual(self.kod(str(self.kosz / nazwa_wpisu("brak"))), "wpis-zniknal")

    def test_samo_dowiazanie_moze_byc_wpisem(self) -> None:
        os.symlink("/etc", self.kosz / nazwa_wpisu("link"))
        wpis = trash_entries.odczytaj_wpis(str(self.kosz / nazwa_wpisu("link")), trash_entries.znajdz_korzenie(self.kosz))
        self.assertEqual(wpis.nazwa, "link")


class TestPrzywracania(PodstawaKosza):
    def test_plik_wraca_z_prawami_i_zawartoscia(self) -> None:
        wpis = self.wpis(self.zrodlo, "plik.txt", "treść")
        os.chmod(wpis, 0o640)
        wynik = self.przywroc(wpis)
        self.assertEqual([w["status"] for w in wynik], ["przywrocono"])
        cel = self.zrodlo / "plik.txt"
        self.assertEqual(cel.read_text(encoding="utf-8"), "treść")
        self.assertEqual(stat.S_IMODE(os.stat(cel).st_mode), 0o640)
        self.assertFalse(wpis.exists())
        self.assertEqual(wynik[0]["cel"], str(cel))

    def test_katalog_i_dowiazanie_wracaja(self) -> None:
        katalog = self.wpis(self.zrodlo, "k", None)
        (katalog / "a.txt").write_text("a", encoding="utf-8")
        os.symlink("a.txt", katalog / "lnk")
        link = self.kosz / nazwa_wpisu("link-zewnetrzny")
        os.symlink("/etc/hostname", link)
        self.assertEqual([w["status"] for w in self.przywroc(katalog)], ["przywrocono"])
        self.assertEqual((self.zrodlo / "k" / "a.txt").read_text(encoding="utf-8"), "a")
        self.assertTrue(os.path.islink(self.zrodlo / "k" / "lnk"))
        # wpis z korzenia kosza wraca do katalogu głównego, którego test nie zmienia: sprawdzamy tylko odwzorowanie
        self.assertEqual(trash_entries.odczytaj_wpis(str(link), trash_entries.znajdz_korzenie(self.kosz)).zrodlo, "/link-zewnetrzny")

    def test_brakujace_katalogi_nadrzedne_tworzone(self) -> None:
        os.chmod(self.zrodlo, 0o755)
        wpis = self.wpis(self.zrodlo / "a" / "b", "plik.txt")
        st = os.lstat(wpis)
        self.assertEqual([w["status"] for w in self.przywroc(wpis)], ["przywrocono"])
        self.assertTrue((self.zrodlo / "a" / "b" / "plik.txt").is_file())
        for katalog in (self.zrodlo / "a", self.zrodlo / "a" / "b"):
            st_katalogu = os.stat(katalog)
            self.assertEqual((stat.S_IMODE(st_katalogu.st_mode), st_katalogu.st_uid, st_katalogu.st_gid), (0o755, st.st_uid, st.st_gid))

    def test_brakujace_katalogi_dziedzicza_grupe_po_przodku_z_setgid(self) -> None:
        grupa = os.stat(self.zrodlo).st_gid
        os.chmod(self.zrodlo, 0o2775)
        wpis = self.wpis(self.zrodlo / "a" / "b", "plik.txt")
        self.assertEqual([w["status"] for w in self.przywroc(wpis)], ["przywrocono"])
        for katalog in (self.zrodlo / "a", self.zrodlo / "a" / "b"):
            st_katalogu = os.stat(katalog)
            self.assertEqual((stat.S_IMODE(st_katalogu.st_mode), st_katalogu.st_gid), (0o2775, grupa))

    def test_miejsce_docelowe_za_dowiazaniem_w_sciezce_jest_odrzucone(self) -> None:
        """Konto z zapisem do katalogu źródłowego mogło zamienić jego podkatalog na dowiązanie: przywrócenie nie podąża za nim."""
        obcy = self.katalog / "obcy"
        obcy.mkdir()
        os.symlink(obcy, self.zrodlo / "skrot")
        wpis = self.wpis(self.zrodlo / "skrot", "plik.txt")
        wynik = self.przywroc(wpis)[0]
        self.assertEqual((wynik["status"], wynik["kod"]), ("blad", "dowiazanie"))
        self.assertIn("dowiązanie", wynik["komunikat"])
        self.assertEqual(list(obcy.iterdir()), [])
        self.assertTrue(wpis.exists())

    def test_brakujacy_katalog_za_dowiazaniem_nie_jest_zakladany_w_obcym_miejscu(self) -> None:
        obcy = self.katalog / "obcy"
        obcy.mkdir()
        os.symlink(obcy, self.zrodlo / "skrot")
        wpis = self.wpis(self.zrodlo / "skrot" / "nowy" / "pod", "plik.txt")
        self.assertEqual(self.przywroc(wpis)[0]["kod"], "dowiazanie")
        self.assertEqual(list(obcy.iterdir()), [])

    def test_rodzic_bedacy_plikiem_daje_zrozumialy_blad(self) -> None:
        (self.zrodlo / "a").write_text("plik", encoding="utf-8")
        wpis = self.wpis(self.zrodlo / "a", "plik.txt")
        wynik = self.przywroc(wpis)[0]
        self.assertEqual((wynik["status"], wynik["kod"]), ("blad", "nie-katalog"))
        self.assertTrue(wpis.exists())

    def test_konflikt_bez_decyzji_niczego_nie_rusza(self) -> None:
        (self.zrodlo / "plik.txt").write_text("obecny", encoding="utf-8")
        wpis = self.wpis(self.zrodlo, "plik.txt", "z kosza")
        with mock.patch.object(trash_entries, "_teraz", return_value=datetime(2026, 10, 7, 10, 30, tzinfo=timezone.utc)):
            wynik = self.przywroc(wpis)[0]
        self.assertEqual(wynik["status"], "konflikt")
        self.assertEqual(wynik["proponowana_nazwa"], "plik (przywrócone 2026-10-07 12-30).txt")
        self.assertEqual((self.zrodlo / "plik.txt").read_text(encoding="utf-8"), "obecny")
        self.assertTrue(wpis.exists())

    def test_nowa_nazwa_i_kolejna_przy_zajetej(self) -> None:
        (self.zrodlo / "plik.txt").write_text("obecny", encoding="utf-8")
        pierwszy = self.wpis(self.zrodlo, "plik.txt", "jeden")
        drugi = self.wpis(self.zrodlo, "plik.txt", "dwa", "2026-10-07T06-00-00-1-1")
        with mock.patch.object(trash_entries, "_teraz", return_value=datetime(2026, 10, 7, 10, 30, tzinfo=timezone.utc)):
            wyniki = self.przywroc(pierwszy, drugi, konflikt="nowa-nazwa")
        self.assertEqual([w["status"] for w in wyniki], ["przywrocono", "przywrocono"])
        self.assertEqual((self.zrodlo / "plik (przywrócone 2026-10-07 12-30).txt").read_text(encoding="utf-8"), "jeden")
        self.assertEqual((self.zrodlo / "plik (przywrócone 2026-10-07 12-30 2).txt").read_text(encoding="utf-8"), "dwa")
        self.assertEqual((self.zrodlo / "plik.txt").read_text(encoding="utf-8"), "obecny")

    def test_zamiana_odklada_obecny_do_kosza(self) -> None:
        (self.zrodlo / "plik.txt").write_text("obecny", encoding="utf-8")
        wpis = self.wpis(self.zrodlo, "plik.txt", "z kosza")
        self.assertEqual([w["status"] for w in self.przywroc(wpis, konflikt="zamien")], ["przywrocono"])
        self.assertEqual((self.zrodlo / "plik.txt").read_text(encoding="utf-8"), "z kosza")
        odlozone = [p for p in self.kosz.iterdir() if p.name.endswith("_plik.txt")]
        self.assertEqual([p.read_text(encoding="utf-8") for p in odlozone], ["obecny"])

    def test_zamiana_gdy_obecny_zniknal_miedzy_sprawdzeniem_a_zamiana(self) -> None:
        sciezka = self.zrodlo / "plik.txt"
        sciezka.write_text("obecny", encoding="utf-8")
        wpis = self.wpis(self.zrodlo, "plik.txt", "z kosza")

        def znikniecie(*_argumenty: object, **_nazwane: object) -> None:
            sciezka.unlink()
            raise BladPliku("nie-ma", "Nie ma pliku.")

        with mock.patch.object(explorer, "usun_wpis", side_effect=znikniecie):
            self.assertEqual([w["status"] for w in self.przywroc(wpis, konflikt="zamien")], ["przywrocono"])
        self.assertEqual(sciezka.read_text(encoding="utf-8"), "z kosza")

    def test_zamiana_odmowa_gdy_obecny_nie_trafilby_do_kosza(self) -> None:
        (self.zrodlo / "plik.txt").write_text("obecny", encoding="utf-8")
        wpis = self.wpis(self.zrodlo, "plik.txt", "z kosza")
        poza_zakresem = ZasadyKosza(self.nakladka, zakres=("/danaco-projects",))
        wynik = trash_entries.przywroc({"wpisy": [str(wpis)], "konflikt": "zamien"}, self.kosz, poza_zakresem)["wyniki"][0]
        self.assertEqual((wynik["status"], wynik["kod"]), ("blad", "bez-kosza"))
        self.assertEqual((self.zrodlo / "plik.txt").read_text(encoding="utf-8"), "obecny")
        self.assertTrue(wpis.exists())

    def test_zamiana_wpisu_krytycznego_nie_jest_odmowa(self) -> None:
        (self.zrodlo / "plik.txt").write_text("obecny", encoding="utf-8")
        wpis = self.wpis(self.zrodlo, "plik.txt", "z kosza")
        with mock.patch.object(explorer, "KATALOGI_KRYTYCZNE", frozenset({str(self.zrodlo / "plik.txt")})):
            wynik = self.przywroc(wpis, konflikt="zamien")[0]
        self.assertEqual(wynik["status"], "przywrocono")
        self.assertEqual((self.zrodlo / "plik.txt").read_text(encoding="utf-8"), "z kosza")

    def test_nie_przywraca_do_kosza(self) -> None:
        wpis = self.wpis(self.kosz / "gdzies", "plik.txt")
        wynik = self.przywroc(wpis)[0]
        self.assertEqual((wynik["status"], wynik["kod"]), ("blad", "sciezka-w-koszu"))

    def test_wiele_wpisow_naraz_z_czesciowym_niepowodzeniem(self) -> None:
        dobry = self.wpis(self.zrodlo, "dobry.txt")
        brak = self.kosz / nazwa_wpisu("zniknal")
        wyniki = self.przywroc(dobry, brak)
        self.assertEqual([w["status"] for w in wyniki], ["przywrocono", "zniknal"])
        self.assertIn("zniknął", wyniki[1]["komunikat"])
        with self.assertRaises(BladPliku):
            trash_entries.przywroc({"wpisy": []}, self.kosz, self.zasady)
        with self.assertRaises(BladPliku):
            trash_entries.przywroc({"wpisy": [str(dobry)], "konflikt": "nadpisz"}, self.kosz, self.zasady)

    def test_wpis_znika_w_trakcie_przywracania(self) -> None:
        wpis = self.wpis(self.zrodlo, "plik.txt")

        def timer_czyszczenia(zrodlo: str, cel: str) -> None:
            os.unlink(zrodlo)
            raise FileNotFoundError(errno.ENOENT, "Nie ma pliku", zrodlo)

        with mock.patch.object(trash_entries, "przemianuj_bez_nadpisania", side_effect=timer_czyszczenia):
            wynik = self.przywroc(wpis)[0]
        self.assertEqual((wynik["status"], wynik["kod"]), ("zniknal", "wpis-zniknal"))
        self.assertFalse((self.zrodlo / "plik.txt").exists())

    def test_przemianowanie_nie_nadpisuje_istniejacego_celu(self) -> None:
        a, b = self.katalog / "a", self.katalog / "b"
        a.write_text("a", encoding="utf-8")
        b.write_text("b", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            trash_entries.przemianuj_bez_nadpisania(str(a), str(b))
        katalog = self.katalog / "k"
        katalog.mkdir()
        with self.assertRaises(FileExistsError):
            trash_entries.przemianuj_bez_nadpisania(str(a), str(katalog))
        self.assertEqual(b.read_text(encoding="utf-8"), "b")


class TestWidokuKoszaBezMontowania(PodstawaKosza):
    """Układ danaco-server: kosz zapisuje `/danaco-users/x`, a `/danaco-users` to montowanie wiązane `/danaco-server/danaco-users`, które
    bywa odmontowane (wtedy jest pustym katalogiem na dysku systemowym)."""

    def setUp(self) -> None:
        super().setUp()
        self.widok = self.katalog / "danaco-users"
        self.dysk = self.katalog / "serwer" / "danaco-users"
        self.dysk.mkdir(parents=True)
        self.zasady = ZasadyKosza(self.nakladka, zakres=(f"{self.widok}|{self.dysk}",))

    def test_odmontowany_widok_nie_zamienia_przywracania_w_zapis_na_zly_dysk(self) -> None:
        self.widok.mkdir()
        (self.dysk / "x").mkdir()
        wpis = self.wpis(self.widok, "x", None)
        konflikt = self.przywroc(wpis)[0]
        self.assertEqual((konflikt["status"], konflikt["cel"]), ("konflikt", str(self.dysk / "x")))
        wynik = self.przywroc(wpis, konflikt="nowa-nazwa")[0]
        self.assertEqual(wynik["status"], "przywrocono")
        self.assertEqual(Path(wynik["cel"]).parent, self.dysk)
        self.assertEqual(os.listdir(self.widok), [])

    def test_brak_katalogu_widoku_tez_przywraca_na_dysk(self) -> None:
        wpis = self.wpis(self.widok, "x", "treść")
        wynik = self.przywroc(wpis)[0]
        self.assertEqual((wynik["status"], wynik["cel"]), ("przywrocono", str(self.dysk / "x")))
        self.assertEqual((self.dysk / "x").read_text(encoding="utf-8"), "treść")
        self.assertFalse(self.widok.exists())

    def test_dzialajace_montowanie_wiazane_zostawia_sciezke_widoku(self) -> None:
        os.symlink(self.dysk, self.widok)
        (self.dysk / "x").write_text("obecny")
        wpis = self.wpis(self.dysk, "x", "z kosza")
        wynik = self.przywroc(wpis)[0]
        self.assertEqual((wynik["status"], wynik["cel"]), ("konflikt", str(self.dysk / "x")))

    def test_sciezka_na_dysku(self) -> None:
        zasady = ZasadyKosza(self.nakladka, zakres=(f"{self.widok}|{self.dysk}", str(self.katalog / "bez-pary")))
        self.widok.mkdir()
        self.assertEqual(zasady.sciezka_na_dysku(f"{self.widok}/a/b"), f"{self.dysk}/a/b")
        self.assertEqual(zasady.sciezka_na_dysku(str(self.widok)), str(self.dysk))
        self.assertEqual(zasady.sciezka_na_dysku(f"{self.widok}-inny/a"), f"{self.widok}-inny/a")
        self.assertEqual(zasady.sciezka_na_dysku(str(self.katalog / "bez-pary" / "a")), str(self.katalog / "bez-pary" / "a"))
        self.assertEqual(ZasadyKosza(None).sciezka_na_dysku("/danaco-users/x"), "/danaco-users/x")
        self.widok.rmdir()
        os.symlink(self.dysk, self.widok)
        self.assertEqual(zasady.sciezka_na_dysku(f"{self.widok}/a"), f"{self.widok}/a")


class TestInnegoSystemuPlikow(PodstawaKosza):
    def setUp(self) -> None:
        super().setUp()
        # Kopia sprawdza wolne miejsce na prawdziwym dysku; testy nie mogą zależeć od tego, ile go akurat zostało.
        duzo_miejsca = os.statvfs_result((4096, 4096, 1 << 40, 1 << 40, 1 << 40, 0, 0, 0, 0, 255))
        zalozenie = mock.patch("os.statvfs", return_value=duzo_miejsca)
        zalozenie.start()
        self.addCleanup(zalozenie.stop)

    def test_kopia_gdy_to_inny_system_plikow(self) -> None:
        katalog = self.wpis(self.zrodlo, "k", None)
        (katalog / "a.txt").write_text("treść", encoding="utf-8")
        os.chmod(katalog / "a.txt", 0o600)
        with mock.patch.object(trash_entries, "sciezki_jednego_montowania", return_value=None):
            wynik = self.przywroc(katalog)[0]
        self.assertEqual(wynik["status"], "przywrocono")
        self.assertEqual((self.zrodlo / "k" / "a.txt").read_text(encoding="utf-8"), "treść")
        self.assertEqual(stat.S_IMODE(os.stat(self.zrodlo / "k" / "a.txt").st_mode), 0o600)
        self.assertFalse(katalog.exists())
        self.assertEqual([p.name for p in self.zrodlo.iterdir()], ["k"])

    def test_za_malo_miejsca_nie_rusza_wpisu(self) -> None:
        wpis = self.wpis(self.zrodlo, "duzy.bin", "x" * 100)
        wolne = os.statvfs_result((4096, 4096, 100, 0, 0, 0, 0, 0, 0, 255))
        with mock.patch.object(trash_entries, "sciezki_jednego_montowania", return_value=None), mock.patch("os.statvfs", return_value=wolne):
            wynik = self.przywroc(wpis)[0]
        self.assertEqual((wynik["status"], wynik["kod"]), ("blad", "brak-miejsca"))
        self.assertTrue(wpis.exists())
        self.assertEqual([p.name for p in self.zrodlo.iterdir()], [])

    def test_niepelna_kopia_jest_odrzucana_i_sprzatana(self) -> None:
        katalog = self.wpis(self.zrodlo, "k", None)
        (katalog / "a.txt").write_text("a", encoding="utf-8")
        (katalog / "b.txt").write_text("b", encoding="utf-8")

        def okaleczona_kopia(argumenty: list[str], limit_s: int):
            if argumenty[0].endswith("/rm"):
                return kosz_wpisy_uruchom(argumenty, limit_s)
            cel = argumenty[-1]
            os.mkdir(cel)
            Path(cel, "a.txt").write_text("a", encoding="utf-8")
            return mock.Mock(returncode=0)

        with mock.patch.object(trash_entries, "sciezki_jednego_montowania", return_value=None), mock.patch.object(trash_entries, "_uruchom", side_effect=okaleczona_kopia):
            wynik = self.przywroc(katalog)[0]
        self.assertEqual((wynik["status"], wynik["kod"]), ("blad", "kopiowanie-nieudane"))
        self.assertTrue((katalog / "b.txt").exists())
        self.assertEqual(list(self.zrodlo.iterdir()), [])

    def test_wpis_znikajacy_w_trakcie_kopiowania(self) -> None:
        wpis = self.wpis(self.zrodlo, "plik.txt", "treść")

        def kopia_z_czyszczeniem(argumenty: list[str], limit_s: int):
            if argumenty[0].endswith("/rm"):
                return kosz_wpisy_uruchom(argumenty, limit_s)
            Path(argumenty[-1]).write_text("treść", encoding="utf-8")
            os.unlink(wpis)
            return mock.Mock(returncode=0)

        with mock.patch.object(trash_entries, "sciezki_jednego_montowania", return_value=None), mock.patch.object(trash_entries, "_uruchom", side_effect=kopia_z_czyszczeniem):
            wynik = self.przywroc(wpis)[0]
        self.assertEqual((wynik["status"], wynik["kod"]), ("zniknal", "wpis-zniknal"))
        self.assertEqual(list(self.zrodlo.iterdir()), [])

    def test_wspolne_montowanie_dla_montowan_wiazanych_jednego_dysku(self) -> None:
        dysk = 64514
        montowania = [(dysk, "/", "/srv/danaco-dysk"), (dysk, "/trash", "/danaco-trash"), (dysk, "/projects", "/danaco-projects"), (7, "/", "/inny")]
        w_zrodle = trash_entries._na_systemie_plikow("/danaco-trash/danaco-projects/a", dysk, montowania)
        w_celu = trash_entries._na_systemie_plikow("/danaco-projects/a", dysk, montowania)
        self.assertEqual((w_zrodle, w_celu), ("/trash/danaco-projects/a", "/projects/a"))
        self.assertEqual(
            trash_entries.wspolne_montowanie(montowania, dysk, w_zrodle + "/2026_x", w_celu + "/x"),
            ("/srv/danaco-dysk/trash/danaco-projects/a/2026_x", "/srv/danaco-dysk/projects/a/x"))
        bez_wspolnego = [(dysk, "/trash", "/danaco-trash"), (dysk, "/projects", "/danaco-projects")]
        self.assertIsNone(trash_entries.wspolne_montowanie(bez_wspolnego, dysk, "/trash/a/x", "/projects/a/x"))
        self.assertIsNone(trash_entries._na_systemie_plikow("/danaco-projects/a", 123, montowania))

    def test_ten_sam_system_plikow_na_prawdziwych_katalogach(self) -> None:
        wpis = self.wpis(self.zrodlo, "plik.txt")
        montowania = [(os.stat(self.katalog).st_dev, "/", str(self.katalog.parent))]
        with mock.patch.object(trash_entries, "_odczyt_montowan", return_value=montowania):
            pary = trash_entries.sciezki_jednego_montowania(str(wpis), str(self.zrodlo), "plik.txt")
        self.assertEqual(pary, (str(wpis), str(self.zrodlo / "plik.txt")))


class TestUsuwaniaZKosza(PodstawaKosza):
    def test_usuwa_wpis_na_stale_i_tylko_wpis(self) -> None:
        katalog = self.wpis(self.zrodlo, "k", None)
        (katalog / "a.txt").write_text("a", encoding="utf-8")
        inny = self.wpis(self.zrodlo, "inny")
        wyniki = trash_entries.usun_z_kosza({"wpisy": [str(katalog)]}, self.kosz)["wyniki"]
        self.assertEqual([w["status"] for w in wyniki], ["usunieto"])
        self.assertFalse(katalog.exists())
        self.assertTrue(inny.exists())

    def test_dowiazanie_jest_usuwane_bez_celu(self) -> None:
        cel = self.katalog / "cel"
        cel.mkdir()
        (cel / "wazny.txt").write_text("x", encoding="utf-8")
        os.symlink(cel, self.kosz / nazwa_wpisu("link"))
        self.assertEqual(trash_entries.usun_z_kosza({"wpisy": [str(self.kosz / nazwa_wpisu("link"))]}, self.kosz)["wyniki"][0]["status"], "usunieto")
        self.assertTrue((cel / "wazny.txt").exists())

    def test_odmowa_poza_koszem_i_zniknal(self) -> None:
        obcy = self.katalog / nazwa_wpisu("obcy")
        obcy.write_text("x", encoding="utf-8")
        wyniki = trash_entries.usun_z_kosza({"wpisy": [str(obcy), str(self.kosz / ".." / obcy.name), str(self.kosz / nazwa_wpisu("brak"))]}, self.kosz)["wyniki"]
        self.assertEqual([w["status"] for w in wyniki], ["blad", "blad", "zniknal"])
        self.assertTrue(obcy.exists())


class TestOproznianiaKosza(PodstawaKosza):
    def oproznij(self) -> dict:
        return trash_entries.oproznij(self.kosz)

    def test_usuwa_wszystkie_wpisy_z_podkatalogow_i_zostawia_obce_pliki(self) -> None:
        pliki = [self.wpis(self.zrodlo, "a"), self.wpis(self.zrodlo / "glebiej", "b"), self.wpis(Path("/danaco-nexus/danaco-services/danaco-diagnostic/config"), "c")]
        katalog = self.wpis(self.zrodlo, "k", None)
        (katalog / "w.txt").write_text("w", encoding="utf-8")
        obcy = self.kosz / "trash-config"
        obcy.write_text("x", encoding="utf-8")
        wynik = self.oproznij()
        self.assertEqual(sorted(w["status"] for w in wynik["wyniki"]), ["usunieto"] * 4)
        self.assertFalse(wynik["obcieto"])
        self.assertTrue(all(not p.exists() for p in [*pliki, katalog]))
        self.assertTrue(obcy.exists())
        self.assertEqual(trash_entries.lista(self.kosz, self.zasady)["wpisy"], [])

    def test_wynik_nadaje_sie_do_jednego_wpisu_dziennika(self) -> None:
        for numer in range(3):
            self.wpis(self.zrodlo, f"p{numer}")
        paczka = trash_entries.wpis_dziennika_paczki(self.oproznij()["wyniki"])
        self.assertEqual((paczka["wynik"], paczka["cel"]["liczba"], paczka["cel"]["udane"], paczka["cel"]["nieudane"]), ("ok", 3, 3, 0))

    def test_oproznienie_nie_wymaga_wpisanego_slowa_i_ignoruje_dawne_pole(self) -> None:
        wpis = self.wpis(self.zrodlo, "a")
        wynik = trash_entries.wykonaj("kosz-oproznij", {"potwierdzenie": "cokolwiek"}, self.zasady, io.BytesIO(), io.BytesIO(), glowny_kosz=self.kosz)
        self.assertEqual(wynik["wyniki"][0]["status"], "usunieto")
        self.assertFalse(wpis.exists())

    def test_pusty_kosz_daje_pusty_wynik(self) -> None:
        self.assertEqual(self.oproznij(), {"wyniki": [], "obcieto": False})

    def test_brak_kosza_to_odmowa(self) -> None:
        with self.assertRaises(BladPliku) as blad:
            trash_entries.oproznij(self.katalog / "nie-ma")
        self.assertEqual(blad.exception.kod, "brak-kosza")

    def test_wiele_paczek_i_limit_wpisow(self) -> None:
        for numer in range(7):
            self.wpis(self.zrodlo, f"p{numer}")
        with mock.patch.object(trash_entries, "PACZKA_OPROZNIANIA", 3), mock.patch.object(trash_entries, "MAKS_WPISOW_OPROZNIANIA", 5):
            wynik = self.oproznij()
        self.assertEqual((len(wynik["wyniki"]), wynik["obcieto"]), (5, True))
        self.assertEqual(len(trash_entries.lista(self.kosz, self.zasady)["wpisy"]), 2)

    def test_nieusuniety_wpis_jest_bledem_a_reszta_znika(self) -> None:
        zostaje, znika = self.wpis(self.zrodlo, "zostaje"), self.wpis(self.zrodlo, "znika")

        def rm_bez_jednego(katalog, nazwy: list[str], **nazwane):
            return usun_trwale(katalog, [n for n in nazwy if n != zostaje.name], **nazwane)

        with mock.patch.object(explorer, "usun_trwale", rm_bez_jednego):
            wyniki = {w["wpis"]: w for w in self.oproznij()["wyniki"]}
        self.assertEqual((wyniki[str(zostaje)]["status"], wyniki[str(zostaje)]["kod"]), ("blad", "usuwanie-nieudane"))
        self.assertEqual(wyniki[str(znika)]["status"], "usunieto")
        self.assertTrue(zostaje.exists())
        paczka = trash_entries.wpis_dziennika_paczki(list(wyniki.values()))
        self.assertEqual((paczka["wynik"], paczka["poziom"]), ("czesciowo", "ostrzezenie"))

    def oproznij_z_zegarem(self, po_kazdym_elemencie_s: float, po_przegladaniu_s: float = 0.0) -> dict:
        """Opróżnienie na zegarze, który po każdym elemencie przeglądanego drzewa kosza (i po jego końcu) idzie do przodu o podany czas."""
        zegar = [0.0]
        oryginal = trash_entries._elementy_kosza

        def elementy_z_uplywem_czasu(korzenie):
            for krotka in oryginal(korzenie):
                yield krotka
                zegar[0] += po_kazdym_elemencie_s
            zegar[0] += po_przegladaniu_s

        with mock.patch.object(trash_entries, "time", SimpleNamespace(monotonic=lambda: zegar[0])), mock.patch.object(trash_entries, "_elementy_kosza", elementy_z_uplywem_czasu):
            return self.oproznij()

    def test_po_przekroczeniu_czasu_reszta_jest_bledem_limitu(self) -> None:
        wpis = self.wpis(self.zrodlo, "a")
        wyniki = self.oproznij_z_zegarem(0.0, trash_entries.LIMIT_OPROZNIANIA_S + 1)["wyniki"]
        self.assertEqual([(w["status"], w["kod"]) for w in wyniki], [("blad", "limit-czasu")])
        self.assertTrue(wpis.exists())

    def test_przekroczenie_czasu_w_czasie_przegladania_drzewa_obcina_oproznianie(self) -> None:
        wpisy = [self.wpis(self.zrodlo, f"p{numer}") for numer in range(4)]
        wynik = self.oproznij_z_zegarem(trash_entries.LIMIT_OPROZNIANIA_S + 1)
        self.assertTrue(wynik["obcieto"])
        self.assertLess(len(wynik["wyniki"]), len(wpisy))
        self.assertTrue(all(wpis.exists() for wpis in wpisy))

    def test_operacja_przez_punkt_wejscia(self) -> None:
        wpis = self.wpis(self.zrodlo, "a")
        wynik = trash_entries.wykonaj("kosz-oproznij", {}, self.zasady, io.BytesIO(), io.BytesIO(), glowny_kosz=self.kosz)
        self.assertEqual(wynik["wyniki"][0]["status"], "usunieto")
        self.assertFalse(wpis.exists())


class TestDziennikaPaczki(PodstawaKosza):
    def test_lista_elementow_jest_ograniczona_a_nieudane_sa_pierwsze(self) -> None:
        wyniki = [{"wpis": f"/kosz/{n}", "status": "usunieto", "zrodlo": f"/x/{n}"} for n in range(10)]
        wyniki.append({"wpis": "/kosz/zle", "status": "blad", "kod": "usuwanie-nieudane", "komunikat": "Nie udało się."})
        paczka = trash_entries.wpis_dziennika_paczki(wyniki, maks_elementow=4)
        self.assertEqual((paczka["cel"]["liczba"], paczka["cel"]["udane"], paczka["cel"]["nieudane"]), (11, 10, 1))
        self.assertEqual([e["wynik"] for e in paczka["cel"]["elementy"]], ["blad:usuwanie-nieudane", "ok", "ok", "ok"])


class TestZasadSerwera(PodstawaKosza):
    def test_usuwanie_z_pomiaru_konta_i_sesji_dostaje_reguly_z_koszami(self) -> None:
        """Bez tożsamości koszy `odmow_kosza` nie widzi kosza, a usunięcie przez próbkę nie sprawdzi, że wpis trafił do kosza."""
        ustawienia = ustawienia_probne(self.katalog, rm_kosz=str(self.nakladka))
        for modul in (disk_details, account_security, danaco_code_cli_sessions):
            with self.subTest(modul=modul.__name__):
                zasady = modul.zasady_kosza(ustawienia)
                self.assertEqual(zasady.program, self.nakladka)
                self.assertIn(explorer.tozsamosc(os.stat(self.kosz)), zasady.korzenie_kosza)
                self.assertIn(str(self.kosz), zasady.katalogi_koszy)


class TestKoszTylkoDoOdczytu(PodstawaKosza):
    def wykonaj(self, operacja: str, parametry: dict):
        return trash_entries.wykonaj(operacja, parametry, self.zasady, io.BytesIO(b""), io.BytesIO(), glowny_kosz=self.kosz)

    def test_zmiany_wewnatrz_kosza_odrzucone(self) -> None:
        katalog = self.wpis(self.zrodlo, "k", None)
        (katalog / "a.txt").write_text("a", encoding="utf-8")
        for operacja, parametry in (("zapisz", {"sciezka": str(katalog / "a.txt")}), ("katalog", {"sciezka": str(katalog / "nowy")}),
                                    ("nazwa", {"sciezka": str(katalog / "a.txt"), "nowa": "b"}), ("usun", {"sciezka": str(katalog / "a.txt"), "trwale": True}),
                                    ("usun", {"sciezka": str(katalog)}), ("wyslij", {"katalog": str(katalog), "nazwa": "x", "rozmiar": 0})):
            with self.subTest(operacja=operacja), self.assertRaises(BladPliku) as kontekst:
                self.wykonaj(operacja, parametry)
            self.assertEqual(kontekst.exception.kod, "kosz-tylko-odczyt")
        self.assertEqual((katalog / "a.txt").read_text(encoding="utf-8"), "a")

    def test_przez_dowiazanie_do_kosza_tez_odrzucone(self) -> None:
        katalog = self.wpis(self.zrodlo, "k", None)
        os.symlink(self.kosz, self.katalog / "skrot")
        with self.assertRaises(BladPliku) as kontekst:
            self.wykonaj("nazwa", {"sciezka": str(self.katalog / "skrot" / katalog.relative_to(self.kosz)), "nowa": "b"})
        self.assertEqual(kontekst.exception.kod, "kosz-tylko-odczyt")

    def test_zapis_przez_dowiazanie_do_pliku_w_koszu_odrzucony(self) -> None:
        katalog = self.wpis(self.zrodlo, "k", None)
        (katalog / "a.txt").write_text("a", encoding="utf-8")
        os.symlink(katalog / "a.txt", self.katalog / "skrot.txt")
        with self.assertRaises(BladPliku) as kontekst:
            self.wykonaj("zapisz", {"sciezka": str(self.katalog / "skrot.txt"), "zmieniono_ns": "1-1-1-1"})
        self.assertEqual(kontekst.exception.kod, "kosz-tylko-odczyt")
        os.symlink(katalog, self.katalog / "skrot-katalogu")
        with self.assertRaises(BladPliku) as kontekst:
            self.wykonaj("wyslij", {"katalog": str(self.katalog / "skrot-katalogu"), "nazwa": "a.txt", "rozmiar": 0, "nadpisz": True})
        self.assertEqual(kontekst.exception.kod, "kosz-tylko-odczyt")
        self.assertEqual((katalog / "a.txt").read_text(encoding="utf-8"), "a")

    def test_odczyt_przez_dowiazanie_do_kosza_jest_oznaczony_jako_kosz(self) -> None:
        katalog = self.wpis(self.zrodlo, "k", None)
        (katalog / "a.txt").write_text("a", encoding="utf-8")
        os.symlink(katalog / "a.txt", self.katalog / "skrot.txt")
        self.assertIs(self.wykonaj("tekst", {"sciezka": str(self.katalog / "skrot.txt")}).get("kosz"), True)

    def test_odczyt_dziala_i_jest_oznaczony(self) -> None:
        katalog = self.wpis(self.zrodlo, "k", None)
        (katalog / "a.txt").write_text("a", encoding="utf-8")
        wynik = self.wykonaj("lista", {"sciezka": str(katalog)})
        self.assertTrue(wynik["kosz"])
        self.assertEqual([w["nazwa"] for w in wynik["wpisy"]], ["a.txt"])
        self.assertTrue(self.wykonaj("tekst", {"sciezka": str(katalog / "a.txt")})["kosz"])
        poza = self.wykonaj("lista", {"sciezka": str(self.zrodlo)})
        self.assertNotIn("kosz", poza)

    def test_zmiany_poza_koszem_dzialaja_jak_dotad(self) -> None:
        self.assertEqual(self.wykonaj("katalog", {"sciezka": str(self.zrodlo / "nowy")}), {"sciezka": str(self.zrodlo / "nowy")})

    def test_operacje_kosza_przez_wykonaj(self) -> None:
        wpis = self.wpis(self.zrodlo, "plik.txt")
        self.assertEqual(self.wykonaj("kosz-lista", {})["wpisy"][0]["sciezka"], str(wpis))
        self.assertEqual(self.wykonaj("kosz-przywroc", {"wpisy": [str(wpis)]})["wyniki"][0]["status"], "przywrocono")
        with self.assertRaises(BladPliku) as kontekst:
            self.wykonaj("kosz-nieznana", {})
        self.assertEqual(kontekst.exception.kod, "operacja-nieznana")
        with self.assertRaises(BladPliku) as kontekst:
            trash_entries.wykonaj("kosz-lista", [], self.zasady, io.BytesIO(), io.BytesIO(), glowny_kosz=self.kosz)
        self.assertEqual(kontekst.exception.kod, "dane-niepoprawne")


class TestNowejNazwy(PodstawaKosza):
    teraz = datetime(2026, 10, 7, 10, 30, tzinfo=timezone.utc)

    def test_rozszerzenie_zostaje_na_koncu(self) -> None:
        self.assertEqual(trash_entries.nowa_nazwa("a.txt", str(self.zrodlo), True, self.teraz), "a (przywrócone 2026-10-07 12-30).txt")
        self.assertEqual(trash_entries.nowa_nazwa("a.tar.gz", str(self.zrodlo), True, self.teraz), "a (przywrócone 2026-10-07 12-30).tar.gz")
        self.assertEqual(trash_entries.nowa_nazwa("katalog.d", str(self.zrodlo), False, self.teraz), "katalog.d (przywrócone 2026-10-07 12-30)")
        self.assertEqual(trash_entries.nowa_nazwa(".ukryty", str(self.zrodlo), True, self.teraz), ".ukryty (przywrócone 2026-10-07 12-30)")

    def test_czas_zimowy_i_dlugie_nazwy(self) -> None:
        zima = datetime(2026, 12, 1, 10, 30, tzinfo=timezone.utc)
        self.assertEqual(trash_entries.nowa_nazwa("a", str(self.zrodlo), True, zima), "a (przywrócone 2026-12-01 11-30)")
        dluga = trash_entries.nowa_nazwa("ą" * 120 + ".txt", str(self.zrodlo), True, self.teraz)
        self.assertLessEqual(len(dluga.encode("utf-8")), 255)
        self.assertTrue(dluga.endswith(" (przywrócone 2026-10-07 12-30).txt"))


class TestOdczytuPlaskiegoKosza(PodstawaKosza):
    """Płaski katalog kosza na danaco-nexus ma ponad 570 tys. wpisów, a obiekt DirEntry zajmuje ok. 1,1 KB: katalog nie może być czytany do listy."""

    def katalog_probny(self, liczba: int) -> tuple[mock.MagicMock, list[int]]:
        odczytane = [0]

        def wpisy() -> object:
            for numer in range(liczba):
                odczytane[0] += 1
                nazwa = nazwa_wpisu(f"plik-{numer}", ZNACZNIK)
                yield SimpleNamespace(name=nazwa, path=f"{self.kosz}/{nazwa}", is_dir=lambda follow_symlinks=False: False,
                                      stat=lambda follow_symlinks=False: os.stat_result((0o100644, 1, 1, 1, 0, 0, 1, 0, 0, 0)))

        kontekst = mock.MagicMock()
        kontekst.__enter__.return_value = wpisy()
        kontekst.__exit__.return_value = False
        return kontekst, odczytane

    def test_elementy_kosza_sa_oddawane_bez_czytania_calego_katalogu(self) -> None:
        kontekst, odczytane = self.katalog_probny(1000)
        korzen = trash_entries.Korzen(str(self.kosz), "/")
        with mock.patch.object(trash_entries.os, "scandir", return_value=kontekst):
            generator = trash_entries._elementy_kosza([korzen])
            next(generator)
            self.assertEqual(odczytane[0], 1)
            generator.close()

    def test_nazwy_wpisow_kosza_sa_oddawane_bez_czytania_calego_katalogu(self) -> None:
        kontekst, odczytane = self.katalog_probny(1000)
        korzen = trash_entries.Korzen(str(self.kosz), "/")
        with mock.patch.object(trash_entries.os, "scandir", return_value=kontekst):
            generator = trash_entries._nazwy_wpisow_kosza([korzen])
            next(generator)
            self.assertEqual(odczytane[0], 1)
            generator.close()
