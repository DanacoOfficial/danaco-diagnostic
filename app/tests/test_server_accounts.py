# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import struct
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from danaco_diagnostic import server_accounts as ks
from danaco_diagnostic.actions import Akcje
from danaco_diagnostic.context import Kontekst
from danaco_diagnostic.authentication import BladAkcji, Uwierzytelnianie

from .base import ustawienia_probne
from .management_helpers import PodstawaZarzadzania

PASSWD = """root:x:0:0:root:/root:/bin/bash
nobody:x:65534:65534:nobody:/nonexistent:/usr/sbin/nologin
danaco-official:x:1001:1001::/home/danaco-official:/bin/bash
jan:x:1005:1005::/home/jan:/bin/bash
ola:x:1006:1006::/home/ola:/usr/sbin/nologin
danaco-usluga:x:1010:1010::/nonexistent:/usr/sbin/nologin
lacznik:x:1011:1011::/home/lacznik:/bin/bash
daemon:x:1:1:daemon:/usr/sbin:/usr/sbin/nologin
"""
GROUP = """root:x:0:
users:x:100:
sudo:x:27:danaco-official
docker:x:116:danaco-official,jan
kvm:x:36:
danaco-official:x:1001:
jan:x:1005:
ola:x:1006:
danaco-usluga:x:1010:
lacznik:x:1011:
druzyna:x:1100:
ekran:x:1300:
operatorzy:x:1400:
nieuzywana:x:1450:
szefowie:x:1600:
wielowierszowa:x:1700:
komentarz:x:1800:
"""
SUDOERS = """Defaults env_reset
User_Alias OPERATORZY = %operatorzy, ola
User_Alias NIEUZYWANY = %nieuzywana
# %komentarz ALL=(ALL) ALL
root ALL=(ALL:ALL) ALL
%danaco-official ALL=(ALL) ALL
%sudo ALL=(ALL:ALL) ALL
OPERATORZY ALL=(ALL) NOPASSWD: ALL
jan ALL=(%druzyna) /bin/ls
@includedir /etc/sudoers.d
"""
SUDOERS_DODATKOWE = """%#1600 ALL=(ALL) ALL
%wielowierszowa \\
    ALL=(ALL) ALL
"""
SHADOW = """root:*:20000:0:99999:7:::
danaco-official:$6$abc:20000:0:99999:7:::
jan:$6$abc:20000:0:99999:7:::
ola:!:20000:0:99999:7::0:
danaco-usluga:!:20000:0:99999:7:::
lacznik:!:20000:0:99999:7:::
"""
SHELLS = "# powłoki\n/bin/sh\n/bin/bash\n/usr/sbin/nologin\n"


def zapisz(korzen: Path, sciezka: str, tresc: str | bytes) -> None:
    plik = korzen / sciezka
    plik.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(tresc, bytes):
        plik.write_bytes(tresc)
    else:
        plik.write_text(tresc, encoding="utf-8")


def wpis_lastlog(czas: int, linia: str, host: str) -> bytes:
    return struct.pack("<i32s256s", czas, linia.encode(), host.encode())


