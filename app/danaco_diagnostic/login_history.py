# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Historia logowań serwera: logowania SSH, sudo i su, konsoli oraz zdarzenia logowania i profilu w dzienniku Diagnostic.

Odczyt na żądanie (`zarzadzanie-odczyt logowania`, więc także dla drugiego serwera przez SSH), tylko do odczytu. Źródła:
- SSH: dziennik systemd (`sshd`, `sshd-session`, `sshd-auth`) — udane (klucz, hasło), nieudane, nieznane i niedozwolone konta;
- sudo i su: dziennik systemd; z polecenia sudo zostaje wyłącznie nazwa programu (argumenty mogą zawierać sekrety);
- konsola: dziennik systemd (`login`) oraz pliki `wtmp` i `btmp` (wpisy terminali tty; programy `last` i `lastb` nie są potrzebne);
- Diagnostic: zdarzenia `logowanie`, `reset-hasla`, `zmiana-hasla`, `zmiana-email`, `urzadzenie`, `kod-email`, `wylogowanie` z dziennika usługi.

Każde zdarzenie jest sprowadzane do jednego kształtu: czas, serwer, usługa, konto, metoda, adres źródłowy, wynik (`ok`, `failed`, `info`) i powód.
Adresy publiczne dostają lokalizację z baz DB-IP Lite, których używają Odwiedziny (te same pliki i ten sam czytnik); adresy własne (sieć prywatna,
tunel, adresy serwerów z ustawienia `odwiedziny.adresy_wewnetrzne`) są oznaczone i nie trafiają do „nowych adresów” ani do kandydatów do blokady.
"""

import hashlib
import ipaddress
import json
import os
import re
import struct
import threading
from collections import Counter
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import official_addresses as adresy_wlasciciela, fail2ban, address_protection as ochrona_adresow, outside_sandbox as poza_sandbox, firewall as zapora
from .context import BladZrodla, Kontekst, iso, liczba_z_nazwa, unix_z_iso
from .countries import nazwa_kraju, nazwa_miasta
from .cleanup import oczysc_tekst
from .visits_classification import SiecWlasna
from .paging import PagingError, read_before, read_window
from .authentication import BladAkcji

ODCZYT = "logowania"
USLUGI = ("ssh", "diagnostic", "konsola", "sudo", "su")
NAZWY_USLUG = {"ssh": "SSH", "diagnostic": "Diagnostic", "konsola": "Konsola", "sudo": "sudo", "su": "su"}
# „Logowania” to usługi dające dostęp do serwera lub strony; sudo i su podnoszą uprawnienia już zalogowanemu, więc nie liczą się do podsumowania logowań.
GRUPA_DOSTEPU = ("ssh", "diagnostic", "konsola")
FILTRY_USLUGI = ("", "dostep", *USLUGI)
WYNIKI = ("ok", "failed", "info")
OKRESY_S = {"1h": 3600, "6h": 6 * 3600, "24h": 86400, "7d": 7 * 86400, "30d": 30 * 86400}
POLA_SORTOWANIA = ("czas", "usluga", "konto", "metoda", "adres", "wynik")
KIERUNKI = ("malejaco", "rosnaco")
NA_STRONE = (25, 50, 100)
DOMYSLNY_LIMIT_OKNA = 50  # porcje `limit`/`offset`: domyślny rozmiar, największy rozmiar i największy koniec okna
MAKS_LIMIT_OKNA = 200
MAKS_KONIEC_OKNA = 20_000
DOBA_S = 86400
OKNO_PODSUMOWANIA_S = 7 * DOBA_S
OKNO_NOWYCH_ADRESOW_S = 30 * DOBA_S
MAKS_WPISOW_SSH = 120_000
MAKS_WPISOW_SUDO = 60_000
MAKS_WPISOW_INNYCH = 30_000
MAKS_ZDARZEN = 150_000
LIMIT_ODCZYTU_S = 40.0
MAKS_DLUGOSC_KONTA = 64
MAKS_DLUGOSC_TEKSTU = 300
MAKS_ZRODEL_NIEUDANYCH = 10
MAKS_NOWYCH_ADRESOW = 20
MAKS_KONT_ADRESU = 5
MAKS_ROZMIAR_WTMP_B = 64 * 1024 * 1024
# Rekord pliku utmp (wtmp, btmp) na x86-64: 384 bajty.
RAMKA_UTMP = struct.Struct("<hxxi32s4s32s256shhiii16s20s")
TYPY_UTMP_NIEUDANE = {6, 7}
TYP_UTMP_UDANE = 7
OKNO_TEGO_SAMEGO_LOGOWANIA_S = 5
OKNO_POLACZENIA_S = 600
OKNO_KONTA_NIEDOZWOLONEGO_S = 10
PAMIEC_PODRECZNA_S = 45.0
WZOR_ADRESU_FILTRU = re.compile(r"^[0-9A-Fa-f:.\[\]/]{1,50}$")
# Usługi, w których nazwę konta podaje łączący się z zewnątrz; wzór nazwy konta Linuksa (jak useradd) i jedno rozpoznanie „wygląda na konto”.
KONTA_Z_ZEWNATRZ = ("ssh", "konsola")
WZOR_NAZWY_KONTA = re.compile(r"^[a-z_][a-z0-9_.-]{0,31}\$?$")
WZOR_PREFIKSU_KONTA = re.compile(r"^(?:invalid user |illegal user |authenticating user )")

# SSH: nazwy metod sshd po polsku.
METODY_SSH = {
    "publickey": "klucz SSH", "password": "hasło", "keyboard-interactive/pam": "hasło (PAM)", "keyboard-interactive": "hasło (PAM)",
    "hostbased": "host", "gssapi-with-mic": "Kerberos", "gssapi-keyex": "Kerberos", "none": "brak",
}
WZOR_SSH_AKCEPTACJA = re.compile(r"^Accepted (?P<metoda>\S+) for (?P<konto>.+?) from (?P<ip>\S+) port (?P<port>\d+)(?: ssh2)?(?::\s*(?P<klucz>.+))?$")
WZOR_SSH_ODMOWA = re.compile(r"^Failed (?P<metoda>\S+) for (?P<nieznane>invalid user |illegal user )?(?P<konto>.+?) from (?P<ip>\S+) port (?P<port>\d+)")
WZOR_SSH_NIEZNANE = re.compile(r"^Invalid user (?P<konto>.*?) from (?P<ip>\S+) port (?P<port>\d+)")
WZOR_SSH_PRZERWANE = re.compile(r"^(?:Connection closed|Connection reset|Disconnected from)(?: by)? authenticating user (?P<konto>.*?) (?P<ip>\S+) port (?P<port>\d+)")
WZOR_SSH_LIMIT_PROB = re.compile(r"^error: maximum authentication attempts exceeded for (?:invalid user |illegal user )?(?P<konto>.+?) from (?P<ip>\S+) port (?P<port>\d+)")
WZOR_SSH_ZAKAZANE = re.compile(r"^User (?P<konto>.+?) from (?P<ip>\S+) not allowed because ")
WZOR_SSH_GREP = (r"^(Accepted |Failed |Invalid user |User \S+ from \S+ not allowed because |Connection (closed|reset) by authenticating user |"
                 r"Disconnected from authenticating user |error: maximum authentication attempts)")
POWOD_ZAMKNIECIE = "połączenie zamknięte przed zakończeniem uwierzytelniania"
RANGA_SLABEJ_ODMOWY = {"nieznane konto": 0, "konto niedozwolone": 1, "przekroczony limit prób": 2, POWOD_ZAMKNIECIE: 3}

# sudo i su.
WZOR_SUDO = re.compile(r"^\s*(?P<konto>\S+)\s+:\s+(?P<reszta>.*)$")
WZOR_POLE_SUDO = re.compile(r"(?:^|\s;\s)(?P<nazwa>TTY|PWD|USER|COMMAND)=")
WZOR_SUDO_PROB = re.compile(r"^(?P<ile>\d+) incorrect password attempts?")
POWODY_SUDO = (
    ("a password is required", "wymagane hasło"), ("user NOT in sudoers", "konto bez uprawnień sudo"), ("command not allowed", "polecenie niedozwolone"),
    ("a terminal is required", "wymagany terminal"), ("sorry, you must have a tty", "wymagany terminal"),
)
WZOR_SUDO_GREP = r"COMMAND=|incorrect password|NOT in sudoers|command not allowed|a password is required|a terminal is required"
WZOR_SU_OK = re.compile(r"^(?:\(to (?P<cel>\S+)\) (?P<konto>\S+) on (?P<tty>\S+)|Successful su for (?P<cel2>\S+) by (?P<konto2>\S+))$")
WZOR_SU_ODMOWA = re.compile(r"^(?:FAILED SU \(to (?P<cel>\S+)\) (?P<konto>\S+) on (?P<tty>\S+)|FAILED su for (?P<cel2>\S+) by (?P<konto2>\S+))")
WZOR_SU_GREP = r"^(\(to |FAILED SU|Successful su|FAILED su)"

# Konsola (login).
WZOR_KONSOLA_OK = re.compile(r"^(?:LOGIN ON (?P<tty>\S+) BY (?P<konto>\S+)|pam_unix\(login:session\): session opened for user (?P<konto2>[^\s(]+)\()")
WZOR_KONSOLA_ODMOWA = re.compile(r"^(?:FAILED LOGIN (?:\d+ )?FROM (?P<tty>\S+) FOR (?P<konto>[^,]+)(?:, (?P<powod>.*))?|pam_unix\(login:auth\): authentication failure;.* tty=(?P<tty2>\S+).* user=(?P<konto2>\S+))")
WZOR_KONSOLA_GREP = r"^(LOGIN ON|FAILED LOGIN|pam_unix\(login:(session\): session opened|auth\): authentication failure))"

# Diagnostic.
WZOR_PAR = re.compile(r'(\w+)=("(?:[^"\\]|\\.)*"|\S*)')
ZDARZENIA_DIAGNOSTIC = ("logowanie", "kod-email", "reset-hasla", "zmiana-hasla", "zmiana-email", "urzadzenie", "wylogowanie")
WZOR_GREP_DIAGNOSTIC = r"zdarzenie=(" + "|".join(ZDARZENIA_DIAGNOSTIC) + ")"
NAZWY_ZDARZEN_DIAGNOSTIC = {
    "logowanie": "logowanie", "kod-email": "kod z e-maila", "reset-hasla": "reset hasła", "zmiana-hasla": "zmiana hasła", "zmiana-email": "zmiana e-maila",
    "urzadzenie": "urządzenie", "wylogowanie": "wylogowanie",
}
POWODY_ODMOWY_DIAGNOSTIC = {
    "zle-haslo": "błędne hasło", "haslo-zablokowane": "logowanie hasłem zablokowane", "klucz-niepoprawny": "klucz dostępu odrzucony", "kod-niepoprawny": "błędny kod",
    "logowanie-wygaslo": "logowanie wygasło", "limit": "przekroczony limit prób",
}
KONTO_WLASCICIELA = "właściciel"

LIMIT_BLOKAD_S = 30.0
_BLOKADA_PAMIECI = threading.Lock()
_PAMIEC: dict[str, tuple[float, list[dict[str, Any]], dict[str, Any]]] = {}
_PAMIEC_BLOKAD: dict[str, tuple[float, dict[str, Any]]] = {}
_BLOKADA_GEO = threading.Lock()
_GEO: dict[str, Any] = {}


def _zle(opis: str) -> BladAkcji:
    return BladAkcji("zle-zadanie", opis)


# ---------- Parametry ----------

def _czas(wartosc: Any, pole: str) -> float | None:
    if wartosc in (None, ""):
        return None
    czas = unix_z_iso(wartosc) if isinstance(wartosc, str) else None
    if czas is None:
        raise _zle(f"Pole {pole} musi być datą w zapisie 2026-10-07T12:30:00Z.")
    return czas


def waliduj_parametry(parametry: dict[str, Any] | None) -> dict[str, Any]:
    p = parametry or {}
    nieznane = set(p) - {"okres", "od", "do", "usluga", "wynik", "konto", "adres", "sortuj", "kierunek", "strona", "na_stronie", "limit", "offset", "before"}
    if nieznane:
        raise _zle("Nieznane parametry odczytu historii logowań: " + ", ".join(sorted(str(n) for n in nieznane)) + ".")
    okres = p.get("okres", "7d")
    if okres not in OKRESY_S and okres != "dowolny":
        raise _zle("Okres musi być jednym z: " + ", ".join(OKRESY_S) + " albo dowolny.")
    od, do = _czas(p.get("od"), "od"), _czas(p.get("do"), "do")
    if okres == "dowolny" and od is None:
        raise _zle("Okres dowolny wymaga daty początku.")
    if od is not None and do is not None and od >= do:
        raise _zle("Początek okresu musi być wcześniejszy niż koniec.")
    usluga = p.get("usluga", "dostep")
    if usluga not in FILTRY_USLUGI:
        raise _zle("Usługa musi być jedną z: " + ", ".join(x for x in FILTRY_USLUGI if x) + ".")
    wynik = p.get("wynik", "")
    if wynik != "" and wynik not in WYNIKI:
        raise _zle("Wynik musi być jednym z: " + ", ".join(WYNIKI) + ".")
    konto = p.get("konto", "")
    if not isinstance(konto, str) or len(konto) > MAKS_DLUGOSC_KONTA or not konto.isprintable():
        raise _zle(f"Konto musi być tekstem do {MAKS_DLUGOSC_KONTA} znaków.")
    adres = p.get("adres", "")
    if not isinstance(adres, str) or (adres and not WZOR_ADRESU_FILTRU.fullmatch(adres)):
        raise _zle("Adres musi być adresem IP, jego początkiem albo siecią w zapisie 203.0.113.0/24.")
    sortuj, kierunek = p.get("sortuj", "czas"), p.get("kierunek", "malejaco")
    if sortuj not in POLA_SORTOWANIA or kierunek not in KIERUNKI:
        raise _zle("Sortowanie musi dotyczyć jednej z kolumn: " + ", ".join(POLA_SORTOWANIA) + ", kierunek malejaco albo rosnaco.")
    strona = p.get("strona", 1)
    if isinstance(strona, bool) or not isinstance(strona, int) or not 1 <= strona <= 10_000:
        raise _zle("Numer strony musi być liczbą od 1 do 10000.")
    na_stronie = p.get("na_stronie", 50)
    if isinstance(na_stronie, bool) or na_stronie not in NA_STRONE:
        raise _zle("Liczba wierszy na stronie musi być jedną z: " + ", ".join(str(n) for n in NA_STRONE) + ".")
    try:
        okno = read_window(p, max_limit=MAKS_LIMIT_OKNA, max_end=MAKS_KONIEC_OKNA, default_limit=DOMYSLNY_LIMIT_OKNA)
        przed = read_before(p.get("before"))
    except PagingError as blad:
        raise _zle(str(blad)) from blad
    if okno is not None and ("strona" in p or "na_stronie" in p):
        raise _zle("Pola strona i na_stronie nie łączą się z polami limit i offset; użyj jednego sposobu.")
    return {"okres": okres, "od": od, "do": do, "usluga": usluga, "wynik": wynik, "konto": konto.strip(), "adres": adres.strip(),
            "sortuj": sortuj, "kierunek": kierunek, "strona": strona, "na_stronie": na_stronie, "okno": okno, "before": przed}


def _zakres_listy(w: dict[str, Any], teraz: float) -> tuple[float, float]:
    """Początek i koniec listy. `before` (chwila odniesienia z poprzedniej porcji) zastępuje „teraz”, więc nowe zdarzenia nie przesuwają porcji."""
    koniec = w["do"] if w["do"] is not None else teraz
    if w["before"] is not None:
        koniec = min(koniec, w["before"])
    if w["okno"] is not None:
        koniec = float(int(koniec))  # `before` ma dokładność do sekundy: kolejna porcja musi obejmować dokładnie ten sam przedział co poprzednia
    poczatek = w["od"] if w["od"] is not None else koniec - OKRESY_S[w["okres"]]
    return poczatek, koniec


# ---------- Odczyt dziennika systemd ----------

def _znacznik(czas: float) -> str:
    return datetime.fromtimestamp(czas, timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def _tekst_wpisu(wpis: dict[str, Any]) -> str:
    wiadomosc = wpis.get("MESSAGE", "")
    if isinstance(wiadomosc, list):
        return bytes(b for b in wiadomosc if isinstance(b, int) and 0 <= b < 256).decode("utf-8", errors="replace")
    return str(wiadomosc)


def _wpisy_dziennika(k: Kontekst, identyfikatory: tuple[str, ...], wzor: str, od: float, do: float, maks: int, zrodlo: dict[str, Any]) -> list[tuple[float, str]]:
    """Wiersze (czas, treść) dziennika danych identyfikatorów pasujące do wzorca, od najnowszych; `zrodlo` dostaje stan odczytu."""
    argv = ["journalctl", "--no-pager", "-q", "-o", "json", "-r", "-n", str(maks), "--output-fields=MESSAGE,SYSLOG_IDENTIFIER",
            "--since", _znacznik(od), "--until", _znacznik(do), "-g", wzor]
    for identyfikator in identyfikatory:
        argv += ["-t", identyfikator]
    try:
        kod, tekst = k.uruchom(argv, LIMIT_ODCZYTU_S)
    except BladZrodla as blad:
        zrodlo.update({"dostepne": False, "powod": str(blad)})
        return []
    if kod != 0 and (kod != 1 or tekst.strip()):
        zrodlo.update({"dostepne": False, "powod": "Nie udało się odczytać dziennika systemowego (journalctl)."})
        return []
    wynik: list[tuple[float, str]] = []
    for linia in tekst.splitlines():
        try:
            dane = json.loads(linia)
        except ValueError:
            continue
        mikro = dane.get("__REALTIME_TIMESTAMP") if isinstance(dane, dict) else None
        if isinstance(mikro, str) and mikro.isdigit():
            wynik.append((int(mikro) / 1e6, _tekst_wpisu(dane)))
    zrodlo["wpisow"] = len(wynik)
    zrodlo["obciete"] = len(wynik) >= maks
    return wynik


def _konto(tekst: str) -> str:
    """Nazwa konta z dziennika: bez przedrostka sshd, znaki niedrukowalne zamienione, najwyżej 64 znaki (nazwę podaje też atakujący)."""
    tekst = WZOR_PREFIKSU_KONTA.sub("", tekst.strip())
    return "".join(z if z.isprintable() else "?" for z in tekst)[:MAKS_DLUGOSC_KONTA]


def _adres(tekst: str | None) -> str | None:
    if not tekst:
        return None
    try:
        wynik = ipaddress.ip_address(tekst.strip().strip("[]"))
    except ValueError:
        return None
    if isinstance(wynik, ipaddress.IPv6Address) and wynik.ipv4_mapped is not None:
        return str(wynik.ipv4_mapped)
    return str(wynik)


def _zdarzenie(czas: float, usluga: str, konto: str, metoda: str, adres: str | None, wynik: str, powod: str | None, **dodatkowe: Any) -> dict[str, Any]:
    wpis: dict[str, Any] = {"czas": czas, "usluga": usluga, "konto": konto or "—", "metoda": metoda, "adres": adres, "wynik": wynik, "powod": powod, "rodzaj": "logowanie"}
    wpis.update(dodatkowe)
    return wpis


# ---------- Nazwy kont z nieudanych prób ----------

def ukryj_nazwy_kont(zdarzenia: list[dict[str, Any]]) -> None:
    """Nazwę konta z nieudanej próby SSH albo konsoli podaje atakujący (bywa tam hasło wpisane jako login), więc przechodzi przez maskowanie sekretów
    (`oczysc_tekst`, jak w asystencie), a nazwa, która nie wygląda na nazwę konta Linuksa albo została zamaskowana, jest zastąpiona opisem
    „(nieprawidłowa nazwa, N znaków)”. Zamaskowana pełna nazwa zostaje w `konto_pelne`; strona pokazuje ją dopiero po kliknięciu w szczegółach."""
    for z in zdarzenia:
        surowa = z["konto"]
        if z["wynik"] != "failed" or z["usluga"] not in KONTA_Z_ZEWNATRZ or surowa == "—":
            continue
        zamaskowana = oczysc_tekst(surowa, MAKS_DLUGOSC_KONTA)
        if zamaskowana == surowa and WZOR_NAZWY_KONTA.fullmatch(surowa):
            continue
        z["konto_pelne"] = zamaskowana
        z["konto"] = f"(nieprawidłowa nazwa, {liczba_z_nazwa(len(surowa), 'znak', 'znaki', 'znaków')})"


# ---------- SSH ----------

def zdarzenia_ssh(wiersze: list[tuple[float, str]]) -> list[dict[str, Any]]:
    """Zdarzenia SSH z wierszy dziennika. Jedna nieudana próba, którą sshd opisuje kilkoma wierszami (nieznane konto, limit prób, zamknięcie połączenia),
    jest jednym zdarzeniem: wiersze tego samego połączenia (adres i port) ustępują wierszowi „Failed …”, a między sobą — według rangi powodu."""
    udane: list[dict[str, Any]] = []
    nieudane: list[dict[str, Any]] = []
    slabe: list[dict[str, Any]] = []
    for czas, tekst in sorted(wiersze, key=lambda x: x[0]):
        akceptacja = WZOR_SSH_AKCEPTACJA.match(tekst)
        if akceptacja:
            udane.append(_zdarzenie(czas, "ssh", _konto(akceptacja["konto"]), METODY_SSH.get(akceptacja["metoda"], akceptacja["metoda"]), _adres(akceptacja["ip"]), "ok", None,
                                    port=int(akceptacja["port"]), klucz=(akceptacja["klucz"] or "")[:120] or None))
            continue
        odmowa = WZOR_SSH_ODMOWA.match(tekst)
        if odmowa:
            powod = "nieznane konto" if odmowa["nieznane"] else {"password": "błędne hasło", "publickey": "klucz odrzucony"}.get(odmowa["metoda"], "odmowa uwierzytelnienia")
            nieudane.append(_zdarzenie(czas, "ssh", _konto(odmowa["konto"]), METODY_SSH.get(odmowa["metoda"], odmowa["metoda"]), _adres(odmowa["ip"]), "failed", powod, port=int(odmowa["port"])))
            continue
        for wzor, powod in ((WZOR_SSH_NIEZNANE, "nieznane konto"), (WZOR_SSH_LIMIT_PROB, "przekroczony limit prób"), (WZOR_SSH_PRZERWANE, POWOD_ZAMKNIECIE)):
            slaby = wzor.match(tekst)
            if slaby:
                slabe.append(_zdarzenie(czas, "ssh", _konto(slaby["konto"]), "—", _adres(slaby["ip"]), "failed", powod, port=int(slaby["port"])))
                break
        else:
            zakazane = WZOR_SSH_ZAKAZANE.match(tekst)
            if zakazane:
                slabe.append(_zdarzenie(czas, "ssh", _konto(zakazane["konto"]), "—", _adres(zakazane["ip"]), "failed", "konto niedozwolone", port=None))
    zajete = {(z["adres"], z["port"]) for z in nieudane}
    grupy: dict[tuple[str | None, int | None], list[dict[str, Any]]] = {}
    wybrane: list[dict[str, Any]] = []
    for z in slabe:
        if (z["adres"], z["port"]) in zajete:
            continue
        grupa = grupy.setdefault((z["adres"], z["port"]), [])
        if grupa and z["czas"] - grupa[-1]["czas"] > OKNO_POLACZENIA_S:
            wybrane.append(min(grupa, key=lambda x: RANGA_SLABEJ_ODMOWY[x["powod"]]))
            grupa.clear()
        grupa.append(z)
    wybrane.extend(min(grupa, key=lambda x: RANGA_SLABEJ_ODMOWY[x["powod"]]) for grupa in grupy.values() if grupa)
    # „Konto niedozwolone” nie podaje portu; zamknięcie połączenia tego samego konta zaraz po nim to ta sama próba.
    niedozwolone = [z for z in wybrane if z["powod"] == "konto niedozwolone"]
    wybrane = [z for z in wybrane if not (z["powod"] == POWOD_ZAMKNIECIE and any(
        p["adres"] == z["adres"] and p["konto"] == z["konto"] and abs(p["czas"] - z["czas"]) <= OKNO_KONTA_NIEDOZWOLONEGO_S for p in niedozwolone))]
    return sorted([*udane, *nieudane, *wybrane], key=lambda z: z["czas"])


# ---------- sudo i su ----------

def _pola_sudo(reszta: str) -> dict[str, str]:
    pola: dict[str, str] = {}
    trafienia = list(WZOR_POLE_SUDO.finditer(reszta))
    for i, trafienie in enumerate(trafienia):
        poczatek = trafienie.end()
        if trafienie["nazwa"] == "COMMAND":
            pola["COMMAND"] = reszta[poczatek:].strip()
            break
        koniec = trafienia[i + 1].start() if i + 1 < len(trafienia) else len(reszta)
        pola[trafienie["nazwa"]] = reszta[poczatek:koniec].strip()
    return pola


def _program_polecenia(polecenie: str) -> str:
    """Nazwa programu z polecenia sudo (bez ścieżki i argumentów — argumenty mogą zawierać sekrety)."""
    pierwszy = polecenie.split(None, 1)[0] if polecenie.split() else ""
    return oczysc_tekst(os.path.basename(pierwszy) or pierwszy, 80)


def zdarzenia_sudo(wiersze: list[tuple[float, str]]) -> list[dict[str, Any]]:
    zdarzenia: list[dict[str, Any]] = []
    for czas, tekst in wiersze:
        dopasowanie = WZOR_SUDO.match(tekst)
        if not dopasowanie:
            continue
        pola = _pola_sudo(dopasowanie["reszta"])
        poczatek = dopasowanie["reszta"].split(";", 1)[0].strip()
        wynik, powod = "ok", None
        prob = WZOR_SUDO_PROB.match(poczatek)
        if prob:
            wynik, powod = "failed", f"błędne hasło ({prob['ile']} prób)"
        else:
            for fragment, opis in POWODY_SUDO:
                if poczatek.startswith(fragment):
                    wynik, powod = "failed", opis
                    break
        if wynik == "ok" and "COMMAND" not in pola:
            continue
        zdarzenia.append(_zdarzenie(czas, "sudo", _konto(dopasowanie["konto"]), "sudo", None, wynik, powod, cel=_konto(pola.get("USER", "")) or None,
                                    program=_program_polecenia(pola.get("COMMAND", "")) or None, terminal=pola.get("TTY") or None))
    return zdarzenia


def zdarzenia_su(wiersze: list[tuple[float, str]]) -> list[dict[str, Any]]:
    zdarzenia: list[dict[str, Any]] = []
    for czas, tekst in wiersze:
        for wzor, wynik, powod in ((WZOR_SU_ODMOWA, "failed", "błędne hasło"), (WZOR_SU_OK, "ok", None)):
            d = wzor.match(tekst)
            if d:
                zdarzenia.append(_zdarzenie(czas, "su", _konto(d["konto"] or d["konto2"] or ""), "su", None, wynik, powod,
                                            cel=_konto(d["cel"] or d["cel2"] or "") or None, terminal=d["tty"]))
                break
    return zdarzenia


# ---------- Konsola ----------

def zdarzenia_konsoli_dziennika(wiersze: list[tuple[float, str]]) -> list[dict[str, Any]]:
    zdarzenia: list[dict[str, Any]] = []
    for czas, tekst in wiersze:
        odmowa = WZOR_KONSOLA_ODMOWA.match(tekst)
        if odmowa:
            tty = (odmowa["tty"] or odmowa["tty2"] or "").removeprefix("/dev/")
            powod = oczysc_tekst(odmowa["powod"] or "", 80).rstrip(".") or "błędne hasło"
            zdarzenia.append(_zdarzenie(czas, "konsola", _konto(odmowa["konto"] or odmowa["konto2"] or ""), "hasło", None, "failed", powod, terminal=tty or None))
            continue
        akceptacja = WZOR_KONSOLA_OK.match(tekst)
        if akceptacja:
            zdarzenia.append(_zdarzenie(czas, "konsola", _konto(akceptacja["konto"] or akceptacja["konto2"] or ""), "hasło", None, "ok", None,
                                        terminal=(akceptacja["tty"] or "").removeprefix("/dev/") or None))
    return zdarzenia


def _tekst_stalej(surowe: bytes) -> str:
    return surowe.split(b"\0", 1)[0].decode("utf-8", errors="replace")


def zdarzenia_utmp(sciezka: Path, nieudane: bool, od: float, do: float) -> list[dict[str, Any]]:
    """Logowania do konsoli z pliku `wtmp` (udane) albo `btmp` (nieudane): wyłącznie terminale `tty*` i `console`; sesje SSH opisuje dziennik systemd."""
    try:
        if sciezka.stat().st_size > MAKS_ROZMIAR_WTMP_B:
            return []
        dane = sciezka.read_bytes()
    except OSError:
        return []
    zdarzenia: list[dict[str, Any]] = []
    for przesuniecie in range(0, len(dane) - RAMKA_UTMP.size + 1, RAMKA_UTMP.size):
        typ, _pid, linia, _id, uzytkownik, host, _term, _wyj, _sesja, sek, _mikro, adres_surowy, _reszta = RAMKA_UTMP.unpack_from(dane, przesuniecie)
        if (typ not in TYPY_UTMP_NIEUDANE if nieudane else typ != TYP_UTMP_UDANE) or not od <= sek <= do:
            continue
        tty = _tekst_stalej(linia)
        konto = _konto(_tekst_stalej(uzytkownik))
        if not (tty.startswith("tty") or tty == "console") or not konto or konto in ("LOGIN", "reboot", "runlevel", "shutdown"):
            continue
        adres = _adres(_tekst_stalej(host))
        if adres is None and any(adres_surowy[:4]) and not any(adres_surowy[4:]):
            adres = str(ipaddress.IPv4Address(adres_surowy[:4]))
        zdarzenia.append(_zdarzenie(float(sek), "konsola", konto, "hasło", adres, "failed" if nieudane else "ok", "błędne hasło" if nieudane else None, terminal=tty,
                                    zrodlo_wpisu="btmp" if nieudane else "wtmp"))
    return zdarzenia


def polacz_konsole(zdarzenia: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Wpis z `wtmp`/`btmp` i wiersz dziennika opisujące to samo logowanie (to samo konto i wynik w ciągu kilku sekund) są jednym zdarzeniem."""
    wynik: list[dict[str, Any]] = []
    kubelki: dict[tuple[str, str], list[dict[str, Any]]] = {}
    # Wiersze dziennika mają pierwszeństwo przed wpisami plików (dziennik niesie powód, plik — terminal i adres); z odrzuconego duplikatu zostaje to, czego brakuje.
    for z in sorted(zdarzenia, key=lambda x: (x.get("zrodlo_wpisu") is not None, x["czas"])):
        kubelek = kubelki.setdefault((z["konto"], z["wynik"]), [])
        zachowane = next((p for p in kubelek if abs(p["czas"] - z["czas"]) <= OKNO_TEGO_SAMEGO_LOGOWANIA_S), None)
        if zachowane is None:
            kubelek.append(z)
            wynik.append(z)
            continue
        for pole in ("terminal", "adres"):
            if zachowane.get(pole) is None and z.get(pole) is not None:
                zachowane[pole] = z[pole]
    return sorted(wynik, key=lambda x: x["czas"])


