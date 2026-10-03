"""Procesor, pamięć, swap, obciążenie i dyski serwera: /proc, /sys i statvfs."""

import os
import re
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .dziennik import dziennik
from .kontekst import Kontekst, bezpiecznie, iso, zaokraglij

SYSTEMY_PLIKOW_LOKALNE = {
    "ext2", "ext3", "ext4", "xfs", "btrfs", "f2fs", "vfat", "exfat", "ntfs", "ntfs3", "zfs", "jfs", "reiserfs", "fuseblk",
}
ZASOBY_PSI = ("cpu", "memory", "io")


def _wczytaj_licznik_kb(tekst: str) -> dict[str, int]:
    wynik = {}
    for wiersz in tekst.splitlines():
        nazwa, _, reszta = wiersz.partition(":")
        czesci = reszta.split()
        if czesci and czesci[0].isdigit():
            wynik[nazwa.strip()] = int(czesci[0]) * (1024 if len(czesci) > 1 and czesci[1] == "kB" else 1)
    return wynik


def _psi(katalog: Path, zasob: str) -> dict[str, dict[str, float]]:
    wynik: dict[str, dict[str, float]] = {}
    try:
        tekst = (katalog / "pressure" / zasob).read_text(encoding="utf-8")
    except OSError:
        return wynik
    for wiersz in tekst.splitlines():
        rodzaj, _, reszta = wiersz.partition(" ")
        wynik[rodzaj] = {k: float(v) for k, _, v in (p.partition("=") for p in reszta.split()) if k.startswith("avg")}
    return wynik


def _procesor(k: Kontekst) -> dict[str, Any]:
    stan: dict[str, Any] = k.pamiec("system", dict)
    wiersze = (k.proc / "stat").read_text(encoding="utf-8").splitlines()
    liczniki = [int(x) for x in wiersze[0].split()[1:9]]
    bezczynny = liczniki[3] + liczniki[4]
    razem = sum(liczniki)
    poprzedni = stan.get("cpu")
    stan["cpu"] = (razem - bezczynny, razem)
    uzycie = None
    if poprzedni is not None and razem > poprzedni[1]:
        uzycie = 100.0 * ((razem - bezczynny) - poprzedni[0]) / (razem - poprzedni[1])
    watki = sum(1 for wiersz in wiersze if re.match(r"cpu\d+ ", wiersz))
    obciazenie = [float(x) for x in (k.proc / "loadavg").read_text(encoding="utf-8").split()[:3]]
    psi = {zasob: _psi(k.proc, zasob) for zasob in ZASOBY_PSI}

    def pole(zasob: str, rodzaj: str, okno: str) -> float | None:
        return psi[zasob].get(rodzaj, {}).get(okno)

    return {
        "watki": watki,
        "uzycie_proc": zaokraglij(uzycie),
        "obciazenie": obciazenie,
        "psi": {
            "cpu_some10": pole("cpu", "some", "avg10"), "cpu_some60": pole("cpu", "some", "avg60"),
            "pamiec_some10": pole("memory", "some", "avg10"), "pamiec_full10": pole("memory", "full", "avg10"),
            "io_some10": pole("io", "some", "avg10"), "io_full10": pole("io", "full", "avg10"),
        },
    }


def meminfo(k: Kontekst) -> dict[str, int]:
    """Liczniki z /proc/meminfo w bajtach."""
    return _wczytaj_licznik_kb((k.proc / "meminfo").read_text(encoding="utf-8"))


def _pamiec(k: Kontekst) -> dict[str, Any]:
    stan: dict[str, Any] = k.pamiec("system", dict)
    liczniki = meminfo(k)
    vmstat = {}
    for wiersz in (k.proc / "vmstat").read_text(encoding="utf-8").splitlines():
        nazwa, _, wartosc = wiersz.partition(" ")
        if nazwa in ("pswpin", "pswpout", "oom_kill") and wartosc.isdigit():
            vmstat[nazwa] = int(wartosc)
    teraz = time.monotonic()
    poprzedni = stan.get("vmstat")
    stan["vmstat"] = (teraz, vmstat.get("pswpin"), vmstat.get("pswpout"))
    we = wy = None
    if poprzedni and teraz > poprzedni[0] and None not in (poprzedni[1], poprzedni[2], vmstat.get("pswpin"), vmstat.get("pswpout")):
        we = (vmstat["pswpin"] - poprzedni[1]) / (teraz - poprzedni[0])
        wy = (vmstat["pswpout"] - poprzedni[2]) / (teraz - poprzedni[0])
    razem = liczniki.get("MemTotal", 0)
    dostepne = liczniki.get("MemAvailable", liczniki.get("MemFree", 0))
    podreczna = liczniki.get("Buffers", 0) + liczniki.get("Cached", 0) + liczniki.get("SReclaimable", 0)
    swap_razem = liczniki.get("SwapTotal", 0)
    return {
        "razem_b": razem,
        "dostepne_b": dostepne,
        "uzyte_b": max(razem - dostepne, 0),
        "podreczna_b": podreczna,
        "wolne_b": liczniki.get("MemFree", 0),
        "swap_razem_b": swap_razem,
        "swap_uzyte_b": max(swap_razem - liczniki.get("SwapFree", 0), 0),
        "wymiana_we_na_s": zaokraglij(we),
        "wymiana_wy_na_s": zaokraglij(wy),
        "oom_od_rozruchu": vmstat.get("oom_kill"),
    }


