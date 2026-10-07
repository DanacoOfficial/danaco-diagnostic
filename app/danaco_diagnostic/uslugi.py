"""Usługi systemd: stan, od kiedy, główny proces, pamięć, restarty i to, czy stronie wolno je zrestartować."""

import json
import re
from fnmatch import fnmatchcase
from typing import Any

from . import zarzadzanie_uslugami
from .kontekst import BladPolecenia, Kontekst, bezpiecznie, iso
from .ustawienia import Ustawienia

WLASCIWOSCI = (
    "Id", "Description", "LoadState", "ActiveState", "SubState", "ActiveEnterTimestamp", "InactiveEnterTimestamp",
    "MainPID", "NRestarts", "Type", "UnitFileState", "Result", "TriggeredBy", "ConditionResult",
    "ExecMainCode", "ExecMainStatus", "ExecMainStartTimestamp", "ExecMainExitTimestamp", "Restart",
)
# Rodzaje pliku jednostki, którym `systemctl enable` i `disable` mogą coś zmienić: tylko takie usługi dochodzą do wykazu jako „dodatkowe”.
PLIKI_Z_USTAWIENIEM_STARTU = ("enabled", "enabled-runtime", "disabled")
KOD_ZAKONCZENIA_WYJSCIE = "1"
KODY_ZAKONCZENIA_SYGNAL = ("2", "3")
STANY_AKTYWNE = {"active", "reloading"}
STANY_PRZEJSCIOWE = {"activating", "deactivating"}
STANY_DLUGO_DZIALAJACE = {"simple", "exec", "forking", "notify", "notify-reload", "dbus", "idle"}
STANY_PO_POLSKU = {
    "active": "dziala", "reloading": "dziala", "failed": "awaria", "activating": "uruchamia",
    "deactivating": "zatrzymuje", "inactive": "zatrzymana",
}
WZOR_NAZWY_JEDNOSTKI = re.compile(r"^[A-Za-z0-9@._-]+\.service$")
OPISY_WYNIKU = {
    "exit-code": "program usługi zakończył pracę z błędem",
    "timeout": "uruchomienie albo zatrzymanie trwało dłużej, niż pozwala limit czasu",
    "signal": "program usługi został nagle przerwany przez system albo inny program (sygnał)",
    "core-dump": "program usługi przerwał pracę z powodu wewnętrznego błędu (system zapisał zrzut pamięci)",
    "watchdog": "program usługi przestał odpowiadać, więc system go wyłączył (kontrola watchdog)",
    "start-limit-hit": "usługa była uruchamiana zbyt często w krótkim czasie, więc system wstrzymał kolejne próby",
    "oom-kill": "system zamknął program usługi, bo zabrakło pamięci RAM",
    "resources": "system nie mógł przygotować tego, czego usługa potrzebuje do startu (np. katalogu, konta albo pliku)",
}
OPIS_WYNIKU_NIEZNANEGO = "program usługi zakończył pracę z błędem"


def restart_dozwolony(ustawienia: Ustawienia, jednostka: str) -> bool:
    return zarzadzanie_uslugami.restart_dozwolony(ustawienia, jednostka)


def _rozbierz_show(tekst: str) -> list[dict[str, str]]:
    bloki: list[dict[str, str]] = []
    biezacy: dict[str, str] = {}
    for wiersz in tekst.splitlines():
        if not wiersz.strip():
            if biezacy:
                bloki.append(biezacy)
                biezacy = {}
            continue
        nazwa, _, wartosc = wiersz.partition("=")
        biezacy[nazwa] = wartosc
    if biezacy:
        bloki.append(biezacy)
    return bloki


def czas_systemd(wartosc: str | None) -> str | None:
    if wartosc and wartosc.startswith("@") and wartosc[1:].isdigit():
        return iso(int(wartosc[1:]))
    return None


def _pid(wartosc: str | None) -> int | None:
    return int(wartosc) if wartosc and wartosc.isdigit() and int(wartosc) > 0 else None


def _liczba(wartosc: str | None) -> int | None:
    return int(wartosc) if wartosc and wartosc.isdigit() else None


