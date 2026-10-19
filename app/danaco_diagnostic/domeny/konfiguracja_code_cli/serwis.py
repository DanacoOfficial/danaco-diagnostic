"""Zakładka Danaco Config po stronie usługi: wątki przechwytywania i przeszukiwania kodu oraz punkty wejścia dla tras API.

Jedna instancja żyje w `Usluga`. Raport składa dane obu serwerów: ten serwer czyta lokalnie, drugi przez ten sam odczyt `config-raport`
co inne odczyty zarządzania (SSH, polecenie `zarzadzanie-odczyt`). Odczyty konfiguracji miejsc (katalog, miejsce, historia, podgląd zmiany)
dotyczą repozytorium `danaco-config` tego serwera, czyli serwera naprawczego, na którym zmiany się zapisuje.
"""

import contextlib
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from http import HTTPStatus
from typing import Any

from .miejsca import historia as historia_miejsc, katalog as katalog_opcji, nowe_miejsce, zapis
from ... import config_hooki_zainstalowane, config_hooks, config_limits, config_raport
from .zasoby import instrukcje, mcp as edytor_mcp, podagenci as edytor_podagentow, polityka as polityka_serwera, potok, zmienne_danaco as edytor_zmiennych
from ...config_kod import SkanerKodu
from ...config_przechwytywanie import Przechwytywanie
from .miejsca.rejestr import wczytaj_wyjatki
from ...config_uruchomienia import RejestrUruchomien
from ...kontekst import BladZrodla, Kontekst, iso
from ...odczyty_zarzadzania import OdczytySerwerow
from ...ustawienia import Ustawienia
from ...uwierzytelnianie import BladAkcji

# Kody błędów, które moduły tej domeny (miejsca, zasoby, git, synchronizacja, akcje) zgłaszają jako `BladAkcji`, z kodem odpowiedzi HTTP
# z `serwer.STATUSY_BLEDOW`; kody podpakietów `uruchomienia` i `hooki` są w ich modułach. Test porównuje tę listę z kodami użytymi w źródłach tych modułów.
KODY_BLEDOW: dict[str, HTTPStatus] = {
    "zle-zadanie": HTTPStatus.BAD_REQUEST,
    "cel-niedozwolony": HTTPStatus.CONFLICT,
    "cel-zmienil-sie": HTTPStatus.CONFLICT,
    "blad-wykonania": HTTPStatus.INTERNAL_SERVER_ERROR,
    "zrodlo-niedozwolone": HTTPStatus.FORBIDDEN,
}


