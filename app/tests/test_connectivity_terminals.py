# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Strona „Terminale”: lista terminali Diagnostic (pamięć usługi i jednostki systemd), sesje tmux/screen kont i zamknięcie terminala akcją z potwierdzeniem — na mockach."""

import json
import pwd
import unittest
from typing import Any
from unittest import mock

from danaco_diagnostic import connectivity_terminals as conn_terminals
from danaco_diagnostic import terminal
from danaco_diagnostic.log import Dziennik
from danaco_diagnostic.terminal import Terminale
from danaco_diagnostic.authentication import BladAkcji

from .base import FalszywyProc, FalszywyZegar
from .management_helpers import PodstawaZarzadzania
from .test_server import PodstawaSerwera
from .test_terminal import PodstawaTerminala
from .test_authentication import zaloguj

ID_DRUGIEGO = "b" * 32
ID_INNEGO = "c" * 32
ID_ZDALNEGO = "d" * 32
POCZATEK_ISO = "2026-09-21T14:13:20Z"
KONTO_PROBNE = pwd.struct_passwd(("anna", "x", 1500, 1500, "", "/home/anna", "/bin/bash"))
TMUX = "ogolny\t3\t1790000000\t1\t1790000100\npraca\t1\t1790000200\t0\t1790000300\n"
SCREEN = "There are screens on:\n\t4242.zadanie\t(10/21/2026 05:50:01 PM)\t(Detached)\n\t4343.stary\t(Attached)\n\t4444.padniety\t(Dead ???)\n2 Sockets in /run/screen/S-anna.\n"
# Argumenty, które podłączyłyby się do sesji albo zmieniły ją: wykaz sesji nie może ich użyć.
ZAKAZANE_ARGUMENTY = {"-x", "-r", "-R", "-d", "-D", "-X", "attach", "attach-session", "a", "send-keys", "kill-session", "kill-server", "new", "new-session"}


def blok(id_jednostki: str, aktywna: bool = True, **pola: str) -> str:
    wartosci = {"Id": id_jednostki, "LoadState": "loaded", "ActiveState": "active" if aktywna else "inactive", "SubState": "running", "ActiveEnterTimestamp": "@1790000000",
                "User": "danaco-official", "TasksCurrent": "3", "ExecStart": "{ path=/bin/bash ; argv[]=/bin/bash -l ; ignore_errors=no }", **pola}
    return "\n".join(f"{k}={v}" for k, v in wartosci.items()) + "\n"


class TestRozbioruMultipleksera(unittest.TestCase):
    def test_tmux_i_screen(self) -> None:
        tmux = conn_terminals.rozbierz_tmux(TMUX + "zepsuty wiersz\n")
        self.assertEqual([(s["nazwa"], s["okna"], s["podlaczona"], s["klienci"]) for s in tmux], [("ogolny", 3, True, 1), ("praca", 1, False, 0)])
        self.assertEqual(tmux[0]["utworzono"], POCZATEK_ISO)
        screen = conn_terminals.rozbierz_screen(SCREEN)
        self.assertEqual([(s["nazwa"], s["podlaczona"], s["stan"]) for s in screen], [("4242.zadanie", False, "Detached"), ("4343.stary", True, "Attached"), ("4444.padniety", False, "Dead ???")])
        self.assertEqual(screen[0]["utworzono"], "2026-10-21 17:50:01")
        self.assertIsNone(screen[1]["utworzono"])
        self.assertEqual([conn_terminals.czas_screen(t) for t in ("10/21/26 17:50:02", "21.10.2026 17:50:02", "kiedyś")], ["2026-10-21 17:50:02", "2026-10-21 17:50:02", "kiedyś"])


