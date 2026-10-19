"""Cofnięcie zmiany, która UTWORZYŁA plik miejsca w nowym układzie (np. pierwszy zapis `polityka.json`): cofnięcie usuwa taki plik tym samym zapisem
przez otwarty katalog miejsca i nowym zatwierdzeniem, a odmawia dla `profile.json`, dawnego układu i pliku zmienionego później. Testy używają prawdziwej
funkcji zmian pozycji Code CLI (`config_zmiany.zastosuj_code_cli`) i katalogu Code CLI, a składanie robi mock `danaco-code-cli` z `test_config_code_cli_zapis`."""

import json
import subprocess
from typing import Any

from danaco_diagnostic import config_akcje, config_historia, config_nakladka, config_zapis as zapis
from danaco_diagnostic.config_git import PLIKI_USUWANE_PRZY_COFNIECIU
from danaco_diagnostic.domeny.konfiguracja_code_cli import historia_git
from danaco_diagnostic.uwierzytelnianie import BladAkcji

from .podstawa import PrzypadekZKatalogiem
from .pomoce_config import git, zaufany_katalog_testu
from .test_config_code_cli_zapis import (
    ID, KATALOG_CODE_CLI_PROBNY, PLIKI_NOWEGO_MIEJSCA, SCIEZKA_NOWA, SerwerNowegoUkladu, serializuj, zapisz_miejsce_nowe,
)

TELEMETRIA = "code-cli:zmienna:DISABLE_TELEMETRY"
OKNO = "code-cli:ustawienie:autoCompactWindow"
POLITYKA = "polityka.json"


