"""Powiadomienie właściciela (e-mail i push na telefon), gdy na którymś serwerze pojawi się alarm krytyczny albo serwer
przestanie odpowiadać.

Działa na serwerze naprawczym, po każdym odświeżeniu strony (stan zbiorczy wszystkich serwerów). Alarm musi być
widoczny co najmniej `MIN_CZAS_TRWANIA_S` w kolejnych sprawdzeniach tej usługi, żeby chwilowe skoki i pierwsze minuty po
starcie (zanim usługa odpyta pozostałe serwery) nie dawały powiadomień; ten sam alarm przypomina się najwyżej raz na
`PRZYPOMNIENIE_S`. Nowe alarmy z jednego sprawdzenia idą jedną wiadomością. Serwery oznaczone jako wyłączone są
pomijane. Każdy kanał (poczta, push) ma własny plik z wysłanymi alarmami obok profilu właściciela (0600), więc restart
nie wysyła ich ponownie, a awaria jednego kanału nie wstrzymuje drugiego. Push jest jedynym kanałem, który dociera,
gdy nie działa serwer z pocztą właściciela. Nowy rodzaj alarmu krytycznego trafia do obu kanałów przez `_aktualne`.
"""

import hashlib
import json
import os
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import quote

from .dziennik import dziennik
from .kontekst import czas_lokalny
from .poczta import Poczta
from .powiadomienia_push import PowiadomieniaPush
from .uwierzytelnianie import BladAkcji
from .wiadomosci import zbuduj

MIN_CZAS_TRWANIA_S = 180
PRZYPOMNIENIE_S = 24 * 3600
ADRES_STRONY = "https://diagnostyka.danaco-group.pl"
OBSZAR_ALARMOW = "alarmy"
BRAK_LACZNOSCI = "brak-lacznosci"
MAKS_TRESC_PUSH = 240
CZAS_ZYCIA_PUSH_S = 12 * 3600

Alarm = tuple[str, str, str, str | None]


