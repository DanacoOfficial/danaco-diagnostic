"""Wyciszenia alarmów na czas, historia minionych alarmów i pomijanie wyciszonych alarmów w powiadomieniach."""

import json
import os
import re
import stat
import time
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path
from typing import Any
from unittest import mock
from zoneinfo import ZoneInfo

from danaco_diagnostic import akcje, alarmy, historia_alarmow, odczyty_zarzadzania, stan, wyciszenia_alarmow
from danaco_diagnostic.akcje import Akcje
from danaco_diagnostic.domeny.alarmy import wyciszenia_akcje
from danaco_diagnostic.kontekst import iso, unix_z_iso
from danaco_diagnostic.poczta import Poczta
from danaco_diagnostic.powiadomienia_alarmow import PowiadomieniaAlarmow
from danaco_diagnostic.sasiedzi import StanSasiada
from danaco_diagnostic.skladanie_interfejsu import zloz_szablon
from danaco_diagnostic.ustawienia import Poczta as UstawieniaPoczty
from danaco_diagnostic.uwierzytelnianie import BladAkcji

from .podstawa import FalszywyZegar, PrzypadekZKatalogiem, ustawienia_probne
from .test_akcje import PodstawaAkcji
from .test_alarmy import GIB, stan_zdrowy

TERAZ = 1_791_300_000.0
ID_DYSKU = "dysk:/danaco-nexus:krytyczny"
ID_KOPII = "kopie:brak:krytyczny"
MALY_LIMIT_MINIONYCH = 30
WARSZAWA = ZoneInfo("Europe/Warsaw")


def stan_z_pelnym_dyskiem(uzycie: float = 96.0) -> dict[str, Any]:
    stan = stan_zdrowy()
    stan["dyski"] = [{"punkt": "/danaco-nexus", "uzycie_proc": uzycie, "inody_proc": 10.0, "wolne_b": 3 * GIB}]
    return stan


def unix_lokalnie(rok: int, miesiac: int, dzien: int, godzina: int, minuta: int = 0) -> float:
    return datetime(rok, miesiac, dzien, godzina, minuta, tzinfo=WARSZAWA).timestamp()


