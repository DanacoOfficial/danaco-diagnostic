# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Weryfikatory etapu 2 w kolejce napraw: rejestracja weryfikatorów nowych akcji, `przeladuj-caddy`, `zakoncz-proces`, `przywroc-dostep` i kontrole dodatkowe planu."""
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Weryfikatory nowych akcji w kolejce napraw: rejestracja weryfikatorów nowych akcji, `przeladuj-caddy`, `zakoncz-proces`, `przywroc-dostep` i kontrole dodatkowe planu."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from unittest import mock

from danaco_diagnostic import repair_actions
from danaco_diagnostic import repair_verification as rv
from danaco_diagnostic import repair_verification_system as rvs
from danaco_diagnostic import alert_mutes
from danaco_diagnostic.context import Kontekst
from danaco_diagnostic.authentication import BladAkcji

from .base import PrzypadekZKatalogiem, ustawienia_probne
from .test_repair_queue import T0, plan


class TestRejestracjiWeryfikatorowNowychAkcji(PrzypadekZKatalogiem):
    def test_kazda_akcja_repair_actions_ma_weryfikator_okno_i_odczyt_bazowy_w_rejestrach_kolejki(self) -> None:
        for akcja in repair_actions.AKCJE:
            with self.subTest(akcja=akcja):
                self.assertIs(rv.REJESTR_WERYFIKATOROW[akcja], repair_actions.WERYFIKATORY[akcja])
                okno = rv.OKNA_WERYFIKACJI[akcja]
                self.assertIsInstance(okno, rv.Okno)
                self.assertEqual((okno.settle_s, okno.deadline_s), repair_actions.OKNA[akcja])
        for akcja, odczyt in repair_actions.BAZY.items():
            self.assertIs(rv.BAZY_WERYFIKACJI[akcja], odczyt)

    def test_okna_weryfikacji_nowych_akcji(self) -> None:
        oczekiwane = {"przeladuj-caddy": (5, 60), "zakoncz-proces": (5, 30), "przywroc-dostep": (0, 30), "przywroc-klucze-ssh": (0, 30), "veeam-job-start": (0, 7200),
                      "io-throttle": (60, 180), "zombie-reap": (0, 10), "trash-empty": (0, 900), "config-deploy-area": (0, 60)}
        for akcja, (ustalanie, termin) in oczekiwane.items():
            with self.subTest(akcja=akcja):
                self.assertEqual((rv.OKNA_WERYFIKACJI[akcja].settle_s, rv.OKNA_WERYFIKACJI[akcja].deadline_s), (ustalanie, termin))

    def test_odczyty_bazowe_nowych_akcji_zwracaja_numer_przebiegu_z_zapisu(self) -> None:
        u = ustawienia_probne(self.katalog)
        k = Kontekst(u)
        from danaco_diagnostic.repair_actions_common import RunStore

        run_id = RunStore(u).record("veeam-difference-storage-create", {"katalog": "/x/y"}, u.serwer, T0, {"katalog": "/x/y"})
        self.assertEqual(rv.zbierz_baze(k, "veeam-difference-storage-create", {"katalog": "/x/y"}), {"przebieg": run_id})
        self.assertEqual(rv.zbierz_baze(k, "veeam-difference-storage-create", {"katalog": "/inny"}), {"przebieg": None})


