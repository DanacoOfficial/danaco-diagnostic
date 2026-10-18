"""Operacje zarządzania pocztą na serwerze pocztowym: domeny, konta, aliasy, limity, hasła i podgląd skrzynek.

Uruchamiane jako `danaco-diagnostic poczta <operacja> -` (parametry JSON w pierwszym wierszu wejścia) z uprawnieniami roota na serwerze, na którym działa
Stalwart (polecenie zleca serwer naprawczy: lokalnie przez `systemd-run`, na innym serwerze przez SSH). Wynik to JSON na stdout;
pobranie załącznika wypisuje wiersz JSON z nazwą i rozmiarem, a po nim surowe bajty. Odmowa: JSON `{"kod", "komunikat"}` na stderr
i kod wyjścia 2. Hasła kont istnieją tylko w żądaniu do serwera pocztowego i w odpowiedzi na utworzenie konta lub zmianę hasła,
gdy program je wygenerował; do dzienników nie trafiają.
"""

import json
import re
import secrets
import string
import sys
from typing import Any, BinaryIO

from .stalwart import KlientStalwart
from ...uwierzytelnianie import BladAkcji

KOD_ODMOWY = 2
KOMUNIKAT_USZKODZONYCH_DANYCH = "Dane żądania są uszkodzone. Odśwież stronę i spróbuj jeszcze raz."
# Wzorce całych wartości: sprawdzane `fullmatch`, a koniec to `\Z` (nie `$`, który dopasowuje się przed końcowym znakiem nowego wiersza).
NAZWA_KONTA = re.compile(r"^[a-z0-9](?:[a-z0-9._+-]{0,62}[a-z0-9])?\Z")
NAZWA_DOMENY = re.compile(r"^(?=.{4,253}\Z)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}\Z")
IDENTYFIKATOR = re.compile(r"^[A-Za-z0-9_-]{1,64}\Z")
IDENTYFIKATOR_BLOBU = re.compile(r"^[A-Za-z0-9_-]{1,255}\Z")
MIN_DLUGOSC_HASLA = 12
MAKS_DLUGOSC_HASLA = 128
DLUGOSC_HASLA_GENEROWANEGO = 20
MAKS_LIMIT_B = 10 * 1024 ** 4
MAKS_OPIS = 200
MAKS_WIADOMOSCI_NA_STRONE = 100
MAKS_TRESC_WIADOMOSCI_B = 1_000_000
MAKS_ZALACZNIK_B = 100 * 1024 ** 2
KOLEJNOSC_ROL_FOLDERU = {"inbox": 0, "drafts": 1, "sent": 2, "junk": 3, "trash": 4}
WLASCIWOSCI_DOMENY = ["name", "isEnabled", "description", "catchAllAddress", "createdAt"]
WLASCIWOSCI_LISTY_WIADOMOSCI = ["from", "to", "subject", "receivedAt", "size", "keywords", "hasAttachment"]
WLASCIWOSCI_WIADOMOSCI = [
    "from", "to", "cc", "replyTo", "subject", "receivedAt", "sentAt", "size", "keywords", "htmlBody", "textBody", "attachments", "bodyValues",
]
RODZAJE_REKORDOW_DNS = (
    ("mx", lambda n, t, w: t == "MX"),
    ("spf", lambda n, t, w: t == "TXT" and w.lower().startswith("v=spf1")),
    ("dkim", lambda n, t, w: "._domainkey." in n),
    ("dmarc", lambda n, t, w: n.startswith("_dmarc.")),
    ("dane", lambda n, t, w: t == "TLSA"),
    ("usluga", lambda n, t, w: t == "SRV"),
)


def _blad(kod: str, komunikat: str) -> BladAkcji:
    return BladAkcji(kod, komunikat)


def _tekst(p: dict[str, Any], pole: str) -> str:
    wartosc = p.get(pole)
    if not isinstance(wartosc, str) or not wartosc.strip():
        raise _blad("dane-niepoprawne", f"Brakuje pola „{pole}”.")
    return wartosc.strip()


