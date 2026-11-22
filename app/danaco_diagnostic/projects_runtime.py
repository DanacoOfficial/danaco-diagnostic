# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Projekty: usługi systemd projektu, adresy (Caddy, README), nasłuch lokalnych portów i sesje Code CLI pracujące nad projektem.

Moduł tylko czyta: pliki jednostek systemd, konfigurację Caddy (parser `caddy_odczyt`), `systemctl show`, próbę połączenia TCP z 127.0.0.1
i listę sesji Code CLI (`danaco_code_cli_sessions`). Programy zewnętrzne uruchamia `Kontekst.uruchom`, więc testy podmieniają wykonawcę.
"""

from __future__ import annotations

import re
import socket
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import caddy_read as caddy_odczyt
from .context import Kontekst, iso

KATALOG_JEDNOSTEK = Path("/etc/systemd/system")
MAKS_JEDNOSTEK = 800
MAKS_PLIK_JEDNOSTKI_B = 64 * 1024
LIMIT_SYSTEMCTL_S = 15.0
LIMIT_NASLUCHU_S = 0.3
OKNO_AKTYWNOSCI_S = 15 * 60
CZAS_PAMIECI_SESJI_S = 60.0
MAKS_SESJI_PROJEKTU = 40
STAGING_PREFIXES = ("test.", "staging.", "stage.", "przedsionek.", "preview.", "podglad.", "www-test.", "www.test.")
WZOR_PORTU = re.compile(r"(?:\bPORT\b|\bport\b|--port|-p)[=\s:]+(\d{2,5})\b|(?:127\.0\.0\.1|localhost|0\.0\.0\.0):(\d{2,5})\b")
WZOR_ADRESU_WWW = re.compile(r"https?://([A-Za-z0-9][A-Za-z0-9.-]*\.[A-Za-z]{2,})")
WZOR_SCIEZKI_PROJEKTU = re.compile(r"/danaco-projects/([A-Za-z0-9][A-Za-z0-9._-]*)")
RANGA_ZRODLA = {"readme": 0, "caddy-root": 1, "caddy-proxy": 2, "service": 3}
WZOR_CZASU_SYSTEMD =re.compile(r"(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}:\d{2})")

_pamiec_sesji: dict[str, tuple[float, dict[str, Any]]] = {}
_blokada_pamieci = threading.Lock()


# --- usługi systemd projektu ---------------------------------------------------------------------------------------------


def wczytaj_jednostki(katalog: Path = KATALOG_JEDNOSTEK) -> dict[str, str]:
    """Treść plików `*.service` (nazwa pliku → tekst); nieczytelne i zbyt duże pliki są pomijane."""
    wynik: dict[str, str] = {}
    try:
        pliki = sorted(katalog.glob("*.service"))[:MAKS_JEDNOSTEK]
    except OSError:
        return wynik
    for plik in pliki:
        try:
            if plik.stat().st_size > MAKS_PLIK_JEDNOSTKI_B or not plik.is_file():
                continue
            wynik[plik.name] = plik.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
    return wynik


def przypisz_jednostki(projekty: list[str], jednostki: dict[str, str]) -> dict[str, list[str]]:
    """Jednostki projektu: ścieżka `/danaco-projects/<projekt>/` albo `/danaco-services/<projekt>` w treści, a bez niej przedrostek nazwy jednostki.

    Dłuższa nazwa projektu wygrywa (`danaco-lex-instytucje` przed `danaco-lex`), a jednostka należy do wielu projektów tylko wtedy, gdy jej treść
    wprost wskazuje kilka ścieżek projektów."""
    wynik: dict[str, list[str]] = {p: [] for p in projekty}
    najdluzsze_pierwsze = sorted(projekty, key=len, reverse=True)
    for nazwa, tekst in jednostki.items():
        wskazane = [p for p in dict.fromkeys(WZOR_SCIEZKI_PROJEKTU.findall(tekst)) if p in wynik]
        if not wskazane:
            wskazane = [p for p in dict.fromkeys(re.findall(r"/danaco-services/([A-Za-z0-9._-]+)", tekst)) if p in wynik]
        if not wskazane:
            bazowa = nazwa.removesuffix(".service")
            dopasowany = next((p for p in najdluzsze_pierwsze if bazowa == p or bazowa.startswith(p + "-")), None)
            wskazane = [dopasowany] if dopasowany else []
        for projekt in wskazane:
            wynik[projekt].append(nazwa)
    return {p: sorted(set(lista)) for p, lista in wynik.items()}


def porty_jednostki(tekst: str) -> list[int]:
    wynik: list[int] = []
    for trafienie in WZOR_PORTU.finditer(tekst):
        port = int(trafienie.group(1) or trafienie.group(2))
        if 1024 <= port <= 65535 and port not in wynik:
            wynik.append(port)
    return wynik


def etap_jednostki(nazwa: str, tekst: str) -> str:
    """`staging` dla jednostki próbnej (w nazwie albo w ścieżce `environments/staging`), inaczej `production`."""
    bazowa = nazwa.lower()
    if "staging" in bazowa or "preview" in bazowa or "environments/staging" in tekst:
        return "staging"
    return "production"


def _czas_systemd(tekst: str) -> str | None:
    trafienie = WZOR_CZASU_SYSTEMD.search(tekst or "")
    return f"{trafienie.group(1)}T{trafienie.group(2)}Z" if trafienie else None


def stany_jednostek(k: Kontekst, jednostki: list[str]) -> dict[str, dict[str, Any]]:
    """Stan jednostek z jednego wywołania `systemctl show` (bloki rozdzielone pustym wierszem, w kolejności argumentów)."""
    if not jednostki:
        return {}
    polecenie = ["systemctl", "show", "--timestamp=utc", "--property=Id,LoadState,ActiveState,SubState,ActiveEnterTimestamp,MainPID,NRestarts", "--", *jednostki]
    try:
        kod, wyjscie = k.uruchom(polecenie, LIMIT_SYSTEMCTL_S)
    except Exception:  # noqa: BLE001 — brak systemctl albo limit czasu: usługi pokazują się bez stanu
        return {}
    if kod != 0:
        return {}
    wynik: dict[str, dict[str, Any]] = {}
    for blok in re.split(r"\n\s*\n", wyjscie.strip()):
        pola = dict(w.split("=", 1) for w in blok.splitlines() if "=" in w)
        nazwa = pola.get("Id")
        if not nazwa:
            continue
        wynik[nazwa] = {
            "unit": nazwa, "load_state": pola.get("LoadState"), "active_state": pola.get("ActiveState"), "sub_state": pola.get("SubState"),
            "since": _czas_systemd(pola.get("ActiveEnterTimestamp", "")) if pola.get("ActiveState") == "active" else None,
            "pid": int(pola["MainPID"]) if pola.get("MainPID", "").isdigit() and int(pola["MainPID"]) > 0 else None,
            "restarts": int(pola["NRestarts"]) if pola.get("NRestarts", "").isdigit() else None,
        }
    return wynik


def uslugi_projektu(k: Kontekst, nazwy: list[str], jednostki: dict[str, str]) -> list[dict[str, Any]]:
    stany = stany_jednostek(k, nazwy)
    wynik = []
    for nazwa in nazwy:
        stan = stany.get(nazwa, {"unit": nazwa, "load_state": None, "active_state": None, "sub_state": None, "since": None, "pid": None, "restarts": None})
        tekst = jednostki.get(nazwa, "")
        wynik.append({**stan, "stage": etap_jednostki(nazwa, tekst), "ports": porty_jednostki(tekst)})
    return wynik


# --- adresy --------------------------------------------------------------------------------------------------------------


def _wszystkie(dyrektywy: list[caddy_odczyt.Dyrektywa]) -> list[caddy_odczyt.Dyrektywa]:
    wynik: list[caddy_odczyt.Dyrektywa] = []
    for d in dyrektywy:
        wynik.append(d)
        if d.podrzedne:
            wynik += _wszystkie(d.podrzedne)
    return wynik


def _port_z_celu(cel: str) -> int | None:
    trafienie = re.search(r"(?:127\.0\.0\.1|localhost|\[::1\]):(\d{2,5})\b", cel)
    return int(trafienie.group(1)) if trafienie else None


def witryny_caddy(pliki: tuple[Path, ...] | list[Path]) -> list[dict[str, Any]]:
    """Witryny Caddy: domeny, katalogi (`root`), porty lokalnych celów `reverse_proxy` i skrót kierunku (`unix`, `port`, `plik`)."""
    try:
        konfiguracja = caddy_odczyt.wczytaj([Path(p) for p in pliki])
    except Exception:  # noqa: BLE001 — nieczytelna konfiguracja Caddy nie blokuje listy projektów
        return []
    wynik = []
    for witryna in konfiguracja.witryny:
        domeny = []
        for adres in witryna.adresy:
            host = re.sub(r"^https?://", "", adres).split("/")[0].split(":")[0]
            if host and "." in host and not host.startswith(("{", "(", "@", "*")) and not re.fullmatch(r"[\d.]+", host):
                domeny.append(host.lower())
        if not domeny:
            continue
        katalogi, porty = [], []
        for d in _wszystkie(caddy_odczyt.dyrektywy_pierwszego_poziomu(witryna.dyrektywy, konfiguracja.fragmenty)):
            if d.nazwa == "root" and d.argumenty:
                katalogi.append(d.argumenty[-1])
            elif d.nazwa == "reverse_proxy":
                for argument in d.argumenty:
                    port = _port_z_celu(argument)
                    if port is not None and port not in porty:
                        porty.append(port)
        wynik.append({"domains": sorted(set(domeny)), "roots": katalogi, "ports": porty, "file": Path(witryna.plik).name})
    return wynik


def etap_domeny(domena: str) -> str:
    return "staging" if domena.startswith(STAGING_PREFIXES) else "production"


def adresy_projektu(projekt: str, porty_produkcji: list[int], staging_ports: list[int], witryny: list[dict[str, Any]], tekst_readme: str,
                    serwer: str) -> list[dict[str, Any]]:
    """Adresy projektu w kolejności pewności: katalog w Caddy (`root` w projekcie), port proxy zgodny z usługą projektu, domena z README potwierdzona w Caddy.

    Każdy adres: `url`, `stage` (production albo staging), `source`, `scope` (public — domena, local — 127.0.0.1 na serwerze projektu)."""
    wynik: list[dict[str, Any]] = []
    widziane: set[tuple[str, str]] = set()

    def dodaj(url: str, etap: str, zrodlo: str, zasieg: str) -> None:
        if (url, etap) in widziane:
            # Ten sam adres z kilku źródeł zostaje jednym wpisem z najpewniejszym źródłem (README przed katalogiem Caddy przed proxy).
            istniejacy = next(a for a in wynik if a["url"] == url and a["stage"] == etap)
            if RANGA_ZRODLA.get(zrodlo, 9) < RANGA_ZRODLA.get(istniejacy["source"], 9):
                istniejacy["source"] = zrodlo
            return
        widziane.add((url, etap))
        wynik.append({"url": url, "stage": etap, "source": zrodlo, "scope": zasieg, "server": serwer})

    znaczniki = (f"/danaco-projects/{projekt}/", f"/danaco-projects/{projekt}")
    for witryna in witryny:
        zrodlo = None
        if any(r == znaczniki[1] or r.startswith(znaczniki[0]) for r in witryna["roots"]):
            zrodlo = "caddy-root"
        elif set(witryna["ports"]) & (set(porty_produkcji) | set(staging_ports)):
            zrodlo = "caddy-proxy"
        if zrodlo:
            for domena in witryna["domains"]:
                etap = "staging" if etap_domeny(domena) == "staging" or (set(witryna["ports"]) & set(staging_ports) and not set(witryna["ports"]) & set(porty_produkcji)) else "production"
                dodaj("https://" + domena, etap, zrodlo, "public")
    znane = {d for w in witryny for d in w["domains"]}
    for domena in dict.fromkeys(WZOR_ADRESU_WWW.findall(tekst_readme)):
        if domena.lower() in znane:
            dodaj("https://" + domena.lower(), etap_domeny(domena.lower()), "readme", "public")
    for port in staging_ports:
        dodaj(f"http://127.0.0.1:{port}", "staging", "service", "local")
    for port in porty_produkcji:
        if not any(a["stage"] == "production" for a in wynik):
            dodaj(f"http://127.0.0.1:{port}", "production", "service", "local")
    return wynik


def adres_produkcji(adresy: list[dict[str, Any]]) -> str | None:
    """Adres produkcji: domena opisana w README projektu, potem katalog w Caddy, potem proxy zgodne z usługą; bez domeny adres lokalny usługi."""
    produkcyjne = sorted((a for a in adresy if a["stage"] == "production"), key=lambda a: RANGA_ZRODLA.get(a["source"], 9))
    publiczne = [a for a in produkcyjne if a["scope"] == "public" and "://www." not in a["url"]] or [a for a in produkcyjne if a["scope"] == "public"]
    wybrane = publiczne or produkcyjne
    return wybrane[0]["url"] if wybrane else None


def nasluchuje(port: int, limit_s: float = LIMIT_NASLUCHU_S) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=limit_s):
            return True
    except OSError:
        return False


# --- sesje Code CLI projektu -----------------------------------------------------------------------------------------------


def _projekt_sesji(wpis: dict[str, Any], nazwy: set[str]) -> str | None:
    for pole in ("katalog_projektu", "konfiguracja", "katalog_sesji"):
        wartosc = wpis.get(pole)
        if isinstance(wartosc, str):
            trafienie = WZOR_SCIEZKI_PROJEKTU.search(wartosc)
            if trafienie and trafienie.group(1) in nazwy:
                return trafienie.group(1)
    projekt = wpis.get("projekt")
    return projekt if isinstance(projekt, str) and projekt in nazwy else None


def sesje_wedlug_projektow(k: Kontekst, nazwy: list[str], wczytaj: Callable[[Kontekst], dict[str, Any]] | None = None, teraz: float | None = None) -> tuple[dict[str, dict[str, Any]], str | None]:
    """Sesje i agenci pracujący nad projektami: `{projekt: {count, active, last_activity, items}}` i opis błędu odczytu (albo None).

    Lista sesji jest ciężka (transkrypty), więc wynik jest pamiętany przez `CZAS_PAMIECI_SESJI_S` na serwer."""
    zegar = teraz if teraz is not None else time.time()
    klucz = k.ustawienia.serwer
    with _blokada_pamieci:
        wpis = _pamiec_sesji.get(klucz)
        if wpis is not None and zegar - wpis[0] < CZAS_PAMIECI_SESJI_S and wczytaj is None:
            dane = wpis[1]
        else:
            dane = None
    blad: str | None = None
    if dane is None:
        try:
            if wczytaj is not None:
                dane = wczytaj(k)
            else:
                from . import danaco_code_cli_sessions
                dane = danaco_code_cli_sessions.odczytaj_liste(k, None)
        except Exception as wyjatek:  # noqa: BLE001 — sesje są dodatkiem do widoku projektów
            dane, blad = {"sesje": []}, f"Nie udało się odczytać sesji Code CLI ({type(wyjatek).__name__})."
        if blad is None and wczytaj is None:
            with _blokada_pamieci:
                _pamiec_sesji[klucz] = (zegar, dane)
    zbior = set(nazwy)
    wynik: dict[str, dict[str, Any]] = {n: {"count": 0, "active": 0, "last_activity": None, "items": []} for n in nazwy}
    for wpis in dane.get("sesje", []):
        projekt = _projekt_sesji(wpis, zbior)
        if projekt is None:
            continue
        ostatnia = wpis.get("ostatnia_aktywnosc")
        aktywna = bool(wpis.get("zapis_aktywnej"))
        if not aktywna and isinstance(ostatnia, str):
            from .context import unix_z_iso
            sekundy = unix_z_iso(ostatnia)
            aktywna = sekundy is not None and zegar - sekundy < OKNO_AKTYWNOSCI_S
        cel = wynik[projekt]
        cel["count"] += 1
        cel["active"] += 1 if aktywna else 0
        if isinstance(ostatnia, str) and (cel["last_activity"] is None or ostatnia > cel["last_activity"]):
            cel["last_activity"] = ostatnia
        if len(cel["items"]) < MAKS_SESJI_PROJEKTU:
            cel["items"].append({
                "key": wpis.get("klucz"), "account": wpis.get("konto"), "title": wpis.get("tytul") or wpis.get("cel"), "category": wpis.get("kategoria"),
                "last_activity": ostatnia, "created": wpis.get("utworzono"), "active": aktywna, "server": k.ustawienia.serwer,
            })
    return wynik, blad


def zebrano() -> str | None:
    return iso(time.time())
