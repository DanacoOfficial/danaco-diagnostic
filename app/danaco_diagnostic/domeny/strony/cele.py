"""Cele sprawdzania stron i usług firmy: ustalane z konfiguracji Caddy tego serwera, z rekordów MX domen i z ustawień.

Każdy cel ma oczekiwany stan (kody odpowiedzi, przekierowanie, ewentualny fragment treści), grupę na stronie i największy
poziom alarmu, jaki może wywołać. Oczekiwanie wynika z konfiguracji Caddy w kolejności, w jakiej Caddy wykonuje dyrektywy:
przekierowanie całej witryny, hasło dla wszystkich, ogólna obsługa (`handle` bez dopasowania), odpowiedź stała.
To, czego nie widać w konfiguracji (aplikacja za logowaniem odpowiadająca 401 albo 302), poprawiają `nadpisania` w ustawieniach.
"""

import fnmatch
import ipaddress
from dataclasses import asdict, dataclass
from typing import Any
from urllib.parse import urlsplit

from ...caddy_odczyt import Dyrektywa, Konfiguracja, dyrektywy_pierwszego_poziomu
from ...dns_publiczny import BladDns, RekordMx, Resolwer
from ...ustawienia import PORTY_POCZTY_DOMYSLNE, POZIOMY_NAJWYZSZE_STRON, NadpisanieCelu, Strony

OPISY_PORTOW_POCZTY = {
    25: "poczta przychodząca", 465: "wysyłanie przez TLS", 587: "wysyłanie", 993: "odbieranie IMAP przez TLS",
    995: "odbieranie POP3 przez TLS", 143: "odbieranie IMAP", 110: "odbieranie POP3", 4190: "reguły poczty (Sieve)",
}
RODZAJE_GRUP = {"witryny": "witryna", "uslugi": "usluga", "poczta": "poczta", "testowe": "testowa"}
KOD_PRZEKIEROWANIA_DOMYSLNY = 302
TYPY_CELOW = ("https", "poczta")
KODY_PRZEKIEROWANIA_NAZWANE = {"permanent": 301, "temporary": 302}


@dataclass(frozen=True)
class Cel:
    id: str
    nazwa: str
    typ: str
    grupa: str
    rodzaj: str
    host: str
    serwer: str
    sciezka: str = "/"
    port: int | None = None
    protokol: str | None = None
    kody: tuple[int, ...] = (200,)
    przekierowanie: str | None = None
    tresc: str | None = None
    poziom_maks: str = "krytyczny"
    uwaga: str | None = None
    adresy_oczekiwane: tuple[str, ...] = ()

    def do_slownika(self) -> dict[str, Any]:
        return {**asdict(self), "kody": list(self.kody), "adresy_oczekiwane": list(self.adresy_oczekiwane)}

    @staticmethod
    def z_slownika(dane: Any) -> "Cel | None":
        """Cel odczytany z sekcji stanu drugiego serwera albo z zapisu na dysku; None, gdy wpis jest uszkodzony albo nieznanego rodzaju."""
        try:
            cel = Cel(
                id=str(dane["id"]), nazwa=str(dane["nazwa"]), typ=str(dane["typ"]), grupa=str(dane["grupa"]), rodzaj=str(dane["rodzaj"]),
                host=str(dane["host"]), serwer=str(dane["serwer"]), sciezka=str(dane.get("sciezka") or "/"),
                port=int(dane["port"]) if dane.get("port") is not None else None, protokol=dane.get("protokol"),
                kody=tuple(int(k) for k in dane.get("kody") or (200,)), przekierowanie=dane.get("przekierowanie"), tresc=dane.get("tresc"),
                poziom_maks=str(dane.get("poziom_maks") or "krytyczny"), uwaga=dane.get("uwaga"),
                adresy_oczekiwane=tuple(str(a) for a in dane.get("adresy_oczekiwane") or ()),
            )
        except (KeyError, TypeError, ValueError):
            return None
        # Cel z nowszej wersji programu na drugim serwerze (inny typ albo poziom) pominięty, zamiast przerywać cały cykl.
        if cel.typ not in TYPY_CELOW or cel.poziom_maks not in POZIOMY_NAJWYZSZE_STRON or (cel.port is not None and not 1 <= cel.port <= 65535):
            return None
        return cel


