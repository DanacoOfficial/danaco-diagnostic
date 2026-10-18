"""Logowanie dwuetapowe właściciela: hasło, a potem klucz dostępu (Windows Hello, odcisk palca) albo kod z e-maila.

Klucz dostępu działa tylko pod adresem publicznym strony (wymóg przeglądarek); z pliku na dysku i z adresów
w sieci prywatnej drugim krokiem jest kod z e-maila. Logowanie kodem i dodanie urządzenia wysyłają właścicielowi
powiadomienie — to sygnał, gdyby ktoś inny znał hasło.
"""

import time
from typing import Any

from ...dziennik import dziennik
from ...kontekst import czas_lokalny
from ...poczta import Poczta
from ...ustawienia import EMAIL, Ustawienia
from ...wiadomosci import Wiadomosc, zbuduj
from . import adresy_wlasciciela, klucze_dostepu
from .profil import Profil, maska_email
from .uwierzytelnianie import BEZCZYNNOSC_SESJI_S, LIMIT_BLEDNYCH_HASEL, BladAkcji, Uwierzytelnianie

UWAGA_OBCY = "Jeśli to nie Ty, ktoś zna Twoje hasło: zmień je w profilu i usuń nieznane urządzenia."
RODZAJE_UWIERZYTELNIACZA = ("platform", "cross-platform")


def _zle_zadanie(komunikat: str) -> BladAkcji:
    return BladAkcji("zle-zadanie", komunikat)


