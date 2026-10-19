"""README komponentów interfejsu: generator `narzedzia/interfejs/readme_komponentow.py` (czytnik modułów ES, graf importów, bloki ze znacznikami, wykaz po grupach)
oraz zgodność README w repozytorium z kodem i manifestem — bloki „Moduły importujące” i „Publiczny interfejs” aktualne, wykaz grup aktualny, w każdym README sekcja „Cel”
z krótkim pierwszym zdaniem i wykaz plików równy zawartości katalogu."""

import contextlib
import importlib.util
import io
import json
import re
import tempfile
import unittest
from pathlib import Path

from danaco_diagnostic.interfejs import manifest

KORZEN_REPOZYTORIUM = Path(__file__).resolve().parents[4]
KATALOG_SZABLONU = KORZEN_REPOZYTORIUM / "app" / "szablon"
PLIK_GENERATORA = KORZEN_REPOZYTORIUM / "narzedzia" / "interfejs" / "readme_komponentow.py"


def wczytaj_generator():
    specyfikacja = importlib.util.spec_from_file_location("readme_komponentow", PLIK_GENERATORA)
    modul = importlib.util.module_from_spec(specyfikacja)
    specyfikacja.loader.exec_module(modul)
    return modul


g = wczytaj_generator()


class TestZdan(unittest.TestCase):
    def test_pierwsze_zdanie_konczy_sie_kropka_po_ktorej_jest_odstep(self) -> None:
        self.assertEqual(g.pierwsze_zdanie("Pierwsze zdanie. Drugie zdanie."), "Pierwsze zdanie.")
        self.assertEqual(g.pierwsze_zdanie("Bez kropki na końcu"), "Bez kropki na końcu")
        self.assertEqual(g.pierwsze_zdanie("Wiersz pierwszy\nciąg dalszy. Następne."), "Wiersz pierwszy ciąg dalszy.")

    def test_kropka_w_kodzie_w_cudzyslowie_i_skrocie_nie_konczy_zdania(self) -> None:
        self.assertEqual(g.pierwsze_zdanie("Plik `a.b.c` i adres `x. y` działają. Dalej."), "Plik `a.b.c` i adres `x. y` działają.")
        self.assertEqual(g.pierwsze_zdanie("Napis „Koniec. Początek” jest cytatem. Dalej."), "Napis „Koniec. Początek” jest cytatem.")
        self.assertEqual(g.pierwsze_zdanie("Jest to np. lista i tzn. wykaz. Dalej."), "Jest to np. lista i tzn. wykaz.")
        self.assertEqual(g.pierwsze_zdanie("Okno 5 h. Dalej."), "Okno 5 h.")

    def test_cel_komponentu_to_pierwsze_zdanie_sekcji_cel(self) -> None:
        readme = "# x\n\n## Cel\nRola komponentu. Szczegóły.\n\n## Kto korzysta\nCoś.\n"
        self.assertEqual(g.cel_komponentu(readme), "Rola komponentu.")
        self.assertIsNone(g.cel_komponentu("# x\n\n## Kto korzysta\nCoś.\n"))
        self.assertIsNone(g.cel_komponentu("# x\n\n## Cel\n\n## Kto korzysta\n"))

    def test_zawijanie_dzieli_na_granicach_slow_i_zachowuje_tresc(self) -> None:
        wiersz = "- Moduły importujące: " + ", ".join(f"`komponenty/komponent-{i}`" for i in range(30)) + "."
        wiersze = g.zawin(wiersz)
        self.assertGreater(len(wiersze), 1)
        self.assertTrue(all(len(w) <= g.SZEROKOSC_WIERSZA for w in wiersze))
        self.assertTrue(all(w.startswith("  ") for w in wiersze[1:]))
        self.assertEqual(" ".join(w.strip() for w in wiersze), wiersz)


