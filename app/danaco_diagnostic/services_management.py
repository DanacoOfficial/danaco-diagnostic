# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Zarządzanie jednostkami systemd ze strony: dozwolone działania według stanu, zależności, skutki, dziennik i wykonanie.

Moduł operuje na nazwie jednostki i słowniku jej właściwości z `systemctl show`, a nie na liście usług ani na stronie,
żeby korzystały z niego także inne rodzaje jednostek (np. timery). Żadna usługa nie jest chroniona przed zatrzymaniem,
wyłączeniem ani ponownym uruchomieniem (decyzja właściciela z 11.10.2026): usługa krytyczna dla serwera (`krytyczne.USLUGI_KRYTYCZNE`:
SSH, systemd, Docker, Caddy, ta strona, bazy danych) dostaje w oknie potwierdzenia wyraźny opis skutku i ryzyko wysokie.
Odmowa dotyczy wyłącznie tego, czego systemd i tak nie wykona: szablonu bez instancji, jednostki zamaskowanej albo niewczytanej.
"""

import glob
import json
import re
import subprocess
from dataclasses import dataclass, field
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Any

from . import caddy_read as caddy_odczyt, caddy_validation as caddy_walidacja, units as jednostki, critical as krytyczne
from .log import dziennik
from .context import BladZrodla, Kontekst, czas_lokalny
from .cleanup import oczysc_tekst
from .authentication import BladAkcji

JEDNOSTKA_DIAGNOSTYKI = "danaco-diagnostic.service"
JEDNOSTKA_ZAPLANOWANEGO_RESTARTU = "danaco-diagnostic-restart-uslugi"
OPOZNIENIE_RESTARTU_S = 2
# Restart tych usług zrywa połączenie samej strony, więc idzie przez zaplanowanie z krótkim opóźnieniem.
USLUGI_RESTARTOWANE_Z_OPOZNIENIEM = ("danaco-diagnostic.service", "danaco-caddy.service", "caddy.service")
JEDNOSTKA_ZAPLANOWANEGO_ZATRZYMANIA = "danaco-diagnostic-stop-uslugi"
RESTART = "restart-uslugi"
ZATRZYMAJ = "zatrzymaj-usluge"
URUCHOM = "uruchom-usluge"
WLACZ = "wlacz-usluge-przy-starcie"
WYLACZ = "wylacz-usluge-przy-starcie"
AKCJE_USLUG = (RESTART, ZATRZYMAJ, URUCHOM, WLACZ, WYLACZ)

STANY_DZIALAJACE = ("active", "reloading", "activating")
STANY_ZATRZYMANE = ("inactive", "failed")
LIMIT_ZMIANY_STANU_S = 30
LIMIT_POLECENIA_S = 15.0
ODSTEP_SPRAWDZANIA_S = 1.0
LIMIT_ZATRZYMANIA_S = 45.0
WIERSZE_DZIENNIKA = 12
MAKS_DLUGOSC_WIERSZA_DZIENNIKA = 300
MAKS_NA_LISCIE = 12
RODZAJE_WIDOCZNE_W_ZALEZNOSCIACH = (".service", ".socket", ".mount", ".path", ".timer")
SCIEZKI_CADDY = ("/etc/caddy/Caddyfile", "/etc/caddy/witryny/*.caddy")
ETYKIETY_STANU = {
    "dziala": "działa", "awaria": "zatrzymana z błędem", "uruchamia": "uruchamia się",
    "zatrzymuje": "zatrzymuje się", "zatrzymana": "zatrzymana",
}
STANY_PO_POLSKU = {
    "active": "dziala", "reloading": "dziala", "failed": "awaria", "activating": "uruchamia",
    "deactivating": "zatrzymuje", "inactive": "zatrzymana",
}

POWODY_PLIKU_JEDNOSTKI = {
    "static": "To usługa wbudowana, bez ustawienia uruchamiania przy starcie: uruchamia ją system albo inna usługa, więc nie da się jej włączyć ani wyłączyć.",
    "indirect": "Ta usługa uruchamia się przez inną, powiązaną jednostkę i nie ma własnego ustawienia uruchamiania przy starcie.",
    "generated": "Tę usługę utworzył system automatycznie, więc jej uruchamiania przy starcie nie da się zmienić.",
    "transient": "To usługa tymczasowa, utworzona na chwilę. Zniknie sama, więc jej uruchamiania przy starcie nie da się zmienić.",
    "alias": "To inna nazwa tej samej usługi. Uruchamianie przy starcie ustawia się przy jej głównej nazwie.",
    "linked": "Plik tej usługi jest tylko dowiązaniem do pliku spoza systemu, więc jej uruchamiania przy starcie nie da się zmienić z tej strony.",
    "linked-runtime": "Plik tej usługi jest tylko dowiązaniem do pliku spoza systemu, więc jej uruchamiania przy starcie nie da się zmienić z tej strony.",
}
POWOD_ZAMASKOWANEJ = (
    "Usługa jest zamaskowana, czyli celowo zablokowana w systemie: nie da się jej uruchomić ani włączyć przy starcie. "
    "Odblokowanie wymaga zmiany w systemie poza tą stroną."
)
WLASCIWOSCI_OCZEKIWANIA = ("ActiveState", "SubState", "InvocationID", "Result", "UnitFileState")
# Usługa, która wyczerpała limit uruchomień (start-limit-hit), odmawia startu, dopóki nie wyczyści się jej stanu błędu.
OSTRZEZENIE_RESET_FAILED = "Przed uruchomieniem zostanie wyczyszczony stan błędu usługi (systemctl reset-failed), bo po wyczerpaniu limitu uruchomień system odmawia startu."
POWOD_SZABLONU = "To szablon usługi: nie ma własnego stanu, uruchamiają się dopiero jego kopie (nazwa@instancja)."
WLASCIWOSCI_AKCJI = (
    "Id", "Description", "LoadState", "ActiveState", "SubState", "ActiveEnterTimestamp", "InactiveEnterTimestamp", "MainPID", "UnitFileState",
    "Result", "TriggeredBy", "InvocationID", "ControlGroup", "ExecStart", "User", "Type",
)


class ZarzadzanieUslugamiBlad(BladZrodla):
    """Odczyt stanu jednostki albo zależności nie powiódł się; komunikat jest po polsku."""


@dataclass
class Zaleznosci:
    zatrzymaja_sie: list[str] = field(default_factory=list)
    korzystaja: list[str] = field(default_factory=list)
    witryny: list[str] = field(default_factory=list)
    nieznane: bool = False

    @property
    def liczba(self) -> int:
        return len(self.zatrzymaja_sie) + len(self.korzystaja) + len(self.witryny)


@dataclass
class Przygotowanie:
    opis: str
    ostrzezenia: list[str]
    ryzyko: str
    ryzyko_powod: str
    odwracalne: str
    cofniecie: str
    szczegoly: list[tuple[str, str]]
    krytyczne: str | None = None


def _pasuje(jednostka: str, wzorce: tuple[str, ...]) -> bool:
    return any(fnmatchcase(jednostka, w) for w in wzorce)


def nazwa_poprawna(jednostka: str) -> bool:
    return jednostki.nazwa_jednostki_poprawna(jednostka, "service")


def szablon_bez_instancji(jednostka: str) -> bool:
    return "@." in jednostka


def ocen_akcje(w: dict[str, str]) -> tuple[list[str], dict[str, str]]:
    """Działania dostępne dla jednostki o właściwościach `w` oraz powody, dla których systemd nie wykona działania mającego sens dla jej stanu
    (usługa zamaskowana, bez ustawienia uruchamiania przy starcie). Krytyczność usługi niczego tu nie odbiera: okno potwierdzenia opisuje skutki."""
    jednostka = w.get("Id", "")
    if not nazwa_poprawna(jednostka) or szablon_bez_instancji(jednostka):
        return [], {}
    akcje: list[str] = []
    blokady: dict[str, str] = {}
    ladowanie, plik, aktywny = w.get("LoadState", ""), w.get("UnitFileState", ""), w.get("ActiveState", "")
    if ladowanie == "masked" or plik.startswith("masked"):
        return [], {URUCHOM: POWOD_ZAMASKOWANEJ, WLACZ: POWOD_ZAMASKOWANEJ}
    if ladowanie != "loaded":
        return [], {}
    if aktywny in STANY_DZIALAJACE:
        akcje += [ZATRZYMAJ, RESTART]
    elif aktywny in STANY_ZATRZYMANE:
        akcje.append(URUCHOM)
    if plik in ("enabled", "enabled-runtime"):
        akcje.append(WYLACZ)
    elif plik == "disabled":
        akcje.append(WLACZ)
    elif plik:
        blokady[WLACZ] = POWODY_PLIKU_JEDNOSTKI.get(plik, "Uruchamiania tej usługi przy starcie nie da się zmienić z tej strony.")
    return akcje, blokady


def restart_dozwolony(jednostka: str) -> bool:
    # Restart zatrzymanej usługi ją uruchamia, więc dotyczy każdej poprawnej nazwy usługi, także krytycznej.
    return nazwa_poprawna(jednostka) and not szablon_bez_instancji(jednostka)


# --- odczyt ----------------------------------------------------------------------------------


def odczytaj(k: Kontekst, jednostka: str, wlasciwosci: tuple[str, ...] = WLASCIWOSCI_AKCJI) -> dict[str, str]:
    return jednostki.odczytaj_jedna(k, jednostka, wlasciwosci)


def _stan_po_polsku(w: dict[str, str]) -> str:
    return STANY_PO_POLSKU.get(w.get("ActiveState", ""), "zatrzymana")


def _od_kiedy(w: dict[str, str]) -> str | None:
    pole = "ActiveEnterTimestamp" if _stan_po_polsku(w) == "dziala" else "InactiveEnterTimestamp"
    znacznik = w.get(pole, "")
    sekundy = int(znacznik[1:]) if znacznik.startswith("@") and znacznik[1:].isdigit() else None
    return czas_lokalny(sekundy, "%Y-%m-%d %H:%M") if sekundy else None


def wiersze_dziennika(k: Kontekst, jednostka: str) -> list[str]:
    """Ostatnie wiersze dziennika jednostki z zamaskowanymi hasłami i kluczami; pusta lista, gdy dziennika nie da się odczytać."""
    try:
        kod, tekst = k.uruchom(["journalctl", "-u", jednostka, "-n", str(WIERSZE_DZIENNIKA), "--no-pager", "-o", "short-iso", "-q"], LIMIT_POLECENIA_S)
    except BladZrodla as blad:
        dziennik.blad_zrodla("dziennik-uslugi", blad)
        return []
    if kod != 0:
        dziennik.blad_zrodla("dziennik-uslugi", RuntimeError(f"journalctl zakończył się kodem {kod}"))
        return []
    return [oczysc_tekst(wiersz, MAKS_DLUGOSC_WIERSZA_DZIENNIKA) for wiersz in tekst.splitlines() if wiersz.strip()]


# --- zależności ------------------------------------------------------------------------------


def _widoczne(nazwy: list[str], pomin: str) -> list[str]:
    return [n for n in dict.fromkeys(nazwy) if n != pomin and n.endswith(RODZAJE_WIDOCZNE_W_ZALEZNOSCIACH)]


def _aktywne(k: Kontekst, nazwy: list[str]) -> list[str]:
    if not nazwy:
        return []
    kod, tekst = k.uruchom(["systemctl", "show", "--no-pager", "-p", "Id,ActiveState", *nazwy], LIMIT_POLECENIA_S)
    if kod != 0:
        raise ZarzadzanieUslugamiBlad("Nie udało się sprawdzić stanu usług zależnych.")
    aktywne = []
    for w in jednostki.rozbierz_show(tekst):
        if w.get("ActiveState") in STANY_DZIALAJACE:
            aktywne.append(w.get("Id", ""))
    return [n for n in nazwy if n in aktywne]


def _porty_jednostki(k: Kontekst, w: dict[str, str]) -> set[int]:
    grupa = w.get("ControlGroup", "")
    if not grupa.startswith("/"):
        return set()
    plik = k.sys / "fs" / "cgroup" / grupa.lstrip("/") / "cgroup.procs"
    try:
        pidy = {int(x) for x in plik.read_text(encoding="ascii").split()}
    except (OSError, ValueError):
        return set()
    kod, tekst = k.uruchom(["ss", "-ltnpH"], LIMIT_POLECENIA_S)
    if kod != 0:
        return set()
    porty: set[int] = set()
    for wiersz in tekst.splitlines():
        pola = wiersz.split()
        if len(pola) < 5 or not any(int(p) in pidy for p in re.findall(r"pid=(\d+)", wiersz)):
            continue
        port = pola[3].rsplit(":", 1)[-1]
        if port.isdigit():
            porty.add(int(port))
    return porty


_UPSTREAM_LOKALNY = re.compile(r"(?:https?://)?(?:127\.0\.0\.1|localhost|\[::1\]):(\d+)")


def _kieruje_na_port(dyrektywy: list[caddy_odczyt.Dyrektywa], porty: set[int]) -> bool:
    for d in dyrektywy:
        if d.nazwa == "reverse_proxy":
            for argument in d.argumenty:
                dopasowanie = _UPSTREAM_LOKALNY.fullmatch(argument)
                if dopasowanie and int(dopasowanie.group(1)) in porty:
                    return True
        if d.podrzedne and _kieruje_na_port(d.podrzedne, porty):
            return True
    return False


def witryny_caddy(porty: set[int], sciezki: tuple[str, ...] | None = None) -> list[str]:
    """Witryny z konfiguracji Caddy, które kierują ruch (reverse_proxy) na jeden z `porty` na tym samym serwerze."""
    if not porty:
        return []
    sciezki = SCIEZKI_CADDY if sciezki is None else sciezki
    pliki = [Path(plik) for sciezka in sciezki for plik in sorted(glob.glob(sciezka))]
    konfiguracja = caddy_odczyt.wczytaj(pliki)
    for blad in konfiguracja.bledy:
        dziennik.blad_zrodla("caddy-konfiguracja", OSError(blad))
    witryny: list[str] = []
    for witryna in konfiguracja.witryny:
        adres = ", ".join(witryna.adresy)
        dyrektywy = caddy_odczyt.dyrektywy_pierwszego_poziomu(witryna.dyrektywy, konfiguracja.fragmenty)
        if adres not in witryny and _kieruje_na_port(dyrektywy, porty):
            witryny.append(adres)
    return witryny


def zaleznosci(k: Kontekst, jednostka: str, w: dict[str, str], sciezki_caddy: tuple[str, ...] | None = None) -> Zaleznosci:
    """Co zależy od jednostki: usługi zatrzymywane razem z nią, usługi, które z niej korzystają, i witryny Caddy z ruchem do jej portu."""
    wynik = Zaleznosci()
    try:
        kod, tekst = k.uruchom(["systemctl", "show", "--no-pager", "-p", "RequiredBy,BoundBy,ConsistsOf", jednostka], LIMIT_POLECENIA_S)
        if kod != 0:
            raise ZarzadzanieUslugamiBlad("Nie udało się odczytać zależności usługi.")
        twarde = next(iter(jednostki.rozbierz_show(tekst)), {})
        nazwy = [n for pole in ("RequiredBy", "BoundBy", "ConsistsOf") for n in twarde.get(pole, "").split()]
        wynik.zatrzymaja_sie = _aktywne(k, _widoczne(nazwy, jednostka))
        kod, tekst = k.uruchom(["systemctl", "list-dependencies", "--reverse", "--plain", "--no-pager", jednostka], LIMIT_POLECENIA_S)
        if kod != 0:
            raise ZarzadzanieUslugamiBlad("Nie udało się odczytać listy usług zależnych.")
        wszystkie = _widoczne([wiersz.strip() for wiersz in tekst.splitlines()[1:]], jednostka)
        wynik.korzystaja = _aktywne(k, [n for n in wszystkie if n not in wynik.zatrzymaja_sie])
        wynik.witryny = witryny_caddy(_porty_jednostki(k, w), sciezki_caddy)
    except BladZrodla as blad:
        dziennik.blad_zrodla("zaleznosci-uslugi", blad)
        wynik.nieznane = True
    return wynik


def _lista(nazwy: list[str]) -> str:
    widoczne = ", ".join(nazwy[:MAKS_NA_LISCIE])
    return widoczne + (f" i {len(nazwy) - MAKS_NA_LISCIE} innych" if len(nazwy) > MAKS_NA_LISCIE else "")


def _opis_zaleznosci(z: Zaleznosci, zatrzymanie: bool) -> tuple[list[str], list[tuple[str, str]]]:
    ostrzezenia: list[str] = []
    szczegoly: list[tuple[str, str]] = []
    if z.nieznane:
        ostrzezenia.append("Nie udało się sprawdzić, co zależy od tej usługi, więc skutki mogą być większe, niż pokazano.")
    if z.zatrzymaja_sie:
        czynnosc = "zatrzymane" if zatrzymanie else "uruchomione ponownie"
        ostrzezenia.append(f"Razem z nią zostaną {czynnosc} usługi, które jej wymagają: {_lista(z.zatrzymaja_sie)}.")
        szczegoly.append(("Zatrzymają się razem z nią" if zatrzymanie else "Uruchomią się ponownie razem z nią", _lista(z.zatrzymaja_sie)))
    if z.korzystaja:
        ostrzezenia.append(f"Korzystają z niej i mogą przestać działać poprawnie: {_lista(z.korzystaja)}.")
        szczegoly.append(("Korzystają z niej", _lista(z.korzystaja)))
    if z.witryny:
        ostrzezenia.append(f"Przez Caddy ruch z witryn trafia do tej usługi: {_lista(z.witryny)}. W czasie przerwy zobaczą one błąd.")
        szczegoly.append(("Witryny kierujące do niej ruch", _lista(z.witryny)))
    return ostrzezenia, szczegoly


# --- sprawdzenie konfiguracji Caddy ----------------------------------------------------------


def _argumenty_uruchomienia(w: dict[str, str]) -> list[str]:
    dopasowanie = re.search(r"argv\[\]=(.*?) ;", w.get("ExecStart", ""))
    return dopasowanie.group(1).split() if dopasowanie else []


def walidacja_caddy(k: Kontekst, w: dict[str, str]) -> dict[str, Any] | None:
    """Wynik `caddy validate` dla pliku ustawień z polecenia jednostki: `poprawne`, `plik_ustawien` i `blad` (opis z `caddy_walidacja`).

    None, gdy program nie jest rozpoznany jako Caddy albo w poleceniu nie ma pliku ustawień."""
    argv = _argumenty_uruchomienia(w)
    indeks = argv.index("--config") if "--config" in argv else -1
    if not argv or Path(argv[0]).name != "caddy" or indeks < 0 or indeks + 1 >= len(argv):
        return None
    from . import neighbors as sasiedzi  # leniwie: ten sam przełącznik root/usługa co drogi SSH (testy podstawiają go w tests/__init__.py)
    if not sasiedzi._dziala_jako_root():
        return _walidacja_caddy_jako_root(argv[indeks + 1])
    # Sprawdzenie otwiera plik dziennika z ustawień; jako root mogłoby przy rotacji zostawić go właścicielowi, którego Caddy nie zapisze.
    uzytkownik = w.get("User", "")
    przebranie = ["setpriv", "--reuid", uzytkownik, "--regid", uzytkownik, "--init-groups"] if uzytkownik and uzytkownik != "root" else []
    # Caddy wypisuje przyczynę błędu na stderr, a wykonawca poleceń zwraca tylko stdout.
    kod, tekst = k.uruchom(["sh", "-c", 'exec "$@" 2>&1', "sh", *przebranie, argv[0], "validate", "--config", argv[indeks + 1]], 30.0)
    return {"poprawne": kod == 0, "plik_ustawien": argv[indeks + 1], "blad": None if kod == 0 else caddy_walidacja.opis_bledu(tekst, argv[indeks + 1])}


def _walidacja_caddy_jako_root(plik_ustawien: str) -> dict[str, Any]:
    """Usługa panelu działa bez CAP_SETUID, więc `setpriv` na konto Caddy kończyło się błędem „setresuid failed”, pokazywanym jako błąd ustawień.
    Sprawdzenie idzie więc odczytem `caddy-sprawdzenie` przez dozwolone `sudo -n danaco-diagnostic zarzadzanie-odczyt` (jako root, ten sam kod)."""
    from .context import SRODOWISKO_POLECEN
    from .task_details import NAKLADKA
    zlecenie = json.dumps({"odczyt": "caddy-sprawdzenie", "parametry": {}}).encode("utf-8") + b"\n"
    try:
        wynik = subprocess.run(["sudo", "-n", NAKLADKA, "zarzadzanie-odczyt", "-"], input=zlecenie, capture_output=True, timeout=60, env=SRODOWISKO_POLECEN, check=False)
        dane = json.loads(wynik.stdout) if wynik.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired, ValueError) as blad:
        raise BladAkcji("blad-wykonania", f"Nie udało się uruchomić sprawdzenia ustawień Caddy: {blad}") from blad
    if not isinstance(dane, dict) or "poprawne" not in dane:
        powod = wynik.stderr.decode("utf-8", errors="replace").strip()[:300] or f"kod {wynik.returncode}"
        raise BladAkcji("blad-wykonania", f"Nie udało się uruchomić sprawdzenia ustawień Caddy (to nie jest błąd ustawień): {powod}")
    return {"poprawne": bool(dane["poprawne"]), "plik_ustawien": dane.get("plik_ustawien") or plik_ustawien, "blad": dane.get("blad")}


def sprawdz_konfiguracje_caddy(
    k: Kontekst, w: dict[str, str], skutek: str = "po ponownym uruchomieniu usługa by nie wstała i strony przestałyby działać", *, wymagane: bool = False,
) -> None:
    """Przed ponownym uruchomieniem Caddy sprawdza jego plik ustawień: z błędem usługa by nie wstała, a strony zniknęłyby.

    Gdy program nie jest rozpoznany jako Caddy albo nie ma w poleceniu pliku ustawień, sprawdzenie jest pominięte; przy `wymagane`
    pominięcie jest odmową, bo operacja bez sprawdzenia mogłaby zepsuć działający Caddy."""
    wynik = walidacja_caddy(k, w)
    if wynik is None:
        if wymagane:
            raise BladAkcji("cel-niedozwolony", "Nie udało się rozpoznać programu Caddy i jego pliku ustawień w jednostce usługi, więc nie da się ich sprawdzić. Operacja została wstrzymana.")
        return
    if not wynik["poprawne"]:
        raise BladAkcji("cel-niedozwolony", f"Ustawienia Caddy zawierają błąd, więc {skutek}. {wynik['blad']['komunikat']}")


def ostrzezenie_konfiguracji_caddy(k: Kontekst, w: dict[str, str]) -> str | None:
    """Zdanie ostrzeżenia, gdy plik ustawień Caddy z jednostki ma błąd (po ponownym uruchomieniu usługa by nie wstała); None, gdy plik jest
    poprawny albo jednostka nie jest rozpoznana jako Caddy. Ostrzeżenie niczego nie blokuje: decyzję podejmuje właściciel w oknie potwierdzenia."""
    wynik = walidacja_caddy(k, w)
    if wynik is None or wynik["poprawne"]:
        return None
    return f"Ustawienia Caddy zawierają błąd, więc po ponownym uruchomieniu usługa najprawdopodobniej nie wstanie i strony przestaną działać. {wynik['blad']['komunikat']}"


# --- sprawdzenie, czy akcja ma sens ----------------------------------------------------------


def sprawdz_dozwolone(akcja: str, w: dict[str, str]) -> None:
    """Odmawia tylko wtedy, gdy działanie nie ma sensu albo systemd go nie wykona (szablon, jednostka zamaskowana lub nieistniejąca, stan inny niż zakłada działanie)."""
    jednostka = w.get("Id", "")
    if szablon_bez_instancji(jednostka):
        raise BladAkcji("cel-niedozwolony", POWOD_SZABLONU)
    if w.get("LoadState") == "masked" or w.get("UnitFileState", "").startswith("masked"):
        raise BladAkcji("cel-niedozwolony", POWOD_ZAMASKOWANEJ)
    if w.get("LoadState") != "loaded":
        raise BladAkcji("cel-niedozwolony", f"Usługa {jednostka} nie istnieje na tym serwerze.")
    akcje, blokady = ocen_akcje(w)
    if akcja == RESTART:
        return
    if akcja in akcje:
        return
    if akcja in blokady:
        raise BladAkcji("cel-niedozwolony", blokady[akcja])
    aktywny = w.get("ActiveState") in STANY_DZIALAJACE
    brak_sensu = {
        ZATRZYMAJ: "Usługa już jest zatrzymana.",
        URUCHOM: "Usługa już działa.",
        WLACZ: "Usługa już uruchamia się przy starcie serwera.",
        WYLACZ: "Usługa już nie uruchamia się przy starcie serwera.",
    }
    if akcja == URUCHOM and not aktywny and w.get("ActiveState") not in STANY_ZATRZYMANE:
        brak_sensu[URUCHOM] = "Usługa właśnie zmienia stan. Poczekaj chwilę i odśwież stronę."
    raise BladAkcji("cel-zmienil-sie", f"{brak_sensu[akcja]} Odśwież stronę, bo jej stan się zmienił.")


# --- przygotowanie ---------------------------------------------------------------------------


def _fakty(w: dict[str, str]) -> list[tuple[str, str]]:
    stan = _stan_po_polsku(w)
    fakty = [("Stan", ETYKIETY_STANU.get(stan, stan)), ("Opis", w.get("Description") or "brak")]
    od = _od_kiedy(w)
    if od:
        fakty.insert(1, ("W tym stanie od", od))
    plik = w.get("UnitFileState", "")
    fakty.append(("Uruchamia się przy starcie serwera", "tak" if plik in ("enabled", "enabled-runtime") else "nie"))
    return fakty


def _ostrzezenia_wyzwalaczy(w: dict[str, str]) -> list[str]:
    wyzwalacze = w.get("TriggeredBy", "").split()
    if not wyzwalacze:
        return []
    return [f"Usługę może uruchomić z powrotem {', '.join(wyzwalacze)} (harmonogram albo połączenie), choć ją zatrzymasz."]


def _ryzyko_zatrzymania(z: Zaleznosci) -> tuple[str, str]:
    if z.zatrzymaja_sie or z.witryny:
        return "wysokie", "razem z usługą przestaną działać inne usługi albo witryny, które na niej polegają."
    return "srednie", "usługa przestanie odpowiadać, a jej użytkownicy zobaczą przerwę w działaniu."


def _przygotuj_zatrzymanie(k: Kontekst, serwer: str, jednostka: str, w: dict[str, str]) -> Przygotowanie:
    z = zaleznosci(k, jednostka, w)
    ostrzezenia, szczegoly = _opis_zaleznosci(z, True)
    wpis = krytyczne.usluga(jednostka)
    ostrzezenia = [
        "Usługa zostanie zatrzymana. Do czasu ręcznego uruchomienia nie będzie działać, a trwające połączenia z nią zostaną przerwane.",
        *ostrzezenia, *_ostrzezenia_wyzwalaczy(w),
    ]
    if _pasuje(jednostka, USLUGI_RESTARTOWANE_Z_OPOZNIENIEM):
        ostrzezenia.append("Zatrzymanie nastąpi za kilka sekund, żeby ta strona zdążyła pokazać wynik. Potem przestanie odpowiadać, a uruchomisz usługę z diagnostyki drugiego serwera albo na konsoli.")
    if w.get("UnitFileState") in ("enabled", "enabled-runtime"):
        ostrzezenia.append("Po następnym uruchomieniu serwera usługa wystartuje sama, bo jest włączona przy starcie.")
    ryzyko, powod = _ryzyko_zatrzymania(z)
    if wpis is not None:
        ostrzezenia.insert(0, krytyczne.ostrzezenie(wpis.zatrzymanie))
        ryzyko, powod = "wysokie", "to usługa krytyczna dla serwera: " + wpis.zatrzymanie[0].lower() + wpis.zatrzymanie[1:]
    return Przygotowanie(
        f"Zatrzymać usługę {jednostka} na serwerze {serwer}?", ostrzezenia, ryzyko, powod, "czesciowo",
        "Usługę można uruchomić z powrotem tym samym przyciskiem. Dane zapisane na dysku zostają, przepada tylko to, co usługa trzymała w pamięci.",
        _fakty(w) + szczegoly, krytyczne=wpis.zatrzymanie if wpis is not None else None,
    )


def _przygotuj_uruchomienie(k: Kontekst, serwer: str, jednostka: str, w: dict[str, str]) -> Przygotowanie:
    ostrzezenia = ["Usługa zostanie uruchomiona i zacznie działać od razu."]
    if w.get("Type") == "oneshot":
        ostrzezenia.append("To usługa jednorazowa: wykona swoje zadanie i może od razu się zakończyć.")
    if _stan_po_polsku(w) == "awaria":
        ostrzezenia.append("Poprzednio zakończyła się błędem. Jeśli przyczyna nie zniknęła, uruchomienie znów się nie uda.")
        ostrzezenia.append(OSTRZEZENIE_RESET_FAILED)
    groza = krytyczne.groza_uruchomienia(jednostka)
    ryzyko, powod = "niskie", "uruchomienie usługi, która teraz nie działa, nie przerywa niczego innego."
    if groza is not None:
        ostrzezenia.insert(0, krytyczne.ostrzezenie(groza))
        ryzyko, powod = "wysokie", groza
    return Przygotowanie(
        f"Uruchomić usługę {jednostka} na serwerze {serwer}?", ostrzezenia, ryzyko, powod, "tak" if groza is None else "nie",
        "Usługę można zatrzymać z powrotem tym samym przyciskiem." if groza is None else "Tego uruchomienia nie da się cofnąć przyciskiem na tej stronie.",
        _fakty(w), krytyczne=groza,
    )


def _przygotuj_wlaczenie(k: Kontekst, serwer: str, jednostka: str, w: dict[str, str]) -> Przygotowanie:
    ostrzezenia = ["Usługa będzie uruchamiać się sama po każdym uruchomieniu serwera."]
    if _stan_po_polsku(w) != "dziala":
        ostrzezenia.append("Teraz usługa nadal pozostanie zatrzymana — uruchom ją osobno, jeśli ma działać od razu.")
    groza = krytyczne.groza_uruchomienia(jednostka)
    ryzyko, powod = "niskie", "zmiana dotyczy tylko następnego uruchomienia serwera i nie zmienia tego, co działa teraz."
    if groza is not None:
        ostrzezenia.insert(0, krytyczne.ostrzezenie("Przy każdym starcie serwera uruchomi się usługa, która jest groźna. " + groza))
        ryzyko, powod = "wysokie", groza
    return Przygotowanie(
        f"Włączyć uruchamianie usługi {jednostka} przy starcie serwera {serwer}?", ostrzezenia, ryzyko, powod, "tak",
        "Uruchamianie przy starcie można wyłączyć z powrotem tym samym przyciskiem.", _fakty(w), krytyczne=groza,
    )


def _przygotuj_wylaczenie(k: Kontekst, serwer: str, jednostka: str, w: dict[str, str]) -> Przygotowanie:
    z = zaleznosci(k, jednostka, w)
    ostrzezenia, szczegoly = _opis_zaleznosci(z, True)
    dziala = _stan_po_polsku(w) == "dziala"
    wpis = krytyczne.usluga(jednostka)
    ostrzezenia = [
        "Usługa nie będzie uruchamiać się sama po uruchomieniu serwera." + (" Teraz nadal działa, aż do jego ponownego uruchomienia." if dziala else ""),
        *ostrzezenia,
    ]
    if z.zatrzymaja_sie or z.korzystaja:
        ostrzezenia.append("Usługi, które jej potrzebują, mogą ją uruchomić same — wtedy wyłączenie nie wystarczy.")
    ryzyko, powod = (
        ("srednie", "po ponownym uruchomieniu serwera usługa będzie niedziałająca, i łatwo to przeoczyć.") if dziala
        else ("niskie", "usługa już teraz nie działa, a zmiana dotyczy tylko następnego uruchomienia serwera.")
    )
    if wpis is not None:
        ostrzezenia.insert(0, krytyczne.ostrzezenie(wpis.wylaczenie))
        ryzyko, powod = "wysokie", "to usługa krytyczna dla serwera: " + wpis.wylaczenie[0].lower() + wpis.wylaczenie[1:]
    return Przygotowanie(
        f"Wyłączyć uruchamianie usługi {jednostka} przy starcie serwera {serwer}?", ostrzezenia, ryzyko, powod, "tak",
        "Uruchamianie przy starcie można włączyć z powrotem tym samym przyciskiem.", _fakty(w) + szczegoly,
        krytyczne=wpis.wylaczenie if wpis is not None else None,
    )


def _przygotuj_restart(k: Kontekst, serwer: str, jednostka: str, w: dict[str, str]) -> Przygotowanie:
    stan = _stan_po_polsku(w)
    wpis = krytyczne.usluga(jednostka)
    z = zaleznosci(k, jednostka, w) if stan == "dziala" else Zaleznosci()
    zal_ostrzezenia, szczegoly = _opis_zaleznosci(z, False)
    ostrzezenia = [
        "Usługa zostanie zatrzymana i uruchomiona od nowa. W tym czasie (zwykle kilka sekund) nie będzie odpowiadać, "
        "a trwające połączenia z nią zostaną przerwane.",
    ]
    if jednostka == JEDNOSTKA_DIAGNOSTYKI:
        ostrzezenia.append("To usługa diagnostyki: ta strona na kilka sekund przestanie odpowiadać i odświeży się sama.")
    elif _pasuje(jednostka, USLUGI_RESTARTOWANE_Z_OPOZNIENIEM):
        ostrzezenia.append("Ta strona działa przez tę usługę, więc na kilka sekund przestanie odpowiadać. Odśwież ją po chwili.")
    if stan != "dziala":
        ostrzezenia.append(f"Usługa nie działa teraz poprawnie (stan: {ETYKIETY_STANU.get(stan, stan)}) — ponowne uruchomienie może przywrócić jej działanie.")
    if stan == "awaria":
        ostrzezenia.append(OSTRZEZENIE_RESET_FAILED)
    ostrzezenia += zal_ostrzezenia
    blad_caddy = ostrzezenie_konfiguracji_caddy(k, w) if wpis is not None else None
    if blad_caddy:
        ostrzezenia.insert(0, blad_caddy)
    if wpis is not None and wpis.restart:
        ostrzezenia.insert(0, krytyczne.ostrzezenie(wpis.restart))
    if blad_caddy:
        ryzyko, powod = "wysokie", "ustawienia Caddy mają błąd, więc po ponownym uruchomieniu strony mogą nie wrócić."
    elif wpis is not None and jednostka != JEDNOSTKA_DIAGNOSTYKI:
        ryzyko, powod = "wysokie", "to usługa krytyczna dla serwera, a błąd przy starcie byłby od razu widoczny."
    elif stan != "dziala" or jednostka == JEDNOSTKA_DIAGNOSTYKI:
        ryzyko, powod = "niskie", "ponowne uruchomienie usługi, która i tak nie działa poprawnie, albo usługi tej strony."
    elif z.zatrzymaja_sie or z.witryny:
        ryzyko, powod = "wysokie", "razem z usługą zostaną uruchomione ponownie inne usługi albo witryny, które na niej polegają."
    else:
        ryzyko, powod = "srednie", "usługa na chwilę przestanie odpowiadać, a jej użytkownicy zobaczą krótką przerwę."
    return Przygotowanie(
        f"Uruchomić ponownie usługę {jednostka} na serwerze {serwer}?", ostrzezenia, ryzyko, powod, "czesciowo",
        "Ponowne uruchomienie nie usuwa danych zapisanych na dysku. Przepadnie tylko to, co usługa trzymała wyłącznie w pamięci.",
        _fakty(w) + szczegoly, krytyczne=wpis.restart if wpis is not None and wpis.restart else None,
    )


PRZYGOTOWANIA = {
    RESTART: _przygotuj_restart, ZATRZYMAJ: _przygotuj_zatrzymanie, URUCHOM: _przygotuj_uruchomienie,
    WLACZ: _przygotuj_wlaczenie, WYLACZ: _przygotuj_wylaczenie,
}


def _odczytaj_cel(k: Kontekst, jednostka: str) -> dict[str, str]:
    # Szablon bez instancji: `systemctl show` kończy się wtedy błędem, a właściciel ma dostać powód, nie błąd odczytu.
    if szablon_bez_instancji(jednostka):
        raise BladAkcji("cel-niedozwolony", POWOD_SZABLONU)
    return odczytaj(k, jednostka)


def przygotuj(k: Kontekst, akcja: str, jednostka: str, serwer: str) -> Przygotowanie:
    w = _odczytaj_cel(k, jednostka)
    sprawdz_dozwolone(akcja, w)
    return PRZYGOTOWANIA[akcja](k, serwer, w.get("Id") or jednostka, w)


# --- wykonanie -------------------------------------------------------------------------------


def blad_z_dziennikiem(k: Kontekst, jednostka: str, komunikat: str) -> BladAkcji:
    wiersze = wiersze_dziennika(k, jednostka)
    return BladAkcji("blad-wykonania", komunikat, dziennik=wiersze)


def _poczekaj_na_stan(k: Kontekst, jednostka: str, spij: Any, gotowy: Any, limit_s: int | None = None) -> dict[str, str]:
    """Odpytuje stan jednostki co sekundę, aż `gotowy(właściwości)` da True albo skończy się czas; zwraca ostatnie właściwości."""
    return jednostki.poczekaj_na_stan(
        k, jednostka, WLASCIWOSCI_OCZEKIWANIA, gotowy, LIMIT_ZMIANY_STANU_S if limit_s is None else limit_s, ODSTEP_SPRAWDZANIA_S, spij,
    )


def _etykieta(w: dict[str, str]) -> str:
    return ETYKIETY_STANU.get(STANY_PO_POLSKU.get(w.get("ActiveState", ""), ""), f"{w.get('ActiveState', '?')}/{w.get('SubState', '?')}")


def wykonaj(k: Kontekst, akcja: str, jednostka: str, spij: Any) -> dict[str, Any]:
    """Wykonuje działanie na jednostce po ponownym sprawdzeniu, że nadal jest dozwolone w jej aktualnym stanie."""
    w = _odczytaj_cel(k, jednostka)
    sprawdz_dozwolone(akcja, w)
    # Opóźnione zatrzymanie i restart patrzą na nazwę główną: inna nazwa (alias) nie może ich ominąć.
    jednostka = w.get("Id") or jednostka
    if akcja == ZATRZYMAJ:
        return _zatrzymaj(k, jednostka, spij)
    if akcja == URUCHOM:
        return _uruchom(k, jednostka, spij, w)
    if akcja == RESTART:
        return _restartuj(k, jednostka, w, spij)
    return _ustaw_start(k, jednostka, w, akcja == WLACZ)


def _wyczysc_stan_bledu(k: Kontekst, jednostka: str, w: dict[str, str]) -> bool | None:
    """`systemctl reset-failed` przed startem usługi w stanie `failed` (po `start-limit-hit` start bez tego jest odrzucany).
    None — nie było czego czyścić; True — wyczyszczono; False — polecenie nie powiodło się (start i tak jest próbowany, a błąd pokaże jego dziennik)."""
    if w.get("ActiveState") != "failed":
        return None
    kod, _ = k.uruchom(["systemctl", "reset-failed", jednostka], LIMIT_POLECENIA_S)
    return kod == 0


def _zatrzymaj(k: Kontekst, jednostka: str, spij: Any) -> dict[str, Any]:
    if _pasuje(jednostka, USLUGI_RESTARTOWANE_Z_OPOZNIENIEM):
        kod, _ = k.uruchom([
            "systemd-run", f"--unit={JEDNOSTKA_ZAPLANOWANEGO_ZATRZYMANIA}", f"--on-active={OPOZNIENIE_RESTARTU_S}", "--collect",
            "/usr/bin/systemctl", "stop", jednostka,
        ], 10.0)
        if kod != 0:
            raise BladAkcji("blad-wykonania", f"Nie udało się zaplanować zatrzymania usługi {jednostka}.")
        return {
            "komunikat": f"Usługa {jednostka} zatrzyma się za chwilę. Ta strona przestanie odpowiadać, dopóki usługa nie zostanie uruchomiona ponownie (z diagnostyki drugiego serwera albo na konsoli).",
            "szczegoly": {"jednostka": jednostka},
        }
    kod, _ = k.uruchom(["systemctl", "stop", jednostka], LIMIT_ZATRZYMANIA_S)
    if kod != 0:
        raise blad_z_dziennikiem(k, jednostka, f"Nie udało się zatrzymać usługi {jednostka}.")
    w = _poczekaj_na_stan(k, jednostka, spij, lambda x: x.get("ActiveState") in STANY_ZATRZYMANE, 5)
    if w.get("ActiveState") not in STANY_ZATRZYMANE:
        raise blad_z_dziennikiem(k, jednostka, f"Usługa {jednostka} nie zatrzymała się (stan: {_etykieta(w)}).")
    return {"komunikat": f"Usługa {jednostka} została zatrzymana.", "szczegoly": {"jednostka": jednostka, "stan": w.get("ActiveState"), "pod_stan": w.get("SubState")}}


def _uruchom(k: Kontekst, jednostka: str, spij: Any, przed: dict[str, str] | None = None) -> dict[str, Any]:
    wyczyszczono = _wyczysc_stan_bledu(k, jednostka, przed or {})
    kod, _ = k.uruchom(["systemctl", "start", "--no-block", jednostka], LIMIT_POLECENIA_S)
    if kod != 0:
        raise blad_z_dziennikiem(k, jednostka, f"Nie udało się zlecić uruchomienia usługi {jednostka}.")
    w = _poczekaj_na_stan(
        k, jednostka, spij,
        lambda x: x.get("ActiveState") in ("active", "failed") or (x.get("ActiveState") == "inactive" and x.get("Result") == "success"),
    )
    stan = w.get("ActiveState")
    dopisek = " Przed startem wyczyszczono stan błędu (reset-failed)." if wyczyszczono else ""
    szczegoly = {"jednostka": jednostka, "stan": stan, "pod_stan": w.get("SubState"), **({"reset_failed": wyczyszczono} if wyczyszczono is not None else {})}
    if stan == "active":
        return {"komunikat": f"Usługa {jednostka} została uruchomiona i działa.{dopisek}", "szczegoly": szczegoly, "skutek": "ok"}
    if stan == "inactive":
        return {"komunikat": f"Usługa {jednostka} wykonała swoje zadanie i zakończyła pracę bez błędu.{dopisek}", "szczegoly": szczegoly, "skutek": "ok"}
    if stan == "failed":
        raise blad_z_dziennikiem(k, jednostka, f"Usługa {jednostka} nie uruchomiła się — start zakończył się błędem. Poniżej ostatnie wpisy jej dziennika.")
    raise blad_z_dziennikiem(k, jednostka, f"Usługa {jednostka} nie wystartowała w ciągu {LIMIT_ZMIANY_STANU_S} sekund (stan: {_etykieta(w)}).")


def _restartuj(k: Kontekst, jednostka: str, w: dict[str, str], spij: Any) -> dict[str, Any]:
    przed = w.get("InvocationID", "")
    if _pasuje(jednostka, USLUGI_RESTARTOWANE_Z_OPOZNIENIEM):
        kod, _ = k.uruchom([
            "systemd-run", f"--unit={JEDNOSTKA_ZAPLANOWANEGO_RESTARTU}", f"--on-active={OPOZNIENIE_RESTARTU_S}", "--collect",
            "/usr/bin/systemctl", "restart", jednostka,
        ], 10.0)
        if kod != 0:
            raise BladAkcji("blad-wykonania", f"Nie udało się zaplanować ponownego uruchomienia usługi {jednostka}.")
        return {
            "komunikat": f"Usługa {jednostka} uruchomi się ponownie za chwilę. Ta strona może na kilka sekund przestać odpowiadać — odśwież ją po chwili.",
            "szczegoly": {"jednostka": jednostka},
        }
    wyczyszczono = _wyczysc_stan_bledu(k, jednostka, w)
    kod, _ = k.uruchom(["systemctl", "restart", "--no-block", jednostka], LIMIT_POLECENIA_S)
    if kod != 0:
        raise blad_z_dziennikiem(k, jednostka, f"Nie udało się zlecić ponownego uruchomienia usługi {jednostka}.")
    biezace = _poczekaj_na_stan(
        k, jednostka, spij,
        lambda x: not (x.get("InvocationID", "") == przed and przed) and x.get("ActiveState") in ("active", "failed"),
    )
    stan = biezace.get("ActiveState")
    if stan == "active" and not (biezace.get("InvocationID", "") == przed and przed):
        dopisek = " Przed startem wyczyszczono stan błędu (reset-failed)." if wyczyszczono else ""
        return {
            "komunikat": f"Usługa {jednostka} została uruchomiona ponownie i działa.{dopisek}",
            "szczegoly": {"jednostka": jednostka, "stan": stan, "pod_stan": biezace.get("SubState"), **({"reset_failed": wyczyszczono} if wyczyszczono is not None else {})},
            "skutek": "ok",
        }
    if stan == "failed":
        raise blad_z_dziennikiem(k, jednostka, f"Usługa {jednostka} nie uruchomiła się ponownie — start zakończył się błędem. Poniżej ostatnie wpisy jej dziennika.")
    raise blad_z_dziennikiem(k, jednostka, f"Usługa {jednostka} nie wróciła do działania w ciągu {LIMIT_ZMIANY_STANU_S} sekund (stan: {_etykieta(biezace)}).")


def _ustaw_start(k: Kontekst, jednostka: str, w: dict[str, str], wlacz: bool) -> dict[str, Any]:
    polecenie = ["systemctl", "enable" if wlacz else "disable"]
    if not wlacz and w.get("UnitFileState") == "enabled-runtime":
        polecenie.append("--runtime")
    kod, _ = k.uruchom([*polecenie, jednostka], LIMIT_POLECENIA_S)
    if kod != 0:
        czynnosc = "włączyć" if wlacz else "wyłączyć"
        raise BladAkcji("blad-wykonania", f"Nie udało się {czynnosc} uruchamiania usługi {jednostka} przy starcie serwera.")
    po = odczytaj(k, jednostka, ("ActiveState", "SubState", "UnitFileState"))
    wlaczona = po.get("UnitFileState") in ("enabled", "enabled-runtime")
    if wlaczona != wlacz:
        raise BladAkcji("blad-wykonania", f"System przyjął polecenie, ale ustawienie usługi {jednostka} się nie zmieniło (stan pliku: {po.get('UnitFileState') or 'nieznany'}).")
    dziala = _stan_po_polsku(po) == "dziala"
    if wlacz:
        komunikat = f"Usługa {jednostka} będzie uruchamiać się przy starcie serwera." + ("" if dziala else " Teraz nadal jest zatrzymana.")
    else:
        komunikat = f"Usługa {jednostka} nie będzie uruchamiać się przy starcie serwera." + (" Teraz nadal działa." if dziala else "")
    return {"komunikat": komunikat, "szczegoly": {"jednostka": jednostka, "stan": po.get("ActiveState"), "pod_stan": po.get("SubState")}}