class PodstawaKont(PodstawaZarzadzania):
    def setUp(self) -> None:
        super().setUp()
        self.u = ustawienia_probne(
            self.katalog, haslo_modul=str(self.modul), sasiedzi=[{"serwer": "danaco-server", "adresy": ["http://10.77.0.1:8960"], "ssh": "danaco-server", "ssh_konto": "lacznik"}],
        )
        self.akcje = Akcje(self.u, self.uw, self.sasiedzi, wykonawca=self.wykonawca, korzen=self.korzen)
        for plik, tresc in (("etc/passwd", PASSWD), ("etc/group", GROUP), ("etc/shadow", SHADOW), ("etc/shells", SHELLS), ("etc/sudoers", SUDOERS), ("etc/sudoers.d/dodatkowe", SUDOERS_DODATKOWE)):
            zapisz(self.korzen, plik, tresc)
        lastlog = bytearray(ks.ROZMIAR_WPISU_LASTLOG * 1010)
        lastlog[1005 * ks.ROZMIAR_WPISU_LASTLOG:1006 * ks.ROZMIAR_WPISU_LASTLOG] = wpis_lastlog(1_789_000_000, "pts/0", "10.0.0.5")
        zapisz(self.korzen, "var/log/lastlog", bytes(lastlog))
        zapisz(self.korzen, "home/jan/.ssh/authorized_keys", "# komentarz\nssh-ed25519 AAAA jan@laptop\n\nssh-ed25519 BBBB jan@telefon\n")
        self.kod_polecenia = 0
        self.zmienia_stan = True

    def odczyt(self) -> dict[str, Any]:
        return ks.odczytaj(Kontekst(self.u, korzen=self.korzen))

    def symuluj(self, argv: list[str]) -> tuple[int, str] | None:
        if argv[0] not in ("useradd", "chage", "gpasswd"):
            return None
        if self.kod_polecenia:
            return self.kod_polecenia, "useradd: nie można zapisać\n"
        if not self.zmienia_stan:
            return 0, ""
        if argv[0] == "useradd":
            nazwa = argv[-1]
            dom = argv[argv.index("--home-dir") + 1]
            zapisz(self.korzen, "etc/passwd", (self.korzen / "etc/passwd").read_text(encoding="utf-8") + f"{nazwa}:x:1200:1200::{dom}:{argv[argv.index('--shell') + 1]}\n")
            zapisz(self.korzen, "etc/shadow", (self.korzen / "etc/shadow").read_text(encoding="utf-8") + f"{nazwa}:!:20000:0:99999:7:::\n")
        elif argv[0] == "chage":
            nazwa, data = argv[-1], argv[argv.index("--expiredate") + 1]
            wiersze = [w.split(":") for w in (self.korzen / "etc/shadow").read_text(encoding="utf-8").splitlines()]
            for w in wiersze:
                if w[0] == nazwa:
                    w[7] = "" if data == "-1" else data
            zapisz(self.korzen, "etc/shadow", "\n".join(":".join(w) for w in wiersze) + "\n")
        else:
            opcja, konto, grupa = argv[1], argv[2], argv[3]
            wiersze = [w.split(":") for w in (self.korzen / "etc/group").read_text(encoding="utf-8").splitlines()]
            for w in wiersze:
                if w[0] == grupa:
                    czlonkowie = [c for c in w[3].split(",") if c]
                    w[3] = ",".join([*czlonkowie, konto] if opcja == "--add" else [c for c in czlonkowie if c != konto])
            zapisz(self.korzen, "etc/group", "\n".join(":".join(w) for w in wiersze) + "\n")
        return 0, ""


class TestOdczytuKont(PodstawaKont):
    def test_lista_zawiera_roota_i_konta_od_uid_1000_bez_nobody_i_systemowych(self) -> None:
        nazwy = [c["nazwa"] for c in self.odczyt()["konta"]]
        self.assertEqual(nazwy, ["root", "danaco-official", "jan", "ola", "danaco-usluga", "lacznik"])

    def test_konto_zwykle_ma_grupy_logowanie_i_klucze(self) -> None:
        jan = next(c for c in self.odczyt()["konta"] if c["nazwa"] == "jan")
        self.assertEqual((jan["uid"], jan["grupa_glowna"], jan["grupy"], jan["powloka"], jan["powloka_logowania"]), (1005, "jan", ["docker"], "/bin/bash", True))
        self.assertEqual((jan["klucze"], jan["haslo"], jan["zablokowane"], jan["krytyczne"]), (2, "ustawione", False, None))
        self.assertEqual((jan["ostatnie_logowanie"], jan["ostatnie_logowanie_zrodlo"]), ("2026-09-10T00:26:40Z", "10.0.0.5"))

    def test_konto_bez_logowania_i_bez_pliku_kluczy(self) -> None:
        ola = next(c for c in self.odczyt()["konta"] if c["nazwa"] == "ola")
        self.assertEqual((ola["powloka_logowania"], ola["zablokowane"], ola["haslo"], ola["klucze"], ola["ostatnie_logowanie"]), (False, True, "brak", 0, None))

    def test_krytyczne_konta_maja_opis_skutku(self) -> None:
        konta = {c["nazwa"]: c["krytyczne"] for c in self.odczyt()["konta"]}
        self.assertIn("właściciela", konta["root"])
        self.assertIn("właściciela", konta["danaco-official"])
        self.assertIn("usługi Danaco", konta["danaco-usluga"])
        self.assertIn("serwery łączą się", konta["lacznik"])
        self.assertIsNone(konta["ola"])

    def test_konta_z_obszaru_dostep_maja_znacznik_kluczy(self) -> None:
        konta = {c["nazwa"]: c["klucze_w_obszarze_dostep"] for c in self.odczyt()["konta"]}
        self.assertEqual((konta["root"], konta["danaco-official"], konta["jan"]), (True, True, False))

    def test_grupy_wrazliwe_i_powloki(self) -> None:
        dane = self.odczyt()
        grupy = {g["nazwa"]: g for g in dane["grupy"]}
        self.assertTrue(grupy["sudo"]["wrazliwa"])
        self.assertTrue(grupy["docker"]["wrazliwa"])
        self.assertFalse(grupy["druzyna"]["wrazliwa"])
        self.assertEqual(dane["powloki"], ["/bin/bash", "/bin/sh", "/usr/sbin/nologin"])

    def test_lista_grup_nie_zawiera_nieznanych_grup_systemowych(self) -> None:
        zapisz(self.korzen, "etc/group", GROUP + "tty:x:5:\n")
        nazwy = [g["nazwa"] for g in self.odczyt()["grupy"]]
        self.assertNotIn("tty", nazwy)
        self.assertNotIn("users", nazwy)
        self.assertIn("kvm", nazwy)

    def test_brak_plikow_systemu_daje_pusta_liste(self) -> None:
        pusty = self.katalog / "pusty"
        pusty.mkdir()
        dane = ks.odczytaj(Kontekst(self.u, korzen=pusty))
        self.assertEqual((dane["konta"], dane["grupy"], dane["powloki"]), ([], [], []))


