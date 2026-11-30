# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Opis akcji dla okna potwierdzenia, wspólny dla obszarów zarządzania serwerem."""

from typing import NamedTuple


class OpisAkcji(NamedTuple):
    opis: str
    ostrzezenia: list[str]
    ryzyko: str
    ryzyko_powod: str
    odwracalne: str
    cofniecie: str
    szczegoly: list[tuple[str, str]]
    krytyczne: str | None = None
    # Zmiana dotyka straży krytycznej: wykonanie wymaga ponownego podania hasła Danaco Official także w zalogowanej sesji (np. edytor hooków).
    wymaga_hasla: bool = False
