# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Kursy średnie NBP (tabela A) do przeliczania sprzedaży w walutach obcych na złote.

Reguła jak w narzędziu `nbp-kursy do-faktury` (art. 31a ustawy o VAT): kurs z ostatniego dnia z notowaniem PRZED datą transakcji.
Kursy pobiera się zakresem dat jednym zapytaniem na walutę (limit API: 367 dni), są pamiętane w pamięci i w pliku pamięci podręcznej sprzedaży.
Waluta spoza tabeli A (albo brak odpowiedzi NBP) daje `None`: transakcja zostaje bez kwoty w złotych i jest liczona osobno, a nie zerem.
"""

import json
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

ADRES_NBP = "https://api.nbp.pl/api/exchangerates/rates/a"
LIMIT_CZASU_S = 15.0
MAKS_DNI_ZAPYTANIA = 360
ZAPAS_DNI_WSTECZ = 10
BEZ_DZIESIETNYCH = {"BIF", "CLP", "DJF", "GNF", "JPY", "KMF", "KRW", "MGA", "PYG", "RWF", "UGX", "VND", "VUV", "XAF", "XOF", "XPF"}
TRZY_DZIESIETNE = {"BHD", "IQD", "JOD", "KWD", "LYD", "OMR", "TND"}

TransportNBP = Callable[[str, float], tuple[int, bytes]]


def transport_nbp(adres: str, limit_s: float) -> tuple[int, bytes]:
    try:
        with urllib.request.urlopen(adres, timeout=limit_s) as odpowiedz:
            return odpowiedz.status, odpowiedz.read(2 * 1024 * 1024)
    except urllib.error.HTTPError as blad:
        return blad.code, b""
    except (urllib.error.URLError, TimeoutError, OSError):
        return 0, b""


def dzielnik_waluty(waluta: str) -> int:
    """Ile najmniejszych jednostek Stripe (pole `amount`) przypada na jednostkę waluty."""
    kod = waluta.upper()
    if kod in BEZ_DZIESIETNYCH:
        return 1
    return 1000 if kod in TRZY_DZIESIETNE else 100


class KursyNBP:
    """Kursy średnie z pamięcią: `kursy[waluta]` to słownik data ISO → kurs (jako tekst z NBP)."""

    def __init__(self, transport: TransportNBP | None = None, zapamietane: dict[str, Any] | None = None) -> None:
        """`zapamietane` to wynik wcześniejszego `do_zapisu()`: notowania, pokryte zakresy dat i waluty bez kursu (nie są pytane ponownie)."""
        zapamietane = zapamietane or {}
        self._transport = transport or transport_nbp
        self.kursy: dict[str, dict[str, str]] = {k: dict(v) for k, v in (zapamietane.get("notowania") or {}).items() if isinstance(v, dict)}
        self._zakresy: dict[str, tuple[date, date]] = {}
        for waluta, zakres in (zapamietane.get("pokrycie") or {}).items():
            try:
                self._zakresy[waluta] = (date.fromisoformat(zakres[0]), date.fromisoformat(zakres[1]))
            except (ValueError, TypeError, IndexError):
                continue
        self._brak: set[str] = {w for w in (zapamietane.get("bez_kursu") or []) if isinstance(w, str)}
        self.bledy: list[str] = []

    def przygotuj(self, waluty: set[str], od: date, do: date) -> None:
        """Dociąga kursy każdej waluty obcej (poza PLN) dla zakresu `od`–`do` z zapasem dni wstecz na weekendy i święta; znany zakres nie jest pobierany drugi raz."""
        poczatek = od - timedelta(days=ZAPAS_DNI_WSTECZ)
        for waluta in sorted(w.upper() for w in waluty if w.upper() != "PLN"):
            if waluta in self._brak:
                continue
            znany = self._zakresy.get(waluta)
            if znany and znany[0] <= poczatek and znany[1] >= do:
                continue
            if znany and znany[0] <= poczatek:
                # Zakres sięga już wstecz tak daleko, jak trzeba: dociągamy tylko dni po ostatnim pokrytym.
                self._pobierz_zakres(waluta, znany[1] + timedelta(days=1), do)
            else:
                self._pobierz_zakres(waluta, poczatek, do)

    def _pobierz_zakres(self, waluta: str, od: date, do: date) -> None:
        wiersze: dict[str, str] = self.kursy.setdefault(waluta, {})
        kon = od
        while kon <= do:
            koniec_porcji = min(do, kon + timedelta(days=MAKS_DNI_ZAPYTANIA))
            status, tresc = self._transport(f"{ADRES_NBP}/{waluta.lower()}/{kon.isoformat()}/{koniec_porcji.isoformat()}/?format=json", LIMIT_CZASU_S)
            if status == 200:
                try:
                    dane = json.loads(tresc.decode("utf-8"))
                    for p in dane.get("rates", []):
                        wiersze[str(p["effectiveDate"])] = str(p["mid"])
                except (ValueError, KeyError, TypeError, AttributeError):
                    self.bledy.append(f"NBP: odpowiedź dla {waluta} jest nieczytelna.")
                    return
            elif status != 404:
                # 404 to zakres bez notowań (same dni wolne) albo waluta spoza tabeli A; o braku kursu waluty decyduje pusta mapa po całym zakresie.
                self.bledy.append(f"NBP: brak odpowiedzi dla {waluta}.")
                return
            kon = koniec_porcji + timedelta(days=1)
        if not wiersze:
            self._brak.add(waluta)
            self.bledy.append(f"NBP: waluta {waluta} nie ma kursu w tabeli A.")
            return
        stary = self._zakresy.get(waluta)
        self._zakresy[waluta] = (min(od, stary[0]) if stary else od, max(do, stary[1]) if stary else do)

    def kurs(self, waluta: str, dzien: date) -> tuple[Decimal, str] | None:
        """Kurs z ostatniego notowania przed `dzien` (do `ZAPAS_DNI_WSTECZ` dni wstecz) i data jego tabeli; `None`, gdy brak."""
        kod = waluta.upper()
        if kod == "PLN":
            return Decimal(1), dzien.isoformat()
        wiersze = self.kursy.get(kod)
        if not wiersze:
            return None
        for cofniecie in range(1, ZAPAS_DNI_WSTECZ + 1):
            data_tabeli = (dzien - timedelta(days=cofniecie)).isoformat()
            if data_tabeli in wiersze:
                return Decimal(wiersze[data_tabeli]), data_tabeli
        return None

    def na_zlote(self, kwota_stripe: int, waluta: str, dzien: date) -> tuple[int, Decimal | None]:
        """Kwota w groszach i użyty kurs. Brak kursu daje `(0, None)`; PLN zwraca kwotę bez zmian."""
        kod = waluta.upper()
        if kod == "PLN":
            return int(kwota_stripe), Decimal(1)
        trafienie = self.kurs(kod, dzien)
        if trafienie is None:
            return 0, None
        kurs, _ = trafienie
        zlote = Decimal(kwota_stripe) / Decimal(dzielnik_waluty(kod)) * kurs * 100
        return int(zlote.quantize(Decimal(1), rounding=ROUND_HALF_UP)), kurs

    def do_zapisu(self) -> dict[str, Any]:
        return {
            "notowania": {k: dict(sorted(v.items())[-400:]) for k, v in self.kursy.items()},
            "pokrycie": {k: [od.isoformat(), do.isoformat()] for k, (od, do) in self._zakresy.items()},
            "bez_kursu": sorted(self._brak),
        }
