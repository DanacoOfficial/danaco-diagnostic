"""Kontenery Docker: lista z API przez gniazdo uniksowe (stan, zdrowie, od kiedy); pamięć z grup procesów."""

import http.client
import json
import os
import socket
from pathlib import Path
from typing import Any

from .. import krytyczne
from ..kontekst import Kontekst, bezpiecznie
from ..oczyszczanie import oczysc_polecenie

GNIAZDO_DOCKERA = "/var/run/docker.sock"
LIMIT_CZASU_S = 5.0
STANY = {
    "running": "dziala", "exited": "zatrzymany", "created": "zatrzymany", "dead": "zatrzymany",
    "restarting": "restartuje", "paused": "wstrzymany",
}
ZDROWIE = {"healthy": "zdrowy", "unhealthy": "chory", "starting": "uruchamia"}
PUSTY_CZAS = "0001-01-01T00:00:00Z"
MAKS_POLECENIE = 300
MAKS_BLAD = 300
MAKS_MONTOWAN = 40
MAKS_DLUGOSC_SCIEZKI = 400
RODZAJE_MONTOWAN = {"volume": "wolumin", "bind": "katalog", "tmpfs": "pamiec"}
UWAGA_BEZ_DOCKERA = "Docker nie jest uruchomiony na tym serwerze (brak gniazda)."


def krytyczny(nazwa: str) -> bool:
    """Czy nazwa kontenera wskazuje bazę danych, pocztę albo serwer HTTPS (`krytyczne.KONTENERY_KRYTYCZNE`): okno potwierdzenia ostrzega wtedy o skutkach."""
    return krytyczne.kontener(nazwa)


class PolaczenieUnixowe(http.client.HTTPConnection):
    """Połączenie HTTP przez gniazdo uniksowe Dockera; używają go też `kontenery_akcje` i `porty_dockera` (A03-24)."""

    def __init__(self, sciezka: str, czas_s: float) -> None:
        super().__init__("localhost", timeout=czas_s)
        self._sciezka = sciezka

    def connect(self) -> None:
        gniazdo = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            gniazdo.settimeout(self.timeout)
            gniazdo.connect(self._sciezka)
        except OSError:
            gniazdo.close()
            raise
        self.sock = gniazdo


_PolaczenieUnixowe = PolaczenieUnixowe  # alias do fali 3 (dawna nazwa prywatna używana przez `kontenery_akcje` i `porty_dockera`)


class _BrakKontenera(OSError):
    """Docker odpowiedział 404: kontener zniknął między listą a pytaniem o szczegóły."""


def _pobierz(polaczenie: PolaczenieUnixowe, sciezka: str) -> Any:
    polaczenie.request("GET", sciezka)
    odpowiedz = polaczenie.getresponse()
    tresc = odpowiedz.read()
    if odpowiedz.status == 404:
        raise _BrakKontenera(f"Docker odpowiedział kodem 404 na {sciezka.split('?')[0]}")
    if odpowiedz.status != 200:
        raise OSError(f"Docker odpowiedział kodem {odpowiedz.status} na {sciezka.split('?')[0]}")
    return json.loads(tresc)


def _czas_dockera(tekst: str | None) -> str | None:
    if not tekst or tekst == PUSTY_CZAS:
        return None
    return tekst[:19] + "Z"


def _porty(wpis: dict[str, Any]) -> list[str]:
    """Porty z listy kontenerów: „adres:port→port/protokół” dla wystawionych na serwerze, „port/protokół” dla wewnętrznych."""
    wynik: list[str] = []
    for port in wpis.get("Ports") or []:
        if not isinstance(port, dict) or not isinstance(port.get("PrivatePort"), int):
            continue
        wewnetrzny = f"{port['PrivatePort']}/{port.get('Type') or 'tcp'}"
        publiczny = port.get("PublicPort")
        opis = f"{port.get('IP') or '0.0.0.0'}:{publiczny}→{wewnetrzny}" if isinstance(publiczny, int) else wewnetrzny
        if opis not in wynik:
            wynik.append(opis)
    return wynik


def _polecenie(szczegoly: dict[str, Any]) -> str | None:
    argv = [szczegoly["Path"]] if isinstance(szczegoly.get("Path"), str) and szczegoly["Path"] else []
    argv += [str(a) for a in szczegoly.get("Args") or [] if a is not None]
    return oczysc_polecenie(argv, MAKS_POLECENIE) or None


