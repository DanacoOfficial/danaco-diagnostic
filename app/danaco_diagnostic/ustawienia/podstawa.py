"""Sekcje podstawowe ustawień: sieć, procesy zapomniane, repozytorium konfiguracji (git), progi alarmów, odstępy, sąsiedzi, poczta wychodząca."""

from typing import Any
from urllib.parse import urlsplit

from .domyslne import (
    AUTOR_GIT_EMAIL_DOMYSLNY, AUTOR_GIT_NAZWA_DOMYSLNA, CO_ILE_DOMYSLNE, EMAIL, KONFIGURACJA_GIT_POLA, NAZWA_INTERFEJSU, NAZWA_SERWERA,
    NAZWY_PEEROW_DOMYSLNE, POCZTA_POLA, PROGI_DOMYSLNE, SASIAD_POLA, SIEC_POLA, WZOR_UZYTKOWNIKA, ZAPOMNIANE_POLA,
)
from .model import KonfiguracjaGit, Poczta, Sasiad, Siec, Zapomniane
from .wartosci import _adres_url, _blad, _calkowita, _liczba, _sciezka, _sciezka_lub_nic, _tekst, _tekst_lub_nic, _wzorce


def _siec(dane: Any) -> Siec:
    if dane is None:
        return Siec()
    if not isinstance(dane, dict):
        raise _blad("siec", "musi być obiektem")
    nieznane = set(dane) - SIEC_POLA
    if nieznane:
        raise _blad("siec", f"zawiera nieznane pola: {', '.join(sorted(nieznane))}")
    domyslna = Siec()
    interfejsy = {}
    for pole in ("publiczny", "vrack", "wireguard"):
        nazwa = _tekst_lub_nic(dane, pole, getattr(domyslna, pole))
        if nazwa is not None and not NAZWA_INTERFEJSU.match(nazwa):
            raise _blad(f"siec.{pole}", "musi być poprawną nazwą interfejsu sieciowego")
        interfejsy[pole] = nazwa
    monitoring = _sciezka_lub_nic(dane, "monitoring_json", domyslna.monitoring_json)
    nazwy = dane.get("nazwy_peerow", NAZWY_PEEROW_DOMYSLNE)
    if not isinstance(nazwy, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in nazwy.items()):
        raise _blad("siec.nazwy_peerow", "musi być obiektem adres → nazwa")
    return Siec(monitoring_json=monitoring, nazwy_peerow=dict(nazwy), **interfejsy)


def _zapomniane(dane: Any) -> Zapomniane:
    if dane is None:
        return Zapomniane()
    if not isinstance(dane, dict):
        raise _blad("zapomniane", "musi być obiektem")
    nieznane = set(dane) - ZAPOMNIANE_POLA
    if nieznane:
        raise _blad("zapomniane", f"zawiera nieznane pola: {', '.join(sorted(nieznane))}")
    domyslne = Zapomniane()
    return Zapomniane(
        wiek_min_h=_liczba(dane, "wiek_min_h", domyslne.wiek_min_h, 0, 24 * 365),
        cpu_maks_proc=_liczba(dane, "cpu_maks_proc", domyslne.cpu_maks_proc, 0, 100),
        wzorce=_wzorce(dane),
    )


def _konfiguracja_git(dane: Any, email_wlasciciela: str | None = None) -> KonfiguracjaGit:
    """Autor zatwierdzeń: `autor_email` z sekcji, a bez niego adres właściciela z ustawień (`email_wlasciciela`), zapasowo adres bez skrzynki."""
    email_domyslny = email_wlasciciela or AUTOR_GIT_EMAIL_DOMYSLNY
    if dane is None:
        return KonfiguracjaGit(autor_email=email_domyslny)
    if not isinstance(dane, dict):
        raise _blad("konfiguracja_git", "musi być obiektem")
    nieznane = set(dane) - KONFIGURACJA_GIT_POLA
    if nieznane:
        raise _blad("konfiguracja_git", f"zawiera nieznane pola: {', '.join(sorted(nieznane))}")
    email = _tekst(dane, "autor_email", email_domyslny)
    if not EMAIL.match(email):
        raise _blad("konfiguracja_git.autor_email", "musi być adresem e-mail")
    nazwa = _tekst(dane, "autor_nazwa", AUTOR_GIT_NAZWA_DOMYSLNA)
    if len(nazwa) > 100 or any(znak in nazwa for znak in "<>\n\r\x00"):
        raise _blad("konfiguracja_git.autor_nazwa", "musi być krótką nazwą bez znaków <, > i nowego wiersza")
    return KonfiguracjaGit(katalog=_sciezka_lub_nic(dane, "katalog", None), autor_nazwa=nazwa, autor_email=email)


def _progi(dane: Any) -> dict[str, tuple[float, float]]:
    progi = dict(PROGI_DOMYSLNE)
    if dane is None:
        return progi
    if not isinstance(dane, dict):
        raise _blad("progi", "musi być obiektem")
    for nazwa, wartosc in dane.items():
        if nazwa not in PROGI_DOMYSLNE:
            raise _blad("progi", f"zawiera nieznany próg „{nazwa}”")
        poprawna = (
            isinstance(wartosc, list) and len(wartosc) == 2
            and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in wartosc)
        )
        if not poprawna:
            raise _blad(f"progi.{nazwa}", "musi być parą liczb [ostrzeżenie, krytyczny]")
        progi[nazwa] = (wartosc[0], wartosc[1])
    return progi


