"""Kosz w eksploratorze — operacje: przywracanie wpisów (`przywroc`, z konfliktami nazw i kopią przez prywatny katalog roboczy, gdy
przemianowanie między montowaniami nie wchodzi w grę), usuwanie z kosza (`usun_z_kosza`), opróżnianie paczkami (`oproznij`), wpis dziennika
akcji na paczkę (`wpis_dziennika_paczki`) i punkt wejścia łańcucha `danaco-diagnostic pliki` (`wykonaj`), który pilnuje, żeby kosz był
tylko do odczytu dla zwykłych operacji eksploratora. Wpisy, montowania i kopiowanie są w `kosz_wpisy.py` (tu wołane przez moduł, żeby
podstawienia w testach obejmowały obie części).
"""

import contextlib
import errno
import os
import stat
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, BinaryIO
from zoneinfo import ZoneInfo

from ...wspolne import sciezki
from ...wspolne.sciezki import BladPliku, Katalog
from ...wspolne.zasady_kosza import KOMUNIKAT_KOSZA_TYLKO_DO_ODCZYTU, ZasadyKosza
from . import eksplorator, kosz_wpisy
from .kosz_wpisy import Korzen, Wpis

__all__ = [
    "KONFLIKTY", "LIMIT_OPROZNIANIA_S", "MAKS_DLUGOSC_SZUKANIA", "MAKS_ELEMENTOW_W_DZIENNIKU", "MAKS_WPISOW_AKCJI", "MAKS_WPISOW_OPROZNIANIA",
    "OPERACJE_ZMIENIAJACE", "PACZKA_OPROZNIANIA", "STATUSY_UDANE", "STREFA_NAZW", "nowa_nazwa", "oproznij", "przywroc", "usun_z_kosza",
    "wpis_dziennika_paczki", "wykonaj", "zastap_obecny",
]

MAKS_DLUGOSC_SZUKANIA = 200


MAKS_WPISOW_AKCJI = 100


MAKS_WPISOW_OPROZNIANIA = 50000


PACZKA_OPROZNIANIA = 200


MAKS_ELEMENTOW_W_DZIENNIKU = 500


LIMIT_OPROZNIANIA_S = 3500


STREFA_NAZW = ZoneInfo("Europe/Warsaw")


KONFLIKTY = ("zapytaj", "nowa-nazwa", "zamien")


OPERACJE_ZMIENIAJACE = {"zapisz": "sciezka", "katalog": "sciezka", "nazwa": "sciezka", "usun": "sciezka", "wyslij": "katalog"}


def _otworz_katalog_wpisu(stos: contextlib.ExitStack, wpis: Wpis, korzenie: list[Korzen]) -> Katalog:
    """Katalog wpisu otwarty bez podążania za dowiązaniami i sprawdzony na deskryptorze: to katalog wskazany przez `kosz_wpisy.odczytaj_wpis`
    i leży w koszu, więc podmiana katalogu pośredniego kosza (kosz ma prawa grupy) niczego nie przekieruje."""
    try:
        katalog = eksplorator.otworz_katalog(stos, os.path.dirname(wpis.sciezka))
    except BladPliku as blad:
        if blad.kod == "nie-ma":
            raise kosz_wpisy._wpis_zniknal() from blad
        raise
    oczekiwany = os.path.normpath(os.path.join(os.path.realpath(wpis.korzen.sciezka), os.path.relpath(os.path.dirname(wpis.sciezka), wpis.korzen.sciezka)))
    if katalog.rzeczywista != oczekiwany or not eksplorator.w_poddrzewie(katalog.fd, None, kosz_wpisy.tozsamosci_koszy(korzenie)):
        raise BladPliku("poza-koszem", "To nie jest wpis kosza.")
    return katalog


