# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Edycja DNS — logika bez sieci: walidacja pól, rekordy krytyczne, porównanie przed/po, historia z cofnięciem, sprawdzenie w DNS, prawo edycji tokenu i zapis na mocku."""

import tempfile
import unittest
from pathlib import Path

from danaco_diagnostic import cloud_dns as d
from danaco_diagnostic.cloud_cloudflare import CloudflareClient
from danaco_diagnostic.cloud_http import CloudError
from danaco_diagnostic.public_dns import BladDns, RekordMx
from danaco_diagnostic.authentication import BladAkcji

from .mock_cloud import CF_TOKEN_READ, NOW, REC_APEX, REC_MAIL, REC_TEST, ZONE_A, MockCloud, write_env_files

ZONE = "e-kancelaria.app"
PROTECTED = {"mail.e-kancelaria.app": "poczta (cel sprawdzania serwera pocztowego)", "www.e-kancelaria.app": "witryna lub usługa obsługiwana przez Caddy", "e-kancelaria.app": "domena poczty"}


class TestPol(unittest.TestCase):
    def test_nazwa_pelna_wzgledna_i_wierzcholek(self) -> None:
        self.assertEqual([d.full_name(n, ZONE) for n in ("@", "", "WWW", "api.e-kancelaria.app.", ZONE, "a.b")],
                         [ZONE, ZONE, "www." + ZONE, "api." + ZONE, ZONE, "a.b." + ZONE])

    def test_poprawne_rekordy_kazdego_typu(self) -> None:
        self.assertEqual(d.clean_fields({"nazwa": "app", "wartosc": " 203.0.113.7 ", "ttl": 300}, ZONE, "A"),
                         {"typ": "A", "nazwa": "app." + ZONE, "wartosc": "203.0.113.7", "ttl": 300, "proxy": False, "priorytet": None, "komentarz": None})
        self.assertEqual(d.clean_fields({"nazwa": "@", "wartosc": "2001:DB8::1", "proxy": True}, ZONE, "AAAA")["wartosc"], "2001:db8::1")
        self.assertEqual(d.clean_fields({"nazwa": "x", "wartosc": "Cel.Example.COM.", "ttl": 1}, ZONE, "CNAME")["wartosc"], "cel.example.com")
        mx = d.clean_fields({"nazwa": "@", "wartosc": "mx1.example.com", "priorytet": 10}, ZONE, "MX")
        self.assertEqual((mx["priorytet"], mx["proxy"]), (10, None))
        txt = d.clean_fields({"nazwa": "_dmarc", "wartosc": "v=DMARC1; p=none", "komentarz": "pocztowy"}, ZONE, "TXT")
        self.assertEqual((txt["nazwa"], txt["wartosc"], txt["komentarz"]), ("_dmarc." + ZONE, "v=DMARC1; p=none", "pocztowy"))

    def test_proxy_wymusza_ttl_automatyczny(self) -> None:
        self.assertEqual(d.clean_fields({"nazwa": "x", "wartosc": "203.0.113.7", "ttl": 300, "proxy": True}, ZONE, "A")["ttl"], 1)

    def test_odrzucone_wartosci(self) -> None:
        zle = [({"nazwa": "x", "wartosc": "300.1.1.1"}, "A"), ({"nazwa": "x", "wartosc": "::1"}, "A"), ({"nazwa": "x", "wartosc": "1.2.3.4"}, "AAAA"),
               ({"nazwa": "x", "wartosc": "http://x.pl/"}, "CNAME"), ({"nazwa": "x", "wartosc": "mx.example.com"}, "MX"), ({"nazwa": "x", "wartosc": "mx.example.com", "priorytet": 70000}, "MX"),
               ({"nazwa": "x", "wartosc": "a", "priorytet": 5}, "TXT"), ({"nazwa": "x", "wartosc": "1.2.3.4", "ttl": 10}, "A"), ({"nazwa": "x", "wartosc": "1.2.3.4", "ttl": True}, "A"),
               ({"nazwa": "x", "wartosc": "a\nb"}, "TXT"), ({"nazwa": "x", "wartosc": "t" * 2049}, "TXT"), ({"nazwa": "x", "wartosc": "tekst", "proxy": True}, "TXT"),
               ({"nazwa": "x", "wartosc": "1.2.3.4", "proxy": "tak"}, "A"), ({"nazwa": "x y", "wartosc": "1.2.3.4"}, "A"), ({"nazwa": "", "wartosc": ""}, "A"),
               ({"nazwa": "x", "wartosc": "t", "komentarz": "k" * 101}, "TXT"), ({"nazwa": "x", "wartosc": "t"}, "SRV"), ({"wartosc": "1.2.3.4"}, "A")]
        for raw, kind in zle:
            with self.subTest(raw=raw, kind=kind), self.assertRaises(BladAkcji):
                d.clean_fields(raw, ZONE, kind)

    def test_pola_z_rekordu_i_tresc_zadania_api(self) -> None:
        fields = d.fields_from_record({"id": "i", "type": "A", "name": "WWW.e-kancelaria.app", "content": "203.0.113.1", "proxied": True, "ttl": 1, "comment": "k"})
        self.assertEqual(fields, {"typ": "A", "nazwa": "www.e-kancelaria.app", "wartosc": "203.0.113.1", "ttl": 1, "proxy": True, "priorytet": None, "komentarz": "k"})
        self.assertEqual(d.api_payload(fields), {"type": "A", "name": "www.e-kancelaria.app", "content": "203.0.113.1", "ttl": 1, "proxied": True, "comment": "k"})
        self.assertEqual(d.api_payload(fields, ("wartosc", "proxy")), {"content": "203.0.113.1", "proxied": True})
        self.assertEqual(d.api_payload({**fields, "komentarz": None}, ("komentarz",)), {"comment": ""})
        after = {**fields, "wartosc": "203.0.113.2"}
        self.assertEqual(d.changed_fields(fields, after), ("wartosc",))


