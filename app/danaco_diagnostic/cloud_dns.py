# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Edycja DNS w Cloudflare — logika bez sieci: pola rekordu i ich walidacja, rekordy krytyczne, porównanie przed/po, historia zmian z cofnięciem i sprawdzenie skutku w DNS.

Zapis wykonuje wyłącznie `cloud_dns_actions` (okno potwierdzenia, hasło Danaco Official, weryfikacja skutku, wpis w historii). Ten moduł niczego nie wysyła do Cloudflare.
Pola rekordu (`fields`): `typ`, `nazwa` (pełna, małymi literami), `wartosc`, `ttl` (1 = automatyczny albo 60–86400 s), `proxy` (tylko A, AAAA, CNAME), `priorytet` (tylko MX), `komentarz`.
"""

from __future__ import annotations

import ipaddress
import json
import os
import re
import secrets
import threading
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .cloud_http import CloudError
from .public_dns import BladDns, RekordMx
from .authentication import BladAkcji

TYPES = ("A", "AAAA", "CNAME", "TXT", "MX", "NS")
PROXIABLE = ("A", "AAAA", "CNAME")
LOOKUP_TYPES = ("A", "AAAA", "MX")
LABEL = r"[A-Za-z0-9_](?:[A-Za-z0-9_-]{0,61}[A-Za-z0-9_])?"
HOSTNAME = re.compile(rf"^(?:\*\.)?{LABEL}(?:\.{LABEL})*$")
CONTROL = re.compile(r"[\x00-\x1f\x7f]")
HEX32 = re.compile(r"^[0-9a-f]{32}$")
HEX16 = re.compile(r"^[0-9a-f]{16}$")
MAIL_TARGET_TYPES = ("smtp", "smtps", "imap", "imaps", "pop3", "pop3s", "sieve", "mx")
MAX_CONTENT = 2048
EDITABLE = ("nazwa", "wartosc", "ttl", "proxy", "priorytet", "komentarz")
FIELD_LABELS = {"typ": "Typ", "nazwa": "Nazwa", "wartosc": "Wartość", "ttl": "TTL", "proxy": "Proxy", "priorytet": "Priorytet", "komentarz": "Komentarz"}
ACTION_CREATE, ACTION_UPDATE, ACTION_DELETE, ACTION_PROXY = "cloud.dns.create", "cloud.dns.update", "cloud.dns.delete", "cloud.dns.proxy-toggle"


def bad(message: str) -> BladAkcji:
    return BladAkcji("zle-zadanie", message)


def full_name(name: str, zone: str) -> str:
    """Nazwa rekordu w pełnej postaci: „@” to wierzchołek strefy, nazwa względna dostaje przyrostek strefy; zawsze małe litery, bez końcowej kropki."""
    text = name.strip().lower().rstrip(".")
    zone = zone.lower()
    if text in ("", "@", zone):
        return zone
    return text if text.endswith("." + zone) else f"{text}.{zone}"


def _hostname(value: str, label: str) -> str:
    text = value.strip().rstrip(".")
    if not text or len(text) > 253 or not HOSTNAME.fullmatch(text) or "*" in text:
        raise bad(f"{label}: wpisz poprawną nazwę hosta (bez adresu URL i bez ukośników).")
    return text.lower()


def clean_fields(raw: dict[str, Any], zone: str, record_type: str) -> dict[str, Any]:
    """Sprawdzone i znormalizowane pola rekordu typu `record_type` w strefie `zone`; błąd to `BladAkcji` z komunikatem dla właściciela."""
    if record_type not in TYPES:
        raise bad("Edytować można rekordy typów " + ", ".join(TYPES) + ".")
    name = raw.get("nazwa")
    if not isinstance(name, str) or not name.strip():
        raise bad("Podaj nazwę rekordu („@” oznacza wierzchołek strefy).")
    full = full_name(name, zone)
    if len(full) > 253 or not (HOSTNAME.fullmatch(full) or full == zone):
        raise bad("Nazwa rekordu jest niepoprawna.")
    content = raw.get("wartosc")
    if not isinstance(content, str) or not content.strip() or len(content) > MAX_CONTENT or CONTROL.search(content):
        raise bad("Podaj wartość rekordu (bez znaków sterujących, najwyżej 2048 znaków).")
    content = content.strip()
    try:
        if record_type == "A":
            content = str(ipaddress.IPv4Address(content))
        elif record_type == "AAAA":
            content = str(ipaddress.IPv6Address(content))
    except ValueError:
        raise bad("Wartość rekordu " + record_type + " musi być adresem " + ("IPv4." if record_type == "A" else "IPv6.")) from None
    if record_type in ("CNAME", "MX", "NS"):
        content = _hostname(content, "Wartość")
    ttl = raw.get("ttl", 1)
    if isinstance(ttl, bool) or not isinstance(ttl, int) or not (ttl == 1 or 60 <= ttl <= 86400):
        raise bad("TTL to 1 (automatyczny) albo liczba sekund od 60 do 86400.")
    proxy = raw.get("proxy")
    if proxy is not None and not isinstance(proxy, bool):
        raise bad("Pole „proxy” musi być wartością logiczną.")
    if record_type in PROXIABLE:
        proxy = bool(proxy)
        if proxy:
            ttl = 1
    else:
        if proxy:
            raise bad("Proxy Cloudflare dotyczy tylko rekordów A, AAAA i CNAME.")
        proxy = None
    priority = raw.get("priorytet")
    if record_type == "MX":
        if isinstance(priority, bool) or not isinstance(priority, int) or not 0 <= priority <= 65535:
            raise bad("Rekord MX wymaga priorytetu (liczba 0–65535).")
    else:
        if priority not in (None, ""):
            raise bad("Priorytet dotyczy tylko rekordów MX.")
        priority = None
    comment = raw.get("komentarz")
    if comment in (None, ""):
        comment = None
    elif not isinstance(comment, str) or len(comment) > 100 or CONTROL.search(comment):
        raise bad("Komentarz ma najwyżej 100 znaków i nie może mieć znaków sterujących.")
    return {"typ": record_type, "nazwa": full, "wartosc": content, "ttl": ttl, "proxy": proxy, "priorytet": priority, "komentarz": comment}


def fields_from_record(record: dict[str, Any]) -> dict[str, Any]:
    """Pola z surowego rekordu Cloudflare (pełna wartość, TTL jako liczba)."""
    kind = str(record.get("type"))
    return {"typ": kind, "nazwa": str(record.get("name") or "").lower(), "wartosc": str(record.get("content") or ""), "ttl": int(record.get("ttl") or 1),
            "proxy": bool(record.get("proxied")) if kind in PROXIABLE else None, "priorytet": record.get("priority") if kind == "MX" else None,
            "komentarz": (str(record.get("comment")) if record.get("comment") else None)}


def api_payload(fields: dict[str, Any], only: tuple[str, ...] | None = None) -> dict[str, Any]:
    """Treść żądania do Cloudflare z pól rekordu; `only` ogranicza ją do zmienianych pól (PATCH)."""
    names = {"typ": "type", "nazwa": "name", "wartosc": "content", "ttl": "ttl", "proxy": "proxied", "priorytet": "priority", "komentarz": "comment"}
    payload: dict[str, Any] = {}
    for key, api_name in names.items():
        if only is not None and key not in only:
            continue
        value = fields.get(key)
        if value is None and key in ("proxy", "priorytet", "komentarz"):
            if key == "komentarz" and only is not None and key in only:
                payload[api_name] = ""  # usunięcie komentarza
            continue
        payload[api_name] = value
    return payload


def changed_fields(before: dict[str, Any], after: dict[str, Any]) -> tuple[str, ...]:
    return tuple(key for key in ("nazwa", "wartosc", "ttl", "proxy", "priorytet", "komentarz") if before.get(key) != after.get(key))


# --- rekordy krytyczne ---------------------------------------------------------------------------------------------------------------

def critical_reasons(fields: dict[str, Any], zone: str, protected: dict[str, str]) -> list[str]:
    """Powody, dla których zmiana tego rekordu grozi awarią poczty albo witryny; niepusta lista oznacza ryzyko wysokie."""
    kind, name, content = fields.get("typ"), str(fields.get("nazwa") or ""), str(fields.get("wartosc") or "")
    low = content.strip().strip('"').lower()
    reasons: list[str] = []
    if kind == "MX":
        reasons.append("rekord MX: wskazuje serwer przyjmujący pocztę domeny — błąd zatrzyma odbiór poczty")
    if kind == "TXT":
        if low.startswith("v=spf1"):
            reasons.append("rekord SPF: zmiana może sprawić, że poczta firmy trafi do spamu albo zostanie odrzucona")
        if "_domainkey" in name or low.startswith("v=dkim1"):
            reasons.append("rekord DKIM: bez niego poczta wychodząca traci podpis")
        if name.startswith("_dmarc.") or low.startswith("v=dmarc1"):
            reasons.append("rekord DMARC: steruje polityką odrzucania poczty")
        if name.startswith("_mta-sts.") or name.startswith("_smtp._tls."):
            reasons.append("rekord MTA-STS / TLS-RPT: dotyczy szyfrowania poczty")
    if kind == "NS" and name == zone:
        reasons.append("delegacja strefy: błędny rekord NS może wyłączyć całą domenę")
    if kind in ("A", "AAAA", "CNAME"):
        host = name
        hit = protected.get(host)
        wildcard = protected.get("*." + host.split(".", 1)[1]) if "." in host else None
        reason = hit or wildcard
        if reason:
            reasons.append(f"host {host}: {reason}")
        if name == zone and kind != "NS" and not reason:
            reasons.append("wierzchołek strefy: adres głównej domeny")
    return reasons


def mail_proxy_warning(fields: dict[str, Any], protected: dict[str, str]) -> str | None:
    """Włączenie proxy dla hosta poczty przerywa SMTP/IMAP (Cloudflare proxy przepuszcza tylko HTTP/HTTPS)."""
    reason = protected.get(str(fields.get("nazwa") or ""), "")
    if fields.get("proxy") and reason.startswith(("poczta", "domena poczty")):
        return "Włączenie proxy dla hosta poczty przerwie SMTP i IMAP: proxy Cloudflare przepuszcza tylko ruch HTTP i HTTPS."
    return None


def protected_hosts(state: dict[str, Any] | None) -> dict[str, str]:
    """Hosty z danych Caddy i poczty (cele sprawdzania stron obu serwerów): nazwa → powód ochrony; host poczty ma pierwszeństwo przed witryną."""
    hosts: dict[str, str] = {}
    servers = (state or {}).get("serwery") if isinstance((state or {}).get("serwery"), dict) else {}
    for data in servers.values():
        targets = ((data or {}).get("strony") or {}).get("cele") if isinstance(data, dict) else None
        for target in targets if isinstance(targets, list) else []:
            if not isinstance(target, dict):
                continue
            host = str(target.get("host") or "").lower().rstrip(".")
            if not host or re.fullmatch(r"[0-9.:]+", host):
                continue
            mail = target.get("grupa") == "poczta" or str(target.get("typ")) in MAIL_TARGET_TYPES
            if mail:
                hosts[host] = "poczta (cel sprawdzania serwera pocztowego)"
                labels = host.split(".")
                for index in range(1, len(labels) - 1):
                    hosts.setdefault(".".join(labels[index:]), "domena poczty")
            else:
                hosts.setdefault(host, "witryna lub usługa obsługiwana przez Caddy")
    return hosts


# --- porównanie przed/po -------------------------------------------------------------------------------------------------------------

def shown(key: str, value: Any) -> str:
    if value is None or value == "":
        return "—"
    if key == "ttl":
        return "automatyczny" if value == 1 else f"{value} s"
    if key == "proxy":
        return "włączone" if value else "wyłączone"
    return str(value)


def diff_rows(before: dict[str, Any] | None, after: dict[str, Any] | None) -> list[tuple[str, str]]:
    """Wiersze okna potwierdzenia: pole i „przed → po” (zmiana), „bez zmian: …”, „nowy: …” albo „usuwany: …”."""
    rows: list[tuple[str, str]] = []
    for key in ("typ", "nazwa", "wartosc", "ttl", "proxy", "priorytet", "komentarz"):
        old, new = (before or {}).get(key), (after or {}).get(key)
        if old is None and new is None and key in ("proxy", "priorytet", "komentarz"):
            continue
        if before is None:
            rows.append((FIELD_LABELS[key], "nowy: " + shown(key, new)))
        elif after is None:
            rows.append((FIELD_LABELS[key], "usuwany: " + shown(key, old)))
        elif old != new:
            rows.append((FIELD_LABELS[key], f"{shown(key, old)} → {shown(key, new)}"))
        else:
            rows.append((FIELD_LABELS[key], "bez zmian: " + shown(key, old)))
    return rows


# --- sprawdzenie skutku w DNS ----------------------------------------------------------------------------------------------------------

Lookup = Callable[[str, str], list[Any]]


def lookup_check(lookup: Lookup | None, resolver: str, fields: dict[str, Any], deleted: bool) -> dict[str, Any]:
    """Zapytanie do publicznego resolwera o rekord po zmianie (A, AAAA, MX). Wynik informacyjny: odpowiedź resolwera może jeszcze nie odzwierciedlać zmiany (pamięć TTL)."""
    kind, name = fields["typ"], fields["nazwa"]
    if lookup is None:
        return {"sprawdzono": False, "resolwer": resolver, "uwaga": "Sprawdzenie w DNS jest niedostępne."}
    if kind not in LOOKUP_TYPES:
        return {"sprawdzono": False, "resolwer": resolver, "uwaga": f"Zapytanie DNS obsługuje typy {', '.join(LOOKUP_TYPES)}; rekord został sprawdzony w API Cloudflare."}
    if fields.get("proxy") and not deleted:
        return {"sprawdzono": False, "resolwer": resolver, "uwaga": "Rekord z włączonym proxy: publiczny DNS zwraca adresy Cloudflare, nie wartość rekordu."}
    try:
        answers = lookup(name, kind)
    except BladDns as error:
        return {"sprawdzono": False, "resolwer": resolver, "uwaga": str(error)}
    values = sorted(f"{a.priorytet} {a.host}" if isinstance(a, RekordMx) else str(a) for a in answers)
    expected = f"{fields.get('priorytet')} {fields['wartosc'].lower()}" if kind == "MX" else fields["wartosc"]
    agrees = (not values) if deleted else (expected in values)
    note = ("Resolwer nie zwraca już tego rekordu." if agrees else "Resolwer nadal zwraca rekord; zmiana może dojść po wygaśnięciu pamięci podręcznej (TTL).") if deleted else \
        ("Resolwer zwraca nową wartość." if agrees else "Resolwer jeszcze nie zwraca nowej wartości; może dojść po wygaśnięciu pamięci podręcznej (TTL).")
    return {"sprawdzono": True, "resolwer": resolver, "odpowiedz": values[:6], "zgodne": agrees, "uwaga": note}


# --- historia zmian z cofnięciem --------------------------------------------------------------------------------------------------------

class DnsHistory:
    """Historia zmian DNS w pliku JSON lines (0600) w katalogu danych usługi: poprzedni i nowy stan rekordu, wynik weryfikacji i powiązanie cofnięcia."""

    def __init__(self, path: Path | None, limit: int = 500, clock: Callable[[], float] | None = None) -> None:
        """Bez ścieżki (`None`) historia żyje tylko w pamięci procesu (testy)."""
        self._path = path
        self._memory: list[dict[str, Any]] = []
        self._limit = limit
        self._clock = clock or (lambda: datetime.now(timezone.utc).timestamp())
        self._lock = threading.Lock()

    def _read(self) -> list[dict[str, Any]]:
        if self._path is None:
            return [dict(e) for e in self._memory]
        try:
            lines = self._path.read_text(encoding="utf-8").splitlines()
        except FileNotFoundError:
            return []
        except OSError as error:
            raise CloudError("chmura-blad", f"Nie można odczytać historii zmian DNS ({error.strerror or type(error).__name__}).") from None
        entries = []
        for line in lines:
            try:
                item = json.loads(line)
            except ValueError:
                continue
            if isinstance(item, dict) and HEX16.fullmatch(str(item.get("id"))):
                entries.append(item)
        return entries

    def _write(self, entries: list[dict[str, Any]]) -> None:
        if self._path is None:
            self._memory = entries[-self._limit:]
            return
        self._path.parent.mkdir(parents=True, exist_ok=True, mode=0o750)
        temp = self._path.with_name(self._path.name + ".tmp")
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write("".join(json.dumps(e, ensure_ascii=False, separators=(",", ":")) + "\n" for e in entries[-self._limit:]))
        os.replace(temp, self._path)

    def add(self, entry: dict[str, Any]) -> str:
        item = {"id": secrets.token_hex(8), "czas": datetime.fromtimestamp(self._clock(), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), **entry, "cofnieto_w": None}
        with self._lock:
            entries = self._read()
            entries.append(item)
            self._write(entries)
        return str(item["id"])

    def get(self, entry_id: str) -> dict[str, Any] | None:
        if not HEX16.fullmatch(entry_id):
            return None
        with self._lock:
            return next((e for e in self._read() if e["id"] == entry_id), None)

    def mark_reverted(self, entry_id: str, by: str) -> None:
        with self._lock:
            entries = self._read()
            for entry in entries:
                if entry["id"] == entry_id:
                    entry["cofnieto_w"] = by
            self._write(entries)

    def list(self, limit: int = 50, zone_id: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            entries = self._read()
        if zone_id:
            entries = [e for e in entries if e.get("strefa_id") == zone_id]
        return [{**e, "cofnij": inverse(e)} for e in reversed(entries[-limit:])]


def inverse(entry: dict[str, Any]) -> dict[str, Any] | None:
    """Akcja odwrotna do wpisu historii (`{akcja, cel}`) albo `None`, gdy wpis już cofnięto lub nie ma poprzedniego stanu do przywrócenia."""
    if entry.get("cofnieto_w"):
        return None
    before, after, zone, action = entry.get("przed"), entry.get("po"), entry.get("strefa_id"), entry.get("akcja")
    base = {"strefa_id": zone, "cofniecie_wpisu": entry.get("id"), "sprawdz_dns": True}
    if action == ACTION_CREATE and isinstance(after, dict) and after.get("id"):
        return {"akcja": ACTION_DELETE, "cel": {**base, "rekord_id": after["id"]}}
    if action == ACTION_DELETE and isinstance(before, dict):
        return {"akcja": ACTION_CREATE, "cel": {**base, **{k: before.get(k) for k in ("typ", "nazwa", "wartosc", "ttl", "proxy", "priorytet", "komentarz")}}}
    if action == ACTION_PROXY and isinstance(before, dict) and isinstance(after, dict) and after.get("id"):
        return {"akcja": ACTION_PROXY, "cel": {**base, "rekord_id": after["id"], "proxy": bool(before.get("proxy"))}}
    if action == ACTION_UPDATE and isinstance(before, dict) and isinstance(after, dict) and after.get("id"):
        return {"akcja": ACTION_UPDATE, "cel": {**base, "rekord_id": after["id"], **{k: before.get(k) for k in EDITABLE}}}
    return None
