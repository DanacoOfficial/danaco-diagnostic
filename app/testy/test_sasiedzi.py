import ast
import importlib
import json
import os
import pwd
import stat
import subprocess
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from danaco_diagnostic import sasiedzi as modul
from danaco_diagnostic import serwer as modul_serwera
from danaco_diagnostic.domeny import serwery as pakiet_serwery
from danaco_diagnostic.sasiedzi import Sasiedzi, ssh_jako
from danaco_diagnostic.uwierzytelnianie import BladAkcji, Uwierzytelnianie

from .podstawa import PrzypadekZKatalogiem, ustawienia_probne, zapisz_klucz
from .pomoce import srodowisko

STAN_SASIADA = {"serwer": "danaco-server", "osiagalny": True, "zebrano": "2026-10-04T08:00:00Z"}
KONTO_TESTU = pwd.getpwuid(os.getuid()).pw_name
LIMIT_SCIEZKI_GNIAZDA_B = modul._MAKS_DLUGOSC_SCIEZKI_GNIAZDA_B


def proces(returncode: int = 0, stdout: bytes = b"") -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess(args=[], returncode=returncode, stdout=stdout, stderr=b"")


def sciezka_gniazda(argv: list[str]) -> Path | None:
    opcja = next((a for a in argv if a.startswith("ControlPath=")), None)
    return None if opcja is None else Path(opcja.removeprefix("ControlPath=").strip('"').replace("%%", "%"))


class FalszywePolaczenie:
    """Udaje `ssh -N` z gniazdem sterującym: zakłada plik gniazda (chyba że `tworzy_gniazdo` = False — połączenie wciąż
    się zestawia) i działa do terminate(); ustawienie `kod` udaje samoistne zerwanie połączenia. Zamiast prawdziwego
    gniazda Unix jest zwykły plik, bo ścieżka katalogu tymczasowego testu może przekraczać limit adresu gniazda."""

    uruchomione: list["FalszywePolaczenie"] = []
    tworzy_gniazdo = True

    def __init__(self, argv: list[str], **_: object) -> None:
        self.argv = argv
        self.kod: int | None = None
        self.zakonczone_sygnalem = False
        self.gniazdo_zastane = sciezka_gniazda(argv).exists()
        if self.tworzy_gniazdo:
            sciezka_gniazda(argv).touch()
        FalszywePolaczenie.uruchomione.append(self)

    def poll(self) -> int | None:
        return self.kod

    def terminate(self) -> None:
        self.zakonczone_sygnalem = True
        self.kod = -15
        sciezka_gniazda(self.argv).unlink(missing_ok=True)

    def wait(self, _: float | None = None) -> int | None:
        return self.kod

    def kill(self) -> None:
        self.terminate()


