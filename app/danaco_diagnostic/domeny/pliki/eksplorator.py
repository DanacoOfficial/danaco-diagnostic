"""Operacje eksploratora plików na tym serwerze: lista katalogu, odczyt i zapis pliku tekstowego, nowy katalog, zmiana
nazwy, usunięcie do kosza, pobranie i wysłanie pliku.

Uruchamiane jako `danaco-diagnostic pliki <operacja> -` (parametry JSON w pierwszym wierszu wejścia, dalsze bajty to dane operacji) z uprawnieniami roota: na serwerze naprawczym
przez `systemd-run` (poza sandboxem usługi), na pozostałych przez SSH z serwera naprawczego (`sudo -n`). Wynik to JSON na stdout, odmowa to JSON
`{"kod", "komunikat"}` na stderr i kod wyjścia 2. O koszu decyduje nakładka rm serwera (`rm_kosz`), a operacje zmieniające
działają na deskryptorach katalogów otwartych bez podążania za dowiązaniami.
"""

import contextlib
import ctypes
import errno
import fnmatch
import grp
import json
import mimetypes
import os
import pwd
import re
import secrets
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, BinaryIO

MAKS_TEKST_B = 2 * 1024 * 1024
MAKS_WPISOW = 5000
MAKS_DLUGOSC_SCIEZKI = 4096
MAKS_DLUGOSC_NAZWY = 255
KAWALEK_B = 1024 * 1024
LIMIT_USUWANIA_S = 600
KOD_ODMOWY = 2
MAKS_WYNIKOW_SZUKANIA = 500
LIMIT_SZUKANIA_S = 20.0
# Systemy pseudoplikowe pomijane przy szukaniu (ogromne i bez prawdziwych plików).
POMIJANE_PRZY_SZUKANIU = frozenset({"/proc", "/sys", "/dev", "/run"})
# Podgląd w przeglądarce: tylko typy, które przeglądarka pokaże bezpiecznie (bez HTML i SVG ze skryptami).
TYPY_PODGLADU = frozenset({"image/png", "image/jpeg", "image/gif", "image/webp", "image/avif", "image/bmp", "application/pdf"})
# Katalogi krytyczne dla serwera (najwyższego poziomu, pod /usr, główne katalogi Danaco i usług oraz poniższe); niczego nie blokują,
# tylko ostrzegają przed usunięciem, przeniesieniem i zmianą nazwy. Aliasy rozpoznaje się po obiekcie.
KATALOGI_KRYTYCZNE = frozenset({
    "/etc/ssh", "/etc/systemd", "/etc/danaco", "/etc/caddy", "/etc/sudoers.d", "/var/lib", "/var/log", "/boot/efi", "/root/.ssh",
})
# Usługa diagnostyki w katalogu usług serwera: jej program (app/), dane (data/), strona i opis oraz katalogi dziennika akcji
# (logs/danaco-diagnostic/production) to obiekty krytyczne; pliki wewnątrz tych katalogów zmienia sama usługa.
KATALOGI_KRYTYCZNE_WZORCE = ("/danaco-*/*", "/danaco-*/danaco-services/*", "/danaco-services/*",
                             "/danaco-*/danaco-services/danaco-diagnostic/*", "/danaco-services/danaco-diagnostic/*",
                             "/danaco-*/danaco-services/logs/danaco-diagnostic", "/danaco-*/danaco-services/logs/danaco-diagnostic/*")
# Katalog główny, od którego liczone są katalogi Danaco i /usr przy ochronie po obiekcie; zmieniany tylko w testach.
KORZEN_SYSTEMU = "/"
WZORZEC_KORZENIA_DANACO = "danaco-*"
NAZWA_KATALOGU_USLUG = "danaco-services"
# Szafka z narzędziami: krytyczne jest całe poddrzewo katalogu programów, bo grupa wykonawców programów może w nim zapisywać.
NAZWA_KATALOGU_PROGRAMOW = "danaco-programs"
MAKS_PRZODKOW = 4096
FLAGI_KATALOGU = os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
SUFIKS_USUNIETEGO = " (deleted)"
AT_FDCWD = -100
RENAME_NOREPLACE = 1
# Pusty katalog, który nakładka rm przenosi do kosza zamiast usuwanego wpisu (`_do_kosza_przez_probke`).
PRZEDROSTEK_PROBKI_KOSZA = ".danaco-kosz-probka-"
KOMUNIKAT_KOSZA_TYLKO_DO_ODCZYTU = "Kosz jest tylko do odczytu. Przywróć wpis, żeby go zmienić."
Tozsamosc = tuple[int, int]


@dataclass(frozen=True)
class ZasadyKosza:
    """Jak nakładka rm tego serwera traktuje ścieżki: `zakres` (None = całe drzewo) trafia do kosza, a poza zakresem
    i we `wyjatki` (wzorce jak w `case` powłoki) nakładka kasuje od razu. Wpis zakresu to `widok` albo `widok|dysk`:
    ścieżkę na dysku technicznym nakładka zamienia na ścieżkę widoku i dopiero ją porównuje z wyjątkami. `bez_symlinkow` — nakładka nie rozwija
    dowiązań (`realpath -s`). Reguły czyta się z samej nakładki (`z_nakladki`), żeby nie rozjechały się z nią po zmianie.
    `korzenie_kosza` to tożsamości katalogów koszy (patrz `Tozsamosc`), których zwykłe operacje zmieniające nie ruszają, a `katalogi_koszy` to ich
    ścieżki (przez montowanie kosza nakładka przenosi wpis przemianowaniem, `kosz_wpisy.zasady_z_koszami`)."""

    program: Path | None
    zakres: tuple[str, ...] | None = None
    wyjatki: tuple[str, ...] = ()
    bez_symlinkow: bool = False
    rozpoznane: bool = True
    korzenie_kosza: frozenset[Tozsamosc] = frozenset()
    katalogi_koszy: tuple[str, ...] = ()

    @classmethod
    def z_nakladki(cls, program: Path | None) -> "ZasadyKosza":
        """Reguły z tablic WYJATKI i ZAKRES oraz wzorców `case … POMIN=1` nakładki. Gdy nakładki nie da się odczytać,
        nic nie uchodzi za przeniesione do kosza (każde usunięcie wymaga potwierdzenia trwałego)."""
        if program is None:
            return cls(None, rozpoznane=False)
        try:
            tekst = Path(program).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return cls(program, rozpoznane=False)
        zmienne = dict(re.findall(r"^([A-Z_]+)=([^\s(]+)\s*$", tekst, re.M))

        def rozwin(slowo: str) -> str:
            slowo = slowo.strip().strip('"').strip("'")
            return re.sub(r"\$\{?([A-Z_]+)\}?", lambda m: zmienne.get(m.group(1), m.group(0)), slowo)

        def tablica(nazwa: str) -> list[str] | None:
            dopasowanie = (re.search(rf"^{nazwa}=\(([^)\n]*)\)[ \t]*$", tekst, re.M)
                           or re.search(rf"^{nazwa}=\((.*?)^\)", tekst, re.M | re.S))
            if not dopasowanie:
                return None
            slowa = []
            for wiersz in dopasowanie.group(1).splitlines():
                slowa += shlex.split(wiersz.split("#", 1)[0]) if wiersz.split("#", 1)[0].strip() else []
            return [rozwin(s) for s in slowa]

        wyjatki = tablica("WYJATKI")
        if wyjatki is None:
            return cls(program, rozpoznane=False)
        zakres = tablica("ZAKRES")
        zakres_sciezek: tuple[str, ...] | None = None
        if zakres is not None:
            zakres_sciezek = tuple(para for para in zakres if para.startswith("/"))
        for wiersz in tekst.splitlines():
            dopasowanie = re.match(r"^\s*([^#()$][^()$]*)\)\s*POMIN=1", wiersz)
            if dopasowanie:
                wyjatki += [w.strip() for w in dopasowanie.group(1).split("|") if w.strip().startswith(("/", "*"))]
        return cls(program, zakres_sciezek, tuple(w for w in wyjatki if w.startswith(("/", "*"))),
                   bez_symlinkow="realpath -s" in tekst)

    def sciezka_na_dysku(self, p: str) -> str:
        """Ścieżka widoku zapisana w koszu (np. `/danaco-users/x`) na ścieżkę na dysku (`/danaco-server/danaco-users/x`), gdy montowanie
        wiązane widoku zniknęło (po restarcie, odmontowaniu) i `/danaco-users` jest zwykłym katalogiem na dysku systemowym. Przywrócenie
        pod ścieżkę widoku wylądowałoby wtedy na złym dysku i omijało konflikty z istniejącymi wpisami. Gdy widok działa, ścieżka zostaje."""
        for para in self.zakres or ():
            widok, _, dysk = para.partition("|")
            widok, dysk = widok.rstrip("/"), dysk.rstrip("/")
            if not dysk or widok == dysk or not (p == widok or p.startswith(widok + "/")):
                continue
            try:
                ten_sam = os.path.samestat(os.stat(widok), os.stat(dysk))
            except OSError:
                ten_sam = False
            return p if ten_sam else dysk + p[len(widok):]
        return p

    def do_kosza(self, p: str) -> bool:
        if not self.rozpoznane:
            return False
        if self.bez_symlinkow:
            pelna = os.path.normpath(p)
        else:
            pelna = os.path.join(os.path.realpath(os.path.dirname(p)), os.path.basename(p))
        if self.zakres is not None:
            widok = None
            for para in self.zakres:
                w, _, d = para.partition("|")
                w, d = w.rstrip("/"), (d or w).rstrip("/")
                if pelna.startswith(w + "/"):
                    widok = pelna
                elif pelna.startswith(d + "/"):
                    widok = w + pelna[len(d):]
                if widok:
                    break
            if widok is None:
                return False
            pelna = widok
        przodkowie = [pelna]
        while przodkowie[-1] != "/":
            przodkowie.append(os.path.dirname(przodkowie[-1]))
        return not any(fnmatch.fnmatchcase(a, w) for a in przodkowie for w in self.wyjatki)


class BladPliku(Exception):
    def __init__(self, kod: str, komunikat: str) -> None:
        super().__init__(komunikat)
        self.kod = kod
        self.komunikat = komunikat


def sciezka(tekst: Any) -> str:
    """Ścieżka bezwzględna w postaci znormalizowanej (bez `..`, podwójnych ukośników i ukośnika na końcu)."""
    if not isinstance(tekst, str) or not tekst.startswith("/") or "\x00" in tekst or len(tekst) > MAKS_DLUGOSC_SCIEZKI:
        raise BladPliku("sciezka-niepoprawna", "Niepoprawna ścieżka.")
    return "/" + os.path.normpath(tekst).lstrip("/")


WZORZEC_SUROGATOW = re.compile("[\ud800-\udfff]")


