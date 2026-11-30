# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Edytor plików w trybie porcjowym po stronie usługi: odczyt fragmentów, wyszukiwanie i sesja zapisu z treścią łat wysyłaną porcjami.

Odczyt (`open`, `read`, `search`, `line`) przekazuje żądanie do operacji `edytor-duzy-*` na serwerze docelowym; usługa nie trzyma treści pliku.
Zapis jest czynnością w czterech krokach, a treść łat nigdy nie przechodzi przez pamięć usługi w całości:

1. `begin` — sprawdza plik na serwerze docelowym (wersja, możliwość zapisu, rozmiar), waliduje listę łat (zakresy, limit 1 GiB, liczba) i zakłada sesję zapisu
   z plikiem tymczasowym w katalogu `data/edytor-duzy/<sesja>` (po sprawdzeniu wolnego miejsca);
2. `chunk` — kolejne porcje nowej treści (surowe bajty UTF-8, do 8 MiB) dopisywane do pliku sesji; porcje muszą przychodzić po kolei,
   powtórzenie ostatniej jest przyjmowane bez dopisania;
3. `prepare` — strumień pliku sesji trafia do operacji `edytor-duzy-przygotuj` (sumy SHA-256, różnice, konflikt); sesja dostaje token zapisu;
4. `save` — hasło dla pliku chronionego (ta sama funkcja co w edytorze pełnego tekstu), potem strumień do operacji `edytor-duzy-zapisz`.

