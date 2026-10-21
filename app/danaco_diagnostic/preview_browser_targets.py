"""Przeglądarka: rozpoznanie realnych adresów produkcji i przedsionka (staging) projektów oraz ich kandydatów.

Źródła (tylko odczyt):
- Caddy (`caddy_odczyt`): witryny serwera z Caddyfile i importów; witryny drugiego serwera z drzewa konfiguracji w `danaco-server-config`
  (Caddy na obu serwerach czyta konfigurację z repozytorium). Projekt i środowisko witryny wynikają ze ścieżki dziennika dostępu
  (`logs/<projekt>/[<podprojekt>/]<production|staging>/caddy/…`) albo z `root` (`…/danaco-projects/<projekt>/environments/<środowisko>/…`);
  `previews.*` to przedsionek statycznych podglądów wydań.
- Projekty (`/<serwer>/danaco-projects/<projekt>/environments`): bieżące wydanie produkcji i przedsionka (dowiązanie `current`), wydania w
  `environments/staging/releases`, rejestry `environments/rollback/releases.tsv` (komponenty: `rollback/<komponent>/releases.tsv`)
  oraz rejestr wydań Diagnostic (`releases/rollback/wydania.json`).

Lista dozwolonych hostów dla proxy to wyłącznie hosty z konfiguracji Caddy obu serwerów. Moduł niczego nie zapisuje i nie czyta sekretów.
"""

from __future__ import annotations

import glob
import json
import os
import re
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from . import caddy_odczyt

SERWER_GLOWNY = "danaco-server"
CADDYFILE_DOMYSLNY = Path("/etc/caddy/Caddyfile")
WITRYNY_NEXUSA_WZORZEC = "/danaco-server/danaco-services/danaco-runtime/danaco-server-config/services/caddy/nexus/sites/*.caddy"
KATALOG_PODGLADOW = Path("/danaco-server/danaco-users/danaco-official/danaco-official/previews")
HOST_PODGLADOW = "previews.danaco-group.pl"
# Zmienna skrótu hasła w Caddy → nazwa poświadczenia, które zna backend (wartość czyta wyłącznie `preview_browser_proxy`).
POSWIADCZENIA_ZMIENNE = {"DANACO_CADDY_PREVIEWS_HASH": "previews"}
WZOR_LOGU = re.compile(r"/logs/(?P<projekt>[a-z0-9][a-z0-9.-]*)/(?:(?P<podprojekt>[a-z0-9][a-z0-9.-]*)/)?(?P<srodowisko>production|staging)/caddy/")
WZOR_ROOT = re.compile(r"/danaco-projects/(?P<projekt>[a-z0-9][a-z0-9.-]*)/environments/(?P<srodowisko>production|staging)(?:/|$)")
WZOR_ZMIENNEJ = re.compile(r"\{\$([A-Z0-9_]+)")
WZOR_HOSTA = re.compile(r"^(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}$")
WZOR_ID_PROJEKTU = re.compile(r"^[a-z0-9][a-z0-9.-]{0,79}$")
WZOR_ID_WYDANIA = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$")
LIMIT_KANDYDATOW = 12
PAMIEC_PODRECZNA_S = 30.0


@dataclass
class Witryna:
    host: str
    serwer: str
    projekt: str | None
    srodowisko: str  # production | staging | previews | inne
    uwierzytelnienie: str  # brak | basic | czesciowe
    poswiadczenie: str | None  # nazwa poświadczenia znanego backendowi (np. "previews") albo None
    cel: str  # proxy | pliki | przekierowanie | odpowiedz | inne
    plik: str
    aliasy: list[str] = field(default_factory=list)

    @property
    def adres(self) -> str:
        return f"https://{self.host}/"

    def jako_dane(self) -> dict[str, Any]:
        return {
            "host": self.host, "adres": self.adres, "serwer": self.serwer, "projekt": self.projekt, "srodowisko": self.srodowisko,
            "uwierzytelnienie": self.uwierzytelnienie, "poswiadczenie_znane": self.poswiadczenie is not None, "cel": self.cel, "plik": self.plik,
        }


