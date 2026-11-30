# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Zamknięta lista akcji naprawczych: walidacja celu, opis dla okna potwierdzenia i wykonanie.

Każda akcja przechodzi trzy kroki: `przygotuj` (opis, skutki, ryzyko i jednorazowy token), `wykonaj` (token, hasło bez
zalogowania, ponowna walidacja celu) i wpis w dzienniku. Akcje na drugim serwerze wykonuje on
sam, na polecenie podpisane przez serwer naprawczy, i walidacje powtarza u siebie na żywych danych.
"""

import contextlib
import json
import os
import re
import select
import signal
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from functools import partial
from pathlib import Path
from typing import Any

from . import task_actions as akcje_zadan, management_actions as akcje_zarzadzania, updates as aktualizacje, backup_restore_actions, containers as kontenery, trash as kosz, critical as krytyczne, vms as maszyny, password_verified, connections as polaczenia, directory_check as porzadek, processes as procesy, repair_actions_common, repair_preflight, repair_queue, repair_queue_actions, repair_verification, session_processes as sesje, system, group_termination as zakonczenie_grup, services_management as zarzadzanie_uslugami
from .access import KONTA, WZOR_ODCISKU, BladBrakuWzorca, BladDostepu, Dostep, etykieta_klucza
from .log import dziennik
from .context import BladZrodla, Kontekst, bajty_tekst, czas_lokalny, czas_trwania, iso, liczba_z_nazwa, polecenie_systemowe, unix_z_iso, zakoncz_zdanie
from .processes import Proces
from .neighbors import Sasiedzi
from .settings import Ustawienia
from .authentication import BladAkcji, Uwierzytelnianie

RODZAJE_AKTUALIZACJI = {akcja: rodzaj for rodzaj, akcja in aktualizacje.AKCJE_ZADAN.items()}
AKCJE = (
    "zakoncz-proces", "zakoncz-pozostalosci", *zarzadzanie_uslugami.AKCJE_USLUG, "zwolnij-pamiec-podreczna", "zatrzymaj-maszyne", "restart-serwera",
    "sprawdz-dostep", "porzadek-procesow", "zapamietaj-wzorzec-dostepu", "przywroc-dostep", "przywroc-klucze-ssh", "uruchom-ponownie-tunel", "usun-obcy-klucz",
    "dodaj-klucz-ssh", polaczenia.AKCJA_TESTU, polaczenia.AKCJA_NAPRAWY,
    *akcje_zadan.AKCJE_ZADAN, *RODZAJE_AKTUALIZACJI, *akcje_zarzadzania.AKCJE, "uruchom-maszyne", "odswiez-stan-kosza",
)
# Czynności bez zmiany w systemie, bez okna potwierdzenia i bez wpisu w dzienniku akcji. „odswiez-stan-kosza” wysyła tylko serwer do serwera
# (po zmianie kosza na drugim serwerze), żeby jego stan od razu pokazał nowy kosz.
AKCJE_ODCZYTU = ("sprawdz-dostep", "porzadek-procesow", "odswiez-stan-kosza", polaczenia.AKCJA_TESTU)
AKCJE_JEDNOCZESNE_POJEDYNCZO = ("zwolnij-pamiec-podreczna", "restart-serwera", "przywroc-dostep", "uruchom-ponownie-tunel", "zakoncz-pozostalosci", "przeladuj-caddy", polaczenia.AKCJA_NAPRAWY, "przywroc-z-kopii")
ZRODLO_ZADANIA: ContextVar[str | None] = ContextVar("zrodlo_zadania", default=None)
SEKRET_ZADANIA: ContextVar[str | None] = ContextVar("sekret_zadania", default=None)
# Pozycja kolejki napraw, której akcja jest teraz wykonywana: koniec długiego zadania ocenia wtedy weryfikacja pozycji, a nie osobny wpis „weryfikacja” zadania.
KOLEJKA_WYKONANIA: ContextVar[str | None] = ContextVar("kolejka_wykonania", default=None)
JEDNOSTKA_RESTARTU = "danaco-diagnostic-restart"
OPOZNIENIE_RESTARTU_S = 15
CZAS_PROSBY_O_KONIEC_S = 10.0
CZAS_ZAKONCZENIA_SILA_S = 5.0
OPOZNIENIE_WLASNEGO_KONCA_S = 2.0
LIMIT_POLECENIA_ZDALNEGO_S = 150.0
LIMIT_PRZYGOTOWANIA_ZDALNEGO_S = 30.0
LIMIT_SPRAWDZENIA_DOSTEPU_S = 60.0
SCIEZKA_ZRZUTU_PAMIECI = "/proc/sys/vm/drop_caches"
ETYKIETY_STANU = {
    "dziala": "działa", "awaria": "zatrzymana z błędem", "uruchamia": "uruchamia się",
    "zatrzymuje": "zatrzymuje się", "zatrzymana": "zatrzymana",
}
WZOR_STREFY = maszyny.WZOR_STREFY
ETYKIETY_RYZYKA = {"niskie": "Niskie ryzyko", "srednie": "Średnie ryzyko", "wysokie": "Wysokie ryzyko"}
POWODY_RYZYKA_PROCESU = {
    "sierota": "proces został po zakończonej sesji albo usuniętym katalogu i nikt na niego nie czeka.",
    "zapomniany": "proces od wielu godzin prawie nic nie robi i wygląda na pozostałość po próbach.",
    "zatrzymany": "proces jest wstrzymany i teraz nic nie robi.",
    "wiszacy": "proces czeka na dysk lub urządzenie i może nie dać się zakończyć, dopóki to oczekiwanie trwa.",
}
RYZYKO_ZWYKLEGO_PROCESU = "to działający proces, który może być komuś potrzebny; program, do którego należy, może przestać działać poprawnie."
MAKS_DLUGOSC_WARTOSCI_W_DZIENNIKU = 200
MAKS_DLUGOSC_KLUCZA = 4096


def _zle_zadanie(opis: str) -> BladAkcji:
    return BladAkcji("zle-zadanie", opis)


def _do_dziennika(wartosc: Any) -> Any:
    """Wartość z żądania, które nie przeszło walidacji, do wpisu w dzienniku; zbyt długa zostaje skrócona do tekstu."""
    tekst = wartosc if isinstance(wartosc, str) else json.dumps(wartosc, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return wartosc if len(tekst) <= MAKS_DLUGOSC_WARTOSCI_W_DZIENNIKU else tekst[:MAKS_DLUGOSC_WARTOSCI_W_DZIENNIKU]


def _cel_pusty(cel: Any) -> dict[str, Any]:
    if cel not in ({}, None):
        raise _zle_zadanie("Ta akcja nie przyjmuje żadnych parametrów.")
    return {}


def _cel_proces(cel: Any) -> dict[str, Any]:
    if not isinstance(cel, dict) or set(cel) != {"pid", "start"}:
        raise _zle_zadanie("Proces trzeba wskazać numerem (pid) i czasem startu (start).")
    pid, start = cel["pid"], cel["start"]
    if isinstance(pid, bool) or not isinstance(pid, int) or not 1 <= pid <= 4194304:
        raise _zle_zadanie("Numer procesu jest niepoprawny.")
    if not isinstance(start, str) or not (start.isascii() and start.isdigit()) or len(start) > 20:
        raise _zle_zadanie("Czas startu procesu jest niepoprawny.")
    return {"pid": pid, "start": start}


def _cel_pozostalosci(cel: Any) -> dict[str, Any]:
    if isinstance(cel, dict) and cel == {"wszystkie": True}:
        return {"wszystkie": True}
    grupa = cel.get("grupa") if isinstance(cel, dict) and set(cel) == {"grupa"} else None
    if not isinstance(grupa, str) or not re.fullmatch(r"[A-Za-z0-9_.:@-]{1,160}", grupa):
        raise _zle_zadanie("Pozostałości trzeba wskazać identyfikatorem grupy (grupa) albo wszystkie naraz (wszystkie: true).")
    return {"grupa": grupa}


def _cel_usluga(cel: Any) -> dict[str, Any]:
    if not isinstance(cel, dict) or set(cel) != {"jednostka"}:
        raise _zle_zadanie("Usługę trzeba wskazać nazwą jednostki (jednostka).")
    jednostka = cel["jednostka"]
    if not zarzadzanie_uslugami.nazwa_poprawna(jednostka):
        raise _zle_zadanie("Nazwa usługi jest niepoprawna.")
    return {"jednostka": jednostka}


def _cel_maszyna(cel: Any) -> dict[str, Any]:
    if not isinstance(cel, dict) or set(cel) != {"strefa", "gniazdo"}:
        raise _zle_zadanie("Maszynę trzeba wskazać strefą i numerem gniazda.")
    strefa, gniazdo = cel["strefa"], cel["gniazdo"]
    if not isinstance(strefa, str) or not WZOR_STREFY.fullmatch(strefa):
        raise _zle_zadanie("Nazwa strefy maszyn jest niepoprawna.")
    if isinstance(gniazdo, bool) or not isinstance(gniazdo, int) or not 1 <= gniazdo <= maszyny.MAKS_NUMER_GNIAZDA:
        raise _zle_zadanie("Numer gniazda maszyny jest niepoprawny.")
    return {"strefa": strefa, "gniazdo": gniazdo}


def _cel_strefa(cel: Any) -> dict[str, Any]:
    if not isinstance(cel, dict) or set(cel) != {"strefa"}:
        raise _zle_zadanie("Strefę maszyn trzeba wskazać nazwą (strefa).")
    if not isinstance(cel["strefa"], str) or not WZOR_STREFY.fullmatch(cel["strefa"]):
        raise _zle_zadanie("Nazwa strefy maszyn jest niepoprawna.")
    return {"strefa": cel["strefa"]}


def _cel_obcy_klucz(cel: Any) -> dict[str, Any]:
    if not isinstance(cel, dict) or set(cel) != {"konto", "odcisk"}:
        raise _zle_zadanie("Klucz trzeba wskazać kontem (konto) i odciskiem (odcisk).")
    konto, odcisk = cel["konto"], cel["odcisk"]
    if not isinstance(konto, str) or konto not in KONTA:
        raise _zle_zadanie("Nazwa konta jest niepoprawna.")
    if not isinstance(odcisk, str) or not WZOR_ODCISKU.fullmatch(odcisk):
        raise _zle_zadanie("Odcisk klucza jest niepoprawny.")
    return {"konto": konto, "odcisk": odcisk}


def _cel_nowy_klucz(cel: Any) -> dict[str, Any]:
    if not isinstance(cel, dict) or set(cel) != {"konto", "klucz"}:
        raise _zle_zadanie("Klucz trzeba wskazać kontem (konto) i wierszem klucza publicznego (klucz).")
    konto, klucz = cel["konto"], cel["klucz"]
    if not isinstance(konto, str) or konto not in KONTA:
        raise _zle_zadanie("Nazwa konta jest niepoprawna.")
    if not isinstance(klucz, str) or not klucz.strip() or len(klucz) > MAKS_DLUGOSC_KLUCZA:
        raise _zle_zadanie("Wiersz klucza publicznego jest pusty albo za długi.")
    return {"konto": konto, "klucz": klucz.strip()}


def _cel_polaczenia(cel: Any) -> dict[str, Any]:
    if cel in ({}, None):
        return {}
    if not isinstance(cel, dict) or set(cel) != {"polaczenie"} or not isinstance(cel["polaczenie"], str) or not re.fullmatch(polaczenia.WZOR_ID, cel["polaczenie"]):
        raise _zle_zadanie("Połączenie trzeba wskazać identyfikatorem (polaczenie) albo nie podawać go wcale (wszystkie).")
    return {"polaczenie": cel["polaczenie"]}


@contextmanager
def dane_zadania(zrodlo: str | None, sekret: str | None = None) -> Iterator[None]:
    """Adres zlecenia i sekret akcji (np. nowe hasło) dostępne dla modułów akcji tylko na czas jednego wywołania."""
    znacznik_zrodla, znacznik_sekretu = ZRODLO_ZADANIA.set(zrodlo), SEKRET_ZADANIA.set(sekret)
    try:
        yield
    finally:
        SEKRET_ZADANIA.reset(znacznik_sekretu)
        ZRODLO_ZADANIA.reset(znacznik_zrodla)


WALIDATORY_CELU: dict[str, Callable[[Any], dict[str, Any]]] = {
    "zakoncz-proces": _cel_proces,
    "zakoncz-pozostalosci": _cel_pozostalosci,
    "porzadek-procesow": _cel_pusty,
    **dict.fromkeys(zarzadzanie_uslugami.AKCJE_USLUG, _cel_usluga),
    "zwolnij-pamiec-podreczna": _cel_pusty,
    "zatrzymaj-maszyne": _cel_maszyna,
    "restart-serwera": _cel_pusty,
    "sprawdz-dostep": _cel_pusty,
    "zapamietaj-wzorzec-dostepu": _cel_pusty,
    "przywroc-dostep": _cel_pusty,
    "przywroc-klucze-ssh": _cel_pusty,
    "uruchom-ponownie-tunel": _cel_pusty,
    "usun-obcy-klucz": _cel_obcy_klucz,
    "dodaj-klucz-ssh": _cel_nowy_klucz,
    polaczenia.AKCJA_TESTU: _cel_polaczenia,
    polaczenia.AKCJA_NAPRAWY: _cel_polaczenia,
    **dict.fromkeys(akcje_zadan.AKCJE_ZADAN, akcje_zadan.waliduj_cel),
    **dict.fromkeys(RODZAJE_AKTUALIZACJI, _cel_pusty),
    **akcje_zarzadzania.WALIDATORY,
    "uruchom-maszyne": _cel_strefa,
    "odswiez-stan-kosza": _cel_pusty,
}


def _opis_przygotowania(
    opis: str, ostrzezenia: list[str], ryzyko: str, ryzyko_powod: str, odwracalne: str, cofniecie: str,
    szczegoly: list[tuple[str, str]], krytyczne_skutek: str | None = None, wymaga_hasla: bool = False,
) -> dict[str, Any]:
    return {
        "opis": opis,
        "skutek": " ".join(ostrzezenia),
        "ostrzezenia": ostrzezenia,
        "ryzyko": ryzyko,
        "ryzyko_opis": f"{ETYKIETY_RYZYKA[ryzyko]} — {ryzyko_powod}",
        "odwracalne": odwracalne,
        "cofniecie": cofniecie,
        "szczegoly": [{"etykieta": e, "wartosc": w} for e, w in szczegoly],
        "krytyczne": krytyczne_skutek,
        "wymaga_hasla": wymaga_hasla,
    }


class Akcje:
    def __init__(
        self, ustawienia: Ustawienia, uwierzytelnianie: Uwierzytelnianie, sasiedzi: Sasiedzi,
        poprzednia: dict[str, Any] | None = None, sciezka_zrzutu_pamieci: str = SCIEZKA_ZRZUTU_PAMIECI,
        wykonawca: Callable[[list[str], float], tuple[int, str]] = polecenie_systemowe, dostep: Dostep | None = None,
        korzen: Path = Path("/"),
    ) -> None:
        self.ustawienia = ustawienia
        self.uwierzytelnianie = uwierzytelnianie
        self.sasiedzi = sasiedzi
        self.poprzednia = poprzednia if poprzednia is not None else {}
        self.sciezka_zrzutu_pamieci = sciezka_zrzutu_pamieci
        self.wykonawca = wykonawca
        self.dostep = dostep if dostep is not None else Dostep(ustawienia)
        self.korzen = korzen
        self._w_toku = {akcja: threading.Lock() for akcja in AKCJE_JEDNOCZESNE_POJEDYNCZO}
        self._blokada_uslug = threading.Lock()
        self._uslugi_w_toku: set[str] = set()
        self._start_aktualizacji = threading.Lock()
        self.starty_maszyn = maszyny.StartyMaszyn()
        self.po_zmianie: Callable[[str], None] | None = None
        # Sondy testu połączeń i oczekiwanie między ponownymi testami po naprawie (do podmiany w testach).
        self.sondy_polaczen: Callable[[], polaczenia.Sondy] = lambda: polaczenia.Sondy(wykonawca=self.wykonawca, tunel=self.dostep.tunel)
        self.spij: Callable[[float], None] = time.sleep
        # Zegar pozycji kolejki napraw (czas zatwierdzenia, wykonania i weryfikacji); testy podstawiają stały.
        self.zegar_unix: Callable[[], float] = time.time

    # --- punkty wejścia dla warstwy HTTP -------------------------------------------------------

    def przygotuj(self, zadanie: dict[str, Any], zrodlo: str) -> dict[str, Any]:
        try:
            serwer, akcja, cel = self._rozbierz_zadanie(zadanie)
            sekret = self._sekret_zadania(akcja, cel, zadanie.get("sekret"))
            kolejka_id = self._kolejka_zadania(zadanie.get("queue_id"), akcja)
        except BladAkcji as blad:
            dziennik.akcja(
                "ostrzezenie", akcja=_do_dziennika(zadanie.get("akcja")), serwer=_do_dziennika(zadanie.get("serwer")),
                cel=_do_dziennika(zadanie.get("cel")), zrodlo=zrodlo, wynik=f"odmowa:{blad.kod}", zdarzenie="przygotuj", komunikat=blad.komunikat,
            )
            raise
        try:
            dostepne, powod, kod = self.uwierzytelnianie.dostepnosc()
            if not dostepne:
                raise BladAkcji(kod or "akcje-niedostepne", powod or "Naprawy są wyłączone.")
            lokalnie = serwer == self.ustawienia.serwer
            if not lokalnie and akcja in akcje_zarzadzania.TYLKO_LOKALNIE:
                raise BladAkcji("cel-niedozwolony", f"Tę akcję wykonuje się w panelu serwera {serwer} (wymaga tam ponownego hasła).")
            pozycja = self._sprawdz_pozycje_do_zatwierdzenia(kolejka_id, serwer, akcja, cel) if lokalnie else None
            with dane_zadania(zrodlo):
                opis = self._przygotuj_dla_pozycji(akcja, cel, kolejka_id) if lokalnie else self._przygotuj_zdalnie(serwer, akcja, cel, kolejka_id)
            if pozycja is not None:
                opis = _opis_z_pozycji(opis, pozycja)
            # Akcja na drugim serwerze: czy wymaga ponownego hasła, ustala serwer docelowy (zna swój stan i ustawienia), a token niesie to do wykonania. Wcześniej
            # hasło liczyło się tylko dla celu na serwerze akcji, więc np. wdrożenie konfiguracji na drugim serwerze przechodziło bez hasła.
            haslo_zdalne = False if lokalnie else self._haslo_zdalne(opis, akcja, cel)
            if not lokalnie:
                opis = {**opis, "wymaga_hasla": haslo_zdalne}
            token = self.uwierzytelnianie.wydaj_token(serwer, akcja, cel, zrodlo, sekret, kolejka_id, haslo_zdalne)
        except BladAkcji as blad:
            self._zapisz("ostrzezenie", "przygotuj", akcja, serwer, cel, zrodlo, f"odmowa:{blad.kod}", blad.komunikat, **({"kolejka": kolejka_id} if kolejka_id else {}))
            raise
        self._zapisz("info", "przygotuj", akcja, serwer, cel, zrodlo, "ok", opis["opis"], **({"kolejka": kolejka_id} if kolejka_id else {}))
        return {"ok": True, "token": token, **opis, "wygasa_s": 120}

    @staticmethod
    def _kolejka_zadania(wartosc: Any, akcja: str) -> str | None:
        """Pole `queue_id` żądania: identyfikator pozycji kolejki napraw, którą to potwierdzenie zatwierdza. Dotyczy akcji, które zmieniają system, a nie akcji
        samej kolejki (odrzucenie, cofnięcie, włącznik): tych nie zatwierdza się pozycją."""
        if wartosc is None:
            return None
        if not isinstance(wartosc, str) or not repair_queue.WZOR_ID.fullmatch(wartosc):
            raise _zle_zadanie("Identyfikator naprawy z kolejki (queue_id) jest niepoprawny.")
        if akcja in AKCJE_ODCZYTU or akcja in repair_queue_actions.AKCJE:
            raise _zle_zadanie("Tej akcji nie zatwierdza się pozycją kolejki napraw.")
        return wartosc

    def _haslo_zdalne(self, opis: dict[str, Any], akcja: str, cel: dict[str, Any]) -> bool:
        """Czy akcja na drugim serwerze wymaga ponownego hasła: odpowiedź serwera docelowego (`wymaga_hasla`); gdy jej nie ma (serwer ze starszą wersją), ten sam
        warunek liczony tu. Niepewność oznacza hasło, nie jego brak."""
        zgloszone = opis.get("wymaga_hasla")
        if isinstance(zgloszone, bool):
            return zgloszone
        try:
            return akcje_zarzadzania.wymaga_hasla(self.ustawienia, akcja, cel)
        except Exception:  # noqa: BLE001 — nie da się ustalić: bezpieczniej zapytać o hasło
            return True

    def _przygotuj_dla_pozycji(self, akcja: str, cel: dict[str, Any], kolejka_id: str | None) -> dict[str, Any]:
        """Przygotowanie lokalne. Odmowa przy zatwierdzaniu pozycji kolejki (`cel-niedozwolony`, `cel-zmienil-sie`: plan sprzątania pusty, brak uprawnienia, zmieniony cel)
        wycofuje tę pozycję z powodem odmowy, który widać w „Wymaga decyzji”: gotowa naprawa, której nie da się zatwierdzić, nie ma po co wisieć na liście."""
        try:
            return self.przygotuj_lokalnie(akcja, cel)
        except BladAkcji as blad:
            if kolejka_id and blad.kod in ("cel-niedozwolony", "cel-zmienil-sie"):
                try:
                    repair_queue.wycofaj_po_odmowie(self.ustawienia, kolejka_id, blad.kod, blad.komunikat, self.zegar_unix())
                except BladAkcji:
                    pass  # pozycji już nie ma albo zmieniła stan: odmowa dla właściciela zostaje taka sama
            raise

    def _sprawdz_pozycje_do_zatwierdzenia(self, kolejka_id: str | None, serwer: str, akcja: str, cel: dict[str, Any]) -> dict[str, Any] | None:
        """Pozycja kolejki na tym serwerze musi być gotowa i dotyczyć dokładnie tej akcji i tego celu, a akcja musi mieć weryfikator skutku
        (bez weryfikatora nie ma stanu „zweryfikowana”, więc naprawa nie wchodzi do kolejki)."""
        if kolejka_id is None:
            return None
        if akcja not in repair_verification.REJESTR_WERYFIKATOROW:
            raise BladAkcji("cel-niedozwolony", "Ta akcja nie ma weryfikatora skutku, więc nie można jej zatwierdzić z kolejki napraw.")
        return repair_queue.sprawdz_do_zatwierdzenia(self.ustawienia, kolejka_id, serwer, akcja, cel, self.zegar_unix())

    def wyloguj(self, klucz: str | None, zrodlo: str) -> dict[str, Any]:
        self.uwierzytelnianie.wyloguj(klucz)
        dziennik.akcja("info", zdarzenie="wylogowanie", zrodlo=zrodlo, wynik="ok", komunikat="Właściciel wylogował się ze strony.")
        return {"ok": True}

    def wykonaj(self, zadanie: dict[str, Any], zrodlo: str, zalogowany: bool = False, zatwierdzil: str = "") -> dict[str, Any]:
        """Wykonuje przygotowaną naprawę; zalogowana strona nie podaje hasła, wywołanie bez sesji musi je podać.

        Gdy potwierdzenie dotyczy pozycji kolejki napraw (`queue_id` przy przygotowaniu), wykonanie jest zatwierdzeniem tej pozycji: `zatwierdzil` to opis sesji
        właściciela, a `tryb` żądania (`single` albo `bulk`) mówi, czy zatwierdzono ją pojedynczo, czy zbiorczo w jednym oknie."""
        token_tekst, haslo = zadanie.get("token"), zadanie.get("haslo")
        poprawne_typy = isinstance(token_tekst, str) and (isinstance(haslo, str) or (zalogowany and haslo is None))
        if not poprawne_typy:
            blad = _zle_zadanie("Żądanie musi zawierać token i hasło (bez zalogowania).")
            dziennik.akcja("ostrzezenie", zdarzenie="wykonanie", zrodlo=zrodlo, wynik=f"odmowa:{blad.kod}", komunikat=blad.komunikat)
            raise blad
        try:
            token = self.uwierzytelnianie.zuzyj_token(token_tekst, zrodlo)
        except BladAkcji as blad:
            dziennik.akcja("ostrzezenie", zdarzenie="wykonanie", zrodlo=zrodlo, wynik=f"odmowa:{blad.kod}", komunikat=blad.komunikat)
            raise
        cel = json.loads(token.cel)
        kolejka_id = token.kolejka
        tryb_zatwierdzenia = zadanie.get("tryb") if zadanie.get("tryb") in repair_queue.TRYBY_ZATWIERDZENIA else "single"
        opis_zatwierdzajacego = zatwierdzil or ("hasło (bez sesji)" if not zalogowany else "sesja strony")
        dodatkowe_wpisu = {"kolejka": kolejka_id} if kolejka_id else {}
        password_verified_at: int | None = None
        try:
            # Straże krytyczne (edytor hooków) wymagają ponownego hasła także w zalogowanej sesji; hasło sprawdza ten sam pomocnik z limitem prób.
            # Dla celu na drugim serwerze wymaganie hasła zgłosił on sam przy przygotowaniu (token), bo tylko on zna stan, od którego ono zależy.
            wymagane = akcje_zarzadzania.wymaga_hasla(self.ustawienia, token.akcja, cel) if token.serwer == self.ustawienia.serwer else token.wymaga_hasla
            if not zalogowany or wymagane:
                try:
                    if not isinstance(haslo, str):
                        raise BladAkcji("haslo-wymagane", "Ta zmiana dotyka straży krytycznej, więc wymaga ponownego podania hasła Danaco Official.")
                    self.uwierzytelnianie.sprawdz_haslo(haslo, zrodlo)
                except BladAkcji as blad:
                    self._zapisz("ostrzezenie", "haslo", token.akcja, token.serwer, cel, zrodlo, f"odmowa:{blad.kod}", blad.komunikat)
                    raise
                self._zapisz("info", "haslo", token.akcja, token.serwer, cel, zrodlo, "ok")
                password_verified_at = int(time.time())
            # Moment weryfikacji hasła trafia do akcji (podpisane żądanie przełącznika połączenia bezpośredniego); bez ponownego hasła jest pusty.
            with password_verified.scope(password_verified_at), dane_zadania(zrodlo, token.sekret):
                if token.serwer == self.ustawienia.serwer:
                    if kolejka_id:
                        wynik = self._wykonaj_zatwierdzona(token.akcja, cel, kolejka_id, zrodlo, opis_zatwierdzajacego, tryb_zatwierdzenia)
                    else:
                        wynik = self.wykonaj_lokalnie(token.akcja, cel)
                else:
                    wynik = self._wykonaj_zdalnie(token.serwer, token.akcja, cel, kolejka_id, opis_zatwierdzajacego, tryb_zatwierdzenia)
        except BladAkcji as blad:
            if blad.kod not in ("zle-haslo", "haslo-zablokowane", "haslo-nieustawione", "haslo-wymagane"):
                self._zapisz("ostrzezenie", "wykonanie", token.akcja, token.serwer, cel, zrodlo, repair_verification.wynik_odmowy(blad.kod), blad.komunikat, **dodatkowe_wpisu)
            raise
        self._zapisz_wykonanie(token.akcja, token.serwer, cel, zrodlo, wynik, kolejka=kolejka_id)
        if kolejka_id and token.serwer == self.ustawienia.serwer:
            self._po_wykonaniu_zatwierdzonej(kolejka_id, wynik)
        self._odswiez_stan_po_akcji(token.akcja, token.serwer)
        return {"ok": True, **wynik}

    def wykonaj_podpisane(self, tresc: str, podpis: str, zrodlo: str) -> dict[str, Any]:
        """Polecenie od serwera naprawczego (hasło sprawdził on); walidacja celu i wykonanie odbywają się tu.

        Odrzucone polecenia (zły podpis, powtórzenie, przeterminowanie, nieznana akcja) też trafiają do dziennika.
        """
        try:
            dane = self.uwierzytelnianie.zweryfikuj_podpis(tresc, podpis)
            akcja, tryb = dane.get("akcja"), dane.get("tryb")
            if akcja not in AKCJE:
                raise BladAkcji("akcja-nieznana", "Nieznana akcja.")
            if akcja in akcje_zarzadzania.TYLKO_LOKALNIE:
                raise BladAkcji("cel-niedozwolony", "Ta akcja nie przechodzi kanałem podpisanym: wymaga hasła w panelu tego serwera.")
            cel = WALIDATORY_CELU[akcja](dane.get("cel"))
            if tryb not in ("przygotuj", "wykonaj") or (tryb == "przygotuj" and akcja in AKCJE_ODCZYTU):
                raise _zle_zadanie("Nieznany tryb polecenia.")
            sekret = self._sekret_zadania(akcja, cel, dane.get("sekret")) if tryb == "wykonaj" else None
            zrodlo_wlasciciela = dane.get("zrodlo_wlasciciela")
            if zrodlo_wlasciciela is not None and not isinstance(zrodlo_wlasciciela, str):
                raise _zle_zadanie("Adres zlecającego jest niepoprawny.")
            # Pozycja kolejki napraw tego serwera: zatwierdziła ją sesja właściciela na serwerze akcji (hasło sprawdził on), a ten serwer jeszcze raz sprawdza,
            # że pozycja jest gotowa i dotyczy dokładnie tej akcji i tego celu. Samo polecenie podpisane niczego z kolejki nie zatwierdza.
            kolejka_id = self._kolejka_zadania(dane.get("kolejka"), akcja)
            zatwierdzil, tryb_zatwierdzenia = dane.get("zatwierdzil"), dane.get("tryb_zatwierdzenia", "single")
            if tryb == "wykonaj" and kolejka_id is not None and (not isinstance(zatwierdzil, str) or len(zatwierdzil) > 200 or tryb_zatwierdzenia not in repair_queue.TRYBY_ZATWIERDZENIA):
                raise _zle_zadanie("Dane zatwierdzenia naprawy z kolejki są niepoprawne.")
            if kolejka_id is not None:
                self._sprawdz_pozycje_do_zatwierdzenia(kolejka_id, self.ustawienia.serwer, akcja, cel)
        except BladAkcji as blad:
            dziennik.akcja("ostrzezenie", zdarzenie="polecenie-podpisane", zrodlo=zrodlo, wynik=f"odmowa:{blad.kod}", komunikat=blad.komunikat)
            raise
        zlecenie = f"zlecenie:{dane['zlecil']}"
        if tryb == "przygotuj":
            with dane_zadania(zrodlo_wlasciciela):
                opis = self._przygotuj_dla_pozycji(akcja, cel, kolejka_id)
            # Serwer akcji nie zna stanu tego serwera, więc to tu ustala się, czy akcja wymaga ponownego hasła (patrz `_haslo_zdalne`).
            opis = {**opis, "wymaga_hasla": bool(opis.get("wymaga_hasla")) or akcje_zarzadzania.wymaga_hasla(self.ustawienia, akcja, cel)}
            if kolejka_id is not None:
                opis = _opis_z_pozycji(opis, repair_queue.pozycja(self.ustawienia, kolejka_id) or {})
            return {"ok": True, **opis}
        dodatkowe_wpisu = {"kolejka": kolejka_id} if kolejka_id else {}
        try:
            with dane_zadania(zrodlo_wlasciciela, sekret):
                if kolejka_id:
                    wynik = self._wykonaj_zatwierdzona(akcja, cel, kolejka_id, zrodlo, str(zatwierdzil), str(tryb_zatwierdzenia))
                else:
                    wynik = self.wykonaj_lokalnie(akcja, cel)
        except BladAkcji as blad:
            self._zapisz("ostrzezenie", "wykonanie", akcja, self.ustawienia.serwer, cel, zrodlo, repair_verification.wynik_odmowy(blad.kod), blad.komunikat, zlecenie=zlecenie, **dodatkowe_wpisu)
            raise
        if akcja not in AKCJE_ODCZYTU:
            self._zapisz_wykonanie(akcja, self.ustawienia.serwer, cel, zrodlo, wynik, zlecenie=zlecenie, kolejka=kolejka_id)
            if kolejka_id:
                self._po_wykonaniu_zatwierdzonej(kolejka_id, wynik)
            self._odswiez_stan_po_akcji(akcja, self.ustawienia.serwer)
        return {"ok": True, **wynik}

    # --- pozycje kolejki napraw: zatwierdzenie, wykonanie, pierwsza kontrola skutku -----------------

    def _wykonaj_zatwierdzona(self, akcja: str, cel: dict[str, Any], kolejka_id: str, zrodlo: str, zatwierdzil: str, tryb: str) -> dict[str, Any]:
        """Wykonanie zatwierdzonej pozycji na tym serwerze: `ready` → `approved` (kto, kiedy, tryb), potem zwykłe wykonanie akcji z ponowną walidacją celu.
        Odmowa walidacji (zmiana celu, cel niedozwolony) wycofuje pozycję; błąd wykonania kończy ją jako nieudaną. Stan `running` i kontrola skutku
        powstają dopiero po zapisaniu wpisu `wykonanie` (`_po_wykonaniu_zatwierdzonej`), żeby kolejność zdarzeń w dzienniku była zgodna z przebiegiem."""
        if akcja not in repair_verification.REJESTR_WERYFIKATOROW:
            raise BladAkcji("cel-niedozwolony", "Ta akcja nie ma weryfikatora skutku, więc nie można jej zatwierdzić z kolejki napraw.")
        repair_queue.zatwierdz(self.ustawienia, kolejka_id, self.ustawienia.serwer, akcja, cel, zatwierdzil, tryb, self.zegar_unix(), ZRODLO_ZADANIA.get() or "kolejka")
        znacznik = KOLEJKA_WYKONANIA.set(kolejka_id)
        poczatek = self.zegar_unix()
        try:
            return self.wykonaj_lokalnie(akcja, cel)
        except BladAkcji as blad:
            if blad.kod in repair_verification.KODY_BLEDOW_WYKONANIA:
                repair_queue.niepowodzenie(self.ustawienia, kolejka_id, blad.kod, blad.komunikat, self.zegar_unix(), self._baza_nieudanej(akcja, cel, poczatek))
            else:
                repair_queue.wycofaj(self.ustawienia, kolejka_id, blad.kod, blad.komunikat, self.zegar_unix())
            raise
        except Exception as blad:
            repair_queue.niepowodzenie(self.ustawienia, kolejka_id, "wyjatek", f"Nieoczekiwany błąd wykonania: {type(blad).__name__}", self.zegar_unix())
            raise
        finally:
            KOLEJKA_WYKONANIA.reset(znacznik)

    def _baza_nieudanej(self, akcja: str, cel: dict[str, Any], od_unix: float) -> dict[str, Any]:
        """Odczyty bazowe nieudanej naprawy (numer przebiegu z zapisem do cofnięcia): także nieudaną naprawę wolno cofnąć, o ile akcja zdążyła coś zapisać. Zapis przebiegu
        starszy niż zatwierdzenie (`od_unix`) to wcześniejsza naprawa tego celu, której nie wolno cofać jako tej; jego numer jest pomijany."""
        baza = repair_verification.zbierz_baze(self._kontekst(), akcja, cel)
        przebieg = baza.get("przebieg")
        if isinstance(przebieg, str):
            zapis = repair_actions_common.RunStore(self.ustawienia).get(przebieg)
            if zapis is None or float(zapis.get("koniec") or 0.0) < od_unix - 2.0:
                baza = {k: v for k, v in baza.items() if k != "przebieg"}
        return baza

    def _po_wykonaniu_zatwierdzonej(self, kolejka_id: str, wynik: dict[str, Any]) -> None:
        """Po zapisaniu `wykonanie`: pozycja przechodzi w `running` z odczytami bazowymi i dostaje pierwszą ocenę skutku. Akcja, która sama zgłosiła brak skutku,
        kończy pozycję jako nieudaną od razu; ocena odroczona (czas ustalenia, termin) zostaje wątkowi weryfikacji. Błąd tej części nie unieważnia wykonanej naprawy."""
        try:
            p = repair_queue.pozycja(self.ustawienia, kolejka_id)
            if p is None or p["state"] != repair_queue.APPROVED:
                return
            skutek = repair_verification.skutek_z_wyniku(wynik)
            if skutek == repair_verification.SKUTEK_BRAK:
                repair_queue.niepowodzenie(self.ustawienia, kolejka_id, repair_verification.KOD_BRAKU_SKUTKU, str(wynik.get("komunikat") or "Naprawa nie przyniosła skutku."), self.zegar_unix(),
                                           self._baza_nieudanej(p["action"], p["target"], unix_z_iso((p.get("approval") or {}).get("at")) or 0.0))
                return
            k = self._kontekst()
            baza = repair_verification.zbierz_baze(k, p["action"], p["target"])
            p = repair_queue.uruchomiona(self.ustawienia, kolejka_id, str(wynik.get("komunikat") or ""), skutek, self.zegar_unix(), baza)
            repair_verification.sprawdz_pozycje(self.ustawienia, k, p, self.zegar_unix())
        except (BladAkcji, BladZrodla, OSError) as blad:
            dziennik.blad_zrodla("kolejka-napraw-weryfikacja", blad)

    def odswiez_kosz(self, czekaj: bool = True) -> dict[str, Any]:
        """Pomiar kosza tego serwera od razu, potem nowa próbka stanu (zmiana kosza nie przechodzi przez akcje, więc nikt inny tego nie zrobi).
        Bez `czekaj` (pojedyncze usunięcie pliku do kosza) kosz tylko dostaje oznaczenie nieaktualnego i zmierzy go najbliższa próbka."""
        k = Kontekst(self.ustawienia, self.poprzednia)
        if not czekaj:
            kosz.oznacz_nieaktualny(k)
            return {"komunikat": "Kosz zostanie zmierzony ponownie."}
        kosz.odswiez_teraz(k)
        if self.po_zmianie is not None:
            self.po_zmianie(self.ustawienia.serwer)
        return {"komunikat": "Kosz zmierzony ponownie."}

    def _odswiez_stan_po_akcji(self, akcja: str, serwer: str) -> None:
        """Po udanej zmianie stan serwera, na którym ją wykonano, jest zbierany od razu (a nie przy następnej próbce w tle), więc odpowiedź
        na wykonanie wraca, gdy odczyt stanu już pokazuje nowy stan. Błąd odświeżenia nie unieważnia wykonanej zmiany."""
        if akcja in AKCJE_ODCZYTU or self.po_zmianie is None:
            return
        try:
            self.po_zmianie(serwer)
        except Exception as blad:  # noqa: BLE001 — akcja już się udała; brak odświeżenia nadrabia próbka w tle
            dziennik.blad_zrodla("odswiezenie-po-akcji", blad)

    def sprawdz_dostep(self, serwer: str) -> dict[str, Any]:
        """Odczyt stanu dostępu wskazanego serwera (bez tokenu i potwierdzenia, bez wpisu w dzienniku napraw)."""
        if serwer == self.ustawienia.serwer:
            try:
                return self.dostep.sprawdz()
            except BladZrodla as blad:
                raise BladAkcji("blad-wykonania", str(blad)) from blad
        if not isinstance(serwer, str) or self.ustawienia.sasiad(serwer) is None:
            raise BladAkcji("serwer-nieznany", f"Nie znam serwera {serwer}.")
        odpowiedz = self.sasiedzi.wyslij_polecenie(serwer, {"akcja": "sprawdz-dostep", "cel": {}, "tryb": "wykonaj"}, LIMIT_SPRAWDZENIA_DOSTEPU_S)
        return _wynik_zdalny(odpowiedz, ("komunikat", "szczegoly"))["szczegoly"]

    # --- połączenia ----------------------------------------------------------------------------

    def polaczenia_lokalnie(self, tylko: str | None = None) -> dict[str, Any]:
        wyniki = polaczenia.testuj(self.ustawienia, self.sondy_polaczen(), tylko)
        return {"serwer": self.ustawienia.serwer, "sprawdzono": iso(time.time()), "polaczenia": wyniki, "podsumowanie": polaczenia.podsumowanie(wyniki)}

    def testuj_polaczenia(self, serwer: str) -> dict[str, Any]:
        """Test połączeń wskazanego serwera (bez tokenu i potwierdzenia, bez wpisu w dzienniku napraw); drugi serwer testuje się sam."""
        if serwer == self.ustawienia.serwer:
            return self.polaczenia_lokalnie()
        if not isinstance(serwer, str) or self.ustawienia.sasiad(serwer) is None:
            raise BladAkcji("serwer-nieznany", f"Nie znam serwera {serwer}.")
        odpowiedz = self.sasiedzi.wyslij_polecenie(serwer, {"akcja": "testuj-polaczenia", "cel": {}, "tryb": "wykonaj"}, LIMIT_SPRAWDZENIA_DOSTEPU_S)
        return _wynik_zdalny(odpowiedz, ("komunikat", "szczegoly"))["szczegoly"]

    def _plan_naprawy_polaczen(self, cel: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
        """(wszystkie wyniki, do naprawy, bez automatycznej naprawy) z testu wykonanego teraz."""
        wyniki = polaczenia.testuj(self.ustawienia, self.sondy_polaczen(), cel.get("polaczenie"))
        if cel.get("polaczenie") and not wyniki:
            raise BladAkcji("cel-zmienil-sie", f"Na serwerze {self.ustawienia.serwer} nie ma połączenia {cel['polaczenie']}. Odśwież listę połączeń.")
        zle = [w for w in wyniki if w["stan"] != "ok"]
        return wyniki, [w for w in zle if w["naprawa"]], [w for w in zle if not w["naprawa"]]

    def _przygotuj_naprawe_polaczen(self, cel: dict[str, Any]) -> dict[str, Any]:
        _, do_naprawy, bez_naprawy = self._plan_naprawy_polaczen(cel)
        if not do_naprawy:
            if bez_naprawy:
                rady = " ".join(f"{w['nazwa']}: {w['rada'] or w['wynik']}" for w in bez_naprawy)
                raise BladAkcji("cel-niedozwolony", f"Niedziałające połączenia nie mają automatycznej naprawy. {rady}")
            raise BladAkcji("cel-niedozwolony", "Wszystkie sprawdzone połączenia działają — nie ma czego naprawiać.")
        naprawy = list(dict.fromkeys(w["naprawa"]["id"] for w in do_naprawy))
        ryzyka = [polaczenia.NAPRAWY[n][1] for n in naprawy]
        ryzyko = "srednie" if "srednie" in ryzyka else "niskie"
        ostrzezenia = [polaczenia.NAPRAWY[n][0] for n in naprawy]
        ostrzezenia.append("Po każdej naprawie połączenie jest sprawdzane ponownie; wynik i dziennik kroków pokażą się po wykonaniu.")
        if bez_naprawy:
            ostrzezenia.append("Bez automatycznej naprawy (zostają do decyzji): " + ", ".join(w["nazwa"] for w in bez_naprawy) + ".")
        szczegoly = [(w["nazwa"], f"{w['wynik']} → {w['naprawa']['opis']}") for w in do_naprawy]
        liczba = liczba_z_nazwa(len(do_naprawy), "połączenie", "połączenia", "połączeń")
        return _opis_przygotowania(
            f"Naprawić {liczba} na serwerze {self.ustawienia.serwer}?", ostrzezenia, ryzyko,
            "restart tunelu albo usługi przerywa na kilka sekund jej połączenia." if ryzyko == "srednie" else "naprawy nie przerywają pracy usług.",
            "", " ".join(dict.fromkeys(polaczenia.NAPRAWY[n][2] for n in naprawy)), szczegoly,
        )

    def _wykonaj_naprawe_polaczenia(self, naprawa: str, w: dict[str, Any]) -> str:
        k = self._kontekst()
        if naprawa == "ssh-odnow":
            serwer = w["id"].split(":", 1)[1]
            self.sasiedzi.rozlacz(serwer)
            try:
                odpowiedz = self.sasiedzi.wyslij_polecenie(serwer, {"akcja": "przywroc-klucze-ssh", "cel": {}, "tryb": "wykonaj"}, LIMIT_POLECENIA_ZDALNEGO_S)
                komunikat = _wynik_zdalny(odpowiedz, ("komunikat", "szczegoly"), ("wiersze", "skutek"))["komunikat"]
            except BladAkcji as blad:
                return f"Połączenie SSH z {serwer} zestawione od nowa; przywrócenie kluczy na {serwer} nie udało się: {blad.komunikat}"
            return f"Połączenie SSH z {serwer} zestawione od nowa; serwer {serwer}: {komunikat}"
        if naprawa == "tunel-restart":
            return " ".join(self.dostep.uruchom_tunel_ponownie())
        if naprawa == "sshd-przywroc":
            wiersze = self.dostep.przywroc_sshd()
            return " ".join(wiersze) if wiersze else "Ustawienia SSH zgadzają się ze wzorcem; nie było czego przywracać."
        if naprawa in ("dns-restart", "too-restart"):
            jednostka = polaczenia.JEDNOSTKA_DNS if naprawa == "dns-restart" else polaczenia.JEDNOSTKA_TOO
            return str(zarzadzanie_uslugami.wykonaj(k, zarzadzanie_uslugami.RESTART, jednostka, self.spij)["komunikat"])
        if naprawa == "caddy-przeladuj":
            jednostka = polaczenia._jednostka_caddy(polaczenia.Sondy(wykonawca=self.wykonawca))
            if jednostka is None:
                raise BladAkcji("blad-wykonania", "Na tym serwerze nie ma usługi Caddy.")
            kod, tekst = k.uruchom(["systemctl", "reload", jednostka], 60.0)
            if kod != 0:
                raise BladAkcji("blad-wykonania", f"Przeładowanie {jednostka} nie powiodło się: {tekst.strip()[:200] or f'kod {kod}'}.")
            return f"Ustawienia {jednostka} przeładowane."
        raise BladAkcji("akcja-nieznana", f"Nieznana naprawa połączenia: {naprawa}.")

    def _napraw_polaczenia(self, cel: dict[str, Any]) -> dict[str, Any]:
        wyniki, do_naprawy, _ = self._plan_naprawy_polaczen(cel)
        dziennik_krokow = [f"Test: {polaczenia.opis_wyniku(w)}" for w in wyniki if w["stan"] != "ok"]
        if not do_naprawy:
            # Nic nie zmieniono: gdy połączenia już działają, cel jest osiągnięty (`ok`); gdy nadal nie działają i nie mają naprawy, skutku nie ma (`brak`).
            nadal_zle = any(w["stan"] != "ok" for w in wyniki)
            return {"komunikat": "Połączenia działają albo nie mają automatycznej naprawy — nic nie zmieniono.", "wiersze": dziennik_krokow,
                    "szczegoly": {"naprawione": 0, "bez_poprawy": 0}, "skutek": repair_verification.SKUTEK_BRAK if nadal_zle else repair_verification.SKUTEK_OK}
        wykonane: dict[str, str] = {}
        for w in do_naprawy:
            naprawa = w["naprawa"]["id"]
            klucz = naprawa + ("|" + w["id"] if naprawa == "ssh-odnow" else "")
            if klucz in wykonane:
                continue
            try:
                wykonane[klucz] = self._wykonaj_naprawe_polaczenia(naprawa, w)
            except (BladAkcji, BladZrodla) as blad:
                wykonane[klucz] = "nie udało się: " + (blad.komunikat if isinstance(blad, BladAkcji) else str(blad))
            dziennik_krokow.append(f"Naprawa ({w['naprawa']['nazwa'].lower()}): {wykonane[klucz]}")
        naprawione, nadal = [], []
        for w in do_naprawy:
            po = None
            for proba in range(3):
                if proba:
                    self.spij(2.0)
                po = polaczenia.testuj(self.ustawienia, self.sondy_polaczen(), w["id"])
                if po and po[0]["stan"] == "ok":
                    break
            wynik_po = po[0] if po else {**w, "wynik": "połączenia nie ma już na liście"}
            dziennik_krokow.append(f"Ponowny test: {polaczenia.opis_wyniku(wynik_po)}")
            (naprawione if wynik_po["stan"] == "ok" else nadal).append(w["nazwa"])
        if nadal:
            komunikat = f"Naprawiono {len(naprawione)} z {len(do_naprawy)}; nadal nie działa: {', '.join(nadal)}."
        else:
            komunikat = "Naprawiono " + liczba_z_nazwa(len(naprawione), "połączenie", "połączenia", "połączeń") + "; ponowny test przeszedł."
        return {"komunikat": komunikat, "wiersze": dziennik_krokow, "szczegoly": {"naprawione": len(naprawione), "bez_poprawy": len(nadal)},
                "skutek": repair_verification.skutek_z_liczb(len(do_naprawy), len(naprawione))}

    # --- wspólne -------------------------------------------------------------------------------

    def _rozbierz_zadanie(self, zadanie: dict[str, Any]) -> tuple[str, str, dict[str, Any]]:
        serwer, akcja = zadanie.get("serwer"), zadanie.get("akcja")
        if not isinstance(serwer, str) or not isinstance(akcja, str):
            raise _zle_zadanie("Żądanie musi zawierać serwer i akcję.")
        if akcja not in AKCJE:
            raise BladAkcji("akcja-nieznana", "Nieznana akcja.")
        if akcja in AKCJE_ODCZYTU:
            raise _zle_zadanie("To czynność tylko do odczytu: nie wymaga potwierdzenia.")
        if serwer != self.ustawienia.serwer and self.ustawienia.sasiad(serwer) is None:
            raise BladAkcji("serwer-nieznany", f"Nie znam serwera {serwer}.")
        return serwer, akcja, WALIDATORY_CELU[akcja](zadanie.get("cel"))

    def _zapisz(self, poziom: str, zdarzenie: str, akcja: str, serwer: str, cel: dict[str, Any], zrodlo: str,
                wynik: str, komunikat: str | None = None, zlecenie: str | None = None, **dodatkowe: Any) -> None:
        dziennik.akcja(poziom, akcja=akcja, serwer=serwer, cel=cel, zrodlo=zrodlo, wynik=wynik, zdarzenie=zdarzenie,
                       komunikat=komunikat, zlecenie=zlecenie, **dodatkowe)

    def _zapisz_wykonanie(self, akcja: str, serwer: str, cel: dict[str, Any], zrodlo: str, wynik: dict[str, Any], zlecenie: str | None = None, kolejka: str | None = None) -> None:
        """Wpis `wykonanie` po akcji, która nie zgłosiła błędu: `ok`, a gdy akcja zgłosiła `skutek` — `czesciowo` albo `blad:brak-skutku`
        (naprawa, która się wykonała, ale nic nie naprawiła, nie jest „ok”). Pola `skutek` i `kolejka` dopisują się tylko wtedy, gdy są znane."""
        skutek = repair_verification.skutek_z_wyniku(wynik)
        dodatkowe = {"skutek": skutek} if skutek is not None else {}
        if kolejka:
            dodatkowe["kolejka"] = kolejka
        poziom = "uwaga" if skutek in (None, repair_verification.SKUTEK_OK) else "ostrzezenie"
        self._zapisz(poziom, "wykonanie", akcja, serwer, cel, zrodlo, repair_verification.wynik_zapisu(wynik), wynik["komunikat"], zlecenie=zlecenie, **dodatkowe)

    @staticmethod
    def _sekret_zadania(akcja: str, cel: dict[str, Any], wartosc: Any) -> str | None:
        """Sekret żądania (np. nowe hasło konta) przyjmują wyłącznie akcje, które go wymagają; komunikaty błędów nigdy go nie powtarzają."""
        walidator = akcje_zarzadzania.SEKRETY.get(akcja)
        if walidator is None:
            if wartosc is not None:
                raise _zle_zadanie("Ta akcja nie przyjmuje dodatkowych danych.")
            return None
        return walidator(cel, wartosc)

    def _kontekst(self, z_kontenerami: bool = False) -> Kontekst:
        k = Kontekst(self.ustawienia, self.poprzednia, wykonawca=self.wykonawca, korzen=self.korzen)
        k.zrodlo_zadania, k.sekret_zadania = ZRODLO_ZADANIA.get(), SEKRET_ZADANIA.get()
        k.polecenie_sasiada = self.sasiedzi.wyslij_polecenie
        k.wykonaj_akcje = self.wykonaj_lokalnie
        sesje.podlacz(k)
        if z_kontenerami:
            kontenery.zbierz(k)
        return k

    def przygotuj_lokalnie(self, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
        przygotowanie = {
            "zakoncz-proces": self._przygotuj_proces,
            "zakoncz-pozostalosci": self._przygotuj_pozostalosci,
            **{akcja: self._przygotowanie_uslugi(akcja) for akcja in zarzadzanie_uslugami.AKCJE_USLUG},
            "zwolnij-pamiec-podreczna": self._przygotuj_pamiec,
            "zatrzymaj-maszyne": self._przygotuj_maszyne,
            "restart-serwera": self._przygotuj_restart_serwera,
            "zapamietaj-wzorzec-dostepu": self._przygotuj_wzorzec_dostepu,
            "przywroc-dostep": self._przygotuj_przywrocenie_dostepu,
            "przywroc-klucze-ssh": self._przygotuj_przywrocenie_kluczy,
            "uruchom-ponownie-tunel": self._przygotuj_tunel,
            "usun-obcy-klucz": self._przygotuj_usuniecie_obcego_klucza,
            "dodaj-klucz-ssh": self._przygotuj_dodanie_klucza,
            polaczenia.AKCJA_NAPRAWY: self._przygotuj_naprawe_polaczen,
            **{a: partial(self._przygotuj_zadanie, a) for a in akcje_zadan.AKCJE_ZADAN},
            **{a: (lambda _, a=a: self._przygotuj_aktualizacje(RODZAJE_AKTUALIZACJI[a])) for a in RODZAJE_AKTUALIZACJI},
            **{a: partial(self._przygotuj_zarzadzanie, a) for a in akcje_zarzadzania.AKCJE},
            "uruchom-maszyne": self._przygotuj_start_maszyny,
        }[akcja]
        try:
            return przygotowanie(cel)
        except BladBrakuWzorca as blad:
            raise BladAkcji("cel-niedozwolony", str(blad)) from blad
        except BladZrodla as blad:
            raise BladAkcji("blad-wykonania", str(blad)) from blad

    def wykonaj_lokalnie(self, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
        wykonanie = {
            "zakoncz-proces": self._zakoncz_proces,
            "zakoncz-pozostalosci": self._zakoncz_pozostalosci,
            "porzadek-procesow": lambda _: {"komunikat": "Odczytano porządek procesów.", "szczegoly": self.porzadek_procesow()},
            **{akcja: self._wykonanie_uslugi(akcja) for akcja in zarzadzanie_uslugami.AKCJE_USLUG},
            "zwolnij-pamiec-podreczna": lambda _: self._zwolnij_pamiec(),
            "zatrzymaj-maszyne": self._zatrzymaj_maszyne,
            "restart-serwera": lambda _: self._restart_serwera(),
            "sprawdz-dostep": lambda _: {"komunikat": "Sprawdzono dostęp.", "szczegoly": self.dostep.sprawdz()},
            "zapamietaj-wzorzec-dostepu": lambda _: self.dostep.zapamietaj(),
            "przywroc-dostep": lambda _: self.dostep.przywroc_wszystko(),
            "przywroc-klucze-ssh": lambda _: _wynik_z_listy(self.dostep.przywroc_klucze(), "Klucze zgadzają się ze wzorcem. Nie było czego przywracać.", "Klucze przywrócone"),
            "uruchom-ponownie-tunel": lambda _: _wynik_z_listy(self.dostep.uruchom_tunel_ponownie(), "", "Tunel uruchomiony ponownie"),
            "usun-obcy-klucz": lambda cel: {"komunikat": self.dostep.usun_obcy_klucz(cel["konto"], cel["odcisk"])},
            "dodaj-klucz-ssh": lambda cel: {"komunikat": self.dostep.dodaj_klucz(cel["konto"], cel["klucz"]), "szczegoly": {"konto": cel["konto"]}},
            polaczenia.AKCJA_TESTU: lambda cel: {"komunikat": "Sprawdzono połączenia.", "szczegoly": self.polaczenia_lokalnie(cel.get("polaczenie"))},
            polaczenia.AKCJA_NAPRAWY: self._napraw_polaczenia,
            **{a: partial(self._wykonaj_zadanie, a) for a in akcje_zadan.AKCJE_ZADAN},
            **{a: (lambda _, a=a: self._rozpocznij_aktualizacje(RODZAJE_AKTUALIZACJI[a])) for a in RODZAJE_AKTUALIZACJI},
            **{a: partial(self._wykonaj_zarzadzanie, a) for a in akcje_zarzadzania.AKCJE},
            "uruchom-maszyne": self._uruchom_maszyne,
            "odswiez-stan-kosza": lambda _: self.odswiez_kosz(),
        }[akcja]
        blokada = self._w_toku.get(akcja)
        if blokada is not None and not blokada.acquire(blocking=False):
            raise BladAkcji("cel-niedozwolony", "Ta sama akcja jest już w trakcie wykonywania. Poczekaj na jej koniec.")
        try:
            return {"szczegoly": {}, **wykonanie(cel)}
        except BladZrodla as blad:
            raise BladAkcji("blad-wykonania", str(blad)) from blad
        finally:
            if blokada is not None:
                blokada.release()

    def _przygotuj_zdalnie(self, serwer: str, akcja: str, cel: dict[str, Any], kolejka_id: str | None = None) -> dict[str, Any]:
        tresc: dict[str, Any] = {"akcja": akcja, "cel": cel, "tryb": "przygotuj", "zrodlo_wlasciciela": ZRODLO_ZADANIA.get()}
        if kolejka_id:
            tresc["kolejka"] = kolejka_id
        odpowiedz = self.sasiedzi.wyslij_polecenie(serwer, tresc, LIMIT_PRZYGOTOWANIA_ZDALNEGO_S)
        return _wynik_zdalny(odpowiedz, ("opis", "skutek", "ostrzezenia", "ryzyko", "ryzyko_opis", "odwracalne", "cofniecie", "szczegoly"), ("krytyczne", "pozycja", "wymaga_hasla"))

    def _wykonaj_zdalnie(self, serwer: str, akcja: str, cel: dict[str, Any], kolejka_id: str | None = None, zatwierdzil: str = "", tryb: str = "single") -> dict[str, Any]:
        tresc: dict[str, Any] = {"akcja": akcja, "cel": cel, "tryb": "wykonaj", "zrodlo_wlasciciela": ZRODLO_ZADANIA.get()}
        if kolejka_id:
            # Zatwierdza sesja właściciela na tym (pierwszym) serwerze; drugi serwer tylko zapisuje to w swojej kolejce po własnym sprawdzeniu pozycji.
            tresc.update({"kolejka": kolejka_id, "zatwierdzil": zatwierdzil, "tryb_zatwierdzenia": tryb})
        if SEKRET_ZADANIA.get() is not None:
            tresc["sekret"] = SEKRET_ZADANIA.get()
        odpowiedz = self.sasiedzi.wyslij_polecenie(serwer, tresc, backup_restore_actions.LIMIT_ZDALNEGO_WYKONANIA_S if akcja in backup_restore_actions.AKCJE else LIMIT_POLECENIA_ZDALNEGO_S)
        return _wynik_zdalny(odpowiedz, ("komunikat", "szczegoly"), ("wiersze", "skutek", "weryfikacja"))

    # --- zakończenie procesu -------------------------------------------------------------------

    def _znajdz_proces(self, k: Kontekst, pid: int, start: str) -> tuple[Proces, procesy.Ocena, dict[int, Proces]]:
        # Lista procesów na stronie jest migawką sprzed kilkudziesięciu sekund (a gdy zbieranie stanu zwalnia, nawet sprzed kilku minut), więc
        # krótki proces (budowa, wyszukiwanie) często kończy się sam, zanim właściciel kliknie. Tożsamość sprawdza świeży odczyt jednego numeru,
        # a nie wiek stanu: brak procesu i numer przejęty przez inny program to dwie różne, jawne odpowiedzi, a nie błąd naprawy.
        procesy.sprawdz_tozsamosc(k, pid, start)
        tabela = procesy.odczytaj_tabele(k, z_pamiecia=False)
        po_pid = {p.pid: p for p in tabela}
        proces = po_pid.get(pid)
        if proces is None or proces.start != start:
            procesy.sprawdz_tozsamosc(k, pid, start)
            raise BladAkcji("proces-zakonczony", f"Proces {pid} już nie istnieje: zakończył się sam, więc nie trzeba go kończyć. Lista procesów odświeży się teraz.")
        procesy.klasyfikuj_podstawowo(k, tabela, po_pid)
        procesy.zastosuj_ostatnie_powody(k, tabela)
        ocena = procesy.ocen_zakonczenie(k, proces, po_pid)
        if not ocena.dozwolone:
            raise BladAkcji("cel-niedozwolony", ocena.niemozliwe or "Tego procesu nie da się zakończyć.")
        return proces, ocena, po_pid

    def _przygotuj_proces(self, cel: dict[str, Any]) -> dict[str, Any]:
        k = self._kontekst(z_kontenerami=True)
        proces, ocena, _ = self._znajdz_proces(k, cel["pid"], cel["start"])
        z_pamiecia = procesy.odczytaj_proces(k, proces.pid, procesy.czas_rozruchu_s(k), {}, True)
        pamiec = bajty_tekst(z_pamiecia.pss_b) if z_pamiecia is not None else "nieznana"
        ostrzezenia = [krytyczne.ostrzezenie(ocena.skutek)] if ocena.skutek and ocena.krytycznosc else ([ocena.skutek] if ocena.skutek else [])
        ostrzezenia.append(
            "Proces dostanie najpierw prośbę o zakończenie. Jeśli nie zareaguje w ciągu 10 sekund, zostanie zakończony siłą "
            "i nie zdąży zapisać swoich danych."
        )
        if ocena.krytycznosc == "diagnostyka":
            ostrzezenia.append("Sygnał zostanie wysłany po chwili, żeby strona zdążyła pokazać wynik. Potem przestanie odpowiadać.")
        jednostka = procesy.jednostka_cgroup(proces.cgroup)
        if jednostka:
            odwracalnosc = (
                f"Zakończonego procesu nie da się wznowić. System uruchomi usługę {jednostka} ponownie sam tylko wtedy, gdy ma to ustawione."
            )
        elif "sierota" in proces.powody:
            odwracalnosc = "Zakończonego procesu nie da się wznowić, ale ten proces został po zakończonej sesji albo usuniętym katalogu — nikt na niego nie czeka."
        else:
            odwracalnosc = "Zakończonego procesu nie da się wznowić. Jeśli ten program jest potrzebny, trzeba go uruchomić od nowa."
        szczegoly = [
            ("Polecenie", proces.polecenie), ("Użytkownik", proces.uzytkownik), ("Działa od", czas_trwania(k.teraz_unix() - proces.start_s)),
            ("Pamięć", pamiec), ("Należy do", proces.nazwa_grupy),
        ]
        if proces.powody:
            szczegoly.insert(0, ("Dlaczego jest na liście", next(iter(proces.powody.values()))))
        powod_ryzyka = ocena.skutek or next(
            (POWODY_RYZYKA_PROCESU[powod] for powod in proces.powody if powod in POWODY_RYZYKA_PROCESU), RYZYKO_ZWYKLEGO_PROCESU,
        )
        return _opis_przygotowania(
            f"Zakończyć proces {proces.nazwa} (PID {proces.pid}) na serwerze {self.ustawienia.serwer}?",
            ostrzezenia, ocena.ryzyko, powod_ryzyka, "nie", odwracalnosc, szczegoly,
            krytyczne_skutek=ocena.skutek if ocena.krytycznosc else None,
        )

    def _zakoncz_proces(self, cel: dict[str, Any]) -> dict[str, Any]:
        k = self._kontekst(z_kontenerami=True)
        # Numer, uchwyt i numer jeszcze raz: uchwyt wskazuje proces, który miał ten numer w chwili otwarcia, a dwa zgodne odczyty czasu startu
        # wokół otwarcia dowodzą, że to był proces z listy, a nie jego następca (sygnał idzie wyłącznie przez uchwyt).
        procesy.sprawdz_tozsamosc(k, cel["pid"], cel["start"])
        try:
            uchwyt = os.pidfd_open(cel["pid"])
        except OSError as blad:
            raise BladAkcji("proces-zakonczony", f"Proces {cel['pid']} już nie istnieje: zakończył się sam, więc nie trzeba go kończyć. Lista procesów odświeży się teraz.") from blad
        zamknij = True
        try:
            procesy.sprawdz_tozsamosc(k, cel["pid"], cel["start"])
            proces, ocena, _ = self._znajdz_proces(k, cel["pid"], cel["start"])
            if ocena.krytycznosc == "diagnostyka":
                # Sygnał zabiłby usługę, zanim wyśle odpowiedź i wpis do dziennika napraw, więc idzie po chwili z osobnego wątku.
                zamknij = False
                threading.Timer(OPOZNIENIE_WLASNEGO_KONCA_S, self._wyslij_opoznione, args=(uchwyt, proces)).start()
                return {
                    "komunikat": (
                        f"Proces {proces.nazwa} (PID {proces.pid}) dostanie sygnał zakończenia za chwilę. "
                        "Strona diagnostyki tego serwera przestanie działać do ponownego uruchomienia usługi."
                    ),
                    "szczegoly": {"sygnal": None, "czas_s": 0.0},
                }
            return _wyslij_sygnaly(uchwyt, proces)
        finally:
            if zamknij:
                os.close(uchwyt)

    @staticmethod
    def _wyslij_opoznione(uchwyt: int, proces: Proces) -> None:
        try:
            _wyslij_sygnaly(uchwyt, proces)
        except BladAkcji:
            pass
        finally:
            with contextlib.suppress(OSError):
                os.close(uchwyt)

    # --- pozostałości po sesjach ---------------------------------------------------------------

    def porzadek_procesow(self) -> dict[str, Any]:
        """Grupy procesów z powiązaniem z sesjami na tym serwerze (ostatnia próbka usługi albo świeże obliczenie)."""
        return porzadek.szczegoly(self._kontekst())

    def porzadek_serwera(self, serwer: str) -> dict[str, Any]:
        """Odczyt porządku procesów wskazanego serwera (bez tokenu i potwierdzenia, bez wpisu w dzienniku napraw)."""
        if serwer == self.ustawienia.serwer:
            try:
                return self.porzadek_procesow()
            except BladZrodla as blad:
                raise BladAkcji("blad-wykonania", str(blad)) from blad
        if not isinstance(serwer, str) or self.ustawienia.sasiad(serwer) is None:
            raise BladAkcji("serwer-nieznany", f"Nie znam serwera {serwer}.")
        odpowiedz = self.sasiedzi.wyslij_polecenie(serwer, {"akcja": "porzadek-procesow", "cel": {}, "tryb": "wykonaj"}, LIMIT_SPRAWDZENIA_DOSTEPU_S)
        return _wynik_zdalny(odpowiedz, ("komunikat", "szczegoly"))["szczegoly"]

    def _przygotuj_pozostalosci(self, cel: dict[str, Any]) -> dict[str, Any]:
        k = self._kontekst(z_kontenerami=True)
        plan = zakonczenie_grup.zbuduj_plan(k, cel)
        podglad = zakonczenie_grup.opis_podgladu(k, plan)
        zakonczenie_grup.zapisz_plan(k, zakonczenie_grup.klucz_celu(cel), plan.klucze)
        liczba = liczba_z_nazwa(len(plan.procesy), "proces", "procesy", "procesów")
        ostrzezenia = [
            "Każdy proces dostanie najpierw prośbę o zakończenie. Jeśli nie zareaguje w ciągu 10 sekund, zostanie zakończony siłą i nie zapisze swoich danych.",
            "Przed wykonaniem strona jeszcze raz sprawdzi, że to nadal te same procesy (numer i czas startu) i że nadal są pozostałością. Procesów żywej sesji ani procesów krytycznych dla serwera nie obejmie: te kończy się osobno, przyciskiem przy procesie.",
        ]
        powod_ryzyka = "to procesy po zakończonej sesji (koniec udowodniony) i nikt na nie nie czeka."
        nazwa_celu = plan.grupy[0]["nazwa"] if len(plan.grupy) == 1 else f"{len(plan.grupy)} grup"
        return _opis_przygotowania(
            f"Zakończyć {liczba} ({nazwa_celu}) na serwerze {self.ustawienia.serwer}?",
            ostrzezenia, "niskie", powod_ryzyka, "nie",
            "Zakończonych procesów nie da się wznowić. Jeśli któryś był jednak potrzebny, trzeba uruchomić go od nowa.",
            podglad["szczegoly"],
        )

    def _zakoncz_pozostalosci(self, cel: dict[str, Any]) -> dict[str, Any]:
        k = self._kontekst(z_kontenerami=True)
        zapamietany = zakonczenie_grup.pobierz_plan(k, zakonczenie_grup.klucz_celu(cel))
        if zapamietany is None:
            raise BladAkcji("cel-zmienil-sie", "Podgląd pozostałości wygasł albo usługa została uruchomiona od nowa. Przygotuj zakończenie jeszcze raz.")
        plan = zakonczenie_grup.zbuduj_plan(k, cel)
        wspolne = [p for p in plan.procesy if (p.pid, p.start) in zapamietany]
        if not wspolne:
            raise BladAkcji("cel-zmienil-sie", "Procesy z podglądu już nie są pozostałością albo zniknęły. Odśwież stronę.")
        wynik = zakonczenie_grup.zakoncz_zestaw(k, wspolne)
        return zakonczenie_grup.opis_wyniku(wynik, plan, len(plan.procesy) - len(wspolne))

    # --- usługi systemd ------------------------------------------------------------------------

    def _przygotowanie_uslugi(self, akcja: str) -> Callable[[dict[str, Any]], dict[str, Any]]:
        def przygotuj(cel: dict[str, Any]) -> dict[str, Any]:
            try:
                p = zarzadzanie_uslugami.przygotuj(self._kontekst(), akcja, cel["jednostka"], self.ustawienia.serwer)
            except BladZrodla as blad:
                raise BladAkcji("blad-wykonania", str(blad)) from blad
            return _opis_przygotowania(p.opis, p.ostrzezenia, p.ryzyko, p.ryzyko_powod, p.odwracalne, p.cofniecie, p.szczegoly, p.krytyczne)
        return przygotuj

    def _wykonanie_uslugi(self, akcja: str) -> Callable[[dict[str, Any]], dict[str, Any]]:
        def wykonaj(cel: dict[str, Any]) -> dict[str, Any]:
            jednostka = cel["jednostka"]
            with self._blokada_uslug:
                if jednostka in self._uslugi_w_toku:
                    raise BladAkcji("cel-niedozwolony", f"Inna akcja na usłudze {jednostka} jest już w trakcie wykonywania. Poczekaj na jej koniec.")
                self._uslugi_w_toku.add(jednostka)
            try:
                return zarzadzanie_uslugami.wykonaj(self._kontekst(), akcja, jednostka, time.sleep)
            except BladZrodla as blad:
                # Odczyt stanu mógł zawieść już po zmianie usługi: wpis w dzienniku akcji powstaje tylko dla BladAkcji.
                raise BladAkcji("blad-wykonania", f"{blad} Sprawdź stan usługi {jednostka} po odświeżeniu strony.") from blad
            finally:
                with self._blokada_uslug:
                    self._uslugi_w_toku.discard(jednostka)
        return wykonaj

    # --- pamięć podręczna ----------------------------------------------------------------------

    def _przygotuj_pamiec(self, _: dict[str, Any]) -> dict[str, Any]:
        if self._w_toku["zwolnij-pamiec-podreczna"].locked():
            raise BladAkcji("cel-niedozwolony", "Zwalnianie pamięci już trwa.")
        # Kontrola uprawnień przed przygotowaniem (audyt napraw 3.3): na danaco-server jądro odmówiło tej czynności, więc nie pokazujemy naprawy, która się nie uda.
        kontrola = repair_preflight.zrzut_pamieci_podrecznej(self.sciezka_zrzutu_pamieci)
        if not kontrola.ok:
            raise BladAkcji("cel-niedozwolony", str(kontrola.powod))
        liczniki = system.meminfo(self._kontekst())
        podreczna = liczniki.get("Buffers", 0) + liczniki.get("Cached", 0) + liczniki.get("SReclaimable", 0)
        return _opis_przygotowania(
            f"Zwolnić pamięć podręczną na serwerze {self.ustawienia.serwer}?",
            [
                (
                    f"Zostanie opróżniona pamięć podręczna plików (teraz {bajty_tekst(podreczna)}). To nie jest pamięć zajęta przez programy — "
                    "system i tak oddaje ją, gdy jest potrzebna."
                ),
                "Zwolnienie niczego nie przyspieszy: przez kilkanaście minut odczyty z dysku będą wolniejsze, bo system odbuduje pamięć podręczną od nowa.",
                "To nie jest naprawa braku pamięci: pamięć dostępna po zwolnieniu nie rośnie (pamięć podręczna już się do niej wlicza), a może nawet spaść. "
                "Gdy pamięci brakuje, trzeba zakończyć program, który ją zajmuje.",
            ],
            "niskie", "nie zatrzymuje żadnych programów ani usług i nie usuwa danych.",
            "tak", "Pamięć podręczna odbuduje się sama podczas normalnej pracy serwera.",
            [("Pamięć dostępna", bajty_tekst(liczniki.get("MemAvailable", 0))), ("Pamięć podręczna", bajty_tekst(podreczna)),
             ("Pamięć zapasowa na dysku (swap) zajęta", bajty_tekst(liczniki.get("SwapTotal", 0) - liczniki.get("SwapFree", 0)))],
        )

    def _zwolnij_pamiec(self) -> dict[str, Any]:
        k = self._kontekst()
        przed = system.meminfo(k)
        os.sync()
        try:
            with open(self.sciezka_zrzutu_pamieci, "w", encoding="ascii") as plik:
                plik.write("3\n")
        except OSError as blad:
            raise BladAkcji("blad-wykonania", "Jądro nie pozwoliło zwolnić pamięci podręcznej.") from blad
        po = system.meminfo(k)

        def podreczna(m: dict[str, int]) -> int:
            return m.get("Buffers", 0) + m.get("Cached", 0) + m.get("SReclaimable", 0)

        return {
            "komunikat": (
                f"Pamięć podręczna została zwolniona: było {bajty_tekst(podreczna(przed))}, jest {bajty_tekst(podreczna(po))}. "
                f"Pamięć dostępna: {bajty_tekst(przed.get('MemAvailable', 0))} → {bajty_tekst(po.get('MemAvailable', 0))}."
            ),
            "szczegoly": {
                "dostepne_przed_b": przed.get("MemAvailable"), "dostepne_po_b": po.get("MemAvailable"),
                "podreczna_przed_b": podreczna(przed), "podreczna_po_b": podreczna(po),
            },
        }

    # --- maszyny wirtualne ---------------------------------------------------------------------

    def _maszyna(self, k: Kontekst, strefa: str, gniazdo: int) -> dict[str, Any]:
        if self.ustawienia.srodowiska_kod is None:
            raise BladAkcji("cel-niedozwolony", maszyny.BRAK_STREF)
        strefy = maszyny.odczytaj_strefy(k)
        opis = strefy.get(strefa)
        if opis is None:
            raise BladAkcji("cel-niedozwolony", f"Nie ma strefy maszyn o nazwie {strefa}.")
        if gniazdo > int(opis.get("gniazda") or 0):
            raise BladAkcji("cel-niedozwolony", f"Strefa {strefa} nie ma gniazda numer {gniazdo}.")
        wpis = maszyny.opisz_strefe(self.ustawienia, k.teraz_unix(), opis)["maszyny"][gniazdo - 1]
        if wpis["stan"] == "zatrzymana" and wpis["sesja"] is None:
            raise BladAkcji("cel-niedozwolony", "Ta maszyna już jest zatrzymana.")
        if "zatrzymaj-maszyne" not in wpis.get("akcje", []):
            raise BladAkcji("cel-niedozwolony", wpis.get("powod_podejrzenia") or "Tej maszyny nie da się zatrzymać z tej strony.")
        return wpis

    def _przygotuj_maszyne(self, cel: dict[str, Any]) -> dict[str, Any]:
        k = self._kontekst()
        wpis = self._maszyna(k, cel["strefa"], cel["gniazdo"])
        ostrzezenia = [
            (
                "Maszyna zostanie wyłączona, a jej sesja zakończona. Wszystko, co jest w maszynie (pliki, uruchomione programy), przepadnie — "
                "maszyny są jednorazowe."
            )
        ]
        if wpis["sesja"] is not None:
            ostrzezenia.append(zakoncz_zdanie(f"Sesja należy do konta {wpis['wlasciciel']} (zadanie {wpis['sesja']}) i trwa od {czas_trwania(wpis['trwa_s'] or 0)}"))
        ostrzezenia.append(
            "Wyniki pracy możesz jeszcze pobrać z karty maszyny (przycisk „Pobierz wyniki”). Po zatrzymaniu nie będzie to możliwe."
            if wpis["mozna_pobrac_wyniki"] else
            "Wyniki z tej maszyny może pobrać tylko właściciel jej sesji, poleceniem danaco-srodowisko "
            f"{cel['strefa']} pobierz <ścieżki> --do <katalog>. Zrób to przed zatrzymaniem."
        )
        szczegoly = [("Strefa", cel["strefa"]), ("Gniazdo", str(cel["gniazdo"])), ("Stan", ETYKIETY_STANU.get(wpis["stan"], wpis["stan"]))]
        if wpis["powod_podejrzenia"]:
            szczegoly.append(("Dlaczego na liście", wpis["powod_podejrzenia"]))
        if wpis["bezczynna_s"] is not None:
            szczegoly.append(("Bezczynna od", czas_trwania(wpis["bezczynna_s"])))
        ryzyko, powod = ("niskie", "maszyna wygląda na zawieszoną albo porzuconą.") if wpis["podejrzenie_zawieszenia"] else (
            "srednie", "ktoś może w tej maszynie właśnie pracować — jego praca zostanie przerwana.")
        return _opis_przygotowania(
            f"Zatrzymać maszynę wirtualną {cel['strefa']} (gniazdo {cel['gniazdo']}) na serwerze {self.ustawienia.serwer}?",
            ostrzezenia, ryzyko, powod, "nie",
            "Danych z maszyny nie da się odzyskać. Nową, czystą maszynę można uruchomić w dowolnej chwili.", szczegoly,
        )

    def _zatrzymaj_maszyne(self, cel: dict[str, Any]) -> dict[str, Any]:
        k = self._kontekst()
        self._maszyna(k, cel["strefa"], cel["gniazdo"])
        odpowiedz = maszyny.zatrzymaj(k, cel["strefa"], cel["gniazdo"])
        if isinstance(odpowiedz, dict) and odpowiedz.get("zakonczono") and odpowiedz.get("gniazdo") not in (None, cel["gniazdo"]):
            raise BladAkcji("blad-wykonania", "Usługa maszyn zatrzymała inne gniazdo, niż wskazano — sprawdź stan maszyn.")
        return {
            "komunikat": f"Maszyna {cel['strefa']} (gniazdo {cel['gniazdo']}) została zatrzymana, a jej sesja zakończona.",
            "szczegoly": {"strefa": cel["strefa"], "gniazdo": cel["gniazdo"]},
        }

    def _strefa_do_startu(self, k: Kontekst, strefa: str) -> dict[str, Any]:
        if self.ustawienia.srodowiska_kod is None:
            raise BladAkcji("cel-niedozwolony", maszyny.BRAK_STREF)
        opis = maszyny.odczytaj_strefy(k).get(strefa)
        if opis is None:
            raise BladAkcji("cel-niedozwolony", f"Nie ma strefy maszyn o nazwie {strefa}.")
        if self.starty_maszyn.trwa(strefa):
            raise BladAkcji("cel-niedozwolony", f"Uruchamianie maszyny w strefie {strefa} już trwa. Poczekaj, aż się skończy.")
        wpis = maszyny.opisz_strefe(self.ustawienia, k.teraz_unix(), opis)
        if "uruchom-maszyne" in wpis["akcje"]:
            return wpis
        wlasna = next((m for m in wpis["maszyny"] if m["uruchomiona_stad"]), None)
        if wlasna is not None:
            raise BladAkcji("cel-niedozwolony", f"W strefie {strefa} działa już maszyna uruchomiona z tej strony (gniazdo {wlasna['gniazdo']}). Użyj jej albo ją zatrzymaj.")
        raise BladAkcji("cel-niedozwolony", f"Wszystkie gniazda strefy {strefa} są zajęte (w kolejce: {len(opis.get('kolejka') or [])}). Poczekaj, aż któraś maszyna się zwolni.")

    def _przygotuj_start_maszyny(self, cel: dict[str, Any]) -> dict[str, Any]:
        strefa = cel["strefa"]
        wpis = self._strefa_do_startu(self._kontekst(), strefa)
        bezczynnosc_s, sesja_s = maszyny.limity_roli(self.ustawienia, "danaco-official")
        szczegoly = [
            ("Strefa", strefa), ("Wolne gniazda", f"{wpis['wolne_gniazda']} z {wpis['gniazda']}"), ("Maszyna", "czysta, ze wzorca strefy"),
            ("Sesja trwa najwyżej", czas_trwania(sesja_s)), ("Zamknięcie po bezczynności", czas_trwania(bezczynnosc_s)),
        ]
        return _opis_przygotowania(
            f"Uruchomić maszynę wirtualną w strefie {strefa} na serwerze {self.ustawienia.serwer}?",
            [
                "Maszyna ruszy z czystego wzorca strefy i zajmie jedno gniazdo oraz część pamięci i procesora serwera, dopóki jej nie zatrzymasz.",
                "Start trwa od kilkunastu sekund do kilku minut. Stan maszyny zobaczysz na liście maszyn.",
                "Maszyny są jednorazowe: po zatrzymaniu albo automatycznym zamknięciu wszystko, co w nich zostało, przepada. Wyniki pracy pobierz przed zatrzymaniem.",
            ],
            "srednie", "maszyna zajmuje zasoby serwera i gniazdo, z którego mogłyby korzystać inne zadania.",
            "tak", "Przycisk „Zatrzymaj maszynę” kończy sesję i zwalnia gniazdo; pliki utworzone w maszynie przepadają.", szczegoly,
        )

    def _uruchom_maszyne(self, cel: dict[str, Any]) -> dict[str, Any]:
        strefa = cel["strefa"]
        self._strefa_do_startu(self._kontekst(), strefa)
        try:
            self.starty_maszyn.rozpocznij(strefa, partial(self._start_maszyny_w_tle, strefa))
        except maszyny.BladMaszyn as blad:
            raise BladAkcji("cel-niedozwolony", str(blad)) from blad
        return {
            "komunikat": f"Uruchamianie maszyny w strefie {strefa} ruszyło. Maszyna pojawi się na liście jako „Działa”, gdy będzie gotowa.",
            "szczegoly": {"strefa": strefa},
        }

    def _start_maszyny_w_tle(self, strefa: str) -> None:
        cel = {"strefa": strefa}
        try:
            odpowiedz = maszyny.uruchom(self._kontekst(), strefa)
        except (BladZrodla, BladAkcji) as blad:
            komunikat = blad.komunikat if isinstance(blad, BladAkcji) else str(blad)
            self._zapisz("ostrzezenie", "wykonanie", "uruchom-maszyne", self.ustawienia.serwer, cel, "usluga", "blad:blad-wykonania",
                         f"Maszyna w strefie {strefa} nie wystartowała: {komunikat}")
            return
        gniazdo = odpowiedz["sesja"]["gniazdo"]
        self._zapisz("info", "maszyna-gotowa", "uruchom-maszyne", self.ustawienia.serwer, {**cel, "gniazdo": gniazdo}, "usluga", "ok",
                     f"Maszyna w strefie {strefa} (gniazdo {gniazdo}) jest gotowa.")

    # --- zadania zaplanowane (timery) ----------------------------------------------------------

    def _przygotuj_zadanie(self, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
        dane = akcje_zadan.przygotuj(self._kontekst(), akcja, cel)
        return _opis_przygotowania(
            dane["opis"], dane["ostrzezenia"], dane["ryzyko"], dane["ryzyko_powod"], dane["odwracalne"], dane["cofniecie"], dane["szczegoly"],
            krytyczne_skutek=dane.get("krytyczne"),
        )

    def _wykonaj_zadanie(self, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
        wynik = akcje_zadan.wykonaj(self._kontekst(), akcja, cel)
        if wynik.get("weryfikacja") == "odroczona" and KOLEJKA_WYKONANIA.get() is None:
            self.uruchom_w_tle(partial(self._zapisz_koniec_zadania, akcja, cel, ZRODLO_ZADANIA.get()), "weryfikacja-zadania")
        return wynik

    def _zapisz_koniec_zadania(self, akcja: str, cel: dict[str, Any], zrodlo: str | None) -> None:
        """Wątek weryfikacji zadania, które trwało dłużej niż czekało żądanie: po jego końcu wpis `weryfikacja` w dzienniku akcji z wynikiem końcowym
        (`ok`, gdy zadanie zakończyło się bez błędu; `blad`, gdy zakończyło się błędem; `brak-konca`, gdy nie skończyło się w terminie)."""
        try:
            koniec = akcje_zadan.poczekaj_na_koniec(
                self._kontekst(), cel["jednostka"], akcje_zadan.LIMIT_WERYFIKACJI_ZADANIA_S, akcje_zadan.ODSTEP_KONCA_ZADANIA_S, self.spij,
            )
        except (BladZrodla, BladAkcji, OSError) as blad:
            self._zapisz("ostrzezenie", "weryfikacja", akcja, self.ustawienia.serwer, cel, zrodlo or "usluga", "blad", f"Nie udało się sprawdzić wyniku zadania: {blad}")
            return
        if not koniec["koniec"]:
            wynik, poziom = "brak-konca", "ostrzezenie"
        elif koniec["wynik"] == "sukces":
            wynik, poziom = "ok", "info"
        else:
            wynik, poziom = "blad", "ostrzezenie"
        kontrole = [repair_verification.Kontrola("wynik zadania", "sukces", str(koniec["wynik"]), wynik == "ok").jako_slownik()]
        komunikat = koniec["komunikat"] if wynik != "ok" else f"Zadanie {koniec['nazwa']} zakończyło się bez błędu."
        self._zapisz(poziom, "weryfikacja", akcja, self.ustawienia.serwer, cel, zrodlo or "usluga", wynik, komunikat, kontrole=kontrole)

    def uruchom_w_tle(self, funkcja: Callable[[], None], nazwa: str) -> None:
        """Praca poza żądaniem (weryfikacja odroczona): osobny wątek demon; testy podstawiają natychmiastowe wywołanie."""
        threading.Thread(target=funkcja, name=nazwa, daemon=True).start()

    # --- zarządzanie serwerem: konta, zapora, kontenery, Caddy ---------------------------------

    def _przygotuj_zarzadzanie(self, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
        return _opis_przygotowania(*akcje_zarzadzania.przygotuj(self._kontekst(), self.ustawienia, akcja, cel))

    def _wykonaj_zarzadzanie(self, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
        return akcje_zarzadzania.wykonaj(self._kontekst(), self.ustawienia, akcja, cel)

    # --- aktualizacje systemu ------------------------------------------------------------------

    def _mozna_zaczac_aktualizacje(self, k: Kontekst) -> None:
        try:
            aktualizacje.sprawdz_czy_mozna_zaczac(k)
        except BladZrodla as blad:
            raise BladAkcji("cel-niedozwolony", str(blad)) from blad

    def _przygotuj_aktualizacje(self, rodzaj: str) -> dict[str, Any]:
        k = self._kontekst()
        self._mozna_zaczac_aktualizacje(k)
        serwer = self.ustawienia.serwer
        if rodzaj == "sprawdz":
            return _opis_przygotowania(
                f"Sprawdzić, czy są nowe aktualizacje na serwerze {serwer}?",
                [
                    "Serwer pobierze z internetu aktualną listę pakietów. Niczego nie instaluje i nie zmienia.",
                    "Sprawdzenie trwa zwykle kilkanaście sekund. Wynik pojawi się w obszarze Aktualizacje.",
                ],
                "niskie", "odświeżana jest tylko lista dostępnych pakietów, bez zmian w systemie.",
                "tak", "Nie ma czego cofać: lista pakietów odświeża się też sama każdej doby.",
                [("Zadanie", "sprawdzenie listy aktualizacji")],
            )
        stan = aktualizacje.zmierz_pakiety(k.wykonawca)
        liczby = stan["liczby"]
        bezpieczenstwa = rodzaj == "bezpieczenstwa"
        czekajace = liczby["bezpieczenstwa"] if bezpieczenstwa else liczby["wszystkie"]
        if not czekajace:
            raise BladAkcji(
                "cel-niedozwolony",
                "Nie ma teraz poprawek bezpieczeństwa do zainstalowania." if bezpieczenstwa else "Nie ma teraz aktualizacji do zainstalowania.",
            )
        nazwy = [p["nazwa"] for p in stan["pakiety"] if not p["wstrzymany"] and (p["bezpieczenstwa"] or not bezpieczenstwa)]
        ostrzezenia = [
            "Instalacja działa w tle i trwa zwykle kilka minut. Możesz zamknąć stronę; postęp zobaczysz w obszarze Aktualizacje.",
            "Podczas instalacji niektóre usługi mogą na chwilę uruchomić się ponownie same. Ta strona nie restartuje usług.",
            "Po instalacji system może poprosić o ponowne uruchomienie serwera, żeby zacząć używać nowego jądra.",
        ]
        if bezpieczenstwa:
            ostrzezenia.append("Instalator może też usunąć stare, nieużywane jądra, tak jak robi to co noc system.")
        szczegoly = [
            ("Do zainstalowania", f"{czekajace} z {liczby['wszystkie']} aktualizacji" if bezpieczenstwa else str(czekajace)),
            ("Poprawki bezpieczeństwa", str(liczby["bezpieczenstwa"])),
            ("Pakiety", ", ".join(nazwy[:6]) + (f" i {len(nazwy) - 6} innych" if len(nazwy) > 6 else "")),
        ]
        if liczby["wstrzymane"]:
            szczegoly.append(("Wstrzymane przez Ubuntu", str(liczby["wstrzymane"])))
        ryzyko, powod = ("niskie", "to te same poprawki, które system instaluje co noc sam.") if bezpieczenstwa else (
            "srednie", "aktualizacje spoza bezpieczeństwa mogą zmienić działanie programów i usług na serwerze.")
        return _opis_przygotowania(
            f"Zainstalować {'poprawki bezpieczeństwa' if bezpieczenstwa else 'wszystkie aktualizacje'} na serwerze {serwer}?",
            ostrzezenia, ryzyko, powod, "nie", "Zainstalowanych pakietów nie da się wycofać z tej strony.", szczegoly,
        )

    def _rozpocznij_aktualizacje(self, rodzaj: str) -> dict[str, Any]:
        k = self._kontekst()
        with self._start_aktualizacji:
            self._mozna_zaczac_aktualizacje(k)
            try:
                aktualizacje.uruchom_zadanie(k, rodzaj)
            except BladZrodla as blad:
                raise BladAkcji("blad-wykonania", str(blad)) from blad
        if rodzaj == "sprawdz":
            komunikat = "Sprawdzanie aktualizacji ruszyło w tle. Wynik pojawi się w obszarze Aktualizacje za kilkanaście sekund."
        else:
            komunikat = "Instalacja ruszyła w tle. Postęp zobaczysz w obszarze Aktualizacje."
        return {"komunikat": komunikat, "szczegoly": {}}

    # --- restart serwera -----------------------------------------------------------------------

    def _restart_juz_zaplanowany(self, k: Kontekst) -> bool:
        kod, tekst = k.uruchom(["systemctl", "is-active", f"{JEDNOSTKA_RESTARTU}.timer"], 5.0)
        return kod == 0 and tekst.strip() == "active"

    def _odmow_gdy_trwa_instalacja(self, k: Kontekst) -> None:
        """Restart w trakcie instalacji pakietów zostawiłby system z niedokończoną konfiguracją pakietów."""
        if aktualizacje.zadanie_trwa(k):
            raise BladAkcji("cel-niedozwolony", "Trwa instalacja aktualizacji. Poczekaj, aż się skończy, i dopiero wtedy uruchom serwer ponownie.")
        if aktualizacje.apt_zajety(k)["zajety"]:
            raise BladAkcji("cel-niedozwolony", f"{aktualizacje.KOMUNIKAT_ZAJETEGO_APT} Ponowne uruchomienie serwera w trakcie instalacji pakietów jest niebezpieczne.")

    def _przygotuj_restart_serwera(self, _: dict[str, Any]) -> dict[str, Any]:
        k = self._kontekst()
        if self._restart_juz_zaplanowany(k):
            raise BladAkcji("cel-niedozwolony", "Ponowne uruchomienie serwera jest już zaplanowane.")
        self._odmow_gdy_trwa_instalacja(k)
        sekcja = kontenery.zbierz(k)
        kontenery_dzialajace = sum(1 for c in sekcja["lista"] if c["stan"] == "dziala") if sekcja.get("dostepne") else 0
        k.tabela_procesow = procesy.odczytaj_tabele(k, z_pamiecia=False)
        sesje_claude = sesje.liczba_sesji(k)
        maszyny_z_sesja = sum(
            1 for strefa in maszyny.zbierz(k).get("strefy", []) for m in strefa["maszyny"] if m["sesja"] is not None or m["stan"] != "zatrzymana"
        )
        serwer = self.ustawienia.serwer
        czeka = aktualizacje.restart(k)
        return _opis_przygotowania(
            f"Uruchomić ponownie cały serwer {serwer}?",
            [
                (
                    f"Serwer zostanie wyłączony i włączony ponownie {OPOZNIENIE_RESTARTU_S} sekund po potwierdzeniu. Zwykle trwa to kilka minut, "
                    "a w tym czasie nie będzie dostępny."
                ),
                (
                    f"Zostaną przerwane: kontenery ({kontenery_dzialajace}), maszyny wirtualne z sesją ({maszyny_z_sesja}), "
                    f"sesje Claude Code ({sesje_claude}), wszystkie usługi i połączenia."
                ),
                "Wszystko, co programy trzymały tylko w pamięci, przepadnie.",
            ],
            "wysokie", "przerywa pracę wszystkich usług, kontenerów, maszyn wirtualnych i sesji na tym serwerze.",
            "nie", f"Po potwierdzeniu nie da się już tego zatrzymać z tej strony (odliczanie trwa {OPOZNIENIE_RESTARTU_S} sekund).",
            [("Kontenery działające", str(kontenery_dzialajace)), ("Maszyny z sesją", str(maszyny_z_sesja)), ("Sesje Claude Code", str(sesje_claude)),
             ("Restart po aktualizacji", "czeka od " + (czas_lokalny(unix_z_iso(czeka["od"]), "%Y-%m-%d %H:%M") or "nieznanej chwili") if czeka["potrzebny"] else "nie jest potrzebny")],
        )

    def _restart_serwera(self) -> dict[str, Any]:
        k = self._kontekst()
        if self._restart_juz_zaplanowany(k):
            raise BladAkcji("cel-niedozwolony", "Ponowne uruchomienie serwera jest już zaplanowane.")
        with self._start_aktualizacji:
            self._odmow_gdy_trwa_instalacja(k)
            kod, _ = self._zaplanuj_restart(k)
        if kod != 0:
            raise BladAkcji("blad-wykonania", "Nie udało się zaplanować ponownego uruchomienia serwera.")
        return {
            "komunikat": f"Serwer {self.ustawienia.serwer} uruchomi się ponownie za {OPOZNIENIE_RESTARTU_S} sekund i przez kilka minut będzie niedostępny.",
            "szczegoly": {"za_s": OPOZNIENIE_RESTARTU_S},
        }

    def _zaplanuj_restart(self, k: Kontekst) -> tuple[int, str]:
        return k.uruchom([
            "systemd-run", f"--unit={JEDNOSTKA_RESTARTU}", f"--on-active={OPOZNIENIE_RESTARTU_S}", "--collect", "/usr/bin/systemctl", "reboot",
        ], 10.0)

    # --- dostęp: klucze SSH, ustawienia sshd, tunel ----------------------------------------------

    def _przygotuj_wzorzec_dostepu(self, _: dict[str, Any]) -> dict[str, Any]:
        wiersze, ostrzezenia_kluczy = self.dostep.podglad_wzorca()
        ostrzezenia = [
            "Wzorzec zapisze klucze logowania, ustawienia SSH i listę połączeń tunelu widoczne teraz. Od tej chwili „Przywróć dostęp” będzie dążyć do tego stanu.",
            "Zapamiętuj wzorzec tylko wtedy, gdy dostęp działa tak, jak ma działać: wszystko, co jest w pliku kluczy, trafi do wzorca.",
            *ostrzezenia_kluczy,
        ]
        if self.dostep.wzorzec() is not None:
            ostrzezenia.append("Poprzedni wzorzec zostanie zastąpiony.")
        return _opis_przygotowania(
            f"Zapamiętać obecny dostęp serwera {self.ustawienia.serwer} jako wzorzec?", ostrzezenia, "srednie",
            "wzorzec decyduje o tym, co przywracanie uzna za poprawny dostęp; sam zapis niczego na serwerze nie zmienia.",
            "czesciowo", "Poprzedni wzorzec zostaje zastąpiony; nowy wzorzec można w każdej chwili zapamiętać jeszcze raz z innego stanu.",
            wiersze,
        )

    def _plan_dostepu(self, rodzaj: str | None) -> dict[str, list[str]]:
        plan = self.dostep.plan()
        wybrany = plan if rodzaj is None else {rodzaj: plan[rodzaj]}
        if not any(wybrany.values()):
            raise BladAkcji("cel-niedozwolony", "Dostęp zgadza się ze wzorcem — nie ma czego przywracać.")
        return wybrany

    def _przygotuj_przywrocenie_dostepu(self, _: dict[str, Any]) -> dict[str, Any]:
        plan = self._plan_dostepu(None)
        zmienia_klucze = bool(plan["klucze"] or plan["sshd"])
        etykiety = {"klucze": "Klucze logowania", "sshd": "Ustawienia SSH", "tunel": "Tunel"}
        brak_uprawnien_tunelu = repair_preflight.przeladowanie_sieci(self._kontekst()) if plan["tunel"] else None
        if brak_uprawnien_tunelu is not None and not brak_uprawnien_tunelu.ok and not zmienia_klucze:
            raise BladAkcji("cel-niedozwolony", str(brak_uprawnien_tunelu.powod))
        return _opis_przygotowania(
            f"Przywrócić dostęp serwera {self.ustawienia.serwer} do zapamiętanego wzorca?",
            [
                "Zostaną naprawione tylko różnice ze wzorcem. Obcych kluczy to nie usuwa.",
                "Nowe ustawienia SSH wchodzą w życie dopiero po sprawdzeniu ich składni; przy błędzie wracają poprzednie pliki.",
                *(["Tunel zostanie uruchomiony ponownie: połączenia przez tunel (m.in. z komputerem właściciela) na chwilę się przerwą."] if plan["tunel"] else []),
                *([f"Uwaga: część „tunel” się nie powiedzie. {brak_uprawnien_tunelu.powod}"] if brak_uprawnien_tunelu is not None and not brak_uprawnien_tunelu.ok else []),
            ],
            "srednie" if zmienia_klucze else "niskie",
            "zmienia pliki kluczy logowania lub ustawień SSH, ale tylko do stanu uznanego wcześniej za poprawny." if zmienia_klucze
            else "restart tunelu przerywa połączenia przez tunel tylko na chwilę.",
            "czesciowo", "Poprzednia treść zmienianych plików wraca na miejsce tylko przy błędzie w trakcie; potem cofa się je ręcznie albo zapamiętując wzorzec od nowa.",
            [(etykiety[k], " ".join(v)) for k, v in plan.items() if v],
        )

    def _przygotuj_przywrocenie_kluczy(self, _: dict[str, Any]) -> dict[str, Any]:
        plan = self._plan_dostepu("klucze")
        return _opis_przygotowania(
            f"Przywrócić klucze logowania serwera {self.ustawienia.serwer} do wzorca?",
            ["Brakujące klucze zostaną dopisane, opcje i prawa plików poprawione. Obcych kluczy to nie usuwa."],
            "srednie", "zmienia pliki authorized_keys, ale tylko do stanu uznanego wcześniej za poprawny.",
            "czesciowo", "Poprzednia treść plików wraca na miejsce tylko przy błędzie w trakcie zapisu.",
            [("Zmiany", " ".join(plan["klucze"]))],
        )

    def _przygotuj_tunel(self, _: dict[str, Any]) -> dict[str, Any]:
        # Kontrola uprawnień przed przygotowaniem (audyt napraw 3.3): `networkctl reload` wymaga polkit, którego konto usługi na danaco-server nie miało.
        kontrola = repair_preflight.przeladowanie_sieci(self._kontekst())
        if not kontrola.ok:
            raise BladAkcji("cel-niedozwolony", str(kontrola.powod))
        stan = self.dostep.tunel.stan()
        dziala = stan["poziom"] == "ok"
        szczegoly = [("Tunel", stan["problemy"][0] if stan["problemy"] else "działa")]
        for peer in stan["peery"]:
            wiek = "brak uzgodnienia" if peer["wiek_s"] is None else f"uzgodnienie {czas_trwania(peer['wiek_s'])} temu"
            szczegoly.append((f"Połączenie z {peer['nazwa'] or peer['adres'] or 'nieznanym węzłem'}", wiek))
        return _opis_przygotowania(
            f"Uruchomić ponownie tunel prywatny serwera {self.ustawienia.serwer}?",
            [
                "Ustawienia sieci zostaną przeładowane, a gdy to nie wystarczy, interfejs tunelu zostanie usunięty i utworzony od nowa.",
                "Na kilka do kilkunastu sekund przerwą się połączenia przez tunel: z drugim serwerem i z komputerem właściciela. Strona i SSH z internetu działają dalej.",
                *(["Tunel działa poprawnie, więc ponowne uruchomienie jest zwykle niepotrzebne."] if dziala else []),
            ],
            "srednie" if dziala else "niskie", "przerywa połączenia przez tunel na chwilę." if dziala else "tunel i tak nie działa poprawnie.",
            "tak", "Tunel odtwarza się z tych samych plików ustawień; komputer właściciela łączy się z nim sam po kilkudziesięciu sekundach.", szczegoly,
        )

    def _przygotuj_dodanie_klucza(self, cel: dict[str, Any]) -> dict[str, Any]:
        try:
            klucz, _ = self.dostep.sprawdz_nowy_klucz(cel["konto"], cel["klucz"])
        except BladDostepu as blad:
            raise BladAkcji("cel-niedozwolony", str(blad)) from blad
        ostrzezenia = [
            f"Każdy, kto ma pasujący klucz prywatny, będzie mógł zalogować się na konto {cel['konto']} bez hasła.",
            "Klucza nie ma we wzorcu dostępu, więc „Sprawdź dostęp” pokaże go jako obcy, dopóki nie zapamiętasz wzorca od nowa.",
        ]
        if not klucz.ogranicza_adres:
            ostrzezenia.append("Klucz nie ma opcji from=, więc działa z każdego adresu.")
        szczegoly = [
            ("Konto", cel["konto"]), ("Klucz", etykieta_klucza(klucz)), ("Odcisk", klucz.odcisk), ("Typ", klucz.typ),
            ("Opcje", ", ".join(klucz.nazwy_opcji) or "brak"),
        ]
        return _opis_przygotowania(
            f"Dodać klucz {etykieta_klucza(klucz)} do konta {cel['konto']}?", ostrzezenia,
            "wysokie", "klucz daje pełny dostęp do konta tym, którzy mają jego część prywatną.",
            "tak", "Klucz można usunąć w obszarze Dostęp („Usuń obcy klucz”), o ile nie należy do wzorca.", szczegoly,
        )

    def _przygotuj_usuniecie_obcego_klucza(self, cel: dict[str, Any]) -> dict[str, Any]:
        klucz = self.dostep.sprawdz_obcy_klucz(cel["konto"], cel["odcisk"])
        szczegoly = [
            ("Konto", cel["konto"]), ("Klucz", etykieta_klucza(klucz)), ("Odcisk", klucz.odcisk), ("Typ", klucz.typ),
            ("Opcje", ", ".join(klucz.nazwy_opcji) or "brak"),
        ]
        return _opis_przygotowania(
            f"Usunąć obcy klucz {etykieta_klucza(klucz)} z konta {cel['konto']}?",
            [
                "Klucz zniknie z pliku authorized_keys tego konta. Kto się nim logował, straci dostęp.",
                "Klucza nie ma we wzorcu, więc „Przywróć dostęp” go nie odtworzy.",
                *self.dostep.ostrzezenia_usuniecia_klucza(cel["konto"], cel["odcisk"]),
            ],
            "wysokie", "odcina każdego, kto loguje się tym kluczem; klucz mógł być potrzebny i po prostu nie trafił do wzorca.",
            "nie", "Klucza nie da się odzyskać z tej strony. Trzeba go dopisać do pliku od nowa.", szczegoly,
        )


def _opis_z_pozycji(opis: dict[str, Any], pozycja: dict[str, Any]) -> dict[str, Any]:
    """Opis przygotowania naprawy z kolejki: szczegóły planu (problem, polecenie, kontrole skutku, cofnięcie) przed faktami z bieżącego odczytu i
    pole `pozycja` dla okna potwierdzenia."""
    if not pozycja:
        return opis
    plan = {k: v for k, v in pozycja["plan"].items() if k in ("command", "preconditions", "verify", "undo", "undo_reason", "risk", "risk_reason")}
    szczegoly = [{"etykieta": e, "wartosc": w} for e, w in repair_queue.opis_okna(pozycja)]
    return {**opis, "szczegoly": [*szczegoly, *opis["szczegoly"]], "pozycja": {"id": pozycja["id"], "name": pozycja["name"], "problem": pozycja["problem"], "plan": plan}}


def _wynik_z_listy(wiersze: list[str], gdy_pusto: str, komunikat: str) -> dict[str, Any]:
    if not wiersze:
        return {"komunikat": gdy_pusto, "wiersze": []}
    return {"komunikat": f"{komunikat} ({liczba_z_nazwa(len(wiersze), 'zmiana', 'zmiany', 'zmian')}).", "wiersze": wiersze}


def _wynik_zdalny(odpowiedz: dict[str, Any], pola: tuple[str, ...], opcjonalne: tuple[str, ...] = ()) -> dict[str, Any]:
    if not odpowiedz.get("ok"):
        dodatkowe = {k: v for k, v in odpowiedz.items() if k not in ("ok", "kod", "komunikat")}
        raise BladAkcji(str(odpowiedz.get("kod") or "blad-wykonania"), str(odpowiedz.get("komunikat") or "Drugi serwer odmówił wykonania akcji."), **dodatkowe)
    if any(p not in odpowiedz for p in pola):
        raise BladAkcji("blad-wykonania", "Drugi serwer odpowiedział w niezrozumiały sposób.")
    return {**{p: odpowiedz[p] for p in pola}, **{p: odpowiedz[p] for p in opcjonalne if p in odpowiedz}}


def _sekundy(czas: float) -> str:
    return f"{czas:g}".replace(".", ",") + " s"


def _czekaj_na_koniec(uchwyt: int, czas_s: float) -> bool:
    odpytywanie = select.poll()
    odpytywanie.register(uchwyt, select.POLLIN)
    return bool(odpytywanie.poll(czas_s * 1000))


def _wyslij_sygnaly(uchwyt: int, proces: Proces) -> dict[str, Any]:
    """SIGTERM, po 10 s SIGKILL; operacje idą przez pidfd, więc numer procesu nie może wskazać innego programu."""
    nazwa = f"{proces.nazwa} (PID {proces.pid})"
    poczatek = time.monotonic()
    try:
        signal.pidfd_send_signal(uchwyt, signal.SIGTERM)
    except ProcessLookupError:
        return {"komunikat": f"Proces {nazwa} zdążył zakończyć się sam.", "szczegoly": {"sygnal": None, "czas_s": 0.0}}
    except PermissionError as blad:
        raise BladAkcji("blad-wykonania", f"System nie pozwolił zakończyć procesu {nazwa}.") from blad
    if _czekaj_na_koniec(uchwyt, CZAS_PROSBY_O_KONIEC_S):
        czas = round(time.monotonic() - poczatek, 1)
        return {"komunikat": f"Proces {nazwa} został zakończony po prośbie o zakończenie (po {_sekundy(czas)}).", "szczegoly": {"sygnal": "SIGTERM", "czas_s": czas}}
    try:
        signal.pidfd_send_signal(uchwyt, signal.SIGKILL)
    except ProcessLookupError:
        return {"komunikat": f"Proces {nazwa} zakończył się sam w ostatniej chwili.", "szczegoly": {"sygnal": "SIGTERM", "czas_s": CZAS_PROSBY_O_KONIEC_S}}
    if _czekaj_na_koniec(uchwyt, CZAS_ZAKONCZENIA_SILA_S):
        czas = round(time.monotonic() - poczatek, 1)
        return {"komunikat": f"Proces {nazwa} nie reagował na prośbę, więc został zakończony siłą (po {_sekundy(czas)}).", "szczegoly": {"sygnal": "SIGKILL", "czas_s": czas}}
    raise BladAkcji("blad-wykonania", f"Proces {nazwa} nie odpowiada nawet na zakończenie siłą (czeka na dysk lub urządzenie). Nie udało się go zakończyć.")