def _identyfikator(p: dict[str, Any], pole: str) -> str:
    wartosc = p.get(pole)
    if not isinstance(wartosc, str) or not IDENTYFIKATOR.fullmatch(wartosc):
        raise _blad("dane-niepoprawne", f"Pole „{pole}” ma niepoprawny identyfikator.")
    return wartosc


def _identyfikator_blobu(p: dict[str, Any]) -> str:
    wartosc = p.get("blob")
    if not isinstance(wartosc, str) or not IDENTYFIKATOR_BLOBU.fullmatch(wartosc):
        raise _blad("dane-niepoprawne", "Nie rozpoznano załącznika.")
    return wartosc


def _opis(p: dict[str, Any]) -> str | None:
    opis = p.get("opis")
    if opis is None or opis == "":
        return None
    if not isinstance(opis, str) or len(opis.strip()) > MAKS_OPIS or any(ord(z) < 32 for z in opis):
        raise _blad("dane-niepoprawne", f"Opis może mieć najwyżej {MAKS_OPIS} znaków i musi być w jednym wierszu.")
    return opis.strip() or None


def _limit(p: dict[str, Any]) -> int | None:
    limit = p.get("limit_b")
    if limit is None:
        return None
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAKS_LIMIT_B:
        raise _blad("dane-niepoprawne", "Limit skrzynki musi być liczbą bajtów większą od zera.")
    return limit


def generuj_haslo() -> str:
    znaki = string.ascii_letters + string.digits
    while True:
        haslo = "".join(secrets.choice(znaki) for _ in range(DLUGOSC_HASLA_GENEROWANEGO))
        if any(z.islower() for z in haslo) and any(z.isupper() for z in haslo) and any(z.isdigit() for z in haslo):
            return haslo


def _haslo(p: dict[str, Any]) -> tuple[str, bool]:
    """Hasło z żądania albo nowo wygenerowane; drugi element mówi, czy program je wygenerował (tylko wtedy wraca do strony)."""
    haslo = p.get("haslo")
    if haslo is None or haslo == "":
        return generuj_haslo(), True
    if not isinstance(haslo, str) or not MIN_DLUGOSC_HASLA <= len(haslo) <= MAKS_DLUGOSC_HASLA or any(ord(z) < 32 for z in haslo):
        raise _blad("haslo-za-krotkie", f"Hasło musi mieć od {MIN_DLUGOSC_HASLA} do {MAKS_DLUGOSC_HASLA} znaków.")
    return haslo, False


# --- odczyt ----------------------------------------------------------------------------------------------


def _alias_widok(alias: dict[str, Any], domeny: dict[str, str]) -> dict[str, Any]:
    domena = domeny.get(str(alias.get("domainId")), "")
    return {"nazwa": alias.get("name"), "domena_id": alias.get("domainId"), "adres": f"{alias.get('name')}@{domena}", "wlaczony": alias.get("enabled") is not False}


def _wylaczone(konto: dict[str, Any]) -> bool:
    uprawnienia = konto.get("permissions") or {}
    return bool((uprawnienia.get("disabledPermissions") or {}).get("authenticate"))


def _administracyjne(konto: dict[str, Any], uzytkownik: str, adres: str) -> bool:
    """Konto, którego nie zmienia się ze strony: to, którego używa diagnostyka (po nazwie z ustawień), oraz każde z rolą inną niż
    zwykły użytkownik albo z własnymi uprawnieniami (pełny zestaw: rola, uprawnienia dodane i zastępujące)."""
    if uzytkownik.lower() in (str(konto.get("name") or "").lower(), adres.lower()):
        return True
    uprawnienia = konto.get("permissions") or {}
    return (konto.get("roles") or {}).get("@type", "User") != "User" or uprawnienia.get("@type") == "Replace" or bool(uprawnienia.get("enabledPermissions"))


