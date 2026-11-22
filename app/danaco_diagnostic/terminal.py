# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Terminal w przeglądarce: konsola (bash, PowerShell, node i inne z modelu dostępów) na tym serwerze albo na drugim, na pseudoterminalu (PTY) usługi.

Konto, konsole i to, czy terminal działa lokalnie i zdalnie, pochodzą z modelu dostępów (`accesses.py`, ekran Dostępy); w kodzie nie ma nazwy konta.
Ten serwer: `systemd-run --pty` uruchamia polecenie konsoli jako konto terminala z modelu (Danaco Official) w osobnej jednostce przejściowej,
poza sandboxem usługi (ProtectSystem=full, brak NoNewPrivileges). Nie ma sesji PAM ani logind, więc procesy konsoli zostają w cgroupie jednostki
(`runuser -l` przenosi je do session-N.scope, poza jednostkę): zamknięcie zatrzymuje całą jednostkę, także procesy, które konsola zostawiła w tle.
Drugi serwer: w jednostce konta terminala z modelu startuje `ssh -tt` z plikiem ssh_config panelu (to samo konto na celu, klucz
`<konto>@<źródło>-<cel>` czytelny tylko dla tego konta, adres vRack), a konsola jest poleceniem zdalnym; po zamknięciu zdalny sshd wysyła SIGHUP.

Katalog startowy (opcjonalny, z odnośnika „Otwórz w terminalu”) sprawdza przed startem operacja eksploratora `katalog-terminala` na
serwerze terminala: istnieje, jest katalogiem, nie leży w koszu (także po obiekcie) i konto terminala może do niego wejść. Na tym serwerze
trafia do `WorkingDirectory` jednostki, na drugim do polecenia `cd` przed konsolą.

