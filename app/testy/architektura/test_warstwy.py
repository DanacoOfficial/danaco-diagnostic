"""Warstwy importów (projekt architektury, rozdz. B.1): moduł importuje tylko „w dół”, a inne domeny wyłącznie przez ich `__init__`.

Graf liczy narzędzie `narzedzia/architektura/graf_importow.py` (drzewo składniowe; aliasy rozwiązywane do modułów docelowych; węzły noszą
dawne nazwy modułów, więc zamrożona lista nie zmienia się, gdy kolejne pakiety prac przenoszą moduły). Dzisiejsze naruszenia są zamrożone
poniżej: lista ma tylko maleć (zapadka). Większość to import `BladAkcji` z `uwierzytelnianie` (przechodzi do `rdzen/bledy.py`) i wzajemne
importy domen, które znikają razem z rozbiciem centrów (fale 2–3). Po usunięciu aliasów (etap 5) lista ma być pusta."""

import importlib.util
import tempfile
import unittest
from pathlib import Path

REPOZYTORIUM = Path(__file__).resolve().parents[3]
NARZEDZIE = REPOZYTORIUM / "narzedzia" / "architektura" / "graf_importow.py"

# Naruszenia macierzy warstw z początku fali 1: „źródło -> cel” (identyfikatory węzłów, czyli dawne nazwy modułów).
NARUSZENIA_ZAMROZONE = frozenset("""
adresy_wlasciciela -> odwiedziny_klasyfikacja
akcje_zadan -> uwierzytelnianie
aktualizacje -> uwierzytelnianie
asystent -> akcje
asystent -> uwierzytelnianie
asystent_mowa -> uwierzytelnianie
asystent_ustawienia -> uwierzytelnianie
asystent_zalaczniki -> uwierzytelnianie
cloudflare_poczta -> uwierzytelnianie
config_accounts -> config_zakres
config_accounts -> costs
config_accounts -> orders
config_accounts -> uwierzytelnianie
config_accounts_akcje -> uwierzytelnianie
config_accounts_oauth -> uwierzytelnianie
config_akcje -> config_accounts
config_akcje -> uwierzytelnianie
config_git -> eksplorator
config_git -> uwierzytelnianie
config_historia -> uwierzytelnianie
config_hooki_zainstalowane -> danaco_code_cli_sessions
config_hooks -> repozytorium_konfiguracji
config_hooks -> uwierzytelnianie
config_hooks_akcje -> uwierzytelnianie
config_instrukcje -> uwierzytelnianie
config_limits -> config_zakres
config_limits -> uwierzytelnianie
config_mcp -> uwierzytelnianie
config_nakladka -> uwierzytelnianie
config_nowe_miejsce -> uwierzytelnianie
config_podagenci -> uwierzytelnianie
config_polityka -> repozytorium_konfiguracji
config_polityka -> uwierzytelnianie
config_proba -> uwierzytelnianie
config_rejestr -> eksplorator
config_usluga -> config_limits
config_usluga -> odczyty_zarzadzania
config_usluga -> uwierzytelnianie
config_wersje -> uwierzytelnianie
config_zakres -> uwierzytelnianie
config_zapis -> eksplorator
config_zapis -> uwierzytelnianie
config_zasoby -> config_accounts
config_zasoby -> config_limits
config_zasoby -> dostepy_akcje
config_zasoby -> eksplorator
config_zasoby -> uwierzytelnianie
config_zmiany -> uwierzytelnianie
config_zmienne_danaco -> uwierzytelnianie
danaco_code_cli_sessions -> eksplorator
danaco_code_cli_sessions -> kosz_wpisy
danaco_code_cli_sessions -> uwierzytelnianie
danaco_too -> uwierzytelnianie
dodawanie_serwerow -> uwierzytelnianie
dostep -> dostep_tunel
dostepy -> uwierzytelnianie
dostepy_akcje -> config_git
dostepy_akcje -> config_zakres
dostepy_akcje -> config_zapis
dostepy_akcje -> config_zasoby
dostepy_akcje -> uwierzytelnianie
dostepy_klucze -> uwierzytelnianie
dostepy_skutki -> config_git
dostepy_skutki -> uwierzytelnianie
dyski_szczegoly -> eksplorator
dyski_szczegoly -> kosz_wpisy
dyski_szczegoly -> uwierzytelnianie
dziennik_systemowy -> uwierzytelnianie
fail2ban -> uwierzytelnianie
git_repozytorium -> eksplorator
historia_alarmow -> uwierzytelnianie
hook_engine -> uwierzytelnianie
klucze_ssh -> eksplorator
konta_bezpieczenstwo -> eksplorator
konta_bezpieczenstwo -> kosz_wpisy
konta_bezpieczenstwo -> uwierzytelnianie
konta_serwera -> uwierzytelnianie
kontenery_akcje -> uwierzytelnianie
kopie -> uwierzytelnianie
mowa_google -> sasiedzi
mowa_zdalna -> sasiedzi
ochrona_adresow -> adresy_wlasciciela
odwiedziny -> adresy_wlasciciela
odwiedziny -> sasiedzi
odwiedziny -> uwierzytelnianie
odwiedziny_klasyfikacja -> adresy_wlasciciela
odwiedziny_zapytania -> uwierzytelnianie
odwiedziny_zbieranie -> adresy_wlasciciela
orders_actions -> uwierzytelnianie
pliki_serwerow -> sasiedzi
pliki_serwerow -> uwierzytelnianie
poczta -> uwierzytelnianie
poczta_serwerow -> pliki_serwerow
poczta_serwerow -> uwierzytelnianie
podglady_uprawnien -> uwierzytelnianie
powiadomienia_alarmow -> powiadomienia_push
powiadomienia_alarmow -> uwierzytelnianie
procesy -> uwierzytelnianie
procesy_lista -> uwierzytelnianie
releases_actions -> uwierzytelnianie
repozytorium_konfiguracji -> eksplorator
sasiedzi -> uwierzytelnianie
search_console -> uwierzytelnianie
stalwart -> uwierzytelnianie
stan -> config_raport
stan -> sasiedzi
strony_na_zadanie -> uwierzytelnianie
synchronizacja -> uwierzytelnianie
system -> eksplorator
terminal -> dostepy
terminal -> dostepy_akcje
terminal -> eksplorator
terminal -> uwierzytelnianie
tokeny_github -> uwierzytelnianie
uslugi -> zarzadzanie_uslugami
wdrozenie_konfiguracji -> eksplorator
witryny_caddy -> uwierzytelnianie
wstrzymanie_pakietow -> uwierzytelnianie
wyciszenia_alarmow -> uwierzytelnianie
wyniki_maszyn -> uwierzytelnianie
zadania_szczegoly -> sasiedzi
zadania_szczegoly -> uwierzytelnianie
zakonczenie_grup -> uwierzytelnianie
zapora -> uwierzytelnianie
zarzadzanie_poczta -> uwierzytelnianie
zarzadzanie_uslugami -> sasiedzi
zarzadzanie_uslugami -> uwierzytelnianie
""".strip().splitlines())


