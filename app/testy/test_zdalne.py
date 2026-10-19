"""Wykonawca zdalny (`domeny/serwery/zdalne.py`): polecenia lokalne (`systemd-run`) i zdalne (`ssh … sudo -n`), parametry na wejściu, tłumaczenie kodów wyjścia
na `BladAkcji`, ponawianie odczytów, uruchomienie jednorazowe, strumienie oraz operacje jednego podpolecenia z tokenami pobrań."""

import ast
import io
import json
import shlex
import subprocess
import sys
import threading
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from danaco_diagnostic.domeny.odwiedziny.usluga import Odwiedziny
from danaco_diagnostic.domeny.serwery import zdalne
from danaco_diagnostic.domeny.serwery.zdalne import OperacjeSerwerow, Pobranie, UstawienieWykonawcy, WykonawcaZdalny, Wynik
from danaco_diagnostic.kontekst import SRODOWISKO_POLECEN
from danaco_diagnostic.poza_sandbox import POLECENIE_POZA_SANDBOX
from danaco_diagnostic.uwierzytelnianie import BladAkcji

from .podstawa import FalszywyZegar, PrzypadekZKatalogiem, ustawienia_probne

KORZEN_PAKIETU = Path(zdalne.__file__).parents[2]
SASIEDZI = [
    {"serwer": "danaco-web", "adresy": [], "ssh": "danaco-official@137.74.41.149", "ssh_konto": "danaco-official"},
    {"serwer": "danaco-wylaczony", "adresy": [], "ssh": "danaco-official@x", "ssh_konto": "danaco-official", "wylaczony": True},
    {"serwer": "bez-ssh", "adresy": ["http://10.77.0.9:8960"]},
]


def proces(kod: int = 0, wyjscie: bytes = b"{}", bledy: bytes = b"") -> mock.Mock:
    """Udaje proces z `subprocess.Popen`: `communicate` zwraca podane wyjście."""
    wynik = mock.Mock(returncode=kod)
    wynik.communicate.return_value = (wyjscie, bledy)
    return wynik


