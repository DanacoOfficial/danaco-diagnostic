"""Trasy API asystenta: sesja i źródło żądania, strumień zdarzeń, limity rozmiaru, zatrzymanie oraz mowa."""

import dataclasses
import json
from typing import Any
from unittest import mock

from urllib.parse import quote

from danaco_diagnostic import asystent, asystent_rozmowy, asystent_zalaczniki
from danaco_diagnostic import serwer as serwer_modul
from danaco_diagnostic.asystent import Asystent
from danaco_diagnostic.dziennik import Dziennik
from danaco_diagnostic.ustawienia import Asystent as UstawieniaAsystenta
from danaco_diagnostic.ustawienia import Mowa

from .podstawa import zapisz_mock_code_cli
from .test_asystent import BLOK_AKCJI, KONTO_ASYSTENTA, KlientGooglePodstawiony, ProcesProbny, Uruchamiacz, polecenie_miejsca, strumien_prosty, tekst_delta, wiersz, wynik_ok
from .test_serwer import PodstawaSerwera

TRASY_Z_SESJA = (("GET", "/api/asystent/stan", None), ("GET", "/api/asystent/diagnoza", None), ("GET", "/api/asystent/rozmowa?id=0123456789abcdef", None), ("POST", "/api/asystent/plik?nazwa=a.log", None), ("GET", "/api/asystent/glosy", None), ("POST", "/api/asystent/zapytanie", {"pytanie": "a"}), ("POST", "/api/asystent/zatrzymaj", {}),
                 ("POST", "/api/asystent/mowa", {"tekst": "Dzień dobry."}))


class PodstawaApiAsystenta(PodstawaSerwera):
    def setUp(self) -> None:
        super().setUp()
        tokeny = self.katalog / "tokeny"
        tokeny.mkdir()
        (tokeny / "account-1").write_text("sk-ant-oat01-" + "C" * 70, encoding="utf-8")
        for nazwa in ("claude", "piper", "python-mowy"):
            (self.katalog / nazwa).write_text("#!/bin/sh\n", encoding="utf-8")
        (self.katalog / "claude").chmod(0o755)
        self.katalog_miejsca = self.katalog / "miejsce"
        code_cli = zapisz_mock_code_cli(self.katalog / "code-cli", polecenie_miejsca(self.katalog_miejsca, self.katalog / "claude"))
        ustawienia_asystenta = UstawieniaAsystenta(
            wlaczony=True, uzytkownik=KONTO_ASYSTENTA, code_cli=code_cli, tokeny=tokeny, katalog_roboczy=self.katalog / "asystent", program=("/opt/program",),
            mowa=Mowa(piper=self.katalog / "piper", python_rozpoznawania=self.katalog / "python-mowy", model_rozpoznawania=self.katalog / "model", google_klucz=self.katalog / "brak-klucza-google"),
        )
        (self.katalog / "model").mkdir()
        self.google = KlientGooglePodstawiony()
        self.u_asystenta = dataclasses.replace(self.u, asystent=ustawienia_asystenta)
        self.uruchamiacz = Uruchamiacz()
        self.polecenia: list[list[str]] = []
        for modul in (asystent, asystent_rozmowy):
            zalozenie = mock.patch.object(modul, "dziennik", Dziennik(wyslij=lambda p, t: None))
            zalozenie.start()
            self.addCleanup(zalozenie.stop)
        # Konto asystenta nie istnieje w każdym środowisku testów; ścieżkę zmiany właściciela sprawdza `test_asystent` na koncie istniejącym.
        for modul in (asystent, asystent_zalaczniki):
            zalozenie = mock.patch.object(modul, "moze_zmieniac_wlasciciela", return_value=False)
            zalozenie.start()
            self.addCleanup(zalozenie.stop)
        self.usluga.asystent = Asystent(lambda: self.u_asystenta, lambda: b'{"serwery": {}}', uruchom=self.uruchamiacz, polecenie=lambda argv, czas: (self.polecenia.append(argv) or (0, "")),
                                       fabryka_klienta_google=lambda klucz, ffmpeg, ffmpeg_zdalny=None: self.google)
        self.sesja = self.zaloguj()
        self.naglowki = {"Origin": "null", "Authorization": "Bearer " + self.sesja}

    def zdarzenia(self, tresc: bytes) -> list[dict[str, Any]]:
        return [json.loads(blok[6:]) for blok in tresc.decode("utf-8").split("\n\n") if blok.startswith("data: ")]