def host_z_adresu_witryny(adres: str) -> str | None:
    """Nazwa hosta z adresu witryny Caddy, gdy to zwykła domena na domyślnym porcie HTTPS; adresy http://, porty, IP, wildcardy i lokalne → None."""
    tekst = adres.strip()
    if not tekst or tekst.startswith(("http://", ":", "{", "(", "@", "/")) or "*" in tekst:
        return None
    tekst = tekst.removeprefix("https://").partition("/")[0]
    host, _, port = tekst.partition(":")
    host = host.lower()
    if port and port != "443":
        return None
    if not WZOR_HOSTA.match(host) or host.endswith(".local") or host == "localhost":
        return None
    return host


def _nazwy_dyrektyw(dyrektywy: list[caddy_odczyt.Dyrektywa]) -> list[str]:
    return [d.nazwa for d in dyrektywy]


def _sciezki_dziennika(dyrektywy: list[caddy_odczyt.Dyrektywa]) -> list[str]:
    wynik: list[str] = []
    for d in dyrektywy:
        if d.nazwa == "log" and d.podrzedne:
            for w in d.podrzedne:
                if w.nazwa == "output" and len(w.argumenty) >= 2 and w.argumenty[0] == "file":
                    wynik.append(w.argumenty[1])
        elif d.nazwa in ("handle", "handle_path", "route") and d.podrzedne:
            wynik.extend(_sciezki_dziennika(d.podrzedne))
    return wynik


def _sciezki_root(dyrektywy: list[caddy_odczyt.Dyrektywa]) -> list[str]:
    wynik: list[str] = []
    for d in dyrektywy:
        if d.nazwa == "root" and d.argumenty:
            wynik.append(d.argumenty[-1])
        elif d.podrzedne:
            wynik.extend(_sciezki_root(d.podrzedne))
    return wynik


def _uwierzytelnienie(dyrektywy: list[caddy_odczyt.Dyrektywa]) -> tuple[str, str | None]:
    """(brak | basic | czesciowe, nazwa znanego poświadczenia): `basic_auth` bez dopasowania na poziomie witryny to pełne, z `@dopasowaniem` albo
    w `handle` — częściowe; zmienna skrótu z `POSWIADCZENIA_ZMIENNE` wskazuje poświadczenie, które zna backend."""
    najlepsze, poswiadczenie = "brak", None
    for d in dyrektywy:
        if d.nazwa in ("basic_auth", "basicauth"):
            pelne = not (d.argumenty and d.argumenty[0].startswith("@"))
            zmienne = [m for wiersz in (d.podrzedne or []) for token in [wiersz.nazwa, *wiersz.argumenty] for m in WZOR_ZMIENNEJ.findall(token)]
            znane = next((POSWIADCZENIA_ZMIENNE[z] for z in zmienne if z in POSWIADCZENIA_ZMIENNE), None)
            if pelne:
                return "basic", znane
            najlepsze, poswiadczenie = "czesciowe", znane or poswiadczenie
        elif d.nazwa in ("handle", "handle_path", "route") and d.podrzedne:
            wewnetrzne, znane = _uwierzytelnienie(d.podrzedne)
            if wewnetrzne != "brak" and najlepsze == "brak":
                najlepsze, poswiadczenie = "czesciowe", znane
    return najlepsze, poswiadczenie


def _cel(nazwy: list[str]) -> str:
    for nazwa, opis in (("reverse_proxy", "proxy"), ("file_server", "pliki"), ("redir", "przekierowanie"), ("respond", "odpowiedz")):
        if nazwa in nazwy:
            return opis
    return "inne"


