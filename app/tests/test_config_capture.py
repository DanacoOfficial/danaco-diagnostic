# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Dziennik uruchomień Claude i przechwytywanie: rozbiór zdarzeń konektora jądra, odczyt procesu z /proc, tryby pracy, deduplikacja, retencja."""

import errno
import json
import os
import stat
import struct
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest import mock

from danaco_diagnostic import config_capture as cp
from danaco_diagnostic.config_launches import RejestrUruchomien

from .base import FalszywyProc, FalszywyZegar, PrzypadekZKatalogiem, czekaj_az, ustawienia_probne

DOBA = 86400.0


def datagram(zdarzenia: list[tuple[int, int, int]], numer_watku: int | None = None) -> bytes:
    """Datagram konektora jądra: lista (co, pid, kod). Dla `exec` dane to dwa numery, dla `exit` numery, kod i sygnał;
    `numer_watku` podmienia numer wątku w zdarzeniu `exit` (numer procesu zostaje `pid`)."""
    wynik = b""
    for co, pid, kod in zdarzenia:
        if co == cp.PROC_EVENT_EXEC:
            dane = struct.pack("=ii", pid, pid)
        else:
            dane = struct.pack("=iiII", numer_watku if numer_watku is not None else pid, pid, kod, 17)
        zdarzenie = struct.pack("=IIQ", co, 0, 123456789) + dane
        cn = struct.pack("=IIIIHH", cp.CN_IDX_PROC, cp.CN_VAL_PROC, 7, 0, len(zdarzenie), 0) + zdarzenie
        dlugosc = cp.NAGLOWEK_NL.size + len(cn)
        wynik += cp.NAGLOWEK_NL.pack(dlugosc, cp.NLMSG_DONE, 0, 7, 0) + cn
        wynik += b"\0" * (-dlugosc % 4)
    return wynik


class TestRozbioruZdarzen(PrzypadekZKatalogiem):
    def test_rozbior_exec_i_exit(self) -> None:
        wynik = cp.rozbierz_datagram(datagram([(cp.PROC_EVENT_EXEC, 100, 0), (cp.PROC_EVENT_EXIT, 100, 256)]))
        self.assertEqual(wynik, [("exec", 100, None, None), ("exit", 100, 1, 17)])

    def test_inne_zdarzenia_i_uszkodzone_datagramy_sa_pomijane(self) -> None:
        self.assertEqual(cp.rozbierz_datagram(datagram([(0x1, 5, 0)])), [])
        self.assertEqual(cp.rozbierz_datagram(b""), [])
        self.assertEqual(cp.rozbierz_datagram(b"\x01\x02\x03"), [])
        pelny = datagram([(cp.PROC_EVENT_EXEC, 100, 0)])
        self.assertEqual(cp.rozbierz_datagram(pelny[:-3]), [])
        self.assertEqual(cp.rozbierz_datagram(struct.pack("=IHHII", 8, 99, 0, 0, 0)), [])

    def test_koniec_watku_nie_jest_koncem_procesu(self) -> None:
        self.assertEqual(cp.rozbierz_datagram(datagram([(cp.PROC_EVENT_EXIT, 100, 0)], numer_watku=117)), [])
        self.assertEqual(cp.rozbierz_datagram(datagram([(cp.PROC_EVENT_EXIT, 100, 0)], numer_watku=100)), [("exit", 100, 0, 17)])

    def test_sygnal_zamiast_kodu_wyjscia(self) -> None:
        wynik = cp.rozbierz_datagram(datagram([(cp.PROC_EVENT_EXIT, 7, 9)]))
        self.assertEqual(wynik[0][2:], (None, 17))

    def test_komunikat_subskrypcji_ma_poprawny_naglowek(self) -> None:
        tresc = cp.komunikat_subskrypcji(4242)
        dlugosc, typ, _, _, port = cp.NAGLOWEK_NL.unpack_from(tresc)
        self.assertEqual((dlugosc, typ, port), (len(tresc), cp.NLMSG_DONE, 4242))
        indeks, wartosc, _, _, dlugosc_danych, _ = cp.NAGLOWEK_CN.unpack_from(tresc, cp.NAGLOWEK_NL.size)
        self.assertEqual((indeks, wartosc, dlugosc_danych), (cp.CN_IDX_PROC, cp.CN_VAL_PROC, 4))
        self.assertEqual(struct.unpack_from("=I", tresc, cp.NAGLOWEK_NL.size + cp.NAGLOWEK_CN.size)[0], cp.PROC_CN_MCAST_LISTEN)


