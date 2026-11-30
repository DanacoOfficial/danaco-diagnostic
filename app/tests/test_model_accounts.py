# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Widok „Konta modelu”: maskowanie tokenów, odczyt bez tokenów ze stanu bramy API, hasło do zapisu tokenu, brak odsłonięcia tokenu i edycji reguł, atrapa pomocnika roota."""

import base64
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from danaco_diagnostic import actions as modul_akcji
from danaco_diagnostic import management_actions, costs, config_accounts, config_accounts_actions, config_accounts_oauth, config_actions, config_scope, config_resources, interface_assembly
from danaco_diagnostic.interface_assembly import zloz_pakiet, zloz_szablon
from danaco_diagnostic.authentication import BladAkcji

from .base import HASLO_PROBNE as HASLO
from .test_actions import PodstawaAkcji

PREFIKS = config_accounts.PREFIKSY[0]
TOKEN = PREFIKS + "Q" * 80 + "wXyZ"
NOWY = PREFIKS + "N" * 70 + "aB12"
SZABLON = Path(__file__).resolve().parents[1] / "template"


class AtrapaPomocnika:
    """`sudo -n danaco-official-accounts …` bez sudo: zapisuje argumenty i wejście, zwraca odpowiedzi jak prawdziwy pomocnik."""

    def __init__(self) -> None:
        self.wywolania: list[tuple[list[str], bytes | None]] = []
        self.kod_set = 0
        self.kopie = [
            {"server": "danaco-server", "id": "magazyn", "path": "/etc/danaco/secrets/api-gateway/accounts/account-2", "write": "ok"},
            {"server": "danaco-nexus", "id": "magazyn", "path": "/etc/danaco/secrets/api-gateway/accounts/account-2", "write": "ok"}]
        self.status_lustra = "ok"

    def raport(self, numer: str) -> dict:
        return {"name": "account-" + numer, "mask": {"prefix": PREFIKS, "last4": "aB12", "length": len(NOWY)}, "verified": {"http": 200, "org": "org-bbbb"},
                "mirror": {"automatic": True, "server": "danaco-nexus", "status": self.status_lustra, "message": ""}, "copies": self.kopie,
                "complete": self.status_lustra == "ok"}

    def __call__(self, argv: list[str], wejscie: bytes | None, limit_s: float) -> tuple[int, bytes, bytes]:
        self.wywolania.append((argv, wejscie))
        assert argv[:3] == [config_accounts.SUDO, "-n", config_accounts.POMOCNIK], argv
        polecenie = argv[3:]
        if polecenie == ["list"]:
            konta = [
                {"name": "account-1", "exists": True, **config_accounts.mask(TOKEN), "sha256_8": "abcd1234", "org": "org-aaaa…1111", "org_group": "A", "org_shared_with": ["account-4"],
                 "token": TOKEN},  # pole spoza listy dozwolonej: panel nie może go przepuścić
                {"name": "account-2", "exists": False},
                {"name": "account-4", "exists": True, **config_accounts.mask(TOKEN), "org": "org-aaaa…1111", "org_group": "A", "org_shared_with": ["account-1"]},
            ]
            return 0, json.dumps({"accounts": konta}).encode(), b""
        if polecenie[:1] == ["set"]:
            if self.kod_set:
                return self.kod_set, b"", b"danaco-official-accounts: API odrzucilo token (HTTP 401)\n"
            return 0, json.dumps(self.raport(polecenie[1])).encode(), b""
        if polecenie[:1] == ["oauth-finish"]:
            if self.kod_set:
                return self.kod_set, b"", b"danaco-official-accounts: wymiana kodu odrzucona (HTTP 400, invalid_grant); kod jest jednorazowy\n"
            return 0, json.dumps(self.raport(polecenie[1])).encode(), b""
        if polecenie == ["check"]:
            return 0, b'{"ok": true}', b""
        return 2, b"", b"zle wywolanie"


