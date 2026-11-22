# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import base64
import hashlib
import json
import re
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

from danaco_diagnostic import page
from danaco_diagnostic import wersja_programu
from danaco_diagnostic.interface_assembly import zloz_szablon
from danaco_diagnostic.page import MIEJSCE_NA_STAN, ZNACZNIK_WERSJI, Strona, osadz_json, wstaw_zasoby, wygeneruj, zbuduj_polityke

from .base import PrzypadekZKatalogiem, ustawienia_probne
from .sample_state import stan_zbiorczy

SZABLON = Path(__file__).resolve().parents[1] / "template" / "index.html"
ZASOBY = SZABLON.parent / "resources"
# Limit 2 300 000 B (decyzja koordynatora): ostatni pomiar przed zmianą limitu to 2 242 414 B; wzrost o 126 743 B
# pochodzi z zakładki panelu Code CLI (zlecona przez właściciela).
# Limit dla strony z wyolbrzymionym stanem próbnym (ok. 480 KB stanu i zasobów); budżet strony z żywym stanem (< 2 000 000 B) pilnuje `LIMIT_STRONY_B` w releases.py
# i test_on_demand_packages.py.
LIMIT_ROZMIARU_B = 2_300_000
STAN_PROBNY = {
    "wersja_kontraktu": 1,
    "wygenerowano": "2026-10-03T15:00:00Z",
    "zrodlo": "danaco-nexus",
    "kolejnosc": ["danaco-nexus"],
    "adresy_strony": ["http://127.0.0.1:8960", "http://10.77.0.2:8960"],
    "serwer_akcji": "danaco-nexus",
    "akcje_mozliwe": True,
    "akcje_powod": None,
    "serwery": {"danaco-nexus": {"serwer": "danaco-nexus", "osiagalny": True, "alarmy": []}},
}


def _szablon_z_wersja(wersja: str | None = None) -> str:
    tekst = wstaw_zasoby(zloz_szablon(SZABLON), ZASOBY)
    return tekst.replace(ZNACZNIK_WERSJI, wersja_programu() if wersja is None else wersja)


def _skrot(tekst: str) -> str:
    return "'sha256-" + base64.b64encode(hashlib.sha256(tekst.encode("utf-8")).digest()).decode("ascii") + "'"


class TestOsadzaniaStanu(unittest.TestCase):
    def test_znaki_niebezpieczne_sa_zamieniane_na_sekwencje(self) -> None:
        dane = {"tekst": "</script><img src=x onerror=alert(1)>", "firma": "A & B", "separatory": "a b c"}
        osadzony = osadz_json(dane)
        for znak in ("<", ">", "&", " ", " "):
            self.assertNotIn(znak, osadzony)
        self.assertEqual(json.loads(osadzony), dane)

    def test_polskie_znaki_zostaja_czytelne(self) -> None:
        self.assertIn("zażółć gęślą jaźń", osadz_json({"t": "zażółć gęślą jaźń"}))

    def test_nan_i_nieskonczonosc_staja_sie_null(self) -> None:
        osadzony = osadz_json({"a": float("nan"), "b": [float("inf"), 1.5], "c": {"d": float("-inf")}})
        self.assertEqual(json.loads(osadzony), {"a": None, "b": [None, 1.5], "c": {"d": None}})


