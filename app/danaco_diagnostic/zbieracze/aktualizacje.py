"""Zbieracz aktualizacji systemu (apt): poprawki czekające na instalację, powód restartu, blokada apt, ostatni przebieg automatycznych
aktualizacji, stan zadania instalacji i historia instalacji (`odczytaj_historie`).

Lista poprawek pochodzi z symulacji `apt-get -s upgrade` (wiersze `Inst` są opisane w apt-get(8)), a nie z `apt list`,
którego wyjście według samego apt nie ma stabilnego formatu. Symulacja nie zakłada blokad, więc nie przeszkadza
instalacji ani automatycznym aktualizacjom. Symulacja idzie przez `systemd-run`, poza piaskownicą usługi: pod
`ProtectSystem` i `PrivateTmp` apt nie stosuje etapowego wydawania, więc lista pokazywałaby jako gotowe pakiety, których
`apt-get upgrade` na serwerze nie zainstaluje. Poprawka jest „bezpieczeństwa”, gdy jej wersja jest w archiwum `*-security` (także ESM).
Pakiety wstrzymane przez stopniowe wydawanie Ubuntu (phased updates) apt pomija; ich wersje wynikają z drugiej symulacji
z `APT::Get::Always-Include-Phased-Updates`. Symulacja liczy się raz na `CO_ILE_S` albo od razu, gdy zmieni się baza dpkg lub listy pakietów.
Pakiety wstrzymane ręcznie (`apt-mark hold`) są odczytywane razem z listą poprawek, a historia instalacji pochodzi z dzienników apt
(`var/log/apt/history.log` i jego obrotów) i jest pobierana na żądanie.

Samą instalację (zadanie systemd poza usługą, podpolecenie `aktualizuj`) wykonuje domena `domeny.aktualizacje.zadanie`; ten moduł tylko
czyta jej plik stanu (`PLIK_ZADANIA`) i dziennik (`PLIK_DZIENNIKA_ZADANIA`) w katalogu stanu usługi.
"""

import gzip
import json
import os
import re
import threading
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from ..dziennik import dziennik
from ..kontekst import BladZrodla, Kontekst, iso
from ..oczyszczanie import oczysc_tekst
from ..pliki import zapisz_atomowo
from ..poza_sandbox import POLECENIE_ODCZYTU_POZA_SANDBOXEM as POZA_SANDBOX
from ..uwierzytelnianie import BladAkcji
from .kopie import liczba_z_parametru

CO_ILE_S = 1800
LIMIT_SYMULACJI_S = 120.0
LIMIT_POLECENIA_S = 15.0
MAKS_PAKIETOW = 500
LICZBA_WIERSZY_ZADANIA = 12
MAKS_DLUGOSC_WIERSZA = 300
BAJTOW_DZIENNIKA_ZADANIA = 16384
BAJTOW_DZIENNIKA_AUTOMATYCZNYCH = 262144
JEDNOSTKA_ZADANIA = "danaco-diagnostic-aktualizacja"
PLIK_ZADANIA = "aktualizacja.json"
PLIK_DZIENNIKA_ZADANIA = "aktualizacja.log"
PLIK_WIDZIANYCH = "aktualizacje-widziane.json"
STANY_AKTYWNE_JEDNOSTKI = ("active", "activating", "deactivating", "reloading")

SCIEZKA_RESTARTU = "var/run/reboot-required"
SCIEZKA_PAKIETOW_RESTARTU = "var/run/reboot-required.pkgs"
SCIEZKA_BAZY_DPKG = "var/lib/dpkg/status"
SCIEZKA_ZNACZNIKA_LIST = "var/lib/apt/periodic/update-success-stamp"
SCIEZKI_BLOKAD_APT = ("var/lib/dpkg/lock-frontend", "var/lib/dpkg/lock", "var/lib/apt/lists/lock", "var/cache/apt/archives/lock")
SCIEZKA_DZIENNIKA_AUTOMATYCZNYCH = "var/log/unattended-upgrades/unattended-upgrades.log"
KATALOG_HISTORII_APT = "var/log/apt"
PLIK_HISTORII_APT = "history.log"
MAKS_OBROTOW_HISTORII = 12
MAKS_BAJTOW_PLIKU_HISTORII = 16 * 1024 * 1024
DOMYSLNA_LICZBA_WPISOW_HISTORII = 25
MAKS_LICZBA_WPISOW_HISTORII = 100
MAKS_PRZESUNIECIE_HISTORII = 100000
MAKS_PAKIETOW_W_DZIALANIU = 40
MAKS_DLUGOSC_POLECENIA_HISTORII = 300
MAKS_DLUGOSC_FILTRA_PAKIETU = 100

