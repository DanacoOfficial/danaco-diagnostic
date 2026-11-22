# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import json
import signal
import subprocess
import sys
import syslog
import unittest
from pathlib import Path
from typing import Any, ClassVar
from unittest import mock

from danaco_diagnostic import actions as modul_akcji
from danaco_diagnostic import repair_history, vms, repair_verification
from danaco_diagnostic.actions import Akcje
from danaco_diagnostic.log import Dziennik
from danaco_diagnostic.vms import BladMaszyn
from danaco_diagnostic.authentication import BladAkcji, Uwierzytelnianie

from .base import HASLO_PROBNE, LIMIT_AWARYJNY_S, czekaj_az, ustawienia_probne
from .test_authentication import PodstawaUwierzytelniania

OBCY_PID = 4_000_000


def stat_procesu(pid: int) -> str:
    return Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")


def start_procesu(pid: int) -> str:
    stat = stat_procesu(pid)
    return stat[stat.rindex(")") + 2:].split()[19]


class FalszywiSasiedzi:
    def __init__(self) -> None:
        self.odpowiedzi: list[Any] = []
        self.wyslane: list[tuple[str, dict[str, Any], float]] = []

    def wyslij_polecenie(self, serwer: str, tresc: dict[str, Any], czas_s: float) -> dict[str, Any]:
        self.wyslane.append((serwer, tresc, czas_s))
        odpowiedz = self.odpowiedzi.pop(0)
        if isinstance(odpowiedz, Exception):
            raise odpowiedz
        return odpowiedz


STREFY = {"linux": {
    "strefa": "linux", "gniazda": 2, "wolne_gb": 26.4, "kolejka": [],
    "sesje": [{"konto": "admin", "zadanie": "admin-cli", "rola": "admin", "tryb": "praca", "gniazdo": 1, "gotowa": True, "trwa_s": 600, "bezczynna_s": 120, "operacji_w_toku": 0}],
    "maszyny": {"1": "działa", "2": "zatrzymana"},
}}


class PodstawaAkcji(PodstawaUwierzytelniania):
    def setUp(self) -> None:
        super().setUp()
        self.polecenia: list[list[str]] = []
        self.wpisy: list[tuple[int, str]] = []
        self.dziennik = Dziennik(wyslij=lambda poziom, tekst: self.wpisy.append((poziom, tekst)))
        self.dziennik.ustaw_katalog_akcji(self.katalog / "logi")
        zalozenie = mock.patch("danaco_diagnostic.actions.dziennik", self.dziennik)
        zalozenie.start()
        self.addCleanup(zalozenie.stop)
        # Kod odpowiedzi `pkcheck` (kontrola uprawnień przed przygotowaniem tunelu): 0 — polkit zezwala; testy odmowy ustawiają 1 albo 2. Konto testu nie jest rootem.
        self.pkcheck_rc = 0
        self.stan_uslugi = {"InvocationID": "aaa", "ActiveState": "active", "SubState": "running", "LoadState": "loaded", "Description": "Usługa próbna", "Result": "success"}
        self.po_restarcie = {"InvocationID": "bbb", "ActiveState": "active", "SubState": "running"}
        self.restart_zaplanowany = False
        spij = mock.patch("danaco_diagnostic.actions.time.sleep")
        spij.start()
        self.addCleanup(spij.stop)
        self.sasiedzi = FalszywiSasiedzi()
        self.u = ustawienia_probne(
            self.katalog, haslo_modul=str(self.modul), uslugi_restart=["danaco-*.service"], srodowiska_kod=str(self.katalog),
            sasiedzi=[{"serwer": "danaco-server", "adresy": ["http://10.77.0.1:8960"]}],
        )
        self.uw = Uwierzytelnianie(self.u, self.zegar, self.zegar_unix)
        self.uw.zwloka_po_bledzie_s = 0.0
        self.uw.zwloka_przy_spowolnieniu_s = 0.0
        self.korzen = self.katalog / "korzen"
        self.akcje = Akcje(self.u, self.uw, self.sasiedzi, wykonawca=self.wykonawca, sciezka_zrzutu_pamieci=str(self.katalog / "drop_caches"), korzen=self.korzen)

    def wykonawca(self, argv: list[str], czas_s: float) -> tuple[int, str]:
        self.polecenia.append(argv)
        if argv[:2] == ["systemctl", "show"]:
            return 0, "\n".join(f"{k}={v}" for k, v in {"Id": argv[-1], **self.stan_uslugi}.items()) + "\n"
        if argv[:2] == ["systemctl", "restart"]:
            self.stan_uslugi.update(self.po_restarcie)
            return 0, ""
        if argv[:2] == ["systemctl", "is-active"]:
            return (0, "active\n") if self.restart_zaplanowany else (3, "inactive\n")
        if argv[0] == "systemd-run":
            return 0, ""
        if argv[0] == "pkcheck":
            return self.pkcheck_rc, ""
        return 1, ""

    def przygotuj(self, akcja: str, cel: dict[str, Any] | None = None, serwer: str = "danaco-nexus", zrodlo: str = "10.0.0.1") -> dict[str, Any]:
        return self.akcje.przygotuj({"serwer": serwer, "akcja": akcja, "cel": cel if cel is not None else {}}, zrodlo)

    def wykonaj(self, token: str, haslo: str = HASLO_PROBNE, zrodlo: str = "10.0.0.1") -> dict[str, Any]:
        return self.akcje.wykonaj({"token": token, "haslo": haslo}, zrodlo)

    def kod_bledu(self, funkcja, *argumenty, **nazwane) -> str:
        with self.assertRaises(BladAkcji) as kontekst:
            funkcja(*argumenty, **nazwane)
        return kontekst.exception.kod