class TestWalidacjiKont(PodstawaKont):
    def test_poprawne_cele(self) -> None:
        self.assertEqual(ks.waliduj_cel(ks.UTWORZ, {"konto": "nowy_1", "powloka": "/bin/bash"}), {"konto": "nowy_1", "powloka": "/bin/bash"})
        self.assertEqual(ks.waliduj_cel(ks.ZABLOKUJ, {"konto": "jan"}), {"konto": "jan"})
        self.assertEqual(ks.waliduj_cel(ks.DODAJ_DO_GRUPY, {"konto": "jan", "grupa": "druzyna"}), {"konto": "jan", "grupa": "druzyna"})

    def test_zle_cele(self) -> None:
        for akcja, cel in (
            (ks.UTWORZ, {"konto": "Jan", "powloka": "/bin/bash"}), (ks.UTWORZ, {"konto": "-jan", "powloka": "/bin/bash"}), (ks.UTWORZ, {"konto": "j" * 32, "powloka": "/bin/bash"}),
            (ks.UTWORZ, {"konto": "jan"}), (ks.UTWORZ, {"konto": "jan", "powloka": "bash"}), (ks.UTWORZ, {"konto": "jan", "powloka": "/bin/bash; id"}),
            (ks.ZABLOKUJ, {"konto": "jan;id"}), (ks.ZABLOKUJ, {"konto": "jan", "x": 1}), (ks.ZABLOKUJ, None), (ks.ODBLOKUJ, {"konto": 5}),
            (ks.DODAJ_DO_GRUPY, {"konto": "jan", "grupa": "Zła grupa"}), (ks.USUN_Z_GRUPY, {"konto": "jan"}),
        ):
            with self.subTest(akcja=akcja, cel=cel):
                self.assertEqual(self.kod_bledu(ks.waliduj_cel, akcja, cel), "zle-zadanie")


