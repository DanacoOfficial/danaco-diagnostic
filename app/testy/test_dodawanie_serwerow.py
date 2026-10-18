import json
import re
import subprocess
import time
from pathlib import Path
from typing import Any
from unittest import mock

from danaco_diagnostic import dodawanie_serwerow as modul
from danaco_diagnostic.dodawanie_serwerow import DodawanieSerwerow
from danaco_diagnostic.sasiedzi import Sasiedzi
from danaco_diagnostic.ustawienia import Ustawienia, wczytaj
from danaco_diagnostic.uwierzytelnianie import BladAkcji, Uwierzytelnianie

from .podstawa import PrzypadekZKatalogiem, ustawienia_probne

SASIAD_SERVER = {"serwer": "danaco-server", "adresy": ["http://10.77.0.1:9180"], "ssh": "danaco-server", "ssh_konto": "danaco-official"}


class FalszywePolecenia:
    """Odpowiedzi poleceń według fragmentu wywołania; każde wywołanie trafia na listę."""

    def __init__(self, odpowiedzi: dict[str, tuple[int, str]]) -> None:
        self.odpowiedzi = odpowiedzi
        self.wywolania: list[list[str]] = []

    def __call__(self, polecenie: list[str], _czas_s: float) -> tuple[int, str]:
        self.wywolania.append(polecenie)
        tekst = " ".join(polecenie)
        for fragment, odpowiedz in self.odpowiedzi.items():
            if fragment in tekst:
                return odpowiedz
        return 0, ""