WZOR_INST = re.compile(r"^Inst (?P<nazwa>\S+)(?: \[(?P<obecna>[^\]]+)\])? \((?P<nowa>\S+) (?P<zrodla>.*?)(?: \[[^\]]+\])?\)")
WZOR_BLOKADY = re.compile(r"^[0-9a-f]+:[0-9a-f]+:\d+$")
WZOR_PAKIETU_HISTORII = re.compile(r"(?P<nazwa>[^\s,()]+) \((?P<wersje>[^)]*)\)")
WZOR_OBROTU_HISTORII = re.compile(r"^history\.log\.(\d+)(?:\.gz)?$")
DZIALANIA_HISTORII = {
    "Install": "instalacja", "Upgrade": "aktualizacja", "Reinstall": "ponowna-instalacja", "Downgrade": "obnizenie-wersji",
    "Remove": "usuniecie", "Purge": "usuniecie-z-ustawieniami",
}
POLECENIA_AUTOMATYCZNE_HISTORII = ("unattended-upgrade", "apt.systemd.daily")
WZOR_WIERSZA_DZIENNIKA = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}),\d+ (\w+) (.*)$")
ZNAKI_STERUJACE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|[\x00-\x08\x0b-\x1f\x7f]")
POCZATEK_PRZEBIEGU = "Initial blacklist"
NAGLOWEK_PAKIETOW_DO_AKTUALIZACJI = "Packages that will be upgraded:"
NIC_DO_AKTUALIZACJI = "No packages found that can be upgraded unattended"
NAGLOWEK_WSTRZYMANYCH_Z_ZALEZNOSCI = "The following packages have been kept back"

# Nazwy akcji strony dla rodzajów zadania instalacji (`domeny.aktualizacje.zadanie.RODZAJE_ZADAN`); zbieracz zna je, bo stan i dziennik akcji
# posługują się nazwą akcji.
AKCJE_ZADAN = {"sprawdz": "sprawdz-aktualizacje", "bezpieczenstwa": "aktualizuj-bezpieczenstwa", "wszystkie": "aktualizuj-wszystkie"}
# Nazwy, które do fali 2 są dostępne także z tego modułu (alias `danaco_diagnostic.aktualizacje` wskazuje zbieracz): `__main__`, `akcje`
# i `wstrzymanie_pakietow` czytają je stąd, W13 przepina ich importy na `domeny.aktualizacje.zadanie`.
NAZWY_Z_DOMENY = (
    "PROGRAM", "RODZAJE_ZADAN", "KOMUNIKAT_ZAJETEGO_APT", "SRODOWISKO_ZADANIA", "POLECENIA_ZADAN", "OPISY_ZADAN",
    "sprawdz_czy_mozna_zaczac", "uruchom_zadanie", "wykonaj_zadanie",
)

Wykonawca = Callable[[list[str], float], tuple[int, str]]


class StanAktualizacji:
    def __init__(self) -> None:
        self.blokada = threading.Lock()
        self.wynik: dict[str, Any] | None = None
        self.klucz_zmian: tuple[float | None, float | None] | None = None
        self.zmierzono = 0.0
        self.watek: threading.Thread | None = None
        self.klucz_automatycznych: tuple[int, int] | None = None
        self.automatyczne: dict[str, Any] | None = None


# --- lista poprawek -------------------------------------------------------------------------------------------

