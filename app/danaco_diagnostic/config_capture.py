# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Niezależne wychwytywanie każdego uruchomienia Claude na serwerze, także kilkusekundowego.

Rozwiązanie ma dwie warstwy, bo żadna sama nie obejmuje wszystkich przypadków:

1. Zdarzenia jądra (konektor procesów, `NETLINK_CONNECTOR`, grupa `CN_IDX_PROC`): jądro wysyła zdarzenie przy każdym `exec`,
   więc nie ma okna próbkowania, w którym krótki proces mógłby zniknąć niezauważony. Zaraz po zdarzeniu usługa czyta
   `/proc/<pid>/{exe,cmdline,…}`; proces kilkusekundowy żyje wtedy jeszcze setki milisekund (uruchomienie Code CLI trwa
   dłużej niż odczyt), a proces, który zniknął przed odczytem, jest liczony jako `bez_odczytu` w statystykach, żeby luka była widoczna.
   Zdarzenie `exit` dopisuje kod zakończenia.
2. Okresowe przeglądanie `/proc` (domyślnie co 5 s) jako siatka bezpieczeństwa: łapie procesy z czasu, gdy usługa nie działała,
   uruchomienia utracone przy przepełnieniu bufora gniazda oraz wszystko, gdy gniazda konektora nie da się otworzyć (brak
   uprawnień, jądro bez konektora) — wtedy tryb to `skan`, a statystyki mówią, że krótkie procesy mogą umknąć.

