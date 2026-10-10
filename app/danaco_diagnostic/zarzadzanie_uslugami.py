"""Zarządzanie jednostkami systemd ze strony: ochrona, dozwolone działania według stanu, zależności, dziennik i wykonanie.

Moduł operuje na nazwie jednostki i słowniku jej właściwości z `systemctl show`, a nie na liście usług ani na stronie,
żeby korzystały z niego także inne rodzaje jednostek (np. timery). Ochrona ma dwa poziomy:
- pełna (`uslugi_chronione`): usługi, których zatrzymanie, wyłączenie albo ponowne uruchomienie ze strony mogłoby odciąć
  dostęp do serwera lub zepsuć system (SSH, systemd, dbus, sieć, Docker);
- bez zatrzymania (`uslugi_bez_zatrzymania`): usługi, które wolno uruchomić ponownie (z ostrzeżeniem), ale nie wolno
  zatrzymać ani wyłączyć, bo zniknęłaby sama strona albo witryny (Caddy, diagnostyka, cron, DNS).
Osobno `uslugi_bez_uruchomienia`: usługi, których nie wolno uruchomić, uruchomić ponownie ani włączyć przy starcie
(powłoka roota bez logowania, tryby ratunkowe, wyłączenie i uśpienie serwera, czyszczenie TPM); zatrzymać i wyłączyć je wolno.
Wartości domyślne z `ustawienia.py` są minimum: ustawienia mogą listy tylko rozszerzać.
"""

import glob
import re
from dataclasses import dataclass, field
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Any

from . import caddy_odczyt, caddy_walidacja, jednostki
from .dziennik import dziennik
from .kontekst import BladZrodla, Kontekst, czas_lokalny
from .oczyszczanie import oczysc_tekst
from .ustawienia import USLUGI_BEZ_URUCHOMIENIA_DOMYSLNE, USLUGI_BEZ_ZATRZYMANIA_DOMYSLNE, USLUGI_CHRONIONE_DOMYSLNE, Ustawienia
from .uwierzytelnianie import BladAkcji

JEDNOSTKA_DIAGNOSTYKI = "danaco-diagnostic.service"
JEDNOSTKA_ZAPLANOWANEGO_RESTARTU = "danaco-diagnostic-restart-uslugi"
OPOZNIENIE_RESTARTU_S = 2
# Restart tych usług zrywa połączenie samej strony, więc idzie przez zaplanowanie z krótkim opóźnieniem.
USLUGI_RESTARTOWANE_Z_OPOZNIENIEM = ("danaco-diagnostic.service", "danaco-caddy.service", "caddy.service")
RESTART = "restart-uslugi"
ZATRZYMAJ = "zatrzymaj-usluge"
URUCHOM = "uruchom-usluge"
WLACZ = "wlacz-usluge-przy-starcie"
WYLACZ = "wylacz-usluge-przy-starcie"
AKCJE_USLUG = (RESTART, ZATRZYMAJ, URUCHOM, WLACZ, WYLACZ)

KLASA_PELNA = "pelna"
KLASA_BEZ_ZATRZYMANIA = "bez-zatrzymania"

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

