import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from danaco_diagnostic import zarzadzanie_poczta as zp
from danaco_diagnostic.stalwart import KlientStalwart
from danaco_diagnostic.uwierzytelnianie import BladAkcji

from .mock_stalwart import MockStalwart


class Podstawa(unittest.TestCase):
    def setUp(self) -> None:
        katalog = tempfile.TemporaryDirectory()
        self.addCleanup(katalog.cleanup)
        plik = Path(katalog.name) / "admin.haslo"
        plik.write_text(MockStalwart.HASLO + "\n", encoding="utf-8")
        self.mock_stalwart = MockStalwart()
        self.klient = KlientStalwart("http://127.0.0.1:2580", "admin", plik, self.mock_stalwart.transport, self.mock_stalwart.otworz)

    def kod(self, funkcja, parametry) -> str:
        with self.assertRaises(BladAkcji) as kontekst:
            funkcja(self.klient, parametry)
        return kontekst.exception.kod


class TestKlienta(Podstawa):
    def test_logowanie_haslem_administratora_i_konto_zarzadzania(self) -> None:
        self.assertEqual(self.klient.konto_zarzadzania, "b")

    def test_zle_haslo_to_odmowa_bez_hasla_w_komunikacie(self) -> None:
        self.klient._plik_hasla.write_text("inne", encoding="utf-8")
        with self.assertRaises(BladAkcji) as kontekst:
            self.klient.sesja()
        self.assertEqual(kontekst.exception.kod, "stalwart-odmowa")
        self.assertNotIn("inne", kontekst.exception.komunikat)

    def test_brak_polaczenia(self) -> None:
        self.mock_stalwart.niedostepny = True
        self.assertEqual(self.kod(zp.przeglad, {}), "stalwart-niedostepny")

    def test_brak_pliku_hasla(self) -> None:
        self.klient._plik_hasla.unlink()
        self.assertEqual(self.kod(zp.przeglad, {}), "stalwart-odmowa")

    def test_blad_metody_jmap_to_wyjatek_z_opisem(self) -> None:
        with self.assertRaises(BladAkcji) as kontekst:
            self.klient.wywolaj([["x:Nic/zrob", {"accountId": "b"}]])
        self.assertEqual(kontekst.exception.kod, "stalwart-blad")
        self.assertIn("x:Nic/zrob", kontekst.exception.komunikat)