def _otworz_katalog_docelowy(stos: contextlib.ExitStack, katalog: str, wpis: os.stat_result, kosz: Katalog) -> Katalog:
    """Katalog, do którego wraca wpis, otwarty przez `otworz_katalog`; brakujące katalogi nadrzędne powstają względem otwartego
    rodzica i tylko na systemie plików kosza `kosz` (inaczej odmowa `inny-dysk`: brak katalogu na dysku zwykle znaczy odmontowany
    dysk albo widok, a odtworzenie trafiłoby na dysk systemowy). Dowiązanie w ścieżce celu to odmowa `dowiazanie`: ścieżkę zapisaną w koszu
    nakładka podaje bez dowiązań, więc dowiązanie pojawiło się później i mogło być podstawione przez konto z zapisem do katalogu. Właścicielem jest właściciel przywracanego wpisu, nie odległego
    przodka (pod `/danaco-nexus/danaco-projects`, należącym do root, katalog konta byłby inaczej niezapisywalny dla konta). Gdy przodek
    ma bit setgid, grupa i jej prawa przechodzą z niego jak przy zwykłym `mkdir` (np. 2775 → 2775); inaczej grupa wpisu i 0755."""
    brakujace = []
    istniejacy = katalog
    while not os.path.lexists(istniejacy):
        brakujace.append(os.path.basename(istniejacy))
        istniejacy = os.path.dirname(istniejacy)
    try:
        biezacy = eksplorator.otworz_katalog(stos, istniejacy, rozwin_dowiazania=False)
    except BladPliku as blad:
        if blad.kod == "nie-katalog":
            raise BladPliku("nie-katalog", f"{istniejacy} nie jest katalogiem, więc nie da się tam przywrócić pliku.") from blad
        if blad.kod == "dowiazanie":
            raise BladPliku("dowiazanie", f"Miejsce {katalog} prowadzi teraz przez dowiązanie symboliczne, więc wpis nie został przywrócony. "
                                          "Przywróć go ręcznie do właściwego katalogu.") from blad
        raise
    if brakujace and kosz_wpisy._urzadzenie(biezacy.fd) != kosz_wpisy._urzadzenie(kosz.fd):
        punkt = kosz_wpisy._niezamontowany_punkt(katalog)
        if punkt is not None:
            raise BladPliku("inny-dysk", f"Katalogu, z którego pochodzi ten wpis ({katalog}), nie ma, bo dysk {punkt} nie jest teraz zamontowany. "
                                         "Podłącz ten dysk i przywróć wpis jeszcze raz.")
        raise BladPliku("inny-dysk", f"Katalogu, z którego pochodzi ten wpis ({katalog}), już nie ma, a zakładanie go poza dyskiem kosza jest "
                                     "zablokowane. Utwórz ten katalog i przywróć wpis jeszcze raz.")
    wzor = os.fstat(biezacy.fd)
    if wzor.st_mode & stat.S_ISGID:
        grupa, prawa = wzor.st_gid, stat.S_ISGID | 0o700 | (wzor.st_mode & 0o075)
    else:
        grupa, prawa = wpis.st_gid, 0o755
    for nazwa in reversed(brakujace):
        os.mkdir(nazwa, 0o700, dir_fd=biezacy.fd)
        deskryptor = os.open(nazwa, kosz_wpisy.FLAGI_KATALOGU_ROBOCZEGO, dir_fd=biezacy.fd)
        stos.callback(os.close, deskryptor)
        os.fchown(deskryptor, wpis.st_uid, grupa)
        os.fchmod(deskryptor, prawa)
        biezacy = Katalog(deskryptor, os.path.join(biezacy.rzeczywista, nazwa))
    return biezacy


def _usun_wpis_kosza(katalog: Katalog, nazwa: str) -> None:
    with contextlib.suppress(OSError, subprocess.TimeoutExpired):
        eksplorator.usun_trwale(katalog, nazwa, wymus=True)


def _podziel_nazwe(nazwa: str, jest_plikiem: bool) -> tuple[str, str]:
    if not jest_plikiem:
        return nazwa, ""
    baza, rozszerzenie = os.path.splitext(nazwa)
    if baza.endswith(".tar"):
        baza, rozszerzenie = baza[:-4], ".tar" + rozszerzenie
    return baza, rozszerzenie


