"""Warstwy importów (projekt architektury, rozdz. B.1): moduł importuje tylko „w dół”, a inne domeny wyłącznie przez ich `__init__`.

Graf liczy narzędzie `narzedzia/architektura/graf_importow.py` (drzewo składniowe; aliasy rozwiązywane do modułów docelowych; węzły noszą
dawne nazwy modułów, więc zamrożona lista nie zmienia się, gdy kolejne pakiety prac przenoszą moduły). Naruszenia po scaleniu fali 1 są zamrożone
poniżej, pogrupowane według tego, kto je usuwa: lista ma tylko maleć (zapadka). Większość to import `BladAkcji` ze starego modułu uwierzytelniania
(klasa jest już w `rdzen/bledy.py`, W19) i wzajemne importy domen przez dawne ścieżki; znikają przy rozbiciu centrów (fala 2) i przepisaniu importów
(fala 3). Po usunięciu aliasów (etap 5) lista ma być pusta."""

import importlib.util
import tempfile
import unittest
import warnings
from pathlib import Path

REPOZYTORIUM = Path(__file__).resolve().parents[3]
NARZEDZIE = REPOZYTORIUM / "narzedzia" / "architektura" / "graf_importow.py"

# Naruszenia macierzy warstw po scaleniu fali 1: „źródło -> cel” (identyfikatory węzłów, czyli dawne nazwy modułów), pogrupowane według tego, kto je usuwa.
# Lista tylko maleje (zapadka): nowe naruszenie jest porażką testu, a zniknięcie nie wymaga zmiany pliku. Po usunięciu aliasów (etap 5) ma być pusta.
NARUSZENIA_WG_PRZYCZYN: dict[str, tuple[str, str]] = {
    "BLAD_AKCJI": (
        "do W21: import `BladAkcji` z modułu uwierzytelniania (domena `wlasciciel`, warstwa 4); klasa jest w `rdzen/bledy.py` (W19), a stary moduł ją "
        "reeksportuje, więc po przepisaniu importów na `rdzen.bledy` grupa znika",
        """
akcje_zadan -> uwierzytelnianie
aktualizacje -> uwierzytelnianie
asystent -> uwierzytelnianie
asystent_mowa -> uwierzytelnianie
asystent_ustawienia -> uwierzytelnianie
asystent_zalaczniki -> uwierzytelnianie
cloudflare_poczta -> uwierzytelnianie
config_accounts -> uwierzytelnianie
config_accounts_akcje -> uwierzytelnianie
config_accounts_oauth -> uwierzytelnianie
config_akcje -> uwierzytelnianie
config_git -> uwierzytelnianie
config_historia -> uwierzytelnianie
config_hooks -> uwierzytelnianie
config_hooks_akcje -> uwierzytelnianie
config_instrukcje -> uwierzytelnianie
config_limits -> uwierzytelnianie
config_mcp -> uwierzytelnianie
config_nakladka -> uwierzytelnianie
config_nowe_miejsce -> uwierzytelnianie
config_podagenci -> uwierzytelnianie
config_polityka -> uwierzytelnianie
config_proba -> uwierzytelnianie
config_usluga -> uwierzytelnianie
config_wersje -> uwierzytelnianie
config_zakres -> uwierzytelnianie
config_zapis -> uwierzytelnianie
config_zasoby -> uwierzytelnianie
config_zmiany -> uwierzytelnianie
config_zmienne_danaco -> uwierzytelnianie
danaco_code_cli_sessions -> uwierzytelnianie
danaco_too -> uwierzytelnianie
dodawanie_serwerow -> uwierzytelnianie
domeny.alarmy.wyciszenia_akcje -> uwierzytelnianie
domeny.konfiguracja_code_cli.miejsca.wartosci -> uwierzytelnianie
domeny.zarzadzanie.sesje_code_cli_przebieg -> uwierzytelnianie
dostepy -> uwierzytelnianie
dostepy_akcje -> uwierzytelnianie
dostepy_klucze -> uwierzytelnianie
dostepy_skutki -> uwierzytelnianie
dyski_szczegoly -> uwierzytelnianie
dziennik_systemowy -> uwierzytelnianie
fail2ban -> uwierzytelnianie
hook_engine -> uwierzytelnianie
konta_bezpieczenstwo -> uwierzytelnianie
konta_serwera -> uwierzytelnianie
kontenery_akcje -> uwierzytelnianie
kopie -> uwierzytelnianie
odwiedziny -> uwierzytelnianie
odwiedziny_zapytania -> uwierzytelnianie
orders_actions -> uwierzytelnianie
pliki_serwerow -> uwierzytelnianie
poczta -> uwierzytelnianie
poczta_serwerow -> uwierzytelnianie
podglady_uprawnien -> uwierzytelnianie
powiadomienia_alarmow -> uwierzytelnianie
procesy -> uwierzytelnianie
procesy_lista -> uwierzytelnianie
releases_actions -> uwierzytelnianie
sasiedzi -> uwierzytelnianie
search_console -> uwierzytelnianie
stalwart -> uwierzytelnianie
strony_na_zadanie -> uwierzytelnianie
synchronizacja -> uwierzytelnianie
terminal -> uwierzytelnianie
tokeny_github -> uwierzytelnianie
witryny_caddy -> uwierzytelnianie
wstrzymanie_pakietow -> uwierzytelnianie
wyniki_maszyn -> uwierzytelnianie
zadania_szczegoly -> uwierzytelnianie
zakonczenie_grup -> uwierzytelnianie
zapora -> uwierzytelnianie
zarzadzanie_poczta -> uwierzytelnianie
zarzadzanie_uslugami -> uwierzytelnianie
""",
    ),
    "PRYMITYWY_PLIKOW": (
        "do W21: prymitywy ścieżek i operacje na plikach importowane z eksploratora (domena `pliki`); prymitywy są w `wspolne/sciezki.py` i "
        "`wspolne/zasady_kosza.py`, a operacje zapisu i usuwania muszą trafić do `wspolne/`",
        """
config_git -> eksplorator
config_rejestr -> eksplorator
config_zapis -> eksplorator
config_zasoby -> eksplorator
danaco_code_cli_sessions -> eksplorator
dyski_szczegoly -> eksplorator
git_repozytorium -> eksplorator
klucze_ssh -> eksplorator
konta_bezpieczenstwo -> eksplorator
repozytorium_konfiguracji -> eksplorator
system -> eksplorator
wdrozenie_konfiguracji -> eksplorator
""",
    ),
    "SASIEDZI": (
        "do W17 i W21: dostęp do sąsiadów (domena `serwery`) bez publicznego `__init__`; adaptery przejdą na `WykonawcaZdalny`, a `StanSasiada` "
        "zmieni miejsce w fali 3",
        """
mowa_zdalna -> sasiedzi
odwiedziny -> sasiedzi
pliki_serwerow -> sasiedzi
stan -> sasiedzi
zadania_szczegoly -> sasiedzi
zarzadzanie_uslugami -> sasiedzi
""",
    ),
    "REEKSPORT_ZBIERACZY": (
        "do W12 i W13: zbieracz reeksportuje leniwie API akcji z domeny (`NAZWY_Z_DOMENY`, `__getattr__`), dopóki `akcje_zarzadzania`, `akcje` i "
        "`__main__` nie przejdą na moduły domen; zob. `cykle.json`",
        """
aktualizacje -> domeny.aktualizacje.zadanie
wyciszenia_alarmow -> domeny.alarmy.wyciszenia_akcje
""",
    ),
    "SEKCJA_KONFIGURACJI": (
        "do W12: zbieracz sięga do raportu Danaco Config zapasowo, dopóki usługa nie ustawi `Kontekst.sekcja_konfiguracji_code_cli`",
        """
zbieracze -> config_raport
""",
    ),
    "WSTRZYKNIECIA": (
        "do W12 i W13: zależności w górę, które zastępuje wstrzyknięcie albo rejestr (asystent → akcje, rodzaj `dostepy` w rejestrze zasobów, "
        "cykl usług)",
        """
asystent -> akcje
config_zasoby -> dostepy_akcje
uslugi -> zarzadzanie_uslugami
""",
    ),
    "MIEDZY_DOMENAMI": (
        "do W21: import jednej domeny z drugiej przez moduł zamiast przez publiczny `__init__` (rodzina Danaco Config, dostępy, odwiedziny i "
        "właściciel, kosz, alarmy) albo wstrzyknięcie zależności",
        """
adresy_wlasciciela -> odwiedziny_klasyfikacja
config_accounts -> config_zakres
config_accounts -> costs
config_accounts -> orders
config_akcje -> config_accounts
config_hooki_zainstalowane -> danaco_code_cli_sessions
config_hooks -> costs
config_hooks -> repozytorium_konfiguracji
config_limits -> config_zakres
config_polityka -> repozytorium_konfiguracji
config_usluga -> config_limits
config_usluga -> odczyty_zarzadzania
config_zasoby -> config_accounts
config_zasoby -> config_limits
danaco_code_cli_sessions -> kosz_wpisy
domeny.zarzadzanie.dostep_wzorzec -> dostep_tunel
dostep -> dostep_tunel
dostepy_akcje -> config_git
dostepy_akcje -> config_zakres
dostepy_akcje -> config_zapis
dostepy_akcje -> config_zasoby
dostepy_skutki -> config_git
dyski_szczegoly -> kosz_wpisy
konta_bezpieczenstwo -> kosz_wpisy
ochrona_adresow -> adresy_wlasciciela
odwiedziny -> adresy_wlasciciela
odwiedziny_klasyfikacja -> adresy_wlasciciela
odwiedziny_zbieranie -> adresy_wlasciciela
poczta_serwerow -> pliki_serwerow
powiadomienia_alarmow -> powiadomienia_push
terminal -> dostepy
terminal -> dostepy_akcje
""",
    ),
}
NARUSZENIA_ZAMROZONE = frozenset(w for _, tekst in NARUSZENIA_WG_PRZYCZYN.values() for w in tekst.strip().splitlines())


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

    def test_stan_migracji_liczy_importy_dawnym_adresem_i_importy_modulow_z_korzenia(self) -> None:
        """Przez alias `kontekst` importują `stan` i `ustawienia.model`; do modułów z korzenia (alias `kontekst`, `stan`, `config_raport`) idą te dwa importy,
        `stan` → `config_raport`, `config_raport` → `stan` i `rdzen.kontekst` → `stan`."""
        self.assertEqual(self.g.stan_migracji(self.moduly), {
            "aliasy": 1, "przez_alias": {"korzeń": 1, "ustawienia": 1}, "do_korzenia": {"korzeń": 3, "rdzen": 1, "ustawienia": 1}})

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
        znikle = sorted(NARUSZENIA_ZAMROZONE - obecne)
        if znikle:  # zniknięcie jest dozwolone; ostrzeżenie przypomina o usunięciu wpisów z `NARUSZENIA_WG_PRZYCZYN`
            warnings.warn("Naruszenia z NARUSZENIA_WG_PRZYCZYN, których już nie ma w grafie (usuń wpisy): " + "; ".join(znikle), stacklevel=1)

    def test_kazdy_modul_ma_znana_warstwe(self) -> None:
        """Nowy moduł w korzeniu pakietu, którego nie ma w tabeli docelowych ścieżek (rozdz. C.2), nie ma jak być oceniony."""
        g, graf, ident = self.g, self.graf, self.ident
        po_id = {i: n for n, i in ident.items()}
        nieznane = sorted(i for i in graf if g.polozenie(po_id[i], i).warstwa is None)
        self.assertEqual(nieznane, [])

    def test_zamrozona_lista_jest_posortowana_bez_powtorzen_i_w_postaci_zrodlo_cel(self) -> None:
        for nazwa, (_, tekst) in NARUSZENIA_WG_PRZYCZYN.items():
            wiersze = tekst.strip().splitlines()
            with self.subTest(grupa=nazwa):
                self.assertEqual(wiersze, sorted(set(wiersze)), "wiersze grupy mają być posortowane i bez powtórzeń")
                for wiersz in wiersze:
                    self.assertEqual(len(wiersz.split(" -> ")), 2, wiersz)
        wszystkie = [w for _, tekst in NARUSZENIA_WG_PRZYCZYN.values() for w in tekst.strip().splitlines()]
        self.assertEqual(len(wszystkie), len(set(wszystkie)), "to samo naruszenie w dwóch grupach")

    def test_kazda_grupa_ma_opis_ze_wskazaniem_pakietu_prac_ktory_ja_usunie(self) -> None:
        for nazwa, (opis, tekst) in NARUSZENIA_WG_PRZYCZYN.items():
            with self.subTest(grupa=nazwa):
                self.assertRegex(opis, r"^do W\d\d( i W\d\d)*: ")
                self.assertTrue(tekst.strip())


if __name__ == "__main__":
    unittest.main()