@dataclass
class Oczekiwanie:
    kody: tuple[int, ...] = (200,)
    przekierowanie: str | None = None
    tylko_odpowiedz_stala: bool = False


def _kod(tekst: str) -> int | None:
    return int(tekst) if tekst.isascii() and tekst.isdigit() and len(tekst) == 3 else None


def _kod_przekierowania(argumenty: list[str]) -> int:
    for argument in argumenty:
        if argument in KODY_PRZEKIEROWANIA_NAZWANE:
            return KODY_PRZEKIEROWANIA_NAZWANE[argument]
        if (kod := _kod(argument)) is not None:
            return kod
    return KOD_PRZEKIEROWANIA_DOMYSLNY


def _adres_przekierowania(adres: str) -> str:
    """Adres docelowy dla żądania o stronę główną: `{uri}` i `{path}` znaczą wtedy `/`."""
    return adres.replace("{uri}", "/").replace("{path}", "/")


def _warunek_spelniony(d: Dyrektywa, host: str) -> bool | None:
    """Czy warunek dopasowania Caddy jest spełniony przez żądanie GET / z internetu bez dodatkowych nagłówków (None: nie umiemy ocenić)."""
    if d.nazwa == "not":
        if d.podrzedne is not None:
            wewnetrzny = _warunki_spelnione(d.podrzedne, host)
        elif d.argumenty:
            wewnetrzny = _warunek_spelniony(Dyrektywa(d.argumenty[0], d.argumenty[1:]), host)
        else:
            return None
        return None if wewnetrzny is None else not wewnetrzny
    if d.nazwa == "remote_ip" or d.nazwa == "header":
        return False
    if d.nazwa == "path":
        return any(fnmatch.fnmatchcase("/", wzorzec) for wzorzec in d.argumenty)
    if d.nazwa == "host":
        return host in [a.lower() for a in d.argumenty]
    if d.nazwa == "method":
        return "GET" in [a.upper() for a in d.argumenty]
    return None


def _warunki_spelnione(warunki: list[Dyrektywa], host: str) -> bool | None:
    wyniki = [_warunek_spelniony(w, host) for w in warunki]
    if False in wyniki:
        return False
    return None if None in wyniki else True


def _dotyczy_strony_glownej(argumenty: list[str], dopasowania: dict[str, Dyrektywa], host: str) -> bool:
    """Czy dyrektywa z podanymi argumentami obejmuje żądanie GET / z internetu; pierwszy argument może być dopasowaniem."""
    if not argumenty or not argumenty[0].startswith(("@", "/")):
        return True
    if argumenty[0].startswith("/"):
        return fnmatch.fnmatchcase("/", argumenty[0])
    definicja = dopasowania.get(argumenty[0])
    if definicja is None:
        return False
    warunki = definicja.podrzedne if definicja.podrzedne is not None else ([Dyrektywa(definicja.argumenty[0], definicja.argumenty[1:])] if definicja.argumenty else [])
    return _warunki_spelnione(warunki, host) is True


def _bez_dopasowania(argumenty: list[str]) -> list[str]:
    return argumenty[1:] if argumenty and argumenty[0].startswith(("@", "/")) else argumenty


