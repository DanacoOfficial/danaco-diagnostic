# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Terminale Diagnostic i sesje tmux/screen kont serwera: lista (odczyt `connectivity-terminals`) i zamknięcie terminala (akcja `close-terminal`).

Terminal w przeglądarce trzyma w pamięci usługi `terminal.Terminale` (jeden `Przebieg` na terminal: proces na PTY, bufor wyjścia, urządzenie
sesji logowania), a jego proces działa w osobnej jednostce systemd `danaco-diagnostic-terminal-<port>-<id>` (konto terminala z modelu dostępów).
Lista łączy obie rzeczy na serwerze, na którym działa kod:
- terminale z pamięci usługi (stan, urządzenie, bezczynność, serwer docelowy) — tylko gdy kod działa w procesie usługi (serwer, który obsługuje stronę);
- jednostki systemd terminali (konto, start, liczba procesów) — także na drugim serwerze, gdzie odczyt idzie osobnym procesem (`zarzadzanie-odczyt`),
  więc terminale otwarte przez usługę drugiego serwera są widoczne jako jednostki bez wpisu w pamięci tej usługi.
Sesje tmux i screen kont: serwery tmux/screen wykrywa przegląd `/proc`, a ich sesje wypisuje `tmux list-sessions` i `screen -ls` uruchomione jako
konto właściciela (poza sandboxem usługi). To wyłącznie wykaz: moduł nigdy nie podłącza się do sesji, nie wysyła do niej znaków ani nie zmienia jej.