class TestProcesow(PodstawaAkcji):
    def setUp(self) -> None:
        super().setUp()
        zalozenie = mock.patch("danaco_diagnostic.processes.os.getpid", return_value=OBCY_PID)
        zalozenie.start()
        self.addCleanup(zalozenie.stop)
        self.dzieci: list[subprocess.Popen] = []
        self.addCleanup(self.sprzatnij)

    def sprzatnij(self) -> None:
        for dziecko in self.dzieci:
            if dziecko.poll() is None:
                dziecko.kill()
            dziecko.wait()
            if dziecko.stdout is not None:
                dziecko.stdout.close()

    def uruchom(self, kod: str) -> tuple[subprocess.Popen, dict[str, Any]]:
        dziecko = subprocess.Popen([sys.executable, "-c", kod], stdout=subprocess.PIPE, text=True)
        self.dzieci.append(dziecko)
        self.assertEqual(dziecko.stdout.readline().strip(), "gotowy")
        return dziecko, {"pid": dziecko.pid, "start": start_procesu(dziecko.pid)}

    def test_zakonczenie_zwyklego_procesu(self) -> None:
        dziecko, cel = self.uruchom("import time; print('gotowy', flush=True); time.sleep(300)")
        przygotowanie = self.przygotuj("zakoncz-proces", cel)
        self.assertTrue(przygotowanie["ok"])
        self.assertIn(f"(PID {dziecko.pid}) na serwerze danaco-nexus?", przygotowanie["opis"])
        self.assertEqual(przygotowanie["ryzyko"], "srednie")
        self.assertEqual(przygotowanie["odwracalne"], "nie")
        self.assertTrue(przygotowanie["cofniecie"])
        self.assertNotIn("potwierdzenie_dodatkowe", przygotowanie)
        self.assertIn("prośbę o zakończenie", przygotowanie["skutek"])
        etykiety = [s["etykieta"] for s in przygotowanie["szczegoly"]]
        self.assertTrue({"Polecenie", "Użytkownik", "Działa od", "Pamięć", "Należy do"} <= set(etykiety))
        wynik = self.wykonaj(przygotowanie["token"])
        self.assertTrue(wynik["ok"])
        self.assertRegex(wynik["komunikat"], r"^Proces .* \(PID \d+\) został zakończony po prośbie o zakończenie \(po [\d,]+ s\)\.$")
        self.assertEqual(wynik["szczegoly"]["sygnal"], "SIGTERM")
        self.assertEqual(dziecko.wait(LIMIT_AWARYJNY_S), -signal.SIGTERM)

    def test_proces_ignorujacy_term_dostaje_kill(self) -> None:
        dziecko, cel = self.uruchom("import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); print('gotowy', flush=True); time.sleep(300)")
        przygotowanie = self.przygotuj("zakoncz-proces", cel)
        with mock.patch("danaco_diagnostic.actions.CZAS_PROSBY_O_KONIEC_S", 0.4):
            wynik = self.wykonaj(przygotowanie["token"])
        self.assertRegex(wynik["komunikat"], r"zakończony siłą \(po [\d,]+ s\)\.$")
        self.assertEqual(wynik["szczegoly"]["sygnal"], "SIGKILL")
        self.assertEqual(dziecko.wait(LIMIT_AWARYJNY_S), -signal.SIGKILL)

    def test_numer_dostal_inny_program_albo_proces_znikl(self) -> None:
        dziecko, cel = self.uruchom("import time; print('gotowy', flush=True); time.sleep(300)")
        # Żywy proces o tym numerze, ale z innym czasem startu: numer przejął inny program, a nie „proces zniknął”.
        self.assertEqual(self.kod_bledu(self.przygotuj, "zakoncz-proces", {"pid": cel["pid"], "start": "1"}), "numer-przejety")
        przygotowanie = self.przygotuj("zakoncz-proces", cel)
        dziecko.kill()
        dziecko.wait()
        self.assertEqual(self.kod_bledu(self.wykonaj, przygotowanie["token"]), "proces-zakonczony")
        self.assertEqual(self.kod_bledu(self.przygotuj, "zakoncz-proces", {"pid": 3_999_999, "start": "1"}), "proces-zakonczony")

    def test_odmowa_nazywa_przyczyne_i_niczego_nie_konczy(self) -> None:
        dziecko, cel = self.uruchom("import time; print('gotowy', flush=True); time.sleep(300)")
        with self.assertRaises(BladAkcji) as przejety:
            self.przygotuj("zakoncz-proces", {"pid": cel["pid"], "start": str(int(cel["start"]) - 1)})
        self.assertEqual(przejety.exception.kod, "numer-przejety")
        self.assertIn("dostał inny program", przejety.exception.komunikat)
        self.assertIn("Nic nie zostało zakończone", przejety.exception.komunikat)
        self.assertIsNone(dziecko.poll(), "odmowa nie może kończyć procesu, którego tożsamość się nie zgadza")
        with self.assertRaises(BladAkcji) as brak:
            self.przygotuj("zakoncz-proces", {"pid": 3_999_999, "start": "1"})
        self.assertEqual(brak.exception.kod, "proces-zakonczony")
        self.assertIn("już nie istnieje", brak.exception.komunikat)

    def test_pierwszy_proces_ma_okno_z_opisem_skutku_bez_wpisywania_slow(self) -> None:
        przygotowanie = self.przygotuj("zakoncz-proces", {"pid": 1, "start": start_procesu(1)})
        self.assertTrue(przygotowanie["ok"])
        self.assertEqual(przygotowanie["ryzyko"], "wysokie")
        self.assertNotIn("potwierdzenie_dodatkowe", przygotowanie)
        self.assertIn("systemd (PID 1)", przygotowanie["krytyczne"])
        self.assertTrue(przygotowanie["ostrzezenia"][0].startswith("Obiekt krytyczny dla serwera. "))
        self.assertIn("prośbę o zakończenie", przygotowanie["skutek"])
        self.assertIn("systemd (PID 1)", przygotowanie["ryzyko_opis"])

    def test_zwykly_proces_nie_ma_pola_krytycznego(self) -> None:
        _, cel = self.uruchom("import time; print('gotowy', flush=True); time.sleep(300)")
        self.assertIsNone(self.przygotuj("zakoncz-proces", cel)["krytyczne"])

    def test_wlasna_usluga_ma_okno_z_opisem_skutku_a_sygnal_idzie_po_chwili(self) -> None:
        dziecko, cel = self.uruchom("import time; print('gotowy', flush=True); time.sleep(300)")
        with mock.patch("danaco_diagnostic.processes.os.getpid", return_value=dziecko.pid), mock.patch("danaco_diagnostic.actions.OPOZNIENIE_WLASNEGO_KONCA_S", 0.2):
            przygotowanie = self.przygotuj("zakoncz-proces", cel)
            self.assertEqual(przygotowanie["ryzyko"], "wysokie")
            self.assertIn("Strona diagnostyki tego serwera przestanie działać", przygotowanie["krytyczne"])
            self.assertIn("po chwili", " ".join(przygotowanie["ostrzezenia"]))
            wynik = self.wykonaj(przygotowanie["token"])
        self.assertIn("za chwilę", wynik["komunikat"])
        self.assertEqual(dziecko.wait(LIMIT_AWARYJNY_S), -signal.SIGTERM)

    def test_zombie_nie_da_sie_zakonczyc_a_rodzic_tak(self) -> None:
        zombie = subprocess.Popen([sys.executable, "-c", "pass"])
        self.dzieci.append(zombie)
        czekaj_az(lambda: (stat := stat_procesu(zombie.pid))[stat.rindex(")") + 2] == "Z")
        cel = {"pid": zombie.pid, "start": start_procesu(zombie.pid)}
        with self.assertRaises(BladAkcji) as kontekst:
            self.przygotuj("zakoncz-proces", cel)
        self.assertIn("zombie", kontekst.exception.komunikat)

    def test_zle_parametry(self) -> None:
        for cel in (None, {}, {"pid": 5}, {"pid": "5", "start": "1"}, {"pid": True, "start": "1"}, {"pid": 5, "start": "abc"}, {"pid": 0, "start": "1"},
                    {"pid": 5, "start": "1", "x": 1}, {"pid": 5, "start": "²"}, {"pid": 5, "start": "1\n"}):
            with self.subTest(cel=cel):
                self.assertEqual(self.kod_bledu(self.przygotuj, "zakoncz-proces", cel), "zle-zadanie")

    def test_opis_ryzyka_mowi_dlaczego_takie_ryzyko(self) -> None:
        dziecko, cel = self.uruchom("import time; print('gotowy', flush=True); time.sleep(300)")
        zwykly = self.przygotuj("zakoncz-proces", cel)
        self.assertEqual(zwykly["ryzyko_opis"], f"Średnie ryzyko — {modul_akcji.RYZYKO_ZWYKLEGO_PROCESU}")

        def sierota(k, tabela, po_pid) -> None:
            for p in tabela:
                if p.pid == dziecko.pid:
                    p.powody["sierota"] = "Katalog roboczy procesu został usunięty albo przeniesiony do kosza."

        with mock.patch("danaco_diagnostic.processes.klasyfikuj_podstawowo", side_effect=sierota):
            osierocony = self.przygotuj("zakoncz-proces", cel)
        self.assertEqual(osierocony["ryzyko"], "niskie")
        self.assertEqual(osierocony["ryzyko_opis"], f"Niskie ryzyko — {modul_akcji.POWODY_RYZYKA_PROCESU['sierota']}")