class PodstawaAlarmowDzialan(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.ustawienia = self.kontekst().ustawienia
        self.poprzednia: dict[str, Any] = {}

    def zbierz(self, stan: dict[str, Any], sekundy: float = TERAZ) -> list[dict[str, Any]]:
        k = self.kontekst(poprzednia=self.poprzednia, teraz=datetime.fromtimestamp(sekundy, tz=ZoneInfo("UTC")), wykonawca=lambda argv, czas_s: (0, ""))
        return alarmy.zbierz(k, stan)


class TestKoncaWyciszenia(PrzypadekZKatalogiem):
    def test_stale_czasy_w_godzinach(self) -> None:
        for na, godziny in (("1h", 1), ("4h", 4), ("24h", 24)):
            with self.subTest(na=na):
                self.assertEqual(wyciszenia_alarmow.koniec_wyciszenia(na, TERAZ), TERAZ + godziny * 3600)

    def test_do_rana_to_najblizsza_osma_w_polsce(self) -> None:
        wieczor = unix_lokalnie(2026, 10, 10, 22, 30)
        self.assertEqual(wyciszenia_alarmow.koniec_wyciszenia("rano", wieczor), unix_lokalnie(2026, 10, 11, 8))
        noc = unix_lokalnie(2026, 10, 11, 2, 15)
        self.assertEqual(wyciszenia_alarmow.koniec_wyciszenia("rano", noc), unix_lokalnie(2026, 10, 11, 8))

    def test_opis_czasu_wyciszenia_zgodny_z_faktycznym_koncem(self) -> None:
        opis = wyciszenia_alarmow.opis_czasu_wyciszenia
        wieczor = unix_lokalnie(2026, 10, 10, 22, 30)
        noc = unix_lokalnie(2026, 10, 11, 2, 15)
        tuz_przed_ranem = unix_lokalnie(2026, 10, 11, 7, 30)
        self.assertEqual(opis("rano", wieczor, wyciszenia_alarmow.koniec_wyciszenia("rano", wieczor)), "do jutra rana (godz. 8:00)")
        self.assertEqual(opis("rano", noc, wyciszenia_alarmow.koniec_wyciszenia("rano", noc)), "do dzisiejszego rana (godz. 8:00)")
        self.assertEqual(opis("rano", tuz_przed_ranem, wyciszenia_alarmow.koniec_wyciszenia("rano", tuz_przed_ranem)), "na 24 godziny")
        self.assertEqual(opis("4h", TERAZ, TERAZ + 4 * 3600), "4 godziny")

    def test_do_rana_pomija_ranek_odlegly_o_mniej_niz_godzine(self) -> None:
        po_osmej = unix_lokalnie(2026, 10, 11, 9)
        self.assertEqual(wyciszenia_alarmow.koniec_wyciszenia("rano", po_osmej), unix_lokalnie(2026, 10, 12, 8))
        za_kwadrans_osma = unix_lokalnie(2026, 10, 11, 7, 45)
        self.assertGreater(wyciszenia_alarmow.koniec_wyciszenia("rano", za_kwadrans_osma), unix_lokalnie(2026, 10, 11, 8))

    def test_zadne_wyciszenie_nie_trwa_dluzej_niz_dobe(self) -> None:
        for sekundy in range(0, 48 * 3600, 1800):
            teraz = unix_lokalnie(2026, 10, 10, 0) + sekundy
            for na in wyciszenia_alarmow.CZASY_WYCISZENIA:
                with self.subTest(sekundy=sekundy, na=na):
                    koniec = wyciszenia_alarmow.koniec_wyciszenia(na, teraz)
                    self.assertGreater(koniec, teraz)
                    self.assertLessEqual(koniec - teraz, 24 * 3600)

    def test_do_rana_w_dniu_zmiany_czasu_zostaje_osma_czasu_lokalnego(self) -> None:
        przed_zmiana = unix_lokalnie(2026, 10, 24, 20)
        koniec = wyciszenia_alarmow.koniec_wyciszenia("rano", przed_zmiana)
        self.assertEqual(datetime.fromtimestamp(koniec, WARSZAWA).strftime("%Y-%m-%d %H:%M"), "2026-10-25 08:00")


class TestWalidacjiCelu(PrzypadekZKatalogiem):
    def test_poprawne_cele(self) -> None:
        self.assertEqual(wyciszenia_akcje.waliduj_cel(wyciszenia_alarmow.WYCISZ, {"alarm": ID_DYSKU, "na": "4h"}), {"alarm": ID_DYSKU, "na": "4h"})
        self.assertEqual(wyciszenia_akcje.waliduj_cel(wyciszenia_alarmow.ZDEJMIJ, {"alarm": "strony:https:app.example.pl:ostrzezenie"}),
                         {"alarm": "strony:https:app.example.pl:ostrzezenie"})

    def test_odrzuca_zle_cele(self) -> None:
        zle = [
            (wyciszenia_alarmow.WYCISZ, {"alarm": ID_DYSKU}), (wyciszenia_alarmow.WYCISZ, {"alarm": ID_DYSKU, "na": "tydzien"}),
            (wyciszenia_alarmow.WYCISZ, {"alarm": ID_DYSKU, "na": "1h", "dodatkowe": 1}), (wyciszenia_alarmow.WYCISZ, {"alarm": "bez-poziomu", "na": "1h"}),
            (wyciszenia_alarmow.WYCISZ, {"alarm": "dysk:x:nieznany", "na": "1h"}), (wyciszenia_alarmow.WYCISZ, {"alarm": 5, "na": "1h"}),
            (wyciszenia_alarmow.WYCISZ, {"alarm": "dysk:a\nb:krytyczny", "na": "1h"}), (wyciszenia_alarmow.WYCISZ, "tekst"),
            (wyciszenia_alarmow.ZDEJMIJ, {}), (wyciszenia_alarmow.ZDEJMIJ, {"alarm": ID_DYSKU, "na": "1h"}), (wyciszenia_alarmow.ZDEJMIJ, None),
        ]
        for akcja, cel in zle:
            with self.subTest(akcja=akcja, cel=cel), self.assertRaises(BladAkcji) as kontekst:
                wyciszenia_akcje.waliduj_cel(akcja, cel)
            self.assertEqual(kontekst.exception.kod, "zle-zadanie")


class TestPlikuWyciszen(PodstawaAlarmowDzialan):
    def test_wyciszenie_trwa_do_konca_i_wygasa(self) -> None:
        wyciszenia_akcje.ustaw(self.ustawienia, ID_DYSKU, TERAZ, TERAZ + 3600)
        self.assertEqual(wyciszenia_alarmow.aktywne(self.ustawienia, TERAZ + 3599), {ID_DYSKU: {"od": iso(TERAZ), "do": iso(TERAZ + 3600)}})
        self.assertEqual(wyciszenia_alarmow.aktywne(self.ustawienia, TERAZ + 3600), {})

    def test_zapis_ma_prawa_wlasciciela_i_usuwa_wygasle_wpisy(self) -> None:
        wyciszenia_akcje.ustaw(self.ustawienia, ID_DYSKU, TERAZ, TERAZ + 60)
        wyciszenia_akcje.ustaw(self.ustawienia, ID_KOPII, TERAZ + 120, TERAZ + 7200)
        plik = self.ustawienia.katalog_danych / wyciszenia_alarmow.NAZWA_PLIKU
        self.assertEqual(stat.S_IMODE(plik.stat().st_mode), 0o600)
        self.assertEqual(set(json.loads(plik.read_text(encoding="utf-8"))["wyciszenia"]), {ID_KOPII})
        self.assertEqual([p.name for p in plik.parent.iterdir()], [wyciszenia_alarmow.NAZWA_PLIKU])

    def test_zdjecie_usuwa_tylko_wskazany_alarm(self) -> None:
        wyciszenia_akcje.ustaw(self.ustawienia, ID_DYSKU, TERAZ, TERAZ + 3600)
        wyciszenia_akcje.ustaw(self.ustawienia, ID_KOPII, TERAZ, TERAZ + 3600)
        wyciszenia_akcje.zdejmij(self.ustawienia, ID_DYSKU, TERAZ)
        self.assertEqual(set(wyciszenia_alarmow.aktywne(self.ustawienia, TERAZ)), {ID_KOPII})

    def test_uszkodzony_plik_i_zle_wpisy_sa_pomijane(self) -> None:
        plik = self.ustawienia.katalog_danych / wyciszenia_alarmow.NAZWA_PLIKU
        plik.parent.mkdir(parents=True)
        plik.write_text("{to nie jest json", encoding="utf-8")
        self.assertEqual(wyciszenia_alarmow.aktywne(self.ustawienia, TERAZ), {})
        plik.write_text(json.dumps({"wersja": 1, "wyciszenia": {
            ID_DYSKU: {"od": iso(TERAZ), "do": iso(TERAZ + 60)}, "zly-klucz": {"od": iso(TERAZ), "do": iso(TERAZ + 60)},
            ID_KOPII: {"od": "wczoraj", "do": iso(TERAZ + 60)}, "dysk:x:krytyczny": "tekst"}}), encoding="utf-8")
        self.assertEqual(set(wyciszenia_alarmow.aktywne(self.ustawienia, TERAZ)), {ID_DYSKU})
        plik.write_text(json.dumps({"wersja": 99, "wyciszenia": {ID_DYSKU: {"od": iso(TERAZ), "do": iso(TERAZ + 60)}}}), encoding="utf-8")
        self.assertEqual(wyciszenia_alarmow.aktywne(self.ustawienia, TERAZ), {})

    def test_zapis_odrzuca_wyciszenie_dluzsze_niz_doba_i_z_przeszlosci(self) -> None:
        for do in (TERAZ + 24 * 3600 + 1, TERAZ + 7 * 86400, TERAZ, TERAZ - 60):
            with self.subTest(do=do), self.assertRaises(BladAkcji) as kontekst:
                wyciszenia_akcje.ustaw(self.ustawienia, ID_DYSKU, TERAZ, do)
            self.assertEqual(kontekst.exception.kod, "zle-zadanie")
        self.assertEqual(wyciszenia_alarmow.aktywne(self.ustawienia, TERAZ), {})
        wyciszenia_akcje.ustaw(self.ustawienia, ID_DYSKU, TERAZ, TERAZ + 24 * 3600)
        self.assertEqual(set(wyciszenia_alarmow.aktywne(self.ustawienia, TERAZ)), {ID_DYSKU})

    def test_wpis_w_pliku_dluzszy_niz_doba_jest_ignorowany(self) -> None:
        plik = self.ustawienia.katalog_danych / wyciszenia_alarmow.NAZWA_PLIKU
        plik.parent.mkdir(parents=True)
        plik.write_text(json.dumps({"wersja": 1, "wyciszenia": {
            ID_DYSKU: {"od": iso(TERAZ), "do": iso(TERAZ + 30 * 86400)}, ID_KOPII: {"od": iso(TERAZ), "do": iso(TERAZ)}}}), encoding="utf-8")
        self.assertEqual(wyciszenia_alarmow.aktywne(self.ustawienia, TERAZ - 1), {})


class TestAlarmowZWyciszeniem(PodstawaAlarmowDzialan):
    def test_wyciszony_alarm_ma_czas_konca_a_pozostale_nie(self) -> None:
        stan = stan_z_pelnym_dyskiem()
        stan["dyski"].append({"punkt": "/boot", "uzycie_proc": 88.0, "inody_proc": None, "wolne_b": GIB})
        wyciszenia_akcje.ustaw(self.ustawienia, ID_DYSKU, TERAZ, TERAZ + 3600)
        wynik = {a["id"]: a for a in self.zbierz(stan)}
        self.assertEqual(wynik[ID_DYSKU]["wyciszony"], {"od": iso(TERAZ), "do": iso(TERAZ + 3600)})
        self.assertNotIn("wyciszony", wynik["dysk:/boot:ostrzezenie"])

    def test_po_czasie_alarm_znow_jest_zwykly(self) -> None:
        wyciszenia_akcje.ustaw(self.ustawienia, ID_DYSKU, TERAZ, TERAZ + 3600)
        self.assertIn("wyciszony", self.zbierz(stan_z_pelnym_dyskiem())[0])
        self.assertNotIn("wyciszony", self.zbierz(stan_z_pelnym_dyskiem(), TERAZ + 3601)[0])

    def test_zmiana_poziomu_to_nowy_alarm_bez_wyciszenia(self) -> None:
        wyciszenia_akcje.ustaw(self.ustawienia, "dysk:/danaco-nexus:ostrzezenie", TERAZ, TERAZ + 3600)
        alarm = self.zbierz(stan_z_pelnym_dyskiem(96.0))[0]
        self.assertEqual(alarm["id"], ID_DYSKU)
        self.assertNotIn("wyciszony", alarm)

    def test_uszkodzony_plik_wyciszen_nie_odbiera_alarmow(self) -> None:
        plik = self.ustawienia.katalog_danych / wyciszenia_alarmow.NAZWA_PLIKU
        plik.parent.mkdir(parents=True)
        plik.write_text("\x00\x01", encoding="utf-8")
        self.assertEqual([a["id"] for a in self.zbierz(stan_z_pelnym_dyskiem())], [ID_DYSKU])


class TestAkcjiWyciszania(PodstawaAkcji):
    def setUp(self) -> None:
        super().setUp()
        self.poprzednia = self.akcje.poprzednia

    def zbierz(self, stan: dict[str, Any]) -> None:
        k = self.kontekst(ustawienia=self.u, poprzednia=self.poprzednia, wykonawca=lambda argv, czas_s: (0, ""))
        alarmy.zbierz(k, stan)

    def zaloguj_akcje(self, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
        przygotowanie = self.przygotuj(akcja, cel)
        return self.wykonaj(przygotowanie["token"])

    def test_akcje_sa_na_liscie_i_maja_walidatory(self) -> None:
        for akcja in wyciszenia_akcje.AKCJE:
            self.assertIn(akcja, akcje.AKCJE)
            self.assertIn(akcja, akcje.WALIDATORY_CELU)

    def test_wyciszenie_przez_okno_potwierdzenia_zapisuje_czas_konca(self) -> None:
        self.zbierz(stan_z_pelnym_dyskiem())
        przygotowanie = self.przygotuj(wyciszenia_alarmow.WYCISZ, {"alarm": ID_DYSKU, "na": "4h"})
        self.assertEqual(przygotowanie["ryzyko"], "srednie")
        self.assertEqual(przygotowanie["odwracalne"], "tak")
        self.assertIn("Wyciszyć alarm 4 godziny", przygotowanie["opis"])
        szczegoly = {s["etykieta"]: s["wartosc"] for s in przygotowanie["szczegoly"]}
        self.assertIn("Dysk /danaco-nexus jest zapełniony w 96%", szczegoly["Alarm"])
        self.assertEqual(szczegoly["Poziom"], "krytyczny")
        self.assertIn("Wyciszenie do", szczegoly)
        wynik = self.wykonaj(przygotowanie["token"])
        self.assertIn("Alarm wyciszony do ", wynik["komunikat"])
        aktywne = wyciszenia_alarmow.aktywne(self.u, time.time())
        self.assertEqual(set(aktywne), {ID_DYSKU})
        self.assertEqual(unix_z_iso(aktywne[ID_DYSKU]["do"]) - unix_z_iso(aktywne[ID_DYSKU]["od"]), 4 * 3600)

    def test_okno_wyciszenia_do_rana_opisuje_faktyczny_koniec_wyciszenia(self) -> None:
        self.zbierz(stan_z_pelnym_dyskiem())
        przygotowanie = self.przygotuj(wyciszenia_alarmow.WYCISZ, {"alarm": ID_DYSKU, "na": "rano"})
        szczegoly = {s["etykieta"]: s["wartosc"] for s in przygotowanie["szczegoly"]}
        koniec = datetime.strptime(szczegoly["Wyciszenie do"], "%Y-%m-%d o %H:%M").replace(tzinfo=WARSZAWA)
        if koniec.date() == datetime.now(WARSZAWA).date():
            oczekiwany = "do dzisiejszego rana"
        elif (koniec.hour, koniec.minute) == (wyciszenia_alarmow.GODZINA_RANA, 0):
            oczekiwany = "do jutra rana"
        else:
            oczekiwany = "na 24 godziny"
        self.assertIn(f"Wyciszyć alarm {oczekiwany}", przygotowanie["opis"])

    def test_pomoc_strony_podaje_to_samo_ryzyko_co_okno_wyciszenia(self) -> None:
        self.zbierz(stan_z_pelnym_dyskiem())
        ryzyko = self.przygotuj(wyciszenia_alarmow.WYCISZ, {"alarm": ID_DYSKU, "na": "1h"})["ryzyko"]
        szablon = zloz_szablon(Path(__file__).resolve().parents[1] / "szablon" / "index.html")
        pomoc = re.search(r'naprawa\("Wycisz alarm", "[^"]*", "([a-z]+)"', szablon)
        self.assertIsNotNone(pomoc)
        self.assertEqual(pomoc.group(1), ryzyko)

    def test_wyciszyc_mozna_tylko_alarm_krytyczny(self) -> None:
        self.zbierz(stan_z_pelnym_dyskiem(88.0))
        for poziom in ("ostrzezenie", "informacja"):
            with self.subTest(poziom=poziom):
                self.assertEqual(self.kod_bledu(self.przygotuj, wyciszenia_alarmow.WYCISZ, {"alarm": f"dysk:/danaco-nexus:{poziom}", "na": "1h"}), "cel-niedozwolony")

    def test_wyciszenie_trafia_do_dziennika_akcji_z_alarmem_i_czasem_konca(self) -> None:
        self.zbierz(stan_z_pelnym_dyskiem())
        self.zaloguj_akcje(wyciszenia_alarmow.WYCISZ, {"alarm": ID_DYSKU, "na": "24h"})
        self.zaloguj_akcje(wyciszenia_alarmow.ZDEJMIJ, {"alarm": ID_DYSKU})
        wpisy = [json.loads(w) for w in next((self.katalog / "logi").glob("akcje-*.jsonl")).read_text(encoding="utf-8").splitlines()]
        wykonania = [w for w in wpisy if w.get("zdarzenie") == "wykonanie"]
        self.assertEqual([(w["akcja"], w["cel"], w["zrodlo"], w["wynik"]) for w in wykonania], [
            (wyciszenia_alarmow.WYCISZ, {"alarm": ID_DYSKU, "na": "24h"}, "10.0.0.1", "ok"),
            (wyciszenia_alarmow.ZDEJMIJ, {"alarm": ID_DYSKU}, "10.0.0.1", "ok"),
        ])
        self.assertRegex(wykonania[0]["komunikat"], r"^Alarm wyciszony do \d{4}-\d{2}-\d{2} o \d{2}:\d{2}: Dysk /danaco-nexus jest zapełniony")
        self.assertEqual(wykonania[1]["komunikat"], "Wyciszenie zdjęte. Powiadomienia o tym alarmie wróciły.")

    def test_zdjecie_wyciszenia(self) -> None:
        self.zbierz(stan_z_pelnym_dyskiem())
        self.zaloguj_akcje(wyciszenia_alarmow.WYCISZ, {"alarm": ID_DYSKU, "na": "24h"})
        przygotowanie = self.przygotuj(wyciszenia_alarmow.ZDEJMIJ, {"alarm": ID_DYSKU})
        self.assertEqual(przygotowanie["ryzyko"], "niskie")
        self.assertIn("Wyciszony do", {s["etykieta"] for s in przygotowanie["szczegoly"]})
        self.assertIn("Wyciszenie zdjęte", self.wykonaj(przygotowanie["token"])["komunikat"])
        self.assertEqual(wyciszenia_alarmow.aktywne(self.u, time.time()), {})

    def test_zdjecie_niewyciszonego_alarmu_odmawia(self) -> None:
        self.zbierz(stan_z_pelnym_dyskiem())
        self.assertEqual(self.kod_bledu(self.przygotuj, wyciszenia_alarmow.ZDEJMIJ, {"alarm": ID_DYSKU}), "cel-zmienil-sie")

    def test_wyciszenie_alarmu_ktorego_nie_ma_odmawia(self) -> None:
        self.zbierz(stan_zdrowy())
        self.assertEqual(self.kod_bledu(self.przygotuj, wyciszenia_alarmow.WYCISZ, {"alarm": ID_DYSKU, "na": "1h"}), "cel-zmienil-sie")

    def test_alarm_znika_miedzy_oknem_a_potwierdzeniem(self) -> None:
        self.zbierz(stan_z_pelnym_dyskiem())
        przygotowanie = self.przygotuj(wyciszenia_alarmow.WYCISZ, {"alarm": ID_DYSKU, "na": "1h"})
        self.zbierz(stan_zdrowy())
        self.assertEqual(self.kod_bledu(self.wykonaj, przygotowanie["token"]), "cel-zmienil-sie")
        self.assertEqual(wyciszenia_alarmow.aktywne(self.u, time.time()), {})

    def test_zle_cele_nie_przechodza_walidacji(self) -> None:
        self.assertEqual(self.kod_bledu(self.przygotuj, wyciszenia_alarmow.WYCISZ, {"alarm": ID_DYSKU, "na": "rok"}), "zle-zadanie")
        self.assertEqual(self.kod_bledu(self.przygotuj, wyciszenia_alarmow.ZDEJMIJ, {"alarm": "x"}), "zle-zadanie")

    def test_wyciszenie_na_drugim_serwerze_idzie_poleceniem_podpisanym(self) -> None:
        self.sasiedzi.odpowiedzi.append({"ok": True, "opis": "Wyciszyć alarm?", "skutek": "", "ostrzezenia": [], "ryzyko": "niskie", "ryzyko_opis": "Niskie ryzyko — próba.",
                                         "odwracalne": "tak", "cofniecie": "Tak.", "szczegoly": []})
        przygotowanie = self.przygotuj(wyciszenia_alarmow.WYCISZ, {"alarm": "kopie:brak:krytyczny", "na": "rano"}, serwer="danaco-server")
        serwer, tresc, _ = self.sasiedzi.wyslane[0]
        self.assertEqual((serwer, tresc["akcja"], tresc["tryb"], tresc["cel"]), ("danaco-server", wyciszenia_alarmow.WYCISZ, "przygotuj", {"alarm": "kopie:brak:krytyczny", "na": "rano"}))
        self.assertTrue(przygotowanie["ok"])


class TestHistoriiAlarmow(PodstawaAlarmowDzialan):
    def odczyt(self, sekundy: float = TERAZ) -> dict[str, Any]:
        return historia_alarmow.odczytaj(self.kontekst(teraz=datetime.fromtimestamp(sekundy, tz=ZoneInfo("UTC"))), None)

    def test_alarm_trwa_potem_mija_po_karencji(self) -> None:
        self.zbierz(stan_z_pelnym_dyskiem(), TERAZ)
        odczyt = self.odczyt()
        self.assertEqual((odczyt["wpisy"], odczyt["trwajace"]), ([], 1))
        self.zbierz(stan_zdrowy(), TERAZ + 600)
        self.assertEqual(self.odczyt(TERAZ + 600)["wpisy"], [])
        self.zbierz(stan_zdrowy(), TERAZ + 600 + historia_alarmow.KARENCJA_ZAKONCZENIA_S)
        wpisy = self.odczyt(TERAZ + 1000)["wpisy"]
        self.assertEqual(len(wpisy), 1)
        self.assertEqual((wpisy[0]["id"], wpisy[0]["poziom"], wpisy[0]["obszar"], wpisy[0]["do"]), (ID_DYSKU, "krytyczny", "dysk", iso(TERAZ + 600)))
        self.assertEqual(wpisy[0]["od"], iso(TERAZ))
        self.assertIn("Dysk /danaco-nexus jest zapełniony", wpisy[0]["tekst"])

    def test_krotki_brak_alarmu_nie_zamyka_go(self) -> None:
        self.zbierz(stan_z_pelnym_dyskiem(), TERAZ)
        self.zbierz(stan_zdrowy(), TERAZ + 10)
        self.zbierz(stan_z_pelnym_dyskiem(), TERAZ + 20)
        self.zbierz(stan_zdrowy(), TERAZ + 30)
        self.zbierz(stan_zdrowy(), TERAZ + 30 + historia_alarmow.KARENCJA_ZAKONCZENIA_S - 1)
        self.assertEqual(self.odczyt(TERAZ + 400)["wpisy"], [])

    def test_jednorazowe_polecenie_nie_zapisuje_historii_alarmow(self) -> None:
        plik = self.ustawienia.katalog_danych / historia_alarmow.NAZWA_PLIKU
        k = self.kontekst(poprzednia={}, teraz=datetime.fromtimestamp(TERAZ, tz=ZoneInfo("UTC")), wykonawca=lambda argv, czas_s: (0, ""), zapisuje_historie_alarmow=False)
        alarmy.zbierz(k, stan_z_pelnym_dyskiem())
        self.assertFalse(plik.exists())
        self.zbierz(stan_z_pelnym_dyskiem(), TERAZ)
        self.assertTrue(plik.exists())

    def test_historia_przezywa_restart_uslugi(self) -> None:
        self.zbierz(stan_z_pelnym_dyskiem(), TERAZ)
        self.poprzednia.clear()
        self.zbierz(stan_zdrowy(), TERAZ + 3600)
        self.zbierz(stan_zdrowy(), TERAZ + 3600 + historia_alarmow.KARENCJA_ZAKONCZENIA_S)
        wpis = self.odczyt(TERAZ + 4000)["wpisy"][0]
        self.assertEqual((wpis["od"], wpis["do"]), (iso(TERAZ), iso(TERAZ + 3600)))

    def test_trwajacy_alarm_po_restarcie_uslugi_zachowuje_poczatek(self) -> None:
        self.zbierz(stan_z_pelnym_dyskiem(), TERAZ)
        self.poprzednia.clear()
        alarm = next(a for a in self.zbierz(stan_z_pelnym_dyskiem(), TERAZ + 3600) if a["id"] == ID_DYSKU)
        self.assertEqual(alarm["od"], iso(TERAZ))

    def test_zmiana_poziomu_konczy_jeden_alarm_i_zaczyna_drugi(self) -> None:
        self.zbierz(stan_z_pelnym_dyskiem(88.0), TERAZ)
        self.zbierz(stan_z_pelnym_dyskiem(96.0), TERAZ + 60)
        self.zbierz(stan_z_pelnym_dyskiem(96.0), TERAZ + 60 + historia_alarmow.KARENCJA_ZAKONCZENIA_S)
        odczyt = self.odczyt(TERAZ + 400)
        self.assertEqual([(w["id"], w["do"]) for w in odczyt["wpisy"]], [("dysk:/danaco-nexus:ostrzezenie", iso(TERAZ + 60))])
        self.assertEqual(odczyt["trwajace"], 1)

    def test_wpisy_od_najnowszego_i_przyciecie_do_30_dni(self) -> None:
        stare = TERAZ - 31 * 86400
        self.zbierz(stan_z_pelnym_dyskiem(), stare)
        self.zbierz(stan_zdrowy(), stare + 60)
        self.zbierz(stan_zdrowy(), stare + 60 + historia_alarmow.KARENCJA_ZAKONCZENIA_S)
        self.zbierz(stan_z_pelnym_dyskiem(88.0), TERAZ - 7200)
        self.zbierz(stan_zdrowy(), TERAZ - 3600)
        self.zbierz(stan_zdrowy(), TERAZ - 3600 + historia_alarmow.KARENCJA_ZAKONCZENIA_S)
        self.zbierz(stan_z_pelnym_dyskiem(), TERAZ - 1800)
        self.zbierz(stan_zdrowy(), TERAZ - 600)
        self.zbierz(stan_zdrowy(), TERAZ - 600 + historia_alarmow.KARENCJA_ZAKONCZENIA_S)
        self.assertEqual([w["id"] for w in self.odczyt()["wpisy"]], [ID_DYSKU, "dysk:/danaco-nexus:ostrzezenie"])

    def test_limit_minionych_w_programie_to_pol_tysiaca(self) -> None:
        self.assertEqual(historia_alarmow.MAKS_MINIONYCH, 500)
        self.assertEqual(historia_alarmow.HistoriaAlarmow(self.ustawienia.katalog_danych / historia_alarmow.NAZWA_PLIKU).maks_minionych, 500)

    def test_najwyzej_limit_minionych(self) -> None:
        # Mały limit przez parametr: ta sama logika przycinania bez pół tysiąca alarmów na test (A03-36).
        historia = historia_alarmow.HistoriaAlarmow(self.ustawienia.katalog_danych / historia_alarmow.NAZWA_PLIKU, maks_minionych=MALY_LIMIT_MINIONYCH)
        for numer in range(MALY_LIMIT_MINIONYCH + 20):
            alarm = {"id": f"strony:cel{numer}:krytyczny", "poziom": "krytyczny", "obszar": "strony", "tekst": "Strona nie odpowiada.", "od": iso(TERAZ + numer)}
            historia.aktualizuj([alarm], TERAZ + numer)
            historia.aktualizuj([], TERAZ + numer + 1)
            historia.aktualizuj([], TERAZ + numer + 1 + historia_alarmow.KARENCJA_ZAKONCZENIA_S)
        self.assertEqual(len(historia.minione), MALY_LIMIT_MINIONYCH)
        self.assertEqual(historia.minione[-1]["id"], f"strony:cel{MALY_LIMIT_MINIONYCH + 19}:krytyczny")

    def test_informacje_nie_wypychaja_z_historii_alarmow_krytycznych(self) -> None:
        historia = historia_alarmow.HistoriaAlarmow(self.ustawienia.katalog_danych / historia_alarmow.NAZWA_PLIKU, maks_minionych=MALY_LIMIT_MINIONYCH)
        poziomy = ["krytyczny"] * 5 + ["informacja"] * (MALY_LIMIT_MINIONYCH + 20)
        for numer, poziom in enumerate(poziomy):
            alarm = {"id": f"proces:zapomniane-{numer}:{poziom}", "poziom": poziom, "obszar": "proces", "tekst": "Proces działa bez opiekuna.", "od": iso(TERAZ + numer)}
            historia.aktualizuj([alarm], TERAZ + numer)
            historia.aktualizuj([], TERAZ + numer + 1)
            historia.aktualizuj([], TERAZ + numer + 1 + historia_alarmow.KARENCJA_ZAKONCZENIA_S)
        self.assertEqual(len(historia.minione), MALY_LIMIT_MINIONYCH)
        self.assertEqual(sum(1 for w in historia.minione if w["poziom"] == "krytyczny"), 5)
        self.assertEqual([w["do"] for w in historia.minione], sorted(w["do"] for w in historia.minione))

    def test_plik_ma_prawa_wlasciciela_a_uszkodzony_jest_pomijany(self) -> None:
        self.zbierz(stan_z_pelnym_dyskiem(), TERAZ)
        plik = self.ustawienia.katalog_danych / historia_alarmow.NAZWA_PLIKU
        self.assertEqual(stat.S_IMODE(plik.stat().st_mode), 0o600)
        plik.write_text("{ucięty", encoding="utf-8")
        self.assertEqual(self.odczyt(), {"serwer": "danaco-nexus", "zebrano": iso(TERAZ), "trwajace": 0, "wpisy": []})

    def test_zapis_historii_idzie_przez_zapis_atomowy_rdzenia_z_synchronizacja_na_dysk(self) -> None:
        plik = self.ustawienia.katalog_danych / historia_alarmow.NAZWA_PLIKU
        with mock.patch.object(historia_alarmow, "zapisz_atomowo", wraps=historia_alarmow.zapisz_atomowo) as zapis, \
                mock.patch("danaco_diagnostic.rdzen.pliki.os.fsync", wraps=os.fsync) as synchronizacja:
            self.zbierz(stan_z_pelnym_dyskiem(), TERAZ)
        self.assertEqual([(w.args[0], w.args[2]) for w in zapis.call_args_list], [(plik, 0o600)])
        self.assertGreaterEqual(synchronizacja.call_count, 2)  # plik przed podmianą i katalog po niej
        self.assertEqual(list(json.loads(plik.read_text(encoding="utf-8"))["aktywne"]), [ID_DYSKU])
        self.assertEqual([p.name for p in plik.parent.iterdir() if p.name.startswith(".")], [])

    def test_odczyt_nie_przyjmuje_parametrow(self) -> None:
        with self.assertRaises(BladAkcji) as kontekst:
            historia_alarmow.odczytaj(self.kontekst(), {"serwer": "x"})
        self.assertEqual(kontekst.exception.kod, "zle-zadanie")

    def test_odczyt_jest_na_liscie_odczytow_zarzadzania(self) -> None:
        wynik = odczyty_zarzadzania.odczytaj(self.kontekst(), "alarmy-historia", {})
        self.assertEqual(wynik["wpisy"], [])


class TestPowiadomienPrzyWyciszeniu(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.wyslane: list[EmailMessage] = []
        poczta = Poczta(UstawieniaPoczty("poczta.example.pl", 587, "noreply@example.pl", self.katalog / "h"), wyslij_smtp=self.wyslane.append)
        self.zegar = FalszywyZegar(TERAZ)
        self.p = PowiadomieniaAlarmow(self.katalog / "powiadomienia-alarmow.json", poczta, lambda: "wlasciciel@example.pl", zegar=self.zegar)

    def stan(self, *alarmy_serwera: dict[str, Any]) -> dict[str, Any]:
        return {"serwery": {"danaco-nexus": {"osiagalny": True, "alarmy": list(alarmy_serwera)}, "danaco-server": {"osiagalny": True, "alarmy": []}}}

    def alarm(self, identyfikator: str = ID_KOPII, do: float | None = None, poziom: str = "krytyczny") -> dict[str, Any]:
        alarm = {"id": identyfikator, "poziom": poziom, "tekst": "Serwer nie ma udanej kopii zapasowej.", "rada": "Sprawdź zadanie kopii."}
        if do is not None:
            alarm["wyciszony"] = {"od": iso(TERAZ), "do": iso(do)}
        return alarm

    def przesun_i_sprawdz(self, sekundy: float, stan: dict[str, Any]) -> list[str]:
        self.zegar.przesun(sekundy)
        return self.p.sprawdz(stan)

    def test_wyciszony_alarm_nie_wysyla_wiadomosci(self) -> None:
        stan = self.stan(self.alarm(do=TERAZ + 3600))
        self.p.sprawdz(stan)
        self.assertEqual(self.przesun_i_sprawdz(180, stan), [])
        self.assertEqual(self.przesun_i_sprawdz(1800, stan), [])
        self.assertEqual(self.wyslane, [])

    def test_po_koncu_wyciszenia_trwajacy_alarm_idzie_od_razu(self) -> None:
        wyciszony = self.stan(self.alarm(do=TERAZ + 3600))
        self.p.sprawdz(wyciszony)
        self.przesun_i_sprawdz(180, wyciszony)
        zwykly = self.stan(self.alarm())
        self.assertEqual(self.przesun_i_sprawdz(3600, zwykly), [f"danaco-nexus|{ID_KOPII}"])
        self.assertEqual(len(self.wyslane), 1)

    def test_zdjecie_wyciszenia_wysyla_wiadomosc_przy_nastepnym_sprawdzeniu(self) -> None:
        wyciszony = self.stan(self.alarm(do=TERAZ + 86400))
        self.p.sprawdz(wyciszony)
        self.assertEqual(self.przesun_i_sprawdz(300, wyciszony), [])
        self.assertEqual(self.przesun_i_sprawdz(10, self.stan(self.alarm())), [f"danaco-nexus|{ID_KOPII}"])

    def test_wyciszenie_po_powiadomieniu_wstrzymuje_przypomnienie(self) -> None:
        zwykly = self.stan(self.alarm())
        self.p.sprawdz(zwykly)
        self.assertEqual(self.przesun_i_sprawdz(180, zwykly), [f"danaco-nexus|{ID_KOPII}"])
        wyciszony = self.stan(self.alarm(do=TERAZ + 3 * 86400))
        self.assertEqual(self.przesun_i_sprawdz(2 * 86400, wyciszony), [])
        self.assertEqual(len(self.wyslane), 1)

    def test_wyciszenie_dotyczy_tylko_wskazanego_alarmu(self) -> None:
        stan = self.stan(self.alarm(do=TERAZ + 3600), self.alarm("kopie:inny:krytyczny"))
        self.p.sprawdz(stan)
        self.assertEqual(self.przesun_i_sprawdz(180, stan), ["danaco-nexus|kopie:inny:krytyczny"])

    def test_alarm_ktory_minal_podczas_wyciszenia_nie_wysyla_powrotu_do_normy(self) -> None:
        strony = "strony:https:app.example.pl:krytyczny"
        zwykly = self.stan(self.alarm(strony))
        self.assertEqual(self.p.sprawdz(zwykly), [f"danaco-nexus|{strony}"])
        wyciszony = self.stan(self.alarm(strony, do=TERAZ + 86400))
        self.przesun_i_sprawdz(10, wyciszony)
        pusty = self.stan()
        self.przesun_i_sprawdz(10, pusty)
        self.przesun_i_sprawdz(200, pusty)
        self.przesun_i_sprawdz(200, pusty)
        self.assertEqual(len(self.wyslane), 1)

    def test_restart_uslugi_po_zniknieciu_wyciszonego_alarmu_nie_wysyla_powrotu_do_normy(self) -> None:
        strony = "strony:https:app.example.pl:krytyczny"
        self.assertEqual(self.p.sprawdz(self.stan(self.alarm(strony))), [f"danaco-nexus|{strony}"])
        self.przesun_i_sprawdz(10, self.stan(self.alarm(strony, do=TERAZ + 86400)))
        pusty = self.stan()
        self.przesun_i_sprawdz(10, pusty)
        self.p = PowiadomieniaAlarmow(self.p.plik, self.p.poczta, lambda: "wlasciciel@example.pl", zegar=self.zegar)
        self.przesun_i_sprawdz(10, pusty)
        self.przesun_i_sprawdz(200, pusty)
        self.przesun_i_sprawdz(200, pusty)
        self.assertEqual(len(self.wyslane), 1)

    def test_wyciszenie_zapamietane_w_pliku_wygasa_razem_z_wyciszeniem(self) -> None:
        strony = "strony:https:app.example.pl:krytyczny"
        self.p.sprawdz(self.stan(self.alarm(strony)))
        self.przesun_i_sprawdz(10, self.stan(self.alarm(strony, do=TERAZ + 600)))
        pusty = self.stan()
        self.przesun_i_sprawdz(10, pusty)
        self.p = PowiadomieniaAlarmow(self.p.plik, self.p.poczta, lambda: "wlasciciel@example.pl", zegar=self.zegar)
        self.przesun_i_sprawdz(700, pusty)
        self.przesun_i_sprawdz(200, pusty)
        self.assertEqual(len(self.wyslane), 2)
        self.assertIn("Wróciło do normy", self.wyslane[1]["Subject"])

    def test_bez_wyciszenia_powrot_do_normy_dziala_jak_dotad(self) -> None:
        strony = "strony:https:app.example.pl:krytyczny"
        self.assertEqual(self.p.sprawdz(self.stan(self.alarm(strony))), [f"danaco-nexus|{strony}"])
        pusty = self.stan()
        self.przesun_i_sprawdz(10, pusty)
        self.przesun_i_sprawdz(200, pusty)
        self.assertEqual(len(self.wyslane), 2)
        self.assertIn("Wróciło do normy", self.wyslane[1]["Subject"])

    def test_wyciszenie_ostrzezenia_i_zepsute_pole_nie_psuja_sprawdzania(self) -> None:
        alarm = self.alarm()
        alarm["wyciszony"] = "wczoraj"
        stan = self.stan(alarm, self.alarm("dysk:/:ostrzezenie", do=TERAZ + 60, poziom="ostrzezenie"))
        self.p.sprawdz(stan)
        self.assertEqual(self.przesun_i_sprawdz(180, stan), [f"danaco-nexus|{ID_KOPII}"])


class ProxyDoDrugiegoSerwera:
    """Zastępuje podpisane polecenie serwera naprawczego: akcja wykonuje się na `Akcje` drugiego serwera, na jego katalogu danych."""

    def __init__(self, cel: Akcje) -> None:
        self.cel = cel
        self.wyslane: list[tuple[str, dict[str, Any]]] = []

    def wyslij_polecenie(self, serwer: str, tresc: dict[str, Any], czas_s: float) -> dict[str, Any]:
        self.wyslane.append((serwer, tresc))
        if tresc["tryb"] == "przygotuj":
            return {"ok": True, **self.cel.przygotuj_lokalnie(tresc["akcja"], tresc["cel"])}
        return {"ok": True, **self.cel.wykonaj_lokalnie(tresc["akcja"], tresc["cel"])}


class TestWyciszeniaNaDwochSerwerach(PodstawaAkcji):
    """Właściciel wycisza ze strony serwera naprawczego alarm drugiego serwera: wyciszenie zapisuje się u drugiego, a powiadomienia widzą je w stanie zbiorczym."""

    def setUp(self) -> None:
        super().setUp()
        katalog_drugiego = self.katalog / "drugi"
        katalog_drugiego.mkdir()
        self.u_drugiego = ustawienia_probne(katalog_drugiego, serwer="danaco-server", sasiedzi=[{"serwer": "danaco-nexus", "adresy": ["http://10.77.0.2:8960"]}])
        self.akcje_drugiego = Akcje(self.u_drugiego, self.uw, self.sasiedzi, wykonawca=self.wykonawca, sciezka_zrzutu_pamieci=str(katalog_drugiego / "drop_caches"))
        self.proxy = ProxyDoDrugiegoSerwera(self.akcje_drugiego)
        self.akcje.sasiedzi = self.proxy
        self.wyslane: list[EmailMessage] = []
        poczta = Poczta(UstawieniaPoczty("poczta.example.pl", 587, "noreply@example.pl", self.katalog / "h"), wyslij_smtp=self.wyslane.append)
        self.zegar_powiadomien = FalszywyZegar(time.time())
        self.powiadomienia = PowiadomieniaAlarmow(self.katalog / "powiadomienia-alarmow.json", poczta, lambda: "wlasciciel@example.pl", zegar=self.zegar_powiadomien)
        self.klucz_alarmu = f"danaco-server|{ID_DYSKU}"

    def stan_drugiego(self) -> dict[str, Any]:
        k = self.kontekst(ustawienia=self.u_drugiego, poprzednia=self.akcje_drugiego.poprzednia, wykonawca=lambda argv, czas_s: (0, ""))
        wynik = stan_zdrowy()
        wynik.update({"serwer": "danaco-server", "osiagalny": True, "zebrano": iso(time.time()), "alarmy": alarmy.zbierz(k, stan_z_pelnym_dyskiem())})
        return wynik

    def zbiorczy(self, drugi: dict[str, Any]) -> dict[str, Any]:
        teraz = time.time()
        lokalny = {"serwer": "danaco-nexus", "osiagalny": True, "zebrano": iso(teraz), "alarmy": []}
        sasiad = StanSasiada("danaco-server", drugi, teraz, "http", True)
        return stan.zbiorczy(self.u, lokalny, {"danaco-server": sasiad}, teraz, True, None)

    def sprawdz_po_czasie(self, zbiorczy: dict[str, Any]) -> list[str]:
        self.powiadomienia.sprawdz(zbiorczy)
        self.zegar_powiadomien.przesun(200)
        return self.powiadomienia.sprawdz(zbiorczy)

    def test_wyciszenie_idzie_do_serwera_alarmu_a_nie_zostaje_na_naprawczym(self) -> None:
        self.stan_drugiego()
        przygotowanie = self.przygotuj(wyciszenia_alarmow.WYCISZ, {"alarm": ID_DYSKU, "na": "4h"}, serwer="danaco-server")
        self.wykonaj(przygotowanie["token"])
        self.assertEqual([(s, t["akcja"], t["tryb"]) for s, t in self.proxy.wyslane], [("danaco-server", wyciszenia_alarmow.WYCISZ, "przygotuj"), ("danaco-server", wyciszenia_alarmow.WYCISZ, "wykonaj")])
        teraz = time.time()
        self.assertEqual(set(wyciszenia_alarmow.aktywne(self.u_drugiego, teraz)), {ID_DYSKU})
        self.assertEqual(wyciszenia_alarmow.aktywne(self.u, teraz), {})

    def test_oba_serwery_widza_wyciszenie_w_stanie_zbiorczym(self) -> None:
        self.stan_drugiego()
        self.wykonaj(self.przygotuj(wyciszenia_alarmow.WYCISZ, {"alarm": ID_DYSKU, "na": "1h"}, serwer="danaco-server")["token"])
        zbiorczy = self.zbiorczy(self.stan_drugiego())
        alarm = zbiorczy["serwery"]["danaco-server"]["alarmy"][0]
        self.assertEqual(alarm["id"], ID_DYSKU)
        self.assertEqual(set(alarm["wyciszony"]), {"od", "do"})
        self.assertEqual(unix_z_iso(alarm["wyciszony"]["do"]) - unix_z_iso(alarm["wyciszony"]["od"]), 3600)

    def test_bez_wyciszenia_alarm_drugiego_serwera_idzie_po_karencji(self) -> None:
        self.assertEqual(self.sprawdz_po_czasie(self.zbiorczy(self.stan_drugiego())), [self.klucz_alarmu])
        self.assertEqual(len(self.wyslane), 1)

    def test_serwer_rozsylajacy_nie_powiadamia_o_wyciszonym_alarmie_drugiego_serwera(self) -> None:
        self.stan_drugiego()
        self.wykonaj(self.przygotuj(wyciszenia_alarmow.WYCISZ, {"alarm": ID_DYSKU, "na": "4h"}, serwer="danaco-server")["token"])
        self.assertEqual(self.sprawdz_po_czasie(self.zbiorczy(self.stan_drugiego())), [])
        self.assertEqual(self.wyslane, [])

    def test_zdjecie_wyciszenia_na_drugim_serwerze_przywraca_powiadomienia(self) -> None:
        self.stan_drugiego()
        self.wykonaj(self.przygotuj(wyciszenia_alarmow.WYCISZ, {"alarm": ID_DYSKU, "na": "4h"}, serwer="danaco-server")["token"])
        self.assertEqual(self.sprawdz_po_czasie(self.zbiorczy(self.stan_drugiego())), [])
        self.wykonaj(self.przygotuj(wyciszenia_alarmow.ZDEJMIJ, {"alarm": ID_DYSKU}, serwer="danaco-server")["token"])
        self.zegar_powiadomien.przesun(10)
        self.assertEqual(self.powiadomienia.sprawdz(self.zbiorczy(self.stan_drugiego())), [self.klucz_alarmu])
        self.assertEqual(len(self.wyslane), 1)

    def test_dziennik_naprawczego_zapisuje_wyciszenie_alarmu_drugiego_serwera(self) -> None:
        self.stan_drugiego()
        self.wykonaj(self.przygotuj(wyciszenia_alarmow.WYCISZ, {"alarm": ID_DYSKU, "na": "24h"}, serwer="danaco-server")["token"])
        wpisy = [json.loads(w) for w in next((self.katalog / "logi").glob("akcje-*.jsonl")).read_text(encoding="utf-8").splitlines()]
        wykonanie = next(w for w in wpisy if w.get("zdarzenie") == "wykonanie")
        self.assertEqual((wykonanie["akcja"], wykonanie["serwer"], wykonanie["cel"]), (wyciszenia_alarmow.WYCISZ, "danaco-server", {"alarm": ID_DYSKU, "na": "24h"}))
        self.assertIn("Alarm wyciszony do", wykonanie["komunikat"])
