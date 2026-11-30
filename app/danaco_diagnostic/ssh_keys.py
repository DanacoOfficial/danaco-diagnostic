# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Pliki authorized_keys i drop-iny sshd: rozbiór wierszy, odciski, różnica ze wzorcem i atomowy zapis.

Treść klucza publicznego (część base64) służy tylko do policzenia odcisku i do zapisu wiersza z powrotem do pliku;
do odpowiedzi strony, komunikatów i dziennika trafiają wyłącznie odcisk, typ, komentarz i opcje.
"""

import base64
import binascii
import errno
import hashlib
import os
import secrets
import stat
import unicodedata
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from pathlib import Path

from . import explorer as eksplorator

MAKS_ROZMIAR_PLIKU_B = 1024 * 1024
PREFIKSY_TYPOW = ("ssh-", "ecdsa-", "sk-")
OPCJE_ADRESU = "from"
NAZWA_KATALOGU_SSH = ".ssh"
NAZWA_PLIKU_KLUCZY = "authorized_keys"


class NiebezpiecznaSciezka(OSError):
    """Ścieżka konta jest dowiązaniem symbolicznym albo nie jest zwykłym katalogiem lub plikiem; komunikat jest po polsku."""


def zawiera_znaki_sterujace(tekst: str) -> bool:
    """Znaki sterujące i separatory wierszy (poza tabulatorem), które pozwoliłyby dopisać do pliku kluczy dodatkowy wiersz."""
    return any(unicodedata.category(z) in ("Cc", "Zl", "Zp") and z != "\t" for z in tekst)


def _wiersze(tekst: str) -> list[str]:
    """Wiersze tak, jak dzieli je sshd: tylko po \\n (str.splitlines rozcinałoby też na \\x0b, \\x1c, \\u2028 i innych)."""
    wiersze = tekst.split("\n")
    if wiersze and wiersze[-1] == "":
        wiersze.pop()
    return wiersze


@dataclass(frozen=True)
class Klucz:
    wiersz: str
    opcje: str
    typ: str
    odcisk: str
    komentarz: str

    @property
    def nazwy_opcji(self) -> list[str]:
        """Nazwy opcji bez wartości, np. ["restrict"] albo ["from", "no-agent-forwarding"]."""
        return [opcja.split("=", 1)[0] for opcja in podziel_opcje(self.opcje)]

    @property
    def ogranicza_adres(self) -> bool:
        return OPCJE_ADRESU in self.nazwy_opcji


def podziel_na_tokeny(wiersz: str, maks: int) -> list[str]:
    """Dzieli wiersz na białych znakach poza cudzysłowami; ostatni token zawiera resztę wiersza (komentarz)."""
    tokeny: list[str] = []
    biezacy: list[str] = []
    w_cudzyslowie = False
    przeskocz = False
    for i, znak in enumerate(wiersz):
        if przeskocz:
            przeskocz = False
            biezacy.append(znak)
            continue
        if znak == "\\" and w_cudzyslowie:
            przeskocz = True
            biezacy.append(znak)
        elif znak == '"':
            w_cudzyslowie = not w_cudzyslowie
            biezacy.append(znak)
        elif znak in " \t" and not w_cudzyslowie:
            if biezacy:
                tokeny.append("".join(biezacy))
                biezacy = []
                if len(tokeny) == maks - 1:
                    reszta = wiersz[i + 1:].strip()
                    if reszta:
                        tokeny.append(reszta)
                    return tokeny
        else:
            biezacy.append(znak)
    if biezacy:
        tokeny.append("".join(biezacy))
    return tokeny


def podziel_opcje(opcje: str) -> list[str]:
    """Opcje oddzielone przecinkami poza cudzysłowami."""
    wynik: list[str] = []
    biezaca: list[str] = []
    w_cudzyslowie = False
    for znak in opcje:
        if znak == '"':
            w_cudzyslowie = not w_cudzyslowie
        if znak == "," and not w_cudzyslowie:
            wynik.append("".join(biezaca))
            biezaca = []
        else:
            biezaca.append(znak)
    if biezaca:
        wynik.append("".join(biezaca))
    return [o for o in wynik if o]


def _typ_klucza(token: str) -> bool:
    return token.startswith(PREFIKSY_TYPOW)


def odcisk_klucza(tresc_base64: str) -> str | None:
    try:
        surowy = base64.b64decode(tresc_base64, validate=True)
    except (binascii.Error, ValueError):
        return None
    if not surowy:
        return None
    return "SHA256:" + base64.b64encode(hashlib.sha256(surowy).digest()).decode("ascii").rstrip("=")


def rozbierz_wiersz(wiersz: str) -> Klucz | None:
    """Klucz z jednego wiersza authorized_keys; None dla pustego wiersza, komentarza i wiersza, którego sshd by nie przyjął."""
    wiersz = wiersz.strip()
    if not wiersz or wiersz.startswith("#"):
        return None
    pierwszy = podziel_na_tokeny(wiersz, 2)[0]
    opcje = "" if _typ_klucza(pierwszy) else pierwszy
    tokeny = podziel_na_tokeny(wiersz[len(opcje):].strip(), 3)
    if len(tokeny) < 2 or not _typ_klucza(tokeny[0]):
        return None
    odcisk = odcisk_klucza(tokeny[1])
    if odcisk is None:
        return None
    return Klucz(wiersz=wiersz, opcje=opcje, typ=tokeny[0], odcisk=odcisk, komentarz=tokeny[2] if len(tokeny) > 2 else "")


def rozbierz(tekst: str) -> list[Klucz]:
    return [klucz for wiersz in _wiersze(tekst) if (klucz := rozbierz_wiersz(wiersz)) is not None]


@dataclass(frozen=True)
class RoznicaKluczy:
    brakujace: tuple[Klucz, ...]
    # Para: wiersze wzorca danego klucza i jego obecne wiersze o innych opcjach.
    zmienione: tuple[tuple[tuple[Klucz, ...], tuple[Klucz, ...]], ...]
    obce: tuple[Klucz, ...]

    @property
    def do_naprawy(self) -> bool:
        return bool(self.brakujace or self.zmienione)

    @property
    def zgodne(self) -> bool:
        return not (self.brakujace or self.zmienione or self.obce)


def _wedlug_odcisku(klucze: list[Klucz]) -> dict[str, list[Klucz]]:
    wynik: dict[str, list[Klucz]] = {}
    for klucz in klucze:
        wynik.setdefault(klucz.odcisk, []).append(klucz)
    return wynik


def roznica(wzorzec: list[Klucz], obecne: list[Klucz]) -> RoznicaKluczy:
    """Różnica „stan względem wzorca”: klucz o danym odcisku jest brakujący, ma zmienione opcje albo jest obcy."""
    we_wzorcu = _wedlug_odcisku(wzorzec)
    w_stanie = _wedlug_odcisku(obecne)
    brakujace: list[Klucz] = []
    zmienione: list[tuple[tuple[Klucz, ...], tuple[Klucz, ...]]] = []
    for odcisk, oczekiwane in we_wzorcu.items():
        biezace = w_stanie.get(odcisk)
        if biezace is None:
            brakujace.extend(oczekiwane)
            continue
        opcje_oczekiwane = {k.opcje for k in oczekiwane}
        opcje_biezace = {k.opcje for k in biezace}
        if opcje_oczekiwane != opcje_biezace:
            zmienione.append((tuple(oczekiwane), tuple(biezace)))
    obce = [k for odcisk, grupa in w_stanie.items() if odcisk not in we_wzorcu for k in grupa]
    return RoznicaKluczy(tuple(brakujace), tuple(zmienione), tuple(obce))


def przywroc_klucze(tekst: str, wzorzec: list[Klucz]) -> str:
    """Treść pliku po przywróceniu: dodaje brakujące wiersze wzorca i poprawia opcje. Obcych kluczy nie rusza.

    Wiersze, komentarze i kolejność obecnych kluczy zostają; usuwane są tylko wiersze znanego klucza z opcjami innymi niż we wzorcu.
    """
    opcje_wzorca: dict[str, set[str]] = {}
    for klucz in wzorzec:
        opcje_wzorca.setdefault(klucz.odcisk, set()).add(klucz.opcje)
    zostaja: list[str] = []
    obecne: set[tuple[str, str]] = set()
    for wiersz in _wiersze(tekst):
        klucz = rozbierz_wiersz(wiersz)
        if klucz is not None and klucz.odcisk in opcje_wzorca and klucz.opcje not in opcje_wzorca[klucz.odcisk]:
            continue
        if klucz is not None:
            obecne.add((klucz.odcisk, klucz.opcje))
        zostaja.append(wiersz)
    dodane = []
    for klucz in wzorzec:
        if (klucz.odcisk, klucz.opcje) not in obecne:
            obecne.add((klucz.odcisk, klucz.opcje))
            dodane.append(klucz.wiersz)
    wiersze = zostaja + dodane
    return "\n".join(wiersze) + "\n" if wiersze else ""


def usun_klucz(tekst: str, odcisk: str) -> str:
    """Treść pliku bez wierszy klucza o podanym odcisku (pozostałe wiersze i komentarze bez zmian)."""
    zostaja = [w for w in _wiersze(tekst) if (k := rozbierz_wiersz(w)) is None or k.odcisk != odcisk]
    return "\n".join(zostaja) + "\n" if zostaja else ""


def _odmowa_dowiazania(sciezka: str) -> NiebezpiecznaSciezka:
    return NiebezpiecznaSciezka(
        f"{sciezka} jest dowiązaniem symbolicznym albo nie jest zwykłym katalogiem lub plikiem. Nie podążam za nim, bo mógłby prowadzić poza konto.",
    )


def _otworz_bez_dowiazan(nazwa: str, flagi: int, *, dir_fd: int | None = None, opis: str) -> int:
    try:
        return os.open(nazwa, flagi | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=dir_fd)
    except OSError as blad:
        if blad.errno in (errno.ELOOP, errno.ENOTDIR):
            raise _odmowa_dowiazania(opis) from blad
        raise


@contextmanager
def katalog_ssh_konta(katalog_domowy: Path, uid: int, gid: int, utworz: bool = False) -> Iterator[int | None]:
    """Deskryptor katalogu `.ssh` konta albo None, gdy go nie ma (i nie kazano go utworzyć).

    Katalog domowy jest otwierany od korzenia człon po członie bez podążania za dowiązaniami (`eksplorator.otworz_katalog` bez
    rozwijania dowiązań), `.ssh` względem niego, a wszystkie dalsze operacje idą względem deskryptora, więc nikt nie podstawi
    dowiązania prowadzącego do plików innego konta (np. `.ssh -> /root/.ssh` albo katalog nadrzędny domu podmieniony na dowiązanie).
    """
    flagi = os.O_RDONLY | os.O_DIRECTORY
    with ExitStack() as stos:
        try:
            dom = eksplorator.otworz_katalog(stos, str(katalog_domowy), rozwin_dowiazania=False).fd
        except eksplorator.BladPliku as blad:
            if blad.kod == "nie-ma" and not utworz:
                yield None
                return
            if blad.kod in ("dowiazanie", "nie-katalog"):
                raise _odmowa_dowiazania(str(katalog_domowy)) from blad
            raise blad.__cause__ if isinstance(blad.__cause__, OSError) else NiebezpiecznaSciezka(blad.komunikat) from blad
        sciezka = f"{katalog_domowy}/{NAZWA_KATALOGU_SSH}"
        try:
            ssh = _otworz_bez_dowiazan(NAZWA_KATALOGU_SSH, flagi, dir_fd=dom, opis=sciezka)
        except FileNotFoundError:
            if not utworz:
                yield None
                return
            os.mkdir(NAZWA_KATALOGU_SSH, 0o700, dir_fd=dom)
            ssh = _otworz_bez_dowiazan(NAZWA_KATALOGU_SSH, flagi, dir_fd=dom, opis=sciezka)
            os.fchown(ssh, uid, gid)
        try:
            yield ssh
        finally:
            os.close(ssh)


def przeczytaj_w_katalogu(katalog_fd: int, nazwa: str, opis: str) -> bytes | None:
    """Zawartość zwykłego pliku z katalogu o podanym deskryptorze albo None, gdy go nie ma; dowiązanie to odmowa."""
    try:
        deskryptor = _otworz_bez_dowiazan(nazwa, os.O_RDONLY | os.O_NONBLOCK, dir_fd=katalog_fd, opis=opis)
    except FileNotFoundError:
        return None
    with os.fdopen(deskryptor, "rb") as plik:
        if not stat.S_ISREG(os.fstat(plik.fileno()).st_mode):
            raise _odmowa_dowiazania(opis)
        return _ogranicz_rozmiar(plik.read(MAKS_ROZMIAR_PLIKU_B + 1), opis)


def popraw_prawa_pliku(katalog_fd: int, nazwa: str, uid: int, gid: int, tryb: int, opis: str) -> None:
    """Ustawia właściciela i prawa istniejącego zwykłego pliku przez deskryptor, nie przez ścieżkę."""
    try:
        deskryptor = _otworz_bez_dowiazan(nazwa, os.O_RDONLY | os.O_NONBLOCK, dir_fd=katalog_fd, opis=opis)
    except FileNotFoundError:
        return
    with os.fdopen(deskryptor, "rb") as plik:
        wpis = os.fstat(plik.fileno())
        if not stat.S_ISREG(wpis.st_mode):
            raise _odmowa_dowiazania(opis)
        if wpis.st_nlink > 1:
            # twarde dowiązanie mogłoby wskazywać plik innego konta, któremu zmiana właściciela oddałaby go kontu
            raise NiebezpiecznaSciezka(f"{opis} ma kilka twardych dowiązań. Nie zmieniam jego właściciela, bo mógłby to być plik innego konta.")
        os.fchown(plik.fileno(), uid, gid)
        os.fchmod(plik.fileno(), tryb)


def usun_w_katalogu(katalog_fd: int, nazwa: str) -> None:
    """Usuwa wpis (sam plik albo dowiązanie, nigdy cel dowiązania); brak wpisu nie jest błędem."""
    try:
        os.unlink(nazwa, dir_fd=katalog_fd)
    except FileNotFoundError:
        pass


def zapisz_atomowo_w_katalogu(katalog_fd: int, nazwa: str, tresc: bytes, uid: int, gid: int, tryb: int) -> None:
    """Zapis przez plik tymczasowy w katalogu o podanym deskryptorze i podmianę; właściciel i prawa ustawione przed podmianą.

    Plik tymczasowy kończy się na `.tmp`, więc sshd (Include `*.conf`) go nie wczyta, a przy błędzie jest usuwany.
    """
    tymczasowy = f".{nazwa}.{secrets.token_hex(6)}.tmp"
    deskryptor = os.open(tymczasowy, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=katalog_fd)
    try:
        with os.fdopen(deskryptor, "wb") as plik:
            os.fchown(plik.fileno(), uid, gid)
            os.fchmod(plik.fileno(), tryb)
            plik.write(tresc)
            plik.flush()
            os.fsync(plik.fileno())
        os.replace(tymczasowy, nazwa, src_dir_fd=katalog_fd, dst_dir_fd=katalog_fd)
    except BaseException:
        usun_w_katalogu(katalog_fd, tymczasowy)
        raise
    os.fsync(katalog_fd)


def zapisz_atomowo(sciezka: Path, tresc: bytes, uid: int, gid: int, tryb: int) -> None:
    """Zapis atomowy pliku w katalogu systemowym lub programu (wzorzec, sshd_config.d); katalog nadrzędny wskazuje root."""
    katalog = os.open(sciezka.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        zapisz_atomowo_w_katalogu(katalog, sciezka.name, tresc, uid, gid, tryb)
    finally:
        os.close(katalog)


def _ogranicz_rozmiar(tresc: bytes, opis: str) -> bytes:
    if len(tresc) > MAKS_ROZMIAR_PLIKU_B:
        raise OSError(f"Plik {opis} jest zbyt duży (limit {MAKS_ROZMIAR_PLIKU_B // 1024} KiB).")
    return tresc


def przeczytaj_plik(sciezka: Path) -> bytes | None:
    """Zawartość pliku (wzorzec, ustawienia) albo None, gdy go nie ma; zbyt duży plik to błąd, nie cichy skrót."""
    try:
        with sciezka.open("rb") as plik:
            tresc = plik.read(MAKS_ROZMIAR_PLIKU_B + 1)
    except FileNotFoundError:
        return None
    return _ogranicz_rozmiar(tresc, str(sciezka))