class TestCzytnikaModulow(unittest.TestCase):
    def test_importy_jedno_i_wielowierszowe_oraz_bez_nazw(self) -> None:
        tekst = ('import { a } from "../x/x.js";\nimport {\n  b,\n  c as d,\n} from "./y.js";\nimport "./efekt.js";\n'
                 'const e = import("./dynamiczny.js");\n// import { z } from "./w-komentarzu.js";\n  import { f } from "./wciety.js";\n')
        self.assertEqual(g.importy_modulu(tekst), ["../x/x.js", "./y.js", "./efekt.js"])

    def test_eksporty_funkcji_z_parametrami_wielowierszowymi_i_domyslnymi(self) -> None:
        tekst = ('export function prosta(a, b) { return a; }\n'
                 'export async function async_(x = {}, ...reszta) {}\n'
                 'export function wiele(\n  pierwszy,\n  { drugi, trzeci } = {},\n  czwarty = "tekst (w nawiasie)",\n) {}\n'
                 'export function* generator() {}\nexport function bez() {}\n')
        eksporty = {e.nazwa: e.sygnatura for e in g.eksporty_modulu(tekst)}
        self.assertEqual(eksporty["prosta"], "prosta(a, b)")
        self.assertEqual(eksporty["async_"], "async async_(x = {}, ...reszta)")
        self.assertEqual(eksporty["wiele"], 'wiele(pierwszy, { drugi, trzeci } = {}, czwarty = "tekst (w nawiasie)",)')
        self.assertEqual(eksporty["generator"], "generator()")
        self.assertEqual(eksporty["bez"], "bez()")

    def test_eksporty_stalych_klas_i_list(self) -> None:
        tekst = ('export const STALA = 1;\nexport const strzalka = (a, b) => a + b;\nexport const asynchroniczna = async (x) => x;\n'
                 'export const jedenParametr = x => x;\nexport const obiekt = { a: 1 };\nexport let zmienna = 2;\nexport class Klasa {}\n'
                 'function lokalna() {}\nexport { lokalna, inna as zewnetrzna };\n')
        eksporty = {e.nazwa: e.sygnatura for e in g.eksporty_modulu(tekst)}
        self.assertEqual(eksporty, {"STALA": "STALA", "strzalka": "strzalka(a, b)", "asynchroniczna": "asynchroniczna(x)", "jedenParametr": "jedenParametr",
                                    "obiekt": "obiekt", "zmienna": "zmienna", "Klasa": "class Klasa", "lokalna": "lokalna", "zewnetrzna": "zewnetrzna"})

    def test_opis_to_pierwsze_zdanie_komentarza_bezposrednio_nad_eksportem(self) -> None:
        tekst = ('/* Pierwsze zdanie opisu. Drugie zdanie\n   jest dalej. */\nexport function jeden() {}\n\n'
                 '// Krótki opis w wierszach\n// zawinięty jeszcze raz. Reszta.\nexport function dwa() {}\n\n'
                 '/* Oddzielony pustym wierszem. */\n\nexport function trzy() {}\n\n'
                 '/* ---------- Nagłówek sekcji pliku ---------- */\nexport function cztery() {}\n\n'
                 '/**\n * Blok w stylu dokumentacji. Dalej.\n */\nexport function piec() {}\n\nexport function szesc() {}\n')
        opisy = {e.nazwa: e.opis for e in g.eksporty_modulu(tekst)}
        self.assertEqual(opisy, {"jeden": "Pierwsze zdanie opisu.", "dwa": "Krótki opis w wierszach zawinięty jeszcze raz.", "trzy": "", "cztery": "",
                                 "piec": "Blok w stylu dokumentacji.", "szesc": ""})


