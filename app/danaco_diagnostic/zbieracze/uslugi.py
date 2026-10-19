"""Usługi systemd: stan, od kiedy, główny proces, pamięć, restarty i to, czy stronie wolno je zrestartować.

Zbieracz zna też ocenę działań możliwych dla jednostki (`ocen_akcje`, `restart_dozwolony`) i nazwy tych działań: stan usługi niesie ich
listę, więc ocena leży tu, a moduł akcji `domeny/zarzadzanie/uslugi_akcje.py` importuje ją stąd (zależność idzie od domeny do zbieracza,
nigdy odwrotnie)."""

import json
import re
import time
from fnmatch import fnmatchcase
from typing import Any

from .. import jednostki, krytyczne, opisy_uslug
from ..dziennik import dziennik
from ..kontekst import BladPolecenia, BladZrodla, Kontekst, bezpiecznie, iso
from ..ustawienia import Ustawienia

WLASCIWOSCI = (
    "Id", "Description", "LoadState", "ActiveState", "SubState", "ActiveEnterTimestamp", "InactiveEnterTimestamp",
    "MainPID", "NRestarts", "Type", "UnitFileState", "Result", "TriggeredBy", "ConditionResult",
    "ExecMainCode", "ExecMainStatus", "ExecMainStartTimestamp", "ExecMainExitTimestamp", "Restart", "WorkingDirectory", "ExecStart",
    "FragmentPath",
)
# Rodzaje pliku jednostki, którym `systemctl enable` i `disable` mogą coś zmienić: tylko takie usługi dochodzą do wykazu jako „dodatkowe”.
PLIKI_Z_USTAWIENIEM_STARTU = ("enabled", "enabled-runtime", "disabled")
LIMIT_LISTY_S = 15.0
PLIKI_JEDNOSTEK_WAZNE_S = 60.0
KOD_ZAKONCZENIA_WYJSCIE = "1"
KODY_ZAKONCZENIA_SYGNAL = ("2", "3")
STANY_AKTYWNE = {"active", "reloading"}
STANY_PRZEJSCIOWE = {"activating", "deactivating"}
# Wartości `Type=` usług, które mają działać stale (w przeciwieństwie do `oneshot`): tylko takie zatrzymane usługi są odstępstwem od normy.
TYPY_USLUG_STALYCH = {"simple", "exec", "forking", "notify", "notify-reload", "dbus", "idle"}
STANY_DLUGO_DZIALAJACE = TYPY_USLUG_STALYCH  # alias do fali 3 (dawna nazwa)
STANY_PO_POLSKU = {
    "active": "dziala", "reloading": "dziala", "failed": "awaria", "activating": "uruchamia",
    "deactivating": "zatrzymuje", "inactive": "zatrzymana",
}
OPISY_WYNIKU = {
    "exit-code": "program {rodzaj} zakończył pracę z błędem",
    "timeout": "uruchomienie albo zatrzymanie trwało dłużej, niż pozwala limit czasu",
    "signal": "program {rodzaj} został nagle przerwany przez system albo inny program (sygnał)",
    "core-dump": "program {rodzaj} przerwał pracę z powodu wewnętrznego błędu (system zapisał zrzut pamięci)",
    "watchdog": "program {rodzaj} przestał odpowiadać, więc system go wyłączył (kontrola watchdog)",
    "start-limit-hit": "usługa była uruchamiana zbyt często w krótkim czasie, więc system wstrzymał kolejne próby",
    "oom-kill": "system zamknął program {rodzaj}, bo zabrakło pamięci RAM",
    "resources": "system nie mógł przygotować tego, czego usługa potrzebuje do startu (np. katalogu, konta albo pliku)",
}
OPIS_WYNIKU_NIEZNANEGO = "program {rodzaj} zakończył pracę z błędem"

