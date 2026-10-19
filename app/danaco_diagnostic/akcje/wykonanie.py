"""Zamknięta lista akcji naprawczych: walidacja celu, opis dla okna potwierdzenia i wykonanie.

Każda akcja przechodzi trzy kroki: `przygotuj` (opis, skutki, ryzyko i jednorazowy token), `wykonaj` (token, hasło bez
zalogowania, ponowna walidacja celu) i wpis w dzienniku. Akcje na innym serwerze Danaco wykonuje on
sam, na polecenie podpisane przez serwer naprawczy, i walidacje powtarza u siebie na żywych danych.
"""

import json
import re
import sys
import threading
import time
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

from .. import akcje_zadan, kosz, polaczenia, sesje, uslugi, zarzadzanie_uslugami
from ..dostep import BladBrakuWzorca, Dostep
from ..dziennik import Dziennik
from ..kontekst import BladZrodla, Kontekst, iso, liczba_z_nazwa, polecenie_systemowe
from ..sasiedzi import Sasiedzi
from ..zbieracze.maszyny import StartyMaszyn
from ..ustawienia import Ustawienia
from ..uwierzytelnianie import BladAkcji, Uwierzytelnianie
from ..domeny.zarzadzanie import procesy_akcje, serwer_akcje
from . import rejestr, zdalnie
from .rejestr import KontekstAkcji, Wspolpracownicy
from .cele import SEKRET_ZADANIA, ZRODLO_ZADANIA, cel_pusty, dane_zadania, do_dziennika, opis_z_pol, zle_zadanie

AKCJE = (
    *zarzadzanie_uslugami.AKCJE_USLUG,
    polaczenia.AKCJA_TESTU, polaczenia.AKCJA_NAPRAWY,
    *akcje_zadan.AKCJE_ZADAN, *rejestr.AKCJE,
)
# Czynności bez zmiany w systemie, bez okna potwierdzenia i bez wpisu w dzienniku akcji. „odswiez-stan-kosza” wysyła tylko serwer do serwera
# (po zmianie kosza na sąsiedzie), żeby jego stan od razu pokazał nowy kosz.
AKCJE_ODCZYTU = (polaczenia.AKCJA_TESTU, *rejestr.AKCJE_ODCZYTU)
AKCJE_JEDNOCZESNE_POJEDYNCZO = (polaczenia.AKCJA_NAPRAWY, *rejestr.AKCJE_JEDNOCZESNE_POJEDYNCZO)
ETYKIETY_STANU = {
    "dziala": "działa", "awaria": "zatrzymana z błędem", "uruchamia": "uruchamia się",
    "zatrzymuje": "zatrzymuje się", "zatrzymana": "zatrzymana",
}


def _dziennik() -> Dziennik:
    """Dziennik akcji z pakietu `akcje` przy każdym wpisie: testy i narzędzia podmieniają `danaco_diagnostic.akcje.dziennik`, więc moduł
    czyta go tam, a nie ze swojej zmiennej (podmiana nazwy w pakiecie nie zmienia wiązania w tym module)."""
    return sys.modules[__package__].dziennik


def _cel_usluga(cel: Any) -> dict[str, Any]:
    if not isinstance(cel, dict) or set(cel) != {"jednostka"}:
        raise zle_zadanie("Usługę trzeba wskazać nazwą jednostki (jednostka).")
    jednostka = cel["jednostka"]
    if not uslugi.nazwa_poprawna(jednostka):
        raise zle_zadanie("Nazwa usługi jest niepoprawna.")
    return {"jednostka": jednostka}


def _cel_polaczenia(cel: Any) -> dict[str, Any]:
    if cel in ({}, None):
        return {}
    if not isinstance(cel, dict) or set(cel) != {"polaczenie"} or not isinstance(cel["polaczenie"], str) or not re.fullmatch(polaczenia.WZOR_ID_POLACZENIA, cel["polaczenie"]):
        raise zle_zadanie("Połączenie trzeba wskazać identyfikatorem (polaczenie) albo nie podawać go wcale (wszystkie).")
    return {"polaczenie": cel["polaczenie"]}