class TestKrytycznych(unittest.TestCase):
    def reasons(self, **fields) -> list[str]:
        base = {"typ": "A", "nazwa": "x." + ZONE, "wartosc": "1.1.1.1"}
        return d.critical_reasons({**base, **fields}, ZONE, PROTECTED)

    def test_mx_spf_dkim_dmarc_ns(self) -> None:
        self.assertEqual(len(self.reasons(typ="MX", nazwa=ZONE, wartosc="mx.example.com")), 1)
        self.assertIn("SPF", self.reasons(typ="TXT", nazwa=ZONE, wartosc='"v=spf1 -all"')[0])
        self.assertIn("DKIM", self.reasons(typ="TXT", nazwa="s1._domainkey." + ZONE, wartosc="k=rsa; p=abc")[0])
        self.assertIn("DMARC", self.reasons(typ="TXT", nazwa="_dmarc." + ZONE, wartosc="v=DMARC1; p=reject")[0])
        self.assertIn("MTA-STS", self.reasons(typ="TXT", nazwa="_mta-sts." + ZONE, wartosc="v=STSv1; id=1")[0])
        self.assertIn("delegacja", self.reasons(typ="NS", nazwa=ZONE, wartosc="ns.example.com")[0])

    def test_hosty_caddy_i_poczty_oraz_zwykly_host(self) -> None:
        self.assertIn("mail.e-kancelaria.app: poczta", self.reasons(nazwa="mail." + ZONE)[0])
        self.assertIn("Caddy", self.reasons(typ="CNAME", nazwa="www." + ZONE, wartosc=ZONE)[0])
        self.assertEqual(self.reasons(nazwa="test." + ZONE), [])
        self.assertEqual(self.reasons(typ="TXT", nazwa="x." + ZONE, wartosc="google-site-verification=abc"), [])

    def test_ostrzezenie_o_proxy_dla_hosta_poczty(self) -> None:
        self.assertIn("SMTP i IMAP", d.mail_proxy_warning({"nazwa": "mail." + ZONE, "proxy": True}, PROTECTED) or "")
        self.assertIsNone(d.mail_proxy_warning({"nazwa": "mail." + ZONE, "proxy": False}, PROTECTED))
        self.assertIsNone(d.mail_proxy_warning({"nazwa": "www." + ZONE, "proxy": True}, PROTECTED))

    def test_hosty_chronione_z_celow_sprawdzania_obu_serwerow(self) -> None:
        state = {"serwery": {"danaco-server": {"strony": {"cele": [
            {"host": "www.e-kancelaria.app", "grupa": "witryny", "typ": "https"}, {"host": "mail.danaco-group.pl", "grupa": "poczta", "typ": "smtp"},
            {"host": "10.77.0.1", "grupa": "uslugi", "typ": "https"}, {"host": "mail.danaco-group.pl", "grupa": "witryny", "typ": "https"}]}}, "danaco-nexus": {"osiagalny": False}}}
        hosts = d.protected_hosts(state)
        self.assertEqual(hosts["www.e-kancelaria.app"], "witryna lub usługa obsługiwana przez Caddy")
        self.assertEqual(hosts["mail.danaco-group.pl"], "poczta (cel sprawdzania serwera pocztowego)")
        self.assertEqual(hosts["danaco-group.pl"], "domena poczty")
        self.assertNotIn("10.77.0.1", hosts)
        self.assertEqual(d.protected_hosts(None), {})