class TestOdczytu(Podstawa):
    def test_przeglad_domen_z_kontami_aliasami_i_limitami(self) -> None:
        self.mock_stalwart.konta["j"]["quotas"] = {"maxDiskQuota": 5_000_000}
        domeny = {d["nazwa"]: d for d in zp.przeglad(self.klient, {})["domeny"]}
        self.assertEqual(list(domeny), ["danaco-core.pl", "danaco-group.pl", "pusta.pl"])
        support = domeny["danaco-core.pl"]["konta"][0]
        self.assertEqual((support["adres"], support["rozmiar_b"], support["limit_b"], support["wylaczone"], support["administrator"]), ("support@danaco-core.pl", 2_000_000, 5_000_000, False, False))
        grupa = {k["adres"]: k for k in domeny["danaco-group.pl"]["konta"]}
        self.assertTrue(grupa["admin@danaco-group.pl"]["administrator"])
        self.assertEqual([a["adres"] for a in grupa["dariusz@danaco-group.pl"]["aliasy"]], ["postmaster@danaco-core.pl"])
        self.assertEqual(domeny["pusta.pl"]["konta"], [])

    def test_przeglad_nie_zawiera_hasel(self) -> None:
        self.assertNotIn("stare-haslo-konta", json.dumps(zp.przeglad(self.klient, {})))

    def test_wylaczone_konto_jest_oznaczone(self) -> None:
        self.mock_stalwart.konta["j"]["permissions"] = {"@type": "Merge", "enabledPermissions": {}, "disabledPermissions": {"authenticate": True}}
        konta = {k["adres"]: k for d in zp.przeglad(self.klient, {})["domeny"] for k in d["konta"]}
        self.assertTrue(konta["support@danaco-core.pl"]["wylaczone"])

    def test_rekordy_dns_z_pliku_strefy(self) -> None:
        wynik = zp.domena_dns(self.klient, {"id": "c"})
        rodzaje = {r["rodzaj"]: r for r in wynik["rekordy"]}
        self.assertEqual(wynik["brakuje"], [])
        self.assertEqual((rodzaje["mx"]["nazwa"], rodzaje["mx"]["wartosc"]), ("danaco-core.pl", "10 mail.danaco-group.pl."))
        self.assertEqual(rodzaje["spf"]["wartosc"], "v=spf1 mx -all")
        self.assertEqual(rodzaje["dkim"]["wartosc"], "v=DKIM1; k=rsa; h=sha256; p=AAAABBBB")
        self.assertTrue(rodzaje["dmarc"]["wartosc"].startswith("v=DMARC1"))
        self.assertEqual(rodzaje["inne"]["typ"], "CNAME")

    def test_domena_bez_rekordow_zglasza_brakujace(self) -> None:
        self.assertEqual(zp.domena_dns(self.klient, {"id": "e"})["brakuje"], ["mx", "spf", "dkim", "dmarc"])
        self.assertEqual(self.kod(zp.domena_dns, {"id": "zzz"}), "domena-nieznana")
        self.assertEqual(self.kod(zp.domena_dns, {"id": "../etc"}), "dane-niepoprawne")

    def test_foldery_w_kolejnosci_rol_z_zagniezdzeniem(self) -> None:
        foldery = zp.foldery(self.klient, {"konto": "j"})["foldery"]
        self.assertEqual([(f["nazwa"], f["glebokosc"]) for f in foldery], [("Inbox", 0), ("Faktury", 1), ("Deleted Items", 0)])
        self.assertEqual((foldery[0]["wiadomosci"], foldery[0]["nieprzeczytane"]), (2, 1))

    def test_lista_wiadomosci_od_najnowszej_ze_stronicowaniem_i_szukaniem(self) -> None:
        wynik = zp.wiadomosci(self.klient, {"konto": "j", "folder": "i1", "limit": 1})
        self.assertEqual((wynik["razem"], [m["id"] for m in wynik["wiadomosci"]]), (2, ["m1"]))
        pierwsza = wynik["wiadomosci"][0]
        self.assertEqual((pierwsza["od"][0]["adres"], pierwsza["temat"], pierwsza["nieprzeczytana"], pierwsza["zalaczniki"]), ("jan@example.pl", "Zapytanie", True, True))
        druga = zp.wiadomosci(self.klient, {"konto": "j", "folder": "i1", "pozycja": 1, "limit": 1})
        self.assertEqual(([m["id"] for m in druga["wiadomosci"]], druga["wiadomosci"][0]["nieprzeczytana"]), (["m2"], False))
        self.assertEqual([m["id"] for m in zp.wiadomosci(self.klient, {"konto": "j", "folder": "i1", "szukaj": "stare"})["wiadomosci"]], ["m2"])

    def test_zle_parametry_listy_wiadomosci(self) -> None:
        for p in ({"konto": "j", "folder": "i1", "limit": 0}, {"konto": "j", "folder": "i1", "limit": 5000}, {"konto": "j", "folder": "i1", "pozycja": -1}, {"konto": "j"}):
            with self.subTest(p=p):
                self.assertEqual(self.kod(zp.wiadomosci, p), "dane-niepoprawne")

    def test_wiadomosc_z_html_tekstem_i_zalacznikami(self) -> None:
        m = zp.wiadomosc(self.klient, {"konto": "j", "id": "m1"})
        self.assertEqual((m["temat"], m["tekst"], m["obciete"]), ("Zapytanie", "Treść", False))
        self.assertIn("<script>", m["html"])
        self.assertEqual(m["zalaczniki"], [{"blob": "blob1", "nazwa": "oferta.pdf", "typ": "application/pdf", "rozmiar_b": 8}])
        self.assertEqual(self.kod(zp.wiadomosc, {"konto": "j", "id": "nie-ma"}), "wiadomosc-nieznana")

    def test_zalacznik_to_wiersz_naglowka_i_bajty(self) -> None:
        wyjscie = io.BytesIO()
        zp.zalacznik(self.klient, {"konto": "j", "blob": "blob1", "nazwa": "oferta.pdf", "typ": "application/pdf"}, wyjscie)
        naglowek, _, tresc = wyjscie.getvalue().partition(b"\n")
        self.assertEqual(json.loads(naglowek), {"nazwa": "oferta.pdf", "rozmiar": 8, "typ": "application/pdf"})
        self.assertEqual(tresc, b"%PDF-1.4")

    def test_identyfikator_zalacznika_stalwarta_ma_ponad_64_znaki(self) -> None:
        blob = "c" + "b1kkkpaulr0lojva77xbt20m2s7cmkpzwq2iaa7m7a3d17qiqysod" * 2 + "yaa"
        self.assertGreater(len(blob), 64)
        self.mock_stalwart.zalaczniki[blob] = b"x"
        wyjscie = io.BytesIO()
        zp.zalacznik(self.klient, {"konto": "j", "blob": blob, "nazwa": "a"}, wyjscie)
        self.assertTrue(wyjscie.getvalue().endswith(b"\nx"))
        for zly in ("../x", "a" * 256, "", 5, "blob1\n"):
            with self.subTest(zly=zly), self.assertRaises(BladAkcji) as kontekst:
                zp.zalacznik(self.klient, {"konto": "j", "blob": zly}, io.BytesIO())
            self.assertEqual((kontekst.exception.kod, kontekst.exception.komunikat), ("dane-niepoprawne", "Nie rozpoznano załącznika."))

    def test_identyfikatory_i_nazwy_z_koncowym_znakiem_nowego_wiersza_sa_odrzucane(self) -> None:
        # `$` we wzorcu dopasowuje się przed końcowym `\n`, więc `match` przepuszczał identyfikator z nowym wierszem do zapytania JMAP.
        self.assertEqual(self.kod(zp.foldery, {"konto": "j\n"}), "dane-niepoprawne")
        self.assertEqual(self.kod(zp.konto_utworz, {"nazwa": "jan\nkowalski", "domena_id": "b"}), "nazwa-niepoprawna")
        self.assertIsNone(zp.NAZWA_DOMENY.match("przyklad.pl\n"))
        self.assertIsNone(zp.NAZWA_KONTA.match("jan\n"))
        self.assertTrue(zp.NAZWA_DOMENY.fullmatch("przyklad.pl") and zp.NAZWA_KONTA.fullmatch("jan.kowalski+biuro"))

    def test_zbyt_duzy_zalacznik_jest_odrzucony_przed_wyslaniem(self) -> None:
        with mock.patch.object(zp, "MAKS_ZALACZNIK_B", 4):
            with self.assertRaises(BladAkcji) as kontekst:
                zp.zalacznik(self.klient, {"konto": "j", "blob": "blob1"}, io.BytesIO())
        self.assertEqual(kontekst.exception.kod, "za-duzy")
        self.assertIn("za duży", kontekst.exception.komunikat)

    def test_zalacznik_bez_podanego_rozmiaru_ma_osobny_komunikat_zamiast_za_duzy(self) -> None:
        self.mock_stalwart.bez_rozmiaru = True
        wyjscie = io.BytesIO()
        with self.assertRaises(BladAkcji) as kontekst:
            zp.zalacznik(self.klient, {"konto": "j", "blob": "blob1"}, wyjscie)
        self.assertEqual(kontekst.exception.kod, "stalwart-blad")
        self.assertIn("nie podał rozmiaru załącznika", kontekst.exception.komunikat)
        self.assertNotIn("za duży", kontekst.exception.komunikat)
        self.assertEqual(wyjscie.getvalue(), b"")


