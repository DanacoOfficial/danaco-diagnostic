"""Zasady kosza serwera: jak nakładka rm traktuje ścieżki (`ZasadyKosza.z_nakladki`, `do_kosza`, `sciezka_na_dysku`) i odmowa zmian
w koszu (`odmow_kosza`). Reguły czyta się z samej nakładki, żeby nie rozjechały się z nią po zmianie. Tożsamości i ścieżki koszy oraz
otwieranie katalogu przez montowanie kosza wstrzykuje domena plików (`kosz_wpisy.zasady_z_koszami`): ten moduł nie zna kosza ani domen.
"""

import contextlib
import fnmatch
import os
import re
import shlex
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from .sciezki import BladPliku, Katalog, Tozsamosc, w_poddrzewie

KOMUNIKAT_KOSZA_TYLKO_DO_ODCZYTU = "Kosz jest tylko do odczytu. Przywróć wpis, żeby go zmienić."


@dataclass(frozen=True)
class ZasadyKosza:
    """Jak nakładka rm tego serwera traktuje ścieżki: `zakres` (None = całe drzewo) trafia do kosza, a poza zakresem
    i we `wyjatki` (wzorce jak w `case` powłoki) nakładka kasuje od razu. Wpis zakresu to `widok` albo `widok|dysk`:
    ścieżkę na dysku technicznym nakładka zamienia na ścieżkę widoku i dopiero ją porównuje z wyjątkami. `bez_symlinkow` — nakładka nie rozwija
    dowiązań (`realpath -s`). Reguły czyta się z samej nakładki (`z_nakladki`), żeby nie rozjechały się z nią po zmianie.
    `korzenie_kosza` to tożsamości katalogów koszy (patrz `Tozsamosc`), których zwykłe operacje zmieniające nie ruszają, a `katalogi_koszy` to ich
    ścieżki (przez montowanie kosza nakładka przenosi wpis przemianowaniem; `przez_montowanie_kosza` otwiera katalog tą drogą —
    oba ustawia `kosz_wpisy.zasady_z_koszami`)."""

    program: Path | None
    zakres: tuple[str, ...] | None = None
    wyjatki: tuple[str, ...] = ()
    bez_symlinkow: bool = False
    rozpoznane: bool = True
    korzenie_kosza: frozenset[Tozsamosc] = frozenset()
    katalogi_koszy: tuple[str, ...] = ()
    # Otwiera katalog przez montowanie kosza (ten sam dysk, inne montowanie wiązane, np. `/danaco` obok `/danaco-nexus`); wstrzykuje
    # `kosz_wpisy.zasady_z_koszami`, bo przeliczanie ścieżek między montowaniami jest tam, a eksplorator nie importuje kosza.
    przez_montowanie_kosza: Callable[[contextlib.ExitStack, Katalog, tuple[str, ...]], Katalog | None] | None = field(default=None, compare=False, repr=False)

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


def odmow_kosza(katalog: Katalog, st: os.stat_result | None, zasady: ZasadyKosza | None) -> None:
    """Kosz jest tylko do odczytu: odmowa, gdy wpis `st` albo jego katalog nadrzędny to kosz lub leży w koszu."""
    if zasady is not None and w_poddrzewie(katalog.fd, st, zasady.korzenie_kosza):
        raise BladPliku("kosz-tylko-odczyt", KOMUNIKAT_KOSZA_TYLKO_DO_ODCZYTU)