def _konto_widok(konto: dict[str, Any], domeny: dict[str, str], uzytkownik: str = "") -> dict[str, Any]:
    aliasy = [_alias_widok(a, domeny) for _, a in sorted((konto.get("aliases") or {}).items(), key=lambda x: str(x[0])) if isinstance(a, dict)]
    limit = (konto.get("quotas") or {}).get("maxDiskQuota")
    return {
        "id": konto["id"],
        "adres": konto.get("emailAddress") or f"{konto.get('name')}@{domeny.get(str(konto.get('domainId')), '')}",
        "nazwa": konto.get("name"),
        "opis": konto.get("description"),
        "domena_id": konto.get("domainId"),
        "rodzaj": "grupa" if konto.get("@type") == "Group" else "uzytkownik",
        "administrator": _administracyjne(konto, uzytkownik, konto.get("emailAddress") or f"{konto.get('name')}@{domeny.get(str(konto.get('domainId')), '')}"),
        "rozmiar_b": konto.get("usedDiskQuota") if isinstance(konto.get("usedDiskQuota"), int) else 0,
        "limit_b": limit if isinstance(limit, int) else None,
        "aliasy": aliasy,
        "wylaczone": _wylaczone(konto),
        "utworzono": konto.get("createdAt"),
    }


def _domeny(klient: KlientStalwart) -> list[dict[str, Any]]:
    return klient.wszystkie("x:Domain", WLASCIWOSCI_DOMENY)


def _konta(klient: KlientStalwart) -> list[dict[str, Any]]:
    return klient.wszystkie("x:Account", ["name", "domainId", "description", "roles", "permissions", "quotas", "aliases", "usedDiskQuota", "emailAddress", "createdAt", "@type"])


def przeglad(klient: KlientStalwart, _: dict[str, Any]) -> dict[str, Any]:
    domeny = _domeny(klient)
    nazwy = {d["id"]: d["name"] for d in domeny}
    konta = [_konto_widok(k, nazwy, klient.uzytkownik) for k in _konta(klient)]
    return {"domeny": [
        {"id": d["id"], "nazwa": d["name"], "wlaczona": d.get("isEnabled") is not False, "opis": d.get("description"), "utworzono": d.get("createdAt"),
         "catch_all": d.get("catchAllAddress"), "konta": sorted((k for k in konta if k["domena_id"] == d["id"]), key=lambda k: k["adres"])}
        for d in sorted(domeny, key=lambda d: d["name"])
    ]}


def _tresc_txt(czesci: list[str]) -> str:
    return "".join(c[1:-1].replace('\\"', '"') if c.startswith('"') and c.endswith('"') and len(c) >= 2 else c for c in czesci)


def rekordy_strefy(tekst: str) -> list[dict[str, str]]:
    """Plik strefy DNS ze Stalwarta (wartości w nawiasach mogą zajmować kilka wierszy) jako lista rekordów."""
    wiersze: list[str] = []
    bufor: str | None = None
    for surowy in tekst.splitlines():
        wiersz = surowy.strip()
        if bufor is not None:
            bufor += " " + wiersz
            if ")" in wiersz:
                wiersze.append(bufor)
                bufor = None
        elif "(" in wiersz and ")" not in wiersz:
            bufor = wiersz
        elif wiersz:
            wiersze.append(wiersz)
    rekordy = []
    for wiersz in wiersze:
        czesci = re.findall(r'"(?:[^"\\]|\\.)*"|[^\s()]+', wiersz)
        if len(czesci) < 4 or czesci[1].upper() != "IN":
            continue
        nazwa, typ, reszta = czesci[0].rstrip(".").lower(), czesci[2].upper(), czesci[3:]
        wartosc = _tresc_txt(reszta) if typ == "TXT" else " ".join(reszta)
        rodzaj = next((r for r, test in RODZAJE_REKORDOW_DNS if test(nazwa, typ, wartosc)), "inne")
        rekordy.append({"rodzaj": rodzaj, "nazwa": nazwa, "typ": typ, "wartosc": wartosc})
    return rekordy


