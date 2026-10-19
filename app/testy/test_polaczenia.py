import socket
import threading
import time
import unittest
from typing import Any

from danaco_diagnostic import polaczenia
from danaco_diagnostic.akcje import zdalnie
from danaco_diagnostic.kontekst import BladZrodla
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

    def test_blad_naprawy_trafia_do_dziennika_krokow_a_nie_przerywa_ponownego_testu(self) -> None:
        def zepsuty_restart() -> list[str]:
            raise BladZrodla("Nie udało się odczytać stanu interfejsu.")
        self.akcje.dostep.uruchom_tunel_ponownie = zepsuty_restart
        wynik = self.wykonaj(self.przygotuj("napraw-polaczenia")["token"])
        self.assertEqual(wynik["komunikat"], "Naprawiono 0 z 1; nadal nie działa: Tunel danaco-vrack.")
        self.assertEqual(wynik["szczegoly"], {"naprawione": 0, "bez_poprawy": 1})
        self.assertIn("Naprawa (restart tunelu): nie udało się: Nie udało się odczytać stanu interfejsu.", wynik["wiersze"])
        self.assertTrue(wynik["wiersze"][-1].startswith("Ponowny test: Tunel danaco-vrack: nie działa"))

    def test_ponowny_test_czeka_miedzy_probami(self) -> None:
        """Po naprawie, która nie pomaga, test powtarza się trzykrotnie z przerwami `spij` (wstrzykiwanymi przez `Akcje`)."""
        self.akcje.dostep.uruchom_tunel_ponownie = lambda: ["Tunel uruchomiony ponownie."]
        przerwy: list[float] = []
        self.akcje.spij = przerwy.append
        self.wykonaj(self.przygotuj("napraw-polaczenia")["token"])
        self.assertEqual(przerwy, [2.0, 2.0])

    def dziennik_akcji(self) -> str:
        return "\n".join(p.read_text(encoding="utf-8") for p in (self.katalog / "logi").rglob("*") if p.is_file())


class TestModuluAkcjiPolaczen(PodstawaAkcji):
    """Etap 2d: akcje połączeń są w module domeny (`polaczenia.AKCJE`, `waliduj_cel`, `przygotuj`, `wykonaj`), a `Akcje` tylko je wywołuje."""

    def setUp(self) -> None:
        super().setUp()
        self.akcje.sondy_polaczen = lambda: sondy_probne(tunel=TunelProbny("krytyczne"))

    def test_modul_ogloszenia_akcje_odczytu_i_pojedynczej_naprawy(self) -> None:
        self.assertEqual(polaczenia.AKCJE, ("testuj-polaczenia", "napraw-polaczenia"))
        self.assertEqual((polaczenia.ODCZYTU, polaczenia.POJEDYNCZO), (("testuj-polaczenia",), ("napraw-polaczenia",)))

    def test_walidacja_celu_to_jedno_polaczenie_albo_wszystkie(self) -> None:
        for akcja in polaczenia.AKCJE:
            with self.subTest(akcja=akcja):
                self.assertEqual(polaczenia.waliduj_cel(akcja, {}), {})
                self.assertEqual(polaczenia.waliduj_cel(akcja, None), {})
                self.assertEqual(polaczenia.waliduj_cel(akcja, {"polaczenie": "ssh:danaco-server"}), {"polaczenie": "ssh:danaco-server"})
                for zly in ({"polaczenie": "Zły Cel!"}, {"polaczenie": 3}, {"polaczenie": "tunel", "x": 1}, {"inne": 1}, "tunel", ["tunel"]):
                    with self.assertRaises(BladAkcji) as blad:
                        polaczenia.waliduj_cel(akcja, zly)
                    self.assertEqual(blad.exception.kod, "zle-zadanie")

    def test_przygotowanie_testu_to_odmowa_bo_test_jest_odczytem(self) -> None:
        with self.assertRaises(BladAkcji) as blad:
            polaczenia.przygotuj(self.akcje._kontekst(), self.u, "testuj-polaczenia", {})
        self.assertEqual(blad.exception.kod, "zle-zadanie")

    def test_wykonanie_testu_zwraca_wyniki_podsumowanie_i_chwile_sprawdzenia(self) -> None:
        wynik = self.akcje.wykonaj_lokalnie("testuj-polaczenia", {})
        self.assertEqual(wynik["komunikat"], "Sprawdzono połączenia.")
        szczegoly = wynik["szczegoly"]
        self.assertEqual(szczegoly["serwer"], "danaco-nexus")
        self.assertRegex(szczegoly["sprawdzono"], r"^\d{4}-\d{2}-\d{2}T")
        self.assertEqual(szczegoly["podsumowanie"], polaczenia.podsumowanie(szczegoly["polaczenia"]))
        self.assertEqual(szczegoly["podsumowanie"]["nie_dziala"], 1)

    def test_wykonanie_testu_jednego_polaczenia(self) -> None:
        szczegoly = self.akcje.wykonaj_lokalnie("testuj-polaczenia", {"polaczenie": "tunel"})["szczegoly"]
        self.assertEqual([w["id"] for w in szczegoly["polaczenia"]], ["tunel"])
        bezposrednio = self.akcje.polaczenia_lokalnie("tunel")
        self.assertEqual(list(bezposrednio), list(szczegoly))
        self.assertEqual([w["id"] for w in bezposrednio["polaczenia"]], ["tunel"])

    def test_naprawa_wymaga_pojedynczego_wykonania(self) -> None:
        """Dwie naprawy naraz odmawiają: blokadę „jedna naraz” składa `Akcje` z listy `POJEDYNCZO` modułu."""
        blokada = self.akcje._w_toku["napraw-polaczenia"]
        self.assertTrue(blokada.acquire(blocking=False))
        try:
            self.assertEqual(self.kod_bledu(self.akcje.wykonaj_lokalnie, "napraw-polaczenia", {}), "cel-niedozwolony")
        finally:
            blokada.release()
        self.assertNotIn("testuj-polaczenia", self.akcje._w_toku)