# Wzorce jednostek z opisem skutku: (wzorce, zatrzymanie, wyłączenie przy starcie, ponowne uruchomienie).
POWODY_OCHRONY: tuple[tuple[tuple[str, ...], str, str, str], ...] = (
    (
        ("ssh.service", "sshd.service", "ssh@*.service"),
        "Zatrzymanie odcięłoby dostęp do serwera (SSH).",
        "Po następnym uruchomieniu serwera nie dałoby się do niego wejść (SSH).",
        "Gdyby po ponownym uruchomieniu SSH nie wystartowało (np. po błędzie w ustawieniach), dostęp do serwera zostałby odcięty.",
    ),
    (
        ("docker.service", "containerd.service"),
        "Zatrzymanie wyłączyłoby wszystkie kontenery na serwerze.",
        "Po następnym uruchomieniu serwera żaden kontener by nie wstał.",
        "Ponowne uruchomienie przerwałoby wszystkie kontenery na serwerze.",
    ),
    (
        ("danaco-srodowiska.service",),
        "Zatrzymanie wyłączyłoby maszyny wirtualne i przerwało ich sesje.",
        "Po następnym uruchomieniu serwera maszyny wirtualne by nie wstały.",
        "Ponowne uruchomienie przerwałoby maszyny wirtualne i ich sesje.",
    ),
    (
        ("user@*.service", "user-runtime-dir@*.service"),
        "Zatrzymanie zamknęłoby sesję zalogowanego użytkownika.",
        "Ta usługa nie ma ustawienia uruchamiania przy starcie.",
        "Ponowne uruchomienie przerwałoby sesję zalogowanego użytkownika.",
    ),
    (
        ("danaco-caddy.service", "caddy.service"),
        "Zatrzymanie wyłączyłoby wszystkie strony na tym serwerze, także tę stronę.",
        "Po następnym uruchomieniu serwera żadna strona by nie działała, także ta.",
        "",
    ),
    (
        ("danaco-diagnostic.service",),
        "Zatrzymanie wyłączyłoby tę stronę i nie dałoby się jej uruchomić z niej samej.",
        "Po następnym uruchomieniu serwera ta strona by nie wstała.",
        "",
    ),
    (
        ("cron.service", "crond.service"),
        "Zatrzymanie wstrzymałoby wszystkie zadania wykonywane o stałych porach.",
        "Po następnym uruchomieniu serwera zadania wykonywane o stałych porach by nie ruszyły.",
        "",
    ),
    (
        ("unbound.service", "unbound-resolvconf.service"),
        "Zatrzymanie odcięłoby serwer od nazw domen (DNS), więc przestałyby działać połączenia po nazwie.",
        "Po następnym uruchomieniu serwera nie działałyby nazwy domen (DNS).",
        "",
    ),
    (
        ("ufw.service", "danaco-zapora-docker.service"),
        "Zatrzymanie wyłączyłoby zaporę sieciową i otworzyło serwer na ruch z internetu.",
        "Po następnym uruchomieniu serwera zapora sieciowa by nie działała.",
        "",
    ),
    (
        ("fail2ban.service",),
        "Zatrzymanie zdjęłoby blokady adresów, z których ktoś próbuje zgadywać hasła.",
        "Po następnym uruchomieniu serwera blokowanie prób zgadywania haseł by nie działało.",
        "",
    ),
    (
        ("getty@*.service", "serial-getty@*.service"),
        "Zatrzymanie odebrałoby awaryjne logowanie z konsoli serwera, potrzebne, gdy SSH nie działa.",
        "Po następnym uruchomieniu serwera nie dałoby się zalogować z konsoli awaryjnej.",
        "",
    ),
    (
        ("veeamservice.service", "veeammaservice.service"),
        "Zatrzymanie wstrzymałoby kopie zapasowe serwera.",
        "Po następnym uruchomieniu serwera kopie zapasowe by się nie wykonywały.",
        "",
    ),
)
# Wzorce usług bez uruchomienia z powodem blokady uruchomienia, ponownego uruchomienia i włączenia przy starcie.
POWODY_BEZ_URUCHOMIENIA: tuple[tuple[tuple[str, ...], str], ...] = (
    (
        ("debug-shell.service", "breakpoint-pre-*.service"),
        "Ta usługa otwiera na konsoli serwera powłokę administratora bez logowania. Uruchomiona dałaby pełną władzę nad serwerem "
        "każdemu, kto ma dostęp do konsoli, dlatego ze strony nie można jej uruchomić ani włączyć przy starcie.",
    ),
    (
        ("rescue.service", "emergency.service"),
        "To tryb ratunkowy systemu: uruchomiony przerwałby normalną pracę serwera i czekał na logowanie przy konsoli, "
        "dlatego ze strony nie można go uruchomić.",
    ),
    (
        ("systemd-poweroff.service", "systemd-reboot.service", "systemd-halt.service", "systemd-kexec.service", "systemd-soft-reboot.service",
         "systemd-suspend.service", "systemd-suspend-then-hibernate.service", "systemd-hibernate.service", "systemd-hybrid-sleep.service"),
        "Uruchomienie tej usługi wyłączyłoby, uśpiło albo uruchomiło ponownie cały serwer bez sprawdzeń i potwierdzeń. "
        "Ponowne uruchomienie serwera jest osobnym działaniem na stronie serwera.",
    ),
)
POWOD_BEZ_URUCHOMIENIA_DOMYSLNY = (
    "Uruchomienie tej usługi mogłoby zmienić moduł bezpieczeństwa (TPM), przywrócić ustawienia fabryczne albo w inny sposób "
    "zagrozić serwerowi, dlatego ze strony nie można jej uruchomić ani włączyć przy starcie."
)
POWOD_DOMYSLNY = (
    "Zatrzymanie mogłoby odciąć dostęp do serwera albo zepsuć jego działanie.",
    "Po następnym uruchomieniu serwera mogłoby go to odciąć albo zepsuć jego działanie.",
    "Ponowne uruchomienie mogłoby zostawić ją niedziałającą i odciąć dostęp do serwera albo zepsuć jego działanie.",
)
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
    potwierdzenie: dict[str, str] | None = None


