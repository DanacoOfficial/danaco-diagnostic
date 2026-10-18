"""Zapytania DNS do publicznych resolwerów (rekordy A, AAAA i MX) wprost przez UDP, z powtórzeniem przez TCP przy ucięciu odpowiedzi.

Sprawdzanie stron ma widzieć adresy tak, jak widzą je klienci z internetu, więc nie używa lokalnego resolwera ani pliku
`/etc/hosts`. Odpowiedzi są podręcznie przechowywane przez krótki czas, żeby cykl sprawdzania nie odpytywał resolwera
o te same nazwy wielokrotnie.
"""

import ipaddress
import random
import socket
import struct
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

TYP_A = 1
TYP_MX = 15
TYP_AAAA = 28
TYPY = {"A": TYP_A, "MX": TYP_MX, "AAAA": TYP_AAAA}
KLASA_IN = 1
KOD_BRAKU_NAZWY = 3
MAKS_DLUGOSC_ODPOWIEDZI = 4096
WAZNOSC_PODRECZNA_S = 60.0
MAKS_SKOKOW_WSKAZNIKA = 20


class BladDns(Exception):
    """Żaden resolwer nie odpowiedział poprawnie; komunikat po polsku."""


@dataclass(frozen=True)
class RekordMx:
    priorytet: int
    host: str


def _zakoduj_nazwe(nazwa: str) -> bytes:
    wynik = b""
    for etykieta in nazwa.rstrip(".").split("."):
        try:
            kodowana = etykieta.encode("idna")
        except UnicodeError as blad:
            # Etykieta ponad 63 znaki albo nie do zakodowania: nazwa z konfiguracji Caddy nie może przerwać całego cyklu sprawdzania.
            raise BladDns(f"Nazwa „{nazwa[:80]}” jest niepoprawna.") from blad
        if not 0 < len(kodowana) <= 63:
            raise BladDns(f"Nazwa „{nazwa}” jest niepoprawna.")
        wynik += bytes([len(kodowana)]) + kodowana
    return wynik + b"\x00"


def _zapytanie(nazwa: str, typ: int, identyfikator: int) -> bytes:
    return struct.pack(">HHHHHH", identyfikator, 0x0100, 1, 0, 0, 0) + _zakoduj_nazwe(nazwa) + struct.pack(">HH", typ, KLASA_IN)


def _odczytaj_nazwe(dane: bytes, pozycja: int) -> tuple[str, int]:
    """Nazwa z możliwymi wskaźnikami kompresji; zwraca ją i pozycję za jej zapisem w miejscu odczytu."""
    etykiety: list[str] = []
    koniec: int | None = None
    skoki = 0
    while True:
        if pozycja >= len(dane):
            raise BladDns("Odpowiedź DNS jest ucięta.")
        dlugosc = dane[pozycja]
        if dlugosc & 0xC0 == 0xC0:
            if pozycja + 1 >= len(dane):
                raise BladDns("Odpowiedź DNS jest ucięta.")
            if koniec is None:
                koniec = pozycja + 2
            pozycja = ((dlugosc & 0x3F) << 8) | dane[pozycja + 1]
            skoki += 1
            if skoki > MAKS_SKOKOW_WSKAZNIKA:
                raise BladDns("Odpowiedź DNS ma pętlę we wskaźnikach nazw.")
            continue
        pozycja += 1
        if dlugosc == 0:
            return ".".join(etykiety), pozycja if koniec is None else koniec
        etykiety.append(dane[pozycja:pozycja + dlugosc].decode("ascii", errors="replace"))
        pozycja += dlugosc


def _rozbierz_odpowiedz(dane: bytes, identyfikator: int, typ: int) -> tuple[list[str | RekordMx], bool]:
    """Rekordy żądanego typu z odpowiedzi i znacznik ucięcia (TC)."""
    if len(dane) < 12:
        raise BladDns("Odpowiedź DNS jest zbyt krótka.")
    id_odp, flagi, pytania, odpowiedzi, _, _ = struct.unpack(">HHHHHH", dane[:12])
    if id_odp != identyfikator:
        raise BladDns("Odpowiedź DNS nie pasuje do zapytania.")
    ucieta = bool(flagi & 0x0200)
    kod = flagi & 0x000F
    if kod not in (0, KOD_BRAKU_NAZWY):
        raise BladDns(f"Resolwer odpowiedział błędem (kod {kod}).")
    pozycja = 12
    for _ in range(pytania):
        _, pozycja = _odczytaj_nazwe(dane, pozycja)
        pozycja += 4
    rekordy: list[str | RekordMx] = []
    for _ in range(odpowiedzi):
        _, pozycja = _odczytaj_nazwe(dane, pozycja)
        if pozycja + 10 > len(dane):
            raise BladDns("Odpowiedź DNS jest ucięta.")
        typ_rekordu, klasa, _, dlugosc = struct.unpack(">HHIH", dane[pozycja:pozycja + 10])
        pozycja += 10
        dane_rekordu = dane[pozycja:pozycja + dlugosc]
        if klasa == KLASA_IN and typ_rekordu == typ:
            if typ == TYP_A and dlugosc == 4:
                rekordy.append(str(ipaddress.IPv4Address(dane_rekordu)))
            elif typ == TYP_AAAA and dlugosc == 16:
                rekordy.append(str(ipaddress.IPv6Address(dane_rekordu)))
            elif typ == TYP_MX and dlugosc > 2:
                host, _ = _odczytaj_nazwe(dane, pozycja + 2)
                rekordy.append(RekordMx(struct.unpack(">H", dane_rekordu[:2])[0], host.lower()))
        pozycja += dlugosc
    return rekordy, ucieta