class TestUslug(PodstawaAkcji):
    def test_restart_dozwolonej_uslugi(self) -> None:
        przygotowanie = self.przygotuj("restart-uslugi", {"jednostka": "danaco-x.service"})
        self.assertEqual(przygotowanie["ryzyko"], "srednie")
        self.assertEqual(przygotowanie["odwracalne"], "czesciowo")
        self.assertIn("Uruchomić ponownie usługę danaco-x.service", przygotowanie["opis"])
        wynik = self.wykonaj(przygotowanie["token"])
        self.assertIn("została uruchomiona ponownie i działa", wynik["komunikat"])
        self.assertIn(["systemctl", "restart", "--no-block", "danaco-x.service"], self.polecenia)

    def wpis_wykonania(self) -> dict[str, Any]:
        return next(w for w in self.dziennik.ostatnie_akcje(20) if w.get("zdarzenie") == "wykonanie")

    def test_blad_wykonania_jest_zapisany_jako_blad_a_nie_odmowa(self) -> None:
        # Naprawa, która się wykonała i nie udała, była w historii „Odmową”.
        self.akcje.sciezka_zrzutu_pamieci = str(self.katalog / "nie-ma" / "drop_caches")
        self.assertEqual(self.kod_bledu(self.wykonaj, self.przygotuj("zwolnij-pamiec-podreczna")["token"]), "blad-wykonania")
        wpis = self.wpis_wykonania()
        self.assertEqual(wpis["wynik"], "blad:blad-wykonania")
        self.assertEqual(repair_history.rodzaj_wyniku(wpis["wynik"]), "nieudane")

    def test_odmowa_zostaje_odmowa(self) -> None:
        token = self.przygotuj("restart-uslugi", {"jednostka": "danaco-x.service"})["token"]
        self.stan_uslugi.update(LoadState="not-found")
        self.assertEqual(self.kod_bledu(self.wykonaj, token), "cel-niedozwolony")
        self.assertEqual(self.wpis_wykonania()["wynik"], "odmowa:cel-niedozwolony")

    def test_wynik_odmowy_rozroznia_blad_wykonania_od_odmowy(self) -> None:
        self.assertEqual(repair_verification.wynik_odmowy("blad-wykonania"), "blad:blad-wykonania")
        for kod in ("cel-zmienil-sie", "cel-niedozwolony", "zle-zadanie", "token-niewazny"):
            self.assertEqual(repair_verification.wynik_odmowy(kod), f"odmowa:{kod}")

    def test_wpis_wykonania_bez_skutku_nie_dostaje_pola_skutek(self) -> None:
        # Format wpisów dziennika się nie zmienia: pole `skutek` pojawia się tylko, gdy akcja je zgłosiła.
        self.wykonaj(self.przygotuj("zwolnij-pamiec-podreczna")["token"])
        wpis = self.wpis_wykonania()
        self.assertEqual(wpis["wynik"], "ok")
        self.assertNotIn("skutek", wpis)

    def test_wynik_zapisu_wedlug_skutku(self) -> None:
        zapis = repair_verification.wynik_zapisu
        self.assertEqual([zapis({"skutek": s}) for s in ("ok", "czesciowo", "brak")], ["ok", "czesciowo", "blad:brak-skutku"])
        self.assertEqual([zapis({}), zapis({"skutek": "cokolwiek"}), zapis(None)], ["ok", "ok", "ok"])

    def test_po_udanej_zmianie_stan_serwera_jest_odswiezany_przed_odpowiedzia(self) -> None:
        odswiezone: list[str] = []
        self.akcje.po_zmianie = odswiezone.append
        self.wykonaj(self.przygotuj("restart-uslugi", {"jednostka": "danaco-x.service"})["token"])
        self.assertEqual(odswiezone, ["danaco-nexus"])
        self.wykonaj(self.przygotuj("zwolnij-pamiec-podreczna")["token"])
        self.assertEqual(odswiezone, ["danaco-nexus", "danaco-nexus"])

    def test_nieudana_akcja_i_blad_odswiezenia(self) -> None:
        odswiezone: list[str] = []
        self.akcje.po_zmianie = odswiezone.append
        self.akcje.sciezka_zrzutu_pamieci = str(self.katalog / "nie-ma" / "drop_caches")
        self.assertEqual(self.kod_bledu(self.wykonaj, self.przygotuj("zwolnij-pamiec-podreczna")["token"]), "blad-wykonania")
        self.assertEqual(odswiezone, [])

        def zepsute(_: str) -> None:
            raise OSError("brak odczytu")

        self.akcje.po_zmianie = zepsute
        wynik = self.wykonaj(self.przygotuj("restart-uslugi", {"jednostka": "danaco-x.service"})["token"])
        self.assertTrue(wynik["ok"])

    def test_restart_konczacy_sie_awaria(self) -> None:
        self.po_restarcie = {"InvocationID": "ccc", "ActiveState": "failed", "SubState": "failed"}
        token = self.przygotuj("restart-uslugi", {"jednostka": "danaco-x.service"})["token"]
        with self.assertRaises(BladAkcji) as kontekst:
            self.wykonaj(token)
        self.assertEqual(kontekst.exception.kod, "blad-wykonania")
        self.assertIn("start zakończył się błędem", kontekst.exception.komunikat)

    def test_restart_ktory_nie_zmienia_wywolania_trwa_do_limitu(self) -> None:
        self.po_restarcie = {"InvocationID": "aaa", "ActiveState": "active", "SubState": "running"}
        token = self.przygotuj("restart-uslugi", {"jednostka": "danaco-x.service"})["token"]
        with mock.patch("danaco_diagnostic.services_management.LIMIT_ZMIANY_STANU_S", 0):
            self.assertEqual(self.kod_bledu(self.wykonaj, token), "blad-wykonania")

    def test_krytyczna_usluga_ma_okno_z_opisem_skutku_zamiast_odmowy(self) -> None:
        przygotowanie = self.przygotuj("restart-uslugi", {"jednostka": "ssh.service"})
        self.assertEqual(przygotowanie["ryzyko"], "wysokie")
        self.assertNotIn("potwierdzenie_dodatkowe", przygotowanie)
        self.assertIn("SSH", przygotowanie["krytyczne"])
        self.assertTrue(przygotowanie["ostrzezenia"][0].startswith("Obiekt krytyczny dla serwera. "))

    def test_niepoprawne_i_nieistniejace_uslugi(self) -> None:
        self.assertEqual(self.kod_bledu(self.przygotuj, "restart-uslugi", {"jednostka": "danaco-x.service; reboot"}), "zle-zadanie")
        self.assertEqual(self.kod_bledu(self.przygotuj, "restart-uslugi", {"jednostka": "danaco-x.timer"}), "zle-zadanie")
        self.assertEqual(self.kod_bledu(self.przygotuj, "restart-uslugi", {"jednostka": "danaco-x.service\n"}), "zle-zadanie")
        self.stan_uslugi["LoadState"] = "not-found"
        self.assertEqual(self.kod_bledu(self.przygotuj, "restart-uslugi", {"jednostka": "danaco-x.service"}), "cel-niedozwolony")

    def test_restart_wlasnej_uslugi_idzie_przez_zaplanowanie(self) -> None:
        przygotowanie = self.przygotuj("restart-uslugi", {"jednostka": "danaco-diagnostic.service"})
        self.assertEqual(przygotowanie["ryzyko"], "niskie")
        wynik = self.wykonaj(przygotowanie["token"])
        self.assertIn("uruchomi się ponownie za chwilę", wynik["komunikat"])
        polecenie = next(p for p in self.polecenia if p[0] == "systemd-run")
        self.assertIn("/usr/bin/systemctl", polecenie)
        self.assertIn("--on-active=2", polecenie)
        self.assertNotIn(["systemctl", "restart", "--no-block", "danaco-diagnostic.service"], self.polecenia)

    def test_szczegoly_restartu_po_polsku_i_w_czasie_lokalnym(self) -> None:
        self.stan_uslugi["ActiveEnterTimestamp"] = "@1767225600"
        przygotowanie = self.przygotuj("restart-uslugi", {"jednostka": "danaco-x.service"})
        szczegoly = {s["etykieta"]: s["wartosc"] for s in przygotowanie["szczegoly"]}
        self.assertEqual(szczegoly["Stan"], "działa")
        self.assertEqual(szczegoly["W tym stanie od"], "2026-01-01 01:00")

    def test_usluga_w_awarii_ma_niskie_ryzyko(self) -> None:
        self.stan_uslugi.update({"ActiveState": "failed", "SubState": "failed"})
        przygotowanie = self.przygotuj("restart-uslugi", {"jednostka": "danaco-x.service"})
        self.assertEqual(przygotowanie["ryzyko"], "niskie")
        self.assertTrue(any("nie działa teraz poprawnie" in o for o in przygotowanie["ostrzezenia"]))


