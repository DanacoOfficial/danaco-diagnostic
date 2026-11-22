# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import unittest
from typing import Any
from unittest import mock

from danaco_diagnostic import repair_queue as kn
from danaco_diagnostic import repair_queue_actions as kna
from danaco_diagnostic import repair_verification as wn
from danaco_diagnostic import services_management as zu
from danaco_diagnostic.actions import Akcje
from danaco_diagnostic.authentication import BladAkcji, Uwierzytelnianie

from .base import HASLO_PROBNE, ustawienia_probne
from .test_actions import FalszywiSasiedzi
from .test_repair_queue import T0, plan, propozycja
from .test_services_management import PodstawaUslug

JEDNOSTKA = "danaco-x.service"
CEL = {"jednostka": JEDNOSTKA}


class FalszywyWeryfikator:
    """Weryfikator z kontrolą stanu usługi z fałszywego systemd; `wyniki` pozwala wymusić porażkę."""

    def __init__(self, podstawa: "PodstawaKolejkiAkcji") -> None:
        self.podstawa = podstawa
        self.wywolania: list[str] = []

    def __call__(self, k: Any, przebieg: wn.Przebieg) -> wn.WynikWeryfikacji:
        self.wywolania.append(przebieg.akcja)
        stan = self.podstawa.systemd.jednostki[przebieg.cel["jednostka"]]["ActiveState"]
        oczekiwany = "active" if przebieg.akcja in (zu.URUCHOM, zu.RESTART) else "inactive"
        return wn.WynikWeryfikacji(stan == oczekiwany, [wn.Kontrola("ActiveState", oczekiwany, stan, stan == oczekiwany)])


class PodstawaKolejkiAkcji(PodstawaUslug):
    def setUp(self) -> None:
        super().setUp()
        self.u = ustawienia_probne(
            self.katalog, haslo_modul=str(self.modul), uslugi_restart=["danaco-*.service"], srodowiska_kod=str(self.katalog),
            sasiedzi=[{"serwer": "danaco-server", "adresy": ["http://10.77.0.1:8960"]}], repair_queue={"enabled": True},
        )
        self.uw = Uwierzytelnianie(self.u, self.zegar, self.zegar_unix)
        self.uw.zwloka_po_bledzie_s = 0.0
        self.akcje = Akcje(self.u, self.uw, self.sasiedzi, wykonawca=self.wykonawca, sciezka_zrzutu_pamieci=str(self.katalog / "drop_caches"), korzen=self.korzen)
        self.akcje.zegar_unix = self.zegar_unix
        for modul in (kn,):
            zalozenie = mock.patch.object(modul, "dziennik", self.dziennik)
            zalozenie.start()
            self.addCleanup(zalozenie.stop)
        self.weryfikator = FalszywyWeryfikator(self)
        zalozenie = mock.patch.dict(wn.REJESTR_WERYFIKATOROW, {zu.URUCHOM: self.weryfikator, zu.RESTART: self.weryfikator, zu.ZATRZYMAJ: self.weryfikator})
        zalozenie.start()
        self.addCleanup(zalozenie.stop)
        self.systemd.jednostki[JEDNOSTKA].update(ActiveState="failed", SubState="failed", Result="exit-code")

    def teraz(self) -> float:
        return self.zegar_unix()

    def pozycja(self, akcja: str = zu.URUCHOM, **pola: Any) -> dict[str, Any]:
        (nowa,) = kn.uzgodnij(self.u, [propozycja(action=akcja, **pola)], {"service_start"}, self.teraz()).nowe
        return nowa

    def przygotuj_z_kolejki(self, p: dict[str, Any], **zmiany: Any) -> dict[str, Any]:
        zadanie = {"serwer": p["server"], "akcja": p["action"], "cel": p["target"], "queue_id": p["id"], **zmiany}
        return self.akcje.przygotuj(zadanie, "10.0.0.1")

    def zatwierdz(self, przygotowanie: dict[str, Any], tryb: str | None = None, zatwierdzil: str = "klucz dostępu „laptop”", zalogowany: bool = True) -> dict[str, Any]:
        zadanie: dict[str, Any] = {"token": przygotowanie["token"]}
        if not zalogowany:
            zadanie["haslo"] = HASLO_PROBNE
        if tryb:
            zadanie["tryb"] = tryb
        return self.akcje.wykonaj(zadanie, "10.0.0.1", zalogowany=zalogowany, zatwierdzil=zatwierdzil)

    def zdarzenia(self, nazwa: str | None = None) -> list[dict[str, Any]]:
        return [w for w in reversed(self.dziennik.ostatnie_akcje(300)) if nazwa is None or w.get("zdarzenie") == nazwa]