def domena_dns(klient: KlientStalwart, p: dict[str, Any]) -> dict[str, Any]:
    identyfikator = _identyfikator(p, "id")
    wynik = klient.wywolaj([["x:Domain/get", {"accountId": klient.konto_zarzadzania, "ids": [identyfikator], "properties": ["name", "dnsZoneFile"]}]])[0]
    lista = wynik.get("list") or []
    if not lista:
        raise _blad("domena-nieznana", "Nie ma takiej domeny na serwerze pocztowym.")
    rekordy = rekordy_strefy(str(lista[0].get("dnsZoneFile") or ""))
    rodzaje = {r["rodzaj"] for r in rekordy}
    return {"domena": lista[0]["name"], "rekordy": rekordy, "brakuje": [r for r in ("mx", "spf", "dkim", "dmarc") if r not in rodzaje]}


# --- zmiany kont -----------------------------------------------------------------------------------------


def _konto(klient: KlientStalwart, identyfikator: str) -> dict[str, Any]:
    """Konto do zmiany. Konto administracyjne, którego używa diagnostyka, nie jest odrzucane: strona konta ostrzega, że zmiana jego hasła,
    wyłączenie albo usunięcie odetnie diagnostykę od serwera pocztowego, a decyzję zostawia właścicielowi."""
    konta = klient.wywolaj([["x:Account/get", {"accountId": klient.konto_zarzadzania, "ids": [identyfikator]}]])[0].get("list") or []
    if not konta:
        raise _blad("konto-nieznane", "Nie ma takiego konta na serwerze pocztowym.")
    return konta[0]


def _adres_konta(klient: KlientStalwart, konto: dict[str, Any]) -> str:
    if konto.get("emailAddress"):
        return str(konto["emailAddress"])
    domena = next((d["name"] for d in _domeny(klient) if d["id"] == konto.get("domainId")), "")
    return f"{konto.get('name')}@{domena}"


def _zajete_adresy(klient: KlientStalwart) -> set[str]:
    domeny = {d["id"]: d["name"] for d in _domeny(klient)}
    adresy: set[str] = set()
    for konto in _konta(klient):
        widok = _konto_widok(konto, domeny, klient.uzytkownik)
        adresy.add(widok["adres"].lower())
        adresy.update(a["adres"].lower() for a in widok["aliasy"])
    return adresy


def _domena_po_id(klient: KlientStalwart, identyfikator: str) -> dict[str, Any]:
    domena = next((d for d in _domeny(klient) if d["id"] == identyfikator), None)
    if domena is None:
        raise _blad("domena-nieznana", "Nie ma takiej domeny na serwerze pocztowym.")
    return domena


def _nazwa_lokalna(p: dict[str, Any], pole: str = "nazwa") -> str:
    nazwa = _tekst(p, pole).lower()
    if not NAZWA_KONTA.fullmatch(nazwa):
        raise _blad("nazwa-niepoprawna", "Nazwa przed @ może mieć małe litery, cyfry oraz znaki . _ + - i musi zaczynać oraz kończyć się literą lub cyfrą.")
    return nazwa


def konto_utworz(klient: KlientStalwart, p: dict[str, Any]) -> dict[str, Any]:
    nazwa = _nazwa_lokalna(p)
    domena = _domena_po_id(klient, _identyfikator(p, "domena_id"))
    opis, limit = _opis(p), _limit(p)
    haslo, wygenerowane = _haslo(p)
    adres = f"{nazwa}@{domena['name']}"
    if adres in _zajete_adresy(klient):
        raise _blad("nazwa-zajeta", f"Adres {adres} jest już zajęty przez konto albo alias.")
    nowe: dict[str, Any] = {
        "@type": "User", "name": nazwa, "domainId": domena["id"], "roles": {"@type": "User"},
        "credentials": {"0": {"@type": "Password", "secret": haslo}},
    }
    if opis:
        nowe["description"] = opis
    if limit is not None:
        nowe["quotas"] = {"maxDiskQuota": limit}
    wynik = klient.zmien("x:Account", create={"n1": nowe})
    return {"id": wynik["created"]["n1"]["id"], "adres": adres, "haslo": haslo if wygenerowane else None}


