"""Edytor plików po stronie usługi: podgląd zapisu z tokenem, hasło przy plikach chronionych, wpis w historii bez treści i haseł, trasy API."""

import hashlib
from typing import Any
from unittest import mock

from danaco_diagnostic import file_editor_service as fs
from danaco_diagnostic import ustawienia as u
from danaco_diagnostic.dziennik import Dziennik
from danaco_diagnostic.file_editor_service import UslugaEdytora
from danaco_diagnostic.uwierzytelnianie import BladAkcji

from .podstawa import ustawienia_probne
from .test_serwer import PodstawaSerwera
from .podstawa import PrzypadekZKatalogiem

ZRODLO = "10.0.0.5"
TRESC = "a = 2\n"
SUMA = hashlib.sha256(TRESC.encode()).hexdigest()
WERSJA = "1-2-3-4"


def odpowiedz_przygotowania(**reszta: Any) -> dict[str, Any]:
    wynik = {
        "sciezka": "/srv/a.conf", "istnieje": True, "zmieniono_ns": WERSJA, "konflikt": False, "suma_przed": "b" * 64, "suma_po": SUMA,
        "rozmiar_przed": 6, "rozmiar_po": 6, "roznice": {"tekst": "@@ -1 +1 @@\n-a = 1\n+a = 2", "dodane": 1, "usuniete": 1, "przyciete": False,
                                                          "separator_przed": "lf", "separator_po": "lf", "bez_zmian": False},
        "zapis": {"mozliwy": True, "powod": None, "opis": None}, "ochrona": None, "kopia_mozliwa": True, "krytyczny": None,
    }
    wynik.update(reszta)
    return wynik