class Logowanie:
    def __init__(self, ustawienia: Ustawienia, uwierzytelnianie: Uwierzytelnianie, profil: Profil, poczta: Poczta) -> None:
        self.ustawienia = ustawienia
        self.uw = uwierzytelnianie
        self.profil = profil
        self.poczta = poczta
        uwierzytelnianie.po_zablokowaniu = self._powiadom_o_blokadzie

    def _klucze_dostepne(self, pochodzenie: str | None) -> bool:
        return bool(self.ustawienia.adres_publiczny) and pochodzenie == self.ustawienia.adres_publiczny

    def _zdarzenie(self, poziom: str, zdarzenie: str, zrodlo: str, wynik: str, komunikat: str | None = None) -> None:
        dziennik.akcja(poziom, zdarzenie=zdarzenie, zrodlo=zrodlo, wynik=wynik, komunikat=komunikat)

    @staticmethod
    def _opis_odmowy(blad: BladAkcji, odpowiedz: Any = None) -> str:
        """Komunikat do dziennika. Przy odrzuconym potwierdzeniu tożsamości dopisuje flagi uwierzytelniacza i jego rodzaj,
        żeby w dzienniku było widać, co urządzenie faktycznie przekazało."""
        flagi = blad.dodatkowe.get("flagi")
        if flagi is None:
            return blad.komunikat
        rodzaj = odpowiedz.get("rodzaj") if isinstance(odpowiedz, dict) else None
        return f"{blad.komunikat} Flagi uwierzytelniacza: 0x{flagi:02x}, rodzaj: {rodzaj if rodzaj in RODZAJE_UWIERZYTELNIACZA else 'nieznany'}."

    @staticmethod
    def _kiedy() -> str:
        return czas_lokalny(time.time(), "%d.%m.%Y, godz. %H:%M") or ""

    def _zapamietaj_adres(self, zrodlo: str) -> None:
        """Adres pełnego logowania to ruch własny w statystykach odwiedzin; błąd zapisu nie przerywa logowania."""
        if not self.ustawienia.odwiedziny.pomijaj_adresy_logowania:
            return
        try:
            adresy_wlasciciela.dopisz(self.ustawienia.katalog_odwiedzin, zrodlo)
        except OSError as blad:
            dziennik.blad_zrodla("odwiedziny-adresy-wlasciciela", blad)

    def _powiadom(self, wiadomosc: Wiadomosc, email: str | None = None) -> None:
        """Powiadomienie bezpieczeństwa; jego błąd nie blokuje logowania (zostaje wpis w dzienniku)."""
        email = email or self.profil.email
        if not email or not self.poczta.dostepna:
            return
        try:
            self.poczta.wyslij(email, wiadomosc)
        except BladAkcji as blad:
            dziennik.blad_zrodla("poczta-powiadomienie", blad)

    def _powiadom_o_blokadzie(self, bilet: str, adresy: list[str]) -> None:
        adres = self.ustawienia.adres_publiczny
        akapity = [f"Na stronie stanu serwerów wpisano {LIMIT_BLEDNYCH_HASEL} razy z rzędu błędne hasło ({self._kiedy()}, "
                   f"adresy: {', '.join(adresy)}). Logowanie hasłem jest zablokowane, dopóki nie ustawisz nowego hasła."]
        if adres:
            akapity.append("Link działa 24 godziny i tylko raz. Później użyj „Nie pamiętam hasła” na stronie logowania.")
        else:
            akapity.append("Ustaw nowe hasło przez „Nie pamiętam hasła” na stronie logowania albo poleceniem /haslo-ustaw w sesji Claude.")
        self._powiadom(zbuduj("Logowanie zablokowane — ustaw nowe hasło", "Logowanie zablokowane", akapity,
                              przycisk=("Ustaw nowe hasło", f"{adres}/?reset={bilet}") if adres else None,
                              uwaga="Jeśli to nie Ty wpisywałeś hasło, ktoś je zgaduje — ustaw nowe, mocne hasło."))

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
            sesja = self.uw.zakoncz_logowanie(token, zrodlo, f"Klucz dostępu: {zapisany['nazwa']}")
        except BladAkcji as blad:
            self._zdarzenie("ostrzezenie", "logowanie", zrodlo, f"odmowa:{blad.kod}", self._opis_odmowy(blad, odpowiedz))
            raise
        self._zdarzenie("info", "logowanie", zrodlo, "ok", f"Zalogowano kluczem dostępu „{zapisany['nazwa']}”.")
        self._zapamietaj_adres(zrodlo)
        return {"ok": True, "sesja": sesja, "bezczynnosc_s": BEZCZYNNOSC_SESJI_S}

    # --- krok 2b: kod z e-maila --------------------------------------------------------------------

    def wyslij_kod(self, zadanie: dict[str, Any], zrodlo: str) -> dict[str, Any]:
        email = self.profil.email
        try:
            if not email or not self.poczta.dostepna:
                raise BladAkcji("poczta-niedostepna", "Logowanie kodem z e-maila nie jest skonfigurowane.")
            token = zadanie.get("logowanie")
            reset = self.uw.czy_reset(token, zrodlo)
            if reset:
                # Przed `nowy_kod`: odmowa nie może unieważnić kodu z e-maila, który już poszedł.
                self.uw.sprawdz_odstep_emaila_resetu(email)
            kod = self.uw.nowy_kod(token, zrodlo)
            if reset:
                wiadomosc = zbuduj(f"Kod zmiany hasła: {kod}", "Zmiana zapomnianego hasła",
                                   ["Wpisz ten kod na stronie, żeby ustawić nowe hasło. Kod jest ważny 10 minut.", f"Prośba z adresu {zrodlo}."],
                                   kod=kod, uwaga="Jeśli to nie Ty, nie rób nic — bez kodu nikt nie zmieni hasła.")
            else:
                wiadomosc = zbuduj(f"Kod logowania: {kod}", "Kod logowania",
                                   ["Wpisz ten kod na stronie, żeby się zalogować. Kod jest ważny 10 minut.", f"Logowanie z adresu {zrodlo}."],
                                   kod=kod, uwaga=UWAGA_OBCY)
            self.poczta.wyslij(email, wiadomosc)
            if reset:
                self.uw.odnotuj_email_resetu(email)
        except BladAkcji as blad:
            self._zdarzenie("ostrzezenie", "kod-email", zrodlo, f"odmowa:{blad.kod}", blad.komunikat)
            raise
        self._zdarzenie("info", "kod-email", zrodlo, "ok", "Wysłano kod logowania.")
        return {"ok": True, "email": maska_email(email)}

    def zaloguj_kodem(self, zadanie: dict[str, Any], zrodlo: str) -> dict[str, Any]:
        token = zadanie.get("logowanie")
        try:
            self.uw.sprawdz_kod(token, zrodlo, zadanie.get("kod"))
            sesja = self.uw.zakoncz_logowanie(token, zrodlo, "Kod z e-maila")
        except BladAkcji as blad:
            self._zdarzenie("ostrzezenie", "logowanie", zrodlo, f"odmowa:{blad.kod}", blad.komunikat)
            raise
        self._zdarzenie("info", "logowanie", zrodlo, "ok", "Zalogowano kodem z e-maila.")
        self._zapamietaj_adres(zrodlo)
        self._powiadom(zbuduj("Logowanie kodem z e-maila", "Nowe logowanie",
                              [f"Zalogowano się hasłem i kodem z e-maila: {self._kiedy()}, adres {zrodlo}."], uwaga=UWAGA_OBCY))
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
            odpowiedz = zadanie.get("odpowiedz")
            rodzaj = odpowiedz.get("rodzaj") if isinstance(odpowiedz, dict) else None
            klucz["rodzaj"] = rodzaj if rodzaj in RODZAJE_UWIERZYTELNIACZA else None
            try:
                wpis = self.profil.dodaj_urzadzenie(klucz, zadanie.get("nazwa") or "")
            except ValueError as blad:
                raise BladAkcji("klucz-niepoprawny", "Profil ma już najwięcej urządzeń. Usuń nieużywane w profilu.") from blad
        except BladAkcji as blad:
            self._zdarzenie("ostrzezenie", "urzadzenie", zrodlo, f"odmowa:{blad.kod}", self._opis_odmowy(blad, zadanie.get("odpowiedz")))
            raise
        self._zdarzenie("info", "urzadzenie", zrodlo, "ok", f"Dodano urządzenie „{wpis['nazwa']}”.")
        self._powiadom(zbuduj("Dodano urządzenie do logowania", "Nowe urządzenie",
                              [f"Do profilu dodano urządzenie „{wpis['nazwa']}”: {self._kiedy()}, adres {zrodlo}."], uwaga=UWAGA_OBCY))
        return {"ok": True, "urzadzenie": {"id": wpis["id"], "nazwa": wpis["nazwa"], "dodano": wpis["dodano"]}}

    # --- profil (zalogowany) -----------------------------------------------------------------------

    def widok_profilu(self, sesja: str | None, zrodlo: str, pochodzenie: str | None) -> dict[str, Any]:
        dane = self.profil.odczyt()
        return {
            "ok": True, "email": dane.get("email"),
            "urzadzenia": [{"id": u["id"], "nazwa": u["nazwa"], "dodano": u.get("dodano"), "ostatnio": u.get("ostatnio"),
                            "synchronizowany": u.get("synchronizowany"), "rodzaj": u.get("rodzaj")} for u in dane["urzadzenia"]],
            "sesje": self.uw.lista_sesji(sesja), "dodawanie_urzadzen": self._klucze_dostepne(pochodzenie),
        }

    def zmien_haslo(self, zadanie: dict[str, Any], sesja: str | None, zrodlo: str) -> dict[str, Any]:
        try:
            if not isinstance(zadanie.get("obecne"), str) or not isinstance(zadanie.get("nowe"), str):
                raise _zle_zadanie("Żądanie musi zawierać obecne i nowe hasło.")
            self.uw.sprawdz_haslo(zadanie["obecne"], zrodlo)
            self.uw.ustaw_haslo(zadanie["nowe"])
            wylogowane = self.uw.wyloguj_inne(sesja)
        except BladAkcji as blad:
            self._zdarzenie("ostrzezenie", "zmiana-hasla", zrodlo, f"odmowa:{blad.kod}", blad.komunikat)
            raise
        self._zdarzenie("uwaga", "zmiana-hasla", zrodlo, "ok", f"Hasło właściciela zmienione; wylogowano inne sesje: {wylogowane}.")
        self._powiadom(zbuduj("Hasło zostało zmienione", "Zmiana hasła",
                              [f"Hasło właściciela zmieniono w profilu: {self._kiedy()}, adres {zrodlo}.",
                               "Nowe hasło obowiązuje też w sesjach Claude. Pozostałe zalogowane urządzenia zostały wylogowane."],
                              uwaga="Jeśli to nie Ty, natychmiast ustaw nowe hasło przez „Nie pamiętam hasła” na stronie logowania."))
        return {"ok": True, "wylogowane": wylogowane}

    def kod_nowego_emaila(self, zadanie: dict[str, Any], sesja: str | None, zrodlo: str) -> dict[str, Any]:
        email = str(zadanie.get("email") or "").strip()
        try:
            if not EMAIL.match(email):
                raise _zle_zadanie("Wpisz poprawny adres e-mail.")
            if not self.poczta.dostepna:
                raise BladAkcji("poczta-niedostepna", "Wysyłka poczty nie jest skonfigurowana.")
            kod = self.uw.kod_zmiany_email(sesja, zrodlo, email)
            self.poczta.wyslij(email, zbuduj(f"Kod potwierdzenia adresu: {kod}", "Potwierdź nowy adres",
                                             ["Wpisz ten kod w profilu, żeby kody logowania i zmiany hasła przychodziły na ten adres. Kod jest ważny 10 minut."], kod=kod))
        except BladAkcji as blad:
            self._zdarzenie("ostrzezenie", "zmiana-email", zrodlo, f"odmowa:{blad.kod}", blad.komunikat)
            raise
        return {"ok": True, "email": maska_email(email)}

    def potwierdz_email(self, zadanie: dict[str, Any], sesja: str | None, zrodlo: str) -> dict[str, Any]:
        stary = self.profil.email
        try:
            nowy = self.uw.potwierdz_email(sesja, zrodlo, zadanie.get("kod"))
            self.profil.ustaw_email(nowy)
        except BladAkcji as blad:
            self._zdarzenie("ostrzezenie", "zmiana-email", zrodlo, f"odmowa:{blad.kod}", blad.komunikat)
            raise
        self._zdarzenie("uwaga", "zmiana-email", zrodlo, "ok", f"Adres e-mail właściciela zmieniony na {maska_email(nowy)}.")
        if stary and stary != nowy:
            self._powiadom(zbuduj("Zmieniono adres e-mail", "Zmiana adresu e-mail",
                                  [f"Kody logowania i zmiany hasła będą przychodzić na {maska_email(nowy)}: {self._kiedy()}, adres {zrodlo}."],
                                  uwaga=UWAGA_OBCY), email=stary)
        return {"ok": True, "email": nowy}

    def usun_urzadzenie(self, zadanie: dict[str, Any], zrodlo: str) -> dict[str, Any]:
        wpis = self.profil.usun_urzadzenie(zadanie.get("id"))
        if wpis is None:
            raise BladAkcji("nie-ma", "Takiego urządzenia nie ma w profilu.")
        self._zdarzenie("uwaga", "urzadzenie", zrodlo, "usuniete", f"Usunięto urządzenie „{wpis['nazwa']}”.")
        return {"ok": True}

    def wyloguj_sesje(self, zadanie: dict[str, Any], zrodlo: str) -> dict[str, Any]:
        if not self.uw.wyloguj_po_identyfikatorze(zadanie.get("id")):
            raise BladAkcji("nie-ma", "Ta sesja już się zakończyła.")
        self._zdarzenie("info", "wylogowanie", zrodlo, "ok", "Wylogowano inne urządzenie z profilu.")
        return {"ok": True}

    # --- zapomniane hasło --------------------------------------------------------------------------

    def rozpocznij_reset(self, zrodlo: str, pochodzenie: str | None) -> dict[str, Any]:
        """Kod na adres z profilu; gdy profil ma urządzenia, nowe hasło wymaga też twarzy lub odcisku palca. Odmowy, które nie zależą
        od limitów (poczta, pochodzenie, odstęp e-maili), idą przed `uw.rozpocznij_reset`, żeby nie zużywały puli resetów (3 na godzinę z adresu)."""
        try:
            if not self.profil.email or not self.poczta.dostepna:
                raise BladAkcji("poczta-niedostepna", "Zmiana hasła przez e-mail nie jest skonfigurowana.")
            klucze = self.profil.klucze()
            if klucze and not self._klucze_dostepne(pochodzenie):
                raise BladAkcji("klucz-niepoprawny", f"Zapomniane hasło zmienisz pod adresem {self.ustawienia.adres_publiczny} na urządzeniu dodanym do profilu.")
            self.uw.sprawdz_odstep_emaila_resetu(self.profil.email)
            token = self.uw.rozpocznij_reset(zrodlo)
            opcje = klucze_dostepu.opcje_logowania(self.ustawienia.rp_id, self.uw.wyzwanie_logowania(token, zrodlo), klucze) if klucze else None
            self.wyslij_kod({"logowanie": token}, zrodlo)
        except BladAkcji as blad:
            self._zdarzenie("ostrzezenie", "reset-hasla", zrodlo, f"odmowa:{blad.kod}", blad.komunikat)
            raise
        self._zdarzenie("uwaga", "reset-hasla", zrodlo, "kod-wyslany", "Prośba o zmianę zapomnianego hasła.")
        return {"ok": True, "logowanie": token, "klucz_dostepu": opcje, "email": maska_email(self.profil.email)}

    def uzyj_biletu(self, zadanie: dict[str, Any], zrodlo: str, pochodzenie: str | None) -> dict[str, Any]:
        """Link z e-maila o blokadzie: od razu formularz nowego hasła, bez kodu (z twarzą lub odciskiem, gdy profil ma urządzenia)."""
        try:
            token = self.uw.uzyj_biletu(zadanie.get("bilet"), zrodlo)
            klucze = self.profil.klucze()
            if klucze and not self._klucze_dostepne(pochodzenie):
                raise BladAkcji("klucz-niepoprawny", f"Nowe hasło ustawisz pod adresem {self.ustawienia.adres_publiczny} na urządzeniu dodanym do profilu.")
            opcje = klucze_dostepu.opcje_logowania(self.ustawienia.rp_id, self.uw.wyzwanie_logowania(token, zrodlo), klucze) if klucze else None
        except BladAkcji as blad:
            self._zdarzenie("ostrzezenie", "reset-hasla", zrodlo, f"odmowa:{blad.kod}", blad.komunikat)
            raise
        self._zdarzenie("uwaga", "reset-hasla", zrodlo, "link", "Otwarto link zmiany hasła z e-maila o blokadzie.")
        return {"ok": True, "logowanie": token, "klucz_dostepu": opcje, "bez_kodu": True}

    def ustaw_zapomniane(self, zadanie: dict[str, Any], zrodlo: str, pochodzenie: str | None) -> dict[str, Any]:
        token = zadanie.get("logowanie")
        try:
            if not self.uw.czy_reset(token, zrodlo):
                raise BladAkcji("logowanie-wygaslo", "Zacznij zmianę hasła od nowa.")
            self.uw.sprawdz_kod(token, zrodlo, zadanie.get("kod"))
            # Hasło sprawdzane przed kluczem dostępu: błąd w haśle po potwierdzeniu urządzeniem zużywałby jego wyzwanie.
            self.uw.sprawdz_nowe_haslo(zadanie.get("nowe"))
            if self.profil.klucze():
                odpowiedz = zadanie.get("odpowiedz")
                zapisany = self.profil.urzadzenie(odpowiedz.get("id")) if isinstance(odpowiedz, dict) else None
                if zapisany is None or not self._klucze_dostepne(pochodzenie):
                    raise BladAkcji("klucz-niepoprawny", "Potwierdź zmianę twarzą lub odciskiem palca na urządzeniu dodanym do profilu.")
                wyzwanie = self.uw.odbierz_wyzwanie_logowania(token, zrodlo)
                licznik = klucze_dostepu.zweryfikuj_logowanie(odpowiedz, wyzwanie, self.ustawienia.rp_id, self.ustawienia.adres_publiczny, zapisany)
                self.profil.uzyto(zapisany["id"], licznik)
            self.uw.ustaw_haslo(zadanie.get("nowe"))
            self.uw.wyloguj_inne(None)
            sesja = self.uw.zakoncz_logowanie(token, zrodlo, "Reset hasła", reset=True)
        except BladAkcji as blad:
            self._zdarzenie("ostrzezenie", "reset-hasla", zrodlo, f"odmowa:{blad.kod}", self._opis_odmowy(blad, zadanie.get("odpowiedz")))
            raise
        self._zdarzenie("uwaga", "reset-hasla", zrodlo, "ok", "Ustawiono nowe hasło po potwierdzeniu e-mailem.")
        self._powiadom(zbuduj("Ustawiono nowe hasło", "Nowe hasło",
                              [f"Zapomniane hasło zastąpiono nowym: {self._kiedy()}, adres {zrodlo}.",
                               "Nowe hasło obowiązuje też w sesjach Claude. Wszystkie inne urządzenia zostały wylogowane."],
                              uwaga=UWAGA_OBCY))
        return {"ok": True, "sesja": sesja, "bezczynnosc_s": BEZCZYNNOSC_SESJI_S}
