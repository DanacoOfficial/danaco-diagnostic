"""Proces asystenta i jednostka systemd: polecenie miejsca Code CLI, katalog roboczy i prawa plików, instrukcja, plik stanu, konto asystenta oraz proces uruchamiany na koncie miejsca."""

import io
import json
import os
import pwd
import signal
import stat
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from danaco_diagnostic import asystent, asystent_miejsce, asystent_proces, asystent_zalaczniki, uprawnienia_uslugi
from danaco_diagnostic.asystent import skrot_stanu

from .podstawa import wznowienie, zapisz_mock_code_cli
from .test_asystent import KONTO_ASYSTENTA, KONTO_SSH, PodstawaAsystenta, ProcesProbny, TAJNE_PYTANIE, TOKEN_PROBNY_1, polecenie_miejsca, wiersz


class TestUruchomieniaProcesu(PodstawaAsystenta):
    """Uruchomienie procesu asystenta: polecenie miejsca Code CLI, jednostka systemd, instrukcja i plik stanu, konto asystenta, komunikaty o niepowodzeniu startu."""

    def test_polecenie_nie_zawiera_tresci_rozmowy_ani_tokenu(self) -> None:
        self.zdarzenia(ekran={"trasa": "#/serwer/danaco-nexus", "tytul": "Tytuł", "tekst": "Tekst widoku z unikalnym ciągiem 7731"}, glos=True)
        polecenie = self.uruchamiacz.polecenia[0]
        calosc = " ".join(polecenie)
        for ukryte in (TAJNE_PYTANIE, "unikalnym ciągiem 7731", TOKEN_PROBNY_1, "AAAAAAAAAA", "Tytuł"):
            self.assertNotIn(ukryte, calosc)
        for ukryte in self.uruchamiacz.srodowiska[0].values():
            self.assertNotIn("sk-ant", ukryte)
        self.assertEqual(polecenie[:3], ["systemd-run", "--quiet", "--pipe"])
        self.assertEqual(polecenie[-3:], ["/opt/program", "asystent", "-"])

    def test_tresc_i_token_ida_standardowym_wejsciem(self) -> None:
        self.zdarzenia(ekran={"trasa": "#/serwer/danaco-nexus", "tekst": "Tekst widoku z unikalnym ciągiem 7731"})
        wejscie = self.uruchamiacz.uzyte[0].stdin.getvalue().decode("utf-8").split("\n")
        parametry = json.loads(wejscie[0])
        self.assertEqual(wejscie[1], TOKEN_PROBNY_1)
        self.assertIn(TAJNE_PYTANIE, parametry["tresc"])
        self.assertIn("unikalnym ciągiem 7731", parametry["tresc"])
        self.assertIn("Serwer danaco-nexus", parametry["tresc"])
        self.assertNotIn(TOKEN_PROBNY_1, json.dumps(parametry))
        self.assertFalse(wznowienie(parametry))

    def test_jednostka_asystenta_dziala_jak_terminal_na_koncie_asystenta(self) -> None:
        self.zdarzenia()
        polecenie = self.uruchamiacz.polecenia[0]
        pary = {polecenie[i + 1] for i, s in enumerate(polecenie) if s == "-p"}
        self.assertIn(f"User={KONTO_ASYSTENTA}", pary)
        self.assertIn(f"WorkingDirectory={self.katalog / 'asystent'}", pary)
        self.assertIn(f"BindReadOnlyPaths={self.katalog_miejsca / 'polityka'}:/etc/claude-code", pary)
        self.assertFalse((self.u.katalog_danych_asystenta / "zarzadzane").exists())
        for wlasciwosc in ("NoNewPrivileges", "ProtectSystem", "PrivateTmp", "CapabilityBoundingSet", "InaccessiblePaths", "ReadWritePaths", "SupplementaryGroups"):
            self.assertFalse([p for p in pary if p.startswith(wlasciwosc)], wlasciwosc)
        self.assertFalse([s for s in polecenie if s.startswith(("--uid", "--gid"))])
        self.assertIn(f"--unit=danaco-diagnostic-asystent-{self.u.port}", polecenie)
        self.assertIn("--setenv=LANG=pl_PL.UTF-8", polecenie)
        self.assertIn("--setenv=SHELL=/bin/bash", polecenie, "ProxyCommand ssh działa mimo powłoki nologin konta asystenta")
        self.assertTrue({"RuntimeMaxSec=930", "MemoryMax=4G", "TasksMax=1024", "TimeoutStopSec=10"} <= pary)
        self.assertEqual(len([p for p in pary if p.startswith("RuntimeMaxSec=")]), 1)
        self.assertEqual(polecenie[-8:], ["/bin/bash", "-l", "-c", 'exec "$@"', "danaco-asystent", "/opt/program", "asystent", "-"])

    def test_wlasciwosci_jednostki_miejsca_maja_pierwszenstwo_przed_domyslnymi_uslugi(self) -> None:
        polecenie = polecenie_miejsca(self.katalog_miejsca, self.claude)
        polecenie["jednostka"] = [f"User={KONTO_ASYSTENTA}", "MemoryMax=8G", "ProtectHome=read-only"]
        zapisz_mock_code_cli(self.mock_code_cli, polecenie)
        self.zdarzenia()
        polecenie_systemd = self.uruchamiacz.polecenia[0]
        pary = [polecenie_systemd[i + 1] for i, s in enumerate(polecenie_systemd) if s == "-p"]
        self.assertIn("MemoryMax=8G", pary)
        self.assertNotIn("MemoryMax=4G", pary)
        self.assertIn("ProtectHome=read-only", pary)
        self.assertIn(f"RuntimeMaxSec={asystent.LIMIT_CZASU_DOMYSLNY_S + asystent.ZAPAS_ZATRZYMANIA_S}", pary)
        self.assertEqual(pary[-2:], [f"WorkingDirectory={self.katalog / 'asystent'}", "TimeoutStopSec=10"])

    def test_pliki_robocze_instrukcja_stan_i_ustawienia(self) -> None:
        self.zdarzenia(glos=True)
        katalog = self.katalog / "asystent"
        stan = (katalog / "stan.json").read_text(encoding="utf-8")
        self.assertNotIn("TAJNEHASLO123", stan)
        self.assertNotIn("sekretnytokenxyz", stan)
        self.assertEqual(json.loads(stan)["serwery"]["danaco-nexus"]["dyski"][0]["punkt"], "/")
        self.assertIn("restart-uslugi", (katalog / "instrukcja.txt").read_text(encoding="utf-8"))
        self.assertNotIn("Rozmowa głosowa", (katalog / "instrukcja.txt").read_text(encoding="utf-8"))
        parametry = json.loads(self.uruchamiacz.uzyte[0].stdin.getvalue().split(b"\n")[0])
        argumenty = parametry["argumenty"]
        self.assertEqual(argumenty[argumenty.index("--settings") + 1], str(self.katalog_miejsca / "ustawienia.json"))
        self.assertEqual(argumenty[argumenty.index("--system-prompt-file") + 1], str(katalog / "instrukcja.txt"))
        self.assertEqual(argumenty[argumenty.index("--mcp-config") + 1], str(self.katalog_miejsca / "mcp.json"))
        konfiguracja = str(self.u.katalog_danych_asystenta / "konfiguracja")
        self.assertEqual((parametry["konfiguracja"], parametry["zmienne"]["CLAUDE_CONFIG_DIR"]), (konfiguracja, konfiguracja))
        self.assertEqual(parametry["zmienne"]["CLAUDE_CODE_PROJECT_DIR_NAME"], "diagnostic-asystent")
        self.assertFalse((katalog / "mcp.json").exists())
        self.assertFalse((katalog / asystent.DAWNY_PLIK_USTAWIEN_CLI).exists())
        self.assertEqual(oct((katalog / "stan.json").stat().st_mode & 0o777), "0o640")

    def test_polecenie_procesu_to_polecenie_miejsca_z_instrukcja_i_sesja_programu(self) -> None:
        self.zdarzenia()
        miejsce = polecenie_miejsca(self.katalog_miejsca, self.claude)
        parametry = json.loads(self.uruchamiacz.uzyte[0].stdin.getvalue().split(b"\n")[0])
        argumenty = parametry["argumenty"]
        self.assertEqual(parametry["program"], str(self.claude))
        self.assertEqual(argumenty[:len(miejsce["argumenty"])], miejsce["argumenty"])
        self.assertEqual(argumenty[len(miejsce["argumenty"]):-1], ["--system-prompt-file", str(self.katalog / "asystent" / "instrukcja.txt"), "--session-id"])
        self.assertEqual(asystent_proces.polecenie_claude(parametry), [str(self.claude), *argumenty])
        self.assertEqual({k: v for k, v in parametry["zmienne"].items() if k != "CLAUDE_CONFIG_DIR"},
                         {k: v for k, v in miejsce["zmienne"].items() if k != "CLAUDE_CONFIG_DIR"})
        self.assertEqual((self.mock_code_cli / "wywolania.txt").read_text(encoding="utf-8"), "command danaco-official/asystent\n")

    def test_instrukcja_miejsca_zastepuje_a_instrukcja_programu_jest_dopisana(self) -> None:
        miejsce = polecenie_miejsca(self.katalog_miejsca, self.claude)
        plik_miejsca = str(self.katalog_miejsca / "instrukcja.txt")
        zapisz_mock_code_cli(self.mock_code_cli, {**miejsce, "argumenty": [*miejsce["argumenty"][:2], "--system-prompt-file", plik_miejsca, *miejsce["argumenty"][2:]]})
        self.zdarzenia()
        argumenty = json.loads(self.uruchamiacz.uzyte[0].stdin.getvalue().split(b"\n")[0])["argumenty"]
        self.assertEqual(argumenty.count("--system-prompt-file"), 1)
        self.assertEqual(argumenty[argumenty.index("--system-prompt-file") + 1], plik_miejsca)
        self.assertEqual(argumenty[argumenty.index("--append-system-prompt-file") + 1], str(self.katalog / "asystent" / "instrukcja.txt"))
        self.assertEqual(argumenty[:len(miejsce["argumenty"])], miejsce["argumenty"])

    def test_miejsce_z_ustawien_wskazuje_polecenie(self) -> None:
        self.u = self.ustawienia(miejsce="diagnostic/asystent-proba")
        self.zdarzenia()
        self.assertEqual((self.mock_code_cli / "wywolania.txt").read_text(encoding="utf-8"), "command diagnostic/asystent-proba\n")

    def test_instrukcja_zapisana_z_dawna_nazwa_serwera_mcp_podaje_biezaca(self) -> None:
        plik = self.u.katalog_danych_asystenta / "instrukcja.txt"
        plik.parent.mkdir(parents=True, exist_ok=True)
        plik.write_text("Masz serwer MCP `danaco-programy` z katalogiem.\n", encoding="utf-8")
        tresc = asystent.instrukcja(Path("/x/stan.json"), self.u)
        self.assertIn("serwer MCP `danaco-programs` z katalogiem", tresc)
        self.assertNotIn("danaco-programy", tresc)

    def test_jednostka_bez_katalogu_roboczego_mowi_stronie_co_sie_stalo(self) -> None:
        # Objaw z 14.10: rozmowa głosowa „nie działała”, a strona mówiła tylko „spróbuj jeszcze raz” — mowa była rozpoznana, proces nie wystartował.
        self.uruchamiacz.procesy = [ProcesProbny([], kod=200)]
        blad = next(z for z in self.zdarzenia() if z.get("typ") == "blad")
        self.assertEqual(blad["kod"], "asystent-nie-wystartowal")
        self.assertIn("katalogu roboczego", blad["komunikat"])
        self.assertIn("Diagnoza", blad["komunikat"])
        # Komunikat dla właściciela bez nazw właściwości systemd i bez odsyłania do „administratora” (właściciel jest jedynym użytkownikiem).
        self.assertNotIn("WorkingDirectory", blad["komunikat"])
        self.assertNotIn("administrator", blad["komunikat"])

    def test_wyczerpany_limit_krokow_ma_osobny_komunikat_z_limitem_miejsca(self) -> None:
        self.uruchamiacz.procesy = [ProcesProbny([wiersz(type="system", subtype="init", session_id="s"), wiersz(type="result", subtype="error_max_turns", is_error=True, num_turns=40, result="")])]
        blad = next(z for z in self.zdarzenia() if z.get("typ") == "blad")
        self.assertEqual(blad["kod"], "blad-asystenta")
        self.assertEqual(blad["komunikat"], "Asystent wyczerpał limit kroków (40). Zadaj węższe pytanie albo podnieś limit w miejscu Code CLI.")
        self.assertIn("error_max_turns", next(t for _, t in self.wpisy if "odpowiedź nieudana" in t))

    def test_jednostka_bez_wejscia_do_katalogu_roboczego_ma_w_dzienniku_opis_kodu_200(self) -> None:
        self.uruchamiacz.procesy = [ProcesProbny([], kod=200)]
        self.zdarzenia()
        wpis = next(t for _, t in self.wpisy if "odpowiedź nieudana" in t)
        self.assertIn("kod=200", wpis)
        self.assertIn("katalogu roboczego", wpis)
        self.assertIn("(WorkingDirectory)", wpis)

    def test_nieudana_odpowiedz_podaje_w_dzienniku_kod_i_powod(self) -> None:
        proces = ProcesProbny([wiersz(danaco="stderr", tekst="Error: cos poszlo nie tak token=sekretABCDEF99")], kod=3)
        proces.stderr = io.StringIO("Failed to start transient service: unit exited\n")
        self.uruchamiacz.procesy = [proces]
        self.zdarzenia()
        wpis = next(t for _, t in self.wpisy if "odpowiedź nieudana" in t)
        self.assertIn("kod=3", wpis)
        self.assertIn("cos poszlo nie tak", wpis)
        self.assertIn("Failed to start transient service", wpis)
        self.assertNotIn("sekretABCDEF99", wpis)

    def test_brak_zlozonego_miejsca_to_czytelny_blad_bez_uruchomienia(self) -> None:
        zapisz_mock_code_cli(self.mock_code_cli, None, kod=1, blad="danaco-code-cli: danaco-official/asystent: brak konfiguracji złożonej (danaco-code-cli render danaco-official/asystent)\n")
        zdarzenia = self.zdarzenia()
        self.assertEqual([z["typ"] for z in zdarzenia], ["start", "blad"])
        self.assertEqual(zdarzenia[-1]["kod"], "konfiguracja-asystenta")
        self.assertIn("miejsce danaco-official/asystent", zdarzenia[-1]["komunikat"])
        self.assertIn("brak konfiguracji złożonej (danaco-code-cli render danaco-official/asystent)", zdarzenia[-1]["komunikat"])
        self.assertNotIn("danaco-code-cli: diagnostic", zdarzenia[-1]["komunikat"])
        self.assertEqual(self.uruchamiacz.polecenia, [])
        self.assertIn("konfiguracja Code CLI niedostępna", "\n".join(t for _, t in self.wpisy))
        self.assertEqual(self.asystent.historia(zdarzenia[0]["rozmowa"])[-1]["blad"], zdarzenia[-1]["komunikat"])

    def test_niepoprawne_polecenie_miejsca_to_blad_bez_uruchomienia(self) -> None:
        poprawne = polecenie_miejsca(self.katalog_miejsca, self.claude)
        przypadki = {
            "instrukcja względna": {**poprawne, "argumenty": [*poprawne["argumenty"], "--system-prompt-file", "instrukcja.txt"]},
            "instrukcja dwa razy": {**poprawne, "argumenty": [*poprawne["argumenty"], "--system-prompt-file", "/x/a.txt", "--system-prompt-file", "/x/b.txt"]},
            "instrukcja wprost": {**poprawne, "argumenty": [*poprawne["argumenty"], "--system-prompt", "tekst"]},
            "zmienne bez wartości": {**poprawne, "zmienne": {**poprawne["zmienne"], "DANACO_INNE": "<do uzupełnienia>"}},
            "brak programu": {**poprawne, "program": str(self.katalog / "brak-claude")},
            "brak konta": {**poprawne, "jednostka": ["RuntimeMaxSec=930"]},
            "inne konto": {**poprawne, "jednostka": ["User=danaco-agent", "RuntimeMaxSec=930"]},
            "brak ustawień": {**poprawne, "argumenty": [a for a in poprawne["argumenty"] if a != "--settings" and not a.endswith("ustawienia.json")]},
            "zła właściwość": {**poprawne, "jednostka": [f"User={KONTO_ASYSTENTA}", "--uid=0"]},
            "program względny": {**poprawne, "program": "claude"},
        }
        for opis, polecenie in przypadki.items():
            with self.subTest(opis):
                zapisz_mock_code_cli(self.mock_code_cli, polecenie)
                self.uruchamiacz.polecenia.clear()
                zdarzenia = self.zdarzenia()
                self.assertEqual((zdarzenia[-1]["typ"], zdarzenia[-1]["kod"]), ("blad", "konfiguracja-asystenta"))
                self.assertEqual(self.uruchamiacz.polecenia, [])
        (self.mock_code_cli / "wynik.json").write_text("nie json", encoding="utf-8")
        self.assertIn("poprawnym JSON", self.zdarzenia()[-1]["komunikat"])

    def test_brak_polecenia_code_cli(self) -> None:
        with self.assertRaises(asystent_miejsce.BladMiejsca) as blad:
            asystent_miejsce.wczytaj(self.katalog / "brak-code-cli", "diagnostic/asystent")
        self.assertIn("nie ma polecenia", blad.exception.komunikat)
        self.assertEqual(blad.exception.szczegol, f"brak polecenia {self.katalog / 'brak-code-cli'}")

    def test_wartosci_z_polecenia_miejsca(self) -> None:
        miejsce = asystent_miejsce.wczytaj(self.code_cli, "diagnostic/asystent")
        self.assertEqual((miejsce.model, miejsce.wysilek, miejsce.maks_krokow, miejsce.konto, miejsce.limit_czasu_s, miejsce.nazwa_projektu),
                         ("claude-opus-5-5", "medium", 40, KONTO_ASYSTENTA, 900, "diagnostic-asystent"))
        self.assertEqual(miejsce.zmienne_uruchomienia(Path("/k"))["CLAUDE_CONFIG_DIR"], "/k")

    def test_konfiguracja_claude_jest_prywatna_a_dawny_projekt_przechodzi_pod_nazwe_z_miejsca(self) -> None:
        miejsce = asystent_miejsce.wczytaj(self.code_cli, "diagnostic/asystent")
        dawny = self.u.katalog_danych_asystenta / "konfiguracja" / "projects" / "asystent"
        dawny.mkdir(parents=True)
        (dawny / "s.jsonl").write_text("{}", encoding="utf-8")
        konfiguracja = self.asystent.przygotuj_dane(self.u, miejsce)
        self.assertEqual(oct(konfiguracja.stat().st_mode & 0o777), "0o700")
        self.assertFalse(dawny.exists())
        self.assertTrue((konfiguracja / "projects" / "diagnostic-asystent" / "s.jsonl").is_file())
        dawny.mkdir()
        self.asystent.przygotuj_dane(self.u, miejsce)
        self.assertTrue(dawny.is_dir())
        self.assertTrue((konfiguracja / "projects" / "diagnostic-asystent" / "s.jsonl").is_file())

    def test_dawny_projekt_za_dowiazaniem_nie_jest_przenoszony(self) -> None:
        miejsce = asystent_miejsce.wczytaj(self.code_cli, "diagnostic/asystent")
        poza = self.katalog / "poza"
        (poza / "asystent").mkdir(parents=True)
        konfiguracja = self.u.katalog_danych_asystenta / "konfiguracja"
        konfiguracja.mkdir(parents=True)
        (konfiguracja / "projects").symlink_to(poza)
        self.asystent.przygotuj_dane(self.u, miejsce)
        self.assertTrue((poza / "asystent").is_dir())
        self.assertFalse((poza / "diagnostic-asystent").exists())

    def test_instrukcja_jest_plikiem_wlasciciela_czytanym_przy_kazdej_rozmowie(self) -> None:
        plik = self.u.katalog_danych_asystenta / "instrukcja.txt"
        domyslna = (asystent.ZASOBY_ASYSTENTA / "instrukcja.txt").read_text(encoding="utf-8")
        self.assertFalse(plik.exists())
        asystent.instrukcja(Path("/x/stan.json"), self.u)
        self.assertEqual(plik.read_text(encoding="utf-8"), domyslna)
        self.assertEqual(oct(plik.stat().st_mode & 0o777), "0o644")
        plik.write_text("Mów bardzo szczegółowo. Konto {konto}. Stan: {plik_stanu}.\n__SYSTEM_PROMPT_DYNAMIC_BOUNDARY__\n{lista_napraw}\n", encoding="utf-8")
        tresc = asystent.instrukcja(Path("/x/stan.json"), self.u)
        self.assertTrue(tresc.startswith(f"Mów bardzo szczegółowo. Konto {KONTO_ASYSTENTA}. Stan: /x/stan.json."))
        self.assertIn("restart-uslugi", tresc)
        self.assertNotIn("{konto}", tresc)
        plik.write_text("  \n", encoding="utf-8")
        self.assertIn("Jesteś asystentem w programie diagnostyki", asystent.instrukcja(Path("/x/stan.json"), self.u))

    def test_konto_asystenta_wynika_z_ustawien_a_nie_jest_zaszyte(self) -> None:
        self.u = self.ustawienia(uzytkownik="asystent-konto")
        zapisz_mock_code_cli(self.mock_code_cli, polecenie_miejsca(self.katalog_miejsca, self.claude, konto="asystent-konto"))
        tresc = asystent.instrukcja(Path("/x/stan.json"), self.u)
        self.assertTrue("na koncie `asystent-konto`" in tresc)
        zrodlo_modulow = "".join(p.read_text(encoding="utf-8") for p in (Path(asystent.__file__), Path(asystent_proces.__file__), Path(asystent_miejsce.__file__)))
        for zaszyte in ("admin", KONTO_ASYSTENTA):  # ani konto, którego już nie ma, ani konto z danych próbnych nie mogą być zapisane w kodzie
            self.assertFalse(f"`{zaszyte}`" in tresc, zaszyte)
            self.assertFalse(f'"{zaszyte}"' in zrodlo_modulow or f"/danaco-users/{zaszyte}" in zrodlo_modulow, zaszyte)
        self.zdarzenia()
        self.assertIn("User=asystent-konto", self.uruchamiacz.polecenia[0])

    def test_konto_miejsca_inne_niz_w_ustawieniach_to_blad(self) -> None:
        self.u = self.ustawienia(uzytkownik="asystent-konto")
        zdarzenia = self.zdarzenia()
        self.assertEqual((zdarzenia[-1]["typ"], zdarzenia[-1]["kod"]), ("blad", "konfiguracja-asystenta"))
        self.assertIn(f"koncie {KONTO_ASYSTENTA}", zdarzenia[-1]["komunikat"])
        self.assertEqual(self.uruchamiacz.polecenia, [])

    def test_plik_stanu_po_zasloniesciu_sekretow_jest_poprawnym_json(self) -> None:
        self.stan["serwery"]["danaco-nexus"]["konfiguracja"] = {"klucz": "AbCdEf0123456789AbCdEf0123456789AbCdEf01", "haslo_poczty": "tajne", "uzytkownik": KONTO_SSH, "lista": ["token=abc123456", 7, None, True]}
        self.zdarzenia()
        stan = json.loads((self.katalog / "asystent" / "stan.json").read_text(encoding="utf-8"))
        konfiguracja = stan["serwery"]["danaco-nexus"]["konfiguracja"]
        self.assertEqual(konfiguracja["klucz"], "•••")
        self.assertEqual(konfiguracja["haslo_poczty"], "•••")
        self.assertEqual(konfiguracja["uzytkownik"], KONTO_SSH)
        self.assertEqual(konfiguracja["lista"], ["token=•••", 7, None, True])

    def test_uszkodzony_stan_jest_nadal_zaslaniany_jako_tekst(self) -> None:
        self.asystent._stan_json = lambda: b'{"a": "password=TAJNE12345", '
        self.zdarzenia()
        tresc = (self.katalog / "asystent" / "stan.json").read_text(encoding="utf-8")
        self.assertNotIn("TAJNE12345", tresc)

    def test_skrot_stanu_wedlug_trasy(self) -> None:
        skrot = skrot_stanu(self.stan, "#/serwer/danaco-nexus/uslugi")
        self.assertIn("alarm [krytyczny] kopie", skrot)
        self.assertIn("a.service", skrot)
        self.assertNotIn("TAJNEHASLO123", skrot)
        ogolny = skrot_stanu(self.stan, "#/")
        self.assertIn("danaco-server: brak łączności", ogolny)
        self.assertIn("Stan serwerów nie jest jeszcze dostępny", skrot_stanu({}, "#/"))

    def test_brak_systemd_run_daje_blad_a_nie_wyjatek(self) -> None:
        def zepsuty(*_: Any, **__: Any) -> None:
            raise FileNotFoundError(2, "Nie ma takiego pliku")
        self.asystent._uruchom = zepsuty
        zdarzenia = self.zdarzenia()
        self.assertEqual((zdarzenia[-1]["typ"], zdarzenia[-1]["kod"]), ("blad", "blad-asystenta"))
        self.assertFalse(self.asystent.widok_stanu()["aktywny"])