def _oczekiwanie_z_dyrektyw(dyrektywy: list[Dyrektywa], fragmenty: dict[str, list[Dyrektywa]], host: str, glebokosc: int = 0) -> Oczekiwanie | None:
    """Oczekiwanie zapisane wprost w dyrektywach albo None, gdy dyrektywy nie rozstrzygają odpowiedzi na `/`."""
    plaskie = dyrektywy_pierwszego_poziomu(dyrektywy, fragmenty)
    dopasowania = {d.nazwa: d for d in plaskie if d.nazwa.startswith("@")}
    for d in plaskie:
        reszta = _bez_dopasowania(d.argumenty)
        if d.nazwa == "redir" and reszta and _dotyczy_strony_glownej(d.argumenty, dopasowania, host):
            return Oczekiwanie(kody=(_kod_przekierowania(reszta[1:]),), przekierowanie=_adres_przekierowania(reszta[0]))
    if any(d.nazwa in ("basic_auth", "basicauth") and _dotyczy_strony_glownej(d.argumenty, dopasowania, host) for d in plaskie):
        return Oczekiwanie(kody=(401,))
    if glebokosc < 4:
        for d in plaskie:
            if d.nazwa in ("handle", "route") and not d.argumenty and d.podrzedne:
                wewnetrzne = _oczekiwanie_z_dyrektyw(d.podrzedne, fragmenty, host, glebokosc + 1)
                if wewnetrzne is not None:
                    return wewnetrzne
    for d in plaskie:
        if d.nazwa == "respond" and _dotyczy_strony_glownej(d.argumenty, dopasowania, host):
            kod = next((k for k in map(_kod, _bez_dopasowania(d.argumenty)[:2]) if k is not None), 200)
            return Oczekiwanie(kody=(kod,), tylko_odpowiedz_stala=True)
    return None


def oczekiwanie_witryny(dyrektywy: list[Dyrektywa], fragmenty: dict[str, list[Dyrektywa]], host: str) -> Oczekiwanie:
    return _oczekiwanie_z_dyrektyw(dyrektywy, fragmenty, host) or Oczekiwanie()


def host_z_adresu(adres: str) -> tuple[str | None, str] | None:
    """(schemat, host) adresu witryny Caddy; None dla adresów, których nie sprawdzamy (bez nazwy, z gwiazdką, z portem, adres IP)."""
    reszta, schemat = adres.strip(), None
    if "://" in reszta:
        schemat, reszta = reszta.split("://", 1)
    reszta = reszta.split("/", 1)[0]
    host, dwukropek, port = reszta.partition(":")
    if not host or "{" in host or "*" in host or (dwukropek and port != "443") or host == "localhost":
        return None
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return schemat, host.lower()
    return None


def _pasuje(host: str, wzorce: tuple[str, ...]) -> bool:
    return any(fnmatch.fnmatchcase(host, wzorzec) for wzorzec in wzorce)


def _grupa(host: str, ust: Strony) -> str:
    for grupa in ("testowe", "poczta", "uslugi"):
        if _pasuje(host, ust.grupy.get(grupa, ())):
            return grupa
    return "witryny"


def _zastosuj_nadpisania(cel: Cel, nadpisania: tuple[NadpisanieCelu, ...]) -> Cel:
    wynik = cel
    for n in nadpisania:
        if not fnmatch.fnmatchcase(cel.host, n.host):
            continue
        zmiany: dict[str, Any] = {}
        if n.kody is not None:
            zmiany["kody"] = n.kody
        if n.przekierowanie is not None:
            zmiany["przekierowanie"] = n.przekierowanie
        if n.tresc is not None:
            zmiany["tresc"] = n.tresc
        if n.grupa is not None:
            zmiany.update(grupa=n.grupa, rodzaj=RODZAJE_GRUP[n.grupa])
        if n.poziom_maks is not None:
            zmiany["poziom_maks"] = n.poziom_maks
        if n.nazwa is not None:
            zmiany["nazwa"] = n.nazwa
        wynik = Cel(**{**asdict(wynik), "kody": wynik.kody, "adresy_oczekiwane": wynik.adresy_oczekiwane, **zmiany})
    return wynik


def _cel_https(host: str, oczekiwanie: Oczekiwanie, serwer: str, adresy: tuple[str, ...], ust: Strony) -> Cel:
    grupa = _grupa(host, ust)
    rodzaj = RODZAJE_GRUP[grupa]
    if oczekiwanie.tylko_odpowiedz_stala and oczekiwanie.kody == (404,) and grupa != "poczta":
        grupa, rodzaj = "testowe", "zaparkowana"
    poziom = "informacja" if grupa == "testowe" else "krytyczny"
    return Cel(
        id=f"https:{host}", nazwa=host, typ="https", grupa=grupa, rodzaj=rodzaj, host=host, serwer=serwer, kody=oczekiwanie.kody,
        przekierowanie=oczekiwanie.przekierowanie, poziom_maks=poziom, adresy_oczekiwane=adresy,
    )


