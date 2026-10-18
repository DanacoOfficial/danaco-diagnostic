"""Lokalizacja adresów IP z baz DB-IP Lite (miasto i dostawca/ASN) oraz ich miesięczna aktualizacja.

Bazy (MMDB) leżą w katalogu `geo/` obok danych odwiedzin. Nowy plik jest pobierany do pliku tymczasowego, sprawdzany
(rozpakowanie, metadane, adresy kontrolne) i dopiero wtedy podmieniany, więc przy błędzie zostaje poprzednia baza.
Licencja DB-IP Lite (CC BY 4.0) wymaga podpisu „IP geolocation by DB-IP” z odnośnikiem https://db-ip.com na stronie.
"""

import contextlib
import json
import os
import time
import urllib.error
import urllib.request
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

from ...dziennik import dziennik
from .mmdb import BazaMmdb, BladBazy

ADRES_POBIERANIA = "https://download.db-ip.com/free/dbip-{rodzaj}-lite-{miesiac}.mmdb.gz"
PLIKI = {"miasto": "dbip-city-lite.mmdb", "asn": "dbip-asn-lite.mmdb"}
RODZAJE_W_ADRESIE = {"miasto": "city", "asn": "asn"}
PREFIKSY_TYPU = {"miasto": "DBIP-City", "asn": "DBIP-ASN"}
PLIK_STANU = "geo-stan.json"
LIMIT_POLACZENIA_S = 60
LIMIT_CALEGO_POBRANIA_S = 15 * 60
MAKS_POBRANE_B = 400 * 1024 * 1024
MAKS_ROZPAKOWANE_B = 2 * 1024 * 1024 * 1024
KAWALEK_B = 1024 * 1024
PRZERWA_PO_BLEDZIE_S = 6 * 3600
ADRESY_KONTROLNE = {"miasto": ("8.8.8.8", "US"), "asn": ("8.8.8.8", 15169)}
POJEMNOSC_PODRECZNEJ = 50000
# Serwer plików DB-IP (Cloudflare) odrzuca kodem 403 żądania z domyślnym nagłówkiem „Python-urllib”.
NAGLOWEK_PROGRAMU = "danaco-diagnostic"


@dataclass(frozen=True)
class Lokalizacja:
    kraj: str
    miasto: str
    asn: int | None
    firma: str


class BladPobierania(Exception):
    """Nie udało się pobrać albo sprawdzić nowej bazy; poprzednia zostaje bez zmian."""

    def __init__(self, komunikat: str, brak_pliku: bool = False) -> None:
        super().__init__(komunikat)
        self.brak_pliku = brak_pliku


def _nazwa(rekord: dict[str, Any] | None, *sciezka: str) -> str:
    wartosc: Any = rekord
    for klucz in sciezka:
        wartosc = wartosc.get(klucz) if isinstance(wartosc, dict) else None
    return wartosc if isinstance(wartosc, str) else ""


