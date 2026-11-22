# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import base64
import shutil
import subprocess
import unittest
from pathlib import Path
from typing import Any

from danaco_diagnostic import ssh_keys
from danaco_diagnostic.access import BladDostepu, Dostep
from danaco_diagnostic.context import polecenie_systemowe_z_bledami

from .test_actions import PodstawaAkcji
from .test_access import ADRESY_Z, PodstawaDostepu, ZasobyDostepu, odcisk, wiersz_klucza


class ZSshKeygen:
    """Mock `ssh-keygen -l -f`: odcisk liczony z treści klucza w pliku, jak robi to program."""

    odrzuc_ssh_keygen = False
    inny_odcisk = False

    def wykonawca_dostepu(self, argv: list[str], czas_s: float) -> tuple[int, str]:
        if argv[:3] == ["ssh-keygen", "-l", "-f"]:
            self.polecenia_dostepu.append(argv)  # type: ignore[attr-defined]
            wiersz = Path(argv[3]).read_text(encoding="utf-8").strip()
            if self.odrzuc_ssh_keygen:
                return 255, f"{argv[3]} is not a public key file.\n"
            tokeny = wiersz.split()
            sciezka_odcisku = ssh_keys.odcisk_klucza(tokeny[1]) if len(tokeny) > 1 else None
            if sciezka_odcisku is None:
                return 255, f"{argv[3]} is not a public key file.\n"
            if self.inny_odcisk:
                sciezka_odcisku = "SHA256:" + "A" * 43
            return 0, f"256 {sciezka_odcisku} (ED25519)\n"
        return super().wykonawca_dostepu(argv, czas_s)  # type: ignore[misc]


class TestDodawaniaKlucza(ZSshKeygen, PodstawaDostepu):
    def test_klucz_trafia_na_koniec_pliku_z_zachowaniem_prawa_i_poprzednich_wierszy(self) -> None:
        przed = self.linie("danaco-official")
        komunikat = self.dostep.dodaj_klucz("danaco-official", wiersz_klucza(9, "nowy-laptop", ADRESY_Z))
        self.assertEqual(komunikat, "Dodano klucz nowy-laptop do konta danaco-official.")
        self.assertEqual(self.linie("danaco-official"), [*przed, wiersz_klucza(9, "nowy-laptop", ADRESY_Z)])
        self.assertEqual(oct(self.konta["danaco-official"].plik_kluczy.stat().st_mode & 0o777), "0o600")

    def test_klucz_widoczny_w_sprawdzeniu_jako_obcy_gdy_jest_wzorzec(self) -> None:
        self.dostep.zapamietaj()
        self.dostep.dodaj_klucz("danaco-official", wiersz_klucza(9, "nowy"))
        klucze = next(k for k in self.dostep.sprawdz()["klucze"]["konta"] if k["konto"] == "danaco-official")["klucze"]
        self.assertEqual({k["etykieta"]: k["stan"] for k in klucze}["nowy"], "obcy")

    def test_plik_bez_konca_wiersza_i_brak_pliku(self) -> None:
        self.konta["danaco-official"].plik_kluczy.write_bytes(wiersz_klucza(3, "laptop").encode())
        self.dostep.dodaj_klucz("danaco-official", wiersz_klucza(9, "nowy"))
        self.assertEqual(self.linie("danaco-official"), [wiersz_klucza(3, "laptop"), wiersz_klucza(9, "nowy")])
        self.konta["danaco-official"].plik_kluczy.unlink()
        self.dostep.dodaj_klucz("danaco-official", wiersz_klucza(8, "pierwszy"))
        self.assertEqual(self.linie("danaco-official"), [wiersz_klucza(8, "pierwszy")])

    def test_klucz_jest_walidowany_przez_ssh_keygen_przed_dopisaniem(self) -> None:
        self.dostep.sprawdz_nowy_klucz("danaco-official", wiersz_klucza(9, "nowy"))
        wywolania = [a for a in self.polecenia_dostepu if a[:3] == ["ssh-keygen", "-l", "-f"]]
        self.assertEqual(len(wywolania), 1)

    def test_ssh_keygen_odrzuca_klucz(self) -> None:
        self.odrzuc_ssh_keygen = True
        przed = self.linie("danaco-official")
        with self.assertRaises(BladDostepu) as kontekst:
            self.dostep.dodaj_klucz("danaco-official", wiersz_klucza(9, "nowy"))
        self.assertIn("ssh-keygen go nie rozpoznaje", str(kontekst.exception))
        self.assertEqual(self.linie("danaco-official"), przed)

    def test_inny_odcisk_niz_w_rozbiorze_to_uszkodzony_klucz(self) -> None:
        self.inny_odcisk = True
        with self.assertRaises(BladDostepu) as kontekst:
            self.dostep.dodaj_klucz("danaco-official", wiersz_klucza(9, "nowy"))
        self.assertIn("uszkodzony", str(kontekst.exception))

    def test_odmowy_dla_niepoprawnych_wierszy(self) -> None:
        for wiersz in ("", "   ", "tekst bez klucza", "ssh-ed25519 !!!! komentarz", wiersz_klucza(9, "a") + "\n" + wiersz_klucza(8, "b"), wiersz_klucza(9, "a") + "\x07",
                       "# ssh-ed25519 AAAA", "x" * 5000, 'command="id" ' + "nie-klucz"):
            with self.subTest(wiersz=wiersz[:30]):
                with self.assertRaises(BladDostepu):
                    self.dostep.dodaj_klucz("danaco-official", wiersz)

    def test_klucz_juz_obecny_w_pliku(self) -> None:
        with self.assertRaises(BladDostepu) as kontekst:
            self.dostep.dodaj_klucz("danaco-official", wiersz_klucza(1, "inna-nazwa", "restrict"))
        self.assertIn("jest już w pliku konta danaco-official", str(kontekst.exception))
        self.assertEqual(sum(1 for _ in self.linie("danaco-official")), 3)

    def test_tylko_konta_root_i_danaco_official(self) -> None:
        for konto in ("jan", "../root", "", "root "):
            with self.subTest(konto=konto), self.assertRaises(BladDostepu):
                self.dostep.dodaj_klucz(konto, wiersz_klucza(9, "nowy"))

    def test_zapis_w_pliku_nie_pojawil_sie_klucz_cofa_zmiane(self) -> None:
        przed = self.konta["danaco-official"].plik_kluczy.read_bytes()
        stary = self.dostep._zapisz_klucze
        self.dostep._zapisz_klucze = lambda konto, tresc: None  # type: ignore[method-assign]
        with self.assertRaises(BladDostepu) as kontekst:
            self.dostep.dodaj_klucz("danaco-official", wiersz_klucza(9, "nowy"))
        self.dostep._zapisz_klucze = stary  # type: ignore[method-assign]
        self.assertIn("nie ma w pliku", str(kontekst.exception))
        self.assertEqual(self.konta["danaco-official"].plik_kluczy.read_bytes(), przed)

    def test_plik_jest_dowiazaniem_symbolicznym(self) -> None:
        cel = self.katalog / "cudzy-plik"
        cel.write_text("x\n", encoding="utf-8")
        self.konta["danaco-official"].plik_kluczy.unlink()
        self.konta["danaco-official"].plik_kluczy.symlink_to(cel)
        with self.assertRaises(BladDostepu):
            self.dostep.dodaj_klucz("danaco-official", wiersz_klucza(9, "nowy"))
        self.assertEqual(cel.read_text(encoding="utf-8"), "x\n")