def _projekt_i_srodowisko(host: str, dyrektywy: list[caddy_odczyt.Dyrektywa]) -> tuple[str | None, str]:
    for sciezka in _sciezki_dziennika(dyrektywy):
        m = WZOR_LOGU.search(sciezka)
        if m:
            projekt = m.group("projekt") if m.group("podprojekt") is None else f"{m.group('projekt')}-{m.group('podprojekt')}"
            return projekt, m.group("srodowisko")
    for sciezka in _sciezki_root(dyrektywy):
        m = WZOR_ROOT.search(sciezka)
        if m:
            return m.group("projekt"), m.group("srodowisko")
    if host.startswith("previews."):
        return None, "previews"
    if host.startswith(("test.", "test-", "www.test.", "staging.")):
        return None, "staging"
    return None, "inne"


def witryny_z_konfiguracji(konfiguracja: caddy_odczyt.Konfiguracja, serwer: str) -> list[Witryna]:
    """Witryny (po jednej na host) z odczytanej konfiguracji Caddy; ta sama domena w kilku blokach daje jeden wpis z najbogatszymi danymi."""
    wynik: dict[str, Witryna] = {}
    for blok in konfiguracja.witryny:
        hosty = [h for h in (host_z_adresu_witryny(a) for a in blok.adresy) if h]
        if not hosty:
            continue
        dyrektywy = caddy_odczyt.dyrektywy_pierwszego_poziomu(blok.dyrektywy, konfiguracja.fragmenty)
        uwierzytelnienie, poswiadczenie = _uwierzytelnienie(dyrektywy)
        cel = _cel(_nazwy_dyrektyw(dyrektywy))
        for host in hosty:
            projekt, srodowisko = _projekt_i_srodowisko(host, dyrektywy)
            wpis = Witryna(host, serwer, projekt, srodowisko, uwierzytelnienie, poswiadczenie, cel, Path(blok.plik).name, [h for h in hosty if h != host])
            stary = wynik.get(host)
            if stary is None or (stary.cel in ("przekierowanie", "odpowiedz", "inne") and cel in ("proxy", "pliki")):
                wynik[host] = wpis
    return sorted(wynik.values(), key=lambda w: (w.projekt or "~", {"production": 0, "staging": 1, "previews": 2}.get(w.srodowisko, 3), w.host))


def wczytaj_witryny(serwer: str, pliki: list[Path]) -> tuple[list[Witryna], list[str]]:
    konfiguracja = caddy_odczyt.wczytaj(pliki)
    return witryny_z_konfiguracji(konfiguracja, serwer), list(konfiguracja.bledy)


def witryny_drugiego_serwera(serwer: str = "danaco-nexus", wzorzec: str = WITRYNY_NEXUSA_WZORZEC) -> tuple[list[Witryna], list[str]]:
    """Witryny drugiego serwera z drzewa konfiguracji w repozytorium (odczyt z tego serwera); pusta lista, gdy drzewa nie ma."""
    pliki = [Path(p) for p in sorted(glob.glob(wzorzec))]
    if not pliki:
        return [], [f"brak plików konfiguracji Caddy serwera {serwer} ({wzorzec})"]
    return wczytaj_witryny(serwer, pliki)


# --- projekty i kandydaci -------------------------------------------------------------------------------------------

def _czytaj_json(sciezka: Path) -> Any:
    try:
        return json.loads(sciezka.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _nazwa_wydania_z_dowiazania(sciezka: Path) -> str | None:
    try:
        cel = os.readlink(sciezka)
    except OSError:
        return None
    nazwa = Path(cel).name
    return nazwa if WZOR_ID_WYDANIA.match(nazwa) else None


def _wiersze_tsv(sciezka: Path) -> list[dict[str, str]]:
    try:
        tekst = sciezka.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return []
    wynik = []
    for wiersz in tekst.splitlines():
        if not wiersz or wiersz.startswith("#"):
            continue
        pola = wiersz.split("\t")
        if len(pola) >= 5:
            wynik.append({"czas": pola[0], "etap": pola[1], "wydanie": pola[2], "commit": pola[3], "wynik": pola[4], "poprzednie": pola[5] if len(pola) > 5 else "-"})
    return wynik


def _data_katalogu(sciezka: Path) -> str | None:
    try:
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(sciezka.stat().st_mtime))
    except OSError:
        return None