# ---------- Diagnostic ----------

def _pola_wpisu(tekst: str) -> dict[str, str]:
    wynik: dict[str, str] = {}
    for nazwa, wartosc in WZOR_PAR.findall(tekst):
        if wartosc.startswith('"'):
            try:
                wartosc = json.loads(wartosc)
            except ValueError:
                wartosc = wartosc.strip('"')
        wynik[nazwa] = wartosc
    return wynik


def _metoda_logowania_diagnostic(komunikat: str) -> str:
    male = komunikat.lower()
    if "kluczem dostępu" in male:
        return "klucz dostępu"
    if "kodem z e-maila" in male:
        return "kod z e-maila"
    return "hasło"


def zdarzenia_diagnostic(wiersze: list[tuple[float, str]]) -> list[dict[str, Any]]:
    """Zdarzenia logowania i profilu właściciela strony; `rodzaj` odróżnia próby logowania (liczone w podsumowaniu) od zmian w profilu."""
    zdarzenia: list[dict[str, Any]] = []
    for czas, tekst in wiersze:
        pola = _pola_wpisu(tekst)
        nazwa = pola.get("zdarzenie")
        if nazwa not in ZDARZENIA_DIAGNOSTIC:
            continue
        wynik_zrodla = pola.get("wynik", "")
        komunikat = oczysc_tekst(pola.get("komunikat", ""), MAKS_DLUGOSC_TEKSTU)
        if wynik_zrodla.startswith("odmowa:"):
            kod = wynik_zrodla.removeprefix("odmowa:")
            wynik, powod = "failed", POWODY_ODMOWY_DIAGNOSTIC.get(kod, komunikat.rstrip(".") or kod)
        elif wynik_zrodla in ("ok", "usuniete"):
            wynik, powod = "ok", None
        else:
            wynik, powod = "info", komunikat.rstrip(".") or wynik_zrodla
        if nazwa == "logowanie":
            metoda = _metoda_logowania_diagnostic(komunikat) if wynik == "ok" else "hasło"
            if wynik_zrodla == "haslo-ok":
                powod = "hasło poprawne, czeka na drugi krok"
        else:
            metoda = NAZWY_ZDARZEN_DIAGNOSTIC[nazwa]
        zdarzenia.append(_zdarzenie(czas, "diagnostic", KONTO_WLASCICIELA, metoda, _adres(pola.get("zrodlo")), wynik, powod,
                                    rodzaj="logowanie" if nazwa == "logowanie" else "profil", zdarzenie=nazwa, opis=komunikat or None))
    return zdarzenia


