# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Presety drukowania modułu „Drukarka” (dane) i migawka możliwości drukarki HP Color LaserJet Flow E87660.

Preset to identyfikator, etykieta po polsku, grupa i atrybuty zlecenia IPP. Kolor (`print-color-mode`), kopie, format
dokumentu i nazwy dokłada `printer_print.py`. Pola `media_name`, `custom_size`, `template` i `page_size` służą do uwagi
o bazie wykończeń (`finishings-col-database`) i do ostrzeżeń o podajnikach i formacie dokumentu.

Migawki z 2026-10-21 zastępują odczyt z drukarki, gdy komputer biurowy jest wyłączony: `PRINTER_SNAPSHOT` (baza wykończeń
ograniczona do A4 i A3, nośniki w podajnikach) i `VALIDATE_JOB_SNAPSHOT` (wynik Validate-Job każdego presetu).
"""

from __future__ import annotations

from typing import Any

A4 = "iso_a4_210x297mm"
A3 = "iso_a3_297x420mm"
C5 = "iso_c5_162x229mm"
C5_SIZE = {"x-dimension": 16200, "y-dimension": 22900}
C4_SIZE = {"x-dimension": 22900, "y-dimension": 32400}
LANDSCAPE = 4


def _a4(preset_id: str, label: str, group: str, template: str | None = None, sides: str = "one-sided") -> dict[str, Any]:
    attributes: dict[str, Any] = {"media": A4, "sides": sides}
    if template:
        attributes["finishings-col"] = {"finishing-template": template}
    return {"id": preset_id, "label": label, "group": group, "attributes": attributes, "media_name": A4, "template": template}


PRESETS: tuple[dict[str, Any], ...] = (
    _a4("a4-simplex", "A4 jednostronnie", "A4"),
    _a4("a4-duplex", "A4 dwustronnie", "A4", sides="two-sided-long-edge"),
    _a4("a4-duplex-short-edge", "Dwustronnie, krótki bok", "A4", sides="two-sided-short-edge"),
    _a4("a4-staple-corner", "Zszywka w rogu", "Zszywanie", "staple-top-left"),
    _a4("a4-staple-side", "Zszywki z boku", "Zszywanie", "staple-dual-left"),
    _a4("a4-staple-dual", "Zszywki u góry", "Zszywanie", "staple-dual-top"),
    _a4("a4-staple-triple", "Trzy zszywki", "Zszywanie", "staple-triple-left"),
    _a4("a4-punch-2-left", "2 otwory, lewo", "Dziurkowanie", "punch-dual-left"),
    _a4("a4-punch-2-top", "2 otwory, góra", "Dziurkowanie", "punch-dual-top"),
    _a4("a4-punch-2-right", "2 otwory, prawo", "Dziurkowanie", "punch-dual-right"),
    _a4("a4-punch-4-left", "4 otwory, lewo", "Dziurkowanie", "punch-quad-left"),
    _a4("a4-punch-4-top", "4 otwory, góra", "Dziurkowanie", "punch-quad-top"),
    _a4("a4-punch-4-right", "4 otwory, prawo", "Dziurkowanie", "punch-quad-right"),
    {
        "id": "a4-booklet", "label": "Broszura A4", "group": "Broszura",
        "attributes": {"media": A3, "sides": "two-sided-short-edge", "finishings-col": {"finishing-template": "booklet-maker"}},
        "media_name": A3, "template": "booklet-maker", "page_size": A4,
    },
    _a4("a4-fold-c", "Składanie C (DL)", "Składanie", "fold-letter"),
    _a4("a4-fold-v", "Składanie V", "Składanie", "fold-half"),
    _a4("a4-fold-z", "Składanie Z", "Składanie", "fold-z"),
    {
        "id": "envelope-c5", "label": "Koperta C5", "group": "Koperty",
        "attributes": {"media-col": {"media-size": dict(C5_SIZE), "media-source": "tray-1", "media-type": "envelope"},
                       "orientation-requested": LANDSCAPE, "sides": "one-sided"},
        "media_name": C5, "template": None,
    },
    {
        "id": "envelope-c4", "label": "Koperta C4", "group": "Koperty",
        "attributes": {"media-col": {"media-size": dict(C4_SIZE), "media-source": "tray-2", "media-type": "envelope"}, "sides": "one-sided"},
        "media_name": None, "custom_size": (C4_SIZE["x-dimension"], C4_SIZE["y-dimension"]), "template": None,
    },
    {"id": "a3-simplex", "label": "A3 jednostronnie", "group": "A3", "attributes": {"media": A3, "sides": "one-sided"}, "media_name": A3, "template": None},
    {"id": "a3-duplex", "label": "A3 dwustronnie", "group": "A3", "attributes": {"media": A3, "sides": "two-sided-long-edge"}, "media_name": A3, "template": None},
)

PRINTER_SNAPSHOT: dict[str, Any] = {
    "taken_at": "2026-10-21T04:50:00Z",
    "finishings_database": {
        "staple": (A4, A3), "staple-top-left": (A4, A3), "staple-bottom-left": (A4, A3), "staple-top-right": (A4, A3),
        "staple-dual-top": (A4, A3), "staple-dual-bottom": (A4, A3), "edge-stitch": (A4, A3),
        "punch": (A4, A3), "punch-dual-top": (A4, A3), "punch-dual-bottom": (A4, A3), "punch-quad-top": (A3,), "punch-quad-bottom": (A3,),
        "booklet-maker": (A4, A3), "fold-letter": (A4,), "fold-half": (A4, A3),
    },
    "media_ready": (
        {"source": "tray-1", "size": (16200, 22900), "type": "envelope"},
        {"source": "tray-2", "size": (22900, 32400), "type": "envelope"},
        {"source": "tray-3", "size": (21000, 29700), "type": "stationery"},
        {"source": "tray-4", "size": (21000, 29700), "type": "stationery"},
        {"source": "tray-5", "size": (21000, 29700), "type": "stationery"},
    ),
}

IGNORED_BY_VALIDATE_JOB = {"a4-staple-triple": ("finishings-col",), "a4-punch-4-top": ("finishings-col",), "a4-fold-z": ("finishings-col",)}
VALIDATE_JOB_SNAPSHOT: dict[str, dict[str, Any]] = {
    p["id"]: ({"result": "ignored", "ignored": list(IGNORED_BY_VALIDATE_JOB[p["id"]]), "detail": None} if p["id"] in IGNORED_BY_VALIDATE_JOB
              else {"result": "accepted", "ignored": [], "detail": None})
    for p in PRESETS
}

MEDIA_SIZES_MM: dict[str, tuple[float, float]] = {
    A4: (210, 297), A3: (297, 420), "iso_a5_148x210mm": (148, 210), C5: (162, 229), "iso_c4_229x324mm": (229, 324),
    "iso_dl_110x220mm": (110, 220), "na_letter_8.5x11in": (215.9, 279.4),
}
