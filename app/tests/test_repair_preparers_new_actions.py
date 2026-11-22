# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Przygotowawcy kolejki napraw, etap 2 (`repair_preparers_stage2`): Veeam, sprzątanie dysku i kosza, zombie, procesy, ograniczenie zapisu, pamięć, konfiguracja, Caddy i dostęp.
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Przygotowawcy kolejki napraw dla nowych akcji (`repair_preparers_new_actions`): Veeam, sprzątanie dysku i kosza, zombie, procesy, ograniczenie zapisu, pamięć, konfiguracja, Caddy i dostęp.

Testy na fałszywym stanie, udawanym `/proc` i mockach poleceń: przygotowanie niczego nie zmienia w systemie (`changes == []`), a każdy cel i cofnięcie przechodzi walidator
akcji z zamkniętego katalogu."""

from __future__ import annotations

import dataclasses
import json
from datetime import datetime, timedelta, timezone
from typing import Any
from unittest import mock

from danaco_diagnostic import actions, processes
from danaco_diagnostic import repair_actions_config as config_actions
from danaco_diagnostic import repair_actions_io as io_actions
from danaco_diagnostic import repair_actions_process as process_actions
from danaco_diagnostic import repair_preparers as rp
from danaco_diagnostic import repair_preparers_new_actions as nowe_akcje
from danaco_diagnostic import repair_queue as rq
from danaco_diagnostic import repair_verification as rv
from danaco_diagnostic.access import BladBrakuWzorca
from danaco_diagnostic.repair_queue import Decyzja, Propozycja
from danaco_diagnostic.settings import KolejkaNaprawUstawienia
from danaco_diagnostic.authentication import BladAkcji

from .repair_actions_helpers import ProcCase

GIB = 1 << 30
PRZEBIEG = "rar-20261021120000-abc123"
CEL_COFNIECIA_WYMAGA_PRZEBIEGU = {"przebieg": PRZEBIEG}


def alarm(identyfikator: str, obszar: str, poziom: str, cel: Any = None, **pola: Any) -> dict[str, Any]:
    return {"id": identyfikator, "obszar": obszar, "poziom": poziom, "cel": cel, "tekst": f"Alarm {identyfikator}", **pola}


def usluga(nazwa: str, **pola: Any) -> dict[str, Any]:
    return {"jednostka": nazwa, "stan": "dziala", "restart_dozwolony": True, "krytyczna": False, "dodatkowa": False, "akcje": ["restart-uslugi"], **pola}


class NoweAkcjeCase(ProcCase):
    def setUp(self) -> None:
        super().setUp()
        self.u = dataclasses.replace(self.u, repair_queue=KolejkaNaprawUstawienia(enabled=True))
        self.k = self.context(teraz=datetime(2026, 10, 21, 18, 0, tzinfo=timezone.utc))
        self.stan_serwera: dict[str, Any] = {}

    def przygotuj_etap(self, identyfikator: str, stan: dict[str, Any], opcje: dict[str, Any] | None = None) -> list[Propozycja | Decyzja]:
        wynik = rp.PRZYGOTOWAWCY[identyfikator](self.k, stan, opcje or {})
        self.assertEqual(self.changes, [], "przygotowanie wykonało polecenie zmieniające system")
        self.sprawdz_wyniki(wynik)
        return wynik

    def jedna(self, identyfikator: str, stan: dict[str, Any], opcje: dict[str, Any] | None = None) -> Propozycja:
        (wynik,) = self.przygotuj_etap(identyfikator, stan, opcje)
        self.assertIsInstance(wynik, Propozycja)
        return wynik  # type: ignore[return-value]

    def decyzja(self, identyfikator: str, stan: dict[str, Any], opcje: dict[str, Any] | None = None) -> Decyzja:
        (wynik,) = self.przygotuj_etap(identyfikator, stan, opcje)
        self.assertIsInstance(wynik, Decyzja)
        return wynik  # type: ignore[return-value]

    def sprawdz_wyniki(self, wynik: list[Propozycja | Decyzja]) -> None:
        """Cel i cofnięcie każdej propozycji przechodzą walidatory akcji; akcja i cofnięcie mają weryfikatory; decyzje mają powód."""
        for w in wynik:
            self.assertEqual(w.server, self.u.serwer)
            if isinstance(w, Decyzja):
                self.assertTrue(w.reason and w.problem and w.cause)
                continue
            with self.subTest(akcja=w.action):
                self.assertEqual(actions.WALIDATORY_CELU[w.action](w.target), w.target)
                self.assertIn(w.action, rv.REJESTR_WERYFIKATOROW)
                self.assertIn(w.action, rp.AKCJE_KOLEJKI | nowe_akcje.AKCJE_KOLEJKI)
                for klucz in ("command", "preconditions", "verify", "risk", "risk_reason", "note"):
                    self.assertIn(klucz, w.plan)
                self.assertIn(w.plan["risk"], rq.RYZYKA)
                self.assertTrue(all(k["deadline_s"] >= k["settle_s"] for k in w.plan["verify"]))
                cofniecie = w.plan["undo"]
                if cofniecie is None:
                    self.assertTrue(w.plan["undo_reason"])
                    continue
                self.assertIn(cofniecie["action"], rv.REJESTR_WERYFIKATOROW)
                cel = {**cofniecie["target"], **({cofniecie["target_from_baseline"]: PRZEBIEG} if cofniecie.get("target_from_baseline") else {})}
                self.assertEqual(actions.WALIDATORY_CELU[cofniecie["action"]](cel), cel)

    def porazka(self, preparer: str, akcja: str, cel: dict[str, Any], przyczyna: str) -> None:
        """Nieudana wcześniej naprawa tego celu w kolejce (ostatnie minuty), z podaną przyczyną."""
        teraz = self.k.teraz_unix() - 600
        (nowa,) = rq.uzgodnij(self.u, [Propozycja(
            preparer=preparer, server=self.u.serwer, action=akcja, target=cel, name="x", problem="p", kind="k", cause=przyczyna,
            plan={"command": "x", "verify": [], "undo": None, "risk": "niskie", "risk_reason": "r"},
        )], {preparer}, teraz).nowe
        rq.zatwierdz(self.u, nowa["id"], self.u.serwer, akcja, cel, "test", "single", teraz + 1, "127.0.0.1")
        rq.uruchomiona(self.u, nowa["id"], "ok", "ok", teraz + 2)
        rq.zakoncz(self.u, nowa["id"], False, [], "kontrola nie przeszła", teraz + 3)


class TestKopiiVeeam(NoweAkcjeCase):
    ALARM = alarm("kopie:nieudana:ostrzezenie", "kopie", "ostrzezenie", tekst="Ostatnia próba (21.10) nie udała się.")

    def stan(self, blad: str | None = None, sesje: list[dict[str, Any]] | None = None, alarmy: list[dict[str, Any]] | None = None, **pola: Any) -> dict[str, Any]:
        domyslne = [{"id": "{abc}", "zadanie": "vspc-job", "rodzaj": "Backup", "stan": "failed", "rozpoczeto": "2026-10-20T22:00:00Z", "zakonczono": "2026-10-20T22:30:00Z", "blad": blad}]
        return {"alarmy": alarmy if alarmy is not None else [self.ALARM],
                "kopie": {"dostepne": True, "zadania": [{"nazwa": "vspc-job"}], "sesje": sesje if sesje is not None else domyslne, "ostatnia_udana": "2026-10-19T22:30:00Z", **pola}}

    def ini(self, lokalizacja: str | None = "/danaco-server/danaco-cache/backup-snapshots") -> None:
        if lokalizacja is not None:
            self.write(self.korzen, "etc/veeam/veeam.ini", f"[snapshot]\n# komentarz\nlocation = {lokalizacja}\n[inne]\nlocation = /zle\n")

    def test_nieudana_kopia_daje_uruchomienie_zadania_bez_zmian_w_systemie(self) -> None:
        p = self.jedna("backup_job_start", self.stan("Gateway is not available"))
        self.assertEqual((p.action, p.target, p.name, p.alarm_id, p.area, p.kind), ("veeam-job-start", {"zadanie": "vspc-job"}, "Uruchom kopię", "kopie:nieudana:ostrzezenie", "kopie", "kopia"))
        self.assertEqual(p.plan["command"], "veeamconfig job start --name vspc-job")
        self.assertEqual((p.plan["risk"], p.plan["undo"]), ("srednie", None))
        self.assertEqual([(k["settle_s"], k["deadline_s"]) for k in p.plan["verify"]], [(0, 7200)])
        self.assertIn("Success", p.plan["verify"][0]["expected"])
        self.assertEqual(p.problem, "Ostatnia próba (21.10) nie udała się.")

    def test_brak_udanej_kopii_tez_jest_podstawa(self) -> None:
        brak = alarm("kopie:brak:krytyczny", "kopie", "krytyczny")
        self.assertEqual(self.jedna("backup_job_start", self.stan(alarmy=[brak])).alarm_id, "kopie:brak:krytyczny")

    def test_brakujacy_katalog_migawek_z_veeam_ini_daje_najpierw_jego_zalozenie_z_cofnieciem_z_przebiegu(self) -> None:
        self.ini()
        p = self.jedna("backup_job_start", self.stan("The difference storage path [/danaco-server/danaco-cache/backup-snapshots] not found"))
        self.assertEqual((p.action, p.target, p.name), ("veeam-difference-storage-create", {"katalog": "/danaco-server/danaco-cache/backup-snapshots"}, "Załóż katalog migawek"))
        self.assertEqual(p.plan["command"], "install -d -m 0700 -o root -g root -- /danaco-server/danaco-cache/backup-snapshots")
        self.assertEqual((p.plan["risk"], p.plan["undo"]["action"], p.plan["undo"]["target"], p.plan["undo"]["target_from_baseline"]),
                         ("niskie", "veeam-difference-storage-remove", {}, "przebieg"))
        self.assertEqual([(k["settle_s"], k["deadline_s"]) for k in p.plan["verify"]], [(0, 30)])

    def test_katalog_z_ini_a_nie_z_komunikatu_bo_akcja_zaklada_tylko_lokalizacje_migawek(self) -> None:
        self.ini("/nowa/lokalizacja")
        p = self.jedna("backup_job_start", self.stan("The difference storage path [/stara/sciezka] not found"))
        self.assertEqual(p.target, {"katalog": "/nowa/lokalizacja"})

    def test_katalog_istnieje_wiec_stary_blad_nie_blokuje_uruchomienia_kopii(self) -> None:
        self.ini()
        (self.korzen / "danaco-server/danaco-cache/backup-snapshots").mkdir(parents=True)
        self.assertEqual(self.jedna("backup_job_start", self.stan("The difference storage path [/danaco-server/danaco-cache/backup-snapshots] not found")).action, "veeam-job-start")

    def test_brak_pliku_ustawien_agenta_to_wymaga_decyzji(self) -> None:
        d = self.decyzja("backup_job_start", self.stan("The difference storage path [/x/y] not found"))
        self.assertIn("veeam.ini", d.reason)
        self.assertEqual((d.alarm_id, d.area), ("kopie:nieudana:ostrzezenie", "kopie"))

    def test_snapshot_overflow_to_wymaga_decyzji_bo_powtorzy_sie(self) -> None:
        d = self.decyzja("backup_job_start", self.stan("Snapshot overflow"))
        self.assertIn("Snapshot overflow", d.reason)
        self.assertIn("zwolnij miejsce", d.reason.lower())

    def test_ta_sama_przyczyna_po_nieudanej_naprawie_to_eskalacja_zamiast_kolejnej_proby(self) -> None:
        self.porazka("backup_job_start", "veeam-job-start", {"zadanie": "vspc-job"}, "kopia:vspc-job:Gateway is not available")
        d = self.decyzja("backup_job_start", self.stan("Gateway is not available"))
        self.assertIn("ta sama przyczyna", d.reason.lower())
        self.assertEqual(self.jedna("backup_job_start", self.stan("Inny błąd")).action, "veeam-job-start")

    def test_nic_gdy_brak_alarmu_agenta_zadan_albo_trwa_kopia(self) -> None:
        for stan in (self.stan(alarmy=[]), self.stan(alarmy=[alarm("kopie:agent:ostrzezenie", "kopie", "ostrzezenie")]),
                     {**self.stan(), "kopie": {"dostepne": False, "brak_agenta": True}}, self.stan(zadania=[]),
                     self.stan(sesje=[{"id": "{x}", "zadanie": "vspc-job", "rodzaj": "Backup", "stan": "running"}])):
            with self.subTest(stan=stan):
                self.assertEqual(self.przygotuj_etap("backup_job_start", stan), [])

    def test_przygotowawca_jest_domyslnie_wylaczony(self) -> None:
        from danaco_diagnostic.settings import PRZYGOTOWAWCY_KOLEJKI

        self.assertFalse(PRZYGOTOWAWCY_KOLEJKI["backup_job_start"])


class TestAgentaVeeam(NoweAkcjeCase):
    ALARM = alarm("kopie:agent:ostrzezenie", "kopie", "ostrzezenie", tekst="Agent kopii Veeam nie odpowiada (veeamconfig job list).")

    def stan(self, *uslugi: dict[str, Any], alarmy: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        return {"alarmy": alarmy if alarmy is not None else [self.ALARM], "uslugi": {"dostepne": True, "lista": list(uslugi)}}

    def test_dzialajaca_usluga_bez_odpowiedzi_agenta_dostaje_restart_z_kontrola_odpowiedzi(self) -> None:
        p = self.jedna("veeam_agent_restart", self.stan(usluga("veeamservice.service", krytyczna=True)))
        self.assertEqual((p.action, p.target, p.name, p.plan["command"], p.plan["risk"], p.alarm_id), ("restart-uslugi", {"jednostka": "veeamservice.service"}, "Restart agenta Veeam",
                                                                                                    "systemctl restart veeamservice.service", "wysokie", "kopie:agent:ostrzezenie"))
        self.assertEqual(p.plan["verify_extra"], [{"id": "veeam-job-list"}])
        self.assertEqual([k["name"] for k in p.plan["verify"]], ["ActiveState", "NRestarts", "Agent kopii Veeam"])
        self.assertIsNone(p.plan["undo"])

    def test_zatrzymana_usluga_dostaje_start_z_reset_failed_i_cofniecie(self) -> None:
        p = self.jedna("veeam_agent_restart", self.stan(usluga("veeamservice.service", stan="awaria")))
        self.assertEqual((p.action, p.name, p.plan["risk"]), ("uruchom-usluge", "Uruchom agenta Veeam", "srednie"))
        self.assertEqual(p.plan["command"], "systemctl reset-failed veeamservice.service && systemctl start veeamservice.service")
        self.assertEqual(p.plan["undo"]["action"], "zatrzymaj-usluge")

    def test_brak_uslugi_w_stanie_albo_zakaz_restartu_to_wymaga_decyzji(self) -> None:
        for lista in ([], [usluga("veeamservice.service", restart_dozwolony=False)]):
            with self.subTest(lista=lista):
                d = self.decyzja("veeam_agent_restart", self.stan(*lista))
                self.assertIn("veeamservice.service", d.reason)

    def test_bez_alarmu_agenta_nic(self) -> None:
        self.assertEqual(self.przygotuj_etap("veeam_agent_restart", self.stan(usluga("veeamservice.service"), alarmy=[])), [])


class TestSprzataniaDysku(NoweAkcjeCase):
    def stan(self, *alarmy: dict[str, Any], kosz: dict[str, Any] | None = None) -> dict[str, Any]:
        return {"alarmy": list(alarmy), "kosz": kosz or {"dostepne": True, "rozmiar_b": 3 * GIB, "dysk": "/danaco-server"}}

    def test_alarm_dysku_daje_sprzatanie_z_cofnieciem_z_przebiegu(self) -> None:
        p = self.jedna("disk_cleanup", self.stan(alarm("dysk:/danaco-server:ostrzezenie", "dysk", "ostrzezenie", "/danaco-server", tekst="Dysk /danaco-server jest zapełniony w 88%.")))
        self.assertEqual((p.action, p.target, p.name, p.area, p.alarm_id), ("disk-cleanup-run", {"obszar": "wszystkie", "punkt": "/danaco-server"}, "Sprzątaj dysk", "dyski", "dysk:/danaco-server:ostrzezenie"))
        self.assertEqual((p.plan["risk"], p.plan["undo"]["action"], p.plan["undo"]["target_from_baseline"]), ("srednie", "disk-cleanup-restore", "przebieg"))
        self.assertEqual([(k["settle_s"], k["deadline_s"]) for k in p.plan["verify"]], [(0, 120)] * 3)
        self.assertIn("--dry-run", p.plan["command"])
        self.assertEqual(p.problem, "Dysk /danaco-server jest zapełniony w 88%.")

    def test_kosz_ponad_10_gib_na_krytycznym_dysku_kosza_dodaje_osobne_nieodwracalne_oproznienie(self) -> None:
        stan = self.stan(alarm("dysk:/danaco-server:krytyczny", "dysk", "krytyczny", "/danaco-server"), kosz={"dostepne": True, "rozmiar_b": 11 * GIB, "dysk": "/danaco-server"})
        sprzatanie, kosz = self.przygotuj_etap("disk_cleanup", stan)
        self.assertEqual((sprzatanie.action, kosz.action), ("disk-cleanup-run", "trash-empty"))
        self.assertEqual((kosz.target, kosz.name, kosz.plan["risk"], kosz.plan["undo"], kosz.area), ({}, "Opróżnij kosz", "wysokie", None, "kosz"))
        self.assertIn("nieodwracalne", kosz.plan["undo_reason"].lower().replace("nie da się przywrócić", "nieodwracalne"))

    def test_kosz_nie_jest_proponowany_gdy_maly_gdy_na_innym_dysku_albo_przy_ostrzezeniu(self) -> None:
        for stan in (
            self.stan(alarm("dysk:/danaco-server:krytyczny", "dysk", "krytyczny", "/danaco-server"), kosz={"dostepne": True, "rozmiar_b": 10 * GIB, "dysk": "/danaco-server"}),
            self.stan(alarm("dysk:/danaco-server:krytyczny", "dysk", "krytyczny", "/danaco-server"), kosz={"dostepne": True, "rozmiar_b": 20 * GIB, "dysk": "/"}),
            self.stan(alarm("dysk:/danaco-server:ostrzezenie", "dysk", "ostrzezenie", "/danaco-server"), kosz={"dostepne": True, "rozmiar_b": 20 * GIB, "dysk": "/danaco-server"}),
            self.stan(alarm("dysk:/danaco-server:krytyczny", "dysk", "krytyczny", "/danaco-server"), kosz={"dostepne": False}),
        ):
            with self.subTest(kosz=stan["kosz"]):
                self.assertEqual([p.action for p in self.przygotuj_etap("disk_cleanup", stan)], ["disk-cleanup-run"])

    def test_opcja_trash_empty_min_gib_zmienia_prog(self) -> None:
        stan = self.stan(alarm("dysk:/danaco-server:krytyczny", "dysk", "krytyczny", "/danaco-server"), kosz={"dostepne": True, "rozmiar_b": 3 * GIB, "dysk": "/danaco-server"})
        self.assertEqual([p.action for p in self.przygotuj_etap("disk_cleanup", stan, {"trash_empty_min_gib": 2})], ["disk-cleanup-run", "trash-empty"])

    def test_alarmy_i_wezlow_raid_zdrowia_psi_i_nie_punktow_montowania_sa_pomijane(self) -> None:
        stan = self.stan(alarm("dysk:/danaco-server:inody:ostrzezenie", "dysk", "ostrzezenie", "/danaco-server"), alarm("dysk:raid-md0:krytyczny", "dysk", "krytyczny", "md0"),
                         alarm("dysk:zdrowie-/dev/nvme0n1:krytyczny", "dysk", "krytyczny", "/dev/nvme0n1"), alarm("dysk:psi-io_full10:ostrzezenie", "dysk", "ostrzezenie"))
        self.assertEqual(self.przygotuj_etap("disk_cleanup", stan), [])


class TestSprzataniaPamieciPodrecznych(NoweAkcjeCase):
    ALARM = alarm("kontrola:zajetosc-dysku:pamiec-uv-cache:ostrzezenie", "kontrola", "ostrzezenie", "zajetosc-dysku", tekst="Pamięć uv-cache przekracza limit.")

    def konfiguracja(self, **reguly: str) -> None:
        self.write(self.korzen, "etc/danaco/disk-usage.json", json.dumps({"reguly": [{"id": i, "rodzaj": rodzaj} for i, rodzaj in reguly.items()]}))

    def test_alarm_pamieci_podrecznej_daje_sprzatanie_jednej_reguly(self) -> None:
        self.konfiguracja(**{"uv-cache": "pliki"})
        p = self.jedna("cache_cleanup", {"alarmy": [self.ALARM]})
        self.assertEqual((p.action, p.target, p.name, p.plan["risk"], p.alarm_id), ("disk-cleanup-run", {"obszar": "uv-cache"}, "Sprzątaj pamięć podręczną", "niskie", self.ALARM["id"]))
        self.assertIn("tylko reguła uv-cache", p.plan["command"])
        self.assertEqual(p.plan["undo"]["action"], "disk-cleanup-restore")

    def test_regula_tylko_obserwujaca_to_wymaga_decyzji(self) -> None:
        self.konfiguracja(**{"uv-cache": "obserwuj"})
        d = self.decyzja("cache_cleanup", {"alarmy": [self.ALARM]})
        self.assertIn("tylko obserwuje", d.reason)

    def test_nieczytelna_konfiguracja_nie_blokuje_przygotowania(self) -> None:
        self.assertEqual(self.jedna("cache_cleanup", {"alarmy": [self.ALARM]}).target, {"obszar": "uv-cache"})

    def test_inne_alarmy_kontroli_sa_pomijane(self) -> None:
        self.assertEqual(self.przygotuj_etap("cache_cleanup", {"alarmy": [alarm("kontrola:zajetosc-dysku:dysk-root:ostrzezenie", "kontrola", "ostrzezenie")]}), [])


def zombie(pid: int = 200, rodzic: dict[str, Any] | None = None) -> dict[str, Any]:
    rodzic = {"pid": 100, "start": "5000", "nazwa": "danaco-agents", "akcje": ["zakoncz-proces"], "niemozliwe": None, "krytyczny": False, "ryzyko": "srednie",
              "skutek": "Proces należy do usługi.", **(rodzic or {})}
    return {"pid": pid, "nazwa": "python3", "od": "2026-10-21T10:00:00Z", "rodzic": rodzic}


class TestZombie(NoweAkcjeCase):
    ALARM = alarm("proces:zombie-200:informacja", "proces", "informacja", 200, tekst="Proces python3 (PID 200) jest zombie od 5 h.")

    def stan(self, z: dict[str, Any] | None = None, alarmy: list[dict[str, Any]] | None = None, **procesy_pola: Any) -> dict[str, Any]:
        return {"alarmy": alarmy if alarmy is not None else [self.ALARM], "procesy": {"dostepne": True, "zombie": [z or zombie()], "sieroty": [], "zapomniane": [], "zatrzymane": [], **procesy_pola}}

    def test_zombie_z_alarmem_dostaje_sigchld_do_rodzica(self) -> None:
        p = self.jedna("zombie_reap", self.stan())
        self.assertEqual((p.action, p.target, p.name, p.alarm_id, p.cause), ("zombie-reap", {"pid": 200, "rodzic_pid": 100, "rodzic_start": "5000"}, "Odbierz proces zombie", "proces:zombie-200:informacja", "zombie:200"))
        self.assertEqual((p.plan["risk"], p.plan["undo"]), ("niskie", None))
        self.assertIn("SIGCHLD do procesu danaco-agents (PID 100)", p.plan["command"])
        self.assertEqual([(k["settle_s"], k["deadline_s"]) for k in p.plan["verify"]], [(0, 10)])

    def test_bez_alarmu_z_rodzicem_pid_1_albo_wiecznym_rodzicem_niemozliwym_nic(self) -> None:
        for stan in (self.stan(alarmy=[]), self.stan(zombie(rodzic={"pid": 1})), self.stan(zombie(rodzic={"niemozliwe": "To wątek jądra."})), self.stan(zombie(rodzic={"start": None})),
                     {"alarmy": [self.ALARM], "procesy": {"dostepne": True, "zombie": []}}, self.stan({**zombie(), "rodzic": None})):
            with self.subTest(stan=stan.get("procesy")):
                self.assertEqual(self.przygotuj_etap("zombie_reap", stan), [])

    def test_po_nieudanym_sigchld_zombie_reap_nie_powtarza_a_process_end_proponuje_zakonczenie_rodzica(self) -> None:
        self.porazka("zombie_reap", "zombie-reap", {"pid": 200, "rodzic_pid": 100, "rodzic_start": "5000"}, "zombie:200")
        self.assertEqual(self.przygotuj_etap("zombie_reap", self.stan()), [])
        p = self.jedna("process_end", self.stan())
        self.assertEqual((p.action, p.target, p.name, p.alarm_id), ("zakoncz-proces", {"pid": 100, "start": "5000"}, "Zakończ proces nadrzędny", "proces:zombie-200:informacja"))
        self.assertEqual(p.plan["risk"], "srednie")
        self.assertIn("zombie 200", " ".join(p.plan["preconditions"]))

    def test_process_end_bez_wczesniejszej_porazki_sigchld_nie_ruszy_rodzica(self) -> None:
        self.assertEqual(self.przygotuj_etap("process_end", self.stan()), [])

    def test_rodzic_krytyczny_po_nieudanym_sigchld_to_wymaga_decyzji(self) -> None:
        self.porazka("zombie_reap", "zombie-reap", {"pid": 200, "rodzic_pid": 100, "rodzic_start": "5000"}, "zombie:200")
        d = self.decyzja("process_end", self.stan(zombie(rodzic={"krytyczny": True, "krytyczny_rodzaj": "usluga-krytyczna", "skutek": "To usługa krytyczna."})))
        self.assertIn("krytyczny", d.reason)
        self.assertIn("To usługa krytyczna.", d.reason)


class TestZakonczeniaProcesu(NoweAkcjeCase):
    def proces(self, pid: int = 301, **pola: Any) -> dict[str, Any]:
        return {"pid": pid, "start": "30100", "nazwa": "forgotten-tool", "uzytkownik": "danaco-nexus-agent", "pamiec_b": 700 << 20, "akcje": ["zakoncz-proces"], "krytyczny": False,
                "krytyczny_rodzaj": None, "niemozliwe": None, "ryzyko": "niskie", "skutek": None, **pola}

    def stan(self, rodzaj: str, proces: dict[str, Any] | None = None, pozostalosci: int = 0) -> dict[str, Any]:
        p = proces or self.proces()
        return {"alarmy": [alarm(f"proces:{rodzaj}-{p['pid']}:informacja", "proces", "informacja", p["pid"], tekst=f"Proces {p['nazwa']} (PID {p['pid']}) nie jest potrzebny.")],
                "procesy": {"dostepne": True, "zombie": [], "sieroty": [], "zapomniane": [], "zatrzymane": [], rodzaj: [p], "porzadek": {"pozostalosci": {"grupy": pozostalosci}}}}

    def test_zapomniany_i_wstrzymany_proces_dostaja_zakonczenie_z_ocena_ryzyka_procesu(self) -> None:
        for rodzaj, nazwa in (("zapomniane", "Zakończ zapomniany proces"), ("zatrzymane", "Zakończ wstrzymany proces")):
            with self.subTest(rodzaj=rodzaj):
                p = self.jedna("process_end", self.stan(rodzaj))
                self.assertEqual((p.action, p.target, p.name, p.kind, p.area, p.plan["risk"], p.cause), ("zakoncz-proces", {"pid": 301, "start": "30100"}, nazwa, "proces", "procesy", "niskie", f"proces:{rodzaj}:301"))
                self.assertEqual(p.plan["undo"], None)
                self.assertIn("SIGKILL", p.plan["command"])
                self.assertEqual([(k["settle_s"], k["deadline_s"]) for k in p.plan["verify"]], [(5, 30), (5, 30)])

    def test_ryzyko_i_skutek_pochodza_z_oceny_procesu(self) -> None:
        p = self.jedna("process_end", self.stan("zapomniane", self.proces(ryzyko="srednie", skutek="Proces należy do usługi x.")))
        self.assertEqual((p.plan["risk"], p.plan["risk_reason"]), ("srednie", "Proces należy do usługi x."))

    def test_sierota_jest_pomijana_gdy_sa_pozostalosci_po_sesjach_bo_to_praca_orphans_end(self) -> None:
        self.assertEqual(self.jedna("process_end", self.stan("sieroty")).name, "Zakończ proces sierotę")
        self.assertEqual(self.przygotuj_etap("process_end", self.stan("sieroty", pozostalosci=2)), [])
        self.assertEqual(len(self.przygotuj_etap("process_end", self.stan("zapomniane", pozostalosci=2))), 1)

    def test_wiele_zapomnianych_procesow_daje_najwyzej_dziesiec_pozycji_od_najwiekszego(self) -> None:
        procesy_zapomniane = [self.proces(pid=1000 + i, pamiec_b=(100 + i) << 20, start=str(i)) for i in range(15)]
        stan = {"alarmy": [alarm(f"proces:zapomniane-{p['pid']}:informacja", "proces", "informacja", p["pid"]) for p in procesy_zapomniane],
                "procesy": {"dostepne": True, "zombie": [], "sieroty": [], "zapomniane": procesy_zapomniane, "zatrzymane": []}}
        wynik = self.przygotuj_etap("process_end", stan)
        self.assertEqual(len(wynik), 10)
        self.assertEqual([w.target["pid"] for w in wynik], [1014 - i for i in range(10)])

    def test_proces_krytyczny_to_wymaga_decyzji_zamiast_naprawy(self) -> None:
        d = self.decyzja("process_end", self.stan("zapomniane", self.proces(krytyczny=True, krytyczny_rodzaj="baza-danych", skutek="To baza danych.")))
        self.assertIn("To baza danych.", d.reason)
        self.assertIn("baza-danych", d.reason)

    def test_proces_bez_dozwolonego_zakonczenia_albo_czasu_startu_oraz_bez_wpisu_w_stanie_sa_pomijane(self) -> None:
        for proces in (self.proces(akcje=[]), self.proces(start=None)):
            with self.subTest(proces=proces):
                self.assertEqual(self.przygotuj_etap("process_end", self.stan("zapomniane", proces)), [])
        stan = self.stan("zapomniane")
        stan["procesy"]["zapomniane"] = []
        self.assertEqual(self.przygotuj_etap("process_end", stan), [])


class TestOgraniczeniaZapisu(NoweAkcjeCase):
    ALARM = alarm("dysk:psi-io_full10:ostrzezenie", "dysk", "ostrzezenie", tekst="Programy stoją, bo dysk nie nadąża.")

    def wybor(self, mechanizm: str = "cgroup", pid: int = 700) -> dict[str, Any]:
        cel = {"pid": pid, "start": "7000", "limit_mib": 50, "urzadzenie": "/dev/md5"}
        return {"psi_io_full10": 31.0, "kandydaci": [], "podsumowanie": "x", "wybrany": {
            "pid": pid, "start": "7000", "nazwa": "rsync", "uzytkownik": "root", "zapis_b_na_s": 200 << 20, "jednostka": "danaco-sync.service" if mechanizm == "cgroup" else None,
            "mechanizm": mechanizm, "powod_braku_propozycji": None, "urzadzenie": "/dev/md5", "propozycja": {"akcja": "io-throttle", "cel": cel}}}

    def stan(self) -> dict[str, Any]:
        return {"alarmy": [self.ALARM]}

    def selekcja(self, wynik: dict[str, Any]) -> Any:
        return mock.patch.object(nowe_akcje.repair_actions_io, "select_io_writer", return_value=wynik)

    def test_proces_z_najwiekszym_zapisem_dostaje_limit_cgroup_z_cofnieciem_z_przebiegu(self) -> None:
        with self.selekcja(self.wybor()), mock.patch.object(nowe_akcje.processes, "sprawdz_tozsamosc"):
            p = self.jedna("io_throttle", self.stan())
        self.assertEqual((p.action, p.target, p.name, p.alarm_id, p.cause), ("io-throttle", {"pid": 700, "start": "7000", "limit_mib": 50, "urzadzenie": "/dev/md5"}, "Ogranicz zapis", self.ALARM["id"], "io:700"))
        self.assertEqual(p.plan["command"], f"systemctl set-property --runtime danaco-sync.service IOWriteBandwidthMax=/dev/md5 {50 << 20}")
        self.assertEqual((p.plan["risk"], p.plan["undo"]["action"], p.plan["undo"]["target_from_baseline"]), ("niskie", "io-throttle-restore", "przebieg"))
        self.assertEqual([(k["settle_s"], k["deadline_s"]) for k in p.plan["verify"]], [(60, 180), (60, 180)])
        self.assertIn("psi_io_full10", p.plan["verify"][1]["name"])
        self.assertIn("całej jednostki", " ".join(p.plan["preconditions"]))

    def test_planista_bfq_daje_klase_idle_dla_procesu(self) -> None:
        with self.selekcja(self.wybor("ionice")):
            self.assertEqual(self.jedna("io_throttle", self.stan()).plan["command"], "ionice -c 3 -p 700")

    def test_brak_procesu_do_ograniczenia_to_wymaga_decyzji_z_powodem_z_odczytu(self) -> None:
        with self.selekcja({"wybrany": None, "podsumowanie": "Nie ma procesu, którego zapis wolno ograniczyć (wykluczenia: SSH, Docker, bazy danych)."}):
            d = self.decyzja("io_throttle", self.stan())
        self.assertIn("wykluczenia", d.reason)
        self.assertEqual((d.cause, d.alarm_id), ("io-brak-procesu", self.ALARM["id"]))

    def test_blad_odczytu_to_wymaga_decyzji_a_nie_wyjatek_przygotowawcy(self) -> None:
        with mock.patch.object(nowe_akcje.repair_actions_io, "select_io_writer", side_effect=BladAkcji("blad-wykonania", "Nie udało się odczytać /proc.")):
            self.assertIn("Nie udało się odczytać /proc.", self.decyzja("io_throttle", self.stan()).reason)

    def test_wybor_trzyma_sie_przez_minute_dopoki_proces_zyje_i_nie_zmienia_celu_co_krok(self) -> None:
        with self.selekcja(self.wybor(pid=700)) as wybor, mock.patch.object(nowe_akcje.processes, "sprawdz_tozsamosc"):
            self.jedna("io_throttle", self.stan())
            self.k.teraz += timedelta(seconds=20)
            with self.selekcja(self.wybor(pid=701)):
                self.assertEqual(self.jedna("io_throttle", self.stan()).target["pid"], 700)
            self.assertEqual(wybor.call_count, 1)

    def test_po_minucie_i_smierci_procesu_wybor_jest_ponawiany(self) -> None:
        with self.selekcja(self.wybor(pid=700)), mock.patch.object(nowe_akcje.processes, "sprawdz_tozsamosc"):
            self.jedna("io_throttle", self.stan())
        self.k.teraz += timedelta(seconds=61)
        with self.selekcja(self.wybor(pid=701)) as wybor, mock.patch.object(nowe_akcje.processes, "sprawdz_tozsamosc", side_effect=BladAkcji("proces-zakonczony", "Proces już nie istnieje.")):
            self.assertEqual(self.jedna("io_throttle", self.stan()).target["pid"], 701)
            self.assertEqual(wybor.call_count, 1)

    def test_po_pieciu_minutach_wybor_jest_ponawiany_nawet_gdy_proces_zyje(self) -> None:
        with self.selekcja(self.wybor(pid=700)), mock.patch.object(nowe_akcje.processes, "sprawdz_tozsamosc"):
            self.jedna("io_throttle", self.stan())
            self.k.teraz += timedelta(seconds=301)
            with self.selekcja(self.wybor(pid=702)):
                self.assertEqual(self.jedna("io_throttle", self.stan()).target["pid"], 702)

    def test_bez_alarmu_psi_io_nic_i_zadnego_odczytu_procesow(self) -> None:
        with mock.patch.object(nowe_akcje.repair_actions_io, "select_io_writer") as wybor:
            self.assertEqual(self.przygotuj_etap("io_throttle", {"alarmy": [alarm("dysk:/:ostrzezenie", "dysk", "ostrzezenie")]}), [])
        wybor.assert_not_called()


class TestPamieci(NoweAkcjeCase):
    ALARM = alarm("pamiec:dostepna:krytyczny", "pamiec", "krytyczny", tekst="Zostało mało wolnej pamięci RAM: 4%.")

    def stan(self, alarmy: list[dict[str, Any]] | None = None, **pola: Any) -> dict[str, Any]:
        return {"alarmy": alarmy if alarmy is not None else [self.ALARM], "pamiec": {"dostepne_b": 3 * GIB, "razem_b": 64 * GIB}, "uslugi": {"dostepne": True, "lista": [usluga("danaco-analysis.service")]}, **pola}

    def odczyt(self, akcja: str = "zakoncz-proces", cel: dict[str, Any] | None = None, rosnie: bool = True) -> dict[str, Any]:
        cel = cel or {"pid": 301, "start": "30100"}
        wybrany = {"pid": 301, "start": "30100", "nazwa": "bigproc", "uzytkownik": "u", "grupa": "g", "pamiec_b": 900 << 20, "swap_b": 0, "przyrost_b": 400 << 20, "okno_s": 180,
                   "rosnie": rosnie, "powod_listy": "zapomniany", "powod_braku_propozycji": None,
                   "propozycja": {"akcja": akcja, "cel": cel, "opis": "Zakończ proces bigproc (PID 301)", "ryzyko": "niskie" if akcja == "zakoncz-proces" else "srednie"}}
        return {"wybrany": wybrany, "kandydaci": [wybrany], "podsumowanie": "bigproc (PID 301) rośnie: 900 MiB pamięci.", "pamiec": {"razem_b": 64 * GIB, "dostepne_b": 3 * GIB}}

    def tabela(self) -> list[Any]:
        self.add_process(301, "bigproc", start="30100", cgroup="/user.slice/session-3.scope", pss_kb=900_000)
        return processes.odczytaj_tabele(self.k)

    def test_rosnacy_zapomniany_proces_dostaje_zakonczenie_z_kontrola_wzrostu_pamieci(self) -> None:
        self.k.tabela_procesow = [object()]
        with mock.patch.object(nowe_akcje.repair_actions_process, "select_memory_consumer", return_value=self.odczyt()) as wybor, mock.patch.object(nowe_akcje.repair_actions_process, "record_memory_sample"):
            p = self.jedna("memory_consumer_action", self.stan())
        self.assertEqual((p.action, p.target, p.name, p.kind, p.area, p.alarm_id, p.plan["risk"]), ("zakoncz-proces", {"pid": 301, "start": "30100"}, "Zakończ proces", "pamiec", "pamiec", self.ALARM["id"], "niskie"))
        self.assertIn("rośnie", p.problem)
        self.assertEqual(p.plan["verify_extra"], [{"id": "memory-release", "params": {"pamiec_procesu_b": 900 << 20, "dostepne_przed_b": 3 * GIB}}])
        self.assertEqual([k["name"] for k in p.plan["verify"]], ["Proces", "Pamięć dostępna", "Alarm pamięci"])
        self.assertEqual({(k["settle_s"], k["deadline_s"]) for k in p.plan["verify"]}, {(60, 180)})
        self.assertIsNone(p.plan["undo"])
        wybor.assert_called_once_with(self.k, None, self.k.tabela_procesow)

    def test_niekrytyczna_usluga_dostaje_restart_a_niedozwolony_restart_to_wymaga_decyzji(self) -> None:
        self.k.tabela_procesow = [object()]
        odczyt = self.odczyt("restart-uslugi", {"jednostka": "danaco-analysis.service"})
        with mock.patch.object(nowe_akcje.repair_actions_process, "select_memory_consumer", return_value=odczyt), mock.patch.object(nowe_akcje.repair_actions_process, "record_memory_sample"):
            p = self.jedna("memory_consumer_action", self.stan())
            self.assertEqual((p.action, p.target, p.name, p.plan["risk"], p.plan["command"]), ("restart-uslugi", {"jednostka": "danaco-analysis.service"}, "Restart usługi", "srednie",
                                                       "systemctl restart danaco-analysis.service"))
            bez_restartu = self.stan(uslugi={"dostepne": True, "lista": [usluga("danaco-analysis.service", restart_dozwolony=False)]})
            self.assertIn("nie jest dozwolony", self.decyzja("memory_consumer_action", bez_restartu).reason)
            brak_uslugi = self.stan(uslugi={"dostepne": True, "lista": []})
            self.assertIn("nie jest dozwolony", self.decyzja("memory_consumer_action", brak_uslugi).reason)

    def test_brak_bezpiecznego_procesu_to_wymaga_decyzji_z_podsumowaniem_odczytu_a_nie_drop_caches(self) -> None:
        self.k.tabela_procesow = [object()]
        odczyt = {"wybrany": None, "kandydaci": [], "podsumowanie": "Nie ma procesu, który można bezpiecznie zaproponować do zakończenia albo restartu; zostaje decyzja właściciela."}
        with mock.patch.object(nowe_akcje.repair_actions_process, "select_memory_consumer", return_value=odczyt), mock.patch.object(nowe_akcje.repair_actions_process, "record_memory_sample"):
            d = self.decyzja("memory_consumer_action", self.stan())
        self.assertIn("zostaje decyzja właściciela", d.reason)
        self.assertEqual((d.name, d.cause, d.area), ("Zwolnij pamięć", "pamiec-brak-procesu", "pamiec"))
        self.assertNotIn("drop_caches", d.reason + d.problem)

    def test_probki_pamieci_dopisuja_sie_przy_kazdym_kroku_takze_bez_alarmu(self) -> None:
        self.k.tabela_procesow = [object()]
        with mock.patch.object(nowe_akcje.repair_actions_process, "record_memory_sample") as zapis, mock.patch.object(nowe_akcje.repair_actions_process, "select_memory_consumer") as wybor:
            self.assertEqual(self.przygotuj_etap("memory_consumer_action", self.stan(alarmy=[])), [])
        zapis.assert_called_once_with(self.k, self.k.tabela_procesow)
        wybor.assert_not_called()

    def test_bez_tabeli_procesow_nic(self) -> None:
        self.assertEqual(self.przygotuj_etap("memory_consumer_action", self.stan()), [])

    def test_alarmy_pamieci_ktore_nie_sa_brakiem_pamieci_sa_pomijane(self) -> None:
        self.k.tabela_procesow = [object()]
        with mock.patch.object(nowe_akcje.repair_actions_process, "select_memory_consumer") as wybor, mock.patch.object(nowe_akcje.repair_actions_process, "record_memory_sample"):
            self.assertEqual(self.przygotuj_etap("memory_consumer_action", self.stan(alarmy=[alarm("pamiec:swap:informacja", "pamiec", "informacja"), alarm("pamiec:oom:informacja", "pamiec", "informacja")])), [])
        wybor.assert_not_called()

    def test_na_prawdziwej_tabeli_procesow_wzrost_widac_po_kilku_probkach_z_kolejnych_krokow(self) -> None:
        self.add_process(1, "systemd", cgroup="/init.scope", pss_kb=10_000)
        self.add_process(301, "bigproc", start="30100", ppid=1, cgroup="/user.slice/session-3.scope", pss_kb=500_000)
        self.write(self.proc, "meminfo", "MemTotal:       16000000 kB\nMemAvailable:    1000000 kB\n")

        def krok() -> list[Propozycja | Decyzja]:
            self.k.tabela_procesow = processes.odczytaj_tabele(self.k)
            for p in self.k.tabela_procesow:
                if p.pid == 301:
                    p.powody["zapomniany"] = "Wygląda na pozostałość po próbach."
            return self.przygotuj_etap("memory_consumer_action", self.stan())

        self.assertEqual(len(krok()), 1)  # pierwszy krok: największy proces, jeszcze bez wzrostu
        self.k.teraz += timedelta(seconds=120)
        (self.proc / "301" / "smaps_rollup").write_text("Pss:   900000 kB\nSwapPss:   0 kB\n", encoding="utf-8")
        (p,) = krok()
        self.assertIn("rośnie", p.problem)


class TestKonfiguracji(NoweAkcjeCase):
    def alarm_konfiguracji(self, serwer: str = "danaco-nexus") -> dict[str, Any]:
        return alarm(f"kontrola:danaco-config:wdrozenie-{serwer}-danaco-server-config:krytyczny", "kontrola", "krytyczny", "danaco-config", tekst=f"Konfiguracja serwera {serwer} różni się od repozytorium.")

    def odczyt(self, *obszary: str) -> dict[str, Any]:
        return {"kod": 1, "obszary": [{"obszar": o, "plikow": 3, "przyklady": [f"/etc/{o}/a", f"/etc/{o}/b"]} for o in obszary], "poza_wykazem": 0, "podsumowanie": {}}

    def test_alarm_zgodnosci_lokalnego_serwera_daje_wdrozenie_obszaru_z_haslem_i_cofnieciem_z_kopii(self) -> None:
        with mock.patch.object(nowe_akcje.repair_actions_config, "deploy_areas", return_value=self.odczyt("systemd", "services/caddy")):
            p, q = self.przygotuj_etap("config_deploy", {"alarmy": [self.alarm_konfiguracji()]})
        self.assertEqual((p.action, p.target, p.name, p.area, p.plan["risk"]), ("config-deploy-area", {"obszar": "systemd"}, "Wdróż obszar systemd", "alarmy", "wysokie"))
        self.assertEqual(q.target, {"obszar": "services/caddy"})
        self.assertTrue(p.plan["needs_password"])
        self.assertEqual((p.plan["undo"]["action"], p.plan["undo"]["target_from_baseline"], p.plan["undo"]["risk"]), ("config-deploy-restore", "przebieg", "wysokie"))
        self.assertEqual(p.plan["files"], ["/etc/systemd/a", "/etc/systemd/b"])
        self.assertEqual([(k["settle_s"], k["deadline_s"]) for k in p.plan["verify"]], [(0, 60), (0, 60)])
        self.assertIn("--deploy --area systemd", p.plan["command"])
        self.assertIn("hasła", " ".join(p.plan["preconditions"]))
        self.assertEqual(p.alarm_id, self.alarm_konfiguracji()["id"])

    def test_alarm_drugiego_serwera_to_wymaga_decyzji_bo_wdrozenie_nalezy_do_jego_kolejki(self) -> None:
        with mock.patch.object(nowe_akcje.repair_actions_config, "deploy_areas") as odczyt:
            d = self.decyzja("config_deploy", {"alarmy": [self.alarm_konfiguracji("danaco-server")]})
        odczyt.assert_not_called()
        self.assertIn("danaco-server", d.reason)
        self.assertIn("Centrum napraw serwera danaco-server", d.reason)

    def test_obszary_sa_odczytywane_co_dziesiec_minut_a_nie_co_krok(self) -> None:
        with mock.patch.object(nowe_akcje.repair_actions_config, "deploy_areas", return_value=self.odczyt("systemd")) as odczyt:
            self.przygotuj_etap("config_deploy", {"alarmy": [self.alarm_konfiguracji()]})
            self.k.teraz += timedelta(seconds=599)
            self.przygotuj_etap("config_deploy", {"alarmy": [self.alarm_konfiguracji()]})
            self.assertEqual(odczyt.call_count, 1)
            self.k.teraz += timedelta(seconds=2)
            self.przygotuj_etap("config_deploy", {"alarmy": [self.alarm_konfiguracji()]})
            self.assertEqual(odczyt.call_count, 2)

    def test_roznice_tylko_poza_wykazem_albo_blad_odczytu_to_wymaga_decyzji(self) -> None:
        with mock.patch.object(nowe_akcje.repair_actions_config, "deploy_areas", return_value=self.odczyt()):
            self.assertIn("poza wykazem", self.decyzja("config_deploy", {"alarmy": [self.alarm_konfiguracji()]}).reason)
        self.k.teraz += timedelta(seconds=700)
        with mock.patch.object(nowe_akcje.repair_actions_config, "deploy_areas", side_effect=BladAkcji("cel-niedozwolony", "Na tym serwerze nie ma programu danaco-config-deploy.")):
            self.assertIn("nie ma programu", self.decyzja("config_deploy", {"alarmy": [self.alarm_konfiguracji()]}).reason)

    def test_inne_alarmy_kontroli_i_przygotowawca_domyslnie_wylaczony(self) -> None:
        from danaco_diagnostic.settings import PRZYGOTOWAWCY_KOLEJKI

        self.assertEqual(self.przygotuj_etap("config_deploy", {"alarmy": [alarm("kontrola:danaco-config:commity-danaco-config:krytyczny", "kontrola", "krytyczny")]}), [])
        self.assertFalse(PRZYGOTOWAWCY_KOLEJKI["config_deploy"])


class TestCaddy(NoweAkcjeCase):
    def stan(self, alarmy: list[dict[str, Any]], **uslugi: Any) -> dict[str, Any]:
        lista = [usluga("danaco-caddy.service", krytyczna=True), usluga("danaco-e-kancelaria-analysis-proxy.service"), usluga("danaco-e-kancelaria-analysis-service.service")]
        for u in lista:
            u.update(uslugi.get(u["jednostka"], {}))
        return {"alarmy": alarmy, "uslugi": {"dostepne": True, "lista": lista}}

    def zbiorczy(self) -> dict[str, Any]:
        return alarm("strony:serwer-danaco-nexus:krytyczny", "strony", "krytyczny", "danaco-nexus", tekst="Nie działają strony i usługi serwera danaco-nexus (12).")

    def test_awaria_wielu_witryn_serwera_przy_dzialajacym_caddy_daje_przeladowanie(self) -> None:
        p = self.jedna("caddy_reload", self.stan([self.zbiorczy()]))
        self.assertEqual((p.action, p.target, p.name, p.area, p.alarm_id, p.cause), ("przeladuj-caddy", {}, "Przeładuj Caddy", "witryny", "strony:serwer-danaco-nexus:krytyczny", "caddy:witryny-serwera"))
        self.assertEqual(p.plan["command"], "caddy validate, potem systemctl reload danaco-caddy.service")
        self.assertEqual(p.plan["risk"], "wysokie")
        self.assertEqual([(k["name"], k["settle_s"], k["deadline_s"]) for k in p.plan["verify"]], [("Usługa Caddy", 5, 60), ("Port 443", 5, 60), ("Alarm", 5, 60)])
        self.assertIsNone(p.plan["undo"])
        self.assertIn("caddy validate", " ".join(p.plan["preconditions"]))

    def test_niekrytyczny_caddy_to_ryzyko_niskie(self) -> None:
        stan = self.stan([self.zbiorczy()], **{"danaco-caddy.service": {"krytyczna": False}})
        self.assertEqual(self.jedna("caddy_reload", stan).plan["risk"], "niskie")

    def test_caddy_ktory_nie_dziala_albo_alarm_innego_serwera_nie_daje_przeladowania(self) -> None:
        self.assertEqual(self.przygotuj_etap("caddy_reload", self.stan([self.zbiorczy()], **{"danaco-caddy.service": {"stan": "awaria"}})), [])
        obcy = alarm("strony:serwer-danaco-server:krytyczny", "strony", "krytyczny", "danaco-server")
        self.assertEqual(self.przygotuj_etap("caddy_reload", self.stan([obcy])), [])
        self.assertEqual(self.przygotuj_etap("caddy_reload", self.stan([])), [])

    def kontrola_ekancelarii(self, klucz: str, stan_kontroli: str = "blad") -> dict[str, Any]:
        return {"kontrole": {"dostepne": True, "zrodla": [{"zrodlo": "e-kancelaria", "nazwa": "e-kancelaria.app", "blad": None, "nieswieze": False,
                                                          "kontrole": [{"klucz": klucz, "nazwa": klucz, "stan": stan_kontroli, "tekst": "Proxy analiz nie odpowiada."}]}]}}

    def test_blad_kontroli_ekancelarii_przy_dzialajacym_skladniku_wskazuje_caddy(self) -> None:
        stan = {**self.stan([alarm("kontrola:e-kancelaria:proxy:krytyczny", "kontrola", "krytyczny", "e-kancelaria")]), **self.kontrola_ekancelarii("proxy")}
        p = self.jedna("caddy_reload", stan)
        self.assertEqual((p.action, p.alarm_id, p.cause), ("przeladuj-caddy", "kontrola:e-kancelaria:proxy:krytyczny", "caddy:kontrola:proxy"))
        self.assertIn("danaco-e-kancelaria-analysis-proxy.service działa", p.problem)

    def test_skladnik_ktory_nie_dziala_kontrola_biznesowa_i_kontrola_ok_nie_daja_przeladowania(self) -> None:
        alarm_proxy = alarm("kontrola:e-kancelaria:proxy:krytyczny", "kontrola", "krytyczny", "e-kancelaria")
        niedziala = {**self.stan([alarm_proxy], **{"danaco-e-kancelaria-analysis-proxy.service": {"stan": "awaria"}}), **self.kontrola_ekancelarii("proxy")}
        biznesowa = {**self.stan([alarm("kontrola:e-kancelaria:kolejka:krytyczny", "kontrola", "krytyczny", "e-kancelaria")]), **self.kontrola_ekancelarii("kolejka")}
        ok = {**self.stan([alarm_proxy]), **self.kontrola_ekancelarii("proxy", "ok")}
        for stan in (niedziala, biznesowa, ok):
            with self.subTest(stan=stan["alarmy"]):
                self.assertEqual(self.przygotuj_etap("caddy_reload", stan), [])


class FalszywyDostep:
    def __init__(self, plan: dict[str, list[str]] | Exception) -> None:
        self.plan_wynik = plan
        self.wywolania = 0

    def plan(self) -> dict[str, list[str]]:
        self.wywolania += 1
        if isinstance(self.plan_wynik, Exception):
            raise self.plan_wynik
        return self.plan_wynik


class TestDostepu(NoweAkcjeCase):
    KLUCZE = ["Konto danaco-official: dodać klucz tech."]
    SSHD = ["Przywrócić treść pliku ustawień sshd 40-danaco-root-sftp.conf."]
    TUNEL = ["Uruchomić ponownie tunel danaco-vrack: tunel nie działa."]

    def dostep(self, klucze: list[str] | None = None, sshd: list[str] | None = None, tunel: list[str] | None = None) -> Any:
        return mock.patch.object(nowe_akcje, "_dostep", return_value=FalszywyDostep({"klucze": klucze or [], "sshd": sshd or [], "tunel": tunel or []}))

    def bez_roota(self) -> Any:
        return mock.patch("danaco_diagnostic.repair_preflight.os.geteuid", return_value=1000)

    def test_roznica_samych_kluczy_daje_wezsza_naprawe_przywroc_klucze_ssh(self) -> None:
        with self.dostep(klucze=self.KLUCZE):
            p = self.jedna("access_restore", {"alarmy": []})
        self.assertEqual((p.action, p.target, p.name, p.kind, p.area, p.alarm_id, p.plan["risk"]), ("przywroc-klucze-ssh", {}, "Przywróć klucze SSH", "dostep", "dostep", None, "srednie"))
        self.assertEqual([k["name"] for k in p.plan["verify"]], ["Klucze logowania", "sshd -t"])
        self.assertEqual(p.plan["changes"], self.KLUCZE)
        self.assertIn("Konto danaco-official: dodać klucz tech.", p.problem)
        self.assertIsNone(p.plan["undo"])
        self.assertIn("wraca na miejsce tylko przy błędzie", p.plan["undo_reason"])
        self.assertIn("wzorzec dostępu jest zapamiętany", p.plan["preconditions"])

    def test_roznice_sshd_i_tunelu_daja_pelne_przywrocenie_dostepu(self) -> None:
        with self.dostep(klucze=self.KLUCZE, sshd=self.SSHD), self.bez_roota():
            p = self.jedna("access_restore", {"alarmy": []})
        self.assertEqual((p.action, p.name), ("przywroc-dostep", "Przywróć dostęp"))
        self.assertEqual([k["name"] for k in p.plan["verify"]], ["Klucze logowania", "Ustawienia SSH", "Tunel", "sshd -t"])
        self.assertEqual({(k["settle_s"], k["deadline_s"]) for k in p.plan["verify"]}, {(0, 30)})

    def test_sam_tunel_bez_uprawnien_polkit_to_wymaga_decyzji(self) -> None:
        self.k.wykonawca = lambda argv, czas: (2, "")  # pkcheck: potrzebne uwierzytelnienie interaktywne
        with self.dostep(tunel=self.TUNEL), self.bez_roota():
            d = self.decyzja("access_restore", {"alarmy": []})
        self.assertIn("org.freedesktop.network1.reload", d.reason)
        self.assertEqual((d.name, d.cause, d.area), ("Przywróć dostęp", "dostep-tunel-brak-uprawnien", "dostep"))

    def test_tunel_razem_z_kluczami_bez_uprawnien_zostaje_naprawa_z_uwaga_w_planie(self) -> None:
        self.k.wykonawca = lambda argv, czas: (1, "")
        with self.dostep(klucze=self.KLUCZE, tunel=self.TUNEL), self.bez_roota():
            p = self.jedna("access_restore", {"alarmy": []})
        self.assertEqual(p.action, "przywroc-dostep")
        self.assertTrue(any("część „tunel” się nie powiedzie" in w for w in p.plan["preconditions"]))

    def test_tunel_z_uprawnieniem_albo_root_to_zwykla_naprawa(self) -> None:
        with self.dostep(tunel=self.TUNEL), self.bez_roota():
            self.assertEqual(self.jedna("access_restore", {"alarmy": []}).action, "przywroc-dostep")

    def test_zgodny_dostep_brak_wzorca_i_blad_odczytu_nie_daja_pozycji(self) -> None:
        with self.dostep():
            self.assertEqual(self.przygotuj_etap("access_restore", {"alarmy": []}), [])
        for blad in (BladBrakuWzorca("Wzorzec dostępu nie jest jeszcze zapamiętany."), OSError("brak pliku")):
            self.k.teraz += timedelta(seconds=61)
            with mock.patch.object(nowe_akcje, "_dostep", return_value=FalszywyDostep(blad)):
                with self.subTest(blad=type(blad).__name__):
                    self.assertEqual(self.przygotuj_etap("access_restore", {"alarmy": []}), [])

    def test_plan_dostepu_jest_odczytywany_co_minute(self) -> None:
        falszywy = FalszywyDostep({"klucze": self.KLUCZE, "sshd": [], "tunel": []})
        with mock.patch.object(nowe_akcje, "_dostep", return_value=falszywy):
            self.przygotuj_etap("access_restore", {"alarmy": []})
            self.k.teraz += timedelta(seconds=59)
            self.przygotuj_etap("access_restore", {"alarmy": []})
            self.assertEqual(falszywy.wywolania, 1)
            self.k.teraz += timedelta(seconds=2)
            self.przygotuj_etap("access_restore", {"alarmy": []})
            self.assertEqual(falszywy.wywolania, 2)


class TestWspolneNowychAkcji(NoweAkcjeCase):
    def test_przygotowawcy_nowych_akcji_nie_importuja_wykonania_i_nie_wywoluja_wykonaj_lokalnie(self) -> None:
        import ast
        from pathlib import Path

        zrodlo = (Path(nowe_akcje.__file__)).read_text(encoding="utf-8")
        importowane = {a.name.split(".")[0] for w in ast.walk(ast.parse(zrodlo)) if isinstance(w, ast.Import) for a in w.names}
        importowane |= {a.name for w in ast.walk(ast.parse(zrodlo)) if isinstance(w, ast.ImportFrom) for a in w.names}
        importowane |= {w.module for w in ast.walk(ast.parse(zrodlo)) if isinstance(w, ast.ImportFrom) and w.module}
        self.assertFalse({"akcje", "akcje_zadan", "akcje_zarzadzania", "repair_queue_actions", "repair_verification", "repair_verification_system"} & importowane)
        self.assertNotIn("wykonaj_lokalnie", zrodlo)

    def test_kazda_nowa_akcja_ma_walidator_celu_okno_i_weryfikator(self) -> None:
        for akcja in nowe_akcje.AKCJE_KOLEJKI:
            with self.subTest(akcja=akcja):
                self.assertIn(akcja, actions.WALIDATORY_CELU)
                self.assertIn(akcja, rv.REJESTR_WERYFIKATOROW)
                self.assertIn(akcja, rv.OKNA_WERYFIKACJI)

    def test_nowi_przygotowawcy_sa_domyslnie_wlaczeni(self) -> None:
        from danaco_diagnostic.settings import PRZYGOTOWAWCY_KOLEJKI

        for identyfikator in ("veeam_agent_restart", "disk_cleanup", "cache_cleanup", "zombie_reap", "io_throttle", "memory_consumer_action", "caddy_reload", "process_end", "access_restore"):
            self.assertTrue(PRZYGOTOWAWCY_KOLEJKI[identyfikator], identyfikator)