def _wiersze_inst(tekst: str) -> list[dict[str, Any]]:
    pakiety = []
    for wiersz in tekst.splitlines():
        dopasowanie = WZOR_INST.match(wiersz)
        if dopasowanie is None:
            continue
        archiwa = [z.strip().rsplit("/", 1)[-1] for z in dopasowanie["zrodla"].split(",") if z.strip()]
        zabezpieczone = [a for a in archiwa if a.endswith("-security")]
        pakiety.append({
            "nazwa": dopasowanie["nazwa"], "obecna": dopasowanie["obecna"], "nowa": dopasowanie["nowa"],
            "archiwum": (zabezpieczone or archiwa or [None])[0], "bezpieczenstwa": bool(zabezpieczone),
            "nowy": dopasowanie["obecna"] is None, "wstrzymany": False, "powod_wstrzymania": None,
        })
    return pakiety


def _wstrzymane_z_zaleznosci(tekst: str) -> list[str]:
    nazwy: list[str] = []
    w_sekcji = False
    for wiersz in tekst.splitlines():
        if wiersz.startswith(NAGLOWEK_WSTRZYMANYCH_Z_ZALEZNOSCI):
            w_sekcji = True
        elif w_sekcji and wiersz.startswith("  "):
            nazwy.extend(wiersz.split())
        else:
            w_sekcji = False
    return nazwy


def pakiety_z_symulacji(domyslna: str, ze_wstrzymanymi: str) -> list[dict[str, Any]]:
    """Pakiety do zainstalowania (z domyślnej symulacji) i wstrzymane (tylko w symulacji ze wstrzymanymi), bezpieczeństwa pierwsze."""
    do_instalacji = {p["nazwa"] for p in _wiersze_inst(domyslna)}
    pakiety = _wiersze_inst(ze_wstrzymanymi)
    for pakiet in pakiety:
        if pakiet["nazwa"] not in do_instalacji:
            pakiet["wstrzymany"], pakiet["powod_wstrzymania"] = True, "etapowe"
    znane = {p["nazwa"] for p in pakiety}
    for nazwa in _wstrzymane_z_zaleznosci(ze_wstrzymanymi):
        if nazwa not in znane:
            pakiety.append({
                "nazwa": nazwa, "obecna": None, "nowa": None, "archiwum": None, "bezpieczenstwa": False, "nowy": False,
                "wstrzymany": True, "powod_wstrzymania": "zaleznosci",
            })
    return sorted(pakiety, key=lambda p: (p["wstrzymany"], not p["bezpieczenstwa"], p["nazwa"]))


def _powod_bledu_apt(tekst: str) -> str:
    bledy = [w[3:].strip() for w in tekst.splitlines() if w.startswith("E: ")]
    return "apt-get nie potrafi policzyć zmian" + (f": {bledy[0]}" if bledy else ".")


def _symulacja(wykonawca: Wykonawca, ze_wstrzymanymi: bool) -> str:
    opcje = ["-o", "APT::Get::Always-Include-Phased-Updates=true"] if ze_wstrzymanymi else []
    kod, tekst = wykonawca([*POZA_SANDBOX, "apt-get", "-s", "-q", "--with-new-pkgs", *opcje, "upgrade"], LIMIT_SYMULACJI_S)
    if kod != 0:
        raise BladZrodla(_powod_bledu_apt(tekst))
    return tekst


def _bez_architektury(nazwa: str) -> str:
    return nazwa.partition(":")[0]


def wstrzymane_recznie(wykonawca: Wykonawca) -> list[str] | None:
    """Pakiety wstrzymane przez `apt-mark hold` (posortowane); `None`, gdy apt nie podał listy."""
    kod, tekst = wykonawca([*POZA_SANDBOX, "apt-mark", "showhold"], LIMIT_POLECENIA_S)
    if kod != 0:
        return None
    return sorted({_bez_architektury(w.strip()) for w in tekst.splitlines() if w.strip()})