class TestZatwierdzeniaPozycji(PodstawaKolejkiAkcji):
    def test_zatwierdzenie_jednym_kliknieciem_wykonuje_weryfikuje_i_zapisuje_zdarzenia_w_kolejnosci(self) -> None:
        p = self.pozycja()
        przygotowanie = self.przygotuj_z_kolejki(p)
        self.assertEqual(przygotowanie["pozycja"]["id"], p["id"])
        self.assertEqual(przygotowanie["pozycja"]["plan"]["command"], "systemctl start danaco-x.service")
        etykiety = [s["etykieta"] for s in przygotowanie["szczegoly"]]
        self.assertEqual(etykiety[:3], ["Problem", "Naprawa", "Polecenie"])
        self.assertEqual(kn.pozycja(self.u, p["id"])["state"], "ready")
        self.assertFalse([c for c in self.polecenia if c[:2] == ["systemctl", "start"]])
        wynik = self.zatwierdz(przygotowanie)
        self.assertEqual((wynik["ok"], wynik["skutek"]), (True, "ok"))
        po = kn.pozycja(self.u, p["id"])
        self.assertEqual((po["state"], po["approval"]["by"], po["approval"]["mode"], po["run"]["effect"]), ("verified", "klucz dostępu „laptop”", "single", "ok"))
        self.assertEqual(po["run"]["checks"], [{"nazwa": "ActiveState", "oczekiwane": "active", "zaobserwowane": "active", "ok": True}])
        kolejnosc = [w["zdarzenie"] for w in self.zdarzenia() if w.get("kolejka") == p["id"] and w["zdarzenie"] != "przygotuj"]
        self.assertEqual(kolejnosc, ["naprawa-przygotowana", "naprawa-zatwierdzona", "wykonanie", "weryfikacja"])
        wykonanie = self.zdarzenia("wykonanie")[-1]
        self.assertEqual((wykonanie["kolejka"], wykonanie["wynik"], wykonanie["skutek"]), (p["id"], "ok", "ok"))

    def test_zatwierdzenie_zbiorcze_zapisuje_tryb_bulk(self) -> None:
        p = self.pozycja()
        self.zatwierdz(self.przygotuj_z_kolejki(p), tryb="bulk")
        self.assertEqual(kn.pozycja(self.u, p["id"])["approval"]["mode"], "bulk")
        self.assertEqual(self.zdarzenia("naprawa-zatwierdzona")[0]["tryb"], "bulk")

    def test_nieznany_tryb_zatwierdzenia_to_single(self) -> None:
        p = self.pozycja()
        self.zatwierdz(self.przygotuj_z_kolejki(p), tryb="losowy")
        self.assertEqual(kn.pozycja(self.u, p["id"])["approval"]["mode"], "single")

    def test_przygotowanie_pozycji_niczego_nie_wykonuje_ani_nie_zmienia_stanu(self) -> None:
        p = self.pozycja()
        self.przygotuj_z_kolejki(p)
        self.assertFalse([c for c in self.polecenia if c[:2] in (["systemctl", "start"], ["systemctl", "restart"], ["systemctl", "reset-failed"])])
        self.assertEqual(kn.pozycja(self.u, p["id"])["state"], "ready")

    def test_odmowa_bez_sesji_i_hasla_nie_zatwierdza_pozycji(self) -> None:
        p = self.pozycja()
        przygotowanie = self.przygotuj_z_kolejki(p)
        with self.assertRaises(BladAkcji) as kontekst:
            self.akcje.wykonaj({"token": przygotowanie["token"]}, "10.0.0.1", zalogowany=False)
        self.assertEqual(kontekst.exception.kod, "zle-zadanie")
        self.assertEqual(kn.pozycja(self.u, p["id"])["state"], "ready")
        # Token został zużyty przy pierwszej próbie, więc ponowna próba z hasłem wymaga nowego przygotowania.
        nowe = self.przygotuj_z_kolejki(p)
        with self.assertRaises(BladAkcji) as zle_haslo:
            self.akcje.wykonaj({"token": nowe["token"], "haslo": "zle-haslo"}, "10.0.0.1", zalogowany=False)
        self.assertEqual(zle_haslo.exception.kod, "zle-haslo")
        self.assertEqual(kn.pozycja(self.u, p["id"])["state"], "ready")
        self.assertFalse([c for c in self.polecenia if c[:2] == ["systemctl", "start"]])

    def test_zatwierdzenie_haslem_bez_sesji_zapisuje_opis_hasla(self) -> None:
        p = self.pozycja()
        self.zatwierdz(self.przygotuj_z_kolejki(p), zalogowany=False, zatwierdzil="")
        self.assertEqual(kn.pozycja(self.u, p["id"])["approval"]["by"], "hasło (bez sesji)")

    def test_zla_walidacja_queue_id(self) -> None:
        for zle in (5, "x", "rep-1", "rep-20260921141320-ZZZZZZZZ", ["rep-20260921141320-deadbeef"]):
            with self.subTest(queue_id=zle), self.assertRaises(BladAkcji) as kontekst:
                self.akcje.przygotuj({"serwer": "danaco-nexus", "akcja": zu.URUCHOM, "cel": CEL, "queue_id": zle}, "10.0.0.1")
            self.assertEqual(kontekst.exception.kod, "zle-zadanie")

    def test_queue_id_nie_zatwierdza_akcji_kolejki_ani_odczytu(self) -> None:
        p = self.pozycja()
        for akcja, cel in (("repair-dismiss", {"kolejka": p["id"]}), ("sprawdz-dostep", {})):
            with self.subTest(akcja=akcja), self.assertRaises(BladAkcji) as kontekst:
                self.akcje.przygotuj({"serwer": "danaco-nexus", "akcja": akcja, "cel": cel, "queue_id": p["id"]}, "10.0.0.1")
            self.assertEqual(kontekst.exception.kod, "zle-zadanie")

    def test_pozycja_musi_dotyczyc_tej_samej_akcji_i_celu(self) -> None:
        p = self.pozycja()
        self.systemd.dodaj("danaco-y.service", ActiveState="failed", SubState="failed")
        for akcja, cel in ((zu.RESTART, CEL), (zu.URUCHOM, {"jednostka": "danaco-y.service"})):
            with self.subTest(akcja=akcja, cel=cel), self.assertRaises(BladAkcji) as kontekst:
                self.akcje.przygotuj({"serwer": "danaco-nexus", "akcja": akcja, "cel": cel, "queue_id": p["id"]}, "10.0.0.1")
            self.assertEqual(kontekst.exception.kod, "cel-zmienil-sie")

    def test_pozycja_nie_gotowa_albo_nieistniejaca_nie_przechodzi_przygotowania(self) -> None:
        p = self.pozycja()
        kn.odrzuc(self.u, p["id"], self.teraz())
        with self.assertRaises(BladAkcji) as kontekst:
            self.przygotuj_z_kolejki(p)
        self.assertEqual(kontekst.exception.kod, "cel-zmienil-sie")
        with self.assertRaises(BladAkcji):
            self.przygotuj_z_kolejki({**p, "id": "rep-20260101000000-deadbeef"})

    def test_akcja_bez_weryfikatora_nie_wchodzi_do_kolejki(self) -> None:
        p = self.pozycja()
        with mock.patch.dict(wn.REJESTR_WERYFIKATOROW, clear=True), self.assertRaises(BladAkcji) as kontekst:
            self.przygotuj_z_kolejki(p)
        self.assertEqual(kontekst.exception.kod, "cel-niedozwolony")
        self.assertIn("weryfikatora", kontekst.exception.komunikat)

    def test_wylaczona_kolejka_odmawia_zatwierdzenia(self) -> None:
        p = self.pozycja()
        self.u = ustawienia_probne(self.katalog, haslo_modul=str(self.modul), uslugi_restart=["danaco-*.service"], repair_queue={"enabled": False})
        self.akcje.ustawienia = self.u
        with self.assertRaises(BladAkcji) as kontekst:
            self.przygotuj_z_kolejki(p)
        self.assertEqual(kontekst.exception.kod, "cel-niedozwolony")
        self.assertIn("wyłączona", kontekst.exception.komunikat)

    def test_stan_zmienil_sie_miedzy_przygotowaniem_a_wykonaniem_wycofuje_pozycje(self) -> None:
        p = self.pozycja()
        przygotowanie = self.przygotuj_z_kolejki(p)
        self.systemd.jednostki[JEDNOSTKA].update(ActiveState="active", SubState="running")  # usługa wstała sama
        with self.assertRaises(BladAkcji) as kontekst:
            self.zatwierdz(przygotowanie)
        self.assertEqual(kontekst.exception.kod, "cel-zmienil-sie")
        po = kn.pozycja(self.u, p["id"])
        self.assertEqual((po["state"], po["withdrawn_reason"]), ("withdrawn", "cel-zmienil-sie"))
        wycofanie = self.zdarzenia("naprawa-wycofana")[-1]
        self.assertEqual((wycofanie["kolejka"], wycofanie["powod"]), (p["id"], "cel-zmienil-sie"))
        self.assertEqual(self.zdarzenia("wykonanie")[-1]["wynik"], "odmowa:cel-zmienil-sie")

    def test_blad_wykonania_konczy_pozycje_jako_nieudana(self) -> None:
        p = self.pozycja()
        przygotowanie = self.przygotuj_z_kolejki(p)
        self.systemd.kod_start = 1
        with self.assertRaises(BladAkcji) as kontekst:
            self.zatwierdz(przygotowanie)
        self.assertEqual(kontekst.exception.kod, "blad-wykonania")
        po = kn.pozycja(self.u, p["id"])
        self.assertEqual((po["state"], po["run"]["error_code"]), ("failed", "blad-wykonania"))
        wykonanie = self.zdarzenia("wykonanie")[-1]
        self.assertEqual((wykonanie["wynik"], wykonanie["kolejka"]), ("blad:blad-wykonania", p["id"]))

    def test_skutek_brak_zglaszany_przez_akcje_konczy_pozycje_jako_nieudana_bez_weryfikacji_stanu(self) -> None:
        p = self.pozycja()
        przygotowanie = self.przygotuj_z_kolejki(p)
        with mock.patch.object(self.akcje, "wykonaj_lokalnie", return_value={"komunikat": "Nic nie naprawiono.", "szczegoly": {}, "skutek": "brak"}):
            wynik = self.zatwierdz(przygotowanie)
        self.assertEqual(wynik["skutek"], "brak")
        po = kn.pozycja(self.u, p["id"])
        self.assertEqual((po["state"], po["run"]["error_code"]), ("failed", "brak-skutku"))
        self.assertEqual(self.zdarzenia("wykonanie")[-1]["wynik"], "blad:brak-skutku")

    def test_kontrola_ktora_nie_przechodzi_do_terminu_konczy_pozycje_jako_nieudana(self) -> None:
        p = self.pozycja(plan=plan(verify=[{"name": "ActiveState", "expected": "active", "settle_s": 0, "deadline_s": 30}]))
        przygotowanie = self.przygotuj_z_kolejki(p)
        # Akcja zgłasza sukces, ale usługa zaraz potem pada (stan „failed”): kontrola ocenia stan dopiero po terminie, a do tego czasu pozycja jest w toku.
        with mock.patch.object(self.akcje, "wykonaj_lokalnie", return_value={"komunikat": "Uruchomiona.", "szczegoly": {}, "skutek": "ok"}):
            self.zatwierdz(przygotowanie)
        w_toku = kn.pozycja(self.u, p["id"])
        self.assertEqual(w_toku["state"], "running")
        self.zegar_unix.przesun(31)
        k = self.akcje._kontekst()
        self.assertEqual(wn.sprawdz_pozycje(self.u, k, w_toku, self.zegar_unix()), "failed")
        po = kn.pozycja(self.u, p["id"])
        self.assertEqual(po["state"], "failed")
        self.assertIn("ActiveState: oczekiwano „active”, jest „failed”", po["run"]["failure"])
        weryfikacja = self.zdarzenia("weryfikacja")[-1]
        self.assertEqual((weryfikacja["wynik"], weryfikacja["kolejka"]), ("blad", p["id"]))

    def test_czas_ustalenia_odracza_ocene_do_watku_a_potem_pozycja_jest_zweryfikowana(self) -> None:
        p = self.pozycja(plan=plan(verify=[{"name": "ActiveState", "expected": "active", "settle_s": 60, "deadline_s": 180}]))
        wynik = self.zatwierdz(self.przygotuj_z_kolejki(p))
        self.assertEqual(wynik["skutek"], "ok")
        w_toku = kn.pozycja(self.u, p["id"])
        self.assertEqual(w_toku["state"], "running")
        self.assertEqual(w_toku["run"]["checks"][0]["ok"], True)  # kontrole zapisane w trakcie oczekiwania
        k = self.akcje._kontekst()
        self.zegar_unix.przesun(30)
        self.assertEqual(wn.sprawdz_pozycje(self.u, k, kn.pozycja(self.u, p["id"]), self.zegar_unix()), "trwa")
        self.assertEqual(kn.pozycja(self.u, p["id"])["state"], "running")
        self.zegar_unix.przesun(31)
        self.assertEqual(wn.sprawdz_pozycje(self.u, k, kn.pozycja(self.u, p["id"]), self.zegar_unix()), "verified")
        self.assertEqual(kn.pozycja(self.u, p["id"])["state"], "verified")

    def test_blad_weryfikatora_nie_unieważnia_wykonanej_naprawy(self) -> None:
        p = self.pozycja()
        przygotowanie = self.przygotuj_z_kolejki(p)
        with mock.patch.object(wn, "sprawdz_pozycje", side_effect=OSError("odczyt")):
            wynik = self.zatwierdz(przygotowanie)
        self.assertTrue(wynik["ok"])
        self.assertEqual(kn.pozycja(self.u, p["id"])["state"], "running")


