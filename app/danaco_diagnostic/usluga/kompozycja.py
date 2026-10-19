"""Kompozycja usługi: jedyne miejsce, które wie, jak powstają współpracownicy i co dostaje który z nich (projekt architektury, rozdz. B.1 reguła 2 i C.4).

Warstwy niższe nie importują wyższych, więc zależność „w górę” przechodzi tu przez wstrzyknięcie: zbieracze stanu dostają sekcje domen przez pola `Kontekst`
(`sekcja_stron`, `sekcja_konfiguracji_code_cli`), a rodzaj zasobu `dostepy` rejestruje się w potoku zapisu Danaco Config, zamiast być importowany
przez niego. Kolejność tworzenia jest kolejnością zależności: każdy współpracownik powstaje po tych, których potrzebuje."""

import threading
import weakref
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Any

from ..akcje import Akcje
from ..domeny.alarmy.powiadomienia import PowiadomieniaAlarmow
from ..domeny.asystent.usluga import Asystent
from ..domeny.dostepy import akcje as dostepy_akcje
from ..domeny.konfiguracja_code_cli.hooki import reguly as reguly_hookow
from ..domeny.konfiguracja_code_cli.serwis import SerwisKonfiguracji
from ..domeny.konfiguracja_code_cli.uruchomienia import raport as raport_konfiguracji
from ..domeny.konfiguracja_code_cli.zasoby import rejestr_rodzajow
from ..domeny.odwiedziny.usluga import Odwiedziny
from ..domeny.pliki.podglady_uprawnien import PodgladyUprawnien
from ..domeny.pliki.serwerow import PlikiSerwerow
from ..domeny.poczta.serwerow import PocztaSerwerow
from ..domeny.serwery.dodawanie_serwerow import DodawanieSerwerow
from ..domeny.serwery.sasiedzi import Sasiedzi
from ..domeny.strony.monitor import MonitorStron, SekcjeSasiadow
from ..domeny.terminal.terminal import Terminale
from ..domeny.wlasciciel.logowanie import Logowanie
from ..domeny.wlasciciel.powiadomienia_push import KluczeVapid, PowiadomieniaPush
from ..domeny.wlasciciel.profil import Profil
from ..domeny.wlasciciel.uwierzytelnianie import Uwierzytelnianie
from ..domeny.zarzadzanie.wyniki_maszyn import WynikiMaszyn
from ..domeny.zarzadzanie.zadania_szczegoly import ZadaniaSerwerow
from ..domeny.zlecenia import zlecenia
from ..domeny.zlecenia.nadzor import Nadzor
from ..interfejs.aplikacja import Aplikacja
from ..interfejs.strona import Strona
from ..odczyty_zarzadzania import OdczytySerwerow
from ..rdzen.dziennik import dziennik
from ..rdzen.kontekst import Kontekst
from ..ustawienia import Ustawienia
from ..wspolne.email_smtp import Poczta
from ..zbieracze.trend import Trend
from .probka import Probkowanie
from .ustawienia_zywe import UstawieniaZywe

NAZWA_PLIKU_SESJI = "sesje.json"


@dataclass(frozen=True)
class KontekstSkladania:
    """Co usługa daje kompozycji, zanim współpracownicy powstaną: wywołania zwrotne usługi, wspólne zdarzenie zatrzymania i pamięć między próbkami."""

    plik_ustawien: Path
    zdarzenie_stop: threading.Event
    zmien_ustawienia: Callable[[Ustawienia], None]
    sprawdz_katalog_terminala: Callable[[str, str, str], str]
    poprzednia: dict[str, Any]


