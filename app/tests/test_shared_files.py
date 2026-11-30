# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Repozytorium plików: stan katalogów magazynu, wyszukiwanie po nazwie i treści, ulubione, zasady wysyłania i trasy API."""

import io
import json
import os
from typing import Any
from unittest import mock

from danaco_diagnostic import explorer as e
from danaco_diagnostic import shared_files as sf
from danaco_diagnostic.explorer import BladPliku, ZasadyKosza
from danaco_diagnostic.shared_files import UslugaPlikowWspolnych
from danaco_diagnostic.authentication import BladAkcji

from .base import PrzypadekZKatalogiem, ustawienia_probne
from .test_server import PodstawaSerwera

KATALOGI = [{"id": "skrzynka", "nazwa": "Skrzynka", "serwer": "danaco-server", "sciezka": "/srv/wspolne"},
            {"id": "nexus", "nazwa": "Nexus", "serwer": "danaco-nexus", "sciezka": "/srv/nexus"}]


class TestSzukaniaNaSerwerze(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.k = str(self.katalog)
        (self.katalog / "umowy").mkdir()
        (self.katalog / "umowy" / "umowa-najmu.txt").write_text("Umowa najmu lokalu\nczynsz: 2000 zł\nkaucja: 4000 zł\n", encoding="utf-8")
        (self.katalog / "umowy" / "notatka.md").write_text("nic o czynszu\n", encoding="utf-8")
        (self.katalog / "raport-czynsz.pdf").write_bytes(b"%PDF-\x00\x01 czynsz")
        (self.katalog / "wielki.log").write_text("czynsz\n" * 300_000, encoding="utf-8")
        os.symlink("/etc/hostname", self.katalog / "dowiazanie-czynsz")
        (self.katalog / "CZYNSZ-katalog").mkdir()

    def szukaj(self, wzor: str, nazwa: bool = True, tresc: bool = False) -> dict[str, Any]:
        return sf.szukaj({"sciezka": self.k, "wzor": wzor, "nazwa": nazwa, "tresc": tresc})

    def nazwy(self, wynik: dict[str, Any]) -> list[str]:
        return sorted(w["nazwa"] for w in wynik["wyniki"])

    def test_po_nazwie_bez_rozrozniania_wielkosci_liter(self) -> None:
        wynik = self.szukaj("czynsz")
        self.assertEqual(self.nazwy(wynik), ["CZYNSZ-katalog", "dowiazanie-czynsz", "raport-czynsz.pdf"])
        katalog = next(w for w in wynik["wyniki"] if w["nazwa"] == "CZYNSZ-katalog")
        self.assertEqual((katalog["typ"], katalog["rozmiar"]), ("katalog", None))
        self.assertEqual(next(w for w in wynik["wyniki"] if w["nazwa"] == "raport-czynsz.pdf")["dopasowanie"], ["nazwa"])

    def test_po_tresci_z_numerami_wierszy_i_pominieciem_binarnych_oraz_dowiazan(self) -> None:
        wynik = self.szukaj("czynsz", nazwa=False, tresc=True)
        nazwy = self.nazwy(wynik)
        self.assertIn("umowa-najmu.txt", nazwy)
        self.assertIn("notatka.md", nazwy)
        self.assertNotIn("raport-czynsz.pdf", nazwy)
        self.assertNotIn("dowiazanie-czynsz", nazwy)
        self.assertNotIn("wielki.log", nazwy)
        umowa = next(w for w in wynik["wyniki"] if w["nazwa"] == "umowa-najmu.txt")
        self.assertEqual(umowa["fragmenty"], [{"wiersz": 2, "tekst": "czynsz: 2000 zł"}])
        self.assertEqual(umowa["dopasowanie"], ["tresc"])

    def test_nazwa_i_tresc_naraz(self) -> None:
        wynik = self.szukaj("umowa", nazwa=True, tresc=True)
        umowa = next(w for w in wynik["wyniki"] if w["nazwa"] == "umowa-najmu.txt")
        self.assertEqual(umowa["dopasowanie"], ["nazwa", "tresc"])

    def test_limity_wynikow_i_czasu_oraz_bledy_danych(self) -> None:
        with mock.patch.object(sf, "MAKS_WYNIKOW", 1):
            wynik = self.szukaj("czynsz")
            self.assertEqual((len(wynik["wyniki"]), wynik["przerwane"]), (1, "limit-wynikow"))
        with mock.patch.object(sf, "LIMIT_SZUKANIA_S", -1.0):
            self.assertEqual(self.szukaj("czynsz")["przerwane"], "limit-czasu")
        for zle in ("", "   ", "x" * 201, None):
            with self.subTest(zle=zle), self.assertRaises(BladPliku) as kontekst:
                sf.szukaj({"sciezka": self.k, "wzor": zle, "nazwa": True})
            self.assertEqual(kontekst.exception.kod, "dane-niepoprawne")
        with self.assertRaises(BladPliku):
            self.szukaj("a", nazwa=False, tresc=False)
        with self.assertRaises(BladPliku) as kontekst:
            sf.szukaj({"sciezka": self.k + "/brak", "wzor": "a", "nazwa": True})
        self.assertEqual(kontekst.exception.kod, "nie-ma")
        with self.assertRaises(BladPliku) as kontekst:
            sf.szukaj({"sciezka": self.k + "/raport-czynsz.pdf", "wzor": "a", "nazwa": True})
        self.assertEqual(kontekst.exception.kod, "nie-katalog")

    def test_wykonawca_kieruje_tylko_swoja_operacje(self) -> None:
        dalej = mock.Mock(return_value=None)
        wykonaj = sf.wykonawca(dalej)
        wykonaj("lista", {}, ZasadyKosza(None), io.BytesIO(), io.BytesIO())
        dalej.assert_called_once()
        wynik = wykonaj("wspolne-szukaj", {"sciezka": self.k, "wzor": "umow", "nazwa": True}, ZasadyKosza(None), io.BytesIO(), io.BytesIO())
        self.assertEqual(self.nazwy(wynik), ["umowa-najmu.txt", "umowy"])
        with self.assertRaises(BladPliku):
            wykonaj("wspolne-szukaj", "nie-slownik", ZasadyKosza(None), io.BytesIO(), io.BytesIO())

    def test_przez_eksplorator_operacja_nie_istnieje_bez_wykonawcy(self) -> None:
        with self.assertRaises(BladPliku) as kontekst:
            e.wykonaj("wspolne-szukaj", {"sciezka": self.k}, ZasadyKosza(None), io.BytesIO(), io.BytesIO())
        self.assertEqual(kontekst.exception.kod, "operacja-nieznana")


class PodstawaUslugi(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.ustawienia = ustawienia_probne(self.katalog, pliki_wspolne={"katalogi": KATALOGI, "limit_wysylania_mb": 5, "maks_ulubionych": 3})
        self.pliki = mock.Mock()
        self.czas = 1_792_000_000.0
        self.usluga = UslugaPlikowWspolnych(lambda: self.ustawienia, self.pliki, zegar=lambda: self.czas)

    def kod(self, funkcja, *argumenty) -> str:
        with self.assertRaises(BladAkcji) as kontekst:
            funkcja(*argumenty)
        return kontekst.exception.kod


class TestStanuKatalogow(PodstawaUslugi):
    def test_przeglad_liczy_pliki_katalogi_i_rozmiar_oraz_zglasza_bledy_per_katalog(self) -> None:
        def odpowiedz(serwer, operacja, parametry, *reszta, **nazwane):
            if serwer == "danaco-nexus":
                raise BladAkcji("serwer-niedostepny", "Brak połączenia SSH z serwerem danaco-nexus.")
            return {"sciezka": parametry["sciezka"], "wpisy": [
                {"nazwa": "a.txt", "typ": "plik", "rozmiar": 100, "zmieniono": "2026-10-20T10:00:00Z"},
                {"nazwa": "b.txt", "typ": "plik", "rozmiar": 50, "zmieniono": "2026-10-21T10:00:00Z"},
                {"nazwa": "podkatalog", "typ": "katalog", "rozmiar": None, "zmieniono": "2026-10-19T10:00:00Z"}]}
        self.pliki.json.side_effect = odpowiedz
        wynik = self.usluga.przeglad()
        self.assertEqual(wynik["limit_wysylania_b"], 5 * 1024 * 1024)
        skrzynka, nexus = wynik["katalogi"]
        self.assertEqual((skrzynka["istnieje"], skrzynka["plikow"], skrzynka["katalogow"], skrzynka["rozmiar"]), (True, 2, 1, 150))
        self.assertEqual(skrzynka["zmieniono"], "2026-10-21T10:00:00Z")
        self.assertEqual((nexus["istnieje"], nexus["blad"]["kod"]), (False, "serwer-niedostepny"))
        self.assertEqual(wynik["ulubione"], [])

    def test_domyslnie_skrzynka_plikow_danaco_server(self) -> None:
        ustawienia = ustawienia_probne(self.katalog)
        domyslne = ustawienia.pliki_wspolne
        self.assertEqual([(k.id, k.serwer, k.sciezka) for k in domyslne.katalogi], [("skrzynka-plikow", "danaco-server", "/danaco-server/danaco-cloud")])
        self.assertEqual((domyslne.limit_wysylania_mb, domyslne.maks_ulubionych), (200, 200))


class TestSzukaniaWUsludze(PodstawaUslugi):
    def test_szuka_we_wszystkich_katalogach_i_tylko_w_wybranym(self) -> None:
        def odpowiedz(serwer, operacja, parametry, *reszta, **nazwane):
            self.assertEqual(operacja, "wspolne-szukaj")
            return {"wyniki": [{"sciezka": parametry["sciezka"] + "/x.txt", "nazwa": "x.txt", "typ": "plik", "rozmiar": 1, "zmieniono": "2026-10-21T10:00:00Z",
                                "dopasowanie": ["nazwa"], "fragmenty": []}], "przerwane": None}
        self.pliki.json.side_effect = odpowiedz
        wynik = self.usluga.wyszukaj({"zapytanie": " x ", "tryb": "oba"})
        self.assertEqual([(w["katalog"], w["serwer"]) for w in wynik["wyniki"]], [("skrzynka", "danaco-server"), ("nexus", "danaco-nexus")])
        parametry = self.pliki.json.call_args_list[0].args[2]
        self.assertEqual((parametry["wzor"], parametry["nazwa"], parametry["tresc"]), (" x ", True, True))
        wynik = self.usluga.wyszukaj({"zapytanie": "x", "tryb": "nazwa", "katalog": "nexus"})
        self.assertEqual(len(wynik["wyniki"]), 1)
        self.assertEqual(self.pliki.json.call_args.args[2]["tresc"], False)

    def test_blad_jednego_katalogu_nie_psuje_wynikow_drugiego(self) -> None:
        def odpowiedz(serwer, operacja, parametry, *reszta, **nazwane):
            if serwer == "danaco-nexus":
                raise BladAkcji("limit-czasu", "Za długo.")
            return {"wyniki": [], "przerwane": "limit-wynikow"}
        self.pliki.json.side_effect = odpowiedz
        wynik = self.usluga.wyszukaj({"zapytanie": "x"})
        self.assertTrue(wynik["przerwane"])
        self.assertEqual([b["katalog"] for b in wynik["bledy"]], ["nexus"])

    def test_zle_zapytania(self) -> None:
        for zadanie, kod in (({"zapytanie": ""}, "dane-niepoprawne"), ({"zapytanie": "x" * 201}, "dane-niepoprawne"), ({"zapytanie": "x", "tryb": "wszystko"}, "dane-niepoprawne"),
                             ({"zapytanie": "x", "katalog": "obcy"}, "nie-ma"), ({}, "dane-niepoprawne")):
            with self.subTest(zadanie=zadanie):
                self.assertEqual(self.kod(self.usluga.wyszukaj, zadanie), kod)
        self.pliki.json.assert_not_called()


class TestUlubionych(PodstawaUslugi):
    def test_dodawanie_usuwanie_i_stan_pliku(self) -> None:
        self.pliki.json.return_value = {"wpisy": [{"nazwa": "umowa.pdf", "typ": "plik", "rozmiar": 2048, "zmieniono": "2026-10-20T10:00:00Z"}]}
        wynik = self.usluga.ustaw_ulubiony({"serwer": "danaco-server", "sciezka": "/srv/wspolne/umowy/umowa.pdf", "ulubiony": True})
        self.assertEqual((wynik["ulubiony"], wynik["liczba"]), (True, 1))
        self.usluga.ustaw_ulubiony({"serwer": "danaco-server", "sciezka": "/srv/wspolne/brak.txt", "ulubiony": True})
        lista = self.usluga.ulubione()
        self.assertEqual([w["nazwa"] for w in lista], ["umowa.pdf", "brak.txt"])
        self.assertEqual((lista[0]["katalog"], lista[0]["istnieje"], lista[0]["rozmiar"]), ("skrzynka", True, 2048))
        self.assertEqual(lista[1]["istnieje"], False)
        self.pliki.json.return_value = {"wpisy": []}
        self.assertEqual([w["istnieje"] for w in self.usluga.ulubione()], [False, False])
        wynik = self.usluga.ustaw_ulubiony({"serwer": "danaco-server", "sciezka": "/srv/wspolne/umowy/umowa.pdf", "ulubiony": False})
        self.assertEqual(wynik["liczba"], 1)
        self.assertEqual([w["nazwa"] for w in self.usluga.ulubione()], ["brak.txt"])
        self.assertEqual(oct(os.stat(self.usluga.plik_ulubionych).st_mode & 0o777), "0o600")
        self.assertEqual(json.loads(self.usluga.plik_ulubionych.read_text(encoding="utf-8"))["ulubione"][0]["dodano"], "2026-10-14T17:46:40Z")

    def test_ponowne_dodanie_nie_dubluje_a_limit_jest_pilnowany(self) -> None:
        for numer in range(3):
            self.usluga.ustaw_ulubiony({"serwer": "danaco-server", "sciezka": f"/srv/wspolne/{numer}.txt", "ulubiony": True})
        self.usluga.ustaw_ulubiony({"serwer": "danaco-server", "sciezka": "/srv/wspolne/0.txt", "ulubiony": True})
        self.assertEqual(self.kod(self.usluga.ustaw_ulubiony, {"serwer": "danaco-server", "sciezka": "/srv/wspolne/4.txt", "ulubiony": True}), "limit-wpisow")
        self.pliki.json.side_effect = BladAkcji("serwer-niedostepny", "Brak połączenia.")
        lista = self.usluga.ulubione()
        self.assertEqual(len(lista), 3)
        self.assertTrue(all(w["istnieje"] is None for w in lista))

    def test_tylko_sciezki_w_katalogach_magazynu(self) -> None:
        for zadanie in ({"serwer": "danaco-server", "sciezka": "/etc/passwd", "ulubiony": True}, {"serwer": "danaco-nexus", "sciezka": "/srv/wspolne/a", "ulubiony": True},
                        {"serwer": "danaco-server", "sciezka": "/srv/wspolne", "ulubiony": True}, {"serwer": "danaco-server", "sciezka": "/srv/wspolne/../etc/passwd", "ulubiony": True},
                        {"serwer": "danaco-server", "sciezka": "/srv/wspolne-inny/a", "ulubiony": True}):
            with self.subTest(zadanie=zadanie):
                self.assertEqual(self.kod(self.usluga.ustaw_ulubiony, zadanie), "sciezka-chroniona")
        for zadanie in ({"serwer": "danaco-server", "sciezka": "wzgledna", "ulubiony": True}, {"serwer": "danaco-server", "sciezka": "/srv/wspolne/a"},
                        {"serwer": 1, "sciezka": "/srv/wspolne/a", "ulubiony": True}):
            with self.subTest(zadanie=zadanie):
                self.assertIn(self.kod(self.usluga.ustaw_ulubiony, zadanie), ("dane-niepoprawne", "sciezka-niepoprawna"))
        self.assertFalse(self.usluga.plik_ulubionych.exists())

    def test_uszkodzony_plik_ulubionych_to_pusta_lista(self) -> None:
        self.usluga.plik_ulubionych.parent.mkdir(parents=True)
        self.usluga.plik_ulubionych.write_text("{nie json", encoding="utf-8")
        self.assertEqual(self.usluga.ulubione(), [])
        self.usluga.plik_ulubionych.write_text(json.dumps({"ulubione": [{"serwer": "s", "sciezka": "/a"}, 5, {"serwer": "danaco-server", "sciezka": "/srv/wspolne/a", "dodano": "x"}]}), encoding="utf-8")
        self.pliki.json.return_value = {"wpisy": []}
        self.assertEqual([w["sciezka"] for w in self.usluga.ulubione()], ["/srv/wspolne/a"])


class TestWysylania(PodstawaUslugi):
    def test_do_katalogu_magazynu_w_limicie(self) -> None:
        self.usluga.sprawdz_wysylanie("skrzynka", "danaco-server", "/srv/wspolne", 1000)
        self.usluga.sprawdz_wysylanie("skrzynka", "danaco-server", "/srv/wspolne/podkatalog/", 5 * 1024 * 1024)

    def test_odmowy(self) -> None:
        self.assertEqual(self.kod(self.usluga.sprawdz_wysylanie, "skrzynka", "danaco-server", "/srv/wspolne", 5 * 1024 * 1024 + 1), "za-duzy")
        self.assertEqual(self.kod(self.usluga.sprawdz_wysylanie, "skrzynka", "danaco-server", "/etc", 1), "sciezka-chroniona")
        self.assertEqual(self.kod(self.usluga.sprawdz_wysylanie, "skrzynka", "danaco-server", "/srv/wspolne/../etc", 1), "sciezka-chroniona")
        self.assertEqual(self.kod(self.usluga.sprawdz_wysylanie, "skrzynka", "danaco-server", "/srv/wspolne-inny", 1), "sciezka-chroniona")
        self.assertEqual(self.kod(self.usluga.sprawdz_wysylanie, "skrzynka", "danaco-nexus", "/srv/wspolne", 1), "sciezka-chroniona")
        self.assertEqual(self.kod(self.usluga.sprawdz_wysylanie, "nexus", "danaco-server", "/srv/wspolne", 1), "sciezka-chroniona")
        self.assertEqual(self.kod(self.usluga.sprawdz_wysylanie, "nie-ma", "danaco-server", "/srv/wspolne", 1), "nie-ma")
        self.assertEqual(self.kod(self.usluga.sprawdz_wysylanie, "skrzynka", "danaco-server", "wzgledna", 1), "sciezka-niepoprawna")


class TestTrasAPI(PodstawaSerwera):
    def setUp(self) -> None:
        super().setUp()
        self.u = ustawienia_probne(self.katalog, haslo_modul=str(self.modul), adresy_strony=["http://127.0.0.1:18999"],
                                   pliki_wspolne={"katalogi": KATALOGI, "limit_wysylania_mb": 1, "maks_ulubionych": 10})
        self.usluga.ustawienia = self.u
        self.usluga.pliki = mock.Mock()
        self.usluga.pliki.json.return_value = {"sciezka": "/srv/wspolne", "wpisy": []}
        self.usluga.pliki_wspolne = UslugaPlikowWspolnych(lambda: self.u, self.usluga.pliki)
        self.naglowki = {"Origin": "null", "Authorization": "Bearer " + self.zaloguj()}

    def test_trasy_wymagaja_sesji(self) -> None:
        for trasa in ("overview", "search", "favorite"):
            status, _, dane = self.json("POST", "/api/shared-files/" + trasa, {"zapytanie": "x"}, {"Origin": "null"})
            self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"), trasa)
        self.usluga.pliki.json.assert_not_called()

    def test_przeglad_szukanie_i_ulubione(self) -> None:
        status, _, dane = self.json("POST", "/api/shared-files/overview", {}, self.naglowki)
        self.assertEqual(status, 200)
        self.assertEqual([k["id"] for k in dane["katalogi"]], ["skrzynka", "nexus"])
        self.assertEqual(dane["limit_wysylania_b"], 1024 * 1024)
        self.usluga.pliki.json.return_value = {"wyniki": [], "przerwane": None}
        status, _, dane = self.json("POST", "/api/shared-files/search", {"zapytanie": "umowa", "tryb": "nazwa"}, self.naglowki)
        self.assertEqual((status, dane["wyniki"]), (200, []))
        status, _, dane = self.json("POST", "/api/shared-files/search", {"zapytanie": ""}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (400, "dane-niepoprawne"))
        status, _, dane = self.json("POST", "/api/shared-files/favorite", {"serwer": "danaco-server", "sciezka": "/srv/wspolne/a.txt", "ulubiony": True}, self.naglowki)
        self.assertEqual((status, dane["ulubiony"]), (200, True))
        status, _, dane = self.json("POST", "/api/shared-files/favorite", {"serwer": "danaco-server", "sciezka": "/etc/passwd", "ulubiony": True}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (403, "sciezka-chroniona"))

    def wyslij(self, parametry: str, tresc: bytes = b"dane") -> tuple[int, dict[str, Any]]:
        status, _, surowe = self.zapytanie("POST", "/api/pliki/wyslij?" + parametry, naglowki={**self.naglowki, "Content-Type": "application/octet-stream"}, surowe=tresc)
        return status, json.loads(surowe)

    def test_wysylanie_do_magazynu_sprawdza_katalog_limit_i_zabrania_nadpisania(self) -> None:
        self.usluga.pliki.wyslij.return_value = {"sciezka": "/srv/wspolne/a.txt", "rozmiar": 4}
        status, dane = self.wyslij("serwer=danaco-server&katalog=/srv/wspolne&nazwa=a.txt&wspolne=skrzynka&nadpisz=1")
        self.assertEqual(status, 200)
        argumenty = self.usluga.pliki.wyslij.call_args.args
        self.assertEqual(argumenty[:4], ("danaco-server", "/srv/wspolne", "a.txt", 4))
        self.assertIs(argumenty[4], False)
        self.assertTrue(any("akcja=pliki-wyslij" in t and "wspolne" in t for _, t in self.wpisy))
        self.usluga.pliki.wyslij.reset_mock()
        status, dane = self.wyslij("serwer=danaco-server&katalog=/etc&nazwa=a.txt&wspolne=skrzynka")
        self.assertEqual((status, dane["kod"]), (403, "sciezka-chroniona"))
        status, dane = self.wyslij("serwer=danaco-server&katalog=/srv/wspolne&nazwa=a.txt&wspolne=skrzynka", b"x" * (1024 * 1024 + 1))
        self.assertEqual((status, dane["kod"]), (413, "za-duzy"))
        self.usluga.pliki.wyslij.assert_not_called()
        self.wyslij("serwer=danaco-server&katalog=/srv/inne&nazwa=a.txt&nadpisz=1")
        self.assertIs(self.usluga.pliki.wyslij.call_args.args[4], True)