class TestZmianKont(Podstawa):
    def test_utworzenie_konta_z_wygenerowanym_haslem_i_limitem(self) -> None:
        wynik = zp.konto_utworz(self.klient, {"nazwa": "Nowy.Test", "domena_id": "c", "opis": "Konto próbne", "limit_b": 1048576})
        self.assertEqual(wynik["adres"], "nowy.test@danaco-core.pl")
        self.assertGreaterEqual(len(wynik["haslo"]), 20)
        konto = self.mock_stalwart.konta[wynik["id"]]
        self.assertEqual((konto["roles"], konto["quotas"], konto["description"]), ({"@type": "User"}, {"maxDiskQuota": 1048576}, "Konto próbne"))
        self.assertEqual(konto["credentials"]["0"]["secret"], wynik["haslo"])

    def test_wpisane_haslo_nie_wraca_w_odpowiedzi(self) -> None:
        wynik = zp.konto_utworz(self.klient, {"nazwa": "wpisane", "domena_id": "c", "haslo": "Bardzo-Dlugie-Haslo-1"})
        self.assertIsNone(wynik["haslo"])
        self.assertNotIn("Bardzo-Dlugie-Haslo-1", json.dumps(wynik))
        self.assertEqual(self.mock_stalwart.konta[wynik["id"]]["credentials"]["0"]["secret"], "Bardzo-Dlugie-Haslo-1")

    def test_walidacja_utworzenia(self) -> None:
        przypadki = [
            ({"nazwa": "support", "domena_id": "c"}, "nazwa-zajeta"),
            ({"nazwa": "postmaster", "domena_id": "c"}, "nazwa-zajeta"),
            ({"nazwa": "Zła Nazwa", "domena_id": "c"}, "nazwa-niepoprawna"),
            ({"nazwa": ".kropka", "domena_id": "c"}, "nazwa-niepoprawna"),
            ({"nazwa": "ok", "domena_id": "zzz"}, "domena-nieznana"),
            ({"nazwa": "ok", "domena_id": "c", "haslo": "krotkie"}, "haslo-za-krotkie"),
            ({"nazwa": "ok", "domena_id": "c", "limit_b": 0}, "dane-niepoprawne"),
            ({"nazwa": "ok", "domena_id": "c", "opis": "a\nb"}, "dane-niepoprawne"),
            ({"domena_id": "c"}, "dane-niepoprawne"),
        ]
        for parametry, oczekiwany in przypadki:
            with self.subTest(parametry=parametry):
                self.assertEqual(self.kod(zp.konto_utworz, parametry), oczekiwany)

    def test_zmiana_hasla_generowana_i_wpisana(self) -> None:
        wynik = zp.konto_haslo(self.klient, {"id": "j"})
        self.assertEqual(self.mock_stalwart.konta["j"]["credentials"]["0"]["secret"], wynik["haslo"])
        wpisane = zp.konto_haslo(self.klient, {"id": "j", "haslo": "Nowe-Haslo-123456"})
        self.assertIsNone(wpisane["haslo"])
        self.assertEqual(self.mock_stalwart.konta["j"]["credentials"]["0"]["secret"], "Nowe-Haslo-123456")

    def test_limit_ustawienie_i_zdjecie(self) -> None:
        zp.konto_limit(self.klient, {"id": "j", "limit_b": 123456})
        self.assertEqual(self.mock_stalwart.konta["j"]["quotas"], {"maxDiskQuota": 123456})
        self.assertIsNone(zp.konto_limit(self.klient, {"id": "j", "limit_b": None})["limit_b"])
        self.assertEqual(self.mock_stalwart.konta["j"]["quotas"], {})

    def test_aliasy_dodanie_zajetosc_i_usuniecie(self) -> None:
        wynik = zp.alias_dodaj(self.klient, {"id": "j", "nazwa": "Biuro", "domena_id": "b"})
        self.assertEqual(wynik["alias"], "biuro@danaco-group.pl")
        self.assertEqual(self.mock_stalwart.konta["j"]["aliases"], {"0": {"enabled": True, "name": "biuro", "domainId": "b", "description": None}})
        self.assertEqual(self.kod(zp.alias_dodaj, {"id": "j", "nazwa": "biuro", "domena_id": "b"}), "nazwa-zajeta")
        self.assertEqual(self.kod(zp.alias_dodaj, {"id": "k", "nazwa": "postmaster", "domena_id": "c"}), "nazwa-zajeta")
        zp.alias_dodaj(self.klient, {"id": "j", "nazwa": "druga", "domena_id": "b"})
        zp.alias_usun(self.klient, {"id": "j", "nazwa": "biuro", "domena_id": "b"})
        self.assertEqual([a["name"] for a in self.mock_stalwart.konta["j"]["aliases"].values()], ["druga"])
        self.assertEqual(self.kod(zp.alias_usun, {"id": "j", "nazwa": "biuro", "domena_id": "b"}), "alias-nieznany")

    def test_wylaczenie_i_wlaczenie_konta(self) -> None:
        zp.konto_wlacz(self.klient, {"id": "j", "wlaczone": False})
        self.assertEqual(self.mock_stalwart.konta["j"]["permissions"], {"@type": "Merge", "enabledPermissions": {}, "disabledPermissions": {"authenticate": True}})
        zp.konto_wlacz(self.klient, {"id": "j", "wlaczone": True})
        self.assertEqual(self.mock_stalwart.konta["j"]["permissions"], {"@type": "Inherit"})

    def test_wlaczenie_zostawia_inne_uprawnienia(self) -> None:
        self.mock_stalwart.konta["j"]["permissions"] = {"@type": "Merge", "enabledPermissions": {}, "disabledPermissions": {"authenticate": True, "emailSend": True}}
        zp.konto_wlacz(self.klient, {"id": "j", "wlaczone": True})
        self.assertEqual(self.mock_stalwart.konta["j"]["permissions"]["disabledPermissions"], {"emailSend": True})

    def test_konto_z_wlasnymi_uprawnieniami_nie_jest_zmieniane(self) -> None:
        self.mock_stalwart.konta["j"]["permissions"] = {"@type": "Replace", "enabledPermissions": {"authenticate": True}, "disabledPermissions": {}}
        self.assertEqual(self.kod(zp.konto_wlacz, {"id": "j", "wlaczone": False}), "konto-chronione")
        self.assertEqual(self.kod(zp.konto_wlacz, {"id": "k", "wlaczone": "tak"}), "dane-niepoprawne")

    def test_usuniecie_konta_nie_wymaga_wpisywania_adresu(self) -> None:
        self.assertIn("j", self.mock_stalwart.konta)
        self.assertEqual(zp.konto_usun(self.klient, {"id": "j"})["adres"], "support@danaco-core.pl")
        self.assertNotIn("j", self.mock_stalwart.konta)

    def test_konto_administratora_nie_jest_chronione_przed_zmianami(self) -> None:
        self.assertEqual(zp.konto_limit(self.klient, {"id": "a", "limit_b": 5})["id"], "a")
        self.assertEqual(zp.konto_wlacz(self.klient, {"id": "a", "wlaczone": False})["wlaczone"], False)
        self.assertEqual(zp.alias_dodaj(self.klient, {"id": "a", "nazwa": "x", "domena_id": "b"})["alias"], "x@danaco-group.pl")
        self.assertEqual(zp.konto_usun(self.klient, {"id": "a"})["adres"], "admin@danaco-group.pl")
        self.assertNotIn("a", self.mock_stalwart.konta)

    def test_konto_diagnostyki_i_konta_z_uprawnieniami_administracyjnymi_sa_oznaczone_ale_nie_chronione(self) -> None:
        self.mock_stalwart.konta["j"]["roles"] = {"@type": "Custom"}
        self.assertEqual(zp.konto_limit(self.klient, {"id": "j", "limit_b": 5})["id"], "j")
        self.mock_stalwart.konta["j"]["roles"] = {"@type": "User"}
        self.mock_stalwart.konta["j"]["permissions"] = {"@type": "Merge", "enabledPermissions": {"authenticate": True, "sysSettingsEdit": True}, "disabledPermissions": {}}
        self.assertEqual(zp.konto_haslo(self.klient, {"id": "j"})["id"], "j")
        self.mock_stalwart.konta["j"]["permissions"] = {"@type": "Inherit"}
        self.mock_stalwart.konta["k"]["name"] = "admin"
        self.assertEqual(zp.konto_limit(self.klient, {"id": "k", "limit_b": 5})["id"], "k")
        konta = {k["id"]: k for d in zp.przeglad(self.klient, {})["domeny"] for k in d["konta"]}
        self.assertTrue(konta["k"]["administrator"])
        self.assertFalse(konta["j"]["administrator"])

    def test_haslo_zmieniane_w_poswiadczeniu_typu_password_nie_w_pierwszym(self) -> None:
        self.mock_stalwart.konta["j"]["credentials"] = {"0": {"@type": "AppPassword", "secret": "****"}, "3": {"@type": "Password", "secret": "stare"}}
        wynik = zp.konto_haslo(self.klient, {"id": "j"})
        self.assertEqual(self.mock_stalwart.konta["j"]["credentials"]["3"]["secret"], wynik["haslo"])
        self.assertEqual(self.mock_stalwart.konta["j"]["credentials"]["0"]["secret"], "****")
        self.mock_stalwart.konta["j"]["credentials"] = {"0": {"@type": "AppPassword", "secret": "****"}}
        self.assertEqual(self.kod(zp.konto_haslo, {"id": "j"}), "konto-chronione")

    def test_nieistniejace_konto_w_skrzynce_to_komunikat(self) -> None:
        for funkcja, p in ((zp.foldery, {"konto": "zzz"}), (zp.wiadomosci, {"konto": "zzz", "folder": "a"}), (zp.wiadomosc, {"konto": "zzz", "id": "a"})):
            with self.subTest(funkcja=funkcja.__name__):
                self.assertEqual(self.kod(funkcja, p), "konto-nieznane")

    def test_nieznane_konto(self) -> None:
        self.assertEqual(self.kod(zp.konto_limit, {"id": "zzz", "limit_b": 5}), "konto-nieznane")