class TestPamieci(PodstawaAkcji):
    def test_zwolnienie_pamieci(self) -> None:
        przygotowanie = self.przygotuj("zwolnij-pamiec-podreczna")
        self.assertEqual((przygotowanie["ryzyko"], przygotowanie["odwracalne"]), ("niskie", "tak"))
        wynik = self.wykonaj(przygotowanie["token"])
        self.assertEqual((self.katalog / "drop_caches").read_text(encoding="ascii"), "3\n")
        self.assertIn("Pamięć podręczna została zwolniona", wynik["komunikat"])
        self.assertIn("dostepne_przed_b", wynik["szczegoly"])

    def test_blad_zapisu_do_jadra(self) -> None:
        self.akcje.sciezka_zrzutu_pamieci = str(self.katalog / "nie-ma" / "drop_caches")
        token = self.przygotuj("zwolnij-pamiec-podreczna")["token"]
        self.assertEqual(self.kod_bledu(self.wykonaj, token), "blad-wykonania")

    def test_druga_akcja_w_toku_jest_odrzucona(self) -> None:
        token = self.przygotuj("zwolnij-pamiec-podreczna")["token"]
        self.akcje._w_toku["zwolnij-pamiec-podreczna"].acquire()
        self.assertEqual(self.kod_bledu(self.wykonaj, token), "cel-niedozwolony")
        self.assertEqual(self.kod_bledu(self.przygotuj, "zwolnij-pamiec-podreczna"), "cel-niedozwolony")


class TestMaszyn(PodstawaAkcji):
    def setUp(self) -> None:
        super().setUp()
        self.zatrzymane: list[tuple[str, int]] = []
        for nazwa, wartosc in (
            ("odczytaj_strefy", mock.Mock(side_effect=lambda k: STREFY)),
            ("zatrzymaj", mock.Mock(side_effect=lambda k, strefa, gniazdo: self.zatrzymane.append((strefa, gniazdo)) or {"zakonczono": True, "gniazdo": gniazdo})),
        ):
            zalozenie = mock.patch.object(vms, nazwa, wartosc)
            zalozenie.start()
            self.addCleanup(zalozenie.stop)

    def test_zatrzymanie_dzialajacej_maszyny(self) -> None:
        przygotowanie = self.przygotuj("zatrzymaj-maszyne", {"strefa": "linux", "gniazdo": 1})
        self.assertEqual((przygotowanie["ryzyko"], przygotowanie["odwracalne"]), ("srednie", "nie"))
        self.assertTrue(any("konta admin" in o for o in przygotowanie["ostrzezenia"]))
        wynik = self.wykonaj(przygotowanie["token"])
        self.assertEqual(self.zatrzymane, [("linux", 1)])
        self.assertIn("Maszyna linux (gniazdo 1) została zatrzymana", wynik["komunikat"])

    def test_cele_niedozwolone(self) -> None:
        self.assertEqual(self.kod_bledu(self.przygotuj, "zatrzymaj-maszyne", {"strefa": "linux", "gniazdo": 2}), "cel-niedozwolony")
        self.assertEqual(self.kod_bledu(self.przygotuj, "zatrzymaj-maszyne", {"strefa": "linux", "gniazdo": 3}), "cel-niedozwolony")
        self.assertEqual(self.kod_bledu(self.przygotuj, "zatrzymaj-maszyne", {"strefa": "windows", "gniazdo": 1}), "cel-niedozwolony")
        self.assertEqual(self.kod_bledu(self.przygotuj, "zatrzymaj-maszyne", {"strefa": "Zla Strefa", "gniazdo": 1}), "zle-zadanie")
        self.assertEqual(self.kod_bledu(self.przygotuj, "zatrzymaj-maszyne", {"strefa": "linux\n", "gniazdo": 1}), "zle-zadanie")
        self.assertEqual(self.kod_bledu(self.przygotuj, "zatrzymaj-maszyne", {"strefa": "linux", "gniazdo": "1"}), "zle-zadanie")

    def test_maszyna_bez_akcji_zatrzymania_jest_odrzucana_juz_przy_przygotowaniu(self) -> None:
        powod = "Maszyna działa, a nie ma przypisanej sesji — wyłączy ją restart usługi danaco-srodowiska."
        wpis = {"gniazdo": 1, "stan": "dziala", "sesja": None, "wlasciciel": None, "powod_podejrzenia": powod, "akcje": []}
        with mock.patch.object(vms, "opisz_strefe", return_value={"maszyny": [wpis]}):
            with self.assertRaises(BladAkcji) as kontekst:
                self.przygotuj("zatrzymaj-maszyne", {"strefa": "linux", "gniazdo": 1})
        self.assertEqual((kontekst.exception.kod, kontekst.exception.komunikat), ("cel-niedozwolony", powod))
        self.assertEqual(self.zatrzymane, [])

    def test_serwer_bez_stref_odmawia_zatrzymania_maszyny(self) -> None:
        self.akcje.ustawienia = ustawienia_probne(self.katalog, haslo_modul=str(self.modul))
        with self.assertRaises(BladAkcji) as kontekst:
            self.przygotuj("zatrzymaj-maszyne", {"strefa": "linux", "gniazdo": 1})
        self.assertEqual((kontekst.exception.kod, kontekst.exception.komunikat), ("cel-niedozwolony", vms.BRAK_STREF))
        vms.odczytaj_strefy.assert_not_called()

    def test_niedostepny_broker(self) -> None:
        vms.odczytaj_strefy.side_effect = BladMaszyn("Usługa maszyn wirtualnych (danaco-srodowiska) nie działa.")
        with self.assertRaises(BladAkcji) as kontekst:
            self.przygotuj("zatrzymaj-maszyne", {"strefa": "linux", "gniazdo": 1})
        self.assertEqual(kontekst.exception.kod, "blad-wykonania")
        self.assertIn("danaco-srodowiska", kontekst.exception.komunikat)

    def test_broker_zatrzymal_inne_gniazdo(self) -> None:
        token = self.przygotuj("zatrzymaj-maszyne", {"strefa": "linux", "gniazdo": 1})["token"]
        vms.zatrzymaj.side_effect = lambda k, strefa, gniazdo: {"zakonczono": True, "gniazdo": 2}
        self.assertEqual(self.kod_bledu(self.wykonaj, token), "blad-wykonania")