def zmierz_pakiety(wykonawca: Wykonawca) -> dict[str, Any]:
    pakiety = pakiety_z_symulacji(_symulacja(wykonawca, False), _symulacja(wykonawca, True))
    reczne = wstrzymane_recznie(wykonawca)
    for pakiet in pakiety:
        pakiet["reczne"] = reczne is not None and pakiet["nazwa"] in reczne
        if pakiet["reczne"] and pakiet["wstrzymany"]:
            pakiet["powod_wstrzymania"] = "reczne"
    do_instalacji = [p for p in pakiety if not p["wstrzymany"]]
    return {
        "dostepne": True, "pakiety": pakiety[:MAKS_PAKIETOW], "obcieto": len(pakiety) > MAKS_PAKIETOW,
        "wstrzymane_recznie": reczne or [], "wstrzymane_odczytane": reczne is not None,
        "liczby": {
            "wszystkie": len(do_instalacji), "bezpieczenstwa": sum(1 for p in do_instalacji if p["bezpieczenstwa"]),
            "wstrzymane": len(pakiety) - len(do_instalacji),
        },
    }


def _klucz_widzianego(pakiet: dict[str, Any]) -> str:
    return f"{pakiet['nazwa']}={pakiet['nowa']}"


def zapamietaj_widziane(plik: Path, pakiety: list[dict[str, Any]], teraz: float) -> dict[str, str]:
    """Kiedy po raz pierwszy zobaczono każdą czekającą poprawkę bezpieczeństwa (apt nie zna daty jej publikacji).

    Plik leży obok profilu właściciela (`ustawienia.profil.parent`, katalog sekretów usługi — patrz `zbierz`), więc przechodzi przez
    restart serwera i wydanie programu; wpisy poprawek już zainstalowanych znikają.
    """
    try:
        zapisane = json.loads(plik.read_text(encoding="utf-8"))
        if not isinstance(zapisane, dict):
            raise ValueError("plik nie zawiera obiektu")
    except FileNotFoundError:
        zapisane = {}
    except (OSError, ValueError) as blad:
        dziennik.blad_zrodla("aktualizacje.widziane", blad)
        zapisane = {}
    biezace = {
        klucz: zapisane[klucz] if isinstance(zapisane.get(klucz), str) else iso(teraz)
        for klucz in (_klucz_widzianego(p) for p in pakiety if p["bezpieczenstwa"] and not p["wstrzymany"])
    }
    if biezace != zapisane:
        zapisz_atomowo(plik, json.dumps(biezace, ensure_ascii=False, indent=0, sort_keys=True) + "\n", 0o600)
    return biezace


def _odswiez_pakiety(stan: StanAktualizacji, wykonawca: Wykonawca, plik_widzianych: Path, klucz_zmian: tuple[float | None, float | None]) -> None:
    try:
        wynik = zmierz_pakiety(wykonawca)
        try:
            widziane = zapamietaj_widziane(plik_widzianych, wynik["pakiety"], time.time())
        except OSError as blad:
            dziennik.blad_zrodla("aktualizacje.widziane", blad)
            widziane = {}
        wynik["pierwsza_poprawka_od"] = min(widziane.values()) if widziane else None
    except BladZrodla as blad:
        dziennik.blad_zrodla("aktualizacje", blad)
        wynik = {"dostepne": False, "powod": str(blad)}
    with stan.blokada:
        stan.wynik = {**wynik, "zmierzono": iso(time.time())}
        stan.klucz_zmian = klucz_zmian
        stan.zmierzono = time.monotonic()


def _czas_pliku(sciezka: Path) -> float | None:
    try:
        return sciezka.stat().st_mtime
    except FileNotFoundError:
        return None


# --- restart, blokada apt, automatyczne aktualizacje ----------------------------------------------------------

def restart(k: Kontekst) -> dict[str, Any]:
    od = _czas_pliku(k.korzen / SCIEZKA_RESTARTU)
    if od is None:
        return {"potrzebny": False, "od": None, "pakiety": []}
    try:
        pakiety = sorted({w.strip() for w in (k.korzen / SCIEZKA_PAKIETOW_RESTARTU).read_text(encoding="utf-8").splitlines() if w.strip()})
    except FileNotFoundError:
        pakiety = []
    return {"potrzebny": True, "od": iso(od), "pakiety": pakiety}


