# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Klient magazynu zgodnego z S3 (Hugging Face, `huggingface-s3.env`, zmienne `DANACO_AWS_*`; to nie AWS): podpis SigV4, zasobniki, obiekty, rozmiar i liczba obiektów.

Klucze czyta usługa przy każdym wywołaniu; punkt końcowy i region biorą się ze zmiennych z `ENDPOINT` i `REGION` w nazwie, a bez nich z wartości
domyślnych (`https://s3.hf.co`, `us-east-1`). Adresowanie jest ścieżkowe (`/zasobnik/klucz`). W chmurze nie ma kosza: usunięty obiekt znika bezpowrotnie.
Podpis i ścieżki są zbudowane tak, jak wymaga specyfikacja SigV4 dla S3 (ścieżka kodowana raz, ciało jako skrót SHA-256 albo UNSIGNED-PAYLOAD niedozwolone).
"""

from __future__ import annotations

import hashlib
import hmac
import re
import time
import xml.etree.ElementTree as ET
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote, urlsplit

from .cloud_http import CloudError, HttpRequest, HttpResponse, Transport, error_from_status, read_env_file, require

DEFAULT_ENDPOINT = "https://s3.hf.co"
DEFAULT_REGION = "us-east-1"
BUCKET_NAME = re.compile(r"^[a-z0-9][a-z0-9._-]{1,61}[a-z0-9]$")
EMPTY_HASH = hashlib.sha256(b"").hexdigest()
PAGE_KEYS = 1000
MAX_KEY_BYTES = 1024
CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def check_bucket(name: Any) -> str:
    if not isinstance(name, str) or not BUCKET_NAME.fullmatch(name) or ".." in name:
        raise CloudError("dane-niepoprawne", "Nazwa zasobnika jest niepoprawna.")
    return name


def check_key(key: Any, allow_prefix: bool = False) -> str:
    if not isinstance(key, str) or (not key and not allow_prefix) or len(key.encode("utf-8")) > MAX_KEY_BYTES or CONTROL.search(key):
        raise CloudError("dane-niepoprawne", "Klucz obiektu jest pusty, za długi albo zawiera znaki sterujące.")
    return key


def _encode(value: str) -> str:
    return quote(value, safe="-_.~")


def sign_headers(method: str, url: str, headers: dict[str, str], payload_hash: str, access: str, secret: str, region: str, now: datetime) -> dict[str, str]:
    """Nagłówki podpisane SigV4 (usługa `s3`): `host`, `x-amz-content-sha256`, `x-amz-date` i wszystkie nagłówki z `headers` podpisane razem."""
    parts = urlsplit(url)
    stamp, day = now.strftime("%Y%m%dT%H%M%SZ"), now.strftime("%Y%m%d")
    all_headers = {name.lower(): value.strip() for name, value in headers.items()}
    all_headers.update({"host": parts.netloc, "x-amz-content-sha256": payload_hash, "x-amz-date": stamp})
    signed = ";".join(sorted(all_headers))
    canonical_headers = "".join(f"{name}:{all_headers[name]}\n" for name in sorted(all_headers))
    query_pairs = sorted((_encode(unquote(k)), _encode(unquote(v))) for k, v in (pair.partition("=")[::2] for pair in parts.query.split("&") if pair))
    canonical_query = "&".join(f"{k}={v}" for k, v in query_pairs)
    path = parts.path or "/"
    canonical = "\n".join((method, path, canonical_query, canonical_headers, signed, payload_hash))
    scope = f"{day}/{region}/s3/aws4_request"
    to_sign = "\n".join(("AWS4-HMAC-SHA256", stamp, scope, hashlib.sha256(canonical.encode()).hexdigest()))
    key = ("AWS4" + secret).encode()
    for piece in (day, region, "s3", "aws4_request"):
        key = hmac.new(key, piece.encode(), hashlib.sha256).digest()
    signature = hmac.new(key, to_sign.encode(), hashlib.sha256).hexdigest()
    result = {name: value for name, value in all_headers.items() if name != "host"}
    result["Authorization"] = f"AWS4-HMAC-SHA256 Credential={access}/{scope}, SignedHeaders={signed}, Signature={signature}"
    return result


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _xml(body: bytes) -> ET.Element:
    if b"<!DOCTYPE" in body[:2048] or b"<!ENTITY" in body[:4096]:
        raise CloudError("chmura-blad", "Odpowiedź magazynu zawiera niedozwoloną deklarację XML.")
    try:
        root = ET.fromstring(body)
    except ET.ParseError:
        raise CloudError("chmura-blad", "Magazyn zwrócił odpowiedź, której nie da się odczytać.") from None
    for element in root.iter():
        element.tag = element.tag.rpartition("}")[2]
    return root


def _text(element: ET.Element, name: str) -> str | None:
    found = element.find(name)
    return found.text if found is not None else None


def _iso(value: str | None) -> str | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return None


class S3Client:
    def __init__(self, env_file: Path, transport: Transport, clock: Callable[[], float] = time.time, timeout_s: float = 20.0,
                 max_objects: int = 20000, buckets: tuple[str, ...] = ()) -> None:
        self._env_file = env_file
        self._transport = transport
        self._clock = clock
        self._timeout_s = timeout_s
        self._max_objects = max_objects
        self._buckets = buckets

    def _credentials(self) -> tuple[str, str, str, str]:
        values = read_env_file(self._env_file)
        access, secret = require(values, ("DANACO_AWS_ACCESS_KEY_ID", "DANACO_AWS_SECRET_ACCESS_KEY"), self._env_file)
        endpoint = next((v for k, v in values.items() if "ENDPOINT" in k and v.startswith("https://")), DEFAULT_ENDPOINT)
        region = next((v for k, v in values.items() if "REGION" in k and re.fullmatch(r"[a-z0-9-]{2,30}", v)), DEFAULT_REGION)
        return endpoint.rstrip("/"), region, access, secret

    def host(self) -> str:
        return urlsplit(self._credentials()[0]).netloc

    def _url(self, endpoint: str, bucket: str | None, key: str | None, query: dict[str, str] | None) -> str:
        path = "/" + ("/".join([bucket] + ([_encode_path(key)] if key is not None else [])) if bucket else "")
        # Sam punkt końcowy bez zasobnika: `/`; zasobnik: `/zasobnik`; obiekt: `/zasobnik/klucz` (klucz kodowany raz, ukośniki zostają).
        pairs = "&".join(f"{_encode(k)}={_encode(v)}" for k, v in sorted((query or {}).items()))
        return endpoint + path + (("?" + pairs) if pairs else "")

    def request(self, method: str, bucket: str | None = None, key: str | None = None, query: dict[str, str] | None = None, headers: dict[str, str] | None = None,
                body: bytes | None = None, body_file: Path | None = None, stream: bool = False, ok: tuple[int, ...] = (200,)) -> HttpResponse:
        endpoint, region, access, secret = self._credentials()
        url = self._url(endpoint, bucket, key, query)
        payload_hash = file_hash(body_file) if body_file is not None else (hashlib.sha256(body).hexdigest() if body else EMPTY_HASH)
        signed = sign_headers(method, url, headers or {}, payload_hash, access, secret, region, datetime.fromtimestamp(self._clock(), timezone.utc))
        response = self._transport(HttpRequest(method, url, signed, body, body_file, self._timeout_s, stream))
        if response.status in ok:
            return response
        response.close()
        raise self._error(response)

    @staticmethod
    def _error(response: HttpResponse) -> CloudError:
        code = message = None
        if response.body:
            try:
                root = _xml(response.body)
                code, message = _text(root, "Code"), _text(root, "Message")
            except CloudError:
                pass
        detail = " ".join(x for x in (code, message) if x)
        if response.status == 404 or code in ("NoSuchKey", "NoSuchBucket"):
            return error_from_status("Magazyn S3", 404, detail)
        if response.status in (401, 403) or code in ("AccessDenied", "SignatureDoesNotMatch", "InvalidAccessKeyId"):
            return error_from_status("Magazyn S3", 403, detail)
        return error_from_status("Magazyn S3", response.status, detail)

    # --- odczyty ----------------------------------------------------------------------------------------

    def list_buckets(self) -> list[dict[str, Any]]:
        try:
            root = _xml(self.request("GET").body)
            return [{"nazwa": _text(b, "Name"), "utworzono": _iso(_text(b, "CreationDate"))} for b in root.iter("Bucket") if _text(b, "Name")]
        except CloudError as error:
            if error.kod == "chmura-odmowa" and self._buckets:
                return [{"nazwa": name, "utworzono": None} for name in self._buckets]
            raise

    def bucket_stats(self, bucket: str) -> dict[str, Any]:
        """Liczba obiektów i rozmiar (suma `Size` z listy, do `max_objects`); więcej obiektów oznacza wynik „co najmniej”."""
        count = size = 0
        newest: str | None = None
        token: str | None = None
        truncated = False
        while True:
            query = {"list-type": "2", "max-keys": str(PAGE_KEYS)}
            if token:
                query["continuation-token"] = token
            root = _xml(self.request("GET", check_bucket(bucket), query=query).body)
            for item in root.iter("Contents"):
                count += 1
                size += int(_text(item, "Size") or 0)
                modified = _iso(_text(item, "LastModified"))
                if modified and (newest is None or modified > newest):
                    newest = modified
            truncated = (_text(root, "IsTruncated") or "").lower() == "true"
            token = _text(root, "NextContinuationToken")
            if not truncated or not token:
                truncated = truncated and bool(token)
                break
            if count >= self._max_objects:
                break
        return {"liczba": count, "rozmiar_b": size, "co_najmniej": truncated, "ostatnia_zmiana": newest}

    def list_objects(self, bucket: str, prefix: str = "", token: str | None = None, limit: int = 200) -> dict[str, Any]:
        """Jedna strona listy z ukośnikiem jako separatorem: katalogi (`CommonPrefixes`) i pliki, z tokenem następnej strony."""
        query = {"list-type": "2", "delimiter": "/", "max-keys": str(max(1, min(limit, PAGE_KEYS)))}
        if prefix:
            query["prefix"] = check_key(prefix, allow_prefix=True)
        if token:
            query["continuation-token"] = token[:2048]
        root = _xml(self.request("GET", check_bucket(bucket), query=query).body)
        folders = [{"nazwa": _text(p, "Prefix")} for p in root.iter("CommonPrefixes") if _text(p, "Prefix")]
        files = [{"klucz": _text(c, "Key"), "rozmiar_b": int(_text(c, "Size") or 0), "zmieniono": _iso(_text(c, "LastModified")), "etag": (_text(c, "ETag") or "").strip('"') or None}
                 for c in root.iter("Contents") if _text(c, "Key") and _text(c, "Key") != prefix]
        more = (_text(root, "IsTruncated") or "").lower() == "true"
        return {"zasobnik": bucket, "prefiks": prefix, "katalogi": folders, "pliki": files, "dalej": _text(root, "NextContinuationToken") if more else None}

    def head(self, bucket: str, key: str) -> dict[str, Any] | None:
        """Metadane obiektu albo `None`, gdy go nie ma."""
        try:
            response = self.request("HEAD", check_bucket(bucket), check_key(key))
        except CloudError as error:
            if error.kod == "chmura-nie-ma":
                return None
            raise
        headers = response.headers
        return {"rozmiar_b": int(headers.get("content-length") or 0), "etag": (headers.get("etag") or "").strip('"') or None, "typ": headers.get("content-type"),
                "zmieniono": headers.get("last-modified")}

    def open_object(self, bucket: str, key: str) -> HttpResponse:
        """Strumień treści obiektu (do pobrania); wołający zamyka odpowiedź."""
        return self.request("GET", check_bucket(bucket), check_key(key), stream=True)

    # --- zmiany (tylko przez akcje z potwierdzeniem) ------------------------------------------------------

    def put_file(self, bucket: str, key: str, path: Path, content_type: str = "application/octet-stream") -> None:
        size = path.stat().st_size
        self.request("PUT", check_bucket(bucket), check_key(key), headers={"content-length": str(size), "content-type": content_type}, body_file=path, ok=(200, 201))

    def delete(self, bucket: str, key: str) -> None:
        self.request("DELETE", check_bucket(bucket), check_key(key), ok=(200, 204))


def _encode_path(key: str) -> str:
    return "/".join(_encode(part) for part in key.split("/"))