# ---------- Zbieranie ----------

def _zbierz(k: Kontekst, od_zbierania: float, od_polecen: float) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Zdarzenia wszystkich źródeł od podanych chwil do teraz oraz stan odczytu każdego źródła."""
    teraz = k.teraz_unix()
    zrodla: dict[str, dict[str, Any]] = {u: {"dostepne": True, "powod": None, "wpisow": 0, "obciete": False} for u in USLUGI}
    ssh = _wpisy_dziennika(k, ("sshd", "sshd-session", "sshd-auth"), WZOR_SSH_GREP, od_zbierania, teraz, MAKS_WPISOW_SSH, zrodla["ssh"])
    sudo = _wpisy_dziennika(k, ("sudo",), WZOR_SUDO_GREP, od_polecen, teraz, MAKS_WPISOW_SUDO, zrodla["sudo"])
    su = _wpisy_dziennika(k, ("su", "su-l"), WZOR_SU_GREP, od_polecen, teraz, MAKS_WPISOW_INNYCH, zrodla["su"])
    konsola = _wpisy_dziennika(k, ("login",), WZOR_KONSOLA_GREP, od_zbierania, teraz, MAKS_WPISOW_INNYCH, zrodla["konsola"])
    diagnostic = _wpisy_dziennika(k, ("danaco-diagnostic",), WZOR_GREP_DIAGNOSTIC, od_zbierania, teraz, MAKS_WPISOW_INNYCH, zrodla["diagnostic"])
    katalog = k.korzen / "var" / "log"
    pliki = [*zdarzenia_utmp(katalog / "wtmp", False, od_zbierania, teraz), *zdarzenia_utmp(katalog / "btmp", True, od_zbierania, teraz)]
    zdarzenia = [*zdarzenia_ssh(ssh), *zdarzenia_sudo(sudo), *zdarzenia_su(su), *polacz_konsole([*zdarzenia_konsoli_dziennika(konsola), *pliki]), *zdarzenia_diagnostic(diagnostic)]
    obciete = [u for u in USLUGI if zrodla[u].get("obciete")]
    if len(zdarzenia) > MAKS_ZDARZEN:
        zdarzenia = sorted(zdarzenia, key=lambda z: z["czas"], reverse=True)[:MAKS_ZDARZEN]
        obciete.append("razem")
    ukryj_nazwy_kont(zdarzenia)
    for z in zdarzenia:
        z["serwer"] = k.ustawienia.serwer
        z["id"] = hashlib.sha1(f"{z['usluga']}|{z['czas']:.3f}|{z['konto']}|{z['metoda']}|{z['adres']}|{z['wynik']}|{z.get('port')}|{z.get('zdarzenie')}|{z.get('program')}".encode()).hexdigest()[:12]
    return zdarzenia, {"zrodla": zrodla, "obciete": obciete}


def _zdarzenia_z_pamieci(k: Kontekst, od_listy: float) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Zdarzenia z krótkiej pamięci podręcznej: kolejne strony i zmiany filtrów w obrębie zwykłych okresów nie czytają dziennika od nowa."""
    teraz = k.teraz_unix()
    od_zbierania = min(od_listy, teraz - OKNO_NOWYCH_ADRESOW_S)
    od_polecen = min(od_listy, teraz - OKNO_PODSUMOWANIA_S)
    klucz = f"{k.ustawienia.serwer}|{'standard' if od_listy >= teraz - OKNO_NOWYCH_ADRESOW_S else int(od_listy // 3600)}"
    with _BLOKADA_PAMIECI:
        wpis = _PAMIEC.get(klucz)
        if wpis is not None and 0 <= teraz - wpis[0] < PAMIEC_PODRECZNA_S:
            return wpis[1], wpis[2]
    zdarzenia, stan = _zbierz(k, od_zbierania, od_polecen)
    with _BLOKADA_PAMIECI:
        _PAMIEC.clear()
        _PAMIEC[klucz] = (teraz, zdarzenia, stan)
    return zdarzenia, stan