def _pasuje(jednostka: str, wzorce: tuple[str, ...]) -> bool:
    return any(fnmatchcase(jednostka, w) for w in wzorce)


def _bez_powtorzen(*listy: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(w for lista in listy for w in lista))


def chronione_pelnie(ustawienia: Ustawienia) -> tuple[str, ...]:
    return _bez_powtorzen(USLUGI_CHRONIONE_DOMYSLNE, ustawienia.uslugi_chronione)


def chronione_przed_zatrzymaniem(ustawienia: Ustawienia) -> tuple[str, ...]:
    return _bez_powtorzen(USLUGI_BEZ_ZATRZYMANIA_DOMYSLNE, ustawienia.uslugi_bez_zatrzymania)


def bez_uruchomienia(ustawienia: Ustawienia, jednostka: str) -> bool:
    return _pasuje(jednostka, _bez_powtorzen(USLUGI_BEZ_URUCHOMIENIA_DOMYSLNE, ustawienia.uslugi_bez_uruchomienia))


def _powod_bez_uruchomienia(jednostka: str) -> str:
    return next((powod for wzorce, powod in POWODY_BEZ_URUCHOMIENIA if _pasuje(jednostka, wzorce)), POWOD_BEZ_URUCHOMIENIA_DOMYSLNY)


def klasa_ochrony(ustawienia: Ustawienia, jednostka: str) -> str | None:
    if _pasuje(jednostka, chronione_pelnie(ustawienia)):
        return KLASA_PELNA
    if _pasuje(jednostka, chronione_przed_zatrzymaniem(ustawienia)):
        return KLASA_BEZ_ZATRZYMANIA
    return None


def jednostka_chroniona(ustawienia: Ustawienia, jednostka: str | None) -> bool:
    """Czy zakończenie procesu tej jednostki ze strony jest zablokowane (obie klasy ochrony)."""
    return jednostka is not None and klasa_ochrony(ustawienia, jednostka) is not None


def _powod_ochrony(jednostka: str, rodzaj: int) -> str:
    for wzorce, *powody in POWODY_OCHRONY:
        if _pasuje(jednostka, wzorce) and powody[rodzaj]:
            return powody[rodzaj]
    return POWOD_DOMYSLNY[rodzaj]


def nazwa_poprawna(jednostka: str) -> bool:
    return jednostki.nazwa_jednostki_poprawna(jednostka, "service")


def szablon_bez_instancji(jednostka: str) -> bool:
    return "@." in jednostka