def _zakonczenie(w: dict[str, str]) -> dict[str, Any]:
    """Ostatnie zakończenie głównego procesu: kod wyjścia albo numer sygnału i czasy (puste, gdy proces jeszcze nie skończył)."""
    zakonczono = czas_systemd(w.get("ExecMainExitTimestamp"))
    kod = w.get("ExecMainCode", "")
    status = _liczba(w.get("ExecMainStatus"))
    return {
        "wynik": w.get("Result") or None,
        "kod_wyjscia": status if zakonczono and kod == KOD_ZAKONCZENIA_WYJSCIE else None,
        "sygnal": status if zakonczono and kod in KODY_ZAKONCZENIA_SYGNAL else None,
        "uruchomiono": czas_systemd(w.get("ExecMainStartTimestamp")),
        "zakonczono": zakonczono,
    }


def _uwaga(stan: str, w: dict[str, str], autostart: bool | None) -> str | None:
    if stan == "awaria":
        powod = OPISY_WYNIKU.get(w.get("Result", ""), OPIS_WYNIKU_NIEZNANEGO)
        wyzwalacze = w.get("TriggeredBy", "").split()
        if wyzwalacze:
            harmonogram = "harmonogram " if all(x.endswith(".timer") for x in wyzwalacze) else "na żądanie "
            return (
                f"Przyczyna przy ostatnim uruchomieniu: {powod}. Usługa nie musi działać stale — uruchamia ją "
                f"{harmonogram}{', '.join(wyzwalacze)}. Sprawdź jej dziennik, żeby błąd nie powtórzył się przy następnym uruchomieniu."
            )
        if w.get("Type") == "oneshot":
            return f"Przyczyna przy ostatnim uruchomieniu: {powod}. To usługa jednorazowa, więc nie musi działać stale. Sprawdź jej dziennik."
        return f"Przyczyna: {powod}. Od tego czasu usługa nie działa — sprawdź jej dziennik albo uruchom ją ponownie."
    if stan == "uruchamia" and w.get("SubState") == "auto-restart":
        return "Usługa nie może się uruchomić: każdy start kończy się błędem. Sprawdź jej dziennik."
    if stan == "zatrzymana" and autostart:
        return "Usługa powinna działać (uruchamia się razem z serwerem), ale teraz jest zatrzymana. Uruchom ją ponownie albo sprawdź jej dziennik."
    return None


def _nasza_usluga(ustawienia: Ustawienia, jednostka: str) -> bool:
    return jednostka.startswith("danaco-") or any(fnmatchcase(jednostka, w) for w in ustawienia.uslugi_restart)


def _do_listy(ustawienia: Ustawienia, w: dict[str, str]) -> bool:
    """Do głównej listy trafiają usługi działające, w awarii, w przejściu oraz własne usługi włączone, które powinny działać, a stoją."""
    aktywny = w.get("ActiveState", "")
    nazwa = w.get("Id", "")
    if w.get("UnitFileState") == "transient" and aktywny in ("failed", "inactive"):
        return False
    if aktywny in ("failed", *STANY_PRZEJSCIOWE):
        return True
    if aktywny in STANY_AKTYWNE:
        return w.get("SubState") != "exited" or _nasza_usluga(ustawienia, nazwa)
    return (
        aktywny == "inactive"
        and _nasza_usluga(ustawienia, nazwa)
        and w.get("UnitFileState") in ("enabled", "enabled-runtime")
        and w.get("Type") in STANY_DLUGO_DZIALAJACE
        and w.get("ConditionResult") == "yes"
        and not w.get("TriggeredBy")
    )


def _dodatkowa(ustawienia: Ustawienia, w: dict[str, str]) -> bool:
    """Usługa spoza głównej listy, którą da się zarządzać: zamaskowana, własna zatrzymana albo zatrzymana z ustawieniem startu.

    Nie wchodzi do alarmów ani do liczników problemów, bo zatrzymanie takiej usługi jest zwykle zamierzone.
    """
    if w.get("LoadState") == "masked":
        return True
    if w.get("LoadState") != "loaded" or w.get("UnitFileState") == "transient":
        return False
    return w.get("UnitFileState") in PLIKI_Z_USTAWIENIEM_STARTU or _nasza_usluga(ustawienia, w.get("Id", ""))


