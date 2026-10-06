"""Hasło właściciela (przez moduł haslo.py), limit prób, jednorazowe tokeny akcji, odblokowanie napraw i podpisy
między serwerami.

Hasło jest sprawdzane wyłącznie funkcjami `wczytaj()` i `zgodne(haslo, zapis)` modułu wskazanego w ustawieniach
(`haslo_modul`); moduł jest ładowany przy każdym sprawdzeniu, więc jego zmiany działają bez restartu usługi.
Hasło nie jest logowane, zapisywane ani przekazywane dalej — do drugiego serwera idzie tylko polecenie podpisane
kluczem serwerów (HMAC-SHA256). Po poprawnym haśle strona dostaje losowy klucz odblokowania napraw, ważny dla jednego
adresu, dopóki jest używany (wygasa po godzinie bez napraw); trzymany tylko w pamięci usługi.
"""

import fcntl
import hashlib
import hmac
import importlib.util
import json
import math
import os
import secrets
import threading
import time
from collections import OrderedDict, deque
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .dziennik import dziennik
from .kontekst import czas_lokalny
from .ustawienia import Ustawienia

WAZNOSC_TOKENU_S = 120
MAKS_TOKENOW = 20
LIMIT_BLEDOW_ADRESU = 5
OKNO_BLEDOW_ADRESU_S = 900
LIMIT_BLEDOW_LACZNIE = 10
OKNO_BLEDOW_LACZNIE_S = 3600
ZWLOKA_PO_BLEDZIE_S = 2.0
MAKS_DLUGOSC_HASLA = 256
TOLERANCJA_CZASU_S = 30
WAZNOSC_NONCE_S = 120
NAZWA_PLIKU_NONCE = "nonce"
BEZCZYNNOSC_ODBLOKOWANIA_S = 3600
MAKS_ODBLOKOWAN = 10


class BladAkcji(Exception):
    """Odmowa albo błąd akcji z kodem z kontraktu (rozdz. 6) i zdaniem dla właściciela."""

    def __init__(self, kod: str, komunikat: str, **dodatkowe: Any) -> None:
        super().__init__(komunikat)
        self.kod = kod
        self.komunikat = komunikat
        self.dodatkowe = dodatkowe


@dataclass
class Odblokowanie:
    zrodlo: str
    wygasa: float


@dataclass
class Token:
    serwer: str
    akcja: str
    cel: str
    zrodlo: str
    wygasa: float
    potwierdzenie: str | None


