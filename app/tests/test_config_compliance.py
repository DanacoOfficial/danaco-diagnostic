# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Porównanie uruchomienia z konfiguracją miejsca: piętnaście elementów profilu, binarka, wyjątki i status uruchomienia."""

import copy
import json
import unittest

from danaco_diagnostic import config_registry, config_recognition, config_compliance as cz

from .base import PrzypadekZKatalogiem, ustawienia_probne
from .config_helpers import MIEJSCE_ASYSTENT, uruchomienie_z_polecenia, zbuduj_magazyn, zbuduj_repozytorium, zloz_stan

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
        wynik = config_registry.stan_zlozony(self.u, "diagnostic", "asystent")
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
        zbuduj_magazyn_inny = self.magazyn / "bin" / "danaco-official-engine-production"
        zbuduj_magazyn_inny.unlink()
        zbuduj_magazyn_inny.symlink_to("../wersje/2.1.299/claude")
        ocena = cz.ocen_uruchomienie(self.uruchomienie(), {"diagnostic/asystent": self.miejsce()}, [], self.zlozone(), str(self.magazyn),
                                     {"produkcja": {"wersja": "2.1.299"}}, "danaco-nexus")
        self.assertEqual(ocena["status"], "zgodne")
        self.assertIn("sprzed zmiany przypięcia", ocena["binarka"]["uwaga"])


class TestEtapuBinarki(unittest.TestCase):
    """Etap staging jest rozpoznawany w programie `danaco-official-engine-<etap>` i pod nową albo dotychczasową nazwą w stanie automatu."""

    def uwaga(self, etap: str | None, stan: dict, program: str | None = None) -> str | None:
        uruchomienie = {"binarka": {"rodzaj": "code-cli", "sciezka": "/x/wersje/2.1.296/claude", "wersja": "2.1.296", "etap": etap}}
        polecenie = {"program": program} if program else None
        return cz.sprawdz_binarke(uruchomienie, "/x", stan, polecenie)["uwaga"]

    def test_etap_staging_pod_obiema_nazwami_daje_uwage_o_starszym_procesie(self) -> None:
        for etap in ("staging", "przedsionek"):
            for stan in ({"przedsionek": {"wersja": "2.1.299"}}, {"staging": {"wersja": "2.1.299"}}):
                with self.subTest(etap=etap, stan=list(stan)):
                    self.assertIn("sprzed zmiany przypięcia", self.uwaga(etap, stan))
        self.assertIn("sprzed zmiany przypięcia", self.uwaga(None, {"staging": {"wersja": "2.1.299"}}, "/x/bin/danaco-official-engine-staging"))
        self.assertIsNone(self.uwaga("staging", {"staging": {"wersja": "2.1.296"}}))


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
        self.assertEqual(sorted(niezgodne), ["konta i tokeny", "sandbox", "serwery MCP"])

    def test_zmienne_znacznik_katalog_konfiguracji_i_podagenci(self) -> None:
        polecenie = json.loads((self.katalog_zlozony / "polecenie.json").read_text(encoding="utf-8"))
        zmienne = {k: v for k, v in polecenie["zmienne"].items() if not v.startswith("<")}
        zmienne.pop("DANACO_PROFILE")
        zmienne["CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS"] = "99"
        niezgodne = self.niezgodne(self.ocen(self.uruchomienie(zmienne=zmienne)))
        self.assertIn("DANACO_PROFILE", niezgodne["zmienne środowiska"])
        self.assertIn("CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS", niezgodne["podagenci i orkiestracja"])
        self.assertIn("brak CLAUDE_CONFIG_DIR", self.niezgodne(self.ocen(self.uruchomienie(zmienne={"DANACO_PROFILE": "diagnostic/asystent"})))["katalog konfiguracji i pamięć"])

    def test_polityka_miejsca_musi_byc_widoczna_dla_procesu(self) -> None:
        self.zloz(polityka='{"permissions": {"deny": ["WebFetch"]}}\n')
        self.assertIn("polityka zarządzana", self.niezgodne(self.ocen(self.uruchomienie(managed_settings_digest=None))))
        self.assertIn("różni się", self.niezgodne(self.ocen(self.uruchomienie(managed_settings_digest="inny")))["polityka zarządzana"])

    def test_pusta_polityka_miejsca_przy_ukrytej_polityce_serwera_jest_zgodna(self) -> None:
        """Sesja z ukrytą polityką serwera (pusty tmpfs) nie widzi żadnego pliku polityki; przy pustej polityce miejsca to stan zamierzony."""
        for tresc in ("{}\n", "{}"):
            with self.subTest(tresc=tresc):
                self.zloz(polityka=tresc)
                self.assertNotIn("polityka zarządzana", self.niezgodne(self.ocen(self.uruchomienie(managed_settings_digest=None))))
                self.assertIn("różni się", self.niezgodne(self.ocen(self.uruchomienie(managed_settings_digest="inny")))["polityka zarządzana"])

    def test_plik_ustawien_zmieniony_poza_skladaniem_dotyka_hookow_i_skilli(self) -> None:
        self.zloz(zmien={"ustawienia.json": '{"hooks": {}}\n'})
        niezgodne = self.niezgodne(self.ocen(self.uruchomienie()))
        self.assertEqual(sorted(niezgodne), ["hooki", "skille i pluginy"])

    def test_sprzecznosc_zmiennej_i_plikow_miejsca(self) -> None:
        polecenie = json.loads((self.katalog_zlozony / "polecenie.json").read_text(encoding="utf-8"))
        zmienne = {k: v for k, v in polecenie["zmienne"].items() if not v.startswith("<")}
        zmienne["DANACO_PROFILE"] = "inny/projekt"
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

    def test_instrukcja_z_aplikacji_w_dawnym_ukladzie_bez_instrukcji_nie_dotyczy(self) -> None:
        """Dawny układ z `tresc.zrodlo: aplikacja` (e-kancelaria/account-checks): uruchomienie bez instrukcji nie jest odstępstwem."""
        self.pola["tresc"] = {"zrodlo": "aplikacja"}
        self.zloz()
        wyniki = {e["element"]: e["wynik"] for e in self.ocen(self.uruchomienie())["elementy"]}
        self.assertEqual(wyniki["instrukcja systemowa"], "nie_dotyczy")
        self.pola["tresc"] = {"zrodlo": "repozytorium"}
        self.zloz()
        self.assertIn("brak własnej", self.niezgodne(self.ocen(self.uruchomienie(argv=self.argv_bez("--system-prompt-file"))))["instrukcja systemowa"])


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