class TestZakladaniaKonta(PodstawaKont):
    CEL = {"konto": "nowy", "powloka": "/bin/bash"}

    def test_opis_w_oknie_potwierdzenia(self) -> None:
        opis = self.przygotuj(ks.UTWORZ, self.CEL)
        self.assertEqual(opis["opis"], "Założyć konto nowy na serwerze danaco-nexus?")
        self.assertEqual((opis["ryzyko"], opis["odwracalne"]), ("niskie", "czesciowo"))
        self.assertNotIn("potwierdzenie_dodatkowe", opis)
        self.assertIn("bez hasła i bez kluczy SSH", opis["ostrzezenia"][0])

    def test_zalozenie_konta_poza_sandbox(self) -> None:
        wynik = self.wykonaj(self.przygotuj(ks.UTWORZ, self.CEL)["token"])
        self.assertIn("Konto nowy zostało założone", wynik["komunikat"])
        self.assertIn(["useradd", "--create-home", "--home-dir", "/home/nowy", "--user-group", "--shell", "/bin/bash", "nowy"], self.wewnetrzne())
        self.assertIn("nowy", [c["nazwa"] for c in self.odczyt()["konta"]])

    def test_odmowy(self) -> None:
        for konto, powloka in (("jan", "/bin/bash"), ("docker", "/bin/bash"), ("danaco-x", "/bin/bash"), ("nexus-x", "/bin/bash"), ("nowy", "/usr/bin/zsh")):
            with self.subTest(konto=konto):
                self.assertEqual(self.kod_bledu(self.przygotuj, ks.UTWORZ, {"konto": konto, "powloka": powloka}), "cel-niedozwolony")

    def test_blad_polecenia_wraca_z_przyczyna_systemu(self) -> None:
        token = self.przygotuj(ks.UTWORZ, self.CEL)["token"]
        self.kod_polecenia = 1
        with self.assertRaises(BladAkcji) as kontekst:
            self.wykonaj(token)
        self.assertEqual(kontekst.exception.kod, "blad-wykonania")
        self.assertIn("nie można zapisać", kontekst.exception.komunikat)

    def test_istniejacy_katalog_domowy_blokuje_zalozenie_konta(self) -> None:
        (self.korzen / "home/sessions").mkdir(parents=True)
        (self.korzen / "home/plik").write_text("x", encoding="utf-8")
        (self.korzen / "home/dowiazanie").symlink_to("/nie/ma")
        for nazwa in ("sessions", "plik", "dowiazanie"):
            with self.subTest(nazwa=nazwa), self.assertRaises(BladAkcji) as kontekst:
                self.przygotuj(ks.UTWORZ, {"konto": nazwa, "powloka": "/bin/bash"})
            self.assertEqual(kontekst.exception.kod, "cel-niedozwolony")
            self.assertIn("/home", kontekst.exception.komunikat)
        self.assertEqual(self.przygotuj(ks.UTWORZ, self.CEL)["opis"], "Założyć konto nowy na serwerze danaco-nexus?")

    def test_katalog_domow_z_ustawien_useradd(self) -> None:
        zapisz(self.korzen, "etc/default/useradd", "# ustawienia\nGROUP=100\nHOME=/dane/domy\nSHELL=/bin/sh\n")
        (self.korzen / "dane/domy/sessions").mkdir(parents=True)
        self.assertEqual(self.kod_bledu(self.przygotuj, ks.UTWORZ, {"konto": "sessions", "powloka": "/bin/bash"}), "cel-niedozwolony")
        self.wykonaj(self.przygotuj(ks.UTWORZ, self.CEL)["token"])
        self.assertIn(["useradd", "--create-home", "--home-dir", "/dane/domy/nowy", "--user-group", "--shell", "/bin/bash", "nowy"], self.wewnetrzne())

    def test_istniejacy_katalog_domowy_pojawiajacy_sie_miedzy_przygotowaniem_a_wykonaniem(self) -> None:
        token = self.przygotuj(ks.UTWORZ, self.CEL)["token"]
        (self.korzen / "home/nowy").mkdir(parents=True)
        self.assertEqual(self.kod_bledu(self.wykonaj, token), "cel-niedozwolony")
        self.assertNotIn("useradd", [a[0] for a in self.wewnetrzne()])

    def test_polecenie_bez_skutku_jest_bledem(self) -> None:
        token = self.przygotuj(ks.UTWORZ, self.CEL)["token"]
        self.zmienia_stan = False
        self.assertEqual(self.kod_bledu(self.wykonaj, token), "cel-zmienil-sie")

    def test_wpis_w_dzienniku_akcji(self) -> None:
        self.wykonaj(self.przygotuj(ks.UTWORZ, self.CEL)["token"])
        wpisy = self.dziennik.ostatnie_akcje(10)
        self.assertTrue(any(w["akcja"] == ks.UTWORZ and w["zdarzenie"] == "wykonanie" and w["wynik"] == "ok" for w in wpisy))


