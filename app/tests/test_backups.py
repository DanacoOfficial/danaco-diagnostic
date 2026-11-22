# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
from datetime import datetime, timedelta, timezone
from unittest import mock

from danaco_diagnostic import alerts, backups
from danaco_diagnostic.context import BladZrodla
from danaco_diagnostic.authentication import BladAkcji

from .base import PrzypadekZKatalogiem
from .test_alerts import stan_zdrowy

JOB_LIST = """Name                                               ID                                      Type        Repository
vspc-tenant-cc1-878952-danaco-nexus-14d_retention  {bf18ec1c-b859-49c7-9d86-10b274dd7ec0}  All System  [VSPC][tenant]repo
"""
HARMONOGRAM = "Name: vspc-tenant-cc1-878952-danaco-nexus-14d_retention\nSchedule: \nEvery day\nAt: 22:00\nRun automatically: enabled\n"
SESJE = """Job name                                           Type    ID                                      State    Created at        Started at        Finished at
vspc-tenant-cc1-878952-danaco-nexus-14d_retention  Backup  {94f2a449-b5d7-4b6c-a88a-f50f3e5e66c4}  Failed   2026-10-06 22:00  2026-10-06 22:00  2026-10-06 22:21
vspc-tenant-cc1-878952-danaco-nexus-14d_retention  Backup  {11111111-b5d7-4b6c-a88a-f50f3e5e66c4}  Success  2026-10-05 22:00  2026-10-05 22:00  2026-10-05 22:40
vspc-tenant-cc1-878952-danaco-nexus-14d_retention  Backup  {22222222-b5d7-4b6c-a88a-f50f3e5e66c4}  Running  2026-10-07 22:00  2026-10-07 22:00
Total amount: 3
"""
DZIENNIK = """2026-10-06 22:05:48 UTC [error] Backing up md5 24.3 GB at 29.4 MB/s (1%)
2026-10-06 22:21:16 UTC [error] Failed to perform backup
2026-10-06 22:21:16 UTC [error] Snapshot overflow
2026-10-06 22:21:16 UTC [error] Processing finished with errors at 2026-10-06 22:21:16 UTC
"""


JOB_INFO = "ID: {bf18ec1c-b859-49c7-9d86-10b274dd7ec0}\nName: vspc-tenant-cc1-878952-danaco-nexus-14d_retention\nOptions:\n   Compression: Lz4\n   Max days: 14\n   Block size: 1024 KB\n"
KOPIE = """Job name                                                          Backup ID                               Repository                                          Created at
vspc-tenant-cc1-878952-danaco-nexus-14d_retention - danaco-nexus  {b4fa9aed-5ae7-4157-963d-43d8603ce3c8}  [VSPC-CGW71.PROD01][vspc-tenant-cc1-878952]repo  2026-10-06 22:00
"""
PUNKTY = """Job name                                                          OIB ID                                  Type       Created at        Is corrupt  Retention
vspc-tenant-cc1-878952-danaco-nexus-14d_retention - danaco-nexus  {f90b2d6b-9679-4a79-938e-2e8b3bc149fc}  Full       2026-10-08 22:03  false
vspc-tenant-cc1-878952-danaco-nexus-14d_retention - danaco-nexus  {a1b2c3d4-9679-4a79-938e-2e8b3bc149fc}  Increment  2026-10-09 22:01  true
"""


def wykonawca(argv, _czas_s):
    assert argv[:3] == ["systemd-run", "--quiet", "--pipe"] and "veeamconfig" in argv, argv
    argv = argv[argv.index("veeamconfig"):]
    polecenie = " ".join(argv[1:3])
    return {"job list": (0, JOB_LIST), "schedule show": (0, HARMONOGRAM), "session list": (0, SESJE), "session log": (0, DZIENNIK),
            "job info": (0, JOB_INFO), "backup list": (0, KOPIE), "point list": (0, PUNKTY)}.get(polecenie, (1, ""))


