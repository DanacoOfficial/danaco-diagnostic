"""Kosz w eksploratorze — wpisy i miejsca: kosze serwera i dysków (`znajdz_korzenie`), rozbiór nazw wpisów, lista i rozmiary, czas
zniknięcia, montowania (mountinfo, wspólne montowanie dwu ścieżek, katalog przez montowanie kosza), prywatny katalog roboczy kopii
i kopiowanie drzewa obok celu (`skopiuj_obok`). Operacje zmieniające kosz (przywracanie, usuwanie, opróżnianie, `wykonaj`) są w
`kosz_operacje.py`; dawna ścieżka `danaco_diagnostic.kosz_wpisy` udostępnia obie części (alias do fali 3).

Kosz to katalog `.danaco-kosz`-podobny zapisany przez nakładkę rm serwera; wpis ma nazwę `<czas>-<pid>-<nr>_<nazwa>` i leży w podkatalogach
odwzorowujących katalog źródłowy. Reguły nakładki (`ZasadyKosza`) dostają stąd tożsamości i ścieżki koszy (`zasady_z_koszami`).
"""

import contextlib
import dataclasses
import errno
import heapq
import math
import os
import re
import secrets
import stat
import subprocess
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ...kosz import czas_z_nazwy, rozmiar_drzewa, termin_z_czasomierza, zajetosc
from ...wspolne import sciezki
from ...wspolne.sciezki import FLAGI_KATALOGU, BladPliku, Katalog, Tozsamosc, przemianuj_bez_nadpisania
from ...wspolne.zasady_kosza import ZasadyKosza

NAZWA_WPISU = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}-\d{2}-\d{2}-\d+-\d+_(?P<nazwa>.+)$", re.S)


MAKS_WPISOW_LISTY = 5000


LIMIT_LISTY_S = 20.0


LIMIT_ROZMIARU_S = 15.0


MAKS_GLEBOKOSC = 40


MAKS_ROZMIARY = 40


LIMIT_KOPIOWANIA_S = 3600


LIMIT_USUWANIA_S = 600


LIMIT_SPRZATANIA_S = 60


NAZWA_KATALOGU_ROBOCZEGO = ".danaco-diagnostic-robocze"


TRYB_KATALOGU_ROBOCZEGO = 0o700


FLAGI_KATALOGU_ROBOCZEGO = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC


SYSTEMY_PLIKOW_BEZ_KATALOGU_ROBOCZEGO = frozenset({"tmpfs", "ramfs", "devtmpfs", "overlay"})


PROBY_KATALOGU_ROBOCZEGO = 3


ZAPAS_MIEJSCA_B = 1024 ** 3


WIEK_DOMYSLNY_MIN = 1440


OKRES_CZYSZCZENIA_S = 86400


MARGINES_CZYSZCZENIA_S = 60


SKRYPTY_CZYSZCZENIA = (Path("/usr/local/sbin/danaco-trash-cleanup"), Path("/usr/local/sbin/danaco-kosz-czysc"))


PLIK_FSTAB = Path("/etc/fstab")


NAZWY_CZASOMIERZA = ("danaco-trash-cleanup.timer", "danaco-kosz-czysc.timer")


KATALOG_KOSZA_DYSKU = ".danaco-kosz"


SRODOWISKO_POLECEN = {"LC_ALL": "C", "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"}


@dataclass(frozen=True)
class Korzen:
    """Jeden kosz: `sciezka` to jego katalog, `podstawa` to ścieżka źródłowa, której odpowiada korzeń kosza."""

    sciezka: str
    podstawa: str

    def zrodlo(self, wzgledna: str) -> str:
        return os.path.normpath(os.path.join(self.podstawa, wzgledna))


@dataclass(frozen=True)
class Wpis:
    korzen: Korzen
    sciezka: str
    nazwa_w_koszu: str
    nazwa: str
    katalog_zrodlowy: str

    @property
    def zrodlo(self) -> str:
        return os.path.join(self.katalog_zrodlowy, self.nazwa)


def rozbierz_nazwe(nazwa: str) -> str | None:
    """Oryginalna nazwa z nazwy wpisu w koszu albo None, gdy to nie jest wpis."""
    dopasowanie = NAZWA_WPISU.match(nazwa)
    if dopasowanie is None or czas_z_nazwy(nazwa) is None:
        return None
    return dopasowanie.group("nazwa")


def odkoduj_montowanie(tekst: str) -> str:
    """Pole z /proc/self/mounts albo mountinfo bez zapisu ósemkowego (`\\040` to spacja)."""
    return re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), tekst)


_odkoduj_montowanie = odkoduj_montowanie  # dawna nazwa prywatna: używają jej moduły spoza domeny (alias do fali 3)


def _montowania_dyskow() -> list[tuple[str, str]]:
    """(urządzenie, punkt montowania) z /proc/self/mounts dla dysków blokowych."""
    wynik = []
    try:
        with open("/proc/self/mounts", encoding="utf-8", errors="replace") as plik:
            for wiersz in plik:
                pola = wiersz.split()
                if len(pola) >= 2 and pola[0].startswith("/dev/"):
                    wynik.append((pola[0], odkoduj_montowanie(pola[1])))
    except OSError:
        return []
    return wynik


