import json
import shlex
import unittest
from unittest import mock

from danaco_diagnostic.domeny.serwery.zdalne import OperacjeSerwerow, WykonawcaZdalny
from danaco_diagnostic.pliki_serwerow import PlikiSerwerow
from danaco_diagnostic.poczta_serwerow import OPERACJE_ODCZYTU, PocztaSerwerow
from danaco_diagnostic.uwierzytelnianie import BladAkcji

from .podstawa import FalszywyZegar, PrzypadekZKatalogiem, ustawienia_probne

ZARZADZANIE = {"serwer": "danaco-server"}


class TestPocztySerwerow(PrzypadekZKatalogiem):
    def poczta(self, zarzadzanie: dict | None = ZARZADZANIE, **opcje) -> PocztaSerwerow:
        dane = {"sasiedzi": [{"serwer": "danaco-server", "adresy": [], "ssh": "danaco-server", "ssh_konto": "danaco-official"}]}
        if zarzadzanie is not None:
            dane["zarzadzanie_poczta"] = zarzadzanie
        u = ustawienia_probne(self.katalog, **dane)
        sasiedzi = mock.Mock()
        sasiedzi.gniazdo.return_value = None
        self.zegar = FalszywyZegar(100.0)
        return PocztaSerwerow(lambda: u, sasiedzi, zegar=self.zegar, **opcje)

    def test_polecenie_idzie_do_serwera_pocztowego_przez_ssh(self) -> None:
        polecenie = self.poczta().polecenie("danaco-server", "przeglad")
        self.assertEqual(polecenie[-2], "danaco-server")
        self.assertEqual(shlex.split(polecenie[-1]), ["sudo", "-n", "/usr/local/sbin/danaco-diagnostic", "poczta", "przeglad", "-"])

    def test_polecenie_lokalne_gdy_serwer_pocztowy_to_ten_serwer(self) -> None:
        polecenie = self.poczta({"serwer": "danaco-nexus"}).polecenie("danaco-nexus", "foldery")
        self.assertEqual(polecenie[:3], ["systemd-run", "--quiet", "--pipe"])
        self.assertEqual(polecenie[-3:], ["poczta", "foldery", "-"])

    def test_wykonaj_zleca_operacje_serwerowi_z_ustawien(self) -> None:
        p = self.poczta()
        proces = mock.Mock(returncode=0)
        proces.communicate.return_value = (b'{"domeny": []}', b"")
        p._uruchom = mock.Mock(return_value=proces)
        self.assertEqual(p.wykonaj("przeglad", {}), {"domeny": []})
        self.assertEqual(p._uruchom.call_args.args[0][-2], "danaco-server")

    def test_haslo_nowego_konta_nie_trafia_do_argumentow_procesu_na_zadnej_drodze(self) -> None:
        for zarzadzanie in ({"serwer": "danaco-server"}, {"serwer": "danaco-nexus"}):
            with self.subTest(zarzadzanie=zarzadzanie):
                p = self.poczta(zarzadzanie)
                proces = mock.Mock(returncode=0)
                proces.communicate.return_value = (b'{"id": "q", "adres": "a@b.pl", "haslo": null}', b"")
                p._uruchom = mock.Mock(return_value=proces)
                p.wykonaj("konto-utworz", {"nazwa": "a", "domena_id": "c", "haslo": "SuperTajneHaslo-123"})
                self.assertNotIn("SuperTajneHaslo-123", " ".join(p._uruchom.call_args.args[0]))
                zapisane = b"".join(c.args[0] for c in proces.stdin.write.call_args_list)
                self.assertIn(b"SuperTajneHaslo-123", zapisane)

    def test_brak_ustawienia_to_czytelna_odmowa(self) -> None:
        p = self.poczta(None)
        with self.assertRaises(BladAkcji) as kontekst:
            p.wykonaj("przeglad", {})
        self.assertEqual(kontekst.exception.kod, "poczta-nieskonfigurowana")
        with self.assertRaises(BladAkcji):
            p.cloudflare()

    def test_odczyt_po_zerwanym_polaczeniu_jest_ponawiany_raz_a_zmiana_nie(self) -> None:
        p = self.poczta()
        zerwany = mock.Mock(returncode=255)
        zerwany.communicate.return_value = (b"", b"")
        dobry = mock.Mock(returncode=0)
        dobry.communicate.return_value = (b'{"foldery": []}', b"")
        p._uruchom = mock.Mock(side_effect=[zerwany, dobry])
        self.assertEqual(p.wykonaj("foldery", {"konto": "j"}), {"foldery": []})
        p._uruchom = mock.Mock(side_effect=[zerwany, dobry])
        with self.assertRaises(BladAkcji) as kontekst:
            p.wykonaj("konto-usun", {"id": "j"})
        self.assertEqual((kontekst.exception.kod, p._uruchom.call_count), ("serwer-niedostepny", 1))

    def test_odmowa_modulu_poczty_trafia_do_strony(self) -> None:
        p = self.poczta()
        proces = mock.Mock(returncode=2)
        proces.communicate.return_value = (b"", json.dumps({"kod": "konto-chronione", "komunikat": "Chronione."}).encode())
        p._uruchom = mock.Mock(return_value=proces)
        with self.assertRaises(BladAkcji) as kontekst:
            p.wykonaj("konto-usun", {"id": "a"})
        self.assertEqual((kontekst.exception.kod, kontekst.exception.komunikat), ("konto-chronione", "Chronione."))

    def test_blad_programu_na_serwerze_trafia_do_dziennika_z_koncem_stderr_bez_sekretow(self) -> None:
        """Kod wyjścia spoza umowy (0, 2, 255), np. wyjątek programu: właściciel dostaje ogólny błąd, a przyczyna z końca stderr idzie do dziennika
        usługi po zasłonięciu sekretów; odmowa JSON (kod 2) i brak łączności (255) nie zaśmiecają dziennika (A04-10)."""
        p = self.poczta()
        proces = mock.Mock(returncode=1)
        proces.communicate.return_value = (b"", b"Traceback (most recent call last):\n  File x\nValueError: haslo=SuperTajneHaslo-123\n")
        p._uruchom = mock.Mock(return_value=proces)
        with mock.patch("danaco_diagnostic.domeny.serwery.zdalne.dziennik") as dziennik, self.assertRaises(BladAkcji) as kontekst:
            p.wykonaj("przeglad", {})
        self.assertEqual(kontekst.exception.kod, "blad-wykonania")
        zrodlo, blad = dziennik.blad_zrodla.call_args.args
        self.assertEqual(zrodlo, "poczta-przeglad")
        self.assertIn("kodem 1", str(blad))
        self.assertIn("ValueError", str(blad))
        self.assertNotIn("SuperTajneHaslo-123", str(blad), "sekret z komunikatu błędu nie trafia do dziennika")
        for kod, bledy in ((2, json.dumps({"kod": "konto-chronione", "komunikat": "Chronione."}).encode()), (255, b"")):
            with self.subTest(kod=kod):
                proces = mock.Mock(returncode=kod)
                proces.communicate.return_value = (b"", bledy)
                p._uruchom = mock.Mock(return_value=proces)
                with mock.patch("danaco_diagnostic.domeny.serwery.zdalne.dziennik") as dziennik, self.assertRaises(BladAkcji):
                    p.wykonaj("konto-usun", {"id": "a"})
                dziennik.blad_zrodla.assert_not_called()

    def test_token_zalacznika_niesie_parametry_operacji(self) -> None:
        p = self.poczta()
        token = p.token_zalacznika("10.77.0.10", "j", "blob1", "oferta.pdf", "application/pdf")
        pobranie = p.odbierz_pobranie(token, "10.77.0.10")
        self.assertEqual((pobranie.serwer, pobranie.operacja, pobranie.podglad), ("danaco-server", "zalacznik", False))
        self.assertEqual(pobranie.parametry, {"konto": "j", "blob": "blob1", "nazwa": "oferta.pdf", "typ": "application/pdf"})
        proces = mock.Mock()
        proces.stdout.readline.return_value = b'{"nazwa": "oferta.pdf", "rozmiar": 8}\n'
        p._uruchom = mock.Mock(return_value=proces)
        _, naglowek = p.otworz_pobranie(pobranie)
        self.assertEqual(naglowek["rozmiar"], 8)
        self.assertEqual(shlex.split(p._uruchom.call_args.args[0][-1])[3:6], ["poczta", "zalacznik", "-"])

    def test_przeglad_cloudflare_bez_tokenu_to_stan_nie_blad(self) -> None:
        p = self.poczta()
        wynik = p.przeglad_cloudflare()
        self.assertFalse(wynik["dostepny"])
        self.assertEqual((wynik["kod"], wynik["strefy"]), ("cloudflare-brak-tokenu", []))

    def test_przeglad_cloudflare_z_tokenem(self) -> None:
        plik = self.katalog / "token"
        plik.write_text("t", encoding="utf-8")
        p = self.poczta({"serwer": "danaco-server", "plik_tokenu_cloudflare": str(plik)}, transport_cloudflare=lambda *_: (200, {"success": True, "result": [], "result_info": {"total_pages": 1}}))
        self.assertEqual(p.przeglad_cloudflare(), {"dostepny": True, "strefy": [], "adresy": [], "blad_adresow": None})


