"""Zapis plików stanu: atomowy (plik tymczasowy w tym samym katalogu, potem podmiana)."""

import contextlib
import os
from pathlib import Path


def zapisz_atomowo(sciezka: Path, tresc: str | bytes, tryb: int = 0o644) -> None:
    sciezka.parent.mkdir(parents=True, exist_ok=True)
    tymczasowy = sciezka.with_name(f".{sciezka.name}.{os.getpid()}.tmp")
    deskryptor = os.open(tymczasowy, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, tryb)
    try:
        with os.fdopen(deskryptor, "wb") as plik:
            plik.write(tresc.encode("utf-8") if isinstance(tresc, str) else tresc)
        os.chmod(tymczasowy, tryb)
        os.replace(tymczasowy, sciezka)
    except BaseException:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(tymczasowy)
        raise
