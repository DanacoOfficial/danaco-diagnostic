"""Sieć serwera: interfejsy, WireGuard, osiągalność sąsiadów (pozostałych serwerów Danaco) i odczyt monitoringu sieci."""

import ipaddress
import json
import time
from pathlib import Path
from typing import Any

from .. import wireguard
from ..kontekst import BladPolecenia, Kontekst, bezpiecznie, iso
from ..ustawienia import Ustawienia

MAKS_ROZMIAR_MONITORINGU_B = 256 * 1024
PRZEDROSTKI_POMIJANE = ("veth", "ifb")


def _stan_interfejsu(flagi: list[str], operstate: str | None) -> str:
    if "UP" in flagi and ("LOWER_UP" in flagi or operstate == "UP"):
        return "dziala"
    return "wylaczony"


def _rola(ustawienia: Ustawienia, nazwa: str) -> str:
    siec = ustawienia.siec
    if nazwa == siec.publiczny:
        return "publiczny"
    if nazwa == siec.vrack:
        return "vrack"
    if nazwa == siec.wireguard:
        return "wireguard"
    if nazwa == "docker0" or nazwa.startswith("br-"):
        return "kontenery"
    return "inne"


def _interfejsy(k: Kontekst) -> list[dict[str, Any]]:
    kod, tekst = k.uruchom(["ip", "-j", "-d", "addr", "show"], 5.0)
    if kod != 0:
        raise BladPolecenia("Polecenie ip zakończyło się błędem.")
    istniejace = {}
    for wpis in json.loads(tekst):
        nazwa = wpis["ifname"]
        if nazwa == "lo" or nazwa.startswith(PRZEDROSTKI_POMIJANE):
            continue
        adresy = [f"{a['local']}/{a['prefixlen']}" for a in wpis.get("addr_info", []) if a.get("family") == "inet"]
        istniejace[nazwa] = {
            "nazwa": nazwa,
            "rola": _rola(k.ustawienia, nazwa),
            "stan": _stan_interfejsu(wpis.get("flags", []), wpis.get("operstate")),
            "adresy": adresy,
            "mtu": wpis.get("mtu"),
        }
    siec = k.ustawienia.siec
    wynik = []
    for nazwa in (siec.publiczny, siec.vrack, siec.wireguard):
        if nazwa is None:
            continue
        wynik.append(istniejace.pop(nazwa, {
            "nazwa": nazwa, "rola": _rola(k.ustawienia, nazwa), "stan": "brak", "adresy": [], "mtu": None,
        }))
    pozostale = sorted(istniejace.values(), key=lambda i: (i["rola"] != "kontenery", i["nazwa"]))
    wynik.extend(i for i in pozostale if i["rola"] == "kontenery" or i["stan"] == "dziala")
    return wynik


def nazwa_peera(ustawienia: Ustawienia, adresy: list[str]) -> str | None:
    for adres in adresy:
        host = adres.split("/", 1)[0]
        if host in ustawienia.siec.nazwy_peerow:
            return ustawienia.siec.nazwy_peerow[host]
    return None


def _wireguard(k: Kontekst) -> dict[str, Any]:
    nazwa = k.ustawienia.siec.wireguard
    stan = wireguard.odczytaj(nazwa) if nazwa else None
    if stan is None:
        return {"jest": False, "port": None, "peery": []}
    peery = []
    for peer in stan["peery"]:
        adresy = peer["adresy_dozwolone"]
        peery.append({
            "nazwa": nazwa_peera(k.ustawienia, adresy),
            "adres": next((a for a in adresy if ipaddress.ip_network(a, strict=False).version == 4), None),
            "ostatnie_uzgodnienie": iso(peer["ostatnie_uzgodnienie_s"]),
            "odebrano_b": peer["odebrano_b"],
            "wyslano_b": peer["wyslano_b"],
            "punkt_koncowy": peer["punkt_koncowy"],
        })
    peery.sort(key=lambda p: (p["nazwa"] is None, p["nazwa"] or "", p["adres"] or ""))
    return {"jest": True, "port": stan["port"], "peery": peery}


def _sasiedzi(k: Kontekst) -> list[dict[str, Any]]:
    wynik = []
    for sasiad in k.ustawienia.sasiedzi:
        if sasiad.wylaczony:
            continue
        wpis = k.sasiedzi.get(sasiad.serwer)
        if wpis is None:
            wpis = {"droga": "brak", "osiagalny": False, "opoznienie_ms": None, "ostatni_kontakt": None,
                    "powod": "Pierwsze sprawdzenie jeszcze trwa."}
        wynik.append({"serwer": sasiad.serwer, **{p: wpis.get(p) for p in
                      ("droga", "osiagalny", "opoznienie_ms", "ostatni_kontakt", "powod")}})
    return wynik


def _sprawdzenia(dane: dict[str, Any]) -> list[dict[str, Any]]:
    for wartosc in dane.values():
        if isinstance(wartosc, list) and wartosc and all(isinstance(x, dict) and "nazwa" in x and "stan" in x for x in wartosc):
            return [{"nazwa": x["nazwa"], "stan": x["stan"], "szczegoly": x.get("szczegoly")} for x in wartosc]
    return []


def _monitoring(ustawienia: Ustawienia, teraz: float) -> dict[str, Any] | None:
    """Wynik zewnętrznego monitoringu sieci prywatnej: plik wskazany ustawieniem `siec.monitoring_json`, a zapasowo `<wyjscie>/siec.json` —
    miejsce z dawnego układu, w którym monitoring zapisywał wynik obok strony; zapas zostaje dla serwerów bez ustawienia (A01-23)."""
    kandydaci: list[Path] = [ustawienia.wyjscie / "siec.json"]
    if ustawienia.siec.monitoring_json is not None:
        kandydaci.insert(0, ustawienia.siec.monitoring_json)
    for sciezka in kandydaci:
        try:
            wlasciwosci = sciezka.stat()
        except OSError:
            continue
        if wlasciwosci.st_size > MAKS_ROZMIAR_MONITORINGU_B:
            return {"dostepne": False, "powod": "Plik monitoringu sieci jest zbyt duży."}
        try:
            dane = json.loads(sciezka.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {"dostepne": False, "powod": "Plik monitoringu sieci jest nieczytelny."}
        if not isinstance(dane, dict):
            return {"dostepne": False, "powod": "Plik monitoringu sieci ma nieoczekiwany format."}
        return {
            "dostepne": True, "powod": None, "wygenerowano": dane.get("wygenerowano"),
            "wiek_s": int(max(teraz - wlasciwosci.st_mtime, 0)), "sprawdzenia": _sprawdzenia(dane),
        }
    return None


def zbierz(k: Kontekst) -> dict[str, Any]:
    interfejsy = bezpiecznie("siec.interfejsy", "Nie udało się odczytać interfejsów sieciowych.", lambda: _interfejsy(k), z_lista=True)
    return {
        "interfejsy": interfejsy,
        "wireguard": bezpiecznie(
            "siec.wireguard", "Nie udało się odczytać stanu tunelu danaco-vrack (WireGuard).", lambda: _wireguard(k),
        ),
        "sasiedzi": _sasiedzi(k),
        "monitoring_sieci": bezpiecznie(
            "siec.monitoring", "Nie udało się odczytać monitoringu sieci.", lambda: _monitoring(k.ustawienia, time.time()),
        ),
    }
