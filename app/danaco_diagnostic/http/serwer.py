"""Serwery HTTP usługi: `SerwerHTTP` (jeden adres IPv4 dla strony i sąsiadów) i `SerwerHTTPGniazdo` (wejście Caddy przez gniazdo uniksowe).
Oba obsługują żądania klasą `Obsluga`, a liczbę równoczesnych połączeń ogranicza wspólna domieszka (`MAKS_POLACZEN`)."""

import grp
import os
import socket
import socketserver
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Any

from ..rdzen.dziennik import dziennik
from ..rdzen.uprawnienia_uslugi import moze_zmieniac_wlasciciela
from .limity import LIMIT_CZASU_POLACZENIA_S, MAKS_POLACZEN
from .obsluga import Obsluga
from .zadanie import Usluga

IP_FREEBIND = getattr(socket, "IP_FREEBIND", 15)

__all__ = ["IP_FREEBIND", "LIMIT_CZASU_POLACZENIA_S", "MAKS_POLACZEN", "OgraniczenieLiczbyPolaczen", "SerwerHTTP", "SerwerHTTPGniazdo"]


class OgraniczenieLiczbyPolaczen:
    """Domieszka serwerów: najwyżej `MAKS_POLACZEN` połączeń obsługiwanych naraz; nadmiarowe są zamykane bez odpowiedzi (Caddy i strona
    ponawiają żądanie). Miejsce zwalnia wątek żądania po jego zakończeniu."""

    def __init__(self, *argumenty: Any, **nazwane: Any) -> None:
        self._limit = threading.BoundedSemaphore(MAKS_POLACZEN)
        super().__init__(*argumenty, **nazwane)

    def process_request(self, request: Any, client_address: Any) -> None:
        if not self._limit.acquire(blocking=False):
            self.shutdown_request(request)  # type: ignore[attr-defined]
            return
        try:
            super().process_request(request, client_address)  # type: ignore[misc]
        except BaseException:
            # Wątek żądania nie wystartował (np. limit zadań jednostki), więc nie zwolni miejsca: bez tego po 64 takich błędach usługa nie przyjęłaby żadnego połączenia.
            self._limit.release()
            raise

    def process_request_thread(self, request: Any, client_address: Any) -> None:
        try:
            super().process_request_thread(request, client_address)  # type: ignore[misc]
        finally:
            self._limit.release()


class SerwerHTTP(OgraniczenieLiczbyPolaczen, ThreadingHTTPServer):
    """Serwer na jednym adresie IPv4; adres spoza interfejsów (WireGuard przed startem) wiąże dzięki IP_FREEBIND."""

    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 32
    przez_caddy = False  # ruch z Caddy wchodzi wyłącznie gniazdem uniksowym (`SerwerHTTPGniazdo`)

    def __init__(self, adres: tuple[str, int], usluga: Usluga) -> None:
        self.usluga = usluga
        super().__init__(adres, Obsluga)

    def server_bind(self) -> None:
        self.socket.setsockopt(socket.SOL_IP, IP_FREEBIND, 1)
        super().server_bind()


class SerwerHTTPGniazdo(OgraniczenieLiczbyPolaczen, socketserver.ThreadingUnixStreamServer):
    """Wejście Caddy przez gniazdo uniksowe: łączy się tylko Caddy (gniazdo 0660, grupa Caddy), więc nagłówkowi
    X-Forwarded-For od Caddy można ufać — proces lokalny bez tej grupy nie podszyje się pod adres z internetu."""

    daemon_threads = True
    request_queue_size = 32
    przez_caddy = True

    def __init__(self, sciezka: Path, usluga: Usluga, grupa: str) -> None:
        self.usluga = usluga
        self.sciezka = sciezka
        self.grupa = grupa
        sciezka.unlink(missing_ok=True)
        super().__init__(str(sciezka), Obsluga)

    def server_bind(self) -> None:
        """Gniazdo powstaje od razu z prawami 0600 (umask 0177 na czas `bind`, inaczej dostałoby prawa z umask jednostki — 0755),
        dostaje grupę Caddy i 0660, a dopiero potem `server_activate` otwiera nasłuch: w żadnej chwili inne konto nie może się połączyć
        z wejściem, którego nagłówek X-Forwarded-For jest zaufany. Umask jest procesowa, więc okno trwa tylko jedno wywołanie `bind`."""
        poprzednia = os.umask(0o177)
        try:
            super().server_bind()
        finally:
            os.umask(poprzednia)
        self._ustaw_prawa_gniazda()

    def _ustaw_prawa_gniazda(self) -> None:
        try:
            gid = grp.getgrnam(self.grupa).gr_gid
        except KeyError:
            gid = None
        grupa_ustawiona = False
        if gid is not None:
            try:
                # Root albo konto usługi z CAP_CHOWN ustawia też właściciela; bez tego proces zmienia tylko grupę (wolno, gdy do niej należy).
                os.chown(self.sciezka, 0 if moze_zmieniac_wlasciciela() else -1, gid)
                grupa_ustawiona = True
            except OSError as blad:
                dziennik.ostrzezenie(f"Gniazdo Caddy {self.sciezka}: nie udało się ustawić grupy „{self.grupa}” ({blad}); gniazdo zostaje 0600 "
                                     "i Caddy nie ma do niego dostępu — dodaj konto usługi do grupy (SupplementaryGroups).")
        elif self.grupa:
            dziennik.ostrzezenie(f"Gniazdo Caddy {self.sciezka}: grupa „{self.grupa}” nie istnieje; gniazdo zostaje 0600.")
        os.chmod(self.sciezka, 0o660 if grupa_ustawiona else 0o600)

    def get_request(self) -> tuple[Any, Any]:
        polaczenie, _ = self.socket.accept()
        return polaczenie, ("caddy", 0)

    def server_close(self) -> None:
        super().server_close()
        self.sciezka.unlink(missing_ok=True)
