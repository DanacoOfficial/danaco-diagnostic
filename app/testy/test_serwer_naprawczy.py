"""Serwer naprawczy w plikach startowych i w działaniu: danaco-server przyjmuje hasło, wykonuje własne naprawy lokalnie,
zleca naprawy pozostałym serwerom i widzi je wszystkie według tej samej konfiguracji co danaco-nexus."""

import dataclasses
import json
import time
import unittest
from unittest import mock
from pathlib import Path

from danaco_diagnostic import repair_queue, repair_verification, ustawienia
from danaco_diagnostic.uwierzytelnianie import BladAkcji, Uwierzytelnianie

from .podstawa import HASLO_PROBNE, PrzypadekZKatalogiem, zapisz_klucz, zapisz_modul_hasla
from .test_usluga import PodstawaUslugi, wolny_port

APLIKACJA = Path(__file__).resolve().parents[1]
KATALOG_KONFIGURACJI = APLIKACJA.parent / "diagnostic-config"
SERWER_NAPRAWCZY = "danaco-server"
AKCJA = "zwolnij-pamiec-podreczna"
SERWERY_DANACO = {"danaco-nexus", "danaco-server", "danaco-system", "danaco-web", "danaco-data"}
MODUL_HASLA_SERWERA = Path("/danaco-server/danaco-config/danaco-server-config/guards/haslo.py")


def pliki_startowe() -> dict[str, dict]:
    """Zawartość wszystkich plików `ustawienia-<nazwa>.json` pod kluczem `<nazwa>`."""
    return {
        plik.stem.removeprefix("ustawienia-"): json.loads(plik.read_text(encoding="utf-8"))
        for plik in sorted(KATALOG_KONFIGURACJI.glob("ustawienia-*.json"))
    }


def pliki_serwerow() -> dict[str, dict]:
    return {nazwa: dane for nazwa, dane in pliki_startowe().items() if nazwa != "nowy-serwer"}


class TestPlikowStartowychSerwerow(PrzypadekZKatalogiem):
    def test_kazdy_serwer_danaco_ma_plik_startowy_o_swojej_nazwie(self) -> None:
        serwery = pliki_serwerow()
        self.assertEqual(set(serwery), SERWERY_DANACO)
        for nazwa, dane in serwery.items():
            self.assertEqual(dane["serwer"], nazwa)

    def test_wszystkie_pliki_wskazuja_jeden_serwer_naprawczy(self) -> None:
        wskazane = {nazwa: dane["serwer_akcji"] for nazwa, dane in pliki_startowe().items()}
        self.assertEqual(set(wskazane.values()), {SERWER_NAPRAWCZY}, wskazane)

    def test_modul_hasla_ma_tylko_serwer_naprawczy(self) -> None:
        z_modulem = {nazwa for nazwa, dane in pliki_startowe().items() if dane["haslo_modul"] is not None}
        self.assertEqual(z_modulem, {SERWER_NAPRAWCZY})

    def test_serwer_naprawczy_widzi_wszystkie_pozostale_serwery(self) -> None:
        serwery = pliki_serwerow()
        sasiedzi = {s["serwer"]: s for s in serwery[SERWER_NAPRAWCZY]["sasiedzi"]}
        self.assertEqual(set(sasiedzi), SERWERY_DANACO - {SERWER_NAPRAWCZY})
        for nazwa, sasiad in sasiedzi.items():
            self.assertEqual(sasiad["ssh"], nazwa)
            self.assertTrue(sasiad["ssh_konto"], nazwa)
            if not sasiad.get("wylaczony"):
                self.assertEqual(sasiad["ssh_konto"], "danaco-diagnostic-remote", "konto techniczne automatu panelu (ekran Dostępy)")

    def test_sasiedzi_serwera_naprawczego_maja_te_same_wpisy_co_na_danaco_nexus(self) -> None:
        serwery = pliki_serwerow()
        u_nexusa = {s["serwer"]: s for s in serwery["danaco-nexus"]["sasiedzi"]}
        u_serwera = {s["serwer"]: s for s in serwery[SERWER_NAPRAWCZY]["sasiedzi"]}
        for nazwa in SERWERY_DANACO - {SERWER_NAPRAWCZY, "danaco-nexus"}:
            self.assertEqual(u_serwera[nazwa], u_nexusa[nazwa], nazwa)

    def test_plik_serwera_naprawczego_przyjmuje_hasla_i_wydaje_polecenia(self) -> None:
        z_pliku = ustawienia.wczytaj(KATALOG_KONFIGURACJI / f"ustawienia-{SERWER_NAPRAWCZY}.json")
        self.assertTrue(z_pliku.serwer_wydaje_polecenia)
        self.assertEqual(z_pliku.haslo_modul, MODUL_HASLA_SERWERA)
        modul = zapisz_modul_hasla(self.katalog)
        zapisz_klucz(self.katalog)
        z_modulem = dataclasses.replace(z_pliku, haslo_modul=modul, klucz_serwerow=self.katalog / "klucz")
        self.assertEqual(Uwierzytelnianie(z_modulem).dostepnosc(), (True, None, None))

    def test_pozostale_serwery_przyjmuja_polecenia_od_serwera_naprawczego(self) -> None:
        for nazwa in SERWERY_DANACO - {SERWER_NAPRAWCZY}:
            with self.subTest(nazwa):
                u = ustawienia.wczytaj(KATALOG_KONFIGURACJI / f"ustawienia-{nazwa}.json")
                self.assertFalse(u.serwer_wydaje_polecenia)
                mozliwe, powod, _ = Uwierzytelnianie(u).dostepnosc()
                self.assertFalse(mozliwe)
                self.assertIn(SERWER_NAPRAWCZY, powod)


