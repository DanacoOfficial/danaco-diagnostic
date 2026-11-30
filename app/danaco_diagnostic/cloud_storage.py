# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Zamontowane magazyny sieciowe (udziały OVH, NFS, CIFS, rclone mount), zdalne rclone i szybkość ostatnich transferów.

Źródła: stan serwerów z usługi diagnostyki (`dyski`, `alarmy`, `kopie` obu serwerów), tablica montowań tego serwera (`/proc/mounts`; zajętość przez `statvfs`
z limitem czasu, bo zawieszony udział sieciowy blokuje wywołanie), plik konfiguracji rclone (tylko nazwy, typy i adresy; hasła i tokeny nie opuszczają pliku),
dziennik rclone (`--use-json-log` albo zwykłe wiersze „Transferred:”) i zdalne sterowanie `rclone rcd` na pętli zwrotnej.
"""

from __future__ import annotations

import configparser
import json
import os
import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .cloud_http import CloudError, HttpRequest, Transport
from .cloud_settings import CloudSettings

NETWORK_TYPES = frozenset({"nfs", "nfs4", "cifs", "smb3", "smbfs", "9p", "ceph", "glusterfs", "davfs", "fuse.rclone", "fuse.sshfs", "fuse.s3fs", "fuse.davfs2",
                           "fuse.gcsfuse", "fuse.glusterfs"})
PSEUDO_TYPES = frozenset({"tmpfs", "devtmpfs", "proc", "sysfs", "cgroup", "cgroup2", "overlay", "squashfs", "devpts", "mqueue", "hugetlbfs", "securityfs", "efivarfs", "fusectl"})
SAFE_REMOTE_KEYS = ("type", "provider", "endpoint", "region", "host", "port", "bucket_acl", "vendor", "url")
STATVFS_TIMEOUT_S = 5.0
LOG_TAIL_BYTES = 512 * 1024
MAX_TRANSFERS = 20
UNITS = {"B": 1, "KIB": 1024, "MIB": 1024 ** 2, "GIB": 1024 ** 3, "TIB": 1024 ** 4, "KB": 1000, "MB": 1000 ** 2, "GB": 1000 ** 3, "TB": 1000 ** 4}
ALARM_PERCENT = re.compile(r"zapełniony w (\d+(?:[.,]\d+)?)\s*%")
ALARM_FREE = re.compile(r"zostało ([\d.,]+)\s*([KMGT]iB|B)")
TEXT_STATS = re.compile(r"Transferred:\s+([\d.]+)\s*(\w+)\s*/\s*([\d.]+)\s*(\w+),\s*(?:(\d+)%|-),\s*([\d.]+)\s*(\w+)/s")


def level(percent: float | None, settings: CloudSettings) -> str:
    if percent is None:
        return "nieznany"
    return "krytyczny" if percent >= settings.disk_critical_percent else ("ostrzezenie" if percent >= settings.disk_warn_percent else "ok")


def parse_mounts(text: str) -> list[dict[str, str]]:
    """Wiersze `/proc/mounts`: urządzenie, punkt (znaki ucieczki \\040 zamienione na spację), typ."""
    out = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 3:
            out.append({"urzadzenie": parts[0], "punkt": parts[1].replace("\\040", " "), "typ": parts[2]})
    return out


def _eligible(point: str, kind: str, roots: tuple[str, ...]) -> bool:
    if kind in NETWORK_TYPES:
        return True
    return kind not in PSEUDO_TYPES and any(point == root or point.startswith(root.rstrip("/") + "/") for root in roots)


def _statvfs_view(point: str, statvfs: Callable[[str], Any]) -> dict[str, Any]:
    stat = statvfs(point)
    total = stat.f_blocks * stat.f_frsize
    free = stat.f_bavail * stat.f_frsize
    used = max(0, total - stat.f_bfree * stat.f_frsize)
    percent = round(used * 100 / (used + free), 1) if used + free else None
    return {"razem_b": total, "uzyte_b": used, "wolne_b": free, "uzycie_proc": percent}


def local_mounts(settings: CloudSettings, mounts_text: str, server: str, statvfs: Callable[[str], Any] = os.statvfs) -> list[dict[str, Any]]:
    """Magazyny zamontowane na tym serwerze (z tablicy montowań); zajętość z limitem czasu na każdy punkt."""
    items: list[dict[str, Any]] = []
    candidates = [m for m in parse_mounts(mounts_text) if _eligible(m["punkt"], m["typ"], settings.mount_roots)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {m["punkt"]: pool.submit(_statvfs_view, m["punkt"], statvfs) for m in candidates}
        for mount in candidates:
            item: dict[str, Any] = {"serwer": server, "punkt": mount["punkt"], "zrodlo": mount["urzadzenie"], "typ": mount["typ"], "zrodlo_danych": "montowanie"}
            try:
                item.update(futures[mount["punkt"]].result(timeout=STATVFS_TIMEOUT_S))
            except FutureTimeout:
                item.update({"razem_b": None, "uzyte_b": None, "wolne_b": None, "uzycie_proc": None, "blad": "Udział nie odpowiedział w 5 s (zawieszone montowanie?)."})
            except OSError as error:
                item.update({"razem_b": None, "uzyte_b": None, "wolne_b": None, "uzycie_proc": None, "blad": f"Nie można odczytać zajętości ({error.strerror or type(error).__name__})."})
            item["poziom"] = level(item.get("uzycie_proc"), settings)
            items.append(item)
    return items


def state_mounts(settings: CloudSettings, server: str, state: dict[str, Any]) -> list[dict[str, Any]]:
    """Magazyny z ostatniego stanu serwera (`dyski` i alarmy dysków): ten sam zbiór kryteriów co dla tablicy montowań."""
    alarms = {a.get("cel"): a for a in state.get("alarmy") or [] if isinstance(a, dict) and a.get("obszar") == "dysk"}
    items = []
    listed = {d.get("punkt") for d in state.get("dyski") or [] if isinstance(d, dict)}
    # Alarm o zapełnieniu udziału, którego nie ma na liście dysków (np. udział odmontowany po alarmie): zajętość z treści alarmu.
    for point, alarm in alarms.items():
        if isinstance(point, str) and point not in listed and _eligible(point, "", settings.mount_roots):
            percent_match, free_match = ALARM_PERCENT.search(str(alarm.get("tekst"))), ALARM_FREE.search(str(alarm.get("tekst")))
            percent = float(percent_match.group(1).replace(",", ".")) if percent_match else None
            free = _bytes(free_match.group(1).replace(",", "."), free_match.group(2)) if free_match else None
            items.append({"serwer": server, "punkt": point, "zrodlo": None, "typ": None, "razem_b": None, "wolne_b": free, "uzyte_b": None, "uzycie_proc": percent,
                          "zrodlo_danych": "alarm", "poziom": level(percent, settings),
                          "alarm": {"poziom": alarm.get("poziom"), "tekst": alarm.get("tekst"), "od": alarm.get("od")}})
    for disk in state.get("dyski") or []:
        if not isinstance(disk, dict) or not isinstance(disk.get("punkt"), str):
            continue
        point, kind = disk["punkt"], str(disk.get("system_plikow") or "")
        if not _eligible(point, kind, settings.mount_roots):
            continue
        total, free = disk.get("razem_b"), disk.get("wolne_b")
        percent = disk.get("uzycie_proc")
        alarm = alarms.get(point)
        items.append({"serwer": server, "punkt": point, "zrodlo": disk.get("urzadzenie"), "typ": kind, "razem_b": total, "wolne_b": free,
                      "uzyte_b": total - free if isinstance(total, int) and isinstance(free, int) else None, "uzycie_proc": percent, "zrodlo_danych": "stan",
                      "poziom": level(percent, settings), "alarm": {"poziom": alarm.get("poziom"), "tekst": alarm.get("tekst"), "od": alarm.get("od")} if alarm else None})
    return items


def merge_mounts(*groups: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Połączenie list: dla tego samego serwera i punktu zostaje wpis z montowania (bieżący), uzupełniony alarmem ze stanu."""
    merged: dict[tuple[str, str], dict[str, Any]] = {}
    for group in groups:
        for item in group:
            key = (item["serwer"], item["punkt"])
            if key not in merged:
                merged[key] = dict(item)
            else:
                for name, value in item.items():
                    if name == "alarm" and value and not merged[key].get("alarm"):
                        merged[key]["alarm"] = value
                    elif name not in merged[key] or (merged[key][name] is None and value is not None):
                        merged[key][name] = value
    return sorted(merged.values(), key=lambda i: (i["serwer"], i["punkt"]))