# ---------- Blokady adresów (tylko odczyt) ----------

def _blokady_fail2ban(k: Kontekst) -> dict[str, Any]:
    stan = fail2ban.odczytaj(k)
    if not stan["dostepny"]:
        return {"dostepne": False, "powod": stan["powod"], "adresy": {}}
    adresy: dict[str, list[str]] = {}
    for wiezienie in stan["wiezienia"]:
        for adres in wiezienie["zablokowane"]:
            adresy.setdefault(adres, []).append(wiezienie["nazwa"])
    return {"dostepne": True, "powod": None, "adresy": adresy}


def _blokady_zapory(k: Kontekst) -> dict[str, Any]:
    """Sieci, z których zapora UFW odrzuca cały ruch (reguła DENY/REJECT bez portu dla każdego celu); odczyt `ufw status numbered` jak w obszarze Zapora."""
    try:
        kod, tekst = poza_sandbox.uruchom(k, ["ufw", "status", "numbered"], LIMIT_BLOKAD_S)
    except BladZrodla as blad:
        return {"dostepne": False, "powod": str(blad), "sieci": []}
    if kod != 0:
        return {"dostepne": False, "powod": f"Nie udało się odczytać reguł zapory: {poza_sandbox.ostatni_wiersz(tekst)}", "sieci": []}
    sieci = []
    for regula in zapora.rozbierz_status(tekst)["reguly"]:
        siec = ochrona_adresow.siec(regula["zrodlo"])
        if siec is not None and regula["dzialanie"] in zapora.BLOKUJACE and regula["port"] is None and regula["cel"] == "Anywhere":
            sieci.append(siec)
    return {"dostepne": True, "powod": None, "sieci": sieci}


