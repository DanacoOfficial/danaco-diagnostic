# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Nazwy kont Claude właściciela (pliki z tokenami w katalogu tokenów): wspólne dla asystenta, samokontroli i zakładki Danaco Config."""

import re
from pathlib import Path
from typing import Any


def _klucz_naturalny(nazwa: str) -> list[Any]:
    return [int(czesc) if czesc.isdigit() else czesc for czesc in re.split(r"(\d+)", nazwa)]


def nazwy_kont(katalog: Path) -> list[str]:
    """Nazwy kont Claude (plików z tokenami) w kolejności użycia (account-2 przed konto-10); katalog czyta tylko usługa."""
    try:
        pliki = [p for p in katalog.iterdir() if p.is_file() and not p.name.startswith(".") and p.stat().st_size > 0]
    except OSError:
        return []
    return [p.name for p in sorted(pliki, key=lambda p: _klucz_naturalny(p.name))]