def nowa_nazwa(nazwa: str, katalog: str, jest_plikiem: bool, teraz: datetime, slowo: str = "przywrócone") -> str:
    """`nazwa (przywrócone 2026-10-07 12-30).ext` w czasie lokalnym Polski (`slowo` zmienia pierwsze słowo w nawiasie);
    przy zajętej nazwie dopisuje kolejny numer."""
    znacznik = teraz.astimezone(STREFA_NAZW).strftime("%Y-%m-%d %H-%M")
    baza, rozszerzenie = _podziel_nazwe(nazwa, jest_plikiem)
    numer = 1
    while True:
        dopisek = f" ({slowo} {znacznik}{'' if numer == 1 else f' {numer}'})"
        wolne_bajty = sciezki.MAKS_DLUGOSC_NAZWY - len((dopisek + rozszerzenie).encode("utf-8"))
        kandydat = baza.encode("utf-8")[:max(wolne_bajty, 1)].decode("utf-8", "ignore") + dopisek + rozszerzenie
        if not os.path.lexists(os.path.join(katalog, kandydat)):
            return kandydat
        numer += 1


def _przywroc_wpis(wpis: Wpis, konflikt: str, zasady: ZasadyKosza, korzenie: list[Korzen], stos: contextlib.ExitStack) -> dict[str, Any]:
    """Wpis i miejsce docelowe są otwarte raz (`_otworz_katalog_wpisu`, `_otworz_katalog_docelowy`), a przemianowanie, kopia
    i sprzątanie kosza idą przez ścieżki tych deskryptorów."""
    zrodlowy = _otworz_katalog_wpisu(stos, wpis, korzenie)
    try:
        st = os.stat(wpis.nazwa_w_koszu, dir_fd=zrodlowy.fd, follow_symlinks=False)
    except FileNotFoundError as blad:
        raise kosz_wpisy._wpis_zniknal() from blad
    w_koszu_wpis = zrodlowy.dostep(wpis.nazwa_w_koszu)
    katalog = zasady.sciezka_na_dysku(wpis.katalog_zrodlowy)
    cel = zasady.sciezka_na_dysku(wpis.zrodlo)
    odmowa_kosza = BladPliku("sciezka-w-koszu", "Miejsce źródłowe leży w koszu, więc nie można tam przywrócić pliku.")
    if kosz_wpisy.w_koszu(cel, korzenie):
        raise odmowa_kosza
    zamiana = False
    nazwa_celu = os.path.basename(cel)
    if os.path.lexists(cel):
        if konflikt == "zapytaj":
            return {"status": "konflikt", "cel": cel, "proponowana_nazwa": nowa_nazwa(wpis.nazwa, katalog, stat.S_ISREG(st.st_mode), _teraz())}
        if konflikt == "nowa-nazwa":
            nazwa_celu = nowa_nazwa(wpis.nazwa, katalog, stat.S_ISREG(st.st_mode), _teraz())
            cel = os.path.join(katalog, nazwa_celu)
        else:
            zamiana = True
    docelowy = _otworz_katalog_docelowy(stos, katalog, st, zrodlowy)
    if eksplorator.w_poddrzewie(docelowy.fd, None, kosz_wpisy.tozsamosci_koszy(korzenie)):
        raise odmowa_kosza
    if zamiana:
        eksplorator.wpis_katalogu(docelowy, nazwa_celu)
    tymczasowy: str | None = None
    zrodlo_ruchu = w_koszu_wpis
    if kosz_wpisy.sciezki_jednego_montowania(w_koszu_wpis, docelowy.dostep(), nazwa_celu) is None:
        tymczasowy = zrodlo_ruchu = kosz_wpisy._skopiuj(w_koszu_wpis, docelowy, nazwa_celu, stos)
    if zamiana:
        zastap_obecny(docelowy, nazwa_celu, zasady, tymczasowy)
    try:
        (kosz_wpisy.przemianuj_z_obejsciem_exdev if tymczasowy is not None else kosz_wpisy.przemianuj_bez_nadpisania)(zrodlo_ruchu, docelowy.dostep(nazwa_celu))
    except OSError as blad:
        if tymczasowy is not None:
            kosz_wpisy._usun_na_stale(tymczasowy)
        elif blad.errno == errno.EXDEV and kosz_wpisy.przemianuj_przez_wspolne_montowanie(zrodlowy.dostep(), wpis.nazwa_w_koszu, docelowy.dostep(), nazwa_celu):
            return {"status": "przywrocono", "cel": cel}
        elif blad.errno == errno.EXDEV or (blad.errno == errno.ENOENT and os.path.lexists(w_koszu_wpis)):
            return _przywroc_kopiujac(zrodlowy, wpis.nazwa_w_koszu, docelowy, nazwa_celu, cel, stos)
        if not os.path.lexists(w_koszu_wpis):
            raise kosz_wpisy._wpis_zniknal() from blad
        raise sciezki.odmowa_systemu(blad, cel) from blad
    wynik = {"status": "przywrocono", "cel": cel}
    if tymczasowy is not None:
        _usun_wpis_kosza(zrodlowy, wpis.nazwa_w_koszu)
        if os.path.lexists(w_koszu_wpis):
            wynik["ostrzezenie"] = "Plik wrócił na miejsce, ale nie udało się usunąć jego kopii z kosza."
    return wynik