def apt_zajety(k: Kontekst) -> dict[str, Any]:
    """Czy proces trzyma blokadę dpkg albo apt: odczyt z /proc/locks, bez zakładania własnej blokady, która mogłaby
    przeszkodzić instalacji."""
    szukane = set()
    for wzgledna in SCIEZKI_BLOKAD_APT:
        try:
            wlasciwosci = os.stat(k.korzen / wzgledna)
        except FileNotFoundError:
            continue
        szukane.add(f"{os.major(wlasciwosci.st_dev):02x}:{os.minor(wlasciwosci.st_dev):02x}:{wlasciwosci.st_ino}")
    try:
        blokady = (k.proc / "locks").read_text(encoding="utf-8")
    except OSError as blad:
        raise BladZrodla("Nie udało się odczytać listy blokad systemu (/proc/locks).") from blad
    for wiersz in blokady.splitlines():
        czesci = [c for c in wiersz.split() if c != "->"]
        plik = next((c for c in czesci if WZOR_BLOKADY.match(c)), None)
        if plik is None or plik not in szukane:
            continue
        indeks = czesci.index(plik)
        pid = czesci[indeks - 1] if indeks > 0 and czesci[indeks - 1].isdigit() else None
        try:
            proces = (k.proc / pid / "comm").read_text(encoding="utf-8").strip() if pid else None
        except OSError:
            proces = None
        return {"zajety": True, "proces": proces}
    return {"zajety": False, "proces": None}


def _czas_dziennika(tekst: str) -> str | None:
    return iso(datetime.strptime(tekst, "%Y-%m-%d %H:%M:%S").timestamp())


def przebiegi_automatycznych(tekst: str) -> dict[str, Any]:
    """Ostatni przebieg unattended-upgrades i ostatni, który coś instalował.

    Znaczniki przebiegu to poziomy wpisów (INFO, ERROR) i angielskie wiersze „Initial blacklist”, „Packages that will be
    upgraded” oraz „No packages found that can be upgraded unattended”, które program zapisuje po angielsku także przy polskich
    ustawieniach języka; treść komunikatów końcowych jest tłumaczona, więc na niej wynik nie polega. Przebieg bez żadnego z tych
    wyników to pobieranie paczek na zapas (`apt-daily`, `--download-only`) albo przebieg w toku i nie jest liczony.
    """
    przebiegi: list[dict[str, Any]] = []
    for wiersz in tekst.splitlines():
        dopasowanie = WZOR_WIERSZA_DZIENNIKA.match(wiersz)
        if dopasowanie is None:
            continue
        czas, poziom, tresc = dopasowanie.groups()
        if tresc.startswith(POCZATEK_PRZEBIEGU):
            przebiegi.append({"czas": czas, "pakietow": 0, "blad": None, "zakonczony": False})
        if not przebiegi:
            continue
        if poziom == "ERROR":
            przebiegi[-1]["blad"] = tresc
            przebiegi[-1]["zakonczony"] = True
        elif tresc.startswith(NAGLOWEK_PAKIETOW_DO_AKTUALIZACJI):
            przebiegi[-1]["pakietow"] = len(tresc[len(NAGLOWEK_PAKIETOW_DO_AKTUALIZACJI):].split())
            przebiegi[-1]["zakonczony"] = True
        elif tresc.startswith(NIC_DO_AKTUALIZACJI):
            przebiegi[-1]["zakonczony"] = True
    przebiegi = [p for p in przebiegi if p["zakonczony"]]
    if not przebiegi:
        return {"ostatni_przebieg": None, "wynik": None, "pakietow": None, "blad": None, "ostatnia_instalacja": None, "ostatnia_instalacja_pakietow": None}
    ostatni = przebiegi[-1]
    instalujacy = next((p for p in reversed(przebiegi) if p["pakietow"] and not p["blad"]), None)
    return {
        "ostatni_przebieg": _czas_dziennika(ostatni["czas"]),
        "wynik": "blad" if ostatni["blad"] else ("zainstalowano" if ostatni["pakietow"] else "nic-do-zrobienia"),
        "pakietow": ostatni["pakietow"], "blad": ostatni["blad"],
        "ostatnia_instalacja": _czas_dziennika(instalujacy["czas"]) if instalujacy else None,
        "ostatnia_instalacja_pakietow": instalujacy["pakietow"] if instalujacy else None,
    }