@dataclass
class Wspolpracownicy:
    """Obiekty, z których usługa jest zbudowana; usługa wystawia je HTTP i testom jako swoje atrybuty."""

    uwierzytelnianie: Uwierzytelnianie
    plik_sesji: Path
    sasiedzi: Sasiedzi
    akcje: Akcje
    logowanie: Logowanie
    strona: Strona
    pliki: PlikiSerwerow
    odwiedziny: Odwiedziny
    asystent: Asystent
    podglady_uprawnien: PodgladyUprawnien
    terminale: Terminale
    poczta_serwerow: PocztaSerwerow
    zadania_serwerow: ZadaniaSerwerow
    odczyty: OdczytySerwerow
    wyniki_maszyn: WynikiMaszyn
    konfiguracja_code_cli: SerwisKonfiguracji
    aplikacja: Aplikacja
    push: PowiadomieniaPush
    powiadomienia_alarmow: PowiadomieniaAlarmow
    dodawanie: DodawanieSerwerow
    monitor_stron: MonitorStron
    nadzor_zlecen: Nadzor
    trend: Trend
    probkowanie: Probkowanie

    def kontekst_probki(self, ustawienia: Ustawienia, poprzednia: dict[str, Any], postep: Callable[[], None]) -> Kontekst:
        """Kontekst jednej próbki ze wstrzykniętymi sekcjami domen: zbieracze (warstwa 3) nie importują domen, tylko wołają to, co dostaną tutaj."""
        k = Kontekst(ustawienia, poprzednia)
        k.sasiedzi = self.sasiedzi.informacje()
        k.sekcja_stron = self.monitor_stron.sekcja
        # Pole `Kontekst.sekcja_konfiguracji_code_cli` dodaje pakiet rdzenia; do tego czasu to zwykły atrybut obiektu, który zbieracz czyta przez `getattr`.
        # Dostawca trzyma słabe odwołanie do kontekstu: mocne tworzyłoby cykl, który zwalnia się dopiero przy pełnym przebiegu odśmiecania, a kontekst z listą
        # procesów powstaje co próbkę. Dostawca działa tylko w czasie próbki, czyli gdy kontekst żyje.
        k.sekcja_konfiguracji_code_cli = partial(raport_konfiguracji.sekcja_stanu, weakref.proxy(k))
        k.postep = postep
        return k


def sekcje_stron_sasiadow(zywe: UstawieniaZywe, sasiedzi: Sasiedzi) -> SekcjeSasiadow:
    """Sekcja `strony` ostatniego znanego stanu każdego niewyłączonego sąsiada i czas jej pobrania."""
    wynik: SekcjeSasiadow = {}
    for sasiad in zywe.aktualne().sasiedzi:
        wpis = None if sasiad.wylaczony else sasiedzi.stan(sasiad.serwer)
        if wpis is not None and wpis.stan is not None:
            sekcja = wpis.stan.get("strony")
            wynik[sasiad.serwer] = (sekcja if isinstance(sekcja, dict) else None, wpis.pobrano_unix)
    return wynik


def sprzatnij_proby_hookow(zywe: UstawieniaZywe) -> int:
    """Usuwa pliki prób reguł hooków na zapisach rozmów starsze niż doba; woła to wątek okresowy usługi. Zwraca liczbę usuniętych plików."""
    ustawienia = zywe.aktualne()
    return reguly_hookow.sprzatnij_proby(Kontekst(ustawienia), ustawienia)


def konta_asystenta(asystent: Asystent) -> list[dict[str, Any]]:
    return asystent.widok_stanu()["konta"]


def email_wlasciciela(logowanie: Logowanie) -> str | None:
    return logowanie.profil.email


