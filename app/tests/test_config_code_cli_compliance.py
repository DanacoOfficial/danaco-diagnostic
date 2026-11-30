# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Zgodność uruchomienia i raport miejsca w nowym układzie `danaco-<projekt>-config/<miejsce>/` (dziewięć plików JSON): pola wyliczane z plików (`pola_oceny`),
politykę własną daje `izolacja.ukryj_polityke_anthropic` albo niepusty `polityka.json`, instrukcja z `instrukcja.json`, źródła ustawień z `zrodla_ustawien`,
`--strict-mcp-config` z `mcp_tylko_z_miejsca`, zmienne usuwane z `zmienne.json`, nakładka na wywołanie aplikacji (flagi wymuszone i plik ustawień) oraz wiersz raportu.
Konfiguracja złożona jest budowana według `profile_assembly.zloz_nowe` z `danaco-code-cli` (kształt `polecenie.json` i `odcisk.json`)."""

import copy
import json
from pathlib import Path
from typing import Any

from danaco_diagnostic import config_report as cr, config_registry, config_compliance as cz
from danaco_diagnostic.config_launches import RejestrUruchomien

from .base import PrzypadekZKatalogiem, ustawienia_probne
from .config_helpers import skrot_tekstu, uruchomienie_z_polecenia, zapisz_json, zbuduj_magazyn
from .test_config_code_cli_write import ID, zbuduj_repozytorium_nowe

TERAZ = 1_800_000_000.0
NIEZGODNY = "niezgodny"
USTALA_APLIKACJA = "nie dotyczy: ustala aplikacja"
ELEMENTY_APLIKACJI = ("tryb uprawnień", "model", "wysiłek", "konta i tokeny")


def pliki_pelne(zmien: dict[str, dict[str, Any] | None] | None = None) -> dict[str, dict[str, Any]]:
    """Miejsce z modelem (tryb pełny): flagi z `polecenie.json`, bez nakładki na aplikację. `zmien`: plik → nowa zawartość (`None` usuwa plik)."""
    pliki: dict[str, dict[str, Any]] = {
        "profile.json": {
            "nazwa": "Asystent programu diagnostycznego", "serwery": ["danaco-nexus", "danaco-server"], "konto": "admin", "uruchomienie": "terminal", "wersja": "produkcja",
            "model": "claude-opus-5-5", "wysilek": "medium", "zrodla_ustawien": [], "konta_modelu": ["account-1"], "terytorium": {"zakres": "serwer", "komputer": False},
            "izolacja": {"bwrap": False, "ukryj_polityke_anthropic": True},
        },
        "ustawienia.json": {"permissions": {"defaultMode": "bypassPermissions"}},
        "narzedzia.json": {"wbudowane": ["Bash", "Read"], "mcp": [], "mcp_tylko_z_miejsca": True},
        "hooki.json": {"z_polityki_serwera": True},
        "instrukcja.json": {"sposob": "zastap", "przez": "flaga", "podstawa": "danaco-system-prompt-config/diagnostic/asystent/instrukcja.md"},
    }
    for nazwa, dane in (zmien or {}).items():
        if dane is None:
            pliki.pop(nazwa, None)
        else:
            pliki[nazwa] = dane
    return pliki


def pliki_nakladki(zmien: dict[str, dict[str, Any] | None] | None = None) -> dict[str, dict[str, Any]]:
    """Miejsce bez modelu (nakładka na wywołanie aplikacji): model, wysiłek, tryb uprawnień i konta ustala aplikacja."""
    pliki = pliki_pelne()
    for pole in ("model", "wysilek", "konta_modelu"):
        del pliki["profile.json"][pole]
    pliki["profile.json"]["uruchomienie"] = "sesja-wlasciciela"
    for nazwa, dane in (zmien or {}).items():
        if dane is None:
            pliki.pop(nazwa, None)
        else:
            pliki[nazwa] = dane
    return pliki


def elementy_odcisku(pliki: dict[str, dict[str, Any]], pelne: bool) -> dict[str, str]:
    """Opis elementów jak w `elementy_miejsca`: to, co ustala aplikacja, oznacza „nie dotyczy: ustala aplikacja”."""
    miejsce, narzedzia, instrukcja = pliki["profile.json"], pliki.get("narzedzia.json", {}), pliki.get("instrukcja.json", {})
    polityka = pliki.get("polityka.json") or {}
    return {
        "instrukcja systemowa": "zastępuje standardową: --system-prompt-file (100 znaków)" if instrukcja.get("podstawa") else "brak: ustala aplikacja",
        "ustawienia i ich źródła": "miejsce: źródła żadne; --settings miejsca" if "zrodla_ustawien" in miejsce else "aplikacja: --setting-sources; --settings miejsca",
        "tryb uprawnień": "miejsce: bypassPermissions" if pelne else USTALA_APLIKACJA,
        "sandbox": "terytorium serwer",
        "narzędzia": f"miejsce: {len(narzedzia['wbudowane'])} wbudowanych" if "wbudowane" in narzedzia else USTALA_APLIKACJA,
        "serwery MCP": "z listy narzędzi: 0",
        "hooki": "z polityki serwera w ustawieniach miejsca",
        "model": f"miejsce: {miejsce['model']}" if pelne else USTALA_APLIKACJA,
        "wysiłek": f"miejsce: {miejsce['wysilek']}" if miejsce.get("wysilek") else (USTALA_APLIKACJA if not pelne else "domyślny Code CLI"),
        "zmienne środowiska": "miejsce",
        "katalog konfiguracji i pamięć": "domyślne Code CLI",
        "polityka zarządzana": "własna miejsca (polityka.json)" if polityka else "ukryta (pusta polityka miejsca)" if (miejsce.get("izolacja") or {}).get("ukryj_polityke_anthropic") else "serwera",
        "skille i pluginy": "plugin danaco: 0",
        "podagenci i orkiestracja": "wbudowani",
        "konta i tokeny": f"rotacja: {', '.join(miejsce['konta_modelu'])}" if miejsce.get("konta_modelu") else (USTALA_APLIKACJA if not pelne else "nie dotyczy: brak kont"),
    }


def zloz_stan_nowy(magazyn: Path, projekt: str, miejsce: str, pliki: dict[str, dict[str, Any]]) -> Path:
    """Konfiguracja złożona miejsca z nowego układu w magazynie (jak po `zloz`): `polecenie.json` z `tryb` pelne albo nakladka, `odcisk.json` ze skrótami."""
    katalog = magazyn / "profiles" / projekt / miejsce
    identyfikator = f"{projekt}/{miejsce}"
    m, narzedzia, instrukcja = pliki["profile.json"], pliki.get("narzedzia.json", {}), pliki.get("instrukcja.json", {})
    pelne = "model" in m
    ustawienia = str(katalog / "ustawienia.json")
    argumenty: list[str] = []
    wymuszone: dict[str, str] = {}
    if pelne:
        argumenty += ["--model", m["model"]]
        if m.get("wysilek"):
            argumenty += ["--effort", m["wysilek"]]
        if "zrodla_ustawien" in m:
            argumenty += ["--setting-sources", ",".join(m["zrodla_ustawien"])]
        argumenty += ["--settings", ustawienia, "--tools", ",".join(narzedzia["wbudowane"]), "--permission-mode", pliki["ustawienia.json"]["permissions"]["defaultMode"]]
    else:
        if "zrodla_ustawien" in m:
            wymuszone["--setting-sources"] = ",".join(m["zrodla_ustawien"])
        if "wbudowane" in narzedzia:
            wymuszone["--tools"] = ",".join(narzedzia["wbudowane"])
        if narzedzia.get("mcp_tylko_z_miejsca"):
            argumenty.append("--strict-mcp-config")
    if instrukcja.get("podstawa") and instrukcja.get("przez", "flaga") == "flaga":
        argumenty += ["--system-prompt-file" if instrukcja.get("sposob") == "zastap" else "--append-system-prompt-file", str(katalog / "instructions.txt")]
    if narzedzia.get("mcp"):
        argumenty += ["--mcp-config", str(katalog / "mcp.json")]
    if pelne and narzedzia.get("mcp_tylko_z_miejsca"):
        argumenty.append("--strict-mcp-config")
    zmienne = {"DANACO_PROFILE": identyfikator, "CLAUDE_CONFIG_DIR": "<katalog konfiguracji miejsca>", "CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS": "10",
               **(pliki.get("zmienne.json") or {}).get("ustaw", {})}
    polecenie: dict[str, Any] = {
        "miejsce": identyfikator, "program": str(magazyn / "bin" / f"claude-{m['wersja']}"), "argumenty": argumenty, "zmienne": zmienne,
        "zmienne_usun": list((pliki.get("zmienne.json") or {}).get("usun", [])), "tryb": "pelne" if pelne else "nakladka", "konto": m["konto"],
        "uruchomienie": m["uruchomienie"], "izolacja": m.get("izolacja", {}), "terytorium": m["terytorium"],
    }
    if not pelne:
        polecenie["ustawienia"] = ustawienia
        polecenie["aplikacja"] = {"flagi_wymuszone": wymuszone, "narzedzia_mcp_dozwolone": [], "serwery_aplikacji": []}
    polityka = json.dumps(pliki.get("polityka.json") or {}, ensure_ascii=False, indent=2) + "\n"
    pliki_wyniku = {
        "ustawienia.json": "{}\n", "mcp.json": "{}\n", "zmienne.txt": "x=1\n", "jednostka.conf": f"User={m['konto']}\n", "instructions.txt": "Instrukcja.\n",
        "polityka/managed-settings.json": polityka, "polecenie.json": json.dumps(polecenie, ensure_ascii=False) + "\n",
    }
    for nazwa, tresc in pliki_wyniku.items():
        plik = katalog / nazwa
        plik.parent.mkdir(parents=True, exist_ok=True)
        plik.write_text(tresc, encoding="utf-8")
    zapisz_json(katalog / "odcisk.json", {
        "miejsce": identyfikator, "rewizja": "", "wersja_claude": "2.1.296", "uklad": "nowy", "tryb": polecenie["tryb"], "elementy": elementy_odcisku(pliki, pelne),
        "do_uzupelnienia": [], "pliki": {n: skrot_tekstu(t) for n, t in sorted(pliki_wyniku.items())},
    })
    return katalog


class PodstawaNowegoUkladuZgodnosci(PrzypadekZKatalogiem):
    PLIKI = staticmethod(pliki_pelne)

    def setUp(self) -> None:
        super().setUp()
        self.magazyn = self.katalog / "code-cli"
        zbuduj_magazyn(self.magazyn)
        self.pliki = self.PLIKI()
        self.zbuduj()

    def zbuduj(self) -> None:
        """Repozytorium z miejscem w nowym układzie i jego konfiguracja złożona; ponowne wywołanie po zmianie `self.pliki` odtwarza oba."""
        sciezka = self.katalog / "danaco-config"
        if sciezka.exists():
            import shutil
            shutil.rmtree(sciezka)
        self.korzen = zbuduj_repozytorium_nowe(self.katalog, {ID: copy.deepcopy(self.pliki)})
        self.u = ustawienia_probne(self.katalog, danaco_config={"korzen": str(self.korzen), "magazyn": str(self.magazyn), "katalogi_kodu": [str(self.katalog / "projekty")]})
        self.katalog_zlozony = zloz_stan_nowy(self.magazyn, "diagnostic", "asystent", self.pliki)

    def miejsce(self) -> dict[str, Any]:
        wpis = config_registry.wczytaj_rejestr(self.u).miejsca[ID]
        self.assertEqual((wpis["uklad"], wpis["blad"]), ("nowy", None))
        return wpis

    def zlozone(self) -> dict[str, Any]:
        wynik = config_registry.stan_zlozony(self.u, "diagnostic", "asystent")
        assert wynik is not None
        return wynik

    def polecenie(self) -> dict[str, Any]:
        return json.loads((self.katalog_zlozony / "polecenie.json").read_text(encoding="utf-8"))

    def argv(self, polecenie_dodatkowe: list[str] | None = None, bez: tuple[str, ...] = (), zamien: dict[str, str] | None = None) -> list[str]:
        """Wiersz polecenia procesu według konfiguracji złożonej (dla nakładki z flagami wymuszonymi i plikiem ustawień dołożonymi tak, jak robi to nakładka);
        `bez` usuwa flagi razem z wartością (albo samą flagę), `zamien` podmienia ich wartości."""
        polecenie = self.polecenie()
        argv = [polecenie["program"], *polecenie["argumenty"], *(polecenie_dodatkowe or [])]
        if polecenie["tryb"] == "nakladka":
            for flaga, wartosc in polecenie["aplikacja"]["flagi_wymuszone"].items():
                argv += [flaga, wartosc]
            argv += ["--settings", polecenie["ustawienia"], "--model", "claude-opus-5-5", "--permission-mode", "default"]
        for flaga in bez:
            i = argv.index(flaga)
            del argv[i:i + 2 if i + 1 < len(argv) and not argv[i + 1].startswith("--") else i + 1]
        for flaga, wartosc in (zamien or {}).items():
            argv[argv.index(flaga) + 1] = wartosc
        return argv

    def uruchomienie(self, **nadpisania: Any) -> dict[str, Any]:
        nadpisania.setdefault("argv", self.argv())
        return uruchomienie_z_polecenia(self.katalog_zlozony, self.magazyn, **nadpisania)

    def ocen(self, uru: dict[str, Any]) -> dict[str, Any]:
        return cz.ocen_uruchomienie(
            uru, {ID: self.miejsce()}, [], self.zlozone(), str(self.magazyn), {"produkcja": {"wersja": "2.1.296"}, "przedsionek": {"wersja": "2.1.296"}}, "danaco-nexus",
        )

    def wyniki(self, ocena: dict[str, Any]) -> dict[str, str]:
        return {e["element"]: e["wynik"] for e in ocena["elementy"]}

    def niezgodne(self, ocena: dict[str, Any]) -> dict[str, str]:
        return {e["element"]: e["powod"] for e in ocena["elementy"] if e["wynik"] == NIEZGODNY}


class TestPolOceny(PodstawaNowegoUkladuZgodnosci):
    def test_pola_nowego_ukladu_wyliczone_z_plikow(self) -> None:
        miejsce = self.miejsce()
        przed = copy.deepcopy(miejsce)
        pola = cz.pola_oceny(miejsce)
        self.assertEqual((pola.get("rodzaj"), pola["konta"], pola["polityka"], pola["tresc"]), (None, ["account-1"], "wlasna", {"zrodlo": "repozytorium"}))
        self.assertEqual(pola["izolacja"], {"bwrap": False, "ukryj_polityke_anthropic": True}, "pole izolacji zostaje nietknięte")
        self.assertEqual(miejsce, przed, "pola_oceny nie zmienia miejsca")

    def test_polityka_wlasna_z_izolacji_z_pliku_polityki_albo_serwera(self) -> None:
        przypadki = (
            ("ukryj_polityke_anthropic bez polityka.json", {}, True, "wlasna"),
            ("polityka.json bez ukrywania", {"polityka.json": {"language": "polski"}}, False, "wlasna"),
            ("oba", {"polityka.json": {"language": "polski"}}, True, "wlasna"),
            ("pusty polityka.json bez ukrywania", {"polityka.json": {}}, False, "serwera"),
            ("brak polityki i brak ukrywania", {}, False, "serwera"),
        )
        for opis, zmien, ukryj, oczekiwana in przypadki:
            with self.subTest(opis):
                self.pliki = pliki_pelne(zmien)
                self.pliki["profile.json"]["izolacja"] = {"bwrap": False, "ukryj_polityke_anthropic": ukryj}
                self.zbuduj()
                self.assertEqual(cz.pola_oceny(self.miejsce())["polityka"], oczekiwana)

    def test_zrodlo_instrukcji_zalezy_od_instrukcja_json(self) -> None:
        for instrukcja, oczekiwane in (({}, "aplikacja"), ({"sposob": "zastap", "podstawa": ""}, "aplikacja"), ({"bloki": ["x.md"]}, "repozytorium"),
                                      ({"dopisek_wlasciciela": " "}, "aplikacja"), ({"dopisek_wlasciciela": "Pisz krótko."}, "repozytorium")):
            with self.subTest(instrukcja=instrukcja):
                miejsce = {"uklad": "nowy", "pola": {"uruchomienie": "x"}, "pliki": {"instrukcja.json": instrukcja}}
                self.assertEqual(cz.pola_oceny(miejsce)["tresc"]["zrodlo"], oczekiwane)

    def test_dawny_uklad_zostaje_bez_zmian(self) -> None:
        dawne = {"uklad": "dawny", "pola": {"rodzaj": "asystent-aplikacji", "konta": ["a"], "polityka": "serwera", "tresc": {"zrodlo": "aplikacja"}, "izolacja": {"ukryj_polityke_anthropic": True}}}
        self.assertEqual(cz.pola_oceny(dawne), dawne["pola"])
        self.assertEqual(cz.pola_oceny({"pola": None}), {})


class TestZgodnosciPelnego(PodstawaNowegoUkladuZgodnosci):
    def test_uruchomienie_wedlug_konfiguracji_jest_zgodne_we_wszystkich_elementach(self) -> None:
        ocena = self.ocen(self.uruchomienie())
        self.assertEqual(self.niezgodne(ocena), {})
        self.assertEqual(ocena["status"], "zgodne")
        wyniki = self.wyniki(ocena)
        self.assertEqual((wyniki["model"], wyniki["polityka zarządzana"], wyniki["konta i tokeny"], wyniki["ustawienia i ich źródła"]), ("zgodny",) * 4)

    def test_ukryj_polityke_anthropic_wymaga_polityki_miejsca_w_procesie(self) -> None:
        # Pusta polityka miejsca przy ukrytej polityce serwera: brak pliku w procesie (pusty tmpfs) daje to samo co pusty plik.
        self.assertNotIn("polityka zarządzana", self.niezgodne(self.ocen(self.uruchomienie(managed_settings_digest=None))))
        self.assertIn("różni się", self.niezgodne(self.ocen(self.uruchomienie(managed_settings_digest="inny")))["polityka zarządzana"])
        self.pliki["polityka.json"] = {"env": {"DISABLE_TELEMETRY": "1"}}
        self.zbuduj()
        self.assertIn("polityka zarządzana", self.niezgodne(self.ocen(self.uruchomienie(managed_settings_digest=None))))

    def test_polityka_serwera_jest_nieweryfikowalna_a_polityka_json_wymaga_skrotu(self) -> None:
        self.pliki["profile.json"]["izolacja"] = {"bwrap": False, "ukryj_polityke_anthropic": False}
        self.zbuduj()
        self.assertEqual(self.wyniki(self.ocen(self.uruchomienie()))["polityka zarządzana"], "nieweryfikowalny")
        self.pliki["polityka.json"] = {"env": {"DISABLE_TELEMETRY": "1"}}
        self.zbuduj()
        self.assertEqual(self.wyniki(self.ocen(self.uruchomienie()))["polityka zarządzana"], "zgodny")
        self.assertIn("różni się", self.niezgodne(self.ocen(self.uruchomienie(managed_settings_digest=skrot_tekstu("{}\n"))))["polityka zarządzana"])

    def test_zrodla_ustawien_miejsca_sa_oczekiwane_we_fladze(self) -> None:
        self.pliki["profile.json"]["zrodla_ustawien"] = ["user", "project"]
        self.zbuduj()
        self.assertEqual(self.niezgodne(self.ocen(self.uruchomienie())), {})
        pusta = self.niezgodne(self.ocen(self.uruchomienie(argv=self.argv(zamien={"--setting-sources": ""}))))
        self.assertIn("'' zamiast 'user,project'", pusta["ustawienia i ich źródła"])
        self.assertIn("ustawienia i ich źródła", self.niezgodne(self.ocen(self.uruchomienie(argv=self.argv(bez=("--setting-sources",))))))

    def test_puste_zrodla_ustawien_wymagaja_pustej_flagi(self) -> None:
        self.assertIn('brak --setting-sources ""', self.niezgodne(self.ocen(self.uruchomienie(argv=self.argv(zamien={"--setting-sources": "user"}))))["ustawienia i ich źródła"])

    def test_brak_strict_mcp_jest_niezgodnoscia_tylko_gdy_miejsce_go_wymaga(self) -> None:
        self.assertIn("serwery MCP", self.niezgodne(self.ocen(self.uruchomienie(argv=self.argv(bez=("--strict-mcp-config",))))))
        self.pliki["narzedzia.json"]["mcp_tylko_z_miejsca"] = False
        self.zbuduj()
        ocena = self.ocen(self.uruchomienie(argv=self.argv()))
        self.assertEqual((self.niezgodne(ocena), self.wyniki(ocena)["serwery MCP"]), ({}, "zgodny"))

    def test_plik_mcp_aplikacji_jest_zgodny_tylko_dla_serwerow_aplikacji_miejsca(self) -> None:
        """e-kancelaria/lexaipro: silnik dokłada własny plik serwera lex-baza-prawa obok plików miejsca."""
        dodatkowy = ["--mcp-config", "/etc/danaco/secrets/aplikacja/mcp-lex.json"]
        self.assertIn("plik MCP", self.niezgodne(self.ocen(self.uruchomienie(argv=self.argv(dodatkowy))))["serwery MCP"])
        self.pliki["narzedzia.json"]["mcp_aplikacji"] = ["lex-baza-prawa"]
        self.pliki["narzedzia.json"]["mcp"] = ["mcp__lex-baza-prawa"]
        self.zbuduj()
        ocena = self.ocen(self.uruchomienie(argv=self.argv(dodatkowy)))
        self.assertEqual(self.wyniki(ocena)["serwery MCP"], "zgodny")
        self.assertNotIn("serwery MCP", self.niezgodne(ocena))

    def test_zmienne_usuwane_przez_miejsce_nie_moga_byc_w_srodowisku_procesu(self) -> None:
        self.pliki["zmienne.json"] = {"ustaw": {}, "usun": ["ANTHROPIC_BASE_URL"]}
        self.zbuduj()
        self.assertEqual(self.niezgodne(self.ocen(self.uruchomienie())), {})
        polecenie = self.polecenie()
        zmienne = {k: v for k, v in polecenie["zmienne"].items() if not v.startswith("<")}
        niezgodne = self.niezgodne(self.ocen(self.uruchomienie(zmienne={**zmienne, "ANTHROPIC_BASE_URL": "https://obcy.example"})))
        self.assertIn("ANTHROPIC_BASE_URL", niezgodne["zmienne środowiska"])

    def test_konta_modelu_decyduja_o_ocenie_kont_i_tokenow(self) -> None:
        self.assertEqual(self.wyniki(self.ocen(self.uruchomienie(uwierzytelnienie="klucz-api")))["konta i tokeny"], NIEZGODNY)
        self.pliki["profile.json"]["konta_modelu"] = []
        self.zbuduj()
        self.assertEqual(self.wyniki(self.ocen(self.uruchomienie(uwierzytelnienie="klucz-api")))["konta i tokeny"], "nie_dotyczy")

    def test_wysilek_nieustawiony_to_nie_dotyczy(self) -> None:
        del self.pliki["profile.json"]["wysilek"]
        self.zbuduj()
        ocena = self.ocen(self.uruchomienie())
        self.assertEqual(self.wyniki(ocena)["wysiłek"], "nie_dotyczy")
        self.assertIn("domyślny Code CLI", next(e["powod"] for e in ocena["elementy"] if e["element"] == "wysiłek"))


class TestInstrukcjiNowegoUkladu(PodstawaNowegoUkladuZgodnosci):
    def instrukcja(self, ocena: dict[str, Any]) -> dict[str, str]:
        return next(e for e in ocena["elementy"] if e["element"] == "instrukcja systemowa")

    def test_zastap_wymaga_pliku_instrukcji_z_polecenia(self) -> None:
        self.assertEqual(self.instrukcja(self.ocen(self.uruchomienie()))["wynik"], "zgodny")
        self.assertEqual(self.instrukcja(self.ocen(self.uruchomienie(argv=self.argv(bez=("--system-prompt-file",)))))["wynik"], NIEZGODNY)
        self.assertEqual(self.instrukcja(self.ocen(self.uruchomienie(argv=self.argv(zamien={"--system-prompt-file": "/inny/plik.txt"}))))["wynik"], NIEZGODNY)

    def test_dopisz_oczekuje_dopisanej_instrukcji_a_zastepujaca_jest_niezgodna(self) -> None:
        self.pliki["instrukcja.json"]["sposob"] = "dopisz"
        self.zbuduj()
        self.assertEqual(self.instrukcja(self.ocen(self.uruchomienie()))["wynik"], "zgodny")
        zastepujaca = self.argv()
        zastepujaca[zastepujaca.index("--append-system-prompt-file")] = "--system-prompt-file"
        ocena = self.instrukcja(self.ocen(self.uruchomienie(argv=zastepujaca)))
        self.assertEqual(ocena["wynik"], NIEZGODNY)
        self.assertIn("tylko dopisuje", ocena["powod"])

    def test_dopisana_instrukcja_przy_zastapieniu_jest_niezgodna(self) -> None:
        dopisana = self.argv()
        dopisana[dopisana.index("--system-prompt-file")] = "--append-system-prompt-file"
        ocena = self.instrukcja(self.ocen(self.uruchomienie(argv=dopisana)))
        self.assertEqual(ocena["wynik"], NIEZGODNY)
        self.assertIn("tylko dopisana", ocena["powod"])

    def test_instrukcja_przez_hook_jest_nieweryfikowalna_z_procesu(self) -> None:
        self.pliki["instrukcja.json"]["przez"] = "hook"
        self.zbuduj()
        self.assertNotIn("--system-prompt-file", self.polecenie()["argumenty"])
        ocena = self.instrukcja(self.ocen(self.uruchomienie()))
        self.assertEqual(ocena["wynik"], "nieweryfikowalny")
        self.assertIn("hook", ocena["powod"])

    def test_pusty_instrukcja_json_to_instrukcja_aplikacji(self) -> None:
        self.pliki["instrukcja.json"] = {}
        self.zbuduj()
        for argv in (self.argv(), [*self.argv(), "--system-prompt-file", "/aplikacja/instrukcja.txt"]):
            with self.subTest(argv=argv[-1]):
                self.assertEqual(self.instrukcja(self.ocen(self.uruchomienie(argv=argv)))["wynik"], "nie_dotyczy")


class TestNakladkiNaAplikacje(PodstawaNowegoUkladuZgodnosci):
    PLIKI = staticmethod(pliki_nakladki)

    def test_nakladka_jest_zgodna_a_elementy_aplikacji_to_nie_dotyczy(self) -> None:
        self.assertEqual(self.polecenie()["tryb"], "nakladka")
        self.assertNotIn("--settings", self.polecenie()["argumenty"])
        ocena = self.ocen(self.uruchomienie())
        self.assertEqual(self.niezgodne(ocena), {})
        wyniki = self.wyniki(ocena)
        for element in ELEMENTY_APLIKACJI:
            self.assertEqual(wyniki[element], "nie_dotyczy", element)
        self.assertEqual((wyniki["narzędzia"], wyniki["ustawienia i ich źródła"], wyniki["polityka zarządzana"]), ("zgodny", "zgodny", "zgodny"))

    def test_oczekiwane_flagi_nakladki_obejmuja_wymuszone_i_plik_ustawien(self) -> None:
        oczekiwane = cz.oczekiwane_flagi(self.polecenie())
        self.assertEqual((oczekiwane["setting_sources"], oczekiwane["narzedzia"], oczekiwane["strict_mcp"]), ("", ["Bash", "Read"], True))
        self.assertEqual(oczekiwane["ustawienia"], self.polecenie()["ustawienia"])

    def test_flagi_wymuszone_nakladki_sa_sprawdzane(self) -> None:
        niezgodne = self.niezgodne(self.ocen(self.uruchomienie(argv=self.argv(zamien={"--tools": "Bash,Read,Write"}))))
        self.assertIn("narzędzia", niezgodne)
        self.assertIn("ustawienia i ich źródła", self.niezgodne(self.ocen(self.uruchomienie(argv=self.argv(zamien={"--setting-sources": "user"})))))
        self.assertIn("ustawienia i ich źródła", self.niezgodne(self.ocen(self.uruchomienie(argv=self.argv(bez=("--settings",))))))

    def test_nakladka_bez_zrodel_ustawien_w_miejscu_zostawia_je_aplikacji(self) -> None:
        del self.pliki["profile.json"]["zrodla_ustawien"]
        self.zbuduj()
        self.assertEqual(self.polecenie()["aplikacja"]["flagi_wymuszone"], {"--tools": "Bash,Read"})
        ocena = self.ocen(self.uruchomienie(argv=[*self.argv(), "--setting-sources", "user,project"]))
        self.assertEqual(self.niezgodne(ocena), {})

    def test_nakladka_bez_listy_narzedzi_zostawia_narzedzia_aplikacji(self) -> None:
        del self.pliki["narzedzia.json"]["wbudowane"]
        self.zbuduj()
        self.assertEqual(self.wyniki(self.ocen(self.uruchomienie(argv=[*self.argv(), "--tools", "Bash,Read,Write,Edit"])))["narzędzia"], "nie_dotyczy")

    def test_dawny_uklad_bez_nakladki_nie_dostaje_dodatkowych_flag(self) -> None:
        polecenie = {"program": "claude", "argumenty": ["--model", "m", "--setting-sources", ""], "aplikacja": {"flagi_wymuszone": {"--tools": "Bash"}}, "ustawienia": "/x/ustawienia.json"}
        oczekiwane = cz.oczekiwane_flagi(polecenie)
        self.assertEqual((oczekiwane["narzedzia"], oczekiwane["ustawienia"]), (None, None))


class TestRaportuNowegoUkladu(PodstawaNowegoUkladuZgodnosci):
    def setUp(self) -> None:
        super().setUp()
        (self.katalog / "projekty").mkdir(exist_ok=True)
        self.rejestr = RejestrUruchomien(lambda: self.u.katalog_danych_config, lambda: 30, zegar=lambda: TERAZ)

    def dodaj(self, **nadpisania: Any) -> dict[str, Any]:
        nadpisania.setdefault("argv", self.argv())
        rekord = uruchomienie_z_polecenia(self.katalog_zlozony, self.magazyn, pid=7001, start=TERAZ - 600, **nadpisania)
        rekord["wykryto"] = TERAZ - 600
        self.rejestr.dodaj(rekord, "zdarzenie")
        return rekord

    def wiersz(self) -> dict[str, Any]:
        return next(w for w in cr.raport_serwera(self.u, TERAZ)["miejsca"] if w["id"] == ID)

    def test_wiersz_miejsca_ma_pola_z_plikow_nowego_ukladu(self) -> None:
        self.dodaj()
        wiersz = self.wiersz()
        self.assertEqual((wiersz["zrodlo"], wiersz["uklad"], wiersz["rodzaj"], wiersz["konta_claude"]), ("rejestr", "nowy", None, ["account-1"]))
        self.assertEqual((wiersz["model"], wiersz["wysilek"], wiersz["konto"], wiersz["tresc_zrodlo"]), ("claude-opus-5-5", "medium", "admin", "repozytorium"))
        self.assertEqual((wiersz["polityka"], wiersz["ukryj_polityke_anthropic"]), ("wlasna", True))
        self.assertEqual((wiersz["zgodnosc"]["status"], len(wiersz["zgodnosc"]["elementy"])), ("zgodne", 15))
        self.assertEqual(wiersz["sekcje"], {})

    def test_miejsce_bez_uruchomien_ma_elementy_z_odcisku(self) -> None:
        wiersz = self.wiersz()
        self.assertEqual((wiersz["zgodnosc"]["status"], wiersz["uklad"]), ("bez-uruchomien", "nowy"))
        po_elemencie = {e["element"]: e for e in wiersz["zgodnosc"]["elementy"]}
        self.assertEqual(po_elemencie["polityka zarządzana"]["powod"], "ukryta (pusta polityka miejsca)")

    def test_niezgodne_uruchomienie_nowego_miejsca(self) -> None:
        self.dodaj(argv=self.argv(zamien={"--model": "claude-sonnet-5-5"}))
        wiersz = self.wiersz()
        self.assertEqual((wiersz["zgodnosc"]["status"], wiersz["uruchomienia"]["niezgodne"]), ("niezgodne", 1))

    def test_polityka_wiersza_bez_polityki_miejsca_to_polityka_serwera(self) -> None:
        self.pliki["profile.json"]["izolacja"] = {"bwrap": False}
        self.zbuduj()
        wiersz = self.wiersz()
        self.assertEqual((wiersz["polityka"], wiersz["ukryj_polityke_anthropic"]), ("serwera", False))
        self.pliki["polityka.json"] = {"language": "polski"}
        self.zbuduj()
        self.assertEqual(self.wiersz()["polityka"], "wlasna")

    def test_nakladka_w_raporcie_nie_ma_niezgodnosci_aplikacji(self) -> None:
        self.pliki = pliki_nakladki()
        self.zbuduj()
        self.dodaj()
        wiersz = self.wiersz()
        self.assertEqual((wiersz["zgodnosc"]["status"], wiersz["rodzaj"], wiersz["konta_claude"], wiersz["model"]), ("zgodne", None, [], None))

    def test_dawny_uklad_w_raporcie_ma_uklad_dawny_i_polityke_z_pola(self) -> None:
        from .config_helpers import MIEJSCE_ASYSTENT, zbuduj_repozytorium, zloz_stan

        katalog = self.katalog / "dawny"
        katalog.mkdir()
        pola = {**copy.deepcopy(MIEJSCE_ASYSTENT), "tresc": {"zrodlo": "repozytorium"}}
        korzen = zbuduj_repozytorium(katalog, {ID: pola}, {ID: {"instrukcja": "Pracuj."}})
        zloz_stan(self.magazyn, "diagnostic", "asystent", pola)
        u = ustawienia_probne(katalog, danaco_config={"korzen": str(korzen), "magazyn": str(self.magazyn), "katalogi_kodu": [str(katalog / "projekty")]})
        wiersz = next(w for w in cr.raport_serwera(u, TERAZ)["miejsca"] if w["id"] == ID)
        self.assertEqual((wiersz["uklad"], wiersz["rodzaj"], wiersz["konta_claude"], wiersz["polityka"]), ("dawny", "asystent-aplikacji", ["konto-1", "konto-2"], "wlasna"))