def _odkoduj_punkt(zapis: str) -> str:
    return re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), zapis)


def _dyski(
    k: Kontekst,
    statvfs: Callable[[str], os.statvfs_result] = os.statvfs,
    stat: Callable[[str], os.stat_result] = os.stat,
) -> list[dict[str, Any]]:
    po_urzadzeniu: dict[int, dict[str, str]] = {}
    for wiersz in (k.proc / "mounts").read_text(encoding="utf-8").splitlines():
        pola = wiersz.split()
        if len(pola) < 3 or pola[2] not in SYSTEMY_PLIKOW_LOKALNE:
            continue
        punkt = _odkoduj_punkt(pola[1])
        try:
            identyfikator = stat(punkt).st_dev
        except OSError:
            continue
        obecny = po_urzadzeniu.get(identyfikator)
        if obecny is None or len(punkt) < len(obecny["punkt"]):
            po_urzadzeniu[identyfikator] = {"punkt": punkt, "urzadzenie": pola[0], "system_plikow": pola[2]}
    wynik = []
    for wpis in sorted(po_urzadzeniu.values(), key=lambda w: w["punkt"]):
        try:
            odczyt = statvfs(wpis["punkt"])
        except OSError:
            continue
        rozmiar = odczyt.f_frsize
        razem = odczyt.f_blocks * rozmiar
        uzyte = (odczyt.f_blocks - odczyt.f_bfree) * rozmiar
        wolne = odczyt.f_bavail * rozmiar
        zajete_inody = odczyt.f_files - odczyt.f_ffree
        wynik.append({
            **wpis,
            "razem_b": razem,
            "wolne_b": wolne,
            "uzycie_proc": zaokraglij(100.0 * uzyte / (uzyte + wolne)) if uzyte + wolne > 0 else None,
            "inody_proc": zaokraglij(100.0 * zajete_inody / odczyt.f_files) if odczyt.f_files > 0 else None,
        })
    return wynik


def _nazwa_systemu() -> str | None:
    for sciezka in (Path("/etc/os-release"), Path("/usr/lib/os-release")):
        try:
            tresc = sciezka.read_text(encoding="utf-8")
        except OSError:
            continue
        dopasowanie = re.search(r'^PRETTY_NAME="?([^"\n]*)"?$', tresc, re.MULTILINE)
        if dopasowanie:
            return dopasowanie.group(1)
    return None


def _jadro() -> str | None:
    try:
        return os.uname().release
    except OSError:
        return None


def _rozruch(k: Kontekst) -> str | None:
    for wiersz in (k.proc / "stat").read_text(encoding="utf-8").splitlines():
        if wiersz.startswith("btime "):
            return iso(int(wiersz.split()[1]))
    return None


def _rozruch_lub_nic(k: Kontekst) -> str | None:
    try:
        return _rozruch(k)
    except OSError as blad:
        dziennik.blad_zrodla("system.rozruch", blad)
        return None


def zbierz(k: Kontekst) -> dict[str, Any]:
    return {
        "rozruch": _rozruch_lub_nic(k),
        "jadro": _jadro(),
        "system": _nazwa_systemu(),
        "procesor": bezpiecznie("system.procesor", "Nie udało się odczytać obciążenia procesora (/proc).", lambda: _procesor(k)),
        "pamiec": bezpiecznie("system.pamiec", "Nie udało się odczytać pamięci (/proc/meminfo).", lambda: _pamiec(k)),
        "dyski": bezpiecznie("system.dyski", "Nie udało się odczytać listy dysków.", lambda: _dyski(k), z_lista=True),
    }
