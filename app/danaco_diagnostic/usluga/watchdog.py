"""Współpraca z systemd: powiadomienia `sd_notify` (`READY=1`, `WATCHDOG=1`, `STOPPING=1`) i pętla główna procesu usługi.

Pętla główna czeka na SIGTERM albo SIGINT i co kilka sekund melduje się watchdogowi systemd, ale tylko dopóki zbieranie stanu robi postęp
(gotowa próbka albo zakończone polecenie nie rzadziej niż co `MAKS_BRAK_POSTEPU_DLA_WATCHDOGA_S`). Gdy zbieranie stoi, usługa przestaje się zgłaszać i systemd
uruchamia ją od nowa (`WatchdogSec` w jednostce musi być dłuższy niż ten próg)."""

import os
import select
import signal
import socket
from collections.abc import Callable

from ..rdzen.dziennik import dziennik

# Watchdog systemd dostaje WATCHDOG=1, dopóki zbieranie robi postęp (gotowa próbka albo zakończone polecenie) nie rzadziej niż co tyle sekund.
MAKS_BRAK_POSTEPU_DLA_WATCHDOGA_S = 120
MAKS_WIEK_PROBKI_DLA_WATCHDOGA_S = MAKS_BRAK_POSTEPU_DLA_WATCHDOGA_S  # alias do fali 3
PRZERWA_WATCHDOGA_S = 10


def powiadom_systemd(tekst: str) -> None:
    """Wysyła komunikat na gniazdo `NOTIFY_SOCKET` (bez niego — poza systemd — nic nie robi); błąd wysyłki tylko trafia do dziennika."""
    sciezka = os.environ.get("NOTIFY_SOCKET")
    if not sciezka:
        return
    if sciezka.startswith("@"):
        sciezka = "\0" + sciezka[1:]
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as gniazdo:
            gniazdo.connect(sciezka)
            gniazdo.sendall(tekst.encode("utf-8"))
    except OSError as blad:
        dziennik.blad_zrodla("systemd-powiadomienie", blad)


class NasluchSygnalow:
    """Gniazda nasłuchu końca procesu: po SIGTERM albo SIGINT jądro Pythona zapisuje bajt do `zapis` (`set_wakeup_fd`), a pętla główna czeka na `odczyt`.

    Sygnał budzi pętlę przez gniazdo, a nie przez obsługę w Pythonie, która ustawiałaby zdarzenie `threading.Event`: ta obsługa może wywołać się w chwili, gdy
    wątek główny trzyma blokadę zdarzenia, i zawiesić usługę. Obsługa w Pythonie jest więc pusta. Oba gniazda muszą żyć tak długo jak proces (zamknięcie
    `zapis` kończyłoby nasłuch natychmiast, bo `odczyt` widziałby koniec strumienia), dlatego trzyma je ten obiekt."""

    def __init__(self) -> None:
        self.odczyt, self.zapis = socket.socketpair()
        self.odczyt.setblocking(False)
        self.zapis.setblocking(False)

    def zainstaluj(self) -> "NasluchSygnalow":
        """Od tej chwili SIGTERM i SIGINT budzą `czekaj` zamiast przerywać proces; wołać przed startem usługi, żeby sygnał z pierwszych sekund nie przepadł."""
        signal.set_wakeup_fd(self.zapis.fileno(), warn_on_full_buffer=False)
        for sygnal in (signal.SIGTERM, signal.SIGINT):
            signal.signal(sygnal, _nie_rob_nic)
        return self

    def czekaj(self, limit_s: float) -> bool:
        """Prawda, gdy przyszedł sygnał końca; fałsz po `limit_s` sekundach ciszy."""
        return bool(select.select([self.odczyt], [], [], limit_s)[0])


def _nie_rob_nic(*_: object) -> None:
    return None


def czekaj_do_konca(nasluch: NasluchSygnalow, wiek_bez_postepu: Callable[[], float], przerwa_s: float = PRZERWA_WATCHDOGA_S,
                    maks_brak_postepu_s: float = MAKS_BRAK_POSTEPU_DLA_WATCHDOGA_S) -> None:
    """Pętla główna: wraca po sygnale końca; do tego czasu co `przerwa_s` melduje się watchdogowi, jeśli zbieranie robi postęp."""
    while not nasluch.czekaj(przerwa_s):
        wiek = wiek_bez_postepu()
        if wiek < maks_brak_postepu_s:
            powiadom_systemd("WATCHDOG=1")
        else:
            dziennik.blad(f"zbieranie nie robi postępu od {wiek:.0f} s (żadne polecenie ani sekcja próbki się nie skończyły) — usługa nie zgłasza się do watchdoga systemd")