class TestDomen(Podstawa):
    def test_dodanie_domeny(self) -> None:
        wynik = zp.domena_dodaj(self.klient, {"nazwa": "Przyklad.PL", "opis": "Nowa"})
        self.assertEqual(wynik["nazwa"], "przyklad.pl")
        self.assertEqual(self.mock_stalwart.domeny[wynik["id"]]["description"], "Nowa")

    def test_walidacja_dodania(self) -> None:
        self.assertEqual(self.kod(zp.domena_dodaj, {"nazwa": "danaco-core.pl"}), "nazwa-zajeta")
        for zla in ("bez-kropki", "zla nazwa.pl", "-a.pl", "a..pl", "x.p"):
            with self.subTest(zla=zla):
                self.assertEqual(self.kod(zp.domena_dodaj, {"nazwa": zla}), "nazwa-niepoprawna")

    def test_usuniecie_domeny_wymaga_pustej_domeny_ale_nie_wpisywania_nazwy(self) -> None:
        self.assertEqual(self.kod(zp.domena_usun, {"id": "c"}), "domena-niepusta")
        self.mock_stalwart.konta["k"]["aliases"] = {"0": {"enabled": True, "name": "x", "domainId": "e", "description": None}}
        self.assertEqual(self.kod(zp.domena_usun, {"id": "e"}), "domena-niepusta")
        self.mock_stalwart.konta["k"]["aliases"] = {}
        zp.domena_usun(self.klient, {"id": "e"})
        self.assertNotIn("e", self.mock_stalwart.domeny)