class PodstawaLacznosciTerminali(PodstawaTerminala):
    def setUp(self) -> None:
        super().setUp()
        self.jednostki: dict[str, str] = {}
        conn_terminals.zarejestruj(self.terminale)
        self.addCleanup(conn_terminals.zarejestruj, None)
        self.addCleanup(setattr, conn_terminals, "spij", conn_terminals.spij)
        conn_terminals.spij = lambda _s: None

    def wykonawca(self, argv: list[str], czas_s: float) -> tuple[int, str]:
        if argv[:2] == ["systemctl", "list-units"]:
            return 0, json.dumps([{"unit": n, "load": "loaded"} for n in self.jednostki])
        if argv[:2] == ["systemctl", "show"]:
            return 0, "\n".join(self.jednostki[n] for n in argv[6:] if n in self.jednostki)
        return 1, ""

    def kontekst_conn_terminalsi(self, **pola: Any) -> Any:
        return self.kontekst(self.u, wykonawca=self.wykonawca, **pola)


class TestListyTerminali(PodstawaLacznosciTerminali):
    def test_terminal_z_pamieci_ma_stan_czas_konto_i_cel(self) -> None:
        identyfikator = self.otworz()
        zbieracz = self.zbieraj(identyfikator)
        self.assertTrue(zbieracz.czekaj(lambda z: "start" in z.typy()))
        self.zegar_terminali.przesun(75)
        lista = self.terminale.lista()
        self.assertEqual(len(lista), 1)
        t = lista[0]
        self.assertEqual((t["id"], t["serwer"], t["stan"], t["czas_s"], t["bezczynny_s"], t["polaczony"]), (identyfikator, "danaco-nexus", "dziala", 75, 75, True))
        self.assertEqual(t["jednostka"], "danaco-diagnostic-terminal-" + identyfikator + ".service")
        self.assertNotIn(self.sesja, json.dumps(lista))
        wpisy = conn_terminals.zbierz_terminale(self.kontekst_conn_terminalsi())
        self.assertEqual([(w["id_krotki"], w["cel"], w["typ"], w["stan"], w["pochodzenie"], w["mozna_zamknac"]) for w in wpisy], [(identyfikator[:8], "danaco-nexus", "lokalny", "dziala", "usluga", True)])
        self.assertEqual(wpisy[0]["czas_s"], 75)

    def test_jednostki_bez_wpisu_w_pamieci_sa_osierocone_obce_lub_zdalne(self) -> None:
        port = self.u.port
        osierocona = f"danaco-diagnostic-terminal-{port}-{ID_DRUGIEGO}.service"
        inna = f"danaco-diagnostic-terminal-9999-{ID_INNEGO}.service"
        zdalna = f"danaco-diagnostic-terminal-{port}-{ID_ZDALNEGO}.service"
        zatrzymana = f"danaco-diagnostic-terminal-{port}-{'e' * 32}.service"
        self.jednostki = {
            osierocona: blok(osierocona), inna: blok(inna),
            zdalna: blok(zdalna, ExecStart="{ path=/usr/bin/ssh ; argv[]=/usr/bin/ssh -F /etc/x -tt -o ControlPath=none danaco-server-ssh bash -l ; ignore_errors=no }"),
            zatrzymana: blok(zatrzymana, aktywna=False),
        }
        wpisy = {w["id"]: w for w in conn_terminals.zbierz_terminale(self.kontekst_conn_terminalsi())}
        self.assertEqual(set(wpisy), {ID_DRUGIEGO, ID_INNEGO, ID_ZDALNEGO})
        self.assertEqual((wpisy[ID_DRUGIEGO]["pochodzenie"], wpisy[ID_DRUGIEGO]["konto"], wpisy[ID_DRUGIEGO]["procesy"], wpisy[ID_DRUGIEGO]["od"]), ("osierocona", "danaco-official", 3, POCZATEK_ISO))
        self.assertEqual(wpisy[ID_INNEGO]["pochodzenie"], "inna-usluga")
        self.assertEqual((wpisy[ID_ZDALNEGO]["typ"], wpisy[ID_ZDALNEGO]["cel"]), ("zdalny", "danaco-server-ssh"))

    def test_proces_odczytu_bez_uslugi_nie_ma_pamieci_ale_widzi_jednostki(self) -> None:
        conn_terminals.zarejestruj(None)
        jednostka = f"danaco-diagnostic-terminal-18999-{ID_DRUGIEGO}.service"
        self.jednostki = {jednostka: blok(jednostka)}
        wynik = conn_terminals.odczytaj(self.kontekst_conn_terminalsi())
        self.assertFalse(wynik["w_pamieci_uslugi"])
        self.assertEqual([(t["id"], t["pochodzenie"]) for t in wynik["terminale"]], [(ID_DRUGIEGO, "jednostka")])
        self.assertEqual(wynik["limity"]["ogolem"], 6)

    def test_zamkniecie_po_id_zamyka_prawdziwy_terminal_bez_sesji_logowania(self) -> None:
        identyfikator = self.otworz()
        self.assertFalse(self.terminale.zamknij_po_id("0" * 32))
        self.assertTrue(self.terminale.zamknij_po_id(identyfikator))
        koniec = self.koniec(identyfikator)
        self.assertEqual(koniec["powod"], "uzytkownik")
        self.assertEqual(self.terminale.lista()[0]["stan"], "zakonczony")
        self.assertIn(["systemctl", "stop", "danaco-diagnostic-terminal-" + identyfikator + ".service"], self.polecenia)

    def test_blad_odczytu_jednostek_nie_gasi_reszty_odczytu(self) -> None:
        with mock.patch.object(conn_terminals, "_jednostki_terminali", side_effect=conn_terminals.BladZrodla("systemctl nie odpowiada")):
            wynik = conn_terminals.odczytaj(self.kontekst_conn_terminalsi())
        self.assertEqual((wynik["terminale"], wynik["terminale_blad"]), ([], "systemctl nie odpowiada"))
        self.assertIn("konta", wynik["multipleksery"])


