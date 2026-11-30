# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Edytor plików: operacje na serwerze docelowym i funkcje czyste (różnice, suma, ochrona, formatowanie).

Operacje `edytor-stan`, `edytor-przygotuj` i `edytor-zapisz` działają jak reszta eksploratora (`danaco-diagnostic pliki <operacja> -`, jako root,
parametry w pierwszym wierszu wejścia, treść pliku w dalszych bajtach):

- `edytor-stan` — wersja pliku na dysku, możliwość zapisu i ochrona; tanie, wołane co kilkanaście sekund, żeby wykryć zmianę pliku w trakcie edycji;
- `edytor-przygotuj` — nic nie zapisuje: podgląd różnic między plikiem na dysku a nową treścią, wykrycie konfliktu, sumy przed i po;
- `edytor-zapisz` — poprzednia wersja trafia do kosza (kopia obok pliku przenoszona nakładką rm), nowa treść jest zapisywana tą samą drogą co w eksploratorze
  (kontrola wersji, sprawdzenie plików krytycznych programem narzędziowym, atomowa podmiana), a na końcu plik jest czytany ponownie i porównywany sumą SHA-256.

Poprzednia wersja w koszu jest warunkiem zapisu. Serwer bez kosza (albo ścieżka poza zakresem nakładki) odmawia kodem `bez-kosza`; zapis bez kopii
wymaga osobnego, jawnego parametru `bez_kopii`.
"""

import contextlib
import difflib
import fcntl
import fnmatch
import hashlib
import json
import os
import re
import stat
import struct
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, BinaryIO

from . import explorer as eksplorator
from .explorer import BladPliku, ZasadyKosza
from .trash_entries import w_koszu, zasady_z_koszami, znajdz_korzenie

OPERACJE = ("edytor-stan", "edytor-przygotuj", "edytor-zapisz")
MAKS_TEKST_B = eksplorator.MAKS_TEKST_B
# Pliki, których zapis wymaga ponownego hasła (wzorce `fnmatch` względem ścieżki z żądania i ścieżki rzeczywistej; `*` obejmuje też `/`).
CHRONIONE_DOMYSLNE = ("/etc/*", "settings.json", "*/settings.json")
MAKS_WIERSZY_ROZNIC = 4000
MAKS_WIERSZY_DO_PORZADNEGO_DIFFU = 60000
KONTEKST_ROZNIC = 3
FS_IOC_GETFLAGS = 0x80086601
FS_IMMUTABLE_FL = 0x00000010
WZOR_WERSJI = eksplorator.WZORZEC_WERSJI
WZOR_SUMY = re.compile(r"^[0-9a-f]{64}$")
SEPARATORY = {"lf": "LF", "crlf": "CRLF", "cr": "CR", "mieszane": "mieszane"}


# --- funkcje czyste -----------------------------------------------------------------------------------------------

def suma_sha256(dane: bytes) -> str:
    return hashlib.sha256(dane).hexdigest()


def separator(tekst: str) -> str:
    """Zakończenia wierszy tekstu: `lf`, `crlf`, `cr` albo `mieszane`; tekst bez zakończeń to `lf`."""
    crlf = tekst.count("\r\n")
    cr = tekst.count("\r") - crlf
    lf = tekst.count("\n") - crlf
    rodzaje = [nazwa for nazwa, ile in (("crlf", crlf), ("cr", cr), ("lf", lf)) if ile > 0]
    if len(rodzaje) > 1:
        return "mieszane"
    return rodzaje[0] if rodzaje else "lf"


def _wiersze(tekst: str) -> list[str]:
    return tekst.splitlines()


def _roznice_proste(przed: list[str], po: list[str]) -> list[str]:
    """Jeden blok zmian z pominięciem wspólnego początku i końca: tani zamiennik dla bardzo długich plików (poprawny, choć mniej dokładny)."""
    poczatek = 0
    while poczatek < min(len(przed), len(po)) and przed[poczatek] == po[poczatek]:
        poczatek += 1
    koniec = 0
    while koniec < min(len(przed), len(po)) - poczatek and przed[len(przed) - 1 - koniec] == po[len(po) - 1 - koniec]:
        koniec += 1
    a, b = przed[poczatek:len(przed) - koniec], po[poczatek:len(po) - koniec]
    if not a and not b:
        return []
    pierwszy = max(0, poczatek - KONTEKST_ROZNIC)
    przed_kontekst = przed[pierwszy:poczatek]
    po_kontekst = przed[len(przed) - koniec:len(przed) - koniec + KONTEKST_ROZNIC]
    wiersze = [f"@@ -{pierwszy + 1},{len(przed_kontekst) + len(a) + len(po_kontekst)} +{pierwszy + 1},{len(przed_kontekst) + len(b) + len(po_kontekst)} @@"]
    wiersze += [" " + x for x in przed_kontekst] + ["-" + x for x in a] + ["+" + x for x in b] + [" " + x for x in po_kontekst]
    return wiersze


def roznice(przed: str, po: str) -> dict[str, Any]:
    """Różnice w postaci zunifikowanej (`@@ -a,b +c,d @@`, wiersze ` `, `+`, `-`), czytane przez widok różnic strony.

    `dodane` i `usuniete` liczą wszystkie wiersze, a `tekst` jest ucinany do `MAKS_WIERSZY_ROZNIC` (`przyciete`). Zakończenie ostatniego wiersza
    i rodzaj zakończeń wierszy raportują osobne pola, bo `splitlines` ich nie pokazuje."""
    a, b = _wiersze(przed), _wiersze(po)
    if len(a) + len(b) > MAKS_WIERSZY_DO_PORZADNEGO_DIFFU:
        wiersze = _roznice_proste(a, b)
    else:
        wiersze = [w for w in difflib.unified_diff(a, b, n=KONTEKST_ROZNIC, lineterm="") if not w.startswith(("--- ", "+++ "))]
    dodane = sum(1 for w in wiersze if w.startswith("+") and not w.startswith("@@"))
    usuniete = sum(1 for w in wiersze if w.startswith("-") and not w.startswith("@@"))
    przyciete = len(wiersze) > MAKS_WIERSZY_ROZNIC
    return {
        "tekst": "\n".join(wiersze[:MAKS_WIERSZY_ROZNIC]), "dodane": dodane, "usuniete": usuniete, "przyciete": przyciete,
        "separator_przed": separator(przed), "separator_po": separator(po),
        "koniec_wiersza_przed": przed.endswith(("\n", "\r")) or not przed, "koniec_wiersza_po": po.endswith(("\n", "\r")) or not po,
        "bez_zmian": przed == po,
    }


def ochrona(sciezka: str, rzeczywista: str | None, wzorce: tuple[str, ...] | list[str] | None = None) -> str | None:
    """Powód ochrony pliku hasłem (`wzorzec`, `krytyczny:<rodzaj>`) albo None. Sprawdza ścieżkę z żądania i rzeczywistą (dowiązanie do `/etc` też chroni)."""
    kandydaci = [s for s in (sciezka, rzeczywista) if s]
    for wzorzec in (wzorce if wzorce else CHRONIONE_DOMYSLNE):
        if any(fnmatch.fnmatchcase(k, wzorzec) for k in kandydaci):
            return "ustawienia" if wzorzec.endswith("settings.json") else "etc" if wzorzec.startswith("/etc") else "wzorzec"
    for kandydat in kandydaci:
        rodzaj = eksplorator.rodzaj_pliku_krytycznego(kandydat)
        if rodzaj is not None:
            return f"krytyczny:{rodzaj}"
    return None


# --- formatowanie JSON i YAML --------------------------------------------------------------------------------------

def _wciecie_json(tekst: str) -> int:
    for wiersz in tekst.splitlines():
        spacje = len(wiersz) - len(wiersz.lstrip(" "))
        if spacje and wiersz.strip() and "\t" not in wiersz[:spacje]:
            return min(spacje, 8)
    return 2


def formatuj(sciezka: str, tresc: str) -> dict[str, Any]:
    """Sformatowana treść pliku JSON albo YAML i wynik kontroli składni; inne pliki wracają bez zmian z `rodzaj: None`.

    JSON: wcięcie jak w pliku (domyślnie 2 spacje), kolejność kluczy bez zmian, polskie znaki bez ucieczek, jeden znak nowego wiersza na końcu.
    YAML: komentarze, kolejność i styl zostają — usuwane są tylko spacje na końcach wierszy, `\\r` i nadmiarowe puste wiersze na końcu pliku,
    o ile wynik daje te same dane (porównanie wczytanych dokumentów)."""
    bajty = tresc.encode("utf-8")
    from . import syntax_check as kontrola_skladni
    rodzaj = kontrola_skladni.rodzaj_kontroli(sciezka, bajty)
    wynik: dict[str, Any] = {"rodzaj": rodzaj if rodzaj in ("json", "yaml") else None, "tresc": tresc, "zmieniono": False, "blad": None, "pominieta": None}
    if wynik["rodzaj"] is None:
        return wynik
    kontrola = kontrola_skladni.sprawdz(sciezka, bajty)
    if kontrola.get("pominieta"):
        wynik["pominieta"] = kontrola["pominieta"]
    if not kontrola.get("ok"):
        wynik["blad"] = {k: kontrola[k] for k in ("komunikat", "wiersz", "kolumna") if k in kontrola}
        return wynik
    if rodzaj == "json":
        dane = json.loads(tresc)
        nowa = json.dumps(dane, indent=_wciecie_json(tresc), ensure_ascii=False) + "\n"
        if json.loads(nowa) != dane:
            wynik["blad"] = {"komunikat": "Formatowanie zmieniłoby dane, więc go nie wykonano."}
            return wynik
    else:
        nowa = _normalizuj_yaml(tresc)
    wynik["tresc"] = nowa
    wynik["zmieniono"] = nowa != tresc
    return wynik


def _normalizuj_yaml(tresc: str) -> str:
    try:
        import yaml
    except ImportError:
        return tresc
    oryginal = list(yaml.safe_load_all(tresc))
    bez_cr = tresc.replace("\r\n", "\n").replace("\r", "\n")
    koniec = bez_cr.rstrip("\n") + "\n" if bez_cr.strip() else bez_cr
    pelna = "\n".join(w.rstrip(" \t") for w in bez_cr.split("\n")).rstrip("\n") + "\n" if bez_cr.strip() else bez_cr
    for kandydat in (pelna, koniec):
        try:
            if list(yaml.safe_load_all(kandydat)) == oryginal:
                return kandydat
        except yaml.YAMLError:
            continue
    return tresc


# --- operacje na serwerze docelowym ---------------------------------------------------------------------------------

def _wersja_albo_blad(tekst: Any) -> str | None:
    if tekst is not None and not (isinstance(tekst, str) and WZOR_WERSJI.match(tekst)):
        raise BladPliku("dane-niepoprawne", "Niepoprawna wersja pliku.")
    return tekst


def _wzorce(parametry: dict[str, Any]) -> tuple[str, ...]:
    wzorce = parametry.get("chronione")
    if wzorce is None:
        return CHRONIONE_DOMYSLNE
    if not isinstance(wzorce, list) or len(wzorce) > 100 or not all(isinstance(w, str) and 0 < len(w) <= 300 for w in wzorce):
        raise BladPliku("dane-niepoprawne", "Niepoprawna lista wzorców plików chronionych.")
    return tuple(wzorce)


def niezmienny(sciezka: str) -> bool:
    """Atrybut „niezmienny” (`chattr +i`): odmawia zapisu nawet rootowi. Brak obsługi systemu plików to „nie”."""
    try:
        deskryptor = os.open(sciezka, os.O_RDONLY | os.O_NONBLOCK | os.O_NOCTTY | os.O_CLOEXEC)
    except OSError:
        return False
    try:
        bufor = bytearray(8)
        fcntl.ioctl(deskryptor, FS_IOC_GETFLAGS, bufor)
        return bool(struct.unpack("l", bytes(bufor))[0] & FS_IMMUTABLE_FL)
    except (OSError, struct.error):
        return False
    finally:
        os.close(deskryptor)


def mozliwosc_zapisu(sciezka: str, st: os.stat_result | None, w_koszu_: bool) -> dict[str, Any]:
    """Czy edytor wolno zapisać ten plik: `mozliwy`, a przy odmowie `powod` (kosz, system-plikow, niezmienny, prawa, brak-prawa) i `opis` po polsku."""
    if w_koszu_:
        return {"mozliwy": False, "powod": "kosz", "opis": "To kosz, tylko do odczytu. Żeby zmienić plik, najpierw przywróć go."}
    rzeczywista = os.path.realpath(sciezka)
    katalog = os.path.dirname(rzeczywista)
    try:
        if os.statvfs(katalog).f_flag & os.ST_RDONLY:
            return {"mozliwy": False, "powod": "system-plikow", "opis": "System plików z tym plikiem jest zamontowany tylko do odczytu."}
    except OSError:
        pass
    if st is None:
        if not os.access(katalog, os.W_OK | os.X_OK):
            return {"mozliwy": False, "powod": "brak-prawa", "opis": "Brak prawa zapisu w katalogu, w którym ma powstać plik."}
        return {"mozliwy": True, "powod": None, "opis": None}
    if niezmienny(rzeczywista):
        return {"mozliwy": False, "powod": "niezmienny", "opis": "Plik ma atrybut „niezmienny” (chattr +i), więc nie można go zapisać."}
    if not stat.S_IMODE(st.st_mode) & 0o222:
        return {"mozliwy": False, "powod": "prawa", "opis": "Plik ma prawa tylko do odczytu (nikt nie ma prawa zapisu). Zmień prawa we Właściwościach, żeby go edytować."}
    if not os.access(rzeczywista, os.W_OK):
        return {"mozliwy": False, "powod": "brak-prawa", "opis": "Brak prawa zapisu do pliku."}
    return {"mozliwy": True, "powod": None, "opis": None}


def _odczytaj(sciezka: str) -> tuple[bytes, os.stat_result] | None:
    """Zawartość i `fstat` otwartego pliku zwykłego (wersja pasuje do czytanej treści); None, gdy pliku nie ma."""
    try:
        plik, st = eksplorator.otworz_zwykly(sciezka)
    except BladPliku as blad:
        if blad.kod == "nie-ma":
            return None
        raise
    with plik:
        if st.st_size > MAKS_TEKST_B:
            raise BladPliku("za-duzy", "Plik jest za duży do edycji na stronie (limit 2 MiB). Pobierz go.")
        try:
            dane = plik.read(MAKS_TEKST_B + 1)
        except OSError as blad:
            raise eksplorator._odmowa_systemu(blad, sciezka) from blad
    return dane, st


def _tekst_pliku(dane: bytes) -> str:
    if b"\x00" in dane[:8192]:
        raise BladPliku("plik-binarny", "To nie jest plik tekstowy. Możesz go pobrać.")
    try:
        return dane.decode("utf-8")
    except UnicodeDecodeError as blad:
        raise BladPliku("plik-binarny", "To nie jest plik tekstowy w UTF-8. Możesz go pobrać.") from blad


def _nowa_tresc(wejscie: BinaryIO) -> bytes:
    dane = wejscie.read(MAKS_TEKST_B + 1)
    if len(dane) > MAKS_TEKST_B:
        raise BladPliku("za-duzy", "Tekst jest za duży (limit 2 MiB).")
    if b"\x00" in dane:
        raise BladPliku("dane-niepoprawne", "Treść zawiera bajt zerowy, więc nie jest tekstem.")
    try:
        dane.decode("utf-8")
    except UnicodeDecodeError as blad:
        raise BladPliku("dane-niepoprawne", "Treść nie jest poprawnym UTF-8.") from blad
    return dane


def _opis_ochrony(sciezka: str, wzorce: tuple[str, ...]) -> str | None:
    return ochrona(sciezka, os.path.realpath(sciezka), wzorce)


def stan(parametry: dict[str, Any], glowny_kosz: Path | None) -> dict[str, Any]:
    """Wersja pliku na dysku, możliwość zapisu i ochrona; `suma: true` dodaje SHA-256 treści (dla plików do 2 MiB)."""
    p = eksplorator.sciezka(parametry.get("sciezka"))
    korzenie = znajdz_korzenie(glowny_kosz)
    wzorce = _wzorce(parametry)
    try:
        st = os.stat(p)
    except FileNotFoundError:
        st = None
    except OSError as blad:
        raise eksplorator._odmowa_systemu(blad, p) from blad
    if st is not None and not stat.S_ISREG(st.st_mode):
        raise BladPliku("nie-plik", f"{p} nie jest zwykłym plikiem.")
    wynik: dict[str, Any] = {
        "sciezka": p, "istnieje": st is not None, "zmieniono_ns": None, "rozmiar": None, "suma": None,
        "zapis": mozliwosc_zapisu(p, st, w_koszu(p, korzenie) or w_koszu(os.path.realpath(p), korzenie)),
        "ochrona": _opis_ochrony(p, wzorce),
    }
    if st is None:
        return wynik
    wynik["zmieniono_ns"], wynik["rozmiar"] = eksplorator.wersja_pliku(st), st.st_size
    if parametry.get("suma") is True and st.st_size <= MAKS_TEKST_B:
        odczyt = _odczytaj(p)
        if odczyt is not None:
            wynik["zmieniono_ns"], wynik["rozmiar"], wynik["suma"] = eksplorator.wersja_pliku(odczyt[1]), odczyt[1].st_size, suma_sha256(odczyt[0])
    return wynik


def przygotuj(parametry: dict[str, Any], wejscie: BinaryIO, zasady: ZasadyKosza, glowny_kosz: Path | None) -> dict[str, Any]:
    """Podgląd zapisu: nic nie zmienia na dysku. Wynik: różnice, sumy, konflikt (plik zmienił się od odczytu), możliwość zapisu i kopii w koszu."""
    p = eksplorator.sciezka(parametry.get("sciezka"))
    oczekiwana = _wersja_albo_blad(parametry.get("zmieniono_ns"))
    wzorce = _wzorce(parametry)
    nowa = _nowa_tresc(wejscie)
    korzenie = znajdz_korzenie(glowny_kosz)
    odczyt = _odczytaj(p)
    st = odczyt[1] if odczyt else None
    dawna = _tekst_pliku(odczyt[0]) if odczyt else ""
    wersja = eksplorator.wersja_pliku(st) if st is not None else None
    konflikt = (st is not None and oczekiwana is None) or (st is None and oczekiwana is not None) or (st is not None and wersja != oczekiwana)
    rzeczywista = os.path.realpath(p)
    kopia_mozliwa = bool(st is not None and zasady.rozpoznane and zasady.program is not None and os.access(zasady.program, os.X_OK) and zasady.do_kosza(rzeczywista))
    return {
        "sciezka": p, "istnieje": st is not None, "zmieniono_ns": wersja, "konflikt": konflikt,
        "suma_przed": suma_sha256(odczyt[0]) if odczyt else None, "suma_po": suma_sha256(nowa),
        "rozmiar_przed": st.st_size if st is not None else None, "rozmiar_po": len(nowa),
        "roznice": roznice(dawna, nowa.decode("utf-8")),
        "zapis": mozliwosc_zapisu(p, st, w_koszu(p, korzenie) or w_koszu(rzeczywista, korzenie)),
        "ochrona": _opis_ochrony(p, wzorce), "kopia_mozliwa": kopia_mozliwa,
        "krytyczny": eksplorator.rodzaj_pliku_krytycznego(rzeczywista) or eksplorator.rodzaj_pliku_krytycznego(p),
    }


def _nazwa_kopii(nazwa: str, teraz: datetime) -> str:
    """`<nazwa>.poprzednia-<data>`; długa nazwa jest skracana tak, żeby całość mieściła się w limicie nazwy pliku."""
    koniec = f".poprzednia-{teraz:%Y%m%d-%H%M%S}".encode()
    return os.fsdecode(os.fsencode(nazwa)[:eksplorator.MAKS_DLUGOSC_NAZWY - len(koniec)] + koniec)


def _skopiuj_poprzednia(katalog: eksplorator.Katalog, nazwa: str, nazwa_kopii: str, dane: bytes, st: os.stat_result) -> None:
    """Kopia poprzedniej treści obok pliku, z właścicielem i prawami oryginału (nigdy szerszymi), gotowa do przeniesienia do kosza."""
    deskryptor = os.open(nazwa_kopii, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=katalog.fd)
    try:
        with os.fdopen(deskryptor, "wb") as plik:
            plik.write(dane)
            plik.flush()
            os.fchown(plik.fileno(), st.st_uid, st.st_gid)
            os.fchmod(plik.fileno(), stat.S_IMODE(st.st_mode))
            os.fsync(plik.fileno())
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(nazwa_kopii, dir_fd=katalog.fd)
        raise


def _kopia_do_kosza(katalog: eksplorator.Katalog, nazwa: str, dane: bytes, st: os.stat_result, zasady: ZasadyKosza, teraz: datetime,
                    bez_kopii: bool, p: str, utworz: Callable[[str], None] | None = None, suma: str | None = None) -> dict[str, Any] | None:
    """Poprzednia wersja do kosza. Zwraca opis kopii; None tylko przy świadomym `bez_kopii`, gdy kosz nie przyjmie pliku. Tryb dużych plików
    podaje `utworz` (tworzy kopię obok pliku bez wczytywania jej do pamięci, np. twardym dowiązaniem) i `suma` oryginału zamiast `dane`."""
    nazwa_kopii = _nazwa_kopii(nazwa, teraz)
    if utworz is None:
        _skopiuj_poprzednia(katalog, nazwa, nazwa_kopii, dane, st)
    else:
        utworz(nazwa_kopii)
    try:
        wynik = eksplorator.usun_wpis(katalog, nazwa_kopii, zasady, trwale=False)
    except BladPliku as blad:
        with contextlib.suppress(OSError):
            os.unlink(nazwa_kopii, dir_fd=katalog.fd)
        if blad.kod == "bez-kosza" and bez_kopii:
            return None
        if blad.kod == "bez-kosza":
            raise BladPliku("bez-kosza", f"Poprzedniej wersji pliku {p} nie da się odłożyć do kosza na tym serwerze, więc zapis wstrzymano.") from blad
        raise
    if not wynik.get("kosz"):
        with contextlib.suppress(OSError):
            os.unlink(nazwa_kopii, dir_fd=katalog.fd)
        if bez_kopii:
            return None
        raise BladPliku("bez-kosza", f"Poprzedniej wersji pliku {p} nie da się odłożyć do kosza na tym serwerze, więc zapis wstrzymano.")
    return {"w_koszu": True, "nazwa": nazwa_kopii, "suma": suma if suma is not None else suma_sha256(dane)}


def zapisz(parametry: dict[str, Any], wejscie: BinaryIO, zasady: ZasadyKosza, glowny_kosz: Path | None,
           zegar: Callable[[], datetime] = lambda: datetime.now(timezone.utc)) -> dict[str, Any]:
    """Zapis z kopią poprzedniej wersji w koszu i weryfikacją sumy. Plik, który zmienił się od odczytu, kończy się odmową `plik-zmieniony`."""
    p = eksplorator.sciezka(parametry.get("sciezka"))
    oczekiwana = _wersja_albo_blad(parametry.get("zmieniono_ns"))
    bez_kopii = parametry.get("bez_kopii") is True
    oczekiwana_suma = parametry.get("suma_po")
    if oczekiwana_suma is not None and not (isinstance(oczekiwana_suma, str) and WZOR_SUMY.match(oczekiwana_suma)):
        raise BladPliku("dane-niepoprawne", "Niepoprawna suma kontrolna treści.")
    nowa = _nowa_tresc(wejscie)
    suma_po = suma_sha256(nowa)
    if oczekiwana_suma is not None and oczekiwana_suma != suma_po:
        raise BladPliku("dane-niepoprawne", "Treść do zapisu różni się od treści, którą pokazał podgląd.")
    korzenie = znajdz_korzenie(glowny_kosz)
    rzeczywista = os.path.realpath(p)
    if w_koszu(p, korzenie) or w_koszu(rzeczywista, korzenie):
        raise BladPliku("kosz-tylko-odczyt", eksplorator.KOMUNIKAT_KOSZA_TYLKO_DO_ODCZYTU)
    zasady = zasady_z_koszami(zasady, korzenie)
    with contextlib.ExitStack() as stos:
        katalog = eksplorator._katalog_lub_brak(stos, os.path.dirname(rzeczywista))
        nazwa = os.path.basename(rzeczywista)
        stare: tuple[bytes, os.stat_result] | None = None
        try:
            stare = _odczytaj(katalog.dostep(nazwa))
        except BladPliku as blad:
            if blad.kod != "nie-ma":
                raise
        if stare is not None and oczekiwana is not None and eksplorator.wersja_pliku(stare[1]) != oczekiwana:
            raise BladPliku("plik-zmieniony", "Plik zmienił się po otwarciu. Otwórz go ponownie, żeby nie nadpisać zmian.")
        if stare is None and oczekiwana is not None:
            raise BladPliku("plik-zmieniony", f"{p} został w międzyczasie usunięty.")
        if stare is not None and oczekiwana is None:
            raise BladPliku("istnieje", f"{p} już istnieje.")
        mozliwosc = mozliwosc_zapisu(p, stare[1] if stare else None, False)
        if not mozliwosc["mozliwy"]:
            raise BladPliku("brak-dostepu", mozliwosc["opis"] or "Tego pliku nie można zapisać.")
        kopia = None
        suma_przed = None
        if stare is not None:
            _tekst_pliku(stare[0])
            suma_przed = suma_sha256(stare[0])
            kopia = _kopia_do_kosza(katalog, nazwa, stare[0], stare[1], zasady, zegar(), bez_kopii, p)
        wynik = eksplorator.zapisz_w_katalogu(katalog, nazwa, p, nowa, oczekiwana, zasady)
        zapisane = _odczytaj(katalog.dostep(nazwa))
    suma_zapisana = suma_sha256(zapisane[0]) if zapisane else None
    return {
        "sciezka": p, "zmieniono_ns": eksplorator.wersja_pliku(zapisane[1]) if zapisane else wynik["zmieniono_ns"], "rozmiar": wynik["rozmiar"],
        "suma": suma_zapisana, "suma_oczekiwana": suma_po, "suma_zgodna": suma_zapisana == suma_po, "suma_przed": suma_przed,
        "kopia": kopia, "kopia_pominieta": stare is not None and kopia is None, "nowy": stare is None,
    }


def wykonawca(dalej: Callable[..., dict[str, Any] | None], glowny_kosz: Path | None) -> Callable[..., dict[str, Any] | None]:
    """Obsługa operacji edytora; pozostałe operacje eksploratora idą do `dalej`."""

    def wykonaj(operacja: str, parametry: Any, zasady: ZasadyKosza, wejscie: BinaryIO, wyjscie: BinaryIO) -> dict[str, Any] | None:
        if operacja not in OPERACJE:
            return dalej(operacja, parametry, zasady, wejscie, wyjscie)
        if not isinstance(parametry, dict):
            raise BladPliku("dane-niepoprawne", "Niepoprawne parametry.")
        if operacja == "edytor-stan":
            return stan(parametry, glowny_kosz)
        if operacja == "edytor-przygotuj":
            return przygotuj(parametry, wejscie, zasady, glowny_kosz)
        return zapisz(parametry, wejscie, zasady, glowny_kosz)

    return wykonaj
