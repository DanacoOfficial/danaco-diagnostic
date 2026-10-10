"""Zmiany pól i treści miejsca: sprawdzenie wartości wobec katalogu opcji, nałożenie na plik miejsca i zapis plików w formacie repozytorium.

Moduł jest czysty (nie czyta ani nie zapisuje plików): dostaje pola miejsca, katalog z `config_katalog.zbuduj` i żądane zmiany,
a zwraca nowe pola z listą różnic. Ostateczną kontrolę poprawności wykonuje `danaco-code-cli zloz` na kandydacie (`config_nakladka`).
"""

import copy
import json
from typing import Any

from .config_katalog import MAKS_SEKCJI_ZNAKOW, OPISY_SEKCJI, SEKCJE_TRESCI
from .uwierzytelnianie import BladAkcji

NAZWA_PLIKU_MIEJSCA = "miejsce.json"


def _zle(opis: str) -> BladAkcji:
    return BladAkcji("zle-zadanie", opis)


def pobierz(pola: dict[str, Any], sciezka: str) -> Any:
    biezacy: Any = pola
    for czesc in sciezka.split("."):
        if not isinstance(biezacy, dict) or czesc not in biezacy:
            return None
        biezacy = biezacy[czesc]
    return biezacy


def _ustaw(pola: dict[str, Any], sciezka: str, wartosc: Any) -> None:
    czesci = sciezka.split(".")
    biezacy = pola
    for czesc in czesci[:-1]:
        if not isinstance(biezacy.get(czesc), dict):
            biezacy[czesc] = {}
        biezacy = biezacy[czesc]
    biezacy[czesci[-1]] = wartosc


def _usun(pola: dict[str, Any], sciezka: str) -> None:
    czesci = sciezka.split(".")
    biezacy: Any = pola
    for czesc in czesci[:-1]:
        biezacy = biezacy.get(czesc) if isinstance(biezacy, dict) else None
    if isinstance(biezacy, dict):
        biezacy.pop(czesci[-1], None)


def _wartosci_opcji(opis: dict[str, Any]) -> list[str]:
    return [o["wartosc"] for o in opis.get("opcje", [])]


def sprawdz_wartosc(opis: dict[str, Any], wartosc: Any) -> Any:
    """Wartość pola zgodna z jego opisem (typ, lista wyboru, granice) albo `BladAkcji` z opisem po polsku."""
    pole, etykieta = opis["pole"], opis["etykieta"]
    if wartosc is None:
        if opis.get("pusty_dozwolony") or (opis["typ"] == "tekst" and pole != "nazwa"):
            return None
        raise _zle(f"Pole „{etykieta}” nie może być puste.")
    if opis["typ"] == "tekst":
        if not isinstance(wartosc, str):
            raise _zle(f"Pole „{etykieta}” musi być tekstem.")
        tekst = wartosc.replace("\r\n", "\n").strip() if opis.get("wielowierszowy") else " ".join(wartosc.split())
        if len(tekst) > opis.get("maks", 200):
            raise _zle(f"Pole „{etykieta}” może mieć najwyżej {opis.get('maks', 200)} znaków.")
        if not tekst and pole == "nazwa":
            raise _zle(f"Pole „{etykieta}” nie może być puste.")
        return tekst or None
    if opis["typ"] == "logiczny":
        if not isinstance(wartosc, bool):
            raise _zle(f"Pole „{etykieta}” przyjmuje wartość tak albo nie.")
        return wartosc
    if opis["typ"] == "liczba":
        if isinstance(wartosc, bool) or not isinstance(wartosc, int) or not opis["min"] <= wartosc <= opis["max"]:
            raise _zle(f"Pole „{etykieta}” musi być liczbą całkowitą od {opis['min']} do {opis['max']}.")
        return wartosc
    dozwolone = _wartosci_opcji(opis)
    if opis["typ"] == "wybor":
        if not isinstance(wartosc, str) or wartosc not in dozwolone:
            raise _zle(f"Pole „{etykieta}”: wybierz jedną z wartości z listy.")
        return wartosc
    if opis["typ"] == "wielokrotny":
        if not isinstance(wartosc, list) or not all(isinstance(w, str) for w in wartosc):
            raise _zle(f"Pole „{etykieta}” musi być listą wartości z katalogu.")
        if len(set(wartosc)) != len(wartosc):
            raise _zle(f"Pole „{etykieta}”: wartości nie mogą się powtarzać.")
        obce = [w for w in wartosc if w not in dozwolone]
        if obce:
            raise _zle(f"Pole „{etykieta}”: wartości spoza katalogu opcji: {', '.join(obce[:5])}.")
        if opis.get("wymagane") and not wartosc:
            raise _zle(f"Pole „{etykieta}” nie może być puste.")
        return wartosc if opis.get("kolejnosc") else sorted(wartosc, key=dozwolone.index)
    raise _zle(f"Pole „{etykieta}” ma nieobsługiwany typ.")


