# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Edycja DNS w Cloudflare przez prawdziwy serwer HTTP usługi na mocku dostawcy: hasło przy każdej zmianie, porównanie przed/po, rekordy krytyczne, weryfikacja skutku,
historia z cofnięciem, token bez prawa edycji, odmowa przy zapisie. Żaden test nie dotyka prawdziwego DNS ani Cloudflare."""

import json

from danaco_diagnostic import management_actions, cloud_dns, cloud_dns_actions
from danaco_diagnostic.authentication import BladAkcji

from .mock_cloud import REC_APEX, REC_MAIL, REC_MX, REC_SPF, REC_TEST, REC_WWW, SECRET_VALUES, ZONE_A, ZONE_B
from .base import HASLO_PROBNE
from .test_cloud_routes import PodstawaTras

STATE = {"serwery": {"danaco-server": {"strony": {"cele": [
    {"host": "mail.e-kancelaria.app", "grupa": "poczta", "typ": "smtp"}, {"host": "www.e-kancelaria.app", "grupa": "witryny", "typ": "https"},
    {"host": "e-kancelaria.app", "grupa": "witryny", "typ": "https"}]}}}}
ZONE = "e-kancelaria.app"


class PodstawaDns(PodstawaTras):
    def setUp(self) -> None:
        super().setUp()
        self.usluga.zbiorczy = json.dumps(STATE).encode()
        self.usluga_chmury._state_source = lambda: STATE
        self.zapytania_dns: list[tuple[str, str]] = []
        self.odpowiedzi_dns: dict[tuple[str, str], list] = {}

        def lookup(nazwa: str, typ: str) -> list:
            self.zapytania_dns.append((nazwa, typ))
            return self.odpowiedzi_dns.get((nazwa, typ), [])
        self.usluga_chmury.lookup = lookup

    def cel(self, rekord: str | None = None, **pola) -> dict:
        return {"strefa_id": ZONE_A, **({"rekord_id": rekord} if rekord else {}), **pola}

    def rekord(self, rekord_id: str) -> dict:
        return next(r for r in self.api.records[ZONE_A] if r["id"] == rekord_id)

    def zmien(self, akcja: str, cel: dict, haslo: str | None = HASLO_PROBNE) -> tuple[int, dict, dict]:
        status, opis = self.przygotuj(akcja, cel)
        self.assertEqual(status, 200, opis)
        wykonanie, wynik = self.wykonaj(opis["token"], haslo)
        return wykonanie, wynik, opis

    def historia(self) -> list[dict]:
        _, _, dane = self.json("GET", "/api/cloud/dns/historia", naglowki=self.naglowki)
        return dane["wpisy"]


class TestHaslaIOkna(PodstawaDns):
    def test_kazda_zmiana_dns_wymaga_hasla_nawet_w_zalogowanej_sesji(self) -> None:
        cele = {cloud_dns.ACTION_CREATE: {"typ": "A", "nazwa": "n", "wartosc": "203.0.113.20"}, cloud_dns.ACTION_UPDATE: {"wartosc": "203.0.113.21"},
                cloud_dns.ACTION_DELETE: {}, cloud_dns.ACTION_PROXY: {"proxy": True}}
        for akcja, pola in cele.items():
            with self.subTest(akcja=akcja):
                status, opis = self.przygotuj(akcja, self.cel(None if akcja == cloud_dns.ACTION_CREATE else REC_TEST, **pola))
                self.assertEqual((status, opis["wymaga_hasla"]), (200, True), opis)
                status, odmowa = self.wykonaj(opis["token"])
                self.assertEqual((status, odmowa["kod"]), (403, "haslo-wymagane"))
                status, odmowa = self.wykonaj(self.przygotuj(akcja, self.cel(None if akcja == cloud_dns.ACTION_CREATE else REC_TEST, **pola))[1]["token"], "zle-haslo-xyz")
                self.assertEqual((status, odmowa["kod"]), (403, "zle-haslo"))
        self.assertEqual(self.api.writes, [], "bez hasła nic nie trafia do Cloudflare")

    def test_akcje_dns_tylko_lokalne_z_haslem_i_w_rejestrze(self) -> None:
        self.assertEqual(set(cloud_dns_actions.AKCJE), {"cloud.dns.create", "cloud.dns.update", "cloud.dns.delete", "cloud.dns.proxy-toggle"})
        self.assertTrue(set(cloud_dns_actions.AKCJE) <= management_actions.TYLKO_LOKALNIE)
        for akcja in cloud_dns_actions.AKCJE:
            self.assertTrue(management_actions.wymaga_hasla(self.u, akcja, {}), akcja)

    def test_okno_pokazuje_porownanie_przed_po_i_sprawdzenie_dns(self) -> None:
        status, opis = self.przygotuj(cloud_dns.ACTION_UPDATE, self.cel(REC_TEST, wartosc="203.0.113.77", ttl=600, komentarz="po zmianie"))
        wiersze = {s["etykieta"]: s["wartosc"] for s in opis["szczegoly"]}
        self.assertEqual((status, opis["ryzyko"], opis["krytyczne"]), (200, "srednie", None))
        self.assertEqual((wiersze["Wartość"], wiersze["TTL"], wiersze["Komentarz"], wiersze["Typ"]), ("203.0.113.9 → 203.0.113.77", "300 s → 600 s", "stary test → po zmianie", "bez zmian: A"))
        self.assertEqual((wiersze["Strefa"], wiersze["Rekord"], wiersze["Sprawdzenie w DNS"]), (ZONE, REC_TEST, "tak (1.1.1.1)"))
        self.assertIn("Zmienić rekord A test.e-kancelaria.app?", opis["opis"])
        self.assertEqual(self.api.writes, [])
        self.assertIn("poprzedni stan rekordu", opis["cofniecie"])

    def test_brak_zmian_i_zle_pola_to_400(self) -> None:
        status, odmowa = self.przygotuj(cloud_dns.ACTION_UPDATE, self.cel(REC_TEST, wartosc="203.0.113.9"))
        self.assertEqual((status, odmowa["kod"]), (400, "brak-zmian"))
        zle = [(cloud_dns.ACTION_UPDATE, self.cel(REC_TEST, wartosc="nie-ip")), (cloud_dns.ACTION_UPDATE, {**self.cel(REC_TEST), "obce": 1}), (cloud_dns.ACTION_UPDATE, {"rekord_id": REC_TEST}),
               (cloud_dns.ACTION_DELETE, self.cel("zly-id")), (cloud_dns.ACTION_PROXY, self.cel(REC_TEST, proxy="tak")), (cloud_dns.ACTION_CREATE, self.cel(None, typ="SRV", nazwa="a", wartosc="b")),
               (cloud_dns.ACTION_DELETE, {**self.cel(REC_TEST), "strefa_id": "x"}), (cloud_dns.ACTION_DELETE, {**self.cel(REC_TEST), "cofniecie_wpisu": "zly"}),
               (cloud_dns.ACTION_DELETE, {**self.cel(REC_TEST), "sprawdz_dns": "tak"})]
        for akcja, cel in zle:
            with self.subTest(akcja=akcja, cel=cel):
                self.assertEqual(self.przygotuj(akcja, cel)[0], 400)

    def test_nieistniejacy_rekord_i_strefa(self) -> None:
        status, odmowa = self.przygotuj(cloud_dns.ACTION_DELETE, self.cel("7" * 32))
        self.assertEqual((status, odmowa["kod"]), (404, "chmura-nie-ma"))
        status, odmowa = self.przygotuj(cloud_dns.ACTION_DELETE, {"strefa_id": "c" * 32, "rekord_id": REC_TEST})
        self.assertEqual(status, 404)


class TestRekordowKrytycznych(PodstawaDns):
    def test_mx_spf_i_host_poczty_to_ryzyko_wysokie_z_ostrzezeniem(self) -> None:
        for rekord, pola, fragment in ((REC_MX, {"wartosc": "route2.mx.cloudflare.net"}, "rekord MX"), (REC_SPF, {"wartosc": "v=spf1 -all"}, "rekord SPF"),
                                       (REC_MAIL, {"wartosc": "203.0.113.66"}, "poczta (cel sprawdzania serwera pocztowego)"), (REC_WWW, {"wartosc": "inny.example.com"}, "Caddy")):
            with self.subTest(rekord=rekord):
                status, opis = self.przygotuj(cloud_dns.ACTION_UPDATE, self.cel(rekord, **pola))
                self.assertEqual((status, opis["ryzyko"]), (200, "wysokie"), opis)
                self.assertIn(fragment, opis["krytyczne"])
                self.assertTrue(any(w.startswith("Rekord krytyczny") and fragment in w for w in opis["ostrzezenia"]), opis["ostrzezenia"])
                self.assertIn("rekord krytyczny", opis["ryzyko_opis"])
                self.assertIn("Rekord krytyczny", {s["etykieta"] for s in opis["szczegoly"]})

    def test_zwykly_rekord_ma_ryzyko_srednie_a_usuniecie_wysokie(self) -> None:
        self.assertEqual(self.przygotuj(cloud_dns.ACTION_UPDATE, self.cel(REC_TEST, wartosc="203.0.113.99"))[1]["ryzyko"], "srednie")
        usuniecie = self.przygotuj(cloud_dns.ACTION_DELETE, self.cel(REC_TEST))[1]
        self.assertEqual((usuniecie["ryzyko"], usuniecie["krytyczne"]), ("wysokie", None))
        self.assertTrue(any("odtworzyć" in w for w in usuniecie["ostrzezenia"]))

    def test_proxy_na_hoscie_poczty_ostrzega_o_smtp_i_imap(self) -> None:
        opis = self.przygotuj(cloud_dns.ACTION_PROXY, self.cel(REC_MAIL, proxy=True))[1]
        self.assertEqual(opis["ryzyko"], "wysokie")
        self.assertTrue(any("SMTP i IMAP" in w for w in opis["ostrzezenia"]), opis["ostrzezenia"])
        self.assertIn("włączone", {s["etykieta"]: s["wartosc"] for s in opis["szczegoly"]}["Proxy"])

    def test_dodanie_rekordu_krytycznego_tez_jest_oceniane(self) -> None:
        opis = self.przygotuj(cloud_dns.ACTION_CREATE, self.cel(None, typ="TXT", nazwa="_dmarc", wartosc="v=DMARC1; p=none"))[1]
        self.assertEqual(opis["ryzyko"], "wysokie")
        self.assertIn("DMARC", opis["krytyczne"])
        wiersze = {s["etykieta"]: s["wartosc"] for s in opis["szczegoly"]}
        self.assertEqual((wiersze["Rekord"], wiersze["Nazwa"]), ("nowy (identyfikator nada Cloudflare)", "nowy: _dmarc." + ZONE))


class TestWykonania(PodstawaDns):
    def test_zmiana_rekordu_z_haslem_weryfikacja_api_dns_i_historia(self) -> None:
        self.odpowiedzi_dns[("test." + ZONE, "A")] = ["203.0.113.77"]
        status, wynik, _ = self.zmien(cloud_dns.ACTION_UPDATE, self.cel(REC_TEST, wartosc="203.0.113.77", ttl=600))
        self.assertEqual((status, wynik["ok"]), (200, True), wynik)
        self.assertEqual(self.rekord(REC_TEST)["content"], "203.0.113.77")
        self.assertEqual(self.api.writes, [("PATCH", f"/zones/{ZONE_A}/dns_records/{REC_TEST}", {"content": "203.0.113.77", "ttl": 600})])
        self.assertEqual((wynik["szczegoly"]["sprawdzenie_api"], wynik["szczegoly"]["sprawdzenie_dns"]), ("zgodne", "zgodne"))
        self.assertIn("potwierdza stan po zmianie", wynik["komunikat"])
        self.assertEqual(self.zapytania_dns, [("test." + ZONE, "A")])
        wpis = self.historia()[0]
        self.assertEqual((wpis["akcja"], wpis["przed"]["wartosc"], wpis["po"]["wartosc"], wpis["weryfikacja"]["api"], wpis["weryfikacja"]["dns"]["zgodne"]), (cloud_dns.ACTION_UPDATE, "203.0.113.9", "203.0.113.77", True, True))
        self.assertEqual(wpis["id"], wynik["szczegoly"]["wpis_historii"])
        self.assertTrue(any("akcja=cloud.dns.update" in t and "wynik=ok" in t for _, t in self.wpisy))

    def test_dns_niezgodny_nie_psuje_zmiany_ale_jest_zapisany(self) -> None:
        self.odpowiedzi_dns[("test." + ZONE, "A")] = ["203.0.113.9"]
        _, wynik, _ = self.zmien(cloud_dns.ACTION_UPDATE, self.cel(REC_TEST, wartosc="203.0.113.78"))
        self.assertEqual(wynik["szczegoly"]["sprawdzenie_dns"], "jeszcze niezgodne")
        self.assertIn("TTL", wynik["wiersze"][0])
        self.assertFalse(self.historia()[0]["weryfikacja"]["dns"]["zgodne"])

    def test_bez_sprawdzenia_dns_nie_ma_zapytania_do_resolwera(self) -> None:
        _, wynik, _ = self.zmien(cloud_dns.ACTION_UPDATE, self.cel(REC_TEST, wartosc="203.0.113.79", sprawdz_dns=False))
        self.assertEqual((wynik["szczegoly"]["sprawdzenie_dns"], self.zapytania_dns), ("pominięte", []))

    def test_dodanie_rekordu_dostaje_identyfikator_i_wpis_z_akcja_odwrotna_usuniecia(self) -> None:
        status, wynik, _ = self.zmien(cloud_dns.ACTION_CREATE, self.cel(None, typ="TXT", nazwa="weryfikacja", wartosc="google-site-verification=abc", ttl=3600))
        self.assertEqual(status, 200, wynik)
        nowy = next(r for r in self.api.records[ZONE_A] if r["name"] == "weryfikacja." + ZONE)
        self.assertEqual((nowy["type"], nowy["content"], nowy["ttl"]), ("TXT", "google-site-verification=abc", 3600), "wartość TXT zapisana bez cudzysłowów")
        wpis = self.historia()[0]
        self.assertEqual((wpis["rekord_id"], wpis["przed"], wpis["cofnij"]["akcja"], wpis["cofnij"]["cel"]["rekord_id"]), (nowy["id"], None, cloud_dns.ACTION_DELETE, nowy["id"]))
        self.assertEqual(wynik["szczegoly"]["sprawdzenie_dns"], "pominięte", "TXT nie jest obsługiwany przez zapytanie DNS")

    def test_duplikat_przy_dodawaniu_to_blad_dostawcy_bez_wpisu_w_historii(self) -> None:
        status, wynik, _ = self.zmien(cloud_dns.ACTION_CREATE, self.cel(None, typ="A", nazwa="test", wartosc="203.0.113.9", ttl=300))
        self.assertEqual((status, wynik["kod"]), (502, "chmura-blad"))
        self.assertIn("already exists", wynik["komunikat"])
        self.assertEqual(self.historia(), [])

    def test_usuniecie_rekordu_i_cofniecie_przez_akcje_odwrotna_z_tym_samym_oknem(self) -> None:
        status, wynik, _ = self.zmien(cloud_dns.ACTION_DELETE, self.cel(REC_TEST))
        self.assertEqual((status, wynik["ok"]), (200, True), wynik)
        self.assertFalse([r for r in self.api.records[ZONE_A] if r["id"] == REC_TEST])
        wpis = self.historia()[0]
        self.assertEqual((wpis["akcja"], wpis["przed"]["wartosc"], wpis["po"]), (cloud_dns.ACTION_DELETE, "203.0.113.9", None))
        odwrotna = wpis["cofnij"]
        self.assertEqual(odwrotna["akcja"], cloud_dns.ACTION_CREATE)
        status, opis = self.przygotuj(odwrotna["akcja"], odwrotna["cel"])
        self.assertEqual((status, opis["wymaga_hasla"]), (200, True), opis)
        self.assertIn("nowy: 203.0.113.9", {s["etykieta"]: s["wartosc"] for s in opis["szczegoly"]}["Wartość"])
        status, odmowa = self.wykonaj(opis["token"])
        self.assertEqual((status, odmowa["kod"]), (403, "haslo-wymagane"), "cofnięcie wymaga hasła tak samo")
        status, wynik, _ = self.zmien(odwrotna["akcja"], odwrotna["cel"])
        self.assertEqual(status, 200, wynik)
        przywrocony = next(r for r in self.api.records[ZONE_A] if r["name"] == "test." + ZONE)
        self.assertEqual((przywrocony["content"], przywrocony["ttl"], przywrocony["comment"]), ("203.0.113.9", 300, "stary test"))
        historia = self.historia()
        self.assertEqual((historia[0]["akcja"], historia[0]["cofniecie_wpisu"]), (cloud_dns.ACTION_CREATE, wpis["id"]))
        self.assertEqual((historia[1]["id"], historia[1]["cofnieto_w"], historia[1]["cofnij"]), (wpis["id"], historia[0]["id"], None))
        status, odmowa = self.przygotuj(odwrotna["akcja"], odwrotna["cel"])
        self.assertEqual((status, odmowa["kod"]), (409, "cel-zmienil-sie"), "drugie cofnięcie tego samego wpisu jest odrzucone")

    def test_cofniecie_zmiany_przywraca_poprzednia_wartosc_i_ostrzega_o_pozniejszych_zmianach(self) -> None:
        self.zmien(cloud_dns.ACTION_UPDATE, self.cel(REC_TEST, wartosc="203.0.113.81"))
        pierwszy = self.historia()[0]
        self.zmien(cloud_dns.ACTION_UPDATE, self.cel(REC_TEST, wartosc="203.0.113.82"))
        opis = self.przygotuj(pierwszy["cofnij"]["akcja"], pierwszy["cofnij"]["cel"])[1]
        self.assertTrue(any("zmienił się od zmiany, którą cofasz" in w for w in opis["ostrzezenia"]), opis["ostrzezenia"])
        self.zmien(pierwszy["cofnij"]["akcja"], pierwszy["cofnij"]["cel"])
        self.assertEqual(self.rekord(REC_TEST)["content"], "203.0.113.9")

    def test_przelaczenie_proxy_i_cofniecie(self) -> None:
        _, wynik, _ = self.zmien(cloud_dns.ACTION_PROXY, self.cel(REC_TEST, proxy=True))
        self.assertEqual((self.rekord(REC_TEST)["proxied"], self.rekord(REC_TEST)["ttl"]), (True, 1))
        self.assertEqual(wynik["szczegoly"]["sprawdzenie_dns"], "pominięte", "rekord z proxy: publiczny DNS zwraca adresy Cloudflare")
        odwrotna = self.historia()[0]["cofnij"]
        self.assertEqual((odwrotna["akcja"], odwrotna["cel"]["proxy"]), (cloud_dns.ACTION_PROXY, False))
        self.zmien(odwrotna["akcja"], odwrotna["cel"])
        self.assertFalse(self.rekord(REC_TEST)["proxied"])

    def test_proxy_dla_rekordu_txt_i_bez_zmiany_sa_odrzucone(self) -> None:
        self.assertEqual(self.przygotuj(cloud_dns.ACTION_PROXY, self.cel(REC_SPF, proxy=True))[0], 409)
        self.assertEqual(self.przygotuj(cloud_dns.ACTION_PROXY, self.cel(REC_APEX, proxy=True))[1]["kod"], "brak-zmian")

    def test_zmiana_nazwy_wartosci_mx_i_priorytetu(self) -> None:
        _, wynik, _ = self.zmien(cloud_dns.ACTION_UPDATE, self.cel(REC_MX, wartosc="Route3.MX.cloudflare.net.", priorytet=20))
        self.assertEqual((self.rekord(REC_MX)["content"], self.rekord(REC_MX)["priority"]), ("route3.mx.cloudflare.net", 20))
        self.assertEqual(wynik["szczegoly"]["sprawdzenie_api"], "zgodne")

    def test_zepsuty_zapis_jest_zglaszany_a_wpis_historii_zostaje(self) -> None:
        self.api.corrupt_after_write = True
        status, wynik, _ = self.zmien(cloud_dns.ACTION_UPDATE, self.cel(REC_TEST, wartosc="203.0.113.83"))
        self.assertEqual((status, wynik["kod"]), (500, "blad-wykonania"))
        self.assertIn("nie potwierdza oczekiwanego stanu", wynik["komunikat"])
        wpis = self.historia()[0]
        self.assertEqual((wpis["weryfikacja"]["api"], wpis["przed"]["wartosc"]), (False, "203.0.113.9"))
        self.assertIsNotNone(wpis["cofnij"], "po nieudanej weryfikacji można wrócić do stanu sprzed zmiany")

    def test_odmowa_cloudflare_przy_zapisie_przestawia_prawo_na_nie(self) -> None:
        self.api.token_details = "denied"
        self.api.dns_edit = False
        status, opis = self.przygotuj(cloud_dns.ACTION_UPDATE, self.cel(REC_TEST, wartosc="203.0.113.84"))
        self.assertEqual(status, 200, "prawa tokenu nie da się odczytać, więc przygotowanie przechodzi")
        status, wynik = self.wykonaj(opis["token"], HASLO_PROBNE)
        self.assertEqual((status, wynik["kod"]), (502, "chmura-odmowa"))
        self.assertIn("Token bez prawa edycji DNS", wynik["komunikat"])
        status, odmowa = self.przygotuj(cloud_dns.ACTION_UPDATE, self.cel(REC_TEST, wartosc="203.0.113.85"))
        self.assertEqual((status, odmowa["kod"]), (502, "chmura-odmowa"))
        self.assertEqual(self.historia(), [])
        self.assertEqual(self.rekord(REC_TEST)["content"], "203.0.113.9")


class TestPrawaTokenu(PodstawaDns):
    def test_koperta_cloudflare_niesie_prawo_edycji_i_date_wygasniecia(self) -> None:
        _, _, dane = self.json("GET", "/api/cloud/cloudflare", naglowki=self.naglowki)
        prawo = dane["dane"]["dns_edycja"]
        self.assertEqual((prawo["stan"], prawo["wygasa"], prawo["dni_do_wygasniecia"]), ("tak", "2026-11-01", 10))
        alarm = next(a for a in dane["alarmy"] if a["id"] == "cloudflare:token:wygasa")
        self.assertEqual(alarm["poziom"], "ostrzezenie")
        self.assertIn("wygasa 2026-11-01 (za 10 dni)", alarm["tekst"])

    def test_token_bez_prawa_edycji_dostaje_odmowe_z_opisem_i_nic_nie_zapisuje(self) -> None:
        self.api.token_details = "no-dns"
        _, _, dane = self.json("GET", "/api/cloud/cloudflare", naglowki=self.naglowki)
        self.assertEqual(dane["dane"]["dns_edycja"]["stan"], "nie")
        self.assertIn("Token bez prawa edycji DNS", dane["dane"]["dns_edycja"]["powod"])
        for akcja, cel in ((cloud_dns.ACTION_UPDATE, self.cel(REC_TEST, wartosc="203.0.113.86")), (cloud_dns.ACTION_DELETE, self.cel(REC_TEST)),
                           (cloud_dns.ACTION_CREATE, self.cel(None, typ="A", nazwa="x", wartosc="203.0.113.1")), (cloud_dns.ACTION_PROXY, self.cel(REC_TEST, proxy=True))):
            with self.subTest(akcja=akcja):
                status, odmowa = self.przygotuj(akcja, cel)
                self.assertEqual((status, odmowa["kod"]), (502, "chmura-odmowa"))
                self.assertIn("Token bez prawa edycji DNS", odmowa["komunikat"])
        self.assertEqual(self.api.writes, [])

    def test_wylaczenie_ustawieniem_blokuje_akcje_i_pokazuje_powod(self) -> None:
        from dataclasses import replace
        self.usluga_chmury.settings = replace(self.usluga_chmury.settings, dns_edit=False)
        _, _, dane = self.json("GET", "/api/cloud/cloudflare?odswiez=1", naglowki=self.naglowki)
        self.assertEqual(dane["dane"]["dns_edycja"]["stan"], "wylaczone")
        status, odmowa = self.przygotuj(cloud_dns.ACTION_DELETE, self.cel(REC_TEST))
        self.assertEqual((status, odmowa["kod"]), (503, "akcje-niedostepne"))
        self.assertEqual(self.api.writes, [])

    def test_historia_wymaga_sesji_i_filtruje_strefe(self) -> None:
        self.assertEqual(self.json("GET", "/api/cloud/dns/historia", naglowki={"Origin": "null"})[0], 401)
        self.zmien(cloud_dns.ACTION_UPDATE, self.cel(REC_TEST, wartosc="203.0.113.87"))
        self.assertEqual(len(self.historia()), 1)
        _, _, dane = self.json("GET", f"/api/cloud/dns/historia?strefa={ZONE_B}", naglowki=self.naglowki)
        self.assertEqual(dane["wpisy"], [])
        self.assertEqual(self.json("GET", "/api/cloud/dns/historia?strefa=a/../b", naglowki=self.naglowki)[0], 400)

    def test_zadne_haslo_ani_klucz_nie_trafiaja_do_dziennika_historii_i_odpowiedzi(self) -> None:
        self.zmien(cloud_dns.ACTION_UPDATE, self.cel(REC_TEST, wartosc="203.0.113.88"))
        tekst = json.dumps(self.wpisy) + json.dumps(self.wpisy_chmury) + json.dumps(self.historia())
        self.assertNotIn(HASLO_PROBNE, tekst)
        for tajne in SECRET_VALUES:
            self.assertNotIn(tajne, tekst)

    def test_waliduj_cel_odrzuca_nieznane_klucze_bezposrednio(self) -> None:
        with self.assertRaises(BladAkcji):
            cloud_dns_actions.waliduj_cel(cloud_dns.ACTION_DELETE, {"strefa_id": ZONE_A, "rekord_id": REC_TEST, "dodatek": 1})
        poprawny = cloud_dns_actions.waliduj_cel(cloud_dns.ACTION_DELETE, {"strefa_id": ZONE_A, "rekord_id": REC_TEST})
        self.assertTrue(poprawny["sprawdz_dns"])
