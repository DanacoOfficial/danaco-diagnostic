"""Widok „Konta modelu”: maskowanie tokenów, odczyt bez tokenów, hasło do odsłonięcia i zapisu, walidacja reguł, atrapa pomocnika roota."""

import base64
import hashlib
import json
import os
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from danaco_diagnostic import akcje as modul_akcji
from danaco_diagnostic import akcje_zarzadzania, config_accounts, config_accounts_akcje, config_accounts_oauth, config_akcje, config_zakres, config_zasoby, skladanie_interfejsu
from danaco_diagnostic.kontekst import Kontekst
from danaco_diagnostic.skladanie_interfejsu import zloz_pakiet, zloz_szablon
from danaco_diagnostic.uwierzytelnianie import BladAkcji

from .podstawa import HASLO_PROBNE as HASLO
from .test_akcje import PodstawaAkcji

PREFIKS = config_accounts.PREFIKSY[0]
TOKEN = PREFIKS + "Q" * 80 + "wXyZ"
NOWY = PREFIKS + "N" * 70 + "aB12"
SZABLON = Path(__file__).resolve().parents[1] / "szablon"


class AtrapaPomocnika:
    """`sudo -n danaco-official-accounts …` bez sudo: zapisuje argumenty i wejście, zwraca odpowiedzi jak prawdziwy pomocnik."""

    def __init__(self) -> None:
        self.wywolania: list[tuple[list[str], bytes | None]] = []
        self.kod_set = 0
        self.kopie = [
            {"server": "danaco-server", "id": "zrodlo", "path": "/etc/danaco/secrets/api/model-accounts/account-2", "write": "ok", "restart": "nie dotyczy"},
            {"server": "danaco-server", "id": "lex-assistant-env", "path": "/etc/danaco/secrets/danaco-lex/assistant.env", "write": "ok", "restart": "danaco-lex-assistant.service: ok"},
            {"server": "danaco-nexus", "id": "zrodlo", "path": "/etc/danaco/secrets/api/model-accounts/account-2", "write": "ok", "restart": "nie dotyczy"}]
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
                {"name": "account-1", "exists": True, **config_accounts.zamaskuj(TOKEN), "sha256_8": "abcd1234", "org": "org-aaaa…1111", "org_group": "A", "org_shared_with": ["account-4"],
                 "token": TOKEN},  # pole spoza listy dozwolonej: panel nie może go przepuścić
                {"name": "account-2", "exists": False},
                {"name": "account-4", "exists": True, **config_accounts.zamaskuj(TOKEN), "org": "org-aaaa…1111", "org_group": "A", "org_shared_with": ["account-1"]},
            ]
            return 0, json.dumps({"accounts": konta}).encode(), b""
        if polecenie[:1] == ["reveal"]:
            return 0, (TOKEN + "\n").encode(), b""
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
        self.zapisz(config_accounts.PLIK_KONFIGURACJI, {"order": ["account-1", "account-2", "account-3", "account-4", "account-5"], "threshold": 0.9, "interval_s": 300,
                                                        "max_state_age_s": 900, "token_dir": "/etc/danaco/secrets/api/model-accounts"})
        self.zapisz(config_accounts.PLIK_REGUL, {"version": 1, "disabled": [], "reserved": [], "pinned": {}})
        self.zapisz(config_accounts.PLIK_ETYKIET, {"account-2": "@danacogroup.com.pl"})
        self.serwer = k / "serwer"
        stan = self.serwer / "danaco-cache/system/model-accounts"
        stan.mkdir(parents=True)
        (stan / "state.json").write_text(json.dumps({"updated_at": 1_900_000_000, "host": "danaco-server", "accounts": {
            "account-1": {"state": "ok", "util_5h": 0.2, "util_7d": 0.5, "reset_5h": 1_900_003_600, "reset_7d": 1_900_100_000, "checked_at": 1_900_000_000},
            "account-2": {"state": "replace", "http": 401, "checked_at": 1_900_000_000}}}), encoding="utf-8")
        self.cache = k / "cache"
        agent = self.cache / "accounts/danaco-official/agenci-w-tle/2026-10-14-aaaa/001"
        agent.mkdir(parents=True)
        (agent / "agent.json").write_text(json.dumps({"stan": "pracuje", "pid_runnera": os.getpid(), "konto_modelu": "account-1"}), encoding="utf-8")
        self.u = SimpleNamespace(danaco_config=SimpleNamespace(korzen=self.korzen), serwer="danaco-server")
        self.pomocnik = AtrapaPomocnika()
        for zalozenie in (mock.patch.object(config_zakres, "wersja_plikow", return_value="baza-1"), mock.patch.object(config_accounts, "uruchom_pomocnika", self.pomocnik)):
            zalozenie.start()
            self.addCleanup(zalozenie.stop)

    def zapisz(self, sciezka: str, dane) -> None:
        (self.korzen / sciezka).write_text(json.dumps(dane), encoding="utf-8")

    def odczyt(self) -> dict:
        return config_accounts.wczytaj_konta(self.u, korzen_serwera=self.serwer, cache=self.cache)


