import grp
import importlib.metadata
import os
import socket
import subprocess
import unittest
from types import SimpleNamespace
from unittest import mock

from danaco_diagnostic import mowa_zdalna
from danaco_diagnostic.polecenia import sprawdzenie
from danaco_diagnostic.kontekst import BladPolecenia, Kontekst

from .podstawa import PrzypadekZKatalogiem, polecenie_miejsca_probne, ustawienia_probne, zapisz_mock_code_cli, zapisz_klucz
from .pomoce import srodowisko


class TestSamokontroli(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.u = ustawienia_probne(self.katalog, nasluch=["127.0.0.1", "10.77.0.2"])
        for nazwa in ("app", "logs"):
            (self.u.wyjscie / nazwa).mkdir(parents=True)

    def wyniki(self) -> list[tuple[str, str]]:
        with mock.patch.object(sprawdzenie, "_nasluch", return_value=[]):
            return sprawdzenie.sprawdz_instalacje(self.u)

    def test_brakujacy_katalog_nie_dostaje_oceny_praw(self) -> None:
        teksty = [t for _, t in self.wyniki()]
        self.assertIn(("BŁĄD", f"Brak katalogu {self.u.wyjscie / 'data'}."), self.wyniki())
        self.assertFalse(any("data/" in t for t in teksty), teksty)
        self.assertTrue(any(t.startswith("W app/ są pliki") or t.startswith("Pliki w app/") for t in teksty))

    def test_dziennik_akcji_poza_programem_jest_sprawdzany_w_swoim_katalogu(self) -> None:
        logi = self.katalog / "logs" / "danaco-diagnostic" / "production"
        u = ustawienia_probne(self.katalog, katalog_logow=str(logi))
        with mock.patch.object(sprawdzenie, "_nasluch", return_value=[]):
            wyniki = sprawdzenie.sprawdz_instalacje(u)
        self.assertIn(("BŁĄD", f"Brak katalogu {logi}."), wyniki)
        self.assertNotIn(("OK", f"Katalog {u.wyjscie / 'logs'} istnieje."), wyniki)
        logi.mkdir(parents=True)
        with mock.patch.object(sprawdzenie, "_nasluch", return_value=[]):
            self.assertIn(("OK", f"Katalog {logi} istnieje."), sprawdzenie.sprawdz_instalacje(u))

    def test_klucz_cudzego_wlasciciela_i_klucz_ze_zlymi_prawami(self) -> None:
        zapisz_klucz(self.katalog)
        if os.geteuid() != 0:
            self.assertIn(("BŁĄD", f"Klucz serwerów musi należeć do roota (należy do użytkownika o numerze {os.geteuid()})."), self.wyniki())
        with mock.patch.object(type(self.u.klucz_serwerow), "stat", return_value=SimpleNamespace(st_uid=0, st_mode=0o100644)):
            self.assertIn(("BŁĄD", "Klucz serwerów musi mieć prawa 0600 (ma 644)."), sprawdzenie._klucz(self.u))

    def test_brak_klucza_przy_sasiedzie_to_blad(self) -> None:
        u = ustawienia_probne(self.katalog, sasiedzi=[{"serwer": "danaco-server", "adresy": ["http://10.77.0.1:8960"]}])
        self.assertEqual(sprawdzenie._klucz(u)[0][0], "BŁĄD")
        self.assertEqual(sprawdzenie._klucz(self.u)[0][0], "UWAGA")

    def test_korzen_dysku_danych_nie_moze_byc_zapisywalny_dla_innych_kont(self) -> None:
        korzen = self.katalog / "dysk-danych"
        korzen.mkdir()
        with mock.patch.object(sprawdzenie.kosz_wpisy, "korzen_dysku_danych", return_value=str(korzen)):
            korzen.chmod(0o755)
            self.assertEqual(sprawdzenie._korzen_dysku_danych(self.u)[0][0], "OK")
            self.assertIn(sprawdzenie._korzen_dysku_danych(self.u)[0], self.wyniki())
            korzen.chmod(0o775)
            wynik = sprawdzenie._korzen_dysku_danych(self.u)
            self.assertEqual([poziom for poziom, _ in wynik], ["UWAGA"])
            self.assertIn(f"setfacl -b {korzen}", wynik[0][1])
            self.assertIn("775", wynik[0][1])
            korzen.chmod(0o757)
            self.assertEqual(sprawdzenie._korzen_dysku_danych(self.u)[0][0], "UWAGA")

    def test_korzen_dysku_danych_bez_wpisu_acl_jest_czysty_gdy_dysk_nie_jest_osobnym_montowaniem(self) -> None:
        with mock.patch.object(sprawdzenie.kosz_wpisy, "korzen_dysku_danych", return_value=None):
            self.assertEqual(sprawdzenie._korzen_dysku_danych(self.u), [])

    def test_skrypt_pomiaru_musi_byc_czytelny_dla_caddy(self) -> None:
        plik = self.u.katalog_aplikacji / "pomiar" / "o.js"
        self.assertEqual(sprawdzenie._skrypt_pomiaru(self.u)[0], "BŁĄD")
        plik.parent.mkdir()
        plik.write_text("(function () {}());\n", encoding="utf-8")
        plik.chmod(0o640)
        self.assertEqual(sprawdzenie._skrypt_pomiaru(self.u)[0], "BŁĄD")
        plik.chmod(0o644)
        self.assertEqual(sprawdzenie._skrypt_pomiaru(self.u)[0], "OK")
        self.assertIn(sprawdzenie._skrypt_pomiaru(self.u), self.wyniki())


class TestKataloguStanuIGniazdaCaddy(PrzypadekZKatalogiem):
    def test_katalog_stanu_bez_katalogu_bez_stanu_i_ze_stanem(self) -> None:
        u = ustawienia_probne(self.katalog)
        self.assertEqual(sprawdzenie._katalog_stanu(u)[0][0], "BŁĄD")
        u.katalog_stanu.mkdir(parents=True)
        self.assertEqual(sprawdzenie._katalog_stanu(u)[0][0], "UWAGA")
        (u.katalog_stanu / "stan.json").write_text("{}", encoding="utf-8")
        self.assertEqual(sprawdzenie._katalog_stanu(u), [("OK", f"Katalog stanu {u.katalog_stanu} ma stan.json.")])
        with mock.patch.object(sprawdzenie, "_nasluch", return_value=[]), mock.patch.object(sprawdzenie, "_konto_uslugi", return_value=[]):
            self.assertIn(sprawdzenie._katalog_stanu(u)[0], sprawdzenie.sprawdz_instalacje(u))

    def test_gniazdo_caddy_wymaga_gniazda_z_prawami_0660_i_grupa_caddy(self) -> None:
        """Samokontrola sprawdza gniazdo Caddy jak usługa je tworzy: gniazdo uniksowe, 0660, grupa Caddy (A01-40)."""
        self.assertEqual(sprawdzenie._gniazdo_caddy(ustawienia_probne(self.katalog)), [], "bez `gniazdo_caddy` nic do sprawdzenia")
        sciezka = self.katalog / "caddy.sock"
        gniazdo = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.addCleanup(gniazdo.close)
        gniazdo.bind(str(sciezka))
        os.chmod(sciezka, 0o660)
        grupa = grp.getgrgid(os.stat(sciezka).st_gid).gr_name
        u = ustawienia_probne(self.katalog, gniazdo_caddy=str(sciezka), grupa_caddy=grupa)
        self.assertEqual(sprawdzenie._gniazdo_caddy(u), [("OK", f"Gniazdo Caddy {sciezka} ma prawa 0660 i grupę {grupa}.")])
        os.chmod(sciezka, 0o666)
        wynik = sprawdzenie._gniazdo_caddy(u)
        self.assertEqual(wynik[0][0], "BŁĄD")
        self.assertIn("0666", wynik[0][1])
        os.chmod(sciezka, 0o660)
        self.assertEqual(sprawdzenie._gniazdo_caddy(ustawienia_probne(self.katalog, gniazdo_caddy=str(sciezka), grupa_caddy="inna-grupa"))[0][0], "BŁĄD")
        plik = self.katalog / "plik.sock"
        plik.write_text("", encoding="utf-8")
        self.assertIn("nie jest gniazdem", sprawdzenie._gniazdo_caddy(ustawienia_probne(self.katalog, gniazdo_caddy=str(plik)))[0][1])
        brak = sprawdzenie._gniazdo_caddy(ustawienia_probne(self.katalog, gniazdo_caddy=str(self.katalog / "nie-ma.sock")))
        self.assertEqual(brak[0][0], "BŁĄD")
        self.assertIn("Brak gniazda Caddy", brak[0][1])


class TestZaleznosciIKontaUslugi(PrzypadekZKatalogiem):
    def test_brak_cryptography_to_ostrzezenie_nie_blad(self) -> None:
        """Jedyna zależność spoza biblioteki standardowej jest opcjonalna (decyzja D-12): samokontrola importuje moduły, które ładuje program, i ostrzega,
        gdy się nie da — brak pakietu albo uszkodzona instalacja (A02-09); nie jest to błąd."""
        with mock.patch.object(sprawdzenie.importlib, "import_module", side_effect=ModuleNotFoundError("No module named 'cryptography'")):
            poziom, tekst = sprawdzenie._biblioteka_cryptography()
        self.assertEqual(poziom, "UWAGA")
        self.assertIn("python3-cryptography", tekst)

        def uszkodzony(nazwa: str) -> None:
            if nazwa.endswith(".aead"):
                raise ImportError("libcrypto.so: cannot open shared object file")

        with mock.patch.object(sprawdzenie.importlib, "import_module", side_effect=uszkodzony):
            self.assertEqual(sprawdzenie._biblioteka_cryptography()[0], "UWAGA")
        with mock.patch.object(sprawdzenie.importlib, "import_module") as import_modulu, mock.patch.object(sprawdzenie.importlib.metadata, "version", return_value="50.0.1"):
            self.assertEqual(sprawdzenie._biblioteka_cryptography(), ("OK", "Biblioteka cryptography jest dostępna (wersja 50.0.1)."))
        self.assertEqual([w.args[0] for w in import_modulu.call_args_list], list(sprawdzenie.MODULY_CRYPTOGRAPHY), "importowane są moduły ładowane przez program")
        with mock.patch.object(sprawdzenie.importlib, "import_module"), \
                mock.patch.object(sprawdzenie.importlib.metadata, "version", side_effect=importlib.metadata.PackageNotFoundError("cryptography")):
            self.assertEqual(sprawdzenie._biblioteka_cryptography()[1], "Biblioteka cryptography jest dostępna (wersja nieznana).")

    def test_brak_pyyaml_to_ostrzezenie_nie_blad(self) -> None:
        """PyYAML jest opcjonalny jak `cryptography` (D-12): bez niego pliki YAML zapisują się bez kontroli składni, a samokontrola ostrzega tym samym
        tekstem co instalator (A02-09), nie zgłasza błędu."""
        with mock.patch.object(sprawdzenie.importlib, "import_module", side_effect=ModuleNotFoundError("No module named 'yaml'")) as import_modulu:
            self.assertEqual(sprawdzenie._biblioteka_yaml(), ("UWAGA", "Brak pakietu python3-yaml: pliki YAML będą zapisywane bez kontroli składni."))
        self.assertEqual([w.args[0] for w in import_modulu.call_args_list], ["yaml"])
        with mock.patch.object(sprawdzenie.importlib, "import_module"), mock.patch.object(sprawdzenie.importlib.metadata, "version", return_value="6.0.2"):
            self.assertEqual(sprawdzenie._biblioteka_yaml(), ("OK", "Biblioteka PyYAML jest dostępna (wersja 6.0.2)."))
        with mock.patch.object(sprawdzenie.importlib, "import_module"), \
                mock.patch.object(sprawdzenie.importlib.metadata, "version", side_effect=importlib.metadata.PackageNotFoundError("PyYAML")):
            self.assertEqual(sprawdzenie._biblioteka_yaml()[1], "Biblioteka PyYAML jest dostępna (wersja nieznana).")

    def test_samokontrola_podaje_oba_pakiety_opcjonalne_a_ich_brak_nie_jest_bledem(self) -> None:
        """Wiersze o `cryptography` i PyYAML są w wyniku całej samokontroli, a ich brak to `UWAGA` (nigdy `BŁĄD`)."""
        with mock.patch.object(sprawdzenie.importlib, "import_module", side_effect=ModuleNotFoundError("brak")), \
                mock.patch.object(sprawdzenie, "_nasluch", return_value=[]):
            wyniki = sprawdzenie.sprawdz_instalacje(ustawienia_probne(self.katalog))
        self.assertIn(("UWAGA", "Brak pakietu python3-yaml: pliki YAML będą zapisywane bez kontroli składni."), wyniki)
        wiersze_cryptography = [w for w in wyniki if "python3-cryptography" in w[1]]
        self.assertEqual([poziom for poziom, _ in wiersze_cryptography], ["UWAGA"], wyniki)

    def konto_uslugi(self, wynik: object) -> list[tuple[str, str]]:
        def wykonawca(argv: list[str], czas_s: float) -> tuple[int, str]:
            self.assertEqual(argv[:3], ["systemctl", "show", "--no-pager"])
            self.assertEqual(argv[-1], "danaco-diagnostic.service")
            if isinstance(wynik, Exception):
                raise wynik
            return wynik
        return sprawdzenie._konto_uslugi(Kontekst(ustawienia_probne(self.katalog), wykonawca=wykonawca))

    def test_usluga_jako_root_to_ostrzezenie_a_konto_uslugi_to_ok(self) -> None:
        """Jednostka produkcyjna ma mieć konto usługi; usługa z szablonu działa jako root (A02-02)."""
        root = self.konto_uslugi((0, "MainPID=4321\nUser=\n"))
        self.assertEqual(root[0][0], "UWAGA")
        self.assertIn("działa jako root", root[0][1])
        self.assertEqual(self.konto_uslugi((0, "MainPID=4321\nUser=root\n"))[0][0], "UWAGA")
        self.assertEqual(self.konto_uslugi((0, "MainPID=4321\nUser=danaco-diagnostic-service\n")), [("OK", "Usługa danaco-diagnostic.service działa na koncie danaco-diagnostic-service.")])

    def test_usluga_niedzialajaca_albo_bez_systemctl_to_uwaga(self) -> None:
        self.assertIn("nie działa", self.konto_uslugi((0, "MainPID=0\nUser=\n"))[0][1])
        self.assertEqual(self.konto_uslugi((1, "Unit danaco-diagnostic.service could not be found."))[0][0], "UWAGA")
        brak = self.konto_uslugi(BladPolecenia("Brak programu systemctl."))
        self.assertEqual(brak[0][0], "UWAGA")
        self.assertIn("Nie udało się sprawdzić konta usługi", brak[0][1])


class TestSamokontroliAsystenta(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.enterContext(srodowisko.udawaj_root())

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
        return sprawdzenie._asystent(ustawienia_probne(self.katalog, asystent=dane))

    def test_poprawna_instalacja(self) -> None:
        with mock.patch.object(sprawdzenie.pwd, "getpwnam", return_value=SimpleNamespace(pw_uid=1001, pw_dir=str(self.katalog / "dom"))):
            wyniki = self.wyniki()
        self.assertEqual({poziom for poziom, _ in wyniki}, {"OK"}, wyniki)

    def test_brak_konfiguracji_ssh_konta_to_uwaga(self) -> None:
        with mock.patch.object(sprawdzenie.pwd, "getpwnam", return_value=SimpleNamespace(pw_uid=1001, pw_dir=str(self.katalog / "pusty-dom"))):
            wyniki = self.wyniki()
        self.assertTrue(any(p == "UWAGA" and "konfiguracji" in t.lower() or p == "UWAGA" and "nie ma" in t for p, t in wyniki), wyniki)

    def test_brak_konta_programu_i_kont_claude(self) -> None:
        wyniki = self.wyniki(uzytkownik="konto-ktorego-nie-ma", code_cli=str(self.katalog / "brak"), tokeny=str(self.katalog / "pusty"))
        bledy = [t for poziom, t in wyniki if poziom == "BŁĄD"]
        self.assertTrue(any("Brak konta asystenta" in t for t in bledy), bledy)
        self.assertTrue(any("Polecenie miejsc Code CLI" in t for t in bledy), bledy)
        self.assertTrue(any("nie ma polecenia" in t for t in bledy), bledy)
        self.assertTrue(any("Brak kont Claude" in t for t in bledy), bledy)

    def test_miejsce_niezlozone_albo_z_innym_kontem_to_blad(self) -> None:
        with mock.patch.object(sprawdzenie.pwd, "getpwnam", return_value=SimpleNamespace(pw_uid=1001, pw_dir=str(self.katalog / "dom"))):
            self.assertIn(("OK", f"Miejsce Code CLI danaco-official/asystent: program {self.katalog / 'claude'}, model claude-opus-5-5, konto nobody."), self.wyniki())
            self.assertTrue(any(p == "BŁĄD" and "wskazuje konto nobody" in t for p, t in self.wyniki(uzytkownik="danaco-diagnostic-agent")))
            zapisz_mock_code_cli(self.katalog / "code-cli", None, kod=1, blad="danaco-code-cli: danaco-official/asystent: brak konfiguracji złożonej\n")
            self.assertTrue(any(p == "BŁĄD" and "brak konfiguracji złożonej" in t for p, t in self.wyniki()))

    def test_root_nie_moze_byc_kontem_asystenta(self) -> None:
        with mock.patch.object(sprawdzenie.pwd, "getpwnam", return_value=SimpleNamespace(pw_uid=0, pw_dir="/root")):
            self.assertTrue(any(p == "BŁĄD" and "to root" in t for p, t in self.wyniki()))

    def test_brak_programow_mowy_to_uwaga(self) -> None:
        wyniki = self.wyniki(mowa={"wlaczona": True, "piper": str(self.katalog / "brak-pipera")})
        self.assertTrue(any(p == "UWAGA" and "Piper" in t for p, t in wyniki), wyniki)

    def test_brak_klucza_google_i_ffmpeg_to_uwaga(self) -> None:
        wyniki = self.wyniki(mowa={"wlaczona": True, "google_klucz": str(self.katalog / "brak-klucza"), "ffmpeg": "ffmpeg-ktorego-nie-ma"})
        self.assertTrue(any(p == "UWAGA" and "klucza Google" in t for p, t in wyniki), wyniki)
        self.assertTrue(any(p == "UWAGA" and "ffmpeg" in t for p, t in wyniki), wyniki)

    def wyniki_ffmpeg_zdalnego(self, wynik: object) -> tuple[list[tuple[str, str]], mock.MagicMock]:
        sasiad = {"serwer": "danaco-nexus", "adresy": ["http://10.77.0.2:9180"], "ssh": "danaco-nexus", "ssh_konto": "danaco-official"}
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
        with mock.patch.object(sprawdzenie.subprocess, "run", **({"side_effect": wynik} if isinstance(wynik, Exception) else {"return_value": wynik})) as uruchom, \
                mock.patch.object(sprawdzenie.shutil, "which", return_value=None):
            return [w for w in sprawdzenie._asystent(u) if "ffmpeg" in w[1]], uruchom

    def test_ffmpeg_zdalny_jest_sprawdzany_na_sasiedzie_a_nie_lokalnie(self) -> None:
        wyniki, uruchom = self.wyniki_ffmpeg_zdalnego(subprocess.CompletedProcess([], 0, stdout=b"/x/ffmpeg\n", stderr=b""))
        self.assertEqual(wyniki, [("OK", "Jest ffmpeg na serwerze danaco-nexus (nagrania do Google).")])
        polecenie = uruchom.call_args.args[0]
        self.assertEqual(polecenie[:7], ["setpriv", "--reuid", "danaco-official", "--regid", "danaco-official", "--init-groups", "ssh"])
        self.assertEqual(polecenie[-2:], ["danaco-nexus", "command -v ffmpeg"])

    def wyniki_mowy_zdalnej(self, wynik: object, sasiedzi: list[dict] | None = None) -> tuple[list[tuple[str, str]], mock.MagicMock]:
        sasiad = {"serwer": "danaco-nexus", "adresy": ["http://10.77.0.2:9180"], "ssh": "danaco-nexus", "ssh_konto": "danaco-official"}
        mowa = {"mowa_serwer": "danaco-nexus", "python_rozpoznawania": "/n/python", "model_rozpoznawania": "/n/model", "piper": "/n/piper", "glos": "/n/g y.onnx"}
        u = ustawienia_probne(self.katalog, asystent={"mowa": mowa}, sasiedzi=[sasiad] if sasiedzi is None else sasiedzi)
        with mock.patch.object(mowa_zdalna.subprocess, "run", **({"side_effect": wynik} if isinstance(wynik, Exception) else {"return_value": wynik})) as uruchom:
            return sprawdzenie._programy_mowy(u), uruchom

    def test_programy_mowy_sa_sprawdzane_na_sasiedzie_jednym_poleceniem_a_nie_lokalnie(self) -> None:
        wyniki, uruchom = self.wyniki_mowy_zdalnej(subprocess.CompletedProcess([], 0, stdout=b"", stderr=b""))
        self.assertEqual([p for p, _ in wyniki], ["OK"] * 4)
        self.assertIn("na serwerze danaco-nexus: /n/python", wyniki[0][1])
        uruchom.assert_called_once()
        polecenie = uruchom.call_args.args[0]
        self.assertEqual(polecenie[:7], ["setpriv", "--reuid", "danaco-official", "--regid", "danaco-official", "--init-groups", "ssh"])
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
        wyniki = sprawdzenie._programy_mowy(u)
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
        return sprawdzenie._nasluch(Kontekst(u, wykonawca=lambda argv, czas_s: (0, wyjscie_ss)), u)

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
