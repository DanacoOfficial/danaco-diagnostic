"""Narzędzie `narzedzia/interfejs/przenies_komponent.py`: zmiana nazwy komponentu z katalogiem, plikami, klasami, wpisami manifestu, importami
i selektorami testów — na małym drzewie szablonu w katalogu tymczasowym (z `git mv` i bez)."""

import contextlib
import importlib.util
import io
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

PLIK_NARZEDZIA = Path(__file__).resolve().parents[4] / "narzedzia" / "interfejs" / "przenies_komponent.py"


def wczytaj_narzedzie():
    specyfikacja = importlib.util.spec_from_file_location("przenies_komponent", PLIK_NARZEDZIA)
    modul = importlib.util.module_from_spec(specyfikacja)
    specyfikacja.loader.exec_module(modul)
    return modul


narzedzie = wczytaj_narzedzie()

PLIKI = {
    "app/szablon/manifest.json": json.dumps({
        "arkusze": ["style/motyw.css", "komponent:config-liczniki", "komponent:inny"], "moduly": ["komponent:config-liczniki", "komponent:inny"],
        "pakiety_na_zadanie": {"narzedzia": ["config-liczniki"]}, "zaleznosci_kaskady": [["config-liczniki", "inny"]], "grupa": {"config-liczniki": "narzedzia", "inny": "podstawa"},
    }, indent=2) + "\n",
    "app/szablon/index.html": '<link rel="stylesheet" href="komponenty/config-liczniki/config-liczniki.css">\n<script type="module" src="komponenty/config-liczniki/config-liczniki.js"></script>\n',
    "app/szablon/komponenty/README.md": "| `config-liczniki/` | Widok liczników. | administrator | tak |\n| `inny/` | Inny. | administrator | tak |\n",
    "app/szablon/komponenty/config-liczniki/README.md": "# config-liczniki\n\nKlasy z przedrostkiem `config-liczniki-` należą do tego komponentu. Plik `config-liczniki.js`.\n",
    "app/szablon/komponenty/config-liczniki/config-liczniki.css": ".config-liczniki-konto { color: red; }\n#config-liczniki-nowe { margin: 0; }\n",
    "app/szablon/komponenty/config-liczniki/config-liczniki.js": 'import { x } from "../inny/inny.js";\nh("div", { klasa: "config-liczniki-konto", id: "config-liczniki-nowe" });\n',
    "app/szablon/komponenty/config-liczniki/config-liczniki-ladowanie.js": "/* ładowanie komponentu config-liczniki */\nexport const a = 1;\n",
    "app/szablon/komponenty/inny/README.md": "# inny\n",
    "app/szablon/komponenty/inny/inny.js": 'import { widok } from "../config-liczniki/config-liczniki.js";\nimport { a } from "../config-liczniki/config-liczniki-ladowanie.js";\n',
    "app/szablon/wspolne/config-liczniki-data.js": 'import { x } from "../komponenty/config-liczniki/config-liczniki.js";\nexport const KLUCZ = "config-liczniki-data";\n',
    "app/testy/przegladarka/scenariusz.cjs": 'await strona.locator(".config-liczniki-konto").click();\nawait strona.locator("#config-liczniki-nowe").fill("a");\n',
    "app/testy/obcy.py": 'self.assertIn(".config-liczniki-konto", strona)\n',
}


def zapisz_drzewo(korzen: Path) -> None:
    for sciezka, tresc in PLIKI.items():
        plik = korzen / sciezka
        plik.parent.mkdir(parents=True, exist_ok=True)
        plik.write_text(tresc, encoding="utf-8")


def git_dostepny() -> bool:
    return shutil.which("git") is not None


