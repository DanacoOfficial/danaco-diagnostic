"""Kolejność kaskady interfejsu: arkusze i moduły w `szablon/manifest.json` mają dokładnie kolejność zamrożoną w `kontrakt/kaskada.json`
(zmiana kolejności = świadoma zmiana pliku kontraktu w tym samym commicie), pary z `zaleznosci_kaskady` są zachowane (komponent rozszerzający
po rozszerzanym), a składanie z manifestu daje bajtowo ten sam `<style>` i skrypt, co składanie z wpisów `index.html` sprzed manifestu."""

import hashlib
import json
import re
import unittest
from pathlib import Path

from danaco_diagnostic.interfejs import manifest, skladanie

KORZEN_REPOZYTORIUM = Path(__file__).resolve().parents[3]
KATALOG_SZABLONU = KORZEN_REPOZYTORIUM / "app" / "szablon"
INDEX = KATALOG_SZABLONU / "index.html"
PLIK_KONTRAKTU = Path(__file__).resolve().parent / "kontrakt" / "kaskada.json"
# Wycinki z nowymi wierszami na brzegach — tak, jak liczono odciski sprzed manifestu.
WZORZEC_STYLU = re.compile(r"<style>(.*?)</style>", re.DOTALL)
WZORZEC_PROGRAMU = re.compile(r'<script id="program">(.*?)</script>', re.DOTALL)
# Pakiety na żądanie sprzed manifestu (stała `PAKIETY_NA_ZADANIE` z `skladanie_interfejsu.py` w commicie c0c4da0): odniesienie dla składania referencyjnego.
PAKIETY_PRZED_MANIFESTEM = {
    "narzedzia": ("komponenty/config-releases/config-releases.js", "komponenty/config-costs/config-costs.js", "komponenty/config-orders/config-orders.js",
                  "komponenty/config-accounts/config-accounts.js", "komponenty/config-dostepy/config-dostepy.js", "komponenty/odwiedziny/odwiedziny.js"),
    "hooki": ("komponenty/config-hooks/config-hooks.js",),
    "obszary": ("komponenty/danaco-too/danaco-too.js", "komponenty/centrum-napraw/centrum-napraw.js", "komponenty/polaczenia/polaczenia.js",
                "komponenty/uwierzytelnienia/uwierzytelnienia.js", "komponenty/automatyzacje/automatyzacje.js"),
    "config": (
        "komponenty/zakladka-config/zakladka-config.js", "komponenty/config-miejsce/config-miejsce.js", "komponenty/config-edycja/config-edycja.js",
        "komponenty/config-uruchomienia/config-uruchomienia.js", "komponenty/config-alarmy/config-alarmy.js", "komponenty/config-raport/config-raport.js",
        "komponenty/config-wersje/config-wersje.js", "komponenty/config-zmiany/config-zmiany.js", "komponenty/config-code-cli/config-code-cli.js",
        "komponenty/config-podglad-zasobu/config-podglad-zasobu.js", "komponenty/config-instrukcja/config-instrukcja.js", "komponenty/config-mcp/config-mcp.js",
        "komponenty/config-podagenci/config-podagenci.js", "komponenty/config-zmienne-danaco/config-zmienne-danaco.js", "komponenty/config-polityka/config-polityka.js",
        "komponenty/config-nowe-miejsce/config-nowe-miejsce.js", "komponenty/config-historia-zasobow/config-historia-zasobow.js", "komponenty/config-publikacja/config-publikacja.js",
        "komponenty/config-zasoby/config-zasoby.js",
    ),
}
# Odciski SHA-256 złożonego `<style>` i skryptu programu z dnia wprowadzenia manifestu (18.10.2026, commit c0c4da0 — pliki interfejsu
# bez zmian wobec dzisiejszego drzewa) oraz odcisk plików interfejsu, dla których je policzono: porównanie obowiązuje, dopóki pliki się nie zmienią.
ODCISK_STYLU_PRZED_MANIFESTEM = "0bc4e29e556bd1871e69a81744a6e0f97802644bb8faf40089c3b60e85e5639f"
ODCISK_SKRYPTU_PRZED_MANIFESTEM = "bdd66ecf91a94e51f05f2e4d18639b5b28e2daefc994b5abf08530936823ff02"
ODCISK_PLIKOW_INTERFEJSU = "f066a7e5620135550e6301824393188995f36a64eb4d7282d8eba792e1006dd5"


def _skrot(tekst: str) -> str:
    return hashlib.sha256(tekst.encode("utf-8")).hexdigest()


def odcisk_plikow_interfejsu(korzen: Path) -> str:
    """Skrót treści wszystkich plików komponentów, modułów wspólnych i warstw ogólnych (bez `index.html` i manifestu)."""
    skrot = hashlib.sha256()
    for plik in sorted(p for p in korzen.rglob("*") if p.suffix in skladanie.PLIKI_INTERFEJSU and p.relative_to(korzen).parts[0] in ("komponenty", "wspolne", "style")):
        skrot.update(plik.relative_to(korzen).as_posix().encode("utf-8") + b"\0" + plik.read_bytes() + b"\0")
    return skrot.hexdigest()