class TestPrzedPo(unittest.TestCase):
    def test_wiersze_zmiany_nowego_i_usuwanego(self) -> None:
        before = {"typ": "A", "nazwa": "x." + ZONE, "wartosc": "1.1.1.1", "ttl": 300, "proxy": False, "priorytet": None, "komentarz": None}
        after = {**before, "wartosc": "2.2.2.2", "ttl": 1, "proxy": True}
        rows = dict(d.diff_rows(before, after))
        self.assertEqual((rows["Wartość"], rows["TTL"], rows["Proxy"], rows["Typ"]), ("1.1.1.1 → 2.2.2.2", "300 s → automatyczny", "wyłączone → włączone", "bez zmian: A"))
        self.assertNotIn("Priorytet", rows)
        self.assertEqual(dict(d.diff_rows(None, after))["Wartość"], "nowy: 2.2.2.2")
        self.assertEqual(dict(d.diff_rows(before, None))["Nazwa"], "usuwany: x." + ZONE)


class TestSprawdzeniaDns(unittest.TestCase):
    def fields(self, **extra):
        return {"typ": "A", "nazwa": "x." + ZONE, "wartosc": "203.0.113.7", "proxy": False, "priorytet": None, **extra}

    def test_zgodna_niezgodna_i_usuniecie(self) -> None:
        self.assertTrue(d.lookup_check(lambda n, t: ["203.0.113.7"], "1.1.1.1", self.fields(), False)["zgodne"])
        stary = d.lookup_check(lambda n, t: ["203.0.113.1"], "1.1.1.1", self.fields(), False)
        self.assertFalse(stary["zgodne"])
        self.assertIn("TTL", stary["uwaga"])
        self.assertTrue(d.lookup_check(lambda n, t: [], "1.1.1.1", self.fields(), True)["zgodne"])
        self.assertFalse(d.lookup_check(lambda n, t: ["203.0.113.7"], "1.1.1.1", self.fields(), True)["zgodne"])

    def test_mx_proxy_typ_nieobslugiwany_i_blad_resolwera(self) -> None:
        mx = self.fields(typ="MX", wartosc="Mx.Example.com", priorytet=10)
        self.assertTrue(d.lookup_check(lambda n, t: [RekordMx(10, "mx.example.com")], "1.1.1.1", mx, False)["zgodne"])
        self.assertFalse(d.lookup_check(lambda n, t: ["x"], "1.1.1.1", self.fields(proxy=True), False)["sprawdzono"])
        self.assertFalse(d.lookup_check(lambda n, t: ["x"], "1.1.1.1", self.fields(typ="TXT"), False)["sprawdzono"])

        def blad(n, t):
            raise BladDns("Żaden resolwer DNS nie odpowiedział.")
        self.assertEqual(d.lookup_check(blad, "1.1.1.1", self.fields(), False)["uwaga"], "Żaden resolwer DNS nie odpowiedział.")
        self.assertFalse(d.lookup_check(None, "1.1.1.1", self.fields(), False)["sprawdzono"])


