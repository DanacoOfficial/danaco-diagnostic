"""Uruchamianie poleceń systemowych bez powłoki: stałe środowisko, limit czasu, wynik jako kod wyjścia i tekst wyjścia."""

import subprocess

from .bledy import BladLimituCzasu, BladPolecenia

SRODOWISKO_POLECEN = {
    "LC_ALL": "C",
    "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
    "SYSTEMD_COLORS": "0",
    "SYSTEMD_PAGER": "",
}


def _uruchom(argv: list[str], czas_s: float, strumien_bledow: int) -> tuple[int, str]:
    try:
        wynik = subprocess.run(
            argv, stdout=subprocess.PIPE, stderr=strumien_bledow, timeout=czas_s, env=SRODOWISKO_POLECEN, stdin=subprocess.DEVNULL, check=False,
        )
    except FileNotFoundError as blad:
        raise BladPolecenia(f"Polecenie {argv[0]} nie jest zainstalowane na tym serwerze.") from blad
    except subprocess.TimeoutExpired as blad:
        raise BladLimituCzasu(f"Polecenie {argv[0]} nie odpowiedziało w ciągu {czas_s:g} s.") from blad
    except OSError as blad:
        raise BladPolecenia(f"Nie udało się uruchomić polecenia {argv[0]} ({blad.strerror}).") from blad
    return wynik.returncode, wynik.stdout.decode("utf-8", errors="replace")


def polecenie_systemowe(argv: list[str], czas_s: float) -> tuple[int, str]:
    return _uruchom(argv, czas_s, subprocess.DEVNULL)


def polecenie_systemowe_z_bledami(argv: list[str], czas_s: float) -> tuple[int, str]:
    """Jak `polecenie_systemowe`, ale wynik zawiera też komunikaty błędów (np. `sshd -t` pisze je tylko na stderr)."""
    return _uruchom(argv, czas_s, subprocess.STDOUT)