class TestNaprawNaDanacoServer(PodstawaUslugi):
    """Dwie usługi na localhost: danaco-server jako serwer naprawczy i danaco-nexus jako serwer, któremu zleca podpisane polecenia."""

    def setUp(self) -> None:
        super().setUp()
        zapisz_klucz(self.katalog)
        modul = zapisz_modul_hasla(self.katalog)
        self.port_serwera, self.port_nexusa = wolny_port(), wolny_port()
        self.serwer = self.nowa(
            "serwer", self.port_serwera, serwer="danaco-server", serwer_akcji="danaco-server", haslo_modul=str(modul),
            sasiedzi=[{"serwer": "danaco-nexus", "adresy": [f"http://127.0.0.1:{self.port_nexusa}"]}],
        )
        self.nexus = self.nowa(
            "nexus", self.port_nexusa, serwer="danaco-nexus", serwer_akcji="danaco-server",
            sasiedzi=[{"serwer": "danaco-server", "adresy": [f"http://127.0.0.1:{self.port_serwera}"]}],
        )
        self.serwer.akcje.sciezka_zrzutu_pamieci = str(self.katalog / "zrzut_serwera")
        self.nexus.akcje.sciezka_zrzutu_pamieci = str(self.katalog / "zrzut_nexusa")
        self.nexus.start()
        self.serwer.start()

    def zdrowie(self, port: int) -> dict:
        status, _, tresc = self.pobierz(port, "/api/zdrowie")
        self.assertEqual(status, 200)
        return json.loads(tresc)

    def test_zdrowie_serwera_naprawczego_podaje_mozliwe_naprawy(self) -> None:
        zdrowie = self.zdrowie(self.port_serwera)
        self.assertEqual((zdrowie["serwer"], zdrowie["akcje_mozliwe"], zdrowie["akcje_powod"]), ("danaco-server", True, None))

    def test_zdrowie_drugiego_serwera_wskazuje_serwer_naprawczy(self) -> None:
        zdrowie = self.zdrowie(self.port_nexusa)
        self.assertFalse(zdrowie["akcje_mozliwe"])
        self.assertIn("danaco-server", zdrowie["akcje_powod"])

    def test_naprawa_wlasnego_serwera_wykonuje_sie_lokalnie(self) -> None:
        przygotowanie = self.serwer.akcje.przygotuj({"serwer": "danaco-server", "akcja": "zwolnij-pamiec-podreczna", "cel": {}}, "127.0.0.1")
        wynik = self.serwer.akcje.wykonaj({"token": przygotowanie["token"], "haslo": HASLO_PROBNE}, "127.0.0.1")
        self.assertIn("Pamięć podręczna została zwolniona", wynik["komunikat"])
        self.assertEqual((self.katalog / "zrzut_serwera").read_text(encoding="ascii"), "3\n")
        self.assertFalse((self.katalog / "zrzut_nexusa").exists())

    def test_naprawa_innego_serwera_idzie_podpisanym_poleceniem(self) -> None:
        przygotowanie = self.serwer.akcje.przygotuj({"serwer": "danaco-nexus", "akcja": "zwolnij-pamiec-podreczna", "cel": {}}, "127.0.0.1")
        self.assertIn("serwerze danaco-nexus", przygotowanie["opis"])
        wynik = self.serwer.akcje.wykonaj({"token": przygotowanie["token"], "haslo": HASLO_PROBNE}, "127.0.0.1")
        self.assertIn("Pamięć podręczna została zwolniona", wynik["komunikat"])
        self.assertEqual((self.katalog / "zrzut_nexusa").read_text(encoding="ascii"), "3\n")
        self.assertFalse((self.katalog / "zrzut_serwera").exists())

    def test_drugi_serwer_nie_przyjmuje_hasla_ani_polecen_od_strony(self) -> None:
        with self.assertRaises(Exception) as kontekst:
            self.nexus.akcje.przygotuj({"serwer": "danaco-nexus", "akcja": "zwolnij-pamiec-podreczna", "cel": {}}, "127.0.0.1")
        self.assertEqual(kontekst.exception.kod, "akcje-niedostepne")