class Repozytorium(unittest.TestCase):
    def setUp(self) -> None:
        self._katalog = tempfile.TemporaryDirectory()
        self.addCleanup(self._katalog.cleanup)
        k = Path(self._katalog.name)
        self.korzen = k / "config"
        (self.korzen / config_accounts.KATALOG).mkdir(parents=True)
        self.zapisz(config_accounts.PLIK_KONFIGURACJI, {"max_state_age_s": 900})
        self.zapisz(config_accounts.PLIK_ETYKIET, {"account-2": "@danacogroup.com.pl"})
        self.serwer = k / "serwer"
        stan = costs.sciezka_stanu_kont(self.serwer)
        stan.parent.mkdir(parents=True)
        stan.write_text(json.dumps({"updated_at": 1_900_000_000, "host": "danaco-server", "accounts": {
            "account-1": {"state": "ok", "util_5h": 0.2, "util_7d": 0.5, "reset_5h": 1_900_003_600, "reset_7d": 1_900_100_000, "checked_at": 1_900_000_000},
            "account-2": {"state": "replace", "http": 401, "checked_at": 1_900_000_000}}}), encoding="utf-8")
        self.cache = k / "cache"
        agent = self.cache / "accounts/danaco-official/agenci-w-tle/2026-10-14-aaaa/001"
        agent.mkdir(parents=True)
        (agent / "agent.json").write_text(json.dumps({"stan": "pracuje", "pid_runnera": os.getpid(), "konto_modelu": "account-1"}), encoding="utf-8")
        self.u = SimpleNamespace(danaco_config=SimpleNamespace(korzen=self.korzen), serwer="danaco-server")
        self.pomocnik = AtrapaPomocnika()
        for zalozenie in (mock.patch.object(config_scope, "wersja_plikow", return_value="baza-1"), mock.patch.object(config_accounts, "URUCHOM", self.pomocnik)):
            zalozenie.start()
            self.addCleanup(zalozenie.stop)

    def zapisz(self, sciezka: str, dane) -> None:
        (self.korzen / sciezka).write_text(json.dumps(dane), encoding="utf-8")

    def odczyt(self) -> dict:
        return config_accounts.read_accounts(self.u, korzen_serwera=self.serwer, cache=self.cache)


class Maskowanie(unittest.TestCase):
    def test_maska_to_prefiks_cztery_ostatnie_i_dlugosc(self) -> None:
        maska = config_accounts.mask(TOKEN)
        self.assertEqual(maska, {"prefix": PREFIKS, "last4": "wXyZ", "length": len(TOKEN)})
        self.assertEqual(config_accounts.mask_text(maska), f"{PREFIKS}…wXyZ ({len(TOKEN)} znaków)")
        self.assertNotIn(TOKEN[13:30], config_accounts.mask_text(maska))

    def test_krotki_albo_obcy_tekst_nie_odslania_reszty(self) -> None:
        self.assertEqual(config_accounts.mask("abc")["last4"], "")
        self.assertEqual(config_accounts.mask_text(None), "brak tokenu")

    def test_komunikat_pomocnika_bez_tokenu(self) -> None:
        self.assertEqual(config_accounts._bez_tokenow("zły " + TOKEN + " koniec"), "zły " + config_accounts.RODZINA + "… koniec")


