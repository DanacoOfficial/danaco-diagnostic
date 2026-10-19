"""Wątki usługi: jedna klasa pętli okresowej (`Petla`) i rejestr wątków ze wspólnym zdarzeniem zatrzymania (`Watki`).

Pętla zbierania stanu, odpytywania sąsiadów, zapisu strony, sprzątania punktów kopii, nadzoru zleceń i sprzątania prób hooków to ten sam szablon:
krok, obsługa błędu, odczekanie, sprawdzenie zatrzymania. Błąd jednego przebiegu trafia do dziennika (`blad_zrodla`) i nie kończy pętli — w jednym miejscu,
a nie w sześciu kopiach."""

import threading
import time
from collections.abc import Callable
from typing import Any

from ..rdzen.dziennik import Dziennik

LIMIT_KONCZENIA_WATKOW_S = 5.0


class Petla:
    """Krok wykonywany w kółko w jednym wątku, aż ustawi się zdarzenie zatrzymania.

    `co_ile_s` to okres (liczba albo funkcja czytająca go z żywych ustawień przy każdym obrocie): od początku jednego kroku do początku następnego,
    ale nie krócej niż `minimum_s`. Przy `od_poczatku=False` okres jest stałą przerwą po zakończeniu kroku. Odczekanie przerywa `budzik`
    (domyślnie zdarzenie zatrzymania): pętla zbierania budzi się nim wcześniej, gdy akcja zmieniła stan serwera. `zrodlo_bledu` to nazwa źródła we wpisie dziennika."""

    def __init__(self, nazwa: str, co_ile_s: float | Callable[[], float], krok: Callable[[], object], dziennik: Dziennik, *, zatrzymanie: threading.Event | None = None,
                 budzik: threading.Event | None = None, minimum_s: float = 0.0, od_poczatku: bool = True, zrodlo_bledu: str | None = None,
                 opoznienie_s: float = 0.0) -> None:
        self.nazwa = nazwa
        self.zdarzenie_stop = zatrzymanie if zatrzymanie is not None else threading.Event()
        self.budzik = budzik if budzik is not None else self.zdarzenie_stop
        self.zrodlo_bledu = zrodlo_bledu or nazwa
        self.watek: threading.Thread | None = None
        self._co_ile_s = co_ile_s
        self._krok = krok
        self._dziennik = dziennik
        self._minimum_s = minimum_s
        self._od_poczatku = od_poczatku
        self._opoznienie_s = opoznienie_s

    def okres_s(self) -> float:
        return float(self._co_ile_s() if callable(self._co_ile_s) else self._co_ile_s)

    def wykonaj(self) -> None:
        """Pętla w bieżącym wątku; wraca po ustawieniu zdarzenia zatrzymania (także podczas odczekiwania)."""
        if self._opoznienie_s and self.zdarzenie_stop.wait(self._opoznienie_s):
            return
        while not self.zdarzenie_stop.is_set():
            poczatek = time.monotonic()
            try:
                self._krok()
            except Exception as blad:  # noqa: BLE001 — granica wątku: błąd jednego przebiegu nie zatrzymuje pętli
                self._dziennik.blad_zrodla(self.zrodlo_bledu, blad)
            trwanie = time.monotonic() - poczatek if self._od_poczatku else 0.0
            self.budzik.wait(max(self._minimum_s, self.okres_s() - trwanie))

    def uruchom(self) -> threading.Thread:
        if self.watek is not None:
            raise RuntimeError(f"Pętla „{self.nazwa}” już została uruchomiona.")
        self.watek = threading.Thread(target=self.wykonaj, name=self.nazwa, daemon=True)
        self.watek.start()
        return self.watek

    def zatrzymaj(self, limit_s: float = 0.0) -> None:
        """Ustawia zdarzenie zatrzymania (wspólne dla pętli, które je dzielą) i budzi odczekiwanie; z `limit_s` czeka tyle na koniec wątku."""
        self.zdarzenie_stop.set()
        self.budzik.set()
        if limit_s > 0 and self.watek is not None and self.watek is not threading.current_thread():
            self.watek.join(limit_s)


class Watki:
    """Rejestr wątków usługi: wspólne zdarzenie zatrzymania, uruchamianie pętli i dowolnych celów oraz oczekiwanie na ich koniec w jednym limicie czasu.

    Kolejność uruchamiania i zatrzymywania ustala usługa (jawne listy kroków); rejestr tylko pamięta wątki i budziki."""

    def __init__(self, limit_konczenia_s: float = LIMIT_KONCZENIA_WATKOW_S) -> None:
        self.zdarzenie_stop = threading.Event()
        self.limit_konczenia_s = limit_konczenia_s
        self._watki: list[threading.Thread] = []
        self._budziki: list[threading.Event] = []

    def petla(self, nazwa: str, co_ile_s: float | Callable[[], float], krok: Callable[[], object], dziennik: Dziennik, **opcje: Any) -> Petla:
        """Pętla na wspólnym zdarzeniu zatrzymania; jeszcze nieuruchomiona (`uruchom_petle`)."""
        petla = Petla(nazwa, co_ile_s, krok, dziennik, zatrzymanie=self.zdarzenie_stop, **opcje)
        if petla.budzik is not self.zdarzenie_stop:
            self._budziki.append(petla.budzik)
        return petla

    def uruchom(self, nazwa: str, cel: Callable[[], None]) -> threading.Thread:
        """Wątek dla dowolnego celu (serwer HTTP, pętla należąca do domeny); kończy się razem z procesem."""
        watek = threading.Thread(target=cel, name=nazwa, daemon=True)
        watek.start()
        self._watki.append(watek)
        return watek

    def uruchom_petle(self, petla: Petla) -> threading.Thread:
        watek = petla.uruchom()
        self._watki.append(watek)
        return watek

    def zglos_zatrzymanie(self) -> None:
        """Ustawia zdarzenie zatrzymania i budzi pętle, które czekają na własny budzik zamiast na zdarzenie zatrzymania."""
        self.zdarzenie_stop.set()
        for budzik in self._budziki:
            budzik.set()

    def poczekaj_na_koniec(self) -> None:
        """Czeka (łącznie najwyżej `limit_konczenia_s`) na koniec rozpoczętej pracy wątków, żeby po powrocie nie zapisywały już plików stanu ani strony."""
        koniec = time.monotonic() + self.limit_konczenia_s
        for watek in self._watki:
            if watek is not threading.current_thread():
                watek.join(max(0.0, koniec - time.monotonic()))
        self._watki.clear()

    def aktywne(self) -> list[threading.Thread]:
        return [watek for watek in self._watki if watek.is_alive()]

    def wszystkie(self) -> list[threading.Thread]:
        return list(self._watki)