class TestGenerowania(unittest.TestCase):
    def test_stan_trafia_do_elementu_stan_poczatkowy(self) -> None:
        html = wygeneruj(STAN_PROBNY, SZABLON)
        dopasowanie = MIEJSCE_NA_STAN.search(html)
        self.assertIsNotNone(dopasowanie)
        self.assertEqual(json.loads(dopasowanie.group(2)), STAN_PROBNY)

    def test_poza_stanem_i_polityka_szablon_zostaje_bez_zmian(self) -> None:
        szablon = _szablon_z_wersja()
        html = wygeneruj(STAN_PROBNY, SZABLON)
        def bez_stanu(t: str) -> str:
            return re.sub(r"(<script id=\"stan-poczatkowy\" type=\"application/json\">).*?(</script>)", r"\1\2", t, flags=re.S)

        def bez_polityki(t: str) -> str:
            return re.sub(r'(id="polityka-tresci" content=")[^"]*', r"\1", t)

        self.assertEqual(bez_polityki(bez_stanu(html)), bez_polityki(bez_stanu(szablon)))

    def test_wersja_programu_trafia_do_skryptu_strony_i_jego_skrotu(self) -> None:
        html = wygeneruj(STAN_PROBNY, SZABLON, "a1b2c3d")
        self.assertIn('const WERSJA_STRONY = "a1b2c3d";', html)
        self.assertNotIn(ZNACZNIK_WERSJI, html)
        skrypt = re.search(r'<script id="program">(.*?)</script>', html, re.S).group(1)
        self.assertIn(f"script-src {_skrot(skrypt)}", re.search(r'id="polityka-tresci" content="([^"]*)"', html).group(1))

    def test_wersja_programu_domyslnie_pochodzi_z_pliku_wydania(self) -> None:
        self.assertIn(f'const WERSJA_STRONY = "{wersja_programu()}";', wygeneruj(STAN_PROBNY, SZABLON))

    def test_wersja_ze_znakami_spoza_skrotu_wydania_nie_psuje_skryptu(self) -> None:
        html = wygeneruj(STAN_PROBNY, SZABLON, '";alert(1);"')
        self.assertIn('const WERSJA_STRONY = "nieznana";', html)
        self.assertNotIn("alert(1)", html)

    def test_polityka_ma_skroty_skryptu_i_stylu_oraz_adresy_uslugi(self) -> None:
        szablon = _szablon_z_wersja()
        skrypt = re.search(r'<script id="program">(.*?)</script>', szablon, re.S).group(1)
        styl = re.search(r"<style>(.*?)</style>", szablon, re.S).group(1)
        polityka = re.search(r'id="polityka-tresci" content="([^"]*)"', wygeneruj(STAN_PROBNY, SZABLON)).group(1)
        self.assertIn(f"script-src {_skrot(skrypt)}", polityka)
        self.assertIn(f"style-src {_skrot(styl)}", polityka)
        self.assertIn("connect-src 'self' http://127.0.0.1:8960 http://10.77.0.2:8960", polityka)
        self.assertNotIn("unsafe-inline", polityka)
        self.assertIn("default-src 'none'", polityka)
        self.assertIn("img-src 'self' data:; font-src data:;", polityka)
        self.assertIn("manifest-src 'self'; worker-src 'self';", polityka)

    def test_polityka_zna_skroty_pakietow_edytora_i_terminala_i_nie_zawiera_nic_wiecej(self) -> None:
        edytor = (SZABLON.parent / "editor" / "editor.js").read_bytes().decode("utf-8")
        terminal = (SZABLON.parent / "terminal" / "terminal.js").read_bytes().decode("utf-8")
        polityka = re.search(r'id="polityka-tresci" content="([^"]*)"', wygeneruj(STAN_PROBNY, SZABLON)).group(1)
        skrypty = re.search(r"script-src ([^;]*)", polityka).group(1).split(" ")
        self.assertEqual(len(skrypty), 4)
        self.assertEqual(skrypty[1:], [_skrot(edytor), _skrot(terminal), "blob:"])
        self.assertNotIn("unsafe-inline", polityka)
        self.assertNotIn("unsafe-eval", polityka)

    def test_polityka_zna_skroty_arkuszy_pakietow_na_zadanie(self) -> None:
        """Arkusze komponentów pakietów na żądanie strona wstawia przy ładowaniu pakietu, więc `style-src` ma skrót każdego z nich (i nic poza skrótami)."""
        from danaco_diagnostic.interface_assembly import PAKIETY_NA_ZADANIE, arkusz_pakietu
        szablon = _szablon_z_wersja()
        styl = re.search(r"<style>(.*?)</style>", szablon, re.S).group(1)
        polityka = re.search(r'id="polityka-tresci" content="([^"]*)"', wygeneruj(STAN_PROBNY, SZABLON)).group(1)
        style = re.search(r"style-src ([^;]*)", polityka).group(1).split(" ")
        oczekiwane = [_skrot(arkusz_pakietu(SZABLON, n)) for n in PAKIETY_NA_ZADANIE if arkusz_pakietu(SZABLON, n)]
        self.assertEqual(style, [_skrot(styl), *oczekiwane])
        self.assertIn(_skrot(arkusz_pakietu(SZABLON, "printer")), style)
        self.assertEqual([s for s in style if not s.startswith("'sha256-")], [])

    def test_filtr_odpowiedzi_terminala_usuwa_odpowiedzi_i_zdarzenia_fokusu_a_zostawia_klawisze(self) -> None:
        tekst = zloz_szablon(SZABLON)
        wzorzec = re.search(r"const TERMINAL_ODPOWIEDZI = /(.*)/g;", tekst).group(1)
        regex = re.compile(wzorzec)
        odpowiedzi = ["\x1b[I", "\x1b[O", "\x1b[?1;2c", "\x1b[>0;276;0c", "\x1b[12;5R", "\x1b[0n", "\x1b[?2026;2$y", "\x1b]11;rgb:1818/1818/1818\x07", "\x1bP1$r0m\x1b\\"]
        klawisze = ["\x1b[A", "\x1b[1;5C", "a", "\x1bOP", "\x1b[3~", "\x1b[<0;10;5M", "\x03", "echo\r"]
        for tresc in odpowiedzi:
            self.assertEqual(regex.sub("", tresc), "", repr(tresc))
        for tresc in klawisze:
            self.assertEqual(regex.sub("", tresc), tresc, repr(tresc))
        self.assertEqual(regex.sub("", "ec\x1b[I\x1b[?1;2cho"), "echo")

    def test_pakiet_terminala_nie_tworzy_elementow_style_ani_atrybutu_style(self) -> None:
        pakiet = (SZABLON.parent / "terminal" / "terminal.js").read_text(encoding="utf-8")
        self.assertNotIn('createElement("style")', pakiet)
        self.assertNotIn('setAttribute("style"', pakiet)
        self.assertNotIn("eval(", pakiet)
        self.assertNotIn("new Function", pakiet)

    def test_bez_pakietow_edytora_i_terminala_polityka_ma_tylko_skrot_programu(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            szablon = Path(tmp) / "index.html"
            szablon.write_text(zloz_szablon(SZABLON), encoding="utf-8")
            shutil.copytree(ZASOBY, Path(tmp) / "resources")
            polityka = re.search(r'id="polityka-tresci" content="([^"]*)"', wygeneruj(STAN_PROBNY, szablon)).group(1)
        self.assertEqual(re.search(r"script-src ([^;]*)", polityka).group(1).split(" ")[1:], ["blob:"])

    def test_jedynym_zrodlem_skryptow_poza_skrotami_jest_blob_dla_modulu_dzwieku(self) -> None:
        polityka = zbuduj_polityke(["http://127.0.0.1:9180"], "'sha256-a'", "'sha256-b'")
        skrypty = re.search(r"script-src ([^;]*)", polityka).group(1).split(" ")
        self.assertEqual([s for s in skrypty if not s.startswith("'sha256-")], ["blob:"])
        self.assertNotIn("'self'", skrypty)
        self.assertNotIn("data:", skrypty)
        self.assertIn("worker-src 'self';", polityka)

    def test_niepoprawne_adresy_nie_trafiaja_do_polityki(self) -> None:
        polityka = zbuduj_polityke(["http://ok.example:8960", "http://zly'; script-src *", "javascript:alert(1)", 5, "http://[fd00::1]:8960"], "'sha256-a'", "'sha256-b'")
        self.assertIn("connect-src 'self' http://ok.example:8960 http://[fd00::1]:8960;", polityka + ";")
        self.assertNotIn("script-src *", polityka)
        self.assertNotIn("javascript", polityka)

    def test_uszkodzony_szablon_zglasza_blad(self) -> None:
        naprawy = {
            "brak miejsca na stan": lambda t: t.replace('id="stan-poczatkowy"', 'id="inny"'),
            "dwa skrypty programu": lambda t: t + '<script id="program"></script>',
            "brak polityki treści": lambda t: t.replace('id="polityka-tresci"', 'id="inna-polityka"'),
        }
        for nazwa, naprawa in naprawy.items():
            with self.subTest(uszkodzenie=nazwa), tempfile.TemporaryDirectory() as tmp:
                plik = Path(tmp) / "szablon.html"
                plik.write_text(naprawa(zloz_szablon(SZABLON)), encoding="utf-8")
                with self.assertRaises(ValueError):
                    wygeneruj(STAN_PROBNY, plik)

    def test_zasoby_wstawione_jako_data_bez_odwolan_zasob(self) -> None:
        html = wygeneruj(STAN_PROBNY, SZABLON)
        self.assertNotIn("zasob:", html)
        self.assertEqual(html.count('url("data:font/woff2;base64,'), 6)
        self.assertIn('src="data:image/png;base64,', html)

    def test_kazdy_zasob_szablonu_istnieje_i_ma_licencje(self) -> None:
        uzyte = set(re.findall(r"zasob:([a-z0-9-]+\.(?:woff2|png))", zloz_szablon(SZABLON)))
        self.assertGreaterEqual(len(uzyte), 9)
        for nazwa in uzyte:
            with self.subTest(zasob=nazwa):
                self.assertTrue((ZASOBY / nazwa).is_file())
        for kroj in ("plus-jakarta-sans", "manrope", "dm-sans"):
            with self.subTest(licencja=kroj):
                self.assertIn("SIL Open Font License", (ZASOBY / f"{kroj}-license.txt").read_text(encoding="utf-8"))
        wykaz = (ZASOBY / "README.md").read_text(encoding="utf-8")
        for plik in ZASOBY.iterdir():
            with self.subTest(wykaz=plik.name):
                self.assertIn(plik.name, wykaz)

    def test_naprawy_po_zalogowaniu_nie_wymagaja_hasla(self) -> None:
        tekst = zloz_szablon(SZABLON)
        for zdanie in ("Wymaga hasła", "wymaga hasła i potwierdzenia", "po podaniu hasła", "Hasło nie zostanie wysłane"):
            with self.subTest(zdanie=zdanie):
                self.assertNotIn(zdanie, tekst)

    def test_brak_zasobu_zglasza_blad(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            plik = Path(tmp) / "index.html"
            plik.write_text(zloz_szablon(SZABLON), encoding="utf-8")
            shutil.copytree(ZASOBY, Path(tmp) / "resources")
            (Path(tmp) / "resources" / "manrope-variable-latin.woff2").unlink()
            with self.assertRaisesRegex(ValueError, "brak zasobu manrope-variable-latin.woff2"):
                wygeneruj(STAN_PROBNY, plik)

    def test_rozmiar_strony_z_pelnym_stanem_probnym(self) -> None:
        html = wygeneruj(stan_zbiorczy(["http://127.0.0.1:9180"]), SZABLON)
        self.assertLess(len(html.encode("utf-8")), LIMIT_ROZMIARU_B)

    def test_w_szablonie_jest_jedno_miejsce_na_stan_z_pustym_poczatkiem(self) -> None:
        szablon = zloz_szablon(SZABLON)
        znalezione = MIEJSCE_NA_STAN.findall(szablon)
        self.assertEqual(len(znalezione), 1)
        self.assertEqual(znalezione[0][1], "null")


class TestZapisuStrony(PrzypadekZKatalogiem):
    def przygotuj(self) -> Strona:
        ustawienia = ustawienia_probne(self.katalog)
        (ustawienia.katalog_aplikacji / "template").mkdir(parents=True)
        (ustawienia.katalog_aplikacji / page.NAZWA_SZABLONU).write_text(zloz_szablon(SZABLON), encoding="utf-8")
        shutil.copytree(ZASOBY, ustawienia.katalog_aplikacji / "template" / "resources")
        ustawienia.wyjscie.mkdir(parents=True, exist_ok=True)
        return Strona(ustawienia)

    def test_zapis_tworzy_plik_z_prawami_i_bez_plikow_tymczasowych(self) -> None:
        s = self.przygotuj()
        cel = s.zapisz(STAN_PROBNY)
        self.assertEqual(cel, s.ustawienia.wyjscie / "index.html")
        self.assertEqual(stat.S_IMODE(cel.stat().st_mode), 0o644)
        self.assertEqual([p.name for p in s.ustawienia.wyjscie.iterdir() if p.name != "app"], ["index.html"])
        self.assertEqual(cel.read_text(encoding="utf-8"), s.renderuj(STAN_PROBNY))

    def test_kolejny_zapis_podmienia_zawartosc(self) -> None:
        s = self.przygotuj()
        s.zapisz(STAN_PROBNY)
        drugi = dict(STAN_PROBNY, wygenerowano="2026-10-03T15:01:00Z")
        s.zapisz(drugi)
        dopasowanie = MIEJSCE_NA_STAN.search((s.ustawienia.wyjscie / "index.html").read_text(encoding="utf-8"))
        self.assertEqual(json.loads(dopasowanie.group(2))["wygenerowano"], "2026-10-03T15:01:00Z")

    def test_niepowodzenie_zostawia_poprzedni_plik_nietkniety(self) -> None:
        s = self.przygotuj()
        cel = s.zapisz(STAN_PROBNY)
        przed = cel.read_text(encoding="utf-8")
        with self.assertRaises(TypeError):
            s.zapisz({"zrodlo": {1, 2}})
        self.assertEqual(cel.read_text(encoding="utf-8"), przed)
        self.assertEqual([p.name for p in s.ustawienia.wyjscie.iterdir() if p.name != "app"], ["index.html"])

    def test_zapisana_strona_nie_zawiera_danych_serwerow(self) -> None:
        s = self.przygotuj()
        tekst = s.zapisz(STAN_PROBNY).read_text(encoding="utf-8")
        osadzony = json.loads(re.search(r'<script id="stan-poczatkowy" type="application/json">(.*?)</script>', tekst, re.S).group(1))
        self.assertEqual(osadzony["serwery"], {})
        self.assertEqual(osadzony["adresy_strony"], STAN_PROBNY["adresy_strony"])
        self.assertNotIn("progi", osadzony)

    def test_brak_szablonu_zglasza_blad_a_nie_tworzy_pliku(self) -> None:
        s = self.przygotuj()
        (s.ustawienia.katalog_aplikacji / page.NAZWA_SZABLONU).unlink()
        with self.assertRaises(FileNotFoundError):
            s.zapisz(STAN_PROBNY)
        self.assertFalse((s.ustawienia.wyjscie / "index.html").exists())


class TestSzablonuStrony(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tekst = zloz_szablon(SZABLON)
        cls.skrypt = re.search(r'<script id="program">(.*?)</script>', cls.tekst, re.S).group(1)

    def test_brak_zasobow_zewnetrznych(self) -> None:
        bez_ikony = re.sub(r"<link rel=\"icon\"[^>]*>", "", self.tekst)
        self.assertEqual(re.findall(r"""(?:src|href)\s*=\s*["']\s*(?:https?:)?//""", bez_ikony), [])
        self.assertNotIn("@import", self.tekst)
        self.assertEqual(re.findall(r"url\(\s*[\"']?(?:https?:)?//", self.tekst), [])

    def test_brak_niebezpiecznych_wywolan_przegladarki(self) -> None:
        for zakazane in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function", "setAttribute(\"style\"", "javascript:"):
            with self.subTest(zakazane=zakazane):
                self.assertFalse(zakazane in self.skrypt, f"W skrypcie strony jest zakazane wyrażenie: {zakazane}")

    def test_podstawowe_wlasciwosci_dokumentu(self) -> None:
        self.assertTrue('<html lang="pl">' in self.tekst)
        self.assertRegex(self.tekst, r"<title>[^<]+</title>")
        self.assertIn('name="viewport"', self.tekst)
        self.assertIn('id="polityka-tresci"', self.tekst)
        self.assertRegex(self.tekst, r"<noscript[ >]")

    def test_plik_ma_konce_linii_unix_i_znak_konca(self) -> None:
        self.assertNotIn("\r", self.tekst)
        self.assertTrue(self.tekst.endswith("\n"))
        self.assertIsNone(re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", self.tekst))

    def test_brak_emoji(self) -> None:
        self.assertIsNone(re.search("[\U0001F300-\U0001FAFF☀-➿]", self.tekst))

    def test_skladnia_skryptu(self) -> None:
        wezel = shutil.which("node")
        if wezel is None:
            self.skipTest("Brak programu node.")
        with tempfile.TemporaryDirectory() as tmp:
            sciezka = Path(tmp) / "program.js"
            sciezka.write_text(self.skrypt, encoding="utf-8")
            wynik = subprocess.run([wezel, "--check", str(sciezka)], capture_output=True, text=True, timeout=30)
        self.assertEqual(wynik.returncode, 0, wynik.stderr)


if __name__ == "__main__":
    unittest.main()
