import argparse
import contextlib
import io
import json
import subprocess
import unittest
from datetime import datetime, timezone
from typing import Any
from unittest import mock

from danaco_diagnostic import __main__ as polecenia
from danaco_diagnostic import zadania_szczegoly as zs
from danaco_diagnostic.domeny.serwery import zdalne
from danaco_diagnostic.domeny.serwery.zdalne import WykonawcaZdalny, Wynik
from danaco_diagnostic.kontekst import BladPolecenia
from danaco_diagnostic.uwierzytelnianie import BladAkcji

from .podstawa import PrzypadekZKatalogiem, ustawienia_probne
from .test_zadania import PodstawaZadan, timer, usluga

ID_A = "a" * 32
ID_B = "b" * 32
ID_C = "c" * 32
ID_D = "d" * 32
BAZA = int(datetime(2026, 10, 7, 10, 0, 0, tzinfo=timezone.utc).timestamp())


def wpis(sekundy: float, rodzaj: str, wywolanie: str | None, tekst: str = "", **pola: Any) -> dict[str, Any]:
    identyfikatory = {
        "start": zs.POCZATEK, "koniec": zs.KONIEC_ZADANIA, "nieudany": zs.NIEUDANY_START, "wyjscie": zs.SUKCES_JEDNOSTKI, "wynik": zs.WYNIK_JEDNOSTKI,
        "proces": zs.WYJSCIE_PROCESU, "zuzycie": "ae8f7b866b0347b9af31fe1c80b127c0",
    }
    dane: dict[str, Any] = {"__REALTIME_TIMESTAMP": str((BAZA + int(sekundy * 1000) // 1000) * 1_000_000 + int(sekundy % 1 * 1_000_000)), "MESSAGE": tekst or rodzaj,
                            "MESSAGE_ID": identyfikatory[rodzaj], "_PID": "1", "PRIORITY": "6"}
    if wywolanie:
        dane["INVOCATION_ID"] = wywolanie
    dane.update(pola)
    return dane


def udany(wywolanie: str, start: float, trwa: float = 2.0) -> list[dict[str, Any]]:
    return [
        wpis(start, "start", wywolanie), wpis(start + trwa, "wyjscie", wywolanie, "x.service: Deactivated successfully."),
        wpis(start + trwa, "koniec", wywolanie, JOB_RESULT="done"), wpis(start + trwa, "zuzycie", wywolanie, "Consumed 1s CPU time."),
    ]


def nieudany(wywolanie: str, start: float, status: str = "1", rodzaj_wyjscia: str = "exited") -> list[dict[str, Any]]:
    return [
        wpis(start, "start", wywolanie),
        wpis(start + 3, "proces", wywolanie, "x.service: Main process exited", EXIT_CODE=rodzaj_wyjscia, EXIT_STATUS=status),
        wpis(start + 3, "wynik", wywolanie, "x.service: Failed with result 'exit-code'.", UNIT_RESULT="exit-code", PRIORITY="3"),
        wpis(start + 3, "nieudany", wywolanie, "Failed to start x.service.", JOB_RESULT="failed", PRIORITY="3"),
    ]


class TestPrzebiegow(unittest.TestCase):
    def test_udany_przebieg(self) -> None:
        wynik = zs.przebiegi(udany(ID_A, 0, 2.5), False)
        self.assertEqual(wynik, [{"id": ID_A, "poczatek": "2026-10-07T10:00:00Z", "koniec": "2026-10-07T10:00:02Z", "czas_trwania_s": 2.5, "wynik": "sukces", "opis": None}])

    def test_przebieg_z_kodem_wyjscia(self) -> None:
        przebieg = zs.przebiegi(nieudany(ID_A, 0, "3"), False)[0]
        self.assertEqual((przebieg["wynik"], przebieg["czas_trwania_s"]), ("blad", 3))
        self.assertEqual(przebieg["opis"], "program zadania zakończył pracę z błędem (kod wyjścia 3)")

    def test_przebieg_zabity_sygnalem(self) -> None:
        wpisy = nieudany(ID_A, 0, "9", "killed")
        wpisy[2]["UNIT_RESULT"] = "signal"
        przebieg = zs.przebiegi(wpisy, False)[0]
        self.assertEqual(przebieg["wynik"], "blad")
        self.assertIn("sygnał 9, SIGKILL", przebieg["opis"])

    def test_nieudany_start_bez_procesu(self) -> None:
        wpisy = [wpis(0, "start", ID_A), wpis(1, "nieudany", ID_A, "Failed to start x.service.", JOB_RESULT="timeout")]
        przebieg = zs.przebiegi(wpisy, False)[0]
        self.assertEqual((przebieg["wynik"], przebieg["opis"]), ("blad", None))

    def test_usluga_dluga_nie_ma_wpisu_starting(self) -> None:
        """Przebieg `Type=simple` (np. z `systemd-run`): „Started” jest początkiem, a „Deactivated successfully” końcem."""
        wpisy = [wpis(0, "koniec", ID_A, "Started x.service.", JOB_RESULT="done"), wpis(8, "wyjscie", ID_A, "x.service: Deactivated successfully.")]
        przebieg = zs.przebiegi(wpisy, False)[0]
        self.assertEqual((przebieg["wynik"], przebieg["czas_trwania_s"], przebieg["poczatek"]), ("sukces", 8, "2026-10-07T10:00:00Z"))

    def test_usluga_dluga_z_bledem(self) -> None:
        wpisy = [
            wpis(0, "koniec", ID_A, "Started x.service.", JOB_RESULT="done"),
            wpis(5, "proces", ID_A, "x.service: Main process exited", EXIT_CODE="exited", EXIT_STATUS="1"),
            wpis(5, "wynik", ID_A, "x.service: Failed with result 'exit-code'.", UNIT_RESULT="exit-code"),
        ]
        przebieg = zs.przebiegi(wpisy, False)[0]
        self.assertEqual((przebieg["wynik"], przebieg["czas_trwania_s"]), ("blad", 5))
        self.assertIn("kod wyjścia 1", przebieg["opis"])

    def test_trwajaca_usluga_dluga(self) -> None:
        wpisy = [*udany(ID_A, 0), wpis(600, "koniec", ID_B, "Started x.service.", JOB_RESULT="done")]
        self.assertEqual([(p["id"], p["wynik"]) for p in zs.przebiegi(wpisy, True)], [(ID_B, "trwa"), (ID_A, "sukces")])
        self.assertEqual(zs.przebiegi(wpisy, False)[0]["wynik"], "nieznany")

    def test_trwajacy_najnowszy_przebieg(self) -> None:
        wpisy = [*udany(ID_A, 0), wpis(600, "start", ID_B)]
        wynik = zs.przebiegi(wpisy, True)
        self.assertEqual([(p["id"], p["wynik"]) for p in wynik], [(ID_B, "trwa"), (ID_A, "sukces")])
        self.assertIsNone(wynik[0]["koniec"])
        self.assertIsNone(wynik[0]["czas_trwania_s"])

    def test_przebieg_bez_konca_gdy_usluga_nie_pracuje_to_nieznany(self) -> None:
        self.assertEqual(zs.przebiegi([wpis(600, "start", ID_B)], False)[0]["wynik"], "nieznany")

    def test_trwa_dotyczy_tylko_najnowszego(self) -> None:
        wpisy = [wpis(0, "start", ID_A), wpis(600, "start", ID_B)]
        self.assertEqual([p["wynik"] for p in zs.przebiegi(wpisy, True)], ["trwa", "nieznany"])

    def test_najnowszy_pierwszy_niezaleznie_od_kolejnosci_wpisow(self) -> None:
        wpisy = [*udany(ID_B, 600), *nieudany(ID_C, 1200), *udany(ID_A, 0)]
        self.assertEqual([p["id"] for p in zs.przebiegi(wpisy, False)], [ID_C, ID_B, ID_A])
        self.assertEqual([p["id"] for p in zs.przebiegi(list(reversed(wpisy)), False)], [ID_C, ID_B, ID_A])

    def test_obcieta_najstarsza_grupa_bez_startu_jest_pomijana(self) -> None:
        obcieta = [wpis(4, "wyjscie", ID_D, "x.service: Deactivated successfully."), wpis(5, "koniec", ID_D, JOB_RESULT="done"), wpis(5, "zuzycie", ID_D)]
        self.assertEqual([p["id"] for p in zs.przebiegi([*obcieta, *udany(ID_A, 600)], False)], [ID_A])

    def test_limit_przebiegow(self) -> None:
        wpisy = [w for i in range(15) for w in udany(f"{i:032x}", i * 600)]
        wynik = zs.przebiegi(wpisy, False, 10)
        self.assertEqual(len(wynik), 10)
        self.assertEqual(wynik[0]["id"], f"{14:032x}")

    def test_wpisy_bez_poprawnego_identyfikatora_sa_pomijane(self) -> None:
        wpisy = [*udany(ID_A, 0), wpis(10, "start", None), wpis(11, "start", "nie-hex"), wpis(12, "start", "A" * 32)]
        self.assertEqual([p["id"] for p in zs.przebiegi(wpisy, False)], [ID_A])

    def test_pusta_lista(self) -> None:
        self.assertEqual(zs.przebiegi([], True), [])


class TestWierszyDziennika(unittest.TestCase):
    def test_priorytety_i_zrodlo(self) -> None:
        wpisy = [
            {"__REALTIME_TIMESTAMP": str(BAZA * 1_000_000), "MESSAGE": "zwykły wiersz", "PRIORITY": "6", "_PID": "812"},
            {"__REALTIME_TIMESTAMP": str((BAZA + 1) * 1_000_000), "MESSAGE": "ostrzeżenie", "PRIORITY": "4", "_PID": "812"},
            {"__REALTIME_TIMESTAMP": str((BAZA + 2) * 1_000_000), "MESSAGE": "błąd", "PRIORITY": "3", "_PID": "1"},
            {"__REALTIME_TIMESTAMP": str((BAZA + 3) * 1_000_000), "MESSAGE": "krytyczny", "PRIORITY": "2", "_PID": "812"},
        ]
        wynik = zs.wiersze_dziennika(wpisy)
        self.assertEqual([(w["poziom"], w["zrodlo"]) for w in wynik], [("info", "zadanie"), ("uwaga", "zadanie"), ("blad", "systemd"), ("blad", "zadanie")])
        self.assertEqual(wynik[0]["czas"], "2026-10-07T10:00:00Z")

    def test_sekrety_sa_zaslaniane(self) -> None:
        teksty = [
            "api_key=abcdef123456 reszta", "password=hunter2", "Authorization: Bearer abcdefghijklmnop", "https://uzytkownik:haslo@serwer.pl/sciezka",
            "token ghp_abcdefghijklmnopqrstuvwxyz0123", "klucz sk-abcdefghijklmnopqrstuvwxyz", "sha " + "a1" * 40,
        ]
        wynik = zs.wiersze_dziennika([{"__REALTIME_TIMESTAMP": str(BAZA * 1_000_000), "MESSAGE": t} for t in teksty])
        calosc = " ".join(w["tekst"] for w in wynik)
        for sekret in ("abcdef123456", "hunter2", "abcdefghijklmnop", "haslo@", "ghp_abcdefghijklmnopqrstuvwxyz0123", "sk-abcdefghijklmnopqrstuvwxyz", "a1" * 40):
            self.assertNotIn(sekret, calosc)
        self.assertIn("•••", calosc)
        self.assertIn("api_key=•••", calosc)

    def test_wiadomosc_binarna_i_znaki_sterujace(self) -> None:
        wpisy = [
            {"__REALTIME_TIMESTAMP": str(BAZA * 1_000_000), "MESSAGE": [72, 105, 255, 33]},
            {"__REALTIME_TIMESTAMP": str((BAZA + 1) * 1_000_000), "MESSAGE": "a\x1b[31mb\tc\nd"},
        ]
        wynik = zs.wiersze_dziennika(wpisy)
        self.assertEqual(wynik[0]["tekst"], "Hi�!")
        self.assertNotIn("\x1b", wynik[1]["tekst"])
        self.assertNotIn("\n", wynik[1]["tekst"])

    def test_puste_i_bez_czasu_sa_pomijane(self) -> None:
        wpisy = [{"__REALTIME_TIMESTAMP": str(BAZA * 1_000_000), "MESSAGE": "   "}, {"MESSAGE": "bez czasu"}, {"__REALTIME_TIMESTAMP": "x", "MESSAGE": "zły czas"}]
        self.assertEqual(zs.wiersze_dziennika(wpisy), [])

    def test_limit_wierszy_i_dlugosci(self) -> None:
        wpisy = [{"__REALTIME_TIMESTAMP": str((BAZA + i) * 1_000_000), "MESSAGE": f"wiersz {i}"} for i in range(200)]
        wynik = zs.wiersze_dziennika(wpisy)
        self.assertEqual(len(wynik), zs.MAKS_WIERSZY_DZIENNIKA)
        self.assertEqual(wynik[-1]["tekst"], "wiersz 199")
        dlugi = zs.wiersze_dziennika([{"__REALTIME_TIMESTAMP": str(BAZA * 1_000_000), "MESSAGE": "słowo " * 500}])[0]["tekst"]
        self.assertEqual(len(dlugi), zs.MAKS_DLUGOSC_WIERSZA)
        self.assertTrue(dlugi.endswith("…"))


class TestOdczytuSzczegolow(PodstawaZadan):
    def setUp(self) -> None:
        super().setUp()
        self.timery = [timer("danaco-x.timer")]
        self.uslugi = [usluga("danaco-x.service")]
        self.menedzer = [*udany(ID_A, 0), *nieudany(ID_B, 600)]
        self.dziennik = [{"__REALTIME_TIMESTAMP": str((BAZA + 600) * 1_000_000), "MESSAGE": "Starting x", "_PID": "1"},
                         {"__REALTIME_TIMESTAMP": str((BAZA + 601) * 1_000_000), "MESSAGE": "error: token=sekret", "PRIORITY": "3", "_PID": "55"}]
        self.kod_journalctl = 0
        self.wywolania: list[list[str]] = []

    def wykonaj_odczyt(self, argv: list[str], czas_s: float) -> tuple[int, str]:
        if argv[0] == "journalctl":
            self.wywolania.append(argv)
            if self.kod_journalctl:
                return self.kod_journalctl, ""
            wpisy = self.menedzer if "_PID=1" in argv else self.dziennik
            return 0, "\n".join(json.dumps(w) for w in wpisy)
        return self.wykonawca(argv, czas_s)

    def odczytaj(self, nazwa: str = "danaco-x.timer") -> dict[str, Any]:
        k = self.kontekst(wykonawca=self.wykonaj_odczyt)
        return zs.szczegoly(k, nazwa)

    def test_przebiegi_i_dziennik_ostatniego_przebiegu(self) -> None:
        wynik = self.odczytaj()
        self.assertEqual((wynik["zadanie"], wynik["usluga"]), ("danaco-x.timer", "danaco-x.service"))
        self.assertEqual([(p["id"], p["wynik"]) for p in wynik["przebiegi"]], [(ID_B, "blad"), (ID_A, "sukces")])
        self.assertEqual(wynik["dziennik_przebieg"], ID_B)
        self.assertEqual([w["tekst"] for w in wynik["dziennik"]], ["Starting x", "error: token=•••"])
        self.assertEqual(wynik["dziennik"][1]["poziom"], "blad")
        self.assertIn("pobrano", wynik)

    def test_polecenia_journalctl_sa_zawezone(self) -> None:
        self.odczytaj()
        przebiegi, dziennik = self.wywolania
        self.assertEqual(przebiegi[:6], ["journalctl", "--no-pager", "-o", "json", "-r", "-n"])
        self.assertIn("_PID=1", przebiegi)
        self.assertIn("UNIT=danaco-x.service", przebiegi)
        self.assertEqual(dziennik[-3:], [f"_SYSTEMD_INVOCATION_ID={ID_B}", "+", f"INVOCATION_ID={ID_B}"])
        self.assertIn(str(zs.MAKS_WIERSZY_DZIENNIKA), dziennik)

    def test_zadanie_bez_przebiegow(self) -> None:
        self.menedzer = []
        wynik = self.odczytaj()
        self.assertEqual((wynik["przebiegi"], wynik["dziennik"], wynik["dziennik_przebieg"]), ([], [], None))
        self.assertEqual(len(self.wywolania), 1)

    def test_trwajace_zadanie(self) -> None:
        self.uslugi = [usluga("danaco-x.service", ActiveState="activating", SubState="start")]
        self.menedzer = [*udany(ID_A, 0), wpis(600, "start", ID_B)]
        self.assertEqual([p["wynik"] for p in self.odczytaj()["przebiegi"]], ["trwa", "sukces"])

    def test_nieznane_zadanie_i_zla_nazwa(self) -> None:
        for nazwa, kod in (("nie-ma.timer", "zadanie-nieznane"), ("ssh.service", "zle-zadanie"), ("x.timer; reboot", "zle-zadanie"),
                          ("-Hinny-host.timer", "zle-zadanie")):
            with self.subTest(nazwa=nazwa), self.assertRaises(BladAkcji) as kontekst:
                self.odczytaj(nazwa)
            self.assertEqual(kontekst.exception.kod, kod)
        self.assertEqual(self.wywolania, [])

    def test_timer_bez_uslugi_jest_nieznany(self) -> None:
        self.timery = [timer("danaco-x.timer", Unit="danaco-x.target")]
        with self.assertRaises(BladAkcji) as kontekst:
            self.odczytaj()
        self.assertEqual(kontekst.exception.kod, "zadanie-nieznane")

    def test_blad_journalctl(self) -> None:
        self.kod_journalctl = 1
        with self.assertRaises(BladAkcji) as kontekst:
            self.odczytaj()
        self.assertEqual(kontekst.exception.kod, "blad-wykonania")
        self.assertIn("journalctl", kontekst.exception.komunikat)

    def test_brak_journalctl(self) -> None:
        def wykonawca(argv: list[str], czas_s: float) -> tuple[int, str]:
            if argv[0] == "journalctl":
                raise BladPolecenia("Polecenie journalctl nie jest zainstalowane na tym serwerze.")
            return self.wykonawca(argv, czas_s)

        with self.assertRaises(BladAkcji) as kontekst:
            zs.szczegoly(self.kontekst(wykonawca=wykonawca), "danaco-x.timer")
        self.assertEqual(kontekst.exception.kod, "blad-wykonania")
        self.assertIn("nie jest zainstalowane", kontekst.exception.komunikat)

    def test_blad_dziennika_ostatniego_przebiegu(self) -> None:
        def wykonawca(argv: list[str], czas_s: float) -> tuple[int, str]:
            if argv[0] == "journalctl" and "_PID=1" not in argv:
                return 1, ""
            return self.wykonaj_odczyt(argv, czas_s)

        with self.assertRaises(BladAkcji) as kontekst:
            zs.szczegoly(self.kontekst(wykonawca=wykonawca), "danaco-x.timer")
        self.assertIn("ostatniego przebiegu", kontekst.exception.komunikat)

    def test_uszkodzone_wiersze_json_sa_pomijane(self) -> None:
        self.menedzer = udany(ID_A, 0)
        zwykly = self.wykonaj_odczyt

        def wykonawca(argv: list[str], czas_s: float) -> tuple[int, str]:
            kod, tekst = zwykly(argv, czas_s)
            return kod, ("to nie json\n[1,2]\n" + tekst) if argv[0] == "journalctl" else tekst

        wynik = zs.szczegoly(self.kontekst(wykonawca=wykonawca), "danaco-x.timer")
        self.assertEqual([p["id"] for p in wynik["przebiegi"]], [ID_A])


class FalszywyProces:
    def __init__(self, kod: int = 0, wyjscie: bytes = b"", bledy: bytes = b"") -> None:
        self.returncode, self.stdout, self.stderr = kod, wyjscie, bledy


class TestOdczytuNaInnymSerwerze(PrzypadekZKatalogiem):
    def ustawienia(self) -> Any:
        return ustawienia_probne(self.katalog, sasiedzi=[
            {"serwer": "danaco-server", "adresy": ["http://10.77.0.1:8960"], "ssh": "danaco-official@danaco-server", "ssh_konto": "danaco-official"},
            {"serwer": "danaco-wylaczony", "adresy": [], "ssh": "danaco-official@x", "ssh_konto": "danaco-official", "wylaczony": True}, {"serwer": "bez-ssh", "adresy": ["http://10.77.0.9:8960"]},
        ])

    def odczyt(self, wynik: Any) -> tuple[zs.ZadaniaSerwerow, list[Any]]:
        wywolania: list[Any] = []

        def uruchom(polecenie: list[str], **nazwane: Any) -> Any:
            wywolania.append((polecenie, nazwane))
            if isinstance(wynik, Exception):
                raise wynik
            return wynik

        ustawienia = self.ustawienia()
        return zs.ZadaniaSerwerow(lambda: ustawienia, uruchom), wywolania

    def test_odczyt_przez_ssh(self) -> None:
        odpowiedz = {"zadanie": "danaco-aio-kopia.timer", "usluga": "danaco-aio-kopia.service", "przebiegi": [], "dziennik": [], "dziennik_przebieg": None, "pobrano": "x"}
        serwisy, wywolania = self.odczyt(FalszywyProces(0, json.dumps(odpowiedz).encode()))
        self.assertEqual(serwisy.szczegoly("danaco-server", "danaco-aio-kopia.timer"), odpowiedz)
        polecenie, nazwane = wywolania[0]
        self.assertEqual(polecenie[:5], ["setpriv", "--reuid", "danaco-official", "--regid", "danaco-official"])
        self.assertIn("danaco-official@danaco-server", polecenie)
        zdalne = polecenie[-1]
        self.assertTrue(zdalne.startswith("sudo -n /usr/local/sbin/danaco-diagnostic zadania-szczegoly "))
        self.assertIn('danaco-aio-kopia.timer', zdalne)
        self.assertEqual(nazwane["timeout"], zs.LIMIT_ZDALNY_S)
        self.assertEqual(zs.LIMIT_ZDALNY_S, 60.0)  # ten sam limit co przed wydzieleniem wykonawcy zdalnego

    def test_nazwa_jest_cytowana_dla_powloki_zdalnej(self) -> None:
        serwisy, wywolania = self.odczyt(FalszywyProces(0, b"{}"))
        with self.assertRaises(BladAkcji):
            serwisy.szczegoly("danaco-server", "x.timer; reboot")
        zdalne = wywolania[0][0][-1]
        self.assertNotIn("x.timer; reboot ", zdalne.replace("'", ""))
        self.assertTrue(zdalne.endswith("'") or '"' in zdalne)

    def test_odmowa_drugiego_serwera_jest_przekazana(self) -> None:
        blad = json.dumps({"kod": "zadanie-nieznane", "komunikat": "Zadania x.timer nie ma na tym serwerze."}).encode()
        serwisy, _ = self.odczyt(FalszywyProces(zs.KOD_ODMOWY, b"", blad))
        with self.assertRaises(BladAkcji) as kontekst:
            serwisy.szczegoly("danaco-server", "x.timer")
        self.assertEqual((kontekst.exception.kod, kontekst.exception.komunikat), ("zadanie-nieznane", "Zadania x.timer nie ma na tym serwerze."))

    def test_brak_polaczenia_i_inne_bledy(self) -> None:
        for kod, oczekiwany in ((255, "serwer-niedostepny"), (1, "blad-wykonania")):
            with self.subTest(kod=kod):
                serwisy, _ = self.odczyt(FalszywyProces(kod, b"", b"smieci"))
                with self.assertRaises(BladAkcji) as kontekst:
                    serwisy.szczegoly("danaco-server", "x.timer")
                self.assertEqual(kontekst.exception.kod, oczekiwany)

    def test_przekroczony_czas_i_blad_systemu(self) -> None:
        for blad, kod in ((subprocess.TimeoutExpired("ssh", 60), "blad-wykonania"), (OSError("brak"), "serwer-niedostepny")):
            with self.subTest(blad=type(blad).__name__):
                serwisy, _ = self.odczyt(blad)
                with self.assertRaises(BladAkcji) as kontekst:
                    serwisy.szczegoly("danaco-server", "x.timer")
                self.assertEqual(kontekst.exception.kod, kod)

    def test_niepoprawna_odpowiedz(self) -> None:
        for wyjscie in (b"nie json", b"[1]", json.dumps({"zadanie": "inne.timer"}).encode()):
            with self.subTest(wyjscie=wyjscie):
                serwisy, _ = self.odczyt(FalszywyProces(0, wyjscie))
                with self.assertRaises(BladAkcji) as kontekst:
                    serwisy.szczegoly("danaco-server", "x.timer")
                self.assertEqual(kontekst.exception.kod, "blad-wykonania")

    def test_nieznany_wylaczony_i_bez_ssh_serwer(self) -> None:
        serwisy, wywolania = self.odczyt(FalszywyProces(0, b"{}"))
        for serwer in ("nie-ma", "danaco-wylaczony", "bez-ssh"):
            with self.subTest(serwer=serwer), self.assertRaises(BladAkcji) as kontekst:
                serwisy.szczegoly(serwer, "x.timer")
            self.assertEqual(kontekst.exception.kod, "serwer-nieznany")
        self.assertEqual(wywolania, [])

    def test_ten_serwer_czyta_bez_ssh(self) -> None:
        serwisy, wywolania = self.odczyt(FalszywyProces(0, b"{}"))
        with mock.patch.object(zs, "szczegoly", return_value={"zadanie": "x.timer"}) as zastapienie:
            self.assertEqual(serwisy.szczegoly("danaco-nexus", "x.timer"), {"zadanie": "x.timer"})
        zastapienie.assert_called_once()
        self.assertEqual(wywolania, [])

    def test_polecenie_idzie_wykonawca_zdalnym_z_nazwa_zadania_w_argumencie(self) -> None:
        wykonawca = mock.Mock(spec=WykonawcaZdalny)
        wykonawca.uruchom.return_value = Wynik(0, json.dumps({"zadanie": "x.timer"}).encode(), b"")
        serwisy = zs.ZadaniaSerwerow(lambda: self.ustawienia(), wykonawca=wykonawca)
        self.assertEqual(serwisy.szczegoly("danaco-server", "x.timer"), {"zadanie": "x.timer"})
        wykonawca.uruchom.assert_called_once_with("danaco-server", "zadania-szczegoly", ['{"zadanie": "x.timer"}'], limit_s=zs.LIMIT_ZDALNY_S, bez_wylaczonych=True)

    def test_starsza_wersja_programu_nie_zna_polecenia_zadan(self) -> None:
        """Przy kodzie 2 z tekstem „invalid choice” (sąsiad bez tego podpolecenia) odpowiedź jest taka sama jak dla innych operacji na sąsiedzie."""
        serwisy, _ = self.odczyt(FalszywyProces(zs.KOD_ODMOWY, b"", b"danaco-diagnostic: error: argument polecenie: invalid choice: 'zadania-szczegoly'"))
        with self.assertRaises(BladAkcji) as kontekst:
            serwisy.szczegoly("danaco-server", "x.timer")
        self.assertEqual(kontekst.exception.kod, "program-przestarzaly")

    def test_podstawiony_program_zdalny_widac_w_poleceniu(self) -> None:
        serwisy, wywolania = self.odczyt(FalszywyProces(0, json.dumps({"zadanie": "x.timer"}).encode()))
        serwisy.program_zdalny = ["/usr/bin/env", "PYTHONPATH=/p", "python3", "-m", "danaco_diagnostic"]
        serwisy.szczegoly("danaco-server", "x.timer")
        self.assertTrue(wywolania[0][0][-1].startswith("sudo -n /usr/bin/env PYTHONPATH=/p python3 -m danaco_diagnostic zadania-szczegoly "))
        self.assertEqual(serwisy.wykonawca.program_zdalny[0], "/usr/bin/env")

    def test_stale_protokolu_maja_jedno_zrodlo_w_wykonawcy(self) -> None:
        self.assertEqual((zs.NAKLADKA, zs.KOD_ODMOWY), (zdalne.NAKLADKA, zdalne.KOD_ODMOWY))
        self.assertEqual(zs.odmowa(1, b"x", "danaco-server").komunikat, "Odczyt zadania na serwerze danaco-server nie powiódł się.")


class TestPoleceniaPowloki(PrzypadekZKatalogiem):
    def wywolaj(self, parametry: str, **zastapienie: Any) -> tuple[int, str, str]:
        wyjscie, bledy = io.StringIO(), io.StringIO()
        with mock.patch.object(zs, "szczegoly", **zastapienie), contextlib.redirect_stdout(wyjscie), contextlib.redirect_stderr(bledy):
            kod = polecenia.polecenie_zadania_szczegoly(ustawienia_probne(self.katalog), argparse.Namespace(parametry=parametry))
        return kod, wyjscie.getvalue(), bledy.getvalue()

    def test_wynik_json_na_stdout(self) -> None:
        kod, wyjscie, bledy = self.wywolaj('{"zadanie": "x.timer"}', return_value={"zadanie": "x.timer", "przebiegi": []})
        self.assertEqual((kod, json.loads(wyjscie), bledy), (0, {"zadanie": "x.timer", "przebiegi": []}, ""))

    def test_publiczna_odmowa_i_aliasy_dawnych_nazw(self) -> None:
        """`odmowa` jest interfejsem dla `odczyty_zarzadzania` (A03-24); `_odmowa` i `KOD_PROCESU` zostają aliasami do fali 3."""
        self.assertIs(zs._odmowa, zs.odmowa)
        self.assertEqual(zs.KOD_PROCESU, zs.WYJSCIE_PROCESU)
        self.assertNotEqual(zs.SUKCES_JEDNOSTKI, zs.WYJSCIE_PROCESU)
        self.assertEqual(zs.odmowa(255, b"", "danaco-server").kod, "serwer-niedostepny")
        self.assertEqual(zs.odmowa(zs.KOD_ODMOWY, json.dumps({"kod": "zadanie-nieznane", "komunikat": "Nie ma."}).encode(), "danaco-server").kod, "zadanie-nieznane")
        self.assertEqual(zs.odmowa(1, b"x", "danaco-server").kod, "blad-wykonania")

    def test_odmowa_jako_json_na_stderr(self) -> None:
        kod, wyjscie, bledy = self.wywolaj('{"zadanie": "x.timer"}', side_effect=BladAkcji("zadanie-nieznane", "Nie ma."))
        self.assertEqual((kod, wyjscie, json.loads(bledy)), (zs.KOD_ODMOWY, "", {"kod": "zadanie-nieznane", "komunikat": "Nie ma."}))

    def test_zle_parametry(self) -> None:
        for parametry in ("nie json", "{}", "[]", '{"zadanie": null}'):
            with self.subTest(parametry=parametry):
                kod, _, bledy = self.wywolaj(parametry, return_value={})
                self.assertEqual(kod, zs.KOD_ODMOWY)
                self.assertEqual(json.loads(bledy)["kod"], "zle-zadanie")

    def test_polecenie_jest_w_parserze(self) -> None:
        argumenty = polecenia.zbuduj_parser().parse_args(["zadania-szczegoly", '{"zadanie": "x.timer"}'])
        self.assertEqual(argumenty.polecenie, "zadania-szczegoly")
        self.assertIn("zadania-szczegoly", polecenia.POLECENIA)


if __name__ == "__main__":
    unittest.main()