def _wydania_z_rejestru(wiersze: list[dict[str, str]]) -> dict[str, dict[str, Any]]:
    wydania: dict[str, dict[str, Any]] = {}
    for w in wiersze:
        wpis = wydania.setdefault(w["wydanie"], {"id": w["wydanie"], "commit": w["commit"], "przedsionek_czas": None, "przedsionek_wynik": None, "produkcja_czas": None, "produkcja_wynik": None})
        if w["etap"] == "staging":
            wpis["przedsionek_czas"], wpis["przedsionek_wynik"] = w["czas"], w["wynik"]
        elif w["etap"] == "production":
            wpis["produkcja_czas"], wpis["produkcja_wynik"] = w["czas"], w["wynik"]
    return wydania


def _wydania_z_wydania_json(wpisy: Any) -> dict[str, dict[str, Any]]:
    wydania: dict[str, dict[str, Any]] = {}
    for w in wpisy if isinstance(wpisy, list) else []:
        if not isinstance(w, dict) or not isinstance(w.get("wersja"), str) or not WZOR_ID_WYDANIA.match(w["wersja"]):
            continue
        wpis = wydania.setdefault(w["wersja"], {"id": w["wersja"], "commit": w.get("commit") or "-", "przedsionek_czas": None, "przedsionek_wynik": None, "produkcja_czas": None, "produkcja_wynik": None})
        if w.get("czas"):
            wpis["przedsionek_czas"], wpis["przedsionek_wynik"] = w["czas"], "ok" if w.get("gotowa") or w.get("test") == "ok" else ("blad" if w.get("test") == "nieudany" else w.get("test"))
        if w.get("produkcja_od"):
            wpis["produkcja_czas"], wpis["produkcja_wynik"] = w["produkcja_od"], "ok"
            wpis["produkcja_do"] = w.get("produkcja_do")
            wpis.setdefault("przedsionek_wynik", w.get("test"))
    return wydania


def _stan_wydania(wpis: dict[str, Any], produkcja: str | None, przedsionek: str | None) -> str:
    if wpis["id"] == produkcja:
        return "na-produkcji"
    if wpis["id"] == przedsionek:
        return "w-przedsionku"
    if wpis.get("przedsionek_wynik") in ("blad", "nieudany"):
        return "nieudany"
    if wpis.get("produkcja_czas") and wpis.get("produkcja_wynik") == "ok":
        return "wydany"
    return "kandydat"


