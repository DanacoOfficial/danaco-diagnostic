"""Witryny Caddy: lista z plików konfiguracji, daty ważności certyfikatów i przeładowanie bramy.

Ważność certyfikatu odczytuje się z handshake TLS z lokalną bramą (SNI witryny), więc to jest certyfikat, który Caddy
faktycznie podaje klientom. Przeładowanie poprzedza `caddy validate` na koncie usługi Caddy, nie roota.
"""

import glob
import ipaddress
import re
import socket
import ssl
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import jednostki, zarzadzanie_uslugami
from .dziennik import dziennik
from .kontekst import BladZrodla, Kontekst, iso, niedostepne
from .opis_akcji import OpisAkcji
from .ustawienia import Ustawienia
from .uwierzytelnianie import BladAkcji

PRZELADUJ = "przeladuj-caddy"
AKCJE = (PRZELADUJ,)
JEDNOSTKI_CADDY = ("danaco-caddy.service", "caddy.service")
WLASCIWOSCI_CADDY = ("Id", "LoadState", "ActiveState", "SubState", "User", "ExecStart")
WZORCE_KONFIGURACJI = ("etc/caddy/Caddyfile", "etc/caddy/witryny/*.caddy")
ADRES_BRAMY = ("127.0.0.1", 443)
LIMIT_HANDSHAKE_S = 2.0
LIMIT_PRZELADOWANIA_S = 40.0
PROG_OSTRZEZENIA_DNI = 14
ODSWIEZANIE_PODSUMOWANIA_S = 900.0
MAKS_ROWNOLEGLYCH = 8
MAKS_WYGASAJACYCH_W_STANIE = 10
OID_NAZWA_POSPOLITA = b"\x55\x04\x03"
OID_ORGANIZACJA = b"\x55\x04\x0a"
DYREKTYWY_GLOBALNE = ("import",)
WZOR_ADRESU_LOKALNEGO = re.compile(r"^(localhost|.*\.local)$")
RODZAJE_CELU = (("reverse_proxy", "proxy"), ("file_server", "pliki"), ("respond", "odpowiedz"), ("redir", "przekierowanie"))


def _tlv(dane: bytes, poz: int) -> tuple[int, int, int]:
    znacznik, bajt = dane[poz], dane[poz + 1]
    if bajt & 0x80:
        n = bajt & 0x7F
        return znacznik, poz + 2 + n, poz + 2 + n + int.from_bytes(dane[poz + 2:poz + 2 + n], "big")
    return znacznik, poz + 2, poz + 2 + bajt


def _dzieci(dane: bytes, poczatek: int, koniec: int) -> list[tuple[int, int, int]]:
    wynik, poz = [], poczatek
    while poz < koniec:
        znacznik, start, stop = _tlv(dane, poz)
        wynik.append((znacznik, start, stop))
        poz = stop
    return wynik