Sesja kończy się zapisem, błędem, `cancel` albo wygaśnięciem; jej katalog jest wtedy usuwany, a przy starcie usługi usuwane są osierocone katalogi.
Treści plików i hasła nie trafiają do dziennika; w historii zostają ścieżka, sumy, rozmiar, liczba łat i nazwa kopii w koszu.
"""

import hashlib
import re
import secrets
import shutil
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import file_editor, file_editor_chunked as target
from .log import dziennik
from .explorer import BladPliku
from .file_editor_service import sprawdz_haslo_zapisu
from .server_files import PlikiSerwerow
from .settings import Ustawienia
from .authentication import BladAkcji, Uwierzytelnianie

MAX_CHUNK_B = 8 * 1024 * 1024
MAX_SESSIONS = 4
SPARE_DISK_B = 64 * 1024 * 1024
MIN_UPLOAD_VALIDITY_S = 600
STATE_LIMIT_S = 30
READ_LIMIT_S = 60
SEARCH_LIMIT_S = 60
LINE_LIMIT_S = 90
PREPARE_LIMIT_S = 900
SAVE_LIMIT_S = 1800
ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{20,64}$")
READ_FIELDS = ("przesuniecie", "dlugosc", "kierunek", "od_min", "koniec_maks", "wyrownaj", "licz_wiersze", "zmieniono_ns")
SEARCH_FIELDS = ("wzor", "od", "kierunek", "wielkosc_liter", "zmieniono_ns")
LINE_FIELDS = ("numer", "zmieniono_ns")


def _bad(message: str, code: str = "dane-niepoprawne") -> BladAkcji:
    return BladAkcji(code, message)


def _convert(error: BladPliku) -> BladAkcji:
    return BladAkcji(error.kod, error.komunikat)


def _path(request: dict[str, Any]) -> str:
    path = request.get("sciezka")
    if not isinstance(path, str) or not path.startswith("/") or "\x00" in path or len(path) > 4096:
        raise BladAkcji("sciezka-niepoprawna", "Niepoprawna ścieżka.")
    return path


def _version(request: dict[str, Any], required: bool = False) -> str | None:
    version = request.get("zmieniono_ns")
    if version is None and not required:
        return None
    if not (isinstance(version, str) and file_editor.WZOR_WERSJI.match(version)):
        raise _bad("Niepoprawna wersja pliku.")
    return version


@dataclass
class Session:
    id: str
    server: str
    path: str
    source: str
    version: str
    size_before: int
    patches: list[dict[str, int]]
    total_new_b: int
    directory: Path
    file: Path
    expires: float
    state: str = "otwarta"
    received_b: int = 0
    next_chunk: int = 0
    current_patch: int = 0
    patch_received: int = 0
    last_chunk: tuple[int, int, str] | None = None
    prepared: dict[str, Any] | None = None
    lock: threading.Lock = field(default_factory=threading.Lock)

    def advance(self) -> None:
        while self.current_patch < len(self.patches) and self.patch_received >= self.patches[self.current_patch]["dlugosc_nowego"]:
            self.current_patch += 1
            self.patch_received = 0

    @property
    def complete(self) -> bool:
        return self.current_patch >= len(self.patches)


class ChunkedEditorService:
    def __init__(self, settings: Callable[[], Ustawienia], files: PlikiSerwerow, authentication: Uwierzytelnianie,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self._settings = settings
        self._files = files
        self._authentication = authentication
        self._clock = clock
        self._lock = threading.Lock()
        self._sessions: dict[str, Session] = {}
        self.clear_orphans()

    @property
    def _protected(self) -> list[str]:
        return list(self._settings().edytor_plikow.chronione)

    @property
    def spool(self) -> Path:
        return self._settings().katalog_edytora_duzego

    def clear_orphans(self) -> int:
        """Przy starcie usługi: katalogi sesji z poprzedniego uruchomienia nie mają już właściciela w pamięci, więc są usuwane."""
        removed = 0
        if self.spool.is_dir():
            for child in self.spool.iterdir():
                if child.is_dir() and not child.is_symlink():
                    shutil.rmtree(child, ignore_errors=True)
                else:
                    child.unlink(missing_ok=True)
                removed += 1
        return removed

    # --- odczyt -----------------------------------------------------------------------------------------

    def _call(self, server: str, operation: str, parameters: dict[str, Any], limit_s: float) -> dict[str, Any]:
        return self._files.json(server, operation, parameters, czas_s=limit_s)

    def open(self, server: str, request: dict[str, Any]) -> dict[str, Any]:
        """Rozmiar, wersja, rodzaj, możliwość zapisu i ochrona pliku; limity trybu porcjowego dla strony."""
        result = self._call(server, "edytor-duzy-stan", {"sciezka": _path(request), "chronione": self._protected}, STATE_LIMIT_S)
        result["wymaga_hasla"] = result.get("ochrona") is not None
        result["sprawdzanie_s"] = self._settings().edytor_plikow.sprawdzanie_zmian_s
        result["porcja_maks_b"] = MAX_CHUNK_B
        result["lat_maks"] = target.MAX_PATCHES
        return result

    def read(self, server: str, request: dict[str, Any]) -> dict[str, Any]:
        return self._call(server, "edytor-duzy-czytaj", {"sciezka": _path(request), **{k: request[k] for k in READ_FIELDS if k in request}}, READ_LIMIT_S)

    def search(self, server: str, request: dict[str, Any]) -> dict[str, Any]:
        return self._call(server, "edytor-duzy-szukaj", {"sciezka": _path(request), **{k: request[k] for k in SEARCH_FIELDS if k in request}}, SEARCH_LIMIT_S)

    def line(self, server: str, request: dict[str, Any]) -> dict[str, Any]:
        return self._call(server, "edytor-duzy-wiersz", {"sciezka": _path(request), **{k: request[k] for k in LINE_FIELDS if k in request}}, LINE_LIMIT_S)

    # --- sesje zapisu -----------------------------------------------------------------------------------------

    def _validity_s(self) -> int:
        return max(MIN_UPLOAD_VALIDITY_S, self._settings().edytor_plikow.wazny_podglad_s)

    def _drop(self, session: Session) -> None:
        with self._lock:
            if self._sessions.get(session.id) is session:
                del self._sessions[session.id]
        shutil.rmtree(session.directory, ignore_errors=True)

    def _sweep(self) -> None:
        now = self._clock()
        with self._lock:
            expired = [s for s in self._sessions.values() if s.expires <= now and s.state != "zapisywana"]
        for session in expired:
            self._drop(session)

    def _session(self, session_id: Any, source: str, states: tuple[str, ...]) -> Session:
        self._sweep()
        with self._lock:
            session = self._sessions.get(session_id) if isinstance(session_id, str) and ID_PATTERN.match(session_id) else None
        if session is None or session.source != source:
            raise BladAkcji("token-niewazny", "Sesja zapisu wygasła albo nie istnieje. Zapisz jeszcze raz.")
        if session.state not in states:
            raise BladAkcji("session-busy", "Ta sesja zapisu jest już w innym kroku. Zapisz jeszcze raz.")
        return session

    def active_sessions(self) -> int:
        with self._lock:
            return len(self._sessions)

    def begin(self, server: str, request: dict[str, Any], source: str) -> dict[str, Any]:
        """Sprawdza plik i łaty, zakłada sesję zapisu. Nic nie jest zapisywane na serwerze docelowym."""
        self._sweep()
        path, version = _path(request), _version(request, required=True)
        info = self._call(server, "edytor-duzy-stan", {"sciezka": path, "chronione": self._protected}, STATE_LIMIT_S)
        if info.get("zmieniono_ns") != version:
            raise BladAkcji("plik-zmieniony", "Plik zmienił się na serwerze po otwarciu. Otwórz go ponownie, żeby nie nadpisać zmian.")
        write = info.get("zapis") or {}
        if not write.get("mozliwy"):
            code = "za-duzy" if write.get("powod") == "too-large" else "brak-dostepu"
            raise BladAkcji(code, write.get("opis") or "Tego pliku nie można zapisać.")
        try:
            patches = target.parse_patches(request.get("lata"), int(info["rozmiar"]))
        except BladPliku as error:
            raise _convert(error) from error
        total = sum(p.new_len for p in patches)
        description = [{"przesuniecie": p.offset, "dlugosc_starego": p.old_len, "dlugosc_nowego": p.new_len} for p in patches]
        spool = self.spool
        spool.mkdir(mode=0o700, parents=True, exist_ok=True)
        with self._lock:
            for old in [s for s in self._sessions.values() if (s.server, s.path, s.source) == (server, path, source) and s.state != "zapisywana"]:
                del self._sessions[old.id]
                shutil.rmtree(old.directory, ignore_errors=True)
            reserved = sum(s.total_new_b - s.received_b for s in self._sessions.values())
            if len(self._sessions) >= MAX_SESSIONS:
                raise BladAkcji("session-limit", f"Trwa już {MAX_SESSIONS} zapisów dużych plików. Poczekaj na ich koniec.")
            if shutil.disk_usage(spool).free < total + reserved + SPARE_DISK_B:
                raise BladAkcji("brak-miejsca", "Na serwerze usługi nie ma dość wolnego miejsca na tymczasowe zapisanie zmian.")
            session_id = secrets.token_urlsafe(24)
            directory = spool / session_id
            directory.mkdir(mode=0o700)
            session = Session(session_id, server, path, source, version, int(info["rozmiar"]), description, total, directory, directory / "lata.bin",
                              self._clock() + self._validity_s())
            session.file.touch(mode=0o600)
            session.advance()
            self._sessions[session_id] = session
        return {"sesja": session_id, "porcja_maks_b": MAX_CHUNK_B, "wygasa_s": self._validity_s(), "lat": len(description), "bajty_nowe": total,
                "rozmiar_przed": session.size_before}

    def chunk(self, session_id: Any, number: int, patch: int, data: bytes, source: str) -> dict[str, Any]:
        """Kolejna porcja nowej treści łaty `patch` (surowe bajty UTF-8). Błąd walidacji nie niszczy sesji: porcję można wysłać ponownie."""
        if not data:
            raise _bad("Porcja jest pusta.", "zle-zadanie")
        if len(data) > MAX_CHUNK_B:
            raise BladAkcji("za-duzy", "Porcja jest za duża (limit 8 MiB). Wyślij mniejszą.")
        if b"\x00" in data:
            raise _bad("Porcja zawiera bajt zerowy, więc nie jest tekstem.")
        try:
            data.decode("utf-8")
        except UnicodeDecodeError as error:
            raise _bad("Porcja nie jest poprawnym UTF-8 (musi kończyć się na granicy znaku).") from error
        session = self._session(session_id, source, ("otwarta",))
        checksum = hashlib.sha256(data).hexdigest()
        with session.lock:
            if session.last_chunk == (number, len(data), checksum) and number == session.next_chunk - 1:
                return self._chunk_answer(session, number)
            if number != session.next_chunk:
                raise BladAkcji("chunk-out-of-order", f"Oczekiwano porcji numer {session.next_chunk}, a przyszła {number}. Wyślij porcje po kolei.")
            session.advance()
            if session.complete or patch != session.current_patch:
                raise BladAkcji("chunk-out-of-order", "Porcja nie należy do bieżącej zmiany. Wyślij porcje po kolei.")
            declared = session.patches[patch]["dlugosc_nowego"]
            if session.patch_received + len(data) > declared:
                raise BladAkcji("chunk-too-large", "Porcje przekraczają zadeklarowaną długość zmiany.")
            try:
                with session.file.open("ab") as handle:
                    handle.write(data)
            except OSError as error:
                self._drop(session)
                raise BladAkcji("blad-systemu", "Nie udało się zapisać porcji na serwerze usługi. Zapisz jeszcze raz.") from error
            session.patch_received += len(data)
            session.received_b += len(data)
            session.next_chunk = number + 1
            session.last_chunk = (number, len(data), checksum)
            session.expires = self._clock() + self._validity_s()
            session.advance()
            return self._chunk_answer(session, number)

    @staticmethod
    def _chunk_answer(session: Session, number: int) -> dict[str, Any]:
        return {"numer": number, "przyjeto_b": session.received_b, "pozostalo_b": session.total_new_b - session.received_b, "kompletne": session.complete}

    def prepare(self, session_id: Any, source: str) -> dict[str, Any]:
        """Podgląd zapisu: serwer docelowy składa wynik na sucho (sumy, różnice, konflikt). Token zapisu dostaje tylko podgląd bez konfliktu i bez przeszkód."""
        session = self._session(session_id, source, ("otwarta", "przygotowana"))
        with session.lock:
            session.advance()
            if not session.complete or session.received_b != session.total_new_b:
                raise BladAkcji("upload-incomplete", "Nie wszystkie zmiany zostały wysłane na serwer usługi. Zapisz jeszcze raz.")
            parameters = {"sciezka": session.path, "zmieniono_ns": session.version, "lata": session.patches, "chronione": self._protected}
            try:
                with session.file.open("rb") as handle:
                    result = self._files.strumien(session.server, "edytor-duzy-przygotuj", parameters, session.total_new_b, handle, PREPARE_LIMIT_S)
            except BladAkcji:
                self._drop(session)
                raise
        protected = result.get("ochrona") is not None
        copy_possible = bool(result.get("kopia_mozliwa"))
        warnings = []
        if protected:
            warnings.append("Plik jest chroniony: zapis wymaga ponownego podania hasła.")
        if not copy_possible:
            warnings.append("Poprzedniej wersji nie da się odłożyć do kosza na tym serwerze, więc zapis bez wyraźnej zgody zostanie wstrzymany.")
        if (result.get("rozmiar_po") or 0) > 256 * 1024 * 1024:
            warnings.append("Zapis dużego pliku może potrwać kilka minut.")
        result.update(wymaga_hasla=protected, ostrzezenia=warnings, ryzyko="wysokie" if protected else "niskie", token=None, wygasa_s=0, sesja=session.id)
        write = result.get("zapis") or {}
        if result.get("konflikt") or not write.get("mozliwy") or result.get("bez_zmian"):
            self._drop(session)
            return result
        validity = self._settings().edytor_plikow.wazny_podglad_s
        with session.lock:
            session.state = "przygotowana"
            session.prepared = {"suma_przed": result["suma_przed"], "suma_po": result["suma_po"], "chroniony": protected, "kopia_mozliwa": copy_possible}
            session.expires = self._clock() + validity
        result["token"], result["wygasa_s"] = session.id, validity
        return result

    def save(self, server: str, request: dict[str, Any], source: str) -> dict[str, Any]:
        """Zapis zatwierdzonego podglądu. Po sprawdzeniu hasła każdy wynik (także błąd) kończy sesję: kolejny zapis wymaga nowego podglądu."""
        session = self._session(request.get("token", request.get("sesja")), source, ("przygotowana",))
        if session.server != server:
            raise BladAkcji("token-niewazny", "Sesja zapisu dotyczy innego serwera. Zapisz jeszcze raz.")
        prepared = session.prepared or {}
        goal = {"sciezka": session.path}
        if prepared.get("chroniony"):
            sprawdz_haslo_zapisu(self._authentication, request.get("haslo"), server, goal, source)
        without_copy = request.get("bez_kopii") is True and not prepared.get("kopia_mozliwa")
        with session.lock:
            if session.state != "przygotowana":
                raise BladAkcji("session-busy", "Ta sesja zapisu jest już w innym kroku. Zapisz jeszcze raz.")
            session.state = "zapisywana"
        parameters = {"sciezka": session.path, "zmieniono_ns": session.version, "lata": session.patches, "chronione": self._protected,
                      "suma_przed": prepared["suma_przed"], "suma_po": prepared["suma_po"], **({"bez_kopii": True} if without_copy else {})}
        try:
            with session.file.open("rb") as handle:
                result = self._files.strumien(server, "edytor-duzy-zapisz", parameters, session.total_new_b, handle, SAVE_LIMIT_S)
        except BladAkcji as error:
            dziennik.akcja("ostrzezenie", akcja="pliki-zapisz", serwer=server, cel={**goal, "chroniony": bool(prepared.get("chroniony")), "lata": len(session.patches)},
                           zrodlo=source, wynik="blad:" + error.kod, zdarzenie="wykonanie", komunikat=error.komunikat)
            raise
        finally:
            self._drop(session)
        agree = result.get("suma_zgodna") is True and result.get("suma") == prepared["suma_po"]
        result["suma_zgodna"] = agree
        copy = result.get("kopia") if isinstance(result.get("kopia"), dict) else None
        goal.update({
            "suma_przed": result.get("suma_przed"), "suma": result.get("suma"), "rozmiar": result.get("rozmiar"), "chroniony": bool(prepared.get("chroniony")),
            "kopia": copy.get("nazwa") if copy else ("pominieta" if result.get("kopia_pominieta") else None), "nowy": False,
            "weryfikacja": "zgodna" if agree else "niezgodna", "lata": result.get("lata"), "zmieniono_b": result.get("zmieniono_b"),
        })
        dziennik.akcja("uwaga" if prepared.get("chroniony") or not agree else "info", akcja="pliki-zapisz", serwer=server, cel=goal, zrodlo=source,
                       wynik="ok" if agree else "suma-niezgodna", zdarzenie="wykonanie",
                       komunikat=None if agree else "Po zapisie plik ma inną sumę niż zatwierdzona treść: ktoś zmienił go równocześnie.")
        return result

    def cancel(self, session_id: Any, source: str) -> dict[str, Any]:
        """Porzucenie sesji (np. zamknięcie okna zapisu); powtórzenie i nieznana sesja nie są błędem."""
        with self._lock:
            session = self._sessions.get(session_id) if isinstance(session_id, str) else None
        if session is not None and session.source == source and session.state != "zapisywana":
            self._drop(session)
        return {"anulowano": session is not None}