def ocen_akcje(ustawienia: Ustawienia, w: dict[str, str]) -> tuple[list[str], dict[str, str]]:
    """Działania dostępne dla jednostki o właściwościach `w` oraz powody blokad tych, które mają sens dla jej stanu."""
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
    klasa = klasa_ochrony(ustawienia, jednostka)
    if aktywny in STANY_DZIALAJACE:
        if klasa:
            blokady[ZATRZYMAJ] = _powod_ochrony(jednostka, 0)
        else:
            akcje.append(ZATRZYMAJ)
    elif aktywny in STANY_ZATRZYMANE:
        akcje.append(URUCHOM)
    if klasa == KLASA_PELNA:
        if aktywny in STANY_DZIALAJACE:
            blokady[RESTART] = _powod_ochrony(jednostka, 2)
    elif aktywny in STANY_DZIALAJACE:
        akcje.append(RESTART)
    if plik in ("enabled", "enabled-runtime"):
        if klasa:
            blokady[WYLACZ] = _powod_ochrony(jednostka, 1)
        else:
            akcje.append(WYLACZ)
    elif plik == "disabled":
        akcje.append(WLACZ)
    elif plik:
        blokady[WLACZ] = POWODY_PLIKU_JEDNOSTKI.get(plik, "Uruchamiania tej usługi przy starcie nie da się zmienić z tej strony.")
    if bez_uruchomienia(ustawienia, jednostka):
        for akcja in (URUCHOM, RESTART, WLACZ):
            if akcja in akcje:
                akcje.remove(akcja)
                blokady[akcja] = _powod_bez_uruchomienia(jednostka)
    return akcje, blokady


def restart_dozwolony(ustawienia: Ustawienia, jednostka: str) -> bool:
    # Restart zatrzymanej usługi ją uruchamia, więc usługi bez uruchomienia są wyłączone także tutaj.
    return (
        nazwa_poprawna(jednostka) and not szablon_bez_instancji(jednostka) and klasa_ochrony(ustawienia, jednostka) != KLASA_PELNA
        and not bez_uruchomienia(ustawienia, jednostka)
    )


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
    # Sprawdzenie otwiera plik dziennika z ustawień; jako root mogłoby przy rotacji zostawić go właścicielowi, którego Caddy nie zapisze.
    uzytkownik = w.get("User", "")
    przebranie = ["setpriv", "--reuid", uzytkownik, "--regid", uzytkownik, "--init-groups"] if uzytkownik and uzytkownik != "root" else []
    # Caddy wypisuje przyczynę błędu na stderr, a wykonawca poleceń zwraca tylko stdout.
    kod, tekst = k.uruchom(["sh", "-c", 'exec "$@" 2>&1', "sh", *przebranie, argv[0], "validate", "--config", argv[indeks + 1]], 30.0)
    return {"poprawne": kod == 0, "plik_ustawien": argv[indeks + 1], "blad": None if kod == 0 else caddy_walidacja.opis_bledu(tekst, argv[indeks + 1])}


def sprawdz_konfiguracje_caddy(
    k: Kontekst, w: dict[str, str], skutek: str = "po ponownym uruchomieniu usługa by nie wstała i strony przestałyby działać", *, wymagane: bool = False,
) -> None:
    """Przed ponownym uruchomieniem Caddy sprawdza jego plik ustawień: z błędem usługa by nie wstała, a strony zniknęłyby.

    Gdy program nie jest rozpoznany jako Caddy albo nie ma w poleceniu pliku ustawień, sprawdzenie jest pominięte; przy `wymagane`
    pominięcie jest odmową, bo operacja bez sprawdzenia mogłaby zepsuć działającą bramę."""
    wynik = walidacja_caddy(k, w)
    if wynik is None:
        if wymagane:
            raise BladAkcji("cel-niedozwolony", "Nie udało się rozpoznać programu Caddy i jego pliku ustawień w jednostce usługi, więc nie da się ich sprawdzić. Operacja została wstrzymana.")
        return
    if not wynik["poprawne"]:
        raise BladAkcji("cel-niedozwolony", f"Ustawienia Caddy zawierają błąd, więc {skutek}. {wynik['blad']['komunikat']}")


# --- sprawdzenie, czy akcja ma sens ----------------------------------------------------------