def konto_haslo(klient: KlientStalwart, p: dict[str, Any]) -> dict[str, Any]:
    konto = _konto(klient, _identyfikator(p, "id"))
    haslo, wygenerowane = _haslo(p)
    klucz = next((k for k, c in (konto.get("credentials") or {}).items() if isinstance(c, dict) and c.get("@type") == "Password"), None)
    if klucz is None:
        raise _blad("konto-chronione", "To konto nie ma hasła, które można zmienić z tej strony.")
    klient.zmien("x:Account", update={konto["id"]: {f"credentials/{klucz}/secret": haslo}})
    return {"id": konto["id"], "adres": _adres_konta(klient, konto), "haslo": haslo if wygenerowane else None}


def konto_limit(klient: KlientStalwart, p: dict[str, Any]) -> dict[str, Any]:
    konto = _konto(klient, _identyfikator(p, "id"))
    limit = _limit(p)
    inne = {k: v for k, v in (konto.get("quotas") or {}).items() if k != "maxDiskQuota"}
    klient.zmien("x:Account", update={konto["id"]: {"quotas": {**inne, **({"maxDiskQuota": limit} if limit is not None else {})}}})
    return {"id": konto["id"], "adres": _adres_konta(klient, konto), "limit_b": limit}


def _zmien_aliasy(klient: KlientStalwart, konto: dict[str, Any], aliasy: dict[str, Any]) -> None:
    klient.zmien("x:Account", update={konto["id"]: {"aliases": aliasy}})


def alias_dodaj(klient: KlientStalwart, p: dict[str, Any]) -> dict[str, Any]:
    konto = _konto(klient, _identyfikator(p, "id"))
    nazwa = _nazwa_lokalna(p)
    domena = _domena_po_id(klient, _identyfikator(p, "domena_id"))
    adres = f"{nazwa}@{domena['name']}"
    if adres in _zajete_adresy(klient):
        raise _blad("nazwa-zajeta", f"Adres {adres} jest już zajęty przez konto albo alias.")
    aliasy = dict(konto.get("aliases") or {})
    numer = str(max((int(k) for k in aliasy if str(k).isdigit()), default=-1) + 1)
    aliasy[numer] = {"enabled": True, "name": nazwa, "domainId": domena["id"], "description": None}
    _zmien_aliasy(klient, konto, aliasy)
    return {"id": konto["id"], "adres": _adres_konta(klient, konto), "alias": adres}


def alias_usun(klient: KlientStalwart, p: dict[str, Any]) -> dict[str, Any]:
    konto = _konto(klient, _identyfikator(p, "id"))
    nazwa, domena_id = _nazwa_lokalna(p), _identyfikator(p, "domena_id")
    aliasy = dict(konto.get("aliases") or {})
    klucz = next((k for k, a in aliasy.items() if isinstance(a, dict) and a.get("name") == nazwa and a.get("domainId") == domena_id), None)
    if klucz is None:
        raise _blad("alias-nieznany", "To konto nie ma takiego aliasu.")
    domena = _domena_po_id(klient, domena_id)
    del aliasy[klucz]
    _zmien_aliasy(klient, konto, aliasy)
    return {"id": konto["id"], "adres": _adres_konta(klient, konto), "alias": f"{nazwa}@{domena['name']}"}


