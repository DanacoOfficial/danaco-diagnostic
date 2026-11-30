# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import os
import subprocess
import unittest
from types import SimpleNamespace
from unittest import mock

from danaco_diagnostic import speech_remote, check
from danaco_diagnostic.context import Kontekst

from .base import PrzypadekZKatalogiem, polecenie_miejsca_probne, ustawienia_probne, zapisz_mock_code_cli, zapisz_klucz


class TestSamokontroli(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.u = ustawienia_probne(self.katalog, nasluch=["127.0.0.1", "10.77.0.2"])
        for nazwa in ("app", "logs"):
            (self.u.wyjscie / nazwa).mkdir(parents=True)

    def wyniki(self) -> list[tuple[str, str]]:
        with mock.patch.object(check, "_nasluch", return_value=[]):
            return check.sprawdz_instalacje(self.u)

    def test_brakujacy_katalog_nie_dostaje_oceny_praw(self) -> None:
        teksty = [t for _, t in self.wyniki()]
        self.assertIn(("BŁĄD", f"Brak katalogu {self.u.wyjscie / 'data'}."), self.wyniki())
        self.assertFalse(any("data/" in t for t in teksty), teksty)
        self.assertTrue(any(t.startswith("W app/ są pliki") or t.startswith("Pliki w app/") for t in teksty))

    def test_dziennik_akcji_poza_programem_jest_sprawdzany_w_swoim_katalogu(self) -> None:
        logi = self.katalog / "logs" / "danaco-diagnostic" / "production"
        u = ustawienia_probne(self.katalog, katalog_logow=str(logi))
        with mock.patch.object(check, "_nasluch", return_value=[]):
            wyniki = check.sprawdz_instalacje(u)
        self.assertIn(("BŁĄD", f"Brak katalogu {logi}."), wyniki)
        self.assertNotIn(("OK", f"Katalog {u.wyjscie / 'logs'} istnieje."), wyniki)
        logi.mkdir(parents=True)
        with mock.patch.object(check, "_nasluch", return_value=[]):
            self.assertIn(("OK", f"Katalog {logi} istnieje."), check.sprawdz_instalacje(u))

    def test_klucz_cudzego_wlasciciela_i_klucz_ze_zlymi_prawami(self) -> None:
        zapisz_klucz(self.katalog)
        if os.geteuid() != 0:
            self.assertIn(("BŁĄD", f"Klucz serwerów musi należeć do roota (należy do użytkownika o numerze {os.geteuid()})."), self.wyniki())
        with mock.patch.object(type(self.u.klucz_serwerow), "stat", return_value=SimpleNamespace(st_uid=0, st_mode=0o100644)):
            self.assertIn(("BŁĄD", "Klucz serwerów musi mieć prawa 0600 (ma 644)."), check._klucz(self.u))

    def test_brak_klucza_przy_sasiedzie_to_blad(self) -> None:
        u = ustawienia_probne(self.katalog, sasiedzi=[{"serwer": "danaco-server", "adresy": ["http://10.77.0.1:8960"]}])
        self.assertEqual(check._klucz(u)[0][0], "BŁĄD")
        self.assertEqual(check._klucz(self.u)[0][0], "UWAGA")

    def test_korzen_dysku_danych_nie_moze_byc_zapisywalny_dla_innych_kont(self) -> None:
        korzen = self.katalog / "dysk-danych"
        korzen.mkdir()
        with mock.patch.object(check.kosz_wpisy, "korzen_dysku_danych", return_value=str(korzen)):
            korzen.chmod(0o755)
            self.assertEqual(check._korzen_dysku_danych(self.u)[0][0], "OK")
            self.assertIn(check._korzen_dysku_danych(self.u)[0], self.wyniki())
            korzen.chmod(0o775)
            wynik = check._korzen_dysku_danych(self.u)
            self.assertEqual([poziom for poziom, _ in wynik], ["UWAGA"])
            self.assertIn(f"setfacl -b {korzen}", wynik[0][1])
            self.assertIn("775", wynik[0][1])
            korzen.chmod(0o757)
            self.assertEqual(check._korzen_dysku_danych(self.u)[0][0], "UWAGA")

    def test_korzen_dysku_danych_bez_wpisu_acl_jest_czysty_gdy_dysk_nie_jest_osobnym_montowaniem(self) -> None:
        with mock.patch.object(check.kosz_wpisy, "korzen_dysku_danych", return_value=None):
            self.assertEqual(check._korzen_dysku_danych(self.u), [])

    def test_skrypt_pomiaru_musi_byc_czytelny_dla_caddy(self) -> None:
        plik = self.u.katalog_aplikacji / "metrics" / "o.js"
        self.assertEqual(check._skrypt_pomiaru(self.u)[0], "BŁĄD")
        plik.parent.mkdir()
        plik.write_text("(function () {}());\n", encoding="utf-8")
        plik.chmod(0o640)
        self.assertEqual(check._skrypt_pomiaru(self.u)[0], "BŁĄD")
        plik.chmod(0o644)
        self.assertEqual(check._skrypt_pomiaru(self.u)[0], "OK")
        self.assertIn(check._skrypt_pomiaru(self.u), self.wyniki())


class TestSamokontroliAsystenta(PrzypadekZKatalogiem):
    def wyniki(self, **asystent) -> list[tuple[str, str]]:
        tokeny = self.katalog / "tokeny"
        tokeny.mkdir(exist_ok=True)
        (tokeny / "account-1").write_text("x", encoding="utf-8")
        claude = self.katalog / "claude"
        claude.write_text("#!/bin/sh\n", encoding="utf-8")
        claude.chmod(0o755)
        code_cli = self.katalog / "code-cli" / "danaco-code-cli"
        if not code_cli.exists():
            zapisz_mock_code_cli(code_cli.parent, polecenie_miejsca_probne(self.katalog / "miejsce", claude, konto="nobody"))
        dane = {"wlaczony": True, "code_cli": str(code_cli), "tokeny": str(tokeny), "program": [str(claude)], "uzytkownik": "nobody",
                "mowa": {"wlaczona": False}}
        (self.katalog / "dom" / ".ssh").mkdir(parents=True, exist_ok=True)
        (self.katalog / "dom" / ".ssh" / "config").write_text("Host x\n", encoding="utf-8")
        dane.update(asystent)
        return check._asystent(ustawienia_probne(self.katalog, asystent=dane))

    def test_poprawna_instalacja(self) -> None:
        with mock.patch.object(check.pwd, "getpwnam", return_value=SimpleNamespace(pw_uid=1001, pw_dir=str(self.katalog / "dom"))):
            wyniki = self.wyniki()
        self.assertEqual({poziom for poziom, _ in wyniki}, {"OK"}, wyniki)

    def test_brak_konfiguracji_ssh_konta_to_uwaga(self) -> None:
        with mock.patch.object(check.pwd, "getpwnam", return_value=SimpleNamespace(pw_uid=1001, pw_dir=str(self.katalog / "pusty-dom"))):
            wyniki = self.wyniki()
        self.assertTrue(any(p == "UWAGA" and "konfiguracji" in t.lower() or p == "UWAGA" and "nie ma" in t for p, t in wyniki), wyniki)

    def test_brak_konta_programu_i_kont_claude(self) -> None:
        wyniki = self.wyniki(uzytkownik="konto-ktorego-nie-ma", code_cli=str(self.katalog / "brak"), tokeny=str(self.katalog / "pusty"))
        bledy = [t for poziom, t in wyniki if poziom == "BŁĄD"]
        self.assertTrue(any("Brak konta asystenta" in t for t in bledy), bledy)
        self.assertTrue(any("Polecenie miejsc Code CLI" in t for t in bledy), bledy)
        self.assertTrue(any("nie ma polecenia" in t for t in bledy), bledy)
        self.assertTrue(any("Brak kont Claude" in t for t in bledy), bledy)

    def test_tryb_launchera_nie_wymaga_katalogu_tokenow(self) -> None:
        """Asystent z launcherem Code CLI pracuje na koncie bramy API, więc pusty katalog tokenów nie jest błędem."""
        with mock.patch.object(check.pwd, "getpwnam", return_value=SimpleNamespace(pw_uid=1001, pw_dir=str(self.katalog / "dom"))):
            wyniki = self.wyniki(code_cli=str(self.katalog / "danaco-code-cli-launcher"), tokeny=str(self.katalog / "pusty"))
        self.assertFalse(any("Brak kont Claude" in t for _, t in wyniki), wyniki)
        self.assertIn(("OK", "Asystent pracuje przez launcher Code CLI i bramę API Danaco; katalog tokenów kont Claude nie jest używany."), wyniki)

    def test_miejsce_niezlozone_albo_z_innym_kontem_to_blad(self) -> None:
        with mock.patch.object(check.pwd, "getpwnam", return_value=SimpleNamespace(pw_uid=1001, pw_dir=str(self.katalog / "dom"))):
            self.assertIn(("OK", f"Miejsce Code CLI danaco-official/asystent: program {self.katalog / 'claude'}, model claude-opus-5-5, konto nobody."), self.wyniki())
            self.assertTrue(any(p == "BŁĄD" and "wskazuje konto nobody" in t for p, t in self.wyniki(uzytkownik="admin")))
            zapisz_mock_code_cli(self.katalog / "code-cli", None, kod=1, blad="danaco-code-cli: danaco-official/asystent: brak konfiguracji złożonej\n")
            self.assertTrue(any(p == "BŁĄD" and "brak konfiguracji złożonej" in t for p, t in self.wyniki()))

    def test_root_nie_moze_byc_kontem_asystenta(self) -> None:
        with mock.patch.object(check.pwd, "getpwnam", return_value=SimpleNamespace(pw_uid=0, pw_dir="/root")):
            self.assertTrue(any(p == "BŁĄD" and "to root" in t for p, t in self.wyniki()))

    def test_brak_programow_mowy_to_uwaga(self) -> None:
        wyniki = self.wyniki(mowa={"wlaczona": True, "piper": str(self.katalog / "brak-pipera")})
        self.assertTrue(any(p == "UWAGA" and "Piper" in t for p, t in wyniki), wyniki)

    def test_brak_klucza_google_i_ffmpeg_to_uwaga(self) -> None:
        wyniki = self.wyniki(mowa={"wlaczona": True, "google_klucz": str(self.katalog / "brak-klucza"), "ffmpeg": "ffmpeg-ktorego-nie-ma"})
        self.assertTrue(any(p == "UWAGA" and "klucza Google" in t for p, t in wyniki), wyniki)
        self.assertTrue(any(p == "UWAGA" and "ffmpeg" in t for p, t in wyniki), wyniki)

    def wyniki_ffmpeg_zdalnego(self, wynik: object) -> tuple[list[tuple[str, str]], mock.MagicMock]:
        sasiad = {"serwer": "danaco-nexus", "adresy": ["http://10.77.0.2:9180"], "ssh": "danaco-nexus", "ssh_konto": "admin"}
        tokeny = self.katalog / "tokeny"
        tokeny.mkdir(exist_ok=True)
        (tokeny / "account-1").write_text("x", encoding="utf-8")
        claude = self.katalog / "claude"
        claude.write_text("#!/bin/sh\n", encoding="utf-8")
        claude.chmod(0o755)
        code_cli = self.katalog / "code-cli" / "danaco-code-cli"
        zapisz_mock_code_cli(code_cli.parent, polecenie_miejsca_probne(self.katalog / "miejsce", claude, konto="nobody"))
        mowa = {"wlaczona": True, "ffmpeg": "ffmpeg", "ffmpeg_serwer": "danaco-nexus", "google_klucz": str(self.katalog / "brak-klucza")}
        dane = {"wlaczony": True, "code_cli": str(code_cli), "tokeny": str(tokeny), "program": [str(claude)], "uzytkownik": "nobody", "mowa": mowa}
        u = ustawienia_probne(self.katalog, asystent=dane, sasiedzi=[sasiad])
        with mock.patch.object(check.subprocess, "run", **({"side_effect": wynik} if isinstance(wynik, Exception) else {"return_value": wynik})) as uruchom, \
                mock.patch.object(check.shutil, "which", return_value=None):
            return [w for w in check._asystent(u) if "ffmpeg" in w[1]], uruchom

    def test_ffmpeg_zdalny_jest_sprawdzany_na_sasiedzie_a_nie_lokalnie(self) -> None:
        wyniki, uruchom = self.wyniki_ffmpeg_zdalnego(subprocess.CompletedProcess([], 0, stdout=b"/x/ffmpeg\n", stderr=b""))
        self.assertEqual(wyniki, [("OK", "Jest ffmpeg na serwerze danaco-nexus (nagrania do Google).")])
        polecenie = uruchom.call_args.args[0]
        self.assertEqual(polecenie[:7], ["setpriv", "--reuid", "admin", "--regid", "admin", "--init-groups", "ssh"])
        self.assertEqual(polecenie[-2:], ["danaco-nexus", "command -v ffmpeg"])

    def wyniki_mowy_zdalnej(self, wynik: object, sasiedzi: list[dict] | None = None) -> tuple[list[tuple[str, str]], mock.MagicMock]:
        sasiad = {"serwer": "danaco-nexus", "adresy": ["http://10.77.0.2:9180"], "ssh": "danaco-nexus", "ssh_konto": "admin"}
        mowa = {"mowa_serwer": "danaco-nexus", "python_rozpoznawania": "/n/python", "model_rozpoznawania": "/n/model", "piper": "/n/piper", "glos": "/n/g y.onnx"}
        u = ustawienia_probne(self.katalog, asystent={"mowa": mowa}, sasiedzi=[sasiad] if sasiedzi is None else sasiedzi)
        with mock.patch.object(speech_remote.subprocess, "run", **({"side_effect": wynik} if isinstance(wynik, Exception) else {"return_value": wynik})) as uruchom:
            return check._programy_mowy(u), uruchom

    def test_programy_mowy_sa_sprawdzane_na_sasiedzie_jednym_poleceniem_a_nie_lokalnie(self) -> None:
        wyniki, uruchom = self.wyniki_mowy_zdalnej(subprocess.CompletedProcess([], 0, stdout=b"", stderr=b""))
        self.assertEqual([p for p, _ in wyniki], ["OK"] * 4)
        self.assertIn("na serwerze danaco-nexus: /n/python", wyniki[0][1])
        uruchom.assert_called_once()
        polecenie = uruchom.call_args.args[0]
        self.assertEqual(polecenie[:7], ["setpriv", "--reuid", "admin", "--regid", "admin", "--init-groups", "ssh"])
        self.assertEqual(polecenie[-2], "danaco-nexus")
        self.assertEqual(polecenie[-1], "for p in /n/python /n/model /n/piper '/n/g y.onnx'; do [ -e \"$p\" ] || echo \"$p\"; done")

    def test_brakujace_programy_mowy_na_sasiedzie_to_uwagi_z_nazwa_serwera(self) -> None:
        wyniki, _ = self.wyniki_mowy_zdalnej(subprocess.CompletedProcess([], 0, stdout=b"/n/piper\n/n/g y.onnx\n", stderr=b""))
        self.assertEqual([p for p, _ in wyniki], ["OK", "OK", "UWAGA", "UWAGA"])
        self.assertIn("Piper", wyniki[2][1])
        self.assertIn("nie istnieje na serwerze danaco-nexus", wyniki[2][1])

    def test_brak_polaczenia_z_sasiadem_mowy_to_jedna_uwaga(self) -> None:
        for wynik in (subprocess.CompletedProcess([], 255, stdout=b"", stderr=b""), subprocess.TimeoutExpired("ssh", 15), FileNotFoundError(2, "brak")):
            with self.subTest(wynik=wynik):
                wyniki, _ = self.wyniki_mowy_zdalnej(wynik)
                self.assertEqual([p for p, _ in wyniki], ["UWAGA"])
                self.assertIn("brak połączenia SSH", wyniki[0][1])

    def test_programy_mowy_lokalnie_gdy_nie_ustawiono_serwera_mowy(self) -> None:
        u = ustawienia_probne(self.katalog, asystent={"mowa": {"piper": str(self.katalog / "brak-pipera")}})
        wyniki = check._programy_mowy(u)
        self.assertEqual(len(wyniki), 4)
        self.assertTrue(any(p == "UWAGA" and "Piper" in t and "nie istnieje;" in t for p, t in wyniki), wyniki)

    def test_ffmpeg_zdalny_brak_programu_i_brak_polaczenia_to_uwagi(self) -> None:
        wyniki, _ = self.wyniki_ffmpeg_zdalnego(subprocess.CompletedProcess([], 1, stdout=b"", stderr=b""))
        self.assertEqual(wyniki, [("UWAGA", "Brak programu ffmpeg na serwerze danaco-nexus; rozpoznawanie przez Google nie zadziała.")])
        for wynik in (subprocess.CompletedProcess([], 255, stdout=b"", stderr=b""), subprocess.TimeoutExpired("ssh", 15), FileNotFoundError(2, "brak")):
            with self.subTest(wynik=wynik):
                wyniki, _ = self.wyniki_ffmpeg_zdalnego(wynik)
                self.assertEqual([p for p, _ in wyniki], ["UWAGA"])
                self.assertIn("brak połączenia SSH", wyniki[0][1])


class TestNasluchu(PrzypadekZKatalogiem):
    def nasluch(self, wyjscie_ss: str) -> list[tuple[str, str]]:
        u = ustawienia_probne(self.katalog, port=8960, nasluch=["127.0.0.1", "10.77.0.2"])
        return check._nasluch(Kontekst(u, wykonawca=lambda argv, czas_s: (0, wyjscie_ss)), u)

    def test_nasluch_tylko_na_adresach_z_ustawien(self) -> None:
        wynik = self.nasluch("LISTEN 0 32 127.0.0.1:8960 0.0.0.0:*\nLISTEN 0 32 10.77.0.2:8960 0.0.0.0:*\nLISTEN 0 4096 0.0.0.0:22 0.0.0.0:*\n")
        self.assertEqual(wynik, [("OK", "Nasłuch tylko na 10.77.0.2, 127.0.0.1:8960.")])

    def test_nasluch_na_adresie_publicznym_to_blad(self) -> None:
        wynik = self.nasluch("LISTEN 0 32 127.0.0.1:8960 0.0.0.0:*\nLISTEN 0 32 0.0.0.0:8960 0.0.0.0:*\n")
        self.assertEqual(wynik[0][0], "BŁĄD")
        self.assertIn("0.0.0.0", wynik[0][1])

    def test_brak_nasluchu_i_brak_jednego_adresu(self) -> None:
        self.assertEqual(self.nasluch("")[0][0], "BŁĄD")
        wynik = self.nasluch("LISTEN 0 32 127.0.0.1:8960 0.0.0.0:*\n")
        self.assertEqual([p for p, _ in wynik], ["OK", "UWAGA"])


if __name__ == "__main__":
    unittest.main()