def _przywroc_kopiujac(zrodlowy: Katalog, nazwa_w_koszu: str, docelowy: Katalog, nazwa_celu: str, cel: str, stos: contextlib.ExitStack) -> dict[str, Any]:
    """Droga awaryjna: przemianowanie zgłosiło EXDEV mimo wspólnego dysku, więc wpis jest kopiowany."""
    tymczasowy = kosz_wpisy._skopiuj(zrodlowy.dostep(nazwa_w_koszu), docelowy, nazwa_celu, stos)
    try:
        kosz_wpisy.przemianuj_z_obejsciem_exdev(tymczasowy, docelowy.dostep(nazwa_celu))
    except OSError as blad:
        kosz_wpisy._usun_na_stale(tymczasowy)
        raise sciezki.odmowa_systemu(blad, cel) from blad
    _usun_wpis_kosza(zrodlowy, nazwa_w_koszu)
    return {"status": "przywrocono", "cel": cel}


def zastap_obecny(katalog: Katalog, nazwa: str, zasady: ZasadyKosza, tymczasowy: str | None, podpowiedz: str = "Przywróć wpis pod nową nazwą.") -> None:
    """Obecny wpis otwartego katalogu trafia do kosza (nie jest kasowany); gdyby nie trafił do kosza, nic nie jest zamieniane."""
    try:
        eksplorator.usun_wpis(katalog, nazwa, zasady)
    except BladPliku as blad:
        if blad.kod == "nie-ma":
            return  # obecny wpis zniknął między sprawdzeniem a zamianą: miejsce jest wolne, przywracanie może iść dalej
        if tymczasowy is not None:
            kosz_wpisy._usun_na_stale(tymczasowy)
        if blad.kod == "bez-kosza":
            raise BladPliku("bez-kosza", f"{katalog.opis(nazwa)} nie trafiłby do kosza, więc nie zostanie zamieniony. {podpowiedz}") from blad
        raise


def _teraz() -> datetime:
    return datetime.now(timezone.utc)


def _wynik_bledu(tekst: str, blad: BladPliku) -> dict[str, Any]:
    return {"wpis": tekst, "status": "zniknal" if blad.kod == "wpis-zniknal" else "blad", "kod": blad.kod, "komunikat": blad.komunikat}


def przywroc(parametry: dict[str, Any], glowny: Path | None, zasady: ZasadyKosza) -> dict[str, Any]:
    wpisy = kosz_wpisy._lista_tekstow(parametry.get("wpisy"), MAKS_WPISOW_AKCJI)
    konflikt = parametry.get("konflikt", "zapytaj")
    if konflikt not in KONFLIKTY:
        raise BladPliku("dane-niepoprawne", "Niepoprawny sposób rozwiązania konfliktu nazw.")
    korzenie = kosz_wpisy.znajdz_korzenie(glowny)
    wyniki = []
    for tekst in wpisy:
        try:
            with contextlib.ExitStack() as stos:
                wyniki.append({"wpis": tekst, **_przywroc_wpis(kosz_wpisy.odczytaj_wpis(tekst, korzenie), konflikt, zasady, korzenie, stos)})
        except BladPliku as blad:
            wyniki.append(_wynik_bledu(tekst, blad))
        except FileNotFoundError:
            wyniki.append(_wynik_bledu(tekst, kosz_wpisy._wpis_zniknal()))
        except OSError as blad:
            wyniki.append(_wynik_bledu(tekst, sciezki.odmowa_systemu(blad, tekst)))
    return {"wyniki": wyniki}