RESTART = "restart-uslugi"
ZATRZYMAJ = "zatrzymaj-usluge"
URUCHOM = "uruchom-usluge"
WLACZ = "wlacz-usluge-przy-starcie"
WYLACZ = "wylacz-usluge-przy-starcie"
AKCJE_USLUG = (RESTART, ZATRZYMAJ, URUCHOM, WLACZ, WYLACZ)
STANY_DZIALAJACE = ("active", "reloading", "activating")
STANY_ZATRZYMANE = ("inactive", "failed")
POWODY_PLIKU_JEDNOSTKI = {
    "static": "To usługa wbudowana, bez ustawienia uruchamiania przy starcie: uruchamia ją system albo inna usługa, więc nie da się jej włączyć ani wyłączyć.",
    "indirect": "Ta usługa uruchamia się przez inną, powiązaną jednostkę i nie ma własnego ustawienia uruchamiania przy starcie.",
    "generated": "Tę usługę utworzył system automatycznie, więc jej uruchamiania przy starcie nie da się zmienić.",
    "transient": "To usługa tymczasowa, utworzona na chwilę. Zniknie sama, więc jej uruchamiania przy starcie nie da się zmienić.",
    "alias": "To inna nazwa tej samej usługi. Uruchamianie przy starcie ustawia się przy jej głównej nazwie.",
    "linked": "Plik tej usługi jest tylko dowiązaniem do pliku spoza systemu, więc jej uruchamiania przy starcie nie da się zmienić z tej strony.",
    "linked-runtime": "Plik tej usługi jest tylko dowiązaniem do pliku spoza systemu, więc jej uruchamiania przy starcie nie da się zmienić z tej strony.",
}
POWOD_ZAMASKOWANEJ = (
    "Usługa jest zamaskowana, czyli celowo zablokowana w systemie: nie da się jej uruchomić ani włączyć przy starcie. "
    "Odblokowanie wymaga zmiany w systemie poza tą stroną."
)
ETYKIETY_STANU = {
    "dziala": "działa", "awaria": "zatrzymana z błędem", "uruchamia": "uruchamia się",
    "zatrzymuje": "zatrzymuje się", "zatrzymana": "zatrzymana",
}


def opis_wyniku(wynik: str | None, rodzaj_jednostki: str = "usługi") -> str:
    """Przyczyna zakończenia jednostki po polsku; `rodzaj_jednostki` w dopełniaczu („usługi”, „zadania”) wchodzi do opisu programu."""
    return OPISY_WYNIKU.get(wynik or "", OPIS_WYNIKU_NIEZNANEGO).format(rodzaj=rodzaj_jednostki)


def nazwa_poprawna(jednostka: Any) -> bool:
    return jednostki.nazwa_jednostki_poprawna(jednostka, "service")


def szablon_bez_instancji(jednostka: str) -> bool:
    return "@." in jednostka


def ocen_akcje(w: dict[str, str]) -> tuple[list[str], dict[str, str]]:
    """Akcje możliwe dla jednostki o właściwościach `w` oraz powody, dla których systemd nie wykona akcji mającej sens dla jej stanu
    (usługa zamaskowana, bez ustawienia uruchamiania przy starcie). Krytyczność usługi niczego tu nie odbiera: okno potwierdzenia opisuje skutki."""
    jednostka = w.get("Id", "")
    if not nazwa_poprawna(jednostka) or szablon_bez_instancji(jednostka):
        return [], {}
    akcje: list[str] = []
    blokady: dict[str, str] = {}
    ladowanie, plik, aktywny = w.get("LoadState", ""), w.get("UnitFileState", ""), w.get("ActiveState", "")
    if ladowanie == "masked" or plik.startswith("masked"):
        return [], {URUCHOM: POWOD_ZAMASKOWANEJ, WLACZ: POWOD_ZAMASKOWANEJ}
    if ladowanie != "loaded":
        return [], {}
    if aktywny in STANY_DZIALAJACE:
        akcje += [ZATRZYMAJ, RESTART]
    elif aktywny in STANY_ZATRZYMANE:
        akcje.append(URUCHOM)
    if plik in ("enabled", "enabled-runtime"):
        akcje.append(WYLACZ)
    elif plik == "disabled":
        akcje.append(WLACZ)
    elif plik:
        blokady[WLACZ] = POWODY_PLIKU_JEDNOSTKI.get(plik, "Uruchamiania tej usługi przy starcie nie da się zmienić z tej strony.")
    return akcje, blokady


