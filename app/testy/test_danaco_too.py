"""Danaco Too (domeny/danaco_too/danaco_too.py): podpis żądań zgodny z rdzeniem, parowanie, stan, rotacja klucza,
rozmowa przez strumień SSE i odłączenie — wobec atrapy rdzenia HTTP (bez prawdziwego rdzenia); trasy `/api/danaco-too/*`
(`http/trasy/danaco_too.py`) wobec prawdziwego serwera HTTP z atrapą modułu domeny."""

import base64
import hashlib
import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from danaco_diagnostic import danaco_too
from danaco_diagnostic.http import bledy
from danaco_diagnostic.uwierzytelnianie import BladAkcji

from .test_serwer import PodstawaSerwera


class AtrapaRdzenia(BaseHTTPRequestHandler):
    """Rdzeń Too w miniaturze: sprawdza podpis ADR-12 każdego żądania kluczem zarejestrowanym przy parowaniu."""

    klucze: dict[str, str] = {}
    wiadomosci: list[dict] = []
    bledne_podpisy = 0

    def log_message(self, *a):
        pass

    def _cialo(self) -> bytes:
        return self.rfile.read(int(self.headers.get("Content-Length") or 0))

    def _podpis_ok(self, cialo: bytes, klucz_b64: str | None = None) -> bool:
        urz = self.headers.get("X-Too-Device", "")
        klucz = klucz_b64 or self.klucze.get(urz)
        if not klucz:
            return False
        tekst = "\n".join(["DANACO-TOO-V1", self.command, self.path, hashlib.sha256(cialo).hexdigest(),
                           self.headers["X-Too-Timestamp"], self.headers["X-Too-Nonce"], urz]).encode()
        try:
            Ed25519PublicKey.from_public_bytes(base64.b64decode(klucz)).verify(base64.b64decode(self.headers["X-Too-Signature"]), tekst)
            return True
        except Exception:  # noqa: BLE001
            type(self).bledne_podpisy += 1
            return False

    def _json(self, kod: int, dane) -> None:
        tresc = json.dumps(dane).encode()
        self.send_response(kod)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(tresc)))
        self.end_headers()
        self.wfile.write(tresc)

    def do_GET(self):
        if self.path == "/api/zdrowie":
            return self._json(200, {"status": "ok", "version": "0.2.0", "sha": "test"})
        if not self._podpis_ok(b""):
            return self._json(401, {"code": "E_UNAUTHORIZED", "message": "zły podpis"})
        if self.path == "/api/stan":
            return self._json(200, {"lastSeq": 7, "pendingDecisions": 1, "pendingJobs": 0, "activeAgents": 0, "conversations": 3,
                                    "modelAccounts": {"mode": "normalny", "available": 2, "total": 5, "queue": [], "switches24h": 1, "recent": []}})
        if self.path == "/api/urzadzenia":
            return self._json(200, {"items": [{"id": d, "name": "panel", "type": "browser", "level": "browser"} for d in self.klucze]})
        if self.path.startswith("/api/zdarzenia"):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for typ, ladunek in (("chat.chunk", {"conversationId": "r1", "index": 0, "text": "Rdzeń "}),
                                 ("chat.chunk", {"conversationId": "inna", "index": 0, "text": "obca"}),
                                 ("chat.chunk", {"conversationId": "r1", "index": 1, "text": "działa."}),
                                 ("chat.end", {"conversationId": "r1", "reason": "complete", "chunks": 2})):
                self.wfile.write(f"data: {json.dumps({'type': typ, 'payload': ladunek})}\n\n".encode())
            return None
        return self._json(404, {"code": "E_NOT_FOUND"})

    def do_POST(self):
        cialo = self._cialo()
        dane = json.loads(cialo or b"{}")
        if self.path == "/api/urzadzenia/rejestracja":
            if dane.get("pairingCode") != "ABCDE23456":
                return self._json(400, {"code": "E_PAIRING_CODE_INVALID", "message": "Kod parowania jest nieprawidłowy."})
            if self.headers.get("X-Too-Device") != "register" or not self._podpis_ok(cialo, dane["publicKey"]):
                return self._json(401, {"code": "E_UNAUTHORIZED"})
            self.klucze["urz-1"] = dane["publicKey"]
            return self._json(201, {"deviceId": "urz-1", "level": "browser", "contractVersion": "0.3.0"})
        if not self._podpis_ok(cialo):
            return self._json(401, {"code": "E_UNAUTHORIZED", "message": "zły podpis"})
        if self.path == "/api/urzadzenia/klucz":
            nowy = dane["newPublicKey"]
            Ed25519PublicKey.from_public_bytes(base64.b64decode(nowy)).verify(base64.b64decode(dane["proof"]), f"DANACO-TOO-KEY-V1\nurz-1\n{nowy}".encode())
            self.klucze["urz-1"] = nowy
            return self._json(200, {"deviceId": "urz-1"})
        if self.path == "/api/rozmowy":
            return self._json(201, {"conversationId": "r1"})
        if self.path == "/api/rozmowy/r1/wiadomosci":
            self.wiadomosci.append(dane)
            return self._json(202, {"accepted": True})
        if self.path == "/api/urzadzenia/urz-1/odwolaj":
            self.klucze.pop("urz-1", None)
            return self._json(200, {"revoked": True})
        return self._json(404, {"code": "E_NOT_FOUND"})