class OdczytKont(Repozytorium):
    def test_odpowiedz_api_nie_zawiera_pelnego_tokenu(self) -> None:
        tekst = json.dumps(self.odczyt(), ensure_ascii=False)
        self.assertNotIn(TOKEN, tekst)
        self.assertNotIn(TOKEN[13:-4], tekst)

    def test_wiersze_kont_laczone_z_czterech_zrodel(self) -> None:
        d = self.odczyt()
        konta = {k["id"]: k for k in d["konta"]}
        # Nazwy kont ze stanu bramy (account-1, account-2) i metadanych pomocnika (account-4): panel nie czyta katalogu magazynu.
        self.assertEqual([k["id"] for k in d["konta"]], ["account-1", "account-2", "account-4"])
        self.assertEqual(konta["account-1"]["maska"], f"{PREFIKS}…wXyZ ({len(TOKEN)} znaków)")
        self.assertEqual(konta["account-1"]["ta_sama_organizacja"], ["account-4"])
        self.assertEqual(konta["account-1"]["grupa_organizacji"], konta["account-4"]["grupa_organizacji"])
        self.assertEqual(konta["account-1"]["agenci"], 1)
        self.assertEqual(konta["account-2"]["etykieta"], "@danacogroup.com.pl")
        self.assertEqual(konta["account-2"]["stan"], "replace")
        self.assertEqual(konta["account-2"]["maska"], "brak tokenu")
        self.assertTrue(d["pomocnik"]["dostepny"])
        self.assertEqual(d["reguly"]["max_state_age_s"], 900)
        self.assertEqual([p["pole"] for p in d["reguly"]["pola"]], ["max_state_age_s"])
        for dawne in ("threshold", "interval_s", "disabled", "reserved", "pinned"):
            self.assertNotIn(dawne, d["reguly"])
        self.assertNotIn("wylaczone", konta["account-1"])
        self.assertNotIn("rezerwa", konta["account-1"])

    def test_panel_nie_czyta_magazynu_tokenow_bramy(self) -> None:
        prawdziwy_scandir, prawdziwy_listdir = os.scandir, os.listdir

        def pilnuj(funkcja):
            def opakowanie(sciezka=".", *a, **k):
                self.assertNotIn("api-gateway/accounts", os.fspath(sciezka), "panel nie czyta katalogu tokenów")
                return funkcja(sciezka, *a, **k)
            return opakowanie

        with mock.patch("os.scandir", pilnuj(prawdziwy_scandir)), mock.patch("os.listdir", pilnuj(prawdziwy_listdir)):
            self.assertEqual(len(self.odczyt()["konta"]), 3)

    def test_pomocnik_niedostepny_to_komunikat_a_nie_blad(self) -> None:
        with mock.patch.object(config_accounts, "URUCHOM", lambda argv, wejscie, limit: (1, b"", b"sudo: a password is required\n")):
            d = self.odczyt()
        self.assertFalse(d["pomocnik"]["dostepny"])
        self.assertIn("password", d["pomocnik"]["powod"])

    def test_pomocnik_wolany_przez_sudo_bez_tokenu_w_argumentach(self) -> None:
        self.odczyt()
        self.assertEqual(self.pomocnik.wywolania[0][0], [config_accounts.SUDO, "-n", config_accounts.POMOCNIK, "list"])


