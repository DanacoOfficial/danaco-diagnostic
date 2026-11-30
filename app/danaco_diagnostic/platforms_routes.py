# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Trasy API modułu „Platformy” (jeden wpis `**platforms_routes.trasy(self)` w server.py); wszystkie tylko odczytują i wymagają sesji (jej nie przedłużają).

  GET /api/platforms/list               lista platform z oceną stanu, licznikami składników i składnikami bez platformy
  GET /api/platforms/detail?id=<id>     jedna platforma: strony i certyfikaty, usługi na obu serwerach, kontenery, bazy (stan i rozmiar), wydania, alarmy
  GET /api/platforms/services           usługi publiczne firmy (MCP, API, poczta, worker Cloudflare) z dostępnością i certyfikatem

Dane pochodzą ze stanu zbiorczego obu serwerów (`stan_zbiorczy_json`), więc odpowiedź jest tak świeża jak stan na stronie; moduł niczego nie zmienia i nie czyta sekretów.
"""

import json
import re
from collections.abc import Callable
from functools import partial
from typing import Any
from urllib.parse import parse_qs, urlsplit

from . import platforms_model
from .authentication import BladAkcji

ID_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
MAX_ID_LENGTH = 60


def _model(handler: Any) -> platforms_model.Model:
    handler._wymagaj_sesji(aktywnosc=False)
    settings = handler.usluga.ustawienia.platforms
    if not settings.enabled:
        raise BladAkcji("konfiguracja-niedostepna", "Moduł Platformy jest wyłączony w ustawieniach tego serwera (platforms.enabled).")
    raw = handler.usluga.stan_zbiorczy_json()
    if raw is None:
        raise BladAkcji("stan-niegotowy", "Usługa dopiero zbiera pierwszy stan. Spróbuj za kilka sekund.")
    try:
        state = json.loads(raw)
    except ValueError as error:
        raise BladAkcji("stan-niegotowy", "Stan serwerów jest chwilowo nieczytelny. Spróbuj za kilka sekund.") from error
    return platforms_model.build(state if isinstance(state, dict) else {}, settings)


def _list(handler: Any) -> None:
    handler._json(_model(handler).listing())


def _services(handler: Any) -> None:
    handler._json(_model(handler).services())


def _detail(handler: Any) -> None:
    handler._wymagaj_sesji(aktywnosc=False)
    identifier = (parse_qs(urlsplit(handler.path).query).get("id") or [""])[0]
    if not identifier or len(identifier) > MAX_ID_LENGTH or not ID_PATTERN.match(identifier):
        raise BladAkcji("dane-niepoprawne", "Podaj identyfikator platformy (parametr id).")
    detail = _model(handler).detail(identifier)
    if detail is None:
        raise BladAkcji("nie-ma", "Nie ma takiej platformy.")
    handler._json(detail)


def trasy(handler: Any) -> dict[tuple[str, str], Callable[[], None]]:
    """Trasy modułu do rejestru tras usługi (jeden wpis w server.py)."""
    return {
        ("GET", "/api/platforms/list"): partial(_list, handler),
        ("GET", "/api/platforms/detail"): partial(_detail, handler),
        ("GET", "/api/platforms/services"): partial(_services, handler),
    }
