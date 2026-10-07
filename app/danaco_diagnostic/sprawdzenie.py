"""Samokontrola instalacji (polecenie `sprawdz`): ustawienia, katalogi, prawa, klucz, hasło, usługa i nasłuch."""

import os
import re
import stat
import time
from pathlib import Path

from .kontekst import BladZrodla, Kontekst
from .strona import MIEJSCE_NA_STAN, NAZWA_SZABLONU
from .ustawienia import Ustawienia
from .uwierzytelnianie import Uwierzytelnianie

MAKS_WIEK_STRONY_S = 180
KATALOGI_PROGRAMU = ("app", "diagnostic-config", "logs", "dane")
KATALOGI_Z_KODEM = ("app", "diagnostic-config")
SKRYPT_POMIARU = Path("pomiar") / "o.js"


def _niebezpieczne_prawa(katalog: Path) -> list[str]:
    """Pliki i katalogi w drzewie, które nie należą do roota albo są zapisywalne przez grupę lub innych."""
    zle = []
    for korzen, katalogi, pliki in os.walk(katalog):
        for nazwa in (*katalogi, *pliki):
            sciezka = os.path.join(korzen, nazwa)
            try:
                wlasciwosci = os.lstat(sciezka)
            except OSError:
                continue
            if stat.S_ISLNK(wlasciwosci.st_mode):
                continue
            if wlasciwosci.st_uid != 0 or wlasciwosci.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
                zle.append(sciezka)
    return zle


def _skrypt_pomiaru(ust: Ustawienia) -> tuple[str, str]:
    """Caddy obu serwerów podaje ten plik witrynom pod /_o.js jako własny użytkownik, więc musi być czytelny dla wszystkich."""
    plik = ust.katalog_aplikacji / SKRYPT_POMIARU
    try:
        tryb = plik.stat().st_mode
    except OSError:
        return ("BŁĄD", f"Brak skryptu pomiaru ({plik}); witryny dostają go z bramy Caddy pod /_o.js.")
    if not tryb & stat.S_IROTH:
        return ("BŁĄD", f"Skrypt pomiaru ({plik}) nie jest czytelny dla innych, więc brama Caddy go nie poda.")
    return ("OK", "Skrypt pomiaru jest na miejscu i czytelny dla bramy Caddy.")


def _nasluch(k: Kontekst, ust: Ustawienia) -> list[tuple[str, str]]:
    wyniki: list[tuple[str, str]] = []
    try:
        _, tekst = k.uruchom(["ss", "-ltnH"], 5.0)
    except BladZrodla as blad:
        return [("UWAGA", f"Nie udało się sprawdzić nasłuchu: {blad}")]
    adresy = set()
    for wiersz in tekst.splitlines():
        pola = wiersz.split()
        if len(pola) >= 4 and pola[3].rsplit(":", 1)[-1] == str(ust.port):
            adresy.add(pola[3].rsplit(":", 1)[0].strip("[]"))
    oczekiwane = set(ust.nasluch)
    if not adresy:
        return [("BŁĄD", f"Usługa nie nasłuchuje na porcie {ust.port}.")]
    if adresy <= oczekiwane:
        brakuje = oczekiwane - adresy
        wyniki.append(("OK", f"Nasłuch tylko na {', '.join(sorted(adresy))}:{ust.port}."))
        if brakuje:
            wyniki.append(("UWAGA", f"Brak nasłuchu na {', '.join(sorted(brakuje))}:{ust.port}."))
    else:
        wyniki.append(("BŁĄD", f"Nasłuch na adresach spoza ustawień: {', '.join(sorted(adresy - oczekiwane))} (port {ust.port})."))
    return wyniki


