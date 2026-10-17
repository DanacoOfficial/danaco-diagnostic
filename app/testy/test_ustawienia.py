import json
import unittest
from pathlib import Path

from danaco_diagnostic import ustawienia
from danaco_diagnostic.ustawienia import BladUstawien, z_slownika

from .podstawa import PrzypadekZKatalogiem

MINIMALNE = {"serwer": "danaco-nexus", "wyjscie": "/danaco-nexus/danaco-services/danaco-diagnostic"}


class TestUstawien(PrzypadekZKatalogiem):
    def test_wycofany_port_caddy(self) -> None:
        self.assertIsNotNone(z_slownika({**MINIMALNE, "port_caddy": None}))
        with self.assertRaisesRegex(BladUstawien, "port_caddy"):
            z_slownika({**MINIMALNE, "port_caddy": 9182})

    def test_dawne_klucze_przechodza_na_nowe_z_ostrzezeniem(self) -> None:
        from danaco_diagnostic.dziennik import dziennik
        wpisy: list[str] = []
        dziennik.ustaw_odbiorce(lambda _poziom, tekst: wpisy.append(tekst))
        self.addCleanup(dziennik.ustaw_odbiorce, None)
        dawne = {nowy: dawny for dawny, nowy in ustawienia.DAWNE_KLUCZE.items()}
        u = z_slownika({**MINIMALNE, dawne["gniazdo_caddy"]: "/run/x.sock", dawne["grupa_caddy"]: "www", dawne["port_caddy"]: None})
        self.assertEqual((u.gniazdo_caddy, u.grupa_caddy), (Path("/run/x.sock"), "www"))
        self.assertIn("Ustawienia: dawny klucz ustawień: gniazdo_* → gniazdo_caddy.", wpisy)
        self.assertFalse(any(dawny in w for w in wpisy for dawny in ustawienia.DAWNE_KLUCZE))
        u = z_slownika({**MINIMALNE, dawne["gniazdo_caddy"]: "/run/stare.sock", "gniazdo_caddy": "/run/nowe.sock"})
        self.assertEqual(u.gniazdo_caddy, Path("/run/nowe.sock"))
        with self.assertRaisesRegex(BladUstawien, "port_caddy"):
            z_slownika({**MINIMALNE, dawne["port_caddy"]: 9182})

    def test_wartosci_domyslne(self) -> None:
        u = z_slownika(MINIMALNE)
        self.assertEqual(u.port, 9180)
        self.assertEqual(u.nasluch, ("127.0.0.1",))
        self.assertEqual(u.progi["dysk_proc"], (85, 95))
        self.assertEqual(u.co_ile_s["probka"], 10)
        self.assertEqual(u.katalog_aplikacji, Path("/danaco-nexus/danaco-services/danaco-diagnostic/app"))
        self.assertEqual(u.katalog_logow, Path("/danaco-nexus/danaco-services/danaco-diagnostic/logs"))
        self.assertTrue(u.serwer_wydaje_polecenia)

    def test_dziennik_akcji_poza_katalogiem_programu(self) -> None:
        logi = "/danaco-nexus/danaco-services/logs/danaco-diagnostic/production"
        u = z_slownika({**MINIMALNE, "katalog_logow": logi})
        self.assertEqual(u.katalog_logow, Path(logi))
        self.assertEqual(u.wyjscie, Path("/danaco-nexus/danaco-services/danaco-diagnostic"))
        self.assertEqual(z_slownika({**MINIMALNE, "katalog_logow": None}).katalog_logow, Path("/danaco-nexus/danaco-services/danaco-diagnostic/logs"))
        for zle in ("logs", "", 5):
            with self.subTest(zle=zle), self.assertRaisesRegex(BladUstawien, "katalog_logow"):
                z_slownika({**MINIMALNE, "katalog_logow": zle})

    def test_domyslne_sciezki_nexusa_1_0_wskazuja_uklad_etapow(self) -> None:
        u = z_slownika(MINIMALNE)
        etapy = "/danaco-nexus/danaco-projects/danaco-nexus-1.0/environments"
        self.assertEqual(str(u.asystent.mowa.google_klucz), f"{etapy}/production/nexus/config/google-api-key")
        self.assertEqual(str(u.asystent.tokeny), f"{etapy}/production/nexus/data/claude-profil/oauth-tokeny")
        self.assertEqual([str(s) for s in u.asystent.mowa.ukryte[:2]], [f"{etapy}/production/nexus", f"{etapy}/staging/nexus"])
        profile = f"{ustawienia.KATALOG_SERWERA}/danaco-projects/*/environments/*/*/data/claude-profil"
        self.assertEqual(u.konfiguracje_claude[:2], (profile, profile + "/konta/*"))

    def test_serwer_akcji_inny_niz_biezacy(self) -> None:
        u = z_slownika({**MINIMALNE, "serwer": "danaco-server", "serwer_akcji": "danaco-nexus"})
        self.assertFalse(u.serwer_wydaje_polecenia)

    def test_sasiedzi_i_adresy(self) -> None:
        u = z_slownika({
            **MINIMALNE, "adresy_strony": ["http://127.0.0.1:8960/"],
            "sasiedzi": [{"serwer": "danaco-server", "adresy": ["http://10.77.0.1:8960"], "ssh": "danaco-server", "ssh_konto": "admin"}],
        })
        self.assertEqual(u.adresy_strony, ("http://127.0.0.1:8960",))
        self.assertEqual(u.sasiad("danaco-server").ssh_konto, "admin")
        self.assertIsNone(u.sasiad("brak"))

    def test_zarzadzanie_poczta_z_wartosciami_domyslnymi_i_walidacja(self) -> None:
        self.assertIsNone(z_slownika(MINIMALNE).zarzadzanie_poczta)
        poczta = z_slownika({**MINIMALNE, "zarzadzanie_poczta": {"serwer": "danaco-server"}}).zarzadzanie_poczta
        self.assertEqual((poczta.serwer, poczta.adres_api, poczta.uzytkownik), ("danaco-server", "http://127.0.0.1:2580", "admin"))
        self.assertEqual(poczta.plik_hasla, Path("/etc/danaco/secrets/danaco-mail/hotmail/admin.password"))
        zle = [
            {"serwer": "Zla Nazwa"}, {"serwer": "danaco-server", "adres_api": "http://10.0.0.5:2580"}, {"serwer": "danaco-server", "plik_hasla": "wzgledna"},
            {"serwer": "danaco-server", "nieznane": 1}, {}, "tekst",
        ]
        for wartosc in zle:
            with self.subTest(wartosc=wartosc):
                with self.assertRaisesRegex(BladUstawien, "zarzadzanie_poczta"):
                    z_slownika({**MINIMALNE, "zarzadzanie_poczta": wartosc})

    def test_nadpisanie_progu(self) -> None:
        u = z_slownika({**MINIMALNE, "progi": {"dysk_proc": [70, 90]}})
        self.assertEqual(u.progi["dysk_proc"], (70, 90))
        self.assertEqual(u.progi["inody_proc"], (85, 95))

    def test_wycofane_listy_ochrony_sa_przyjmowane_bez_znaczenia(self) -> None:
        wycofane = {
            "uslugi_chronione": ["moja.service"], "uslugi_bez_zatrzymania": ["druga.service"], "uslugi_bez_uruchomienia": ["trzecia.service"],
            "kontenery_chronione": ["baza-*"], "zadania_chronione": ["moje-*.timer"],
        }
        u = z_slownika({**MINIMALNE, **wycofane})
        self.assertEqual(u, z_slownika(MINIMALNE))
        for pole in wycofane:
            with self.subTest(pole=pole):
                self.assertFalse(hasattr(u, pole))

    def test_odrzuca_bledne_wartosci(self) -> None:
        zle = [
            {**MINIMALNE, "nieznane": 1},
            {**MINIMALNE, "port": 0},
            {**MINIMALNE, "port": True},
            {**MINIMALNE, "wyjscie": "wzgledna/sciezka"},
            {**MINIMALNE, "serwer": "Zly Serwer"},
            {**MINIMALNE, "nasluch": ["nie-adres"]},
            {**MINIMALNE, "adresy_strony": ["ftp://x"]},
            {**MINIMALNE, "progi": {"nieznany": [1, 2]}},
            {**MINIMALNE, "progi": {"dysk_proc": [1]}},
            {**MINIMALNE, "co_ile_s": {"probka": 0}},
            {**MINIMALNE, "zapomniane": {"wzorce": ["("]}},
            {**MINIMALNE, "siec": {"vrack": "za-dluga-nazwa-interfejsu"}},
            {**MINIMALNE, "sasiedzi": [{"serwer": "x"}]},
        ]
        for dane in zle:
            with self.subTest(dane=dane), self.assertRaises(BladUstawien):
                z_slownika(dane)

    def test_strony_domyslnie_wylaczone_i_z_rozsadnymi_wartosciami(self) -> None:
        strony = z_slownika(MINIMALNE).strony
        self.assertFalse(strony.wlaczone)
        self.assertEqual((strony.co_ile_s, strony.potwierdzenia, strony.ponowienia, strony.certyfikat_dni_ostrzezenie), (120, 2, 2, 14))
        self.assertEqual(strony.poczta_porty_oczekiwane, (25, 465, 587, 993))
        self.assertEqual(z_slownika(MINIMALNE).katalog_danych, Path("/danaco-nexus/danaco-services/danaco-diagnostic/data"))

    def test_strony_z_ustawien_nadpisan_i_celow_recznych(self) -> None:
        strony = z_slownika({**MINIMALNE, "strony": {
            "wlaczone": True, "co_ile_s": 180, "grupy": {"uslugi": ["Cloud.*"]},
            "nadpisania": [{"host": "Mcp.Przyklad.pl", "kody": [401], "poziom_maks": "ostrzezenie"}],
            "dodatkowe": [{"typ": "https", "adres": "https://Panel.przyklad.pl:8443/zdrowie", "kody": [200, 204]}, {"typ": "tcp", "host": "db.przyklad.pl", "port": 5432}],
            "poczta_porty_dodatkowe": {"mail.*": [995, 4190]}, "dopuszczone_sieci_dns": ["173.245.48.0/20"], "adresy_wlasne": ["203.0.113.10"],
        }}).strony
        self.assertEqual((strony.wlaczone, strony.co_ile_s, strony.grupy["uslugi"], strony.grupy["testowe"][0]), (True, 180, ("cloud.*",), "test.*"))
        self.assertEqual((strony.nadpisania[0].host, strony.nadpisania[0].kody, strony.nadpisania[0].poziom_maks), ("mcp.przyklad.pl", (401,), "ostrzezenie"))
        self.assertEqual((strony.dodatkowe[0].host, strony.dodatkowe[0].kody, strony.dodatkowe[1].port, strony.dodatkowe[1].grupa), ("panel.przyklad.pl", (200, 204), 5432, "poczta"))
        self.assertEqual(strony.poczta_porty_dodatkowe, {"mail.*": (995, 4190)})

    def test_strony_odrzucaja_bledne_wartosci(self) -> None:
        zle = [
            {"nieznane": 1}, {"wlaczone": "tak"}, {"co_ile_s": 5}, {"rownolegle": 0}, {"resolwery": ["nie-adres"]}, {"dopuszczone_sieci_dns": ["nie-siec"]},
            {"grupy": {"nieznana": []}}, {"grupy": {"uslugi": "cloud.*"}}, {"nadpisania": [{"kody": [401]}]}, {"nadpisania": [{"host": "a", "kody": []}]},
            {"nadpisania": [{"host": "a", "grupa": "inna"}]}, {"dodatkowe": [{"typ": "ftp"}]}, {"dodatkowe": [{"typ": "https", "adres": "http://a.pl"}]},
            {"dodatkowe": [{"typ": "poczta", "host": "a.pl", "port": 70000}]}, {"poczta_porty_oczekiwane": [12345]}, {"adresy_wlasne": ["a.b"]},
        ]
        for dane in zle:
            with self.subTest(dane=dane), self.assertRaises(BladUstawien):
                z_slownika({**MINIMALNE, "strony": dane})

    def test_pliki_startowe_serwerow_maja_poprawne_ustawienia_stron(self) -> None:
        katalog = Path(__file__).resolve().parents[2] / "diagnostic-config"
        for nazwa in ("danaco-nexus", "danaco-server"):
            u = z_slownika(json.loads((katalog / f"ustawienia-{nazwa}.json").read_text(encoding="utf-8")))
            self.assertTrue(u.strony.wlaczone, nazwa)

    def test_odwiedziny_domyslnie_wylaczone_i_katalog_danych_poza_programem(self) -> None:
        u = z_slownika(MINIMALNE)
        self.assertFalse(u.odwiedziny.wlaczone)
        self.assertEqual(u.odwiedziny.retencja_dni, 90)
        self.assertEqual(u.odwiedziny.przerwa_wizyty_min, 30)
        self.assertEqual(u.katalog_odwiedzin, Path("/danaco-nexus/danaco-services/danaco-diagnostic/data/odwiedziny"))
        self.assertNotIn(u.katalog_aplikacji, u.katalog_odwiedzin.parents)
        self.assertIsNone(u.odwiedziny.search_console)

    def test_odwiedziny_z_ustawien(self) -> None:
        u = z_slownika({**MINIMALNE, "odwiedziny": {
            "wlaczone": True, "katalog_danych": "/dane/odw", "katalogi_dziennikow": ["/logi"], "witryny": ["a.pl"], "retencja_dni": 30, "co_ile_s": 60,
            "search_console": {"klucz": "/etc/klucz.json", "wlasciwosci": ["sc-domain:a.pl"], "opoznienie_dni": 2},
        }})
        self.assertTrue(u.odwiedziny.wlaczone)
        self.assertEqual(u.katalog_odwiedzin, Path("/dane/odw"))
        self.assertEqual((u.odwiedziny.katalogi_dziennikow, u.odwiedziny.witryny, u.odwiedziny.retencja_dni, u.odwiedziny.co_ile_s), ((Path("/logi"),), ("a.pl",), 30, 60))
        self.assertEqual((u.odwiedziny.search_console.klucz, u.odwiedziny.search_console.wlasciwosci, u.odwiedziny.search_console.opoznienie_dni, u.odwiedziny.search_console.uzupelnienie_dni),
                         (Path("/etc/klucz.json"), ("sc-domain:a.pl",), 2, 486))

    def test_adresy_wewnetrzne_maja_domyslne_serwery_danaco_a_pomijanie_logowan_jest_wlaczone(self) -> None:
        domyslne = z_slownika({**MINIMALNE, "odwiedziny": {}}).odwiedziny
        self.assertEqual(domyslne.adresy_wewnetrzne, ("10.77.0.0/24", "5.39.69.152", "193.70.46.37", "57.128.253.74", "137.74.41.149", "162.19.226.145", "2001:41d0:303:c25::/64", "2001:41d0:8:8798::/64", "2001:41d0:601:1100::/64"))
        self.assertTrue(domyslne.pomijaj_adresy_logowania)
        wlasne = z_slownika({**MINIMALNE, "odwiedziny": {"adresy_wewnetrzne": ["91.201.1.0/24", "2001:db8::1"], "pomijaj_adresy_logowania": False}}).odwiedziny
        self.assertEqual((wlasne.adresy_wewnetrzne, wlasne.pomijaj_adresy_logowania), (("91.201.1.0/24", "2001:db8::1"), False))

    def test_odwiedziny_odrzuca_bledne_wartosci(self) -> None:
        zle = [
            {"nieznane": 1}, {"wlaczone": "tak"}, {"retencja_dni": 0}, {"przerwa_wizyty_min": 500}, {"katalogi_dziennikow": ["wzgledna"]}, {"witryny": [""]},
            {"adresy_wewnetrzne": "10.0.0.1"}, {"adresy_wewnetrzne": ["to nie adres"]}, {"adresy_wewnetrzne": [""]}, {"pomijaj_adresy_logowania": "tak"},
            {"search_console": {"klucz": "wzgledny"}}, {"search_console": {}}, {"search_console": {"klucz": "/k", "nieznane": 1}}, {"search_console": {"klucz": "/k", "uzupelnienie_dni": 900}},
            "tekst", [],
        ]
        for odwiedziny in zle:
            with self.subTest(odwiedziny=odwiedziny), self.assertRaises(BladUstawien):
                z_slownika({**MINIMALNE, "odwiedziny": odwiedziny})

    def test_pliki_startowe_serwerow_sa_poprawne(self) -> None:
        katalog = Path(__file__).resolve().parents[2] / "diagnostic-config"
        for plik in sorted(katalog.glob("ustawienia-*.json")):
            with self.subTest(plik=plik.name):
                ustawienia.wczytaj(plik)
        self.assertTrue(ustawienia.wczytaj(katalog / "ustawienia-danaco-nexus.json").odwiedziny.wlaczone)
        self.assertIsNone(ustawienia.wczytaj(katalog / "ustawienia-danaco-nexus.json").odwiedziny.search_console)
        self.assertTrue(ustawienia.wczytaj(katalog / "ustawienia-danaco-server.json").odwiedziny.wlaczone)
        self.assertIsNotNone(ustawienia.wczytaj(katalog / "ustawienia-danaco-server.json").odwiedziny.search_console)

    def test_serwerem_glownym_jest_danaco_server_a_danaco_nexus_tylko_odczytuje_stan(self) -> None:
        katalog = Path(__file__).resolve().parents[2] / "diagnostic-config"
        glowny = ustawienia.wczytaj(katalog / "ustawienia-danaco-server.json")
        odczyt = ustawienia.wczytaj(katalog / "ustawienia-danaco-nexus.json")
        for u in (glowny, odczyt):
            self.assertEqual(u.serwer_akcji, "danaco-server")
        self.assertTrue(glowny.serwer_wydaje_polecenia)
        self.assertFalse(odczyt.serwer_wydaje_polecenia)
        self.assertEqual(glowny.adres_publiczny, "https://diagnostyka.danaco-group.pl")
        self.assertIsNotNone(glowny.gniazdo_caddy)
        self.assertIsNotNone(glowny.haslo_modul)
        self.assertEqual((glowny.asystent.wlaczony, glowny.asystent.uzytkownik), (True, "diagnostic"))
        self.assertEqual({s.serwer for s in glowny.sasiedzi}, {"danaco-nexus", "danaco-system", "danaco-web", "danaco-data"})
        self.assertEqual([(s.serwer, s.wylaczony) for s in odczyt.sasiedzi],
                         [("danaco-server", False), ("danaco-system", True), ("danaco-web", True), ("danaco-data", True)])
        # Serwer odczytu nie ma strony publicznej, hasła, asystenta, poczty ani powiadomień; jego Caddy nie podaje strony.
        self.assertEqual((odczyt.adres_publiczny, odczyt.gniazdo_caddy, odczyt.haslo_modul, odczyt.poczta, odczyt.email_wlasciciela), (None,) * 5)
        self.assertFalse(odczyt.asystent.wlaczony)
        self.assertIn("diagnostyka.danaco-group.pl", odczyt.strony.wylaczone)

    def test_wczytaj_z_pliku(self) -> None:
        plik = self.katalog / "ustawienia.json"
        plik.write_text(json.dumps(MINIMALNE), encoding="utf-8")
        self.assertEqual(ustawienia.wczytaj(plik).serwer, "danaco-nexus")

    def test_brak_pliku_i_zly_json(self) -> None:
        with self.assertRaisesRegex(BladUstawien, "nie można odczytać"):
            ustawienia.wczytaj(self.katalog / "brak.json")
        plik = self.katalog / "zly.json"
        plik.write_text("{", encoding="utf-8")
        with self.assertRaisesRegex(BladUstawien, "nie jest poprawnym JSON"):
            ustawienia.wczytaj(plik)
        # Plik binarny (np. uszkodzony zapis) daje komunikat o ustawieniach, a nie surowy wyjątek dekodowania.
        plik.write_bytes(b'{"serwer": "\xff\xfe"}')
        with self.assertRaisesRegex(BladUstawien, "nie jest tekstem UTF-8"):
            ustawienia.wczytaj(plik)


