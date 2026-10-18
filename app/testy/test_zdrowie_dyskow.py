import json
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any
from unittest import mock

from danaco_diagnostic import alarmy, zdrowie_dyskow
from danaco_diagnostic.kontekst import BladLimituCzasu, BladPolecenia, Kontekst
from danaco_diagnostic.poczta import Poczta
from danaco_diagnostic.powiadomienia_alarmow import MIN_CZAS_TRWANIA_S, PowiadomieniaAlarmow
from danaco_diagnostic.ustawienia import Poczta as UstawieniaPoczty

from .podstawa import FalszywyZegar, PrzypadekZKatalogiem, ustawienia_probne
from .stan_probny import MDSTAT_PROBNY, odczyt_dysku_nvme_probny
from .test_alarmy import stan_zdrowy

MDSTAT_ZDEGRADOWANY = """Personalities : [raid1]
md1 : active raid1 nvme0n1p1[0] nvme1n1p1[2](F)
      523200 blocks [2/1] [U_]
      [=>...................]  recovery =  8.4% (44000/523200) finish=11.5min speed=51200K/sec
      bitmap: 1/1 pages [4KB], 65536KB chunk
"""
MDSTAT_ZAPASOWY = """md0 : active raid5 sda1[0] sdb1[1] sdc1[2] sdd1[3](S)
      2095104 blocks super 1.2 level 5, 512k chunk, algorithm 2 [3/3] [UUU]
"""


def macierz(tekst: str, nazwa: str) -> dict[str, Any]:
    return next(m for m in zdrowie_dyskow.rozbierz_mdstat(tekst) if m["nazwa"] == nazwa)


class TestOdczytuMdstat(PrzypadekZKatalogiem):
    def test_macierze_serwera_z_raid0_bez_nadmiarowosci_i_raid1_sprawnym(self) -> None:
        lista = {m["nazwa"]: m for m in zdrowie_dyskow.rozbierz_mdstat(MDSTAT_PROBNY)}
        self.assertEqual(sorted(lista), ["md1", "md2", "md3", "md5"])
        md5, md1 = lista["md5"], lista["md1"]
        self.assertEqual((md5["poziom"], md5["bez_nadmiarowosci"], md5["rozmiar_b"], md5["ocena"], md5["zdegradowana"]), ("raid0", True, 1824784384 * 1024, "ok", False))
        self.assertEqual([c["urzadzenie"] for c in md5["czlonkowie"]], ["nvme1n1p5", "nvme0n1p5"])
        self.assertEqual((md1["poziom"], md1["bez_nadmiarowosci"], md1["oczekiwane"], md1["dzialajace"], md1["mapa"], md1["ocena"]), ("raid1", False, 2, 2, "UU", "ok"))

    def test_zdegradowana_macierz_z_uszkodzonym_dyskiem_i_odbudowa(self) -> None:
        m = macierz(MDSTAT_ZDEGRADOWANY, "md1")
        self.assertEqual((m["zdegradowana"], m["dzialajace"], m["oczekiwane"], m["mapa"], m["uszkodzone"], m["ocena"]), (True, 1, 2, "U_", 1, "krytyczne"))
        self.assertEqual((m["operacja"], m["postep_proc"], m["pozostalo_min"], m["predkosc_kb_s"]), ("recovery", 8.4, 11.5, 51200))
        self.assertEqual([(c["urzadzenie"], c["uszkodzony"]) for c in m["czlonkowie"]], [("nvme0n1p1", False), ("nvme1n1p1", True)])

    def test_dysk_zapasowy_nie_jest_uszkodzony(self) -> None:
        m = macierz(MDSTAT_ZAPASOWY, "md0")
        self.assertEqual((m["poziom"], m["zdegradowana"], m["uszkodzone"], m["ocena"], m["czlonkowie"][3]["zapasowy"]), ("raid5", False, 0, "ok", True))

    def test_macierz_nieaktywna_jest_krytyczna(self) -> None:
        m = macierz("md0 : inactive sdb1[1](S) sdc1[2](S)\n      2095104 blocks super 1.2\n", "md0")
        self.assertEqual((m["stan"], m["poziom"], m["ocena"]), ("inactive", None, "krytyczne"))

    def test_synchronizacja_sprawnej_macierzy_to_uwaga_a_sprawdzanie_to_ok(self) -> None:
        sync = macierz("md1 : active raid1 sda1[0] sdb1[1]\n      523200 blocks [2/2] [UU]\n      [===>.........]  resync = 31.0% (162000/523200) finish=4.0min speed=90000K/sec\n", "md1")
        self.assertEqual((sync["operacja"], sync["ocena"], sync["zdegradowana"]), ("resync", "uwaga", False))
        kontrola = macierz("md1 : active raid1 sda1[0] sdb1[1]\n      523200 blocks [2/2] [UU]\n      [===>.........]  check = 31.0% (162000/523200) finish=4.0min speed=90000K/sec\n", "md1")
        self.assertEqual((kontrola["operacja"], kontrola["ocena"]), ("check", "ok"))
        odroczona = macierz("md1 : active raid1 sda1[0] sdb1[1]\n      523200 blocks [2/2] [UU]\n        resync=DELAYED\n", "md1")
        self.assertEqual((odroczona["operacja"], odroczona["oczekuje"], odroczona["ocena"]), ("resync", "delayed", "uwaga"))

    def test_pusty_i_niezrozumialy_plik_nie_daja_macierzy(self) -> None:
        self.assertEqual(zdrowie_dyskow.rozbierz_mdstat(""), [])
        self.assertEqual(zdrowie_dyskow.rozbierz_mdstat("Personalities :\nunused devices: <none>\n"), [])
        self.assertEqual(zdrowie_dyskow.rozbierz_mdstat("śmieci\n  bez struktury\n"), [])


