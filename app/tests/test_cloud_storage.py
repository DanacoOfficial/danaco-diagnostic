# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Magazyny sieciowe i rclone: montowania, zajętość z progami, alarm 91 % z danych próbnych, zdalne rclone bez sekretów, szybkość transferów z dziennika i zdalnego sterowania."""

import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from danaco_diagnostic.cloud_http import HttpResponse
from danaco_diagnostic.cloud_settings import CloudSettings
from danaco_diagnostic.cloud_storage import (backups_from_state, level, local_mounts, merge_mounts, parse_mounts, parse_rclone_log, rclone_remotes, rclone_transfers,
                                            state_mounts)

from .sample_state import stan_zbiorczy

UDZIAL = "/mnt/kopie_zapasowe/udzial_sieciowy_ovh_serwera_danaco"
MOUNTS = f"""/dev/mapper/vg-system / ext4 rw 0 0
tmpfs /run tmpfs rw 0 0
51.77.1.20:/export/kopie {UDZIAL} nfs4 rw,vers=4.2 0 0
remote:bucket /mnt/chmura\\040rclone fuse.rclone rw 0 0
/dev/sdb1 /mnt/lokalny ext4 rw 0 0
"""
GIB = 1024 ** 3


def statvfs(percent_used: float, total_gib: int = 100):
    blocks = total_gib * GIB // 4096
    free = int(blocks * (100 - percent_used) / 100)
    return lambda path: SimpleNamespace(f_blocks=blocks, f_frsize=4096, f_bavail=free, f_bfree=free)


class TestMontowan(unittest.TestCase):
    def test_tablica_montowan_i_progi(self) -> None:
        self.assertEqual(parse_mounts(MOUNTS)[3], {"urzadzenie": "remote:bucket", "punkt": "/mnt/chmura rclone", "typ": "fuse.rclone"})
        ustawienia = CloudSettings()
        self.assertEqual([level(p, ustawienia) for p in (None, 50, 85, 89.9, 90, 100)], ["nieznany", "ok", "ostrzezenie", "ostrzezenie", "krytyczny", "krytyczny"])

    def test_lokalne_magazyny_sieciowe_i_pod_katalogiem_mnt_bez_systemowych(self) -> None:
        magazyny = local_mounts(CloudSettings(), MOUNTS, "danaco-server", statvfs(91))
        self.assertEqual([m["punkt"] for m in magazyny], [UDZIAL, "/mnt/chmura rclone", "/mnt/lokalny"])
        udzial = magazyny[0]
        self.assertEqual((udzial["typ"], udzial["uzycie_proc"], udzial["poziom"], udzial["serwer"], udzial["zrodlo_danych"]), ("nfs4", 91.0, "krytyczny", "danaco-server", "montowanie"))
        self.assertEqual(udzial["razem_b"], 100 * GIB)
        self.assertAlmostEqual(udzial["wolne_b"] / GIB, 9, places=1)

    def test_zawieszony_udzial_i_blad_odczytu_nie_blokuja_listy(self) -> None:
        def zepsute(sciezka: str):
            raise OSError(116, "Stale file handle")
        magazyny = local_mounts(CloudSettings(), MOUNTS, "s", zepsute)
        self.assertEqual({m["poziom"] for m in magazyny}, {"nieznany"})
        self.assertIn("Stale file handle", magazyny[0]["blad"])

    def test_alarm_91_proc_ze_stanu_probnego_bez_wpisu_na_liscie_dyskow(self) -> None:
        stan = stan_zbiorczy(["http://127.0.0.1:18999"], datetime(2026, 10, 21, 18, tzinfo=timezone.utc))["serwery"]["danaco-nexus"]
        magazyny = state_mounts(CloudSettings(), "danaco-nexus", stan)
        self.assertEqual(len(magazyny), 1)
        udzial = magazyny[0]
        self.assertEqual((udzial["punkt"], udzial["uzycie_proc"], udzial["poziom"], udzial["zrodlo_danych"]), (UDZIAL, 91.0, "krytyczny", "alarm"))
        self.assertEqual(udzial["alarm"]["poziom"], "ostrzezenie")
        self.assertIn("91%", udzial["alarm"]["tekst"])
        self.assertEqual(udzial["wolne_b"], 9 * GIB)

    def test_dysk_ze_stanu_z_alarmem_i_laczenie_ze_zrodlem_montowania(self) -> None:
        stan = {"alarmy": [{"obszar": "dysk", "cel": UDZIAL, "poziom": "ostrzezenie", "tekst": "Dysk zapełniony w 91%", "od": "x"}],
                "dyski": [{"punkt": "/", "system_plikow": "ext4", "razem_b": 10, "wolne_b": 5, "uzycie_proc": 50.0},
                          {"punkt": UDZIAL, "urzadzenie": "nas:/kopie", "system_plikow": "nfs4", "razem_b": 100 * GIB, "wolne_b": 9 * GIB, "uzycie_proc": 91.0}]}
        ze_stanu = state_mounts(CloudSettings(), "danaco-server", stan)
        self.assertEqual([m["punkt"] for m in ze_stanu], [UDZIAL])
        polaczone = merge_mounts(ze_stanu, local_mounts(CloudSettings(), MOUNTS, "danaco-server", statvfs(91)))
        udzial = next(m for m in polaczone if m["punkt"] == UDZIAL)
        self.assertEqual((udzial["alarm"]["poziom"], udzial["zrodlo_danych"], udzial["uzycie_proc"]), ("ostrzezenie", "stan", 91.0))
        self.assertEqual(len({(m["serwer"], m["punkt"]) for m in polaczone}), len(polaczone))


