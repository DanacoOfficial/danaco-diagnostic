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
    potwierdzenie: dict[str, str] | None = None
    krytyczne: str | None = None


def potwierdzenie_wpisem(slowo: str, zdanie: str) -> dict[str, str]:
    return {"wpisz": slowo, "tekst": f"{zdanie}: {slowo}"}