def usun_z_kosza(parametry: dict[str, Any], glowny: Path | None) -> dict[str, Any]:
    wpisy = kosz_wpisy._lista_tekstow(parametry.get("wpisy"), MAKS_WPISOW_AKCJI)
    korzenie = kosz_wpisy.znajdz_korzenie(glowny)
    wyniki = []
    for tekst in wpisy:
        try:
            wpis = kosz_wpisy.odczytaj_wpis(tekst, korzenie)
            with contextlib.ExitStack() as stos:
                katalog = _otworz_katalog_wpisu(stos, wpis, korzenie)
                try:
                    wynik = eksplorator.usun_trwale(katalog, wpis.nazwa_w_koszu, wymus=True)
                except subprocess.TimeoutExpired as blad:
                    raise BladPliku("usuwanie-nieudane", f"Usuwanie {wpis.nazwa} trwa zbyt długo.") from blad
                if wynik.returncode != 0 or os.path.lexists(katalog.dostep(wpis.nazwa_w_koszu)):
                    raise BladPliku("usuwanie-nieudane", f"Nie udało się usunąć {wpis.nazwa} z kosza.")
            wyniki.append({"wpis": tekst, "status": "usunieto", "zrodlo": wpis.zrodlo})
        except BladPliku as blad:
            wyniki.append(_wynik_bledu(tekst, blad))
    return {"wyniki": wyniki}


def oproznij(glowny: Path | None) -> dict[str, Any]:
    """Usuwa na stałe wszystkie wpisy kosza jednym działaniem; strona pyta o zgodę zwykłym oknem potwierdzenia, a zaplecze niczego nie przepisuje.

    Wpisy są usuwane paczkami po `PACZKA_OPROZNIANIA`: wpisy jednego katalogu kosza jednym `rm` w tym katalogu otwartym i sprawdzonym
    raz (`_usun_wpisy_katalogu`), a wynik każdego sprawdza istnienie wpisu. Wynik ma kształt wyniku `kosz-usun`, więc trafia do dziennika
    przez `wpis_dziennika_paczki`. Powyżej `MAKS_WPISOW_OPROZNIANIA` wpisów albo po upływie `LIMIT_OPROZNIANIA_S` już w czasie przeglądania drzewa kosza
    pozostałe wpisy zostają do kolejnego opróżnienia (`obcieto`)."""
    korzenie = kosz_wpisy.znajdz_korzenie(glowny)
    if not korzenie:
        raise BladPliku("brak-kosza", "Na tym serwerze nie ma kosza.")
    termin = time.monotonic() + LIMIT_OPROZNIANIA_S
    sciezki: list[str] = []
    obcieto = False
    for _, _, element, nazwa, _ in kosz_wpisy._elementy_kosza(korzenie):
        if time.monotonic() > termin:
            obcieto = True
            break
        if nazwa is None:
            continue
        if len(sciezki) >= MAKS_WPISOW_OPROZNIANIA:
            obcieto = True
            break
        sciezki.append(element.path)
    wyniki: list[dict[str, Any]] = []
    for poczatek in range(0, len(sciezki), PACZKA_OPROZNIANIA):
        wpisy: list[Wpis] = []
        for tekst in sciezki[poczatek:poczatek + PACZKA_OPROZNIANIA]:
            try:
                wpisy.append(kosz_wpisy.odczytaj_wpis(tekst, korzenie))
            except BladPliku as blad:
                wyniki.append(_wynik_bledu(tekst, blad))
        grupy: dict[str, list[Wpis]] = {}
        for wpis in wpisy:
            grupy.setdefault(os.path.dirname(wpis.sciezka), []).append(wpis)
        for grupa in grupy.values():
            pozostalo_s = termin - time.monotonic()
            if pozostalo_s <= 0:
                wyniki.extend({"wpis": w.sciezka, "status": "blad", "kod": "limit-czasu", "komunikat": "Opróżnianie kosza trwało zbyt długo. Opróżnij kosz jeszcze raz."} for w in grupa)
                continue
            wyniki.extend(_usun_wpisy_katalogu(grupa, korzenie, min(kosz_wpisy.LIMIT_USUWANIA_S, pozostalo_s)))
    return {"wyniki": wyniki, "obcieto": obcieto}