class TestZatwierdzeniaPozycjiKolejkiPrzezDwieUslugi(PodstawaUslugi):
    """Naprawa z kolejki serwera danaco-nexus zatwierdzona na serwerze naprawczym danaco-server: przygotuj (z `queue_id`) → token → wykonaj; polecenie podpisane
    trafia do kolejki serwera nexus, który zmienia stan pozycji i sprawdza skutek (wykonanie akcji i weryfikator są mockami, reszta to prawdziwe usługi na localhost)."""

    def setUp(self) -> None:
        super().setUp()
        zapisz_klucz(self.katalog)
        modul = zapisz_modul_hasla(self.katalog)
        port_serwera, port_nexusa = wolny_port(), wolny_port()
        self.serwer = self.nowa(
            "serwer", port_serwera, serwer="danaco-server", serwer_akcji="danaco-server", haslo_modul=str(modul), repair_queue={"enabled": True},
            sasiedzi=[{"serwer": "danaco-nexus", "adresy": [f"http://127.0.0.1:{port_nexusa}"]}],
        )
        self.nexus = self.nowa(
            "nexus", port_nexusa, serwer="danaco-nexus", serwer_akcji="danaco-server", repair_queue={"enabled": True},
            sasiedzi=[{"serwer": "danaco-server", "adresy": [f"http://127.0.0.1:{port_serwera}"]}],
        )
        self.serwer.akcje.sciezka_zrzutu_pamieci = str(self.katalog / "zrzut_serwera")
        self.nexus.akcje.sciezka_zrzutu_pamieci = str(self.katalog / "zrzut_nexusa")
        self.nexus.start()
        self.serwer.start()

    def pozycja_nexusa(self) -> dict:
        plan = {
            "command": "echo 3 > /proc/sys/vm/drop_caches", "preconditions": [], "verify": [{"name": "pamięć podręczna", "expected": "zwolniona", "settle_s": 0, "deadline_s": 0}],
            "undo": None, "undo_reason": "Pamięć podręczna sama się odbuduje.", "risk": "niskie", "risk_reason": "Nic nie ginie.",
        }
        propozycja = repair_queue.Propozycja(
            preparer="test_probny", server="danaco-nexus", action=AKCJA, target={}, name="Zwolnij pamięć podręczną", problem="Pamięć podręczna jest duża.", kind="pamiec", plan=plan, cause="x",
        )
        (nowa,) = repair_queue.uzgodnij(self.nexus.ustawienia, [propozycja], {"test_probny"}, time.time(), set()).nowe
        return nowa

    def zatwierdz(self, p: dict, skutek_potwierdzony: bool, **dodatki: object) -> dict:
        """Wykonanie jest prawdziwe (zapis do pliku zamiast `drop_caches`); weryfikator akcji jest mockiem z zadanym wynikiem."""
        kontrola = repair_verification.Kontrola("pamięć podręczna", "zwolniona", "zwolniona" if skutek_potwierdzony else "bez zmian", skutek_potwierdzony)
        weryfikator = lambda k, przebieg: repair_verification.WynikWeryfikacji(skutek_potwierdzony, [kontrola])  # noqa: E731
        with mock.patch.dict(repair_verification.REJESTR_WERYFIKATOROW, {AKCJA: weryfikator}):
            przygotowanie = self.serwer.akcje.przygotuj({"serwer": "danaco-nexus", "akcja": AKCJA, "cel": {}, "queue_id": p["id"]}, "127.0.0.1")
            return self.serwer.akcje.wykonaj({"token": przygotowanie["token"], "haslo": HASLO_PROBNE, **dodatki}, "127.0.0.1")

    def test_zatwierdzenie_na_serwerze_naprawczym_zmienia_kolejke_drugiego_serwera_i_weryfikuje_skutek(self) -> None:
        p = self.pozycja_nexusa()
        wynik = self.zatwierdz(p, True, tryb="bulk")
        self.assertTrue(wynik["ok"])
        self.assertEqual((self.katalog / "zrzut_nexusa").read_text(encoding="ascii"), "3\n", "naprawa wykonała się na serwerze, którego dotyczy pozycja")
        self.assertFalse((self.katalog / "zrzut_serwera").exists())
        pozycja = repair_queue.pozycja(self.nexus.ustawienia, p["id"])
        self.assertEqual(pozycja["state"], repair_queue.VERIFIED)
        self.assertEqual((pozycja["approval"]["mode"], pozycja["run"]["checks"][0]["ok"]), ("bulk", True))
        self.assertIn("hasł", pozycja["approval"]["by"])
        self.assertEqual(repair_queue.pozycje(self.serwer.ustawienia), [], "kolejka serwera naprawczego zostaje pusta: pozycja należy do serwera, na którym powstał problem")

    def test_naprawa_bez_potwierdzonego_skutku_konczy_pozycje_drugiego_serwera_jako_nieudana(self) -> None:
        p = self.pozycja_nexusa()
        self.zatwierdz(p, False)
        pozycja = repair_queue.pozycja(self.nexus.ustawienia, p["id"])
        self.assertEqual(pozycja["state"], repair_queue.FAILED)
        self.assertFalse(pozycja["run"]["checks"][0]["ok"])

    def test_pozycja_nieznana_nie_przechodzi_przygotowania_na_drugim_serwerze(self) -> None:
        self.pozycja_nexusa()
        with self.assertRaises(BladAkcji) as kontekst:
            self.serwer.akcje.przygotuj({"serwer": "danaco-nexus", "akcja": AKCJA, "cel": {}, "queue_id": "rep-20260101000000-deadbeef"}, "127.0.0.1")
        self.assertIn(kontekst.exception.kod, ("cel-niedozwolony", "cel-zmienil-sie"))

    def test_pozycja_dotyczaca_innej_akcji_nie_przechodzi_przygotowania(self) -> None:
        p = self.pozycja_nexusa()
        with self.assertRaises(BladAkcji) as kontekst:
            self.serwer.akcje.przygotuj({"serwer": "danaco-nexus", "akcja": "sprawdz-dostep", "cel": {}, "queue_id": p["id"]}, "127.0.0.1")
        self.assertIn(kontekst.exception.kod, ("zle-zadanie", "cel-zmienil-sie"))


if __name__ == "__main__":
    unittest.main()
