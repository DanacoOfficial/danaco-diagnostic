import dataclasses
import errno
import io
import json
import os
import shlex
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any
from unittest import mock

from danaco_diagnostic import eksplorator as e
from danaco_diagnostic.domeny.pliki import pliki_krytyczne
from danaco_diagnostic.eksplorator import BladPliku
from danaco_diagnostic.wspolne import sciezki
from danaco_diagnostic.pliki_serwerow import PlikiSerwerow, zamknij_wyjscia
from danaco_diagnostic.uwierzytelnianie import BladAkcji
from danaco_diagnostic.ustawienia import Sasiad

from .podstawa import FalszywyZegar, PrzypadekZKatalogiem, ustawienia_probne


class TestOperacjiNaPlikach(PrzypadekZKatalogiem):
    def test_zamkniecie_potokow_procesu(self) -> None:
        proces = subprocess.Popen([sys.executable, "-c", "pass"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        proces.wait()
        zamknij_wyjscia(proces)
        self.assertTrue(proces.stdout.closed and proces.stderr.closed)

    def setUp(self) -> None:
        super().setUp()
        self.k = str(self.katalog)
        (self.katalog / "b.txt").write_text("zażółć\n", encoding="utf-8")
        (self.katalog / "A-katalog").mkdir()
        (self.katalog / "obraz.bin").write_bytes(b"\x89PNG\x00\x01")
        os.symlink("b.txt", self.katalog / "link")

    def kod(self, funkcja, *argumenty) -> str:
        with self.assertRaises(BladPliku) as kontekst:
            funkcja(*argumenty)
        return kontekst.exception.kod

    def test_sciezka_normalizowana_i_walidowana(self) -> None:
        self.assertEqual(e.sciezka("//etc/../etc//caddy/"), "/etc/caddy")
        for zla in ("etc", "", None, "/a\x00b", "/" + "a" * 5000):
            with self.subTest(zla=zla):
                self.assertEqual(self.kod(e.sciezka, zla), "sciezka-niepoprawna")

    def test_lista_katalogi_najpierw_i_dowiazania(self) -> None:
        wynik = e.lista(self.k)
        self.assertEqual([w["nazwa"] for w in wynik["wpisy"]], ["A-katalog", "b.txt", "link", "obraz.bin"])
        link = next(w for w in wynik["wpisy"] if w["nazwa"] == "link")
        self.assertEqual((link["typ"], link["cel"], link["cel_katalog"]), ("dowiazanie", "b.txt", False))
        self.assertEqual(next(w for w in wynik["wpisy"] if w["nazwa"] == "b.txt")["rozmiar"], len("zażółć\n".encode()))
        self.assertEqual(self.kod(e.lista, self.k + "/b.txt"), "nie-katalog")
        self.assertEqual(self.kod(e.lista, self.k + "/brak"), "nie-ma")

    def test_odczyt_tekstu_i_odmowa_dla_binarnego(self) -> None:
        wynik = e.tekst(self.k + "/b.txt")
        self.assertEqual(wynik["tresc"], "zażółć\n")
        self.assertEqual(self.kod(e.tekst, self.k + "/obraz.bin"), "plik-binarny")
        self.assertEqual(self.kod(e.tekst, self.k + "/A-katalog"), "nie-plik")
        with mock.patch.object(e, "MAKS_TEKST_B", 3):
            self.assertEqual(self.kod(e.tekst, self.k + "/b.txt"), "za-duzy")

    def test_zapis_z_kontrola_zmiany_i_zachowaniem_praw(self) -> None:
        sciezka = self.k + "/b.txt"
        os.chmod(sciezka, 0o640)
        odczyt = e.tekst(sciezka)
        e.zapisz(sciezka, "nowa treść\n".encode(), odczyt["zmieniono_ns"])
        self.assertEqual(Path(sciezka).read_text(encoding="utf-8"), "nowa treść\n")
        self.assertEqual(stat.S_IMODE(os.stat(sciezka).st_mode), 0o640)
        self.assertEqual(self.kod(e.zapisz, sciezka, b"x", odczyt["zmieniono_ns"]), "plik-zmieniony")
        self.assertEqual(self.kod(e.zapisz, sciezka, b"x", None), "istnieje")
        przez_link = e.tekst(self.k + "/link")
        e.zapisz(self.k + "/link", b"przez link\n", przez_link["zmieniono_ns"])
        self.assertTrue(os.path.islink(self.k + "/link"))
        self.assertEqual(Path(sciezka).read_text(encoding="utf-8"), "przez link\n")
        e.zapisz(self.k + "/nowy.txt", b"nowy\n", None)
        self.assertEqual(stat.S_IMODE(os.stat(self.k + "/nowy.txt").st_mode), 0o644)
        self.assertEqual([p.name for p in self.katalog.iterdir() if "danaco-zapis" in p.name], [])

    def test_wersja_pliku_widzi_podmiane_o_tym_samym_czasie_zmiany(self) -> None:
        sciezka = self.k + "/b.txt"
        odczyt = e.tekst(sciezka)
        self.assertRegex(odczyt["zmieniono_ns"], r"^\d+-\d+-\d+-\d+$")
        przed = os.stat(sciezka)
        zastepca = self.k + "/zastepca"
        Path(zastepca).write_text("zażółć\n", encoding="utf-8")
        os.utime(zastepca, ns=(przed.st_atime_ns, przed.st_mtime_ns))
        os.replace(zastepca, sciezka)
        self.assertEqual(os.stat(sciezka).st_mtime_ns, przed.st_mtime_ns)
        self.assertEqual(self.kod(e.zapisz, sciezka, b"x", odczyt["zmieniono_ns"]), "plik-zmieniony")
        self.assertEqual(self.kod(e.zapisz, sciezka, b"x", "123"), "plik-zmieniony")

    def test_wykonaj_odrzuca_wersje_w_zlym_formacie(self) -> None:
        with self.assertRaises(BladPliku) as kontekst:
            e.wykonaj("zapisz", {"sciezka": self.k + "/b.txt", "zmieniono_ns": "12; rm"}, e.ZasadyKosza(None), io.BytesIO(b"x"), io.BytesIO())
        self.assertEqual(kontekst.exception.kod, "dane-niepoprawne")

    def test_zapis_zachowuje_setuid_i_atrybuty_rozszerzone(self) -> None:
        sciezka = self.k + "/b.txt"
        os.chmod(sciezka, 0o2755)
        try:
            os.setxattr(sciezka, "user.danaco-probny", b"wartosc")
        except OSError:
            atrybuty = False
        else:
            atrybuty = True
        e.zapisz(sciezka, b"nowa\n", e.tekst(sciezka)["zmieniono_ns"])
        self.assertEqual(stat.S_IMODE(os.stat(sciezka).st_mode), 0o2755)
        if atrybuty:
            self.assertEqual(os.getxattr(sciezka, "user.danaco-probny"), b"wartosc")

    def test_zapis_pliku_z_twardym_dowiazaniem_jest_w_miejscu(self) -> None:
        sciezka = self.k + "/b.txt"
        os.link(sciezka, self.k + "/twarde")
        i_wezel = os.stat(sciezka).st_ino
        e.zapisz(sciezka, b"nowa tresc\n", e.tekst(sciezka)["zmieniono_ns"])
        self.assertEqual(os.stat(sciezka).st_ino, i_wezel)
        self.assertEqual(Path(self.k, "twarde").read_text(encoding="utf-8"), "nowa tresc\n")
        e.zapisz(sciezka, b"x", e.tekst(sciezka)["zmieniono_ns"])
        self.assertEqual(Path(self.k, "twarde").read_bytes(), b"x")

    def test_nowe_pliki_z_sekretami_maja_prawa_0600(self) -> None:
        for nazwa in ("a.env", "a.token", "a.key"):
            e.zapisz(f"{self.k}/{nazwa}", b"x\n", None)
            self.assertEqual(stat.S_IMODE(os.stat(f"{self.k}/{nazwa}").st_mode), 0o600, nazwa)
        e.zapisz(self.k + "/zwykly.txt", b"x\n", None)
        self.assertEqual(stat.S_IMODE(os.stat(self.k + "/zwykly.txt").st_mode), 0o644)

    def krytyczne(self):
        import re
        return mock.patch.object(pliki_krytyczne, "KRYTYCZNE", ((("sudoers"), re.compile(re.escape(self.k) + r"/krytyczny\.conf$")),))

    def test_plik_krytyczny_zapisuje_sie_bez_dodatkowego_potwierdzenia_po_sprawdzeniu_programem(self) -> None:
        # Zasada: potwierdzenie bez blokad. Ostrzega okno edytora; zaplecze nie wymaga parametru potwierdzenia, a sprawdzenie programem
        # narzędziowym zostaje.
        sciezka = self.k + "/krytyczny.conf"
        Path(sciezka).write_text("stare\n", encoding="utf-8")
        wersja = e.tekst(sciezka)
        with self.krytyczne(), mock.patch.object(e, "_sprawdz_krytyczny") as sprawdz:
            self.assertTrue(e.tekst(sciezka)["krytyczny"])
            e.zapisz(sciezka, b"nowe\n", wersja["zmieniono_ns"])
            sprawdz.assert_called_once()
        self.assertEqual(Path(sciezka).read_text(encoding="utf-8"), "nowe\n")

    def test_plik_krytyczny_przez_dowiazanie_tez_jest_sprawdzany_programem(self) -> None:
        sciezka = self.k + "/krytyczny.conf"
        Path(sciezka).write_text("stare\n", encoding="utf-8")
        os.symlink(sciezka, self.k + "/skrot.conf")
        with self.krytyczne(), mock.patch.object(e, "_sprawdz_krytyczny") as sprawdz:
            wersja = e.tekst(self.k + "/skrot.conf")
            self.assertTrue(wersja["krytyczny"])
            e.zapisz(self.k + "/skrot.conf", b"x", wersja["zmieniono_ns"])
            sprawdz.assert_called_once()
        self.assertEqual(Path(sciezka).read_text(encoding="utf-8"), "x")

    def test_blad_walidatora_zostawia_plik_bez_zmian_i_podaje_wynik(self) -> None:
        sciezka = self.k + "/krytyczny.conf"
        Path(sciezka).write_text("stare\n", encoding="utf-8")
        wersja = e.tekst(sciezka)["zmieniono_ns"]
        with self.krytyczne(), mock.patch.object(e, "_sprawdz_krytyczny", side_effect=BladPliku("walidacja-nieudana", "Program visudo odrzucił zmianę\nwiersz 1")):
            with self.assertRaises(BladPliku) as kontekst:
                e.zapisz(sciezka, b"zle\n", wersja)
        self.assertEqual((kontekst.exception.kod, "wiersz 1" in kontekst.exception.komunikat), ("walidacja-nieudana", True))
        self.assertEqual(Path(sciezka).read_text(encoding="utf-8"), "stare\n")

    def test_wyslany_plik_krytyczny_jest_sprawdzany_programem_jak_zapis_z_edytora(self) -> None:
        """Wysłanie z przeglądarki na plik z `KRYTYCZNE` przechodzi `_sprawdz_krytyczny` (także przez dowiązanie); odrzucona treść nie dotyka pliku."""
        sciezka = self.k + "/krytyczny.conf"
        Path(sciezka).write_text("stare\n", encoding="utf-8")
        with self.krytyczne(), mock.patch.object(e, "_sprawdz_krytyczny", side_effect=BladPliku("walidacja-nieudana", "Program visudo odrzucił zmianę")) as sprawdz:
            self.assertEqual(self.kod(e.wyslij, self.k, "krytyczny.conf", 4, True, io.BytesIO(b"zle\n")), "walidacja-nieudana")
        sprawdz.assert_called_once_with("sudoers", sciezka, b"zle\n", sciezka)
        self.assertEqual(Path(sciezka).read_text(encoding="utf-8"), "stare\n")
        self.assertFalse(any("danaco-wysylanie" in p.name for p in self.katalog.iterdir()))
        with self.krytyczne(), mock.patch.object(e, "_sprawdz_krytyczny") as sprawdz:
            e.wyslij(self.k, "krytyczny.conf", 6, True, io.BytesIO(b"dobre\n"))
            sprawdz.assert_called_once_with("sudoers", sciezka, b"dobre\n", sciezka)
        self.assertEqual(Path(sciezka).read_text(encoding="utf-8"), "dobre\n")
        os.symlink(sciezka, self.k + "/skrot.conf")
        with self.krytyczne(), mock.patch.object(e, "_sprawdz_krytyczny") as sprawdz:
            e.wyslij(self.k, "skrot.conf", 2, True, io.BytesIO(b"x\n"))
            sprawdz.assert_called_once_with("sudoers", sciezka, b"x\n", self.k + "/skrot.conf")
        self.assertEqual(Path(sciezka).read_text(encoding="utf-8"), "x\n")

    def test_nowy_plik_krytyczny_tez_jest_sprawdzany_a_wiekszy_niz_limit_odrzucany(self) -> None:
        sciezka = self.k + "/krytyczny.conf"
        with self.krytyczne(), mock.patch.object(e, "_sprawdz_krytyczny") as sprawdz:
            e.wyslij(self.k, "krytyczny.conf", 2, False, io.BytesIO(b"x\n"))
            sprawdz.assert_called_once_with("sudoers", sciezka, b"x\n", sciezka)
        self.assertEqual(Path(sciezka).read_text(encoding="utf-8"), "x\n")
        with self.krytyczne(), mock.patch.object(e, "MAKS_TEKST_B", 3), mock.patch.object(e, "_sprawdz_krytyczny") as sprawdz:
            self.assertEqual(self.kod(e.wyslij, self.k, "krytyczny.conf", 4, True, io.BytesIO(b"abcd")), "za-duzy")
            sprawdz.assert_not_called()
            self.assertEqual(self.kod(e.wyslij, self.k, "krytyczny.conf", 3, True, io.BytesIO(b"ab")), "przerwane")
        self.assertEqual(Path(sciezka).read_text(encoding="utf-8"), "x\n")
        with self.krytyczne(), mock.patch.object(e, "_sprawdz_krytyczny") as sprawdz:
            e.wyslij(self.k, "zwykly.bin", 4, False, io.BytesIO(b"abcd"))
            sprawdz.assert_not_called()
        self.assertEqual((self.katalog / "zwykly.bin").read_bytes(), b"abcd")

    def test_bledy_systemu_trafiaja_na_strone_po_polsku(self) -> None:
        odmowa = e._odmowa_systemu(OSError(errno.ENAMETOOLONG, "File name too long"), "/katalog/plik")
        self.assertEqual((odmowa.kod, odmowa.komunikat), ("blad-systemu", "/katalog/plik: nazwa pliku albo ścieżka jest za długa."))
        for numer in (errno.ENOSPC, errno.EDQUOT, errno.EXDEV, errno.EBUSY, errno.EROFS, errno.ELOOP, errno.EINVAL, errno.ENOTEMPTY, errno.EMLINK):
            with self.subTest(errno=numer):
                komunikat = e._odmowa_systemu(OSError(numer, "English description"), "/x").komunikat
                self.assertNotIn("English", komunikat)
                self.assertTrue(komunikat.startswith("/x: ") and komunikat.endswith("."), komunikat)
        self.assertEqual(e._odmowa_systemu(OSError(errno.EIO, "Input/output error"), "/x").komunikat, f"/x: błąd systemu plików (kod {errno.EIO}).")
        self.assertEqual(e._odmowa_systemu(OSError("bez numeru"), "/x").komunikat, "/x: błąd systemu plików.")
        self.assertEqual(e._odmowa_systemu(PermissionError(errno.EACCES, "Permission denied"), "/x").kod, "brak-dostepu")

    def test_za_dluga_nazwa_nowego_katalogu_to_nazwa_niepoprawna(self) -> None:
        self.assertEqual(self.kod(e.katalog, self.k + "/" + "a" * 256), "nazwa-niepoprawna")
        self.assertEqual(self.kod(e.katalog, "/"), "nazwa-niepoprawna")
        e.katalog(self.k + "/" + "a" * 255)
        self.assertTrue((self.katalog / ("a" * 255)).is_dir())

    def test_rozpoznawanie_plikow_krytycznych(self) -> None:
        oczekiwane = {
            "/etc/sudoers": "sudoers", "/etc/sudoers.d/danaco-diagnostic-agent": "sudoers", "/etc/ssh/sshd_config": "sshd", "/etc/ssh/sshd_config.d/10-x.conf": "sshd",
            "/etc/fstab": "fstab", "/etc/caddy/Caddyfile": "caddy", "/etc/caddy/witryny/a.caddy": "caddy",
            "/etc/systemd/system/a.service": "systemd", "/etc/systemd/system/a.timer": "systemd", "/etc/systemd/system/a.socket": "systemd",
            "/etc/systemd/system/a.mount": "systemd", "/etc/systemd/system/a.path": "systemd", "/etc/systemd/system/a.target": "systemd",
            "/etc/systemd/system/a.service.d/x.conf": None, "/etc/hosts": None, "/etc/sudoers.bak": None, "/etc/caddy": None,
        }
        for sciezka, rodzaj in oczekiwane.items():
            self.assertEqual(e.rodzaj_pliku_krytycznego(sciezka), rodzaj, sciezka)

    def test_sudoers_sprawdzany_visudo(self) -> None:
        if not Path("/usr/sbin/visudo").exists():
            self.skipTest("Brak visudo.")
        e._sprawdz_krytyczny("sudoers", "/etc/sudoers.d/probny", b"# komentarz\ndanaco-diagnostic-agent ALL=(ALL) NOPASSWD: ALL\n")
        with self.assertRaises(BladPliku) as kontekst:
            e._sprawdz_krytyczny("sudoers", "/etc/sudoers.d/probny", b"to nie jest poprawna skladnia @@@\n")
        self.assertEqual(kontekst.exception.kod, "walidacja-nieudana")
        self.assertIn("visudo", kontekst.exception.komunikat)

    def walidacja_caddy_z_dowiazaniem(self, wzgledna: str, cel: Path) -> list[str]:
        """Uruchamia sprawdzenie pliku Caddy w katalogu `k/a/b/caddy` (z kopią roboczą w `k/a/b/robocze`) i zwraca treść pliku
        w kopii, jak widzi ją walidator; walidator jest mockiem, bo liczy się miejsce zapisu kopii."""
        korzen = self.katalog / "a" / "b" / "caddy"
        robocze = self.katalog / "a" / "b" / "robocze"
        robocze.mkdir(parents=True)
        (korzen / "witryny").parent.mkdir(parents=True, exist_ok=True)
        widziane: list[str] = []

        def walidator(polecenie, *argumenty, **nazwane) -> None:
            widziane.append(Path(polecenie[-1]).parent.joinpath(wzgledna).read_text(encoding="utf-8"))

        with (mock.patch.object(pliki_krytyczne, "KATALOG_CADDY", str(korzen)), mock.patch.object(pliki_krytyczne, "_program", return_value="/bin/true"),
              mock.patch.object(pliki_krytyczne, "_uruchom_walidator", walidator), mock.patch.object(tempfile, "tempdir", str(robocze))):
            e._sprawdz_krytyczny("caddy", str(cel), "nowa treść\n".encode(), str(korzen / wzgledna))
        return widziane

    def test_plik_caddy_za_dowiazaniem_poza_katalogiem_nie_jest_zapisywany_poza_kopia_robocza(self) -> None:
        korzen = self.katalog / "a" / "b" / "caddy"
        korzen.mkdir(parents=True)
        (korzen / "Caddyfile").write_text("import witryny/*\n", encoding="utf-8")
        obcy = self.katalog / "obcy"
        obcy.mkdir()
        (obcy / "a.caddy").write_text("stara treść\n", encoding="utf-8")
        os.symlink(obcy / "a.caddy", korzen / "witryna.caddy")
        self.assertEqual(self.walidacja_caddy_z_dowiazaniem("witryna.caddy", obcy / "a.caddy"), ["nowa treść\n"])
        self.assertEqual((obcy / "a.caddy").read_text(encoding="utf-8"), "stara treść\n")
        self.assertEqual(sorted(p.name for p in (self.katalog / "a" / "b").iterdir()), ["caddy", "robocze"])
        self.assertEqual(list((self.katalog / "a" / "b" / "robocze").iterdir()), [])

    def test_plik_caddy_w_katalogu_bedacym_dowiazaniem_nie_zapisuje_do_celu_dowiazania(self) -> None:
        korzen = self.katalog / "a" / "b" / "caddy"
        korzen.mkdir(parents=True)
        (korzen / "Caddyfile").write_text("import witryny/*\n", encoding="utf-8")
        obcy = self.katalog / "obcy"
        obcy.mkdir()
        (obcy / "a.caddy").write_text("stara treść\n", encoding="utf-8")
        os.symlink(obcy, korzen / "witryny")
        self.assertEqual(self.walidacja_caddy_z_dowiazaniem("witryny/a.caddy", obcy / "a.caddy"), ["nowa treść\n"])
        self.assertEqual((obcy / "a.caddy").read_text(encoding="utf-8"), "stara treść\n")

    def test_caddyfile_bedacy_dowiazaniem_dostaje_w_kopii_przepisane_sciezki_importu(self) -> None:
        korzen = self.katalog / "a" / "b" / "caddy"
        (korzen / "witryny").mkdir(parents=True)
        obcy = self.katalog / "obcy"
        obcy.mkdir()
        (obcy / "Caddyfile").write_text(f"import {korzen}/witryny/*.caddy\n", encoding="utf-8")
        os.symlink(obcy / "Caddyfile", korzen / "Caddyfile")
        robocze = self.katalog / "a" / "b" / "robocze"
        robocze.mkdir()
        widziane: list[tuple[bool, str]] = []

        def walidator(polecenie, *argumenty, **nazwane) -> None:
            glowny = Path(polecenie[-1])
            widziane.append((glowny.is_symlink(), glowny.read_text(encoding="utf-8")))

        with (mock.patch.object(pliki_krytyczne, "KATALOG_CADDY", str(korzen)), mock.patch.object(pliki_krytyczne, "_program", return_value="/bin/true"),
              mock.patch.object(pliki_krytyczne, "_uruchom_walidator", walidator), mock.patch.object(tempfile, "tempdir", str(robocze))):
            e._sprawdz_krytyczny("caddy", str(korzen / "witryny" / "a.caddy"), b"nowa\n", str(korzen / "witryny" / "a.caddy"))
        self.assertEqual(len(widziane), 1)
        czy_dowiazanie, tresc = widziane[0]
        self.assertFalse(czy_dowiazanie)
        self.assertNotIn(str(korzen), tresc)
        self.assertIn(str(robocze), tresc)
        self.assertEqual((obcy / "Caddyfile").read_text(encoding="utf-8"), f"import {korzen}/witryny/*.caddy\n")

    def test_dowiazania_wzgledne_w_katalogu_caddy_sa_rozwiazywane_wzgledem_oryginalu(self) -> None:
        korzen = self.katalog / "a" / "b" / "caddy"
        korzen.mkdir(parents=True)
        obcy = self.katalog / "obcy"
        (obcy / "witryny").mkdir(parents=True)
        (obcy / "Caddyfile").write_text("import witryny/*\n", encoding="utf-8")
        (obcy / "witryny" / "a.caddy").write_text("stara treść\n", encoding="utf-8")
        os.symlink(os.path.relpath(obcy / "Caddyfile", korzen), korzen / "Caddyfile")
        os.symlink(os.path.relpath(obcy / "witryny", korzen), korzen / "witryny")
        self.assertEqual(self.walidacja_caddy_z_dowiazaniem("witryny/a.caddy", obcy / "witryny" / "a.caddy"), ["nowa treść\n"])
        self.assertEqual((obcy / "witryny" / "a.caddy").read_text(encoding="utf-8"), "stara treść\n")

    def test_brak_walidatora_wstrzymuje_zapis(self) -> None:
        with mock.patch.object(pliki_krytyczne, "KATALOGI_PROGRAMOW", ()), mock.patch.dict(os.environ, {"PATH": ""}):
            self.assertEqual(self.kod(e._sprawdz_krytyczny, "systemd", "/etc/systemd/system/a.service", b"[Service]\n"), "walidator-niedostepny")

    def test_katalog_nazwa_i_ochrona(self) -> None:
        e.katalog(self.k + "/nowy")
        self.assertTrue(os.path.isdir(self.k + "/nowy"))
        self.assertEqual(self.kod(e.katalog, self.k + "/nowy"), "istnieje")
        self.assertEqual(self.kod(e.katalog, self.k + "/brak/nowy"), "nie-ma")
        self.assertEqual(e.zmien_nazwe(self.k + "/b.txt", "c.txt")["sciezka"], self.k + "/c.txt")
        self.assertEqual(self.kod(e.zmien_nazwe, self.k + "/c.txt", "A-katalog"), "istnieje")
        for zla in ("", "..", "a/b", "x\x00"):
            self.assertEqual(self.kod(e.zmien_nazwe, self.k + "/c.txt", zla), "nazwa-niepoprawna")
        # Wpisy krytyczne tylko rozpoznajemy (bez prawdziwej zmiany nazwy ani usunięcia: testy mogą działać jako root).
        for krytyczna in ("/", "/etc", "/danaco", "/danaco-projects", "/danaco-services", "/danaco-services/danaco-diagnostic", "/usr/lib", "/etc/ssh", "/var/lib",
                          "/danaco-nexus", "/danaco-nexus/danaco-services", "/danaco-nexus/danaco-trash", "/danaco-server/danaco-projects",
                          "/danaco-nexus/danaco-services/danaco-diagnostic", "/danaco-server/danaco-services/caddy",
                          "/danaco-server/danaco-services/danaco-diagnostic/app", "/danaco-nexus/danaco-services/danaco-diagnostic/data",
                          "/danaco-nexus/danaco-services/danaco-diagnostic/index.html", "/danaco-services/danaco-diagnostic/app",
                          "/danaco-server/danaco-services/logs/danaco-diagnostic", "/danaco-nexus/danaco-services/logs/danaco-diagnostic/production"):
            self.assertTrue(e.sciezka_krytyczna(krytyczna), krytyczna)
        for zwykla in ("/danaco-nexus/danaco-projects/klient", "/danaco-server/danaco-users/danaco-official/praca", "/danaco-nexus/danaco-services/caddy/witryny",
                       "/danaco-nexus/danaco-services/danaco-diagnostic/data/odwiedziny", "/danaco-nexus/danaco-services/logs/danaco-lex/production",
                       "/danaco-nexus/danaco-services/logs/danaco-diagnostic/production/akcje-2026-10.jsonl"):
            self.assertFalse(e.sciezka_krytyczna(zwykla), zwykla)

    def test_zmiana_nazwy_i_usuniecie_wpisu_krytycznego_nie_sa_odrzucane_z_powodu_krytycznosci(self) -> None:
        krytyczny = Path(self.k) / "etc"
        krytyczny.mkdir()
        with mock.patch.object(sciezki, "KATALOGI_KRYTYCZNE", frozenset({str(krytyczny), str(krytyczny / "dane")})):
            (krytyczny / "dane").mkdir()
            self.assertTrue(e.sciezka_krytyczna(str(krytyczny / "dane")))
            self.assertEqual(e.zmien_nazwe(str(krytyczny / "dane"), "dane2")["sciezka"], str(krytyczny / "dane2"))
            self.assertEqual(e.usun(str(krytyczny / "dane2"), e.ZasadyKosza(None), True), {"sciezka": str(krytyczny / "dane2"), "kosz": False})
            self.assertFalse((krytyczny / "dane2").exists())

    def test_lista_oznacza_pliki_krytyczne_tez_na_ostrzezenie_przy_zastepowaniu(self) -> None:
        """Plik sprawdzany programem narzędziowym (sudoers, sshd, fstab, Caddy, jednostki) i dowiązanie do niego mają w liście `krytyczny`,
        więc okno „Zastąp” przy wysyłaniu pliku może ostrzec o skutku tak samo jak przy usuwaniu; zwykłe wpisy i katalogi nie."""
        (self.katalog / "krytyczny.conf").write_text("x\n", encoding="utf-8")
        os.symlink("krytyczny.conf", self.katalog / "skrot.conf")
        with self.krytyczne():
            wpisy = {w["nazwa"]: w["krytyczny"] for w in e.lista(self.k)["wpisy"]}
        self.assertEqual(wpisy, {"A-katalog": False, "b.txt": False, "krytyczny.conf": True, "link": False, "obraz.bin": False, "skrot.conf": True})
        self.assertFalse(any(w["krytyczny"] for w in e.lista(self.k)["wpisy"]))

    def test_lista_oznacza_wpisy_krytyczne(self) -> None:
        krytyczny = Path(self.k) / "A-katalog"
        with mock.patch.object(sciezki, "KATALOGI_KRYTYCZNE", frozenset({str(krytyczny)})):
            wpisy = {w["nazwa"]: w["krytyczny"] for w in e.lista(self.k)["wpisy"]}
        self.assertEqual(wpisy, {"A-katalog": True, "b.txt": False, "link": False, "obraz.bin": False})

    def test_usuwanie_tylko_przez_nakladke_kosza(self) -> None:
        self.assertEqual(self.kod(e.usun, self.k + "/b.txt", e.ZasadyKosza(None)), "bez-kosza")
        Path(self.k, "na-stale.txt").write_text("x", encoding="utf-8")
        self.assertEqual(e.usun(self.k + "/na-stale.txt", e.ZasadyKosza(None), trwale=True)["kosz"], False)
        self.assertFalse(Path(self.k, "na-stale.txt").exists())
        kosz = self.katalog / "kosz"
        kosz.mkdir()
        nakladka = self.katalog / "rm-kosz"
        nakladka.write_text(f'#!/bin/sh\n[ "$1" = -r ] && [ "$2" = -- ] && exec mv -- "$3" {shlex.quote(str(kosz))}/\nexit 9\n', encoding="utf-8")
        nakladka.chmod(0o755)
        self.assertEqual(e.usun(self.k + "/A-katalog", e.ZasadyKosza(nakladka))["kosz"], True)
        self.assertTrue((kosz / "A-katalog").is_dir())
        self.assertFalse((self.katalog / "A-katalog").exists())
        zla = self.katalog / "rm-zly"
        zla.write_text("#!/bin/sh\necho 'rm: brak miejsca' >&2\nexit 1\n", encoding="utf-8")
        zla.chmod(0o755)
        with self.assertRaises(BladPliku) as kontekst:
            e.usun(self.k + "/b.txt", e.ZasadyKosza(zla))
        self.assertEqual((kontekst.exception.kod, kontekst.exception.komunikat), ("usuwanie-nieudane", "rm: brak miejsca"))

    def test_poza_koszem_tylko_po_potwierdzeniu_trwalego_usuniecia(self) -> None:
        nakladka = self.katalog / "rm-kasuje"
        nakladka.write_text('#!/bin/sh\nexec rm -r -- "$3"\n', encoding="utf-8")
        nakladka.chmod(0o755)
        zakres = e.ZasadyKosza(nakladka, zakres=("/danaco-projects",))
        self.assertFalse(zakres.do_kosza(self.k + "/b.txt"))
        self.assertTrue(zakres.do_kosza("/danaco-projects/a/b"))
        self.assertEqual(self.kod(e.usun, self.k + "/b.txt", zakres), "bez-kosza")
        self.assertTrue((self.katalog / "b.txt").exists())
        self.assertEqual(e.usun(self.k + "/b.txt", zakres, trwale=True)["kosz"], False)
        self.assertFalse((self.katalog / "b.txt").exists())
        wyjatki = e.ZasadyKosza(nakladka, wyjatki=("/tmp", "/danaco-users/*/tmp"))
        self.assertFalse(wyjatki.do_kosza("/tmp/x/y"))
        self.assertFalse(wyjatki.do_kosza("/danaco-users/danaco-official/tmp/plik"))
        self.assertTrue(wyjatki.do_kosza("/danaco-users/danaco-official/praca/plik"))
        dysk = e.ZasadyKosza(nakladka, zakres=("/danaco-users|/srv/dysk/user",), wyjatki=("/danaco-users/*/tmp",))
        self.assertFalse(dysk.do_kosza("/srv/dysk/user/danaco-official/tmp"))
        self.assertTrue(dysk.do_kosza("/srv/dysk/user/danaco-official/praca"))
        self.assertFalse(dysk.do_kosza("/srv/dysk/user"))
        self.assertFalse(dysk.do_kosza("/danaco-users"))

    def test_pobranie_z_naglowkiem(self) -> None:
        wyjscie = io.BytesIO()
        e.pobierz(self.k + "/obraz.bin", wyjscie)
        naglowek, _, dane = wyjscie.getvalue().partition(b"\n")
        self.assertEqual(json.loads(naglowek), {"nazwa": "obraz.bin", "rozmiar": 6, "typ": None})
        self.assertEqual(dane, b"\x89PNG\x00\x01")
        self.assertEqual(self.kod(e.pobierz, self.k + "/A-katalog", io.BytesIO()), "nie-plik")

    def test_wyslane_nowe_pliki_z_sekretami_maja_prawa_0600(self) -> None:
        for nazwa in ("wyslany.env", "wyslany.token", "wyslany.key"):
            e.wyslij(self.k, nazwa, 2, False, io.BytesIO(b"x\n"))
            self.assertEqual(stat.S_IMODE(os.stat(f"{self.k}/{nazwa}").st_mode), 0o600, nazwa)
        e.wyslij(self.k, "zwykly.txt", 2, False, io.BytesIO(b"x\n"))
        self.assertEqual(stat.S_IMODE(os.stat(self.k + "/zwykly.txt").st_mode), 0o644)

    def test_wyslanie_nowego_nadpisanie_i_przerwanie(self) -> None:
        e.wyslij(self.k, "nowy.bin", 3, False, io.BytesIO(b"abcdef"))
        self.assertEqual((self.katalog / "nowy.bin").read_bytes(), b"abc")
        self.assertEqual(self.kod(e.wyslij, self.k, "nowy.bin", 1, False, io.BytesIO(b"x")), "istnieje")
        os.chmod(self.k + "/nowy.bin", 0o600)
        e.wyslij(self.k, "nowy.bin", 1, True, io.BytesIO(b"x"))
        self.assertEqual(((self.katalog / "nowy.bin").read_bytes(), stat.S_IMODE(os.stat(self.k + "/nowy.bin").st_mode)), (b"x", 0o600))
        self.assertEqual(self.kod(e.wyslij, self.k, "urwany.bin", 10, False, io.BytesIO(b"abc")), "przerwane")
        self.assertFalse(any("danaco-wysylanie" in p.name or p.name == "urwany.bin" for p in self.katalog.iterdir()))
        self.assertEqual(self.kod(e.wyslij, self.k, "A-katalog", 1, True, io.BytesIO(b"x")), "nie-plik")

    def test_wiersz_polecen_odmowa_na_stderr(self) -> None:
        wyjscie, bledy = io.BytesIO(), io.BytesIO()
        with mock.patch.object(sys, "stdout", mock.Mock(buffer=wyjscie)), mock.patch.object(sys, "stderr", mock.Mock(buffer=bledy)), \
                mock.patch.object(sys, "stdin", mock.Mock(buffer=io.BytesIO())):
            self.assertEqual(e.main("lista", json.dumps({"sciezka": self.k + "/brak"}), None), 2)
            self.assertEqual(json.loads(bledy.getvalue())["kod"], "nie-ma")
            self.assertEqual(e.main("lista", "nie json", None), 2)
            self.assertEqual(e.main("lista", json.dumps({"sciezka": self.k}), None), 0)
        self.assertEqual(json.loads(wyjscie.getvalue())["razem"], 4)


class TestPlikowSerwerow(PrzypadekZKatalogiem):
    def pliki(self) -> PlikiSerwerow:
        u = ustawienia_probne(self.katalog, sasiedzi=[{"serwer": "danaco-web", "adresy": [], "ssh": "danaco-official@137.74.41.149", "ssh_konto": "danaco-official"}])
        sasiedzi = mock.Mock()
        sasiedzi.gniazdo.return_value = None
        self.zegar = FalszywyZegar(100.0)
        return PlikiSerwerow(lambda: u, sasiedzi, zegar=self.zegar)

    def test_polecenie_lokalne_poza_sandbox_i_zdalne_przez_ssh_bez_danych_w_argumentach(self) -> None:
        p = self.pliki()
        lokalne = p.polecenie("danaco-nexus", "lista")
        self.assertEqual(lokalne[:3], ["systemd-run", "--quiet", "--pipe"])
        self.assertIn("--description=danaco-diagnostic-pliki", lokalne)
        self.assertEqual(lokalne[-3:], ["pliki", "lista", "-"])
        zdalne = p.polecenie("danaco-web", "lista")
        self.assertEqual(zdalne[-2], "danaco-official@137.74.41.149")
        self.assertEqual(shlex.split(zdalne[-1]), ["sudo", "-n", "/usr/local/sbin/danaco-diagnostic", "pliki", "lista", "-"])
        with self.assertRaises(BladAkcji) as kontekst:
            p.polecenie("obcy", "lista")
        self.assertEqual(kontekst.exception.kod, "serwer-nieznany")

    def test_dlugie_operacje_na_tym_serwerze_dostaja_limit_zycia_jednostki(self) -> None:
        # Zabicie klienta systemd-run nie zatrzymuje jednostki, więc limit musi być w samej jednostce.
        p = self.pliki()
        for operacja in ("przenies", "kopiuj", "spakuj", "wlasciwosci-rozmiar", "wlasciwosci-suma"):
            with self.subTest(operacja=operacja):
                self.assertIn("--property=RuntimeMaxSec=1900", p.polecenie("danaco-nexus", operacja, 1900.4))
                self.assertNotIn("--property=RuntimeMaxSec", " ".join(p.polecenie("danaco-nexus", operacja)))
        for operacja in ("lista", "usun", "zapisz", "nazwa"):
            with self.subTest(operacja=operacja):
                self.assertNotIn("--property=RuntimeMaxSec", " ".join(p.polecenie("danaco-nexus", operacja, 120)))
        self.assertNotIn("RuntimeMaxSec", " ".join(p.polecenie("danaco-web", "kopiuj", 1900)))
        proces = mock.Mock(returncode=0)
        proces.communicate.return_value = (b"{}", b"")
        p._uruchom = mock.Mock(return_value=proces)
        p.json("danaco-nexus", "kopiuj", {"sciezka": "/a", "katalog": "/b"}, czas_s=1900)
        self.assertIn("--property=RuntimeMaxSec=1900", p._uruchom.call_args.args[0])

    def test_parametry_i_tresc_pliku_trafiaja_na_wejscie_a_nie_do_argumentow(self) -> None:
        for serwer in ("danaco-nexus", "danaco-web"):
            with self.subTest(serwer=serwer):
                p = self.pliki()
                proces = mock.Mock(returncode=0)
                proces.communicate.return_value = (b"{}", b"")
                p._uruchom = mock.Mock(return_value=proces)
                p.json(serwer, "zapisz", {"sciezka": "/etc/tajny-plik", "zmieniono_ns": "1"}, "haslo=SuperTajne123".encode())
                argv = p._uruchom.call_args.args[0]
                self.assertNotIn("SuperTajne123", " ".join(argv))
                self.assertNotIn("/etc/tajny-plik", " ".join(argv))
                naglowek = b"".join(c.args[0] for c in proces.stdin.write.call_args_list)
                self.assertEqual(json.loads(naglowek.decode()), {"sciezka": "/etc/tajny-plik", "zmieniono_ns": "1"})
                self.assertTrue(naglowek.endswith(b"\n"))
                self.assertEqual(proces.communicate.call_args.args[0], b"haslo=SuperTajne123")

    def test_token_pobrania_jednorazowy_z_adresem_i_czasem(self) -> None:
        p = self.pliki()
        token = p.token_pobrania("danaco-web", "/etc/hosts", "10.77.0.10")
        self.assertEqual(p.odbierz_pobranie(token, "10.77.0.10").sciezka, "/etc/hosts")
        with self.assertRaises(BladAkcji):
            p.odbierz_pobranie(token, "10.77.0.10")  # drugi raz ten sam token
        with self.assertRaises(BladAkcji):
            p.odbierz_pobranie(p.token_pobrania("danaco-web", "/etc/hosts", "10.77.0.10"), "10.0.0.9")
        token = p.token_pobrania("danaco-web", "/etc/hosts", "10.77.0.10")
        self.zegar.przesun(61)
        with self.assertRaises(BladAkcji) as kontekst:
            p.odbierz_pobranie(token, "10.77.0.10")
        self.assertEqual(kontekst.exception.kod, "token-niewazny")

    def test_starsza_wersja_programu_nie_zna_nowej_operacji(self) -> None:
        p = self.pliki()
        argparse = (b"usage: danaco-diagnostic pliki [-h] {lista,tekst} -\n"
                    b"danaco-diagnostic pliki: error: argument operacja: invalid choice: 'przenies' (choose from lista, tekst)\n")
        for serwer in ("danaco-nexus", "danaco-web"):
            proces = mock.Mock(returncode=2)
            proces.communicate.return_value = (b"", argparse)
            p._uruchom = mock.Mock(return_value=proces)
            with self.subTest(serwer=serwer), self.assertRaises(BladAkcji) as kontekst:
                p.json(serwer, "przenies", {"sciezka": "/x", "katalog": "/y"})
            self.assertEqual((kontekst.exception.kod, kontekst.exception.komunikat),
                             ("program-przestarzaly", f"Na serwerze {serwer} jest starsza wersja programu, która nie zna tej operacji."))
        proces = mock.Mock(returncode=2)
        proces.communicate.return_value = (b"", b"Traceback ... ValueError")
        p._uruchom = mock.Mock(return_value=proces)
        with self.assertRaises(BladAkcji) as kontekst:
            p.json("danaco-web", "lista", {"sciezka": "/x"})
        self.assertEqual(kontekst.exception.kod, "blad-wykonania")

    def test_odmowa_modulu_i_brak_polaczenia(self) -> None:
        p = self.pliki()
        for kod, bledy, oczekiwany in ((2, b'{"kod": "nie-ma", "komunikat": "Nie ma /x."}', "nie-ma"), (255, b"", "serwer-niedostepny"), (1, b"", "blad-wykonania")):
            proces = mock.Mock(returncode=kod)
            proces.communicate.return_value = (b"", bledy)
            p._uruchom = mock.Mock(return_value=proces)
            with self.subTest(kod=kod):
                with self.assertRaises(BladAkcji) as kontekst:
                    p.json("danaco-web", "lista", {"sciezka": "/x"})
                self.assertEqual(kontekst.exception.kod, oczekiwany)


class TestSzukaniaIPodgladu(PrzypadekZKatalogiem):
    def test_szukanie_po_fragmencie_nazwy(self) -> None:
        (self.katalog / "a" / "b").mkdir(parents=True)
        (self.katalog / "a" / "b" / "Caddyfile").write_text("x", encoding="utf-8")
        (self.katalog / "caddy-notatki.txt").write_text("x", encoding="utf-8")
        (self.katalog / "inny.txt").write_text("x", encoding="utf-8")
        wynik = e.szukaj(str(self.katalog), "CADDY")
        self.assertEqual(sorted(w["sciezka"] for w in wynik["wyniki"]), sorted([str(self.katalog / "a" / "b" / "Caddyfile"), str(self.katalog / "caddy-notatki.txt")]))
        self.assertFalse(wynik["przerwane"])
        with self.assertRaises(BladPliku):
            e.szukaj(str(self.katalog), "  ")

    def test_szukanie_zostaje_w_montowaniu_katalogu_startowego(self) -> None:
        """Katalog na innym montowaniu (inny dysk, montowanie wiązane jak alias `/danaco`, kopia Veeam) jest pomijany: aliasy nie dublują wyników."""
        (self.katalog / "lokalny").mkdir()
        (self.katalog / "lokalny" / "Caddyfile").write_text("x", encoding="utf-8")
        (self.katalog / "inne-montowanie").mkdir()
        (self.katalog / "inne-montowanie" / "Caddyfile").write_text("x", encoding="utf-8")
        oryginal = e._montowanie_katalogu

        def montowanie(sciezka: str):
            return "inne" if sciezka == str(self.katalog / "inne-montowanie") else oryginal(sciezka)

        with mock.patch.object(e, "_montowanie_katalogu", side_effect=montowanie):
            wynik = e.szukaj(str(self.katalog), "caddy")
        self.assertEqual([w["sciezka"] for w in wynik["wyniki"]], [str(self.katalog / "lokalny" / "Caddyfile")])

    def test_systemy_pseudoplikowe_pomijane_takze_pod_inna_sciezka(self) -> None:
        (self.katalog / "dane" / "proc").mkdir(parents=True)
        (self.katalog / "dane" / "proc" / "cpuinfo").write_text("x", encoding="utf-8")
        (self.katalog / "dane" / "zwykly").mkdir()
        (self.katalog / "dane" / "zwykly" / "cpuinfo").write_text("x", encoding="utf-8")
        os.symlink(self.katalog / "dane", self.katalog / "skrot")
        with mock.patch.object(e, "POMIJANE_PRZY_SZUKANIU", frozenset({str(self.katalog / "dane" / "proc")})):
            wynik = e.szukaj(str(self.katalog / "skrot"), "cpuinfo")
        self.assertEqual([w["sciezka"] for w in wynik["wyniki"]], [str(self.katalog / "skrot" / "zwykly" / "cpuinfo")])

    def test_podglad_tylko_obrazow_i_pdf(self) -> None:
        (self.katalog / "zdjecie.png").write_bytes(b"\x89PNG")
        (self.katalog / "strona.html").write_text("<script>", encoding="utf-8")
        wyjscie = io.BytesIO()
        e.pobierz(str(self.katalog / "zdjecie.png"), wyjscie, podglad=True)
        self.assertEqual(json.loads(wyjscie.getvalue().partition(b"\n")[0])["typ"], "image/png")
        with self.assertRaises(BladPliku) as kontekst:
            e.pobierz(str(self.katalog / "strona.html"), io.BytesIO(), podglad=True)
        self.assertEqual(kontekst.exception.kod, "podglad-niedostepny")


class TestPrzerwanegoWysylania(PrzypadekZKatalogiem):
    def test_zerwane_polaczenie_konczy_proces_zamiast_wisiec(self) -> None:
        import socket
        import threading
        u = ustawienia_probne(self.katalog)
        p = PlikiSerwerow(lambda: u, mock.Mock())
        # Proces czeka na całe wejście jak `pliki wyslij`; zrodlo zgłasza koniec czasu gniazda w połowie.
        p._uruchom = lambda polecenie, **opcje: subprocess.Popen([sys.executable, "-c", "import sys; sys.stdin.buffer.read(); print('{}')"], **opcje)

        class Gniazdo:
            def __init__(self) -> None:
                self.odczyty = 0

            def read(self, _ile: int) -> bytes:
                self.odczyty += 1
                if self.odczyty > 1:
                    raise socket.timeout("timed out")
                return b"x" * 10

        wynik: list[str] = []

        def wyslij() -> None:
            try:
                p.wyslij("danaco-nexus", "/tmp", "a.bin", 100, False, Gniazdo(), 5)
            except BladAkcji as blad:
                wynik.append(blad.kod)
        watek = threading.Thread(target=wyslij, daemon=True)
        watek.start()
        watek.join(10)
        self.assertFalse(watek.is_alive(), "wątek wysyłania zawisł")
        self.assertEqual(wynik, ["przerwane"])


class TestRegulKoszaZNakladki(PrzypadekZKatalogiem):
    NAKLADKA_NEXUS = """#!/bin/bash
KOSZ=/danaco-nexus/danaco-trash
WYJATKI=(
  /proc /sys        # pseudo
  /tmp
  # dane klientów znikają od razu
  /danaco-projects/klienci/uzytkownicy
)
  PELNA="$(realpath -s -- "$arg")"
  case "$PELNA" in
    /danaco-nexus/danaco-cache/accounts/*/tmp | /danaco-nexus/danaco-cache/accounts/*/tmp/*) POMIN=1 ;;
    */.danaco-kosz | */.danaco-kosz/*) POMIN=1 ;;
  esac
  for w in "${WYJATKI[@]}"; do
    case "$PELNA" in "$w"|"$w"/*) POMIN=1; break ;; esac
  done
"""
    NAKLADKA_ZAKRES = """#!/bin/bash
DYSK=/srv/dysk
ZAKRES=(
  "/danaco-projects|$DYSK/projects"
)
WYJATKI=()
  case "$WIDOK" in
    /danaco-users/*/tmp | /danaco-users/*/tmp/*) POMIN=1 ;;
  esac
"""

    def zasady(self, tresc: str) -> e.ZasadyKosza:
        plik = self.katalog / "rm"
        plik.write_text(tresc, encoding="utf-8")
        return e.ZasadyKosza.z_nakladki(plik)

    def test_wyjatki_i_wzorce_z_nakladki(self) -> None:
        z = self.zasady(self.NAKLADKA_NEXUS)
        self.assertTrue(z.rozpoznane and z.bez_symlinkow)
        self.assertIsNone(z.zakres)
        for sciezka, do_kosza in (("/etc/hosts", True), ("/tmp/a", False), ("/danaco-projects/klienci/uzytkownicy/x", False),
                                  ("/danaco-nexus/danaco-cache/accounts/danaco-official/tmp/a", False), ("/srv/x/.danaco-kosz/y", False), ("/proc", False)):
            with self.subTest(sciezka=sciezka):
                self.assertEqual(z.do_kosza(sciezka), do_kosza)

    def test_zakres_z_nakladki_i_zmienne(self) -> None:
        z = self.zasady(self.NAKLADKA_ZAKRES)
        self.assertEqual(z.zakres, ("/danaco-projects|/srv/dysk/projects",))
        self.assertTrue(z.do_kosza("/danaco-projects/a/b"))
        self.assertTrue(z.do_kosza("/srv/dysk/projects/a/b"))
        self.assertFalse(z.do_kosza("/etc/hosts"))

    def test_nieczytelna_nakladka_niczego_nie_uznaje_za_kosz(self) -> None:
        for zasady in (e.ZasadyKosza.z_nakladki(self.katalog / "brak"), self.zasady("#!/bin/sh\nexec /usr/bin/rm \"$@\"\n"), e.ZasadyKosza.z_nakladki(None)):
            self.assertFalse(zasady.do_kosza("/danaco-projects/a"))

    def test_krytycznosc_dziala_przez_dowiazanie(self) -> None:
        lib = Path("/lib")
        if not lib.is_symlink() or not (lib / "x86_64-linux-gnu").exists():
            self.skipTest("brak dowiązania /lib → /usr/lib")
        self.assertTrue(e.sciezka_krytyczna("/lib/x86_64-linux-gnu"))


class TestTresciZapisuPozaArgumentami(PrzypadekZKatalogiem):
    """Argumenty procesu widać w `ps`, w dzienniku `sudo` (SSH) i w opisie jednostki `systemd-run`, więc treść pliku musi iść stdin."""

    def uruchom_zapis(self, serwer: str, sasiad_ssh: bool = False) -> tuple[list[str], bytes]:
        u = ustawienia_probne(self.katalog)
        if sasiad_ssh:
            u = dataclasses.replace(u, sasiedzi=(Sasiad("danaco-server", ("10.77.0.3",), ssh="10.77.0.3"),))
        p = PlikiSerwerow(lambda: u, mock.Mock())
        zarejestrowane: dict[str, Any] = {}

        class Wejscie:
            def write(self, dane: bytes) -> None:
                zarejestrowane["parametry"] = dane

        class Proces:
            returncode = 0
            stdin = Wejscie()

            def communicate(self, wejscie: bytes | None = None, timeout: float | None = None) -> tuple[bytes, bytes]:
                zarejestrowane["stdin"] = wejscie
                return b'{"sciezka": "/etc/x", "zmieniono_ns": "1-2-3-4", "rozmiar": 6}', b""

        def uruchom(polecenie: list[str], **opcje: Any) -> Proces:
            zarejestrowane["polecenie"] = polecenie
            zarejestrowane["stdin_opcja"] = opcje.get("stdin")
            return Proces()

        p._uruchom = uruchom
        p.json(serwer, "zapisz", {"sciezka": "/etc/x", "zmieniono_ns": "1-2-3-4"}, "TAJNA-TRESC".encode())
        self.assertEqual(zarejestrowane["stdin_opcja"], subprocess.PIPE)
        self.assertEqual(json.loads(zarejestrowane["parametry"])["sciezka"], "/etc/x")
        return zarejestrowane["polecenie"], zarejestrowane["stdin"]

    def test_tresc_zapisu_idzie_przez_stdin_lokalnie(self) -> None:
        polecenie, stdin = self.uruchom_zapis(ustawienia_probne(self.katalog).serwer)
        self.assertEqual(stdin, b"TAJNA-TRESC")
        self.assertNotIn("TAJNA-TRESC", " ".join(polecenie))
        self.assertNotIn("/etc/x", " ".join(polecenie))

    def test_tresc_zapisu_idzie_przez_stdin_przez_ssh(self) -> None:
        polecenie, stdin = self.uruchom_zapis("danaco-server", sasiad_ssh=True)
        self.assertEqual(stdin, b"TAJNA-TRESC")
        self.assertNotIn("TAJNA-TRESC", " ".join(polecenie))
        self.assertNotIn("/etc/x", " ".join(polecenie))
        self.assertIn("sudo -n", " ".join(polecenie))