def _usun_wpisy_katalogu(wpisy: list[Wpis], korzenie: list[Korzen], limit_s: float) -> list[dict[str, Any]]:
    """Wpisy jednego katalogu kosza: katalog otwarty i sprawdzony raz (`_otworz_katalog_wpisu`), `rm` dostaje same nazwy wpisów, więc
    katalog pośredni kosza podmieniony na dowiązanie (kosz ma prawa grupy) niczego nie przekieruje."""
    try:
        with contextlib.ExitStack() as stos:
            katalog = _otworz_katalog_wpisu(stos, wpisy[0], korzenie)
            with contextlib.suppress(subprocess.TimeoutExpired):
                eksplorator.usun_trwale(katalog, [w.nazwa_w_koszu for w in wpisy], wymus=True, limit_s=limit_s)
            zostaly = {w.nazwa_w_koszu for w in wpisy if os.path.lexists(katalog.dostep(w.nazwa_w_koszu))}
    except BladPliku as blad:
        return [_wynik_bledu(w.sciezka, blad) for w in wpisy]
    return [_wynik_bledu(w.sciezka, BladPliku("usuwanie-nieudane", f"Nie udało się usunąć {w.nazwa} z kosza.")) if w.nazwa_w_koszu in zostaly
            else {"wpis": w.sciezka, "status": "usunieto", "zrodlo": w.zrodlo} for w in wpisy]


STATUSY_UDANE = ("przywrocono", "usunieto")


def wpis_dziennika_paczki(wyniki: Any, maks_elementow: int = MAKS_ELEMENTOW_W_DZIENNIKU, *, obcieto: bool | None = None) -> dict[str, Any] | None:
    """Jeden wpis dziennika akcji na paczkę przywracania albo usuwania: liczby i lista elementów z wynikiem każdego.

    Wpis w konflikcie nazw niczego nie zmienił, więc nie trafia do listy; paczka złożona z samych konfliktów nie daje wpisu.
    Wynik paczki: `ok` (wszystko się udało), `czesciowo` albo kod błędu pierwszego elementu, gdy nic się nie udało.
    Lista elementów ma najwyżej `maks_elementow` pozycji, nieudane pierwsze; liczby dotyczą całej paczki. Opróżnienie kosza podaje
    `obcieto` (czy w koszu zostały wpisy ponad limit jednego opróżnienia): wtedy wpis powstaje także dla pustego kosza, bo sama próba
    ma być widoczna w historii napraw."""
    elementy = []
    for pozycja in wyniki if isinstance(wyniki, list) else []:
        if not isinstance(pozycja, dict) or pozycja.get("status") == "konflikt":
            continue
        udany = pozycja.get("status") in STATUSY_UDANE
        element = {"wpis": pozycja.get("wpis"), "zrodlo": pozycja.get("zrodlo"), "do": pozycja.get("cel"),
                   "wynik": "ok" if udany else "blad:" + str(pozycja.get("kod") or pozycja.get("status"))}
        if not udany and pozycja.get("komunikat"):
            element["komunikat"] = pozycja["komunikat"]
        elementy.append(element)
    if not elementy:
        if obcieto is None:
            return None
        return {"poziom": "info", "wynik": "ok", "komunikat": None, "cel": {"liczba": 0, "udane": 0, "nieudane": 0, "elementy": [], "obcieto": obcieto}}
    nieudane = [e for e in elementy if e["wynik"] != "ok"]
    udane = len(elementy) - len(nieudane)
    wynik = "ok" if not nieudane else ("czesciowo" if udane else nieudane[0]["wynik"])
    komunikat = nieudane[0].get("komunikat") if nieudane else None
    pokazane = elementy if len(elementy) <= maks_elementow else nieudane[:maks_elementow] + [e for e in elementy if e["wynik"] == "ok"][:max(0, maks_elementow - len(nieudane))]
    cel = {"liczba": len(elementy), "udane": udane, "nieudane": len(nieudane), "elementy": pokazane}
    if obcieto is not None:
        cel["obcieto"] = obcieto
    return {"poziom": "ostrzezenie" if nieudane else "info", "wynik": wynik, "komunikat": komunikat, "cel": cel}