class TestRejestruUruchomien(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.zegar = FalszywyZegar(1_800_000_000.0)
        self.dane = self.katalog / "dane"
        self.dni = 30

    def rejestr(self) -> RejestrUruchomien:
        return RejestrUruchomien(lambda: self.dane, lambda: self.dni, zegar=self.zegar)

    @staticmethod
    def rekord(klucz: str, start: float = 1_799_999_000.0, **pola: object) -> dict:
        return {"klucz": klucz, "pid": 10, "start": start, "kategoria": "miejsce", **pola}

    def test_zapis_scalenie_z_koncem_i_prawa(self) -> None:
        r = self.rejestr()
        self.assertTrue(r.dodaj(self.rekord("a:1:1"), "zdarzenie"))
        r.zakoncz("a:1:1", 0, None)
        wynik = r.rekordy()
        self.assertEqual([x["klucz"] for x in wynik], ["a:1:1"])
        self.assertEqual((wynik[0]["kod"], wynik[0]["zrodlo"]), (0, "zdarzenie"))
        plik = next((self.dane / "launches").glob("*.jsonl"))
        self.assertEqual(stat.S_IMODE(plik.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE((self.dane / "launches").stat().st_mode), 0o700)

    def test_ten_sam_klucz_nie_liczy_sie_dwa_razy_takze_po_restarcie(self) -> None:
        r = self.rejestr()
        self.assertTrue(r.dodaj(self.rekord("a:1:1"), "zdarzenie"))
        self.assertFalse(r.dodaj(self.rekord("a:1:1"), "skan"))
        nowy = self.rejestr()
        self.assertTrue(nowy.znany("a:1:1"))
        self.assertFalse(nowy.dodaj(self.rekord("a:1:1"), "skan"))
        self.assertEqual(len(nowy.rekordy()), 1)

    def test_koniec_z_innej_doby_jest_scalony(self) -> None:
        r = self.rejestr()
        r.dodaj(self.rekord("a:1:1"), "zdarzenie")
        self.zegar.przesun(DOBA)
        r.zakoncz("a:1:1", 3, None)
        self.assertEqual(r.rekordy()[0]["kod"], 3)

    def test_retencja_usuwa_stare_dzienniki(self) -> None:
        r = self.rejestr()
        r.dodaj(self.rekord("stary:1:1"), "zdarzenie")
        self.zegar.przesun(40 * DOBA)
        r.dodaj(self.rekord("nowy:2:2"), "zdarzenie")
        self.assertEqual(r.sprzatnij(), 1)
        self.assertEqual([x["klucz"] for x in r.rekordy()], ["nowy:2:2"])

    def test_zbyt_duzy_wiersz_jest_odrzucony_bez_bledu(self) -> None:
        r = self.rejestr()
        self.assertFalse(r.dodaj(self.rekord("a:1:1", polecenie="x" * 20000), "zdarzenie"))
        self.assertEqual(r.rekordy(), [])

    def test_uszkodzone_wiersze_sa_pomijane(self) -> None:
        r = self.rejestr()
        r.dodaj(self.rekord("a:1:1"), "zdarzenie")
        plik = next((self.dane / "launches").glob("*.jsonl"))
        with plik.open("a", encoding="utf-8") as f:
            f.write("{niepoprawny json\n")
            f.write(json.dumps({"t": "start"}) + "\n")
        self.assertEqual(len(self.rejestr().rekordy()), 1)

    def test_limit_rozmiaru_pliku_doby_przezywa_restart_i_nie_dotyczy_konca(self) -> None:
        r = self.rejestr()
        self.assertTrue(r.dodaj(self.rekord("k:0:1"), "zdarzenie"))
        rozmiar = next((self.dane / "launches").glob("*.jsonl")).stat().st_size
        with mock.patch("danaco_diagnostic.config_launches.MAKS_ROZMIAR_DOBY_B", 3 * rozmiar + 10):
            wyniki = [r.dodaj(self.rekord(f"k:{i}:1"), "zdarzenie") for i in range(1, 5)]
            self.assertEqual(wyniki, [True, True, False, False])
            self.assertEqual(r.odrzucone_przez_limit, 2)
            nowy = self.rejestr()
            self.assertFalse(nowy.dodaj(self.rekord("k:9:1"), "zdarzenie"), "limit liczy się z pliku, więc obowiązuje po ponownym uruchomieniu usługi")
            nowy.zakoncz("k:0:1", 0, None)
        self.assertEqual(self.rejestr().rekordy()[0]["kod"], 0, "wiersz końca ma zapas ponad limitem startów")

    def test_uruchomienia_pomocnicze_nie_wypieraja_wlasciwych(self) -> None:
        r = self.rejestr()
        r.dodaj(self.rekord("wlasciwe:1:1", kategoria="miejsce"), "zdarzenie")
        for numer in range(5):
            r.dodaj(self.rekord(f"pod:{numer}:1", kategoria="podagent"), "zdarzenie")
        wynik = r.rekordy(maks=1)
        self.assertEqual(sorted(x["klucz"] for x in wynik if x["kategoria"] == "miejsce"), ["wlasciwe:1:1"])
        self.assertEqual(sum(1 for x in wynik if x["kategoria"] == "podagent"), 5)
        self.assertEqual(wynik[-1]["miejsce"], {"id": None, "z_plikow": None, "ze_zmiennej": None, "sprzeczne": False}, "pomocnicze w zwartej postaci")

    def test_odczyt_bierze_najnowsze_uruchomienia_i_zglasza_ograniczenie(self) -> None:
        r = self.rejestr()
        for numer in range(5):
            self.zegar.przesun(3600)
            r.dodaj(self.rekord(f"k:{numer}:1", start=self.zegar() - 10), "zdarzenie")
        wszystkie = r.rekordy()
        self.assertEqual(([x["klucz"] for x in wszystkie], r.odczyt_ograniczony), ([f"k:{n}:1" for n in range(5)], False))
        ostatnie = r.rekordy(maks=2)
        self.assertEqual(([x["klucz"] for x in ostatnie], r.odczyt_ograniczony), (["k:3:1", "k:4:1"], True))

    def test_ograniczenie_obejmuje_tez_starsze_pliki_dobowe(self) -> None:
        r = self.rejestr()
        for doba in range(3):
            self.zegar.przesun(DOBA)
            r.dodaj(self.rekord(f"d:{doba}:1", start=self.zegar() - 10), "zdarzenie")
        self.assertEqual([x["klucz"] for x in r.rekordy(maks=2)], ["d:1:1", "d:2:1"])
        self.assertTrue(r.odczyt_ograniczony)

    def test_kolejny_odczyt_czyta_tylko_dopisane_wiersze(self) -> None:
        """Raport co minutę nie może parsować dzienników od początku: czytany jest tylko przyrost pliku doby."""
        r = self.rejestr()
        for numer in range(30):
            r.dodaj(self.rekord(f"p:{numer}:1"), "zdarzenie")
        self.assertEqual(len(r.rekordy()), 30)
        with mock.patch.object(RejestrUruchomien, "_wiersz", wraps=RejestrUruchomien._wiersz) as wiersz:
            self.assertEqual(len(r.rekordy()), 30)
            self.assertEqual(wiersz.call_count, 0, "bez zmian w pliku nic nie jest parsowane")
            r.dodaj(self.rekord("p:30:1"), "zdarzenie")
            r.zakoncz("p:30:1", 0, None)
            wynik = r.rekordy()
            self.assertEqual(wiersz.call_count, 2, "parsowane są tylko dwa nowe wiersze (start i koniec)")
        self.assertEqual((len(wynik), wynik[-1]["klucz"], wynik[-1]["kod"]), (31, "p:30:1", 0))

    def test_powtarzajace_sie_obiekty_rekordow_sa_wspolne(self) -> None:
        """Tysiące uruchomień jednej sesji mają to samo środowisko i te same flagi: w pamięci jest jeden egzemplarz, nie po jednym na rekord."""
        r = self.rejestr()
        zmienne = {f"CLAUDE_CODE_ZMIENNA_{n}": "x" * 40 for n in range(50)}
        for numer in range(20):
            r.dodaj(self.rekord(f"w:{numer}:1", zmienne=dict(zmienne), flagi={"mcp_config": [], "strict_mcp": False}, binarka={"rodzaj": "code-cli"}), "skan")
        r.dodaj(self.rekord("w:inny:1", zmienne={**zmienne, "CLAUDE_CODE_ZMIENNA_0": "inna"}), "skan")
        wynik = self.rejestr().rekordy()
        self.assertEqual(len(wynik), 21)
        self.assertEqual(len({id(x["zmienne"]) for x in wynik}), 2)
        self.assertEqual(len({id(x["flagi"]) for x in wynik if "flagi" in x}), 1)
        self.assertEqual(wynik[0]["zmienne"], zmienne)

    def test_niepelny_wiersz_na_koncu_czeka_na_dokonczenie_zapisu(self) -> None:
        r = self.rejestr()
        r.dodaj(self.rekord("a:1:1"), "zdarzenie")
        plik = next((self.dane / "launches").glob("*.jsonl"))
        koniec = json.dumps({"t": "koniec", "klucz": "a:1:1", "koniec": self.zegar(), "kod": 4, "sygnal": None}) + "\n"
        with plik.open("a", encoding="utf-8") as f:
            f.write(koniec[:25])
        self.assertIsNone(r.rekordy()[0].get("kod"))
        with plik.open("a", encoding="utf-8") as f:
            f.write(koniec[25:])
        self.assertEqual(r.rekordy()[0]["kod"], 4)

    def test_plik_zastapiony_mniejszym_jest_czytany_od_nowa(self) -> None:
        r = self.rejestr()
        for numer in range(5):
            r.dodaj(self.rekord(f"p:{numer}:1"), "zdarzenie")
        self.assertEqual(len(r.rekordy()), 5)
        plik = next((self.dane / "launches").glob("*.jsonl"))
        plik.write_text(json.dumps({"t": "start", **self.rekord("nowy:1:1", wykryto=self.zegar())}) + "\n", encoding="utf-8")
        self.assertEqual([x["klucz"] for x in r.rekordy()], ["nowy:1:1"])

    def test_narzedzia_wbudowane_w_binarke_nie_sa_uruchomieniami_claude(self) -> None:
        """`rg`, `ugrep` i `bfs` to sam plik Claude uruchomiony pod inną nazwą: ich wpisy (70% dziennika) nie wchodzą do odczytu."""
        r = self.rejestr()
        r.dodaj(self.rekord("n:1:1", polecenie="ugrep -G --ignore-files --hidden doctor"), "skan")
        r.dodaj(self.rekord("n:2:1", polecenie="/usr/bin/rg --files"), "zdarzenie")
        r.dodaj(self.rekord("n:3:1", polecenie="/danaco-nexus/danaco-services/code-cli/wersje/2.1.296/claude --print"), "zdarzenie")
        r.zakoncz("n:1:1", 0, None)
        r.zakoncz("n:3:1", 0, None)
        wynik = self.rejestr().rekordy()
        self.assertEqual([x["klucz"] for x in wynik], ["n:3:1"])
        self.assertEqual(wynik[0]["kod"], 0)

    def test_wczytanie_kluczy_po_restarcie_nie_parsuje_wierszy_i_nie_trzyma_pliku_w_pamieci(self) -> None:
        import tracemalloc

        r = self.rejestr()
        for numer in range(4000):
            r.dodaj(self.rekord(f"m:{numer}:1", polecenie="x" * 3000), "zdarzenie")
        nowy = self.rejestr()
        with mock.patch("danaco_diagnostic.config_launches.json.loads", side_effect=AssertionError("wiersz sparsowany")):
            tracemalloc.start()
            try:
                self.assertTrue(nowy.znany("m:3999:1"))
                szczyt = tracemalloc.get_traced_memory()[1]
            finally:
                tracemalloc.stop()
        self.assertLess(szczyt, 4 * 1024 * 1024, f"plik ok. 12 MB wczytany do pamięci: szczyt {szczyt} B")


class ProcPrzechwytywania(FalszywyProc):
    """Drzewo /proc z dodatkami potrzebnymi przechwytywaniu: dowiązanie `exe`, `boot_id` i plik polityki w katalogu głównym procesu."""

    def __init__(self, katalog: Path) -> None:
        super().__init__(katalog)
        (self.korzen / "sys" / "kernel" / "random").mkdir(parents=True)
        (self.korzen / "sys" / "kernel" / "random" / "boot_id").write_text("boot-probny\n", encoding="utf-8")

    def dodaj_claude(self, pid: int, exe: str, argv: list[str], **pola: Any) -> None:
        katalog = self.dodaj(pid, comm="claude", argv=argv, **pola)
        os.symlink(exe, katalog / "exe")

    def polityka(self, pid: int, tresc: str) -> None:
        sciezka = self.korzen / str(pid) / "root" / "etc" / "claude-code"
        sciezka.mkdir(parents=True)
        (sciezka / "managed-settings.json").write_text(tresc, encoding="utf-8")


MAGAZYN_TESTU = "/magazyn-probny"


class PodstawaPrzechwytywania(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.proc = ProcPrzechwytywania(self.katalog)
        self.u = ustawienia_probne(self.katalog, danaco_config={"magazyn": MAGAZYN_TESTU, "korzen": str(self.katalog / "danaco-config"), "przechwytywanie": True})
        self.zegar = FalszywyZegar(1_800_000_000.0)
        self.rejestr = RejestrUruchomien(lambda: self.u.katalog_danych_config, lambda: 30, zegar=self.zegar)
        self.przechwytywanie = cp.Przechwytywanie(lambda: self.u, self.rejestr, proc=self.proc.korzen, zegar=self.zegar, co_ile_skanu_s=0.05)
        self.exe = f"{MAGAZYN_TESTU}/wersje/2.1.296/claude"
        self.argv = [f"{MAGAZYN_TESTU}/bin/danaco-official-engine-production", "-p", "--model", "claude-opus-5-5", "--setting-sources", "", "--effort", "medium"]


class TestOdczytuProcesu(PodstawaPrzechwytywania):
    def test_odczyt_procesu_claude(self) -> None:
        self.proc.dodaj_claude(200, self.exe, self.argv, uid=0, srodowisko={"DANACO_PROFILE": "a/b", "CLAUDE_CODE_OAUTH_TOKEN": "tajne", "HOME": "/root"}, cwd="/srv/x",
                               cgroup="/system.slice/e.service")
        self.proc.polityka(200, '{"a": 1}')
        rekord = self.przechwytywanie.odczytaj(200)
        assert rekord is not None
        self.assertEqual((rekord["binarka"]["rodzaj"], rekord["binarka"]["wersja"], rekord["model"], rekord["wysilek"]), ("code-cli", "2.1.296", "claude-opus-5-5", "medium"))
        self.assertEqual(rekord["flagi"]["setting_sources"], "")
        self.assertEqual((rekord["uwierzytelnienie"], rekord["jednostka"], rekord["katalog_roboczy"]), ("token-oauth", "e.service", "/srv/x"))
        self.assertEqual(rekord["miejsce"]["id"], "a/b")
        self.assertIsNotNone(rekord["managed_settings_digest"])
        self.assertNotIn("tajne", json.dumps(rekord))
        self.assertTrue(rekord["klucz"].startswith("boot-probny:200:"))

    def test_inny_proces_i_znikniety_proces_daja_none(self) -> None:
        self.proc.dodaj(300, comm="python3", argv=["python3", "x.py"])
        os.symlink("/usr/bin/python3", self.proc.korzen / "300" / "exe")
        self.assertIsNone(self.przechwytywanie.odczytaj(300))
        self.assertIsNone(self.przechwytywanie.odczytaj(99999))

    def test_proces_ktory_zniknal_w_trakcie_odczytu_jest_liczony(self) -> None:
        self.proc.dodaj_claude(201, self.exe, self.argv)
        (self.proc.korzen / "201" / "stat").unlink()
        self.assertIsNone(self.przechwytywanie.odczytaj(201))
        self.assertEqual(self.przechwytywanie.statystyki()["bez_odczytu"], 1)

    def test_przodek_claude_oznacza_podagenta(self) -> None:
        self.proc.dodaj_claude(210, self.exe, self.argv)
        self.proc.dodaj_claude(211, self.exe, self.argv, ppid=210)
        rekord = self.przechwytywanie.odczytaj(211)
        assert rekord is not None
        self.assertEqual(rekord["kategoria"], "podagent")

    def test_skan_rejestruje_raz_i_nie_dubluje_zdarzenia(self) -> None:
        self.proc.dodaj_claude(220, self.exe, self.argv)
        self.proc.dodaj_claude(221, self.exe, self.argv)
        self.assertEqual(self.przechwytywanie.skanuj(), 2)
        self.assertEqual(self.przechwytywanie.skanuj(), 0)
        self.przechwytywanie._obsluz_datagram(datagram([(cp.PROC_EVENT_EXEC, 220, 0)]))
        self.assertEqual(len(self.rejestr.rekordy()), 2)

    def test_skan_podaje_dzialajace_uruchomienia_takze_znane_z_zdarzenia(self) -> None:
        self.proc.dodaj_claude(240, self.exe, self.argv)
        self.proc.dodaj_claude(241, self.exe, self.argv)
        self.przechwytywanie.skanuj()
        zywe = self.przechwytywanie.statystyki()["zywe"]
        self.assertEqual(len(zywe), 2)
        self.proc.usun(241)
        self.przechwytywanie.skanuj()
        self.assertEqual(len(self.przechwytywanie.statystyki()["zywe"]), 1)

    def test_zdarzenie_bez_dostepnego_procesu_jest_liczone_jako_nieodczytane(self) -> None:
        self.przechwytywanie._obsluz_datagram(datagram([(cp.PROC_EVENT_EXEC, 99999, 0)]))
        statystyki = self.przechwytywanie.statystyki()
        self.assertEqual((statystyki["zdarzenia_exec"], statystyki["nieodczytane_zdarzenia"]), (1, 1))
        self.przechwytywanie.skanuj()
        self.assertEqual(self.przechwytywanie.statystyki()["nieodczytane_zdarzenia"], 1)

    def test_zdarzenie_exec_i_exit_zapisuja_uruchomienie_i_jego_koniec(self) -> None:
        self.proc.dodaj_claude(230, self.exe, self.argv)
        self.przechwytywanie._obsluz_datagram(datagram([(cp.PROC_EVENT_EXEC, 230, 0)]))
        self.przechwytywanie._obsluz_datagram(datagram([(cp.PROC_EVENT_EXIT, 230, 0)]))
        rekordy = self.rejestr.rekordy()
        self.assertEqual(len(rekordy), 1)
        self.assertEqual((rekordy[0]["zrodlo"], rekordy[0]["kod"]), ("zdarzenie", 0))
        statystyki = self.przechwytywanie.statystyki()
        self.assertEqual((statystyki["zdarzenia_exec"], statystyki["rozpoznane"]), (1, 1))


class TestKoncaPoRestarcieUslugi(PodstawaPrzechwytywania):
    def test_koniec_procesu_znanego_z_dziennika_sprzed_restartu_jest_zapisany(self) -> None:
        self.proc.dodaj_claude(250, self.exe, self.argv)
        self.assertEqual(self.przechwytywanie.skanuj(), 1)
        po_restarcie = cp.Przechwytywanie(lambda: self.u, RejestrUruchomien(lambda: self.u.katalog_danych_config, lambda: 30, zegar=self.zegar), proc=self.proc.korzen, zegar=self.zegar)
        self.assertEqual(po_restarcie.skanuj(), 0)
        po_restarcie._obsluz_datagram(datagram([(cp.PROC_EVENT_EXIT, 250, 512)]))
        rekordy = po_restarcie.rejestr.rekordy()
        self.assertEqual((len(rekordy), rekordy[0]["kod"]), (1, 2))

    def test_koniec_watku_procesu_nie_zamyka_uruchomienia(self) -> None:
        self.proc.dodaj_claude(251, self.exe, self.argv)
        self.przechwytywanie._obsluz_datagram(datagram([(cp.PROC_EVENT_EXEC, 251, 0)]))
        self.przechwytywanie._obsluz_datagram(datagram([(cp.PROC_EVENT_EXIT, 251, 0)], numer_watku=260))
        self.assertNotIn("kod", self.rejestr.rekordy()[0])
        self.przechwytywanie._obsluz_datagram(datagram([(cp.PROC_EVENT_EXIT, 251, 256)]))
        self.assertEqual(self.rejestr.rekordy()[0]["kod"], 1)


class GniazdoProbne:
    """Gniazdo konektora zastąpione kolejką datagramów; po wyczerpaniu zgłasza przekroczenie czasu jak prawdziwe gniazdo."""

    def __init__(self, datagramy: list[bytes | Exception]) -> None:
        self.datagramy = list(datagramy)
        self.zamkniete = False
        self.czas = None

    def settimeout(self, czas: float) -> None:
        self.czas = czas

    def recv(self, _: int) -> bytes:
        if self.datagramy:
            wartosc = self.datagramy.pop(0)
            if isinstance(wartosc, Exception):
                raise wartosc
            return wartosc
        threading.Event().wait(0.02)
        raise TimeoutError

    def close(self) -> None:
        self.zamkniete = True


class TestPetli(PodstawaPrzechwytywania):
    def uruchom_do(self, warunek: Callable[[], bool], gniazdo: GniazdoProbne | None = None, blad_gniazda: OSError | None = None) -> None:
        def fabryka() -> Any:
            if blad_gniazda is not None:
                raise blad_gniazda
            return gniazdo

        self.przechwytywanie._fabryka_gniazda = fabryka
        self.przechwytywanie.uruchom()
        self.addCleanup(self.przechwytywanie.zatrzymaj)
        if not czekaj_az(warunek):
            self.fail("przechwytywanie nie osiągnęło oczekiwanego stanu")

    def test_tryb_zdarzen_lapie_krotki_proces_i_zapisuje_statystyki(self) -> None:
        self.proc.dodaj_claude(400, self.exe, self.argv)
        gniazdo = GniazdoProbne([datagram([(cp.PROC_EVENT_EXEC, 400, 0)])])
        self.uruchom_do(lambda: len(self.rejestr.rekordy()) == 1, gniazdo)
        self.assertEqual(self.przechwytywanie.statystyki()["tryb"], "zdarzenia+skan")
        self.assertTrue(self.przechwytywanie.statystyki()["krotkie_procesy_pewne"])
        self.przechwytywanie.zatrzymaj()
        self.assertTrue(gniazdo.zamkniete)

    def test_utrata_zdarzenia_exec_odbiera_pewnosc_co_do_krotkich_procesow(self) -> None:
        """Proces, który zniknął przed odczytem, mógł być krótkim uruchomieniem Claude: wtedy tryb zdarzeń nie gwarantuje kompletności."""
        self.proc.dodaj_claude(405, self.exe, self.argv)
        gniazdo = GniazdoProbne([datagram([(cp.PROC_EVENT_EXEC, 999, 0)]), datagram([(cp.PROC_EVENT_EXEC, 405, 0)])])
        self.uruchom_do(lambda: len(self.rejestr.rekordy()) == 1, gniazdo)
        statystyki = self.przechwytywanie.statystyki()
        self.assertEqual((statystyki["tryb"], statystyki["nieodczytane_zdarzenia"]), ("zdarzenia+skan", 1))
        self.assertFalse(statystyki["krotkie_procesy_pewne"])

    def test_przepelnienie_bufora_odbiera_pewnosc_co_do_krotkich_procesow(self) -> None:
        self.proc.dodaj_claude(415, self.exe, self.argv)
        gniazdo = GniazdoProbne([OSError(errno.ENOBUFS, "Bufor pełny")])
        self.uruchom_do(lambda: len(self.rejestr.rekordy()) == 1, gniazdo)
        self.assertEqual(self.przechwytywanie.statystyki()["tryb"], "zdarzenia+skan")
        self.assertFalse(self.przechwytywanie.statystyki()["krotkie_procesy_pewne"])

    def test_przepelnienie_bufora_wymusza_skan(self) -> None:
        self.proc.dodaj_claude(410, self.exe, self.argv)
        gniazdo = GniazdoProbne([OSError(errno.ENOBUFS, "Bufor pełny")])
        self.uruchom_do(lambda: len(self.rejestr.rekordy()) == 1, gniazdo)
        self.assertEqual(self.przechwytywanie.statystyki()["przepelnienia_bufora"], 1)
        self.assertEqual(self.rejestr.rekordy()[0]["zrodlo"], "skan")

    def test_utrata_gniazda_w_trakcie_pracy_zostawia_przeglad_proc(self) -> None:
        self.proc.dodaj_claude(440, self.exe, self.argv)
        gniazdo = GniazdoProbne([OSError(errno.ENODEV, "Brak urządzenia")])
        self.uruchom_do(lambda: len(self.rejestr.rekordy()) == 1, gniazdo)
        statystyki = self.przechwytywanie.statystyki()
        self.assertEqual(statystyki["tryb"], "skan")
        self.assertIn("gniazdo zdarzeń procesów zamknięte", statystyki["powod"])
        self.assertTrue(gniazdo.zamkniete)

    def test_blad_w_jednym_zdarzeniu_nie_zatrzymuje_wychwytywania(self) -> None:
        self.proc.dodaj_claude(450, self.exe, self.argv)
        gniazdo = GniazdoProbne([datagram([(cp.PROC_EVENT_EXEC, 449, 0)]), datagram([(cp.PROC_EVENT_EXEC, 450, 0)])])
        oryginal = self.przechwytywanie.odczytaj

        def odczytaj(pid: int, ze_zdarzenia: bool = False) -> dict | None:
            if pid == 449:
                raise ValueError("uszkodzone dane procesu")
            return oryginal(pid, ze_zdarzenia)

        with mock.patch("danaco_diagnostic.config_capture.dziennik"), mock.patch.object(self.przechwytywanie, "odczytaj", odczytaj):
            self.uruchom_do(lambda: len(self.rejestr.rekordy()) == 1, gniazdo)
        self.assertEqual(self.przechwytywanie.statystyki()["tryb"], "zdarzenia+skan")

    def test_bez_gniazda_dziala_sam_skan_i_mowi_o_ograniczeniu(self) -> None:
        self.proc.dodaj_claude(420, self.exe, self.argv)
        self.uruchom_do(lambda: len(self.rejestr.rekordy()) == 1, blad_gniazda=PermissionError(errno.EPERM, "Operacja niedozwolona"))
        statystyki = self.przechwytywanie.statystyki()
        self.assertEqual(statystyki["tryb"], "skan")
        self.assertFalse(statystyki["krotkie_procesy_pewne"])
        self.assertIn("krótkie procesy mogą umknąć", statystyki["powod"])

    def test_wylaczone_przechwytywanie_nie_uruchamia_watku(self) -> None:
        self.u = ustawienia_probne(self.katalog, danaco_config={"przechwytywanie": False})
        self.przechwytywanie.uruchom()
        self.assertEqual(self.przechwytywanie.statystyki()["tryb"], "wylaczone")

    def test_statystyki_trafiaja_do_pliku(self) -> None:
        self.proc.dodaj_claude(430, self.exe, self.argv)
        self.uruchom_do(lambda: (self.u.katalog_danych_config / "capture.json").exists(), blad_gniazda=PermissionError(errno.EPERM, "x"))
        dane = json.loads((self.u.katalog_danych_config / "capture.json").read_text(encoding="utf-8"))
        self.assertEqual(dane["tryb"], "skan")
        self.assertIn("zapisano", dane)