class TestBlokowaniaKont(PodstawaKont):
    def test_blokada_i_odblokowanie(self) -> None:
        opis = self.przygotuj(ks.ZABLOKUJ, {"konto": "jan"})
        self.assertEqual((opis["ryzyko"], opis["odwracalne"]), ("srednie", "tak"))
        self.assertIn("nie zaloguje się ani hasłem, ani kluczem SSH", opis["ostrzezenia"][0])
        self.wykonaj(opis["token"])
        self.assertIn(["chage", "--expiredate", "0", "jan"], self.wewnetrzne())
        self.assertTrue(next(c for c in self.odczyt()["konta"] if c["nazwa"] == "jan")["zablokowane"])
        wynik = self.wykonaj(self.przygotuj(ks.ODBLOKUJ, {"konto": "jan"})["token"])
        self.assertEqual(wynik["komunikat"], "Konto jan zostało odblokowane.")
        self.assertIn(["chage", "--expiredate", "-1", "jan"], self.wewnetrzne())
        self.assertFalse(next(c for c in self.odczyt()["konta"] if c["nazwa"] == "jan")["zablokowane"])

    def test_stan_juz_taki_jest(self) -> None:
        self.assertEqual(self.kod_bledu(self.przygotuj, ks.ODBLOKUJ, {"konto": "jan"}), "cel-niedozwolony")
        self.assertEqual(self.kod_bledu(self.przygotuj, ks.ZABLOKUJ, {"konto": "ola"}), "cel-niedozwolony")

    def test_konta_krytyczne_mozna_zablokowac_po_oknie_z_opisem_skutku(self) -> None:
        for konto, fragment in (("root", "właściciela serwera"), ("danaco-official", "właściciela serwera"), ("danaco-usluga", "usługi Danaco"), ("lacznik", "łączność między serwerami")):
            with self.subTest(konto=konto):
                opis = self.przygotuj(ks.ZABLOKUJ, {"konto": konto})
                self.assertEqual(opis["ryzyko"], "wysokie")
                self.assertIn(fragment, opis["krytyczne"])
                self.assertTrue(opis["ostrzezenia"][0].startswith("Obiekt krytyczny dla serwera. "))
                self.assertNotIn("potwierdzenie_dodatkowe", opis)

    def test_zwykle_konto_nie_ma_pola_krytycznego_przy_blokadzie(self) -> None:
        self.assertIsNone(self.przygotuj(ks.ZABLOKUJ, {"konto": "jan"})["krytyczne"])

    def test_nieistniejace_konto(self) -> None:
        self.assertEqual(self.kod_bledu(self.przygotuj, ks.ZABLOKUJ, {"konto": "nikt"}), "cel-zmienil-sie")

    def test_konto_z_uid_zero_o_innej_nazwie_jest_krytyczne_a_nie_zablokowane(self) -> None:
        zapisz(self.korzen, "etc/passwd", PASSWD + "toor:x:0:0::/root:/bin/bash\n")
        zapisz(self.korzen, "etc/shadow", SHADOW + "toor:$6$abc:20000:0:99999:7:::\n")
        konta = {c["nazwa"]: c for c in self.odczyt()["konta"]}
        self.assertIn("identyfikatorem 0", konta["toor"]["krytyczne"])
        for akcja, cel in ((ks.ZABLOKUJ, {"konto": "toor"}), (ks.DODAJ_DO_GRUPY, {"konto": "toor", "grupa": "druzyna"})):
            with self.subTest(akcja=akcja):
                opis = self.przygotuj(akcja, cel)
                self.assertEqual(opis["ryzyko"], "wysokie")
                self.assertIn("identyfikatorem 0", opis["krytyczne"])

    def test_stan_zmienil_sie_miedzy_przygotowaniem_a_wykonaniem(self) -> None:
        token = self.przygotuj(ks.ZABLOKUJ, {"konto": "jan"})["token"]
        self.zmienia_stan = False
        self.assertEqual(self.kod_bledu(self.wykonaj, token), "blad-wykonania")


