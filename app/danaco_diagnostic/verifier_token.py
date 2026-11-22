# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Token weryfikatora: sesja tylko do odczytu dla przeglądarki bezgłowej na tym samym serwerze (decyzja Danaco Official).

Token wydaje wyłącznie polecenie lokalne `danaco-diagnostic verifier-token issue` (konto root albo konto usługi); w usłudze nie ma trasy HTTP
do wydawania ani odwoływania. Token ma 256 bitów losowych (`dvt1.` + `secrets.token_urlsafe(32)`), jest wypisany raz na standardowe wyjście polecenia,
a w magazynie `verifier-tokens.json` (katalog stanu usługi, 0600) zostaje tylko jego skrót SHA-256, czas wydania i wygaśnięcia oraz opis.
Ważność: najwyżej 30 minut, także przy odczycie (ręczna zmiana pliku jej nie wydłuży). Odwołanie: `verifier-token revoke`.

Zasady sesji z tokenem (metody GET i HEAD, adres 127.0.0.1 albo ::1, lista tras, filtr odpowiedzi, dziennik użycia) egzekwuje `server.py` na podstawie
`verifier_policy.py` i `verifier_redaction.py`; ten moduł odpowiada tylko za wydanie, magazyn, sprawdzenie ważności i polecenie lokalne.
"""

import argparse
import fcntl
import hashlib
import hmac
import json
import os
import pwd
import secrets
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .log import dziennik
from .settings import Ustawienia
from .authentication import BladAkcji

# Kropka odróżnia token od zwykłych kluczy sesji: alfabet `token_urlsafe` jej nie zawiera.
TOKEN_PREFIX = "dvt1."
TOKEN_BYTES = 32
MAX_TOKEN_LENGTH = 128
MAX_LIFETIME_S = 30 * 60
MIN_LIFETIME_S = 60
MAX_ACTIVE = 10
RETENTION_S = 3600
MAX_NOTE = 120
STORE_NAME = "verifier-tokens.json"
LOCK_NAME = "verifier-tokens.lock"
# Adres klienta z gniazda TCP (nigdy z nagłówka): tylko pętla zwrotna.
LOCAL_SOURCES = frozenset({"127.0.0.1", "::1"})
EVENT_NAME = "token-weryfikatora"
CLOCK_SKEW_S = 60


@dataclass(frozen=True)
class Grant:
    """Ważny token: identyfikator (12 znaków skrótu, bez możliwości odtworzenia tokenu), czasy i opis."""

    id: str
    issued: float
    expires: float
    note: str


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def token_id(digest: str) -> str:
    return digest[:12]


def looks_like_token(value: str | None) -> bool:
    return isinstance(value, str) and value.startswith(TOKEN_PREFIX)


def _valid_record(raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    digest, issued, expires, revoked = raw.get("hash"), raw.get("issued"), raw.get("expires"), raw.get("revoked")
    if not (isinstance(digest, str) and len(digest) == 64 and all(c in "0123456789abcdef" for c in digest)):
        return None
    for value in (issued, expires):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
    if revoked is not None and (isinstance(revoked, bool) or not isinstance(revoked, (int, float))):
        return None
    return {"hash": digest, "issued": float(issued), "expires": float(expires), "revoked": None if revoked is None else float(revoked),
            "note": str(raw.get("note") or "")[:MAX_NOTE], "issued_by": str(raw.get("issued_by") or "")[:64]}


class VerifierTokenStore:
    """Magazyn skrótów tokenów w pliku; usługa tylko czyta (`check`), polecenie lokalne zapisuje (`issue`, `revoke`)."""

    def __init__(self, state_dir: Path, clock: Callable[[], float] = time.time) -> None:
        self.state_dir = Path(state_dir)
        self.path = self.state_dir / STORE_NAME
        self._lock_path = self.state_dir / LOCK_NAME
        self._clock = clock
        self._mutex = threading.Lock()
        self._cache_key: tuple[int, int, int] | None = None
        self._cache: list[dict[str, Any]] = []

    # --- odczyt (usługa) -----------------------------------------------------------------------

    def _read(self) -> list[dict[str, Any]]:
        """Poprawne wpisy magazynu; brak pliku albo uszkodzenie daje pustą listę, czyli żaden token nie jest ważny."""
        try:
            stat = self.path.stat()
        except OSError:
            self._cache_key, self._cache = None, []
            return []
        key = (stat.st_mtime_ns, stat.st_size, stat.st_ino)
        with self._mutex:
            if key == self._cache_key:
                return self._cache
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            records = [r for r in (_valid_record(item) for item in raw.get("tokens", [])) if r is not None] if isinstance(raw, dict) else []
        except (OSError, ValueError) as blad:
            dziennik.blad_zrodla("verifier-token-magazyn", blad)
            records = []
        with self._mutex:
            self._cache_key, self._cache = key, records
        return records

    def check(self, token: str | None) -> Grant | None:
        """Grant dla ważnego tokenu; `None` dla nieznanego, odwołanego, wygasłego albo nieprawidłowo zbudowanego."""
        if token is None or not looks_like_token(token) or len(token) > MAX_TOKEN_LENGTH:
            return None
        digest = hash_token(token)
        found = None
        for record in self._read():
            if hmac.compare_digest(record["hash"], digest):
                found = record
        if found is None or found["revoked"] is not None:
            return None
        now = self._clock()
        expires = min(found["expires"], found["issued"] + MAX_LIFETIME_S)
        if now >= expires or now < found["issued"] - CLOCK_SKEW_S:
            return None
        return Grant(token_id(found["hash"]), found["issued"], expires, found["note"])

    # --- zapis (polecenie lokalne) --------------------------------------------------------------

    def _owner(self) -> tuple[int, int]:
        stat = self.state_dir.stat()
        return stat.st_uid, stat.st_gid

    def _own(self, path: Path) -> None:
        """Jako root plik dostaje właściciela katalogu stanu (konto usługi), inaczej usługa nie odczytałaby pliku 0600."""
        if os.geteuid() == 0:
            uid, gid = self._owner()
            os.chown(path, uid, gid)

    def _locked(self) -> Any:
        descriptor = os.open(self._lock_path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        try:
            self._own(self._lock_path)
            fcntl.flock(descriptor, fcntl.LOCK_EX)
        except BaseException:
            os.close(descriptor)
            raise
        return descriptor

    def _load_raw(self) -> list[dict[str, Any]]:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return []
        except (OSError, ValueError) as blad:
            raise BladAkcji("blad-systemu", "Magazyn tokenów weryfikatora jest uszkodzony; usuń plik verifier-tokens.json i wydaj token od nowa.") from blad
        return [r for r in (_valid_record(item) for item in raw.get("tokens", [])) if r is not None] if isinstance(raw, dict) else []

    def _write(self, records: list[dict[str, Any]]) -> None:
        temporary = self.state_dir / (STORE_NAME + ".nowy")
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as target:
            json.dump({"version": 1, "tokens": records}, target, ensure_ascii=False, separators=(",", ":"))
            target.flush()
            os.fsync(target.fileno())
        self._own(temporary)
        os.replace(temporary, self.path)

    def issue(self, minutes: float | None = None, note: str = "", issued_by: str = "") -> tuple[str, dict[str, Any]]:
        """Nowy token i jego opis publiczny (bez skrótu). Token jest zwrócony tylko tutaj; magazyn trzyma skrót."""
        seconds = MAX_LIFETIME_S if minutes is None else float(minutes) * 60
        if not (MIN_LIFETIME_S <= seconds <= MAX_LIFETIME_S):
            raise BladAkcji("zle-zadanie", "Ważność tokenu to od 1 do 30 minut.")
        token = TOKEN_PREFIX + secrets.token_urlsafe(TOKEN_BYTES)
        with self._exclusive_lock():
            now = self._clock()
            records = [r for r in self._load_raw() if max(r["expires"], r["revoked"] or 0.0) > now - RETENTION_S]
            if sum(1 for r in records if r["revoked"] is None and r["expires"] > now) >= MAX_ACTIVE:
                raise BladAkcji("limit-wpisow", f"Jest już {MAX_ACTIVE} ważnych tokenów weryfikatora. Odwołaj niepotrzebne: verifier-token revoke.")
            record = {"hash": hash_token(token), "issued": now, "expires": now + seconds, "revoked": None,
                      "note": " ".join(note.split())[:MAX_NOTE], "issued_by": issued_by[:64]}
            self._write([*records, record])
        return token, self._public(record, now)

    def revoke(self, identifier: str | None) -> list[str]:
        """Odwołuje ważny token o podanym identyfikatorze (albo jego jednoznacznym początku, co najmniej 6 znaków); `None` odwołuje wszystkie ważne."""
        with self._exclusive_lock():
            now = self._clock()
            records = self._load_raw()
            active = [r for r in records if r["revoked"] is None and r["expires"] > now]
            if identifier is None:
                chosen = active
            else:
                if len(identifier) < 6:
                    raise BladAkcji("zle-zadanie", "Podaj identyfikator tokenu (co najmniej 6 znaków) albo --all.")
                chosen = [r for r in active if token_id(r["hash"]).startswith(identifier.lower())]
                if len(chosen) > 1:
                    raise BladAkcji("zle-zadanie", "Identyfikator pasuje do kilku tokenów; podaj dłuższy.")
            if identifier is not None and not chosen:
                raise BladAkcji("nie-ma", "Nie ma ważnego tokenu o tym identyfikatorze.")
            for record in chosen:
                record["revoked"] = now
            if chosen:
                self._write(records)
            return [token_id(r["hash"]) for r in chosen]

    def listing(self) -> list[dict[str, Any]]:
        now = self._clock()
        return [self._public(r, now) for r in self._load_raw() if max(r["expires"], r["revoked"] or 0.0) > now - RETENTION_S]

    @staticmethod
    def _public(record: dict[str, Any], now: float) -> dict[str, Any]:
        state = "revoked" if record["revoked"] is not None else ("expired" if record["expires"] <= now else "active")
        return {"id": token_id(record["hash"]), "state": state, "issued": _iso(record["issued"]), "expires": _iso(min(record["expires"], record["issued"] + MAX_LIFETIME_S)),
                "note": record["note"], "issued_by": record["issued_by"]}

    def _exclusive_lock(self) -> "_FileLock":
        return _FileLock(self)


class _FileLock:
    def __init__(self, store: VerifierTokenStore) -> None:
        self._store = store
        self._descriptor: int | None = None

    def __enter__(self) -> None:
        self._descriptor = self._store._locked()

    def __exit__(self, *_: Any) -> None:
        if self._descriptor is not None:
            os.close(self._descriptor)
            self._descriptor = None


def _iso(unix: float) -> str:
    return datetime.fromtimestamp(unix, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# --- polecenie lokalne -----------------------------------------------------------------------------------


def require_service_account(state_dir: Path) -> None:
    """Wydawać i odwoływać może root albo właściciel katalogu stanu usługi (konto usługi); inne konta dostają odmowę."""
    try:
        owner = state_dir.stat().st_uid
    except OSError as blad:
        raise BladAkcji("blad-systemu", f"Katalog stanu usługi {state_dir} nie istnieje; usługa nie działa na tym serwerze.") from blad
    if os.geteuid() not in (0, owner):
        raise BladAkcji("brak-dostepu", "Token weryfikatora wydaje tylko konto root albo konto usługi (sudo danaco-diagnostic verifier-token …).")


def _operator() -> str:
    """Konto, które wydało token: pierwotny użytkownik sudo, a bez sudo bieżące konto."""
    name = os.environ.get("SUDO_USER")
    if name:
        return name
    try:
        return pwd.getpwuid(os.getuid()).pw_name
    except KeyError:
        return str(os.getuid())


def _journal(settings: Ustawienia, result: str, message: str, target: str, clock: Callable[[], float]) -> None:
    """Wydanie i odwołanie: dziennik systemowy oraz dziennik akcji (Historia czynności), ale tylko do istniejącego pliku miesięcznego,
    żeby root nie utworzył pliku, którego usługa nie mogłaby potem dopisywać."""
    dziennik.otworz()
    try:
        directory = settings.katalog_logow
        month_file = directory / f"akcje-{datetime.fromtimestamp(clock(), timezone.utc):%Y-%m}.jsonl"
        if month_file.is_file() and os.access(month_file, os.W_OK):
            dziennik.ustaw_katalog_akcji(directory)
    except OSError:
        pass
    dziennik.akcja("uwaga" if result == "ok" else "ostrzezenie", zdarzenie=EVENT_NAME, zrodlo="127.0.0.1", wynik=result, komunikat=message, cel={"nazwa": target})


def run(settings: Ustawienia, arguments: argparse.Namespace, clock: Callable[[], float] = time.time) -> int:
    """`danaco-diagnostic verifier-token issue|revoke|list`; wyniki na standardowym wyjściu, opisy i błędy na standardowym wyjściu błędów."""
    store = VerifierTokenStore(settings.katalog_stanu, clock)
    try:
        require_service_account(settings.katalog_stanu)
        if arguments.operation == "issue":
            token, record = store.issue(arguments.minutes, arguments.note or "", _operator())
            _journal(settings, "ok", f"Wydano token weryfikatora {record['id']}, ważny do {record['expires']}.", f"wydanie tokenu {record['id']}", clock)
            if arguments.json:
                json.dump({"token": token, **record}, sys.stdout, ensure_ascii=False)
                sys.stdout.write("\n")
            else:
                sys.stdout.write(token + "\n")
                print(f"Token {record['id']} ważny do {record['expires']} (tylko GET/HEAD, tylko 127.0.0.1). Odwołanie: danaco-diagnostic verifier-token revoke {record['id']}", file=sys.stderr)
            return 0
        if arguments.operation == "revoke":
            if not arguments.all and not arguments.id:
                raise BladAkcji("zle-zadanie", "Podaj identyfikator tokenu albo --all.")
            revoked = store.revoke(None if arguments.all else arguments.id)
            if revoked:
                _journal(settings, "ok", f"Odwołano tokeny weryfikatora: {', '.join(revoked)}.", "odwołanie tokenu " + ", ".join(revoked), clock)
            print(f"Odwołane tokeny: {len(revoked)}" + (f" ({', '.join(revoked)})" if revoked else ""))
            return 0
        listing = store.listing()
        if arguments.json:
            json.dump(listing, sys.stdout, ensure_ascii=False)
            sys.stdout.write("\n")
        else:
            for entry in listing:
                print(f"{entry['id']}  {entry['state']:<8} wydano {entry['issued']}  do {entry['expires']}  {entry['issued_by']}  {entry['note']}")
            if not listing:
                print("Brak tokenów weryfikatora.")
        return 0
    except BladAkcji as blad:
        print(f"verifier-token: {blad.komunikat}", file=sys.stderr)
        return 1


def add_parser(subparsers: Any) -> None:
    parser = subparsers.add_parser("verifier-token", help="token weryfikatora tylko do odczytu (GET/HEAD, 127.0.0.1, najwyżej 30 min): wydanie, odwołanie, wykaz")
    operations = parser.add_subparsers(dest="operation", required=True)
    issue = operations.add_parser("issue", help="wydaje token (jawny token na standardowe wyjście, tylko raz)")
    issue.add_argument("--minutes", type=float, default=None, help="ważność w minutach, od 1 do 30 (domyślnie 30)")
    issue.add_argument("--note", default="", help="opis (np. cel weryfikacji)")
    issue.add_argument("--json", action="store_true", help="wynik jako JSON (token i opis)")
    revoke = operations.add_parser("revoke", help="odwołuje token o podanym identyfikatorze albo wszystkie ważne (--all)")
    revoke.add_argument("id", nargs="?", default=None, help="identyfikator (co najmniej 6 znaków)")
    revoke.add_argument("--all", action="store_true", help="odwołaj wszystkie ważne tokeny")
    listing = operations.add_parser("list", help="wykaz tokenów z ostatniej godziny (bez skrótów i bez tokenów)")
    listing.add_argument("--json", action="store_true")