def nieczytelny_tekst(tekst: str) -> bool:
    """Czy tekst zawiera bajty spoza UTF-8 (nazwy plików czytane z dysku niosą je jako znaki zastępcze `surrogateescape`)."""
    return WZORZEC_SUROGATOW.search(tekst) is not None


def czytelny_tekst(tekst: str) -> str:
    """Tekst, który da się zapisać w JSON-ie i pokazać na stronie: bajty spoza UTF-8 zamienione na znak zastępczy U+FFFD."""
    return WZORZEC_SUROGATOW.sub("�", tekst)


def oczysc_dla_json(wartosc: Any) -> Any:
    """Kopia wyniku operacji, w której żaden tekst nie zawiera znaków zastępczych (patrz `czytelny_tekst`)."""
    if isinstance(wartosc, str):
        return czytelny_tekst(wartosc)
    if isinstance(wartosc, dict):
        return {(czytelny_tekst(k) if isinstance(k, str) else k): oczysc_dla_json(v) for k, v in wartosc.items()}
    if isinstance(wartosc, (list, tuple)):
        return [oczysc_dla_json(v) for v in wartosc]
    return wartosc


def zakoduj_json(wartosc: Any) -> bytes:
    """JSON w UTF-8; nazwa pliku z bajtami spoza UTF-8 nie przerywa operacji (jej bajty są zamieniane na U+FFFD)."""
    try:
        return json.dumps(wartosc, ensure_ascii=False).encode("utf-8")
    except UnicodeEncodeError:
        return json.dumps(oczysc_dla_json(wartosc), ensure_ascii=False).encode("utf-8")


def nazwa_tymczasowa(nazwa: str, przyrostek: str) -> str:
    """Nazwa pliku tymczasowego obok `nazwa` (`.<nazwa>.<przyrostek>-<pid>`), skrócona tak, żeby mieściła się w limicie nazwy
    pliku także wtedy, gdy sama `nazwa` ma prawie maksymalną długość."""
    koniec = f".{przyrostek}-{os.getpid()}".encode()
    bajty = os.fsencode(nazwa)
    wolne = MAKS_DLUGOSC_NAZWY - 1 - len(koniec)
    return os.fsdecode(b"." + bajty[:wolne] + koniec)


def nazwa_pliku(tekst: Any) -> str:
    if (not isinstance(tekst, str) or tekst in ("", ".", "..") or "/" in tekst or "\x00" in tekst
            or len(tekst.encode("utf-8", "surrogateescape")) > MAKS_DLUGOSC_NAZWY):
        raise BladPliku("nazwa-niepoprawna", "Nazwa nie może być pusta ani zawierać ukośnika.")
    return tekst


def _pasuje_do_krytycznych(s: str) -> bool:
    # Pod /usr krytyczne jest wszystko; fnmatch dopasowuje „*” także do „/”, więc wzorce katalogów Danaco obejmują
    # tylko ścieżki o tej samej liczbie członów.
    if fnmatch.fnmatchcase(s, "/usr/*") or fnmatch.fnmatchcase(s, f"/danaco-*/{NAZWA_KATALOGU_PROGRAMOW}/*"):
        return True
    return any(s.count("/") == w.count("/") and fnmatch.fnmatchcase(s, w) for w in KATALOGI_KRYTYCZNE_WZORCE)


def _krytyczna_tekstowo(s: str) -> bool:
    return s == "/" or s.count("/") == 1 or s in KATALOGI_KRYTYCZNE or _pasuje_do_krytycznych(s)


def sciezka_krytyczna_tekstowo(p: str) -> bool:
    """Czy ścieżka podana albo rzeczywista (dowiązania katalogu nadrzędnego rozwinięte) wskazuje wpis krytyczny; aliasów dysku nie widzi."""
    rzeczywista = os.path.join(os.path.realpath(os.path.dirname(p)), os.path.basename(p))
    return _krytyczna_tekstowo(p) or _krytyczna_tekstowo(rzeczywista)


# Ochrona po obiekcie, nie po tekście ścieżki.
# Ten sam katalog bywa dostępny pod kilkoma ścieżkami (montowania wiązane, np. /danaco obok /danaco-nexus; dowiązania
# symboliczne), więc o ochronie decyduje tożsamość (urządzenie, i-węzeł) wpisu i jego przodków. Przodków czyta się przez „..”
# od otwartego deskryptora katalogu nadrzędnego, więc sprawdzenie dotyczy dokładnie tego katalogu, na którym potem idzie operacja.

def tozsamosc(st: os.stat_result) -> Tozsamosc:
    return st.st_dev, st.st_ino


@dataclass(frozen=True)
class Katalog:
    """Otwarty katalog: `rzeczywista` to jego ścieżka bez dowiązań w chwili otwarcia, `dostep` to ścieżki przez deskryptor."""

    fd: int
    rzeczywista: str

    def dostep(self, nazwa: str | None = None) -> str:
        podstawa = f"/proc/{os.getpid()}/fd/{self.fd}"
        return podstawa if nazwa is None else f"{podstawa}/{nazwa}"

    def opis(self, nazwa: str) -> str:
        return os.path.join(self.rzeczywista, nazwa)

    def zgodny_ze_sciezka(self) -> bool:
        """Czy ścieżka katalogu nadal prowadzi do tego samego katalogu (przed krokiem, który rozwiązuje ją od nowa)."""
        try:
            return os.path.realpath(self.rzeczywista) == self.rzeczywista and os.path.samestat(os.stat(self.rzeczywista), os.fstat(self.fd))
        except OSError:
            return False


def _otworz_od_korzenia(sciezka: str, dowiazanie: Callable[[], BladPliku]) -> int:
    """Katalog `sciezka` otwierany od korzenia człon po członie (`openat` z `O_NOFOLLOW`); dowiązanie po drodze to `dowiazanie()`."""
    fd = os.open("/", FLAGI_KATALOGU)
    try:
        for czlon in sciezka.split("/"):
            if not czlon:
                continue
            try:
                nastepny = os.open(czlon, FLAGI_KATALOGU, dir_fd=fd)
            except NotADirectoryError:
                if stat.S_ISLNK(os.stat(czlon, dir_fd=fd, follow_symlinks=False).st_mode):
                    raise dowiazanie() from None
                raise
            os.close(fd)
            fd = nastepny
    except BaseException:
        os.close(fd)
        raise
    return fd


def otworz_katalog(stos: contextlib.ExitStack, sciezka: str, *, rozwin_dowiazania: bool = True) -> Katalog:
    """Katalog jako stały uchwyt zamykany ze `stos`. Dowiązania z podanej ścieżki rozwiązuje raz, potem otwiera od korzenia bez
    podążania za nimi: dowiązanie podstawione w międzyczasie to odmowa `plik-zmieniony`. Bez `rozwin_dowiazania` każde to `dowiazanie`."""
    if rozwin_dowiazania:
        docelowa = os.path.realpath(sciezka)

        def dowiazanie() -> BladPliku:
            return BladPliku("plik-zmieniony", f"Ścieżka {sciezka} zmieniła się w trakcie operacji. Spróbuj jeszcze raz.")
    else:
        docelowa = "/" + os.path.normpath(sciezka).lstrip("/")

        def dowiazanie() -> BladPliku:
            return BladPliku("dowiazanie", f"{sciezka}: ścieżka prowadzi przez dowiązanie symboliczne, więc operacja została wstrzymana.")
    try:
        fd = _otworz_od_korzenia(docelowa, dowiazanie)
    except NotADirectoryError as blad:
        raise BladPliku("nie-katalog", f"{sciezka} nie jest katalogiem.") from blad
    except FileNotFoundError as blad:
        raise BladPliku("nie-ma", f"Nie ma katalogu {sciezka}.") from blad
    except OSError as blad:
        raise _odmowa_systemu(blad, sciezka) from blad
    stos.callback(os.close, fd)
    rzeczywista = os.readlink(f"/proc/{os.getpid()}/fd/{fd}")
    if rzeczywista.endswith(SUFIKS_USUNIETEGO):
        raise BladPliku("nie-ma", f"Nie ma katalogu {sciezka}.")
    return Katalog(fd, rzeczywista)


def _katalog_lub_brak(stos: contextlib.ExitStack, sciezka: str) -> Katalog:
    """Jak `otworz_katalog`, ale plik w miejscu katalogu to też „nie ma” (tak zgłaszały to operacje na ścieżkach)."""
    try:
        return otworz_katalog(stos, sciezka)
    except BladPliku as blad:
        if blad.kod == "nie-katalog":
            raise BladPliku("nie-ma", f"Nie ma katalogu {sciezka}.") from blad
        raise


def _staty_przodkow(katalog: int | str) -> list[os.stat_result]:
    """`stat` katalogu (deskryptor albo ścieżka) i jego przodków aż do korzenia, odczytane przez „..”; w korzeniu montowania
    wiązanego „..” prowadzi do katalogu nad punktem montowania, więc lista odpowiada ścieżce, którą katalog otwarto."""
    fd = katalog if isinstance(katalog, int) else None
    podstawa = "." if fd is not None else str(katalog)
    wynik: list[os.stat_result] = []
    for _ in range(MAKS_PRZODKOW):
        try:
            obecny = os.stat(podstawa + "/.." * len(wynik), dir_fd=fd)
        except OSError as blad:
            raise _odmowa_systemu(blad, "katalog nadrzędny") from blad
        if wynik and tozsamosc(obecny) == tozsamosc(wynik[-1]):
            return wynik
        wynik.append(obecny)
    raise BladPliku("sciezka-niepoprawna", "Niepoprawna ścieżka.")


def przodkowie(katalog: int | str) -> list[Tozsamosc]:
    """Tożsamości katalogu i jego przodków (patrz `_staty_przodkow`)."""
    return [tozsamosc(st) for st in _staty_przodkow(katalog)]


def _konta_zaufane() -> frozenset[int]:
    return frozenset({0, os.geteuid()})


def _czlon_bezpieczny(katalog_czlonu: os.stat_result, czlon: os.stat_result | None, zaufane: frozenset[int]) -> bool:
    """Czy wpisu `czlon` w katalogu `katalog_czlonu` nie podmieni nikt poza kontami zaufanymi: katalog należy do zaufanego konta i nie ma
    zapisu dla grupy ani innych, albo ma sticky, a wpis należy do zaufanego konta (nieznany wpis nie jest zaufany)."""
    if katalog_czlonu.st_uid not in zaufane:
        return False
    if katalog_czlonu.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
        return bool(katalog_czlonu.st_mode & stat.S_ISVTX) and czlon is not None and czlon.st_uid in zaufane
    return True


