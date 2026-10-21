"""Trasy API strony „Przeglądarka” (jeden wpis w `serwer.py`: `**preview_browser_routes.trasy(self)` i `trasa_prefiksowa`). Tylko administrator (właściciel).

  GET  /api/przegladarka/cele                  projekty z produkcją, przedsionkiem i kandydatami oraz pozostałe witryny (Caddy obu serwerów)
  POST /api/przegladarka/bilet                 {"adres"} → bilet podglądu i adres ramki; host musi być na liście dozwolonych
  POST /api/przegladarka/sonda                 {"adres"} → kod odpowiedzi, czas, rozmiar i zdjęte nagłówki blokujące ramkę (jedno pobranie przez proxy)
  POST /api/przegladarka/zrzut                 {"adres", "szerokosc": 400|1366} → zrzut strony z przeglądarki bezgłowej na nexusie (PNG jako data:)
  GET  /api/przegladarka/ramka/<bilet>/<ścieżka>[?zapytanie]   treść strony przez proxy (uwierzytelnia bilet w adresie, bez nagłówka Authorization,
                                               bo ramka nie może go wysłać); `__dpb/sync.js` i `__dpb/ping` to zasoby proxy

Żadna z tras nie zmienia stanu serwera ani drugiego serwera; wpisy w dzienniku akcji zawierają host, nigdy bilet, ścieżkę, zapytanie ani poświadczenia.
"""

from __future__ import annotations

import os
import threading
import time
from collections.abc import Callable
from functools import partial
from http import HTTPStatus
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from . import preview_browser_proxy as proxy
from . import preview_browser_screenshot as zrzuty
from . import preview_browser_targets as cele_modul
from .dziennik import dziennik
from .kontekst import iso
from .uwierzytelnianie import ROLA_DOWODY, BladAkcji

PLIK_POSWIADCZEN = Path("/etc/danaco/secrets/danaco-official/previews-basic-auth")
NAZWY_POSWIADCZEN = {"previews": PLIK_POSWIADCZEN}
WAZNOSC_POSWIADCZEN_S = 60.0
MAKS_ADRES = 2048


class Stan:
    """Stan procesu usługi: klucz podpisu biletów (nowy przy każdym starcie, więc bilety nie przeżywają restartu), proxy i pamięć poświadczeń."""

    def __init__(self, cele: Callable[[], cele_modul.Cele], plik_poswiadczen: dict[str, Path] | None = None, **argumenty_proxy: Any) -> None:
        self.klucz = os.urandom(32)
        self.cele = cele
        self._pliki = plik_poswiadczen or NAZWY_POSWIADCZEN
        self._pamiec: dict[str, tuple[float, tuple[str, str] | None]] = {}
        self._blokada = threading.Lock()
        self.proxy = proxy.Proxy(lambda: cele().hosty(), self.poswiadczenia, self.klucz, **argumenty_proxy)

    def poswiadczenia(self, nazwa: str) -> tuple[str, str] | None:
        """Login i hasło z pliku sekretu (`login:hasło`, plik 0600 czytany przez usługę); wynik pamiętany krótko, wartości nigdzie nie są zapisywane ani logowane."""
        teraz = time.monotonic()
        with self._blokada:
            wpis = self._pamiec.get(nazwa)
            if wpis is not None and teraz - wpis[0] < WAZNOSC_POSWIADCZEN_S:
                return wpis[1]
        wartosc: tuple[str, str] | None = None
        sciezka = self._pliki.get(nazwa)
        if sciezka is not None:
            try:
                tekst = sciezka.read_text(encoding="utf-8").strip()
            except (OSError, UnicodeDecodeError):
                tekst = ""
            login, dwukropek, haslo = tekst.partition(":")
            if dwukropek and login and haslo and "\n" not in tekst:
                wartosc = (login, haslo)
        with self._blokada:
            self._pamiec[nazwa] = (teraz, wartosc)
        return wartosc

    def poswiadczenia_dostepne(self, nazwa: str) -> bool:
        return self.poswiadczenia(nazwa) is not None


_stan: Stan | None = None
_blokada_stanu = threading.Lock()


def stan_procesu(handler: Any) -> Stan:
    global _stan
    with _blokada_stanu:
        if _stan is None:
            ustawienia = handler.usluga.ustawienia
            drugi = "danaco-nexus" if ustawienia.serwer == "danaco-server" else None
            _stan = Stan(lambda: cele_modul.cele_z_pamieci(serwer=ustawienia.serwer, pliki_caddy=list(ustawienia.strony.pliki_caddy), drugi_serwer=drugi))
        return _stan


def _wymagaj_administratora(handler: Any, aktywnosc: bool) -> None:
    handler._wymagaj_sesji(aktywnosc=aktywnosc)
    if handler.usluga.uwierzytelnianie.rola_sesji(handler._klucz_sesji()) == ROLA_DOWODY:
        raise BladAkcji("brak-dostepu", "Przeglądarka jest dostępna tylko dla administratora.")