class TestDodawaniaSerwerow(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.plik = self.katalog / "ustawienia.json"
        dane = {"serwer": "danaco-nexus", "wyjscie": str(self.katalog / "wyjscie"), "serwer_akcji": "danaco-nexus",
                "sasiedzi": [SASIAD_SERVER], "katalog_stanu": str(self.katalog / "stan"), "siec": {"monitoring_json": None}}
        self.plik.write_text(json.dumps(dane), encoding="utf-8")
        self.plik.chmod(0o644)
        self.ustawienia: Ustawienia = wczytaj(self.plik)
        self.zmiany: list[Ustawienia] = []

    def dodawanie(self, polecenia: FalszywePolecenia) -> DodawanieSerwerow:
        def zmien(nowe: Ustawienia) -> None:
            self.ustawienia = nowe
            self.zmiany.append(nowe)
        return DodawanieSerwerow(lambda: self.ustawienia, zmien, self.plik, Path("/instalator"), konto_ssh="danaco-official", wykonaj=polecenia, czekaj=lambda _: None)

    def czekaj_na_koniec(self, d: DodawanieSerwerow) -> dict[str, Any]:
        koniec = time.monotonic() + 5
        while time.monotonic() < koniec:
            stan = d.stan()
            if stan and stan["wynik"] != "trwa":
                return stan
            time.sleep(0.01)
        self.fail("dodawanie nie skończyło się")

    def test_pelne_dodanie_dopisuje_sasiada_do_pliku_i_uslugi(self) -> None:
        polecenia = FalszywePolecenia({"cat /run/danaco-diagnostic/stan.json": (0, json.dumps({"serwer": "danaco-backup"}))})
        d = self.dodawanie(polecenia)
        stan = d.rozpocznij({"nazwa": "danaco-backup", "adres": "51.68.10.20", "konto": "danaco-official"}, "10.77.0.10")
        self.assertEqual(stan["etap"], "dostep")
        stan = self.czekaj_na_koniec(d)
        self.assertEqual((stan["wynik"], stan["etap"]), ("ok", "gotowe"), stan)
        instalacja = next(p for p in polecenia.wywolania if p[0] == "/instalator")
        self.assertEqual(instalacja, ["/instalator", "--tylko-zdalnie", "--zdalnie", "danaco-backup=danaco-official@51.68.10.20"])
        sprawdzenie = polecenia.wywolania[0]
        self.assertIn("StrictHostKeyChecking=accept-new", sprawdzenie)
        self.assertIn("danaco-official@51.68.10.20", sprawdzenie)
        zapisane = json.loads(self.plik.read_text(encoding="utf-8"))
        self.assertEqual(zapisane["sasiedzi"][-1], {"serwer": "danaco-backup", "adresy": [], "ssh": "danaco-official@51.68.10.20", "ssh_konto": "danaco-official"})
        self.assertEqual(self.plik.stat().st_mode & 0o777, 0o644)
        self.assertEqual([s.serwer for s in self.ustawienia.sasiedzi], ["danaco-server", "danaco-backup"])

    def test_brak_dostepu_ssh_podaje_klucz_publiczny(self) -> None:
        dom = self.katalog / "dom"
        (dom / ".ssh").mkdir(parents=True)
        (dom / ".ssh" / "id_ed25519.pub").write_text("ssh-ed25519 AAAAprobny danaco-official@danaco-nexus\n", encoding="ascii")
        polecenia = FalszywePolecenia({
            " -G ": (0, "user danaco-official\nidentityfile ~/.ssh/id_rsa\nidentityfile ~/.ssh/id_ed25519\n"),
            "sudo -n true": (255, "Permission denied (publickey)."),
        })
        d = self.dodawanie(polecenia)
        with mock.patch.object(modul.pwd, "getpwnam", return_value=mock.Mock(pw_dir=str(dom))):
            d.rozpocznij({"nazwa": "danaco-backup", "adres": "backup.danaco-group.pl"}, "10.77.0.10")
            stan = self.czekaj_na_koniec(d)
        self.assertEqual((stan["wynik"], stan["kod"]), ("blad", "ssh-brak-dostepu"))
        self.assertEqual(stan["klucz_publiczny"], "ssh-ed25519 AAAAprobny danaco-official@danaco-nexus")
        self.assertFalse(any(p[0] == "/instalator" for p in polecenia.wywolania))
        self.assertEqual(self.zmiany, [])

    def test_klucz_bez_pliku_pub_wyliczony_z_prywatnego(self) -> None:
        dom = self.katalog / "dom"
        (dom / ".ssh").mkdir(parents=True)
        (dom / ".ssh" / "id_ed25519").write_text("prywatny", encoding="ascii")
        polecenia = FalszywePolecenia({
            " -G ": (0, "identityfile ~/.ssh/id_rsa\nidentityfile ~/.ssh/id_ed25519\n"),
            "ssh-keygen -y": (0, "ssh-ed25519 AAAAwyliczony\n"),
            "sudo -n true": (255, ""),
        })
        d = self.dodawanie(polecenia)
        with mock.patch.object(modul.pwd, "getpwnam", return_value=mock.Mock(pw_dir=str(dom))):
            d.rozpocznij({"nazwa": "danaco-backup", "adres": "51.68.10.20"}, "10.77.0.10")
            stan = self.czekaj_na_koniec(d)
        self.assertEqual(stan["klucz_publiczny"], "ssh-ed25519 AAAAwyliczony")
        keygen = next(p for p in polecenia.wywolania if p[0] == "ssh-keygen")
        self.assertEqual(keygen[-1], str(dom / ".ssh" / "id_ed25519"))

    def test_bledy_sprawdzenia_i_instalacji(self) -> None:
        for odpowiedzi, kod in (
            ({"sudo -n true": (3, "")}, "brak-sudo"),
            ({"sudo -n true": (5, "")}, "brak-pythona"),
            ({"/instalator": (1, "-- Wdrażam\nBŁĄD: Niepoprawna nazwa serwera: x\n")}, "instalacja-nieudana"),
            ({"cat /run": (1, "")}, "brak-stanu"),
        ):
            with self.subTest(kod=kod):
                d = self.dodawanie(FalszywePolecenia(odpowiedzi))
                with mock.patch.object(modul, "LIMIT_PIERWSZEGO_STANU_S", 0):
                    d.rozpocznij({"nazwa": "danaco-backup", "adres": "51.68.10.20"}, "10.77.0.10")
                    stan = self.czekaj_na_koniec(d)
                self.assertEqual((stan["wynik"], stan["kod"]), ("blad", kod))
                if kod == "instalacja-nieudana":
                    self.assertEqual(stan["komunikat"], "Niepoprawna nazwa serwera: x")
                self.assertEqual(self.zmiany, [])

    def test_walidacja_danych(self) -> None:
        d = self.dodawanie(FalszywePolecenia({}))
        for tresc, kod in (
            ({"nazwa": "Danaco Backup", "adres": "1.2.3.4"}, "nazwa-niepoprawna"),
            ({"nazwa": "danaco-server", "adres": "1.2.3.4"}, "nazwa-zajeta"),
            ({"nazwa": "danaco-nexus", "adres": "1.2.3.4"}, "nazwa-zajeta"),
            ({"nazwa": "danaco-backup", "adres": "1.2.3.4; rm -rf /"}, "adres-niepoprawny"),
            ({"nazwa": "danaco-backup", "adres": "-oProxyCommand=x"}, "adres-niepoprawny"),
            ({"nazwa": "danaco-backup", "adres": "1.2.3.4", "konto": "root -v"}, "konto-niepoprawne"),
            ("tekst", "dane-niepoprawne"),
        ):
            with self.subTest(tresc=tresc):
                with self.assertRaises(BladAkcji) as kontekst:
                    d.rozpocznij(tresc, "10.77.0.10")
                self.assertEqual(kontekst.exception.kod, kod)

    def test_tylko_serwer_wydajacy_polecenia(self) -> None:
        self.ustawienia = ustawienia_probne(self.katalog, serwer="danaco-server")
        with self.assertRaises(BladAkcji) as kontekst:
            self.dodawanie(FalszywePolecenia({})).rozpocznij({"nazwa": "danaco-backup", "adres": "1.2.3.4"}, "10.77.0.10")
        self.assertEqual(kontekst.exception.kod, "zrodlo-niedozwolone")

    def test_usuniecie_odinstalowuje_i_zdejmuje_z_listy(self) -> None:
        polecenia = FalszywePolecenia({})
        d = self.dodawanie(polecenia)
        for nazwa, kod in (("danaco-nexus", "serwer-nieznany"), ("brak", "serwer-nieznany")):
            with self.assertRaises(BladAkcji) as kontekst:
                d.usun({"nazwa": nazwa}, "10.77.0.10")
            self.assertEqual(kontekst.exception.kod, kod)
        d.usun({"nazwa": "danaco-server"}, "10.77.0.10")
        self.assertIn("--odinstaluj --z-katalogiem", polecenia.wywolania[-1][-1])
        self.assertEqual(polecenia.wywolania[-1][-2], "danaco-server")
        self.assertEqual(json.loads(self.plik.read_text(encoding="utf-8"))["sasiedzi"], [])
        self.assertEqual(self.ustawienia.sasiedzi, ())

    def test_odinstalowanie_szuka_pliku_ustawien_pod_obiema_nazwami_w_obu_katalogach(self) -> None:
        """Żywe ustawienia na serwerze mogą nazywać się `ustawienia.json` (pierwszeństwo) albo `settings.json`, w katalogu sekretów albo dawnym (D-11, A10-01)."""
        kandydaci = re.findall(r"u=(/etc/danaco/[^;]+\.json)", modul.POLECENIE_ODINSTALOWANIA)
        self.assertEqual(kandydaci, ["/etc/danaco/secrets/danaco-diagnostic/ustawienia.json", "/etc/danaco/secrets/danaco-diagnostic/settings.json",
                                     "/etc/danaco/danaco-diagnostic/ustawienia.json", "/etc/danaco/danaco-diagnostic/settings.json"])
        self.assertEqual(modul.POLECENIE_ODINSTALOWANIA.count('[ -e "$u" ] ||'), 3, "każdy kolejny kandydat tylko, gdy poprzedniego nie ma")

    def test_bez_konta_ssh_dodawanie_i_usuwanie_odmawiaja_przed_czymkolwiek(self) -> None:
        polecenia = FalszywePolecenia({})
        d = DodawanieSerwerow(lambda: self.ustawienia, lambda nowe: None, self.plik, Path("/instalator"), konto_ssh=lambda: None, wykonaj=polecenia, czekaj=lambda _: None)
        for wywolanie in (lambda: d.rozpocznij({"nazwa": "danaco-backup", "adres": "51.68.10.20"}, "10.77.0.10"), lambda: d.usun({"nazwa": "danaco-server"}, "10.77.0.10")):
            with self.assertRaises(BladAkcji) as kontekst:
                wywolanie()
            self.assertEqual(kontekst.exception.kod, "dodawanie-wylaczone")
        self.assertEqual(polecenia.wywolania, [])
        self.assertEqual(len(json.loads(self.plik.read_text(encoding="utf-8"))["sasiedzi"]), 1)

    def test_nieudane_odinstalowanie_zostawia_serwer_na_liscie(self) -> None:
        d = self.dodawanie(FalszywePolecenia({"--odinstaluj": (255, "")}))
        with self.assertRaises(BladAkcji) as kontekst:
            d.usun({"nazwa": "danaco-server"}, "10.77.0.10")
        self.assertEqual(kontekst.exception.kod, "odinstalowanie-nieudane")
        self.assertEqual(len(json.loads(self.plik.read_text(encoding="utf-8"))["sasiedzi"]), 1)
        polecenia = FalszywePolecenia({"--odinstaluj": (255, "")})
        self.dodawanie(polecenia).usun({"nazwa": "danaco-server", "tylko_lista": True}, "10.77.0.10")
        self.assertEqual(polecenia.wywolania, [])
        self.assertEqual(json.loads(self.plik.read_text(encoding="utf-8"))["sasiedzi"], [])


class TestAktualizacjiSasiadow(PrzypadekZKatalogiem):
    def test_dodany_i_usuniety_sasiad(self) -> None:
        stare = ustawienia_probne(self.katalog, sasiedzi=[SASIAD_SERVER])
        sasiedzi = Sasiedzi(stare, Uwierzytelnianie(stare))
        nowe = ustawienia_probne(self.katalog, sasiedzi=[{"serwer": "danaco-backup", "adresy": [], "ssh": "danaco-official@1.2.3.4", "ssh_konto": "danaco-official"}])
        sasiedzi.aktualizuj(nowe)
        self.assertIsNone(sasiedzi.stan("danaco-server"))
        self.assertIsNotNone(sasiedzi.stan("danaco-backup"))
        self.assertEqual(list(sasiedzi.informacje()), ["danaco-backup"])
        # Odpytanie usuniętego sąsiada w trakcie zmiany nie wywraca wątku; drogi HTTP i SSH są atrapami (prawdziwe czekałyby na limit połączenia — A03-36).
        with mock.patch.object(Sasiedzi, "_stan_przez_http", return_value=None), \
                mock.patch("danaco_diagnostic.sasiedzi.subprocess.run", return_value=subprocess.CompletedProcess([], 255, b"", b"")) as ssh:
            sasiedzi.odswiez(stare.sasiedzi[0])
        self.assertEqual(ssh.call_count, 1)
        self.assertIsNone(sasiedzi.stan("danaco-server"))



class TestWylaczonegoSerwera(TestDodawaniaSerwerow):
    def test_oznaczenie_i_przywrocenie(self) -> None:
        d = self.dodawanie(FalszywePolecenia({}))
        d.ustaw_wylaczony({"nazwa": "danaco-server", "wylaczony": True}, "10.77.0.10")
        self.assertTrue(json.loads(self.plik.read_text(encoding="utf-8"))["sasiedzi"][0]["wylaczony"])
        self.assertTrue(self.ustawienia.sasiad("danaco-server").wylaczony)
        d.ustaw_wylaczony({"nazwa": "danaco-server", "wylaczony": False}, "10.77.0.10")
        self.assertNotIn("wylaczony", json.loads(self.plik.read_text(encoding="utf-8"))["sasiedzi"][0])
        with self.assertRaises(BladAkcji):
            d.ustaw_wylaczony({"nazwa": "danaco-server", "wylaczony": "tak"}, "10.77.0.10")

    def test_wylaczony_nie_jest_odpytywany_i_nie_daje_alarmu(self) -> None:
        from danaco_diagnostic import stan
        u = ustawienia_probne(self.katalog, sasiedzi=[{**SASIAD_SERVER, "wylaczony": True}])
        sasiedzi = Sasiedzi(u, Uwierzytelnianie(u))
        with mock.patch.object(sasiedzi, "odswiez") as odswiez:
            sasiedzi.odswiez_wszystkich()
        odswiez.assert_not_called()
        z = stan.zbiorczy(u, {"serwer": "danaco-nexus"}, {"danaco-server": sasiedzi.stan("danaco-server")}, time.time(), True, None)
        self.assertEqual((z["serwery"]["danaco-server"]["wylaczony"], z["serwery"]["danaco-server"]["osiagalny"]), (True, False))
