"""Akcje wydań ze strony: `release-prepare`, `release-run`, `release-rollback`, `push-main` (okno skutków, potem zadanie w osobnej usłudze systemd).

Wzór jak `wyciszenia_alarmow`: `waliduj_cel`, `przygotuj` (opis dla okna potwierdzenia, bez zmian w systemie) i `wykonaj` (uruchomienie zadania; odpowiedź zawiera
identyfikator, a postęp odczytuje widok przez `GET /api/releases/progress?id=`). Akcje działają tylko na serwerze, na którym leży projekt (danaco-server);
pozostałe serwery dostają wydanie od narzędzia wydań. Wysłanie `main` do GitHuba nigdy nie idzie samo: tylko z tej akcji, po potwierdzeniu.
"""

from typing import Any

from . import wydania
from ...kontekst import Kontekst
from ...opis_akcji import OpisAkcji
from ...ustawienia import Ustawienia
from ...uwierzytelnianie import BladAkcji

PRZYGOTUJ = "release-prepare"
WYDAJ = "release-run"
COFNIJ = "release-rollback"
WYPCHNIJ = "push-main"
AKCJE = (PRZYGOTUJ, WYDAJ, COFNIJ, WYPCHNIJ)
CZAS_PRZYGOTOWANIA = "ok. 2 min 25 s"
CZAS_WYDANIA = "ok. 1 min (kontrola pamięci jeszcze ok. 2 min)"
CZAS_COFNIECIA = "ok. 40 s"


def _blad(blad: wydania.BladWydania) -> BladAkcji:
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
    if not isinstance(wartosc, str) or not wydania.WZOR_WERSJI.match(wartosc):
        raise BladAkcji("zle-zadanie", "Wersja to skrót zatwierdzenia (7–40 znaków szesnastkowych).")
    return wartosc


def _wymagaj_projektu() -> Any:
    korzen = wydania.projekt()
    if not wydania.dostepny(korzen):
        raise BladAkcji("cel-niedozwolony", "Wydania uruchamia się tylko na danaco-server: projekt wydań leży tylko tam.")
    return korzen