class _Kanal:
    """Jeden sposób powiadamiania z własnym stanem wysłanych alarmów (plik JSON 0600) i karencją zniknięcia alarmu."""

    def __init__(self, plik: Path, dostepny: Callable[[], bool], wyslij: Callable[[list[Alarm], float], None]) -> None:
        self.plik = plik
        self.dostepny = dostepny
        self.wyslij = wyslij
        self.zniknelo_od: dict[str, float] = {}

    def wczytaj(self) -> dict[str, float]:
        try:
            dane = json.loads(self.plik.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return {k: float(v) for k, v in dane.items() if isinstance(k, str) and isinstance(v, (int, float))} if isinstance(dane, dict) else {}

    def zapisz(self, wyslane: dict[str, float]) -> None:
        tymczasowy = self.plik.with_name(self.plik.name + ".nowy")
        deskryptor = os.open(tymczasowy, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(deskryptor, "w", encoding="utf-8") as plik:
            json.dump(wyslane, plik)
        os.replace(tymczasowy, self.plik)


class PowiadomieniaAlarmow:
    def __init__(self, plik: Path, poczta: Poczta, email: Callable[[], str | None], zegar: Callable[[], float] = time.time, *,
                 push: PowiadomieniaPush | None = None, plik_push: Path | None = None) -> None:
        self.plik = plik
        self.poczta = poczta
        self._email = email
        self._zegar = zegar
        self._widziane_od: dict[str, float] = {}
        self._kanaly = [_Kanal(plik, lambda: bool(self._email()) and self.poczta.dostepna, self._wyslij_poczte)]
        if push is not None:
            self.push = push
            self._kanaly.append(_Kanal(plik_push or plik.with_name(plik.stem + "-push" + plik.suffix),
                                       lambda: push.dostepne and bool(push.profil.subskrypcje()), self._wyslij_push))

    @staticmethod
    def _aktualne(zbiorczy: dict[str, Any]) -> dict[str, tuple[str, str, str | None]]:
        """Klucz alarmu → (serwer, tekst, rada) dla alarmów krytycznych i serwerów bez łączności."""
        wynik: dict[str, tuple[str, str, str | None]] = {}
        serwery = zbiorczy.get("serwery") if isinstance(zbiorczy.get("serwery"), dict) else {}
        for serwer, wpis in serwery.items():
            if not isinstance(wpis, dict) or wpis.get("wylaczony"):
                continue
            if wpis.get("osiagalny") is False:
                wynik[f"{serwer}|{BRAK_LACZNOSCI}"] = (serwer, str(wpis.get("powod") or f"Serwer {serwer} nie odpowiada."), None)
                continue
            for alarm in wpis.get("alarmy") or []:
                if not isinstance(alarm, dict) or alarm.get("poziom") != "krytyczny":
                    continue
                wynik[f"{serwer}|{alarm.get('id')}"] = (serwer, str(alarm.get("tekst") or ""), alarm.get("rada"))
        return wynik

    def sprawdz(self, zbiorczy: dict[str, Any]) -> list[str]:
        """Wysyła powiadomienia o nowych alarmach; zwraca klucze, o których powiadomiono jakimkolwiek kanałem."""
        teraz = self._zegar()
        wszystkie = self._aktualne(zbiorczy)
        self._widziane_od = {k: self._widziane_od.get(k, teraz) for k in wszystkie}
        aktualne = {k: v for k, v in wszystkie.items() if teraz - self._widziane_od[k] >= MIN_CZAS_TRWANIA_S}
        powiadomione: list[str] = []
        for kanal in self._kanaly:
            powiadomione += [k for k in self._rozeslij(kanal, wszystkie, aktualne, teraz) if k not in powiadomione]
        return powiadomione

    @staticmethod
    def _rozeslij(kanal: _Kanal, wszystkie: dict[str, tuple[str, str, str | None]], aktualne: dict[str, tuple[str, str, str | None]],
                  teraz: float) -> list[str]:
        poprzednie = kanal.wczytaj()
        # Alarm, który minął, może wrócić z nowym powiadomieniem — ale dopiero gdy nie było go przez cały czas karencji w tej
        # usłudze. Po restarcie (zanim usługa odpyta pozostałe serwery) brak alarmu nie kasuje więc wpisu o wysłanym powiadomieniu.
        kanal.zniknelo_od = {k: kanal.zniknelo_od.get(k, teraz) for k in poprzednie if k not in wszystkie}
        wyslane = {k: v for k, v in poprzednie.items() if k in wszystkie or teraz - kanal.zniknelo_od[k] < MIN_CZAS_TRWANIA_S}
        nowe = [k for k in aktualne if k not in wyslane or teraz - wyslane[k] >= PRZYPOMNIENIE_S]
        if nowe and kanal.dostepny():
            try:
                kanal.wyslij([(k, *aktualne[k]) for k in nowe], teraz)
            except BladAkcji as blad:
                dziennik.blad(f"zrodlo=powiadomienia-alarmow opis={blad.komunikat}")
                nowe = []
            for klucz in nowe:
                wyslane[klucz] = teraz
        else:
            nowe = []
        if wyslane != poprzednie:
            try:
                kanal.zapisz(wyslane)
            except OSError as blad:
                dziennik.blad_zrodla("powiadomienia-alarmow", blad)
        return nowe

    def _wyslij_poczte(self, alarmy: list[Alarm], teraz: float) -> None:
        self.poczta.wyslij(self._email(), self._wiadomosc([(serwer, tekst, rada) for _, serwer, tekst, rada in alarmy], teraz))

    def _wyslij_push(self, alarmy: list[Alarm], _teraz: float) -> None:
        wynik = self.push.wyslij(self._tresc_push(alarmy), ttl_s=CZAS_ZYCIA_PUSH_S)
        if wynik["wyslano"] == 0 and wynik["bledy"]:
            raise BladAkcji("push-niedostepny", "Żadne urządzenie nie przyjęło powiadomienia push.")

    @staticmethod
    def _tresc_push(alarmy: list[Alarm]) -> dict[str, str]:
        """Krótka treść dla telefonu: serwer i co się stało; dotknięcie otwiera alarm (jeden) albo serwer lub pulpit."""
        klucze = sorted(klucz for klucz, _, _, _ in alarmy)
        serwery = sorted({serwer for _, serwer, _, _ in alarmy})
        if len(alarmy) == 1:
            klucz, serwer, tekst, _ = alarmy[0]
            _, _, alarm = klucz.partition("|")
            adres = f"/#/serwer/{quote(serwer, safe='')}" + ("" if alarm == BRAK_LACZNOSCI else f"/{OBSZAR_ALARMOW}/{quote(alarm, safe='')}")
            tytul, tresc = f"Alarm krytyczny: {serwer}", tekst
        else:
            adres = f"/#/serwer/{quote(serwery[0], safe='')}" if len(serwery) == 1 else "/#/"
            tytul = f"Alarmy krytyczne: {len(alarmy)}"
            tresc = "\n".join(f"{serwer}: {tekst}" for _, serwer, tekst, _ in alarmy)
        if len(tresc) > MAKS_TRESC_PUSH:
            tresc = tresc[:MAKS_TRESC_PUSH - 1].rstrip() + "…"
        return {"tytul": tytul, "tresc": tresc, "adres": adres, "tag": "alarm-" + hashlib.sha256("\n".join(klucze).encode("utf-8")).hexdigest()[:12]}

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
