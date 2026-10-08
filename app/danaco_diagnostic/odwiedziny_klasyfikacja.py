"""Rodzaj ruchu wizyty: robot z nagłówka, ruch własny, sieć centrum danych albo przeglądarka bez pobranych zasobów strony.

Jedna funkcja `ustal_robota` rozstrzyga wszystkie przypadki, a używa jej zarówno zbieracz przy każdej zmianie otwartej
wizyty, jak i przeklasyfikowanie zapisanych wizyt po zmianie reguł, ustawień albo po uzupełnieniu lokalizacji. Dzięki
temu ta sama wizyta dostaje ten sam rodzaj niezależnie od tego, którędy do niego doszła.
"""

import ipaddress
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from . import agenci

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
# zalogowania wyklucza tylko wizyty z okna wokół logowania.
ASN_MOBILNE = frozenset({8374, 12912, 39603, 9141, 201019, 5617, 21395})
OKNO_ADRESU_MOBILNEGO_S = 86400
MAKS_ODSLON_AUTOMATU = 3
# Zmiana reguł rozstrzygania rodzaju wymaga podniesienia numeru, żeby zapisane wizyty zostały przeklasyfikowane.
WERSJA_REGUL = 1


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


def _adres_wlasciciela(ip: Adres | None, asn: int | None, poczatek: float, adresy: Mapping[str, float]) -> bool:
    czas = adresy.get(str(ip)) if ip is not None else None
    if czas is None:
        return False
    return asn not in ASN_MOBILNE or abs(poczatek - czas) <= OKNO_ADRESU_MOBILNEGO_S


def ustal_robota(
    *, ip: str, asn: int | None, odslon: int, zasoby: bool, skaner: bool, robot_agenta: Ruch | None,
    wlasna: SiecWlasna, adresy_wlasciciela: Mapping[str, float], poczatek: float = 0.0,
) -> Ruch | None:
    """(nazwa, rodzaj) wizyty, która nie jest zwykłym człowiekiem, albo None dla człowieka.

    Kolejność ma znaczenie: ruch własny wygrywa ze wszystkim (monitoring i skrypty serwera nie są statystyką robotów),
    potem robot z nagłówka albo skaner, potem sieć centrum danych, a na końcu przeglądarka, która otworzyła najwyżej trzy
    strony i nie dała żadnego dowodu przeglądarki (plik CSS, JS, obraz, font, odpowiedź 304, nagłówki Sec-Fetch, pomiar).
    """
    znormalizowany = adres(ip)
    if wlasna.zawiera(ip) or _adres_wlasciciela(znormalizowany, asn, poczatek, adresy_wlasciciela):
        return agenci.NAZWA_RUCH_WEWNETRZNY, agenci.RODZAJ_RUCH_WEWNETRZNY
    if skaner and (robot_agenta is None or robot_agenta[1] == agenci.RODZAJ_INNY):
        return NAZWA_SKANERA, agenci.RODZAJ_SKANER
    if robot_agenta is not None:
        return robot_agenta
    centrum = agenci.ruch_z_centrum_danych(asn, zasoby)
    if centrum is not None:
        return centrum
    if 1 <= odslon <= MAKS_ODSLON_AUTOMATU and not zasoby:
        return agenci.NAZWA_PRAWDOPODOBNY_AUTOMAT, agenci.RODZAJ_PRAWDOPODOBNY_AUTOMAT
    return None