class Maskowanie(unittest.TestCase):
    def test_maska_to_prefiks_cztery_ostatnie_i_dlugosc(self) -> None:
        maska = config_accounts.zamaskuj(TOKEN)
        self.assertEqual(maska, {"prefix": PREFIKS, "last4": "wXyZ", "length": len(TOKEN)})
        self.assertEqual(config_accounts.zamaskuj_tekst(maska), f"{PREFIKS}…wXyZ ({len(TOKEN)} znaków)")
        self.assertNotIn(TOKEN[13:30], config_accounts.zamaskuj_tekst(maska))

    def test_krotki_albo_obcy_tekst_nie_odslania_reszty(self) -> None:
        self.assertEqual(config_accounts.zamaskuj("abc")["last4"], "")
        self.assertEqual(config_accounts.zamaskuj_tekst(None), "brak klucza")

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
        self.assertEqual([k["id"] for k in d["konta"]], ["account-1", "account-2", "account-3", "account-4", "account-5"])
        self.assertEqual(konta["account-1"]["maska"], f"{PREFIKS}…wXyZ ({len(TOKEN)} znaków)")
        self.assertEqual(konta["account-1"]["ta_sama_organizacja"], ["account-4"])
        self.assertEqual(konta["account-1"]["grupa_organizacji"], konta["account-4"]["grupa_organizacji"])
        self.assertEqual(konta["account-1"]["agenci"], 1)
        self.assertEqual(konta["account-2"]["etykieta"], "@danacogroup.com.pl")
        self.assertEqual(konta["account-2"]["stan"], "replace")
        self.assertEqual(konta["account-2"]["maska"], "brak klucza")
        self.assertTrue(d["pomocnik"]["dostepny"])
        self.assertEqual(d["reguly"]["threshold"], 0.9)

    def test_pomocnik_niedostepny_to_komunikat_a_nie_blad(self) -> None:
        with mock.patch.object(config_accounts, "uruchom_pomocnika", lambda argv, wejscie, limit: (1, b"", b"sudo: a password is required\n")):
            d = self.odczyt()
        self.assertFalse(d["pomocnik"]["dostepny"])
        self.assertIn("password", d["pomocnik"]["powod"])

    def test_pomocnik_wolany_przez_sudo_bez_tokenu_w_argumentach(self) -> None:
        self.odczyt()
        self.assertEqual(self.pomocnik.wywolania[0][0], [config_accounts.SUDO, "-n", config_accounts.POMOCNIK, "list"])


