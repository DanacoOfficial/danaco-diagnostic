"""Dostęp do serwera: stan kluczy SSH, ustawień sshd, tunelu danaco-vrack i sesji Claude względem zapamiętanego wzorca.

Wzorzec (`wzorzec-dostepu.json`, root 0600, osobny na każdym serwerze) zawiera tylko klucze publiczne i ustawienia: wiersze
authorized_keys kont root, danaco-official i danaco-agent, pliki sshd_config.d zarządzane przez Danaco, jednostki ssh i nazwy węzłów tunelu.
Właściciel zapisuje go przyciskiem z działającego stanu; „Sprawdź dostęp” pokazuje różnice, a przywracanie naprawia tylko je.
Obcych kluczy (spoza wzorca) przywracanie nie usuwa — robi to wyłącznie osobna, potwierdzana akcja. Poprzednia treść każdego
zmienianego pliku jest trzymana w pamięci operacji i wraca na miejsce przy błędzie; kopii na dysku nie zostawia.
"""

import json
import os
import pwd
import re
import socket
import stat
import tempfile
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import klucze_ssh
from ...dostep_tunel import Tunel, skroc_wynik
from .klucze_ssh import Klucz, RoznicaKluczy
from ...kontekst import BladZrodla, czas_lokalny, czas_trwania, iso, polecenie_systemowe_z_bledami, unix_z_iso
from ...ustawienia import Ustawienia

KONTA = ("root", "danaco-official", "danaco-agent")
KATALOG_SSHD = Path("/etc/ssh/sshd_config.d")
# Katalog odblokowań sesji i plik skrótu hasła właściciela występują na serwerach pod dwiema nazwami; obie są czytane, a wybór
# pada w `Dostep.__init__` (nie przy imporcie): katalog odblokowań — pierwszy z wpisami, plik skrótu — pierwszy w istniejącym katalogu.
KATALOGI_ODBLOKOWAN = (Path("/run/danaco-password"), Path("/run/danaco-haslo"))
PLIKI_SKROTU_HASLA = (Path("/etc/danaco/password/skrot"), Path("/etc/danaco/haslo/skrot"))
NAZWA_PLIKU_WZORCA = "wzorzec-dostepu.json"
MANIFEST_CONFIG = "danaco-server-config/deploy/manifest.tsv"
WERSJA_WZORCA = 1
PORT_SSH = 22
JEDNOSTKI_SSH = ("ssh.socket", "ssh.service", "sshd.service")
JEDNOSTKI_PRZELADOWANIA = ("ssh.service", "sshd.service")
ZNACZNIK_PLIKU_DANACO = "danaco"
WZOR_NAZWY_PLIKU_SSHD = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,80}\.conf$")
WZOR_ODCISKU = re.compile(r"^SHA256:[A-Za-z0-9+/]{43}$")
MAKS_PLIK_SSHD_B = 64 * 1024
MAKS_WIERSZ_KLUCZA = 4096
WZOR_ODCISKU_W_WYJSCIU = re.compile(r"SHA256:[A-Za-z0-9+/]{43}")
MAKS_WZORZEC_B = 2 * 1024 * 1024
LIMIT_POLECENIA_S = 20.0
OKNO_DZIENNIKA_DYSKOW = "-30d"
OKNO_DZIENNIKA_DYSKOW_DNI = 30
WZOR_POLACZENIA_ROOT = re.compile(r"^(\d+)(?:\.\d+)?\s+\S+\s+\S+:\s+Accepted publickey for root from (\S+) port \d+ ssh2: \S+ (SHA256:\S+)")
POZIOMY = {"ok": 0, "info": 0, "uwaga": 1, "krytyczne": 2}

Wykonawca = Callable[[list[str], float], tuple[int, str]]


class BladDostepu(BladZrodla):
    """Dostępu nie da się sprawdzić albo przywrócić; komunikat jest po polsku i nadaje się do pokazania właścicielowi."""


class BladBrakuWzorca(BladDostepu):
    """Wzorzec dostępu nie został jeszcze zapamiętany, więc nie ma do czego przywracać."""


@dataclass(frozen=True)
class Konto:
    nazwa: str
    katalog: Path
    uid: int
    gid: int

    @property
    def katalog_ssh(self) -> Path:
        return self.katalog / ".ssh"

    @property
    def plik_kluczy(self) -> Path:
        return self.katalog_ssh / "authorized_keys"


def konta_systemu() -> dict[str, Konto]:
    wynik = {}
    for nazwa in KONTA:
        try:
            wpis = pwd.getpwnam(nazwa)
        except KeyError:
            continue
        wynik[nazwa] = Konto(nazwa, Path(wpis.pw_dir), wpis.pw_uid, wpis.pw_gid)
    return wynik


@dataclass
class StanKonta:
    konto: Konto
    jest: bool
    bajty: bytes | None
    klucze: list[Klucz]
    prawa: list[str]
    prawa_do_poprawy: bool


def _opis_bledu(blad: Exception) -> str:
    """Komunikat błędu do zdania po polsku: własny komunikat albo opis błędu systemu."""
    if isinstance(blad, klucze_ssh.NiebezpiecznaSciezka):
        return _zdanie(str(blad))
    if isinstance(blad, OSError):
        return f"Błąd systemu: {blad.strerror or blad}."
    return _zdanie(str(blad))


def _zdanie(tekst: str) -> str:
    return tekst if tekst.endswith(".") else tekst + "."


def _przyczyna(blad: OSError) -> str:
    """Przyczyna błędu pliku do wstawienia w nawias: własny komunikat albo opis błędu systemu."""
    return str(blad) if isinstance(blad, klucze_ssh.NiebezpiecznaSciezka) else str(blad.strerror or blad)


def etykieta_klucza(klucz: Klucz) -> str:
    return klucz.komentarz or f"klucz {klucz.odcisk[7:15]}"


def _ocena(poziomy: list[str]) -> str:
    najgorszy = max((POZIOMY[p] for p in poziomy), default=0)
    return {0: "ok", 1: "uwaga", 2: "krytyczne"}[najgorszy]


def _ilosc(liczba: int, jeden: str, kilka: str, wiele: str) -> str:
    if liczba == 1:
        forma = jeden
    elif 2 <= liczba % 10 <= 4 and not 12 <= liczba % 100 <= 14:
        forma = kilka
    else:
        forma = wiele
    return f"{liczba} {forma}"


def wybierz_katalog_odblokowan(kandydaci: tuple[Path, ...] | None = None) -> Path:
    """Katalog stanu odblokowań sesji: pierwszy z kandydatów (domyślnie `KATALOGI_ODBLOKOWAN`), który ma wpisy; gdy żaden ich nie ma — ostatni z listy."""
    kandydaci = KATALOGI_ODBLOKOWAN if kandydaci is None else kandydaci
    for katalog in kandydaci:
        try:
            if katalog.is_dir() and any(katalog.iterdir()):
                return katalog
        except OSError:
            continue
    return kandydaci[-1]


def wybierz_plik_skrotu_hasla(kandydaci: tuple[Path, ...] | None = None) -> Path:
    """Plik skrótu hasła właściciela: pierwszy z kandydatów (domyślnie `PLIKI_SKROTU_HASLA`), którego katalog istnieje (tak samo wybiera go
    pomocnik hasła); inaczej ostatni z listy."""
    kandydaci = PLIKI_SKROTU_HASLA if kandydaci is None else kandydaci
    return next((plik for plik in kandydaci if plik.parent.is_dir()), kandydaci[-1])


