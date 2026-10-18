"""Zapis plików stanu, danych i sekretów: atomowy (plik tymczasowy w tym samym katalogu, `fsync`, potem podmiana i `fsync` katalogu).

Jedyne miejsce zapisu plików danych w programie (P0 B.7): zapis bez `fsync` zostawiał po utracie zasilania puste `wlasciciel.json`
czy `vapid.key` (ext4 z opóźnioną alokacją), a pliki tymczasowe o przewidywalnej nazwie dawały się podstawić dowiązaniem.
"""

import contextlib
import os
import secrets
from pathlib import Path


def zapisz_atomowo_w_katalogu(katalog_fd: int, nazwa: str, tresc: str | bytes, tryb: int = 0o644) -> None:
    """Zapis `nazwy` w katalogu o deskryptorze `katalog_fd`. Plik tymczasowy ma losową nazwę i jest tworzony wyłącznie, bez podążania
    za dowiązaniem (`O_EXCL`, `O_NOFOLLOW`), więc dowiązanie podstawione pod przewidywalną nazwę nie przekieruje zapisu."""
    tymczasowy = f".{nazwa}.{secrets.token_hex(6)}.tmp"
    deskryptor = os.open(tymczasowy, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, tryb, dir_fd=katalog_fd)
    try:
        with os.fdopen(deskryptor, "wb") as plik:
            plik.write(tresc.encode("utf-8") if isinstance(tresc, str) else tresc)
            os.fchmod(plik.fileno(), tryb)
            plik.flush()
            # Treść na dysku przed podmianą nazwy, a wpis katalogu po niej: inaczej po utracie zasilania plik docelowy bywa pusty.
            os.fsync(plik.fileno())
        os.replace(tymczasowy, nazwa, src_dir_fd=katalog_fd, dst_dir_fd=katalog_fd)
        os.fsync(katalog_fd)
    except BaseException:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(tymczasowy, dir_fd=katalog_fd)
        raise


def zapisz_atomowo(sciezka: Path, tresc: str | bytes, tryb: int = 0o644) -> None:
    """Zapis `tresci` pod `sciezka` (katalogi nadrzędne powstają w razie potrzeby) regułami `zapisz_atomowo_w_katalogu`."""
    sciezka.parent.mkdir(parents=True, exist_ok=True)
    katalog = os.open(sciezka.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        zapisz_atomowo_w_katalogu(katalog, sciezka.name, tresc, tryb)
    finally:
        os.close(katalog)
