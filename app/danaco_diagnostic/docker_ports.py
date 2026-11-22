# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Porty działających kontenerów opublikowane przez Dockera na serwerze.

Docker wpisuje własne reguły przekierowania przed regułami UFW, więc port opublikowany na adresie `0.0.0.0` albo `::` jest dostępny
z internetu bez względu na listę reguł zapory. Widok pokazuje, które porty tak działają, żeby właściciel widział to, czego UFW nie kontroluje.
Jedyne reguły, które Docker zostawia administratorowi, leżą w łańcuchu DOCKER-USER (na serwerach Danaco zakłada je `danaco-zapora-docker`:
odrzucają nowy ruch z interfejsu publicznego); zasięg portu uwzględnia więc te reguły, ale tylko wtedy, gdy odciągają cały nowy ruch interfejsu.
"""

import ipaddress
import shlex
from pathlib import Path
from typing import Any

from . import containers as kontenery, outside_sandbox as poza_sandbox
from .context import Kontekst, iso

LIMIT_CZASU_S = 5.0
ZASIEGI = ("swiat", "siec-prywatna", "adres", "lokalnie")
POWOD_BRAKU_DOCKERA = "Docker nie jest uruchomiony na tym serwerze (brak gniazda)."
POWOD_BLEDU_DOCKERA = "Docker nie odpowiada albo brak dostępu do jego gniazda."
POWOD_BEZ_POTRZEBY_ODCZYTU = "Żaden port nie wychodzi poza ten serwer, więc reguł łańcucha DOCKER-USER nie sprawdzano."
LANCUCH_DOCKER_USER = "DOCKER-USER"
WSZYSTKIE_INTERFEJSY = "*"
STANY_POLACZEN_ISTNIEJACYCH = {"ESTABLISHED", "RELATED"}
CELE_ODCINAJACE = {"DROP", "REJECT"}
CELE_PRZEPUSZCZAJACE = {"ACCEPT", "RETURN"}
POLECENIA_ZAPORY = {"ipv4": "iptables", "ipv6": "ip6tables"}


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


class _Regula:
    """Jedna reguła łańcucha DOCKER-USER rozbita na interfejs, cel i informację, czy ma warunki poza interfejsem."""

    def __init__(self, tokeny: list[str]) -> None:
        self.interfejs: str | None = None
        self.cel: str | None = None
        self.stany: set[str] | None = None
        self.prosta = True
        i = 0
        while i < len(tokeny):
            opcja = tokeny[i]
            wartosc = tokeny[i + 1] if i + 1 < len(tokeny) else None
            if opcja == "-i" and wartosc is not None:
                self.interfejs, i = wartosc, i + 2
            elif opcja == "-j" and wartosc is not None:
                self.cel, i = wartosc, i + 2
            elif opcja == "-m" and wartosc in ("conntrack", "comment"):
                i += 2
            elif opcja == "--ctstate" and wartosc is not None:
                self.stany, i = set(wartosc.split(",")), i + 2
            elif opcja in ("--comment", "--reject-with", "--log-prefix", "--log-level") and wartosc is not None:
                i += 2
            else:
                self.prosta = False
                i += 1

    @property
    def zakres(self) -> str:
        return self.interfejs or WSZYSTKIE_INTERFEJSY


def interfejsy_odciete(reguly: str) -> list[str]:
    """Interfejsy, z których łańcuch DOCKER-USER (wynik `iptables -S DOCKER-USER`) odrzuca cały nowy ruch przekazywany do kontenerów.

    Odpowiedzi na połączenia istniejące mogą przechodzić. Zliczane jest tylko bezwarunkowe odrzucenie interfejsu; każda wcześniejsza
    reguła, która coś przepuszcza (port, adres, skok do innego łańcucha), zostawia interfejs otwarty, bo ocena ma nie zaniżać ryzyka.
    Wartość `*` oznacza odrzucenie ruchu ze wszystkich interfejsów."""
    odciete: set[str] = set()
    przepuszczane: set[str] = set()
    for wiersz in reguly.splitlines():
        try:
            tokeny = shlex.split(wiersz)
        except ValueError:
            continue
        if tokeny[:2] != ["-A", LANCUCH_DOCKER_USER]:
            continue
        regula = _Regula(tokeny[2:])
        if regula.cel == "LOG":
            continue
        tylko_istniejace = regula.prosta and regula.stany is not None and regula.stany <= STANY_POLACZEN_ISTNIEJACYCH
        if regula.cel in CELE_PRZEPUSZCZAJACE and tylko_istniejace:
            continue
        if regula.cel in CELE_ODCINAJACE:
            dotyczy = przepuszczane if regula.zakres == WSZYSTKIE_INTERFEJSY else przepuszczane & {regula.zakres, WSZYSTKIE_INTERFEJSY}
            otwarte = bool(dotyczy)
            if regula.prosta and regula.stany is None and not otwarte:
                odciete.add(regula.zakres)
            continue
        przepuszczane.add(regula.zakres)
    return sorted(odciete)


def zasieg_z_zapora_docker(adres: str, odciete: dict[str, list[str]], publiczny: str | None) -> str:
    """Zasięg adresu publikacji po uwzględnieniu odrzuceń w DOCKER-USER: interfejs publiczny odcięty zostawia sieć prywatną,
    odcięte wszystkie interfejsy zostawiają tylko ten serwer."""
    zasieg = zasieg_adresu(adres)
    interfejsy = odciete.get("ipv6" if ":" in (adres or "") else "ipv4", [])
    if WSZYSTKIE_INTERFEJSY in interfejsy:
        return "lokalnie"
    if zasieg in ("swiat", "adres") and publiczny is not None and publiczny in interfejsy:
        return "siec-prywatna"
    return zasieg


def porty_kontenerow(wpisy: list[dict[str, Any]], odciete: dict[str, list[str]] | None = None, publiczny: str | None = None) -> list[dict[str, Any]]:
    """Wiersz na każdy opublikowany port hosta: adresy IPv4 i IPv6 tego samego portu łączą się w jeden wiersz o najszerszym zasięgu.

    `zasieg` uwzględnia odrzucenia w DOCKER-USER (`odciete`: interfejsy osobno dla IPv4 i IPv6, `publiczny`: interfejs do internetu),
    a `zasieg_opublikowany` pokazuje, co wynika z samego adresu publikacji."""
    odciete = odciete or {}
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
                "port_hosta": port["PublicPort"], "port_kontenera": port["PrivatePort"], "protokol": protokol, "adresy": [], "zasieg": "lokalnie", "zasieg_opublikowany": "lokalnie",
            })
            adres = port.get("IP") or "0.0.0.0"
            if adres not in wiersz["adresy"]:
                wiersz["adresy"].append(adres)
            wiersz["zasieg_opublikowany"] = min((wiersz["zasieg_opublikowany"], zasieg_adresu(adres)), key=ZASIEGI.index)
            wiersz["zasieg"] = min((wiersz["zasieg"], zasieg_z_zapora_docker(adres, odciete, publiczny)), key=ZASIEGI.index)
    wiersze = list(grupy.values())
    for wiersz in wiersze:
        wiersz["odciety_przez_zapore_docker"] = wiersz["zasieg"] != wiersz["zasieg_opublikowany"]
        wiersz["omija_zapore"] = wiersz["zasieg"] != "lokalnie" and not wiersz["odciety_przez_zapore_docker"]
    return sorted(wiersze, key=lambda w: (ZASIEGI.index(w["zasieg"]), w["port_hosta"], w["kontener"]))


def _odczytaj_odciecia(k: Kontekst) -> dict[str, Any]:
    """Odrzucenia w DOCKER-USER osobno dla IPv4 i IPv6; rodzina, której reguł nie udało się odczytać, nie obniża niczyjego zasięgu."""
    interfejsy: dict[str, list[str]] = {}
    bledy = []
    for rodzina, program in POLECENIA_ZAPORY.items():
        kod, tekst = poza_sandbox.uruchom(k, [program, "-S", LANCUCH_DOCKER_USER], LIMIT_CZASU_S)
        if kod != 0:
            interfejsy[rodzina] = []
            bledy.append((rodzina, kod))
            continue
        interfejsy[rodzina] = interfejsy_odciete(tekst)
    odczytano = len(bledy) < len(POLECENIA_ZAPORY)
    powod = None
    if bledy:
        rodziny = ", ".join(f"{rodzina} (kod {kod})" for rodzina, kod in bledy)
        powod = f"Nie udało się odczytać łańcucha {LANCUCH_DOCKER_USER}: {rodziny}. Porty tej rodziny adresów mają zasięg wynikający z adresu publikacji."
    return {"odczytano": odczytano, "powod": powod, "interfejs_publiczny": k.ustawienia.siec.publiczny, "interfejsy": interfejsy}


def _pobierz_wpisy(gniazdo: str) -> list[dict[str, Any]]:
    polaczenie = kontenery._PolaczenieUnixowe(gniazdo, LIMIT_CZASU_S)
    try:
        wpisy = kontenery._pobierz(polaczenie, "/containers/json")
    finally:
        polaczenie.close()
    return wpisy if isinstance(wpisy, list) else []


def odczytaj(k: Kontekst) -> dict[str, Any]:
    """Porty opublikowane przez działające kontenery; `dostepny` jest fałszem, gdy Docker nie odpowiada (z powodem po polsku).

    Gdy jakiś port wychodzi poza serwer, czytane są reguły DOCKER-USER (`zapora_docker`) i zasięg portów je uwzględnia."""
    gniazdo = str(k.korzen / kontenery.GNIAZDO_DOCKERA.lstrip("/"))
    if not Path(gniazdo).exists():
        return {"dostepny": False, "powod": POWOD_BRAKU_DOCKERA, "porty": []}
    try:
        wpisy = _pobierz_wpisy(gniazdo)
    except (OSError, ValueError):
        return {"dostepny": False, "powod": POWOD_BLEDU_DOCKERA, "porty": []}
    publiczny = k.ustawienia.siec.publiczny
    porty = porty_kontenerow(wpisy)
    if any(w["zasieg"] != "lokalnie" for w in porty):
        zapora_docker = _odczytaj_odciecia(k)
        porty = porty_kontenerow(wpisy, zapora_docker["interfejsy"], publiczny)
    else:
        zapora_docker = {"odczytano": False, "powod": POWOD_BEZ_POTRZEBY_ODCZYTU, "interfejs_publiczny": publiczny, "interfejsy": {"ipv4": [], "ipv6": []}}
    return {"dostepny": True, "powod": None, "porty": porty, "zapora_docker": zapora_docker, "pobrano": iso(k.teraz_unix())}