class PodstawaCofniecia(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        zaufany_katalog_testu(self)
        self.s = SerwerNowegoUkladu(self.katalog)
        plik = self.s.korzen / "danaco-code-cli-config" / "opcje" / "code-cli.json"
        plik.write_text(serializuj(KATALOG_CODE_CLI_PROBNY), encoding="utf-8")
        self.zatwierdz("profile.json", {**PLIKI_NOWEGO_MIEJSCA["profile.json"], "izolacja": {"bwrap": False, "ukryj_polityke_anthropic": True}})
        self.miejsce_przed = self.s.plik("profile.json")

    def zatwierdz(self, nazwa: str, dane: dict[str, Any]) -> None:
        (self.s.katalog_miejsca() / nazwa).write_text(serializuj(dane), encoding="utf-8")
        git(self.s.korzen, "add", "-A")
        git(self.s.korzen, "commit", "--quiet", "-m", f"Plik {nazwa} w miejscu")

    def zapisz(self, pola: dict[str, Any], poziomy: dict[str, str] | None = None) -> str:
        """Zapis zmiany drogą panelu (podgląd, akcja z oknem); zwraca skrót zatwierdzenia."""
        podglad = zapis.przygotuj_propozycje(self.s.k, self.s.u, {"miejsce": ID, "pola": pola, **({"poziomy": poziomy} if poziomy else {})})
        config_akcje.wykonaj(self.s.k, self.s.u, config_akcje.ZAPISZ, {"miejsce": ID, "propozycja": podglad["propozycja"]})
        return self.s.head()

    def odmowa(self, funkcja: Any, *argumenty: Any) -> BladAkcji:
        with self.assertRaises(BladAkcji) as kontekst:
            funkcja(*argumenty)
        return kontekst.exception

    def zmiana_w_historii(self, commit: str, miejsce: str = ID) -> dict[str, Any]:
        return next(z for z in config_historia.historia(self.s.u, {"miejsce": miejsce, "limit": 20})["zmiany"] if z["pelny"] == commit)

    def stan_git(self, rewizja: str = "HEAD") -> list[str]:
        return sorted(git(self.s.korzen, "show", "--name-status", "--format=", rewizja).splitlines())


class TestCofnieciaUtworzeniaPolityki(PodstawaCofniecia):
    def test_pierwszy_zapis_polityki_historia_pokazuje_utworzony_plik_i_pozwala_cofnac(self) -> None:
        commit = self.zapisz({TELEMETRIA: "1"}, {TELEMETRIA: "polityka"})
        self.assertEqual(json.loads(self.s.plik(POLITYKA)), {"env": {"DISABLE_TELEMETRY": "1"}})
        zmiana = self.zmiana_w_historii(commit)
        self.assertEqual(zmiana["utworzone"], [f"{SCIEZKA_NOWA}/{POLITYKA}"])
        self.assertEqual((zmiana["mozna_cofnac"], zmiana["powod_blokady"]), (True, None))

    def test_okno_akcji_zapowiada_usuniecie_pliku(self) -> None:
        commit = self.zapisz({TELEMETRIA: "1"}, {TELEMETRIA: "polityka"})
        self.assertEqual(zapis.opis_cofniecia(self.s.u, commit)["usunie_pliki"], [POLITYKA])
        okno = str(config_akcje.przygotuj(self.s.k, self.s.u, config_akcje.COFNIJ, {"commit": commit}))
        self.assertIn("utworzyła plik polityka.json, więc cofnięcie go usunie", okno)
        self.assertIn("Plik do usunięcia", okno)

    def test_cofniecie_usuwa_plik_nowym_zatwierdzeniem_i_sklada_konfiguracje(self) -> None:
        commit = self.zapisz({TELEMETRIA: "1"}, {TELEMETRIA: "polityka"})
        przed_cofnieciem = self.s.plik(POLITYKA)
        wynik = config_akcje.wykonaj(self.s.k, self.s.u, config_akcje.COFNIJ, {"commit": commit})
        self.assertFalse((self.s.katalog_miejsca() / POLITYKA).exists())
        self.assertEqual(wynik["szczegoly"]["usuniete_pliki"], [POLITYKA])
        self.assertIn("usunięto plik polityka.json (zmiana go utworzyła", wynik["komunikat"])
        self.assertEqual(self.stan_git(), [f"D\t{SCIEZKA_NOWA}/{POLITYKA}"])
        komunikat = git(self.s.korzen, "log", "-1", "--format=%B")
        self.assertIn(f"Cofnieto: {git(self.s.korzen, 'rev-parse', commit).strip()}", komunikat)
        self.assertEqual(git(self.s.korzen, "status", "--porcelain"), "")
        # Treść usuniętego pliku zostaje w historii zmian (zatwierdzenie, które go utworzyło).
        self.assertEqual(git(self.s.korzen, "show", f"{commit}:{SCIEZKA_NOWA}/{POLITYKA}"), przed_cofnieciem)
        self.assertTrue(self.zmiana_w_historii(commit)["cofniete"])

    def test_cofniecie_zachowuje_pole_ukryj_polityke_anthropic_i_nie_dotyka_miejsca(self) -> None:
        commit = self.zapisz({TELEMETRIA: "1"}, {TELEMETRIA: "polityka"})
        zapis.cofnij(self.s.k, self.s.u, {"commit": commit})
        self.assertEqual(self.s.plik("profile.json"), self.miejsce_przed)
        self.assertTrue(json.loads(self.s.plik("profile.json"))["izolacja"]["ukryj_polityke_anthropic"])
        szczegoly = zapis.szczegoly_miejsca(self.s.u, ID)
        self.assertEqual(szczegoly["pliki"][POLITYKA], {})
        self.assertTrue(szczegoly["pola"]["izolacja"]["ukryj_polityke_anthropic"])

    def test_cofniety_zapis_nie_da_sie_cofnac_drugi_raz_ani_cofniecia(self) -> None:
        commit = self.zapisz({TELEMETRIA: "1"}, {TELEMETRIA: "polityka"})
        zapis.cofnij(self.s.k, self.s.u, {"commit": commit})
        self.assertIn("już cofnięta", self.odmowa(zapis.cofnij, self.s.k, self.s.u, {"commit": commit}).komunikat)
        self.assertIn("samo cofa", self.odmowa(zapis.cofnij, self.s.k, self.s.u, {"commit": self.s.head()}).komunikat)
        zmiana = self.zmiana_w_historii(commit)
        self.assertEqual((zmiana["cofniete"], zmiana["mozna_cofnac"]), (True, False))

    def test_przeniesienie_pozycji_do_polityki_cofniecie_przywraca_pozycje_i_usuwa_plik(self) -> None:
        self.zatwierdz("ustawienia.json", {**json.loads(self.s.plik("ustawienia.json")), "autoCompactWindow": 400000})
        przed = {n: self.s.plik(n) for n in ("ustawienia.json", "profile.json")}
        commit = self.zapisz({}, {OKNO: "polityka"})
        self.assertEqual(self.stan_git(), [f"A\t{SCIEZKA_NOWA}/{POLITYKA}", f"M\t{SCIEZKA_NOWA}/ustawienia.json"])
        self.assertNotIn("autoCompactWindow", json.loads(self.s.plik("ustawienia.json")))
        zapis.cofnij(self.s.k, self.s.u, {"commit": commit})
        self.assertFalse((self.s.katalog_miejsca() / POLITYKA).exists())
        self.assertEqual({n: self.s.plik(n) for n in przed}, przed)
        # Pozycja leży po cofnięciu w pliku miejsca, a polityki nie ma: nigdy w obu naraz.
        self.assertEqual(json.loads(self.s.plik("ustawienia.json"))["autoCompactWindow"], 400000)

    def test_nieudana_proba_code_cli_po_usunieciu_przywraca_plik(self) -> None:
        commit = self.zapisz({TELEMETRIA: "1"}, {TELEMETRIA: "polityka"})
        przed = self.s.plik(POLITYKA)
        (self.s.magazyn / "sterowanie" / "proba-niezgodna").write_text("", encoding="utf-8")
        blad = self.odmowa(zapis.cofnij, self.s.k, self.s.u, {"commit": commit})
        self.assertEqual(blad.kod, "blad-wykonania")
        self.assertIn("została cofnięta", blad.komunikat)
        self.assertEqual(self.s.plik(POLITYKA), przed)
        self.assertEqual(git(self.s.korzen, "status", "--porcelain"), "")
        self.assertTrue(git(self.s.korzen, "log", "-1", "--format=%s").startswith("Danaco Config: cofnięcie zmiany"))
        self.assertIn("Cofnieto: ", git(self.s.korzen, "log", "-1", "--format=%B"))

    def test_pozniejsza_zmiana_polityki_blokuje_cofniecie_bez_utraty_pliku(self) -> None:
        pierwszy = self.zapisz({TELEMETRIA: "1"}, {TELEMETRIA: "polityka"})
        self.zapisz({TELEMETRIA: "0"})
        glowa, polityka = self.s.head(), self.s.plik(POLITYKA)
        blad = self.odmowa(zapis.cofnij, self.s.k, self.s.u, {"commit": pierwszy})
        self.assertEqual(blad.kod, "cel-niedozwolony")
        self.assertIn("późniejsze zmiany", blad.komunikat)
        self.assertEqual((self.s.head(), self.s.plik(POLITYKA), git(self.s.korzen, "status", "--porcelain")), (glowa, polityka, ""))

    def test_reczna_niezatwierdzona_zmiana_w_miejscu_blokuje_cofniecie(self) -> None:
        commit = self.zapisz({TELEMETRIA: "1"}, {TELEMETRIA: "polityka"})
        (self.s.katalog_miejsca() / "hooki.json").write_text("{}\n", encoding="utf-8")
        self.assertEqual(self.odmowa(zapis.cofnij, self.s.k, self.s.u, {"commit": commit}).kod, "cel-niedozwolony")
        self.assertTrue((self.s.katalog_miejsca() / POLITYKA).exists())


class TestOdmowCofniecia(PodstawaCofniecia):
    def test_utworzenie_miejsca_z_miejsce_json_nie_jest_cofane(self) -> None:
        zapisz_miejsce_nowe(self.s.korzen / "danaco-code-cli-config", "diagnostic/nowe", {"profile.json": {**PLIKI_NOWEGO_MIEJSCA["profile.json"], "nazwa": "Nowe"}, POLITYKA: {"language": "polski"}})
        git(self.s.korzen, "add", "-A")
        git(self.s.korzen, "commit", "--quiet", "-m", "Nowe miejsce ręcznie")
        commit = self.s.head()
        zmiana = self.zmiana_w_historii(commit, "diagnostic/nowe")
        self.assertEqual(zmiana["miejsca"], ["diagnostic/nowe"])
        self.assertFalse(zmiana["mozna_cofnac"])
        self.assertIn("profile.json", zmiana["powod_blokady"])
        blad = self.odmowa(zapis.cofnij, self.s.k, self.s.u, {"commit": commit})
        self.assertEqual(blad.kod, "cel-niedozwolony")
        self.assertIn("którego panel nie usuwa", blad.komunikat)
        self.assertTrue((self.s.korzen / "danaco-code-cli-config" / "danaco-diagnostic-config" / "nowe" / "profile.json").exists())

    def test_zmiana_nie_tworzaca_plikow_ma_pusta_liste_utworzonych(self) -> None:
        commit = self.zapisz({"code-cli:narzedzie:Grep": True})
        zmiana = self.zmiana_w_historii(commit)
        self.assertEqual((zmiana["utworzone"], zmiana["mozna_cofnac"]), ([], True))
        self.assertEqual(zapis.opis_cofniecia(self.s.u, commit)["usunie_pliki"], [])
        self.assertNotIn("Plik do usunięcia", str(config_akcje.przygotuj(self.s.k, self.s.u, config_akcje.COFNIJ, {"commit": commit})))

    def test_zapis_nie_usuwa_miejsce_json_ani_plikow_spoza_listy(self) -> None:
        self.assertNotIn("profile.json", PLIKI_USUWANE_PRZY_COFNIECIU)
        self.assertIn(POLITYKA, PLIKI_USUWANE_PRZY_COFNIECIU)
        for sciezka in ("profile.json", "README.md", "tresc/styl.md"):
            blad = self.odmowa(zapis._zapisz_pliki_w_ukladzie, self.s.u, "diagnostic", "asystent", "nowy", {sciezka: None}, [], [])
            self.assertEqual(blad.kod, "cel-niedozwolony", sciezka)
        self.assertTrue((self.s.katalog_miejsca() / "profile.json").exists())

    def test_usuniecie_nieistniejacego_pliku_to_zmiana_celu(self) -> None:
        blad = self.odmowa(zapis._zapisz_pliki_w_ukladzie, self.s.u, "diagnostic", "asystent", "nowy", {POLITYKA: None}, [], [])
        self.assertEqual(blad.kod, "cel-zmienil-sie")

    def test_usuniecie_nie_idzie_przez_dowiazanie(self) -> None:
        obcy = self.katalog / "obcy.json"
        obcy.write_text('{"language": "polski"}\n', encoding="utf-8")
        (self.s.katalog_miejsca() / POLITYKA).symlink_to(obcy)
        blad = self.odmowa(zapis._zapisz_pliki_w_ukladzie, self.s.u, "diagnostic", "asystent", "nowy", {POLITYKA: None}, [], [])
        self.assertEqual(blad.kod, "cel-niedozwolony")
        self.assertTrue(obcy.exists())


class TestNakladkiZUsunietymPlikiem(PodstawaCofniecia):
    def test_plik_z_wartoscia_none_znika_tylko_z_kopii_kandydata(self) -> None:
        self.zatwierdz(POLITYKA, {"language": "polski"})
        with config_nakladka.nakladka(self.s.u, "diagnostic", "asystent", {POLITYKA: None, "zmienne.json": '{"ustaw": {"A": "1"}}\n'}) as (kopia, _):
            katalog = kopia / "danaco-diagnostic-config" / "asystent"
            self.assertFalse((katalog / POLITYKA).exists())
            self.assertTrue((katalog / "zmienne.json").exists())
        self.assertEqual(json.loads(self.s.plik(POLITYKA)), {"language": "polski"})
        self.assertFalse((self.s.katalog_miejsca() / "zmienne.json").exists())

    def test_none_dla_pliku_ktorego_nie_ma_nie_jest_bledem_nakladki(self) -> None:
        with config_nakladka.nakladka(self.s.u, "diagnostic", "asystent", {POLITYKA: None}) as (kopia, _):
            self.assertFalse((kopia / "danaco-diagnostic-config" / "asystent" / POLITYKA).exists())

    def test_skladanie_kandydata_bez_pliku_dziala(self) -> None:
        self.zatwierdz(POLITYKA, {"language": "polski"})
        zlozone = config_nakladka.zloz_kandydata(self.s.k, self.s.u, "diagnostic", "asystent", {POLITYKA: None})
        self.assertIn("polecenie.json", zlozone)


class TestCofnieciaWewnatrzObcegoRepozytorium(PodstawaCofniecia):
    """A05-03: katalog danych usługi (a w nim kopia robocza cofnięcia) może leżeć w drzewie innego repozytorium gita; `git apply -R` ma wtedy
    działać w kopii, a nie w tamtym repozytorium, i cofnięcie ma naprawdę przywrócić plik."""

    def setUp(self) -> None:
        super().setUp()
        wyjscie = self.katalog / "wyjscie"
        wyjscie.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "init", "--quiet", str(wyjscie)], check=True)

    def test_cofniecie_przywraca_plik_gdy_kopia_lezy_w_obcym_repozytorium(self) -> None:
        przed = self.s.plik("narzedzia.json")
        commit = self.zapisz({"code-cli:narzedzie:Grep": True})
        self.assertNotEqual(self.s.plik("narzedzia.json"), przed)
        zapis.cofnij(self.s.k, self.s.u, {"commit": commit})
        self.assertEqual(self.s.plik("narzedzia.json"), przed)
        self.assertEqual(git(self.s.korzen, "status", "--porcelain"), "")
        self.assertTrue(self.zmiana_w_historii(commit)["cofniete"])


