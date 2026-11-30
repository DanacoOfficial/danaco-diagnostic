# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Strona „Sprzedaż”: odczyt sprzedaży ze Stripe (konto wspólne dla e-kancelaria.app, Danaco Lex i Danaco Nexus), kursy NBP, pamięć podręczna z czasem odczytu i zapytania obu serwerów.

Wzorzec dwuserwerowy jak w odwiedzinach: klucz Stripe leży tylko na serwerze `sales.server` (domyślnie danaco-nexus), więc zapytania Stripe wykonuje instancja na nim
(`lokalnie`), a instancja na drugim serwerze pyta ją przez SSH poleceniem `sudo danaco-diagnostic sales <zestawienie> -` (parametry JSON w pierwszym wierszu
standardowego wejścia) i nie trzyma żadnego sekretu. Brak odpowiedzi serwera Stripe nie psuje strony: pokazuje ostatni odczyt z pamięci z oznaczeniem „stale”.

Tylko odczyt: żadna ścieżka tego modułu nie wysyła do Stripe niczego poza GET, a wartości kluczy nie opuszczają `sales_stripe`.
"""

import json
import shlex
import subprocess
import threading
import time
import urllib.parse
from collections.abc import Callable
from datetime import datetime
from typing import Any

from . import sales_model as model
from .log import dziennik
from .context import SRODOWISKO_POLECEN
from .sales_cache import SalesCache
from .sales_nbp import KursyNBP, TransportNBP
from .sales_stripe import BladStripe, KlientStripe, Transport, _wyslij_get, pobierz_dane, wczytaj_klucz
from .neighbors import ssh_do
from .settings import Ustawienia
from .authentication import BladAkcji

NAKLADKA = "/usr/local/sbin/danaco-diagnostic"
LIMIT_ZDALNY_S = 90
WAZNOSC_PODRECZNA_S = 10.0
MAKS_PODRECZNYCH = 48
WAZNOSC_ZAPASOWA_S = 24 * 3600
MIN_ODSTEP_WYMUSZEN_S = 20.0
NAZWY_ZAPYTAN = ("overview", "transactions", "subscriptions", "sources", "conversion")
ZAPYTANIA_STRIPE = ("overview", "transactions", "subscriptions", "state")
SCIEZKA_WORKERA = "/internal/statystyki"
KODY_KLUCZA = ("stripe-no-key", "stripe-full-key", "stripe-bad-key")
KODY_ZRODLA = {*KODY_KLUCZA, "stripe-denied", "stripe-unreachable", "stripe-error", "stripe-rate-limit", "sales-disabled", "visits-unavailable"}
PROG_ODWIEDZIN_NA_KONWERSJE = 30

DECYZJE_STRIPE = (
    "Konto usługi diagnostyki na serwerze danaco-nexus musi móc odczytać plik z kluczem Stripe (domyślnie sekrety Nexus Home, stripe-key); dostęp nadaje się przez danaco-config. "
    "Klucz jest pełny (decyzja Danaco Official: klucza ograniczonego nie da się utworzyć), a odczyt chroni kontrola żądania w kodzie: tylko GET i lista ścieżek.",
)


def sprawdz_zadanie_workera(metoda: str, adres: str) -> None:
    """Kontrola żądań do Workera e-kancelaria.app: wyłącznie `GET <adres Workera>/internal/statystyki` bez zapytania, po https (http tylko dla pętli zwrotnej); inaczej `BladStripe`."""
    if metoda != "GET":
        raise BladStripe("stripe-forbidden", "Kontrola żądania do Workera: dozwolona jest wyłącznie metoda GET.")
    czesci = urllib.parse.urlsplit(adres)
    lokalny = czesci.hostname in ("127.0.0.1", "localhost", "::1")
    if czesci.scheme not in ("https", "http") or (czesci.scheme == "http" and not lokalny) or czesci.path != SCIEZKA_WORKERA or czesci.query or czesci.fragment or czesci.username or czesci.password:
        raise BladStripe("stripe-forbidden", "Kontrola żądania do Workera: dozwolone jest wyłącznie GET /internal/statystyki.")


def _kwota_zero(w: dict[str, Any], pole: str) -> int:
    wartosc = w.get(pole)
    return int(wartosc) if isinstance(wartosc, (int, float)) and not isinstance(wartosc, bool) else 0


def ocena_swiezosci(pobrano: float | None, teraz: float, waznosc_s: int, z_pamieci: bool = False) -> dict[str, Any]:
    """Świeżość odczytu: „current” do upływu ważności pamięci podręcznej, potem „stale”; strona liczy z `pobrano` swój wskaźnik."""
    wiek = None if pobrano is None else max(0.0, teraz - pobrano)
    stan = "none" if wiek is None else ("current" if wiek <= waznosc_s else "stale")
    return {"pobrano": pobrano, "wiek_s": None if wiek is None else int(wiek), "waznosc_s": waznosc_s, "stan": stan, "z_pamieci": z_pamieci}


def transport_workera(adres: str, naglowki: dict[str, str], limit_s: float) -> tuple[int, bytes]:
    """Transport żądań do Workera: kontrola żądania przed wysłaniem, potem ten sam GET przez `transport_http`-podobną ścieżkę (bez przekierowań poza kontrolę żądania)."""
    sprawdz_zadanie_workera("GET", adres)
    return _wyslij_get(adres, naglowki, limit_s)


class Sales:
    def __init__(
        self, ustawienia: Callable[[], Ustawienia], odwiedziny: Callable[[str, dict[str, Any]], dict[str, Any]] | None = None, zegar: Callable[[], float] = time.time,
        transport_stripe: Transport | None = None, transport_nbp: TransportNBP | None = None, transport_ekancelarii: Transport | None = None,
    ) -> None:
        self._ustawienia = ustawienia
        self._odwiedziny = odwiedziny
        self._zegar = zegar
        self._transport_stripe = transport_stripe
        self._transport_nbp = transport_nbp
        self._transport_ekancelarii = transport_ekancelarii or transport_workera
        self._pamiec: SalesCache | None = None
        self._blokada = threading.Lock()
        self._blokada_odczytu = threading.Lock()
        self._podreczne: dict[str, tuple[float, dict[str, Any]]] = {}
        self._ostatnie_udane: dict[str, tuple[float, dict[str, Any]]] = {}
        self._ostatnie_wymuszenie = 0.0
        # Program wykonujący zapytania na serwerze Stripe; staging podstawia tu testowaną wersję zamiast zainstalowanej.
        self.program_zdalny: list[str] = [NAKLADKA]

    # --- pamięć i odczyt ze Stripe (serwer z kluczem) -------------------------------------------------

    def _sales_cache(self) -> SalesCache:
        with self._blokada:
            if self._pamiec is None:
                self._pamiec = SalesCache(self._ustawienia().sales_dir, self._zegar)
            return self._pamiec

    def _opis_platform(self) -> tuple[tuple[model.Platforma, ...], dict[str, str]]:
        platformy = self._ustawienia().sales.platforms
        nazwy = {p.id: p.nazwa for p in platformy}
        nazwy[model.PLATFORMA_INNA[0]] = model.PLATFORMA_INNA[1]
        return platformy, nazwy

    def _odswiez(self, stara: dict[str, Any] | None) -> dict[str, Any]:
        """Pobiera dane ze Stripe i kursy NBP, zapisuje je w pamięci i zwraca nowy wpis; błędy Stripe wychodzą jako `BladStripe`."""
        ust = self._ustawienia().sales
        klucz = wczytaj_klucz(ust.stripe.key_file, ust.stripe.allow_full_key)
        klient = KlientStripe(klucz, self._transport_stripe, ust.stripe.api_version)
        teraz = self._zegar()
        od = int(teraz) - ust.history_days * 86400
        odczyt = pobierz_dane(klient, od)
        zbior = model.normalizuj_odczyt(odczyt, ust.platforms)
        kursy = KursyNBP(self._transport_nbp, (stara or {}).get("kursy"))
        waluty = {o["waluta"] for o in zbior["oplaty"]} | {z["waluta"] for z in zbior["zwroty"]} | {s["waluta"] for s in zbior["subskrypcje"]}
        kursy.przygotuj(waluty, model.dzien_lokalny(od), model.dzien_lokalny(teraz))
        zbior["ostrzezenia_nbp"] = list(kursy.bledy)
        dziennik.info(f"sales: odczyt Stripe ({klucz.tryb}), opłat {len(zbior['oplaty'])}, zwrotów {len(zbior['zwroty'])}, subskrypcji {len(zbior['subskrypcje'])}, zapytań {klient.liczba_zapytan}")
        return self._sales_cache().zapisz(zbior, klucz.tryb, kursy.do_zapisu(), od)

    def _wpis(self, wymus: bool) -> tuple[dict[str, Any], str | None]:
        """Ostatni odczyt: z pamięci, jeśli jest ważny; inaczej nowy. Gdy Stripe nie odpowiada, a pamięć coś ma, wraca stary odczyt z komunikatem błędu."""
        ust = self._ustawienia().sales
        pamiec = self._sales_cache()
        teraz = self._zegar()
        wpis = pamiec.odczytaj()
        if wpis is not None and teraz - wpis["pobrano"] <= ust.ttl_s and not (wymus and teraz - wpis["pobrano"] > MIN_ODSTEP_WYMUSZEN_S):
            return wpis, None
        with self._blokada_odczytu:
            wpis = pamiec.odczytaj()
            teraz = self._zegar()
            if wpis is not None and teraz - wpis["pobrano"] <= (MIN_ODSTEP_WYMUSZEN_S if wymus else ust.ttl_s):
                return wpis, None
            try:
                return self._odswiez(wpis), None
            except BladStripe as blad:
                if wpis is None or blad.kod in KODY_KLUCZA:
                    raise
                dziennik.ostrzezenie(f"sales: odczyt Stripe nie powiódł się ({blad.kod}); pokazuję ostatni odczyt z pamięci")
                return wpis, blad.komunikat

    def _meta(self, wpis: dict[str, Any], blad: str | None) -> dict[str, Any]:
        ust = self._ustawienia()
        dane = wpis["dane"]
        ostrzezenia = [str(x) for x in dane.get("bledy", [])] + [str(x) for x in dane.get("ostrzezenia_nbp", [])]
        obciete = [nazwa for nazwa, ucieto in dane.get("obciete", {}).items() if ucieto]
        if obciete:
            ostrzezenia.append("Lista z Stripe została obcięta (" + ", ".join(sorted(obciete)) + "); najstarsze pozycje mogą brakować.")
        return {
            "serwer": ust.serwer, "tryb": model.tryb_zbioru(dane, wpis.get("tryb", "live")), "waluta": "PLN", "okno_dni": ust.sales.history_days,
            "swiezosc": ocena_swiezosci(wpis["pobrano"], self._zegar(), ust.sales.ttl_s), "blad_odswiezenia": blad, "ostrzezenia": ostrzezenia,
        }

    def _przeliczony(self, wpis: dict[str, Any]) -> dict[str, Any]:
        kursy = KursyNBP(self._transport_nbp, wpis.get("kursy"))
        return model.przelicz(wpis["dane"], kursy, self._zegar())

    # --- zestawienia lokalne (serwer z kluczem) -------------------------------------------------------

    def lokalnie(self, nazwa: str, parametry: dict[str, Any]) -> dict[str, Any]:
        """Zestawienie z danych Stripe tego serwera; to samo wykonuje polecenie `danaco-diagnostic sales` na zdalnym serwerze."""
        ust = self._ustawienia().sales
        if not ust.enabled:
            raise BladAkcji("sales-disabled", "Strona „Sprzedaż” jest wyłączona w ustawieniach tego serwera.")
        if nazwa == "state":
            return self._stan_stripe()
        if nazwa == "ekancelaria":
            return {"ok": True, **self._ekancelaria_lokalnie()}
        if nazwa not in (*ZAPYTANIA_STRIPE, "ekancelaria"):
            raise BladAkcji("nie-ma", "Nie ma takiego zestawienia.")
        wymus = str(parametry.get("wymus") or "") == "1"
        try:
            wpis, blad_odswiezenia = self._wpis(wymus)
        except BladStripe as blad:
            raise BladAkcji(blad.kod, blad.komunikat) from blad
        _, nazwy = self._opis_platform()
        przeliczony = self._przeliczony(wpis)
        teraz = self._zegar()
        meta = self._meta(wpis, blad_odswiezenia)
        okres = str(parametry.get("okres") or "30")
        if nazwa == "overview":
            if okres not in model.OKRESY:
                raise BladAkcji("dane-niepoprawne", "Nieznany okres.")
            return {"ok": True, **model.przeglad(przeliczony, teraz, okres, nazwy), **meta}
        if nazwa == "subscriptions":
            if okres not in model.OKRESY:
                raise BladAkcji("dane-niepoprawne", "Nieznany okres.")
            return {"ok": True, "okres": okres, "zdarzenia": model.zdarzenia_subskrypcji(przeliczony, teraz, okres, nazwy), "mrr": model.mrr(przeliczony, nazwy), **meta}
        try:
            return {"ok": True, **model.transakcje(przeliczony, teraz, parametry, nazwy), **meta}
        except ValueError as blad:
            raise BladAkcji("dane-niepoprawne", str(blad)) from blad

    def _stan_stripe(self) -> dict[str, Any]:
        """Stan źródła Stripe na tym serwerze bez zapytań do Stripe: klucz (rodzaj i tryb, nie wartość) i ostatni odczyt z pamięci."""
        ust = self._ustawienia().sales
        wpis = self._sales_cache().odczytaj()
        stan: dict[str, Any] = {"ok": True, "serwer": self._ustawienia().serwer, "plik_klucza": ust.stripe.key_file.name, "dopusc_klucz_pelny": ust.stripe.allow_full_key}
        try:
            klucz = wczytaj_klucz(ust.stripe.key_file, ust.stripe.allow_full_key)
            stan.update({"stan": "ok", "tryb": klucz.tryb, "klucz_ograniczony": klucz.ograniczony})
        except BladStripe as blad:
            stan.update({"stan": blad.kod, "komunikat": blad.komunikat, "tryb": None, "klucz_ograniczony": None})
        if wpis:
            dane = wpis["dane"]
            stan.update({
                "swiezosc": ocena_swiezosci(wpis["pobrano"], self._zegar(), ust.ttl_s), "oplat": len(dane["oplaty"]), "zwrotow": len(dane["zwroty"]),
                "subskrypcji": len(dane["subskrypcje"]), "okno_dni": ust.history_days,
            })
        return stan

    # --- zapytania z dowolnego serwera ----------------------------------------------------------------

    def _zdalnie(self, nazwa: str, parametry: dict[str, Any], serwer: str | None = None) -> dict[str, Any]:
        ustawienia = self._ustawienia()
        serwer = serwer or ustawienia.sales.server
        sasiad = ustawienia.sasiad(serwer)
        if sasiad is None or not sasiad.ssh or sasiad.wylaczony:
            raise BladAkcji("serwer-nieznany", f"Serwera {serwer}, na którym leży sekret źródła sprzedaży, nie ma na liście połączonych serwerów.")
        # Parametry idą pierwszym wierszem standardowego wejścia: nie widać ich w dzienniku sudo ani na liście procesów.
        polecenie = ssh_do(sasiad, "sudo -n " + shlex.join([*self.program_zdalny, "sales", nazwa, "-"]))
        wejscie = (json.dumps(parametry, ensure_ascii=False) + "\n").encode("utf-8")
        try:
            wynik = subprocess.run(polecenie, input=wejscie, capture_output=True, timeout=LIMIT_ZDALNY_S, env=SRODOWISKO_POLECEN, check=False)
        except (OSError, subprocess.TimeoutExpired) as blad:
            raise BladAkcji("serwer-niedostepny", f"Serwer {serwer} nie odpowiedział na czas.") from blad
        try:
            dane = json.loads(wynik.stdout)
        except ValueError as blad:
            raise BladAkcji("serwer-niedostepny", f"Serwer {serwer} nie zwrócił danych o sprzedaży.") from blad
        if not isinstance(dane, dict):
            raise BladAkcji("serwer-niedostepny", f"Serwer {serwer} nie zwrócił danych o sprzedaży.")
        if dane.get("ok") is not True:
            kod = dane.get("kod") if isinstance(dane.get("kod"), str) else "serwer-niedostepny"
            komunikat = dane.get("komunikat") if isinstance(dane.get("komunikat"), str) else f"Serwer {serwer} nie zwrócił danych o sprzedaży."
            raise BladAkcji(kod if (kod in KODY_ZRODLA or kod == "dane-niepoprawne") else "serwer-niedostepny", komunikat)
        return dane

    def _stripe(self, nazwa: str, parametry: dict[str, Any]) -> dict[str, Any]:
        """Zestawienie ze Stripe: lokalnie na serwerze z kluczem, a na innym przez SSH (z krótką pamięcią powtórzeń i ostatnim odczytem na wypadek braku serwera)."""
        ustawienia = self._ustawienia()
        if ustawienia.serwer == ustawienia.sales.server:
            return self.lokalnie(nazwa, parametry)
        klucz = nazwa + json.dumps(parametry, sort_keys=True, ensure_ascii=False)
        teraz = time.monotonic()
        wymus = str(parametry.get("wymus") or "") == "1"
        with self._blokada:
            trafienie = self._podreczne.get(klucz)
            if trafienie is not None and teraz - trafienie[0] < WAZNOSC_PODRECZNA_S and not wymus:
                return trafienie[1]
        try:
            wynik = self._zdalnie(nazwa, parametry)
        except BladAkcji as blad:
            if blad.kod not in ("serwer-niedostepny", "serwer-nieznany"):
                raise
            with self._blokada:
                ostatni = self._ostatnie_udane.get(klucz)
            if ostatni is None or self._zegar() - ostatni[0] > WAZNOSC_ZAPASOWA_S:
                raise
            zapas = dict(ostatni[1])
            swiezosc = dict(zapas.get("swiezosc") or {})
            swiezosc.update({"stan": "stale", "z_pamieci": True})
            zapas.update({"swiezosc": swiezosc, "blad_odswiezenia": blad.komunikat})
            return zapas
        with self._blokada:
            if len(self._podreczne) >= MAKS_PODRECZNYCH:
                self._podreczne.clear()
            self._podreczne[klucz] = (teraz, wynik)
            self._ostatnie_udane[klucz] = (self._zegar(), wynik)
            if len(self._ostatnie_udane) > MAKS_PODRECZNYCH:
                self._ostatnie_udane.pop(next(iter(self._ostatnie_udane)))
        return wynik

    def wykonaj(self, nazwa: str, parametry: dict[str, Any]) -> dict[str, Any]:
        if nazwa not in NAZWY_ZAPYTAN:
            raise BladAkcji("nie-ma", "Nie ma takiego zestawienia.")
        if nazwa == "sources":
            return self._zrodla()
        if nazwa == "conversion":
            return self._konwersja(parametry)
        return self._stripe(nazwa, parametry)

    # --- źródła ---------------------------------------------------------------------------------------

    def _ekancelaria(self) -> dict[str, Any]:
        """Statystyki Workera e-kancelaria.app: na serwerze z sekretem wprost, na innym przez SSH (`danaco-diagnostic sales ekancelaria`)."""
        ust = self._ustawienia().sales.ekancelaria
        if ust is None or not ust.enabled:
            return self._ekancelaria_lokalnie()
        if self._ustawienia().serwer == ust.server:
            return self._ekancelaria_lokalnie()
        zrodlo = {"id": "ekancelaria-statystyki", "nazwa": "e-kancelaria.app: statystyki sprzedaży", "rodzaj": "baza platformy"}
        try:
            wynik = self._zdalnie("ekancelaria", {}, ust.server)
        except BladAkcji as blad:
            return {**zrodlo, "stan": "server-unavailable", "opis": blad.komunikat}
        return {k: v for k, v in wynik.items() if k not in ("ok", "serwer")}

    def _ekancelaria_lokalnie(self) -> dict[str, Any]:
        """Zbiorcze statystyki Workera e-kancelaria.app (bez danych osobowych) pod wspólnym sekretem Workera; wyłącznie `GET /internal/statystyki` (kontrola żądania w `sprawdz_zadanie_workera`)."""
        ust = self._ustawienia().sales.ekancelaria
        zrodlo = {"id": "ekancelaria-statystyki", "nazwa": "e-kancelaria.app: statystyki sprzedaży", "rodzaj": "baza platformy"}
        if ust is None or not ust.enabled:
            return {**zrodlo, "stan": "unset", "opis": "Wyłączone w ustawieniach (sales.ekancelaria). Sprzedaż e-kancelaria.app pochodzi wyłącznie ze Stripe."}
        try:
            sekret = ust.secret_file.read_text(encoding="utf-8").strip()
        except OSError:
            return {**zrodlo, "stan": "no-access", "opis": "Plik z sekretem Workera nie jest czytelny dla usługi na tym serwerze (sekret leży na serwerze " + ust.server + "); dostęp nadaje się przez danaco-config."}
        if not sekret:
            return {**zrodlo, "stan": "no-access", "opis": "Plik z sekretem Workera jest pusty."}
        try:
            status, tresc = self._transport_ekancelarii(ust.url + SCIEZKA_WORKERA, {"X-Worker-Secret": sekret, "Accept": "application/json"}, 10.0)
        except BladStripe:
            return {**zrodlo, "stan": "error", "opis": "Worker e-kancelaria.app nie odpowiada albo kontrola żądania je odrzuciła."}
        if status != 200:
            return {**zrodlo, "stan": "error", "opis": f"Worker e-kancelaria.app odpowiedział kodem HTTP {status}."}
        try:
            dane = json.loads(tresc.decode("utf-8"))
        except ValueError:
            return {**zrodlo, "stan": "error", "opis": "Odpowiedź Workera jest nieczytelna."}
        return {
            **zrodlo, "stan": "ok", "opis": "Zbiorcze liczby spraw (wszystkie okresy), bez danych osobowych; odczyt wspólnym sekretem Workera wyłącznie z GET /internal/statystyki.",
            "liczby": {k: _kwota_zero(dane, k) for k in ("spraw", "oplaconych", "oczekujacych", "zwroconych", "doWyjasnienia", "porzucone")},
        }

    def _zrodla(self) -> dict[str, Any]:
        """Wykaz źródeł sprzedaży ze stanem każdego: Stripe (z serwera klucza), statystyki platform, bazy platform i KSeF."""
        ustawienia = self._ustawienia()
        stripe: dict[str, Any] = {"id": "stripe", "nazwa": "Stripe (konto wspólne)", "rodzaj": "płatności"}
        try:
            stan = self._stripe("state", {})
        except BladAkcji as blad:
            stan = {"stan": "server-unavailable", "komunikat": blad.komunikat}
        if stan.get("stan") == "ok":
            opis = "Odczyt tylko do odczytu: płatności, zwroty i subskrypcje wszystkich platform; platformę rozpoznają metadane i nazwy produktów."
            if stan.get("klucz_ograniczony") is False:
                opis += " Klucz jest pełny (decyzja Danaco Official), więc zapytania chroni kontrola żądania w kodzie: wyłącznie GET i lista ścieżek (charges, refunds, customers, subscriptions, invoices, products, prices, balance_transactions, payment_intents)."
        else:
            opis = str(stan.get("komunikat") or "Brak odczytu.")
        stripe.update({k: stan.get(k) for k in ("stan", "tryb", "serwer", "plik_klucza", "klucz_ograniczony", "swiezosc", "oplat", "zwrotow", "subskrypcji", "okno_dni")}, opis=opis)
        if stan.get("stan") in KODY_KLUCZA:
            stripe["decyzja"] = DECYZJE_STRIPE[0]
        zrodla = [
            stripe,
            self._ekancelaria(),
            {"id": "baza-nexus-home", "nazwa": "Baza zamówień Nexus Home", "rodzaj": "baza platformy", "stan": "no-access",
             "opis": "Nie ma konta bazy tylko do odczytu dla zamówień i subskrypcji Nexus Home (jest tylko rola synchronizacji i rola właściciela). Płatności Nexusa są widoczne ze Stripe.",
             "decyzja": "Czy utworzyć rolę PostgreSQL tylko do odczytu z uprawnieniami do widoków zbiorczych (bez danych osobowych)? Do tego czasu strona nie czyta tej bazy."},
            {"id": "baza-lex", "nazwa": "Baza Danaco Lex", "rodzaj": "baza platformy", "stan": "no-access",
             "opis": "Rola lex_odczyt (tylko odczyt) dotyczy bazy treści prawnych, nie zamówień. Płatności Lex są widoczne ze Stripe (metadane klienta: witryna danaco-lex.pl).",
             "decyzja": "Czy Lex ma udostępnić widok zbiorczy zamówień dla roli tylko do odczytu? Do tego czasu strona nie czyta tej bazy."},
            {"id": "ksef", "nazwa": "e-faktury KSeF", "rodzaj": "faktury", "stan": "no-access",
             "opis": "Brak produkcyjnego tokenu KSeF; program ksef działa tylko na środowisku testowym, więc faktur nie ma jak policzyć.",
             "decyzja": "Wprowadź token produkcyjny KSeF (Danaco Official), jeśli faktury mają trafić do zestawienia."},
        ]
        platformy, _ = self._opis_platform()
        return {
            "ok": True, "zrodla": zrodla, "serwer_stripe": ustawienia.sales.server,
            "platformy": [{"id": p.id, "nazwa": p.nazwa, "hosty": list(p.hosty), "znaczniki": [list(z) for z in p.znaczniki], "slowa": list(p.slowa)} for p in platformy],
            "zasady": ["Odczyt tylko GET i tylko z listy ścieżek Stripe (kontrola żądania w kodzie); do Workera e-kancelaria tylko GET /internal/statystyki.", "Kwoty w złotych po kursie średnim NBP z ostatniego dnia z notowaniem przed datą płatności.",
                       "Klient jest maskowany (bez nazwiska i pełnego adresu e-mail).", "Kwoty ze Stripe są kwotami brutto (z VAT)."],
        }

    # --- konwersja: odwiedziny → płatności ------------------------------------------------------------

    def _odwiedziny_okresu(self, okres: str) -> dict[str, Any]:
        if self._odwiedziny is None:
            raise BladAkcji("visits-unavailable", "Statystyki odwiedzin są niedostępne na tym serwerze.")
        if okres == "miesiac":
            teraz = datetime.fromtimestamp(self._zegar(), model.STREFA)
            parametry = {"okres": "wlasny", "od": teraz.replace(day=1).date().isoformat(), "do": teraz.date().isoformat(), "grupa": "wszystkie"}
        else:
            parametry = {"okres": okres, "grupa": "wszystkie"}
        return self._odwiedziny("przeglad", parametry)

    def _konwersja(self, parametry: dict[str, Any]) -> dict[str, Any]:
        """Odwiedziny (ludzie, bez robotów) i płatności na platformę oraz konwersja = nowe płatności ÷ odwiedziny. Brak danych jednej strony daje pustą wartość, nie zero."""
        okres = str(parametry.get("okres") or "30")
        if okres not in model.OKRESY:
            raise BladAkcji("dane-niepoprawne", "Nieznany okres.")
        platformy, nazwy = self._opis_platform()
        uwagi: list[str] = []
        try:
            przeglad = self._stripe("overview", {"okres": okres})
        except BladAkcji as blad:
            przeglad = None
            uwagi.append("Brak danych o sprzedaży: " + blad.komunikat)
        try:
            odwiedziny = self._odwiedziny_okresu(okres)
        except BladAkcji as blad:
            odwiedziny = None
            uwagi.append("Brak danych o odwiedzinach: " + blad.komunikat)
        sprzedaz = {w["id"]: w for w in (przeglad or {}).get("wg_platform", [])}
        hosty = {w["host"]: w for w in ((odwiedziny or {}).get("hierarchia") or (odwiedziny or {}).get("po_witrynach") or [])}
        wiersze = []
        for p in platformy:
            znane = [hosty[h] for h in p.hosty if h in hosty]
            ma_odwiedziny = odwiedziny is not None and any(w.get("ma_dane") for w in znane)
            wizyty = sum(w.get("wizyty", 0) for w in znane) if ma_odwiedziny else None
            goscie = sum(w.get("goscie", 0) for w in znane) if ma_odwiedziny else None
            s = sprzedaz.get(p.id)
            transakcje = s["transakcje"] if s else (0 if przeglad is not None else None)
            odnowione = s.get("odnowione", 0) if s else 0
            nowe = None if transakcje is None else max(0, transakcje - odnowione)
            przychod = s["przychod"] if s else (0 if przeglad is not None else None)
            konwersja = round(100 * nowe / wizyty, 2) if (nowe is not None and wizyty and wizyty >= 1) else None
            wiersze.append({
                "id": p.id, "nazwa": p.nazwa, "hosty": list(p.hosty), "odwiedziny": wizyty, "goscie": goscie, "transakcje": transakcje, "odnowione": odnowione, "nowe_zakupy": nowe,
                "przychod": przychod, "konwersja_proc": konwersja, "przychod_na_odwiedziny": round(przychod / wizyty) if (przychod is not None and wizyty) else None,
                "malo_odwiedzin": bool(wizyty is not None and 0 < wizyty < PROG_ODWIEDZIN_NA_KONWERSJE),
            })
        inne = sprzedaz.get(model.PLATFORMA_INNA[0])
        return {
            "ok": True, "okres": okres, "platformy": wiersze, "nieprzypisane": ({"transakcje": inne["transakcje"], "przychod": inne["przychod"]} if inne else None),
            "swiezosc": (przeglad or {}).get("swiezosc"), "tryb": (przeglad or {}).get("tryb"), "uwagi": uwagi, "nazwy": nazwy,
            "objasnienie": "Konwersja to nowe płatności (bez odnowień subskrypcji) podzielone przez odwiedziny ludzi na hostach platformy w tym samym okresie. Płatność może pochodzić z wcześniejszej wizyty albo z innego urządzenia, więc to wskaźnik orientacyjny.",
        }
