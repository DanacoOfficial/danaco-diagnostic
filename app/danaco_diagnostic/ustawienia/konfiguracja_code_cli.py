"""Sekcja `danaco_config` (zakładka Danaco Config): repozytorium i magazyn Code CLI, przechwytywanie uruchomień, alarmy, publikacja do GitHuba."""

from pathlib import Path
from typing import Any

from .domyslne import DANACO_CONFIG_POLA, POZIOMY_ALARMOW_CONFIG, PUBLIKACJA_POLA, WZOR_NAZWY_GIT
from .model import DanacoConfig, Publikacja
from .wartosci import _blad, _calkowita, _lista_tekstow, _przelacznik, _sciezka, _sciezka_lub_nic, _tekst


def _publikacja(dane: Any) -> Publikacja:
    if dane is None:
        return Publikacja()
    if not isinstance(dane, dict) or set(dane) - PUBLIKACJA_POLA:
        raise _blad("danaco_config.publikacja", "musi być obiektem ze znanymi polami")
    domyslna = Publikacja()
    for pole in ("zdalne", "galaz"):
        if not WZOR_NAZWY_GIT.match(_tekst(dane, pole, getattr(domyslna, pole))):
            raise _blad(f"danaco_config.publikacja.{pole}", "musi być nazwą zdalnego repozytorium albo gałęzi git")
    return Publikacja(
        wlaczona=_przelacznik(dane, "wlaczona", False, "danaco_config.publikacja.wlaczona"),
        zdalne=_tekst(dane, "zdalne", domyslna.zdalne), galaz=_tekst(dane, "galaz", domyslna.galaz),
        gh_config_dir=_sciezka_lub_nic(dane, "gh_config_dir", None), klucz_ssh=_sciezka_lub_nic(dane, "klucz_ssh", None),
    )


def _danaco_config(dane: Any) -> DanacoConfig:
    if dane is None:
        return DanacoConfig()
    if not isinstance(dane, dict) or set(dane) - DANACO_CONFIG_POLA:
        nieznane = ", ".join(sorted(set(dane) - DANACO_CONFIG_POLA)) if isinstance(dane, dict) else ""
        raise _blad("danaco_config", "musi być obiektem ze znanymi polami" + (f" (nieznane: {nieznane})" if nieznane else ""))
    domyslne = DanacoConfig()
    poziom = _tekst(dane, "poziom_alarmow", domyslne.poziom_alarmow)
    if poziom not in POZIOMY_ALARMOW_CONFIG:
        raise _blad("danaco_config.poziom_alarmow", f"musi być jedną z wartości: {', '.join(POZIOMY_ALARMOW_CONFIG)}")
    katalogi = _lista_tekstow(dane, "katalogi_kodu", tuple(str(k) for k in domyslne.katalogi_kodu), "danaco_config.katalogi_kodu")
    if not all(k.startswith("/") for k in katalogi):
        raise _blad("danaco_config.katalogi_kodu", "musi być listą ścieżek bezwzględnych")
    return DanacoConfig(
        korzen=_sciezka(dane, "korzen", domyslne.korzen),
        magazyn=_sciezka(dane, "magazyn", domyslne.magazyn),
        program=_sciezka(dane, "program", domyslne.program),
        katalogi_kodu=tuple(Path(k) for k in katalogi),
        przechwytywanie=_przelacznik(dane, "przechwytywanie", True, "danaco_config.przechwytywanie"),
        co_ile_skanu_kodu_s=_calkowita(dane, "co_ile_skanu_kodu_s", domyslne.co_ile_skanu_kodu_s, 600, 7 * 86400),
        retencja_dni=_calkowita(dane, "retencja_dni", domyslne.retencja_dni, 1, 365),
        poziom_alarmow=poziom,
        znaczniki_prob=_lista_tekstow(dane, "znaczniki_prob", domyslne.znaczniki_prob, "danaco_config.znaczniki_prob"),
        publikacja=_publikacja(dane.get("publikacja")),
    )