def konto_wlacz(klient: KlientStalwart, p: dict[str, Any]) -> dict[str, Any]:
    """Wyłączone konto nie może się zalogować (poczta, IMAP, JMAP), ale nadal przyjmuje wiadomości."""
    konto = _konto(klient, _identyfikator(p, "id"))
    wlaczone = p.get("wlaczone")
    if not isinstance(wlaczone, bool):
        raise _blad("dane-niepoprawne", "Pole „wlaczone” musi mieć wartość true albo false.")
    uprawnienia = konto.get("permissions") or {"@type": "Inherit"}
    if uprawnienia.get("@type") not in ("Inherit", "Merge"):
        raise _blad("konto-chronione", "To konto ma własny zestaw uprawnień, którego nie zmienia się z tej strony.")
    zablokowane = dict(uprawnienia.get("disabledPermissions") or {})
    if wlaczone:
        zablokowane.pop("authenticate", None)
    else:
        zablokowane["authenticate"] = True
    dozwolone = dict(uprawnienia.get("enabledPermissions") or {})
    nowe = {"@type": "Merge", "enabledPermissions": dozwolone, "disabledPermissions": zablokowane} if zablokowane or dozwolone else {"@type": "Inherit"}
    klient.zmien("x:Account", update={konto["id"]: {"permissions": nowe}})
    return {"id": konto["id"], "adres": _adres_konta(klient, konto), "wlaczone": wlaczone}


def konto_usun(klient: KlientStalwart, p: dict[str, Any]) -> dict[str, Any]:
    konto = _konto(klient, _identyfikator(p, "id"))
    adres = _adres_konta(klient, konto)
    klient.zmien("x:Account", destroy=[konto["id"]])
    return {"id": konto["id"], "adres": adres}


def domena_dodaj(klient: KlientStalwart, p: dict[str, Any]) -> dict[str, Any]:
    nazwa = _tekst(p, "nazwa").lower()
    if not NAZWA_DOMENY.fullmatch(nazwa):
        raise _blad("nazwa-niepoprawna", "Nazwa domeny jest niepoprawna (np. przyklad.pl).")
    if any(d["name"] == nazwa for d in _domeny(klient)):
        raise _blad("nazwa-zajeta", f"Domena {nazwa} już jest na serwerze pocztowym.")
    nowa: dict[str, Any] = {"name": nazwa, "isEnabled": True}
    opis = _opis(p)
    if opis:
        nowa["description"] = opis
    wynik = klient.zmien("x:Domain", create={"n1": nowa})
    return {"id": wynik["created"]["n1"]["id"], "nazwa": nazwa}


def domena_usun(klient: KlientStalwart, p: dict[str, Any]) -> dict[str, Any]:
    domena = _domena_po_id(klient, _identyfikator(p, "id"))
    for konto in _konta(klient):
        if konto.get("domainId") == domena["id"] or any(isinstance(a, dict) and a.get("domainId") == domena["id"] for a in (konto.get("aliases") or {}).values()):
            raise _blad("domena-niepusta", "Domena ma jeszcze konta albo aliasy. Usuń je najpierw.")
    klient.zmien("x:Domain", destroy=[domena["id"]])
    return {"id": domena["id"], "nazwa": domena["name"]}


# --- podgląd skrzynki ------------------------------------------------------------------------------------


def _adresy(lista: Any) -> list[dict[str, Any]]:
    return [{"nazwa": a.get("name"), "adres": a.get("email")} for a in (lista or []) if isinstance(a, dict)]


def _skrzynka(klient: KlientStalwart, p: dict[str, Any]) -> str:
    """Identyfikator istniejącego konta: Stalwart na nieznane konto odpowiada pustą skrzynką, nie błędem."""
    konto = _identyfikator(p, "konto")
    if not klient.wywolaj([["x:Account/get", {"accountId": klient.konto_zarzadzania, "ids": [konto], "properties": ["name"]}]])[0].get("list"):
        raise _blad("konto-nieznane", "Nie ma takiego konta na serwerze pocztowym.")
    return konto


