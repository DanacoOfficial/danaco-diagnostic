"""Czas w programie: znaczniki ISO w UTC (format stanu i dziennika) i czas lokalny w strefie wyświetlania (Europe/Warsaw)."""

from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

STREFA_WYSWIETLANIA = "Europe/Warsaw"


def iso(znacznik_unix: float | None) -> str | None:
    if znacznik_unix is None:
        return None
    return datetime.fromtimestamp(znacznik_unix, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def czas_lokalny(znacznik_unix: float | None, wzor: str = "%H:%M") -> str | None:
    """Czas w strefie wyświetlania (Europe/Warsaw); gdy baza stref jest niedostępna — czas UTC z dopiskiem."""
    if znacznik_unix is None:
        return None
    try:
        return f"{datetime.fromtimestamp(znacznik_unix, ZoneInfo(STREFA_WYSWIETLANIA)):{wzor}}"
    except ZoneInfoNotFoundError:
        return f"{datetime.fromtimestamp(znacznik_unix, timezone.utc):{wzor}} UTC"


def unix_z_iso(tekst: str | None) -> float | None:
    """Odwrotność `iso`: sekundy od 1970 z czasu „RRRR-MM-DDTGG:MM:SSZ”; None dla pustej lub niepoprawnej wartości."""
    if not tekst:
        return None
    try:
        return datetime.strptime(tekst, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
    except ValueError:
        return None