class PodstawaDrzewa(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.korzen = Path(self.tmp.name)
        zapisz_drzewo(self.korzen)

    def czytaj(self, sciezka: str) -> str:
        return (self.korzen / sciezka).read_text(encoding="utf-8")

    def istnieje(self, sciezka: str) -> bool:
        return (self.korzen / sciezka).exists()


class TestZmianyNazwy(PodstawaDrzewa):
    ZAKRES = ["app/szablon", "app/testy/przegladarka"]

    def test_katalog_i_pliki_dostaja_nowa_nazwe_a_readme_zostaje(self) -> None:
        wynik = narzedzie.przenies_komponent(self.korzen, "config-liczniki", "liczniki", zakres=self.ZAKRES, uzyj_gita=False)
        katalog = "app/szablon/komponenty/liczniki/"
        for plik in ("README.md", "liczniki.css", "liczniki.js", "liczniki-ladowanie.js"):
            self.assertTrue(self.istnieje(katalog + plik), plik)
        self.assertFalse(self.istnieje("app/szablon/komponenty/config-liczniki"))
        self.assertEqual(wynik.przeniesione[0], ("app/szablon/komponenty/config-liczniki", "app/szablon/komponenty/liczniki"))
        self.assertEqual(len(wynik.przeniesione), 4)

    def test_klasy_identyfikatory_importy_i_selektory_zmieniaja_przedrostek(self) -> None:
        narzedzie.przenies_komponent(self.korzen, "config-liczniki", "liczniki", zakres=self.ZAKRES, uzyj_gita=False)
        self.assertEqual(self.czytaj("app/szablon/komponenty/liczniki/liczniki.css"), ".liczniki-konto { color: red; }\n#liczniki-nowe { margin: 0; }\n")
        self.assertIn('klasa: "liczniki-konto", id: "liczniki-nowe"', self.czytaj("app/szablon/komponenty/liczniki/liczniki.js"))
        self.assertIn('from "../liczniki/liczniki.js"', self.czytaj("app/szablon/komponenty/inny/inny.js"))
        self.assertIn('from "../liczniki/liczniki-ladowanie.js"', self.czytaj("app/szablon/komponenty/inny/inny.js"))
        self.assertEqual(self.czytaj("app/testy/przegladarka/scenariusz.cjs"), 'await strona.locator(".liczniki-konto").click();\nawait strona.locator("#liczniki-nowe").fill("a");\n')
        self.assertIn("# liczniki", self.czytaj("app/szablon/komponenty/liczniki/README.md"))

    def test_wpisy_manifestu_i_index_sa_zamienione_w_calosci(self) -> None:
        narzedzie.przenies_komponent(self.korzen, "config-liczniki", "liczniki", zakres=self.ZAKRES, uzyj_gita=False)
        manifest = json.loads(self.czytaj("app/szablon/manifest.json"))
        self.assertEqual(manifest["arkusze"], ["style/motyw.css", "komponent:liczniki", "komponent:inny"])
        self.assertEqual(manifest["moduly"], ["komponent:liczniki", "komponent:inny"])
        self.assertEqual(manifest["pakiety_na_zadanie"], {"narzedzia": ["liczniki"]})
        self.assertEqual(manifest["zaleznosci_kaskady"], [["liczniki", "inny"]])
        self.assertEqual(manifest["grupa"], {"liczniki": "narzedzia", "inny": "podstawa"})
        self.assertIn("komponenty/liczniki/liczniki.css", self.czytaj("app/szablon/index.html"))
        self.assertNotIn("config-liczniki", self.czytaj("app/szablon/index.html"))

    def test_plik_poza_zakresem_zostaje_a_narzedzie_o_nim_ostrzega(self) -> None:
        wynik = narzedzie.przenies_komponent(self.korzen, "config-liczniki", "liczniki", zakres=self.ZAKRES, uzyj_gita=False)
        self.assertIn(".config-liczniki-konto", self.czytaj("app/testy/obcy.py"))
        self.assertTrue(any("app/testy/obcy.py" in o and "poza zakresem" in o for o in wynik.ostrzezenia), wynik.ostrzezenia)
        self.assertNotIn("app/testy/obcy.py", wynik.zamiany)

    def test_domyslny_zakres_obejmuje_cale_testy_i_szablon(self) -> None:
        wynik = narzedzie.przenies_komponent(self.korzen, "config-liczniki", "liczniki", uzyj_gita=False)
        self.assertEqual(self.czytaj("app/testy/obcy.py"), 'self.assertIn(".liczniki-konto", strona)\n')
        self.assertIn("app/testy/obcy.py", wynik.zamiany)
        self.assertIn("| `liczniki/` | Widok liczników.", self.czytaj("app/szablon/komponenty/README.md"))

    def test_zamiana_dotyczy_calych_nazw(self) -> None:
        plik = self.korzen / "app/szablon/komponenty/inny/inny.js"
        plik.write_text("xconfig-liczniki config-licznikiy config-liczniki_x -config-liczniki config-liczniki2 config-liczniki-x config-liczniki. (config-liczniki)\n", encoding="utf-8")
        narzedzie.przenies_komponent(self.korzen, "config-liczniki", "liczniki", zakres=self.ZAKRES, uzyj_gita=False)
        self.assertEqual(plik.read_text(encoding="utf-8"), "xconfig-liczniki config-licznikiy config-liczniki_x -config-liczniki config-liczniki2 liczniki-x liczniki. (liczniki)\n")

    def test_przedrostek_klas_inny_niz_nazwa_zmienia_tylko_klasy_i_identyfikatory(self) -> None:
        narzedzie.przenies_komponent(self.korzen, "config-liczniki", "liczniki", przedrostek="licz", zakres=self.ZAKRES, uzyj_gita=False)
        self.assertTrue(self.istnieje("app/szablon/komponenty/liczniki/liczniki.css"))
        self.assertIn('from "../liczniki/liczniki.js"', self.czytaj("app/szablon/komponenty/inny/inny.js"))
        self.assertIn('klasa: "licz-konto", id: "licz-nowe"', self.czytaj("app/szablon/komponenty/liczniki/liczniki.js"))
        self.assertIn('href="komponenty/liczniki/liczniki.css"', self.czytaj("app/szablon/index.html"))
        self.assertIn("komponent:licz", self.czytaj("app/szablon/manifest.json"), "wpis manifestu nie jest ścieżką, więc dostaje przedrostek")

    def test_plik_dodatkowy_jest_przenoszony_a_jego_nazwa_zamieniana_przed_nazwa_komponentu(self) -> None:
        narzedzie.przenies_komponent(self.korzen, "config-liczniki", "liczniki", zakres=self.ZAKRES, pliki_dodatkowe={"wspolne/config-liczniki-data.js": "wspolne/liczniki-dane.js"}, uzyj_gita=False)
        self.assertFalse(self.istnieje("app/szablon/wspolne/config-liczniki-data.js"))
        self.assertEqual(self.czytaj("app/szablon/wspolne/liczniki-dane.js"), 'import { x } from "../komponenty/liczniki/liczniki.js";\nexport const KLUCZ = "liczniki-dane";\n')

    def test_proba_niczego_nie_zmienia_ale_liczy_zamiany(self) -> None:
        przed = {s: self.czytaj(s) for s in PLIKI}
        wynik = narzedzie.przenies_komponent(self.korzen, "config-liczniki", "liczniki", zakres=self.ZAKRES, sucho=True, uzyj_gita=False)
        self.assertEqual({s: self.czytaj(s) for s in PLIKI}, przed)
        self.assertTrue(self.istnieje("app/szablon/komponenty/config-liczniki/config-liczniki.js"))
        self.assertFalse(self.istnieje("app/szablon/komponenty/liczniki"))
        self.assertGreater(wynik.zamiany["app/szablon/manifest.json"], 0)

    def test_ostrzega_o_zapisie_w_nazwach_funkcji_i_modulow(self) -> None:
        (self.korzen / "app/szablon/komponenty/inny/inny.js").write_text("const configLiczniki = 1; import config_liczniki; CONFIG_LICZNIKI;\n", encoding="utf-8")
        wynik = narzedzie.przenies_komponent(self.korzen, "config-liczniki", "liczniki", zakres=self.ZAKRES, uzyj_gita=False)
        ostrzezenie = next(o for o in wynik.ostrzezenia if o.startswith("inny.js"))
        for zapis in ("configLiczniki", "config_liczniki", "CONFIG_LICZNIKI"):
            self.assertIn(zapis, ostrzezenie)

    def test_ostrzega_o_zbiegu_nowego_identyfikatora_z_istniejacym(self) -> None:
        (self.korzen / "app/szablon/komponenty/inny/inny.js").write_text('h("h2", { id: "liczniki-nowe" });\n', encoding="utf-8")
        wynik = narzedzie.przenies_komponent(self.korzen, "config-liczniki", "liczniki", zakres=self.ZAKRES, uzyj_gita=False)
        self.assertTrue(any("liczniki-nowe" in o and "zbiegają" in o for o in wynik.ostrzezenia), wynik.ostrzezenia)


@unittest.skipUnless(git_dostepny(), "brak programu git")
class TestZGitem(PodstawaDrzewa):
    def git(self, *argumenty: str) -> str:
        return subprocess.run(["git", "-C", str(self.korzen), *argumenty], check=True, capture_output=True, text=True).stdout

    def test_przeniesienie_jest_rozpoznawane_jako_zmiana_nazwy(self) -> None:
        for nazwa in ("config-liczniki.css", "config-liczniki.js", "config-liczniki-ladowanie.js"):  # git rozpoznaje zmianę nazwy od ok. połowy zgodnej treści
            plik = self.korzen / "app/szablon/komponenty/config-liczniki" / nazwa
            plik.write_text(plik.read_text(encoding="utf-8") + "".join(f"/* wypełnienie {i} */\n" for i in range(30)), encoding="utf-8")
        self.git("init", "-q")
        self.git("add", "-A")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-q", "-m", "stan wyjściowy")
        narzedzie.przenies_komponent(self.korzen, "config-liczniki", "liczniki", zakres=["app/szablon", "app/testy/przegladarka"])
        self.git("add", "-A")
        zmiany = self.git("status", "--porcelain").splitlines()
        przeniesienia = sorted(w for w in zmiany if w.startswith("R"))
        self.assertEqual(len(przeniesienia), 3, zmiany)  # pliki komponentu; README zostaje pod swoją nazwą i zmienia się tylko w katalogu
        self.assertTrue(any("config-liczniki-ladowanie.js -> app/szablon/komponenty/liczniki/liczniki-ladowanie.js" in w for w in przeniesienia), przeniesienia)

    def test_plik_nieznany_gitowi_to_blad_z_opisem(self) -> None:
        self.git("init", "-q")  # nic nie dodane do indeksu: `git mv` odmawia przenoszenia nieśledzonych plików
        with self.assertRaisesRegex(narzedzie.BladPrzenoszenia, "git mv .* nie powiodło się"):
            narzedzie.przenies_komponent(self.korzen, "config-liczniki", "liczniki", zakres=["app/szablon"])


class TestBledowUzycia(PodstawaDrzewa):
    def test_nieistniejacy_komponent(self) -> None:
        with self.assertRaisesRegex(narzedzie.BladPrzenoszenia, "Nie ma komponentu „nie-ma”"):
            narzedzie.przenies_komponent(self.korzen, "nie-ma", "liczniki", uzyj_gita=False)

    def test_zajeta_nowa_nazwa(self) -> None:
        with self.assertRaisesRegex(narzedzie.BladPrzenoszenia, "jest już zajęta"):
            narzedzie.przenies_komponent(self.korzen, "config-liczniki", "inny", uzyj_gita=False)

    def test_zla_nazwa_i_identyczne_nazwy(self) -> None:
        for stara, nowa in (("config-liczniki", "Liczniki"), ("config-liczniki", "liczniki_x"), ("config-liczniki", "-liczniki"), ("config-liczniki", "config-liczniki")):
            with self.subTest(nowa=nowa), self.assertRaises(narzedzie.BladPrzenoszenia):
                narzedzie.przenies_komponent(self.korzen, stara, nowa, uzyj_gita=False)

    def test_brakujacy_zakres_i_plik_dodatkowy(self) -> None:
        with self.assertRaisesRegex(narzedzie.BladPrzenoszenia, "Zakres „app/nie-ma” nie istnieje"):
            narzedzie.przenies_komponent(self.korzen, "config-liczniki", "liczniki", zakres=["app/nie-ma"], uzyj_gita=False)
        with self.assertRaisesRegex(narzedzie.BladPrzenoszenia, "Plik dodatkowy"):
            narzedzie.przenies_komponent(self.korzen, "config-liczniki", "liczniki", pliki_dodatkowe={"wspolne/nie-ma.js": "wspolne/x.js"}, uzyj_gita=False)
        with self.assertRaisesRegex(narzedzie.BladPrzenoszenia, "Plik docelowy"):
            narzedzie.przenies_komponent(self.korzen, "config-liczniki", "liczniki", pliki_dodatkowe={"wspolne/config-liczniki-data.js": "manifest.json"}, uzyj_gita=False)
        with self.assertRaisesRegex(narzedzie.BladPrzenoszenia, "STARA=NOWA"):
            narzedzie.parsuj_pliki_dodatkowe(["bez-rownosci"])

    def test_po_bledzie_drzewo_zostaje_nietkniete(self) -> None:
        przed = {s: self.czytaj(s) for s in PLIKI}
        with contextlib.suppress(narzedzie.BladPrzenoszenia):
            narzedzie.przenies_komponent(self.korzen, "config-liczniki", "inny", uzyj_gita=False)
        self.assertEqual({s: self.czytaj(s) for s in PLIKI}, przed)


class TestWierszaPolecen(PodstawaDrzewa):
    def uruchom(self, *argumenty: str) -> tuple[int, str, str]:
        wyjscie, bledy = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(wyjscie), contextlib.redirect_stderr(bledy):
            kod = narzedzie.main([*argumenty, "--korzen", str(self.korzen), "--bez-git"])
        return kod, wyjscie.getvalue(), bledy.getvalue()

    def test_przebieg_z_podsumowaniem(self) -> None:
        kod, wyjscie, bledy = self.uruchom("--z", "config-liczniki", "--na", "liczniki", "--zakres", "app/szablon")
        self.assertEqual(kod, 0, bledy)
        self.assertIn("Wykonano: komponent config-liczniki → liczniki.", wyjscie)
        self.assertIn("przeniesiono app/szablon/komponenty/liczniki/config-liczniki.js → app/szablon/komponenty/liczniki/liczniki.js", wyjscie)
        self.assertIn("poza zakresem", bledy)

    def test_proba_i_blad_uzycia(self) -> None:
        kod, wyjscie, _ = self.uruchom("--z", "config-liczniki", "--na", "liczniki", "--sucho")
        self.assertEqual(kod, 0)
        self.assertIn("Próba (nic nie zapisano)", wyjscie)
        kod, _, bledy = self.uruchom("--z", "nie-ma", "--na", "liczniki")
        self.assertEqual(kod, 1)
        self.assertIn("Błąd: Nie ma komponentu", bledy)


if __name__ == "__main__":
    unittest.main()
