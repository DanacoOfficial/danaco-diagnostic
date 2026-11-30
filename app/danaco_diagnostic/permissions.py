# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Uprawnienia plików i katalogów w eksploratorze: właściciel, grupa, prawa, ACL, także dla zawartości katalogu.

Operacje `uprawnienia-odczyt`, `uprawnienia-podglad` i `uprawnienia-ustaw` idą tym samym torem co reszta eksploratora
(`danaco-diagnostic pliki …` jako root, na drugim serwerze przez SSH). Drzewa danych (projekty, chmura, katalogi kont, /home,
/srv, /tmp, /var/www) są zwykłym miejscem pracy; zmiana poza nimi (system, klucze SSH, kosze, katalog usługi diagnostyki) nie jest
blokowana: zaplecze zwraca ostrzeżenia ze skutkami (`ostrzezenia`), a strona pokazuje je w oknie podglądu przed zatwierdzeniem
(decyzja właściciela: ostrzeżenie zamiast odmowy). Odmawiają tylko względy integralności: ścieżka jest otwierana składnik po
składniku bez podążania za dowiązaniami (dowiązanie w drodze lub na końcu to odmowa), plik z kilkoma nazwami i plik specjalny nie
są zmieniane, a zmiany idą na deskryptorach, więc podmiana pliku w trakcie pracy niczego nie przekieruje. Rekurencja nie wchodzi
w dowiązania ani na inne systemy plików; wewnątrz drzew danych pomija ukryte klucze SSH, kosze i katalog usługi (liczy je jako
pominięte), a gdy sam cel leży poza drzewami danych, obejmuje całą zawartość, bo właściciel potwierdził ostrzeżenie.
"""

import contextlib
import errno
import grp
import json
import os
import pwd
import re
import secrets
import socket
import stat
import time
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, BinaryIO, Callable

from . import acl_posix, explorer as eksplorator
from .acl_posix import Acl, AclNieobslugiwane
from .explorer import BladPliku

MAKS_SCIEZEK = 200
MAKS_OPERACJI_ACL = 50
MAKS_WPISOW_DRZEWA = 300_000
MAKS_GLEBOKOSC = 64
MAKS_BLEDOW = 20
MAKS_PRZYKLADOW_UWAG = 5
WZOR_ID_OPERACJI = re.compile(r"^[0-9a-f]{8,32}$")
LIMIT_PODGLADU_S = 100.0
LIMIT_ZMIANY_S = 900.0
ZAPAS_PODGLADU = 1.25
MIN_UID = 1000
NIEUZYWANY_ID = 65534
SPECJALNE = 0o7000
BIT_SETGID = 0o2000
BITY_WYKONANIA_JAKO_WLASCICIEL = 0o6000
OPERACJE = ("uprawnienia-odczyt", "uprawnienia-podglad", "uprawnienia-ustaw")
DRZEWA_DANACO = frozenset({"danaco-projects", "danaco-cloud", "danaco-users"})
KONTO_ZABRONIONE = frozenset({"klucze", "sekrety", "secrets", "claude.md"})
WZOR_PROJEKTU = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
# Wykaz kont i grup z danaco-config (kolumny: serwer, nazwa, uid, gid, grupy, opis, rodzaj, opcje). Konto rodzaju `program` to konto
# techniczne usług i danych programów (podział kont Danaco Official 19.10.2026, np. danaco-nexus), a nie konto użytkownika (asystent,
# sesje, np. danaco-nexus-agent): konta techniczne i ich grupy główne nie trafiają na listy zalecane okna uprawnień.
WYKAZ_KONT = Path("/") / socket.gethostname().split(".")[0] / "danaco-config" / "danaco-users-config" / "accounts.tsv"
RODZAJ_KONTA_TECHNICZNEGO = "program"
PREFIKS_DANACO = "danaco-"
GRUPY_UPRZYWILEJOWANE = frozenset({"sudo", "adm", "docker", "shadow", "disk", "lxd", "staff", "wheel", "kmem", "tty", "video", "input", "render", "kvm",
                                   "sgx", "clock", "crontab", "systemd-journal", "systemd-network", "systemd-resolve", "polkitd", "messagebus"})
KATALOGI_ZABRONIONE = frozenset({".ssh", ".danaco-kosz"})
PREFIKS_KLUCZY_SSH = "authorized_keys"
WZOR_PRAW = re.compile(r"^[0-7]{3}$")
OPIS_PRAW = "rwx"


@dataclass(frozen=True)
class Zasady:
    """`wylaczone`: katalog usługi diagnostyki, `kosze`: katalogi koszy (zmiana w nich dostaje ostrzeżenie, a w rekurencji po drzewie
    danych są pomijane); `dziennik_cofania`: katalog plików z listą zmienionych wpisów i ich stanem przed zmianą (None = bez dziennika,
    tylko testy)."""

    wylaczone: tuple[str, ...] = ()
    kosze: tuple[str, ...] = ()
    dziennik_cofania: str | None = None

    @classmethod
    def z_ustawien(cls, ustawienia: Any) -> "Zasady":
        from .trash_entries import znajdz_korzenie

        kosze = {str(ustawienia.kosz).rstrip("/")} | {k.sciezka.rstrip("/") for k in znajdz_korzenie(ustawienia.kosz)}
        wyjscie = str(ustawienia.wyjscie).rstrip("/")
        logi = str(ustawienia.katalog_logow).rstrip("/")
        # Dziennik akcji poza katalogiem programu (układ danaco-services) też jest częścią usługi diagnostyki.
        wylaczone = (wyjscie,) if logi.startswith(wyjscie + "/") else (wyjscie, logi)
        return cls(wylaczone=wylaczone, kosze=tuple(sorted(kosze)), dziennik_cofania=logi)

    def zabroniona_w_drzewie(self, nazwa: str, pelna: str) -> bool:
        """Wpis, który rekurencja po drzewie danych pomija: to, o czym zasady ostrzegają dla celu (ukryte wpisy kont, klucze SSH, kosze, katalog usługi)."""
        return ostrzezenie_skladnikow([c for c in pelna.split("/") if c]) is not None or self._w_wylaczonych(pelna)

    def _w_wylaczonych(self, p: str) -> bool:
        rzeczywista = os.path.join(os.path.realpath(os.path.dirname(p)), os.path.basename(p))
        return any(s == k or s.startswith(k + "/") for s in (p, rzeczywista) for k in (*self.wylaczone, *self.kosze) if k)

    def tozsamosci_wylaczonych(self) -> frozenset[eksplorator.Tozsamosc]:
        """Tożsamości katalogów z `wylaczone` i `kosze`: ten sam katalog bywa dostępny pod kilkoma ścieżkami."""
        wynik = set()
        for katalog in (*self.wylaczone, *self.kosze):
            for baza in {katalog, os.path.realpath(katalog)} if katalog else ():
                try:
                    wynik.add(eksplorator.tozsamosc(os.stat(baza)))
                except OSError:
                    continue
        return frozenset(wynik)

    def ostrzezenie_obiektu(self, rodzic_fd: int, st: os.stat_result) -> str | None:
        """Ostrzeżenie dla wpisu `st` w otwartym katalogu `rodzic_fd`, ustalone po obiekcie, a nie po ścieżce (alias katalogu
        chronionego, np. montowanie wiązane, dostaje to samo ostrzeżenie co jego główna ścieżka)."""
        if eksplorator.obiekt_krytyczny(rodzic_fd, st):
            return OSTRZEZENIE_KATALOG_SERWERA
        if eksplorator.w_poddrzewie(rodzic_fd, st, self.tozsamosci_wylaczonych()):
            return OSTRZEZENIE_KOSZ_USLUGA
        return None


OSTRZEZENIE_KATALOG_GLOWNY = "To katalog główny systemu: zmiana jego praw albo właściciela, zwłaszcza z zawartością, może uniemożliwić start serwera i pracę usług."
OSTRZEZENIE_SYSTEM = ("To plik lub katalog systemu (poza drzewami danych: projektami, chmurą, katalogami kont, /home, /srv, /tmp i /var/www): błędne prawa "
                      "albo właściciel mogą uszkodzić system, zatrzymać usługi albo odciąć dostęp do serwera.")
OSTRZEZENIE_KORZEN_DRZEWA = ("To katalog główny drzewa danych albo katalog konta: zmiana jego praw, zwłaszcza z zawartością, dotknie wszystkich projektów "
                             "w środku i może odciąć konta od ich plików.")
OSTRZEZENIE_KLUCZE_KOSZ = ("To klucze SSH albo kosz: zbyt otwarte prawa kluczy powodują, że sshd odrzuca logowanie kluczem, a zła zmiana w koszu "
                           "może zepsuć przywracanie i czyszczenie.")
OSTRZEZENIE_UKRYTY_WPIS_KONTA = "To ukryty wpis konta (konfiguracja, klucze, sekrety): zmiana jego praw może zepsuć programy konta albo ujawnić sekrety."
OSTRZEZENIE_WPIS_KONTA = "To wpis konta (konfiguracja, sekrety, instrukcja): zmiana jego praw może zepsuć programy konta albo ujawnić sekrety."
OSTRZEZENIE_TMP = "To wpis systemowy /tmp (gniazda i dane prywatne usług): zmiana jego praw może przerwać pracę usług."
OSTRZEZENIE_CERTYFIKATY = "To katalog certyfikatów serwera WWW: zmiana jego praw może zatrzymać odnawianie certyfikatów i pracę stron."
OSTRZEZENIE_KOSZ_USLUGA = "To kosz albo katalog usługi diagnostyki: zmiana jego praw może zatrzymać tę stronę albo zepsuć kosz serwera."
OSTRZEZENIE_KATALOG_SERWERA = "To katalog główny serwera albo usług Danaco: zmiana jego praw, zwłaszcza z zawartością, może zatrzymać usługi serwera."


def _norm(nazwa: str) -> str:
    """Postać do porównań z listami zakazów: NFC, bez wielkości liter, bez końcowych kropek i spacji."""
    return unicodedata.normalize("NFC", nazwa).casefold().rstrip(". ")


def _podzial(czesci: list[str]) -> tuple[str, list[str]] | None:
    """(drzewo, składniki poniżej jego korzenia) albo None, gdy ścieżka leży poza drzewami danych."""
    c = list(czesci)
    if c[0] not in DRZEWA_DANACO and c[0].startswith(PREFIKS_DANACO) and len(c) > 1 and c[1] in DRZEWA_DANACO:
        c = c[1:]
    if c[0] in DRZEWA_DANACO or c[0] in ("home", "srv", "tmp"):
        return c[0], c[1:]
    if c[0] == "var" and len(c) > 1 and c[1] == "www":
        return "www", c[2:]
    return None


def ostrzezenie_skladnikow(czesci: list[str]) -> str | None:
    """Ostrzeżenie o skutkach zmiany praw po polsku albo None. Reguły wyłącznie na składnikach ścieżki, bez dostępu do dysku. W katalogu
    konta (`danaco-users/<konto>`, `/home/<konto>`) zwykłym miejscem pracy są katalogi projektów i `sessions`: wpis z kropką na
    dowolnej głębokości, `klucze`, `sekrety` i `CLAUDE.md` dostają ostrzeżenie."""
    if not czesci:
        return OSTRZEZENIE_KATALOG_GLOWNY
    podzial = _podzial(czesci)
    if podzial is None:
        return OSTRZEZENIE_SYSTEM
    drzewo, reszta = podzial
    konto = drzewo in ("danaco-users", "home")
    if len(reszta) < (2 if konto else 1):
        return OSTRZEZENIE_KORZEN_DRZEWA
    if any(_norm(c) in KATALOGI_ZABRONIONE or _norm(c).startswith(PREFIKS_KLUCZY_SSH) for c in czesci):
        return OSTRZEZENIE_KLUCZE_KOSZ
    if konto:
        pod = reszta[1:]
        if any(c.startswith(".") for c in pod):
            return OSTRZEZENIE_UKRYTY_WPIS_KONTA
        if (drzewo == "home" or reszta[0] != "sessions") and (_norm(pod[0]) in KONTO_ZABRONIONE or not WZOR_PROJEKTU.match(pod[0])):
            return OSTRZEZENIE_WPIS_KONTA
    if drzewo == "tmp" and (reszta[0].startswith(".") or any(c.startswith("systemd-private-") for c in reszta)):
        return OSTRZEZENIE_TMP
    if drzewo == "www" and reszta[0] == "acme":
        return OSTRZEZENIE_CERTYFIKATY
    return None


def ostrzezenia_polityki(p: str, zasady: Zasady) -> list[str]:
    """Ostrzeżenia dla ścieżki z żądania (najwyżej jedno: najważniejsze). Nie dotyka dysku (poza rozwinięciem katalogu nadrzędnego)."""
    if (tekst := ostrzezenie_skladnikow([c for c in p.split("/") if c])) is not None:
        return [tekst]
    if zasady._w_wylaczonych(p):
        return [OSTRZEZENIE_KOSZ_USLUGA]
    if eksplorator.sciezka_krytyczna(p):
        return [OSTRZEZENIE_KATALOG_SERWERA]
    return []


def konta_techniczne(wykaz: Path | None = None, serwer: str | None = None) -> frozenset[str]:
    """Konta techniczne tego serwera z wykazu kont danaco-config: wiersze rodzaju `program`, których kolumna serwera to katalog serwera
    bez przedrostka `danaco-` (`server`, `nexus`). Wykaz nieczytelny (brak pliku, brak praw) nie wyłącza z list żadnego konta."""
    katalog = (serwer or socket.gethostname().split(".")[0]).removeprefix(PREFIKS_DANACO)
    try:
        tekst = (wykaz or WYKAZ_KONT).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return frozenset()
    wynik = set()
    for wiersz in tekst.splitlines():
        pola = [p.strip() for p in wiersz.split("\t")]
        if not wiersz.startswith("#") and len(pola) >= 7 and pola[0] == katalog and pola[6] == RODZAJ_KONTA_TECHNICZNEGO and pola[1]:
            wynik.add(pola[1])
    return frozenset(wynik)


def konta_dozwolone() -> list[str]:
    """root, konta zwykłe (UID od 1000) i konta Danaco (nazwa `danaco-…`, UID poniżej 1000) bez kont technicznych z wykazu kont
    (rodzaj `program`: usługi i dane programów, np. danaco-nexus). Konto użytkownika (np. danaco-nexus-agent) zostaje na liście.
    Pozostałe konta systemowe są pomijane."""
    techniczne = konta_techniczne()
    nazwy = {e.pw_name for e in pwd.getpwall()
             if e.pw_uid == 0 or (e.pw_uid != NIEUZYWANY_ID and e.pw_name not in techniczne
                                  and (e.pw_uid >= MIN_UID or e.pw_name.startswith(PREFIKS_DANACO)))}
    return sorted(nazwy, key=lambda n: (n != "root", n))


def grupy_dozwolone() -> list[str]:
    """root, grupy zwykłe (GID od 1000), grupy `danaco-…` oraz grupy poniżej 1000, do których należy konto zwykłe (na danaco-nexus
    wspólne grupy pracy mają GID poniżej 1000). Grupy uprzywilejowane (sudo, docker, adm, disk…), systemowe i grupy główne kont
    technicznych z wykazu kont (grupa o nazwie konta technicznego) zostają poza listą; konto techniczne nie czyni grupy zwykłą."""
    techniczne = konta_techniczne()
    zwykle = {e.pw_name for e in pwd.getpwall() if MIN_UID <= e.pw_uid != NIEUZYWANY_ID and e.pw_name not in techniczne}
    nazwy = {e.gr_name for e in grp.getgrall()
             if e.gr_gid == 0 or (e.gr_gid != NIEUZYWANY_ID and e.gr_name not in techniczne
                                  and (e.gr_gid >= MIN_UID or e.gr_name.startswith(PREFIKS_DANACO)
                                       or (e.gr_name not in GRUPY_UPRZYWILEJOWANE and zwykle.intersection(e.gr_mem))))}
    return sorted(nazwy, key=lambda n: (n != "root", n))


def konta_pozostale() -> list[str]:
    """Pozostałe istniejące konta (systemowe i techniczne): można je przypisać, a podgląd zmiany ostrzega o skutku."""
    zalecane = set(konta_dozwolone())
    return sorted({e.pw_name for e in pwd.getpwall()} - zalecane)


def grupy_pozostale() -> list[str]:
    """Pozostałe istniejące grupy (uprzywilejowane, systemowe i techniczne): można je przypisać, a podgląd zmiany ostrzega o skutku."""
    zalecane = set(grupy_dozwolone())
    return sorted({e.gr_name for e in grp.getgrall()} - zalecane)


def _nazwa_konta(uid: int) -> str:
    try:
        return pwd.getpwuid(uid).pw_name
    except KeyError:
        return str(uid)


def _nazwa_grupy(gid: int) -> str:
    try:
        return grp.getgrgid(gid).gr_name
    except KeyError:
        return str(gid)


@dataclass
class Stan:
    uid: int
    gid: int
    tryb: int
    katalog: bool
    acl: Acl | None
    domyslne: Acl | None
    acl_obsluga: bool = True
    nlink: int = 1
    ino: int = 0
    dev: int = 0

    def prawa(self) -> tuple[int, int, int]:
        """Prawa właściciela, grupy właściciela i pozostałych; przy ACL grupa to wpis grupy, nie maska."""
        if self.acl is not None:
            return self.acl.wlasciciel, self.acl.grupa, self.acl.inni
        return (self.tryb >> 6) & 7, (self.tryb >> 3) & 7, self.tryb & 7


def wczytaj_stan(deskryptor: int) -> Stan:
    st = os.fstat(deskryptor)
    katalog = stat.S_ISDIR(st.st_mode)
    acl = domyslne = None
    obsluga = True
    try:
        acl = acl_posix.czytaj(deskryptor, acl_posix.KLUCZ_DOSTEPU)
        if katalog:
            domyslne = acl_posix.czytaj(deskryptor, acl_posix.KLUCZ_DOMYSLNY)
    except AclNieobslugiwane:
        obsluga = False
    return Stan(st.st_uid, st.st_gid, st.st_mode & 0o7777, katalog, acl, domyslne, obsluga, st.st_nlink, st.st_ino, st.st_dev)


def _opis_acl(acl: Acl | None, przedrostek: str = "") -> list[str]:
    if acl is None:
        return []

    def zapis(prawa: int) -> str:
        return "".join(znak if prawa & bit else "-" for znak, bit in zip(OPIS_PRAW, (4, 2, 1), strict=True))

    wpisy = [f"{przedrostek}u::{zapis(acl.wlasciciel)}"]
    wpisy += [f"{przedrostek}u:{_nazwa_konta(i)}:{zapis(p)}" for i, p in sorted(acl.konta.items())]
    wpisy.append(f"{przedrostek}g::{zapis(acl.grupa)}")
    wpisy += [f"{przedrostek}g:{_nazwa_grupy(i)}:{zapis(p)}" for i, p in sorted(acl.grupy.items())]
    maska = acl.maska if acl.maska is not None else (acl.maska_wyliczona() if acl.ma_wpisy_nazwane() else None)
    if maska is not None:
        wpisy.append(f"{przedrostek}m::{zapis(maska)}")
    wpisy.append(f"{przedrostek}o::{zapis(acl.inni)}")
    return wpisy


def migawka(uid: int, gid: int, tryb: int, acl: Acl | None, domyslne: Acl | None) -> dict[str, Any]:
    """Stan do dziennika akcji i podglądu: właściciel, grupa, prawa ósemkowo i wpisy ACL jako tekst."""
    wynik: dict[str, Any] = {"wlasciciel": _nazwa_konta(uid), "grupa": _nazwa_grupy(gid), "prawa": format(tryb & 0o7777, "04o")}
    if acl is not None and acl.ma_wpisy_nazwane():
        wynik["acl"] = _opis_acl(acl)
    if domyslne is not None:
        wynik["acl_domyslne"] = _opis_acl(domyslne, "d:")
    return wynik


@dataclass(frozen=True)
class OperacjaAcl:
    dzialanie: str
    rodzaj: str
    ident: int
    prawa: int
    domyslne: bool


@dataclass(frozen=True)
class ZmianaWpisu:
    uid: int | None = None
    gid: int | None = None
    prawa: int | None = None
    setgid: bool | None = None


@dataclass
class Plan:
    uid: int | None
    gid: int | None
    prawa: int | None
    setgid: bool | None
    rekurencja: bool
    prawa_plikow: int | None
    prawa_katalogow: int | None
    setgid_katalogow: bool | None
    acl: tuple[OperacjaAcl, ...]
    podglad_wpisow: int | None
    oczekiwany: tuple[int, int] | None = None
    id_operacji: str | None = None
    ostrzezenia: list[str] = field(default_factory=list)

    def dla_celu(self) -> ZmianaWpisu:
        return ZmianaWpisu(self.uid, self.gid, self.prawa, self.setgid)

    def dla_zawartosci(self, katalog: bool) -> ZmianaWpisu:
        if katalog:
            return ZmianaWpisu(self.uid, self.gid, self.prawa_katalogow, self.setgid_katalogow)
        return ZmianaWpisu(self.uid, self.gid, self.prawa_plikow)

    def pusty(self) -> bool:
        pola = (self.uid, self.gid, self.prawa, self.setgid, self.prawa_plikow, self.prawa_katalogow, self.setgid_katalogow)
        return all(p is None for p in pola) and not self.acl


@dataclass
class Docelowy:
    uid: int
    gid: int
    wlasciciel: int
    grupa: int
    inni: int
    acl: Acl | None
    domyslne: Acl | None
    katalog: bool
    setgid: bool | None

    def maska_efektywna(self) -> int:
        if self.acl is None:
            return self.grupa
        return self.acl.maska if self.acl.maska is not None else self.acl.maska_wyliczona()

    def zapis_innych(self) -> bool:
        """Czy grupa, pozostali albo wpis ACL dostają prawo zapisu."""
        if (self.grupa | self.inni) & 2:
            return True
        return self.acl is not None and any(p & 2 for p in (*self.acl.konta.values(), *self.acl.grupy.values()))

    def tryb(self, specjalne: int) -> int:
        """Prawa z bitami specjalnymi; plik, który dostaje zapis dla innych, traci setuid i setgid."""
        if self.katalog and self.setgid is not None:
            specjalne = (specjalne & ~BIT_SETGID) | (BIT_SETGID if self.setgid else 0)
        if not self.katalog and self.zapis_innych():
            specjalne &= ~BITY_WYKONANIA_JAKO_WLASCICIEL
        return (specjalne & SPECJALNE) | (self.wlasciciel << 6) | (self.maska_efektywna() << 3) | self.inni


def _bajty(acl: Acl | None) -> bytes | None:
    return None if acl is None else acl.bajty()


def wylicz(stan: Stan, zmiana: ZmianaWpisu, operacje: tuple[OperacjaAcl, ...], plik_z_zawartosci: bool = False) -> Docelowy:
    """Stan po zmianie. W plikach z zawartości katalogu prawo wykonania w ACL zostaje tylko tam, gdzie plik jest już wykonywalny
    (jak `X` w `chmod`)."""
    wlasciciel, grupa, inni = stan.prawa()
    if zmiana.prawa is not None:
        wlasciciel, grupa, inni = zmiana.prawa >> 6, (zmiana.prawa >> 3) & 7, zmiana.prawa & 7
    konta = dict(stan.acl.konta) if stan.acl else {}
    grupy = dict(stan.acl.grupy) if stan.acl else {}
    domyslne = stan.domyslne.kopia() if stan.domyslne else None
    dotyka_dostepu = zmiana.prawa is not None
    dotyka_domyslnego = False
    for op in operacje:
        if op.domyslne:
            if not stan.katalog:
                continue
            dotyka_domyslnego = True
            if domyslne is None and op.dzialanie == "ustaw":
                domyslne = Acl(wlasciciel, grupa, inni)
            if domyslne is None:
                continue
            cel = domyslne.konta if op.rodzaj == "konto" else domyslne.grupy
        else:
            dotyka_dostepu = True
            cel = konta if op.rodzaj == "konto" else grupy
        if op.dzialanie == "usun":
            cel.pop(op.ident, None)
            continue
        prawa = op.prawa
        if plik_z_zawartosci and not op.domyslne and not ((wlasciciel | grupa | inni) & 1):
            prawa &= 6
        cel[op.ident] = prawa
    acl: Acl | None = None
    if konta or grupy:
        maska = stan.acl.maska if (stan.acl is not None and not dotyka_dostepu) else None
        acl = Acl(wlasciciel, grupa, inni, konta, grupy, maska)
    if domyslne is not None and dotyka_domyslnego:
        domyslne.maska = None
        if not domyslne.ma_wpisy_nazwane():
            oryginal = stan.domyslne
            domyslne = oryginal if (oryginal is not None and not oryginal.ma_wpisy_nazwane()) else None
    return Docelowy(stan.uid if zmiana.uid is None else zmiana.uid, stan.gid if zmiana.gid is None else zmiana.gid,
                    wlasciciel, grupa, inni, acl, domyslne, stan.katalog, zmiana.setgid)


def zmienia(stan: Stan, cel: Docelowy) -> bool:
    return (cel.uid != stan.uid or cel.gid != stan.gid or _bajty(cel.acl) != _bajty(stan.acl) or _bajty(cel.domyslne) != _bajty(stan.domyslne)
            or cel.tryb(stan.tryb) != stan.tryb)


def zastosuj(deskryptor: int, stan: Stan, cel: Docelowy) -> None:
    """Zmiany w kolejności: właściciel i grupa (zerują bity setuid), ACL, na końcu tryb z bitami specjalnymi."""
    if cel.uid != stan.uid or cel.gid != stan.gid:
        os.fchown(deskryptor, -1 if cel.uid == stan.uid else cel.uid, -1 if cel.gid == stan.gid else cel.gid)
    try:
        if _bajty(cel.acl) != _bajty(stan.acl):
            acl_posix.zapisz(deskryptor, acl_posix.KLUCZ_DOSTEPU, cel.acl)
        if stan.katalog and _bajty(cel.domyslne) != _bajty(stan.domyslne):
            acl_posix.zapisz(deskryptor, acl_posix.KLUCZ_DOMYSLNY, cel.domyslne)
    except AclNieobslugiwane:
        raise BladPliku("acl-niedostepne", "System plików tego wpisu nie obsługuje list ACL.") from None
    obecny = os.fstat(deskryptor).st_mode & 0o7777
    docelowy = cel.tryb(obecny)
    if docelowy != obecny:
        os.fchmod(deskryptor, docelowy)


def _twarde_dowiazanie(p: str) -> BladPliku:
    return BladPliku("uprawnienia-twarde-dowiazanie", f"{p}: plik ma więcej niż jedną nazwę (twarde dowiązanie), więc zmiana dotknęłaby też innych miejsc.")


def id_montowania(deskryptor: int) -> int | None:
    """Identyfikator montowania, na którym leży otwarty plik (`mnt_id` z /proc/self/fdinfo); odróżnia montowania wiązane (bind) tego samego dysku."""
    try:
        with open(f"/proc/self/fdinfo/{deskryptor}", encoding="ascii") as plik:
            for wiersz in plik:
                if wiersz.startswith("mnt_id:"):
                    return int(wiersz.split()[1])
    except (OSError, ValueError):
        return None
    return None


def otworz_cel(p: str, zasady: Zasady | None = None, ostrzezenia: list[str] | None = None) -> tuple[int, os.stat_result]:
    """Deskryptor celu (plik zwykły albo katalog) otwarty składnik po składniku bez podążania za dowiązaniami. Z `zasady` i `ostrzezenia`
    ostatni składnik jest sprawdzany po obiekcie na katalogu, z którego zostanie otwarty, więc alias chronionego katalogu
    (montowanie wiązane) dostaje to samo ostrzeżenie co jego główna ścieżka (dopisane do `ostrzezenia`, bez odmowy)."""
    czesci = [c for c in p.split("/") if c]
    deskryptor = os.open("/", os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    otwarty = os.fstat(deskryptor)
    try:
        for numer, nazwa in enumerate(czesci):
            ostatni = numer == len(czesci) - 1
            st = os.lstat(nazwa, dir_fd=deskryptor)
            if stat.S_ISLNK(st.st_mode):
                raise BladPliku("uprawnienia-dowiazanie", f"{p}: ścieżka prowadzi przez dowiązanie symboliczne, więc uprawnień nie zmienię.")
            katalog = stat.S_ISDIR(st.st_mode)
            if not ostatni and not katalog:
                raise BladPliku("nie-katalog", f"{os.path.join('/', *czesci[:numer + 1])} nie jest katalogiem.")
            if ostatni and not katalog and not stat.S_ISREG(st.st_mode):
                raise BladPliku("uprawnienia-rodzaj", f"{p}: uprawnienia zmieniam tylko plikom zwykłym i katalogom.")
            if ostatni and not katalog and st.st_nlink > 1:
                raise _twarde_dowiazanie(p)
            if ostatni and zasady is not None and ostrzezenia is not None and (tekst := zasady.ostrzezenie_obiektu(deskryptor, st)) is not None:
                ostrzezenia.append(tekst)
            flagi = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | (os.O_DIRECTORY if katalog else os.O_NONBLOCK)
            nowy = os.open(nazwa, flagi, dir_fd=deskryptor)
            os.close(deskryptor)
            deskryptor = nowy
            otwarty = os.fstat(deskryptor)
            if (otwarty.st_dev, otwarty.st_ino) != (st.st_dev, st.st_ino):
                raise BladPliku("zmiana-w-trakcie", f"{p} zmieniło się w trakcie otwierania.")
            if ostatni and not katalog and otwarty.st_nlink > 1:
                raise _twarde_dowiazanie(p)
        return deskryptor, otwarty
    except OSError as blad:
        os.close(deskryptor)
        raise eksplorator._odmowa_systemu(blad, p) from blad
    except BaseException:
        os.close(deskryptor)
        raise


class DziennikCofania:
    """Plik JSONL (0600) w katalogu dziennika usługi: polecenie, a potem stan każdego wpisu sprzed zmiany, zapisany tuż przed
    samą zmianą. Po przerwaniu pracy (czas, awaria, zerwane połączenie) wiadomo, co już zmieniono i jak to cofnąć."""

    PREFIKS = "uprawnienia-cofanie-"
    WIEK_MAKS_S = 90 * 86400
    LICZBA_MAKS = 300
    CO_ILE_SYNCHRONIZACJA = 500

    def __init__(self, katalog: str | None, id_operacji: str | None, polecenie: dict[str, Any]) -> None:
        self.sciezka: str | None = None
        self._deskryptor: int | None = None
        self._od_synchronizacji = 0
        if katalog is None:
            return
        identyfikator = id_operacji or secrets.token_hex(8)
        try:
            os.makedirs(katalog, mode=0o750, exist_ok=True)
            self._posprzataj(katalog)
            self.sciezka = os.path.join(katalog, f"{self.PREFIKS}{datetime.now(timezone.utc):%Y-%m-%d}-{identyfikator}.jsonl")
            self._deskryptor = os.open(self.sciezka, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
            self._linia({"zdarzenie": "start", "id": identyfikator, "polecenie": polecenie})
            os.fsync(self._deskryptor)
        except OSError as blad:
            raise BladPliku("dziennik-cofania", "Nie mogę zapisać dziennika cofania, więc niczego nie zmieniam.") from blad

    def _posprzataj(self, katalog: str) -> None:
        pliki = sorted(p for p in Path(katalog).glob(self.PREFIKS + "*.jsonl") if p.is_file() and not p.is_symlink())
        granica = time.time() - self.WIEK_MAKS_S
        for numer, plik in enumerate(sorted(pliki, key=lambda x: x.stat().st_mtime, reverse=True)):
            if numer >= self.LICZBA_MAKS or plik.stat().st_mtime < granica:
                plik.unlink(missing_ok=True)

    def _linia(self, dane: dict[str, Any]) -> None:
        if self._deskryptor is not None:
            zapis = {"czas": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), **dane}
            os.write(self._deskryptor, (json.dumps(zapis, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8"))

    def przed_zmiana(self, sciezka: str, stan: "Stan") -> None:
        if self._deskryptor is None:
            return
        self._linia({"zdarzenie": "zmiana", "sciezka": sciezka, "ino": stan.ino, "dev": stan.dev,
                     "przed": {"uid": stan.uid, "gid": stan.gid, "tryb": format(stan.tryb, "04o"),
                               "acl": stan.acl.bajty().hex() if stan.acl else None, "acl_domyslne": stan.domyslne.bajty().hex() if stan.domyslne else None}})
        self._od_synchronizacji += 1
        if self._od_synchronizacji >= self.CO_ILE_SYNCHRONIZACJA:
            os.fsync(self._deskryptor)
            self._od_synchronizacji = 0

    def zamknij(self, podsumowanie: dict[str, Any]) -> None:
        if self._deskryptor is None:
            return
        self._linia({"zdarzenie": "koniec", **podsumowanie})
        with contextlib.suppress(OSError):
            os.fsync(self._deskryptor)
        os.close(self._deskryptor)
        self._deskryptor = None


@dataclass
class Przejscie:
    """Jedno przejście po wpisie i jego zawartości: bez zmian (podgląd) albo ze zmianami."""

    plan: Plan
    zasady: Zasady
    zmieniaj: bool
    termin: float
    dziennik: DziennikCofania | None = None
    wpisy: dict[str, int] = field(default_factory=lambda: {"pliki": 0, "katalogi": 0})
    zmiany: dict[str, int] = field(default_factory=lambda: {"pliki": 0, "katalogi": 0})
    pominiete: dict[str, int] = field(default_factory=lambda: {"dowiazania": 0, "twarde_dowiazania": 0, "inne_systemy": 0, "chronione": 0, "specjalne": 0,
                                                              "zbyt_gleboko": 0})
    bledy: list[dict[str, str]] = field(default_factory=list)
    uwagi: dict[str, dict[str, Any]] = field(default_factory=dict)
    liczba_bledow: int = 0
    niepelne: bool = False
    urzadzenie: int = 0
    montowanie: int | None = None
    pomijaj_chronione: bool = True

    def _blad(self, sciezka: str, kod: str, opis: str) -> None:
        self.liczba_bledow += 1
        if len(self.bledy) < MAKS_BLEDOW:
            self.bledy.append({"sciezka": sciezka, "kod": kod, "komunikat": opis})

    def _blad_systemu(self, sciezka: str, blad: OSError) -> None:
        self._blad(sciezka, errno.errorcode.get(blad.errno or 0, "blad-systemu").lower(), blad.strerror or "błąd systemu")

    def _uwaga(self, kod: str, sciezka: str) -> None:
        uwaga = self.uwagi.setdefault(kod, {"kod": kod, "liczba": 0, "przyklady": []})
        uwaga["liczba"] += 1
        if len(uwaga["przyklady"]) < MAKS_PRZYKLADOW_UWAG:
            uwaga["przyklady"].append(sciezka)

    def _wpis(self, deskryptor: int, zmiana: ZmianaWpisu, glowny: bool, sciezka: str) -> Stan:
        stan = wczytaj_stan(deskryptor)
        rodzaj = "katalogi" if stan.katalog else "pliki"
        self.wpisy[rodzaj] += 1
        if glowny and self.plan.acl and not stan.acl_obsluga:
            raise BladPliku("acl-niedostepne", "System plików tego wpisu nie obsługuje list ACL.")
        cel = wylicz(stan, zmiana, self.plan.acl, plik_z_zawartosci=not glowny and not stan.katalog)
        if zmienia(stan, cel):
            nowy_tryb = cel.tryb(stan.tryb)
            if not stan.katalog and stan.tryb & BITY_WYKONANIA_JAKO_WLASCICIEL & ~nowy_tryb:
                self._uwaga("bity-specjalne-zdjete", sciezka)
            if cel.uid == 0 and stan.uid != 0 and not stan.katalog and nowy_tryb & 0o111 and cel.zapis_innych():
                self._uwaga("root-wykonywalny-zapisywalny", sciezka)
            if self.zmieniaj:
                if self.dziennik is not None:
                    self.dziennik.przed_zmiana(sciezka, stan)
                zastosuj(deskryptor, stan, cel)
            self.zmiany[rodzaj] += 1
        return stan

    def cel(self, deskryptor: int, sciezka: str) -> Stan:
        self.montowanie = id_montowania(deskryptor)
        stan = self._wpis(deskryptor, self.plan.dla_celu(), True, sciezka)
        if self.plan.rekurencja and stan.katalog:
            self.urzadzenie = os.fstat(deskryptor).st_dev
            self._katalog(deskryptor, sciezka, 0)
        return stan

    def _limity(self) -> bool:
        if time.monotonic() > self.termin:
            if self.zmieniaj:
                raise BladPliku("limit-czasu", f"Przekroczono czas zmiany uprawnień. Zmieniono już {sum(self.zmiany.values())} wpisów, powtórz operację.")
            self.niepelne = True
        if sum(self.wpisy.values()) > MAKS_WPISOW_DRZEWA:
            if self.zmieniaj:
                raise BladPliku("limit-wpisow", "W drzewie jest więcej wpisów, niż można zmienić naraz.")
            self.niepelne = True
        return self.niepelne

    def _katalog(self, deskryptor: int, sciezka: str, glebokosc: int) -> None:
        try:
            nazwy = [e.name for e in os.scandir(deskryptor)]
        except OSError as blad:
            self._blad_systemu(sciezka, blad)
            return
        for nazwa in nazwy:
            if self._limity():
                return
            pelna = f"{sciezka}/{nazwa}"
            try:
                st = os.lstat(nazwa, dir_fd=deskryptor)
            except OSError:
                continue
            katalog = stat.S_ISDIR(st.st_mode)
            if stat.S_ISLNK(st.st_mode):
                self.pominiete["dowiazania"] += 1
            elif not katalog and not stat.S_ISREG(st.st_mode):
                self.pominiete["specjalne"] += 1
            elif self.pomijaj_chronione and self.zasady.zabroniona_w_drzewie(nazwa, pelna):
                self.pominiete["chronione"] += 1
            elif not katalog and st.st_nlink > 1:
                self.pominiete["twarde_dowiazania"] += 1
            elif katalog and st.st_dev != self.urzadzenie:
                self.pominiete["inne_systemy"] += 1
            elif katalog and glebokosc >= MAKS_GLEBOKOSC:
                self.pominiete["zbyt_gleboko"] += 1
            else:
                self._wejdz(deskryptor, nazwa, pelna, st, katalog, glebokosc)

    def _wejdz(self, rodzic: int, nazwa: str, pelna: str, st: os.stat_result, katalog: bool, glebokosc: int) -> None:
        flagi = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | (os.O_DIRECTORY if katalog else os.O_NONBLOCK)
        try:
            deskryptor = os.open(nazwa, flagi, dir_fd=rodzic)
        except OSError as blad:
            self._blad_systemu(pelna, blad)
            return
        try:
            otwarty = os.fstat(deskryptor)
            if (otwarty.st_dev, otwarty.st_ino) != (st.st_dev, st.st_ino):
                self._blad(pelna, "zmiana-w-trakcie", "wpis zmienił się w trakcie pracy")
            elif not katalog and otwarty.st_nlink > 1:
                self.pominiete["twarde_dowiazania"] += 1
            elif self.montowanie is not None and id_montowania(deskryptor) != self.montowanie:
                self.pominiete["inne_systemy"] += 1
            else:
                self._wpis(deskryptor, self.plan.dla_zawartosci(katalog), False, pelna)
                if katalog:
                    self._katalog(deskryptor, pelna, glebokosc + 1)
        except BladPliku as blad:
            self._blad(pelna, blad.kod, blad.komunikat)
        except OSError as blad:
            self._blad_systemu(pelna, blad)
        finally:
            os.close(deskryptor)


def _prawa(tekst: Any, nazwa: str) -> int | None:
    if tekst is None:
        return None
    if not isinstance(tekst, str) or not WZOR_PRAW.match(tekst):
        raise BladPliku("dane-niepoprawne", f"Pole {nazwa} musi mieć trzy cyfry ósemkowe, np. 755.")
    return int(tekst, 8)


def _logiczna(wartosc: Any, nazwa: str) -> bool | None:
    if wartosc is None or isinstance(wartosc, bool):
        return wartosc
    raise BladPliku("dane-niepoprawne", f"Pole {nazwa} musi być prawdą albo fałszem.")


def _identyfikator(rodzaj: str, nazwa: str, nadaje: bool, ostrzezenia: list[str] | None = None) -> int:
    """UID konta albo GID grupy. Konto lub grupa, które się nadaje (`nadaje`), musi istnieć; spoza listy zalecanej (`konta_dozwolone`,
    `grupy_dozwolone`) jest przyjmowane z ostrzeżeniem dopisanym do `ostrzezenia`. Wpis ACL usuwany po skasowanym koncie może mieć sam numer."""
    try:
        numer = pwd.getpwnam(nazwa).pw_uid if rodzaj == "konto" else grp.getgrnam(nazwa).gr_gid
    except KeyError:
        if not nadaje and nazwa.isascii() and nazwa.isdigit():
            return int(nazwa)
        raise BladPliku("konto-nieznane", f"Nie ma {'konta' if rodzaj == 'konto' else 'grupy'} {nazwa}.") from None
    if nadaje and ostrzezenia is not None and nazwa not in (konta_dozwolone() if rodzaj == "konto" else grupy_dozwolone()):
        ostrzezenia.append(f"Konto {nazwa} jest kontem systemowym albo technicznym spoza zalecanej listy: stanie się właścicielem wpisów, a programy systemu mogą od niego zależeć."
                           if rodzaj == "konto" else
                           f"Grupa {nazwa} jest grupą uprzywilejowaną, systemową albo techniczną: jej członkowie zyskają dostęp do zmienianych wpisów.")
    return numer


def _operacja_acl(dane: Any, ostrzezenia: list[str] | None = None) -> OperacjaAcl:
    if not isinstance(dane, dict) or dane.get("dzialanie") not in ("ustaw", "usun") or dane.get("rodzaj") not in ("konto", "grupa"):
        raise BladPliku("dane-niepoprawne", "Niepoprawny wpis ACL.")
    nazwa = dane.get("nazwa")
    if not isinstance(nazwa, str) or not nazwa or len(nazwa) > 64:
        raise BladPliku("dane-niepoprawne", "Wpis ACL wymaga nazwy konta albo grupy.")
    ustaw = dane["dzialanie"] == "ustaw"
    prawa = dane.get("prawa", 0)
    if ustaw and (not isinstance(prawa, int) or isinstance(prawa, bool) or not 0 <= prawa <= 7):
        raise BladPliku("dane-niepoprawne", "Prawa wpisu ACL to liczba od 0 do 7.")
    domyslne = _logiczna(dane.get("domyslne", False), "domyslne") or False
    return OperacjaAcl(dane["dzialanie"], dane["rodzaj"], _identyfikator(dane["rodzaj"], nazwa, ustaw, ostrzezenia), prawa if ustaw else 0, domyslne)


def plan_z_parametrow(parametry: dict[str, Any]) -> Plan:
    wlasciciel, grupa = parametry.get("wlasciciel"), parametry.get("grupa")
    for tekst, nazwa in ((wlasciciel, "wlasciciel"), (grupa, "grupa")):
        if tekst is not None and (not isinstance(tekst, str) or not tekst):
            raise BladPliku("dane-niepoprawne", f"Pole {nazwa} musi być nazwą.")
    zawartosc = parametry.get("zawartosc") or {}
    operacje = parametry.get("acl") or []
    podglad = parametry.get("podglad_wpisow")
    if not isinstance(zawartosc, dict) or not isinstance(operacje, list) or len(operacje) > MAKS_OPERACJI_ACL:
        raise BladPliku("dane-niepoprawne", "Niepoprawne dane zmiany uprawnień.")
    if podglad is not None and (not isinstance(podglad, int) or isinstance(podglad, bool) or podglad < 0):
        raise BladPliku("dane-niepoprawne", "Niepoprawna liczba wpisów z podglądu.")
    rekurencja = _logiczna(parametry.get("rekurencja", False), "rekurencja") or False
    ino, urzadzenie, identyfikator = parametry.get("oczekiwany_ino"), parametry.get("oczekiwany_dev"), parametry.get("id_operacji")
    for wartosc in (ino, urzadzenie):
        if wartosc is not None and (not isinstance(wartosc, int) or isinstance(wartosc, bool) or wartosc < 0):
            raise BladPliku("dane-niepoprawne", "Niepoprawny identyfikator wpisu z podglądu.")
    if identyfikator is not None and not (isinstance(identyfikator, str) and WZOR_ID_OPERACJI.match(identyfikator)):
        raise BladPliku("dane-niepoprawne", "Niepoprawny identyfikator operacji.")
    ostrzezenia: list[str] = []
    plan = Plan(
        uid=_identyfikator("konto", wlasciciel, True, ostrzezenia) if wlasciciel else None,
        gid=_identyfikator("grupa", grupa, True, ostrzezenia) if grupa else None,
        prawa=_prawa(parametry.get("prawa"), "prawa"), setgid=_logiczna(parametry.get("setgid"), "setgid"), rekurencja=rekurencja,
        prawa_plikow=_prawa(zawartosc.get("prawa_plikow"), "prawa_plikow") if rekurencja else None,
        prawa_katalogow=_prawa(zawartosc.get("prawa_katalogow"), "prawa_katalogow") if rekurencja else None,
        setgid_katalogow=_logiczna(zawartosc.get("setgid_katalogow"), "setgid_katalogow") if rekurencja else None,
        acl=tuple(_operacja_acl(o, ostrzezenia) for o in operacje), podglad_wpisow=podglad,
        oczekiwany=(ino, urzadzenie) if ino is not None and urzadzenie is not None else None, id_operacji=identyfikator, ostrzezenia=ostrzezenia)
    if plan.pusty():
        raise BladPliku("brak-zmian", "Nie wybrano żadnej zmiany.")
    return plan


def otworz_z_ostrzezeniami(p: str, zasady: Zasady) -> tuple[int, os.stat_result, list[str]]:
    """Cel otwarty przez `otworz_cel` razem z ostrzeżeniem o jego miejscu: z ostrzeżenia po ścieżce albo, gdy go nie ma, po obiekcie (alias)."""
    obiektowe: list[str] = []
    deskryptor, st = otworz_cel(p, zasady, obiektowe)
    return deskryptor, st, ostrzezenia_polityki(p, zasady) or obiektowe


def _opis_wpisu(p: str, stan: Stan) -> dict[str, Any]:
    wlasciciel, grupa, inni = stan.prawa()

    def wpisy(acl: Acl) -> list[dict[str, Any]]:
        return ([{"rodzaj": "konto", "nazwa": _nazwa_konta(i), "prawa": pr} for i, pr in sorted(acl.konta.items())]
                + [{"rodzaj": "grupa", "nazwa": _nazwa_grupy(i), "prawa": pr} for i, pr in sorted(acl.grupy.items())])

    domyslne = None
    if stan.domyslne is not None:
        domyslne = {"wlasciciel": stan.domyslne.wlasciciel, "grupa": stan.domyslne.grupa, "inni": stan.domyslne.inni,
                    "wpisy": wpisy(stan.domyslne)}
    return {
        "sciezka": p, "nazwa": os.path.basename(p), "typ": "katalog" if stan.katalog else "plik",
        "wlasciciel": _nazwa_konta(stan.uid), "grupa": _nazwa_grupy(stan.gid),
        "prawa": {"wlasciciel": wlasciciel, "grupa": grupa, "inni": inni}, "oktalnie": format(stan.tryb & 0o777, "03o"),
        "setgid": bool(stan.tryb & BIT_SETGID), "sticky": bool(stan.tryb & 0o1000), "setuid": bool(stan.tryb & 0o4000),
        "acl": {"obsluga": stan.acl_obsluga, "wpisy": wpisy(stan.acl) if stan.acl else [], "domyslne": domyslne},
    }


def odczyt(parametry: dict[str, Any], zasady: Zasady) -> dict[str, Any]:
    """Uprawnienia podanych ścieżek oraz listy kont i grup do wyboru. Wpis poza zwykłym miejscem pracy ma `ostrzezenia` ze skutkami zmiany;
    ścieżka, której nie da się bezpiecznie otworzyć (dowiązanie, plik specjalny, brak wpisu), dostaje wpis z `odmowa`."""
    sciezki = parametry.get("sciezki")
    if not isinstance(sciezki, list) or not 1 <= len(sciezki) <= MAKS_SCIEZEK:
        raise BladPliku("dane-niepoprawne", f"Podaj od 1 do {MAKS_SCIEZEK} ścieżek.")
    wpisy = []
    for tekst in sciezki:
        try:
            p = eksplorator.sciezka(tekst)
            deskryptor, _, ostrzezenia = otworz_z_ostrzezeniami(p, zasady)
            try:
                wpisy.append({**_opis_wpisu(p, wczytaj_stan(deskryptor)), "ostrzezenia": ostrzezenia})
            finally:
                os.close(deskryptor)
        except BladPliku as odmowa:
            wpisy.append({"sciezka": tekst if isinstance(tekst, str) else "", "odmowa": {"kod": odmowa.kod, "komunikat": odmowa.komunikat}})
    return {"wpisy": wpisy, "konta": konta_dozwolone(), "grupy": grupy_dozwolone(), "konta_pozostale": konta_pozostale(), "grupy_pozostale": grupy_pozostale()}


def _przejdz(parametry: dict[str, Any], zasady: Zasady, zmieniaj: bool) -> tuple[Plan, Przejscie, str, int, Stan]:
    p = eksplorator.sciezka(parametry.get("sciezka"))
    plan = plan_z_parametrow(parametry)
    deskryptor, _, ostrzezenia_celu = otworz_z_ostrzezeniami(p, zasady)
    plan.ostrzezenia = list(dict.fromkeys([*ostrzezenia_celu, *plan.ostrzezenia]))
    # Wewnątrz drzew danych rekurencja pomija wpisy chronione; cel poza nimi właściciel potwierdził po ostrzeżeniu, więc obejmuje całą zawartość.
    pomijaj = not ostrzezenia_celu
    try:
        stan_przed = wczytaj_stan(deskryptor)
        if not stan_przed.katalog:
            plan.rekurencja = False
        czas = LIMIT_ZMIANY_S if zmieniaj else LIMIT_PODGLADU_S
        if zmieniaj and plan.oczekiwany is None:
            raise BladPliku("brak-podgladu", "Zmianę poprzedza podgląd. Pokaż zmiany jeszcze raz.")
        if zmieniaj and plan.oczekiwany != (stan_przed.ino, stan_przed.dev):
            raise BladPliku("zmiana-w-trakcie", "Wpis został podmieniony od podglądu. Pokaż zmiany jeszcze raz.")
        if zmieniaj and plan.rekurencja:
            sprawdzenie = Przejscie(plan, zasady, False, time.monotonic() + LIMIT_PODGLADU_S, pomijaj_chronione=pomijaj)
            sprawdzenie.cel(deskryptor, p)
            if plan.podglad_wpisow is None:
                raise BladPliku("brak-podgladu", "Zmianę zawartości katalogu poprzedza podgląd liczby wpisów.")
            if sprawdzenie.niepelne:
                raise BladPliku("limit-wpisow", "W drzewie jest więcej wpisów, niż można zmienić naraz.")
            if sum(sprawdzenie.wpisy.values()) > plan.podglad_wpisow * ZAPAS_PODGLADU + 50:
                raise BladPliku("zmiana-drzewa", "Zawartość katalogu zmieniła się od podglądu. Policz zmiany jeszcze raz.")
        dziennik = DziennikCofania(zasady.dziennik_cofania, plan.id_operacji, {k: v for k, v in parametry.items() if k != "acl"} | {"acl": len(plan.acl)}) if zmieniaj else None
        przejscie = Przejscie(plan, zasady, zmieniaj, time.monotonic() + czas, dziennik, pomijaj_chronione=pomijaj)
        try:
            przejscie.cel(deskryptor, p)
        except BaseException as blad:
            if dziennik is not None:
                dziennik.zamknij({"przerwane": str(blad)[:200], "zmieniono": przejscie.zmiany, "bledow": przejscie.liczba_bledow})
            raise
        if dziennik is not None:
            dziennik.zamknij({"zmieniono": przejscie.zmiany, "bledow": przejscie.liczba_bledow})
        return plan, przejscie, p, deskryptor, stan_przed
    except BaseException:
        os.close(deskryptor)
        raise


def _wynik(p: str, plan: Plan, przejscie: Przejscie) -> dict[str, Any]:
    return {"sciezka": p, "rekurencja": plan.rekurencja, "wpisy": przejscie.wpisy, "pominiete": przejscie.pominiete, "niepelny": przejscie.niepelne,
            "uwagi": list(przejscie.uwagi.values()), "ostrzezenia": plan.ostrzezenia}


def podglad(parametry: dict[str, Any], zasady: Zasady) -> dict[str, Any]:
    """Ile plików i katalogów zmieniłaby operacja `uprawnienia-ustaw` z tymi samymi parametrami (nic nie zmienia)."""
    plan, przejscie, p, deskryptor, stan = _przejdz(parametry, zasady, False)
    try:
        cel = wylicz(stan, plan.dla_celu(), plan.acl)
        return {**_wynik(p, plan, przejscie), "ino": stan.ino, "dev": stan.dev, "do_zmiany": przejscie.zmiany, "bylo": migawka(stan.uid, stan.gid, stan.tryb, stan.acl, stan.domyslne),
                "bedzie": migawka(cel.uid, cel.gid, cel.tryb(stan.tryb), cel.acl, cel.domyslne)}
    finally:
        os.close(deskryptor)


def ustaw(parametry: dict[str, Any], zasady: Zasady) -> dict[str, Any]:
    """Zmienia uprawnienia wpisu i, przy `rekurencja`, jego zawartości. Błędy pojedynczych wpisów w środku nie przerywają pracy."""
    plan, przejscie, p, deskryptor, stan = _przejdz(parametry, zasady, True)
    try:
        po = wczytaj_stan(deskryptor)
    finally:
        os.close(deskryptor)
    return {**_wynik(p, plan, przejscie), "zmieniono": przejscie.zmiany, "bledy": przejscie.bledy, "liczba_bledow": przejscie.liczba_bledow,
            "dziennik_cofania": przejscie.dziennik.sciezka if przejscie.dziennik else None, "bylo": migawka(stan.uid, stan.gid, stan.tryb, stan.acl, stan.domyslne), "jest": migawka(po.uid, po.gid, po.tryb, po.acl, po.domyslne)}


def wykonawca(dalej: Callable[..., dict[str, Any] | None], zasady: Zasady) -> Callable[..., dict[str, Any] | None]:
    """Obsługa operacji uprawnień; pozostałe operacje eksploratora idą do `dalej`."""

    def wykonaj(operacja: str, parametry: Any, kosz: Any, wejscie: BinaryIO, wyjscie: BinaryIO) -> dict[str, Any] | None:
        if operacja not in OPERACJE:
            return dalej(operacja, parametry, kosz, wejscie, wyjscie)
        if not isinstance(parametry, dict):
            raise BladPliku("dane-niepoprawne", "Niepoprawne parametry.")
        return {"uprawnienia-odczyt": odczyt, "uprawnienia-podglad": podglad, "uprawnienia-ustaw": ustaw}[operacja](parametry, zasady)

    return wykonaj
