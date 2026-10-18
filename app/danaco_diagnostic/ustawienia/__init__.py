"""Warstwa 1: ustawienia usługi — model (`model.py`), wartości domyślne i pola kontraktu (`domyslne.py`), odczyt wartości
(`wartosci.py`), walidacja sekcji (`podstawa.py`, `strony.py`, `odwiedziny.py`, `asystent.py`, `konfiguracja_code_cli.py`,
`poczta.py`), złożenie i wczytanie (`wczytanie.py`) oraz scalanie przy instalacji (`scalanie.py`).

Pakiet reeksportuje wszystko, co importowano z dawnego modułu `ustawienia.py` (klasy sekcji, stałe `*_DOMYSLNE` i `*_POLA`,
`z_slownika`, `wczytaj`, `BladUstawien`, ścieżki), więc dawne importy działają bez zmian.
"""

from ..rdzen.bledy import BladUstawien
from .asystent import _asystent, _mowa
from .domyslne import (
    ADRESY_WEWNETRZNE_DOMYSLNE, ALIASY_DOMYSLNE, ASYSTENT_POLA, AUTOR_GIT_EMAIL_DOMYSLNY, AUTOR_GIT_NAZWA_DOMYSLNA, CEL_DODATKOWY_POLA, CODE_CLI_DOMYSLNY,
    CO_ILE_DOMYSLNE, DANACO_CONFIG_POLA, EMAIL, ETAPY_NEXUSA_1_0, ETAPY_TESTOWE_DOMYSLNE, GRUPY_STRON, GRUPY_STRON_DOMYSLNE, KATALOG_PROGRAMOW,
    KATALOG_SEKRETOW, KATALOG_SEKRETOW_DAWNY, KATALOG_SEKRETOW_SERWERA, KATALOG_SERWERA, KLUCZ_GOOGLE_DOMYSLNY, KONFIGURACJA_GIT_POLA,
    KONFIGURACJE_CLAUDE_DOMYSLNE, KOSZ_DOMYSLNY, MIEJSCE_ASYSTENTA_DOMYSLNE, MOWA_POLA, NADPISANIE_CELU_POLA, NAZWA_INTERFEJSU, NAZWA_SERWERA,
    NAZWY_PEEROW_DOMYSLNE, NAZWY_PLIKU_USTAWIEN, ODWIEDZINY_POLA, POCZTA_POLA, POLA_NAJWYZSZEGO_POZIOMU, POLA_STRON, POLA_WYCOFANE, POLA_WYCOFANE_ASYSTENTA,
    PORTY_POCZTY_DOMYSLNE, PORTY_POCZTY_OCZEKIWANE_DOMYSLNE, POZIOMY_ALARMOW_CONFIG, POZIOMY_NAJWYZSZE_STRON, PROGI_DOMYSLNE, PUBLIKACJA_POLA,
    RESOLWERY_DOMYSLNE, SASIAD_POLA, SCIEZKA_USTAWIEN, SEARCH_CONSOLE_POLA, SESJE_DOMYSLNE, SIEC_POLA, TECHNICZNE_DOMYSLNE, TESTOWE_DOMYSLNE,
    TOKENY_ASYSTENTA_DOMYSLNE, USLUGI_DOMYSLNE, USLUGI_RESTART_DOMYSLNE, WITRYNY_DOMYSLNE, WYSILKI_ASYSTENTA, WZORCE_ZAPOMNIANYCH_DOMYSLNE,
    WZOR_MIEJSCA_CODE_CLI, WZOR_NAZWY_GIT, WZOR_UZYTKOWNIKA, ZAPARKOWANE_DOMYSLNE, ZAPOMNIANE_POLA, ZARZADZANIE_POCZTA_POLA, ZMIANY_ZRODLA_DOMYSLNE,
    domyslny_katalog_sekretow, domyslny_katalog_serwera, konfiguracje_claude_domyslne, sciezka_ustawien,
)
from .konfiguracja_code_cli import _danaco_config, _publikacja
from .model import (
    Asystent, CelDodatkowy, DanacoConfig, KonfiguracjaGit, Mowa, NadpisanieCelu, Odwiedziny, Poczta, Publikacja, Sasiad, SearchConsole, Siec, Strony,
    Ustawienia, Zapomniane, ZarzadzaniePoczta,
)
from .odwiedziny import _adresy_sieci, _aliasy, _odwiedziny, _search_console, _slownik_hostow, _zmiany_zrodla
from .poczta import _zarzadzanie_poczta, _zarzadzanie_poczta_pola
from .podstawa import _co_ile, _konfiguracja_git, _poczta, _progi, _sasiedzi, _siec, _zapomniane
from .strony import _cel_dodatkowy, _grupy_stron, _kody_http, _nadpisanie_celu, _porty_poczty, _strony
from .wartosci import (
    _adres_ip, _adres_url, _blad, _calkowita, _liczba, _lista_tekstow, _przelacznik, _sciezka, _sciezka_lub_nic, _sciezki, _tekst, _tekst_lub_nic, _wzorce,
    _wzorce_sciezek,
)
from .wczytanie import wczytaj, z_slownika

