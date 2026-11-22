# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Ustawienia asystenta zmieniane przez właściciela w oknie „Ustawienia asystenta”: historia i pamięć, głos oraz instrukcja systemowa z historią wersji.

Ustawienia leżą w pliku `ustawienia-asystenta.json` w katalogu danych asystenta (root, 0600, zapis atomowy), instrukcja w `instructions.txt`
(jak dotąd), a jej poprzednie wersje w `instrukcja-wersje/`. Zmiana działa od następnego pytania: usługa czyta plik przy każdym użyciu
(z pamięcią podręczną po czasie modyfikacji), bez wydania i bez restartu. Uszkodzony plik albo wartość spoza zakresu dają wartości domyślne
i ostrzeżenie w dzienniku usługi; zapis ze strony przechodzi pełną walidację.
"""

import contextlib
import dataclasses
import hashlib
import json
import os
import re
import secrets
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .log import dziennik
from .authentication import BladAkcji

PLIK_USTAWIEN = "ustawienia-asystenta.json"
PLIK_INSTRUKCJI = "instructions.txt"
KATALOG_WERSJI_INSTRUKCJI = "instrukcja-wersje"
MAKS_WERSJI_INSTRUKCJI = 20
MAKS_INSTRUKCJI_ZNAKOW = 24000
MAKS_PLIKU_USTAWIEN_B = 64 * 1024
ZNACZNIK_GRANICY = "__SYSTEM_PROMPT_DYNAMIC_BOUNDARY__"
POLA_INSTRUKCJI = ("{konto}", "{serwery}", "{plik_stanu}", "{lista_napraw}")
ID_DOMYSLNEJ = "domyslna"
WZOR_WERSJI = re.compile(r"^\d{8}T\d{12}Z-[0-9a-f]{12}$")
WZOR_GLOSU = re.compile(r"^(?:google:[A-Za-z0-9-]{1,60}|lokalny:[A-Za-z0-9_.-]{1,60})$")
# Znaki sterujące poza tabulatorem i nowym wierszem nie mają miejsca w tekście instrukcji (np. NUL ucina plik w części narzędzi).
WZOR_ZNAKOW_STERUJACYCH = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
TEMPO = (0.75, 1.5)
ZAKRESY_LICZB = {"retencja_dni": (1, 365), "maks_rozmow": (1, 50), "pamiec_modelu_dni": (1, 365), "koniec_po_ciszy_min": (0, 120), "glos_zdania_max": (1, 20)}
OPISY_POL = {
    "pamietaj_rozmowy": "Pamiętanie rozmowy po przeładowaniu", "retencja_dni": "Czas przechowywania rozmów", "maks_rozmow": "Liczba zapamiętanych rozmów",
    "pamiec_modelu_dni": "Czas pamięci modelu", "glos": "Domyślny głos", "tempo": "Tempo mowy", "czytaj_odpowiedzi": "Czytanie odpowiedzi w trybie tekstowym",
    "wypelniacz": "Wypełniacz „Odpowiem za moment.”", "koniec_po_ciszy_min": "Koniec rozmowy głosowej po ciszy", "pasek_na_wierzchu_automatycznie": "Pasek na wierzchu otwierany automatycznie",
    "glos_zdania_max": "Najdłuższa odpowiedź głosowa", "glos_bez_sciezek": "Bez ścieżek plików i nazw poleceń w odpowiedzi głosowej",
    "glos_bez_kodu": "Bez kodu w odpowiedzi głosowej", "glos_bez_list": "Bez list i tabel w odpowiedzi głosowej",
    "glos_szczegoly_na_prosbe": "Szczegóły w odpowiedzi głosowej tylko na prośbę",
}


@dataclass(frozen=True)
class UstawieniaWlasciciela:
    """Wartości domyślne odpowiadają działaniu sprzed okna ustawień (30 dni, 8 rozmów, tempo 1,0, wypełniacz włączony, rozmowa do ręcznego zakończenia)."""

    pamietaj_rozmowy: bool = True
    retencja_dni: int = 30
    maks_rozmow: int = 8
    pamiec_modelu_dni: int = 30
    glos: str = ""
    tempo: float = 1.0
    czytaj_odpowiedzi: bool = False
    wypelniacz: bool = True
    koniec_po_ciszy_min: int = 0
    pasek_na_wierzchu_automatycznie: bool = True
    glos_zdania_max: int = 4
    glos_bez_sciezek: bool = True
    glos_bez_kodu: bool = True
    glos_bez_list: bool = True
    glos_szczegoly_na_prosbe: bool = True

    def slownik(self) -> dict[str, Any]:
        return dataclasses.asdict(self)


DOMYSLNE = UstawieniaWlasciciela()


def regula_glosowa(u: UstawieniaWlasciciela) -> str:
    """Wskazówka dla modelu przy pytaniu zadanym głosem, złożona z ustawień właściciela (zakładka „Głos”)."""
    zakazy = [opis for wlaczone, opis in ((u.glos_bez_sciezek, "ścieżek plików i nazw poleceń"), (u.glos_bez_kodu, "kodu"), (u.glos_bez_list, "list i tabel")) if wlaczone]
    zdania = "w jednym krótkim zdaniu" if u.glos_zdania_max == 1 else f"w najwyżej {u.glos_zdania_max} krótkich zdaniach"
    tekst = f"Pytanie zadano głosem i odpowiedź zostanie przeczytana na głos: odpowiedz {zdania}"
    if zakazy:
        tekst += ", bez " + ", ".join(zakazy)
    if u.glos_szczegoly_na_prosbe:
        tekst += "; szczegóły podaj tylko na prośbę"
    return tekst + "."
POLA = tuple(pole.name for pole in dataclasses.fields(UstawieniaWlasciciela))


def zakresy() -> dict[str, Any]:
    """Zakresy dla strony: te same, które sprawdza usługa."""
    return {**{nazwa: {"min": od, "max": do} for nazwa, (od, do) in ZAKRESY_LICZB.items()}, "tempo": {"min": TEMPO[0], "max": TEMPO[1], "krok": 0.05}}


def sprawdz_wartosc(nazwa: str, wartosc: Any) -> Any:
    """Wartość pola po walidacji; błąd `BladAkcji` z opisem dla właściciela, gdy typ albo zakres się nie zgadza."""
    opis = OPISY_POL.get(nazwa)
    if opis is None:
        raise BladAkcji("zle-zadanie", f"Nieznane ustawienie: {str(nazwa)[:40]}.")
    domyslna = getattr(DOMYSLNE, nazwa)
    if isinstance(domyslna, bool):
        if not isinstance(wartosc, bool):
            raise BladAkcji("zle-zadanie", f"{opis}: wybierz tak albo nie.")
        return wartosc
    if nazwa in ZAKRESY_LICZB:
        od, do = ZAKRESY_LICZB[nazwa]
        if isinstance(wartosc, bool) or not isinstance(wartosc, int) or not od <= wartosc <= do:
            raise BladAkcji("zle-zadanie", f"{opis}: podaj liczbę całkowitą od {od} do {do}.")
        return wartosc
    if nazwa == "tempo":
        if isinstance(wartosc, bool) or not isinstance(wartosc, (int, float)) or not TEMPO[0] <= wartosc <= TEMPO[1]:
            od, do = (f"{granica:.2f}".replace(".", ",") for granica in TEMPO)
            raise BladAkcji("zle-zadanie", f"{opis}: wybierz wartość od {od} do {do}.")
        return round(float(wartosc), 2)
    if not isinstance(wartosc, str) or (wartosc and not WZOR_GLOSU.match(wartosc)):
        raise BladAkcji("zle-zadanie", f"{opis}: wybierz głos z listy.")
    return wartosc


def ustawienia_z_danych(dane: Any, zrodlo: str) -> UstawieniaWlasciciela:
    """Ustawienia z zawartości pliku: pole niepoprawne albo nieznane daje wartość domyślną i ostrzeżenie (plik mógł zmienić ktoś ręcznie)."""
    if not isinstance(dane, dict):
        dziennik.ostrzezenie(f"asystent: plik ustawień {zrodlo} nie jest obiektem JSON, obowiązują wartości domyślne")
        return DOMYSLNE
    poprawne: dict[str, Any] = {}
    for nazwa, wartosc in dane.items():
        try:
            poprawne[nazwa] = sprawdz_wartosc(nazwa, wartosc)
        except BladAkcji:
            dziennik.ostrzezenie(f"asystent: w pliku ustawień {zrodlo} pole {str(nazwa)[:40]} ma niepoprawną wartość, obowiązuje domyślna")
    return dataclasses.replace(DOMYSLNE, **poprawne)


def zapisz_atomowo(plik: Path, tresc: bytes, tryb: int = 0o600) -> None:
    """Zapis przez plik tymczasowy w tym samym katalogu, `fsync` i zamianę nazwy, więc przerwany zapis nie psuje poprzedniej wersji."""
    plik.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
    tymczasowy = plik.with_name(f".{plik.name}.{secrets.token_hex(6)}")
    deskryptor = os.open(tymczasowy, os.O_WRONLY | os.O_CREAT | os.O_EXCL, tryb)
    try:
        with os.fdopen(deskryptor, "wb") as cel:
            os.fchmod(cel.fileno(), tryb)
            cel.write(tresc)
            cel.flush()
            os.fsync(cel.fileno())
        os.replace(tymczasowy, plik)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tymczasowy)
        raise
    katalog = os.open(plik.parent, os.O_RDONLY)
    try:
        os.fsync(katalog)
    finally:
        os.close(katalog)


class PlikUstawien:
    """Ustawienia właściciela czytane przy każdym użyciu; plik jest wczytywany ponownie tylko po zmianie (czas modyfikacji i rozmiar)."""

    def __init__(self, katalog: Callable[[], Path]) -> None:
        self._katalog = katalog
        self._blokada = threading.Lock()
        self._pamiec: tuple[tuple[Path, int, int] | None, UstawieniaWlasciciela] | None = None

    def sciezka(self) -> Path:
        return self._katalog() / PLIK_USTAWIEN

    def wczytaj(self) -> UstawieniaWlasciciela:
        plik = self.sciezka()
        try:
            st = plik.stat()
            klucz: tuple[Path, int, int] | None = (plik, st.st_mtime_ns, st.st_size)
        except FileNotFoundError:
            klucz = None
        except OSError as blad:
            dziennik.blad_zrodla("asystent-ustawienia", blad)
            return DOMYSLNE
        with self._blokada:
            if self._pamiec is not None and self._pamiec[0] == klucz:
                return self._pamiec[1]
        wynik = DOMYSLNE if klucz is None else self._odczytaj(plik)
        with self._blokada:
            self._pamiec = (klucz, wynik)
        return wynik

    def _odczytaj(self, plik: Path) -> UstawieniaWlasciciela:
        try:
            if plik.stat().st_size > MAKS_PLIKU_USTAWIEN_B:
                raise ValueError("plik za duży")
            dane = json.loads(plik.read_bytes())
        except (OSError, ValueError) as blad:
            dziennik.ostrzezenie(f"asystent: plik ustawień {plik} jest nieczytelny ({type(blad).__name__}), obowiązują wartości domyślne")
            return DOMYSLNE
        return ustawienia_z_danych(dane, str(plik))

    def zmien(self, zmiany: Any) -> tuple[UstawieniaWlasciciela, dict[str, Any]]:
        """Zapisuje zmienione pola (całość albo część ustawień); zwraca nowe ustawienia i to, co faktycznie się zmieniło."""
        if not isinstance(zmiany, dict) or not zmiany:
            raise BladAkcji("zle-zadanie", "Brakuje ustawień do zapisania.")
        sprawdzone = {nazwa: sprawdz_wartosc(nazwa, wartosc) for nazwa, wartosc in zmiany.items()}
        with self._blokada:
            obecne = DOMYSLNE if not self.sciezka().exists() else self._odczytaj(self.sciezka())
            nowe = dataclasses.replace(obecne, **sprawdzone)
            roznice = {nazwa: wartosc for nazwa, wartosc in sprawdzone.items() if getattr(obecne, nazwa) != wartosc}
            if roznice or not self.sciezka().exists():
                zapisz_atomowo(self.sciezka(), json.dumps(nowe.slownik(), ensure_ascii=False, indent=2).encode("utf-8") + b"\n")
            self._pamiec = None
        return nowe, roznice


def skrot_tekstu(tekst: str) -> str:
    return hashlib.sha256(tekst.encode("utf-8")).hexdigest()[:16]


def sprawdz_instrukcje(tekst: Any) -> str:
    """Instrukcja po walidacji (końce wierszy ujednolicone, jeden znak nowego wiersza na końcu); błąd z listą wszystkich braków naraz."""
    if not isinstance(tekst, str):
        raise BladAkcji("zle-zadanie", "Instrukcja musi być tekstem.")
    tekst = tekst.replace("\r\n", "\n").replace("\r", "\n").rstrip() + "\n"
    if not tekst.strip():
        raise BladAkcji("instrukcja-niepoprawna", "Instrukcja nie może być pusta.")
    bledy = []
    if len(tekst) > MAKS_INSTRUKCJI_ZNAKOW:
        bledy.append(f"jest za długa ({len(tekst)} znaków, najwyżej {MAKS_INSTRUKCJI_ZNAKOW})")
    if WZOR_ZNAKOW_STERUJACYCH.search(tekst):
        bledy.append("zawiera niedozwolone znaki sterujące")
    liczba_granic = tekst.count(ZNACZNIK_GRANICY)
    if liczba_granic != 1:
        bledy.append(f"musi mieć dokładnie jeden znacznik {ZNACZNIK_GRANICY} (jest {liczba_granic})")
    elif not tekst.split(ZNACZNIK_GRANICY, 1)[0].strip():
        bledy.append(f"musi mieć treść przed znacznikiem {ZNACZNIK_GRANICY}")
    brakujace = [pole for pole in POLA_INSTRUKCJI if pole not in tekst]
    if brakujace:
        bledy.append("brakuje pól: " + ", ".join(brakujace))
    if bledy:
        raise BladAkcji("instrukcja-niepoprawna", "Instrukcja " + "; ".join(bledy) + ".", bledy=bledy)
    return tekst


class Instrukcja:
    """Instrukcja systemowa asystenta: plik edytowany przez właściciela (domyślna z programu, gdy pliku brak) i najwyżej 20 poprzednich wersji."""

    def __init__(self, katalog: Callable[[], Path], domyslna: Path, zegar: Callable[[], float]) -> None:
        self._katalog = katalog
        self._domyslna = domyslna
        self._zegar = zegar
        self._blokada = threading.Lock()

    def plik(self) -> Path:
        return self._katalog() / PLIK_INSTRUKCJI

    def katalog_wersji(self) -> Path:
        return self._katalog() / KATALOG_WERSJI_INSTRUKCJI

    def domyslna(self) -> str:
        return self._domyslna.read_text(encoding="utf-8")

    def obecna(self) -> str:
        """Instrukcja, z którą ruszy następne pytanie: plik właściciela, a gdy go brak, jest pusty albo nieczytelny — domyślna z programu."""
        try:
            tekst = self.plik().read_text(encoding="utf-8")
        except FileNotFoundError:
            return self.domyslna()
        except (OSError, UnicodeDecodeError) as blad:
            dziennik.blad_zrodla("asystent-instrukcja", blad)
            return self.domyslna()
        return tekst if tekst.strip() else self.domyslna()

    def _wersje(self) -> list[Path]:
        katalog = self.katalog_wersji()
        try:
            pliki = [p for p in katalog.iterdir() if p.suffix == ".txt" and WZOR_WERSJI.match(p.stem) and p.is_file() and not p.is_symlink()]
        except FileNotFoundError:
            return []
        return sorted(pliki, key=lambda p: p.stem, reverse=True)

    def odczyt(self) -> dict[str, Any]:
        tekst = self.obecna()
        domyslna = self.domyslna()
        try:
            zmieniona: str | None = _czas_iso(self.plik().stat().st_mtime)
        except OSError:
            zmieniona = None
        wersje = []
        for plik in self._wersje():
            try:
                tresc = plik.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            wersje.append({"id": plik.stem, "zapisana": _czas_z_id(plik.stem), "znakow": len(tresc), "domyslna": tresc == domyslna})
        return {"tekst": tekst, "wersja": skrot_tekstu(tekst), "domyslna": tekst == domyslna, "zmieniona": zmieniona, "wersje": wersje,
                "limit_znakow": MAKS_INSTRUKCJI_ZNAKOW, "znacznik": ZNACZNIK_GRANICY, "pola": list(POLA_INSTRUKCJI)}

    def tekst_wersji(self, identyfikator: str) -> str:
        if identyfikator == ID_DOMYSLNEJ:
            return self.domyslna()
        if not isinstance(identyfikator, str) or not WZOR_WERSJI.match(identyfikator):
            raise BladAkcji("zle-zadanie", "Identyfikator wersji instrukcji jest niepoprawny.")
        plik = self.katalog_wersji() / f"{identyfikator}.txt"
        if plik.is_symlink() or not plik.is_file():
            raise BladAkcji("wersja-nieznana", "Tej wersji instrukcji już nie ma. Odśwież listę wersji.")
        return plik.read_text(encoding="utf-8")

    def zapisz(self, tekst: Any, oczekiwana: Any) -> tuple[dict[str, Any], dict[str, Any]]:
        """Zapisuje nową instrukcję, gdy obecna to ta, którą właściciel edytował (`oczekiwana` = jej skrót); poprzednia trafia do historii wersji.

        Zwraca odczyt po zapisie i opis zmiany do dziennika (skróty i rozmiary, bez treści)."""
        nowa = sprawdz_instrukcje(tekst)
        with self._blokada:
            poprzednia = self.obecna()
            if oczekiwana != skrot_tekstu(poprzednia):
                raise BladAkcji("instrukcja-zmieniona", "Instrukcję zmieniono w międzyczasie (w innym oknie albo na serwerze). Wczytaj ją ponownie i nanieś zmiany jeszcze raz.")
            zmiana = {"przed": skrot_tekstu(poprzednia), "po": skrot_tekstu(nowa), "znakow": len(nowa)}
            if nowa != poprzednia:
                self._zachowaj_poprzednia(poprzednia)
                zapisz_atomowo(self.plik(), nowa.encode("utf-8"), 0o644)
        return self.odczyt(), zmiana

    def _zachowaj_poprzednia(self, tekst: str) -> None:
        """Poprzednia wersja z czasem, od którego obowiązywała (czas modyfikacji pliku; domyślna bez pliku — czas zapisu); ponad limit najstarsze znikają."""
        try:
            czas = self.plik().stat().st_mtime
        except OSError:
            czas = self._zegar()
        katalog = self.katalog_wersji()
        katalog.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(katalog, 0o700)
        znacznik = datetime.fromtimestamp(czas, timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        zapisz_atomowo(katalog / f"{znacznik}-{hashlib.sha256(tekst.encode('utf-8')).hexdigest()[:12]}.txt", tekst.encode("utf-8"))
        for stara in self._wersje()[MAKS_WERSJI_INSTRUKCJI:]:
            stara.unlink(missing_ok=True)


def _czas_iso(czas: float) -> str:
    return datetime.fromtimestamp(czas, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _czas_z_id(identyfikator: str) -> str:
    return datetime.strptime(identyfikator[:22], "%Y%m%dT%H%M%S%fZ").strftime("%Y-%m-%dT%H:%M:%SZ")
