"""Czyste funkcje edytorów konfiguracji spoza katalogu miejsca: dozwolone ścieżki, treść z okna, kopia próbna z dowiązaniami, wykaz README, podstawa instrukcji,
a na prawdziwym repozytorium — historia zmian zakresów."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from danaco_diagnostic import config_instrukcje, config_mcp, config_nowe_miejsce, config_podagenci, config_polityka, config_proba, config_zakres, config_zapis, config_zasoby, dostepy_akcje
from danaco_diagnostic.domeny.konfiguracja_code_cli import historia_git
from danaco_diagnostic.domeny.konfiguracja_code_cli.zasoby import rejestr_rodzajow
from danaco_diagnostic.uwierzytelnianie import BladAkcji

from .podstawa import PrzypadekZKatalogiem, ustawienia_probne
from .pomoce_config import KONTO_AGENTA, KONTO_WLASCICIELA, git, zaufany_katalog_testu, zbuduj_repozytorium


class DozwoloneSciezki(unittest.TestCase):
    def test_instrukcja_tylko_w_katalogu_miejsca_i_jego_json(self) -> None:
        config_zakres.sprawdz_sciezke("instrukcja", "danaco-system-prompt-config/wlasciciel/admin-terminal/instrukcja.md")
        config_zakres.sprawdz_sciezke("instrukcja", "danaco-code-cli-config/danaco-wlasciciel-config/admin-terminal/instrukcja.json")
        for zla in ("danaco-server-config/rules/session-rules/danaco-server.md", "danaco-code-cli-config/danaco-wlasciciel-config/admin-terminal/profile.json",
                    "danaco-system-prompt-config/wlasciciel/../wspolne/x.md", "/etc/passwd"):
            with self.assertRaises(BladAkcji, msg=zla):
                config_zakres.sprawdz_sciezke("instrukcja", zla)

    def test_blok_zna_jawna_liste_zrodel(self) -> None:
        for dobra in ("danaco-system-prompt-config/common/podstawa-sesji-wlasciciela.md", "danaco-server-config/rules/session-rules/danaco-server.md", "danaco-server-config/rules/session-rules/danaco-nexus-source.md",
                      "danaco-code-cli-config/managed/danaco-nexus/danaco-official-instructions.md"):
            config_zakres.sprawdz_sciezke("blok", dobra)
        with self.assertRaises(BladAkcji):
            config_zakres.sprawdz_sciezke("blok", "danaco-server-config/rules/inny.md")

    def test_polityka_tylko_dla_dwoch_serwerow(self) -> None:
        config_zakres.sprawdz_sciezke("polityka-serwera", "danaco-code-cli-config/managed/danaco-server/managed-settings.json")
        with self.assertRaises(BladAkcji):
            config_zakres.sprawdz_sciezke("polityka-serwera", "danaco-code-cli-config/managed/inny/managed-settings.json")

    def test_nowe_miejsce_dziewiec_plikow_agenci_i_readme(self) -> None:
        for dobra in ("danaco-code-cli-config/danaco-x-config/m/profile.json", "danaco-code-cli-config/danaco-x-config/m/polityka.json", "danaco-code-cli-config/danaco-x-config/m/agenci/a.md",
                      "danaco-code-cli-config/danaco-x-config/m/README.md", "danaco-code-cli-config/danaco-x-config/README.md", "danaco-system-prompt-config/x/m/instrukcja.md",
                      "danaco-system-prompt-config/x/README.md"):
            config_zakres.sprawdz_sciezke("nowe-miejsce", dobra)
        with self.assertRaises(BladAkcji):
            config_zakres.sprawdz_sciezke("nowe-miejsce", "danaco-code-cli-config/danaco-x-config/m/inny.json")


class TrescZOkna(unittest.TestCase):
    def test_normalizuje_konce_wierszy_i_pusta_tresc(self) -> None:
        self.assertEqual(config_zakres.sprawdz_tresc("a\r\nb\n\n\n", "T"), "a\nb\n")
        self.assertEqual(config_zakres.sprawdz_tresc("  \n", "T"), "")

    def test_odrzuca_znaki_sterujace_i_nie_tekst(self) -> None:
        for zla in ("a\x00b", "a\x07b", 5, None):
            with self.assertRaises(BladAkcji):
                config_zakres.sprawdz_tresc(zla, "T")


class PodstawaInstrukcji(unittest.TestCase):
    def test_wlasny_plik_zostaje_a_wspolny_jest_zastepowany_wlasnym(self) -> None:
        wlasny = "danaco-system-prompt-config/wlasciciel/admin-terminal/dopisek.md"
        self.assertEqual(config_instrukcje.cel_podstawy("wlasciciel", "admin-terminal", wlasny), wlasny)
        self.assertEqual(config_instrukcje.cel_podstawy("wlasciciel", "admin-terminal", "danaco-system-prompt-config/common/podstawa-sesji-wlasciciela.md"),
                         "danaco-system-prompt-config/wlasciciel/admin-terminal/instrukcja.md")
        self.assertEqual(config_instrukcje.cel_podstawy("wlasciciel", "admin-terminal", ""), "danaco-system-prompt-config/wlasciciel/admin-terminal/instrukcja.md")

    def test_serwer_w_sciezce_bloku_rozwija_sie_dla_obu_serwerow(self) -> None:
        self.assertEqual(config_instrukcje._rozwin("danaco-server-config/rules/session-rules/<serwer>.md"),
                         ["danaco-server-config/rules/session-rules/danaco-server.md", "danaco-server-config/rules/session-rules/danaco-nexus.md"])
        self.assertEqual(config_instrukcje._rozwin("a.md"), ["a.md"])

    def test_blok_w_liscie_moze_byc_zasadami_serwera(self) -> None:
        """Konta danaco-official i danaco-agent mają w `bloki` zasady serwera (`session-rules/<serwer>.md`); lista z takim blokiem nie może być odrzucana."""
        with mock.patch.object(config_instrukcje.z, "czytaj_tekst", return_value="zasady"):
            for dobra in ("danaco-server-config/rules/session-rules/<serwer>.md", "danaco-server-config/rules/session-rules/danaco-server.md",
                          "danaco-system-prompt-config/common/background-agents.md"):
                self.assertEqual(config_instrukcje._sprawdz_blok_w_liscie(None, dobra), dobra)
            for zla in ("danaco-server-config/rules/inny.md", "danaco-code-cli-config/managed/danaco-nexus/danaco-official-instructions.md", "/etc/x.md",
                        "danaco-system-prompt-config/../x.md", "danaco-system-prompt-config/common/plik.txt"):
                with self.assertRaises(BladAkcji, msg=zla):
                    config_instrukcje._sprawdz_blok_w_liscie(None, zla)


class MiejsceProjektuDanacoOfficial(unittest.TestCase):
    """A05-01: edytory zasobów rozpoznają miejsce projektu `danaco-official` (katalog `danaco-official-config`) pod identyfikatorem z rejestru."""

    def setUp(self) -> None:
        self._katalog = tempfile.TemporaryDirectory()
        korzen = Path(self._katalog.name)
        miejsce = korzen / "danaco-code-cli-config" / "danaco-official-config" / "admin-aplikacja"
        miejsce.mkdir(parents=True)
        (miejsce / "profile.json").write_text(json.dumps({"nazwa": "Sesja z aplikacji", "konto": KONTO_WLASCICIELA, "serwery": ["danaco-nexus"]}), encoding="utf-8")
        (miejsce / "instrukcja.json").write_text(json.dumps({"podstawa": "danaco-system-prompt-config/danaco-official/admin-aplikacja/instrukcja.md", "bloki": []}), encoding="utf-8")
        (miejsce / "narzedzia.json").write_text(json.dumps({"mcp": ["mcp__danaco-programs"]}), encoding="utf-8")
        self.u = SimpleNamespace(serwer="danaco-nexus", danaco_config=SimpleNamespace(korzen=korzen, repozytorium=korzen / "danaco-code-cli-config", magazyn=korzen / "magazyn", program=korzen / "danaco-code-cli"))
        # Kontekst bez programu `danaco-code-cli`: lista narzędzi serwerów MCP wraca z nazw użytych w miejscach.
        self.k = SimpleNamespace(uruchom=lambda argv, limit_s: (1, "brak programu"))
        self._wersja = mock.patch.object(config_zakres, "wersja_plikow", return_value="baza-1")
        self._wersja.start()

    def tearDown(self) -> None:
        self._wersja.stop()
        self._katalog.cleanup()

    def test_instrukcja_i_narzedzia_miejsca_danaco_official_sa_dostepne(self) -> None:
        instrukcja = config_instrukcje.odczytaj_instrukcje(self.u, "danaco-official/admin-aplikacja")
        self.assertEqual((instrukcja["id"], instrukcja["projekt"], instrukcja["miejsce"]), ("danaco-official/admin-aplikacja", "danaco-official", "admin-aplikacja"))
        self.assertEqual(instrukcja["podstawa_zapis"], "danaco-system-prompt-config/danaco-official/admin-aplikacja/instrukcja.md")
        with self.assertRaises(BladAkcji) as blad:
            config_instrukcje.odczytaj_instrukcje(self.u, "official/admin-aplikacja")
        self.assertEqual(blad.exception.kod, "cel-zmienil-sie")
        self.assertEqual(config_instrukcje.uzycie_plikow(self.u)["danaco-code-cli-config/profile/zmienne-wspolne.json"], ["danaco-official/admin-aplikacja"])
        self.assertEqual(config_mcp.odczytaj_mcp(self.k, self.u, "danaco-official/admin-aplikacja")["mcp"], ["mcp__danaco-programs"])
        self.assertEqual(config_nowe_miejsce.lista_szablonow(self.u)["projekty"], ["danaco-official"])
        self.assertEqual(config_polityka._miejsca_polityki(self.u, "danaco-nexus"), [])


class RejestrSerwerowMcp(unittest.TestCase):
    def test_czyta_servers_tsv_z_katalogu_serwerow_mcp(self) -> None:
        """Rejestr nazywa się `servers.tsv` (tak jak w składaniu); dawna nazwa `serwery.tsv` dawała pustą listę i odrzucanie narzędzi MCP w oknie."""
        with tempfile.TemporaryDirectory() as katalog:
            korzen = Path(katalog)
            (korzen / "danaco-mcp-programs-config").mkdir()
            (korzen / "danaco-mcp-programs-config" / "servers.tsv").write_text(
                "# nazwa\tplik\ndanaco-programs\tdanaco-programs.py\ndanaco-agents\tdanaco-agents.py\n", encoding="utf-8")
            u = SimpleNamespace(danaco_config=SimpleNamespace(korzen=korzen))
            self.assertEqual([s["nazwa"] for s in config_mcp._rejestr_serwerow(u)], ["danaco-programs", "danaco-agents"])


class WykazReadme(unittest.TestCase):
    def test_wiersz_trafia_na_koniec_tabeli_wykazu(self) -> None:
        tekst = "# X\n\n## Wykaz\n| Plik | Rola |\n|---|---|\n| `a` | b |\n\n## Sprzątanie\nNic.\n"
        wynik = config_nowe_miejsce._dopisz_wiersz(tekst, "| `c` | d |")
        self.assertEqual(wynik.splitlines()[6], "| `c` | d |")
        self.assertIn("## Sprzątanie", wynik)

    def test_brak_tabeli_daje_none(self) -> None:
        self.assertIsNone(config_nowe_miejsce._dopisz_wiersz("# X\n\nBez wykazu.\n", "| `c` | d |"))


class PolaMiejsca(unittest.TestCase):
    def test_dokladna_lista_pol_zagniezdzonych(self) -> None:
        for dobre in ("limity.tury", "limity.podagenci_rownolegle", "izolacja.bwrap", "pamiec.dni", "nazwa", "terytorium.zapis", "tozsamosc"):
            self.assertFalse(config_zapis.pole_poza_schematem_miejsca(dobre), dobre)
        for zle in ("limity.kroki", "agenci.rownolegle", "izolacja.cos", "uprawnienia.tryb"):
            self.assertTrue(config_zapis.pole_poza_schematem_miejsca(zle), zle)


class Polityka(unittest.TestCase):
    def test_polecenie_hooka_tylko_z_usr_local_sbin(self) -> None:
        self.assertIsNotNone(config_polityka.WZOR_POLECENIA.match("/usr/local/sbin/danaco-sesja-hook SessionStart"))
        for zle in ("/tmp/x", "/usr/local/sbin/x; rm -rf /", "bash -c x", "/usr/local/sbin/../bin/x"):
            self.assertIsNone(config_polityka.WZOR_POLECENIA.match(zle), zle)

    def test_program_z_polecenia(self) -> None:
        self.assertEqual(config_polityka._program("/usr/local/sbin/danaco-praca-hook prompt"), "danaco-praca-hook")


PODAGENCI = {
    "konta": [KONTO_WLASCICIELA, KONTO_AGENTA],
    "przyrostki_miejsc": {KONTO_WLASCICIELA: "official", KONTO_AGENTA: "agent"},
    "miejsca": {"ogolny": "danaco-official/podagent-ogolny-{konto}", "weryfikator": "danaco-official/podagent-weryfikator-{konto}"},
    "modele": ["claude-sonnet-5-5", "claude-opus-5-5"],
    "model_domyslny": {"ogolny": "claude-sonnet-5-5", "weryfikator": "claude-opus-5-5"},
    "model_wymuszony": {"weryfikator": "claude-opus-5-5"},
    "polecenie_code_cli": "/usr/local/sbin/danaco-code-cli",
    "katalog_tokenow_kont": "/etc/danaco/secrets/api/model-accounts",
    "limit_jednoczesnych": 8,
    "czas_pracy_s": 7200,
    "podglad_krokow": 12,
}


class Podagenci(unittest.TestCase):
    """Edytor `agenci.json`: modele według typu, granice liczb, pola tylko do odczytu, zgodność modelu wymuszonego i ścieżka zapisu."""

    def setUp(self) -> None:
        self._katalog = tempfile.TemporaryDirectory()
        korzen = Path(self._katalog.name)
        plik = korzen / config_zakres.PLIK_PODAGENTOW
        plik.parent.mkdir(parents=True)
        plik.write_text(json.dumps(PODAGENCI), encoding="utf-8")
        self.u = SimpleNamespace(danaco_config=SimpleNamespace(korzen=korzen))
        self._wersja = mock.patch.object(config_zakres, "wersja_plikow", return_value="baza-1")
        self._wersja.start()

    def tearDown(self) -> None:
        self._wersja.stop()
        self._katalog.cleanup()

    def zbuduj(self, **zadanie):
        return config_podagenci.zbuduj_podagentow(None, self.u, {"baza": "baza-1", **zadanie})

    def test_odczyt_podaje_typy_modele_liczby_i_pola_tylko_do_odczytu(self) -> None:
        dane = config_podagenci.odczytaj_podagentow(self.u)
        self.assertEqual(dane["typy"], ["ogolny", "weryfikator"])
        self.assertEqual(dane["modele"], ["claude-sonnet-5-5", "claude-opus-5-5"])
        self.assertEqual(dane["liczby"], {"limit_jednoczesnych": 8, "czas_pracy_s": 7200, "podglad_krokow": 12})
        self.assertIn("konta", dane["tylko_do_odczytu"])
        self.assertEqual(dane["baza"], "baza-1")

    def test_zmiana_modelu_domyslnego_i_limitu(self) -> None:
        zm = self.zbuduj(model_domyslny={"ogolny": "claude-opus-5-5", "weryfikator": "claude-opus-5-5"}, limit_jednoczesnych=4)
        nowe = json.loads(zm.pliki[config_zakres.PLIK_PODAGENTOW])
        self.assertEqual(nowe["model_domyslny"]["ogolny"], "claude-opus-5-5")
        self.assertEqual(nowe["limit_jednoczesnych"], 4)
        self.assertEqual(nowe["konta"], PODAGENCI["konta"])
        self.assertEqual(zm.miejsca, [])
        self.assertEqual(len(zm.roznice), 2)

    def test_brak_zmiany_daje_puste_pliki(self) -> None:
        self.assertEqual(self.zbuduj(limit_jednoczesnych=8).pliki, {})

    def test_odmowy(self) -> None:
        zle = (
            {"model_domyslny": {"ogolny": "inny-model", "weryfikator": "claude-opus-5-5"}},
            {"model_domyslny": {"ogolny": "claude-sonnet-5-5"}},
            {"model_wymuszony": {"nieznany": "claude-opus-5-5"}},
            {"model_wymuszony": {"ogolny": "claude-opus-5-5"}},
            {"limit_jednoczesnych": 0},
            {"limit_jednoczesnych": True},
            {"czas_pracy_s": "7200"},
            {"konta": [KONTO_WLASCICIELA, "obce"]},
            {"katalog_tokenow_kont": "/tmp"},
            {"polecenie_code_cli": "/bin/sh"},
        )
        for zadanie in zle:
            with self.assertRaises(BladAkcji, msg=zadanie):
                self.zbuduj(**zadanie)

    def test_pola_tylko_do_odczytu_to_cel_niedozwolony(self) -> None:
        with self.assertRaises(BladAkcji) as blad:
            self.zbuduj(miejsca={"ogolny": "inne/miejsce-{konto}"})
        self.assertEqual(blad.exception.kod, "cel-niedozwolony")

    def test_zmieniona_baza_to_odmowa(self) -> None:
        with self.assertRaises(BladAkcji) as blad:
            config_podagenci.zbuduj_podagentow(None, self.u, {"baza": "inna", "limit_jednoczesnych": 4})
        self.assertEqual(blad.exception.kod, "cel-zmienil-sie")

    def test_usuniecie_wymuszenia(self) -> None:
        zm = self.zbuduj(model_wymuszony={})
        self.assertEqual(json.loads(zm.pliki[config_zakres.PLIK_PODAGENTOW])["model_wymuszony"], {})

    def test_miejsce_pobrania_z_pierwszego_konta_i_typu(self) -> None:
        self.assertEqual(config_podagenci.miejsce_pobrania(self.u), "danaco-official/podagent-ogolny-official")

    def test_sciezka_dozwolona_tylko_dla_agenci_json(self) -> None:
        config_zakres.sprawdz_sciezke("podagenci", config_zakres.PLIK_PODAGENTOW)
        for zla in ("danaco-server-config/hooks/work-mode/supervisor.json", "danaco-server-config/hooks/work-mode/../agenci.json"):
            with self.assertRaises(BladAkcji, msg=zla):
                config_zakres.sprawdz_sciezke("podagenci", zla)


class KopiaProbna(unittest.TestCase):
    def test_zapis_przez_dowiazany_katalog_nie_dotyka_prawdziwego_repozytorium(self) -> None:
        with tempfile.TemporaryDirectory() as t:
            korzen, kopia = Path(t) / "repo", Path(t) / "kopia"
            (korzen / "a" / "b").mkdir(parents=True)
            (korzen / "a" / "b" / "plik.md").write_text("stare", encoding="utf-8")
            (korzen / "a" / "inny.md").write_text("inny", encoding="utf-8")
            kopia.mkdir()
            (kopia / "a").symlink_to(korzen / "a")
            config_proba.zapisz_w_kopii(kopia, korzen, "a/b/plik.md", "nowe")
            self.assertEqual((korzen / "a" / "b" / "plik.md").read_text(encoding="utf-8"), "stare")
            self.assertEqual((kopia / "a" / "b" / "plik.md").read_text(encoding="utf-8"), "nowe")
            self.assertEqual((kopia / "a" / "inny.md").read_text(encoding="utf-8"), "inny")
            self.assertFalse((kopia / "a").is_symlink())

    def test_zapis_zamiast_dowiazania_do_pliku_i_odmowa_wyjscia_poza_repozytorium(self) -> None:
        with tempfile.TemporaryDirectory() as t:
            korzen, kopia = Path(t) / "repo", Path(t) / "kopia"
            korzen.mkdir()
            kopia.mkdir()
            (korzen / "cel.md").write_text("cel", encoding="utf-8")
            os.symlink(korzen / "cel.md", kopia / "wskaznik.md")
            config_proba.zapisz_w_kopii(kopia, korzen, "wskaznik.md", "kandydat")
            self.assertFalse((kopia / "wskaznik.md").is_symlink())
            self.assertEqual((korzen / "cel.md").read_text(encoding="utf-8"), "cel")
            with self.assertRaises(BladAkcji):
                config_proba.zapisz_w_kopii(kopia, korzen, "../poza.md", "x")



class HistoriaZakresow(PrzypadekZKatalogiem):
    """A05-06: historia zakresów zna pliki utworzone przez zatwierdzenie — przycisk „Cofnij” jest nieaktywny tam, gdzie cofnięcie i tak kończyłoby się odmową,
    i to z tym samym powodem."""

    PLIK = "danaco-server-config/hooks/work-mode/hook-rules.needs.json"

    def setUp(self) -> None:
        super().setUp()
        zaufany_katalog_testu(self)
        self.korzen = zbuduj_repozytorium(self.katalog)
        self.u = ustawienia_probne(self.katalog)

    def zatwierdz(self, tresc: str, zakres: str) -> str:
        plik = self.korzen / self.PLIK
        plik.parent.mkdir(parents=True, exist_ok=True)
        plik.write_text(tresc, encoding="utf-8")
        git(self.korzen, "add", "-A")
        git(self.korzen, "commit", "--quiet", "-m", f"{config_zasoby.PREFIKS_TEMATU}reguły hooków\n\n{config_zasoby.STOPKA_ZAKRES}: {zakres}\nZmienil: wlasciciel")
        return git(self.korzen, "rev-parse", "HEAD").strip()

    def test_zmiana_tworzaca_plik_nie_jest_do_cofniecia(self) -> None:
        pierwsza = self.zatwierdz('{"a": 1}\n', "hook-rules/hook-rules")
        druga = self.zatwierdz('{"a": 2}\n', "hook-rules/hook-rules")
        zmiany = {zm["pelny"]: zm for zm in config_zasoby.historia(self.u, {})["zmiany"]}
        self.assertEqual(zmiany[pierwsza]["utworzone"], [self.PLIK])
        self.assertFalse(zmiany[pierwsza]["mozna_cofnac"])
        self.assertIn("hook-rules.needs.json", zmiany[pierwsza]["powod_blokady"])
        self.assertIn("nie usuwa plików", zmiany[pierwsza]["powod_blokady"])
        self.assertEqual((zmiany[druga]["utworzone"], zmiany[druga]["mozna_cofnac"], zmiany[druga]["powod_blokady"]), ([], True, None))
        with self.assertRaises(BladAkcji) as blad:
            config_zasoby._sprawdz_cofalnosc(self.u, pierwsza)
        self.assertEqual(blad.exception.kod, "cel-niedozwolony")
        self.assertIn(zmiany[pierwsza]["powod_blokady"], blad.exception.komunikat)
        self.assertEqual(config_zasoby._sprawdz_cofalnosc(self.u, druga)[0], druga)

    def test_historia_zakresow_zna_agenta_spoza_panelu_i_cofniecie_zwyklym_git_revert(self) -> None:
        """Wspólny rekord historii (`historia_git`): zatwierdzenie spoza panelu z podpisem agenta ma autora „agent”, a zmiana cofnięta zwykłym `git revert` jest cofnięta."""
        self.zatwierdz('{"a": 1}\n', "hook-rules/hook-rules")
        druga = self.zatwierdz('{"a": 2}\n', "hook-rules/hook-rules")
        podstawa = self.korzen / config_zakres.KATALOG_PROMPT / "wspolne" / "podstawa.md"
        podstawa.parent.mkdir(parents=True)
        podstawa.write_text("Treść.\n", encoding="utf-8")
        git(self.korzen, "add", "-A")
        git(self.korzen, "commit", "--quiet", "-m", "Podstawa instrukcji\n\nCo-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>")
        agent = git(self.korzen, "rev-parse", "HEAD").strip()
        git(self.korzen, "revert", "--no-edit", druga)
        zmiany = {zm["pelny"]: zm for zm in config_zasoby.historia(self.u, {})["zmiany"]}
        self.assertEqual((zmiany[agent]["autor"], zmiany[agent]["z_panelu"], zmiany[agent]["mozna_cofnac"], zmiany[agent]["powod_blokady"]),
                         ("agent", False, False, "zmiana została zrobiona poza panelem"))
        self.assertEqual(zmiany[druga]["autor"], "wlasciciel")
        self.assertTrue(zmiany[druga]["cofniete"])
        self.assertEqual((zmiany[druga]["mozna_cofnac"], zmiany[druga]["powod_blokady"]), (False, "zmiana została już cofnięta"))

    def test_zmiana_zakresu_przycina_roznice_do_limitu_wspolnego_z_historia_miejsc(self) -> None:
        mala = self.zatwierdz('{"a": 1}\n', "hook-rules/hook-rules")
        duza = self.zatwierdz("x" * (historia_git.MAKS_ROZMIAR_ROZNIC_B + 5000) + "\n", "hook-rules/hook-rules")
        self.assertFalse(config_zasoby.zmiana(self.u, mala)["przyciete"])
        zmiana = config_zasoby.zmiana(self.u, duza)
        self.assertTrue(zmiana["przyciete"])
        self.assertLessEqual(len(zmiana["roznice"].encode("utf-8")), historia_git.MAKS_ROZMIAR_ROZNIC_B)
        self.assertEqual((zmiana["zakres"], zmiana["pliki"]), ("hook-rules/hook-rules", [self.PLIK]))
        with self.assertRaises(BladAkcji) as blad:
            config_zasoby.zmiana(self.u, "nie-skrot")
        self.assertEqual(blad.exception.kod, "zle-zadanie")

    def test_rekord_bez_utworzonych_plikow_jest_do_cofniecia(self) -> None:
        rekord = {"zakres": "hook-rules/hook-rules", "cofniete": False, "cofnieto_commit": None, "utworzone": []}
        self.assertEqual(config_zasoby._mozna_cofnac(rekord), (True, None))
        self.assertEqual(config_zasoby._mozna_cofnac({**rekord, "utworzone": ["a/b/sudoers-konto"]})[0], False)


class RejestrRodzajowZasobow(unittest.TestCase):
    """A6 nr 5: rodzaj obsługiwany przez moduł innej domeny (dostępy) rejestruje się w `rejestr_rodzajow`; bez rejestracji potok ładuje moduł dostępów w chwili użycia."""

    def setUp(self) -> None:
        self.addCleanup(rejestr_rodzajow.wyrejestruj, "dostepy")
        self.addCleanup(rejestr_rodzajow.wyrejestruj, "probny")
        self.zmiana = object()

    def modul(self, wynik: object) -> SimpleNamespace:
        return SimpleNamespace(zbuduj_zmiane=mock.Mock(return_value=wynik))

    def test_zarejestrowany_modul_buduje_zmiane_swojego_rodzaju(self) -> None:
        modul = self.modul(self.zmiana)
        rejestr_rodzajow.zarejestruj("probny", modul)
        self.assertIs(rejestr_rodzajow.modul_rodzaju("probny"), modul)
        self.assertIs(config_zasoby._buduj("k", "u", {"rodzaj": "probny"}, None), self.zmiana)
        modul.zbuduj_zmiane.assert_called_once_with("k", "u", {"rodzaj": "probny"})
        rejestr_rodzajow.wyrejestruj("probny")
        self.assertIsNone(rejestr_rodzajow.modul_rodzaju("probny"))
        with self.assertRaises(BladAkcji) as blad:
            config_zasoby._buduj("k", "u", {"rodzaj": "probny"}, None)
        self.assertEqual(blad.exception.kod, "zle-zadanie")

    def test_rodzaj_dostepy_bez_rejestracji_uzywa_zapasowego_importu(self) -> None:
        with mock.patch.object(dostepy_akcje, "zbuduj_zmiane", return_value=self.zmiana) as zbuduj:
            self.assertIsNone(rejestr_rodzajow.modul_rodzaju("dostepy"))
            self.assertIs(config_zasoby._buduj("k", "u", {"rodzaj": "dostepy"}, None), self.zmiana)
        zbuduj.assert_called_once_with("k", "u", {"rodzaj": "dostepy"})

    def test_rejestracja_ma_pierwszenstwo_przed_zapasowym_importem(self) -> None:
        modul = self.modul(self.zmiana)
        rejestr_rodzajow.zarejestruj("dostepy", modul)
        with mock.patch.object(dostepy_akcje, "zbuduj_zmiane") as zapas:
            self.assertIs(config_zasoby._buduj("k", "u", {"rodzaj": "dostepy"}, None), self.zmiana)
        zapas.assert_not_called()

    def test_modul_bez_funkcji_budujacej_i_rodzaj_nie_bedacy_tekstem(self) -> None:
        with self.assertRaises(TypeError):
            rejestr_rodzajow.zarejestruj("probny", SimpleNamespace())
        for rodzaj in (None, ["dostepy"], {"a": 1}, 5):
            self.assertIsNone(rejestr_rodzajow.modul_rodzaju(rodzaj))
            with self.assertRaises(BladAkcji, msg=str(rodzaj)):
                config_zasoby._buduj("k", "u", {"rodzaj": rodzaj}, None)


if __name__ == "__main__":
    unittest.main()