class Geolokalizacja:
    """Wyszukiwanie kraju, miasta i dostawcy dla adresu IP; bez baz zwraca None."""

    def __init__(self, katalog: Path) -> None:
        self.katalog = katalog
        self._bazy: dict[str, BazaMmdb] = {}
        self._podpisy: dict[str, tuple[int, int]] = {}
        self.otworz()

    @property
    def dostepna(self) -> bool:
        return "miasto" in self._bazy

    def otworz(self) -> None:
        """Otwiera bazy z dysku; ponowne wywołanie po podmianie pliku wczytuje nową wersję."""
        zmieniono = False
        for rodzaj, nazwa in PLIKI.items():
            sciezka = self.katalog / nazwa
            try:
                stan = sciezka.stat()
            except OSError:
                if self._bazy.pop(rodzaj, None) is not None:
                    zmieniono = True
                continue
            podpis = (stan.st_mtime_ns, stan.st_size)
            if self._podpisy.get(rodzaj) == podpis and rodzaj in self._bazy:
                continue
            try:
                baza = BazaMmdb(sciezka)
            except (OSError, BladBazy) as blad:
                dziennik.blad_zrodla(f"geolokalizacja-{rodzaj}", blad)
                continue
            poprzednia = self._bazy.get(rodzaj)
            self._bazy[rodzaj] = baza
            self._podpisy[rodzaj] = podpis
            if poprzednia is not None:
                poprzednia.zamknij()
            zmieniono = True
        if zmieniono:
            self._szukaj_podreczne.cache_clear()

    def zamknij(self) -> None:
        for baza in self._bazy.values():
            baza.zamknij()
        self._bazy.clear()
        self._szukaj_podreczne.cache_clear()

    def szukaj(self, ip: str) -> Lokalizacja | None:
        return self._szukaj_podreczne(ip)

    @lru_cache(maxsize=POJEMNOSC_PODRECZNEJ)  # noqa: B019 — instancja żyje tyle co usługa
    def _szukaj_podreczne(self, ip: str) -> Lokalizacja | None:
        miasto = self._bazy.get("miasto")
        asn = self._bazy.get("asn")
        if miasto is None and asn is None:
            return None
        try:
            rekord_miasta = miasto.szukaj(ip) if miasto is not None else None
            rekord_asn = asn.szukaj(ip) if asn is not None else None
        except BladBazy as blad:
            # Uszkodzony fragment pliku dotyczy tylko części adresów; wyjątek zatrzymałby zbieranie na tym samym wpisie w każdym przebiegu.
            dziennik.blad_zrodla("geolokalizacja-szukaj", blad)
            return None
        if rekord_miasta is None and rekord_asn is None:
            return Lokalizacja("", "", None, "")
        numer = rekord_asn.get("autonomous_system_number") if rekord_asn else None
        return Lokalizacja(
            _nazwa(rekord_miasta, "country", "iso_code"),
            _nazwa(rekord_miasta, "city", "names", "en"),
            numer if isinstance(numer, int) else None,
            _nazwa(rekord_asn, "autonomous_system_organization"),
        )


def miesiac(teraz: float) -> str:
    return datetime.fromtimestamp(teraz, UTC).strftime("%Y-%m")


def poprzedni_miesiac(tekst: str) -> str:
    rok, mies = (int(x) for x in tekst.split("-"))
    return f"{rok - 1}-12" if mies == 1 else f"{rok}-{mies - 1:02d}"


def _sprawdz_baze(rodzaj: str, sciezka: Path) -> None:
    """Otwiera pobrany plik i sprawdza typ bazy oraz adres kontrolny. Każdy błąd — także taki, którego dekoder nie przewidział w pliku
    z internetu — jest `BladPobierania`: `aktualizuj()` zapisuje go w stanie i odczekuje `PRZERWA_PO_BLEDZIE_S`, zamiast pobierać
    setki megabajtów w każdym obiegu pętli."""
    try:
        _sprawdz_otwierajac(rodzaj, sciezka)
    except BladPobierania:
        raise
    # Granica: nieprzewidziany błąd w pliku pobranym z internetu to nieudane sprawdzenie, nie awaria pętli pobierania.
    except Exception as blad:
        raise BladPobierania(f"Pobrana baza ({rodzaj}) nie przeszła sprawdzenia: {blad}") from blad


def _sprawdz_otwierajac(rodzaj: str, sciezka: Path) -> None:
    try:
        baza = BazaMmdb(sciezka)
    except (OSError, BladBazy) as blad:
        raise BladPobierania(f"Pobrana baza ({rodzaj}) jest uszkodzona: {blad}") from blad
    try:
        if not baza.typ.startswith(PREFIKSY_TYPU[rodzaj]):
            raise BladPobierania(f"Pobrany plik ma nieoczekiwany typ bazy: {baza.typ}.")
        adres, oczekiwane = ADRESY_KONTROLNE[rodzaj]
        try:
            rekord = baza.szukaj(adres)
        except BladBazy as blad:
            raise BladPobierania(f"Pobrana baza ({rodzaj}) nie przeszła wyszukiwania kontrolnego: {blad}") from blad
        wartosc = _nazwa(rekord, "country", "iso_code") if rodzaj == "miasto" else (rekord or {}).get("autonomous_system_number")
        if wartosc != oczekiwane:
            raise BladPobierania(f"Pobrana baza ({rodzaj}) daje błędny wynik kontrolny dla {adres}.")
    finally:
        baza.zamknij()