class TestTrybuNakladki(PodstawaZgodnosci):
    """Sesja z aplikacji albo terminala przechodzi przez `claude-nakladka`: do `argumenty` miejsca dochodzą flagi wymuszone i jedno `--settings`,
    a środowisko dostaje zmienne profilu (także te, których rekord uruchomienia nie zapisuje). Porównanie nie może tego uznawać za różnicę."""

    NARZEDZIA = "Bash,Read,Write"

    def setUp(self) -> None:
        super().setUp()
        self.miejsce_nakladki = "wlasciciel/admin-terminal"
        self.magazyn_tekst = str(self.magazyn)
        self.sciezka_miejsca = f"{self.magazyn_tekst}/profiles/{self.miejsce_nakladki}"
        self.polecenie = {
            "miejsce": self.miejsce_nakladki, "program": f"{self.magazyn_tekst}/bin/danaco-official-engine-production", "tryb": "nakladka",
            "argumenty": ["--strict-mcp-config", "--system-prompt-file", f"{self.sciezka_miejsca}/instrukcja.txt", "--mcp-config", f"{self.sciezka_miejsca}/mcp.json"],
            "zmienne": {"DANACO_PROFILE": self.miejsce_nakladki, "CLAUDE_CODE_ATTRIBUTION_HEADER": "0", "ENABLE_CLAUDEAI_MCP_SERVERS": "false",
                        "DANACO_SKIPPED_HOOKS": "danaco-jezyk-hook,danaco-secrets-hook:zasada"},
            "ustawienia": f"{self.sciezka_miejsca}/ustawienia.json",
            "aplikacja": {"flagi_wymuszone": {"--setting-sources": "", "--tools": self.NARZEDZIA}, "flagi_usuwane": {}},
        }
        ustala_aplikacja = "nie dotyczy: ustala aplikacja"
        self.odcisk = {
            "tryb uprawnień": ustala_aplikacja, "model": ustala_aplikacja, "wysiłek": ustala_aplikacja, "konta i tokeny": ustala_aplikacja,
            "katalog konfiguracji i pamięć": "katalog konta bez zmiany, sesje 30 dni",
        }
        self.pola_nakladki = {"serwery": ["danaco-nexus"], "konto": None, "tresc": {"zrodlo": "repozytorium"}, "polityka": "serwera", "konta": None}

    def zlozone_nakladki(self) -> dict:
        return {"polecenie": self.polecenie, "elementy": self.odcisk, "skroty": {}, "zmienione_pliki": []}

    def uruchomienie_nakladki(self, **zmiany: object) -> dict:
        argv = [f"{self.magazyn_tekst}/wersje/2.1.296/claude", *self.polecenie["argumenty"], "--setting-sources=", f"--tools={self.NARZEDZIA}",
                "--settings", "{\"hooks\":{}}", "--model", "claude-opus-5-5", "--permission-mode", "auto"]
        zmienne = {"DANACO_PROFILE": self.miejsce_nakladki, "DANACO_SKIPPED_HOOKS": "danaco-jezyk-hook,danaco-secrets-hook:•••"}
        dane = config_recognition.DaneProcesu(
            pid=7000, ppid=1, start="70000", start_s=1_800_000_000.0, uid=1001, konto="admin", exe=f"{self.magazyn_tekst}/wersje/2.1.296/claude", argv=argv,
            cwd="/srv/projekt", cgroup="/user.slice/user-1001.slice/session-3.scope", zmienne=zmienne, uwierzytelnienie="nieznane",
        )
        for nazwa, wartosc in zmiany.items():
            setattr(dane, nazwa, wartosc)
        rekord = config_recognition.rozpoznaj(dane, "danaco-nexus", self.magazyn_tekst, ("danaco-tester.",), "/dane/asystent", "boot-test")
        assert rekord is not None
        return rekord

    def elementy(self, uru: dict) -> dict[str, tuple[str, str]]:
        miejsce = {"id": self.miejsce_nakladki, "pola": self.pola_nakladki}
        return {e["element"]: (e["wynik"], e["powod"]) for e in cz.elementy_zgodnosci(miejsce, self.zlozone_nakladki(), uru)}

    def niezgodne_nakladki(self, uru: dict) -> list[str]:
        return [e for e, (wynik, _) in self.elementy(uru).items() if wynik == WYNIKI_NIEZGODNE]

    def test_flagi_wymuszone_ustawienia_i_zmienne_niewidoczne_w_rekordzie_nie_sa_roznica(self) -> None:
        self.assertEqual(self.niezgodne_nakladki(self.uruchomienie_nakladki()), [])

    def test_oczekiwane_flagi_obejmuja_wymuszone_i_ustawienia_miejsca(self) -> None:
        oczekiwane = cz.oczekiwane_flagi(self.polecenie)
        self.assertEqual((oczekiwane["setting_sources"], oczekiwane["narzedzia"], oczekiwane["ustawienia"]),
                         ("", ["Bash", "Read", "Write"], f"{self.sciezka_miejsca}/ustawienia.json"))

    def test_brak_wymuszonych_flag_nadal_jest_roznica(self) -> None:
        uru = self.uruchomienie_nakladki(argv=[f"{self.magazyn_tekst}/wersje/2.1.296/claude", *self.polecenie["argumenty"]])
        niezgodne = self.niezgodne_nakladki(uru)
        self.assertIn("ustawienia i ich źródła", niezgodne)
        self.assertIn("narzędzia", niezgodne)

    def test_inne_narzedzia_niz_wymuszone_to_roznica(self) -> None:
        argv = [f"{self.magazyn_tekst}/wersje/2.1.296/claude", *self.polecenie["argumenty"], "--setting-sources=", "--tools=Bash", "--settings", "{}"]
        self.assertEqual(self.niezgodne_nakladki(self.uruchomienie_nakladki(argv=argv)), ["narzędzia"])

    def test_zmienna_profilu_o_innej_wartosci_to_roznica(self) -> None:
        zmienne = {"DANACO_PROFILE": self.miejsce_nakladki, "DANACO_SKIPPED_HOOKS": "inne"}
        self.assertEqual(self.niezgodne_nakladki(self.uruchomienie_nakladki(zmienne=zmienne)), ["zmienne środowiska"])

    def test_katalog_konta_bez_zmiany_jest_zgodny_tylko_gdy_tak_mowi_profil(self) -> None:
        self.assertEqual(self.elementy(self.uruchomienie_nakladki())["katalog konfiguracji i pamięć"][0], "zgodny")
        del self.odcisk["katalog konfiguracji i pamięć"]
        self.assertIn("katalog konfiguracji i pamięć", self.niezgodne_nakladki(self.uruchomienie_nakladki()))

    def test_asystent_diagnostyki_z_kopia_ustawien_miejsca_jest_zgodny(self) -> None:
        argv = [a for a in self.argv_asystenta()]
        miejsce = {"id": "danaco-official/asystent", "pola": self.pola}
        uru = self.uruchomienie(argv=argv)
        ustawienia = [e for e in cz.elementy_zgodnosci(miejsce, self.zlozone(), uru) if e["element"] == "ustawienia i ich źródła"][0]
        self.assertEqual(ustawienia["wynik"], "zgodny", ustawienia["powod"])

    def argv_asystenta(self) -> list[str]:
        polecenie = json.loads((self.katalog_zlozony / "polecenie.json").read_text(encoding="utf-8"))
        argv = [polecenie["program"], *polecenie["argumenty"]]
        pozycja = argv.index("--settings") + 1
        argv[pozycja] = "/run/danaco-diagnostic/asystent/ustawienia-cli.json"
        return argv