def znajdz_korzenie(glowny: Path | None) -> list[Korzen]:
    """Kosz serwera i kosze na innych dyskach (`<punkt montowania>/.danaco-kosz`, jeśli istnieją)."""
    korzenie: list[Korzen] = []
    widziane: set[str] = set()
    if glowny is not None and os.path.isdir(glowny):
        korzenie.append(Korzen(str(glowny).rstrip("/") or "/", "/"))
        widziane.add(os.path.realpath(glowny))
    for _, punkt in _montowania_dyskow():
        katalog = os.path.join(punkt, KATALOG_KOSZA_DYSKU)
        rzeczywisty = os.path.realpath(katalog)
        if rzeczywisty in widziane or not os.path.isdir(katalog) or os.path.islink(katalog):
            continue
        widziane.add(rzeczywisty)
        korzenie.append(Korzen(katalog, punkt))
    return korzenie


def tozsamosci_koszy(korzenie: list[Korzen]) -> frozenset[Tozsamosc]:
    """Tożsamości katalogów koszy: ten sam kosz bywa dostępny pod kilkoma ścieżkami (montowania wiązane, dowiązania)."""
    wynik = set()
    for korzen in korzenie:
        for baza in {korzen.sciezka, os.path.realpath(korzen.sciezka)}:
            try:
                wynik.add(sciezki.tozsamosc(os.stat(baza)))
            except OSError:
                continue
    return frozenset(wynik)


def w_koszu(sciezka: str, korzenie: list[Korzen]) -> bool:
    """Czy ścieżka leży wewnątrz któregoś kosza: po tekście (z rozwiniętymi dowiązaniami w katalogu nadrzędnym) i po obiekcie,
    więc także pod innym aliasem tego samego katalogu. To sprawdzenie wstępne; operacje zmieniające pytają o kosz na
    deskryptorze katalogu, na którym działają."""
    rzeczywista = os.path.join(os.path.realpath(os.path.dirname(sciezka)), os.path.basename(sciezka))
    for korzen in korzenie:
        for baza in {korzen.sciezka.rstrip("/"), os.path.realpath(korzen.sciezka).rstrip("/")}:
            if any(p == baza or p.startswith(baza + "/") for p in (sciezka, rzeczywista)):
                return True
    return sciezki.w_poddrzewie_sciezki(sciezka, tozsamosci_koszy(korzenie))


def odczytaj_wpis(tekst: Any, korzenie: list[Korzen]) -> Wpis:
    """Ścieżka wpisu z żądania zamieniona na `Wpis`, tylko gdy leży bezpośrednio w koszu: bez `..`, bez dowiązań w drodze
    (samo dowiązanie może być wpisem) i bez przechodzenia przez inny wpis."""
    sciezka = sciezki.sciezka(tekst)
    korzen = max((k for k in korzenie if sciezka.startswith(k.sciezka.rstrip("/") + "/")), key=lambda k: len(k.sciezka), default=None)
    if korzen is None:
        raise BladPliku("poza-koszem", "To nie jest wpis kosza.")
    czesci = os.path.relpath(sciezka, korzen.sciezka).split("/")
    nazwa = rozbierz_nazwe(czesci[-1])
    if nazwa is None or any(rozbierz_nazwe(c) is not None for c in czesci[:-1]):
        raise BladPliku("poza-koszem", "To nie jest wpis kosza.")
    rzeczywisty_korzen = os.path.realpath(korzen.sciezka)
    katalog_wpisu = os.path.dirname(sciezka)
    if os.path.realpath(katalog_wpisu) != os.path.join(rzeczywisty_korzen, *czesci[:-1]).rstrip("/"):
        raise BladPliku("poza-koszem", "To nie jest wpis kosza.")
    if not os.path.lexists(sciezka):
        raise _wpis_zniknal()
    return Wpis(korzen, sciezka, czesci[-1], nazwa, korzen.zrodlo("/".join(czesci[:-1])))


def _wpis_zniknal() -> BladPliku:
    return BladPliku("wpis-zniknal", "Ten wpis już zniknął z kosza — kosz opróżnia się automatycznie.")


def _typ(st: os.stat_result) -> str:
    if stat.S_ISDIR(st.st_mode):
        return "katalog"
    if stat.S_ISREG(st.st_mode):
        return "plik"
    return "dowiazanie" if stat.S_ISLNK(st.st_mode) else "inny"


def _wiek_wpisu_s() -> int:
    """Po ilu sekundach od wrzucenia wpis jest kasowany; wartość z samego skryptu czyszczenia, żeby nie rozjechała się z nim."""
    for skrypt in SKRYPTY_CZYSZCZENIA:
        try:
            dopasowanie = re.search(r"^WIEK_MIN=(\d+)\s*$", skrypt.read_text(encoding="utf-8"), re.M)
        except (OSError, UnicodeDecodeError):
            continue
        if dopasowanie:
            return int(dopasowanie.group(1)) * 60
    return WIEK_DOMYSLNY_MIN * 60


def nastepne_czyszczenie() -> int | None:
    for nazwa in NAZWY_CZASOMIERZA:
        try:
            wynik = subprocess.run(["systemctl", "show", nazwa, "--timestamp=unix", "-p", "NextElapseUSecRealtime"],
                                   capture_output=True, text=True, timeout=5, check=False, env=SRODOWISKO_POLECEN, stdin=subprocess.DEVNULL)
        except (OSError, subprocess.TimeoutExpired):
            return None
        termin = termin_z_czasomierza(wynik.stdout) if wynik.returncode == 0 else None
        if termin is not None:
            return termin
    return None


