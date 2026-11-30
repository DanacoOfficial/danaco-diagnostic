# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Zrzuty ekranu widoków i porównanie piksel po pikselu: wzorzec wyglądu programu przed przebudową interfejsu na komponenty.

Użycie (z katalogu `app`):
  python3 -m tests.screenshots zrob <katalog> [--procesy N] [--widoki FRAGMENT,...] [--warianty NAZWA,...]
  python3 -m tests.screenshots porownaj <katalog-wzorca> <katalog-nowy> [--prog PIKSELI] [--tolerancja KANAL] [--procesy N]
  python3 -m tests.screenshots powtarzalnosc <katalog> [--procesy N]

`zrob` otwiera w Chromium każdy widok i ważny stan programu na serwerze próbnym API w trzech wariantach (jasny i ciemny na
komputerze 1440×900, telefon 390×844) i zapisuje zrzuty całej strony jako `<widok>--<wariant>.png`. Warunki są stałe: ta sama chwila
w stronie i w serwerze próbnym, losowość o stałym ziarnie, wyłączone animacje i kursor, czcionki osadzone w stronie, ten sam stan
serwera próbnego przed każdym zrzutem. Zrzut powtarza się, aż dwa kolejne są identyczne; widok, który nie ustala się, trafia do raportu.
Kod wyjścia: 0 wszystko zrobione i ustalone, 1 błąd widoku albo widok nieustalony, 2 błąd użycia, 3 brak przeglądarki.

