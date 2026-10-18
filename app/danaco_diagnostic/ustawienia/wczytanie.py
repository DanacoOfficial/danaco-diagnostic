"""Złożenie `Ustawienia` ze słownika pliku JSON (`z_slownika`) i wczytanie pliku (`wczytaj`)."""

import json
from pathlib import Path
from typing import Any

from ..rdzen.bledy import BladUstawien
from .asystent import _asystent
from .domyslne import POLA_NAJWYZSZEGO_POZIOMU, POLA_WYCOFANE, USLUGI_RESTART_DOMYSLNE, domyslny_katalog_sekretow, domyslny_katalog_serwera, konfiguracje_claude_domyslne, sciezka_ustawien
from .konfiguracja_code_cli import _danaco_config
from .model import Ustawienia
from .odwiedziny import _odwiedziny
from .poczta import _zarzadzanie_poczta
from .podstawa import _adres_publiczny, _co_ile, _email_wlasciciela, _konfiguracja_git, _konto, _nazwa_serwera, _poczta, _progi, _sasiedzi, _siec, _zapomniane
from .strony import _strony
from .wartosci import _adres_ip, _adres_url, _blad, _calkowita, _lista_tekstow, _sciezka, _sciezka_lub_nic, _tekst, _wzorce_sciezek


def _sprawdz_pola_najwyzszego_poziomu(dane: Any) -> dict[str, Any]:
    """Obiekt JSON ze znanymi polami; pola wycofane są przyjmowane bez znaczenia (usuwa je instalator), `port_caddy` jest wycofany
    na dobre, bo nasłuch dla Caddy na porcie TCP przyjmował `X-Forwarded-For` od każdego procesu lokalnego."""
    if not isinstance(dane, dict):
        raise BladUstawien("Ustawienia: plik musi zawierać obiekt JSON.")
    nieznane = set(dane) - POLA_NAJWYZSZEGO_POZIOMU - set(POLA_WYCOFANE)
    if nieznane:
        raise BladUstawien(f"Ustawienia: nieznane pola: {', '.join(sorted(nieznane))}.")
    if dane.get("port_caddy") is not None:
        raise _blad("port_caddy", "jest wycofany; połączenie z Caddy ustawia się polem gniazdo_caddy")
    return dane


def z_slownika(dane: Any) -> Ustawienia:
    dane = _sprawdz_pola_najwyzszego_poziomu(dane)
    serwer = _nazwa_serwera(dane, "serwer", domyslny_katalog_serwera().name)
    port = _calkowita(dane, "port", 9180, 1, 65535)
    email = _email_wlasciciela(dane)
    sasiedzi = _sasiedzi(dane.get("sasiedzi"))
    katalog_serwera, katalog_sekretow = domyslny_katalog_serwera(), domyslny_katalog_sekretow()
    return Ustawienia(
        serwer=serwer,
        wyjscie=_sciezka(dane, "wyjscie"),
        katalog_logow_ustawien=_sciezka_lub_nic(dane, "katalog_logow", None),
        port=port,
        nasluch=tuple(_adres_ip("nasluch", a) for a in _lista_tekstow(dane, "nasluch", ("127.0.0.1",))),
        serwer_akcji=_nazwa_serwera(dane, "serwer_akcji", serwer),
        adresy_strony=tuple(_adres_url("adresy_strony", a) for a in _lista_tekstow(dane, "adresy_strony", (f"http://127.0.0.1:{port}",))),
        sasiedzi=sasiedzi,
        haslo_modul=_sciezka_lub_nic(dane, "haslo_modul", None),
        srodowiska_kod=_sciezka_lub_nic(dane, "srodowiska_kod", None),
        kosz=_sciezka(dane, "kosz", katalog_serwera / "danaco-trash"),
        rm_kosz=_sciezka_lub_nic(dane, "rm_kosz", None),
        sesje=_sciezka(dane, "sesje", katalog_serwera / "danaco-users" / "sessions"),
        konfiguracje_claude=_wzorce_sciezek(dane, "konfiguracje_claude", konfiguracje_claude_domyslne(katalog_serwera)),
        siec=_siec(dane.get("siec")),
        uslugi_restart=_lista_tekstow(dane, "uslugi_restart", USLUGI_RESTART_DOMYSLNE),
        zapomniane=_zapomniane(dane.get("zapomniane")),
        progi=_progi(dane.get("progi")),
        co_ile_s=_co_ile(dane.get("co_ile_s")),
        klucz_serwerow=_sciezka(dane, "klucz_serwerow", katalog_sekretow / "servers-key"),
        katalog_stanu=_sciezka(dane, "katalog_stanu", Path("/run/danaco-diagnostic")),
        gniazdo_caddy=_sciezka_lub_nic(dane, "gniazdo_caddy", None),
        grupa_caddy=_tekst(dane, "grupa_caddy", "caddy"),
        adres_publiczny=_adres_publiczny(dane),
        email_wlasciciela=email,
        poczta=_poczta(dane.get("poczta")),
        zarzadzanie_poczta=_zarzadzanie_poczta(dane.get("zarzadzanie_poczta")),
        profil=_sciezka(dane, "profil", katalog_sekretow / "wlasciciel.json"),
        strony=_strony(dane.get("strony")),
        odwiedziny=_odwiedziny(dane.get("odwiedziny")),
        asystent=_asystent(dane.get("asystent"), sasiedzi),
        danaco_config=_danaco_config(dane.get("danaco_config")),
        konfiguracja_git=_konfiguracja_git(dane.get("konfiguracja_git"), email),
        konto_dodawania_serwerow=_konto(dane, "konto_dodawania_serwerow"),
    )


def wczytaj(sciezka: Path | str | None = None) -> Ustawienia:
    """Ustawienia z pliku JSON; bez ścieżki — z pliku wskazanego przez `sciezka_ustawien()` w chwili wywołania."""
    sciezka = sciezka_ustawien() if sciezka is None else Path(sciezka)
    try:
        tekst = sciezka.read_text(encoding="utf-8")
    except OSError as blad:
        raise BladUstawien(f"Ustawienia: nie można odczytać pliku {sciezka} ({blad.strerror}).") from blad
    except UnicodeDecodeError as blad:
        raise BladUstawien(f"Ustawienia: plik {sciezka} nie jest tekstem UTF-8 (bajt {blad.start}).") from blad
    try:
        dane = json.loads(tekst)
    except json.JSONDecodeError as blad:
        raise BladUstawien(f"Ustawienia: plik {sciezka} nie jest poprawnym JSON (wiersz {blad.lineno}: {blad.msg}).") from blad
    return z_slownika(dane)