def odczytaj_blokady(k: Kontekst) -> dict[str, Any]:
    """Stan blokad Fail2ban i zapory (pamięć podręczna 45 s); błąd jednego źródła nie przerywa drugiego."""
    teraz = k.teraz_unix()
    with _BLOKADA_PAMIECI:
        wpis = _PAMIEC_BLOKAD.get(k.ustawienia.serwer)
        if wpis is not None and 0 <= teraz - wpis[0] < PAMIEC_PODRECZNA_S:
            return wpis[1]
    wynik = {"fail2ban": _blokady_fail2ban(k), "zapora": _blokady_zapory(k)}
    with _BLOKADA_PAMIECI:
        _PAMIEC_BLOKAD[k.ustawienia.serwer] = (teraz, wynik)
    return wynik


def oznacz_blokady(wpisy: list[dict[str, Any]], blokady: dict[str, Any]) -> None:
    """Dopisuje do każdego adresu `zablokowany` ({fail2ban: [więzienia], zapora: tak/nie}) albo None, gdy żadne źródło go nie blokuje."""
    for wpis in wpisy:
        adres = ipaddress.ip_address(wpis["adres"])
        wiezienia = blokady["fail2ban"]["adresy"].get(wpis["adres"], [])
        zapora_blokuje = any(adres.version == s.version and adres in s for s in blokady["zapora"]["sieci"])
        wpis["zablokowany"] = {"fail2ban": wiezienia, "zapora": zapora_blokuje} if wiezienia or zapora_blokuje else None


