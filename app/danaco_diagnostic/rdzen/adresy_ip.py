"""Adresy IP: normalizacja tekstu do obiektu `ipaddress` (adres IPv4 zapisany jako IPv6, `::ffff:10.0.0.1`, sprowadzany do IPv4).

`znormalizuj_adres` to celowa kopia funkcji `adres` z `odwiedziny_klasyfikacja.py` (ta sama treść): rdzeń nie importuje domen,
a domena odwiedzin przełącza się na ten moduł w fali 3 — wtedy kopia w `odwiedziny_klasyfikacja` znika."""

import ipaddress

Adres = ipaddress.IPv4Address | ipaddress.IPv6Address


def znormalizuj_adres(tekst: str) -> Adres | None:
    """Adres IP z tekstu (także w nawiasach kwadratowych); None dla tekstu, który nie jest adresem."""
    try:
        wynik = ipaddress.ip_address(tekst.strip().strip("[]"))
    except ValueError:
        return None
    return wynik.ipv4_mapped if isinstance(wynik, ipaddress.IPv6Address) and wynik.ipv4_mapped else wynik