def zastosuj_pola(pola: dict[str, Any], zmiany: Any, opisy_pol: list[dict[str, Any]], modele: list[dict[str, Any]]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Nowe pola miejsca i lista różnic `{pole, etykieta, bylo, jest}`; zmiana pola nieedytowalnego albo spoza opisu jest odrzucana w całości."""
    if not isinstance(zmiany, dict):
        raise _zle("Zmiany pól muszą być obiektem {pole: wartość}.")
    opisy = {o["pole"]: o for o in opisy_pol}
    nowe = copy.deepcopy(pola)
    roznice: list[dict[str, Any]] = []
    for sciezka, surowa in zmiany.items():
        opis = opisy.get(sciezka)
        if opis is None:
            raise _zle(f"Pole „{sciezka}” nie istnieje w opisie miejsca.")
        if not opis["edytowalne"]:
            raise odmowa_nieedytowalnego(opis)
        wartosc = sprawdz_wartosc(opis, surowa)
        bylo = pobierz(nowe, sciezka)
        if bylo == wartosc:
            continue
        if wartosc is None:
            _usun(nowe, sciezka)
        else:
            _ustaw(nowe, sciezka, wartosc)
        roznice.append({"pole": sciezka, "etykieta": opis["etykieta"], "bylo": bylo, "jest": wartosc})
    model = next((m for m in modele if m["wartosc"] == nowe.get("model")), None)
    if model is not None and nowe.get("wysilek") and nowe["wysilek"] not in model["wysilki"]:
        raise _zle(f"Wysiłek „{nowe['wysilek']}” nie jest dostępny dla modelu {nowe['model']}.")
    return nowe, roznice


def odmowa_nieedytowalnego(opis: dict[str, Any]) -> BladAkcji:
    return BladAkcji("cel-niedozwolony", f"Pole „{opis['etykieta']}” nie jest teraz edytowalne: {opis['powod']}")


def serializuj_miejsce(pola: dict[str, Any]) -> str:
    """Plik miejsca w układzie repozytorium: każde pole najwyższego poziomu w osobnym wierszu, wartości w jednej linii."""
    wiersze = [f"  {json.dumps(k, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False)}" for k, v in pola.items()]
    return "{\n" + ",\n".join(wiersze) + "\n}\n"


def sprawdz_tresc_sekcji(sekcja: str, tresc: Any) -> str:
    if sekcja not in SEKCJE_TRESCI:
        raise _zle(f"Nie ma sekcji „{sekcja}”. Sekcje: {', '.join(SEKCJE_TRESCI)}.")
    if not isinstance(tresc, str):
        raise _zle(f"Treść sekcji „{sekcja}” musi być tekstem.")
    tekst = tresc.replace("\r\n", "\n").replace("\r", "\n").strip()
    if "\0" in tekst:
        raise _zle(f"Treść sekcji „{sekcja}” zawiera niedozwolone znaki.")
    if len(tekst) > MAKS_SEKCJI_ZNAKOW:
        raise _zle(f"Sekcja „{OPISY_SEKCJI[sekcja][0]}” może mieć najwyżej {MAKS_SEKCJI_ZNAKOW} znaków.")
    for wiersz in tekst.splitlines():
        if wiersz.startswith("# ") or wiersz.startswith(">"):
            raise _zle(
                f"Sekcja „{OPISY_SEKCJI[sekcja][0]}”: wiersze zaczynające się od „# ” i od „>” są częścią szkieletu sekcji i nie trafiają do instrukcji modelu. "
                "Zmień ich początek (np. nagłówek poziomu drugiego „## ”)."
            )
    return tekst


def zloz_plik_sekcji(sekcja: str, istniejacy: str | None, tresc: str) -> str:
    """Plik `tresc/<sekcja>.md`: zachowany nagłówek i opis szkieletu, pod nimi treść właściciela."""
    naglowek: list[str] = []
    for wiersz in (istniejacy or "").splitlines():
        if wiersz.startswith("# ") or wiersz.startswith(">") or (not wiersz.strip() and naglowek):
            naglowek.append(wiersz)
        else:
            break
    if not any(w.startswith("# ") for w in naglowek):
        naglowek = [f"# {OPISY_SEKCJI[sekcja][0]}", "", f"> {OPISY_SEKCJI[sekcja][1]}"]
    while naglowek and not naglowek[-1].strip():
        naglowek.pop()
    return "\n".join(naglowek) + "\n" + (f"\n{tresc}\n" if tresc else "")
