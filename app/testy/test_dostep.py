"""Testy przywracania dostępu: klucze SSH, ustawienia sshd, tunel i akcje. Wszystko na plikach w katalogu testu."""

import base64
import json
import os
import socketserver
import stat
import threading
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from danaco_diagnostic import klucze_ssh
from danaco_diagnostic.dostep import BladBrakuWzorca, BladDostepu, Dostep, Konto
from danaco_diagnostic.dostep_tunel import BladTunelu, Tunel
from danaco_diagnostic.uwierzytelnianie import BladAkcji

from .podstawa import HASLO_PROBNE, PrzypadekZKatalogiem, ustawienia_probne
from .test_akcje import PodstawaAkcji

TERAZ = 1_790_000_000.0
ADRESY_Z = 'from="10.10.0.0/24",no-agent-forwarding'


def tresc_klucza(numer: int) -> str:
    blob = b"\0\0\0\x0bssh-ed25519\0\0\0\x20" + bytes([numer]) * 32
    return base64.b64encode(blob).decode("ascii")


def wiersz_klucza(numer: int, komentarz: str, opcje: str = "") -> str:
    return (opcje + " " if opcje else "") + f"ssh-ed25519 {tresc_klucza(numer)} {komentarz}"


def odcisk(numer: int) -> str:
    return klucze_ssh.odcisk_klucza(tresc_klucza(numer)) or ""


class TestKluczySsh(unittest.TestCase):
    def test_rozbior_wiersza_z_opcjami_z_cudzyslowem_i_komentarzem_ze_spacjami(self) -> None:
        klucz = klucze_ssh.rozbierz_wiersz(wiersz_klucza(1, "techniczny admin@danaco-nexus", 'from="1.2.3.4,10.0.0.0/24",no-agent-forwarding'))
        assert klucz is not None
        self.assertEqual(klucz.komentarz, "techniczny admin@danaco-nexus")
        self.assertEqual(klucz.nazwy_opcji, ["from", "no-agent-forwarding"])
        self.assertTrue(klucz.ogranicza_adres)
        self.assertEqual(klucz.odcisk, odcisk(1))

    def test_wiersz_bez_opcji_i_bez_komentarza(self) -> None:
        klucz = klucze_ssh.rozbierz_wiersz(f"ssh-ed25519 {tresc_klucza(2)}")
        assert klucz is not None
        self.assertEqual((klucz.opcje, klucz.komentarz, klucz.nazwy_opcji), ("", "", []))
        self.assertFalse(klucz.ogranicza_adres)

    def test_wiersze_ktorych_sshd_by_nie_przyjal_sa_pomijane(self) -> None:
        for wiersz in ("", "# komentarz", "ssh-ed25519", "ssh-ed25519 to-nie-base64!!", "restrict", "inny-typ AAAA kom"):
            with self.subTest(wiersz=wiersz):
                self.assertIsNone(klucze_ssh.rozbierz_wiersz(wiersz))

    def test_odcisk_zgadza_sie_z_ssh_keygen(self) -> None:
        import shutil
        import subprocess
        import tempfile
        if shutil.which("ssh-keygen") is None:
            self.skipTest("brak ssh-keygen")
        with tempfile.TemporaryDirectory() as katalog:
            sciezka = Path(katalog) / "klucze"
            sciezka.write_text(wiersz_klucza(3, "probny") + "\n", encoding="utf-8")
            wynik = subprocess.run(["ssh-keygen", "-lf", str(sciezka)], capture_output=True, text=True, check=True)
        self.assertIn(odcisk(3), wynik.stdout)

    def test_roznica_brakujacy_zmieniony_i_obcy(self) -> None:
        wzorzec = klucze_ssh.rozbierz("\n".join([wiersz_klucza(1, "a"), wiersz_klucza(2, "b", "restrict"), wiersz_klucza(3, "c")]))
        obecne = klucze_ssh.rozbierz("\n".join([wiersz_klucza(2, "b"), wiersz_klucza(3, "c"), wiersz_klucza(9, "obcy")]))
        roznica = klucze_ssh.roznica(wzorzec, obecne)
        self.assertEqual([k.odcisk for k in roznica.brakujace], [odcisk(1)])
        self.assertEqual([k.odcisk for k in roznica.obce], [odcisk(9)])
        self.assertEqual(len(roznica.zmienione), 1)
        self.assertTrue(roznica.do_naprawy)
        self.assertFalse(roznica.zgodne)

    def test_zgodne_gdy_roznia_sie_tylko_komentarze_i_kolejnosc(self) -> None:
        wzorzec = klucze_ssh.rozbierz(wiersz_klucza(1, "a") + "\n" + wiersz_klucza(2, "b"))
        obecne = klucze_ssh.rozbierz(wiersz_klucza(2, "inny komentarz") + "\n" + wiersz_klucza(1, "a"))
        self.assertTrue(klucze_ssh.roznica(wzorzec, obecne).zgodne)

    def test_przywrocenie_dodaje_brakujace_zachowuje_obce_i_komentarze(self) -> None:
        wzorzec = klucze_ssh.rozbierz(wiersz_klucza(1, "a") + "\n" + wiersz_klucza(2, "b"))
        obecny = "# ręczny komentarz\n" + wiersz_klucza(2, "b") + "\n\n" + wiersz_klucza(9, "obcy") + "\n"
        nowy = klucze_ssh.przywroc_klucze(obecny, wzorzec)
        self.assertTrue(nowy.startswith("# ręczny komentarz\n"))
        self.assertIn(wiersz_klucza(9, "obcy"), nowy)
        self.assertTrue(nowy.endswith(wiersz_klucza(1, "a") + "\n"))
        self.assertEqual(klucze_ssh.przywroc_klucze(nowy, wzorzec), nowy)

    def test_przywrocenie_poprawia_opcje_i_usuwa_tylko_wariant_znanego_klucza(self) -> None:
        wzorzec = klucze_ssh.rozbierz(wiersz_klucza(1, "a", "restrict"))
        obecny = wiersz_klucza(1, "a") + "\n" + wiersz_klucza(9, "obcy") + "\n"
        nowy = klucze_ssh.przywroc_klucze(obecny, wzorzec)
        wiersze = nowy.splitlines()
        self.assertEqual(sorted(wiersze), sorted([wiersz_klucza(9, "obcy"), wiersz_klucza(1, "a", "restrict")]))

    def test_usuniecie_klucza_nie_rusza_pozostalych_wierszy(self) -> None:
        obecny = "# nagłówek\n" + wiersz_klucza(1, "a") + "\n" + wiersz_klucza(2, "b") + "\n"
        nowy = klucze_ssh.usun_klucz(obecny, odcisk(2))
        self.assertEqual(nowy, "# nagłówek\n" + wiersz_klucza(1, "a") + "\n")

    def test_zapis_atomowy_ustawia_prawa_i_nie_zostawia_plikow_tymczasowych(self) -> None:
        import tempfile
        with tempfile.TemporaryDirectory() as katalog:
            sciezka = Path(katalog) / "authorized_keys"
            sciezka.write_text("stare\n", encoding="utf-8")
            os.chmod(sciezka, 0o644)
            klucze_ssh.zapisz_atomowo(sciezka, b"nowe\n", os.getuid(), os.getgid(), 0o600)
            self.assertEqual(sciezka.read_bytes(), b"nowe\n")
            self.assertEqual(stat.S_IMODE(sciezka.stat().st_mode), 0o600)
            self.assertEqual(sciezka.stat().st_uid, os.getuid())
            self.assertEqual([p.name for p in Path(katalog).iterdir()], ["authorized_keys"])

    def test_zapis_atomowy_przy_bledzie_zostawia_oryginal_i_sprzata(self) -> None:
        import tempfile
        with tempfile.TemporaryDirectory() as katalog:
            sciezka = Path(katalog) / "authorized_keys"
            sciezka.write_text("stare\n", encoding="utf-8")
            with mock.patch("danaco_diagnostic.klucze_ssh.os.replace", side_effect=OSError("brak miejsca")), self.assertRaises(OSError):
                klucze_ssh.zapisz_atomowo(sciezka, b"nowe\n", os.getuid(), os.getgid(), 0o600)
            self.assertEqual(sciezka.read_text(encoding="utf-8"), "stare\n")
            self.assertEqual([p.name for p in Path(katalog).iterdir()], ["authorized_keys"])