def _blad(blad: Exception) -> BladAkcji:
    if isinstance(blad, (proxy.BladProxy, zrzuty.BladZrzutu)):
        return BladAkcji(blad.kod, blad.komunikat)
    raise blad


def _adres_z_zadania(zadanie: dict[str, Any]) -> tuple[str, str, str]:
    adres = zadanie.get("adres")
    if not isinstance(adres, str) or not adres or len(adres) > MAKS_ADRES:
        raise BladAkcji("adres-niepoprawny", "Podaj adres strony (https://…).")
    rozbity = cele_modul.adres_na_host(adres)
    if rozbity is None:
        raise BladAkcji("adres-niepoprawny", "Adres musi zaczynać się od https://, mieć nazwę hosta i nie zawierać danych logowania ani nietypowego portu.")
    return rozbity


def _dziennik(handler: Any, akcja: str, host: str, wynik: str) -> None:
    dziennik.akcja("info", akcja=akcja, zrodlo=handler.zrodlo(), wynik=wynik, host=host)


def _cele(handler: Any) -> None:
    _wymagaj_administratora(handler, aktywnosc=False)
    stan = stan_procesu(handler)
    dane = stan.cele().jako_dane()
    handler._json({"ok": True, **dane, "serwer": handler.usluga.ustawienia.serwer, "ramka": {"prefiks": proxy.PREFIKS_RAMKI, "waznosc_s": proxy.WAZNOSC_BILETU_S},
                   "poswiadczenia": {nazwa: stan.poswiadczenia_dostepne(nazwa) for nazwa in NAZWY_POSWIADCZEN}})


def _bilet(handler: Any) -> None:
    zadanie = handler._zadanie_akcji("przegladarka")
    _wymagaj_administratora(handler, aktywnosc=True)
    _, host, sciezka = _adres_z_zadania(zadanie)
    stan = stan_procesu(handler)
    try:
        wpis = stan.proxy.witryna(host)
        bilet, wygasa = stan.proxy.wystaw(host)
    except proxy.BladProxy as blad:
        _dziennik(handler, "przegladarka-bilet", host, "odmowa:" + blad.kod)
        raise _blad(blad) from None
    _dziennik(handler, "przegladarka-bilet", host, "ok")
    handler._json({
        "ok": True, "bilet": bilet, "host": host, "adres": f"https://{host}{sciezka}", "adres_ramki": proxy.PREFIKS_RAMKI + bilet + proxy.zakoduj_sciezke_zapytania(sciezka),
        "wazny_do": iso(wygasa), "uwierzytelnienie": wpis.uwierzytelnienie, "poswiadczenia": bool(wpis.poswiadczenie and stan.poswiadczenia_dostepne(wpis.poswiadczenie)),
    })


def dane_sondy(odp: proxy.Odpowiedz, host: str) -> dict[str, Any]:
    return {"kod": odp.status, "czas_ms": odp.czas_ms, "rozmiar_b": odp.rozmiar_b, "typ": odp.typ.split(";")[0].strip(), "usuniete_naglowki": odp.usuniete_naglowki,
            "przekierowanie_zablokowane": odp.przekierowanie_zablokowane, "poswiadczenia_uzyte": odp.uwierzytelnienie_uzyte, "host": host,
            "przekierowanie": (odp.lokalizacja if odp.status in (301, 302, 303, 307, 308) else None)}


def _sonda(handler: Any) -> None:
    zadanie = handler._zadanie_akcji("przegladarka")
    _wymagaj_administratora(handler, aktywnosc=False)
    _, host, sciezka = _adres_z_zadania(zadanie)
    try:
        odp = stan_procesu(handler).proxy.pobierz_adres(host, sciezka)
    except proxy.BladProxy as blad:
        _dziennik(handler, "przegladarka-sonda", host, "odmowa:" + blad.kod)
        raise _blad(blad) from None
    _dziennik(handler, "przegladarka-sonda", host, f"http-{odp.status}")
    handler._json({"ok": True, **dane_sondy(odp, host)})