class PodstawaWykonawcy(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.ustawienia = ustawienia_probne(self.katalog, sasiedzi=SASIEDZI)
        self.fabryka = mock.Mock(return_value=proces())
        self.uruchomienia = mock.Mock(return_value=subprocess.CompletedProcess([], 0, stdout=b"{}", stderr=b""))
        self.wykonawca = WykonawcaZdalny(lambda: self.ustawienia, uruchom_proces=self.fabryka, uruchom_polecenie=self.uruchomienia)


class TestPolecenia(PodstawaWykonawcy):
    def test_polecenie_lokalne_idzie_przez_systemd_run_poza_sandboxem(self) -> None:
        polecenie = self.wykonawca.polecenie("danaco-nexus", "pliki", ["lista", "-"])
        self.assertEqual(polecenie, [*zdalne.URUCHOM_POZA_SANDBOX, "--description=danaco-diagnostic-pliki", zdalne.NAKLADKA, "pliki", "lista", "-"])
        self.assertEqual(polecenie[:6], ["systemd-run", "--quiet", "--pipe", "--wait", "--collect", "--service-type=exec"])

    def test_opis_jednostki_i_limit_zycia_tylko_na_tym_serwerze(self) -> None:
        polecenie = self.wykonawca.polecenie("danaco-nexus", "pliki", ["kopiuj", "-"], opis="inny", limit_jednostki_s=1900.4)
        self.assertEqual(polecenie[6:9], ["--description=danaco-diagnostic-inny", "--property=RuntimeMaxSec=1900", zdalne.NAKLADKA])
        self.assertIn("--property=RuntimeMaxSec=1", self.wykonawca.polecenie("danaco-nexus", "pliki", ["x", "-"], limit_jednostki_s=0.2))
        zdalnie = " ".join(self.wykonawca.polecenie("danaco-web", "pliki", ["kopiuj", "-"], limit_jednostki_s=1900))
        self.assertNotIn("RuntimeMaxSec", zdalnie)

    def test_polecenie_zdalne_idzie_przez_ssh_i_sudo_bez_danych_w_argumentach(self) -> None:
        polecenie = self.wykonawca.polecenie("danaco-web", "poczta", ["przeglad", "-"])
        self.assertEqual(polecenie[-2], "danaco-official@137.74.41.149")
        self.assertEqual(shlex.split(polecenie[-1]), ["sudo", "-n", "/usr/local/sbin/danaco-diagnostic", "poczta", "przeglad", "-"])
        self.assertIn("ConnectTimeout=5", polecenie)

    def test_podstawiony_program_widac_w_poleceniach(self) -> None:
        self.wykonawca.program_lokalny = ["/usr/bin/env", "PYTHONPATH=/a", "python3"]
        self.wykonawca.program_zdalny = ["/usr/bin/env", "PYTHONPATH=/b", "python3"]
        lokalne = self.wykonawca.polecenie("danaco-nexus", "pliki", ["lista", "-"])
        self.assertEqual(lokalne[-6:], ["/usr/bin/env", "PYTHONPATH=/a", "python3", "pliki", "lista", "-"])
        zdalne_polecenie = shlex.split(self.wykonawca.polecenie("danaco-web", "pliki", ["lista", "-"])[-1])
        self.assertEqual(zdalne_polecenie, ["sudo", "-n", "/usr/bin/env", "PYTHONPATH=/b", "python3", "pliki", "lista", "-"])

    def test_nieznany_serwer_i_serwer_bez_ssh_to_odmowa(self) -> None:
        for serwer in ("obcy", "bez-ssh"):
            with self.subTest(serwer=serwer), self.assertRaises(BladAkcji) as kontekst:
                self.wykonawca.polecenie(serwer, "pliki", ["lista", "-"])
            self.assertEqual((kontekst.exception.kod, kontekst.exception.komunikat), ("serwer-nieznany", f"Serwera {serwer} nie ma na liście."))

    def test_wylaczony_serwer_jest_odrzucany_tylko_na_zadanie(self) -> None:
        self.assertEqual(self.wykonawca.polecenie("danaco-wylaczony", "pliki", ["lista", "-"])[-2], "danaco-official@x")
        with self.assertRaises(BladAkcji) as kontekst:
            self.wykonawca.polecenie("danaco-wylaczony", "zadania-szczegoly", ["{}"], bez_wylaczonych=True)
        self.assertEqual((kontekst.exception.kod, kontekst.exception.komunikat), ("serwer-nieznany", "Serwera danaco-wylaczony nie ma na liście albo jest wyłączony."))

    def test_polecenie_poza_sandboxem_ma_jedno_zrodlo(self) -> None:
        """Wspólna część poleceń `systemd-run` pochodzi z `wspolne/poza_sandbox.py`; bez `LC_ALL=C` i bez stałego opisu zarządzania (opis ustawia grupa)."""
        self.assertEqual(zdalne.URUCHOM_POZA_SANDBOX, POLECENIE_POZA_SANDBOX[:6])
        self.assertEqual(zdalne.URUCHOM_POZA_SANDBOX, ("systemd-run", "--quiet", "--pipe", "--wait", "--collect", "--service-type=exec"))
        self.assertTrue(all(not a.startswith(("--setenv=", "--description=")) for a in zdalne.URUCHOM_POZA_SANDBOX))


class TestProcesuIWywolaniaJson(PodstawaWykonawcy):
    def json(self, **opcje: Any) -> dict[str, Any]:
        return self.wykonawca.json("danaco-web", "pliki", ["lista", "-"], {"sciezka": "/x"}, zrodlo="pliki-lista", **opcje)

    def test_parametry_ida_jako_pierwszy_wiersz_wejscia_w_czystym_ascii(self) -> None:
        wynik = proces(wyjscie=b'{"ok": true}')
        self.fabryka.return_value = wynik
        self.assertEqual(self.wykonawca.json("danaco-web", "pliki", ["zapisz", "-"], {"nazwa": "zażółć \udcff"}, b"TRESC", 7), {"ok": True})
        argumenty, opcje = self.fabryka.call_args
        self.assertEqual((opcje["stdin"], opcje["stdout"], opcje["stderr"], opcje["env"]), (subprocess.PIPE, subprocess.PIPE, subprocess.PIPE, SRODOWISKO_POLECEN))
        zapisane = b"".join(c.args[0] for c in wynik.stdin.write.call_args_list)
        self.assertTrue(zapisane.endswith(b"\n"))
        self.assertEqual(json.loads(zapisane.decode("ascii"))["nazwa"], "zażółć \udcff")
        self.assertNotIn("TRESC", " ".join(argumenty[0]))
        wynik.communicate.assert_called_once_with(b"TRESC", timeout=7)

    def test_bez_danych_wejscie_jest_puste_a_czas_domyslny_to_limit_operacji(self) -> None:
        wynik = proces()
        self.fabryka.return_value = wynik
        self.json()
        wynik.communicate.assert_called_once_with(b"", timeout=120)
        self.assertEqual(zdalne.LIMIT_OPERACJI_S, 120)  # ten sam domyślny czas co przed wydzieleniem wykonawcy

    def test_odpowiedz_musi_byc_obiektem_json(self) -> None:
        for wyjscie in (b"nie json", b"[1]", b"", b"null"):
            self.fabryka.return_value = proces(wyjscie=wyjscie)
            with self.subTest(wyjscie=wyjscie), self.assertRaises(BladAkcji) as kontekst:
                self.json()
            self.assertEqual((kontekst.exception.kod, kontekst.exception.komunikat), ("blad-wykonania", "Serwer danaco-web zwrócił niepoprawną odpowiedź."))

    def test_przekroczony_czas_zabija_proces(self) -> None:
        wynik = proces()
        wynik.communicate.side_effect = [subprocess.TimeoutExpired("ssh", 5), (b"", b"")]
        self.fabryka.return_value = wynik
        with self.assertRaises(BladAkcji) as kontekst:
            self.json(czas_s=5)
        self.assertEqual((kontekst.exception.kod, kontekst.exception.komunikat), ("blad-wykonania", "Serwer danaco-web nie odpowiedział na czas."))
        wynik.kill.assert_called_once_with()
        self.assertEqual(wynik.communicate.call_count, 2)

    def test_limit_jednostki_trafia_do_polecenia_tego_serwera(self) -> None:
        self.wykonawca.json("danaco-nexus", "pliki", ["kopiuj", "-"], {}, czas_s=1900, limit_jednostki_s=1900)
        self.assertIn("--property=RuntimeMaxSec=1900", self.fabryka.call_args.args[0])

    def test_odmowa_programu_przechodzi_z_kodem_i_komunikatem(self) -> None:
        self.fabryka.return_value = proces(kod=2, wyjscie=b"", bledy=json.dumps({"kod": "nie-ma", "komunikat": "Nie ma /x."}).encode())
        with self.assertRaises(BladAkcji) as kontekst:
            self.json()
        self.assertEqual((kontekst.exception.kod, kontekst.exception.komunikat), ("nie-ma", "Nie ma /x."))

    def test_starsza_wersja_programu_nie_zna_nowej_operacji(self) -> None:
        argparse = b"danaco-diagnostic pliki: error: argument operacja: invalid choice: 'przenies' (choose from lista, tekst)\n"
        self.fabryka.return_value = proces(kod=2, wyjscie=b"", bledy=argparse)
        with self.assertRaises(BladAkcji) as kontekst:
            self.json()
        self.assertEqual((kontekst.exception.kod, kontekst.exception.komunikat),
                         ("program-przestarzaly", "Na serwerze danaco-web jest starsza wersja programu, która nie zna tej operacji."))

    def test_kody_wyjscia_spoza_umowy(self) -> None:
        za_duza_odmowa = json.dumps({"kod": "nie-ma", "komunikat": "x" * zdalne.MAKS_BLAD_B}).encode()  # poprawny JSON, ale dłuższy niż umowa (4096 B)
        for kod, bledy, oczekiwany in ((255, b"", "serwer-niedostepny"), (1, b"Traceback", "blad-wykonania"), (2, b"Traceback ... ValueError", "blad-wykonania"),
                                       (2, b"x" * 5000 + b"invalid choice", "blad-wykonania"), (2, za_duza_odmowa, "blad-wykonania")):
            self.fabryka.return_value = proces(kod=kod, wyjscie=b"", bledy=bledy)
            with self.subTest(kod=kod, bledy=bledy[:12]), self.assertRaises(BladAkcji) as kontekst:
                self.json()
            self.assertEqual(kontekst.exception.kod, oczekiwany)

    def test_blad_programu_idzie_do_dziennika_z_koncem_stderr_bez_sekretow(self) -> None:
        self.fabryka.return_value = proces(kod=1, wyjscie=b"", bledy=b"Traceback\nValueError: haslo=SuperTajneHaslo-123\n")
        with mock.patch.object(zdalne, "dziennik") as dziennik, self.assertRaises(BladAkcji):
            self.json()
        zrodlo, blad = dziennik.blad_zrodla.call_args.args
        self.assertEqual(zrodlo, "pliki-lista")
        self.assertIn("kodem 1", str(blad))
        self.assertIn("ValueError", str(blad))
        self.assertNotIn("SuperTajneHaslo-123", str(blad))

    def test_odmowa_i_brak_lacznosci_nie_zasmiecaja_dziennika(self) -> None:
        for kod, bledy in ((2, json.dumps({"kod": "x", "komunikat": "y"}).encode()), (255, b"")):
            self.fabryka.return_value = proces(kod=kod, wyjscie=b"", bledy=bledy)
            with self.subTest(kod=kod), mock.patch.object(zdalne, "dziennik") as dziennik, self.assertRaises(BladAkcji):
                self.json()
            dziennik.blad_zrodla.assert_not_called()

    def test_bez_nazwy_zrodla_nic_nie_trafia_do_dziennika(self) -> None:
        self.fabryka.return_value = proces(kod=1, wyjscie=b"", bledy=b"x")
        with mock.patch.object(zdalne, "dziennik") as dziennik, self.assertRaises(BladAkcji) as kontekst:
            self.wykonawca.json("danaco-web", "pliki", ["lista", "-"], {})
        self.assertEqual(kontekst.exception.komunikat, "Operacja na serwerze danaco-web nie powiodła się.")
        dziennik.blad_zrodla.assert_not_called()

    def test_odczyt_ponawia_raz_po_zerwanym_polaczeniu(self) -> None:
        zerwany, dobry = proces(kod=255, wyjscie=b"", bledy=b""), proces(wyjscie=b'{"foldery": []}')
        self.fabryka.side_effect = [zerwany, dobry]
        self.assertEqual(self.wykonawca.odczyt("danaco-web", "poczta", ["foldery", "-"], {}), {"foldery": []})
        self.assertEqual(self.fabryka.call_count, 2)

    def test_odczyt_nie_ponawia_innych_bledow_a_drugie_zerwanie_konczy_sie_bledem(self) -> None:
        self.fabryka.side_effect = [proces(kod=2, wyjscie=b"", bledy=json.dumps({"kod": "a", "komunikat": "b"}).encode())]
        with self.assertRaises(BladAkcji) as kontekst:
            self.wykonawca.odczyt("danaco-web", "poczta", ["foldery", "-"], {})
        self.assertEqual((kontekst.exception.kod, self.fabryka.call_count), ("a", 1))
        self.fabryka.reset_mock()
        self.fabryka.side_effect = [proces(kod=255, wyjscie=b"", bledy=b"") for _ in range(3)]
        with self.assertRaises(BladAkcji) as kontekst:
            self.wykonawca.odczyt("danaco-web", "poczta", ["foldery", "-"], {})
        self.assertEqual((kontekst.exception.kod, self.fabryka.call_count), ("serwer-niedostepny", 2))

    def test_json_nie_ponawia_nawet_po_zerwaniu(self) -> None:
        self.fabryka.side_effect = [proces(kod=255, wyjscie=b"", bledy=b""), proces()]
        with self.assertRaises(BladAkcji):
            self.json()
        self.assertEqual(self.fabryka.call_count, 1)


class TestUruchomieniaJednorazowego(PodstawaWykonawcy):
    def test_wynik_niesie_kod_i_oba_strumienie(self) -> None:
        self.uruchomienia.return_value = subprocess.CompletedProcess([], 3, stdout=b"a", stderr=b"b")
        wynik = self.wykonawca.uruchom("danaco-web", "zadania-szczegoly", ['{"zadanie": "x.timer"}'], limit_s=60.0)
        self.assertEqual(wynik, Wynik(3, b"a", b"b"))

    def test_polecenie_i_opcje_uruchomienia(self) -> None:
        self.wykonawca.uruchom("danaco-web", "zadania-szczegoly", ['{"zadanie": "x.timer"}'], limit_s=60.0)
        argv, opcje = self.uruchomienia.call_args
        self.assertEqual(shlex.split(argv[0][-1])[3:], ["zadania-szczegoly", '{"zadanie": "x.timer"}'])
        self.assertEqual(opcje, {"capture_output": True, "timeout": 60.0, "env": SRODOWISKO_POLECEN, "check": False, "stdin": subprocess.DEVNULL})

    def test_wejscie_idzie_jako_cala_tresc_standardowego_wejscia(self) -> None:
        self.wykonawca.uruchom("danaco-web", "odwiedziny", ["wizyty", "-"], wejscie=b'{"q": "a\'b"}\n', limit_s=45)
        argv, opcje = self.uruchomienia.call_args
        self.assertEqual(opcje["input"], b'{"q": "a\'b"}\n')
        self.assertNotIn("stdin", opcje)
        self.assertNotIn("a'b", " ".join(argv[0]))

    def test_domyslnie_uzywa_subprocess_run_rozwiazanego_w_chwili_wywolania(self) -> None:
        wykonawca = WykonawcaZdalny(lambda: self.ustawienia)
        with mock.patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0, stdout=b"x", stderr=b"")) as uruchom:
            self.assertEqual(wykonawca.uruchom("danaco-web", "odwiedziny", ["przeglad", "-"], limit_s=45).stdout, b"x")
        self.assertEqual(uruchom.call_args.args[0][-2], "danaco-official@137.74.41.149")

    def test_przekroczony_czas_to_blad_z_podanym_kodem(self) -> None:
        self.uruchomienia.side_effect = subprocess.TimeoutExpired("ssh", 45)
        for opcje, kod in (({}, "blad-wykonania"), ({"kod_przekroczenia": "serwer-niedostepny"}, "serwer-niedostepny")):
            with self.subTest(opcje=opcje), self.assertRaises(BladAkcji) as kontekst:
                self.wykonawca.uruchom("danaco-web", "odwiedziny", ["przeglad", "-"], limit_s=45, **opcje)
            self.assertEqual((kontekst.exception.kod, kontekst.exception.komunikat), (kod, "Serwer danaco-web nie odpowiedział na czas."))

    def test_niemozliwosc_uruchomienia_to_serwer_niedostepny(self) -> None:
        self.uruchomienia.side_effect = OSError("brak ssh")
        with self.assertRaises(BladAkcji) as kontekst:
            self.wykonawca.uruchom("danaco-web", "odwiedziny", ["przeglad", "-"], limit_s=45)
        self.assertEqual((kontekst.exception.kod, kontekst.exception.komunikat), ("serwer-niedostepny", "Nie udało się połączyć z serwerem danaco-web przez SSH."))
        with self.assertRaises(BladAkcji) as kontekst:
            self.wykonawca.uruchom("danaco-nexus", "odwiedziny", ["przeglad", "-"], limit_s=45)
        self.assertEqual(kontekst.exception.komunikat, "Nie udało się uruchomić polecenia na tym serwerze.")

    def test_nieznany_serwer_nie_uruchamia_niczego(self) -> None:
        with self.assertRaises(BladAkcji) as kontekst:
            self.wykonawca.uruchom("obcy", "odwiedziny", ["przeglad", "-"], limit_s=45)
        self.assertEqual(kontekst.exception.kod, "serwer-nieznany")
        self.uruchomienia.assert_not_called()

    def test_uruchom_polecenie_nie_tlumaczy_wyjatkow(self) -> None:
        self.uruchomienia.side_effect = subprocess.TimeoutExpired("ssh", 3)
        with self.assertRaises(subprocess.TimeoutExpired):
            zdalne.uruchom_polecenie(["ssh", "x"], None, 3, self.uruchomienia)

    def test_polecenie_ssh_sasiada_ze_stalym_poleceniem_bez_sudo(self) -> None:
        polecenie = zdalne.polecenie_ssh(self.ustawienia.sasiad("danaco-web"), "command -v ffmpeg")
        self.assertEqual(polecenie[-2:], ["danaco-official@137.74.41.149", "command -v ffmpeg"])
        self.assertNotIn("sudo -n", polecenie[-1])