def komponent_projektu(korzen_projektu: Path, projekt: str, komponent: str | None) -> dict[str, Any] | None:
    """Wydania jednego projektu (albo komponentu projektu z osobnym rejestrem): bieżące na produkcji i w przedsionku oraz lista kandydatów."""
    srodowiska = korzen_projektu / "environments"
    if not srodowiska.is_dir():
        return None
    rejestr = srodowiska / "rollback" / ((komponent + "/") if komponent else "") / "releases.tsv"
    wydania = _wydania_z_rejestru(_wiersze_tsv(rejestr))
    plik_json = srodowiska / "production" / "releases" / "rollback" / "wydania.json"
    if not wydania and plik_json.is_file():
        wydania = _wydania_z_wydania_json(_czytaj_json(plik_json))
    baza = lambda env: srodowiska / env / (komponent if komponent else "")  # noqa: E731
    produkcja = _nazwa_wydania_z_dowiazania(baza("production") / "current")
    przedsionek = _nazwa_wydania_z_dowiazania(baza("staging") / "current")
    if produkcja is None and plik_json.is_file():
        wpisy = _czytaj_json(plik_json)
        biezace = [w for w in wpisy if isinstance(w, dict) and w.get("produkcja_od") and not w.get("produkcja_do") and isinstance(w.get("wersja"), str)] if isinstance(wpisy, list) else []
        produkcja = biezace[-1]["wersja"] if biezace else None
    for katalog in sorted(baza("staging").joinpath("releases").glob("*")) if baza("staging").joinpath("releases").is_dir() else []:
        if katalog.is_dir() and WZOR_ID_WYDANIA.match(katalog.name):
            wpis = wydania.setdefault(katalog.name, {"id": katalog.name, "commit": "-", "przedsionek_czas": None, "przedsionek_wynik": None, "produkcja_czas": None, "produkcja_wynik": None})
            wpis["przedsionek_czas"] = wpis["przedsionek_czas"] or _data_katalogu(katalog)
    for nazwa in (produkcja, przedsionek):
        if nazwa and nazwa not in wydania:
            wydania[nazwa] = {"id": nazwa, "commit": "-", "przedsionek_czas": None, "przedsionek_wynik": None, "produkcja_czas": None, "produkcja_wynik": None}
    if not wydania:
        return None
    lista = []
    for wpis in wydania.values():
        stan = _stan_wydania(wpis, produkcja, przedsionek)
        commit = wpis["commit"] if wpis["commit"] not in ("-", "") else ""
        lista.append({
            "id": wpis["id"], "wersja": (commit[:8] if commit else wpis["id"]), "commit": commit or None, "stan": stan,
            "data": wpis["przedsionek_czas"] or wpis["produkcja_czas"], "produkcja_od": wpis["produkcja_czas"],
        })
    lista.sort(key=lambda w: (w["id"] == produkcja, w["id"] == przedsionek, w["data"] or ""), reverse=True)
    return {"projekt": f"{projekt}-{komponent}" if komponent else projekt, "komponent": komponent, "produkcja": produkcja, "przedsionek": przedsionek, "wydania": lista[:LIMIT_KANDYDATOW],
            "liczba_wydan": len(lista)}


def projekty(korzen: Path) -> list[dict[str, Any]]:
    """Projekty z `<korzen>/<projekt>/environments` wraz z komponentami i ich wydaniami; brak katalogu daje pustą listę."""
    wynik: list[dict[str, Any]] = []
    try:
        katalogi = sorted(p for p in korzen.iterdir() if p.is_dir() and WZOR_ID_PROJEKTU.match(p.name))
    except OSError:
        return []
    for katalog in katalogi:
        rollback = katalog / "environments" / "rollback"
        komponenty = sorted(p.name for p in rollback.iterdir() if p.is_dir() and (p / "releases.tsv").is_file()) if rollback.is_dir() else []
        wpisy = [komponent_projektu(katalog, katalog.name, k) for k in komponenty] if komponenty else [komponent_projektu(katalog, katalog.name, None)]
        wynik.extend(w for w in wpisy if w)
    return wynik


def _adres_podgladu_statycznego(projekt: str, katalog: Path, host: str = HOST_PODGLADOW) -> str | None:
    if not WZOR_ID_PROJEKTU.match(projekt):
        return None
    return f"https://{host}/{projekt}/" if (katalog / projekt / "index.html").is_file() else None


PREFIKSY_USLUG = ("cloud.", "office.", "admin.", "login.", "mcp.", "mail.", "api.", "autoconfig.", "autodiscover.", "mta-sts.", "pobierz.", "hub.")


def _ocena_hosta(w: Witryna) -> tuple[int, int, int, str]:
    """Kolejność wyboru głównego adresu projektu: strona (proxy, pliki) przed przekierowaniem, hosty ogólne (www, domena główna) przed usługowymi."""
    return (0 if w.cel in ("proxy", "pliki") else 1, 1 if w.host.startswith(PREFIKSY_USLUG) else 0, 0 if w.host.startswith("www.") or w.host.count(".") == 1 else 1, w.host)