class TestRestartuSerwera(PodstawaAkcji):
    def setUp(self) -> None:
        super().setUp()
        for nazwa, wartosc in (("odczytaj_strefy", mock.Mock(return_value=STREFY)),):
            zalozenie = mock.patch.object(vms, nazwa, wartosc)
            zalozenie.start()
            self.addCleanup(zalozenie.stop)
        zalozenie = mock.patch("danaco_diagnostic.actions.kontenery.zbierz", return_value={"dostepne": True, "lista": [{"stan": "dziala"}, {"stan": "dziala"}, {"stan": "zatrzymany"}]})
        zalozenie.start()
        self.addCleanup(zalozenie.stop)
        zalozenie = mock.patch("danaco_diagnostic.actions.maszyny.zbierz", return_value={"dostepne": True, "strefy": [{"maszyny": [{"sesja": "x", "stan": "dziala"}, {"sesja": None, "stan": "zatrzymana"}]}]})
        zalozenie.start()
        self.addCleanup(zalozenie.stop)

    def test_przygotowanie_opisuje_skutki_bez_pola_do_wpisania(self) -> None:
        przygotowanie = self.przygotuj("restart-serwera")
        self.assertEqual(przygotowanie["ryzyko"], "wysokie")
        self.assertNotIn("potwierdzenie_dodatkowe", przygotowanie)
        self.assertTrue(any("kontenery (2)" in o and "maszyny wirtualne z sesją (1)" in o for o in przygotowanie["ostrzezenia"]))
        self.assertEqual(przygotowanie["odwracalne"], "nie")

    def test_wykonanie_nie_sprawdza_wpisanego_tekstu(self) -> None:
        for dodatek in ({}, {"potwierdzenie": ""}, {"potwierdzenie": "cokolwiek"}):
            with self.subTest(dodatek=dodatek):
                self.polecenia.clear()
                self.restart_zaplanowany = False
                token = self.przygotuj("restart-serwera")["token"]
                wynik = self.akcje.wykonaj({"token": token, "haslo": HASLO_PROBNE, **dodatek}, "10.0.0.1")
                self.assertIn("uruchomi się ponownie za 15 sekund", wynik["komunikat"])
                self.assertTrue(any(p[0] == "systemd-run" for p in self.polecenia))

    def test_restart_planuje_zegar_systemowy(self) -> None:
        token = self.przygotuj("restart-serwera")["token"]
        wynik = self.wykonaj(token)
        self.assertIn("uruchomi się ponownie za 15 sekund", wynik["komunikat"])
        polecenie = next(p for p in self.polecenia if p[0] == "systemd-run")
        self.assertEqual(polecenie[-2:], ["/usr/bin/systemctl", "reboot"])
        self.assertIn("--on-active=15", polecenie)
        self.assertIn("--unit=danaco-diagnostic-restart", polecenie)

    def test_restart_juz_zaplanowany(self) -> None:
        self.restart_zaplanowany = True
        self.assertEqual(self.kod_bledu(self.przygotuj, "restart-serwera"), "cel-niedozwolony")

    def test_zalogowany_restartuje_bez_hasla_i_bez_wpisywania(self) -> None:
        token = self.przygotuj("restart-serwera")["token"]
        wynik = self.akcje.wykonaj({"token": token}, "10.0.0.1", zalogowany=True)
        self.assertIn("uruchomi się ponownie za 15 sekund", wynik["komunikat"])

    def test_zle_haslo_nie_restartuje(self) -> None:
        token = self.przygotuj("restart-serwera")["token"]
        self.assertEqual(self.kod_bledu(self.wykonaj, token, haslo="zle-haslo-xx"), "zle-haslo")
        self.assertFalse(any(p[0] == "systemd-run" for p in self.polecenia))


