# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Wersje Code CLI na serwerze dla zakładki Danaco Config: dane aktualizacji z `stan-automatu.json` i akcje „Wróć do poprzedniej” oraz
ręczne przypięcie przetestowanej wersji.

Automat (`danaco-code-cli auto-update`) pobiera, testuje w środowisku staging i po zaliczonym teście od razu przypina produkcję, więc przycisku
„Zainstaluj” nie ma: akcja `przypnij-wersje-code-cli` służy do ręcznego przypięcia wersji już przetestowanej w staging, gdy
automat tego nie zrobił (stan `przetestowana-mozna-wdrozyc`). Pliku stanu moduł nie zmienia: zapisuje go wyłącznie `danaco-code-cli`.
"""

import re
from typing import Any

from . import code_cli_stages as etapy_code_cli
from .config_git import ostatnie_wiersze
from .config_registry import stan_automatu
from .context import BladZrodla, Kontekst, unix_z_iso
from .action_description import OpisAkcji
from .outside_sandbox import uruchom as uruchom_poza_sandbox
from .settings import Ustawienia
from .authentication import BladAkcji

WROC = "wroc-wersje-code-cli"
PRZYPNIJ = "przypnij-wersje-code-cli"
AKCJE = (WROC, PRZYPNIJ)
WZOR_WERSJI = re.compile(r"^\d{1,3}\.\d{1,3}\.\d{1,3}\Z")
FORMAT_STANU = 1
# Automat chodzi raz na dobę: stan starszy niż dwie doby oznacza, że timer nie działa.
MAKS_WIEK_STANU_S = 2 * 86400
OSTRZEZENIE_NIEWDROZONEJ_S = 86400
ALARM_KRYTYCZNY_NIEWDROZONEJ_S = 3 * 86400
LIMIT_COFNIECIA_S = 300.0
LIMIT_PRZYPIECIA_S = 120.0


def _wersja_etapu(stan: dict[str, Any], etap: str) -> str | None:
    return (etapy_code_cli.odczyt(stan, etap) or {}).get("wersja")


def widok(u: Ustawienia, teraz_unix: float) -> dict[str, Any]:
    """Dane aktualizacji Code CLI tego serwera dla ekranu; bez pliku stanu `dostepne` jest fałszywe z powodem."""
    stan = stan_automatu(u)
    if stan is None:
        return {"dostepne": False, "serwer": u.serwer, "powod": f"Brak stanu automatu wersji Code CLI ({u.danaco_config.magazyn / 'stan-automatu.json'}): automat jeszcze nie działał albo plik jest nieczytelny."}
    if stan.get("format") != FORMAT_STANU:
        return {"dostepne": False, "serwer": u.serwer, "powod": f"Nieznany format stanu automatu ({stan.get('format')}); program obsługuje format {FORMAT_STANU}."}
    ocena = stan.get("ocena") or {}
    staging = etapy_code_cli.odczyt(stan.get("testy"), etapy_code_cli.STAGING) or {}
    produkcja = _wersja_etapu(stan, etapy_code_cli.PRODUKCJA)
    poprzednia = (stan.get("poprzednia_produkcja") or {}).get("wersja")
    zapisano = unix_z_iso(stan.get("zapisano"))
    wiek = None if zapisano is None else max(0.0, teraz_unix - zapisano)
    bledne = [p for p in staging.get("pozycje", []) if p.get("wynik") in ("blad", "uwaga")]
    wycofana_wczesniej = (stan.get("wycofane") or {}).get(ocena.get("wersja")) if ocena.get("wersja") else None
    return {
        "dostepne": True, "serwer": u.serwer, "format": stan["format"], "zapisano": stan.get("zapisano"), "nieswiezy": wiek is not None and wiek > MAKS_WIEK_STANU_S,
        "dostepna": stan.get("dostepna"), "staging": etapy_code_cli.odczyt(stan, etapy_code_cli.STAGING), "produkcja": etapy_code_cli.odczyt(stan, etapy_code_cli.PRODUKCJA), "poprzednia_produkcja": stan.get("poprzednia_produkcja"),
        "wycofane": stan.get("wycofane") or {}, "wymagana_kontrola_produkcji": stan.get("wymagana_kontrola_produkcji"), "automat": stan.get("automat"),
        "aktualizacja": {
            "kod": ocena.get("kod"), "tekst": ocena.get("tekst"), "wersja": ocena.get("wersja"), "alarm": bool(ocena.get("alarm")),
            "przetestowana": ocena.get("kod") == "przetestowana-mozna-wdrozyc", "mozna_przypiac": bool(ocena.get("mozna_wdrozyc")),
            "wycofana_wczesniej": wycofana_wczesniej, "przetestowana_od": ocena.get("produkcja_najwczesniej"),
        },
        "test_staging": None if not staging else {
            "wersja": staging.get("wersja"), "czas": staging.get("czas"), "czas_trwania_s": staging.get("czas_trwania_s"), "wynik": staging.get("wynik"),
            "przyczyny": staging.get("przyczyny") or [], "pozycje_do_uwagi": bledne, "liczba_pozycji": len(staging.get("pozycje", [])),
        },
        "akcje": {
            "wroc": {"dostepna": bool(poprzednia), "wersja": poprzednia, "powod": None if poprzednia else "Historia przypięć nie zawiera poprzedniej wersji produkcji."},
            "przypnij": {
                "dostepna": bool(ocena.get("mozna_wdrozyc")), "wersja": ocena.get("wersja") if ocena.get("mozna_wdrozyc") else None,
                "powod": None if ocena.get("mozna_wdrozyc") else "Nie ma wersji przetestowanej w staging i niewdrożonej na produkcję.",
            },
        },
        "produkcja_wersja": produkcja,
    }


def naruszenia(u: Ustawienia, teraz_unix: float) -> list[dict[str, Any]]:
    """Sytuacje wymagające uwagi właściciela wynikające ze stanu automatu: z ich listy `alerts.py` robi alarmy."""
    dane = widok(u, teraz_unix)
    if not dane["dostepne"]:
        return []
    wynik: list[dict[str, Any]] = []
    aktualizacja, automat = dane["aktualizacja"], dane.get("automat") or {}
    if dane["nieswiezy"]:
        wynik.append({
            "klucz": "stan-nieswiezy", "poziom": "ostrzezenie", "od": dane["zapisano"],
            "tekst": "Automat wersji Code CLI nie zapisał stanu od ponad dwóch dób, więc nowe wersje nie są pobierane ani testowane.",
            "rada": "Sprawdź timer danaco-code-cli-auto-update.timer (systemctl list-timers) i dziennik jednostki danaco-code-cli-auto-update.",
        })
    if aktualizacja["kod"] in ("blad-automatu", "niezaliczona", "wycofana"):
        przyczyny = automat.get("przyczyny") or (dane.get("test_staging") or {}).get("przyczyny") or []
        opisy = {
            "blad-automatu": "Ostatni przebieg automatu wersji Code CLI zakończył się błędem; produkcja zostaje bez zmian.",
            "niezaliczona": f"Test wersji Code CLI {aktualizacja['wersja']} w staging nie został zaliczony; produkcja zostaje bez zmian.",
            "wycofana": f"Wersja Code CLI {aktualizacja['wersja']} została wycofana awaryjnie i czeka na nowy test.",
        }
        wynik.append({
            "klucz": aktualizacja["kod"], "poziom": "krytyczny", "od": automat.get("czas") or dane["zapisano"],
            "tekst": opisy[aktualizacja["kod"]] + (" Przyczyny: " + "; ".join(str(p) for p in przyczyny[:3]) + "." if przyczyny else ""),
            "rada": "Szczegóły testu są w zakładce Danaco Config › Wersje Code CLI. Po poprawce uruchom ręcznie test staging (polecenie danaco-code-cli test staging).",
        })
    elif aktualizacja["przetestowana"] and aktualizacja["mozna_przypiac"]:
        od = unix_z_iso(aktualizacja["przetestowana_od"])
        wiek = None if od is None else teraz_unix - od
        if wiek is not None and wiek >= OSTRZEZENIE_NIEWDROZONEJ_S:
            wynik.append({
                "klucz": "niewdrozona", "poziom": "krytyczny" if wiek >= ALARM_KRYTYCZNY_NIEWDROZONEJ_S else "ostrzezenie", "od": aktualizacja["przetestowana_od"],
                "tekst": f"Wersja Code CLI {aktualizacja['wersja']} przeszła test w staging, ale nie jest na produkcji od {int(wiek // 86400)} d.",
                "rada": "Automat wdraża takie wersje sam. Przypnij ją ręcznie przyciskiem w zakładce Danaco Config › Wersje Code CLI albo sprawdź, dlaczego automat tego nie zrobił.",
            })
    if dane.get("wymagana_kontrola_produkcji"):
        wymog = dane["wymagana_kontrola_produkcji"]
        wynik.append({
            "klucz": "wymagana-kontrola", "poziom": "ostrzezenie", "od": wymog.get("od"),
            "tekst": "Po awaryjnym cofnięciu wersji Code CLI produkcja czeka na kontrolę: " + str(wymog.get("powod") or "brak opisu") + ".",
            "rada": "Uruchom kontrolę produkcji: danaco-code-cli check production.",
        })
    return wynik


# --- akcje -----------------------------------------------------------------------------------------------------------


def waliduj_cel(akcja: str, cel: Any) -> dict[str, Any]:
    if akcja == WROC:
        if cel not in ({}, None, {"etap": "produkcja"}):
            raise BladAkcji("zle-zadanie", "Ta akcja przyjmuje tylko etap „produkcja”.")
        return {"etap": "produkcja"}
    if not isinstance(cel, dict) or set(cel) != {"wersja"} or not isinstance(cel["wersja"], str) or not WZOR_WERSJI.match(cel["wersja"]):
        raise BladAkcji("zle-zadanie", "Wersję trzeba podać jako numer w postaci 2.1.296.")
    return {"wersja": cel["wersja"]}


def _widok_akcji(k: Kontekst, u: Ustawienia) -> dict[str, Any]:
    dane = widok(u, k.teraz_unix())
    if not dane["dostepne"]:
        raise BladAkcji("cel-niedozwolony", dane["powod"])
    return dane


def przygotuj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    dane = _widok_akcji(k, ustawienia)
    produkcja = dane["produkcja"]["wersja"] if dane.get("produkcja") else "brak"
    serwer = ustawienia.serwer
    if akcja == WROC:
        zasada = dane["akcje"]["wroc"]
        if not zasada["dostepna"]:
            raise BladAkcji("cel-niedozwolony", zasada["powod"])
        return OpisAkcji(
            f"Wrócić na serwerze {serwer} do poprzedniej wersji Code CLI {zasada['wersja']}?",
            [f"Produkcja przejdzie z wersji {produkcja} na {zasada['wersja']}: nowe uruchomienia miejsc użyją starszej wersji Code CLI, działające sesje zostają na swojej.",
             f"Wersja {produkcja} zostanie oznaczona jako wycofana i wróci na produkcję dopiero po nowym, zaliczonym teście staging.",
             "Po cofnięciu program uruchomi obowiązkową kontrolę produkcji."],
            "srednie", "cofnięcie pomija wymóg testu staging, a wycofana wersja nie wróci sama przy najbliższym przebiegu automatu.", "tak",
            f"Wersję {produkcja} przypnij ponownie przyciskiem „Przypnij” po zaliczonym teście staging.",
            [("Serwer", serwer), ("Obecna produkcja", produkcja), ("Poprzednia wersja", zasada["wersja"]), ("Polecenie", "danaco-code-cli rollback production")],
        )
    zasada = dane["akcje"]["przypnij"]
    if not zasada["dostepna"] or zasada["wersja"] != cel["wersja"]:
        raise BladAkcji("cel-zmienil-sie", f"Wersja {cel['wersja']} nie jest teraz przetestowana i gotowa do przypięcia. " + (zasada["powod"] or "Odśwież stronę."))
    return OpisAkcji(
        f"Przypiąć wersję Code CLI {cel['wersja']} do produkcji na serwerze {serwer}?",
        [f"Produkcja przejdzie z wersji {produkcja} na {cel['wersja']}: nowe uruchomienia miejsc użyją nowej wersji Code CLI.",
         "Wersja przeszła test staging; skrypt po przypięciu sprawdza produkcję i odmówi, jeśli kontrola staging nie jest aktualna."],
        "niskie", "wersja jest przetestowana w staging, a poprzednia zostaje do cofnięcia.", "tak",
        "Przycisk „Wróć do poprzedniej” przywraca poprzednią wersję produkcji.",
        [("Serwer", serwer), ("Obecna produkcja", produkcja), ("Przypinana wersja", cel["wersja"]), ("Polecenie", f"danaco-code-cli pin production {cel['wersja']}")],
    )


def _uruchom(k: Kontekst, u: Ustawienia, argumenty: list[str], limit_s: float) -> tuple[int, str]:
    try:
        return uruchom_poza_sandbox(k, [str(u.danaco_config.program), "--server", u.serwer, *argumenty], limit_s)
    except BladZrodla as blad:
        raise BladAkcji("blad-wykonania", str(blad)) from blad


def wykonaj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    dane = _widok_akcji(k, ustawienia)
    if akcja == WROC:
        poprzednia = dane["akcje"]["wroc"]
        if not poprzednia["dostepna"]:
            raise BladAkcji("cel-niedozwolony", poprzednia["powod"])
        kod, wyjscie = _uruchom(k, ustawienia, ["rollback", "production"], LIMIT_COFNIECIA_S)
        if kod != 0:
            raise BladAkcji("blad-wykonania", f"Cofnięcie produkcji nie powiodło się: {ostatnie_wiersze(wyjscie)}")
        kod_kontroli, kontrola = _uruchom(k, ustawienia, ["check", "production"], LIMIT_COFNIECIA_S)
        if kod_kontroli != 0:
            raise BladAkcji("blad-wykonania", f"Produkcja wróciła do wersji {poprzednia['wersja']}, ale kontrola produkcji zgłasza uwagi: {ostatnie_wiersze(kontrola)}")
        return {"komunikat": f"Produkcja wróciła do wersji Code CLI {poprzednia['wersja']} i kontrola produkcji jest poprawna.", "szczegoly": {"wersja": poprzednia["wersja"]}}
    zasada = dane["akcje"]["przypnij"]
    if not zasada["dostepna"] or zasada["wersja"] != cel["wersja"]:
        raise BladAkcji("cel-zmienil-sie", f"Wersja {cel['wersja']} nie jest teraz gotowa do przypięcia. Odśwież stronę.")
    kod, wyjscie = _uruchom(k, ustawienia, ["pin", "production", cel["wersja"]], LIMIT_PRZYPIECIA_S)
    if kod != 0:
        raise BladAkcji("blad-wykonania", f"Przypięcie wersji nie powiodło się: {ostatnie_wiersze(wyjscie)}")
    kod_kontroli, kontrola = _uruchom(k, ustawienia, ["check", "production"], LIMIT_COFNIECIA_S)
    if kod_kontroli != 0:
        raise BladAkcji("blad-wykonania", f"Wersja {cel['wersja']} jest przypięta, ale kontrola produkcji zgłasza uwagi: {ostatnie_wiersze(kontrola)}. Rozważ „Wróć do poprzedniej”.")
    return {"komunikat": f"Wersja Code CLI {cel['wersja']} jest na produkcji i kontrola produkcji jest poprawna.", "szczegoly": {"wersja": cel["wersja"]}}
