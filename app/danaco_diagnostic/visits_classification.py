# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Rodzaj ruchu wizyty: robot z nagłówka, ruch własny, sieć centrum danych, przeglądarka bez pobranych zasobów strony albo wizyta niepewna.

Jedna funkcja `ustal_robota` rozstrzyga wszystkie przypadki, a używa jej zarówno zbieracz przy każdej zmianie otwartej
wizyty, jak i przeklasyfikowanie zapisanych wizyt po zmianie reguł, ustawień albo po uzupełnieniu lokalizacji. Dzięki
temu ta sama wizyta dostaje ten sam rodzaj niezależnie od tego, którędy do niego doszła.
"""

import ipaddress
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from . import agents as agenci
from .official_addresses import czasy_logowan
from .traffic_sources import ZRODLO_BEZPOSREDNIO

Adres = ipaddress.IPv4Address | ipaddress.IPv6Address
Siec = ipaddress.IPv4Network | ipaddress.IPv6Network
Ruch = tuple[str, str]

NAZWA_SKANERA = "Skaner podatności"
# Zakresy prywatne, pętli zwrotnej, link-local i współdzielone (np. tunel Tailscale) nie są adresami odwiedzających. Zakresów
# dokumentacyjnych (192.0.2.0/24, 198.51.100.0/24, 203.0.113.0/24) tu nie ma: używa ich się w danych próbnych jako publicznych.
ZAKRESY_NIEPUBLICZNE = tuple(ipaddress.ip_network(z) for z in (
    "0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16", "172.16.0.0/12", "192.168.0.0/16",
    "::/128", "::1/128", "fc00::/7", "fe80::/10",
))
# Operatorzy komórkowi (i Orange, którego sieć jest też stacjonarna) przydzielają ten sam adres wielu osobom, więc adres
# zalogowania wyklucza tylko wizyty z okna wokół któregoś z logowań. Adres, z którego właściciel logował się w odstępie
# co najmniej trzech dni, jest łączem stacjonarnym (adres komórkowy tak długo się nie utrzymuje) i wyklucza całą swoją historię.
ASN_MOBILNE = frozenset({8374, 12912, 39603, 9141, 201019, 5617, 21395})
OKNO_ADRESU_MOBILNEGO_S = 86400
ROZPIETOSC_ADRESU_STALEGO_S = 3 * 86400
MAKS_ODSLON_AUTOMATU = 3
# Kraj i język odwiedzających, których uznajemy za swoich; wejście bezpośrednie z innego kraju i języka jest niepewne.
KRAJ_WITRYN = "PL"
JEZYK_WITRYN = "pl"
# Człowiek nie otwiera setek dokumentów w jednej wizycie ani kilkudziesięciu w ciągu kilku minut, nawet z adresu domowego.
MAKS_ODSLON_WIZYTY_LUDZKIEJ = 150
MIN_ODSLON_DO_OCENY_TEMPA = 40
MAKS_ODSLON_NA_MINUTE = 10
# Zmiana reguł rozstrzygania rodzaju wymaga podniesienia numeru, żeby zapisane wizyty zostały przeklasyfikowane.
WERSJA_REGUL = 4


def adres(tekst: str) -> Adres | None:
    """Adres IP z tekstu; adres IPv4 zapisany jako IPv6 (`::ffff:10.0.0.1`) jest sprowadzany do IPv4."""
    try:
        wynik = ipaddress.ip_address(tekst.strip().strip("[]"))
    except ValueError:
        return None
    return wynik.ipv4_mapped if isinstance(wynik, ipaddress.IPv6Address) and wynik.ipv4_mapped else wynik


def siec(tekst: str) -> Siec | None:
    try:
        return ipaddress.ip_network(tekst.strip(), strict=False)
    except ValueError:
        return None


@dataclass(frozen=True)
class SiecWlasna:
    """Adresy, z których przychodzi ruch własny: zakresy niepubliczne oraz sieci i adresy podane w ustawieniach."""

    sieci: tuple[Siec, ...] = ()

    @classmethod
    def z_ustawien(cls, wpisy: Iterable[str]) -> "SiecWlasna":
        return cls(tuple(s for s in (siec(w) for w in wpisy) if s is not None))

    def zawiera(self, ip: str) -> bool:
        a = adres(ip)
        if a is None:
            return False
        return any(a.version == s.version and a in s for s in (*ZAKRESY_NIEPUBLICZNE, *self.sieci))


def _adres_wlasciciela(ip: Adres | None, asn: int | None, poczatek: float, adresy: Mapping[str, Sequence[float] | float]) -> bool:
    if ip is None or str(ip) not in adresy:
        return False
    czasy = czasy_logowan(adresy[str(ip)])
    if not czasy:
        return False
    if asn not in ASN_MOBILNE or czasy[-1] - czasy[0] >= ROZPIETOSC_ADRESU_STALEGO_S:
        return True
    return any(abs(poczatek - czas) <= OKNO_ADRESU_MOBILNEGO_S for czas in czasy)


def _masowe_pobieranie(odslon: int, poczatek: float, koniec: float) -> bool:
    if odslon >= MAKS_ODSLON_WIZYTY_LUDZKIEJ:
        return True
    czas_min = max((koniec - poczatek) / 60, 1.0)
    return odslon >= MIN_ODSLON_DO_OCENY_TEMPA and odslon / czas_min > MAKS_ODSLON_NA_MINUTE


def _zagraniczne_wejscie_bezposrednie(kraj: str | None, jezyk: str | None, zrodlo_typ: str | None, powrot: bool) -> bool:
    """Wejście spoza Polski bez odsyłacza i kampanii, z przeglądarką bez języka polskiego, po którym nikt nie wrócił.

    Tak wyglądają skanery i weryfikatory działające przez sieci proxy domowe; człowiek z zagranicy zwykle przychodzi z
    wyszukiwarki, z linku albo wraca.
    """
    return bool(kraj) and kraj != KRAJ_WITRYN and (zrodlo_typ or "") == ZRODLO_BEZPOSREDNIO and (jezyk or "") != JEZYK_WITRYN and not powrot


def ustal_robota(
    *, ip: str, asn: int | None, odslon: int, zasoby: bool, skaner: bool, robot_agenta: Ruch | None,
    wlasna: SiecWlasna, adresy_wlasciciela: Mapping[str, Sequence[float] | float], poczatek: float = 0.0, koniec: float = 0.0,
    aplikacja: bool = False, rotacja_przegladarek: bool = False, nawigacja: bool = False, pomiar: bool = False,
    kraj: str | None = None, jezyk: str | None = None, zrodlo_typ: str | None = None, powrot: bool = False, dowod_posredni: bool = False,
) -> Ruch | None:
    """(nazwa, rodzaj) wizyty, która nie jest zwykłym człowiekiem, albo None dla człowieka.

    Kolejność ma znaczenie: ruch własny wygrywa ze wszystkim (monitoring i skrypty serwera nie są statystyką robotów),
    potem zalogowany użytkownik aplikacji, robot z nagłówka albo skaner, zachowanie automatu (wiele przeglądarek z jednego
    adresu, setki odsłon) i sieć centrum danych. Dalej rozstrzyga dowód przeglądarki: mocny (pobrany plik CSS, JS, obraz,
    font lub manifest, odpowiedź 304 na taki plik, pomiar `/_o`) czyni człowieka, a słaby (sam nagłówek nawigacji albo 304 na
    dokument) i jego brak przy więcej niż trzech odsłonach dają wizytę niepewną, którą statystyki pokazują osobno.
    Zagraniczne wejście bezpośrednie bez polskiego języka jest niepewne także wtedy, gdy ma mocny dowód, chyba że ma pomiar.
    `dowod_posredni` zastępuje mocny dowód, gdy plików strony nie widać w dzienniku z przyczyn niezależnych od odwiedzającego (pamięć podręczna CDN):
    wywołujący ustala go z kliknięcia reklamy, polskiej sieci i polskiego języka.
    """
    znormalizowany = adres(ip)
    if wlasna.zawiera(ip) or _adres_wlasciciela(znormalizowany, asn, poczatek, adresy_wlasciciela):
        return agenci.NAZWA_RUCH_WEWNETRZNY, agenci.RODZAJ_RUCH_WEWNETRZNY
    if aplikacja:
        # Odpowiedź udana na `/api/auth/me` mówi tylko, że ktoś jest zalogowany w aplikacji, a nie kim jest: właściciela wskazują
        # wyłącznie adresy jego logowań do diagnostyki (powyżej), więc reszta to użytkownicy aplikacji, nie ruch własny.
        return agenci.NAZWA_UZYTKOWNIK_APLIKACJI, agenci.RODZAJ_UZYTKOWNIK_APLIKACJI
    if skaner and (robot_agenta is None or robot_agenta[1] == agenci.RODZAJ_INNY):
        return NAZWA_SKANERA, agenci.RODZAJ_SKANER
    if robot_agenta is not None:
        return robot_agenta
    if rotacja_przegladarek:
        return agenci.NAZWA_ROTACJA_PRZEGLADAREK, agenci.RODZAJ_PRAWDOPODOBNY_AUTOMAT
    if _masowe_pobieranie(odslon, poczatek, koniec):
        return agenci.NAZWA_MASOWE_POBIERANIE, agenci.RODZAJ_PRAWDOPODOBNY_AUTOMAT
    centrum = agenci.ruch_z_centrum_danych(asn, zasoby)
    if centrum is not None:
        return centrum
    if odslon < 1 or pomiar:
        return None
    if _zagraniczne_wejscie_bezposrednie(kraj, jezyk, zrodlo_typ, powrot):
        return agenci.NAZWA_NIEPEWNY_ZAGRANICZNY, agenci.RODZAJ_NIEPEWNY
    if zasoby or dowod_posredni:
        return None
    if nawigacja:
        return agenci.NAZWA_NIEPEWNY_NAWIGACJA, agenci.RODZAJ_NIEPEWNY
    if odslon <= MAKS_ODSLON_AUTOMATU:
        return agenci.NAZWA_PRAWDOPODOBNY_AUTOMAT, agenci.RODZAJ_PRAWDOPODOBNY_AUTOMAT
    return agenci.NAZWA_NIEPEWNY_BEZ_DOWODU, agenci.RODZAJ_NIEPEWNY