class TestOdwzorowaniaOperacjiPoczty(PrzypadekZKatalogiem):
    """Adapter poczty to operacje podpolecenia `poczta` na wykonawcy zdalnym (nie podklasa adaptera plików); wykonawca jest tu atrapą."""

    def setUp(self) -> None:
        super().setUp()
        u = ustawienia_probne(self.katalog, zarzadzanie_poczta=ZARZADZANIE)
        self.wykonawca = mock.Mock(spec=WykonawcaZdalny)
        self.poczta = PocztaSerwerow(lambda: u, mock.Mock(), wykonawca=self.wykonawca)

    def test_poczta_nie_dziedziczy_po_adapterze_plikow(self) -> None:
        self.assertIsInstance(self.poczta, OperacjeSerwerow)
        self.assertNotIsInstance(self.poczta, PlikiSerwerow)
        self.assertEqual(self.poczta.grupa, "poczta")
        self.assertEqual(self.poczta.operacje_z_limitem_jednostki, frozenset())

    def test_lista_operacji_odczytu(self) -> None:
        """Tylko odczyty wolno powtórzyć po zerwanym połączeniu; zmiany (konta, aliasy, domeny) idą jednym wywołaniem."""
        self.assertEqual(OPERACJE_ODCZYTU, frozenset({"przeglad", "domena-dns", "foldery", "wiadomosci", "wiadomosc"}))

    def test_odczyty_ida_z_ponawianiem_i_limitem_minuty_a_zmiany_bez_ponawiania(self) -> None:
        for operacja in sorted(OPERACJE_ODCZYTU):
            self.wykonawca.reset_mock()
            with self.subTest(operacja=operacja):
                self.poczta.wykonaj(operacja, {"konto": "j"})
                self.wykonawca.json.assert_not_called()
                self.wykonawca.odczyt.assert_called_once_with("danaco-server", "poczta", [operacja, "-"], {"konto": "j"}, None, 60,
                                                              zrodlo=f"poczta-{operacja}", limit_jednostki_s=None)
        for operacja in ("konto-utworz", "konto-usun", "alias-dodaj", "domena-usun"):
            self.wykonawca.reset_mock()
            with self.subTest(operacja=operacja):
                self.poczta.wykonaj(operacja, {"id": "j"})
                self.wykonawca.odczyt.assert_not_called()
                self.wykonawca.json.assert_called_once_with("danaco-server", "poczta", [operacja, "-"], {"id": "j"}, None, 60,
                                                            zrodlo=f"poczta-{operacja}", limit_jednostki_s=None)

    def test_zalacznik_otwiera_strumien_operacji_zalacznik(self) -> None:
        token = self.poczta.token_zalacznika("10.77.0.10", "j", "blob1", "oferta.pdf", "application/pdf")
        self.poczta.otworz_pobranie(self.poczta.odbierz_pobranie(token, "10.77.0.10"))
        self.wykonawca.otworz_strumien.assert_called_once_with(
            "danaco-server", "poczta", ["zalacznik", "-"], {"konto": "j", "blob": "blob1", "nazwa": "oferta.pdf", "typ": "application/pdf"}, zrodlo="poczta-zalacznik")
        self.wykonawca.polecenie.assert_called_once_with("danaco-server", "poczta", ["zalacznik", "-"], limit_jednostki_s=None)

    def test_tokeny_pobran_poczty_i_plikow_sa_osobne(self) -> None:
        u = ustawienia_probne(self.katalog, zarzadzanie_poczta=ZARZADZANIE)
        pliki = PlikiSerwerow(lambda: u, mock.Mock(), wykonawca=self.wykonawca)
        token = self.poczta.token_zalacznika("z", "j", "b", "n", "t")
        with self.assertRaises(BladAkcji) as kontekst:
            pliki.odbierz_pobranie(token, "z")
        self.assertEqual(kontekst.exception.kod, "token-niewazny")


if __name__ == "__main__":
    unittest.main()