class TestPlikowRoboczych(PodstawaAsystenta):
    """Katalog roboczy, pliki `stan.json` i `instrukcja.txt` oraz załączniki: właściciel i grupa konta asystenta."""

    @staticmethod
    def konto_probne() -> pwd.struct_passwd:
        return pwd.struct_passwd((KONTO_ASYSTENTA, "x", 4321, 8765, "", "/nonexistent", "/usr/sbin/nologin"))

    def test_plik_roboczy_podmieniony_na_dowiazanie_nie_zmienia_wlasciciela_wskazanego_pliku(self) -> None:
        katalog = self.katalog / "asystent"
        katalog.mkdir()
        plik, cudzy = katalog / "stan.json", self.katalog / "cudzy-plik"
        cudzy.write_text("cudzy", encoding="utf-8")
        zmiany: list[tuple[int, int, bool]] = []

        def fchown(deskryptor: int, uid: int, gid: int) -> None:
            # Konto asystenta (właściciel katalogu) podmienia wpis na dowiązanie do cudzego pliku między otwarciem a zmianą właściciela.
            plik.unlink()
            plik.symlink_to(cudzy)
            zmiany.append((uid, gid, stat.S_ISREG(os.fstat(deskryptor).st_mode)))

        with mock.patch.object(asystent, "moze_zmieniac_wlasciciela", return_value=True), mock.patch.object(asystent.pwd, "getpwnam", return_value=self.konto_probne()), \
                mock.patch.object(os, "fchown", side_effect=fchown), mock.patch.object(os, "chown", side_effect=AssertionError("zmiana właściciela po ścieżce")):
            self.asystent._zapisz(plik, '{"a": 1}', KONTO_ASYSTENTA, 0o640)
        self.assertEqual(zmiany, [(0, 8765, True)])
        self.assertEqual(cudzy.read_text(encoding="utf-8"), "cudzy")
        self.assertTrue(plik.is_symlink())

    def test_wpisy_innego_konta_sa_przejmowane_raz_po_starcie_dla_katalogu_i_konta(self) -> None:
        katalog = self.katalog / "asystent"
        konta = {KONTO_ASYSTENTA: self.konto_probne(), "inne-konto": pwd.struct_passwd(("inne-konto", "x", 5555, 6666, "", "/nonexistent", "/usr/sbin/nologin"))}
        with mock.patch.object(asystent, "moze_zmieniac_wlasciciela", return_value=True), mock.patch.object(asystent.pwd, "getpwnam", side_effect=konta.__getitem__), \
                mock.patch.object(os, "fchown"), mock.patch.object(asystent, "przejmij_pozostalosci") as przejmij:
            for _ in range(3):
                self.asystent.przygotuj_katalog(katalog, KONTO_ASYSTENTA)
            self.assertEqual(przejmij.call_args_list, [mock.call(katalog, 4321, 8765)])
            self.asystent.przygotuj_katalog(katalog, "inne-konto")
            self.assertEqual(przejmij.call_args_list[-1], mock.call(katalog, 5555, 6666))
            self.assertEqual(len(przejmij.call_args_list), 2)

    def test_katalog_roboczy_dostaje_wlasciciela_przez_deskryptor_a_dowiazanie_to_odmowa(self) -> None:
        katalog = self.katalog / "asystent"
        zmiany: list[tuple[int, int, bool]] = []
        with mock.patch.object(asystent, "moze_zmieniac_wlasciciela", return_value=True), mock.patch.object(asystent.pwd, "getpwnam", return_value=self.konto_probne()), \
                mock.patch.object(os, "fchown", side_effect=lambda d, uid, gid: zmiany.append((uid, gid, stat.S_ISDIR(os.fstat(d).st_mode)))), \
                mock.patch.object(os, "chown", side_effect=AssertionError("zmiana właściciela po ścieżce")):
            self.assertEqual(self.asystent.przygotuj_katalog(katalog, KONTO_ASYSTENTA), katalog)
        self.assertEqual(zmiany, [(4321, 8765, True)])
        self.assertEqual(oct(katalog.stat().st_mode & 0o777), "0o750")
        katalog.rmdir()
        katalog.symlink_to(self.katalog)
        with self.assertRaises(OSError):
            self.asystent.przygotuj_katalog(katalog, KONTO_ASYSTENTA)

    @unittest.skipUnless(uprawnienia_uslugi.moze_zmieniac_wlasciciela(), "zmiana właściciela plików wymaga roota albo CAP_CHOWN")
    def test_pliki_robocze_dostaja_konto_i_grupe_asystenta_na_istniejacym_koncie(self) -> None:
        # Jedyny test, który naprawdę zmienia właściciela: konto asystenta to konto, na którym działają testy (istnieje na każdej maszynie).
        konto = pwd.getpwuid(os.getuid())
        zapisz_mock_code_cli(self.mock_code_cli, polecenie_miejsca(self.katalog_miejsca, self.claude, konto=konto.pw_name))
        self.u = self.ustawienia(uzytkownik=konto.pw_name)
        with mock.patch.object(asystent, "moze_zmieniac_wlasciciela", return_value=True), mock.patch.object(asystent_zalaczniki, "moze_zmieniac_wlasciciela", return_value=True):
            zdarzenia = self.zdarzenia()
            zalacznik = self.asystent.dodaj_zalacznik(None, "dziennik.log", b"wiersz\n")
        self.assertEqual(zdarzenia[-1]["typ"], "koniec")
        katalog = self.katalog / "asystent"
        self.assertEqual((katalog.stat().st_uid, katalog.stat().st_gid, oct(katalog.stat().st_mode & 0o777)), (konto.pw_uid, konto.pw_gid, "0o750"))
        for nazwa in ("stan.json", "instrukcja.txt"):
            st = (katalog / nazwa).stat()
            self.assertEqual((st.st_uid, st.st_gid, oct(st.st_mode & 0o777)), (0, konto.pw_gid, "0o640"), nazwa)
        plik = katalog / "zalaczniki" / zalacznik["rozmowa"] / zalacznik["nazwa"]
        self.assertEqual((plik.stat().st_uid, plik.stat().st_gid), (0, konto.pw_gid))
        self.assertEqual((plik.parent.stat().st_uid, plik.parent.stat().st_gid, oct(plik.parent.stat().st_mode & 0o777)), (0, konto.pw_gid, "0o750"))