class PodstawaSzablonu(unittest.TestCase):
    """Mały szablon z manifestem: dwa komponenty podstawy, jeden domenowy w pakiecie na żądanie i moduły wspólne."""

    MANIFEST = {
        "wersja": 1, "arkusze": ["komponent:przycisk"], "moduly": ["komponent:przycisk", "komponent:widok", "wspolne/uruchomienie.js"], "kontenery": [],
        "pakiety_na_zadanie": {"narzedzia": ["raport"]}, "zaleznosci_kaskady": [],
        "grupa": {"przycisk": "podstawa", "ikona": "podstawa", "widok": "szkielet", "raport": "narzedzia"},
    }
    README = "# {nazwa}\n\n## Cel\nRola komponentu {nazwa}. Szczegóły.\n\n## Kto korzysta\n{bloki}- Punkty styku: klasy z przedrostkiem `{nazwa}-`.\n\n## Wykaz\n| Plik/katalog | Rola | Kto tworzy | Trwały |\n|---|---|---|---|\n| `README.md` | ten opis | administrator | tak |\n\n## Sprzątanie\nNic.\n"
    BLOKI = "<!-- generowane: importujace -->\n<!-- koniec -->\n<!-- generowane: interfejs -->\n<!-- koniec -->\n"

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.korzen = Path(self.tmp.name)
        (self.korzen / "wspolne").mkdir()
        (self.korzen / "wspolne" / "uruchomienie.js").write_text('import { widok } from "../komponenty/widok/widok.js";\nwidok();\n', encoding="utf-8")
        (self.korzen / "wspolne" / "drzewo.js").write_text("export function h() {}\n", encoding="utf-8")
        (self.korzen / "style").mkdir()
        pliki = {
            "przycisk": {"przycisk.js": '/* Przycisk akcji. */\nexport function przycisk(tekst, akcja) {}\n', "przycisk.css": ""},
            "ikona": {"ikona.css": ""},
            "widok": {"widok.js": 'import { przycisk } from "../przycisk/przycisk.js";\nimport { h } from "../../wspolne/drzewo.js";\nexport function widok() { przycisk(h, 1); }\n'},
            "raport": {"raport.js": 'import { przycisk } from "../przycisk/przycisk.js";\nimport { widok } from "../widok/widok.js";\nexport const raport = () => widok;\n'},
        }
        for nazwa, zawartosc in pliki.items():
            katalog = self.korzen / "komponenty" / nazwa
            katalog.mkdir(parents=True)
            bloki = self.BLOKI if any(p.endswith(".js") for p in zawartosc) else "- Komponent bez własnego modułu JavaScript.\n"
            (katalog / "README.md").write_text(self.README.format(nazwa=nazwa, bloki=bloki), encoding="utf-8")
            for plik, tresc in zawartosc.items():
                (katalog / plik).write_text(tresc, encoding="utf-8")
        (self.korzen / "komponenty" / "README.md").write_text(
            "# komponenty\n\n## Cel\nX.\n\n## Kto korzysta\nY.\n\n## Wykaz\n<!-- generowane: wykaz -->\n<!-- koniec -->\n\n## Sprzątanie\nNic.\n", encoding="utf-8")
        (self.korzen / manifest.NAZWA_MANIFESTU).write_text(json.dumps(self.MANIFEST), encoding="utf-8")
        for plik in ("style/motyw.css",):
            (self.korzen / plik).write_text("", encoding="utf-8")

    def readme(self, nazwa: str) -> str:
        return (self.korzen / "komponenty" / nazwa / "README.md").read_text(encoding="utf-8")