def opis_blokad(blokady: dict[str, Any] | None) -> dict[str, Any]:
    if blokady is None:
        return {"sprawdzone": False}
    return {"sprawdzone": True, **{nazwa: {"dostepne": blokady[nazwa]["dostepne"], "powod": blokady[nazwa]["powod"]} for nazwa in ("fail2ban", "zapora")}}


def wyczysc_pamiec() -> None:
    """Usuwa pamięć podręczną zdarzeń i blokad oraz czytniki lokalizacji (testy, zmiana baz)."""
    with _BLOKADA_PAMIECI:
        _PAMIEC.clear()
        _PAMIEC_BLOKAD.clear()
    with _BLOKADA_GEO:
        _GEO.clear()


def _adresy_wlasne(k: Kontekst) -> tuple[SiecWlasna, set[str]]:
    wlasna = SiecWlasna.z_ustawien(k.ustawienia.odwiedziny.adresy_wewnetrzne)
    granica = k.teraz_unix() - OKNO_NOWYCH_ADRESOW_S
    return wlasna, {adres for adres, czasy in adresy_wlasciciela.wczytaj(k.ustawienia.katalog_odwiedzin).items() if czasy and czasy[-1] >= granica}


def _geo(k: Kontekst) -> Any | None:
    """Czytnik baz lokalizacji Odwiedzin (te same pliki `geo/` obok danych odwiedzin); None, gdy lokalizacja jest wyłączona albo baz nie ma."""
    if not k.ustawienia.odwiedziny.geolokalizacja:
        return None
    katalog = k.ustawienia.katalog_odwiedzin / "geo"
    with _BLOKADA_GEO:
        czytnik = _GEO.get(str(katalog))
        if czytnik is None:
            from .geolocation import Geolokalizacja
            czytnik = _GEO[str(katalog)] = Geolokalizacja(katalog)
        else:
            czytnik.otworz()
    return czytnik if czytnik.dostepna else None