class TestRclone(unittest.TestCase):
    def setUp(self) -> None:
        katalog = tempfile.TemporaryDirectory()
        self.addCleanup(katalog.cleanup)
        self.katalog = Path(katalog.name)

    def test_zdalne_bez_hasel_i_tokenow(self) -> None:
        plik = self.katalog / "rclone.conf"
        plik.write_text("[ovh-s3]\ntype = s3\nprovider = Other\nendpoint = https://s3.sbg.io.cloud.ovh.net\nregion = sbg\naccess_key_id = AKIATAJNY\nsecret_access_key = TAJNYSEKRET\n\n"
                        "[drive]\ntype = drive\ntoken = {\"access_token\":\"TAJNYTOKEN\"}\n\n[encrypted-backup]\ntype = crypt\npassword = TAJNEHASLO\n", encoding="utf-8")
        wynik = rclone_remotes((plik, self.katalog / "brak.conf"))
        self.assertTrue(wynik["znaleziono_plik"])
        self.assertEqual([(z["nazwa"], z["type"]) for z in wynik["zdalne"]], [("ovh-s3", "s3"), ("drive", "drive"), ("encrypted-backup", "crypt")])
        tekst = json.dumps(wynik)
        for tajne in ("AKIATAJNY", "TAJNYSEKRET", "TAJNYTOKEN", "TAJNEHASLO"):
            self.assertNotIn(tajne, tekst)
        self.assertEqual(wynik["zdalne"][0]["endpoint"], "https://s3.sbg.io.cloud.ovh.net")

    def test_brak_pliku_konfiguracji_to_pusta_lista(self) -> None:
        wynik = rclone_remotes((self.katalog / "nie-ma",))
        self.assertEqual((wynik["znaleziono_plik"], wynik["zdalne"], wynik["bledy"]), (False, [], []))

    def test_dziennik_json_i_tekstowy_daja_szybkosc_ostatnich_transferow(self) -> None:
        tekst = "\n".join([
            json.dumps({"level": "info", "msg": "x", "time": "2026-10-21T17:00:00Z", "stats": {"bytes": 1000, "speed": 2_000_000, "errors": 0, "transfers": 1}}),
            "to nie jest statystyka", "{zepsuty json",
            json.dumps({"time": "2026-10-21T17:01:00Z", "stats": {"bytes": 5000, "speed": 4_000_000.5, "errors": 1, "transfers": 2}}),
            "Transferred:   	    1.5 GiB / 3 GiB, 50%, 20.5 MiB/s, ETA 1m10s",
        ])
        wiersze = parse_rclone_log(tekst)
        self.assertEqual([(w["szybkosc_bps"], w["bledy"]) for w in wiersze], [(2_000_000, 0), (4_000_000, 1), (21495808, 0)])
        self.assertEqual(wiersze[2]["bajty"], int(1.5 * GIB))

    def test_transfery_z_pliku_dziennika(self) -> None:
        dziennik = self.katalog / "rclone.log"
        dziennik.write_text(json.dumps({"time": "t", "stats": {"bytes": 10, "speed": 1000, "errors": 0, "transfers": 1}}) + "\n" + json.dumps({"time": "u", "stats": {"bytes": 20, "speed": 3000}}) + "\n")
        transfery = rclone_transfers(CloudSettings(rclone_log_file=dziennik), lambda z: HttpResponse(404), 0.0)
        self.assertEqual((transfery["zrodlo"], transfery["srednia_bps"], transfery["maks_bps"], len(transfery["ostatnie"])), ("dziennik", 2000, 3000, 2))
        self.assertIsNone(transfery["komunikat"])

    def test_transfery_ze_zdalnego_sterowania_i_bez_zrodel(self) -> None:
        odpowiedz = HttpResponse(200, {}, json.dumps({"speed": 7777.9, "bytes": 99, "errors": 0, "transfers": 3}).encode())
        wywolania = []

        def transport(zadanie):
            wywolania.append((zadanie.method, zadanie.url))
            return odpowiedz
        transfery = rclone_transfers(CloudSettings(rclone_rc_url="http://127.0.0.1:5572"), transport, 1792605600.0)
        self.assertEqual((transfery["zrodlo"], transfery["maks_bps"], transfery["ostatnie"][0]["czas"]), ("rc", 7777, "2026-10-21T18:00:00Z"))
        self.assertEqual(wywolania, [("POST", "http://127.0.0.1:5572/core/stats")])
        brak = rclone_transfers(CloudSettings(), transport, 0.0)
        self.assertEqual((brak["zrodlo"], brak["ostatnie"], brak["srednia_bps"]), ("brak", [], None))
        self.assertIn("cloud.rclone_log_file", brak["komunikat"])
        nieczytelny = rclone_transfers(CloudSettings(rclone_log_file=self.katalog / "nie-ma.log"), transport, 0.0)
        self.assertIn("Nie można odczytać dziennika", nieczytelny["komunikat"])


class TestKopii(unittest.TestCase):
    def test_podsumowanie_kopii_z_stanu_serwera(self) -> None:
        stan = stan_zbiorczy(["http://127.0.0.1:18999"], datetime(2026, 10, 21, 18, tzinfo=timezone.utc))["serwery"]["danaco-nexus"]
        kopie = backups_from_state("danaco-nexus", stan)
        self.assertEqual((kopie["ostatni_stan"], kopie["nieudane_7d"], kopie["przebiegi_7d"], kopie["ostatni_czas_s"]), ("failed", 1, 2, 3600))
        self.assertEqual(kopie["ostatnia_udana"], "2026-10-20T16:00:00Z")
        self.assertIsNone(backups_from_state("x", {"kopie": {"dostepne": False}}))
        self.assertIsNone(backups_from_state("x", {}))


if __name__ == "__main__":
    unittest.main()