SKRYPT_WYSYLANIA = (
    "import json, sys\n"
    "parametry = json.loads(sys.stdin.buffer.readline())\n"
    "dane = sys.stdin.buffer.read()\n"
    "print(json.dumps({'parametry': parametry, 'bajty': len(dane), 'poczatek': dane[:4].decode()}))\n"
)


def program_probny(skrypt: str):
    """Fabryka procesu uruchamiająca prawdziwy interpreter z `skrypt` zamiast polecenia wykonawcy. Proces, który nie skończy się w 10 s (czeka na
    wiersz parametrów albo koniec wejścia, którego wykonawca nie dostarczył), jest zabijany: błąd wykonawcy daje niezaliczony test, nie zawieszenie."""

    def uruchom(_polecenie: list[str], **opcje: Any) -> subprocess.Popen:
        proces = subprocess.Popen([sys.executable, "-c", skrypt], **opcje)
        stroz = threading.Timer(10, proces.kill)
        stroz.daemon = True
        stroz.start()
        return proces

    return uruchom


class TestStrumieni(PodstawaWykonawcy):
    def wykonawca_z_programem(self, skrypt: str) -> WykonawcaZdalny:
        return WykonawcaZdalny(lambda: self.ustawienia, uruchom_proces=program_probny(skrypt))

    def wyslij(self, wykonawca: WykonawcaZdalny, dane: Any, rozmiar: int, czas_s: float = 10, maks_b: int = 100) -> dict[str, Any]:
        return wykonawca.wyslij("danaco-nexus", "pliki", ["wyslij", "-"], {"nazwa": "a.bin"}, dane, rozmiar, czas_s, zrodlo="pliki-wyslij", maks_b=maks_b)

    def test_wyslanie_przekazuje_dokladnie_zadana_liczbe_bajtow_po_parametrach(self) -> None:
        wynik = self.wyslij(self.wykonawca_z_programem(SKRYPT_WYSYLANIA), io.BytesIO(b"abcdefgh"), 6)
        self.assertEqual(wynik, {"parametry": {"nazwa": "a.bin"}, "bajty": 6, "poczatek": "abcd"})

    def test_rozmiar_spoza_zakresu_to_za_duzy_plik_i_nic_sie_nie_uruchamia(self) -> None:
        for rozmiar in (-1, 4 * 1000 ** 3 + 1):
            with self.subTest(rozmiar=rozmiar), self.assertRaises(BladAkcji) as kontekst:
                self.wyslij(self.wykonawca, io.BytesIO(b""), rozmiar, maks_b=4 * 1000 ** 3)
            self.assertEqual((kontekst.exception.kod, kontekst.exception.komunikat), ("za-duzy", "Plik jest za duży (limit 4 GB)."))
        self.fabryka.assert_not_called()

    def test_zrodlo_krotsze_niz_zapowiedziano_to_przerwane_wysylanie(self) -> None:
        with self.assertRaises(BladAkcji) as kontekst:
            self.wyslij(self.wykonawca_z_programem(SKRYPT_WYSYLANIA), io.BytesIO(b"abc"), 10)
        self.assertEqual(kontekst.exception.kod, "przerwane")

    def test_blad_odczytu_zrodla_zabija_proces_i_daje_przerwane(self) -> None:
        class Zrodlo:
            def read(self, _ile: int) -> bytes:
                raise OSError("koniec czasu gniazda")

        with self.assertRaises(BladAkcji) as kontekst:
            self.wyslij(self.wykonawca_z_programem("import sys; sys.stdin.buffer.read()"), Zrodlo(), 10)
        self.assertEqual(kontekst.exception.kod, "przerwane")

    def test_odmowa_programu_przy_wysylaniu(self) -> None:
        skrypt = "import sys; sys.stdin.buffer.read(); sys.stderr.write('{\"kod\": \"istnieje\", \"komunikat\": \"Plik istnieje.\"}'); sys.exit(2)"
        with self.assertRaises(BladAkcji) as kontekst:
            self.wyslij(self.wykonawca_z_programem(skrypt), io.BytesIO(b"abc"), 3)
        self.assertEqual((kontekst.exception.kod, kontekst.exception.komunikat), ("istnieje", "Plik istnieje."))

    def test_program_bez_odpowiedzi_w_terminie_jest_zabijany(self) -> None:
        with self.assertRaises(BladAkcji) as kontekst:
            self.wyslij(self.wykonawca_z_programem("import sys, time; sys.stdin.buffer.read(); time.sleep(30)"), io.BytesIO(b"abc"), 3, czas_s=0.3)
        self.assertEqual((kontekst.exception.kod, kontekst.exception.komunikat), ("blad-wykonania", "Serwer danaco-nexus nie odpowiedział na czas."))

    def test_niepoprawna_odpowiedz_po_wyslaniu(self) -> None:
        with self.assertRaises(BladAkcji) as kontekst:
            self.wyslij(self.wykonawca_z_programem("import sys; sys.stdin.buffer.read(); print('nie json')"), io.BytesIO(b"abc"), 3)
        self.assertEqual(kontekst.exception.kod, "blad-wykonania")

    def test_otwarcie_strumienia_zwraca_naglowek_i_proces_do_czytania(self) -> None:
        skrypt = "import sys; sys.stdin.buffer.readline(); sys.stdout.write('{\"nazwa\": \"a.txt\", \"rozmiar\": 5}\\n'); sys.stdout.write('dane!')"
        proces_pobierania, naglowek = self.wykonawca_z_programem(skrypt).otworz_strumien("danaco-nexus", "pliki", ["pobierz", "-"], {"sciezka": "/a"}, zrodlo="pliki-pobierz")
        self.addCleanup(zdalne.zamknij_wyjscia, proces_pobierania)
        self.assertTrue(proces_pobierania.stdin.closed)  # program czyta wejście do końca, więc bez zamknięcia czekałby w nieskończoność
        self.assertEqual(naglowek, {"nazwa": "a.txt", "rozmiar": 5})
        self.assertEqual(proces_pobierania.stdout.read(), b"dane!")
        proces_pobierania.wait()

    def test_brak_naglowka_to_odmowa_programu_a_potoki_sa_zamkniete(self) -> None:
        skrypt = "import sys; sys.stdin.buffer.readline(); sys.stderr.write('{\"kod\": \"nie-ma\", \"komunikat\": \"Nie ma pliku.\"}'); sys.exit(2)"
        with self.assertRaises(BladAkcji) as kontekst:
            self.wykonawca_z_programem(skrypt).otworz_strumien("danaco-nexus", "pliki", ["pobierz", "-"], {"sciezka": "/a"}, zrodlo="pliki-pobierz")
        self.assertEqual((kontekst.exception.kod, kontekst.exception.komunikat), ("nie-ma", "Nie ma pliku."))

    def test_naglowek_bez_rozmiaru_albo_nazwy_nie_jest_naglowkiem(self) -> None:
        for linia in ('{"nazwa": "a"}', '{"rozmiar": 1}', '{"nazwa": 1, "rozmiar": 1}', "[]", "smiec", ""):
            skrypt = f"import sys; sys.stdin.buffer.readline(); sys.stdout.write({linia!r} + '\\n'); sys.exit(3)"
            with self.subTest(linia=linia), self.assertRaises(BladAkcji) as kontekst:
                self.wykonawca_z_programem(skrypt).otworz_strumien("danaco-nexus", "pliki", ["pobierz", "-"], {}, zrodlo="pliki-pobierz")
            self.assertEqual(kontekst.exception.kod, "blad-wykonania")


