"""Katalog opcji i opis pól miejsca oraz nakładanie zmian: wybór z list, granice, pola nieedytowalne, zapis plików w układzie repozytorium."""

import ast
import copy
import json
import unittest
from pathlib import Path

from danaco_diagnostic import config_katalog as ck
from danaco_diagnostic import config_zmiany as cz
from danaco_diagnostic.domeny.konfiguracja_code_cli.miejsca import katalog, wartosci, zmiany as modul_zmian
from danaco_diagnostic.ustawienia import z_slownika
from danaco_diagnostic.uwierzytelnianie import BladAkcji

from .podstawa import PrzypadekZKatalogiem
from .pomoce_config import MIEJSCE_ASYSTENT, MODELE, NARZEDZIA, serializuj_miejsce, zapisz_json, zbuduj_repozytorium


class PodstawaKatalogu(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.korzen = zbuduj_repozytorium(self.katalog)
        tokeny = self.katalog / "tokeny"
        tokeny.mkdir()
        for nazwa in ("konto-2", "konto-10", "konto-1"):
            (tokeny / nazwa).write_text("token\n", encoding="utf-8")
        self.u = z_slownika({
            "serwer": "danaco-nexus", "wyjscie": str(self.katalog / "wyjscie"), "danaco_config": {"korzen": str(self.korzen)},
            "asystent": {"tokeny": str(tokeny)}, "sasiedzi": [],
        })
        self.katalog_opcji = ck.zbuduj(self.u)
        self.opisy = self.katalog_opcji["pola"]
        self.modele = self.katalog_opcji["opcje"]["modele"]
        self.pola = copy.deepcopy(MIEJSCE_ASYSTENT)

    def zastosuj(self, zmiany: dict) -> tuple[dict, list]:
        return cz.zastosuj_pola(self.pola, zmiany, self.opisy, self.modele)

    def odmowa(self, zmiany: dict) -> BladAkcji:
        with self.assertRaises(BladAkcji) as kontekst:
            self.zastosuj(zmiany)
        return kontekst.exception


class TestKatalogu(PodstawaKatalogu):
    def test_listy_z_modulu_profili_i_systemu(self) -> None:
        opcje = self.katalog_opcji["opcje"]
        # A05-10: modele i narzędzia z plików `opcje/` repozytorium (z wersją minimalną i wysiłkami), nie z listy wpisanej w kod.
        self.assertEqual([m["wartosc"] for m in opcje["modele"]], [m["nazwa"] for m in MODELE])
        self.assertEqual([m["od_wersji"] for m in opcje["modele"]], ["2.1.289", "2.1.289", "2.1.293"])
        self.assertEqual(opcje["modele"][2]["wysilki"], ["low", "medium"])
        self.assertEqual([n["wartosc"] for n in opcje["narzedzia"]], NARZEDZIA)
        self.assertNotIn("mcp", opcje)
        self.assertEqual(opcje["narzedzia_mcp"], [])
        self.assertEqual([r["wartosc"] for r in opcje["rodzaje"]], ["asystent-aplikacji"])
        self.assertEqual([k["wartosc"] for k in opcje["konta_claude"]], ["konto-1", "konto-2", "konto-10"])
        self.assertEqual([w["wartosc"] for w in opcje["wysilki"]], ["low", "medium", "high", "xhigh", "max"])
        self.assertEqual([s["wartosc"] for s in opcje["serwery"]], ["danaco-nexus"])

    def test_modele_z_pliku_opcji_uzyte_w_miejscach_i_zapas_na_brak_pliku(self) -> None:
        """Model wpisany w miejscu, a nieobecny w `opcje/modele.json`, zostaje na liście (wartość z pliku nie jest „spoza listy”); bez pliku obowiązuje zapas w kodzie,
        a pusta lista w pliku to pusta lista wyboru."""
        opcje_dir = self.korzen / "danaco-code-cli-config" / "opcje"
        zapisz_json(opcje_dir / "modele.json", ["claude-sonnet-5-5", {"nazwa": "claude-nowy-6", "od_wersji": "2.2.0", "wysilki": ["high", "nieznany"]}, {"zle": 1}])
        modele = ck.zbuduj(self.u)["opcje"]["modele"]
        self.assertEqual(modele, [{"wartosc": "claude-sonnet-5-5", "od_wersji": None, "wysilki": ["low", "medium", "high", "xhigh", "max"]},
                                  {"wartosc": "claude-nowy-6", "od_wersji": "2.2.0", "wysilki": ["high"]},
                                  {"wartosc": "claude-opus-5-5", "od_wersji": None, "wysilki": ["low", "medium", "high", "xhigh", "max"]}])
        (opcje_dir / "modele.json").unlink()
        (opcje_dir / "narzedzia.json").write_text("[]\n", encoding="utf-8")
        opcje = ck.zbuduj(self.u)["opcje"]
        self.assertEqual([m["wartosc"] for m in opcje["modele"]], list(ck.MODELE_ZAPASOWE))
        self.assertEqual(opcje["narzedzia"], [])
        (opcje_dir / "narzedzia.json").write_text("nie json", encoding="utf-8")
        self.assertEqual([n["wartosc"] for n in ck.zbuduj(self.u)["opcje"]["narzedzia"]], list(ck.NARZEDZIA_ZAPASOWE))

    def test_narzedzia_mcp_z_profili_bez_powtorzen(self) -> None:
        profile = self.korzen / "danaco-code-cli-config" / "profile"
        zapisz_json(profile / "asystent-aplikacji" / "profil.json", {"opis": "Asystent.", "narzedzia_mcp": ["mcp__danaco-programs__lista", "mcp__danaco-programs__opis"]})
        zapisz_json(profile / "sesja-wlasciciela" / "profil.json", {"narzedzia_mcp": ["mcp__danaco-programs__opis", "mcp__danaco-programs__uruchom"]})
        opcje = ck.zbuduj(self.u)["opcje"]
        self.assertEqual([n["wartosc"] for n in opcje["narzedzia_mcp"]], ["mcp__danaco-programs__lista", "mcp__danaco-programs__opis", "mcp__danaco-programs__uruchom"])

    def test_pola_bez_listy_wyboru_i_z_profilu_rodzaju_sa_nieedytowalne_z_powodem(self) -> None:
        po_nazwie = {p["pole"]: p for p in self.opisy}
        self.assertFalse(po_nazwie["hooki"]["edytowalne"])
        self.assertIn("profilu rodzaju", po_nazwie["hooki"]["powod"])
        for pole, typ in (("terytorium.zapis", "sciezki"), ("terytorium.odczyt", "sciezki"), ("terytorium.ukryte", "sciezki"), ("terytorium.siec", "adresy")):
            self.assertEqual((po_nazwie[pole]["typ"], po_nazwie[pole]["edytowalne"]), (typ, True), pole)
            self.assertNotIn("opcje", po_nazwie[pole], "wpisy terytorium nie mają listy wyboru")
        for pole in ("model", "narzedzia", "uprawnienia.tryb", "konta", "pamiec.dni", "tresc.dynamiczne"):
            self.assertTrue(po_nazwie[pole]["edytowalne"], pole)
        self.assertFalse(po_nazwie["zmienne"]["edytowalne"])

    def test_plik_w_zniesionym_katalogu_opcji_nie_wlacza_pola(self) -> None:
        zapisz_json(self.korzen / "danaco-code-cli-config" / "opcje" / "hooki.json", ["blokada-sekretow", {"nazwa": "kontrola-zapisu", "opis": "Kontrola zapisu"}])
        po_nazwie = {p["pole"]: p for p in ck.zbuduj(self.u)["pola"]}
        self.assertFalse(po_nazwie["hooki"]["edytowalne"])
        self.assertNotIn("opcje", po_nazwie["hooki"])

    def test_opisy_sekcji(self) -> None:
        self.assertEqual([s["sekcja"] for s in self.katalog_opcji["sekcje"]], ["tozsamosc", "instrukcja", "zasady", "styl", "produkt"])


class TestZmianPol(PodstawaKatalogu):
    def test_zmiana_wyboru_listy_liczby_i_logiczna(self) -> None:
        nowe, roznice = self.zastosuj({
            "model": "claude-sonnet-5-5", "narzedzia": ["Read", "Bash"], "limity.kroki": 20, "agenci.wbudowani": True, "uprawnienia.tryb": "plan", "konta": ["konto-2", "konto-1"],
        })
        self.assertEqual(nowe["model"], "claude-sonnet-5-5")
        self.assertEqual(nowe["narzedzia"], ["Bash", "Read"])
        self.assertEqual((nowe["limity"], nowe["agenci"]["wbudowani"], nowe["uprawnienia"]["tryb"]), ({"czas_s": 900, "kroki": 20}, True, "plan"))
        self.assertEqual(nowe["konta"], ["konto-2", "konto-1"])
        self.assertEqual({r["pole"] for r in roznice}, {"model", "narzedzia", "limity.kroki", "agenci.wbudowani", "uprawnienia.tryb", "konta"})
        self.assertEqual(self.pola["model"], "claude-opus-5-5")

    def test_izolacja_miejsca_jest_polem_do_pokazania_i_zmiany_bez_gubienia_sasiada(self) -> None:
        opisy = {o["pole"]: o for o in self.opisy}
        for pole in ("izolacja.bwrap", "izolacja.ukryj_polityke_anthropic"):
            self.assertEqual((opisy[pole]["typ"], opisy[pole]["edytowalne"]), ("logiczny", True), pole)
        self.pola["izolacja"] = {"ukryj_polityke_anthropic": True}
        nowe, roznice = self.zastosuj({"izolacja.bwrap": True})
        self.assertEqual(nowe["izolacja"], {"ukryj_polityke_anthropic": True, "bwrap": True})
        self.assertEqual([(r["pole"], r["bylo"], r["jest"]) for r in roznice], [("izolacja.bwrap", None, True)])
        self.assertEqual(self.pola["izolacja"], {"ukryj_polityke_anthropic": True}, "wejście nie jest zmieniane")

    def test_zmiana_do_tej_samej_wartosci_nie_jest_roznica(self) -> None:
        nowe, roznice = self.zastosuj({"model": "claude-opus-5-5", "pamiec.dni": 30})
        self.assertEqual((roznice, nowe), ([], self.pola))

    def test_wartosci_spoza_katalogu_i_zle_typy_sa_odrzucone(self) -> None:
        zle = [
            {"model": "claude-nieznany"}, {"narzedzia": ["Read", "Format"]}, {"narzedzia": "Read"}, {"narzedzia": ["Read", "Read"]}, {"serwery": []},
            {"limity.kroki": 0}, {"limity.kroki": True}, {"limity.kroki": "5"}, {"pamiec.dni": 366}, {"agenci.wbudowani": "tak"}, {"uprawnienia.tryb": "root"},
            {"nazwa": ""}, {"nazwa": 5}, {"nie.ma.takiego": 1}, {"wysilek": "ogromny"}, {"konta": ["konto-99"]},
        ]
        for zmiany in zle:
            with self.subTest(zmiany=zmiany):
                self.assertEqual(self.odmowa(zmiany).kod, "zle-zadanie")

    def test_pola_nieedytowalne_sa_odrzucone_z_powodem(self) -> None:
        for pole in ("hooki", "zmienne", "wyjatek"):
            with self.subTest(pole=pole):
                blad = self.odmowa({pole: []})
                self.assertEqual(blad.kod, "cel-niedozwolony")
                self.assertIn("nie jest teraz edytowalne", blad.komunikat)

    def test_skille_nie_sa_juz_pozycja_nieedytowalna_pliku_miejsca(self) -> None:
        self.assertNotIn("skille", {p["pole"] for p in self.opisy})

    def test_sciezki_terytorium_zapis_przez_zmiane_pol(self) -> None:
        self.pola["terytorium"] = {"zakres": "projekt", "komputer": False}
        nowe, roznice = self.zastosuj({"terytorium.zapis": ["/danaco-server/danaco-projects/x", " /tmp/y "], "terytorium.siec": ["10.0.0.0/8", "localhost"]})
        self.assertEqual(nowe["terytorium"]["zapis"], ["/danaco-server/danaco-projects/x", "/tmp/y"])
        self.assertEqual(nowe["terytorium"]["siec"], ["10.0.0.0/8", "localhost"])
        self.assertEqual({r["pole"] for r in roznice}, {"terytorium.zapis", "terytorium.siec"})

    def test_pusta_lista_wpisow_przy_braku_pola_nie_jest_zmiana_a_przy_istniejacym_czysci(self) -> None:
        self.pola["terytorium"] = {"zakres": "projekt", "komputer": False}
        nowe, roznice = self.zastosuj({"terytorium.odczyt": []})
        self.assertEqual((roznice, nowe), ([], self.pola))
        self.pola["terytorium"]["odczyt"] = ["/opt/a"]
        nowe, roznice = self.zastosuj({"terytorium.odczyt": []})
        self.assertEqual(nowe["terytorium"]["odczyt"], [])
        self.assertEqual([(r["pole"], r["bylo"], r["jest"]) for r in roznice], [("terytorium.odczyt", ["/opt/a"], [])])
        nowe, _ = self.zastosuj({"terytorium.odczyt": None})
        self.assertNotIn("odczyt", nowe["terytorium"])

    def test_zle_wpisy_terytorium_sa_odrzucone_z_powodem(self) -> None:
        self.pola["terytorium"] = {"zakres": "projekt", "komputer": False}
        zle = {
            "terytorium.zapis": [["wzgledna/sciezka"], ["/a/../b"], ["/a//b"], ["/a/b/"], ["/a/./b"], ["/"], ["/z spacja"], ["/a", "/a"], ["/a", " /a "], [""], ["  "], [5], "/a", ["/" + "x" * 5000]],
            "terytorium.siec": [["nie-adres"], ["10.0.0.0/99"], ["10.0.0.1", "10.0.0.1"], ["http://x"], "localhost"],
        }
        for pole, listy in zle.items():
            for lista in listy:
                with self.subTest(pole=pole, lista=str(lista)[:40]):
                    self.assertEqual(self.odmowa({pole: lista}).kod, "zle-zadanie")
        self.assertIn("..", self.odmowa({"terytorium.ukryte": ["/a/../b"]}).komunikat)
        self.assertIn("dwa razy", self.odmowa({"terytorium.zapis": ["/a", "/a"]}).komunikat)
        self.assertIn("pełna", self.odmowa({"terytorium.zapis": ["a/b"]}).komunikat)

    def test_za_wiele_wpisow_jest_odrzucone(self) -> None:
        self.pola["terytorium"] = {"zakres": "projekt", "komputer": False}
        self.assertEqual(self.odmowa({"terytorium.zapis": [f"/a/{n}" for n in range(ck.MAKS_WPISOW + 1)]}).kod, "zle-zadanie")

    def test_zakres_serwer_nie_przyjmuje_wpisow_terytorium(self) -> None:
        self.pola["terytorium"] = {"zakres": "serwer", "komputer": False}
        blad = self.odmowa({"terytorium.zapis": ["/tmp/a"]})
        self.assertEqual(blad.kod, "zle-zadanie")
        self.assertIn("Zakres terytorium „serwer”", blad.komunikat)
        nowe, _ = self.zastosuj({"terytorium.zakres": "projekt", "terytorium.zapis": ["/tmp/a"]})
        self.assertEqual(nowe["terytorium"]["zakres"], "projekt")

    def test_uzgodnienie_podagentow_i_flag_aplikacji_z_polami(self) -> None:
        pliki = {"profile.json": {"model": "claude-opus-5-5"}, "zmienne.json": {"ustaw": {"CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS": "20", "INNA": "1"}},
                 "flagi.json": {"ustaw": {}, "usun_z_aplikacji": {"--plugin-dir": "/x/"}}}
        roznice = [{"pole": "limity.podagenci_rownolegle", "jest": 5}, {"pole": "model", "jest": "claude-opus-5-5"}]
        nowe, dodatkowe = cz.uzgodnij_pliki_z_polami(pliki, roznice)
        self.assertEqual(nowe["zmienne.json"]["ustaw"], {"CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS": "5", "INNA": "1"})
        self.assertNotIn("usun_z_aplikacji", nowe["flagi.json"])
        self.assertEqual([r["bylo"] for r in dodatkowe], ["20", {"--plugin-dir": "/x/"}])
        self.assertEqual(pliki["zmienne.json"]["ustaw"]["CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS"], "20")
        # Bez zmiany pola albo bez wpisów do uzgodnienia nic się nie zmienia.
        bez, brak = cz.uzgodnij_pliki_z_polami(pliki, [{"pole": "nazwa", "jest": "x"}])
        self.assertEqual((bez, brak), (pliki, []))

    def test_wysilek_bez_modelu_w_nowym_ukladzie_jest_odrzucony_z_powodem(self) -> None:
        self.pola.update({"uruchomienie": "sesja-wlasciciela"})
        self.pola.pop("model", None)
        self.pola.pop("rodzaj", None)
        blad = self.odmowa({"wysilek": "high"})
        self.assertEqual(blad.kod, "zle-zadanie")
        self.assertIn("Wysiłek wymaga wybranego modelu", blad.komunikat)

    def test_przejscie_na_zakres_serwer_usuwa_puste_pole_siec(self) -> None:
        self.pola["terytorium"] = {"zakres": "projekt", "komputer": False, "siec": ["10.0.0.0/8"]}
        nowe, _ = self.zastosuj({"terytorium.zakres": "serwer", "terytorium.siec": []})
        self.assertEqual(nowe["terytorium"], {"zakres": "serwer", "komputer": False})

    def test_zmiany_musza_byc_obiektem(self) -> None:
        with self.assertRaises(BladAkcji):
            cz.zastosuj_pola(self.pola, ["model"], self.opisy, self.modele)

    def test_wysilek_musi_pasowac_do_modelu(self) -> None:
        # Poziomy wysiłku modelu pochodzą z `opcje/modele.json` (A05-10): haiku ma tam tylko low i medium.
        haiku = next(m for m in self.modele if m["wartosc"] == "claude-haiku-5-5")
        self.assertEqual(haiku["wysilki"], ["low", "medium"])
        with self.assertRaises(BladAkcji) as kontekst:
            self.zastosuj({"model": "claude-haiku-5-5", "wysilek": "max"})
        self.assertIn("nie jest dostępny dla modelu claude-haiku-5-5", kontekst.exception.komunikat)
        nowe, _ = self.zastosuj({"model": "claude-haiku-5-5", "wysilek": "low"})
        self.assertEqual(nowe["wysilek"], "low")

    def test_usuniecie_pola_opcjonalnego(self) -> None:
        nowe, roznice = self.zastosuj({"wysilek": None, "tresc.dynamiczne": None})
        self.assertNotIn("wysilek", nowe)
        self.assertEqual([r["pole"] for r in roznice], ["wysilek"])
        with self.assertRaises(BladAkcji):
            self.zastosuj({"nazwa": None})

    def test_tekst_dynamiczny_i_zbyt_dlugi(self) -> None:
        nowe, _ = self.zastosuj({"tresc.dynamiczne": "Konto: {konto}\r\nSerwer: {serwer}  "})
        self.assertEqual(nowe["tresc"]["dynamiczne"], "Konto: {konto}\nSerwer: {serwer}")
        self.assertEqual(self.odmowa({"tresc.dynamiczne": "x" * (ck.MAKS_DYNAMICZNE + 1)}).kod, "zle-zadanie")

    def test_zagniezdzone_pole_w_nieistniejacym_obiekcie(self) -> None:
        del self.pola["pamiec"]
        nowe, _ = self.zastosuj({"pamiec.dni": 10})
        self.assertEqual(nowe["pamiec"], {"dni": 10})


class TestZapisuPlikow(PodstawaKatalogu):
    def test_serializacja_zgodna_z_ukladem_repozytorium(self) -> None:
        tekst = cz.serializuj_miejsce(self.pola)
        self.assertEqual(tekst, serializuj_miejsce(self.pola))
        self.assertIn('  "limity": {"czas_s": 900, "kroki": 40},\n', tekst)
        self.assertEqual(json.loads(tekst), self.pola)
        self.assertTrue(tekst.endswith("}\n"))

    def test_serializacja_zachowuje_kolejnosc_kluczy_i_polskie_znaki(self) -> None:
        tekst = cz.serializuj_miejsce({"nazwa": "Zażółć", "model": "x"})
        self.assertEqual(tekst, '{\n  "nazwa": "Zażółć",\n  "model": "x"\n}\n')

    def test_tresc_sekcji_walidacja(self) -> None:
        self.assertEqual(cz.sprawdz_tresc_sekcji("styl", "  Krótko.\r\n"), "Krótko.")
        for sekcja, tresc in (("nie-ma", "x"), ("styl", 5), ("styl", "a\0b"), ("styl", "x" * (ck.MAKS_SEKCJI_ZNAKOW + 1)), ("styl", "# Nagłówek"), ("styl", "tekst\n> cytat")):
            with self.subTest(sekcja=sekcja, tresc=str(tresc)[:10]):
                with self.assertRaises(BladAkcji):
                    cz.sprawdz_tresc_sekcji(sekcja, tresc)
        self.assertEqual(cz.sprawdz_tresc_sekcji("styl", "## Podtytuł"), "## Podtytuł")

    def test_plik_sekcji_zachowuje_szkielet_i_tworzy_brakujacy(self) -> None:
        istniejacy = "# Styl\n\n> Długość i ton.\n\nStara treść.\n"
        self.assertEqual(cz.zloz_plik_sekcji("styl", istniejacy, "Nowa."), "# Styl\n\n> Długość i ton.\n\nNowa.\n")
        self.assertEqual(cz.zloz_plik_sekcji("styl", istniejacy, ""), "# Styl\n\n> Długość i ton.\n")
        nowy = cz.zloz_plik_sekcji("zasady", None, "Zasada.")
        self.assertTrue(nowy.startswith("# Zasady\n\n> "))
        self.assertTrue(nowy.endswith("\nZasada.\n"))


def _moduly_z_importow(modul: object) -> set[str]:
    """Nazwy modułów rodzeństwa (`from .x import …`, `from . import x`) importowane gdziekolwiek w pliku modułu, także w ciele funkcji."""
    drzewo = ast.parse(Path(modul.__file__).read_text(encoding="utf-8"))  # type: ignore[attr-defined]
    wynik: set[str] = set()
    for wezel in ast.walk(drzewo):
        if isinstance(wezel, ast.ImportFrom) and wezel.level == 1:
            wynik.update([wezel.module] if wezel.module else [alias.name for alias in wezel.names])
    return wynik


class TestKolejnosciZaleznosciModulow(unittest.TestCase):
    """Cykl `katalog` ↔ `zmiany` nie wraca: katalog zależy tylko od rejestru, `wartosci` od katalogu i rejestru, a `zmiany` od obu."""

    def test_katalog_nie_importuje_zmian_ani_wartosci_nawet_w_funkcji(self) -> None:
        self.assertFalse(_moduly_z_importow(katalog) & {"zmiany", "wartosci"})

    def test_wartosci_nie_importuje_zmian(self) -> None:
        self.assertFalse(_moduly_z_importow(wartosci) & {"zmiany", "zapis", "nakladka"})

    def test_zmiany_korzystaja_z_wartosci_i_katalogu(self) -> None:
        self.assertGreaterEqual(_moduly_z_importow(modul_zmian), {"katalog", "wartosci"})

    def test_pola_code_cli_miejsca_jest_w_zmianach_a_stale_ukladu_w_jednym_miejscu(self) -> None:
        self.assertTrue(hasattr(modul_zmian, "pola_code_cli_miejsca"))
        self.assertFalse(hasattr(katalog, "pola_code_cli_miejsca"))
        self.assertFalse(hasattr(katalog, "PLIKI_MIEJSCA"))
        self.assertIs(katalog.PLIKI_NOWEGO_UKLADU, __import__("danaco_diagnostic.config_git", fromlist=["x"]).PLIKI_NOWEGO_UKLADU)