def zbuduj(kontekst: KontekstSkladania, zywe: UstawieniaZywe) -> Wspolpracownicy:
    """Tworzy współpracowników w kolejności zależności i podłącza ich do żywych ustawień oraz do próbkowania."""
    ustawienia = zywe.aktualne()
    # Moduł dostępów importuje potok zapisu Danaco Config, więc potok nie może importować jego: rodzaj zasobu rejestruje się tutaj, przed pierwszym żądaniem.
    rejestr_rodzajow.zarejestruj("dostepy", dostepy_akcje)
    probkowanie = Probkowanie(zywe, kontekst.poprzednia)
    trend = Trend(ustawienia.katalog_stanu)
    uwierzytelnianie = Uwierzytelnianie(ustawienia)
    plik_sesji = ustawienia.katalog_stanu / NAZWA_PLIKU_SESJI
    if (wczytane := uwierzytelnianie.wczytaj_sesje(plik_sesji)):
        dziennik.info(f"sesje logowania przeniesione po ponownym uruchomieniu: {wczytane}")
    sasiedzi = Sasiedzi(ustawienia, uwierzytelnianie, polaczenia_trwale=True)
    akcje = Akcje(ustawienia, uwierzytelnianie, sasiedzi, kontekst.poprzednia)
    akcje.po_zmianie = probkowanie.po_zmianie
    logowanie = Logowanie(ustawienia, uwierzytelnianie, Profil(ustawienia.profil, ustawienia.email_wlasciciela),
                          Poczta(ustawienia.poczta, logo=ustawienia.katalog_aplikacji / "szablon" / "zasoby" / "logo-jasny-motyw.png"))
    strona = Strona(ustawienia)
    pliki = PlikiSerwerow(zywe, sasiedzi)
    odwiedziny = Odwiedziny(zywe)
    asystent = Asystent(zywe, probkowanie.stan_zbiorczy_json)
    podglady_uprawnien = PodgladyUprawnien()
    terminale = Terminale(zywe, uwierzytelnianie, sprawdz_katalog=kontekst.sprawdz_katalog_terminala)
    poczta_serwerow = PocztaSerwerow(zywe, sasiedzi)
    zadania_serwerow = ZadaniaSerwerow(zywe)
    odczyty = OdczytySerwerow(zywe)
    wyniki_maszyn = WynikiMaszyn(zywe)
    konfiguracja_code_cli = SerwisKonfiguracji(zywe, odczyty, partial(konta_asystenta, asystent))
    aplikacja = Aplikacja(ustawienia.katalog_aplikacji)
    push = PowiadomieniaPush(logowanie.profil, KluczeVapid(ustawienia.profil.parent / "vapid.key"), partial(zywe.wartosc, "adres_publiczny"))
    powiadomienia_alarmow = PowiadomieniaAlarmow(ustawienia.profil.parent / "powiadomienia-alarmow.json", logowanie.poczta,
                                                 partial(email_wlasciciela, logowanie), push=push)
    dodawanie = DodawanieSerwerow(zywe, kontekst.zmien_ustawienia, kontekst.plik_ustawien, ustawienia.katalog_aplikacji / "danaco-diagnostic-zainstaluj",
                                  konto_ssh=partial(zywe.wartosc, "konto_dodawania_serwerow"))
    monitor_stron = MonitorStron(zywe, partial(sekcje_stron_sasiadow, zywe, sasiedzi), kontekst.zdarzenie_stop)
    # Nadzór zleceń to krok pętli okresowej (`Usluga.petle`), a nie własny wątek; obiekt pamięta odciski plików między obrotami.
    nadzor_zlecen = Nadzor(zlecenia.CACHE, ustawienia.katalog_danych)
    wspolpracownicy = Wspolpracownicy(
        uwierzytelnianie, plik_sesji, sasiedzi, akcje, logowanie, strona, pliki, odwiedziny, asystent, podglady_uprawnien, terminale, poczta_serwerow,
        zadania_serwerow, odczyty, wyniki_maszyn, konfiguracja_code_cli, aplikacja, push, powiadomienia_alarmow, dodawanie, monitor_stron, nadzor_zlecen,
        trend, probkowanie,
    )
    probkowanie.podlacz(wspolpracownicy)
    # Po podmianie ustawień sąsiedzi zestawiają połączenia od nowa, a obiekty z własnym polem `ustawienia` dostają nową wartość.
    zywe.obserwuj(sasiedzi.aktualizuj)
    zywe.przypisuj_do(akcje, logowanie, strona, uwierzytelnianie)
    return wspolpracownicy
