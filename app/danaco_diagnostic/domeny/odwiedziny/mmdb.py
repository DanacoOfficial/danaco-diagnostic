"""Czytnik plików MMDB (format MaxMind DB 2.x, z jakiego korzysta DB-IP Lite) na bibliotece standardowej.

Plik jest mapowany w pamięci, a wyszukiwanie to zwykłe przejście po drzewie bitów adresu, więc baza o rozmiarze
setek megabajtów nie zajmuje pamięci procesu. Specyfikacja formatu: https://maxmind.github.io/MaxMind-DB/
"""

import ipaddress
import mmap
import struct
from pathlib import Path
from typing import Any

ZNACZNIK_METADANYCH = b"\xab\xcd\xefMaxMind.com"
MAKS_ROZMIAR_METADANYCH_B = 128 * 1024
ODSTEP_SEKCJI_DANYCH_B = 16
DOZWOLONE_ROZMIARY_REKORDU = (24, 28, 32)
MAKS_GLEBOKOSC_DANYCH = 16


class BladBazy(Exception):
    """Plik nie jest poprawną bazą MMDB albo jest uszkodzony."""


class Dekoder:
    """Dekoduje sekcję danych: wartości proste, tablice, mapy i wskaźniki."""

    def __init__(self, bufor: Any, poczatek: int) -> None:
        self._bufor = bufor
        self._poczatek = poczatek

    def dekoduj(self, przesuniecie: int, glebokosc: int = 0) -> tuple[Any, int]:
        if glebokosc > MAKS_GLEBOKOSC_DANYCH:
            raise BladBazy("Zbyt głęboko zagnieżdżone dane w bazie.")
        try:
            return self._dekoduj(przesuniecie, glebokosc)
        except (IndexError, TypeError, struct.error, UnicodeDecodeError) as blad:
            raise BladBazy("Uszkodzona sekcja danych bazy.") from blad

    def _dekoduj(self, przesuniecie: int, glebokosc: int) -> tuple[Any, int]:
        bufor = self._bufor
        bajt = bufor[przesuniecie]
        przesuniecie += 1
        typ = bajt >> 5
        if typ == 1:
            wskaznik, przesuniecie = self._wskaznik(bajt, przesuniecie)
            wartosc, _ = self.dekoduj(self._poczatek + wskaznik, glebokosc + 1)
            return wartosc, przesuniecie
        if typ == 0:
            typ = bufor[przesuniecie] + 7
            przesuniecie += 1
        rozmiar = bajt & 0x1F
        if rozmiar == 29:
            rozmiar = 29 + bufor[przesuniecie]
            przesuniecie += 1
        elif rozmiar == 30:
            rozmiar = 285 + int.from_bytes(bufor[przesuniecie:przesuniecie + 2], "big")
            przesuniecie += 2
        elif rozmiar == 31:
            rozmiar = 65821 + int.from_bytes(bufor[przesuniecie:przesuniecie + 3], "big")
            przesuniecie += 3
        if typ == 7:
            mapa: dict[str, Any] = {}
            for _ in range(rozmiar):
                klucz, przesuniecie = self.dekoduj(przesuniecie, glebokosc + 1)
                if not isinstance(klucz, str):
                    # Format dopuszcza tylko tekstowe klucze map; mapa albo tablica jako klucz to uszkodzony plik, nie wyjątek typu.
                    raise BladBazy("Klucz mapy w bazie nie jest tekstem.")
                mapa[klucz], przesuniecie = self.dekoduj(przesuniecie, glebokosc + 1)
            return mapa, przesuniecie
        if typ == 11:
            tablica = []
            for _ in range(rozmiar):
                element, przesuniecie = self.dekoduj(przesuniecie, glebokosc + 1)
                tablica.append(element)
            return tablica, przesuniecie
        if typ == 14:
            return bool(rozmiar), przesuniecie
        koniec = przesuniecie + rozmiar
        surowe = bytes(bufor[przesuniecie:koniec])
        if len(surowe) != rozmiar:
            raise BladBazy("Obcięta sekcja danych bazy.")
        if typ == 2:
            return surowe.decode("utf-8"), koniec
        if typ == 3:
            return struct.unpack(">d", surowe)[0], koniec
        if typ == 15:
            return struct.unpack(">f", surowe)[0], koniec
        if typ in (5, 6, 9, 10):
            return int.from_bytes(surowe, "big"), koniec
        if typ == 8:
            return int.from_bytes(surowe, "big", signed=len(surowe) == 4), koniec
        if typ == 4:
            return surowe, koniec
        raise BladBazy(f"Nieznany typ danych bazy: {typ}.")

    def _wskaznik(self, bajt: int, przesuniecie: int) -> tuple[int, int]:
        rozmiar_wskaznika = (bajt >> 3) & 3
        wartosc_poczatkowa = bajt & 7
        bajty_wskaznika = rozmiar_wskaznika + 1
        surowe = int.from_bytes(self._bufor[przesuniecie:przesuniecie + bajty_wskaznika], "big")
        koniec = przesuniecie + bajty_wskaznika
        if rozmiar_wskaznika == 0:
            return (wartosc_poczatkowa << 8) | surowe, koniec
        if rozmiar_wskaznika == 1:
            return ((wartosc_poczatkowa << 16) | surowe) + 2048, koniec
        if rozmiar_wskaznika == 2:
            return ((wartosc_poczatkowa << 24) | surowe) + 526336, koniec
        return surowe, koniec


