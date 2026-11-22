# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Przepływ etapu 2 przez całą kolejkę na prawdziwych akcjach z mockiem systemu: przygotowawca → pozycja → przygotowanie z `queue_id` → zatwierdzenie → wykonanie → weryfikacja
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Przepływ nowych akcji napraw przez całą kolejkę na prawdziwych akcjach z mockiem systemu: przygotowawca → pozycja → przygotowanie z `queue_id` → zatwierdzenie → wykonanie → weryfikacja
(także odroczona w wątku weryfikacji) → cofnięcie z numerem przebiegu z odczytu bazowego; odmowa przygotowania wycofuje pozycję i pokazuje powód w „Wymaga decyzji”."""

from __future__ import annotations

import dataclasses
import threading
import time
from typing import Any
from unittest import mock

from danaco_diagnostic import repair_actions_disk, repair_actions_veeam
from danaco_diagnostic.repair_actions_common import RunStore
from danaco_diagnostic import repair_preparers as rp
from danaco_diagnostic import repair_queue as rq
from danaco_diagnostic import repair_verification as rv
from danaco_diagnostic.actions import Akcje
from danaco_diagnostic.authentication import BladAkcji
from danaco_diagnostic.settings import KolejkaNaprawUstawienia, PrzygotowawcaKolejkiNapraw

from .test_repair_actions_veeam import JOB, STORAGE, VeeamCase, session_row

BLAD_KATALOGU = f"[error] Failed to perform backup\n[error] The difference storage path [{STORAGE}] not found.\n"
BLEDNA_SESJA = "00000000-0000-0000-0000-0000000000ee"


class PrzeplywNowychAkcji(VeeamCase):
    def setUp(self) -> None:
        super().setUp()
        przygotowawcy = {i: PrzygotowawcaKolejkiNapraw(enabled=True) for i in ("backup_job_start", "disk_cleanup")}
        self.u = dataclasses.replace(self.u, repair_queue=KolejkaNaprawUstawienia(enabled=True, condition_min_age_s=0, preparers=przygotowawcy))
        self.akcje = Akcje(self.u, self.uw, self.sasiedzi, wykonawca=self.wykonawca, korzen=self.korzen)
        self.przygotowanie = rq.PrzygotowanieNapraw({i: rp.PRZYGOTOWAWCY[i] for i in ("backup_job_start", "disk_cleanup")})
        self.simulate_install_fails = False

    def simulate(self, argv: list[str]) -> tuple[int, str] | None:
        if argv[0] == "install" and self.simulate_install_fails:
            return 1, "install: nie można utworzyć katalogu"
        return super().simulate(argv)

    def kopie(self) -> dict[str, Any]:
        """Sekcja `kopie` stanu w kształcie `kopie.zmierz` z listy sesji mocka agenta."""
        sesje = []
        for wiersz in self.sessions:
            stan = wiersz[3].lower()
            sesje.append({"id": wiersz[2], "zadanie": wiersz[0], "rodzaj": wiersz[1], "stan": stan, "rozpoczeto": wiersz[5], "zakonczono": wiersz[6] or None,
                          "blad": BLAD_KATALOGU if stan == "failed" else None})
        return {"dostepne": True, "zadania": [{"nazwa": JOB}], "sesje": sesje, "ostatnia_udana": None}

    def krok(self, stan: dict[str, Any] | None = None) -> rq.Uzgodnienie:
        stan = stan if stan is not None else {"alarmy": [{"id": "kopie:nieudana:ostrzezenie", "obszar": "kopie", "poziom": "ostrzezenie", "cel": None, "tekst": "Ostatnia kopia nie udała się."}],
                                              "kopie": self.kopie()}
        wynik = self.przygotowanie.krok(self.context(), stan, wymus=True)
        assert wynik is not None
        return wynik

    def pozycja(self, akcja: str) -> dict[str, Any]:
        (p,) = [p for p in rq.pozycje(self.u) if p["action"] == akcja]
        return p

    def zatwierdz(self, p: dict[str, Any]) -> dict[str, Any]:
        przygotowanie = self.akcje.przygotuj({"serwer": p["server"], "akcja": p["action"], "cel": p["target"], "queue_id": p["id"]}, "10.0.0.1")
        return self.akcje.wykonaj({"token": przygotowanie["token"], "haslo": None}, "10.0.0.1", zalogowany=True, zatwierdzil="sesja strony")

    def cofnij(self, p: dict[str, Any]) -> dict[str, Any]:
        przygotowanie = self.akcje.przygotuj({"serwer": p["server"], "akcja": "repair-undo", "cel": {"kolejka": p["id"]}}, "10.0.0.1")
        return self.akcje.wykonaj({"token": przygotowanie["token"], "haslo": None}, "10.0.0.1", zalogowany=True, zatwierdzil="sesja strony")


class TestKatalogMigawekZCofnieciem(PrzeplywNowychAkcji):
    def setUp(self) -> None:
        super().setUp()
        self.sessions.insert(0, session_row(BLEDNA_SESJA, "Failed", day="2026-10-21", end="22:02"))
        self.logs[BLEDNA_SESJA] = BLAD_KATALOGU
        self.katalog_migawek = self.korzen / STORAGE.lstrip("/")

    def test_brakujacy_katalog_migawek_przechodzi_cala_kolejke_do_zweryfikowanej_i_jest_cofany_z_przebiegu(self) -> None:
        self.assertEqual([n["action"] for n in self.krok().nowe], ["veeam-difference-storage-create"])
        (p,) = rq.pozycje(self.u)
        self.assertEqual((p["action"], p["target"], p["state"], p["preparer"]), ("veeam-difference-storage-create", {"katalog": STORAGE}, "ready", "backup_job_start"))
        self.assertFalse(self.katalog_migawek.exists())
        self.assertEqual(self.changes, [])

        wynik = self.zatwierdz(p)
        self.assertEqual(wynik["skutek"], "ok")
        self.assertTrue(self.katalog_migawek.is_dir())
        zatwierdzona = rq.pozycja(self.u, p["id"])
        self.assertEqual((zatwierdzona["state"], zatwierdzona["approval"]["by"], zatwierdzona["approval"]["mode"]), ("verified", "sesja strony", "single"))
        przebieg = zatwierdzona["run"]["baseline"]["przebieg"]
        self.assertRegex(przebieg, r"^rar-\d{14}-[0-9a-f]{6}$")
        self.assertEqual([c["nazwa"] for c in zatwierdzona["run"]["checks"]], ["katalog migawek", "prawa katalogu", "właściciel"])

        self.assertIsNone(rq.mozna_cofnac(zatwierdzona))
        wynik = self.cofnij(zatwierdzona)
        self.assertEqual(wynik["skutek"], "ok")
        self.assertFalse(self.katalog_migawek.exists())
        po_cofnieciu = rq.pozycja(self.u, p["id"])
        self.assertEqual((po_cofnieciu["state"], po_cofnieciu["undo_run"]["ok"]), ("reverted", True))
        self.assertIn(["rmdir", "--", STORAGE], self.changes)

    def test_nieudana_naprawa_z_zapisanym_przebiegiem_zachowuje_go_i_mozna_ja_cofnac(self) -> None:
        self.krok()
        p = self.pozycja("veeam-difference-storage-create")
        zle_kontrole = [repair_actions_veeam.Kontrola("katalog migawek", "zwykły katalog", "inny obiekt", False)]
        with mock.patch.object(repair_actions_veeam, "storage_checks", return_value=zle_kontrole):
            wynik = self.zatwierdz(p)
        self.assertEqual(wynik["skutek"], "brak")
        nieudana = rq.pozycja(self.u, p["id"])
        self.assertEqual((nieudana["state"], nieudana["run"]["error_code"]), ("failed", "brak-skutku"))
        self.assertRegex(nieudana["run"]["baseline"]["przebieg"], r"^rar-\d{14}-[0-9a-f]{6}$")
        self.assertTrue(self.katalog_migawek.is_dir())
        self.assertIsNone(rq.mozna_cofnac(nieudana))
        self.cofnij(nieudana)
        self.assertFalse(self.katalog_migawek.exists())
        self.assertEqual(rq.pozycja(self.u, p["id"])["state"], "reverted")

    def test_przebieg_starszy_niz_zatwierdzenie_nie_jest_brany_za_zapis_nieudanej_naprawy(self) -> None:
        self.krok()
        p = self.pozycja("veeam-difference-storage-create")
        stary = RunStore(self.u).save({"action": "veeam-difference-storage-create", "cel": p["target"], "serwer": self.u.serwer, "start": time.time() - 7200,
                                       "koniec": time.time() - 7200, "dane": {"katalog": STORAGE}})
        self.assertEqual(RunStore(self.u).latest("veeam-difference-storage-create", p["target"])["id"], stary)
        baza_przed = rv.zbierz_baze(self.akcje._kontekst(), "veeam-difference-storage-create", p["target"])
        self.assertEqual(baza_przed, {"przebieg": stary})
        self.simulate_install_fails = True
        with self.assertRaises(BladAkcji) as blad:
            self.zatwierdz(p)
        self.assertEqual(blad.exception.kod, "blad-wykonania")
        nieudana = rq.pozycja(self.u, p["id"])
        self.assertEqual(nieudana["state"], "failed")
        self.assertNotIn("przebieg", nieudana["run"].get("baseline", {}))
        with self.assertRaises(BladAkcji) as cofniecie:
            self.cofnij(nieudana)
        self.assertIn("Nie ma zapisu przebiegu", cofniecie.exception.komunikat)

    def test_po_zalozeniu_katalogu_nastepna_pozycja_to_uruchomienie_kopii_a_weryfikacja_odroczona_konczy_watek(self) -> None:
        self.krok()
        self.zatwierdz(self.pozycja("veeam-difference-storage-create"))
        self.krok()
        start = self.pozycja("veeam-job-start")
        self.assertEqual((start["target"], start["state"]), ({"zadanie": JOB}, "ready"))
        self.zatwierdz(start)
        w_toku = rq.pozycja(self.u, start["id"])
        self.assertEqual(w_toku["state"], "running")  # sesja kopii trwa: kontrola Success jest odroczona do 2 godzin
        self.assertEqual(w_toku["run"]["baseline"]["sesja"], "00000000-0000-0000-0000-0000000000aa")
        self.assertIn(["veeamconfig", "job", "start", "--name", JOB], self.changes)
        watek = rv.WatekWeryfikacji(lambda: self.u, self.akcje._kontekst, threading.Event())
        self.assertEqual(watek.krok(), 1)
        self.assertEqual(rq.pozycja(self.u, start["id"])["state"], "running")
        self.sessions[0] = session_row("00000000-0000-0000-0000-0000000000aa", "Success", day="2026-10-21", end="23:10")
        self.assertEqual(watek.krok(), 1)
        zakonczona = rq.pozycja(self.u, start["id"])
        self.assertEqual(zakonczona["state"], "verified")
        self.assertEqual([c["ok"] for c in zakonczona["run"]["checks"]], [True])
        self.assertIsNotNone(zakonczona["run"]["finished_at"])
        self.assertIn("kopii", rq.opis_okna(zakonczona)[3][1].lower() + " kopii")

    def test_kopia_ktora_konczy_sie_bledem_to_porazka_pozycji_i_alarm_naprawa_nieudana(self) -> None:
        self.krok()
        self.zatwierdz(self.pozycja("veeam-difference-storage-create"))
        self.krok()
        start = self.pozycja("veeam-job-start")
        self.zatwierdz(start)
        self.sessions[0] = session_row("00000000-0000-0000-0000-0000000000aa", "Failed", day="2026-10-21", end="22:30")
        self.logs["00000000-0000-0000-0000-0000000000aa"] = "[error] Failed to perform backup\n[error] Gateway is not available\n"
        rv.WatekWeryfikacji(lambda: self.u, self.akcje._kontekst, threading.Event()).krok()
        nieudana = rq.pozycja(self.u, start["id"])
        self.assertEqual(nieudana["state"], "failed")
        self.assertIn("Gateway is not available", " ".join(c["zaobserwowane"] for c in nieudana["run"]["checks"]))
        (alarm,) = rq.nieudane_do_alarmu(self.u, self.akcje.zegar_unix())
        self.assertEqual(alarm["id"], start["id"])
        # Ta sama przyczyna po porażce nie daje kolejnej próby, tylko „Wymaga decyzji”.
        self.krok()
        self.assertEqual([p["state"] for p in rq.pozycje(self.u) if p["action"] == "veeam-job-start"], ["failed"])


class TestOdmowaPrzygotowaniaPrzyZatwierdzaniu(PrzeplywNowychAkcji):
    ALARM = {"id": "dysk:/danaco-server:ostrzezenie", "obszar": "dysk", "poziom": "ostrzezenie", "cel": "/danaco-server", "tekst": "Dysk /danaco-server jest zapełniony w 88%."}

    def test_sprzatanie_bez_programu_danaco_disk_usage_jest_wycofane_z_powodem_w_wymaga_decyzji(self) -> None:
        self.krok({"alarmy": [self.ALARM], "kosz": {"dostepne": True, "rozmiar_b": 1 << 30, "dysk": "/danaco-server"}})
        p = self.pozycja("disk-cleanup-run")
        self.assertEqual((p["state"], p["target"]), ("ready", {"obszar": "wszystkie", "punkt": "/danaco-server"}))
        with self.assertRaises(BladAkcji) as blad, mock.patch.object(repair_actions_disk, "disk_usage_percent", return_value=91.0):
            self.akcje.przygotuj({"serwer": p["server"], "akcja": p["action"], "cel": p["target"], "queue_id": p["id"]}, "10.0.0.1")
        self.assertEqual(blad.exception.kod, "cel-niedozwolony")
        self.assertIn("danaco-disk-usage", blad.exception.komunikat)
        po = rq.pozycja(self.u, p["id"])
        self.assertEqual((po["state"], po["withdrawn_reason"]), ("withdrawn", "cel-niedozwolony"))
        (d,) = rq.decyzje(self.u)
        self.assertIn("danaco-disk-usage", d["reason"])
        self.assertEqual((d["name"], d["alarm_id"], d["area"]), ("Sprzątaj dysk", self.ALARM["id"], "dyski"))
        self.assertEqual(self.changes, [])
        # Problem trwa, ale pozycja nie wraca co krok (ta sama odmowa nie powtarza się w pętli), a powód zostaje widoczny.
        self.krok({"alarmy": [self.ALARM], "kosz": {"dostepne": True, "rozmiar_b": 1 << 30, "dysk": "/danaco-server"}})
        self.assertEqual([x["state"] for x in rq.pozycje(self.u) if x["action"] == "disk-cleanup-run"], ["withdrawn"])
        self.assertEqual(len(rq.decyzje(self.u)), 1)
        self.assertEqual(len(rq.sekcja_stanu(self.u, self.akcje.zegar_unix())["decisions"]), 1)
