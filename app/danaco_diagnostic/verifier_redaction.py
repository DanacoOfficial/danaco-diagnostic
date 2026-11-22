# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Filtr odpowiedzi JSON dla sesji z tokenem weryfikatora: druga warstwa po maskowaniu sekretów u źródła.

1. Wartości tekstowe pod nazwami o sekretnym znaczeniu (hasło, sekret, token, klucz API, dane uwierzytelniające, nagłówek Authorization, ciasteczko, podpis)
   są zastępowane maską; pola opisujące sekret już zamaskowany przez program (`prefix`, `last4`, `length`, `sha256_8` itd.) zostają.
2. W pozostałych tekstach maskowane są wzorce sekretów (klucze Stripe, klucze modeli, tokeny GitHub, Slack i AWS, JWT, `Bearer …`, klucz prywatny PEM,
   dane logowania w adresie URL, sam token weryfikatora).
3. Adres e-mail w `/api/profil` jest maskowany.

Celowo bez `oczyszczanie.maskuj_json`: ten filtr zasłania też identyfikatory o nazwie „klucz”, skróty commitów i nazwy obrazów, więc strony pokazywałyby maskę
zamiast danych (na rzeczywistym `/api/stan`: 137 pól niebędących sekretami, 0,67 s).
"""

import json
import re
from typing import Any

from .cleanup import DANE_UWIERZYTELNIAJACE_W_ADRESIE, KLUCZ_PRYWATNY, MASKA, WZORCE_TOKENOW
from .profile import maska_email

MASK = MASKA
MIN_SECRET_LENGTH = 16
# Nazwy pól sekretnych. Krótkie „pass”, „pwd” i „pw” tylko jako osobne człony nazwy (nie „passed”, „bypass”).
SECRET_KEY = re.compile(
    r"(?i)(?:password|passwd|passphrase|has[lł]o|sekret|secret|token|api[_-]?key|private[_-]?key|access[_-]?key|credential|authorization|cookie|signature|hmac)"
    r"|(?:^|[_.-])(?:pass|pwd|pw)(?:$|[_.-])"
)
# Pola, które program już zamaskował (opis sekretu zamiast sekretu); zostają także pod nazwą sekretną.
DESCRIPTOR_KEYS = frozenset({
    "prefix", "last4", "length", "sha256_8", "format_ok", "exists", "empty", "modified", "mode", "error", "masked", "maska", "mask", "present", "set",
})
VALUE_PATTERNS = (
    KLUCZ_PRYWATNY,
    re.compile(r"\b(?:sk|rk)_(?:live|test)_[A-Za-z0-9]{8,}"),
    re.compile(r"\bwhsec_[A-Za-z0-9]{16,}"),
    re.compile(r"\bdvt1\.[A-Za-z0-9_-]{16,}"),
    *WZORCE_TOKENOW,
    DANE_UWIERZYTELNIAJACE_W_ADRESIE,
)


class RedactionError(Exception):
    """Odpowiedź nie jest poprawnym JSON-em, więc nie da się jej przefiltrować."""


def scrub_text(text: str) -> str:
    if len(text) < MIN_SECRET_LENGTH:
        return text
    for pattern in VALUE_PATTERNS:
        text = pattern.sub(MASK, text)
    return text


def redact(value: Any, secret: bool = False) -> Any:
    """Kopia struktury z zasłoniętymi sekretami; `secret` oznacza, że wartość leży pod nazwą sekretną."""
    if isinstance(value, dict):
        result: dict[str, Any] = {}
        for key, item in value.items():
            name = key if isinstance(key, str) else str(key)
            if len(name) > 20:
                name = scrub_text(name)
            if secret and name in DESCRIPTOR_KEYS:
                result[name] = redact(item, False)
            else:
                result[name] = redact(item, secret or bool(SECRET_KEY.search(name)))
        return result
    if isinstance(value, list):
        return [redact(item, secret) for item in value]
    if isinstance(value, str):
        return MASK if secret and value else scrub_text(value)
    return value


def redact_json_bytes(body: bytes, path: str) -> bytes:
    """Odpowiedź JSON dla sesji weryfikatora po filtrze; `RedactionError`, gdy treść nie jest JSON-em."""
    try:
        data = json.loads(body)
    except ValueError as blad:
        raise RedactionError("Odpowiedź nie jest JSON-em.") from blad
    data = redact(data)
    if path == "/api/profil" and isinstance(data, dict) and isinstance(data.get("email"), str):
        data["email"] = maska_email(data["email"])
    return json.dumps(data, ensure_ascii=False).encode("utf-8")