def restart_dozwolony(jednostka: str) -> bool:
    # Restart zatrzymanej usługi ją uruchamia, więc dotyczy każdej poprawnej nazwy usługi, także krytycznej.
    return nazwa_poprawna(jednostka) and not szablon_bez_instancji(jednostka)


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


def katalog_uslugi(w: dict[str, str]) -> str | None:
    """Katalog, z którego usługa pochodzi: WorkingDirectory albo pierwsza ścieżka w katalogu projektów lub usług z ExecStart."""
    katalog = w.get("WorkingDirectory", "").lstrip("!-")
    if katalog.startswith("/"):
        return katalog
    wiersz = w.get("ExecStart", "")
    return next((s for s in re.findall(r"/[^\s;{}]+", wiersz) if opisy_uslug.projekt_z_katalogu(s) is not None), None)


def _sciezka(tekst: str | None) -> str | None:
    """Ścieżka bezwzględna z właściwości systemd albo None (pusta wartość, `~` katalogu domowego)."""
    return tekst if tekst and tekst.startswith("/") else None


def _uwaga(stan: str, w: dict[str, str], autostart: bool | None) -> str | None:
    if stan == "awaria":
        powod = opis_wyniku(w.get("Result"))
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
        and w.get("Type") in TYPY_USLUG_STALYCH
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


def _usluga(k: Kontekst, w: dict[str, str], dodatkowa: bool, niewczytana: bool = False) -> dict[str, Any]:
    stan = STANY_PO_POLSKU.get(w.get("ActiveState", ""), "zatrzymana")
    autostart = None if not w.get("UnitFileState") else w["UnitFileState"] in ("enabled", "enabled-runtime")
    nazwa = w["Id"]
    akcje, blokady = ocen_akcje(w)
    krytyczna = krytyczne.usluga(nazwa)
    grupa = k.pamiec_grup.get(("usluga", nazwa))
    opis = opisy_uslug.opisz_usluge(nazwa, w.get("Description"), katalog_uslugi(w), w.get("UnitFileState") == "transient")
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
        "restart_dozwolony": restart_dozwolony(nazwa),
        "akcje": akcje,
        "blokady": blokady,
        "krytyczna": krytyczna is not None,
        "skutki_krytyczne": None if krytyczna is None else {"zatrzymanie": krytyczna.zatrzymanie, "wylaczenie": krytyczna.wylaczenie, "restart": krytyczna.restart or None},
        "dodatkowa": dodatkowa,
        "niewczytana": niewczytana,
        "wlasna": _nasza_usluga(k.ustawienia, nazwa),
        "zamaskowana": w.get("LoadState") == "masked",
        "plik_jednostki": w.get("UnitFileState") or None,
        "sciezka_jednostki": _sciezka(w.get("FragmentPath")),
        "katalog_roboczy": _sciezka(w.get("WorkingDirectory", "").lstrip("!-")),
        "autostart": autostart,
        "uwaga": _uwaga(stan, w, autostart and not dodatkowa),
        **_zakonczenie(w),
        "wyzwalacze": w.get("TriggeredBy", "").split(),
        "typ": w.get("Type") or None,
        "restart_polityka": w.get("Restart") or None,
        "projekt": opis.projekt,
        "waznosc": opis.waznosc,
        "opis_prosty": opis.tekst,
    }


def odczytaj_jednostki(k: Kontekst, nazwy: list[str], wlasciwosci: tuple[str, ...] = WLASCIWOSCI) -> list[dict[str, str]]:
    return jednostki.odczytaj_bloki(k, nazwy, wlasciwosci)


def _poprawna_do_listy(nazwa: Any) -> bool:
    return isinstance(nazwa, str) and nazwa_poprawna(nazwa) and not szablon_bez_instancji(nazwa)