class ObslugaBanneru(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        if self.server.dziala:  # type: ignore[attr-defined]
            self.request.sendall(b"SSH-2.0-probny\r\n")


class ZasobyDostepu:
    """Konta, katalogi, atrapa poleceń systemu i gniazdo „sshd” w katalogu testu; dołączana do podstaw testów."""

    def setUp(self) -> None:
        super().setUp()  # type: ignore[misc]
        self.uid, self.gid = os.getuid(), os.getgid()
        self.konta: dict[str, Konto] = {}
        for nazwa in ("root", "admin", "agent"):
            dom = self.katalog / "domy" / nazwa
            (dom / ".ssh").mkdir(parents=True)
            os.chmod(dom, 0o750)
            os.chmod(dom / ".ssh", 0o700)
            self.konta[nazwa] = Konto(nazwa, dom, self.uid, self.gid)
        self.sshd = self.katalog / "sshd_config.d"
        self.sshd.mkdir()
        self.polecenia_dostepu: list[list[str]] = []
        self.skladnia: tuple[int, str] = (0, "")
        self.jednostki = {
            "ssh.socket": {"LoadState": "loaded", "ActiveState": "active", "UnitFileState": "enabled"},
            "ssh.service": {"LoadState": "loaded", "ActiveState": "active", "UnitFileState": "disabled"},
        }
        self.przeladowanie_rc = 0
        self.wynik_dziennika = (0, f"{int(TERAZ) - 3600}.1 danaco-nexus sshd-session[1]: Accepted publickey for root from 203.0.113.5 port 5000 ssh2: ED25519 {odcisk(1)}\n")
        self.ping_rc = 0
        self.po_przeladowaniu = lambda: None
        self.zapas_tunelu: dict[str, Any] | None = None
        self.komputer_odpowiada = True
        self.teraz = TERAZ
        self.dane_tunelu: dict[str, Any] | None = {"port": 51820, "peery": [self.peer("10.77.0.1/32", 20), self.peer("10.77.0.10/32", 60)]}
        self.banner = socketserver.ThreadingTCPServer(("127.0.0.1", 0), ObslugaBanneru)
        self.banner.dziala = True  # type: ignore[attr-defined]
        self.banner.daemon_threads = True
        threading.Thread(target=self.banner.serve_forever, daemon=True).start()
        self.addCleanup(self.zamknij_banner)
        if not hasattr(self, "u"):
            self.u = ustawienia_probne(self.katalog, sasiedzi=[{"serwer": "danaco-server", "adresy": ["http://10.77.0.1:9180"]}])
        self.dostep = self.nowy_dostep()
        for nazwa, linie in {"root": [wiersz_klucza(1, "pc-root", "restrict")], "admin": [wiersz_klucza(1, "pc"), wiersz_klucza(2, "tech", ADRESY_Z)], "agent": [wiersz_klucza(3, "agent", ADRESY_Z)]}.items():
            self.zapisz_klucze(nazwa, linie)
        (self.katalog / "skrot-dostepu").write_text("x", encoding="utf-8")
        (self.katalog / "odblokowania-dostepu").mkdir()
        (self.sshd / "40-danaco-root-sftp.conf").write_text("PermitRootLogin prohibit-password\n", encoding="utf-8")
        (self.sshd / "60-cloudimg-settings.conf").write_text("PasswordAuthentication no\n", encoding="utf-8")

    def zamknij_banner(self) -> None:
        self.banner.shutdown()
        self.banner.server_close()

    def peer(self, adres: str, wiek_s: float | None) -> dict[str, Any]:
        return {"adresy_dozwolone": [adres], "punkt_koncowy": None, "ostatnie_uzgodnienie_s": None if wiek_s is None else TERAZ - wiek_s,
                "odebrano_b": 1, "wyslano_b": 1, "keepalive_s": None}

    def nowy_dostep(self) -> Dostep:
        tunel = Tunel(self.u, self.wykonawca_dostepu, odczyt=lambda _: self.dane_tunelu, teraz=lambda: self.teraz, spij=lambda _: None,
                      polaczenie=lambda *_: self.komputer_odpowiada)
        return Dostep(
            self.u, self.wykonawca_dostepu, konta=lambda: self.konta, katalog_sshd=self.sshd, plik_wzorca=self.katalog / "wzorzec-dostepu.json",
            wlasciciel_sshd=(self.uid, self.gid), katalog_odblokowan=self.katalog / "odblokowania-dostepu", plik_skrotu=self.katalog / "skrot-dostepu",
            port_ssh=self.banner.server_address[1], tunel=tunel, teraz=lambda: self.teraz, spij=lambda _: None,
        )

    def wykonawca_dostepu(self, argv: list[str], czas_s: float) -> tuple[int, str]:
        self.polecenia_dostepu.append(argv)
        if argv == ["sshd", "-t"]:
            return self.skladnia
        if argv[:2] == ["systemctl", "show"]:
            j = self.jednostki.get(argv[2])
            return (0, "\n".join(f"{k}={v}" for k, v in j.items()) + "\n") if j else (0, "LoadState=not-found\n")
        if argv[:2] == ["systemctl", "reload"]:
            return self.przeladowanie_rc, ""
        if argv[:3] == ["systemctl", "enable", "--now"]:
            self.jednostki[argv[3]].update({"ActiveState": "active", "UnitFileState": "enabled"})
            return 0, ""
        if argv[0] == "journalctl":
            return self.wynik_dziennika
        if argv == ["networkctl", "reload"]:
            if self.dane_tunelu is None:
                self.dane_tunelu = self.zapas_tunelu
            self.po_przeladowaniu()
            return 0, ""
        if argv[:3] == ["ip", "link", "del"]:
            self.zapas_tunelu, self.dane_tunelu = self.dane_tunelu, None
            return 0, ""
        if argv[0] == "ping":
            return self.ping_rc, ""
        return 1, ""

    def zapisz_klucze(self, konto: str, linie: list[str]) -> None:
        sciezka = self.konta[konto].plik_kluczy
        sciezka.write_text("\n".join(linie) + "\n", encoding="utf-8")
        os.chmod(sciezka, 0o600)

    def linie(self, konto: str) -> list[str]:
        return self.konta[konto].plik_kluczy.read_text(encoding="utf-8").splitlines()

    def odciski(self, konto: str) -> set[str]:
        return {k.odcisk for k in klucze_ssh.rozbierz("\n".join(self.linie(konto)))}


class PodstawaDostepu(ZasobyDostepu, PrzypadekZKatalogiem):
    pass


class TestWzorca(PodstawaDostepu):
    def test_bez_wzorca_sprawdzenie_mowi_o_braku_wzorca_i_nic_nie_naprawia(self) -> None:
        wynik = self.dostep.sprawdz()
        self.assertFalse(wynik["wzorzec"]["jest"])
        self.assertEqual(wynik["klucze"]["poziom"], "uwaga")
        self.assertEqual(wynik["do_naprawy"], [])
        with self.assertRaises(BladBrakuWzorca):
            self.dostep.przywroc_klucze()

    def test_zapamietanie_zapisuje_plik_0600_z_kluczami_pliki_sshd_danaco_i_jednostka(self) -> None:
        wynik = self.dostep.zapamietaj()
        self.assertIn("4 klucze", wynik["komunikat"])
        sciezka = self.dostep.plik_wzorca
        self.assertEqual(stat.S_IMODE(sciezka.stat().st_mode), 0o600)
        dane = json.loads(sciezka.read_text(encoding="utf-8"))
        self.assertEqual(sorted(dane["konta"]), ["admin", "agent", "root"])
        self.assertEqual(list(dane["sshd"]["pliki"]), ["40-danaco-root-sftp.conf"])
        self.assertEqual(dane["sshd"]["jednostki"], ["ssh.socket"])
        self.assertEqual(dane["tunel"], {"interfejs": "danaco-vrack", "peery": ["danaco-server", "komputer"]})

    def test_wzorzec_nie_zawiera_kluczy_prywatnych_ani_hasla(self) -> None:
        self.dostep.zapamietaj()
        tresc = self.dostep.plik_wzorca.read_text(encoding="utf-8")
        for zabronione in ("PRIVATE KEY", "BEGIN OPENSSH", HASLO_PROBNE):
            self.assertNotIn(zabronione, tresc)

    def test_zapamietanie_odmawia_przy_bledzie_skladni_sshd(self) -> None:
        self.skladnia = (255, "/etc/ssh/sshd_config.d/x.conf line 3: Bad configuration option: Zly\n")
        with self.assertRaises(BladDostepu) as kontekst:
            self.dostep.zapamietaj()
        self.assertIn("błąd składni", str(kontekst.exception))
        self.assertFalse(self.dostep.plik_wzorca.exists())

    def test_podglad_pokazuje_klucze_konta_i_ostrzega_o_braku_ograniczenia_adresu(self) -> None:
        wiersze, ostrzezenia = self.dostep.podglad_wzorca()
        opisy = dict(wiersze)
        self.assertIn("pc-root", opisy["Klucze konta root"])
        self.assertIn("tech", opisy["Klucze konta admin"])
        self.assertEqual(opisy["Pliki ustawień SSH"], "40-danaco-root-sftp.conf")
        self.assertEqual(len(ostrzezenia), 1)
        self.assertIn("pc", ostrzezenia[0])
        self.assertIn("admin", ostrzezenia[0])

    def test_podglad_pokazuje_zmiany_wzgledem_poprzedniego_wzorca(self) -> None:
        self.dostep.zapamietaj()
        self.zapisz_klucze("agent", [wiersz_klucza(3, "agent", ADRESY_Z), wiersz_klucza(7, "nowy-agent", ADRESY_Z)])
        opisy = dict(self.dostep.podglad_wzorca()[0])
        self.assertIn("nowy-agent", opisy["Nowe klucze we wzorcu"])

    def test_uszkodzony_wzorzec_daje_polecenie_zapamietania_od_nowa(self) -> None:
        self.dostep.plik_wzorca.write_text("{nie json", encoding="utf-8")
        with self.assertRaises(BladDostepu) as kontekst:
            self.dostep.wzorzec()
        self.assertIn("uszkodzony", str(kontekst.exception))

    def test_wzorzec_z_niebezpieczna_nazwa_pliku_sshd_jest_odrzucony(self) -> None:
        self.dostep.zapamietaj()
        dane = json.loads(self.dostep.plik_wzorca.read_text(encoding="utf-8"))
        dane["sshd"]["pliki"]["../../etc/passwd"] = "x"
        self.dostep.plik_wzorca.write_text(json.dumps(dane), encoding="utf-8")
        with self.assertRaises(BladDostepu):
            self.dostep.wzorzec()


class TestSprawdzenia(PodstawaDostepu):
    def setUp(self) -> None:
        super().setUp()
        self.dostep.zapamietaj()

    def test_zgodny_stan_jest_w_porzadku(self) -> None:
        wynik = self.dostep.sprawdz()
        self.assertEqual(wynik["poziom"], "ok")
        self.assertEqual(wynik["do_naprawy"], [])
        self.assertEqual(wynik["klucze"]["tekst"], "w porządku")
        self.assertEqual({w["id"]: w["tekst"] for w in wynik["wiersze"]}["tunel"], "działa")

    def test_brakujacy_klucz_jest_krytyczny_i_do_naprawy(self) -> None:
        self.zapisz_klucze("admin", [wiersz_klucza(1, "pc")])
        wynik = self.dostep.sprawdz()
        self.assertEqual(wynik["klucze"]["tekst"], "1 brakuje")
        self.assertEqual(wynik["poziom"], "krytyczne")
        self.assertEqual(wynik["do_naprawy"], ["klucze"])
        stany = {k["etykieta"]: k["stan"] for konto in wynik["klucze"]["konta"] if konto["konto"] == "admin" for k in konto["klucze"]}
        self.assertEqual(stany, {"pc": "ok", "tech": "brakuje"})

    def test_obcy_klucz_tylko_ostrzega_i_nie_wchodzi_do_naprawy(self) -> None:
        self.zapisz_klucze("agent", [wiersz_klucza(3, "agent", ADRESY_Z), wiersz_klucza(9, "obcy")])
        wynik = self.dostep.sprawdz()
        self.assertEqual(wynik["klucze"]["tekst"], "1 obcy klucz")
        self.assertEqual(wynik["klucze"]["poziom"], "uwaga")
        self.assertEqual(wynik["do_naprawy"], [])

    def test_zmienione_opcje_i_zle_prawa_sa_zglaszane(self) -> None:
        self.zapisz_klucze("root", [wiersz_klucza(1, "pc-root")])
        os.chmod(self.konta["agent"].plik_kluczy, 0o644)
        wynik = self.dostep.sprawdz()
        self.assertIn("zmienione opcje", wynik["klucze"]["tekst"])
        self.assertIn("złe prawa", wynik["klucze"]["tekst"])
        agent = next(k for k in wynik["klucze"]["konta"] if k["konto"] == "agent")
        self.assertIn("prawa 644 zamiast 600", agent["prawa"][0])

    def test_wynik_nie_zawiera_tresci_kluczy(self) -> None:
        self.zapisz_klucze("agent", [wiersz_klucza(3, "agent", ADRESY_Z), wiersz_klucza(9, "obcy")])
        tekst = json.dumps(self.dostep.sprawdz(), ensure_ascii=False)
        for numer in (1, 2, 3, 9):
            self.assertNotIn(tresc_klucza(numer), tekst)
        self.assertIn(odcisk(9), tekst)

    def test_zla_skladnia_sshd_i_brak_nasluchu_sa_krytyczne(self) -> None:
        self.skladnia = (255, "/etc/ssh/sshd_config.d/x.conf line 3: Bad configuration option: Zly\n" * 10)
        self.banner.dziala = False  # type: ignore[attr-defined]
        wynik = self.dostep.sprawdz()
        self.assertEqual(wynik["sshd"]["poziom"], "krytyczne")
        self.assertFalse(wynik["sshd"]["skladnia_ok"])
        self.assertFalse(wynik["sshd"]["nasluchuje"])
        self.assertLessEqual(len(wynik["sshd"]["blad_skladni"]), 300)
        self.assertEqual({w["id"]: w["poziom"] for w in wynik["wiersze"]}["sshd"], "krytyczne")

    def test_zatrzymana_jednostka_ssh_jest_do_naprawy(self) -> None:
        self.jednostki["ssh.socket"]["ActiveState"] = "inactive"
        wynik = self.dostep.sprawdz()
        self.assertEqual(wynik["sshd"]["tekst"], "usługa jest wyłączona")
        self.assertIn("sshd", wynik["do_naprawy"])

    def test_zmieniony_i_brakujacy_plik_sshd(self) -> None:
        (self.sshd / "40-danaco-root-sftp.conf").write_text("PermitRootLogin no\n", encoding="utf-8")
        wynik = self.dostep.sprawdz()
        self.assertEqual([p["stan"] for p in wynik["sshd"]["pliki"] if p["nazwa"] == "40-danaco-root-sftp.conf"], ["zmieniony"])
        (self.sshd / "40-danaco-root-sftp.conf").unlink()
        wynik = self.dostep.sprawdz()
        self.assertEqual([p["stan"] for p in wynik["sshd"]["pliki"]], ["brakuje"])
        self.assertEqual(wynik["do_naprawy"], ["sshd"])

    def test_plik_danaco_spoza_wzorca_jest_tylko_pokazany(self) -> None:
        (self.sshd / "70-danaco-obcy.conf").write_text("X11Forwarding no\n", encoding="utf-8")
        wynik = self.dostep.sprawdz()
        self.assertIn({"nazwa": "70-danaco-obcy.conf", "stan": "spoza-wzorca"}, wynik["sshd"]["pliki"])
        self.assertEqual(wynik["do_naprawy"], [])

    def test_tunel_bez_uzgodnienia_z_serwerem_jest_krytyczny_a_komputer_tylko_informacja(self) -> None:
        self.dane_tunelu = {"port": 51820, "peery": [self.peer("10.77.0.1/32", 5000), self.peer("10.77.0.10/32", None)]}
        self.komputer_odpowiada = False
        wynik = self.dostep.sprawdz()
        self.assertEqual(wynik["tunel"]["poziom"], "krytyczne")
        self.assertEqual(wynik["do_naprawy"], ["tunel"])
        komputer = next(w for w in wynik["wiersze"] if w["id"] == "komputer")
        self.assertEqual(komputer["poziom"], "info")
        self.assertIn("nie połączył się", komputer["tekst"])

    def test_brak_interfejsu_tunelu(self) -> None:
        self.dane_tunelu = None
        wynik = self.dostep.sprawdz()
        self.assertEqual(wynik["tunel"]["poziom"], "krytyczne")
        self.assertEqual(wynik["tunel"]["tekst"], "nie działa (brak interfejsu)")

    def test_wylaczony_komputer_nie_psuje_oceny(self) -> None:
        self.dane_tunelu = {"port": 51820, "peery": [self.peer("10.77.0.1/32", 20), self.peer("10.77.0.10/32", 40000)]}
        self.komputer_odpowiada = False
        wynik = self.dostep.sprawdz()
        self.assertEqual(wynik["poziom"], "ok")

    def test_dyski_ostatnie_polaczenie_roota_i_znajomosc_klucza(self) -> None:
        linia = f"{int(TERAZ) - 7200}.123456 danaco-nexus sshd-session[1]: Accepted publickey for root from 203.0.113.5 port 5000 ssh2: ED25519 {odcisk(1)}\n"
        self.wynik_dziennika = (0, linia)
        dyski = self.dostep.sprawdz()["dyski"]
        self.assertEqual(dyski["poziom"], "ok")
        self.assertIn("2 godz.", dyski["tekst"])
        self.assertTrue(dyski["ostatnie"]["klucz_znany"])
        self.wynik_dziennika = (0, linia.replace(odcisk(1), odcisk(9)))
        dyski = self.dostep.sprawdz()["dyski"]
        self.assertFalse(dyski["ostatnie"]["klucz_znany"])
        self.assertEqual(dyski["poziom"], "uwaga")

    def test_dyski_bez_polaczen_w_oknie_dziennika(self) -> None:
        self.wynik_dziennika = (1, "-- No entries --\n")
        dyski = self.dostep.sprawdz()["dyski"]
        self.assertEqual(dyski["poziom"], "uwaga")
        self.assertEqual(dyski["tekst"], "brak połączeń w ciągu 30 dni")

    def test_sesje_claude_licza_odblokowania_bez_wartosci(self) -> None:
        katalog = self.katalog / "odblokowania-dostepu"
        for nazwa in ("a", "b"):
            (katalog / nazwa).write_text("czas", encoding="utf-8")
        claude = self.dostep.sprawdz()["claude"]
        self.assertEqual(claude["tekst"], "hasło ustawione, odblokowanych sesji: 2")
        self.assertNotIn("czas", json.dumps(claude))

    def test_brak_hasla_wlasciciela_jest_ostrzezeniem(self) -> None:
        (self.katalog / "skrot-dostepu").unlink()
        self.assertEqual(self.dostep.sprawdz()["claude"]["poziom"], "uwaga")


class TestPrzywracaniaKluczy(PodstawaDostepu):
    def setUp(self) -> None:
        super().setUp()
        self.dostep.zapamietaj()

    def test_dodaje_brakujacy_klucz_i_zostawia_obcy(self) -> None:
        self.zapisz_klucze("admin", [wiersz_klucza(1, "pc"), wiersz_klucza(9, "obcy")])
        wykonane = self.dostep.przywroc_klucze()
        self.assertEqual(wykonane, ["Konto admin: dodano klucz tech."])
        self.assertEqual(self.odciski("admin"), {odcisk(1), odcisk(2), odcisk(9)})
        self.assertEqual(self.dostep.sprawdz()["klucze"]["tekst"], "1 obcy klucz")

    def test_zapis_zachowuje_wlasciciela_i_prawa_600(self) -> None:
        os.chmod(self.konta["admin"].plik_kluczy, 0o640)
        self.zapisz_klucze("admin", [wiersz_klucza(1, "pc")])
        os.chmod(self.konta["admin"].plik_kluczy, 0o640)
        self.dostep.przywroc_klucze()
        plik = self.konta["admin"].plik_kluczy
        self.assertEqual(stat.S_IMODE(plik.stat().st_mode), 0o600)
        self.assertEqual((plik.stat().st_uid, plik.stat().st_gid), (self.uid, self.gid))
        self.assertEqual([p.name for p in plik.parent.iterdir()], ["authorized_keys"])

    def test_poprawia_prawa_katalogu_ssh_i_pliku_bez_zmiany_kluczy(self) -> None:
        os.chmod(self.konta["agent"].katalog_ssh, 0o755)
        os.chmod(self.konta["agent"].plik_kluczy, 0o664)
        wykonane = self.dostep.przywroc_klucze()
        self.assertEqual(len(wykonane), 1)
        self.assertEqual(stat.S_IMODE(self.konta["agent"].katalog_ssh.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(self.konta["agent"].plik_kluczy.stat().st_mode), 0o600)

    def test_tworzy_brakujacy_plik_i_katalog_ssh(self) -> None:
        self.konta["agent"].plik_kluczy.unlink()
        self.konta["agent"].katalog_ssh.rmdir()
        self.dostep.przywroc_klucze()
        self.assertEqual(stat.S_IMODE(self.konta["agent"].katalog_ssh.stat().st_mode), 0o700)
        self.assertEqual(self.odciski("agent"), {odcisk(3)})

    def test_przywraca_opcje_klucza(self) -> None:
        self.zapisz_klucze("root", [wiersz_klucza(1, "pc-root")])
        self.dostep.przywroc_klucze()
        self.assertEqual(self.linie("root"), [wiersz_klucza(1, "pc-root", "restrict")])

    def test_zgodny_stan_nic_nie_zmienia_i_nie_dotyka_plikow(self) -> None:
        przed = {n: k.plik_kluczy.stat().st_mtime_ns for n, k in self.konta.items()}
        self.assertEqual(self.dostep.przywroc_klucze(), [])
        self.assertEqual(przed, {n: k.plik_kluczy.stat().st_mtime_ns for n, k in self.konta.items()})

    def test_blad_zapisu_drugiego_konta_cofa_zmiany_pierwszego(self) -> None:
        self.zapisz_klucze("root", [wiersz_klucza(5, "inny-root")])
        self.zapisz_klucze("admin", [wiersz_klucza(1, "pc")])
        przed_root = self.konta["root"].plik_kluczy.read_bytes()
        oryginal = self.dostep._zapisz_klucze
        wywolania: list[str] = []

        def zapis(konto: Konto, tresc: str) -> None:
            wywolania.append(konto.nazwa)
            if konto.nazwa == "admin":
                raise OSError(28, "Brak miejsca")
            oryginal(konto, tresc)

        with mock.patch.object(self.dostep, "_zapisz_klucze", zapis), self.assertRaises(BladDostepu) as kontekst:
            self.dostep.przywroc_klucze()
        self.assertEqual(wywolania, ["root", "admin"])
        self.assertIn("cofnięto", str(kontekst.exception))
        self.assertEqual(self.konta["root"].plik_kluczy.read_bytes(), przed_root)

    def test_domyslnie_obcy_klucz_nigdy_nie_znika(self) -> None:
        for _ in range(2):
            self.zapisz_klucze("agent", [wiersz_klucza(9, "obcy")])
            self.dostep.przywroc_klucze()
            self.assertEqual(self.odciski("agent"), {odcisk(3), odcisk(9)})


class TestUsuwaniaObcegoKlucza(PodstawaDostepu):
    def setUp(self) -> None:
        super().setUp()
        self.dostep.zapamietaj()
        self.zapisz_klucze("admin", [wiersz_klucza(1, "pc"), wiersz_klucza(2, "tech", ADRESY_Z), wiersz_klucza(9, "obcy")])

    def test_usuwa_tylko_wskazany_obcy_klucz(self) -> None:
        komunikat = self.dostep.usun_obcy_klucz("admin", odcisk(9))
        self.assertIn("obcy", komunikat)
        self.assertEqual(self.odciski("admin"), {odcisk(1), odcisk(2)})
        self.assertEqual(stat.S_IMODE(self.konta["admin"].plik_kluczy.stat().st_mode), 0o600)

    def test_odmawia_dla_klucza_ze_wzorca(self) -> None:
        with self.assertRaises(BladDostepu) as kontekst:
            self.dostep.usun_obcy_klucz("admin", odcisk(1))
        self.assertIn("należy do wzorca", str(kontekst.exception))
        self.assertEqual(self.odciski("admin"), {odcisk(1), odcisk(2), odcisk(9)})

    def test_odmawia_dla_jedynego_klucza_konta(self) -> None:
        self.zapisz_klucze("agent", [wiersz_klucza(9, "obcy")])
        with self.assertRaises(BladDostepu) as kontekst:
            self.dostep.usun_obcy_klucz("agent", odcisk(9))
        self.assertIn("jedyny klucz", str(kontekst.exception))

    def test_odmawia_dla_nieznanego_klucza_i_zlych_danych(self) -> None:
        for konto, odc in (("admin", odcisk(7)), ("nikt", odcisk(9)), ("admin", "SHA256:za-krotki")):
            with self.subTest(konto=konto, odcisk=odc), self.assertRaises(BladDostepu):
                self.dostep.usun_obcy_klucz(konto, odc)

    def test_bez_wzorca_nie_usuwa_niczego(self) -> None:
        self.dostep.plik_wzorca.unlink()
        with self.assertRaises(BladBrakuWzorca):
            self.dostep.usun_obcy_klucz("admin", odcisk(9))


class TestPrzywracaniaSshd(PodstawaDostepu):
    def setUp(self) -> None:
        super().setUp()
        self.dostep.zapamietaj()
        self.plik = self.sshd / "40-danaco-root-sftp.conf"

    def test_przywraca_zmieniony_plik_sprawdza_skladnie_i_przeladowuje(self) -> None:
        self.plik.write_text("PermitRootLogin no\n", encoding="utf-8")
        wykonane = self.dostep.przywroc_sshd()
        self.assertEqual(self.plik.read_text(encoding="utf-8"), "PermitRootLogin prohibit-password\n")
        self.assertEqual(stat.S_IMODE(self.plik.stat().st_mode), 0o644)
        self.assertIn("Przeładowano ssh.service.", wykonane)
        polecenia = [p[:2] for p in self.polecenia_dostepu]
        self.assertLess(polecenia.index(["sshd", "-t"]), polecenia.index(["systemctl", "reload"]))
        self.assertNotIn(["systemctl", "restart"], polecenia)

    def test_przywraca_brakujacy_plik(self) -> None:
        self.plik.unlink()
        self.dostep.przywroc_sshd()
        self.assertTrue(self.plik.exists())
        self.assertEqual([p.name for p in self.sshd.iterdir() if p.name.startswith(".")], [])

    def test_odmowa_przy_zlej_skladni_przywraca_poprzednie_pliki_i_nie_przeladowuje(self) -> None:
        self.plik.write_text("PermitRootLogin no\n", encoding="utf-8")
        self.skladnia = (255, "/etc/ssh/sshd_config.d/40-danaco-root-sftp.conf line 1: Bad configuration option: Zly\n")
        with self.assertRaises(BladDostepu) as kontekst:
            self.dostep.przywroc_sshd()
        self.assertIn("Bad configuration option", str(kontekst.exception))
        self.assertIn("nie zostawić serwera bez działającego SSH", str(kontekst.exception))
        self.assertEqual(self.plik.read_text(encoding="utf-8"), "PermitRootLogin no\n")
        self.assertNotIn(["systemctl", "reload", "ssh.service"], self.polecenia_dostepu)

    def test_odmowa_przy_zlej_skladni_usuwa_nowo_utworzony_plik(self) -> None:
        self.plik.unlink()
        self.skladnia = (255, "blad\n")
        with self.assertRaises(BladDostepu):
            self.dostep.przywroc_sshd()
        self.assertFalse(self.plik.exists())

    def test_brak_nasluchu_po_zmianie_cofa_pliki(self) -> None:
        self.plik.write_text("PermitRootLogin no\n", encoding="utf-8")
        self.banner.dziala = False  # type: ignore[attr-defined]
        with self.assertRaises(BladDostepu) as kontekst:
            self.dostep.przywroc_sshd()
        self.assertIn("nie odpowiada", str(kontekst.exception))
        self.assertEqual(self.plik.read_text(encoding="utf-8"), "PermitRootLogin no\n")

    def test_uruchamia_zatrzymana_jednostke_po_sprawdzeniu_skladni(self) -> None:
        self.jednostki["ssh.socket"]["ActiveState"] = "inactive"
        wykonane = self.dostep.przywroc_sshd()
        self.assertEqual(wykonane, ["Uruchomiono i włączono ssh.socket."])
        self.assertIn(["systemctl", "enable", "--now", "ssh.socket"], self.polecenia_dostepu)

    def test_nie_rusza_plikow_spoza_wzorca(self) -> None:
        obcy = self.sshd / "70-danaco-obcy.conf"
        obcy.write_text("X11Forwarding no\n", encoding="utf-8")
        chmura = self.sshd / "60-cloudimg-settings.conf"
        self.plik.unlink()
        self.dostep.przywroc_sshd()
        self.assertTrue(obcy.exists())
        self.assertEqual(chmura.read_text(encoding="utf-8"), "PasswordAuthentication no\n")

    def test_zgodny_stan_niczego_nie_zmienia(self) -> None:
        self.assertEqual(self.dostep.przywroc_sshd(), [])
        self.assertNotIn(["systemctl", "reload", "ssh.service"], self.polecenia_dostepu)


class TestTunelu(PodstawaDostepu):
    def setUp(self) -> None:
        super().setUp()
        self.dane_tunelu = {"port": 51820, "peery": [self.peer("10.77.0.1/32", 5000), self.peer("10.77.0.10/32", None)]}

    def odswiez_uzgodnienie(self) -> None:
        self.dane_tunelu = {"port": 51820, "peery": [self.peer("10.77.0.1/32", 2), self.peer("10.77.0.10/32", None)]}

    def test_przeladowanie_wystarcza_gdy_uzgodnienie_wraca(self) -> None:
        self.po_przeladowaniu = self.odswiez_uzgodnienie
        wykonane = self.dostep.przywroc_tunel()
        self.assertIn("przeładowanie ustawień sieci", wykonane[0])
        self.assertNotIn(["ip", "link", "del", "danaco-vrack"], self.polecenia_dostepu)
        self.assertEqual([p for p in self.polecenia_dostepu if p[0] in ("networkctl", "ip")], [["networkctl", "reload"]])

    def test_gdy_przeladowanie_nie_pomaga_interfejs_jest_tworzony_od_nowa(self) -> None:
        przeladowania: list[int] = []

        def po_przeladowaniu() -> None:
            przeladowania.append(1)
            if len(przeladowania) == 2:
                self.odswiez_uzgodnienie()

        self.po_przeladowaniu = po_przeladowaniu
        wykonane = self.dostep.przywroc_tunel()
        self.assertIn("usunięcie i ponowne utworzenie interfejsu", wykonane[0])
        sieciowe = [p for p in self.polecenia_dostepu if p[0] in ("networkctl", "ip")]
        self.assertEqual(sieciowe, [["networkctl", "reload"], ["ip", "link", "del", "danaco-vrack"], ["networkctl", "reload"]])

    def test_nie_restartuje_systemd_networkd(self) -> None:
        self.po_przeladowaniu = self.odswiez_uzgodnienie
        self.dostep.przywroc_tunel()
        self.assertFalse(any("restart" in p for p in self.polecenia_dostepu))

    def test_brak_lacznosci_po_obu_probach_to_blad_z_wyjasnieniem(self) -> None:
        self.ping_rc = 1
        with self.assertRaises(BladTunelu) as kontekst:
            self.dostep.przywroc_tunel()
        self.assertIn("nie ma uzgodnienia z serwerem danaco-server", str(kontekst.exception))

    def test_zdrowy_tunel_nie_jest_restartowany_przy_przywracaniu_calosci(self) -> None:
        self.dane_tunelu = {"port": 51820, "peery": [self.peer("10.77.0.1/32", 20), self.peer("10.77.0.10/32", None)]}
        self.assertEqual(self.dostep.przywroc_tunel(), [])
        self.assertEqual([p for p in self.polecenia_dostepu if p[0] == "networkctl"], [])

    def test_jednoczesny_restart_jest_odrzucony(self) -> None:
        self.dostep.blokada_tunelu.acquire()
        with self.assertRaises(BladDostepu):
            self.dostep.uruchom_tunel_ponownie()


class TestPrzywracaniaCalosci(PodstawaDostepu):
    def setUp(self) -> None:
        super().setUp()
        self.dostep.zapamietaj()

    def test_naprawia_tylko_roznice(self) -> None:
        self.zapisz_klucze("admin", [wiersz_klucza(1, "pc")])
        wynik = self.dostep.przywroc_wszystko()
        self.assertEqual(wynik["wiersze"], ["Konto admin: dodano klucz tech."])
        self.assertIn("1 zmiana", wynik["komunikat"])
        self.assertEqual([p for p in self.polecenia_dostepu if p[0] in ("networkctl", "ip")], [])

    def test_zgodny_dostep_nie_ma_czego_przywracac(self) -> None:
        wynik = self.dostep.przywroc_wszystko()
        self.assertEqual(wynik["wiersze"], [])
        self.assertIn("Nie było czego przywracać", wynik["komunikat"])

    def test_blad_jednego_kroku_nie_wstrzymuje_pozostalych(self) -> None:
        self.zapisz_klucze("admin", [wiersz_klucza(1, "pc")])
        (self.sshd / "40-danaco-root-sftp.conf").unlink()
        self.skladnia = (255, "Bad configuration option: Zly\n")
        with self.assertRaises(BladDostepu) as kontekst:
            self.dostep.przywroc_wszystko()
        komunikat = str(kontekst.exception)
        self.assertIn("Przywrócono część dostępu", komunikat)
        self.assertIn("dodano klucz tech", komunikat)
        self.assertIn("ustawienia SSH", komunikat)
        self.assertEqual(self.odciski("admin"), {odcisk(1), odcisk(2)})

    def test_plan_opisuje_to_co_zostanie_zmienione(self) -> None:
        self.zapisz_klucze("admin", [wiersz_klucza(1, "pc")])
        (self.sshd / "40-danaco-root-sftp.conf").unlink()
        plan = self.dostep.plan()
        self.assertEqual(plan["klucze"], ["Konto admin: dodać klucz tech."])
        self.assertEqual(plan["sshd"], ["Dodać plik ustawień sshd 40-danaco-root-sftp.conf."])
        self.assertEqual(plan["tunel"], [])


class TestAkcjiDostepu(ZasobyDostepu, PodstawaAkcji):
    def setUp(self) -> None:
        super().setUp()
        self.akcje.dostep = self.dostep
        self.dostep.zapamietaj()

    def test_sprawdzenie_tylko_odczyt_nie_przechodzi_przez_przygotowanie(self) -> None:
        self.assertEqual(self.kod_bledu(self.przygotuj, "sprawdz-dostep"), "zle-zadanie")

    def test_sprawdzenie_lokalne_i_wpis_w_dzienniku_napraw_nie_powstaje(self) -> None:
        wynik = self.akcje.sprawdz_dostep("danaco-nexus")
        self.assertEqual(wynik["serwer"], "danaco-nexus")
        self.assertEqual(wynik["wiersze"][0]["id"], "klucze")
        self.assertEqual(self.dziennik.ostatnie_akcje(10), [])

    def test_sprawdzenie_zdalne_idzie_podpisanym_poleceniem(self) -> None:
        self.sasiedzi.odpowiedzi.append({"ok": True, "komunikat": "Sprawdzono dostęp.", "szczegoly": {"serwer": "danaco-server"}})
        wynik = self.akcje.sprawdz_dostep("danaco-server")
        self.assertEqual(wynik, {"serwer": "danaco-server"})
        self.assertEqual(self.sasiedzi.wyslane[0][1], {"akcja": "sprawdz-dostep", "cel": {}, "tryb": "wykonaj"})

    def test_sprawdzenie_nieznanego_serwera(self) -> None:
        self.assertEqual(self.kod_bledu(self.akcje.sprawdz_dostep, "danaco-xyz"), "serwer-nieznany")

    def test_przywrocenie_kluczy_wymaga_slowa_klucze_i_nic_nie_zmienia_bez_niego(self) -> None:
        self.zapisz_klucze("admin", [wiersz_klucza(1, "pc")])
        przygotowanie = self.przygotuj("przywroc-klucze-ssh")
        self.assertEqual(przygotowanie["potwierdzenie_dodatkowe"]["wpisz"], "klucze")
        self.assertIn("tech", przygotowanie["szczegoly"][0]["wartosc"])
        self.assertEqual(self.kod_bledu(self.wykonaj, przygotowanie["token"], potwierdzenie="zle"), "potwierdzenie-niezgodne")
        self.assertEqual(self.odciski("admin"), {odcisk(1)})
        drugie = self.przygotuj("przywroc-klucze-ssh")
        wynik = self.wykonaj(drugie["token"], potwierdzenie="klucze")
        self.assertTrue(wynik["ok"])
        self.assertEqual(wynik["wiersze"], ["Konto admin: dodano klucz tech."])
        self.assertEqual(self.odciski("admin"), {odcisk(1), odcisk(2)})
        wpis = self.dziennik.ostatnie_akcje(1)[0]
        self.assertEqual((wpis["akcja"], wpis["wynik"]), ("przywroc-klucze-ssh", "ok"))

    def test_przywrocenie_odmawia_gdy_dostep_zgadza_sie_ze_wzorcem(self) -> None:
        self.assertEqual(self.kod_bledu(self.przygotuj, "przywroc-dostep"), "cel-niedozwolony")
        self.assertEqual(self.kod_bledu(self.przygotuj, "przywroc-klucze-ssh"), "cel-niedozwolony")

    def test_przywrocenie_bez_wzorca_odmawia_z_polskim_komunikatem(self) -> None:
        self.dostep.plik_wzorca.unlink()
        with self.assertRaises(BladAkcji) as kontekst:
            self.przygotuj("przywroc-dostep")
        self.assertEqual(kontekst.exception.kod, "cel-niedozwolony")
        self.assertIn("zapamiętaj", kontekst.exception.komunikat)

    def test_przywrocenie_calosci_pokazuje_plan_w_szczegolach(self) -> None:
        self.zapisz_klucze("admin", [wiersz_klucza(1, "pc")])
        przygotowanie = self.przygotuj("przywroc-dostep")
        self.assertEqual(przygotowanie["ryzyko"], "srednie")
        self.assertEqual([s["etykieta"] for s in przygotowanie["szczegoly"]], ["Klucze logowania"])
        self.assertIn("Obcych kluczy to nie usuwa", przygotowanie["skutek"])
        self.assertEqual(przygotowanie["potwierdzenie_dodatkowe"]["wpisz"], "klucze")

    def test_zapamietanie_wzorca_pokazuje_podglad_i_wymaga_potwierdzenia(self) -> None:
        przygotowanie = self.przygotuj("zapamietaj-wzorzec-dostepu")
        etykiety = [s["etykieta"] for s in przygotowanie["szczegoly"]]
        self.assertIn("Klucze konta root", etykiety)
        self.assertIn("Pliki ustawień SSH", etykiety)
        self.assertEqual(przygotowanie["potwierdzenie_dodatkowe"]["wpisz"], "klucze")
        self.assertIn("Poprzedni wzorzec zostanie zastąpiony.", przygotowanie["ostrzezenia"])
        wynik = self.wykonaj(przygotowanie["token"], potwierdzenie="klucze")
        self.assertIn("Wzorzec dostępu zapamiętany", wynik["komunikat"])

    def test_usuniecie_obcego_klucza_wymaga_osobnego_potwierdzenia(self) -> None:
        self.zapisz_klucze("admin", [wiersz_klucza(1, "pc"), wiersz_klucza(2, "tech", ADRESY_Z), wiersz_klucza(9, "obcy")])
        cel = {"konto": "admin", "odcisk": odcisk(9)}
        przygotowanie = self.przygotuj("usun-obcy-klucz", cel)
        self.assertEqual(przygotowanie["ryzyko"], "wysokie")
        self.assertEqual(przygotowanie["odwracalne"], "nie")
        self.assertEqual(self.kod_bledu(self.wykonaj, przygotowanie["token"], potwierdzenie=""), "potwierdzenie-niezgodne")
        self.assertIn(odcisk(9), self.odciski("admin"))
        drugie = self.przygotuj("usun-obcy-klucz", cel)
        self.wykonaj(drugie["token"], potwierdzenie="klucze")
        self.assertNotIn(odcisk(9), self.odciski("admin"))

    def test_zle_cele_usuniecia_klucza(self) -> None:
        for cel in (None, {}, {"konto": "admin"}, {"konto": "root", "odcisk": 5}, {"konto": "nikt", "odcisk": odcisk(9)},
                    {"konto": "admin", "odcisk": "SHA256:../x"}, {"konto": "admin", "odcisk": odcisk(9), "x": 1}):
            with self.subTest(cel=cel):
                self.assertEqual(self.kod_bledu(self.przygotuj, "usun-obcy-klucz", cel), "zle-zadanie")

    def test_usuniecie_klucza_ze_wzorca_jest_odrzucone_przy_przygotowaniu(self) -> None:
        self.assertEqual(self.kod_bledu(self.przygotuj, "usun-obcy-klucz", {"konto": "admin", "odcisk": odcisk(1)}), "blad-wykonania")

    def test_tunel_ponowne_uruchomienie(self) -> None:
        przygotowanie = self.przygotuj("uruchom-ponownie-tunel")
        self.assertEqual(przygotowanie["ryzyko"], "srednie")
        self.assertIsNone(przygotowanie["potwierdzenie_dodatkowe"])
        wynik = self.wykonaj(przygotowanie["token"])
        self.assertIn("Tunel danaco-vrack uruchomiony ponownie", wynik["wiersze"][0])

    def test_podpisane_polecenie_odczytu_nie_trafia_do_dziennika_napraw(self) -> None:
        with mock.patch.object(self.akcje.uwierzytelnianie, "zweryfikuj_podpis", return_value={"akcja": "sprawdz-dostep", "cel": {}, "tryb": "wykonaj", "zlecil": "danaco-nexus"}):
            wynik = self.akcje.wykonaj_podpisane("{}", "x", "10.0.0.1")
        self.assertTrue(wynik["ok"])
        self.assertEqual(wynik["szczegoly"]["serwer"], "danaco-nexus")
        self.assertEqual(self.dziennik.ostatnie_akcje(10), [])

    def test_podpisane_przygotowanie_odczytu_jest_odrzucone(self) -> None:
        with mock.patch.object(self.akcje.uwierzytelnianie, "zweryfikuj_podpis", return_value={"akcja": "sprawdz-dostep", "cel": {}, "tryb": "przygotuj", "zlecil": "danaco-nexus"}):
            self.assertEqual(self.kod_bledu(self.akcje.wykonaj_podpisane, "{}", "x", "10.0.0.1"), "zle-zadanie")

    def test_zdalne_przywrocenie_przekazuje_wiersze_wyniku(self) -> None:
        self.sasiedzi.odpowiedzi += [
            {"ok": True, "opis": "x", "skutek": "x", "ostrzezenia": [], "ryzyko": "srednie", "ryzyko_opis": "Średnie ryzyko — x", "odwracalne": "czesciowo",
             "cofniecie": "x", "szczegoly": [], "potwierdzenie_dodatkowe": {"wpisz": "klucze", "tekst": "t"}},
            {"ok": True, "komunikat": "Dostęp przywrócony (1 zmiana).", "szczegoly": {}, "wiersze": ["Konto admin: dodano klucz tech."]},
        ]
        przygotowanie = self.przygotuj("przywroc-dostep", serwer="danaco-server")
        wynik = self.wykonaj(przygotowanie["token"], potwierdzenie="klucze")
        self.assertEqual(wynik["wiersze"], ["Konto admin: dodano klucz tech."])


def _ksztalt(wartosc: Any) -> Any:
    """Struktura bez wartości: klucze słowników i kształt pierwszego elementu list (do porównania makiety z prawdziwym wynikiem)."""
    if isinstance(wartosc, dict):
        return {k: _ksztalt(v) for k, v in wartosc.items()}
    if isinstance(wartosc, list):
        return [_ksztalt(wartosc[0])] if wartosc else []
    return type(wartosc).__name__ if wartosc is not None else "None"


class TestMakietyStrony(PodstawaDostepu):
    def test_makieta_przegladarkowa_ma_ten_sam_ksztalt_co_prawdziwe_sprawdzenie(self) -> None:
        makieta = json.loads((Path(__file__).parent / "przegladarka" / "dostep-probny.json").read_text(encoding="utf-8"))
        self.dostep.zapamietaj()
        self.zapisz_klucze("admin", [wiersz_klucza(1, "pc"), wiersz_klucza(9, "obcy")])
        prawdziwe = self.dostep.sprawdz()
        wzor = makieta["roznice"]
        self.assertEqual(sorted(prawdziwe), sorted(wzor))
        for sekcja in ("klucze", "sshd", "tunel", "dyski", "claude", "wzorzec"):
            self.assertEqual(sorted(prawdziwe[sekcja]), sorted(wzor[sekcja]), sekcja)
        self.assertEqual(_ksztalt(prawdziwe["klucze"]["konta"][1]["klucze"]), _ksztalt(wzor["klucze"]["konta"][1]["klucze"]))
        self.assertEqual(_ksztalt(prawdziwe["wiersze"]), _ksztalt(wzor["wiersze"]))


class TestListyAkcji(unittest.TestCase):
    def test_akcje_dostepu_i_brak_odblokowania_claude(self) -> None:
        from danaco_diagnostic import akcje
        self.assertIn("przywroc-dostep", akcje.AKCJE)
        self.assertEqual(akcje.AKCJE_ODCZYTU, ("sprawdz-dostep",))
        self.assertNotIn("odblokuj-claude", akcje.AKCJE)


if __name__ == "__main__":
    unittest.main()
