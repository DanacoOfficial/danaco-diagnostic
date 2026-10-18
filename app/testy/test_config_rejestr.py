"""Rejestr miejsc jako dane: pliki miejsc, sekcje treści, konfiguracja złożona z kontrolą skrótów, wyjątki, stan automatu i aktualność złożenia."""

import copy
import json

from danaco_diagnostic import config_rejestr as cr

from .podstawa import PrzypadekZKatalogiem, ustawienia_probne
from .pomoce_config import KONTO_WLASCICIELA, MIEJSCE_ASYSTENT, git, zaufany_katalog_testu, zapisz_json, zbuduj_magazyn, zbuduj_repozytorium, zloz_stan


class PodstawaRejestru(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        zaufany_katalog_testu(self)
        self.magazyn = self.katalog / "code-cli"
        zbuduj_magazyn(self.magazyn)
        self.pola = copy.deepcopy(MIEJSCE_ASYSTENT)
        self.pola["tresc"] = {"zrodlo": "repozytorium"}
        self.korzen = zbuduj_repozytorium(self.katalog, {"diagnostic/asystent": self.pola}, {"diagnostic/asystent": {"instrukcja": "Pracuj po polsku."}})
        self.u = ustawienia_probne(self.katalog, danaco_config={"korzen": str(self.korzen), "magazyn": str(self.magazyn)})


class TestWczytania(PodstawaRejestru):
    def test_miejsca_i_stan_sekcji(self) -> None:
        rejestr = cr.wczytaj_rejestr(self.u)
        self.assertIsNone(rejestr.blad)
        miejsce = rejestr.miejsca["diagnostic/asystent"]
        self.assertEqual(miejsce["pola"]["model"], "claude-opus-5-5")
        self.assertEqual(miejsce["sekcje"]["instrukcja"], {"istnieje": True, "wypelniona": True, "znaki": len("Pracuj po polsku.")})
        self.assertFalse(miejsce["sekcje"]["zasady"]["wypelniona"])

    def test_brak_repozytorium_i_uszkodzony_plik_miejsca(self) -> None:
        self.assertIn("Brak repozytorium", cr.wczytaj_rejestr(ustawienia_probne(self.katalog, danaco_config={"korzen": str(self.katalog / "nie-ma")})).blad)
        (self.korzen / "danaco-code-cli-config" / "danaco-diagnostic" / "asystent" / "profile.json").write_text("{nie json", encoding="utf-8")
        miejsce = cr.wczytaj_rejestr(self.u).miejsca["diagnostic/asystent"]
        self.assertIsNone(miejsce["pola"])
        self.assertIn("nieczytelny", miejsce["blad"])

    def test_tresc_sekcji_pomija_szkielet(self) -> None:
        self.assertEqual(cr.tresc_sekcji("# Tytuł\n\n> opis\n\nTreść\n> cytat\nDruga\n"), "Treść\nDruga")

    def test_projekt_z_przedrostkiem_danaco_w_nowym_ukladzie(self) -> None:
        """A05-01: miejsce z `danaco-official-config/` ma w rejestrze identyfikator `danaco-official/<miejsce>` i ten sam identyfikator w liście miejsc nowego układu."""
        from danaco_diagnostic import config_zakres

        zapisz_json(self.korzen / "danaco-code-cli-config" / "danaco-official-config" / "admin-aplikacja" / "profile.json", {"nazwa": "Sesja z aplikacji", "konto": KONTO_WLASCICIELA})
        rejestr = cr.wczytaj_rejestr(self.u)
        self.assertIn("danaco-official/admin-aplikacja", rejestr.miejsca)
        self.assertNotIn("official/admin-aplikacja", rejestr.miejsca)
        wpis = rejestr.miejsca["danaco-official/admin-aplikacja"]
        self.assertEqual((wpis["projekt"], wpis["miejsce"], wpis["uklad"]), ("danaco-official", "admin-aplikacja", "nowy"))
        self.assertEqual(list(config_zakres.miejsca_nowego_ukladu(self.u)), ["danaco-official/admin-aplikacja"])

    def test_katalogi_o_niepoprawnej_nazwie_sa_pomijane(self) -> None:
        zle = self.korzen / "danaco-code-cli-config" / "danaco-Zly" / "miejsce" / "profile.json"
        zapisz_json(zle, self.pola)
        self.assertEqual(list(cr.wczytaj_rejestr(self.u).miejsca), ["diagnostic/asystent"])


class TestWyjatkow(PodstawaRejestru):
    def test_wyjatki_z_pliku_i_z_pola_miejsca(self) -> None:
        zapisz_json(self.korzen / "danaco-code-cli-config" / "wyjatki.json", [
            {"nazwa": "Nexus 2.0", "rodzaj": "program", "powod": "Agent SDK", "zatwierdzono": "2026-10-09", "sciezki": ["/x/danaco-nexus-2.0/*"]},
            {"nazwa": "wadliwy"},
            "tekst",
        ])
        self.pola["wyjatek"] = {"rodzaj": "element", "powod": "test", "zatwierdzono": "2026-10-10"}
        (self.korzen / "danaco-code-cli-config" / "danaco-diagnostic" / "asystent" / "profile.json").write_text(json.dumps(self.pola), encoding="utf-8")
        wyjatki = cr.wczytaj_rejestr(self.u).wyjatki
        self.assertEqual(sorted(w["nazwa"] for w in wyjatki), ["Asystent programu diagnostycznego", "Nexus 2.0"])
        nexus = next(w for w in wyjatki if w["nazwa"] == "Nexus 2.0")
        self.assertEqual((nexus["sciezki"], nexus["miejsce"]), (["/x/danaco-nexus-2.0/*"], None))

    def test_brak_pliku_wyjatkow(self) -> None:
        self.assertEqual(cr.wczytaj_rejestr(self.u).wyjatki, [])


class TestKonfiguracjiZlozonej(PodstawaRejestru):
    def test_brak_konfiguracji_zlozonej(self) -> None:
        self.assertIsNone(cr.stan_zlozony(self.u, "diagnostic", "asystent"))

    def test_zlozona_zgodna_z_odciskiem(self) -> None:
        zloz_stan(self.magazyn, "diagnostic", "asystent", self.pola)
        stan = cr.stan_zlozony(self.u, "diagnostic", "asystent")
        assert stan is not None
        self.assertEqual((stan["wersja_claude"], stan["zmienione_pliki"]), ("2.1.296", []))
        self.assertEqual(stan["polecenie"]["miejsce"], "diagnostic/asystent")

    def test_plik_zmieniony_poza_skladaniem_jest_wykryty(self) -> None:
        zloz_stan(self.magazyn, "diagnostic", "asystent", self.pola, zmien={"ustawienia.json": "{}\n// zmiana"})
        self.assertEqual(cr.stan_zlozony(self.u, "diagnostic", "asystent")["zmienione_pliki"], ["ustawienia.json"])

    def test_stan_automatu(self) -> None:
        self.assertIsNone(cr.stan_automatu(self.u))
        zapisz_json(self.magazyn / "stan-automatu.json", {"format": 1, "produkcja": {"wersja": "2.1.296"}})
        self.assertEqual(cr.stan_automatu(self.u)["produkcja"]["wersja"], "2.1.296")


class TestAktualnosciZlozenia(PodstawaRejestru):
    def test_zmiana_plikow_miejsca_po_zlozeniu(self) -> None:
        rewizja = git(self.korzen, "rev-parse", "--short", "HEAD").strip()
        zloz_stan(self.magazyn, "diagnostic", "asystent", self.pola)
        stan = cr.stan_zlozony(self.u, "diagnostic", "asystent")
        stan["rewizja"] = rewizja
        miejsce = cr.wczytaj_rejestr(self.u).miejsca["diagnostic/asystent"]
        self.assertIsNone(cr.nieaktualne_zlozenie(self.u, miejsce, stan))
        plik = self.korzen / "danaco-code-cli-config" / "danaco-diagnostic" / "asystent" / "tresc" / "styl.md"
        plik.write_text(plik.read_text(encoding="utf-8") + "\nKrótko.\n", encoding="utf-8")
        git(self.korzen, "commit", "--quiet", "-am", "Zmiana stylu")
        self.assertIn("po złożeniu konfiguracji zmieniono pliki miejsca", cr.nieaktualne_zlozenie(self.u, miejsce, stan))

    def test_zmiana_poza_miejscem_nie_uniewaznia_zlozenia(self) -> None:
        rewizja = git(self.korzen, "rev-parse", "--short", "HEAD").strip()
        (self.korzen / "danaco-code-cli-config" / "README.md").write_text("# zmiana\n", encoding="utf-8")
        git(self.korzen, "commit", "--quiet", "-am", "README")
        stan = {"rewizja": rewizja}
        miejsce = cr.wczytaj_rejestr(self.u).miejsca["diagnostic/asystent"]
        self.assertIsNone(cr.nieaktualne_zlozenie(self.u, miejsce, stan))

    def test_nieznana_rewizja_nie_daje_oceny(self) -> None:
        miejsce = cr.wczytaj_rejestr(self.u).miejsca["diagnostic/asystent"]
        self.assertIsNone(cr.nieaktualne_zlozenie(self.u, miejsce, {"rewizja": "deadbee"}))
        self.assertIsNone(cr.nieaktualne_zlozenie(self.u, miejsce, None))
