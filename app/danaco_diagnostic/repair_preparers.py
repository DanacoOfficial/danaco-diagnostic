"""Przygotowawcy kolejki napraw: moduły tylko do odczytu, które ze stanu serwera i jego alarmów budują `Propozycja` (polecenie, kontrole skutku, cofnięcie, ryzyko).

Przygotowawca nie wykonuje niczego i nie zna wykonania akcji: ten moduł nie importuje `akcje`. Wykonanie następuje wyłącznie po zatwierdzeniu przez właściciela.
"""

from collections.abc import Callable
from typing import Any

from .repair_queue import Propozycja

Przygotowawca = Callable[[Any, dict[str, Any], dict[str, Any]], list[Propozycja]]
PRZYGOTOWAWCY: dict[str, Przygotowawca] = {}
