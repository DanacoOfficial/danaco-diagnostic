# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Łączność serwera, tylko odczyt: tunel WireGuard, tunele i przekierowania SSH, klucze SSH połączeń i komputer właściciela za tunelem.

Strona „Tunel SSH” (`#/serwer/<serwer>/tunel`) prosi o te dane odczytem `connectivity-tunnel` (`odczyty_zarzadzania`): na tym serwerze odczyt idzie
w procesie usługi, na drugim przez `danaco-diagnostic zarzadzanie-odczyt`. Moduł niczego nie zmienia: nie dotyka ustawień sieci, WireGuard
ani przekierowań portów (portproxy leży na komputerze właściciela, serwer może je tylko sprawdzić połączeniem TCP). Restart jednostki tunelu
idzie istniejącą akcją `restart-uslugi` (okno potwierdzenia i weryfikacja stanu po restarcie), a test połączeń — modułem `polaczenia`.

Klucze SSH: do odpowiedzi trafiają wyłącznie ścieżki, odciski (z pliku `.pub`), typ, prawa i właściciel pliku; treści klucza prywatnego moduł
nigdy nie czyta. Przekierowania są rozbierane z wiersza poleceń jednostki albo procesu do pól (rodzaj, specyfikacja portów, cel, klucz); surowy
wiersz poleceń nie opuszcza modułu, więc ewentualne argumenty z hasłem się nie wyciekną.
"""

from __future__ import annotations

import concurrent.futures
import contextlib
import json
import os
import pwd
import re
import socket
import time
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Any

from . import access_tunnel as dostep_tunel, ssh_keys as klucze_ssh, services as uslugi, wireguard, services_management as zarzadzanie_uslugami
from .context import BladZrodla, Kontekst, bezpiecznie, iso
from .network import nazwa_peera
from .settings import Ustawienia

ODCZYT = "connectivity-tunnel"
WZORCE_JEDNOSTEK = ("*tunnel*", "*autossh*")
PROGRAMY_SSH = ("ssh", "autossh")
LIMIT_POLECENIA_S = 10.0
LIMIT_PINGU_S = 8.0
LIMIT_TCP_S = 2.0
PRZESLANE_PAKIETY = 3
MAKS_JEDNOSTEK = 40
MAKS_PROCESOW = 40
MAKS_ROZMIAR_KONFIGURACJI_B = 64 * 1024
MAKS_ROZMIAR_KLUCZA_PUBLICZNEGO_B = 8 * 1024
MAKS_DLUGOSC_SPECYFIKACJI = 200
WZOR_PINGU = re.compile(r"(\d+) packets transmitted, (\d+) (?:packets )?received.*?(\d+(?:\.\d+)?)% packet loss")
WZOR_RTT = re.compile(r"rtt min/avg/max/mdev = ([\d.]+)/([\d.]+)/([\d.]+)/([\d.]+) ms")
WZOR_ARGV = re.compile(r"argv\[\]=(.*?) ;")
# Opcje ssh z argumentem: -L, -R, -D, -i, -F, -o, -p i -l rozbiera się na pola, pozostałe tylko pomija razem z argumentem.
OPCJE_Z_ARGUMENTEM_WSZYSTKIE = "LRDiFopl" + "BbcEeIJmOQSWw"
ETYKIETY_PRZEKIEROWAN = {"L": "lokalne (-L)", "R": "zdalne (-R)", "D": "SOCKS (-D)"}
OPCJE_PRZEKIEROWAN = {"localforward": "L", "remoteforward": "R", "dynamicforward": "D"}
PORTY_KOMPUTERA_DOMYSLNE = (
    (dostep_tunel.PORT_SSH_KOMPUTERA, "ssh", "SSH komputera Danaco Official"),
    (8080, "drukarka-www", "Strona drukarki (przekierowanie portu 8080 na komputerze)"),
    (631, "drukarka-ipp", "Drukowanie IPP (przekierowanie portu 631 na komputerze)"),
)


# --- wiersz poleceń ssh -----------------------------------------------------------------------


def rozbierz_polecenie_ssh(argv: list[str]) -> dict[str, Any] | None:
    """Pola polecenia `ssh`/`autossh`: przekierowania, klucze (-i), plik ustawień (-F), użytkownik, port i cel; None, gdy to nie ssh.

    Wiersz poleceń nie jest zwracany w całości: tylko rozpoznane pola (specyfikacje przekierowań mają sam adres i porty)."""
    poczatek = next((i for i, t in enumerate(argv) if Path(t).name in PROGRAMY_SSH), None)
    if poczatek is None:
        return None
    program = Path(argv[poczatek]).name
    wynik: dict[str, Any] = {"program": program, "przekierowania": [], "klucze": [], "plik_ustawien": None, "uzytkownik": None, "port": None, "cel": None, "bez_polecenia": False}

    def dodaj_przekierowanie(rodzaj: str, spec: str) -> None:
        wynik["przekierowania"].append({"rodzaj": rodzaj, "etykieta": ETYKIETY_PRZEKIEROWAN[rodzaj], "specyfikacja": spec[:MAKS_DLUGOSC_SPECYFIKACJI]})

    i = poczatek + 1
    n = len(argv)
    while i < n:
        token = argv[i]
        i += 1
        if token == "--":
            wynik["cel"] = argv[i] if i < n else None
            break
        if not token.startswith("-") or token == "-":
            wynik["cel"] = token
            break
        # Opcje mogą być sklejone (`-NL spec`, `-oKey=Wartość`, `-p2222`); opcja z argumentem bierze resztę tokenu albo następny token.
        # `-M` ma argument (port monitorowania) tylko w autossh; w ssh to opcja bez argumentu (tryb główny połączenia).
        z_argumentem = OPCJE_Z_ARGUMENTEM_WSZYSTKIE + ("M" if program == "autossh" else "")
        for pozycja in range(1, len(token)):
            opcja = token[pozycja]
            if opcja not in z_argumentem:
                if opcja == "N":
                    wynik["bez_polecenia"] = True
                continue
            wartosc = token[pozycja + 1:]
            if not wartosc and i < n:
                wartosc, i = argv[i], i + 1
            if opcja in "LRD":
                dodaj_przekierowanie(opcja, wartosc)
            elif opcja == "i":
                wynik["klucze"].append(wartosc)
            elif opcja == "F":
                wynik["plik_ustawien"] = wartosc
            elif opcja == "l":
                wynik["uzytkownik"] = wartosc
            elif opcja == "p":
                wynik["port"] = wartosc
            elif opcja == "o":
                _opcja_o(wynik, wartosc, dodaj_przekierowanie)
            break
    cel = wynik["cel"]
    if isinstance(cel, str) and "@" in cel:
        wynik["uzytkownik"], _, wynik["cel"] = cel.rpartition("@")
    return wynik


def _opcja_o(wynik: dict[str, Any], wartosc: str, dodaj_przekierowanie: Any) -> None:
    nazwa, _, reszta = wartosc.replace("=", " ", 1).partition(" ")
    nazwa, reszta = nazwa.lower(), reszta.strip()
    if nazwa in OPCJE_PRZEKIEROWAN:
        dodaj_przekierowanie(OPCJE_PRZEKIEROWAN[nazwa], reszta)
    elif nazwa == "identityfile":
        wynik["klucze"].append(reszta)
    elif nazwa == "user":
        wynik["uzytkownik"] = reszta
    elif nazwa == "port":
        wynik["port"] = reszta
    elif nazwa == "hostname" and not wynik["cel"]:
        wynik["cel"] = reszta


def argv_jednostki(w: dict[str, str]) -> list[str]:
    """Polecenie startowe jednostki z `ExecStart` (`systemctl show`), podzielone na tokeny."""
    dopasowanie = WZOR_ARGV.search(w.get("ExecStart", ""))
    return dopasowanie.group(1).split() if dopasowanie else []


# --- klucze --------------------------------------------------------------------------------


def _sciezka_bezwzgledna(tekst: Any) -> bool:
    return isinstance(tekst, str) and tekst.startswith("/") and len(tekst) <= 4096 and not any(ord(z) < 32 for z in tekst)


def _rozwin_sciezke(tekst: str, dom: str | None = None) -> str:
    if tekst.startswith("~/") and dom:
        return dom.rstrip("/") + tekst[1:]
    return tekst


def opis_klucza(sciezka: str) -> dict[str, Any]:
    """Ścieżka klucza prywatnego, jej prawa i właściciel oraz odcisk z pliku `.pub`; treść klucza prywatnego nie jest czytana."""
    wpis: dict[str, Any] = {"sciezka": sciezka, "istnieje": False, "prawa": None, "wlasciciel": None, "typ": None, "odcisk": None, "komentarz": None, "uwagi": []}
    if not _sciezka_bezwzgledna(sciezka):
        wpis["uwagi"].append("ścieżka nie jest bezwzględna, więc nie została sprawdzona")
        return wpis
    publiczny = sciezka if sciezka.endswith(".pub") else sciezka + ".pub"
    try:
        info = os.stat(sciezka)
    except FileNotFoundError:
        wpis["uwagi"].append("plik klucza nie istnieje")
    except OSError as blad:
        wpis["uwagi"].append("nie udało się sprawdzić pliku klucza (" + (blad.strerror or "błąd") + ")")
    else:
        wpis["istnieje"] = True
        wpis["prawa"] = format(info.st_mode & 0o777, "04o")
        with contextlib.suppress(KeyError):
            wpis["wlasciciel"] = pwd.getpwuid(info.st_uid).pw_name
        if info.st_mode & 0o077 and not sciezka.endswith(".pub"):
            wpis["uwagi"].append("prawa szersze niż 0600 (może to być maska ACL); jeśli ssh odmawia użycia klucza, sprawdź prawa pliku")
    try:
        with open(publiczny, "rb") as plik:
            tresc = plik.read(MAKS_ROZMIAR_KLUCZA_PUBLICZNEGO_B).decode("utf-8", "replace")
    except FileNotFoundError:
        wpis["uwagi"].append("brak pliku klucza publicznego (.pub), więc brak odcisku")
    except OSError:
        wpis["uwagi"].append("plik klucza publicznego jest nieczytelny dla usługi, więc brak odcisku")
    else:
        klucz = next((k for k in map(klucze_ssh.rozbierz_wiersz, tresc.split("\n")) if k is not None), None)
        if klucz is None:
            wpis["uwagi"].append("plik .pub nie zawiera poprawnego klucza")
        else:
            wpis["typ"], wpis["odcisk"], wpis["komentarz"] = klucz.typ, klucz.odcisk, klucz.komentarz[:120] or None
    return wpis


def klucze_z_ustawien_ssh(sciezka: str) -> tuple[list[dict[str, str]], str | None]:
    """Wpisy `IdentityFile` pliku ssh_config z aliasem `Host`, pod którym stoją; drugi element to powód, gdy pliku nie udało się odczytać."""
    try:
        with open(sciezka, "rb") as plik:
            tekst = plik.read(MAKS_ROZMIAR_KONFIGURACJI_B).decode("utf-8", "replace")
    except FileNotFoundError:
        return [], "plik ustawień ssh nie istnieje"
    except OSError:
        return [], "plik ustawień ssh jest nieczytelny dla usługi"
    wynik: list[dict[str, str]] = []
    alias = ""
    for wiersz in tekst.splitlines()[:2000]:
        czesci = wiersz.strip().replace("=", " ", 1).split(None, 1)
        if len(czesci) != 2 or czesci[0].startswith("#"):
            continue
        nazwa, wartosc = czesci[0].lower(), czesci[1].strip().strip('"')
        if nazwa == "host":
            alias = "Host " + wartosc[:80]
        elif nazwa == "match":
            alias = "Match " + wartosc[:70]
        elif nazwa == "identityfile":
            wynik.append({"alias": alias, "sciezka": wartosc})
    return wynik, None


def _model_dostepow(u: Ustawienia) -> Any:
    from . import accesses_actions as dostepy_akcje

    return dostepy_akcje.model_biezacy(u)[1]


def zbierz_klucze(k: Kontekst, jednostki: list[dict[str, Any]], procesy: list[dict[str, Any]]) -> dict[str, Any]:
    """Klucze używane przez połączenia tego serwera: do drugiego serwera (ustawienia ssh sąsiada), terminala i asystenta (ustawienia właściciela),
    jednostek tunelu i procesów ssh. Jeden wpis na ścieżkę z listą zastosowań."""
    uzycia: dict[str, list[str]] = {}
    problemy: list[str] = []

    def dodaj(sciezka: str, opis: str) -> None:
        lista = uzycia.setdefault(sciezka, [])
        if opis not in lista:
            lista.append(opis)

    pliki: list[tuple[str, str]] = [(s.ssh_konfiguracja, f"połączenie z serwerem {s.serwer}") for s in k.ustawienia.sasiedzi if s.ssh_konfiguracja and not s.wylaczony]
    with contextlib.suppress(Exception):
        model = _model_dostepow(k.ustawienia)
        if model.pliki.ssh_config_wlasciciela_wdrozony:
            pliki.append((model.pliki.ssh_config_wlasciciela_wdrozony, "terminal i asystent (konto Danaco Official)"))
    for sciezka_pliku, opis in dict.fromkeys(pliki):
        wpisy, powod = klucze_z_ustawien_ssh(sciezka_pliku)
        if powod:
            problemy.append(f"{opis}: {powod} ({sciezka_pliku})")
        for wpis in wpisy:
            sciezka = _rozwin_sciezke(wpis["sciezka"])
            dodaj(sciezka, opis + (f" — {wpis['alias']}" if wpis["alias"] else ""))
    for j in jednostki:
        for sciezka in j.get("klucze", []):
            dodaj(_rozwin_sciezke(sciezka), f"jednostka {j['jednostka']}")
    for p in procesy:
        for sciezka in p.get("klucze", []):
            dodaj(_rozwin_sciezke(sciezka), f"proces ssh {p['pid']}")
    klucze = [{**opis_klucza(sciezka), "uzycia": opisy} for sciezka, opisy in sorted(uzycia.items())]
    return {"klucze": klucze, "problemy": problemy}


# --- WireGuard -------------------------------------------------------------------------------


def _ipv4(adresy: list[str]) -> str | None:
    return dostep_tunel._adres_ipv4(adresy)


def pomiar_pingu(k: Kontekst, adres: str) -> dict[str, Any]:
    """Opóźnienie i strata na kilku pakietach ICMP przez tunel; brak odpowiedzi to `opoznienie_ms: None` i strata 100 %."""
    wynik: dict[str, Any] = {"opoznienie_ms": None, "min_ms": None, "maks_ms": None, "strata_proc": None, "pakiety": PRZESLANE_PAKIETY}
    try:
        _, tekst = k.uruchom(["ping", "-n", "-c", str(PRZESLANE_PAKIETY), "-i", "0.2", "-W", "1", "-q", adres], LIMIT_PINGU_S)
    except BladZrodla:
        return wynik
    straty = WZOR_PINGU.search(tekst)
    if straty:
        wynik["strata_proc"] = float(straty.group(3))
    rtt = WZOR_RTT.search(tekst)
    if rtt:
        wynik["min_ms"], wynik["opoznienie_ms"], wynik["maks_ms"] = float(rtt.group(1)), float(rtt.group(2)), float(rtt.group(3))
    return wynik


def _interfejs(k: Kontekst, nazwa: str) -> dict[str, Any]:
    """MTU, stan i adresy interfejsu tunelu z `ip -j -d addr`; przy braku polecenia MTU z /sys."""
    wynik: dict[str, Any] = {"mtu": None, "stan_lacza": None, "adresy": []}
    try:
        kod, tekst = k.uruchom(["ip", "-j", "-d", "addr", "show", "dev", nazwa], LIMIT_POLECENIA_S)
        wpis = json.loads(tekst)[0] if kod == 0 else None
    except (BladZrodla, ValueError, IndexError):
        wpis = None
    if isinstance(wpis, dict):
        wynik["mtu"] = wpis.get("mtu")
        wynik["stan_lacza"] = wpis.get("operstate")
        wynik["adresy"] = [f"{a['local']}/{a['prefixlen']}" for a in wpis.get("addr_info", []) if a.get("family") == "inet"]
    if wynik["mtu"] is None:
        with contextlib.suppress(OSError, ValueError):
            wynik["mtu"] = int((k.sys / "class" / "net" / nazwa / "mtu").read_text(encoding="ascii").strip())
    return wynik


def zbierz_wireguard(k: Kontekst, teraz: float) -> dict[str, Any]:
    nazwa = k.ustawienia.siec.wireguard
    if not nazwa:
        return {"skonfigurowany": False, "tekst": "Tunel nie jest używany na tym serwerze."}
    try:
        dane = wireguard.odczytaj(nazwa)
    except BladZrodla as blad:
        return {"skonfigurowany": True, "interfejs": nazwa, "dostepny": False, "powod": str(blad), "peery": [], "poziom": "uwaga", "tekst": "Nie udało się odczytać stanu tunelu."}
    if dane is None:
        return {"skonfigurowany": True, "interfejs": nazwa, "dostepny": True, "jest": False, "peery": [], "poziom": "krytyczne",
                "tekst": f"Interfejsu {nazwa} nie ma w systemie.", "problemy": [f"Tunel {nazwa} nie działa: interfejsu nie ma w systemie."]}
    tunel = dostep_tunel.Tunel(k.ustawienia, k.wykonawca, odczyt=lambda _nazwa: dane, teraz=lambda: teraz)
    ocena = tunel.stan()
    progi = k.ustawienia.progi["wg_uzgodnienie_s"]
    peery: list[dict[str, Any]] = []
    for peer in dane["peery"]:
        sekundy = peer["ostatnie_uzgodnienie_s"]
        wiek = None if sekundy is None else max(teraz - sekundy, 0.0)
        peery.append({
            "nazwa": nazwa_peera(k.ustawienia, peer["adresy_dozwolone"]), "adres": _ipv4(peer["adresy_dozwolone"]),
            "adresy_dozwolone": peer["adresy_dozwolone"], "punkt_koncowy": peer["punkt_koncowy"], "keepalive_s": peer["keepalive_s"],
            "uzgodnienie": iso(sekundy), "wiek_s": None if wiek is None else int(wiek), "stan": dostep_tunel._stan_uzgodnienia(wiek, progi),
            "odebrano_b": peer["odebrano_b"], "wyslano_b": peer["wyslano_b"],
        })
    znane = {p["nazwa"] for p in peery}
    for oczekiwany in tunel.peery_oczekiwane():
        if oczekiwany not in znane:
            peery.append({"nazwa": oczekiwany, "adres": tunel.adres_peera(oczekiwany), "adresy_dozwolone": [], "punkt_koncowy": None, "keepalive_s": None, "uzgodnienie": None,
                          "wiek_s": None, "stan": "brak", "odebrano_b": 0, "wyslano_b": 0})
    peery.sort(key=lambda p: (p["nazwa"] is None, p["nazwa"] or "", p["adres"] or ""))
    celuj = [p for p in peery if p["adres"]]
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(4, len(celuj)))) as pula:
        for peer, ping in zip(celuj, pula.map(lambda p: pomiar_pingu(k, p["adres"]), celuj), strict=True):
            peer.update(ping)
    return {
        "skonfigurowany": True, "dostepny": True, "jest": True, "interfejs": nazwa, "port": dane["port"], **_interfejs(k, nazwa),
        "podsiec": "10.77.0.0/24", "peery": peery, "poziom": ocena["poziom"], "tekst": ocena["tekst"], "problemy": ocena["problemy"],
        "progi_uzgodnienia_s": {"ostrzezenie": progi[0], "blad": progi[1]},
    }


# --- tunele i przekierowania SSH -------------------------------------------------------------


def _nazwy_jednostek(k: Kontekst) -> list[str]:
    """Jednostki usług pasujące do wzorców `*tunnel*` i `*autossh*`: wczytane (także zatrzymane) oraz tylko z plikiem jednostki."""
    nazwy: set[str] = set()
    for polecenie, pole in ((["systemctl", "list-units", "--type=service", "--all", "--output=json", "--no-pager"], "unit"),
                            (["systemctl", "list-unit-files", "--type=service", "--output=json", "--no-pager"], "unit_file")):
        try:
            kod, tekst = k.uruchom(polecenie, LIMIT_POLECENIA_S)
            wpisy = json.loads(tekst) if kod == 0 else []
        except (BladZrodla, ValueError):
            continue
        nazwy |= {w[pole] for w in wpisy if isinstance(w, dict) and isinstance(w.get(pole), str) and any(fnmatchcase(w[pole].lower(), wz) for wz in WZORCE_JEDNOSTEK)}
    return sorted(n for n in nazwy if zarzadzanie_uslugami.nazwa_poprawna(n) and not zarzadzanie_uslugami.szablon_bez_instancji(n))[:MAKS_JEDNOSTEK]


def zbierz_jednostki(k: Kontekst) -> list[dict[str, Any]]:
    nazwy = _nazwy_jednostek(k)
    wynik = []
    for w in uslugi.odczytaj_jednostki(k, nazwy) if nazwy else []:
        if not w.get("Id") or w.get("LoadState") not in ("loaded", "masked"):
            continue
        usluga = uslugi._usluga(k, w, True)
        polecenie = rozbierz_polecenie_ssh(argv_jednostki(w))
        wynik.append({
            **{p: usluga[p] for p in ("jednostka", "opis", "stan", "pod_stan", "od", "pid", "restarty", "restart_dozwolony", "krytyczna", "skutki_krytyczne", "autostart", "uwaga", "wynik")},
            "uzytkownik": w.get("User") or None,
            "ssh": None if polecenie is None else {p: polecenie[p] for p in ("program", "cel", "uzytkownik", "port", "plik_ustawien")},
            "przekierowania": [] if polecenie is None else polecenie["przekierowania"], "klucze": [] if polecenie is None else polecenie["klucze"],
        })
    return wynik


def _czas_startu_procesu(k: Kontekst, pid: str, tick: int, rozruch: float) -> float | None:
    try:
        pola = (k.proc / pid / "stat").read_bytes().rsplit(b")", 1)[1].split()
        return rozruch + int(pola[19]) / tick
    except (OSError, IndexError, ValueError):
        return None


def zbierz_procesy(k: Kontekst) -> list[dict[str, Any]]:
    """Działające procesy `ssh` i `autossh` z przekierowaniami (-L, -R, -D) albo bez polecenia (-N); terminale i zwykłe sesje ssh pomija."""
    try:
        tick = os.sysconf("SC_CLK_TCK")
        rozruch = next((float(w.split()[1]) for w in (k.proc / "stat").read_text(encoding="ascii").splitlines() if w.startswith("btime ")), 0.0)
    except (OSError, ValueError, StopIteration):
        tick, rozruch = 100, 0.0
    wynik: list[dict[str, Any]] = []
    try:
        wpisy = sorted((w for w in os.listdir(k.proc) if w.isdigit()), key=int)
    except OSError:
        return []
    for pid in wpisy:
        try:
            surowe = (k.proc / pid / "cmdline").read_bytes()
        except OSError:
            continue
        argv = [t.decode("utf-8", "replace") for t in surowe.split(b"\0") if t]
        if not argv or Path(argv[0]).name not in PROGRAMY_SSH:
            continue
        polecenie = rozbierz_polecenie_ssh(argv)
        if polecenie is None or not (polecenie["przekierowania"] or polecenie["bez_polecenia"]):
            continue
        try:
            uid = (k.proc / pid).stat().st_uid
            konto = pwd.getpwuid(uid).pw_name
        except (OSError, KeyError):
            konto = None
        start = _czas_startu_procesu(k, pid, tick, rozruch)
        try:
            cgroup = (k.proc / pid / "cgroup").read_text(encoding="ascii")
        except OSError:
            cgroup = ""
        jednostka = next((c for c in reversed(cgroup.replace("\n", "/").split("/")) if c.endswith(".service")), None)
        wynik.append({
            "pid": int(pid), "program": polecenie["program"], "konto": konto, "start": iso(start), "wiek_s": None if start is None else int(max(k.teraz_unix() - start, 0)),
            "jednostka": jednostka, "cel": polecenie["cel"], "uzytkownik": polecenie["uzytkownik"], "port": polecenie["port"],
            "przekierowania": polecenie["przekierowania"], "klucze": polecenie["klucze"], "rodzaj": "przekierowanie" if polecenie["przekierowania"] else "polaczenie-trwale",
        })
        if len(wynik) >= MAKS_PROCESOW:
            break
    return wynik


# --- komputer właściciela i przekierowania portów ------------------------------------------------


def _port_otwarty(adres: str, port: int) -> dict[str, Any]:
    poczatek = time.monotonic()
    try:
        with socket.create_connection((adres, port), LIMIT_TCP_S):
            return {"otwarty": True, "czas_ms": round((time.monotonic() - poczatek) * 1000, 1), "powod": None}
    except TimeoutError:
        return {"otwarty": False, "czas_ms": None, "powod": "brak odpowiedzi w wyznaczonym czasie"}
    except ConnectionRefusedError:
        return {"otwarty": False, "czas_ms": None, "powod": "połączenie odrzucone (nic nie słucha na porcie)"}
    except OSError as blad:
        return {"otwarty": False, "czas_ms": None, "powod": (blad.strerror or "błąd połączenia")[:120]}


def zbierz_komputer(k: Kontekst, wireguard_stan: dict[str, Any], port_otwarty: Any = _port_otwarty) -> dict[str, Any]:
    """Komputer Danaco Official za tunelem: uzgodnienie WireGuard i porty, które komputer wystawia w tunelu (SSH oraz przekierowania do drukarki).

    Przekierowania portów (netsh portproxy) są na komputerze i nie są tu zmieniane ani odczytywane: widać tylko, czy port w tunelu odpowiada."""
    adres = dostep_tunel.Tunel(k.ustawienia, k.wykonawca).adres_peera(dostep_tunel.NAZWA_KOMPUTERA)
    if adres is None:
        return {"skonfigurowany": False, "tekst": "Komputer nie jest w ustawieniach tunelu tego serwera."}
    peer = next((p for p in wireguard_stan.get("peery", []) if p.get("nazwa") == dostep_tunel.NAZWA_KOMPUTERA), None)
    drukarka = k.ustawienia.printer
    cel_drukarki = drukarka.host_header if drukarka is not None else None
    porty = [(dostep_tunel.PORT_SSH_KOMPUTERA, "ssh", PORTY_KOMPUTERA_DOMYSLNE[0][2], None)]
    if drukarka is not None:
        porty += [(drukarka.ews_port, "drukarka-www", PORTY_KOMPUTERA_DOMYSLNE[1][2], f"{cel_drukarki}:80"), (drukarka.ipp_port, "drukarka-ipp", PORTY_KOMPUTERA_DOMYSLNE[2][2], f"{cel_drukarki}:{drukarka.ipp_port}")]
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(porty)) as pula:
        wyniki = list(pula.map(lambda p: port_otwarty(adres, p[0]), porty))
    return {
        "skonfigurowany": True, "adres": adres, "uzgodnienie": peer.get("uzgodnienie") if peer else None, "wiek_s": peer.get("wiek_s") if peer else None,
        "stan_tunelu": peer.get("stan") if peer else "brak", "opoznienie_ms": peer.get("opoznienie_ms") if peer else None,
        "porty": [{"port": p[0], "id": p[1], "opis": p[2], "przekierowanie_na": p[3], **w} for p, w in zip(porty, wyniki, strict=True)],
        "uwaga": "Tylko odczyt: przekierowania portów leżą na komputerze, a ta strona ich nie zmienia.",
    }


# --- odczyt ----------------------------------------------------------------------------------


def odczytaj(k: Kontekst, parametry: dict[str, Any] | None = None) -> dict[str, Any]:
    """Pełny odczyt strony „Tunel SSH” dla serwera, na którym działa kod; każda sekcja zawodzi osobno (`dostepne: false` z powodem)."""
    teraz = k.teraz_unix()
    wg = bezpiecznie("connectivity.wireguard", "Nie udało się odczytać tunelu WireGuard.", lambda: zbierz_wireguard(k, teraz))
    jednostki = bezpiecznie("connectivity.jednostki", "Nie udało się odczytać jednostek tunelu.", lambda: zbierz_jednostki(k), z_lista=True)
    procesy = bezpiecznie("connectivity.procesy", "Nie udało się odczytać procesów ssh.", lambda: zbierz_procesy(k), z_lista=True)
    jednostki_lista = jednostki if isinstance(jednostki, list) else []
    procesy_lista = procesy if isinstance(procesy, list) else []
    return {
        "serwer": k.ustawienia.serwer, "zebrano": iso(teraz), "wireguard": wg,
        "jednostki": jednostki_lista, "jednostki_blad": None if isinstance(jednostki, list) else jednostki.get("powod"),
        "procesy": procesy_lista, "procesy_blad": None if isinstance(procesy, list) else procesy.get("powod"),
        "komputer": bezpiecznie("connectivity.komputer", "Nie udało się sprawdzić komputera w tunelu.", lambda: zbierz_komputer(k, wg if isinstance(wg, dict) else {})),
        "klucze": bezpiecznie("connectivity.klucze", "Nie udało się odczytać kluczy SSH połączeń.", lambda: zbierz_klucze(k, jednostki_lista, procesy_lista)),
    }
