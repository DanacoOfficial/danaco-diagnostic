"""Edytor limitów pracy agentów (`danaco-serwer-config/hooks/work-mode/limits.json`) zbudowany ze schematu `limits.schema.json`.

Właścicielem pliku i schematu jest część A: panel nie definiuje własnych pól. Formularz i walidacja granic powstają ze schematu (typ, `minimum`, `maximum`, `default`,
`x-title`, `description`; zagnieżdżenie do jednego poziomu, pole to ścieżka z kropką, np. `session.max_usd`). Schemat czytany jest z `danaco-config`
(`danaco-serwer-config/hooks/work-mode/contracts/limits.schema.json`), a gdy go tam jeszcze nie ma — z kopii roboczej `diagnostic-config/limits.schema.json` (adnotacja
w pliku). Zapis idzie wspólnym potokiem `zapisz-zasob-konfiguracji` (rodzaj `limits`): podgląd różnic „było → będzie”, okno skutków, commit, publikacja. Silnik części A czyta
`limits.json` przy `SessionStart`, więc zmiana działa od następnej sesji; panel limitów nie egzekwuje.
"""

import json
from pathlib import Path
from typing import Any

from . import config_zakres as z
from .config_zakres import Zmiana
from .kontekst import Kontekst
from .ustawienia import Ustawienia
from .uwierzytelnianie import BladAkcji

SCIEZKA = z.PLIK_LIMITOW
SCIEZKA_SCHEMATU = "danaco-serwer-config/hooks/work-mode/contracts/limits.schema.json"
IDENTYFIKATOR = "limity"
POLA_ZADANIA = {"rodzaj", "baza", "autor"}


def kopia_robocza_schematu() -> Path:
    from .costs import kopia_robocza  # jedno miejsce wyszukiwania plików `diagnostic-config/`
    return kopia_robocza("limits.schema.json")


def wczytaj_schemat(u: Ustawienia, kopia: Path | None = None) -> tuple[dict[str, Any], str]:
    """Schemat limitów i jego źródło: `danaco-config` (część A) albo `kopia-robocza` części B."""
    tekst = z.czytaj_tekst(u, SCIEZKA_SCHEMATU)
    zrodlo = "danaco-config"
    if tekst is None:
        zrodlo = "kopia-robocza"
        try:
            tekst = (kopia or kopia_robocza_schematu()).read_text(encoding="utf-8")
        except OSError as blad:
            raise BladAkcji("cel-niedozwolony", "Brak schematu limitów (limits.schema.json) w danaco-config i kopii roboczej.") from blad
    try:
        schemat = json.loads(tekst)
    except ValueError as blad:
        raise BladAkcji("cel-niedozwolony", "Schemat limitów nie jest poprawnym JSON.") from blad
    if not isinstance(schemat, dict) or not isinstance(schemat.get("properties"), dict):
        raise BladAkcji("cel-niedozwolony", "Schemat limitów nie opisuje pól (properties).")
    return schemat, zrodlo