def ogon_pliku(plik: Path, bajtow: int) -> str:
    """Ostatnie `bajtow` bajtów pliku (dziennik zadania, dziennik automatycznych aktualizacji); pusty tekst, gdy pliku nie ma."""
    try:
        with plik.open("rb") as otwarty:
            otwarty.seek(0, os.SEEK_END)
            otwarty.seek(max(0, otwarty.tell() - bajtow))
            return otwarty.read().decode("utf-8", errors="replace")
    except FileNotFoundError:
        return ""


def _automatyczne(k: Kontekst, stan: StanAktualizacji) -> dict[str, Any]:
    plik = k.korzen / SCIEZKA_DZIENNIKA_AUTOMATYCZNYCH
    try:
        wlasciwosci = plik.stat()
    except FileNotFoundError:
        return przebiegi_automatycznych("")
    klucz = (wlasciwosci.st_mtime_ns, wlasciwosci.st_size)
    with stan.blokada:
        if stan.klucz_automatycznych == klucz and stan.automatyczne is not None:
            return stan.automatyczne
    wynik = przebiegi_automatycznych(ogon_pliku(plik, BAJTOW_DZIENNIKA_AUTOMATYCZNYCH))
    with stan.blokada:
        stan.klucz_automatycznych, stan.automatyczne = klucz, wynik
    return wynik


# --- historia instalacji ---------------------------------------------------------------------------------------

def _czas_historii(tekst: str | None) -> str | None:
    """„2026-10-01  06:50:09” (czas lokalny serwera, dwie spacje) jako czas ISO UTC."""
    try:
        return _czas_dziennika(" ".join((tekst or "").split()))
    except ValueError:
        return None


def _dzialania_historii(pola: dict[str, str]) -> list[dict[str, Any]]:
    dzialania = []
    for rodzaj, nazwa in DZIALANIA_HISTORII.items():
        if rodzaj not in pola:
            continue
        pakiety = []
        for dopasowanie in WZOR_PAKIETU_HISTORII.finditer(pola[rodzaj]):
            wersje = [w.strip() for w in dopasowanie["wersje"].split(",") if w.strip() and w.strip() != "automatic"]
            pakiety.append({"nazwa": _bez_architektury(dopasowanie["nazwa"]), "wersja": " → ".join(wersje[:2]) if wersje else None})
        dzialania.append({"rodzaj": nazwa, "liczba": len(pakiety), "pakiety": pakiety})
    return dzialania


def wpisy_historii(tekst: str) -> list[dict[str, Any]]:
    """Wpisy jednego pliku `history.log` w kolejności pliku. Blok bez daty rozpoczęcia jest pomijany."""
    wpisy = []
    for blok in re.split(r"\n\s*\n", tekst):
        pola: dict[str, str] = {}
        for wiersz in blok.splitlines():
            klucz, rozdzielacz, wartosc = wiersz.partition(": ")
            if rozdzielacz and klucz not in pola:
                pola[klucz] = wartosc.strip()
        start = _czas_historii(pola.get("Start-Date"))
        if start is None:
            continue
        polecenie = pola.get("Commandline")
        wpisy.append({
            "start": start, "koniec": _czas_historii(pola.get("End-Date")),
            "polecenie": oczysc_tekst(polecenie, MAKS_DLUGOSC_POLECENIA_HISTORII) if polecenie else None,
            "konto": oczysc_tekst(pola["Requested-By"], 80) if pola.get("Requested-By") else None,
            "automatyczne": bool(polecenie) and any(p in polecenie for p in POLECENIA_AUTOMATYCZNE_HISTORII),
            "dzialania": _dzialania_historii(pola), "blad": oczysc_tekst(pola["Error"], MAKS_DLUGOSC_POLECENIA_HISTORII) if pola.get("Error") else None,
        })
    return wpisy


