# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Trasy API strony „Chmura” (rejestrowane jednym wpisem `**cloud_routes.trasy(self)` w server.py); wszystkie wymagają sesji, odczyty jej nie przedłużają.

Odczyty (pamięć podręczna z czasem odczytu; `?odswiez=1` pyta dostawcę od nowa w granicach limitu zapytań):
  GET  /api/cloud/ovh                      serwery dedykowane i VPS, domeny, udziały i magazyny, rachunki, koszty miesięczne
  GET  /api/cloud/cloudflare               strefy, stan proxy, workery, analityka (ruch, zablokowane), koszty; DNS tylko do odczytu
  GET  /api/cloud/cloudflare/strefa?id=    rekordy DNS, certyfikaty, ustawienia SSL i trasy workerów jednej strefy
  GET  /api/cloud/huggingface              zasobniki S3: rozmiar i liczba obiektów
  GET  /api/cloud/obiekty?zasobnik=&prefiks=&token=   lista obiektów (strona po 200)
  GET  /api/cloud/magazyny                 zamontowane udziały sieciowe, kopie, zdalne rclone i szybkość transferów
  GET  /api/cloud/limity                   limity zapytań i czasy ważności pamięci
  GET  /api/cloud/dns/historia?strefa=     historia zmian DNS z akcją odwrotną (`cofnij`) przy każdym wpisie, który można cofnąć
  GET  /api/cloud/obiekt/plik?t=           pobranie obiektu linkiem z jednorazowym tokenem
  POST /api/cloud/obiekt/pobierz           {"zasobnik", "klucz"} → token pobrania
Zmiany idą wyłącznie oknem potwierdzenia: akcje `cloud.object.upload` i `cloud.object.delete` (`cloud_actions`) oraz `cloud.dns.create|update|delete|proxy-toggle`
(`cloud_dns_actions`, zawsze z hasłem). Żadna trasa tego modułu niczego nie zapisuje w Cloudflare ani u innych dostawców.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from functools import partial
from http import HTTPStatus
from typing import Any
from urllib.parse import parse_qs, quote, urlsplit

from .cloud_service import CloudService, service_for
from .log import dziennik
from .authentication import BladAkcji

MAX_QUERY_VALUE = 2100
OBJECTS_PER_PAGE = 200


def _query(handler: Any) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlsplit(handler.path).query).items() if v and len(v[0]) <= MAX_QUERY_VALUE}


def _state(handler: Any) -> dict[str, Any] | None:
    raw = handler.usluga.stan_zbiorczy_json()
    try:
        return json.loads(raw) if raw else None
    except ValueError:
        return None


def service(handler: Any) -> CloudService:
    cloud = service_for(handler.usluga.ustawienia, lambda: _state(handler))
    if not cloud.settings.enabled:
        raise BladAkcji("akcje-niedostepne", "Strona „Chmura” jest wyłączona w ustawieniach usługi.")
    return cloud


def _refresh(query: dict[str, str]) -> bool:
    return query.get("odswiez") == "1"


def _read(handler: Any, reader: Callable[[CloudService, dict[str, str]], dict[str, Any]]) -> None:
    handler._wymagaj_sesji(aktywnosc=False)
    handler._json(reader(service(handler), _query(handler)))


def _ovh(cloud: CloudService, query: dict[str, str]) -> dict[str, Any]:
    return cloud.ovh(_refresh(query))


def _cloudflare(cloud: CloudService, query: dict[str, str]) -> dict[str, Any]:
    return cloud.cloudflare(_refresh(query))


def _zone(cloud: CloudService, query: dict[str, str]) -> dict[str, Any]:
    return cloud.cloudflare_zone(query.get("id"), _refresh(query))


def _huggingface(cloud: CloudService, query: dict[str, str]) -> dict[str, Any]:
    return cloud.huggingface(_refresh(query))


def _objects(cloud: CloudService, query: dict[str, str]) -> dict[str, Any]:
    return cloud.objects(query.get("zasobnik"), query.get("prefiks", ""), query.get("token") or None, _refresh(query))


def _storage(cloud: CloudService, query: dict[str, str]) -> dict[str, Any]:
    return cloud.storage(_refresh(query))