class TestPrzepływuIDziennika(PodstawaAkcji):
    def test_bez_hasla_zle_haslo_i_zuzyty_token(self) -> None:
        token = self.przygotuj("zwolnij-pamiec-podreczna")["token"]
        self.assertEqual(self.kod_bledu(self.wykonaj, token, haslo="zle-haslo-xx"), "zle-haslo")
        self.assertEqual(self.kod_bledu(self.wykonaj, token), "token-niewazny")
        token = self.przygotuj("zwolnij-pamiec-podreczna")["token"]
        self.assertEqual(self.kod_bledu(self.akcje.wykonaj, {"token": token}, "10.0.0.1"), "zle-zadanie")

    def test_zalogowany_naprawia_bez_hasla(self) -> None:
        for _ in range(2):
            token = self.przygotuj("zwolnij-pamiec-podreczna")["token"]
            self.assertTrue(self.akcje.wykonaj({"token": token}, "10.0.0.1", zalogowany=True)["ok"])
        token = self.przygotuj("zwolnij-pamiec-podreczna")["token"]
        self.assertEqual(self.kod_bledu(self.akcje.wykonaj, {"token": token}, "10.0.0.1"), "zle-zadanie")
        self.akcje.wyloguj("klucz-sesji-probny", "10.0.0.1")
        tekst = "\n".join(t for _, t in self.wpisy)
        self.assertIn("zdarzenie=wylogowanie", tekst)
        self.assertNotIn("klucz-sesji-probny", tekst)

    def test_token_z_innego_adresu(self) -> None:
        token = self.przygotuj("zwolnij-pamiec-podreczna", zrodlo="10.0.0.1")["token"]
        self.assertEqual(self.kod_bledu(self.wykonaj, token, zrodlo="10.0.0.9"), "token-niewazny")

    def test_nieznana_akcja_serwer_i_wyjatkowe_zadania(self) -> None:
        self.assertEqual(self.kod_bledu(self.przygotuj, "format-dysku"), "akcja-nieznana")
        self.assertEqual(self.kod_bledu(self.przygotuj, "zwolnij-pamiec-podreczna", serwer="danaco-system"), "serwer-nieznany")
        self.assertEqual(self.kod_bledu(self.akcje.przygotuj, {"akcja": "restart-serwera"}, "a"), "zle-zadanie")
        self.assertEqual(self.kod_bledu(self.przygotuj, "zwolnij-pamiec-podreczna", {"x": 1}), "zle-zadanie")

    def test_hasło_nieustawione_wylacza_przygotowanie(self) -> None:
        (self.katalog / "skrot").unlink()
        self.assertEqual(self.kod_bledu(self.przygotuj, "zwolnij-pamiec-podreczna"), "haslo-nieustawione")

    def test_dziennik_ma_wpisy_i_nie_ma_sekretow(self) -> None:
        token = self.przygotuj("zwolnij-pamiec-podreczna")["token"]
        self.kod_bledu(self.wykonaj, token, haslo="zle-haslo-xx")
        token = self.przygotuj("zwolnij-pamiec-podreczna")["token"]
        self.wykonaj(token)
        tekst = "\n".join(t for _, t in self.wpisy)
        self.assertRegex(tekst, r"akcja=zwolnij-pamiec-podreczna serwer=danaco-nexus cel=\{\} zrodlo=10\.0\.0\.1 wynik=ok zdarzenie=przygotuj")
        self.assertIn("wynik=odmowa:zle-haslo zdarzenie=haslo", tekst)
        self.assertIn("zdarzenie=wykonanie", tekst)
        plik = next((self.katalog / "logi").glob("akcje-*.jsonl")).read_text(encoding="utf-8")
        wpisy = [json.loads(w) for w in plik.splitlines()]
        self.assertEqual([w["zdarzenie"] for w in wpisy], ["przygotuj", "haslo", "przygotuj", "haslo", "wykonanie"])
        for sekret in (HASLO_PROBNE, "zle-haslo-xx", token):
            self.assertNotIn(sekret, tekst)
            self.assertNotIn(sekret, plik)
        poziom_odmowy = next(p for p, t in self.wpisy if "odmowa:zle-haslo" in t)
        self.assertEqual(poziom_odmowy, syslog.LOG_WARNING)
        poziom_wykonania = next(p for p, t in self.wpisy if "zdarzenie=wykonanie" in t)
        self.assertEqual(poziom_wykonania, syslog.LOG_NOTICE)

    def test_blednie_uzyty_token_jest_odnotowany(self) -> None:
        self.kod_bledu(self.wykonaj, "zmyslony")
        self.assertTrue(any("odmowa:token-niewazny" in t for _, t in self.wpisy))

    def test_odrzucone_zadania_trafiaja_do_dziennika(self) -> None:
        self.kod_bledu(self.przygotuj, "format-dysku", {"dysk": "/dev/md2"})
        self.kod_bledu(self.przygotuj, "restart-uslugi", {"jednostka": "danaco-x.service; reboot"})
        self.kod_bledu(self.akcje.wykonaj, {"token": "x"}, "10.0.0.7")
        tekst = "\n".join(t for _, t in self.wpisy)
        self.assertIn('akcja=format-dysku serwer=danaco-nexus cel={"dysk":"/dev/md2"} zrodlo=10.0.0.1 wynik=odmowa:akcja-nieznana zdarzenie=przygotuj', tekst)
        self.assertIn("wynik=odmowa:zle-zadanie zdarzenie=przygotuj", tekst)
        self.assertIn("zdarzenie=wykonanie zrodlo=10.0.0.7 wynik=odmowa:zle-zadanie", tekst)
        self.assertTrue(all(poziom == syslog.LOG_WARNING for poziom, t in self.wpisy if "odmowa:" in t))

    def test_blokada_hasla_nie_odcina_zalogowanej_strony_od_przygotowania(self) -> None:
        for _ in range(5):
            self.kod_bledu(self.uw.sprawdz_haslo, "zle-haslo-xx", "10.0.2.1")
        self.assertTrue(self.przygotuj("zwolnij-pamiec-podreczna", zrodlo="10.0.2.1")["ok"])
        self.assertEqual(self.kod_bledu(self.uw.sprawdz_haslo, HASLO_PROBNE, "10.0.2.1"), "haslo-zablokowane")


class TestAkcjiNaDrugimSerwerze(PodstawaAkcji):
    OPIS: ClassVar[dict[str, Any]] = {
        "ok": True, "opis": "Zakończyć proces node (PID 5) na serwerze danaco-server?", "skutek": "Proces dostanie prośbę.", "ostrzezenia": ["Proces dostanie prośbę."],
        "ryzyko": "srednie", "ryzyko_opis": "Średnie ryzyko — x", "odwracalne": "nie", "cofniecie": "Nie.", "szczegoly": [],
    }

    def test_opis_i_wykonanie_z_drugiego_serwera(self) -> None:
        self.sasiedzi.odpowiedzi = [dict(self.OPIS), {"ok": True, "komunikat": "Proces node (PID 5) został zakończony.", "szczegoly": {"sygnal": "SIGTERM"}}]
        cel = {"pid": 5, "start": "99"}
        przygotowanie = self.przygotuj("zakoncz-proces", cel, serwer="danaco-server")
        self.assertEqual(przygotowanie["opis"], self.OPIS["opis"])
        self.assertEqual(self.sasiedzi.wyslane[0][0:2], ("danaco-server", {"akcja": "zakoncz-proces", "cel": cel, "tryb": "przygotuj", "zrodlo_wlasciciela": "10.0.0.1"}))
        wynik = self.wykonaj(przygotowanie["token"])
        self.assertEqual(wynik["komunikat"], "Proces node (PID 5) został zakończony.")
        self.assertEqual(self.sasiedzi.wyslane[1][1], {"akcja": "zakoncz-proces", "cel": cel, "tryb": "wykonaj", "zrodlo_wlasciciela": "10.0.0.1"})
        self.assertEqual(self.sasiedzi.wyslane[1][2], modul_akcji.LIMIT_POLECENIA_ZDALNEGO_S)

    def test_odmowa_drugiego_serwera_jest_przekazana(self) -> None:
        self.sasiedzi.odpowiedzi = [{"ok": False, "kod": "cel-niedozwolony", "komunikat": "To proces zombie."}]
        with self.assertRaises(BladAkcji) as kontekst:
            self.przygotuj("zakoncz-proces", {"pid": 5, "start": "99"}, serwer="danaco-server")
        self.assertEqual((kontekst.exception.kod, kontekst.exception.komunikat), ("cel-niedozwolony", "To proces zombie."))

    def test_niedostepny_drugi_serwer_i_zla_odpowiedz(self) -> None:
        self.sasiedzi.odpowiedzi = [BladAkcji("serwer-niedostepny", "Brak połączenia z serwerem danaco-server.")]
        self.assertEqual(self.kod_bledu(self.przygotuj, "zwolnij-pamiec-podreczna", serwer="danaco-server"), "serwer-niedostepny")
        self.sasiedzi.odpowiedzi = [{"ok": True, "cos": 1}]
        self.assertEqual(self.kod_bledu(self.przygotuj, "zwolnij-pamiec-podreczna", serwer="danaco-server"), "blad-wykonania")

    def test_restart_zdalny_nie_wymaga_wpisania_nazwy_serwera(self) -> None:
        opis = {**self.OPIS, "opis": "Uruchomić ponownie cały serwer danaco-server?", "ryzyko": "wysokie"}
        self.sasiedzi.odpowiedzi = [opis, {"ok": True, "komunikat": "Serwer danaco-server uruchomi się ponownie.", "szczegoly": {}}]
        przygotowanie = self.przygotuj("restart-serwera", serwer="danaco-server")
        self.assertNotIn("potwierdzenie_dodatkowe", przygotowanie)
        wynik = self.wykonaj(przygotowanie["token"])
        self.assertEqual(wynik["komunikat"], "Serwer danaco-server uruchomi się ponownie.")
        self.assertEqual(len(self.sasiedzi.wyslane), 2)