def sprawdz_instalacje(ust: Ustawienia) -> list[tuple[str, str]]:
    wyniki: list[tuple[str, str]] = [("OK", f"Ustawienia wczytane (serwer {ust.serwer}, wyjście {ust.wyjscie}).")]
    k = Kontekst(ust)
    for nazwa in KATALOGI_PROGRAMU:
        katalog = ust.wyjscie / nazwa
        wyniki.append(("OK", f"Katalog {katalog} istnieje.") if katalog.is_dir() else ("BŁĄD", f"Brak katalogu {katalog}."))
    for nazwa in KATALOGI_Z_KODEM:
        if not (ust.wyjscie / nazwa).is_dir():
            continue
        zle = _niebezpieczne_prawa(ust.wyjscie / nazwa)
        if zle:
            wyniki.append(("BŁĄD", f"W {nazwa}/ są pliki nienależące do roota albo zapisywalne dla innych ({len(zle)}), np. {zle[0]}."))
        else:
            wyniki.append(("OK", f"Pliki w {nazwa}/ należą do roota i nie są zapisywalne dla innych."))
    szablon = ust.katalog_aplikacji / NAZWA_SZABLONU
    try:
        liczba = len(MIEJSCE_NA_STAN.findall(szablon.read_text(encoding="utf-8")))
        wyniki.append(("OK", "Szablon strony ma miejsce na stan.") if liczba == 1 else ("BŁĄD", f"Szablon strony ma {liczba} miejsc na stan (powinno być jedno)."))
    except OSError:
        wyniki.append(("BŁĄD", f"Brak szablonu strony ({szablon})."))
    wyniki.append(_skrypt_pomiaru(ust))
    strona = ust.wyjscie / "index.html"
    try:
        wiek = time.time() - strona.stat().st_mtime
        wyniki.append(("OK", f"index.html odświeżony {wiek:.0f} s temu.") if wiek <= _maks_wiek_strony_s(ust) else ("BŁĄD", f"index.html nie był odświeżany od {wiek:.0f} s."))
    except OSError:
        wyniki.append(("BŁĄD", f"Brak pliku {strona}."))
    wyniki.extend(_klucz(ust))
    if ust.serwer_wydaje_polecenia:
        wyniki.extend(_haslo(ust))
    if ust.srodowiska_kod is not None:
        wyniki.append(("OK", f"Kod pośrednika maszyn: {ust.srodowiska_kod}.") if ust.srodowiska_kod.is_dir() else ("BŁĄD", f"Brak katalogu {ust.srodowiska_kod}."))
    wyniki.extend(_nasluch(k, ust))
    return wyniki


def _maks_wiek_strony_s(ust: Ustawienia) -> int:
    return max(MAKS_WIEK_STRONY_S, 3 * ust.co_ile_s["strona"])


def _klucz(ust: Ustawienia) -> list[tuple[str, str]]:
    try:
        wlasciwosci = ust.klucz_serwerow.stat()
    except FileNotFoundError:
        poziom = "BŁĄD" if ust.sasiedzi else "UWAGA"
        return [(poziom, f"Brak klucza serwerów {ust.klucz_serwerow} (potrzebny do poleceń między serwerami).")]
    except OSError as blad:
        return [("UWAGA", f"Nie można odczytać klucza serwerów: {blad.strerror}.")]
    if wlasciwosci.st_uid != 0:
        return [("BŁĄD", f"Klucz serwerów musi należeć do roota (należy do użytkownika o numerze {wlasciwosci.st_uid}).")]
    if stat.S_IMODE(wlasciwosci.st_mode) != 0o600:
        return [("BŁĄD", f"Klucz serwerów musi mieć prawa 0600 (ma {stat.S_IMODE(wlasciwosci.st_mode):o}).")]
    try:
        tresc = ust.klucz_serwerow.read_text(encoding="utf-8").strip()
    except OSError:
        return [("OK", "Klucz serwerów istnieje, ma prawa 0600 (treści nie można tu sprawdzić bez uprawnień roota).")]
    if not re.fullmatch(r"[0-9a-f]{64}", tresc):
        return [("BŁĄD", "Klucz serwerów ma niepoprawny format (oczekiwano 64 znaków szesnastkowych).")]
    return [("OK", "Klucz serwerów istnieje, ma prawa 0600 i poprawny format.")]


def _haslo(ust: Ustawienia) -> list[tuple[str, str]]:
    mozliwe, powod, _ = Uwierzytelnianie(ust).dostepnosc()
    if mozliwe:
        return [("OK", "Moduł hasła działa i hasło właściciela jest ustawione.")]
    return [("UWAGA", f"Akcje z hasłem są wyłączone: {powod}")]

