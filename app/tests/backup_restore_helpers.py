# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Pomoce testów przeglądarkowych strony Przywracanie: katalog testowy z kopiami plikowymi i odpowiedzi operacji `kopie-*` zapisane do pliku dla serwera próbnego."""

import json
import os
import time
from pathlib import Path
from typing import Any

from danaco_diagnostic import backup_restore as br
from danaco_diagnostic.backup_restore import Env, Source
from danaco_diagnostic.explorer import BladPliku, ZasadyKosza
from danaco_diagnostic.backup_points import Miejsca

from .base import ustawienia_probne

DAY = 86400
DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
ARCHIVE_FILES = {
    "etc/hosts": "127.0.0.1 localhost\n10.77.0.1 danaco-server\n",
    "etc/hostname": "danaco-nexus\n",
    "etc/ssh/sshd_config": "PermitRootLogin no\nPasswordAuthentication no\nPort 22\n",
    "home/notatki.txt": "notatki z kopii\n",
}
CONFIG_TEXT = "<?php\n$CONFIG = [\n  'dbname' => 'nextcloud',\n  'dbpassword' => 'tajne-haslo-z-kopii',\n  'trusted_domains' => ['cloud.example.pl'],\n];\n"
LIVE_CONFIG_TEXT = "<?php\n$CONFIG = [\n  'dbname' => 'nextcloud',\n  'dbpassword' => 'inne-haslo',\n  'trusted_domains' => ['cloud.example.pl', 'nowa.example.pl'],\n];\n"
LIVE_HOSTS_TEXT = "127.0.0.1 localhost\n10.77.0.9 danaco-nowy\n"
SEARCH_PATTERNS = ("config", "hosts", "nic-takiego")


def _stamp(path: Path, timestamp: float) -> None:
    os.utime(path, (timestamp, timestamp))


def build_sources(base: Path, now: float) -> tuple[tuple[Source, ...], dict[str, str]]:
    """Trzy źródła w `base`: zrzuty bazy (5 dni), Nextcloud z config.php (3 dni) i archiwum katalogów dziennych; zwraca też bieżące odpowiedniki (obecne pliki)."""
    live = base / "live"
    live.mkdir(parents=True, exist_ok=True)
    (live / "config.php").write_text(LIVE_CONFIG_TEXT, encoding="utf-8")
    (live / "hosts").write_text(LIVE_HOSTS_TEXT, encoding="utf-8")
    aio, cloud, archive = base / "aio", base / "cloud", base / "archive"
    for directory in (aio, cloud, archive):
        directory.mkdir(parents=True, exist_ok=True)
    midnight = now - now % DAY
    for i in range(5):
        day = DAYS[int(((midnight - i * DAY) // DAY + 3) % 7)]
        dump = aio / f"danaco_aio-{day}.dump"
        dump.write_bytes(b"PGDMP\x00" + bytes(range(64)) * (200 + i))
        _stamp(dump, midnight - i * DAY + 2.5 * 3600)
    for i in range(3):
        day = DAYS[int(((midnight - i * DAY) // DAY + 3) % 7)]
        config = cloud / f"config-{day}.php"
        config.write_text(CONFIG_TEXT, encoding="utf-8")
        dump = cloud / f"nextcloud-{day}.dump"
        dump.write_bytes(b"PGDMP\x00" + bytes(range(128)) * (500 + i))
        _stamp(config, midnight - i * DAY + 2.8 * 3600)
        _stamp(dump, midnight - i * DAY + 2.8 * 3600 + 5)
    for i in (1, 2):
        stamp = time.strftime("%Y-%m-%d", time.gmtime(now - i * DAY))
        for relative, text in ARCHIVE_FILES.items():
            target = archive / stamp / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        _stamp(archive / stamp, now - i * DAY)
    sources = (
        Source("aio-baza", "Baza Danaco AiO", str(aio), "Dobowy zrzut bazy danaco_aio.", "pg_dump -Fc (.dump)", "7 plików, nadpisywanych co tydzień", "danaco-aio-kopia.timer"),
        Source("nextcloud-core", "Nextcloud danaco-core", str(cloud), "Zrzut bazy Nextcloud i plik config.php.", "pg_dump -Fc (.dump) i config.php", "7 dni", None,
               counterparts=((r"config-.*\.php", str(live / "config.php")),)),
        Source("archiwum-testowe", "Archiwum katalogów", str(archive), "Katalogi dzienne z plikami konfiguracji.", "katalog z plikami", "2 dni"),
    )
    return sources, {"hosts": str(live / "hosts"), "config": str(live / "config.php")}


def _error(error: BladPliku) -> dict[str, Any]:
    return {"ok": False, "kod": error.kod, "komunikat": error.komunikat}


def _walk(env: Env, point: str, directory: str, trees: dict, previews: dict, compares: dict, live: dict[str, str]) -> None:
    tree = br.op_tree(env, {"point": point, "path": directory})
    trees.setdefault(point, {})[directory] = tree
    for entry in tree["entries"]:
        if entry["type"] == "directory":
            _walk(env, point, entry["path"], trees, previews, compares, live)
        elif entry["type"] == "file":
            previews.setdefault(point, {})[entry["path"]] = br.op_preview(env, {"point": point, "path": entry["path"]})
            if previews[point][entry["path"]]["binary"]:
                continue
            targets = [None] + ([live["hosts"]] if entry["path"].endswith("/hosts") else [])
            for target in targets:
                params: dict[str, Any] = {"point": point, "path": entry["path"], **({"target": target} if target else {})}
                try:
                    compares.setdefault(point, {})[entry["path"] + "|" + (target or "")] = br.op_compare(env, params)
                except BladPliku as error:
                    compares.setdefault(point, {})[entry["path"] + "|" + (target or "")] = _error(error)


def write_browser_data(directory: Path) -> dict[str, Any]:
    """Zapisuje `backup-restore.json` (odpowiedzi prawdziwego kodu na danych próbnych) i zwraca ten słownik."""
    now = time.time()
    base = directory / "backup-restore-data"
    sources, live = build_sources(base, now)
    settings = ustawienia_probne(base)
    env = Env(settings=settings, sources=sources, veeam=None, places=Miejsca.z_ustawien(settings), trash=ZasadyKosza(None), trash_roots=[], restore_dir=base / "restored", now=lambda: now)
    points = br.op_points(env, {})
    trees: dict = {}
    previews: dict = {}
    compares: dict = {}
    for point in points["points"]:
        _walk(env, point["id"], "/", trees, previews, compares, live)
    data = {"sources": br.op_sources(env, {}), "points": points, "trees": trees, "previews": previews, "compares": compares,
            "searches": {pattern: br.op_search(env, {"pattern": pattern}) for pattern in SEARCH_PATTERNS}, "live": live}
    (directory / "backup-restore.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data
