from pathlib import Path

from danaco_diagnostic import caddy_odczyt, strony_cele
from danaco_diagnostic.dns_publiczny import BladDns, RekordMx
from danaco_diagnostic.strony_cele import Cel
from danaco_diagnostic.ustawienia import CelDodatkowy, NadpisanieCelu, Strony

from .podstawa import PrzypadekZKatalogiem

ADRES = "203.0.113.10"

CADDYFILE = """
(staging) {
	header X-Robots-Tag noindex
}
www.przyklad.pl {
	reverse_proxy 127.0.0.1:3000
}
przyklad.pl, www.przyklad.com.pl {
	redir https://www.przyklad.pl{uri} permanent
}
test.przyklad.pl {
	import staging
	@z_zewnatrz {
		not remote_ip 127.0.0.1/32
		not path /api/*
	}
	basic_auth @z_zewnatrz {
		operator haslo
	}
	handle {
		redir https://test2.przyklad.pl/ 302
	}
}
test-hasla.przyklad.pl {
	basic_auth {
		operator haslo
	}
	reverse_proxy 127.0.0.1:3001
}
raport.przyklad.pl {
	@tylko_raporty path /raporty/*
	basic_auth @tylko_raporty {
		operator haslo
	}
	reverse_proxy 127.0.0.1:3002
}
www.nexus.przyklad.pl, nexus.przyklad.pl {
	@www host www.nexus.przyklad.pl
	redir @www https://nexus.przyklad.pl{uri} 308
	reverse_proxy 127.0.0.1:3003
}
parking.przyklad.pl, www.parking.przyklad.pl {
	respond 404
}
mta-sts.przyklad.pl {
	handle /.well-known/mta-sts.txt {
		reverse_proxy 127.0.0.1:2580
	}
	handle {
		respond 404
	}
}
test.zablokowany.pl {
	respond <<HTML
		<p>Wejście na hasło</p>
		HTML 401
}
http://api.przyklad.pl {
	redir https://przyklad.pl{uri} permanent
}
:80 {
	respond 404
}
*.wildcard.pl {
	respond 404
}
"""


def konfiguracja(katalog: Path) -> caddy_odczyt.Konfiguracja:
    plik = katalog / "Caddyfile"
    plik.write_text(CADDYFILE, encoding="utf-8")
    return caddy_odczyt.wczytaj([plik])