class PodstawaUslugi(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.wpisy: list[tuple[int, str]] = []
        dziennik = Dziennik(wyslij=lambda p, t: self.wpisy.append((p, t)))
        zalozenie = mock.patch.object(fs, "dziennik", dziennik)
        zalozenie.start()
        self.addCleanup(zalozenie.stop)
        self.czas = 1000.0
        self.pliki = mock.Mock()
        self.uw = mock.Mock()
        self.ustawienia = ustawienia_probne(self.katalog)
        self.usluga = UslugaEdytora(lambda: self.ustawienia, self.pliki, self.uw, zegar=lambda: self.czas)

    def przygotuj(self, sciezka: str = "/srv/a.conf", tresc: str = TRESC, **odpowiedz: Any) -> dict[str, Any]:
        self.pliki.json.return_value = odpowiedz_przygotowania(sciezka=sciezka, **odpowiedz)
        return self.usluga.przygotuj("danaco-nexus", {"sciezka": sciezka, "tresc": tresc, "zmieniono_ns": WERSJA}, ZRODLO)

    def dziennik_tekst(self) -> str:
        return "\n".join(t for _, t in self.wpisy)


class TestPodgladu(PodstawaUslugi):
    def test_podglad_zwraca_token_roznice_kontrole_i_nie_zmienia_pliku(self) -> None:
        wynik = self.przygotuj("/srv/a.json", tresc='{"a": 2}\n')
        self.assertTrue(wynik["token"])
        self.assertEqual(wynik["wygasa_s"], 600)
        self.assertEqual(wynik["ryzyko"], "niskie")
        self.assertEqual(wynik["kontrola"]["rodzaj"], "json")
        self.assertTrue(wynik["kontrola"]["ok"])
        self.assertFalse(wynik["wymaga_hasla"])
        operacja, parametry = self.pliki.json.call_args.args[1], self.pliki.json.call_args.args[2]
        self.assertEqual(operacja, "edytor-przygotuj")
        self.assertEqual((parametry["sciezka"], parametry["zmieniono_ns"]), ("/srv/a.json", WERSJA))
        self.assertEqual(self.pliki.json.call_args.args[3], b'{"a": 2}\n')
        self.assertEqual(self.wpisy, [])

    def test_blad_skladni_podnosi_ryzyko_i_ostrzega(self) -> None:
        wynik = self.przygotuj("/srv/a.json", tresc='{"a": 2,}\n')
        self.assertEqual(wynik["ryzyko"], "wysokie")
        self.assertFalse(wynik["kontrola"]["ok"])
        self.assertTrue(any("Kontrola składni" in o for o in wynik["ostrzezenia"]))
        self.assertTrue(wynik["token"])

    def test_konflikt_przeszkoda_zapisu_i_brak_zmian_nie_dostaja_tokenu(self) -> None:
        self.assertIsNone(self.przygotuj(konflikt=True)["token"])
        self.assertIsNone(self.przygotuj(zapis={"mozliwy": False, "powod": "prawa", "opis": "Plik ma prawa tylko do odczytu."})["token"])
        brak_zmian = self.przygotuj(roznice={"tekst": "", "dodane": 0, "usuniete": 0, "przyciete": False, "separator_przed": "lf", "separator_po": "lf", "bez_zmian": True})
        self.assertIsNone(brak_zmian["token"])

    def test_plik_chroniony_oznacza_wymaganie_hasla_i_ryzyko(self) -> None:
        wynik = self.przygotuj("/etc/hosts", ochrona="etc")
        self.assertTrue(wynik["wymaga_hasla"])
        self.assertEqual(wynik["ryzyko"], "wysokie")
        self.assertTrue(any("hasła" in o for o in wynik["ostrzezenia"]))

    def test_ostrzezenie_o_braku_kosza_i_zmianie_zakonczen_wierszy(self) -> None:
        wynik = self.przygotuj(kopia_mozliwa=False, roznice={"tekst": "x", "dodane": 1, "usuniete": 0, "przyciete": False,
                                                              "separator_przed": "crlf", "separator_po": "lf", "bez_zmian": False})
        tekst = " ".join(wynik["ostrzezenia"])
        self.assertIn("do kosza", tekst)
        self.assertIn("zakończenia wierszy", tekst)

    def test_zle_dane_wejsciowe(self) -> None:
        for zadanie, kod in (({"sciezka": "bez-ukosnika", "tresc": "x"}, "sciezka-niepoprawna"), ({"sciezka": "/a"}, "dane-niepoprawne"),
                             ({"sciezka": "/a", "tresc": "x", "zmieniono_ns": "12; rm"}, "dane-niepoprawne"), ({"sciezka": "/a", "tresc": "\udc80"}, "dane-niepoprawne"),
                             ({"sciezka": "/a", "tresc": "x" * (fs.MAKS_TEKST_B + 1)}, "za-duzy")):
            with self.subTest(zadanie=zadanie), self.assertRaises(BladAkcji) as kontekst:
                self.usluga.przygotuj("danaco-nexus", zadanie, ZRODLO)
            self.assertEqual(kontekst.exception.kod, kod)
        self.pliki.json.assert_not_called()


class TestZapisu(PodstawaUslugi):
    def zapisz(self, token: str | None, tresc: str = TRESC, serwer: str = "danaco-nexus", zrodlo: str = ZRODLO, sciezka: str = "/srv/a.conf", **reszta: Any) -> dict[str, Any]:
        return self.usluga.zapisz(serwer, {"sciezka": sciezka, "tresc": tresc, "token": token, **reszta}, zrodlo)

    def wynik_zapisu(self, **reszta: Any) -> dict[str, Any]:
        wynik = {"sciezka": "/srv/a.conf", "zmieniono_ns": "5-6-7-8", "rozmiar": 6, "suma": SUMA, "suma_oczekiwana": SUMA, "suma_zgodna": True,
                 "suma_przed": "b" * 64, "kopia": {"w_koszu": True, "nazwa": "a.conf.poprzednia-20261021-123045", "suma": "b" * 64}, "kopia_pominieta": False, "nowy": False}
        wynik.update(reszta)
        return wynik

    def kod(self, **argumenty: Any) -> str:
        with self.assertRaises(BladAkcji) as kontekst:
            self.zapisz(**argumenty)
        return kontekst.exception.kod

    def test_zapis_zlecany_serwerowi_z_wersja_suma_i_wpisem_w_historii_bez_tresci(self) -> None:
        token = self.przygotuj()["token"]
        self.pliki.json.reset_mock()
        self.pliki.json.return_value = self.wynik_zapisu()
        wynik = self.zapisz(token)
        self.assertTrue(wynik["suma_zgodna"])
        operacja, parametry = self.pliki.json.call_args.args[1], self.pliki.json.call_args.args[2]
        self.assertEqual(operacja, "edytor-zapisz")
        self.assertEqual((parametry["sciezka"], parametry["zmieniono_ns"], parametry["suma_po"]), ("/srv/a.conf", WERSJA, SUMA))
        self.assertNotIn("bez_kopii", parametry)
        self.assertEqual(self.pliki.json.call_args.args[3], TRESC.encode())
        tekst = self.dziennik_tekst()
        self.assertIn("akcja=pliki-zapisz", tekst)
        self.assertIn("wynik=ok", tekst)
        self.assertIn("zdarzenie=wykonanie", tekst)
        self.assertIn("a.conf.poprzednia-20261021-123045", tekst)
        self.assertNotIn(TRESC.strip(), tekst.replace("a.conf", ""))
        self.uw.sprawdz_haslo.assert_not_called()

    def test_token_jest_jednorazowy(self) -> None:
        token = self.przygotuj()["token"]
        self.pliki.json.return_value = self.wynik_zapisu()
        self.zapisz(token)
        self.assertEqual(self.kod(token=token), "token-niewazny")

    def test_inna_tresc_inny_plik_inne_zrodlo_serwer_i_wygasniecie_uniewazniaja_token(self) -> None:
        token = self.przygotuj()["token"]
        self.pliki.json.reset_mock()
        self.assertEqual(self.kod(token=token, tresc="inna treść\n"), "token-niewazny")
        self.assertEqual(self.kod(token=token, sciezka="/srv/inny.conf"), "token-niewazny")
        self.assertEqual(self.kod(token=token, zrodlo="10.0.0.6"), "token-niewazny")
        self.assertEqual(self.kod(token=token, serwer="danaco-server"), "token-niewazny")
        self.assertEqual(self.kod(token="zmyslony"), "token-niewazny")
        self.assertEqual(self.kod(token=None), "token-niewazny")
        self.czas += 601
        self.assertEqual(self.kod(token=token), "token-niewazny")
        self.pliki.json.assert_not_called()

    def test_plik_chroniony_wymaga_hasla_a_zle_haslo_nie_zuzywa_podgladu(self) -> None:
        token = self.przygotuj("/etc/hosts", ochrona="etc")["token"]
        self.pliki.json.reset_mock()
        self.assertEqual(self.kod(token=token, sciezka="/etc/hosts"), "haslo-wymagane")
        self.uw.sprawdz_haslo.side_effect = BladAkcji("zle-haslo", "Nieprawidłowe hasło.")
        self.assertEqual(self.kod(token=token, sciezka="/etc/hosts", haslo="zle"), "zle-haslo")
        self.pliki.json.assert_not_called()
        self.assertIn("odmowa:zle-haslo", self.dziennik_tekst())
        self.assertNotIn("zle ", self.dziennik_tekst().replace("zle-haslo", ""))
        self.uw.sprawdz_haslo.side_effect = None
        self.pliki.json.return_value = self.wynik_zapisu(sciezka="/etc/hosts")
        wynik = self.zapisz(token, sciezka="/etc/hosts", haslo="dobre-haslo-1234")
        self.assertTrue(wynik["suma_zgodna"])
        self.uw.sprawdz_haslo.assert_called_with("dobre-haslo-1234", ZRODLO)
        tekst = self.dziennik_tekst()
        self.assertNotIn("dobre-haslo-1234", tekst)
        self.assertIn("chroniony", tekst)

    def test_haslo_nie_jest_przekazywane_serwerowi_docelowemu(self) -> None:
        token = self.przygotuj("/etc/hosts", ochrona="etc")["token"]
        self.pliki.json.reset_mock()
        self.pliki.json.return_value = self.wynik_zapisu(sciezka="/etc/hosts")
        self.zapisz(token, sciezka="/etc/hosts", haslo="tajne-haslo-12345")
        self.assertNotIn("tajne-haslo-12345", repr(self.pliki.json.call_args))

    def test_bez_kopii_tylko_gdy_kosz_nie_przyjmie_pliku(self) -> None:
        token = self.przygotuj()["token"]
        self.pliki.json.return_value = self.wynik_zapisu()
        self.zapisz(token, bez_kopii=True)
        self.assertNotIn("bez_kopii", self.pliki.json.call_args.args[2])
        token = self.przygotuj(kopia_mozliwa=False)["token"]
        self.pliki.json.return_value = self.wynik_zapisu(kopia=None, kopia_pominieta=True)
        self.zapisz(token, bez_kopii=True)
        self.assertIs(self.pliki.json.call_args.args[2]["bez_kopii"], True)
        self.assertIn("pominieta", self.dziennik_tekst())

    def test_niezgodna_suma_po_zapisie_jest_zgloszona_i_zapisana(self) -> None:
        token = self.przygotuj()["token"]
        self.pliki.json.return_value = self.wynik_zapisu(suma_zgodna=True, suma="c" * 64)
        wynik = self.zapisz(token)
        self.assertFalse(wynik["suma_zgodna"])
        self.assertIn("suma-niezgodna", self.dziennik_tekst())

    def test_odmowa_serwera_trafia_do_historii_jako_blad(self) -> None:
        token = self.przygotuj()["token"]
        self.pliki.json.side_effect = BladAkcji("plik-zmieniony", "Plik zmienił się po otwarciu.")
        self.assertEqual(self.kod(token=token), "plik-zmieniony")
        self.assertIn("blad:plik-zmieniony", self.dziennik_tekst())
        self.assertEqual(self.kod(token=token), "token-niewazny")


class TestStanuIFormatowania(PodstawaUslugi):
    def test_stan_pokazuje_zmiane_pliku_i_odstep_sprawdzania(self) -> None:
        self.pliki.json.return_value = {"sciezka": "/srv/a.conf", "istnieje": True, "zmieniono_ns": "9-9-9-9", "zapis": {"mozliwy": True}, "ochrona": None}
        wynik = self.usluga.stan("danaco-nexus", {"sciezka": "/srv/a.conf", "zmieniono_ns": WERSJA})
        self.assertTrue(wynik["zmienione"])
        self.assertEqual(wynik["sprawdzanie_s"], 15)
        self.assertFalse(wynik["wymaga_hasla"])
        self.assertFalse(self.usluga.stan("danaco-nexus", {"sciezka": "/srv/a.conf", "zmieniono_ns": "9-9-9-9"})["zmienione"])
        self.assertIsNone(self.usluga.stan("danaco-nexus", {"sciezka": "/srv/a.conf"})["zmienione"])
        self.assertEqual(self.pliki.json.call_args.args[1], "edytor-stan")
        self.assertEqual(self.pliki.json.call_args.args[2]["chronione"], list(u.EDYTOR_CHRONIONE_DOMYSLNE))

    def test_stan_pliku_chronionego_wymaga_hasla(self) -> None:
        self.pliki.json.return_value = {"sciezka": "/etc/hosts", "istnieje": True, "zmieniono_ns": WERSJA, "zapis": {"mozliwy": True}, "ochrona": "etc"}
        self.assertTrue(self.usluga.stan("danaco-nexus", {"sciezka": "/etc/hosts"})["wymaga_hasla"])

    def test_wlasne_wzorce_z_ustawien_trafiaja_do_serwera(self) -> None:
        self.ustawienia = ustawienia_probne(self.katalog, edytor_plikow={"chronione": ["/srv/*"], "sprawdzanie_zmian_s": 30})
        self.pliki.json.return_value = {"zmieniono_ns": WERSJA, "zapis": {}, "ochrona": None}
        wynik = self.usluga.stan("danaco-nexus", {"sciezka": "/srv/a"})
        self.assertEqual(self.pliki.json.call_args.args[2]["chronione"], ["/srv/*"])
        self.assertEqual(wynik["sprawdzanie_s"], 30)

    def test_formatowanie_json(self) -> None:
        wynik = self.usluga.formatuj({"sciezka": "/srv/a.json", "tresc": '{"a":1}'})
        self.assertEqual((wynik["rodzaj"], wynik["tresc"], wynik["zmieniono"]), ("json", '{\n  "a": 1\n}\n', True))
        with self.assertRaises(BladAkcji):
            self.usluga.formatuj({"sciezka": "/srv/a.json"})
        self.pliki.json.assert_not_called()


class TestUstawien(PrzypadekZKatalogiem):
    def test_wartosci_domyslne_i_walidacja(self) -> None:
        domyslne = u.EdytorPlikow()
        self.assertEqual(domyslne.chronione, u.EDYTOR_CHRONIONE_DOMYSLNE)
        self.assertEqual(u._edytor_plikow(None), domyslne)
        self.assertEqual(u._edytor_plikow({"sprawdzanie_zmian_s": 30}).sprawdzanie_zmian_s, 30)
        for zle in ({"nieznane": 1}, {"chronione": "nie-lista"}, {"sprawdzanie_zmian_s": 1}, {"wazny_podglad_s": 5}, [], {"chronione": [""]}):
            with self.subTest(zle=zle), self.assertRaises(u.BladUstawien):
                u._edytor_plikow(zle)

    def test_domyslne_wzorce_zgadzaja_sie_z_modulem_edytora(self) -> None:
        from danaco_diagnostic import file_editor
        self.assertEqual(file_editor.CHRONIONE_DOMYSLNE, u.EDYTOR_CHRONIONE_DOMYSLNE)

    def test_ustawienia_z_pliku_przyjmuja_nowe_sekcje(self) -> None:
        dane = {"serwer": "danaco-nexus", "wyjscie": str(self.katalog), "edytor_plikow": {"chronione": ["/srv/*"]},
                "pliki_wspolne": {"katalogi": [{"id": "wspolne", "nazwa": "Wspólne", "serwer": "danaco-server", "sciezka": "/srv/wspolne/"}], "limit_wysylania_mb": 50}}
        ustawienia = u.z_slownika(dane)
        self.assertEqual(ustawienia.edytor_plikow.chronione, ("/srv/*",))
        self.assertEqual(ustawienia.pliki_wspolne.katalogi[0].sciezka, "/srv/wspolne")
        self.assertEqual(ustawienia.pliki_wspolne.limit_wysylania_mb, 50)
        domyslne = u.z_slownika({"serwer": "danaco-nexus", "wyjscie": str(self.katalog)})
        self.assertEqual(domyslne.pliki_wspolne.katalogi[0].sciezka, "/danaco-server/danaco-cloud")
        self.assertEqual(domyslne.edytor_plikow, u.EdytorPlikow())


class TestTrasAPI(PodstawaSerwera):
    def setUp(self) -> None:
        super().setUp()
        zalozenie = mock.patch.object(fs, "dziennik", Dziennik(wyslij=lambda p, t: self.wpisy.append((p, t))))
        zalozenie.start()
        self.addCleanup(zalozenie.stop)
        self.usluga.pliki = mock.Mock()
        self.usluga.edytor_plikow = UslugaEdytora(lambda: self.usluga.ustawienia, self.usluga.pliki, self.uw)
        self.naglowki = {"Origin": "null", "Authorization": "Bearer " + self.zaloguj()}

    def test_wszystkie_trasy_wymagaja_sesji(self) -> None:
        for trasa in ("state", "prepare", "save", "format"):
            for naglowki in ({}, {"Origin": "null"}):
                with self.subTest(trasa=trasa, naglowki=naglowki):
                    status, _, dane = self.json("POST", "/api/file-editor/" + trasa, {"serwer": "danaco-nexus", "sciezka": "/srv/a", "tresc": "x"}, naglowki)
                    self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
        self.usluga.pliki.json.assert_not_called()

    def test_podglad_i_zapis_przez_api(self) -> None:
        self.usluga.pliki.json.return_value = odpowiedz_przygotowania()
        status, _, podglad = self.json("POST", "/api/file-editor/prepare", {"serwer": "danaco-nexus", "sciezka": "/srv/a.conf", "tresc": TRESC, "zmieniono_ns": WERSJA}, self.naglowki)
        self.assertEqual(status, 200)
        self.assertTrue(podglad["token"])
        self.usluga.pliki.json.return_value = {"sciezka": "/srv/a.conf", "zmieniono_ns": "5-6-7-8", "rozmiar": 6, "suma": SUMA, "suma_oczekiwana": SUMA,
                                              "suma_zgodna": True, "suma_przed": "b" * 64, "kopia": {"w_koszu": True, "nazwa": "x", "suma": "b" * 64}, "nowy": False}
        status, _, zapis = self.json("POST", "/api/file-editor/save",
                                     {"serwer": "danaco-nexus", "sciezka": "/srv/a.conf", "tresc": TRESC, "token": podglad["token"]}, self.naglowki)
        self.assertEqual((status, zapis["suma_zgodna"]), (200, True))
        self.assertEqual(self.usluga.zmiany_kosza, [("danaco-nexus", False)])
        self.assertTrue(any("akcja=pliki-zapisz" in t and "wynik=ok" in t for _, t in self.wpisy))
        status, _, dane = self.json("POST", "/api/file-editor/save",
                                    {"serwer": "danaco-nexus", "sciezka": "/srv/a.conf", "tresc": TRESC, "token": podglad["token"]}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (403, "token-niewazny"))

    def test_stan_i_formatowanie_przez_api(self) -> None:
        self.usluga.pliki.json.return_value = {"sciezka": "/srv/a", "istnieje": True, "zmieniono_ns": WERSJA, "zapis": {"mozliwy": True}, "ochrona": None}
        status, _, dane = self.json("POST", "/api/file-editor/state", {"serwer": "danaco-nexus", "sciezka": "/srv/a", "zmieniono_ns": WERSJA}, self.naglowki)
        self.assertEqual((status, dane["zmienione"]), (200, False))
        status, _, dane = self.json("POST", "/api/file-editor/format", {"serwer": "danaco-nexus", "sciezka": "/srv/a.json", "tresc": '{"a":1}'}, self.naglowki)
        self.assertEqual((status, dane["tresc"]), (200, '{\n  "a": 1\n}\n'))
        status, _, dane = self.json("POST", "/api/file-editor/state", {"sciezka": "/srv/a"}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (404, "serwer-nieznany"))
        status, _, dane = self.json("POST", "/api/file-editor/state", {"serwer": "danaco-nexus", "sciezka": "/srv/a"}, {"Origin": "https://obca.example"})
        self.assertEqual(status, 403)

    def test_zwykly_zapis_nie_obejmuje_plikow_chronionych(self) -> None:
        self.usluga.pliki.json.return_value = {"sciezka": "/etc/hosts", "zmieniono_ns": WERSJA, "rozmiar": 1}
        self.json("POST", "/api/pliki/zapisz", {"serwer": "danaco-nexus", "sciezka": "/srv/a.conf", "tresc": "x\n", "zmieniono_ns": WERSJA}, self.naglowki)
        parametry = self.usluga.pliki.json.call_args.args[2]
        self.assertEqual(parametry["chronione"], list(u.EDYTOR_CHRONIONE_DOMYSLNE))
        self.assertEqual(self.usluga.pliki.json.call_args.args[1], "zapisz")