class OperacjeProbne(OperacjeSerwerow):
    grupa = "proba"
    operacje_do_odczytu = frozenset({"czytaj"})
    operacje_z_limitem_jednostki = frozenset({"dluga"})


class TestOperacjiSerwerow(PodstawaWykonawcy):
    def setUp(self) -> None:
        super().setUp()
        self.zegar = FalszywyZegar(100.0)
        self.falszywy = mock.Mock(spec=WykonawcaZdalny)
        self.operacje = OperacjeProbne(lambda: self.ustawienia, mock.Mock(), self.zegar, wykonawca=self.falszywy)

    def test_odczyt_idzie_z_ponawianiem_a_zmiana_bez(self) -> None:
        self.operacje.json("danaco-web", "czytaj", {"a": 1})
        self.falszywy.odczyt.assert_called_once_with("danaco-web", "proba", ["czytaj", "-"], {"a": 1}, None, zdalne.LIMIT_OPERACJI_S, zrodlo="proba-czytaj", limit_jednostki_s=None)
        self.falszywy.json.assert_not_called()
        self.operacje.json("danaco-web", "zmien", {"a": 2}, b"dane", 30)
        self.falszywy.json.assert_called_once_with("danaco-web", "proba", ["zmien", "-"], {"a": 2}, b"dane", 30, zrodlo="proba-zmien", limit_jednostki_s=None)

    def test_limit_jednostki_tylko_dla_operacji_z_listy(self) -> None:
        self.operacje.json("danaco-nexus", "dluga", {}, czas_s=1900)
        self.assertEqual(self.falszywy.json.call_args.kwargs["limit_jednostki_s"], 1900)
        self.operacje.polecenie("danaco-nexus", "dluga", 1900)
        self.assertEqual(self.falszywy.polecenie.call_args.kwargs["limit_jednostki_s"], 1900)
        self.operacje.polecenie("danaco-nexus", "dluga")
        self.assertIsNone(self.falszywy.polecenie.call_args.kwargs["limit_jednostki_s"])
        self.operacje.polecenie("danaco-nexus", "zmien", 1900)
        self.assertIsNone(self.falszywy.polecenie.call_args.kwargs["limit_jednostki_s"])
        self.assertEqual(self.falszywy.polecenie.call_args.args, ("danaco-nexus", "proba", ["zmien", "-"]))

    def test_token_pobrania_jest_jednorazowy_i_zwiazany_ze_zrodlem(self) -> None:
        token = self.operacje.token_pobrania("danaco-web", "/etc/hosts", "10.77.0.10")
        pobranie = self.operacje.odbierz_pobranie(token, "10.77.0.10")
        self.assertEqual((pobranie.serwer, pobranie.sciezka, pobranie.operacja, pobranie.podglad, pobranie.wygasa), ("danaco-web", "/etc/hosts", "pobierz", False, 160.0))
        for ponownie in (token, self.operacje.token_pobrania("danaco-web", "/etc/hosts", "10.77.0.10")):
            with self.subTest(token=ponownie[:4]), self.assertRaises(BladAkcji) as kontekst:
                self.operacje.odbierz_pobranie(ponownie, "10.0.0.9")
            self.assertEqual(kontekst.exception.kod, "token-niewazny")

    def test_token_wygasa_po_minucie_i_nieznany_token_jest_odrzucony(self) -> None:
        token = self.operacje.token_pobrania("danaco-web", "/a", "z")
        self.zegar.przesun(zdalne.WAZNOSC_TOKENU_S + 1)
        for niewazny in (token, "nieznany"):
            with self.subTest(token=niewazny[:4]), self.assertRaises(BladAkcji):
                self.operacje.odbierz_pobranie(niewazny, "z")

    def test_wygasle_tokeny_znikaja_a_najstarsze_ida_pierwsze_przy_nadmiarze(self) -> None:
        self.assertEqual((zdalne.WAZNOSC_TOKENU_S, zdalne.MAKS_TOKENOW), (60, 20))  # tyle samo co przed wydzieleniem wykonawcy
        stary = self.operacje.token_pobrania("danaco-web", "/stary", "z")
        self.zegar.przesun(zdalne.WAZNOSC_TOKENU_S + 1)
        tokeny = [self.operacje.token_pobrania("danaco-web", f"/p{i}", "z") for i in range(zdalne.MAKS_TOKENOW + 3)]
        self.assertNotIn(stary, self.operacje._pobrania)
        self.assertEqual(len(self.operacje._pobrania), zdalne.MAKS_TOKENOW)
        with self.assertRaises(BladAkcji):
            self.operacje.odbierz_pobranie(tokeny[0], "z")
        self.assertEqual(self.operacje.odbierz_pobranie(tokeny[-1], "z").sciezka, f"/p{zdalne.MAKS_TOKENOW + 2}")

    def test_otwarcie_pobrania_domyslnie_podaje_sciezke_i_podglad(self) -> None:
        self.operacje.otworz_pobranie(Pobranie("danaco-web", "/a.png", "z", 1.0, True))
        self.falszywy.otworz_strumien.assert_called_once_with("danaco-web", "proba", ["pobierz", "-"], {"sciezka": "/a.png", "podglad": True}, zrodlo="proba-pobierz")
        self.operacje.otworz_pobranie(Pobranie("danaco-web", "/a.txt", "z", 1.0))
        self.assertEqual(self.falszywy.otworz_strumien.call_args.args[3], {"sciezka": "/a.txt"})
        self.operacje.otworz_pobranie(Pobranie("danaco-web", "k/b", "z", 1.0, operacja="zalacznik", parametry={"konto": "k"}))
        self.assertEqual(self.falszywy.otworz_strumien.call_args.args[2:4], (["zalacznik", "-"], {"konto": "k"}))
        self.assertEqual(self.falszywy.otworz_strumien.call_args.kwargs["zrodlo"], "proba-zalacznik")

    def test_ustawienia_wykonawcy_sa_widoczne_i_zmienne_na_adapterze(self) -> None:
        operacje = OperacjeProbne(lambda: self.ustawienia, mock.Mock(), self.zegar, self.fabryka)
        self.assertIs(operacje.wykonawca.uruchom_proces, self.fabryka)
        self.assertIs(operacje._uruchom, self.fabryka)
        operacje.program_lokalny = ["/a"]
        operacje.program_zdalny = ["/b"]
        operacje._uruchom = nowa = mock.Mock(return_value=proces())
        self.assertEqual((operacje.wykonawca.program_lokalny, operacje.wykonawca.program_zdalny, operacje.wykonawca.uruchom_proces), (["/a"], ["/b"], nowa))
        self.assertEqual(operacje.polecenie("danaco-nexus", "czytaj")[-4:], ["/a", "proba", "czytaj", "-"])
        self.assertIsInstance(OperacjeProbne.program_zdalny, UstawienieWykonawcy)

    def test_domyslnie_adapter_sam_tworzy_wykonawce_na_tych_samych_ustawieniach(self) -> None:
        operacje = OperacjeProbne(lambda: self.ustawienia)
        self.assertIsInstance(operacje.wykonawca, WykonawcaZdalny)
        self.assertEqual(operacje.polecenie("danaco-web", "czytaj")[-2], "danaco-official@137.74.41.149")