def foldery(klient: KlientStalwart, p: dict[str, Any]) -> dict[str, Any]:
    konto = _skrzynka(klient, p)
    lista = klient.wywolaj([["Mailbox/get", {"accountId": konto, "ids": None, "properties": ["name", "role", "totalEmails", "unreadEmails", "parentId"]}]])[0].get("list") or []
    po_rodzicu: dict[Any, list[dict[str, Any]]] = {}
    for f in lista:
        po_rodzicu.setdefault(f.get("parentId"), []).append(f)
    wynik: list[dict[str, Any]] = []

    def dodaj(rodzic: Any, glebokosc: int) -> None:
        for f in sorted(po_rodzicu.get(rodzic, []), key=lambda x: (KOLEJNOSC_ROL_FOLDERU.get(x.get("role"), 9), str(x.get("name")).lower())):
            wynik.append({"id": f["id"], "nazwa": f.get("name"), "rola": f.get("role"), "wiadomosci": f.get("totalEmails", 0),
                          "nieprzeczytane": f.get("unreadEmails", 0), "glebokosc": glebokosc})
            dodaj(f["id"], glebokosc + 1)

    dodaj(None, 0)
    return {"foldery": wynik}


def wiadomosci(klient: KlientStalwart, p: dict[str, Any]) -> dict[str, Any]:
    folder = _identyfikator(p, "folder")
    konto = _skrzynka(klient, p)
    pozycja, limit = p.get("pozycja", 0), p.get("limit", 50)
    if any(isinstance(x, bool) or not isinstance(x, int) for x in (pozycja, limit)) or pozycja < 0 or not 1 <= limit <= MAKS_WIADOMOSCI_NA_STRONE:
        raise _blad("dane-niepoprawne", "Pozycja lub liczba wiadomości jest niepoprawna.")
    filtr: dict[str, Any] = {"inMailbox": folder}
    szukaj = p.get("szukaj")
    if isinstance(szukaj, str) and szukaj.strip():
        filtr["text"] = szukaj.strip()[:200]
    zapytanie, lista = klient.wywolaj([
        ["Email/query", {"accountId": konto, "filter": filtr, "sort": [{"property": "receivedAt", "isAscending": False}], "position": pozycja, "limit": limit, "calculateTotal": True}],
        ["Email/get", {"accountId": konto, "#ids": {"resultOf": "0", "name": "Email/query", "path": "/ids"}, "properties": WLASCIWOSCI_LISTY_WIADOMOSCI}],
    ])
    return {"razem": zapytanie.get("total", len(lista.get("list") or [])), "pozycja": pozycja, "wiadomosci": [
        {"id": m["id"], "od": _adresy(m.get("from")), "do": _adresy(m.get("to")), "temat": m.get("subject") or "", "data": m.get("receivedAt"),
         "rozmiar_b": m.get("size", 0), "nieprzeczytana": "$seen" not in (m.get("keywords") or {}), "zalaczniki": bool(m.get("hasAttachment"))}
        for m in lista.get("list") or []
    ]}


def wiadomosc(klient: KlientStalwart, p: dict[str, Any]) -> dict[str, Any]:
    identyfikator = _identyfikator(p, "id")
    konto = _skrzynka(klient, p)
    wynik = klient.wywolaj([["Email/get", {
        "accountId": konto, "ids": [identyfikator], "properties": WLASCIWOSCI_WIADOMOSCI, "fetchHTMLBodyValues": True, "fetchTextBodyValues": True,
        "maxBodyValueBytes": MAKS_TRESC_WIADOMOSCI_B,
    }]])[0]
    lista = wynik.get("list") or []
    if not lista:
        raise _blad("wiadomosc-nieznana", "Nie ma takiej wiadomości w tej skrzynce.")
    m = lista[0]
    wartosci = m.get("bodyValues") or {}

    def zloz(czesci: Any, typ: str) -> tuple[str | None, bool]:
        wybrane = [c for c in czesci or [] if c.get("type") == typ]
        if not wybrane:
            return None, False
        return "\n".join(str((wartosci.get(c.get("partId")) or {}).get("value", "")) for c in wybrane), any((wartosci.get(c.get("partId")) or {}).get("isTruncated") for c in wybrane)

    html, obciete_html = zloz(m.get("htmlBody"), "text/html")
    tekst, obciete_tekst = zloz(m.get("textBody"), "text/plain")
    return {
        "id": m["id"], "od": _adresy(m.get("from")), "do": _adresy(m.get("to")), "kopia": _adresy(m.get("cc")), "odpowiedz_do": _adresy(m.get("replyTo")),
        "temat": m.get("subject") or "", "data": m.get("receivedAt"), "wyslano": m.get("sentAt"), "rozmiar_b": m.get("size", 0),
        "nieprzeczytana": "$seen" not in (m.get("keywords") or {}), "html": html, "tekst": tekst, "obciete": obciete_html or obciete_tekst,
        "zalaczniki": [{"blob": a.get("blobId"), "nazwa": a.get("name") or "zalacznik", "typ": a.get("type") or "application/octet-stream", "rozmiar_b": a.get("size", 0)}
                       for a in m.get("attachments") or [] if a.get("blobId")],
    }


