"""Manifest interfejsu (`szablon/manifest.json`): jedno źródło kolejności arkuszy, modułów i kontenerów oraz składu pakietów na żądanie.

Wpisy arkuszy i modułów to nazwy komponentów (`komponent:<nazwa>`, rozwiązywane przez katalog komponentów na `komponenty/<…>/<nazwa>.css`
albo `.js`) albo ścieżki plików spoza komponentów względem katalogu szablonu (`style/motyw.css`, `wspolne/uruchomienie.js`). Kolejność
arkuszy jest kolejnością kaskady CSS (przy równej specyficzności wygrywa późniejszy), kolejność modułów — kolejnością wczytywania w jednym
skrypcie strony. Pole `grupa` przypisuje każdy komponent do jednej z grup z `GRUPY` (układ docelowy katalogów `komponenty/<grupa>/<nazwa>/`;
dziś katalogi leżą płasko, a grupa istnieje tylko w manifeście i w `komponenty/README.md`). Z manifestu korzystają: składanie strony
(`interfejs/skladanie.py`), generator wpisów `index.html` (`narzedzia/interfejs/generuj_index.py`), generator README komponentów
(`narzedzia/interfejs/readme_komponentow.py`) i testy kontraktowe (`testy/kontraktowe/kontrakt/kaskada.json`).
"""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import katalog_komponentow
from .katalog_komponentow import Komponent

NAZWA_MANIFESTU = "manifest.json"
PRZEDROSTEK_KOMPONENTU = "komponent:"
WERSJA = 1
POLA = ("wersja", "arkusze", "moduly", "kontenery", "pakiety_na_zadanie", "zaleznosci_kaskady", "grupa")
# Grupy komponentów w kolejności z `komponenty/README.md` (projekt architektury, rozdz. D.1): nazwa grupy to nazwa jej przyszłego katalogu.
GRUPY = (
    "podstawa", "szkielet", "wlasciciel", "serwery", "obszary", "pliki", "terminal", "asystent", "poczta", "strony", "odwiedziny",
    "repozytorium-konfiguracji", "konfiguracja-code-cli", "narzedzia",
)
# Kontenery będące samym punktem montowania wypełnianym przez skrypt, bez katalogu komponentu (dziś komunikaty dla czytnika ekranu).
KONTENERY_BEZ_KOMPONENTU = frozenset({"ogloszenie"})


class BladManifestu(ValueError):
    """Szablon strony jest uszkodzony: manifest nie daje się odczytać albo wskazuje nieistniejące komponenty i pliki."""


@dataclass(frozen=True)
class Manifest:
    """Treść manifestu po sprawdzeniu kształtu, przed rozwiązaniem nazw na pliki."""

    wersja: int
    arkusze: tuple[str, ...]
    moduly: tuple[str, ...]
    kontenery: tuple[str, ...]
    pakiety_na_zadanie: dict[str, tuple[str, ...]]
    zaleznosci_kaskady: tuple[tuple[str, str], ...]
    grupa: dict[str, str]


@dataclass(frozen=True)
class RozwiazanyManifest:
    """Manifest z nazwami zamienionymi na ścieżki plików względem katalogu szablonu (komponenty bez arkusza albo modułu pominięte)."""

    manifest: Manifest
    komponenty: dict[str, Komponent]
    arkusze: tuple[str, ...]
    moduly: tuple[str, ...]
    pakiety: dict[str, tuple[str, ...]]

    def komponenty_w_grupach(self) -> dict[str, tuple[str, ...]]:
        """Grupa → nazwy jej komponentów (alfabetycznie); każda grupa z `GRUPY` jest kluczem, także pusta."""
        wynik: dict[str, list[str]] = {grupa: [] for grupa in GRUPY}
        for nazwa, grupa in self.manifest.grupa.items():
            wynik[grupa].append(nazwa)
        return {grupa: tuple(sorted(nazwy)) for grupa, nazwy in wynik.items()}