def sprawdz_dozwolone(ustawienia: Ustawienia, akcja: str, w: dict[str, str]) -> None:
    jednostka = w.get("Id", "")
    if szablon_bez_instancji(jednostka):
        raise BladAkcji("cel-niedozwolony", POWOD_SZABLONU)
    if w.get("LoadState") == "masked" or w.get("UnitFileState", "").startswith("masked"):
        raise BladAkcji("cel-niedozwolony", POWOD_ZAMASKOWANEJ)
    if w.get("LoadState") != "loaded":
        raise BladAkcji("cel-niedozwolony", f"Usługa {jednostka} nie istnieje na tym serwerze.")
    akcje, blokady = ocen_akcje(ustawienia, w)
    if akcja == RESTART:
        if not restart_dozwolony(ustawienia, jednostka):
            powod = _powod_bez_uruchomienia(jednostka) if bez_uruchomienia(ustawienia, jednostka) else _powod_ochrony(jednostka, 2)
            raise BladAkcji("cel-niedozwolony", blokady.get(RESTART) or powod)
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
    ostrzezenia = [
        "Usługa zostanie zatrzymana. Do czasu ręcznego uruchomienia nie będzie działać, a trwające połączenia z nią zostaną przerwane.",
        *ostrzezenia, *_ostrzezenia_wyzwalaczy(w),
    ]
    if w.get("UnitFileState") in ("enabled", "enabled-runtime"):
        ostrzezenia.append("Po następnym uruchomieniu serwera usługa wystartuje sama, bo jest włączona przy starcie.")
    ryzyko, powod = _ryzyko_zatrzymania(z)
    return Przygotowanie(
        f"Zatrzymać usługę {jednostka} na serwerze {serwer}?", ostrzezenia, ryzyko, powod, "czesciowo",
        "Usługę można uruchomić z powrotem tym samym przyciskiem. Dane zapisane na dysku zostają, przepada tylko to, co usługa trzymała w pamięci.",
        _fakty(w) + szczegoly,
    )


def _przygotuj_uruchomienie(k: Kontekst, serwer: str, jednostka: str, w: dict[str, str]) -> Przygotowanie:
    ostrzezenia = ["Usługa zostanie uruchomiona i zacznie działać od razu."]
    if w.get("Type") == "oneshot":
        ostrzezenia.append("To usługa jednorazowa: wykona swoje zadanie i może od razu się zakończyć.")
    if _stan_po_polsku(w) == "awaria":
        ostrzezenia.append("Poprzednio zakończyła się błędem. Jeśli przyczyna nie zniknęła, uruchomienie znów się nie uda.")
    return Przygotowanie(
        f"Uruchomić usługę {jednostka} na serwerze {serwer}?", ostrzezenia, "niskie",
        "uruchomienie usługi, która teraz nie działa, nie przerywa niczego innego.", "tak",
        "Usługę można zatrzymać z powrotem tym samym przyciskiem.", _fakty(w),
    )


def _przygotuj_wlaczenie(k: Kontekst, serwer: str, jednostka: str, w: dict[str, str]) -> Przygotowanie:
    ostrzezenia = ["Usługa będzie uruchamiać się sama po każdym uruchomieniu serwera."]
    if _stan_po_polsku(w) != "dziala":
        ostrzezenia.append("Teraz usługa nadal pozostanie zatrzymana — uruchom ją osobno, jeśli ma działać od razu.")
    return Przygotowanie(
        f"Włączyć uruchamianie usługi {jednostka} przy starcie serwera {serwer}?", ostrzezenia, "niskie",
        "zmiana dotyczy tylko następnego uruchomienia serwera i nie zmienia tego, co działa teraz.", "tak",
        "Uruchamianie przy starcie można wyłączyć z powrotem tym samym przyciskiem.", _fakty(w),
    )


def _przygotuj_wylaczenie(k: Kontekst, serwer: str, jednostka: str, w: dict[str, str]) -> Przygotowanie:
    z = zaleznosci(k, jednostka, w)
    ostrzezenia, szczegoly = _opis_zaleznosci(z, True)
    dziala = _stan_po_polsku(w) == "dziala"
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
    return Przygotowanie(
        f"Wyłączyć uruchamianie usługi {jednostka} przy starcie serwera {serwer}?", ostrzezenia, ryzyko, powod, "tak",
        "Uruchamianie przy starcie można włączyć z powrotem tym samym przyciskiem.", _fakty(w) + szczegoly,
    )