class WalidacjaRegul(Repozytorium):
    def blad(self, **zadanie) -> str:
        with self.assertRaises(BladAkcji) as kontekst:
            config_accounts.validate_rules(zadanie)
        return kontekst.exception.komunikat

    def test_bledne_wartosci_sa_odrzucane(self) -> None:
        self.assertIn("całkowitej", self.blad(max_state_age_s=10.5))
        self.assertIn("Maks. wiek stanu", self.blad(max_state_age_s=5))
        self.assertIn("Etykieta", self.blad(labels={"account-1": "nie etykieta"}))
        self.assertIn("Etykieta", self.blad(labels={"../x": "@danaco.pl"}))
        self.assertIn("token_dir", self.blad(token_dir="/tmp"))

    def test_edycja_regul_jest_odrzucona(self) -> None:
        for pole, wartosc in (("order", ["account-2", "account-1"]), ("threshold", 0.8), ("interval_s", 300), ("disabled", ["account-2"]),
                              ("reserved", ["account-1"]), ("pinned", {"2026-10-14-abcd": "account-3"})):
            with self.subTest(pole=pole):
                with self.assertRaises(BladAkcji) as kontekst:
                    config_accounts.validate_rules({pole: wartosc})
                self.assertEqual(kontekst.exception.kod, "cel-niedozwolony")
                self.assertIn("brami", kontekst.exception.komunikat)
                with self.assertRaises(BladAkcji) as kontekst:
                    config_accounts.build_accounts(None, self.u, {"baza": "baza-1", pole: wartosc})
                self.assertEqual(kontekst.exception.kod, "cel-niedozwolony")

    def test_poprawne_wartosci(self) -> None:
        wynik = config_accounts.validate_rules({"max_state_age_s": 600, "labels": {"account-1": "@danaco.pl", "account-3": "ala@danaco.pl"}})
        self.assertEqual(wynik["max_state_age_s"], 600)
        self.assertEqual(wynik["labels"]["account-3"], "ala@danaco.pl")

    def test_zmiana_buduje_dwa_pliki_z_roznicami(self) -> None:
        zm = config_accounts.build_accounts(None, self.u, {"baza": "baza-1", "max_state_age_s": 600, "labels": {"account-1": "@danaco.pl", "account-2": ""}})
        self.assertEqual(zm.rodzaj, "timeout-accounts")
        self.assertEqual(sorted(zm.pliki), sorted(config_accounts.PLIKI))
        self.assertEqual(config_accounts.PLIKI, (f"{config_accounts.KATALOG}/config.json", f"{config_accounts.KATALOG}/labels.json"))
        self.assertEqual(config_accounts.KATALOG, "danaco-server-config/api-gateway/timeout-accounts")
        self.assertEqual(json.loads(zm.pliki[config_accounts.PLIK_KONFIGURACJI]), {"max_state_age_s": 600})
        self.assertEqual(json.loads(zm.pliki[config_accounts.PLIK_ETYKIET]), {"account-1": "@danaco.pl"})
        etykiety = [r["etykieta"] for r in zm.roznice]
        self.assertIn("Maks. wiek stanu (s)", etykiety)
        self.assertIn("Etykieta account-1", etykiety)

    def test_dokumenty_bez_regul(self) -> None:
        konfig, reguly, etykiety = config_accounts.read_documents(self.u)
        self.assertEqual((konfig, reguly, etykiety), ({"max_state_age_s": 900}, {}, {"account-2": "@danacogroup.com.pl"}))

    def test_nieaktualna_baza_to_odmowa(self) -> None:
        with self.assertRaises(BladAkcji) as kontekst:
            config_accounts.build_accounts(None, self.u, {"baza": "inna", "max_state_age_s": 600})
        self.assertEqual(kontekst.exception.kod, "cel-zmienil-sie")

    def test_rodzaj_w_potoku_zapisu_i_zawsze_z_haslem(self) -> None:
        self.assertIn("timeout-accounts", config_scope.RODZAJE)
        self.assertNotIn("model-accounts", config_scope.RODZAJE)
        self.assertIn("timeout-accounts", config_resources.ETYKIETY_RODZAJOW)
        for plik in config_accounts.PLIKI:
            config_scope.sprawdz_sciezke("timeout-accounts", plik)
        with self.assertRaises(BladAkcji):
            config_scope.sprawdz_sciezke("timeout-accounts", f"{config_accounts.KATALOG}/rules.json")
        with self.assertRaises(BladAkcji):
            config_scope.sprawdz_sciezke("timeout-accounts", "danaco-server-config/api-gateway/timeout-accounts/../bin/x")
        self.assertTrue(config_actions.wymaga_hasla(self.u, config_actions.ZAPISZ_ZASOB, {"zakres": "timeout-accounts/konta-modelu", "propozycja": "x"}))
        with mock.patch.object(config_actions.config_zasoby, "zakres_zatwierdzenia", return_value="timeout-accounts/konta-modelu"):
            self.assertTrue(config_actions.wymaga_hasla(self.u, config_actions.COFNIJ, {"commit": "abcdef1"}))


