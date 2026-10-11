"""Katalog opcji i opis pól miejsca oraz nakładanie zmian: wybór z list, granice, pola nieedytowalne, zapis plików w układzie repozytorium."""

import copy
import json

from danaco_diagnostic import config_katalog as ck
from danaco_diagnostic import config_zmiany as cz
from danaco_diagnostic.ustawienia import z_slownika
from danaco_diagnostic.uwierzytelnianie import BladAkcji

from .podstawa import PrzypadekZKatalogiem
from .pomoce_config import MIEJSCE_ASYSTENT, serializuj_miejsce, zapisz_json, zbuduj_repozytorium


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
        self.assertEqual([m["wartosc"] for m in opcje["modele"]], ["claude-opus-5-5", "claude-opus-4-8", "claude-sonnet-5-5", "claude-haiku-5-5"])
        self.assertEqual([n["wartosc"] for n in opcje["narzedzia"]], list(ck.NARZEDZIA_WBUDOWANE))
        self.assertNotIn("mcp", opcje)
        self.assertEqual(opcje["narzedzia_mcp"], [])
        self.assertEqual([r["wartosc"] for r in opcje["rodzaje"]], ["asystent-aplikacji"])
        self.assertEqual([k["wartosc"] for k in opcje["konta_claude"]], ["konto-1", "konto-2", "konto-10"])
        self.assertEqual([w["wartosc"] for w in opcje["wysilki"]], ["low", "medium", "high", "xhigh", "max"])
        self.assertEqual([s["wartosc"] for s in opcje["serwery"]], ["danaco-nexus"])

    def test_narzedzia_mcp_z_profili_bez_powtorzen(self) -> None:
        profile = self.korzen / "danaco-code-cli-config" / "profile"
        zapisz_json(profile / "asystent-aplikacji" / "profil.json", {"opis": "Asystent.", "narzedzia_mcp": ["mcp__danaco-programs__lista", "mcp__danaco-programs__opis"]})
        zapisz_json(profile / "sesja-wlasciciela" / "profil.json", {"narzedzia_mcp": ["mcp__danaco-programs__opis", "mcp__danaco-programs__uruchom"]})
        opcje = ck.zbuduj(self.u)["opcje"]
        self.assertEqual([n["wartosc"] for n in opcje["narzedzia_mcp"]], ["mcp__danaco-programs__lista", "mcp__danaco-programs__opis", "mcp__danaco-programs__uruchom"])

    def test_pola_bez_listy_wyboru_i_z_profilu_rodzaju_sa_nieedytowalne_z_powodem(self) -> None:
        po_nazwie = {p["pole"]: p for p in self.opisy}
        for pole in ("hooki", "skille"):
            self.assertFalse(po_nazwie[pole]["edytowalne"], pole)
            self.assertIn("profilu rodzaju", po_nazwie[pole]["powod"])
        for pole in ("terytorium.zapis", "terytorium.siec"):
            self.assertFalse(po_nazwie[pole]["edytowalne"], pole)
            self.assertEqual(po_nazwie[pole]["powod"], "Lista wyboru tego pola jest pusta.")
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
        for pole in ("hooki", "zmienne", "wyjatek", "terytorium.zapis"):
            with self.subTest(pole=pole):
                blad = self.odmowa({pole: []})
                self.assertEqual(blad.kod, "cel-niedozwolony")
                self.assertIn("nie jest teraz edytowalne", blad.komunikat)

    def test_zmiany_musza_byc_obiektem(self) -> None:
        with self.assertRaises(BladAkcji):
            cz.zastosuj_pola(self.pola, ["model"], self.opisy, self.modele)

    def test_wysilek_musi_pasowac_do_modelu(self) -> None:
        # Modele modułu mają wszystkie poziomy wysiłku; kontrolę sprawdza model z węższą listą.
        self.assertTrue(all(m["wysilki"] == list(ck.POZIOMY_WYSILKU) for m in self.modele))
        modele = [{**m, "wysilki": ["low", "medium", "high"]} if m["wartosc"] == "claude-haiku-5-5" else m for m in self.modele]
        with self.assertRaises(BladAkcji) as kontekst:
            cz.zastosuj_pola(self.pola, {"model": "claude-haiku-5-5", "wysilek": "max"}, self.opisy, modele)
        self.assertIn("nie jest dostępny dla modelu claude-haiku-5-5", kontekst.exception.komunikat)
        nowe, _ = cz.zastosuj_pola(self.pola, {"model": "claude-haiku-5-5", "wysilek": "low"}, self.opisy, modele)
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