__all__ = [
    "ADRESY_WEWNETRZNE_DOMYSLNE", "ALIASY_DOMYSLNE", "ASYSTENT_POLA", "AUTOR_GIT_EMAIL_DOMYSLNY", "AUTOR_GIT_NAZWA_DOMYSLNA", "Asystent", "BladUstawien",
    "CEL_DODATKOWY_POLA", "CODE_CLI_DOMYSLNY", "CO_ILE_DOMYSLNE", "CelDodatkowy", "DANACO_CONFIG_POLA", "DanacoConfig", "EMAIL", "ETAPY_NEXUSA_1_0",
    "ETAPY_TESTOWE_DOMYSLNE", "GRUPY_STRON", "GRUPY_STRON_DOMYSLNE", "KATALOG_PROGRAMOW", "KATALOG_SEKRETOW", "KATALOG_SEKRETOW_DAWNY",
    "KATALOG_SEKRETOW_SERWERA", "KATALOG_SERWERA", "KLUCZ_GOOGLE_DOMYSLNY", "KONFIGURACJA_GIT_POLA", "KONFIGURACJE_CLAUDE_DOMYSLNE", "KOSZ_DOMYSLNY",
    "KonfiguracjaGit", "MIEJSCE_ASYSTENTA_DOMYSLNE", "MOWA_POLA", "Mowa", "NADPISANIE_CELU_POLA", "NAZWA_INTERFEJSU", "NAZWA_SERWERA",
    "NAZWY_PEEROW_DOMYSLNE", "NAZWY_PLIKU_USTAWIEN", "NadpisanieCelu", "ODWIEDZINY_POLA", "Odwiedziny", "POCZTA_POLA", "POLA_NAJWYZSZEGO_POZIOMU",
    "POLA_STRON", "POLA_WYCOFANE", "POLA_WYCOFANE_ASYSTENTA", "PORTY_POCZTY_DOMYSLNE", "PORTY_POCZTY_OCZEKIWANE_DOMYSLNE", "POZIOMY_ALARMOW_CONFIG",
    "POZIOMY_NAJWYZSZE_STRON", "PROGI_DOMYSLNE", "PUBLIKACJA_POLA", "Poczta", "Publikacja", "RESOLWERY_DOMYSLNE", "SASIAD_POLA", "SCIEZKA_USTAWIEN",
    "SEARCH_CONSOLE_POLA", "SESJE_DOMYSLNE", "SIEC_POLA", "Sasiad", "SearchConsole", "Siec", "Strony", "TECHNICZNE_DOMYSLNE", "TESTOWE_DOMYSLNE",
    "TOKENY_ASYSTENTA_DOMYSLNE", "USLUGI_DOMYSLNE", "USLUGI_RESTART_DOMYSLNE", "Ustawienia", "WITRYNY_DOMYSLNE", "WYSILKI_ASYSTENTA",
    "WZORCE_ZAPOMNIANYCH_DOMYSLNE", "WZOR_MIEJSCA_CODE_CLI", "WZOR_NAZWY_GIT", "WZOR_UZYTKOWNIKA", "ZAPARKOWANE_DOMYSLNE", "ZAPOMNIANE_POLA",
    "ZARZADZANIE_POCZTA_POLA", "ZMIANY_ZRODLA_DOMYSLNE", "Zapomniane", "ZarzadzaniePoczta", "_adres_ip", "_adres_url", "_adresy_sieci", "_aliasy",
    "_asystent", "_blad", "_calkowita", "_cel_dodatkowy", "_co_ile", "_danaco_config", "_grupy_stron", "_kody_http", "_konfiguracja_git", "_liczba",
    "_lista_tekstow", "_mowa", "_nadpisanie_celu", "_odwiedziny", "_poczta", "_porty_poczty", "_progi", "_przelacznik", "_publikacja", "_sasiedzi",
    "_sciezka", "_sciezka_lub_nic", "_sciezki", "_search_console", "_siec", "_slownik_hostow", "_strony", "_tekst", "_tekst_lub_nic", "_wzorce",
    "_wzorce_sciezek", "_zapomniane", "_zarzadzanie_poczta", "_zarzadzanie_poczta_pola", "_zmiany_zrodla", "domyslny_katalog_sekretow",
    "domyslny_katalog_serwera", "konfiguracje_claude_domyslne", "sciezka_ustawien", "wczytaj", "z_slownika",
]
