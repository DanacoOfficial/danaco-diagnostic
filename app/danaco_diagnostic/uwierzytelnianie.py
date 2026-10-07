"""Hasło właściciela (przez moduł haslo.py), limit prób, sesje logowania strony, jednorazowe tokeny akcji i podpisy
między serwerami.

Hasło jest sprawdzane wyłącznie funkcjami `wczytaj()` i `zgodne(haslo, zapis)` modułu wskazanego w ustawieniach
(`haslo_modul`); moduł jest ładowany przy każdym sprawdzeniu, więc jego zmiany działają bez restartu usługi.
Hasło nie jest logowane, zapisywane ani przekazywane dalej — do drugiego serwera idzie tylko polecenie podpisane
kluczem serwerów (HMAC-SHA256). Po poprawnym haśle strona dostaje losowy klucz sesji: związany z adresem, trzymany
w pamięci usługi (przy ponownym uruchomieniu usługi przenoszony przez plik 0600 w /run), wygasa po godzinie bez działań
właściciela (samo odświeżanie stanu ważności nie przedłuża).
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
from .ustawienia import Ustawienia

WAZNOSC_TOKENU_S = 120
MAKS_TOKENOW = 20
LIMIT_BLEDOW_ADRESU = 5
OKNO_BLEDOW_ADRESU_S = 900
ZWLOKA_PO_BLEDZIE_S = 2.0
# Zgadywanie hasła z wielu adresów naraz: po tylu błędach w godzinie (łącznie) każdy kolejny błąd czeka dłużej.
# To spowolnienie, nie blokada — poprawne hasło przechodzi od razu, więc obcy nie odetnie właściciela.
PROG_SPOWOLNIENIA_LACZNIE = 20
OKNO_SPOWOLNIENIA_S = 3600
ZWLOKA_PRZY_SPOWOLNIENIU_S = 10.0
MAKS_DLUGOSC_HASLA = 256
TOLERANCJA_CZASU_S = 30
WAZNOSC_NONCE_S = 120
NAZWA_PLIKU_NONCE = "nonce"
BEZCZYNNOSC_SESJI_S = 3600
MAKS_SESJI = 10
WAZNOSC_LOGOWANIA_WSTEPNEGO_S = 300
MAKS_LOGOWAN_WSTEPNYCH = 10
WAZNOSC_KODU_S = 600
MAKS_PROB_KODU = 5
MAKS_WYSYLEK_KODU = 5
ODSTEP_WYSYLKI_KODU_S = 30
WAZNOSC_WYZWANIA_S = 180
# Prośby o reset hasła: limit na adres i wyższy łączny, żeby obcy adres nie zablokował resetu właścicielowi.
LIMIT_RESETOW_ADRESU_NA_GODZINE = 3
LIMIT_RESETOW_NA_GODZINE = 20


class BladAkcji(Exception):
    """Odmowa albo błąd akcji z kodem z kontraktu (rozdz. 6) i zdaniem dla właściciela."""

    def __init__(self, kod: str, komunikat: str, **dodatkowe: Any) -> None:
        super().__init__(komunikat)
        self.kod = kod
        self.komunikat = komunikat
        self.dodatkowe = dodatkowe


@dataclass
class Sesja:
    zrodlo: str
    wygasa: float
    wyzwanie: bytes | None = None
    wyzwanie_wygasa: float = 0.0
    utworzono: float = 0.0
    ostatnio: float = 0.0
    opis: str = ""
    kod_email: str | None = None
    kod_email_skrot: bytes | None = None
    kod_email_wygasa: float = 0.0
    kod_email_proby: int = 0


@dataclass
class LogowanieWstepne:
    """Stan po poprawnym haśle, przed drugim krokiem (klucz dostępu albo kod z e-maila)."""

    zrodlo: str
    wygasa: float
    wyzwanie: bytes | None = None
    kod_skrot: bytes | None = None
    kod_wygasa: float = 0.0
    proby_kodu: int = 0
    wysylki: int = 0
    ostatnia_wysylka: float = 0.0
    reset: bool = False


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
        self._sesje: OrderedDict[str, Sesja] = OrderedDict()
        self._wstepne: OrderedDict[str, LogowanieWstepne] = OrderedDict()
        self._resety: deque[tuple[float, str]] = deque()
        self._bledy_adresow: dict[str, deque[float]] = {}
        self._blokady_adresow: dict[str, float] = {}
        self.zwloka_po_bledzie_s = ZWLOKA_PO_BLEDZIE_S
        self.zwloka_przy_spowolnieniu_s = ZWLOKA_PRZY_SPOWOLNIENIU_S
        self._bledy_lacznie: deque[float] = deque()

    # --- moduł hasła ---------------------------------------------------------------------------

    def _funkcje_hasla(self) -> Any:
        modul = self._modul_hasla()
        return modul.wczytaj, modul.zgodne

    def _modul_hasla(self) -> Any:
        sciezka = self.ustawienia.haslo_modul
        if sciezka is None:
            raise BladAkcji("akcje-niedostepne", "Ten serwer nie przyjmuje hasła — naprawy wykonuje się z serwera " + self.ustawienia.serwer_akcji + ".")
        try:
            specyfikacja = importlib.util.spec_from_file_location("haslo_wlasciciela", sciezka)
            if specyfikacja is None or specyfikacja.loader is None:
                raise ImportError("brak ładowarki modułu")
            modul = importlib.util.module_from_spec(specyfikacja)
            specyfikacja.loader.exec_module(modul)
            modul.wczytaj, modul.zgodne  # noqa: B018 — brak funkcji to uszkodzony moduł, nie błąd usługi
            return modul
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
        return True, None, None

    # --- limit prób ----------------------------------------------------------------------------

    def sprawdz_blokady(self, zrodlo: str) -> None:
        """Odmowa `za-duzo-prob` (z czasem odblokowania), gdy ten adres jest zablokowany. Blokady są tylko na adres:
        blokada wszystkich naprawiałaby jedną rzecz, a psuła drugą — obcy mógłby nią odciąć właściciela od logowania."""
        with self._blokada:
            teraz = self._zegar()
            self._blokady_adresow = {a: do for a, do in self._blokady_adresow.items() if do > teraz}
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
            while self._bledy_lacznie and teraz - self._bledy_lacznie[0] > OKNO_SPOWOLNIENIA_S:
                self._bledy_lacznie.popleft()

    def _zwloka_po_bledzie(self) -> float:
        with self._blokada:
            spowolnienie = len(self._bledy_lacznie) >= PROG_SPOWOLNIENIA_LACZNIE
        return self.zwloka_przy_spowolnieniu_s if spowolnienie else self.zwloka_po_bledzie_s

    def _wyczysc_bledy_adresu(self, zrodlo: str) -> None:
        with self._blokada:
            self._bledy_adresow.pop(zrodlo, None)

    def sprawdz_haslo(self, haslo: str, zrodlo: str) -> None:
        """Przechodzi bez wyjątku tylko przy poprawnym haśle; błędne liczy do limitów i opóźnia odpowiedź.

        Sprawdzenia idą po kolei: równoczesne próby (każda z własnym tokenem) czekają, aż poprzednia zapisze swój
        wynik, więc limit 5 błędów z adresu obowiązuje też wtedy, gdy wiele prób przyjdzie naraz. Przy wielu błędach
        łącznie (z różnych adresów) błędna próba czeka dłużej, poprawna przechodzi bez czekania.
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
        time.sleep(self._zwloka_po_bledzie())
        raise BladAkcji("zle-haslo", "Nieprawidłowe hasło.")

    def ustaw_haslo(self, nowe: Any) -> None:
        """Nowe hasło właściciela przez moduł hasła (to samo hasło co /haslo w sesjach Claude); rozesłanie do
        pozostałych serwerów idzie w tle — gdy się nie uda, ponawia je timer danaco-haslo-wyslij."""
        modul = self._modul_hasla()
        minimum = int(getattr(modul, "MIN_DLUGOSC", 8))
        if not isinstance(nowe, str) or len(nowe) < minimum or len(nowe) > MAKS_DLUGOSC_HASLA:
            raise BladAkcji("haslo-za-krotkie", f"Nowe hasło musi mieć od {minimum} do {MAKS_DLUGOSC_HASLA} znaków.")
        try:
            modul.zapisz(nowe, tylko_nowe=False)
        except Exception as blad:  # noqa: BLE001 — moduł innego zespołu; błąd zapisu nie może zatrzymać usługi
            dziennik.blad_zrodla("haslo-zapis", blad)
            raise BladAkcji("blad-wykonania", "Nie udało się zapisać nowego hasła.") from blad
        rozeslij = getattr(modul, "rozeslij", None)
        if callable(rozeslij):
            threading.Thread(target=self._rozeslij, args=(rozeslij,), name="haslo-rozeslij", daemon=True).start()

    @staticmethod
    def _rozeslij(rozeslij: Any) -> None:
        try:
            niewyslane = rozeslij()
        except Exception as blad:  # noqa: BLE001
            dziennik.blad_zrodla("haslo-rozeslanie", blad)
            return
        if niewyslane:
            dziennik.blad(f"nowe hasło nie dotarło jeszcze do: {', '.join(niewyslane)} (ponowi timer danaco-haslo-wyslij)")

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

    # --- sesje logowania strony ----------------------------------------------------------------

    def rozpocznij_logowanie(self, haslo: str, zrodlo: str) -> str:
        """Pierwszy krok: hasło (z limitami prób). Zwraca token logowania wstępnego, ważny 5 minut dla adresu `zrodlo`."""
        self.sprawdz_haslo(haslo, zrodlo)
        token = secrets.token_urlsafe(32)
        with self._blokada:
            teraz = self._zegar()
            for stary in [k for k, wpis in self._wstepne.items() if wpis.wygasa <= teraz]:
                del self._wstepne[stary]
            while len(self._wstepne) >= MAKS_LOGOWAN_WSTEPNYCH:
                self._wstepne.popitem(last=False)
            self._wstepne[token] = LogowanieWstepne(zrodlo, teraz + WAZNOSC_LOGOWANIA_WSTEPNEGO_S)
        return token

    def rozpocznij_reset(self, zrodlo: str) -> str:
        """Logowanie wstępne bez hasła, tylko do ustawienia nowego hasła kodem z e-maila (najwyżej 3 na godzinę z adresu)."""
        self.sprawdz_blokady(zrodlo)
        token = secrets.token_urlsafe(32)
        with self._blokada:
            teraz = self._zegar()
            while self._resety and teraz - self._resety[0][0] > 3600:
                self._resety.popleft()
            z_adresu = sum(1 for _, adres in self._resety if adres == zrodlo)
            if z_adresu >= LIMIT_RESETOW_ADRESU_NA_GODZINE or len(self._resety) >= LIMIT_RESETOW_NA_GODZINE:
                raise BladAkcji("kod-limit", "Wysłano już kilka próśb o zmianę hasła. Spróbuj za godzinę.")
            self._resety.append((teraz, zrodlo))
            for stary in [k for k, wpis in self._wstepne.items() if wpis.wygasa <= teraz]:
                del self._wstepne[stary]
            while len(self._wstepne) >= MAKS_LOGOWAN_WSTEPNYCH:
                self._wstepne.popitem(last=False)
            self._wstepne[token] = LogowanieWstepne(zrodlo, teraz + WAZNOSC_LOGOWANIA_WSTEPNEGO_S, reset=True)
        return token

    def czy_reset(self, token: Any, zrodlo: str) -> bool:
        with self._blokada:
            return self._wstepne_wazne(token, zrodlo).reset

    def _wstepne_wazne(self, token: Any, zrodlo: str) -> LogowanieWstepne:
        """Wołać pod blokadą."""
        wpis = self._wstepne.get(token) if isinstance(token, str) else None
        if wpis is None or wpis.wygasa <= self._zegar() or wpis.zrodlo != zrodlo:
            raise BladAkcji("logowanie-wygaslo", "Czas na drugi krok logowania minął. Wpisz hasło jeszcze raz.")
        return wpis

    def wyzwanie_logowania(self, token: Any, zrodlo: str) -> bytes:
        """Losowe wyzwanie dla klucza dostępu, zapamiętane przy logowaniu wstępnym."""
        with self._blokada:
            wpis = self._wstepne_wazne(token, zrodlo)
            wpis.wyzwanie = secrets.token_bytes(32)
            return wpis.wyzwanie

    def odbierz_wyzwanie_logowania(self, token: Any, zrodlo: str) -> bytes:
        """Wyzwanie do weryfikacji odpowiedzi; jednorazowe."""
        with self._blokada:
            wpis = self._wstepne_wazne(token, zrodlo)
            wyzwanie, wpis.wyzwanie = wpis.wyzwanie, None
        if wyzwanie is None:
            raise BladAkcji("logowanie-wygaslo", "Rozpocznij logowanie kluczem dostępu jeszcze raz.")
        return wyzwanie

    def nowy_kod(self, token: Any, zrodlo: str) -> str:
        """Sześciocyfrowy kod do wysłania e-mailem; najwyżej 5 wysyłek na logowanie, nie częściej niż co 30 s."""
        with self._blokada:
            wpis = self._wstepne_wazne(token, zrodlo)
            teraz = self._zegar()
            if wpis.wysylki >= MAKS_WYSYLEK_KODU:
                raise BladAkcji("kod-limit", "Wysłano już kilka kodów. Zacznij logowanie od nowa.")
            if teraz - wpis.ostatnia_wysylka < ODSTEP_WYSYLKI_KODU_S:
                raise BladAkcji("kod-limit", "Kod został wysłany przed chwilą. Sprawdź skrzynkę albo poczekaj pół minuty.")
            kod = f"{secrets.randbelow(1_000_000):06d}"
            wpis.kod_skrot = hashlib.sha256(kod.encode("ascii")).digest()
            wpis.kod_wygasa = teraz + WAZNOSC_KODU_S
            wpis.proby_kodu = 0
            wpis.wysylki += 1
            wpis.ostatnia_wysylka = teraz
            wpis.wygasa = max(wpis.wygasa, wpis.kod_wygasa)
            return kod

    def sprawdz_kod(self, token: Any, zrodlo: str, kod: Any) -> None:
        """Poprawny kod przechodzi; błędny liczy się do limitu adresu jak złe hasło, a po 5 próbach unieważnia kod."""
        self.sprawdz_blokady(zrodlo)
        with self._blokada:
            wpis = self._wstepne_wazne(token, zrodlo)
            if wpis.kod_skrot is None or wpis.kod_wygasa <= self._zegar():
                raise BladAkcji("kod-niewazny", "Kod wygasł albo nie został wysłany. Wyślij nowy kod.")
            poprawny = isinstance(kod, str) and kod.strip().isdigit() and hmac.compare_digest(
                hashlib.sha256(kod.strip().encode("ascii")).digest(), wpis.kod_skrot,
            )
            if poprawny:
                return
            wpis.proby_kodu += 1
            if wpis.proby_kodu >= MAKS_PROB_KODU:
                wpis.kod_skrot = None
        self._zapisz_blad_hasla(zrodlo)
        time.sleep(self.zwloka_po_bledzie_s)
        raise BladAkcji("kod-zly", "Kod jest nieprawidłowy.")

    def zakoncz_logowanie(self, token: Any, zrodlo: str, opis: str = "") -> str:
        """Drugi krok zaliczony: logowanie wstępne znika, powstaje sesja."""
        with self._blokada:
            self._wstepne_wazne(token, zrodlo)
            del self._wstepne[token]
        self._wyczysc_bledy_adresu(zrodlo)
        return self._wydaj_sesje(zrodlo, opis)

    def _wydaj_sesje(self, zrodlo: str, opis: str = "") -> str:
        klucz = secrets.token_urlsafe(32)
        with self._blokada:
            teraz = self._zegar()
            for stary in [k for k, wpis in self._sesje.items() if wpis.wygasa <= teraz]:
                del self._sesje[stary]
            while len(self._sesje) >= MAKS_SESJI:
                self._sesje.popitem(last=False)
            self._sesje[klucz] = Sesja(zrodlo, teraz + BEZCZYNNOSC_SESJI_S, utworzono=self._zegar_unix(), ostatnio=self._zegar_unix(), opis=opis[:120])
        return klucz

    def zapisz_sesje(self, plik: Path) -> int:
        """Ważne sesje do pliku 0600 przy zatrzymaniu usługi, żeby wdrożenie albo restart nie wylogowywały właściciela.

        Czas wygaśnięcia liczy zegar monotoniczny systemu, który nie cofa się między uruchomieniami usługi; plik leży
        w /run, więc ponowne uruchomienie serwera go usuwa, a `wczytaj_sesje` odrzuca czasy spoza zakresu.
        """
        with self._blokada:
            teraz = self._zegar()
            wpisy = [
                {"klucz": k, "zrodlo": s.zrodlo, "wygasa": s.wygasa, "utworzono": s.utworzono, "ostatnio": s.ostatnio, "opis": s.opis}
                for k, s in self._sesje.items() if s.wygasa > teraz
            ]
        if not wpisy:
            plik.unlink(missing_ok=True)
            return 0
        tymczasowy = plik.with_name(plik.name + ".nowy")
        deskryptor = os.open(tymczasowy, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(deskryptor, "w", encoding="utf-8") as cel:
            json.dump(wpisy, cel)
        os.replace(tymczasowy, plik)
        return len(wpisy)

    def wczytaj_sesje(self, plik: Path) -> int:
        """Sesje zapisane przy poprzednim zatrzymaniu; plik jest usuwany od razu po odczycie."""
        try:
            dane = json.loads(plik.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return 0
        except (OSError, ValueError) as blad:
            dziennik.blad_zrodla("sesje-po-restarcie", blad)
            dane = []
        finally:
            plik.unlink(missing_ok=True)
        wczytane = 0
        with self._blokada:
            teraz = self._zegar()
            for wpis in dane if isinstance(dane, list) else []:
                try:
                    klucz, zrodlo, wygasa = wpis["klucz"], wpis["zrodlo"], float(wpis["wygasa"])
                    sesja = Sesja(zrodlo, wygasa, utworzono=float(wpis["utworzono"]), ostatnio=float(wpis["ostatnio"]), opis=str(wpis["opis"])[:120])
                except (KeyError, TypeError, ValueError):
                    continue
                if not (isinstance(klucz, str) and isinstance(zrodlo, str) and teraz < wygasa <= teraz + BEZCZYNNOSC_SESJI_S):
                    continue
                if len(self._sesje) < MAKS_SESJI:
                    self._sesje[klucz] = sesja
                    wczytane += 1
        return wczytane

    def sprawdz_sesje(self, klucz: str | None, zrodlo: str, aktywnosc: bool) -> None:
        """Przechodzi, gdy sesja jest ważna i pochodzi z tego samego adresu; `aktywnosc` przedłuża ją o godzinę."""
        with self._blokada:
            teraz = self._zegar()
            wpis = self._sesje.get(klucz) if isinstance(klucz, str) else None
            if wpis is None or wpis.wygasa <= teraz or wpis.zrodlo != zrodlo:
                if wpis is not None and wpis.wygasa <= teraz:
                    del self._sesje[klucz]
                raise BladAkcji("sesja-wygasla", "Zaloguj się, żeby zobaczyć stan serwerów.")
            if aktywnosc:
                wpis.wygasa = teraz + BEZCZYNNOSC_SESJI_S
                wpis.ostatnio = self._zegar_unix()

    def wyzwanie_rejestracji(self, klucz: str | None, zrodlo: str) -> bytes:
        """Wyzwanie dodania klucza dostępu dla zalogowanej sesji."""
        self.sprawdz_sesje(klucz, zrodlo, aktywnosc=True)
        with self._blokada:
            wpis = self._sesje[klucz]
            wpis.wyzwanie = secrets.token_bytes(32)
            wpis.wyzwanie_wygasa = self._zegar() + WAZNOSC_WYZWANIA_S
            return wpis.wyzwanie

    def odbierz_wyzwanie_rejestracji(self, klucz: str | None, zrodlo: str) -> bytes:
        self.sprawdz_sesje(klucz, zrodlo, aktywnosc=True)
        with self._blokada:
            wpis = self._sesje[klucz]
            wyzwanie, wazne = wpis.wyzwanie, wpis.wyzwanie_wygasa > self._zegar()
            wpis.wyzwanie = None
        if wyzwanie is None or not wazne:
            raise BladAkcji("klucz-niepoprawny", "Czas na dodanie urządzenia minął. Spróbuj jeszcze raz.")
        return wyzwanie

    @staticmethod
    def identyfikator_sesji(klucz: str) -> str:
        """Jawny identyfikator sesji do listy w profilu (skrót klucza, z którego klucza nie da się odtworzyć)."""
        return hashlib.sha256(klucz.encode("ascii")).hexdigest()[:16]

    def lista_sesji(self, biezaca: str | None) -> list[dict[str, Any]]:
        with self._blokada:
            teraz = self._zegar()
            return [
                {"id": self.identyfikator_sesji(k), "zrodlo": s.zrodlo, "utworzono": _iso(s.utworzono), "ostatnio": _iso(s.ostatnio),
                 "opis": s.opis, "biezaca": k == biezaca}
                for k, s in self._sesje.items() if s.wygasa > teraz
            ]

    def wyloguj_po_identyfikatorze(self, identyfikator: Any) -> bool:
        with self._blokada:
            klucz = next((k for k in self._sesje if self.identyfikator_sesji(k) == identyfikator), None)
            if klucz is None:
                return False
            del self._sesje[klucz]
            return True

    def wyloguj_inne(self, biezaca: str | None) -> int:
        with self._blokada:
            inne = [k for k in self._sesje if k != biezaca]
            for k in inne:
                del self._sesje[k]
            return len(inne)

    def kod_zmiany_email(self, klucz: str | None, zrodlo: str, email: str) -> str:
        """Kod potwierdzający nowy adres e-mail, zapamiętany w sesji (10 min, nie częściej niż co 30 s)."""
        self.sprawdz_sesje(klucz, zrodlo, aktywnosc=True)
        with self._blokada:
            wpis = self._sesje[klucz]
            teraz = self._zegar()
            if wpis.kod_email_wygasa and teraz - (wpis.kod_email_wygasa - WAZNOSC_KODU_S) < ODSTEP_WYSYLKI_KODU_S:
                raise BladAkcji("kod-limit", "Kod został wysłany przed chwilą. Sprawdź skrzynkę albo poczekaj pół minuty.")
            kod = f"{secrets.randbelow(1_000_000):06d}"
            wpis.kod_email, wpis.kod_email_skrot = email, hashlib.sha256(kod.encode("ascii")).digest()
            wpis.kod_email_wygasa, wpis.kod_email_proby = teraz + WAZNOSC_KODU_S, 0
            return kod

    def potwierdz_email(self, klucz: str | None, zrodlo: str, kod: Any) -> str:
        """Nowy adres e-mail po poprawnym kodzie; 5 błędnych prób unieważnia kod."""
        self.sprawdz_sesje(klucz, zrodlo, aktywnosc=True)
        with self._blokada:
            wpis = self._sesje[klucz]
            if wpis.kod_email_skrot is None or wpis.kod_email_wygasa <= self._zegar():
                raise BladAkcji("kod-niewazny", "Kod wygasł albo nie został wysłany. Wyślij nowy kod.")
            if isinstance(kod, str) and kod.strip().isdigit() and hmac.compare_digest(hashlib.sha256(kod.strip().encode("ascii")).digest(), wpis.kod_email_skrot):
                email, wpis.kod_email, wpis.kod_email_skrot = wpis.kod_email, None, None
                return email
            wpis.kod_email_proby += 1
            if wpis.kod_email_proby >= MAKS_PROB_KODU:
                wpis.kod_email_skrot = None
        raise BladAkcji("kod-zly", "Kod jest nieprawidłowy.")

    def wyloguj(self, klucz: str | None) -> None:
        with self._blokada:
            if isinstance(klucz, str):
                self._sesje.pop(klucz, None)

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
