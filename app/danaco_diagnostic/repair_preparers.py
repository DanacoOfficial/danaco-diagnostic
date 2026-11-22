# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Przygotowawcy kolejki napraw: moduły tylko do odczytu, które ze stanu serwera i jego alarmów budują `Propozycja` (polecenie, kontrole skutku, cofnięcie, ryzyko).

Przygotowawca nie wykonuje niczego i nie zna wykonania akcji: ten moduł nie importuje `akcje` ani `repair_verification`. Wykonanie następuje wyłącznie po zatwierdzeniu
przez właściciela (okno z poleceniem, kontrolami i cofnięciem). Każdy przygotowawca ma identyfikator z `ustawienia.PRZYGOTOWAWCY_KOLEJKI`, własny włącznik w widoku i opcje
w `repair_queue.preparers.<id>`; zwraca listę propozycji dla problemów, które widzi w tym stanie, a kolejka sama dba o deduplikację, wygasanie i ponowne przygotowanie.

Ten moduł obejmuje naprawy na istniejących akcjach. Nowe akcje (Veeam, ograniczanie zapisu, zombie,
wybór procesu przy braku pamięci, sprzątanie dysku, wdrożenie konfiguracji) obejmuje `repair_preparers_new_actions` (razem z Caddy,
zakończenie procesu i przywrócenie dostępu); przygotowawca może zwrócić też `Decyzja` („Wymaga decyzji”, gdy bezpiecznej naprawy nie ma).
"""

import fnmatch
import glob
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import caddy_read as caddy_odczyt, units as jednostki, containers as kontenery, containers_actions as kontenery_akcje, critical as krytyczne, connections as polaczenia, directory_check as porzadek, repair_preflight, repair_queue, tasks as zadania, services_management as zarzadzanie_uslugami
from . import session_processes as modul_sesji
from .alerts import kontener_z_bledem
from .context import BladZrodla, czas_trwania, unix_z_iso
from .repair_queue import Decyzja, Propozycja
from .authentication import BladAkcji

Przygotowawca = Callable[[Any, dict[str, Any], dict[str, Any]], list[Propozycja | Decyzja]]
PRZYGOTOWAWCY: dict[str, Przygotowawca] = {}

# Nazwy akcji istniejących w katalogu napraw (stałe modułów odczytu albo litery wprost: moduł nie importuje wykonania).
AKCJA_URUCHOM_USLUGE = zarzadzanie_uslugami.URUCHOM
AKCJA_RESTART_USLUGI = zarzadzanie_uslugami.RESTART
AKCJA_ZATRZYMAJ_USLUGE = zarzadzanie_uslugami.ZATRZYMAJ
AKCJA_URUCHOM_ZADANIE = "uruchom-zadanie-teraz"
AKCJA_WLACZ_ZADANIE = "wlacz-zadanie"
AKCJA_WYLACZ_ZADANIE = "wylacz-zadanie"
AKCJA_URUCHOM_KONTENER = kontenery_akcje.URUCHOM
AKCJA_ZATRZYMAJ_KONTENER = kontenery_akcje.ZATRZYMAJ
AKCJA_RESTART_KONTENERA = kontenery_akcje.RESTART
AKCJA_POZOSTALOSCI = "zakoncz-pozostalosci"
AKCJA_NAPRAWA_POLACZEN = polaczenia.AKCJA_NAPRAWY
AKCJA_POPRAWKI_BEZPIECZENSTWA = "aktualizuj-bezpieczenstwa"
AKCJA_RESTART_SERWERA = "restart-serwera"
AKCJA_ZATRZYMAJ_MASZYNE = "zatrzymaj-maszyne"
AKCJA_URUCHOM_MASZYNE = "uruchom-maszyne"
# Akcje, które przygotowawcy istniejących akcji proponują albo wskazują jako cofnięcie: każda musi mieć weryfikator skutku (test rejestru).
AKCJE_KOLEJKI = frozenset({
    AKCJA_URUCHOM_USLUGE, AKCJA_RESTART_USLUGI, AKCJA_ZATRZYMAJ_USLUGE, AKCJA_URUCHOM_ZADANIE, AKCJA_WLACZ_ZADANIE, AKCJA_WYLACZ_ZADANIE, AKCJA_URUCHOM_KONTENER,
    AKCJA_ZATRZYMAJ_KONTENER, AKCJA_RESTART_KONTENERA, AKCJA_POZOSTALOSCI, AKCJA_NAPRAWA_POLACZEN, AKCJA_POPRAWKI_BEZPIECZENSTWA, AKCJA_RESTART_SERWERA,
    AKCJA_ZATRZYMAJ_MASZYNE, AKCJA_URUCHOM_MASZYNE,
})
DOMYSLNE_JEDNOSTKI_DO_URUCHOMIENIA = ("danaco-*.service", "e-kancelaria*.service")
DOMYSLNE_JEDNOSTKI_WYKLUCZONE = ("danaco-diagnostic.service", "ssh*.service", "docker.service", "postgresql*.service")
# Kontrole monitora e-kancelaria.app, które mają jednostkę (opcja `check_to_unit` rozszerza mapę); kontrole biznesowe (kolejka, sprawy, konta, bieg) nie mają naprawy.
DOMYSLNA_MAPA_KONTROLI_EKANCELARII = {
    "proxy": "danaco-e-kancelaria-analysis-proxy.service", "engine": "danaco-e-kancelaria-analysis-service.service", "generator-pdf": "danaco-e-kancelaria-pdf-generator.service",
}
KONTROLE_BIZNESOWE = frozenset({"kolejka", "sprawy", "konta", "bieg"})
ZRODLO_KONTROLI_EKANCELARII = "e-kancelaria"
WZOR_BLEDU_PRZEJSCIOWEGO = re.compile(r"sieci|network|connection|połączen|timed? ?out|temporar|chwilowo|zajęt|busy|locked|unavailable|try again", re.IGNORECASE)
KODY_PRZEJSCIOWE = frozenset({69, 75, 124})
WYNIKI_PRZEJSCIOWE = frozenset({"timeout", "signal", "resources", "watchdog"})  # "watchdog" to wartość `Result` z systemd
LINIE_DZIENNIKA_W_PLANIE = 5
LINIE_DZIENNIKA_KONTENERA = 20
MAKS_PAKIETOW_W_PLANIE = 12
OKNO_PONOWIENIA_TEGO_SAMEGO_BLEDU_S = 7 * 86400
UWAGA_PRZYGOTOWANIA = "Przygotowanie niczego nie wykonuje: naprawa ruszy dopiero po zatwierdzeniu."
WZOR_PORTU_PROXY = re.compile(r"(?:https?://)?(?:127\.0\.0\.1|localhost|\[::1\]):(\d+)")


def przygotowawca(identyfikator: str) -> Callable[[Przygotowawca], Przygotowawca]:
    def zapisz(funkcja: Przygotowawca) -> Przygotowawca:
        PRZYGOTOWAWCY[identyfikator] = funkcja
        return funkcja

    return zapisz


def _lista(sekcja: Any) -> list[dict[str, Any]]:
    if isinstance(sekcja, list):
        return [x for x in sekcja if isinstance(x, dict)]
    if isinstance(sekcja, dict) and isinstance(sekcja.get("lista"), list):
        return [x for x in sekcja["lista"] if isinstance(x, dict)]
    return []


def _slownik(sekcja: Any) -> dict[str, Any]:
    return sekcja if isinstance(sekcja, dict) and sekcja.get("dostepne") is not False else {}


def _pasuje(nazwa: str, wzorce: tuple[str, ...] | list[str]) -> bool:
    return any(fnmatch.fnmatchcase(nazwa, w) for w in wzorce)


def _alarmy(stan: dict[str, Any]) -> list[dict[str, Any]]:
    return _lista(stan.get("alarmy"))


def _alarm_o_id(stan: dict[str, Any], identyfikator: str) -> dict[str, Any] | None:
    return next((a for a in _alarmy(stan) if a.get("id") == identyfikator), None)


def _kontrola(nazwa: str, oczekiwane: str, settle_s: int, deadline_s: int) -> dict[str, Any]:
    return {"name": nazwa, "expected": oczekiwane, "settle_s": settle_s, "deadline_s": deadline_s}


def _cofniecie(akcja: str, cel: dict[str, Any], opis: str, ryzyko: str, powod: str) -> dict[str, Any]:
    return {"action": akcja, "target": cel, "description": opis, "risk": ryzyko, "risk_reason": powod}


def _plan(polecenie: str, warunki: list[str], kontrole: list[dict[str, Any]], cofniecie: dict[str, Any] | None, ryzyko: str, powod_ryzyka: str,
          powod_braku_cofniecia: str | None = None, **dodatkowe: Any) -> dict[str, Any]:
    plan: dict[str, Any] = {
        "command": polecenie, "preconditions": warunki, "verify": kontrole, "undo": cofniecie, "risk": ryzyko, "risk_reason": powod_ryzyka, "note": UWAGA_PRZYGOTOWANIA,
        **dodatkowe,
    }
    if cofniecie is None:
        plan["undo_reason"] = powod_braku_cofniecia or "Ta naprawa nie ma cofnięcia."
    return plan


def _ryzyko(ryzyko: str, krytyczna: bool) -> str:
    return "wysokie" if krytyczna else ryzyko


def _ostatnia_porazka_tego_celu(k: Any, klucz: str) -> dict[str, Any] | None:
    """Ostatnia nieudana pozycja kolejki dla tego celu z ostatniego tygodnia (do decyzji, czy kolejna próba ma sens)."""
    teraz = k.teraz_unix()
    wpisy = [p for p in repair_queue.pozycje(k.ustawienia) if p.get("key") == klucz and p["state"] == repair_queue.FAILED]
    wpisy = [p for p in wpisy if teraz - (unix_z_iso(p.get("updated_at")) or 0.0) <= OKNO_PONOWIENIA_TEGO_SAMEGO_BLEDU_S]
    return max(wpisy, key=lambda p: p.get("updated_at") or "", default=None)


def _polecenie_startu(nazwa: str, po_awarii: bool) -> str:
    return f"systemctl reset-failed {nazwa} && systemctl start {nazwa}" if po_awarii else f"systemctl start {nazwa}"


# --- 1. usługa zatrzymana z błędem albo zatrzymana, choć powinna działać ---------------------------------------------------


@przygotowawca("service_start")
def service_start(k: Any, stan: dict[str, Any], opcje: dict[str, Any]) -> list[Propozycja]:
    """`reset-failed` (po limicie startów) i start usługi, która nie działa: stan `failed` (Restart=always wyczerpał limit startów) albo zatrzymana, choć włączona przy starcie.

    Pomija usługi jednorazowe i uruchamiane przez timer (ich awarię opisuje alarm zadania), usługi w pętli restartów (inny przygotowawca), usługi spoza listy
    `include_units` albo z listy `exclude_units` oraz usługi, których uruchomienie system uznaje za groźne."""
    dolaczone = tuple(opcje.get("include_units") or DOMYSLNE_JEDNOSTKI_DO_URUCHOMIENIA)
    wykluczone = tuple(opcje.get("exclude_units") or DOMYSLNE_JEDNOSTKI_WYKLUCZONE)
    z_zadan = zadania.uslugi_zadan(stan.get("zadania"))
    w_petli = {a.get("cel") for a in _alarmy(stan) if a.get("obszar") == "usluga" and a.get("poziom") == "krytyczny"}
    wynik: list[Propozycja] = []
    for u in _lista(stan.get("uslugi")):
        nazwa = u.get("jednostka")
        if not isinstance(nazwa, str) or u.get("dodatkowa") or nazwa in z_zadan or nazwa in w_petli:
            continue
        if u.get("stan") not in ("awaria", "zatrzymana") or u.get("typ") == "oneshot" or u.get("wyzwalacze"):
            continue
        if AKCJA_URUCHOM_USLUGE not in (u.get("akcje") or []) or not _pasuje(nazwa, dolaczone) or _pasuje(nazwa, wykluczone):
            continue
        if krytyczne.groza_uruchomienia(nazwa) is not None or (u["stan"] == "zatrzymana" and u.get("autostart") is not True):
            continue
        krytyczna = bool(u.get("krytyczna"))
        awaria = u["stan"] == "awaria"
        cel = {"jednostka": nazwa}
        wynik.append(Propozycja(
            preparer="service_start", server=k.ustawienia.serwer, action=AKCJA_URUCHOM_USLUGE, target=cel, name="Uruchom usługę", kind="usluga", area="uslugi",
            problem=f"Usługa {nazwa} {'zatrzymała się z błędem' if awaria else 'jest zatrzymana, choć uruchamia się razem z serwerem'}"
                    + (f" (wynik: {u['wynik']})." if awaria and u.get("wynik") else "."),
            alarm_id=f"usluga:{nazwa}:ostrzezenie", cause=f"{u['stan']}:{u.get('wynik') or ''}",
            plan=_plan(
                _polecenie_startu(nazwa, awaria),
                [f"usługa nadal jest w stanie {'failed' if awaria else 'inactive'}", "to nie jest usługa jednorazowa ani uruchamiana przez timer", "system nie uznaje jej uruchomienia za groźne"],
                [_kontrola("ActiveState", "active", 60, 180), _kontrola("NRestarts", "bez wzrostu przez 60 s", 60, 180), _kontrola("Alarm usługi", "zniknął z listy alarmów", 60, 180)],
                _cofniecie(AKCJA_ZATRZYMAJ_USLUGE, cel, "Zatrzymanie usługi tym samym przyciskiem.", "srednie", "zatrzymana usługa przestaje odpowiadać"),
                _ryzyko("niskie", krytyczna), "to usługa krytyczna dla serwera" if krytyczna else "uruchomienie usługi, która nie działa, nie przerywa niczego innego",
            ),
        ))
    return wynik


# --- 2. pętla restartów usługi -----------------------------------------------------------------------------------------------


@przygotowawca("service_crashloop_stop")
def service_crashloop_stop(k: Any, stan: dict[str, Any], opcje: dict[str, Any]) -> list[Propozycja]:
    """Zatrzymanie usługi, która restartuje się w kółko (alarm krytyczny „restarty” albo „nie może się uruchomić”): ponowne uruchomienie nie pomoże, dopóki przyczyna trwa.
    Plan pokazuje ostatnie wpisy dziennika usługi. Usługi krytyczne dla serwera i bez akcji zatrzymania są pomijane."""
    wynik: list[Propozycja] = []
    uslugi = {u.get("jednostka"): u for u in _lista(stan.get("uslugi"))}
    widziane: set[str] = set()
    for alarm in _alarmy(stan):
        if alarm.get("obszar") != "usluga" or alarm.get("poziom") != "krytyczny" or not isinstance(alarm.get("cel"), str):
            continue
        nazwa = alarm["cel"]
        u = uslugi.get(nazwa)
        if u is None or nazwa in widziane or u.get("dodatkowa") or u.get("krytyczna") or AKCJA_ZATRZYMAJ_USLUGE not in (u.get("akcje") or []):
            continue
        widziane.add(nazwa)
        cel = {"jednostka": nazwa}
        try:
            wiersze = zarzadzanie_uslugami.wiersze_dziennika(k, nazwa)[-LINIE_DZIENNIKA_W_PLANIE:]
        except BladZrodla:
            wiersze = []
        restarty = u.get("restarty")
        wynik.append(Propozycja(
            preparer="service_crashloop_stop", server=k.ustawienia.serwer, action=AKCJA_ZATRZYMAJ_USLUGE, target=cel, name="Zatrzymaj usługę", kind="usluga", area="uslugi",
            problem=f"Usługa {nazwa} restartuje się w kółko ({restarty if restarty is not None else 'wiele'} restartów).", alarm_id=alarm["id"], cause="crashloop",
            plan=_plan(
                f"systemctl stop {nazwa}", ["licznik restartów nadal rośnie", "usługa nie jest krytyczna dla serwera"],
                [_kontrola("ActiveState", "inactive", 5, 60), _kontrola("NRestarts", "bez nowych restartów przez 60 s", 5, 60)],
                _cofniecie(AKCJA_URUCHOM_USLUGE, cel, "Uruchomienie usługi tym samym przyciskiem (przyczyna pętli musi być wcześniej usunięta).", "srednie", "usługa może znów wpaść w pętlę"),
                "srednie", "usługa przestanie odpowiadać, ale i tak nie działa poprawnie", log=wiersze,
            ),
        ))
    return wynik


# --- 3. zadanie zakończone błędem ---------------------------------------------------------------------------------------------


def blad_zadania_przejsciowy(z: dict[str, Any]) -> bool:
    """Czy błąd zadania wygląda na przejściowy (przekroczenie czasu, sygnał, brak zasobów, zajęta blokada, brak sieci); inne błędy powtarzają się deterministycznie."""
    if z.get("wynik_systemd") in WYNIKI_PRZEJSCIOWE or z.get("kod_wyjscia") in KODY_PRZEJSCIOWE:
        return True
    return bool(WZOR_BLEDU_PRZEJSCIOWEGO.search(str(z.get("komunikat") or "")))


@przygotowawca("task_retry")
def task_retry(k: Any, stan: dict[str, Any], opcje: dict[str, Any]) -> list[Propozycja]:
    """Ponowne uruchomienie zadania, które zakończyło się błędem. Z `transient_only` (domyślnie) tylko błąd wyglądający na przejściowy; ten sam błąd po nieudanej
    próbie (ostatni tydzień) to już eskalacja: kolejna próba nie jest przygotowywana. Zadania groźne przy uruchomieniu (restart serwera) są pomijane."""
    tylko_przejsciowe = bool(opcje.get("transient_only", True))
    wynik: list[Propozycja] = []
    for z in zadania.zadania_z_stanu(stan.get("zadania")):
        timer = z.get("zadanie")
        if not isinstance(timer, str) or z.get("timer_awaria") or not z.get("wlaczone") or z.get("wynik") != "blad":
            continue
        if not z.get("uruchom_mozliwe") or z.get("dziala_teraz") or z.get("uruchomienie_grozne"):
            continue
        przejsciowy = blad_zadania_przejsciowy(z)
        if tylko_przejsciowe and not przejsciowy:
            continue
        przyczyna = f"{z.get('wynik_systemd')}:{z.get('kod_wyjscia')}:{z.get('sygnal')}"
        cel = {"jednostka": timer}
        ostatnia = _ostatnia_porazka_tego_celu(k, repair_queue.klucz_celu(k.ustawienia.serwer, AKCJA_URUCHOM_ZADANIE, cel))
        if ostatnia is not None and ostatnia.get("cause") == przyczyna:
            continue
        kopia, kosz = bool(z.get("kopia")), "kosz" in timer
        wynik.append(Propozycja(
            preparer="task_retry", server=k.ustawienia.serwer, action=AKCJA_URUCHOM_ZADANIE, target=cel, name="Uruchom zadanie ponownie", kind="zadanie", area="zadania",
            problem=f"Zadanie {zadania.nazwa_do_pokazania(timer)} zakończyło się błędem" + (f": {z['komunikat']}" if z.get("komunikat") else "."), cause=przyczyna,
            alarm_id=f"zadanie:{timer}:blad:{'krytyczny' if kopia else 'ostrzezenie'}",
            plan=_plan(
                f"systemctl start {z.get('usluga') or timer.replace('.timer', '.service')}",
                ["zadanie nie trwa teraz", "to nie jest zadanie restartujące serwer", "błąd wygląda na przejściowy" if przejsciowy else "błąd nie wygląda na przejściowy (opcja transient_only wyłączona)"],
                [_kontrola("Wynik zadania", "sukces", 0, 900), _kontrola("Alarm zadania", "zniknął z listy alarmów", 0, 900)], None,
                "srednie" if kopia or kosz else "niskie", "zadanie obciąża serwer albo usuwa dane" if kopia or kosz else "zadanie robi to samo, co i tak robi według harmonogramu",
                powod_braku_cofniecia="Uruchomionego zadania nie da się zatrzymać z tej strony, a harmonogram się nie zmienia.",
            ),
        ))
    return wynik


# --- 9. e-kancelaria.app: komponent z kontroli monitora -------------------------------------------------------------------------


@przygotowawca("ekancelaria_component_restart")
def ekancelaria_component_restart(k: Any, stan: dict[str, Any], opcje: dict[str, Any]) -> list[Propozycja]:
    """Uruchomienie albo restart jednostki komponentu, którego kontrola monitora e-kancelaria.app jest w stanie `blad` (mapa `check_to_unit`). Kontrole biznesowe
    (kolejka, sprawy, konta, bieg) nie mają naprawy. Liczby analiz w toku diagnostyka nie zna, więc dla usługi analiz plan ma ostrzeżenie do sprawdzenia przed zatwierdzeniem."""
    mapa = {**DOMYSLNA_MAPA_KONTROLI_EKANCELARII, **(opcje.get("check_to_unit") or {})}
    uslugi = {u.get("jednostka"): u for u in _lista(stan.get("uslugi"))}
    wynik: list[Propozycja] = []
    for zrodlo in _lista(_slownik(stan.get("kontrole")).get("zrodla")):
        if zrodlo.get("zrodlo") != ZRODLO_KONTROLI_EKANCELARII or zrodlo.get("blad") or zrodlo.get("nieswieze"):
            continue
        for kontrola in _lista(zrodlo.get("kontrole")):
            klucz = kontrola.get("klucz")
            jednostka = mapa.get(klucz) if isinstance(klucz, str) and klucz not in KONTROLE_BIZNESOWE else None
            u = uslugi.get(jednostka)
            if kontrola.get("stan") != "blad" or jednostka is None or u is None or not u.get("restart_dozwolony"):
                continue
            nie_dziala = u.get("stan") in ("awaria", "zatrzymana")
            if krytyczne.groza_uruchomienia(jednostka) is not None:
                continue
            analysis_service = klucz == "engine"
            warunki = [f"kontrola „{klucz}” monitora e-kancelaria.app nadal zgłasza błąd", "wynik monitora jest świeży"]
            if analysis_service:
                warunki.append("przed zatwierdzeniem sprawdź, czy nie trwają analizy (diagnostyka nie zna ich liczby)")
            wynik.append(Propozycja(
                preparer="ekancelaria_component_restart", server=k.ustawienia.serwer, action=AKCJA_URUCHOM_USLUGE if nie_dziala else AKCJA_RESTART_USLUGI, target={"jednostka": jednostka},
                name="Restart komponentu", kind="usluga", area="uslugi", problem=f"e-kancelaria.app: {kontrola.get('tekst') or kontrola.get('nazwa') or klucz}",
                alarm_id=f"kontrola:{ZRODLO_KONTROLI_EKANCELARII}:{klucz}:krytyczny", cause=f"kontrola:{klucz}",
                plan=_plan(
                    _polecenie_startu(jednostka, u.get("stan") == "awaria") if nie_dziala else f"systemctl restart {jednostka}", warunki,
                    [_kontrola("ActiveState", "active", 60, 180), _kontrola(f"Kontrola „{klucz}” monitora", "ok i świeży wynik", 60, 180)], None,
                    "srednie", "restart komponentu na chwilę przerywa jego pracę" + (" i może przerwać trwające analizy" if analysis_service else ""),
                    powod_braku_cofniecia="Restart nie zmienia konfiguracji, więc nie ma czego cofać.",
                ),
            ))
    return wynik


# --- 10. strona niedostępna: usługa backendu ---------------------------------------------------------------------------------


def porty_witryny(host: str, sciezki: tuple[str, ...] | None = None) -> set[int]:
    """Lokalne porty, na które konfiguracja Caddy kieruje ruch witryny o tej nazwie (reverse_proxy do 127.0.0.1)."""
    sciezki = zarzadzanie_uslugami.SCIEZKI_CADDY if sciezki is None else sciezki
    konfiguracja = caddy_odczyt.wczytaj([Path(p) for wzor in sciezki for p in sorted(glob.glob(wzor))])
    porty: set[int] = set()

    def zbierz(dyrektywy: list[Any]) -> None:
        for d in dyrektywy:
            if d.nazwa == "reverse_proxy":
                porty.update(int(m.group(1)) for a in d.argumenty if (m := WZOR_PORTU_PROXY.fullmatch(a)))
            if d.podrzedne:
                zbierz(d.podrzedne)

    for witryna in konfiguracja.witryny:
        adresy = {re.sub(r"^https?://", "", a).split(":")[0].lower() for a in witryna.adresy}
        if host.lower() in adresy:
            zbierz(caddy_odczyt.dyrektywy_pierwszego_poziomu(witryna.dyrektywy, konfiguracja.fragmenty))
    return porty


def _jednostki_na_portach(k: Any, porty: set[int]) -> dict[int, str]:
    """Jednostka systemd procesu, który nasłuchuje na porcie (port → jednostka); porty bez nasłuchu nie występują w wyniku."""
    kod, tekst = k.uruchom(["ss", "-ltnpH"], 10.0)
    wynik: dict[int, str] = {}
    if kod != 0:
        return wynik
    for wiersz in tekst.splitlines():
        pola = wiersz.split()
        port = pola[3].rsplit(":", 1)[-1] if len(pola) >= 5 else ""
        if not port.isdigit() or int(port) not in porty:
            continue
        for pid in re.findall(r"pid=(\d+)", wiersz):
            try:
                cgroup = (k.proc / pid / "cgroup").read_text(encoding="ascii").strip().splitlines()
            except OSError:
                continue
            dopasowanie = re.search(r"/([^/]+\.service)$", cgroup[-1]) if cgroup else None
            if dopasowanie:
                wynik[int(port)] = dopasowanie.group(1)
                break
    return wynik


def _jednostka_z_portem(k: Any, kandydaci: list[str], port: int) -> str | None:
    """Jednostka z listy, która podaje port w poleceniu albo środowisku (np. PORT=9300 albo --port 9300); None, gdy żadna."""
    wzor = re.compile(rf"(?<![\d.]){port}(?!\d)")
    for nazwa in kandydaci[:20]:
        try:
            w = jednostki.odczytaj_jedna(k, nazwa, ("ExecStart", "Environment"))
        except BladZrodla:
            continue
        if wzor.search(f"{w.get('ExecStart', '')} {w.get('Environment', '')}"):
            return nazwa
    return None


@przygotowawca("site_backend_restart")
def site_backend_restart(k: Any, stan: dict[str, Any], opcje: dict[str, Any]) -> list[Propozycja]:
    """Strona z alarmu sprawdzania stron: jednostka backendu ustalona z konfiguracji Caddy (reverse_proxy na port) — restart, gdy nasłuchuje, a strona nie odpowiada, albo
    uruchomienie, gdy usługa nie działa (jednostka musi podawać port w poleceniu albo środowisku). Niczego nie robi dla Caddy ani dla stron innego serwera."""
    sekcja = _slownik(stan.get("strony"))
    cele = {c.get("id"): c for c in _lista(sekcja.get("cele"))}
    uslugi = {u.get("jednostka"): u for u in _lista(stan.get("uslugi"))}
    niedzialajace = [n for n, u in uslugi.items() if isinstance(n, str) and u.get("stan") in ("awaria", "zatrzymana") and not u.get("dodatkowa")]
    wynik: list[Propozycja] = []
    for alarm in _lista(sekcja.get("alarmy")):
        cel_strony = cele.get(alarm.get("cel"))
        if cel_strony is None or cel_strony.get("serwer") != k.ustawienia.serwer or alarm.get("poziom") not in ("krytyczny", "ostrzezenie"):
            continue
        host = str(cel_strony.get("nazwa") or "")
        porty = porty_witryny(host) if host else set()
        if not porty:
            continue
        jednostka = next(iter(_jednostki_na_portach(k, porty).values()), None)
        akcja = AKCJA_RESTART_USLUGI
        if jednostka is None:
            jednostka = next((j for port in sorted(porty) if (j := _jednostka_z_portem(k, niedzialajace, port))), None)
            akcja = AKCJA_URUCHOM_USLUGE
        u = uslugi.get(jednostka)
        if u is None or u.get("dodatkowa") or u.get("krytyczna") or u.get("typ") == "oneshot" or krytyczne.groza_uruchomienia(jednostka) is not None:
            continue
        cel = {"jednostka": jednostka}
        start = akcja == AKCJA_URUCHOM_USLUGE
        wynik.append(Propozycja(
            preparer="site_backend_restart", server=k.ustawienia.serwer, action=akcja, target=cel, name="Uruchom usługę strony" if start else "Restart usługi strony",
            kind="usluga", area="witryny", problem=f"Strona {host} nie działa; jej ruch trafia (Caddy) do usługi {jednostka}.", alarm_id=f"strony:{alarm['klucz']}:{alarm['poziom']}", cause=f"strona:{host}",
            plan=_plan(
                _polecenie_startu(jednostka, u.get("stan") == "awaria") if start else f"systemctl restart {jednostka}",
                [f"strona {host} nadal zgłasza błąd", f"Caddy kieruje ruch witryny na port {', '.join(str(p) for p in sorted(porty))}", "backend nie jest usługą krytyczną dla serwera"],
                [_kontrola("ActiveState", "active", 30, 180), _kontrola(f"Strona {host}", "dwie kolejne sondy ok (alarm znika)", 30, 180)],
                _cofniecie(AKCJA_ZATRZYMAJ_USLUGE, cel, "Zatrzymanie usługi tym samym przyciskiem.", "srednie", "zatrzymana usługa przestaje odpowiadać") if start else None,
                "niskie" if start else "srednie", "usługa strony i tak nie działa poprawnie" if start else "restart na chwilę przerywa obsługę strony",
                powod_braku_cofniecia="Restart nie zmienia konfiguracji, więc nie ma czego cofać.",
            ),
        ))
    return wynik


# --- 11. tunel i sieć prywatna ------------------------------------------------------------------------------------------------


@przygotowawca("tunnel_restart")
def tunnel_restart(k: Any, stan: dict[str, Any], opcje: dict[str, Any]) -> list[Propozycja | Decyzja]:
    """Naprawa tunelu `napraw-polaczenia` (restart interfejsu WireGuard i ponowny test połączenia), gdy jest alarm sieci tunelu (ostrzeżenie albo krytyczny), a drugi serwer
    odpowiada przez SSH (inaczej nie ma jak sprawdzić skutku). Nic nie przygotowuje dla alarmów informacyjnych (np. komputer właściciela wyłączony).

    Kontrola uprawnień przed przygotowaniem (`repair_preflight`): restart tunelu zaczyna się od `networkctl reload`, które na danaco-server kończyło się odmową polkit.
    Gdy konto usługi nie ma uprawnienia, zamiast naprawy, która nie ma szans, powstaje pozycja „Wymaga decyzji” z powodem."""
    interfejs = k.ustawienia.siec.wireguard
    if not interfejs:
        return []
    alarm = next((a for a in _alarmy(stan) if a.get("obszar") == "siec" and a.get("poziom") in ("krytyczny", "ostrzezenie")
                  and str(a.get("id", "")).split(":")[1:2] and str(a["id"]).split(":")[1].startswith(interfejs)), None)
    if alarm is None or not any(s.get("osiagalny") for s in _lista(_slownik(stan.get("siec")).get("sasiedzi"))):
        return []
    kontrola = repair_preflight.przeladowanie_sieci(k)
    if not kontrola.ok:
        return [Decyzja(
            preparer="tunnel_restart", server=k.ustawienia.serwer, problem=str(alarm.get("tekst") or f"Tunel {interfejs} nie działa poprawnie."), reason=str(kontrola.powod),
            name="Napraw tunel", kind="siec", area="polaczenia", alarm_id=alarm["id"], cause="tunel-brak-uprawnien",
        )]
    return [Propozycja(
        preparer="tunnel_restart", server=k.ustawienia.serwer, action=AKCJA_NAPRAWA_POLACZEN, target={"polaczenie": "tunel"}, name="Napraw tunel", kind="siec", area="polaczenia",
        problem=str(alarm.get("tekst") or f"Tunel {interfejs} nie działa poprawnie."), alarm_id=alarm["id"], cause=f"tunel:{alarm['poziom']}",
        plan=_plan(
            f"restart interfejsu {interfejs} (przeładowanie sieci, a gdy nie wystarczy — odtworzenie interfejsu) i ponowny test połączenia",
            ["tunel nie działa według testu połączeń", "drugi serwer odpowiada przez SSH"],
            [_kontrola("Test połączenia „tunel”", "działa (3 testy co 2 s)", 6, 60), _kontrola("Alarm sieci", "zniknął z listy alarmów", 6, 60)], None,
            "srednie", "restart tunelu na kilka sekund przerywa ruch w tunelu, także stan drugiego serwera w panelu",
            powod_braku_cofniecia="Efekt jest ponownym uruchomieniem, więc ponowna naprawa jest bezpieczna.",
        ),
    )]


# --- 12–13. kontenery ---------------------------------------------------------------------------------------------------------


def _polityka_restartu(nazwa: str) -> str | None:
    try:
        szczegoly = kontenery_akcje._inspekcja(nazwa)  # noqa: SLF001 — odczyt stanu Dockera, ten sam co przy przygotowaniu akcji
    except (BladAkcji, BladZrodla, OSError):
        return None
    return ((szczegoly.get("HostConfig") or {}).get("RestartPolicy") or {}).get("Name") or "no"


@przygotowawca("container_start")
def container_start(k: Any, stan: dict[str, Any], opcje: dict[str, Any]) -> list[Propozycja]:
    """Uruchomienie kontenera zatrzymanego z błędem (kod wyjścia nie wygląda na zwykłe zatrzymanie ani brak pamięci), którego polityka restartu go nie wznowi (`no`, `on-failure`)."""
    wynik: list[Propozycja] = []
    for c in _lista(stan.get("kontenery")):
        nazwa = c.get("nazwa")
        if not isinstance(nazwa, str) or c.get("stan") != "zatrzymany" or not kontener_z_bledem(c):
            continue
        polityka = _polityka_restartu(nazwa)
        if polityka not in ("no", "on-failure"):
            continue
        krytyczny = kontenery.krytyczny(nazwa)
        cel = {"kontener": nazwa}
        wynik.append(Propozycja(
            preparer="container_start", server=k.ustawienia.serwer, action=AKCJA_URUCHOM_KONTENER, target=cel, name="Uruchom kontener", kind="kontener", area="kontenery",
            problem=f"Kontener {nazwa} zatrzymał się z błędem (kod wyjścia {c.get('kod_wyjscia')}) i nie wstanie sam (polityka restartu: {polityka}).",
            alarm_id=f"kontener:{nazwa}:ostrzezenie", cause=f"zatrzymany:{c.get('kod_wyjscia')}",
            plan=_plan(
                f"docker start {nazwa}", ["kontener nadal jest zatrzymany", "kod wyjścia nie wskazuje na brak pamięci (OOM)", f"polityka restartu {polityka} nie uruchomi go sama"],
                [_kontrola("Stan kontenera", "działa", 60, 180), _kontrola("Zdrowie kontenera", "zdrowy (bez kontroli zdrowia: działa bez restartów przez 60 s)", 60, 180)],
                _cofniecie(AKCJA_ZATRZYMAJ_KONTENER, cel, "Zatrzymanie kontenera tym samym przyciskiem.", "srednie", "zatrzymanie przerywa pracę usługi w kontenerze"),
                _ryzyko("niskie", krytyczny), "to kontener krytyczny (baza, poczta albo serwer HTTPS)" if krytyczny else "uruchomienie kontenera, który nie działa, nie przerywa niczego innego",
            ),
        ))
    return wynik


@przygotowawca("container_unhealthy_restart")
def container_unhealthy_restart(k: Any, stan: dict[str, Any], opcje: dict[str, Any]) -> list[Propozycja]:
    """Restart kontenera, który działa, ale nie przechodzi własnej kontroli zdrowia (stan `chory`); skutek sprawdza kontrola zdrowia po restarcie."""
    wynik: list[Propozycja] = []
    for c in _lista(stan.get("kontenery")):
        nazwa = c.get("nazwa")
        if not isinstance(nazwa, str) or c.get("stan") != "dziala" or c.get("zdrowie") != "chory":
            continue
        krytyczny = kontenery.krytyczny(nazwa)
        wynik.append(Propozycja(
            preparer="container_unhealthy_restart", server=k.ustawienia.serwer, action=AKCJA_RESTART_KONTENERA, target={"kontener": nazwa}, name="Restart kontenera", kind="kontener", area="kontenery",
            problem=f"Kontener {nazwa} działa, ale nie przechodzi własnej kontroli zdrowia.", alarm_id=f"kontener:{nazwa}:ostrzezenie", cause="chory",
            plan=_plan(
                f"docker restart {nazwa}", ["kontener nadal zgłasza stan „chory”"], [_kontrola("Zdrowie kontenera", "zdrowy", 0, 120), _kontrola("Stan kontenera", "działa", 0, 120)], None,
                _ryzyko("srednie", krytyczny), "to kontener krytyczny (baza, poczta albo serwer HTTPS)" if krytyczny else "restart na chwilę przerywa pracę usługi w kontenerze",
                powod_braku_cofniecia="Restart nie zmienia konfiguracji kontenera, więc nie ma czego cofać.",
            ),
        ))
    return wynik


@przygotowawca("container_loop_stop")
def container_loop_stop(k: Any, stan: dict[str, Any], opcje: dict[str, Any]) -> list[Propozycja]:
    """Zatrzymanie kontenera w pętli restartów (stan `restartuje`): restart nie przerwie pętli, więc plan zatrzymuje kontener i pokazuje 20 ostatnich wierszy jego dziennika."""
    wynik: list[Propozycja] = []
    for c in _lista(stan.get("kontenery")):
        nazwa = c.get("nazwa")
        if not isinstance(nazwa, str) or c.get("stan") != "restartuje":
            continue
        try:
            wiersze = [w.get("tekst") for w in kontenery_akcje.odczytaj_dziennik(k, {"kontener": nazwa, "wiersze": LINIE_DZIENNIKA_KONTENERA}).get("wiersze", []) if isinstance(w, dict)]
        except (BladAkcji, BladZrodla, OSError):
            wiersze = []
        krytyczny = kontenery.krytyczny(nazwa)
        cel = {"kontener": nazwa}
        wynik.append(Propozycja(
            preparer="container_loop_stop", server=k.ustawienia.serwer, action=AKCJA_ZATRZYMAJ_KONTENER, target=cel, name="Zatrzymaj kontener", kind="kontener", area="kontenery",
            problem=f"Kontener {nazwa} raz po raz uruchamia się od nowa, bo jego program kończy pracę z błędem.", alarm_id=f"kontener:{nazwa}:krytyczny", cause="restartuje",
            plan=_plan(
                f"docker stop {nazwa}", ["kontener nadal się restartuje"], [_kontrola("Stan kontenera", "zatrzymany", 5, 60), _kontrola("Restarty kontenera", "bez ponownych startów", 5, 60)],
                _cofniecie(AKCJA_URUCHOM_KONTENER, cel, "Uruchomienie kontenera tym samym przyciskiem (przyczyna pętli musi być wcześniej usunięta).", "niskie", "kontener może znów wpaść w pętlę"),
                "wysokie" if krytyczny else "srednie", "to kontener krytyczny (baza, poczta albo serwer HTTPS)" if krytyczny else "zatrzymanie przerywa pracę usługi w kontenerze, która i tak nie działa poprawnie",
                log=[w for w in wiersze if isinstance(w, str)][-LINIE_DZIENNIKA_KONTENERA:],
            ),
        ))
    return wynik


# --- 15. pozostałości po sesjach ----------------------------------------------------------------------------------------------


@przygotowawca("orphans_end")
def orphans_end(k: Any, stan: dict[str, Any], opcje: dict[str, Any]) -> list[Propozycja]:
    """Zakończenie wszystkich pozostałości po zakończonych sesjach (procesy bez sesji, których koniec udowodniono); żywych sesji i procesów krytycznych nie obejmuje.
    Pozycja powstaje tylko wtedy, gdy co najmniej jedną grupę da się zakończyć."""
    pozostalosci = (_slownik(stan.get("procesy")).get("porzadek") or {}).get("pozostalosci") or {}
    if int(pozostalosci.get("grupy") or 0) <= 0:
        return []
    try:
        do_zakonczenia = [g for g in porzadek.szczegoly(k).get("grupy", []) if g.get("pozostalosc") and g.get("mozna_zakonczyc")]
    except (BladZrodla, OSError):
        return []
    if not do_zakonczenia:
        return []
    procesy = sum(int(g.get("procesy") or 0) for g in do_zakonczenia)
    return [Propozycja(
        preparer="orphans_end", server=k.ustawienia.serwer, action=AKCJA_POZOSTALOSCI, target={"wszystkie": True}, name="Zakończ pozostałości", kind="proces", area="procesy",
        problem=f"Po zakończonych sesjach zostały procesy: {len(do_zakonczenia)} grup, {procesy} procesów.", cause="pozostalosci",
        plan=_plan(
            f"zakończenie {procesy} procesów z {len(do_zakonczenia)} grup (SIGTERM, po 10 s SIGKILL; numer i czas startu sprawdzane jeszcze raz)",
            ["koniec sesji jest udowodniony", "żywe sesje i procesy krytyczne nie są obejmowane"],
            [_kontrola("Procesy", "wszystkie zakończone", 5, 30), _kontrola("Pozostałości po sesjach", "brak grup", 5, 30)], None, "niskie", "to procesy po zakończonej sesji i nikt na nie nie czeka",
            powod_braku_cofniecia="Zakończonych procesów nie da się wznowić.",
        ),
    )]


# --- 16–17. aktualizacje i restart serwera ----------------------------------------------------------------------------------------


@przygotowawca("security_updates_install")
def security_updates_install(k: Any, stan: dict[str, Any], opcje: dict[str, Any]) -> list[Propozycja]:
    """Instalacja poprawek bezpieczeństwa czekających dłużej niż próg alarmu (nocna instalacja ich nie wykonała); plan zawiera listę pakietów z wersjami."""
    id_alarmu = "aktualizacje:bezpieczenstwa:ostrzezenie"
    sekcja = _slownik(stan.get("aktualizacje"))
    liczba = int(_slownik(sekcja.get("liczby")).get("bezpieczenstwa") or 0)
    if _alarm_o_id(stan, id_alarmu) is None or liczba <= 0 or _slownik(sekcja.get("zadanie")).get("stan") == "trwa" or _slownik(sekcja.get("apt")).get("zajety"):
        return []
    pakiety = [p for p in _lista(sekcja.get("pakiety")) if p.get("bezpieczenstwa") and not p.get("wstrzymany")]
    return [Propozycja(
        preparer="security_updates_install", server=k.ustawienia.serwer, action=AKCJA_POPRAWKI_BEZPIECZENSTWA, target={}, name="Zainstaluj poprawki", kind="aktualizacje", area="aktualizacje",
        problem=f"Na serwerze czeka {liczba} poprawek bezpieczeństwa, a automatyczna instalacja ich nie wykonała.", alarm_id=id_alarmu, cause=f"poprawki:{liczba}",
        plan=_plan(
            "instalacja poprawek bezpieczeństwa w tle (zadanie systemd diagnostyki)", ["nie trwa żadna inna instalacja ani blokada apt"],
            [_kontrola("Zadanie instalacji", "zakończone bez błędu", 0, 3600), _kontrola("Poprawki bezpieczeństwa", "0 oczekujących", 0, 3600), _kontrola("dpkg --audit", "bez błędów", 0, 3600),
             _kontrola("Usługi aktywne przed instalacją", "nadal aktywne", 0, 3600)], None,
            "srednie", "poprawki zmieniają pakiety systemowe, a część usług może na chwilę uruchomić się ponownie sama",
            powod_braku_cofniecia="Zainstalowanych pakietów nie da się wycofać z tej strony (ręcznie: apt install pakiet=wersja).",
            packages=[f"{p.get('nazwa')} → {p.get('nowa')}" for p in pakiety[:MAKS_PAKIETOW_W_PLANIE]], packages_total=len(pakiety),
        ),
    )]


@przygotowawca("reboot_after_update")
def reboot_after_update(k: Any, stan: dict[str, Any], opcje: dict[str, Any]) -> list[Propozycja]:
    """Ponowne uruchomienie serwera, który czeka na restart po aktualizacji dłużej niż próg alarmu; plan pokazuje, co zostanie przerwane (kontenery, maszyny, sesje)."""
    id_alarmu = "aktualizacje:restart:ostrzezenie"
    sekcja = _slownik(stan.get("aktualizacje"))
    restart = _slownik(sekcja.get("restart"))
    if _alarm_o_id(stan, id_alarmu) is None or not restart.get("potrzebny") or _slownik(sekcja.get("zadanie")).get("stan") == "trwa" or _slownik(sekcja.get("apt")).get("zajety"):
        return []
    kontenery_dzialajace = sum(1 for c in _lista(stan.get("kontenery")) if c.get("stan") == "dziala")
    maszyny = sum(1 for s in _lista(_slownik(stan.get("maszyny")).get("strefy")) for m in _lista(s.get("maszyny")) if m.get("sesja") is not None)
    try:
        sesje_agentow = modul_sesji.liczba_sesji(k)
    except (BladZrodla, OSError):
        sesje_agentow = 0
    od = unix_z_iso(restart.get("od"))
    return [Propozycja(
        preparer="reboot_after_update", server=k.ustawienia.serwer, action=AKCJA_RESTART_SERWERA, target={}, name="Uruchom serwer ponownie", kind="serwer", area="aktualizacje",
        problem="Serwer czeka na ponowne uruchomienie po aktualizacji" + (f" od {czas_trwania(k.teraz_unix() - od)}." if od else "."), alarm_id=id_alarmu, cause="reboot-required",
        plan=_plan(
            "zaplanowanie ponownego uruchomienia serwera po 15 s", ["nie trwa instalacja pakietów", "żaden inny restart nie jest zaplanowany",
                                                                  f"zostaną przerwane: kontenery ({kontenery_dzialajace}), maszyny z sesją ({maszyny}), sesje agentów ({sesje_agentow})"],
            [_kontrola("Restart wykonany", "serwer wystartował po wykonaniu naprawy", 600, 1800), _kontrola("Restart po aktualizacji", "nie jest już potrzebny", 600, 1800),
             _kontrola("Usługi krytyczne", "bez nowych alarmów krytycznych", 600, 1800)], None,
            "wysokie", "przerywa pracę wszystkich usług, kontenerów, maszyn wirtualnych i sesji na tym serwerze",
            powod_braku_cofniecia="Po potwierdzeniu nie da się tego zatrzymać z tej strony (odliczanie trwa 15 sekund).",
            interrupted={"containers": kontenery_dzialajace, "machines": maszyny, "sessions": sesje_agentow},
        ),
    )]


# --- 18. podejrzana maszyna wirtualna --------------------------------------------------------------------------------------------


@przygotowawca("machine_stop")
def machine_stop(k: Any, stan: dict[str, Any], opcje: dict[str, Any]) -> list[Propozycja]:
    """Zatrzymanie maszyny wirtualnej podejrzanej o zawieszenie (alarm maszyny); wyniki pracy z maszyny przepadają, więc plan przypomina o ich pobraniu."""
    wynik: list[Propozycja] = []
    maszyny = {(s.get("strefa"), m.get("gniazdo")): m for s in _lista(_slownik(stan.get("maszyny")).get("strefy")) for m in _lista(s.get("maszyny"))}
    for alarm in _alarmy(stan):
        cel = alarm.get("cel")
        if alarm.get("obszar") != "maszyna" or not isinstance(cel, dict) or set(cel) != {"strefa", "gniazdo"}:
            continue
        m = maszyny.get((cel["strefa"], cel["gniazdo"]))
        if m is None or not m.get("podejrzenie_zawieszenia") or AKCJA_ZATRZYMAJ_MASZYNE not in (m.get("akcje") or []):
            continue
        pobranie = "wyniki pracy możesz jeszcze pobrać z karty maszyny (przycisk „Pobierz wyniki”)" if m.get("mozna_pobrac_wyniki") else "wyniki może pobrać tylko właściciel sesji maszyny"
        wynik.append(Propozycja(
            preparer="machine_stop", server=k.ustawienia.serwer, action=AKCJA_ZATRZYMAJ_MASZYNE, target={"strefa": cel["strefa"], "gniazdo": cel["gniazdo"]}, name="Zatrzymaj maszynę",
            kind="maszyna", area="maszyny", problem=f"Maszyna {cel['strefa']} (gniazdo {cel['gniazdo']}): {m.get('powod_podejrzenia') or 'wygląda na zawieszoną'}", alarm_id=alarm["id"], cause="zawieszona",
            plan=_plan(
                f"zakończenie sesji maszyny {cel['strefa']} w gnieździe {cel['gniazdo']} i jej wyłączenie", ["maszyna nadal jest podejrzana o zawieszenie", pobranie],
                [_kontrola("Gniazdo maszyny", "wolne, sesja zakończona", 5, 60)],
                _cofniecie(AKCJA_URUCHOM_MASZYNE, {"strefa": cel["strefa"]}, "Uruchomienie czystej maszyny w tej strefie (zawartość zatrzymanej maszyny nie wraca).", "srednie", "maszyna zajmie zasoby serwera i gniazdo"),
                "niskie", "maszyna wygląda na zawieszoną albo porzuconą, a maszyny są jednorazowe",
            ),
        ))
    return wynik


# --- 22. timer zadania nie działa -----------------------------------------------------------------------------------------------


@przygotowawca("timer_enable")
def timer_enable(k: Any, stan: dict[str, Any], opcje: dict[str, Any]) -> list[Propozycja]:
    """Ponowne włączenie timera zadania, który przestał działać (stan `failed`), gdy zmiana jest możliwa z tej strony (zadanie nie jest wbudowane ani tymczasowe)."""
    wynik: list[Propozycja] = []
    for z in zadania.zadania_z_stanu(stan.get("zadania")):
        timer = z.get("zadanie")
        if not isinstance(timer, str) or not z.get("timer_awaria") or not z.get("zmiana_mozliwa") or z.get("przejsciowe") or z.get("wlaczone"):
            continue
        cel = {"jednostka": timer}
        wynik.append(Propozycja(
            preparer="timer_enable", server=k.ustawienia.serwer, action=AKCJA_WLACZ_ZADANIE, target=cel, name="Włącz zadanie", kind="zadanie", area="zadania",
            problem=f"Timer zadania {zadania.nazwa_do_pokazania(timer)} przestał działać, więc zadanie nie uruchamia się samo.", alarm_id=f"zadanie:{timer}:timer:ostrzezenie", cause="timer-failed",
            plan=_plan(
                f"systemctl enable --now {timer}", ["timer jest w stanie failed", "zmiana jest możliwa z tej strony"],
                [_kontrola("Timer zadania", "włączony i działa", 0, 30), _kontrola("Następne uruchomienie", "ustalone", 0, 30)],
                _cofniecie(AKCJA_WYLACZ_ZADANIE, cel, "Wyłączenie zadania tym samym przyciskiem.", "srednie", "to, co zadanie robiło automatycznie, przestanie się wykonywać"),
                "niskie", "zadanie wróci do swojego zwykłego rytmu",
            ),
        ))
    return wynik


# Przygotowawcy nowych akcji (Veeam, sprzątanie dysku, zombie, ograniczenie zapisu, pamięć, wdrożenie konfiguracji, Caddy, procesy, dostęp) rejestrują się w tym samym rejestrze
# `PRZYGOTOWAWCY`; import na końcu, bo moduł korzysta z definicji powyżej.
from . import repair_preparers_new_actions  # noqa: E402, F401
