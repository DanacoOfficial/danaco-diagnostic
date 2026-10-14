"""Widok „Konta modelu”: maskowanie tokenów, odczyt bez tokenów, hasło do odsłonięcia i zapisu, walidacja reguł, atrapa pomocnika roota."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from danaco_diagnostic import akcje as modul_akcji
from danaco_diagnostic import akcje_zarzadzania, config_accounts, config_accounts_akcje, config_akcje, config_zakres, config_zasoby, skladanie_interfejsu
from danaco_diagnostic.skladanie_interfejsu import zloz_pakiet, zloz_szablon
from danaco_diagnostic.uwierzytelnianie import BladAkcji

from .podstawa import HASLO_PROBNE as HASLO
from .test_akcje import PodstawaAkcji

PREFIKS = config_accounts.PREFIKSY[0]
TOKEN = PREFIKS + "Q" * 80 + "wXyZ"
NOWY = PREFIKS + "N" * 70 + "aB12"
SZABLON = Path(__file__).resolve().parents[1] / "szablon"


class AtrapaPomocnika:
    """`sudo -n danaco-model-accounts-admin …` bez sudo: zapisuje argumenty i wejście, zwraca odpowiedzi jak prawdziwy pomocnik."""

    def __init__(self) -> None:
        self.wywolania: list[tuple[list[str], bytes | None]] = []
        self.kod_set = 0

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
        if polecenie[:1] == ["reveal"]:
            return 0, (TOKEN + "\n").encode(), b""
        if polecenie[:1] == ["set"]:
            if self.kod_set:
                return self.kod_set, b"", b"danaco-model-accounts-admin: API odrzucilo token (HTTP 401)\n"
            return 0, json.dumps({"name": "account-" + polecenie[1], "verified": {"http": 200, "org": "org-bbbb"},
                                  "mirror": {"automatic": False, "message": "Na serwerze danaco-server wykonaj ręcznie: sudo danaco-model-accounts-admin set 2 --verify."}}).encode(), b""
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
        agent = self.cache / "accounts/admin/agenci-w-tle/2026-10-14-aaaa/001"
        agent.mkdir(parents=True)
        (agent / "agent.json").write_text(json.dumps({"stan": "pracuje", "pid_runnera": os.getpid(), "konto_modelu": "account-1"}), encoding="utf-8")
        self.u = SimpleNamespace(danaco_config=SimpleNamespace(korzen=self.korzen), serwer="danaco-server")
        self.pomocnik = AtrapaPomocnika()
        for zalozenie in (mock.patch.object(config_zakres, "wersja_plikow", return_value="baza-1"), mock.patch.object(config_accounts, "URUCHOM", self.pomocnik)):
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
        self.assertEqual([k["id"] for k in d["konta"]], ["account-1", "account-2", "account-3", "account-4", "account-5"])
        self.assertEqual(konta["account-1"]["maska"], f"{PREFIKS}…wXyZ ({len(TOKEN)} znaków)")
        self.assertEqual(konta["account-1"]["ta_sama_organizacja"], ["account-4"])
        self.assertEqual(konta["account-1"]["grupa_organizacji"], konta["account-4"]["grupa_organizacji"])
        self.assertEqual(konta["account-1"]["agenci"], 1)
        self.assertEqual(konta["account-2"]["etykieta"], "@danacogroup.com.pl")
        self.assertEqual(konta["account-2"]["stan"], "replace")
        self.assertEqual(konta["account-2"]["maska"], "brak tokenu")
        self.assertTrue(d["pomocnik"]["dostepny"])
        self.assertEqual(d["reguly"]["threshold"], 0.9)

    def test_pomocnik_niedostepny_to_komunikat_a_nie_blad(self) -> None:
        with mock.patch.object(config_accounts, "URUCHOM", lambda argv, wejscie, limit: (1, b"", b"sudo: a password is required\n")):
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
            config_accounts.validate_rules(zadanie, self.KOLEJNOSC)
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
        wynik = config_accounts.validate_rules({"order": ["account-3", "account-1", "account-2"], "threshold": 0.85, "disabled": ["account-2"], "reserved": ["account-1"],
                                                "pinned": {"2026-10-14-abcd": "account-3"}, "labels": {"account-1": "@danaco.pl", "account-3": "ala@danaco.pl"}}, self.KOLEJNOSC)
        self.assertEqual(wynik["order"][0], "account-3")
        self.assertEqual(wynik["threshold"], 0.85)

    def test_zmiana_buduje_trzy_pliki_z_roznicami(self) -> None:
        zm = config_accounts.build_accounts(None, self.u, {"baza": "baza-1", "threshold": 0.8, "disabled": ["account-5"], "labels": {"account-1": "@danaco.pl", "account-2": ""}})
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
            config_accounts.build_accounts(None, self.u, {"baza": "inna", "threshold": 0.8})
        self.assertEqual(kontekst.exception.kod, "cel-zmienil-sie")

    def test_rodzaj_w_potoku_zapisu_i_zawsze_z_haslem(self) -> None:
        self.assertIn("model-accounts", config_zakres.RODZAJE)
        self.assertIn("model-accounts", config_zasoby.ETYKIETY_RODZAJOW)
        config_zakres.sprawdz_sciezke("model-accounts", config_accounts.PLIK_REGUL)
        with self.assertRaises(BladAkcji):
            config_zakres.sprawdz_sciezke("model-accounts", "danaco-serwer-config/model-accounts/../bin/x")
        self.assertTrue(config_akcje.wymaga_hasla(self.u, config_akcje.ZAPISZ_ZASOB, {"zakres": "model-accounts/konta-modelu", "propozycja": "x"}))
        with mock.patch.object(config_akcje.config_zasoby, "zakres_zatwierdzenia", return_value="model-accounts/konta-modelu"):
            self.assertTrue(config_akcje.wymaga_hasla(self.u, config_akcje.COFNIJ, {"commit": "abcdef1"}))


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
        self.assertEqual(argv[3:], ["set", "2", "--verify"])
        self.assertEqual(wejscie, (NOWY + "\n").encode())
        self.assertNotIn(NOWY, " ".join(argv))
        self.assertNotIn(NOWY, json.dumps(wynik, ensure_ascii=False))
        self.assertIn("ręcznie", wynik["komunikat"])
        dziennik = " ".join(w for _, w in self.wpisy) + "".join(p.read_text(encoding="utf-8") for p in (self.katalog / "logi").rglob("*") if p.is_file())
        self.assertNotIn(NOWY, dziennik)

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

    def test_pomiar_bez_hasla(self) -> None:
        token = self.przygotuj("model-account-check", {})["token"]
        self.assertTrue(self.wykonaj_zalogowany(token)["ok"])
        self.assertEqual(self.pomocnik.wywolania[-1][0][3:], ["check"])

    def test_akcje_zarejestrowane(self) -> None:
        for akcja in config_accounts_akcje.AKCJE:
            self.assertIn(akcja, modul_akcji.AKCJE)
        self.assertEqual(len(modul_akcji.AKCJE), len(set(modul_akcji.AKCJE)))


class Interfejs(unittest.TestCase):
    def test_widok_w_pakiecie_na_zadanie_a_nie_w_stronie_glownej(self) -> None:
        self.assertIn("komponenty/config-accounts/config-accounts.js", skladanie_interfejsu.PAKIETY_NA_ZADANIE["narzedzia"])
        self.assertNotIn("kontekstOdsloniecia", zloz_szablon(SZABLON / "index.html"))
        pakiet = zloz_pakiet(SZABLON / "index.html", "narzedzia")
        self.assertIn("kontekstOdsloniecia", pakiet)
        self.assertIn("pobierzKontaModelu", pakiet)

    def test_arkusz_tylko_z_przedrostkiem_i_bez_important(self) -> None:
        css = (SZABLON / "komponenty/config-accounts/config-accounts.css").read_text(encoding="utf-8")
        self.assertNotIn("!important", css)
        import re
        for klasa in re.findall(r"\.([a-z][a-z0-9-]*)", css):
            self.assertTrue(klasa.startswith("config-accounts-"), klasa)
        self.assertNotRegex(css, r"#[0-9a-fA-F]{3,6}\b")


if __name__ == "__main__":
    unittest.main()
