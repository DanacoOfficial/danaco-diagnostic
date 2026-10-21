"""Trasy API strony „Tunel SSH” i „Terminale” (rejestrowane jednym wpisem `**connectivity_routes.trasy(self)` w serwer.py; wymagają sesji, tylko odczyt).

  POST /api/connectivity/tunnel     {"serwer"}  tunel WireGuard, jednostki i przekierowania SSH, klucze SSH połączeń, komputer w tunelu
  POST /api/connectivity/terminals  {"serwer"}  terminale Diagnostic (pamięć usługi i jednostki systemd) oraz sesje tmux/screen kont

Odczyt serwera, na którym działa usługa, idzie w jej procesie; drugi serwer odpowiada przez `danaco-diagnostic zarzadzanie-odczyt` (jak inne odczyty
zarządzania). Zmiany nie przechodzą tymi trasami: restart jednostki tunelu to akcja `restart-uslugi`, zamknięcie terminala — `zamknij-terminal`
(oba przez `akcje/przygotuj` → okno potwierdzenia → `akcje/wykonaj`), test połączeń — istniejące `POST /api/polaczenia/testuj`.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from typing import Any

from . import connectivity_terminals, connectivity_tunnel
from .uwierzytelnianie import BladAkcji

ODCZYTY = {
    "/api/connectivity/tunnel": connectivity_tunnel.ODCZYT,
    "/api/connectivity/terminals": connectivity_terminals.ODCZYT,
}


def _odczyt(handler: Any, odczyt: str) -> None:
    zadanie = handler._zadanie_akcji("connectivity")
    handler._wymagaj_sesji(aktywnosc=False)
    serwer = zadanie.get("serwer")
    if not isinstance(serwer, str) or not serwer:
        raise BladAkcji("serwer-nieznany", "Nie wskazano serwera.")
    handler._json({"ok": True, **handler.usluga.odczyty.odczytaj(serwer, odczyt, None)})


def trasy(handler: Any) -> dict[tuple[str, str], Callable[[], None]]:
    """Trasy modułu do rejestru tras usługi (jeden wpis w serwer.py)."""
    return {("POST", sciezka): partial(_odczyt, handler, odczyt) for sciezka, odczyt in ODCZYTY.items()}