class TestAdapterowNaWykonawcy(PrzypadekZKatalogiem):
    """Adaptery domen, które nie dziedziczą po `OperacjeSerwerow`, zlecają wykonawcy tylko podpolecenie, argumenty i wejście."""

    def setUp(self) -> None:
        super().setUp()
        self.ustawienia = ustawienia_probne(self.katalog, sasiedzi=SASIEDZI, odwiedziny={"wlaczone": True})
        self.falszywy = mock.Mock(spec=WykonawcaZdalny)
        self.falszywy.uruchom.return_value = Wynik(0, json.dumps({"ok": True, "razem": 3}).encode(), b"")

    def test_odwiedziny_zlecaja_zestawienie_z_parametrami_na_wejsciu(self) -> None:
        fasada = Odwiedziny(lambda: self.ustawienia, wykonawca=self.falszywy)
        self.assertEqual(fasada._zdalnie("danaco-web", "wizyty", {"okres": "wlasny", "q": "zażółć"}), {"ok": True, "razem": 3})
        argumenty, opcje = self.falszywy.uruchom.call_args
        self.assertEqual(argumenty, ("danaco-web", "odwiedziny", ["wizyty", "-"]))
        self.assertEqual((opcje["limit_s"], opcje["kod_przekroczenia"]), (45, "serwer-niedostepny"))
        self.assertEqual(json.loads(opcje["wejscie"]), {"okres": "wlasny", "q": "zażółć", "adresy_wlasciciela": {}})
        self.assertTrue(opcje["wejscie"].endswith(b"\n"))
        self.assertIn("zażółć".encode(), opcje["wejscie"], "wejście jest w UTF-8, a nie w ASCII")

    def test_odwiedziny_odpowiedz_bez_ok_to_serwer_niedostepny_z_komunikatem_sasiada(self) -> None:
        fasada = Odwiedziny(lambda: self.ustawienia, wykonawca=self.falszywy)
        for wynik, komunikat in ((Wynik(1, json.dumps({"ok": False, "komunikat": "Coś nie tak."}).encode(), b""), "Coś nie tak."),
                                 (Wynik(0, b"nie json", b""), "Serwer danaco-web nie zwrócił danych o odwiedzinach."),
                                 (Wynik(0, b"[1]", b""), "Serwer danaco-web nie zwrócił danych o odwiedzinach."),
                                 (Wynik(255, b"", b"x"), "Serwer danaco-web nie zwrócił danych o odwiedzinach.")):
            self.falszywy.uruchom.return_value = wynik
            with self.subTest(wynik=wynik), self.assertRaises(BladAkcji) as kontekst:
                fasada._zdalnie("danaco-web", "przeglad", {})
            self.assertEqual((kontekst.exception.kod, kontekst.exception.komunikat), ("serwer-niedostepny", komunikat))

    def test_odwiedziny_maja_wlasny_wykonawce_i_przekazuja_do_niego_program_zdalny(self) -> None:
        fasada = Odwiedziny(lambda: self.ustawienia)
        self.assertIsInstance(fasada.wykonawca, WykonawcaZdalny)
        fasada.program_zdalny = ["/usr/bin/env", "python3"]
        self.assertEqual(fasada.wykonawca.program_zdalny, ["/usr/bin/env", "python3"])


