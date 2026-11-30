# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import unittest
from typing import Any

from danaco_diagnostic import settings as modul
from danaco_diagnostic.settings import BladUstawien

from .base import PrzypadekZKatalogiem, ustawienia_probne

PRZYKLAD_PELNYCH_USTAWIEN: dict[str, Any] = {
    "enabled": True, "check_interval_s": 15, "expire_after_s": 86400, "reprepare_after_failure_s": 3600, "history_days": 30, "history_limit": 500,
    "condition_min_age_s": 180,
    "notify": {"push": True, "email": True, "digest_s": 120, "reminder_s": 86400, "on_failed": True, "on_verified": False},
    "verify_defaults": {"settle_s": 60, "deadline_s": 180},
    "preparers": {
        "service_start": {"enabled": True, "include_units": ["danaco-*.service", "e-kancelaria*.service"], "exclude_units": ["danaco-diagnostic.service", "ssh*.service"]},
        "service_crashloop_stop": {"enabled": True},
        "task_retry": {"enabled": True, "transient_only": True},
        "backup_job_start": {"enabled": False},
        "disk_cleanup": {"enabled": True, "trash_empty_min_gib": 10},
        "zombie_reap": {"enabled": True},
        "io_throttle": {"enabled": True},
        "ekancelaria_component_restart": {"enabled": True, "check_to_unit": {"proxy": "danaco-e-kancelaria-analysis-proxy.service"}},
        "tunnel_restart": {"enabled": True}, "container_start": {"enabled": True}, "memory_consumer_action": {"enabled": True},
        "security_updates_install": {"enabled": True}, "reboot_after_update": {"enabled": True}, "config_deploy": {"enabled": False},
    },
}