def przygotuj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    del k
    korzen = _wymagaj_projektu()
    wpisy = wydania.rejestr(korzen)
    produkcja = wydania.na_produkcji(wpisy)
    biezaca = produkcja["wersja"] if produkcja else "—"
    if wydania.blokada_zajeta(korzen):
        raise BladAkcji("cel-niedozwolony", "Inne wydanie albo przygotowanie właśnie trwa. Poczekaj na jego koniec.")
    if akcja == PRZYGOTUJ:
        try:
            zakres = wydania.podglad(korzen, None)
        except wydania.BladWydania as blad:
            raise _blad(blad) from blad
        return OpisAkcji(
            "Przygotować wersję do wydania?",
            ["Przygotowanie nie zmienia produkcji: kończy się wersją „gotową” i podglądem. Wydanie to osobny krok."],
            "niskie", "przygotowanie uruchamia tylko kontrolę, testy i próbną usługę (staging) na serwerze testów.", "tak", "Przygotowaną wersję można zostawić albo przygotować od nowa.",
            [("Wersja", zakres["wersja"]), ("Kroki", "kontrola interfejsu, testy, numer wersji, przeglądarka i staging"), ("Czas", CZAS_PRZYGOTOWANIA), ("Produkcja", f"bez zmian ({biezaca})")],
        )
    if akcja == WYDAJ:
        gotowa = wydania.ostatnia_gotowa(wpisy)
        if gotowa is None or gotowa["wersja"] != cel["wersja"]:
            raise BladAkcji("cel-zmienil-sie", "Ta wersja nie jest już przygotowana do wydania. Odśwież widok i przygotuj ją ponownie.")
        zakres = wydania.podglad(korzen, cel["wersja"])
        ryzyko = zakres["ryzyko"]
        ostrzezenia = ["Instalacja uruchamia ponownie usługę diagnostyki na wszystkich serwerach: strona rozłączy się na kilka sekund i połączy sama."]
        if gotowa.get("test") == "bez-testow":
            ostrzezenia.append("Wersja została przygotowana bez testów.")
        return OpisAkcji(
            f"Wydać wersję {cel['wersja']} na produkcję?", ostrzezenia, ryzyko["poziom"], ryzyko["powod"], "tak",
            f"Przycisk „Cofnij” przywraca poprzednią wersję ({wydania.poprzednia_wersja(wpisy) or biezaca}) na wszystkich serwerach w ok. 40 s; przy błędzie kontroli albo pamięci powrót następuje sam.",
            [("Wersja", cel["wersja"]), ("Obecna produkcja", biezaca), ("Serwery", "danaco-server i danaco-nexus"), ("Zatwierdzenia", str(zakres["liczba_commitow"])), ("Czas", CZAS_WYDANIA),
             ("Kontrola po wydaniu", "usługi odpowiadają, strona odpowiada (200), pamięć (3 pomiary co minutę)"), ("Powrót automatyczny", "przy > 95 % limitu pamięci albo gdy usługa przestanie odpowiadać")],
        )
    if akcja == COFNIJ:
        cel_wersja = cel.get("wersja") or wydania.poprzednia_wersja(wpisy)
        if not cel_wersja:
            raise BladAkcji("cel-niedozwolony", "Nie ma poprzedniej wersji produkcji, do której można wrócić.")
        if produkcja and cel_wersja == produkcja["wersja"]:
            raise BladAkcji("cel-zmienil-sie", "Ta wersja jest już na produkcji.")
        if not (wydania.wersje(korzen) / cel_wersja).is_dir():
            raise BladAkcji("cel-niedozwolony", f"Wersja {cel_wersja} została już usunięta z wydań, więc nie da się do niej wrócić.")
        return OpisAkcji(
            f"Cofnąć produkcję do wersji {cel_wersja}?",
            ["Cofnięcie pomija testy na stagingu, a instalacja uruchamia ponownie usługę diagnostyki na wszystkich serwerach."],
            "srednie", "produkcja wraca do starszego kodu, który nie zna najnowszych zmian.", "tak", "Wersję z której cofasz można wydać ponownie (jeśli nadal jest w wydaniach) albo przygotować od nowa.",
            [("Do wersji", cel_wersja), ("Z wersji", biezaca), ("Serwery", "danaco-server i danaco-nexus"), ("Czas", CZAS_COFNIECIA), ("Kontrola", "jak po wydaniu (odpowiedź usług i strony)")],
        )
    liczba = wydania.przed_githubem(korzen)
    return OpisAkcji(
        "Wysłać gałąź main do GitHuba?",
        ["Wysyłanie jest jednorazowe i nigdy nie idzie samo. Zostaną wysłane wszystkie zatwierdzenia gałęzi main, których nie ma jeszcze na GitHubie."],
        "niskie" if liczba is not None else "srednie", "wysyłanie dodaje zatwierdzenia do zdalnego repozytorium bez nadpisywania historii.", "nie",
        "Wysłanych zatwierdzeń nie da się wycofać z GitHuba z tej strony; poprawia się je nowym zatwierdzeniem odwracającym.",
        [("Zatwierdzenia do wysłania", "?" if liczba is None else str(liczba)), ("Gałąź", "main"), ("Poświadczenia", "konto GitHub wydań")],
    )


def wykonaj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    del k, ustawienia
    korzen = _wymagaj_projektu()
    try:
        if akcja == PRZYGOTUJ:
            zadanie = wydania.uruchom_zadanie(korzen, akcja, ["prepare", "--require-main"])
            komunikat = "Przygotowanie wersji rozpoczęte."
        elif akcja == WYDAJ:
            gotowa = wydania.ostatnia_gotowa(wydania.rejestr(korzen))
            if gotowa is None or gotowa["wersja"] != cel["wersja"]:
                raise BladAkcji("cel-zmienil-sie", "Ta wersja nie jest już przygotowana do wydania. Odśwież widok.")
            zadanie = wydania.uruchom_zadanie(korzen, akcja, ["install-version", cel["wersja"], "--require-main"])
            komunikat = f"Wydanie wersji {cel['wersja']} rozpoczęte. Strona może rozłączyć się na kilka sekund."
        elif akcja == COFNIJ:
            wersja = cel.get("wersja") or wydania.poprzednia_wersja(wydania.rejestr(korzen))
            if not wersja:
                raise BladAkcji("cel-niedozwolony", "Nie ma poprzedniej wersji produkcji, do której można wrócić.")
            zadanie = wydania.uruchom_zadanie(korzen, akcja, ["cofnij", wersja])
            komunikat = f"Cofnięcie do wersji {wersja} rozpoczęte. Strona może rozłączyć się na kilka sekund."
        else:
            zadanie = wydania.uruchom_zadanie(korzen, akcja, ["push", "--require-main"])
            komunikat = "Wysyłanie gałęzi main rozpoczęte."
    except wydania.BladWydania as blad:
        raise _blad(blad) from blad
    return {"komunikat": komunikat + " Postęp pokazuje widok Wydania.", "szczegoly": {"id": zadanie["id"], "jednostka": zadanie["jednostka"]}}
