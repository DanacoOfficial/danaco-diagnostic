# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Jednorazowe tokeny podglądu zmiany uprawnień: zmiana wykonuje się tylko z parametrami, które właściciel zobaczył w podglądzie.

Usługa wydaje token po podglądzie. Token wiąże serwer, ścieżkę, i-węzeł celu, parametry zmiany i liczbę wpisów z podglądu
(HMAC kluczem losowanym przy starcie usługi). Ważny jest 5 minut i zużywa się przy pierwszej próbie, także nieudanej, więc zmiana
parametrów po podglądzie kończy się odmową i wymaga nowego podglądu. Tokeny żyją tylko w pamięci: restart usługi je unieważnia.
"""

import hashlib
import hmac
import json
import secrets
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .authentication import BladAkcji

WAZNOSC_S = 300
MAKS_TOKENOW = 500
POLA_ZMIANY = ("sciezka", "wlasciciel", "grupa", "prawa", "setgid", "rekurencja", "zawartosc", "acl")


@dataclass(frozen=True)
class ZapisPodgladu:
    wygasa: float
    ino: int
    urzadzenie: int
    wpisy: int


class PodgladyUprawnien:
    def __init__(self, zegar: Callable[[], float] = time.monotonic) -> None:
        self._zegar = zegar
        self._klucz = secrets.token_bytes(32)
        self._blokada = threading.Lock()
        self._zapisy: OrderedDict[str, ZapisPodgladu] = OrderedDict()

    @staticmethod
    def _skrot(serwer: str, parametry: dict[str, Any], ino: int, urzadzenie: int, wpisy: int) -> str:
        zmiana = {k: parametry.get(k) for k in POLA_ZMIANY}
        tresc = json.dumps([serwer, zmiana, ino, urzadzenie, wpisy], ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(tresc.encode("utf-8")).hexdigest()

    def _podpis(self, identyfikator: str, skrot: str) -> str:
        return hmac.new(self._klucz, f"{identyfikator}:{skrot}".encode("ascii"), hashlib.sha256).hexdigest()

    def wydaj(self, serwer: str, parametry: dict[str, Any], wynik: dict[str, Any]) -> str:
        """Token dla zmiany opisanej `parametry` i podglądu `wynik` (pola `ino`, `dev`, `wpisy`)."""
        wpisy = sum(int(v) for v in wynik["wpisy"].values())
        ino, urzadzenie = int(wynik["ino"]), int(wynik["dev"])
        identyfikator = secrets.token_hex(8)
        teraz = self._zegar()
        with self._blokada:
            for stary in [t for t, z in self._zapisy.items() if z.wygasa <= teraz]:
                del self._zapisy[stary]
            while len(self._zapisy) >= MAKS_TOKENOW:
                self._zapisy.popitem(last=False)
            self._zapisy[identyfikator] = ZapisPodgladu(teraz + WAZNOSC_S, ino, urzadzenie, wpisy)
        return identyfikator + "." + self._podpis(identyfikator, self._skrot(serwer, parametry, ino, urzadzenie, wpisy))

    def zuzyj(self, token: Any, serwer: str, parametry: dict[str, Any]) -> ZapisPodgladu:
        """Zapis podglądu, jeśli token jest ważny i pasuje do tych parametrów; w każdym innym przypadku `BladAkcji` (token przepada)."""
        niewazny = BladAkcji("podglad-niewazny", "Podgląd wygasł albo zmiany różnią się od podglądu. Pokaż zmiany jeszcze raz.")
        if not isinstance(token, str) or token.count(".") != 1:
            raise niewazny
        identyfikator, podpis = token.split(".")
        with self._blokada:
            zapis = self._zapisy.pop(identyfikator, None)
        if zapis is None or zapis.wygasa <= self._zegar():
            raise niewazny
        oczekiwany = self._podpis(identyfikator, self._skrot(serwer, parametry, zapis.ino, zapis.urzadzenie, zapis.wpisy))
        if not hmac.compare_digest(oczekiwany.encode("ascii"), podpis.encode("utf-8", "replace")):
            raise niewazny
        return zapis