def wczytaj_narzedzie():
    """Moduł narzędzia grafu importów; poza repozytorium (np. kopia samego `app/`) testy tej grupy są pomijane."""
    if not NARZEDZIE.is_file():
        raise unittest.SkipTest("Brak narzedzia/architektura/graf_importow.py (testy uruchomione poza repozytorium).")
    specyfikacja = importlib.util.spec_from_file_location("graf_importow", NARZEDZIE)
    modul = importlib.util.module_from_spec(specyfikacja)
    specyfikacja.loader.exec_module(modul)
    return modul


def zapisz_drzewo(korzen: Path, pliki: dict[str, str]) -> None:
    for nazwa, tresc in pliki.items():
        sciezka = korzen / nazwa
        sciezka.parent.mkdir(parents=True, exist_ok=True)
        sciezka.write_text(tresc, encoding="utf-8")


ALIAS_KONTEKSTU = '''"""Alias zgodności: moduł przeniesiony do `rdzen/kontekst.py` (etap 1 migracji)."""
import sys as _sys

from .rdzen import kontekst as _modul

_sys.modules[__name__] = _modul
'''
PAKIET_PROBNY = {
    "__init__.py": "",
    "kontekst.py": ALIAS_KONTEKSTU,
    "rdzen/__init__.py": "",
    "rdzen/kontekst.py": (
        "from typing import TYPE_CHECKING\n\nfrom . import czas\n\nif TYPE_CHECKING:\n    from ..ustawienia import Ustawienia\n"
        "else:\n    from ..stan import zbierz\n"
    ),
    "rdzen/czas.py": "",
    "ustawienia/__init__.py": "from .model import Model\n",
    "ustawienia/model.py": "from .. import kontekst\n",
    "stan.py": "from .kontekst import Kontekst\nfrom . import config_raport\n",
    "config_raport.py": "from . import stan\n",
}


