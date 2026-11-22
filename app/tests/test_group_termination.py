# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import json
import subprocess
import sys
import time
from typing import Any
from pathlib import Path
from unittest import mock

from danaco_diagnostic import actions as modul_akcji
from danaco_diagnostic import directory_check, session_processes, group_termination
from danaco_diagnostic.context import Kontekst
from danaco_diagnostic.authentication import BladAkcji

from .base import LIMIT_AWARYJNY_S, FalszywyProc, czekaj_az
from .test_actions import PodstawaAkcji, start_procesu

SPI = "import time; print('gotowy', flush=True); time.sleep(300)"
UPARTY = "import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); print('gotowy', flush=True); time.sleep(300)"
PLAYWRIGHT = ["node", "/opt/node/bin/playwright", "mcp", "--headless"]
CHROME = ["/opt/pw/chromium-1243/chrome-linux64/chrome", "--headless"]
MARTWY_WLASCICIEL = {"CLAUDE_PID": "4000000"}


def czas_rozruchu_systemu() -> int:
    with open("/proc/stat", encoding="utf-8") as plik:
        for wiersz in plik:
            if wiersz.startswith("btime "):
                return int(wiersz.split()[1])
    raise OSError("brak btime")


class PodstawaPozostalosci(PodstawaAkcji):
    """Prawdziwe procesy `sleep` z python -c, a ocena (drzewo, cgroup, wiek) z podrobionego /proc o tych samych numerach i czasach startu."""

    def setUp(self) -> None:
        super().setUp()
        self.proc = FalszywyProc(self.katalog, czas_rozruchu=czas_rozruchu_systemu())
        self.dzieci: list[subprocess.Popen] = []
        self.addCleanup(self.sprzatnij)
        zalozenie = mock.patch.object(directory_check, "MIN_WIEK_POZOSTALOSCI_S", 0)
        zalozenie.start()
        self.addCleanup(zalozenie.stop)
        self.akcje._kontekst = self.kontekst_mocka

    def kontekst_mocka(self, z_kontenerami: bool = False) -> Kontekst:
        k = Kontekst(self.u, self.akcje.poprzednia, wykonawca=self.wykonawca, korzen=self.korzen, proc=self.proc.korzen)
        session_processes.podlacz(k)
        return k

    def sprzatnij(self) -> None:
        for dziecko in self.dzieci:
            if dziecko.poll() is None:
                dziecko.kill()
            dziecko.wait()
            if dziecko.stdout is not None:
                dziecko.stdout.close()

    def uruchom(self, kod: str = SPI) -> subprocess.Popen:
        dziecko = subprocess.Popen([sys.executable, "-c", kod], stdout=subprocess.PIPE, text=True)
        self.dzieci.append(dziecko)
        self.assertEqual(dziecko.stdout.readline().strip(), "gotowy")
        return dziecko

    def wpisz_w_proc(self, dziecko: subprocess.Popen, comm: str, argv: list[str], ppid: int, **pola: Any) -> None:
        self.proc.dodaj(dziecko.pid, comm, ppid=ppid, argv=argv, uid=0, start=int(start_procesu(dziecko.pid)), cgroup="/user.slice/user-0.slice/session-9.scope", **pola)

    def przegladarka(self, pomocnik_ppid: int = 1, kod: str = SPI) -> tuple[subprocess.Popen, subprocess.Popen]:
        """Pomocnik `playwright mcp` i jego Chrome jako prawdziwe procesy; zwraca (pomocnik, chrome)."""
        pomocnik, chrome = self.uruchom(kod), self.uruchom(kod)
        self.wpisz_w_proc(pomocnik, "node", PLAYWRIGHT, ppid=pomocnik_ppid, pss_kb=1000, srodowisko=MARTWY_WLASCICIEL)
        self.wpisz_w_proc(chrome, "chrome", CHROME, ppid=pomocnik.pid, pss_kb=2000)
        return pomocnik, chrome

    def zyje(self, dziecko: subprocess.Popen) -> bool:
        return dziecko.poll() is None


