"""Akcje edytora hooków, które zmieniają stan wykonania reguł (poza repozytorium konfiguracji): wyłącznik awaryjny i wznowienie reguły wyłączonej samoczynnie.

* `rules-kill-switch` zapisuje `kill-switch.json` w `danaco-cache/system/hook-rules/` tego serwera: gdy jest aktywny, program reguł zwraca pusty wynik, a stałe
  zabezpieczenia (kod hooków) działają dalej. Akcja dotyczy serwera wskazanego w żądaniu; pozostałe serwery wymagają osobnego potwierdzenia (kanał podpisany).
* `rule-resume` czyści wpis reguły w `auto-disabled.json` (bez commitu); trwałe wyłączenie reguły to zwykły zapis ze stanem `disabled`.
Zapis reguł (`zapisz-zasob-konfiguracji`) i jego cofnięcie to istniejące akcje potoku zmian spoza miejsca.
"""

import re
from typing import Any

from . import reguly
from ....kontekst import Kontekst
from ....opis_akcji import OpisAkcji
from ....ustawienia import Ustawienia
from ....uwierzytelnianie import BladAkcji

WYLACZNIK_AWARYJNY = "rules-kill-switch"
WZNOW = "rule-resume"
AKCJE = (WYLACZNIK_AWARYJNY, WZNOW)


def waliduj_cel(akcja: str, cel: Any) -> dict[str, Any]:
    if akcja == WYLACZNIK_AWARYJNY:
        if not isinstance(cel, dict) or set(cel) != {"stan"} or cel["stan"] not in ("on", "off"):
            raise BladAkcji("zle-zadanie", "Wyłącznik reguł przyjmuje stan: on (wyłącz reguły) albo off (wznów reguły).")
        return {"stan": cel["stan"]}
    if not isinstance(cel, dict) or set(cel) != {"regula"} or not isinstance(cel["regula"], str) or len(cel["regula"]) > 48:
        raise BladAkcji("zle-zadanie", "Żądanie musi wskazać identyfikator reguły do wznowienia.")
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", cel["regula"]):
        raise BladAkcji("zle-zadanie", "Identyfikator reguły to małe litery, cyfry i myślniki.")
    return {"regula": cel["regula"]}


def przygotuj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    serwer = ustawienia.serwer
    if akcja == WYLACZNIK_AWARYJNY and cel["stan"] == "on":
        return OpisAkcji(
            f"Wyłączyć wszystkie reguły hooków na serwerze {serwer}?",
            ["Program reguł przestanie oceniać reguły z edytora: żadna nie zablokuje, nie zapyta i nie doda kontekstu, dopóki wyłącznik nie zostanie zwolniony.",
             "Stałe zabezpieczenia (ochrona mechanizmu, hasła, celu rm, blokady trybów) działają dalej, bo są kodem hooków, a nie regułami z edytora.",
             "Wyłącznik działa tylko na tym serwerze; pozostałe serwery wymagają osobnego potwierdzenia."],
            "srednie", "wyłączenie reguł zdejmuje blokady, które reguły z edytora nakładały na wywołania narzędzi.", "tak",
            "Tak: karta Hooki, przycisk „Wznów reguły” (wyłącznik zapisuje tylko usługa diagnostyki, więc model go nie zmieni).", [("Serwer", serwer), ("Plik", str(reguly.KATALOG_STANU / "kill-switch.json"))])
    if akcja == WYLACZNIK_AWARYJNY:
        return OpisAkcji(
            f"Wznowić reguły hooków na serwerze {serwer}?", ["Program reguł znów oceni wszystkie włączone reguły z edytora, od następnego zdarzenia w sesjach tego serwera."],
            "srednie", "wznowione reguły mogą blokować wywołania narzędzi tak, jak wynika z ich zapisu.", "tak", "Tak: wyłącznik można zapisać ponownie.", [("Serwer", serwer)])
    return OpisAkcji(
        f"Wznowić regułę {cel['regula']} na serwerze {serwer}?", ["Reguła wyłączona samoczynnie po błędach albo przekroczeniach czasu znów będzie oceniana, od następnego zdarzenia.",
                                                                  "Wznowienie nie zmienia pliku reguł ani historii zmian."],
        "niskie", "wznowienie usuwa tylko znacznik samoczynnego wyłączenia; ta sama usterka może ją wyłączyć ponownie.", "tak", "Tak: reguła wyłączy się sama, gdy błędy się powtórzą, albo przełącznikiem w karcie.",
        [("Serwer", serwer), ("Reguła", cel["regula"])])


def wykonaj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    serwer = ustawienia.serwer
    if akcja == WYLACZNIK_AWARYJNY:
        aktywny = cel["stan"] == "on"
        dane = reguly.wlacz_wylacznik_awaryjny(aktywny, "panel", k.teraz_unix())
        komunikat = (f"Reguły hooków na serwerze {serwer} są wyłączone wyłącznikiem awaryjnym." if aktywny else f"Reguły hooków na serwerze {serwer} działają ponownie.")
        return {"komunikat": komunikat, "szczegoly": {"serwer": serwer, "active": dane["active"], "since": dane["since"]}}
    if not reguly.wznow_regule(cel["regula"]):
        raise BladAkcji("cel-zmienil-sie", f"Reguła {cel['regula']} nie jest wyłączona samoczynnie, więc nie ma czego wznawiać.")
    return {"komunikat": f"Reguła {cel['regula']} została wznowiona na serwerze {serwer}.", "szczegoly": {"serwer": serwer, "regula": cel["regula"]}}