class TestUstawienKolejkiNapraw(PrzypadekZKatalogiem):
    def ustaw(self, **pola: Any):
        return ustawienia_probne(self.katalog, repair_queue=pola).repair_queue

    def test_bez_sekcji_kolejka_jest_wylaczona_z_wartosciami_domyslnymi_w_kodzie(self) -> None:
        k = ustawienia_probne(self.katalog).repair_queue
        self.assertEqual(
            (k.enabled, k.check_interval_s, k.expire_after_s, k.reprepare_after_failure_s, k.history_days, k.history_limit, k.condition_min_age_s),
            (False, 15, 86400, 3600, 30, 500, 180),
        )
        self.assertEqual((k.notify.push, k.notify.email, k.notify.digest_s, k.notify.reminder_s, k.notify.on_failed, k.notify.on_verified), (True, True, 120, 86400, True, False))
        self.assertEqual((k.verify_defaults.settle_s, k.verify_defaults.deadline_s), (60, 180))
        self.assertEqual(k.preparers, {})

    def test_pusta_sekcja_nie_wlacza_kolejki(self) -> None:
        self.assertFalse(self.ustaw().enabled)
        self.assertFalse(ustawienia_probne(self.katalog, repair_queue=None).repair_queue.enabled)

    def test_przyklad_pelnych_ustawien_jest_poprawny(self) -> None:
        k = self.ustaw(**PRZYKLAD_PELNYCH_USTAWIEN)
        self.assertTrue(k.enabled)
        self.assertEqual(k.przygotowawca("service_start").opcje, {"include_units": ["danaco-*.service", "e-kancelaria*.service"], "exclude_units": ["danaco-diagnostic.service", "ssh*.service"]})
        self.assertEqual(k.przygotowawca("task_retry").opcje, {"transient_only": True})
        self.assertEqual(k.przygotowawca("disk_cleanup").opcje, {"trash_empty_min_gib": 10})
        self.assertEqual(k.przygotowawca("ekancelaria_component_restart").opcje["check_to_unit"], {"proxy": "danaco-e-kancelaria-analysis-proxy.service"})
        self.assertFalse(k.przygotowawca("backup_job_start").enabled)

    def test_przygotowawca_bez_wpisu_ma_wartosc_startowa_z_kodu(self) -> None:
        k = self.ustaw(enabled=True)
        self.assertTrue(k.przygotowawca("service_start").enabled)
        self.assertFalse(k.przygotowawca("backup_job_start").enabled)
        self.assertFalse(k.przygotowawca("config_deploy").enabled)
        self.assertFalse(k.przygotowawca("nieznany").enabled)

    def test_wszystkie_przygotowawcy_istniejacych_akcji_sa_znani_ustawieniom(self) -> None:
        istniejace_akcje = {"service_start", "service_crashloop_stop", "task_retry", "ekancelaria_component_restart", "site_backend_restart", "tunnel_restart", "container_start",
                 "container_unhealthy_restart", "container_loop_stop", "orphans_end", "security_updates_install", "reboot_after_update", "machine_stop", "timer_enable"}
        self.assertTrue(istniejace_akcje <= set(modul.PRZYGOTOWAWCY_KOLEJKI))
        self.assertTrue(all(modul.PRZYGOTOWAWCY_KOLEJKI[p] for p in istniejace_akcje))

    def test_niepoprawne_wartosci_koncza_sie_bledem_ustawien(self) -> None:
        for pola in (
            {"enabled": "tak"}, {"enabled": 1}, {"check_interval_s": 1}, {"check_interval_s": "15"}, {"check_interval_s": True}, {"expire_after_s": 10},
            {"history_limit": 10}, {"history_days": 0}, {"condition_min_age_s": -1}, {"reprepare_after_failure_s": -5},
            {"notify": {"push": "tak"}}, {"notify": {"digest_s": 99999}}, {"notify": {"reminder_s": 10}}, {"notify": []},
            {"verify_defaults": {"settle_s": 200, "deadline_s": 100}}, {"verify_defaults": {"deadline_s": 0}}, {"verify_defaults": "x"},
            {"preparers": []}, {"preparers": {"nie-ma": {"enabled": True}}}, {"preparers": {"service_start": True}}, {"preparers": {"service_start": {"enabled": "nie"}}},
            {"preparers": {"service_start": {"include_units": "danaco-*"}}}, {"preparers": {"service_start": {"include_units": [""]}}},
            {"preparers": {"task_retry": {"transient_only": "tak"}}}, {"preparers": {"disk_cleanup": {"trash_empty_min_gib": -1}}},
            {"preparers": {"ekancelaria_component_restart": {"check_to_unit": {"proxy": 5}}}}, {"preparers": {"ekancelaria_component_restart": {"check_to_unit": []}}},
        ):
            with self.subTest(pola=pola), self.assertRaises(BladUstawien):
                self.ustaw(**pola)

    def test_nieznane_pola_sa_bledem_na_kazdym_poziomie(self) -> None:
        for pola in (
            {"nieznane": 1}, {"notify": {"sms": True}}, {"verify_defaults": {"retry": 3}}, {"preparers": {"service_start": {"restart_always": True}}},
            {"preparers": {"zombie_reap": {"include_units": ["x"]}}},
        ):
            with self.subTest(pola=pola), self.assertRaises(BladUstawien) as kontekst:
                self.ustaw(**pola)
            self.assertIn("repair_queue", str(kontekst.exception))

    def test_nieznany_klucz_najwyzszego_poziomu_dalej_zatrzymuje_ustawienia(self) -> None:
        with self.assertRaises(BladUstawien):
            ustawienia_probne(self.katalog, repair_queu={"enabled": True})
        self.assertIn("repair_queue", modul.POLA_NAJWYZSZEGO_POZIOMU)

    def test_ustawienia_domyslnie_wylaczaja_kolejke_takze_w_plikach_startowych_repozytorium(self) -> None:
        import json
        from pathlib import Path

        katalog = Path(__file__).resolve().parents[2] / "diagnostic-config"
        pliki = sorted(katalog.glob("settings-*.json")) if katalog.is_dir() else []
        for plik in pliki:
            dane = json.loads(plik.read_text(encoding="utf-8"))
            with self.subTest(plik=plik.name):
                self.assertNotIn("repair_queue", dane, "klucz dopisuje koordynator po wydaniu kodu, a nie ten etap")


if __name__ == "__main__":
    unittest.main()