class TestGrupKont(PodstawaKont):
    def test_dodanie_do_zwyklej_grupy(self) -> None:
        opis = self.przygotuj(ks.DODAJ_DO_GRUPY, {"konto": "jan", "grupa": "druzyna"})
        self.assertEqual(opis["ryzyko"], "niskie")
        self.assertNotIn("potwierdzenie_dodatkowe", opis)
        wynik = self.wykonaj(opis["token"])
        self.assertEqual(wynik["komunikat"], "Konto jan zostało dodane do grupy druzyna.")
        self.assertIn(["gpasswd", "--add", "jan", "druzyna"], self.wewnetrzne())
        self.assertIn("druzyna", next(c for c in self.odczyt()["konta"] if c["nazwa"] == "jan")["grupy"])

    def test_grupa_wrazliwa_ma_wysokie_ryzyko_i_nie_wymaga_wpisywania(self) -> None:
        opis = self.przygotuj(ks.DODAJ_DO_GRUPY, {"konto": "ola", "grupa": "docker"})
        self.assertEqual(opis["ryzyko"], "wysokie")
        self.assertNotIn("potwierdzenie_dodatkowe", opis)
        self.assertIn("szerokich uprawnieniach", " ".join(opis["ostrzezenia"]))
        wynik = self.wykonaj(opis["token"])
        self.assertEqual(wynik["komunikat"], "Konto ola zostało dodane do grupy docker.")

    def test_grupy_z_sudoers_maja_opis_skutku_zamiast_blokady(self) -> None:
        for grupa in ("sudo", "danaco-official", "operatorzy", "szefowie", "wielowierszowa"):
            with self.subTest(grupa=grupa, akcja=ks.DODAJ_DO_GRUPY):
                opis = self.przygotuj(ks.DODAJ_DO_GRUPY, {"konto": "ola", "grupa": grupa})
                self.assertEqual(opis["ryzyko"], "wysokie")
                self.assertIn("uprawnienia administratora", opis["krytyczne"])
        opis = self.przygotuj(ks.USUN_Z_GRUPY, {"konto": "danaco-official", "grupa": "sudo"})
        self.assertEqual(opis["ryzyko"], "wysokie")
        self.assertIn("uprawnienia administratora", opis["krytyczne"])

    def test_grupa_z_sudoers_zmienia_czlonkostwo(self) -> None:
        self.wykonaj(self.przygotuj(ks.DODAJ_DO_GRUPY, {"konto": "jan", "grupa": "sudo"}, )["token"])
        self.assertIn(["gpasswd", "--add", "jan", "sudo"], self.wewnetrzne())

    def test_ocena_grup_liczona_z_sudoers_a_nie_z_listy_nazw(self) -> None:
        grupy = {g["nazwa"]: g for g in self.odczyt()["grupy"]}
        for nazwa in ("sudo", "danaco-official", "operatorzy", "szefowie", "wielowierszowa"):
            self.assertEqual((grupy[nazwa]["wrazliwa"], bool(grupy[nazwa]["uwaga"])), (True, True), nazwa)
        for nazwa in ("druzyna", "nieuzywana", "komentarz"):
            self.assertEqual((grupy[nazwa]["wrazliwa"], grupy[nazwa]["uwaga"]), (False, None), nazwa)

    def test_pozostale_grupy_wrazliwe_maja_wysokie_ryzyko_bez_wpisywania(self) -> None:
        for grupa in ("ekran", "kvm", "users", "lacznik", "docker"):
            with self.subTest(grupa=grupa):
                opis = self.przygotuj(ks.DODAJ_DO_GRUPY, {"konto": "ola", "grupa": grupa})
                self.assertEqual(opis["ryzyko"], "wysokie")
                self.assertNotIn("potwierdzenie_dodatkowe", opis)

    def test_sudoers_dolaczony_dyrektywa_include_i_pliki_nieczytelne(self) -> None:
        zapisz(self.korzen, "etc/sudoers", SUDOERS.replace("@includedir /etc/sudoers.d", "#include /etc/dodatek"))
        zapisz(self.korzen, "etc/dodatek", "%druzyna ALL=(ALL) ALL\n")
        zapisz(self.korzen, "etc/sudoers.d/dodatkowe", "")
        grupy = {g["nazwa"]: g for g in self.odczyt()["grupy"]}
        self.assertTrue(grupy["druzyna"]["uwaga"])
        self.assertFalse(grupy["szefowie"]["uwaga"])

    def test_brak_sudoers_nie_oznacza_grup_uwaga(self) -> None:
        (self.korzen / "etc/sudoers").unlink()
        grupy = {g["nazwa"]: g for g in self.odczyt()["grupy"]}
        self.assertFalse(grupy["sudo"]["uwaga"])
        self.assertTrue(grupy["sudo"]["wrazliwa"])

    def test_usuniecie_z_grupy(self) -> None:
        opis = self.przygotuj(ks.USUN_Z_GRUPY, {"konto": "jan", "grupa": "docker"})
        self.assertEqual(opis["ryzyko"], "srednie")
        self.wykonaj(opis["token"])
        self.assertIn(["gpasswd", "--delete", "jan", "docker"], self.wewnetrzne())
        self.assertEqual(next(c for c in self.odczyt()["konta"] if c["nazwa"] == "jan")["grupy"], [])

    def test_odmowy(self) -> None:
        for akcja, konto, grupa in (
            (ks.DODAJ_DO_GRUPY, "jan", "docker"), (ks.DODAJ_DO_GRUPY, "jan", "jan"), (ks.DODAJ_DO_GRUPY, "jan", "nie-ma-takiej"),
            (ks.USUN_Z_GRUPY, "jan", "druzyna"),
        ):
            with self.subTest(akcja=akcja, konto=konto, grupa=grupa):
                self.assertEqual(self.kod_bledu(self.przygotuj, akcja, {"konto": konto, "grupa": grupa}), "cel-niedozwolony")


