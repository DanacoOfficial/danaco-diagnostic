"""Strona „Sprzedaż”: odczyt sprzedaży ze Stripe (konto wspólne dla e-kancelaria.app, Danaco Lex i Danaco Nexus), kursy NBP, pamięć podręczna z czasem odczytu i zapytania obu serwerów.

Wzorzec dwuserwerowy jak w odwiedzinach: klucz Stripe leży tylko na serwerze `sprzedaz.serwer` (domyślnie danaco-nexus), więc zapytania Stripe wykonuje instancja na nim
(`lokalnie`), a instancja na drugim serwerze pyta ją przez SSH poleceniem `sudo danaco-diagnostic sprzedaz <zestawienie> -` (parametry JSON w pierwszym wierszu
standardowego wejścia) i nie trzyma żadnego sekretu. Brak odpowiedzi serwera Stripe nie psuje strony: pokazuje ostatni odczyt z pamięci z oznaczeniem „nieaktualne”.

Tylko odczyt: żadna ścieżka tego modułu nie wysyła do Stripe niczego poza GET, a wartości kluczy nie opuszczają `sales_stripe`.
"""

import json
import shlex
import subprocess
import threading
import time
from collections.abc import Callable
from datetime import datetime
from typing import Any

from . import sales_model as model
from .dziennik import dziennik
from .kontekst import SRODOWISKO_POLECEN
from .sales_cache import PamiecSprzedazy
from .sales_nbp import KursyNBP, TransportNBP
from .sales_stripe import BladStripe, KlientStripe, Transport, pobierz_dane, transport_http, wczytaj_klucz
from .sasiedzi import ssh_do
from .ustawienia import Ustawienia
from .uwierzytelnianie import BladAkcji

NAKLADKA = "/usr/local/sbin/danaco-diagnostic"
LIMIT_ZDALNY_S = 90
WAZNOSC_PODRECZNA_S = 10.0
MAKS_PODRECZNYCH = 48
WAZNOSC_ZAPASOWA_S = 24 * 3600
MIN_ODSTEP_WYMUSZEN_S = 20.0
NAZWY_ZAPYTAN = ("przeglad", "transakcje", "subskrypcje", "zrodla", "konwersja")
ZAPYTANIA_STRIPE = ("przeglad", "transakcje", "subskrypcje", "stan")
KODY_KLUCZA = ("stripe-brak-klucza", "stripe-klucz-pelny", "stripe-klucz-niepoprawny")
KODY_ZRODLA = {*KODY_KLUCZA, "stripe-odmowa", "stripe-brak-polaczenia", "stripe-blad", "stripe-limit", "sprzedaz-wylaczona", "odwiedziny-niedostepne"}
PROG_ODWIEDZIN_NA_KONWERSJE = 30

DECYZJE_STRIPE = (
    "Wystaw w panelu Stripe klucz ograniczony (Restricted key) z uprawnieniami wyłącznie do odczytu: Charges i Refunds, Customers, Subscriptions, Invoices, Products. "
    "Zapisz go na serwerze danaco-nexus w pliku /etc/danaco/secrets/danaco-diagnostic/stripe-odczyt (właściciel usługi, prawa 0600).",
)


def _kwota_zero(w: dict[str, Any], pole: str) -> int:
    wartosc = w.get(pole)
    return int(wartosc) if isinstance(wartosc, (int, float)) and not isinstance(wartosc, bool) else 0


def ocena_swiezosci(pobrano: float | None, teraz: float, waznosc_s: int, z_pamieci: bool = False) -> dict[str, Any]:
    """Świeżość odczytu: „biezacy” do upływu ważności pamięci podręcznej, potem „nieaktualne”; strona liczy z `pobrano` swój wskaźnik."""
    wiek = None if pobrano is None else max(0.0, teraz - pobrano)
    stan = "brak" if wiek is None else ("biezacy" if wiek <= waznosc_s else "nieaktualne")
    return {"pobrano": pobrano, "wiek_s": None if wiek is None else int(wiek), "waznosc_s": waznosc_s, "stan": stan, "z_pamieci": z_pamieci}