class TestPozostalosciKonta(unittest.TestCase):
    def test_wpisy_innego_konta_przechodza_na_konto_asystenta_a_rootowe_zostaja(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            korzen = Path(tmp)
            (korzen / "dom").mkdir()
            (korzen / "claude" / "sesje").mkdir(parents=True)
            (korzen / "claude" / "sesje" / "rozmowa.jsonl").write_text("{}", encoding="utf-8")
            (korzen / "instrukcja.txt").write_text("x", encoding="utf-8")
            wlasciciele = {"dom": 998, "claude": 998, "sesje": 998, "rozmowa.jsonl": 998, "instrukcja.txt": 0}
            prawdziwy_lstat = asystent.os.lstat

            def lstat(sciezka: Any) -> Any:
                wynik = prawdziwy_lstat(sciezka)
                uid = wlasciciele.get(Path(sciezka).name)
                return wynik if uid is None else os.stat_result((*wynik[:4], uid, *wynik[5:]))

            zmienione: list[str] = []
            with mock.patch.object(asystent.os, "lstat", lstat), \
                    mock.patch.object(asystent.os, "lchown", lambda sciezka, uid, gid: zmienione.append(Path(sciezka).name)):
                asystent.przejmij_pozostalosci(korzen, 1001, 1001)
            self.assertEqual(sorted(zmienione), ["claude", "dom", "rozmowa.jsonl", "sesje"])


class TestProcesuAsystenta(unittest.TestCase):
    def parametry(self, katalog: Path, **zmiany: Any) -> dict[str, Any]:
        dane = {"katalog_roboczy": str(katalog), "konfiguracja": str(katalog / "konfiguracja"), "program": "/opt/claude",
                "argumenty": ["-p", "--model", "claude-opus-5-5", "--tools", "Read,Bash", "--session-id", "11111111-2222-3333-4444-555555555555"],
                "zmienne": {"DISABLE_AUTOUPDATER": "1", "CLAUDE_CONFIG_DIR": str(katalog / "konfiguracja")}, "tresc": TAJNE_PYTANIE}
        dane.update(zmiany)
        return dane

    def test_polecenie_to_program_i_argumenty_od_uslugi_bez_tresci(self) -> None:
        parametry = self.parametry(Path("/x"))
        polecenie = asystent_proces.polecenie_claude(parametry)
        self.assertEqual(polecenie, ["/opt/claude", *parametry["argumenty"]])
        self.assertNotIn(TAJNE_PYTANIE, " ".join(polecenie))

    def test_srodowisko_dziedziczy_logowanie_konta_bez_tokenu_i_zmiennych_claude_rodzica(self) -> None:
        bazowe = {"PATH": "/danaco-nexus/danaco-programs/bin:/usr/bin", "HOME": f"/dom/{KONTO_ASYSTENTA}", "TMPDIR": "/cache/tmp", "CLAUDE_CODE_SESSION_ID": "obca", "ANTHROPIC_API_KEY": "x",
                  "CLAUDE_CODE_OAUTH_TOKEN": "t", "LC_ALL": "C", "AI_AGENT": "a"}
        zmienne = {"DISABLE_AUTOUPDATER": "1", "CLAUDE_CONFIG_DIR": "/c", "CLAUDE_CODE_PROJECT_DIR_NAME": "diagnostic-asystent"}
        srodowisko = asystent_proces.srodowisko_claude(7, zmienne, bazowe)
        self.assertEqual((srodowisko["HOME"], srodowisko["TMPDIR"], srodowisko["PATH"]), (f"/dom/{KONTO_ASYSTENTA}", "/cache/tmp", "/danaco-nexus/danaco-programs/bin:/usr/bin"))
        self.assertEqual(srodowisko["CLAUDE_CODE_OAUTH_TOKEN_FILE_DESCRIPTOR"], "7")
        self.assertEqual((srodowisko["CLAUDE_CONFIG_DIR"], srodowisko["CLAUDE_CODE_PROJECT_DIR_NAME"]), ("/c", "diagnostic-asystent"))
        self.assertNotIn("CLAUDE_CODE_OAUTH_TOKEN", srodowisko)
        self.assertNotIn("CLAUDE_CODE_SESSION_ID", srodowisko)
        self.assertNotIn("LC_ALL", srodowisko)
        self.assertFalse([k for k in srodowisko if k.startswith(("ANTHROPIC", "AI_AGENT"))])
        self.assertEqual((srodowisko["DISABLE_AUTOUPDATER"], srodowisko["LANG"], srodowisko["NO_COLOR"]), ("1", "pl_PL.UTF-8", "1"))

    def test_asystent_nie_dziedziczy_konfiguracji_serwera_claude_code(self) -> None:
        srodowisko = asystent_proces.srodowisko_claude(3, {"CLAUDE_CONFIG_DIR": "/c"}, {"DANACO_WORK_STATE": "x", "CLAUDE_CONFIG_DIR": "/obce", "CLAUDE_CODE_PROJECT_DIR_NAME": "obcy"})
        self.assertEqual(srodowisko["CLAUDE_CONFIG_DIR"], "/c")
        self.assertNotIn("CLAUDE_CODE_PROJECT_DIR_NAME", srodowisko)
        self.assertNotIn("DANACO_CATALOG", srodowisko)
        self.assertNotIn("DANACO_SESSION_SKIP", srodowisko)

    def test_uruchomienie_przekazuje_token_potokiem_a_pytanie_wejsciem(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            katalog = Path(tmp)
            odczytane: dict[str, Any] = {}

            def uruchamiacz(polecenie: list[str], **opcje: Any) -> Any:
                import os
                deskryptor = int(opcje["env"]["CLAUDE_CODE_OAUTH_TOKEN_FILE_DESCRIPTOR"])
                odczytane["token"] = os.read(deskryptor, 1000).decode().strip()
                odczytane["polecenie"] = polecenie
                odczytane["fd_przekazany"] = opcje["pass_fds"]
                odczytane["srodowisko"] = opcje["env"]
                proces = mock.MagicMock()
                proces.stdin = io.StringIO()
                proces.stdin.close = lambda: None
                proces.stdout = iter(['{"type":"result"}\n', "bez nowej linii"])
                proces.stderr = io.StringIO("uwaga stderr")
                proces.wait.return_value = 0
                odczytane["stdin"] = proces.stdin
                return proces

            wyjscie = io.StringIO()
            kod = asystent_proces.uruchom(self.parametry(katalog), TOKEN_PROBNY_1, wyjscie, uruchamiacz)
            self.assertTrue((katalog / "konfiguracja").is_dir())
        self.assertEqual(kod, 0)
        self.assertEqual(odczytane["srodowisko"]["DISABLE_AUTOUPDATER"], "1")
        self.assertEqual(odczytane["srodowisko"]["CLAUDE_CONFIG_DIR"], str(katalog / "konfiguracja"))
        self.assertEqual(odczytane["polecenie"], ["/opt/claude", "-p", "--model", "claude-opus-5-5", "--tools", "Read,Bash", "--session-id", "11111111-2222-3333-4444-555555555555"])
        self.assertEqual(odczytane["token"], TOKEN_PROBNY_1)
        self.assertEqual(odczytane["stdin"].getvalue(), TAJNE_PYTANIE)
        self.assertNotIn(TOKEN_PROBNY_1, " ".join(odczytane["polecenie"]) + json.dumps(odczytane["srodowisko"]))
        wiersze = wyjscie.getvalue().splitlines()
        self.assertEqual(wiersze[0], '{"type":"result"}')
        self.assertEqual(wiersze[1], "bez nowej linii")
        self.assertEqual(json.loads(wiersze[2]), {"danaco": "stderr", "tekst": "uwaga stderr"})

    def test_brak_programu_claude_daje_zdarzenie_i_kod_bledu(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            def uruchamiacz(*_: Any, **__: Any) -> Any:
                raise FileNotFoundError(2, "Nie ma takiego pliku")
            wyjscie = io.StringIO()
            kod = asystent_proces.uruchom(self.parametry(Path(tmp)), TOKEN_PROBNY_1, wyjscie, uruchamiacz)
        self.assertEqual(kod, asystent_proces.KOD_BLAD_PARAMETROW)
        self.assertEqual(json.loads(wyjscie.getvalue())["danaco"], "nie-uruchomiono")

    def test_parametry_z_wejscia(self) -> None:
        for wejscie in (b"", b"nie json\ntoken\n", b"[1]\ntoken\n", b'{"program": "x"}\ntoken\n', json.dumps(self.parametry(Path("/x"))).encode() + b"\n",
                        json.dumps(self.parametry(Path("/x"), argumenty="-p")).encode() + b"\ntoken\n", json.dumps(self.parametry(Path("/x"), zmienne=[])).encode() + b"\ntoken\n"):
            wyjscie = io.StringIO()
            self.assertEqual(asystent_proces.main(io.BytesIO(wejscie), wyjscie), asystent_proces.KOD_BLAD_PARAMETROW, wejscie[:20])
            self.assertEqual(json.loads(wyjscie.getvalue()), {"danaco": "parametry-niepoprawne"})


class TestLimituCzasuMiejsca(unittest.TestCase):
    """`RuntimeMaxSec` jednostki miejsca w składni systemd: liczba sekund albo wartość z jednostką; inne zapisy to czytelny błąd, nie cichy brak limitu."""

    def polecenie(self, limit: str) -> dict[str, Any]:
        with tempfile.TemporaryDirectory() as tmp:
            dane = polecenie_miejsca(Path(tmp) / "miejsce", Path("/bin/true"))
        dane["jednostka"] = [f"User={KONTO_ASYSTENTA}", f"RuntimeMaxSec={limit}"]
        return dane

    def test_sekundy_minuty_godziny_i_milisekundy_sa_przeliczane_na_sekundy_bez_zapasu(self) -> None:
        for wartosc, oczekiwany in (("930", 900), ("15min", 870), ("1h", 3570), ("900000ms", 870), ("1h 30min", 5370), ("1h30min", 5370), ("30s", 0), ("2 min", 90)):
            with self.subTest(wartosc=wartosc):
                self.assertEqual(asystent_miejsce.z_danych(self.polecenie(wartosc), "diagnostic/asystent").limit_czasu_s, oczekiwany)
        self.assertEqual(asystent_miejsce.sekundy_z_czasu_systemd("1h 30min"), 5400)
        self.assertEqual(asystent_miejsce.sekundy_z_czasu_systemd("1500ms"), 1, "milisekundy są liczone dokładnie, bez błędu zaokrąglenia")

    def test_nieznany_zapis_limitu_to_czytelny_blad_miejsca(self) -> None:
        for wartosc in ("15 minut", "dużo", "infinity", "-5", "1,5h", "", "15 30", "1" * 10):
            with self.subTest(wartosc=wartosc), self.assertRaises(asystent_miejsce.BladMiejsca) as blad:
                asystent_miejsce.z_danych(self.polecenie(wartosc), "diagnostic/asystent")
            self.assertEqual(blad.exception.komunikat, "Limit czasu `RuntimeMaxSec` w pliku miejsca musi być liczbą sekund albo wartością z jednostką (np. `15min`).")
            self.assertIn("RuntimeMaxSec=", blad.exception.szczegol)
        bez_limitu = self.polecenie("930")
        bez_limitu["jednostka"] = [f"User={KONTO_ASYSTENTA}"]
        self.assertIsNone(asystent_miejsce.z_danych(bez_limitu, "diagnostic/asystent").limit_czasu_s)

    def test_dlugi_zly_zapis_limitu_nie_zawiesza_sprawdzania(self) -> None:
        # Wyrażenie z zagnieżdżonymi powtórzeniami potrzebowało na takim zapisie czasu rosnącego dwukrotnie z każdą cyfrą (zapis z pliku miejsca
        # sprawdza się przy każdym pytaniu). Alarm przerywa test, gdyby sprawdzanie wróciło do takiego wyrażenia, zamiast zawiesić cały przebieg.
        def przerwij(*_: Any) -> None:
            raise TimeoutError("zapis limitu jest sprawdzany zbyt długo")

        poprzedni = signal.signal(signal.SIGALRM, przerwij)
        signal.setitimer(signal.ITIMER_REAL, 5.0)
        try:
            for wartosc in ("1" * 60 + "!", "1" * 100_000 + "!", "1 " * 50_000 + "x", "9" * 5000):
                self.assertIsNone(asystent_miejsce.sekundy_z_czasu_systemd(wartosc))
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, poprzedni)


class TestWzoruWlasciwosciMiejsca(unittest.TestCase):
    def test_wartosc_ze_spacja_przechodzi_nowy_wiersz_nie(self) -> None:
        wzor = asystent_miejsce.WZOR_WLASCIWOSCI
        self.assertTrue(wzor.fullmatch("CapabilityBoundingSet=CAP_DAC_OVERRIDE CAP_CHOWN"))
        self.assertTrue(wzor.fullmatch("RuntimeMaxSec=930"))
        self.assertIsNone(wzor.fullmatch(f"User={KONTO_ASYSTENTA}\nExecStart=/bin/sh"))
        self.assertIsNone(wzor.fullmatch("RuntimeMaxSec=930\n"))
        self.assertIsNone(wzor.fullmatch(f"user={KONTO_ASYSTENTA}"))