Rozwiązania odrzucone: `auditd` (pakiet spoza listy dozwolonych i reguły w `/etc/audit`, czyli zmiana systemu), eBPF/`bpftrace`
(program uruchamiany jako osobna usługa, bez zysku względem konektora, który daje to samo zdarzenie `exec` bez ładowania programu
do jądra). Konektor wymaga `CAP_NET_ADMIN`; usługa działa jako root bez ograniczenia zdolności.
"""

import errno
import hashlib
import os
import pwd
import socket
import struct
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .config_report import zapisz_statystyki
from .config_recognition import DaneProcesu, rodzaj_binarki, rozpoznaj, zmienne_z_environ
from .config_launches import RejestrUruchomien
from .log import dziennik
from .processes import _odczytaj, _rozbierz_stat, _rozbierz_status
from .settings import Ustawienia

NETLINK_CONNECTOR = 11
CN_IDX_PROC = 1
CN_VAL_PROC = 1
PROC_CN_MCAST_LISTEN = 1
PROC_EVENT_EXEC = 0x00000002
PROC_EVENT_EXIT = 0x80000000
NLMSG_DONE = 3
SO_RCVBUFFORCE = 33
ROZMIAR_BUFORA_GNIAZDA = 8 * 1024 * 1024
NAGLOWEK_NL = struct.Struct("=IHHII")
NAGLOWEK_CN = struct.Struct("=IIIIHH")
NAGLOWEK_ZDARZENIA = struct.Struct("=IIQ")
DANE_EXEC = struct.Struct("=ii")
DANE_EXIT = struct.Struct("=iiII")
MANAGED_SETTINGS_DEFAULT_PATH = "etc/claude-code/managed-settings.json"
MAKS_ZMIENNYCH_B = 1 << 20
MAKS_PRZODKOW = 64
CO_ILE_SKANU_S = 5.0
CO_ILE_STATYSTYK_S = 30.0
# Krótkie oczekiwanie na zdarzenie, żeby zatrzymanie usługi nie czekało na skan.
CZAS_OCZEKIWANIA_NA_ZDARZENIE_S = 1.0
CO_ILE_SPRZATANIA_S = 3600.0
MAKS_SLEDZONYCH = 2000
MAKS_ZYWYCH = 500
CLK_TCK = os.sysconf("SC_CLK_TCK")


def komunikat_subskrypcji(port: int) -> bytes:
    """Prośba o zdarzenia procesów: nagłówek netlink, nagłówek konektora i operacja `PROC_CN_MCAST_LISTEN`."""
    operacja = struct.pack("=I", PROC_CN_MCAST_LISTEN)
    cn = NAGLOWEK_CN.pack(CN_IDX_PROC, CN_VAL_PROC, 0, 0, len(operacja), 0)
    dlugosc = NAGLOWEK_NL.size + len(cn) + len(operacja)
    return NAGLOWEK_NL.pack(dlugosc, NLMSG_DONE, 0, 0, port) + cn + operacja


def rozbierz_datagram(dane: bytes) -> list[tuple[str, int, int | None, int | None]]:
    """Zdarzenia `exec` i `exit` z datagramu konektora: (rodzaj, numer procesu, kod wyjścia, sygnał). Inne zdarzenia są pomijane.
    Jądro zgłasza `exit` przy końcu każdego wątku, więc zdarzenie wątku innego niż główny (numer wątku różny od numeru procesu) nie oznacza końca procesu."""
    wynik: list[tuple[str, int, int | None, int | None]] = []
    przesuniecie = 0
    while przesuniecie + NAGLOWEK_NL.size <= len(dane):
        dlugosc, typ, *_ = NAGLOWEK_NL.unpack_from(dane, przesuniecie)
        if dlugosc < NAGLOWEK_NL.size or przesuniecie + dlugosc > len(dane):
            break
        poczatek = przesuniecie + NAGLOWEK_NL.size
        koniec = przesuniecie + dlugosc
        przesuniecie += (dlugosc + 3) & ~3
        if typ != NLMSG_DONE or poczatek + NAGLOWEK_CN.size + NAGLOWEK_ZDARZENIA.size > koniec:
            continue
        indeks, wartosc, *_ = NAGLOWEK_CN.unpack_from(dane, poczatek)
        if (indeks, wartosc) != (CN_IDX_PROC, CN_VAL_PROC):
            continue
        poczatek += NAGLOWEK_CN.size
        co, _, _ = NAGLOWEK_ZDARZENIA.unpack_from(dane, poczatek)
        poczatek += NAGLOWEK_ZDARZENIA.size
        if co == PROC_EVENT_EXEC and poczatek + DANE_EXEC.size <= koniec:
            _, tgid = DANE_EXEC.unpack_from(dane, poczatek)
            wynik.append(("exec", tgid, None, None))
        elif co == PROC_EVENT_EXIT and poczatek + DANE_EXIT.size <= koniec:
            pid_watku, tgid, kod, sygnal = DANE_EXIT.unpack_from(dane, poczatek)
            if pid_watku != tgid:
                continue
            wynik.append(("exit", tgid, kod >> 8 if kod & 0xFF == 0 else None, sygnal))
    return wynik


def otworz_gniazdo() -> socket.socket:
    """Gniazdo konektora zapisane na zdarzenia procesów; `OSError`, gdy brak uprawnień albo konektora w jądrze."""
    gniazdo = socket.socket(socket.AF_NETLINK, socket.SOCK_DGRAM, NETLINK_CONNECTOR)
    try:
        gniazdo.bind((0, CN_IDX_PROC))
        try:
            gniazdo.setsockopt(socket.SOL_SOCKET, SO_RCVBUFFORCE, ROZMIAR_BUFORA_GNIAZDA)
        except OSError:
            gniazdo.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, ROZMIAR_BUFORA_GNIAZDA)
        gniazdo.send(komunikat_subskrypcji(gniazdo.getsockname()[0]))
    except OSError:
        gniazdo.close()
        raise
    return gniazdo


class CzytnikProc:
    """Odczyty `/proc` jednego procesu; każdy odczyt może się nie udać, bo proces zniknął."""

    def __init__(self, proc: Path = Path("/proc")) -> None:
        self.proc = proc
        self._konta: dict[int, tuple[str, bool]] = {}

    def exe(self, pid: int) -> str | None:
        try:
            return os.readlink(self.proc / str(pid) / "exe")
        except OSError:
            return None

    def argv(self, pid: int) -> list[str] | None:
        surowe = _odczytaj(self.proc / str(pid) / "cmdline", 1 << 16)
        if surowe is None:
            return None
        if not surowe:
            return []
        return [a.decode("utf-8", errors="replace") for a in surowe.removesuffix(b"\0").split(b"\0")]

    def ppid(self, pid: int) -> int | None:
        surowe = _odczytaj(self.proc / str(pid) / "stat")
        stat = _rozbierz_stat(surowe.decode("utf-8", errors="replace")) if surowe else None
        return stat["ppid"] if stat else None

    def konto(self, uid: int) -> tuple[str, bool]:
        if uid not in self._konta:
            try:
                wpis = pwd.getpwuid(uid)
                self._konta[uid] = (wpis.pw_name, not wpis.pw_shell.endswith(("nologin", "false")))
            except KeyError:
                self._konta[uid] = (str(uid), False)
        return self._konta[uid]

    def zmienne(self, pid: int) -> tuple[dict[str, str], str]:
        return zmienne_z_environ(_odczytaj(self.proc / str(pid) / "environ", MAKS_ZMIENNYCH_B) or b"")

    def managed_settings_digest(self, pid: int) -> str | None:
        """Skrót ustawień zarządzanych widzianych przez proces: plik wskazany zmienną DANACO_MANAGED_SOURCE jego środowiska
        (domyślnie etc/claude-code/managed-settings.json), w jego własnej przestrzeni montowań; `None`, gdy pliku nie ma."""
        source = self.zmienne(pid)[0].get("DANACO_MANAGED_SOURCE", MANAGED_SETTINGS_DEFAULT_PATH).lstrip("/")
        try:
            with open(self.proc / str(pid) / "root" / source, "rb") as plik:
                return hashlib.sha256(plik.read(1 << 20)).hexdigest()
        except OSError:
            return None


class Przechwytywanie:
    def __init__(
        self, ustawienia: Callable[[], Ustawienia], rejestr: RejestrUruchomien, proc: Path = Path("/proc"),
        fabryka_gniazda: Callable[[], socket.socket] = otworz_gniazdo, zegar: Callable[[], float] = time.time,
        co_ile_skanu_s: float = CO_ILE_SKANU_S,
    ) -> None:
        self._ustawienia = ustawienia
        self.rejestr = rejestr
        self._czytnik = CzytnikProc(proc)
        self._fabryka_gniazda = fabryka_gniazda
        self._zegar = zegar
        self._co_ile_skanu_s = co_ile_skanu_s
        self._zatrzymaj = threading.Event()
        self._watek: threading.Thread | None = None
        self._blokada = threading.Lock()
        self._sledzone: dict[int, str] = {}
        self._boot_id: str | None = None
        self._btime: float | None = None
        self.tryb = "wylaczone"
        self.powod_trybu: str | None = None
        self.zdarzenia_exec = 0
        self.rozpoznane = 0
        self.bez_odczytu = 0
        self.nieodczytane_zdarzenia = 0
        self.przepelnienia = 0
        self._zywe: set[str] = set()
        self._zywe_skanu: set[str] = set()
        self.od: float | None = None

    # --- statystyki ----------------------------------------------------------------------------

    def statystyki(self) -> dict[str, Any]:
        with self._blokada:
            return {
                "tryb": self.tryb, "powod": self.powod_trybu, "od": self.od, "zdarzenia_exec": self.zdarzenia_exec, "rozpoznane": self.rozpoznane,
                "bez_odczytu": self.bez_odczytu, "nieodczytane_zdarzenia": self.nieodczytane_zdarzenia, "przepelnienia_bufora": self.przepelnienia,
                "zywe": sorted(self._zywe)[:MAKS_ZYWYCH],
                "odrzucone_przez_limit": self.rejestr.odrzucone_przez_limit,
                "krotkie_procesy_pewne": self.tryb == "zdarzenia+skan" and self.nieodczytane_zdarzenia == 0 and self.przepelnienia == 0,
            }

    # --- odczyt procesu --------------------------------------------------------------------------

    def _boot(self) -> str:
        if self._boot_id is None:
            tekst = _odczytaj(self._czytnik.proc / "sys" / "kernel" / "random" / "boot_id", 64)
            self._boot_id = (tekst or b"nieznany").decode("utf-8", errors="replace").strip()
        return self._boot_id

    def _czas_rozruchu(self) -> float:
        if self._btime is None:
            for wiersz in (_odczytaj(self._czytnik.proc / "stat", 1 << 16) or b"").decode("utf-8", errors="replace").splitlines():
                if wiersz.startswith("btime "):
                    self._btime = float(wiersz.split()[1])
            if self._btime is None:
                self._btime = self._zegar()
        return self._btime

    def _przodek_claude(self, ppid: int) -> bool:
        ustawienia = self._ustawienia().danaco_config
        magazyn = str(ustawienia.magazyn)
        biezacy: int | None = ppid
        for _ in range(MAKS_PRZODKOW):
            if biezacy is None or biezacy <= 1:
                return False
            argv = self._czytnik.argv(biezacy) or []
            if rodzaj_binarki(self._czytnik.exe(biezacy), argv, magazyn) is not None:
                return True
            biezacy = self._czytnik.ppid(biezacy)
        return False

    def odczytaj(self, pid: int, ze_zdarzenia: bool = False) -> dict[str, Any] | None:
        """Rekord uruchomienia Claude dla procesu `pid` albo `None`, gdy to nie Claude albo proces zniknął (wtedy `None` bez wyjątku).
        Zdarzenie `exec`, po którym proces nie dał się już odczytać, jest liczone: mógł to być krótki proces Claude."""
        ustawienia = self._ustawienia()
        konfiguracja = ustawienia.danaco_config
        exe = self._czytnik.exe(pid)
        argv = self._czytnik.argv(pid)
        if argv is None and exe is None:
            if ze_zdarzenia:
                with self._blokada:
                    self.nieodczytane_zdarzenia += 1
            return None
        if rodzaj_binarki(exe, argv or [], str(konfiguracja.magazyn)) is None:
            return None
        surowy_stat = _odczytaj(self._czytnik.proc / str(pid) / "stat")
        stat = _rozbierz_stat(surowy_stat.decode("utf-8", errors="replace")) if surowy_stat else None
        surowy_status = _odczytaj(self._czytnik.proc / str(pid) / "status")
        if stat is None or surowy_status is None:
            with self._blokada:
                self.bez_odczytu += 1
            return None
        uid, _ = _rozbierz_status(surowy_status.decode("utf-8", errors="replace"))
        konto, z_logowaniem = self._czytnik.konto(uid)
        cgroup = (_odczytaj(self._czytnik.proc / str(pid) / "cgroup", 4096) or b"").decode("utf-8", errors="replace").strip().rpartition("::")[2].split("\n")[0]
        try:
            cwd: str | None = os.readlink(self._czytnik.proc / str(pid) / "cwd")
        except OSError:
            cwd = None
        zmienne, uwierzytelnienie = self._czytnik.zmienne(pid)
        dane = DaneProcesu(
            pid=pid, ppid=stat["ppid"], start=stat["start"], start_s=self._czas_rozruchu() + int(stat["start"]) / CLK_TCK,
            uid=uid, konto=konto, exe=exe, argv=argv or [], cwd=cwd, cgroup=cgroup, zmienne=zmienne, uwierzytelnienie=uwierzytelnienie,
            managed_settings_digest=self._czytnik.managed_settings_digest(pid), przodek_claude=self._przodek_claude(stat["ppid"]), konto_z_logowaniem=z_logowaniem,
        )
        return rozpoznaj(dane, ustawienia.serwer, str(konfiguracja.magazyn), konfiguracja.znaczniki_prob,
                         str(ustawienia.katalog_danych_asystenta / "konfiguracja"), self._boot())

    def zarejestruj(self, pid: int, zrodlo: str) -> bool:
        """Zapisuje uruchomienie, jeśli jest nowe; zwraca, czy zapisano. Proces rozpoznany jako Claude trafia też do listy działających."""
        rekord = self.odczytaj(pid, ze_zdarzenia=zrodlo == "zdarzenie")
        if rekord is None:
            return False
        with self._blokada:
            self._zywe_skanu.add(rekord["klucz"])
        nowe = self.rejestr.dodaj(rekord, zrodlo)
        with self._blokada:
            if nowe:
                self.rozpoznane += 1
            # Także proces znany z dziennika sprzed restartu usługi: bez tego jego koniec nigdy by nie został zapisany.
            if (nowe or pid not in self._sledzone) and len(self._sledzone) < MAKS_SLEDZONYCH:
                self._sledzone[pid] = rekord["klucz"]
        return nowe

    def skanuj(self) -> int:
        """Przegląd całego `/proc`: rejestruje uruchomienia Claude, których nie widziano w zdarzeniach; zwraca liczbę nowych."""
        nowe = 0
        try:
            nazwy = os.listdir(self._czytnik.proc)
        except OSError:
            return 0
        with self._blokada:
            self._zywe_skanu = set()
        for nazwa in nazwy:
            if nazwa.isdigit() and self.zarejestruj(int(nazwa), "skan"):
                nowe += 1
        with self._blokada:
            zyje = {int(n) for n in nazwy if n.isdigit()}
            self._sledzone = {p: k for p, k in self._sledzone.items() if p in zyje}
            self._zywe = self._zywe_skanu
        return nowe

    def _zapisz_statystyki(self) -> None:
        try:
            zapisz_statystyki(self._ustawienia(), self.statystyki(), self._zegar())
        except OSError as blad:
            dziennik.blad_zrodla("config-przechwytywanie-statystyki", blad)

    # --- pętla ---------------------------------------------------------------------------------

    def _obsluz_datagram(self, dane: bytes) -> None:
        for rodzaj, pid, kod, sygnal in rozbierz_datagram(dane):
            if rodzaj == "exec":
                with self._blokada:
                    self.zdarzenia_exec += 1
                self.zarejestruj(pid, "zdarzenie")
            else:
                with self._blokada:
                    klucz = self._sledzone.pop(pid, None)
                if klucz is not None:
                    self.rejestr.zakoncz(klucz, kod, sygnal)

    def _petla(self) -> None:
        gniazdo: socket.socket | None = None
        try:
            gniazdo = self._fabryka_gniazda()
            gniazdo.settimeout(CZAS_OCZEKIWANIA_NA_ZDARZENIE_S)
            with self._blokada:
                self.tryb, self.powod_trybu = "zdarzenia+skan", None
        except OSError as blad:
            with self._blokada:
                self.tryb, self.powod_trybu = "skan", f"gniazdo zdarzeń procesów niedostępne ({blad.strerror or blad}); krótkie procesy mogą umknąć"
            dziennik.ostrzezenie(f"config: przechwytywanie bez zdarzeń jądra: {self.powod_trybu}")
        ostatni_skan = ostatnie_statystyki = ostatnie_sprzatanie = 0.0
        try:
            while not self._zatrzymaj.is_set():
                if gniazdo is not None:
                    try:
                        self._obsluz_datagram(gniazdo.recv(65536))
                    except TimeoutError:
                        pass
                    except OSError as blad:
                        if blad.errno == errno.ENOBUFS:
                            with self._blokada:
                                self.przepelnienia += 1
                            ostatni_skan = 0.0
                        else:
                            # Utrata gniazda nie kończy wychwytywania: zostaje przegląd /proc, a statystyki mówią, że zdarzeń już nie ma.
                            gniazdo.close()
                            gniazdo = None
                            with self._blokada:
                                self.tryb, self.powod_trybu = "skan", f"gniazdo zdarzeń procesów zamknięte ({blad.strerror or blad}); krótkie procesy mogą umknąć"
                            dziennik.ostrzezenie(f"config: {self.powod_trybu}")
                    except Exception as blad:  # noqa: BLE001 — jedno niepoprawne zdarzenie nie może zatrzymać wychwytywania
                        dziennik.blad_zrodla("config-przechwytywanie-zdarzenie", blad)
                else:
                    self._zatrzymaj.wait(self._co_ile_skanu_s)
                teraz = time.monotonic()
                if teraz - ostatni_skan >= self._co_ile_skanu_s:
                    ostatni_skan = teraz
                    self._wykonaj_okresowo("skan", self.skanuj)
                if teraz - ostatnie_statystyki >= CO_ILE_STATYSTYK_S:
                    ostatnie_statystyki = teraz
                    self._zapisz_statystyki()
                if teraz - ostatnie_sprzatanie >= CO_ILE_SPRZATANIA_S:
                    ostatnie_sprzatanie = teraz
                    self._wykonaj_okresowo("sprzatanie", self.rejestr.sprzatnij)
        finally:
            if gniazdo is not None:
                gniazdo.close()

    @staticmethod
    def _wykonaj_okresowo(nazwa: str, praca: Callable[[], object]) -> None:
        """Praca okresowa (skan, sprzątanie): błąd trafia do dziennika usługi, a wychwytywanie działa dalej."""
        try:
            praca()
        except Exception as blad:  # noqa: BLE001 — jeden nieudany przebieg nie może zatrzymać wychwytywania
            dziennik.blad_zrodla(f"config-przechwytywanie-{nazwa}", blad)

    def uruchom(self) -> None:
        if not self._ustawienia().danaco_config.przechwytywanie or self._watek is not None:
            return
        self.od = self._zegar()
        self._watek = threading.Thread(target=self._petla, name="config-przechwytywanie", daemon=True)
        self._watek.start()

    def zatrzymaj(self) -> None:
        self._zatrzymaj.set()
        if self._watek is not None:
            self._watek.join(CZAS_OCZEKIWANIA_NA_ZDARZENIE_S + 3)