class TestHaslaDlaAkcjiNaDrugimSerwerze(PodstawaAkcji):
    """Ponowne hasło dla akcji wysokiego ryzyka (np. wdrożenie konfiguracji) obowiązuje także wtedy, gdy cel jest na drugim serwerze: wymaganie zgłasza serwer docelowy."""

    CEL_WDROZENIA = {"obszar": "systemd"}
    OPIS = TestAkcjiNaDrugimSerwerze.OPIS

    def odpowiedzi_zdalne(self, wymaga_hasla: bool | None) -> None:
        opis = dict(self.OPIS) if wymaga_hasla is None else {**self.OPIS, "wymaga_hasla": wymaga_hasla}
        self.sasiedzi.odpowiedzi.append(opis)

    def wykonaj_w_sesji(self, token: str, haslo: str | None = None) -> dict[str, Any]:
        return self.akcje.wykonaj({"token": token, "haslo": haslo}, "10.0.0.1", zalogowany=True, zatwierdzil="sesja strony")

    def test_serwer_docelowy_zglasza_wymaganie_hasla_a_okno_dostaje_pole_wymaga_hasla(self) -> None:
        self.odpowiedzi_zdalne(True)
        przygotowanie = self.przygotuj("config-deploy-area", self.CEL_WDROZENIA, serwer="danaco-server")
        self.assertIs(przygotowanie["wymaga_hasla"], True)

    def test_zalogowana_sesja_bez_hasla_nie_wykonuje_akcji_na_drugim_serwerze(self) -> None:
        self.odpowiedzi_zdalne(True)
        token = self.przygotuj("config-deploy-area", self.CEL_WDROZENIA, serwer="danaco-server")["token"]
        self.assertEqual(self.kod_bledu(self.wykonaj_w_sesji, token), "haslo-wymagane")
        self.assertEqual(len(self.sasiedzi.wyslane), 1)  # tylko przygotowanie: polecenie wykonania nie wyszło
        self.assertFalse(any(t["tryb"] == "wykonaj" for _, t, _ in self.sasiedzi.wyslane))

    def test_zle_haslo_w_zalogowanej_sesji_jest_odrzucone_a_dobre_wykonuje_akcje_zdalnie(self) -> None:
        self.odpowiedzi_zdalne(True)
        token = self.przygotuj("config-deploy-area", self.CEL_WDROZENIA, serwer="danaco-server")["token"]
        self.assertEqual(self.kod_bledu(self.wykonaj_w_sesji, token, "zle-haslo-xx"), "zle-haslo")
        self.assertEqual(len(self.sasiedzi.wyslane), 1)
        self.odpowiedzi_zdalne(True)
        self.sasiedzi.odpowiedzi.append({"ok": True, "komunikat": "Wdrożono obszar systemd.", "szczegoly": {}})
        token = self.przygotuj("config-deploy-area", self.CEL_WDROZENIA, serwer="danaco-server")["token"]
        wynik = self.wykonaj_w_sesji(token, HASLO_PROBNE)
        self.assertEqual(wynik["komunikat"], "Wdrożono obszar systemd.")
        self.assertEqual(self.sasiedzi.wyslane[-1][1]["tryb"], "wykonaj")
        self.assertTrue(any("zdarzenie=haslo" in t and "wynik=ok" in t for _, t in self.wpisy))

    def test_akcja_bez_wymagania_hasla_na_drugim_serwerze_dziala_z_sama_sesja_jak_dotad(self) -> None:
        self.odpowiedzi_zdalne(False)
        self.sasiedzi.odpowiedzi.append({"ok": True, "komunikat": "Proces zakończony.", "szczegoly": {}})
        przygotowanie = self.przygotuj("zakoncz-proces", {"pid": 5, "start": "99"}, serwer="danaco-server")
        self.assertIs(przygotowanie["wymaga_hasla"], False)
        self.assertEqual(self.wykonaj_w_sesji(przygotowanie["token"])["komunikat"], "Proces zakończony.")

    def test_starszy_serwer_bez_pola_wymaga_hasla_ma_to_samo_wymaganie_policzone_na_serwerze_akcji(self) -> None:
        self.odpowiedzi_zdalne(None)
        przygotowanie = self.przygotuj("config-deploy-area", self.CEL_WDROZENIA, serwer="danaco-server")
        self.assertIs(przygotowanie["wymaga_hasla"], True)
        self.assertEqual(self.kod_bledu(self.wykonaj_w_sesji, przygotowanie["token"]), "haslo-wymagane")
        self.odpowiedzi_zdalne(None)
        self.assertIs(self.przygotuj("zakoncz-proces", {"pid": 5, "start": "99"}, serwer="danaco-server")["wymaga_hasla"], False)

    def test_wymaganie_hasla_dla_celu_lokalnego_dziala_jak_dotad(self) -> None:
        with mock.patch.object(self.akcje, "przygotuj_lokalnie", return_value=dict(self.OPIS, wymaga_hasla=True)):
            token = self.przygotuj("config-deploy-area", self.CEL_WDROZENIA)["token"]
        self.assertEqual(self.kod_bledu(self.wykonaj_w_sesji, token), "haslo-wymagane")

    def test_bez_sesji_haslo_jest_wymagane_jak_dotad_takze_dla_celu_zdalnego(self) -> None:
        self.odpowiedzi_zdalne(False)
        token = self.przygotuj("zakoncz-proces", {"pid": 5, "start": "99"}, serwer="danaco-server")["token"]
        self.assertEqual(self.kod_bledu(self.akcje.wykonaj, {"token": token, "haslo": None}, "10.0.0.1"), "zle-zadanie")

    def test_serwer_docelowy_dopisuje_wymaganie_hasla_do_opisu_przygotowania_na_zlecenie(self) -> None:
        ustawienia = ustawienia_probne(self.katalog, serwer="danaco-server", serwer_akcji="danaco-nexus", katalog_stanu=str(self.katalog / "stan-odbiorcy"))
        uw = Uwierzytelnianie(ustawienia, self.zegar, self.zegar_unix)
        odbiorca = Akcje(ustawienia, uw, FalszywiSasiedzi(), wykonawca=self.wykonawca, sciezka_zrzutu_pamieci=str(self.katalog / "drop_odbiorcy"))
        with mock.patch.object(odbiorca, "przygotuj_lokalnie", side_effect=lambda akcja, cel: dict(self.OPIS)):
            tresc, podpis = self.uw.podpisz({"akcja": "config-deploy-area", "cel": self.CEL_WDROZENIA, "tryb": "przygotuj"})
            self.assertIs(odbiorca.wykonaj_podpisane(tresc, podpis, "10.77.0.2")["wymaga_hasla"], True)
            tresc, podpis = self.uw.podpisz({"akcja": "zakoncz-proces", "cel": {"pid": 5, "start": "99"}, "tryb": "przygotuj"})
            self.assertIs(odbiorca.wykonaj_podpisane(tresc, podpis, "10.77.0.2")["wymaga_hasla"], False)


