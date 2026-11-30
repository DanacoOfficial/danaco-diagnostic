# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Tunel prywatny danaco-vrack (WireGuard zarządzany przez systemd-networkd): stan połączeń i ponowne uruchomienie.

Komputer właściciela sam inicjuje połączenie (zmienny adres, NAT), więc serwer może tylko sprawdzić, czy się połączył i czy jego
port SSH odpowiada; ponowne uruchomienie tunelu dotyczy interfejsu serwera i połączeń z drugim serwerem.
"""

import ipaddress
import re
import socket
import time
from collections.abc import Callable
from typing import Any

from . import wireguard
from .context import BladZrodla, czas_trwania, iso
from .network import nazwa_peera
from .settings import Ustawienia

NAZWA_KOMPUTERA = "komputer"
PORT_SSH_KOMPUTERA = 22
LIMIT_POLACZENIA_KOMPUTERA_S = 3.0
LIMIT_POLECENIA_S = 20.0
CZEKANIE_NA_INTERFEJS_S = 10
CZEKANIE_NA_UZGODNIENIE_S = 8
CZEKANIE_PO_USUNIECIU_S = 15
MAKS_DLUGOSC_BLEDU = 300
WZOR_NIEPUSTEGO_WIERSZA = re.compile(r"\S")

Wykonawca = Callable[[list[str], float], tuple[int, str]]


class BladTunelu(BladZrodla):
    """Tunelu nie udało się przywrócić albo sprawdzić; komunikat jest po polsku."""


def skroc_wynik(tekst: str) -> str:
    """Pierwsze niepuste wiersze wyniku polecenia w jednym zdaniu, do wstawienia w komunikat o błędzie."""
    pierwsze = [w.strip() for w in tekst.splitlines() if WZOR_NIEPUSTEGO_WIERSZA.search(w)][:3]
    return " ".join(pierwsze)[:MAKS_DLUGOSC_BLEDU]


def _adres_ipv4(adresy: list[str]) -> str | None:
    for adres in adresy:
        host = adres.split("/", 1)[0]
        try:
            if ipaddress.ip_address(host).version == 4:
                return host
        except ValueError:
            continue
    return None


def _stan_uzgodnienia(wiek_s: float | None, progi: tuple[float, float]) -> str:
    if wiek_s is None or wiek_s >= progi[1]:
        return "brak"
    return "stare" if wiek_s >= progi[0] else "ok"


class Tunel:
    def __init__(
        self, ustawienia: Ustawienia, wykonawca: Wykonawca, odczyt: Callable[[str], dict[str, Any] | None] = wireguard.odczytaj,
        teraz: Callable[[], float] = time.time, spij: Callable[[float], None] = time.sleep,
        polaczenie: Callable[[str, int, float], bool] | None = None,
    ) -> None:
        self.ustawienia = ustawienia
        self.wykonawca = wykonawca
        self.odczyt = odczyt
        self.teraz = teraz
        self.spij = spij
        self.polaczenie = polaczenie or _port_otwarty

    @property
    def interfejs(self) -> str | None:
        return self.ustawienia.siec.wireguard

    def peery_oczekiwane(self) -> list[str]:
        """Nazwy węzłów, z którymi ten serwer ma być połączony: drugi serwer i komputer właściciela."""
        return sorted({n for n in self.ustawienia.siec.nazwy_peerow.values() if n != self.ustawienia.serwer})

    def serwery_oczekiwane(self) -> list[str]:
        """Drugi serwer (serwery) z listy sąsiadów, z którym tunel musi mieć świeże uzgodnienie."""
        wszystkie = set(self.peery_oczekiwane())
        return sorted(s.serwer for s in self.ustawienia.sasiedzi if not s.wylaczony and s.serwer in wszystkie)

    def adres_peera(self, nazwa: str) -> str | None:
        return next((a for a, n in self.ustawienia.siec.nazwy_peerow.items() if n == nazwa), None)

    def stan(self) -> dict[str, Any]:
        nazwa = self.interfejs
        if not nazwa:
            return {"skonfigurowany": False, "jest": False, "peery": [], "problemy": [], "tekst": "nie jest używany na tym serwerze", "poziom": "ok"}
        try:
            dane = self.odczyt(nazwa)
        except BladZrodla as blad:
            return {"skonfigurowany": True, "jest": False, "dostepny": False, "powod": str(blad), "peery": [], "problemy": [str(blad)], "tekst": "nie udało się odczytać stanu", "poziom": "uwaga"}
        if dane is None:
            return {
                "skonfigurowany": True, "jest": False, "interfejs": nazwa, "peery": [],
                "problemy": [f"Tunel {nazwa} nie działa: interfejsu nie ma w systemie."], "tekst": "nie działa (brak interfejsu)", "poziom": "krytyczne",
            }
        teraz = self.teraz()
        progi = self.ustawienia.progi["wg_uzgodnienie_s"]
        peery = []
        for peer in dane["peery"]:
            nazwa_peera_ = nazwa_peera(self.ustawienia, peer["adresy_dozwolone"])
            sekundy = peer["ostatnie_uzgodnienie_s"]
            wiek = None if sekundy is None else max(teraz - sekundy, 0.0)
            peery.append({
                "nazwa": nazwa_peera_, "adres": _adres_ipv4(peer["adresy_dozwolone"]), "uzgodnienie": iso(sekundy), "wiek_s": None if wiek is None else int(wiek),
                "stan": _stan_uzgodnienia(wiek, progi),
            })
        peery.sort(key=lambda p: (p["nazwa"] is None, p["nazwa"] or ""))
        problemy: list[str] = []
        krotkie: list[str] = []
        poziom = "ok"
        znane = {p["nazwa"]: p for p in peery}
        for serwer in self.serwery_oczekiwane():
            peer = znane.get(serwer)
            if peer is None:
                problemy.append(f"W tunelu {nazwa} brakuje połączenia z serwerem {serwer}.")
                krotkie.append(f"brakuje połączenia z {serwer}")
                poziom = "krytyczne"
            elif peer["stan"] != "ok":
                opis = "nie było jeszcze uzgodnienia" if peer["wiek_s"] is None else f"ostatnie uzgodnienie było {czas_trwania(peer['wiek_s'])} temu"
                problemy.append(f"Tunel {nazwa}: połączenie z serwerem {serwer} nie działa ({opis}).")
                krotkie.append(f"nie działa połączenie z {serwer} ({opis})")
                if peer["stan"] == "brak":
                    poziom = "krytyczne"
                elif poziom == "ok":
                    poziom = "uwaga"
        return {"skonfigurowany": True, "jest": True, "interfejs": nazwa, "port": dane["port"], "peery": peery, "problemy": problemy, "tekst": "; ".join(krotkie) or "działa", "poziom": poziom}

    def komputer(self) -> dict[str, Any] | None:
        """Czy komputer właściciela odpowiada na SSH w tunelu; None, gdy ustawienia nie znają takiego węzła."""
        adres = self.adres_peera(NAZWA_KOMPUTERA)
        if adres is None:
            return None
        return {"adres": adres, "ssh_odpowiada": self.polaczenie(adres, PORT_SSH_KOMPUTERA, LIMIT_POLACZENIA_KOMPUTERA_S)}

    # --- ponowne uruchomienie -----------------------------------------------------------------------

    def _czekaj_na_interfejs(self, nazwa: str, limit_s: int) -> tuple[bool, str | None]:
        """Czy interfejs się pojawił w limicie czasu oraz opis ostatniego błędu odczytu (None, gdy odczyt się udawał, a interfejsu brak)."""
        powod = None
        for _ in range(limit_s):
            try:
                if self.odczyt(nazwa) is not None:
                    return True, None
                powod = None
            except BladZrodla as blad:
                powod = str(blad)
            self.spij(1.0)
        return False, powod

    def _lacznosc(self, nazwa: str, serwery: list[str], limit_s: int) -> dict[str, float]:
        """Czeka, aż każdy drugi serwer odpowie na ping przez tunel i będzie miał uzgodnienie nie starsze niż próg ostrzeżenia.

        Zwraca wiek uzgodnienia każdego serwera (puste, gdy łączność nie wróciła w limicie czasu).
        """
        prog = self.ustawienia.progi["wg_uzgodnienie_s"][0]
        odpowiedzialy: set[str] = set()
        for _ in range(limit_s):
            for serwer in serwery:
                adres = self.adres_peera(serwer)
                if adres is not None and self.wykonawca(["ping", "-c", "1", "-W", "1", adres], LIMIT_POLECENIA_S)[0] == 0:
                    odpowiedzialy.add(serwer)
            try:
                dane = self.odczyt(nazwa)
            except BladZrodla:
                dane = None
            if dane is not None and odpowiedzialy >= set(serwery):
                teraz = self.teraz()
                wiek = {}
                for peer in dane["peery"]:
                    n = nazwa_peera(self.ustawienia, peer["adresy_dozwolone"])
                    if n in serwery and peer["ostatnie_uzgodnienie_s"] is not None:
                        wiek[n] = max(teraz - peer["ostatnie_uzgodnienie_s"], 0.0)
                if len(wiek) == len(serwery) and all(w <= prog for w in wiek.values()):
                    return wiek
            self.spij(1.0)
        return {}

    def _przeladuj_siec(self) -> None:
        kod, wynik = self.wykonawca(["networkctl", "reload"], LIMIT_POLECENIA_S)
        if kod != 0:
            raise BladTunelu(f"Nie udało się przeładować ustawień sieci (networkctl reload: {skroc_wynik(wynik) or f'kod {kod}'}).")

    def _przeladuj_po_usunieciu(self, nazwa: str) -> None:
        """Drugie przeładowanie sieci po usunięciu interfejsu: jedno ponowienie, a przy dalszym błędzie jasny komunikat, że interfejsu nie ma."""
        try:
            self._przeladuj_siec()
            return
        except BladTunelu:
            self.spij(1.0)
        try:
            self._przeladuj_siec()
        except BladTunelu as blad:
            raise BladTunelu(
                f"Interfejs {nazwa} został usunięty, a sieć nie wczytała go z powrotem: {blad} Tunel nie działa, dopóki sieć nie wczyta ustawień. "
                "Uruchom ponowne uruchomienie tunelu jeszcze raz; jeśli znów się nie uda, sprawdź usługę systemd-networkd na tym serwerze.",
            ) from blad

    def uruchom_ponownie(self) -> dict[str, Any]:
        """Przeładowuje ustawienia sieci, a gdy to nie wystarcza — usuwa interfejs tunelu i tworzy go od nowa.

        Nie restartuje systemd-networkd (na danaco-nexus to zerwałoby kartę publiczną); sprawdza łączność z drugim serwerem.
        """
        nazwa = self.interfejs
        if not nazwa:
            raise BladTunelu("Na tym serwerze nie skonfigurowano tunelu prywatnego.")
        serwery = self.serwery_oczekiwane()
        sposob = "przeładowanie ustawień sieci"
        self._przeladuj_siec()
        wiek: dict[str, float] = {}
        if self._czekaj_na_interfejs(nazwa, CZEKANIE_NA_INTERFEJS_S)[0]:
            wiek = self._lacznosc(nazwa, serwery, CZEKANIE_NA_UZGODNIENIE_S)
        if serwery and not wiek:
            kod, wynik = self.wykonawca(["ip", "link", "del", nazwa], LIMIT_POLECENIA_S)
            sposob = "usunięcie i ponowne utworzenie interfejsu"
            if kod != 0 and self._czekaj_na_interfejs(nazwa, 1)[0]:
                raise BladTunelu(f"Nie udało się usunąć interfejsu {nazwa}, żeby utworzyć go od nowa ({skroc_wynik(wynik) or f'kod {kod}'}).")
            self._przeladuj_po_usunieciu(nazwa)
            if self._czekaj_na_interfejs(nazwa, CZEKANIE_NA_INTERFEJS_S)[0]:
                wiek = self._lacznosc(nazwa, serwery, CZEKANIE_PO_USUNIECIU_S)
        jest, powod = self._czekaj_na_interfejs(nazwa, 1)
        if not jest:
            raise BladTunelu(f"Tunel {nazwa} nie wrócił: interfejsu nadal nie ma w systemie{f' ({powod})' if powod else ''}.")
        if serwery and not wiek:
            raise BladTunelu(
                f"Interfejs {nazwa} działa, ale nie ma uzgodnienia z serwerem {', '.join(serwery)}. Sprawdź, czy ten serwer działa i czy jego tunel jest włączony.",
            )
        return {"sposob": sposob, "serwery": serwery, "uzgodnienie_s": {n: int(w) for n, w in wiek.items()}}


def _port_otwarty(adres: str, port: int, limit_s: float) -> bool:
    try:
        with socket.create_connection((adres, port), timeout=limit_s):
            return True
    except OSError:
        return False
