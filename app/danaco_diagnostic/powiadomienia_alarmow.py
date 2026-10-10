"""Powiadomienie właściciela (e-mail i push na telefon), gdy na którymś serwerze pojawi się alarm krytyczny albo serwer
przestanie odpowiadać.

Działa na serwerze naprawczym, po każdym odświeżeniu strony (stan zbiorczy wszystkich serwerów). Alarm musi być
widoczny co najmniej `MIN_CZAS_TRWANIA_S` w kolejnych sprawdzeniach tej usługi, żeby chwilowe skoki i pierwsze minuty po
starcie (zanim usługa odpyta pozostałe serwery) nie dawały powiadomień; ten sam alarm przypomina się najwyżej raz na
`PRZYPOMNIENIE_S`. Nowe alarmy z jednego sprawdzenia idą jedną wiadomością. Serwery oznaczone jako wyłączone są
pomijane. Każdy kanał (poczta, push) ma własny plik z wysłanymi alarmami obok profilu właściciela (0600), więc restart
nie wysyła ich ponownie, a awaria jednego kanału nie wstrzymuje drugiego. Push jest jedynym kanałem, który dociera,
gdy nie działa serwer z pocztą właściciela. Nowy rodzaj alarmu krytycznego trafia do obu kanałów przez `_aktualne`.

Alarmy stron i usług oraz kontroli strażników aplikacji źródło potwierdza samo kilkoma kolejnymi próbami, więc idą od razu,
bez `MIN_CZAS_TRWANIA_S`. Gdy taki alarm (albo brak łączności z serwerem) zniknie na cały czas karencji, właściciel dostaje
osobne powiadomienie „wraca do normy”. Alarm serwera, z którym nie ma łączności, nie jest wtedy uznawany za miniony.

Alarm wyciszony na czas (pole `wyciszony` w stanie serwera, patrz `wyciszenia_alarmow`) nie daje ani powiadomienia o awarii,
ani o powrocie do normy, ale nadal liczy się jako widoczny. Po końcu wyciszenia trwający alarm, o którym nie powiadomiono,
idzie od razu, a o którym powiadomiono przed wyciszeniem, wraca według zwykłego przypomnienia.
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
from .kontekst import czas_lokalny, unix_z_iso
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

# Obszary, w których awarię potwierdza już źródło alarmu (kolejne nieudane próby), i obszary z powiadomieniem o powrocie.
OBSZARY_POTWIERDZONE = ("strony", "kontrola")
OBSZARY_Z_POWROTEM = ("strony", "kontrola", BRAK_LACZNOSCI)
PREFIKS_ZBIORCZEGO_STRON = "strony:serwer-"

Alarm = tuple[str, str, str, str | None]


def _obszar(klucz: str) -> str:
    """Obszar alarmu z klucza `serwer|obszar:klucz:poziom` (dla braku łączności: `brak-lacznosci`)."""
    _, _, alarm = klucz.partition("|")
    return alarm if alarm == BRAK_LACZNOSCI else alarm.split(":", 1)[0]


def _serwer(klucz: str) -> str:
    return klucz.partition("|")[0]


def _wczytaj_slownik(plik: Path) -> dict[str, float]:
    try:
        dane = json.loads(plik.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {k: float(v) for k, v in dane.items() if isinstance(k, str) and isinstance(v, (int, float))} if isinstance(dane, dict) else {}


def _zapisz_slownik(plik: Path, dane: dict[str, float]) -> None:
    tymczasowy = plik.with_name(plik.name + ".nowy")
    deskryptor = os.open(tymczasowy, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(deskryptor, "w", encoding="utf-8") as cel:
        json.dump(dane, cel)
    os.replace(tymczasowy, plik)


class _Kanal:
    """Jeden sposób powiadamiania z własnym stanem wysłanych alarmów (plik JSON 0600) i karencją zniknięcia alarmu."""

    def __init__(self, plik: Path, dostepny: Callable[[], bool], wyslij: Callable[[list[Alarm], float], None],
                 wyslij_powrot: Callable[[list[tuple[str, str, str]], float], None]) -> None:
        self.plik = plik
        self.dostepny = dostepny
        self.wyslij = wyslij
        self.wyslij_powrot = wyslij_powrot
        self.zniknelo_od: dict[str, float] = {}

    def wczytaj(self) -> dict[str, float]:
        return _wczytaj_slownik(self.plik)

    def zapisz(self, wyslane: dict[str, float]) -> None:
        _zapisz_slownik(self.plik, wyslane)


class PowiadomieniaAlarmow:
    def __init__(self, plik: Path, poczta: Poczta, email: Callable[[], str | None], zegar: Callable[[], float] = time.time, *,
                 push: PowiadomieniaPush | None = None, plik_push: Path | None = None) -> None:
        self.plik = plik
        self.poczta = poczta
        self._email = email
        self._zegar = zegar
        self._widziane_od: dict[str, float] = {}
        self._teksty: dict[str, tuple[str, str]] = {}
        # Wyciszenia pamiętane w pliku: alarm, który zniknął w czasie wyciszenia, nie jest już widoczny w stanie, więc po restarcie
        # usługi tylko ten plik odróżnia go od alarmu, który naprawdę minął i zasługuje na powiadomienie o powrocie.
        self._plik_wyciszen = plik.with_name(plik.stem + "-wyciszone" + plik.suffix)
        self._wyciszone_do: dict[str, float] = _wczytaj_slownik(self._plik_wyciszen)
        self._kanaly = [_Kanal(plik, lambda: bool(self._email()) and self.poczta.dostepna, self._wyslij_poczte, self._wyslij_powrot_poczta)]
        if push is not None:
            self.push = push
            self._kanaly.append(_Kanal(plik_push or plik.with_name(plik.stem + "-push" + plik.suffix),
                                       lambda: push.dostepne and bool(push.profil.subskrypcje()), self._wyslij_push, self._wyslij_powrot_push))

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

    @staticmethod
    def _wyciszone(zbiorczy: dict[str, Any]) -> dict[str, float]:
        """Klucz alarmu krytycznego → chwila końca jego wyciszenia (sekundy od 1970)."""
        wynik: dict[str, float] = {}
        serwery = zbiorczy.get("serwery") if isinstance(zbiorczy.get("serwery"), dict) else {}
        for serwer, wpis in serwery.items():
            if not isinstance(wpis, dict) or wpis.get("wylaczony") or wpis.get("osiagalny") is False:
                continue
            for alarm in wpis.get("alarmy") or []:
                wyciszenie = alarm.get("wyciszony") if isinstance(alarm, dict) and alarm.get("poziom") == "krytyczny" else None
                do = unix_z_iso(wyciszenie.get("do")) if isinstance(wyciszenie, dict) else None
                if do is not None:
                    wynik[f"{serwer}|{alarm.get('id')}"] = do
        return wynik

    def sprawdz(self, zbiorczy: dict[str, Any]) -> list[str]:
        """Wysyła powiadomienia o nowych alarmach; zwraca klucze, o których powiadomiono jakimkolwiek kanałem."""
        teraz = self._zegar()
        wszystkie = self._aktualne(zbiorczy)
        self._widziane_od = {k: self._widziane_od.get(k, teraz) for k in wszystkie}
        self._teksty.update({k: (v[0], v[1]) for k, v in wszystkie.items()})
        wyciszone = self._wyciszone(zbiorczy)
        poprzednie_wyciszone = self._wyciszone_do
        self._wyciszone_do = {k: do for k, do in {**self._wyciszone_do, **wyciszone}.items() if do > teraz and (k in wyciszone or k not in wszystkie)}
        if self._wyciszone_do != poprzednie_wyciszone:
            try:
                _zapisz_slownik(self._plik_wyciszen, self._wyciszone_do)
            except OSError as blad:
                dziennik.blad_zrodla("powiadomienia-alarmow", blad)
        aktualne = {k: v for k, v in wszystkie.items()
                    if k not in self._wyciszone_do and (_obszar(k) in OBSZARY_POTWIERDZONE or teraz - self._widziane_od[k] >= MIN_CZAS_TRWANIA_S)}
        zawieszone = self._bez_rozstrzygniecia(zbiorczy, wszystkie)
        powiadomione: list[str] = []
        for kanal in self._kanaly:
            powiadomione += [k for k in self._rozeslij(kanal, wszystkie, aktualne, teraz, zawieszone, self._teksty, self._wyciszone_do) if k not in powiadomione]
        self._teksty = {k: v for k, v in self._teksty.items() if k in wszystkie or any(k in kanal.zniknelo_od for kanal in self._kanaly)}
        return powiadomione

    @staticmethod
    def _bez_rozstrzygniecia(zbiorczy: dict[str, Any], wszystkie: dict[str, tuple[str, str, str | None]]) -> Callable[[str], bool]:
        """Czy brak alarmu nic nie mówi: serwer bez łączności (jego alarmów po prostu nie widać), alarmy stron zastąpione
        alarmem zbiorczym tego samego serwera sprawdzającego albo kontrole strażnika, którego wynik jest nieświeży lub nieczytelny."""
        serwery = zbiorczy.get("serwery") if isinstance(zbiorczy.get("serwery"), dict) else {}
        nieosiagalne = {s for s, w in serwery.items() if not isinstance(w, dict) or w.get("osiagalny") is False}
        ze_zbiorczym = {_serwer(k) for k in wszystkie if k.partition("|")[2].startswith(PREFIKS_ZBIORCZEGO_STRON)}
        bez_wyniku = {(_serwer(k), czesci[1]) for k in wszystkie if _obszar(k) == "kontrola"
                      and len(czesci := k.partition("|")[2].split(":")) >= 3 and czesci[2] in ("brak-wyniku", "plik")}

        def zawieszony(klucz: str) -> bool:
            obszar, czesci = _obszar(klucz), klucz.partition("|")[2].split(":")
            if obszar != BRAK_LACZNOSCI and _serwer(klucz) in nieosiagalne:
                return True
            if obszar == "strony":
                return _serwer(klucz) in ze_zbiorczym
            return obszar == "kontrola" and len(czesci) >= 2 and (_serwer(klucz), czesci[1]) in bez_wyniku

        return zawieszony

    @staticmethod
    def _rozeslij(kanal: _Kanal, wszystkie: dict[str, tuple[str, str, str | None]], aktualne: dict[str, tuple[str, str, str | None]],
                  teraz: float, zawieszone: Callable[[str], bool] = lambda _k: False,
                  teksty: dict[str, tuple[str, str]] | None = None, wyciszone: dict[str, float] | None = None) -> list[str]:
        poprzednie = kanal.wczytaj()
        # Alarm, który minął, może wrócić z nowym powiadomieniem — ale dopiero gdy nie było go przez cały czas karencji w tej
        # usłudze. Po restarcie (zanim usługa odpyta pozostałe serwery) brak alarmu nie kasuje więc wpisu o wysłanym powiadomieniu.
        kanal.zniknelo_od = {k: kanal.zniknelo_od.get(k, teraz) for k in poprzednie if k not in wszystkie}
        wyslane = {k: v for k, v in poprzednie.items()
                   if k in wszystkie or zawieszone(k) or teraz - kanal.zniknelo_od[k] < MIN_CZAS_TRWANIA_S}
        minione = sorted(k for k in poprzednie if k not in wyslane and _obszar(k) in OBSZARY_Z_POWROTEM and k not in (wyciszone or {}))
        if minione and kanal.dostepny():
            opisy = [(k, *(teksty or {}).get(k, (_serwer(k), f"Alarm {k.partition('|')[2]}."))) for k in minione]
            try:
                kanal.wyslij_powrot(opisy, teraz)
            except BladAkcji as blad:
                dziennik.blad(f"zrodlo=powiadomienia-alarmow opis=powrót do normy: {blad.komunikat}")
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

    def _wyslij_powrot_poczta(self, minione: list[tuple[str, str, str]], teraz: float) -> None:
        serwery = sorted({serwer for _, serwer, _ in minione})
        kiedy = czas_lokalny(teraz, "%Y-%m-%d o %H:%M") or ""
        akapity = [f"{serwer}: minął alarm — {tekst}" for _, serwer, tekst in minione]
        self.poczta.wyslij(self._email(), zbuduj(f"Wróciło do normy na serwerze {', '.join(serwery)}", "Wraca do normy", akapity,
                                                 uwaga=f"Stan z {kiedy}. Szczegóły: {ADRES_STRONY}"))

    def _wyslij_powrot_push(self, minione: list[tuple[str, str, str]], _teraz: float) -> None:
        wynik = self.push.wyslij(self._tresc_powrotu(minione), ttl_s=CZAS_ZYCIA_PUSH_S)
        if wynik["wyslano"] == 0 and wynik["bledy"]:
            raise BladAkcji("push-niedostepny", "Żadne urządzenie nie przyjęło powiadomienia push.")

    @staticmethod
    def _tresc_powrotu(minione: list[tuple[str, str, str]]) -> dict[str, str]:
        """Powiadomienie o powrocie do normy; ma inny znacznik niż alarm, więc nie zastępuje go na telefonie po cichu."""
        serwery = sorted({serwer for _, serwer, _ in minione})
        tytul = f"Wraca do normy: {serwery[0]}" if len(serwery) == 1 else f"Wraca do normy: {len(minione)} alarmy"
        tresc = "\n".join(f"Minął alarm: {tekst}" if len(serwery) == 1 else f"{serwer}: minął alarm — {tekst}" for _, serwer, tekst in minione)
        if len(tresc) > MAKS_TRESC_PUSH:
            tresc = tresc[:MAKS_TRESC_PUSH - 1].rstrip() + "…"
        adres = f"/#/serwer/{quote(serwery[0], safe='')}" if len(serwery) == 1 else "/#/"
        znacznik = hashlib.sha256("\n".join(sorted(k for k, _, _ in minione)).encode("utf-8")).hexdigest()[:12]
        return {"tytul": tytul, "tresc": tresc, "adres": adres, "tag": "norma-" + znacznik}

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
