# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import socket
import threading
import unittest
from typing import Any
from unittest import mock

from danaco_diagnostic import repair_history, connections, repair_verification
from danaco_diagnostic.authentication import BladAkcji

from .base import PrzypadekZKatalogiem, ustawienia_probne
from .test_actions import PodstawaAkcji


class TunelProbny:
    def __init__(self, poziom: str = "ok", interfejs: str | None = "danaco-vrack", komputer: str | None = "10.77.0.10") -> None:
        self.poziom, self.interfejs, self._komputer = poziom, interfejs, komputer

    def stan(self) -> dict[str, Any]:
        return {"skonfigurowany": True, "poziom": self.poziom, "tekst": "działa" if self.poziom == "ok" else "brakuje połączenia z danaco-server"}

    def adres_peera(self, nazwa: str) -> str | None:
        return self._komputer if nazwa == "komputer" else None


def sondy_probne(**zmiany: Any) -> connections.Sondy:
    jednostki = {"danaco-caddy.service": "loaded|active", "caddy.service": "not-found|inactive", connections.JEDNOSTKA_TOO: "loaded|active"}
    domyslne = {
        "tcp": lambda host, port: (True, "port odpowiada"),
        "http_get": lambda adres, sciezka: (200, {"serwer": "danaco-server", "wersja_programu": "abc", "version": "0.2.0"}, "HTTP 200"),
        "websocket": lambda host, port, sciezka, tls: (True, "uzgodnienie 101 i wyzwanie uwierzytelnienia"),
        "ssh": lambda konto, alias: (True, "zalogowano kluczem"),
        "dns": lambda: (True, "github.com → 1 adr."),
        "wykonawca": lambda argv, czas: (1, ""),
        "tunel": TunelProbny(),
        "jednostki": jednostki,
    }
    domyslne.update(zmiany)
    return connections.Sondy(**domyslne)