class BazaMmdb:
    """Otwarta baza MMDB; `szukaj` zwraca rekord dla adresu IPv4 albo IPv6 (albo None, gdy adresu nie ma w bazie)."""

    def __init__(self, sciezka: Path) -> None:
        self.sciezka = sciezka
        with sciezka.open("rb") as plik:
            try:
                self._bufor = mmap.mmap(plik.fileno(), 0, access=mmap.ACCESS_READ)
            except ValueError as blad:
                raise BladBazy("Plik bazy jest pusty.") from blad
        try:
            self._wczytaj_metadane()
        except BaseException:
            self._bufor.close()
            raise

    def zamknij(self) -> None:
        self._bufor.close()

    def _wczytaj_metadane(self) -> None:
        indeks = self._bufor.rfind(ZNACZNIK_METADANYCH, max(0, len(self._bufor) - MAKS_ROZMIAR_METADANYCH_B))
        if indeks < 0:
            raise BladBazy("To nie jest baza MMDB (brak znacznika metadanych).")
        metadane, _ = Dekoder(self._bufor, indeks + len(ZNACZNIK_METADANYCH)).dekoduj(indeks + len(ZNACZNIK_METADANYCH))
        if not isinstance(metadane, dict):
            raise BladBazy("Metadane bazy mają niepoprawny kształt.")
        try:
            self.liczba_wezlow = int(metadane["node_count"])
            self.rozmiar_rekordu = int(metadane["record_size"])
            self.wersja_ip = int(metadane["ip_version"])
            self.typ = str(metadane["database_type"])
            self.zbudowano = int(metadane["build_epoch"])
            wersja_formatu = int(metadane["binary_format_major_version"])
        except (KeyError, TypeError, ValueError) as blad:
            raise BladBazy("Brakuje wymaganych pól w metadanych bazy.") from blad
        if wersja_formatu != 2 or self.rozmiar_rekordu not in DOZWOLONE_ROZMIARY_REKORDU or self.wersja_ip not in (4, 6):
            raise BladBazy("Nieobsługiwana wersja albo rozmiar rekordu bazy.")
        self._bajtow_wezla = self.rozmiar_rekordu // 4
        self._rozmiar_drzewa = self.liczba_wezlow * self._bajtow_wezla
        poczatek_danych = self._rozmiar_drzewa + ODSTEP_SEKCJI_DANYCH_B
        if poczatek_danych > indeks:
            raise BladBazy("Drzewo wyszukiwania wychodzi poza plik bazy.")
        self._dekoder = Dekoder(self._bufor, poczatek_danych)
        self._poczatek_ipv4 = self._wezel_poczatkowy_ipv4()

    def _rekord_drzewa(self, wezel: int, bit: int) -> int:
        baza = wezel * self._bajtow_wezla
        b = self._bufor
        if self.rozmiar_rekordu == 24:
            przesuniecie = baza + bit * 3
            return int.from_bytes(b[przesuniecie:przesuniecie + 3], "big")
        if self.rozmiar_rekordu == 28:
            srodkowy = b[baza + 3]
            if bit == 0:
                return ((srodkowy & 0xF0) << 20) | int.from_bytes(b[baza:baza + 3], "big")
            return ((srodkowy & 0x0F) << 24) | int.from_bytes(b[baza + 4:baza + 7], "big")
        przesuniecie = baza + bit * 4
        return int.from_bytes(b[przesuniecie:przesuniecie + 4], "big")

    def _wezel_poczatkowy_ipv4(self) -> int:
        """W bazie IPv6 adresy IPv4 leżą pod ::/96, więc wyszukiwanie IPv4 zaczyna się po 96 zerowych bitach."""
        if self.wersja_ip == 4:
            return 0
        wezel = 0
        for _ in range(96):
            if wezel >= self.liczba_wezlow:
                break
            wezel = self._rekord_drzewa(wezel, 0)
        return wezel

    def szukaj(self, adres: str) -> dict[str, Any] | None:
        try:
            ip = ipaddress.ip_address(adres)
        except ValueError:
            return None
        if ip.version == 6 and self.wersja_ip == 4:
            return None
        if ip.version == 6 and ip.ipv4_mapped is not None:
            ip = ip.ipv4_mapped
        bity = int(ip)
        liczba_bitow = 32 if ip.version == 4 else 128
        wezel = self._poczatek_ipv4 if ip.version == 4 else 0
        for numer in range(liczba_bitow):
            if wezel >= self.liczba_wezlow:
                break
            wezel = self._rekord_drzewa(wezel, (bity >> (liczba_bitow - 1 - numer)) & 1)
        if wezel == self.liczba_wezlow:
            return None
        if wezel < self.liczba_wezlow:
            raise BladBazy("Drzewo wyszukiwania bazy jest uszkodzone.")
        przesuniecie = (wezel - self.liczba_wezlow) + self._rozmiar_drzewa
        rekord, _ = self._dekoder.dekoduj(przesuniecie)
        return rekord if isinstance(rekord, dict) else None

