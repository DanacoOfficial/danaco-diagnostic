# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Klient EWS drukarki na mocku serwera EWS: logowanie i błędy, jedna sesja naraz, formularze, zapis, zmiana hasła."""

import socket
import threading
import time
from unittest import mock

from danaco_diagnostic import printer_ews
from danaco_diagnostic.log import Dziennik
from danaco_diagnostic.printer_ews import EwsClient, PrinterAuthError, PrinterBusy, PrinterFormError, PrinterUnavailable

from .mock_printer import ADMIN_PASSWORD, CSRF, PRINTER_HOST, EwsState, form_page, printer_settings_for, start_ews
from .base import LIMIT_AWARYJNY_S, PrzypadekZKatalogiem


class PodstawaEws(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        printer_ews.reset_auth_backoff()
        self.addCleanup(printer_ews.reset_auth_backoff)
        self.wpisy: list[str] = []
        zalozenie = mock.patch("danaco_diagnostic.printer_ews.dziennik", Dziennik(wyslij=lambda _p, tekst: self.wpisy.append(tekst)))
        zalozenie.start()
        self.addCleanup(zalozenie.stop)
        self.ews = start_ews()
        self.addCleanup(self.ews.close)
        self.settings = printer_settings_for(self.katalog, ews_port=self.ews.port)


class TestLogowania(PodstawaEws):
    def test_logowanie_z_csrf_i_ciasteczkiem_oraz_wylogowanie(self) -> None:
        with EwsClient(self.settings) as ews:
            self.assertTrue(ews.signed_in)
            self.assertIn("Stan urządzenia", ews.get_page("/hp/device/DeviceStatus/Index"))
        self.assertEqual((self.ews.state.login_posts, self.ews.state.logouts), (1, 1))
        self.assertEqual(set(self.ews.state.hosts), {PRINTER_HOST})
        self.assertFalse(self.ews.state.signed_in)

    def test_bledne_haslo_daje_blad_logowania_i_przerwe_przed_kolejna_proba(self) -> None:
        self.ews.state.password = "inne-haslo"
        with self.assertRaises(PrinterAuthError) as blad:
            EwsClient(self.settings).__enter__()
        self.assertEqual(blad.exception.code, "printer_auth")
        with self.assertRaises(PrinterAuthError) as drugi:
            EwsClient(self.settings).__enter__()
        self.assertIn("kolejna próba", drugi.exception.message)
        self.assertEqual(self.ews.state.login_posts, 1)
        printer_ews.reset_auth_backoff()
        self.ews.state.password = ADMIN_PASSWORD
        self.assertTrue(printer_ews.login_check(self.settings))
        self.assertEqual(self.ews.state.login_posts, 2)

    def test_haslo_nie_trafia_do_dziennika_wyjatku_ani_repr(self) -> None:
        self.ews.state.password = "inne-haslo"
        klient = EwsClient(self.settings)
        with self.assertRaises(PrinterAuthError) as blad:
            klient.__enter__()
        teksty = " ".join(self.wpisy) + str(blad.exception) + repr(klient) + repr(blad.exception.__context__)
        self.assertNotIn(ADMIN_PASSWORD, teksty)
        self.assertTrue(any("logowanie administratora EWS nieudane" in w for w in self.wpisy))

    def test_brak_pliku_hasla_nie_wysyla_logowania(self) -> None:
        (self.katalog / "admin.password").unlink()
        with self.assertRaises(PrinterAuthError) as blad:
            EwsClient(self.settings).__enter__()
        self.assertIn("Brak hasła", blad.exception.message)
        self.assertEqual(self.ews.state.login_posts, 0)

    def test_brak_polaczenia_i_brak_odpowiedzi_to_niedostepnosc(self) -> None:
        with socket.socket() as wolny:
            wolny.bind(("127.0.0.1", 0))
            port = wolny.getsockname()[1]
        with self.assertRaises(PrinterUnavailable) as blad:
            EwsClient(printer_settings_for(self.katalog, ews_port=port)).__enter__()
        self.assertEqual(blad.exception.code, "printer_unavailable")
        with socket.socket() as milczacy:
            milczacy.bind(("127.0.0.1", 0))
            milczacy.listen(1)
            poczatek = time.monotonic()
            with self.assertRaises(PrinterUnavailable):
                printer_ews.fetch_public_page(printer_settings_for(self.katalog, ews_port=milczacy.getsockname()[1], timeout_s=1.0))
            # Limit klienta to 1 s; bez limitu zapytanie wisiałoby bez końca (zapas na opóźnienia przy obciążeniu).
            self.assertLess(time.monotonic() - poczatek, LIMIT_AWARYJNY_S / 2)

    def test_strona_bez_logowania_wymaga_sesji(self) -> None:
        with self.assertRaises(PrinterAuthError):
            EwsClient(self.settings).get_page("/hp/device/Test/Index")
        self.assertIn("Stan urządzenia", printer_ews.fetch_public_page(self.settings))


class TestJednejSesji(PodstawaEws):
    def test_druga_sesja_czeka_na_pierwsza_a_po_limicie_odmawia(self) -> None:
        kolejnosc: list[str] = []
        pierwsza_trwa = threading.Event()
        koniec = threading.Event()

        def pierwsza() -> None:
            with EwsClient(self.settings):
                kolejnosc.append("pierwsza")
                pierwsza_trwa.set()
                koniec.wait(LIMIT_AWARYJNY_S)
            kolejnosc.append("pierwsza-koniec")

        watek = threading.Thread(target=pierwsza)
        watek.start()
        self.assertTrue(pierwsza_trwa.wait(LIMIT_AWARYJNY_S))
        with self.assertRaises(PrinterBusy) as blad:
            EwsClient(self.settings, lock_timeout_s=0.1).__enter__()
        self.assertEqual(blad.exception.code, "printer_unavailable")
        koniec.set()
        with EwsClient(self.settings, lock_timeout_s=LIMIT_AWARYJNY_S):
            kolejnosc.append("druga")
        watek.join(LIMIT_AWARYJNY_S)
        self.assertEqual(kolejnosc, ["pierwsza", "pierwsza-koniec", "druga"])
        self.assertEqual(self.ews.state.login_posts, 2)

    def test_blad_logowania_zwalnia_blokade(self) -> None:
        self.ews.state.password = "inne"
        with self.assertRaises(PrinterAuthError):
            EwsClient(self.settings).__enter__()
        printer_ews.reset_auth_backoff()
        self.ews.state.password = ADMIN_PASSWORD
        with EwsClient(self.settings, lock_timeout_s=0.5) as ews:
            self.assertTrue(ews.signed_in)


class TestParsowaniaFormularza(PrzypadekZKatalogiem):
    def formularz(self) -> printer_ews.EwsForm:
        stan = EwsState().form
        formularz = printer_ews.select_form(printer_ews.parse_forms(form_page(stan)))
        assert formularz is not None
        return formularz

    def test_akcja_bez_encji_i_pominieta_wyszukiwarka(self) -> None:
        formularz = self.formularz()
        self.assertEqual(formularz.action, "/hp/device/Test/Save")
        self.assertEqual(len(printer_ews.parse_forms(form_page(EwsState().form))), 2)

    def test_zaznaczenie_tylko_po_atrybucie_checked(self) -> None:
        pola = self.formularz().fields
        self.assertEqual(pola["Enabled"], "on")
        self.assertNotIn("Notify", pola, "onClick=CountChecked() nie jest zaznaczeniem")
        self.assertEqual(pola["Legacy"], "on", "CHECKED wielkimi literami (strony Jetdirect)")
        stan = {**EwsState().form, "Enabled": False}
        self.assertNotIn("Enabled", printer_ews.select_form(printer_ews.parse_forms(form_page(stan))).fields)

    def test_radio_select_i_textarea(self) -> None:
        formularz = self.formularz()
        self.assertEqual((formularz.fields["Mode"], formularz.fields["Size"], formularz.fields["Tray"]), ("A", "a3", "tray-2"))
        self.assertEqual(formularz.fields["Signature"], "Linia 1\nLinia 2 <b>")
        self.assertEqual(formularz.selects["Size"], [("a4", "A4", False), ("a3", "A3", True)])
        self.assertEqual(formularz.radios["Mode"], [("A", "Tryb A", True), ("B", "Tryb B", False)])
        self.assertEqual(formularz.labels["Host"], "Serwer SMTP:")
        self.assertEqual(formularz.types["Signature"], "textarea")

    def test_pola_hasel_i_pin_sa_pominiete(self) -> None:
        formularz = self.formularz()
        for nazwa in ("SmtpPassword", "ServicePin", "AccessPin"):
            self.assertNotIn(nazwa, formularz.fields)
        self.assertEqual(sorted(formularz.secret_fields), ["AccessPin", "ServicePin", "SmtpPassword"])
        self.assertNotIn("********", str(formularz.pairs()))

    def test_ukryte_przyciski_i_token_ze_skryptu(self) -> None:
        formularz = self.formularz()
        self.assertEqual(formularz.hidden, {"CSRFToken": CSRF})
        self.assertEqual(formularz.buttons, ["FormButtonSubmit", "FormButtonCancel"])
        strona = "<form action='/x/Save'><input name='A' value='1'></form><script>var CSRFToken = \"zeSkryptu\";</script>"
        self.assertEqual(printer_ews.select_form(printer_ews.parse_forms(strona)).fields, {"A": "1", "CSRFToken": "zeSkryptu"})
        self.assertEqual(printer_ews.csrf_token(strona), "zeSkryptu")

    def test_komunikat_wyniku(self) -> None:
        self.assertEqual(printer_ews.response_message("<p>Operacja została wykonana pomyślnie.</p>"), (True, "Operacja została wykonana pomyślnie"))
        ok, komunikat = printer_ews.response_message("<div class='error'>Pole Nazwa musi być wypełnione.</div>")
        self.assertFalse(ok)
        self.assertIn("musi", komunikat)


class TestZapisuFormularza(PodstawaEws):
    def test_zapis_wysyla_cale_pola_zmiane_i_przycisk_bez_hasel(self) -> None:
        with EwsClient(self.settings) as ews:
            wynik = ews.submit_form("/hp/device/Test/Index", {"Host": "smtp.example.pl", "Enabled": None})
        self.assertTrue(wynik.ok, wynik.message)
        self.assertEqual(wynik.verified, {"Host": "smtp.example.pl", "Enabled": None})
        sciezka, pary = self.ews.state.posts[-1]
        wyslane = dict(pary)
        self.assertEqual(sciezka, "/hp/device/Test/Save")
        self.assertEqual((wyslane["Host"], wyslane["Signature"], wyslane["Mode"], wyslane["FormButtonSubmit"]), ("smtp.example.pl", "Linia 1\nLinia 2 <b>", "A", "Zastosuj"))
        self.assertNotIn("Enabled", wyslane)
        for nazwa in ("SmtpPassword", "ServicePin", "AccessPin", "Notify", "FormButtonCancel"):
            self.assertNotIn(nazwa, wyslane)
        self.assertEqual(wyslane["EncryptionKey"], "")
        self.assertEqual([n for n, _ in pary].count("Host"), 1)
        self.assertEqual(self.ews.state.form["Host"], "smtp.example.pl")

    def test_pola_extra_zastepuja_pole_formularza_bez_porownania_i_dziennika(self) -> None:
        with EwsClient(self.settings) as ews:
            wynik = ews.submit_form("/hp/device/Test/Index", {"Host": "smtp.example.pl"}, button_value="OK",
                                    extra={"EncryptionKey": "KluczKopiiTajny", "SmtpPassword": "HasloSmtpTajne"}, verify=False)
        self.assertTrue(wynik.ok)
        self.assertEqual((wynik.verified, wynik.mismatched), ({}, []))
        _, pary = self.ews.state.posts[-1]
        self.assertEqual([v for n, v in pary if n == "EncryptionKey"], ["KluczKopiiTajny"])
        self.assertEqual([v for n, v in pary if n == "SmtpPassword"], ["HasloSmtpTajne"])
        self.assertEqual(dict(pary)["FormButtonSubmit"], "OK")
        self.assertEqual(len([p for p in self.ews.state.posts if p[0] == "/hp/device/Test/Save"]), 1)
        self.assertNotIn("Tajn", " ".join(self.wpisy))

    def test_niekompletny_formularz_i_konflikt(self) -> None:
        with EwsClient(self.settings) as ews:
            with self.assertRaises(PrinterFormError) as niekompletny:
                ews.submit_form("/hp/device/Test/Index", {"Host": "x"}, remove=["Signature"])
            with self.assertRaises(PrinterFormError) as konflikt:
                ews.submit_form("/hp/device/Conflict/Index", {"UseAutoSend": None})
        self.assertEqual((niekompletny.exception.status, konflikt.exception.status), (400, 409))
        self.assertEqual(niekompletny.exception.code, "printer_form")

    def test_wygasla_sesja_przy_odczycie(self) -> None:
        with EwsClient(self.settings) as ews:
            self.ews.state.signed_in.clear()
            with self.assertRaises(PrinterAuthError):
                ews.read_form("/hp/device/Test/Index")

    def test_zmiana_hasla_wysyla_stare_i_nowe_bez_dziennika_hasel(self) -> None:
        nowe = "NoweHasloLosowe12345"
        with EwsClient(self.settings) as ews:
            with self.assertRaises(PrinterFormError):
                ews.change_admin_password("krotkie")
            ews.change_admin_password(nowe)
        self.assertEqual(self.ews.state.password, nowe)
        _, pary = self.ews.state.posts[-1]
        self.assertEqual({k: v for k, v in pary if k.endswith("Password")}, {"oldPassword": ADMIN_PASSWORD, "newPassword": nowe, "verifyPassword": nowe})
        self.assertNotIn(nowe, " ".join(self.wpisy))
        self.assertNotIn(ADMIN_PASSWORD, " ".join(self.wpisy))

    def test_odrzucona_zmiana_hasla(self) -> None:
        (self.katalog / "admin.password").write_text(ADMIN_PASSWORD, encoding="utf-8")
        with EwsClient(self.settings) as ews:
            self.ews.state.password = "zmienione-w-miedzyczasie"
            with self.assertRaises(PrinterFormError) as blad:
                ews.change_admin_password("NoweHasloLosowe12345")
        self.assertIn("Nieprawidłowe stare hasło", blad.exception.message)