def rclone_remotes(files: tuple[Path, ...]) -> dict[str, Any]:
    """Zdalne rclone z pliku konfiguracji: nazwa, typ i adres; klucze, hasła i tokeny są pomijane (lista dozwolonych pól)."""
    remotes: list[dict[str, Any]] = []
    errors: list[str] = []
    found = False
    for path in files:
        parser = configparser.RawConfigParser(strict=False, interpolation=None)
        try:
            with path.open(encoding="utf-8") as handle:
                parser.read_file(handle)
        except FileNotFoundError:
            continue
        except PermissionError:
            errors.append(f"Brak prawa odczytu {path}.")
            continue
        except (OSError, configparser.Error, UnicodeDecodeError):
            errors.append(f"Nie można odczytać {path}.")
            continue
        found = True
        for section in parser.sections():
            values = {k: v for k, v in parser.items(section) if k in SAFE_REMOTE_KEYS}
            remotes.append({"nazwa": section, "plik": str(path), **{key: values.get(key) for key in SAFE_REMOTE_KEYS if key in values}})
    return {"znaleziono_plik": found, "zdalne": remotes, "bledy": errors}


def _bytes(number: str, unit: str) -> int | None:
    factor = UNITS.get(unit.upper())
    return int(float(number) * factor) if factor else None