class TestHistorii(unittest.TestCase):
    def setUp(self) -> None:
        katalog = tempfile.TemporaryDirectory()
        self.addCleanup(katalog.cleanup)
        self.sciezka = Path(katalog.name) / "podkatalog" / "historia.jsonl"
        self.historia = d.DnsHistory(self.sciezka, limit=5, clock=lambda: NOW)
        self.przed = {"id": REC_TEST, "typ": "A", "nazwa": "test." + ZONE, "wartosc": "203.0.113.9", "ttl": 300, "proxy": False, "priorytet": None, "komentarz": None}

    def test_zapis_odczyt_prawa_pliku_i_limit(self) -> None:
        wpisy = [self.historia.add({"akcja": d.ACTION_UPDATE, "strefa_id": ZONE_A, "przed": self.przed, "po": {**self.przed, "wartosc": str(i)}}) for i in range(7)]
        self.assertEqual(len(set(wpisy)), 7)
        lista = self.historia.list(50)
        self.assertEqual(len(lista), 5)
        self.assertEqual([e["id"] for e in lista], wpisy[:1:-1])
        self.assertEqual(self.sciezka.stat().st_mode & 0o777, 0o600)
        self.assertEqual(lista[0]["czas"], "2026-10-21T18:00:00Z")
        self.assertEqual(self.historia.get(wpisy[-1])["id"], wpisy[-1])
        self.assertIsNone(self.historia.get("nie-hex"))
        self.assertEqual(self.historia.list(50, "inna-strefa"), [])

    def test_akcja_odwrotna_dla_kazdego_rodzaju_zmiany(self) -> None:
        po = {**self.przed, "wartosc": "203.0.113.10"}
        upd = self.historia.get(self.historia.add({"akcja": d.ACTION_UPDATE, "strefa_id": ZONE_A, "przed": self.przed, "po": po}))
        inv = d.inverse(upd)
        self.assertEqual((inv["akcja"], inv["cel"]["rekord_id"], inv["cel"]["wartosc"], inv["cel"]["cofniecie_wpisu"]), (d.ACTION_UPDATE, REC_TEST, "203.0.113.9", upd["id"]))
        create = self.historia.get(self.historia.add({"akcja": d.ACTION_CREATE, "strefa_id": ZONE_A, "przed": None, "po": po}))
        self.assertEqual((d.inverse(create)["akcja"], d.inverse(create)["cel"]["rekord_id"]), (d.ACTION_DELETE, REC_TEST))
        delete = self.historia.get(self.historia.add({"akcja": d.ACTION_DELETE, "strefa_id": ZONE_A, "przed": self.przed, "po": None}))
        inv = d.inverse(delete)
        self.assertEqual((inv["akcja"], inv["cel"]["typ"], inv["cel"]["nazwa"], inv["cel"]["ttl"]), (d.ACTION_CREATE, "A", "test." + ZONE, 300))
        self.assertNotIn("rekord_id", inv["cel"])
        proxy = self.historia.get(self.historia.add({"akcja": d.ACTION_PROXY, "strefa_id": ZONE_A, "przed": self.przed, "po": {**self.przed, "proxy": True}}))
        self.assertEqual((d.inverse(proxy)["akcja"], d.inverse(proxy)["cel"]["proxy"]), (d.ACTION_PROXY, False))

    def test_cofniety_wpis_nie_ma_akcji_odwrotnej(self) -> None:
        wpis = self.historia.add({"akcja": d.ACTION_UPDATE, "strefa_id": ZONE_A, "przed": self.przed, "po": {**self.przed, "wartosc": "2"}})
        nastepny = self.historia.add({"akcja": d.ACTION_UPDATE, "strefa_id": ZONE_A, "przed": self.przed, "po": self.przed})
        self.historia.mark_reverted(wpis, nastepny)
        self.assertIsNone(d.inverse(self.historia.get(wpis)))
        self.assertEqual(self.historia.get(wpis)["cofnieto_w"], nastepny)
        self.assertIsNone(d.inverse({"akcja": d.ACTION_UPDATE, "przed": None, "po": None}))

    def test_historia_w_pamieci_i_uszkodzony_plik(self) -> None:
        w_pamieci = d.DnsHistory(None, 3)
        for _ in range(4):
            w_pamieci.add({"akcja": d.ACTION_DELETE, "strefa_id": ZONE_A, "przed": self.przed, "po": None})
        self.assertEqual(len(w_pamieci.list()), 3)
        self.sciezka.parent.mkdir(parents=True)
        self.sciezka.write_text('to nie json\n{"id":"0123456789abcdef","akcja":"cloud.dns.delete","strefa_id":"x","przed":null,"po":null}\n[1]\n', encoding="utf-8")
        self.assertEqual([e["id"] for e in self.historia.list()], ["0123456789abcdef"])


