"""Bezpieczne ścieżki i obiekty krytyczne serwera: normalizacja ścieżek i nazw, katalogi otwierane bez podążania za dowiązaniami
(`Katalog`, `otworz_katalog`), tożsamości wpisów i przodków, rozpoznanie wpisów krytycznych po tekście i po obiekcie (`ZbiorKrytycznych`),
polskie odmowy z błędów systemu (`odmowa_systemu`), zapis obok z podmianą (`_zapisz_obok`) i przemianowanie bez nadpisania.

Prymitywy wydzielone z eksploratora plików (`domeny/pliki/eksplorator.py`): korzysta z nich ponad dwadzieścia modułów, które nie potrzebują
operacji eksploratora. `BladPliku` dziedziczy tu wprost z `Exception`; docelowo `BladPliku(BladAkcji)` w `rdzen/bledy.py` — do fali 2,
bo `BladAkcji` leży dziś w `uwierzytelnianie.py` w korzeniu pakietu, a warstwa wspólna nie importuje domen.
"""

import contextlib
import ctypes
import errno
import fnmatch
import grp
import json
import os
import pwd
import re
import stat
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, BinaryIO

MAKS_DLUGOSC_SCIEZKI = 4096


MAKS_DLUGOSC_NAZWY = 255


KAWALEK_B = 1024 * 1024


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


Tozsamosc = tuple[int, int]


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
        raise odmowa_systemu(blad, sciezka) from blad
    stos.callback(os.close, fd)
    rzeczywista = os.readlink(f"/proc/{os.getpid()}/fd/{fd}")
    if rzeczywista.endswith(SUFIKS_USUNIETEGO):
        raise BladPliku("nie-ma", f"Nie ma katalogu {sciezka}.")
    return Katalog(fd, rzeczywista)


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
            raise odmowa_systemu(blad, "katalog nadrzędny") from blad
        if wynik and tozsamosc(obecny) == tozsamosc(wynik[-1]):
            return wynik
        wynik.append(obecny)
    raise BladPliku("sciezka-niepoprawna", "Niepoprawna ścieżka.")


def przodkowie(katalog: int | str) -> list[Tozsamosc]:
    """Tożsamości katalogu i jego przodków (patrz `_staty_przodkow`)."""
    return [tozsamosc(st) for st in _staty_przodkow(katalog)]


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
        raise odmowa_systemu(blad, p) from blad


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


def odmowa_systemu(blad: OSError, p: str) -> BladPliku:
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


def oczysc_wpis(wpis: dict[str, Any]) -> None:
    """Nazwa (i cel dowiązania) z bajtami spoza UTF-8 trafia na stronę z U+FFFD i znacznikiem `nieczytelna`: takiego wpisu nie da się
    wskazać w żądaniu, więc strona nie oferuje na nim działań."""
    for pole in ("nazwa", "sciezka", "cel", "katalog_zrodlowy", "zrodlo"):
        if isinstance(wpis.get(pole), str) and nieczytelny_tekst(wpis[pole]):
            wpis[pole] = czytelny_tekst(wpis[pole])
            wpis["nieczytelna"] = True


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


def przemianuj_bez_nadpisania(zrodlo: str, cel: str) -> None:
    """Przemianowanie, które nie nadpisze istniejącego celu nawet wtedy, gdy ktoś utworzy go tuż przed nami (`renameat2` z `RENAME_NOREPLACE`).
    Ścieżki przez deskryptor (`Katalog.dostep`) wskazują dokładnie otwarte katalogi. Ograniczenie: system plików bez `RENAME_NOREPLACE`
    (`EINVAL`/`ENOSYS`: część FUSE, NFS, starsze jądra) dostaje drogę zapasową `lexists` + `rename`, w której między sprawdzeniem a
    przemianowaniem cel może powstać i zostać nadpisany — na dyskach serwerów Danaco (ext4, xfs) ta droga nie jest używana."""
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


def id_montowania(fd: int) -> str | None:
    try:
        with open(f"/proc/self/fdinfo/{fd}", encoding="ascii") as plik:
            for wiersz in plik:
                if wiersz.startswith("mnt_id:"):
                    return wiersz.split(":", 1)[1].strip()
    except OSError:
        return None
    return None


def punkt_montowania(katalog: Katalog, nazwa: str) -> bool:
    try:
        wpis = os.open(nazwa, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=katalog.fd)
    except OSError:
        return False
    try:
        return id_montowania(wpis) != id_montowania(katalog.fd)
    finally:
        os.close(wpis)


# Dawne nazwy prywatne, których używają inne moduły (aliasy do fali 3).
_odmowa_systemu = odmowa_systemu
_id_montowania = id_montowania
_punkt_montowania = punkt_montowania
_oczysc_wpis = oczysc_wpis