class TestFfmpegSerwer(unittest.TestCase):
    NEXUS = {"serwer": "danaco-nexus", "adresy": ["http://10.77.0.2:9180"], "ssh": "danaco-nexus", "ssh_konto": "admin"}

    def ustaw(self, ffmpeg_serwer: object, sasiedzi: list[dict] | None = None):
        return z_slownika({**MINIMALNE, "sasiedzi": [self.NEXUS] if sasiedzi is None else sasiedzi, "asystent": {"mowa": {"ffmpeg_serwer": ffmpeg_serwer}}})

    def test_domyslnie_pusty_czyli_ffmpeg_lokalnie(self) -> None:
        self.assertEqual(z_slownika(MINIMALNE).asystent.mowa.ffmpeg_serwer, "")
        self.assertEqual(self.ustaw("").asystent.mowa.ffmpeg_serwer, "")

    def test_serwer_z_listy_sasiadow_z_kluczem_ssh(self) -> None:
        self.assertEqual(self.ustaw("danaco-nexus").asystent.mowa.ffmpeg_serwer, "danaco-nexus")

    def test_niepoprawne_wartosci_sa_odrzucane(self) -> None:
        for zla in (5, ["danaco-nexus"], "Zła Nazwa", "x;y"):
            with self.subTest(zla=zla), self.assertRaisesRegex(BladUstawien, "ffmpeg_serwer"):
                self.ustaw(zla)

    def test_serwer_spoza_listy_bez_ssh_albo_wylaczony_jest_odrzucany(self) -> None:
        for sasiedzi in ([], [{**self.NEXUS, "ssh": None}], [{**self.NEXUS, "wylaczony": True}], [{**self.NEXUS, "serwer": "danaco-inny"}]):
            with self.subTest(sasiedzi=sasiedzi), self.assertRaisesRegex(BladUstawien, "ffmpeg_serwer"):
                self.ustaw("danaco-nexus", sasiedzi)