class TestAutoryzacji(PodstawaApiAsystenta):
    def test_trasy_wymagaja_sesji_nawet_z_adresu_lokalnego(self) -> None:
        for metoda, sciezka, tresc in TRASY_Z_SESJA:
            with self.subTest(sciezka=sciezka):
                status, _, dane = self.json(metoda, sciezka, tresc)
                self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
                status, _, dane = self.json(metoda, sciezka, tresc, {"Authorization": "Bearer zla-sesja"})
                self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
        status, _, dane = self.json("POST", "/api/asystent/rozpoznaj", surowe=b"RIFFx", naglowki={"Content-Type": "audio/webm"})
        self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
        status, _, dane = self.json("POST", "/api/asystent/plik?nazwa=a.log", surowe=b"x", naglowki={"Content-Type": "text/plain"})
        self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))

    def test_obce_zrodlo_zadania_jest_odrzucone(self) -> None:
        for sciezka, tresc in (("/api/asystent/zapytanie", {"pytanie": "a"}), ("/api/asystent/zatrzymaj", {}), ("/api/asystent/mowa", {"tekst": "a"})):
            status, _, dane = self.json("POST", sciezka, tresc, {"Origin": "http://zly.example", "Authorization": "Bearer " + self.sesja})
            self.assertEqual((status, dane["kod"]), (403, "zrodlo-niedozwolone"), sciezka)
        self.assertEqual(self.uruchamiacz.uzyte, [])

    def test_odczyt_stanu_nie_przedluza_sesji_a_zapytanie_przedluza(self) -> None:
        wygasa = lambda: self.uw._sesje[self.sesja].wygasa  # noqa: E731
        przed = wygasa()
        self.zegar.przesun(600)
        self.json("GET", "/api/asystent/stan", None, self.naglowki)
        self.assertEqual(wygasa(), przed)
        self.zapytanie("POST", "/api/asystent/zapytanie", {"pytanie": "a"}, self.naglowki)
        self.assertGreater(wygasa(), przed)


