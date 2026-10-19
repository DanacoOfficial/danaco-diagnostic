import socket
import threading
import time
import unittest
from typing import Any

from danaco_diagnostic import polaczenia
from danaco_diagnostic.uwierzytelnianie import BladAkcji

from .podstawa import PrzypadekZKatalogiem, ustawienia_probne
from .test_akcje import PodstawaAkcji


class TunelProbny:
    def __init__(self, poziom: str = "ok", interfejs: str | None = "danaco-vrack", komputer: str | None = "10.77.0.10") -> None:
        self.poziom, self.interfejs, self._komputer = poziom, interfejs, komputer

    def stan(self) -> dict[str, Any]:
        return {"skonfigurowany": True, "poziom": self.poziom, "tekst": "działa" if self.poziom == "ok" else "brakuje połączenia z danaco-server"}

    def adres_peera(self, nazwa: str) -> str | None:
        return self._komputer if nazwa == "komputer" else None


def sondy_probne(**zmiany: Any) -> polaczenia.Sondy:
    jednostki = {"danaco-caddy.service": "loaded|active", "caddy.service": "not-found|inactive", polaczenia.JEDNOSTKA_TOO: "loaded|active"}
    domyslne = {
        "sprawdz_port": lambda host, port: (True, "port odpowiada"),
        "pobierz_http": lambda adres, sciezka: (200, {"serwer": "danaco-server", "wersja_programu": "abc", "version": "0.2.0"}, "HTTP 200"),
        "uzgodnij_websocket": lambda host, port, sciezka, tls: (True, "uzgodnienie 101 i wyzwanie uwierzytelnienia"),
        "sprawdz_ssh": lambda konto, alias: (True, "zalogowano kluczem"),
        "rozwiaz_nazwe": lambda: (True, "github.com → 1 adr."),
        "wykonawca": lambda argv, czas: (1, ""),
        "tunel": TunelProbny(),
        "jednostki": jednostki,
    }
    domyslne.update(zmiany)
    return polaczenia.Sondy(**domyslne)