class TestZakonczeniaPozostalosci(PodstawaPozostalosci):
    def test_podglad_pokazuje_procesy_i_pamiec_bez_pola_do_wpisania(self) -> None:
        pomocnik, chrome = self.przegladarka()
        odp = self.przygotuj("zakoncz-pozostalosci", {"wszystkie": True})
        self.assertIn("Zakończyć 2 procesy (Przeglądarka zakończonej sesji Claude)", odp["opis"])
        self.assertNotIn("potwierdzenie_dodatkowe", odp)
        self.assertEqual(odp["odwracalne"], "nie")
        etykiety = {s["etykieta"]: s["wartosc"] for s in odp["szczegoly"]}
        self.assertIn("2 procesy", etykiety["Grupy"])
        self.assertIn("2,9 MiB", etykiety["Procesów razem"])
        self.assertIn("chrome", etykiety[f"PID {chrome.pid}"])
        self.assertIn("2,0 MiB", etykiety[f"PID {chrome.pid}"])
        self.assertIn("node playwright", etykiety[f"PID {pomocnik.pid}"])
        self.assertTrue(self.zyje(pomocnik) and self.zyje(chrome))

    def test_wykonanie_konczy_procesy_i_zostawia_wpis_w_dzienniku(self) -> None:
        pomocnik, chrome = self.przegladarka()
        token = self.przygotuj("zakoncz-pozostalosci", {"wszystkie": True})["token"]
        wynik = self.wykonaj(token)
        self.assertTrue(wynik["ok"])
        self.assertIn("Zakończono 2 procesy z 2", wynik["komunikat"])
        self.assertIn(str(pomocnik.pid), wynik["komunikat"])
        self.assertIn(str(chrome.pid), wynik["komunikat"])
        self.assertEqual((wynik["szczegoly"]["zakonczone"], wynik["szczegoly"]["silowo"], wynik["szczegoly"]["nadal_dzialaja"]), (2, 0, 0))
        pomocnik.wait(timeout=LIMIT_AWARYJNY_S)
        chrome.wait(timeout=LIMIT_AWARYJNY_S)
        wpisy = [w for w in self.dziennik.ostatnie_akcje(10) if w.get("akcja") == "zakoncz-pozostalosci" and w.get("zdarzenie") == "wykonanie"]
        self.assertEqual(len(wpisy), 1)
        self.assertEqual(wpisy[0]["cel"], {"wszystkie": True})
        self.assertIn("Zakończono 2 procesy", wpisy[0]["komunikat"])

    def test_samo_przygotowanie_i_obcy_token_nic_nie_koncza(self) -> None:
        pomocnik, chrome = self.przegladarka()
        token = self.przygotuj("zakoncz-pozostalosci", {"wszystkie": True})["token"]
        self.assertEqual(self.kod_bledu(self.wykonaj, token + "x"), "token-niewazny")
        time.sleep(0.2)
        self.assertTrue(self.zyje(pomocnik) and self.zyje(chrome))

    def test_jedna_grupa_nie_rusza_pozostalych(self) -> None:
        pierwszy, chrome_pierwszego = self.przegladarka()
        drugi, chrome_drugiego = self.przegladarka()
        grupa = f"przegladarka:{pierwszy.pid}:{start_procesu(pierwszy.pid)}"
        token = self.przygotuj("zakoncz-pozostalosci", {"grupa": grupa})["token"]
        self.wykonaj(token)
        pierwszy.wait(timeout=LIMIT_AWARYJNY_S)
        chrome_pierwszego.wait(timeout=LIMIT_AWARYJNY_S)
        time.sleep(0.2)
        self.assertTrue(self.zyje(drugi) and self.zyje(chrome_drugiego))

    def test_nowa_pozostalosc_z_chwili_po_podgladzie_nie_jest_ruszana(self) -> None:
        pomocnik, chrome = self.przegladarka()
        token = self.przygotuj("zakoncz-pozostalosci", {"wszystkie": True})["token"]
        nowy, nowy_chrome = self.przegladarka()
        wynik = self.wykonaj(token)
        pomocnik.wait(timeout=LIMIT_AWARYJNY_S)
        chrome.wait(timeout=LIMIT_AWARYJNY_S)
        time.sleep(0.2)
        self.assertTrue(self.zyje(nowy) and self.zyje(nowy_chrome))
        self.assertIn("nowych pozostałości", wynik["komunikat"])

    def test_numer_uzyty_przez_inny_program_jest_pomijany(self) -> None:
        pomocnik, chrome = self.przegladarka()
        token = self.przygotuj("zakoncz-pozostalosci", {"wszystkie": True})["token"]
        # ten sam numer, inny czas startu: w /proc jest już „inny program”
        self.proc.dodaj(chrome.pid, "chrome", ppid=pomocnik.pid, argv=CHROME, uid=0, start=int(start_procesu(chrome.pid)) + 5000, cgroup="/user.slice/user-0.slice/session-9.scope")
        wynik = self.wykonaj(token)
        pomocnik.wait(timeout=LIMIT_AWARYJNY_S)
        time.sleep(0.2)
        self.assertTrue(self.zyje(chrome))
        self.assertEqual(wynik["szczegoly"]["zakonczone"], 1)

    def test_sesja_ktora_wrocila_do_zycia_chroni_procesy(self) -> None:
        pomocnik, chrome = self.przegladarka()
        token = self.przygotuj("zakoncz-pozostalosci", {"wszystkie": True})["token"]
        zyjacy = self.uruchom()
        self.proc.dodaj(zyjacy.pid, "2.1.286", ppid=1, uid=0, start=int(start_procesu(zyjacy.pid)), argv=["/home/admin/.claude/remote/ccd-cli/2.1.286", "--output-format", "stream-json"],
                        cgroup="/user.slice/user-0.slice/session-9.scope")
        self.proc.dodaj(pomocnik.pid, "node", ppid=zyjacy.pid, argv=PLAYWRIGHT, uid=0, start=int(start_procesu(pomocnik.pid)), cgroup="/user.slice/user-0.slice/session-9.scope")
        self.assertEqual(self.kod_bledu(self.wykonaj, token), "cel-zmienil-sie")
        time.sleep(0.2)
        self.assertTrue(self.zyje(pomocnik) and self.zyje(chrome) and self.zyje(zyjacy))

    def test_brak_pozostalosci_i_wygasniety_podglad(self) -> None:
        self.assertEqual(self.kod_bledu(self.przygotuj, "zakoncz-pozostalosci", {"wszystkie": True}), "cel-zmienil-sie")
        self.przegladarka()
        token = self.przygotuj("zakoncz-pozostalosci", {"wszystkie": True})["token"]
        with mock.patch.object(group_termination, "WAZNOSC_PODGLADU_S", -1.0):
            self.assertEqual(self.kod_bledu(self.wykonaj, token), "cel-zmienil-sie")

    def test_zywa_przegladarka_aktywnej_sesji_nie_trafia_do_planu(self) -> None:
        zyjacy = self.uruchom()
        self.proc.dodaj(zyjacy.pid, "2.1.286", ppid=1, uid=0, start=int(start_procesu(zyjacy.pid)), argv=["/home/admin/.claude/remote/ccd-cli/2.1.286", "--output-format", "stream-json"],
                        cgroup="/user.slice/user-0.slice/session-9.scope")
        self.przegladarka(pomocnik_ppid=zyjacy.pid)
        self.assertEqual(self.kod_bledu(self.przygotuj, "zakoncz-pozostalosci", {"wszystkie": True}), "cel-zmienil-sie")

    def test_proces_ktory_nie_reaguje_na_prosbe_jest_konczony_silowo(self) -> None:
        upart = self.uruchom(UPARTY)
        grzeczny = self.uruchom()
        self.wpisz_w_proc(upart, "node", PLAYWRIGHT, ppid=1, srodowisko=MARTWY_WLASCICIEL)
        self.wpisz_w_proc(grzeczny, "chrome", CHROME, ppid=upart.pid)
        k = self.kontekst_mocka()
        plan = group_termination.zbuduj_plan(k, {"wszystkie": True})
        poczatek = time.monotonic()
        # Czasy prośby i siły są wejściem funkcji, więc podane z zapasem na opóźnienia przy obciążeniu (uparty proces i tak czeka cały czas prośby).
        czas_prosby_s, czas_sily_s = 2.0, 20.0
        wynik = group_termination.zakoncz_zestaw(k, plan.procesy, czas_prosby_s=czas_prosby_s, czas_sily_s=czas_sily_s)
        self.assertEqual(sorted(p.pid for p in wynik.silowo), [upart.pid])
        self.assertEqual([p.pid for p in wynik.po_prosbie], [grzeczny.pid])
        self.assertEqual(wynik.nadal_dzialaja, [])
        # Funkcja nie może czekać dłużej niż suma własnych limitów (pełne czekanie siły oznaczałoby, że SIGKILL nie zadziałał).
        self.assertLess(time.monotonic() - poczatek, czas_prosby_s + czas_sily_s)
        upart.wait(timeout=LIMIT_AWARYJNY_S)
        self.assertEqual(upart.returncode, -9)
        self.assertEqual(grzeczny.wait(timeout=LIMIT_AWARYJNY_S), -15)
        opis = group_termination.opis_wyniku(wynik, plan, 0)
        self.assertIn("zakończono je siłą", opis["komunikat"])
        self.assertEqual(opis["szczegoly"]["silowo"], 1)

    def test_plan_z_podgladu_przezywa_osobny_proces_wykonania(self) -> None:
        pomocnik, chrome = self.przegladarka()
        token = self.przygotuj("zakoncz-pozostalosci", {"wszystkie": True})["token"]
        plik = self.u.katalog_stanu / group_termination.PLIK_PLANOW
        self.assertEqual(plik.stat().st_mode & 0o777, 0o600)
        # wykonanie w świeżym obiekcie bez pamięci poprzedniego (jak polecenie podpisane uruchomione jako osobny proces)
        drugi = type(self.akcje)(self.u, self.uw, self.sasiedzi, poprzednia={}, wykonawca=self.wykonawca, korzen=self.korzen)
        drugi._kontekst = lambda z_kontenerami=False: Kontekst(self.u, drugi.poprzednia, wykonawca=self.wykonawca, korzen=self.korzen, proc=self.proc.korzen)
        wynik = drugi.wykonaj({"token": token, "haslo": "probne-haslo-123"}, "10.0.0.1")
        self.assertEqual(wynik["szczegoly"]["zakonczone"], 2)
        pomocnik.wait(timeout=LIMIT_AWARYJNY_S)
        chrome.wait(timeout=LIMIT_AWARYJNY_S)
        self.assertNotIn("wszystkie", json.loads(plik.read_text(encoding="utf-8")))

    def test_zombie_i_proces_ktory_zniknal_przed_sygnalem_nie_sa_liczone_jako_zakonczone(self) -> None:
        pomocnik, chrome = self.przegladarka()
        zombie = self.uruchom()
        self.wpisz_w_proc(zombie, "node", PLAYWRIGHT, ppid=1, srodowisko=MARTWY_WLASCICIEL)
        k = self.kontekst_mocka()
        plan = group_termination.zbuduj_plan(k, {"wszystkie": True})
        zombie.kill()
        # dziecko testu nie jest odbierane, więc zostaje zombie
        czekaj_az(lambda: "Z" in Path(f"/proc/{zombie.pid}/stat").read_text(encoding="utf-8").rsplit(")", 1)[1][:3])
        self.proc.dodaj(zombie.pid, "node", stan="Z", ppid=1, argv=PLAYWRIGHT, uid=0, start=int(start_procesu(zombie.pid)), cgroup="/user.slice/user-0.slice/session-9.scope", srodowisko=MARTWY_WLASCICIEL)
        wynik = group_termination.zakoncz_zestaw(k, plan.procesy, czas_prosby_s=15.0, czas_sily_s=15.0)
        self.assertIn(zombie.pid, [p.pid for p in wynik.zniknely])
        self.assertNotIn(zombie.pid, [p.pid for p in wynik.po_prosbie + wynik.silowo])
        opis = group_termination.opis_wyniku(wynik, plan, 0)
        self.assertEqual(opis["szczegoly"]["silowo"], 0)
        self.assertEqual(opis["szczegoly"]["zakonczone"], 2)
        pomocnik.wait(timeout=LIMIT_AWARYJNY_S)
        chrome.wait(timeout=LIMIT_AWARYJNY_S)

    def test_zniknieta_wczesniej_pozycja_nie_psuje_wyniku(self) -> None:
        pomocnik, chrome = self.przegladarka()
        k = self.kontekst_mocka()
        plan = group_termination.zbuduj_plan(k, {"wszystkie": True})
        chrome.kill()
        chrome.wait()
        wynik = group_termination.zakoncz_zestaw(k, plan.procesy, czas_prosby_s=15.0, czas_sily_s=15.0)
        self.assertEqual(len(wynik.zniknely) + len(wynik.po_prosbie), 2)
        pomocnik.wait(timeout=LIMIT_AWARYJNY_S)