class TestPolecenia(Podstawa):
    def uruchom(self, operacja: str, parametry: str) -> tuple[int, str, str]:
        with mock.patch("sys.stdout", io.StringIO()) as wyjscie, mock.patch("sys.stderr", io.StringIO()) as bledy:
            kod = zp.main(operacja, parametry, self.klient)
        return kod, wyjscie.getvalue(), bledy.getvalue()

    def test_wynik_json_na_stdout(self) -> None:
        kod, wyjscie, bledy = self.uruchom("foldery", '{"konto": "j"}')
        self.assertEqual((kod, bledy), (0, ""))
        self.assertEqual(len(json.loads(wyjscie)["foldery"]), 3)

    def test_odmowa_to_kod_2_i_json_na_stderr(self) -> None:
        self.mock_stalwart.konta["j"]["permissions"] = {"@type": "Replace", "enabledPermissions": {}, "disabledPermissions": {}}
        kod, wyjscie, bledy = self.uruchom("konto-wlacz", '{"id": "j", "wlaczone": false}')
        self.assertEqual((kod, wyjscie), (2, ""))
        self.assertEqual(json.loads(bledy)["kod"], "konto-chronione")

    def test_niepoprawny_json_i_nie_obiekt(self) -> None:
        for parametry in ("{", "[]"):
            odmowa = json.loads(self.uruchom("przeglad", parametry)[2])
            self.assertEqual(odmowa["kod"], "dane-niepoprawne", parametry)
            self.assertEqual(odmowa["komunikat"], "Dane żądania są uszkodzone. Odśwież stronę i spróbuj jeszcze raz.")

    def test_blad_wartosci_z_operacji_nie_jest_zglaszany_jako_uszkodzone_dane(self) -> None:
        # Tylko uszkodzony JSON parametrów to odmowa „dane uszkodzone”; `ValueError` z operacji (błąd programu) ma wyjść ze śladem.
        with mock.patch.dict(zp.OPERACJE, {"przeglad": mock.Mock(side_effect=ValueError("błąd programu"))}), \
                mock.patch("sys.stdout", io.StringIO()), mock.patch("sys.stderr", io.StringIO()), self.assertRaises(ValueError):
            zp.main("przeglad", "{}", self.klient)

    def test_parametry_polecenia_sa_pierwszym_wierszem_wejscia_a_reszta_zostaje_dla_operacji(self) -> None:
        from danaco_diagnostic import __main__ as program
        wejscie = mock.Mock(buffer=io.BytesIO('{"nazwa": "ż", "haslo": "Tajne-123456789"}\ndane pliku'.encode()))
        with mock.patch("sys.stdin", wejscie):
            self.assertEqual(json.loads(program._parametry_z_wejscia()), {"nazwa": "ż", "haslo": "Tajne-123456789"})
            self.assertEqual(wejscie.buffer.read(), b"dane pliku")

    def test_parser_nie_przyjmuje_parametrow_w_argumencie(self) -> None:
        from danaco_diagnostic import __main__ as program
        parser = program.zbuduj_parser()
        self.assertEqual(parser.parse_args(["poczta", "przeglad", "-"]).parametry, "-")
        for polecenie in ("poczta", "pliki"):
            with self.subTest(polecenie=polecenie), mock.patch("sys.stderr", io.StringIO()), self.assertRaises(SystemExit):
                parser.parse_args([polecenie, "lista" if polecenie == "pliki" else "przeglad", '{"haslo": "x"}'])

    def test_haslo_wygenerowane_ma_rozne_znaki_i_nie_powtarza_sie(self) -> None:
        hasla = {zp.generuj_haslo() for _ in range(20)}
        self.assertEqual(len(hasla), 20)
        for haslo in hasla:
            self.assertTrue(haslo.isalnum() and any(z.isupper() for z in haslo) and any(z.islower() for z in haslo) and any(z.isdigit() for z in haslo))


if __name__ == "__main__":
    unittest.main()
