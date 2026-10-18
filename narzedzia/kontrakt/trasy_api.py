"""Ekstraktor kontraktu tras API z `serwer.py` — analiza drzewa składni (`ast`), bez importowania programu.

Dla każdej trasy z tablicy `Obsluga._trasy()` (wpisy proste, `lambda`, `partial(self._x, "o")`, rozwinięcia `**{...}` po listach stałych,
`**danaco_too.trasy(self)` czytane z `danaco_too.py`, pliki aplikacji z `aplikacja.PLIKI`) ekstraktor śledzi treść metody obsługi
i wołanych przez nią pomocników (`_zadanie_akcji`, `_pliki_zalogowany`, `_profil_zalogowany`, `_terminal_zadanie`, …) z podstawionymi
argumentami i wyznacza:

| Klucz | Znaczenie |
|---|---|
| `metoda`, `sciezka` | para z tablicy tras (kontrakt zewnętrzny) |
| `obsluga` | nazwa metody obsługi w `serwer.py` (informacyjnie; `danaco_too._obsluz` dla tras Danaco Too) |
| `sesja` | `BRAK` (bez sprawdzenia sesji), `WYMAGANA` (`_wymagaj_sesji(aktywnosc=True)` — przedłuża sesję), `WYMAGANA_BEZ_PRZEDLUZENIA` (`aktywnosc=False`), `ZALOGOWANY_OPCJONALNIE` (`_zalogowany(aktywnosc=True)`: narzędzia lokalne z 127.0.0.1 bez sesji przechodzą), `ZALOGOWANY_OPCJONALNIE_BEZ_PRZEDLUZENIA` (`_zalogowany(aktywnosc=False)`) |
| `zrodlo_strony` | trasa sprawdza nagłówek `Origin` (`_sprawdz_zrodlo_post`) |
| `tresc` | `json` (treść czytana przez `_tresc_json`), `surowa` (bajty czytane przez trasę z limitem), `strumien` (treść przekazywana dalej bez limitu w usłudze), `brak` (treść nieczytana) |
| `maks_tresci_b` | limit długości treści w bajtach (stała z kodu) albo `null` |
| `dowody` | konto próbne (rola „dowody”) może wywołać trasę (`trasa_dla_dowodow`) |
| `tylko_z_sasiada` | trasa przyjmuje żądania wyłącznie z adresów sąsiadów (`adresy_sasiadow`), nigdy przez Caddy |

Użycie (z korzenia repozytorium): `python3 narzedzia/kontrakt/trasy_api.py [--zapisz | --sprawdz]`; bez opcji wypisuje JSON na standardowe wyjście.
"""

import ast
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

KORZEN_REPOZYTORIUM = Path(__file__).resolve().parents[2]
KATALOG_PAKIETU = KORZEN_REPOZYTORIUM / "app" / "danaco_diagnostic"
PLIK_SERWERA = KATALOG_PAKIETU / "serwer.py"
PLIK_KONTRAKTU = KORZEN_REPOZYTORIUM / "app" / "testy" / "kontraktowe" / "kontrakt" / "trasy-api.json"
KLASA_OBSLUGI = "Obsluga"
METODA_TRAS = "_trasy"
# Nazwy, pod którymi metody obsługi widzą obiekt żądania (w `danaco_too._obsluz` jest nim parametr `handler`).
ODBIORCY = frozenset({"self", "handler"})
SESJA_BRAK = "BRAK"
PRZEDLUZENIE = {True: "WYMAGANA", False: "WYMAGANA_BEZ_PRZEDLUZENIA"}
OPCJONALNA = {True: "ZALOGOWANY_OPCJONALNIE", False: "ZALOGOWANY_OPCJONALNIE_BEZ_PRZEDLUZENIA"}
MAKS_GLEBOKOSC = 12


class BladEkstrakcji(Exception):
    pass


class Nieznane:
    """Wartość, której nie da się wyliczyć statycznie (np. wynik wywołania w czasie działania)."""

    def __repr__(self) -> str:
        return "NIEZNANE"


NIEZNANE = Nieznane()


# --- moduły i stałe ---------------------------------------------------------------------------------------------