class TestDanacoToo(unittest.TestCase):
    def setUp(self) -> None:
        AtrapaRdzenia.klucze = {}
        AtrapaRdzenia.wiadomosci = []
        AtrapaRdzenia.bledne_podpisy = 0
        self.serwer = ThreadingHTTPServer(("127.0.0.1", 0), AtrapaRdzenia)
        threading.Thread(target=self.serwer.serve_forever, daemon=True).start()
        self.addCleanup(self.serwer.server_close)
        self.addCleanup(self.serwer.shutdown)
        adres = f"http://127.0.0.1:{self.serwer.server_address[1]}"
        p = mock.patch.object(danaco_too, "ADRES_RDZENIA", adres)
        p.start()
        self.addCleanup(p.stop)
        for nazwa, wynik in (("_jednostki", []), ("_dziennik", []), ("_wydania", {"dostepne": False}), ("_konta_pomiar", {"dostepne": False})):
            q = mock.patch.object(danaco_too, nazwa, return_value=wynik)
            q.start()
            self.addCleanup(q.stop)
        katalog = tempfile.TemporaryDirectory()
        self.addCleanup(katalog.cleanup)
        self.dane = Path(katalog.name)

    def test_tekst_podpisu_zgodny_z_rdzeniem(self) -> None:
        t = danaco_too.tekst_podpisu("get", "/api/stan?x=1", b"", 100, "n" * 20, "urz")
        self.assertEqual(t.split(b"\n")[:3], [b"DANACO-TOO-V1", b"GET", b"/api/stan?x=1"])
        self.assertEqual(t.split(b"\n")[3], hashlib.sha256(b"").hexdigest().encode())

    def test_bez_polaczenia_stan_pokazuje_rdzen_i_brak_polaczenia(self) -> None:
        s = danaco_too.stan(self.dane)
        self.assertTrue(s["zdrowie"]["ok"])
        self.assertFalse(s["polaczenie"]["polaczony"])
        with self.assertRaises(danaco_too.BladToo):
            danaco_too.rozmowa(self.dane, "pytanie", None)

    def test_parowanie_stan_rotacja_rozmowa_odlaczenie(self) -> None:
        with self.assertRaises(danaco_too.BladToo) as zly:
            danaco_too.polacz(self.dane, "ZZZZZ-99999", "panel")
        self.assertEqual(zly.exception.kod, "E_PAIRING_CODE_INVALID")
        wynik = danaco_too.polacz(self.dane, "abcde-23456", "Panel testowy")
        self.assertEqual(wynik["deviceId"], "urz-1")
        plik = self.dane / "danaco-too" / "urzadzenie.json"
        self.assertEqual(oct(plik.stat().st_mode & 0o777), "0o600")
        s = danaco_too.stan(self.dane)
        self.assertTrue(s["polaczenie"]["polaczony"])
        self.assertEqual(s["rdzen"]["modelAccounts"]["available"], 2)
        self.assertEqual(len(s["urzadzenia"]), 1)
        self.assertNotIn("klucz", json.dumps(s))  # klucz prywatny nigdy w odpowiedzi
        stary = json.loads(plik.read_text())["klucz"]
        danaco_too.rotacja_klucza(self.dane)
        self.assertNotEqual(json.loads(plik.read_text())["klucz"], stary)
        r = danaco_too.rozmowa(self.dane, "Jak rdzeń?", None)
        self.assertEqual((r["rozmowa"], r["odpowiedz"], r["powod"]), ("r1", "Rdzeń działa.", "complete"))
        self.assertEqual(AtrapaRdzenia.wiadomosci[0]["text"], "Jak rdzeń?")
        self.assertEqual(AtrapaRdzenia.bledne_podpisy, 0)
        o = danaco_too.odlacz(self.dane)
        self.assertTrue(o["odwolano_w_rdzeniu"])
        self.assertFalse(plik.exists())

    def test_komunikaty_mowia_o_programie_a_nazwa_urzadzenia_ma_wartosc_domyslna(self) -> None:
        with self.assertRaises(danaco_too.BladToo) as bez_polaczenia:
            danaco_too.rozmowa(self.dane, "pytanie", None)
        self.assertEqual(bez_polaczenia.exception.komunikat, "Najpierw połącz program z Danaco Too kodem parowania.")
        with self.assertRaises(danaco_too.BladToo) as bez_klucza:
            danaco_too.rotacja_klucza(self.dane)
        self.assertEqual(bez_klucza.exception.komunikat, "Program nie jest połączony z Danaco Too.")
        danaco_too.polacz(self.dane, "ABCDE23456", "   ")
        zapis = json.loads((self.dane / "danaco-too" / "urzadzenie.json").read_text())
        self.assertEqual(zapis["nazwa"], "Danaco Diagnostic")

    def test_walidacja_wiadomosci(self) -> None:
        danaco_too.polacz(self.dane, "ABCDE23456", "")
        with self.assertRaises(danaco_too.BladToo):
            danaco_too.rozmowa(self.dane, "   ", None)
        with self.assertRaises(danaco_too.BladToo):
            danaco_too.rozmowa(self.dane, "x" * (danaco_too.MAKS_TEKSTU + 1), None)
        with self.assertRaises(danaco_too.BladToo):
            danaco_too.polacz(self.dane, "ABC", "")