def nazwy_zmienia_tylko_zaufany(katalog: Katalog, wpis: os.stat_result | None = None) -> bool:
    """Czy żadnego członu ścieżki wpisu nie podmieni nikt poza rootem i kontem procesu: ani samego wpisu w jego katalogu (`wpis` to jego
    `lstat`; bez niego katalog z zapisem dla grupy albo innych nie jest zaufany), ani żadnego z przodków (katalogi tych kont, bez zapisu
    dla grupy i innych albo ze sticky i członem zaufanego konta). Tylko taką ścieżkę wolno dać programowi, który rozwiązuje ją od nowa."""
    zaufane = _konta_zaufane()
    staty = _staty_przodkow(katalog.fd)
    if not _czlon_bezpieczny(staty[0], wpis, zaufane):
        return False
    return all(_czlon_bezpieczny(przodek, czlon, zaufane) for czlon, przodek in zip(staty, staty[1:], strict=False))


def w_poddrzewie(katalog: int | str, st: os.stat_result | None, tozsamosci: frozenset[Tozsamosc]) -> bool:
    """Czy wpis `st` (`lstat`) leżący w katalogu `katalog` (deskryptor albo ścieżka) jest jednym z katalogów `tozsamosci`
    albo leży w którymś z nich. Bez `st` pyta o sam katalog i jego przodków."""
    if not tozsamosci:
        return False
    if st is not None and tozsamosc(st) in tozsamosci:
        return True
    return any(przodek in tozsamosci for przodek in przodkowie(katalog))


def w_poddrzewie_sciezki(p: str, tozsamosci: frozenset[Tozsamosc]) -> bool:
    """Wersja `w_poddrzewie` dla ścieżki, do wstępnych odmów i opisów. Wpis, którego nie da się odczytać, nie leży w poddrzewie;
    o zmianach decyduje sprawdzenie na deskryptorze, z którego potem korzysta operacja."""
    if not tozsamosci or p == "/":
        return False
    try:
        st: os.stat_result | None = os.lstat(p)
    except OSError:
        st = None
    try:
        return w_poddrzewie(os.path.dirname(p), st, tozsamosci)
    except BladPliku:
        return False


def _tozsamosc_wpisu(sciezka: str, podazaj: bool) -> Tozsamosc | None:
    try:
        return tozsamosc(os.stat(sciezka) if podazaj else os.lstat(sciezka))
    except OSError:
        return None


def _tozsamosc_katalogu(sciezka: str) -> Tozsamosc | None:
    """Tożsamość katalogu albo None, gdy to nie katalog. Dowiązanie symboliczne nie jest katalogiem serwera Danaco (jak
    `/danaco-cache` → `/danaco-server/danaco-cache` na danaco-server): jego cel jest krytyczny jako wpis swojego katalogu."""
    try:
        st = os.lstat(sciezka)
    except OSError:
        return None
    return tozsamosc(st) if stat.S_ISDIR(st.st_mode) else None


def _wpisy_katalogu(katalog: str) -> set[Tozsamosc]:
    wynik = set()
    try:
        nazwy = os.listdir(katalog)
    except OSError:
        return wynik
    for nazwa in nazwy:
        t = _tozsamosc_wpisu(os.path.join(katalog, nazwa), False)
        if t is not None:
            wynik.add(t)
    return wynik


@dataclass(frozen=True)
class ZbiorKrytycznych:
    """`korzenie_danaco`: katalogi główne serwera Danaco (`/danaco-nexus` i jego aliasy, np. `/danaco`); `uslugi`: ich katalogi usług;
    `wpisy`: wpisy krytyczne jako takie (wszystko w katalogu głównym, bezpośrednio w katalogu serwera Danaco i w katalogu usług, katalogi
    z `KATALOGI_KRYTYCZNE`); `usr`: /usr, krytyczny w całym poddrzewie, tak samo jak `programy` (katalogi programów z aliasami)."""

    korzen: Tozsamosc | None
    korzenie_danaco: frozenset[Tozsamosc]
    uslugi: frozenset[Tozsamosc]
    wpisy: frozenset[Tozsamosc]
    usr: Tozsamosc | None
    programy: frozenset[Tozsamosc] = frozenset()


def zbior_krytycznych() -> ZbiorKrytycznych:
    """Krytyczne obiekty tego serwera, wyznaczone z dysku w chwili wywołania (zbiór zależy od układu katalogów serwera)."""
    glowny = KORZEN_SYSTEMU
    wpisy = _wpisy_katalogu(glowny)
    korzenie_danaco: dict[Tozsamosc, str] = {}
    try:
        nazwy = os.listdir(glowny)
    except OSError:
        nazwy = []
    for nazwa in nazwy:
        sciezka = os.path.join(glowny, nazwa)
        t = _tozsamosc_katalogu(sciezka)
        if t is not None and fnmatch.fnmatchcase(nazwa, WZORZEC_KORZENIA_DANACO):
            korzenie_danaco.setdefault(t, sciezka)
    uslugi: dict[Tozsamosc, str] = {}
    for sciezka in korzenie_danaco.values():
        wpisy |= _wpisy_katalogu(sciezka)
        katalog_uslug = os.path.join(sciezka, NAZWA_KATALOGU_USLUG)
        t = _tozsamosc_katalogu(katalog_uslug)
        if t is not None:
            uslugi.setdefault(t, katalog_uslug)
    programy = frozenset(t for t in (_tozsamosc_katalogu(os.path.join(s, NAZWA_KATALOGU_PROGRAMOW)) for s in korzenie_danaco.values())
                         if t is not None)
    for sciezka in uslugi.values():
        wpisy |= _wpisy_katalogu(sciezka)
    wpisy |= {t for t in (_tozsamosc_wpisu(c, False) for c in KATALOGI_KRYTYCZNE) if t is not None}
    return ZbiorKrytycznych(_tozsamosc_wpisu(glowny, True), frozenset(korzenie_danaco), frozenset(uslugi), frozenset(wpisy),
                            _tozsamosc_wpisu(os.path.join(glowny, "usr"), True), programy)


def obiekt_krytyczny(katalog: int | str, st: os.stat_result) -> bool:
    """Czy wpis `st` (`lstat`) w katalogu `katalog` (deskryptor albo ścieżka) jest krytyczny dla serwera, bez względu na ścieżkę, którą go otwarto."""
    zbior = zbior_krytycznych()
    return tozsamosc(st) == zbior.korzen or tozsamosc(st) in zbior.wpisy or _katalog_krytyczny(zbior, przodkowie(katalog))


def _katalog_krytyczny(zbior: ZbiorKrytycznych, przodkowie_wpisu: list[Tozsamosc]) -> bool:
    """Czy sam katalog z wpisem (pierwszy z przodków) jest katalogiem głównym albo Danaco, albo leży w poddrzewie programów lub /usr."""
    rodzic = przodkowie_wpisu[0]
    if rodzic == zbior.korzen or rodzic in zbior.korzenie_danaco or rodzic in zbior.uslugi:
        return True
    if zbior.programy and not zbior.programy.isdisjoint(przodkowie_wpisu):
        return True
    return zbior.usr is not None and zbior.usr in przodkowie_wpisu


def krytyczne_w_katalogu(p: str, nazwy: list[str]) -> set[str]:
    """Nazwy wpisów katalogu `p`, które są krytyczne dla serwera (tekstowo i po obiekcie); zbiór krytycznych liczony raz dla całego katalogu."""
    rzeczywisty = os.path.realpath(p)
    try:
        zbior, przod = zbior_krytycznych(), przodkowie(p)
        caly = _katalog_krytyczny(zbior, przod)
    except (OSError, BladPliku):
        zbior, caly = None, False
    wynik = set()
    for nazwa in nazwy:
        if caly or _krytyczna_tekstowo(os.path.join(p, nazwa)) or _krytyczna_tekstowo(os.path.join(rzeczywisty, nazwa)):
            wynik.add(nazwa)
            continue
        try:
            t = tozsamosc(os.lstat(os.path.join(p, nazwa)))
        except OSError:
            continue
        if zbior is not None and (t == zbior.korzen or t in zbior.wpisy):
            wynik.add(nazwa)
    return wynik


def wpis_katalogu(katalog: Katalog, nazwa: str) -> os.stat_result | None:
    """`lstat` wpisu na deskryptorze katalogu, na którym ma iść operacja, albo None, gdy wpisu nie ma; nic nie odrzuca."""
    p = katalog.opis(nazwa)
    try:
        return os.stat(nazwa, dir_fd=katalog.fd, follow_symlinks=False)
    except FileNotFoundError:
        return None
    except OSError as blad:
        raise _odmowa_systemu(blad, p) from blad


def wpis_krytyczny(katalog: Katalog, nazwa: str, st: os.stat_result | None = None) -> bool:
    """Czy wpis `nazwa` w otwartym katalogu jest krytyczny dla serwera, tekstowo albo po obiekcie (aliasy tego samego katalogu też)."""
    if sciezka_krytyczna_tekstowo(katalog.opis(nazwa)):
        return True
    st = st if st is not None else wpis_katalogu(katalog, nazwa)
    return st is not None and obiekt_krytyczny(katalog.fd, st)


def sciezka_krytyczna(p: str) -> bool:
    """Czy ścieżka wskazuje wpis krytyczny dla serwera, tekstowo albo po obiekcie. Wstępne sprawdzenie na ścieżce, do opisów i ostrzeżeń."""
    if sciezka_krytyczna_tekstowo(p):
        return True
    try:
        return obiekt_krytyczny(os.path.dirname(p), os.lstat(p))
    except (OSError, BladPliku):
        return False


def odmow_kosza(katalog: Katalog, st: os.stat_result | None, zasady: ZasadyKosza | None) -> None:
    """Kosz jest tylko do odczytu: odmowa, gdy wpis `st` albo jego katalog nadrzędny to kosz lub leży w koszu."""
    if zasady is not None and w_poddrzewie(katalog.fd, st, zasady.korzenie_kosza):
        raise BladPliku("kosz-tylko-odczyt", KOMUNIKAT_KOSZA_TYLKO_DO_ODCZYTU)


# Błędy systemu plików, które trafiają na stronę (bez własnego kodu odmowy): opis po polsku zamiast angielskiego `strerror`.
OPISY_BLEDOW_SYSTEMU = {
    errno.ENAMETOOLONG: "nazwa pliku albo ścieżka jest za długa",
    errno.ENOSPC: "na dysku nie ma miejsca",
    errno.EDQUOT: "przekroczony limit miejsca na dysku dla tego konta",
    errno.EXDEV: "operacja między różnymi dyskami albo montowaniami nie jest możliwa",
    errno.EBUSY: "plik albo katalog jest w użyciu",
    errno.EROFS: "system plików jest tylko do odczytu",
    errno.ELOOP: "ścieżka prowadzi przez pętlę dowiązań symbolicznych",
    errno.EINVAL: "system plików odrzucił tę operację",
    errno.ENOTEMPTY: "katalog nie jest pusty",
    errno.EMLINK: "wpis ma już najwięcej dowiązań, ile pozwala system plików",
}