class TestKontaNaDrugimSerwerze(PodstawaKont):
    def test_akcja_idzie_do_drugiego_serwera_i_jest_zapisana_w_dzienniku(self) -> None:
        opis = {
            "ok": True, "opis": "Zablokować konto jan na serwerze danaco-server?", "skutek": "", "ostrzezenia": ["x"], "ryzyko": "srednie", "ryzyko_opis": "Średnie ryzyko — x",
            "odwracalne": "tak", "cofniecie": "Odblokuj.", "szczegoly": [],
        }
        self.sasiedzi.odpowiedzi = [opis, {"ok": True, "komunikat": "Konto jan zostało zablokowane.", "szczegoly": {}}]
        token = self.przygotuj(ks.ZABLOKUJ, {"konto": "jan"}, serwer="danaco-server")["token"]
        self.assertEqual(self.sasiedzi.wyslane[0][1], {"akcja": ks.ZABLOKUJ, "cel": {"konto": "jan"}, "tryb": "przygotuj", "zrodlo_wlasciciela": "10.0.0.1"})
        self.assertEqual(self.wykonaj(token)["komunikat"], "Konto jan zostało zablokowane.")
        self.assertTrue(any(w["akcja"] == ks.ZABLOKUJ and w["serwer"] == "danaco-server" and w["wynik"] == "ok" for w in self.dziennik.ostatnie_akcje(10)))

    def test_odbiorca_podpisanego_polecenia_waliduje_cel_u_siebie(self) -> None:
        ustawienia = ustawienia_probne(self.katalog, serwer="danaco-server", serwer_akcji="danaco-nexus", katalog_stanu=str(self.katalog / "stan-odbiorcy"))
        odbiorca = Akcje(ustawienia, Uwierzytelnianie(ustawienia, self.zegar, self.zegar_unix), self.sasiedzi, wykonawca=self.wykonawca, korzen=self.korzen)
        for cel, kod in (({"konto": "jan; id"}, "zle-zadanie"), ({"konto": "jan", "x": 1}, "zle-zadanie")):
            with self.subTest(cel=cel):
                tresc, podpis = self.uw.podpisz({"akcja": ks.ZABLOKUJ, "cel": cel, "tryb": "przygotuj"})
                self.assertEqual(self.kod_bledu(odbiorca.wykonaj_podpisane, tresc, podpis, "10.77.0.2"), kod)


class TestKontNieusuwalnych(PodstawaKont):
    def test_konta_projektow_i_programow_z_wykazu_kont_sa_krytyczne_przy_usuwaniu(self) -> None:
        for nazwa in ("danaco-pilot-agent", "danaco-hub", "danaco-console-agent", "danaco-e-kancelaria", "danaco-mail-gateway", "danaco-programs", "danaco-code-cli-proxy"):
            with self.subTest(konto=nazwa):
                konto = SimpleNamespace(nazwa=nazwa, uid_liczba=1010)
                self.assertIn("jest kontem właściciela albo usługi Danaco", ks.skutek_usuniecia_konta(self.u,konto))

    def test_zwykle_konto_uzytkownika_nie_jest_nieusuwalne(self) -> None:
        self.assertIsNone(ks.skutek_usuniecia_konta(self.u,SimpleNamespace(nazwa="jan", uid_liczba=1005)))


if __name__ == "__main__":
    unittest.main()