class PodstawaDyskow(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.polecenia: list[list[str]] = []
        self.odczyty: dict[str, Any] = {"/dev/nvme0": odczyt_dysku_nvme_probny("/dev/nvme0"), "/dev/nvme1": odczyt_dysku_nvme_probny("/dev/nvme1")}
        self.brak_programu = False
        self.limit_skanowania = False
        self.limity: dict[str, float] = {}
        self.limity_dyskow: dict[str, float] = {}
        self.dyski_bez_odpowiedzi: set[str] = set()
        self.zegar_s = 0.0
        self.czas_skanowania_s = 0.0
        self.czas_odczytu_s = 0.0
        self.blad_uruchomienia: str | None = None
        # Obecność programu smartctl w PATH zależy od maszyny; test rozstrzyga ją sam (`brak_programu`).
        zalozenie = mock.patch.object(zdrowie_dyskow, "program_zainstalowany", lambda nazwa: not self.brak_programu)
        zalozenie.start()
        self.addCleanup(zalozenie.stop)
        self.proc = self.katalog / "proc"
        self.proc.mkdir()
        self.sys = self.katalog / "sys"
        self.sys.mkdir()
        self.poprzednia: dict[str, Any] = {}

    def wykonawca(self, argv: list[str], czas_s: float) -> tuple[int, str]:
        self.polecenia.append(argv)
        self.limity[argv[1]] = czas_s
        if self.brak_programu:
            raise BladPolecenia("Polecenie smartctl nie jest zainstalowane na tym serwerze.")
        if self.blad_uruchomienia:
            raise BladPolecenia(self.blad_uruchomienia)
        if argv[:2] == ["smartctl", "--scan"]:
            if self.limit_skanowania:
                raise BladLimituCzasu(f"Polecenie smartctl nie odpowiedziało w ciągu {czas_s:g} s.")
            self.zegar_s += self.czas_skanowania_s
            return 0, json.dumps({"devices": [{"name": n, "type": "nvme"} for n in self.odczyty]})
        self.limity_dyskow[argv[-1]] = czas_s
        if argv[-1] in self.dyski_bez_odpowiedzi or self.czas_odczytu_s > czas_s:
            self.zegar_s += czas_s
            raise BladLimituCzasu(f"Polecenie smartctl nie odpowiedziało w ciągu {czas_s:g} s.")
        self.zegar_s += self.czas_odczytu_s
        odczyt = self.odczyty[argv[-1]]
        return (0, odczyt if isinstance(odczyt, str) else json.dumps(odczyt))

    def zbierz(self) -> dict[str, Any]:
        return zdrowie_dyskow.zbierz(Kontekst(ustawienia_probne(self.katalog), self.poprzednia, wykonawca=self.wykonawca, proc=self.proc, sys=self.sys))

    def dyski(self) -> dict[str, dict[str, Any]]:
        return {d["urzadzenie"]: d for d in self.zbierz()["dyski"]["lista"]}

    def cykle(self, liczba: int) -> list[list[dict[str, Any]]]:
        """Kolejne odczyty dysków, każdy po upływie okresu zapamiętania poprzedniego, na zegarze sterowanym przez mock wykonawcy."""
        listy = []
        with mock.patch.object(zdrowie_dyskow, "time", SimpleNamespace(monotonic=lambda: self.zegar_s)):
            for _ in range(liczba):
                self.zegar_s += zdrowie_dyskow.ODSWIEZANIE_ODCZYTU_DYSKOW_S
                listy.append(self.zbierz()["dyski"]["lista"])
        return listy

    def ustaw_dyski(self, nazwy: list[str], **odczyt: Any) -> None:
        self.odczyty = {nazwa: odczyt_dysku_nvme_probny(nazwa, **odczyt) for nazwa in nazwy}


class TestZdrowiaDyskow(PodstawaDyskow):
    def test_zdrowy_dysk_nvme(self) -> None:
        d = self.dyski()["/dev/nvme0"]
        self.assertEqual((d["stan"], d["powody"], d["model"], d["zuzycie_proc"], d["temperatura_c"], d["godziny_pracy"]), ("ok", [], "SAMSUNG MZQL2960HCJR-00A07", 0, 41, 1281))
        self.assertEqual((d["zapas_proc"], d["bledy_nosnika"], d["dostepny"], d["pojemnosc_b"]), (100, 0, True, 960197124096))

    def test_oceny_dysku_wedlug_odczytu(self) -> None:
        przypadki = [
            ({"critical_warning": 1}, "krytyczny", "zapas bloków zamiennych spadł poniżej progu"),
            ({"critical_warning": 8}, "krytyczny", "tryb tylko do odczytu"),
            ({"available_spare": 10}, "krytyczny", "Zapas bloków zamiennych spadł do 10%"),
            ({"percentage_used": 100}, "krytyczny", "zużył całą deklarowaną trwałość"),
            ({"temperature": 83}, "krytyczny", "temperaturę krytyczną"),
            ({"percentage_used": 85}, "uwaga", "zużył 85%"),
            ({"media_errors": 3}, "uwaga", "nieusuwalne błędy danych: 3"),
            ({"temperature": 80}, "uwaga", "więcej niż dopuszcza producent"),
        ]
        for zmiany, stan, fragment in przypadki:
            with self.subTest(zmiany=zmiany):
                d = zdrowie_dyskow.dysk_z_odczytu(odczyt_dysku_nvme_probny(**zmiany))
                self.assertEqual(d["stan"], stan)
                self.assertTrue(any(fragment in p for p in d["powody"]), d["powody"])

    def test_przekroczenie_czasu_skanowania_to_osobny_komunikat_a_nie_brak_programu(self) -> None:
        self.limit_skanowania = True
        wynik = self.zbierz()["dyski"]
        self.assertFalse(wynik["dostepne"])
        self.assertIn("limit czasu", wynik["powod"])
        self.assertNotIn("nie ma programu", wynik["powod"])
        self.assertEqual(wynik["lista"], [])
        self.assertEqual(self.limity["--scan"], zdrowie_dyskow.LIMIT_SKANOWANIA_DYSKOW_S)

    def test_dysk_bez_odpowiedzi_nie_gasi_listy_pozostalych(self) -> None:
        self.dyski_bez_odpowiedzi = {"/dev/nvme1"}
        wynik = self.zbierz()["dyski"]
        self.assertTrue(wynik["dostepne"])
        dyski = {d["urzadzenie"]: d for d in wynik["lista"]}
        self.assertEqual((dyski["/dev/nvme0"]["dostepny"], dyski["/dev/nvme1"]["dostepny"]), (True, False))
        self.assertIn("limit czasu", dyski["/dev/nvme1"]["powod"])

    def test_zawieszone_dyski_zuzywaja_wspolny_budzet_a_reszta_jest_niesprawdzona(self) -> None:
        nazwy = [f"/dev/nvme{n}" for n in range(6)]
        self.odczyty = {nazwa: odczyt_dysku_nvme_probny(nazwa) for nazwa in nazwy}
        self.dyski_bez_odpowiedzi = set(nazwy)
        self.czas_skanowania_s = 5.0
        with mock.patch.object(zdrowie_dyskow, "time", SimpleNamespace(monotonic=lambda: self.zegar_s)):
            wynik = self.zbierz()["dyski"]
        czasy_odczytu = [self.limity_dyskow[n] for n in nazwy if n in self.limity_dyskow]
        self.assertEqual(czasy_odczytu, [zdrowie_dyskow.LIMIT_ODCZYTU_DYSKU_S, zdrowie_dyskow.LACZNY_BUDZET_ODCZYTU_DYSKOW_S - 5.0 - zdrowie_dyskow.LIMIT_ODCZYTU_DYSKU_S])
        self.assertLessEqual(self.zegar_s, zdrowie_dyskow.LACZNY_BUDZET_ODCZYTU_DYSKOW_S)
        self.assertTrue(wynik["dostepne"])
        self.assertEqual([d["urzadzenie"] for d in wynik["lista"]], nazwy)
        self.assertTrue(all(not d["dostepny"] and d["stan"] is None for d in wynik["lista"]))
        self.assertIn("limit czasu", wynik["lista"][0]["powod"])
        self.assertIn("łączny czas odczytu", wynik["lista"][1]["powod"])
        self.assertTrue(all(d["powod"].startswith("Nie sprawdzono") for d in wynik["lista"][2:]))

    def test_jeden_zawieszony_dysk_nie_odbiera_odczytu_zdrowym_dyskom_po_nim(self) -> None:
        nazwy = [f"/dev/nvme{n}" for n in range(4)]
        self.odczyty = {nazwa: odczyt_dysku_nvme_probny(nazwa) for nazwa in nazwy}
        self.dyski_bez_odpowiedzi = {nazwy[0]}
        self.czas_skanowania_s = 5.0
        with mock.patch.object(zdrowie_dyskow, "time", SimpleNamespace(monotonic=lambda: self.zegar_s)):
            dyski = {d["urzadzenie"]: d for d in self.zbierz()["dyski"]["lista"]}
        self.assertEqual([dyski[n]["dostepny"] for n in nazwy], [False, True, True, True])
        self.assertIn("limit czasu", dyski[nazwy[0]]["powod"])
        self.assertEqual(self.limity_dyskow[nazwy[1]], zdrowie_dyskow.LACZNY_BUDZET_ODCZYTU_DYSKOW_S - 5.0 - zdrowie_dyskow.LIMIT_ODCZYTU_DYSKU_S)

    def test_przydzial_rowny_najkrotszemu_jest_jeszcze_odczytywany_a_mniejszy_nie(self) -> None:
        nazwy = ["/dev/nvme0", "/dev/nvme1"]
        self.dyski_bez_odpowiedzi = {nazwy[0]}
        for czas_skanowania_s, odczytany in ((13.0, True), (13.5, False)):
            with self.subTest(czas_skanowania_s=czas_skanowania_s):
                self.poprzednia.clear()
                self.limity_dyskow.clear()
                self.zegar_s = 0.0
                self.czas_skanowania_s = czas_skanowania_s
                with mock.patch.object(zdrowie_dyskow, "time", SimpleNamespace(monotonic=lambda: self.zegar_s)):
                    dysk = self.dyski()[nazwy[1]]
                self.assertEqual(dysk["dostepny"], odczytany)
                self.assertEqual(nazwy[1] in self.limity_dyskow, odczytany)
                if odczytany:
                    self.assertEqual(self.limity_dyskow[nazwy[1]], zdrowie_dyskow.NAJKROTSZY_PRZYDZIAL_ODCZYTU_S)
                else:
                    self.assertTrue(dysk["powod"].startswith("Nie sprawdzono"))

    def test_dyski_niedostepne_w_poprzednim_odczycie_ida_na_koniec_kolejki(self) -> None:
        nazwy = [f"/dev/sd{litera}" for litera in "abcdef"]
        self.ustaw_dyski(nazwy)
        self.dyski_bez_odpowiedzi = set(nazwy[:2])
        self.czas_skanowania_s = 1.0
        self.czas_odczytu_s = 0.5
        pierwszy, drugi, trzeci = self.cykle(3)
        self.assertEqual([d["dostepny"] for d in pierwszy], [False] * 6)
        for cykl in (drugi, trzeci):
            self.assertEqual([d["urzadzenie"] for d in cykl], nazwy)
            self.assertEqual([d["dostepny"] for d in cykl], [False, False, True, True, True, True])
            self.assertTrue(all("limit czasu" in d["powod"] or "łączny czas" in d["powod"] for d in cykl[:2]))

    def test_niesprawdzone_dyski_nie_zostaja_niesprawdzone_na_stale_przy_wielu_zawieszonych(self) -> None:
        zawieszone = [f"/dev/sd{litera}" for litera in "abcd"]
        zdrowe = [f"/dev/sd{litera}" for litera in "efg"]
        self.ustaw_dyski(zawieszone + zdrowe)
        self.dyski_bez_odpowiedzi = set(zawieszone)
        self.czas_skanowania_s = 1.0
        self.czas_odczytu_s = 0.5
        cykle = [{d["urzadzenie"]: d for d in lista} for lista in self.cykle(8)]
        for numer, cykl in enumerate(cykle[3:], start=4):
            with self.subTest(cykl=numer):
                self.assertTrue(all(cykl[n]["dostepny"] for n in zdrowe))
        for nazwa in zawieszone:
            with self.subTest(dysk=nazwa):
                self.assertTrue(any(not (cykl[nazwa]['powod'] or '').startswith('Nie sprawdzono') for cykl in cykle[2:5]))

    def test_dysk_zawieszony_i_uzdrowiony_wraca_do_zwyklej_kolejki(self) -> None:
        nazwy = [f"/dev/sd{litera}" for litera in "abcd"]
        self.ustaw_dyski(nazwy)
        self.dyski_bez_odpowiedzi = {nazwy[0]}
        self.czas_skanowania_s = 1.0
        self.czas_odczytu_s = 0.5
        self.cykle(2)
        self.dyski_bez_odpowiedzi = set()
        _, po_naprawie = self.cykle(2)
        self.assertEqual([d["dostepny"] for d in po_naprawie], [True] * 4)
        self.assertEqual(list(self.limity_dyskow)[-4:], nazwy)

    def test_komunikat_dysku_z_obcietym_przydzialem_mowi_o_czasie_odczytu_a_nie_o_awarii(self) -> None:
        nazwy = ["/dev/nvme0", "/dev/nvme1"]
        self.dyski_bez_odpowiedzi = set(nazwy)
        self.czas_skanowania_s = 5.0
        with mock.patch.object(zdrowie_dyskow, "time", SimpleNamespace(monotonic=lambda: self.zegar_s)):
            pelny, obciety = self.zbierz()["dyski"]["lista"]
        self.assertIn("sterownik", pelny["powod"])
        self.assertIn("łączny czas odczytu dysków (45 s)", obciety["powod"])
        self.assertIn("10 s", obciety["powod"])
        for fragment in ("sterownik", "nie odpowiadać", "awari"):
            self.assertNotIn(fragment, obciety["powod"])

    def test_dysk_niesprawdzony_z_braku_budzetu_zachowuje_ostatnia_ocene(self) -> None:
        nazwy = ["/dev/sda", "/dev/sdb", "/dev/sdc"]
        self.ustaw_dyski(nazwy)
        self.odczyty["/dev/sdc"] = odczyt_dysku_nvme_probny("/dev/sdc", critical_warning=1)
        self.czas_skanowania_s = 1.0
        pierwszy = self.cykle(1)[0]
        self.dyski_bez_odpowiedzi = set(nazwy[:2])
        drugi = self.cykle(1)[0]
        ocena = pierwszy[2]
        self.assertEqual(ocena["stan"], "krytyczny")
        niesprawdzony = drugi[2]
        self.assertFalse(niesprawdzony["dostepny"])
        self.assertTrue(niesprawdzony["powod"].startswith("Nie sprawdzono"))
        self.assertEqual((niesprawdzony["stan"], niesprawdzony["powody"], niesprawdzony.get("model")), (ocena["stan"], ocena["powody"], ocena["model"]))

    def test_dysk_z_przekroczonym_limitem_czasu_zachowuje_ostatnia_ocene(self) -> None:
        nazwy = ["/dev/sda", "/dev/sdb"]
        self.ustaw_dyski(nazwy)
        self.odczyty["/dev/sdb"] = odczyt_dysku_nvme_probny("/dev/sdb", critical_warning=1)
        pierwszy = self.cykle(1)[0]
        self.dyski_bez_odpowiedzi = {"/dev/sdb"}
        drugi = self.cykle(1)[0]
        ocena, po_przekroczeniu = pierwszy[1], drugi[1]
        self.assertEqual(ocena["stan"], "krytyczny")
        self.assertFalse(po_przekroczeniu["dostepny"])
        self.assertIn("limit czasu", po_przekroczeniu["powod"])
        self.assertIn("poprzedniego odczytu", po_przekroczeniu["powod"])
        self.assertEqual((po_przekroczeniu["stan"], po_przekroczeniu["powody"], po_przekroczeniu.get("model")), (ocena["stan"], ocena["powody"], ocena["model"]))

    def test_dysk_z_obcietym_przydzialem_i_przekroczonym_czasem_zachowuje_ostatnia_ocene(self) -> None:
        nazwy = ["/dev/sda", "/dev/sdb"]
        self.ustaw_dyski(nazwy)
        self.odczyty["/dev/sdb"] = odczyt_dysku_nvme_probny("/dev/sdb", critical_warning=1)
        self.czas_skanowania_s = 1.0
        pierwszy = self.cykle(1)[0]
        self.dyski_bez_odpowiedzi = set(nazwy)
        drugi = self.cykle(1)[0]
        self.assertIn("łączny czas odczytu", drugi[1]["powod"])
        self.assertEqual((drugi[1]["dostepny"], drugi[1]["stan"], drugi[1]["powody"]), (False, pierwszy[1]["stan"], pierwszy[1]["powody"]))

    def test_odczyt_przerwany_budzetem_nie_glodzi_ostatniego_sprawnego_dysku(self) -> None:
        nazwy = [f"/dev/sd{litera}" for litera in "abcde"]
        self.ustaw_dyski(nazwy)
        self.czas_skanowania_s = 1.0
        self.czas_odczytu_s = 10.0
        cykle = [{d["urzadzenie"]: d for d in lista} for lista in self.cykle(6)]
        self.assertFalse(cykle[0]["/dev/sde"]["dostepny"])
        self.assertIn("łączny czas odczytu", cykle[0]["/dev/sde"]["powod"])
        for nazwa in nazwy:
            with self.subTest(dysk=nazwa):
                self.assertTrue(any(cykl[nazwa]["dostepny"] for cykl in cykle[:3]))

    def test_dysk_zawieszony_po_wczesniejszym_odczycie_idzie_na_koniec_mimo_obcietego_przydzialu(self) -> None:
        nazwy = ["/dev/sda", "/dev/sdb", "/dev/sdc"]
        self.ustaw_dyski(nazwy)
        self.czas_skanowania_s = 1.0
        self.cykle(1)
        self.dyski_bez_odpowiedzi = {"/dev/sda", "/dev/sdb"}
        self.cykle(3)
        self.polecenia.clear()
        self.cykle(1)
        odczytane = [argv[-1] for argv in self.polecenia if argv[1] != "--scan"]
        self.assertEqual(odczytane[0], "/dev/sdc")

    def test_ocena_zachowana_podaje_czas_odczytu_z_ktorego_pochodzi(self) -> None:
        nazwy = ["/dev/sda", "/dev/sdb"]
        self.ustaw_dyski(nazwy)
        self.odczyty["/dev/sdb"] = odczyt_dysku_nvme_probny("/dev/sdb", critical_warning=1)
        with mock.patch.object(Kontekst, "teraz_unix", return_value=datetime(2026, 10, 10, 12, 0, tzinfo=timezone.utc).timestamp()):
            self.assertNotIn("ocena_z", self.cykle(1)[0][1])
        self.dyski_bez_odpowiedzi = {"/dev/sdb"}
        for _ in range(2):
            self.assertEqual(self.cykle(1)[0][1]["ocena_z"], "2026-10-10T12:00:00Z")

    def test_zachowana_ocena_wygasa_po_kilku_odczytach_bez_powodzenia(self) -> None:
        nazwy = ["/dev/sda", "/dev/sdb"]
        self.ustaw_dyski(nazwy)
        self.odczyty["/dev/sdb"] = odczyt_dysku_nvme_probny("/dev/sdb", critical_warning=1)
        self.cykle(1)
        self.dyski_bez_odpowiedzi = {"/dev/sdb"}
        zachowane = [cykl[1] for cykl in self.cykle(zdrowie_dyskow.MAKS_CYKLI_ZACHOWANEJ_OCENY)]
        self.assertEqual([d["stan"] for d in zachowane], ["krytyczny"] * zdrowie_dyskow.MAKS_CYKLI_ZACHOWANEJ_OCENY)
        wygasly = self.cykle(1)[0][1]
        self.assertEqual((wygasly["dostepny"], wygasly["stan"], wygasly["powody"]), (False, None, []))
        self.assertNotIn("ocena_z", wygasly)
        self.assertIn("Poprzednia ocena wygasła", wygasly["powod"])
        self.assertEqual(self.cykle(1)[0][1]["stan"], None)

    def test_udany_odczyt_zeruje_licznik_wygasania_oceny(self) -> None:
        nazwy = ["/dev/sda", "/dev/sdb"]
        self.ustaw_dyski(nazwy)
        self.odczyty["/dev/sdb"] = odczyt_dysku_nvme_probny("/dev/sdb", critical_warning=1)
        self.cykle(1)
        for _ in range(3):
            self.dyski_bez_odpowiedzi = {"/dev/sdb"}
            self.cykle(zdrowie_dyskow.MAKS_CYKLI_ZACHOWANEJ_OCENY)
            self.dyski_bez_odpowiedzi = set()
            self.cykle(1)
        self.dyski_bez_odpowiedzi = {"/dev/sdb"}
        self.assertEqual(self.cykle(1)[0][1]["stan"], "krytyczny")

    def wymien_dysk(self, model_przed: str, serial_przed: str, model_po: str, serial_po: str) -> dict[str, Any]:
        """Dysk z oceną krytyczną przestaje odpowiadać; sysfs pokazuje już inny model albo numer seryjny. Zwraca wpis dysku po tym odczycie."""
        kontroler = self.sys / "class" / "nvme" / "nvme1"
        kontroler.mkdir(parents=True)
        self.odczyty["/dev/nvme1"] = {**odczyt_dysku_nvme_probny("/dev/nvme1", critical_warning=1), "model_name": model_przed, "serial_number": serial_przed}
        self.cykle(1)
        (kontroler / "model").write_text(model_po + "  \n", encoding="utf-8")
        (kontroler / "serial").write_text(serial_po + "\n", encoding="utf-8")
        self.dyski_bez_odpowiedzi = {"/dev/nvme1"}
        return self.cykle(1)[0][1]

    def test_ocena_zachowana_jest_odrzucana_po_zmianie_modelu(self) -> None:
        wymieniony = self.wymien_dysk("SAMSUNG MZQL2960HCJR-00A07", "SN-1", "INTEL SSDPE2KX010T8", "SN-1")
        self.assertEqual((wymieniony["dostepny"], wymieniony["stan"], wymieniony["powody"]), (False, None, []))
        self.assertIn("Zmienił się model lub numer seryjny", wymieniony["powod"])

    def test_ocena_zachowana_jest_odrzucana_po_zmianie_numeru_seryjnego(self) -> None:
        wymieniony = self.wymien_dysk("SAMSUNG MZQL2960HCJR-00A07", "SN-1", "SAMSUNG MZQL2960HCJR-00A07", "SN-2")
        self.assertEqual((wymieniony["dostepny"], wymieniony["stan"], wymieniony["powody"]), (False, None, []))
        self.assertIn("Zmienił się model lub numer seryjny", wymieniony["powod"])

    def test_ocena_zachowana_zostaje_gdy_sysfs_potwierdza_ten_sam_dysk_albo_nic_nie_wiadomo(self) -> None:
        self.odczyty["/dev/nvme1"] = odczyt_dysku_nvme_probny("/dev/nvme1", critical_warning=1)
        self.odczyty["/dev/nvme1"]["serial_number"] = "SN-1"
        self.cykle(1)
        self.dyski_bez_odpowiedzi = {"/dev/nvme1"}
        self.assertEqual(self.cykle(1)[0][1]["stan"], "krytyczny")
        kontroler = self.sys / "class" / "nvme" / "nvme1"
        kontroler.mkdir(parents=True)
        (kontroler / "model").write_text("SAMSUNG MZQL2960HCJR-00A07\n", encoding="utf-8")
        (kontroler / "serial").write_text("SN-1\n", encoding="utf-8")
        self.assertEqual(self.cykle(1)[0][1]["stan"], "krytyczny")

    def test_model_dysku_blokowego_skrocony_przez_sysfs_nie_jest_zmiana_dysku(self) -> None:
        self.ustaw_dyski(["/dev/sda"])
        self.odczyty["/dev/sda"] = {**odczyt_dysku_nvme_probny("/dev/sda", critical_warning=1), "model_name": "Samsung SSD 860 EVO 500GB"}
        self.cykle(1)
        urzadzenie = self.sys / "block" / "sda" / "device"
        urzadzenie.mkdir(parents=True)
        (urzadzenie / "model").write_text("Samsung SSD 860 \n", encoding="utf-8")
        self.dyski_bez_odpowiedzi = {"/dev/sda"}
        self.assertEqual(self.cykle(1)[0][0]["stan"], "krytyczny")
        (urzadzenie / "model").write_text("Samsung SSD 870 \n", encoding="utf-8")
        self.assertIsNone(self.cykle(1)[0][0]["stan"])

    def test_ocena_zostaje_gdy_nazwa_w_odczycie_rozni_sie_od_nazwy_ze_skanu(self) -> None:
        self.ustaw_dyski(["/dev/sda"])
        odczyt = odczyt_dysku_nvme_probny("/dev/sda", critical_warning=1)
        odczyt["device"]["name"] = "/dev/bus/0"
        self.odczyty["/dev/sda"] = odczyt
        self.assertEqual(self.cykle(1)[0][0]["urzadzenie"], "/dev/bus/0")
        self.dyski_bez_odpowiedzi = {"/dev/sda"}
        zachowany = self.cykle(1)[0][0]
        self.assertEqual((zachowany["urzadzenie"], zachowany["stan"]), ("/dev/bus/0", "krytyczny"))

    def test_dysk_z_nieczytelnym_wynikiem_nie_zachowuje_ostatniej_oceny(self) -> None:
        self.odczyty["/dev/nvme1"] = odczyt_dysku_nvme_probny("/dev/nvme1", critical_warning=1)
        self.cykle(1)
        self.odczyty["/dev/nvme1"] = "to nie jest json"
        po_awarii = self.cykle(1)[0][1]
        self.assertEqual((po_awarii["dostepny"], po_awarii["stan"], po_awarii["powody"]), (False, None, []))

    def test_dysk_niesprawdzony_bez_poprzedniej_oceny_zostaje_bez_oceny(self) -> None:
        nazwy = ["/dev/sda", "/dev/sdb", "/dev/sdc"]
        self.ustaw_dyski(nazwy)
        self.dyski_bez_odpowiedzi = set(nazwy[:2])
        self.czas_skanowania_s = 1.0
        niesprawdzony = self.cykle(1)[0][2]
        self.assertEqual((niesprawdzony["dostepny"], niesprawdzony["stan"], niesprawdzony["powody"]), (False, None, []))

    def test_udany_odczyt_zastepuje_ocene_z_poprzedniego_odczytu(self) -> None:
        nazwy = ["/dev/sda", "/dev/sdb"]
        self.ustaw_dyski(nazwy)
        self.odczyty["/dev/sdb"] = odczyt_dysku_nvme_probny("/dev/sdb", critical_warning=1)
        self.cykle(1)
        self.dyski_bez_odpowiedzi = {"/dev/sdb"}
        self.assertEqual(self.cykle(1)[0][1]["stan"], "krytyczny")
        self.dyski_bez_odpowiedzi = set()
        self.odczyty["/dev/sdb"] = odczyt_dysku_nvme_probny("/dev/sdb")
        po_odczycie = self.cykle(1)[0][1]
        self.assertEqual((po_odczycie["dostepny"], po_odczycie["powod"], po_odczycie["stan"], po_odczycie["powody"]), (True, None, "ok", []))

    def test_kolejne_przekroczenia_czasu_zachowuja_ocene_i_nie_dopisuja_informacji_wielokrotnie(self) -> None:
        nazwy = ["/dev/sda", "/dev/sdb"]
        self.ustaw_dyski(nazwy)
        self.odczyty["/dev/sdb"] = odczyt_dysku_nvme_probny("/dev/sdb", critical_warning=1)
        ocena = self.cykle(1)[0][1]
        self.dyski_bez_odpowiedzi = {"/dev/sdb"}
        for dysk in (cykl[1] for cykl in self.cykle(zdrowie_dyskow.MAKS_CYKLI_ZACHOWANEJ_OCENY)):
            self.assertEqual((dysk["dostepny"], dysk["stan"], dysk["powody"]), (False, "krytyczny", ocena["powody"]))
            self.assertEqual(dysk["powod"].count("poprzedniego odczytu"), 1)

    def test_odlaczony_dysk_traci_ocene_i_miejsce_w_kolejce(self) -> None:
        nazwy = ["/dev/sda", "/dev/sdb", "/dev/sdc"]
        self.ustaw_dyski(nazwy)
        self.odczyty["/dev/sdc"] = odczyt_dysku_nvme_probny("/dev/sdc", critical_warning=1)
        self.cykle(1)
        self.ustaw_dyski(nazwy[:2])
        self.assertEqual([d["urzadzenie"] for d in self.cykle(1)[0]], nazwy[:2])
        self.assertEqual(set(self.poprzednia["zdrowie_dyskow"].ostatnie_odczyty), set(nazwy[:2]))
        self.ustaw_dyski(nazwy)
        self.dyski_bez_odpowiedzi = {"/dev/sdc"}
        przywrocony = self.cykle(1)[0][2]
        self.assertEqual((przywrocony["dostepny"], przywrocony["stan"], przywrocony["powody"]), (False, None, []))

    def test_dodany_dysk_jest_odczytany_przed_dyskami_niedostepnymi(self) -> None:
        nazwy = ["/dev/sda", "/dev/sdb", "/dev/sdc"]
        self.ustaw_dyski(nazwy)
        self.dyski_bez_odpowiedzi = set(nazwy)
        self.czas_skanowania_s = 1.0
        self.cykle(3)
        self.ustaw_dyski([*nazwy, "/dev/sdd"])
        self.polecenia.clear()
        self.cykle(1)
        kolejnosc = [argv[-1] for argv in self.polecenia if argv[1] != "--scan"]
        self.assertEqual(kolejnosc[0], "/dev/sdd")

    def test_dysk_z_werdyktem_niezdany_jest_krytyczny(self) -> None:
        odczyt = odczyt_dysku_nvme_probny()
        odczyt["smart_status"]["passed"] = False
        d = zdrowie_dyskow.dysk_z_odczytu(odczyt)
        self.assertEqual((d["stan"], d["zdrowie_ok"]), ("krytyczny", False))

    def test_krytyczne_powody_sa_przed_ostrzezeniami(self) -> None:
        d = zdrowie_dyskow.dysk_z_odczytu(odczyt_dysku_nvme_probny(media_errors=2, critical_warning=4))
        self.assertEqual(d["stan"], "krytyczny")
        self.assertIn("niezawodność nośnika", d["powody"][0])

    def test_dysk_ata_z_sektorami_oczekujacymi(self) -> None:
        odczyt = {"smartctl": {"exit_status": 0}, "device": {"name": "/dev/sda", "type": "sat"}, "smart_status": {"passed": True}, "temperature": {"current": 34},
                  "ata_smart_attributes": {"table": [{"id": 5, "raw": {"value": 0}}, {"id": 197, "raw": {"value": 16}}, {"id": 198, "raw": {"value": 0}}]}}
        d = zdrowie_dyskow.dysk_z_odczytu(odczyt)
        self.assertEqual((d["stan"], d["typ"]), ("uwaga", "sat"))
        self.assertIn("sektory oczekujące na przeniesienie: 16", d["powody"][0])

    def test_odmowa_dostepu_do_urzadzenia_daje_dysk_bez_oceny(self) -> None:
        self.odczyty["/dev/nvme0"] = {"smartctl": {"exit_status": 2, "messages": [{"string": "Smartctl open device: /dev/nvme0 failed: Permission denied", "severity": "error"}]},
                                      "device": {"name": "/dev/nvme0", "type": "nvme"}}
        d = self.dyski()["/dev/nvme0"]
        self.assertEqual((d["dostepny"], d["stan"]), (False, None))
        self.assertIn("Permission denied", d["powod"])

    def test_nieczytelny_wynik_programu_nie_psuje_pozostalych_dyskow(self) -> None:
        self.odczyty["/dev/nvme0"] = "to nie jest json"
        dyski = self.dyski()
        self.assertEqual((dyski["/dev/nvme0"]["dostepny"], dyski["/dev/nvme1"]["stan"]), (False, "ok"))

    def test_wynik_odczytu_dyskow_jest_zapamietany_na_kilka_minut(self) -> None:
        zegar = [100.0]
        with mock.patch("danaco_diagnostic.zdrowie_dyskow.time") as czas:
            czas.monotonic.side_effect = lambda: zegar[0]
            self.zbierz()
            wywolania = len(self.polecenia)
            zegar[0] = 160.0
            self.zbierz()
            self.assertEqual(len(self.polecenia), wywolania)
            zegar[0] = 800.0
            self.zbierz()
            self.assertGreater(len(self.polecenia), wywolania)

    def test_bez_programu_smartctl_sa_dane_z_sysfs_bez_oceny(self) -> None:
        kontroler = self.sys / "class" / "nvme" / "nvme0"
        (kontroler / "hwmon3").mkdir(parents=True)
        (kontroler / "model").write_text("SAMSUNG MZVL2512HCJQ-00B07\n", encoding="utf-8")
        (kontroler / "firmware_rev").write_text("GXA7802Q\n", encoding="utf-8")
        (kontroler / "hwmon3" / "temp1_input").write_text("29850\n", encoding="utf-8")
        self.brak_programu = True
        sekcja = self.zbierz()["dyski"]
        self.assertTrue(sekcja["dostepne"])
        self.assertIn("nie ma programu smartctl", sekcja["powod"])
        self.assertEqual(sekcja["lista"], [{
            "urzadzenie": "/dev/nvme0", "typ": "nvme", "model": "SAMSUNG MZVL2512HCJQ-00B07", "firmware": "GXA7802Q", "pojemnosc_b": None, "dostepny": False,
            "powod": "Bez programu smartctl znane są tylko model, wersja oprogramowania i temperatura dysku.", "stan": None, "powody": [], "temperatura_c": 30,
        }])

    def test_blad_uruchomienia_smartctl_to_nie_brak_programu(self) -> None:
        """Program jest, ale nie dał się uruchomić (np. brak praw): sekcja niedostępna z komunikatem błędu, nie „nie ma programu” (A03-15)."""
        self.blad_uruchomienia = "Nie udało się uruchomić polecenia smartctl (Permission denied)."
        sekcja = self.zbierz()["dyski"]
        self.assertFalse(sekcja["dostepne"])
        self.assertEqual(sekcja["powod"], "Nie udało się uruchomić smartctl: Nie udało się uruchomić polecenia smartctl (Permission denied).")
        self.assertEqual(sekcja["lista"], [])

    def test_brak_programu_konczy_sie_na_skanowaniu(self) -> None:
        self.brak_programu = True
        sekcja = self.zbierz()["dyski"]
        self.assertTrue(sekcja["dostepne"])
        self.assertEqual([p[:2] for p in self.polecenia], [["smartctl", "--scan"]], "bez programu zbieracz nie próbuje czytać pojedynczych dysków")

    def test_atrapa_wykonawcy_bez_programu_w_path_nadal_czyta_dyski(self) -> None:
        """Testy strony budują sekcję prawdziwym zbieraczem z atrapą wykonawcy na maszynie bez smartctl: o braku programu decyduje dopiero
        nieudane uruchomienie, nie sam PATH."""
        with mock.patch.object(zdrowie_dyskow, "program_zainstalowany", lambda nazwa: False):
            sekcja = self.zbierz()["dyski"]
        self.assertTrue(sekcja["dostepne"])
        self.assertEqual(sorted(d["urzadzenie"] for d in sekcja["lista"]), ["/dev/nvme0", "/dev/nvme1"])

    def test_macierze_bez_pliku_mdstat_to_pusta_lista(self) -> None:
        self.assertEqual(self.zbierz()["macierze"], {"dostepne": True, "powod": None, "lista": []})
        (self.proc / "mdstat").write_text(MDSTAT_PROBNY, encoding="utf-8")
        self.assertEqual(len(self.zbierz()["macierze"]["lista"]), 4)

    def test_blad_odczytu_mdstat_nie_psuje_odczytu_dyskow(self) -> None:
        (self.proc / "mdstat").mkdir()
        sekcja = self.zbierz()
        self.assertFalse(sekcja["macierze"]["dostepne"])
        self.assertEqual(sekcja["macierze"]["lista"], [])
        self.assertEqual(len(sekcja["dyski"]["lista"]), 2)


class TestAlarmowZdrowiaDyskow(PodstawaDyskow):
    def alarmy(self, **sekcja: Any) -> list[dict[str, Any]]:
        stan = stan_zdrowy()
        stan["zdrowie_dyskow"] = {"macierze": {"dostepne": True, "powod": None, "lista": []}, "dyski": {"dostepne": True, "powod": None, "lista": []}, **sekcja}
        return [a for a in alarmy.zbierz(self.kontekst(wykonawca=lambda argv, czas_s: (0, "")), stan) if a["obszar"] == "dysk"]

    def macierze(self, tekst: str) -> dict[str, Any]:
        return {"dostepne": True, "powod": None, "lista": zdrowie_dyskow.rozbierz_mdstat(tekst)}

    def test_sprawny_serwer_nie_ma_alarmow_dyskow(self) -> None:
        sekcja = {"macierze": self.macierze(MDSTAT_PROBNY), "dyski": {"dostepne": True, "powod": None, "lista": list(self.dyski().values())}}
        self.assertEqual(self.alarmy(**sekcja), [])

    def test_zdegradowana_macierz_to_alarm_krytyczny_z_postepem_odbudowy(self) -> None:
        wynik = self.alarmy(macierze=self.macierze(MDSTAT_ZDEGRADOWANY))
        self.assertEqual(len(wynik), 1)
        a = wynik[0]
        self.assertEqual((a["poziom"], a["id"], a["cel"]), ("krytyczny", "dysk:raid-md1:krytyczny", "md1"))
        self.assertIn("jest zdegradowana: działa 1 z 2 dysków", a["tekst"])
        self.assertIn("Trwa odbudowa: 8,4%, do końca około 11 min.", a["tekst"])
        self.assertIn("Wymianę dysku", a["rada"])

    def test_uszkodzony_dysk_w_macierzy_bez_degradacji_to_alarm_krytyczny(self) -> None:
        wynik = self.alarmy(macierze=self.macierze("md0 : active raid5 sda1[0] sdb1[1](F) sdc1[2]\n      2095104 blocks [3/3] [UUU]\n"))
        self.assertEqual([(a["poziom"], a["tekst"]) for a in wynik], [("krytyczny", "W macierzy RAID md0 dysk sdb1 jest oznaczony jako uszkodzony.")])

    def test_nieaktywna_macierz_to_alarm_krytyczny(self) -> None:
        wynik = self.alarmy(macierze=self.macierze("md5 : inactive nvme0n1p5[0](S)\n      1824784384 blocks super 1.2\n"))
        self.assertEqual([(a["poziom"], a["id"]) for a in wynik], [("krytyczny", "dysk:raid-md5:krytyczny")])
        self.assertIn("jest nieaktywna", wynik[0]["tekst"])

    def test_synchronizacja_sprawnej_macierzy_to_tylko_informacja(self) -> None:
        wynik = self.alarmy(macierze=self.macierze("md1 : active raid1 sda1[0] sdb1[1]\n      523200 blocks [2/2] [UU]\n      [=>....]  resync =  5.0% (1/2) finish=9.0min speed=1K/sec\n"))
        self.assertEqual([a["poziom"] for a in wynik], ["informacja"])

    def test_alarm_dysku_w_stanie_krytycznym_i_z_zastrzezeniami(self) -> None:
        krytyczny = zdrowie_dyskow.dysk_z_odczytu(odczyt_dysku_nvme_probny("/dev/nvme1", critical_warning=1))
        uwaga = zdrowie_dyskow.dysk_z_odczytu(odczyt_dysku_nvme_probny("/dev/nvme0", media_errors=4))
        wynik = {a["cel"]: a for a in self.alarmy(dyski={"dostepne": True, "powod": None, "lista": [uwaga, krytyczny]})}
        self.assertEqual((wynik["/dev/nvme1"]["poziom"], wynik["/dev/nvme0"]["poziom"]), ("krytyczny", "ostrzezenie"))
        self.assertIn("Dysk /dev/nvme1 (SAMSUNG MZQL2960HCJR-00A07): Dysk zgłasza ostrzeżenie krytyczne", wynik["/dev/nvme1"]["tekst"])

    def test_niedostepne_sekcje_i_dyski_bez_oceny_nie_daja_alarmow(self) -> None:
        niedostepne = {"dostepne": False, "powod": "próbny", "lista": []}
        self.assertEqual(self.alarmy(macierze=niedostepne, dyski=niedostepne), [])
        bez_oceny = zdrowie_dyskow.dysk_z_odczytu(odczyt_dysku_nvme_probny())
        bez_oceny.update(dostepny=False, stan=None)
        self.assertEqual(self.alarmy(dyski={"dostepne": True, "powod": None, "lista": [bez_oceny]}), [])

    def test_dysk_niesprawdzony_z_braku_budzetu_nie_gasi_alarmu_krytycznego(self) -> None:
        nazwy = ["/dev/sda", "/dev/sdb", "/dev/sdc"]
        self.ustaw_dyski(nazwy)
        self.odczyty["/dev/sdc"] = odczyt_dysku_nvme_probny("/dev/sdc", critical_warning=1)
        self.czas_skanowania_s = 1.0
        pierwszy = self.cykle(1)[0]
        self.dyski_bez_odpowiedzi = set(nazwy[:2])
        drugi = self.cykle(1)[0]
        sekcja = {"dostepne": True, "powod": None, "lista": drugi}
        identyfikatory = [a["id"] for a in self.alarmy(dyski={"dostepne": True, "powod": None, "lista": pierwszy})]
        self.assertEqual(identyfikatory, ["dysk:zdrowie-/dev/sdc:krytyczny"])
        self.assertEqual([a["id"] for a in self.alarmy(dyski=sekcja)], identyfikatory)

    def test_odczyt_z_niesprawdzonym_dyskiem_nie_powoduje_ponownego_powiadomienia(self) -> None:
        nazwy = ["/dev/sda", "/dev/sdb", "/dev/sdc"]
        self.ustaw_dyski(nazwy)
        self.odczyty["/dev/sdc"] = odczyt_dysku_nvme_probny("/dev/sdc", critical_warning=1)
        self.czas_skanowania_s = 1.0
        wyslane: list[Any] = []
        poczta = Poczta(UstawieniaPoczty("poczta.example.pl", 587, "noreply@example.pl", self.katalog / "h"), wyslij_smtp=wyslane.append)
        zegar = FalszywyZegar(1_791_300_000.0)
        powiadomienia = PowiadomieniaAlarmow(self.katalog / "powiadomienia-alarmow.json", poczta, lambda: "wlasciciel@example.pl", zegar=zegar)

        def sprawdz(lista: list[dict[str, Any]]) -> None:
            zegar.przesun(zdrowie_dyskow.ODSWIEZANIE_ODCZYTU_DYSKOW_S)
            alarmy_dyskow = self.alarmy(dyski={"dostepne": True, "powod": None, "lista": lista})
            stan = {"serwery": {"danaco-nexus": {"osiagalny": True, "alarmy": alarmy_dyskow}}}
            powiadomienia.sprawdz(stan)
            zegar.przesun(MIN_CZAS_TRWANIA_S)
            powiadomienia.sprawdz(stan)

        sprawdz(self.cykle(1)[0])
        self.assertEqual(len(wyslane), 1)
        self.dyski_bez_odpowiedzi = set(nazwy[:2])
        sprawdz(self.cykle(1)[0])
        self.dyski_bez_odpowiedzi = set()
        sprawdz(self.cykle(1)[0])
        self.assertEqual(len(wyslane), 1)

    def test_stan_bez_sekcji_zdrowia_dyskow_nie_psuje_alarmow(self) -> None:
        stan = stan_zdrowy()
        self.assertEqual(alarmy.zbierz(self.kontekst(wykonawca=lambda argv, czas_s: (0, "")), stan), [])
