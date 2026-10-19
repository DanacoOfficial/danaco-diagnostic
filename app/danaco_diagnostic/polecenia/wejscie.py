"""Wejście poleceń: parametry operacji z pierwszego wiersza standardowego wejścia."""

import sys

MAKS_PARAMETROW_B = 4 * 1024 * 1024


def parametry_z_wejscia() -> str:
    """Parametry operacji to pierwszy wiersz standardowego wejścia (nie argument polecenia: argumenty widać w dzienniku
    sudo i systemd oraz na liście procesów, a w parametrach bywają hasła); reszta wejścia to dane operacji."""
    return sys.stdin.buffer.readline(MAKS_PARAMETROW_B).decode("utf-8", errors="replace")