class TestRozpoznaniaCofnieciaGita(PrzypadekZKatalogiem):
    """Zatwierdzenie z `git revert` (cofnięcie nieudanej próby zapisu) jest w historii cofnięciem, a cofnięta zmiana nie jest już „do cofnięcia”."""

    def test_wiersz_git_revert_wskazuje_cofnieta_zmiane(self) -> None:
        cofnieta = "b" * 40
        pola = ["a" * 40, "2026-10-11T10:00:00+00:00", "Danaco Config", 'Revert "Danaco Config: x"', f'Revert "Danaco Config: x"\n\nThis reverts commit {cofnieta}.\n',
                "danaco-code-cli-config/danaco-lex-config/asystent/profile.json\n"]
        rekord = config_historia._rekord(historia_git.ROZDZIELNIK_POLA.join(pola))
        self.assertEqual(rekord["cofnieto_commit"], cofnieta)
        self.assertEqual(config_historia._mozna_cofnac({**rekord, "cofniete": False, "utworzone": []})[0], False)

    def test_autor_agenta_z_podpisem_danaco_code_cli(self) -> None:
        self.assertEqual(historia_git.autor_zmiany("Zmiana\n\nCo-Authored-By: Danaco Code CLI <support@danaco-group.pl>\n"), "agent")
        self.assertEqual(historia_git.autor_zmiany("Zmiana ręczna"), "poza-panelem")