class TestOdczytuKopii(PrzypadekZKatalogiem):
    def test_zadania_sesje_i_blad_ostatniej_nieudanej(self) -> None:
        with mock.patch("danaco_diagnostic.schedule.strefa_serwera_z_plikow", return_value="Etc/UTC"):
            wynik = backups.zmierz(wykonawca)
        # Godzina agenta to czas serwera (UTC): strona podaje też czas polski, zgodny z czasami sesji pokazywanymi po polsku.
        harmonogram = wynik["zadania"][0].pop("harmonogram")
        # 22:00 UTC to w Polsce 23:00 zimą (CET, UTC+1) i 00:00 latem (CEST, UTC+2).
        self.assertRegex(harmonogram, r"^codziennie o 22:00 UTC \((23|00):00 .*w Polsce\)$")
        self.assertEqual(wynik["zadania"], [{"nazwa": "vspc-tenant-cc1-878952-danaco-nexus-14d_retention", "automatycznie": True, "retencja_dni": 14}])
        self.assertEqual([s["stan"] for s in wynik["sesje"]], ["running", "failed", "success"])
        self.assertIsNone(wynik["sesje"][0]["zakonczono"])
        self.assertEqual(wynik["sesje"][1]["blad"], "Snapshot overflow")
        self.assertIsNone(wynik["sesje"][2]["blad"])
        self.assertEqual(wynik["ostatnia_udana"], wynik["sesje"][2]["zakonczono"])

    def test_punkty_przywracania_od_najnowszego_z_rodzajem_i_uszkodzeniem(self) -> None:
        wynik = backups.zmierz(wykonawca)
        self.assertTrue(wynik["punkty_odczytane"])
        self.assertEqual([p["id"] for p in wynik["punkty"]], ["a1b2c3d4-9679-4a79-938e-2e8b3bc149fc", "f90b2d6b-9679-4a79-938e-2e8b3bc149fc"])
        najnowszy, najstarszy = wynik["punkty"]
        self.assertEqual((najnowszy["rodzaj"], najnowszy["uszkodzony"], najstarszy["rodzaj"], najstarszy["uszkodzony"]), ("increment", True, "full", False))
        self.assertEqual((najstarszy["kopia"], najstarszy["zadanie"]), ("b4fa9aed-5ae7-4157-963d-43d8603ce3c8", "vspc-tenant-cc1-878952-danaco-nexus-14d_retention"))
        self.assertTrue(najstarszy["utworzono"].startswith("2026-10-08") or najstarszy["utworzono"].startswith("2026-10-07"))

    def test_punkty_nieodczytane_nie_psuja_reszty_stanu(self) -> None:
        def bez_punktow(argv, czas_s):
            return (1, "") if "backup" in argv or "point" in argv else wykonawca(argv, czas_s)
        wynik = backups.zmierz(bez_punktow)
        self.assertEqual((wynik["dostepne"], wynik["punkty"], wynik["punkty_odczytane"]), (True, [], False))
        self.assertEqual(len(wynik["sesje"]), 3)

    def test_retencja_nieznana_gdy_job_info_nie_odpowiada(self) -> None:
        wynik = backups.zmierz(lambda argv, czas_s: (1, "") if "info" in argv else wykonawca(argv, czas_s))
        self.assertIsNone(wynik["zadania"][0]["retencja_dni"])

    def test_wiersz_z_inna_liczba_kolumn(self) -> None:
        naglowek = ["Job name", "Type", "State", "Error"]
        self.assertEqual(backups._wiersz(naglowek, ["a", "Backup"]), {"Job name": "a", "Type": "Backup", "State": "", "Error": ""})
        self.assertEqual(backups._wiersz(naglowek, ["a", "Backup", "Failed", "Snapshot", "overflow"])["Error"], "Snapshot  overflow")

    def test_agent_nie_odpowiada(self) -> None:
        self.assertEqual(backups.zmierz(lambda argv, czas_s: (1, ""))["dostepne"], False)

    def test_brak_kopii_w_wyjsciu(self) -> None:
        wynik = backups.zmierz(lambda argv, czas_s: (0, "Job name    Type  ID  State\nTotal amount: 0\n") if "session" in argv else wykonawca(argv, czas_s))
        self.assertEqual((wynik["sesje"], wynik["ostatnia_udana"]), ([], None))