def kanoniczny_json(dane: Any) -> str:
    return json.dumps(dane, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _iso(czas_unix: float) -> str:
    return datetime.fromtimestamp(czas_unix, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Uwierzytelnianie:
    def __init__(self, ustawienia: Ustawienia, zegar: Any = time.monotonic, zegar_unix: Any = time.time) -> None:
        self.ustawienia = ustawienia
        self._zegar = zegar
        self._zegar_unix = zegar_unix
        self._blokada = threading.Lock()
        self._kolejka_hasel = threading.Lock()
        self._tokeny: OrderedDict[str, Token] = OrderedDict()
        self._odblokowania: OrderedDict[str, Odblokowanie] = OrderedDict()
        self._bledy_adresow: dict[str, deque[float]] = {}
        self._blokady_adresow: dict[str, float] = {}
        self._bledy_lacznie: deque[float] = deque()
        self._blokada_lacznie = 0.0
        self.zwloka_po_bledzie_s = ZWLOKA_PO_BLEDZIE_S

    # --- moduł hasła ---------------------------------------------------------------------------

    def _funkcje_hasla(self) -> Any:
        sciezka = self.ustawienia.haslo_modul
        if sciezka is None:
            raise BladAkcji("akcje-niedostepne", "Ten serwer nie przyjmuje hasła — naprawy wykonuje się z serwera " + self.ustawienia.serwer_akcji + ".")
        try:
            specyfikacja = importlib.util.spec_from_file_location("haslo_wlasciciela", sciezka)
            if specyfikacja is None or specyfikacja.loader is None:
                raise ImportError("brak ładowarki modułu")
            modul = importlib.util.module_from_spec(specyfikacja)
            specyfikacja.loader.exec_module(modul)
            return modul.wczytaj, modul.zgodne
        except Exception as blad:  # moduł innego zespołu może być chwilowo uszkodzony (np. w trakcie edycji)
            dziennik.blad_zrodla("haslo-modul", blad)
            raise BladAkcji("akcje-niedostepne", "Moduł sprawdzania hasła jest chwilowo niedostępny — spróbuj za chwilę albo zgłoś to administratorowi.") from blad

    def dostepnosc(self) -> tuple[bool, str | None, str | None]:
        """(możliwe, powód dla właściciela, kod błędu) — czy ten serwer może teraz przyjąć akcję z hasłem."""
        if not self.ustawienia.serwer_wydaje_polecenia:
            return False, f"Naprawy wymagają połączenia z serwerem {self.ustawienia.serwer_akcji}.", "akcje-niedostepne"
        try:
            wczytaj, _ = self._funkcje_hasla()
            zapis = wczytaj()
        except BladAkcji as blad:
            return False, blad.komunikat, blad.kod
        except Exception as blad:  # noqa: BLE001 — wczytaj() należy do modułu innego zespołu; błąd = akcje niedostępne, nie awaria usługi
            dziennik.blad_zrodla("haslo-odczyt", blad)
            return False, "Nie udało się odczytać hasła właściciela.", "akcje-niedostepne"
        if zapis is None:
            return False, "Hasło właściciela nie jest ustawione (ustaw je poleceniem /haslo-ustaw w sesji Claude).", "haslo-nieustawione"
        odblokowanie = self._odblokowanie_lacznie()
        if odblokowanie is not None:
            return False, f"Zbyt wiele błędnych haseł — naprawy odblokują się o {czas_lokalny(odblokowanie)}.", "za-duzo-prob"
        return True, None, None

    # --- limit prób ----------------------------------------------------------------------------

    def _odblokowanie_lacznie(self) -> float | None:
        with self._blokada:
            teraz = self._zegar()
            if self._blokada_lacznie > teraz:
                return self._zegar_unix() + (self._blokada_lacznie - teraz)
            return None

    def sprawdz_blokady(self, zrodlo: str) -> None:
        """Odmowa `za-duzo-prob` (z czasem odblokowania), gdy ten adres albo wszystkie akcje są zablokowane."""
        with self._blokada:
            teraz = self._zegar()
            self._blokady_adresow = {a: do for a, do in self._blokady_adresow.items() if do > teraz}
            if self._blokada_lacznie > teraz:
                raise BladAkcji(
                    "za-duzo-prob", "Zbyt wiele błędnych haseł. Wszystkie naprawy są wstrzymane — spróbuj później.",
                    odblokowanie=_iso(self._zegar_unix() + self._blokada_lacznie - teraz),
                )
            do = self._blokady_adresow.get(zrodlo, 0.0)
            if do > teraz:
                raise BladAkcji(
                    "za-duzo-prob", "Zbyt wiele błędnych haseł z tego adresu. Spróbuj później.",
                    odblokowanie=_iso(self._zegar_unix() + do - teraz),
                )

    def _zapisz_blad_hasla(self, zrodlo: str) -> None:
        with self._blokada:
            teraz = self._zegar()
            adres = self._bledy_adresow.setdefault(zrodlo, deque())
            adres.append(teraz)
            while adres and teraz - adres[0] > OKNO_BLEDOW_ADRESU_S:
                adres.popleft()
            if len(adres) >= LIMIT_BLEDOW_ADRESU:
                self._blokady_adresow[zrodlo] = teraz + OKNO_BLEDOW_ADRESU_S
                adres.clear()
            self._bledy_lacznie.append(teraz)
            while self._bledy_lacznie and teraz - self._bledy_lacznie[0] > OKNO_BLEDOW_LACZNIE_S:
                self._bledy_lacznie.popleft()
            if len(self._bledy_lacznie) >= LIMIT_BLEDOW_LACZNIE:
                self._blokada_lacznie = teraz + OKNO_BLEDOW_LACZNIE_S
                self._bledy_lacznie.clear()

    def _wyczysc_bledy_adresu(self, zrodlo: str) -> None:
        with self._blokada:
            self._bledy_adresow.pop(zrodlo, None)

    def sprawdz_haslo(self, haslo: str, zrodlo: str) -> None:
        """Przechodzi bez wyjątku tylko przy poprawnym haśle; błędne liczy do limitów i opóźnia odpowiedź.

        Sprawdzenia idą po kolei: równoczesne próby (każda z własnym tokenem) czekają, aż poprzednia zapisze swój
        wynik, więc limit 5 błędów z adresu i 10 łącznie obowiązuje też wtedy, gdy wiele prób przyjdzie naraz.
        """
        with self._kolejka_hasel:
            self.sprawdz_blokady(zrodlo)
            wczytaj, zgodne = self._funkcje_hasla()
            try:
                zapis = wczytaj()
            except Exception as blad:
                dziennik.blad_zrodla("haslo-odczyt", blad)
                raise BladAkcji("akcje-niedostepne", "Nie udało się odczytać hasła właściciela.") from blad
            if zapis is None:
                raise BladAkcji("haslo-nieustawione", "Hasło właściciela nie jest ustawione, więc naprawy są wyłączone.")
            if not haslo or len(haslo) > MAKS_DLUGOSC_HASLA:
                poprawne = False
            else:
                try:
                    poprawne = bool(zgodne(haslo, zapis))
                except Exception as blad:
                    dziennik.blad_zrodla("haslo-sprawdzenie", blad)
                    raise BladAkcji("akcje-niedostepne", "Nie udało się sprawdzić hasła.") from blad
            if poprawne:
                self._wyczysc_bledy_adresu(zrodlo)
                return
            self._zapisz_blad_hasla(zrodlo)
        time.sleep(self.zwloka_po_bledzie_s)
        raise BladAkcji("zle-haslo", "Nieprawidłowe hasło.")

    # --- tokeny akcji --------------------------------------------------------------------------

    def wydaj_token(self, serwer: str, akcja: str, cel: dict[str, Any], zrodlo: str, potwierdzenie: str | None) -> str:
        token = secrets.token_urlsafe(32)
        with self._blokada:
            teraz = self._zegar()
            for stary in [t for t, wpis in self._tokeny.items() if wpis.wygasa <= teraz]:
                del self._tokeny[stary]
            while len(self._tokeny) >= MAKS_TOKENOW:
                self._tokeny.popitem(last=False)
            self._tokeny[token] = Token(serwer, akcja, kanoniczny_json(cel), zrodlo, teraz + WAZNOSC_TOKENU_S, potwierdzenie)
        return token

    def zuzyj_token(self, token: str, zrodlo: str) -> Token:
        """Zużywa token przy pierwszej próbie, niezależnie od wyniku dalszych sprawdzeń."""
        with self._blokada:
            wpis = self._tokeny.pop(token, None) if isinstance(token, str) else None
            if wpis is None or wpis.wygasa <= self._zegar() or wpis.zrodlo != zrodlo:
                raise BladAkcji("token-niewazny", "Czas na potwierdzenie minął albo to potwierdzenie zostało już użyte. Rozpocznij naprawę od nowa.")
            return wpis

    # --- odblokowanie napraw jednym hasłem ------------------------------------------------------

    def odblokuj(self, haslo: str, zrodlo: str) -> str:
        """Sprawdza hasło (z limitami prób) i wydaje klucz odblokowania napraw dla adresu `zrodlo`."""
        self.sprawdz_haslo(haslo, zrodlo)
        return self.wydaj_odblokowanie(zrodlo)

    def wydaj_odblokowanie(self, zrodlo: str) -> str:
        """Klucz odblokowania; wołać wyłącznie po poprawnym haśle."""
        klucz = secrets.token_urlsafe(32)
        with self._blokada:
            teraz = self._zegar()
            for stary in [k for k, wpis in self._odblokowania.items() if wpis.wygasa <= teraz]:
                del self._odblokowania[stary]
            while len(self._odblokowania) >= MAKS_ODBLOKOWAN:
                self._odblokowania.popitem(last=False)
            self._odblokowania[klucz] = Odblokowanie(zrodlo, teraz + BEZCZYNNOSC_ODBLOKOWANIA_S)
        return klucz

    def sprawdz_odblokowanie(self, klucz: str, zrodlo: str) -> None:
        """Przechodzi, gdy klucz jest ważny i pochodzi z tego samego adresu; każde użycie przedłuża ważność o godzinę."""
        self.sprawdz_blokady(zrodlo)
        with self._blokada:
            teraz = self._zegar()
            wpis = self._odblokowania.get(klucz) if isinstance(klucz, str) else None
            if wpis is None or wpis.wygasa <= teraz or wpis.zrodlo != zrodlo:
                if wpis is not None and wpis.wygasa <= teraz:
                    del self._odblokowania[klucz]
                raise BladAkcji("odblokowanie-niewazne", "Odblokowanie napraw wygasło. Wpisz hasło jeszcze raz.")
            wpis.wygasa = teraz + BEZCZYNNOSC_ODBLOKOWANIA_S

    def zablokuj(self, klucz: str) -> None:
        with self._blokada:
            if isinstance(klucz, str):
                self._odblokowania.pop(klucz, None)

    # --- podpisy między serwerami --------------------------------------------------------------

    def _klucz(self) -> bytes:
        try:
            return bytes.fromhex(self.ustawienia.klucz_serwerow.read_text(encoding="utf-8").strip())
        except (OSError, ValueError) as blad:
            raise BladAkcji("akcje-niedostepne", "Brak klucza do podpisywania poleceń między serwerami.") from blad

    def podpisz(self, tresc: dict[str, Any]) -> tuple[str, str]:
        """(treść jako kanoniczny JSON, podpis HMAC-SHA256 w hex) polecenia dla drugiego serwera."""
        pelna = {**tresc, "zlecil": self.ustawienia.serwer, "czas": int(self._zegar_unix()), "nonce": secrets.token_hex(16)}
        tekst = kanoniczny_json(pelna)
        return tekst, hmac.new(self._klucz(), tekst.encode("utf-8"), hashlib.sha256).hexdigest()

    def zweryfikuj_podpis(self, tresc: str, podpis: str) -> dict[str, Any]:
        """Zwraca treść polecenia dopiero po sprawdzeniu podpisu, okna czasu, nadawcy i jednorazowości nonce."""
        if self.ustawienia.serwer_wydaje_polecenia:
            raise BladAkcji("zrodlo-niedozwolone", "Ten serwer wydaje polecenia i nie przyjmuje ich od innych serwerów.")
        oczekiwany = hmac.new(self._klucz(), tresc.encode("utf-8"), hashlib.sha256).hexdigest()
        if not isinstance(podpis, str) or not hmac.compare_digest(oczekiwany, podpis):
            raise BladAkcji("zrodlo-niedozwolone", "Podpis polecenia jest niepoprawny.")
        try:
            dane = json.loads(tresc)
            czas, nonce, zlecil = float(dane["czas"]), str(dane["nonce"]), str(dane["zlecil"])
        except (ValueError, KeyError, TypeError) as blad:
            raise BladAkcji("zle-zadanie", "Treść polecenia jest niepoprawna.") from blad
        if not math.isfinite(czas) or abs(self._zegar_unix() - czas) > TOLERANCJA_CZASU_S:
            raise BladAkcji(
                "zrodlo-niedozwolone", f"Polecenie jest zbyt stare albo zegary serwerów różnią się o więcej niż {TOLERANCJA_CZASU_S} sekund.",
            )
        if zlecil != self.ustawienia.serwer_akcji:
            raise BladAkcji("zrodlo-niedozwolone", f"Ten serwer przyjmuje polecenia napraw tylko od serwera {self.ustawienia.serwer_akcji}.")
        if not self._zapamietaj_nonce(nonce):
            raise BladAkcji("zrodlo-niedozwolone", "To polecenie zostało już przyjęte wcześniej, więc nie zostanie wykonane drugi raz.")
        return dane

    def _zapamietaj_nonce(self, nonce: str) -> bool:
        """Zapisuje nonce pod blokadą pliku; False, gdy był już widziany w ostatnich `WAZNOSC_NONCE_S` sekundach."""
        sciezka: Path = self.ustawienia.katalog_stanu / NAZWA_PLIKU_NONCE
        sciezka.parent.mkdir(parents=True, exist_ok=True)
        teraz = self._zegar_unix()
        deskryptor = os.open(sciezka, os.O_RDWR | os.O_CREAT, 0o600)
        with os.fdopen(deskryptor, "r+", encoding="utf-8") as plik:
            fcntl.flock(plik, fcntl.LOCK_EX)
            widziane = {}
            for wiersz in plik.read().splitlines():
                czas, _, wartosc = wiersz.partition(" ")
                try:
                    if teraz - float(czas) <= WAZNOSC_NONCE_S:
                        widziane[wartosc] = czas
                except ValueError:
                    continue
            if nonce in widziane:
                return False
            widziane[nonce] = f"{teraz:.0f}"
            plik.seek(0)
            plik.truncate()
            plik.write("".join(f"{czas} {wartosc}\n" for wartosc, czas in widziane.items()))
        return True