class TestOczekiwanychStanow(PrzypadekZKatalogiem):
    def cele(self, **ustawienia) -> dict[str, Cel]:
        ust = Strony(wlaczone=True, **ustawienia)
        return {c.host: c for c in strony_cele.cele_z_caddy(konfiguracja(self.katalog), "danaco-nexus", (ADRES,), ust)}

    def test_nazwy_z_hosts_na_petle_nie_sa_celami(self) -> None:
        """Dawne proxy sanityzujące na nexusie (adres tylko w hosts, 127.0.0.1) dawało stały alarm krytyczny „brak w publicznym DNS” — witryny tylko lokalne są pomijane."""
        hosts = "127.0.0.1 localhost\n127.0.1.1 danaco-nexus\n127.0.0.1 WWW.Przyklad.PL  # wpis lokalny\n::1 ip6-localhost przyklad.pl\n5.39.69.152 shop.przyklad.pl\nzle wiersze\n"
        lokalne = strony_cele.hosty_petli(hosts)
        self.assertEqual(lokalne, frozenset({"localhost", "danaco-nexus", "www.przyklad.pl", "ip6-localhost", "przyklad.pl"}))
        ust = Strony(wlaczone=True)
        cele = {c.host for c in strony_cele.cele_z_caddy(konfiguracja(self.katalog), "danaco-nexus", (ADRES,), ust, lokalne)}
        self.assertNotIn("www.przyklad.pl", cele)
        self.assertNotIn("przyklad.pl", cele)
        self.assertIn("www.przyklad.com.pl", cele, "nazwy spoza wpisów pętli zostają celami")
        self.assertIn("www.przyklad.pl", self.cele(), "bez wpisów hosts nic się nie zmienia")

    def test_zwykla_strona_oczekuje_200(self) -> None:
        cel = self.cele()["www.przyklad.pl"]
        self.assertEqual((cel.kody, cel.przekierowanie, cel.grupa, cel.rodzaj, cel.poziom_maks), ((200,), None, "witryny", "witryna", "krytyczny"))
        self.assertEqual(cel.adresy_oczekiwane, (ADRES,))

    def test_przekierowanie_calej_witryny_z_kodem_i_adresem_dla_strony_glownej(self) -> None:
        cele = self.cele()
        for host in ("przyklad.pl", "www.przyklad.com.pl"):
            self.assertEqual((cele[host].kody, cele[host].przekierowanie), ((301,), "https://www.przyklad.pl/"))

    def test_przekierowanie_dopasowane_do_hosta_dotyczy_tylko_tego_hosta(self) -> None:
        cele = self.cele()
        self.assertEqual((cele["www.nexus.przyklad.pl"].kody, cele["www.nexus.przyklad.pl"].przekierowanie), ((308,), "https://nexus.przyklad.pl/"))
        self.assertEqual((cele["nexus.przyklad.pl"].kody, cele["nexus.przyklad.pl"].przekierowanie), ((200,), None))

    def test_haslo_dla_wszystkich_daje_401_a_haslo_dla_czesci_sciezek_nie(self) -> None:
        cele = self.cele()
        self.assertEqual(cele["test.przyklad.pl"].kody, (401,))
        self.assertEqual(cele["test-hasla.przyklad.pl"].kody, (401,))
        self.assertEqual(cele["raport.przyklad.pl"].kody, (200,))

    def test_odpowiedz_stala_zaparkowana_domena_i_ogolna_obsluga_z_odpowiedzia(self) -> None:
        cele = self.cele()
        self.assertEqual((cele["parking.przyklad.pl"].kody, cele["parking.przyklad.pl"].grupa, cele["parking.przyklad.pl"].rodzaj, cele["parking.przyklad.pl"].poziom_maks),
                         ((404,), "testowe", "zaparkowana", "informacja"))
        self.assertEqual(cele["mta-sts.przyklad.pl"].kody, (404,))
        self.assertEqual(cele["mta-sts.przyklad.pl"].grupa, "poczta")

    def test_dokument_wbudowany_z_kodem_po_znaczniku(self) -> None:
        self.assertEqual(self.cele()["test.zablokowany.pl"].kody, (401,))

    def test_pomijane_sa_bloki_http_adresy_bez_nazwy_i_z_gwiazdka(self) -> None:
        self.assertNotIn("api.przyklad.pl", self.cele())
        self.assertFalse([h for h in self.cele() if "*" in h or not h])

    def test_testowe_nazwy_dostaja_grupe_testowe_z_poziomem_informacja(self) -> None:
        cel = self.cele()["test.przyklad.pl"]
        self.assertEqual((cel.grupa, cel.rodzaj, cel.poziom_maks), ("testowe", "testowa", "informacja"))

    def test_ustawienia_zmieniaja_grupe_oczekiwanie_i_wylaczaja_cele(self) -> None:
        cele = self.cele(
            grupy={"uslugi": ("raport.*",), "testowe": ("test.*",), "poczta": ()},
            nadpisania=(NadpisanieCelu("raport.przyklad.pl", kody=(302,), tresc="Raporty", poziom_maks="ostrzezenie", nazwa="Raporty"),),
            wylaczone=("www.przyklad.com.pl",),
        )
        raport = cele["raport.przyklad.pl"]
        self.assertEqual((raport.grupa, raport.rodzaj, raport.kody, raport.tresc, raport.poziom_maks, raport.nazwa), ("uslugi", "usluga", (302,), "Raporty", "ostrzezenie", "Raporty"))
        self.assertNotIn("www.przyklad.com.pl", cele)

    def test_wszystkie_nazwy_konfiguracji_obejmuja_tez_wylaczone(self) -> None:
        hosty = strony_cele.hosty_konfiguracji(konfiguracja(self.katalog))
        self.assertIn("przyklad.pl", hosty)
        self.assertNotIn("api.przyklad.pl", hosty)

    def test_cele_dodatkowe_https_i_poczta(self) -> None:
        ust = Strony(dodatkowe=(
            CelDodatkowy("https", "Panel", "panel.przyklad.pl", adres="https://panel.przyklad.pl:8443/zdrowie", kody=(200,), tresc="ok", grupa="uslugi"),
            CelDodatkowy("poczta", "Poczta przykładowa, port 995", "mail.przyklad.pl", port=995, grupa="poczta"),
        ))
        https, poczta = strony_cele.cele_dodatkowe("danaco-server", (ADRES,), ust)
        self.assertEqual((https.id, https.sciezka, https.port, https.tresc, https.grupa), ("https:panel.przyklad.pl/zdrowie", "/zdrowie", 8443, "ok", "uslugi"))
        self.assertEqual((poczta.id, poczta.protokol, poczta.typ, poczta.grupa, poczta.port), ("poczta:mail.przyklad.pl:995", "pop3s", "poczta", "poczta", 995))

    def test_cel_przechodzi_przez_slownik_a_uszkodzony_wpis_jest_odrzucany(self) -> None:
        cel = self.cele()["przyklad.pl"]
        self.assertEqual(Cel.z_slownika(cel.do_slownika()), cel)
        self.assertIsNone(Cel.z_slownika({"id": "x"}))
        self.assertIsNone(Cel.z_slownika(None))

    def test_cel_nieznanego_typu_poziomu_albo_portu_jest_odrzucany(self) -> None:
        dane = self.cele()["przyklad.pl"].do_slownika()
        for zmiana in ({"poziom_maks": "pilny"}, {"typ": "ftp"}, {"port": 70000}):
            with self.subTest(zmiana=zmiana):
                self.assertIsNone(Cel.z_slownika({**dane, **zmiana}))