Zamknięcie terminala to akcja zamkniętej listy (`przygotuj` → okno potwierdzenia → `wykonaj`, wpis w dzienniku akcji): usługa zamyka przebieg
(SIGHUP, potem SIGKILL, zatrzymanie jednostki), a gdy terminala nie ma w pamięci usługi (jednostka drugiej usługi albo po restarcie) — zatrzymuje jednostkę.
Po zamknięciu moduł sprawdza, że jednostka nie działa.
"""

from __future__ import annotations

import concurrent.futures
import json
import os
import pwd
import re
import time
from collections.abc import Callable
from datetime import datetime
from typing import Any

from . import connectivity_tunnel, units as jednostki, outside_sandbox as poza_sandbox, terminal
from .context import BladZrodla, Kontekst, bezpiecznie, czas_trwania, iso
from .action_description import OpisAkcji
from .settings import Ustawienia
from .authentication import BladAkcji

ODCZYT = "connectivity-terminals"
ZAMKNIJ = "close-terminal"
AKCJE = (ZAMKNIJ,)
WZOR_ID = re.compile(r"[0-9a-f]{32}")
WZOR_JEDNOSTKI = re.compile(re.escape(terminal.PREFIKS_JEDNOSTKI) + r"(\d{1,5})-([0-9a-f]{32})\.service")
WLASCIWOSCI_JEDNOSTKI = ("Id", "Description", "LoadState", "ActiveState", "SubState", "ActiveEnterTimestamp", "User", "MainPID", "TasksCurrent", "MemoryCurrent", "ExecStart")
WZOR_KONTA = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")
POWLOKI_BEZ_LOGOWANIA = ("nologin", "false")
PIERWSZY_UID_KONTA = 1000
MAKS_KONT = 12
MAKS_SESJI_NA_KONTO = 40
LIMIT_POLECENIA_S = 10.0
LIMIT_MULTIPLEKSERA_S = 12.0
LIMIT_ZAMKNIECIA_S = 20.0
KROK_WERYFIKACJI_S = 0.5
FORMAT_TMUX = "#{session_name}\t#{session_windows}\t#{session_created}\t#{session_attached}\t#{session_activity}"
WZOR_SCREEN = re.compile(r"^\s+(\d+)\.(\S+)\s+(?:\(([^)]*)\)\s+)?\(([^)]*)\)\s*$")
FORMATY_CZASU_SCREEN = ("%m/%d/%Y %I:%M:%S %p", "%m/%d/%y %H:%M:%S", "%m/%d/%y %I:%M:%S %p", "%m/%d/%Y %H:%M:%S", "%d.%m.%Y %H:%M:%S")
NAZWY_MULTIPLEKSEROW = {"tmux": ("tmux: server", "tmux"), "screen": ("screen", "SCREEN")}
# Wywołania, które testy podmieniają (zegar i oczekiwanie).
spij: Callable[[float], None] = time.sleep
teraz_unix: Callable[[], float] = time.time

_terminale: terminal.Terminale | None = None


def zarejestruj(terminale: terminal.Terminale | None) -> None:
    """Rejestr terminali usługi, z którego korzysta odczyt i zamknięcie (woła `Usluga` przy starcie; None w narzędziach bez usługi)."""
    global _terminale
    _terminale = terminale


# --- jednostki systemd terminali ----------------------------------------------------------------


def _jednostki_terminali(k: Kontekst) -> list[dict[str, str]]:
    kod, tekst = k.uruchom(["systemctl", "list-units", "--type=service", "--all", "--output=json", "--no-pager", terminal.PREFIKS_JEDNOSTKI + "*"], LIMIT_POLECENIA_S)
    if kod != 0:
        return []
    try:
        wpisy = json.loads(tekst)
    except ValueError:
        return []
    nazwy = sorted({w["unit"] for w in wpisy if isinstance(w, dict) and isinstance(w.get("unit"), str) and WZOR_JEDNOSTKI.fullmatch(w["unit"])})
    return [w for w in jednostki.odczytaj_bloki(k, nazwy, WLASCIWOSCI_JEDNOSTKI) if w.get("LoadState") == "loaded"] if nazwy else []


def _start_jednostki(w: dict[str, str]) -> float | None:
    znacznik = w.get("ActiveEnterTimestamp", "")
    return float(znacznik[1:]) if znacznik.startswith("@") and znacznik[1:].isdigit() else None


def _cel_zdalny(w: dict[str, str]) -> str | None:
    """Alias ssh, jeśli jednostka uruchamia `ssh -tt` do drugiego serwera (terminal zdalny); None dla konsoli na tym samym serwerze."""
    polecenie = connectivity_tunnel.rozbierz_polecenie_ssh(connectivity_tunnel.argv_jednostki(w))
    return polecenie["cel"] if polecenie and polecenie["program"] == "ssh" else None


def _cel_z_aliasu(k: Kontekst, alias: str) -> str:
    """Nazwa serwera, do którego prowadzi alias ssh terminala zdalnego (model dostępów); bez modelu zostaje sam alias."""
    try:
        model = connectivity_tunnel._model_dostepow(k.ustawienia)
        return next((nazwa for nazwa, s in model.serwery.items() if s.alias_ssh == alias), alias)
    except Exception:  # noqa: BLE001 — model dostępów nie jest potrzebny do samej listy
        return alias


def zbierz_terminale(k: Kontekst) -> list[dict[str, Any]]:
    teraz = teraz_unix()
    wlasny_port = str(k.ustawienia.port)
    jednostki_systemd = {w["Id"]: w for w in _jednostki_terminali(k)}
    wpisy: list[dict[str, Any]] = []
    uzyte: set[str] = set()
    for t in _terminale.lista() if _terminale is not None else []:
        w = jednostki_systemd.get(t["jednostka"] or "")
        if t["jednostka"]:
            uzyte.add(t["jednostka"])
        konto = (w or {}).get("User") or (_terminale.konto_terminali(t["serwer"]) if _terminale is not None else None)
        wpisy.append({
            "id": t["id"], "id_krotki": t["id"][:8], "jednostka": t["jednostka"], "serwer": k.ustawienia.serwer, "cel": t["serwer"], "typ": "zdalny" if t["zdalny"] else "lokalny",
            "konto": konto or None, "stan": t["stan"], "powod": t["powod"], "od": iso(teraz - t["czas_s"]), "czas_s": t["czas_s"], "bezczynny_s": t["bezczynny_s"],
            "polaczony": t["polaczony"], "urzadzenie": t["urzadzenie"], "zrodlo_zlecenia": t["zrodlo"], "pochodzenie": "usluga",
            "procesy": int(w["TasksCurrent"]) if w and w.get("TasksCurrent", "").isdigit() else None,
            "mozna_zamknac": t["stan"] == "dziala",
        })
    for nazwa, w in jednostki_systemd.items():
        if nazwa in uzyte or w.get("ActiveState") not in ("active", "activating", "deactivating"):
            continue
        port, identyfikator = WZOR_JEDNOSTKI.fullmatch(nazwa).groups()  # type: ignore[union-attr]
        alias = _cel_zdalny(w)
        start = _start_jednostki(w)
        wpisy.append({
            "id": identyfikator, "id_krotki": identyfikator[:8], "jednostka": nazwa, "serwer": k.ustawienia.serwer,
            "cel": _cel_z_aliasu(k, alias) if alias else k.ustawienia.serwer, "typ": "zdalny" if alias else "lokalny", "konto": w.get("User") or None,
            "stan": "dziala" if w.get("ActiveState") == "active" else "zamykany", "powod": None, "od": iso(start), "czas_s": None if start is None else int(max(teraz - start, 0)),
            "bezczynny_s": None, "polaczony": None, "urzadzenie": None, "zrodlo_zlecenia": None,
            "pochodzenie": "jednostka" if _terminale is None else ("osierocona" if port == wlasny_port else "inna-usluga"),
            "procesy": int(w["TasksCurrent"]) if w.get("TasksCurrent", "").isdigit() else None, "mozna_zamknac": True,
        })
    return wpisy


# --- tmux i screen -------------------------------------------------------------------------------


def konta_z_multiplekserami(k: Kontekst) -> dict[str, set[str]]:
    """Konto → rodzaje (tmux/screen), dla których w `/proc` działa serwer multipleksera; konta bez powłoki logowania i systemowe są pomijane."""
    wynik: dict[str, set[str]] = {}
    try:
        wpisy = [w for w in os.listdir(k.proc) if w.isdigit()]
    except OSError:
        return {}
    for pid in wpisy:
        try:
            # Nazwa programu z `stat` (w nawiasach, może zawierać spacje i dwukropek: „tmux: server”).
            stat = (k.proc / pid / "stat").read_text(encoding="utf-8", errors="replace")
            nazwa = stat[stat.index("(") + 1:stat.rindex(")")]
            rodzaj = next((r for r, nazwy in NAZWY_MULTIPLEKSEROW.items() if nazwa in nazwy), None)
            if rodzaj is None:
                continue
            uid = (k.proc / pid).stat().st_uid
            wpis = pwd.getpwuid(uid)
        except (OSError, KeyError, ValueError):
            continue
        if wpis.pw_uid < PIERWSZY_UID_KONTA or wpis.pw_shell.endswith(POWLOKI_BEZ_LOGOWANIA) or not WZOR_KONTA.fullmatch(wpis.pw_name):
            continue
        wynik.setdefault(wpis.pw_name, set()).add(rodzaj)
    return wynik


def _jako_konto(konto: str, polecenie: list[str]) -> list[str]:
    return ["setpriv", f"--reuid={konto}", f"--regid={konto}", "--init-groups", *polecenie]


def rozbierz_tmux(tekst: str) -> list[dict[str, Any]]:
    sesje = []
    for wiersz in tekst.splitlines()[:MAKS_SESJI_NA_KONTO]:
        pola = wiersz.split("\t")
        if len(pola) != 5 or not pola[1].isdigit() or not pola[2].isdigit():
            continue
        sesje.append({
            "nazwa": pola[0][:120], "okna": int(pola[1]), "utworzono": iso(int(pola[2])), "podlaczona": pola[3].isdigit() and int(pola[3]) > 0,
            "klienci": int(pola[3]) if pola[3].isdigit() else None, "aktywnosc": iso(int(pola[4])) if pola[4].isdigit() else None,
        })
    return sesje


def czas_screen(tekst: str | None) -> str | None:
    """Czas utworzenia sesji screen jako „RRRR-MM-DD GG:MM:SS” (czas serwera, bez strefy): screen pisze go w formacie amerykańskim albo 24-godzinnym; nierozpoznany zostaje tekstem."""
    if not tekst:
        return None
    for format_czasu in FORMATY_CZASU_SCREEN:
        try:
            return datetime.strptime(tekst.strip(), format_czasu).strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue
    return tekst[:40]


def rozbierz_screen(tekst: str) -> list[dict[str, Any]]:
    sesje = []
    for wiersz in tekst.splitlines():
        dopasowanie = WZOR_SCREEN.match(wiersz)
        if dopasowanie is None or len(sesje) >= MAKS_SESJI_NA_KONTO:
            continue
        pid, nazwa, utworzono, stan = dopasowanie.groups()
        sesje.append({"nazwa": f"{pid}.{nazwa}"[:120], "pid": int(pid), "utworzono": czas_screen(utworzono), "podlaczona": stan.lower().startswith(("attached", "multi")), "stan": stan[:40]})
    return sesje


def _sesje_multipleksera(k: Kontekst, konto: str, rodzaj: str) -> dict[str, Any]:
    polecenie = ["tmux", "list-sessions", "-F", FORMAT_TMUX] if rodzaj == "tmux" else ["screen", "-ls"]
    try:
        kod, tekst = poza_sandbox.uruchom(k, _jako_konto(konto, polecenie), LIMIT_MULTIPLEKSERA_S)
    except BladZrodla as blad:
        return {"rodzaj": rodzaj, "dostep": False, "powod": str(blad), "sesje": []}
    sesje = rozbierz_tmux(tekst) if rodzaj == "tmux" else rozbierz_screen(tekst)
    if kod != 0 and not sesje:
        # Brak sesji to nie błąd (`no server running`, `No Sockets found`); błędem jest odmowa uruchomienia polecenia jako konto.
        brak = any(f in tekst.lower() for f in ("no server running", "no sockets found", "no sessions", "error connecting"))
        return {"rodzaj": rodzaj, "dostep": brak, "powod": None if brak else poza_sandbox.ostatni_wiersz(tekst)[:200], "sesje": []}
    return {"rodzaj": rodzaj, "dostep": True, "powod": None, "sesje": sesje}


def zbierz_multipleksery(k: Kontekst) -> dict[str, Any]:
    konta = konta_z_multiplekserami(k)
    zadania = [(konto, rodzaj) for konto in sorted(konta) for rodzaj in sorted(konta[konto])][:MAKS_KONT * 2]
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(4, len(zadania)))) as pula:
        wyniki = list(pula.map(lambda z: _sesje_multipleksera(k, *z), zadania))
    wpisy: dict[str, list[dict[str, Any]]] = {}
    for (konto, _), wynik in zip(zadania, wyniki, strict=True):
        wpisy.setdefault(konto, []).append(wynik)
    return {
        "konta": [{"konto": konto, "serwery": serwery} for konto, serwery in wpisy.items()],
        "uwaga": "Tylko wykaz sesji. Strona nie podłącza się do sesji, nie wysyła do nich znaków i niczego w nich nie zmienia.",
    }


# --- odczyt ----------------------------------------------------------------------------------


def odczytaj(k: Kontekst, parametry: dict[str, Any] | None = None) -> dict[str, Any]:
    """Terminale Diagnostic i sesje tmux/screen kont serwera, na którym działa kod."""
    terminale = bezpiecznie("connectivity.terminale", "Nie udało się odczytać terminali.", lambda: zbierz_terminale(k), z_lista=True)
    return {
        "serwer": k.ustawienia.serwer, "zebrano": iso(teraz_unix()),
        "limity": {"na_sesje": terminal.MAKS_NA_SESJE, "ogolem": terminal.MAKS_OGOLEM, "bezczynnosc_s": terminal.BEZCZYNNOSC_S, "maks_czas_s": terminal.MAKS_CZAS_S},
        "w_pamieci_uslugi": _terminale is not None,
        "terminale": terminale if isinstance(terminale, list) else [], "terminale_blad": None if isinstance(terminale, list) else terminale.get("powod"),
        "multipleksery": bezpiecznie("connectivity.multipleksery", "Nie udało się odczytać sesji tmux i screen.", lambda: zbierz_multipleksery(k)),
    }


# --- akcja: zamknięcie terminala ---------------------------------------------------------------------


def waliduj_cel(akcja: str, cel: Any) -> dict[str, Any]:
    if not isinstance(cel, dict) or set(cel) != {"id"} or not isinstance(cel["id"], str) or not WZOR_ID.fullmatch(cel["id"]):
        raise BladAkcji("zle-zadanie", "Terminal trzeba wskazać identyfikatorem (id): 32 znaki szesnastkowe.")
    return {"id": cel["id"]}


def _znajdz(k: Kontekst, identyfikator: str) -> dict[str, Any] | None:
    return next((t for t in zbierz_terminale(k) if t["id"] == identyfikator and t["stan"] != "zakonczony"), None)


def przygotuj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    t = _znajdz(k, cel["id"])
    if t is None:
        raise BladAkcji("cel-zmienil-sie", "Tego terminala już nie ma na serwerze " + ustawienia.serwer + ". Odśwież listę.")
    if t["stan"] == "zamykany":
        raise BladAkcji("cel-zmienil-sie", "Ten terminal już się zamyka. Odśwież listę.")
    aktywny = t["bezczynny_s"] is not None and t["bezczynny_s"] < 60
    szczegoly = [("Terminal", t["id_krotki"]), ("Serwer docelowy", str(t["cel"])), ("Konto", t["konto"] or "nieznane")]
    if t["czas_s"] is not None:
        szczegoly.append(("Otwarty od", czas_trwania(t["czas_s"])))
    if t["bezczynny_s"] is not None:
        szczegoly.append(("Bez wpisywania i wyjścia", czas_trwania(t["bezczynny_s"])))
    if t["urzadzenie"]:
        szczegoly.append(("Urządzenie", t["urzadzenie"]))
    if t["jednostka"]:
        szczegoly.append(("Jednostka", t["jednostka"]))
    ostrzezenia = [
        "Powłoka dostanie sygnał zakończenia, a jeśli nie zareaguje — zostanie zakończona siłą; razem z nią kończą się wszystkie procesy terminala, także zostawione w tle.",
        "Niezapisana praca w tym terminalu przepadnie. Sesja tmux albo screen uruchomiona z tego terminala na tym serwerze też się kończy.",
    ]
    if t["typ"] == "zdalny":
        ostrzezenia.append(f"To terminal na drugim serwerze ({t['cel']}): zamknięcie kończy połączenie ssh, a zdalna powłoka dostaje sygnał rozłączenia.")
    if t["pochodzenie"] != "usluga":
        ostrzezenia.append("Ten terminal nie jest w pamięci tej usługi (otworzyła go inna usługa diagnostyki albo ta sprzed restartu), więc zostanie zatrzymana jego jednostka systemd.")
    return OpisAkcji(
        f"Zamknąć terminal {t['id_krotki']} ({t['cel']}) na serwerze {ustawienia.serwer}?", ostrzezenia,
        "srednie" if aktywny else "niskie",
        "w terminalu ktoś może teraz pracować." if aktywny else "terminal od dłuższej chwili nic nie robi.",
        "nie", "Zamkniętego terminala nie da się wznowić. Nowy otworzysz z listy terminali; stan poprzedniej powłoki nie wraca.", szczegoly,
    )


def _jednostka_po_id(k: Kontekst, identyfikator: str) -> str | None:
    return next((n for n in (w.get("Id", "") for w in _jednostki_terminali(k)) if n.endswith(f"-{identyfikator}.service")), None)


def _jednostka_nie_dziala(k: Kontekst, jednostka: str) -> bool:
    kod, tekst = k.uruchom(["systemctl", "show", "--no-pager", "-p", "ActiveState", jednostka], LIMIT_POLECENIA_S)
    return kod == 0 and tekst.strip() in ("ActiveState=inactive", "ActiveState=failed")


def wykonaj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    identyfikator = cel["id"]
    jednostka = _jednostka_po_id(k, identyfikator)
    zamknieto_w_pamieci = _terminale is not None and _terminale.zamknij_po_id(identyfikator, "uzytkownik", LIMIT_ZAMKNIECIA_S)
    if not zamknieto_w_pamieci:
        if jednostka is None:
            raise BladAkcji("cel-zmienil-sie", "Tego terminala już nie ma na serwerze " + ustawienia.serwer + ". Odśwież listę.")
        try:
            kod, tekst = k.uruchom(["systemctl", "stop", jednostka], LIMIT_ZAMKNIECIA_S)
        except BladZrodla as blad:
            raise BladAkcji("blad-wykonania", f"Nie udało się zatrzymać jednostki {jednostka}: {blad}") from blad
        if kod != 0:
            raise BladAkcji("blad-wykonania", f"Nie udało się zatrzymać jednostki {jednostka} (kod {kod}).")
    if jednostka is not None:
        koniec = time.monotonic() + LIMIT_ZAMKNIECIA_S
        while not _jednostka_nie_dziala(k, jednostka):
            if time.monotonic() >= koniec:
                raise BladAkcji("blad-wykonania", f"Terminal został zamknięty, ale jednostka {jednostka} nadal działa. Sprawdź jej stan w usługach.")
            spij(KROK_WERYFIKACJI_S)
    return {
        "komunikat": f"Terminal {identyfikator[:8]} został zamknięty" + (f"; jednostka {jednostka} nie działa." if jednostka else "."),
        "szczegoly": {"id": identyfikator, "jednostka": jednostka, "w_pamieci_uslugi": bool(zamknieto_w_pamieci)},
    }
