"""Akcje aktualizacji systemu: sprawdzenie listy pakietów (`sprawdz-aktualizacje`) oraz instalacja poprawek bezpieczeństwa (`aktualizuj-bezpieczenstwa`)
albo wszystkich aktualizacji (`aktualizuj-wszystkie`).

Moduł akcji w protokole `ModulAkcji` (`akcje/rejestr.py`): okno potwierdzenia opisuje, co czeka na instalację (lista z zbieracza `zbieracze/aktualizacje.py`),
a wykonanie zleca zadanie systemd poza piaskownicą usługi (`zadanie.uruchom_zadanie`) i wraca od razu — postęp pokazuje obszar Aktualizacje. Start zadania
idzie pod blokadą wspólną z restartem serwera (`k.wspolpracownicy.blokada_aktualizacji`, wstrzykiwana przez `Akcje`), żeby restart nie trafił w sam początek instalacji.
"""

from typing import Any

from ...rdzen.kontekst import BladZrodla, Kontekst
from ...rdzen.opis_akcji import OpisAkcji
from ...uwierzytelnianie import BladAkcji
from ...ustawienia import Ustawienia
from ...zbieracze import aktualizacje
from . import zadanie

RODZAJE_AKTUALIZACJI = {akcja: rodzaj for rodzaj, akcja in aktualizacje.AKCJE_ZADAN.items()}
AKCJE = tuple(RODZAJE_AKTUALIZACJI)


def waliduj_cel(akcja: str, cel: Any) -> dict[str, Any]:
    if cel not in ({}, None):
        raise BladAkcji("zle-zadanie", "Ta akcja nie przyjmuje żadnych parametrów.")
    return {}


def _mozna_zaczac_aktualizacje(k: Kontekst) -> None:
    try:
        zadanie.sprawdz_czy_mozna_zaczac(k)
    except BladZrodla as blad:
        raise BladAkcji("cel-niedozwolony", str(blad)) from blad


def przygotuj(k: Kontekst, u: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    rodzaj = RODZAJE_AKTUALIZACJI[akcja]
    _mozna_zaczac_aktualizacje(k)
    serwer = u.serwer
    if rodzaj == "sprawdz":
        return OpisAkcji(
            f"Sprawdzić, czy są nowe aktualizacje na serwerze {serwer}?",
            [
                "Serwer pobierze z internetu aktualną listę pakietów. Niczego nie instaluje i nie zmienia.",
                "Sprawdzenie trwa zwykle kilkanaście sekund. Wynik pojawi się w obszarze Aktualizacje.",
            ],
            "niskie", "odświeżana jest tylko lista dostępnych pakietów, bez zmian w systemie.",
            "tak", "Nie ma czego cofać: lista pakietów odświeża się też sama każdej doby.",
            [("Zadanie", "sprawdzenie listy aktualizacji")],
        )
    stan = aktualizacje.zmierz_pakiety(k.wykonawca)
    liczby = stan["liczby"]
    bezpieczenstwa = rodzaj == "bezpieczenstwa"
    czekajace = liczby["bezpieczenstwa"] if bezpieczenstwa else liczby["wszystkie"]
    if not czekajace:
        raise BladAkcji(
            "cel-niedozwolony",
            "Nie ma teraz poprawek bezpieczeństwa do zainstalowania." if bezpieczenstwa else "Nie ma teraz aktualizacji do zainstalowania.",
        )
    nazwy = [p["nazwa"] for p in stan["pakiety"] if not p["wstrzymany"] and (p["bezpieczenstwa"] or not bezpieczenstwa)]
    ostrzezenia = [
        "Instalacja działa w tle i trwa zwykle kilka minut. Możesz zamknąć stronę; postęp zobaczysz w obszarze Aktualizacje.",
        "Podczas instalacji niektóre usługi mogą na chwilę uruchomić się ponownie same. Ta strona nie restartuje usług.",
        "Po instalacji system może poprosić o ponowne uruchomienie serwera, żeby zacząć używać nowego jądra.",
    ]
    if bezpieczenstwa:
        ostrzezenia.append("Instalator może też usunąć stare, nieużywane jądra, tak jak robi to co noc system.")
    szczegoly = [
        ("Do zainstalowania", f"{czekajace} z {liczby['wszystkie']} aktualizacji" if bezpieczenstwa else str(czekajace)),
        ("Poprawki bezpieczeństwa", str(liczby["bezpieczenstwa"])),
        ("Pakiety", ", ".join(nazwy[:6]) + (f" i {len(nazwy) - 6} innych" if len(nazwy) > 6 else "")),
    ]
    if liczby["wstrzymane"]:
        szczegoly.append(("Wstrzymane przez Ubuntu", str(liczby["wstrzymane"])))
    ryzyko, powod = ("niskie", "to te same poprawki, które system instaluje co noc sam.") if bezpieczenstwa else (
        "srednie", "aktualizacje spoza bezpieczeństwa mogą zmienić działanie programów i usług na serwerze.")
    return OpisAkcji(
        f"Zainstalować {'poprawki bezpieczeństwa' if bezpieczenstwa else 'wszystkie aktualizacje'} na serwerze {serwer}?",
        ostrzezenia, ryzyko, powod, "nie", "Zainstalowanych pakietów nie da się wycofać z tej strony.", szczegoly,
    )


def wykonaj(k: Kontekst, u: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    rodzaj = RODZAJE_AKTUALIZACJI[akcja]
    with k.wspolpracownicy.blokada_aktualizacji:
        _mozna_zaczac_aktualizacje(k)
        try:
            zadanie.uruchom_zadanie(k, rodzaj)
        except BladZrodla as blad:
            raise BladAkcji("blad-wykonania", str(blad)) from blad
    if rodzaj == "sprawdz":
        komunikat = "Sprawdzanie aktualizacji ruszyło w tle. Wynik pojawi się w obszarze Aktualizacje za kilkanaście sekund."
    else:
        komunikat = "Instalacja ruszyła w tle. Postęp zobaczysz w obszarze Aktualizacje."
    return {"komunikat": komunikat, "szczegoly": {}}