class PodstawaWeryfikacjiSystemu(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.u = ustawienia_probne(self.katalog, repair_queue={"enabled": True})
        self.teraz = T0
        self.proc = self.katalog / "proc"
        self.proc.mkdir()
        self.poprzednia: dict[str, Any] = {}

    def kontekst(self) -> Kontekst:
        return Kontekst(self.u, self.poprzednia, teraz=datetime.fromtimestamp(self.teraz, timezone.utc), proc=self.proc, wykonawca=lambda argv, czas: (0, ""))

    def przebieg(self, akcja: str, cel: dict[str, Any], **baza: Any) -> rv.Przebieg:
        return rv.Przebieg(akcja, "danaco-nexus", cel, T0, {}, "rep-1", baza=baza, rozpoczeto_unix=T0 - 3)

    def alarmy(self, *identyfikatory: str) -> None:
        self.poprzednia[alert_mutes.KLUCZ_PAMIECI] = alert_mutes.OstatnieAlarmy(zebrano=True, alarmy={i: {"id": i} for i in identyfikatory})

    def ocena(self, akcja: str, cel: dict[str, Any], uplynelo_s: float = 1000.0, **baza: Any) -> rv.WynikWeryfikacji:
        self.teraz = T0 + uplynelo_s
        return rv.uruchom(self.kontekst(), self.przebieg(akcja, cel, **baza), rv.Okno(0.0, 0.0))

    @staticmethod
    def kontrole(wynik: rv.WynikWeryfikacji) -> dict[str, tuple[str, bool]]:
        return {c.nazwa: (c.zaobserwowane, c.ok) for c in wynik.checks}

    def proces(self, pid: int, stan: str = "S", start: str = "30100") -> None:
        katalog = self.proc / str(pid)
        katalog.mkdir(exist_ok=True)
        pola = [stan, "1", "0", "0", "0", "0", "0", "0", "0", "0", "0", "5", "5", "0", "0", "20", "0", "1", "0", start] + ["0"] * 10
        (katalog / "stat").write_text(f"{pid} (tool) " + " ".join(pola) + "\n", encoding="utf-8")


class TestPrzeladowaniaCaddy(PodstawaWeryfikacjiSystemu):
    def caddy(self, aktywny: str = "active") -> Any:
        return mock.patch.object(rvs.caddy_sites, "_jednostka_caddy", return_value={"Id": "danaco-caddy.service", "ActiveState": aktywny, "SubState": "running"})

    def tcp(self, otwarty: bool) -> Any:
        return mock.patch.object(rvs, "POLACZENIE_TCP", lambda adres, port, limit: otwarty and (adres, port) == ("127.0.0.1", 443))

    def test_dzialajacy_caddy_otwarty_port_443_i_zniklym_alarmem_to_zaliczenie(self) -> None:
        self.alarmy()
        with self.caddy(), self.tcp(True):
            wynik = self.ocena("przeladuj-caddy", {}, alarm_id="strony:serwer-danaco-nexus:krytyczny")
        self.assertTrue(wynik.passed)
        self.assertEqual(self.kontrole(wynik), {"Usługa Caddy": ("active/running", True), "Port 443": ("odpowiada", True), "Alarm": ("zniknął", True)})

    def test_kazda_z_trzech_kontroli_potrafi_oblac_weryfikacje(self) -> None:
        przypadki = (("inactive", True, False, "Usługa Caddy"), ("active", False, False, "Port 443"), ("active", True, True, "Alarm"))
        for aktywny, port, alarm_trwa, nazwa in przypadki:
            with self.subTest(oblana=nazwa):
                self.alarmy(*(["strony:serwer-danaco-nexus:krytyczny"] if alarm_trwa else []))
                with self.caddy(aktywny), self.tcp(port):
                    wynik = self.ocena("przeladuj-caddy", {}, alarm_id="strony:serwer-danaco-nexus:krytyczny")
                self.assertFalse(wynik.passed)
                self.assertFalse(self.kontrole(wynik)[nazwa][1])

    def test_brak_uslugi_caddy_to_porazka_z_opisem_odczytu(self) -> None:
        with mock.patch.object(rvs.caddy_sites, "_jednostka_caddy", side_effect=BladAkcji("cel-niedozwolony", "Na tym serwerze nie ma usługi Caddy.")):
            wynik = self.ocena("przeladuj-caddy", {})
        self.assertEqual((wynik.passed, wynik.checks[0].nazwa), (False, "odczyt stanu"))
        self.assertIn("nie ma usługi Caddy", wynik.checks[0].zaobserwowane)


class TestZakonczeniaProcesu(PodstawaWeryfikacjiSystemu):
    CEL = {"pid": 301, "start": "30100"}

    def test_proces_ktorego_nie_ma_albo_ma_nowy_numer_albo_jest_zombie_jest_zakonczony(self) -> None:
        self.alarmy()
        self.assertEqual(self.kontrole(self.ocena("zakoncz-proces", self.CEL))["Proces"], ("proces nie istnieje", True))
        self.proces(301, start="99999")
        self.assertEqual(self.kontrole(self.ocena("zakoncz-proces", self.CEL))["Proces"], ("numer należy już do innego programu", True))
        self.proces(301, stan="Z")
        wynik = self.kontrole(self.ocena("zakoncz-proces", self.CEL))["Proces"]
        self.assertTrue(wynik[1])
        self.assertIn("zombie", wynik[0])

    def test_zywy_proces_to_niezaliczenie_a_alarm_procesu_musi_zniknac(self) -> None:
        self.alarmy()
        self.proces(301, stan="S")
        wynik = self.ocena("zakoncz-proces", self.CEL)
        self.assertFalse(wynik.passed)
        self.assertEqual(self.kontrole(wynik)["Proces"], ("PID 301 nadal działa (stan S)", False))
        self.proces(301, stan="Z")
        self.alarmy("proces:zapomniane-301:informacja")
        wynik = self.ocena("zakoncz-proces", self.CEL, alarm_id="proces:zapomniane-301:informacja")
        self.assertFalse(wynik.passed)
        self.assertEqual(self.kontrole(wynik)["Alarm"], ("nadal jest na liście", False))

    def test_proces_zakonczony_funkcja_pomocnicza_bez_alarmu_zalicza_bez_kontroli_alarmu(self) -> None:
        self.alarmy()
        wynik = self.ocena("zakoncz-proces", self.CEL)
        self.assertTrue(wynik.passed)
        self.assertEqual(list(self.kontrole(wynik)), ["Proces"])


class FalszywyDostep:
    def __init__(self, plan_dostepu: dict[str, list[str]], skladnia: tuple[bool, str | None] = (True, None)) -> None:
        self.plan_dostepu = plan_dostepu
        self.skladnia = skladnia

    def plan(self) -> dict[str, list[str]]:
        return self.plan_dostepu

    def _skladnia(self) -> tuple[bool, str | None]:
        return self.skladnia


class TestPrzywroceniaDostepu(PodstawaWeryfikacjiSystemu):
    def dostep(self, klucze: list[str] | None = None, sshd: list[str] | None = None, tunel: list[str] | None = None, skladnia: tuple[bool, str | None] = (True, None)) -> Any:
        falszywy = FalszywyDostep({"klucze": klucze or [], "sshd": sshd or [], "tunel": tunel or []}, skladnia)
        return mock.patch.object(rvs, "FABRYKA_DOSTEPU", lambda k: falszywy)

    def test_dostep_zgodny_ze_wzorcem_i_sshd_t_to_zaliczenie_czterech_kontroli(self) -> None:
        with self.dostep():
            wynik = self.ocena("przywroc-dostep", {})
        self.assertTrue(wynik.passed)
        self.assertEqual(list(self.kontrole(wynik)), ["Klucze logowania", "Ustawienia SSH", "Tunel", "sshd -t"])

    def test_przywroc_klucze_ssh_sprawdza_tylko_klucze_i_skladnie(self) -> None:
        with self.dostep(sshd=["Dodać plik ustawień sshd x."], tunel=["Uruchomić ponownie tunel."]):
            wynik = self.ocena("przywroc-klucze-ssh", {})
        self.assertTrue(wynik.passed)
        self.assertEqual(list(self.kontrole(wynik)), ["Klucze logowania", "sshd -t"])

    def test_pozostala_roznica_albo_zly_sshd_t_obla_weryfikacje(self) -> None:
        przypadki = ({"klucze": ["Konto root: dodać klucz pc."]}, {"sshd": ["Przywrócić treść pliku x."]}, {"tunel": ["Uruchomić ponownie tunel."]}, {"skladnia": (False, "bad option")})
        for pola in przypadki:
            with self.subTest(pola=pola), self.dostep(**pola):
                wynik = self.ocena("przywroc-dostep", {})
                self.assertFalse(wynik.passed)
                self.assertTrue(any(not c.ok for c in wynik.checks))

    def test_brak_wzorca_to_porazka_z_komunikatem(self) -> None:
        from danaco_diagnostic.access import BladBrakuWzorca

        falszywy = mock.Mock()
        falszywy.plan.side_effect = BladBrakuWzorca("Wzorzec dostępu nie jest jeszcze zapamiętany.")
        with mock.patch.object(rvs, "FABRYKA_DOSTEPU", lambda k: falszywy):
            wynik = self.ocena("przywroc-dostep", {})
        self.assertEqual((wynik.passed, wynik.checks[0].nazwa), (False, "odczyt stanu"))


class TestKontroliDodatkowychPlanu(PodstawaWeryfikacjiSystemu):
    def rejestr(self, ok: bool = True) -> Any:
        return mock.patch.dict(rv.REJESTR_WERYFIKATOROW, {"akcja-probna": lambda k, p: rv.WynikWeryfikacji(ok, [rv.Kontrola("kontrola akcji", "tak", "tak" if ok else "nie", ok)])})

    def test_przebieg_z_pozycji_przenosi_odczyty_bazowe_planu_i_kontrole_dodatkowe(self) -> None:
        p = {
            "id": "rep-20261009224900-1a2b3c4d", "action": "akcja-probna", "server": "danaco-nexus", "target": {}, "alarm_id": "pamiec:dostepna:krytyczny", "updated_at": "2026-10-09T22:49:00Z",
            "plan": plan(baseline={"a": 1, "b": 2}, verify_extra=[{"id": "memory-release", "params": {"pamiec_procesu_b": 1}}]),
            "run": {"baseline": {"b": 3, "przebieg": "rar-1"}, "started_at": "2026-10-09T22:49:00Z", "action_finished_at": "2026-10-09T22:49:01Z"},
        }
        baza = rv.przebieg_z_pozycji(p).baza
        self.assertEqual(baza, {"a": 1, "b": 3, "przebieg": "rar-1", "alarm_id": "pamiec:dostepna:krytyczny", "verify_extra": [{"id": "memory-release", "params": {"pamiec_procesu_b": 1}}]})
        p["plan"] = plan()
        self.assertNotIn("verify_extra", rv.przebieg_z_pozycji(p).baza)

    def test_memory_release_wymaga_wzrostu_pamieci_dostepnej_o_polowe_zwolnionej(self) -> None:
        (self.proc / "meminfo").write_text("MemTotal:       16000000 kB\nMemAvailable:    1500000 kB\n", encoding="utf-8")  # 1 464 MiB
        extra = [{"id": "memory-release", "params": {"pamiec_procesu_b": 800 << 20, "dostepne_przed_b": 1000 << 20}}]
        with self.rejestr():
            wynik = self.ocena("akcja-probna", {}, verify_extra=extra)
        self.assertTrue(wynik.passed)
        self.assertEqual(wynik.checks[-1].nazwa, "pamięć dostępna")
        (self.proc / "meminfo").write_text("MemTotal:       16000000 kB\nMemAvailable:    1100000 kB\n", encoding="utf-8")  # wzrost o ok. 74 MiB < 400 MiB
        with self.rejestr():
            wynik = self.ocena("akcja-probna", {}, verify_extra=extra)
        self.assertFalse(wynik.passed)
        self.assertFalse(wynik.checks[-1].ok)

    def test_dodatkowa_kontrola_nie_ratuje_oblanej_akcji_a_oblana_dodatkowa_obla_dobra_akcje(self) -> None:
        extra = [{"id": "veeam-job-list"}]
        with self.rejestr(True), mock.patch.object(rvs.repair_actions_veeam, "_jobs", return_value=[]):
            wynik = self.ocena("akcja-probna", {}, verify_extra=extra)
        self.assertFalse(wynik.passed)
        self.assertEqual([c.ok for c in wynik.checks], [True, False])
        with self.rejestr(False), mock.patch.object(rvs.repair_actions_veeam, "_jobs", return_value=["zadanie"]):
            wynik = self.ocena("akcja-probna", {}, verify_extra=extra)
        self.assertFalse(wynik.passed)
        self.assertEqual([c.ok for c in wynik.checks], [False, True])

    def test_agent_kopii_ktory_odpowiada_zalicza_kontrole(self) -> None:
        with self.rejestr(), mock.patch.object(rvs.repair_actions_veeam, "_jobs", return_value=["vspc-job"]):
            wynik = self.ocena("akcja-probna", {}, verify_extra=[{"id": "veeam-job-list"}])
        self.assertTrue(wynik.passed)
        self.assertEqual(wynik.checks[-1].zaobserwowane, "1 zadań")

    def test_agent_kopii_ktory_nie_odpowiada_to_niezaliczenie_z_komunikatem(self) -> None:
        with self.rejestr(), mock.patch.object(rvs.repair_actions_veeam, "_jobs", side_effect=BladAkcji("cel-niedozwolony", "Agent kopii Veeam nie odpowiada.")):
            wynik = self.ocena("akcja-probna", {}, verify_extra=[{"id": "veeam-job-list"}])
        self.assertFalse(wynik.passed)
        self.assertIn("nie odpowiada", wynik.checks[-1].zaobserwowane)

    def test_nieznana_kontrola_dodatkowa_to_niezaliczenie_a_nie_pominiecie(self) -> None:
        with self.rejestr():
            wynik = self.ocena("akcja-probna", {}, verify_extra=[{"id": "nie-ma-takiej"}, {"zly": "wpis"}, "tekst"])
        self.assertFalse(wynik.passed)
        self.assertEqual([c.nazwa for c in wynik.checks], ["kontrola akcji", "nie-ma-takiej"])

    def test_blad_odczytu_w_kontroli_dodatkowej_nie_wywraca_weryfikacji(self) -> None:
        with self.rejestr(), mock.patch.dict(rv.DODATKOWE_KONTROLE, {"psuje-sie": mock.Mock(side_effect=OSError("brak /proc/meminfo"))}):
            wynik = self.ocena("akcja-probna", {}, verify_extra=[{"id": "psuje-sie"}])
        self.assertFalse(wynik.passed)
        self.assertIn("brak /proc/meminfo", wynik.checks[-1].zaobserwowane)

    def test_bez_planu_dodatkowych_kontroli_wynik_weryfikatora_jest_nietkniety(self) -> None:
        with self.rejestr():
            wynik = self.ocena("akcja-probna", {})
        self.assertEqual([c.nazwa for c in wynik.checks], ["kontrola akcji"])
