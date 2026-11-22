# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Adresy krytyczne dla serwera: właściciel, serwery Danaco, sieć prywatna serwerów i pętla zwrotna. Blokada takiego adresu nie jest zabroniona
(decyzja właściciela z 11.10.2026), ale okno potwierdzenia mówi wprost, kogo odetnie.

Blokada obejmuje wskazany adres albo sieć, więc ostrzeżenie dotyczy każdej blokady, której zakres zachodzi na choć jeden adres krytyczny.
Krytyczne jest: źródło bieżącego żądania, adresy logowania właściciela z ostatniej doby, adresy serwerów z ustawień (sąsiedzi, strona,
nasłuch, węzły tunelu), adresy interfejsów tego serwera oraz sieci łączy sieci prywatnej (vRack i tunel danaco-vrack). Serwery zapisane
nazwą (domena strony, alias SSH sąsiada) są rozwiązywane na adresy IPv4 i IPv6; gdy nazwy nie da się rozwiązać w krótkim czasie, adresów
serwerów nie da się ustalić i okno potwierdzenia ostrzega, że blokada może odciąć drugi serwer.
"""

import ipaddress
import json
import socket
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as CzasUplynal
from typing import Any
from urllib.parse import urlsplit

from . import official_addresses as adresy_wlasciciela
from .context import BladZrodla, Kontekst
from .settings import Ustawienia

LIMIT_POLECENIA_S = 10.0
LIMIT_ROZWIAZANIA_S = 3.0
MAKS_ROWNOLEGLYCH_ROZWIAZAN = 8
OKNO_LOGOWAN_WLASCICIELA_S = 24 * 3600
Siec = ipaddress.IPv4Network | ipaddress.IPv6Network
AdresKrytyczny = tuple[Siec, str]

POWOD_PETLA = "To adres tego serwera (pętla zwrotna): po zablokowaniu przestaną działać usługi działające na serwerze."
POWOD_ZRODLO = "To adres, z którego właśnie łączysz się z tą stroną: po zablokowaniu stracisz do niej dostęp."
POWOD_LOGOWANIE = "Z tego adresu zalogowałeś się na stronie w ciągu ostatniej doby: po zablokowaniu możesz stracić dostęp do serwera."
POWOD_SERWER = "To adres serwera Danaco: po zablokowaniu serwery stracą ze sobą łączność."
POWOD_NIEZNANE_SERWERY = "Nie udało się ustalić adresów serwerów Danaco (nazwa: {nazwa}), więc nie wiadomo, czy blokada nie odetnie któregoś z nich."
POWOD_SIEC_PRYWATNA = "To sieć prywatna serwerów (vRack i tunel danaco-vrack): po zablokowaniu serwery stracą ze sobą łączność."


def siec(tekst: str) -> Siec | None:
    """Adres IP albo sieć z tekstu; adres w zapisie IPv4 osadzonym w IPv6 (::ffff:a.b.c.d) jest sprowadzany do IPv4."""
    try:
        wynik = ipaddress.ip_network(tekst.strip(), strict=False)
    except ValueError:
        return None
    if isinstance(wynik, ipaddress.IPv6Network) and wynik.prefixlen == 128 and wynik.network_address.ipv4_mapped is not None:
        return ipaddress.ip_network(wynik.network_address.ipv4_mapped)
    return wynik


def _hosty(adresy: tuple[str, ...]) -> Iterator[str]:
    for adres in adresy:
        host = urlsplit(adres).hostname
        if host:
            yield host


def _rozwiaz(nazwa: str) -> list[str]:
    """Adresy IPv4 i IPv6 nazwy według resolvera systemu; błąd rozwiązywania to wyjątek `OSError`."""
    return sorted({str(wpis[4][0]) for wpis in socket.getaddrinfo(nazwa, None, type=socket.SOCK_STREAM)})


def rozwiaz_nazwy(nazwy: list[str]) -> tuple[dict[str, list[str]], list[str]]:
    """Adresy każdej nazwy (rozwiązywane równolegle, każda najwyżej `LIMIT_ROZWIAZANIA_S`) i lista nazw, których nie udało się rozwiązać."""
    if not nazwy:
        return {}, []
    wyniki: dict[str, list[str]] = {}
    nieudane: list[str] = []
    pula = ThreadPoolExecutor(max_workers=min(len(nazwy), MAKS_ROWNOLEGLYCH_ROZWIAZAN))
    try:
        zadania = {nazwa: pula.submit(_rozwiaz, nazwa) for nazwa in nazwy}
        for nazwa, zadanie in zadania.items():
            try:
                adresy = zadanie.result(timeout=LIMIT_ROZWIAZANIA_S)
            except (OSError, CzasUplynal):
                adresy = []
            if adresy:
                wyniki[nazwa] = adresy
            else:
                nieudane.append(nazwa)
    finally:
        # Zawieszone zapytanie DNS kończy się we własnym wątku; strona nie czeka na nie dłużej niż limit.
        pula.shutdown(wait=False, cancel_futures=True)
    return wyniki, nieudane


def _alias_ssh_na_host(k: Kontekst, alias: str, konto: str) -> str | None:
    """Host z `ssh -G <alias>`; None, gdy polecenie zawiodło.

    Alias jest zapisany w konfiguracji SSH konta, którym serwery się łączą (usługa działa jako root, którego konfiguracja aliasów nie zna
    i zwraca sam alias), więc najpierw czyta się ją z tożsamością tego konta, tak jak `sasiedzi.ssh_jako`."""
    for polecenie in (["setpriv", "--reuid", konto, "--regid", konto, "--init-groups", "ssh", "-G", alias], ["ssh", "-G", alias]):
        try:
            kod, tekst = k.uruchom(polecenie, LIMIT_POLECENIA_S)
        except BladZrodla:
            continue
        if kod == 0:
            return next((w.split(None, 1)[1].strip() for w in tekst.splitlines() if w.startswith("hostname ") and len(w.split(None, 1)) == 2), None)
    return None


def _interfejsy(k: Kontekst) -> list[dict[str, Any]]:
    """Interfejsy z adresami według `ip -j addr`; przy niedostępnym poleceniu pusta lista (zostają pozostałe źródła ochrony)."""
    try:
        kod, tekst = k.uruchom(["ip", "-j", "addr"], LIMIT_POLECENIA_S)
        dane = json.loads(tekst) if kod == 0 else []
    except (BladZrodla, ValueError):
        return []
    return [i for i in dane if isinstance(i, dict)] if isinstance(dane, list) else []


def _adresy_interfejsu(interfejs: dict[str, Any]) -> Iterator[tuple[str, int]]:
    for wpis in interfejs.get("addr_info") or []:
        if isinstance(wpis, dict) and isinstance(wpis.get("local"), str) and isinstance(wpis.get("prefixlen"), int):
            yield wpis["local"], wpis["prefixlen"]


def _logowania_wlasciciela(k: Kontekst) -> list[str]:
    granica = k.teraz_unix() - OKNO_LOGOWAN_WLASCICIELA_S
    return [adres for adres, czasy in adresy_wlasciciela.wczytaj(k.ustawienia.katalog_odwiedzin).items() if czasy and czasy[-1] >= granica]


def adresy_krytyczne(k: Kontekst, ustawienia: Ustawienia) -> tuple[list[AdresKrytyczny], list[str]]:
    """Wszystkie krytyczne sieci ze skutkiem blokady (od najważniejszej) i nazwy serwerów, których adresów nie udało się ustalić."""
    wynik: list[AdresKrytyczny] = [(ipaddress.ip_network("127.0.0.0/8"), POWOD_PETLA), (ipaddress.ip_network("::1/128"), POWOD_PETLA)]

    def dodaj(tekst: str | None, powod: str) -> None:
        zakres = siec(tekst) if tekst else None
        if zakres is not None:
            wynik.append((zakres, powod))

    dodaj(k.zrodlo_zadania, POWOD_ZRODLO)
    for adres in _logowania_wlasciciela(k):
        dodaj(adres, POWOD_LOGOWANIE)
    hosty = [*_hosty(ustawienia.adresy_strony), *ustawienia.nasluch, *ustawienia.siec.nazwy_peerow]
    nieustalone: list[str] = []
    for sasiad in ustawienia.sasiedzi:
        hosty += list(_hosty(sasiad.adresy))
        if sasiad.ssh:
            host_ssh = _alias_ssh_na_host(k, sasiad.ssh, sasiad.ssh_konto)
            if host_ssh is None:
                nieustalone.append(sasiad.ssh)
            else:
                hosty.append(host_ssh)
    nazwy = sorted({h for h in hosty if siec(h) is None})
    for host in hosty:
        dodaj(host, POWOD_SERWER)
    rozwiazane, nierozwiazane = rozwiaz_nazwy(nazwy)
    nieustalone += nierozwiazane
    for adresy in rozwiazane.values():
        for adres in adresy:
            dodaj(adres, POWOD_SERWER)
    lacza_prywatne = {n for n in (ustawienia.siec.vrack, ustawienia.siec.wireguard) if n}
    for interfejs in _interfejsy(k):
        for lokalny, prefiks in _adresy_interfejsu(interfejs):
            if interfejs.get("ifname") in lacza_prywatne:
                dodaj(f"{lokalny}/{prefiks}", POWOD_SIEC_PRYWATNA)
            else:
                dodaj(lokalny, POWOD_SERWER)
    return wynik, nieustalone


def skutek_blokady(k: Kontekst, ustawienia: Ustawienia, cel: Siec) -> str | None:
    """Zdanie o skutku blokady `cel` dla kogoś, kogo ona odetnie; None, gdy żaden krytyczny adres nie zachodzi na `cel`.

    Krytyczny adres ma pierwszeństwo przed nieustalonymi nazwami: konkretny skutek jest dokładniejszy niż ogólne ostrzeżenie."""
    krytyczne_sieci, nieustalone = adresy_krytyczne(k, ustawienia)
    for krytyczna, powod in krytyczne_sieci:
        if krytyczna.version == cel.version and krytyczna.overlaps(cel):
            return powod
    if nieustalone:
        return POWOD_NIEZNANE_SERWERY.format(nazwa=", ".join(nieustalone))
    return None
