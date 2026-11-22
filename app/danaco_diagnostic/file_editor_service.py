# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Edytor plików po stronie usługi: stan pliku na dysku, podgląd zapisu z jednorazowym tokenem, zapis z potwierdzeniem i wpis w historii.

Zapis jest czynnością w dwóch krokach. `przygotuj` nic nie zmienia: serwer docelowy porównuje nową treść z plikiem na dysku (różnice, sumy,
konflikt, możliwość zapisu), usługa dokłada kontrolę składni i wydaje token związany z serwerem, ścieżką, wersją pliku, sumą treści i adresem
źródłowym. `zapisz` przyjmuje token razem z treścią (suma musi się zgadzać z tą z podglądu), przy pliku chronionym także hasło, i dopiero wtedy
zleca zapis: poprzednia wersja trafia do kosza, nowa jest zapisywana, a po zapisie plik jest czytany ponownie i porównywany sumą SHA-256.
Treści plików i hasła nie trafiają do dziennika; w historii zostają ścieżka, sumy, rozmiar i nazwa kopii w koszu.
"""

import hashlib
import secrets
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from . import file_editor, syntax_check as kontrola_skladni
from .log import dziennik
from .server_files import PlikiSerwerow
from .settings import Ustawienia
from .authentication import BladAkcji, Uwierzytelnianie

MAKS_PODGLADOW = 40
LIMIT_STANU_S = 30
LIMIT_PODGLADU_S = 60
LIMIT_ZAPISU_S = 170
MAKS_TEKST_B = file_editor.MAKS_TEKST_B


@dataclass
class Podglad:
    serwer: str
    sciezka: str
    zmieniono_ns: str | None
    suma_po: str
    chroniony: bool
    kopia_mozliwa: bool
    zrodlo: str
    wygasa: float
    suma_przed: str | None


def _zle(komunikat: str, kod: str = "dane-niepoprawne") -> BladAkcji:
    return BladAkcji(kod, komunikat)


def _sciezka(zadanie: dict[str, Any]) -> str:
    sciezka = zadanie.get("sciezka")
    if not isinstance(sciezka, str) or not sciezka.startswith("/") or "\x00" in sciezka or len(sciezka) > 4096:
        raise BladAkcji("sciezka-niepoprawna", "Niepoprawna ścieżka.")
    return sciezka


def _wersja(zadanie: dict[str, Any]) -> str | None:
    wersja = zadanie.get("zmieniono_ns")
    if wersja is not None and not (isinstance(wersja, str) and file_editor.WZOR_WERSJI.match(wersja)):
        raise _zle("Niepoprawna wersja pliku.")
    return wersja


def _tresc(zadanie: dict[str, Any]) -> bytes:
    tresc = zadanie.get("tresc")
    if not isinstance(tresc, str):
        raise _zle("Brak treści pliku.")
    try:
        dane = tresc.encode("utf-8")
    except UnicodeEncodeError as blad:
        raise _zle("Treść zawiera znaki, których nie da się zapisać w UTF-8.") from blad
    if len(dane) > MAKS_TEKST_B:
        raise BladAkcji("za-duzy", "Tekst jest za duży (limit 2 MiB).")
    return dane


def sprawdz_haslo_zapisu(uwierzytelnianie: Uwierzytelnianie, haslo: Any, serwer: str, cel: dict[str, Any], zrodlo: str) -> None:
    """Ponowne hasło Danaco Official przy zapisie pliku chronionego (liczone do limitu prób jak przy innych czynnościach); odmowa trafia do historii.
    Wspólne dla edytora pełnego tekstu i trybu porcjowego."""
    try:
        if not isinstance(haslo, str):
            raise BladAkcji("haslo-wymagane", "Ten plik jest chroniony, więc zapis wymaga ponownego podania hasła Danaco Official.")
        uwierzytelnianie.sprawdz_haslo(haslo, zrodlo)
    except BladAkcji as blad:
        dziennik.akcja("ostrzezenie", akcja="pliki-zapisz", serwer=serwer, cel={**cel, "chroniony": True}, zrodlo=zrodlo,
                       wynik="odmowa:" + blad.kod, zdarzenie="haslo", komunikat=blad.komunikat)
        raise


class UslugaEdytora:
    def __init__(self, ustawienia: Callable[[], Ustawienia], pliki: PlikiSerwerow, uwierzytelnianie: Uwierzytelnianie,
                 zegar: Callable[[], float] = time.monotonic) -> None:
        self._ustawienia = ustawienia
        self._pliki = pliki
        self._uwierzytelnianie = uwierzytelnianie
        self._zegar = zegar
        self._blokada = threading.Lock()
        self._podglady: OrderedDict[str, Podglad] = OrderedDict()

    @property
    def _chronione(self) -> list[str]:
        return list(self._ustawienia().edytor_plikow.chronione)

    # --- stan -------------------------------------------------------------------------------------

    def stan(self, serwer: str, zadanie: dict[str, Any]) -> dict[str, Any]:
        """Plik na dysku: wersja, możliwość zapisu, ochrona hasłem; `zmieniono_ns` w żądaniu daje `zmienione` (plik zmienił się od odczytu)."""
        sciezka, wersja = _sciezka(zadanie), _wersja(zadanie)
        parametry = {"sciezka": sciezka, "chronione": self._chronione, **({"suma": True} if zadanie.get("suma") is True else {})}
        wynik = self._pliki.json(serwer, "edytor-stan", parametry, czas_s=LIMIT_STANU_S)
        wynik["zmienione"] = (wersja != wynik.get("zmieniono_ns")) if "zmieniono_ns" in zadanie else None
        wynik["wymaga_hasla"] = wynik.get("ochrona") is not None
        wynik["sprawdzanie_s"] = self._ustawienia().edytor_plikow.sprawdzanie_zmian_s
        return wynik

    # --- podgląd i zapis ---------------------------------------------------------------------------

    def _usun_wygasle(self) -> None:
        teraz = self._zegar()
        for token in [t for t, p in self._podglady.items() if p.wygasa <= teraz]:
            del self._podglady[token]
        while len(self._podglady) >= MAKS_PODGLADOW:
            self._podglady.popitem(last=False)

    def przygotuj(self, serwer: str, zadanie: dict[str, Any], zrodlo: str) -> dict[str, Any]:
        """Podgląd zapisu bez zmiany czegokolwiek. Token zapisu dostaje tylko podgląd bez konfliktu i bez przeszkód po stronie pliku."""
        sciezka, wersja, dane = _sciezka(zadanie), _wersja(zadanie), _tresc(zadanie)
        parametry = {"sciezka": sciezka, "zmieniono_ns": wersja, "chronione": self._chronione}
        wynik = self._pliki.json(serwer, "edytor-przygotuj", parametry, dane, czas_s=LIMIT_PODGLADU_S)
        wynik["kontrola"] = kontrola_skladni.sprawdz(sciezka, dane)
        chroniony = wynik.get("ochrona") is not None
        wynik["wymaga_hasla"] = chroniony
        ostrzezenia = []
        if wynik.get("krytyczny"):
            ostrzezenia.append("Plik wpływa na działanie serwera: przed podmianą zmiana zostanie sprawdzona programem narzędziowym, a błędna będzie odrzucona.")
        if chroniony:
            ostrzezenia.append("Plik jest chroniony: zapis wymaga ponownego podania hasła.")
        if not wynik.get("kopia_mozliwa") and wynik.get("istnieje"):
            ostrzezenia.append("Poprzedniej wersji nie da się odłożyć do kosza na tym serwerze, więc zapis bez wyraźnej zgody zostanie wstrzymany.")
        if wynik["kontrola"].get("ok") is False:
            ostrzezenia.append("Kontrola składni zgłosiła błąd: program, który czyta ten plik, może go nie wczytać.")
        roznice = wynik.get("roznice") or {}
        wynik["ostrzezenia"] = ostrzezenia
        wynik["ryzyko"] = "wysokie" if chroniony or wynik.get("krytyczny") or wynik["kontrola"].get("ok") is False else "niskie"
        wynik["token"] = None
        wynik["wygasa_s"] = 0
        if not wynik.get("konflikt") and wynik.get("zapis", {}).get("mozliwy") and not roznice.get("bez_zmian", False):
            waznosc = self._ustawienia().edytor_plikow.wazny_podglad_s
            token = secrets.token_urlsafe(24)
            with self._blokada:
                self._usun_wygasle()
                self._podglady[token] = Podglad(
                    serwer, wynik["sciezka"], wynik.get("zmieniono_ns"), wynik["suma_po"], chroniony, bool(wynik.get("kopia_mozliwa")), zrodlo,
                    self._zegar() + waznosc, wynik.get("suma_przed"))
            wynik["token"], wynik["wygasa_s"] = token, waznosc
        return wynik

    def _podglad(self, token: Any, serwer: str, sciezka: str, zrodlo: str, dane: bytes) -> Podglad:
        with self._blokada:
            podglad = self._podglady.get(token) if isinstance(token, str) else None
            if podglad is not None and podglad.wygasa <= self._zegar():
                del self._podglady[token]
                podglad = None
        if podglad is None or podglad.zrodlo != zrodlo or podglad.serwer != serwer or podglad.sciezka != file_editor.eksplorator.sciezka(sciezka):
            raise BladAkcji("token-niewazny", "Podgląd zapisu wygasł albo dotyczy innego pliku. Sprawdź zmiany jeszcze raz.")
        if hashlib.sha256(dane).hexdigest() != podglad.suma_po:
            raise BladAkcji("token-niewazny", "Treść różni się od tej, którą pokazał podgląd. Sprawdź zmiany jeszcze raz.")
        return podglad

    def zapisz(self, serwer: str, zadanie: dict[str, Any], zrodlo: str) -> dict[str, Any]:
        """Zapis zatwierdzonego podglądu. Plik chroniony wymaga hasła (liczone do limitu prób jak przy innych czynnościach)."""
        sciezka, dane = _sciezka(zadanie), _tresc(zadanie)
        podglad = self._podglad(zadanie.get("token"), serwer, sciezka, zrodlo, dane)
        bez_kopii = zadanie.get("bez_kopii") is True
        if bez_kopii and podglad.kopia_mozliwa:
            bez_kopii = False
        cel = {"sciezka": podglad.sciezka}
        if podglad.chroniony:
            sprawdz_haslo_zapisu(self._uwierzytelnianie, zadanie.get("haslo"), serwer, cel, zrodlo)
        with self._blokada:
            self._podglady.pop(zadanie["token"], None)
        parametry = {"sciezka": podglad.sciezka, "zmieniono_ns": podglad.zmieniono_ns, "suma_po": podglad.suma_po, "chronione": self._chronione,
                     **({"bez_kopii": True} if bez_kopii else {})}
        try:
            wynik = self._pliki.json(serwer, "edytor-zapisz", parametry, dane, czas_s=LIMIT_ZAPISU_S)
        except BladAkcji as blad:
            dziennik.akcja("ostrzezenie", akcja="pliki-zapisz", serwer=serwer, cel={**cel, "chroniony": podglad.chroniony}, zrodlo=zrodlo,
                           wynik="blad:" + blad.kod, zdarzenie="wykonanie", komunikat=blad.komunikat)
            raise
        zgodna = wynik.get("suma_zgodna") is True and wynik.get("suma") == podglad.suma_po
        wynik["suma_zgodna"] = zgodna
        kopia = wynik.get("kopia") if isinstance(wynik.get("kopia"), dict) else None
        cel.update({
            "suma_przed": wynik.get("suma_przed"), "suma": wynik.get("suma"), "rozmiar": wynik.get("rozmiar"), "chroniony": podglad.chroniony,
            "kopia": kopia.get("nazwa") if kopia else ("pominieta" if wynik.get("kopia_pominieta") else None), "nowy": wynik.get("nowy") is True,
            "weryfikacja": "zgodna" if zgodna else "niezgodna",
        })
        dziennik.akcja("uwaga" if podglad.chroniony or not zgodna else "info", akcja="pliki-zapisz", serwer=serwer, cel=cel, zrodlo=zrodlo,
                       wynik="ok" if zgodna else "suma-niezgodna", zdarzenie="wykonanie",
                       komunikat=None if zgodna else "Po zapisie plik ma inną sumę niż zatwierdzona treść: ktoś zmienił go równocześnie.")
        return wynik

    # --- formatowanie ------------------------------------------------------------------------------

    def formatuj(self, zadanie: dict[str, Any]) -> dict[str, Any]:
        sciezka = _sciezka(zadanie)
        _tresc(zadanie)
        return file_editor.formatuj(sciezka, zadanie["tresc"])
