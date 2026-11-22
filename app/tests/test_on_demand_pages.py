# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import json
from typing import Any
from unittest import mock

from danaco_diagnostic import pages, on_demand_pages, page_probes
from danaco_diagnostic.context import Kontekst
from danaco_diagnostic.page_targets import Cel
from danaco_diagnostic.page_probes import Wynik
from danaco_diagnostic.authentication import BladAkcji

from .base import PrzypadekZKatalogiem, ustawienia_probne

CEL_WLASNY = Cel(id="https:a.example.pl", nazwa="a.example.pl", typ="https", grupa="witryny", rodzaj="witryna", host="a.example.pl", serwer="danaco-nexus")
CEL_SASIADA = Cel(id="https:b.example.pl", nazwa="b.example.pl", typ="https", grupa="witryny", rodzaj="witryna", host="b.example.pl", serwer="danaco-server", kody=(301,),
                  przekierowanie="https://c.example.pl/")


class TestSprawdzeniaNaZadanie(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.ustawienia = ustawienia_probne(self.katalog, strony={"wlaczone": True, "co_ile_s": 120, "nazwa_ehlo": "nexus.example.pl"})
        self.zapisz_stan({"strony": {"dostepne": True, "cele": [CEL_WLASNY.do_slownika(), CEL_SASIADA.do_slownika(), {"id": "uszkodzony"}]}})
        self.wywolania: list[tuple[str, str]] = []
        self.wynik = Wynik(kod=200, czas_ms=91, certyfikat_dni=40, certyfikat_do="2026-11-16T12:00:00Z", adres_ip="203.0.113.10", dns_adresy=["203.0.113.10"], dns_zgodny=True)

    def zapisz_stan(self, stan: Any) -> None:
        self.ustawienia.katalog_stanu.mkdir(parents=True, exist_ok=True)
        (self.ustawienia.katalog_stanu / on_demand_pages.NAZWA_PLIKU_STANU).write_text(json.dumps(stan), encoding="utf-8")

    def sonda(self, cel: Cel, resolwer: Any, ust: Any, ehlo: str) -> Wynik:
        self.wywolania.append((cel.id, ehlo))
        return self.wynik

    def sprawdz(self, parametry: Any) -> dict[str, Any]:
        with mock.patch.object(page_probes, "sprawdz", self.sonda):
            return on_demand_pages.sprawdz_teraz(Kontekst(self.ustawienia), parametry)

    def kod_bledu(self, parametry: Any) -> str:
        with self.assertRaises(BladAkcji) as kontekst:
            self.sprawdz(parametry)
        return kontekst.exception.kod

    def test_cel_wlasny_sprawdzany_lokalnie_z_ocena_jak_w_cyklu(self) -> None:
        wynik = self.sprawdz({"id": CEL_WLASNY.id})
        self.assertEqual(self.wywolania, [(CEL_WLASNY.id, "nexus.example.pl")])
        self.assertEqual({k: wynik[k] for k in ("id", "sprawdzajacy", "droga", "stan", "powody", "kod", "czas_ms", "certyfikat_dni", "co_ile_s")},
                         {"id": CEL_WLASNY.id, "sprawdzajacy": "danaco-nexus", "droga": "lokalnie", "stan": "ok", "powody": [], "kod": 200, "czas_ms": 91, "certyfikat_dni": 40, "co_ile_s": 120})

    def test_cel_drugiego_serwera_z_zewnatrz_i_ocena_przekierowania(self) -> None:
        wynik = self.sprawdz({"id": CEL_SASIADA.id})
        self.assertEqual((wynik["droga"], wynik["stan"]), ("zewnatrz", "uwaga"))
        self.assertEqual(wynik["powody"], ["Strona odpowiada kodem 200, a powinna 301."])

    def test_wynik_nie_trafia_do_historii_stron(self) -> None:
        self.sprawdz({"id": CEL_WLASNY.id})
        self.assertFalse((self.ustawienia.katalog_danych / pages.NAZWA_PLIKU_HISTORII).exists())

    def test_nieznany_cel_i_zle_parametry(self) -> None:
        self.assertEqual(self.kod_bledu({"id": "https:obcy.example.pl"}), "cel-niedozwolony")
        for parametry in (None, {}, {"id": ""}, {"id": 5}, {"id": "x" * 301}, {"id": CEL_WLASNY.id, "host": "obcy.example.pl"}, ["x"]):
            with self.subTest(parametry=parametry):
                self.assertEqual(self.kod_bledu(parametry), "zle-zadanie")
        self.assertEqual(self.wywolania, [])

    def test_brak_stanu_albo_sprawdzania(self) -> None:
        (self.ustawienia.katalog_stanu / on_demand_pages.NAZWA_PLIKU_STANU).unlink()
        self.assertEqual(self.kod_bledu({"id": CEL_WLASNY.id}), "blad-wykonania")
        self.zapisz_stan({"strony": {"dostepne": False, "powod": "Pierwsze sprawdzenie stron jeszcze trwa."}})
        self.assertEqual(self.kod_bledu({"id": CEL_WLASNY.id}), "cel-niedozwolony")
        self.zapisz_stan(["zepsuty"])
        self.assertEqual(self.kod_bledu({"id": CEL_WLASNY.id}), "cel-niedozwolony")

    def test_wylaczone_sprawdzanie_stron(self) -> None:
        self.ustawienia = ustawienia_probne(self.katalog, strony={"wlaczone": False})
        self.assertEqual(self.kod_bledu({"id": CEL_WLASNY.id}), "cel-niedozwolony")
