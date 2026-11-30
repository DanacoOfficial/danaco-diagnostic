# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Zapis plików stanu: atomowy (plik tymczasowy w tym samym katalogu, potem podmiana)."""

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
        os.replace(tymczasowy, nazwa, src_dir_fd=katalog_fd, dst_dir_fd=katalog_fd)
    except BaseException:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(tymczasowy, dir_fd=katalog_fd)
        raise


def zapisz_atomowo(sciezka: Path, tresc: str | bytes, tryb: int = 0o644) -> None:
    sciezka.parent.mkdir(parents=True, exist_ok=True)
    katalog = os.open(sciezka.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        zapisz_atomowo_w_katalogu(katalog, sciezka.name, tresc, tryb)
    finally:
        os.close(katalog)
