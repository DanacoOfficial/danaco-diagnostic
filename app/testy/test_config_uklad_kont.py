"""Układ kont (`danaco-users-config/<konto>-config`): indeks miejsc, ścieżki, rozbiór plików historii, rejestr i dozwolone ścieżki zakresu,
a na prawdziwym repozytorium — historia zmian i cofnięcie zmiany w katalogu konta."""

import copy
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import mock

from danaco_diagnostic import config_git, config_historia, config_rejestr, config_zakres, config_zapis as zapis
from danaco_diagnostic.uwierzytelnianie import BladAkcji

from .podstawa import PrzypadekZKatalogiem
from .pomoce_config import git, zaufany_katalog_testu
from .test_config_code_cli_zapis import ID, PLIKI_NOWEGO_MIEJSCA, SerwerNowegoUkladu, serializuj


class UkladKont(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = TemporaryDirectory()
        self.korzen = Path(self._tmp.name)
        konto = self.korzen / "danaco-users-config" / "danaco-lynx-agent-config"
        konto.mkdir(parents=True)
        (konto / "profile.json").write_text(json.dumps({"nazwa": "Lynx", "miejsce": "lynx/ai", "konto": "danaco-lynx-agent"}), encoding="utf-8")
        zly = self.korzen / "danaco-users-config" / "danaco-inny-config"
        zly.mkdir()
        (zly / "profile.json").write_text(json.dumps({"miejsce": "x/y", "konto": "danaco-ktos"}), encoding="utf-8")
        for zastosowanie, ident in (("agent", "nexus/agent"), ("tlumacz", "nexus/tlumacz")):
            kat = self.korzen / "danaco-users-config" / "danaco-nexus-agent-config" / zastosowanie
            kat.mkdir(parents=True)
            (kat / "profile.json").write_text(json.dumps({"miejsce": ident, "konto": "danaco-nexus-agent"}), encoding="utf-8")
        (self.korzen / "danaco-users-config" / "danaco-nexus-agent-config" / "sources").mkdir()
        projekt = self.korzen / "danaco-code-cli-config" / "danaco-pilot-config" / "hub"
        projekt.mkdir(parents=True)
        (projekt / "profile.json").write_text(json.dumps({"nazwa": "Hub", "konto": "danaco-harvey-agent"}), encoding="utf-8")
        # Projekt z przedrostkiem `danaco-` w nazwie: katalog `danaco-official-config`, identyfikator `danaco-official/<miejsce>` (nie `official/<miejsce>`).
        oficjalny = self.korzen / "danaco-code-cli-config" / "danaco-official-config" / "admin-aplikacja"
        oficjalny.mkdir(parents=True)
        (oficjalny / "profile.json").write_text(json.dumps({"nazwa": "Sesja z aplikacji", "konto": "admin"}), encoding="utf-8")
        self.u = SimpleNamespace(danaco_config=SimpleNamespace(korzen=self.korzen, repozytorium=self.korzen / "danaco-code-cli-config"))
        config_git.odswiez_konta(self.korzen)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_indeks_tylko_gdy_konto_jest_nazwa_katalogu(self) -> None:
        self.assertEqual(config_git.odswiez_konta(self.korzen), {"lynx/ai": "danaco-lynx-agent-config", "nexus/agent": "danaco-nexus-agent-config/agent",
                                                                  "nexus/tlumacz": "danaco-nexus-agent-config/tlumacz"})

    def test_sciezki_i_rozbior(self) -> None:
        self.assertEqual(config_git.katalog_miejsca_wzgledny("lynx", "ai", config_git.UKLAD_NOWY), "danaco-users-config/danaco-lynx-agent-config")
        self.assertEqual(config_git.katalog_miejsca_wzgledny("nexus", "agent", config_git.UKLAD_NOWY), "danaco-users-config/danaco-nexus-agent-config/agent")
        self.assertEqual(config_git.katalog_miejsca_wzgledny("pilot", "hub", config_git.UKLAD_NOWY), "danaco-code-cli-config/danaco-pilot-config/hub")
        self.assertEqual(config_git.rozbierz_plik_miejsca("danaco-users-config/danaco-nexus-agent-config/tlumacz/zmienne.json"), ("nexus", "tlumacz", config_git.UKLAD_NOWY, "zmienne.json"))
        self.assertEqual(config_git.rozbierz_plik_miejsca("danaco-users-config/danaco-lynx-agent-config/zmienne.json"), ("lynx", "ai", config_git.UKLAD_NOWY, "zmienne.json"))
        self.assertIsNone(config_git.rozbierz_plik_miejsca("danaco-users-config/danaco-inny-config/zmienne.json"))
        self.assertEqual(config_rejestr.katalog_miejsca_w_ukladzie(self.u, "lynx", "ai", config_git.UKLAD_NOWY), self.korzen / "danaco-users-config" / "danaco-lynx-agent-config")

    def test_sciezki_plikow_i_zrodel_konta(self) -> None:
        self.assertEqual(config_zakres.sciezka_miejsca("lynx", "ai", "instrukcja.json"), "danaco-users-config/danaco-lynx-agent-config/instrukcja.json")
        self.assertEqual(config_zakres.sciezka_miejsca("nexus", "agent", "instrukcja.json"), "danaco-users-config/danaco-nexus-agent-config/agent/instrukcja.json")
        config_zakres.sprawdz_sciezke("mcp", "danaco-users-config/danaco-nexus-agent-config/agent/narzedzia.json")
        config_zakres.sprawdz_sciezke("mcp", "danaco-users-config/danaco-nexus-agent-config/agent/sources/danaco-mcp-programs-config/servers.tsv")
        self.assertEqual(config_zakres.zrodlo_miejsca("lynx", "ai", "danaco-system-prompt-config/lynx/ai/instrukcja.md"),
                         "danaco-users-config/danaco-lynx-agent-config/sources/danaco-system-prompt-config/lynx/ai/instrukcja.md")
        self.assertEqual(config_zakres.zrodlo_miejsca("nexus", "agent", "danaco-system-prompt-config/x.md"),
                         "danaco-users-config/danaco-nexus-agent-config/agent/sources/danaco-system-prompt-config/x.md")
        self.assertEqual(config_zakres.zrodlo_miejsca("pilot", "hub", "danaco-system-prompt-config/x.md"), "danaco-system-prompt-config/x.md")
        config_zakres.sprawdz_sciezke("instrukcja", "danaco-users-config/danaco-lynx-agent-config/sources/danaco-system-prompt-config/lynx/ai/instrukcja.md")
        # Kopie w źródłach konta są dozwolone przy każdym rodzaju zmiany (panel dopisuje brakujące), inne pliki konta — nie.
        config_zakres.sprawdz_sciezke("instrukcja", "danaco-users-config/danaco-lynx-agent-config/sources/danaco-code-cli-config/skills/x/SKILL.md")
        for rodzaj, sciezka in (("instrukcja", "danaco-users-config/danaco-lynx-agent-config/inny.json"), ("mcp", "danaco-users-config/danaco-lynx-agent-config/sources/../x")):
            with self.assertRaises(BladAkcji, msg=sciezka) as blad:
                config_zakres.sprawdz_sciezke(rodzaj, sciezka)
            self.assertEqual(blad.exception.kod, "cel-niedozwolony")

    def test_pliki_zrodel_konta_w_zapisie_i_cofaniu(self) -> None:
        self.assertTrue(config_git.plik_dozwolony(config_git.UKLAD_NOWY, "sources/danaco-code-cli-config/skills/x/SKILL.md"))
        self.assertFalse(config_git.plik_dozwolony(config_git.UKLAD_NOWY, "sources/../profile.json"))
        self.assertFalse(config_git.plik_dozwolony(config_git.UKLAD_DAWNY, "sources/x"))
        self.assertTrue(config_git.usuwalny_przy_cofnieciu(config_git.UKLAD_NOWY, "sources/a/b.md"))
        self.assertFalse(config_git.usuwalny_przy_cofnieciu(config_git.UKLAD_NOWY, "profile.json"))

    def test_miejsca_nowego_ukladu_maja_identyfikatory_rejestru(self) -> None:
        """A05-01: układ projektów i układ kont w jednej liście; projekt `danaco-official` nie traci przedrostka, a konto ma pierwszeństwo przed katalogiem projektu."""
        katalogi = config_rejestr.katalogi_miejsc_nowego_ukladu(self.u)
        self.assertEqual(sorted(katalogi), ["danaco-official/admin-aplikacja", "lynx/ai", "nexus/agent", "nexus/tlumacz", "pilot/hub"])
        self.assertEqual(katalogi["danaco-official/admin-aplikacja"], (self.korzen / "danaco-code-cli-config" / "danaco-official-config" / "admin-aplikacja", None))
        self.assertEqual(katalogi["nexus/agent"][1], "danaco-nexus-agent-config/agent")
        miejsca = config_zakres.miejsca_nowego_ukladu(self.u)
        self.assertEqual(sorted(miejsca), sorted(katalogi))
        self.assertEqual(miejsca["danaco-official/admin-aplikacja"]["profile.json"]["nazwa"], "Sesja z aplikacji")
        self.assertNotIn("official/admin-aplikacja", miejsca)
        self.assertEqual(sorted(config_rejestr.wczytaj_rejestr(self.u).miejsca), sorted(katalogi))

    def test_zakres_dopuszcza_pliki_konta(self) -> None:
        config_zakres.sprawdz_sciezke("mcp", "danaco-users-config/danaco-lynx-agent-config/narzedzia.json")
        config_zakres.sprawdz_sciezke("mcp", "danaco-code-cli-config/danaco-pilot-config/hub/narzedzia.json")

    def test_indeks_kont_ma_czas_waznosci_i_jest_kopia(self) -> None:
        """A05-17: `indeks_kont` oddaje bufor bez czytania plików, dopóki jest ważny; przeterminowanie albo inny korzeń to ponowny odczyt katalogów."""
        nowe = self.korzen / "danaco-users-config" / "danaco-nowe-agent-config"
        nowe.mkdir()
        (nowe / "profile.json").write_text(json.dumps({"miejsce": "nowe/ai", "konto": "danaco-nowe-agent"}), encoding="utf-8")
        with mock.patch.object(config_git, "odswiez_konta", wraps=config_git.odswiez_konta) as odswiezanie:
            self.assertNotIn("nowe/ai", config_git.indeks_kont(self.korzen))
            self.assertEqual(config_rejestr.katalog_miejsca_w_ukladzie(self.u, "lynx", "ai", config_git.UKLAD_NOWY), self.korzen / "danaco-users-config" / "danaco-lynx-agent-config")
            self.assertEqual(config_git.katalog_konta("lynx", "ai"), "danaco-lynx-agent-config")
            odswiezanie.assert_not_called()
        with mock.patch.object(config_git, "WAZNOSC_INDEKSU_KONT_S", 0.0):
            self.assertEqual(config_git.indeks_kont(self.korzen)["nowe/ai"], "danaco-nowe-agent-config")
        kopia = config_git.indeks_kont(self.korzen)
        kopia.clear()
        self.assertIn("lynx/ai", config_git.indeks_kont(self.korzen))
        with TemporaryDirectory() as inny:
            self.assertEqual(config_git.indeks_kont(Path(inny)), {})
            self.assertIsNone(config_git.katalog_konta("lynx", "ai"))


class HistoriaICofniecieUkladuKont(PrzypadekZKatalogiem):
    """A05-02: historia zmian i cofnięcie znają układ kont — zatwierdzenie plików w `danaco-users-config/<konto>-config/` ma w rekordzie miejsce
    z `profile.json` konta, historia zawężona do tego miejsca je znajduje, a cofnięcie przywraca plik w katalogu konta."""

    KONTO = "danaco-users-config/danaco-lynx-agent-config"
    MIEJSCE = "lynx/ai"

    def setUp(self) -> None:
        super().setUp()
        zaufany_katalog_testu(self)
        self.s = SerwerNowegoUkladu(self.katalog)
        self.konto = self.s.korzen / self.KONTO
        self.konto.mkdir(parents=True)
        pliki = copy.deepcopy(PLIKI_NOWEGO_MIEJSCA)
        pliki["profile.json"] = {**pliki["profile.json"], "nazwa": "Lynx", "miejsce": self.MIEJSCE, "konto": "danaco-lynx-agent"}
        for nazwa, dane in pliki.items():
            (self.konto / nazwa).write_text(serializuj(dane), encoding="utf-8")
        self.poczatek_konta = self.zatwierdz("Konto lynx w układzie kont")

    def zatwierdz(self, temat: str) -> str:
        git(self.s.korzen, "add", "-A")
        git(self.s.korzen, "commit", "--quiet", "-m", temat)
        return self.s.head()

    def rekord(self, commit: str, parametry: dict | None = None) -> dict:
        return next(z for z in config_historia.historia(self.s.u, parametry or {})["zmiany"] if z["pelny"] == commit)

    def test_historia_zna_zmiany_w_katalogu_kont(self) -> None:
        (self.konto / "zmienne.json").write_text(serializuj({"ustaw": {"DISABLE_TELEMETRY": "1"}}), encoding="utf-8")
        commit = self.zatwierdz("Zmienne konta lynx")
        rekord = self.rekord(commit)
        self.assertEqual((rekord["miejsca"], rekord["pliki"], rekord["utworzone"]), ([self.MIEJSCE], [f"{self.KONTO}/zmienne.json"], [f"{self.KONTO}/zmienne.json"]))
        self.assertEqual((rekord["mozna_cofnac"], rekord["powod_blokady"]), (True, None))
        poczatek = self.rekord(self.poczatek_konta)
        self.assertEqual(poczatek["miejsca"], [self.MIEJSCE])
        self.assertFalse(poczatek["mozna_cofnac"])
        self.assertIn("profile.json", poczatek["powod_blokady"])
        tylko_konto = config_historia.historia(self.s.u, {"miejsce": self.MIEJSCE})["zmiany"]
        self.assertEqual([z["pelny"] for z in tylko_konto], [commit, self.poczatek_konta])
        self.assertNotIn(commit, [z["pelny"] for z in config_historia.historia(self.s.u, {"miejsce": ID})["zmiany"]])
        zmiana = config_historia.zmiana(self.s.u, commit[:7])
        self.assertEqual((zmiana["miejsca"], zmiana["pliki"]), ([self.MIEJSCE], [f"{self.KONTO}/zmienne.json"]))
        self.assertIn("DISABLE_TELEMETRY", zmiana["roznice"])

    def test_cofniecie_zmiany_w_katalogu_kont(self) -> None:
        przed = (self.konto / "narzedzia.json").read_text(encoding="utf-8")
        (self.konto / "narzedzia.json").write_text(serializuj({"wbudowane": ["Bash", "Grep", "Read"], "mcp": [], "mcp_tylko_z_miejsca": True}), encoding="utf-8")
        commit = self.zatwierdz("Narzędzia konta lynx")
        pelny, projekt, miejsce, uklad, pliki, _ = zapis._sprawdz_cofalnosc(self.s.u, commit)
        self.assertEqual((pelny, projekt, miejsce, uklad, pliki), (commit, "lynx", "ai", config_git.UKLAD_NOWY, [f"{self.KONTO}/narzedzia.json"]))
        self.assertEqual(zapis.opis_cofniecia(self.s.u, commit)["miejsce"], self.MIEJSCE)
        wynik = zapis.cofnij(self.s.k, self.s.u, {"commit": commit})
        self.assertEqual((self.konto / "narzedzia.json").read_text(encoding="utf-8"), przed)
        self.assertEqual(git(self.s.korzen, "status", "--porcelain"), "")
        self.assertIn(self.MIEJSCE, wynik["komunikat"])
        self.assertEqual(sorted(p for p in git(self.s.korzen, "show", "--name-only", "--format=", "HEAD").splitlines() if p), [f"{self.KONTO}/narzedzia.json"])
        self.assertTrue(self.rekord(commit)["cofniete"])


if __name__ == "__main__":
    unittest.main()