class TestPrawaEdycji(unittest.TestCase):
    def setUp(self) -> None:
        katalog = tempfile.TemporaryDirectory()
        self.addCleanup(katalog.cleanup)
        self.pliki = write_env_files(Path(katalog.name))
        self.api = MockCloud()
        self.klient = CloudflareClient(self.pliki["cloudflare"], self.api, lambda: NOW)

    def test_token_z_dns_write_to_tak_z_data_wygasniecia(self) -> None:
        prawo = self.klient.dns_capability()
        self.assertEqual((prawo["stan"], prawo["wygasa"], prawo["dni_do_wygasniecia"]), ("tak", "2026-11-01", 10))
        self.assertTrue(prawo["token"].startswith("CF_"))
        self.assertEqual(self.api.writes, [])
        self.assertNotIn("tajny", str(prawo))

    def test_token_bez_dns_write_to_nie_a_nieczytelne_polityki_to_nieznane(self) -> None:
        self.api.token_details = "no-dns"
        self.assertEqual(self.klient.dns_capability()["stan"], "nie")
        self.api.token_details = "denied"
        prawo = self.klient.dns_capability()
        self.assertEqual(prawo["stan"], "nieznane")
        self.assertIn("pierwszym zapisie", prawo["powod"])

    def test_pierwsza_odmowa_zapisu_przestawia_stan_na_nie(self) -> None:
        self.api.token_details = "denied"
        self.api.dns_edit = False
        with self.assertRaises(CloudError) as odmowa:
            self.klient.dns_record_change(ZONE_A, REC_APEX, {"ttl": 300})
        self.assertEqual(odmowa.exception.kod, "chmura-odmowa")
        self.assertIn("Token bez prawa edycji DNS", odmowa.exception.komunikat)
        self.assertEqual(self.klient.dns_capability()["stan"], "nie")
        self.assertEqual({token for token in self.api.tokens_used if token and token.startswith("cf-token-zarzadca")}, set())

    def test_zapis_dodaje_zmienia_i_usuwa_rekord_na_mocku(self) -> None:
        nowy = self.klient.dns_record_add(ZONE_A, {"type": "A", "name": "nowy." + ZONE, "content": "203.0.113.50", "ttl": 300, "proxied": False})
        self.assertEqual(self.klient.dns_record_get(ZONE_A, nowy["id"])["content"], "203.0.113.50")
        self.klient.dns_record_change(ZONE_A, nowy["id"], {"content": "203.0.113.51"})
        self.assertEqual(self.klient.dns_record_get(ZONE_A, nowy["id"])["content"], "203.0.113.51")
        self.klient.dns_record_remove(ZONE_A, nowy["id"])
        with self.assertRaises(CloudError) as brak:
            self.klient.dns_record_get(ZONE_A, nowy["id"])
        self.assertEqual(brak.exception.kod, "chmura-nie-ma")
        self.assertEqual([m for m, _, _ in self.api.writes], ["POST", "PATCH", "DELETE"])
        self.assertEqual(CF_TOKEN_READ in self.api.tokens_used, True)

    def test_nazwa_strefy_i_brak_rekordu(self) -> None:
        self.assertEqual(self.klient.zone_name(ZONE_A), ZONE)
        with self.assertRaises(CloudError):
            self.klient.dns_record_get(ZONE_A, REC_MAIL[:-1] + "f")


if __name__ == "__main__":
    unittest.main()
