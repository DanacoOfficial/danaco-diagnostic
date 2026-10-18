"""Sekcja `strony`: sprawdzanie stron i usług firmy — grupy, nadpisania celów, cele dodatkowe, porty poczty."""

import ipaddress
from typing import Any
from urllib.parse import urlsplit

from .domyslne import CEL_DODATKOWY_POLA, GRUPY_STRON, GRUPY_STRON_DOMYSLNE, NADPISANIE_CELU_POLA, POLA_STRON, PORTY_POCZTY_DOMYSLNE, POZIOMY_NAJWYZSZE_STRON
from .model import CelDodatkowy, NadpisanieCelu, Strony
from .wartosci import _blad, _calkowita, _liczba, _lista_tekstow, _przelacznik, _sciezka, _tekst, _tekst_lub_nic


def _kody_http(pole: str, wartosc: Any) -> tuple[int, ...]:
    if not isinstance(wartosc, list) or not wartosc or not all(isinstance(k, int) and not isinstance(k, bool) and 100 <= k <= 599 for k in wartosc):
        raise _blad(pole, "musi być niepustą listą kodów odpowiedzi HTTP (100–599)")
    return tuple(wartosc)


def _nadpisanie_celu(wpis: Any) -> NadpisanieCelu:
    if not isinstance(wpis, dict) or set(wpis) - NADPISANIE_CELU_POLA or not isinstance(wpis.get("host"), str) or not wpis["host"].strip():
        raise _blad("strony.nadpisania", f"ma niepoprawny wpis (dozwolone: {', '.join(sorted(NADPISANIE_CELU_POLA))}; host jest wymagany)")
    grupa = wpis.get("grupa")
    if grupa is not None and grupa not in GRUPY_STRON:
        raise _blad("strony.nadpisania.grupa", f"musi być jedną z: {', '.join(GRUPY_STRON)}")
    poziom = wpis.get("poziom_maks")
    if poziom is not None and poziom not in POZIOMY_NAJWYZSZE_STRON:
        raise _blad("strony.nadpisania.poziom_maks", f"musi być jednym z: {', '.join(POZIOMY_NAJWYZSZE_STRON)}")
    for pole in ("przekierowanie", "tresc", "nazwa"):
        if wpis.get(pole) is not None and not isinstance(wpis[pole], str):
            raise _blad(f"strony.nadpisania.{pole}", "musi być tekstem")
    return NadpisanieCelu(
        host=wpis["host"].strip().lower(), kody=_kody_http("strony.nadpisania.kody", wpis["kody"]) if "kody" in wpis else None,
        przekierowanie=wpis.get("przekierowanie"), tresc=wpis.get("tresc"), grupa=grupa, poziom_maks=poziom, nazwa=wpis.get("nazwa"),
    )


def _cel_dodatkowy(wpis: Any) -> CelDodatkowy:
    if not isinstance(wpis, dict) or set(wpis) - CEL_DODATKOWY_POLA or wpis.get("typ") not in ("https", "tcp", "poczta"):
        raise _blad("strony.dodatkowe", f"ma niepoprawny wpis (dozwolone: {', '.join(sorted(CEL_DODATKOWY_POLA))}; typ: https, tcp albo poczta)")
    grupa = wpis.get("grupa", "poczta" if wpis["typ"] != "https" else "witryny")
    if grupa not in GRUPY_STRON:
        raise _blad("strony.dodatkowe.grupa", f"musi być jedną z: {', '.join(GRUPY_STRON)}")
    adres, host, port = wpis.get("adres"), wpis.get("host"), wpis.get("port")
    if wpis["typ"] == "https":
        czesci = urlsplit(adres) if isinstance(adres, str) else None
        if czesci is None or czesci.scheme != "https" or not czesci.hostname:
            raise _blad("strony.dodatkowe.adres", "musi być adresem https://nazwa/ścieżka")
        host = czesci.hostname.lower()
    else:
        if not isinstance(host, str) or not host.strip():
            raise _blad("strony.dodatkowe.host", "jest wymagany dla celu tcp i poczta")
        if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
            raise _blad("strony.dodatkowe.port", "musi być numerem portu 1–65535")
        host = host.strip().lower()
    protokol = wpis.get("protokol")
    if protokol is not None and protokol not in set(PORTY_POCZTY_DOMYSLNE.values()):
        raise _blad("strony.dodatkowe.protokol", f"musi być jednym z: {', '.join(sorted(set(PORTY_POCZTY_DOMYSLNE.values())))}")
    nazwa = wpis.get("nazwa")
    if nazwa is not None and not isinstance(nazwa, str):
        raise _blad("strony.dodatkowe.nazwa", "musi być tekstem")
    return CelDodatkowy(
        typ=wpis["typ"], nazwa=nazwa or (host if wpis["typ"] == "https" else f"{host}, port {port}"), host=host, adres=adres, port=port, protokol=protokol,
        kody=_kody_http("strony.dodatkowe.kody", wpis["kody"]) if "kody" in wpis else (200,), przekierowanie=wpis.get("przekierowanie"),
        tresc=wpis.get("tresc"), grupa=grupa,
    )


def _grupy_stron(dane: Any) -> dict[str, tuple[str, ...]]:
    grupy = dict(GRUPY_STRON_DOMYSLNE)
    if dane is None:
        return grupy
    if not isinstance(dane, dict) or set(dane) - set(GRUPY_STRON_DOMYSLNE):
        raise _blad("strony.grupy", f"musi być obiektem z polami: {', '.join(GRUPY_STRON_DOMYSLNE)}")
    for nazwa, wzorce in dane.items():
        if not isinstance(wzorce, list) or not all(isinstance(w, str) and w.strip() for w in wzorce):
            raise _blad(f"strony.grupy.{nazwa}", "musi być listą wzorców nazw (np. test.*)")
        grupy[nazwa] = tuple(w.strip().lower() for w in wzorce)
    return grupy