class FalszywyResolwer:
    def __init__(self, a: dict[str, list[str]], mx: dict[str, list[RekordMx]], bledne: tuple[str, ...] = ()) -> None:
        self.a, self.mx, self.bledne = a, mx, bledne

    def rozwiaz(self, nazwa: str, typ: str) -> list:
        if nazwa in self.bledne:
            raise BladDns("brak odpowiedzi")
        return list(self.a.get(nazwa, []) if typ == "A" else self.mx.get(nazwa, []) if typ == "MX" else [])


class TestCelowPoczty(PrzypadekZKatalogiem):
    def test_domeny_nadrzedne_pomijaja_sufiksy_publiczne(self) -> None:
        self.assertEqual(strony_cele._nadrzedne("sklep.firma.co.uk"), ["sklep.firma.co.uk", "firma.co.uk"])
        self.assertEqual(strony_cele._nadrzedne("www.przyklad.com.pl"), ["www.przyklad.com.pl", "przyklad.com.pl"])
        self.assertEqual(strony_cele._nadrzedne("a.b.pl"), ["a.b.pl", "b.pl"])

    def test_porty_poczty_z_rekordow_mx_tylko_dla_hosta_na_tym_serwerze(self) -> None:
        resolwer = FalszywyResolwer(
            {"mail.przyklad.pl": [ADRES], "mx.zewnetrzny.net": ["198.51.100.1"], "przyklad.pl": [ADRES], "zewnetrzna.pl": ["198.51.100.2"]},
            {"przyklad.pl": [RekordMx(1, "mail.przyklad.pl")], "zewnetrzna.pl": [RekordMx(5, "mx.zewnetrzny.net")]},
        )
        ust = Strony(poczta_porty_dodatkowe={"mail.*": (4190,)})
        cele, ostrzezenia = strony_cele.cele_poczty_i_domen(resolwer, {"przyklad.pl", "www.zewnetrzna.pl"}, "danaco-nexus", (ADRES,), ust)
        self.assertEqual(ostrzezenia, [])
        poczta = [c for c in cele if c.typ == "poczta"]
        self.assertEqual(sorted(c.id for c in poczta), sorted(f"poczta:mail.przyklad.pl:{p}" for p in (25, 465, 4190, 587, 993)))
        self.assertEqual({c.protokol for c in poczta if c.port in (465, 993, 587, 25, 4190)}, {"smtps", "imaps", "smtp", "sieve"})
        self.assertTrue(all(c.grupa == "poczta" and c.serwer == "danaco-nexus" for c in poczta))

    def test_domena_wskazujaca_na_serwer_bez_witryny_jest_zgloszona_na_poziomie_informacji(self) -> None:
        resolwer = FalszywyResolwer({"www.przyklad.pl": [ADRES], "przyklad.pl": [ADRES]}, {})
        cele, _ = strony_cele.cele_poczty_i_domen(resolwer, {"www.przyklad.pl"}, "danaco-server", (ADRES,), Strony())
        self.assertEqual([(c.id, c.rodzaj, c.poziom_maks) for c in cele], [("https:przyklad.pl", "domena", "informacja")])
        self.assertIn("nie ma dla niej witryny", cele[0].uwaga or "")

    def test_blad_dns_jednej_domeny_nie_przerywa_pozostalych(self) -> None:
        resolwer = FalszywyResolwer({"mail.przyklad.pl": [ADRES]}, {"przyklad.pl": [RekordMx(1, "mail.przyklad.pl")]}, bledne=("uszkodzona.pl",))
        cele, ostrzezenia = strony_cele.cele_poczty_i_domen(resolwer, {"przyklad.pl", "uszkodzona.pl"}, "danaco-nexus", (ADRES,), Strony())
        self.assertEqual(len(ostrzezenia), 1)
        self.assertIn("uszkodzona.pl", ostrzezenia[0])
        self.assertEqual(len([c for c in cele if c.typ == "poczta"]), 4)