def _przez_udp(resolwer: str, tresc: bytes, czas_s: float, port: int) -> bytes:
    rodzina = socket.AF_INET6 if ":" in resolwer else socket.AF_INET
    with socket.socket(rodzina, socket.SOCK_DGRAM) as gniazdo:
        gniazdo.settimeout(czas_s)
        # `connect` na gnieździe UDP sprawia, że jądro przekazuje tylko datagramy od adresu i portu resolwera: odpowiedź podrobiona z innego
        # adresu nie wyprzedzi prawdziwej (samo 16-bitowe losowe ID w `_rozbierz_odpowiedz` to za mało).
        gniazdo.connect((resolwer, port))
        gniazdo.send(tresc)
        return gniazdo.recv(MAKS_DLUGOSC_ODPOWIEDZI)


def _przez_tcp(resolwer: str, tresc: bytes, czas_s: float, port: int) -> bytes:
    with socket.create_connection((resolwer, port), timeout=czas_s) as gniazdo:
        gniazdo.sendall(struct.pack(">H", len(tresc)) + tresc)
        naglowek = _odbierz(gniazdo, 2)
        return _odbierz(gniazdo, struct.unpack(">H", naglowek)[0])


def _odbierz(gniazdo: socket.socket, ile: int) -> bytes:
    dane = b""
    while len(dane) < ile:
        czesc = gniazdo.recv(ile - len(dane))
        if not czesc:
            raise BladDns("Resolwer zamknął połączenie w trakcie odpowiedzi.")
        dane += czesc
    return dane


class Resolwer:
    def __init__(self, resolwery: tuple[str, ...], czas_s: float = 3.0, zegar: Callable[[], float] = time.monotonic, port: int = 53) -> None:
        self.resolwery = resolwery
        self.czas_s = czas_s
        self.port = port
        self._zegar = zegar
        self._blokada = threading.Lock()
        self._podreczna: dict[tuple[str, str], tuple[float, list[str | RekordMx]]] = {}

    def rozwiaz(self, nazwa: str, typ: str) -> list[str | RekordMx]:
        """Rekordy podanego typu (A, AAAA, MX); pusta lista, gdy nazwa nie istnieje albo nie ma rekordu tego typu."""
        klucz = (nazwa.lower().rstrip("."), typ)
        with self._blokada:
            wpis = self._podreczna.get(klucz)
            if wpis is not None and self._zegar() - wpis[0] < WAZNOSC_PODRECZNA_S:
                return list(wpis[1])
        rekordy = self._zapytaj(klucz[0], TYPY[typ])
        with self._blokada:
            teraz = self._zegar()
            self._podreczna[klucz] = (teraz, rekordy)
            # Wpis starszy niż ważność pamięci podręcznej nigdy nie zostanie użyty, a bez usuwania pamięć rosłaby o każdą nową parę (nazwa, typ).
            for stary_klucz in [k for k, (zapisano, _) in self._podreczna.items() if teraz - zapisano >= WAZNOSC_PODRECZNA_S]:
                del self._podreczna[stary_klucz]
        return list(rekordy)

    def _zapytaj(self, nazwa: str, typ: int) -> list[str | RekordMx]:
        ostatni: Exception | None = None
        for resolwer in self.resolwery:
            identyfikator = random.SystemRandom().randrange(65536)
            tresc = _zapytanie(nazwa, typ, identyfikator)
            try:
                odpowiedz = _przez_udp(resolwer, tresc, self.czas_s, self.port)
                rekordy, ucieta = _rozbierz_odpowiedz(odpowiedz, identyfikator, typ)
                if ucieta:
                    rekordy, _ = _rozbierz_odpowiedz(_przez_tcp(resolwer, tresc, self.czas_s, self.port), identyfikator, typ)
                return rekordy
            except (OSError, BladDns) as blad:
                ostatni = blad
        raise BladDns(f"Żaden resolwer DNS nie odpowiedział na zapytanie o {nazwa} ({ostatni}).")