def _zrzut(handler: Any) -> None:
    zadanie = handler._zadanie_akcji("przegladarka")
    _wymagaj_administratora(handler, aktywnosc=True)
    _, host, sciezka = _adres_z_zadania(zadanie)
    szerokosc = zadanie.get("szerokosc")
    if isinstance(szerokosc, bool) or szerokosc not in zrzuty.SZEROKOSCI:
        raise BladAkcji("dane-niepoprawne", "Szerokość zrzutu to 400 albo 1366 px.")
    ustawienia = handler.usluga.ustawienia
    sasiad = zrzuty.sasiad_z_przegladarka(ustawienia)
    baza = zrzuty.adres_bazowy_diagnostic(ustawienia)
    if sasiad is None or baza is None:
        raise BladAkcji("brak-agenta", "Zrzut wymaga przeglądarki na danaco-nexus: serwer nie ma skonfigurowanego sąsiada z dostępem SSH albo adresu usługi dla nexusa.")
    stan = stan_procesu(handler)
    try:
        bilet, _ = stan.proxy.wystaw(host, proxy.WAZNOSC_BILETU_ZRZUTU_S)
        sonda = dane_sondy(stan.proxy.pobierz_adres(host, sciezka), host)
        zrzut = zrzuty.zrob_zrzut(sasiad, baza + proxy.PREFIKS_RAMKI + bilet + proxy.zakoduj_sciezke_zapytania(sciezka), szerokosc)
    except (proxy.BladProxy, zrzuty.BladZrzutu) as blad:
        _dziennik(handler, "przegladarka-zrzut", host, "odmowa:" + blad.kod)
        raise _blad(blad) from None
    _dziennik(handler, "przegladarka-zrzut", host, "ok")
    handler._json({"ok": True, **zrzut.jako_dane(), "sonda": sonda, "wykonano": iso(time.time()), "serwer": sasiad.serwer})


# --- ramka -----------------------------------------------------------------------------------------------------------

def _odpowiedz_bledu(handler: Any, blad: proxy.BladProxy) -> None:
    status = HTTPStatus(blad.status) if blad.status in HTTPStatus._value2member_map_ else HTTPStatus.BAD_GATEWAY
    tytul = {410: "Bilet podglądu wygasł", 409: "Adres niedozwolony", 405: "Niedozwolona metoda"}.get(blad.status, "Nie udało się pobrać podglądu")
    handler._wyslij(status, proxy.strona_bledu(blad.status, tytul, blad.komunikat), "text/html; charset=utf-8", [
        ("Content-Security-Policy", proxy.CSP_PIASKOWNICY), ("Access-Control-Allow-Origin", "*")], cors=False)


def _ramka(handler: Any, po_prefiksie: str) -> None:
    stan = stan_procesu(handler)
    bilet, _, reszta = po_prefiksie.partition("/")
    try:
        if reszta.startswith(proxy.SCIEZKA_WEWNETRZNA) and reszta[len(proxy.SCIEZKA_WEWNETRZNA):].split("?")[0] in ("sync.js", "ping"):
            stan.proxy.host_z_biletu(bilet)
            nazwa = reszta[len(proxy.SCIEZKA_WEWNETRZNA):].split("?")[0]
            naglowki = [("Content-Security-Policy", proxy.CSP_PIASKOWNICY), ("Access-Control-Allow-Origin", "*"), ("Access-Control-Expose-Headers", "X-Frame-Options, Content-Security-Policy")]
            if nazwa == "ping":
                handler._wyslij(HTTPStatus.OK, b"ok", "text/plain; charset=utf-8", naglowki, cors=False)
            else:
                handler._wyslij(HTTPStatus.OK, proxy.skrypt_synchronizacji(proxy.prefiks_biletu(bilet)).encode("utf-8"), "text/javascript; charset=utf-8", naglowki, cors=False)
            return
        naglowki_klienta = {n: handler.headers.get(n) for n in ("Accept", "Accept-Language") if handler.headers.get(n)}
        odp = stan.proxy.pobierz(bilet, "/" + reszta, handler.command, naglowki_klienta)
    except proxy.BladProxy as blad:
        _odpowiedz_bledu(handler, blad)
        return
    if odp.przekierowanie_zablokowane:
        _odpowiedz_bledu(handler, proxy.BladProxy("cel-niedozwolony", "Strona przekierowuje poza listę dozwolonych adresów Danaco; proxy nie podąży za tym przekierowaniem.", 409))
        return
    handler._wyslij(odp.status, odp.tresc, odp.typ, proxy.naglowki_odpowiedzi_dla_przegladarki(odp), cors=False)


def trasa_prefiksowa(handler: Any, metoda: str, sciezka: str) -> Callable[[], None] | None:
    """Trasa z końcówką w ścieżce (`/api/przegladarka/ramka/<bilet>/…`): ramka nie wysyła nagłówka Authorization, więc uwierzytelnia ją bilet w adresie.
    Przyjmuje GET i HEAD (inne metody dostają stronę błędu 405 z proxy)."""
    if not sciezka.startswith(proxy.PREFIKS_RAMKI) or metoda not in ("GET", "POST"):
        return None
    zapytanie = urlsplit(handler.path).query
    return partial(_ramka, handler, sciezka[len(proxy.PREFIKS_RAMKI):] + ("?" + zapytanie if zapytanie else ""))


def trasy(handler: Any) -> dict[tuple[str, str], Callable[[], None]]:
    return {
        ("GET", "/api/przegladarka/cele"): partial(_cele, handler),
        ("POST", "/api/przegladarka/bilet"): partial(_bilet, handler),
        ("POST", "/api/przegladarka/sonda"): partial(_sonda, handler),
        ("POST", "/api/przegladarka/zrzut"): partial(_zrzut, handler),
    }