class TestSkutkuZakonczenia(PodstawaPozostalosci):
    """Komunikat o odmowie systemu albo procesie, który nadal działa, nie może kończyć się „ok” w historii napraw."""

    def proces(self, pid: int) -> group_termination.Proces:
        return mock.Mock(pid=pid, start="1")

    def test_skutek_wyniku_ok_czesciowo_brak(self) -> None:
        a, b, c = self.proces(1), self.proces(2), self.proces(3)
        wynik = group_termination.Wynik
        self.assertEqual(group_termination.skutek(wynik(po_prosbie=[a, b])), "ok")
        self.assertEqual(group_termination.skutek(wynik(zniknely=[a, b])), "ok")
        self.assertEqual(group_termination.skutek(wynik(po_prosbie=[a], silowo=[b])), "ok")
        self.assertEqual(group_termination.skutek(wynik(po_prosbie=[a], odmowa=[b])), "czesciowo")
        self.assertEqual(group_termination.skutek(wynik(silowo=[a], nadal_dzialaja=[b, c])), "czesciowo")
        self.assertEqual(group_termination.skutek(wynik(odmowa=[a, b])), "brak")
        self.assertEqual(group_termination.skutek(wynik(nadal_dzialaja=[a], zniknely=[])), "brak")

    def test_opis_wyniku_niesie_skutek_obok_komunikatu(self) -> None:
        pomocnik, chrome = self.przegladarka()
        k = self.kontekst_mocka()
        plan = group_termination.zbuduj_plan(k, {"wszystkie": True})
        wynik = group_termination.zakoncz_zestaw(k, plan.procesy, czas_prosby_s=15.0, czas_sily_s=15.0)
        self.assertEqual(group_termination.opis_wyniku(wynik, plan, 0)["skutek"], "ok")
        pomocnik.wait(timeout=LIMIT_AWARYJNY_S)
        chrome.wait(timeout=LIMIT_AWARYJNY_S)
        odmowa = group_termination.Wynik(odmowa=plan.procesy[:1], po_prosbie=plan.procesy[1:])
        opis = group_termination.opis_wyniku(odmowa, plan, 0)
        self.assertEqual(opis["skutek"], "czesciowo")
        self.assertIn("System nie pozwolił zakończyć", opis["komunikat"])

    def test_wykonanie_konczy_procesy_ze_skutkiem_ok_w_dzienniku(self) -> None:
        pomocnik, chrome = self.przegladarka()
        wynik = self.wykonaj(self.przygotuj("zakoncz-pozostalosci", {"wszystkie": True})["token"])
        self.assertEqual(wynik["skutek"], "ok")
        (wpis,) = [w for w in self.dziennik.ostatnie_akcje(10) if w.get("akcja") == "zakoncz-pozostalosci" and w.get("zdarzenie") == "wykonanie"]
        self.assertEqual((wpis["wynik"], wpis["skutek"]), ("ok", "ok"))
        pomocnik.wait(timeout=LIMIT_AWARYJNY_S)
        chrome.wait(timeout=LIMIT_AWARYJNY_S)

    def test_odmowa_systemu_zapisuje_w_historii_czesciowo_albo_blad_a_nie_ok(self) -> None:
        pomocnik, chrome = self.przegladarka()
        token = self.przygotuj("zakoncz-pozostalosci", {"wszystkie": True})["token"]
        oryginal = group_termination._wyslij
        wyslane: list[int] = []

        def odmawia_pierwszemu(uchwyt: int, sygnal: int) -> bool | None:
            wyslane.append(uchwyt)
            return None if len(wyslane) == 1 else oryginal(uchwyt, sygnal)
        with mock.patch.object(group_termination, "_wyslij", odmawia_pierwszemu):
            wynik = self.wykonaj(token)
        self.assertEqual(wynik["skutek"], "czesciowo")
        (wpis,) = [w for w in self.dziennik.ostatnie_akcje(10) if w.get("akcja") == "zakoncz-pozostalosci" and w.get("zdarzenie") == "wykonanie"]
        self.assertEqual((wpis["wynik"], wpis["skutek"]), ("czesciowo", "czesciowo"))
        self.assertIn("System nie pozwolił zakończyć", wpis["komunikat"])
        for dziecko in (pomocnik, chrome):
            dziecko.kill()