def _odmowa_systemu(blad: OSError, p: str) -> BladPliku:
    """Odmowa dla właściciela z błędu systemu: znane błędy mają własny kod, pozostałe idą jako `blad-systemu` z polskim opisem."""
    if isinstance(blad, FileNotFoundError):
        return BladPliku("nie-ma", f"Nie ma {p}.")
    if isinstance(blad, NotADirectoryError):
        return BladPliku("nie-katalog", f"{p} nie jest katalogiem.")
    if isinstance(blad, IsADirectoryError):
        return BladPliku("nie-plik", f"{p} jest katalogiem.")
    if isinstance(blad, FileExistsError):
        return BladPliku("istnieje", f"{p} już istnieje.")
    if isinstance(blad, PermissionError):
        return BladPliku("brak-dostepu", f"Brak dostępu do {p}.")
    opis = OPISY_BLEDOW_SYSTEMU.get(blad.errno) if blad.errno is not None else None
    if opis is None:
        opis = f"błąd systemu plików (kod {blad.errno})" if blad.errno is not None else "błąd systemu plików"
    return BladPliku("blad-systemu", f"{p}: {opis}.")


def _iso(czas: float) -> str:
    return datetime.fromtimestamp(czas, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _konto(uid: int) -> str:
    try:
        return pwd.getpwuid(uid).pw_name
    except KeyError:
        return str(uid)


def _grupa(gid: int) -> str:
    try:
        return grp.getgrgid(gid).gr_name
    except KeyError:
        return str(gid)


def _wpis(katalog: str, nazwa: str) -> dict[str, Any]:
    pelna = os.path.join(katalog, nazwa)
    st = os.lstat(pelna)
    wpis: dict[str, Any] = {
        "nazwa": nazwa, "typ": "inny", "rozmiar": None, "zmieniono": _iso(st.st_mtime), "prawa": stat.filemode(st.st_mode),
        "wlasciciel": _konto(st.st_uid), "grupa": _grupa(st.st_gid),
    }
    if stat.S_ISDIR(st.st_mode):
        wpis["typ"] = "katalog"
    elif stat.S_ISREG(st.st_mode):
        wpis["typ"], wpis["rozmiar"] = "plik", st.st_size
    elif stat.S_ISLNK(st.st_mode):
        wpis["typ"] = "dowiazanie"
        try:
            wpis["cel"] = os.readlink(pelna)
        except OSError:
            wpis["cel"] = None
        wpis["cel_katalog"] = os.path.isdir(pelna)
    return wpis


def _oczysc_wpis(wpis: dict[str, Any]) -> None:
    """Nazwa (i cel dowiązania) z bajtami spoza UTF-8 trafia na stronę z U+FFFD i znacznikiem `nieczytelna`: takiego wpisu nie da się
    wskazać w żądaniu, więc strona nie oferuje na nim działań."""
    for pole in ("nazwa", "sciezka", "cel", "katalog_zrodlowy", "zrodlo"):
        if isinstance(wpis.get(pole), str) and nieczytelny_tekst(wpis[pole]):
            wpis[pole] = czytelny_tekst(wpis[pole])
            wpis["nieczytelna"] = True


def lista(p: str, kosz: ZasadyKosza | None = None) -> dict[str, Any]:
    """Wpisy katalogu `p`. Z zasadami kosza każdy wpis ma `poza_koszem`: usunięcie nie przeniesie go do kosza, więc strona od razu
    pokazuje ostrzeżenie o trwałym usunięciu i przycisk „Usuń trwale” zamiast odmowy po pierwszej próbie."""
    wpisy = []
    try:
        with os.scandir(p) as katalog:
            for pozycja in katalog:
                try:
                    wpisy.append(_wpis(p, pozycja.name))
                except OSError:
                    continue  # plik zniknął w trakcie czytania katalogu
    except OSError as blad:
        raise _odmowa_systemu(blad, p) from blad
    wpisy.sort(key=lambda w: (not (w["typ"] == "katalog" or w.get("cel_katalog")), w["nazwa"].casefold()))
    widoczne = wpisy[:MAKS_WPISOW]
    krytyczne = krytyczne_w_katalogu(p, [w["nazwa"] for w in widoczne])
    for w in widoczne:
        w["krytyczny"] = w["nazwa"] in krytyczne
        if kosz is not None:
            w["poza_koszem"] = not kosz.do_kosza(os.path.join(p, w["nazwa"]))
        _oczysc_wpis(w)
    return {"sciezka": p, "wpisy": widoczne, "razem": len(wpisy), "obcieto": len(wpisy) > MAKS_WPISOW}


def _plik_zwykly(p: str) -> os.stat_result:
    try:
        st = os.stat(p)
    except OSError as blad:
        raise _odmowa_systemu(blad, p) from blad
    if not stat.S_ISREG(st.st_mode):
        raise BladPliku("nie-plik", f"{p} nie jest zwykłym plikiem.")
    return st


WZORZEC_WERSJI = re.compile(r"^[0-9]+-[0-9]+-[0-9]+-[0-9]+$")


def wersja_pliku(st: os.stat_result) -> str:
    """Wersja pliku do wykrywania konfliktów: czas zmiany treści, czas zmiany metadanych, i-węzeł i rozmiar. Sam czas zmiany
    treści nie widzi podmiany pliku o tym samym czasie (np. po `cp -p` albo przywróceniu kopii); tekst, bo liczby w JSON
    traciłyby dokładność w przeglądarce (powyżej 2^53)."""
    return f"{st.st_mtime_ns}-{st.st_ctime_ns}-{st.st_ino}-{st.st_size}"


def otworz_zwykly(p: str) -> tuple[BinaryIO, os.stat_result]:
    """Plik zwykły otwarty do odczytu razem z jego `fstat` (z otwartego deskryptora, więc wersja pasuje do czytanej treści). Plik
    podmieniony po sprawdzeniu na kolejkę FIFO albo urządzenie nie zablokuje odczytu (otwarcie bez czekania, odmowa `nie-plik`)."""
    try:
        deskryptor = os.open(p, os.O_RDONLY | os.O_NONBLOCK | os.O_NOCTTY | os.O_CLOEXEC)
    except OSError as blad:
        raise _odmowa_systemu(blad, p) from blad
    plik = os.fdopen(deskryptor, "rb")
    try:
        st = os.fstat(plik.fileno())
        if not stat.S_ISREG(st.st_mode):
            raise BladPliku("nie-plik", f"{p} nie jest zwykłym plikiem.")
    except BaseException:
        plik.close()
        raise
    return plik, st


def tekst(p: str) -> dict[str, Any]:
    _plik_zwykly(p)
    try:
        plik, st = otworz_zwykly(p)
        with plik:
            if st.st_size > MAKS_TEKST_B:
                raise BladPliku("za-duzy", "Plik jest za duży do edycji na stronie (limit 2 MiB). Pobierz go.")
            dane = plik.read(MAKS_TEKST_B + 1)
    except OSError as blad:
        raise _odmowa_systemu(blad, p) from blad
    try:
        if b"\x00" in dane[:8192]:
            raise UnicodeDecodeError("utf-8", b"", 0, 1, "bajt zerowy")
        tresc = dane.decode("utf-8")
    except UnicodeDecodeError as blad:
        raise BladPliku("plik-binarny", "To nie jest plik tekstowy. Możesz go pobrać.") from blad
    wynik = {"sciezka": p, "tresc": tresc, "zmieniono_ns": wersja_pliku(st), "rozmiar": st.st_size}
    if rodzaj_pliku_krytycznego(os.path.realpath(p)) is not None or rodzaj_pliku_krytycznego(p) is not None:
        wynik["krytyczny"] = True
    return wynik


def _wlasciciel_katalogu(katalog: str) -> tuple[int, int]:
    st = os.stat(katalog)
    return st.st_uid, st.st_gid


ATRYBUTY_POMIJANE_BLEDY = frozenset({errno.ENOTSUP, errno.ENODATA})


def _podmieniony() -> BladPliku:
    return BladPliku("plik-zmieniony", "Plik został w międzyczasie podmieniony. Otwórz go ponownie.")


def _kopiuj_atrybuty_rozszerzone(zrodlo: str, deskryptor: int, wzor: os.stat_result) -> None:
    """ACL (`system.posix_acl_*`), `security.*` i pozostałe atrybuty rozszerzone nadpisywanego pliku `wzor` trafiają do nowego;
    systemy plików bez atrybutów rozszerzonych są pomijane, każdy inny błąd przerywa zapis (nie zgubimy po cichu ograniczeń).
    Atrybuty czytane są z otwartego pliku, więc nazwa podmieniona na dowiązanie albo inny plik nie poda cudzych."""
    try:
        zrodlowy = os.open(zrodlo, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOCTTY | os.O_CLOEXEC)
    except OSError as blad:
        if blad.errno in (errno.ELOOP, errno.ENXIO):
            raise _podmieniony() from blad
        raise
    try:
        if not os.path.samestat(os.fstat(zrodlowy), wzor):
            raise _podmieniony()
        try:
            nazwy = os.listxattr(zrodlowy)
        except OSError as blad:
            if blad.errno in ATRYBUTY_POMIJANE_BLEDY:
                return
            raise
        for nazwa in nazwy:
            try:
                os.setxattr(deskryptor, nazwa, os.getxattr(zrodlowy, nazwa))
            except OSError as blad:
                if blad.errno not in ATRYBUTY_POMIJANE_BLEDY:
                    raise
    finally:
        os.close(zrodlowy)


def _zapisz_w_miejscu(cel: str, zrodlo: BinaryIO, rozmiar: int | None, wzor: os.stat_result) -> None:
    """Plik z więcej niż jednym twardym dowiązaniem jest zapisywany w tym samym i-węźle (podmiana przez `os.replace` zerwałaby
    dowiązania i pozostałe nazwy widziałyby starą treść); kosztem jest brak atomowości przy awarii w trakcie zapisu.
    Nazwa podmieniona po sprawdzeniu na dowiązanie, kolejkę FIFO albo urządzenie nie zostanie otwarta ani nie zablokuje zapisu."""
    try:
        deskryptor = os.open(cel, os.O_WRONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOCTTY | os.O_CLOEXEC)
    except OSError as blad:
        if blad.errno in (errno.ELOOP, errno.ENXIO):
            raise _podmieniony() from blad
        raise
    with os.fdopen(deskryptor, "r+b") as plik:
        aktualny = os.fstat(plik.fileno())
        if (aktualny.st_ino, aktualny.st_dev) != (wzor.st_ino, wzor.st_dev):
            raise _podmieniony()
        zapisane = 0
        while rozmiar is None or zapisane < rozmiar:
            kawalek = zrodlo.read(KAWALEK_B if rozmiar is None else min(KAWALEK_B, rozmiar - zapisane))
            if not kawalek:
                break
            plik.write(kawalek)
            zapisane += len(kawalek)
        if rozmiar is not None and zapisane != rozmiar:
            raise BladPliku("przerwane", "Przesyłanie zostało przerwane.")
        plik.flush()
        plik.truncate(zapisane)
        os.fsync(plik.fileno())


def _zapisz_obok(cel: str, zrodlo: BinaryIO, rozmiar: int | None, wzor: os.stat_result | None, przyrostek: str, prawa_nowego: int = 0o644) -> None:
    """Zapis do pliku tymczasowego w tym samym katalogu i podmiana; prawa, właściciel, ACL i atrybuty rozszerzone jak w nadpisywanym
    pliku, a dla nowego pliku `prawa_nowego` i właściciel katalogu. Plik z twardymi dowiązaniami jest zapisywany w miejscu."""
    if wzor is not None and wzor.st_nlink > 1:
        _zapisz_w_miejscu(cel, zrodlo, rozmiar, wzor)
        return
    katalog, nazwa = os.path.split(cel)
    tymczasowy = os.path.join(katalog, nazwa_tymczasowa(nazwa, przyrostek))
    try:
        deskryptor = os.open(tymczasowy, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(deskryptor, "wb") as plik:
            zapisane = 0
            while rozmiar is None or zapisane < rozmiar:
                kawalek = zrodlo.read(KAWALEK_B if rozmiar is None else min(KAWALEK_B, rozmiar - zapisane))
                if not kawalek:
                    break
                plik.write(kawalek)
                zapisane += len(kawalek)
            if rozmiar is not None and zapisane != rozmiar:
                raise BladPliku("przerwane", "Przesyłanie zostało przerwane.")
            plik.flush()
            # Właściciel i prawa na deskryptorze, nie na ścieżce: ścieżki nie da się w tym czasie podmienić na dowiązanie.
            # Kolejność ma znaczenie: zmiana właściciela zdejmuje bity setuid i setgid, więc prawa ustawiamy na końcu, a atrybuty
            # rozszerzone po zapisie treści (zapis kasuje `security.capability`).
            if wzor is not None:
                os.fchown(plik.fileno(), wzor.st_uid, wzor.st_gid)
                _kopiuj_atrybuty_rozszerzone(cel, plik.fileno(), wzor)
                os.fchmod(plik.fileno(), stat.S_IMODE(wzor.st_mode))
            else:
                os.fchown(plik.fileno(), *_wlasciciel_katalogu(katalog))
                os.fchmod(plik.fileno(), prawa_nowego)
            os.fsync(plik.fileno())
        os.replace(tymczasowy, cel)
    except BaseException:
        if os.path.lexists(tymczasowy):
            os.unlink(tymczasowy)
        raise


# Pliki krytyczne: ostrzeżenie w oknie zapisu (bez blokady) i sprawdzenie programem narzędziowym przed podmianą.

LIMIT_WALIDATORA_S = 30
LIMIT_KOMUNIKATU_WALIDATORA = 1500
KATALOGI_PROGRAMOW = ("/usr/sbin", "/usr/bin", "/sbin", "/bin", "/usr/local/sbin", "/usr/local/bin")
KRYTYCZNE = (
    ("sudoers", re.compile(r"^/etc/sudoers(\.d/[^/]+)?$")),
    ("sshd", re.compile(r"^/etc/ssh/sshd_config(\.d/[^/]+)?$")),
    ("fstab", re.compile(r"^/etc/fstab$")),
    ("caddy", re.compile(r"^/etc/caddy/.+")),
    ("systemd", re.compile(r"^/etc/systemd/system/[^/]+\.(service|timer)$")),
)
KATALOG_CADDY = "/etc/caddy"
MAKS_PLIK_CADDY_B = 1024 * 1024
# Nowe pliki z sekretami i konfiguracją programów Danaco dostają 0600.
WZORZEC_SEKRETU = re.compile(r"^/etc/danaco/|\.(env|token|key)$")


def rodzaj_pliku_krytycznego(cel: str) -> str | None:
    for rodzaj, wzorzec in KRYTYCZNE:
        if wzorzec.search(cel):
            return rodzaj
    return None


def _program(nazwa: str) -> str:
    sciezka = shutil.which(nazwa, path=os.pathsep.join(KATALOGI_PROGRAMOW) + os.pathsep + os.environ.get("PATH", ""))
    if sciezka is None:
        raise BladPliku("walidator-niedostepny", f"Nie można sprawdzić poprawności pliku: na serwerze nie ma programu {nazwa}. Zapis wstrzymano.")
    return sciezka


def _uruchom_walidator(polecenie: list[str], dozwolone_kody: tuple[int, ...] = (0,), katalog: str | None = None) -> None:
    try:
        wynik = subprocess.run(polecenie, capture_output=True, text=True, timeout=LIMIT_WALIDATORA_S, check=False, cwd=katalog,
                               stdin=subprocess.DEVNULL, errors="replace")
    except subprocess.TimeoutExpired as blad:
        raise BladPliku("walidacja-nieudana", f"Sprawdzenie programem {os.path.basename(polecenie[0])} trwało ponad {LIMIT_WALIDATORA_S} s. Zapis wstrzymano.") from blad
    if wynik.returncode not in dozwolone_kody:
        wyjscie = ((wynik.stdout or "") + (wynik.stderr or "")).strip()[-LIMIT_KOMUNIKATU_WALIDATORA:]
        raise BladPliku("walidacja-nieudana", f"Program {os.path.basename(polecenie[0])} odrzucił zmianę (kod {wynik.returncode}); plik nie został zapisany.\n{wyjscie}")


def _udostepnij_do_zapisu(korzen: str) -> None:
    """Kopia drzewa zachowuje prawa oryginału (często tylko do odczytu); w katalogu tymczasowym walidacja musi móc ją zmienić."""
    for katalog, podkatalogi, _ in os.walk(korzen):
        os.chmod(katalog, 0o700)
        for podkatalog in podkatalogi:
            if not os.path.islink(os.path.join(katalog, podkatalog)):
                os.chmod(os.path.join(katalog, podkatalog), 0o700)


def _zapisz_kopie(sciezka: str, tresc: bytes, prawa: int = 0o600) -> None:
    os.makedirs(os.path.dirname(sciezka), exist_ok=True)
    if os.path.lexists(sciezka):
        os.unlink(sciezka)
    deskryptor = os.open(sciezka, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, prawa)
    with os.fdopen(deskryptor, "wb") as plik:
        plik.write(tresc)


def _sciezka_w_katalogu_caddy(korzen: str, kandydaci: tuple[str | None, ...]) -> str:
    """Ścieżka pliku względem `korzen`: pierwsza z `kandydaci` leżąca w katalogu Caddy. Ścieżka z żądania ma pierwszeństwo przed
    rzeczywistą, bo to ją Caddyfile importuje; cel dowiązania spoza katalogu nie może wyjść poza kopię roboczą."""
    for kandydat in kandydaci:
        if kandydat and os.path.normpath(kandydat).startswith(korzen + "/"):
            return os.path.relpath(os.path.normpath(kandydat), korzen)
    raise BladPliku("walidacja-nieudana", "Nie można sprawdzić tego pliku Caddy: leży poza katalogiem konfiguracji Caddy. Zapis wstrzymano.")


def _zastap_dowiazania_w_kopii(korzen_kopii: str, korzen_oryginalu: str, wzgledna: str) -> None:
    """Dowiązanie katalogu na drodze do pliku w kopii roboczej zostaje zastąpione kopią jego celu: zapis kandydata nie może wyjść
    przez dowiązanie poza katalog tymczasowy ani zmienić pliku, na który ono wskazuje. Cel liczy się na oryginale (`korzen_oryginalu`)."""
    biezacy, oryginal = korzen_kopii, korzen_oryginalu
    for czlon in os.path.dirname(wzgledna).split(os.sep):
        if czlon in ("", "."):
            continue
        biezacy, oryginal = os.path.join(biezacy, czlon), os.path.join(oryginal, czlon)
        if os.path.islink(biezacy):
            cel = os.path.realpath(oryginal)
            os.unlink(biezacy)
            if not os.path.isdir(cel):
                raise BladPliku("walidacja-nieudana", "Nie można sprawdzić tego pliku Caddy: jego katalog jest uszkodzonym dowiązaniem. Zapis wstrzymano.")
            shutil.copytree(cel, biezacy, symlinks=True)
            _udostepnij_do_zapisu(biezacy)


def _zastap_dowiazania_plikow_w_kopii(korzen_kopii: str, korzen_oryginalu: str) -> None:
    """Dowiązania do plików w kopii roboczej zastępuje kopiami ich treści, czytanej z oryginału (dowiązanie względne w kopii wskazywałoby
    inne miejsce); inaczej walidator czytałby przez `import` prawdziwy katalog zamiast kandydata."""
    for katalog, _, pliki in os.walk(korzen_kopii):
        for plik in pliki:
            sciezka = os.path.join(katalog, plik)
            if not os.path.islink(sciezka):
                continue
            try:
                with open(os.path.join(korzen_oryginalu, os.path.relpath(sciezka, korzen_kopii)), "rb") as zrodlo:
                    tresc = zrodlo.read(MAKS_PLIK_CADDY_B + 1)
            except OSError:
                continue
            if len(tresc) <= MAKS_PLIK_CADDY_B:
                os.unlink(sciezka)
                _zapisz_kopie(sciezka, tresc, 0o644)


def _sprawdz_krytyczny(rodzaj: str, cel: str, tresc: bytes, sciezka_zadania: str | None = None) -> None:
    """Sprawdza nową treść w katalogu tymczasowym, zanim cokolwiek zostanie podmienione."""
    with tempfile.TemporaryDirectory(prefix="danaco-walidacja-") as tmp:
        nazwa = os.path.basename(cel)
        if rodzaj == "sudoers":
            kopia = os.path.join(tmp, nazwa)
            _zapisz_kopie(kopia, tresc, 0o440)
            _uruchom_walidator([_program("visudo"), "-cf", kopia])
        elif rodzaj == "sshd":
            katalog_d = "/etc/ssh/sshd_config.d"
            kopia_d = os.path.join(tmp, "sshd_config.d")
            if os.path.isdir(katalog_d):
                shutil.copytree(katalog_d, kopia_d, symlinks=True)
                _udostepnij_do_zapisu(kopia_d)
            if os.path.dirname(cel) == katalog_d:
                _zapisz_kopie(os.path.join(kopia_d, nazwa), tresc)
                with open("/etc/ssh/sshd_config", encoding="utf-8", errors="replace") as plik:
                    glowny = plik.read()
                kopia = os.path.join(tmp, "sshd_config")
                _zapisz_kopie(kopia, glowny.replace(katalog_d + "/", kopia_d + "/").encode("utf-8"))
            else:
                kopia = os.path.join(tmp, "sshd_config")
                _zapisz_kopie(kopia, tresc.replace(katalog_d.encode() + b"/", kopia_d.encode() + b"/"))
            _uruchom_walidator([_program("sshd"), "-t", "-f", kopia])
        elif rodzaj == "fstab":
            kopia = os.path.join(tmp, "fstab")
            _zapisz_kopie(kopia, tresc, 0o644)
            # Kod 64 to tylko ostrzeżenia (np. nieosiągalne źródło); błędy kończą się kodem 1.
            _uruchom_walidator([_program("findmnt"), "--verify", "--tab-file", kopia], (0, 64))
        elif rodzaj == "caddy":
            korzen = KATALOG_CADDY
            kopia_drzewa = os.path.join(tmp, "caddy")
            if os.path.isdir(korzen):
                shutil.copytree(korzen, kopia_drzewa, symlinks=True)
                _udostepnij_do_zapisu(kopia_drzewa)
            wzgledna = _sciezka_w_katalogu_caddy(korzen, (sciezka_zadania, cel))
            _zastap_dowiazania_w_kopii(kopia_drzewa, korzen, wzgledna)
            _zastap_dowiazania_plikow_w_kopii(kopia_drzewa, korzen)
            _zapisz_kopie(os.path.join(kopia_drzewa, wzgledna), tresc, 0o644)
            for katalog, _, pliki in os.walk(kopia_drzewa):
                for plik in pliki:
                    sciezka = os.path.join(katalog, plik)
                    if os.path.islink(sciezka) or os.path.getsize(sciezka) > MAKS_PLIK_CADDY_B:
                        continue
                    with open(sciezka, "rb") as p:
                        zawartosc = p.read()
                    if korzen.encode() + b"/" in zawartosc:
                        with open(sciezka, "wb") as p:
                            p.write(zawartosc.replace(korzen.encode() + b"/", kopia_drzewa.encode() + b"/"))
            _uruchom_walidator([_program("caddy"), "validate", "--config", os.path.join(kopia_drzewa, "Caddyfile")])
        elif rodzaj == "systemd":
            kopia = os.path.join(tmp, nazwa)
            _zapisz_kopie(kopia, tresc, 0o644)
            _uruchom_walidator([_program("systemd-analyze"), "verify", kopia])


def zapisz(p: str, tresc: bytes, zmieniono_ns: str | None, kosz: ZasadyKosza | None = None) -> dict[str, Any]:
    """Zapis pliku tekstowego. Istniejący plik nadpisuje tylko, gdy nie zmienił się od odczytu (`zmieniono_ns`);
    bez `zmieniono_ns` tworzy nowy plik i nie nadpisuje istniejącego. Dowiązanie zostaje, zmienia się plik docelowy.
    `zmieniono_ns` to wersja pliku (`wersja_pliku`). Plik krytyczny (sudoers, sshd, fstab, Caddy, jednostki systemd) tylko ostrzega
    w oknie zapisu (R-08, bez dodatkowego warunku w zapleczu), a przed podmianą przechodzi sprawdzenie programem narzędziowym."""
    if len(tresc) > MAKS_TEKST_B:
        raise BladPliku("za-duzy", "Tekst jest za duży (limit 2 MiB).")
    rozwiazany = os.path.realpath(p)
    with contextlib.ExitStack() as stos:
        # Katalog docelowy jest otwarty raz, bez podążania za dowiązaniami: odczyt wersji, kontrola kosza, rozpoznanie pliku
        # krytycznego i sam zapis dotyczą tego samego katalogu, więc podmiana członu ścieżki niczego nie przekieruje.
        katalog = _katalog_lub_brak(stos, os.path.dirname(rozwiazany))
        return zapisz_w_katalogu(katalog, os.path.basename(rozwiazany), p, tresc, zmieniono_ns, kosz)


def zapisz_w_katalogu(katalog: Katalog, nazwa: str, p: str, tresc: bytes, zmieniono_ns: str | None, kosz: ZasadyKosza | None = None) -> dict[str, Any]:
    """Zapis `nazwy` w już otwartym katalogu (reguły jak w `zapisz`); `p` to ścieżka z żądania, używana w komunikatach i do
    rozpoznania pliku krytycznego. Wołający, który sam otworzył katalog bez dowiązań, ma gwarancję, że zapis nie wyjdzie poza niego."""
    if len(tresc) > MAKS_TEKST_B:
        raise BladPliku("za-duzy", "Tekst jest za duży (limit 2 MiB).")
    cel = katalog.opis(nazwa)
    try:
        st: os.stat_result | None = os.stat(nazwa, dir_fd=katalog.fd, follow_symlinks=False)
    except FileNotFoundError:
        st = None
    except OSError as blad:
        raise _odmowa_systemu(blad, p) from blad
    if st is not None and stat.S_ISLNK(st.st_mode):
        raise BladPliku("plik-zmieniony", f"Ścieżka {p} zmieniła się w trakcie operacji. Spróbuj jeszcze raz.")
    if st is not None and not stat.S_ISREG(st.st_mode):
        raise BladPliku("nie-plik", f"{p} nie jest zwykłym plikiem.")
    if st is not None and zmieniono_ns is None:
        raise BladPliku("istnieje", f"{p} już istnieje.")
    if st is None and zmieniono_ns is not None:
        raise BladPliku("plik-zmieniony", f"{p} został w międzyczasie usunięty.")
    if st is not None and wersja_pliku(st) != zmieniono_ns:
        raise BladPliku("plik-zmieniony", "Plik zmienił się po otwarciu. Otwórz go ponownie, żeby nie nadpisać zmian.")
    odmow_kosza(katalog, st, kosz)
    rodzaj = rodzaj_pliku_krytycznego(cel) or rodzaj_pliku_krytycznego(p)
    if rodzaj is not None:
        _sprawdz_krytyczny(rodzaj, cel, tresc, p)
    prawa_nowego = 0o600 if WZORZEC_SEKRETU.search(cel) else 0o644
    przez_deskryptor = katalog.dostep(nazwa)
    try:
        _zapisz_obok(przez_deskryptor, _Bajty(tresc), len(tresc), st, "danaco-zapis", prawa_nowego)
        nowy = os.stat(przez_deskryptor)
    except OSError as blad:
        raise _odmowa_systemu(blad, p) from blad
    return {"sciezka": p, "zmieniono_ns": wersja_pliku(nowy), "rozmiar": nowy.st_size}


class _Bajty:
    def __init__(self, dane: bytes) -> None:
        self._dane = memoryview(dane)
        self._pozycja = 0

    def read(self, ile: int) -> bytes:
        kawalek = self._dane[self._pozycja:self._pozycja + ile]
        self._pozycja += len(kawalek)
        return bytes(kawalek)


def katalog(p: str, kosz: ZasadyKosza | None = None) -> dict[str, Any]:
    """Nowy katalog `p` (0755, właściciel jak katalog nadrzędny). Nazwa przechodzi tę samą kontrolę co nazwa pliku, więc
    za długa nazwa to `nazwa-niepoprawna`, nie błąd systemu."""
    nazwa = nazwa_pliku(os.path.basename(p))
    with contextlib.ExitStack() as stos:
        rodzic = _katalog_lub_brak(stos, os.path.dirname(p))
        odmow_kosza(rodzic, None, kosz)
        try:
            os.mkdir(nazwa, 0o755, dir_fd=rodzic.fd)
            nowy = os.open(nazwa, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=rodzic.fd)
            try:
                wlasciciel = os.fstat(rodzic.fd)
                os.fchown(nowy, wlasciciel.st_uid, wlasciciel.st_gid)
            finally:
                os.close(nowy)
        except OSError as blad:
            raise _odmowa_systemu(blad, p) from blad
    return {"sciezka": p}


def _katalog_wpisu(stos: contextlib.ExitStack, p: str) -> Katalog:
    """Katalog nadrzędny wpisu `p` do zmiany albo usunięcia; brak katalogu to brak wpisu."""
    try:
        return otworz_katalog(stos, os.path.dirname(p))
    except BladPliku as blad:
        if blad.kod in ("nie-ma", "nie-katalog"):
            raise BladPliku("nie-ma", f"Nie ma {p}.") from blad
        raise


def zmien_nazwe(p: str, nowa: str, kosz: ZasadyKosza | None = None) -> dict[str, Any]:
    nowa_nazwa = nazwa_pliku(nowa)
    with contextlib.ExitStack() as stos:
        rodzic = _katalog_wpisu(stos, p)
        nazwa = os.path.basename(p)
        st = wpis_katalogu(rodzic, nazwa)
        odmow_kosza(rodzic, st, kosz)
        if st is None:
            raise BladPliku("nie-ma", f"Nie ma {p}.")
        cel = os.path.join(os.path.dirname(p), nowa_nazwa)
        if os.path.lexists(rodzic.dostep(nowa_nazwa)):
            raise BladPliku("istnieje", f"{cel} już istnieje.")
        try:
            przemianuj_bez_nadpisania(rodzic.dostep(nazwa), rodzic.dostep(nowa_nazwa))
        except FileExistsError as blad:
            raise BladPliku("istnieje", f"{cel} już istnieje.") from blad
        except OSError as blad:
            raise _odmowa_systemu(blad, p) from blad
    return {"sciezka": cel}


def przemianuj_bez_nadpisania(zrodlo: str, cel: str) -> None:
    """Przemianowanie, które nie nadpisze istniejącego celu nawet wtedy, gdy ktoś utworzy go tuż przed nami. Ścieżki przez
    deskryptor (`Katalog.dostep`) wskazują dokładnie otwarte katalogi."""
    funkcja = getattr(ctypes.CDLL(None, use_errno=True), "renameat2", None)
    if funkcja is not None:
        if funkcja(AT_FDCWD, os.fsencode(zrodlo), AT_FDCWD, os.fsencode(cel), RENAME_NOREPLACE) == 0:
            return
        numer = ctypes.get_errno()
        if numer not in (errno.EINVAL, errno.ENOSYS):
            raise OSError(numer, os.strerror(numer), cel)
    if os.path.lexists(cel):
        raise FileExistsError(errno.EEXIST, os.strerror(errno.EEXIST), cel)
    os.rename(zrodlo, cel)


def usun_trwale(katalog: Katalog, nazwa: str | list[str], *, wymus: bool = False, limit_s: float = LIMIT_USUWANIA_S) -> subprocess.CompletedProcess[bytes]:
    """`rm -r` wpisu (lub wpisów) z otwartego katalogu: rm pracuje w nim i dostaje same nazwy. `wymus` dodaje `-f`."""
    nazwy = [nazwa] if isinstance(nazwa, str) else nazwa
    return subprocess.run(["/usr/bin/rm", "-rf" if wymus else "-r", "--", *nazwy], cwd=katalog.dostep(), capture_output=True, timeout=limit_s,
                          check=False, stdin=subprocess.DEVNULL)


def _id_montowania(fd: int) -> str | None:
    try:
        with open(f"/proc/self/fdinfo/{fd}", encoding="ascii") as plik:
            for wiersz in plik:
                if wiersz.startswith("mnt_id:"):
                    return wiersz.split(":", 1)[1].strip()
    except OSError:
        return None
    return None


def _punkt_montowania(katalog: Katalog, nazwa: str) -> bool:
    try:
        wpis = os.open(nazwa, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=katalog.fd)
    except OSError:
        return False
    try:
        return _id_montowania(wpis) != _id_montowania(katalog.fd)
    finally:
        os.close(wpis)


def _uruchom_nakladke(kosz: ZasadyKosza, sciezka: str) -> subprocess.CompletedProcess[bytes]:
    try:
        return subprocess.run([str(kosz.program), "-r", "--", sciezka], capture_output=True, timeout=LIMIT_USUWANIA_S, check=False, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as blad:
        raise BladPliku("usuwanie-nieudane", f"Nie udało się usunąć {sciezka}.") from blad


def _odmowa_nieudanego(wynik: subprocess.CompletedProcess[bytes], p: str) -> BladPliku:
    opis = wynik.stderr.decode("utf-8", "replace").strip().splitlines()
    return BladPliku("usuwanie-nieudane", (opis[-1] if opis else f"Nie udało się usunąć {p}.")[:300])


def _do_kosza_przez_probke(katalog: Katalog, nazwa: str, st: os.stat_result, kosz: ZasadyKosza, p: str) -> bool:
    """Do kosza przez deskryptory, gdy ścieżkę katalogu może podmienić inne konto. Nakładka dostaje pusty katalog-próbkę utworzony
    obok wpisu (o miejscu w koszu decyduje nadal ona), a otwarty deskryptor próbki pokazuje, dokąd trafiła; wpis idzie tam przez
    `renameat2` z otwartego katalogu. False: nakładka nie przeniosła próbki przemianowaniem (kosz na innym dysku albo wyjątek), więc wpis zostaje."""
    if kosz.korzenie_kosza and os.fstat(katalog.fd).st_dev not in {urzadzenie for urzadzenie, _ in kosz.korzenie_kosza}:
        return False
    # Na innym montowaniu niż kosz nakładka skopiowałaby próbkę (EXDEV) i zostawiła ją w koszu: wtedy bez próbki.
    if kosz.katalogi_koszy and (os.fstat(katalog.fd).st_dev, _id_montowania(katalog.fd)) not in _montowania_koszy(kosz):
        return False
    if _punkt_montowania(katalog, nazwa):
        raise BladPliku("usuwanie-nieudane", f"Nie można usunąć {p}: to punkt montowania.")
    probka = PRZEDROSTEK_PROBKI_KOSZA + secrets.token_hex(8)
    with contextlib.ExitStack() as stos:
        try:
            os.mkdir(probka, 0o700, dir_fd=katalog.fd)
        except OSError as blad:
            raise _odmowa_systemu(blad, p) from blad
        try:
            probka_fd = os.open(probka, FLAGI_KATALOGU, dir_fd=katalog.fd)
        except OSError as blad:
            with contextlib.suppress(OSError):
                os.rmdir(probka, dir_fd=katalog.fd)
            raise _odmowa_systemu(blad, p) from blad
        stos.callback(os.close, probka_fd)
        # Także po nieudanej albo przerwanej nakładce: próbka nie zostaje ani obok wpisu, ani w koszu.
        stos.callback(_usun_probke, probka_fd)
        wynik = _uruchom_nakladke(kosz, katalog.opis(probka))
        polozenie = os.readlink(f"/proc/{os.getpid()}/fd/{probka_fd}")
        if polozenie.endswith(SUFIKS_USUNIETEGO):
            if wynik.returncode != 0:
                raise _odmowa_nieudanego(wynik, p)
            return False
        cel_fd = os.open("..", FLAGI_KATALOGU, dir_fd=probka_fd)
        stos.callback(os.close, cel_fd)
        cel = Katalog(cel_fd, os.path.dirname(polozenie))
        nazwa_probki = os.path.basename(polozenie)
        # Próbki nie przeniesie nikt poza nakładką (należy do roota, a do innego katalogu przenosi się katalog tylko z prawem zapisu
        # do niego), ale konto z zapisem do katalogu wpisu może ją przemianować w miejscu: wtedy nie wiadomo, gdzie jest kosz.
        if (os.path.samestat(os.fstat(cel_fd), os.fstat(katalog.fd)) or nazwa_probki.count(probka) != 1
                or (kosz.korzenie_kosza and not w_poddrzewie(cel_fd, None, kosz.korzenie_kosza))):
            raise _odmowa_nieudanego(wynik, p) if wynik.returncode != 0 else BladPliku("usuwanie-nieudane", f"Nie udało się usunąć {p}.")
        przed, _, po = nazwa_probki.partition(probka)
        nazwa_w_koszu = przed + nazwa + po
        try:
            if not os.path.samestat(os.stat(nazwa, dir_fd=katalog.fd, follow_symlinks=False), st):
                raise BladPliku("plik-zmieniony", f"{p} zmienił się w trakcie operacji. Spróbuj jeszcze raz.")
            przemianuj_bez_nadpisania(katalog.dostep(nazwa), cel.dostep(nazwa_w_koszu))
        except FileNotFoundError as blad:
            raise BladPliku("plik-zmieniony", f"{p} zmienił się w trakcie operacji. Spróbuj jeszcze raz.") from blad
        except OSError as blad:
            raise BladPliku("usuwanie-nieudane", f"Nie udało się przenieść {p} do kosza: {blad.strerror or blad}.") from blad
        if not os.path.samestat(os.stat(nazwa_w_koszu, dir_fd=cel_fd, follow_symlinks=False), st):
            przemianuj_bez_nadpisania(cel.dostep(nazwa_w_koszu), katalog.dostep(nazwa))
            raise BladPliku("plik-zmieniony", f"{p} zmienił się w trakcie operacji. Spróbuj jeszcze raz.")
    return True


def _montowania_koszy(kosz: ZasadyKosza) -> set[tuple[int, str | None]]:
    wynik = set()
    for sciezka in kosz.katalogi_koszy:
        try:
            fd = os.open(sciezka, os.O_PATH | os.O_DIRECTORY | os.O_CLOEXEC)
        except OSError:
            continue
        try:
            wynik.add((os.fstat(fd).st_dev, _id_montowania(fd)))
        finally:
            os.close(fd)
    return wynik


def _usun_probke(probka_fd: int) -> None:
    """Pusta próbka usuwana tam, gdzie jest teraz (obok wpisu albo w koszu); próbka już usunięta albo niepusta zostaje."""
    with contextlib.suppress(OSError):
        polozenie = os.readlink(f"/proc/{os.getpid()}/fd/{probka_fd}")
        if polozenie.endswith(SUFIKS_USUNIETEGO):
            return
        rodzic = os.open("..", FLAGI_KATALOGU, dir_fd=probka_fd)
        try:
            nazwa = os.path.basename(polozenie)
            if os.path.samestat(os.stat(nazwa, dir_fd=rodzic, follow_symlinks=False), os.fstat(probka_fd)):
                os.rmdir(nazwa, dir_fd=rodzic)
        finally:
            os.close(rodzic)


def usun_wpis(katalog: Katalog, nazwa: str, kosz: ZasadyKosza, *, trwale: bool = False, sciezka: str | None = None) -> dict[str, Any]:
    """Usunięcie wpisu `nazwa` z otwartego katalogu: do kosza według reguł nakładki rm serwera (`ZasadyKosza`), a gdy wpis nie trafi
    do kosza, bez `trwale` odmowa `bez-kosza` (strona pyta wtedy osobno o trwałe usunięcie). Ścieżkę tekstową dostaje nakładka tylko
    wtedy, gdy nikt poza rootem nie może podmienić żadnego jej członu — także samego wpisu w jego katalogu (`nazwy_zmienia_tylko_zaufany`);
    inaczej do kosza trafia próbka (`_do_kosza_przez_probke`). `sciezka`
    to ścieżka z żądania: tuż przed usunięciem sprawdzam, że nadal wskazuje ten sam wpis. Katalog pod innym montowaniem tego samego dysku
    co kosz (alias `/danaco`) jest otwierany przez montowanie kosza, a nakładka zapisuje w koszu ścieżkę rzeczywistą."""
    p = sciezka or katalog.opis(nazwa)
    st = wpis_katalogu(katalog, nazwa)
    odmow_kosza(katalog, st, kosz)
    if st is None:
        raise BladPliku("nie-ma", f"Nie ma {p}.")
    # Serwer bez nakładki kosza (np. dodany przyciskiem „Dodaj serwer”): usuwanie tylko trwałe, po osobnym potwierdzeniu.
    ma_kosz = kosz.program is not None and os.access(kosz.program, os.X_OK)
    with contextlib.ExitStack() as stos:
        if ma_kosz and kosz.katalogi_koszy:
            # Import w chwili użycia: kosz_wpisy importuje ten moduł, a przeliczanie ścieżek między montowaniami jest tam.
            from . import kosz_wpisy
            katalog = kosz_wpisy.katalog_przez_montowanie_kosza(stos, katalog, kosz.katalogi_koszy) or katalog
        return _usun_z_katalogu(katalog, nazwa, st, kosz, ma_kosz, trwale, sciezka, p)


def _usun_z_katalogu(katalog: Katalog, nazwa: str, st: os.stat_result, kosz: ZasadyKosza, ma_kosz: bool, trwale: bool, sciezka: str | None,
                     p: str) -> dict[str, Any]:
    rzeczywista = katalog.opis(nazwa)
    do_kosza = ma_kosz and kosz.do_kosza(rzeczywista)
    if not do_kosza and not trwale:
        powod = "na tym serwerze nie ma kosza" if not ma_kosz else "nie trafi do kosza na tym serwerze"
        raise BladPliku("bez-kosza", f"{p}: {powod} — usunięcie byłoby trwałe.")
    try:
        ten_sam_wpis = os.path.samestat(os.lstat(sciezka) if sciezka is not None else os.stat(nazwa, dir_fd=katalog.fd, follow_symlinks=False), st)
    except OSError:
        ten_sam_wpis = False
    if not ten_sam_wpis:
        raise BladPliku("plik-zmieniony", f"{p} zmienił się w trakcie operacji. Spróbuj jeszcze raz.")
    if do_kosza and nazwy_zmienia_tylko_zaufany(katalog, st):
        wynik = _uruchom_nakladke(kosz, rzeczywista)
    elif do_kosza and _do_kosza_przez_probke(katalog, nazwa, st, kosz, p):
        return {"sciezka": p, "kosz": True}
    elif do_kosza and not trwale:
        raise BladPliku("bez-kosza", f"{p}: nie trafi bezpiecznie do kosza na tym serwerze (innym kontom wolno zmieniać jego katalog) — usunięcie byłoby trwałe.")
    else:
        do_kosza = False
        try:
            wynik = usun_trwale(katalog, nazwa)
        except (OSError, subprocess.TimeoutExpired) as blad:
            raise BladPliku("usuwanie-nieudane", f"Nie udało się usunąć {p}.") from blad
    if wynik.returncode != 0 or os.path.lexists(katalog.dostep(nazwa)):
        raise _odmowa_nieudanego(wynik, p)
    return {"sciezka": p, "kosz": do_kosza}


def usun(p: str, kosz: ZasadyKosza, trwale: bool = False) -> dict[str, Any]:
    """`usun_wpis` dla ścieżki z żądania (katalog nadrzędny otwierany przez `otworz_katalog`)."""
    with contextlib.ExitStack() as stos:
        return usun_wpis(_katalog_wpisu(stos, p), os.path.basename(p), kosz, trwale=trwale, sciezka=p)


def szukaj(p: str, wzor: Any) -> dict[str, Any]:
    """Pliki i katalogi pod `p`, których nazwa zawiera `wzor` (bez rozróżniania wielkości liter)."""
    if not isinstance(wzor, str) or not wzor.strip() or len(wzor) > 200:
        raise BladPliku("dane-niepoprawne", "Wpisz, czego szukać.")
    if not os.path.isdir(p):
        raise BladPliku("nie-katalog", f"{p} nie jest katalogiem.")
    szukane = wzor.strip().casefold()
    termin = time.monotonic() + LIMIT_SZUKANIA_S
    wyniki: list[dict[str, Any]] = []
    przerwane = False
    for katalog, podkatalogi, pliki in os.walk(p, onerror=lambda _blad: None):
        podkatalogi[:] = [d for d in podkatalogi if os.path.join(katalog, d) not in POMIJANE_PRZY_SZUKANIU]
        for nazwa in podkatalogi + pliki:
            if szukane in nazwa.casefold():
                try:
                    wpis = _wpis(katalog, nazwa)
                except OSError:
                    continue
                wpis["sciezka"] = os.path.join(katalog, nazwa)
                _oczysc_wpis(wpis)
                wyniki.append(wpis)
        if len(wyniki) >= MAKS_WYNIKOW_SZUKANIA or time.monotonic() > termin:
            przerwane = True
            break
    return {"sciezka": p, "wzor": wzor.strip(), "wyniki": wyniki[:MAKS_WYNIKOW_SZUKANIA], "przerwane": przerwane}


def pobierz(p: str, wyjscie: BinaryIO, podglad: bool = False) -> None:
    _plik_zwykly(p)
    typ = mimetypes.guess_type(p)[0]
    if podglad and typ not in TYPY_PODGLADU:
        raise BladPliku("podglad-niedostepny", "Tego pliku nie da się pokazać na stronie. Możesz go pobrać.")
    try:
        plik, st = otworz_zwykly(p)
        with plik:
            # Rozmiar z otwartego pliku i dokładnie tyle bajtów: plik rosnący w trakcie (np. dziennik) nie rozjedzie się
            # z nagłówkiem Content-Length.
            rozmiar = st.st_size
            naglowek = {"nazwa": czytelny_tekst(os.path.basename(p)), "rozmiar": rozmiar, "typ": typ if podglad else None}
            wyjscie.write(json.dumps(naglowek, ensure_ascii=False).encode() + b"\n")
            pozostalo = rozmiar
            while pozostalo > 0 and (kawalek := plik.read(min(KAWALEK_B, pozostalo))):
                wyjscie.write(kawalek)
                pozostalo -= len(kawalek)
    except OSError as blad:
        raise _odmowa_systemu(blad, p) from blad


def _stat_wpisu(katalog: Katalog, nazwa: str, opis: str) -> os.stat_result | None:
    try:
        return os.stat(nazwa, dir_fd=katalog.fd, follow_symlinks=False)
    except FileNotFoundError:
        return None
    except OSError as blad:
        raise _odmowa_systemu(blad, opis) from blad


def _wczytaj_cala_tresc(wejscie: BinaryIO, rozmiar: int) -> bytes:
    """Dokładnie `rozmiar` bajtów z wejścia (do sprawdzenia przed zapisem); krótsze wejście to `przerwane`."""
    czesci: list[bytes] = []
    pozostalo = rozmiar
    while pozostalo > 0:
        kawalek = wejscie.read(min(KAWALEK_B, pozostalo))
        if not kawalek:
            raise BladPliku("przerwane", "Przesyłanie zostało przerwane.")
        czesci.append(kawalek)
        pozostalo -= len(kawalek)
    return b"".join(czesci)


def wyslij(katalog_docelowy: str, nazwa: str, rozmiar: Any, nadpisz: bool, wejscie: BinaryIO, kosz: ZasadyKosza | None = None) -> dict[str, Any]:
    """Zapis pliku przysłanego z przeglądarki do `katalog_docelowy` (bez `nadpisz` istniejący plik to `istnieje`). Plik krytyczny
    (sudoers, sshd, fstab, Caddy, jednostki systemd) przechodzi to samo sprawdzenie programem narzędziowym co zapis z edytora,
    więc jego treść jest najpierw buforowana w całości (do `MAKS_TEKST_B`); większy plik krytyczny nie jest przyjmowany."""
    if not isinstance(rozmiar, int) or rozmiar < 0:
        raise BladPliku("dane-niepoprawne", "Niepoprawny rozmiar pliku.")
    with contextlib.ExitStack() as stos:
        docelowy = _katalog_lub_brak(stos, katalog_docelowy)
        odmow_kosza(docelowy, None, kosz)
        nazwa_celu = nazwa_pliku(nazwa)
        cel = os.path.join(katalog_docelowy, nazwa_celu)
        st = _stat_wpisu(docelowy, nazwa_celu, cel)
        katalog_zapisu, nazwa_zapisu = docelowy, nazwa_celu
        if st is not None:
            if not nadpisz:
                raise BladPliku("istnieje", f"{cel} już istnieje.")
            if stat.S_ISLNK(st.st_mode):
                # Nadpisywany jest plik, na który wskazuje dowiązanie: jego katalog też jest otwierany raz, bez podążania za dowiązaniami.
                rzeczywisty = os.path.realpath(docelowy.dostep(nazwa_celu))
                katalog_zapisu, nazwa_zapisu = _katalog_lub_brak(stos, os.path.dirname(rzeczywisty)), os.path.basename(rzeczywisty)
                st = _stat_wpisu(katalog_zapisu, nazwa_zapisu, cel)
            if st is None or not stat.S_ISREG(st.st_mode):
                raise BladPliku("nie-plik", f"{cel} nie jest zwykłym plikiem.")
            odmow_kosza(katalog_zapisu, st, kosz)
        cel_rzeczywisty = katalog_zapisu.opis(nazwa_zapisu)
        zrodlo: BinaryIO = wejscie
        rodzaj = rodzaj_pliku_krytycznego(cel_rzeczywisty) or rodzaj_pliku_krytycznego(cel)
        if rodzaj is not None:
            if rozmiar > MAKS_TEKST_B:
                raise BladPliku("za-duzy", f"{cel} to plik krytyczny dla serwera, a jest większy niż {MAKS_TEKST_B // (1024 * 1024)} MiB, więc nie da się "
                                "go sprawdzić przed podmianą. Wysyłanie wstrzymano; zmień ten plik w terminalu.")
            tresc = _wczytaj_cala_tresc(wejscie, rozmiar)
            _sprawdz_krytyczny(rodzaj, cel_rzeczywisty, tresc, cel)
            zrodlo = _Bajty(tresc)
        prawa_nowego = 0o600 if WZORZEC_SEKRETU.search(cel_rzeczywisty) or WZORZEC_SEKRETU.search(cel) else 0o644
        try:
            _zapisz_obok(katalog_zapisu.dostep(nazwa_zapisu), zrodlo, rozmiar, st, "danaco-wysylanie", prawa_nowego)
        except OSError as blad:
            raise _odmowa_systemu(blad, cel) from blad
    return {"sciezka": cel, "rozmiar": rozmiar}


def wykonaj(operacja: str, parametry: Any, kosz: ZasadyKosza, wejscie: BinaryIO, wyjscie: BinaryIO) -> dict[str, Any] | None:
    """Jedna operacja z wiersza poleceń; `None` oznacza, że wynik (pobranie) poszedł już na `wyjscie`."""
    if not isinstance(parametry, dict):
        raise BladPliku("dane-niepoprawne", "Niepoprawne parametry.")
    if operacja == "wyslij":
        return wyslij(sciezka(parametry.get("katalog")), parametry.get("nazwa"), parametry.get("rozmiar"),
                      parametry.get("nadpisz") is True, wejscie, kosz)
    p = sciezka(parametry.get("sciezka"))
    if operacja == "lista":
        return lista(p, kosz)
    if operacja == "tekst":
        return tekst(p)
    if operacja == "zapisz":
        zmieniono = parametry.get("zmieniono_ns")
        if zmieniono is not None and not (isinstance(zmieniono, str) and WZORZEC_WERSJI.match(zmieniono)):
            raise BladPliku("dane-niepoprawne", "Niepoprawna wersja pliku.")
        return zapisz(p, wejscie.read(MAKS_TEKST_B + 1), zmieniono, kosz)
    if operacja == "katalog":
        return katalog(p, kosz)
    if operacja == "nazwa":
        return zmien_nazwe(p, parametry.get("nowa"), kosz)
    if operacja == "usun":
        return usun(p, kosz, parametry.get("trwale") is True)
    if operacja == "pobierz":
        pobierz(p, wyjscie, parametry.get("podglad") is True)
        return None
    if operacja == "szukaj":
        return szukaj(p, parametry.get("wzor"))
    raise BladPliku("operacja-nieznana", f"Nieznana operacja: {operacja}.")


def main(operacja: str, parametry_json: str, kosz: ZasadyKosza, wykonawca: Callable[..., dict[str, Any] | None] = wykonaj) -> int:
    """`wykonawca` ma sygnaturę `wykonaj`; moduł kosz_wpisy podstawia własny, który obsługuje operacje kosza i pilnuje, żeby
    kosz był tylko do odczytu."""
    try:
        try:
            parametry = json.loads(parametry_json)
        except ValueError as blad:
            raise BladPliku("dane-niepoprawne", "Parametry nie są poprawnym JSON.") from blad
        wynik = wykonawca(operacja, parametry, kosz, sys.stdin.buffer, sys.stdout.buffer)
    except BladPliku as odmowa:
        sys.stderr.buffer.write(zakoduj_json({"kod": odmowa.kod, "komunikat": odmowa.komunikat}))
        return KOD_ODMOWY
    if wynik is not None:
        sys.stdout.buffer.write(zakoduj_json(wynik))
    sys.stdout.buffer.flush()
    return 0
