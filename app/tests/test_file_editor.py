# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Edytor plików (operacje na serwerze docelowym): konflikt, kopia poprzedniej wersji w koszu, suma po zapisie, ochrona, możliwość zapisu,
różnice i formatowanie JSON i YAML."""

import io
import os
import stat
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from danaco_diagnostic import explorer as e
from danaco_diagnostic import file_editor as fe
from danaco_diagnostic.explorer import BladPliku, ZasadyKosza

from .base import PrzypadekZKatalogiem

CZAS = datetime(2026, 10, 21, 12, 30, 45, tzinfo=timezone.utc)


class PodstawaEdytora(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.k = str(self.katalog)
        self.praca = self.katalog / "praca"
        self.praca.mkdir()
        self.plik = self.praca / "ustawienia.conf"
        self.plik.write_text("a = 1\nb = 2\nzażółć = 3\n", encoding="utf-8")
        os.chmod(self.plik, 0o640)
        self.kosz = self.katalog / "kosz"
        self.kosz.mkdir()
        nakladka = self.katalog / "rm-kosz"
        nakladka.write_text(
            f'#!/bin/sh\n[ "$1" = -r ] && [ "$2" = -- ] || exit 9\nexec mv -- "$3" "{self.kosz}/2026-10-21T00-00-00-$$-1_$(basename "$3")"\n', encoding="utf-8")
        nakladka.chmod(0o755)
        self.z_koszem = ZasadyKosza(nakladka)
        self.bez_kosza = ZasadyKosza(None)

    def kod(self, funkcja, *argumenty, **nazwane) -> str:
        with self.assertRaises(BladPliku) as kontekst:
            funkcja(*argumenty, **nazwane)
        return kontekst.exception.kod

    def wersja(self, plik: Path | None = None) -> str:
        return e.wersja_pliku(os.stat(plik or self.plik))

    def zapisz(self, tresc: str, wersja: str | None, zasady: ZasadyKosza | None = None, **reszta):
        parametry = {"sciezka": str(self.plik), "zmieniono_ns": wersja, **reszta}
        return fe.zapisz(parametry, io.BytesIO(tresc.encode("utf-8")), zasady or self.z_koszem, self.kosz, zegar=lambda: CZAS)

    def w_koszu(self) -> list[Path]:
        return sorted(self.kosz.iterdir())


class TestZapisu(PodstawaEdytora):
    def test_zapis_odklada_poprzednia_wersje_do_kosza_i_sprawdza_sume(self) -> None:
        przed = self.plik.read_bytes()
        wynik = self.zapisz("a = 10\nb = 2\n", self.wersja())
        self.assertEqual(self.plik.read_text(encoding="utf-8"), "a = 10\nb = 2\n")
        self.assertTrue(wynik["suma_zgodna"])
        self.assertEqual(wynik["suma"], fe.suma_sha256(b"a = 10\nb = 2\n"))
        self.assertEqual(wynik["suma_przed"], fe.suma_sha256(przed))
        self.assertTrue(wynik["kopia"]["w_koszu"])
        self.assertEqual(wynik["kopia"]["nazwa"], "ustawienia.conf.poprzednia-20261021-123045")
        wpisy = self.w_koszu()
        self.assertEqual(len(wpisy), 1)
        self.assertTrue(wpisy[0].name.endswith("_ustawienia.conf.poprzednia-20261021-123045"))
        self.assertEqual(wpisy[0].read_bytes(), przed)
        self.assertEqual(stat.S_IMODE(os.stat(wpisy[0]).st_mode), 0o640)
        self.assertEqual(stat.S_IMODE(os.stat(self.plik).st_mode), 0o640)
        self.assertEqual(wynik["zmieniono_ns"], self.wersja())
        self.assertEqual(wynik["rozmiar"], len(b"a = 10\nb = 2\n"))
        self.assertEqual([p.name for p in self.praca.iterdir()], ["ustawienia.conf"])

    def test_konflikt_gdy_plik_zmienil_sie_na_dysku_nic_nie_zapisuje_i_nie_tworzy_kopii(self) -> None:
        wersja = self.wersja()
        self.plik.write_text("ktoś inny zmienił\n", encoding="utf-8")
        self.assertEqual(self.kod(self.zapisz, "moja wersja\n", wersja), "plik-zmieniony")
        self.assertEqual(self.plik.read_text(encoding="utf-8"), "ktoś inny zmienił\n")
        self.assertEqual(self.w_koszu(), [])
        self.assertEqual([p.name for p in self.praca.iterdir()], ["ustawienia.conf"])

    def test_konflikt_przy_podmianie_pliku_o_tym_samym_czasie_zmiany(self) -> None:
        wersja = self.wersja()
        przed = os.stat(self.plik)
        zastepca = self.praca / "zastepca"
        zastepca.write_text("a = 1\nb = 2\nzażółć = 3\n", encoding="utf-8")
        os.utime(zastepca, ns=(przed.st_atime_ns, przed.st_mtime_ns))
        os.replace(zastepca, self.plik)
        self.assertEqual(self.kod(self.zapisz, "x\n", wersja), "plik-zmieniony")
        self.assertEqual(self.w_koszu(), [])

    def test_plik_usuniety_w_trakcie_edycji_to_konflikt_a_nowy_istniejacy_to_odmowa(self) -> None:
        wersja = self.wersja()
        self.plik.unlink()
        self.assertEqual(self.kod(self.zapisz, "x\n", wersja), "plik-zmieniony")
        self.plik.write_text("jest\n", encoding="utf-8")
        self.assertEqual(self.kod(self.zapisz, "x\n", None), "istnieje")
        self.assertEqual(self.plik.read_text(encoding="utf-8"), "jest\n")

    def test_bez_kosza_zapis_jest_wstrzymany_a_plik_i_katalog_bez_zmian(self) -> None:
        wersja = self.wersja()
        self.assertEqual(self.kod(self.zapisz, "nowa\n", wersja, self.bez_kosza), "bez-kosza")
        self.assertEqual(self.plik.read_text(encoding="utf-8"), "a = 1\nb = 2\nzażółć = 3\n")
        self.assertEqual([p.name for p in self.praca.iterdir()], ["ustawienia.conf"])

    def test_zapis_bez_kopii_tylko_na_jawne_zadanie(self) -> None:
        wynik = self.zapisz("nowa\n", self.wersja(), self.bez_kosza, bez_kopii=True)
        self.assertIsNone(wynik["kopia"])
        self.assertTrue(wynik["kopia_pominieta"])
        self.assertTrue(wynik["suma_zgodna"])
        self.assertEqual(self.plik.read_text(encoding="utf-8"), "nowa\n")
        self.assertEqual([p.name for p in self.praca.iterdir()], ["ustawienia.conf"])

    def test_nowy_plik_nie_ma_poprzedniej_wersji(self) -> None:
        nowy = self.praca / "nowy.conf"
        wynik = fe.zapisz({"sciezka": str(nowy), "zmieniono_ns": None}, io.BytesIO(b"x = 1\n"), self.z_koszem, self.kosz, zegar=lambda: CZAS)
        self.assertTrue(wynik["nowy"])
        self.assertIsNone(wynik["kopia"])
        self.assertFalse(wynik["kopia_pominieta"])
        self.assertEqual(nowy.read_text(encoding="utf-8"), "x = 1\n")
        self.assertEqual(self.w_koszu(), [])

    def test_niezgodna_suma_po_zapisie_jest_zglaszana(self) -> None:
        oryginal = e.zapisz_w_katalogu

        def zapisz_cos_innego(katalog, nazwa, p, tresc, zmieniono_ns, kosz=None):
            return oryginal(katalog, nazwa, p, b"zupelnie cos innego\n", zmieniono_ns, kosz)

        with mock.patch.object(e, "zapisz_w_katalogu", side_effect=zapisz_cos_innego):
            wynik = self.zapisz("oczekiwana\n", self.wersja())
        self.assertFalse(wynik["suma_zgodna"])
        self.assertEqual(wynik["suma_oczekiwana"], fe.suma_sha256(b"oczekiwana\n"))
        self.assertEqual(wynik["suma"], fe.suma_sha256(b"zupelnie cos innego\n"))

    def test_tresc_inna_niz_pokazana_w_podgladzie_jest_odrzucona(self) -> None:
        wersja = self.wersja()
        self.assertEqual(self.kod(self.zapisz, "inna\n", wersja, suma_po=fe.suma_sha256(b"zatwierdzona\n")), "dane-niepoprawne")
        self.assertEqual(self.kod(self.zapisz, "x\n", wersja, suma_po="zla"), "dane-niepoprawne")
        self.assertEqual(self.plik.read_text(encoding="utf-8"), "a = 1\nb = 2\nzażółć = 3\n")
        wynik = self.zapisz("zatwierdzona\n", wersja, suma_po=fe.suma_sha256(b"zatwierdzona\n"))
        self.assertTrue(wynik["suma_zgodna"])

    def test_zle_dane_wejsciowe(self) -> None:
        wersja = self.wersja()
        self.assertEqual(self.kod(fe.zapisz, {"sciezka": str(self.plik), "zmieniono_ns": "12; rm"}, io.BytesIO(b"x"), self.z_koszem, self.kosz), "dane-niepoprawne")
        self.assertEqual(self.kod(fe.zapisz, {"sciezka": str(self.plik), "zmieniono_ns": wersja}, io.BytesIO(b"a\x00b"), self.z_koszem, self.kosz), "dane-niepoprawne")
        self.assertEqual(self.kod(fe.zapisz, {"sciezka": str(self.plik), "zmieniono_ns": wersja}, io.BytesIO(b"\xff\xfe"), self.z_koszem, self.kosz), "dane-niepoprawne")
        with mock.patch.object(fe, "MAKS_TEKST_B", 3):
            self.assertEqual(self.kod(self.zapisz, "dluzszy niz limit\n", wersja), "za-duzy")
        self.assertEqual(self.kod(fe.zapisz, {"sciezka": "bez-ukosnika"}, io.BytesIO(b"x"), self.z_koszem, self.kosz), "sciezka-niepoprawna")

    def test_plik_binarny_nie_jest_zapisywany(self) -> None:
        binarny = self.praca / "obraz.bin"
        binarny.write_bytes(b"\x89PNG\x00\x01")
        self.assertEqual(self.kod(fe.zapisz, {"sciezka": str(binarny), "zmieniono_ns": self.wersja(binarny)}, io.BytesIO(b"x"), self.z_koszem, self.kosz), "plik-binarny")
        self.assertEqual(binarny.read_bytes(), b"\x89PNG\x00\x01")
        self.assertEqual(self.w_koszu(), [])

    def test_zapis_przez_dowiazanie_zmienia_cel_a_kopia_dotyczy_celu(self) -> None:
        os.symlink(self.plik, self.praca / "skrot.conf")
        wersja = self.wersja(self.praca / "skrot.conf")
        fe.zapisz({"sciezka": str(self.praca / "skrot.conf"), "zmieniono_ns": wersja}, io.BytesIO(b"przez link\n"), self.z_koszem, self.kosz, zegar=lambda: CZAS)
        self.assertTrue(os.path.islink(self.praca / "skrot.conf"))
        self.assertEqual(self.plik.read_text(encoding="utf-8"), "przez link\n")
        self.assertTrue(self.w_koszu()[0].name.endswith("_ustawienia.conf.poprzednia-20261021-123045"))

    def test_kosz_jest_tylko_do_odczytu(self) -> None:
        wpis = self.kosz / "2026-10-21T00-00-00-1-1_stary.txt"
        wpis.write_text("w koszu\n", encoding="utf-8")
        self.assertEqual(self.kod(fe.zapisz, {"sciezka": str(wpis), "zmieniono_ns": self.wersja(wpis)}, io.BytesIO(b"x"), self.z_koszem, self.kosz), "kosz-tylko-odczyt")
        self.assertEqual(wpis.read_text(encoding="utf-8"), "w koszu\n")

    def test_zapis_pliku_tylko_do_odczytu_jest_odrzucony(self) -> None:
        os.chmod(self.plik, 0o444)
        self.assertEqual(self.kod(self.zapisz, "x\n", self.wersja()), "brak-dostepu")
        self.assertEqual(self.plik.read_text(encoding="utf-8"), "a = 1\nb = 2\nzażółć = 3\n")
        self.assertEqual(self.w_koszu(), [])

    def test_dluga_nazwa_kopii_miesci_sie_w_limicie_nazwy(self) -> None:
        nazwa = "a" * 250
        self.assertLessEqual(len(os.fsencode(fe._nazwa_kopii(nazwa, CZAS))), e.MAKS_DLUGOSC_NAZWY)
        self.assertTrue(fe._nazwa_kopii(nazwa, CZAS).endswith(".poprzednia-20261021-123045"))

    def test_zwykly_zapis_eksploratora_odrzuca_plik_chroniony_hasłem(self) -> None:
        parametry = {"sciezka": str(self.plik), "zmieniono_ns": self.wersja(), "chronione": [self.k + "/praca/*"]}
        with self.assertRaises(BladPliku) as kontekst:
            e.wykonaj("zapisz", parametry, self.z_koszem, io.BytesIO(b"x\n"), io.BytesIO())
        self.assertEqual(kontekst.exception.kod, "haslo-wymagane")
        self.assertEqual(self.plik.read_text(encoding="utf-8"), "a = 1\nb = 2\nzażółć = 3\n")
        e.wykonaj("zapisz", {**parametry, "chronione": ["/srv/inne/*"]}, self.z_koszem, io.BytesIO(b"x\n"), io.BytesIO())
        self.assertEqual(self.plik.read_text(encoding="utf-8"), "x\n")
        e.wykonaj("zapisz", {"sciezka": str(self.plik), "zmieniono_ns": self.wersja()}, self.z_koszem, io.BytesIO(b"y\n"), io.BytesIO())
        self.assertEqual(self.plik.read_text(encoding="utf-8"), "y\n")

    def test_historia_sciezki_pokazuje_sumy_i_kopie_bez_tresci(self) -> None:
        from danaco_diagnostic import path_history
        akcje = [{"czas": "2026-10-21T12:30:45Z", "akcja": "pliki-zapisz", "serwer": "danaco-nexus", "zdarzenie": "wykonanie", "wynik": "ok",
                  "cel": {"sciezka": "/srv/a.conf", "suma_przed": "b" * 64, "suma": "c" * 64, "rozmiar": 6, "kopia": "a.conf.poprzednia-20261021-123045",
                          "chroniony": False, "weryfikacja": "zgodna"}}]
        wpisy = path_history.wpisy_dla_sciezki(akcje, "danaco-nexus", "/srv/a.conf")
        self.assertEqual(len(wpisy), 1)
        self.assertEqual(wpisy[0]["szczegoly"]["suma"], "c" * 64)
        self.assertEqual(wpisy[0]["szczegoly"]["kopia"], "a.conf.poprzednia-20261021-123045")
        self.assertEqual(wpisy[0]["szczegoly"]["weryfikacja"], "zgodna")

    def test_wykonawca_kieruje_operacje_edytora_i_przekazuje_reszte(self) -> None:
        dalej = mock.Mock(return_value={"ok": 1})
        wykonaj = fe.wykonawca(dalej, self.kosz)
        self.assertEqual(wykonaj("lista", {"sciezka": self.k}, self.z_koszem, io.BytesIO(), io.BytesIO()), {"ok": 1})
        dalej.assert_called_once()
        wynik = wykonaj("edytor-stan", {"sciezka": str(self.plik)}, self.z_koszem, io.BytesIO(), io.BytesIO())
        self.assertTrue(wynik["istnieje"])
        self.assertEqual(self.kod(wykonaj, "edytor-stan", "nie-slownik", self.z_koszem, io.BytesIO(), io.BytesIO()), "dane-niepoprawne")


class TestStanuIPrzygotowania(PodstawaEdytora):
    def test_stan_pliku(self) -> None:
        wynik = fe.stan({"sciezka": str(self.plik), "suma": True}, self.kosz)
        self.assertTrue(wynik["istnieje"])
        self.assertEqual(wynik["zmieniono_ns"], self.wersja())
        self.assertEqual(wynik["suma"], fe.suma_sha256(self.plik.read_bytes()))
        self.assertEqual(wynik["rozmiar"], self.plik.stat().st_size)
        self.assertTrue(wynik["zapis"]["mozliwy"])
        self.assertIsNone(wynik["ochrona"])
        bez_sumy = fe.stan({"sciezka": str(self.plik)}, self.kosz)
        self.assertIsNone(bez_sumy["suma"])

    def test_stan_wykrywa_zmiane_i_brak_pliku(self) -> None:
        przed = fe.stan({"sciezka": str(self.plik)}, self.kosz)["zmieniono_ns"]
        self.plik.write_text("inna treść\n", encoding="utf-8")
        po = fe.stan({"sciezka": str(self.plik)}, self.kosz)
        self.assertNotEqual(przed, po["zmieniono_ns"])
        self.plik.unlink()
        brak = fe.stan({"sciezka": str(self.plik)}, self.kosz)
        self.assertFalse(brak["istnieje"])
        self.assertIsNone(brak["zmieniono_ns"])
        self.assertTrue(brak["zapis"]["mozliwy"])
        self.assertEqual(self.kod(fe.stan, {"sciezka": str(self.praca)}, self.kosz), "nie-plik")

    def test_tryb_tylko_do_odczytu_i_jego_powody(self) -> None:
        os.chmod(self.plik, 0o444)
        prawa = fe.stan({"sciezka": str(self.plik)}, self.kosz)["zapis"]
        self.assertEqual((prawa["mozliwy"], prawa["powod"]), (False, "prawa"))
        self.assertIn("Właściwościach", prawa["opis"])
        os.chmod(self.plik, 0o640)
        wpis = self.kosz / "2026-10-21T00-00-00-1-1_stary.txt"
        wpis.write_text("x", encoding="utf-8")
        self.assertEqual(fe.stan({"sciezka": str(wpis)}, self.kosz)["zapis"]["powod"], "kosz")
        with mock.patch.object(fe, "niezmienny", return_value=True):
            self.assertEqual(fe.stan({"sciezka": str(self.plik)}, self.kosz)["zapis"]["powod"], "niezmienny")
        with mock.patch("os.statvfs", return_value=mock.Mock(f_flag=os.ST_RDONLY)):
            self.assertEqual(fe.stan({"sciezka": str(self.plik)}, self.kosz)["zapis"]["powod"], "system-plikow")
        with mock.patch("os.access", return_value=False):
            self.assertEqual(fe.stan({"sciezka": str(self.plik)}, self.kosz)["zapis"]["powod"], "brak-prawa")

    def test_niezmienny_odczytuje_atrybut_przez_ioctl(self) -> None:
        def ioctl_niezmienny(_fd, _zadanie, bufor):
            bufor[:] = (fe.FS_IMMUTABLE_FL).to_bytes(8, "little")
        with mock.patch("fcntl.ioctl", side_effect=ioctl_niezmienny):
            self.assertTrue(fe.niezmienny(str(self.plik)))
        with mock.patch("fcntl.ioctl", side_effect=OSError("brak")):
            self.assertFalse(fe.niezmienny(str(self.plik)))
        self.assertFalse(fe.niezmienny(str(self.praca / "nie-ma")))

    def przygotuj(self, tresc: str, wersja: str | None, zasady: ZasadyKosza | None = None, plik: Path | None = None, **reszta):
        parametry = {"sciezka": str(plik or self.plik), "zmieniono_ns": wersja, **reszta}
        return fe.przygotuj(parametry, io.BytesIO(tresc.encode("utf-8")), zasady or self.z_koszem, self.kosz)

    def test_podglad_pokazuje_roznice_sumy_i_nic_nie_zapisuje(self) -> None:
        przed = self.plik.read_bytes()
        wynik = self.przygotuj("a = 1\nb = 20\nzażółć = 3\nc = 4\n", self.wersja())
        self.assertFalse(wynik["konflikt"])
        self.assertEqual((wynik["roznice"]["dodane"], wynik["roznice"]["usuniete"]), (2, 1))
        self.assertIn("-b = 2", wynik["roznice"]["tekst"].splitlines())
        self.assertIn("+b = 20", wynik["roznice"]["tekst"].splitlines())
        self.assertTrue(wynik["roznice"]["tekst"].startswith("@@ -1,3 +1,4 @@"))
        self.assertEqual(wynik["suma_przed"], fe.suma_sha256(przed))
        self.assertEqual(wynik["suma_po"], fe.suma_sha256("a = 1\nb = 20\nzażółć = 3\nc = 4\n".encode()))
        self.assertTrue(wynik["kopia_mozliwa"])
        self.assertTrue(wynik["zapis"]["mozliwy"])
        self.assertEqual(self.plik.read_bytes(), przed)
        self.assertEqual(self.w_koszu(), [])

    def test_podglad_wykrywa_konflikt(self) -> None:
        wersja = self.wersja()
        self.plik.write_text("ktoś zmienił\n", encoding="utf-8")
        wynik = self.przygotuj("moja\n", wersja)
        self.assertTrue(wynik["konflikt"])
        self.assertEqual(wynik["zmieniono_ns"], self.wersja())
        self.plik.unlink()
        self.assertTrue(self.przygotuj("moja\n", wersja)["konflikt"])
        nowy = self.przygotuj("moja\n", None, plik=self.praca / "nowy.txt")
        self.assertFalse(nowy["konflikt"])
        self.assertFalse(nowy["istnieje"])
        self.assertEqual(nowy["roznice"]["dodane"], 1)
        self.assertTrue(self.przygotuj("moja\n", None, plik=self.praca / "nowy.txt")["roznice"]["koniec_wiersza_po"])

    def test_podglad_bez_kosza_nie_obiecuje_kopii(self) -> None:
        self.assertFalse(self.przygotuj("x\n", self.wersja(), self.bez_kosza)["kopia_mozliwa"])

    def test_podglad_pliku_krytycznego_i_chronionego(self) -> None:
        wynik = self.przygotuj("x\n", self.wersja(), chronione=[self.k + "/praca/*"])
        self.assertEqual(wynik["ochrona"], "wzorzec")
        self.assertIsNone(self.przygotuj("x\n", self.wersja())["ochrona"])
        self.assertEqual(self.kod(self.przygotuj, "x\n", self.wersja(), chronione="nie-lista"), "dane-niepoprawne")


class TestOchrony(PodstawaEdytora):
    def test_etc_i_settings_json_sa_chronione(self) -> None:
        self.assertEqual(fe.ochrona("/etc/hosts", "/etc/hosts"), "etc")
        self.assertEqual(fe.ochrona("/etc/danaco/secrets/danaco-diagnostic/settings.json", None), "etc")
        self.assertEqual(fe.ochrona("/srv/aplikacja/settings.json", "/srv/aplikacja/settings.json"), "ustawienia")
        self.assertEqual(fe.ochrona("settings.json", None), "ustawienia")
        self.assertIsNone(fe.ochrona("/srv/aplikacja/inny.json", "/srv/aplikacja/inny.json"))
        self.assertIsNone(fe.ochrona("/srv/etc/hosts", None))

    def test_dowiazanie_do_etc_tez_jest_chronione(self) -> None:
        self.assertEqual(fe.ochrona("/srv/skrot", "/etc/hosts"), "etc")

    def test_wlasne_wzorce_zastepuja_domyslne(self) -> None:
        self.assertEqual(fe.ochrona("/srv/tajne/a.txt", None, ["/srv/tajne/*"]), "wzorzec")
        self.assertIsNone(fe.ochrona("/etc/hosts", None, ["/srv/tajne/*"]))

    def test_pliki_krytyczne_programu_sa_chronione(self) -> None:
        self.assertEqual(fe.ochrona("/etc/sudoers.d/x", None, ["/nic/*"]), "krytyczny:sudoers")
        self.assertEqual(fe.ochrona("/etc/caddy/Caddyfile", None, ["/nic/*"]), "krytyczny:caddy")


class TestRoznic(PodstawaEdytora):
    def test_brak_zmian(self) -> None:
        wynik = fe.roznice("a\nb\n", "a\nb\n")
        self.assertTrue(wynik["bez_zmian"])
        self.assertEqual((wynik["dodane"], wynik["usuniete"], wynik["tekst"]), (0, 0, ""))

    def test_zakonczenie_pliku_i_separator_sa_osobnymi_polami(self) -> None:
        wynik = fe.roznice("a\nb\n", "a\nb")
        self.assertTrue(wynik["koniec_wiersza_przed"])
        self.assertFalse(wynik["koniec_wiersza_po"])
        wynik = fe.roznice("a\r\nb\r\n", "a\nb\n")
        self.assertEqual((wynik["separator_przed"], wynik["separator_po"]), ("crlf", "lf"))
        self.assertEqual(fe.separator("a\r\nb\nc"), "mieszane")
        self.assertEqual(fe.separator("a\rb"), "cr")
        self.assertEqual(fe.separator("brak zakończeń"), "lf")

    def test_przycinanie_dlugich_roznic_zachowuje_liczniki(self) -> None:
        przed = "".join(f"stary {i}\n" for i in range(6000))
        po = "".join(f"nowy {i}\n" for i in range(6000))
        wynik = fe.roznice(przed, po)
        self.assertTrue(wynik["przyciete"])
        self.assertEqual((wynik["dodane"], wynik["usuniete"]), (6000, 6000))
        self.assertEqual(len(wynik["tekst"].splitlines()), fe.MAKS_WIERSZY_ROZNIC)

    def test_bardzo_duze_pliki_maja_tanie_roznice_z_jednym_blokiem(self) -> None:
        wspolne = [f"wiersz {i}" for i in range(40000)]
        przed = "\n".join(wspolne[:20000] + ["stary"] + wspolne[20000:]) + "\n"
        po = "\n".join(wspolne[:20000] + ["nowy", "drugi"] + wspolne[20000:]) + "\n"
        wynik = fe.roznice(przed, po)
        self.assertEqual((wynik["dodane"], wynik["usuniete"]), (2, 1))
        self.assertEqual(wynik["tekst"].count("@@"), 2)
        self.assertIn("-stary", wynik["tekst"].splitlines())


class TestFormatowania(PodstawaEdytora):
    def test_json_wciecie_polskie_znaki_i_koniec_pliku(self) -> None:
        wynik = fe.formatuj("/srv/a.json", '{"nazwa":"zażółć","lista":[1,2,{"x":null}],"b":true}')
        self.assertEqual(wynik["rodzaj"], "json")
        self.assertTrue(wynik["zmieniono"])
        self.assertEqual(wynik["tresc"], '{\n  "nazwa": "zażółć",\n  "lista": [\n    1,\n    2,\n    {\n      "x": null\n    }\n  ],\n  "b": true\n}\n')
        ponowne = fe.formatuj("/srv/a.json", wynik["tresc"])
        self.assertFalse(ponowne["zmieniono"])

    def test_json_zachowuje_wciecie_cztery_spacje_i_kolejnosc_kluczy(self) -> None:
        wynik = fe.formatuj("/srv/a.json", '{\n    "z": 1,\n    "a": 2\n}')
        self.assertEqual(wynik["tresc"], '{\n    "z": 1,\n    "a": 2\n}\n')

    def test_json_duze_liczby_calkowite_nie_traca_dokladnosci(self) -> None:
        wynik = fe.formatuj("/srv/a.json", '{"id":12345678901234567890}')
        self.assertIn("12345678901234567890", wynik["tresc"])

    def test_json_z_bledem_nie_jest_zmieniany_i_podaje_miejsce(self) -> None:
        wynik = fe.formatuj("/srv/a.json", '{\n  "a": 1,\n}\n')
        self.assertFalse(wynik["zmieniono"])
        self.assertEqual(wynik["tresc"], '{\n  "a": 1,\n}\n')
        self.assertIn(wynik["blad"]["wiersz"], (2, 3))
        self.assertIn("komunikat", wynik["blad"])

    def test_yaml_zachowuje_komentarze_i_usuwa_biale_znaki_na_koncach(self) -> None:
        pytest_yaml = pytest_skip_bez_yaml()
        if pytest_yaml:
            self.skipTest(pytest_yaml)
        wynik = fe.formatuj("/srv/a.yaml", "# komentarz  \nklucz: wartość   \nlista:\n  - a\n  - b  \n\n\n")
        self.assertEqual(wynik["rodzaj"], "yaml")
        self.assertEqual(wynik["tresc"], "# komentarz\nklucz: wartość\nlista:\n  - a\n  - b\n")
        self.assertTrue(wynik["zmieniono"])

    def test_yaml_nie_rusza_spacji_w_blokach_tekstu_gdy_zmieniloby_dane(self) -> None:
        if pytest_skip_bez_yaml():
            self.skipTest("brak PyYAML")
        zrodlo = "tekst: |\n  linia z końcowymi spacjami   \n  druga\n"
        wynik = fe.formatuj("/srv/a.yml", zrodlo)
        import yaml
        self.assertEqual(yaml.safe_load(wynik["tresc"]), yaml.safe_load(zrodlo))

    def test_yaml_z_bledem(self) -> None:
        if pytest_skip_bez_yaml():
            self.skipTest("brak PyYAML")
        wynik = fe.formatuj("/srv/a.yaml", "a: [1, 2\nb: 3\n")
        self.assertFalse(wynik["zmieniono"])
        self.assertIsNotNone(wynik["blad"])

    def test_inne_pliki_wracaja_bez_zmian(self) -> None:
        wynik = fe.formatuj("/srv/a.conf", "a   =   1  \n")
        self.assertIsNone(wynik["rodzaj"])
        self.assertFalse(wynik["zmieniono"])
        self.assertEqual(wynik["tresc"], "a   =   1  \n")


def pytest_skip_bez_yaml() -> str | None:
    try:
        import yaml  # noqa: F401
    except ImportError:
        return "brak PyYAML"
    return None