@unittest.skipUnless(shutil.which("ssh-keygen"), "brak programu ssh-keygen")
class TestPrawdziwegoSshKeygen(PodstawaDostepu):
    """Walidacja prawdziwym `ssh-keygen -l -f`, żeby format jego wyjścia nie rozjechał się z naszym rozbiorem."""

    def nowy_dostep(self) -> Dostep:
        dostep = super().nowy_dostep()
        dostep.wykonawca = lambda argv, czas_s: polecenie_systemowe_z_bledami(argv, czas_s) if argv[0] == "ssh-keygen" else self.wykonawca_dostepu(argv, czas_s)
        return dostep

    def wygeneruj(self, typ: str) -> str:
        plik = self.katalog / f"klucz-{typ}"
        subprocess.run(["ssh-keygen", "-q", "-t", typ, "-N", "", "-C", f"probny-{typ}", "-f", str(plik)], check=True, capture_output=True)
        return plik.with_suffix(".pub").read_text(encoding="utf-8").strip() if plik.with_suffix(".pub").exists() else (self.katalog / f"klucz-{typ}.pub").read_text(encoding="utf-8").strip()

    def test_prawdziwe_klucze_ed25519_i_rsa_sa_przyjmowane(self) -> None:
        for typ in ("ed25519", "rsa"):
            with self.subTest(typ=typ):
                self.assertIn(f"probny-{typ}", self.dostep.dodaj_klucz("danaco-official", self.wygeneruj(typ)))

    def test_uszkodzony_klucz_jest_odrzucany_przez_ssh_keygen(self) -> None:
        wiersz = self.wygeneruj("ed25519")
        tokeny = wiersz.split()
        blob = bytearray(base64.b64decode(tokeny[1]))
        uszkodzony = f"ssh-ed25519 {base64.b64encode(bytes(blob[:-8])).decode()} {tokeny[2]}"
        with self.assertRaises(BladDostepu):
            self.dostep.dodaj_klucz("danaco-official", uszkodzony)

    def test_odcisk_zgodny_z_naszym_rozbiorem(self) -> None:
        wiersz = self.wygeneruj("ed25519")
        klucz = ssh_keys.rozbierz_wiersz(wiersz)
        assert klucz is not None
        wynik = subprocess.run(["ssh-keygen", "-l", "-f", str(self.katalog / "klucz-ed25519.pub")], capture_output=True, text=True, check=True).stdout
        self.assertIn(klucz.odcisk, wynik)