def _co_ile(dane: Any) -> dict[str, int]:
    wynik = dict(CO_ILE_DOMYSLNE)
    if dane is None:
        return wynik
    if not isinstance(dane, dict):
        raise _blad("co_ile_s", "musi być obiektem")
    for nazwa, wartosc in dane.items():
        if nazwa not in CO_ILE_DOMYSLNE:
            raise _blad("co_ile_s", f"zawiera nieznany klucz „{nazwa}”")
        if isinstance(wartosc, bool) or not isinstance(wartosc, int) or not 1 <= wartosc <= 86400:
            raise _blad(f"co_ile_s.{nazwa}", "musi być liczbą całkowitą sekund od 1 do 86400")
        wynik[nazwa] = wartosc
    return wynik


def _sasiedzi(dane: Any) -> tuple[Sasiad, ...]:
    if dane is None:
        return ()
    if not isinstance(dane, list):
        raise _blad("sasiedzi", "musi być listą")
    wynik = []
    for wpis in dane:
        if not isinstance(wpis, dict) or set(wpis) - SASIAD_POLA:
            raise _blad("sasiedzi", "ma niepoprawny wpis (dozwolone: serwer, adresy, ssh, ssh_konto, ssh_konfiguracja, wylaczony)")
        if not isinstance(wpis.get("wylaczony", False), bool):
            raise _blad("sasiedzi.wylaczony", "musi być wartością true albo false")
        serwer = _tekst(wpis, "serwer")
        if not NAZWA_SERWERA.match(serwer):
            raise _blad("sasiedzi.serwer", f"zawiera niepoprawną nazwę „{serwer}”")
        adresy = wpis.get("adresy", [])
        if not isinstance(adresy, list):
            raise _blad("sasiedzi.adresy", "musi być listą adresów")
        ssh = _tekst_lub_nic(wpis, "ssh", None)
        # Konto połączenia nie ma wartości domyślnej: sąsiad z aliasem ssh musi je podać (ekran Dostępy), sąsiad bez ssh go nie potrzebuje.
        ssh_konto = _tekst(wpis, "ssh_konto") if ssh is not None else (_tekst_lub_nic(wpis, "ssh_konto", None) or "")
        if ssh_konto and not WZOR_UZYTKOWNIKA.match(ssh_konto):
            raise _blad("sasiedzi.ssh_konto", f"zawiera niepoprawną nazwę konta „{ssh_konto}”")
        wynik.append(Sasiad(
            serwer=serwer,
            adresy=tuple(_adres_url("sasiedzi.adresy", a) for a in adresy),
            ssh=ssh,
            ssh_konto=ssh_konto,
            ssh_konfiguracja=str(_sciezka_lub_nic(wpis, "ssh_konfiguracja", None)) if wpis.get("ssh_konfiguracja") is not None else None,
            wylaczony=wpis.get("wylaczony", False),
        ))
    return tuple(wynik)


def _poczta(dane: Any) -> Poczta | None:
    if dane is None:
        return None
    if not isinstance(dane, dict) or set(dane) - POCZTA_POLA:
        raise _blad("poczta", "musi być obiektem z polami serwer, port, nadawca, plik_hasla")
    nadawca = _tekst(dane, "nadawca")
    if not EMAIL.match(nadawca):
        raise _blad("poczta.nadawca", "musi być adresem e-mail")
    return Poczta(
        serwer=_tekst(dane, "serwer"),
        port=_calkowita(dane, "port", 587, 1, 65535),
        nadawca=nadawca,
        plik_hasla=_sciezka(dane, "plik_hasla"),
    )


def _adres_publiczny(dane: dict[str, Any]) -> str | None:
    adres = _tekst_lub_nic(dane, "adres_publiczny", None)
    if adres is None:
        return None
    adres = _adres_url("adres_publiczny", adres)
    if not adres.startswith("https://"):
        raise _blad("adres_publiczny", "musi zaczynać się od https://")
    return adres


def _email_wlasciciela(dane: dict[str, Any]) -> str | None:
    email = _tekst_lub_nic(dane, "email_wlasciciela", None)
    if email is not None and not EMAIL.match(email):
        raise _blad("email_wlasciciela", "musi być adresem e-mail")
    return email


def _nazwa_serwera(dane: dict[str, Any], pole: str, domyslna: str) -> str:
    nazwa = _tekst(dane, pole, domyslna)
    if not NAZWA_SERWERA.match(nazwa):
        raise _blad(pole, "musi być nazwą małymi literami, cyframi i myślnikami")
    return nazwa


def _konto(dane: dict[str, Any], pole: str) -> str | None:
    konto = _tekst_lub_nic(dane, pole, None)
    if konto is not None and not WZOR_UZYTKOWNIKA.match(konto):
        raise _blad(pole, "musi być nazwą konta albo null")
    return konto


def _host_api_na_petli(adres: str) -> bool:
    return urlsplit(adres).hostname in ("127.0.0.1", "localhost", "::1")