class TestSerweraMowyLokalnej(unittest.TestCase):
    NEXUS = {"serwer": "danaco-nexus", "adresy": ["http://10.77.0.2:9180"], "ssh": "danaco-nexus", "ssh_konto": "admin"}

    def ustaw(self, mowa_serwer: object, sasiedzi: list[dict] | None = None):
        return z_slownika({**MINIMALNE, "sasiedzi": [self.NEXUS] if sasiedzi is None else sasiedzi, "asystent": {"mowa": {"mowa_serwer": mowa_serwer}}})

    def test_domyslnie_pusty_czyli_mowa_lokalna_na_tym_serwerze(self) -> None:
        self.assertEqual(z_slownika(MINIMALNE).asystent.mowa.mowa_serwer, "")
        self.assertEqual(self.ustaw("").asystent.mowa.mowa_serwer, "")

    def test_serwer_z_listy_sasiadow_z_kluczem_ssh(self) -> None:
        mowa = self.ustaw("danaco-nexus").asystent.mowa
        self.assertEqual((mowa.mowa_serwer, mowa.ffmpeg_serwer), ("danaco-nexus", ""))

    def test_niepoprawne_wartosci_sa_odrzucane(self) -> None:
        for zla in (5, ["danaco-nexus"], "Zła Nazwa", "x;y"):
            with self.subTest(zla=zla), self.assertRaisesRegex(BladUstawien, "mowa_serwer"):
                self.ustaw(zla)

    def test_serwer_spoza_listy_bez_ssh_albo_wylaczony_jest_odrzucany(self) -> None:
        for sasiedzi in ([], [{**self.NEXUS, "ssh": None}], [{**self.NEXUS, "wylaczony": True}], [{**self.NEXUS, "serwer": "danaco-inny"}]):
            with self.subTest(sasiedzi=sasiedzi), self.assertRaisesRegex(BladUstawien, "mowa_serwer"):
                self.ustaw("danaco-nexus", sasiedzi)

    def test_plik_startowy_danaco_server_kieruje_mowe_na_nexusa_a_nexus_liczy_lokalnie(self) -> None:
        katalog = Path(__file__).resolve().parents[2] / "diagnostic-config"
        serwer = z_slownika(json.loads((katalog / "ustawienia-danaco-server.json").read_text(encoding="utf-8")))
        nexus = z_slownika(json.loads((katalog / "ustawienia-danaco-nexus.json").read_text(encoding="utf-8")))
        self.assertEqual((serwer.asystent.mowa.mowa_serwer, serwer.asystent.mowa.ffmpeg_serwer), ("danaco-nexus", "danaco-nexus"))
        self.assertEqual((nexus.asystent.mowa.mowa_serwer, nexus.asystent.mowa.ffmpeg_serwer), ("", ""))


if __name__ == "__main__":
    unittest.main()