def _czas_der(dane: bytes, element: tuple[int, int, int]) -> float:
    znacznik, start, stop = element
    tekst = dane[start:stop].decode("ascii")
    if znacznik == 0x17:
        rok = int(tekst[:2])
        tekst = ("20" if rok < 50 else "19") + tekst
    return datetime.strptime(tekst[:14], "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc).timestamp()


def _atrybut_nazwy(dane: bytes, nazwa: tuple[int, int, int], oid: bytes) -> str | None:
    for _, s_zbior, k_zbior in _dzieci(dane, nazwa[1], nazwa[2]):
        for _, s_para, k_para in _dzieci(dane, s_zbior, k_zbior):
            elementy = _dzieci(dane, s_para, k_para)
            if len(elementy) == 2 and dane[elementy[0][1]:elementy[0][2]] == oid:
                return dane[elementy[1][1]:elementy[1][2]].decode("utf-8", errors="replace")
    return None


def odczytaj_certyfikat_der(der: bytes) -> dict[str, Any]:
    """Termin ważności i wystawca z certyfikatu X.509 w DER (biblioteka standardowa nie udostępnia ich bez weryfikacji łańcucha)."""
    _, start, stop = _tlv(der, 0)
    tbs = _dzieci(der, start, stop)[0]
    pola = _dzieci(der, tbs[1], tbs[2])
    if pola and pola[0][0] == 0xA0:
        pola = pola[1:]
    wystawca, waznosc = pola[2], pola[3]
    od, do = _dzieci(der, waznosc[1], waznosc[2])[:2]
    return {
        "wazny_od": _czas_der(der, od), "wazny_do": _czas_der(der, do),
        "wystawca": _atrybut_nazwy(der, wystawca, OID_NAZWA_POSPOLITA) or _atrybut_nazwy(der, wystawca, OID_ORGANIZACJA),
    }


def _handshake(host: str) -> bytes:
    kontekst = ssl.create_default_context()
    kontekst.check_hostname = False
    kontekst.verify_mode = ssl.CERT_NONE
    with socket.create_connection(ADRES_BRAMY, timeout=LIMIT_HANDSHAKE_S) as gniazdo, kontekst.wrap_socket(gniazdo, server_hostname=host) as tls:
        der = tls.getpeercert(binary_form=True)
    if not der:
        raise OSError("brama nie podała certyfikatu")
    return der


def _stan_waznosci(dni: int) -> str:
    if dni < 0:
        return "krytyczne"
    return "uwaga" if dni < PROG_OSTRZEZENIA_DNI else "ok"


def sprawdz_certyfikat(host: str, teraz: float) -> dict[str, Any]:
    try:
        dane = odczytaj_certyfikat_der(_handshake(host))
    except (OSError, ssl.SSLError, ValueError, IndexError, UnicodeDecodeError) as blad:
        return {"host": host, "stan": "blad", "komunikat": f"Brama nie podała certyfikatu ({type(blad).__name__}).", "wazny_do": None, "dni": None, "wystawca": None}
    dni = int((dane["wazny_do"] - teraz) // 86400)
    return {"host": host, "stan": _stan_waznosci(dni), "komunikat": None, "wazny_do": iso(dane["wazny_do"]), "dni": dni, "wystawca": dane["wystawca"]}


def _host_z_tls(adres: str) -> str | None:
    """Nazwa hosta, dla którego Caddy obsługuje TLS; adresy `http://`, nietypowe porty, IP i wildcardy nie mają kontroli certyfikatu."""
    if adres.startswith("http://") or not adres:
        return None
    host = adres.removeprefix("https://")
    host, _, port = host.partition(":")
    if (port and port != "443") or not host or "*" in host or WZOR_ADRESU_LOKALNEGO.match(host) or host.startswith(("{", "(", "@", "/")):
        return None
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return host.lower()
    return None


def _adresy_bloku(naglowek: str) -> list[str]:
    return [a for a in re.split(r"[,\s]+", naglowek.strip()) if a and not a.startswith("(")]


def _cel_bloku(tresc: str) -> tuple[str, str | None]:
    for slowo, rodzaj in RODZAJE_CELU:
        dopasowanie = re.search(rf"^\s*{slowo}\b(.*)$", tresc, re.MULTILINE)
        if dopasowanie:
            tokeny = [t for t in dopasowanie.group(1).split() if not t.startswith(("/", "@", "{", "*"))]
            return rodzaj, tokeny[0] if tokeny and rodzaj == "proxy" else None
    return "inne", None


def wczytaj_witryny(k: Kontekst) -> list[dict[str, Any]]:
    witryny: list[dict[str, Any]] = []
    for wzorzec in WZORCE_KONFIGURACJI:
        for plik in sorted(glob.glob(str(k.korzen / wzorzec))):
            try:
                tekst = Path(plik).read_text(encoding="utf-8")
            except OSError as blad:
                dziennik.blad_zrodla("caddy-konfiguracja", blad)
                continue
            for naglowek, tresc in zarzadzanie_uslugami._bloki_caddy(tekst):
                adresy = _adresy_bloku(naglowek)
                if not adresy or adresy[0] in DYREKTYWY_GLOBALNE:
                    continue
                rodzaj, cel = _cel_bloku(tresc)
                hosty = sorted({h for a in adresy if (h := _host_z_tls(a))})
                witryny.append({"adresy": adresy, "plik": plik.rsplit("/", 1)[-1], "rodzaj": rodzaj, "cel": cel, "hosty_tls": hosty})
    return witryny


def sprawdz_certyfikaty(hosty: list[str], teraz: float) -> dict[str, dict[str, Any]]:
    if not hosty:
        return {}
    with ThreadPoolExecutor(max_workers=min(MAKS_ROWNOLEGLYCH, len(hosty))) as pula:
        return dict(zip(hosty, pula.map(lambda h: sprawdz_certyfikat(h, teraz), hosty), strict=True))


def odczytaj(k: Kontekst, _: dict[str, Any] | None = None) -> dict[str, Any]:
    witryny = wczytaj_witryny(k)
    certyfikaty = sprawdz_certyfikaty(sorted({h for w in witryny for h in w["hosty_tls"]}), k.teraz_unix())
    for w in witryny:
        w["certyfikaty"] = [certyfikaty[h] for h in w["hosty_tls"]]
        del w["hosty_tls"]
    return {"witryny": witryny, "pobrano": iso(k.teraz_unix())}


def _podsumuj(k: Kontekst) -> dict[str, Any]:
    witryny = wczytaj_witryny(k)
    hosty = sorted({h for w in witryny for h in w["hosty_tls"]})
    certyfikaty = sprawdz_certyfikaty(hosty, k.teraz_unix())
    wygasajace = sorted(
        ({"host": h, "dni": c["dni"]} for h, c in certyfikaty.items() if c["dni"] is not None and c["dni"] < PROG_OSTRZEZENIA_DNI), key=lambda x: x["dni"],
    )
    bez_odczytu = sum(1 for c in certyfikaty.values() if c["stan"] == "blad")
    dni = [c["dni"] for c in certyfikaty.values() if c["dni"] is not None]
    return {
        "dostepne": True, "powod": None, "liczba": len(witryny), "liczba_certyfikatow": len(hosty), "bez_odczytu": bez_odczytu,
        "najblizsze_dni": min(dni) if dni else None, "wygasajace": wygasajace[:MAKS_WYGASAJACYCH_W_STANIE], "sprawdzono": iso(k.teraz_unix()),
    }


def zbierz(k: Kontekst) -> dict[str, Any]:
    """Skrót do stanu serwera; handshake z bramą odświeża się co kilkanaście minut, a w pozostałych próbkach wraca zapamiętany wynik."""
    wpis = k.poprzednia.get("witryny_caddy")
    if wpis is not None and time.monotonic() - wpis["czas"] < ODSWIEZANIE_PODSUMOWANIA_S:
        return wpis["wynik"]
    try:
        wynik = _podsumuj(k)
    except Exception as blad:  # noqa: BLE001 — niedostępne witryny nie mogą przerwać próbki stanu
        dziennik.blad_zrodla("witryny", blad)
        wynik = niedostepne("Nie udało się odczytać witryn Caddy.")
    k.poprzednia["witryny_caddy"] = {"czas": time.monotonic(), "wynik": wynik}
    return wynik


def waliduj_cel(akcja: str, cel: Any) -> dict[str, Any]:
    if cel not in ({}, None):
        raise BladAkcji("zle-zadanie", "Ta akcja nie przyjmuje żadnych parametrów.")
    return {}


def _jednostka_caddy(k: Kontekst) -> dict[str, str]:
    try:
        wlasciwosci = jednostki.odczytaj_bloki(k, list(JEDNOSTKI_CADDY), WLASCIWOSCI_CADDY)
    except BladZrodla as blad:
        raise BladAkcji("blad-wykonania", str(blad)) from blad
    for w in wlasciwosci:
        if w.get("LoadState") == "loaded" and w.get("Id") in JEDNOSTKI_CADDY:
            return w
    raise BladAkcji("cel-niedozwolony", "Na tym serwerze nie ma usługi Caddy.")


def _walidacja(k: Kontekst, w: dict[str, str]) -> None:
    if "--config" not in zarzadzanie_uslugami._argumenty_uruchomienia(w):
        raise BladAkcji("cel-niedozwolony", "Nie znaleziono pliku ustawień Caddy w jednostce usługi, więc nie da się ich sprawdzić przed przeładowaniem.")
    zarzadzanie_uslugami.sprawdz_konfiguracje_caddy(k, w, "przeładowanie zostało wstrzymane, a brama dalej działa na poprzednich ustawieniach")


def przygotuj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    w = _jednostka_caddy(k)
    if w.get("ActiveState") != "active":
        raise BladAkcji("cel-niedozwolony", f"Usługa {w['Id']} nie działa, więc nie ma czego przeładować. Uruchom ją w obszarze Usługi.")
    _walidacja(k, w)
    liczba = len(wczytaj_witryny(k))
    return OpisAkcji(
        f"Przeładować ustawienia Caddy na serwerze {ustawienia.serwer}?",
        ["Caddy wczyta pliki ustawień od nowa i zastosuje je bez przerywania połączeń. Sprawdzenie plików (caddy validate) zakończyło się powodzeniem.",
         "Poprawne ustawienia mogą jednak zmienić działanie witryn: jeśli plik zawiera pomyłkę w adresie albo celu, witryna przestanie działać."],
        "niskie", "ustawienia przeszły sprawdzenie, a przeładowanie jest łagodne.", "czesciowo",
        "Poprzednich ustawień nie przywróci żaden przycisk; wystarczy poprawić plik i przeładować Caddy jeszcze raz.",
        [("Usługa", w["Id"]), ("Konto Caddy", w.get("User") or "root"), ("Witryny w plikach", str(liczba)), ("Sprawdzenie ustawień", "poprawne")],
    )


def wykonaj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    w = _jednostka_caddy(k)
    if w.get("ActiveState") != "active":
        raise BladAkcji("cel-niedozwolony", f"Usługa {w['Id']} nie działa, więc nie ma czego przeładować.")
    _walidacja(k, w)
    kod, _ = k.uruchom(["systemctl", "reload", w["Id"]], LIMIT_PRZELADOWANIA_S)
    po = jednostki.odczytaj_jedna(k, w["Id"], ("ActiveState", "SubState"))
    if kod != 0 or po.get("ActiveState") != "active":
        raise BladAkcji("blad-wykonania", f"Przeładowanie Caddy nie powiodło się (stan usługi: {po.get('ActiveState') or 'nieznany'}). Sprawdź dziennik usługi {w['Id']}.")
    return {"komunikat": f"Caddy przeładował ustawienia i działa ({w['Id']}).", "szczegoly": {"jednostka": w["Id"], "stan": po.get("ActiveState"), "pod_stan": po.get("SubState")}}
