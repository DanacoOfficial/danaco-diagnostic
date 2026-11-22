# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Potwierdzanie robotów wyszukiwarek odwrotnym DNS: adres → nazwa hosta → ten sam adres, a nazwa w domenie robota.

Nagłówek User-Agent może wpisać każdy, więc „Googlebot” z cudzego adresu to podszywka. Wyniki (także ujemne) zapamiętuje
tabela `dns_roboty`, żeby nie pytać DNS o ten sam adres przy każdej wizycie.
"""

import ipaddress
import socket
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor, wait

LIMIT_ZAPYTANIA_S = 4.0
WATKI = 8
# Kody błędu resolvera (h_errno) oznaczające trwały brak wpisu PTR: nie ma hosta (1) albo nie ma danych (4); inne to chwilowy kłopot z DNS.
KODY_BRAKU_WPISU = (1, 4)

Rozwiazanie = tuple[str, bool]
Rozwiazywacz = Callable[[str], Rozwiazanie | None]


def rozwiaz_dns(ip: str) -> Rozwiazanie | None:
    """(nazwa hosta z PTR, czy nazwa wskazuje z powrotem na ten adres); („”, False) przy trwałym braku PTR; None przy chwilowym błędzie."""
    try:
        nazwa = socket.gethostbyaddr(ip)[0]
    except socket.herror as blad:
        return ("", False) if blad.args and blad.args[0] in KODY_BRAKU_WPISU else None
    except OSError:
        return None
    try:
        adresy = {ipaddress.ip_address(wpis[4][0]) for wpis in socket.getaddrinfo(nazwa, None)}
    except socket.gaierror:
        return nazwa, False
    except (OSError, ValueError):
        return None
    return nazwa, ipaddress.ip_address(ip) in adresy


def nazwa_w_domenie(nazwa_hosta: str, domeny: Iterable[str]) -> bool:
    nazwa = nazwa_hosta.lower().rstrip(".")
    return any(nazwa == domena or nazwa.endswith("." + domena) for domena in domeny)


def rozwiaz_wiele(adresy: Iterable[str], rozwiaz: Rozwiazywacz = rozwiaz_dns, limit_s: float = LIMIT_ZAPYTANIA_S) -> dict[str, Rozwiazanie | None]:
    """Sprawdza adresy równolegle; adres, który nie odpowiedział w limicie, dostaje None (zostanie sprawdzony później)."""
    adresy = list(adresy)
    wynik: dict[str, Rozwiazanie | None] = dict.fromkeys(adresy)
    if not adresy:
        return wynik
    pula = ThreadPoolExecutor(max_workers=WATKI, thread_name_prefix="odwiedziny-dns")
    try:
        zadania = {pula.submit(rozwiaz, ip): ip for ip in adresy}
        gotowe, _ = wait(zadania, timeout=limit_s * max(1, len(adresy) / WATKI))
        for zadanie in gotowe:
            if zadanie.exception() is None:
                wynik[zadania[zadanie]] = zadanie.result()
    finally:
        pula.shutdown(wait=False, cancel_futures=True)
    return wynik