def _porty_poczty(pole: str, wartosc: Any) -> tuple[int, ...]:
    if not isinstance(wartosc, list) or not all(isinstance(p, int) and not isinstance(p, bool) and p in PORTY_POCZTY_DOMYSLNE for p in wartosc):
        raise _blad(pole, f"musi być listą portów spośród: {', '.join(str(p) for p in PORTY_POCZTY_DOMYSLNE)}")
    return tuple(wartosc)


def _adresy_ip(dane: dict[str, Any], pole: str, domyslna: tuple[str, ...]) -> tuple[str, ...]:
    adresy = _lista_tekstow(dane, pole, domyslna)
    for adres in adresy:
        try:
            ipaddress.ip_address(adres)
        except ValueError as blad:
            raise _blad(f"strony.{pole}", f"zawiera niepoprawny adres IP „{adres}”") from blad
    return adresy


def _sieci(dane: dict[str, Any], pole: str, domyslna: tuple[str, ...]) -> tuple[str, ...]:
    sieci = _lista_tekstow(dane, pole, domyslna)
    for siec in sieci:
        try:
            ipaddress.ip_network(siec)
        except ValueError as blad:
            raise _blad(f"strony.{pole}", f"zawiera niepoprawną sieć „{siec}”") from blad
    return sieci


def _strony(dane: Any) -> Strony:
    if dane is None:
        return Strony()
    if not isinstance(dane, dict) or set(dane) - POLA_STRON:
        raise _blad("strony", f"musi być obiektem z polami spośród: {', '.join(sorted(POLA_STRON))}")
    domyslne = Strony()
    nadpisania = dane.get("nadpisania", [])
    dodatkowe = dane.get("dodatkowe", [])
    dodatkowe_porty = dane.get("poczta_porty_dodatkowe", {})
    if not isinstance(nadpisania, list) or not isinstance(dodatkowe, list):
        raise _blad("strony", "pola nadpisania i dodatkowe muszą być listami")
    if not isinstance(dodatkowe_porty, dict):
        raise _blad("strony.poczta_porty_dodatkowe", "musi być obiektem wzorzec nazwy → lista portów")
    return Strony(
        wlaczone=_przelacznik(dane, "wlaczone", False, "strony.wlaczone"),
        co_ile_s=_calkowita(dane, "co_ile_s", domyslne.co_ile_s, 30, 3600),
        limit_czasu_s=float(_liczba(dane, "limit_czasu_s", domyslne.limit_czasu_s, 1, 60)),
        rownolegle=_calkowita(dane, "rownolegle", domyslne.rownolegle, 1, 16),
        ponowienia=_calkowita(dane, "ponowienia", domyslne.ponowienia, 0, 5),
        odstep_ponowien_s=float(_liczba(dane, "odstep_ponowien_s", domyslne.odstep_ponowien_s, 0, 60)),
        potwierdzenia=_calkowita(dane, "potwierdzenia", domyslne.potwierdzenia, 1, 10),
        potwierdzenia_uwagi=_calkowita(dane, "potwierdzenia_uwagi", domyslne.potwierdzenia_uwagi, 1, 20),
        certyfikat_dni_ostrzezenie=_calkowita(dane, "certyfikat_dni_ostrzezenie", domyslne.certyfikat_dni_ostrzezenie, 1, 90),
        wolna_odpowiedz_ms=_calkowita(dane, "wolna_odpowiedz_ms", domyslne.wolna_odpowiedz_ms, 500, 120000),
        prog_skupienia=_calkowita(dane, "prog_skupienia", domyslne.prog_skupienia, 2, 1000),
        agent=_tekst(dane, "agent", domyslne.agent),
        resolwery=_adresy_ip(dane, "resolwery", domyslne.resolwery),
        pliki_caddy=tuple(_sciezka({"p": p}, "p") for p in _lista_tekstow(dane, "pliki_caddy", tuple(str(p) for p in domyslne.pliki_caddy))),
        odswiezanie_celow_s=_calkowita(dane, "odswiezanie_celow_s", domyslne.odswiezanie_celow_s, 30, 86400),
        grupy=_grupy_stron(dane.get("grupy")),
        wylaczone=tuple(w.lower() for w in _lista_tekstow(dane, "wylaczone", ())),
        nadpisania=tuple(_nadpisanie_celu(w) for w in nadpisania),
        dodatkowe=tuple(_cel_dodatkowy(w) for w in dodatkowe),
        poczta_porty_oczekiwane=_porty_poczty("strony.poczta_porty_oczekiwane", dane.get("poczta_porty_oczekiwane", list(domyslne.poczta_porty_oczekiwane))),
        poczta_porty_dodatkowe={str(w).lower(): _porty_poczty("strony.poczta_porty_dodatkowe", p) for w, p in dodatkowe_porty.items()},
        dopuszczone_sieci_dns=_sieci(dane, "dopuszczone_sieci_dns", domyslne.dopuszczone_sieci_dns),
        adresy_wlasne=_adresy_ip(dane, "adresy_wlasne", ()),
        nazwa_ehlo=_tekst_lub_nic(dane, "nazwa_ehlo", None),
        odstep_poczty_s=float(_liczba(dane, "odstep_poczty_s", domyslne.odstep_poczty_s, 0, 5)),
    )