WALIDATORY_CELU: dict[str, Callable[[Any], dict[str, Any]]] = {
    **dict.fromkeys(zarzadzanie_uslugami.AKCJE_USLUG, _cel_usluga),
    polaczenia.AKCJA_TESTU: _cel_polaczenia,
    polaczenia.AKCJA_NAPRAWY: _cel_polaczenia,
    **dict.fromkeys(akcje_zadan.AKCJE_ZADAN, akcje_zadan.waliduj_cel),
    **rejestr.WALIDATORY_CELU,
    "odswiez-stan-kosza": cel_pusty,
}


class Akcje:
    def __init__(
        self, ustawienia: Ustawienia, uwierzytelnianie: Uwierzytelnianie, sasiedzi: Sasiedzi,
        poprzednia: dict[str, Any] | None = None, sciezka_zrzutu_pamieci: str = serwer_akcje.SCIEZKA_ZRZUTU_PAMIECI,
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
        self.starty_maszyn = StartyMaszyn()
        self.po_zmianie: Callable[[str], None] | None = None
        # Sondy testu połączeń i oczekiwanie między ponownymi testami po naprawie (do podmiany w testach).
        self.sondy_polaczen: Callable[[], polaczenia.Sondy] = lambda: polaczenia.Sondy(wykonawca=self.wykonawca, tunel=self.dostep.tunel)
        self.spij: Callable[[float], None] = time.sleep

    # --- punkty wejścia dla warstwy HTTP -------------------------------------------------------

    def przygotuj(self, zadanie: dict[str, Any], zrodlo: str) -> dict[str, Any]:
        try:
            serwer, akcja, cel = self._rozbierz_zadanie(zadanie)
            sekret = self._sekret_zadania(akcja, cel, zadanie.get("sekret"))
        except BladAkcji as blad:
            _dziennik().akcja(
                "ostrzezenie", akcja=do_dziennika(zadanie.get("akcja")), serwer=do_dziennika(zadanie.get("serwer")),
                cel=do_dziennika(zadanie.get("cel")), zrodlo=zrodlo, wynik=f"odmowa:{blad.kod}", zdarzenie="przygotuj", komunikat=blad.komunikat,
            )
            raise
        try:
            dostepne, powod, kod = self.uwierzytelnianie.dostepnosc()
            if not dostepne:
                raise BladAkcji(kod or "akcje-niedostepne", powod or "Naprawy są wyłączone.")
            lokalnie = serwer == self.ustawienia.serwer
            if not lokalnie and akcja in rejestr.TYLKO_LOKALNIE:
                raise BladAkcji("cel-niedozwolony", f"Tę akcję wykonuje się w panelu serwera {serwer} (wymaga tam ponownego hasła).")
            with dane_zadania(zrodlo):
                opis = self.przygotuj_lokalnie(akcja, cel) if lokalnie else zdalnie.przygotuj_zdalnie(self.sasiedzi, serwer, akcja, cel)
            token = self.uwierzytelnianie.wydaj_token(serwer, akcja, cel, zrodlo, sekret)
        except BladAkcji as blad:
            self._zapisz("ostrzezenie", "przygotuj", akcja, serwer, cel, zrodlo, f"odmowa:{blad.kod}", blad.komunikat)
            raise
        self._zapisz("info", "przygotuj", akcja, serwer, cel, zrodlo, "ok", opis["opis"])
        return {"ok": True, "token": token, **opis, "wygasa_s": 120}

    def wyloguj(self, klucz: str | None, zrodlo: str) -> dict[str, Any]:
        self.uwierzytelnianie.wyloguj(klucz)
        _dziennik().akcja("info", zdarzenie="wylogowanie", zrodlo=zrodlo, wynik="ok", komunikat="Właściciel wylogował się ze strony.")
        return {"ok": True}

    def wykonaj(self, zadanie: dict[str, Any], zrodlo: str, zalogowany: bool = False) -> dict[str, Any]:
        """Wykonuje przygotowaną naprawę; zalogowana strona nie podaje hasła, wywołanie bez sesji musi je podać."""
        token_tekst, haslo = zadanie.get("token"), zadanie.get("haslo")
        poprawne_typy = isinstance(token_tekst, str) and (isinstance(haslo, str) or (zalogowany and haslo is None))
        if not poprawne_typy:
            blad = zle_zadanie("Żądanie musi zawierać token i hasło (bez zalogowania).")
            _dziennik().akcja("ostrzezenie", zdarzenie="wykonanie", zrodlo=zrodlo, wynik=f"odmowa:{blad.kod}", komunikat=blad.komunikat)
            raise blad
        try:
            token = self.uwierzytelnianie.zuzyj_token(token_tekst, zrodlo)
        except BladAkcji as blad:
            _dziennik().akcja("ostrzezenie", zdarzenie="wykonanie", zrodlo=zrodlo, wynik=f"odmowa:{blad.kod}", komunikat=blad.komunikat)
            raise
        cel = json.loads(token.cel)
        try:
            # Straże krytyczne (edytor hooków) wymagają ponownego hasła także w zalogowanej sesji; hasło sprawdza ten sam pomocnik z limitem prób.
            wymagane = token.serwer == self.ustawienia.serwer and rejestr.wymaga_hasla(self.ustawienia, token.akcja, cel)
            if not zalogowany or wymagane:
                try:
                    if not isinstance(haslo, str):
                        raise BladAkcji("haslo-wymagane", "Ta zmiana dotyka straży krytycznej, więc wymaga ponownego podania hasła Danaco Official.")
                    self.uwierzytelnianie.sprawdz_haslo(haslo, zrodlo)
                except BladAkcji as blad:
                    self._zapisz("ostrzezenie", "haslo", token.akcja, token.serwer, cel, zrodlo, f"odmowa:{blad.kod}", blad.komunikat)
                    raise
                self._zapisz("info", "haslo", token.akcja, token.serwer, cel, zrodlo, "ok")
            with dane_zadania(zrodlo, token.sekret):
                if token.serwer == self.ustawienia.serwer:
                    wynik = self.wykonaj_lokalnie(token.akcja, cel)
                else:
                    wynik = zdalnie.wykonaj_zdalnie(self.sasiedzi, token.serwer, token.akcja, cel)
        except BladAkcji as blad:
            if blad.kod not in ("zle-haslo", "haslo-zablokowane", "haslo-nieustawione", "haslo-wymagane"):
                self._zapisz("ostrzezenie", "wykonanie", token.akcja, token.serwer, cel, zrodlo, f"odmowa:{blad.kod}", blad.komunikat)
            raise
        self._zapisz("uwaga", "wykonanie", token.akcja, token.serwer, cel, zrodlo, "ok", wynik["komunikat"])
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
            if akcja in rejestr.TYLKO_LOKALNIE:
                raise BladAkcji("cel-niedozwolony", "Ta akcja nie przechodzi kanałem podpisanym: wymaga hasła w panelu tego serwera.")
            cel = WALIDATORY_CELU[akcja](dane.get("cel"))
            if tryb not in ("przygotuj", "wykonaj") or (tryb == "przygotuj" and akcja in AKCJE_ODCZYTU):
                raise zle_zadanie("Nieznany tryb polecenia.")
            sekret = self._sekret_zadania(akcja, cel, dane.get("sekret")) if tryb == "wykonaj" else None
            zrodlo_wlasciciela = dane.get("zrodlo_wlasciciela")
            if zrodlo_wlasciciela is not None and not isinstance(zrodlo_wlasciciela, str):
                raise zle_zadanie("Adres zlecającego jest niepoprawny.")
        except BladAkcji as blad:
            _dziennik().akcja("ostrzezenie", zdarzenie="polecenie-podpisane", zrodlo=zrodlo, wynik=f"odmowa:{blad.kod}", komunikat=blad.komunikat)
            raise
        zlecenie = f"zlecenie:{dane['zlecil']}"
        if tryb == "przygotuj":
            with dane_zadania(zrodlo_wlasciciela):
                return {"ok": True, **self.przygotuj_lokalnie(akcja, cel)}
        try:
            with dane_zadania(zrodlo_wlasciciela, sekret):
                wynik = self.wykonaj_lokalnie(akcja, cel)
        except BladAkcji as blad:
            self._zapisz("ostrzezenie", "wykonanie", akcja, self.ustawienia.serwer, cel, zrodlo, f"odmowa:{blad.kod}", blad.komunikat, zlecenie=zlecenie)
            raise
        if akcja not in AKCJE_ODCZYTU:
            self._zapisz("uwaga", "wykonanie", akcja, self.ustawienia.serwer, cel, zrodlo, "ok", wynik["komunikat"], zlecenie=zlecenie)
            self._odswiez_stan_po_akcji(akcja, self.ustawienia.serwer)
        return {"ok": True, **wynik}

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
        """Po udanej zmianie zbieranie stanu serwera, na którym ją wykonano, rusza od razu (a nie przy następnej próbce w tle); odpowiedź
        na wykonanie nie czeka na koniec próbki — strona odczytuje stan zaraz potem. Błąd odświeżenia nie unieważnia wykonanej zmiany."""
        if akcja in AKCJE_ODCZYTU or self.po_zmianie is None:
            return
        try:
            self.po_zmianie(serwer)
        except Exception as blad:  # noqa: BLE001 — akcja już się udała; brak odświeżenia nadrabia próbka w tle
            _dziennik().blad_zrodla("odswiezenie-po-akcji", blad)

    def sprawdz_dostep(self, serwer: str) -> dict[str, Any]:
        """Odczyt stanu dostępu wskazanego serwera (bez tokenu i potwierdzenia, bez wpisu w dzienniku napraw)."""
        if serwer == self.ustawienia.serwer:
            try:
                return self.dostep.sprawdz()
            except BladZrodla as blad:
                raise BladAkcji("blad-wykonania", str(blad)) from blad
        return zdalnie.odczyt_zdalny(self.sasiedzi, self.ustawienia, serwer, "sprawdz-dostep")

    # --- połączenia ----------------------------------------------------------------------------

    def polaczenia_lokalnie(self, tylko: str | None = None) -> dict[str, Any]:
        wyniki = polaczenia.testuj(self.ustawienia, self.sondy_polaczen(), tylko)
        return {"serwer": self.ustawienia.serwer, "sprawdzono": iso(time.time()), "polaczenia": wyniki, "podsumowanie": polaczenia.podsumowanie(wyniki)}

    def testuj_polaczenia(self, serwer: str) -> dict[str, Any]:
        """Test połączeń wskazanego serwera (bez tokenu i potwierdzenia, bez wpisu w dzienniku napraw); sąsiad testuje się sam."""
        if serwer == self.ustawienia.serwer:
            return self.polaczenia_lokalnie()
        return zdalnie.odczyt_zdalny(self.sasiedzi, self.ustawienia, serwer, "testuj-polaczenia")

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
        return opis_z_pol(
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
                odpowiedz = self.sasiedzi.wyslij_polecenie(serwer, {"akcja": "przywroc-klucze-ssh", "cel": {}, "tryb": "wykonaj"}, zdalnie.LIMIT_POLECENIA_ZDALNEGO_S)
                komunikat = zdalnie.wynik_zdalny(odpowiedz, ("komunikat", "szczegoly"), ("wiersze",))["komunikat"]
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
            return {"komunikat": "Połączenia działają albo nie mają automatycznej naprawy — nic nie zmieniono.", "wiersze": dziennik_krokow,
                    "szczegoly": {"naprawione": 0, "bez_poprawy": 0}}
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
        return {"komunikat": komunikat, "wiersze": dziennik_krokow, "szczegoly": {"naprawione": len(naprawione), "bez_poprawy": len(nadal)}}

    # --- wspólne -------------------------------------------------------------------------------

    def _rozbierz_zadanie(self, zadanie: dict[str, Any]) -> tuple[str, str, dict[str, Any]]:
        serwer, akcja = zadanie.get("serwer"), zadanie.get("akcja")
        if not isinstance(serwer, str) or not isinstance(akcja, str):
            raise zle_zadanie("Żądanie musi zawierać serwer i akcję.")
        if akcja not in AKCJE:
            raise BladAkcji("akcja-nieznana", "Nieznana akcja.")
        if akcja in AKCJE_ODCZYTU:
            raise zle_zadanie("To czynność tylko do odczytu: nie wymaga potwierdzenia.")
        if serwer != self.ustawienia.serwer and self.ustawienia.sasiad(serwer) is None:
            raise BladAkcji("serwer-nieznany", f"Nie znam serwera {serwer}.")
        return serwer, akcja, WALIDATORY_CELU[akcja](zadanie.get("cel"))

    def _zapisz(self, poziom: str, zdarzenie: str, akcja: str, serwer: str, cel: dict[str, Any], zrodlo: str,
                wynik: str, komunikat: str | None = None, zlecenie: str | None = None) -> None:
        _dziennik().akcja(poziom, akcja=akcja, serwer=serwer, cel=cel, zrodlo=zrodlo, wynik=wynik, zdarzenie=zdarzenie,
                       komunikat=komunikat, zlecenie=zlecenie)

    @staticmethod
    def _sekret_zadania(akcja: str, cel: dict[str, Any], wartosc: Any) -> str | None:
        """Sekret żądania (np. nowe hasło konta) przyjmują wyłącznie akcje, które go wymagają; komunikaty błędów nigdy go nie powtarzają."""
        walidator = rejestr.SEKRETY.get(akcja)
        if walidator is None:
            if wartosc is not None:
                raise zle_zadanie("Ta akcja nie przyjmuje dodatkowych danych.")
            return None
        return walidator(cel, wartosc)

    def _wspolpracownicy(self) -> Wspolpracownicy:
        """Komplet obiektów tej instancji dla modułów akcji domen; czytany z bieżących atrybutów, więc podmiana `dostep`, `spij` itd. działa od razu."""
        return Wspolpracownicy(
            dostep=self.dostep, sasiedzi=self.sasiedzi, starty_maszyn=self.starty_maszyn, sondy_polaczen=self.sondy_polaczen, spij=self.spij,
            sciezka_zrzutu_pamieci=self.sciezka_zrzutu_pamieci, blokada_aktualizacji=self._start_aktualizacji, w_toku=self._w_toku,
            blokada_uslug=self._blokada_uslug, uslugi_w_toku=self._uslugi_w_toku, zapisz=self._zapisz, nowy_kontekst=self._kontekst,
            restartuj_usluge=lambda k, jednostka: str(zarzadzanie_uslugami.wykonaj(k, zarzadzanie_uslugami.RESTART, jednostka, self.spij)["komunikat"]),
            przywroc_klucze_zdalnie=partial(zdalnie.przywroc_klucze_zdalnie, self.sasiedzi),
        )

    def _kontekst(self) -> Kontekst:
        k = KontekstAkcji(self.ustawienia, self.poprzednia, wykonawca=self.wykonawca, korzen=self.korzen, wspolpracownicy=self._wspolpracownicy())
        k.zrodlo_zadania, k.sekret_zadania = ZRODLO_ZADANIA.get(), SEKRET_ZADANIA.get()
        k.polecenie_sasiada = self.sasiedzi.wyslij_polecenie
        sesje.podlacz(k)
        return k

    def przygotuj_lokalnie(self, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
        przygotowanie = {
            **{akcja: self._przygotowanie_uslugi(akcja) for akcja in zarzadzanie_uslugami.AKCJE_USLUG},
            polaczenia.AKCJA_NAPRAWY: self._przygotuj_naprawe_polaczen,
            **{a: partial(self._przygotuj_zadanie, a) for a in akcje_zadan.AKCJE_ZADAN},
            **{a: partial(self._przygotuj_zarzadzanie, a) for a in rejestr.MODULY},
        }[akcja]
        try:
            return przygotowanie(cel)
        except BladBrakuWzorca as blad:
            raise BladAkcji("cel-niedozwolony", str(blad)) from blad
        except BladZrodla as blad:
            raise BladAkcji("blad-wykonania", str(blad)) from blad

    def wykonaj_lokalnie(self, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
        wykonanie = {
            **{akcja: self._wykonanie_uslugi(akcja) for akcja in zarzadzanie_uslugami.AKCJE_USLUG},
            polaczenia.AKCJA_TESTU: lambda cel: {"komunikat": "Sprawdzono połączenia.", "szczegoly": self.polaczenia_lokalnie(cel.get("polaczenie"))},
            polaczenia.AKCJA_NAPRAWY: self._napraw_polaczenia,
            **{a: partial(self._wykonaj_zadanie, a) for a in akcje_zadan.AKCJE_ZADAN},
            **{a: partial(self._wykonaj_zarzadzanie, a) for a in rejestr.MODULY},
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

    # --- zakończenie procesu -------------------------------------------------------------------

    # --- pozostałości po sesjach ---------------------------------------------------------------

    def porzadek_serwera(self, serwer: str) -> dict[str, Any]:
        """Odczyt porządku procesów wskazanego serwera (bez tokenu i potwierdzenia, bez wpisu w dzienniku napraw)."""
        if serwer == self.ustawienia.serwer:
            try:
                return procesy_akcje.porzadek_procesow(self._kontekst())
            except BladZrodla as blad:
                raise BladAkcji("blad-wykonania", str(blad)) from blad
        return zdalnie.odczyt_zdalny(self.sasiedzi, self.ustawienia, serwer, "porzadek-procesow")

    # --- usługi systemd ------------------------------------------------------------------------

    def _przygotowanie_uslugi(self, akcja: str) -> Callable[[dict[str, Any]], dict[str, Any]]:
        def przygotuj(cel: dict[str, Any]) -> dict[str, Any]:
            try:
                p = zarzadzanie_uslugami.przygotuj(self._kontekst(), akcja, cel["jednostka"], self.ustawienia.serwer)
            except BladZrodla as blad:
                raise BladAkcji("blad-wykonania", str(blad)) from blad
            return opis_z_pol(p.opis, p.ostrzezenia, p.ryzyko, p.ryzyko_powod, p.odwracalne, p.cofniecie, p.szczegoly, p.krytyczne)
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

    # --- maszyny wirtualne ---------------------------------------------------------------------

    # --- zadania zaplanowane -------------------------------------------------------------------

    def _przygotuj_zadanie(self, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
        dane = akcje_zadan.przygotuj(self._kontekst(), akcja, cel)
        return opis_z_pol(
            dane["opis"], dane["ostrzezenia"], dane["ryzyko"], dane["ryzyko_powod"], dane["odwracalne"], dane["cofniecie"], dane["szczegoly"],
            krytyczne=dane.get("krytyczne"),
        )

    def _wykonaj_zadanie(self, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
        return akcje_zadan.wykonaj(self._kontekst(), akcja, cel)

    # --- zarządzanie serwerem: konta, zapora, kontenery, Caddy ---------------------------------

    def _przygotuj_zarzadzanie(self, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
        return opis_z_pol(*rejestr.przygotuj(self._kontekst(), self.ustawienia, akcja, cel))

    def _wykonaj_zarzadzanie(self, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
        return rejestr.wykonaj(self._kontekst(), self.ustawienia, akcja, cel)

    # --- aktualizacje systemu ------------------------------------------------------------------

    # --- restart serwera -----------------------------------------------------------------------

    # --- dostęp: klucze SSH, ustawienia sshd, tunel ----------------------------------------------

