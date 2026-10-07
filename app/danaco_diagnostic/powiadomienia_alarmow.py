"""Wiadomość e-mail do właściciela, gdy na którymś serwerze pojawi się alarm krytyczny albo serwer przestanie odpowiadać.

Działa na serwerze naprawczym, po każdym odświeżeniu strony (stan zbiorczy wszystkich serwerów). Alarm musi być
widoczny co najmniej `MIN_CZAS_TRWANIA_S` w kolejnych sprawdzeniach tej usługi, żeby chwilowe skoki i pierwsze minuty po
starcie (zanim usługa odpyta pozostałe serwery) nie dawały poczty; ten sam alarm przypomina się najwyżej raz na
`PRZYPOMNIENIE_S`. Nowe alarmy z jednego sprawdzenia idą jedną wiadomością. Serwery oznaczone jako wyłączone są
pomijane. Wysłane alarmy zapisuje plik obok profilu właściciela (0600), więc restart nie wysyła ich ponownie.
"""

import json
import os
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .dziennik import dziennik
from .kontekst import czas_lokalny
from .poczta import Poczta
from .uwierzytelnianie import BladAkcji
from .wiadomosci import zbuduj

MIN_CZAS_TRWANIA_S = 180
PRZYPOMNIENIE_S = 24 * 3600
ADRES_STRONY = "https://diagnostyka.danaco-group.pl"


class PowiadomieniaAlarmow:
    def __init__(self, plik: Path, poczta: Poczta, email: Callable[[], str | None], zegar: Callable[[], float] = time.time) -> None:
        self.plik = plik
        self.poczta = poczta
        self._email = email
        self._zegar = zegar
        self._widziane_od: dict[str, float] = {}
        self._zniknelo_od: dict[str, float] = {}

    def _wczytaj(self) -> dict[str, float]:
        try:
            dane = json.loads(self.plik.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return {k: float(v) for k, v in dane.items() if isinstance(k, str) and isinstance(v, (int, float))} if isinstance(dane, dict) else {}

    def _zapisz(self, wyslane: dict[str, float]) -> None:
        tymczasowy = self.plik.with_name(self.plik.name + ".nowy")
        deskryptor = os.open(tymczasowy, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(deskryptor, "w", encoding="utf-8") as plik:
            json.dump(wyslane, plik)
        os.replace(tymczasowy, self.plik)

    @staticmethod
    def _aktualne(zbiorczy: dict[str, Any]) -> dict[str, tuple[str, str, str | None]]:
        """Klucz alarmu → (serwer, tekst, rada) dla alarmów krytycznych i serwerów bez łączności."""
        wynik: dict[str, tuple[str, str, str | None]] = {}
        serwery = zbiorczy.get("serwery") if isinstance(zbiorczy.get("serwery"), dict) else {}
        for serwer, wpis in serwery.items():
            if not isinstance(wpis, dict) or wpis.get("wylaczony"):
                continue
            if wpis.get("osiagalny") is False:
                wynik[f"{serwer}|brak-lacznosci"] = (serwer, str(wpis.get("powod") or f"Serwer {serwer} nie odpowiada."), None)
                continue
            for alarm in wpis.get("alarmy") or []:
                if not isinstance(alarm, dict) or alarm.get("poziom") != "krytyczny":
                    continue
                wynik[f"{serwer}|{alarm.get('id')}"] = (serwer, str(alarm.get("tekst") or ""), alarm.get("rada"))
        return wynik

    def sprawdz(self, zbiorczy: dict[str, Any]) -> list[str]:
        """Wysyła wiadomość o nowych alarmach; zwraca klucze, o których powiadomiono (puste, gdy nic nie wysłano)."""
        teraz = self._zegar()
        wszystkie = self._aktualne(zbiorczy)
        self._widziane_od = {k: self._widziane_od.get(k, teraz) for k in wszystkie}
        aktualne = {k: v for k, v in wszystkie.items() if teraz - self._widziane_od[k] >= MIN_CZAS_TRWANIA_S}
        poprzednie = self._wczytaj()
        # Alarm, który minął, może wrócić z nową pocztą — ale dopiero gdy nie było go przez cały czas karencji w tej
        # usłudze. Po restarcie (zanim usługa odpyta pozostałe serwery) brak alarmu nie kasuje więc wpisu o wysłanej poczcie.
        self._zniknelo_od = {k: self._zniknelo_od.get(k, teraz) for k in poprzednie if k not in wszystkie}
        wyslane = {k: v for k, v in poprzednie.items() if k in wszystkie or teraz - self._zniknelo_od[k] < MIN_CZAS_TRWANIA_S}
        nowe = [k for k in aktualne if k not in wyslane or teraz - wyslane[k] >= PRZYPOMNIENIE_S]
        email = self._email()
        if nowe and email and self.poczta.dostepna:
            try:
                self.poczta.wyslij(email, self._wiadomosc([aktualne[k] for k in nowe], teraz))
            except BladAkcji as blad:
                dziennik.blad(f"zrodlo=powiadomienia-alarmow opis={blad.komunikat}")
                nowe = []
            for klucz in nowe:
                wyslane[klucz] = teraz
        else:
            nowe = []
        if wyslane != poprzednie:
            try:
                self._zapisz(wyslane)
            except OSError as blad:
                dziennik.blad_zrodla("powiadomienia-alarmow", blad)
        return nowe

    @staticmethod
    def _wiadomosc(alarmy: list[tuple[str, str, str | None]], teraz: float):
        serwery = sorted({s for s, _, _ in alarmy})
        if len(alarmy) == 1:
            serwer, tekst, _ = alarmy[0]
            temat = f"Alarm na serwerze {serwer}"
            tytul = f"Alarm krytyczny: {serwer}"
        else:
            temat = f"Alarmy krytyczne ({len(alarmy)}) na serwerach {', '.join(serwery)}"
            tytul = f"Alarmy krytyczne: {len(alarmy)}"
        akapity = []
        for serwer, tekst, rada in alarmy:
            akapity.append(f"{serwer}: {tekst}")
            if rada:
                akapity.append(f"Co zrobić: {rada}")
        kiedy = czas_lokalny(teraz, "%Y-%m-%d o %H:%M") or ""
        return zbuduj(temat, tytul, akapity, uwaga=f"Stan z {kiedy}. Szczegóły i naprawy: {ADRES_STRONY}")