class TestPoleceniaPodpisanego(PodstawaAkcji):
    def odbiorca(self) -> tuple[Akcje, Uwierzytelnianie]:
        ustawienia = ustawienia_probne(self.katalog, serwer="danaco-server", serwer_akcji="danaco-nexus", katalog_stanu=str(self.katalog / "stan-odbiorcy"))
        uw = Uwierzytelnianie(ustawienia, self.zegar, self.zegar_unix)
        akcje = Akcje(ustawienia, uw, FalszywiSasiedzi(), wykonawca=self.wykonawca, sciezka_zrzutu_pamieci=str(self.katalog / "drop_odbiorcy"))
        return akcje, uw

    def test_przygotowanie_i_wykonanie_na_zlecenie(self) -> None:
        akcje, _ = self.odbiorca()
        tresc, podpis = self.uw.podpisz({"akcja": "zwolnij-pamiec-podreczna", "cel": {}, "tryb": "przygotuj"})
        opis = akcje.wykonaj_podpisane(tresc, podpis, "10.77.0.2")
        self.assertTrue(opis["ok"])
        self.assertIn("danaco-server", opis["opis"])
        tresc, podpis = self.uw.podpisz({"akcja": "zwolnij-pamiec-podreczna", "cel": {}, "tryb": "wykonaj"})
        wynik = akcje.wykonaj_podpisane(tresc, podpis, "10.77.0.2")
        self.assertIn("Pamięć podręczna została zwolniona", wynik["komunikat"])
        self.assertEqual((self.katalog / "drop_odbiorcy").read_text(encoding="ascii"), "3\n")
        self.assertTrue(any("zlecenie=zlecenie:danaco-nexus" in t for _, t in self.wpisy))

    def test_blad_wykonania_na_zlecenie_jest_zapisany_jako_blad(self) -> None:
        akcje, _ = self.odbiorca()
        akcje.sciezka_zrzutu_pamieci = str(self.katalog / "nie-ma" / "drop_odbiorcy")
        tresc, podpis = self.uw.podpisz({"akcja": "zwolnij-pamiec-podreczna", "cel": {}, "tryb": "wykonaj"})
        self.assertEqual(self.kod_bledu(akcje.wykonaj_podpisane, tresc, podpis, "10.77.0.2"), "blad-wykonania")
        wpis = next(w for w in self.dziennik.ostatnie_akcje(10) if w.get("zdarzenie") == "wykonanie")
        self.assertEqual((wpis["wynik"], wpis["zlecenie"]), ("blad:blad-wykonania", "zlecenie:danaco-nexus"))

    def test_odswiezenie_kosza_na_zlecenie_mierzy_kosz_zbiera_stan_i_nie_trafia_do_dziennika_akcji(self) -> None:
        akcje, _ = self.odbiorca()
        odswiezone: list[str] = []
        akcje.po_zmianie = odswiezone.append
        (akcje.ustawienia.kosz / "wpis").mkdir(parents=True, exist_ok=True)
        tresc, podpis = self.uw.podpisz({"akcja": "odswiez-stan-kosza", "cel": {}, "tryb": "wykonaj"})
        wynik = akcje.wykonaj_podpisane(tresc, podpis, "10.77.0.2")
        self.assertEqual((wynik["ok"], odswiezone), (True, [akcje.ustawienia.serwer]))
        stan = akcje.poprzednia["kosz"]
        self.assertFalse(stan.nieaktualny)
        self.assertIsNotNone(stan.wynik)
        self.assertFalse(any("odswiez-stan-kosza" in t for _, t in self.wpisy))
        tresc, podpis = self.uw.podpisz({"akcja": "odswiez-stan-kosza", "cel": {}, "tryb": "przygotuj"})
        self.assertEqual(self.kod_bledu(akcje.wykonaj_podpisane, tresc, podpis, "10.77.0.2"), "zle-zadanie")

    def test_odrzuca_zle_polecenia(self) -> None:
        akcje, _ = self.odbiorca()
        for tresc_wejsciowa, kod in (
            ({"akcja": "format-dysku", "cel": {}, "tryb": "wykonaj"}, "akcja-nieznana"),
            ({"akcja": "zakoncz-proces", "cel": {"pid": "x"}, "tryb": "wykonaj"}, "zle-zadanie"),
            ({"akcja": "zwolnij-pamiec-podreczna", "cel": {}, "tryb": "cos"}, "zle-zadanie"),
        ):
            with self.subTest(kod=kod):
                tresc, podpis = self.uw.podpisz(tresc_wejsciowa)
                self.assertEqual(self.kod_bledu(akcje.wykonaj_podpisane, tresc, podpis, "x"), kod)
        tresc, podpis = self.uw.podpisz({"akcja": "zwolnij-pamiec-podreczna", "cel": {}, "tryb": "wykonaj"})
        self.assertEqual(self.kod_bledu(akcje.wykonaj_podpisane, tresc + " ", podpis, "x"), "zrodlo-niedozwolone")

    def test_serwer_naprawczy_nie_wykonuje_cudzych_polecen(self) -> None:
        tresc, podpis = self.uw.podpisz({"akcja": "zwolnij-pamiec-podreczna", "cel": {}, "tryb": "wykonaj"})
        self.assertEqual(self.kod_bledu(self.akcje.wykonaj_podpisane, tresc, podpis, "x"), "zrodlo-niedozwolone")


if __name__ == "__main__":
    unittest.main()
