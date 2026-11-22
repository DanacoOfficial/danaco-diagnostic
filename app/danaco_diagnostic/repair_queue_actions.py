# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Akcje kolejki napraw: odrzucenie pozycji, cofnięcie wykonanej naprawy i włącznik przygotowawcy.

Zatwierdzenie naprawy nie jest tutaj osobną akcją: idzie zwykłą drogą „przygotuj → token → wykonaj” akcji naprawy z polem `queue_id` (moduł `akcje`).
Moduł pasuje do wzoru akcji zarządzania (`akcje_zarzadzania.MODULY`): `waliduj_cel`, `przygotuj` (opis dla okna potwierdzenia) i `wykonaj`; akcje na drugim
serwerze idą poleceniem podpisanym i zmieniają kolejkę na serwerze, na którym powstał problem.
"""

from typing import Any

from . import repair_queue, repair_verification
from .context import Kontekst
from .action_description import OpisAkcji
from .settings import PRZYGOTOWAWCY_KOLEJKI, Ustawienia
from .authentication import BladAkcji

ODRZUC = "repair-dismiss"
COFNIJ = "repair-undo"
PRZELACZ = "repair-preparer-toggle"
AKCJE = (ODRZUC, COFNIJ, PRZELACZ)
OKNO_KONTROLI_COFNIECIA = repair_verification.Okno(0.0, 0.0)


def waliduj_cel(akcja: str, cel: Any) -> dict[str, Any]:
    if akcja == PRZELACZ:
        if not isinstance(cel, dict) or set(cel) != {"przygotowawca", "wlaczony"}:
            raise BladAkcji("zle-zadanie", "Przygotowawcę trzeba wskazać identyfikatorem (przygotowawca) i podać, czy ma być włączony (wlaczony).")
        if not isinstance(cel["przygotowawca"], str) or cel["przygotowawca"] not in PRZYGOTOWAWCY_KOLEJKI:
            raise BladAkcji("zle-zadanie", "Nie znam takiego przygotowawcy napraw.")
        if not isinstance(cel["wlaczony"], bool):
            raise BladAkcji("zle-zadanie", "Pole „wlaczony” musi mieć wartość true albo false.")
        return {"przygotowawca": cel["przygotowawca"], "wlaczony": cel["wlaczony"]}
    if not isinstance(cel, dict) or set(cel) != {"kolejka"}:
        raise BladAkcji("zle-zadanie", "Naprawę z kolejki trzeba wskazać identyfikatorem (kolejka).")
    if not isinstance(cel["kolejka"], str) or not repair_queue.WZOR_ID.fullmatch(cel["kolejka"]):
        raise BladAkcji("zle-zadanie", "Identyfikator naprawy z kolejki jest niepoprawny.")
    return {"kolejka": cel["kolejka"]}


def _pozycja(ustawienia: Ustawienia, identyfikator: str) -> dict[str, Any]:
    p = repair_queue.pozycja(ustawienia, identyfikator)
    if p is None:
        raise BladAkcji("cel-zmienil-sie", "Tej naprawy nie ma już w kolejce (wygasła albo została usunięta z historii). Odśwież listę.")
    return p


def przygotuj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    if akcja == PRZELACZ:
        wlaczony = cel["wlaczony"]
        return OpisAkcji(
            f"{'Włączyć' if wlaczony else 'Wyłączyć'} przygotowywanie napraw „{cel['przygotowawca']}” na serwerze {ustawienia.serwer}?",
            ["Przełącznik dotyczy tylko przygotowywania: system przestanie wykrywać ten rodzaj problemów i przygotowywać dla nich naprawy. Niczego nie wykonuje."
             if not wlaczony else "System zacznie wykrywać ten rodzaj problemów i przygotowywać dla nich naprawy do zatwierdzenia. Niczego sam nie wykona."],
            "niskie", "zmienia tylko to, co kolejka przygotowuje; żadna naprawa nie jest wykonywana bez zatwierdzenia.", "tak", "Przełącznik można przestawić w każdej chwili.",
            [("Przygotowawca", cel["przygotowawca"]), ("Teraz", "włączony" if repair_queue.przygotowawca_wlaczony(ustawienia, cel["przygotowawca"]) else "wyłączony")],
        )
    p = _pozycja(ustawienia, cel["kolejka"])
    if akcja == ODRZUC:
        if p["state"] != repair_queue.READY:
            raise BladAkcji("cel-zmienil-sie", f"Ta naprawa ma już stan „{repair_queue.ETYKIETY_STANOW[p['state']]}”, więc nie można jej odrzucić. Odśwież listę.")
        return OpisAkcji(
            f"Odrzucić naprawę „{p['name']}” na serwerze {p['server']}?",
            ["Naprawa nie zostanie wykonana i zniknie z listy do zatwierdzenia. Nie wróci, dopóki problem nie zniknie i nie pojawi się od nowa."],
            "niskie", "odrzucenie niczego nie zmienia w systemie.", "tak", "Jeśli problem zniknie i wróci, system przygotuje naprawę jeszcze raz.",
            repair_queue.opis_okna(p),
        )
    powod = repair_queue.mozna_cofnac(p)
    if powod:
        raise BladAkcji("cel-niedozwolony", powod)
    cofniecie = p["plan"]["undo"]
    return OpisAkcji(
        f"Cofnąć naprawę „{p['name']}” na serwerze {p['server']}?",
        [str(cofniecie.get("description") or "Zostanie wykonana akcja cofająca."), "Po cofnięciu system sprawdzi jego skutek."],
        cofniecie.get("risk") if cofniecie.get("risk") in repair_queue.RYZYKA else "srednie",
        str(cofniecie.get("risk_reason") or "cofnięcie zmienia stan usługi, kontenera albo zadania."), "nie",
        "Cofnięcia nie da się wycofać; naprawę można przygotować od nowa, jeśli problem nadal trwa.", repair_queue.opis_okna(p),
    )


def wykonaj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    teraz = k.teraz_unix()
    if akcja == PRZELACZ:
        repair_queue.przelacz_przygotowawce(ustawienia, cel["przygotowawca"], cel["wlaczony"], teraz)
        return {"komunikat": f"Przygotowywanie napraw „{cel['przygotowawca']}” zostało {'włączone' if cel['wlaczony'] else 'wyłączone'}.", "szczegoly": dict(cel)}
    if akcja == ODRZUC:
        p = repair_queue.odrzuc(ustawienia, cel["kolejka"], teraz, zrodlo=k.zrodlo_zadania or "kolejka")
        return {"komunikat": f"Naprawa „{p['name']}” została odrzucona.", "szczegoly": {"kolejka": p["id"]}}
    return _cofnij(k, ustawienia, cel["kolejka"], teraz)


def _cofnij(k: Kontekst, ustawienia: Ustawienia, identyfikator: str, teraz: float) -> dict[str, Any]:
    """Wykonuje akcję cofającą z planu pozycji i sprawdza jej skutek (ten sam kontrakt weryfikacji, własna lista kontroli); `reverted` dopiero po `passed`."""
    p = repair_queue.rozpocznij_cofniecie(ustawienia, identyfikator, teraz)
    cofniecie = p["plan"]["undo"]
    akcja_cofajaca, cel_cofania = cofniecie["action"], dict(cofniecie["target"])

    def porazka(komunikat: str, kontrole: list[dict[str, Any]] | None = None) -> BladAkcji:
        repair_queue.zakoncz_cofniecie(ustawienia, identyfikator, False, kontrole or [], komunikat, k.teraz_unix(), akcja=akcja_cofajaca)
        return BladAkcji("blad-wykonania", komunikat)

    # Cofnięcie nowych napraw wskazuje zapis przebiegu (kopie plików, poprzednie limity, wpisy kosza), którego numer znany jest dopiero po wykonaniu: akcja zwraca go
    # w odczycie bazowym (`run.baseline`), a plan mówi tylko, z którego pola go wziąć (`target_from_baseline`).
    pole_przebiegu = cofniecie.get("target_from_baseline")
    if isinstance(pole_przebiegu, str):
        wartosc = ((p.get("run") or {}).get("baseline") or {}).get(pole_przebiegu)
        if not wartosc:
            raise porazka("Nie ma zapisu przebiegu tej naprawy (wykonano ją bez zapisu albo zapis wygasł), więc nie da się jej cofnąć z tej strony.")
        cel_cofania[pole_przebiegu] = wartosc

    if akcja_cofajaca.startswith("repair-") or k.wykonaj_akcje is None:
        raise porazka("Cofnięcia nie da się teraz wykonać z tej strony.")
    try:
        wynik = k.wykonaj_akcje(akcja_cofajaca, cel_cofania)
    except BladAkcji as blad:
        raise porazka(f"Cofnięcie nie powiodło się: {blad.komunikat}") from blad
    przebieg = repair_verification.Przebieg(akcja_cofajaca, p["server"], cel_cofania, k.teraz_unix(), wynik, identyfikator)
    ocena = repair_verification.uruchom(k, przebieg, OKNO_KONTROLI_COFNIECIA)
    kontrole = [c.jako_slownik() for c in ocena.checks]
    if not ocena.passed:
        raise porazka(f"Cofnięcie wykonano, ale kontrola skutku nie przeszła: {repair_verification.komunikat_porazki(ocena.checks)}.", kontrole)
    komunikat = f"Naprawa „{p['name']}” została cofnięta: {wynik.get('komunikat') or 'akcja cofająca wykonana'}"
    repair_queue.zakoncz_cofniecie(ustawienia, identyfikator, True, kontrole, komunikat, k.teraz_unix(), akcja=akcja_cofajaca)
    return {"komunikat": komunikat, "szczegoly": {"kolejka": identyfikator, "cofniecie": akcja_cofajaca}, "skutek": "ok"}