def otworz_adres(adres: str, timeout: float) -> Any:
    return urllib.request.urlopen(urllib.request.Request(adres, headers={"User-Agent": NAGLOWEK_PROGRAMU}), timeout=timeout)


def pobierz_baze(adres: str, cel: Path, otworz: Any = otworz_adres, limit_s: float = LIMIT_CALEGO_POBRANIA_S, zegar: Callable[[], float] = time.monotonic) -> None:
    """Pobiera i rozpakowuje plik `.mmdb.gz` do `cel` (nadpisuje); kontrola poprawności pliku jest osobno.

    Limit czasu połączenia dotyczy pojedynczego odczytu z gniazda, więc serwer podający bajt na kilkadziesiąt sekund
    nigdy by go nie przekroczył; dlatego całe pobranie ma osobny limit sprawdzany po każdym odczycie.
    """
    start = zegar()
    try:
        with otworz(adres, timeout=LIMIT_POLACZENIA_S) as odpowiedz, cel.open("wb") as wyjscie:
            rozpakowanie = zlib.decompressobj(16 + zlib.MAX_WBITS)
            pobrano = rozpakowano = 0
            while kawalek := odpowiedz.read1(KAWALEK_B):
                if zegar() - start > limit_s:
                    raise BladPobierania(f"Pobieranie bazy trwa dłużej niż dopuszczalne {int(limit_s)} s.")
                pobrano += len(kawalek)
                if pobrano > MAKS_POBRANE_B:
                    raise BladPobierania("Pobierany plik jest większy niż dopuszczalny.")
                # Ograniczenie wyjścia jednej porcji chroni pamięć przed archiwum, które rozpakowuje się wielokrotnie.
                dane = rozpakowanie.decompress(kawalek, KAWALEK_B)
                while True:
                    rozpakowano += len(dane)
                    if rozpakowano > MAKS_ROZPAKOWANE_B:
                        raise BladPobierania("Rozpakowany plik jest większy niż dopuszczalny.")
                    wyjscie.write(dane)
                    if not rozpakowanie.unconsumed_tail:
                        break
                    dane = rozpakowanie.decompress(rozpakowanie.unconsumed_tail, KAWALEK_B)
            reszta = rozpakowanie.flush()
            if rozpakowano + len(reszta) > MAKS_ROZPAKOWANE_B:
                raise BladPobierania("Rozpakowany plik jest większy niż dopuszczalny.")
            wyjscie.write(reszta)
            if not rozpakowanie.eof:
                raise BladPobierania("Pobrany plik jest ucięty (archiwum nie ma końca).")
            wyjscie.flush()
            os.fsync(wyjscie.fileno())
    except urllib.error.HTTPError as blad:
        blad.close()
        raise BladPobierania(f"Serwer bazy odpowiedział kodem {blad.code}.", brak_pliku=blad.code == 404) from blad
    except (OSError, urllib.error.URLError, zlib.error, TimeoutError) as blad:
        raise BladPobierania(f"Nie udało się pobrać bazy: {blad}") from blad


