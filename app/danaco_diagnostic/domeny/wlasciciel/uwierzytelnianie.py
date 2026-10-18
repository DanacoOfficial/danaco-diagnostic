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
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ...dziennik import dziennik
from ...pliki import zapisz_atomowo
from ...ustawienia import Ustawienia

WAZNOSC_TOKENU_S = 120
MAKS_TOKENOW = 20
# Po tylu błędnych hasłach z rzędu (z dowolnych adresów) logowanie hasłem jest zablokowane do zmiany hasła; właściciel
# dostaje e-mail z jednorazowym linkiem do ustawienia nowego (decyzja właściciela 07.10.2026).
LIMIT_BLEDNYCH_HASEL = 5
WAZNOSC_BILETU_S = 24 * 3600
NAZWA_PLIKU_BLOKADY = "blokada-hasla.json"
ZWLOKA_PO_BLEDZIE_S = 2.0
KOMUNIKAT_BLOKADY = ("Logowanie jest zablokowane po 5 błędnych hasłach. Ustaw nowe hasło linkiem z e-maila "
                     "albo przez „Nie pamiętam hasła”.")
MAKS_DLUGOSC_HASLA = 256
TOLERANCJA_CZASU_S = 30
WAZNOSC_NONCE_S = 120
NAZWA_PLIKU_NONCE = "nonce"
BEZCZYNNOSC_SESJI_S = 3600
MAKS_SESJI = 10
# Konto próbne do dowodów przeglądarkowych (dokumentacja/bezpieczenstwo.md): sesja roli „dowody” — tylko odczyt widoków, bez napraw
# i zapisów, ważna bezwzględnie 24 h, wydawana wyłącznie usłudze bez gniazda Caddy i adresu publicznego (staging, próba lokalna).
ROLA_WLASCICIEL = "wlasciciel"
ROLA_DOWODY = "dowody"
WAZNOSC_KONTA_PROBNEGO_S = 24 * 3600
WAZNOSC_LOGOWANIA_WSTEPNEGO_S = 300
# Osobno dla logowań po haśle i dla próśb o reset (bez hasła): prośby o reset z obcych adresów nie wypierają trwającego logowania właściciela.
MAKS_LOGOWAN_WSTEPNYCH = 10
WAZNOSC_KODU_S = 600
MAKS_PROB_KODU = 5
MAKS_WYSYLEK_KODU = 5
ODSTEP_WYSYLKI_KODU_S = 30
WAZNOSC_WYZWANIA_S = 180
# Prośby o reset hasła: limit na adres i wyższy łączny, żeby obcy adres nie zablokował resetu właścicielowi.
LIMIT_RESETOW_ADRESU_NA_GODZINE = 3
LIMIT_RESETOW_NA_GODZINE = 20
# E-mail o resecie hasła na jeden adres docelowy najwyżej raz na 10 minut: obcy nie zaleje skrzynki właściciela prośbami o reset.
ODSTEP_EMAILI_RESETU_S = 600
# Błędne kody z e-maila liczone łącznie dla wszystkich logowań i próśb o reset: sześciocyfrowy kod ma milion wartości, a każda nowa
# prośba o reset (bez hasła) daje kolejne próby, więc limit na pojedynczy kod nie chroni przed zgadywaniem rozłożonym na wiele próśb.
LIMIT_BLEDNYCH_KODOW_NA_GODZINE = 15


class BladAkcji(Exception):
    """Odmowa albo błąd akcji z kodem błędu z dokumentacja/kontrakt-api.md i zdaniem dla właściciela."""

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
    rola: str = ROLA_WLASCICIEL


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
    kod_potwierdzony: bool = False


