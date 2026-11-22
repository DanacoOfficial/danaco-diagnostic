# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Akcje na zadaniach zaplanowanych: „Uruchom teraz”, „Włącz” i „Wyłącz” timer.

Moduł nie zna okna potwierdzenia ani dziennika akcji — robi to `akcje`, które wywołuje `waliduj_cel`, `przygotuj` (opis dla
okna) i `wykonaj`. Uruchomienie idzie przez `systemctl start --no-block`, więc zadanie działa pod nadzorem systemd, niezależnie
od tej usługi i sesji; wynik czytany jest przez chwilę, a dłuższe zadanie kończy się już bez czekania (wynik pokazuje strona).
Włączenie i wyłączenie zapisuje dowiązania w /etc/systemd, czego sandbox usługi (ProtectSystem=full) nie pozwala, więc
`systemctl enable/disable` idzie przez `systemd-run` poza sandboxem.
"""

import time
from typing import Any

from . import units as jednostki, critical as krytyczne, tasks as zadania
from .context import Kontekst, czas_lokalny, czas_trwania, unix_z_iso
from .authentication import BladAkcji

URUCHOM_TERAZ = "uruchom-zadanie-teraz"
WLACZ = "wlacz-zadanie"
WYLACZ = "wylacz-zadanie"
AKCJE_ZADAN = (URUCHOM_TERAZ, WLACZ, WYLACZ)
POLECENIE_POZA_SANDBOX = ("systemd-run", "--quiet", "--pipe", "--wait", "--collect", "--service-type=exec")
# Tyle czeka na wynik krótkiego zadania; dłuższe zostaje w tle, a strona pokaże jego wynik po zakończeniu.
LIMIT_OCZEKIWANIA_NA_WYNIK_S = 6.0
ODSTEP_SPRAWDZANIA_S = 0.5
LIMIT_POLECENIA_S = 30.0
# Wątek weryfikacji czeka na koniec zadania najwyżej tyle (audyt napraw 5.3: termin 15 min), sprawdzając co kilka sekund.
LIMIT_WERYFIKACJI_ZADANIA_S = 900.0
ODSTEP_KONCA_ZADANIA_S = 5.0
SKUTEK_WYLACZENIA_KRYTYCZNEGO = (
    "To zadanie pilnuje czegoś ważnego dla serwera (kosz, kopie zapasowe, certyfikaty, aktualizacje, rotacja dzienników, kontrole): "
    "po wyłączeniu jego brak będzie po cichu pogarszał bezpieczeństwo albo groził utratą danych, a nic tego nie zasygnalizuje."
)
SKUTEK_GROZNEGO_URUCHOMIENIA = (
    "To zadanie uruchamia ponownie albo wyłącza serwer (albo usługę tej strony): wszystkie połączenia, także z tą stroną, zostaną przerwane."
)
ETYKIETY_WYNIKU = {"sukces": "zakończone bez błędu", "blad": "zakończone błędem", "trwa": "trwa", "brak": "brak danych od startu serwera"}


def _zle_zadanie(opis: str) -> BladAkcji:
    return BladAkcji("zle-zadanie", opis)


def waliduj_cel(cel: Any) -> dict[str, Any]:
    """Cel akcji to nazwa timera; klucz nazywa się „jednostka”, jak przy usługach, żeby historia napraw pokazywała go bez zmian."""
    if not isinstance(cel, dict) or set(cel) != {"jednostka"}:
        raise _zle_zadanie("Zadanie trzeba wskazać nazwą timera (jednostka).")
    if not zadania.nazwa_timera_poprawna(cel["jednostka"]):
        raise _zle_zadanie("Nazwa zadania jest niepoprawna.")
    return {"jednostka": cel["jednostka"]}


def _nie_ma_zadania(timer: str) -> BladAkcji:
    return BladAkcji("cel-niedozwolony", f"Zadania {timer} nie ma na tym serwerze.")


def _aktualne(k: Kontekst, timer: str) -> dict[str, Any]:
    zadanie = zadania.jedno(k, timer)
    if zadanie is None:
        raise _nie_ma_zadania(timer)
    return zadanie


def _kiedy(iso_czas: str | None) -> str | None:
    return czas_lokalny(unix_z_iso(iso_czas), "%Y-%m-%d %H:%M")


def _szczegoly(z: dict[str, Any]) -> list[tuple[str, str]]:
    wynik = ETYKIETY_WYNIKU.get(z["wynik"], z["wynik"])
    if z["wynik"] == "blad" and z.get("komunikat"):
        wynik = f"{wynik}: {z['komunikat']}"
    szczegoly = [("Zadanie", zadania.nazwa_do_pokazania(z["zadanie"])), ("Opis", z.get("opis") or "brak"), ("Harmonogram", z["harmonogram"]),
                 ("Ostatnie uruchomienie", f"{_kiedy(z['ostatnie'])} — {wynik}" if z.get("ostatnie") else wynik)]
    if z.get("nastepne"):
        szczegoly.append(("Następne uruchomienie", _kiedy(z["nastepne"]) or ""))
    return szczegoly


def _dane_przygotowania(opis: str, ostrzezenia: list[str], ryzyko: str, ryzyko_powod: str, odwracalne: str, cofniecie: str,
                        szczegoly: list[tuple[str, str]], krytyczne_skutek: str | None = None) -> dict[str, Any]:
    return {"opis": opis, "ostrzezenia": ostrzezenia, "ryzyko": ryzyko, "ryzyko_powod": ryzyko_powod, "odwracalne": odwracalne,
            "cofniecie": cofniecie, "szczegoly": szczegoly, "krytyczne": krytyczne_skutek}


def _sprawdz_uruchomienie(z: dict[str, Any]) -> None:
    nazwa = zadania.nazwa_do_pokazania(z["zadanie"])
    if z["dziala_teraz"]:
        raise BladAkcji("cel-niedozwolony", f"Zadanie {nazwa} właśnie trwa. Poczekaj na jego koniec.")
    if not z["uruchom_mozliwe"]:
        raise BladAkcji("cel-niedozwolony", f"Zadanie {nazwa} nie ma usługi, którą można uruchomić.")


def _sprawdz_zmiane(z: dict[str, Any]) -> None:
    if z.get("przejsciowe"):
        raise BladAkcji("cel-niedozwolony", "To zadanie tymczasowe (utworzone jednorazowo) — nie ma pliku, który można włączyć albo wyłączyć.")
    if not z["zmiana_mozliwa"]:
        raise BladAkcji("cel-niedozwolony", "Tego zadania nie można włączyć ani wyłączyć z tej strony: jest wbudowane w system albo zablokowane.")


def przygotuj(k: Kontekst, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    z = _aktualne(k, cel["jednostka"])
    nazwa = zadania.nazwa_do_pokazania(z["zadanie"])
    if akcja == URUCHOM_TERAZ:
        _sprawdz_uruchomienie(z)
        ostrzezenia = [
            "Zadanie ruszy od razu, poza harmonogramem, i będzie działać pod nadzorem systemu — także gdy zamkniesz tę stronę.",
            "Ta strona poczeka kilka sekund na wynik krótkiego zadania; dłuższe zostanie w tle, a jego wynik pojawi się na stronie zadania po zakończeniu.",
        ]
        if z["kopia"]:
            ostrzezenia.append("To kopia zapasowa: obciąży dysk i może potrwać dłużej niż zwykle.")
        if "kosz" in z["zadanie"]:
            ostrzezenia.append("Zadanie usuwa na stałe wpisy z kosza, które leżą w nim dłużej niż doba.")
        srednie = z["kopia"] or "kosz" in z["zadanie"]
        if z["uruchomienie_grozne"]:
            ostrzezenia.insert(0, krytyczne.ostrzezenie(SKUTEK_GROZNEGO_URUCHOMIENIA))
            return _dane_przygotowania(
                f"Uruchomić teraz zadanie {nazwa}?", ostrzezenia, "wysokie", SKUTEK_GROZNEGO_URUCHOMIENIA,
                "nie", "Uruchomionego zadania nie da się zatrzymać z tej strony, a jego skutków nie cofa żaden przycisk. Harmonogram się nie zmienia.",
                _szczegoly(z), SKUTEK_GROZNEGO_URUCHOMIENIA,
            )
        return _dane_przygotowania(
            f"Uruchomić teraz zadanie {nazwa}?", ostrzezenia, "srednie" if srednie else "niskie",
            "zadanie obciąża serwer albo usuwa dane." if srednie else "zadanie robi to samo, co i tak robi według harmonogramu.",
            "nie", "Uruchomionego zadania nie da się zatrzymać z tej strony, a jego skutków nie cofa żaden przycisk. Harmonogram się nie zmienia.",
            _szczegoly(z),
        )
    _sprawdz_zmiane(z)
    if akcja == WLACZ:
        if z["wlaczone"]:
            raise BladAkcji("cel-niedozwolony", f"Zadanie {nazwa} jest już włączone.")
        return _dane_przygotowania(
            f"Włączyć zadanie {nazwa}?",
            ["Zadanie zacznie uruchamiać się według harmonogramu i będzie włączane razem z serwerem."],
            "niskie", "zadanie wróci do swojego zwykłego rytmu.", "tak", "Możesz je w każdej chwili wyłączyć tym samym przyciskiem.", _szczegoly(z),
        )
    if not z["wlaczone"] and not z["autostart"]:
        raise BladAkcji("cel-niedozwolony", f"Zadanie {nazwa} jest już wyłączone.")
    ostrzezenia = [
        "Zadanie przestanie uruchamiać się samo, także po ponownym starcie serwera, dopóki go nie włączysz.",
        "Przebieg, który właśnie trwa, dokończy się normalnie.",
    ]
    ryzyko, powod = "srednie", "to, co zadanie robiło automatycznie, przestanie się wykonywać."
    if z["krytyczne"]:
        ostrzezenia.insert(0, krytyczne.ostrzezenie(SKUTEK_WYLACZENIA_KRYTYCZNEGO))
        ryzyko, powod = "wysokie", SKUTEK_WYLACZENIA_KRYTYCZNEGO
    return _dane_przygotowania(
        f"Wyłączyć zadanie {nazwa}?", ostrzezenia, ryzyko, powod, "tak",
        "Zadanie można włączyć z powrotem na jego stronie; nie traci ustawień ani historii.", _szczegoly(z),
        SKUTEK_WYLACZENIA_KRYTYCZNEGO if z["krytyczne"] else None,
    )


def _ruszylo(przed: dict[str, str], w: dict[str, str]) -> bool:
    return w.get("InactiveExitTimestamp", "") != przed.get("InactiveExitTimestamp", "") or w.get("ActiveState") in zadania.STANY_PRACY


def _pracuje(w: dict[str, str]) -> bool:
    return w.get("ActiveState") in zadania.STANY_PRACY or (w.get("ActiveState") == "active" and w.get("SubState") != "exited")


def _uruchom(k: Kontekst, cel: dict[str, Any]) -> dict[str, Any]:
    z = _aktualne(k, cel["jednostka"])
    _sprawdz_uruchomienie(z)
    usluga = z["usluga"]
    nazwa = zadania.nazwa_do_pokazania(z["zadanie"])
    przed = jednostki.odczytaj_jedna(k, usluga, zadania.WLASCIWOSCI_USLUGI)
    # Usługa jednorazowa z RemainAfterExit stoi w stanie „active (exited)” i zwykłe `start` niczego by nie zrobiło.
    polecenie = "restart" if przed.get("ActiveState") == "active" and przed.get("SubState") == "exited" else "start"
    kod, _ = k.uruchom(["systemctl", polecenie, "--no-block", usluga], 15.0)
    if kod != 0:
        raise BladAkcji("blad-wykonania", f"Nie udało się zlecić systemowi uruchomienia zadania {nazwa}.")
    biezacy = jednostki.poczekaj_na_stan(
        k, usluga, zadania.WLASCIWOSCI_USLUGI, lambda w: _ruszylo(przed, w) and not _pracuje(w),
        LIMIT_OCZEKIWANIA_NA_WYNIK_S, ODSTEP_SPRAWDZANIA_S, time.sleep,
    )
    if not _ruszylo(przed, biezacy):
        raise BladAkcji("blad-wykonania", f"System nie uruchomił zadania {nazwa} (możliwy niespełniony warunek uruchomienia). Sprawdź jego dziennik.")
    if _pracuje(biezacy):
        # Wynik końcowy ustala osobny wątek (`poczekaj_na_koniec`, wołany przez `akcje`): żądanie nie czeka na koniec długiego zadania.
        return {"komunikat": f"Zadanie {nazwa} zostało uruchomione i trwa. Jego wynik pojawi się na stronie zadania po zakończeniu, a diagnostyka zapisze go w historii napraw.",
                "szczegoly": {"jednostka": usluga, "stan": "activating", "zadanie": z["zadanie"]}, "weryfikacja": "odroczona"}
    wynik = zadania.jedno(k, z["zadanie"]) or z
    if wynik["wynik"] == "blad":
        raise BladAkcji("blad-wykonania", f"Zadanie {nazwa} zakończyło się błędem: {wynik.get('komunikat') or 'nieznana przyczyna'}. Dziennik jest na stronie zadania.")
    czas = f" w {czas_trwania(wynik['czas_trwania_s'])}" if wynik.get("czas_trwania_s") is not None and wynik["czas_trwania_s"] >= 1 else ""
    return {"komunikat": f"Zadanie {nazwa} zostało uruchomione i zakończyło się bez błędu{czas}.", "szczegoly": {"jednostka": usluga, "stan": "inactive"}, "skutek": "ok"}


def poczekaj_na_koniec(k: Kontekst, zadanie: str, limit_s: float = LIMIT_WERYFIKACJI_ZADANIA_S, odstep_s: float = ODSTEP_KONCA_ZADANIA_S,
                       spij: Any = time.sleep, zegar: Any = time.monotonic) -> dict[str, Any]:
    """Czeka (w osobnym wątku, nie w żądaniu) na koniec zadania uruchomionego „teraz” i zwraca jego wynik końcowy.

    Wynik: `koniec` (czy zadanie przestało pracować w limicie), `wynik` (`sukces`/`blad`/…, jak w `zadania.jedno`), `komunikat`, `czas_trwania_s`
    i `nazwa`. Przy przekroczeniu limitu `koniec` jest fałszywe, a naprawa zostaje bez oceny skutku."""
    z = zadania.jedno(k, zadanie)
    if z is None:
        return {"koniec": False, "wynik": None, "komunikat": f"Zadania {zadanie} już nie ma na tym serwerze.", "czas_trwania_s": None, "nazwa": zadanie}
    usluga = z["usluga"]
    nazwa = zadania.nazwa_do_pokazania(z["zadanie"])
    termin = zegar() + limit_s
    while True:
        biezacy = jednostki.odczytaj_jedna(k, usluga, zadania.WLASCIWOSCI_USLUGI)
        if not _pracuje(biezacy):
            break
        if zegar() >= termin:
            return {"koniec": False, "wynik": "trwa", "komunikat": f"Zadanie {nazwa} nadal trwa po {czas_trwania(limit_s)}.", "czas_trwania_s": None, "nazwa": nazwa}
        spij(odstep_s)
    koncowy = zadania.jedno(k, zadanie) or z
    return {"koniec": True, "wynik": koncowy.get("wynik"), "komunikat": koncowy.get("komunikat"), "czas_trwania_s": koncowy.get("czas_trwania_s"), "nazwa": nazwa}


def _zmien_timer(k: Kontekst, polecenie: str, timer: str) -> None:
    kod, _ = k.uruchom([*POLECENIE_POZA_SANDBOX, "systemctl", polecenie, "--now", timer], LIMIT_POLECENIA_S)
    if kod != 0:
        raise BladAkcji("blad-wykonania", f"System nie wykonał polecenia „{polecenie}” dla zadania {zadania.nazwa_do_pokazania(timer)}.")
    if polecenie == "disable":
        # Włączenie tylko do ponownego uruchomienia serwera (dowiązanie w /run) zwykłe `disable` zostawia: wyłączenie go wymaga `--runtime`,
        # inaczej strona zgłaszałaby, że zadanie „nadal jest włączone mimo polecenia wyłączenia”.
        _, stan_pliku = k.uruchom(["systemctl", "is-enabled", timer], LIMIT_POLECENIA_S)
        if stan_pliku.strip() == "enabled-runtime":
            kod, _ = k.uruchom([*POLECENIE_POZA_SANDBOX, "systemctl", "disable", "--runtime", timer], LIMIT_POLECENIA_S)
            if kod != 0:
                raise BladAkcji("blad-wykonania", f"System nie wyłączył zadania {zadania.nazwa_do_pokazania(timer)} do ponownego uruchomienia serwera.")


def wykonaj(k: Kontekst, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    if akcja == URUCHOM_TERAZ:
        return _uruchom(k, cel)
    z = _aktualne(k, cel["jednostka"])
    _sprawdz_zmiane(z)
    nazwa = zadania.nazwa_do_pokazania(z["zadanie"])
    if akcja == WLACZ:
        if z["wlaczone"]:
            raise BladAkcji("cel-niedozwolony", f"Zadanie {nazwa} jest już włączone.")
        _zmien_timer(k, "enable", z["zadanie"])
        po = _aktualne(k, z["zadanie"])
        if not po["wlaczone"]:
            raise BladAkcji("blad-wykonania", f"Zadanie {nazwa} zostało włączone, ale timer nie wystartował. Sprawdź jego stan w systemie.")
        nastepne = f" Następne uruchomienie: {_kiedy(po['nastepne'])}." if po.get("nastepne") else ""
        return {"komunikat": f"Zadanie {nazwa} zostało włączone.{nastepne}", "szczegoly": {"jednostka": z["zadanie"], "stan": "active"}}
    if not z["wlaczone"] and not z["autostart"]:
        raise BladAkcji("cel-niedozwolony", f"Zadanie {nazwa} jest już wyłączone.")
    _zmien_timer(k, "disable", z["zadanie"])
    po = _aktualne(k, z["zadanie"])
    if po["wlaczone"] or po["autostart"]:
        raise BladAkcji("blad-wykonania", f"Zadanie {nazwa} nadal jest włączone mimo polecenia wyłączenia. Sprawdź jego stan w systemie.")
    return {"komunikat": f"Zadanie {nazwa} zostało wyłączone i nie będzie uruchamiać się samo.", "szczegoly": {"jednostka": z["zadanie"], "stan": "inactive"}}