def hosty_konfiguracji(konfiguracja: Konfiguracja) -> set[str]:
    """Wszystkie nazwy https obsługiwane przez Caddy, także wyłączone ze sprawdzania w ustawieniach."""
    return {r[1] for w in konfiguracja.witryny for a in w.adresy if (r := host_z_adresu(a)) is not None and r[0] != "http"}


def hosty_petli(tresc_hosts: str) -> frozenset[str]:
    """Nazwy, które plik hosts tego serwera kieruje na adres pętli zwrotnej (127.0.0.0/8, ::1): witryny tylko dla procesów tego serwera
    (np. adres dawnego proxy sanityzującego na nexusie, do usunięcia), z internetu z założenia nieosiągalne — nie są celami sprawdzania z zewnątrz."""
    nazwy: set[str] = set()
    for wiersz in tresc_hosts.splitlines():
        czesci = wiersz.split("#", 1)[0].split()
        if len(czesci) < 2:
            continue
        try:
            petla = ipaddress.ip_address(czesci[0]).is_loopback
        except ValueError:
            continue
        if petla:
            nazwy.update(n.lower() for n in czesci[1:])
    return frozenset(nazwy)


def cele_z_caddy(konfiguracja: Konfiguracja, serwer: str, adresy_wlasne: tuple[str, ...], ust: Strony,
                 hosty_lokalne: frozenset[str] = frozenset()) -> list[Cel]:
    """Strony z konfiguracji Caddy (witryny https; bloki `http://` to tylko przekierowania pomocnicze), bez wyłączonych w ustawieniach
    i bez nazw, które plik hosts serwera kieruje na pętlę zwrotną (`hosty_lokalne`, patrz `hosty_petli`)."""
    cele: dict[str, Cel] = {}
    for witryna in konfiguracja.witryny:
        for adres in witryna.adresy:
            rozbity = host_z_adresu(adres)
            if rozbity is None or rozbity[0] == "http" or rozbity[1] in cele:
                continue
            host = rozbity[1]
            if _pasuje(host, ust.wylaczone) or host in hosty_lokalne:
                continue
            oczekiwanie = oczekiwanie_witryny(witryna.dyrektywy, konfiguracja.fragmenty, host)
            cele[host] = _zastosuj_nadpisania(_cel_https(host, oczekiwanie, serwer, adresy_wlasne, ust), ust.nadpisania)
    return list(cele.values())


def cele_dodatkowe(serwer: str, adresy_wlasne: tuple[str, ...], ust: Strony) -> list[Cel]:
    wynik = []
    for d in ust.dodatkowe:
        if d.typ == "https":
            adres = urlsplit(d.adres or "")
            sciezka = adres.path or "/"
            wynik.append(Cel(
                id=f"https:{d.host}{'' if sciezka == '/' else sciezka}", nazwa=d.nazwa, typ="https", grupa=d.grupa, rodzaj=RODZAJE_GRUP[d.grupa], host=d.host, serwer=serwer,
                sciezka=sciezka, port=adres.port, kody=d.kody, przekierowanie=d.przekierowanie, tresc=d.tresc,
                poziom_maks="informacja" if d.grupa == "testowe" else "krytyczny", adresy_oczekiwane=adresy_wlasne,
            ))
        else:
            protokol = d.protokol or PORTY_POCZTY_DOMYSLNE.get(d.port or 0, "tcp")
            wynik.append(Cel(
                id=f"{d.typ}:{d.host}:{d.port}", nazwa=d.nazwa, typ="poczta", grupa=d.grupa, rodzaj=RODZAJE_GRUP[d.grupa], host=d.host, serwer=serwer, port=d.port,
                protokol=protokol, poziom_maks="informacja" if d.grupa == "testowe" else "krytyczny", adresy_oczekiwane=adresy_wlasne,
            ))
    return wynik


