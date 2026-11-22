# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Wspólne pomoce testów odwiedzin: wpisy dziennika Caddy, katalogi dzienników, baza lokalizacji i zbieracz na bazie w katalogu testu."""

import gzip
import json
from pathlib import Path
from typing import Any
from unittest import mock

from danaco_diagnostic import log as modul_dziennika
from danaco_diagnostic.geolocation import PLIKI, Geolokalizacja
from danaco_diagnostic.visits_database import Baza
from danaco_diagnostic.visits_collection import Zbieracz
from danaco_diagnostic.settings import Odwiedziny

from . import mmdb_sample
from .base import FalszywyZegar, PrzypadekZKatalogiem

CHROME = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
CHROME_TELEFON = "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36"
GOOGLEBOT = "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"
HTML = "text/html; charset=utf-8"
CADDYFILE = """
{
	email admin@example.pl
	admin unix//run/caddy/admin.sock
}
(naglowki) {
	header X-Test 1
}
http://127.0.0.1:8079 {
	respond "ok"
}
example.pl, www.example.pl {
	import naglowki
	log {
		output file /danaco-services/logs/proj/produkcja/caddy/example.access.log {
			roll_size 50MiB
		}
	}
	respond `{"a":"b"}` 200
}
panel.example.pl {
	reverse_proxy 127.0.0.1:3000
}
test.example.pl {
	respond "test"
}
"""
GEO_MIASTA = {
    "5.39.0.0/16": {"city": {"names": {"en": "Roubaix"}}, "country": {"iso_code": "FR"}},
    "91.200.0.0/14": {"city": {"names": {"en": "Warsaw"}}, "country": {"iso_code": "PL"}},
    "8.8.8.0/24": {"city": {"names": {"en": "Mountain View"}}, "country": {"iso_code": "US"}},
    "66.249.64.0/19": {"city": {"names": {"en": "Mountain View"}}, "country": {"iso_code": "US"}},
    "45.32.0.0/16": {"city": {"names": {"en": "Frankfurt am Main"}}, "country": {"iso_code": "DE"}},
    "74.125.0.0/16": {"city": {"names": {"en": "Dublin"}}, "country": {"iso_code": "IE"}},
    "185.10.0.0/16": {"city": {"names": {"en": "Prague"}}, "country": {"iso_code": "CZ"}},
}
GEO_ASN = {
    "5.39.0.0/16": {"autonomous_system_number": 16276, "autonomous_system_organization": "OVH SAS"},
    "91.200.0.0/14": {"autonomous_system_number": 5617, "autonomous_system_organization": "Orange Polska Spolka Akcyjna"},
    "8.8.8.0/24": {"autonomous_system_number": 7922, "autonomous_system_organization": "Comcast Cable Communications, LLC"},
    "66.249.64.0/19": {"autonomous_system_number": 15169, "autonomous_system_organization": "Google LLC"},
    "45.32.0.0/16": {"autonomous_system_number": 20473, "autonomous_system_organization": "The Constant Company, LLC"},
    "74.125.0.0/16": {"autonomous_system_number": 43515, "autonomous_system_organization": "Google Ireland Limited"},
    "185.10.0.0/16": {"autonomous_system_number": 58215, "autonomous_system_organization": "Omniline Investment s.r.o."},
}
POCZATEK = 1791000000  # 2026-10-03 03:20:00 UTC
POCZATEK_DOBY = 1790978400  # 2026-10-03 00:00:00 czasu polskiego


def linia(t: float, ip: str = "91.201.1.1", host: str = "example.pl", uri: str = "/", status: int = 200, agent: str = CHROME, odsylacz: str = "",
          typ: str = HTML, metoda: str = "GET", jezyk: str = "pl-PL,pl;q=0.9", port: int = 40000) -> bytes:
    naglowki: dict[str, list[str]] = {"User-Agent": [agent], "Accept-Language": [jezyk]}
    if agent == "":
        del naglowki["User-Agent"]
    if odsylacz:
        naglowki["Referer"] = [odsylacz]
    wpis = {
        "level": "info", "ts": t, "logger": "http.log.access.log1", "msg": "handled request",
        "request": {"remote_ip": ip, "remote_port": str(port), "client_ip": ip, "proto": "HTTP/2.0", "method": metoda, "host": host, "uri": uri, "headers": naglowki},
        "bytes_read": 0, "user_id": "", "duration": 0.001, "size": 1234, "status": status,
        "resp_headers": {"Content-Type": [typ]} if typ else {},
    }
    return json.dumps(wpis, ensure_ascii=False).encode("utf-8") + b"\n"


def wpis_z_poczatku_doby() -> bytes:
    """Wpis niebędący odsłoną, który sprawia, że dziennik obejmuje całą dobę z `POCZATEK`: przebudowa nie uzna jej za niepełną."""
    return linia(POCZATEK_DOBY, uri="/robots.txt")