class AkcjeKontZHaslem(PodstawaAkcji):
    """Prawdziwy pomocnik hasła z limitem prób: odsłonięcie i zapis tokenu wymagają hasła także w zalogowanej sesji."""

    def setUp(self) -> None:
        super().setUp()
        self.pomocnik = AtrapaPomocnika()
        zalozenie = mock.patch.object(config_accounts, "URUCHOM", self.pomocnik)
        zalozenie.start()
        self.addCleanup(zalozenie.stop)

    def wykonaj_zalogowany(self, token: str, haslo: str | None = None) -> dict:
        tresc = {"token": token} if haslo is None else {"token": token, "haslo": haslo}
        return self.akcje.wykonaj(tresc, "10.0.0.1", zalogowany=True)

    def test_odsloniecia_tokenu_nie_ma(self) -> None:
        self.assertFalse(hasattr(config_accounts_actions, "REVEAL"))
        self.assertNotIn("model-account-reveal", config_accounts_actions.AKCJE)
        self.assertNotIn("model-account-reveal", modul_akcji.AKCJE)
        self.assertEqual(self.kod_bledu(self.przygotuj, "model-account-reveal", {"konto": "account-1"}), "akcja-nieznana")
        self.assertEqual(self.pomocnik.wywolania, [])

    def test_opis_zapisu_tokenu_wskazuje_magazyn_bramy(self) -> None:
        for akcja, cel, sekret in (("model-account-token-set", {"konto": "account-2"}, NOWY), ("model-account-oauth-start", {"konto": "account-2"}, None)):
            odpowiedz = self.akcje.przygotuj({"serwer": "danaco-nexus", "akcja": akcja, "cel": cel, **({"sekret": sekret} if sekret else {})}, "10.0.0.1")
            tekst = json.dumps(odpowiedz, ensure_ascii=False)
            self.assertNotIn("model-accounts", tekst)
            self.assertNotIn("danaco-code-cli-proxy", tekst)
            if sekret:
                self.assertIn("/etc/danaco/secrets/api-gateway/accounts/account-2", tekst)
                self.assertIn("root:danaco-api-gateway 0600", tekst)

    def test_zapis_tokenu_po_hasle_idzie_na_stdin_pomocnika(self) -> None:
        odpowiedz = self.akcje.przygotuj({"serwer": "danaco-nexus", "akcja": "model-account-token-set", "cel": {"konto": "account-2"}, "sekret": NOWY}, "10.0.0.1")
        self.assertNotIn(NOWY, json.dumps(odpowiedz, ensure_ascii=False))
        self.assertEqual(self.kod_bledu(self.wykonaj_zalogowany, odpowiedz["token"]), "haslo-wymagane")
        odpowiedz = self.akcje.przygotuj({"serwer": "danaco-nexus", "akcja": "model-account-token-set", "cel": {"konto": "account-2"}, "sekret": NOWY}, "10.0.0.1")
        wynik = self.wykonaj_zalogowany(odpowiedz["token"], HASLO)
        argv, wejscie = self.pomocnik.wywolania[-1]
        self.assertEqual(argv[3:], ["set", "2", "--verify", "--propagate"])
        self.assertEqual(wejscie, (NOWY + "\n").encode())
        self.assertNotIn(NOWY, " ".join(argv))
        self.assertNotIn(NOWY, json.dumps(wynik, ensure_ascii=False))
        self.assertIn("zapisane kopie: 2 z 2", wynik["komunikat"])
        self.assertTrue(wynik["szczegoly"]["kompletnie"])
        self.assertEqual([k["id"] for k in wynik["szczegoly"]["kopie"]], ["magazyn", "magazyn"])
        self.assertEqual([k["server"] for k in wynik["szczegoly"]["kopie"]], ["danaco-server", "danaco-nexus"])
        dziennik = " ".join(w for _, w in self.wpisy) + "".join(p.read_text(encoding="utf-8") for p in (self.katalog / "logi").rglob("*") if p.is_file())
        self.assertNotIn(NOWY, dziennik)

    def test_niekompletne_rozeslanie_jest_widoczne_w_wyniku(self) -> None:
        self.pomocnik.status_lustra = "błąd"
        self.pomocnik.kopie[0]["write"] = "błąd: PermissionError"
        odpowiedz = self.akcje.przygotuj({"serwer": "danaco-nexus", "akcja": "model-account-token-set", "cel": {"konto": "account-2"}, "sekret": NOWY}, "10.0.0.1")
        wynik = self.wykonaj_zalogowany(odpowiedz["token"], HASLO)
        self.assertFalse(wynik["szczegoly"]["kompletnie"])
        self.assertIn("niekompletny", wynik["komunikat"])
        self.assertIn("drugi serwer: błąd", wynik["komunikat"])

    def test_odrzucony_token_nie_powtarza_wartosci(self) -> None:
        self.pomocnik.kod_set = 4
        odpowiedz = self.akcje.przygotuj({"serwer": "danaco-nexus", "akcja": "model-account-token-set", "cel": {"konto": "account-2"}, "sekret": NOWY}, "10.0.0.1")
        with self.assertRaises(BladAkcji) as kontekst:
            self.wykonaj_zalogowany(odpowiedz["token"], HASLO)
        self.assertIn("401", kontekst.exception.komunikat)
        self.assertNotIn(NOWY, kontekst.exception.komunikat)

    def test_zla_postac_tokenu_odrzucona_przy_przygotowaniu_bez_echa(self) -> None:
        zly = "to-nie-jest-token-1234567890-abcdef"
        with self.assertRaises(BladAkcji) as kontekst:
            self.akcje.przygotuj({"serwer": "danaco-nexus", "akcja": "model-account-token-set", "cel": {"konto": "account-2"}, "sekret": zly}, "10.0.0.1")
        self.assertNotIn(zly, kontekst.exception.komunikat)
        self.assertEqual(self.kod_bledu(self.przygotuj, "model-account-token-set", {"konto": "account-1", "x": 1}), "zle-zadanie")
        self.assertEqual(self.kod_bledu(self.przygotuj, "model-account-token-set", {"konto": "../account-1"}), "zle-zadanie")

    def test_akcje_z_haslem_nie_ida_do_drugiego_serwera(self) -> None:
        self.assertIn("model-account-token-set", management_actions.TYLKO_LOKALNIE)
        for akcja in ("model-account-oauth-start", "model-account-oauth-finish"):
            self.assertIn(akcja, management_actions.TYLKO_LOKALNIE)
        self.assertEqual(self.kod_bledu(self.przygotuj, "model-account-oauth-start", {"konto": "account-1"}, "danaco-server"), "cel-niedozwolony")

    def test_pomiar_bez_hasla(self) -> None:
        token = self.przygotuj("model-account-check", {})["token"]
        self.assertTrue(self.wykonaj_zalogowany(token)["ok"])
        self.assertEqual(self.pomocnik.wywolania[-1][0][3:], ["check"])

    def test_akcje_zarejestrowane(self) -> None:
        for akcja in config_accounts_actions.AKCJE:
            self.assertIn(akcja, modul_akcji.AKCJE)
        self.assertEqual(len(modul_akcji.AKCJE), len(set(modul_akcji.AKCJE)))