class TestMultiplekserow(PodstawaLacznosciTerminali):
    def test_wymienia_sesje_kont_bez_podlaczania(self) -> None:
        proc = FalszywyProc(self.katalog)
        proc.dodaj(700, "tmux: server", argv=["tmux", "new", "-s", "ogolny"])
        proc.dodaj(701, "screen", argv=["SCREEN", "-S", "zadanie"])
        proc.dodaj(702, "bash", argv=["bash"])
        polecenia: list[list[str]] = []

        def wykonawca(argv: list[str], czas: float) -> tuple[int, str]:
            polecenia.append(argv)
            if "tmux" in argv:
                return 0, TMUX
            if "screen" in argv:
                return 1, SCREEN
            return 1, ""
        k = self.kontekst(self.u, proc=proc, wykonawca=wykonawca)
        with mock.patch.object(conn_terminals.pwd, "getpwuid", return_value=KONTO_PROBNE):
            wynik = conn_terminals.zbierz_multipleksery(k)
        self.assertEqual(wynik["konta"][0]["konto"], "anna")
        serwery = {s["rodzaj"]: s for s in wynik["konta"][0]["serwery"]}
        self.assertEqual([s["nazwa"] for s in serwery["tmux"]["sesje"]], ["ogolny", "praca"])
        self.assertEqual(len(serwery["screen"]["sesje"]), 3)
        self.assertEqual(len(polecenia), 2)
        for argv in polecenia:
            self.assertFalse(ZAKAZANE_ARGUMENTY & set(argv), argv)
            self.assertIn("--reuid=anna", argv)
        self.assertTrue(any("list-sessions" in argv for argv in polecenia))
        self.assertTrue(any(argv[-2:] == ["screen", "-ls"] for argv in polecenia))
        self.assertIn("Tylko wykaz", wynik["uwaga"])

    def test_bez_serwera_i_odmowa_konta(self) -> None:
        proc = FalszywyProc(self.katalog)
        proc.dodaj(700, "tmux: server")
        with mock.patch.object(conn_terminals.pwd, "getpwuid", return_value=KONTO_PROBNE):
            nie_dziala = conn_terminals.zbierz_multipleksery(self.kontekst(self.u, proc=proc, wykonawca=lambda a, c: (1, "no server running on /tmp/tmux-1500/default\n")))
            odmowa = conn_terminals.zbierz_multipleksery(self.kontekst(self.u, proc=proc, wykonawca=lambda a, c: (1, "setpriv: setresuid failed: Operation not permitted\n")))
        self.assertEqual([(s["dostep"], s["sesje"]) for s in nie_dziala["konta"][0]["serwery"]], [(True, [])])
        self.assertEqual([(s["dostep"], s["sesje"]) for s in odmowa["konta"][0]["serwery"]], [(False, [])])
        self.assertIn("setresuid", odmowa["konta"][0]["serwery"][0]["powod"])

    def test_konta_systemowe_i_bez_powloki_sa_pomijane(self) -> None:
        proc = FalszywyProc(self.katalog)
        proc.dodaj(700, "tmux: server")
        for wpis in (pwd.struct_passwd(("systemowy", "x", 120, 120, "", "/", "/bin/bash")), pwd.struct_passwd(("usluga", "x", 1600, 1600, "", "/", "/usr/sbin/nologin")),
                     pwd.struct_passwd(("Zle Nazwa", "x", 1700, 1700, "", "/", "/bin/bash"))):
            with self.subTest(konto=wpis.pw_name), mock.patch.object(conn_terminals.pwd, "getpwuid", return_value=wpis):
                self.assertEqual(conn_terminals.konta_z_multiplekserami(self.kontekst(self.u, proc=proc)), {})