def _cele_zapisu_przez_dowiazanie(operacja: str, parametry: dict[str, Any]) -> list[str]:
    """Ścieżki, do których `zapisz` i `wyslij` (z nadpisaniem) faktycznie piszą po rozwinięciu dowiązań."""
    try:
        if operacja == "zapisz" and isinstance(parametry.get("sciezka"), str):
            return [eksplorator.sciezka(parametry["sciezka"])]
        if operacja == "wyslij" and isinstance(parametry.get("katalog"), str) and isinstance(parametry.get("nazwa"), str):
            return [os.path.join(eksplorator.sciezka(parametry["katalog"]), eksplorator.nazwa_pliku(parametry["nazwa"]))]
    except BladPliku:
        return []
    return []


# --- punkt wejścia -----------------------------------------------------------------------------------------------

def wykonaj(operacja: str, parametry: Any, zasady: ZasadyKosza, wejscie: BinaryIO, wyjscie: BinaryIO, *, glowny_kosz: Path | None) -> dict[str, Any] | None:
    """Jak `eksplorator.wykonaj`, z operacjami kosza i ochroną kosza przed zmianami zwykłymi operacjami eksploratora."""
    if operacja.startswith("kosz-"):
        if not isinstance(parametry, dict):
            raise BladPliku("dane-niepoprawne", "Niepoprawne parametry.")
        if operacja == "kosz-lista":
            szukaj = parametry.get("szukaj")
            if szukaj is not None and (not isinstance(szukaj, str) or len(szukaj) > MAKS_DLUGOSC_SZUKANIA):
                raise BladPliku("dane-niepoprawne", "Niepoprawny tekst wyszukiwania.")
            return kosz_wpisy.lista(glowny_kosz, zasady, szukaj.strip() if isinstance(szukaj, str) and szukaj.strip() else None)
        if operacja == "kosz-rozmiar":
            return kosz_wpisy.rozmiary(parametry, glowny_kosz)
        if operacja == "kosz-przywroc":
            return przywroc(parametry, glowny_kosz, zasady)
        if operacja == "kosz-usun":
            return usun_z_kosza(parametry, glowny_kosz)
        if operacja == "kosz-oproznij":
            return oproznij(glowny_kosz)
        raise BladPliku("operacja-nieznana", f"Nieznana operacja: {operacja}.")
    korzenie: list[Korzen] | None = None
    if isinstance(parametry, dict):
        pole = OPERACJE_ZMIENIAJACE.get(operacja)
        if pole is not None or operacja in ("lista", "tekst"):
            korzenie = kosz_wpisy.znajdz_korzenie(glowny_kosz)
        if pole is not None and isinstance(parametry.get(pole), str) and kosz_wpisy.w_koszu(eksplorator.sciezka(parametry[pole]), korzenie or []):
            raise BladPliku("kosz-tylko-odczyt", KOMUNIKAT_KOSZA_TYLKO_DO_ODCZYTU)
        # Zapis idzie przez dowiązanie do pliku docelowego, więc zwykła kontrola ścieżki z żądania nie wystarcza.
        for cel in _cele_zapisu_przez_dowiazanie(operacja, parametry):
            if kosz_wpisy.w_koszu(os.path.realpath(cel), korzenie or []):
                raise BladPliku("kosz-tylko-odczyt", KOMUNIKAT_KOSZA_TYLKO_DO_ODCZYTU)
    wynik = eksplorator.wykonaj(operacja, parametry, kosz_wpisy.zasady_z_koszami(zasady, korzenie or []), wejscie, wyjscie)
    if wynik is not None and operacja in ("lista", "tekst") and (kosz_wpisy.w_koszu(wynik["sciezka"], korzenie or []) or kosz_wpisy.w_koszu(os.path.realpath(wynik["sciezka"]), korzenie or [])):
        wynik["kosz"] = True
    return wynik