class TestGrafuImportow(PodstawaSzablonu):
    def setUp(self) -> None:
        super().setUp()
        self.rozwiazany = manifest.rozwiaz(self.korzen)
        self.katalogi = g.katalogi_komponentow(self.korzen, self.rozwiazany)
        self.graf = g.zbuduj_graf(self.korzen)

    def test_importerzy_to_pliki_wspolne_i_inne_komponenty_bez_wlasnych_plikow(self) -> None:
        importerzy = g.importerzy_komponentow(self.graf, self.katalogi)
        self.assertEqual(importerzy["przycisk"], ["raport", "widok"])
        self.assertEqual(importerzy["widok"], ["wspolne/uruchomienie.js", "raport"])
        self.assertEqual(importerzy["raport"], [])
        self.assertEqual(importerzy["ikona"], [])

    def test_wspolne_importujace_komponenty_oraz_importy_miedzy_komponentami(self) -> None:
        self.assertEqual(g.importy_wspolnych_do_komponentow(self.graf, self.katalogi), {"wspolne/uruchomienie.js": ["widok"]})
        self.assertEqual(g.importy_miedzy_komponentami(self.graf, self.katalogi), {"raport": ["przycisk", "widok"], "widok": ["przycisk"]})
        self.assertEqual(g.importy_komponentow_do_wspolnych(self.graf, self.katalogi), {"widok": ["wspolne/drzewo.js"]})

    def test_import_do_nieistniejacego_pliku_jest_pomijany(self) -> None:
        (self.korzen / "komponenty" / "widok" / "widok.js").write_text('import { x } from "../nie-ma/nie-ma.js";\nexport function widok() {}\n', encoding="utf-8")
        graf = g.zbuduj_graf(self.korzen)
        self.assertEqual(graf.importy["komponenty/widok/widok.js"], [])