class TestAlarmowKopii(PrzypadekZKatalogiem):
    def alarmy_kopii(self, sekcja: dict) -> list[dict]:
        stan = stan_zdrowy()
        stan["kopie"] = sekcja
        k = self.kontekst(wykonawca=lambda argv, czas_s: (0, ""))
        return [a for a in alerts.zbierz(k, stan) if a["obszar"] == "kopie"]

    def sekcja(self, *sesje, ostatnia_udana=None) -> dict:
        return {"dostepne": True, "zadania": [{"nazwa": "z"}], "sesje": list(sesje), "ostatnia_udana": ostatnia_udana, "zmierzono": "2026-10-07T00:00:00Z"}

    def test_brak_udanej_kopii_to_alarm_krytyczny_z_przyczyna(self) -> None:
        teraz = datetime.now(timezone.utc)
        nieudana = {"stan": "failed", "rozpoczeto": (teraz - timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ"), "blad": "Snapshot overflow"}
        wynik = self.alarmy_kopii(self.sekcja(nieudana))
        self.assertEqual([a["poziom"] for a in wynik], ["krytyczny"])
        self.assertIn("nie ma udanej kopii", wynik[0]["tekst"])
        self.assertIn("zabrakło miejsca na migawkę dysku", wynik[0]["tekst"])
        self.assertNotIn("Snapshot overflow", wynik[0]["tekst"])
        self.assertIn("migawkę", wynik[0]["rada"])

    def test_brak_katalogu_pamieci_roznicowej_ma_polska_przyczyne_i_rade_z_katalogiem(self) -> None:
        """Błąd agenta „The difference storage path [..] not found” to alarm z nazwą brakującego katalogu, nie angielski komunikat."""
        teraz = datetime.now(timezone.utc)
        udana = (teraz - timedelta(hours=26)).strftime("%Y-%m-%dT%H:%M:%SZ")
        blad = "The difference storage path [/danaco-server/danaco-cache/backup-snapshots] not found"
        nieudana = {"stan": "failed", "rozpoczeto": (teraz - timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ"), "blad": blad}
        wynik = self.alarmy_kopii(self.sekcja(nieudana, ostatnia_udana=udana))
        self.assertEqual([a["poziom"] for a in wynik], ["ostrzezenie"])
        self.assertIn("nie ma katalogu pamięci różnicowej kopii (/danaco-server/danaco-cache/backup-snapshots)", wynik[0]["tekst"])
        self.assertNotIn("difference storage", wynik[0]["tekst"])
        self.assertIn("utwórz katalog /danaco-server/danaco-cache/backup-snapshots", wynik[0]["rada"])

    def test_swieza_udana_kopia_i_nieudana_proba_to_ostrzezenie(self) -> None:
        teraz = datetime.now(timezone.utc)
        udana = (teraz - timedelta(hours=26)).strftime("%Y-%m-%dT%H:%M:%SZ")
        nieudana = {"stan": "failed", "rozpoczeto": (teraz - timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ"), "blad": None}
        self.assertEqual([a["poziom"] for a in self.alarmy_kopii(self.sekcja(nieudana, ostatnia_udana=udana))], ["ostrzezenie"])
        self.assertEqual(self.alarmy_kopii(self.sekcja({"stan": "success"}, ostatnia_udana=udana)), [])
        stara = (teraz - timedelta(hours=40)).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.assertEqual([a["poziom"] for a in self.alarmy_kopii(self.sekcja({"stan": "success"}, ostatnia_udana=stara))], ["krytyczny"])

    def test_bez_agenta_i_przed_pierwszym_odczytem_bez_alarmu(self) -> None:
        self.assertEqual(self.alarmy_kopii({"dostepne": False, "brak_agenta": True}), [])
        self.assertEqual(self.alarmy_kopii({"dostepne": True, "zadania": [], "sesje": [], "ostatnia_udana": None, "zmierzono": None}), [])
        self.assertEqual([a["poziom"] for a in self.alarmy_kopii({"dostepne": False, "powod": "Agent nie odpowiada."})], ["ostrzezenie"])


class TestKopiiInnegoTypu(PrzypadekZKatalogiem):
    def test_udana_kopia_zza_listy_innych_sesji(self) -> None:
        wiersze = ["Job name  Type  ID  State  Created at  Started at  Finished at"]
        for godzina in range(12):
            wiersze.append(f"z  Restore  {{r{godzina}}}  Success  2026-10-07 {godzina:02d}:00  2026-10-07 {godzina:02d}:00  2026-10-07 {godzina:02d}:10")
        wiersze.append("z  Backup  {b1}  Success  2026-10-06 22:00  2026-10-06 22:00  2026-10-06 23:00")
        tekst = "\n".join(wiersze) + "\n"

        def wykonaj(argv, czas_s):
            if "session" in argv and "list" in argv:
                return 0, tekst
            return wykonawca(argv, czas_s)
        wynik = backups.zmierz(wykonaj)
        self.assertEqual(len(wynik["sesje"]), backups.MAKS_SESJI)
        self.assertIsNotNone(wynik["ostatnia_udana"])


class TestOdczytuSesjiNaZadanie(PrzypadekZKatalogiem):
    def odczytaj(self, funkcja, parametry, polecenia=None, program=True):
        def wykonaj(argv, czas_s):
            if polecenia is not None:
                polecenia.append(argv[argv.index("veeamconfig"):])
            return wykonawca(argv, czas_s)
        with mock.patch.object(backups.shutil, "which", return_value="/usr/bin/veeamconfig" if program else None):
            return funkcja(self.kontekst(wykonawca=wykonaj), parametry)

    def tabela_sesji(self, ile: int) -> str:
        wiersze = ["Job name  Type  ID  State  Created at  Started at  Finished at"]
        for numer in range(ile):
            godzina = numer % 24
            wiersze.append(f"z  Backup  {{{numer:08x}-b5d7-4b6c-a88a-f50f3e5e66c4}}  Success  2026-09-{1 + numer // 24:02d} {godzina:02d}:00  2026-09-{1 + numer // 24:02d} {godzina:02d}:00  2026-09-{1 + numer // 24:02d} {godzina:02d}:30")
        return "\n".join(wiersze) + "\nTotal amount: " + str(ile) + "\n"

    def test_sesje_stronami_od_najnowszej_ponad_dziesiec(self) -> None:
        tabela = self.tabela_sesji(60)
        def wykonaj(argv, czas_s):
            return (0, tabela) if "session" in argv and "list" in argv else wykonawca(argv, czas_s)
        with mock.patch.object(backups.shutil, "which", return_value="/usr/bin/veeamconfig"):
            k = self.kontekst(wykonawca=wykonaj)
            pierwsza = backups.odczytaj_sesje(k, {"ilosc": 25})
            druga = backups.odczytaj_sesje(k, {"ilosc": 25, "przesuniecie": 25})
            ostatnia = backups.odczytaj_sesje(k, {"ilosc": 25, "przesuniecie": 50})
        self.assertEqual((pierwsza["razem"], len(pierwsza["sesje"]), len(druga["sesje"]), len(ostatnia["sesje"])), (60, 25, 25, 10))
        self.assertGreater(pierwsza["sesje"][0]["rozpoczeto"], druga["sesje"][0]["rozpoczeto"])
        self.assertTrue(set(s["id"] for s in pierwsza["sesje"]).isdisjoint(s["id"] for s in druga["sesje"]))

    def test_domyslna_strona_i_zle_parametry(self) -> None:
        wynik = self.odczytaj(backups.odczytaj_sesje, None)
        self.assertEqual((wynik["razem"], wynik["przesuniecie"], wynik["ilosc"]), (3, 0, backups.DOMYSLNA_LICZBA_SESJI))
        for parametry in ({"ilosc": 0}, {"ilosc": backups.MAKS_LICZBA_SESJI + 1}, {"ilosc": "10"}, {"przesuniecie": -1}, {"przesuniecie": True}):
            with self.subTest(parametry=parametry), self.assertRaises(BladAkcji):
                self.odczytaj(backups.odczytaj_sesje, parametry)

    def test_dziennik_sesji_ma_poziomy_i_filtr_problemow(self) -> None:
        identyfikator = "94f2a449-b5d7-4b6c-a88a-f50f3e5e66c4"
        polecenia: list = []
        wynik = self.odczytaj(backups.odczytaj_dziennik_sesji, {"id": "{" + identyfikator + "}"}, polecenia)
        self.assertEqual(wynik["id"], identyfikator)
        self.assertEqual([w["poziom"] for w in wynik["wiersze"]], ["error"] * 4)
        self.assertEqual(wynik["wiersze"][2], {"czas": "2026-10-06 22:21:16 UTC", "poziom": "error", "tekst": "Snapshot overflow"})
        self.assertIn(["veeamconfig", "session", "log", "--id", "{" + identyfikator + "}"], polecenia)

    def test_dziennik_zwraca_tylko_ostatnie_wiersze_i_problemy(self) -> None:
        dlugi = "\n".join(f"2026-10-06 22:{n % 60:02d}:00 UTC [info] Krok {n}" for n in range(500)) + "\n2026-10-06 23:00:00 UTC [warning] Ostrzeżenie\nwiersz bez znacznika\n"

        def wykonaj(argv, czas_s):
            return (0, dlugi) if "log" in argv else wykonawca(argv, czas_s)
        with mock.patch.object(backups.shutil, "which", return_value="/usr/bin/veeamconfig"):
            k = self.kontekst(wykonawca=wykonaj)
            wszystko = backups.odczytaj_dziennik_sesji(k, {"id": "94f2a449-b5d7-4b6c-a88a-f50f3e5e66c4"})
            problemy = backups.odczytaj_dziennik_sesji(k, {"id": "94f2a449-b5d7-4b6c-a88a-f50f3e5e66c4", "tylko_problemy": True})
        self.assertEqual((wszystko["razem"], len(wszystko["wiersze"]), wszystko["wiersze"][-1]["poziom"]), (502, backups.MAKS_WIERSZY_DZIENNIKA, None))
        self.assertEqual([w["tekst"] for w in problemy["wiersze"]], ["Ostrzeżenie"])

    def test_ostrzezenie_agenta_jako_warn_jest_problemem(self) -> None:
        def wykonaj(argv, czas_s):
            return (0, "2026-10-06 22:00:00 UTC [info] Start\n2026-10-06 22:05:00 UTC [warn] Changed block tracking is disabled\n") if "log" in argv else wykonawca(argv, czas_s)
        with mock.patch.object(backups.shutil, "which", return_value="/usr/bin/veeamconfig"):
            wynik = backups.odczytaj_dziennik_sesji(self.kontekst(wykonawca=wykonaj), {"id": "94f2a449-b5d7-4b6c-a88a-f50f3e5e66c4", "tylko_problemy": True})
        self.assertEqual([(w["poziom"], w["tekst"]) for w in wynik["wiersze"]], [("warning", "Changed block tracking is disabled")])

    def test_dziennik_nie_zdradza_sekretow_z_wiersza(self) -> None:
        def wykonaj(argv, czas_s):
            return (0, "2026-10-06 22:00:00 UTC [error] login failed password=tajne123\n") if "log" in argv else wykonawca(argv, czas_s)
        with mock.patch.object(backups.shutil, "which", return_value="/usr/bin/veeamconfig"):
            wynik = backups.odczytaj_dziennik_sesji(self.kontekst(wykonawca=wykonaj), {"id": "94f2a449-b5d7-4b6c-a88a-f50f3e5e66c4"})
        self.assertNotIn("tajne123", wynik["wiersze"][0]["tekst"])

    def test_dziennik_tylko_dla_sesji_z_listy_i_poprawnego_id(self) -> None:
        for parametry, kod in (({"id": "99999999-b5d7-4b6c-a88a-f50f3e5e66c4"}, "cel-zmienil-sie"), ({"id": "; rm -rf /"}, "zle-zadanie"), ({}, "zle-zadanie"),
                               ({"id": "94f2a449-b5d7-4b6c-a88a-f50f3e5e66c4", "tylko_problemy": "tak"}, "zle-zadanie")):
            with self.subTest(parametry=parametry), self.assertRaises(BladAkcji) as blad:
                self.odczytaj(backups.odczytaj_dziennik_sesji, parametry)
            self.assertEqual(blad.exception.kod, kod)

    def test_odczyt_nie_wywoluje_polecen_zmieniajacych(self) -> None:
        polecenia: list = []
        self.odczytaj(backups.odczytaj_sesje, {}, polecenia)
        self.odczytaj(backups.odczytaj_dziennik_sesji, {"id": "94f2a449-b5d7-4b6c-a88a-f50f3e5e66c4"}, polecenia)
        zmieniajace = {"start", "stop", "delete", "restore", "reset", "create", "edit", "mount", "unmount"}
        self.assertTrue(polecenia)
        self.assertEqual([p for p in polecenia if zmieniajace & set(p[1:3])], [])

    def test_brak_agenta_i_blad_agenta_to_blad_zrodla(self) -> None:
        with self.assertRaises(BladZrodla):
            self.odczytaj(backups.odczytaj_sesje, {}, program=False)
        with mock.patch.object(backups.shutil, "which", return_value="/usr/bin/veeamconfig"), self.assertRaises(BladZrodla):
            backups.odczytaj_sesje(self.kontekst(wykonawca=lambda argv, czas_s: (1, "")), {})
