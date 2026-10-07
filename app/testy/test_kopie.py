from datetime import datetime, timedelta, timezone

from danaco_diagnostic import alarmy, kopie

from .podstawa import PrzypadekZKatalogiem
from .test_alarmy import stan_zdrowy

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


def wykonawca(argv, _czas_s):
    assert argv[:3] == ["systemd-run", "--quiet", "--pipe"] and "veeamconfig" in argv, argv
    argv = argv[argv.index("veeamconfig"):]
    polecenie = " ".join(argv[1:3])
    return {"job list": (0, JOB_LIST), "schedule show": (0, HARMONOGRAM), "session list": (0, SESJE), "session log": (0, DZIENNIK)}.get(polecenie, (1, ""))


class TestOdczytuKopii(PrzypadekZKatalogiem):
    def test_zadania_sesje_i_blad_ostatniej_nieudanej(self) -> None:
        wynik = kopie.zmierz(wykonawca)
        self.assertEqual(wynik["zadania"], [{"nazwa": "vspc-tenant-cc1-878952-danaco-nexus-14d_retention", "harmonogram": "codziennie o 22:00", "automatycznie": True}])
        self.assertEqual([s["stan"] for s in wynik["sesje"]], ["running", "failed", "success"])
        self.assertIsNone(wynik["sesje"][0]["zakonczono"])
        self.assertEqual(wynik["sesje"][1]["blad"], "Snapshot overflow")
        self.assertIsNone(wynik["sesje"][2]["blad"])
        self.assertEqual(wynik["ostatnia_udana"], wynik["sesje"][2]["zakonczono"])

    def test_wiersz_z_inna_liczba_kolumn(self) -> None:
        naglowek = ["Job name", "Type", "State", "Error"]
        self.assertEqual(kopie._wiersz(naglowek, ["a", "Backup"]), {"Job name": "a", "Type": "Backup", "State": "", "Error": ""})
        self.assertEqual(kopie._wiersz(naglowek, ["a", "Backup", "Failed", "Snapshot", "overflow"])["Error"], "Snapshot  overflow")

    def test_agent_nie_odpowiada(self) -> None:
        self.assertEqual(kopie.zmierz(lambda argv, czas_s: (1, ""))["dostepne"], False)

    def test_brak_kopii_w_wyjsciu(self) -> None:
        wynik = kopie.zmierz(lambda argv, czas_s: (0, "Job name    Type  ID  State\nTotal amount: 0\n") if "session" in argv else wykonawca(argv, czas_s))
        self.assertEqual((wynik["sesje"], wynik["ostatnia_udana"]), ([], None))


class TestAlarmowKopii(PrzypadekZKatalogiem):
    def alarmy_kopii(self, sekcja: dict) -> list[dict]:
        stan = stan_zdrowy()
        stan["kopie"] = sekcja
        k = self.kontekst(wykonawca=lambda argv, czas_s: (0, ""))
        return [a for a in alarmy.zbierz(k, stan) if a["obszar"] == "kopie"]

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
        wynik = kopie.zmierz(wykonaj)
        self.assertEqual(len(wynik["sesje"]), kopie.MAKS_SESJI)
        self.assertIsNotNone(wynik["ostatnia_udana"])