class TestTestuPolaczen(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.u = ustawienia_probne(self.katalog, sasiedzi=[{"serwer": "danaco-server", "adresy": ["http://10.77.0.1:8960"], "ssh": "danaco-server", "ssh_konto": "danaco-official"}])

    def test_wszystkie_polaczenia_dzialaja_w_stalej_kolejnosci(self) -> None:
        wyniki = polaczenia.testuj(self.u, sondy_probne())
        self.assertEqual([w["id"] for w in wyniki], ["ssh:danaco-server", "siec:danaco-server", "tunel", "komputer", "sshd", "dns", "github", "caddy", "too-api", "too-ws", "too-wss"])
        self.assertTrue(all(w["stan"] == "ok" and w["naprawa"] is None for w in wyniki))
        self.assertEqual(polaczenia.podsumowanie(wyniki), {"razem": 11, "dziala": 11, "nie_dziala": 0, "do_naprawy": 0})

    def test_bledy_maja_naprawe_z_zamknietej_listy_albo_rade(self) -> None:
        sondy = sondy_probne(
            sprawdz_ssh=lambda konto, alias: (False, "odmowa logowania kluczem (Permission denied)"),
            uzgodnij_websocket=lambda host, port, sciezka, tls: (not tls, "serwer nie przełączył się na WebSocket (HTTP/1.1 502 Bad Gateway)"),
            sprawdz_port=lambda host, port: (host != "10.77.0.10", "brak odpowiedzi w wyznaczonym czasie"),
            tunel=TunelProbny("krytyczne"),
        )
        wyniki = {w["id"]: w for w in polaczenia.testuj(self.u, sondy)}
        self.assertEqual(wyniki["ssh:danaco-server"]["naprawa"]["id"], "ssh-odnow")
        self.assertEqual(wyniki["tunel"]["naprawa"]["id"], "tunel-restart")
        self.assertEqual(wyniki["too-wss"]["naprawa"]["id"], "caddy-przeladuj")
        self.assertEqual(wyniki["too-ws"]["stan"], "ok")
        self.assertEqual(wyniki["komputer"]["stan"], "uwaga")
        self.assertIsNone(wyniki["komputer"]["naprawa"])
        self.assertIn("WireGuard", wyniki["komputer"]["rada"])
        for w in wyniki.values():
            self.assertTrue(w["naprawa"] is None or w["naprawa"]["id"] in polaczenia.NAPRAWY)

    def test_test_jednego_polaczenia_i_brak_too_bez_jednostki(self) -> None:
        sondy = sondy_probne(jednostki={"danaco-caddy.service": "not-found|inactive", "caddy.service": "not-found|inactive", polaczenia.JEDNOSTKA_TOO: "not-found|inactive"})
        wyniki = polaczenia.testuj(self.u, sondy)
        self.assertFalse({"caddy", "too-api", "too-ws", "too-wss"} & {w["id"] for w in wyniki})
        self.assertEqual([w["id"] for w in polaczenia.testuj(self.u, sondy_probne(), "dns")], ["dns"])

    def test_wyjatek_w_tescie_nie_zatrzymuje_pozostalych(self) -> None:
        def zepsuty() -> tuple[bool, str]:
            raise RuntimeError("x")
        wyniki = {w["id"]: w for w in polaczenia.testuj(self.u, sondy_probne(rozwiaz_nazwe=zepsuty))}
        self.assertEqual(wyniki["dns"]["stan"], "blad")
        self.assertIn("RuntimeError", wyniki["dns"]["wynik"])
        self.assertEqual(wyniki["github"]["stan"], "ok")

    def test_siec_prywatna_odrzuca_odpowiedz_innego_serwera(self) -> None:
        sondy = sondy_probne(pobierz_http=lambda adres, sciezka: (200, {"serwer": "obcy"}, "HTTP 200"))
        wynik = polaczenia.testuj(self.u, sondy, "siec:danaco-server")[0]
        self.assertEqual(wynik["stan"], "blad")
        self.assertEqual(wynik["naprawa"]["id"], "tunel-restart")

    def test_dawne_nazwy_sa_aliasami_nowych(self) -> None:
        """Nowe nazwy sond i wyniku (słownik P1 §2.1); dawne nazwy zostają aliasami do fali 3 (A04-16)."""
        for stara, nowa in (("tcp", "sprawdz_port"), ("http_get", "pobierz_http"), ("websocket", "uzgodnij_websocket"), ("ssh", "sprawdz_ssh"), ("dns", "rozwiaz_nazwe")):
            with self.subTest(nazwa=stara):
                self.assertIs(getattr(polaczenia, stara), getattr(polaczenia, nowa))
        self.assertIs(polaczenia.Wynik, polaczenia.WynikPolaczenia)
        self.assertEqual(polaczenia.WZOR_ID, polaczenia.WZOR_ID_POLACZENIA)
        self.assertEqual([p.name for p in polaczenia.Sondy.__dataclass_fields__.values()][:5], ["sprawdz_port", "pobierz_http", "uzgodnij_websocket", "sprawdz_ssh", "rozwiaz_nazwe"])


class TestWebSocket(unittest.TestCase):
    """Prawdziwe uzgodnienie na lokalnym gnieździe: 101 z poprawnym Sec-WebSocket-Accept i pierwsza ramka `auth.challenge`."""

    def serwer(self, odpowiedz: Any, zamknij_po_wyslaniu: bool = False) -> int:
        """Atrapa serwera WebSocket: odpowiada na uzgodnienie i czeka na ramkę zamknięcia od klienta albo (`zamknij_po_wyslaniu`) zamyka
        połączenie od razu po wysłaniu odpowiedzi — jak serwer, który padł w trakcie wysyłania pierwszej wiadomości."""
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
                if not zamknij_po_wyslaniu:
                    klient.recv(64)
        threading.Thread(target=obsluz, daemon=True).start()
        return gniazdo.getsockname()[1]

    @staticmethod
    def naglowki_101(klucz: str) -> bytes:
        import base64
        import hashlib
        akcept = base64.b64encode(hashlib.sha1((klucz + polaczenia.GUID_WEBSOCKET).encode()).digest())
        return b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: " + akcept + b"\r\n\r\n"

    def akceptuj(self, klucz: str, tresc: bytes) -> bytes:
        return self.naglowki_101(klucz) + bytes([0x81, len(tresc)]) + tresc

    def test_wyzwanie_uwierzytelnienia(self) -> None:
        port = self.serwer(lambda k: self.akceptuj(k, b'{"type":"auth.challenge","payload":{}}'))
        self.assertEqual(polaczenia.uzgodnij_websocket("127.0.0.1", port, "/ws", False), (True, "uzgodnienie 101 i wyzwanie uwierzytelnienia"))

    def test_wiadomosc_w_ramce_z_dwubajtowa_dlugoscia(self) -> None:
        tresc = b'{"type":"auth.challenge","payload":{"wypelnienie":"' + b"x" * 200 + b'"}}'
        port = self.serwer(lambda k: self.naglowki_101(k) + bytes([0x81, 126]) + len(tresc).to_bytes(2, "big") + tresc)
        self.assertEqual(polaczenia.uzgodnij_websocket("127.0.0.1", port, "/ws", False), (True, "uzgodnienie 101 i wyzwanie uwierzytelnienia"))

    def test_brak_przelaczenia_i_inna_wiadomosc(self) -> None:
        port = self.serwer(lambda k: b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\n\r\n")
        ok, opis = polaczenia.uzgodnij_websocket("127.0.0.1", port, "/ws", False)
        self.assertFalse(ok)
        self.assertIn("502", opis)
        port = self.serwer(lambda k: self.akceptuj(k, b'{"type":"error"}'))
        self.assertEqual(polaczenia.uzgodnij_websocket("127.0.0.1", port, "/ws", False), (False, "pierwsza wiadomość to nie wyzwanie uwierzytelnienia (error)"))

    def test_odrzucone_polaczenie(self) -> None:
        gniazdo = socket.socket()
        gniazdo.bind(("127.0.0.1", 0))
        port = gniazdo.getsockname()[1]
        gniazdo.close()
        self.assertEqual(polaczenia.uzgodnij_websocket("127.0.0.1", port, "/ws", False), (False, "połączenie odrzucone (nic nie słucha na porcie)"))

    def test_ucieta_ramka_i_zamkniecie_koncza_test_od_razu(self) -> None:
        """Serwer po 101 wysyła początek ramki z dwubajtową długością i zamyka połączenie: test kończy się czytelnym wynikiem, a nie pętlą bez końca (A04-03)."""
        for ucieta in (bytes([0x81, 126, 0x01]), bytes([0x81, 126, 0x00, 0x10]) + b"{"):
            with self.subTest(ramka=ucieta.hex()):
                port = self.serwer(lambda k, ucieta=ucieta: self.naglowki_101(k) + ucieta, zamknij_po_wyslaniu=True)
                poczatek = time.monotonic()
                wynik = polaczenia.uzgodnij_websocket("127.0.0.1", port, "/ws", False, limit_s=5.0)
                self.assertLess(time.monotonic() - poczatek, 2.0)
                self.assertEqual(wynik, (False, "połączenie zamknięte przed pierwszą wiadomością"))

    def test_ramka_z_osmiobajtowa_dlugoscia_jest_za_duza(self) -> None:
        port = self.serwer(lambda k: self.naglowki_101(k) + bytes([0x81, 127]) + (70_000).to_bytes(8, "big") + b"{")
        self.assertEqual(polaczenia.uzgodnij_websocket("127.0.0.1", port, "/ws", False), (False, "pierwsza wiadomość jest za duża"))
        port = self.serwer(lambda k: self.naglowki_101(k) + bytes([0x81, 126]) + (65_535).to_bytes(2, "big") + b"{", zamknij_po_wyslaniu=True)
        self.assertEqual(polaczenia.uzgodnij_websocket("127.0.0.1", port, "/ws", False), (False, "połączenie zamknięte przed pierwszą wiadomością"))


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
        self.akcje.sondy_polaczen = lambda: sondy_probne(tunel=self.tunel, sprawdz_port=lambda host, port: (host != "10.77.0.10", "brak odpowiedzi"))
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
