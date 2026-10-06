"""Logowanie dwuetapowe właściciela: hasło, a potem klucz dostępu (Windows Hello, odcisk palca) albo kod z e-maila.

Klucz dostępu działa tylko pod adresem publicznym strony (wymóg przeglądarek); z pliku na dysku i z adresów
w sieci prywatnej drugim krokiem jest kod z e-maila. Logowanie kodem i dodanie urządzenia wysyłają właścicielowi
powiadomienie — to sygnał, gdyby ktoś inny znał hasło.
"""

import time
from typing import Any

from . import klucze_dostepu
from .dziennik import dziennik
from .kontekst import czas_lokalny
from .poczta import Poczta
from .profil import Profil, maska_email
from .ustawienia import Ustawienia
from .uwierzytelnianie import BEZCZYNNOSC_SESJI_S, BladAkcji, Uwierzytelnianie


def _zle_zadanie(komunikat: str) -> BladAkcji:
    return BladAkcji("zle-zadanie", komunikat)


class Logowanie:
    def __init__(self, ustawienia: Ustawienia, uwierzytelnianie: Uwierzytelnianie, profil: Profil, poczta: Poczta) -> None:
        self.ustawienia = ustawienia
        self.uw = uwierzytelnianie
        self.profil = profil
        self.poczta = poczta

    def _klucze_dostepne(self, pochodzenie: str | None) -> bool:
        return bool(self.ustawienia.adres_publiczny) and pochodzenie == self.ustawienia.adres_publiczny

    def _zdarzenie(self, poziom: str, zdarzenie: str, zrodlo: str, wynik: str, komunikat: str | None = None) -> None:
        dziennik.akcja(poziom, zdarzenie=zdarzenie, zrodlo=zrodlo, wynik=wynik, komunikat=komunikat)

    def _powiadom(self, temat: str, tresc: str) -> None:
        """Powiadomienie bezpieczeństwa; jego błąd nie blokuje logowania (zostaje wpis w dzienniku)."""
        email = self.profil.email
        if not email or not self.poczta.dostepna:
            return
        try:
            self.poczta.wyslij(email, temat, tresc)
        except BladAkcji as blad:
            dziennik.blad_zrodla("poczta-powiadomienie", blad)

    # --- krok 1: hasło ---------------------------------------------------------------------------

    def zaloguj(self, zadanie: dict[str, Any], zrodlo: str, pochodzenie: str | None) -> dict[str, Any]:
        haslo = zadanie.get("haslo")
        try:
            if not isinstance(haslo, str):
                raise _zle_zadanie("Żądanie musi zawierać hasło.")
            self.uw.sprawdz_blokady(zrodlo)
            dostepne, powod, kod = self.uw.dostepnosc()
            if not dostepne:
                raise BladAkcji(kod or "akcje-niedostepne", powod or "Logowanie jest wyłączone.")
            token = self.uw.rozpocznij_logowanie(haslo, zrodlo)
        except BladAkcji as blad:
            self._zdarzenie("ostrzezenie", "logowanie", zrodlo, f"odmowa:{blad.kod}", blad.komunikat)
            raise
        self._zdarzenie("info", "logowanie", zrodlo, "haslo-ok", "Hasło poprawne, czeka na drugi krok.")
        klucze = self.profil.klucze()
        opcje = None
        if klucze and self._klucze_dostepne(pochodzenie):
            opcje = klucze_dostepu.opcje_logowania(self.ustawienia.rp_id, self.uw.wyzwanie_logowania(token, zrodlo), klucze)
        return {
            "ok": True, "krok": "drugi", "logowanie": token, "klucz_dostepu": opcje,
            "kod_email": self.poczta.dostepna and bool(self.profil.email), "email": maska_email(self.profil.email),
        }

    # --- krok 2a: klucz dostępu --------------------------------------------------------------------

    def zaloguj_kluczem(self, zadanie: dict[str, Any], zrodlo: str, pochodzenie: str | None) -> dict[str, Any]:
        token, odpowiedz = zadanie.get("logowanie"), zadanie.get("odpowiedz")
        try:
            if not self._klucze_dostepne(pochodzenie):
                raise BladAkcji("klucz-niepoprawny", "Klucz dostępu działa tylko pod adresem " + str(self.ustawienia.adres_publiczny) + ".")
            wyzwanie = self.uw.odbierz_wyzwanie_logowania(token, zrodlo)
            zapisany = self.profil.urzadzenie(odpowiedz.get("id")) if isinstance(odpowiedz, dict) else None
            if zapisany is None:
                raise BladAkcji("klucz-niepoprawny", "To urządzenie nie jest dodane do profilu. Zaloguj się kodem z e-maila.")
            licznik = klucze_dostepu.zweryfikuj_logowanie(odpowiedz, wyzwanie, self.ustawienia.rp_id, self.ustawienia.adres_publiczny, zapisany)
            self.profil.uzyto(zapisany["id"], licznik)
            sesja = self.uw.zakoncz_logowanie(token, zrodlo)
        except BladAkcji as blad:
            self._zdarzenie("ostrzezenie", "logowanie", zrodlo, f"odmowa:{blad.kod}", blad.komunikat)
            raise
        self._zdarzenie("info", "logowanie", zrodlo, "ok", f"Zalogowano kluczem dostępu „{zapisany['nazwa']}”.")
        return {"ok": True, "sesja": sesja, "bezczynnosc_s": BEZCZYNNOSC_SESJI_S}

    # --- krok 2b: kod z e-maila --------------------------------------------------------------------

    def wyslij_kod(self, zadanie: dict[str, Any], zrodlo: str) -> dict[str, Any]:
        email = self.profil.email
        try:
            if not email or not self.poczta.dostepna:
                raise BladAkcji("poczta-niedostepna", "Logowanie kodem z e-maila nie jest skonfigurowane.")
            kod = self.uw.nowy_kod(zadanie.get("logowanie"), zrodlo)
            self.poczta.wyslij(email, f"Kod logowania: {kod}", (
                f"Kod logowania do strony stanu serwerów Danaco: {kod}\n\n"
                f"Kod jest ważny 10 minut. Logowanie z adresu {zrodlo}.\n"
                "Jeśli to nie Ty, ktoś zna Twoje hasło — zmień je w profilu po zalogowaniu.\n"
            ))
        except BladAkcji as blad:
            self._zdarzenie("ostrzezenie", "kod-email", zrodlo, f"odmowa:{blad.kod}", blad.komunikat)
            raise
        self._zdarzenie("info", "kod-email", zrodlo, "ok", "Wysłano kod logowania.")
        return {"ok": True, "email": maska_email(email)}

    def zaloguj_kodem(self, zadanie: dict[str, Any], zrodlo: str) -> dict[str, Any]:
        token = zadanie.get("logowanie")
        try:
            self.uw.sprawdz_kod(token, zrodlo, zadanie.get("kod"))
            sesja = self.uw.zakoncz_logowanie(token, zrodlo)
        except BladAkcji as blad:
            self._zdarzenie("ostrzezenie", "logowanie", zrodlo, f"odmowa:{blad.kod}", blad.komunikat)
            raise
        self._zdarzenie("info", "logowanie", zrodlo, "ok", "Zalogowano kodem z e-maila.")
        self._powiadom("Logowanie kodem z e-maila", (
            f"Ktoś zalogował się na stronie stanu serwerów Danaco hasłem i kodem z e-maila "
            f"({czas_lokalny(time.time(), '%d.%m.%Y %H:%M')}, adres {zrodlo}).\n\n"
            "Jeśli to nie Ty, zmień hasło i usuń nieznane urządzenia w profilu.\n"
        ))
        return {"ok": True, "sesja": sesja, "bezczynnosc_s": BEZCZYNNOSC_SESJI_S}

    # --- dodanie urządzenia (zalogowany) -----------------------------------------------------------

    def opcje_urzadzenia(self, sesja: str | None, zrodlo: str, pochodzenie: str | None) -> dict[str, Any]:
        if not self._klucze_dostepne(pochodzenie):
            raise BladAkcji("klucz-niepoprawny", "Urządzenie można dodać tylko pod adresem " + str(self.ustawienia.adres_publiczny) + ".")
        wyzwanie = self.uw.wyzwanie_rejestracji(sesja, zrodlo)
        return {"ok": True, "opcje": klucze_dostepu.opcje_rejestracji(self.ustawienia.rp_id, wyzwanie, self.profil.email or "wlasciciel", self.profil.klucze())}

    def dodaj_urzadzenie(self, zadanie: dict[str, Any], sesja: str | None, zrodlo: str, pochodzenie: str | None) -> dict[str, Any]:
        try:
            if not self._klucze_dostepne(pochodzenie):
                raise BladAkcji("klucz-niepoprawny", "Urządzenie można dodać tylko pod adresem " + str(self.ustawienia.adres_publiczny) + ".")
            wyzwanie = self.uw.odbierz_wyzwanie_rejestracji(sesja, zrodlo)
            klucz = klucze_dostepu.zweryfikuj_rejestracje(zadanie.get("odpowiedz"), wyzwanie, self.ustawienia.rp_id, self.ustawienia.adres_publiczny)
            try:
                wpis = self.profil.dodaj_urzadzenie(klucz, zadanie.get("nazwa") or "")
            except ValueError as blad:
                raise BladAkcji("klucz-niepoprawny", "Profil ma już najwięcej urządzeń. Usuń nieużywane w profilu.") from blad
        except BladAkcji as blad:
            self._zdarzenie("ostrzezenie", "urzadzenie", zrodlo, f"odmowa:{blad.kod}", blad.komunikat)
            raise
        self._zdarzenie("info", "urzadzenie", zrodlo, "ok", f"Dodano urządzenie „{wpis['nazwa']}”.")
        self._powiadom("Dodano urządzenie do logowania", (
            f"Do profilu na stronie stanu serwerów Danaco dodano urządzenie „{wpis['nazwa']}” "
            f"({czas_lokalny(time.time(), '%d.%m.%Y %H:%M')}, adres {zrodlo}).\n\n"
            "Jeśli to nie Ty, usuń je w profilu i zmień hasło.\n"
        ))
        return {"ok": True, "urzadzenie": {"id": wpis["id"], "nazwa": wpis["nazwa"], "dodano": wpis["dodano"]}}
