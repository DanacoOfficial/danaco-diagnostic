"""Porty działających kontenerów opublikowane przez Dockera na serwerze.

Docker wpisuje własne reguły przekierowania przed regułami UFW, więc port opublikowany na adresie `0.0.0.0` albo `::` jest dostępny
z internetu bez względu na listę reguł zapory. Widok pokazuje, które porty tak działają, żeby właściciel widział to, czego UFW nie kontroluje.
"""

import ipaddress
from pathlib import Path
from typing import Any

from . import kontenery
from .kontekst import Kontekst, iso

LIMIT_CZASU_S = 5.0
ZASIEGI = ("swiat", "siec-prywatna", "adres", "lokalnie")
POWOD_BRAKU_DOCKERA = "Docker nie jest uruchomiony na tym serwerze (brak gniazda)."
POWOD_BLEDU_DOCKERA = "Docker nie odpowiada albo brak dostępu do jego gniazda."


def zasieg_adresu(adres: str) -> str:
    """`swiat` dla adresu niekreślonego (wszystkie interfejsy), `lokalnie` dla pętli zwrotnej, `siec-prywatna` dla adresu prywatnego, inaczej `adres`."""
    try:
        ip = ipaddress.ip_address(adres or "0.0.0.0")
    except ValueError:
        return "adres"
    if ip.is_unspecified:
        return "swiat"
    if ip.is_loopback:
        return "lokalnie"
    return "siec-prywatna" if ip.is_private else "adres"


def porty_kontenerow(wpisy: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Wiersz na każdy opublikowany port hosta: adresy IPv4 i IPv6 tego samego portu łączą się w jeden wiersz o najszerszym zasięgu."""
    grupy: dict[tuple[str, int, int, str], dict[str, Any]] = {}
    for wpis in wpisy:
        nazwy = wpis.get("Names") or []
        nazwa = nazwy[0].lstrip("/") if nazwy else str(wpis.get("Id", ""))[:12]
        for port in wpis.get("Ports") or []:
            if not isinstance(port, dict) or not isinstance(port.get("PublicPort"), int) or not isinstance(port.get("PrivatePort"), int):
                continue
            protokol = port.get("Type") or "tcp"
            wiersz = grupy.setdefault((nazwa, port["PublicPort"], port["PrivatePort"], protokol), {
                "kontener": nazwa, "projekt": (wpis.get("Labels") or {}).get("com.docker.compose.project"),
                "port_hosta": port["PublicPort"], "port_kontenera": port["PrivatePort"], "protokol": protokol, "adresy": [], "zasieg": "lokalnie",
            })
            adres = port.get("IP") or "0.0.0.0"
            if adres not in wiersz["adresy"]:
                wiersz["adresy"].append(adres)
            wiersz["zasieg"] = min((wiersz["zasieg"], zasieg_adresu(adres)), key=ZASIEGI.index)
    wiersze = list(grupy.values())
    for wiersz in wiersze:
        wiersz["omija_zapore"] = wiersz["zasieg"] != "lokalnie"
    return sorted(wiersze, key=lambda w: (ZASIEGI.index(w["zasieg"]), w["port_hosta"], w["kontener"]))


def odczytaj(k: Kontekst) -> dict[str, Any]:
    """Porty opublikowane przez działające kontenery; `dostepny` jest fałszem, gdy Docker nie odpowiada (z powodem po polsku)."""
    gniazdo = str(k.korzen / kontenery.GNIAZDO_DOCKERA.lstrip("/"))
    if not Path(gniazdo).exists():
        return {"dostepny": False, "powod": POWOD_BRAKU_DOCKERA, "porty": []}
    polaczenie = kontenery._PolaczenieUnixowe(gniazdo, LIMIT_CZASU_S)
    try:
        wpisy = kontenery._pobierz(polaczenie, "/containers/json")
    except (OSError, ValueError):
        return {"dostepny": False, "powod": POWOD_BLEDU_DOCKERA, "porty": []}
    finally:
        polaczenie.close()
    porty = porty_kontenerow(wpisy if isinstance(wpisy, list) else [])
    return {"dostepny": True, "powod": None, "porty": porty, "pobrano": iso(k.teraz_unix())}
