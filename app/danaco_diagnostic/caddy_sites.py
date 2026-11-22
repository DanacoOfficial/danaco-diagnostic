# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Witryny Caddy: lista z plików konfiguracji, daty ważności certyfikatów i przeładowanie Caddy.

Witryny czyta `caddy_odczyt` z plików `pliki_caddy` z ustawień (tych samych, z których `strony` ustala cele sprawdzania). Ważność
certyfikatu bierze się z wyniku sprawdzania stron, gdy ten serwer już go ma; w pozostałych przypadkach (i na drugim serwerze, gdzie odczyt
robi osobny proces) z handshake TLS z lokalnym Caddy (SNI witryny), czyli z certyfikatu, który Caddy faktycznie podaje klientom. Alarmy o
certyfikatach zgłasza wyłącznie `strony`. Przeładowanie poprzedza `caddy validate` na koncie usługi Caddy, nie roota; to samo sprawdzenie
bez przeładowania daje odczyt `caddy-sprawdzenie`. Domeny witryny i adres do otwarcia w przeglądarce służą stronie do przejść do
monitoringu strony i odwiedzin domeny.
"""

import ipaddress
import re
import socket
import ssl
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import caddy_read as caddy_odczyt, units as jednostki, services_management as zarzadzanie_uslugami
from .log import dziennik
from .context import BladZrodla, Kontekst, iso
from .action_description import OpisAkcji
from .settings import Ustawienia
from .authentication import BladAkcji

PRZELADUJ = "przeladuj-caddy"
AKCJE = (PRZELADUJ,)
JEDNOSTKI_CADDY = ("danaco-caddy.service", "caddy.service")
WLASCIWOSCI_CADDY = ("Id", "LoadState", "ActiveState", "SubState", "User", "ExecStart")
ADRES_CADDY = ("127.0.0.1", 443)
LIMIT_HANDSHAKE_S = 2.0
LIMIT_PRZELADOWANIA_S = 40.0
MAKS_ROWNOLEGLYCH = 8
DROGI_WYNIKOW_STRON = ("zewnatrz", "lokalnie")
OID_NAZWA_POSPOLITA = b"\x55\x04\x03"
OID_ORGANIZACJA = b"\x55\x04\x0a"
WZOR_ADRESU_LOKALNEGO = re.compile(r"^(localhost|.*\.local)$")
WZOR_DOMENY = re.compile(r"^[a-z0-9-]+(\.[a-z0-9-]+)+$")
PORTY_DOMYSLNE = {"http": "80", "https": "443"}
CADDY_SPRAWDZENIE = "caddy-sprawdzenie"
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
    with socket.create_connection(ADRES_CADDY, timeout=LIMIT_HANDSHAKE_S) as gniazdo, kontekst.wrap_socket(gniazdo, server_hostname=host) as tls:
        der = tls.getpeercert(binary_form=True)
    if not der:
        raise OSError("Caddy nie podał certyfikatu")
    return der


def _stan_waznosci(dni: int, prog_dni: int) -> str:
    if dni < 0:
        return "krytyczne"
    return "uwaga" if dni < prog_dni else "ok"


def sprawdz_certyfikat(host: str, teraz: float, prog_dni: int) -> dict[str, Any]:
    try:
        dane = odczytaj_certyfikat_der(_handshake(host))
    except (OSError, ssl.SSLError, ValueError, IndexError, UnicodeDecodeError) as blad:
        return {"host": host, "stan": "blad", "komunikat": f"Caddy nie podał certyfikatu ({type(blad).__name__}).", "wazny_do": None, "dni": None, "wystawca": None}
    dni = int((dane["wazny_do"] - teraz) // 86400)
    return {"host": host, "stan": _stan_waznosci(dni, prog_dni), "komunikat": None, "wazny_do": iso(dane["wazny_do"]), "dni": dni, "wystawca": dane["wystawca"]}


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


def _domena_i_adres(adres: str) -> tuple[str, str] | None:
    """Nazwa domeny z adresu witryny i adres strony do otwarcia; None dla portów bez nazwy, IP, wildcardów, nazw lokalnych i symboli zastępczych."""
    schemat_adresu, separator, reszta = adres.partition("://")
    schemat = schemat_adresu.lower() if separator else "https"
    if schemat not in PORTY_DOMYSLNE:
        return None
    host_port = (reszta if separator else adres).partition("/")[0]
    host, _, port = host_port.lower().partition(":")
    if not WZOR_DOMENY.match(host) or WZOR_ADRESU_LOKALNEGO.match(host) or (port and not (port.isascii() and port.isdigit())):
        return None
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return host, f"{schemat}://{host}{':' + port if port and port != PORTY_DOMYSLNE[schemat] else ''}/"
    return None


def _znajdz_dyrektywe(dyrektywy: list[caddy_odczyt.Dyrektywa], nazwa: str) -> caddy_odczyt.Dyrektywa | None:
    for d in dyrektywy:
        if d.nazwa == nazwa:
            return d
        wewnatrz = _znajdz_dyrektywe(d.podrzedne or [], nazwa)
        if wewnatrz is not None:
            return wewnatrz
    return None


def _cel_witryny(witryna: caddy_odczyt.Witryna, fragmenty: dict[str, list[caddy_odczyt.Dyrektywa]]) -> tuple[str, str | None]:
    dyrektywy = caddy_odczyt.dyrektywy_pierwszego_poziomu(witryna.dyrektywy, fragmenty)
    for slowo, rodzaj in RODZAJE_CELU:
        d = _znajdz_dyrektywe(dyrektywy, slowo)
        if d is not None:
            tokeny = [t for t in d.argumenty if not t.startswith(("/", "@", "{", "*"))]
            return rodzaj, tokeny[0] if tokeny and rodzaj == "proxy" else None
    return "inne", None


def _katalog_plikow(witryna: caddy_odczyt.Witryna, fragmenty: dict[str, list[caddy_odczyt.Dyrektywa]]) -> str | None:
    """Katalog plików witryny z dyrektywy `root` (ostatni argument; wcześniejsze to dopasowanie, np. `*`), gdy jest ścieżką bez symboli zastępczych."""
    d = _znajdz_dyrektywe(caddy_odczyt.dyrektywy_pierwszego_poziomu(witryna.dyrektywy, fragmenty), "root")
    katalog = d.argumenty[-1] if d is not None and d.argumenty else None
    return katalog if katalog and katalog.startswith("/") and "{" not in katalog else None


def wczytaj_witryny(ustawienia: Ustawienia) -> list[dict[str, Any]]:
    konfiguracja = caddy_odczyt.wczytaj(list(ustawienia.strony.pliki_caddy))
    for blad in konfiguracja.bledy:
        dziennik.blad_zrodla("caddy-konfiguracja", OSError(blad))
    witryny: list[dict[str, Any]] = []
    for w in konfiguracja.witryny:
        rodzaj, cel = _cel_witryny(w, konfiguracja.fragmenty)
        hosty = sorted({h for a in w.adresy if (h := _host_z_tls(a))})
        domeny = [d for a in w.adresy if (d := _domena_i_adres(a))]
        witryny.append({"adresy": w.adresy, "plik": Path(w.plik).name, "sciezka_pliku": w.plik if w.plik.startswith("/") else None,
                        "katalog": _katalog_plikow(w, konfiguracja.fragmenty) if rodzaj == "pliki" else None,
                        "rodzaj": rodzaj, "cel": cel, "hosty_tls": hosty,
                        "domeny": list(dict.fromkeys(d for d, _ in domeny)), "adres_strony": domeny[0][1] if domeny else None})
    return witryny


def _wyniki_stron(k: Kontekst, hosty: list[str], teraz: float, prog_dni: int) -> dict[str, dict[str, Any]]:
    """Ważność certyfikatów z ostatniego sprawdzania stron tego serwera; puste, gdy sprawdzanie nie działa w tym procesie."""
    if k.sekcja_stron is None:
        return {}
    try:
        sekcja = k.sekcja_stron()
    except Exception as blad:  # noqa: BLE001 — brak wyników stron oznacza tylko własny odczyt z Caddy
        dziennik.blad_zrodla("witryny-wyniki-stron", blad)
        return {}
    if not isinstance(sekcja, dict) or sekcja.get("dostepne") is False:
        return {}
    cele = {str(c.get("id")): str(c.get("host")).lower() for c in sekcja.get("cele", []) if isinstance(c, dict) and c.get("serwer") == k.ustawienia.serwer}
    wynik: dict[str, dict[str, Any]] = {}
    for w in sekcja.get("wyniki", []):
        if not isinstance(w, dict) or w.get("droga") not in DROGI_WYNIKOW_STRON or not isinstance(w.get("certyfikat_dni"), int) or not isinstance(w.get("certyfikat_do"), str):
            continue
        host = cele.get(str(w.get("id")))
        if host in hosty and (host not in wynik or w["droga"] == "zewnatrz"):
            dni = w["certyfikat_dni"]
            wynik[host] = {"host": host, "stan": _stan_waznosci(dni, prog_dni), "komunikat": None, "wazny_do": w["certyfikat_do"], "dni": dni, "wystawca": None}
    return wynik


def sprawdz_certyfikaty(k: Kontekst, hosty: list[str]) -> dict[str, dict[str, Any]]:
    if not hosty:
        return {}
    teraz, prog_dni = k.teraz_unix(), k.ustawienia.strony.certyfikat_dni_ostrzezenie
    gotowe = _wyniki_stron(k, hosty, teraz, prog_dni)
    brakujace = [h for h in hosty if h not in gotowe]
    if brakujace:
        with ThreadPoolExecutor(max_workers=min(MAKS_ROWNOLEGLYCH, len(brakujace))) as pula:
            gotowe.update(zip(brakujace, pula.map(lambda h: sprawdz_certyfikat(h, teraz, prog_dni), brakujace), strict=True))
    return gotowe


def odczytaj(k: Kontekst, _: dict[str, Any] | None = None) -> dict[str, Any]:
    witryny = wczytaj_witryny(k.ustawienia)
    certyfikaty = sprawdz_certyfikaty(k, sorted({h for w in witryny for h in w["hosty_tls"]}))
    for w in witryny:
        w["certyfikaty"] = [certyfikaty[h] for h in w["hosty_tls"]]
        del w["hosty_tls"]
    return {"witryny": witryny, "pobrano": iso(k.teraz_unix()), "prog_dni": k.ustawienia.strony.certyfikat_dni_ostrzezenie}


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


def sprawdz_ustawienia(k: Kontekst, parametry: dict[str, Any] | None = None) -> dict[str, Any]:
    """Odczyt `caddy-sprawdzenie`: `caddy validate` plików Caddy bez przeładowania, z czytelnym opisem błędu (plik, wiersz, komunikat)."""
    waliduj_cel(CADDY_SPRAWDZENIE, parametry)
    w = _jednostka_caddy(k)
    wynik = zarzadzanie_uslugami.walidacja_caddy(k, w)
    if wynik is None:
        raise BladAkcji("cel-niedozwolony", "Nie udało się rozpoznać programu Caddy i jego pliku ustawień w jednostce usługi, więc nie da się ich sprawdzić.")
    return {**wynik, "jednostka": w["Id"], "dziala": w.get("ActiveState") == "active", "sprawdzono": iso(k.teraz_unix())}


def _walidacja(k: Kontekst, w: dict[str, str]) -> None:
    if "--config" not in zarzadzanie_uslugami._argumenty_uruchomienia(w):
        raise BladAkcji("cel-niedozwolony", "Nie znaleziono pliku ustawień Caddy w jednostce usługi, więc nie da się ich sprawdzić przed przeładowaniem.")
    zarzadzanie_uslugami.sprawdz_konfiguracje_caddy(k, w, "przeładowanie zostało wstrzymane, a Caddy dalej działa na poprzednich ustawieniach", wymagane=True)


def przygotuj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    w = _jednostka_caddy(k)
    if w.get("ActiveState") != "active":
        raise BladAkcji("cel-niedozwolony", f"Usługa {w['Id']} nie działa, więc nie ma czego przeładować. Uruchom ją w obszarze Usługi.")
    _walidacja(k, w)
    liczba = len(wczytaj_witryny(ustawienia))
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