class LogowanieOAuth(AkcjeKontZHaslem):
    """Nowy token przez logowanie OAuth: PKCE w panelu, kod jako sekret żądania, wymiana i rozesłanie w pomocniku roota."""

    KOD = "KodZeStronyLogowania_0123456789"

    def setUp(self) -> None:
        super().setUp()
        config_accounts_oauth._PRZEBIEGI.clear()
        self.addCleanup(config_accounts_oauth._PRZEBIEGI.clear)

    def start(self, konto: str = "account-2") -> dict:
        odpowiedz = self.przygotuj("model-account-oauth-start", {"konto": konto})
        self.assertFalse(odpowiedz["wymaga_hasla"])
        return self.akcje.wykonaj({"token": odpowiedz["token"]}, "10.0.0.1", zalogowany=True)

    def zadanie_konca(self, przebieg: str, kod: str, konto: str = "account-2") -> dict:
        return {"serwer": "danaco-nexus", "akcja": "model-account-oauth-finish", "cel": {"konto": konto, "przebieg": przebieg}, "sekret": kod}

    def koniec(self, przebieg: str, kod: str, haslo: str | None = HASLO, konto: str = "account-2") -> dict:
        odpowiedz = self.akcje.przygotuj(self.zadanie_konca(przebieg, kod, konto), "10.0.0.1")
        self.assertTrue(odpowiedz["wymaga_hasla"])
        self.assertNotIn(kod, json.dumps(odpowiedz, ensure_ascii=False))
        return self.wykonaj_zalogowany(odpowiedz["token"], haslo)

    def test_start_daje_adres_pkce_zgodny_z_przebiegiem_w_pamieci(self) -> None:
        wynik = self.start()
        adres = urlsplit(wynik["adres"])
        zapytanie = {k: v[0] for k, v in parse_qs(adres.query).items()}
        self.assertEqual((adres.scheme, adres.netloc, adres.path), ("https", "claude.com", "/cai/oauth/authorize"))
        self.assertEqual(zapytanie["client_id"], "9d1c250a-e61b-44d9-88ed-5944d1962f5e")
        self.assertEqual((zapytanie["response_type"], zapytanie["scope"], zapytanie["code_challenge_method"], zapytanie["code"]), ("code", "user:inference", "S256", "true"))
        self.assertEqual(zapytanie["redirect_uri"], "https://platform.claude.com/oauth/code/callback")
        przebieg = config_accounts_oauth._PRZEBIEGI[wynik["przebieg"]]
        self.assertEqual(zapytanie["state"], przebieg.stan)
        self.assertEqual(zapytanie["code_challenge"], base64.urlsafe_b64encode(hashlib.sha256(przebieg.weryfikator.encode()).digest()).rstrip(b"=").decode())
        self.assertTrue(43 <= len(przebieg.weryfikator) <= 128)
        self.assertNotIn(przebieg.weryfikator, json.dumps(wynik))
        self.assertEqual(self.pomocnik.wywolania, [])

    def test_dokonczenie_wymaga_hasla_i_wola_pomocnika_z_kodem_na_stdin(self) -> None:
        przebieg = self.start()["przebieg"]
        odpowiedz = self.akcje.przygotuj(self.zadanie_konca(przebieg, self.KOD), "10.0.0.1")
        self.assertEqual(self.kod_bledu(self.wykonaj_zalogowany, odpowiedz["token"]), "haslo-wymagane")
        self.assertEqual(self.pomocnik.wywolania, [])
        wynik = self.koniec(przebieg, self.KOD + "#" + config_accounts_oauth._PRZEBIEGI[przebieg].stan)
        argv, wejscie = self.pomocnik.wywolania[-1]
        self.assertEqual(argv[3:], ["oauth-finish", "2"])
        dane = json.loads(wejscie)
        self.assertEqual(set(dane), {"code", "state", "verifier"})
        self.assertTrue(dane["code"].startswith(self.KOD))
        self.assertNotIn(dane["verifier"], " ".join(argv))
        self.assertNotIn(self.KOD, " ".join(argv))
        self.assertTrue(wynik["szczegoly"]["kompletnie"])
        self.assertIn("zapisane kopie: 2 z 2", wynik["komunikat"])
        self.assertEqual(config_accounts_oauth._PRZEBIEGI, {})

    def test_wyniki_i_dziennik_bez_kodu_weryfikatora_i_tokenu(self) -> None:
        wynik_startu = self.start()
        weryfikator = config_accounts_oauth._PRZEBIEGI[wynik_startu["przebieg"]].weryfikator
        wynik = self.koniec(wynik_startu["przebieg"], self.KOD)
        tekst = json.dumps(wynik, ensure_ascii=False)
        dziennik = " ".join(w for _, w in self.wpisy) + "".join(p.read_text(encoding="utf-8") for p in (self.katalog / "logi").rglob("*") if p.is_file())
        for tajne in (self.KOD, weryfikator, NOWY, HASLO):
            self.assertNotIn(tajne, tekst)
            self.assertNotIn(tajne, dziennik)
        self.assertIn("model-account-oauth-finish", dziennik)

    def test_przebieg_jest_jednorazowy(self) -> None:
        przebieg = self.start()["przebieg"]
        self.koniec(przebieg, self.KOD)
        self.assertEqual(self.kod_bledu(self.akcje.przygotuj, self.zadanie_konca(przebieg, self.KOD), "10.0.0.1"), "przebieg-wygasl")

    def test_odrzucona_wymiana_zuzywa_przebieg_i_nie_powtarza_kodu(self) -> None:
        przebieg = self.start()["przebieg"]
        self.pomocnik.kod_set = 4
        with self.assertRaises(BladAkcji) as kontekst:
            self.koniec(przebieg, self.KOD)
        self.assertIn("invalid_grant", kontekst.exception.komunikat)
        self.assertNotIn(self.KOD, kontekst.exception.komunikat)
        self.assertEqual(config_accounts_oauth._PRZEBIEGI, {})

    def test_przebieg_innego_konta_i_zle_cele(self) -> None:
        przebieg = self.start("account-1")["przebieg"]
        self.assertEqual(self.kod_bledu(self.akcje.przygotuj, self.zadanie_konca(przebieg, self.KOD, "account-2"), "10.0.0.1"), "zle-zadanie")
        for cel in ({"konto": "account-1"}, {"konto": "account-1", "przebieg": "../x"}, {"konto": "account-1", "przebieg": 5}, {"konto": "account-1", "przebieg": przebieg, "x": 1}):
            zadanie = self.zadanie_konca(przebieg, self.KOD, "account-1")
            zadanie["cel"] = cel
            self.assertEqual(self.kod_bledu(self.akcje.przygotuj, zadanie, "10.0.0.1"), "zle-zadanie")

    def test_przebieg_wygasa(self) -> None:
        przebieg = self.start()["przebieg"]
        pozniej = config_accounts_oauth.TERAZ() + config_accounts_oauth.CZAS_PRZEBIEGU_S + 5
        with mock.patch.object(config_accounts_oauth, "TERAZ", lambda: pozniej):
            self.assertEqual(self.kod_bledu(self.akcje.przygotuj, self.zadanie_konca(przebieg, self.KOD), "10.0.0.1"), "przebieg-wygasl")

    def test_nowy_start_tego_samego_konta_zastepuje_poprzedni_a_liczba_jest_ograniczona(self) -> None:
        pierwszy = self.start("account-1")["przebieg"]
        drugi = self.start("account-1")["przebieg"]
        self.assertNotIn(pierwszy, config_accounts_oauth._PRZEBIEGI)
        self.assertIn(drugi, config_accounts_oauth._PRZEBIEGI)
        for i in range(config_accounts_oauth.MAKS_PRZEBIEGOW - 1):
            nazwa = f"zapas-{i:08d}"
            config_accounts_oauth._PRZEBIEGI[nazwa] = config_accounts_oauth.Przebieg(nazwa, f"inne-{i}", "v", "s", config_accounts_oauth.TERAZ())
        with self.assertRaises(BladAkcji):
            config_accounts_oauth.rozpocznij_przebieg("account-3")

    def test_postac_kodu(self) -> None:
        stan = "S" * 43
        self.assertEqual(config_accounts_oauth.waliduj_kod("  " + self.KOD + "#" + stan + "\n"), self.KOD + "#" + stan)
        self.assertEqual(config_accounts_oauth.waliduj_kod("https://platform.claude.com/oauth/code/callback?code=" + self.KOD + "&state=" + stan), self.KOD + "#" + stan)
        for zly in (None, 5, "", "krotki", "kod z spacja 1234567890", self.KOD + "#", self.KOD + "#za-krotki", "a" * 600, "kod;rm -rf 1234567890"):
            with self.assertRaises(BladAkcji) as kontekst:
                config_accounts_oauth.waliduj_kod(zly)
            if isinstance(zly, str) and len(zly) > 5:
                self.assertNotIn(zly, kontekst.exception.komunikat)

    def test_pomocnik_niedostepny_to_czytelny_blad(self) -> None:
        przebieg = self.start()["przebieg"]
        with mock.patch.object(config_accounts, "URUCHOM", lambda argv, wejscie, limit: (1, b"", b"sudo: a password is required\n")):
            with self.assertRaises(BladAkcji) as kontekst:
                self.koniec(przebieg, self.KOD)
        self.assertIn("sudo", kontekst.exception.komunikat)