def _lista_tekstow(dane: Any, pole: str) -> tuple[str, ...]:
    if not isinstance(dane, list) or not all(isinstance(w, str) and w for w in dane):
        raise BladManifestu(f"Szablon strony jest uszkodzony: pole „{pole}” manifestu musi być listą niepustych tekstów.")
    return tuple(dane)


def wczytaj(korzen: Path) -> Manifest:
    """Manifest z `korzen/manifest.json` po sprawdzeniu kształtu pól (bez sprawdzania istnienia komponentów — robi to `rozwiaz`)."""
    sciezka = korzen / NAZWA_MANIFESTU
    try:
        dane = json.loads(sciezka.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise BladManifestu(f"Szablon strony jest uszkodzony: brak pliku {NAZWA_MANIFESTU} w {korzen}.") from None
    except ValueError as blad:
        raise BladManifestu(f"Szablon strony jest uszkodzony: {NAZWA_MANIFESTU} nie jest poprawnym JSON ({blad}).") from None
    if not isinstance(dane, dict) or tuple(dane) != POLA:
        raise BladManifestu(f"Szablon strony jest uszkodzony: {NAZWA_MANIFESTU} musi mieć dokładnie pola {', '.join(POLA)} w tej kolejności.")
    if dane["wersja"] != WERSJA:
        raise BladManifestu(f"Szablon strony jest uszkodzony: nieznana wersja manifestu {dane['wersja']!r} (obsługiwana: {WERSJA}).")
    pakiety = dane["pakiety_na_zadanie"]
    if not isinstance(pakiety, dict) or not all(isinstance(n, str) and n for n in pakiety):
        raise BladManifestu("Szablon strony jest uszkodzony: pole „pakiety_na_zadanie” manifestu musi być słownikiem nazwa pakietu → lista komponentów.")
    zaleznosci = dane["zaleznosci_kaskady"]
    if not isinstance(zaleznosci, list) or not all(isinstance(p, list) and len(p) == 2 and all(isinstance(n, str) and n for n in p) for p in zaleznosci):
        raise BladManifestu("Szablon strony jest uszkodzony: pole „zaleznosci_kaskady” manifestu to lista par [rozszerzający, rozszerzany].")
    grupa = dane["grupa"]
    if not isinstance(grupa, dict) or not all(isinstance(k, str) and isinstance(w, str) for k, w in grupa.items()):
        raise BladManifestu("Szablon strony jest uszkodzony: pole „grupa” manifestu to słownik komponent → grupa.")
    nieznane_grupy = sorted({w for w in grupa.values() if w not in GRUPY})
    if nieznane_grupy:
        raise BladManifestu(f"Szablon strony jest uszkodzony: pole „grupa” manifestu zawiera nieznane grupy: {', '.join(nieznane_grupy)} (dozwolone: {', '.join(GRUPY)}).")
    for pole in ("arkusze", "moduly"):
        wpisy = _lista_tekstow(dane[pole], pole)
        powtorzone = sorted({w for w in wpisy if wpisy.count(w) > 1})
        if powtorzone:
            raise BladManifestu(f"Szablon strony jest uszkodzony: powtórzone wpisy w polu „{pole}” manifestu: {', '.join(powtorzone)}.")
    kontenery = _lista_tekstow(dane["kontenery"], "kontenery")
    if len(set(kontenery)) != len(kontenery):
        raise BladManifestu("Szablon strony jest uszkodzony: powtórzone nazwy w polu „kontenery” manifestu.")
    return Manifest(
        wersja=WERSJA, arkusze=_lista_tekstow(dane["arkusze"], "arkusze"), moduly=_lista_tekstow(dane["moduly"], "moduly"), kontenery=kontenery,
        pakiety_na_zadanie={nazwa: _lista_tekstow(lista, f"pakiety_na_zadanie.{nazwa}") for nazwa, lista in pakiety.items()},
        zaleznosci_kaskady=tuple((p[0], p[1]) for p in zaleznosci), grupa=dict(grupa),
    )


def nazwa_komponentu(wpis: str) -> str | None:
    """Nazwa komponentu z wpisu `komponent:<nazwa>`; None dla wpisu będącego ścieżką pliku."""
    return wpis[len(PRZEDROSTEK_KOMPONENTU):] if wpis.startswith(PRZEDROSTEK_KOMPONENTU) else None


def _sciezki(wpisy: tuple[str, ...], rozszerzenie: str, komponenty: dict[str, Komponent], korzen: Path, pole: str) -> tuple[str, ...]:
    wynik: list[str] = []
    for wpis in wpisy:
        nazwa = nazwa_komponentu(wpis)
        if nazwa is None:
            if not wpis.endswith(rozszerzenie) or not (korzen / wpis).is_file() or ".." in Path(wpis).parts or wpis.startswith("/"):
                raise BladManifestu(f"Szablon strony jest uszkodzony: wpis „{wpis}” w polu „{pole}” manifestu nie wskazuje pliku {rozszerzenie} w katalogu szablonu.")
            wynik.append(wpis)
            continue
        if nazwa not in komponenty:
            raise BladManifestu(f"Szablon strony jest uszkodzony: manifest wskazuje nieznany komponent „{nazwa}” (pole „{pole}”).")
        sciezka = komponenty[nazwa].sciezka_wzgledna(korzen, rozszerzenie)
        if sciezka is not None:
            wynik.append(sciezka)
    return tuple(wynik)


def rozwiaz(korzen: Path, manifest: Manifest | None = None) -> RozwiazanyManifest:
    """Manifest z katalogiem komponentów i ścieżkami plików: arkusze (`.css`), moduły (`.js`), pakiety na żądanie (`.js` każdego komponentu).

    Nieznany komponent, kontener bez komponentu albo para kaskady z nieznanym komponentem to `BladManifestu`."""
    manifest = manifest or wczytaj(korzen)
    komponenty = katalog_komponentow.zbuduj(korzen)
    nazwy = (*(k for k in manifest.kontenery if k not in KONTENERY_BEZ_KOMPONENTU), *(n for para in manifest.zaleznosci_kaskady for n in para), *manifest.grupa)
    nieznane = sorted({n for n in nazwy if n not in komponenty})
    if nieznane:
        raise BladManifestu(f"Szablon strony jest uszkodzony: manifest wskazuje nieznane komponenty: {', '.join(nieznane)}.")
    bez_grupy = sorted(set(komponenty) - set(manifest.grupa))
    if bez_grupy:
        raise BladManifestu(f"Szablon strony jest uszkodzony: komponenty bez grupy w polu „grupa” manifestu: {', '.join(bez_grupy)}.")
    w_obcej_grupie = sorted(f"{n} (katalog w grupie {k.grupa_katalogu}, manifest: {manifest.grupa[n]})" for n, k in komponenty.items() if k.grupa_katalogu not in (None, manifest.grupa[n]))
    if w_obcej_grupie:
        raise BladManifestu(f"Szablon strony jest uszkodzony: komponent leży w katalogu innej grupy niż w manifeście: {'; '.join(w_obcej_grupie)}.")
    pakiety = {nazwa: _sciezki(tuple(PRZEDROSTEK_KOMPONENTU + k for k in lista), ".js", komponenty, korzen, f"pakiety_na_zadanie.{nazwa}")
               for nazwa, lista in manifest.pakiety_na_zadanie.items()}
    return RozwiazanyManifest(
        manifest=manifest, komponenty=komponenty,
        arkusze=_sciezki(manifest.arkusze, ".css", komponenty, korzen, "arkusze"),
        moduly=_sciezki(manifest.moduly, ".js", komponenty, korzen, "moduly"),
        pakiety=pakiety,
    )
