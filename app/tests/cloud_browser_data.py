# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Dane próbne dla testu przeglądarkowego strony „Chmura”: odpowiedzi API wyliczone prawdziwym kodem usługi (`CloudService`) na mocku dostawców `MockCloud`.

`build_fixtures(katalog)` zapisuje `cloud-fixtures.json` (koperty odczytów, szczegóły stref, zawartość zasobników do listowania z paginacją) w katalogu scenariuszy;
mock `browser/cloud_mock.cjs` podaje je jako `/api/cloud/…`, a zmiany z okna potwierdzenia (wysłanie, usunięcie) wykonuje na kopii zawartości zasobników w pamięci.
Odczyty, alarmy, progi i koszty pochodzą więc z tego samego kodu co produkcja, a nie z ręcznie pisanych odpowiedzi.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from danaco_diagnostic.cloud_service import CloudService
from danaco_diagnostic.cloud_settings import CloudSettings

from .mock_cloud import NOW, ZONE_A, ZONE_B, MockCloud, write_env_files
from .sample_state import stan_zbiorczy
from .test_cloud_storage import MOUNTS, UDZIAL, statvfs

RCLONE_CONF = """[ovh-s3]
type = s3
provider = Other
endpoint = https://s3.sbg.io.cloud.ovh.net
region = sbg
access_key_id = KLUCZ-NIE-DO-POKAZANIA
secret_access_key = SEKRET-NIE-DO-POKAZANIA

[encrypted-backup]
type = crypt
remote = ovh-s3:kopie
password = HASLO-NIE-DO-POKAZANIA
"""


def rclone_log() -> str:
    rows = [{"time": f"2026-10-21T17:{minute:02d}:00Z", "level": "info", "msg": "stats", "stats": {"bytes": 1_000_000_000 * (index + 1), "speed": speed, "errors": 0, "transfers": index + 1}}
            for index, (minute, speed) in enumerate(((10, 18_500_000), (20, 21_000_000), (30, 12_400_000), (40, 24_800_000)))]
    return "\n".join(json.dumps(row) for row in rows) + "\n"


def build_service(directory: Path) -> tuple[CloudService, MockCloud]:
    files = write_env_files(directory)
    (directory / "rclone.conf").write_text(RCLONE_CONF, encoding="utf-8")
    (directory / "rclone.log").write_text(rclone_log(), encoding="utf-8")
    (directory / "wysylka").mkdir(exist_ok=True)
    api = MockCloud()
    for index in range(230):
        api.objects["danaco-zbiory"][f"duzy/plik-{index:03d}.bin"] = b"x" * (index + 1)
    settings = CloudSettings(ovh_file=files["ovh"], cloudflare_file=files["cloudflare"], huggingface_s3_file=files["s3"], upload_roots=(directory / "wysylka",),
                             rclone_config_files=(directory / "rclone.conf",), rclone_log_file=directory / "rclone.log")
    state = stan_zbiorczy(["http://127.0.0.1:18999"], datetime(2026, 10, 21, 18, tzinfo=timezone.utc))
    percent = {UDZIAL: 91, "/mnt/chmura rclone": 38}
    return CloudService(settings, lambda: state, "danaco-server", transport=api, clock=lambda: NOW, mounts_text=lambda: MOUNTS, statvfs=lambda path: statvfs(percent.get(path, 12))(path)), api


def build_fixtures(directory: Path) -> dict[str, Any]:
    service, api = build_service(directory)
    fixtures: dict[str, Any] = {
        "ovh": service.ovh(), "cloudflare": service.cloudflare(), "huggingface": service.huggingface(), "magazyny": service.storage(),
        "strefy": {ZONE_A: service.cloudflare_zone(ZONE_A), ZONE_B: service.cloudflare_zone(ZONE_B)},
        "obiekty": {bucket: {key: len(body) for key, body in objects.items()} for bucket, objects in api.objects.items()},
        "udzial": UDZIAL, "plik_do_pobrania": "modele/bielik.gguf",
    }
    fixtures["limity"] = service.limits()
    (directory / "cloud-fixtures.json").write_text(json.dumps(fixtures, ensure_ascii=False), encoding="utf-8")
    return fixtures