class TestAkcjiDodaniaKlucza(ZSshKeygen, ZasobyDostepu, PodstawaAkcji):
    def setUp(self) -> None:
        super().setUp()
        self.akcje.dostep = self.dostep

    def cel(self, wiersz: str, konto: str = "danaco-official") -> dict[str, Any]:
        return {"konto": konto, "klucz": wiersz}

    def test_opis_ostrzega_o_braku_ograniczenia_adresu_i_nie_wymaga_wpisywania(self) -> None:
        opis = self.przygotuj("dodaj-klucz-ssh", self.cel(wiersz_klucza(9, "nowy")))
        self.assertEqual(opis["ryzyko"], "wysokie")
        self.assertNotIn("potwierdzenie_dodatkowe", opis)
        self.assertIn("z każdego adresu", " ".join(opis["ostrzezenia"]))
        wartosci = {s["etykieta"]: s["wartosc"] for s in opis["szczegoly"]}
        self.assertEqual((wartosci["Konto"], wartosci["Klucz"], wartosci["Odcisk"]), ("danaco-official", "nowy", odcisk(9)))

    def test_klucz_z_ograniczeniem_adresu_nie_dostaje_tego_ostrzezenia(self) -> None:
        opis = self.przygotuj("dodaj-klucz-ssh", self.cel(wiersz_klucza(9, "nowy", ADRESY_Z)))
        self.assertNotIn("z każdego adresu", " ".join(opis["ostrzezenia"]))

    def test_wykonanie_dopisuje_klucz_dopiero_po_zatwierdzeniu(self) -> None:
        token = self.przygotuj("dodaj-klucz-ssh", self.cel(wiersz_klucza(9, "nowy")))["token"]
        self.assertNotIn(odcisk(9), self.odciski("danaco-official") - {odcisk(1), odcisk(2)})
        wynik = self.wykonaj(token)
        self.assertEqual(wynik["komunikat"], "Dodano klucz nowy do konta danaco-official.")
        self.assertIn(odcisk(9), self.odciski("danaco-official") - {odcisk(1), odcisk(2)})

    def test_zle_cele(self) -> None:
        for cel in ({"konto": "jan", "klucz": wiersz_klucza(9, "a")}, {"konto": "danaco-official"}, {"konto": "danaco-official", "klucz": ""}, {"konto": "danaco-official", "klucz": 5}, {"konto": "danaco-official", "klucz": "x" * 5000},
                    {"konto": "danaco-official", "klucz": wiersz_klucza(9, "a"), "x": 1}, None):
            with self.subTest(cel=str(cel)[:40]):
                self.assertEqual(self.kod_bledu(self.przygotuj, "dodaj-klucz-ssh", cel), "zle-zadanie")

    def test_odmowa_przy_zlym_kluczu_to_cel_niedozwolony(self) -> None:
        self.assertEqual(self.kod_bledu(self.przygotuj, "dodaj-klucz-ssh", self.cel("to nie jest klucz")), "cel-niedozwolony")

    def test_wpis_w_dzienniku_ma_klucz_publiczny_i_konto(self) -> None:
        self.wykonaj(self.przygotuj("dodaj-klucz-ssh", self.cel(wiersz_klucza(9, "nowy")))["token"])
        wpis = next(w for w in self.dziennik.ostatnie_akcje(10) if w["akcja"] == "dodaj-klucz-ssh" and w["zdarzenie"] == "wykonanie")
        self.assertEqual((wpis["wynik"], wpis["cel"]["konto"]), ("ok", "danaco-official"))


class TestSciezekWStanie(PodstawaDostepu):
    def test_stan_podaje_katalogi_do_otwarcia_w_eksploratorze(self) -> None:
        stan = self.dostep.sprawdz()
        self.assertEqual(stan["sshd"]["katalog"], str(self.sshd))
        konto = next(k for k in stan["klucze"]["konta"] if k["konto"] == "danaco-official")
        self.assertEqual((konto["plik"], konto["katalog_ssh"]), (str(self.konta["danaco-official"].plik_kluczy), str(self.konta["danaco-official"].katalog_ssh)))


if __name__ == "__main__":
    unittest.main()