`porownaj` zestawia zrzuty o tych samych nazwach, wypisuje różniące się z liczbą różnych pikseli i zapisuje obrazy różnic.
Kod wyjścia: 0 pełna zgodność w granicach progu, 1 różnice albo brakujące zrzuty, 2 błąd użycia.
"""

import argparse
import contextlib
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import zlib
from urllib.parse import quote
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from danaco_diagnostic.page import wygeneruj

from . import config_data
from .sample_state import porzadek_probny, stan_zbiorczy, szczegoly_stron
from .test_page_browser import KOD_BRAK_PRZEGLADARKI, MODULY_NODE, PRZEGLADARKI

KATALOG_APLIKACJI = Path(__file__).resolve().parents[1]
KATALOG_SZABLONU = KATALOG_APLIKACJI / "template"
SZABLON = KATALOG_SZABLONU / "index.html"
SKRYPT_ZRZUTOW = Path(__file__).resolve().parent / "browser" / "screenshots.cjs"
CZAS_STALY = datetime(2026, 10, 8, 10, 0, 0, tzinfo=timezone.utc)
WERSJA_W_STRONIE = "zrzuty"
DOMYSLNE_PROCESY_PRZEGLADARKI = 4
LIMIT_PRZEBIEGU_S = 3600
SERWERY = ("danaco-nexus", "danaco-server")
SERWER_GLOWNY = SERWERY[0]
# Katalogi szablonu z cudzym kodem (edytor, terminal) i aplikacja instalowana: nie zawierają stałych tras programu.
POMIJANE_KATALOGI_SZABLONU = ("editor", "terminal", "app", "resources")
KOD_BLEDU_UZYCIA = 2


class BladZrzutow(Exception):
    """Błąd użycia narzędzia albo danych wejściowych, opisany po polsku dla człowieka."""


# ---------------------------------------------------------------- lista widoków ze źródeł programu

def odczytaj_zrodla_interfejsu(szablon: Path = KATALOG_SZABLONU) -> str:
    """Tekst `index.html` i wszystkich modułów skryptów interfejsu: stałe tras mogą leżeć w którymkolwiek z nich."""
    pliki = [szablon / "index.html"]
    for plik in sorted(szablon.rglob("*")):
        wzgledny = plik.relative_to(szablon).parts
        if plik.suffix in (".js", ".mjs") and wzgledny[0] not in POMIJANE_KATALOGI_SZABLONU:
            pliki.append(plik)
    return "\n".join(p.read_text(encoding="utf-8") for p in pliki if p.is_file())


def wartosci_stalej(zrodlo: str, nazwa: str, wzorzec_elementu: str) -> list[str]:
    """Elementy tablicy `const <nazwa> = [...]` ze źródeł interfejsu, wybrane wzorcem z jedną grupą."""
    dopasowanie = re.search(rf"\bconst\s+{re.escape(nazwa)}\s*=\s*\[(.*?)\n?\];", zrodlo, re.DOTALL)
    if not dopasowanie:
        raise BladZrzutow(f"W źródłach interfejsu nie ma stałej {nazwa}; zaktualizuj odczyt listy widoków w testy/zrzuty_ekranu.py.")
    wartosci = re.findall(wzorzec_elementu, dopasowanie.group(1))
    if not wartosci:
        raise BladZrzutow(f"Stała {nazwa} nie zawiera żadnej wartości w oczekiwanym kształcie.")
    return wartosci


# Trasy ze szczegółami elementów, które istnieją w stanie próbnym (procesy, usługi, zadania, kontenery, maszyny, sesje, alarmy, grupy).
TRASY_SZCZEGOLOW = (
    "pamiec/grupy/" + "sesja%3Asession-12.scope%20%28admin%29",
    "procesy/7002-8002", "procesy/544015-545015", "procesy/7001-8001", "sesje/7101-8101",
    "uslugi/danaco-zapis-kontrola.service", "uslugi/ssh.service", "uslugi/danaco-poczta.service",
    "kontenery/nexus-minio-1", "maszyny/linux-1",
    "zadania/danaco-aio-kopia.timer", "zadania/danaco-nexus-seo-agregaty.timer", "zadania/apt-daily.timer", "zadania/danaco-nie-ma.timer",
    "alarmy/zadanie%3Adanaco-aio-kopia.timer%3Ablad%3Akrytyczny", "alarmy/usluga%3Adanaco-zapis-kontrola.service%3Aostrzezenie",
)
TRASY_STALE_BEZ_SERWERA = (
    "#/profil", "#/strony", "#/dodaj-serwer", "#/pomoc",
    "#/strony/https%3Ae-kancelaria.app", "#/strony/poczta%3Amail.danaco-nexus.pl%3A587", "#/strony/https%3Adanaco-lex.pl", "#/strony/https%3Anie-ma.test",
    "#/poczta", "#/poczta/konto/j", "#/poczta/konto/a", "#/poczta/domena/c", "#/poczta/domena/e",
    "#/poczta/skrzynka/j", "#/poczta/skrzynka/j/i1", "#/poczta/skrzynka/j/i1/m1",
    "#/odwiedziny", "#/odwiedziny/wizyty", "#/odwiedziny/google", "#/odwiedziny/wizyty/danaco-nexus%3A1",
    "#/danaco-config", "#/danaco-config/alarmy", "#/danaco-config/raport", "#/danaco-config/wersje", "#/danaco-config/konfiguracja", "#/danaco-config/historia",
    "#/danaco-config/miejsce/diagnostic%2Fasystent", "#/danaco-config/miejsce/e-kancelaria%2Fasystent-klienta", "#/danaco-config/miejsce/diagnostic%2Fasystent/edycja",
    "#/nie/ma/takiej",
)
TRASY_PLIKOW = (
    "pliki", "pliki/%2Fsrv%2Fdane", "pliki/%2Fsrv%2Fdane?plik=notatki.txt", "pliki/%2Fetc%2Fcaddy?plik=Caddyfile", "pliki/%2Fdanaco-nexus%2Fdanaco-trash",
    "edycja/%2Fetc%2Fhosts", "terminal",
    "konfiguracja", f"konfiguracja/{quote(config_data.PLIK_DOKUMENTACJI, safe='')}", f"konfiguracja/{quote(config_data.PLIK_DOKUMENTACJI, safe='')}?karta=roznice",
    f"konfiguracja/{quote(config_data.PLIK_DOKUMENTACJI, safe='')}?karta=historia", f"konfiguracja/{quote(config_data.PLIK_USTAWIEN, safe='')}?karta=edycja",
)


def identyfikator_trasy(trasa: str) -> str:
    """Nazwa pliku zrzutu z adresu widoku: małe litery i cyfry rozdzielone myślnikami, bez znaków specjalnych adresu."""
    z_adresu = re.sub(r"%([0-9A-Fa-f]{2})", lambda m: chr(int(m.group(1), 16)), trasa.lstrip("#/")) or "pulpit"
    return re.sub(r"[^a-z0-9]+", "-", z_adresu.lower()).strip("-") or "pulpit"


REGISTRY_SCRIPT = (
    "import { pathToFileURL } from 'node:url';"
    "const r = await import(pathToFileURL(process.argv[1]).href);"
    "console.log(JSON.stringify({ addresses: r.exampleAddresses({ server: process.argv[2], mailAccount: 'j', mailDomain: 'c' }).map((a) => a.address),"
    " topics: r.TOPICS.map((t) => t.id), areas: r.AREA_IDS }));"
)


def load_route_registry(szablon: Path = KATALOG_SZABLONU, serwer: str = SERWER_GLOWNY) -> dict[str, list[str]]:
    """Adresy próbne tras, tematy i obszary z rejestru tras strony (`common/route-registry.js`, moduł bez zależności), odczytane w Node."""
    wezel = shutil.which("node")
    plik = szablon / "common" / "route-registry.js"
    if wezel is None or not plik.is_file():
        raise BladZrzutow(f"Do odczytu rejestru tras potrzebny jest program node i plik {plik}.")
    wynik = subprocess.run([wezel, "--input-type=module", "-e", REGISTRY_SCRIPT, str(plik), serwer], capture_output=True, text=True, timeout=60, check=False)
    if wynik.returncode != 0:
        raise BladZrzutow(f"Nie udało się odczytać rejestru tras: {wynik.stderr.strip()[:300]}")
    return json.loads(wynik.stdout)


def zbierz_trasy(rejestr: dict[str, list[str]]) -> list[str]:
    """Adresy wszystkich widoków programu: trasy z rejestru tras (każda trasa i karta), obszary drugiego serwera i widoki zależne od danych próbnych."""
    trasy = list(rejestr["addresses"])
    trasy += TRASY_STALE_BEZ_SERWERA
    trasy += [f"#/pomoc/{rozdzial}" for rozdzial in ("czytanie", "kolory", "naprawy", "slowniczek", "klawiatura")]
    trasy += [f"#/serwer/{serwer}" for serwer in SERWERY]
    trasy += [f"#/serwer/{SERWERY[1]}/{obszar}" for obszar in ("uslugi", "kontenery", "kosz")]
    trasy += [f"#/serwer/{SERWER_GLOWNY}/{szczegoly}" for szczegoly in TRASY_SZCZEGOLOW]
    trasy += [f"#/serwer/{SERWER_GLOWNY}/{plik}" for plik in TRASY_PLIKOW]
    trasy.append("#/serwer/nieznany")
    return list(dict.fromkeys(trasy))


# Widok, na którym dany temat paska jest bieżący; panel nawigacji otwiera się na nim w osobnym zrzucie.
TRASY_TEMATOW = {
    "pulpit": "#/", "serwery": f"#/serwer/{SERWER_GLOWNY}", "maintenance": f"#/serwer/{SERWER_GLOWNY}/alarmy", "files": f"#/serwer/{SERWER_GLOWNY}/pliki", "witryny": "#/strony",
    "statistics": "#/odwiedziny", "office": "#/poczta", "agents": "#/zlecenia", "configuration": "#/danaco-config", "settings": "#/wydania",
}


def stany_nawigacji(rejestr: dict[str, list[str]]) -> list[dict[str, str]]:
    """Po jednym stanie otwartego panelu nawigacji na każdy temat paska; temat bez znanej trasy to błąd (nowy temat wymaga wpisu)."""
    tematy = rejestr["topics"]
    nieznane = [t for t in tematy if t not in TRASY_TEMATOW]
    if nieznane:
        raise BladZrzutow(f"Temat nawigacji bez trasy w TRASY_TEMATOW (tests/screenshots.py): {', '.join(nieznane)}.")
    return [{"id": f"stan-nawigacja-{t}", "trasa": TRASY_TEMATOW[t], "akcja": "panel-nawigacji"} for t in tematy]


def zbierz_widoki(szablon: Path = KATALOG_SZABLONU) -> list[dict[str, str]]:
    """Widoki do sfotografowania z trasami z rejestru tras; identyfikatory są jednoznaczne i stabilne między przebiegami."""
    rejestr = load_route_registry(szablon)
    widoki: list[dict[str, str]] = []
    uzyte: set[str] = set()
    for trasa in zbierz_trasy(rejestr):
        podstawa = "widok-" + identyfikator_trasy(trasa)
        identyfikator, numer = podstawa, 1
        while identyfikator in uzyte:
            numer += 1
            identyfikator = f"{podstawa}-{numer}"
        uzyte.add(identyfikator)
        widoki.append({"id": identyfikator, "trasa": trasa})
    return widoki + stany_nawigacji(rejestr)


# ---------------------------------------------------------------- PNG bez zależności: odczyt, zapis, porównanie

PODPIS_PNG = b"\x89PNG\r\n\x1a\n"
KANALY_WG_TYPU = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}


@dataclass
class Obraz:
    szerokosc: int
    wysokosc: int
    kanaly: int
    wiersze: list[bytes]


def _kawalki_png(dane: bytes):
    if not dane.startswith(PODPIS_PNG):
        raise BladZrzutow("Plik nie jest obrazem PNG.")
    pozycja = len(PODPIS_PNG)
    while pozycja + 8 <= len(dane):
        dlugosc = int.from_bytes(dane[pozycja:pozycja + 4], "big")
        rodzaj = dane[pozycja + 4:pozycja + 8]
        tresc = dane[pozycja + 8:pozycja + 8 + dlugosc]
        if len(tresc) != dlugosc:
            raise BladZrzutow("Plik PNG jest ucięty.")
        yield rodzaj, tresc
        pozycja += 12 + dlugosc


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def _cofnij_filtr(filtr: int, wiersz: bytearray, poprzedni: bytes, bpp: int) -> None:
    dlugosc = len(wiersz)
    if filtr == 0:
        return
    if filtr == 1:
        for i in range(bpp, dlugosc):
            wiersz[i] = (wiersz[i] + wiersz[i - bpp]) & 255
    elif filtr == 2:
        for i in range(dlugosc):
            wiersz[i] = (wiersz[i] + poprzedni[i]) & 255
    elif filtr == 3:
        for i in range(dlugosc):
            lewy = wiersz[i - bpp] if i >= bpp else 0
            wiersz[i] = (wiersz[i] + ((lewy + poprzedni[i]) >> 1)) & 255
    elif filtr == 4:
        for i in range(dlugosc):
            lewy = wiersz[i - bpp] if i >= bpp else 0
            lewy_gorny = poprzedni[i - bpp] if i >= bpp else 0
            wiersz[i] = (wiersz[i] + _paeth(lewy, poprzedni[i], lewy_gorny)) & 255
    else:
        raise BladZrzutow(f"Nieznany filtr PNG: {filtr}.")


def rozmiar_png(dane: bytes) -> tuple[int, int]:
    for rodzaj, tresc in _kawalki_png(dane):
        if rodzaj == b"IHDR" and len(tresc) == 13:
            return int.from_bytes(tresc[0:4], "big"), int.from_bytes(tresc[4:8], "big")
    raise BladZrzutow("W pliku PNG brakuje nagłówka.")


def wczytaj_png(dane: bytes) -> Obraz:
    """Odczyt PNG 8-bitowego bez przeplotu (taki zapisuje Chromium); paleta jest rozwijana do RGB."""
    naglowek = None
    paleta = b""
    skompresowane = bytearray()
    for rodzaj, tresc in _kawalki_png(dane):
        if rodzaj == b"IHDR":
            naglowek = tresc
        elif rodzaj == b"PLTE":
            paleta = tresc
        elif rodzaj == b"IDAT":
            skompresowane += tresc
    if naglowek is None or len(naglowek) != 13:
        raise BladZrzutow("W pliku PNG brakuje nagłówka.")
    szerokosc, wysokosc = int.from_bytes(naglowek[0:4], "big"), int.from_bytes(naglowek[4:8], "big")
    glebia, typ, przeplot = naglowek[8], naglowek[9], naglowek[12]
    if glebia != 8 or typ not in KANALY_WG_TYPU or przeplot != 0:
        raise BladZrzutow(f"Nieobsługiwany kształt PNG (głębia {glebia}, typ {typ}, przeplot {przeplot}); obsługiwane: 8 bitów bez przeplotu.")
    kanaly = KANALY_WG_TYPU[typ]
    szerokosc_bajtow = szerokosc * kanaly
    try:
        surowe = zlib.decompress(bytes(skompresowane))
    except zlib.error as blad:
        raise BladZrzutow(f"Uszkodzone dane obrazu PNG: {blad}.") from blad
    if len(surowe) != wysokosc * (szerokosc_bajtow + 1):
        raise BladZrzutow("Rozmiar danych obrazu nie zgadza się z nagłówkiem PNG.")
    wiersze: list[bytes] = []
    poprzedni = bytes(szerokosc_bajtow)
    for y in range(wysokosc):
        poczatek = y * (szerokosc_bajtow + 1)
        wiersz = bytearray(surowe[poczatek + 1:poczatek + 1 + szerokosc_bajtow])
        _cofnij_filtr(surowe[poczatek], wiersz, poprzedni, kanaly)
        poprzedni = bytes(wiersz)
        wiersze.append(poprzedni)
    if typ == 3:
        if not paleta:
            raise BladZrzutow("PNG z paletą nie ma palety.")
        wiersze = [b"".join(paleta[i * 3:i * 3 + 3] for i in wiersz) for wiersz in wiersze]
        kanaly = 3
    return Obraz(szerokosc, wysokosc, kanaly, wiersze)


def _kawalek(rodzaj: bytes, tresc: bytes) -> bytes:
    return len(tresc).to_bytes(4, "big") + rodzaj + tresc + (zlib.crc32(rodzaj + tresc) & 0xFFFFFFFF).to_bytes(4, "big")


def zapisz_png_rgb(sciezka: Path, szerokosc: int, wysokosc: int, wiersze: list[bytes]) -> None:
    surowe = b"".join(b"\x00" + wiersz for wiersz in wiersze)
    naglowek = szerokosc.to_bytes(4, "big") + wysokosc.to_bytes(4, "big") + bytes([8, 2, 0, 0, 0])
    sciezka.write_bytes(PODPIS_PNG + _kawalek(b"IHDR", naglowek) + _kawalek(b"IDAT", zlib.compress(surowe, 6)) + _kawalek(b"IEND", b""))


def _na_rgba(obraz: Obraz) -> Obraz:
    """Sprowadza obraz do czterech kanałów, żeby porównać zrzuty zapisane w różnych układach barw."""
    if obraz.kanaly == 4:
        return obraz
    wiersze = []
    for wiersz in obraz.wiersze:
        if obraz.kanaly == 3:
            wynik = bytearray(obraz.szerokosc * 4)
            wynik[0::4], wynik[1::4], wynik[2::4], wynik[3::4] = wiersz[0::3], wiersz[1::3], wiersz[2::3], b"\xff" * obraz.szerokosc
        elif obraz.kanaly == 1:
            wynik = bytearray(obraz.szerokosc * 4)
            wynik[0::4], wynik[1::4], wynik[2::4], wynik[3::4] = wiersz, wiersz, wiersz, b"\xff" * obraz.szerokosc
        else:
            wynik = bytearray(obraz.szerokosc * 4)
            wynik[0::4], wynik[1::4], wynik[2::4], wynik[3::4] = wiersz[0::2], wiersz[0::2], wiersz[0::2], wiersz[1::2]
        wiersze.append(bytes(wynik))
    return Obraz(obraz.szerokosc, obraz.wysokosc, 4, wiersze)


@dataclass
class WynikPorownania:
    rozne: int
    razem: int
    ramka: tuple[int, int, int, int] | None = None
    inny_rozmiar: tuple[tuple[int, int], tuple[int, int]] | None = None
    roznica: list[bytes] = field(default_factory=list)


JASNOSC_TLA_ROZNICY = bytes(255 - (255 - v) // 4 for v in range(256))
CZERWIEN_ROZNICY = b"\xff\x00\x00"


def _rgb_z_wiersza(wiersz: bytes, kanaly: int) -> bytes:
    if kanaly == 3:
        return wiersz
    rgb = bytearray(len(wiersz) // kanaly * 3)
    if kanaly == 4:
        rgb[0::3], rgb[1::3], rgb[2::3] = wiersz[0::4], wiersz[1::4], wiersz[2::4]
    elif kanaly == 2:
        rgb[0::3], rgb[1::3], rgb[2::3] = wiersz[0::2], wiersz[0::2], wiersz[0::2]
    else:
        rgb[0::3], rgb[1::3], rgb[2::3] = wiersz, wiersz, wiersz
    return bytes(rgb)


def porownaj_obrazy(wzorzec: Obraz, nowy: Obraz, tolerancja: int = 0, z_roznica: bool = True) -> WynikPorownania:
    """Liczba pikseli różniących się o więcej niż `tolerancja` w którymkolwiek kanale; piksele poza wspólnym obszarem
    (gdy rozmiary się różnią) liczą się jako różne. Obraz różnicy: przyciemniony zrzut nowy z różnicami na czerwono."""
    if wzorzec.kanaly != nowy.kanaly:
        wzorzec, nowy = _na_rgba(wzorzec), _na_rgba(nowy)
    kanaly = wzorzec.kanaly
    szerokosc = max(wzorzec.szerokosc, nowy.szerokosc)
    wysokosc = max(wzorzec.wysokosc, nowy.wysokosc)
    wspolna_szerokosc, wspolna_wysokosc = min(wzorzec.szerokosc, nowy.szerokosc), min(wzorzec.wysokosc, nowy.wysokosc)
    rozne = 0
    ramka: list[int] | None = None
    roznica: list[bytes] = []
    pelna_czerwien = CZERWIEN_ROZNICY * szerokosc
    for y in range(wysokosc):
        if y >= wspolna_wysokosc:
            rozne += szerokosc
            ramka = _rozszerz_ramke(ramka, 0, y, szerokosc - 1, y)
            if z_roznica:
                roznica.append(pelna_czerwien)
            continue
        a, b = wzorzec.wiersze[y], nowy.wiersze[y]
        if wzorzec.szerokosc == nowy.szerokosc and a == b:
            if z_roznica:
                roznica.append(_przyciemnij(b, kanaly))
            continue
        x_rozne = [x for x in range(wspolna_szerokosc) if _rozne_piksele(a, b, x, kanaly, tolerancja)]
        poza = szerokosc - wspolna_szerokosc
        rozne += len(x_rozne) + poza
        if x_rozne:
            ramka = _rozszerz_ramke(ramka, x_rozne[0], y, x_rozne[-1], y)
        if poza:
            ramka = _rozszerz_ramke(ramka, wspolna_szerokosc, y, szerokosc - 1, y)
        if z_roznica:
            rgb = bytearray(_przyciemnij(b[:wspolna_szerokosc * kanaly], kanaly) + (CZERWIEN_ROZNICY * poza))
            for x in x_rozne:
                rgb[x * 3:x * 3 + 3] = CZERWIEN_ROZNICY
            roznica.append(bytes(rgb))
    inny = ((wzorzec.szerokosc, wzorzec.wysokosc), (nowy.szerokosc, nowy.wysokosc)) if (wzorzec.szerokosc, wzorzec.wysokosc) != (nowy.szerokosc, nowy.wysokosc) else None
    return WynikPorownania(rozne, szerokosc * wysokosc, (ramka[0], ramka[1], ramka[2], ramka[3]) if ramka else None, inny, roznica)


def _przyciemnij(wiersz: bytes, kanaly: int) -> bytes:
    return _rgb_z_wiersza(wiersz, kanaly).translate(JASNOSC_TLA_ROZNICY)


def _rozne_piksele(a: bytes, b: bytes, x: int, kanaly: int, tolerancja: int) -> bool:
    poczatek = x * kanaly
    pa, pb = a[poczatek:poczatek + kanaly], b[poczatek:poczatek + kanaly]
    if pa == pb:
        return False
    return tolerancja == 0 or any(abs(i - j) > tolerancja for i, j in zip(pa, pb, strict=True))


def _rozszerz_ramke(ramka: list[int] | None, x0: int, y0: int, x1: int, y1: int) -> list[int]:
    if ramka is None:
        return [x0, y0, x1, y1]
    return [min(ramka[0], x0), min(ramka[1], y0), max(ramka[2], x1), max(ramka[3], y1)]


# ---------------------------------------------------------------- porównanie katalogów

@dataclass
class WpisPorownania:
    plik: str
    rozne: int
    razem: int
    ramka: tuple[int, int, int, int] | None = None
    inny_rozmiar: tuple[tuple[int, int], tuple[int, int]] | None = None
    obraz_roznicy: str | None = None
    blad: str | None = None


def _porownaj_plik(argumenty: tuple[str, str, str, int, str | None]) -> WpisPorownania:
    wzorzec, nowy, nazwa, tolerancja, katalog_roznic = argumenty
    dane_wzorca, dane_nowego = Path(wzorzec, nazwa).read_bytes(), Path(nowy, nazwa).read_bytes()
    try:
        if dane_wzorca == dane_nowego:
            szerokosc, wysokosc = rozmiar_png(dane_nowego)
            return WpisPorownania(nazwa, 0, szerokosc * wysokosc)
        a, b = wczytaj_png(dane_wzorca), wczytaj_png(dane_nowego)
        wynik = porownaj_obrazy(a, b, tolerancja, z_roznica=katalog_roznic is not None)
    except BladZrzutow as blad:
        return WpisPorownania(nazwa, 0, 0, blad=str(blad))
    obraz_roznicy = None
    if wynik.rozne and katalog_roznic is not None:
        sciezka = Path(katalog_roznic) / nazwa
        zapisz_png_rgb(sciezka, max(a.szerokosc, b.szerokosc), max(a.wysokosc, b.wysokosc), wynik.roznica)
        obraz_roznicy = str(sciezka)
    return WpisPorownania(nazwa, wynik.rozne, wynik.razem, wynik.ramka, wynik.inny_rozmiar, obraz_roznicy)


@dataclass
class RaportPorownania:
    zgodne: int = 0
    rozniace_sie: list[WpisPorownania] = field(default_factory=list)
    tylko_we_wzorcu: list[str] = field(default_factory=list)
    tylko_w_nowym: list[str] = field(default_factory=list)
    bledy: list[WpisPorownania] = field(default_factory=list)
    prog: int = 0

    @property
    def zgodnosc_pelna(self) -> bool:
        return not (self.rozniace_sie or self.tylko_we_wzorcu or self.tylko_w_nowym or self.bledy)


def _nazwy_zrzutow(katalog: Path) -> set[str]:
    return {plik.name for plik in katalog.glob("*.png")}


def porownaj_katalogi(wzorzec: Path, nowy: Path, prog: int = 0, tolerancja: int = 0, katalog_roznic: Path | None = None, procesy: int = 1) -> RaportPorownania:
    """Porównuje zrzuty o tych samych nazwach; różnica w granicach `prog` pikseli na zrzut jest uznawana za zgodność."""
    for katalog in (wzorzec, nowy):
        if not katalog.is_dir():
            raise BladZrzutow(f"Nie ma katalogu zrzutów: {katalog}.")
    if prog < 0 or tolerancja < 0:
        raise BladZrzutow("Próg i tolerancja nie mogą być ujemne.")
    nazwy_wzorca, nazwy_nowego = _nazwy_zrzutow(wzorzec), _nazwy_zrzutow(nowy)
    if not nazwy_wzorca:
        raise BladZrzutow(f"W katalogu wzorca nie ma zrzutów (*.png): {wzorzec}.")
    wspolne = sorted(nazwy_wzorca & nazwy_nowego)
    if katalog_roznic is not None:
        katalog_roznic.mkdir(parents=True, exist_ok=True)
    zadania = [(str(wzorzec), str(nowy), nazwa, tolerancja, str(katalog_roznic) if katalog_roznic else None) for nazwa in wspolne]
    if procesy > 1 and len(zadania) > 1:
        with ProcessPoolExecutor(max_workers=procesy) as wykonawca:
            wpisy = list(wykonawca.map(_porownaj_plik, zadania, chunksize=4))
    else:
        wpisy = [_porownaj_plik(zadanie) for zadanie in zadania]
    raport = RaportPorownania(prog=prog, tylko_we_wzorcu=sorted(nazwy_wzorca - nazwy_nowego), tylko_w_nowym=sorted(nazwy_nowego - nazwy_wzorca))
    for wpis in wpisy:
        if wpis.blad:
            raport.bledy.append(wpis)
        elif wpis.rozne > prog:
            raport.rozniace_sie.append(wpis)
        else:
            raport.zgodne += 1
    return raport


def opisz_raport(raport: RaportPorownania) -> str:
    wiersze = []
    for wpis in sorted(raport.rozniace_sie, key=lambda w: -w.rozne):
        opis = f"RÓŻNICA  {wpis.plik}: {wpis.rozne} z {wpis.razem} pikseli ({100 * wpis.rozne / max(wpis.razem, 1):.3f}%)"
        if wpis.inny_rozmiar:
            (s1, w1), (s2, w2) = wpis.inny_rozmiar
            opis += f"; rozmiar wzorca {s1}×{w1}, nowego {s2}×{w2}"
        if wpis.ramka:
            opis += f"; obszar x {wpis.ramka[0]}–{wpis.ramka[2]}, y {wpis.ramka[1]}–{wpis.ramka[3]}"
        if wpis.obraz_roznicy:
            opis += f"; obraz różnicy: {wpis.obraz_roznicy}"
        wiersze.append(opis)
    wiersze += [f"BŁĄD    {wpis.plik}: {wpis.blad}" for wpis in raport.bledy]
    wiersze += [f"BRAK W NOWYM  {nazwa}" for nazwa in raport.tylko_we_wzorcu]
    wiersze += [f"BRAK WE WZORCU  {nazwa}" for nazwa in raport.tylko_w_nowym]
    razem = raport.zgodne + len(raport.rozniace_sie) + len(raport.bledy)
    prog = f" (próg {raport.prog} pikseli na zrzut)" if raport.prog else ""
    wiersze.append(f"Porównano {razem} zrzutów{prog}: zgodnych {raport.zgodne}, różniących się {len(raport.rozniace_sie)}, błędnych {len(raport.bledy)}, "
                   f"brakujących w nowym {len(raport.tylko_we_wzorcu)}, nadmiarowych {len(raport.tylko_w_nowym)}. "
                   + ("ZGODNE." if raport.zgodnosc_pelna else "NIEZGODNE."))
    return "\n".join(wiersze)


# ---------------------------------------------------------------- wykonanie zrzutów

def _srodowisko_wezla() -> tuple[str, dict[str, str]]:
    wezel = shutil.which("node")
    moduly = os.environ.get("NODE_PATH") or MODULY_NODE
    if wezel is None or not (Path(moduly) / "playwright").is_dir():
        raise BladZrzutow("Brak programu node albo modułu playwright (sprawdź NODE_PATH).")
    srodowisko = dict(os.environ, NODE_PATH=moduly)
    srodowisko.setdefault("PLAYWRIGHT_BROWSERS_PATH", PRZEGLADARKI)
    return wezel, srodowisko


DANE_WIDOKOW_KONFIGURACJI = re.compile(r"config|konfiguracja")


def przygotuj_katalog_roboczy(katalog: Path, port: int, dane_konfiguracji: Path | None = None) -> None:
    """Stan serwera próbnego i strony z jednej, stałej chwili: te same dane i terminy w każdym przebiegu; `dane_konfiguracji` to katalog z odpowiedziami
    zakładki Danaco Config i repozytorium konfiguracji (liczone raz na przebieg), kopiowane obok stanu."""
    stan = stan_zbiorczy([f"http://127.0.0.1:{port}"], CZAS_STALY)
    zapis = {"stan.json": stan, "porzadek.json": porzadek_probny(CZAS_STALY), "szczegoly-stron.json": szczegoly_stron(CZAS_STALY)}
    for nazwa, tresc in zapis.items():
        (katalog / nazwa).write_text(json.dumps(tresc, ensure_ascii=False), encoding="utf-8")
    (katalog / "zywa.html").write_text(wygeneruj(stan, SZABLON, WERSJA_W_STRONIE), encoding="utf-8")
    martwy = stan_zbiorczy(["http://127.0.0.1:1"], CZAS_STALY)
    (katalog / "offline.html").write_text(wygeneruj(martwy, SZABLON, WERSJA_W_STRONIE), encoding="utf-8")
    (katalog / "widoki.json").write_text(json.dumps(zbierz_widoki(), ensure_ascii=False), encoding="utf-8")
    if dane_konfiguracji is not None:
        for nazwa in ("danaco-config.json", "konfiguracja.json"):
            shutil.copy(dane_konfiguracji / nazwa, katalog / nazwa)


def _uruchom_podzial(wezel: str, srodowisko: dict[str, str], katalog_roboczy: Path, numer: int, liczba: int, dane_konfiguracji: Path | None) -> tuple[int, str]:
    with socket.create_server(("127.0.0.1", 0)) as gniazdo:
        port = gniazdo.getsockname()[1]
        dziennik = katalog_roboczy / f"podzial-{numer}.log"
        # Strona każdego podziału zna port własnego serwera próbnego, więc pliki stanu i strony powstają w osobnym katalogu.
        katalog_podzialu = katalog_roboczy / f"podzial-{numer}"
        katalog_podzialu.mkdir()
        przygotuj_katalog_roboczy(katalog_podzialu, port, dane_konfiguracji)
        with dziennik.open("w", encoding="utf-8") as plik:
            deskryptor = gniazdo.fileno()
            proces = subprocess.Popen([wezel, str(SKRYPT_ZRZUTOW), str(katalog_podzialu), str(port), f"{numer}/{liczba}", str(deskryptor)], env=srodowisko,
                                      stdout=plik, stderr=subprocess.STDOUT, start_new_session=True, pass_fds=(deskryptor,))
            try:
                kod = proces.wait(timeout=LIMIT_PRZEBIEGU_S)
            except subprocess.TimeoutExpired:
                kod = -1
            finally:
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(proces.pid, signal.SIGKILL)
                proces.wait()
    return kod, dziennik.read_text(encoding="utf-8")


@dataclass
class RaportZrzutow:
    plikow: int = 0
    widokow: int = 0
    warianty: int = 0
    czas_s: float = 0.0
    bledy: list[str] = field(default_factory=list)
    nieustalone: list[str] = field(default_factory=list)
    bledy_strony: dict[str, list[str]] = field(default_factory=dict)
    brak_przegladarki: bool = False


def zrob_zrzuty(wyjscie: Path, procesy: int = DOMYSLNE_PROCESY_PRZEGLADARKI, widoki: str = "", warianty: str = "") -> RaportZrzutow:
    wezel, srodowisko = _srodowisko_wezla()
    if wyjscie.exists() and any(wyjscie.iterdir()):
        raise BladZrzutow(f"Katalog wyników nie jest pusty: {wyjscie}. Podaj nowy albo pusty katalog.")
    wyjscie.mkdir(parents=True, exist_ok=True)
    srodowisko.update(DANACO_ZRZUTY_WYJSCIE=str(wyjscie.resolve()), DANACO_CZAS_STALY=CZAS_STALY.strftime("%Y-%m-%dT%H:%M:%SZ"),
                      DANACO_ZRZUTY_FILTR=widoki, DANACO_ZRZUTY_WARIANTY=warianty)
    for zmienna in ("DANACO_ZRZUTY_FILTR", "DANACO_ZRZUTY_WARIANTY"):
        if not srodowisko[zmienna]:
            del srodowisko[zmienna]
    liczba_widokow = len(zbierz_widoki())
    procesy = max(1, procesy)
    poczatek = time.monotonic()
    raport = RaportZrzutow()
    with tempfile.TemporaryDirectory(prefix="danaco-zrzuty-") as katalog, ThreadPoolExecutor(max_workers=procesy) as wykonawca:
        katalog_roboczy = Path(katalog)
        dane_konfiguracji = None
        if not widoki or any(DANE_WIDOKOW_KONFIGURACJI.search(fragment) for fragment in widoki.split(",")):
            dane_konfiguracji = katalog_roboczy / "dane-konfiguracji"
            dane_konfiguracji.mkdir()
            config_data.zapisz_dane(dane_konfiguracji, CZAS_STALY.timestamp(), katalog_roboczy / "budowa-danych")
        wyniki = list(wykonawca.map(lambda numer: _uruchom_podzial(wezel, srodowisko, katalog_roboczy, numer, procesy, dane_konfiguracji), range(1, procesy + 1)))
    raport.czas_s = time.monotonic() - poczatek
    for numer, (kod, dziennik) in enumerate(wyniki, start=1):
        if kod == KOD_BRAK_PRZEGLADARKI:
            raport.brak_przegladarki = True
        elif kod not in (0, 1):
            raport.bledy.append(f"podział {numer}: kod wyjścia {kod}\n{dziennik[-2000:]}")
        plik_wyniku = wyjscie / f"wynik-{numer}.json"
        if not plik_wyniku.is_file():
            continue
        for wpis in json.loads(plik_wyniku.read_text(encoding="utf-8")):
            if "blad" in wpis:
                raport.bledy.append(f"{wpis['plik']}: {wpis['blad']}")
                continue
            if not wpis["ustalony"]:
                raport.nieustalone.append(wpis["plik"])
            if wpis["bledy"]:
                raport.bledy_strony[wpis["plik"]] = wpis["bledy"]
    raport.plikow = len(_nazwy_zrzutow(wyjscie))
    raport.widokow = len({nazwa.split("--")[0] for nazwa in _nazwy_zrzutow(wyjscie)})
    raport.warianty = len({nazwa.split("--")[1] for nazwa in _nazwy_zrzutow(wyjscie)})
    zapisz_manifest(wyjscie, raport, liczba_widokow)
    return raport


def zapisz_manifest(wyjscie: Path, raport: RaportZrzutow, widokow_z_tras: int) -> None:
    manifest = {
        "czas_staly": CZAS_STALY.strftime("%Y-%m-%dT%H:%M:%SZ"), "plikow": raport.plikow, "widokow": raport.widokow, "wariantow": raport.warianty,
        "widokow_z_tras": widokow_z_tras, "czas_przebiegu_s": round(raport.czas_s, 1), "nieustalone": raport.nieustalone, "bledy": raport.bledy,
        "bledy_strony": raport.bledy_strony,
    }
    (wyjscie / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")


def opisz_zrzuty(raport: RaportZrzutow) -> str:
    wiersze = [f"BŁĄD  {blad}" for blad in raport.bledy] + [f"NIEUSTALONY  {nazwa}" for nazwa in raport.nieustalone]
    wiersze += [f"BŁĘDY STRONY  {nazwa}: {'; '.join(bledy)[:300]}" for nazwa, bledy in sorted(raport.bledy_strony.items())]
    wiersze.append(f"Zrzuty: {raport.plikow} plików ({raport.widokow} widoków × {raport.warianty} wariantów) w {raport.czas_s:.0f} s; "
                   f"błędy: {len(raport.bledy)}, nieustalone: {len(raport.nieustalone)}.")
    return "\n".join(wiersze)


def zrzuty_poprawne(raport: RaportZrzutow) -> bool:
    return not (raport.bledy or raport.nieustalone) and raport.plikow > 0


# ---------------------------------------------------------------- wiersz poleceń

def _komenda_zrob(argumenty: argparse.Namespace) -> int:
    raport = zrob_zrzuty(Path(argumenty.katalog), argumenty.procesy, argumenty.widoki, argumenty.warianty)
    if raport.brak_przegladarki:
        print("Brak przeglądarki Chromium dla Playwright (sprawdź PLAYWRIGHT_BROWSERS_PATH).", file=sys.stderr)
        return KOD_BRAK_PRZEGLADARKI
    print(opisz_zrzuty(raport))
    return 0 if zrzuty_poprawne(raport) else 1


def _komenda_porownaj(argumenty: argparse.Namespace) -> int:
    nowy = Path(argumenty.nowy)
    katalog_roznic = Path(argumenty.roznice) if argumenty.roznice else nowy / "roznice"
    raport = porownaj_katalogi(Path(argumenty.wzorzec), nowy, argumenty.prog, argumenty.tolerancja, katalog_roznic, argumenty.procesy)
    print(opisz_raport(raport))
    return 0 if raport.zgodnosc_pelna else 1


def _komenda_powtarzalnosc(argumenty: argparse.Namespace) -> int:
    katalog = Path(argumenty.katalog)
    przebiegi = [katalog / "przebieg-1", katalog / "przebieg-2"]
    for przebieg in przebiegi:
        raport = zrob_zrzuty(przebieg, argumenty.procesy)
        print(f"{przebieg.name}: {opisz_zrzuty(raport)}", flush=True)
        if raport.brak_przegladarki:
            print("Brak przeglądarki Chromium dla Playwright (sprawdź PLAYWRIGHT_BROWSERS_PATH).", file=sys.stderr)
            return KOD_BRAK_PRZEGLADARKI
        if not zrzuty_poprawne(raport):
            return 1
    zestawienie = porownaj_katalogi(przebiegi[0], przebiegi[1], 0, 0, katalog / "roznice", argumenty.procesy)
    print(opisz_raport(zestawienie))
    return 0 if zestawienie.zgodnosc_pelna else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python3 -m tests.screenshots", description="Zrzuty ekranu widoków programu i porównanie piksel po pikselu.")
    podkomendy = parser.add_subparsers(dest="komenda", required=True)
    zrob = podkomendy.add_parser("zrob", help="zrób zrzuty wszystkich widoków i wariantów do katalogu")
    zrob.add_argument("katalog", help="nowy albo pusty katalog wyników")
    zrob.add_argument("--procesy", type=int, default=DOMYSLNE_PROCESY_PRZEGLADARKI, help="ile przeglądarek naraz")
    zrob.add_argument("--widoki", default="", help="tylko widoki, których identyfikator zawiera któryś z fragmentów (po przecinku)")
    zrob.add_argument("--warianty", default="", help="tylko wskazane warianty: jasny-komputer, ciemny-komputer, telefon (po przecinku)")
    zrob.set_defaults(wykonaj=_komenda_zrob)
    porownaj = podkomendy.add_parser("porownaj", help="porównaj dwa katalogi zrzutów piksel po pikselu")
    porownaj.add_argument("wzorzec")
    porownaj.add_argument("nowy")
    porownaj.add_argument("--prog", type=int, default=0, help="dopuszczalna liczba różnych pikseli na zrzut (domyślnie 0)")
    porownaj.add_argument("--tolerancja", type=int, default=0, help="dopuszczalna różnica wartości kanału koloru (0–255, domyślnie 0)")
    porownaj.add_argument("--roznice", help="katalog na obrazy różnic (domyślnie <nowy>/roznice)")
    porownaj.add_argument("--procesy", type=int, default=2, help="ile porównań naraz")
    porownaj.set_defaults(wykonaj=_komenda_porownaj)
    powtarzalnosc = podkomendy.add_parser("powtarzalnosc", help="zrób zrzuty dwa razy na tym samym kodzie i porównaj je")
    powtarzalnosc.add_argument("katalog", help="nowy albo pusty katalog na oba przebiegi")
    powtarzalnosc.add_argument("--procesy", type=int, default=DOMYSLNE_PROCESY_PRZEGLADARKI)
    powtarzalnosc.set_defaults(wykonaj=_komenda_powtarzalnosc)
    argumenty = parser.parse_args(argv)
    try:
        return argumenty.wykonaj(argumenty)
    except BladZrzutow as blad:
        print(f"Błąd: {blad}", file=sys.stderr)
        return KOD_BLEDU_UZYCIA


if __name__ == "__main__":
    raise SystemExit(main())