class TestAkcjiZamknieciaTerminala(PodstawaZarzadzania):
    """Pełna droga akcji: przygotuj (opis, ryzyko, token) → wykonaj (zamknięcie i weryfikacja jednostki) → wpis w dzienniku akcji."""

    def setUp(self) -> None:
        super().setUp()
        self.jednostki: dict[str, str] = {}
        self.aktywne: set[str] = set()
        self.polecenia = []
        self.polecenia_terminala: list[list[str]] = []
        self.wpisy_terminala: list[tuple[int, str]] = []
        zalozenie = mock.patch.object(terminal, "dziennik", Dziennik(wyslij=lambda p, t: self.wpisy_terminala.append((p, t))))
        zalozenie.start()
        self.addCleanup(zalozenie.stop)
        self.terminale = Terminale(lambda: self.u, self.uw, FalszywyZegar(5000.0), polecenie=lambda serwer, identyfikator, katalog, konsola=None: (["/bin/sh"], "danaco-diagnostic-terminal-" + identyfikator),
                                   uruchom_polecenie=lambda argv, limit: (self.polecenia_terminala.append(argv) or (0, "")))
        self.addCleanup(self.terminale.zatrzymaj)
        self.sesja = zaloguj(self.uw)
        conn_terminals.zarejestruj(self.terminale)
        self.addCleanup(conn_terminals.zarejestruj, None)
        self.addCleanup(setattr, conn_terminals, "spij", conn_terminals.spij)
        conn_terminals.spij = lambda _s: None

    def symuluj(self, argv: list[str]) -> tuple[int, str] | None:
        if argv[:2] == ["systemctl", "list-units"]:
            return 0, json.dumps([{"unit": n, "load": "loaded"} for n in self.jednostki])
        if argv[:2] == ["systemctl", "show"] and len(argv) == 6:
            return 0, "ActiveState=" + ("active" if argv[-1] in self.aktywne else "inactive") + "\n"
        if argv[:2] == ["systemctl", "show"]:
            return 0, "\n".join(self.jednostki[n] for n in argv[6:] if n in self.jednostki)
        if argv[:2] == ["systemctl", "stop"]:
            self.aktywne.discard(argv[2])
            return 0, ""
        return None

    def otworz(self) -> str:
        return self.terminale.otworz("danaco-nexus", 100, 30, self.sesja, "10.0.0.1")["id"]

    def test_walidacja_celu(self) -> None:
        for cel in ({}, None, {"id": "abc"}, {"id": "A" * 32}, {"id": ID_DRUGIEGO, "x": 1}, {"id": 5}, "x"):
            with self.subTest(cel=cel):
                self.assertEqual(self.kod_bledu(self.przygotuj, "close-terminal", cel), "zle-zadanie")
        self.assertIn("close-terminal", conn_terminals.AKCJE)

    def test_terminal_spoza_pamieci_zatrzymuje_jednostke_i_sprawdza_stan(self) -> None:
        jednostka = f"danaco-diagnostic-terminal-9999-{ID_DRUGIEGO}.service"
        self.jednostki = {jednostka: blok(jednostka)}
        self.aktywne = {jednostka}
        opis = self.przygotuj("close-terminal", {"id": ID_DRUGIEGO})
        self.assertIn("Zamknąć terminal bbbbbbbb", opis["opis"])
        self.assertEqual((opis["ryzyko"], opis["odwracalne"]), ("niskie", "nie"))
        self.assertTrue(any("nie jest w pamięci tej usługi" in o for o in opis["ostrzezenia"]))
        self.assertIn(("Konto", "danaco-official"), [(s["etykieta"], s["wartosc"]) for s in opis["szczegoly"]])
        wynik = self.wykonaj(opis["token"])
        self.assertTrue(wynik["ok"])
        self.assertIn("nie działa", wynik["komunikat"])
        self.assertFalse(wynik["szczegoly"]["w_pamieci_uslugi"])
        self.assertIn(["systemctl", "stop", jednostka], self.wewnetrzne())
        self.assertTrue(any("close-terminal" in t and "wykonanie" in t for _, t in self.wpisy), self.wpisy)

    def test_terminal_z_pamieci_jest_zamykany_przez_usluge(self) -> None:
        identyfikator = self.otworz()
        jednostka = f"danaco-diagnostic-terminal-{identyfikator}.service"
        self.jednostki = {jednostka: blok(jednostka, TasksCurrent="1")}
        opis = self.przygotuj("close-terminal", {"id": identyfikator})
        self.assertEqual(opis["ryzyko"], "srednie")
        self.assertFalse(any("nie jest w pamięci" in o for o in opis["ostrzezenia"]))
        wynik = self.wykonaj(opis["token"])
        self.assertTrue(wynik["szczegoly"]["w_pamieci_uslugi"])
        self.assertEqual(self.terminale.lista()[0]["stan"], "zakonczony")
        self.assertIn(["systemctl", "stop", jednostka], self.polecenia_terminala)

    def test_znikniecie_terminala_miedzy_przygotowaniem_a_wykonaniem(self) -> None:
        jednostka = f"danaco-diagnostic-terminal-9999-{ID_DRUGIEGO}.service"
        self.jednostki = {jednostka: blok(jednostka)}
        opis = self.przygotuj("close-terminal", {"id": ID_DRUGIEGO})
        self.jednostki = {}
        self.assertEqual(self.kod_bledu(self.wykonaj, opis["token"]), "cel-zmienil-sie")
        self.assertEqual(self.kod_bledu(self.przygotuj, "close-terminal", {"id": ID_INNEGO}), "cel-zmienil-sie")

    def test_jednostka_ktora_dalej_dziala_to_blad_wykonania(self) -> None:
        jednostka = f"danaco-diagnostic-terminal-9999-{ID_DRUGIEGO}.service"
        self.jednostki = {jednostka: blok(jednostka)}
        self.aktywne = {jednostka}
        stary = self.symuluj

        def uparta(argv: list[str]) -> tuple[int, str] | None:
            return (0, "") if argv[:2] == ["systemctl", "stop"] else stary(argv)
        self.symuluj = uparta  # type: ignore[method-assign]
        opis = self.przygotuj("close-terminal", {"id": ID_DRUGIEGO})
        with mock.patch.object(conn_terminals, "LIMIT_ZAMKNIECIA_S", 0.0):
            self.assertEqual(self.kod_bledu(self.wykonaj, opis["token"]), "blad-wykonania")

    def test_drugi_serwer_dostaje_polecenie_podpisane_z_tym_samym_celem(self) -> None:
        self.sasiedzi.odpowiedzi.append({"ok": True, "opis": "Zamknąć terminal?", "skutek": "", "ostrzezenia": [], "ryzyko": "niskie", "ryzyko_opis": "x", "odwracalne": "nie", "cofniecie": "", "szczegoly": []})
        self.przygotuj("close-terminal", {"id": ID_DRUGIEGO}, serwer="danaco-server")
        serwer, tresc, _ = self.sasiedzi.wyslane[0]
        self.assertEqual((serwer, tresc["akcja"], tresc["cel"], tresc["tryb"]), ("danaco-server", "close-terminal", {"id": ID_DRUGIEGO}, "przygotuj"))