def _usluga(k: Kontekst, w: dict[str, str], dodatkowa: bool) -> dict[str, Any]:
    stan = STANY_PO_POLSKU.get(w.get("ActiveState", ""), "zatrzymana")
    autostart = None if not w.get("UnitFileState") else w["UnitFileState"] in ("enabled", "enabled-runtime")
    nazwa = w["Id"]
    akcje, blokady = zarzadzanie_uslugami.ocen_akcje(k.ustawienia, w)
    grupa = k.pamiec_grup.get(("usluga", nazwa))
    return {
        "jednostka": nazwa,
        "opis": w.get("Description") or None,
        "stan": stan,
        "pod_stan": w.get("SubState") or None,
        "od": czas_systemd(w.get("ActiveEnterTimestamp") if stan == "dziala" else w.get("InactiveEnterTimestamp"))
        or czas_systemd(w.get("InactiveEnterTimestamp")),
        "pid": _pid(w.get("MainPID")),
        "pamiec_b": grupa["pamiec_b"] if grupa and stan != "zatrzymana" else None,
        "restarty": int(w["NRestarts"]) if w.get("NRestarts", "").isdigit() else None,
        "restart_dozwolony": restart_dozwolony(k.ustawienia, nazwa),
        "akcje": akcje,
        "blokady": blokady,
        "dodatkowa": dodatkowa,
        "wlasna": _nasza_usluga(k.ustawienia, nazwa),
        "zamaskowana": w.get("LoadState") == "masked",
        "plik_jednostki": w.get("UnitFileState") or None,
        "autostart": autostart,
        "uwaga": _uwaga(stan, w, autostart),
        **_zakonczenie(w),
        "wyzwalacze": w.get("TriggeredBy", "").split(),
        "typ": w.get("Type") or None,
        "restart_polityka": w.get("Restart") or None,
    }


def odczytaj_jednostki(k: Kontekst, nazwy: list[str], wlasciwosci: tuple[str, ...] = WLASCIWOSCI) -> list[dict[str, str]]:
    kod, tekst = k.uruchom(["systemctl", "show", "--timestamp=unix", "--no-pager", "-p", ",".join(wlasciwosci), *nazwy], 15.0)
    if kod != 0:
        raise BladPolecenia("Polecenie systemctl show zakończyło się błędem.")
    return _rozbierz_show(tekst)


def zbierz(k: Kontekst) -> list[dict[str, Any]] | dict[str, Any]:
    def odczyt() -> list[dict[str, Any]]:
        kod, tekst = k.uruchom(["systemctl", "list-units", "--type=service", "--all", "--output=json", "--no-pager"], 15.0)
        if kod != 0:
            raise BladPolecenia("Polecenie systemctl list-units zakończyło się błędem.")
        nazwy = [
            j["unit"] for j in json.loads(tekst)
            if j.get("load", "loaded") in ("loaded", "masked") and zarzadzanie_uslugami.nazwa_poprawna(j["unit"])
            and not zarzadzanie_uslugami.szablon_bez_instancji(j["unit"])
        ]
        uslugi = []
        for w in odczytaj_jednostki(k, nazwy):
            if w.get("LoadState") == "loaded" and _do_listy(k.ustawienia, w):
                uslugi.append(_usluga(k, w, False))
            elif _dodatkowa(k.ustawienia, w):
                uslugi.append(_usluga(k, w, True))
        kolejnosc = {"awaria": 0, "uruchamia": 1, "zatrzymuje": 1, "zatrzymana": 2, "dziala": 3}
        uslugi.sort(key=lambda u: (u["dodatkowa"], kolejnosc[u["stan"]], u["jednostka"]))
        return uslugi

    return bezpiecznie("uslugi", "Nie udało się odczytać usług systemd.", odczyt, z_lista=True)