class TestPoleceniaPodpisanegoZPozycja(PodstawaKolejkiAkcji):
    def odbiorca(self) -> tuple[Akcje, Uwierzytelnianie]:
        # Własny katalog wyjścia: kolejka odbiorcy leży w jego danych, a nie w danych serwera akcji.
        ustawienia = ustawienia_probne(
            self.katalog, serwer="danaco-server", serwer_akcji="danaco-nexus", katalog_stanu=str(self.katalog / "stan-odbiorcy"),
            repair_queue={"enabled": True}, wyjscie=str(self.katalog / "wyjscie-odbiorcy"),
        )
        uw = Uwierzytelnianie(ustawienia, self.zegar, self.zegar_unix)
        akcje = Akcje(ustawienia, uw, FalszywiSasiedzi(), wykonawca=self.wykonawca, sciezka_zrzutu_pamieci=str(self.katalog / "drop_odbiorcy"))
        akcje.zegar_unix = self.zegar_unix
        return akcje, uw

    def test_odbiorca_przyjmuje_zatwierdzenie_tylko_gotowej_pozycji_swojej_kolejki(self) -> None:
        akcje, _ = self.odbiorca()
        (p,) = kn.uzgodnij(akcje.ustawienia, [propozycja(server="danaco-server")], {"service_start"}, self.teraz()).nowe
        tresc, podpis = self.uw.podpisz({"akcja": zu.URUCHOM, "cel": CEL, "tryb": "wykonaj", "kolejka": p["id"], "zatwierdzil": "sesja", "tryb_zatwierdzenia": "bulk"})
        wynik = akcje.wykonaj_podpisane(tresc, podpis, "10.77.0.2")
        self.assertTrue(wynik["ok"])
        po = kn.pozycja(akcje.ustawienia, p["id"])
        self.assertEqual((po["state"], po["approval"]["by"], po["approval"]["mode"]), ("verified", "sesja", "bulk"))
        zlecenie = [w for w in self.zdarzenia("wykonanie") if w.get("kolejka") == p["id"]]
        self.assertEqual(zlecenie[-1]["zlecenie"], "zlecenie:danaco-nexus")

    def test_polecenie_podpisane_nie_zatwierdza_pozycji_ktora_nie_jest_gotowa_ani_cudzej_akcji(self) -> None:
        akcje, _ = self.odbiorca()
        (p,) = kn.uzgodnij(akcje.ustawienia, [propozycja(server="danaco-server")], {"service_start"}, self.teraz()).nowe
        kn.odrzuc(akcje.ustawienia, p["id"], self.teraz())
        for pola, kod in (
            ({"akcja": zu.URUCHOM, "kolejka": p["id"]}, "cel-zmienil-sie"),
            ({"akcja": zu.URUCHOM, "kolejka": "rep-20260101000000-deadbeef"}, "cel-zmienil-sie"),
            ({"akcja": zu.URUCHOM, "kolejka": "zle"}, "zle-zadanie"),
            ({"akcja": "repair-dismiss", "kolejka": p["id"], "cel": {"kolejka": p["id"]}}, "zle-zadanie"),
        ):
            with self.subTest(pola=pola):
                tresc, podpis = self.uw.podpisz({"cel": CEL, "tryb": "wykonaj", "zatwierdzil": "sesja", **pola})
                self.assertEqual(self.kod_bledu(akcje.wykonaj_podpisane, tresc, podpis, "10.77.0.2"), kod)
        self.assertFalse([c for c in self.polecenia if c[:2] == ["systemctl", "start"]])

    def test_odbiorca_nie_zatwierdza_bez_danych_zatwierdzenia(self) -> None:
        akcje, _ = self.odbiorca()
        (p,) = kn.uzgodnij(akcje.ustawienia, [propozycja(server="danaco-server")], {"service_start"}, self.teraz()).nowe
        tresc, podpis = self.uw.podpisz({"akcja": zu.URUCHOM, "cel": CEL, "tryb": "wykonaj", "kolejka": p["id"], "tryb_zatwierdzenia": "x", "zatwierdzil": "s"})
        self.assertEqual(self.kod_bledu(akcje.wykonaj_podpisane, tresc, podpis, "10.77.0.2"), "zle-zadanie")
        tresc, podpis = self.uw.podpisz({"akcja": zu.URUCHOM, "cel": CEL, "tryb": "wykonaj", "kolejka": p["id"]})
        self.assertEqual(self.kod_bledu(akcje.wykonaj_podpisane, tresc, podpis, "10.77.0.2"), "zle-zadanie")
        self.assertEqual(kn.pozycja(akcje.ustawienia, p["id"])["state"], "ready")

    def test_przygotowanie_polecenia_podpisanego_z_pozycja_nie_wymaga_danych_zatwierdzenia_i_niczego_nie_zmienia(self) -> None:
        """Serwer akcji wysyła przy przygotowaniu tylko `kolejka` (zatwierdza dopiero wykonanie); odbiorca zwraca opis z pozycji i nie rusza jej stanu."""
        akcje, _ = self.odbiorca()
        (p,) = kn.uzgodnij(akcje.ustawienia, [propozycja(server="danaco-server")], {"service_start"}, self.teraz()).nowe
        tresc, podpis = self.uw.podpisz({"akcja": zu.URUCHOM, "cel": CEL, "tryb": "przygotuj", "kolejka": p["id"]})
        wynik = akcje.wykonaj_podpisane(tresc, podpis, "10.77.0.2")
        self.assertTrue(wynik["ok"])
        self.assertEqual(wynik["pozycja"]["id"], p["id"])
        self.assertEqual(kn.pozycja(akcje.ustawienia, p["id"])["state"], "ready")
        self.assertFalse([c for c in self.polecenia if c[:2] == ["systemctl", "start"]])

    def test_serwer_akcji_przekazuje_pozycje_poleceniem_z_danymi_zatwierdzenia(self) -> None:
        self.sasiedzi.odpowiedzi = [
            {"ok": True, "opis": "Uruchomić usługę?", "skutek": "", "ostrzezenia": [], "ryzyko": "niskie", "ryzyko_opis": "x", "odwracalne": "tak", "cofniecie": "", "szczegoly": [],
             "pozycja": {"id": "rep-20260921141320-deadbeef", "name": "Uruchom usługę", "problem": "p", "plan": {}}},
            {"ok": True, "komunikat": "Usługa uruchomiona.", "szczegoly": {}, "skutek": "ok"},
        ]
        id_zdalnej = "rep-20260921141320-deadbeef"
        przygotowanie = self.akcje.przygotuj({"serwer": "danaco-server", "akcja": zu.URUCHOM, "cel": CEL, "queue_id": id_zdalnej}, "10.0.0.1")
        self.assertEqual(przygotowanie["pozycja"]["id"], id_zdalnej)
        self.assertEqual(self.sasiedzi.wyslane[0][1]["kolejka"], id_zdalnej)
        wynik = self.akcje.wykonaj({"token": przygotowanie["token"], "tryb": "bulk"}, "10.0.0.1", zalogowany=True, zatwierdzil="klucz „laptop”")
        self.assertEqual(wynik["skutek"], "ok")
        tresc = self.sasiedzi.wyslane[1][1]
        self.assertEqual((tresc["kolejka"], tresc["zatwierdzil"], tresc["tryb_zatwierdzenia"]), (id_zdalnej, "klucz „laptop”", "bulk"))
        wpis = self.zdarzenia("wykonanie")[-1]
        self.assertEqual((wpis["kolejka"], wpis["serwer"]), (id_zdalnej, "danaco-server"))