class AktualizacjaGeolokalizacji:
    """Raz na miesiąc pobiera nowe bazy; stan (miesiąc, ostatnia próba, błąd) leży w `geo-stan.json`."""

    def __init__(self, katalog: Path, otworz: Any = otworz_adres, zegar: Any = time.time, limit_pobierania_s: float = LIMIT_CALEGO_POBRANIA_S,
                 zegar_pobierania: Callable[[], float] = time.monotonic) -> None:
        self.katalog = katalog
        self._otworz_adres = otworz
        self._zegar = zegar
        self._limit_pobierania_s = limit_pobierania_s
        self._zegar_pobierania = zegar_pobierania

    def stan(self) -> dict[str, Any]:
        try:
            dane = json.loads((self.katalog / PLIK_STANU).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return dane if isinstance(dane, dict) else {}

    def _zapisz_stan(self, stan: dict[str, Any]) -> None:
        self.katalog.mkdir(parents=True, exist_ok=True)
        sciezka = self.katalog / PLIK_STANU
        tymczasowy = sciezka.with_suffix(".nowy")
        tymczasowy.write_text(json.dumps(stan, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tymczasowy, sciezka)

    def _sa_bazy(self) -> bool:
        return all((self.katalog / nazwa).exists() for nazwa in PLIKI.values())

    def potrzebna(self) -> bool:
        stan = self.stan()
        teraz = self._zegar()
        if self._sa_bazy() and stan.get("miesiac") == miesiac(teraz):
            return False
        return not stan.get("blad") or teraz - float(stan.get("ostatnia_proba") or 0) >= PRZERWA_PO_BLEDZIE_S

    def aktualizuj(self) -> bool:
        """Pobiera bazy bieżącego miesiąca (przy braku baz — także poprzedniego); True po udanej podmianie."""
        if not self.potrzebna():
            return False
        teraz = self._zegar()
        stan = self.stan()
        stan["ostatnia_proba"] = teraz
        biezacy = miesiac(teraz)
        kandydaci = [biezacy] if self._sa_bazy() else [biezacy, poprzedni_miesiac(biezacy)]
        ostatni_blad = "brak"
        self.katalog.mkdir(parents=True, exist_ok=True)
        for kandydat in kandydaci:
            try:
                self._pobierz_miesiac(kandydat)
            except BladPobierania as blad:
                ostatni_blad = str(blad)
                dziennik.blad_zrodla("geolokalizacja-pobieranie", blad)
                if blad.brak_pliku:
                    continue
                break
            stan.update({"miesiac": kandydat, "pobrano": datetime.fromtimestamp(teraz, UTC).isoformat(timespec="seconds"), "blad": None})
            self._zapisz_stan(stan)
            dziennik.info(f"geolokalizacja: bazy DB-IP Lite z miesiąca {kandydat} wdrożone")
            return True
        stan["blad"] = ostatni_blad
        self._zapisz_stan(stan)
        return False

    def _pobierz_miesiac(self, tekst_miesiaca: str) -> None:
        nowe: dict[str, Path] = {}
        try:
            for rodzaj, nazwa in PLIKI.items():
                cel = self.katalog / (nazwa + ".nowy")
                nowe[rodzaj] = cel
                pobierz_baze(ADRES_POBIERANIA.format(rodzaj=RODZAJE_W_ADRESIE[rodzaj], miesiac=tekst_miesiaca), cel, self._otworz_adres,
                             self._limit_pobierania_s, self._zegar_pobierania)
                _sprawdz_baze(rodzaj, cel)
            self._podmien_pliki(nowe)
        finally:
            for cel in nowe.values():
                with contextlib.suppress(OSError):
                    if cel.exists():
                        cel.unlink()

    def _podmien_pliki(self, nowe: dict[str, Path]) -> None:
        """Podmienia oba pliki baz po kolei; poprzednie czekają pod nazwą `.poprzedni`, aż obie podmiany się udadzą.

        Błąd drugiej podmiany zostawiałby bazy z różnych miesięcy (miasto nowe, dostawcy stare), a stan zapisałby jeden miesiąc,
        więc wtedy pierwszy plik wraca do poprzedniej wersji, a błąd jest zwykłym `BladPobierania` (zapis w stanie, przerwa).
        """
        podmienione: list[tuple[Path, Path]] = []
        try:
            for rodzaj, nazwa in PLIKI.items():
                biezacy = self.katalog / nazwa
                kopia = self.katalog / (nazwa + ".poprzedni")
                if biezacy.exists():
                    os.replace(biezacy, kopia)
                    podmienione.append((biezacy, kopia))
                os.replace(nowe[rodzaj], biezacy)
        except OSError as blad:
            for biezacy, kopia in reversed(podmienione):
                with contextlib.suppress(OSError):
                    os.replace(kopia, biezacy)
            raise BladPobierania(f"Nie udało się podmienić pliku bazy: {blad}") from blad
        for _, kopia in podmienione:
            with contextlib.suppress(OSError):
                kopia.unlink()