class Sprzedaz:
    def __init__(
        self, ustawienia: Callable[[], Ustawienia], odwiedziny: Callable[[str, dict[str, Any]], dict[str, Any]] | None = None, zegar: Callable[[], float] = time.time,
        transport_stripe: Transport | None = None, transport_nbp: TransportNBP | None = None, transport_ekancelarii: Transport | None = None,
    ) -> None:
        self._ustawienia = ustawienia
        self._odwiedziny = odwiedziny
        self._zegar = zegar
        self._transport_stripe = transport_stripe
        self._transport_nbp = transport_nbp
        self._transport_ekancelarii = transport_ekancelarii or transport_http
        self._pamiec: PamiecSprzedazy | None = None
        self._blokada = threading.Lock()
        self._blokada_odczytu = threading.Lock()
        self._podreczne: dict[str, tuple[float, dict[str, Any]]] = {}
        self._ostatnie_udane: dict[str, tuple[float, dict[str, Any]]] = {}
        self._ostatnie_wymuszenie = 0.0
        # Program wykonujący zapytania na serwerze Stripe; staging podstawia tu testowaną wersję zamiast zainstalowanej.
        self.program_zdalny: list[str] = [NAKLADKA]

    # --- pamięć i odczyt ze Stripe (serwer z kluczem) -------------------------------------------------

    def _pamiec_sprzedazy(self) -> PamiecSprzedazy:
        with self._blokada:
            if self._pamiec is None:
                self._pamiec = PamiecSprzedazy(self._ustawienia().katalog_sprzedazy, self._zegar)
            return self._pamiec

    def _opis_platform(self) -> tuple[tuple[model.Platforma, ...], dict[str, str]]:
        platformy = self._ustawienia().sprzedaz.platformy
        nazwy = {p.id: p.nazwa for p in platformy}
        nazwy[model.PLATFORMA_INNA[0]] = model.PLATFORMA_INNA[1]
        return platformy, nazwy

    def _odswiez(self, stara: dict[str, Any] | None) -> dict[str, Any]:
        """Pobiera dane ze Stripe i kursy NBP, zapisuje je w pamięci i zwraca nowy wpis; błędy Stripe wychodzą jako `BladStripe`."""
        ust = self._ustawienia().sprzedaz
        klucz = wczytaj_klucz(ust.stripe.plik_klucza, ust.stripe.dopusc_klucz_pelny)
        klient = KlientStripe(klucz, self._transport_stripe, ust.stripe.wersja_api)
        teraz = self._zegar()
        od = int(teraz) - ust.dni_historii * 86400
        odczyt = pobierz_dane(klient, od)
        zbior = model.normalizuj_odczyt(odczyt, ust.platformy)
        kursy = KursyNBP(self._transport_nbp, (stara or {}).get("kursy"))
        waluty = {o["waluta"] for o in zbior["oplaty"]} | {z["waluta"] for z in zbior["zwroty"]} | {s["waluta"] for s in zbior["subskrypcje"]}
        kursy.przygotuj(waluty, model.dzien_lokalny(od), model.dzien_lokalny(teraz))
        zbior["ostrzezenia_nbp"] = list(kursy.bledy)
        dziennik.info(f"sprzedaz: odczyt Stripe ({klucz.tryb}), opłat {len(zbior['oplaty'])}, zwrotów {len(zbior['zwroty'])}, subskrypcji {len(zbior['subskrypcje'])}, zapytań {klient.liczba_zapytan}")
        return self._pamiec_sprzedazy().zapisz(zbior, klucz.tryb, kursy.do_zapisu(), od)

    def _wpis(self, wymus: bool) -> tuple[dict[str, Any], str | None]:
        """Ostatni odczyt: z pamięci, jeśli jest ważny; inaczej nowy. Gdy Stripe nie odpowiada, a pamięć coś ma, wraca stary odczyt z komunikatem błędu."""
        ust = self._ustawienia().sprzedaz
        pamiec = self._pamiec_sprzedazy()
        teraz = self._zegar()
        wpis = pamiec.odczytaj()
        if wpis is not None and teraz - wpis["pobrano"] <= ust.waznosc_s and not (wymus and teraz - wpis["pobrano"] > MIN_ODSTEP_WYMUSZEN_S):
            return wpis, None
        with self._blokada_odczytu:
            wpis = pamiec.odczytaj()
            teraz = self._zegar()
            if wpis is not None and teraz - wpis["pobrano"] <= (MIN_ODSTEP_WYMUSZEN_S if wymus else ust.waznosc_s):
                return wpis, None
            try:
                return self._odswiez(wpis), None
            except BladStripe as blad:
                if wpis is None or blad.kod in KODY_KLUCZA:
                    raise
                dziennik.ostrzezenie(f"sprzedaz: odczyt Stripe nie powiódł się ({blad.kod}); pokazuję ostatni odczyt z pamięci")
                return wpis, blad.komunikat

    def _meta(self, wpis: dict[str, Any], blad: str | None) -> dict[str, Any]:
        ust = self._ustawienia()
        dane = wpis["dane"]
        ostrzezenia = [str(x) for x in dane.get("bledy", [])] + [str(x) for x in dane.get("ostrzezenia_nbp", [])]
        obciete = [nazwa for nazwa, ucieto in dane.get("obciete", {}).items() if ucieto]
        if obciete:
            ostrzezenia.append("Lista z Stripe została obcięta (" + ", ".join(sorted(obciete)) + "); najstarsze pozycje mogą brakować.")
        return {
            "serwer": ust.serwer, "tryb": model.tryb_zbioru(dane, wpis.get("tryb", "live")), "waluta": "PLN", "okno_dni": ust.sprzedaz.dni_historii,
            "swiezosc": ocena_swiezosci(wpis["pobrano"], self._zegar(), ust.sprzedaz.waznosc_s), "blad_odswiezenia": blad, "ostrzezenia": ostrzezenia,
        }

    def _przeliczony(self, wpis: dict[str, Any]) -> dict[str, Any]:
        kursy = KursyNBP(self._transport_nbp, wpis.get("kursy"))
        return model.przelicz(wpis["dane"], kursy, self._zegar())

    # --- zestawienia lokalne (serwer z kluczem) -------------------------------------------------------

    def lokalnie(self, nazwa: str, parametry: dict[str, Any]) -> dict[str, Any]:
        """Zestawienie z danych Stripe tego serwera; to samo wykonuje polecenie `danaco-diagnostic sprzedaz` na zdalnym serwerze."""
        ust = self._ustawienia().sprzedaz
        if not ust.wlaczone:
            raise BladAkcji("sprzedaz-wylaczona", "Strona „Sprzedaż” jest wyłączona w ustawieniach tego serwera.")
        if nazwa == "stan":
            return self._stan_stripe()
        if nazwa not in ZAPYTANIA_STRIPE:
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
        if nazwa == "przeglad":
            if okres not in model.OKRESY:
                raise BladAkcji("dane-niepoprawne", "Nieznany okres.")
            return {"ok": True, **model.przeglad(przeliczony, teraz, okres, nazwy), **meta}
        if nazwa == "subskrypcje":
            if okres not in model.OKRESY:
                raise BladAkcji("dane-niepoprawne", "Nieznany okres.")
            return {"ok": True, "okres": okres, "zdarzenia": model.zdarzenia_subskrypcji(przeliczony, teraz, okres, nazwy), "mrr": model.mrr(przeliczony, nazwy), **meta}
        try:
            return {"ok": True, **model.transakcje(przeliczony, teraz, parametry, nazwy), **meta}
        except ValueError as blad:
            raise BladAkcji("dane-niepoprawne", str(blad)) from blad

    def _stan_stripe(self) -> dict[str, Any]:
        """Stan źródła Stripe na tym serwerze bez zapytań do Stripe: klucz (rodzaj i tryb, nie wartość) i ostatni odczyt z pamięci."""
        ust = self._ustawienia().sprzedaz
        wpis = self._pamiec_sprzedazy().odczytaj()
        stan: dict[str, Any] = {"ok": True, "serwer": self._ustawienia().serwer, "plik_klucza": ust.stripe.plik_klucza.name, "dopusc_klucz_pelny": ust.stripe.dopusc_klucz_pelny}
        try:
            klucz = wczytaj_klucz(ust.stripe.plik_klucza, ust.stripe.dopusc_klucz_pelny)
            stan.update({"stan": "ok", "tryb": klucz.tryb, "klucz_ograniczony": klucz.ograniczony})
        except BladStripe as blad:
            stan.update({"stan": blad.kod, "komunikat": blad.komunikat, "tryb": None, "klucz_ograniczony": None})
        if wpis:
            dane = wpis["dane"]
            stan.update({
                "swiezosc": ocena_swiezosci(wpis["pobrano"], self._zegar(), ust.waznosc_s), "oplat": len(dane["oplaty"]), "zwrotow": len(dane["zwroty"]),
                "subskrypcji": len(dane["subskrypcje"]), "okno_dni": ust.dni_historii,
            })
        return stan

    # --- zapytania z dowolnego serwera ----------------------------------------------------------------

    def _zdalnie(self, nazwa: str, parametry: dict[str, Any]) -> dict[str, Any]:
        ustawienia = self._ustawienia()
        serwer = ustawienia.sprzedaz.serwer
        sasiad = ustawienia.sasiad(serwer)
        if sasiad is None or not sasiad.ssh or sasiad.wylaczony:
            raise BladAkcji("serwer-nieznany", f"Serwera {serwer}, na którym leży klucz Stripe, nie ma na liście połączonych serwerów.")
        # Parametry idą pierwszym wierszem standardowego wejścia: nie widać ich w dzienniku sudo ani na liście procesów.
        polecenie = ssh_do(sasiad, "sudo -n " + shlex.join([*self.program_zdalny, "sprzedaz", nazwa, "-"]))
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
        if ustawienia.serwer == ustawienia.sprzedaz.serwer:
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
            swiezosc.update({"stan": "nieaktualne", "z_pamieci": True})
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
        if nazwa == "zrodla":
            return self._zrodla()
        if nazwa == "konwersja":
            return self._konwersja(parametry)
        return self._stripe(nazwa, parametry)

    # --- źródła ---------------------------------------------------------------------------------------

    def _ekancelaria(self) -> dict[str, Any]:
        """Zbiorcze statystyki Workera e-kancelaria.app (bez danych osobowych); źródło nieustawione albo niedostępne jest opisane stanem, a nie błędem."""
        ust = self._ustawienia().sprzedaz.ekancelaria
        zrodlo = {"id": "ekancelaria-statystyki", "nazwa": "e-kancelaria.app: statystyki sprzedaży", "rodzaj": "baza platformy"}
        if ust is None:
            return {**zrodlo, "stan": "nieustawione", "opis": "Wyłączone. Worker e-kancelaria.app ma punkt zbiorczy (liczby spraw, opłaconych i zwróconych, bez danych osobowych), ale wymaga wspólnego sekretu Workera.",
                    "decyzja": "Czy Diagnostic ma używać wspólnego sekretu Workera (nie jest ograniczony do odczytu) do zbiorczych liczb? Do czasu decyzji sprzedaż e-kancelaria.app pochodzi wyłącznie ze Stripe."}
        try:
            sekret = ust.plik_sekretu.read_text(encoding="utf-8").strip()
        except OSError:
            return {**zrodlo, "stan": "brak-dostepu", "opis": "Plik z sekretem Workera nie jest czytelny dla usługi na tym serwerze."}
        if not sekret:
            return {**zrodlo, "stan": "brak-dostepu", "opis": "Plik z sekretem Workera jest pusty."}
        try:
            status, tresc = self._transport_ekancelarii(ust.adres + "/internal/statystyki", {"X-Worker-Secret": sekret, "Accept": "application/json"}, 10.0)
        except BladStripe:
            return {**zrodlo, "stan": "blad", "opis": "Worker e-kancelaria.app nie odpowiada."}
        if status != 200:
            return {**zrodlo, "stan": "blad", "opis": f"Worker e-kancelaria.app odpowiedział kodem HTTP {status}."}
        try:
            dane = json.loads(tresc.decode("utf-8"))
        except ValueError:
            return {**zrodlo, "stan": "blad", "opis": "Odpowiedź Workera jest nieczytelna."}
        return {
            **zrodlo, "stan": "ok", "opis": "Zbiorcze liczby spraw (wszystkie okresy), bez danych osobowych.",
            "liczby": {k: _kwota_zero(dane, k) for k in ("spraw", "oplaconych", "oczekujacych", "zwroconych", "doWyjasnienia", "porzucone")},
        }

    def _zrodla(self) -> dict[str, Any]:
        """Wykaz źródeł sprzedaży ze stanem każdego: Stripe (z serwera klucza), statystyki platform, bazy platform i KSeF."""
        ustawienia = self._ustawienia()
        stripe: dict[str, Any] = {"id": "stripe", "nazwa": "Stripe (konto wspólne)", "rodzaj": "płatności"}
        try:
            stan = self._stripe("stan", {})
        except BladAkcji as blad:
            stan = {"stan": "serwer-niedostepny", "komunikat": blad.komunikat}
        if stan.get("stan") == "ok":
            opis = "Odczyt tylko do odczytu: płatności, zwroty i subskrypcje wszystkich platform; platformę rozpoznają metadane i nazwy produktów."
            if stan.get("klucz_ograniczony") is False:
                opis += " Uwaga: plik zawiera klucz pełny (zgoda w ustawieniach); zalecany klucz ograniczony tylko do odczytu."
        else:
            opis = str(stan.get("komunikat") or "Brak odczytu.")
        stripe.update({k: stan.get(k) for k in ("stan", "tryb", "serwer", "plik_klucza", "klucz_ograniczony", "swiezosc", "oplat", "zwrotow", "subskrypcji", "okno_dni")}, opis=opis)
        if stan.get("stan") in KODY_KLUCZA:
            stripe["decyzja"] = DECYZJE_STRIPE[0]
        zrodla = [
            stripe,
            self._ekancelaria(),
            {"id": "baza-nexus-home", "nazwa": "Baza zamówień Nexus Home", "rodzaj": "baza platformy", "stan": "brak-dostepu",
             "opis": "Nie ma konta bazy tylko do odczytu dla zamówień i subskrypcji Nexus Home (jest tylko rola synchronizacji i rola właściciela). Płatności Nexusa są widoczne ze Stripe.",
             "decyzja": "Czy utworzyć rolę PostgreSQL tylko do odczytu z uprawnieniami do widoków zbiorczych (bez danych osobowych)? Do tego czasu strona nie czyta tej bazy."},
            {"id": "baza-lex", "nazwa": "Baza Danaco Lex", "rodzaj": "baza platformy", "stan": "brak-dostepu",
             "opis": "Rola lex_odczyt (tylko odczyt) dotyczy bazy treści prawnych, nie zamówień. Płatności Lex są widoczne ze Stripe (metadane klienta: witryna danaco-lex.pl).",
             "decyzja": "Czy Lex ma udostępnić widok zbiorczy zamówień dla roli tylko do odczytu? Do tego czasu strona nie czyta tej bazy."},
            {"id": "ksef", "nazwa": "e-faktury KSeF", "rodzaj": "faktury", "stan": "brak-dostepu",
             "opis": "Brak produkcyjnego tokenu KSeF; program ksef działa tylko na środowisku testowym, więc faktur nie ma jak policzyć.",
             "decyzja": "Wprowadź token produkcyjny KSeF (Danaco Official), jeśli faktury mają trafić do zestawienia."},
        ]
        platformy, _ = self._opis_platform()
        return {
            "ok": True, "zrodla": zrodla, "serwer_stripe": ustawienia.sprzedaz.serwer,
            "platformy": [{"id": p.id, "nazwa": p.nazwa, "hosty": list(p.hosty), "znaczniki": [list(z) for z in p.znaczniki], "slowa": list(p.slowa)} for p in platformy],
            "zasady": ["Odczyt tylko GET; klucz ograniczony tylko do odczytu.", "Kwoty w złotych po kursie średnim NBP z ostatniego dnia z notowaniem przed datą płatności.",
                       "Klient jest maskowany (bez nazwiska i pełnego adresu e-mail).", "Kwoty ze Stripe są kwotami brutto (z VAT)."],
        }

    # --- konwersja: odwiedziny → płatności ------------------------------------------------------------

    def _odwiedziny_okresu(self, okres: str) -> dict[str, Any]:
        if self._odwiedziny is None:
            raise BladAkcji("odwiedziny-niedostepne", "Statystyki odwiedzin są niedostępne na tym serwerze.")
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
            przeglad = self._stripe("przeglad", {"okres": okres})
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