class TestWykonaniaNaprawPolaczen(PodstawaAkcji):
    """Każda naprawa z zamkniętej listy `NAPRAWY` robi to, co obiecuje jej opis; kod napraw leży w module `polaczenia`."""

    def setUp(self) -> None:
        super().setUp()
        self.akcje.spij = lambda s: None

    def napraw(self, naprawa: str, polaczenie: str = "ssh:danaco-server") -> str:
        return polaczenia._wykonaj_jedna_naprawe(self.akcje._kontekst(), naprawa, {"id": polaczenie})

    def wykonawca_caddy(self, laduje: str = "loaded", kod_przeladowania: int = 0, tekst: str = "") -> None:
        def wykonawca(argv: list[str], czas_s: float) -> tuple[int, str]:
            self.polecenia.append(argv)
            if argv[:2] == ["systemctl", "show"]:
                return 0, f"LoadState={laduje}\nActiveState=active\n"
            if argv[:2] == ["systemctl", "reload"]:
                return kod_przeladowania, tekst
            return 1, ""
        self.akcje.wykonawca = wykonawca

    def test_ssh_odnow_zestawia_polaczenie_od_nowa_i_prosi_sasiada_o_klucze(self) -> None:
        self.sasiedzi.odpowiedzi.append({"ok": True, "komunikat": "Klucze zgadzają się ze wzorcem.", "szczegoly": {}})
        self.assertEqual(
            self.napraw("ssh-odnow"), "Połączenie SSH z danaco-server zestawione od nowa; serwer danaco-server: Klucze zgadzają się ze wzorcem.",
        )
        self.assertEqual(self.sasiedzi.rozlaczone, ["danaco-server"])
        self.assertEqual(self.sasiedzi.wyslane, [("danaco-server", {"akcja": "przywroc-klucze-ssh", "cel": {}, "tryb": "wykonaj"}, zdalnie.LIMIT_POLECENIA_ZDALNEGO_S)])

    def test_ssh_odnow_gdy_sasiad_odmawia_zostaje_zestawione_polaczenie_i_powod(self) -> None:
        self.sasiedzi.odpowiedzi.append({"ok": False, "kod": "cel-niedozwolony", "komunikat": "Brak wzorca dostępu."})
        self.assertEqual(
            self.napraw("ssh-odnow"),
            "Połączenie SSH z danaco-server zestawione od nowa; przywrócenie kluczy na danaco-server nie udało się: Brak wzorca dostępu.",
        )
        self.assertEqual(self.sasiedzi.rozlaczone, ["danaco-server"])

    def test_sshd_przywroc_oddaje_wiersze_albo_mowi_ze_nie_bylo_czego_przywracac(self) -> None:
        self.akcje.dostep.przywroc_sshd = lambda: ["Plik sshd_config przywrócony.", "Serwer SSH przeładowany."]
        self.assertEqual(self.napraw("sshd-przywroc"), "Plik sshd_config przywrócony. Serwer SSH przeładowany.")
        self.akcje.dostep.przywroc_sshd = lambda: []
        self.assertEqual(self.napraw("sshd-przywroc"), "Ustawienia SSH zgadzają się ze wzorcem; nie było czego przywracać.")

    def test_restart_dns_i_rdzenia_too_to_ponowne_uruchomienie_ich_uslug(self) -> None:
        for naprawa, jednostka in (("dns-restart", polaczenia.JEDNOSTKA_DNS), ("too-restart", polaczenia.JEDNOSTKA_TOO)):
            with self.subTest(naprawa=naprawa):
                self.stan_uslugi.update({"InvocationID": "aaa"})
                self.assertEqual(self.napraw(naprawa), f"Usługa {jednostka} została uruchomiona ponownie i działa.")
                self.assertIn(["systemctl", "restart", "--no-block", jednostka], self.polecenia)

    def test_przeladowanie_caddy_wola_systemctl_reload_na_wczytanej_jednostce(self) -> None:
        self.wykonawca_caddy()
        self.assertEqual(self.napraw("caddy-przeladuj"), "Ustawienia danaco-caddy.service przeładowane.")
        self.assertIn(["systemctl", "reload", "danaco-caddy.service"], self.polecenia)

    def test_przeladowanie_caddy_bez_uslugi_i_z_bledem_systemu(self) -> None:
        self.wykonawca_caddy(laduje="not-found")
        with self.assertRaises(BladAkcji) as blad:
            self.napraw("caddy-przeladuj")
        self.assertEqual((blad.exception.kod, blad.exception.komunikat), ("blad-wykonania", "Na tym serwerze nie ma usługi Caddy."))
        self.wykonawca_caddy(kod_przeladowania=1, tekst="Job failed.\n")
        with self.assertRaises(BladAkcji) as blad:
            self.napraw("caddy-przeladuj")
        self.assertEqual(blad.exception.komunikat, "Przeładowanie danaco-caddy.service nie powiodło się: Job failed..")

    def test_nieznana_naprawa_to_blad_akcji(self) -> None:
        with self.assertRaises(BladAkcji) as blad:
            self.napraw("nie-ma-takiej")
        self.assertEqual(blad.exception.kod, "akcja-nieznana")

    def test_wszystkie_naprawy_z_listy_maja_wykonanie(self) -> None:
        """Lista `NAPRAWY` i kod wykonania nie rozjeżdżają się: żadna naprawa z listy nie kończy się „nieznana naprawa”."""
        self.wykonawca_caddy()
        self.akcje.dostep.uruchom_tunel_ponownie = lambda: ["Tunel uruchomiony ponownie."]
        self.akcje.dostep.przywroc_sshd = lambda: []
        for naprawa in polaczenia.NAPRAWY:
            with self.subTest(naprawa=naprawa):
                self.sasiedzi.odpowiedzi.append({"ok": True, "komunikat": "ok", "szczegoly": {}})
                self.stan_uslugi.update({"InvocationID": "aaa"})
                try:
                    self.napraw(naprawa)
                except BladAkcji as blad:
                    self.assertNotEqual(blad.kod, "akcja-nieznana")


if __name__ == "__main__":
    unittest.main()
