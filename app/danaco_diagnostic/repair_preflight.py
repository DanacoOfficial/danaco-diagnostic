# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Kontrola uprawnień przed przygotowaniem naprawy (preflight): czy usługa w ogóle może wykonać czynność, której wymaga naprawa.

Przegląd dziennika napraw: `uruchom-ponownie-tunel` (15.10, `networkctl reload: … requires interactive authentication`) i `zwolnij-pamiec-podreczna` (18.10, „Jądro nie
pozwoliło zwolnić pamięci podręcznej”) kończyły się na danaco-server błędem, więc naprawa, która na danym serwerze nie przeszła próby, nie może być przygotowywana jako
gotowa: właściciel zatwierdziłby ją bez szans na skutek. Kontrola niczego nie zmienia: pyta polkit o uprawnienie (`pkcheck`) albo otwiera plik jądra do zapisu bez
zapisu (otwarcie `O_WRONLY` sprawdza prawa i montowanie tylko do odczytu, a zamknięcie bez zapisu niczego nie uruchamia).

Wynik `Preflight`: `ok` fałsz tylko wtedy, gdy odmowa jest rozstrzygająca; gdy nie da się ustalić (brak `pkcheck`, nieznany błąd), kontrola nie blokuje naprawy,
bo fałszywa odmowa odebrałaby właścicielowi działającą naprawę. Przy odmowie przygotowawcy kolejki zgłaszają „Wymaga decyzji” z powodem, a okno ręcznej naprawy
odmawia z tym samym powodem."""

from __future__ import annotations

import errno
import os
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .context import BladZrodla

POLKIT_PRZELADOWANIE_SIECI = "org.freedesktop.network1.reload"
SCIEZKA_ZRZUTU_PAMIECI = "/proc/sys/vm/drop_caches"
LIMIT_PKCHECK_S = 5.0
# Kody `pkcheck`: 0 — autoryzowane; 1 — nieautoryzowane; 2 — potrzebne uwierzytelnienie interaktywne; 3 — okno uwierzytelnienia zamknięte.
KODY_ODMOWY_POLKIT = (1, 2, 3)


@dataclass(frozen=True)
class Preflight:
    ok: bool
    rozstrzygajacy: bool
    powod: str | None = None
    szczegoly: str = ""

    def jako_slownik(self) -> dict[str, Any]:
        return {"ok": self.ok, "rozstrzygajacy": self.rozstrzygajacy, "powod": self.powod, "szczegoly": self.szczegoly}


def przeladowanie_sieci(k: Any, euid: Callable[[], int] | None = None, pid: Callable[[], int] | None = None) -> Preflight:
    """Czy usługa może przeładować sieć (`networkctl reload`, czyli akcja polkit `org.freedesktop.network1.reload`): root nie potrzebuje polkit, inne konto sprawdza `pkcheck`."""
    if (euid or os.geteuid)() == 0:
        return Preflight(True, True, szczegoly="usługa działa jako root, więc polkit nie blokuje przeładowania sieci")
    try:
        kod, tekst = k.uruchom(["pkcheck", "--action-id", POLKIT_PRZELADOWANIE_SIECI, "--process", str((pid or os.getpid)())], LIMIT_PKCHECK_S)
    except BladZrodla as blad:
        return Preflight(True, False, szczegoly=f"nie udało się zapytać polkit ({str(blad)[:120]}), więc uprawnienie nie jest sprawdzone")
    if kod == 0:
        return Preflight(True, True, szczegoly=f"polkit zezwala kontu usługi na {POLKIT_PRZELADOWANIE_SIECI}")
    if kod in KODY_ODMOWY_POLKIT:
        return Preflight(False, True, (
            f"Konto usługi diagnostyki nie ma uprawnienia polkit {POLKIT_PRZELADOWANIE_SIECI}, więc „networkctl reload” kończy się odmową "
            f"(wymaga uwierzytelnienia interaktywnego; pkcheck: kod {kod}). Naprawa tunelu przez przeładowanie sieci się nie powiedzie. "
            "Uprawnienie musi nadać administrator serwera (reguła polkit dla konta usługi), albo tunel trzeba uruchomić ręcznie."), f"pkcheck: kod {kod}")
    return Preflight(True, False, szczegoly=f"pkcheck nie dał jednoznacznej odpowiedzi (kod {kod}: {' '.join(tekst.split())[:120]}), więc uprawnienie nie jest sprawdzone")


def zrzut_pamieci_podrecznej(sciezka: str = SCIEZKA_ZRZUTU_PAMIECI) -> Preflight:
    """Czy usługa może zapisać do `drop_caches`: otwarcie pliku do zapisu bez zapisu. Brak pliku albo nieznany błąd nie jest odmową (nie wiadomo)."""
    try:
        deskryptor = os.open(sciezka, os.O_WRONLY)
    except OSError as blad:
        if blad.errno in (errno.EACCES, errno.EPERM):
            return Preflight(False, True, (
                "Konto usługi diagnostyki nie ma prawa zapisu do /proc/sys/vm/drop_caches, więc jądro odmówi zwolnienia pamięci podręcznej. "
                "Uprawnienie musi nadać administrator serwera (ustawienia jednostki usługi)."), f"open: {blad.strerror}")
        if blad.errno == errno.EROFS:
            return Preflight(False, True, (
                "Katalog /proc/sys jest dla usługi tylko do odczytu (ProtectKernelTunables w jednostce usługi), więc jądro odmówi zwolnienia pamięci podręcznej. "
                "Ustawienie jednostki musi zmienić administrator serwera."), f"open: {blad.strerror}")
        return Preflight(True, False, szczegoly=f"nie udało się sprawdzić zapisu do {sciezka} ({blad.strerror or blad}), więc uprawnienie nie jest sprawdzone")
    os.close(deskryptor)
    return Preflight(True, True, szczegoly="plik drop_caches jest do zapisu dla konta usługi")
