# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Synchronizacja repozytorium konfiguracji (danaco-config) serwer ↔ GitHub ↔ drugi serwer i złożenie miejsc Code CLI — jednym przyciskiem.

Odczyt `config-synchronizacja` (przez `odczyty_zarzadzania`, więc dla każdego serwera) pokazuje: zatwierdzenie HEAD, gałąź, liczbę plików
zmienionych ręcznie (niezatwierdzonych), zatwierdzenia przed i za repozytorium zdalnym, gotowość publikacji z powodami blokady, miejsca Code CLI tego
serwera, których konfiguracja złożona jest starsza niż pliki w repozytorium, oraz plan synchronizacji (kroki, które wykona akcja).
Z `{"pobierz": true}` odczyt najpierw odświeża kopię gałęzi zdalnej (`git fetch`, tylko odnośniki — pliki robocze się nie zmieniają).

Akcja `synchronizuj-konfiguracje` (okno skutków, dziennik napraw) wykonuje plan po kolei: pobranie stanu zdalnego → wysłanie zatwierdzeń panelu
do GitHuba (tylko serwer zapisu) → pobranie nowych zatwierdzeń (`pull --ff-only`, bez scalania) → złożenie miejsc z nieaktualną konfiguracją
prawdziwym `render` (z próbą). Odmawia, gdy repozytorium ma ręczne zmiany albo klony się rozjechały — tego panel nie scala. Zwraca dziennik kroków
i zatwierdzenie sprzed pobrania (punkt powrotu dla administratora).
"""

from __future__ import annotations

from typing import Any

from . import config_write as config_zapis, config_resources as config_zasoby
from .config_git import blokada_zapisu, git
from .config_registry import nieaktualne_zlozenie, stan_zlozony, wczytaj_rejestr
from .context import BladZrodla, Kontekst
from .action_description import OpisAkcji
from .settings import Ustawienia
from .authentication import BladAkcji

ODCZYT = "config-synchronizacja"
SYNCHRONIZUJ = "synchronizuj-konfiguracje"
AKCJE = (SYNCHRONIZUJ,)
MAKS_MIEJSC = 60


def _git(u: Ustawienia, *argumenty: str, siec: bool = False) -> tuple[int, str]:
    try:
        return git(u, *argumenty, siec=siec)
    except BladZrodla as blad:
        return 1, str(blad)


def _head(u: Ustawienia) -> dict[str, Any] | None:
    kod, wyjscie = _git(u, "log", "-1", "--format=%h%x1f%s%x1f%cI")
    if kod != 0 or "\x1f" not in wyjscie:
        return None
    sha, temat, czas = (wyjscie.strip().split("\x1f") + ["", ""])[:3]
    return {"commit": sha, "temat": temat[:160], "czas": czas or None}


def _niezatwierdzone(u: Ustawienia) -> int | None:
    kod, wyjscie = _git(u, "status", "--porcelain", "--untracked-files=no")
    return None if kod != 0 else sum(1 for w in wyjscie.splitlines() if w.strip())


def _miejsca_do_zlozenia(u: Ustawienia, wszystkie: bool = False) -> tuple[int, list[dict[str, str]]]:
    """(liczba miejsc tego serwera ze złożoną konfiguracją, miejsca, w których pliki zmieniły się po złożeniu; z `wszystkie` — każde złożone miejsce)."""
    rejestr = wczytaj_rejestr(u)
    zlozone_razem, do_zlozenia = 0, []
    for identyfikator, miejsce in sorted(rejestr.miejsca.items()):
        zlozone = stan_zlozony(u, miejsce["projekt"], miejsce["miejsce"])
        if zlozone is None:
            continue
        zlozone_razem += 1
        powod = "złożenie wszystkich miejsc na żądanie" if wszystkie else nieaktualne_zlozenie(u, miejsce, zlozone)
        if powod and len(do_zlozenia) < MAKS_MIEJSC:
            do_zlozenia.append({"miejsce": identyfikator, "powod": powod})
    return zlozone_razem, do_zlozenia


def _plan(u: Ustawienia, stan_pub: dict[str, Any], niezatwierdzone: int | None, do_zlozenia: list[dict[str, str]]) -> tuple[list[str], list[str]]:
    """(kroki, przeszkody): co zrobi synchronizacja i czego nie zrobi (powód do decyzji). Przeszkoda w wysyłaniu nie blokuje złożenia miejsc;
    ręczne zmiany i rozjechana historia blokują pobieranie."""
    kroki: list[str] = []
    przeszkody: list[str] = []
    przed, za = stan_pub.get("przed"), stan_pub.get("za")
    if niezatwierdzone:
        przeszkody.append(f"W repozytorium jest {niezatwierdzone} ręcznie zmienionych plików bez zatwierdzenia — panel ich nie zatwierdza ani nie nadpisuje.")
    if przed and za:
        przeszkody.append(f"Klon ma {przed} własnych zatwierdzeń, a GitHub {za} innych — rozjechane historie scala administrator, nie panel.")
    if przed and not za:
        if stan_pub.get("ten_serwer_zapisuje") and stan_pub.get("gotowa"):
            kroki.append(f"Wyślij {przed} zatwierdzeń konfiguracji do GitHuba.")
        elif stan_pub.get("ten_serwer_zapisuje"):
            przeszkody.extend(stan_pub.get("powody") or ["Publikacja nie jest gotowa."])
        else:
            przeszkody.append(f"Ten serwer ma {przed} zatwierdzeń, których nie ma w GitHubie; wysyła je tylko serwer zapisu {u.serwer_akcji}.")
    if za and not przed and not niezatwierdzone:
        kroki.append(f"Pobierz {za} nowych zatwierdzeń z GitHuba (bez scalania).")
    if do_zlozenia or (za and not przed and not niezatwierdzone):
        kroki.append("Złóż miejsca Code CLI, których pliki zmieniły się po ostatnim złożeniu" + (f" ({len(do_zlozenia)} teraz)" if do_zlozenia else "") + ".")
    return kroki, przeszkody


def odczytaj(k: Kontekst, parametry: dict[str, Any] | None) -> dict[str, Any]:
    parametry = parametry or {}
    if set(parametry) - {"pobierz"} or not isinstance(parametry.get("pobierz", False), bool):
        raise BladAkcji("zle-zadanie", "Odczyt synchronizacji przyjmuje tylko parametr pobierz (prawda albo fałsz).")
    u = k.ustawienia
    pobrano = None
    if parametry.get("pobierz"):
        publikacja = u.danaco_config.publikacja
        kod, wyjscie = _git(u, "fetch", publikacja.zdalne, publikacja.galaz, siec=True)
        pobrano = "ok" if kod == 0 else config_zapis.ostatnie_wiersze(wyjscie)
    stan_pub = config_zasoby.stan_publikacji(u)
    niezatwierdzone = _niezatwierdzone(u)
    zlozone, do_zlozenia = _miejsca_do_zlozenia(u)
    kroki, przeszkody = _plan(u, stan_pub, niezatwierdzone, do_zlozenia)
    return {
        "serwer": u.serwer, "head": _head(u), "niezatwierdzone": niezatwierdzone, "publikacja": stan_pub, "pobrano": pobrano,
        "miejsca_zlozone": zlozone, "do_zlozenia": do_zlozenia, "plan": kroki, "przeszkody": przeszkody,
        "zgodny": not kroki and not przeszkody, "wymaga_decyzji": bool(przeszkody) and not kroki,
    }


def waliduj_cel(akcja: str, cel: Any) -> dict[str, Any]:
    if cel in ({}, None):
        return {}
    if isinstance(cel, dict) and set(cel) == {"wszystkie"} and isinstance(cel["wszystkie"], bool):
        return {"wszystkie": True} if cel["wszystkie"] else {}
    raise BladAkcji("zle-zadanie", "Synchronizacja przyjmuje tylko parametr wszystkie (prawda albo fałsz).")


def _stan_do_akcji(k: Kontekst, wszystkie: bool = False) -> dict[str, Any]:
    stan = odczytaj(k, {"pobierz": True})
    if wszystkie:
        # Złożenie na żądanie: każde złożone miejsce tego serwera, także gdy panel nie wykrył zmiany jego plików.
        _, stan["do_zlozenia"] = _miejsca_do_zlozenia(k.ustawienia, True)
        stan["plan"], stan["przeszkody"] = _plan(k.ustawienia, stan["publikacja"], stan["niezatwierdzone"], stan["do_zlozenia"])
    if stan["pobrano"] != "ok":
        raise BladAkcji("blad-wykonania", f"Nie udało się pobrać stanu repozytorium zdalnego: {stan['pobrano']}")
    if not stan["plan"] and stan["przeszkody"]:
        raise BladAkcji("cel-niedozwolony", "Nie ma kroku, który panel może wykonać: " + " ".join(stan["przeszkody"]))
    if not stan["plan"]:
        raise BladAkcji("cel-niedozwolony", f"Konfiguracja na serwerze {k.ustawienia.serwer} jest zgodna z GitHubem, a miejsca są złożone — nie ma czego synchronizować.")
    return stan


def przygotuj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    stan = _stan_do_akcji(k, bool(cel.get("wszystkie")))
    head = stan["head"] or {}
    return OpisAkcji(
        f"Zsynchronizować konfigurację i złożyć wszystkie miejsca na serwerze {ustawienia.serwer}?" if cel.get("wszystkie") else f"Zsynchronizować konfigurację na serwerze {ustawienia.serwer}?",
        [*stan["plan"], *(f"Bez zmian (do decyzji): {p}" for p in stan["przeszkody"]), "Kroki idą po kolei; błąd zatrzymuje dalsze, a dziennik pokaże, co zrobiono.",
         "Złożenie miejsca z próbą: miejsce, które nie przejdzie próby Code CLI, zostaje przy poprzedniej działającej konfiguracji."],
        "srednie", "zmienia konfigurację Code CLI używaną przez nowe sesje tego serwera.", "czesciowo",
        f"Pobrane zatwierdzenia i złożenia można cofnąć zmianą po zmianie w Danaco Config › Historia zmian; punkt powrotu repozytorium: {head.get('commit') or '?'}.",
        [("Serwer", ustawienia.serwer), ("Zatwierdzenie teraz", f"{head.get('commit') or '?'} {head.get('temat') or ''}".strip()),
         ("Przed GitHubem / za GitHubem", f"{stan['publikacja'].get('przed')} / {stan['publikacja'].get('za')}"),
         ("Miejsca do złożenia", ", ".join(m["miejsce"] for m in stan["do_zlozenia"]) or "—")],
    )


def wykonaj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    u = ustawienia
    dziennik: list[str] = []
    with blokada_zapisu(u):
        stan = _stan_do_akcji(k, bool(cel.get("wszystkie")))
        przed_pobraniem = (stan["head"] or {}).get("commit")
        dziennik.append(f"Stan: zatwierdzenie {przed_pobraniem}, przed GitHubem {stan['publikacja'].get('przed')}, za GitHubem {stan['publikacja'].get('za')}.")
        dziennik.extend(f"Pominięto (do decyzji): {p}" for p in stan["przeszkody"])
        publikacja = u.danaco_config.publikacja
        if any(k.startswith("Wyślij ") for k in stan["plan"]):
            wynik = config_zapis.publikuj(u)
            if not wynik["opublikowano"]:
                raise BladAkcji("blad-wykonania", f"Wysłanie do GitHuba nie powiodło się: {wynik['powod']} Dziennik: " + " ".join(dziennik))
            dziennik.append(f"Wysłano {stan['publikacja']['przed']} zatwierdzeń do GitHuba.")
        if any(k.startswith("Pobierz ") for k in stan["plan"]):
            kod, wyjscie = _git(u, "pull", "--ff-only", publikacja.zdalne, publikacja.galaz, siec=True)
            if kod != 0:
                raise BladAkcji("blad-wykonania", f"Pobranie zatwierdzeń nie powiodło się (bez scalania): {config_zapis.ostatnie_wiersze(wyjscie)} Dziennik: " + " ".join(dziennik))
            dziennik.append(f"Pobrano {stan['publikacja']['za']} zatwierdzeń z GitHuba (poprzednio {przed_pobraniem}).")
        _, do_zlozenia = _miejsca_do_zlozenia(u, bool(cel.get("wszystkie")))
        miejsca = [m["miejsce"] for m in do_zlozenia]
        if miejsca:
            zlozone, nieudane, powod = config_zasoby._zloz_miejsca(k, u, miejsca)
            if zlozone:
                dziennik.append("Złożono: " + ", ".join(zlozone) + ".")
            if nieudane:
                dziennik.append(f"Nie złożono {nieudane} (zostaje poprzednia konfiguracja): {powod}")
                raise BladAkcji("blad-wykonania", f"Miejsce {nieudane} nie przeszło próby złożenia; pozostałe kroki wykonano. Dziennik: " + " ".join(dziennik))
        else:
            dziennik.append("Miejsca Code CLI są złożone z aktualnych plików.")
    head = _head(u) or {}
    return {"komunikat": f"Konfiguracja na serwerze {u.serwer} zsynchronizowana (zatwierdzenie {head.get('commit') or '?'}).", "wiersze": dziennik,
            "szczegoly": {"commit": head.get("commit"), "poprzednio": przed_pobraniem}}