class Dostep:
    def __init__(
        self, ustawienia: Ustawienia, wykonawca: Wykonawca = polecenie_systemowe_z_bledami, *,
        konta: Callable[[], dict[str, Konto]] = konta_systemu, katalog_sshd: Path = KATALOG_SSHD, plik_wzorca: Path | None = None,
        wlasciciel_sshd: tuple[int, int] = (0, 0), katalog_odblokowan: Path | None = None, plik_skrotu: Path | None = None,
        port_ssh: int = PORT_SSH, tunel: Tunel | None = None, teraz: Callable[[], float] = time.time, spij: Callable[[float], None] = time.sleep,
    ) -> None:
        self.ustawienia = ustawienia
        self.wykonawca = wykonawca
        self.konta = konta
        self.katalog_sshd = katalog_sshd
        self.plik_wzorca = plik_wzorca or ustawienia.profil.parent / NAZWA_PLIKU_WZORCA
        self.wlasciciel_sshd = wlasciciel_sshd
        self.katalog_odblokowan = katalog_odblokowan or wybierz_katalog_odblokowan()
        self.plik_skrotu = plik_skrotu or wybierz_plik_skrotu_hasla()
        self.port_ssh = port_ssh
        self.teraz = teraz
        self.spij = spij
        self.tunel = tunel or Tunel(ustawienia, wykonawca, teraz=teraz, spij=spij)
        self.blokada = threading.Lock()
        self.blokada_tunelu = threading.Lock()

    # --- wzorzec -----------------------------------------------------------------------------------

    def wzorzec(self) -> dict[str, Any] | None:
        """Zapamiętany wzorzec albo None, gdy go nie ma; uszkodzony plik to błąd z poleceniem zapamiętania wzorca od nowa."""
        try:
            tresc = klucze_ssh.przeczytaj_plik(self.plik_wzorca)
        except OSError as blad:
            raise BladDostepu(f"Nie udało się odczytać wzorca dostępu ({blad.strerror or blad}).") from blad
        if tresc is None:
            return None
        if len(tresc) > MAKS_WZORZEC_B:
            raise BladDostepu("Wzorzec dostępu jest za duży. Zapamiętaj go od nowa.")
        try:
            dane = json.loads(tresc)
            return self._sprawdz_wzorzec(dane)
        except (ValueError, KeyError, TypeError, AttributeError) as blad:
            raise BladDostepu("Wzorzec dostępu jest uszkodzony. Zapamiętaj aktualny dostęp jako wzorzec od nowa.") from blad

    @staticmethod
    def _sprawdz_wzorzec(dane: Any) -> dict[str, Any]:
        if not isinstance(dane, dict) or dane.get("wersja") != WERSJA_WZORCA:
            raise ValueError("wersja")
        konta = {}
        for nazwa, wiersze in dane["konta"].items():
            if nazwa not in KONTA or not isinstance(wiersze, list):
                raise ValueError("konto")
            if not all(isinstance(w, str) for w in wiersze) or any(klucze_ssh.zawiera_znaki_sterujace(w) for w in wiersze):
                raise ValueError("znaki sterujące")
            klucze = [klucze_ssh.rozbierz_wiersz(w) for w in wiersze]
            if any(k is None for k in klucze):
                raise ValueError("klucz")
            konta[nazwa] = [k for k in klucze if k is not None]
        pliki = dane["sshd"]["pliki"]
        if not all(WZOR_NAZWY_PLIKU_SSHD.fullmatch(n) and isinstance(t, str) and len(t.encode()) <= MAKS_PLIK_SSHD_B for n, t in pliki.items()):
            raise ValueError("pliki")
        jednostki = dane["sshd"]["jednostki"]
        if not all(j in JEDNOSTKI_SSH for j in jednostki):
            raise ValueError("jednostki")
        return {
            "zapisano": dane["zapisano"], "serwer": dane["serwer"], "konta": konta, "pliki": dict(pliki), "jednostki": list(jednostki),
            "tunel": {"interfejs": dane["tunel"].get("interfejs"), "peery": list(dane["tunel"].get("peery", []))},
        }

    # --- odczyt stanu ------------------------------------------------------------------------------

    def _konta(self) -> list[Konto]:
        znane = self.konta()
        return [znane[n] for n in KONTA if n in znane]

    @staticmethod
    def _tryb(sciezka: Path) -> os.stat_result | None:
        try:
            return sciezka.lstat()
        except FileNotFoundError:
            return None

    def _prawa(self, konto: Konto) -> tuple[list[str], bool]:
        """Opisy odstępstw od praw wymaganych przez sshd i informacja, czy da się je poprawić (.ssh i plik kluczy)."""
        opisy: list[str] = []
        do_poprawy = False
        dom = self._tryb(konto.katalog)
        if dom is not None and dom.st_mode & 0o022:
            opisy.append(f"Katalog domowy konta {konto.nazwa} jest zapisywalny dla innych, więc sshd odrzuci jego klucze.")
        for sciezka, oczekiwane, nazwa in ((konto.katalog_ssh, 0o700, "katalog .ssh"), (konto.plik_kluczy, 0o600, "plik authorized_keys")):
            wpis = self._tryb(sciezka)
            if wpis is None:
                continue
            if wpis.st_uid != konto.uid:
                opisy.append(f"{nazwa.capitalize()} konta {konto.nazwa} ma innego właściciela.")
                do_poprawy = True
            if wpis.st_mode & 0o077:
                opisy.append(f"{nazwa.capitalize()} konta {konto.nazwa} ma prawa {wpis.st_mode & 0o777:o} zamiast {oczekiwane:o}.")
                do_poprawy = True
        return opisy, do_poprawy

    def _stan_konta(self, konto: Konto) -> StanKonta:
        try:
            with klucze_ssh.katalog_ssh_konta(konto.katalog, konto.uid, konto.gid) as katalog:
                bajty = None if katalog is None else klucze_ssh.przeczytaj_w_katalogu(katalog, klucze_ssh.NAZWA_PLIKU_KLUCZY, str(konto.plik_kluczy))
        except OSError as blad:
            raise BladDostepu(f"Nie udało się odczytać kluczy konta {konto.nazwa} ({_przyczyna(blad)}).") from blad
        klucze = klucze_ssh.rozbierz(bajty.decode("utf-8", errors="replace")) if bajty is not None else []
        prawa, do_poprawy = self._prawa(konto)
        return StanKonta(konto, bajty is not None, bajty, klucze, prawa, do_poprawy)

    def _pliki_sshd(self) -> dict[str, bytes]:
        """Pliki sshd_config.d zarządzane przez Danaco (nazwa zawiera „danaco”); inne pliki (systemu, chmury) nie należą do wzorca."""
        wynik: dict[str, bytes] = {}
        try:
            wpisy = sorted(self.katalog_sshd.iterdir())
        except OSError as blad:
            raise BladDostepu(f"Nie udało się odczytać katalogu ustawień sshd ({blad.strerror or blad}).") from blad
        for sciezka in wpisy:
            if not WZOR_NAZWY_PLIKU_SSHD.fullmatch(sciezka.name) or ZNACZNIK_PLIKU_DANACO not in sciezka.name.lower() or not sciezka.is_file():
                continue
            try:
                if sciezka.stat().st_size > MAKS_PLIK_SSHD_B:
                    raise BladDostepu(f"Plik {sciezka.name} jest zbyt duży (limit {MAKS_PLIK_SSHD_B // 1024} KiB).")
                wynik[sciezka.name] = sciezka.read_bytes()
            except OSError as blad:
                raise BladDostepu(f"Nie udało się odczytać pliku ustawień sshd {sciezka.name} ({blad.strerror or blad}).") from blad
        return wynik

    def _skladnia(self) -> tuple[bool, str | None]:
        kod, wynik = self.wykonawca(["sshd", "-t"], LIMIT_POLECENIA_S)
        return kod == 0, None if kod == 0 else (skroc_wynik(wynik) or f"sshd -t zakończył się błędem (kod {kod}).")

    def _nasluchuje(self) -> bool:
        try:
            with socket.create_connection(("127.0.0.1", self.port_ssh), timeout=3.0) as polaczenie:
                polaczenie.settimeout(3.0)
                return polaczenie.recv(8).startswith(b"SSH-")
        except OSError:
            return False

    def _jednostka(self, nazwa: str) -> dict[str, Any] | None:
        kod, wynik = self.wykonawca(["systemctl", "show", nazwa, "--property=LoadState,ActiveState,UnitFileState"], LIMIT_POLECENIA_S)
        if kod != 0:
            return None
        wlasciwosci = dict(w.split("=", 1) for w in wynik.splitlines() if "=" in w)
        if wlasciwosci.get("LoadState") != "loaded":
            return None
        return {"aktywna": wlasciwosci.get("ActiveState") == "active", "wlaczona": wlasciwosci.get("UnitFileState") == "enabled"}

    def _jednostki_biezace(self) -> dict[str, dict[str, Any]]:
        return {n: j for n in JEDNOSTKI_SSH if (j := self._jednostka(n)) is not None}

    def _ostatnie_polaczenie_roota(self) -> dict[str, Any] | None:
        kod, wynik = self.wykonawca([
            "journalctl", "--no-pager", "--since", OKNO_DZIENNIKA_DYSKOW, "SYSLOG_IDENTIFIER=sshd-session", "SYSLOG_IDENTIFIER=sshd",
            "--grep", "Accepted publickey for root from", "-r", "-n", "1", "-o", "short-unix",
        ], LIMIT_POLECENIA_S)
        if kod not in (0, 1):  # journalctl kończy się kodem 1, gdy nic nie pasuje do wzorca
            return None
        for wiersz in wynik.splitlines():
            dopasowanie = WZOR_POLACZENIA_ROOT.match(wiersz)
            if dopasowanie:
                return {"czas": int(dopasowanie.group(1)), "adres": dopasowanie.group(2), "odcisk": dopasowanie.group(3)}
        return {}

    # --- różnice ------------------------------------------------------------------------------------

    def _roznice_kluczy(self, wzorzec: dict[str, Any], stany: dict[str, StanKonta]) -> dict[str, RoznicaKluczy]:
        return {n: klucze_ssh.roznica(wzorzec["konta"][n], stany[n].klucze) for n in wzorzec["konta"] if n in stany}

    def _roznice_sshd(self, wzorzec: dict[str, Any], biezace: dict[str, bytes], jednostki: dict[str, dict[str, Any]]) -> dict[str, Any]:
        brakujace = sorted(n for n in wzorzec["pliki"] if n not in biezace)
        zmienione = sorted(n for n, t in wzorzec["pliki"].items() if n in biezace and biezace[n] != t.encode())
        spoza = sorted(n for n in biezace if n not in wzorzec["pliki"])
        jednostki_do_poprawy = []
        for nazwa in wzorzec["jednostki"]:
            j = jednostki.get(nazwa)
            if j is None:
                jednostki_do_poprawy.append((nazwa, "brak"))
            elif not j["aktywna"]:
                jednostki_do_poprawy.append((nazwa, "zatrzymana"))
            elif not j["wlaczona"]:
                jednostki_do_poprawy.append((nazwa, "niewlaczona"))
        return {"brakujace": brakujace, "zmienione": zmienione, "spoza": spoza, "jednostki": jednostki_do_poprawy}

    # --- sprawdzenie ---------------------------------------------------------------------------------

    def sprawdz(self) -> dict[str, Any]:
        """Stan dostępu względem wzorca, tylko odczyt: klucze, sshd, tunel, komputer właściciela, dyski sieciowe i sesje Claude."""
        wzorzec = self.wzorzec()
        stany = {k.nazwa: self._stan_konta(k) for k in self._konta()}
        klucze = self._sekcja_kluczy(wzorzec, stany)
        sshd = self._sekcja_sshd(wzorzec)
        tunel = self._sekcja_tunelu()
        dyski = self._sekcja_dyskow(stany)
        claude = self._sekcja_claude()
        wiersze = [w for w in (
            {"id": "klucze", "nazwa": "Klucze logowania", "poziom": klucze["poziom"], "tekst": klucze["tekst"]},
            {"id": "sshd", "nazwa": "Usługa SSH", "poziom": sshd["poziom"], "tekst": sshd["tekst"]},
            {"id": "tunel", "nazwa": "Tunel między serwerami", "poziom": tunel["poziom"], "tekst": tunel["tekst"]},
            {"id": "komputer", "nazwa": "Komputer właściciela", "poziom": tunel["komputer_poziom"], "tekst": tunel["komputer_tekst"]} if tunel["komputer_tekst"] else None,
            {"id": "dyski", "nazwa": "Dyski sieciowe komputera", "poziom": dyski["poziom"], "tekst": dyski["tekst"]},
            {"id": "claude", "nazwa": "Sesje Claude", "poziom": claude["poziom"], "tekst": claude["tekst"]},
        ) if w]
        do_naprawy = [r for r, s in (("klucze", klucze), ("sshd", sshd), ("tunel", tunel)) if s["do_naprawy"]]
        return {
            "serwer": self.ustawienia.serwer, "sprawdzono": iso(self.teraz()), "wzorzec": self._opis_wzorca(wzorzec),
            "poziom": _ocena([w["poziom"] for w in wiersze]), "wiersze": wiersze, "do_naprawy": do_naprawy,
            "klucze": klucze, "sshd": sshd, "tunel": tunel, "dyski": dyski, "claude": claude,
        }

    def _opis_wzorca(self, wzorzec: dict[str, Any] | None) -> dict[str, Any]:
        if wzorzec is None:
            return {"jest": False}
        return {"jest": True, "zapisano": wzorzec["zapisano"], "serwer": wzorzec["serwer"]}

    def _opis_klucza(self, klucz: Klucz, stan: str) -> dict[str, Any]:
        return {
            "etykieta": etykieta_klucza(klucz), "odcisk": klucz.odcisk, "typ": klucz.typ, "opcje": klucz.nazwy_opcji,
            "ogranicza_adres": klucz.ogranicza_adres, "stan": stan,
        }

    def _sekcja_kluczy(self, wzorzec: dict[str, Any] | None, stany: dict[str, StanKonta]) -> dict[str, Any]:
        roznice = self._roznice_kluczy(wzorzec, stany) if wzorzec else {}
        konta_opis = []
        brakuje = obce = zmienione = 0
        problemy_praw = 0
        for nazwa, stan in stany.items():
            roznica = roznice.get(nazwa)
            pozycje = []
            odciski_brakujace = {k.odcisk for k in roznica.brakujace} if roznica else set()
            odciski_zmienione = {k.odcisk for pary in (roznica.zmienione if roznica else ()) for k in pary[1]}
            odciski_obce = {k.odcisk for k in roznica.obce} if roznica else set()
            for klucz in stan.klucze:
                status = "obcy" if klucz.odcisk in odciski_obce else "zmienione" if klucz.odcisk in odciski_zmienione else "ok"
                pozycje.append(self._opis_klucza(klucz, status if wzorzec else "bez-wzorca"))
            widziane = {p["odcisk"] for p in pozycje}
            for klucz in (roznica.brakujace if roznica else ()):
                if klucz.odcisk in odciski_brakujace and klucz.odcisk not in widziane:
                    pozycje.append(self._opis_klucza(klucz, "brakuje"))
                    widziane.add(klucz.odcisk)
            if roznica:
                brakuje += len({k.odcisk for k in roznica.brakujace})
                obce += len({k.odcisk for k in roznica.obce})
                zmienione += len(roznica.zmienione)
            problemy_praw += len(stan.prawa)
            konta_opis.append({
                "konto": nazwa, "plik": str(stan.konto.plik_kluczy), "katalog_ssh": str(stan.konto.katalog_ssh), "jest": stan.jest, "prawa": stan.prawa, "klucze": pozycje,
            })
        if wzorzec is None:
            poziom, tekst = "uwaga", "wzorzec nie jest jeszcze zapamiętany"
        else:
            poziom, czesci = "ok", []
            if brakuje:
                poziom = "krytyczne"
                czesci.append(f"{brakuje} brakuje")
            if zmienione:
                poziom = "krytyczne"
                czesci.append(f"{_ilosc(zmienione, 'klucz ma zmienione opcje', 'klucze mają zmienione opcje', 'kluczy ma zmienione opcje')}")
            if problemy_praw:
                poziom = "krytyczne"
                czesci.append("złe prawa do plików")
            if obce:
                poziom = "uwaga" if poziom == "ok" else poziom
                czesci.append(_ilosc(obce, "obcy klucz", "obce klucze", "obcych kluczy"))
            tekst = ", ".join(czesci) if czesci else "w porządku"
        do_naprawy = bool(wzorzec) and (any(r.do_naprawy for r in roznice.values()) or any(s.prawa_do_poprawy for s in stany.values()))
        return {
            "poziom": poziom, "tekst": tekst, "konta": konta_opis, "brakuje": brakuje, "obce": obce, "zmienione": zmienione,
            "do_naprawy": do_naprawy,
        }

    def _pliki_sshd_z_config(self) -> dict[str, bytes]:
        """Pliki sshd_config.d tego serwera z manifestu danaco-config (kolumna serwera, cel w katalogu ustawień sshd); pusty słownik, gdy repozytorium
        jest niedostępne. Źródło z manifestu musi być ścieżką względną wewnątrz `danaco-server-config` (bez `..` i bez ukośnika na początku)."""
        korzen = self.ustawienia.danaco_config.korzen
        serwer = self.ustawienia.serwer.removeprefix("danaco-")
        wynik: dict[str, bytes] = {}
        try:
            wiersze = (korzen / MANIFEST_CONFIG).read_text(encoding="utf-8").splitlines()
            for wiersz in wiersze:
                pola = wiersz.split("\t")
                if len(pola) < 3 or pola[0] != serwer or pola[0].startswith("#"):
                    continue
                cel, zrodlo = Path(pola[2]), Path(pola[1])
                if cel.parent != self.katalog_sshd or not WZOR_NAZWY_PLIKU_SSHD.fullmatch(cel.name) or ZNACZNIK_PLIKU_DANACO not in cel.name.lower():
                    continue
                if not pola[1] or zrodlo.is_absolute() or ".." in zrodlo.parts:
                    continue
                wynik[cel.name] = (korzen / "danaco-server-config" / zrodlo).read_bytes()
        except (OSError, ValueError):
            return {}
        return wynik

    def _sekcja_sshd(self, wzorzec: dict[str, Any] | None) -> dict[str, Any]:
        biezace = self._pliki_sshd()
        jednostki = self._jednostki_biezace()
        skladnia_ok, blad = self._skladnia()
        nasluchuje = self._nasluchuje()
        z_config = None if wzorzec else self._pliki_sshd_z_config()
        if wzorzec:
            roznice = self._roznice_sshd(wzorzec, biezace, jednostki)
            odniesienie = wzorzec["pliki"]
        elif z_config:
            # Wzorzec nie jest zapamiętany: pliki porównuje się z danaco-config (źródłem wdrożenia); naprawa nadal wymaga zapamiętanego wzorca.
            odniesienie = {n: t.decode("utf-8", "surrogateescape") for n, t in z_config.items()}
            roznice = {**self._roznice_sshd({"pliki": odniesienie, "jednostki": []}, biezace, jednostki), "jednostki": []}
        else:
            odniesienie = {}
            roznice = {"brakujace": [], "zmienione": [], "spoza": [], "jednostki": []}
        pliki = [{"nazwa": n, "stan": "ok" if n not in roznice["brakujace"] and n not in roznice["zmienione"] else ("brakuje" if n in roznice["brakujace"] else "zmieniony")}
                 for n in sorted(set(biezace) | set(odniesienie))]
        pliki = [p if p["nazwa"] not in roznice["spoza"] else {**p, "stan": "spoza-wzorca"} for p in pliki]
        if not wzorzec and not z_config:
            pliki = [{**p, "stan": "bez-wzorca"} for p in pliki]
        poziomy = []
        czesci: list[str] = []
        if not skladnia_ok:
            poziomy.append("krytyczne")
            czesci.append("ustawienia mają błąd składni")
        if not nasluchuje:
            poziomy.append("krytyczne")
            czesci.append("usługa nie odpowiada")
        if roznice["jednostki"]:
            poziomy.append("krytyczne")
            czesci.append("usługa jest wyłączona")
        if roznice["brakujace"] or roznice["zmienione"]:
            poziomy.append("uwaga")
            czesci.append(_ilosc(len(roznice["brakujace"]) + len(roznice["zmienione"]), "plik ustawień odbiega od wzorca", "pliki ustawień odbiegają od wzorca", "plików ustawień odbiega od wzorca"))
        poziom = _ocena(poziomy)
        if czesci:
            tekst = ", ".join(czesci)
        elif wzorzec:
            tekst = "działa"
        else:
            tekst = "działa (zgodnie z danaco-config; wzorzec nie jest zapamiętany)" if z_config else "działa (bez wzorca)"
        do_naprawy = bool(wzorzec) and bool(roznice["brakujace"] or roznice["zmienione"] or roznice["jednostki"])
        return {
            "poziom": poziom, "tekst": tekst, "skladnia_ok": skladnia_ok, "blad_skladni": blad, "nasluchuje": nasluchuje,
            "katalog": str(self.katalog_sshd), "pliki": pliki, "jednostki": [{"nazwa": n, "aktywna": j["aktywna"], "wlaczona": j["wlaczona"]} for n, j in jednostki.items()],
            "do_naprawy": do_naprawy,
            "wzorzec_wymaga": roznice,
        }

    def _sekcja_tunelu(self) -> dict[str, Any]:
        stan = self.tunel.stan()
        komputer = self.tunel.komputer() if stan.get("jest") else None
        tekst, poziom = stan["tekst"], stan["poziom"]
        komputer_tekst = komputer_poziom = None
        if komputer is not None:
            peer = next((p for p in stan["peery"] if p["nazwa"] == "komputer"), None)
            if komputer["ssh_odpowiada"]:
                komputer_tekst, komputer_poziom = "odpowiada", "ok"
            elif peer is not None and peer["wiek_s"] is not None:
                komputer_tekst, komputer_poziom = f"nie odpowiada (ostatnie połączenie z tunelem było {czas_trwania(peer['wiek_s'])} temu; komputer może być wyłączony)", "info"
            else:
                komputer_tekst, komputer_poziom = "nie połączył się z tunelem (komputer może być wyłączony)", "info"
        return {
            "poziom": poziom, "tekst": tekst, "interfejs": stan.get("interfejs"), "jest": stan["jest"], "peery": stan["peery"],
            "problemy": stan["problemy"], "komputer": komputer, "komputer_tekst": komputer_tekst, "komputer_poziom": komputer_poziom,
            "do_naprawy": stan["poziom"] == "krytyczne",
        }

    def _sekcja_dyskow(self, stany: dict[str, StanKonta]) -> dict[str, Any]:
        try:
            polaczenie = self._ostatnie_polaczenie_roota()
        except BladZrodla:
            polaczenie = None
        if polaczenie is None:
            return {"poziom": "info", "tekst": "nie udało się sprawdzić dziennika połączeń", "ostatnie": None}
        if not polaczenie:
            return {
                "poziom": "uwaga", "ostatnie": None,
                "tekst": f"brak połączeń w ciągu {OKNO_DZIENNIKA_DYSKOW_DNI} dni",
            }
        root = stany.get("root")
        znany = None if root is None else any(k.odcisk == polaczenie["odcisk"] for k in root.klucze)
        kiedy = czas_lokalny(polaczenie["czas"], "%d.%m.%Y %H:%M")
        tekst = f"ostatnie połączenie {kiedy} ({czas_trwania(max(self.teraz() - polaczenie['czas'], 0))} temu)"
        poziom = "ok"
        if znany is False:
            tekst += ", kluczem, którego nie ma już w pliku roota"
            poziom = "uwaga"
        return {"poziom": poziom, "tekst": tekst, "ostatnie": {"czas": iso(polaczenie["czas"]), "adres": polaczenie["adres"], "klucz_znany": znany}}

    def _sekcja_claude(self) -> dict[str, Any]:
        # Path.exists() zwraca False także przy braku uprawnień, więc nieczytelny plik wyglądałby jak brak hasła
        try:
            self.plik_skrotu.stat()
            haslo: bool | None = True
        except FileNotFoundError:
            haslo = False
        except OSError:
            haslo = None
        try:
            odblokowane = sum(1 for _ in self.katalog_odblokowan.iterdir())
        except OSError:
            odblokowane = None
        if haslo is None:
            return {"poziom": "info", "tekst": "nie udało się sprawdzić hasła właściciela", "haslo_ustawione": None, "odblokowane": odblokowane}
        if haslo is False:
            return {"poziom": "uwaga", "tekst": "hasło właściciela nie jest ustawione", "haslo_ustawione": False, "odblokowane": odblokowane}
        tekst = "hasło ustawione" + ("" if odblokowane is None else f", odblokowanych sesji: {odblokowane}")
        return {"poziom": "ok", "tekst": tekst, "haslo_ustawione": haslo, "odblokowane": odblokowane}

    # --- plan przywracania ---------------------------------------------------------------------------

    def plan(self) -> dict[str, list[str]]:
        """Co dokładnie zmieni przywracanie: opisy po polsku (klucze, sshd, tunel); puste listy, gdy dostęp zgadza się ze wzorcem."""
        wzorzec = self._wymagany_wzorzec()
        stany = {k.nazwa: self._stan_konta(k) for k in self._konta()}
        klucze: list[str] = []
        for nazwa, roznica in self._roznice_kluczy(wzorzec, stany).items():
            klucze += [f"Konto {nazwa}: dodać klucz {etykieta_klucza(k)}." for k in roznica.brakujace]
            klucze += [f"Konto {nazwa}: przywrócić opcje klucza {etykieta_klucza(oczekiwane[0])}." for oczekiwane, _ in roznica.zmienione]
        for nazwa, stan in stany.items():
            if stan.prawa_do_poprawy:
                klucze.append(f"Konto {nazwa}: poprawić właściciela i prawa katalogu .ssh i pliku authorized_keys.")
        roznice = self._roznice_sshd(wzorzec, self._pliki_sshd(), self._jednostki_biezace())
        sshd = [f"Dodać plik ustawień sshd {n}." for n in roznice["brakujace"]]
        sshd += [f"Przywrócić treść pliku ustawień sshd {n}." for n in roznice["zmienione"]]
        sshd += [f"Uruchomić i włączyć {n}." for n, _ in roznice["jednostki"]]
        tunel = []
        stan = self.tunel.stan()
        if stan["poziom"] == "krytyczne":
            tunel.append(f"Uruchomić ponownie tunel {stan.get('interfejs') or self.tunel.interfejs}: {stan['problemy'][0] if stan['problemy'] else 'tunel nie działa'}")
        return {"klucze": klucze, "sshd": sshd, "tunel": tunel}

    def _wymagany_wzorzec(self) -> dict[str, Any]:
        wzorzec = self.wzorzec()
        if wzorzec is None:
            raise BladBrakuWzorca("Wzorzec dostępu nie jest jeszcze zapamiętany. Najpierw zapamiętaj działający dostęp jako wzorzec.")
        return wzorzec

    # --- podgląd i zapis wzorca ------------------------------------------------------------------------

    def migawka(self) -> dict[str, Any]:
        """Wzorzec zbudowany z bieżącego stanu (jeszcze niezapisany). Odmawia, gdy ustawienia sshd mają błąd."""
        skladnia_ok, blad = self._skladnia()
        if not skladnia_ok:
            raise BladDostepu(f"Nie zapamiętuję wzorca: ustawienia SSH mają błąd składni ({blad}). Wzorzec ma opisywać działający stan.")
        konta: dict[str, list[str]] = {}
        for konto in self._konta():
            stan = self._stan_konta(konto)
            if stan.jest:
                for k in stan.klucze:
                    if klucze_ssh.zawiera_znaki_sterujace(k.wiersz):
                        raise BladDostepu(f"Nie zapamiętuję wzorca: klucz {etykieta_klucza(k)} konta {konto.nazwa} ma w komentarzu lub opcjach znaki sterujące. Popraw plik authorized_keys.")
                konta[konto.nazwa] = [k.wiersz for k in stan.klucze]
        pliki = {}
        for nazwa, bajty in self._pliki_sshd().items():
            try:
                pliki[nazwa] = bajty.decode("utf-8")
            except UnicodeDecodeError as blad:
                raise BladDostepu(f"Plik ustawień sshd {nazwa} nie jest poprawnym tekstem UTF-8.") from blad
        jednostki = [n for n, j in self._jednostki_biezace().items() if j["wlaczona"]]
        if not jednostki:
            jednostki = [n for n, j in self._jednostki_biezace().items() if j["aktywna"]]
        return {
            "wersja": WERSJA_WZORCA, "zapisano": iso(self.teraz()), "serwer": self.ustawienia.serwer, "konta": konta,
            "sshd": {"pliki": pliki, "jednostki": jednostki},
            "tunel": {"interfejs": self.tunel.interfejs, "peery": self.tunel.peery_oczekiwane()},
        }

    def podglad_wzorca(self) -> tuple[list[tuple[str, str]], list[str]]:
        """Okno potwierdzenia zapisu wzorca: pary (etykieta, opis) — które klucze, dla których kont, jakie pliki i jednostki wejdą
        do wzorca — oraz ostrzeżenia o kluczach kont danaco-official i danaco-agent bez ograniczenia adresu (from=)."""
        migawka = self.migawka()
        wiersze: list[tuple[str, str]] = []
        ostrzezenia: list[str] = []
        for nazwa, linie in migawka["konta"].items():
            opisy = []
            for klucz in (klucze_ssh.rozbierz_wiersz(w) for w in linie):
                if klucz is None:
                    continue
                opisy.append(etykieta_klucza(klucz))
                if nazwa != "root" and not klucz.ogranicza_adres:
                    ostrzezenia.append(f"Klucz {etykieta_klucza(klucz)} konta {nazwa} działa z każdego adresu (nie ma opcji from=).")
            wiersze.append((f"Klucze konta {nazwa}", f"{len(opisy)}: " + "; ".join(opisy) if opisy else "brak kluczy"))
        wiersze.append(("Pliki ustawień SSH", ", ".join(sorted(migawka["sshd"]["pliki"])) or "brak"))
        wiersze.append(("Usługa SSH", ", ".join(migawka["sshd"]["jednostki"]) or "brak"))
        if migawka["tunel"]["interfejs"]:
            wiersze.append(("Tunel", f"{migawka['tunel']['interfejs']}: {', '.join(migawka['tunel']['peery']) or 'bez połączeń'}"))
        poprzedni = self.wzorzec()
        if poprzedni is not None:
            wiersze.append(("Poprzedni wzorzec", czas_lokalny(unix_z_iso(poprzedni["zapisano"]), "%d.%m.%Y %H:%M") or poprzedni["zapisano"]))
            dodane, usuniete = self._roznica_wzorcow(poprzedni, migawka)
            if dodane:
                wiersze.append(("Nowe klucze we wzorcu", "; ".join(dodane)))
            if usuniete:
                wiersze.append(("Klucze usunięte ze wzorca", "; ".join(usuniete)))
        return wiersze, ostrzezenia

    @staticmethod
    def _roznica_wzorcow(poprzedni: dict[str, Any], nowy: dict[str, Any]) -> tuple[list[str], list[str]]:
        def odciski(konta: dict[str, list[Any]]) -> dict[tuple[str, str], str]:
            wynik = {}
            for nazwa, linie in konta.items():
                for linia in linie:
                    k = linia if isinstance(linia, Klucz) else klucze_ssh.rozbierz_wiersz(linia)
                    if k is not None:
                        wynik[(nazwa, k.odcisk)] = f"{etykieta_klucza(k)} ({nazwa})"
            return wynik
        stary, nowe = odciski(poprzedni["konta"]), odciski(nowy["konta"])
        return [nowe[k] for k in nowe if k not in stary], [stary[k] for k in stary if k not in nowe]

    def zapamietaj(self) -> dict[str, Any]:
        with self.blokada:
            migawka = self.migawka()
            tresc = json.dumps(migawka, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8") + b"\n"
            try:
                klucze_ssh.zapisz_atomowo(self.plik_wzorca, tresc, os.geteuid(), os.getegid(), 0o600)
            except OSError as blad:
                raise BladDostepu(f"Nie udało się zapisać wzorca dostępu ({blad.strerror or blad}).") from blad
        liczba = sum(len(v) for v in migawka["konta"].values())
        return {"komunikat": f"Wzorzec dostępu zapamiętany: {_ilosc(liczba, 'klucz', 'klucze', 'kluczy')} dla kont {', '.join(migawka['konta'])}.", "zapisano": migawka["zapisano"]}

    # --- przywracanie kluczy ---------------------------------------------------------------------------

    def _poprawa_prawa(self, konto: Konto) -> None:
        with klucze_ssh.katalog_ssh_konta(konto.katalog, konto.uid, konto.gid) as katalog:
            if katalog is None:
                return
            os.fchown(katalog, konto.uid, konto.gid)
            os.fchmod(katalog, 0o700)
            klucze_ssh.popraw_prawa_pliku(katalog, klucze_ssh.NAZWA_PLIKU_KLUCZY, konto.uid, konto.gid, 0o600, str(konto.plik_kluczy))

    def _zapisz_klucze(self, konto: Konto, tresc: str) -> None:
        # surrogateescape zachowuje bajty spoza UTF-8 (np. w komentarzach), które odczyt zamienił na znaki zastępcze
        with klucze_ssh.katalog_ssh_konta(konto.katalog, konto.uid, konto.gid, utworz=True) as katalog:
            if katalog is None:
                raise OSError(f"Brak katalogu .ssh konta {konto.nazwa}.")
            klucze_ssh.zapisz_atomowo_w_katalogu(katalog, klucze_ssh.NAZWA_PLIKU_KLUCZY, tresc.encode("utf-8", "surrogateescape"), konto.uid, konto.gid, 0o600)

    def _cofnij_klucze(self, zapisane: list[tuple[Konto, bytes | None]]) -> None:
        for konto, poprzednie in reversed(zapisane):
            with klucze_ssh.katalog_ssh_konta(konto.katalog, konto.uid, konto.gid) as katalog:
                if katalog is None:
                    continue
                if poprzednie is None:
                    klucze_ssh.usun_w_katalogu(katalog, klucze_ssh.NAZWA_PLIKU_KLUCZY)
                else:
                    klucze_ssh.zapisz_atomowo_w_katalogu(katalog, klucze_ssh.NAZWA_PLIKU_KLUCZY, poprzednie, konto.uid, konto.gid, 0o600)

    def przywroc_klucze(self) -> list[str]:
        """Dodaje brakujące klucze i poprawia opcje oraz prawa. Nie usuwa obcych kluczy. Zwraca opisy wykonanych zmian."""
        with self.blokada:
            return self._przywroc_klucze()

    def _przywroc_klucze(self) -> list[str]:
        wzorzec = self._wymagany_wzorzec()
        zapisane: list[tuple[Konto, bytes | None]] = []
        wykonane: list[str] = []
        try:
            for konto in self._konta():
                oczekiwane = wzorzec["konta"].get(konto.nazwa)
                if oczekiwane is None:
                    continue
                stan = self._stan_konta(konto)
                roznica = klucze_ssh.roznica(oczekiwane, stan.klucze)
                if roznica.do_naprawy or (not stan.jest and oczekiwane):
                    nowa = klucze_ssh.przywroc_klucze(stan.bajty.decode("utf-8", "surrogateescape") if stan.bajty else "", oczekiwane)
                    zapisane.append((konto, stan.bajty))
                    self._zapisz_klucze(konto, nowa)
                    odczytane = {(k.odcisk, k.opcje) for k in self._stan_konta(konto).klucze}
                    brakuje = [k for k in oczekiwane if (k.odcisk, k.opcje) not in odczytane]
                    if brakuje:
                        raise BladDostepu(f"Po zapisie w pliku kluczy konta {konto.nazwa} nadal brakuje klucza {etykieta_klucza(brakuje[0])} z właściwymi opcjami.")
                    wykonane += [f"Konto {konto.nazwa}: dodano klucz {etykieta_klucza(k)}." for k in roznica.brakujace]
                    wykonane += [f"Konto {konto.nazwa}: przywrócono opcje klucza {etykieta_klucza(o[0])}." for o, _ in roznica.zmienione]
                    if not stan.jest and not roznica.brakujace:
                        wykonane.append(f"Konto {konto.nazwa}: utworzono plik authorized_keys.")
                if stan.prawa_do_poprawy:
                    self._poprawa_prawa(konto)
                    wykonane.append(f"Konto {konto.nazwa}: poprawiono właściciela i prawa katalogu .ssh oraz pliku kluczy.")
        except (BladDostepu, OSError) as blad:
            try:
                self._cofnij_klucze(zapisane)
            except OSError as blad_cofniecia:
                raise BladDostepu(
                    f"Nie udało się przywrócić kluczy ({_opis_bledu(blad)}) ani cofnąć zmian ({_opis_bledu(blad_cofniecia)}). Sprawdź pliki authorized_keys ręcznie.",
                ) from blad_cofniecia
            raise BladDostepu(f"{_opis_bledu(blad)} Zmiany w kluczach cofnięto.") from blad
        return wykonane

    def _obcy_klucz_konta(self, nazwa_konta: str, odcisk: str) -> tuple[Klucz, set[str], set[str]]:
        """Klucz z pliku konta, który nie należy do wzorca, oraz odciski kluczy wzorca i pozostałych kluczy konta; inaczej odmowa
        z powodem (to nie jest obcy klucz, nie ma go albo konto jest niepoprawne)."""
        if nazwa_konta not in KONTA or not WZOR_ODCISKU.fullmatch(odcisk):
            raise BladDostepu("Konto albo odcisk klucza są niepoprawne.")
        wzorzec = self._wymagany_wzorzec()
        konto = next((k for k in self._konta() if k.nazwa == nazwa_konta), None)
        if konto is None:
            raise BladDostepu(f"Na tym serwerze nie ma konta {nazwa_konta}.")
        stan = self._stan_konta(konto)
        klucz = next((k for k in stan.klucze if k.odcisk == odcisk), None)
        if klucz is None:
            raise BladDostepu("Tego klucza nie ma już w pliku konta. Sprawdź dostęp jeszcze raz.")
        we_wzorcu = {k.odcisk for k in wzorzec["konta"].get(nazwa_konta, [])}
        if odcisk in we_wzorcu:
            raise BladDostepu("Ten klucz należy do wzorca, więc nie jest obcy i nie zostanie usunięty.")
        return klucz, we_wzorcu, {k.odcisk for k in stan.klucze if k.odcisk != odcisk}

    def sprawdz_obcy_klucz(self, nazwa_konta: str, odcisk: str) -> Klucz:
        """Klucz z pliku konta, który nie należy do wzorca i który wolno usunąć. Skutki usunięcia (ostatni klucz konta, brak kluczy ze wzorca,
        klucz używany przy ostatnim logowaniu roota) nie blokują akcji: opisuje je `ostrzezenia_usuniecia_klucza` w oknie potwierdzenia."""
        return self._obcy_klucz_konta(nazwa_konta, odcisk)[0]

    def ostrzezenia_usuniecia_klucza(self, nazwa_konta: str, odcisk: str) -> list[str]:
        """Zdania o skutkach usunięcia obcego klucza dla okna potwierdzenia (puste, gdy nic szczególnego nie grozi)."""
        _, we_wzorcu, pozostale = self._obcy_klucz_konta(nazwa_konta, odcisk)
        ostrzezenia = []
        if not pozostale:
            ostrzezenia.append(f"To jedyny klucz konta {nazwa_konta}: po jego usunięciu nikt nie zaloguje się na to konto kluczem SSH.")
        elif we_wzorcu and not pozostale & we_wzorcu:
            ostrzezenia.append(f"Po usunięciu na koncie {nazwa_konta} nie zostanie żaden klucz ze wzorca. „Przywróć klucze SSH” dopisze je z powrotem.")
        if nazwa_konta == "root":
            ostrzezenia += self._ostrzezenie_o_uzyciu_klucza_roota(odcisk)
        return ostrzezenia

    def _ostrzezenie_o_uzyciu_klucza_roota(self, odcisk: str) -> list[str]:
        try:
            polaczenie = self._ostatnie_polaczenie_roota()
        except BladZrodla:
            polaczenie = None
        if polaczenie is None:
            return ["Nie udało się sprawdzić dziennika połączeń, więc nie wiadomo, czy ten klucz jest używany do logowania na root."]
        if polaczenie and polaczenie["odcisk"] == odcisk:
            kiedy = czas_lokalny(polaczenie["czas"], "%d.%m.%Y %H:%M")
            return [f"Tym kluczem zalogowano się na konto root przy ostatnim połączeniu ({kiedy}): klucz jest używany, a jego usunięcie odetnie tę drogę logowania."]
        return []

    def usun_obcy_klucz(self, nazwa_konta: str, odcisk: str) -> str:
        """Usuwa z pliku konta klucz spoza wzorca; zapis atomowy, z zachowaniem właściciela i praw pliku."""
        with self.blokada:
            klucz = self.sprawdz_obcy_klucz(nazwa_konta, odcisk)
            konto = next(k for k in self._konta() if k.nazwa == nazwa_konta)
            bajty = self._stan_konta(konto).bajty or b""
            nowa = klucze_ssh.usun_klucz(bajty.decode("utf-8", "surrogateescape"), odcisk)
            try:
                self._zapisz_klucze(konto, nowa)
            except OSError as blad:
                raise BladDostepu(f"Nie udało się zapisać pliku kluczy konta {nazwa_konta} ({_przyczyna(blad)}).") from blad
        return f"Usunięto obcy klucz {etykieta_klucza(klucz)} z konta {nazwa_konta}."

    # --- dodawanie klucza ------------------------------------------------------------------------------

    def _odcisk_ssh_keygen(self, klucz: Klucz) -> str:
        """Odcisk klucza według `ssh-keygen -l -f`; odmowa, gdy program nie uznaje klucza za poprawny albo podaje inny odcisk niż nasz rozbiór."""
        czesc_klucza = " ".join(klucz.wiersz[len(klucz.opcje):].split()[:2])
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".pub") as plik:
            plik.write(czesc_klucza + "\n")
            plik.flush()
            kod, wynik = self.wykonawca(["ssh-keygen", "-l", "-f", plik.name], LIMIT_POLECENIA_S)
        dopasowanie = WZOR_ODCISKU_W_WYJSCIU.search(wynik) if kod == 0 else None
        if dopasowanie is None:
            raise BladDostepu("To nie jest poprawny klucz publiczny SSH: ssh-keygen go nie rozpoznaje. Wklej jeden wiersz klucza publicznego (zwykle z pliku .pub).")
        if dopasowanie.group(0) != klucz.odcisk:
            raise BladDostepu("Klucz jest uszkodzony: odcisk liczony przez ssh-keygen różni się od odcisku z wklejonego tekstu.")
        return dopasowanie.group(0)

    def sprawdz_nowy_klucz(self, nazwa_konta: str, wiersz: str) -> tuple[Klucz, StanKonta]:
        """Klucz do dopisania: jeden wiersz, poprawny dla ssh-keygen, jeszcze nieobecny w pliku konta; w przeciwnym razie odmowa z powodem."""
        if nazwa_konta not in KONTA:
            raise BladDostepu("Klucze można dopisywać tylko do kont root, danaco-official i danaco-agent.")
        if not isinstance(wiersz, str) or "\n" in wiersz.strip() or "\r" in wiersz or klucze_ssh.zawiera_znaki_sterujace(wiersz):
            raise BladDostepu("Wklej dokładnie jeden wiersz klucza publicznego, bez znaków sterujących.")
        klucz = klucze_ssh.rozbierz_wiersz(wiersz) if 0 < len(wiersz.strip()) <= MAKS_WIERSZ_KLUCZA else None
        if klucz is None:
            raise BladDostepu("To nie jest poprawny wiersz klucza publicznego SSH (np. ssh-ed25519 AAAA… komentarz).")
        self._odcisk_ssh_keygen(klucz)
        konto = next((k for k in self._konta() if k.nazwa == nazwa_konta), None)
        if konto is None:
            raise BladDostepu(f"Na tym serwerze nie ma konta {nazwa_konta}.")
        stan = self._stan_konta(konto)
        if any(k.odcisk == klucz.odcisk for k in stan.klucze):
            raise BladDostepu(f"Ten klucz ({etykieta_klucza(klucz)}) jest już w pliku konta {nazwa_konta}.")
        if stan.bajty is not None and len(stan.bajty) + len(klucz.wiersz) + 1 > klucze_ssh.MAKS_ROZMIAR_PLIKU_B:
            raise BladDostepu(f"Plik kluczy konta {nazwa_konta} byłby za duży po dopisaniu klucza.")
        return klucz, stan

    def dodaj_klucz(self, nazwa_konta: str, wiersz: str) -> str:
        """Dopisuje klucz na końcu pliku konta (zapis atomowy, prawa i właściciel bez zmian) i sprawdza, że jest widoczny po zapisie."""
        with self.blokada:
            klucz, stan = self.sprawdz_nowy_klucz(nazwa_konta, wiersz)
            poprzednie = stan.bajty or b""
            tekst = poprzednie.decode("utf-8", "surrogateescape")
            nowa = tekst + ("" if not tekst or tekst.endswith("\n") else "\n") + klucz.wiersz + "\n"
            try:
                self._zapisz_klucze(stan.konto, nowa)
                zapisano = any(k.odcisk == klucz.odcisk for k in self._stan_konta(stan.konto).klucze)
            except OSError as blad:
                raise BladDostepu(f"Nie udało się zapisać pliku kluczy konta {nazwa_konta} ({_przyczyna(blad)}).") from blad
            if not zapisano:
                self._cofnij_klucze([(stan.konto, stan.bajty)])
                raise BladDostepu(f"Po zapisie klucza {etykieta_klucza(klucz)} nie ma w pliku konta {nazwa_konta}. Plik wrócił do poprzedniej treści.")
        return f"Dodano klucz {etykieta_klucza(klucz)} do konta {nazwa_konta}."

    # --- przywracanie sshd -------------------------------------------------------------------------------

    def _zapisz_plik_sshd(self, nazwa: str, tresc: bytes, wlasciciel: tuple[int, int] | None = None, tryb: int = 0o644) -> None:
        uid, gid = wlasciciel or self.wlasciciel_sshd
        klucze_ssh.zapisz_atomowo(self.katalog_sshd / nazwa, tresc, uid, gid, tryb)

    def _metadane_sshd(self, nazwa: str) -> tuple[int, int, int] | None:
        wpis = self._tryb(self.katalog_sshd / nazwa)
        return None if wpis is None else (wpis.st_uid, wpis.st_gid, stat.S_IMODE(wpis.st_mode))

    def _cofnij_sshd(self, poprzednie: dict[str, tuple[bytes, tuple[int, int, int]] | None]) -> None:
        """Wraca do poprzedniej treści, właściciela i praw plików; brak wpisu oznacza plik utworzony przez przywracanie."""
        for nazwa, stary in poprzednie.items():
            if stary is None:
                (self.katalog_sshd / nazwa).unlink(missing_ok=True)
            else:
                tresc, (uid, gid, tryb) = stary
                self._zapisz_plik_sshd(nazwa, tresc, (uid, gid), tryb)

    def _uruchom_jednostki(self, jednostki: list[tuple[str, str]]) -> list[str]:
        wykonane = []
        for nazwa, powod in jednostki:
            if powod == "brak":
                raise BladDostepu(f"Jednostki {nazwa} nie ma w systemie, więc nie da się jej uruchomić.")
            kod, wynik = self.wykonawca(["systemctl", "enable", "--now", nazwa], LIMIT_POLECENIA_S)
            if kod != 0:
                raise BladDostepu(f"Nie udało się włączyć i uruchomić {nazwa} ({skroc_wynik(wynik) or 'bez opisu błędu'}).")
            wykonane.append(f"Uruchomiono i włączono {nazwa}.")
        return wykonane

    def _przeladuj_sshd(self) -> str | None:
        for nazwa in JEDNOSTKI_PRZELADOWANIA:
            j = self._jednostka(nazwa)
            if j is not None and j["aktywna"]:
                kod, wynik = self.wykonawca(["systemctl", "reload", nazwa], LIMIT_POLECENIA_S)
                if kod != 0:
                    raise BladDostepu(f"Nie udało się przeładować {nazwa} ({skroc_wynik(wynik) or 'bez opisu błędu'}).")
                return f"Przeładowano {nazwa}."
        return None

    def przywroc_sshd(self) -> list[str]:
        """Przywraca pliki sshd_config.d i jednostki ssh. Nowe ustawienia obowiązują dopiero po `sshd -t`; przy błędzie wracają stare."""
        with self.blokada:
            return self._przywroc_sshd()

    def _przywroc_sshd(self) -> list[str]:
        wzorzec = self._wymagany_wzorzec()
        biezace = self._pliki_sshd()
        roznice = self._roznice_sshd(wzorzec, biezace, self._jednostki_biezace())
        do_zapisu = roznice["brakujace"] + roznice["zmienione"]
        if not do_zapisu and not roznice["jednostki"]:
            return []
        poprzednie: dict[str, tuple[bytes, tuple[int, int, int]] | None] = {}
        wykonane: list[str] = []
        przeladowano = False
        try:
            for nazwa in do_zapisu:
                metadane = self._metadane_sshd(nazwa)
                poprzednie[nazwa] = None if nazwa not in biezace or metadane is None else (biezace[nazwa], metadane)
                self._zapisz_plik_sshd(nazwa, wzorzec["pliki"][nazwa].encode("utf-8"))
                wykonane.append(f"Przywrócono plik ustawień sshd {nazwa}.")
            skladnia_ok, blad = self._skladnia()
            if not skladnia_ok:
                raise BladDostepu(f"Po przywróceniu plików sshd odrzucił ustawienia: {blad}.")
            wykonane += self._uruchom_jednostki(roznice["jednostki"])
            if do_zapisu:
                przeladowano = True
                przeladowanie = self._przeladuj_sshd()
                if przeladowanie:
                    wykonane.append(przeladowanie)
            if not self._nasluchuje():
                raise BladDostepu("Po zmianach usługa SSH nie odpowiada na porcie 22.")
        except (BladDostepu, OSError) as blad:
            try:
                self._cofnij_sshd(poprzednie)
                skladnia_ok, blad_skladni = self._skladnia()
                if not skladnia_ok:
                    raise BladDostepu(f"po cofnięciu sshd nadal zgłasza błąd: {blad_skladni}")
                if przeladowano:
                    self._przeladuj_sshd()
            except (BladDostepu, OSError) as blad_cofniecia:
                raise BladDostepu(
                    f"{_opis_bledu(blad)} Nie udało się też cofnąć zmian w ustawieniach sshd ({_opis_bledu(blad_cofniecia)}). Sprawdź /etc/ssh/sshd_config.d ręcznie.",
                ) from blad_cofniecia
            raise BladDostepu(f"{_opis_bledu(blad)} Przywrócono poprzednie pliki, żeby nie zostawić serwera bez działającego SSH.") from blad
        return wykonane

    # --- całość --------------------------------------------------------------------------------------------

    def przywroc_wszystko(self) -> dict[str, Any]:
        """Przywraca klucze, ustawienia SSH i tunel (tylko to, co odbiega od wzorca); błąd jednego kroku nie wstrzymuje pozostałych."""
        wykonane: list[str] = []
        bledy: list[str] = []
        krok: list[tuple[str, Callable[[], list[str]]]] = [
            ("klucze", self.przywroc_klucze), ("ustawienia SSH", self.przywroc_sshd), ("tunel", self.przywroc_tunel),
        ]
        for nazwa, funkcja in krok:
            try:
                wykonane += funkcja()
            except (BladZrodla, OSError) as blad:
                bledy.append(f"{nazwa}: {_opis_bledu(blad)}")
        if bledy and not wykonane:
            raise BladDostepu("Nic nie zostało przywrócone. " + " ".join(bledy))
        if bledy:
            raise BladDostepu("Przywrócono część dostępu: " + " ".join(wykonane) + " Nie udało się: " + " ".join(bledy))
        if not wykonane:
            return {"komunikat": "Dostęp zgadza się ze wzorcem. Nie było czego przywracać.", "wiersze": []}
        return {"komunikat": f"Dostęp przywrócony ({_ilosc(len(wykonane), 'zmiana', 'zmiany', 'zmian')}).", "wiersze": wykonane}

    def przywroc_tunel(self) -> list[str]:
        """Uruchamia tunel ponownie tylko wtedy, gdy nie działa połączenie z drugim serwerem albo samego interfejsu nie ma."""
        stan = self.tunel.stan()
        if stan["poziom"] != "krytyczne":
            return []
        return self.uruchom_tunel_ponownie()

    def uruchom_tunel_ponownie(self) -> list[str]:
        if not self.blokada_tunelu.acquire(blocking=False):
            raise BladDostepu("Tunel jest właśnie uruchamiany ponownie. Poczekaj na koniec tej operacji.")
        try:
            wynik = self.tunel.uruchom_ponownie()
        finally:
            self.blokada_tunelu.release()
        serwery = ", ".join(f"{n} ({w} s temu)" for n, w in wynik["uzgodnienie_s"].items())
        zdanie = f"Tunel {self.tunel.interfejs} uruchomiony ponownie ({wynik['sposob']})"
        return [zdanie + (f"; uzgodnienie z {serwery}." if serwery else ".")]