def _nazwy_niewczytanych(k: Kontekst, wczytane: set[str]) -> list[str]:
    """Usługi z plikiem włączonym albo wyłączonym, których systemd nie trzyma w pamięci, więc `list-units --all` ich nie zwraca.

    Brak tej listy nie psuje głównego wykazu: błąd trafia do dziennika usługi, a wykaz zostaje bez grupy niewczytanych.
    Lista plików jednostek zmienia się rzadko, a jej odczyt trwa ok. 0,3 s, więc jest ponawiany co `PLIKI_JEDNOSTEK_WAZNE_S`.
    """
    zapamietane = k.poprzednia.get("uslugi_pliki_jednostek")
    if zapamietane is not None and time.monotonic() - zapamietane[0] < PLIKI_JEDNOSTEK_WAZNE_S:
        nazwy = zapamietane[1]
    else:
        try:
            kod, tekst = k.uruchom(
                ["systemctl", "list-unit-files", "--type=service", "--state=" + ",".join(PLIKI_Z_USTAWIENIEM_STARTU), "--output=json", "--no-pager"], LIMIT_LISTY_S)
            if kod != 0:
                raise BladPolecenia("Polecenie systemctl list-unit-files zakończyło się błędem.")
            pliki = json.loads(tekst)
        except (BladZrodla, ValueError) as blad:
            dziennik.blad_zrodla("uslugi-niewczytane", blad)
            return []
        nazwy = [p.get("unit_file") for p in pliki if isinstance(p, dict)] if isinstance(pliki, list) else []
        k.poprzednia["uslugi_pliki_jednostek"] = (time.monotonic(), nazwy)
    return sorted({n for n in nazwy if _poprawna_do_listy(n) and n not in wczytane})


def zbierz(k: Kontekst) -> list[dict[str, Any]] | dict[str, Any]:
    def odczyt() -> list[dict[str, Any]]:
        kod, tekst = k.uruchom(["systemctl", "list-units", "--type=service", "--all", "--output=json", "--no-pager"], LIMIT_LISTY_S)
        if kod != 0:
            raise BladPolecenia("Polecenie systemctl list-units zakończyło się błędem.")
        nazwy = [j["unit"] for j in json.loads(tekst) if j.get("load", "loaded") in ("loaded", "masked") and _poprawna_do_listy(j["unit"])]
        niewczytane = set(_nazwy_niewczytanych(k, set(nazwy)))
        uslugi = []
        widziane: set[str] = set()
        # `systemctl show` wczytuje jednostkę na chwilę, więc niewczytana dostaje pełne właściwości; alias zwraca blok jednostki
        # głównej, który mógł już przyjść pod własną nazwą. Niewczytana, która zdążyła ruszyć, trafia do zwykłego podziału.
        for w in odczytaj_jednostki(k, [*nazwy, *sorted(niewczytane)]):
            nazwa = w.get("Id", "")
            if not nazwa or nazwa in widziane:
                continue
            widziane.add(nazwa)
            if nazwa in niewczytane and w.get("ActiveState") == "inactive":
                if w.get("LoadState") == "loaded" and w.get("UnitFileState") in PLIKI_Z_USTAWIENIEM_STARTU:
                    uslugi.append(_usluga(k, w, True, niewczytana=True))
            elif w.get("LoadState") == "loaded" and _do_listy(k.ustawienia, w):
                uslugi.append(_usluga(k, w, False))
            elif _dodatkowa(k.ustawienia, w):
                uslugi.append(_usluga(k, w, True))
        kolejnosc = {"awaria": 0, "uruchamia": 1, "zatrzymuje": 1, "zatrzymana": 2, "dziala": 3}
        uslugi.sort(key=lambda u: (u["dodatkowa"], u["niewczytana"], kolejnosc[u["stan"]], u["jednostka"]))
        return uslugi

    return bezpiecznie("uslugi", "Nie udało się odczytać usług systemd.", odczyt, z_lista=True)