def montowania(szczegoly: dict[str, Any]) -> list[dict[str, Any]]:
    """Woluminy, katalogi serwera i pamięć podłączone do kontenera. Źródło to ścieżka na serwerze (jest tylko dla woluminów i katalogów),
    a `plik` mówi, że podłączony zasób to pojedynczy plik (Docker podłącza też pliki, np. konfigurację), żeby strona otwierała go jak plik."""
    wynik: list[dict[str, Any]] = []
    for wpis in (szczegoly.get("Mounts") or [])[:MAKS_MONTOWAN]:
        if not isinstance(wpis, dict) or not isinstance(wpis.get("Destination"), str):
            continue
        zrodlo, nazwa = wpis.get("Source"), wpis.get("Name")
        wynik.append({
            "rodzaj": RODZAJE_MONTOWAN.get(wpis.get("Type"), "inne"),
            "nazwa": nazwa if isinstance(nazwa, str) and nazwa else None,
            "zrodlo": zrodlo[:MAKS_DLUGOSC_SCIEZKI] if isinstance(zrodlo, str) and zrodlo.startswith("/") else None,
            "cel": wpis["Destination"][:MAKS_DLUGOSC_SCIEZKI],
            "zapis": wpis.get("RW") is not False,
            "plik": isinstance(zrodlo, str) and zrodlo.startswith("/") and os.path.isfile(zrodlo),
        })
    return wynik


def _kontener(wpis: dict[str, Any], szczegoly: dict[str, Any]) -> dict[str, Any]:
    stan = szczegoly.get("State", {})
    status = stan.get("Status", wpis.get("State", ""))
    dziala = status == "running"
    # Docker zostawia wynik ostatniej kontroli także po zatrzymaniu kontenera; liczy się tylko dla działającego.
    zdrowie = (stan.get("Health") or {}).get("Status") if dziala else None
    nazwy = wpis.get("Names") or []
    return {
        "nazwa": nazwy[0].lstrip("/") if nazwy else wpis["Id"][:12],
        "obraz": wpis.get("Image"),
        "stan": STANY.get(status, "inny"),
        "zdrowie": ZDROWIE.get(zdrowie) if zdrowie else None,
        "od": _czas_dockera(stan.get("StartedAt" if dziala else "FinishedAt")),
        "pamiec_b": None,
        "kod_wyjscia": None if dziala else stan.get("ExitCode"),
        "restarty": szczegoly.get("RestartCount"),
        "projekt": (wpis.get("Labels") or {}).get("com.docker.compose.project"),
        "porty": _porty(wpis),
        "restart_polityka": ((szczegoly.get("HostConfig") or {}).get("RestartPolicy") or {}).get("Name") or None,
        "utworzono": _czas_dockera(szczegoly.get("Created")),
        "oom": bool(stan.get("OOMKilled")),
        "blad": oczysc_polecenie([stan["Error"]], MAKS_BLAD) if isinstance(stan.get("Error"), str) and stan["Error"] else None,
        "polecenie": _polecenie(szczegoly),
    }


def zbierz(k: Kontekst, gniazdo: str = GNIAZDO_DOCKERA) -> dict[str, Any]:
    """Sekcja `kontenery`; nazwy kontenerów trafiają do kontekstu (grupy pamięci procesów).

    Serwer bez gniazda Dockera to stan zwyczajny, nie awaria (A08-05, decyzja D-41): sekcja jest dostępna z pustą listą i polem `uwaga`
    dla strony. Istniejące gniazdo, które nie odpowiada, daje sekcję `niedostepne`."""

    def odczyt() -> dict[str, Any]:
        if not Path(gniazdo).exists():
            k.nazwy_kontenerow = {}
            return {"dostepne": True, "powod": None, "lista": [], "uwaga": UWAGA_BEZ_DOCKERA}
        polaczenie = PolaczenieUnixowe(gniazdo, LIMIT_CZASU_S)
        try:
            wpisy, lista = [], []
            for wpis in _pobierz(polaczenie, "/containers/json?all=1"):
                try:
                    lista.append(_kontener(wpis, _pobierz(polaczenie, f"/containers/{wpis['Id']}/json")))
                except _BrakKontenera:
                    # Kontener usunięty w trakcie odczytu (np. przy wdrożeniu) nie powinien unieważniać całej sekcji.
                    continue
                wpisy.append(wpis)
        finally:
            polaczenie.close()
        for kontener in lista:
            kontener["krytyczny"] = krytyczny(kontener["nazwa"])
        k.nazwy_kontenerow = {w["Id"]: c["nazwa"] for w, c in zip(wpisy, lista, strict=True)}
        return {"dostepne": True, "powod": None, "lista": lista}

    return bezpiecznie("kontenery", "Docker nie odpowiada albo brak dostępu do jego gniazda.", odczyt, z_lista=True)


def uzupelnij_pamiec(k: Kontekst, sekcja: dict[str, Any]) -> None:
    """Wpisuje pamięć (suma PSS procesów kontenera) po zebraniu procesów; kontenery zatrzymane nie zajmują pamięci."""
    identyfikatory = {nazwa: identyfikator for identyfikator, nazwa in k.nazwy_kontenerow.items()}
    for kontener in sekcja.get("lista", []):
        identyfikator = identyfikatory.get(kontener["nazwa"])
        if kontener["stan"] != "dziala" or identyfikator is None:
            continue
        grupa = k.pamiec_grup.get(("kontener", identyfikator)) or k.pamiec_grup.get(("maszyna", identyfikator))
        kontener["pamiec_b"] = grupa["pamiec_b"] if grupa else None