def _przygotuj_restart(k: Kontekst, serwer: str, jednostka: str, w: dict[str, str]) -> Przygotowanie:
    stan = _stan_po_polsku(w)
    klasa = klasa_ochrony(k.ustawienia, jednostka)
    z = zaleznosci(k, jednostka, w) if stan == "dziala" else Zaleznosci()
    zal_ostrzezenia, szczegoly = _opis_zaleznosci(z, False)
    ostrzezenia = [
        "Usługa zostanie zatrzymana i uruchomiona od nowa. W tym czasie (zwykle kilka sekund) nie będzie odpowiadać, "
        "a trwające połączenia z nią zostaną przerwane.",
    ]
    if klasa == KLASA_BEZ_ZATRZYMANIA:
        ostrzezenia.append(_powod_ochrony(jednostka, 0).replace("Zatrzymanie", "Gdyby usługa nie wstała po ponownym uruchomieniu, jej zatrzymanie", 1).rstrip(".") + ".")
    if jednostka == JEDNOSTKA_DIAGNOSTYKI:
        ostrzezenia.append("To usługa diagnostyki: ta strona na kilka sekund przestanie odpowiadać i odświeży się sama.")
    elif _pasuje(jednostka, USLUGI_RESTARTOWANE_Z_OPOZNIENIEM):
        ostrzezenia.append("Ta strona działa przez tę usługę, więc na kilka sekund przestanie odpowiadać. Odśwież ją po chwili.")
    if stan != "dziala":
        ostrzezenia.append(f"Usługa nie działa teraz poprawnie (stan: {ETYKIETY_STANU.get(stan, stan)}) — ponowne uruchomienie może przywrócić jej działanie.")
    ostrzezenia += zal_ostrzezenia
    potwierdzenie = None
    if klasa == KLASA_BEZ_ZATRZYMANIA and jednostka != JEDNOSTKA_DIAGNOSTYKI:
        sprawdz_konfiguracje_caddy(k, w)
        ryzyko, powod = "wysokie", "to usługa, od której zależy działanie wielu stron albo całego serwera, a błąd przy starcie byłby od razu widoczny."
        potwierdzenie = {"wpisz": jednostka, "tekst": f"Aby potwierdzić ponowne uruchomienie, wpisz nazwę usługi: {jednostka}"}
    elif stan != "dziala" or jednostka == JEDNOSTKA_DIAGNOSTYKI:
        ryzyko, powod = "niskie", "ponowne uruchomienie usługi, która i tak nie działa poprawnie, albo usługi tej strony."
    elif z.zatrzymaja_sie or z.witryny:
        ryzyko, powod = "wysokie", "razem z usługą zostaną uruchomione ponownie inne usługi albo witryny, które na niej polegają."
    else:
        ryzyko, powod = "srednie", "usługa na chwilę przestanie odpowiadać, a jej użytkownicy zobaczą krótką przerwę."
    return Przygotowanie(
        f"Uruchomić ponownie usługę {jednostka} na serwerze {serwer}?", ostrzezenia, ryzyko, powod, "czesciowo",
        "Ponowne uruchomienie nie usuwa danych zapisanych na dysku. Przepadnie tylko to, co usługa trzymała wyłącznie w pamięci.",
        _fakty(w) + szczegoly, potwierdzenie,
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
    sprawdz_dozwolone(k.ustawienia, akcja, w)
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
    sprawdz_dozwolone(k.ustawienia, akcja, w)
    # Ochrona, potwierdzenie i opóźniony restart patrzą na nazwę główną: inna nazwa (alias) nie może ich ominąć.
    jednostka = w.get("Id") or jednostka
    if akcja == ZATRZYMAJ:
        return _zatrzymaj(k, jednostka, spij)
    if akcja == URUCHOM:
        return _uruchom(k, jednostka, spij)
    if akcja == RESTART:
        return _restartuj(k, jednostka, w, spij)
    return _ustaw_start(k, jednostka, w, akcja == WLACZ)


def _zatrzymaj(k: Kontekst, jednostka: str, spij: Any) -> dict[str, Any]:
    kod, _ = k.uruchom(["systemctl", "stop", jednostka], LIMIT_ZATRZYMANIA_S)
    if kod != 0:
        raise blad_z_dziennikiem(k, jednostka, f"Nie udało się zatrzymać usługi {jednostka}.")
    w = _poczekaj_na_stan(k, jednostka, spij, lambda x: x.get("ActiveState") in STANY_ZATRZYMANE, 5)
    if w.get("ActiveState") not in STANY_ZATRZYMANE:
        raise blad_z_dziennikiem(k, jednostka, f"Usługa {jednostka} nie zatrzymała się (stan: {_etykieta(w)}).")
    return {"komunikat": f"Usługa {jednostka} została zatrzymana.", "szczegoly": {"jednostka": jednostka, "stan": w.get("ActiveState"), "pod_stan": w.get("SubState")}}


def _uruchom(k: Kontekst, jednostka: str, spij: Any) -> dict[str, Any]:
    kod, _ = k.uruchom(["systemctl", "start", "--no-block", jednostka], LIMIT_POLECENIA_S)
    if kod != 0:
        raise blad_z_dziennikiem(k, jednostka, f"Nie udało się zlecić uruchomienia usługi {jednostka}.")
    w = _poczekaj_na_stan(
        k, jednostka, spij,
        lambda x: x.get("ActiveState") in ("active", "failed") or (x.get("ActiveState") == "inactive" and x.get("Result") == "success"),
    )
    stan = w.get("ActiveState")
    if stan == "active":
        return {"komunikat": f"Usługa {jednostka} została uruchomiona i działa.", "szczegoly": {"jednostka": jednostka, "stan": stan, "pod_stan": w.get("SubState")}}
    if stan == "inactive":
        return {
            "komunikat": f"Usługa {jednostka} wykonała swoje zadanie i zakończyła pracę bez błędu.",
            "szczegoly": {"jednostka": jednostka, "stan": stan, "pod_stan": w.get("SubState")},
        }
    if stan == "failed":
        raise blad_z_dziennikiem(k, jednostka, f"Usługa {jednostka} nie uruchomiła się — start zakończył się błędem. Poniżej ostatnie wpisy jej dziennika.")
    raise blad_z_dziennikiem(k, jednostka, f"Usługa {jednostka} nie wystartowała w ciągu {LIMIT_ZMIANY_STANU_S} sekund (stan: {_etykieta(w)}).")


def _restartuj(k: Kontekst, jednostka: str, w: dict[str, str], spij: Any) -> dict[str, Any]:
    przed = w.get("InvocationID", "")
    if klasa_ochrony(k.ustawienia, jednostka) == KLASA_BEZ_ZATRZYMANIA and jednostka != JEDNOSTKA_DIAGNOSTYKI:
        sprawdz_konfiguracje_caddy(k, w)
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
    kod, _ = k.uruchom(["systemctl", "restart", "--no-block", jednostka], LIMIT_POLECENIA_S)
    if kod != 0:
        raise blad_z_dziennikiem(k, jednostka, f"Nie udało się zlecić ponownego uruchomienia usługi {jednostka}.")
    biezace = _poczekaj_na_stan(
        k, jednostka, spij,
        lambda x: not (x.get("InvocationID", "") == przed and przed) and x.get("ActiveState") in ("active", "failed"),
    )
    stan = biezace.get("ActiveState")
    if stan == "active" and not (biezace.get("InvocationID", "") == przed and przed):
        return {
            "komunikat": f"Usługa {jednostka} została uruchomiona ponownie i działa.",
            "szczegoly": {"jednostka": jednostka, "stan": stan, "pod_stan": biezace.get("SubState")},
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