Transport do strony: wyjście jako strumień zdarzeń (`text/event-stream`, bajty w base64, z numerem bajtu), wejście i zmiana rozmiaru
osobnymi żądaniami POST. Ostatnie bajty wyjścia zostają w buforze, więc strumień po zerwaniu wznawia się od bajtu, który strona
ma, a powtórzone żądanie wejścia jest rozpoznawane po numerze bajtu i nie wpisuje się dwa razy. Treści sesji nie zapisuje nic:
dziennik akcji dostaje tylko otwarcie i zamknięcie (serwer, urządzenie sesji, czas, powód).
"""

import base64
import contextlib
import errno
import fcntl
import os
import re
import select
import shlex
import signal
import struct
import subprocess
import termios
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from . import accesses as dostepy
from .log import dziennik
from .explorer import MAKS_DLUGOSC_SCIEZKI
from .context import SRODOWISKO_POLECEN
from .settings import Ustawienia
from .authentication import BladAkcji, Uwierzytelnianie

PROGRAM_SSH = "/usr/bin/ssh"
JEZYK_TERMINALA = "pl_PL.UTF-8"
TYP_TERMINALA = "xterm-256color"
PREFIKS_JEDNOSTKI = "danaco-diagnostic-terminal-"
# Jeden właściciel pracuje na kilku serwerach naraz, ale nie na dziesięciu: trzy terminale na sesję i sześć ogółem (dwa urządzenia)
# trzymają liczbę procesów, wątków i otwartych połączeń strony w ryzach.
MAKS_NA_SESJE = 3
MAKS_OGOLEM = 6
# Zamknięcie po godzinie bez wpisywania i bez wyjścia programu (długie zadania, np. aktualizacja systemu, nie są zabijane tylko dlatego, że nikt nie pisze); ponowne połączenie strony ma dwie minuty
# (uśpiony komputer, restart Caddy), potem proces jest kończony; dobowy limit nie pozwala zostawić powłoki roota na wiele dni.
BEZCZYNNOSC_S = 3600
PONOWNE_POLACZENIE_S = 120
MAKS_CZAS_S = 12 * 3600
ZAKONCZONY_ZACHOWANY_S = 30
OKRES_NADZORU_S = 2.0
PING_STRUMIENIA_S = 15.0
BUFOR_WYJSCIA_B = 256 * 1024
KAWALEK_WYJSCIA_B = 16 * 1024
MAKS_WEJSCIE_B = 32 * 1024
LIMIT_ZAPISU_S = 3.0
LIMIT_OCZEKIWANIA_NA_ZAPIS_S = 1.0
KROK_ZAPISU_S = 0.02
KORZEN_CGROUP = "/sys/fs/cgroup/system.slice"
BAJT_PRZERWANIA = b"\x03"
CZAS_SIGHUP_S = 2.0
CZAS_KONCA_PROCESU_S = 5.0
LIMIT_ZATRZYMANIA_JEDNOSTKI_S = 15.0
PAMIEC_JEDNOSTKI = "4G"
ZADANIA_JEDNOSTKI = 1024
MIN_KOLUMN, MAKS_KOLUMN = 20, 500
MIN_WIERSZY, MAKS_WIERSZY = 5, 200
MAKS_OPIS_URZADZENIA = 120
# Katalog startowy po sprawdzeniu w eksploratorze: ścieżka bezwzględna bez znaków sterujących (trafia do ustawień jednostki i do `cd`).
WZOR_KATALOGU_STARTOWEGO = re.compile(r"^/[^\x00-\x1f\x7f]*$")

KOMUNIKATY_ZAMKNIECIA = {
    "zakonczony": "Powłoka zakończyła pracę.",
    "uzytkownik": "Terminal został zamknięty.",
    "bezczynnosc": f"Terminal zamknięty po {BEZCZYNNOSC_S // 60} minutach bez wpisywania i bez wyjścia programu.",
    "wylogowanie": "Terminal zamknięty, bo sesja logowania się skończyła.",
    "limit-czasu": f"Terminal zamknięty po {MAKS_CZAS_S // 3600} godzinach pracy.",
    "rozlaczenie": "Terminal zamknięty po utracie połączenia ze stroną.",
    "zatrzymanie-uslugi": "Terminal zamknięty, bo usługa diagnostyki jest zatrzymywana.",
    "blad": "Terminal przestał działać z powodu błędu.",
}


@dataclass
class Przebieg:
    """Jeden działający terminal: proces na PTY, bufor wyjścia i liczniki wejścia."""

    identyfikator: str
    serwer: str
    klucz_sesji: str
    zrodlo: str
    urzadzenie: str
    proces: subprocess.Popen[bytes]
    master: int
    jednostka: str | None
    utworzono: float
    ostatnia_aktywnosc: float
    odlaczono: float | None
    warunek: threading.Condition = field(default_factory=threading.Condition)
    zapis: threading.Lock = field(default_factory=threading.Lock)
    deskryptor: threading.Lock = field(default_factory=threading.Lock)
    bufor: bytearray = field(default_factory=bytearray)
    poczatek_bufora: int = 0
    przyjete_wejscie: int = 0
    numer_strumienia: int = 0
    zamykanie: str | None = None
    koniec: dict[str, Any] | None = None
    zakonczono: float | None = None
    zapisano_zamkniecie: bool = False
    zabity: bool = False
    zabijanie: threading.Lock = field(default_factory=threading.Lock)
    # Terminal drugiego serwera (ssh w jednostce tego serwera): grupa pierwszoplanowa jednostki to klient ssh, nie program po drugiej stronie.
    zdalny: bool = False

    @property
    def razem(self) -> int:
        return self.poczatek_bufora + len(self.bufor)


def _rozmiar(kolumny: Any, wiersze: Any) -> tuple[int, int]:
    if not (isinstance(kolumny, int) and isinstance(wiersze, int) and not isinstance(kolumny, bool) and not isinstance(wiersze, bool)):
        raise BladAkcji("zle-zadanie", "Rozmiar terminala musi składać się z dwóch liczb całkowitych.")
    if not (MIN_KOLUMN <= kolumny <= MAKS_KOLUMN and MIN_WIERSZY <= wiersze <= MAKS_WIERSZY):
        raise BladAkcji("zle-zadanie", f"Rozmiar terminala musi mieścić się w {MIN_KOLUMN}–{MAKS_KOLUMN} kolumnach i {MIN_WIERSZY}–{MAKS_WIERSZY} wierszach.")
    return kolumny, wiersze


def _ustaw_rozmiar(deskryptor: int, kolumny: int, wiersze: int) -> None:
    fcntl.ioctl(deskryptor, termios.TIOCSWINSZ, struct.pack("HHHH", wiersze, kolumny, 0, 0))


def _procesy_sesji(identyfikator_sesji: int) -> list[int]:
    """Procesy, które zostały w sesji lidera terminala (zadania w tle powłoki bez kontroli zadań); pid sesji nie wraca do użycia, dopóki któryś żyje."""
    wynik = []
    for wpis in os.listdir("/proc"):
        if not wpis.isdigit():
            continue
        try:
            with open(f"/proc/{wpis}/stat", "rb") as plik:
                reszta = plik.read().rsplit(b")", 1)[1].split()
        except (OSError, IndexError):
            continue
        if int(reszta[3]) == identyfikator_sesji:
            wynik.append(int(wpis))
    return wynik


def _grupy_pierwszoplanowe(pidy: list[int]) -> set[int]:
    """Grupy procesów, które są pierwszoplanowe na swoim terminalu (grupa równa grupie pierwszoplanowej terminala, który mają)."""
    grupy = set()
    for pid in pidy:
        try:
            with open(f"/proc/{pid}/stat", "rb") as plik:
                reszta = plik.read().rsplit(b")", 1)[1].split()
            grupa, terminal, pierwszoplanowa = int(reszta[2]), int(reszta[4]), int(reszta[5])
        except (OSError, IndexError, ValueError):
            continue
        if terminal != 0 and pierwszoplanowa > 0 and grupa == pierwszoplanowa:
            grupy.add(grupa)
    return grupy


def _uruchom_polecenie(argv: list[str], limit_s: float) -> tuple[int, str]:
    try:
        wynik = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, timeout=limit_s, env=SRODOWISKO_POLECEN, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return 1, ""
    return wynik.returncode, wynik.stdout.decode("utf-8", errors="replace")


class StrumienWyjscia:
    """Wyjście jednego terminala dla jednej strony: iterator zdarzeń, który można zamknąć z dowolnego wątku.

    Rejestruje się w przebiegu przy pierwszym odczycie. Zdarzenia: `start`, `dane` (z numerem pierwszego bajtu i flagą `luka`, gdy strona
    za długo nie czytała i bufor nadpisał jej bajty), `koniec` i `zastapiony` (otworzono nowy strumień); `None` to znak życia."""

    def __init__(self, przebieg: Przebieg, od: int, zegar: Callable[[], float]) -> None:
        self._p = przebieg
        self._od = od
        self._zegar = zegar
        self._moj = 0
        self._pozycja = 0
        self._zaczety = False
        self._zakonczony = False
        self._zamkniety = False

    def __iter__(self) -> "StrumienWyjscia":
        return self

    def __next__(self) -> dict[str, Any] | None:
        p = self._p
        with p.warunek:
            if self._zakonczony or self._zamkniety:
                raise StopIteration
            if not self._zaczety:
                self._zaczety = True
                p.numer_strumienia += 1
                self._moj = p.numer_strumienia
                p.odlaczono = None
                self._pozycja = max(self._od, p.poczatek_bufora)
                p.warunek.notify_all()
                return {"typ": "start", "id": p.identyfikator, "od": self._pozycja, "luka": self._od < p.poczatek_bufora, "wejscie": p.przyjete_wejscie, "do": p.razem}
            while True:
                if self._zamkniety:
                    raise StopIteration
                if p.numer_strumienia != self._moj:
                    self._zakonczony = True
                    return {"typ": "zastapiony"}
                if self._pozycja < p.poczatek_bufora:
                    return self._dane(True)
                if self._pozycja < p.razem:
                    return self._dane(False)
                if p.koniec is not None:
                    self._zakonczony = True
                    return p.koniec
                p.warunek.wait(PING_STRUMIENIA_S)
                if self._pozycja >= p.razem and p.koniec is None and p.numer_strumienia == self._moj and not self._zamkniety:
                    return None

    def _dane(self, luka: bool) -> dict[str, Any]:
        p = self._p
        if luka:
            self._pozycja = p.poczatek_bufora
        poczatek = self._pozycja - p.poczatek_bufora
        kawalek = bytes(p.bufor[poczatek:poczatek + KAWALEK_WYJSCIA_B])
        zdarzenie: dict[str, Any] = {"typ": "dane", "o": self._pozycja, "b": base64.b64encode(kawalek).decode("ascii")}
        if luka:
            zdarzenie["luka"] = True
        self._pozycja += len(kawalek)
        return zdarzenie

    def close(self) -> None:
        p = self._p
        with p.warunek:
            if self._zamkniety:
                return
            self._zamkniety = True
            if self._zaczety and p.numer_strumienia == self._moj:
                p.odlaczono = self._zegar()
            p.warunek.notify_all()


def _model_terminala(u: Ustawienia) -> dostepy.Model:
    from . import accesses_actions as dostepy_akcje

    return dostepy_akcje.model_biezacy(u)[1]


class Terminale:
    def __init__(self, ustawienia: Callable[[], Ustawienia], uwierzytelnianie: Uwierzytelnianie, zegar: Callable[[], float] = time.monotonic,
                 polecenie: Callable[[str, str, str | None, str | None], tuple[list[str], str | None]] | None = None,
                 uruchom_polecenie: Callable[[list[str], float], tuple[int, str]] = _uruchom_polecenie,
                 sprawdz_katalog: Callable[[str, str, str], str] | None = None, model_dostepow: Callable[[], dostepy.Model] | None = None) -> None:
        """`sprawdz_katalog(serwer, ścieżka, konto)` zwraca ścieżkę rzeczywistą katalogu startowego albo zgłasza `BladAkcji` (operacja
        eksploratora `katalog-terminala` na serwerze terminala); bez niej terminal nie przyjmuje katalogu startowego. `model_dostepow` podaje
        model dostępów (domyślnie z repozytorium konfiguracji tego serwera, a przed pierwszym zapisem ekranu Dostępy — wartości startowe programu)."""
        self._model = model_dostepow or (lambda: _model_terminala(self._ustawienia()))
        self._ustawienia = ustawienia
        self._sprawdz_katalog = sprawdz_katalog
        self._uwierzytelnianie = uwierzytelnianie
        self._zegar = zegar
        self._polecenie = polecenie or self.polecenie_terminala
        self._uruchom_polecenie = uruchom_polecenie
        self._blokada = threading.Lock()
        self._przebiegi: dict[str, Przebieg] = {}
        self._zatrzymane = threading.Event()
        self._nadzor: threading.Thread | None = None
        self.okres_nadzoru_s = OKRES_NADZORU_S
        self.korzen_cgroup = KORZEN_CGROUP

    # --- polecenia ---------------------------------------------------------------------------------

    def _jednostka(self, jednostka: str, konto: str, katalog_roboczy: str, polecenie: list[str]) -> list[str]:
        # Właściwość z `systemd-run -p` trafia do jednostki dosłownie (bez specyfikatorów %), także ze spacją; ścieżka zaczyna się od „/”,
        # więc nie ma przedrostków „-” ani „!”. Sprawdzone na danaco-nexus 10.10.2026 (katalogi z „%”, spacją, cudzysłowem i „$(...)”).
        return ["systemd-run", "--pty", "--quiet", "--collect", "--service-type=exec", f"--unit={jednostka}",
                "--description=danaco-diagnostic: terminal w przegladarce", f"--setenv=LANG={JEZYK_TERMINALA}", f"--setenv=TERM={TYP_TERMINALA}",
                "--setenv=COLORTERM=truecolor", "-p", f"User={konto}", "-p", f"WorkingDirectory={katalog_roboczy}", "-p", "TimeoutStopSec=5", "-p", "SendSIGHUP=yes",
                "-p", f"RuntimeMaxSec={MAKS_CZAS_S + 600}", "-p", f"MemoryMax={PAMIEC_JEDNOSTKI}", "-p", f"TasksMax={ZADANIA_JEDNOSTKI}", *polecenie]

    def polecenie_terminala(self, serwer: str, identyfikator: str, katalog: str | None = None, konsola: str | None = None) -> tuple[list[str], str | None]:
        """Wiersz polecenia terminala i nazwa jednostki systemd; nieznany albo wyłączony serwer, wyłączony terminal albo konsola to odmowa.
        `katalog` to sprawdzona ścieżka rzeczywista katalogu startowego (None: katalog domowy konta), `konsola` — id konsoli z modelu (None: domyślna)."""
        ustawienia = self._ustawienia()
        if katalog is not None and not WZOR_KATALOGU_STARTOWEGO.match(katalog):
            raise BladAkcji("sciezka-niepoprawna", "Niepoprawna ścieżka katalogu startowego.")
        model = self._model()
        program = list(model.terminal.konsola(konsola).polecenie)
        jednostka = self._prefiks() + identyfikator
        if serwer == ustawienia.serwer:
            if not model.terminal.lokalny:
                raise BladAkcji("terminal-niedostepny", "Terminal tego serwera jest wyłączony w konfiguracji dostępów.")
            return self._jednostka(jednostka, model.terminal.konto, "~" if katalog is None else katalog, program), jednostka
        sasiad = self._sasiad(serwer)
        if not model.terminal.zdalny:
            raise BladAkcji("terminal-niedostepny", "Terminal drugiego serwera jest wyłączony w konfiguracji dostępów.")
        if ustawienia.serwer not in model.serwery or sasiad.serwer not in model.serwery:
            raise BladAkcji("terminal-niedostepny", f"Serwera {serwer} nie ma w modelu dostępów, więc nie ma do niego klucza Danaco Official.")
        # Zdalny sshd przekazuje polecenie powłoce konta, więc ścieżka i argumenty konsoli są cytowane dla powłoki.
        zdalne = shlex.join(program) if katalog is None else f"cd -- {shlex.quote(katalog)} && exec {shlex.join(program)}"
        ssh = [PROGRAM_SSH, "-F", model.pliki.ssh_config_wlasciciela_wdrozony, "-tt", "-o", "ControlPath=none", "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=3",
               model.serwery[sasiad.serwer].alias_ssh, zdalne]
        # Klucz na drugi serwer należy do konta terminala z modelu (0600), więc ssh startuje w jednostce tego konta (konto usługi go nie odczyta);
        # plik ssh_config wybiera klucz blokiem `Match localuser`.
        return self._jednostka(jednostka, model.terminal.konto, "~", ssh), jednostka

    def _sasiad(self, serwer: str) -> Any:
        sasiad = self._ustawienia().sasiad(serwer)
        if sasiad is None or not sasiad.ssh:
            raise BladAkcji("serwer-nieznany", f"Serwera {serwer} nie ma na liście.")
        if sasiad.wylaczony:
            raise BladAkcji("serwer-wylaczony", f"Serwer {serwer} jest oznaczony jako wyłączony, więc terminal jest niedostępny.")
        return sasiad

    def konto_terminala(self, serwer: str) -> str:
        """Konto, na którym działa konsola: konto terminala z modelu, na tym serwerze i na drugim (ten sam login z kluczem konta)."""
        model = self._model()
        if serwer != self._ustawienia().serwer:
            self._sasiad(serwer)
        return model.terminal.konto

    def katalog_startowy(self, serwer: str, katalog: Any) -> str | None:
        """Sprawdzona ścieżka rzeczywista katalogu startowego albo None (katalog domowy); odmowa to `BladAkcji`."""
        if katalog is None:
            return None
        if not isinstance(katalog, str) or not katalog.startswith("/") or len(katalog) > MAKS_DLUGOSC_SCIEZKI or not WZOR_KATALOGU_STARTOWEGO.match(katalog):
            raise BladAkcji("sciezka-niepoprawna", "Niepoprawna ścieżka katalogu startowego.")
        if self._sprawdz_katalog is None:
            raise BladAkcji("terminal-niedostepny", "Ten terminal nie otwiera się w wybranym katalogu.")
        rzeczywisty = self._sprawdz_katalog(serwer, katalog, self.konto_terminala(serwer))
        if not isinstance(rzeczywisty, str) or not WZOR_KATALOGU_STARTOWEGO.match(rzeczywisty):
            raise BladAkcji("blad-wykonania", f"Serwer {serwer} zwrócił niepoprawną ścieżkę katalogu.")
        return rzeczywisty

    def _prefiks(self) -> str:
        """Nazwy jednostek niosą port usługi, żeby usługa próbna (inny port) nie zatrzymała terminali usługi produkcyjnej przy starcie."""
        return f"{PREFIKS_JEDNOSTKI}{self._ustawienia().port}-"

    def _srodowisko(self, lokalnie: bool) -> dict[str, str]:
        srodowisko = {"PATH": SRODOWISKO_POLECEN["PATH"], "TERM": TYP_TERMINALA}
        if lokalnie:
            srodowisko["LANG"] = JEZYK_TERMINALA
        return srodowisko

    # --- otwieranie --------------------------------------------------------------------------------

    def otworz(self, serwer: Any, kolumny: Any, wiersze: Any, klucz_sesji: str | None, zrodlo: str, katalog: Any = None, konsola: Any = None) -> dict[str, Any]:
        if not isinstance(serwer, str) or not serwer:
            raise BladAkcji("serwer-nieznany", "Nie wskazano serwera.")
        if konsola is not None and (not isinstance(konsola, str) or not dostepy.WZOR_ID.match(konsola)):
            raise BladAkcji("zle-zadanie", "Niepoprawny identyfikator konsoli.")
        kolumny, wiersze = _rozmiar(kolumny, wiersze)
        if not isinstance(klucz_sesji, str):
            raise BladAkcji("sesja-wygasla", "Zaloguj się na stronie diagnostyki.")
        katalog_startowy = self.katalog_startowy(serwer, katalog)
        identyfikator = os.urandom(16).hex()
        argv, jednostka = self._polecenie(serwer, identyfikator, katalog_startowy, konsola)
        urzadzenie = self._uwierzytelnianie.opis_sesji(klucz_sesji)
        with self._blokada:
            zywe = [p for p in self._przebiegi.values() if p.koniec is None and p.zamykanie is None]
            if len(zywe) >= MAKS_OGOLEM:
                raise BladAkcji("terminal-limit", f"Działa już najwyższa liczba terminali ({MAKS_OGOLEM}). Zamknij któryś i spróbuj jeszcze raz.")
            if sum(1 for p in zywe if p.klucz_sesji == klucz_sesji) >= MAKS_NA_SESJE:
                raise BladAkcji("terminal-limit", f"W tej sesji działają już {MAKS_NA_SESJE} terminale. Zamknij któryś i spróbuj jeszcze raz.")
            przebieg = self._uruchom(argv, jednostka, identyfikator, serwer, klucz_sesji, zrodlo, urzadzenie, kolumny, wiersze)
            przebieg.zdalny = serwer != self._ustawienia().serwer
            self._przebiegi[identyfikator] = przebieg
        threading.Thread(target=self._czytaj, args=(przebieg,), name=f"terminal-{identyfikator[:8]}", daemon=True).start()
        self._uruchom_nadzor()
        dziennik.akcja("info", akcja="terminal-otwarcie", serwer=serwer,
                       cel={"terminal": identyfikator[:8], "urzadzenie": urzadzenie or None, **({"katalog": katalog_startowy} if katalog_startowy else {}),
                            **({"konsola": konsola} if konsola else {})},
                       zrodlo=zrodlo, wynik="ok", zdarzenie="wykonanie")
        return {"id": identyfikator, "serwer": serwer, "katalog": katalog_startowy, "konsola": konsola, "bezczynnosc_s": BEZCZYNNOSC_S, "ponowne_polaczenie_s": PONOWNE_POLACZENIE_S, "maks_czas_s": MAKS_CZAS_S}

    def _uruchom(self, argv: list[str], jednostka: str | None, identyfikator: str, serwer: str, klucz_sesji: str, zrodlo: str,
                 urzadzenie: str, kolumny: int, wiersze: int) -> Przebieg:
        master, podrzedny = os.openpty()
        os.set_blocking(master, False)
        try:
            _ustaw_rozmiar(master, kolumny, wiersze)
            proces = subprocess.Popen(["setsid", "--ctty", *argv], stdin=podrzedny, stdout=podrzedny, stderr=podrzedny,
                                      env=self._srodowisko(jednostka is not None), close_fds=True)
        except OSError as blad:
            os.close(master)
            dziennik.blad_zrodla("terminal", blad)
            raise BladAkcji("terminal-niedostepny", f"Nie udało się uruchomić terminala na serwerze {serwer}.") from blad
        finally:
            os.close(podrzedny)
        teraz = self._zegar()
        return Przebieg(identyfikator, serwer, klucz_sesji, zrodlo, urzadzenie, proces, master, jednostka, teraz, teraz, teraz)

    # --- czytanie wyjścia procesu --------------------------------------------------------------------

    def _czytaj(self, p: Przebieg) -> None:
        """Wątek przebiegu: dopisuje wyjście do bufora, a po końcu procesu ustala powód i kod zakończenia. Tylko on zamyka PTY."""
        try:
            while True:
                gotowe, _, _ = select.select([p.master], [], [], 1.0)
                if gotowe:
                    try:
                        dane = os.read(p.master, KAWALEK_WYJSCIA_B)
                    except BlockingIOError:
                        continue
                    except OSError as blad:
                        if blad.errno == errno.EIO:
                            break
                        raise
                    if not dane:
                        break
                    self._dopisz(p, dane)
                elif p.proces.poll() is not None:
                    break
        except (OSError, ValueError) as blad:
            dziennik.blad_zrodla("terminal-czytanie", blad)
            with p.warunek:
                if p.zamykanie is None:
                    p.zamykanie = "blad"
        finally:
            self._zakoncz(p)

    def _dopisz(self, p: Przebieg, dane: bytes) -> None:
        with p.warunek:
            p.bufor += dane
            p.ostatnia_aktywnosc = self._zegar()
            nadmiar = len(p.bufor) - BUFOR_WYJSCIA_B
            if nadmiar > 0:
                del p.bufor[:nadmiar]
                p.poczatek_bufora += nadmiar
            p.warunek.notify_all()

    def _zakoncz(self, p: Przebieg) -> None:
        """Koniec przebiegu: kończy proces, zbiera kod wyjścia, ogłasza koniec odbiorcom wyjścia i zamyka PTY."""
        self._zabij_proces(p)
        kod = p.proces.returncode
        with p.warunek:
            if p.koniec is None:
                powod = p.zamykanie or "zakonczony"
                komunikat = KOMUNIKATY_ZAMKNIECIA[powod]
                if powod == "zakonczony" and kod not in (None, 0):
                    komunikat = f"Powłoka zakończyła pracę (kod {kod})."
                p.koniec = {"typ": "koniec", "powod": powod, "kod": kod if powod == "zakonczony" else None, "komunikat": komunikat}
                p.zakonczono = self._zegar()
            p.warunek.notify_all()
        with p.deskryptor:
            if p.master >= 0:
                with contextlib.suppress(OSError):
                    os.close(p.master)
                p.master = -1
        self._zapisz_zamkniecie(p)

    def _zabij_proces(self, p: Przebieg) -> None:
        """Kończy cały proces przebiegu: SIGHUP, potem SIGKILL grupie; na tym serwerze dodatkowo zatrzymuje jednostkę systemd."""
        with p.zabijanie:
            if p.zabity:
                return
            if p.proces.poll() is None:
                with contextlib.suppress(ProcessLookupError, PermissionError):
                    os.killpg(p.proces.pid, signal.SIGHUP)
                try:
                    p.proces.wait(CZAS_SIGHUP_S)
                except subprocess.TimeoutExpired:
                    with contextlib.suppress(ProcessLookupError, PermissionError):
                        os.killpg(p.proces.pid, signal.SIGKILL)
                    with contextlib.suppress(subprocess.TimeoutExpired):
                        p.proces.wait(CZAS_KONCA_PROCESU_S)
            for pid in _procesy_sesji(p.proces.pid):
                with contextlib.suppress(ProcessLookupError, PermissionError):
                    os.kill(pid, signal.SIGKILL)
            if p.jednostka is not None:
                self._uruchom_polecenie(["systemctl", "stop", p.jednostka + ".service"], LIMIT_ZATRZYMANIA_JEDNOSTKI_S)
            p.zabity = True

    def _zapisz_zamkniecie(self, p: Przebieg) -> None:
        with p.warunek:
            if p.zapisano_zamkniecie or p.koniec is None:
                return
            p.zapisano_zamkniecie = True
            koniec = dict(p.koniec)
        trwal = int(max(0.0, (p.zakonczono or self._zegar()) - p.utworzono))
        dziennik.akcja("info", akcja="terminal-zamkniecie", serwer=p.serwer,
                       cel={"terminal": p.identyfikator[:8], "czas_s": trwal, "powod": koniec["powod"], "kod_wyjscia": koniec["kod"], "urzadzenie": p.urzadzenie or None},
                       zrodlo=p.zrodlo, wynik="ok", zdarzenie="wykonanie")

    # --- dostęp do przebiegu -------------------------------------------------------------------------

    def _pobierz(self, identyfikator: Any, klucz_sesji: str | None) -> Przebieg:
        with self._blokada:
            p = self._przebiegi.get(identyfikator) if isinstance(identyfikator, str) else None
        if p is None or p.klucz_sesji != klucz_sesji:
            raise BladAkcji("terminal-nieznany", "Tego terminala już nie ma. Otwórz nowy.")
        return p

    def zamknij(self, identyfikator: Any, klucz_sesji: str | None, powod: str = "uzytkownik") -> None:
        p = self._pobierz(identyfikator, klucz_sesji)
        self._zamknij_przebieg(p, powod)

    def _zamknij_przebieg(self, p: Przebieg, powod: str) -> None:
        """Zleca zakończenie; koniec ogłasza wątek przebiegu, gdy PTY się zamknie."""
        with p.warunek:
            if p.zamykanie is None and p.koniec is None:
                p.zamykanie = powod
        self._zabij_proces(p)

    def wejscie(self, identyfikator: Any, klucz_sesji: str | None, polozenie: Any, dane: bytes) -> int:
        """Wpisuje bajty do terminala. `polozenie` to liczba bajtów wejścia wysłanych wcześniej: powtórzone żądanie nie wpisuje nic drugi raz."""
        p = self._pobierz(identyfikator, klucz_sesji)
        if not isinstance(polozenie, int) or isinstance(polozenie, bool) or polozenie < 0:
            raise BladAkcji("zle-zadanie", "Brakuje położenia wejścia.")
        if len(dane) > MAKS_WEJSCIE_B:
            raise BladAkcji("zle-zadanie", f"Jednorazowo można wpisać najwyżej {MAKS_WEJSCIE_B // 1024} KiB.")
        if not p.zapis.acquire(timeout=LIMIT_OCZEKIWANIA_NA_ZAPIS_S):
            if BAJT_PRZERWANIA in dane:
                self._przerwij_pierwszoplanowe(p)
            raise BladAkcji("terminal-zajety", "Terminal nie nadąża z przyjmowaniem znaków. Poczekaj chwilę.", przyjete=p.przyjete_wejscie)
        try:
            if p.koniec is not None or p.zamykanie is not None or p.master < 0:
                raise BladAkcji("terminal-zamkniety", "Terminal jest już zamknięty.")
            if polozenie > p.przyjete_wejscie:
                raise BladAkcji("zle-zadanie", "Brakuje wcześniejszych znaków wejścia.")
            nowe = dane[p.przyjete_wejscie - polozenie:]
            if nowe:
                self._zapisz_do_pty(p, nowe)
            return p.przyjete_wejscie
        finally:
            p.zapis.release()

    def _zapisz_do_pty(self, p: Przebieg, dane: bytes) -> None:
        """Wpisuje, ile PTY przyjmie w `LIMIT_ZAPISU_S`; przyjęte bajty od razu liczą się do `przyjete_wejscie`, więc ponowienie żądania
        wpisuje tylko resztę. Brak postępu w całym limicie to odmowa `terminal-zajety` (powłoka nie czyta wejścia)."""
        koniec = time.monotonic() + LIMIT_ZAPISU_S
        widok = memoryview(dane)
        poczatkowe = p.przyjete_wejscie
        while widok:
            with p.deskryptor:
                if p.master < 0:
                    raise BladAkcji("terminal-zamkniety", "Terminal jest już zamknięty.")
                try:
                    napisano = os.write(p.master, widok[:4096])
                except BlockingIOError:
                    napisano = 0
                except OSError as blad:
                    raise BladAkcji("terminal-zamkniety", "Terminal jest już zamknięty.") from blad
            if napisano:
                widok = widok[napisano:]
                p.przyjete_wejscie += napisano
                p.ostatnia_aktywnosc = self._zegar()
                continue
            if time.monotonic() >= koniec:
                if BAJT_PRZERWANIA in widok.tobytes() and self._przerwij_pierwszoplanowe(p):
                    p.przyjete_wejscie += len(widok)
                    return
                if p.przyjete_wejscie == poczatkowe:
                    raise BladAkcji("terminal-zajety", "Terminal nie przyjmuje znaków. Poczekaj chwilę albo zamknij go i otwórz nowy.", przyjete=p.przyjete_wejscie)
                return
            time.sleep(KROK_ZAPISU_S)

    def _przerwij_pierwszoplanowe(self, p: Przebieg) -> bool:
        """Ctrl+C przy zapchanym PTY: SIGINT do grupy pierwszoplanowej terminala powłoki, bo znak nie zmieści się w kolejce wejścia.

        Tylko na tym serwerze: procesy jednostki (cgroup) mają własny terminal, którego grupę pierwszoplanową widać w /proc. Przy `ssh -tt` terminal
        jest po drugiej stronie połączenia i poza kolejką wejścia nie ma drogi, więc zostaje zwykłe wpisanie znaku, gdy PTY znów przyjmuje dane."""
        if p.jednostka is None or p.zdalny:
            return False
        try:
            with open(f"{self.korzen_cgroup}/{p.jednostka}.service/cgroup.procs", encoding="ascii") as plik:
                pidy = [int(w) for w in plik.read().split()]
        except (OSError, ValueError):
            return False
        wyslano = False
        for grupa in _grupy_pierwszoplanowe(pidy):
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.killpg(grupa, signal.SIGINT)
                wyslano = True
        return wyslano

    def rozmiar(self, identyfikator: Any, klucz_sesji: str | None, kolumny: Any, wiersze: Any) -> None:
        p = self._pobierz(identyfikator, klucz_sesji)
        kolumny, wiersze = _rozmiar(kolumny, wiersze)
        with p.deskryptor:
            if p.koniec is not None or p.zamykanie is not None or p.master < 0:
                raise BladAkcji("terminal-zamkniety", "Terminal jest już zamknięty.")
            try:
                _ustaw_rozmiar(p.master, kolumny, wiersze)
            except OSError as blad:
                raise BladAkcji("terminal-zamkniety", "Terminal jest już zamknięty.") from blad
            p.ostatnia_aktywnosc = self._zegar()

    # --- wyjście dla strony -------------------------------------------------------------------------

    def strumien(self, identyfikator: Any, klucz_sesji: str | None, od: Any) -> "StrumienWyjscia":
        """Zdarzenia wyjścia od bajtu `od`; `None` to znak życia dla połączenia. Nowy strumień tego samego terminala zastępuje poprzedni."""
        p = self._pobierz(identyfikator, klucz_sesji)
        if not isinstance(od, int) or isinstance(od, bool) or od < 0:
            raise BladAkcji("zle-zadanie", "Brakuje położenia wyjścia.")
        return StrumienWyjscia(p, od, self._zegar)

    # --- nadzór: sesja, bezczynność, rozłączenie, czas ---------------------------------------------------

    def _uruchom_nadzor(self) -> None:
        with self._blokada:
            if self._nadzor is not None and self._nadzor.is_alive():
                return
            self._nadzor = threading.Thread(target=self._petla_nadzoru, name="terminale-nadzor", daemon=True)
            self._nadzor.start()

    def _petla_nadzoru(self) -> None:
        while not self._zatrzymane.wait(self.okres_nadzoru_s):
            try:
                self.nadzoruj()
            except Exception as blad:  # noqa: BLE001 — błąd jednego przebiegu nie zatrzymuje nadzoru pozostałych
                dziennik.blad_zrodla("terminal-nadzor", blad)

    def nadzoruj(self) -> None:
        teraz = self._zegar()
        with self._blokada:
            przebiegi = list(self._przebiegi.values())
        for p in przebiegi:
            if p.koniec is not None:
                if p.zakonczono is not None and teraz - p.zakonczono > ZAKONCZONY_ZACHOWANY_S:
                    with self._blokada:
                        self._przebiegi.pop(p.identyfikator, None)
                continue
            if p.zamykanie is not None:
                continue
            powod = self._powod_zamkniecia(p, teraz)
            if powod is not None:
                self._zamknij_przebieg(p, powod)

    def _powod_zamkniecia(self, p: Przebieg, teraz: float) -> str | None:
        if not self._uwierzytelnianie.sesja_wazna(p.klucz_sesji):
            return "wylogowanie"
        if teraz - p.utworzono > MAKS_CZAS_S:
            return "limit-czasu"
        if teraz - p.ostatnia_aktywnosc > BEZCZYNNOSC_S:
            return "bezczynnosc"
        if p.odlaczono is not None and teraz - p.odlaczono > PONOWNE_POLACZENIE_S:
            return "rozlaczenie"
        return None

    # --- usługa: start i zatrzymanie ---------------------------------------------------------------------

    def zakoncz_pozostalosci(self) -> int:
        """Zatrzymuje jednostki terminali z poprzedniego uruchomienia usługi (po awarii zostają bez przeglądarki)."""
        kod, wyjscie = self._uruchom_polecenie(["systemctl", "list-units", self._prefiks() + "*", "--plain", "--no-legend", "--all"], LIMIT_ZATRZYMANIA_JEDNOSTKI_S)
        if kod != 0:
            return 0
        jednostki = [w.split()[0] for w in wyjscie.splitlines() if w.split() and w.split()[0].startswith(self._prefiks())]
        for jednostka in jednostki:
            self._uruchom_polecenie(["systemctl", "stop", jednostka], LIMIT_ZATRZYMANIA_JEDNOSTKI_S)
        return len(jednostki)

    def zatrzymaj(self) -> None:
        self._zatrzymane.set()
        with self._blokada:
            przebiegi = list(self._przebiegi.values())
        watki = [threading.Thread(target=self._zamknij_przebieg, args=(p, "zatrzymanie-uslugi")) for p in przebiegi if p.koniec is None]
        for watek in watki:
            watek.start()
        for watek in watki:
            watek.join(CZAS_KONCA_PROCESU_S + CZAS_SIGHUP_S)
        koniec = time.monotonic() + CZAS_KONCA_PROCESU_S
        for p in przebiegi:
            with p.warunek:
                while p.koniec is None and time.monotonic() < koniec:
                    p.warunek.wait(0.1)

    def liczba(self) -> int:
        with self._blokada:
            return sum(1 for p in self._przebiegi.values() if p.koniec is None)

    # --- lista terminali dla strony „Terminale” (tylko odczyt) i zamknięcie z listy ---------------------

    def lista(self) -> list[dict[str, Any]]:
        """Terminale tej usługi (działające i niedawno zakończone) bez kluczy sesji logowania i bez treści: id, serwer docelowy, stan, czasy, urządzenie."""
        teraz = self._zegar()
        with self._blokada:
            przebiegi = list(self._przebiegi.values())
        wynik = []
        for p in przebiegi:
            with p.warunek:
                koniec, zamykanie, odlaczono = p.koniec, p.zamykanie, p.odlaczono
            stan = "zakonczony" if koniec is not None else ("zamykany" if zamykanie is not None else "dziala")
            wynik.append({
                "id": p.identyfikator, "serwer": p.serwer, "zdalny": p.zdalny, "jednostka": p.jednostka + ".service" if p.jednostka else None,
                "urzadzenie": p.urzadzenie or None, "zrodlo": p.zrodlo, "stan": stan, "powod": (koniec or {}).get("powod") or zamykanie,
                "czas_s": int(max(teraz - p.utworzono, 0)), "bezczynny_s": int(max(teraz - p.ostatnia_aktywnosc, 0)), "polaczony": odlaczono is None,
            })
        wynik.sort(key=lambda t: t["czas_s"], reverse=True)
        return wynik

    def konto_terminali(self, serwer: str) -> str | None:
        """Konto konsoli (model dostępów) dla listy terminali; None, gdy modelu nie da się wczytać albo serwer jest nieznany."""
        try:
            return self.konto_terminala(serwer)
        except (BladAkcji, OSError, ValueError):
            return None

    def zamknij_po_id(self, identyfikator: str, powod: str = "uzytkownik", limit_s: float = 15.0) -> bool:
        """Zamyka terminal tej usługi niezależnie od sesji logowania, która go otworzyła (akcja `close-terminal` po potwierdzeniu).

        Czeka na ogłoszenie końca przez wątek przebiegu; zwraca True, gdy terminal jest zakończony, False, gdy nie ma go w tej usłudze."""
        with self._blokada:
            p = self._przebiegi.get(identyfikator)
        if p is None:
            return False
        self._zamknij_przebieg(p, powod)
        koniec = time.monotonic() + limit_s
        with p.warunek:
            while p.koniec is None and time.monotonic() < koniec:
                p.warunek.wait(0.1)
            return p.koniec is not None