def opis_adresu(adres: str | None, wlasna: SiecWlasna, wlasciciel: set[str], geo: Any | None) -> dict[str, Any]:
    """Typ adresu i lokalizacja: `wewnetrzny` (sieć prywatna, tunel, adresy serwerów), `wlasciciel` (adres logowania właściciela) albo `zewnetrzny`."""
    pusty: dict[str, Any] = {"typ": None, "wlasny": False, "kraj": "", "kraj_nazwa": "", "miasto": "", "firma": "", "asn": None}
    if not adres:
        return pusty
    typ = "wewnetrzny" if wlasna.zawiera(adres) else ("wlasciciel" if adres in wlasciciel else "zewnetrzny")
    wynik = {**pusty, "typ": typ, "wlasny": typ != "zewnetrzny"}
    if typ == "zewnetrzny" and geo is not None:
        miejsce = geo.szukaj(adres)
        if miejsce is not None:
            wynik.update({"kraj": miejsce.kraj, "kraj_nazwa": nazwa_kraju(miejsce.kraj) if miejsce.kraj else "", "miasto": nazwa_miasta(miejsce.miasto) if miejsce.miasto else "",
                          "firma": miejsce.firma, "asn": miejsce.asn})
    return wynik


# ---------- Podsumowanie i lista ----------

def _liczniki(zdarzenia: list[dict[str, Any]], od: float, uslugi: tuple[str, ...]) -> dict[str, int]:
    licznik = Counter(z["wynik"] for z in zdarzenia if z["czas"] >= od and z["usluga"] in uslugi and z["rodzaj"] == "logowanie" and z["wynik"] in ("ok", "failed"))
    return {"ok": licznik["ok"], "failed": licznik["failed"]}


def _zrodla_nieudanych(zdarzenia: list[dict[str, Any]], teraz: float, wlasna: SiecWlasna, wlasciciel: set[str], geo: Any | None) -> list[dict[str, Any]]:
    od24, od7 = teraz - DOBA_S, teraz - OKNO_PODSUMOWANIA_S
    zbiorczo: dict[str, dict[str, Any]] = {}
    for z in zdarzenia:
        if z["wynik"] != "failed" or z["rodzaj"] != "logowanie" or not z["adres"] or z["czas"] < od7:
            continue
        wpis = zbiorczo.setdefault(z["adres"], {"nieudane_24h": 0, "nieudane_7d": 0, "udane_7d": 0, "ostatnia": 0.0, "konta": Counter()})
        wpis["nieudane_7d"] += 1
        wpis["nieudane_24h"] += 1 if z["czas"] >= od24 else 0
        wpis["ostatnia"] = max(wpis["ostatnia"], z["czas"])
        wpis["konta"][z["konto"]] += 1
    for z in zdarzenia:
        if z["wynik"] == "ok" and z["rodzaj"] == "logowanie" and z["adres"] in zbiorczo and z["czas"] >= od7:
            zbiorczo[z["adres"]]["udane_7d"] += 1
    wynik = []
    for adres, wpis in sorted(zbiorczo.items(), key=lambda x: (x[1]["nieudane_7d"], x[1]["nieudane_24h"], x[1]["ostatnia"]), reverse=True):
        opis = opis_adresu(adres, wlasna, wlasciciel, geo)
        if opis["wlasny"]:
            continue
        wynik.append({**opis, "adres": adres, "nieudane_24h": wpis["nieudane_24h"], "nieudane_7d": wpis["nieudane_7d"], "udane_7d": wpis["udane_7d"],
                      "ostatnia": iso(wpis["ostatnia"]), "konta": [konto for konto, _ in wpis["konta"].most_common(MAKS_KONT_ADRESU)]})
        if len(wynik) >= MAKS_ZRODEL_NIEUDANYCH:
            break
    return wynik


def _nowe_adresy(zdarzenia: list[dict[str, Any]], teraz: float, wlasna: SiecWlasna, wlasciciel: set[str], geo: Any | None) -> tuple[list[dict[str, Any]], int]:
    """Adresy, które w ostatniej dobie pojawiły się w logowaniach po raz pierwszy w oknie 30 dni; z udanym logowaniem najpierw."""
    od24, od30 = teraz - DOBA_S, teraz - OKNO_NOWYCH_ADRESOW_S
    zdarzenia_adresu: dict[str, list[dict[str, Any]]] = {}
    for z in zdarzenia:
        if z["adres"] and z["rodzaj"] == "logowanie" and z["czas"] >= od30 and z["usluga"] in GRUPA_DOSTEPU:
            zdarzenia_adresu.setdefault(z["adres"], []).append(z)
    nowe = []
    for adres, lista in zdarzenia_adresu.items():
        pierwsze = min(z["czas"] for z in lista)
        if pierwsze < od24:
            continue
        opis = opis_adresu(adres, wlasna, wlasciciel, geo)
        if opis["wlasny"]:
            continue
        nowe.append({**opis, "adres": adres, "pierwsze": iso(pierwsze), "ok": sum(1 for z in lista if z["wynik"] == "ok"), "failed": sum(1 for z in lista if z["wynik"] == "failed"),
                     "uslugi": sorted({z["usluga"] for z in lista}), "konta": sorted({z["konto"] for z in lista})[:MAKS_KONT_ADRESU]})
    nowe.sort(key=lambda n: (n["ok"] > 0, n["failed"], n["pierwsze"]), reverse=True)
    return nowe[:MAKS_NOWYCH_ADRESOW], len(nowe)


