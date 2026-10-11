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