class TestOdrzucenia(PodstawaKolejkiAkcji):
    def test_odrzucenie_przez_okno_potwierdzenia(self) -> None:
        p = self.pozycja()
        przygotowanie = self.akcje.przygotuj({"serwer": "danaco-nexus", "akcja": kna.ODRZUC, "cel": {"kolejka": p["id"]}}, "10.0.0.1")
        self.assertEqual((przygotowanie["ryzyko"], przygotowanie["odwracalne"]), ("niskie", "tak"))
        self.assertIn("Odrzucić naprawę „Uruchom usługę”", przygotowanie["opis"])
        wynik = self.akcje.wykonaj({"token": przygotowanie["token"]}, "10.0.0.1", zalogowany=True)
        self.assertIn("odrzucona", wynik["komunikat"])
        po = kn.pozycja(self.u, p["id"])
        self.assertEqual((po["state"], po["withdrawn_reason"]), ("withdrawn", "odrzucona"))
        self.assertEqual(self.zdarzenia("wykonanie")[-1]["akcja"], kna.ODRZUC)
        self.assertEqual(self.zdarzenia("naprawa-wycofana")[-1]["powod"], "odrzucona")

    def test_odrzucenie_zatwierdzonej_albo_nieistniejacej_jest_odmowa(self) -> None:
        p = self.pozycja()
        kn.zatwierdz(self.u, p["id"], p["server"], p["action"], p["target"], "x", "single", self.teraz(), "z")
        for cel in ({"kolejka": p["id"]}, {"kolejka": "rep-20260101000000-deadbeef"}):
            with self.assertRaises(BladAkcji) as kontekst:
                self.akcje.przygotuj({"serwer": "danaco-nexus", "akcja": kna.ODRZUC, "cel": cel}, "10.0.0.1")
            self.assertEqual(kontekst.exception.kod, "cel-zmienil-sie")

    def test_cele_akcji_kolejki_sa_walidowane(self) -> None:
        for akcja, cel in (
            (kna.ODRZUC, {}), (kna.ODRZUC, {"kolejka": "x"}), (kna.ODRZUC, {"kolejka": "rep-20260921141320-deadbeef", "inne": 1}), (kna.COFNIJ, None),
            (kna.PRZELACZ, {"przygotowawca": "service_start"}), (kna.PRZELACZ, {"przygotowawca": "nie-ma", "wlaczony": True}), (kna.PRZELACZ, {"przygotowawca": "service_start", "wlaczony": "tak"}),
        ):
            with self.subTest(akcja=akcja, cel=cel):
                self.assertEqual(self.kod_bledu(self.akcje.przygotuj, {"serwer": "danaco-nexus", "akcja": akcja, "cel": cel}, "10.0.0.1"), "zle-zadanie")


