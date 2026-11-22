# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Zadania zaplanowane (timery systemd): harmonogram, ostatni i następny przebieg, wynik, zaległość i reguły ochrony.

Dla każdego timera systemowego (timerów użytkowników nie ma) stan łączy dane timera z danymi usługi, którą on uruchamia:
wynik ostatniego przebiegu (`Result`, kod wyjścia, czasy), to, czy usługa pracuje teraz, i to, czy timer się spóźnia
(włączony, a od ponad dwóch swoich okresów nie uruchomił zadania). Zbieracz tylko czyta; zmiany robi `akcje_zadan`,
a historię przebiegów i dziennik pokazuje `zadania_szczegoly`.
"""

import json
import re
import signal
from typing import Any

from . import schedule as harmonogram, critical as krytyczne
from .units import nazwa_jednostki_poprawna, odczytaj_wlasciwosci
from .context import BladPolecenia, Kontekst, bezpiecznie, czas_trwania, iso, unix_z_iso
from .services import opis_wyniku

WLASCIWOSCI_TIMERA = (
    "Id", "Description", "LoadState", "ActiveState", "SubState", "UnitFileState", "FragmentPath", "Unit", "TimersCalendar",
    "TimersMonotonic", "NextElapseUSecRealtime", "LastTriggerUSec", "ActiveEnterTimestamp", "RandomizedDelayUSec", "AccuracyUSec",
)
WLASCIWOSCI_USLUGI = (
    "Id", "Description", "LoadState", "ActiveState", "SubState", "Result", "Type", "RemainAfterExit", "ExecMainCode", "ExecMainStatus",
    "ExecMainStartTimestamp", "ExecMainExitTimestamp", "InactiveExitTimestamp", "InactiveEnterTimestamp", "FragmentPath",
)
WZOR_KOPII = re.compile(r"kopia|backup", re.IGNORECASE)
# Kopia bazy pakietów dpkg (zadanie systemu Ubuntu) nie jest kopią danych właściciela, więc jej błąd nie jest alarmem krytycznym.
ZADANIA_Z_NAZWA_KOPII_BEZ_DANYCH = ("dpkg-db-backup.timer",)
STANY_TIMERA_ZMIENNE = ("enabled", "disabled", "enabled-runtime")
STANY_PRACY = ("activating", "reloading", "deactivating")
KOD_ZAKONCZENIA_WYJSCIE = "1"
KODY_ZAKONCZENIA_SYGNAL = ("2", "3")
# Poniżej tylu okresów od ostatniego uruchomienia zadanie nie jest uznawane za spóźnione (wymóg: dłużej niż 2×).
MNOZNIK_ZALEGLOSCI = 2.0
MIN_ZAPAS_ZALEGLOSCI_S = 120.0
LIMIT_POLECENIA_S = 20.0
GRUPA_DANACO = "danaco"
GRUPA_SYSTEMOWE = "systemowe"
KATALOGI_WLASNYCH_JEDNOSTEK = ("/etc/systemd/system/", "/run/systemd/transient/", "/run/systemd/system/")
NAZWY_SYGNALOW = {numer.value: numer.name for numer in signal.Signals}


def zadanie_kopii(nazwa: str) -> bool:
    """Reguła alarmu krytycznego: nazwa zadania zawiera „kopia” albo „backup” (bez względu na wielkość liter), poza zadaniami systemu."""
    return nazwa not in ZADANIA_Z_NAZWA_KOPII_BEZ_DANYCH and WZOR_KOPII.search(nazwa) is not None


def zadanie_krytyczne(timer: str) -> bool:
    """Zadanie, którego brak po cichu pogarsza bezpieczeństwo albo grozi utratą danych (kosz, kopie, certyfikaty, system, kontrole): wyłączenie
    dostaje w oknie potwierdzenia opis skutku, ale nie jest zablokowane."""
    return krytyczne.zadanie(timer)


def uruchomienie_grozne(timer: str, usluga: str | None) -> bool:
    """Zadanie, którego uruchomienie ma skutki poza samym zadaniem (ponowne uruchomienie albo wyłączenie serwera)."""
    return krytyczne.zadanie_grozne_przy_uruchomieniu(timer, usluga)


def nazwa_timera_poprawna(nazwa: Any) -> bool:
    return nazwa_jednostki_poprawna(nazwa, "timer")


def nazwa_uslugi_poprawna(nazwa: Any) -> bool:
    return nazwa_jednostki_poprawna(nazwa, "service")


def _json_z_polecenia(k: Kontekst, argumenty: list[str]) -> list[dict[str, Any]]:
    kod, tekst = k.uruchom(argumenty, LIMIT_POLECENIA_S)
    if kod != 0:
        raise BladPolecenia(f"Polecenie systemctl {argumenty[1]} zakończyło się błędem.")
    dane = json.loads(tekst) if tekst.strip() else []
    return [x for x in dane if isinstance(x, dict)]


def nazwy_timerow(k: Kontekst) -> list[str]:
    """Timery załadowane (także nieaktywne i nieudane) oraz zainstalowane, ale wyłączone — te ostatnie znikają z pamięci systemd po `disable`.

    Pliki jednostek wybiera wzorzec „*.timer”, a nie `--type=timer`: z typem systemd przegląda wszystkie pliki jednostek
    (ok. 0,4 s pracy procesu 1 na każdą próbkę co 10 s), ze wzorcem — tylko pasujące (ok. 15 razy mniej).
    """
    nazwy = {j["unit"] for j in _json_z_polecenia(k, ["systemctl", "list-units", "--type=timer", "--all", "--output=json", "--no-pager"])
             if isinstance(j.get("unit"), str) and j.get("load") == "loaded"}
    pliki = _json_z_polecenia(k, ["systemctl", "list-unit-files", "--output=json", "--no-pager", "*.timer"])
    nazwy |= {p["unit_file"] for p in pliki if isinstance(p.get("unit_file"), str) and "@." not in p["unit_file"]
              and p.get("state") in STANY_TIMERA_ZMIENNE}
    return sorted(n for n in nazwy if nazwa_timera_poprawna(n))


def _nastepne_z_list_timers(k: Kontekst) -> dict[str, float]:
    """Następne uruchomienie liczone przez systemd także dla timerów monotonicznych (z samego `show` da się je odczytać tylko dla kalendarzowych)."""
    try:
        wpisy = _json_z_polecenia(k, ["systemctl", "list-timers", "--all", "--output=json", "--no-pager"])
    except (BladPolecenia, ValueError):
        return {}
    return {w["unit"]: w["next"] / 1e6 for w in wpisy if isinstance(w.get("unit"), str) and isinstance(w.get("next"), (int, float)) and w["next"] > 0}


def _unix(wartosc: str | None) -> float | None:
    """Znacznik czasu z `systemctl show --timestamp=unix` („@1791344700”); None dla pustego i zera."""
    if wartosc and wartosc.startswith("@") and wartosc[1:].isdigit() and int(wartosc[1:]) > 0:
        return float(wartosc[1:])
    return None


def _sekundy(wartosc: str | None) -> float:
    if not wartosc or wartosc in ("0", "infinity"):
        return 0.0
    try:
        return harmonogram.sekundy_z_tekstu(wartosc)
    except ValueError:
        return 0.0


def opis_bledu(wynik: str | None, kod_wyjscia: int | None, sygnal: int | None, rodzaj_jednostki: str = "zadania") -> str:
    """Co poszło nie tak, prostym językiem: „program zadania zakończył pracę z błędem (kod wyjścia 1)”."""
    podstawa = opis_wyniku(wynik, rodzaj_jednostki)
    if kod_wyjscia not in (None, 0):
        return f"{podstawa} (kod wyjścia {kod_wyjscia})"
    if sygnal is not None:
        return f"{podstawa} (sygnał {sygnal}{f', {NAZWY_SYGNALOW[sygnal]}' if sygnal in NAZWY_SYGNALOW else ''})"
    return podstawa


def _przebieg(u: dict[str, str] | None) -> dict[str, Any]:
    """Ostatni przebieg usługi: czasy, wynik, kod wyjścia; pusty, gdy od startu systemu usługa się jeszcze nie uruchamiała."""
    brak = {"wynik": "brak", "wynik_systemd": None, "kod_wyjscia": None, "sygnal": None, "uruchomiono": None, "zakonczono": None,
            "czas_trwania_s": None, "dziala_teraz": False, "komunikat": None}
    if u is None or u.get("LoadState") != "loaded":
        return brak
    aktywny, pod_stan = u.get("ActiveState", ""), u.get("SubState", "")
    pracuje = aktywny in STANY_PRACY or (aktywny == "active" and pod_stan != "exited")
    start = _unix(u.get("InactiveExitTimestamp")) or _unix(u.get("ExecMainStartTimestamp"))
    koniec = next((c for c in (_unix(u.get("InactiveEnterTimestamp")), _unix(u.get("ExecMainExitTimestamp")))
                   if c is not None and start is not None and c >= start), None)
    if pracuje:
        return {**brak, "wynik": "trwa", "uruchomiono": iso(start), "dziala_teraz": True}
    kod_zakonczenia, status = u.get("ExecMainCode", ""), u.get("ExecMainStatus", "")
    kod_wyjscia = int(status) if status.isdigit() and kod_zakonczenia == KOD_ZAKONCZENIA_WYJSCIE else None
    sygnal = int(status) if status.isdigit() and kod_zakonczenia in KODY_ZAKONCZENIA_SYGNAL else None
    wynik_systemd = u.get("Result") or None
    # „exec-condition”: ExecCondition= zwróciło kod 1–254, więc systemd świadomie pominął uruchomienie (jednostka jest nieaktywna, nie „failed”).
    nieudane = aktywny == "failed" or (wynik_systemd not in (None, "success", "exec-condition"))
    if start is None:
        return {**brak, "wynik": "blad" if nieudane else "brak", "wynik_systemd": wynik_systemd if nieudane else None,
                "komunikat": opis_bledu(wynik_systemd, kod_wyjscia, sygnal) if nieudane else None}
    return {
        "wynik": "blad" if nieudane else "sukces", "wynik_systemd": wynik_systemd, "kod_wyjscia": kod_wyjscia if nieudane else None,
        "sygnal": sygnal if nieudane else None, "uruchomiono": iso(start), "zakonczono": iso(koniec),
        "czas_trwania_s": round(koniec - start, 3) if koniec is not None else None, "dziala_teraz": False,
        "komunikat": opis_bledu(wynik_systemd, kod_wyjscia, sygnal) if nieudane else None,
    }


def _grupa(nazwa: str, sciezka: str) -> str:
    return GRUPA_DANACO if nazwa.startswith("danaco-") or sciezka.startswith(KATALOGI_WLASNYCH_JEDNOSTEK) else GRUPA_SYSTEMOWE


def _zalegle(aktywny: bool, dziala_teraz: bool, okres: float | None, odniesienie: float | None, teraz: float, zapas: float) -> bool:
    if not aktywny or dziala_teraz or okres is None or odniesienie is None:
        return False
    return teraz - odniesienie > MNOZNIK_ZALEGLOSCI * okres + zapas


def _zadanie(k: Kontekst, t: dict[str, str], u: dict[str, str] | None, nastepne: dict[str, float], strefa: str) -> dict[str, Any]:
    nazwa = t["Id"]
    teraz = k.teraz_unix()
    kalendarze = harmonogram.kalendarze_z_show(t.get("TimersCalendar", ""))
    monotoniczne = harmonogram.monotoniczne_z_show(t.get("TimersMonotonic", ""))
    ostatni_timer = _unix(t.get("LastTriggerUSec"))
    nastepne_uruchomienie = nastepne.get(nazwa) or _unix(t.get("NextElapseUSecRealtime"))
    aktywny = t.get("ActiveState") == "active"
    stan_pliku = t.get("UnitFileState", "")
    usluga = t.get("Unit") if nazwa_uslugi_poprawna(t.get("Unit", "")) else None
    przebieg = _przebieg(u if usluga else None)
    okres = harmonogram.okres_s(kalendarze, monotoniczne)
    zapas = max(MIN_ZAPAS_ZALEGLOSCI_S, _sekundy(t.get("RandomizedDelayUSec")) + _sekundy(t.get("AccuracyUSec")))
    # Usługę zadania uruchamia czasem coś innego niż timer (jednostka `.path`, ręczny start): `LastTriggerUSec` timera stoi wtedy w miejscu, a zadanie
    # działało, więc za odniesienie służy też ostatni start usługi (inaczej zadanie o okresie 1 h dostawało alarm zaległości mimo świeżego przebiegu).
    odniesienie = max((x for x in (ostatni_timer, _unix(t.get("ActiveEnterTimestamp")), unix_z_iso(przebieg["uruchomiono"])) if x is not None), default=None)
    zalegle = _zalegle(aktywny, przebieg["dziala_teraz"], okres, odniesienie, teraz, zapas)
    ostatnie = przebieg["uruchomiono"] or iso(ostatni_timer)
    opis = (u or {}).get("Description") if u and u.get("LoadState") == "loaded" and (u or {}).get("Description") else t.get("Description")
    return {
        "zadanie": nazwa,
        "usluga": usluga,
        "opis": opis or None,
        "grupa": _grupa(nazwa, t.get("FragmentPath", "")),
        "sciezka_timera": t.get("FragmentPath") if t.get("FragmentPath", "").startswith("/") else None,
        "sciezka_uslugi": u.get("FragmentPath") if u and u.get("FragmentPath", "").startswith("/") else None,
        "harmonogram": harmonogram.opisz(kalendarze, monotoniczne, strefa, nastepne_uruchomienie or teraz),
        "okres_s": okres,
        "wlaczone": aktywny,
        "timer_awaria": t.get("ActiveState") == "failed",
        "autostart": stan_pliku in ("enabled", "enabled-runtime") if stan_pliku else None,
        "zmiana_mozliwa": stan_pliku in STANY_TIMERA_ZMIENNE,
        "krytyczne": zadanie_krytyczne(nazwa),
        "uruchomienie_grozne": uruchomienie_grozne(nazwa, usluga),
        "uruchom_mozliwe": usluga is not None and u is not None and u.get("LoadState") == "loaded" and not przebieg["dziala_teraz"],
        "dziala_teraz": przebieg["dziala_teraz"],
        "ostatnie": ostatnie,
        "nastepne": iso(nastepne_uruchomienie) if aktywny else None,
        "wynik": przebieg["wynik"],
        "wynik_systemd": przebieg["wynik_systemd"],
        "kod_wyjscia": przebieg["kod_wyjscia"],
        "sygnal": przebieg["sygnal"],
        "komunikat": przebieg["komunikat"],
        "uruchomiono": przebieg["uruchomiono"],
        "zakonczono": przebieg["zakonczono"],
        "czas_trwania_s": przebieg["czas_trwania_s"],
        "zalegle": zalegle,
        "zalegle_od": iso(odniesienie) if zalegle else None,
        "kopia": zadanie_kopii(nazwa),
        "przejsciowe": stan_pliku == "transient",
    }


def _kolejnosc(z: dict[str, Any]) -> tuple[int, int, int, str]:
    return (0 if z["wynik"] == "blad" and z["wlaczone"] else 1, 0 if z["zalegle"] else 1, 0 if z["grupa"] == GRUPA_DANACO else 1, z["zadanie"])


def jedno(k: Kontekst, timer: str, strefa_serwera: str | None = None) -> dict[str, Any] | None:
    """Aktualny stan jednego zadania (te same pola co na liście) albo None, gdy takiego timera nie ma na serwerze."""
    if not nazwa_timera_poprawna(timer):
        return None
    t = odczytaj_wlasciwosci(k, [timer], WLASCIWOSCI_TIMERA).get(timer)
    if t is None or t.get("LoadState") != "loaded":
        return None
    usluga = t.get("Unit", "")
    u = odczytaj_wlasciwosci(k, [usluga], WLASCIWOSCI_USLUGI).get(usluga) if nazwa_uslugi_poprawna(usluga) else None
    return _zadanie(k, t, u, _nastepne_z_list_timers(k), strefa_serwera or harmonogram.strefa_serwera_z_plikow())


def zbierz(k: Kontekst, strefa_serwera: str | None = None) -> dict[str, Any]:
    """Sekcja stanu `zadania`: lista zadań z licznikami; przy błędzie odczytu sekcja „niedostępne”."""
    def odczyt() -> dict[str, Any]:
        strefa = strefa_serwera or harmonogram.strefa_serwera_z_plikow()
        nazwy = nazwy_timerow(k)
        timery = odczytaj_wlasciwosci(k, nazwy, WLASCIWOSCI_TIMERA)
        uslugi = sorted({t["Unit"] for t in timery.values() if nazwa_uslugi_poprawna(t.get("Unit", ""))})
        stany_uslug = odczytaj_wlasciwosci(k, uslugi, WLASCIWOSCI_USLUGI)
        nastepne = _nastepne_z_list_timers(k)
        lista = [
            _zadanie(k, t, stany_uslug.get(t.get("Unit", "")), nastepne, strefa)
            for nazwa in nazwy if (t := timery.get(nazwa)) is not None and t.get("LoadState") == "loaded"
        ]
        lista.sort(key=_kolejnosc)
        return {
            "dostepne": True, "lista": lista, "zmierzono": iso(k.teraz_unix()),
            "z_bledem": sum(1 for z in lista if z["wynik"] == "blad" and z["wlaczone"]),
            "zalegle": sum(1 for z in lista if z["zalegle"]),
        }

    return bezpiecznie("zadania", "Nie udało się odczytać zadań zaplanowanych (timerów systemd).", odczyt, z_lista=True)


def zadania_z_stanu(sekcja: Any) -> list[dict[str, Any]]:
    if isinstance(sekcja, dict) and sekcja.get("dostepne") is not False and isinstance(sekcja.get("lista"), list):
        return [z for z in sekcja["lista"] if isinstance(z, dict) and isinstance(z.get("zadanie"), str)]
    return []


def uslugi_zadan(sekcja: Any) -> set[str]:
    """Usługi uruchamiane przez timery: awarię takiej usługi opisuje alarm zadania, więc alarm usługi byłby jego powtórzeniem."""
    return {z["usluga"] for z in zadania_z_stanu(sekcja) if isinstance(z.get("usluga"), str)}


def nazwa_do_pokazania(timer: str) -> str:
    return timer.removesuffix(".timer")


def tekst_alarmu_bledu(z: dict[str, Any], teraz_unix: float) -> str:
    kiedy = z.get("zakonczono") or z.get("uruchomiono")
    wiek = ""
    if kiedy:
        sekundy = unix_z_iso(kiedy)
        wiek = f" {czas_trwania(max(teraz_unix - sekundy, 0))} temu" if sekundy is not None else ""
    przyczyna = z.get("komunikat") or "zadanie zakończyło się błędem"
    cel = "Kopia zapasowa nie została wykonana. " if z.get("kopia") else ""
    return f"{cel}Zadanie {nazwa_do_pokazania(z['zadanie'])} zakończyło się błędem{wiek}: {przyczyna}."


def tekst_alarmu_zaleglosci(z: dict[str, Any], teraz_unix: float) -> str:
    od = unix_z_iso(z.get("zalegle_od"))
    wiek = f" od {czas_trwania(max(teraz_unix - od, 0))}" if od is not None else ""
    return f"Zadanie {nazwa_do_pokazania(z['zadanie'])} nie uruchomiło się{wiek}, choć powinno działać {z.get('harmonogram') or 'według harmonogramu'}."
