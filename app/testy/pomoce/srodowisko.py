"""Łatki środowiska wspólne dla całego pakietu testów.

`przygotuj()` działa raz przy imporcie pakietu `testy` (z `testy/__init__.py`): wpisy dziennika nie trafiają do dziennika systemowego pod identyfikatorem
działającej usługi (`danaco-diagnostic`), gdzie wyglądałyby jak jej prawdziwe błędy; testy sprawdzające wpisy podstawiają własnego odbiorcę.

Łatka „usługa działa jako root” (drogi SSH przez `setpriv`, walidacja Caddy) nie jest już globalna (A03-09, A10-06): kod testowanego modułu widzi prawdziwe
uprawnienia procesu. Test, który zakłada root, włącza ją sam: `self.enterContext(srodowisko.udawaj_root())` w `setUp` (w `setUpClass`:
`cls.enterClassContext(...)`), a test drogi bez roota podaje `udawaj_root(False)`.

`MODULY_Z_LATKA_ROOT` to moduły testów innych pakietów prac, które tej łatki jeszcze nie włączają (wiersze do wklejenia są w raporcie W18). Do czasu wykonania tych
zgłoszeń ich testy dostają łatkę na czas modułu: po wczytaniu modułu z listy `przygotuj()` dopisuje mu `setUpModule`. Lista ma tylko maleć: test w
`test_srodowisko_testow.py` pilnuje jej długości i usunięcia wpisu, gdy moduł sam woła `udawaj_root`. Jako root (konto usługi na serwerze testów) łatka niczego nie zmienia.
"""

import importlib.abc
import importlib.machinery
import sys
import unittest
from collections.abc import Callable
from types import ModuleType
from typing import Any
from unittest import mock

from danaco_diagnostic.dziennik import dziennik

CEL_LATKI_ROOT = "danaco_diagnostic.domeny.serwery.sasiedzi._dziala_jako_root"
# Stan z początku fali 2; zapadka — lista nie rośnie (wpis znika, gdy właściciel modułu doda `udawaj_root` do `setUp`).
MODULY_Z_LATKA_ROOT = frozenset({
    "testy.test_asystent_diagnoza",
    "testy.test_mowa_google",
    "testy.test_odczyty_zarzadzania",
    "testy.test_odwiedziny_api",
    "testy.test_sasiedzi",
    "testy.test_sprawdzenie",
    "testy.test_witryny_caddy",
})

_przygotowane = False


def aktywne_latki() -> list[Any]:
    """Łatki włączone przez `mock.patch(...).start()` i jeszcze niezatrzymane (`mock._patch._active_patches`)."""
    return list(mock._patch._active_patches)  # type: ignore[attr-defined]


def opis_latki(latka: Any) -> str:
    try:
        cel = latka.getter()
        return f"{getattr(cel, '__name__', cel)!s}.{latka.attribute}"
    except Exception:  # noqa: BLE001 — opis ma pomóc w komunikacie, a nie zawieść razem z nim
        return repr(latka)


def zatrzymaj_nowe_latki(przed: list[Any]) -> list[str]:
    """Zatrzymuje łatki włączone po zrobieniu migawki `przed` (`aktywne_latki()`); zwraca ich opisy, żeby test mógł zgłosić przeciek (A10-08)."""
    opisy = []
    for latka in aktywne_latki():
        if latka not in przed:
            opisy.append(opis_latki(latka))
            latka.stop()
    return opisy


def udawaj_root(jest_rootem: bool = True) -> Any:
    """Łatka `_dziala_jako_root` z podaną wartością; menedżer kontekstu do `self.enterContext(...)` albo `with`."""
    return mock.patch(CEL_LATKI_ROOT, return_value=jest_rootem)


def _wlacz_latke_root_na_czas_modulu() -> None:
    zalozenie = udawaj_root()
    zalozenie.start()
    unittest.addModuleCleanup(zalozenie.stop)


class _SzukaczModulowZLatkaRoot(importlib.abc.MetaPathFinder):
    """Po wczytaniu modułu z `MODULY_Z_LATKA_ROOT` dopisuje mu `setUpModule` włączające łatkę na czas jego testów (chyba że moduł ma własne)."""

    def find_spec(self, nazwa: str, sciezka: Any = None, cel: Any = None) -> importlib.machinery.ModuleSpec | None:
        if nazwa not in MODULY_Z_LATKA_ROOT:
            return None
        spec = importlib.machinery.PathFinder.find_spec(nazwa, sciezka)
        if spec is None or spec.loader is None:
            return None
        wykonaj: Callable[[ModuleType], None] = spec.loader.exec_module  # type: ignore[attr-defined]

        def wykonaj_i_dopisz_fixture(modul: ModuleType) -> None:
            wykonaj(modul)
            if not hasattr(modul, "setUpModule"):
                modul.setUpModule = _wlacz_latke_root_na_czas_modulu  # type: ignore[attr-defined]

        spec.loader.exec_module = wykonaj_i_dopisz_fixture  # type: ignore[method-assign]
        return spec


def przygotuj() -> None:
    """Wycisza dziennik systemowy i włącza dopisywanie łatki root modułom z `MODULY_Z_LATKA_ROOT`; kolejne wywołania nic nie robią."""
    global _przygotowane
    if _przygotowane:
        return
    _przygotowane = True
    dziennik.ustaw_odbiorce(lambda poziom, tekst: None)
    sys.meta_path.insert(0, _SzukaczModulowZLatkaRoot())