def podsumowanie(zdarzenia: list[dict[str, Any]], teraz: float, wlasna: SiecWlasna, wlasciciel: set[str], geo: Any | None) -> dict[str, Any]:
    od24, od7 = teraz - DOBA_S, teraz - OKNO_PODSUMOWANIA_S
    uslugi = []
    for usluga in USLUGI:
        c24, c7 = _liczniki(zdarzenia, od24, (usluga,)), _liczniki(zdarzenia, od7, (usluga,))
        uslugi.append({"usluga": usluga, "nazwa": NAZWY_USLUG[usluga], "grupa": "dostep" if usluga in GRUPA_DOSTEPU else "uprawnienia",
                       "ok_24h": c24["ok"], "failed_24h": c24["failed"], "ok_7d": c7["ok"], "failed_7d": c7["failed"]})
    nowe, ile_nowych = _nowe_adresy(zdarzenia, teraz, wlasna, wlasciciel, geo)
    najstarszy = min((z["czas"] for z in zdarzenia if z["usluga"] in GRUPA_DOSTEPU), default=None)
    return {
        "logowania": {"24h": _liczniki(zdarzenia, od24, GRUPA_DOSTEPU), "7d": _liczniki(zdarzenia, od7, GRUPA_DOSTEPU)},
        "uprawnienia": {"24h": _liczniki(zdarzenia, od24, ("sudo", "su")), "7d": _liczniki(zdarzenia, od7, ("sudo", "su"))},
        "uslugi": uslugi, "zrodla_nieudanych": _zrodla_nieudanych(zdarzenia, teraz, wlasna, wlasciciel, geo),
        "nowe_adresy": nowe, "nowe_adresy_razem": ile_nowych, "porownanie_adresow": {"dni": OKNO_NOWYCH_ADRESOW_S // DOBA_S, "najstarszy_wpis": iso(najstarszy)},
    }


def _pasuje_adres(adres: str | None, filtr: str) -> bool:
    if not filtr:
        return True
    if not adres:
        return False
    if "/" in filtr:
        try:
            return ipaddress.ip_address(adres) in ipaddress.ip_network(filtr.strip("[]"), strict=False)
        except ValueError:
            return False
    return filtr.lower() in adres.lower()


def _klucz_adresu(adres: str) -> tuple[int, int]:
    try:
        a = ipaddress.ip_address(adres)
    except ValueError:
        return (0, 0)
    return (a.version, int(a))


def filtruj(zdarzenia: list[dict[str, Any]], w: dict[str, Any], od: float, do: float) -> list[dict[str, Any]]:
    uslugi = GRUPA_DOSTEPU if w["usluga"] == "dostep" else ((w["usluga"],) if w["usluga"] else USLUGI)
    konto = w["konto"].lower()
    wynik = [
        z for z in zdarzenia
        if od <= z["czas"] <= do and z["usluga"] in uslugi and (not w["wynik"] or z["wynik"] == w["wynik"])
        and (not konto or konto in z["konto"].lower()) and _pasuje_adres(z["adres"], w["adres"])
    ]
    malejaco = w["kierunek"] == "malejaco"
    pole = w["sortuj"]
    klucz: Callable[[dict[str, Any]], Any]
    if pole == "czas":
        return sorted(wynik, key=lambda z: z["czas"], reverse=malejaco)
    if pole == "adres":
        # Zdarzenia bez adresu (sudo, su, konsola) stoją na końcu w obu kierunkach.
        z_adresem = sorted((z for z in wynik if z["adres"]), key=lambda z: (_klucz_adresu(z["adres"]), z["czas"]), reverse=malejaco)
        return z_adresem + sorted((z for z in wynik if not z["adres"]), key=lambda z: z["czas"], reverse=malejaco)
    klucz = lambda z: (str(z.get(pole) or "").lower(), z["czas"])  # noqa: E731
    return sorted(wynik, key=klucz, reverse=malejaco)


def wiersz_listy(z: dict[str, Any], wlasna: SiecWlasna, wlasciciel: set[str], geo: Any | None) -> dict[str, Any]:
    opis = opis_adresu(z["adres"], wlasna, wlasciciel, geo)
    wynik = {
        "id": z["id"], "czas": iso(z["czas"]), "serwer": z["serwer"], "usluga": z["usluga"], "usluga_nazwa": NAZWY_USLUG[z["usluga"]], "konto": z["konto"], "metoda": z["metoda"],
        "adres": z["adres"], "wynik": z["wynik"], "powod": z["powod"], "rodzaj": z["rodzaj"], "adres_typ": opis["typ"], "adres_wlasny": opis["wlasny"],
        "kraj": opis["kraj"], "kraj_nazwa": opis["kraj_nazwa"], "miasto": opis["miasto"], "firma": opis["firma"], "asn": opis["asn"],
    }
    for pole in ("cel", "program", "terminal", "port", "klucz", "zdarzenie", "opis", "zrodlo_wpisu", "konto_pelne"):
        if z.get(pole) is not None:
            wynik[pole] = z[pole]
    return wynik


def odczytaj(k: Kontekst, parametry: dict[str, Any] | None) -> dict[str, Any]:
    w = waliduj_parametry(parametry)
    teraz = k.teraz_unix()
    od, do = _zakres_listy(w, teraz)
    zdarzenia, stan = _zdarzenia_z_pamieci(k, od)
    wlasna, wlasciciel = _adresy_wlasne(k)
    geo = _geo(k)
    wybrane = filtruj(zdarzenia, w, od, do)
    razem = len(wybrane)
    if w["okno"] is not None:
        rozmiar, poczatek = w["okno"]
        lista = {"total": razem, "razem": razem, "offset": poczatek, "limit": rozmiar, "has_more": poczatek + rozmiar < razem, "before": iso(do)}
    else:
        rozmiar = w["na_stronie"]
        stron = max(1, -(-razem // rozmiar))
        strona = min(w["strona"], stron)
        poczatek = (strona - 1) * rozmiar
        lista = {"razem": razem, "strona": strona, "na_stronie": rozmiar, "stron": stron, "total": razem, "offset": poczatek, "limit": rozmiar,
                 "has_more": poczatek + rozmiar < razem, "before": iso(do)}
    lista["wiersze"] = [wiersz_listy(z, wlasna, wlasciciel, geo) for z in wybrane[poczatek:poczatek + rozmiar]]
    ostrzezenia: list[str] = []
    if not zdarzenia and os.geteuid() != 0:
        ostrzezenia.append("Dziennik systemowy może być odczytany tylko częściowo: usługa nie działa z uprawnieniami administratora.")
    if stan["obciete"]:
        ostrzezenia.append("Odczyt został skrócony do najnowszych wpisów: " + ", ".join(NAZWY_USLUG.get(u, u) for u in stan["obciete"]) + ".")
    if geo is None and k.ustawienia.odwiedziny.geolokalizacja:
        ostrzezenia.append("Brak baz lokalizacji adresów (używają ich też Odwiedziny), więc kraje nie są pokazane.")
    podsum = podsumowanie(zdarzenia, teraz, wlasna, wlasciciel, geo)
    kandydaci = [*podsum["zrodla_nieudanych"], *podsum["nowe_adresy"]]
    blokady = odczytaj_blokady(k) if kandydaci else None
    if blokady is not None:
        oznacz_blokady(kandydaci, blokady)
    return {
        "serwer": k.ustawienia.serwer, "pobrano": iso(teraz), "zakres": {"od": iso(od), "do": iso(do), "okres": w["okres"]},
        "filtr": {pole: w[pole] for pole in ("usluga", "wynik", "konto", "adres", "sortuj", "kierunek")}, "blokady": opis_blokad(blokady),
        "zrodla": [{"usluga": u, "nazwa": NAZWY_USLUG[u], **stan["zrodla"][u]} for u in USLUGI], "podsumowanie": podsum,
        "lista": lista,
        "lokalizacja": {"dostepna": geo is not None, "podpis": "IP geolocation by DB-IP" if geo is not None else None, "adres": "https://db-ip.com" if geo is not None else None},
        "ostrzezenia": ostrzezenia,
    }