class Interfejs(unittest.TestCase):
    def test_widok_w_pakiecie_na_zadanie_a_nie_w_stronie_glownej(self) -> None:
        self.assertIn("components/config-accounts/config-accounts.js", interface_assembly.PAKIETY_NA_ZADANIE["narzedzia"])
        pakiet = zloz_pakiet(SZABLON / "index.html", "narzedzia")
        self.assertIn("pobierzKontaModelu", pakiet)
        for usuniete in ("kontekstOdsloniecia", "model-account-reveal", "blokOdsloniecia", "formularzRegul", "Pokaż token"):
            self.assertNotIn(usuniete, pakiet)
        for funkcja in ("kontekstStartuOauth", "kontekstKoncaOauth", "blokRaportuZapisu", "polaEtykiety"):
            self.assertIn(funkcja, pakiet)
        self.assertNotIn("kontekstStartuOauth", zloz_szablon(SZABLON / "index.html"))

    def test_akcje_oauth_opisane_w_historii_napraw(self) -> None:
        js = (SZABLON / "components/repair-history/repair-history.js").read_text(encoding="utf-8")
        for akcja in config_accounts_actions.AKCJE:
            self.assertIn(f'"{akcja}"', js)

    def test_strona_nie_przechowuje_kodu_ani_tokenu_w_pamieci_trwalej(self) -> None:
        js = (SZABLON / "components/config-accounts/config-accounts.js").read_text(encoding="utf-8")
        self.assertIn("sekret: kod", js)
        self.assertNotIn("localStorage", js)
        self.assertNotIn("sessionStorage", js)

    def test_arkusz_tylko_z_przedrostkiem_i_bez_important(self) -> None:
        css = (SZABLON / "components/config-accounts/config-accounts.css").read_text(encoding="utf-8")
        self.assertNotIn("!important", css)
        import re
        for klasa in re.findall(r"\.([a-z][a-z0-9-]*)", css):
            self.assertTrue(klasa.startswith("config-accounts-"), klasa)
        self.assertNotRegex(css, r"#[0-9a-fA-F]{3,6}\b")


if __name__ == "__main__":
    unittest.main()