class TestCofniecia(PodstawaKolejkiAkcji):
    def zweryfikowana(self) -> dict[str, Any]:
        p = self.pozycja()
        self.zatwierdz(self.przygotuj_z_kolejki(p))
        self.assertEqual(kn.pozycja(self.u, p["id"])["state"], "verified")
        return p

    def cofnij(self, p: dict[str, Any]) -> dict[str, Any]:
        przygotowanie = self.akcje.przygotuj({"serwer": p["server"], "akcja": kna.COFNIJ, "cel": {"kolejka": p["id"]}}, "10.0.0.1")
        return self.akcje.wykonaj({"token": przygotowanie["token"]}, "10.0.0.1", zalogowany=True)

    def test_cofniecie_wykonuje_akcje_cofajaca_sprawdza_skutek_i_oznacza_pozycje_jako_cofnieta(self) -> None:
        p = self.zweryfikowana()
        przygotowanie = self.akcje.przygotuj({"serwer": p["server"], "akcja": kna.COFNIJ, "cel": {"kolejka": p["id"]}}, "10.0.0.1")
        self.assertIn("Cofnąć naprawę „Uruchom usługę”", przygotowanie["opis"])
        self.assertIn("Zatrzymanie usługi.", przygotowanie["ostrzezenia"][0])
        wynik = self.akcje.wykonaj({"token": przygotowanie["token"]}, "10.0.0.1", zalogowany=True)
        self.assertEqual(wynik["skutek"], "ok")
        po = kn.pozycja(self.u, p["id"])
        self.assertEqual((po["state"], po["undo_run"]["ok"]), ("reverted", True))
        self.assertEqual(self.systemd.jednostki[JEDNOSTKA]["ActiveState"], "inactive")
        self.assertIn(["systemctl", "stop", JEDNOSTKA], self.polecenia)
        self.assertEqual(self.weryfikator.wywolania[-1], zu.ZATRZYMAJ)
        zdarzenie = self.zdarzenia("cofniecie")[-1]
        self.assertEqual((zdarzenie["kolejka"], zdarzenie["wynik"], zdarzenie["akcja_cofajaca"]), (p["id"], "ok", zu.ZATRZYMAJ))

    def test_cofniecie_ktorego_skutek_nie_przechodzi_nie_oznacza_pozycji_jako_cofnietej(self) -> None:
        p = self.zweryfikowana()

        def nie_zatrzymuje(argv: list[str], czas_s: float) -> tuple[int, str]:
            if argv[:2] == ["systemctl", "stop"]:
                return 0, ""
            return self.systemd(argv, czas_s)
        self.akcje.wykonawca = nie_zatrzymuje
        with self.assertRaises(BladAkcji) as kontekst:
            self.cofnij(p)
        self.assertEqual(kontekst.exception.kod, "blad-wykonania")
        po = kn.pozycja(self.u, p["id"])
        self.assertEqual((po["state"], po["undo_run"]["ok"]), ("verified", False))
        self.assertEqual(self.zdarzenia("cofniecie")[-1]["wynik"], "blad")
        # Nieudane cofnięcie można ponowić.
        self.assertIsNone(kn.mozna_cofnac(po))

    def test_cofniecie_dwukrotne_i_brak_cofniecia_sa_odmowa(self) -> None:
        p = self.zweryfikowana()
        self.cofnij(p)
        with self.assertRaises(BladAkcji) as kontekst:
            self.akcje.przygotuj({"serwer": p["server"], "akcja": kna.COFNIJ, "cel": {"kolejka": p["id"]}}, "10.0.0.1")
        self.assertEqual(kontekst.exception.kod, "cel-niedozwolony")
        self.systemd.dodaj("danaco-z.service", ActiveState="failed", SubState="failed")
        bez = self.pozycja(jednostka="danaco-z.service", plan=plan(undo=None, undo_reason="restart nie zmienia konfiguracji"))
        self.zatwierdz(self.przygotuj_z_kolejki(bez))
        with self.assertRaises(BladAkcji) as brak:
            self.akcje.przygotuj({"serwer": bez["server"], "akcja": kna.COFNIJ, "cel": {"kolejka": bez["id"]}}, "10.0.0.1")
        self.assertIn("restart nie zmienia konfiguracji", brak.exception.komunikat)

    def test_cofnac_mozna_tylko_zweryfikowana_albo_nieudana(self) -> None:
        p = self.pozycja()
        with self.assertRaises(BladAkcji) as kontekst:
            self.akcje.przygotuj({"serwer": p["server"], "akcja": kna.COFNIJ, "cel": {"kolejka": p["id"]}}, "10.0.0.1")
        self.assertEqual(kontekst.exception.kod, "cel-niedozwolony")

    def test_cofniecie_nieudanej_naprawy_jest_mozliwe(self) -> None:
        p = self.pozycja()
        przygotowanie = self.przygotuj_z_kolejki(p)
        self.systemd.po_starcie = {"ActiveState": "active", "SubState": "running"}
        with mock.patch.object(self.akcje, "wykonaj_lokalnie", return_value={"komunikat": "Uruchomiona.", "szczegoly": {}, "skutek": "ok"}):
            self.zatwierdz(przygotowanie)
        kn.zakoncz(self.u, p["id"], False, [], "Kontrola nie przeszła.", self.teraz())
        self.systemd.jednostki[JEDNOSTKA].update(ActiveState="active", SubState="running")
        self.cofnij(p)
        self.assertEqual(kn.pozycja(self.u, p["id"])["state"], "reverted")

    def pozycja_z_celem_cofniecia_z_przebiegu(self) -> dict[str, Any]:
        """Naprawa, której cofnięcie wskazuje zapis przebiegu (cel znany dopiero po wykonaniu): pole `jednostka` odczytu bazowego zastępuje tu numer przebiegu."""
        cofniecie = {"action": zu.ZATRZYMAJ, "target": {}, "target_from_baseline": "jednostka", "description": "Zatrzymanie z zapisu przebiegu.", "risk": "niskie", "risk_reason": "r"}
        return self.pozycja(plan=plan(undo=cofniecie))

    def test_cofniecie_bierze_cel_z_odczytu_bazowego_zapisanego_przy_wykonaniu(self) -> None:
        with mock.patch.dict(wn.BAZY_WERYFIKACJI, {zu.URUCHOM: lambda k, cel: {"jednostka": JEDNOSTKA}}):
            p = self.pozycja_z_celem_cofniecia_z_przebiegu()
            self.zatwierdz(self.przygotuj_z_kolejki(p))
        po = kn.pozycja(self.u, p["id"])
        self.assertEqual((po["state"], po["run"]["baseline"]["jednostka"]), ("verified", JEDNOSTKA))
        self.assertIsNone(kn.mozna_cofnac(po))
        self.assertEqual(self.cofnij(p)["skutek"], "ok")
        self.assertEqual(kn.pozycja(self.u, p["id"])["state"], "reverted")
        self.assertIn(["systemctl", "stop", JEDNOSTKA], self.polecenia)

    def test_cofniecie_bez_zapisu_przebiegu_jest_porazka_z_opisem_i_niczego_nie_wykonuje(self) -> None:
        p = self.pozycja_z_celem_cofniecia_z_przebiegu()
        self.zatwierdz(self.przygotuj_z_kolejki(p))
        self.assertNotIn("jednostka", kn.pozycja(self.u, p["id"])["run"]["baseline"])
        before = len(self.polecenia)
        with self.assertRaises(BladAkcji) as kontekst:
            self.cofnij(p)
        self.assertEqual(kontekst.exception.kod, "blad-wykonania")
        self.assertIn("Nie ma zapisu przebiegu", kontekst.exception.komunikat)
        po = kn.pozycja(self.u, p["id"])
        self.assertEqual((po["state"], po["undo_run"]["ok"]), ("verified", False))
        self.assertFalse([c for c in self.polecenia[before:] if c[:2] == ["systemctl", "stop"]])

    def test_odmowa_przygotowania_przy_zatwierdzaniu_wycofuje_pozycje_i_pokazuje_powod_jako_decyzje(self) -> None:
        p = self.pozycja()
        with mock.patch.object(self.akcje, "przygotuj_lokalnie", side_effect=BladAkcji("cel-niedozwolony", "Plan sprzątania jest pusty.")):
            with self.assertRaises(BladAkcji) as kontekst:
                self.przygotuj_z_kolejki(p)
        self.assertEqual(kontekst.exception.kod, "cel-niedozwolony")
        po = kn.pozycja(self.u, p["id"])
        self.assertEqual((po["state"], po["withdrawn_reason"], po["withdrawn_message"]), ("withdrawn", "cel-niedozwolony", "Plan sprzątania jest pusty."))
        self.assertEqual([d["reason"] for d in kn.decyzje(self.u)], ["Plan sprzątania jest pusty."])

    def test_blad_odczytu_przy_przygotowaniu_nie_wycofuje_pozycji(self) -> None:
        p = self.pozycja()
        with mock.patch.object(self.akcje, "przygotuj_lokalnie", side_effect=BladAkcji("blad-wykonania", "Docker nie odpowiada.")):
            with self.assertRaises(BladAkcji):
                self.przygotuj_z_kolejki(p)
        self.assertEqual(kn.pozycja(self.u, p["id"])["state"], "ready")
        self.assertEqual(kn.decyzje(self.u), [])

    def test_cofniecie_nie_moze_wywolac_akcji_kolejki(self) -> None:
        p = self.zweryfikowana()
        with kn._BLOKADA:
            magazyn = kn._wczytaj(self.u)
            magazyn["pozycje"][p["id"]]["plan"]["undo"] = {"action": "repair-dismiss", "target": {"kolejka": p["id"]}, "description": "pętla"}
            kn._zapisz(self.u, magazyn)
        with self.assertRaises(BladAkcji) as kontekst:
            self.cofnij(p)
        self.assertEqual(kontekst.exception.kod, "blad-wykonania")
        self.assertEqual(kn.pozycja(self.u, p["id"])["state"], "verified")