@dataclass
class Token:
    serwer: str
    akcja: str
    cel: str
    zrodlo: str
    wygasa: float
    sekret: str | None = field(default=None, repr=False)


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
        self._wstepne_logowan: OrderedDict[str, LogowanieWstepne] = OrderedDict()
        self._wstepne_resetow: OrderedDict[str, LogowanieWstepne] = OrderedDict()
        self._resety: deque[tuple[float, str]] = deque()
        self._emaile_resetow: dict[str, float] = {}
        # Osobno dla logowania (po haśle) i dla resetu hasła (bez hasła): obcy, który nie zna hasła, nie zablokuje kodów logowania właściciela.
        self._bledne_kody: dict[bool, deque[float]] = {False: deque(), True: deque()}
        self.zwloka_po_bledzie_s = ZWLOKA_PO_BLEDZIE_S
        self.plik_blokady = ustawienia.profil.parent / NAZWA_PLIKU_BLOKADY
        self._stan_blokady: dict[str, Any] | None = None
        # Wywoływane po zablokowaniu z jednorazowym biletem zmiany hasła i adresami błędnych prób (e-mail do właściciela).
        self.po_zablokowaniu: Callable[[str, list[str]], None] | None = None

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
            # Naprawy przyjmuje jeden serwer (serwer akcji); panel tego serwera tylko je pokazuje. Połączenie z serwerem akcji działa niezależnie od tego.
            return False, (f"Naprawy wykonuje panel serwera {self.ustawienia.serwer_akcji}; panel serwera {self.ustawienia.serwer} "
                           f"tylko je pokazuje. Otwórz panel serwera {self.ustawienia.serwer_akcji}, aby coś naprawić."), "akcje-niedostepne"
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

    @staticmethod
    def _odcisk(zapis: Any) -> str:
        return hashlib.sha256(kanoniczny_json(zapis).encode("utf-8")).hexdigest()

    def _blokada_hasla(self) -> dict[str, Any]:
        """Licznik błędnych haseł i blokada; trzymane też w pliku 0600 obok profilu, więc restart ich nie zeruje.
        Wołać pod `_blokada`."""
        if self._stan_blokady is None:
            try:
                dane = json.loads(self.plik_blokady.read_text(encoding="utf-8"))
            except FileNotFoundError:
                dane = {}
            except (OSError, ValueError) as blad:
                dziennik.blad_zrodla("blokada-hasla", blad)
                dane = {}
            self._stan_blokady = dane if isinstance(dane, dict) else {}
        return self._stan_blokady

    def _zapisz_blokade(self, stan: dict[str, Any]) -> None:
        """Wołać pod `_blokada`. Błąd zapisu zostaje w dzienniku; stan w pamięci obowiązuje dalej."""
        self._stan_blokady = stan
        try:
            zapisz_atomowo(self.plik_blokady, json.dumps(stan), 0o600)
        except OSError as blad:
            dziennik.blad_zrodla("blokada-hasla", blad)

    def _zablokowane(self, zapis: Any) -> bool:
        """Wołać pod `_blokada`. Zmiana hasła dowolną drogą (strona, /haslo-ustaw w sesji Claude) zdejmuje blokadę."""
        stan = self._blokada_hasla()
        if not stan.get("zablokowano"):
            return False
        if zapis is not None and stan.get("odcisk") != self._odcisk(zapis):
            self._zapisz_blokade({})
            return False
        return True

    def sprawdz_blokady(self, zrodlo: str) -> None:
        """Odmowa `haslo-zablokowane`, gdy logowanie hasłem jest zablokowane do zmiany hasła."""
        zapis = None
        if self.ustawienia.haslo_modul is not None:
            try:
                zapis = self._funkcje_hasla()[0]()
            except Exception:  # noqa: BLE001 — odczyt sprawdzi jeszcze raz sprawdz_haslo i zgłosi błąd właścicielowi
                zapis = None
        with self._blokada:
            if self._zablokowane(zapis):
                raise BladAkcji("haslo-zablokowane", KOMUNIKAT_BLOKADY)

    def _zapisz_blad_hasla(self, zrodlo: str, zapis: Any) -> str | None:
        """Liczy błędne hasło; przy limicie blokuje logowanie i zwraca jednorazowy bilet zmiany hasła."""
        with self._blokada:
            stan = dict(self._blokada_hasla())
            adresy = [a for a in stan.get("adresy", []) if isinstance(a, str) and a != zrodlo][-9:] + [zrodlo]
            stan.update(bledy=int(stan.get("bledy", 0)) + 1, adresy=adresy)
            bilet = None
            if stan["bledy"] >= LIMIT_BLEDNYCH_HASEL:
                bilet = secrets.token_urlsafe(32)
                stan.update(zablokowano=self._zegar_unix(), odcisk=self._odcisk(zapis),
                            bilet=hashlib.sha256(bilet.encode("ascii")).hexdigest(), bilet_wygasa=self._zegar_unix() + WAZNOSC_BILETU_S)
            self._zapisz_blokade(stan)
            return bilet

    def _wyczysc_bledy(self) -> None:
        with self._blokada:
            if self._blokada_hasla():
                self._zapisz_blokade({})

    def sprawdz_haslo(self, haslo: str, zrodlo: str) -> None:
        """Przechodzi bez wyjątku tylko przy poprawnym haśle; błędne liczy do limitu i opóźnia odpowiedź.

        Sprawdzenia idą po kolei, więc limit obowiązuje też wtedy, gdy wiele prób przyjdzie naraz. Poprawne hasło
        zeruje licznik; piąte błędne z rzędu blokuje logowanie hasłem do zmiany hasła i wysyła właścicielowi link.
        """
        with self._kolejka_hasel:
            wczytaj, zgodne = self._funkcje_hasla()
            try:
                zapis = wczytaj()
            except Exception as blad:
                dziennik.blad_zrodla("haslo-odczyt", blad)
                raise BladAkcji("akcje-niedostepne", "Nie udało się odczytać hasła właściciela.") from blad
            if zapis is None:
                raise BladAkcji("haslo-nieustawione", "Hasło właściciela nie jest ustawione, więc naprawy są wyłączone.")
            with self._blokada:
                if self._zablokowane(zapis):
                    raise BladAkcji("haslo-zablokowane", KOMUNIKAT_BLOKADY)
            if not haslo or len(haslo) > MAKS_DLUGOSC_HASLA:
                poprawne = False
            else:
                try:
                    poprawne = bool(zgodne(haslo, zapis))
                except Exception as blad:
                    dziennik.blad_zrodla("haslo-sprawdzenie", blad)
                    raise BladAkcji("akcje-niedostepne", "Nie udało się sprawdzić hasła.") from blad
            if poprawne:
                self._wyczysc_bledy()
                return
            bilet = self._zapisz_blad_hasla(zrodlo, zapis)
            time.sleep(self.zwloka_po_bledzie_s)
        if bilet is not None:
            with self._blokada:
                adresy = list(self._blokada_hasla().get("adresy", []))
            dziennik.akcja("uwaga", zdarzenie="blokada-hasla", zrodlo=zrodlo, wynik="zablokowano",
                           komunikat=f"Logowanie hasłem zablokowane po {LIMIT_BLEDNYCH_HASEL} błędnych hasłach.")
            if self.po_zablokowaniu is not None:
                try:
                    self.po_zablokowaniu(bilet, adresy)
                except Exception as blad:  # noqa: BLE001 — blokada obowiązuje także bez e-maila
                    dziennik.blad_zrodla("blokada-hasla-poczta", blad)
            raise BladAkcji("haslo-zablokowane", KOMUNIKAT_BLOKADY)
        raise BladAkcji("zle-haslo", "Nieprawidłowe hasło.")

    def sprawdz_nowe_haslo(self, nowe: Any) -> Any:
        """Odmowa `haslo-za-krotkie`, gdy nowe hasło nie spełnia wymagań modułu hasła; zwraca moduł. Wołane przed krokami, których nie
        da się powtórzyć (wyzwanie klucza dostępu), żeby błąd w haśle nie unieważniał ich."""
        modul = self._modul_hasla()
        minimum = int(getattr(modul, "MIN_DLUGOSC", 8))
        if not isinstance(nowe, str) or len(nowe) < minimum or len(nowe) > MAKS_DLUGOSC_HASLA:
            raise BladAkcji("haslo-za-krotkie", f"Nowe hasło musi mieć od {minimum} do {MAKS_DLUGOSC_HASLA} znaków.")
        return modul

    def ustaw_haslo(self, nowe: Any) -> None:
        """Nowe hasło właściciela przez moduł hasła (to samo hasło co /haslo w sesjach Claude); rozesłanie do
        pozostałych serwerów idzie w tle — gdy się nie uda, ponawia je timer danaco-haslo-wyslij."""
        modul = self.sprawdz_nowe_haslo(nowe)
        try:
            modul.zapisz(nowe, tylko_nowe=False)
        except Exception as blad:  # moduł innego zespołu; błąd zapisu nie może zatrzymać usługi
            dziennik.blad_zrodla("haslo-zapis", blad)
            raise BladAkcji("blad-wykonania", "Nie udało się zapisać nowego hasła.") from blad
        self._wyczysc_bledy()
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

    def wydaj_token(self, serwer: str, akcja: str, cel: dict[str, Any], zrodlo: str, sekret: str | None = None) -> str:
        token = secrets.token_urlsafe(32)
        with self._blokada:
            teraz = self._zegar()
            for stary in [t for t, wpis in self._tokeny.items() if wpis.wygasa <= teraz]:
                del self._tokeny[stary]
            while len(self._tokeny) >= MAKS_TOKENOW:
                self._tokeny.popitem(last=False)
            self._tokeny[token] = Token(serwer, akcja, kanoniczny_json(cel), zrodlo, teraz + WAZNOSC_TOKENU_S, sekret)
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
        with self._blokada:
            return self._dodaj_wstepne(LogowanieWstepne(zrodlo, self._zegar() + WAZNOSC_LOGOWANIA_WSTEPNEGO_S))

    def _kolejka_wstepnych(self, reset: bool) -> OrderedDict[str, LogowanieWstepne]:
        return self._wstepne_resetow if reset else self._wstepne_logowan

    def _dodaj_wstepne(self, wpis: LogowanieWstepne) -> str:
        """Nowe logowanie wstępne w kolejce logowań albo resetów (po 10, najstarsze wypierane); zwraca jego token. Wołać pod `_blokada`."""
        kolejka = self._kolejka_wstepnych(wpis.reset)
        teraz = self._zegar()
        for stary in [k for k, istniejacy in kolejka.items() if istniejacy.wygasa <= teraz]:
            del kolejka[stary]
        while len(kolejka) >= MAKS_LOGOWAN_WSTEPNYCH:
            kolejka.popitem(last=False)
        token = secrets.token_urlsafe(32)
        kolejka[token] = wpis
        return token

    def rozpocznij_reset(self, zrodlo: str) -> str:
        """Logowanie wstępne bez hasła, tylko do ustawienia nowego hasła kodem z e-maila (najwyżej 3 na godzinę z adresu).
        Działa także przy zablokowanym logowaniu — to droga do odblokowania."""
        with self._blokada:
            teraz = self._zegar()
            while self._resety and teraz - self._resety[0][0] > 3600:
                self._resety.popleft()
            z_adresu = sum(1 for _, adres in self._resety if adres == zrodlo)
            if z_adresu >= LIMIT_RESETOW_ADRESU_NA_GODZINE or len(self._resety) >= LIMIT_RESETOW_NA_GODZINE:
                raise BladAkcji("kod-limit", "Wysłano już kilka próśb o zmianę hasła. Spróbuj za godzinę.")
            self._resety.append((teraz, zrodlo))
            return self._dodaj_wstepne(LogowanieWstepne(zrodlo, teraz + WAZNOSC_LOGOWANIA_WSTEPNEGO_S, reset=True))

    def sprawdz_odstep_emaila_resetu(self, adres: str) -> None:
        """Odmowa `kod-limit`, gdy na `adres` poszedł e-mail o resecie hasła w ciągu ostatnich 10 minut (kod z niego nadal działa)."""
        with self._blokada:
            ostatni = self._emaile_resetow.get(adres)
            if ostatni is not None and self._zegar() - ostatni < ODSTEP_EMAILI_RESETU_S:
                raise BladAkcji("kod-limit", "Kod zmiany hasła został już wysłany e-mailem w ciągu ostatnich 10 minut. Sprawdź skrzynkę "
                                "(także folder ze spamem) i wpisz kod z tej wiadomości.")

    def odnotuj_email_resetu(self, adres: str) -> None:
        with self._blokada:
            self._emaile_resetow[adres] = self._zegar()

    def uzyj_biletu(self, bilet: Any, zrodlo: str) -> str:
        """Link z e-maila o blokadzie: jednorazowy bilet zastępuje kod z e-maila przy ustawieniu nowego hasła."""
        with self._blokada:
            stan = self._blokada_hasla()
            skrot = stan.get("bilet")
            dobry = (isinstance(bilet, str) and isinstance(skrot, str) and bool(stan.get("zablokowano"))
                     and float(stan.get("bilet_wygasa") or 0) > self._zegar_unix()
                     and hmac.compare_digest(hashlib.sha256(bilet.encode("utf-8", "surrogateescape")).hexdigest(), skrot))
            if not dobry:
                raise BladAkcji("bilet-niewazny", "Link do zmiany hasła wygasł albo został już użyty. Wybierz „Nie pamiętam hasła”.")
            self._zapisz_blokade({k: v for k, v in stan.items() if k not in ("bilet", "bilet_wygasa")})
            return self._dodaj_wstepne(LogowanieWstepne(zrodlo, self._zegar() + WAZNOSC_LOGOWANIA_WSTEPNEGO_S, reset=True, kod_potwierdzony=True))

    def czy_reset(self, token: Any, zrodlo: str) -> bool:
        with self._blokada:
            return self._wstepne_wazne(token, zrodlo).reset

    def _wstepne_wazne(self, token: Any, zrodlo: str) -> LogowanieWstepne:
        """Wołać pod blokadą. Token jest losowy, więc szukany jest w obu kolejkach (logowań i resetów)."""
        wpis = (self._wstepne_logowan.get(token) or self._wstepne_resetow.get(token)) if isinstance(token, str) else None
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
        """Poprawny kod przechodzi; błędny opóźnia odpowiedź, a po 5 próbach unieważnia kod. Zmiana hasła linkiem
        z e-maila o blokadzie kodu nie wymaga (link już potwierdził skrzynkę)."""
        with self._blokada:
            wpis = self._wstepne_wazne(token, zrodlo)
            if wpis.reset and wpis.kod_potwierdzony:
                return
            if wpis.kod_skrot is None or wpis.kod_wygasa <= self._zegar():
                raise BladAkcji("kod-niewazny", "Kod wygasł albo nie został wysłany. Wyślij nowy kod.")
            teraz = self._zegar()
            bledne = self._bledne_kody[wpis.reset]
            while bledne and teraz - bledne[0] > 3600:
                bledne.popleft()
            if len(bledne) >= LIMIT_BLEDNYCH_KODOW_NA_GODZINE:
                raise BladAkcji("kod-limit", "Wpisano zbyt wiele błędnych kodów. Kody są wstrzymane na godzinę.")
            poprawny = isinstance(kod, str) and kod.strip().isascii() and kod.strip().isdigit() and hmac.compare_digest(
                hashlib.sha256(kod.strip().encode("ascii")).digest(), wpis.kod_skrot,
            )
            if poprawny:
                return
            wpis.proby_kodu += 1
            bledne.append(teraz)
            if wpis.proby_kodu >= MAKS_PROB_KODU:
                wpis.kod_skrot = None
        time.sleep(self.zwloka_po_bledzie_s)
        raise BladAkcji("kod-zly", "Kod jest nieprawidłowy.")

    def zakoncz_logowanie(self, token: Any, zrodlo: str, opis: str = "", reset: bool = False) -> str:
        """Drugi krok zaliczony: logowanie wstępne znika, powstaje sesja. Logowanie wstępne zmiany hasła (bez hasła)
        daje sesję tylko po ustawieniu nowego hasła (`reset=True`), nigdy samym kodem albo kluczem dostępu."""
        with self._blokada:
            wpis = self._wstepne_wazne(token, zrodlo)
            if wpis.reset != reset:
                raise BladAkcji("logowanie-wygaslo", "Zacznij logowanie od nowa.")
            del self._kolejka_wstepnych(wpis.reset)[token]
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

    def wydaj_konto_probne(self, zrodlo: str = "127.0.0.1") -> str:
        """Klucz sesji konta próbnego (rola „dowody”, 24 h bez przedłużania). Tylko usługa bez gniazda Caddy i bez adresu publicznego
        (staging, próba lokalna): na produkcji odmawia, a żadna trasa HTTP ani polecenie programu tego nie wywołuje."""
        u = self.ustawienia
        if u.adres_publiczny or u.gniazdo_caddy or getattr(u, "port_caddy", None):
            raise BladAkcji("brak-dostepu", "Konto próbne działa tylko w usłudze próbnej bez gniazda Caddy i adresu publicznego (staging).")
        klucz = secrets.token_urlsafe(32)
        with self._blokada:
            teraz = self._zegar()
            for stary in [k for k, wpis in self._sesje.items() if wpis.wygasa <= teraz]:
                del self._sesje[stary]
            while len(self._sesje) >= MAKS_SESJI:
                self._sesje.popitem(last=False)
            self._sesje[klucz] = Sesja(zrodlo, teraz + WAZNOSC_KONTA_PROBNEGO_S, utworzono=self._zegar_unix(), ostatnio=self._zegar_unix(),
                                       opis="Konto próbne (dowody, 24 h)", rola=ROLA_DOWODY)
        return klucz

    def rola_sesji(self, klucz: str | None) -> str | None:
        """Rola ważnej sesji (`wlasciciel` albo `dowody`); `None`, gdy sesji nie ma albo wygasła."""
        with self._blokada:
            wpis = self._sesje.get(klucz) if isinstance(klucz, str) else None
            return wpis.rola if wpis is not None and wpis.wygasa > self._zegar() else None

    def zapisz_sesje(self, plik: Path) -> int:
        """Ważne sesje do pliku 0600 przy zatrzymaniu usługi, żeby wdrożenie albo restart nie wylogowywały właściciela.

        Czas wygaśnięcia liczy zegar monotoniczny systemu, który nie cofa się między uruchomieniami usługi; plik leży
        w /run, więc ponowne uruchomienie serwera go usuwa, a `wczytaj_sesje` odrzuca czasy spoza zakresu.
        """
        with self._blokada:
            teraz = self._zegar()
            wpisy = [
                {"klucz": k, "zrodlo": s.zrodlo, "wygasa": s.wygasa, "utworzono": s.utworzono, "ostatnio": s.ostatnio, "opis": s.opis}
                for k, s in self._sesje.items() if s.wygasa > teraz and s.rola == ROLA_WLASCICIEL
            ]
        if not wpisy:
            plik.unlink(missing_ok=True)
            return 0
        zapisz_atomowo(plik, json.dumps(wpisy), 0o600)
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
                # Konto próbne wygasa bezwzględnie po 24 h; aktywność tylko odnotowuje czas.
                if wpis.rola == ROLA_WLASCICIEL:
                    wpis.wygasa = teraz + BEZCZYNNOSC_SESJI_S
                wpis.ostatnio = self._zegar_unix()

    def sesja_wazna(self, klucz: str | None) -> bool:
        """Czy sesja istnieje i nie wygasła; niczego nie przedłuża i nie sprawdza adresu (dla wątków, które pilnują sesji w tle)."""
        with self._blokada:
            wpis = self._sesje.get(klucz) if isinstance(klucz, str) else None
            return wpis is not None and wpis.wygasa > self._zegar()

    def opis_sesji(self, klucz: str | None) -> str:
        """Jak założono sesję (nazwa klucza dostępu, „Kod z e-maila” albo „Reset hasła”); pusty tekst, gdy sesja nie ma opisu."""
        with self._blokada:
            wpis = self._sesje.get(klucz) if isinstance(klucz, str) else None
            return wpis.opis if wpis is not None else ""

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
            if isinstance(kod, str) and kod.strip().isascii() and kod.strip().isdigit() and hmac.compare_digest(hashlib.sha256(kod.strip().encode("ascii")).digest(), wpis.kod_email_skrot):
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

    def podpisz(self, tresc: dict[str, Any], dla: str | None = None) -> tuple[str, str]:
        """(treść jako kanoniczny JSON, podpis HMAC-SHA256 w hex) polecenia dla innego serwera Danaco. `dla` to nazwa serwera-adresata:
        wchodzi do podpisanej treści, więc pozostałe serwery ze wspólnym kluczem odrzucą to polecenie, gdyby ktoś je im powtórzył."""
        pelna = {**tresc, "zlecil": self.ustawienia.serwer, "czas": int(self._zegar_unix()), "nonce": secrets.token_hex(16)}
        if dla is not None:
            pelna["dla"] = dla
        tekst = kanoniczny_json(pelna)
        return tekst, hmac.new(self._klucz(), tekst.encode("utf-8"), hashlib.sha256).hexdigest()

    def zweryfikuj_podpis(self, tresc: str, podpis: str) -> dict[str, Any]:
        """Zwraca treść polecenia dopiero po sprawdzeniu podpisu, okna czasu, nadawcy, adresata (pole `dla`) i jednorazowości nonce."""
        if self.ustawienia.serwer_wydaje_polecenia:
            raise BladAkcji("zrodlo-niedozwolone", "Ten serwer wydaje polecenia i nie przyjmuje ich od innych serwerów.")
        oczekiwany = hmac.new(self._klucz(), tresc.encode("utf-8"), hashlib.sha256).hexdigest()
        if not isinstance(podpis, str) or not hmac.compare_digest(oczekiwany.encode("ascii"), podpis.encode("utf-8", "replace")):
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
        # Adresat: polecenie podpisane dla innego serwera nie zostanie tu wykonane, choć klucz jest wspólny. Treść bez pola `dla` jest
        # jeszcze przyjmowana (okres przejściowy, decyzja D-15); wymaganie pola po wdrożeniu na wszystkich serwerach.
        if "dla" in dane and dane["dla"] != self.ustawienia.serwer:
            raise BladAkcji("zrodlo-niedozwolone", f"To polecenie było przeznaczone dla serwera {dane['dla']}.")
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