def zloz_jak_przed_manifestem(index: Path) -> tuple[str, str]:
    """Składanie referencyjne — algorytm sprzed manifestu: arkusze i moduły z wpisów `<link>`/`<script>` w `index.html` w kolejności pliku,
    pakiety z zamrożonej stałej; zwraca treść `<style>` i skryptu programu."""
    korzen = index.parent.resolve()
    tekst = index.read_text(encoding="utf-8")
    arkusze = skladanie.WZORZEC_ARKUSZA.findall(tekst)
    moduly = tuple(skladanie.WZORZEC_MODULU.findall(tekst))
    css = skladanie.zwez_css("\n".join(skladanie._czytaj(korzen, korzen / a).strip("\n") for a in arkusze))
    program, wypisane = skladanie._zloz_glowny_program(korzen, moduly, PAKIETY_PRZED_MANIFESTEM)
    symbole = sorted({n for nazwa in PAKIETY_PRZED_MANIFESTEM for n in skladanie._symbole_pakietu(korzen, nazwa, set(wypisane), PAKIETY_PRZED_MANIFESTEM)[0]})
    if symbole:
        program += "\n\nObject.assign(SYMBOLE_PAKIETOW, { " + ", ".join(symbole) + " });"
    return css, f'(function () {{\n"use strict";\n\n{program}\n}})();'


class TestKolejnosciKaskady(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.kontrakt = json.loads(PLIK_KONTRAKTU.read_text(encoding="utf-8"))
        cls.manifest = manifest.wczytaj(KATALOG_SZABLONU)
        cls.rozwiazany = manifest.rozwiaz(KATALOG_SZABLONU, cls.manifest)

    def test_kolejnosc_arkuszy_i_modulow_rowna_sie_kontraktowi(self) -> None:
        self.assertEqual(tuple(self.kontrakt), ("arkusze", "moduly"))
        self.assertEqual(list(self.manifest.arkusze), self.kontrakt["arkusze"], "Zmiana kolejności arkuszy wymaga zmiany kontrakt/kaskada.json w tym samym commicie.")
        self.assertEqual(list(self.manifest.moduly), self.kontrakt["moduly"], "Zmiana kolejności modułów wymaga zmiany kontrakt/kaskada.json w tym samym commicie.")

    def test_warstwy_ogolne_przed_komponentami(self) -> None:
        self.assertEqual(list(self.manifest.arkusze[:3]), ["style/motyw.css", "style/podstawa.css", "style/uklad.css"])
        self.assertTrue(all(manifest.nazwa_komponentu(w) is not None for w in self.manifest.arkusze[3:]))
        self.assertEqual(self.manifest.moduly[-1], "wspolne/uruchomienie.js", "ostatnim wpisem montującym jest uruchomienie strony")

    def test_pary_zaleznosci_kaskady_sa_zachowane(self) -> None:
        pozycje = {manifest.nazwa_komponentu(w): i for i, w in enumerate(self.manifest.arkusze) if manifest.nazwa_komponentu(w)}
        oczekiwane = {("kosz", "tabela-plikow"), ("poczta", "tabela-plikow"), ("config-edycja", "zakladka-config")}
        self.assertTrue(oczekiwane <= set(self.manifest.zaleznosci_kaskady), "lista zamierzonych par z szablon/README.md")
        for rozszerzajacy, rozszerzany in self.manifest.zaleznosci_kaskady:
            with self.subTest(para=(rozszerzajacy, rozszerzany)):
                self.assertIn(rozszerzajacy, pozycje)
                self.assertIn(rozszerzany, pozycje)
                self.assertGreater(pozycje[rozszerzajacy], pozycje[rozszerzany], f"{rozszerzajacy} rozszerza {rozszerzany}, więc jego arkusz musi być później")

    def test_sklad_z_manifestu_rowny_skladowi_z_wpisow_index(self) -> None:
        """Test migracyjny: manifest nie zmienia wyniku składania — `<style>` i skrypt są bajtowo takie same jak ze składania po wpisach `index.html`."""
        styl_ref, skrypt_ref = zloz_jak_przed_manifestem(INDEX)
        strona = skladanie.zloz_szablon(INDEX)
        self.assertEqual(WZORZEC_STYLU.search(strona).group(1), f"\n{styl_ref}\n")
        self.assertEqual(WZORZEC_PROGRAMU.search(strona).group(1), f"\n{skrypt_ref}\n")
        self.assertEqual(self.rozwiazany.pakiety, PAKIETY_PRZED_MANIFESTEM)

    def test_odciski_sprzed_manifestu(self) -> None:
        """Odciski złożonego `<style>` i skryptu z dnia wprowadzenia manifestu; sprawdzane, dopóki pliki interfejsu są te same, co wtedy
        (po zmianie komponentów odcisk plików się zmienia, a równość z wersją sprzed manifestu pilnuje test składania referencyjnego)."""
        if odcisk_plikow_interfejsu(KATALOG_SZABLONU) != ODCISK_PLIKOW_INTERFEJSU:
            self.skipTest("Pliki interfejsu zmieniły się od zapisania odcisków — równość ze składaniem sprzed manifestu sprawdza test składania referencyjnego.")
        strona = skladanie.zloz_szablon(INDEX)
        self.assertEqual(_skrot(WZORZEC_STYLU.search(strona).group(1)), ODCISK_STYLU_PRZED_MANIFESTEM)
        self.assertEqual(_skrot(WZORZEC_PROGRAMU.search(strona).group(1)), ODCISK_SKRYPTU_PRZED_MANIFESTEM)


if __name__ == "__main__":
    unittest.main()