class TestStanuIZapytania(PodstawaApiAsystenta):
    def test_stan(self) -> None:
        status, naglowki, dane = self.json("GET", "/api/asystent/stan", None, self.naglowki)
        self.assertEqual(status, 200)
        self.assertEqual((dane["dostepny"], dane["aktywny"], [k["nazwa"] for k in dane["konta"]]), (True, False, ["account-1"]))
        self.assertEqual(naglowki["cache-control"], "no-store")

    def test_strumien_zdarzen_z_propozycja_naprawy(self) -> None:
        tekst = "Zalecam restart.\n\n" + BLOK_AKCJI
        self.uruchamiacz.procesy = [ProcesProbny([wiersz(type="system", subtype="init", session_id="s"), tekst_delta("Zalecam restart."), wynik_ok(tekst)])]
        status, naglowki, tresc = self.zapytanie("POST", "/api/asystent/zapytanie", {"pytanie": "Co z Caddy?", "ekran": {"trasa": "#/serwer/danaco-nexus", "tekst": "widok"}}, self.naglowki)
        self.assertEqual(status, 200)
        self.assertEqual(naglowki["content-type"], "text/event-stream; charset=utf-8")
        self.assertEqual(naglowki["cache-control"], "no-store")
        self.assertEqual(naglowki["access-control-allow-origin"], "null")
        zdarzenia = self.zdarzenia(tresc)
        self.assertEqual([z["typ"] for z in zdarzenia], ["start", "konto", "tekst", "koniec"])
        self.assertEqual(zdarzenia[-1]["propozycje"], [{"serwer": "danaco-nexus", "akcja": "restart-uslugi", "cel": {"jednostka": "danaco-caddy.service"}, "powod": "Usługa się zawiesza."}])

    def test_propozycja_spoza_listy_napraw_nie_dochodzi_do_strony(self) -> None:
        zla = '```akcja\n{"serwer": "danaco-nexus", "akcja": "rm-rf", "cel": {}}\n```'
        self.uruchamiacz.procesy = [ProcesProbny(strumien_prosty("Spróbuj." + zla)[:2] + [wynik_ok("Spróbuj.\n" + zla)])]
        _, _, tresc = self.zapytanie("POST", "/api/asystent/zapytanie", {"pytanie": "a"}, self.naglowki)
        self.assertEqual(self.zdarzenia(tresc)[-1]["propozycje"], [])

    def test_wyjatek_w_trakcie_strumienia_konczy_sie_zdarzeniem_bledu(self) -> None:
        def zepsuta(self_: Any) -> Any:
            yield {"typ": "start", "rozmowa": "0123456789abcdef"}
            raise RuntimeError("awaria wewnętrzna")
        with mock.patch.object(asystent.Przebieg, "zdarzenia", zepsuta), mock.patch("danaco_diagnostic.serwer.dziennik", Dziennik(wyslij=lambda p, t: None)):
            status, _, tresc = self.zapytanie("POST", "/api/asystent/zapytanie", {"pytanie": "a"}, self.naglowki)
        zdarzenia = self.zdarzenia(tresc)
        self.assertEqual((status, zdarzenia[-1]["typ"], zdarzenia[-1]["kod"]), (200, "blad", "blad-asystenta"))
        self.assertNotIn("awaria wewnętrzna", tresc.decode("utf-8"))
        self.assertFalse(self.usluga.asystent.widok_stanu()["aktywny"])

    def test_druga_odpowiedz_naraz_to_409(self) -> None:
        przebieg = self.usluga.asystent.rozpocznij(asystent.przygotuj_zapytanie({"pytanie": "zajmuje"}))
        try:
            status, _, dane = self.json("POST", "/api/asystent/zapytanie", {"pytanie": "b"}, self.naglowki)
            self.assertEqual((status, dane["kod"]), (409, "asystent-zajety"))
        finally:
            przebieg.zakoncz()

    def test_asystent_niedostepny_to_503(self) -> None:
        self.u_asystenta = dataclasses.replace(self.u, asystent=dataclasses.replace(self.u_asystenta.asystent, wlaczony=False))
        status, _, dane = self.json("POST", "/api/asystent/zapytanie", {"pytanie": "b"}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (503, "asystent-niedostepny"))
        self.assertFalse(self.json("GET", "/api/asystent/stan", None, self.naglowki)[2]["dostepny"])

    def test_zle_zadania(self) -> None:
        for tresc in ({"pytanie": ""}, {"pytanie": "x" * 4001}, {}, {"pytanie": "a", "rozmowa": "../x"}):
            status, _, dane = self.json("POST", "/api/asystent/zapytanie", tresc, self.naglowki)
            self.assertEqual((status, dane["kod"]), (400, "zle-zadanie"), tresc)
        status, _, dane = self.json("POST", "/api/asystent/zapytanie", None, {**self.naglowki, "Content-Type": "text/plain"}, surowe=b"pytanie")
        self.assertEqual((status, dane["kod"]), (400, "zle-zadanie"))

    def test_historia_rozmowy_po_przeladowaniu_i_po_restarcie_uslugi(self) -> None:
        _, _, tresc = self.zapytanie("POST", "/api/asystent/zapytanie", {"pytanie": "Co z Caddy?"}, self.naglowki)
        rozmowa = self.zdarzenia(tresc)[0]["rozmowa"]
        self.usluga.asystent = Asystent(lambda: self.u_asystenta, lambda: b'{"serwery": {}}', uruchom=self.uruchamiacz, polecenie=lambda argv, czas: (0, ""))
        status, naglowki, dane = self.json("GET", "/api/asystent/rozmowa?id=" + rozmowa, None, self.naglowki)
        self.assertEqual((status, dane["rozmowa"], naglowki["cache-control"]), (200, rozmowa, "no-store"))
        self.assertEqual([(w["rola"], w["tekst"]) for w in dane["wiadomosci"]], [("uzytkownik", "Co z Caddy?"), ("asystent", "Wszystko działa.")])

    def test_historia_nieznanej_rozmowy_jest_pusta_a_zly_identyfikator_odrzucony(self) -> None:
        status, _, dane = self.json("GET", "/api/asystent/rozmowa?id=ffffffffffffffff", None, self.naglowki)
        self.assertEqual((status, dane["rozmowa"], dane["wiadomosci"]), (200, None, []))
        for zly in ("", "?id=../../etc", "?id=FFFFFFFFFFFFFFFF"):
            status, _, dane = self.json("GET", "/api/asystent/rozmowa" + zly, None, self.naglowki)
            self.assertEqual((status, dane["kod"]), (400, "zle-zadanie"), zly)

    def test_odczyt_historii_nie_przedluza_sesji(self) -> None:
        wygasa = lambda: self.uw._sesje[self.sesja].wygasa  # noqa: E731
        przed = wygasa()
        self.zegar.przesun(600)
        self.json("GET", "/api/asystent/rozmowa?id=0123456789abcdef", None, self.naglowki)
        self.assertEqual(wygasa(), przed)

    def test_zerwane_polaczenie_zapisuje_przerwana_odpowiedz_i_zwalnia_asystenta(self) -> None:
        self.uruchamiacz.procesy = [ProcesProbny([wiersz(type="system", subtype="init", session_id="s"), tekst_delta("Zaczynam")])]
        with mock.patch.object(serwer_modul.Obsluga, "_zdarzenie_strumienia", side_effect=[None, BrokenPipeError()]):
            self.zapytanie("POST", "/api/asystent/zapytanie", {"pytanie": "długie"}, self.naglowki)
        rozmowa = next(iter(self.usluga.asystent._rozmowy))
        self.assertEqual([w["rola"] for w in self.usluga.asystent.historia(rozmowa)], ["uzytkownik", "asystent"])
        self.assertFalse(self.usluga.asystent.widok_stanu()["aktywny"])

    def test_limit_rozmiaru_zapytania_miesci_sie_w_granicy_caddy(self) -> None:
        self.assertLess(serwer_limit(), 64 * 1024)
        duze = {"pytanie": "a", "ekran": {"tekst": "ł" * 14000, "okno": "ł" * 3000, "zaznaczenie": "ł" * 1000, "trasa": "#/" + "a" * 280, "tytul": "t" * 200}}
        self.assertLess(len(json.dumps(duze, ensure_ascii=False).encode("utf-8")), serwer_limit())
        surowe = json.dumps(duze, ensure_ascii=False).encode("utf-8")
        status, _, tresc = self.zapytanie("POST", "/api/asystent/zapytanie", surowe=surowe, naglowki={**self.naglowki, "Content-Type": "application/json"})
        self.assertEqual(status, 200, tresc[:200])
        status, _, dane = self.json("POST", "/api/asystent/zapytanie", {"pytanie": "a", "ekran": {"tekst": "x" * (serwer_limit() + 10)}}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (400, "zle-zadanie"))

    def test_zatrzymaj_bez_odpowiedzi_i_z_odpowiedzia(self) -> None:
        self.assertEqual(self.json("POST", "/api/asystent/zatrzymaj", {}, self.naglowki)[2], {"ok": True, "zatrzymano": False})
        blokada = __import__("threading").Event()
        proces = ProcesProbny([wiersz(type="system", subtype="init", session_id="s")], blokuj=blokada)
        self.uruchamiacz.procesy = [proces]
        przebieg = self.usluga.asystent.rozpocznij(asystent.przygotuj_zapytanie({"pytanie": "a"}))
        try:
            przebieg._proces = proces
            self.assertEqual(self.json("POST", "/api/asystent/zatrzymaj", {}, self.naglowki)[2], {"ok": True, "zatrzymano": True})
            self.assertTrue(proces.zabity)
        finally:
            przebieg.zakoncz()
        self.assertIn(["systemctl", "stop", f"danaco-diagnostic-asystent-{self.u.port}.service"], self.polecenia)