def z_naglowkami(wiersz: bytes, **naglowki: str) -> bytes:
    """Wiersz dziennika z dodatkowymi nagłówkami żądania (podkreślenia w nazwach to myślniki: `Sec_Fetch_Dest`)."""
    wpis = json.loads(wiersz)
    for nazwa, wartosc in naglowki.items():
        wpis["request"]["headers"][nazwa.replace("_", "-")] = [wartosc]
    return json.dumps(wpis, ensure_ascii=False).encode("utf-8") + b"\n"


def czlowiek(t: float, ip: str = "91.201.1.1", host: str = "example.pl", agent: str = CHROME, **argumenty: Any) -> tuple[bytes, bytes]:
    """Odsłona razem z pobraniem pliku CSS strony: wizyta przeglądarki, która wczytała stronę naprawdę, a nie skryptu z nagłówkiem przeglądarki."""
    return linia(t, ip=ip, host=host, agent=agent, **argumenty), linia(t, ip=ip, host=host, agent=agent, uri="/styl.css", typ="text/css")


def dopisz(sciezka: Path, *linie: bytes) -> None:
    sciezka.parent.mkdir(parents=True, exist_ok=True)
    with sciezka.open("ab") as plik:
        for tresc in linie:
            plik.write(tresc)


def spakuj(sciezka: Path) -> Path:
    """Odtwarza kompresję rotowanego pliku przez Caddy: obok powstaje `.gz`, a oryginał znika."""
    cel = sciezka.with_name(sciezka.name + ".gz")
    cel.write_bytes(gzip.compress(sciezka.read_bytes()))
    sciezka.unlink()
    return cel


def zapisz_geo(katalog: Path) -> Path:
    katalog.mkdir(parents=True, exist_ok=True)
    (katalog / PLIKI["miasto"]).write_bytes(mmdb_sample.zbuduj(GEO_MIASTA, typ="DBIP-City-Lite"))
    (katalog / PLIKI["asn"]).write_bytes(mmdb_sample.zbuduj(GEO_ASN, typ="DBIP-ASN-Lite"))
    return katalog


class PodstawaOdwiedzin(PrzypadekZKatalogiem):
    """Katalog dzienników `logi/proj/produkcja/caddy/`, plik Caddy z witrynami example.pl, panel.example.pl i test.example.pl."""

    def setUp(self) -> None:
        super().setUp()
        zalozenie = mock.patch.object(modul_dziennika.dziennik, "_wyslij", lambda poziom, tekst: None)
        zalozenie.start()
        self.addCleanup(zalozenie.stop)
        self.zegar = FalszywyZegar(float(POCZATEK + 86400 * 10))
        self.logi = self.katalog / "logi"
        self.dziennik = self.logi / "proj" / "produkcja" / "caddy" / "example.access.log"
        self.dziennik.parent.mkdir(parents=True)
        self.caddyfile = self.katalog / "Caddyfile"
        self.caddyfile.write_text(CADDYFILE, encoding="utf-8")
        self.bazy: list[Baza] = []
        self.geolokalizacje: list[Geolokalizacja] = []
        self.addCleanup(self._zamknij)

    def _zamknij(self) -> None:
        for geo in self.geolokalizacje:
            geo.zamknij()
        for baza in self.bazy:
            baza.zamknij()

    def ustawienia(self, **pola: Any) -> Odwiedziny:
        podstawa = {"wlaczone": True, "katalogi_dziennikow": (self.logi,), "konfiguracje_caddy": (self.caddyfile,), "witryny": ("example.pl", "www.example.pl")}
        return Odwiedziny(**{**podstawa, **pola})

    def baza(self, katalog: str = "dane") -> Baza:
        baza = Baza(self.katalog / katalog)
        self.bazy.append(baza)
        return baza

    def geo(self, katalog: str = "geo", zapisz: bool = True) -> Geolokalizacja:
        sciezka = zapisz_geo(self.katalog / katalog) if zapisz else self.katalog / katalog
        geo = Geolokalizacja(sciezka)
        self.geolokalizacje.append(geo)
        return geo

    def zbieracz(self, baza: Baza | None = None, geo: Geolokalizacja | None = None, rozwiaz: Any = None, katalog_logow: Path | None = None, **pola: Any) -> Zbieracz:
        # Bez podanego rozwiązywacza testy nie odpytują prawdziwego DNS.
        argumenty: dict[str, Any] = {"zegar": self.zegar, "rozwiaz": rozwiaz or (lambda ip: None), "katalog_logow": katalog_logow}
        return Zbieracz(baza or self.baza(), self.ustawienia(**pola), geo, **argumenty)