class PodstawaSasiadow(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.enterContext(srodowisko.udawaj_root())
        zapisz_klucz(self.katalog)
        self.u = ustawienia_probne(
            self.katalog,
            sasiedzi=[{"serwer": "danaco-server", "adresy": ["http://10.77.0.1:8960"], "ssh": "danaco-server", "ssh_konto": "danaco-official"}],
        )
        self.uw = Uwierzytelnianie(self.u)
        self.sasiedzi = Sasiedzi(self.u, self.uw)
        self.sasiad = self.u.sasiedzi[0]

    def patch_run(self, side_effect=None, return_value=None) -> mock.Mock:
        zalozenie = mock.patch("danaco_diagnostic.sasiedzi.subprocess.run", side_effect=side_effect, return_value=return_value)
        podmiana = zalozenie.start()
        self.addCleanup(zalozenie.stop)
        return podmiana

    def patch_http(self, wynik) -> None:
        zalozenie = mock.patch.object(Sasiedzi, "_stan_przez_http", return_value=wynik)
        zalozenie.start()
        self.addCleanup(zalozenie.stop)


class TestBudowyPoleceniaSsh(unittest.TestCase):
    def test_setpriv_zamiast_runuser(self) -> None:
        with mock.patch("danaco_diagnostic.sasiedzi._dziala_jako_root", return_value=True):
            polecenie = ssh_jako("danaco-official", "danaco-server", "cat /run/danaco-diagnostic/stan.json")
        self.assertEqual(
            polecenie,
            ["setpriv", "--reuid", "danaco-official", "--regid", "danaco-official", "--init-groups", "ssh",
             "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", "danaco-server", "cat /run/danaco-diagnostic/stan.json"],
        )
        self.assertNotIn("runuser", polecenie)

    def test_usluga_bez_roota_zmienia_konto_przez_sudo(self) -> None:
        with mock.patch("danaco_diagnostic.sasiedzi._dziala_jako_root", return_value=False):
            polecenie = ssh_jako("danaco-official", "danaco-nexus", "ffmpeg -version")
        self.assertEqual(polecenie, ["sudo", "-n", "-u", "danaco-official", "ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5",
                                     "danaco-nexus", "ffmpeg -version"])
        self.assertNotIn("setpriv", polecenie)

    def test_konto_i_polecenie_przechodza(self) -> None:
        with mock.patch("danaco_diagnostic.sasiedzi._dziala_jako_root", return_value=True):
            polecenie = ssh_jako("obce-konto", "alias", "sudo -n /usr/local/sbin/danaco-diagnostic wykonaj-podpisane")
        self.assertEqual(polecenie[:6], ["setpriv", "--reuid", "obce-konto", "--regid", "obce-konto", "--init-groups"])
        self.assertEqual(polecenie[-2:], ["alias", "sudo -n /usr/local/sbin/danaco-diagnostic wykonaj-podpisane"])

    def test_publiczny_przelacznik_roota_idzie_za_podstawionym(self) -> None:
        """Moduły spoza `sasiedzi` wołają publiczne `dziala_jako_root`; testy podstawiają dawną nazwę i podstawienie ma działać dla obu (A03-18)."""
        for wartosc in (True, False):
            with self.subTest(root=wartosc), mock.patch("danaco_diagnostic.sasiedzi._dziala_jako_root", return_value=wartosc):
                self.assertIs(modul.dziala_jako_root(), wartosc)


class TestStanuSasiada(PodstawaSasiadow):
    def test_http_dziala_bez_siegania_po_ssh(self) -> None:
        self.patch_http((dict(STAN_SASIADA), 2.4))
        run = self.patch_run(side_effect=AssertionError("ssh nie powinno być użyte, gdy HTTP działa"))
        self.sasiedzi.odswiez(self.sasiad)
        stan = self.sasiedzi.stan("danaco-server")
        self.assertEqual((stan.osiagalny, stan.droga, stan.opoznienie_ms), (True, "wireguard", 2.4))
        self.assertIsNone(stan.powod)
        run.assert_not_called()

    def test_spadek_na_ssh_uzywa_setpriv(self) -> None:
        self.patch_http(None)
        run = self.patch_run(return_value=proces(stdout=json.dumps(STAN_SASIADA).encode("utf-8")))
        self.sasiedzi.odswiez(self.sasiad)
        stan = self.sasiedzi.stan("danaco-server")
        self.assertEqual((stan.osiagalny, stan.droga), (True, "ssh"))
        argv = run.call_args.args[0]
        self.assertEqual(argv[0], "setpriv")
        self.assertNotIn("runuser", argv)
        self.assertIn("danaco-server", argv)
        self.assertEqual(argv[-1], modul.POLECENIE_STANU_SSH)

    def test_obie_drogi_zawodza(self) -> None:
        self.patch_http(None)
        self.patch_run(return_value=proces(returncode=255))
        self.sasiedzi.odswiez(self.sasiad)
        stan = self.sasiedzi.stan("danaco-server")
        self.assertFalse(stan.osiagalny)
        self.assertEqual(stan.droga, "brak")
        self.assertIn("Brak połączenia z serwerem danaco-server", stan.powod)

    def test_ssh_z_niepasujacym_serwerem_jest_odrzucone(self) -> None:
        self.patch_http(None)
        self.patch_run(return_value=proces(stdout=json.dumps({"serwer": "ktos-inny"}).encode("utf-8")))
        self.sasiedzi.odswiez(self.sasiad)
        self.assertFalse(self.sasiedzi.stan("danaco-server").osiagalny)

    def test_ssh_pomijane_gdy_sasiad_bez_aliasu(self) -> None:
        bez_ssh = ustawienia_probne(self.katalog, sasiedzi=[{"serwer": "danaco-server", "adresy": ["http://10.77.0.1:8960"]}])
        sasiedzi = Sasiedzi(bez_ssh, self.uw)
        with mock.patch.object(Sasiedzi, "_stan_przez_http", return_value=None):
            run = self.patch_run(side_effect=AssertionError("bez aliasu ssh nie wolno uruchamiać ssh"))
            sasiedzi.odswiez(bez_ssh.sasiedzi[0])
        run.assert_not_called()
        self.assertFalse(sasiedzi.stan("danaco-server").osiagalny)

    def test_odswiez_wszystkich_przezywa_blad(self) -> None:
        self.patch_http(None)
        self.patch_run(side_effect=OSError("brak setpriv"))
        self.sasiedzi.odswiez_wszystkich()
        self.assertFalse(self.sasiedzi.stan("danaco-server").osiagalny)


class TestPrzekazaniaPolecenia(PodstawaSasiadow):
    def tresc(self) -> dict:
        return {"akcja": "zwolnij-pamiec-podreczna", "cel": {}, "tryb": "wykonaj"}

    def test_droga_ssh_uzywa_setpriv_i_zwraca_odpowiedz(self) -> None:
        zalozenie = mock.patch.object(modul, "_port_otwarty", return_value=False)
        zalozenie.start()
        self.addCleanup(zalozenie.stop)
        run = self.patch_run(return_value=proces(stdout=json.dumps({"ok": True, "komunikat": "zrobione"}).encode("utf-8")))
        odpowiedz = self.sasiedzi.wyslij_polecenie("danaco-server", self.tresc(), 30.0)
        self.assertEqual(odpowiedz, {"ok": True, "komunikat": "zrobione"})
        argv = run.call_args.args[0]
        self.assertEqual(argv[0], "setpriv")
        self.assertNotIn("runuser", argv)
        self.assertEqual(argv[-1], modul._POLECENIE_AKCJI_SSH)
        wejscie = json.loads(run.call_args.kwargs["input"].decode("utf-8"))
        self.assertEqual(set(wejscie), {"tresc", "podpis"})
        tresc = json.loads(wejscie["tresc"])
        self.assertEqual((tresc["dla"], tresc["zlecil"], tresc["akcja"]), ("danaco-server", "danaco-nexus", "zwolnij-pamiec-podreczna"), "adresat w treści podpisanej")

    def test_tresc_podpisana_ma_adresata_i_przechodzi_weryfikacje_odbiorcy(self) -> None:
        """Pole `dla` wchodzi do treści i podpisu także na drodze HTTP; odbiorca odczytuje je z treści po sprawdzeniu podpisu (A02-01, decyzja D-15)."""
        wyslane: list[tuple[bytes, dict[str, str]]] = []

        class Polaczenie:
            timeout = 0.0

            def request(self, metoda: str, sciezka: str, body: bytes = b"", headers: dict[str, str] | None = None) -> None:
                wyslane.append((body, dict(headers or {})))

            def getresponse(self) -> mock.Mock:
                return mock.Mock(status=200, read=lambda _ile: json.dumps({"ok": True, "komunikat": "zrobione"}).encode("utf-8"))

            def close(self) -> None:
                pass

        with mock.patch.object(modul, "_port_otwarty", return_value=True), mock.patch.object(modul, "_polacz", return_value=Polaczenie()):
            odpowiedz = self.sasiedzi.wyslij_polecenie("danaco-server", self.tresc(), 30.0)
        self.assertEqual(odpowiedz, {"ok": True, "komunikat": "zrobione"})
        tresc, naglowki = wyslane[0]
        self.assertEqual(json.loads(tresc)["dla"], "danaco-server")
        katalog_odbiorcy = self.katalog / "odbiorca"
        odbiorca = ustawienia_probne(katalog_odbiorcy, serwer="danaco-server", serwer_akcji="danaco-nexus", klucz_serwerow=str(self.katalog / "klucz"))
        dane = Uwierzytelnianie(odbiorca).zweryfikuj_podpis(tresc.decode("utf-8"), naglowki["X-Danaco-Diagnostic-Podpis"])
        self.assertEqual((dane["dla"], dane["zlecil"], dane["akcja"], dane["tryb"]), ("danaco-server", "danaco-nexus", "zwolnij-pamiec-podreczna", "wykonaj"))
        self.assertNotIn("dla", self.tresc(), "słownik wywołującego nie jest zmieniany")

    def test_ssh_przekroczyl_czas(self) -> None:
        zalozenie = mock.patch.object(modul, "_port_otwarty", return_value=False)
        zalozenie.start()
        self.addCleanup(zalozenie.stop)
        self.patch_run(side_effect=subprocess.TimeoutExpired(cmd="ssh", timeout=30.0))
        with self.assertRaises(BladAkcji) as kontekst:
            self.sasiedzi.wyslij_polecenie("danaco-server", self.tresc(), 30.0)
        self.assertEqual(kontekst.exception.kod, "serwer-niedostepny")

    def test_nieznany_serwer(self) -> None:
        with self.assertRaises(BladAkcji) as kontekst:
            self.sasiedzi.wyslij_polecenie("danaco-system", self.tresc(), 30.0)
        self.assertEqual(kontekst.exception.kod, "serwer-nieznany")


class TestPoleceniaPrzezGniazdo(unittest.TestCase):
    def test_polecenie_idzie_kanalem_trwalego_polaczenia(self) -> None:
        polecenie = ssh_jako("danaco-official", "danaco-server", "cat x", gniazdo=Path("/run/danaco-diagnostic/ssh-danaco-official/danaco-server"))
        self.assertEqual(polecenie[-6:], ["-o", "ControlMaster=no", "-o", 'ControlPath="/run/danaco-diagnostic/ssh-danaco-official/danaco-server"', "danaco-server", "cat x"])

    def test_procent_w_sciezce_nie_jest_rozwijany_przez_ssh(self) -> None:
        polecenie = ssh_jako("danaco-official", "alias", gniazdo=Path("/run/a%b/s"))
        self.assertIn('ControlPath="/run/a%%b/s"', polecenie)


class TestPolaczeniaTrwalego(PrzypadekZKatalogiem):
    """Bez WireGuard sąsiad jest odpytywany przez SSH co 15 s: polecenia idą kanałami jednego trwałego połączenia.

    Plik udający gniazdo sterujące i podniesiony limit długości ścieżki uniezależniają testy od długości ścieżki
    katalogu tymczasowego; sam limit sprawdza osobny test.
    """

    def setUp(self) -> None:
        super().setUp()
        self.enterContext(srodowisko.udawaj_root())
        zapisz_klucz(self.katalog)
        self.u = ustawienia_probne(
            self.katalog, sasiedzi=[{"serwer": "danaco-server", "adresy": ["http://10.77.0.1:8960"], "ssh": "danaco-server", "ssh_konto": KONTO_TESTU}],
        )
        self.sasiedzi = Sasiedzi(self.u, Uwierzytelnianie(self.u), polaczenia_trwale=True)
        self.addCleanup(self.sasiedzi.zamknij)
        self.sasiad = self.u.sasiedzi[0]
        FalszywePolaczenie.uruchomione = []
        for cel, wartosc in (
            ("danaco_diagnostic.sasiedzi.subprocess.Popen", FalszywePolaczenie),
            ("danaco_diagnostic.sasiedzi.subprocess.run", mock.Mock(return_value=proces(stdout=json.dumps(STAN_SASIADA).encode("utf-8")))),
            ("danaco_diagnostic.sasiedzi._MAKS_DLUGOSC_SCIEZKI_GNIAZDA_B", 4096),
            ("pathlib.Path.is_socket", Path.exists),
        ):
            zalozenie = mock.patch(cel, wartosc)
            zalozenie.start()
            self.addCleanup(zalozenie.stop)
        self.run = modul.subprocess.run
        self.http = mock.patch.object(Sasiedzi, "_stan_przez_http", return_value=None)
        self.http.start()
        self.addCleanup(self.http.stop)

    def test_kolejne_odpytania_ida_jednym_polaczeniem(self) -> None:
        for _ in range(3):
            self.sasiedzi.odswiez(self.sasiad)
        self.assertEqual(len(FalszywePolaczenie.uruchomione), 1)
        glowne = FalszywePolaczenie.uruchomione[0].argv
        self.assertEqual(glowne[:7], ["setpriv", "--reuid", KONTO_TESTU, "--regid", KONTO_TESTU, "--init-groups", "ssh"])
        self.assertIn("ControlMaster=yes", glowne)
        self.assertEqual(glowne[-2:], ["-N", "danaco-server"])
        gniazdo = self.u.katalog_stanu / f"ssh-{KONTO_TESTU}" / "danaco-server"
        for wywolanie in self.run.call_args_list:
            argv = wywolanie.args[0]
            self.assertIn("ControlMaster=no", argv)
            self.assertEqual(sciezka_gniazda(argv), gniazdo)
        stan = self.sasiedzi.stan("danaco-server")
        self.assertEqual((stan.osiagalny, stan.droga), (True, "ssh"))
        katalog = os.stat(gniazdo.parent)
        self.assertEqual((stat.S_IMODE(katalog.st_mode), katalog.st_uid), (0o700, os.getuid()))

    def test_przekazanie_polecenia_tez_idzie_polaczeniem(self) -> None:
        self.run.return_value = proces(stdout=json.dumps({"ok": True, "komunikat": "zrobione"}).encode("utf-8"))
        with mock.patch.object(modul, "_port_otwarty", return_value=False):
            self.sasiedzi.wyslij_polecenie("danaco-server", {"akcja": "zwolnij-pamiec-podreczna", "cel": {}, "tryb": "wykonaj"}, 30.0)
        argv = self.run.call_args.args[0]
        self.assertIn("ControlMaster=no", argv)
        self.assertEqual(argv[-1], modul._POLECENIE_AKCJI_SSH)

    def test_zerwane_polaczenie_jest_zestawiane_od_nowa(self) -> None:
        self.sasiedzi.odswiez(self.sasiad)
        FalszywePolaczenie.uruchomione[0].kod = 255
        self.sasiedzi.odswiez(self.sasiad)
        self.assertEqual(len(FalszywePolaczenie.uruchomione), 2)
        drugie = FalszywePolaczenie.uruchomione[1]
        self.assertIsNone(drugie.kod)
        self.assertFalse(drugie.gniazdo_zastane, "pozostałość gniazda po zerwanym połączeniu powinna zostać usunięta przed startem")

    def test_dzialajace_http_konczy_polaczenie_ssh(self) -> None:
        self.sasiedzi.odswiez(self.sasiad)
        self.http.stop()
        with mock.patch.object(Sasiedzi, "_stan_przez_http", return_value=(dict(STAN_SASIADA), 1.0)):
            self.sasiedzi.odswiez(self.sasiad)
        self.http.start()
        self.assertTrue(FalszywePolaczenie.uruchomione[0].zakonczone_sygnalem)
        self.assertEqual(self.sasiedzi.stan("danaco-server").droga, "wireguard")
        self.sasiedzi.odswiez(self.sasiad)
        self.assertEqual(len(FalszywePolaczenie.uruchomione), 2)

    def test_bez_polaczenia_trwalego_polecenie_idzie_osobnym_polaczeniem(self) -> None:
        with mock.patch("danaco_diagnostic.sasiedzi.subprocess.Popen", side_effect=OSError("brak setpriv")):
            self.sasiedzi.odswiez(self.sasiad)
        self.assertNotIn("ControlMaster=no", self.run.call_args.args[0])
        self.assertTrue(self.sasiedzi.stan("danaco-server").osiagalny)

    def test_polaczenie_jeszcze_zestawiane_nie_jest_przerywane(self) -> None:
        with mock.patch.object(modul, "_LIMIT_ZESTAWIENIA_POLACZENIA_SSH_S", 0.2), mock.patch.object(FalszywePolaczenie, "tworzy_gniazdo", False):
            self.sasiedzi.odswiez(self.sasiad)
            self.sasiedzi.odswiez(self.sasiad)
        self.assertEqual(len(FalszywePolaczenie.uruchomione), 1)
        self.assertFalse(FalszywePolaczenie.uruchomione[0].zakonczone_sygnalem)
        self.assertNotIn("ControlMaster=no", self.run.call_args.args[0])
        self.assertTrue(self.sasiedzi.stan("danaco-server").osiagalny)

    def test_czekanie_na_gniazdo_nie_trzyma_blokady_polaczenia(self) -> None:
        """Wątek czekający na gniazdo zestawianego połączenia (do kilku sekund) nie blokuje innych wątków pytających o gniazdo (A01-22)."""
        polaczenie = self.sasiedzi._polaczenia["danaco-server"]
        wyniki: list[Path | None] = []
        with mock.patch.object(modul, "_LIMIT_ZESTAWIENIA_POLACZENIA_SSH_S", 1.5), mock.patch.object(FalszywePolaczenie, "tworzy_gniazdo", False):
            watek = threading.Thread(target=lambda: wyniki.append(polaczenie.gniazdo_gotowe()), daemon=True)
            watek.start()
            koniec = time.monotonic() + 2.0
            while not FalszywePolaczenie.uruchomione and time.monotonic() < koniec:
                time.sleep(0.01)
            self.assertEqual(len(FalszywePolaczenie.uruchomione), 1, "połączenie zostało uruchomione")
            poczatek = time.monotonic()
            self.assertTrue(polaczenie._blokada.acquire(timeout=0.5), "blokada wolna w trakcie czekania na gniazdo")
            polaczenie._blokada.release()
            self.assertLess(time.monotonic() - poczatek, 0.5)
            self.assertIsNone(polaczenie.gniazdo_gotowe(), "drugi pytający nie czeka: połączenie wciąż się zestawia, polecenie idzie osobno")
            watek.join(3.0)
        self.assertEqual(wyniki, [None])
        self.assertEqual(len(FalszywePolaczenie.uruchomione), 1, "zestawiane połączenie nie jest przerywane ani dublowane")

    def test_zamkniecie_konczy_polaczenie_na_stale(self) -> None:
        self.sasiedzi.odswiez(self.sasiad)
        self.sasiedzi.zamknij()
        self.assertTrue(FalszywePolaczenie.uruchomione[0].zakonczone_sygnalem)
        self.sasiedzi.odswiez(self.sasiad)
        self.assertEqual(len(FalszywePolaczenie.uruchomione), 1)
        self.assertNotIn("ControlMaster=no", self.run.call_args.args[0])

    def test_za_dluga_sciezka_gniazda_daje_osobne_polaczenia(self) -> None:
        dlugi = self.katalog / ("k" * 60)
        u = ustawienia_probne(
            self.katalog, katalog_stanu=str(dlugi),
            sasiedzi=[{"serwer": "danaco-server", "adresy": ["http://10.77.0.1:8960"], "ssh": "danaco-server", "ssh_konto": KONTO_TESTU}],
        )
        sasiedzi = Sasiedzi(u, Uwierzytelnianie(u), polaczenia_trwale=True)
        with mock.patch("danaco_diagnostic.sasiedzi.dziennik") as dziennik, mock.patch("danaco_diagnostic.sasiedzi._MAKS_DLUGOSC_SCIEZKI_GNIAZDA_B", LIMIT_SCIEZKI_GNIAZDA_B):
            sasiedzi.odswiez(u.sasiedzi[0])
        self.assertEqual(FalszywePolaczenie.uruchomione, [])
        self.assertNotIn("ControlMaster=no", self.run.call_args.args[0])
        self.assertTrue(sasiedzi.stan("danaco-server").osiagalny)
        self.assertIn("za długa", str(dziennik.blad_zrodla.call_args.args[1]))

    def test_bez_wlaczenia_nie_ma_polaczenia_trwalego(self) -> None:
        sasiedzi = Sasiedzi(self.u, Uwierzytelnianie(self.u))
        sasiedzi.odswiez(self.sasiad)
        self.assertEqual(FalszywePolaczenie.uruchomione, [])
        self.assertNotIn("ControlMaster=no", self.run.call_args.args[0])



class TestPublicznychNazw(unittest.TestCase):
    """Publiczne zostaje tylko to, co importują inne moduły (opis w nagłówku modułu); reszta ma nazwy z podkreśleniem."""

    PUBLICZNE = {"Sasiedzi", "StanSasiada", "ssh_do", "ssh_jako", "jako_konto", "dziala_jako_root", "POLECENIE_STANU_SSH"}
    # Alias do fali 3: `test_usluga` łata `sasiedzi.PolaczenieSsh.zamknij`.
    ALIASY = {"PolaczenieSsh"}

    def nazwy_modulu(self) -> set[str]:
        nazwy: set[str] = set()
        for wezel in ast.parse(Path(modul.__file__).read_text(encoding="utf-8")).body:
            if isinstance(wezel, (ast.FunctionDef, ast.ClassDef)):
                nazwy.add(wezel.name)
            elif isinstance(wezel, ast.Assign):
                nazwy.update(c.id for c in wezel.targets if isinstance(c, ast.Name))
        return {n for n in nazwy if not n.startswith("_")}

    def test_publiczne_sa_tylko_te_z_opisu_modulu(self) -> None:
        self.assertEqual(self.nazwy_modulu(), self.PUBLICZNE | self.ALIASY)
        for nazwa in self.PUBLICZNE:
            with self.subTest(nazwa=nazwa):
                self.assertIn(f"`{nazwa}`", modul.__doc__)

    def test_alias_polaczenia_to_ta_sama_klasa(self) -> None:
        self.assertIs(modul.PolaczenieSsh, modul._PolaczenieSsh)

    def test_publiczne_nazwy_maja_importerow_poza_modulem(self) -> None:
        """`ssh_do` wołają adaptery przez wykonawcę zdalnego, `ssh_jako` połączenia i dodawanie serwerów, `StanSasiada` stan zbiorczy."""
        from danaco_diagnostic.domeny.serwery import dodawanie_serwerow, polaczenia, zdalne
        self.assertIs(zdalne.ssh_do, modul.ssh_do)
        self.assertIs(dodawanie_serwerow.ssh_jako, modul.ssh_jako)
        self.assertIs(dodawanie_serwerow.POLECENIE_STANU_SSH, modul.POLECENIE_STANU_SSH)
        self.assertIs(polaczenia.ssh_jako, modul.ssh_jako)


class TestPakietuSerwery(unittest.TestCase):
    """Pakiet domeny serwerów (`domeny/serwery/`): kody błędów zgodne z HTTP, wykaz modułów i aliasy dawnych ścieżek (etap 1 migracji)."""

    ALIASY = {
        "sasiedzi": "domeny.serwery.sasiedzi", "dodawanie_serwerow": "domeny.serwery.dodawanie_serwerow", "polaczenia": "domeny.serwery.polaczenia",
        "dostep_tunel": "domeny.serwery.dostep_tunel",
        # Adaptery nad sąsiadami przeniesione do katalogów swoich domen (właściciele katalogów: W05, W10, W06).
        "pliki_serwerow": "domeny.pliki.serwerow", "poczta_serwerow": "domeny.poczta.serwerow", "zadania_szczegoly": "domeny.zarzadzanie.zadania_szczegoly",
    }

    def test_kody_bledow_domeny_sa_w_tablicy_statusow_http(self) -> None:
        for kod, status in pakiet_serwery.KODY_BLEDOW.items():
            with self.subTest(kod=kod):
                self.assertEqual(modul_serwera.STATUSY_BLEDOW[kod], status)

    def test_wykaz_modulow_wskazuje_istniejace_moduly(self) -> None:
        for nazwa in pakiet_serwery.__all__:
            with self.subTest(modul=nazwa):
                importlib.import_module(f"danaco_diagnostic.domeny.serwery.{nazwa}")
        self.assertEqual(pakiet_serwery.__all__, sorted(pakiet_serwery.__all__))

    def test_dawne_sciezki_sa_tym_samym_modulem(self) -> None:
        for stara, nowa in self.ALIASY.items():
            with self.subTest(modul=stara):
                dawny = importlib.import_module(f"danaco_diagnostic.{stara}")
                self.assertIs(dawny, importlib.import_module(f"danaco_diagnostic.{nowa}"))
                self.assertEqual(dawny.__name__, f"danaco_diagnostic.{nowa}")
        # Podstawienie przez dawną ścieżkę trafia do prawdziwego modułu (tak robią testy: `mock.patch("danaco_diagnostic.sasiedzi._dziala_jako_root")`).
        from danaco_diagnostic.domeny.serwery import sasiedzi as nowe
        self.assertIs(modul.dziala_jako_root, nowe.dziala_jako_root)


if __name__ == "__main__":
    unittest.main()