def zalacznik(klient: KlientStalwart, p: dict[str, Any], wyjscie: BinaryIO) -> None:
    konto, blob = _identyfikator(p, "konto"), _identyfikator_blobu(p)
    nazwa = p.get("nazwa") if isinstance(p.get("nazwa"), str) and p["nazwa"] else "zalacznik"
    typ = p.get("typ") if isinstance(p.get("typ"), str) and p["typ"] else "application/octet-stream"
    strumien, rozmiar = klient.pobierz_zalacznik(konto, blob, nazwa, typ)
    try:
        if rozmiar is None:
            # Bez `Content-Length` nie da się sprawdzić limitu przed wysłaniem ani podać rozmiaru stronie.
            raise _blad("stalwart-blad", "Serwer poczty nie podał rozmiaru załącznika — pobierz go z programu pocztowego.")
        if rozmiar > MAKS_ZALACZNIK_B:
            raise _blad("za-duzy", "Załącznik jest za duży, żeby pobrać go ze strony.")
        wyjscie.write(json.dumps({"nazwa": nazwa, "rozmiar": rozmiar, "typ": typ}, ensure_ascii=False).encode() + b"\n")
        while kawalek := strumien.read(1024 * 1024):
            wyjscie.write(kawalek)
        wyjscie.flush()
    finally:
        strumien.close()


OPERACJE = {
    "przeglad": przeglad, "domena-dns": domena_dns, "konto-utworz": konto_utworz, "konto-haslo": konto_haslo, "konto-limit": konto_limit,
    "alias-dodaj": alias_dodaj, "alias-usun": alias_usun, "konto-wlacz": konto_wlacz, "konto-usun": konto_usun, "domena-dodaj": domena_dodaj,
    "domena-usun": domena_usun, "foldery": foldery, "wiadomosci": wiadomosci, "wiadomosc": wiadomosc,
}
OPERACJE_ZMIENIAJACE = frozenset({"konto-utworz", "konto-haslo", "konto-limit", "alias-dodaj", "alias-usun", "konto-wlacz", "konto-usun", "domena-dodaj", "domena-usun"})


def main(operacja: str, parametry_json: str, klient: KlientStalwart) -> int:
    try:
        parametry = json.loads(parametry_json)
        if not isinstance(parametry, dict):
            raise _blad("dane-niepoprawne", KOMUNIKAT_USZKODZONYCH_DANYCH)
        if operacja == "zalacznik":
            zalacznik(klient, parametry, sys.stdout.buffer)
            return 0
        wynik = OPERACJE[operacja](klient, parametry)
    except BladAkcji as blad:
        json.dump({"kod": blad.kod, "komunikat": blad.komunikat}, sys.stderr, ensure_ascii=False)
        return KOD_ODMOWY
    except json.JSONDecodeError:
        # Tylko uszkodzone parametry; inny `ValueError` z operacji to błąd programu, który ma wyjść ze śladem, a nie udawać złe żądanie.
        json.dump({"kod": "dane-niepoprawne", "komunikat": KOMUNIKAT_USZKODZONYCH_DANYCH}, sys.stderr, ensure_ascii=False)
        return KOD_ODMOWY
    json.dump(wynik, sys.stdout, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0
