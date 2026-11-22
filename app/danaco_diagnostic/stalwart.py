# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Klient API serwera pocztowego Stalwart 0.16: JMAP z obiektami rejestru (`x:Domain`, `x:Account`) i poczta (`Email`, `Mailbox`).

API zarządzania słucha tylko na pętli zwrotnej serwera pocztowego, więc klient działa na tym serwerze. Logowanie
to HTTP Basic kontem administratora; hasło jest czytane z pliku przy każdym połączeniu i nie trafia do komunikatów błędów.
Administrator czyta i zmienia skrzynki innych kont bez ich haseł (identyfikator konta w wywołaniu JMAP).
"""

import base64
import json
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any, BinaryIO
from urllib.parse import quote

from .authentication import BladAkcji

OBSZARY_JMAP = ("urn:ietf:params:jmap:core", "urn:stalwart:jmap", "urn:ietf:params:jmap:mail")
CZAS_ZAPYTANIA_S = 30
MAKS_ODPOWIEDZ_B = 20 * 1024 * 1024
PORCJA_OBIEKTOW = 200
Transport = Callable[[str, str, dict[str, str], bytes | None, float], tuple[int, bytes]]


def transport_http(metoda: str, adres: str, naglowki: dict[str, str], tresc: bytes | None, czas_s: float) -> tuple[int, bytes]:
    zadanie = urllib.request.Request(adres, data=tresc, headers=naglowki, method=metoda)
    try:
        with urllib.request.urlopen(zadanie, timeout=czas_s) as odpowiedz:
            return odpowiedz.status, odpowiedz.read(MAKS_ODPOWIEDZ_B)
    except urllib.error.HTTPError as blad:
        with blad:
            return blad.code, blad.read(MAKS_ODPOWIEDZ_B)


class KlientStalwart:
    def __init__(self, adres: str, uzytkownik: str, plik_hasla: Path, transport: Transport = transport_http,
                 otworz: Callable[..., Any] = urllib.request.urlopen) -> None:
        self._adres = adres.rstrip("/")
        self._uzytkownik = uzytkownik
        self._plik_hasla = plik_hasla
        self._transport = transport
        self._otworz = otworz
        self._sesja: dict[str, Any] | None = None

    @property
    def uzytkownik(self) -> str:
        return self._uzytkownik

    def _naglowki(self, typ: str | None = None) -> dict[str, str]:
        try:
            haslo = self._plik_hasla.read_text(encoding="utf-8").strip()
        except OSError as blad:
            raise BladAkcji("stalwart-odmowa", "Nie można odczytać hasła administratora serwera pocztowego.") from blad
        poswiadczenie = base64.b64encode(f"{self._uzytkownik}:{haslo}".encode()).decode()
        return {"Authorization": "Basic " + poswiadczenie, **({"Content-Type": typ} if typ else {})}

    def _zadanie(self, metoda: str, sciezka: str, tresc: bytes | None = None, typ: str | None = None) -> bytes:
        try:
            status, odpowiedz = self._transport(metoda, self._adres + sciezka, self._naglowki(typ), tresc, CZAS_ZAPYTANIA_S)
        except (OSError, urllib.error.URLError) as blad:
            raise BladAkcji("stalwart-niedostepny", "Serwer pocztowy nie odpowiada. Sprawdź, czy usługa danaco-poczta działa.") from blad
        if status in (401, 403):
            raise BladAkcji("stalwart-odmowa", "Serwer pocztowy odrzucił konto administratora używane przez diagnostykę.")
        if status != 200:
            raise BladAkcji("stalwart-niedostepny", f"Serwer pocztowy odpowiedział błędem (kod {status}).")
        return odpowiedz

    def sesja(self) -> dict[str, Any]:
        if self._sesja is None:
            try:
                dane = json.loads(self._zadanie("GET", "/jmap/session"))
            except ValueError as blad:
                raise BladAkcji("stalwart-niedostepny", "Serwer pocztowy zwrócił niepoprawną odpowiedź.") from blad
            if not isinstance(dane, dict) or not isinstance(dane.get("primaryAccounts"), dict):
                raise BladAkcji("stalwart-niedostepny", "Serwer pocztowy zwrócił niepoprawną sesję.")
            self._sesja = dane
        return self._sesja

    @property
    def konto_zarzadzania(self) -> str:
        konta = self.sesja()["primaryAccounts"]
        konto = konta.get("urn:stalwart:jmap") or konta.get("urn:ietf:params:jmap:mail")
        if not isinstance(konto, str):
            raise BladAkcji("stalwart-niedostepny", "Serwer pocztowy nie podał konta zarządzania.")
        return konto

    def wywolaj(self, wywolania: list[list[Any]]) -> list[dict[str, Any]]:
        """Kolejne wywołania JMAP w jednym żądaniu; zwraca ich wyniki w tej samej kolejności, błąd metody to wyjątek."""
        tresc = json.dumps({"using": list(OBSZARY_JMAP), "methodCalls": [[n, a, str(i)] for i, (n, a) in enumerate(wywolania)]})
        try:
            odpowiedz = json.loads(self._zadanie("POST", "/jmap/", tresc.encode(), "application/json"))
            wyniki = odpowiedz["methodResponses"]
        except (ValueError, KeyError, TypeError) as blad:
            raise BladAkcji("stalwart-niedostepny", "Serwer pocztowy zwrócił niepoprawną odpowiedź.") from blad
        wynik = []
        for nazwa, dane, _ in wyniki:
            if nazwa == "error":
                if dane.get("type") in ("accountNotFound", "accountNotSupportedByMethod"):
                    raise BladAkcji("konto-nieznane", "Nie ma takiego konta na serwerze pocztowym.")
                raise BladAkcji("stalwart-blad", "Serwer pocztowy odrzucił polecenie: " + str(dane.get("description") or dane.get("type"))[:200])
            wynik.append(dane)
        return wynik

    def wszystkie(self, typ: str, wlasciwosci: list[str]) -> list[dict[str, Any]]:
        """Wszystkie obiekty rejestru danego typu (np. `x:Account`) w porcjach, ograniczeniem żądania jest 500 obiektów."""
        konto = self.konto_zarzadzania
        identyfikatory = self.wywolaj([[f"{typ}/query", {"accountId": konto}]])[0].get("ids") or []
        lista: list[dict[str, Any]] = []
        for i in range(0, len(identyfikatory), PORCJA_OBIEKTOW):
            porcja = identyfikatory[i:i + PORCJA_OBIEKTOW]
            lista += self.wywolaj([[f"{typ}/get", {"accountId": konto, "ids": porcja, "properties": wlasciwosci}]])[0].get("list") or []
        return lista

    def zmien(self, typ: str, **zmiany: Any) -> dict[str, Any]:
        """`x:Typ/set` z `create`, `update` albo `destroy`; odrzucenie którejkolwiek zmiany jest wyjątkiem z opisem serwera."""
        wynik = self.wywolaj([[f"{typ}/set", {"accountId": self.konto_zarzadzania, **zmiany}]])[0]
        for pole in ("notCreated", "notUpdated", "notDestroyed"):
            for odmowa in (wynik.get(pole) or {}).values():
                opis = str(odmowa.get("description") or odmowa.get("type") or "")[:200]
                raise BladAkcji("stalwart-blad", "Serwer pocztowy odrzucił zmianę: " + opis)
        return wynik

    def pobierz_zalacznik(self, konto: str, blob: str, nazwa: str, typ: str) -> tuple[BinaryIO, int | None]:
        """Otwarty strumień załącznika (do zamknięcia przez wołającego) i jego rozmiar, gdy serwer go podaje."""
        wzor = str(self.sesja().get("downloadUrl") or "")
        if "{blobId}" not in wzor:
            raise BladAkcji("stalwart-niedostepny", "Serwer pocztowy nie podał adresu pobierania.")
        sciezka = wzor.split("/jmap/", 1)[-1].replace("{accountId}", quote(konto, safe="")).replace("{blobId}", quote(blob, safe="")) \
            .replace("{name}", quote(nazwa or "zalacznik", safe="")).replace("{type}", quote(typ or "application/octet-stream", safe=""))
        zadanie = urllib.request.Request(self._adres + "/jmap/" + sciezka, headers=self._naglowki())
        try:
            odpowiedz = self._otworz(zadanie, timeout=CZAS_ZAPYTANIA_S)
        except urllib.error.HTTPError as blad:
            blad.close()
            raise BladAkcji("zalacznik-nieznany", "Nie znaleziono tego załącznika.") from blad
        except (OSError, urllib.error.URLError) as blad:
            raise BladAkcji("stalwart-niedostepny", "Serwer pocztowy nie odpowiada.") from blad
        dlugosc = odpowiedz.headers.get("Content-Length", "")
        return odpowiedz, int(dlugosc) if dlugosc.isdigit() else None
