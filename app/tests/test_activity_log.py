# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Historia czynności (`activity_log`) na danych próbnych z `tests/data/activity-log/`: klasyfikacja wpisów dziennika akcji, filtry, sortowanie,
stronicowanie, łączenie dwóch serwerów, dopisywanie danych drukarki i gita oraz warstwa HTTP."""

import dataclasses
import json
import re
import types
import unittest
from pathlib import Path
from typing import Any

from danaco_diagnostic import activity_log as al
from danaco_diagnostic.authentication import BladAkcji

from .base import PrzypadekZKatalogiem
from .activity_log_helpers import DANE, FalszyweOdczyty, zloz_serwery
from .test_server import PodstawaSerwera


def wpisy_z_pliku(nazwa: str, serwer: str = "danaco-nexus") -> list[dict[str, Any]]:
    wynik = []
    for wiersz in (DANE / "danaco-nexus" / nazwa).read_text(encoding="utf-8").splitlines():
        try:
            wpis = al.znormalizuj(json.loads(wiersz), serwer, wiersz)
        except json.JSONDecodeError:
            continue
        if wpis is not None:
            wynik.append(wpis)
    return wynik


class TestNormalizacji(unittest.TestCase):
    def setUp(self) -> None:
        self.wpisy = {w["time"]: w for w in wpisy_z_pliku("akcje-2026-10.jsonl")}

    def test_format_wpisu_ma_wszystkie_pola(self) -> None:
        for wpis in self.wpisy.values():
            with self.subTest(wpis=wpis["time"] + " " + wpis["action"]):
                self.assertEqual(sorted(wpis), sorted(("id", "time", "server", "actor", "source", "action", "target", "result", "details", "undo_ref")))
                self.assertIn(wpis["source"], al.ZRODLA)
                self.assertIn(wpis["result"], al.WYNIKI)
                self.assertRegex(wpis["id"], r"^danaco-nexus:[0-9a-f]{16}$")

    def test_pomija_to_co_nie_jest_czynnoscia(self) -> None:
        czasy = set(self.wpisy)
        self.assertNotIn("2026-10-21T08:05:00Z", czasy)  # przygotowanie
        self.assertNotIn("2026-10-21T08:05:20Z", czasy)  # hasło poprawne
        self.assertNotIn("2026-10-21T09:45:00Z", czasy)  # początek operacji
        self.assertEqual(len(self.wpisy), 26)

    def test_logowania(self) -> None:
        nieudane, haslo, udane, wylogowanie = (self.wpisy["2026-10-21T" + c + "Z"] for c in ("08:00:01", "08:00:30", "08:01:10", "09:50:00"))
        self.assertEqual((nieudane["source"], nieudane["action"], nieudane["result"], nieudane["actor"]), ("login", "logowanie", "denied", "anonymous"))
        self.assertEqual((haslo["result"], haslo["actor"]), ("ok", "owner"))
        self.assertEqual((udane["result"], udane["actor"], udane["details"]["adres"]), ("ok", "owner", "10.77.0.10"))
        self.assertEqual((wylogowanie["action"], wylogowanie["source"]), ("wylogowanie", "login"))

    def test_naprawa_i_odmowa_hasla(self) -> None:
        naprawa = self.wpisy["2026-10-21T08:05:25Z"]
        self.assertEqual((naprawa["source"], naprawa["action"], naprawa["server"], naprawa["target"], naprawa["result"]),
                         ("repair", "restart-uslugi", "danaco-server", "danaco-zapis-kontrola.service", "ok"))
        odmowa = self.wpisy["2026-10-21T08:06:00Z"]
        self.assertEqual((odmowa["source"], odmowa["result"], odmowa["details"]["wynik"], odmowa["details"]["zdarzenie"]), ("repair", "denied", "odmowa:zle-haslo", "haslo"))

    def test_pliki_edytor_i_danaco_config(self) -> None:
        plik = self.wpisy["2026-10-21T08:10:00Z"]
        self.assertEqual((plik["source"], plik["action"], plik["target"], plik["undo_ref"]), ("file", "pliki-zapisz", "/etc/hosts", None))
        config = self.wpisy["2026-10-21T08:12:00Z"]
        self.assertEqual((config["source"], config["action"]), ("config", "pliki-zapisz"))
        self.assertEqual(config["undo_ref"], {"type": "config-revert", "server": "danaco-nexus", "ref": "abc1234def5678"})
        panel = self.wpisy["2026-10-21T09:00:00Z"]
        self.assertEqual((panel["source"], panel["target"], panel["undo_ref"]), ("config", "danaco-official/danaco-official", {"type": "config-history", "server": "danaco-nexus", "ref": None}))
        blad = self.wpisy["2026-10-21T09:30:00Z"]
        self.assertEqual((blad["source"], blad["result"], blad["undo_ref"], blad["details"]["komunikat"]), ("file", "failed", None, "Plik zmienił się od otwarcia."))

    def test_kosz_usuniecia_i_przywrocenia(self) -> None:
        usuniecie = self.wpisy["2026-10-21T08:15:00Z"]
        self.assertEqual((usuniecie["source"], usuniecie["action"], usuniecie["undo_ref"]), ("trash", "pliki-usun", {"type": "trash-restore", "server": "danaco-nexus", "ref": "/srv/dane/stary.txt"}))
        na_stale = self.wpisy["2026-10-21T08:15:30Z"]
        self.assertEqual((na_stale["source"], na_stale["undo_ref"]), ("file", None))
        przywrocenie = self.wpisy["2026-10-21T08:20:00Z"]
        self.assertEqual((przywrocenie["source"], przywrocenie["action"], przywrocenie["target"], przywrocenie["undo_ref"]), ("trash", "kosz-przywroc", "2 elementy kosza", None))
        czesciowo = self.wpisy["2026-10-21T09:15:00Z"]
        self.assertEqual((czesciowo["result"], czesciowo["target"]), ("partial", "3 elementy kosza, nieudane: 1"))

    def test_drukarka_wydania_i_serwery(self) -> None:
        self.assertEqual(self.wpisy["2026-10-21T08:25:00Z"]["source"], "printer")
        konfiguracja = self.wpisy["2026-10-21T08:30:00Z"]
        self.assertEqual((konfiguracja["source"], konfiguracja["target"], konfiguracja["undo_ref"]["type"]), ("printer", "/hp/device/Settings", "printer-config"))
        wydanie = self.wpisy["2026-10-21T08:50:00Z"]
        self.assertEqual((wydanie["source"], wydanie["undo_ref"]["type"]), ("release", "release-rollback"))

    def test_polecenia_podpisane(self) -> None:
        odmowa = self.wpisy["2026-10-21T08:40:00Z"]
        self.assertEqual((odmowa["source"], odmowa["action"], odmowa["result"], odmowa["actor"], odmowa["server"]),
                         ("signed-command", "polecenie-podpisane", "denied", "anonymous", "danaco-nexus"))
        wykonanie = self.wpisy["2026-10-21T08:41:00Z"]
        self.assertEqual((wykonanie["source"], wykonanie["action"], wykonanie["actor"], wykonanie["result"]), ("signed-command", "restart-uslugi", "server:danaco-server", "ok"))
        self.assertEqual(wykonanie["details"]["zlecenie"], "zlecenie:danaco-server")

    def test_osoby_asystent_agent_i_system(self) -> None:
        self.assertEqual(self.wpisy["2026-10-21T09:05:00Z"]["actor"], "assistant")
        self.assertEqual(self.wpisy["2026-10-21T09:35:00Z"]["actor"], "agent")
        odrzucone = self.wpisy["2026-10-21T09:40:00Z"]
        self.assertEqual((odrzucone["action"], odrzucone["result"], odrzucone["actor"], odrzucone["target"], odrzucone["source"]), ("odrzucone-zadanie", "denied", "anonymous", "pliki", "other"))
        self.assertEqual(al.znormalizuj({"czas": "2026-10-21T10:00:00Z", "akcja": "restart-uslugi", "zrodlo": "harmonogram", "wynik": "ok", "zdarzenie": "wykonanie"}, "danaco-nexus")["actor"], "system")

    def test_wpis_bez_serwera_dotyczy_serwera_odczytu_i_poczta_ma_swoj_rodzaj(self) -> None:
        poczta = self.wpisy["2026-10-21T09:10:00Z"]
        self.assertEqual((poczta["source"], poczta["server"], poczta["target"]), ("mail", "danaco-nexus", "biuro@danaco-group.pl"))
        push = self.wpisy["2026-10-21T09:31:00Z"]
        self.assertEqual((push["action"], push["source"], push["result"]), ("powiadomienia-push", "other", "ok"))

    def test_odwracalne_czynnosci_w_obszarze(self) -> None:
        konto = self.wpisy["2026-10-21T09:20:00Z"]
        self.assertEqual((konto["target"], konto["undo_ref"]), ("konto gosc", {"type": "inverse-action", "server": "danaco-nexus", "ref": "konta"}))

    def test_sekrety_w_celu_sa_zaslonieta(self) -> None:
        zadanie = self.wpisy["2026-10-21T09:55:00Z"]
        self.assertEqual(zadanie["details"]["cel"], {"jednostka": "danaco-kopia.timer", "haslo": "***"})
        self.assertNotIn("tajne-haslo", json.dumps(zadanie))

    def test_ogromny_cel_jest_obciety_a_dziwne_wartosci_nie_psuja_wpisu(self) -> None:
        wpis = al.znormalizuj({"czas": "2026-10-21T10:00:00Z", "akcja": "pliki-wyslij", "cel": {"nazwy": ["x" * 300] * 100}, "wynik": None, "zdarzenie": "wykonanie"}, "danaco-nexus")
        self.assertEqual((wpis["details"]["cel"], wpis["result"]), ({"obcieto": True}, "failed"))
        for zly in (None, [], "tekst", {"czas": 5}, {"czas": "2026-10-21T10:00:00Z"}, {"czas": "2026-10-21T10:00:00Z", "zdarzenie": "przygotuj", "akcja": "a-b"}):
            with self.subTest(zly=zly):
                self.assertIsNone(al.znormalizuj(zly, "danaco-nexus"))

    def test_etapy_kolejki_napraw_sa_czynnosciami_naprawy_z_pozycja_kolejki(self) -> None:
        for zdarzenie in al.ZDARZENIA_KOLEJKI:
            with self.subTest(zdarzenie=zdarzenie):
                wpis = al.znormalizuj({"czas": "2026-10-21T10:00:00Z", "zdarzenie": zdarzenie, "akcja": "restart-uslugi", "serwer": "danaco-server", "cel": {"jednostka": "a.service"},
                                       "zrodlo": "10.77.0.10", "wynik": "ok", "kolejka": "k-17"}, "danaco-nexus")
                self.assertEqual((wpis["source"], wpis["action"], wpis["server"], wpis["target"], wpis["result"]), ("repair", zdarzenie, "danaco-server", "a.service", "ok"))
                self.assertEqual((wpis["details"]["akcja_naprawy"], wpis["details"]["kolejka"]), ("restart-uslugi", "k-17"))
                self.assertIn(zdarzenie, al.AKCJE_ZDARZEN)

    def test_blad_wykonania_z_kodem_to_blad_a_nie_odmowa(self) -> None:
        wpis = al.znormalizuj({"czas": "2026-10-21T10:00:00Z", "zdarzenie": "wykonanie", "akcja": "restart-uslugi", "wynik": "blad:blad-wykonania", "zrodlo": "10.77.0.10"}, "danaco-nexus")
        self.assertEqual((wpis["result"], wpis["details"]["wynik"]), ("failed", "blad:blad-wykonania"))

    def test_rodzaj_wyniku(self) -> None:
        przypadki = {"ok": "ok", "haslo-ok": "ok", "kod-wyslany": "ok", "czesciowo": "partial", "odmowa:zle-haslo": "denied", "blad:wpis-zniknal": "failed",
                     "zablokowano": "failed", "": "failed", None: "failed", "cos-nowego": "failed"}
        for surowy, oczekiwany in przypadki.items():
            with self.subTest(surowy=surowy):
                self.assertEqual(al.rodzaj_wyniku(surowy), oczekiwany)

    def test_opis_celu(self) -> None:
        przypadki = [
            ({"jednostka": "a.service"}, "a.service"), ({"kontener": "nexus-minio-1"}, "kontener nexus-minio-1"), ({"pid": 7}, "PID 7"), ({"konto": "x", "grupa": "sudo"}, "konto x, grupa sudo"),
            ({"katalog": "/srv", "nazwa": "a.txt"}, "/srv/a.txt"), ({"sciezka": "/a", "do": "/b"}, "/a → /b"), ({"strefa": "linux", "gniazdo": 2}, "maszyna linux, gniazdo 2"),
            ({"wpisy": 5}, "5 wpisów kosza"), ({"adres": "1.2.3.4", "wiezienie": "sshd"}, "1.2.3.4 (więzienie sshd)"), ({"port": 443}, "port 443"), ({}, ""), (None, ""), ("x", ""),
            ({"polecenie": "x" * 300}, "x" * 119 + "…"),
        ]
        for cel, oczekiwany in przypadki:
            with self.subTest(cel=cel):
                self.assertEqual(al.opis_celu(cel), oczekiwany)


class PodstawaOdczytu(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.nexus, self.server = zloz_serwery(self.katalog)
        self.odczyty = FalszyweOdczyty({"danaco-server": self.server})

    def zbierz(self, **parametry: Any) -> dict[str, Any]:
        return al.zbierz(self.nexus, self.odczyty, parametry)


class TestOdczytuDziennika(PodstawaOdczytu):
    def test_wczytanie_dziennikow_miesiecznych_od_najnowszego_i_pominiecie_uszkodzonych(self) -> None:
        wpisy, niepelny = al.wczytaj_dziennik(self.nexus.katalog_logow, "danaco-nexus")
        self.assertFalse(niepelny)
        self.assertEqual(len(wpisy), 28)
        self.assertEqual(wpisy[0]["time"], "2026-10-21T09:55:00Z")
        self.assertEqual(wpisy[-1]["time"], "2026-09-12T10:00:00Z")

    def test_zakres_dat_ogranicza_pliki_i_wpisy_w_strefie_wyswietlania(self) -> None:
        od, do = al.granice_unix("2026-10-01", "2026-10-01")
        self.assertEqual(do - od, 86400)
        wpisy, _ = al.wczytaj_dziennik(self.nexus.katalog_logow, "danaco-nexus", *al.granice_unix("2026-09-30", "2026-09-30"))
        # 23:30 UTC 30 września to 01:30 1 października czasu polskiego: dzień 30.09 czasu polskiego jest pusty.
        self.assertEqual(wpisy, [])
        wpisy, _ = al.wczytaj_dziennik(self.nexus.katalog_logow, "danaco-nexus", *al.granice_unix("2026-10-01", "2026-10-01"))
        self.assertEqual([w["action"] for w in wpisy], ["zwolnij-pamiec-podreczna"])

    def test_limit_wierszy_oznacza_odczyt_niepelny(self) -> None:
        wpisy, niepelny = al.wczytaj_dziennik(self.nexus.katalog_logow, "danaco-nexus", maks=5)
        self.assertTrue(niepelny)
        self.assertLessEqual(len(wpisy), 5)

    def test_brak_katalogu_daje_pusta_historie(self) -> None:
        self.assertEqual(al.wczytaj_dziennik(self.katalog / "nie-ma", "danaco-nexus"), ([], False))

    def test_pliki_o_obcych_nazwach_sa_pomijane(self) -> None:
        (self.nexus.katalog_logow / "akcje-2026-13.jsonl").write_text('{"czas":"2026-10-21T10:00:00Z","akcja":"a-b","zdarzenie":"wykonanie","wynik":"ok"}\n', encoding="utf-8")
        (self.nexus.katalog_logow / "akcje-notatki.jsonl").write_text("x\n", encoding="utf-8")
        wpisy, _ = al.wczytaj_dziennik(self.nexus.katalog_logow, "danaco-nexus")
        self.assertEqual(len(wpisy), 28)


class TestParametrow(unittest.TestCase):
    def test_domyslne(self) -> None:
        p = al.normalizuj_parametry({})
        self.assertEqual((p["sortuj"], p["kierunek"], p["strona"], p["na_stronie"], p["eksport"], p["q_akcje"]), ("time", "desc", 1, 50, False, []))

    def test_eksport_daje_duza_strone(self) -> None:
        self.assertEqual(al.normalizuj_parametry({"eksport": "1"})["na_stronie"], al.MAKS_EKSPORTU)

    def test_niepoprawne_wartosci(self) -> None:
        zle = [{"serwer": "../etc"}, {"rodzaj": "nic"}, {"wynik": "dobry"}, {"osoba": "a b"}, {"od": "2026-13-01"}, {"od": "wczoraj"}, {"od": "2026-10-05", "do": "2026-10-01"},
               {"sortuj": "kolor"}, {"kierunek": "bok"}, {"strona": "0"}, {"strona": "abc"}, {"strona": "²"}, {"na_stronie": "500"}, {"na_stronie": "0"}, {"q": "x" * 101},
               {"q_akcje": "A B"}, {"q_akcje": ",".join(f"a-{i}" for i in range(61))}, {"strona": "100", "na_stronie": "100"}, "nie-slownik"]
        for parametry in zle:
            with self.subTest(parametry=parametry), self.assertRaises(BladAkcji) as kontekst:
                al.normalizuj_parametry(parametry)
            self.assertEqual(kontekst.exception.kod, "dane-niepoprawne")

    def test_normalizacja_jest_idempotentna(self) -> None:
        p = al.normalizuj_parametry({"serwer": "danaco-server", "q": " restart ", "q_akcje": "restart-uslugi,restart-serwera", "od": "2026-10-01", "strona": "2", "na_stronie": "10"})
        self.assertEqual(al.normalizuj_parametry(p), p)
        self.assertEqual((p["q"], p["q_akcje"]), ("restart", ["restart-serwera", "restart-uslugi"]))


class TestFiltrowIStronicowania(PodstawaOdczytu):
    def test_filtry_serwera_rodzaju_wyniku_i_osoby(self) -> None:
        wynik = self.zbierz(serwer="danaco-server")
        self.assertEqual({w["server"] for w in wynik["wpisy"]}, {"danaco-server"})
        self.assertEqual({w["source"] for w in self.zbierz(rodzaj="printer")["wpisy"]}, {"printer"})
        self.assertEqual(self.zbierz(rodzaj="printer")["razem"], 2)
        self.assertTrue(all(w["result"] == "denied" for w in self.zbierz(wynik="denied")["wpisy"]))
        self.assertTrue(all(w["actor"] == "assistant" for w in self.zbierz(osoba="assistant")["wpisy"]))
        self.assertEqual({w["actor"] for w in self.zbierz(osoba="server:danaco-server")["wpisy"]}, {"server:danaco-server"})

    def test_filtry_laczone(self) -> None:
        wynik = self.zbierz(rodzaj="signed-command", wynik="denied")
        self.assertEqual([(w["action"], w["server"]) for w in wynik["wpisy"]], [("polecenie-podpisane", "danaco-nexus")])

    def test_zakres_dat_obejmuje_oba_serwery(self) -> None:
        wynik = self.zbierz(od="2026-10-21", do="2026-10-21", na_stronie="200")
        self.assertEqual(wynik["razem"], 26 + 4)
        self.assertEqual(self.zbierz(od="2026-10-22")["razem"], 0)
        self.assertEqual(self.zbierz(do="2026-09-30")["razem"], 1)

    def test_szukanie_w_polach_i_po_nazwach_czynnosci_ze_strony(self) -> None:
        self.assertEqual({w["action"] for w in self.zbierz(q="restart uslugi")["wpisy"]}, {"restart-uslugi"})
        self.assertEqual({w["target"] for w in self.zbierz(q="/ETC/HOSTS")["wpisy"]}, {"/etc/hosts"})
        self.assertEqual(self.zbierz(q="biuro@")["razem"], 1)
        self.assertEqual(self.zbierz(q="Plik zmienił się")["razem"], 1)
        # Strona zna czytelne nazwy („Zapis pliku”), więc przesyła identyfikatory czynności pasujące do wpisanego tekstu.
        self.assertEqual({w["action"] for w in self.zbierz(q="Zapis pliku", q_akcje="pliki-zapisz")["wpisy"]}, {"pliki-zapisz"})
        self.assertEqual(self.zbierz(q="zupełnie-nic")["razem"], 0)

    def test_sortowanie_i_stabilnosc(self) -> None:
        najnowsze = self.zbierz(na_stronie="200")["wpisy"]
        czasy = [w["time"] for w in najnowsze]
        self.assertEqual(czasy, sorted(czasy, reverse=True))
        rosnaco = [w["time"] for w in self.zbierz(kierunek="asc", na_stronie="200")["wpisy"]]
        self.assertEqual(rosnaco, sorted(rosnaco))
        po_serwerze = self.zbierz(sortuj="server", kierunek="asc", na_stronie="200")["wpisy"]
        self.assertEqual([w["server"] for w in po_serwerze], sorted(w["server"] for w in po_serwerze))
        pierwsze_nexus = [w["time"] for w in po_serwerze if w["server"] == "danaco-nexus"]
        self.assertEqual(pierwsze_nexus, sorted(pierwsze_nexus, reverse=True))
        po_wyniku = self.zbierz(sortuj="result", kierunek="asc", na_stronie="200")["wpisy"]
        self.assertEqual([w["result"] for w in po_wyniku], sorted((w["result"] for w in po_wyniku), key=al.WYNIKI.index))
        self.assertEqual([w["result"] for w in self.zbierz(sortuj="result", kierunek="desc", na_stronie="200")["wpisy"]][0], "denied")
        po_rodzaju = [w["source"] for w in self.zbierz(sortuj="source", kierunek="asc", na_stronie="200")["wpisy"]]
        self.assertEqual(po_rodzaju, sorted(po_rodzaju, key=al.ZRODLA.index))
        po_osobie = [w["actor"] for w in self.zbierz(sortuj="actor", kierunek="asc", na_stronie="200")["wpisy"]]
        self.assertEqual([po_osobie[0], po_osobie[-1]], ["agent", "owner"])
        self.assertLess(po_osobie.index("anonymous"), po_osobie.index("server:danaco-server"))

    def test_stronicowanie_laczy_serwery_bez_dubli_i_luk(self) -> None:
        wszystkie = self.zbierz(na_stronie="200")["wpisy"]
        zebrane: list[str] = []
        for strona in range(1, 9):
            wynik = self.zbierz(strona=str(strona), na_stronie="4")
            self.assertEqual((wynik["strona"], wynik["na_stronie"], wynik["razem"], wynik["stron"]), (strona, 4, len(wszystkie), -(-len(wszystkie) // 4)))
            zebrane += [w["id"] for w in wynik["wpisy"]]
        self.assertEqual(zebrane, [w["id"] for w in wszystkie])
        self.assertEqual(len(set(zebrane)), len(zebrane))
        self.assertEqual(self.zbierz(strona="40", na_stronie="4")["wpisy"], [])

    def test_identyfikatory_wpisow_obu_serwerow_sa_rozne(self) -> None:
        identyfikatory = [w["id"] for w in self.zbierz(na_stronie="200")["wpisy"]]
        self.assertEqual(len(set(identyfikatory)), len(identyfikatory))
        self.assertTrue(any(i.startswith("danaco-server:") for i in identyfikatory))

    def test_liczniki_pomijaja_wlasny_filtr_wymiaru(self) -> None:
        wynik = self.zbierz(rodzaj="printer")
        self.assertEqual(wynik["liczniki"]["source"].get("printer"), 2)
        self.assertGreater(wynik["liczniki"]["source"].get("repair", 0), 0)
        self.assertEqual(sum(wynik["liczniki"]["result"].values()), 2)
        self.assertEqual(wynik["razem"], 2)

    def test_zakres_i_wyszukiwanie_zawezaja_liczniki(self) -> None:
        wynik = self.zbierz(q="restart uslugi")
        self.assertEqual(wynik["razem"], 4)
        self.assertEqual(sum(wynik["liczniki"]["server"].values()), 4)
        self.assertEqual(wynik["liczniki"]["actor"], {"owner": 2, "server:danaco-server": 1, "server:danaco-nexus": 1})

    def test_zbyt_gleboka_strona_jest_odrzucona(self) -> None:
        with self.assertRaises(BladAkcji):
            self.zbierz(strona="51", na_stronie="100")


class TestDwochSerwerow(PodstawaOdczytu):
    def test_drugi_serwer_dostaje_te_same_filtry_i_jedna_duza_strone(self) -> None:
        self.zbierz(serwer="danaco-server", rodzaj="repair", strona="3", na_stronie="20", sortuj="action", kierunek="asc", q="restart", od="2026-10-01")
        (serwer, nazwa, parametry), = self.odczyty.wywolania
        self.assertEqual((serwer, nazwa), ("danaco-server", "activity-log"))
        self.assertEqual({k: parametry[k] for k in ("serwer", "rodzaj", "sortuj", "kierunek", "q", "od", "strona", "na_stronie")},
                         {"serwer": "danaco-server", "rodzaj": "repair", "sortuj": "action", "kierunek": "asc", "q": "restart", "od": "2026-10-01", "strona": 1, "na_stronie": 60})
        self.assertNotIn("eksport", parametry)

    def test_wpisy_obu_serwerow_w_jednej_historii(self) -> None:
        wynik = self.zbierz(na_stronie="200")
        self.assertEqual(wynik["serwery"], ["danaco-nexus", "danaco-server"])
        self.assertEqual(wynik["serwery_bez_danych"], [])
        zrodla = {w["details"]["odczytano_z"] for w in wynik["wpisy"]}
        self.assertEqual(zrodla, {"danaco-nexus", "danaco-server"})
        wykonanie_zdalne = [w for w in wynik["wpisy"] if w["details"].get("zlecenie") == "zlecenie:danaco-nexus"]
        self.assertEqual([(w["actor"], w["source"], w["server"]) for w in wykonanie_zdalne], [("server:danaco-nexus", "signed-command", "danaco-server")])

    def test_serwer_bez_odpowiedzi_nie_zatrzymuje_strony(self) -> None:
        self.odczyty.awaria["danaco-server"] = BladAkcji("serwer-niedostepny", "Serwer danaco-server nie odpowiedział na czas.")
        wynik = self.zbierz(na_stronie="200")
        self.assertEqual(wynik["serwery"], ["danaco-nexus"])
        self.assertEqual(wynik["serwery_bez_danych"], [{"serwer": "danaco-server", "powod": "Serwer danaco-server nie odpowiedział na czas."}])
        self.assertEqual({w["details"]["odczytano_z"] for w in wynik["wpisy"]}, {"danaco-nexus"})

    def test_niepoprawna_odpowiedz_drugiego_serwera_jest_pomijana(self) -> None:
        class Zepsute:
            def odczytaj(self, serwer: str, nazwa: str, parametry: dict[str, Any]) -> dict[str, Any]:
                return {"wpisy": [{"id": "x"}, "nie-wpis"], "liczniki": {}, "razem": 1}

        wynik = al.zbierz(self.nexus, Zepsute(), {"na_stronie": "200"})
        self.assertEqual({w["details"]["odczytano_z"] for w in wynik["wpisy"]}, {"danaco-nexus"})
        self.assertEqual((wynik["razem"], wynik["serwery_bez_danych"][0]["serwer"]), (28, "danaco-server"))
        stary = al.zbierz(self.nexus, types.SimpleNamespace(odczytaj=lambda *_: {"ok": True}), {})
        self.assertEqual(stary["serwery_bez_danych"][0]["serwer"], "danaco-server")

    def test_serwer_wylaczony_albo_bez_ssh_nie_jest_pytany(self) -> None:
        bez = dataclasses.replace(self.nexus, sasiedzi=tuple(dataclasses.replace(s, wylaczony=True) for s in self.nexus.sasiedzi))
        al.zbierz(bez, self.odczyty, {})
        self.assertEqual(self.odczyty.wywolania, [])

    def test_odczyt_zarzadzania_jest_zarejestrowany(self) -> None:
        from danaco_diagnostic import management_reads
        self.assertIs(management_reads.ODCZYTY["activity-log"], al.odczytaj)
        wynik = management_reads.odczytaj(self.kontekst(self.nexus), "activity-log", {"na_stronie": 3})
        self.assertEqual((wynik["serwer"], len(wynik["wpisy"]), wynik["razem"]), ("danaco-nexus", 3, 28))


class TestWzbogacania(PodstawaOdczytu):
    def wpis(self, wyniki: dict[str, Any], akcja: str) -> dict[str, Any]:
        return next(w for w in wyniki["wpisy"] if w["action"] == akcja)

    def test_zmiana_konfiguracji_drukarki_dostaje_identyfikator_do_cofniecia(self) -> None:
        wpis = self.wpis(self.zbierz(rodzaj="printer", na_stronie="10"), "printer.config.apply")
        self.assertEqual(wpis["undo_ref"], {"type": "printer-config", "server": "danaco-nexus", "ref": "20261021T083000-a1b2c3"})
        self.assertEqual(wpis["details"]["strona_drukarki"], "/hp/device/Settings")

    def test_wydruk_dostaje_szczegoly_z_audytu(self) -> None:
        wpis = self.wpis(self.zbierz(rodzaj="printer", na_stronie="10"), "printer.print")
        self.assertEqual(wpis["details"]["wydruk"], {"file_name": "umowa.pdf", "preset": "dwustronnie", "copies": 2, "job_id": 17, "state": "completed", "result": "submitted"})

    def test_zapis_konfiguracji_dostaje_zatwierdzenie_z_gita(self) -> None:
        zmiany = [{"commit": "1111111", "czas": "2026-10-21T08:59:59+00:00", "z_panelu": True, "mozna_cofnac": True},
                  {"commit": "2222222", "czas": "2026-10-21T07:00:00+00:00", "z_panelu": True, "mozna_cofnac": True},
                  {"commit": "3333333", "czas": "2026-10-21T08:59:59+00:00", "z_panelu": False, "mozna_cofnac": True}]
        wpisy = al.wczytaj_dziennik(self.nexus.katalog_logow, "danaco-nexus")[0]
        wpis = next(w for w in wpisy if w["action"] == "zapisz-konfiguracje-miejsca")
        al.wzbogac([wpis], self.nexus, lambda: zmiany)
        self.assertEqual(wpis["undo_ref"], {"type": "config-history", "server": "danaco-nexus", "ref": "1111111"})
        self.assertEqual(wpis["details"]["zatwierdzenie"], {"commit": "1111111", "mozna_cofnac": True})

    def test_brak_zmian_w_gicie_zostawia_odnosnik_do_historii(self) -> None:
        wpisy = al.wczytaj_dziennik(self.nexus.katalog_logow, "danaco-nexus")[0]
        wpis = next(w for w in wpisy if w["action"] == "zapisz-konfiguracje-miejsca")
        al.wzbogac([wpis], self.nexus, lambda: [])
        self.assertEqual(wpis["undo_ref"], {"type": "config-history", "server": "danaco-nexus", "ref": None})

    def test_awaria_gita_nie_psuje_historii(self) -> None:
        def zepsute() -> list[dict[str, Any]]:
            raise BladAkcji("git-blad", "Repozytorium jest uszkodzone.")
        wpisy = al.wczytaj_dziennik(self.nexus.katalog_logow, "danaco-nexus")[0]
        wpis = next(w for w in wpisy if w["action"] == "zapisz-konfiguracje-miejsca")
        al.wzbogac([wpis], self.nexus, zepsute)
        self.assertEqual(wpis["undo_ref"]["ref"], None)

    def test_serwer_bez_drukarki_nie_wzbogaca(self) -> None:
        bez = dataclasses.replace(self.nexus, printer=None)
        wpisy = al.zbierz(bez, FalszyweOdczyty({"danaco-server": self.server}), {"rodzaj": "printer"})["wpisy"]
        self.assertTrue(all(w["undo_ref"] is None or w["undo_ref"]["ref"] is None for w in wpisy))


class TestKompletnosciZrodel(unittest.TestCase):
    def nazwy_akcji_strony(self) -> set[str]:
        tekst = (Path(__file__).resolve().parents[1] / "template" / "components" / "repair-history" / "repair-history.js").read_text(encoding="utf-8")
        poczatek = tekst.index("const NAZWY_AKCJI = {")
        return set(re.findall(r'"([a-z0-9]+(?:[.-][a-z0-9]+)+)":', tekst[poczatek:tekst.index("\n};", poczatek)]))

    def test_tabele_rodzajow_i_cofania_wskazuja_istniejace_akcje(self) -> None:
        """Literówka w tabeli rodzajów albo odwrotnych czynności zostawiłaby akcję w rodzaju „naprawy” albo bez odnośnika cofnięcia."""
        akcje = self.nazwy_akcji_strony()
        self.assertGreater(len(akcje), 100)
        self.assertEqual(sorted((set(al.AKCJE_ZRODEL) | set(al.OBSZARY_ODWROTNYCH)) - akcje), [])

    def test_rodzaje_wynikaja_z_przedrostkow_akcji(self) -> None:
        for akcja in sorted(self.nazwy_akcji_strony()):
            zrodlo = al._zrodlo_czynnosci(akcja, "wykonanie", {}, None)
            with self.subTest(akcja=akcja):
                self.assertIn(zrodlo, al.ZRODLA)
                if akcja.startswith("printer."):
                    self.assertEqual(zrodlo, "printer")
                if akcja.startswith("kosz-"):
                    self.assertEqual(zrodlo, "trash")
                if akcja.startswith("poczta-"):
                    self.assertEqual(zrodlo, "mail")
                if akcja.startswith("release-"):
                    self.assertEqual(zrodlo, "release")

    def test_model_strony_zna_rodzaje_wyniki_i_nazwy_zdarzen_z_uslugi(self) -> None:
        """Strona nazywa to, co zwraca usługa: rodzaje (`source`), wyniki (`result`) i czynności powstające ze zdarzeń."""
        tekst = (Path(__file__).resolve().parents[1] / "template" / "components" / "activity-log" / "activity-log-model.js").read_text(encoding="utf-8")

        def blok(nazwa: str, koniec: str) -> str:
            poczatek = tekst.index(f"export const {nazwa} = ")
            return tekst[poczatek:tekst.index(koniec, poczatek)]
        self.assertEqual(re.findall(r'\["([a-z-]+)", "', blok("CZYNNOSCI_RODZAJE", "];")), list(al.ZRODLA))
        self.assertEqual(re.findall(r'\["([a-z]+)", "', blok("CZYNNOSCI_WYNIKI", "];")), list(al.WYNIKI))
        self.assertEqual(re.findall(r'"([a-z]+)"', tekst[tekst.index("export const CZYNNOSCI_SORTOWANIA"):tekst.index("\n", tekst.index("export const CZYNNOSCI_SORTOWANIA"))]), list(al.SORTOWANIA))
        nazwy = set(re.findall(r'"?([a-z-]+)"?: "', blok("CZYNNOSCI_AKCJE_ZDARZEN", "};")))
        self.assertEqual(sorted(nazwy), sorted(al.AKCJE_ZDARZEN))

    def test_zrodla_danych_sa_opisane(self) -> None:
        self.assertEqual([i for i, _ in al.ZRODLA_DANYCH], ["akcje", "drukarka-konfiguracja", "drukarka-wydruki", "danaco-config"])


class TestWarstwyHttp(PodstawaSerwera):
    def setUp(self) -> None:
        super().setUp()
        self.nexus, self.server = zloz_serwery(self.katalog / "historia")
        self.usluga.ustawienia = self.nexus
        self.usluga.odczyty = FalszyweOdczyty({"danaco-server": self.server})

    def naglowki(self) -> dict[str, str]:
        return {"Origin": "null", "Authorization": "Bearer " + self.zaloguj()}

    def test_wymaga_sesji(self) -> None:
        status, _, dane = self.json("GET", "/api/activity-log", naglowki={"Origin": "null"})
        self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))

    def test_historia_obu_serwerow(self) -> None:
        status, _, dane = self.json("GET", "/api/activity-log?na_stronie=5&sortuj=time&kierunek=desc", naglowki=self.naglowki())
        self.assertEqual(status, 200)
        self.assertEqual((dane["ok"], len(dane["wpisy"]), dane["razem"] > 5, dane["serwery"]), (True, 5, True, ["danaco-nexus", "danaco-server"]))
        self.assertEqual(dane["wpisy"][0]["time"], "2026-10-21T09:55:00Z")

    def test_filtry_w_adresie(self) -> None:
        status, _, dane = self.json("GET", "/api/activity-log?serwer=danaco-server&rodzaj=file&wynik=ok", naglowki=self.naglowki())
        self.assertEqual(status, 200)
        self.assertEqual([(w["server"], w["source"], w["action"]) for w in dane["wpisy"]], [("danaco-server", "file", "pliki-zapisz")])

    def test_niepoprawne_filtry_to_400(self) -> None:
        naglowki = self.naglowki()
        for zapytanie in ("serwer=..%2Fetc", "rodzaj=zly", "wynik=zly", "od=wczoraj", "strona=0", "na_stronie=999", "sortuj=kolor", "q_akcje=A%20B"):
            with self.subTest(zapytanie=zapytanie):
                status, _, dane = self.json("GET", "/api/activity-log?" + zapytanie, naglowki=naglowki)
                self.assertEqual((status, dane["kod"]), (400, "dane-niepoprawne"))

    def test_eksport_daje_wiele_wpisow(self) -> None:
        status, _, dane = self.json("GET", "/api/activity-log?eksport=1", naglowki=self.naglowki())
        self.assertEqual((status, len(dane["wpisy"]), dane["razem"]), (200, 32, 32))

    def test_trasa_jest_dostepna_dla_konta_dowodow(self) -> None:
        from danaco_diagnostic import server as serwer
        self.assertTrue(serwer.trasa_dla_dowodow("GET", "/api/activity-log"))
        self.assertFalse(serwer.trasa_dla_dowodow("POST", "/api/activity-log"))


if __name__ == "__main__":
    unittest.main()
