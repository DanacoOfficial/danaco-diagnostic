# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import hashlib
import json
import socketserver
import struct
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Any
from unittest import mock
from urllib.parse import parse_qs, unquote, urlsplit

from danaco_diagnostic import containers
from danaco_diagnostic import containers_actions as ka
from danaco_diagnostic.actions import Akcje
from danaco_diagnostic.context import Kontekst
from danaco_diagnostic.authentication import BladAkcji

from .base import ustawienia_probne
from .management_helpers import PodstawaZarzadzania


def ramka(rodzaj: int, tekst: str) -> bytes:
    dane = tekst.encode()
    return bytes([rodzaj, 0, 0, 0]) + struct.pack(">I", len(dane)) + dane


class FalszywyDocker:
    """Serwer HTTP na gnieździe uniksowym, który odpowiada jak demon Dockera na kilka potrzebnych punktów API."""

    def __init__(self, katalog: Path) -> None:
        self.sciezka = str(katalog / "docker.sock")
        self.kontenery: dict[str, dict[str, Any]] = {}
        self.zadania: list[tuple[str, str]] = []
        self.kod_zmiany = 204
        self.zostaw_po_usunieciu = False
        self.autousuwanie = False
        self.dziennik: dict[str, bytes] = {}
        # O ile rośnie `RestartCount` kontenera przy każdym starcie albo restarcie (kontener w pętli restartów).
        self.przyrost_restartow = 0
        falszywy = self

        class Obsluga(BaseHTTPRequestHandler):
            def log_message(self, *_: Any) -> None:
                return

            def odpowiedz(self, status: int, tresc: bytes = b"") -> None:
                self.send_response(status)
                self.send_header("Content-Length", str(len(tresc)))
                self.end_headers()
                self.wfile.write(tresc)

            def _rozbierz(self) -> tuple[str, list[str], dict[str, list[str]]]:
                adres = urlsplit(self.path)
                return adres.path, [unquote(c) for c in adres.path.strip("/").split("/")], parse_qs(adres.query)

            def do_GET(self) -> None:
                falszywy.zadania.append(("GET", self.path))
                sciezka, czesci, zapytanie = self._rozbierz()
                if sciezka == "/containers/json" and "filters" not in zapytanie:
                    return self.odpowiedz(200, json.dumps([{"Id": k["Id"], "Names": ["/" + n]} for n, k in falszywy.kontenery.items()]).encode())
                if sciezka == "/containers/json":
                    filtry = json.loads(zapytanie["filters"][0])
                    projekt = filtry["label"][0].split("=", 1)[1]
                    wynik = [{"Names": ["/" + n]} for n, k in falszywy.kontenery.items() if k["Config"]["Labels"].get("com.docker.compose.project") == projekt and k["State"]["Running"]]
                    return self.odpowiedz(200, json.dumps(wynik).encode())
                nazwa = falszywy.rozwiaz(czesci[1])
                if nazwa is None:
                    return self.odpowiedz(404, b'{"message":"No such container"}')
                if czesci[2] == "json":
                    return self.odpowiedz(200, json.dumps(falszywy.kontenery[nazwa]).encode())
                return self.odpowiedz(200, falszywy.dziennik.get(nazwa, b""))

            def do_POST(self) -> None:
                falszywy.zadania.append(("POST", self.path))
                _, czesci, _ = self._rozbierz()
                nazwa, polecenie = falszywy.rozwiaz(czesci[1]), czesci[2]
                if nazwa is None:
                    return self.odpowiedz(404, b"{}")
                if falszywy.kod_zmiany != 204:
                    return self.odpowiedz(falszywy.kod_zmiany, json.dumps({"message": "driver failed: password=sekret123"}).encode())
                stan = falszywy.kontenery[nazwa]["State"]
                if polecenie == "stop":
                    stan.update({"Running": False, "Status": "exited", "Paused": False})
                    if falszywy.autousuwanie:
                        del falszywy.kontenery[nazwa]
                elif polecenie == "pause":
                    stan.update({"Paused": True, "Status": "paused"})
                elif polecenie == "unpause":
                    stan.update({"Paused": False, "Status": "running"})
                else:
                    stan.update({"Running": True, "Status": "running"})
                    stan["StartedAt"] = f"2026-10-07T12:00:{len(falszywy.zadania):02d}Z"
                    falszywy.kontenery[nazwa]["RestartCount"] = falszywy.kontenery[nazwa].get("RestartCount", 0) + falszywy.przyrost_restartow
                self.odpowiedz(204)

            def do_DELETE(self) -> None:
                falszywy.zadania.append(("DELETE", self.path))
                _, czesci, zapytanie = self._rozbierz()
                nazwa = falszywy.rozwiaz(czesci[1])
                if nazwa is None:
                    return self.odpowiedz(404, b"{}")
                if falszywy.kod_zmiany != 204:
                    return self.odpowiedz(falszywy.kod_zmiany, json.dumps({"message": "driver failed: password=sekret123"}).encode())
                if falszywy.kontenery[nazwa]["State"]["Running"] and zapytanie.get("force") != ["1"]:
                    return self.odpowiedz(409, b'{"message":"You cannot remove a running container"}')
                if falszywy.zostaw_po_usunieciu:
                    return self.odpowiedz(204)
                del falszywy.kontenery[nazwa]
                self.odpowiedz(204)

        class Serwer(socketserver.ThreadingUnixStreamServer):
            daemon_threads = True

        self.serwer = Serwer(self.sciezka, Obsluga)
        self.watek = threading.Thread(target=self.serwer.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        self.watek.start()

    def rozwiaz(self, odwolanie: str) -> str | None:
        """Jak Docker: nazwa, pełny identyfikator albo jednoznaczny prefiks identyfikatora."""
        if odwolanie in self.kontenery:
            return odwolanie
        trafione = [n for n, k in self.kontenery.items() if k["Id"].startswith(odwolanie)]
        return trafione[0] if len(trafione) == 1 else None

    def zatrzymaj(self) -> None:
        self.serwer.shutdown()
        self.serwer.server_close()

    def dodaj(self, nazwa: str, dziala: bool = True, projekt: str | None = None, **pola: Any) -> None:
        etykiety = {"com.docker.compose.project": projekt} if projekt else {}
        self.kontenery[nazwa] = {
            "Id": hashlib.sha256(nazwa.encode()).hexdigest(), "Name": "/" + nazwa,
            "State": {"Running": dziala, "Paused": pola.get("status") == "paused", "StartedAt": "2026-10-07T10:00:00Z", "Status": pola.get("status", "running" if dziala else "exited"), **({"ExitCode": pola["kod_wyjscia"]} if "kod_wyjscia" in pola else {})},
            "Config": {"Image": "obraz:1", "Labels": etykiety, "Tty": pola.get("tty", False)}, "Mounts": pola.get("montowania", []),
            "HostConfig": {"RestartPolicy": {"Name": "unless-stopped"}},
            "NetworkSettings": {"Ports": {"80/tcp": [{"HostIp": "0.0.0.0", "HostPort": "8080"}], "443/tcp": None}},
        }


class PodstawaKontenerow(PodstawaZarzadzania):
    def setUp(self) -> None:
        super().setUp()
        self.docker_katalog = tempfile.TemporaryDirectory(prefix="dkr-")
        self.addCleanup(self.docker_katalog.cleanup)
        self.docker = FalszywyDocker(Path(self.docker_katalog.name))
        self.addCleanup(self.docker.zatrzymaj)
        zalozenie = mock.patch.object(ka, "GNIAZDO_DOCKERA", self.docker.sciezka)
        zalozenie.start()
        self.addCleanup(zalozenie.stop)
        spij = mock.patch.object(ka.time, "sleep")
        spij.start()
        self.addCleanup(spij.stop)
        self.u = ustawienia_probne(self.katalog, haslo_modul=str(self.modul))
        self.akcje = Akcje(self.u, self.uw, self.sasiedzi, wykonawca=self.wykonawca, korzen=self.korzen)
        self.docker.dodaj("aplikacja-1", projekt="sklep")
        self.docker.dodaj("baza-1", projekt="sklep")
        self.docker.dodaj("zatrzymany-1", dziala=False)
        self.docker.dodaj("samotny-1")


class TestWalidacji(PodstawaKontenerow):
    def test_poprawna_nazwa(self) -> None:
        self.assertEqual(ka.waliduj_cel(ka.URUCHOM, {"kontener": "aplikacja-1"}), {"kontener": "aplikacja-1"})

    def test_zle_cele(self) -> None:
        for cel in (None, {}, {"kontener": ""}, {"kontener": "-x"}, {"kontener": "a b"}, {"kontener": "a/../b"}, {"kontener": 5}, {"kontener": "x", "inne": 1}, {"kontener": "x" * 130}):
            with self.subTest(cel=cel):
                self.assertEqual(self.kod_bledu(ka.waliduj_cel, ka.URUCHOM, cel), "zle-zadanie")


class TestZdrowiaPoStarcie(PodstawaKontenerow):
    """„Działa” nie znaczy „zdrowy” — restart i uruchomienie kontenera oceniają zdrowie albo stabilność (skutek ok / częściowo / brak)."""

    def setUp(self) -> None:
        super().setUp()
        zalozenie = mock.patch.object(ka, "LIMIT_ZDROWIA_S", 0.0)
        zalozenie.start()
        self.addCleanup(zalozenie.stop)

    def zdrowie(self, nazwa: str, status: str) -> None:
        self.docker.kontenery[nazwa]["State"]["Health"] = {"Status": status}

    def restart(self, nazwa: str = "samotny-1") -> dict[str, Any]:
        return self.wykonaj(self.przygotuj(ka.RESTART, {"kontener": nazwa})["token"])

    def wpis_wykonania(self) -> dict[str, Any]:
        return next(w for w in self.dziennik.ostatnie_akcje(20) if w.get("zdarzenie") == "wykonanie")

    def test_zdrowy_kontener_ma_skutek_ok(self) -> None:
        self.zdrowie("samotny-1", "healthy")
        wynik = self.restart()
        self.assertEqual((wynik["skutek"], wynik["szczegoly"]["zdrowie"]), ("ok", "healthy"))
        self.assertIn("Kontrola zdrowia przeszła.", wynik["komunikat"])
        self.assertEqual((self.wpis_wykonania()["wynik"], self.wpis_wykonania()["skutek"]), ("ok", "ok"))

    def test_niezdrowy_kontener_ma_skutek_brak_i_nie_jest_ok_w_historii(self) -> None:
        self.zdrowie("samotny-1", "unhealthy")
        wynik = self.restart()
        self.assertEqual(wynik["skutek"], "brak")
        self.assertIn("niezdrowy", wynik["komunikat"])
        self.assertEqual(self.wpis_wykonania()["wynik"], "blad:brak-skutku")

    def test_kontrola_zdrowia_w_toku_ma_skutek_czesciowo(self) -> None:
        self.zdrowie("samotny-1", "starting")
        wynik = self.restart()
        self.assertEqual(wynik["skutek"], "czesciowo")
        self.assertIn("jeszcze trwa", wynik["komunikat"])
        self.assertEqual(self.wpis_wykonania()["wynik"], "czesciowo")

    def test_kontener_bez_kontroli_zdrowia_musi_przetrwac_bez_restartu(self) -> None:
        wynik = self.restart()
        self.assertEqual((wynik["skutek"], wynik["szczegoly"]["zdrowie"]), ("ok", None))
        self.assertIn(mock.call(ka.STABILNOSC_BEZ_KONTROLI_S), ka.time.sleep.call_args_list)

    def test_kontener_w_petli_restartow_ma_skutek_brak(self) -> None:
        self.docker.przyrost_restartow = 1
        wynik = self.restart()
        self.assertEqual(wynik["skutek"], "brak")
        self.assertIn("restartuje się ponownie", wynik["komunikat"])

    def test_kontener_ktory_pada_zaraz_po_starcie_to_blad_wykonania(self) -> None:
        def zatrzymaj_w_czasie_stabilnosci(_: float) -> None:
            self.docker.kontenery["samotny-1"]["State"].update({"Running": False, "Status": "exited"})
        ka.time.sleep.side_effect = zatrzymaj_w_czasie_stabilnosci
        token = self.przygotuj(ka.RESTART, {"kontener": "samotny-1"})["token"]
        self.assertEqual(self.kod_bledu(self.wykonaj, token), "blad-wykonania")
        self.assertEqual(self.wpis_wykonania()["wynik"], "blad:blad-wykonania")

    def test_uruchomienie_zatrzymanego_tez_ocenia_zdrowie(self) -> None:
        self.zdrowie("zatrzymany-1", "unhealthy")
        wynik = self.wykonaj(self.przygotuj(ka.URUCHOM, {"kontener": "zatrzymany-1"})["token"])
        self.assertEqual(wynik["skutek"], "brak")

    def test_zdrowie_i_licznik_restartow_z_inspekcji(self) -> None:
        self.assertIsNone(ka.zdrowie({"State": {}}))
        self.assertIsNone(ka.zdrowie({"State": {"Health": {"Status": "none"}}}))
        self.assertEqual(ka.zdrowie({"State": {"Health": {"Status": "healthy"}}}), "healthy")
        self.assertEqual([ka.liczba_restartow(x) for x in ({}, {"RestartCount": 3}, {"RestartCount": True}, {"RestartCount": "2"})], [0, 3, 0, 0])


class TestAkcjiKontenerow(PodstawaKontenerow):
    def test_opis_zatrzymania_ostrzega_o_projekcie_i_portach(self) -> None:
        opis = self.przygotuj(ka.ZATRZYMAJ, {"kontener": "aplikacja-1"})
        self.assertEqual(opis["opis"], "Zatrzymać kontener aplikacja-1 na serwerze danaco-nexus?")
        self.assertEqual((opis["ryzyko"], opis["odwracalne"]), ("wysokie", "tak"))
        tekst = " ".join(opis["ostrzezenia"])
        self.assertIn("baza-1", tekst)
        self.assertIn("wystawionych portów", tekst)
        szczegoly = {s["etykieta"]: s["wartosc"] for s in opis["szczegoly"]}
        self.assertEqual((szczegoly["Obraz"], szczegoly["Polityka restartu"], szczegoly["Projekt"]), ("obraz:1", "unless-stopped", "sklep"))
        self.assertIn("0.0.0.0:8080→80/tcp", szczegoly["Porty"])

    def test_kontener_bez_projektu_ma_srednie_ryzyko(self) -> None:
        self.assertEqual(self.przygotuj(ka.RESTART, {"kontener": "samotny-1"})["ryzyko"], "srednie")

    def test_uruchomienie_ma_niskie_ryzyko(self) -> None:
        opis = self.przygotuj(ka.URUCHOM, {"kontener": "zatrzymany-1"})
        self.assertEqual((opis["ryzyko"], opis["odwracalne"]), ("niskie", "tak"))

    def test_zatrzymanie_i_uruchomienie(self) -> None:
        wynik = self.wykonaj(self.przygotuj(ka.ZATRZYMAJ, {"kontener": "samotny-1"})["token"])
        self.assertEqual(wynik["komunikat"], "Kontener samotny-1 został zatrzymany.")
        # Zmiana stanu adresuje kontener identyfikatorem z inspekcji, a nie nazwą, która mogłaby wskazywać inny kontener.
        identyfikator = hashlib.sha256(b"samotny-1").hexdigest()
        self.assertIn(("POST", f"/containers/{identyfikator}/stop?t=10"), self.docker.zadania)
        self.assertFalse(self.docker.kontenery["samotny-1"]["State"]["Running"])
        wynik = self.wykonaj(self.przygotuj(ka.URUCHOM, {"kontener": "samotny-1"})["token"])
        self.assertEqual(wynik["komunikat"], "Kontener samotny-1 został uruchomiony i działa.")
        self.assertIn(("POST", f"/containers/{identyfikator}/start"), self.docker.zadania)

    def test_restart_zmienia_czas_startu(self) -> None:
        przed = self.docker.kontenery["samotny-1"]["State"]["StartedAt"]
        wynik = self.wykonaj(self.przygotuj(ka.RESTART, {"kontener": "samotny-1"})["token"])
        self.assertEqual(wynik["komunikat"], "Kontener samotny-1 został uruchomiony ponownie i działa.")
        self.assertNotEqual(self.docker.kontenery["samotny-1"]["State"]["StartedAt"], przed)

    def test_akcja_zgodna_ze_stanem(self) -> None:
        for akcja, kontener in ((ka.URUCHOM, "samotny-1"), (ka.ZATRZYMAJ, "zatrzymany-1"), (ka.RESTART, "zatrzymany-1")):
            with self.subTest(akcja=akcja, kontener=kontener):
                self.assertEqual(self.kod_bledu(self.przygotuj, akcja, {"kontener": kontener}), "cel-niedozwolony")

    def test_nieistniejacy_kontener(self) -> None:
        self.assertEqual(self.kod_bledu(self.przygotuj, ka.ZATRZYMAJ, {"kontener": "nie-ma"}), "cel-zmienil-sie")
        token = self.przygotuj(ka.ZATRZYMAJ, {"kontener": "samotny-1"})["token"]
        del self.docker.kontenery["samotny-1"]
        self.assertEqual(self.kod_bledu(self.wykonaj, token), "cel-zmienil-sie")

    def test_stan_zmienil_sie_po_przygotowaniu(self) -> None:
        token = self.przygotuj(ka.ZATRZYMAJ, {"kontener": "samotny-1"})["token"]
        self.docker.kontenery["samotny-1"]["State"]["Running"] = False
        self.assertEqual(self.kod_bledu(self.wykonaj, token), "cel-niedozwolony")

    def test_odmowa_dockera_ma_zamaskowany_komunikat(self) -> None:
        token = self.przygotuj(ka.RESTART, {"kontener": "samotny-1"})["token"]
        self.docker.kod_zmiany = 500
        with self.assertRaises(Exception) as kontekst:
            self.wykonaj(token)
        self.assertEqual(kontekst.exception.kod, "blad-wykonania")
        self.assertIn("driver failed", kontekst.exception.komunikat)
        self.assertNotIn("sekret123", kontekst.exception.komunikat)

    def test_kontener_ktory_nie_wstal(self) -> None:
        token = self.przygotuj(ka.URUCHOM, {"kontener": "zatrzymany-1"})["token"]
        self.docker.kod_zmiany = 304
        with mock.patch.object(ka, "LIMIT_STANU_S", 0.0):
            self.assertEqual(self.kod_bledu(self.wykonaj, token), "blad-wykonania")

    def test_brak_gniazda_dockera(self) -> None:
        with mock.patch.object(ka, "GNIAZDO_DOCKERA", str(self.katalog / "nie-ma.sock")):
            self.assertEqual(self.kod_bledu(self.przygotuj, ka.ZATRZYMAJ, {"kontener": "samotny-1"}), "blad-wykonania")

    def test_wpis_w_dzienniku_akcji(self) -> None:
        self.wykonaj(self.przygotuj(ka.ZATRZYMAJ, {"kontener": "samotny-1"})["token"])
        self.assertTrue(any(w["akcja"] == ka.ZATRZYMAJ and w["cel"] == {"kontener": "samotny-1"} and w["wynik"] == "ok" for w in self.dziennik.ostatnie_akcje(10)))


MONTOWANIA = [
    {"Type": "volume", "Name": "dane-sklepu", "Source": "/var/lib/docker/volumes/dane-sklepu/_data", "Destination": "/var/lib/mysql", "RW": True},
    {"Type": "bind", "Source": "/srv/dane/konfiguracja", "Destination": "/etc/sklep", "RW": False},
    {"Type": "tmpfs", "Destination": "/tmp", "RW": True},
]


class TestWstrzymaniaKontenera(PodstawaKontenerow):
    def wyslane_polecenia(self) -> list[str]:
        return [z[1].rsplit("/", 1)[1] for z in self.docker.zadania if z[0] == "POST"]

    def test_wstrzymanie_dzialajacego_i_wznowienie(self) -> None:
        opis = self.przygotuj(ka.WSTRZYMAJ, {"kontener": "samotny-1"})
        self.assertEqual(opis["opis"], "Wstrzymać kontener samotny-1 na serwerze danaco-nexus?")
        self.assertEqual(opis["odwracalne"], "tak")
        self.assertEqual(self.wyslane_polecenia(), [])
        wynik = self.wykonaj(opis["token"])
        self.assertEqual((wynik["szczegoly"]["stan"], self.wyslane_polecenia()), ("paused", ["pause"]))
        self.assertEqual(self.docker.kontenery["samotny-1"]["State"]["Status"], "paused")
        wznowienie = self.wykonaj(self.przygotuj(ka.WZNOW, {"kontener": "samotny-1"})["token"])
        self.assertEqual((wznowienie["szczegoly"]["stan"], self.wyslane_polecenia()), ("active", ["pause", "unpause"]))
        self.assertEqual(self.docker.kontenery["samotny-1"]["State"]["Status"], "running")

    def test_odmowy_wedlug_stanu(self) -> None:
        self.assertEqual(self.kod_bledu(self.przygotuj, ka.WSTRZYMAJ, {"kontener": "zatrzymany-1"}), "cel-niedozwolony")
        self.assertEqual(self.kod_bledu(self.przygotuj, ka.WZNOW, {"kontener": "samotny-1"}), "cel-niedozwolony")
        self.docker.dodaj("zamrozony-1", dziala=True, status="paused")
        self.assertEqual(self.kod_bledu(self.przygotuj, ka.WSTRZYMAJ, {"kontener": "zamrozony-1"}), "cel-niedozwolony")
        with self.assertRaises(BladAkcji) as kontekst:
            self.przygotuj(ka.URUCHOM, {"kontener": "zamrozony-1"})
        self.assertIn("Wznów", kontekst.exception.komunikat)

    def test_zatrzymanie_wstrzymanego_najpierw_go_wznawia(self) -> None:
        self.docker.dodaj("zamrozony-1", dziala=True, status="paused")
        self.wykonaj(self.przygotuj(ka.ZATRZYMAJ, {"kontener": "zamrozony-1"})["token"])
        self.assertEqual(self.wyslane_polecenia(), ["unpause", "stop?t=10"])

    def test_wstrzymanie_krytycznego_ma_okno_z_opisem_skutku(self) -> None:
        self.docker.dodaj("postgres-dziala")
        opis = self.przygotuj(ka.WSTRZYMAJ, {"kontener": "postgres-dziala"})
        self.assertEqual(opis["ryzyko"], "wysokie")
        self.assertTrue(opis["ostrzezenia"][0].startswith("Obiekt krytyczny dla serwera. "))

    def test_odmowa_dockera_i_wpis_w_dzienniku(self) -> None:
        self.docker.kod_zmiany = 500
        self.assertEqual(self.kod_bledu(self.wykonaj, self.przygotuj(ka.WSTRZYMAJ, {"kontener": "samotny-1"})["token"]), "blad-wykonania")
        self.docker.kod_zmiany = 204
        self.wykonaj(self.przygotuj(ka.WSTRZYMAJ, {"kontener": "samotny-1"})["token"])
        self.assertTrue(any(w["akcja"] == ka.WSTRZYMAJ and w["wynik"] == "ok" for w in self.dziennik.ostatnie_akcje(10)))


class TestUsunieciaKontenera(PodstawaKontenerow):
    def setUp(self) -> None:
        super().setUp()
        self.docker.dodaj("sklep-stary-1", dziala=False, projekt="sklep", status="exited", kod_wyjscia=137, montowania=MONTOWANIA)
        self.docker.dodaj("postgres-stop", dziala=False)

    def usuniecia(self) -> list[tuple[str, str]]:
        return [z for z in self.docker.zadania if z[0] == "DELETE"]

    def test_opis_usuniecia_mowi_o_wolumenach_i_nie_wymaga_wpisywania(self) -> None:
        opis = self.przygotuj(ka.USUN, {"kontener": "sklep-stary-1"})
        self.assertEqual(opis["opis"], "Usunąć zatrzymany kontener sklep-stary-1 z serwera danaco-nexus?")
        self.assertEqual((opis["ryzyko"], opis["odwracalne"]), ("srednie", "czesciowo"))
        self.assertNotIn("potwierdzenie_dodatkowe", opis)
        tekst = " ".join(opis["ostrzezenia"])
        self.assertIn("Wolumeny i podłączone katalogi zostają na dysku", tekst)
        self.assertIn("projektu Docker Compose „sklep”", tekst)
        szczegoly = {s["etykieta"]: s["wartosc"] for s in opis["szczegoly"]}
        self.assertEqual(szczegoly["Stan"], "zatrzymany, kod wyjścia 137")
        self.assertEqual(szczegoly["Wolumeny i katalogi"], "dane-sklepu, /srv/dane/konfiguracja")

    def test_kontener_bez_woluminow_nie_obiecuje_ich_zachowania(self) -> None:
        opis = self.przygotuj(ka.USUN, {"kontener": "zatrzymany-1"})
        self.assertIn("nie ma wolumenów ani podłączonych katalogów", " ".join(opis["ostrzezenia"]))
        self.assertNotIn("Wolumeny i katalogi", [s["etykieta"] for s in opis["szczegoly"]])

    def test_usuniecie_wysyla_delete_bez_wolumenow_i_bez_wymuszenia(self) -> None:
        wynik = self.wykonaj(self.przygotuj(ka.USUN, {"kontener": "sklep-stary-1"})["token"])
        self.assertEqual(wynik["komunikat"], "Kontener sklep-stary-1 został usunięty. Jego wolumeny i podłączone katalogi zostały na dysku.")
        identyfikator = hashlib.sha256(b"sklep-stary-1").hexdigest()
        self.assertEqual(self.usuniecia(), [("DELETE", f"/containers/{identyfikator}?v=0&force=0&link=0")])
        self.assertNotIn("sklep-stary-1", self.docker.kontenery)
        self.assertTrue(any(w["akcja"] == ka.USUN and w["cel"] == {"kontener": "sklep-stary-1"} and w["wynik"] == "ok" for w in self.dziennik.ostatnie_akcje(10)))

    def test_samo_przygotowanie_niczego_nie_usuwa(self) -> None:
        token = self.przygotuj(ka.USUN, {"kontener": "sklep-stary-1"})["token"]
        self.assertTrue(token)
        self.assertEqual(self.usuniecia(), [])
        self.assertIn("sklep-stary-1", self.docker.kontenery)

    def test_dzialajacy_kontener_ma_ostrzezenie_o_zatrzymaniu_i_nic_nie_usuwa_przy_przygotowaniu(self) -> None:
        opis = self.przygotuj(ka.USUN, {"kontener": "samotny-1"})
        self.assertEqual(opis["opis"], "Zatrzymać i usunąć działający kontener samotny-1 z serwera danaco-nexus?")
        self.assertIn("zostanie najpierw zatrzymany", " ".join(opis["ostrzezenia"]))
        self.assertEqual({s["etykieta"]: s["wartosc"] for s in opis["szczegoly"]}["Stan"], "działa")
        self.assertEqual([z for z in self.docker.zadania if z[0] in ("DELETE", "POST")], [])

    def test_usuniecie_dzialajacego_zatrzymuje_a_potem_usuwa_bez_wolumenow(self) -> None:
        wynik = self.wykonaj(self.przygotuj(ka.USUN, {"kontener": "samotny-1"})["token"])
        self.assertEqual(wynik["komunikat"], "Kontener samotny-1 został zatrzymany i usunięty. Jego wolumeny i podłączone katalogi zostały na dysku.")
        identyfikator = hashlib.sha256(b"samotny-1").hexdigest()
        zmiany = [z for z in self.docker.zadania if z[0] in ("POST", "DELETE")]
        self.assertEqual(zmiany, [("POST", f"/containers/{identyfikator}/stop?t=10"), ("DELETE", f"/containers/{identyfikator}?v=0&force=0&link=0")])
        self.assertNotIn("samotny-1", self.docker.kontenery)

    def test_usuniecie_wstrzymanego_najpierw_go_wznawia(self) -> None:
        self.docker.dodaj("zamrozony-1", dziala=True, status="paused")
        opis = self.przygotuj(ka.USUN, {"kontener": "zamrozony-1"})
        self.assertIn("wstrzymany i zostanie najpierw wznowiony", " ".join(opis["ostrzezenia"]))
        self.wykonaj(opis["token"])
        polecenia = [z[1].rsplit("/", 1)[1] for z in self.docker.zadania if z[0] == "POST"]
        self.assertEqual(polecenia, ["unpause", "stop?t=10"])
        self.assertNotIn("zamrozony-1", self.docker.kontenery)

    def test_kontener_z_automatycznym_usuwaniem_znika_przy_zatrzymaniu(self) -> None:
        self.docker.autousuwanie = True
        wynik = self.wykonaj(self.przygotuj(ka.USUN, {"kontener": "samotny-1"})["token"])
        self.assertIn("zniknął sam", wynik["komunikat"])
        self.assertEqual(self.usuniecia(), [])

    def test_dzialajacy_kontener_krytyczny_ma_okno_z_opisem_skutku(self) -> None:
        self.docker.dodaj("postgres-dziala")
        opis = self.przygotuj(ka.USUN, {"kontener": "postgres-dziala"})
        self.assertEqual(opis["ryzyko"], "wysokie")
        self.assertTrue(opis["ostrzezenia"][0].startswith("Obiekt krytyczny dla serwera. "))

    def test_kontener_w_trakcie_usuwania_nie_do_usuniecia(self) -> None:
        self.docker.dodaj("przejsciowy-1", dziala=False, status="removing")
        with self.assertRaises(BladAkcji) as kontekst:
            self.przygotuj(ka.USUN, {"kontener": "przejsciowy-1"})
        self.assertIn("jest właśnie usuwany", kontekst.exception.komunikat)
        for status in ("created", "dead"):
            with self.subTest(status=status):
                self.docker.dodaj("martwy-1", dziala=False, status=status)
                self.assertEqual(self.przygotuj(ka.USUN, {"kontener": "martwy-1"})["opis"], "Usunąć zatrzymany kontener martwy-1 z serwera danaco-nexus?")

    def test_zatrzymany_kontener_krytyczny_ma_okno_z_opisem_skutku_takze_po_identyfikatorze(self) -> None:
        identyfikator = self.docker.kontenery["postgres-stop"]["Id"]
        for odwolanie in ("postgres-stop", identyfikator, identyfikator[:12]):
            with self.subTest(odwolanie=odwolanie):
                opis = self.przygotuj(ka.USUN, {"kontener": odwolanie})
                self.assertEqual(opis["ryzyko"], "wysokie")
                self.assertIn("usunięcie odbierze innym usługom", opis["krytyczne"])
                self.assertTrue(opis["ostrzezenia"][0].startswith("Obiekt krytyczny dla serwera. "))
        self.assertEqual(self.usuniecia(), [])

    def test_zatrzymany_kontener_krytyczny_da_sie_usunac(self) -> None:
        wynik = ka.wykonaj(Kontekst(self.u), self.u, ka.USUN, {"kontener": "postgres-stop"})
        self.assertIn("został usunięty", wynik["komunikat"])
        self.assertEqual(len(self.usuniecia()), 1)
        self.assertNotIn("postgres-stop", self.docker.kontenery)

    def test_zwykly_kontener_nie_ma_pola_krytycznego_przy_usuwaniu(self) -> None:
        self.assertIsNone(self.przygotuj(ka.USUN, {"kontener": "sklep-stary-1"})["krytyczne"])

    def test_kontener_ktory_ruszyl_po_przygotowaniu_jest_najpierw_zatrzymany(self) -> None:
        token = self.przygotuj(ka.USUN, {"kontener": "sklep-stary-1"})["token"]
        self.docker.kontenery["sklep-stary-1"]["State"].update({"Running": True, "Status": "running"})
        self.wykonaj(token)
        self.assertTrue(any(z[0] == "POST" and z[1].endswith("/stop?t=10") for z in self.docker.zadania))
        self.assertNotIn("sklep-stary-1", self.docker.kontenery)

    def test_kontener_w_trakcie_usuwania_po_przygotowaniu_nie_jest_usuniety(self) -> None:
        token = self.przygotuj(ka.USUN, {"kontener": "sklep-stary-1"})["token"]
        self.docker.kontenery["sklep-stary-1"]["State"].update({"Running": False, "Status": "removing"})
        self.assertEqual(self.kod_bledu(self.wykonaj, token), "cel-niedozwolony")
        self.assertEqual(self.usuniecia(), [])

    def test_kontener_utworzony_od_nowa_pod_ta_sama_nazwa_nie_jest_usuniety(self) -> None:
        przed = dict(self.docker.kontenery["sklep-stary-1"])
        self.docker.kontenery["sklep-stary-1"] = {**przed, "Id": "f" * 64}
        with self.assertRaises(BladAkcji) as kontekst:
            ka._usun("sklep-stary-1", przed)
        self.assertEqual(kontekst.exception.kod, "cel-zmienil-sie")
        self.assertIn("sklep-stary-1", self.docker.kontenery)

    def test_brak_stanu_albo_identyfikatora_wstrzymuje_usuniecie(self) -> None:
        self.docker.kontenery["sklep-stary-1"]["State"].pop("Status")
        self.assertEqual(self.kod_bledu(self.przygotuj, ka.USUN, {"kontener": "sklep-stary-1"}), "cel-niedozwolony")
        with self.assertRaises(BladAkcji) as kontekst:
            ka._usun("sklep-stary-1", {"Id": None})
        self.assertIn("nie podał identyfikatora", kontekst.exception.komunikat)
        self.assertEqual(self.usuniecia(), [])

    def test_docker_odmawia_usuniecia(self) -> None:
        token = self.przygotuj(ka.USUN, {"kontener": "sklep-stary-1"})["token"]
        self.docker.kod_zmiany = 409
        with self.assertRaises(BladAkcji) as kontekst:
            self.wykonaj(token)
        self.assertEqual(kontekst.exception.kod, "blad-wykonania")
        self.assertIn("driver failed", kontekst.exception.komunikat)
        self.assertNotIn("sekret123", kontekst.exception.komunikat)

    def test_kontener_zniknal_miedzy_krokami(self) -> None:
        token = self.przygotuj(ka.USUN, {"kontener": "sklep-stary-1"})["token"]
        del self.docker.kontenery["sklep-stary-1"]
        self.assertEqual(self.kod_bledu(self.wykonaj, token), "cel-zmienil-sie")

    def test_docker_przyjal_polecenie_ale_kontener_zostal(self) -> None:
        token = self.przygotuj(ka.USUN, {"kontener": "sklep-stary-1"})["token"]
        self.docker.zostaw_po_usunieciu = True
        with self.assertRaises(BladAkcji) as kontekst:
            self.wykonaj(token)
        self.assertEqual(kontekst.exception.kod, "blad-wykonania")
        self.assertIn("nadal jest na liście", kontekst.exception.komunikat)


class TestMontowanKontenerow(PodstawaKontenerow):
    def test_montowania_z_inspekcji(self) -> None:
        wynik = containers.montowania({"Mounts": MONTOWANIA + [{"Type": "npipe", "Source": "\\\\.\\pipe\\x", "Destination": "/pipe"}, {"Type": "volume", "Name": 5}, "to nie wpis"]})
        self.assertEqual(wynik, [
            {"rodzaj": "wolumin", "nazwa": "dane-sklepu", "zrodlo": "/var/lib/docker/volumes/dane-sklepu/_data", "cel": "/var/lib/mysql", "zapis": True, "plik": False},
            {"rodzaj": "katalog", "nazwa": None, "zrodlo": "/srv/dane/konfiguracja", "cel": "/etc/sklep", "zapis": False, "plik": False},
            {"rodzaj": "pamiec", "nazwa": None, "zrodlo": None, "cel": "/tmp", "zapis": True, "plik": False},
            {"rodzaj": "inne", "nazwa": None, "zrodlo": None, "cel": "/pipe", "zapis": True, "plik": False},
        ])

    def test_pojedynczy_plik_jest_oznaczony_jako_plik(self) -> None:
        plik, katalog = self.katalog / "ustawienia.conf", self.katalog / "dane"
        plik.write_text("x", encoding="utf-8")
        katalog.mkdir()
        wynik = containers.montowania({"Mounts": [
            {"Type": "bind", "Source": str(plik), "Destination": "/etc/a.conf", "RW": False},
            {"Type": "bind", "Source": str(katalog), "Destination": "/dane", "RW": True},
            {"Type": "bind", "Source": str(self.katalog / "nie-ma"), "Destination": "/b", "RW": True},
        ]})
        self.assertEqual([m["plik"] for m in wynik], [True, False, False])

    def test_montowania_sa_ograniczone_i_przyciete(self) -> None:
        wiele = [{"Type": "bind", "Source": "/" + "a" * 600, "Destination": "/b" * 300, "RW": True}] * (containers.MAKS_MONTOWAN + 5)
        wynik = containers.montowania({"Mounts": wiele})
        self.assertEqual(len(wynik), containers.MAKS_MONTOWAN)
        self.assertEqual((len(wynik[0]["zrodlo"]), len(wynik[0]["cel"])), (containers.MAKS_DLUGOSC_SCIEZKI, containers.MAKS_DLUGOSC_SCIEZKI))
        self.assertEqual(containers.montowania({}), [])

    def test_odczyt_wszystkich_kontenerow_z_montowaniami(self) -> None:
        self.docker.dodaj("sklep-1", montowania=MONTOWANIA)
        wynik = ka.odczytaj_montowania(Kontekst(self.u), None)
        self.assertEqual({k["nazwa"]: len(k["montowania"]) for k in wynik["kontenery"]}, {"aplikacja-1": 0, "baza-1": 0, "zatrzymany-1": 0, "samotny-1": 0, "sklep-1": 3})
        sklep = next(k for k in wynik["kontenery"] if k["nazwa"] == "sklep-1")
        self.assertEqual([m["rodzaj"] for m in sklep["montowania"]], ["wolumin", "katalog", "pamiec"])
        self.assertRegex(wynik["pobrano"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")

    def test_kontener_usuniety_w_trakcie_odczytu_jest_pominiety(self) -> None:
        oryginal = ka._zapytanie

        def zapytanie(metoda: str, sciezka: str, czas_s: float) -> tuple[int, bytes]:
            if sciezka.startswith(f"/containers/{self.docker.kontenery['baza-1']['Id']}/json"):
                return 404, b"{}"
            return oryginal(metoda, sciezka, czas_s)

        with mock.patch.object(ka, "_zapytanie", zapytanie):
            nazwy = [k["nazwa"] for k in ka.odczytaj_montowania(Kontekst(self.u), None)["kontenery"]]
        self.assertNotIn("baza-1", nazwy)
        self.assertIn("aplikacja-1", nazwy)

    def test_brak_dockera_to_czytelny_blad(self) -> None:
        with mock.patch.object(ka, "GNIAZDO_DOCKERA", str(self.katalog / "nie-ma.sock")):
            self.assertEqual(self.kod_bledu(ka.odczytaj_montowania, Kontekst(self.u), None), "blad-wykonania")

    def test_odczyt_jest_zarejestrowany_dla_strony(self) -> None:
        from danaco_diagnostic import management_reads

        self.assertIs(management_reads.ODCZYTY["kontenery-montowania"], ka.odczytaj_montowania)


class TestKontenerowKrytycznych(PodstawaKontenerow):
    NAZWY = ("postgres-glowny", "app-MariaDB-1", "mysql", "valkey-cache", "redis-1", "danaco-hotmail-stalwart", "Caddy-proxy", "clamav")

    def setUp(self) -> None:
        super().setUp()
        for nazwa in self.NAZWY:
            self.docker.dodaj(nazwa)
        self.docker.dodaj("postgres-stop", dziala=False)

    def test_krytyczne_kontenery_mozna_zatrzymac_z_opisem_skutku(self) -> None:
        for nazwa in self.NAZWY:
            with self.subTest(nazwa=nazwa):
                self.assertTrue(containers.krytyczny(nazwa))
                opis = self.przygotuj(ka.ZATRZYMAJ, {"kontener": nazwa})
                self.assertEqual(opis["ryzyko"], "wysokie")
                self.assertIn("inne usługi korzystają z niego", opis["krytyczne"])
                self.assertTrue(opis["ostrzezenia"][0].startswith("Obiekt krytyczny dla serwera. "))
        self.assertEqual([z for z in self.docker.zadania if z[0] == "POST"], [])

    def test_zatrzymanie_krytycznego_po_identyfikatorze_albo_prefiksie_dziala_i_ma_ten_sam_opis(self) -> None:
        identyfikator = self.docker.kontenery["postgres-glowny"]["Id"]
        for odwolanie in (identyfikator, identyfikator[:12], identyfikator[:20]):
            with self.subTest(odwolanie=odwolanie):
                self.assertEqual(self.przygotuj(ka.ZATRZYMAJ, {"kontener": odwolanie})["ryzyko"], "wysokie")
        ka.wykonaj(Kontekst(self.u), self.u, ka.ZATRZYMAJ, {"kontener": identyfikator[:12]})
        self.assertFalse(self.docker.kontenery["postgres-glowny"]["State"]["Running"])

    def test_restart_krytycznego_po_identyfikatorze_ma_opis_skutku_bez_wpisywania_nazwy(self) -> None:
        opis = self.przygotuj(ka.RESTART, {"kontener": self.docker.kontenery["postgres-glowny"]["Id"][:12]})
        self.assertNotIn("potwierdzenie_dodatkowe", opis)
        self.assertIn("na czas restartu stracą połączenie", opis["krytyczne"])

    def test_kontener_bez_nazwy_w_inspekcji_jest_traktowany_jak_zwykly(self) -> None:
        del self.docker.kontenery["samotny-1"]["Name"]
        opis = self.przygotuj(ka.ZATRZYMAJ, {"kontener": "samotny-1"})
        self.assertIsNone(opis["krytyczne"])

    def test_restart_krytycznego_ma_wysokie_ryzyko_i_wykonuje_sie_bez_wpisywania_nazwy(self) -> None:
        opis = self.przygotuj(ka.RESTART, {"kontener": "postgres-glowny"})
        self.assertEqual(opis["ryzyko"], "wysokie")
        self.assertNotIn("potwierdzenie_dodatkowe", opis)
        self.assertIn("kontener krytyczny", opis["krytyczne"])
        wynik = self.wykonaj(opis["token"])
        self.assertIn("uruchomiony ponownie", wynik["komunikat"])

    def test_restart_zwyklego_kontenera_ma_srednie_ryzyko_bez_wpisywania(self) -> None:
        opis = self.przygotuj(ka.RESTART, {"kontener": "samotny-1"})
        self.assertEqual(opis["ryzyko"], "srednie")
        self.assertNotIn("potwierdzenie_dodatkowe", opis)

    def test_zatrzymanie_kontenera_nie_wymaga_wpisania_nazwy(self) -> None:
        opis = self.przygotuj(ka.ZATRZYMAJ, {"kontener": "samotny-1"})
        self.assertNotIn("potwierdzenie_dodatkowe", opis)
        self.assertTrue(self.docker.kontenery["samotny-1"]["State"]["Running"])
        self.wykonaj(opis["token"])
        self.assertFalse(self.docker.kontenery["samotny-1"]["State"]["Running"])

    def test_uruchomienie_zatrzymanego_chronionego_kontenera_jest_dozwolone(self) -> None:
        opis = self.przygotuj(ka.URUCHOM, {"kontener": "postgres-stop"})
        self.assertEqual(opis["ryzyko"], "niskie")
        self.assertNotIn("potwierdzenie_dodatkowe", opis)
        self.assertIn("uruchomiony", self.wykonaj(opis["token"])["komunikat"])

    def test_rozpoznanie_krytycznego_kontenera_nie_zalezy_od_ustawien_ani_wielkosci_liter(self) -> None:
        self.assertTrue(containers.krytyczny("MOJ-Postgres"))
        self.assertTrue(containers.krytyczny("danaco-hotmail-STALWART"))
        self.assertFalse(containers.krytyczny("samotny-1"))
        self.assertFalse(hasattr(ustawienia_probne(self.katalog), "kontenery_chronione"))

    def test_ostrzezenie_o_projekcie_compose_przy_zatrzymaniu_i_restarcie(self) -> None:
        for akcja in (ka.ZATRZYMAJ, ka.RESTART):
            with self.subTest(akcja=akcja):
                tekst = " ".join(self.przygotuj(akcja, {"kontener": "aplikacja-1"})["ostrzezenia"])
                self.assertIn("projektu Docker Compose „sklep”", tekst)
                self.assertIn("docker compose up", tekst)
        self.assertNotIn("Docker Compose", " ".join(self.przygotuj(ka.RESTART, {"kontener": "samotny-1"})["ostrzezenia"]))


class TestDziennikaKontenera(PodstawaKontenerow):
    def odczyt(self, **parametry: Any) -> dict[str, Any]:
        return ka.odczytaj_dziennik(Kontekst(self.u), parametry)

    def test_ramki_stdout_i_stderr_z_maskowaniem(self) -> None:
        self.docker.dziennik["samotny-1"] = (
            ramka(1, "2026-10-07T10:00:01.123456789Z start serwera\n") + ramka(2, "2026-10-07T10:00:02Z token=abc123 odrzucony\n")
            + ramka(1, "2026-10-07T10:00:03Z pierwszy\n2026-10-07T10:00:04Z drugi\n")
        )
        wynik = self.odczyt(kontener="samotny-1")
        self.assertEqual([(w["czas"], w["strumien"], w["tekst"]) for w in wynik["wiersze"]], [
            ("2026-10-07T10:00:01Z", "stdout", "start serwera"), ("2026-10-07T10:00:02Z", "stderr", "token=••• odrzucony"),
            ("2026-10-07T10:00:03Z", "stdout", "pierwszy"), ("2026-10-07T10:00:04Z", "stdout", "drugi"),
        ])
        zadanie = next(s for m, s in self.docker.zadania if "/logs" in s)
        self.assertIn("tail=200", zadanie)
        self.assertIn("timestamps=1", zadanie)

    def test_kontener_z_tty_ma_surowy_strumien(self) -> None:
        self.docker.dodaj("tty-1", tty=True)
        self.docker.dziennik["tty-1"] = b"2026-10-07T10:00:01Z wiersz bez ramek\n"
        self.assertEqual(self.odczyt(kontener="tty-1")["wiersze"][0]["tekst"], "wiersz bez ramek")

    def test_szukanie_i_ostatnie_wiersze(self) -> None:
        self.docker.dziennik["samotny-1"] = b"".join(ramka(1, f"2026-10-07T10:00:{i:02d}Z wpis {i} {'blad' if i % 10 == 0 else 'ok'}\n") for i in range(60))
        wynik = self.odczyt(kontener="samotny-1", szukaj="BLAD", wiersze=3)
        self.assertEqual([w["tekst"] for w in wynik["wiersze"]], ["wpis 30 blad", "wpis 40 blad", "wpis 50 blad"])
        self.assertIn(f"tail={ka.MAKS_WIERSZY_DO_SZUKANIA}", next(s for m, s in self.docker.zadania if "/logs" in s))
        self.assertEqual(len(self.odczyt(kontener="samotny-1", wiersze=5)["wiersze"]), 5)

    def test_zle_parametry_i_brak_kontenera(self) -> None:
        for parametry in ({}, {"kontener": "a b"}, {"kontener": "samotny-1", "wiersze": 0}, {"kontener": "samotny-1", "wiersze": 1001}, {"kontener": "samotny-1", "wiersze": "5"},
                          {"kontener": "samotny-1", "szukaj": "x" * 101}, {"kontener": "samotny-1", "szukaj": 5}):
            with self.subTest(parametry=parametry):
                self.assertEqual(self.kod_bledu(self.odczyt, **parametry), "zle-zadanie")
        self.assertEqual(self.kod_bledu(self.odczyt, kontener="nie-ma"), "cel-zmienil-sie")


if __name__ == "__main__":
    unittest.main()