class WalidacjaRegul(Repozytorium):
    KOLEJNOSC = ["account-1", "account-2", "account-3"]

    def blad(self, **zadanie) -> str:
        with self.assertRaises(BladAkcji) as kontekst:
            config_accounts.sprawdz_reguly(zadanie, self.KOLEJNOSC)
        return kontekst.exception.komunikat

    def test_bledne_wartosci_sa_odrzucane(self) -> None:
        self.assertIn("wszystkich", self.blad(disabled=self.KOLEJNOSC))
        self.assertIn("listy kont", self.blad(reserved=["account-9"]))
        self.assertIn("Próg", self.blad(threshold=1.5))
        self.assertIn("całkowitej", self.blad(interval_s=10.5))
        self.assertIn("dokładnie raz", self.blad(order=["account-1", "account-1", "account-2"]))
        self.assertIn("Etykieta", self.blad(labels={"account-1": "nie etykieta"}))
        self.assertIn("Przypięcia", self.blad(pinned={"../x": "account-1"}))
        self.assertIn("token_dir", self.blad(token_dir="/tmp"))

    def test_poprawne_wartosci(self) -> None:
        wynik = config_accounts.sprawdz_reguly({"order": ["account-3", "account-1", "account-2"], "threshold": 0.85, "disabled": ["account-2"], "reserved": ["account-1"],
                                                "pinned": {"2026-10-14-abcd": "account-3"}, "labels": {"account-1": "@danaco.pl", "account-3": "ala@danaco.pl"}}, self.KOLEJNOSC)
        self.assertEqual(wynik["order"][0], "account-3")
        self.assertEqual(wynik["threshold"], 0.85)

    def test_zmiana_buduje_trzy_pliki_z_roznicami(self) -> None:
        zm = config_accounts.zbuduj_zmiane_kont(None, self.u, {"baza": "baza-1", "threshold": 0.8, "disabled": ["account-5"], "labels": {"account-1": "@danaco.pl", "account-2": ""}})
        self.assertEqual(zm.rodzaj, "model-accounts")
        self.assertEqual(sorted(zm.pliki), sorted(config_accounts.PLIKI))
        konfig = json.loads(zm.pliki[config_accounts.PLIK_KONFIGURACJI])
        self.assertEqual((konfig["threshold"], konfig["token_dir"]), (0.8, "/etc/danaco/secrets/api/model-accounts"))
        self.assertEqual(json.loads(zm.pliki[config_accounts.PLIK_REGUL])["disabled"], ["account-5"])
        self.assertEqual(json.loads(zm.pliki[config_accounts.PLIK_ETYKIET]), {"account-1": "@danaco.pl"})
        etykiety = [r["etykieta"] for r in zm.roznice]
        self.assertIn("Próg wyłączenia", etykiety)
        self.assertIn("Wyłączone z rotacji", etykiety)

    def test_nieaktualna_baza_to_odmowa(self) -> None:
        with self.assertRaises(BladAkcji) as kontekst:
            config_accounts.zbuduj_zmiane_kont(None, self.u, {"baza": "inna", "threshold": 0.8})
        self.assertEqual(kontekst.exception.kod, "cel-zmienil-sie")

    def test_rodzaj_w_potoku_zapisu_i_zawsze_z_haslem(self) -> None:
        self.assertIn("model-accounts", config_zakres.RODZAJE)
        self.assertIn("model-accounts", config_zasoby.ETYKIETY_RODZAJOW)
        config_zakres.sprawdz_sciezke("model-accounts", config_accounts.PLIK_REGUL)
        with self.assertRaises(BladAkcji):
            config_zakres.sprawdz_sciezke("model-accounts", "danaco-server-config/model-accounts/../bin/x")
        self.assertTrue(config_akcje.wymaga_hasla(self.u, config_akcje.ZAPISZ_ZASOB, {"zakres": "model-accounts/konta-modelu", "propozycja": "x"}))
        with mock.patch.object(config_akcje.config_zasoby, "zakres_zatwierdzenia", return_value="model-accounts/konta-modelu"):
            self.assertTrue(config_akcje.wymaga_hasla(self.u, config_akcje.COFNIJ, {"commit": "abcdef1"}))


