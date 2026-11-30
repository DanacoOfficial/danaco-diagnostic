# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Pamięć podręczna odczytów chmury z czasem odczytu i limit zapytań do API dostawców.

Strona „Chmura” nie pyta API przy każdym otwarciu: odczyt (usługi OVH, strefy Cloudflare, zasobniki S3) żyje w pamięci przez `ttl_s`,
a jego czas pokazuje świeżość strony. Każde zapytanie HTTP do dostawcy przechodzi przez `RequestGate`: okno przesuwne 60 s na dostawcę;
po przekroczeniu limitu zapytanie jest odrzucane (`chmura-limit`), a odczyt wraca z pamięci jako nieaktualny, z dopiskiem o limicie.
Pamięć zapomina najstarsze wpisy ponad `MAX_ENTRIES`; nic nie jest zapisywane na dysku.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .cloud_http import CloudError, HttpRequest, HttpResponse, Transport
from .context import iso

WINDOW_S = 60.0
MAX_ENTRIES = 400


class RequestGate:
    """Limit zapytań na minutę osobno dla każdego dostawcy (okno przesuwne) i liczniki do widoku „Limity”."""

    def __init__(self, per_minute: int, clock: Callable[[], float] = time.time) -> None:
        self.per_minute = per_minute
        self._clock = clock
        self._lock = threading.Lock()
        self._times: dict[str, deque[float]] = {}
        self._totals: dict[str, int] = {}
        self._denied: dict[str, int] = {}

    def acquire(self, provider: str) -> None:
        now = self._clock()
        with self._lock:
            window = self._times.setdefault(provider, deque())
            while window and now - window[0] >= WINDOW_S:
                window.popleft()
            if len(window) >= self.per_minute:
                self._denied[provider] = self._denied.get(provider, 0) + 1
                wait = int(WINDOW_S - (now - window[0])) + 1
                raise CloudError("chmura-limit", f"Strona wyczerpała limit {self.per_minute} zapytań na minutę do dostawcy „{provider}”. Spróbuj za {wait} s.",
                                 reset_s=wait)
            window.append(now)
            self._totals[provider] = self._totals.get(provider, 0) + 1

    def status(self, provider: str) -> dict[str, Any]:
        now = self._clock()
        with self._lock:
            window = self._times.get(provider, deque())
            used = sum(1 for t in window if now - t < WINDOW_S)
            reset = int(WINDOW_S - (now - min((t for t in window if now - t < WINDOW_S), default=now))) if used else 0
            return {"limit_na_minute": self.per_minute, "uzyto_w_oknie": used, "zostalo": max(0, self.per_minute - used), "reset_za_s": reset,
                    "lacznie": self._totals.get(provider, 0), "odrzucone": self._denied.get(provider, 0)}


def gated(transport: Transport, gate: RequestGate, provider: str) -> Transport:
    """Transport, który przed każdym zapytaniem pyta bramkę o miejsce w limicie dostawcy."""
    def send(request: HttpRequest) -> HttpResponse:
        gate.acquire(provider)
        return transport(request)
    return send


@dataclass
class _Entry:
    data: Any
    read_at: float


class ReadCache:
    """Odczyty z czasem: `get` zwraca świeży wpis, a przy błędzie dostawcy (limit, sieć) ostatni znany odczyt oznaczony jako nieaktualny."""

    def __init__(self, clock: Callable[[], float] = time.time) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        self._entries: dict[str, _Entry] = {}
        self._building: dict[str, threading.Lock] = {}

    def _view(self, entry: _Entry, ttl_s: float, cached: bool, error: CloudError | None = None) -> dict[str, Any]:
        age = max(0.0, self._clock() - entry.read_at)
        view: dict[str, Any] = {"dane": entry.data, "odczytano": iso(entry.read_at), "wiek_s": int(age), "wazne_s": int(ttl_s),
                                "z_pamieci": cached, "nieaktualne": error is not None or age > ttl_s}
        if error is not None:
            view["blad"] = {"kod": error.kod, "komunikat": error.komunikat}
        return view

    def get(self, key: str, loader: Callable[[], Any], ttl_s: float, force: bool = False) -> dict[str, Any]:
        with self._lock:
            entry = self._entries.get(key)
            guard = self._building.setdefault(key, threading.Lock())
        if entry is not None and not force and self._clock() - entry.read_at < ttl_s:
            return self._view(entry, ttl_s, True)
        # Jedno odczytywanie danego klucza naraz: drugie żądanie czeka i bierze świeży wpis zamiast pytać dostawcę drugi raz.
        with guard:
            with self._lock:
                entry = self._entries.get(key)
            if entry is not None and not force and self._clock() - entry.read_at < ttl_s:
                return self._view(entry, ttl_s, True)
            try:
                data = loader()
            except CloudError as error:
                if entry is None:
                    raise
                return self._view(entry, ttl_s, True, error)
            fresh = _Entry(data, self._clock())
            with self._lock:
                self._entries[key] = fresh
                if len(self._entries) > MAX_ENTRIES:
                    for old in sorted(self._entries, key=lambda k: self._entries[k].read_at)[:len(self._entries) - MAX_ENTRIES]:
                        del self._entries[old]
            return self._view(fresh, ttl_s, False)

    def invalidate(self, prefix: str) -> int:
        with self._lock:
            keys = [k for k in self._entries if k.startswith(prefix)]
            for key in keys:
                del self._entries[key]
        return len(keys)

    def last_read(self, prefix: str) -> float | None:
        with self._lock:
            times = [e.read_at for k, e in self._entries.items() if k.startswith(prefix)]
        return max(times) if times else None