def _hosty_projektu(witryny: list[Witryna], projekt: str, srodowisko: str, komponent: str | None = None) -> list[Witryna]:
    """Witryny środowiska projektu; komponent bez własnych witryn (np. `danaco-e-kancelaria-website`) dziedziczy witryny projektu nadrzędnego."""
    kandydaci = [projekt]
    if komponent and projekt.endswith("-" + komponent):
        kandydaci.append(projekt[: -len(komponent) - 1])
    for nazwa in kandydaci:
        znalezione = sorted((w for w in witryny if w.projekt == nazwa and w.srodowisko == srodowisko), key=_ocena_hosta)
        if znalezione:
            return znalezione
    return []


def dodaj_adresy(dane_projektow: list[dict[str, Any]], witryny: list[Witryna], katalog_podgladow: Path = KATALOG_PODGLADOW) -> list[dict[str, Any]]:
    """Dołącza do projektów adresy produkcji i przedsionka (witryny Caddy) oraz adres każdego wydania, które można teraz obejrzeć.

    Adres wydania: na produkcji — produkcja; w przedsionku — witryna przedsionka albo statyczny podgląd wydania (`previews`); pozostałe wydania
    (kandydaci nieobecni teraz w przedsionku, dawne wydania) nie mają adresu. Projekty widoczne tylko w Caddy (drugi serwer) dostają wpis bez wydań."""
    wynik = []
    znane = {p["projekt"] for p in dane_projektow}
    pelne = list(dane_projektow)
    for projekt in sorted({w.projekt for w in witryny if w.projekt and w.srodowisko in ("production", "staging")}):
        if projekt not in znane and not any(projekt.startswith(z + "-") or z.startswith(projekt + "-") for z in znane):
            pelne.append({"projekt": projekt, "komponent": None, "produkcja": None, "przedsionek": None, "wydania": [], "liczba_wydan": 0, "bez_rejestru": True})
    for projekt in pelne:
        nazwa = projekt["projekt"]
        produkcja = _hosty_projektu(witryny, nazwa, "production", projekt.get("komponent"))
        przedsionek = _hosty_projektu(witryny, nazwa, "staging", projekt.get("komponent"))
        statyczny = _adres_podgladu_statycznego(nazwa, katalog_podgladow, next((w.host for w in witryny if w.srodowisko == "previews"), HOST_PODGLADOW))
        wydania = []
        for wydanie in projekt["wydania"]:
            adres, zrodlo = None, None
            if wydanie["id"] == projekt["produkcja"]:
                if produkcja:
                    adres, zrodlo = produkcja[0].adres, "produkcja"
                elif przedsionek:
                    adres, zrodlo = przedsionek[0].adres, "przedsionek"
                elif statyczny:
                    adres, zrodlo = statyczny, "podglad-statyczny"
            elif wydanie["id"] == projekt["przedsionek"]:
                if przedsionek:
                    adres, zrodlo = przedsionek[0].adres, "przedsionek"
                elif statyczny:
                    adres, zrodlo = statyczny, "podglad-statyczny"
            wydania.append({**wydanie, "adres": adres, "zrodlo_adresu": zrodlo})
        wynik.append({
            **projekt, "wydania": wydania,
            "produkcja_adres": produkcja[0].adres if produkcja else None, "produkcja_hosty": [w.host for w in produkcja],
            "produkcja_uwierzytelnienie": produkcja[0].uwierzytelnienie if produkcja else None,
            "przedsionek_adres": przedsionek[0].adres if przedsionek else None, "przedsionek_hosty": [w.host for w in przedsionek],
            "przedsionek_uwierzytelnienie": przedsionek[0].uwierzytelnienie if przedsionek else None, "podglad_statyczny_adres": statyczny,
        })
    return wynik