# Sufiksy publiczne dwuczłonowe: `firma.co.uk` jest domeną klienta, ale `co.uk` to cudza strefa — pytanie jej o MX i A nic nie mówi o naszych
# serwerach, a błąd DNS takiej strefy trafiał do ostrzeżeń stanu (D-24). Jawna lista `strony.domeny_poczty` to zadłużenie (P1 §8).
SUFIKSY_PUBLICZNE = frozenset({
    "co.uk", "org.uk", "me.uk", "ac.uk", "gov.uk", "com.pl", "org.pl", "net.pl", "edu.pl", "gov.pl", "biz.pl", "info.pl",
    "com.au", "net.au", "org.au", "co.jp", "co.nz", "com.br", "co.za", "com.tr",
})


def _nadrzedne(host: str) -> list[str]:
    """Nazwa i jej domeny nadrzędne do dwóch etykiet włącznie (`a.b.pl` → `a.b.pl`, `b.pl`) bez sufiksów publicznych (`co.uk`, `com.pl`)."""
    etykiety = host.split(".")
    return [n for n in (".".join(etykiety[i:]) for i in range(len(etykiety) - 1)) if n not in SUFIKSY_PUBLICZNE]


def _adresy(resolwer: Resolwer, nazwa: str) -> set[str]:
    return {str(a) for a in resolwer.rozwiaz(nazwa, "A")}


def cele_poczty_i_domen(
    resolwer: Resolwer, hosty_stron: set[str], serwer: str, adresy_wlasne: tuple[str, ...], ust: Strony,
) -> tuple[list[Cel], list[str]]:
    """Porty pocztowe hostów z rekordów MX domen tego serwera oraz domeny wskazujące na ten serwer bez witryny w Caddy.

    Zwraca cele i ostrzeżenia o domenach, których DNS nie odpowiedział (te domeny są wtedy pomijane w tym obiegu).
    """
    wlasne = set(adresy_wlasne)
    kandydaci = sorted({n for h in hosty_stron for n in _nadrzedne(h)})
    hosty_poczty: dict[str, None] = {}
    domeny_bez_witryny: list[str] = []
    ostrzezenia: list[str] = []
    for domena in kandydaci:
        try:
            for mx in sorted((r for r in resolwer.rozwiaz(domena, "MX") if isinstance(r, RekordMx)), key=lambda r: r.priorytet):
                if mx.host not in hosty_poczty and _adresy(resolwer, mx.host) & wlasne:
                    hosty_poczty[mx.host] = None
            if domena not in hosty_stron and _adresy(resolwer, domena) & wlasne and not _pasuje(domena, ust.wylaczone):
                domeny_bez_witryny.append(domena)
        except BladDns as blad:
            ostrzezenia.append(f"DNS domeny {domena}: {blad}")
    cele: list[Cel] = []
    for host in hosty_poczty:
        if _pasuje(host, ust.wylaczone):
            continue
        porty = list(ust.poczta_porty_oczekiwane)
        for wzorzec, dodatkowe in ust.poczta_porty_dodatkowe.items():
            if fnmatch.fnmatchcase(host, wzorzec):
                porty.extend(p for p in dodatkowe if p not in porty)
        for port in porty:
            cele.append(Cel(
                id=f"poczta:{host}:{port}", nazwa=f"{host}, port {port} ({OPISY_PORTOW_POCZTY.get(port, 'poczta')})", typ="poczta", grupa="poczta", rodzaj="poczta",
                host=host, serwer=serwer, port=port, protokol=PORTY_POCZTY_DOMYSLNE.get(port, "tcp"), adresy_oczekiwane=adresy_wlasne,
            ))
    for domena in domeny_bez_witryny:
        cele.append(Cel(
            id=f"https:{domena}", nazwa=domena, typ="https", grupa="witryny", rodzaj="domena", host=domena, serwer=serwer, poziom_maks="informacja",
            adresy_oczekiwane=adresy_wlasne,
            uwaga="Domena wskazuje na ten serwer, ale konfiguracja Caddy nie ma dla niej witryny, więc strona pod tym adresem się nie otworzy.",
        ))
    return cele, ostrzezenia