def _tekst_pliku_historii(sciezka: Path) -> str:
    otworz = gzip.open if sciezka.suffix == ".gz" else open
    try:
        with otworz(sciezka, "rb") as plik:
            return plik.read(MAKS_BAJTOW_PLIKU_HISTORII).decode("utf-8", errors="replace")
    except (OSError, EOFError) as blad:
        dziennik.blad_zrodla("aktualizacje.historia", blad)
        return ""


def _pliki_historii(katalog: Path) -> list[Path]:
    """Bieżący plik historii i jego obroty od najnowszego."""
    obroty = []
    try:
        elementy = list(katalog.iterdir())
    except FileNotFoundError:
        return []
    for sciezka in elementy:
        dopasowanie = WZOR_OBROTU_HISTORII.match(sciezka.name)
        if dopasowanie and int(dopasowanie[1]) <= MAKS_OBROTOW_HISTORII:
            obroty.append((int(dopasowanie[1]), sciezka))
    biezacy = [katalog / PLIK_HISTORII_APT] if (katalog / PLIK_HISTORII_APT).is_file() else []
    return biezacy + [sciezka for _, sciezka in sorted(obroty)]


def odczytaj_historie(k: Kontekst, parametry: dict[str, Any] | None) -> dict[str, Any]:
    """Historia instalacji apt od najnowszej, jedna strona (`przesuniecie`, `ilosc`), opcjonalnie tylko wpisy z pakietem, którego
    nazwa zawiera `pakiet`. Tylko odczyt dzienników."""
    p = parametry or {}
    przesuniecie = liczba_z_parametru(p, "przesuniecie", 0, 0, MAKS_PRZESUNIECIE_HISTORII)
    ilosc = liczba_z_parametru(p, "ilosc", DOMYSLNA_LICZBA_WPISOW_HISTORII, 1, MAKS_LICZBA_WPISOW_HISTORII)
    filtr = p.get("pakiet", "")
    if not isinstance(filtr, str) or len(filtr) > MAKS_DLUGOSC_FILTRA_PAKIETU:
        raise BladAkcji("zle-zadanie", f"Szukany pakiet musi być tekstem do {MAKS_DLUGOSC_FILTRA_PAKIETU} znaków.")
    filtr = filtr.strip().lower()
    pliki = _pliki_historii(k.korzen / KATALOG_HISTORII_APT)
    if not pliki:
        raise BladZrodla("Na tym serwerze nie ma dziennika instalacji apt.")
    wpisy: list[dict[str, Any]] = []
    for plik in pliki:
        wpisy.extend(wpisy_historii(_tekst_pliku_historii(plik)))
    wpisy.sort(key=lambda w: w["start"], reverse=True)
    if filtr:
        wpisy = [w for w in wpisy if any(filtr in pakiet["nazwa"].lower() for d in w["dzialania"] for pakiet in d["pakiety"])]
    strona = wpisy[przesuniecie:przesuniecie + ilosc]
    for wpis in strona:
        for dzialanie in wpis["dzialania"]:
            dzialanie["pakiety"] = dzialanie["pakiety"][:MAKS_PAKIETOW_W_DZIALANIU]
    return {"wpisy": strona, "razem": len(wpisy), "przesuniecie": przesuniecie, "ilosc": ilosc, "pobrano": iso(k.teraz_unix())}


# --- zadanie instalacji ---------------------------------------------------------------------------------------