class TestCeluIOdczytu(PodstawaAkcji):
    def test_cel_pozostalosci_przyjmuje_tylko_grupe_albo_wszystkie(self) -> None:
        sprawdz = modul_akcji._cel_pozostalosci
        self.assertEqual(sprawdz({"wszystkie": True}), {"wszystkie": True})
        self.assertEqual(sprawdz({"grupa": "przegladarka:1:2"}), {"grupa": "przegladarka:1:2"})
        for zly in ({}, None, {"wszystkie": False}, {"grupa": "../x"}, {"grupa": ""}, {"grupa": "a b"}, {"grupa": "a", "wszystkie": True}, {"grupa": 5}, {"grupa": "x" * 200}, "grupa"):
            with self.assertRaises(BladAkcji, msg=str(zly)) as kontekst:
                sprawdz(zly)
            self.assertEqual(kontekst.exception.kod, "zle-zadanie")

    def test_porzadek_procesow_jest_odczytem_bez_tokenu(self) -> None:
        self.assertIn("porzadek-procesow", modul_akcji.AKCJE_ODCZYTU)
        self.assertEqual(self.kod_bledu(self.przygotuj, "porzadek-procesow"), "zle-zadanie")

    def test_porzadek_drugiego_serwera_idzie_poleceniem_odczytu(self) -> None:
        self.sasiedzi.odpowiedzi.append({"ok": True, "komunikat": "Odczytano porządek procesów.", "szczegoly": {"serwer": "danaco-server", "grupy": []}})
        wynik = self.akcje.porzadek_serwera("danaco-server")
        self.assertEqual(wynik, {"serwer": "danaco-server", "grupy": []})
        self.assertEqual(self.sasiedzi.wyslane[0][1], {"akcja": "porzadek-procesow", "cel": {}, "tryb": "wykonaj"})
        self.assertEqual(self.kod_bledu(self.akcje.porzadek_serwera, "danaco-xyz"), "serwer-nieznany")

    def test_porzadek_lokalny_zwraca_grupy_z_kontekstu(self) -> None:
        with mock.patch.object(directory_check, "szczegoly", return_value={"serwer": "danaco-nexus", "grupy": []}) as odczyt:
            self.assertEqual(self.akcje.porzadek_serwera("danaco-nexus"), {"serwer": "danaco-nexus", "grupy": []})
        odczyt.assert_called_once()