class AkcjeKontZHaslem(PodstawaAkcji):
    """Prawdziwy pomocnik hasła z limitem prób: odsłonięcie i zapis tokenu wymagają hasła także w zalogowanej sesji."""

    def setUp(self) -> None:
        super().setUp()
        self.pomocnik = AtrapaPomocnika()
        zalozenie = mock.patch.object(config_accounts, "uruchom_pomocnika", self.pomocnik)
        zalozenie.start()
        self.addCleanup(zalozenie.stop)

    def wykonaj_zalogowany(self, token: str, haslo: str | None = None) -> dict:
        tresc = {"token": token} if haslo is None else {"token": token, "haslo": haslo}
        return self.akcje.wykonaj(tresc, "10.0.0.1", zalogowany=True)

    def test_odsloniecie_bez_hasla_jest_odrzucone_i_nie_wola_pomocnika(self) -> None:
        odpowiedz = self.przygotuj("model-account-reveal", {"konto": "account-1"})
        self.assertTrue(odpowiedz["wymaga_hasla"])
        self.assertNotIn(TOKEN, json.dumps(odpowiedz, ensure_ascii=False))
        self.assertEqual(self.kod_bledu(self.wykonaj_zalogowany, odpowiedz["token"]), "haslo-wymagane")
        token = self.przygotuj("model-account-reveal", {"konto": "account-1"})["token"]
        self.assertEqual(self.kod_bledu(self.wykonaj_zalogowany, token, "zle-haslo"), "zle-haslo")
        self.assertEqual(self.pomocnik.wywolania, [])

    def test_odsloniecie_po_hasle_zwraca_token_tylko_w_polu_token(self) -> None:
        token = self.przygotuj("model-account-reveal", {"konto": "account-1"})["token"]
        wynik = self.wykonaj_zalogowany(token, HASLO)
        self.assertEqual(wynik["token"], TOKEN)
        self.assertNotIn(TOKEN, wynik["komunikat"] + json.dumps(wynik["szczegoly"]))
        self.assertEqual(self.pomocnik.wywolania[-1][0][3:], ["reveal", "1"])
        dziennik = " ".join(w for _, w in self.wpisy) + "".join(p.read_text(encoding="utf-8") for p in (self.katalog / "logi").rglob("*") if p.is_file())
        self.assertIn("model-account-reveal", dziennik)
        self.assertNotIn(TOKEN, dziennik)
        self.assertNotIn(HASLO, dziennik)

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
        self.assertIn("zapisane kopie: 3 z 3", wynik["komunikat"])
        self.assertTrue(wynik["szczegoly"]["kompletnie"])
        self.assertEqual([k["id"] for k in wynik["szczegoly"]["kopie"]], ["zrodlo", "lex-assistant-env", "zrodlo"])
        self.assertEqual(wynik["szczegoly"]["kopie"][1]["restart"], "danaco-lex-assistant.service: ok")
        dziennik = " ".join(w for _, w in self.wpisy) + "".join(p.read_text(encoding="utf-8") for p in (self.katalog / "logi").rglob("*") if p.is_file())
        self.assertNotIn(NOWY, dziennik)

    def test_niekompletne_rozeslanie_jest_widoczne_w_wyniku(self) -> None:
        self.pomocnik.status_lustra = "błąd"
        self.pomocnik.kopie[1]["write"] = "błąd: PermissionError"
        odpowiedz = self.akcje.przygotuj({"serwer": "danaco-nexus", "akcja": "model-account-token-set", "cel": {"konto": "account-2"}, "sekret": NOWY}, "10.0.0.1")
        wynik = self.wykonaj_zalogowany(odpowiedz["token"], HASLO)
        self.assertFalse(wynik["szczegoly"]["kompletnie"])
        self.assertIn("niekompletny", wynik["komunikat"])
        self.assertIn("pozostałe serwery: błąd", wynik["komunikat"])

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
        self.assertEqual(self.kod_bledu(self.przygotuj, "model-account-reveal", {"konto": "account-1", "x": 1}), "zle-zadanie")
        self.assertEqual(self.kod_bledu(self.przygotuj, "model-account-reveal", {"konto": "../account-1"}), "zle-zadanie")

    def test_akcje_z_haslem_nie_ida_do_drugiego_serwera(self) -> None:
        self.assertEqual(self.kod_bledu(self.przygotuj, "model-account-reveal", {"konto": "account-1"}, "danaco-server"), "cel-niedozwolony")
        self.assertIn("model-account-token-set", akcje_zarzadzania.TYLKO_LOKALNIE)
        for akcja in ("model-account-oauth-start", "model-account-oauth-finish"):
            self.assertIn(akcja, akcje_zarzadzania.TYLKO_LOKALNIE)
        self.assertEqual(self.kod_bledu(self.przygotuj, "model-account-oauth-start", {"konto": "account-1"}, "danaco-server"), "cel-niedozwolony")

    def test_pomiar_bez_hasla(self) -> None:
        token = self.przygotuj("model-account-check", {})["token"]
        self.assertTrue(self.wykonaj_zalogowany(token)["ok"])
        self.assertEqual(self.pomocnik.wywolania[-1][0][3:], ["check"])

    def test_akcje_zarejestrowane(self) -> None:
        for akcja in config_accounts_akcje.AKCJE:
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
        self.assertIn("zapisane kopie: 3 z 3", wynik["komunikat"])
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
        pozniej = Kontekst(ustawienia=self.u, teraz=datetime.now(timezone.utc) + timedelta(seconds=config_accounts_oauth.CZAS_PRZEBIEGU_S + 5))
        with self.assertRaises(BladAkcji) as kontekst:
            config_accounts_akcje.przygotuj(pozniej, self.u, config_accounts_akcje.OAUTH_KONIEC, {"konto": "account-2", "przebieg": przebieg})
        self.assertEqual(kontekst.exception.kod, "przebieg-wygasl")
        # przebieg po wygaśnięciu znika z pamięci, więc i zwykły zegar go już nie znajdzie
        self.assertEqual(self.kod_bledu(self.akcje.przygotuj, self.zadanie_konca(przebieg, self.KOD), "10.0.0.1"), "przebieg-wygasl")

    def test_nowy_start_tego_samego_konta_zastepuje_poprzedni_a_liczba_jest_ograniczona(self) -> None:
        pierwszy = self.start("account-1")["przebieg"]
        drugi = self.start("account-1")["przebieg"]
        self.assertNotIn(pierwszy, config_accounts_oauth._PRZEBIEGI)
        self.assertIn(drugi, config_accounts_oauth._PRZEBIEGI)
        for i in range(config_accounts_oauth.MAKS_PRZEBIEGOW - 1):
            nazwa = f"zapas-{i:08d}"
            config_accounts_oauth._PRZEBIEGI[nazwa] = config_accounts_oauth.Przebieg(nazwa, f"inne-{i}", "v", "s", time.time())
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
        with mock.patch.object(config_accounts, "uruchom_pomocnika", lambda argv, wejscie, limit: (1, b"", b"sudo: a password is required\n")):
            with self.assertRaises(BladAkcji) as kontekst:
                self.koniec(przebieg, self.KOD)
        self.assertIn("sudo", kontekst.exception.komunikat)


