# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Mock API dostawców chmury (OVH, Cloudflare, S3 Hugging Face) do testów strony „Chmura” bez sieci.

`MockCloud` jest transportem (`Transport`): przyjmuje `HttpRequest`, zapisuje wywołania i oddaje `HttpResponse` z danych w pamięci. Sprawdza też to, co
ma znaczenie dla bezpieczeństwa: podpis OVH liczy od nowa z kluczy próbnych, Cloudflare odpowiada 403 tokenom bez uprawnień (zarządca tokenów nie dostaje
żadnego zapytania), a S3 odrzuca zapytanie bez nagłówka Authorization. Klucze w plikach próbnych są sztuczne (`ENV_*`).
"""

from __future__ import annotations

import hashlib
import json
import re
import xml.sax.saxutils as xml_escape
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit

from danaco_diagnostic.cloud_http import HttpRequest, HttpResponse

NOW = 1_792_605_600.0  # 2026-10-21 18:00:00 UTC
OVH_AK, OVH_AS, OVH_CK = "ak-probny", "as-probny-tajny", "ck-probny-tajny"
CF_TOKEN_READ = "cf-token-odczyt-tajny"
CF_TOKEN_ANALYTICS = "cf-token-analityka-tajny"
CF_TOKEN_MANAGER = "cf-token-zarzadca-tajny"
S3_ACCESS, S3_SECRET = "AKIAPROBNYDOSTEP", "s3-sekret-probny-tajny"
ZONE_A, ZONE_B = "a" * 32, "b" * 32
REC_APEX, REC_WWW, REC_MAIL, REC_MX, REC_SPF, REC_TEST = "1" * 32, "2" * 32, "3" * 32, "4" * 32, "5" * 32, "6" * 32
ACCOUNT = "c" * 32
SECRET_VALUES = (OVH_AS, OVH_CK, CF_TOKEN_READ, CF_TOKEN_ANALYTICS, CF_TOKEN_MANAGER, S3_SECRET)

OVH_ENV = f"export OVH_ENDPOINT=ovh-eu\nexport OVH_AK={OVH_AK}\nexport OVH_AS={OVH_AS}\nexport OVH_CK={OVH_CK}\n"
CLOUDFLARE_ENV = (f"# tokeny Cloudflare (próbne)\nexport CF_TOKEN_MANAGER={CF_TOKEN_MANAGER}\nexport CF_API_TOKEN_ANALYTICS={CF_TOKEN_ANALYTICS}\n"
                  f"export CF_API_TOKEN={CF_TOKEN_READ}\nexport CF_ACCOUNT_ID={ACCOUNT}\n")
S3_ENV = f"# magazyn S3 (próbny)\nexport DANACO_AWS_ACCESS_KEY_ID={S3_ACCESS}\nexport DANACO_AWS_SECRET_ACCESS_KEY={S3_SECRET}\nexport DANACO_AWS_REGION=us-east-1\n"


def write_env_files(directory: Path) -> dict[str, Path]:
    files = {"ovh": directory / "ovh.env", "cloudflare": directory / "cloudflare.env", "s3": directory / "huggingface-s3.env"}
    for name, text in (("ovh", OVH_ENV), ("cloudflare", CLOUDFLARE_ENV), ("s3", S3_ENV)):
        files[name].write_text(text, encoding="utf-8")
        files[name].chmod(0o600)
    return files


def _response(status: int, data: Any) -> HttpResponse:
    return HttpResponse(status, {"content-type": "application/json"}, json.dumps(data).encode())


def _xml(status: int, body: str, headers: dict[str, str] | None = None) -> HttpResponse:
    return HttpResponse(status, {"content-type": "application/xml", **(headers or {})}, body.encode())


class MockCloud:
    """Dane: serwer dedykowany z odnowieniem za 15 dni, VPS, trzy domeny (jedna wygasła), udział NAS-HA zapełniony w 91 %, dwie strefy Cloudflare, dwa zasobniki S3."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []
        self.tokens_used: list[str] = []
        self.deny_ovh: set[str] = {"/veeamCloudConnect"}
        self.deny_cloudflare_analytics = False
        # Edycja DNS: prawo zapisu tokenu, odczyt polityk tokenu ("dns" = ma DNS Write, "no-dns", "denied" = nie da się odczytać), data ważności, zapisy do kontroli, zepsucie zapisu.
        self.dns_edit = True
        self.token_details = "dns"
        self.token_expires = "2026-11-01T14:50:13Z"
        self.writes: list[tuple[str, str, Any]] = []
        self.corrupt_after_write = False
        self.records: dict[str, list[dict[str, Any]]] = {
            ZONE_A: [
                {"id": REC_APEX, "type": "A", "name": "e-kancelaria.app", "content": "203.0.113.5", "proxied": True, "ttl": 1},
                {"id": REC_WWW, "type": "CNAME", "name": "www.e-kancelaria.app", "content": "e-kancelaria.app", "proxied": True, "ttl": 1},
                {"id": REC_MAIL, "type": "A", "name": "mail.e-kancelaria.app", "content": "203.0.113.6", "proxied": False, "ttl": 300},
                {"id": REC_MX, "type": "MX", "name": "e-kancelaria.app", "content": "route1.mx.cloudflare.net", "priority": 10, "ttl": 1},
                {"id": REC_SPF, "type": "TXT", "name": "e-kancelaria.app", "content": "v=spf1 include:_spf.mx.cloudflare.net ~all", "ttl": 1},
                {"id": REC_TEST, "type": "A", "name": "test.e-kancelaria.app", "content": "203.0.113.9", "proxied": False, "ttl": 300, "comment": "stary test"},
            ],
            ZONE_B: [],
        }
        self.fail_after: int | None = None
        self.objects: dict[str, dict[str, bytes]] = {
            "danaco-modele": {"modele/bielik.gguf": b"x" * 5000, "modele/pllum.gguf": b"y" * 7000, "readme.txt": b"opis"},
            "danaco-zbiory": {"zbiory/a/1.jsonl": b"1", "zbiory/a/2.jsonl": b"22", "zbiory/b.jsonl": b"333"},
        }
        for index in range(30):
            self.objects["danaco-zbiory"][f"archiwum/plik-{index:03d}.bin"] = b"z" * (index + 1)
        self.s3_auth: list[str] = []

    # --- wejście ----------------------------------------------------------------------------------------

    def __call__(self, request: HttpRequest) -> HttpResponse:
        parts = urlsplit(request.url)
        self.calls.append((request.method, request.url))
        if self.fail_after is not None and len(self.calls) > self.fail_after:
            from danaco_diagnostic.cloud_http import CloudError
            raise CloudError("chmura-niedostepny", "Dostawca chmury nie odpowiada. Spróbuj za chwilę.")
        if parts.netloc.endswith("api.ovh.com"):
            return self._ovh(request, parts)
        if parts.netloc == "api.cloudflare.com":
            return self._cloudflare(request, parts)
        if parts.netloc == "s3.hf.co":
            return self._s3(request, parts)
        return _response(404, {"message": "nieznany host " + parts.netloc})

    # --- OVH ----------------------------------------------------------------------------------------------

    def _ovh(self, request: HttpRequest, parts: Any) -> HttpResponse:
        path = parts.path.removeprefix("/1.0")
        if path == "/auth/time":
            return _response(200, int(NOW))
        headers = request.headers
        expected = "$1$" + hashlib.sha1("+".join((OVH_AS, OVH_CK, request.method, request.url, "", headers.get("X-Ovh-Timestamp", ""))).encode()).hexdigest()
        if headers.get("X-Ovh-Application") != OVH_AK or headers.get("X-Ovh-Consumer") != OVH_CK or headers.get("X-Ovh-Signature") != expected:
            return _response(403, {"message": "Invalid signature", "class": "Client::Forbidden"})
        if any(path == p or path.startswith(p + "/") for p in self.deny_ovh):
            return _response(403, {"message": "This call has not been granted", "class": "Client::Forbidden"})
        query = parse_qs(parts.query)
        data = {
            "/me": {"nichandle": "dn12345-ovh", "organisation": "Danaco", "country": "PL", "currency": {"code": "PLN"}},
            "/dedicated/server": ["ns3001234.ip-51-77-1.eu"],
            "/dedicated/server/ns3001234.ip-51-77-1.eu": {"name": "ns3001234.ip-51-77-1.eu", "reverse": "danaco-server", "state": "ok", "datacenter": "sbg3",
                                                          "ip": "51.77.1.10", "os": "ubuntu2604-server_64", "commercialRange": "advance-1", "monitoring": True},
            "/dedicated/server/ns3001234.ip-51-77-1.eu/serviceInfos": {"expiration": "2026-11-05", "creation": "2024-01-10", "status": "ok",
                                                                         "renew": {"automatic": False, "deleteAtExpiration": False}},
            "/vps": ["vps-abc.vps.ovh.net"],
            "/vps/vps-abc.vps.ovh.net": {"name": "vps-abc.vps.ovh.net", "displayName": "danaco-vps", "state": "running", "zone": "Region OpenStack: os-gra3",
                                         "model": {"name": "vps-starter"}, "vcore": 1, "memoryLimit": 2048},
            "/vps/vps-abc.vps.ovh.net/serviceInfos": {"expiration": "2027-02-01", "creation": "2025-02-01", "status": "ok", "renew": {"automatic": True}},
            "/domain": ["danaco-group.pl", "danaco-nexus.pl", "nexus.mail.pl"],
            "/domain/danaco-group.pl/serviceInfos": {"expiration": "2026-12-30", "status": "ok", "renew": {"automatic": True}},
            "/domain/danaco-nexus.pl/serviceInfos": {"expiration": "2026-10-10", "status": "expired", "renew": {"automatic": False}},
            "/domain/nexus.mail.pl/serviceInfos": {"expiration": "2027-03-01", "status": "ok", "renew": {"automatic": True}},
            "/dedicated/nasha": ["zpool-12345"],
            "/dedicated/nasha/zpool-12345": {"customName": "udzial-ovh-danaco", "datacenter": "sbg3", "diskType": "hdd", "zpoolSize": 1000},
            "/dedicated/nasha/zpool-12345/partition": ["kopie"],
            "/dedicated/nasha/zpool-12345/partition/kopie": {"partitionName": "kopie", "partitionDescription": "Kopie zapasowe", "protocol": "NFS", "size": 1000},
            "/dedicated/nasha/zpool-12345/partition/kopie/use": {"used": {"unit": "GB", "value": 880}, "usedbysnapshots": {"unit": "GB", "value": 30}, "size": {"unit": "GB", "value": 1000}},
            "/veeamCloudConnect": ["vcc-1"],
            "/cloud/project": [],
            "/me/bill": ["FR1", "FR2", "FR3"],
            "/me/bill/FR1": {"date": "2026-10-03T08:00:00+02:00", "priceWithTax": {"value": 123.0, "currencyCode": "PLN"}, "pdfUrl": "https://www.ovh.com/cgi-bin/order/facture.pdf?reference=FR1"},
            "/me/bill/FR2": {"date": "2026-10-12T08:00:00+02:00", "priceWithTax": {"value": 27.5, "currencyCode": "PLN"}},
            "/me/bill/FR3": {"date": "2026-09-03T08:00:00+02:00", "priceWithTax": {"value": 120.0, "currencyCode": "PLN"}},
        }
        if path == "/me/bill" and "date.from" not in query:
            return _response(400, {"message": "brak date.from"})
        return _response(200, data[path]) if path in data else _response(404, {"message": "The requested object (" + path + ") does not exist"})

    # --- Cloudflare ------------------------------------------------------------------------------------------

    def _cloudflare(self, request: HttpRequest, parts: Any) -> HttpResponse:
        token = request.headers.get("Authorization", "").removeprefix("Bearer ")
        self.tokens_used.append(token)
        path = parts.path.removeprefix("/client/v4")
        denied = _response(403, {"success": False, "errors": [{"code": 10000, "message": "Authentication error"}]})
        if path == "/user/tokens/verify":
            return _response(200, {"success": True, "errors": [], "result": {"id": "tok" + hashlib.md5(token.encode()).hexdigest()[:29], "status": "active", "expires_on": self.token_expires}})
        if path.startswith("/user/tokens/tok"):
            if self.token_details == "denied" or token == CF_TOKEN_MANAGER:
                return _response(403, {"success": False, "errors": [{"code": 9109, "message": "Valid user-level authentication not found"}]})
            groups = ["Zone Read", "DNS Write"] if token == CF_TOKEN_READ and self.token_details == "dns" else (["Analytics Read"] if token == CF_TOKEN_ANALYTICS else ["Zone Read"])
            return _response(200, {"success": True, "errors": [], "result": {"policies": [{"effect": "allow", "permission_groups": [{"name": g} for g in groups]}]}})
        if token == CF_TOKEN_MANAGER:
            return denied
        if path == "/graphql":
            if token != CF_TOKEN_ANALYTICS or self.deny_cloudflare_analytics:
                return denied
            body = json.loads(request.body or b"{}")
            if "firewallEventsAdaptiveGroups" in body["query"]:
                return _response(200, {"data": {"viewer": {"zones": [
                    {"zoneTag": ZONE_A, "firewallEventsAdaptiveGroups": [{"count": 40, "dimensions": {"action": "block", "source": "firewallRules"}},
                                                                          {"count": 5, "dimensions": {"action": "managed_challenge", "source": "bic"}}]},
                    {"zoneTag": ZONE_B, "firewallEventsAdaptiveGroups": []}]}}, "errors": None})
            return _response(200, {"data": {"viewer": {"zones": [
                {"zoneTag": ZONE_A, "httpRequests1dGroups": [
                    {"dimensions": {"date": "2026-10-20"}, "sum": {"requests": 1000, "cachedRequests": 700, "bytes": 5_000_000, "cachedBytes": 3_000_000, "threats": 12,
                                                                  "responseStatusMap": [{"edgeResponseStatus": 200, "requests": 900}, {"edgeResponseStatus": 404, "requests": 90}, {"edgeResponseStatus": 503, "requests": 10}]}},
                    {"dimensions": {"date": "2026-10-21"}, "sum": {"requests": 400, "cachedRequests": 300, "bytes": 1_000_000, "cachedBytes": 800_000, "threats": 3,
                                                                  "responseStatusMap": [{"edgeResponseStatus": 200, "requests": 390}, {"edgeResponseStatus": 301, "requests": 10}]}}]},
                {"zoneTag": ZONE_B, "httpRequests1dGroups": []}]}}, "errors": None})
        if token == CF_TOKEN_ANALYTICS:
            return denied  # token analityki nie czyta stref
        ok = {"success": True, "errors": [], "messages": []}
        if path == "/zones":
            return _response(200, {**ok, "result": [
                {"id": ZONE_A, "name": "e-kancelaria.app", "status": "active", "paused": False, "type": "full", "plan": {"name": "Free Website"},
                 "name_servers": ["ada.ns.cloudflare.com", "bob.ns.cloudflare.com"], "account": {"id": ACCOUNT, "name": "Danaco"}, "created_on": "2025-05-01T00:00:00Z"},
                {"id": ZONE_B, "name": "danaco-group.pl", "status": "pending", "paused": False, "type": "full", "plan": {"name": "Free Website"},
                 "name_servers": [], "account": {"id": ACCOUNT, "name": "Danaco"}, "created_on": "2026-01-01T00:00:00Z"}],
                "result_info": {"page": 1, "per_page": 100, "total_pages": 1, "total_count": 2}})
        dns = re.fullmatch(r"/zones/([0-9a-f]{32})/dns_records(?:/([0-9a-f]{32}))?", path)
        if dns and dns.group(1) in self.records:
            return self._dns(request, dns.group(1), dns.group(2), denied)
        if dns:
            return _response(404, {"success": False, "errors": [{"code": 7003, "message": "Could not route to /zones/x/dns_records"}]})
        zone_single = re.fullmatch(r"/zones/([0-9a-f]{32})", path)
        if zone_single and zone_single.group(1) in (ZONE_A, ZONE_B):
            return _response(200, {**ok, "result": {"id": zone_single.group(1), "name": "e-kancelaria.app" if zone_single.group(1) == ZONE_A else "danaco-group.pl"}})
        if path == f"/zones/{ZONE_A}/ssl/certificate_packs":
            return _response(200, {**ok, "result": [{"id": "p1", "type": "universal", "hosts": ["e-kancelaria.app", "*.e-kancelaria.app"], "status": "active",
                                                      "certificate_authority": "lets_encrypt", "certificates": [{"expires_on": "2026-11-10T00:00:00Z"}]}]})
        for key, value in (("ssl", "strict"), ("always_use_https", "on"), ("min_tls_version", "1.2")):
            if path == f"/zones/{ZONE_A}/settings/{key}":
                return _response(200, {**ok, "result": {"id": key, "value": value}})
        if path == f"/zones/{ZONE_A}/workers/routes":
            return _response(200, {**ok, "result": [{"id": "r1", "pattern": "api.e-kancelaria.app/*", "script": "e-kancelaria-api"}]})
        if path == f"/accounts/{ACCOUNT}/workers/scripts":
            return _response(200, {**ok, "result": [{"id": "e-kancelaria-api", "created_on": "2026-10-07T10:00:00Z", "modified_on": "2026-10-20T09:30:00Z", "usage_model": "standard"}]})
        if path == f"/accounts/{ACCOUNT}/subscriptions":
            return _response(200, {**ok, "result": [{"id": "s1", "state": "Paid", "price": 0, "currency": "USD", "frequency": "monthly", "rate_plan": {"public_name": "Free Website"}},
                                                     {"id": "s2", "state": "Paid", "price": 120, "currency": "USD", "frequency": "yearly", "rate_plan": {"public_name": "Workers Paid"}}]})
        return _response(404, {"success": False, "errors": [{"code": 7003, "message": "No route for the URI"}]})

    def _dns(self, request: HttpRequest, zone: str, record_id: str | None, denied: HttpResponse) -> HttpResponse:
        """Rekordy DNS strefy w pamięci: odczyt, dodanie, zmiana (PATCH), usunięcie; zapis wymaga `dns_edit` (inaczej 403 jak token bez prawa edycji)."""
        ok = {"success": True, "errors": [], "messages": []}
        records = self.records[zone]

        def out(record: dict[str, Any]) -> dict[str, Any]:
            copy = dict(record)
            if copy["type"] == "TXT":
                copy["content"] = '"' + copy["content"] + '"'  # Cloudflare zwraca TXT w cudzysłowach
            return copy

        def error(status: int, code: int, message: str) -> HttpResponse:
            return _response(status, {"success": False, "errors": [{"code": code, "message": message}]})
        if request.method == "GET":
            if record_id is None:
                return _response(200, {**ok, "result": [out(r) for r in records], "result_info": {"page": 1, "total_pages": 1, "total_count": len(records)}})
            found = next((r for r in records if r["id"] == record_id), None)
            return _response(200, {**ok, "result": out(found)}) if found else error(404, 81044, "Record does not exist.")
        body = json.loads(request.body or b"{}")
        self.writes.append((request.method, request.url.split("/client/v4")[1], body))
        if not self.dns_edit:
            return denied
        if request.method == "POST" and record_id is None:
            if any((r["type"], r["name"], r["content"]) == (body.get("type"), body.get("name"), body.get("content")) for r in records):
                return error(400, 81057, "The record already exists.")
            record = {"id": f"{len(self.writes) + 100:032x}", "type": body["type"], "name": body["name"], "content": body["content"], "ttl": body.get("ttl", 1)}
            if body["type"] in ("A", "AAAA", "CNAME"):
                record["proxied"] = bool(body.get("proxied"))
            if "priority" in body:
                record["priority"] = body["priority"]
            if body.get("comment"):
                record["comment"] = body["comment"]
            records.append(record)
        else:
            found = next((r for r in records if r["id"] == record_id), None)
            if found is None:
                return error(404, 81044, "Record does not exist.")
            if request.method == "DELETE":
                records.remove(found)
                return _response(200, {**ok, "result": {"id": record_id}})
            if request.method != "PATCH":
                return error(405, 1000, "Method not allowed")
            for api_name in ("name", "content", "ttl", "proxied", "priority", "comment"):
                if api_name in body:
                    found[api_name] = body[api_name]
            if found.get("proxied"):
                found["ttl"] = 1
            record = found
        if self.corrupt_after_write:
            record["content"] = record["content"] + "X"
        return _response(200, {**ok, "result": out(record)})

    # --- S3 ---------------------------------------------------------------------------------------------------

    def _s3(self, request: HttpRequest, parts: Any) -> HttpResponse:
        auth = request.headers.get("Authorization", "")
        self.s3_auth.append(auth)
        if S3_ACCESS not in auth or "Signature=" not in auth or "x-amz-content-sha256" not in request.headers:
            return _xml(403, "<Error><Code>AccessDenied</Code><Message>Brak podpisu</Message></Error>")
        path = [unquote(p) for p in parts.path.split("/", 2)[1:]]
        bucket = path[0] if path and path[0] else None
        key = path[1] if len(path) > 1 else None
        query = {k: v[0] for k, v in parse_qs(parts.query, keep_blank_values=True).items()}
        if bucket is None:
            names = "".join(f"<Bucket><Name>{n}</Name><CreationDate>2026-05-01T10:00:00.000Z</CreationDate></Bucket>" for n in self.objects)
            return _xml(200, f'<ListAllMyBucketsResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/"><Buckets>{names}</Buckets></ListAllMyBucketsResult>')
        if bucket not in self.objects:
            return _xml(404, "<Error><Code>NoSuchBucket</Code><Message>Brak zasobnika</Message></Error>")
        store = self.objects[bucket]
        if key is None and request.method == "GET":
            return self._s3_list(store, query)
        assert key is not None
        if request.method == "HEAD":
            if key not in store:
                return HttpResponse(404, {}, b"")
            return HttpResponse(200, {"content-length": str(len(store[key])), "etag": '"' + hashlib.md5(store[key]).hexdigest() + '"', "content-type": "application/octet-stream",
                                      "last-modified": "Tue, 20 Oct 2026 10:00:00 GMT"}, b"")
        if request.method == "GET":
            if key not in store:
                return _xml(404, "<Error><Code>NoSuchKey</Code><Message>Brak obiektu</Message></Error>")
            import io
            return HttpResponse(200, {"content-length": str(len(store[key]))}, b"", io.BytesIO(store[key]) if request.stream else None)
        if request.method == "PUT":
            store[key] = request.body_file.read_bytes() if request.body_file is not None else (request.body or b"")
            return HttpResponse(200, {"etag": '"' + hashlib.md5(store[key]).hexdigest() + '"'}, b"")
        if request.method == "DELETE":
            store.pop(key, None)
            return HttpResponse(204, {}, b"")
        return _xml(405, "<Error><Code>MethodNotAllowed</Code><Message>x</Message></Error>")

    def _s3_list(self, store: dict[str, bytes], query: dict[str, str]) -> HttpResponse:
        prefix, delimiter = query.get("prefix", ""), query.get("delimiter")
        limit = int(query.get("max-keys", "1000"))
        start = int(query.get("continuation-token", "0"))
        keys = sorted(k for k in store if k.startswith(prefix))
        folders: list[str] = []
        files: list[str] = []
        for key in keys:
            rest = key[len(prefix):]
            if delimiter and delimiter in rest:
                folder = prefix + rest.split(delimiter, 1)[0] + delimiter
                if folder not in folders:
                    folders.append(folder)
            else:
                files.append(key)
        entries = [("p", f) for f in folders] + [("k", f) for f in files]
        page = entries[start:start + limit]
        more = start + limit < len(entries)
        body = "<ListBucketResult>" + f"<IsTruncated>{'true' if more else 'false'}</IsTruncated>" + (f"<NextContinuationToken>{start + limit}</NextContinuationToken>" if more else "")
        for kind, name in page:
            body += (f"<CommonPrefixes><Prefix>{xml_escape.escape(name)}</Prefix></CommonPrefixes>" if kind == "p" else
                     f"<Contents><Key>{xml_escape.escape(name)}</Key><Size>{len(store[name])}</Size><LastModified>2026-10-20T10:00:00.000Z</LastModified><ETag>&quot;abc&quot;</ETag></Contents>")
        return _xml(200, body + "</ListBucketResult>")