def pola_schematu(schemat: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Pola edytowalne: ścieżka (z kropką dla jednego poziomu zagnieżdżenia) → opis ze schematu (typ, granice, domyślna, tytuł, opis, grupa)."""
    pola: dict[str, dict[str, Any]] = {}
    for nazwa, opis in schemat["properties"].items():
        if not isinstance(opis, dict) or "const" in opis:
            continue
        if opis.get("type") == "object" and isinstance(opis.get("properties"), dict):
            for podnazwa, podopis in opis["properties"].items():
                if isinstance(podopis, dict) and podopis.get("type") in ("number", "integer", "boolean", "string"):
                    pola[f"{nazwa}.{podnazwa}"] = {**podopis, "grupa": opis.get("x-title") or nazwa}
        elif opis.get("type") in ("number", "integer", "boolean", "string"):
            pola[nazwa] = {**opis, "grupa": "Ogólne"}
    return pola


def _wartosc(dane: dict[str, Any], sciezka: str) -> Any:
    wezel: Any = dane
    for czesc in sciezka.split("."):
        if not isinstance(wezel, dict) or czesc not in wezel:
            return None
        wezel = wezel[czesc]
    return wezel


def _ustaw(dane: dict[str, Any], sciezka: str, wartosc: Any) -> None:
    czesci = sciezka.split(".")
    wezel = dane
    for czesc in czesci[:-1]:
        wezel = wezel.setdefault(czesc, {})
    wezel[czesci[-1]] = wartosc


def sprawdz_wartosc(sciezka: str, opis: dict[str, Any], wartosc: Any) -> Any:
    """Wartość pola w granicach schematu (typ, minimum, maximum, enum); w innym razie odmowa z nazwą pola."""
    typ = opis.get("type")
    liczba = isinstance(wartosc, (int, float)) and not isinstance(wartosc, bool)
    if typ == "integer" and not (isinstance(wartosc, int) and not isinstance(wartosc, bool)):
        raise BladAkcji("zle-zadanie", f"{sciezka} to liczba całkowita.")
    if typ == "number" and not liczba:
        raise BladAkcji("zle-zadanie", f"{sciezka} to liczba.")
    if typ == "boolean" and not isinstance(wartosc, bool):
        raise BladAkcji("zle-zadanie", f"{sciezka} to tak albo nie.")
    if typ == "string" and not isinstance(wartosc, str):
        raise BladAkcji("zle-zadanie", f"{sciezka} to tekst.")
    if liczba:
        dolna, gorna = opis.get("minimum"), opis.get("maximum")
        if (dolna is not None and wartosc < dolna) or (gorna is not None and wartosc > gorna):
            raise BladAkcji("zle-zadanie", f"{sciezka} musi mieścić się między {dolna} a {gorna}.")
    if "enum" in opis and wartosc not in opis["enum"]:
        raise BladAkcji("zle-zadanie", f"{sciezka} to jedna z wartości: {', '.join(map(str, opis['enum']))}.")
    return wartosc


def odczytaj_limity(u: Ustawienia, kopia_schematu: Path | None = None) -> dict[str, Any]:
    """Stan dla okna: pola ze schematu z wartością bieżącą (`wartosc`, `jawna` — czy ustawiona w pliku), wartości efektywne (`wartosci`: plik albo domyślna ze schematu) i znacznik wersji (`baza`)."""
    schemat, zrodlo = wczytaj_schemat(u, kopia_schematu)
    dane = z.czytaj_obiekt_json(u, SCIEZKA)
    pola = pola_schematu(schemat)
    lista = []
    wartosci: dict[str, Any] = {}
    for sciezka, opis in pola.items():
        jawna = _wartosc(dane, sciezka)
        efektywna = jawna if jawna is not None else opis.get("default")
        if efektywna is not None:
            wartosci[sciezka] = efektywna
        lista.append({"pole": sciezka, "grupa": opis["grupa"], "tytul": opis.get("x-title") or sciezka, "opis": opis.get("description") or "", "typ": opis.get("type"),
                      "min": opis.get("minimum"), "max": opis.get("maximum"), "domyslna": opis.get("default"), "wartosc": efektywna, "jawna": jawna is not None})
    return {"sciezka": SCIEZKA, "schemat": zrodlo, "baza": z.wersja_plikow(u, [SCIEZKA, SCIEZKA_SCHEMATU]), "pola": lista, "wartosci": wartosci}


def zbuduj_limity(k: Kontekst, u: Ustawienia, zadanie: dict[str, Any], kopia_schematu: Path | None = None) -> Zmiana:
    del k
    schemat, _ = wczytaj_schemat(u, kopia_schematu)
    pola = pola_schematu(schemat)
    biezace = odczytaj_limity(u, kopia_schematu)
    if isinstance(zadanie.get("baza"), str) and zadanie["baza"] != biezace["baza"]:
        raise BladAkcji("cel-zmienil-sie", "Limity zmieniły się od chwili odczytu. Odśwież widok i powtórz zmianę.")
    obce = [klucz for klucz in zadanie if klucz not in POLA_ZADANIA and klucz not in pola]
    if obce:
        raise BladAkcji("cel-niedozwolony", f"Panel nie zmienia pola {obce[0]}: nie ma go w schemacie limitów.")
    stare = z.czytaj_obiekt_json(u, SCIEZKA)
    nowe: dict[str, Any] = json.loads(json.dumps(stare))
    nowe.setdefault("version", 1)
    roznice: list[dict[str, Any]] = []
    for sciezka, opis in pola.items():
        if sciezka not in zadanie:
            continue
        wartosc = sprawdz_wartosc(sciezka, opis, zadanie[sciezka])
        poprzednia = biezace["wartosci"].get(sciezka)
        if wartosc != poprzednia:
            _ustaw(nowe, sciezka, wartosc)
            roznice.append({"etykieta": opis.get("x-title") or sciezka, "bylo": poprzednia, "jest": wartosc})
    if not roznice:
        return Zmiana("limits", IDENTYFIKATOR, {}, [], [], serwery=list(z.SERWERY))
    pliki = {SCIEZKA: z.serializuj(nowe)}
    for s in pliki:
        z.sprawdz_sciezke("limits", s)
    ryzyko = {"poziom": "srednie", "powod": "limity dotyczą każdej nowej sesji i agenta w tle; po przekroczeniu silnik zatrzymuje pracę."}
    uwagi = ["Silnik czyta limits.json przy starcie sesji: zmiana działa od następnej sesji, trwające sesje zachowują wartości z ustawienia sesji.",
             "Panel limitów nie egzekwuje: po przekroczeniu silnik zatrzymuje pracę, zapisuje limit-raport.md i zgłasza sprawę l1.",
             "Drugi serwer dostaje zmianę po publikacji, osobnym krokiem wdrożenia."]
    return Zmiana("limits", IDENTYFIKATOR, pliki, [], roznice, ryzyko, serwery=list(z.SERWERY), uwagi=uwagi)