class TestJednegoZrodlaStalych(unittest.TestCase):
    """Stałe wykonawcy mają jedną definicję w `serwery/zdalne.py` (zapadka: nowa kopia w innym module czerwieni test)."""

    # Wyjątki: strona programu (kod wyjścia podpolecenia `pliki` i `poczta`, moduły poza pakietem W17) oraz odczyty zarządzania (rejestr odczytów
    # przechodzi na wykonawcę w fali 3).
    DOZWOLONE = {
        "NAKLADKA": {"domeny/serwery/zdalne.py"},
        "ARGUMENT_PARAMETROW": {"domeny/serwery/zdalne.py", "odczyty_zarzadzania.py", "akcje/odczyty.py"},
        "KOD_ODMOWY": {"domeny/serwery/zdalne.py", "domeny/pliki/eksplorator.py", "domeny/poczta/zarzadzanie.py", "odczyty_zarzadzania.py", "akcje/odczyty.py"},
        "URUCHOM_POZA_SANDBOX": {"domeny/serwery/zdalne.py"},
        "MAKS_BLAD_B": {"domeny/serwery/zdalne.py"},
        "ZNACZNIK_NIEZNANEJ_OPERACJI": {"domeny/serwery/zdalne.py"},
        "KOD_BLEDU_SSH": {"domeny/serwery/zdalne.py"},
    }

    def definicje(self) -> dict[str, set[str]]:
        wynik: dict[str, set[str]] = {}
        for plik in sorted(KORZEN_PAKIETU.rglob("*.py")):
            if "__pycache__" in plik.parts:
                continue
            for wezel in ast.parse(plik.read_text(encoding="utf-8")).body:
                cele = wezel.targets if isinstance(wezel, ast.Assign) else [wezel.target] if isinstance(wezel, ast.AnnAssign) else []
                if isinstance(getattr(wezel, "value", None), (ast.Name, ast.Attribute)):
                    continue  # alias cudzej stałej (np. `KOD_BLEDU_SSH = zdalne.KOD_BLEDU_SSH`) to nie jest druga definicja
                for cel in cele:
                    if isinstance(cel, ast.Name) and cel.id in self.DOZWOLONE:
                        wynik.setdefault(cel.id, set()).add(plik.relative_to(KORZEN_PAKIETU).as_posix())
        return wynik

    def test_stale_wykonawcy_sa_zdefiniowane_tylko_w_dozwolonych_miejscach(self) -> None:
        zdefiniowane = self.definicje()
        for nazwa, dozwolone in self.DOZWOLONE.items():
            with self.subTest(stala=nazwa):
                self.assertIn("domeny/serwery/zdalne.py", zdefiniowane.get(nazwa, set()))
                self.assertLessEqual(zdefiniowane[nazwa], dozwolone, f"Nowa kopia stałej {nazwa} poza wykonawcą zdalnym")

    def test_oba_konce_umowy_zgadzaja_sie_co_do_kodu_odmowy(self) -> None:
        """Wykonawca odczytuje kod 2 jako odmowę, a moduły podpoleceń `pliki` i `poczta` go zwracają."""
        from danaco_diagnostic.domeny.pliki import eksplorator
        from danaco_diagnostic.domeny.poczta import zarzadzanie
        self.assertEqual((zdalne.KOD_ODMOWY, eksplorator.KOD_ODMOWY, zarzadzanie.KOD_ODMOWY), (2, 2, 2))


if __name__ == "__main__":
    unittest.main()
