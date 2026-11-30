# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Akcje wydań z panelu: `release-prepare`, `release-run`, `release-rollback`, `push-main` (okno skutków, potem zadanie w osobnej jednostce systemd).

Wzór jak `wyciszenia_alarmow`: `waliduj_cel`, `przygotuj` (opis dla okna potwierdzenia, bez zmian w systemie) i `wykonaj` (uruchomienie zadania; odpowiedź zawiera
identyfikator, a postęp odczytuje widok przez `GET /api/releases/progress?id=`). Akcje działają tylko na serwerze, na którym leży projekt (danaco-nexus);
drugi serwer dostaje wydanie od narzędzia wydań. Push `main` nigdy nie idzie sam: tylko z tej akcji, po potwierdzeniu.
"""

from typing import Any

from . import releases
from .context import Kontekst
from .action_description import OpisAkcji
from .settings import Ustawienia
from .authentication import BladAkcji

PRZYGOTUJ = "release-prepare"
WYDAJ = "release-run"
COFNIJ = "release-rollback"
WYPCHNIJ = "push-main"
AKCJE = (PRZYGOTUJ, WYDAJ, COFNIJ, WYPCHNIJ)
CZAS_PRZYGOTOWANIA = "ok. 2 min 25 s"
CZAS_WYDANIA = "ok. 1 min (kontrola pamięci jeszcze ok. 2 min)"
CZAS_COFNIECIA = "ok. 40 s"


def _blad(blad: releases.BladWydania) -> BladAkcji:
    return BladAkcji(blad.kod, blad.komunikat)


def waliduj_cel(akcja: str, cel: Any) -> dict[str, Any]:
    if akcja in (PRZYGOTUJ, WYPCHNIJ):
        if cel not in ({}, None):
            raise BladAkcji("zle-zadanie", "Ta akcja nie przyjmuje celu.")
        return {}
    if akcja == WYDAJ:
        if not isinstance(cel, dict) or set(cel) != {"wersja"}:
            raise BladAkcji("zle-zadanie", "Wydanie trzeba opisać wersją (wersja).")
        return {"wersja": _wersja(cel["wersja"])}
    if not isinstance(cel, dict) or not set(cel) <= {"wersja"}:
        raise BladAkcji("zle-zadanie", "Cofnięcie przyjmuje tylko wersję docelową (wersja), a bez niej wraca do poprzedniej.")
    return {"wersja": _wersja(cel["wersja"])} if "wersja" in cel else {}


def _wersja(wartosc: Any) -> str:
    if not isinstance(wartosc, str) or not releases.WZOR_WERSJI.match(wartosc):
        raise BladAkcji("zle-zadanie", "Wersja to skrót commita (7–40 znaków szesnastkowych).")
    return wartosc


def _wymagaj_projektu() -> Any:
    korzen = releases.projekt()
    if not releases.dostepny(korzen):
        raise BladAkcji("cel-niedozwolony", "Wydania uruchamia się tylko na danaco-nexus: projekt wydań leży tylko tam.")
    return korzen


def przygotuj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    del k
    korzen = _wymagaj_projektu()
    wpisy = releases.rejestr(korzen)
    produkcja = releases.na_produkcji(wpisy)
    biezaca = produkcja["wersja"] if produkcja else "—"
    if releases.blokada_zajeta(korzen):
        raise BladAkcji("cel-niedozwolony", "Inne wydanie albo przygotowanie właśnie trwa. Poczekaj na jego koniec.")
    if akcja == PRZYGOTUJ:
        try:
            zakres = releases.podglad(korzen, None)
        except releases.BladWydania as blad:
            raise _blad(blad) from blad
        return OpisAkcji(
            "Przygotować wersję do wydania?",
            ["Przygotowanie nie zmienia produkcji: kończy się wersją „gotową” i podglądem. Wydanie to osobny krok."],
            "niskie", "przygotowanie uruchamia tylko walidator, testy i próbną usługę (staging) na serwerze testów.", "tak", "Przygotowaną wersję można zostawić albo przygotować od nowa.",
            [("Wersja", zakres["wersja"]), ("Kroki", "walidator interfejsu, testy jednostkowe, wersja, testy przeglądarkowe i staging"), ("Czas", CZAS_PRZYGOTOWANIA), ("Produkcja", f"bez zmian ({biezaca})")],
        )
    if akcja == WYDAJ:
        gotowa = releases.ostatnia_gotowa(wpisy)
        if gotowa is None or gotowa["wersja"] != cel["wersja"]:
            raise BladAkcji("cel-zmienil-sie", "Ta wersja nie jest już przygotowana do wydania. Odśwież widok i przygotuj ją ponownie.")
        zakres = releases.podglad(korzen, cel["wersja"])
        ryzyko = zakres["ryzyko"]
        ostrzezenia = ["Instalacja restartuje usługę panelu na obu serwerach: strona rozłączy się na kilka sekund i połączy sama."]
        if gotowa.get("test") == "bez-testow":
            ostrzezenia.append("Wersja została przygotowana bez testów.")
        return OpisAkcji(
            f"Wydać wersję {cel['wersja']} na produkcję?", ostrzezenia, ryzyko["poziom"], ryzyko["powod"], "tak",
            f"Przycisk „Cofnij” przywraca poprzednią wersję ({releases.poprzednia_wersja(wpisy) or biezaca}) na obu serwerach w ok. 40 s; przy błędzie kontroli albo pamięci powrót następuje sam.",
            [("Wersja", cel["wersja"]), ("Obecna produkcja", biezaca), ("Serwery", "danaco-nexus"), ("Commity", str(zakres["liczba_commitow"])), ("Czas", CZAS_WYDANIA),
             ("Kontrola po wydaniu", "zdrowie obu usług, strona 200, pamięć (3 pomiary co minutę)"), ("Powrót automatyczny", "przy > 95 % limitu pamięci albo błędzie zdrowia")],
        )
    if akcja == COFNIJ:
        cel_wersja = cel.get("wersja") or releases.poprzednia_wersja(wpisy)
        if not cel_wersja:
            raise BladAkcji("cel-niedozwolony", "Nie ma poprzedniej wersji produkcji, do której można wrócić.")
        if produkcja and cel_wersja == produkcja["wersja"]:
            raise BladAkcji("cel-zmienil-sie", "Ta wersja jest już na produkcji.")
        if not (releases.wersje(korzen) / cel_wersja).is_dir():
            raise BladAkcji("cel-niedozwolony", f"Wersja {cel_wersja} została już usunięta z wydań, więc nie da się do niej wrócić.")
        return OpisAkcji(
            f"Cofnąć produkcję do wersji {cel_wersja}?",
            ["Cofnięcie pomija testy staging, a instalacja restartuje usługę panelu na obu serwerach."],
            "srednie", "produkcja wraca do starszego kodu, który nie zna najnowszych zmian.", "tak", "Wersję z której cofasz można wydać ponownie (jeśli nadal jest w wydaniach) albo przygotować od nowa.",
            [("Do wersji", cel_wersja), ("Z wersji", biezaca), ("Serwery", "danaco-nexus"), ("Czas", CZAS_COFNIECIA), ("Kontrola", "jak po wydaniu (zdrowie i strona)")],
        )
    liczba = releases.przed_githubem(korzen)
    return OpisAkcji(
        "Wypchnąć main do GitHuba?",
        ["Push jest jednorazowy i nigdy nie idzie sam. Zostaną wysłane wszystkie commity gałęzi main, których nie ma jeszcze na GitHubie."],
        "niskie" if liczba is not None else "srednie", "push dodaje commity do zdalnego repozytorium bez nadpisywania historii (bez --force).", "nie",
        "Wysłanych commitów nie da się wycofać z GitHuba poleceniem panelu; poprawia się je nowym commitem (git revert).",
        [("Commity do wysłania", "?" if liczba is None else str(liczba)), ("Gałąź", "main"), ("Poświadczenia", "gh konta wydań")],
    )


def wykonaj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    del k, ustawienia
    korzen = _wymagaj_projektu()
    try:
        if akcja == PRZYGOTUJ:
            zadanie = releases.uruchom_zadanie(korzen, akcja, ["prepare", "--require-main"])
            komunikat = "Przygotowanie wersji rozpoczęte."
        elif akcja == WYDAJ:
            gotowa = releases.ostatnia_gotowa(releases.rejestr(korzen))
            if gotowa is None or gotowa["wersja"] != cel["wersja"]:
                raise BladAkcji("cel-zmienil-sie", "Ta wersja nie jest już przygotowana do wydania. Odśwież widok.")
            zadanie = releases.uruchom_zadanie(korzen, akcja, ["install-version", cel["wersja"], "--require-main"])
            komunikat = f"Wydanie wersji {cel['wersja']} rozpoczęte. Strona może rozłączyć się na kilka sekund."
        elif akcja == COFNIJ:
            wersja = cel.get("wersja") or releases.poprzednia_wersja(releases.rejestr(korzen))
            if not wersja:
                raise BladAkcji("cel-niedozwolony", "Nie ma poprzedniej wersji produkcji, do której można wrócić.")
            zadanie = releases.uruchom_zadanie(korzen, akcja, ["cofnij", wersja])
            komunikat = f"Cofnięcie do wersji {wersja} rozpoczęte. Strona może rozłączyć się na kilka sekund."
        else:
            zadanie = releases.uruchom_zadanie(korzen, akcja, ["push", "--require-main"])
            komunikat = "Push main rozpoczęty."
    except releases.BladWydania as blad:
        raise _blad(blad) from blad
    return {"komunikat": komunikat + " Postęp pokazuje widok Wydania.", "szczegoly": {"id": zadanie["id"], "jednostka": zadanie["jednostka"]}}