class Interfejs(unittest.TestCase):
    def test_widok_w_pakiecie_na_zadanie_a_nie_w_stronie_glownej(self) -> None:
        self.assertIn("komponenty/config-accounts/config-accounts.js", skladanie_interfejsu.PAKIETY_NA_ZADANIE["narzedzia"])
        self.assertNotIn("kontekstOdsloniecia", zloz_szablon(SZABLON / "index.html"))
        pakiet = zloz_pakiet(SZABLON / "index.html", "narzedzia")
        self.assertIn("kontekstOdsloniecia", pakiet)
        self.assertIn("pobierzKontaModelu", pakiet)
        for funkcja in ("kontekstStartuOauth", "kontekstKoncaOauth", "blokRaportuZapisu", "polaEtykiety"):
            self.assertIn(funkcja, pakiet)
        self.assertNotIn("kontekstStartuOauth", zloz_szablon(SZABLON / "index.html"))

    def test_akcje_oauth_opisane_w_historii_napraw(self) -> None:
        js = (SZABLON / "komponenty/historia-napraw/historia-napraw.js").read_text(encoding="utf-8")
        for akcja in config_accounts_akcje.AKCJE:
            self.assertIn(f'"{akcja}"', js)

    def test_strona_nie_przechowuje_kodu_ani_tokenu_w_pamieci_trwalej(self) -> None:
        js = (SZABLON / "komponenty/config-accounts/config-accounts.js").read_text(encoding="utf-8")
        self.assertIn("sekret: kod", js)
        self.assertNotIn("localStorage", js)
        self.assertNotIn("sessionStorage", js)

    def test_arkusz_tylko_z_przedrostkiem_i_bez_important(self) -> None:
        css = (SZABLON / "komponenty/config-accounts/config-accounts.css").read_text(encoding="utf-8")
        self.assertNotIn("!important", css)
        import re
        for klasa in re.findall(r"\.([a-z][a-z0-9-]*)", css):
            self.assertTrue(klasa.startswith("config-accounts-"), klasa)
        self.assertNotRegex(css, r"#[0-9a-fA-F]{3,6}\b")


class KodyBledowDomeny(unittest.TestCase):
    def test_kody_bledow_domeny_zgadzaja_sie_z_tabela_serwera(self) -> None:
        """`KODY_BLEDOW` domeny to dokładnie kody odmów, które ma w tabeli serwera (ten sam status), i każdy rzucany w niej kod z tabeli jest wpisany."""
        import importlib
        import re
        from pathlib import Path

        from danaco_diagnostic import serwer

        domena = importlib.import_module("danaco_diagnostic.domeny.konta_modelu")
        for kod, status in domena.KODY_BLEDOW.items():
            self.assertEqual(int(status), serwer.STATUSY_BLEDOW[kod], kod)
        rzucane = {kod for plik in Path(domena.__file__).parent.glob("*.py") for kod in re.findall(r'\bBlad[A-Za-z]*\("([a-z][a-z0-9-]*)"', plik.read_text(encoding="utf-8"))}
        self.assertEqual((rzucane & set(serwer.STATUSY_BLEDOW)) - set(domena.KODY_BLEDOW), set(), "kod rzucany w domenie, a nieobecny w KODY_BLEDOW")


if __name__ == "__main__":
    unittest.main()