def _limits(cloud: CloudService, query: dict[str, str]) -> dict[str, Any]:
    return cloud.limits()


def _dns_history(cloud: CloudService, query: dict[str, str]) -> dict[str, Any]:
    return cloud.dns_history_view(query.get("strefa"), int(query["limit"]) if query.get("limit", "").isdigit() else 50)


READS: dict[str, Callable[[CloudService, dict[str, str]], dict[str, Any]]] = {
    "/api/cloud/ovh": _ovh,
    "/api/cloud/cloudflare": _cloudflare,
    "/api/cloud/cloudflare/strefa": _zone,
    "/api/cloud/huggingface": _huggingface,
    "/api/cloud/obiekty": _objects,
    "/api/cloud/magazyny": _storage,
    "/api/cloud/limity": _limits,
    "/api/cloud/dns/historia": _dns_history,
}


def _download_token(handler: Any) -> None:
    request = handler._zadanie_akcji("cloud")
    handler._wymagaj_sesji(aktywnosc=True)
    cloud = service(handler)
    target = {"zasobnik": str(request.get("zasobnik"))[:63], "klucz": str(request.get("klucz"))[:300]}
    try:
        result = cloud.issue_download(request.get("zasobnik"), request.get("klucz"), handler.zrodlo())
    except BladAkcji as error:
        dziennik.akcja("ostrzezenie", akcja="cloud.object.download", cel=target, zrodlo=handler.zrodlo(), wynik="odmowa:" + error.kod, zdarzenie="przygotuj", komunikat=error.komunikat)
        raise
    handler._json({"ok": True, **result})


def _download_file(handler: Any) -> None:
    """Link z jednorazowym tokenem otwiera przeglądarka bez nagłówka Authorization (jak pobieranie z eksploratora); token wiąże adres źródłowy."""
    cloud = service(handler)
    token = _query(handler).get("t", "")
    entry = cloud.consume_download(token, handler.zrodlo())
    target = {"zasobnik": entry["zasobnik"], "klucz": entry["klucz"][:300]}
    try:
        response = cloud.s3().open_object(entry["zasobnik"], entry["klucz"])
    except BladAkcji as error:
        dziennik.akcja("ostrzezenie", akcja="cloud.object.download", cel=target, zrodlo=handler.zrodlo(), wynik="blad:" + error.kod, zdarzenie="wykonanie", komunikat=error.komunikat)
        raise
    size = int(response.headers.get("content-length") or 0)
    name = entry["klucz"].rsplit("/", 1)[-1] or "obiekt"
    fallback = "".join(c if c.isascii() and c.isprintable() and c not in '"\\' else "_" for c in name) or "obiekt"
    dziennik.akcja("info", akcja="cloud.object.download", cel={**target, "rozmiar_b": size}, zrodlo=handler.zrodlo(), wynik="ok", zdarzenie="wykonanie")
    try:
        handler.send_response(HTTPStatus.OK)
        handler.send_header("Content-Type", "application/octet-stream")
        if size:
            handler.send_header("Content-Length", str(size))
        handler.send_header("Content-Disposition", f"attachment; filename=\"{fallback}\"; filename*=UTF-8''{quote(name, safe='')}")
        handler.send_header("Connection", "close")
        handler.send_header("Cache-Control", "no-store")
        handler.send_header("X-Content-Type-Options", "nosniff")
        handler.end_headers()
        assert response.stream is not None
        while chunk := response.stream.read(1024 * 1024):
            handler.wfile.write(chunk)
    except (BrokenPipeError, ConnectionResetError, TimeoutError):
        pass
    finally:
        response.close()


def trasy(handler: Any) -> dict[tuple[str, str], Callable[[], None]]:
    """Trasy strony do rejestru tras usługi (jeden wpis w server.py)."""
    routes: dict[tuple[str, str], Callable[[], None]] = {("GET", path): partial(_read, handler, reader) for path, reader in READS.items()}
    routes[("POST", "/api/cloud/obiekt/pobierz")] = partial(_download_token, handler)
    routes[("GET", "/api/cloud/obiekt/plik")] = partial(_download_file, handler)
    return routes