class TestReguly(unittest.TestCase):
    """Macierz warstw na sztucznych położeniach modułów."""

    def setUp(self) -> None:
        self.g = wczytaj_narzedzie()

    def naruszenie(self, zrodlo, cel, init_domeny: bool = False) -> bool:
        p = self.g.Polozenie
        return self.g.naruszenie_warstw(p(*zrodlo), p(*cel), init_domeny)

    def test_import_w_dol_jest_dozwolony_a_w_gore_nie(self) -> None:
        rdzen, ustawienia, wspolne = (0, "rdzen", None), (1, "ustawienia", None), (2, "wspolne", None)
        zbieracze, akcje, http, usluga = (3, "zbieracze", None), (5, "akcje", None), (6, "http", None), (7, "usluga", None)
        self.assertFalse(self.naruszenie(ustawienia, rdzen))
        self.assertFalse(self.naruszenie(wspolne, ustawienia))
        self.assertFalse(self.naruszenie(zbieracze, wspolne))
        self.assertFalse(self.naruszenie(http, akcje))
        self.assertFalse(self.naruszenie(usluga, http))
        self.assertTrue(self.naruszenie(rdzen, ustawienia))
        self.assertTrue(self.naruszenie(wspolne, zbieracze))
        self.assertTrue(self.naruszenie(zbieracze, (4, "domeny", "alarmy")))
        self.assertTrue(self.naruszenie(akcje, http))

    def test_rdzen_importuje_tylko_rdzen(self) -> None:
        self.assertFalse(self.naruszenie((0, "rdzen", None), (0, "rdzen", None)))
        for warstwa in ((1, "ustawienia", None), (2, "wspolne", None), (4, "domeny", "pliki")):
            self.assertTrue(self.naruszenie((0, "rdzen", None), warstwa))

    def test_wspolne_i_interfejs_nie_importuja_sie_nawzajem(self) -> None:
        wspolne, interfejs = (2, "wspolne", None), (2, "interfejs", None)
        self.assertFalse(self.naruszenie(wspolne, wspolne))
        self.assertTrue(self.naruszenie(wspolne, interfejs))
        self.assertTrue(self.naruszenie(interfejs, wspolne))

    def test_domeny_importuja_inne_domeny_tylko_przez_init(self) -> None:
        pliki, strony = (4, "domeny", "pliki"), (4, "domeny", "strony")
        self.assertFalse(self.naruszenie(pliki, pliki))
        self.assertFalse(self.naruszenie(pliki, strony, init_domeny=True))
        self.assertTrue(self.naruszenie(pliki, strony, init_domeny=False))

    def test_akcje_i_http_widza_wszystkie_domeny_a_polozenie_nieznane_nie_jest_oceniane(self) -> None:
        self.assertFalse(self.naruszenie((5, "akcje", None), (4, "domeny", "pliki")))
        self.assertFalse(self.naruszenie((None, None, None), (4, "domeny", "pliki")))
        self.assertFalse(self.naruszenie((0, "rdzen", None), (None, None, None)))


