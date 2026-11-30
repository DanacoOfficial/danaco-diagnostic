# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Reguły oceny składników platformy: pojedyncza usługa systemd, kontener, cel sprawdzania stron i certyfikat.

Poziomy: `ok`, `unknown` (brak danych), `warning`, `critical`; ocena platformy to najgorszy poziom jej składników (`worst`). Składniki środowisk testowych
(nazwy z `staging`, `test`, grupa stron „testowe”) nigdy nie dają poziomu wyższego niż `warning`, a zatrzymane celowo (usługa dodatkowa,
kontener bez polityki restartu) są obojętne (`neutral`) i nie liczą się do oceny.
"""

from typing import Any

LEVELS = {"ok": 0, "unknown": 1, "warning": 2, "critical": 3}
NEUTRAL = "neutral"
TEST_WORDS = ("staging", "preview", "proba", "dbg", "-ci", "test")
IMPORTANT_WEIGHTS = ("projekt", "system")
RESTART_POLICIES = ("always", "unless-stopped")


def worst(levels: list[str]) -> str:
    """Najgorszy poziom z listy (`ok` dla pustej)."""
    return max(levels, key=lambda level: LEVELS.get(level, 0), default="ok")


def cap(level: str, ceiling: str) -> str:
    return level if LEVELS.get(level, 0) <= LEVELS[ceiling] else ceiling


def is_test_name(name: str) -> bool:
    lowered = name.lower()
    return any(word in lowered for word in TEST_WORDS)


def rate_unit(unit: dict[str, Any]) -> str:
    """Ocena usługi systemd: `ok`, `warning`, `critical` albo `neutral` (zatrzymana celowo, uruchomiona przez timer)."""
    state = unit.get("stan")
    important = unit.get("waznosc") in IMPORTANT_WEIGHTS or bool(unit.get("krytyczna"))
    failing = "critical" if important else "warning"
    if state == "dziala":
        level = "ok"
    elif state == "awaria":
        level = failing
    elif state in ("uruchamia", "zatrzymuje"):
        if unit.get("pod_stan") == "auto-restart":
            level = failing
        else:
            level = NEUTRAL if unit.get("wyzwalacze") else "warning"
    elif state == "zatrzymana":
        level = NEUTRAL if unit.get("dodatkowa") or unit.get("niewczytana") else failing
    else:
        level = "warning"
    if level in ("warning", "critical") and is_test_name(str(unit.get("jednostka") or "")):
        return cap(level, "warning")
    return level


def rate_container(container: dict[str, Any]) -> str:
    """Ocena kontenera: choroba, restartowanie i zatrzymanie kontenera z polityką restartu to problem; zatrzymany celowo jest obojętny."""
    state = container.get("stan")
    if state == "dziala":
        if container.get("zdrowie") == "chory":
            level = "critical"
        elif container.get("oom"):
            level = "warning"
        else:
            level = "ok"
    elif state == "restartuje":
        level = "critical"
    elif state == "wstrzymany":
        level = "warning"
    elif state == "zatrzymany":
        level = "critical" if container.get("restart_polityka") in RESTART_POLICIES else NEUTRAL
    else:
        level = "warning"
    if level in ("warning", "critical") and is_test_name(str(container.get("nazwa") or "")):
        return cap(level, "warning")
    return level


def rate_target(target: dict[str, Any], result: dict[str, Any] | None, stale: bool) -> str:
    """Ocena celu sprawdzania stron: wynik z zewnątrz (`ok`, `uwaga`, `blad`, `nieznany`) i największy poziom alarmu celu (`poziom_maks`)."""
    if result is None or stale:
        return "unknown"
    state = result.get("stan")
    if state == "ok":
        level = "ok"
    elif state == "blad":
        level = {"krytyczny": "critical", "ostrzezenie": "warning"}.get(str(target.get("poziom_maks")), "ok")
    elif state == "uwaga":
        level = "warning"
    else:
        level = "unknown"
    if target.get("grupa") == "testowe":
        return cap(level, "warning")
    return level


def rate_certificate(days: Any, warning_days: int, critical_days: int) -> str:
    """Ocena certyfikatu TLS po liczbie dni do wygaśnięcia: wygasły albo do `critical_days` krytyczny, do `warning_days` ostrzeżenie."""
    if isinstance(days, bool) or not isinstance(days, (int, float)):
        return "ok"
    if days <= critical_days:
        return "critical"
    return "warning" if days <= warning_days else "ok"


def rate_alarm(alarm: dict[str, Any]) -> str:
    return {"krytyczny": "critical", "ostrzezenie": "warning"}.get(str(alarm.get("poziom")), "ok")