# --- lista dozwolonych hostów i zestawienie --------------------------------------------------------------------------

@dataclass
class Cele:
    witryny: list[Witryna]
    projekty: list[dict[str, Any]]
    bledy: list[str]
    pobrano: float

    def hosty(self) -> dict[str, Witryna]:
        return {w.host: w for w in self.witryny}

    def jako_dane(self) -> dict[str, Any]:
        przypisane = {w.host for p in self.projekty for w in self.witryny if w.projekt == p["projekt"] and w.srodowisko in ("production", "staging")}
        return {
            "projekty": self.projekty, "witryny": [w.jako_dane() for w in self.witryny], "inne_witryny": [w.jako_dane() for w in self.witryny if w.host not in przypisane],
            "bledy": self.bledy, "pobrano": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(self.pobrano)),
        }


_pamiec: dict[str, Any] = {"cele": None, "czas": 0.0}
_blokada = threading.Lock()


def zbierz_cele(serwer: str = SERWER_GLOWNY, pliki_caddy: list[Path] | None = None, korzen_projektow: Path | None = None, katalog_podgladow: Path = KATALOG_PODGLADOW,
                wzorzec_drugiego_serwera: str = WITRYNY_NEXUSA_WZORZEC, drugi_serwer: str | None = "danaco-nexus", teraz: float | None = None) -> Cele:
    """Witryny obu serwerów i projekty tego serwera z kandydatami; adresy produkcji i przedsionka z konfiguracji Caddy."""
    bledy: list[str] = []
    witryny, b = wczytaj_witryny(serwer, pliki_caddy or [CADDYFILE_DOMYSLNY])
    bledy += b
    if drugi_serwer:
        zdalne, b = witryny_drugiego_serwera(drugi_serwer, wzorzec_drugiego_serwera)
        bledy += b
        znane = {w.host for w in witryny}
        witryny += [w for w in zdalne if w.host not in znane]
    korzen = korzen_projektow or Path("/") / serwer / "danaco-projects"
    dane = dodaj_adresy(projekty(korzen), witryny, katalog_podgladow)
    return Cele(witryny, dane, bledy, teraz if teraz is not None else time.time())


def cele_z_pamieci(**argumenty: Any) -> Cele:
    """`zbierz_cele` z krótką pamięcią podręczną (odczyt dziesiątek plików przy każdym żądaniu byłby zbędny); testy podają `teraz`."""
    teraz = argumenty.get("teraz") if argumenty.get("teraz") is not None else time.time()
    with _blokada:
        if _pamiec["cele"] is not None and teraz - _pamiec["czas"] < PAMIEC_PODRECZNA_S and _pamiec.get("klucz") == repr(sorted((k, str(v)) for k, v in argumenty.items() if k != "teraz")):
            return _pamiec["cele"]
    cele = zbierz_cele(**argumenty)
    with _blokada:
        _pamiec.update(cele=cele, czas=teraz, klucz=repr(sorted((k, str(v)) for k, v in argumenty.items() if k != "teraz")))
    return cele


def host_dozwolony(cele: Cele, host: str) -> Witryna | None:
    return cele.hosty().get(host.lower())


def adres_na_host(adres: str) -> tuple[str, str, str] | None:
    """(schemat, host, ścieżka z zapytaniem) z adresu https://host/…; inne schematy, dane logowania w adresie, porty i niepoprawne hosty → None."""
    try:
        czesci = urlsplit(adres.strip())
    except ValueError:
        return None
    if czesci.scheme not in ("https", "http") or czesci.username or czesci.password or not czesci.hostname:
        return None
    try:
        port = czesci.port
    except ValueError:
        return None
    if port not in (None, 80, 443):
        return None
    host = czesci.hostname.lower()
    if not WZOR_HOSTA.match(host):
        return None
    sciezka = czesci.path or "/"
    return czesci.scheme, host, sciezka + (("?" + czesci.query) if czesci.query else "")
