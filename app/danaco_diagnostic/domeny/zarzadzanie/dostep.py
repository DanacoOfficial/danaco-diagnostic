"""Dostęp do serwera: stan kluczy SSH, ustawień sshd, tunelu danaco-vrack i sesji Claude względem zapamiętanego wzorca.

`Dostep` czyta stan (konta i ich klucze, pliki sshd_config.d zarządzane przez Danaco, jednostki ssh, nasłuch na porcie, tunel, dziennik
połączeń roota, hasło właściciela i odblokowania sesji) i składa z niego odpowiedź „Sprawdź dostęp” oraz przywracanie całości. Wzorzec,
różnice względem niego, podgląd i zapis wzorca oraz przywracanie kluczy i sshd to część klasy odziedziczona z `dostep_wzorzec.WzorzecDostepu`.
"""

import os
import pwd
import re
import socket
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import klucze_ssh
from .dostep_wzorzec import (
    JEDNOSTKI_SSH,
    KONTA,
    LIMIT_POLECENIA_S,
    MAKS_PLIK_SSHD_B,
    WZOR_NAZWY_PLIKU_SSHD,
    WZOR_ODCISKU,
    BladBrakuWzorca,
    BladDostepu,
    Konto,
    StanKonta,
    Wykonawca,
    WzorzecDostepu,
    _ilosc,
    _opis_bledu,
    _przyczyna,
    etykieta_klucza,
)
from .klucze_ssh import Klucz
from ...dostep_tunel import Tunel, skroc_wynik
from ...kontekst import BladZrodla, czas_lokalny, czas_trwania, iso, polecenie_systemowe_z_bledami
from ...ustawienia import Ustawienia

__all__ = [
    "KATALOG_SSHD", "KATALOGI_ODBLOKOWAN", "KONTA", "PLIKI_SKROTU_HASLA", "WZOR_ODCISKU", "BladBrakuWzorca", "BladDostepu", "Dostep", "Konto",
    "StanKonta", "Wykonawca", "etykieta_klucza", "konta_systemu", "wybierz_katalog_odblokowan", "wybierz_plik_skrotu_hasla",
]

KATALOG_SSHD = Path("/etc/ssh/sshd_config.d")
# Katalog odblokowań sesji i plik skrótu hasła właściciela występują na serwerach pod dwiema nazwami; obie są czytane, a wybór
# pada w `Dostep.__init__` (nie przy imporcie): katalog odblokowań — pierwszy z wpisami, plik skrótu — pierwszy w istniejącym katalogu.
KATALOGI_ODBLOKOWAN = (Path("/run/danaco-password"), Path("/run/danaco-haslo"))
PLIKI_SKROTU_HASLA = (Path("/etc/danaco/password/skrot"), Path("/etc/danaco/haslo/skrot"))
NAZWA_PLIKU_WZORCA = "wzorzec-dostepu.json"
MANIFEST_CONFIG = "danaco-server-config/deploy/manifest.tsv"
PORT_SSH = 22
ZNACZNIK_PLIKU_DANACO = "danaco"
OKNO_DZIENNIKA_DYSKOW = "-30d"
OKNO_DZIENNIKA_DYSKOW_DNI = 30
WZOR_POLACZENIA_ROOT = re.compile(r"^(\d+)(?:\.\d+)?\s+\S+\s+\S+:\s+Accepted publickey for root from (\S+) port \d+ ssh2: \S+ (SHA256:\S+)")
POZIOMY = {"ok": 0, "info": 0, "uwaga": 1, "krytyczne": 2}


def konta_systemu() -> dict[str, Konto]:
    wynik = {}
    for nazwa in KONTA:
        try:
            wpis = pwd.getpwnam(nazwa)
        except KeyError:
            continue
        wynik[nazwa] = Konto(nazwa, Path(wpis.pw_dir), wpis.pw_uid, wpis.pw_gid)
    return wynik


def _ocena(poziomy: list[str]) -> str:
    najgorszy = max((POZIOMY[p] for p in poziomy), default=0)
    return {0: "ok", 1: "uwaga", 2: "krytyczne"}[najgorszy]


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


class Dostep(WzorzecDostepu):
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
