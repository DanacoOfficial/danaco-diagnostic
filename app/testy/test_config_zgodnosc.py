"""Porównanie uruchomienia z konfiguracją miejsca: piętnaście elementów profilu, binarka, wyjątki i status uruchomienia."""

import copy
import json

from danaco_diagnostic import config_rejestr, config_zgodnosc as cz

from .podstawa import PrzypadekZKatalogiem, ustawienia_probne
from .pomoce_config import MIEJSCE_ASYSTENT, uruchomienie_z_polecenia, zbuduj_magazyn, zbuduj_repozytorium, zloz_stan

WYNIKI_NIEZGODNE = "niezgodny"


class PodstawaZgodnosci(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.magazyn = self.katalog / "code-cli"
        zbuduj_magazyn(self.magazyn)
        zbuduj_repozytorium(self.katalog)
        self.u = ustawienia_probne(self.katalog, danaco_config={"korzen": str(self.katalog / "danaco-config"), "magazyn": str(self.magazyn)})
        self.pola = copy.deepcopy(MIEJSCE_ASYSTENT)
        self.pola["tresc"] = {"zrodlo": "repozytorium"}
        self.zloz()

    def zloz(self, **opcje: str) -> None:
        self.katalog_zlozony = zloz_stan(self.magazyn, "diagnostic", "asystent", self.pola, **opcje)

    def miejsce(self) -> dict:
        return {"id": "diagnostic/asystent", "projekt": "diagnostic", "miejsce": "asystent", "pola": self.pola}

    def zlozone(self) -> dict:
        wynik = config_rejestr.stan_zlozony(self.u, "diagnostic", "asystent")
        assert wynik is not None
        return wynik

    def uruchomienie(self, **nadpisania: object) -> dict:
        return uruchomienie_z_polecenia(self.katalog_zlozony, self.magazyn, **nadpisania)

    def ocen(self, uru: dict, wyjatki: list | None = None, miejsca: dict | None = None) -> dict:
        return cz.ocen_uruchomienie(
            uru, miejsca if miejsca is not None else {"diagnostic/asystent": self.miejsce()}, wyjatki or [], self.zlozone(), str(self.magazyn),
            {"produkcja": {"wersja": "2.1.296"}, "przedsionek": {"wersja": "2.1.296"}}, "danaco-nexus",
        )

    def niezgodne(self, ocena: dict) -> dict[str, str]:
        return {e["element"]: e["powod"] for e in ocena["elementy"] if e["wynik"] == WYNIKI_NIEZGODNE}


class TestZgodnegoUruchomienia(PodstawaZgodnosci):
    def test_uruchomienie_wedlug_konfiguracji_jest_zgodne_we_wszystkich_elementach(self) -> None:
        ocena = self.ocen(self.uruchomienie())
        self.assertEqual(self.niezgodne(ocena), {})
        self.assertEqual(ocena["status"], "zgodne")
        self.assertEqual([e["element"] for e in ocena["elementy"]], list(cz.ELEMENTY))
        wyniki = {e["element"]: e["wynik"] for e in ocena["elementy"]}
        self.assertEqual(wyniki["model"], "zgodny")
        self.assertEqual(wyniki["polityka zarządzana"], "zgodny")
        self.assertEqual(wyniki["konta i tokeny"], "zgodny")
        self.assertTrue(ocena["binarka"]["zgodna"])

    def test_proces_starszej_wersji_jest_zgodny_z_uwaga(self) -> None:
        zbuduj_magazyn_inny = self.magazyn / "bin" / "claude-produkcja"
        zbuduj_magazyn_inny.unlink()
        zbuduj_magazyn_inny.symlink_to("../wersje/2.1.299/claude")
        ocena = cz.ocen_uruchomienie(self.uruchomienie(), {"diagnostic/asystent": self.miejsce()}, [], self.zlozone(), str(self.magazyn),
                                     {"produkcja": {"wersja": "2.1.299"}}, "danaco-nexus")
        self.assertEqual(ocena["status"], "zgodne")
        self.assertIn("sprzed zmiany przypięcia", ocena["binarka"]["uwaga"])


class TestOdstepstw(PodstawaZgodnosci):
    def argv_bez(self, *flagi: str) -> list[str]:
        polecenie = json.loads((self.katalog_zlozony / "polecenie.json").read_text(encoding="utf-8"))
        argv = [polecenie["program"], *polecenie["argumenty"]]
        for flaga in flagi:
            i = argv.index(flaga)
            del argv[i:i + 2]
        return argv

    def test_brak_flag_profilu_jest_niezgodnoscia_z_powodem(self) -> None:
        przypadki = {
            "model": ("--model",), "wysiłek": ("--effort",), "tryb uprawnień": ("--permission-mode",), "narzędzia": ("--tools",),
            "instrukcja systemowa": ("--system-prompt-file",), "ustawienia i ich źródła": ("--setting-sources",),
        }
        for element, flagi in przypadki.items():
            with self.subTest(element=element):
                ocena = self.ocen(self.uruchomienie(argv=self.argv_bez(*flagi)))
                self.assertEqual(ocena["status"], "niezgodne")
                self.assertIn(element, self.niezgodne(ocena))

    def test_inny_model_i_tryb(self) -> None:
        argv = self.argv_bez()
        argv[argv.index("--model") + 1] = "claude-sonnet-5-5"
        argv[argv.index("--permission-mode") + 1] = "default"
        niezgodne = self.niezgodne(self.ocen(self.uruchomienie(argv=argv)))
        self.assertIn("claude-sonnet-5-5", niezgodne["model"])
        self.assertIn("default", niezgodne["tryb uprawnień"])

    def test_brak_strict_mcp_i_inne_konto_i_klucz_api(self) -> None:
        argv = [a for a in self.argv_bez() if a != "--strict-mcp-config"]
        niezgodne = self.niezgodne(self.ocen(self.uruchomienie(argv=argv, konto="agent", uwierzytelnienie="klucz-api")))
        self.assertEqual(sorted(niezgodne), ["konta i tokeny", "piaskownica", "serwery MCP"])

    def test_zmienne_znacznik_katalog_konfiguracji_i_podagenci(self) -> None:
        polecenie = json.loads((self.katalog_zlozony / "polecenie.json").read_text(encoding="utf-8"))
        zmienne = {k: v for k, v in polecenie["zmienne"].items() if not v.startswith("<")}
        zmienne.pop("DANACO_MIEJSCE")
        zmienne["CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS"] = "99"
        niezgodne = self.niezgodne(self.ocen(self.uruchomienie(zmienne=zmienne)))
        self.assertIn("DANACO_MIEJSCE", niezgodne["zmienne środowiska"])
        self.assertIn("CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS", niezgodne["podagenci i orkiestracja"])
        self.assertIn("brak CLAUDE_CONFIG_DIR", self.niezgodne(self.ocen(self.uruchomienie(zmienne={"DANACO_MIEJSCE": "diagnostic/asystent"})))["katalog konfiguracji i pamięć"])

    def test_polityka_miejsca_musi_byc_widoczna_dla_procesu(self) -> None:
        self.assertIn("polityka zarządzana", self.niezgodne(self.ocen(self.uruchomienie(polityka_skrot=None))))
        self.assertIn("różni się", self.niezgodne(self.ocen(self.uruchomienie(polityka_skrot="inny")))["polityka zarządzana"])

    def test_plik_ustawien_zmieniony_poza_skladaniem_dotyka_hookow_i_skilli(self) -> None:
        self.zloz(zmien={"ustawienia.json": '{"hooks": {}}\n'})
        niezgodne = self.niezgodne(self.ocen(self.uruchomienie()))
        self.assertEqual(sorted(niezgodne), ["hooki", "skille i wtyczki"])

    def test_sprzecznosc_zmiennej_i_plikow_miejsca(self) -> None:
        polecenie = json.loads((self.katalog_zlozony / "polecenie.json").read_text(encoding="utf-8"))
        zmienne = {k: v for k, v in polecenie["zmienne"].items() if not v.startswith("<")}
        zmienne["DANACO_MIEJSCE"] = "inny/projekt"
        self.assertIn("sprzeczna", self.niezgodne(self.ocen(self.uruchomienie(zmienne=zmienne)))["zmienne środowiska"])

    def test_brak_konfiguracji_zlozonej_to_elementy_nieweryfikowalne(self) -> None:
        elementy = cz.elementy_zgodnosci(self.miejsce(), None, self.uruchomienie())
        self.assertEqual({e["wynik"] for e in elementy}, {"nieweryfikowalny"})

    def test_instrukcja_z_aplikacji_i_pusty_wysilek(self) -> None:
        self.pola["tresc"] = {"zrodlo": "aplikacja"}
        del self.pola["wysilek"]
        self.zloz()
        argv = [*self.argv_bez(), "--system-prompt-file", "/x/instrukcja-aplikacji.txt"]
        wyniki = {e["element"]: e["wynik"] for e in self.ocen(self.uruchomienie(argv=argv))["elementy"]}
        self.assertEqual((wyniki["instrukcja systemowa"], wyniki["wysiłek"]), ("zgodny", "nie_dotyczy"))


class TestStatusow(PodstawaZgodnosci):
    def test_binarka_spoza_code_cli(self) -> None:
        ocena = self.ocen(self.uruchomienie(exe="/usr/local/bin/claude", argv=["claude", "-p"]))
        self.assertFalse(ocena["binarka"]["zgodna"])
        self.assertEqual(ocena["status"], "niezgodne")
        self.assertIn("spoza magazynu Code CLI", " ".join(ocena["powody"]))

    def test_poza_rejestrem_bez_miejsca_i_z_nieistniejacym_miejscem(self) -> None:
        bez_miejsca = self.uruchomienie(argv=["claude", "-p"], zmienne={}, exe="/usr/local/bin/claude")
        ocena = self.ocen(bez_miejsca)
        self.assertEqual(ocena["status"], "poza-rejestrem")
        self.assertIn("nie przyznaje się do żadnego miejsca", ocena["powody"][0])
        ocena = self.ocen(self.uruchomienie(), miejsca={})
        self.assertEqual(ocena["status"], "poza-rejestrem")
        self.assertIn("nie istnieje w rejestrze", ocena["powody"][0])

    def test_miejsce_uruchomione_na_serwerze_spoza_pola_serwery(self) -> None:
        self.pola["serwery"] = ["danaco-server"]
        ocena = self.ocen(self.uruchomienie())
        self.assertEqual(ocena["status"], "niezgodne")
        self.assertIn("nie jest przypisane do serwera danaco-nexus", ocena["powody"][0])

    def test_wyjatek_po_sciezce_i_po_miejscu(self) -> None:
        wyjatek = {"nazwa": "Nexus 2.0", "rodzaj": "silnik", "powod": "Agent SDK", "zatwierdzono": "2026-10-09", "sciezki": ["/srv/projekt/*"], "miejsce": None}
        uru = self.uruchomienie(exe="/usr/local/bin/claude", argv=["claude", "-p"])
        ocena = self.ocen(uru, [wyjatek])
        self.assertEqual(ocena["status"], "wyjatek")
        self.assertIn("Agent SDK", ocena["powody"][0])
        po_miejscu = {**wyjatek, "sciezki": [], "miejsce": "diagnostic/asystent"}
        self.assertEqual(self.ocen(self.uruchomienie(), [po_miejscu])["status"], "wyjatek")
        obcy = {**wyjatek, "sciezki": ["/inny/*"]}
        self.assertNotEqual(self.ocen(uru, [obcy])["status"], "wyjatek")

    def test_proby_wywolania_informacyjne_i_podagenci_nie_sa_oceniane(self) -> None:
        for kategoria, nadpisania in (
            ("proba", {"zmienne": {"CLAUDE_CONFIG_DIR": "/run/danaco-proba-miejsca.x/k"}}), ("podagent", {"przodek_claude": True}),
            ("informacyjne", {"argv": ["claude", "--version"]}),
        ):
            with self.subTest(kategoria=kategoria):
                uru = self.uruchomienie(**nadpisania)
                self.assertEqual(uru["kategoria"], kategoria)
                ocena = self.ocen(uru)
                self.assertEqual((ocena["status"], ocena["elementy"]), ("nieoceniane", []))