class TestBleduToo(unittest.TestCase):
    def test_blad_too_jest_odmowa_akcji_z_kodem_i_komunikatem(self) -> None:
        """Trasy HTTP nie tłumaczą `BladToo` ręcznie: jako `BladAkcji` trafia do klienta z kodem, komunikatem i polami dodatkowymi."""
        blad = danaco_too.BladToo("niepolaczony", "Najpierw połącz program z Danaco Too kodem parowania.")
        self.assertIsInstance(blad, BladAkcji)
        self.assertEqual((blad.kod, blad.komunikat, blad.dodatkowe, str(blad)), ("niepolaczony", "Najpierw połącz program z Danaco Too kodem parowania.", {},
                                                                                "Najpierw połącz program z Danaco Too kodem parowania."))

    def test_odmowy_z_czasu_dzialania_dziedzicza_po_bledzie_akcji(self) -> None:
        with tempfile.TemporaryDirectory() as katalog, self.assertRaises(BladAkcji) as odmowa:
            danaco_too.rozmowa(Path(katalog), "pytanie", None)
        self.assertEqual(odmowa.exception.kod, "niepolaczony")


class TestTrasDanacoToo(PodstawaSerwera):
    """`/api/danaco-too/*` przez prawdziwy serwer HTTP: wymagana sesja, brak kontroli Origin, odmowy domeny jako odpowiedzi z kodem."""

    def setUp(self) -> None:
        super().setUp()
        self.naglowki = {"Origin": "null", "Authorization": "Bearer " + self.zaloguj()}

    def test_trasy_wymagaja_sesji_takze_od_narzedzi_lokalnych(self) -> None:
        for metoda, sciezka, tresc in (("GET", "/api/danaco-too/stan", None), ("POST", "/api/danaco-too/akcja", {"akcja": "odlacz"}),
                                       ("POST", "/api/danaco-too/rozmowa", {"tekst": "x"})):
            for naglowki in ({}, {"Origin": "null"}):
                with self.subTest(sciezka=sciezka, naglowki=naglowki):
                    status, _, dane = self.json(metoda, sciezka, tresc, naglowki)
                    self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))

    def test_stan_to_odczyt_z_modulu_domeny(self) -> None:
        with mock.patch("danaco_diagnostic.http.trasy.danaco_too.too.stan", return_value={"zdrowie": {"ok": True}}) as stan:
            status, _, dane = self.json("GET", "/api/danaco-too/stan", None, self.naglowki)
        self.assertEqual((status, dane), (200, {"ok": True, "zdrowie": {"ok": True}}))
        self.assertEqual(Path(stan.call_args.args[0]), Path(self.u.katalog_danych))

    def test_nieznane_dzialanie_i_odmowa_domeny_to_odpowiedzi_z_kodem(self) -> None:
        status, _, dane = self.json("POST", "/api/danaco-too/akcja", {"akcja": "nieznana"}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (400, "akcja-nieznana"))
        status, _, dane = self.json("POST", "/api/danaco-too/rozmowa", {"tekst": "pytanie"}, self.naglowki)
        self.assertEqual((status, dane["kod"], dane["ok"]), (500, "niepolaczony", False))
        with mock.patch("danaco_diagnostic.http.trasy.danaco_too.too.pomiar_kont", return_value={"uruchomiono": True}):
            status, _, dane = self.json("POST", "/api/danaco-too/akcja", {"akcja": "pomiar-kont"}, self.naglowki)
        self.assertEqual((status, dane), (200, {"ok": True, "uruchomiono": True}))

    def test_zle_zadanie_ma_kod_zle_zadanie(self) -> None:
        status, _, dane = self.json("POST", "/api/danaco-too/akcja", surowe=b"nie json", naglowki={**self.naglowki, "Content-Type": "application/json"})
        self.assertEqual((status, dane["kod"]), (400, "zle-zadanie"))


class KodyBledowDomeny(unittest.TestCase):
    def test_kody_bledow_domeny_zgadzaja_sie_z_tabela_serwera(self) -> None:
        """`KODY_BLEDOW` domeny to dokładnie kody odmów, które ma w tabeli serwera (ten sam status), i każdy rzucany w niej kod z tabeli jest wpisany."""
        import importlib
        import re
        from pathlib import Path

        domena = importlib.import_module("danaco_diagnostic.domeny.danaco_too")
        for kod, status in domena.KODY_BLEDOW.items():
            self.assertEqual(int(status), bledy.STATUSY_BLEDOW[kod], kod)
        rzucane = {kod for plik in Path(domena.__file__).parent.glob("*.py") for kod in re.findall(r'\bBlad[A-Za-z]*\("([a-z][a-z0-9-]*)"', plik.read_text(encoding="utf-8"))}
        self.assertEqual((rzucane & set(bledy.STATUSY_BLEDOW)) - set(domena.KODY_BLEDOW), set(), "kod rzucany w domenie, a nieobecny w KODY_BLEDOW")


if __name__ == "__main__":
    unittest.main()