class TestTrasApi(PodstawaSerwera):
    def setUp(self) -> None:
        super().setUp()
        self.odczyty = mock.Mock()
        self.odczyty.odczytaj.return_value = {"serwer": "danaco-nexus", "terminale": [], "zebrano": "2026-10-21T10:00:00Z"}
        self.usluga.odczyty = self.odczyty
        self.sesja = self.zaloguj()
        self.naglowki = {"Origin": "null", "Authorization": "Bearer " + self.sesja}

    def test_trasy_wymagaja_sesji(self) -> None:
        for sciezka in ("/api/connectivity/tunnel", "/api/connectivity/terminals"):
            with self.subTest(sciezka=sciezka):
                status, _, dane = self.json("POST", sciezka, {"serwer": "danaco-nexus"})
                self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
                status, _, dane = self.json("POST", sciezka, {"serwer": "danaco-nexus"}, {"Origin": "http://zly.example", "Authorization": "Bearer " + self.sesja})
                self.assertEqual((status, dane["kod"]), (403, "zrodlo-niedozwolone"))
        self.odczyty.odczytaj.assert_not_called()

    def test_odczyty_wskazanego_serwera(self) -> None:
        status, _, dane = self.json("POST", "/api/connectivity/terminals", {"serwer": "danaco-server"}, self.naglowki)
        self.assertEqual((status, dane["ok"], dane["terminale"]), (200, True, []))
        self.odczyty.odczytaj.assert_called_with("danaco-server", "connectivity-terminals", None)
        self.json("POST", "/api/connectivity/tunnel", {"serwer": "danaco-nexus"}, self.naglowki)
        self.odczyty.odczytaj.assert_called_with("danaco-nexus", "connectivity-tunnel", None)

    def test_brak_serwera_i_blad_drugiego_serwera(self) -> None:
        status, _, dane = self.json("POST", "/api/connectivity/tunnel", {}, self.naglowki)
        self.assertEqual(dane["kod"], "serwer-nieznany")
        self.assertGreaterEqual(status, 400)
        self.odczyty.odczytaj.side_effect = BladAkcji("serwer-niedostepny", "Nie udało się połączyć z serwerem danaco-server przez SSH.")
        status, _, dane = self.json("POST", "/api/connectivity/terminals", {"serwer": "danaco-server"}, self.naglowki)
        self.assertEqual(dane["kod"], "serwer-niedostepny")
        self.assertGreaterEqual(status, 400)

    def test_metoda_get_jest_odrzucona(self) -> None:
        status, _, dane = self.json("GET", "/api/connectivity/tunnel", None, self.naglowki)
        self.assertEqual((status, dane["ok"]), (405, False))