class TestGrafuNaProbnymPakiecie(unittest.TestCase):
    """Węzły, aliasy, importy względne i `TYPE_CHECKING` na małym pakiecie w katalogu tymczasowym."""

    def setUp(self) -> None:
        self.g = wczytaj_narzedzie()
        katalog = tempfile.TemporaryDirectory()
        self.addCleanup(katalog.cleanup)
        self.korzen = Path(katalog.name)
        zapisz_drzewo(self.korzen, PAKIET_PROBNY)
        self.graf, self.ident, self.moduly = self.g.zbuduj_graf(self.korzen)

    def test_alias_nie_jest_wezlem_a_modul_docelowy_nosi_dawna_nazwe(self) -> None:
        self.assertEqual(self.moduly["kontekst"].alias_dla, "rdzen.kontekst")
        self.assertEqual(self.ident["rdzen.kontekst"], "kontekst")
        self.assertNotIn("rdzen.kontekst", self.graf)
        self.assertEqual(sorted(self.graf), ["config_raport", "kontekst", "rdzen", "rdzen.czas", "stan", "ustawienia", "ustawienia.model"])

    def test_importy_wzgledne_przechodza_przez_alias_do_modulu_docelowego(self) -> None:
        self.assertEqual(self.graf["stan"], {"kontekst", "config_raport"})
        self.assertEqual(self.graf["ustawienia.model"], {"kontekst"})
        self.assertEqual(self.graf["ustawienia"], {"ustawienia.model"})

    def test_blok_type_checking_jest_pomijany_a_galaz_else_liczy_sie(self) -> None:
        self.assertEqual(self.graf["kontekst"], {"rdzen.czas", "stan"})
        self.assertNotIn("ustawienia", self.graf["kontekst"])

    def test_naruszenia_i_cykle_liczone_na_probnym_pakiecie(self) -> None:
        wynik = self.g.naruszenia(self.graf, self.ident, self.moduly)
        # `stan` (zbieracze, warstwa 3) -> `config_raport` (domena, warstwa 4) oraz rdzeń importujący zbieracze przez gałąź `else`.
        self.assertIn(("stan", "config_raport"), wynik)
        self.assertIn(("kontekst", "stan"), wynik)
        self.assertEqual(self.g.cykle(self.graf), [("config_raport", "kontekst", "stan")])

    def test_obcy_import_i_import_ponad_pakiet_nie_daja_krawedzi(self) -> None:
        zapisz_drzewo(self.korzen, {"config_raport.py": "import os\nfrom ... import cos\nfrom . import stan\n"})
        graf, _, _ = self.g.zbuduj_graf(self.korzen)
        self.assertEqual(graf["config_raport"], {"stan"})


class TestZamrozonychNaruszen(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.g = wczytaj_narzedzie()
        cls.graf, cls.ident, cls.moduly = cls.g.zbuduj_graf()

    def test_naruszenia_warstw_nie_przybywaja(self) -> None:
        g, graf, ident, moduly = self.g, self.graf, self.ident, self.moduly
        obecne = {f"{z} -> {c}" for z, c in g.naruszenia(graf, ident, moduly)}
        nowe = sorted(obecne - NARUSZENIA_ZAMROZONE)
        self.assertEqual(nowe, [], "Nowe naruszenia warstw (import w górę albo między domenami nie przez `__init__`): popraw kierunek importu "
                                  "albo wstrzyknij zależność do `Kontekst`/konstruktora:\n" + "\n".join(nowe))

    def test_kazdy_modul_ma_znana_warstwe(self) -> None:
        """Nowy moduł w korzeniu pakietu, którego nie ma w tabeli docelowych ścieżek (rozdz. C.2), nie ma jak być oceniony."""
        g, graf, ident = self.g, self.graf, self.ident
        po_id = {i: n for n, i in ident.items()}
        nieznane = sorted(i for i in graf if g.polozenie(po_id[i], i).warstwa is None)
        self.assertEqual(nieznane, [])

    def test_zamrozona_lista_jest_posortowana_bez_powtorzen_i_w_postaci_zrodlo_cel(self) -> None:
        wiersze = sorted(NARUSZENIA_ZAMROZONE)
        for wiersz in wiersze:
            with self.subTest(wiersz=wiersz):
                self.assertEqual(len(wiersz.split(" -> ")), 2)


if __name__ == "__main__":
    unittest.main()