class SerwisKonfiguracji:
    def __init__(self, ustawienia: Callable[[], Ustawienia], odczyty: OdczytySerwerow, konta_claude: Callable[[], list[dict[str, Any]]]) -> None:
        self._ustawienia = ustawienia
        self._odczyty = odczyty
        self._konta_claude = konta_claude
        self.rejestr_uruchomien = RejestrUruchomien(lambda: ustawienia().katalog_danych_config, lambda: ustawienia().danaco_config.retencja_dni)
        self.przechwytywanie = Przechwytywanie(ustawienia, self.rejestr_uruchomien)
        self.skaner = SkanerKodu(ustawienia, lambda: wczytaj_wyjatki(ustawienia()))

    def uruchom(self) -> None:
        self.przechwytywanie.uruchom()
        self.skaner.uruchom()

    def zatrzymaj(self) -> None:
        self.przechwytywanie.zatrzymaj()
        self.skaner.zatrzymaj()

    def _kontekst(self) -> Kontekst:
        return Kontekst(self._ustawienia())

    def _serwery(self) -> list[str]:
        u = self._ustawienia()
        return [u.serwer, *(s.serwer for s in u.sasiedzi if s.ssh and not s.wylaczony)]

    def raport(self) -> dict[str, Any]:
        """Raport wszystkich miejsc z obu serwerów; serwer, który nie odpowiedział, jest w polu `niedostepne` z powodem, a reszta raportu zostaje."""
        u = self._ustawienia()

        def pobierz(serwer: str) -> tuple[str, dict[str, Any] | None, str | None]:
            try:
                return serwer, self._odczyty.odczytaj(serwer, "config-raport", None), None
            except BladAkcji as blad:
                return serwer, None, blad.komunikat

        serwery = self._serwery()
        with ThreadPoolExecutor(max_workers=max(1, len(serwery))) as pula:
            wyniki = list(pula.map(pobierz, serwery))
        raporty = {serwer: raport for serwer, raport, _ in wyniki}
        bledy = {serwer: blad for serwer, _, blad in wyniki if blad}
        wynik = config_raport.polacz(raporty, bledy)
        wynik.update(wygenerowano=iso(time.time()), serwer_zapisu=u.serwer_akcji, konta_claude=self._konta_claude())
        return wynik

    def katalog(self) -> dict[str, Any]:
        return katalog_opcji.zbuduj(self._ustawienia())

    def miejsce(self, identyfikator: Any) -> dict[str, Any]:
        return zapis.szczegoly_miejsca(self._ustawienia(), identyfikator)

    def historia(self, parametry: dict[str, Any]) -> dict[str, Any]:
        return historia_miejsc.historia(self._ustawienia(), parametry)

    def zmiana(self, commit: Any) -> dict[str, Any]:
        return historia_miejsc.zmiana(self._ustawienia(), commit)

    def podglad(self, zadanie: dict[str, Any]) -> dict[str, Any]:
        u = self._ustawienia()
        if not u.serwer_wydaje_polecenia:
            raise BladAkcji("zrodlo-niedozwolone", f"Konfigurację zmienia się przez serwer {u.serwer_akcji}.")
        return zapis.przygotuj_propozycje(self._kontekst(), u, zadanie)

    # --- edytory spoza katalogu miejsca: instrukcje i bloki, narzędzia MCP, polityka serwera, nowe miejsce, historia i publikacja ---

    def instrukcja(self, identyfikator: Any) -> dict[str, Any]:
        return instrukcje.odczytaj_instrukcje(self._ustawienia(), identyfikator)

    def bloki(self) -> dict[str, Any]:
        return instrukcje.lista_blokow(self._ustawienia())

    def blok(self, nazwa: Any) -> dict[str, Any]:
        return instrukcje.odczytaj_blok(self._ustawienia(), nazwa)

    def mcp(self, identyfikator: Any) -> dict[str, Any]:
        return edytor_mcp.odczytaj_mcp(self._kontekst(), self._ustawienia(), identyfikator)

    def programy(self) -> dict[str, Any]:
        """Dziedziny i programy katalogu programów: lokalnie tam, gdzie leży katalog (danaco-nexus), inaczej przez odczyt zarządzania z tego serwera."""
        u = self._ustawienia()
        try:
            return edytor_mcp.odczytaj_programy(self._kontekst())
        except BladZrodla as blad:
            sasiad = next((s for s in u.sasiedzi if s.ssh and not s.wylaczony and s.serwer == edytor_mcp.SERWER_KATALOGU_PROGRAMOW), None)
            if sasiad is None:
                raise BladAkcji("blad-wykonania", str(blad)) from blad
            return self._odczyty.odczytaj(sasiad.serwer, "config-programy", None)

    def polityka(self, serwer: Any) -> dict[str, Any]:
        return polityka_serwera.odczytaj_polityke(self._ustawienia(), serwer)

    def podagenci(self) -> dict[str, Any]:
        return edytor_podagentow.odczytaj_podagentow(self._ustawienia())

    def zmienne_danaco(self) -> dict[str, Any]:
        return edytor_zmiennych.odczytaj(self._ustawienia())

    def odczyt_limitow(self) -> dict[str, Any]:
        """Limity ze schematu części A do formularza i wskaźników zużycia; brak schematu albo nieczytelny plik to opis błędu zamiast wyjątku (ekran Koszty działa dalej)."""
        try:
            return config_limits.odczytaj_limity(self._ustawienia())
        except BladAkcji as blad:
            return {"blad": blad.komunikat, "pola": [], "wartosci": {}}

    # --- edytor reguł hooków: odczyty stanu i reguł, sprawdzanie i próby przez program reguł hooków ---

    def hooki(self) -> dict[str, Any]:
        return config_hooks.read_hooks(self._ustawienia())

    def hooki_zasieg(self) -> dict[str, Any]:
        return config_hooks.scope(self._ustawienia())

    def hooki_dziennik(self, regula: str | None, od: str | None) -> dict[str, Any]:
        return config_hooks.journal(self._ustawienia(), regula, od)

    def hooki_zainstalowane(self) -> dict[str, Any]:
        """Hooki polityki i miejsc obu serwerów oraz wywołania z 24 godzin: na tym serwerze z transkryptów, na pozostałych odczytem zarządzania."""
        u = self._ustawienia()
        wynik = config_hooki_zainstalowane.zainstalowane(u)
        statystyki: dict[str, Any] = {}
        try:
            statystyki[u.serwer] = config_hooki_zainstalowane.statystyki(self._kontekst())
        except Exception as blad:  # noqa: BLE001 - brak statystyk nie może zablokować wykazu hooków
            statystyki[u.serwer] = {"blad": str(blad)[:300]}
        for sasiad in u.sasiedzi:
            if sasiad.ssh and not sasiad.wylaczony and sasiad.serwer not in statystyki:
                try:
                    statystyki[sasiad.serwer] = self._odczyty.odczytaj(sasiad.serwer, "config-hooki-statystyki", None)
                except (BladAkcji, BladZrodla) as blad:
                    statystyki[sasiad.serwer] = {"blad": str(blad)[:300]}
        return {**wynik, "statystyki": statystyki, "serwer": u.serwer}

    def hooki_powiadomienia(self, od: str | None) -> dict[str, Any]:
        return config_hooks.notifications(self._ustawienia(), od)

    def hooki_proba_24h_wynik(self, identyfikator: Any) -> dict[str, Any]:
        return config_hooks.trial_24h_result(self._kontekst(), self._ustawienia(), identyfikator)

    def hooki_walidacja(self, zadanie: dict[str, Any]) -> dict[str, Any]:
        return config_hooks.validate(self._kontekst(), self._ustawienia(), zadanie)

    def hooki_proba(self, zadanie: dict[str, Any]) -> dict[str, Any]:
        return config_hooks.trial(self._kontekst(), self._ustawienia(), zadanie)

    def hooki_proba_24h(self, zadanie: dict[str, Any]) -> dict[str, Any]:
        return config_hooks.trial_24h(self._kontekst(), self._ustawienia(), zadanie)

    def szablony(self) -> dict[str, Any]:
        return nowe_miejsce.lista_szablonow(self._ustawienia())

    def historia_zasobow(self, parametry: dict[str, Any]) -> dict[str, Any]:
        return potok.historia(self._ustawienia(), parametry)

    def zmiana_zasobu(self, commit: Any) -> dict[str, Any]:
        return potok.zmiana(self._ustawienia(), commit)

    def publikacja(self) -> dict[str, Any]:
        """Stan publikacji zmian na obu serwerach; serwer, który nie odpowiedział, jest w polu `niedostepne` z powodem."""
        wynik: dict[str, Any] = {}
        niedostepne: dict[str, str] = {}
        for serwer in self._serwery():
            try:
                wynik[serwer] = (potok.stan_publikacji(self._ustawienia()) if serwer == self._ustawienia().serwer
                                 else self._odczyty.odczytaj(serwer, "config-publikacja", None))
            except BladAkcji as blad:
                niedostepne[serwer] = blad.komunikat
        return {"serwery": wynik, "niedostepne": niedostepne}

    def podglad_zasobu(self, zadanie: dict[str, Any]) -> dict[str, Any]:
        u = self._ustawienia()
        if not u.serwer_wydaje_polecenia:
            raise BladAkcji("zrodlo-niedozwolone", f"Konfigurację zmienia się przez serwer {u.serwer_akcji}.")
        programy = None
        if zadanie.get("rodzaj") == "mcp" and isinstance(zadanie.get("programy"), dict):
            with contextlib.suppress(BladAkcji):
                programy = self.programy()
        return potok.przygotuj_propozycje(self._kontekst(), u, zadanie, programy)

    def wersje(self) -> dict[str, Any]:
        """Dane aktualizacji Code CLI wszystkich serwerów (z raportów serwerów)."""
        raport = self.raport()
        return {"wersje": raport["wersje"], "niedostepne": raport["niedostepne"]}


# Alias do fali 3: dawna nazwa klasy (importuje ją `usluga/kompozycja.py` i test API).
DanacoConfigUslugi = SerwisKonfiguracji