class Modul:
    """Plik źródłowy pakietu: stałe modułu, importy, funkcje i klasy; stałe liczone z literałów i prostych działań."""

    def __init__(self, sciezka: Path, pakiet: Path) -> None:
        self.sciezka = sciezka
        self.pakiet = pakiet
        self.drzewo = ast.parse(sciezka.read_text(encoding="utf-8"), filename=str(sciezka))
        self.przypisania: dict[str, ast.expr] = {}
        self.importy: dict[str, tuple[str, str | None]] = {}  # nazwa lokalna → (nazwa modułu względem pakietu, nazwa w module albo None dla całego modułu)
        self.funkcje: dict[str, ast.FunctionDef] = {}
        self.klasy: dict[str, ast.ClassDef] = {}
        for wezel in self.drzewo.body:
            if isinstance(wezel, ast.Assign) and len(wezel.targets) == 1 and isinstance(wezel.targets[0], ast.Name):
                self.przypisania[wezel.targets[0].id] = wezel.value
            elif isinstance(wezel, ast.AnnAssign) and isinstance(wezel.target, ast.Name) and wezel.value is not None:
                self.przypisania[wezel.target.id] = wezel.value
            elif isinstance(wezel, ast.ImportFrom) and wezel.level >= 1:
                # Nazwa modułu względem korzenia pakietu: import względny liczy się od podpakietu, w którym leży plik.
                try:
                    polozenie = list(sciezka.parent.relative_to(pakiet).parts)
                except ValueError:
                    polozenie = []
                katalog = polozenie[:max(0, len(polozenie) - (wezel.level - 1))]
                baza = ".".join([*katalog, *((wezel.module or "").split(".") if wezel.module else [])])
                for alias in wezel.names:
                    if wezel.module:
                        self.importy[alias.asname or alias.name] = (baza, alias.name)
                    else:
                        self.importy[alias.asname or alias.name] = (".".join([*katalog, alias.name]), None)
            elif isinstance(wezel, ast.FunctionDef):
                self.funkcje[wezel.name] = wezel
            elif isinstance(wezel, ast.ClassDef):
                self.klasy[wezel.name] = wezel
        self._pamiec: dict[str, Any] = {}

    def modul_pakietu(self, nazwa: str) -> "Modul":
        czesci = nazwa.split(".")
        kandydaci = [self.pakiet.joinpath(*czesci).with_suffix(".py"), self.pakiet.joinpath(*czesci, "__init__.py")]
        for kandydat in kandydaci:
            if kandydat.is_file():
                return wczytaj_modul(kandydat, self.pakiet)
        raise BladEkstrakcji(f"{self.sciezka.name}: nie znaleziono modułu pakietu „{nazwa}”.")

    def stala(self, nazwa: str) -> Any:
        """Wartość stałej modułu (także importowanej z innego modułu pakietu) albo NIEZNANE."""
        if nazwa in self._pamiec:
            return self._pamiec[nazwa]
        wynik: Any = NIEZNANE
        if nazwa in self.przypisania:
            wynik = self.wylicz(self.przypisania[nazwa], {})
        elif nazwa in self.importy:
            modul, element = self.importy[nazwa]
            if element is not None:
                wynik = self.modul_pakietu(modul).stala(element)
        self._pamiec[nazwa] = wynik
        return wynik

    def atrybut_modulu(self, nazwa_modulu: str, atrybut: str) -> Any:
        """Stała `modul.ATRYBUT`, gdy `modul` jest zaimportowany jako cały moduł pakietu (`from . import modul`)."""
        wpis = self.importy.get(nazwa_modulu)
        if wpis is None or wpis[1] is not None:
            return NIEZNANE
        return self.modul_pakietu(wpis[0]).stala(atrybut)

    def wylicz(self, wezel: ast.expr, srodowisko: dict[str, Any]) -> Any:
        """Wartość wyrażenia: literały, działania na liczbach i tekstach, nazwy ze środowiska i stałe modułu; inaczej NIEZNANE."""
        if isinstance(wezel, ast.Constant):
            return wezel.value
        if isinstance(wezel, ast.Name):
            if wezel.id in srodowisko:
                return srodowisko[wezel.id]
            return self.stala(wezel.id)
        if isinstance(wezel, ast.Attribute) and isinstance(wezel.value, ast.Name):
            return self.atrybut_modulu(wezel.value.id, wezel.attr)
        if isinstance(wezel, (ast.Tuple, ast.List, ast.Set)):
            elementy = [self.wylicz(e, srodowisko) for e in wezel.elts]
            if any(e is NIEZNANE for e in elementy):
                return NIEZNANE
            return tuple(elementy) if isinstance(wezel, ast.Tuple) else list(elementy) if isinstance(wezel, ast.List) else set(elementy)
        if isinstance(wezel, ast.Dict):
            klucze = [self.wylicz(k, srodowisko) if k is not None else NIEZNANE for k in wezel.keys]
            wartosci = [self.wylicz(w, srodowisko) for w in wezel.values]
            if any(k is NIEZNANE for k in klucze) or any(w is NIEZNANE for w in wartosci):
                return NIEZNANE
            return dict(zip(klucze, wartosci, strict=True))
        if isinstance(wezel, ast.Call) and isinstance(wezel.func, ast.Name) and wezel.func.id in ("frozenset", "set", "tuple", "list", "dict") and len(wezel.args) <= 1 and not wezel.keywords:
            argument = self.wylicz(wezel.args[0], srodowisko) if wezel.args else ()
            if argument is NIEZNANE:
                return NIEZNANE
            return {"frozenset": frozenset, "set": set, "tuple": tuple, "list": list, "dict": dict}[wezel.func.id](argument)
        if isinstance(wezel, ast.BinOp):
            lewa, prawa = self.wylicz(wezel.left, srodowisko), self.wylicz(wezel.right, srodowisko)
            if lewa is NIEZNANE or prawa is NIEZNANE:
                return NIEZNANE
            dzialania = {ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b, ast.Mult: lambda a, b: a * b, ast.FloorDiv: lambda a, b: a // b}
            dzialanie = dzialania.get(type(wezel.op))
            return dzialanie(lewa, prawa) if dzialanie else NIEZNANE
        if isinstance(wezel, ast.UnaryOp) and isinstance(wezel.op, ast.Not):
            wartosc = self.wylicz(wezel.operand, srodowisko)
            return NIEZNANE if wartosc is NIEZNANE else not wartosc
        if isinstance(wezel, ast.BoolOp):
            wartosci = [self.wylicz(w, srodowisko) for w in wezel.values]
            if any(w is NIEZNANE for w in wartosci):
                return NIEZNANE
            return all(wartosci) if isinstance(wezel.op, ast.And) else any(wartosci)
        if isinstance(wezel, ast.Compare) and len(wezel.ops) == 1:
            lewa, prawa = self.wylicz(wezel.left, srodowisko), self.wylicz(wezel.comparators[0], srodowisko)
            if lewa is NIEZNANE or prawa is NIEZNANE:
                return NIEZNANE
            porownania = {
                ast.Eq: lambda a, b: a == b, ast.NotEq: lambda a, b: a != b, ast.Is: lambda a, b: a is b, ast.IsNot: lambda a, b: a is not b,
                ast.In: lambda a, b: a in b, ast.NotIn: lambda a, b: a not in b,
            }
            porownanie = porownania.get(type(wezel.ops[0]))
            try:
                return porownanie(lewa, prawa) if porownanie else NIEZNANE
            except TypeError:
                return NIEZNANE
        return NIEZNANE


_moduly: dict[Path, Modul] = {}


def _cel_aliasu(sciezka: Path) -> Path | None:
    """Prawdziwy plik modułu, gdy `sciezka` to alias tożsamościowy (`sys.modules[__name__] = _modul`, `from .domeny.x import y as _modul`); inaczej None."""
    try:
        tekst = sciezka.read_text(encoding="utf-8")
    except OSError:
        return None
    if "sys.modules[__name__]" not in tekst:
        return None
    for wezel in ast.parse(tekst, filename=str(sciezka)).body:
        if isinstance(wezel, ast.ImportFrom) and wezel.level >= 1 and any(a.asname == "_modul" for a in wezel.names):
            katalog = sciezka.parent
            for _ in range(wezel.level - 1):
                katalog = katalog.parent
            nazwa = next(a.name for a in wezel.names if a.asname == "_modul")
            baza = katalog.joinpath(*(wezel.module or "").split(".")) if wezel.module else katalog
            for kandydat in (baza / f"{nazwa}.py", baza / nazwa / "__init__.py"):
                if kandydat.is_file():
                    return kandydat
    return None


def wczytaj_modul(sciezka: Path, pakiet: Path) -> Modul:
    sciezka = sciezka.resolve()
    cel = _cel_aliasu(sciezka)
    if cel is not None:
        sciezka = cel.resolve()
    if sciezka not in _moduly:
        _moduly[sciezka] = Modul(sciezka, pakiet)
    return _moduly[sciezka]


# --- analiza metody obsługi -----------------------------------------------------------------------------------------


@dataclass
class Analiza:
    sesja: set[str] = field(default_factory=set)
    zrodlo_strony: bool = False
    tresc: set[str] = field(default_factory=set)
    maks_tresci_b: set[int] = field(default_factory=set)
    tylko_z_sasiada: bool = False
    uwagi: list[str] = field(default_factory=list)


def _nazwa_wywolania(wezel: ast.Call) -> tuple[str | None, str | None]:
    """(odbiorca, metoda) dla `self._x(...)`/`handler._x(...)`, (None, nazwa) dla `nazwa(...)`, (None, None) dla pozostałych."""
    if isinstance(wezel.func, ast.Attribute) and isinstance(wezel.func.value, ast.Name) and wezel.func.value.id in ODBIORCY:
        return wezel.func.value.id, wezel.func.attr
    if isinstance(wezel.func, ast.Name):
        return None, wezel.func.id
    return None, None


def _powiaz_argumenty(definicja: ast.FunctionDef, wywolanie: ast.Call, modul: Modul, srodowisko: dict[str, Any], pomin_pierwszy: bool,
                      modul_definicji: Modul | None = None) -> dict[str, Any]:
    """Środowisko wywołanej funkcji: argumenty pozycyjne i nazwane z wywołania (liczone w module wywołującego), reszta z wartości
    domyślnych definicji (liczonych w module definicji)."""
    parametry = [a.arg for a in definicja.args.args][1 if pomin_pierwszy else 0:] + [a.arg for a in definicja.args.kwonlyargs]
    pozycyjne = [a.arg for a in definicja.args.args][1 if pomin_pierwszy else 0:]
    domyslne = dict(zip(pozycyjne[len(pozycyjne) - len(definicja.args.defaults):], definicja.args.defaults, strict=True))
    for parametr, wartosc in zip(definicja.args.kwonlyargs, definicja.args.kw_defaults, strict=True):
        if wartosc is not None:
            domyslne[parametr.arg] = wartosc
    nowe: dict[str, Any] = {}
    for parametr, argument in zip(pozycyjne, wywolanie.args, strict=False):
        nowe[parametr] = modul.wylicz(argument, srodowisko)
    for slowo in wywolanie.keywords:
        if slowo.arg is not None:
            nowe[slowo.arg] = modul.wylicz(slowo.value, srodowisko)
    for parametr in parametry:
        if parametr not in nowe:
            nowe[parametr] = (modul_definicji or modul).wylicz(domyslne[parametr], {}) if parametr in domyslne else NIEZNANE
    return nowe


def _argument(wywolanie: ast.Call, definicja: ast.FunctionDef | None, nazwa: str, pozycja: int, modul: Modul, srodowisko: dict[str, Any],
              modul_definicji: Modul) -> Any:
    """Wartość argumentu `nazwa` (pozycyjnie `pozycja` licząc bez `self`) wywołania; domyślna z definicji metody (w jej module), gdy brak."""
    for slowo in wywolanie.keywords:
        if slowo.arg == nazwa:
            return modul.wylicz(slowo.value, srodowisko)
    if len(wywolanie.args) > pozycja:
        return modul.wylicz(wywolanie.args[pozycja], srodowisko)
    if definicja is not None:
        argumenty = [a.arg for a in definicja.args.args][1:]
        domyslne = dict(zip(argumenty[len(argumenty) - len(definicja.args.defaults):], definicja.args.defaults, strict=True))
        if nazwa in domyslne:
            return modul_definicji.wylicz(domyslne[nazwa], {})
    return NIEZNANE


class Sledzenie:
    """Przechodzi treść metody obsługi i pomocników klasy `Obsluga`, zbierając sprawdzenia sesji, źródła i odczyt treści."""

    def __init__(self, serwer: Modul) -> None:
        self.serwer = serwer
        klasa = serwer.klasy[KLASA_OBSLUGI]
        self.metody: dict[str, ast.FunctionDef] = {w.name: w for w in klasa.body if isinstance(w, ast.FunctionDef)}

    def analizuj(self, metoda: str, srodowisko: dict[str, Any], modul: Modul | None = None, funkcja: ast.FunctionDef | None = None) -> Analiza:
        wynik = Analiza()
        if funkcja is None:
            funkcja = self.metody[metoda]
        self._blok(funkcja.body, srodowisko, modul or self.serwer, wynik, 0)
        return wynik

    def _blok(self, instrukcje: list[ast.stmt], srodowisko: dict[str, Any], modul: Modul, wynik: Analiza, glebokosc: int) -> bool:
        """Przechodzi instrukcje bloku; True, gdy blok na pewno kończy funkcję (`return`/`raise`), więc dalsze instrukcje się nie wykonają."""
        for instrukcja in instrukcje:
            if self._instrukcja(instrukcja, srodowisko, modul, wynik, glebokosc):
                return True
        return False

    def _instrukcja(self, instrukcja: ast.stmt, srodowisko: dict[str, Any], modul: Modul, wynik: Analiza, glebokosc: int) -> bool:
        if isinstance(instrukcja, ast.If):
            self._wyrazenie(instrukcja.test, srodowisko, modul, wynik, glebokosc)
            warunek = modul.wylicz(instrukcja.test, srodowisko)
            if warunek is NIEZNANE:
                konczy_tak = self._blok(instrukcja.body, srodowisko, modul, wynik, glebokosc)
                konczy_nie = self._blok(instrukcja.orelse, srodowisko, modul, wynik, glebokosc)
                return konczy_tak and konczy_nie
            return self._blok(instrukcja.body if warunek else instrukcja.orelse, srodowisko, modul, wynik, glebokosc)
        if isinstance(instrukcja, ast.Try):
            konczy = self._blok(instrukcja.body, srodowisko, modul, wynik, glebokosc)
            for obsluga in instrukcja.handlers:
                konczy = self._blok(obsluga.body, srodowisko, modul, wynik, glebokosc) and konczy
            self._blok(instrukcja.orelse, srodowisko, modul, wynik, glebokosc)
            return self._blok(instrukcja.finalbody, srodowisko, modul, wynik, glebokosc) or konczy
        if isinstance(instrukcja, (ast.With, ast.For, ast.While)):
            naglowki = [element.context_expr for element in instrukcja.items] if isinstance(instrukcja, ast.With) \
                else [instrukcja.iter] if isinstance(instrukcja, ast.For) else [instrukcja.test]
            for wyrazenie in naglowki:
                self._wyrazenie(wyrazenie, srodowisko, modul, wynik, glebokosc)
            konczy = self._blok(instrukcja.body, srodowisko, modul, wynik, glebokosc)
            self._blok(getattr(instrukcja, "orelse", []), srodowisko, modul, wynik, glebokosc)
            return konczy and isinstance(instrukcja, ast.With)
        if isinstance(instrukcja, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return False  # funkcje lokalne (np. `parametr` w `_pliki_wyslij`) nie zmieniają kontroli dostępu trasy
        for wezel in ast.iter_child_nodes(instrukcja):
            if isinstance(wezel, ast.expr):
                self._wyrazenie(wezel, srodowisko, modul, wynik, glebokosc)
        return isinstance(instrukcja, (ast.Return, ast.Raise))

    def _wyrazenie(self, wyrazenie: ast.expr, srodowisko: dict[str, Any], modul: Modul, wynik: Analiza, glebokosc: int) -> None:
        for wezel in ast.walk(wyrazenie):
            if isinstance(wezel, ast.Compare):
                self._porownanie_dlugosci(wezel, srodowisko, modul, wynik)
            if isinstance(wezel, ast.Attribute) and wezel.attr == "rfile" and isinstance(wezel.value, ast.Name) and wezel.value.id in ODBIORCY:
                wynik.tresc.add("surowa")  # trasa czyta treść sama (`self.rfile.read(...)`) albo przekazuje ją strumieniem dalej
            if isinstance(wezel, ast.Call):
                self._wywolanie(wezel, srodowisko, modul, wynik, glebokosc)

    def _porownanie_dlugosci(self, wezel: ast.Compare, srodowisko: dict[str, Any], modul: Modul, wynik: Analiza) -> None:
        """`int(dlugosc) <= STALA` (także `0 < int(dlugosc) <= STALA`) to limit treści surowej czytanej przez trasę."""
        operandy = [wezel.left, *wezel.comparators]
        for lewy, prawy, operator in zip(operandy, operandy[1:], wezel.ops, strict=False):
            if isinstance(operator, (ast.LtE, ast.Lt, ast.Gt, ast.GtE)):
                for dlugosc, granica in ((lewy, prawy), (prawy, lewy)):
                    if isinstance(dlugosc, ast.Call) and isinstance(dlugosc.func, ast.Name) and dlugosc.func.id == "int" \
                            and len(dlugosc.args) == 1 and isinstance(dlugosc.args[0], ast.Name) and dlugosc.args[0].id == "dlugosc":
                        wartosc = modul.wylicz(granica, srodowisko)
                        if isinstance(wartosc, int) and not isinstance(wartosc, bool) and wartosc > 0:
                            wynik.maks_tresci_b.add(wartosc)

    def _wywolanie(self, wezel: ast.Call, srodowisko: dict[str, Any], modul: Modul, wynik: Analiza, glebokosc: int) -> None:
        odbiorca, nazwa = _nazwa_wywolania(wezel)
        if nazwa is None:
            return
        if odbiorca is None:
            if nazwa == "adresy_sasiadow":
                wynik.tylko_z_sasiada = True
            return
        if nazwa == "_wymagaj_sesji":
            aktywnosc = _argument(wezel, self.metody.get(nazwa), "aktywnosc", 0, modul, srodowisko, self.serwer)
            wynik.sesja.add(PRZEDLUZENIE[bool(aktywnosc)] if aktywnosc is not NIEZNANE else "WYMAGANA(?)")
            return
        if nazwa == "_zalogowany":
            aktywnosc = _argument(wezel, self.metody.get(nazwa), "aktywnosc", 0, modul, srodowisko, self.serwer)
            wynik.sesja.add(OPCJONALNA[bool(aktywnosc)] if aktywnosc is not NIEZNANE else "ZALOGOWANY_OPCJONALNIE(?)")
            return
        if nazwa == "_sprawdz_zrodlo_post":
            wynik.zrodlo_strony = True
            return
        if nazwa in ("_tresc_json", "_tresc_surowa"):
            maks = _argument(wezel, self.metody.get(nazwa), "maks_b", 0, modul, srodowisko, self.serwer)
            wynik.tresc.add("json" if nazwa == "_tresc_json" else "surowa")
            if isinstance(maks, int):
                wynik.maks_tresci_b.add(maks)
            else:
                wynik.uwagi.append(f"{nazwa}: limit treści nie jest stałą")
            return
        if nazwa in ("_odrzuc_tresc", "_json", "_blad", "_wyslij", "zrodlo", "_klucz_sesji", "_parametry_adresu", "_naglowki_cors", "_zrodla_strony", "_id_celu_stron"):
            return
        definicja = self.metody.get(nazwa)
        if definicja is None:
            return
        if glebokosc >= MAKS_GLEBOKOSC:
            raise BladEkstrakcji(f"Zbyt głębokie wywołania pomocników przy metodzie {nazwa}.")
        nowe = _powiaz_argumenty(definicja, wezel, modul, srodowisko, pomin_pierwszy=True, modul_definicji=self.serwer)
        self._blok(definicja.body, nowe, self.serwer, wynik, glebokosc + 1)


# --- tablica tras ---------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Wpis:
    metoda: str
    sciezka: str
    obsluga: str
    srodowisko: dict[str, Any] = field(hash=False, compare=False)
    modul: Modul = field(hash=False, compare=False)
    funkcja: ast.FunctionDef | None = field(default=None, hash=False, compare=False)


def _klucz_trasy(klucz: ast.expr, modul: Modul, srodowisko: dict[str, Any]) -> tuple[str, str]:
    wartosc = modul.wylicz(klucz, srodowisko)
    if not (isinstance(wartosc, tuple) and len(wartosc) == 2 and all(isinstance(w, str) for w in wartosc)):
        raise BladEkstrakcji(f"Klucz trasy nie jest parą (metoda, ścieżka): {ast.unparse(klucz)}")
    return wartosc[0], wartosc[1]


def _obsluga_z_wartosci(wartosc: ast.expr, modul: Modul, srodowisko: dict[str, Any], sledzenie: Sledzenie) -> tuple[str, dict[str, Any]]:
    """(metoda obsługi, środowisko jej argumentów) z wartości wpisu tablicy: `self._x`, `lambda: self._x(...)`, `partial(self._x, ...)`."""
    if isinstance(wartosc, ast.Lambda):
        domyslne = {a.arg: modul.wylicz(d, srodowisko) for a, d in zip(wartosc.args.args, wartosc.args.defaults, strict=False)}
        return _obsluga_z_wartosci(wartosc.body, modul, {**srodowisko, **domyslne}, sledzenie)
    if isinstance(wartosc, ast.Attribute) and isinstance(wartosc.value, ast.Name) and wartosc.value.id in ODBIORCY:
        definicja = sledzenie.metody.get(wartosc.attr)
        if definicja is None:
            raise BladEkstrakcji(f"Nieznana metoda obsługi {wartosc.attr}.")
        return wartosc.attr, _powiaz_argumenty(definicja, ast.Call(func=wartosc, args=[], keywords=[]), modul, srodowisko, pomin_pierwszy=True)
    if isinstance(wartosc, ast.Call):
        odbiorca, nazwa = _nazwa_wywolania(wartosc)
        if odbiorca is not None and nazwa in sledzenie.metody:
            return nazwa, _powiaz_argumenty(sledzenie.metody[nazwa], wartosc, modul, srodowisko, pomin_pierwszy=True)
        if nazwa == "partial" and wartosc.args and isinstance(wartosc.args[0], ast.Attribute) and isinstance(wartosc.args[0].value, ast.Name) \
                and wartosc.args[0].value.id in ODBIORCY and wartosc.args[0].attr in sledzenie.metody:
            metoda = wartosc.args[0].attr
            wywolanie = ast.Call(func=wartosc.args[0], args=wartosc.args[1:], keywords=wartosc.keywords)
            return metoda, _powiaz_argumenty(sledzenie.metody[metoda], wywolanie, modul, srodowisko, pomin_pierwszy=True)
    raise BladEkstrakcji(f"Nieobsługiwana postać wpisu tablicy tras: {ast.unparse(wartosc)}")


def _iteracje(generator: ast.comprehension, modul: Modul, srodowisko: dict[str, Any]) -> list[dict[str, Any]]:
    if generator.ifs or not isinstance(generator.target, ast.Name):
        raise BladEkstrakcji(f"Rozwinięcie tablicy tras z warunkiem albo złożonym celem: {ast.unparse(generator)}")
    zbior = modul.wylicz(generator.iter, srodowisko)
    if zbior is NIEZNANE:
        raise BladEkstrakcji(f"Nie da się wyliczyć listy rozwinięcia: {ast.unparse(generator.iter)}")
    elementy = list(zbior.keys()) if isinstance(zbior, dict) else list(zbior)
    return [{**srodowisko, generator.target.id: element} for element in elementy]


def _trasy_modulu_zewnetrznego(wywolanie: ast.Call, serwer: Modul, sledzenie: Sledzenie) -> list[Wpis]:
    """`**modul.trasy(self)`: tablica z funkcji `trasy` innego modułu pakietu; obsługą jest funkcja tego modułu wołana przez `partial`."""
    if not (isinstance(wywolanie.func, ast.Attribute) and isinstance(wywolanie.func.value, ast.Name)):
        raise BladEkstrakcji(f"Nieobsługiwane rozwinięcie tablicy tras: {ast.unparse(wywolanie)}")
    wpis_importu = serwer.importy.get(wywolanie.func.value.id)
    if wpis_importu is None or wpis_importu[1] is not None:
        raise BladEkstrakcji(f"Rozwinięcie {ast.unparse(wywolanie)} nie wskazuje modułu pakietu.")
    modul = serwer.modul_pakietu(wpis_importu[0])
    funkcja = modul.funkcje[wywolanie.func.attr]
    zwroty = [w for w in ast.walk(funkcja) if isinstance(w, ast.Return) and isinstance(w.value, ast.Dict)]
    if len(zwroty) != 1:
        raise BladEkstrakcji(f"{modul.sciezka.name}.{funkcja.name}: oczekiwano jednego `return {{…}}`.")
    nazwa_odbiorcy = funkcja.args.args[0].arg
    wpisy = []
    for klucz, wartosc in zip(zwroty[0].value.keys, zwroty[0].value.values, strict=True):
        if klucz is None:
            raise BladEkstrakcji(f"{modul.sciezka.name}.{funkcja.name}: zagnieżdżone rozwinięcie.")
        metoda, sciezka = _klucz_trasy(klucz, modul, {})
        if not (isinstance(wartosc, ast.Call) and isinstance(wartosc.func, ast.Name) and wartosc.func.id == "partial" and len(wartosc.args) >= 2
                and isinstance(wartosc.args[0], ast.Name) and isinstance(wartosc.args[1], ast.Name) and wartosc.args[1].id == nazwa_odbiorcy):
            raise BladEkstrakcji(f"{modul.sciezka.name}: nieobsługiwana postać wpisu {ast.unparse(wartosc)}")
        obsluga = modul.funkcje[wartosc.args[0].id]
        wywolanie_obslugi = ast.Call(func=wartosc.args[0], args=wartosc.args[2:], keywords=wartosc.keywords)
        srodowisko = _powiaz_argumenty(obsluga, wywolanie_obslugi, modul, {}, pomin_pierwszy=True)
        wpisy.append(Wpis(metoda, sciezka, f"{modul.sciezka.stem}.{obsluga.name}", srodowisko, modul, obsluga))
    return wpisy


def wpisy_tablicy(serwer: Modul, sledzenie: Sledzenie) -> list[Wpis]:
    metoda_tras = sledzenie.metody[METODA_TRAS]
    zwroty = [w for w in metoda_tras.body if isinstance(w, ast.Return) and isinstance(w.value, ast.Dict)]
    if len(zwroty) != 1:
        raise BladEkstrakcji(f"{METODA_TRAS}: oczekiwano jednego `return {{…}}`.")
    wpisy: list[Wpis] = []
    for klucz, wartosc in zip(zwroty[0].value.keys, zwroty[0].value.values, strict=True):
        if klucz is not None:
            metoda, sciezka = _klucz_trasy(klucz, serwer, {})
            obsluga, srodowisko = _obsluga_z_wartosci(wartosc, serwer, {}, sledzenie)
            wpisy.append(Wpis(metoda, sciezka, obsluga, srodowisko, serwer))
        elif isinstance(wartosc, ast.DictComp):
            if len(wartosc.generators) != 1:
                raise BladEkstrakcji(f"Rozwinięcie z kilkoma pętlami: {ast.unparse(wartosc)}")
            for srodowisko in _iteracje(wartosc.generators[0], serwer, {}):
                metoda, sciezka = _klucz_trasy(wartosc.key, serwer, srodowisko)
                obsluga, srodowisko_obslugi = _obsluga_z_wartosci(wartosc.value, serwer, srodowisko, sledzenie)
                wpisy.append(Wpis(metoda, sciezka, obsluga, srodowisko_obslugi, serwer))
        elif isinstance(wartosc, ast.Call):
            wpisy.extend(_trasy_modulu_zewnetrznego(wartosc, serwer, sledzenie))
        else:
            raise BladEkstrakcji(f"Nieobsługiwane rozwinięcie tablicy tras: {ast.unparse(wartosc)}")
    return wpisy


# --- konto próbne ---------------------------------------------------------------------------------------------------


def _dowody(serwer: Modul) -> Any:
    """Odtworzenie `trasa_dla_dowodow` ze stałych `TRASY_DOWODOW`, `PRZEDROSTKI_DOWODOW` i `PLIKI_APLIKACJI`."""
    trasy = serwer.stala("TRASY_DOWODOW")
    przedrostki = serwer.stala("PRZEDROSTKI_DOWODOW")
    pliki = serwer.stala("PLIKI_APLIKACJI")
    if any(w is NIEZNANE for w in (trasy, przedrostki, pliki)):
        raise BladEkstrakcji("Nie da się wyliczyć stałych konta próbnego (TRASY_DOWODOW, PRZEDROSTKI_DOWODOW, PLIKI_APLIKACJI).")

    def trasa_dla_dowodow(metoda: str, sciezka: str) -> bool:
        if (metoda, sciezka) in trasy or (metoda == "GET" and sciezka in pliki):
            return True
        return metoda == "GET" and sciezka.startswith(tuple(przedrostki))
    return trasa_dla_dowodow


# --- wynik -----------------------------------------------------------------------------------------------------------


def _jedna(zbior: set[str], domyslna: str, nazwa: str, uwagi: list[str]) -> str:
    if not zbior:
        return domyslna
    if len(zbior) == 1:
        return next(iter(zbior))
    uwagi.append(f"{nazwa}: niejednoznaczne {sorted(zbior)}")
    return "NIEJEDNOZNACZNE(" + ", ".join(sorted(zbior)) + ")"


def wyodrebnij_trasy(plik_serwera: Path = PLIK_SERWERA, pakiet: Path | None = None) -> list[dict[str, Any]]:
    """Lista tras (słowniki o kluczach z docstringu modułu) posortowana po ścieżce i metodzie."""
    _moduly.clear()
    serwer = wczytaj_modul(plik_serwera, pakiet or plik_serwera.resolve().parent)
    sledzenie = Sledzenie(serwer)
    dowody = _dowody(serwer)
    wynik = []
    for wpis in wpisy_tablicy(serwer, sledzenie):
        analiza = sledzenie.analizuj(wpis.obsluga.rsplit(".", 1)[-1], wpis.srodowisko, wpis.modul, wpis.funkcja)
        if wpis.sciezka == "/api/wewnetrzne/akcja":
            analiza.tylko_z_sasiada = True  # `_obsluz` odrzuca tę ścieżkę przez Caddy niezależnie od metody obsługi
        uwagi = list(analiza.uwagi)
        tresc = _jedna(analiza.tresc, "brak", "tresc", uwagi)
        if tresc == "surowa" and not analiza.maks_tresci_b:
            tresc = "strumien"
        maks = sorted(analiza.maks_tresci_b)
        if len(maks) > 1:
            uwagi.append(f"maks_tresci_b: kilka limitów {maks}")
        wynik.append({
            "metoda": wpis.metoda, "sciezka": wpis.sciezka, "obsluga": wpis.obsluga,
            "sesja": _jedna(analiza.sesja, SESJA_BRAK, "sesja", uwagi), "zrodlo_strony": analiza.zrodlo_strony,
            "tresc": tresc, "maks_tresci_b": maks[0] if len(maks) == 1 else None,
            "dowody": dowody(wpis.metoda, wpis.sciezka), "tylko_z_sasiada": analiza.tylko_z_sasiada,
            **({"uwagi": uwagi} if uwagi else {}),
        })
    pary = [(w["metoda"], w["sciezka"]) for w in wynik]
    powtorzone = sorted({p for p in pary if pary.count(p) > 1})
    if powtorzone:
        raise BladEkstrakcji(f"Powtórzone trasy w tablicy: {powtorzone}")
    return sorted(wynik, key=lambda w: (w["sciezka"], w["metoda"]))


def tekst_kontraktu(trasy: list[dict[str, Any]]) -> str:
    return json.dumps(trasy, indent=2, ensure_ascii=False) + "\n"


def main(argumenty: list[str]) -> int:
    trasy = wyodrebnij_trasy()
    tekst = tekst_kontraktu(trasy)
    uwagi = [(t["metoda"], t["sciezka"], t["uwagi"]) for t in trasy if "uwagi" in t]
    for metoda, sciezka, lista in uwagi:
        print(f"UWAGA {metoda} {sciezka}: {'; '.join(lista)}", file=sys.stderr)
    if "--zapisz" in argumenty:
        PLIK_KONTRAKTU.write_text(tekst, encoding="utf-8")
        print(f"Zapisano {len(trasy)} tras do {PLIK_KONTRAKTU.relative_to(KORZEN_REPOZYTORIUM)}.", file=sys.stderr)
    elif "--sprawdz" in argumenty:
        zapisany = PLIK_KONTRAKTU.read_text(encoding="utf-8") if PLIK_KONTRAKTU.is_file() else ""
        if zapisany != tekst:
            print(f"Tablica tras w serwer.py różni się od {PLIK_KONTRAKTU.relative_to(KORZEN_REPOZYTORIUM)}.", file=sys.stderr)
            return 1
        print(f"Kontrakt tras zgodny ({len(trasy)} tras).", file=sys.stderr)
    else:
        sys.stdout.write(tekst)
    return 1 if uwagi else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