def serwer_limit() -> int:
    from danaco_diagnostic import serwer
    return serwer.MAKS_TRESC_ASYSTENTA_B


class TestZalacznikowWApi(PodstawaApiAsystenta):
    def wyslij(self, nazwa: str, tresc: bytes, rozmowa: str = "", naglowki: dict[str, str] | None = None) -> tuple[int, dict[str, Any]]:
        adres = f"/api/asystent/plik?nazwa={quote(nazwa)}" + (f"&rozmowa={rozmowa}" if rozmowa else "")
        status, _, dane = self.json("POST", adres, surowe=tresc, naglowki={**(naglowki or self.naglowki), "Content-Type": "application/octet-stream"})
        return status, dane

    def test_plik_tekstowy_trafia_do_nowej_rozmowy_a_potem_do_pytania(self) -> None:
        status, dane = self.wyslij("../dziennik błędów.log", "Błąd: brak miejsca\n".encode())
        self.assertEqual((status, dane["ok"], dane["nazwa"], dane["rodzaj"]), (200, True, "01-dziennik_błędów.log", "tekst"))
        status, drugi = self.wyslij("zrzut.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 8, dane["rozmowa"])
        self.assertEqual((status, drugi["nazwa"], drugi["rozmowa"]), (200, "02-zrzut.png", dane["rozmowa"]))
        _, _, tresc = self.zapytanie("POST", "/api/asystent/zapytanie", {"pytanie": "Co z tym?", "rozmowa": dane["rozmowa"], "zalaczniki": [dane["nazwa"], drugi["nazwa"]]}, self.naglowki)
        self.assertEqual(self.zdarzenia(tresc)[0]["rozmowa"], dane["rozmowa"])
        tresc_dla_modelu = json.loads(self.uruchamiacz.uzyte[0].stdin.getvalue().split(b"\n")[0])["tresc"]
        self.assertIn("01-dziennik_błędów.log (tekst)", tresc_dla_modelu)
        self.assertIn("02-zrzut.png (obraz)", tresc_dla_modelu)

    def test_zle_pliki_i_zadania(self) -> None:
        for nazwa, tresc, status, kod in (
            ("program.exe", b"MZ", 415, "zalacznik-niedozwolony"), ("a.png", b"to nie obraz", 415, "zalacznik-niedozwolony"), ("a.txt", b"\x00\x01", 415, "zalacznik-niedozwolony"),
            ("a.txt", b"x" * (asystent_zalaczniki.MAKS_TEKSTU_ZALACZNIKA_B + 1), 413, "zalacznik-za-duzy"),
        ):
            self.assertEqual(self.wyslij(nazwa, tresc)[0], status, nazwa)
            self.assertEqual(self.wyslij(nazwa, tresc)[1]["kod"], kod, nazwa)
        self.assertEqual(self.wyslij("a.txt", b"")[1]["kod"], "zle-zadanie")
        self.assertEqual(self.wyslij("a.txt", b"x", "../../x")[1]["kod"], "zle-zadanie")
        status, _, dane = self.json("POST", "/api/asystent/plik", surowe=b"x", naglowki={**self.naglowki, "Content-Type": "text/plain"})
        self.assertEqual((status, dane["kod"]), (400, "zle-zadanie"))
        with mock.patch.object(serwer_modul, "MAKS_ZALACZNIKA_ASYSTENTA_B", 10):
            self.assertEqual(self.wyslij("a.txt", b"x" * 11)[1]["kod"], "zalacznik-za-duzy")

    def test_plik_o_bajt_za_duzy_dostaje_413_a_nie_zerwanie_polaczenia(self) -> None:
        status, dane = self.wyslij("a.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * (asystent_zalaczniki.MAKS_ZALACZNIKA_B - 7))
        self.assertEqual((status, dane["kod"]), (413, "zalacznik-za-duzy"))

    def test_obce_zrodlo_jest_odrzucone(self) -> None:
        status, dane = self.wyslij("a.txt", b"x", naglowki={"Origin": "http://zly.example", "Authorization": "Bearer " + self.sesja})
        self.assertEqual((status, dane["kod"]), (403, "zrodlo-niedozwolone"))

    def test_limit_pliku_miesci_sie_w_granicy_caddy_dla_nagran(self) -> None:
        self.assertLess(asystent_zalaczniki.MAKS_ZALACZNIKA_B, 8_000_000, "trasa wymaga w Caddy limitu co najmniej tak dużego jak trasa nagrań (8 MB)")


class TestMowyWApi(PodstawaApiAsystenta):
    def test_rozpoznawanie_zwraca_tekst(self) -> None:
        proces = ProcesProbny([])
        proces.wyjscie_binarne = json.dumps({"tekst": "Jak się ma serwer?"}).encode()
        self.uruchamiacz.procesy = [proces]
        status, _, dane = self.json("POST", "/api/asystent/rozpoznaj", surowe=b"RIFF-nagranie", naglowki={**self.naglowki, "Content-Type": "audio/webm"})
        self.assertEqual((status, dane), (200, {"ok": True, "tekst": "Jak się ma serwer?", "engine": "lokalnie"}))
        self.assertTrue(proces.stdin.getvalue().endswith(b"RIFF-nagranie"))

    def test_rozpoznawanie_google_zwraca_engine(self) -> None:
        self.google.dostepny_ = True
        status, _, dane = self.json("POST", "/api/asystent/rozpoznaj", surowe=b"RIFF-nagranie", naglowki={**self.naglowki, "Content-Type": "audio/webm"})
        self.assertEqual((status, dane), (200, {"ok": True, "tekst": "Jak się ma serwer?", "engine": "google"}))
        self.assertEqual(self.uruchamiacz.uzyte, [])

    def test_glosy_i_domyslny_glos(self) -> None:
        self.google.dostepny_ = True
        status, naglowki, dane = self.json("GET", "/api/asystent/glosy", None, self.naglowki)
        self.assertEqual(status, 200)
        self.assertEqual(naglowki["cache-control"], "no-store")
        self.assertEqual([g["id"] for g in dane["glosy"]], ["google:pl-PL-Chirp3-HD-Achernar", "google:pl-PL-Chirp3-HD-Aoede", "lokalny:pl_PL-gosia-medium"])
        self.assertEqual((dane["dostepna"], dane["glos_domyslny"]), (True, "google:pl-PL-Chirp3-HD-Achernar"))

    def test_synteza_google_zwraca_mp3_z_wybranym_glosem_i_tempem(self) -> None:
        self.google.dostepny_ = True
        status, naglowki, tresc = self.zapytanie("POST", "/api/asystent/mowa", {"tekst": "Dzień dobry.", "glos": "google:pl-PL-Chirp3-HD-Aoede", "tempo": 1.1}, self.naglowki)
        self.assertEqual((status, naglowki["content-type"], tresc[:2]), (200, "audio/mpeg", b"\xff\xf3"))
        self.assertEqual(self.google.wywolania, [("syntezuj", "Dzień dobry.", "google:pl-PL-Chirp3-HD-Aoede", 1.1)])
        for zle in ({"tekst": "a", "glos": 5}, {"tekst": "a", "tempo": 5}, {"tekst": "a", "tempo": "szybko"}, {"tekst": "a", "tempo": True}, {"tekst": "a", "glos": "../x"}):
            self.assertEqual(self.json("POST", "/api/asystent/mowa", zle, self.naglowki)[0], 400, zle)

    def test_rozpoznawanie_odrzuca_puste_i_za_duze_nagranie(self) -> None:
        self.assertEqual(asystent.MAKS_NAGRANIA_B, serwer_modul.MAKS_NAGRANIA_ASYSTENTA_B)
        self.assertLess(asystent.MAKS_NAGRANIA_B, 8_000_000, "limit Caddy dla tej trasy to 8 MB")
        with mock.patch.object(serwer_modul, "MAKS_NAGRANIA_ASYSTENTA_B", 100):
            for tresc in (b"", b"x" * 101):
                status, _, dane = self.json("POST", "/api/asystent/rozpoznaj", surowe=tresc, naglowki={**self.naglowki, "Content-Type": "audio/webm"})
                self.assertEqual((status, dane["kod"]), (400, "zle-zadanie"))
        self.assertEqual(self.uruchamiacz.uzyte, [])

    def test_rozpoznawanie_z_obcego_zrodla_jest_odrzucone(self) -> None:
        status, _, dane = self.json("POST", "/api/asystent/rozpoznaj", surowe=b"RIFFx", naglowki={"Origin": "http://zly.example", "Authorization": "Bearer " + self.sesja})
        self.assertEqual((status, dane["kod"]), (403, "zrodlo-niedozwolone"))

    def test_synteza_zwraca_dzwiek_wav(self) -> None:
        proces = ProcesProbny([])
        proces.wyjscie_binarne = b"RIFF\x00\x00\x00\x00WAVEdane"
        self.uruchamiacz.procesy = [proces]
        status, naglowki, tresc = self.zapytanie("POST", "/api/asystent/mowa", {"tekst": "Dzień dobry."}, self.naglowki)
        self.assertEqual((status, naglowki["content-type"], tresc[:4]), (200, "audio/wav", b"RIFF"))
        self.assertEqual(self.google.wywolania, [])
        self.assertEqual(self.zapytanie("POST", "/api/asystent/mowa", {"tekst": 5}, self.naglowki)[0], 400)

    def test_blad_syntezy_to_502(self) -> None:
        zly = ProcesProbny([], kod=1)
        zly.wyjscie_binarne = b""
        self.uruchamiacz.procesy = [zly]
        status, _, dane = self.json("POST", "/api/asystent/mowa", {"tekst": "Dzień dobry."}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (502, "mowa-blad"))