class TestWlacznikaPrzygotowawcy(PodstawaKolejkiAkcji):
    def test_przelaczenie_zapisuje_nadpisanie_w_danych_kolejki_a_nie_w_ustawieniach(self) -> None:
        przygotowanie = self.akcje.przygotuj({"serwer": "danaco-nexus", "akcja": kna.PRZELACZ, "cel": {"przygotowawca": "service_start", "wlaczony": False}}, "10.0.0.1")
        self.assertIn("Niczego nie wykonuje", przygotowanie["ostrzezenia"][0])
        self.assertEqual(przygotowanie["ryzyko"], "niskie")
        self.assertTrue(kn.przygotowawca_wlaczony(self.u, "service_start"))
        wynik = self.akcje.wykonaj({"token": przygotowanie["token"]}, "10.0.0.1", zalogowany=True)
        self.assertIn("wyłączone", wynik["komunikat"])
        self.assertFalse(kn.przygotowawca_wlaczony(self.u, "service_start"))
        przygotowanie = self.akcje.przygotuj({"serwer": "danaco-nexus", "akcja": kna.PRZELACZ, "cel": {"przygotowawca": "service_start", "wlaczony": True}}, "10.0.0.1")
        self.akcje.wykonaj({"token": przygotowanie["token"]}, "10.0.0.1", zalogowany=True)
        self.assertTrue(kn.przygotowawca_wlaczony(self.u, "service_start"))
        self.assertEqual(self.zdarzenia("wykonanie")[-1]["cel"], {"przygotowawca": "service_start", "wlaczony": True})

    def test_wylaczenie_przygotowawcy_niczego_nie_wykonuje(self) -> None:
        przygotowanie = self.akcje.przygotuj({"serwer": "danaco-nexus", "akcja": kna.PRZELACZ, "cel": {"przygotowawca": "task_retry", "wlaczony": False}}, "10.0.0.1")
        self.akcje.wykonaj({"token": przygotowanie["token"]}, "10.0.0.1", zalogowany=True)
        self.assertFalse([c for c in self.polecenia if c[1:2] in (["start"], ["restart"], ["stop"])])

    def test_akcje_kolejki_na_drugim_serwerze_ida_poleceniem_podpisanym(self) -> None:
        self.sasiedzi.odpowiedzi = [
            {"ok": True, "opis": "Wyłączyć?", "skutek": "", "ostrzezenia": [], "ryzyko": "niskie", "ryzyko_opis": "x", "odwracalne": "tak", "cofniecie": "", "szczegoly": []},
            {"ok": True, "komunikat": "Wyłączone.", "szczegoly": {}},
        ]
        przygotowanie = self.akcje.przygotuj({"serwer": "danaco-server", "akcja": kna.PRZELACZ, "cel": {"przygotowawca": "service_start", "wlaczony": False}}, "10.0.0.1")
        self.akcje.wykonaj({"token": przygotowanie["token"]}, "10.0.0.1", zalogowany=True)
        self.assertEqual([w[1]["akcja"] for w in self.sasiedzi.wyslane], [kna.PRZELACZ, kna.PRZELACZ])
        self.assertTrue(kn.przygotowawca_wlaczony(self.u, "service_start"), "lokalny przełącznik nie zmienia się przy akcji na drugim serwerze")


if __name__ == "__main__":
    unittest.main()