def wczytaj_zadanie(plik: Path) -> dict[str, Any] | None:
    """Zapis stanu zadania instalacji (`PLIK_ZADANIA`); None, gdy pliku nie ma albo jest nieczytelny."""
    try:
        dane = json.loads(plik.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as blad:
        dziennik.blad_zrodla("aktualizacje.zadanie", blad)
        return None
    return dane if isinstance(dane, dict) else None


def _ostatnie_wiersze(plik: Path, ile: int) -> list[str]:
    wiersze = [ZNAKI_STERUJACE.sub("", w).rstrip() for w in ogon_pliku(plik, BAJTOW_DZIENNIKA_ZADANIA).splitlines()]
    return [w[:MAKS_DLUGOSC_WIERSZA] for w in wiersze if w.strip()][-ile:]


def _jednostka_aktywna(k: Kontekst) -> bool:
    kod, tekst = k.uruchom(["systemctl", "show", "--property=ActiveState", "--value", f"{JEDNOSTKA_ZADANIA}.service"], 5.0)
    return kod == 0 and tekst.strip() in STANY_AKTYWNE_JEDNOSTKI


def zadanie(k: Kontekst) -> dict[str, Any]:
    """Stan ostatniego zadania: brak, trwa, gotowe albo blad. Zadanie, które zapisało „trwa”, ale nie ma już jednostki
    systemd (przerwane np. restartem serwera), jest błędem."""
    katalog = k.ustawienia.katalog_stanu
    dane = wczytaj_zadanie(katalog / PLIK_ZADANIA)
    if dane is None:
        return {"stan": "brak", "rodzaj": None, "start": None, "koniec": None, "przyczyna": None, "wiersze": []}
    stan, przyczyna = dane.get("stan"), dane.get("przyczyna")
    if stan == "trwa" and not _jednostka_aktywna(k):
        stan, przyczyna = "blad", "Instalacja została przerwana, zanim się skończyła (np. przez ponowne uruchomienie serwera)."
    return {
        "stan": stan, "rodzaj": dane.get("rodzaj"), "start": dane.get("start"), "koniec": dane.get("koniec"), "przyczyna": przyczyna,
        "wiersze": _ostatnie_wiersze(katalog / PLIK_DZIENNIKA_ZADANIA, LICZBA_WIERSZY_ZADANIA),
    }


def zadanie_trwa(k: Kontekst) -> bool:
    return zadanie(k)["stan"] == "trwa"


# --- sekcja stanu ---------------------------------------------------------------------------------------------

def zbierz(k: Kontekst) -> dict[str, Any]:
    """Sekcja `aktualizacje` stanu: lista poprawek z ostatniej symulacji (odświeżanej w tle) i bieżące odczyty plików."""
    stan = k.pamiec("aktualizacje", StanAktualizacji)
    klucz_zmian = (_czas_pliku(k.korzen / SCIEZKA_BAZY_DPKG), _czas_pliku(k.korzen / SCIEZKA_ZNACZNIKA_LIST))
    with stan.blokada:
        trzeba = stan.wynik is None or stan.klucz_zmian != klucz_zmian or time.monotonic() - stan.zmierzono >= CO_ILE_S
        pracuje = stan.watek is not None and stan.watek.is_alive()
        if trzeba and not pracuje:
            stan.watek = threading.Thread(
                target=_odswiez_pakiety, args=(stan, k.wykonawca, k.ustawienia.profil.parent / PLIK_WIDZIANYCH, klucz_zmian),
                name="aktualizacje", daemon=True,
            )
            stan.watek.start()
        wynik = dict(stan.wynik) if stan.wynik is not None else {"dostepne": True, "pakiety": [], "obcieto": False, "zmierzono": None, "wstrzymane_recznie": [], "wstrzymane_odczytane": False,
                                                                   "liczby": {"wszystkie": 0, "bezpieczenstwa": 0, "wstrzymane": 0}, "pierwsza_poprawka_od": None}
    znacznik_list = klucz_zmian[1]
    return {
        **wynik, "restart": restart(k), "apt": apt_zajety(k), "zadanie": zadanie(k), "automatyczne": _automatyczne(k, stan),
        "listy_sprawdzono": iso(znacznik_list),
    }


def __getattr__(nazwa: str) -> Any:
    """Reeksport API zadania instalacji z `domeny.aktualizacje.zadanie` (do fali 2; W13 przepina `__main__`, `akcje` i `wstrzymanie_pakietow`).
    Import jest leniwy, bo domena importuje ten zbieracz: eksport w chwili importu tworzyłby cykl."""
    if nazwa in NAZWY_Z_DOMENY:
        from ..domeny.aktualizacje import zadanie

        return getattr(zadanie, nazwa)
    raise AttributeError(f"module {__name__!r} has no attribute {nazwa!r}")