def termin_znikniecia(zmieniono: float, wiek_s: int, nastepne: int | None) -> int | None:
    """Pierwsze uruchomienie czyszczenia, przy którym wpis będzie już starszy niż `wiek_s` (czyszczenie działa raz na dobę)."""
    if nastepne is None:
        return None
    najwczesniej = zmieniono + wiek_s + MARGINES_CZYSZCZENIA_S
    if najwczesniej <= nastepne:
        return nastepne
    return nastepne + math.ceil((najwczesniej - nastepne) / OKRES_CZYSZCZENIA_S) * OKRES_CZYSZCZENIA_S


def _iso(czas: float) -> str:
    return datetime.fromtimestamp(czas, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _elementy_kosza(korzenie: list[Korzen]) -> Iterator[tuple[Korzen, tuple[str, ...], os.DirEntry[str], str | None, os.stat_result | None]]:
    """Wszystkie elementy drzew koszy: wpis ma nazwę i `stat`, katalog pośredni (do którego generator schodzi sam po oddaniu elementu)
    ma `None` w obu polach. Odbiorca może przerwać iterację w dowolnej chwili."""
    for korzen in korzenie:
        stos: list[tuple[str, tuple[str, ...]]] = [(korzen.sciezka, ())]
        while stos:
            katalog, wzgledna = stos.pop()
            # Wpisy są oddawane po jednym, bez listy całego katalogu: płaski katalog kosza ma setki tysięcy wpisów, a lista obiektów DirEntry
            # zajmuje ok. 1,1 KB na wpis (ponad 600 MB przy 570 tys. wpisów na danaco-nexus).
            try:
                with os.scandir(katalog) as elementy:
                    for element in elementy:
                        nazwa = rozbierz_nazwe(element.name)
                        try:
                            jest_katalogiem = element.is_dir(follow_symlinks=False)
                            st = element.stat(follow_symlinks=False) if nazwa is not None else None
                        except OSError:
                            continue
                        if nazwa is None or st is None:
                            yield korzen, wzgledna, element, None, None
                            if jest_katalogiem and len(wzgledna) < MAKS_GLEBOKOSC:
                                stos.append((element.path, (*wzgledna, element.name)))
                            continue
                        yield korzen, wzgledna, element, nazwa, st
            except OSError:
                continue


def _nazwy_wpisow_kosza(korzenie: list[Korzen]) -> Iterator[tuple[Korzen, tuple[str, ...], os.DirEntry[str], str, float]]:
    """Wpisy drzew koszy bez `stat`: nazwa oryginalna i czas usunięcia z nazwy wpisu. Przy ćwierć miliona wpisów odczyt samych nazw jest
    wielokrotnie tańszy niż `stat` każdego z nich, a lista i tak potrzebuje szczegółów tylko najnowszych."""
    for korzen in korzenie:
        stos: list[tuple[str, tuple[str, ...]]] = [(korzen.sciezka, ())]
        while stos:
            katalog, wzgledna = stos.pop()
            try:
                with os.scandir(katalog) as elementy:
                    for element in elementy:
                        czas = czas_z_nazwy(element.name)
                        nazwa = rozbierz_nazwe(element.name) if czas is not None else None
                        if nazwa is not None and czas is not None:
                            yield korzen, wzgledna, element, nazwa, czas
                            continue
                        try:
                            wchodz = element.is_dir(follow_symlinks=False) and len(wzgledna) < MAKS_GLEBOKOSC
                        except OSError:
                            continue
                        if wchodz:
                            stos.append((element.path, (*wzgledna, element.name)))
            except OSError:
                continue


def lista(glowny: Path | None, zasady: ZasadyKosza, szukaj: str | None = None) -> dict[str, Any]:
    """Najnowsze wpisy kosza (do `MAKS_WPISOW_LISTY`), nowsze pierwsze. Kosz bywa większy niż lista, więc zamiast pierwszych wpisów w kolejności
    odczytu katalogu zostają te o największym czasie usunięcia (kopiec o stałym rozmiarze, bez sortowania całego kosza). `szukaj` zawęża
    do wpisów, w których nazwie jest podany tekst (bez rozróżniania wielkości liter), w całym koszu."""
    korzenie = znajdz_korzenie(glowny)
    if zasady.program is None or not korzenie:
        return {"dostepny": False, "wpisy": [], "korzenie": []}
    termin = time.monotonic() + LIMIT_LISTY_S
    wiek_s = _wiek_wpisu_s()
    nastepne = nastepne_czyszczenie()
    wzorzec = szukaj.casefold() if szukaj else None
    kopiec: list[tuple[float, int, Korzen, tuple[str, ...], os.DirEntry[str], str]] = []
    pasuje = 0
    obcieto = False
    for korzen, wzgledna, element, nazwa, czas in _nazwy_wpisow_kosza(korzenie):
        if time.monotonic() > termin:
            obcieto = True
            break
        if wzorzec is not None and wzorzec not in nazwa.casefold():
            continue
        pasuje += 1
        pozycja = (czas, pasuje, korzen, wzgledna, element, nazwa)
        if len(kopiec) < MAKS_WPISOW_LISTY:
            heapq.heappush(kopiec, pozycja)
        elif czas > kopiec[0][0]:
            heapq.heapreplace(kopiec, pozycja)
    wpisy: list[dict[str, Any]] = []
    for czas, _, korzen, wzgledna, element, nazwa in sorted(kopiec, key=lambda x: (x[0], x[1]), reverse=True):
        try:
            st = element.stat(follow_symlinks=False)
        except OSError:
            continue
        katalog_zrodlowy = korzen.zrodlo("/".join(wzgledna))
        wpis: dict[str, Any] = {
            "sciezka": element.path, "nazwa": nazwa, "katalog_zrodlowy": katalog_zrodlowy,
            "zrodlo": os.path.join(katalog_zrodlowy, nazwa), "typ": _typ(st),
            "rozmiar": None if stat.S_ISDIR(st.st_mode) else zajetosc(st, set()), "usunieto": _iso(czas),
            "wygasa": None,
        }
        termin_wpisu = termin_znikniecia(st.st_ctime, wiek_s, nastepne)
        if termin_wpisu is not None:
            wpis["wygasa"] = _iso(termin_wpisu)
        if wpis["typ"] == "dowiazanie":
            try:
                wpis["cel"] = os.readlink(element.path)
            except OSError:
                wpis["cel"] = None
        sciezki.oczysc_wpis(wpis)
        wpisy.append(wpis)
    return {"dostepny": True, "wpisy": wpisy, "obcieto": obcieto or pasuje > len(wpisy), "pasuje": pasuje, "szukaj": szukaj or None,
            "korzenie": [k.sciezka for k in korzenie],
            "teraz": _iso(time.time()), "nastepne_czyszczenie": _iso(nastepne) if nastepne is not None else None}


def rozmiary(parametry: dict[str, Any], glowny: Path | None) -> dict[str, Any]:
    """Miejsce zajęte przez podane wpisy (dla katalogów liczone po wejściu w głąb, w ograniczonym czasie)."""
    sciezki = _lista_tekstow(parametry.get("sciezki"), MAKS_ROZMIARY)
    korzenie = znajdz_korzenie(glowny)
    termin = time.monotonic() + LIMIT_ROZMIARU_S
    wynik: dict[str, int | None] = {}
    przerwane = False
    for tekst in sciezki:
        try:
            wpis = odczytaj_wpis(tekst, korzenie)
            st = os.lstat(wpis.sciezka)
            widziane: set[tuple[int, int]] = set()
            suma = zajetosc(st, widziane)
            if stat.S_ISDIR(st.st_mode):
                suma += rozmiar_drzewa(wpis.sciezka, termin, widziane)
            wynik[tekst] = suma
        except TimeoutError:
            wynik[tekst] = None
            przerwane = True
            break
        except (BladPliku, OSError):
            wynik[tekst] = None
    return {"rozmiary": wynik, "przerwane": przerwane}


def _lista_tekstow(wartosc: Any, maks: int) -> list[str]:
    if not isinstance(wartosc, list) or not wartosc or len(wartosc) > maks or not all(isinstance(x, str) for x in wartosc):
        raise BladPliku("dane-niepoprawne", "Wskaż wpisy kosza.")
    return list(dict.fromkeys(wartosc))


# --- przywracanie ------------------------------------------------------------------------------------------------

def _odczyt_montowan_z_typem() -> list[tuple[int, str, str, str]]:
    """(urządzenie, korzeń w systemie plików, punkt montowania, typ systemu plików) z /proc/self/mountinfo."""
    wynik = []
    try:
        with open("/proc/self/mountinfo", encoding="utf-8", errors="replace") as plik:
            for wiersz in plik:
                przed, _, po = wiersz.partition(" - ")
                pola, dalej = przed.split(), po.split()
                if len(pola) >= 5:
                    glowne, _, poboczne = pola[2].partition(":")
                    wynik.append((os.makedev(int(glowne), int(poboczne)), odkoduj_montowanie(pola[3]), odkoduj_montowanie(pola[4]), dalej[0] if dalej else ""))
    except (OSError, ValueError):
        return []
    return wynik


def odczyt_montowan() -> list[tuple[int, str, str]]:
    """(urządzenie, korzeń w systemie plików, punkt montowania) z /proc/self/mountinfo."""
    return [(dev, korzen, punkt) for dev, korzen, punkt, _ in _odczyt_montowan_z_typem()]


_odczyt_montowan = odczyt_montowan  # dawna nazwa prywatna: używają jej moduły spoza domeny (alias do fali 3)


def _montowanie_sciezki(rzeczywisty: str, urzadzenie: int, montowania: list[tuple[int, str, str]]) -> tuple[int, str, str] | None:
    """Montowanie (urządzenie, korzeń, punkt), przez które prowadzi ścieżka: najdłuższy pasujący punkt montowania urządzenia."""
    najlepsze: tuple[int, str, str] | None = None
    for dev, korzen, punkt in montowania:
        if dev == urzadzenie and (rzeczywisty == punkt or rzeczywisty.startswith(punkt.rstrip("/") + "/")) and (najlepsze is None or len(punkt) > len(najlepsze[2])):
            najlepsze = (dev, korzen, punkt)
    return najlepsze


def _na_systemie_plikow(rzeczywisty: str, urzadzenie: int, montowania: list[tuple[int, str, str]]) -> str | None:
    """Ścieżka katalogu wewnątrz jego systemu plików, niezależna od tego, którym montowaniem się do niego dochodzi."""
    montowanie = _montowanie_sciezki(rzeczywisty, urzadzenie, montowania)
    if montowanie is None:
        return None
    _, korzen, punkt = montowanie
    return os.path.normpath(korzen + "/" + os.path.relpath(rzeczywisty, punkt))


def katalog_przez_montowanie_kosza(stos: contextlib.ExitStack, katalog: Katalog, katalogi_koszy: tuple[str, ...]) -> Katalog | None:
    """Ten sam katalog otwarty przez montowanie kosza, gdy leży na dysku kosza, ale pod innym montowaniem (wiązanym, np. `/danaco` obok
    `/danaco-nexus`); None, gdy już jest na montowaniu kosza albo przez nie nie da się do niego dojść. Ścieżka przeliczona przez
    `/proc/self/mountinfo` (`_na_systemie_plikow`, `wspolne_montowanie`), a otwarty katalog musi mieć tę samą tożsamość i montowanie kosza."""
    st = os.fstat(katalog.fd)
    montowanie_katalogu = sciezki.id_montowania(katalog.fd)
    montowania = odczyt_montowan()
    for sciezka_kosza in katalogi_koszy:
        try:
            kosz = sciezki.otworz_katalog(stos, sciezka_kosza)
        except BladPliku:
            continue
        if os.fstat(kosz.fd).st_dev != st.st_dev:
            continue
        montowanie_kosza = sciezki.id_montowania(kosz.fd)
        if montowanie_kosza == montowanie_katalogu:
            return None
        w_katalogu = _na_systemie_plikow(katalog.rzeczywista, st.st_dev, montowania)
        w_koszu = _na_systemie_plikow(kosz.rzeczywista, st.st_dev, montowania)
        przez_kosz = _montowanie_sciezki(kosz.rzeczywista, st.st_dev, montowania)
        pary = None if None in (w_katalogu, w_koszu, przez_kosz) else wspolne_montowanie([przez_kosz], st.st_dev, w_katalogu, w_koszu)
        if pary is None:
            continue
        try:
            nowy = sciezki.otworz_katalog(stos, pary[0])
        except BladPliku:
            continue
        if os.path.samestat(os.fstat(nowy.fd), st) and sciezki.id_montowania(nowy.fd) == montowanie_kosza:
            return nowy
    return None


def zasady_z_koszami(zasady: ZasadyKosza, korzenie: list[Korzen]) -> ZasadyKosza:
    """Reguły nakładki z tożsamościami i ścieżkami koszy: bez nich usunięcie przez próbkę nie sprawdzi, że wpis trafił do kosza,
    a katalog pod innym montowaniem tego samego dysku nie zostanie otwarty przez montowanie kosza."""
    return dataclasses.replace(zasady, korzenie_kosza=tozsamosci_koszy(korzenie), katalogi_koszy=tuple(k.sciezka for k in korzenie),
                               przez_montowanie_kosza=katalog_przez_montowanie_kosza)


def zasady_serwera(rm_kosz: Path | None, glowny: Path | None) -> ZasadyKosza:
    """Reguły nakładki rm serwera (`rm_kosz`) z koszami znalezionymi od kosza głównego `glowny` — dla każdego usuwania do kosza."""
    return zasady_z_koszami(ZasadyKosza.z_nakladki(rm_kosz), znajdz_korzenie(glowny))


def wspolne_montowanie(montowania: list[tuple[int, str, str]], urzadzenie: int, zrodlo_ws: str, cel_ws: str) -> tuple[str, str] | None:
    """Ścieżki źródła i celu (podanych jako ścieżki w systemie plików) widziane przez jedno montowanie obejmujące oba."""
    for dev, korzen, punkt in sorted(montowania, key=lambda m: len(m[1])):
        podstawa = korzen.rstrip("/")
        if dev == urzadzenie and all(s == podstawa or s.startswith(podstawa + "/") for s in (zrodlo_ws, cel_ws)):
            return (os.path.normpath(os.path.join(punkt, os.path.relpath(zrodlo_ws, korzen))),
                    os.path.normpath(os.path.join(punkt, os.path.relpath(cel_ws, korzen))))
    return None


def sciezki_jednego_montowania(zrodlo: str, katalog_docelowy: str, nazwa: str) -> tuple[str, str] | None:
    """Ścieżki źródła i celu widziane przez jedno wspólne montowanie tego samego systemu plików albo None.

    Przeniesienie między dwoma montowaniami wiązanymi jednego dysku (np. /danaco-trash i /danaco-projects na danaco-server)
    kończy się błędem EXDEV, choć dane leżą na jednym dysku; przez montowanie obejmujące oba miejsca da się je przenieść
    zwykłym przemianowaniem, bez kopiowania."""
    montowania = odczyt_montowan()
    try:
        katalog_zrodla = os.path.realpath(os.path.dirname(zrodlo))
        katalog_celu = os.path.realpath(katalog_docelowy)
        urzadzenie = os.stat(katalog_zrodla).st_dev
        if os.stat(katalog_celu).st_dev != urzadzenie:
            return None
    except OSError:
        return None
    w_zrodle = _na_systemie_plikow(katalog_zrodla, urzadzenie, montowania)
    w_celu = _na_systemie_plikow(katalog_celu, urzadzenie, montowania)
    if w_zrodle is None or w_celu is None:
        return None
    return wspolne_montowanie(montowania, urzadzenie, os.path.join(w_zrodle, os.path.basename(zrodlo)), os.path.join(w_celu, nazwa))


def _zejdz(stos: contextlib.ExitStack, korzen_fd: int, czesci: list[str]) -> int:
    """Schodzi z `korzen_fd` do podkatalogu przez `openat` z `O_NOFOLLOW` na każdym członie; deskryptory zamyka `stos`."""
    fd = korzen_fd
    for czesc in czesci:
        fd = os.open(czesc, FLAGI_KATALOGU, dir_fd=fd)
        stos.callback(os.close, fd)
    return fd


def przemianuj_przez_wspolne_montowanie(katalog_zrodla: str, nazwa_zrodla: str, katalog_celu: str, nazwa_celu: str) -> bool:
    """Przemianowanie między dwoma montowaniami jednego dysku (wiązanymi, np. `/danaco-server` i osobno `/danaco-projects`): zwykłe
    `renameat2` daje wtedy `EXDEV`. Otwieram montowanie obejmujące oba katalogi (`O_PATH`), schodzę do ich odpowiedników przez
    `openat` z `O_NOFOLLOW`, sprawdzam `samestat` z katalogami podanymi (mogą być ścieżkami przez deskryptory) i dopiero wtedy
    przemianowuję. Zwraca False, gdy takiego montowania nie ma albo coś się nie zgadza."""
    try:
        st_zrodla, st_celu = os.stat(katalog_zrodla), os.stat(katalog_celu)
    except OSError:
        return False
    urzadzenie = st_zrodla.st_dev
    if st_celu.st_dev != urzadzenie:
        return False
    montowania = odczyt_montowan()
    w_zrodle = _na_systemie_plikow(os.path.realpath(katalog_zrodla), urzadzenie, montowania)
    w_celu = _na_systemie_plikow(os.path.realpath(katalog_celu), urzadzenie, montowania)
    if w_zrodle is None or w_celu is None:
        return False
    for dev, korzen, punkt in sorted(montowania, key=lambda m: len(m[1])):
        podstawa = korzen.rstrip("/")
        if dev != urzadzenie or not all(p == podstawa or p.startswith(podstawa + "/") for p in (w_zrodle, w_celu)):
            continue
        try:
            with contextlib.ExitStack() as lokalny:
                montowanie_fd = os.open(punkt, FLAGI_KATALOGU)
                lokalny.callback(os.close, montowanie_fd)
                if os.fstat(montowanie_fd).st_dev != urzadzenie:
                    continue
                zrodlowy = _zejdz(lokalny, montowanie_fd, [c for c in os.path.relpath(w_zrodle, podstawa or "/").split("/") if c != "."])
                docelowy = _zejdz(lokalny, montowanie_fd, [c for c in os.path.relpath(w_celu, podstawa or "/").split("/") if c != "."])
                if not (os.path.samestat(os.fstat(zrodlowy), st_zrodla) and os.path.samestat(os.fstat(docelowy), st_celu)):
                    continue
                przemianuj_bez_nadpisania(f"/proc/{os.getpid()}/fd/{zrodlowy}/{nazwa_zrodla}", f"/proc/{os.getpid()}/fd/{docelowy}/{nazwa_celu}")
                return True
        except OSError as blad:
            if blad.errno not in (errno.EXDEV, errno.ENOENT, errno.ELOOP, errno.ENOTDIR, errno.EACCES):
                raise
    return False


def przemianuj_z_obejsciem_exdev(zrodlo: str, cel: str) -> None:
    """`przemianuj_bez_nadpisania`, a przy `EXDEV` (kopia w katalogu roboczym na innym montowaniu niż cel) przez wspólne montowanie."""
    try:
        przemianuj_bez_nadpisania(zrodlo, cel)
    except OSError as blad:
        if blad.errno != errno.EXDEV or not przemianuj_przez_wspolne_montowanie(os.path.dirname(zrodlo), os.path.basename(zrodlo), os.path.dirname(cel), os.path.basename(cel)):
            raise


def _odcisk(sciezka: str, termin: float | None = None) -> tuple[int, int]:
    """(liczba elementów, suma rozmiarów plików) drzewa; służy do wykrycia niepełnej kopii. Po `termin` (czas `time.monotonic()`)
    przerywa przez `TimeoutError`."""
    liczba, suma = 0, 0
    stos = [sciezka]
    while stos:
        if termin is not None and time.monotonic() > termin:
            raise TimeoutError("porównanie drzew trwa zbyt długo")
        biezaca = stos.pop()
        st = os.lstat(biezaca)
        liczba += 1
        if stat.S_ISDIR(st.st_mode):
            with os.scandir(biezaca) as elementy:
                stos.extend(e.path for e in elementy)
        elif stat.S_ISREG(st.st_mode):
            suma += st.st_size
    return liczba, suma


def _uruchom(argumenty: list[str], limit_s: float) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(argumenty, capture_output=True, timeout=limit_s, check=False, stdin=subprocess.DEVNULL, env=SRODOWISKO_POLECEN)


def _usun_na_stale(sciezka: str, limit_s: float = LIMIT_USUWANIA_S) -> None:
    if os.path.lexists(sciezka):
        _uruchom(["/usr/bin/rm", "-rf", "--", sciezka], limit_s)


def _korzen_systemu_plikow(rzeczywisty: str, urzadzenie: int) -> str | None:
    """Punkt montowania, w którym leży korzeń systemu plików urządzenia (korzeń w mountinfo to `/`), albo None. Katalog roboczy
    nie powstaje w montowaniu wiązanym (np. w katalogu `_data` wolumenu Dockera), na systemie plików `/` ani na systemach w pamięci
    (tmpfs). Gdy korzeń jest zamontowany kilka razy, wybieram ten, który zawiera `rzeczywisty`, a w razie braku najkrótszy punkt."""
    try:
        if urzadzenie == os.stat("/").st_dev:
            return None
    except OSError:
        return None
    punkty = [punkt for dev, korzen, punkt, typ in _odczyt_montowan_z_typem()
              if dev == urzadzenie and korzen == "/" and typ not in SYSTEMY_PLIKOW_BEZ_KATALOGU_ROBOCZEGO]
    zawierajace = [p for p in punkty if rzeczywisty == p or rzeczywisty.startswith(p.rstrip("/") + "/")]
    if zawierajace:
        return max(zawierajace, key=len)
    return min(punkty, key=len) if punkty else None


def korzen_dysku_danych(katalog: str) -> str | None:
    """Punkt montowania dysku, na którym leży `katalog` (bez systemu plików `/` i systemów w pamięci), albo None."""
    rzeczywisty = os.path.realpath(katalog)
    try:
        return _korzen_systemu_plikow(rzeczywisty, os.stat(rzeczywisty).st_dev)
    except OSError:
        return None


def _sprzatnij_katalog_roboczy(punkt_fd: int) -> None:
    """Usuwa pusty katalog roboczy po operacji; niepusty (inna operacja trwa albo zostały pozostałości) i już usunięty zostają."""
    try:
        os.rmdir(NAZWA_KATALOGU_ROBOCZEGO, dir_fd=punkt_fd)
    except OSError:
        # Sprzątanie jest dodatkiem do udanej operacji (ENOTEMPTY, ENOENT, brak praw): jego błąd nie może jej unieważnić.
        return


def prywatny_katalog_roboczy(stos: contextlib.ExitStack, katalog_docelowy: str) -> str | None:
    """Prywatny katalog roboczy (`<korzeń systemu plików>/.danaco-diagnostic-robocze`, 0700, właściciel proces) na tym samym systemie
    plików co `katalog_docelowy`; zwraca ścieżkę przez otwarty deskryptor albo None, gdy nie da się go bezpiecznie mieć. Pusty
    katalog jest usuwany przy zamknięciu `stos`. Kopia powstaje tu, a nie w katalogu docelowym, bo tam konto z zapisem mogłoby w
    trakcie `cp` podmienić katalog tymczasowy na dowiązanie. Nie powstaje w korzeniu zapisywalnym dla innych kont (np. /tmp),
    a istniejący katalog, który jest dowiązaniem albo ma inne prawa lub właściciela, nie jest używany."""
    try:
        rzeczywisty = os.path.realpath(katalog_docelowy)
        urzadzenie = os.stat(rzeczywisty).st_dev
        punkt = _korzen_systemu_plikow(rzeczywisty, urzadzenie)
        if punkt is None:
            return None
        for _ in range(PROBY_KATALOGU_ROBOCZEGO):
            with contextlib.ExitStack() as lokalny:
                punkt_fd = os.open(punkt, FLAGI_KATALOGU)
                lokalny.callback(os.close, punkt_fd)
                st_korzenia = os.fstat(punkt_fd)
                if st_korzenia.st_dev != urzadzenie or st_korzenia.st_uid not in (0, os.geteuid()) or st_korzenia.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
                    return None
                with contextlib.suppress(FileExistsError):
                    os.mkdir(NAZWA_KATALOGU_ROBOCZEGO, TRYB_KATALOGU_ROBOCZEGO, dir_fd=punkt_fd)
                try:
                    roboczy_fd = os.open(NAZWA_KATALOGU_ROBOCZEGO, FLAGI_KATALOGU_ROBOCZEGO, dir_fd=punkt_fd)
                except FileNotFoundError:
                    continue  # inna operacja usunęła pusty katalog między założeniem a otwarciem
                st = os.fstat(roboczy_fd)
                if st.st_uid != os.geteuid() or stat.S_IMODE(st.st_mode) != TRYB_KATALOGU_ROBOCZEGO or st.st_dev != urzadzenie:
                    os.close(roboczy_fd)
                    return None
                # Zamykanie `stos` od końca: usunięcie pustego katalogu, zamknięcie jego deskryptora, zamknięcie deskryptora korzenia.
                korzen_dla_stosu = os.dup(punkt_fd)
                stos.callback(os.close, korzen_dla_stosu)
                stos.callback(os.close, roboczy_fd)
                stos.callback(_sprzatnij_katalog_roboczy, korzen_dla_stosu)
                return f"/proc/{os.getpid()}/fd/{roboczy_fd}"
    except OSError:
        return None
    return None


def _katalogi_do_sprawdzenia(rzeczywisty: str) -> list[str]:
    katalogi = [rzeczywisty]
    while katalogi[-1] != "/":
        katalogi.append(os.path.dirname(katalogi[-1]))
    return katalogi


def _wymagaj_zapisu_tylko_dla_wlasciciela(katalog_docelowy: str, opis: str) -> None:
    """Bez prywatnego katalogu roboczego kopia powstaje w katalogu docelowym, co jest bezpieczne tylko wtedy, gdy ani on, ani żaden
    jego przodek nie jest zapisywalny dla nikogo poza kontem procesu i rootem (przodek mógłby zostać podmieniony)."""
    for katalog in _katalogi_do_sprawdzenia(os.path.realpath(katalog_docelowy)):
        st = os.stat(katalog)
        if st.st_uid not in (0, os.geteuid()) or st.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
            raise BladPliku("katalog-niebezpieczny", f"Nie można bezpiecznie skopiować do {opis}: ten katalog albo jego nadrzędny {katalog} jest zapisywalny dla innych kont, a na tym dysku nie ma prywatnego katalogu roboczego.")


def skopiuj_obok(zrodlo: str, katalog_docelowy: str, nazwa: str, *, czynnosc: str, prefiks: str, zniknelo: Callable[[], BladPliku],
                 stos: contextlib.ExitStack, porownaj: bool = True, jeden_system: bool = False, termin: float | None = None,
                 katalog_opis: str | None = None, po_kopii: Callable[[str], None] | None = None) -> str:
    """Kopia drzewa (właściciel, prawa, czasy i atrybuty zachowane) pod nazwą tymczasową w prywatnym katalogu roboczym na
    montowaniu `katalog_docelowy` (`prywatny_katalog_roboczy`); zwraca jej ścieżkę, ważną do zamknięcia `stos`. Kopię trzeba potem
    przemianować do celu (ten sam system plików). Gdy prywatnego katalogu nie da się mieć, kopia powstaje w katalogu docelowym,
    ale tylko jeśli zapis do niego ma wyłącznie konto procesu (inaczej `katalog-niebezpieczny`). Kopiuje po sprawdzeniu miejsca;
    z `porownaj` porównuje drzewo ze źródłem (niepełna kopia to błąd), z `jeden_system` nie wchodzi na inne systemy plików.
    `czynnosc` (np. „przywrócić”) i `katalog_opis` (ścieżka do pokazania zamiast `katalog_docelowy`) trafiają do komunikatów. Jeden
    `termin` (czas `time.monotonic()`, domyślnie godzina od teraz) obejmuje liczenie rozmiaru, `cp` i porównanie drzew; po jego
    przekroczeniu plik tymczasowy jest usuwany, a odmowa ma kod `limit-czasu`. `po_kopii` dostaje ścieżkę kopii przed
    porównaniem drzew; jego błąd przerywa operację i usuwa kopię. Typ kopii musi zgadzać się z typem źródła."""
    termin = time.monotonic() + LIMIT_KOPIOWANIA_S if termin is None else termin
    if time.monotonic() > termin:
        raise BladPliku("limit-czasu", f"Kopiowanie {nazwa} trwa zbyt długo.")
    st = os.lstat(zrodlo)
    widziane: set[tuple[int, int]] = set()
    potrzeba = zajetosc(st, widziane)
    try:
        if stat.S_ISDIR(st.st_mode):
            potrzeba += rozmiar_drzewa(zrodlo, termin, widziane)
    except TimeoutError as blad:
        raise BladPliku("limit-czasu", f"Kopiowanie {nazwa} trwa zbyt długo.") from blad
    wolne = os.statvfs(katalog_docelowy)
    if potrzeba + ZAPAS_MIEJSCA_B > wolne.f_bavail * wolne.f_frsize:
        raise BladPliku("brak-miejsca", f"Za mało miejsca na dysku w {katalog_opis or katalog_docelowy}, żeby {czynnosc} {nazwa}. Zwolnij miejsce i spróbuj jeszcze raz.")
    roboczy = prywatny_katalog_roboczy(stos, katalog_docelowy)
    if roboczy is None:
        _wymagaj_zapisu_tylko_dla_wlasciciela(katalog_docelowy, katalog_opis or katalog_docelowy)
        roboczy = katalog_docelowy
    tymczasowy = os.path.join(roboczy, f"{prefiks}-{os.getpid()}-{secrets.token_hex(4)}")
    polecenie = ["/usr/bin/cp", "-a", "--reflink=auto", *(["--one-file-system"] if jeden_system else []), "--", zrodlo, tymczasowy]
    try:
        wynik = _uruchom(polecenie, max(1.0, termin - time.monotonic()))
        if not os.path.lexists(zrodlo):
            raise zniknelo()
        if wynik.returncode != 0 or stat.S_IFMT(os.lstat(tymczasowy).st_mode) != stat.S_IFMT(st.st_mode):
            raise BladPliku("kopiowanie-nieudane", f"Nie udało się skopiować {nazwa}.")
        if po_kopii is not None:
            po_kopii(tymczasowy)
        if porownaj and _odcisk(tymczasowy, termin) != _odcisk(zrodlo, termin):
            raise BladPliku("kopiowanie-nieudane", f"Nie udało się skopiować {nazwa}.")
    except (subprocess.TimeoutExpired, TimeoutError) as blad:
        _usun_na_stale(tymczasowy, LIMIT_SPRZATANIA_S)
        raise BladPliku("limit-czasu", f"Kopiowanie {nazwa} trwa zbyt długo.") from blad
    except BaseException:
        _usun_na_stale(tymczasowy, LIMIT_SPRZATANIA_S)
        raise
    return tymczasowy


def _skopiuj(zrodlo: str, katalog_docelowy: Katalog, nazwa: str, stos: contextlib.ExitStack) -> str:
    return skopiuj_obok(zrodlo, katalog_docelowy.dostep(), nazwa, czynnosc="przywrócić", prefiks=".danaco-przywracanie", zniknelo=_wpis_zniknal,
                        stos=stos, katalog_opis=katalog_docelowy.rzeczywista)


def _urzadzenie(fd: int) -> int:
    return os.fstat(fd).st_dev


def _niezamontowany_punkt(katalog: str) -> str | None:
    """Punkt montowania z /etc/fstab, który nie jest teraz zamontowany, a leży na drodze do `katalog` (on sam albo przodek)."""
    try:
        wiersze = PLIK_FSTAB.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None
    zamontowane = {punkt for _, _, punkt in odczyt_montowan()}
    for wiersz in wiersze:
        pola = wiersz.split("#", 1)[0].split()
        if len(pola) < 2 or not pola[1].startswith("/") or pola[1] == "/":
            continue
        punkt = os.path.normpath(odkoduj_montowanie(pola[1]))
        if punkt not in zamontowane and (katalog == punkt or katalog.startswith(punkt + "/")):
            return punkt
    return None