def parse_rclone_log(text: str) -> list[dict[str, Any]]:
    """Statystyki transferów z dziennika rclone: wiersze JSON (`stats` z `speed`, `bytes`) i zwykłe „Transferred: … , 50 MiB/s”."""
    rows: list[dict[str, Any]] = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("{"):
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            stats = entry.get("stats") if isinstance(entry, dict) else None
            if isinstance(stats, dict) and isinstance(stats.get("speed"), (int, float)):
                rows.append({"czas": entry.get("time"), "bajty": int(stats.get("bytes") or 0), "szybkosc_bps": int(stats["speed"]), "bledy": int(stats.get("errors") or 0),
                             "pliki": int(stats.get("transfers") or 0)})
            continue
        match = TEXT_STATS.search(line)
        if match:
            speed = _bytes(match.group(6), match.group(7))
            done = _bytes(match.group(1), match.group(2))
            if speed is not None and done is not None:
                rows.append({"czas": None, "bajty": done, "szybkosc_bps": speed, "bledy": 0, "pliki": None})
    return rows[-MAX_TRANSFERS:]


def rclone_transfers(settings: CloudSettings, transport: Transport, now: float) -> dict[str, Any]:
    """Szybkość ostatnich transferów: dziennik rclone, a gdy go nie ma — zdalne sterowanie; bez żadnego źródła stan „brak źródła”."""
    rows: list[dict[str, Any]] = []
    source = "brak"
    message = "Nie skonfigurowano dziennika rclone (cloud.rclone_log_file) ani zdalnego sterowania (cloud.rclone_rc_url)."
    if settings.rclone_log_file is not None:
        try:
            size = settings.rclone_log_file.stat().st_size
            with settings.rclone_log_file.open("rb") as handle:
                handle.seek(max(0, size - LOG_TAIL_BYTES))
                rows = parse_rclone_log(handle.read().decode("utf-8", errors="replace"))
            source = "dziennik"
            message = None if rows else "W dzienniku rclone nie ma jeszcze statystyk transferów."
        except OSError as error:
            message = f"Nie można odczytać dziennika rclone ({error.strerror or type(error).__name__})."
    if not rows and settings.rclone_rc_url:
        try:
            response = transport(HttpRequest("POST", settings.rclone_rc_url.rstrip("/") + "/core/stats", {"Content-Type": "application/json"}, b"{}", timeout_s=5))
            stats = response.json()
            if response.status == 200 and isinstance(stats, dict) and isinstance(stats.get("speed"), (int, float)):
                rows = [{"czas": datetime.fromtimestamp(now, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "bajty": int(stats.get("bytes") or 0),
                         "szybkosc_bps": int(stats["speed"]), "bledy": int(stats.get("errors") or 0), "pliki": int(stats.get("transfers") or 0)}]
                source, message = "rc", None
            else:
                message = "Zdalne sterowanie rclone nie zwróciło statystyk."
        except CloudError as error:
            message = error.komunikat
    speeds = [r["szybkosc_bps"] for r in rows if r["szybkosc_bps"] > 0]
    return {"zrodlo": source, "komunikat": message, "ostatnie": rows,
            "srednia_bps": int(sum(speeds) / len(speeds)) if speeds else None, "maks_bps": max(speeds) if speeds else None}


def backups_from_state(server: str, state: dict[str, Any]) -> dict[str, Any] | None:
    """Podsumowanie kopii (Veeam przez OVH) z stanu serwera: ostatnia udana, nieudane przebiegi z 7 dni i czas ostatniego przebiegu."""
    backups = state.get("kopie")
    if not isinstance(backups, dict) or not backups.get("dostepne"):
        return None
    sessions = [s for s in backups.get("sesje") or [] if isinstance(s, dict) and s.get("rodzaj") == "Backup"]

    def moment(value: Any) -> float | None:
        try:
            return datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
        except ValueError:
            return None
    last = max((moment(s.get("rozpoczeto")) for s in sessions if moment(s.get("rozpoczeto"))), default=None)
    recent = [s for s in sessions if last is not None and (moment(s.get("rozpoczeto")) or 0) >= last - 7 * 86400]
    newest = max(sessions, key=lambda s: moment(s.get("rozpoczeto")) or 0, default=None)
    start, end = (moment(newest.get("rozpoczeto")), moment(newest.get("zakonczono"))) if newest else (None, None)
    return {"serwer": server, "zadania": [z.get("nazwa") for z in backups.get("zadania") or [] if isinstance(z, dict)], "ostatnia_udana": backups.get("ostatnia_udana"),
            "przebiegi_7d": len(recent), "nieudane_7d": sum(1 for s in recent if s.get("stan") == "failed"),
            "ostatni_stan": newest.get("stan") if newest else None, "ostatni_czas_s": int(end - start) if start is not None and end is not None and end >= start else None}