class TestImportowInterfejsu(unittest.TestCase):
    """Sekcje `importy_interfejsu` na małym szablonie: moduł wspólny, podstawa, szkielet i dwie grupy domenowe."""

    def test_sekcje_zawieraja_tylko_importy_zakazane_w_projekcie_i_sa_posortowane(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            korzen = Path(tmp)
            (korzen / "wspolne").mkdir()
            (korzen / "wspolne" / "drzewo-dom.js").write_text("export function h() {}\n", encoding="utf-8")
            (korzen / "wspolne" / "widoki.js").write_text('import { plik } from "../komponenty/plik/plik.js";\nexport function zbuduj() { plik(); }\n', encoding="utf-8")
            moduly = {
                "podstawa-a": ("podstawa", 'import { h } from "../../wspolne/drzewo-dom.js";\nimport { zbuduj } from "../../wspolne/widoki.js";\nexport function a() { h(zbuduj); }\n'),
                "podstawa-b": ("podstawa", 'import { a } from "../podstawa-a/podstawa-a.js";\nexport function b() { a(); }\n'),
                "ramy": ("szkielet", 'import { plik } from "../plik/plik.js";\nimport { a } from "../podstawa-a/podstawa-a.js";\nexport function ramy() { plik(a); }\n'),
                "plik": ("pliki", 'import { poczta } from "../poczta/poczta.js";\nimport { ramy } from "../ramy/ramy.js";\nexport function plik() { poczta(ramy); }\n'),
                "poczta": ("poczta", 'import { plik } from "../plik/plik.js";\nexport function poczta() { plik(); }\n'),
            }
            for nazwa, (_, tresc) in moduly.items():
                katalog = korzen / "komponenty" / nazwa
                katalog.mkdir(parents=True)
                (katalog / "README.md").write_text(f"# {nazwa}\n", encoding="utf-8")
                (katalog / f"{nazwa}.js").write_text(tresc, encoding="utf-8")
            (korzen / manifest.NAZWA_MANIFESTU).write_text(json.dumps({
                "wersja": 1, "arkusze": [], "moduly": [], "kontenery": [], "pakiety_na_zadanie": {}, "zaleznosci_kaskady": [],
                "grupa": {n: grupa for n, (grupa, _) in moduly.items()},
            }), encoding="utf-8")
            importy = g.importy_interfejsu(korzen)
        self.assertEqual(importy["wspolne_do_komponentow"], {"wspolne/widoki.js": ["plik"]})
        self.assertEqual(importy["podstawa_do_wspolnych"], {"podstawa-a": ["wspolne/widoki.js"]})
        self.assertEqual(importy["szkielet_do_domen"], {"ramy": ["plik"]})
        self.assertEqual(importy["miedzy_domenami"], {"plik": ["poczta"], "poczta": ["plik"]})
        self.assertIn("--importy", importy["opis"])


class TestBlokow(unittest.TestCase):
    def test_wstaw_blok_zastepuje_tresc_miedzy_znacznikami_i_jest_idempotentny(self) -> None:
        tekst = "przed\n<!-- generowane: importujace -->\nstare\n<!-- koniec -->\npo\n"
        raz = g.wstaw_blok(tekst, "importujace", ["- nowy"])
        self.assertEqual(raz, "przed\n<!-- generowane: importujace -->\n- nowy\n<!-- koniec -->\npo\n")
        self.assertEqual(g.wstaw_blok(raz, "importujace", ["- nowy"]), raz)
        self.assertEqual(g.wiersze_bloku(raz, "importujace"), ["- nowy"])
        self.assertIsNone(g.wiersze_bloku(raz, "interfejs"))

    def test_brak_znacznika_albo_powtorzony_znacznik_to_blad(self) -> None:
        with self.assertRaisesRegex(g.BladGenerowania, "występuje 0 razy"):
            g.wstaw_blok("nic\n", "interfejs", [])
        podwojny = "<!-- generowane: interfejs -->\n<!-- koniec -->\n<!-- generowane: interfejs -->\n<!-- koniec -->\n"
        with self.assertRaisesRegex(g.BladGenerowania, "występuje 2 razy"):
            g.wstaw_blok(podwojny, "interfejs", [])

    def test_blok_importujacych_z_pakietem_bez_importerow_i_z_listą(self) -> None:
        self.assertEqual(g.blok_importujacych([], None), ["- Moduły importujące: żaden."])
        wiersze = g.blok_importujacych(["wspolne/widoki.js", "pulpit"], "narzedzia")
        self.assertEqual(wiersze[0], "- Moduły importujące: `wspolne/widoki.js`, `komponenty/pulpit`.")
        self.assertIn("Pakiet na żądanie: `narzedzia` (`GET /api/pakiet?nazwa=narzedzia`)", wiersze[1])

    def test_blok_interfejsu_plaski_dla_jednego_modulu_i_dwupoziomowy_dla_kilku(self) -> None:
        a, b = g.Eksport("a", "a(x)", "Opis a."), g.Eksport("B", "B")
        self.assertEqual(g.blok_interfejsu({"m.js": [a, b]}), ["- Publiczny interfejs (eksporty):", "  - `a(x)` — Opis a.", "  - `B`"])
        self.assertEqual(g.blok_interfejsu({"m.js": [a], "n.js": [b], "pusty.js": []}),
                         ["- Publiczny interfejs (eksporty):", "  - `m.js`:", "    - `a(x)` — Opis a.", "  - `n.js`:", "    - `B`"])
        self.assertEqual(g.blok_interfejsu({"m.js": []}), ["- Publiczny interfejs (eksporty): brak — moduł niczego nie eksportuje."])

    def test_wprowadzenie_znacznikow_zastepuje_reczne_punkty_i_zwraca_ich_tekst(self) -> None:
        tekst = ("# x\n\n## Cel\nC.\n\n## Kto korzysta\n- Moduły importujące: `a`,\n  `b`.\n- Publiczny interfejs (eksporty): `f()`.\n- Dane: `GET /x`.\n- Punkty styku: y.\n\n## Wykaz\nW.\n")
        nowy, usuniete = g.wprowadz_znaczniki(tekst)
        self.assertEqual(nowy, "# x\n\n## Cel\nC.\n\n## Kto korzysta\n<!-- generowane: importujace -->\n<!-- koniec -->\n<!-- generowane: interfejs -->\n<!-- koniec -->\n"
                               "- Dane: `GET /x`.\n- Punkty styku: y.\n\n## Wykaz\nW.\n")
        self.assertEqual(usuniete, ["- Moduły importujące: `a`,", "  `b`.", "- Publiczny interfejs (eksporty): `f()`."])
        ponownie, nic = g.wprowadz_znaczniki(nowy)
        self.assertEqual(ponownie, nowy)
        self.assertEqual(nic, [])

    def test_wprowadzenie_znacznikow_gdy_punktow_nie_ma_kladzie_bloki_na_poczatku_sekcji(self) -> None:
        nowy, usuniete = g.wprowadz_znaczniki("# x\n\n## Kto korzysta\n- Dane: d.\n\n## Wykaz\nW.\n")
        self.assertTrue(nowy.startswith("# x\n\n## Kto korzysta\n<!-- generowane: importujace -->\n<!-- koniec -->\n<!-- generowane: interfejs -->"))
        self.assertEqual(usuniete, [])
        with self.assertRaisesRegex(g.BladGenerowania, "Kto korzysta"):
            g.wprowadz_znaczniki("# x\n\n## Cel\nC.\n")

    def test_wykaz_grup_ma_naglowek_opis_i_tabele_kazdej_grupy(self) -> None:
        grupy = {grupa: () for grupa in manifest.GRUPY}
        grupy["podstawa"] = ("blok", "dymek")
        wiersze = g.wykaz_grup(grupy, {"blok": "Blok.", "dymek": "Dymek z | kreską."})
        tekst = "\n".join(wiersze)
        self.assertIn("### podstawa (2)\n" + g.OPISY_GRUP["podstawa"], tekst)
        self.assertIn("| `blok/` | Blok. | administrator | tak |", tekst)
        self.assertIn("| `dymek/` | Dymek z \\| kreską. | administrator | tak |", tekst)
        self.assertEqual(tekst.count("\n### "), len(manifest.GRUPY) - 1 + (1 if not tekst.startswith("### ") else 0))
        self.assertEqual(sorted(g.OPISY_GRUP), sorted(manifest.GRUPY), "każda grupa z manifestu ma opis w generatorze")


class TestPlanuIWierszaPolecen(PodstawaSzablonu):
    def test_plan_wypelnia_bloki_importerami_eksportami_pakietem_i_wykazem(self) -> None:
        plan = g.zaplanuj(self.korzen)
        self.assertEqual(plan.bledy, [])
        przycisk = plan.pliki[self.korzen / "komponenty" / "przycisk" / "README.md"]
        self.assertIn("- Moduły importujące: `komponenty/raport`, `komponenty/widok`.", przycisk)
        self.assertIn("  - `przycisk(tekst, akcja)` — Przycisk akcji.", przycisk)
        raport = plan.pliki[self.korzen / "komponenty" / "raport" / "README.md"]
        self.assertIn("- Moduły importujące: żaden.", raport)
        self.assertIn("- Pakiet na żądanie: `narzedzia`", raport)
        self.assertIn("  - `raport()`", raport)
        ikona = plan.pliki[self.korzen / "komponenty" / "ikona" / "README.md"]
        self.assertNotIn("generowane", ikona, "komponent bez modułu JavaScript nie dostaje bloków")
        wykaz = plan.pliki[self.korzen / "komponenty" / "README.md"]
        self.assertIn("### podstawa (2)", wykaz)
        self.assertIn("| `ikona/` | Rola komponentu ikona. | administrator | tak |", wykaz)
        self.assertIn("### narzedzia (1)\n", wykaz)

    def test_brak_celu_i_brak_znacznikow_to_bledy_w_planie(self) -> None:
        (self.korzen / "komponenty" / "widok" / "README.md").write_text("# widok\n\n## Kto korzysta\nNic.\n", encoding="utf-8")
        (self.korzen / "komponenty" / "raport" / "README.md").write_text("# raport\n\n## Cel\nRola.\n\n## Kto korzysta\nBrak znaczników.\n", encoding="utf-8")
        plan = g.zaplanuj(self.korzen)
        opisy = " | ".join(plan.bledy)
        self.assertIn("widok/README.md: brak sekcji „Cel”", opisy)
        self.assertIn("raport/README.md: znacznik <!-- generowane: importujace -->", opisy)

    def test_zbyt_dlugie_pierwsze_zdanie_celu_to_blad(self) -> None:
        dlugie = "Opis " + "bardzo " * 50 + "długi."
        (self.korzen / "komponenty" / "ikona" / "README.md").write_text(f"# ikona\n\n## Cel\n{dlugie}\n\n## Kto korzysta\nNic.\n", encoding="utf-8")
        plan = g.zaplanuj(self.korzen)
        self.assertTrue(any("ikona/README.md" in b and "najwyżej" in b for b in plan.bledy), plan.bledy)

    def uruchom(self, *argumenty: str) -> tuple[int, str]:
        bledy = io.StringIO()
        with contextlib.redirect_stderr(bledy):
            kod = g.main([*argumenty, "--katalog", str(self.korzen)])
        return kod, bledy.getvalue()

    def test_sprawdz_zglasza_roznice_a_zapis_je_usuwa(self) -> None:
        kod, wyjscie = self.uruchom("--sprawdz")
        self.assertEqual(kod, 1)
        self.assertIn("komponenty/przycisk/README.md różni się od wyniku generatora", wyjscie.replace("\\", "/"))
        kod, wyjscie = self.uruchom()
        self.assertEqual(kod, 0, wyjscie)
        self.assertIn("Zapisano", wyjscie)
        kod, wyjscie = self.uruchom("--sprawdz")
        self.assertEqual(kod, 0, wyjscie)
        self.assertIn("zgodne z kodem i manifestem", wyjscie)
        kod, wyjscie = self.uruchom()
        self.assertIn("README bez zmian.", wyjscie)

    def test_tryby_bloki_i_wykaz_zapisuja_tylko_swoja_czesc(self) -> None:
        self.assertEqual(self.uruchom("--wykaz")[0], 0)
        self.assertIn("### podstawa", (self.korzen / "komponenty" / "README.md").read_text(encoding="utf-8"))
        self.assertNotIn("Przycisk akcji", self.readme("przycisk"))
        self.assertEqual(self.uruchom("--bloki")[0], 0)
        self.assertIn("Przycisk akcji", self.readme("przycisk"))

    def test_zmiana_kodu_wymaga_ponownego_wygenerowania(self) -> None:
        self.uruchom()
        (self.korzen / "komponenty" / "przycisk" / "przycisk.js").write_text('/* Nowy opis. */\nexport function przycisk(tekst) {}\nexport function dodatkowy() {}\n', encoding="utf-8")
        kod, wyjscie = self.uruchom("--sprawdz")
        self.assertEqual(kod, 1)
        self.uruchom()
        self.assertIn("  - `dodatkowy()`", self.readme("przycisk"))

    def test_wprowadzenie_znacznikow_z_wiersza_polecen(self) -> None:
        (self.korzen / "komponenty" / "widok" / "README.md").write_text(
            "# widok\n\n## Cel\nRola.\n\n## Kto korzysta\n- Moduły importujące: `x`.\n- Publiczny interfejs: `widok`.\n- Dane: d.\n\n## Wykaz\nW.\n", encoding="utf-8")
        wyjscie = io.StringIO()
        with contextlib.redirect_stdout(wyjscie), contextlib.redirect_stderr(io.StringIO()):
            kod = g.main(["--wprowadz", "--katalog", str(self.korzen)])
        self.assertEqual(kod, 0)
        self.assertIn("## widok: usunięto ręczne punkty", wyjscie.getvalue())
        self.assertIn("<!-- generowane: importujace -->", self.readme("widok"))
        self.assertIn("- Dane: d.", self.readme("widok"))


class TestREADMEWRepozytorium(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.plan = g.zaplanuj(KATALOG_SZABLONU)
        cls.rozwiazany = manifest.rozwiaz(KATALOG_SZABLONU)

    def test_plan_nie_zglasza_bledow(self) -> None:
        self.assertEqual(self.plan.bledy, [])

    def test_bloki_i_wykaz_w_readme_sa_aktualne(self) -> None:
        nieaktualne = sorted(sciezka.relative_to(KORZEN_REPOZYTORIUM).as_posix() for sciezka, tekst in self.plan.pliki.items() if sciezka.read_text(encoding="utf-8") != tekst)
        self.assertEqual(nieaktualne, [], "README różni się od kodu: uruchom `python3 narzedzia/interfejs/readme_komponentow.py` i zatwierdź zmiany.")

    def test_kazdy_komponent_ma_readme_z_celem_a_wykaz_obejmuje_kazdy_komponent_raz(self) -> None:
        wykaz = (KATALOG_SZABLONU / "komponenty" / "README.md").read_text(encoding="utf-8")
        wiersze = re.findall(r"^\| `([^`/]+)/` \|", wykaz, re.MULTILINE)
        self.assertEqual(sorted(wiersze), sorted(self.rozwiazany.komponenty), "wykaz w komponenty/README.md ma każdy komponent dokładnie raz")
        for nazwa, komponent in self.rozwiazany.komponenty.items():
            with self.subTest(komponent=nazwa):
                cel = g.cel_komponentu((komponent.katalog / "README.md").read_text(encoding="utf-8"))
                self.assertTrue(cel, f"{nazwa}: README nie ma sekcji „Cel” z opisem")

    def test_komponent_z_modulem_ma_oba_bloki_a_bez_modulu_nie_ma_zadnego(self) -> None:
        for nazwa, komponent in self.rozwiazany.komponenty.items():
            with self.subTest(komponent=nazwa):
                tekst = (komponent.katalog / "README.md").read_text(encoding="utf-8")
                ma_modul = bool(list(komponent.katalog.glob("*.js")))
                for blok in ("importujace", "interfejs"):
                    self.assertEqual(g.POCZATEK_BLOKU[blok] in tekst, ma_modul, blok)

    def test_wykaz_plikow_w_readme_komponentu_rowna_sie_zawartosci_katalogu(self) -> None:
        for nazwa, komponent in self.rozwiazany.komponenty.items():
            with self.subTest(komponent=nazwa):
                tekst = (komponent.katalog / "README.md").read_text(encoding="utf-8")
                wykaz = g.sekcja(tekst, "Wykaz") or ""
                w_readme = set(re.findall(r"^\| `([^`|]+)` \|", wykaz, re.MULTILINE))
                w_katalogu = {p.name for p in komponent.katalog.iterdir() if p.is_file()}
                self.assertEqual(sorted(w_readme), sorted(w_katalogu))

    def test_wykaz_w_readme_katalogow_interfejsu_rowna_sie_ich_zawartosci(self) -> None:
        """Wykaz plików w README katalogu modułów wspólnych, testów interfejsu i narzędzi interfejsu zawiera każdy plik katalogu i tylko je (A09-07)."""
        for katalog in (KATALOG_SZABLONU / "wspolne", KORZEN_REPOZYTORIUM / "app" / "testy" / "jednostkowe" / "interfejs", KORZEN_REPOZYTORIUM / "narzedzia" / "interfejs"):
            with self.subTest(katalog=katalog.relative_to(KORZEN_REPOZYTORIUM).as_posix()):
                wykaz = g.sekcja((katalog / "README.md").read_text(encoding="utf-8"), "Wykaz") or ""
                w_readme = set(re.findall(r"^\| `([^`|]+)` \|", wykaz, re.MULTILINE))
                w_katalogu = {p.name for p in katalog.iterdir() if p.is_file()}
                self.assertEqual(sorted(w_readme), sorted(w_katalogu))

    def test_graf_importow_obejmuje_caly_szablon_a_nie_pusty_wynik(self) -> None:
        """Zabezpiecza przed pustym grafem (np. po zmianie wzorca importów), przy którym bloki i zapadka importów byłyby puste, a testy zielone."""
        katalogi = g.katalogi_komponentow(KATALOG_SZABLONU, self.rozwiazany)
        graf = g.zbuduj_graf(KATALOG_SZABLONU)
        self.assertGreater(len(graf.importy), 100)
        self.assertGreater(len(g.importy_wspolnych_do_komponentow(graf, katalogi)), 5)


if __name__ == "__main__":
    unittest.main()