class TestTestuPolaczen(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.u = ustawienia_probne(self.katalog, sasiedzi=[{"serwer": "danaco-server", "adresy": ["http://10.77.0.1:8960"], "ssh": "danaco-server", "ssh_konto": "admin"}])

    def test_wszystkie_polaczenia_dzialaja_w_stalej_kolejnosci(self) -> None:
        wyniki = connections.testuj(self.u, sondy_probne())
        self.assertEqual([w["id"] for w in wyniki], ["ssh:danaco-server", "siec:danaco-server", "tunel", "komputer", "sshd", "dns", "github", "caddy", "too-api", "too-ws", "too-wss"])
        self.assertTrue(all(w["stan"] == "ok" and w["naprawa"] is None for w in wyniki))
        self.assertEqual(connections.podsumowanie(wyniki), {"razem": 11, "dziala": 11, "nie_dziala": 0, "do_naprawy": 0})

    def test_bledy_maja_naprawe_z_zamknietej_listy_albo_rade(self) -> None:
        sondy = sondy_probne(
            ssh=lambda konto, alias: (False, "odmowa logowania kluczem (Permission denied)"),
            websocket=lambda host, port, sciezka, tls: (not tls, "serwer nie przełączył się na WebSocket (HTTP/1.1 502 Bad Gateway)"),
            tcp=lambda host, port: (host != "10.77.0.10", "brak odpowiedzi w wyznaczonym czasie"),
            tunel=TunelProbny("krytyczne"),
        )
        wyniki = {w["id"]: w for w in connections.testuj(self.u, sondy)}
        self.assertEqual(wyniki["ssh:danaco-server"]["naprawa"]["id"], "ssh-odnow")
        self.assertEqual(wyniki["tunel"]["naprawa"]["id"], "tunel-restart")
        self.assertEqual(wyniki["too-wss"]["naprawa"]["id"], "caddy-przeladuj")
        self.assertEqual(wyniki["too-ws"]["stan"], "ok")
        self.assertEqual(wyniki["komputer"]["stan"], "uwaga")
        self.assertIsNone(wyniki["komputer"]["naprawa"])
        self.assertIn("WireGuard", wyniki["komputer"]["rada"])
        for w in wyniki.values():
            self.assertTrue(w["naprawa"] is None or w["naprawa"]["id"] in connections.NAPRAWY)

    def test_test_jednego_polaczenia_i_brak_too_bez_jednostki(self) -> None:
        sondy = sondy_probne(jednostki={"danaco-caddy.service": "not-found|inactive", "caddy.service": "not-found|inactive", connections.JEDNOSTKA_TOO: "not-found|inactive"})
        wyniki = connections.testuj(self.u, sondy)
        self.assertFalse({"caddy", "too-api", "too-ws", "too-wss"} & {w["id"] for w in wyniki})
        self.assertEqual([w["id"] for w in connections.testuj(self.u, sondy_probne(), "dns")], ["dns"])

    def test_wyjatek_w_tescie_nie_zatrzymuje_pozostalych(self) -> None:
        def zepsuty() -> tuple[bool, str]:
            raise RuntimeError("x")
        wyniki = {w["id"]: w for w in connections.testuj(self.u, sondy_probne(dns=zepsuty))}
        self.assertEqual(wyniki["dns"]["stan"], "blad")
        self.assertIn("RuntimeError", wyniki["dns"]["wynik"])
        self.assertEqual(wyniki["github"]["stan"], "ok")

    def test_siec_prywatna_odrzuca_odpowiedz_innego_serwera(self) -> None:
        sondy = sondy_probne(http_get=lambda adres, sciezka: (200, {"serwer": "obcy"}, "HTTP 200"))
        wynik = connections.testuj(self.u, sondy, "siec:danaco-server")[0]
        self.assertEqual(wynik["stan"], "blad")
        self.assertEqual(wynik["naprawa"]["id"], "tunel-restart")


class TestWebSocket(unittest.TestCase):
    """Prawdziwe uzgodnienie na lokalnym gnieździe: 101 z poprawnym Sec-WebSocket-Accept i pierwsza ramka `auth.challenge`."""

    def serwer(self, odpowiedz: Any) -> int:
        gniazdo = socket.socket()
        gniazdo.bind(("127.0.0.1", 0))
        gniazdo.listen(1)
        self.addCleanup(gniazdo.close)

        def obsluz() -> None:
            klient, _ = gniazdo.accept()
            with klient:
                dane = b""
                while b"\r\n\r\n" not in dane:
                    dane += klient.recv(4096)
                klucz = next(w.split(b":", 1)[1].strip() for w in dane.split(b"\r\n") if w.lower().startswith(b"sec-websocket-key"))
                klient.sendall(odpowiedz(klucz.decode()))
                klient.recv(64)
        threading.Thread(target=obsluz, daemon=True).start()
        return gniazdo.getsockname()[1]

    @staticmethod
    def akceptuj(klucz: str, tresc: bytes) -> bytes:
        import base64
        import hashlib
        akcept = base64.b64encode(hashlib.sha1((klucz + connections.GUID_WEBSOCKET).encode()).digest())
        return b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: " + akcept + b"\r\n\r\n" + bytes([0x81, len(tresc)]) + tresc

    def test_wyzwanie_uwierzytelnienia(self) -> None:
        port = self.serwer(lambda k: self.akceptuj(k, b'{"type":"auth.challenge","payload":{}}'))
        self.assertEqual(connections.websocket("127.0.0.1", port, "/ws", False), (True, "uzgodnienie 101 i wyzwanie uwierzytelnienia"))

    def test_brak_przelaczenia_i_inna_wiadomosc(self) -> None:
        port = self.serwer(lambda k: b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\n\r\n")
        ok, opis = connections.websocket("127.0.0.1", port, "/ws", False)
        self.assertFalse(ok)
        self.assertIn("502", opis)
        port = self.serwer(lambda k: self.akceptuj(k, b'{"type":"error"}'))
        self.assertEqual(connections.websocket("127.0.0.1", port, "/ws", False), (False, "pierwsza wiadomość to nie wyzwanie uwierzytelnienia (error)"))

    def test_odrzucone_polaczenie(self) -> None:
        gniazdo = socket.socket()
        gniazdo.bind(("127.0.0.1", 0))
        port = gniazdo.getsockname()[1]
        gniazdo.close()
        self.assertEqual(connections.websocket("127.0.0.1", port, "/ws", False), (False, "połączenie odrzucone (nic nie słucha na porcie)"))


class TestNaprawyPolaczen(PodstawaAkcji):
    def setUp(self) -> None:
        super().setUp()
        self.tunel = TunelProbny("krytyczne")
        self.restarty_tunelu = 0

        def restart_tunelu() -> list[str]:
            self.restarty_tunelu += 1
            self.tunel.poziom = "ok"
            return ["Tunel danaco-vrack uruchomiony ponownie (restart)."]
        self.akcje.dostep.uruchom_tunel_ponownie = restart_tunelu
        self.akcje.sondy_polaczen = lambda: sondy_probne(tunel=self.tunel)
        self.akcje.spij = lambda s: None

    def test_napraw_wszystkie_test_naprawa_ponowny_test_z_dziennikiem(self) -> None:
        przygotowanie = self.przygotuj("napraw-polaczenia")
        self.assertIn("Naprawić 1 połączenie na serwerze danaco-nexus?", przygotowanie["opis"])
        self.assertEqual(przygotowanie["ryzyko"], "srednie")
        self.assertEqual([s["etykieta"] for s in przygotowanie["szczegoly"]], ["Tunel danaco-vrack"])
        wynik = self.wykonaj(przygotowanie["token"])
        self.assertEqual(self.restarty_tunelu, 1)
        self.assertEqual(wynik["komunikat"], "Naprawiono 1 połączenie; ponowny test przeszedł.")
        self.assertEqual(wynik["szczegoly"], {"naprawione": 1, "bez_poprawy": 0})
        self.assertTrue(wynik["wiersze"][0].startswith("Test: Tunel danaco-vrack: nie działa"))
        self.assertTrue(wynik["wiersze"][1].startswith("Naprawa ("))
        self.assertTrue(wynik["wiersze"][2].startswith("Ponowny test: Tunel danaco-vrack: działa"))
        self.assertIn("napraw-polaczenia", self.dziennik_akcji())

    def test_nic_do_naprawy_i_brak_automatu(self) -> None:
        self.tunel.poziom = "ok"
        self.assertEqual(self.kod_bledu(self.przygotuj, "napraw-polaczenia"), "cel-niedozwolony")
        self.akcje.sondy_polaczen = lambda: sondy_probne(tunel=self.tunel, tcp=lambda host, port: (host != "10.77.0.10", "brak odpowiedzi"))
        with self.assertRaises(BladAkcji) as blad:
            self.przygotuj("napraw-polaczenia")
        self.assertIn("nie mają automatycznej naprawy", blad.exception.komunikat)
        self.assertIn("Komputer właściciela", blad.exception.komunikat)

    def test_naprawa_jednego_polaczenia_i_bledny_cel(self) -> None:
        self.assertEqual(self.kod_bledu(self.przygotuj, "napraw-polaczenia", {"polaczenie": "nieznane"}), "cel-zmienil-sie")
        self.assertEqual(self.kod_bledu(self.przygotuj, "napraw-polaczenia", {"polaczenie": "Zły Cel!"}), "zle-zadanie")
        self.assertEqual(self.kod_bledu(self.przygotuj, "napraw-polaczenia", {"inne": 1}), "zle-zadanie")
        przygotowanie = self.przygotuj("napraw-polaczenia", {"polaczenie": "tunel"})
        self.assertEqual(self.wykonaj(przygotowanie["token"])["szczegoly"]["naprawione"], 1)

    def test_naprawa_bez_poprawy_mowi_co_nadal_nie_dziala(self) -> None:
        self.akcje.dostep.uruchom_tunel_ponownie = lambda: ["Tunel uruchomiony ponownie."]
        wynik = self.wykonaj(self.przygotuj("napraw-polaczenia")["token"])
        self.assertEqual(wynik["komunikat"], "Naprawiono 0 z 1; nadal nie działa: Tunel danaco-vrack.")
        self.assertEqual(sum(1 for w in wynik["wiersze"] if w.startswith("Ponowny test")), 1)

    def wpis_wykonania(self) -> dict:
        return next(w for w in self.dziennik.ostatnie_akcje(20) if w.get("akcja") == "napraw-polaczenia" and w.get("zdarzenie") == "wykonanie")

    def test_udana_naprawa_ma_skutek_ok_i_wynik_ok_w_historii(self) -> None:
        wynik = self.wykonaj(self.przygotuj("napraw-polaczenia")["token"])
        self.assertEqual(wynik["skutek"], "ok")
        wpis = self.wpis_wykonania()
        self.assertEqual((wpis["wynik"], wpis["skutek"]), ("ok", "ok"))

    def test_naprawa_bez_poprawy_ma_skutek_brak_i_nie_jest_ok_w_historii(self) -> None:
        # Komunikat mówił „nadal nie działa”, a historia zapisywała zielone „ok”.
        self.akcje.dostep.uruchom_tunel_ponownie = lambda: ["Tunel uruchomiony ponownie."]
        wynik = self.wykonaj(self.przygotuj("napraw-polaczenia")["token"])
        self.assertEqual(wynik["skutek"], "brak")
        self.assertTrue(wynik["ok"])
        wpis = self.wpis_wykonania()
        self.assertEqual((wpis["wynik"], wpis["skutek"]), ("blad:brak-skutku", "brak"))
        self.assertEqual(repair_history.rodzaj_wyniku(wpis["wynik"]), "nieudane")

    def test_naprawa_poprawiajaca_czesc_polaczen_ma_skutek_czesciowo(self) -> None:
        # Tunel wraca po restarcie, a DNS nadal nie odpowiada: jedna z dwóch napraw przyniosła skutek.
        self.akcje.sondy_polaczen = lambda: sondy_probne(tunel=self.tunel, dns=lambda: (False, "brak odpowiedzi"))
        with mock.patch.object(self.akcje, "_wykonaj_naprawe_polaczenia", side_effect=lambda naprawa, w: self.akcje.dostep.uruchom_tunel_ponownie() and f"{naprawa} wykonana"):
            wynik = self.akcje._napraw_polaczenia({})
        self.assertEqual((wynik["skutek"], wynik["szczegoly"]), ("czesciowo", {"naprawione": 1, "bez_poprawy": 1}))
        self.assertIn("Naprawiono 1 z 2", wynik["komunikat"])

    def test_skutek_z_liczb(self) -> None:
        self.assertEqual([repair_verification.skutek_z_liczb(2, n) for n in (2, 1, 0)], ["ok", "czesciowo", "brak"])
        self.assertEqual(repair_verification.skutek_z_liczb(0, 0), "ok")

    def test_test_polaczen_to_odczyt_bez_tokenu(self) -> None:
        self.assertEqual(self.kod_bledu(self.przygotuj, "testuj-polaczenia"), "zle-zadanie")
        dane = self.akcje.testuj_polaczenia("danaco-nexus")
        self.assertEqual(dane["serwer"], "danaco-nexus")
        self.assertEqual(dane["podsumowanie"]["do_naprawy"], 1)
        self.sasiedzi.odpowiedzi.append({"ok": True, "komunikat": "Sprawdzono połączenia.", "szczegoly": {"serwer": "danaco-server", "polaczenia": []}})
        self.assertEqual(self.akcje.testuj_polaczenia("danaco-server")["serwer"], "danaco-server")
        self.assertEqual(self.sasiedzi.wyslane[-1][1]["akcja"], "testuj-polaczenia")

    def dziennik_akcji(self) -> str:
        return "\n".join(p.read_text(encoding="utf-8") for p in (self.katalog / "logi").rglob("*") if p.is_file())


if __name__ == "__main__":
    unittest.main()
