# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Hierarchia domen w statystykach odwiedzin: grupa każdego hosta i jego domena nadrzędna.

Grupy: witryny (jedyne w liczbach zbiorczych), aliasy (doliczane do hosta, na który prowadzą), usługi, testowe, techniczne
i zaparkowane. Grupę rozstrzygają kolejno etap dziennika i wzorce testowe, lista aliasów, zaparkowane, techniczne, witryny; reszta to usługi.
"""

import fnmatch

from .settings import Odwiedziny

GRUPA_WITRYNY = "witryny"
GRUPA_ALIASY = "aliasy"
GRUPA_USLUGI = "uslugi"
GRUPA_TESTOWE = "testowe"
GRUPA_TECHNICZNE = "techniczne"
GRUPA_ZAPARKOWANE = "zaparkowane"
GRUPY = (GRUPA_WITRYNY, GRUPA_ALIASY, GRUPA_USLUGI, GRUPA_TESTOWE, GRUPA_TECHNICZNE, GRUPA_ZAPARKOWANE)
# Drugi człon, po którym domena rejestrowa ma trzy człony (`danacogroup.com.pl`).
DRUGIE_CZLONY_DOMEN_PL = ("com", "org", "net", "edu", "gov", "info", "biz")


def _pasuje(host: str, wzorce: tuple[str, ...]) -> bool:
    return any(fnmatch.fnmatchcase(host, wzor) for wzor in wzorce)


def grupa_witryny(host: str, etap: str | None, ustawienia: Odwiedziny) -> str:
    """Grupa hosta według kolejności opisanej w nagłówku modułu."""
    if _pasuje(host, ustawienia.testowe) or (etap or "") in ustawienia.etapy_testowe:
        return GRUPA_TESTOWE
    if host in ustawienia.aliasy:
        return GRUPA_ALIASY
    if _pasuje(host, ustawienia.zaparkowane):
        return GRUPA_ZAPARKOWANE
    if _pasuje(host, ustawienia.techniczne):
        return GRUPA_TECHNICZNE
    if _pasuje(host, ustawienia.witryny):
        return GRUPA_WITRYNY
    return GRUPA_USLUGI


def domena_rejestrowa(host: str) -> str:
    """Dwa ostatnie człony nazwy, a dla `*.com.pl` i podobnych trzy."""
    czlony = host.lower().rstrip(".").split(".")
    if len(czlony) >= 3 and czlony[-1] == "pl" and czlony[-2] in DRUGIE_CZLONY_DOMEN_PL:
        return ".".join(czlony[-3:])
    return ".".join(czlony[-2:])


def witryna_domeny(domena: str, ustawienia: Odwiedziny) -> str | None:
    """Strona główna domeny z listy witryn (sama domena albo `www.`), a bez niej jedyna witryna tej domeny."""
    jawne = [w for w in ustawienia.witryny if not any(znak in w for znak in "*?[")]
    for kandydat in (domena, "www." + domena):
        if kandydat in jawne:
            return kandydat
    z_domeny = [w for w in jawne if domena_rejestrowa(w) == domena]
    return z_domeny[0] if len(z_domeny) == 1 else None


def _rodzic(host: str, ustawienia: Odwiedziny) -> str:
    czlony = host.split(".")
    for i in range(len(czlony)):
        sufiks = ".".join(czlony[i:])
        if sufiks in ustawienia.uslugi:
            return ustawienia.uslugi[sufiks]
        if i and sufiks in ustawienia.witryny:
            return sufiks
    domena = domena_rejestrowa(host)
    return witryna_domeny(domena, ustawienia) or domena


def nadrzedna_witryny(host: str, grupa: str, ustawienia: Odwiedziny) -> str | None:
    """Host, na który prowadzi alias, a dla usług, hostów testowych i technicznych domena nadrzędna.

    Szukamy od najdłuższego sufiksu nazwy: wpis w `odwiedziny.uslugi` (nazwa nie zdradza domeny produktu, np. `nexus.mail.pl` to poczta
    Nexusa) albo witryna z listy; w ostateczności strona główna domeny rejestrowej albo sama domena (np. danaco-core.pl). Rodzic będący
    aliasem jest zastępowany jego celem, a host nie bywa własnym rodzicem (wtedy brak domeny nadrzędnej).
    """
    if grupa == GRUPA_WITRYNY:
        return None
    if grupa == GRUPA_ALIASY:
        return ustawienia.aliasy.get(host)
    rodzic = _rodzic(host, ustawienia)
    rodzic = ustawienia.aliasy.get(rodzic, rodzic)
    return None if rodzic == host else rodzic
