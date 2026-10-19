"""Próbkowanie stanu serwera: zbieranie próbki, zapis `stan.json`, pamięć podręczna odpowiedzi stanu i strony, odświeżenie po akcji i wiek bez postępu.

Próbkowanie nie tworzy współpracowników: dostaje je po kompozycji (`podlacz`), bo część z nich (akcje, asystent) potrzebuje metod próbkowania jako
wywołań zwrotnych, więc musiały powstać wcześniej."""

import json
import threading
import time
from typing import TYPE_CHECKING, Any

from ..domeny.zarzadzanie import dyski_szczegoly
from ..rdzen import pamiec_procesu
from ..rdzen.dziennik import dziennik
from ..rdzen.pliki import zapisz_atomowo
from ..zbieracze import stan as modul_stanu
from .ustawienia_zywe import UstawieniaZywe

if TYPE_CHECKING:
    from .kompozycja import Wspolpracownicy

NAZWA_PLIKU_STANU = "stan.json"
WAZNOSC_PODRECZNEJ_ODPOWIEDZI_S = 1.0
LIMIT_ODSWIEZENIA_KOSZA_S = 20.0
# Prawa pliku stanu: czytają go pozostałe serwery (przez SSH) i narzędzia lokalne (decyzja D-14, bez zmian).
PRAWA_PLIKU_STANU = 0o644


class Probkowanie:
    def __init__(self, ustawienia: UstawieniaZywe, poprzednia: dict[str, Any]) -> None:
        self._ustawienia = ustawienia
        self._poprzednia = poprzednia
        self._wspolpracownicy: Wspolpracownicy | None = None
        self._blokada = threading.Lock()
        self._blokada_probki = threading.Lock()
        self._lokalny: dict[str, Any] | None = None
        self._lokalny_json: bytes | None = None
        self._zbiorczy_json: bytes | None = None
        self._zbiorczy_czas = 0.0
        self._html: bytes | None = None
        self._html_czas = 0.0
        # Od chwili utworzenia (nie od rozruchu systemu): przed pierwszą próbką wiek bez postępu też ma być prawdziwy, inaczej watchdog
        # nie dostałby zgłoszenia, a dziennik — fałszywy wpis o braku postępu.
        self._ostatnia_probka = self._ostatni_postep = time.monotonic()
        # Zbudzenie pętli zbierania po akcji: nowa próbka od razu, bez wstrzymywania odpowiedzi na akcję.
        self.probka_teraz = threading.Event()
        # Pierwsza gotowa próbka: na nią czeka start usługi, żeby strona nie wyszła pusta (zatrzymanie też ją ustawia, żeby start nie czekał na zatrzymaną usługę).
        self.pierwsza_probka = threading.Event()

    def podlacz(self, wspolpracownicy: "Wspolpracownicy") -> None:
        self._wspolpracownicy = wspolpracownicy

    def zglos_zatrzymanie(self) -> None:
        """Zatrzymanie usługi: start, który jeszcze czeka na pierwszą próbkę, nie ma po co czekać dalej."""
        self.pierwsza_probka.set()

    @property
    def wspolpracownicy(self) -> "Wspolpracownicy":
        if self._wspolpracownicy is None:
            raise RuntimeError("Próbkowanie nie dostało współpracowników: kompozycja usługi nie wywołała `podlacz`.")
        return self._wspolpracownicy

    @property
    def lokalny(self) -> dict[str, Any] | None:
        """Ostatnia próbka stanu tego serwera (`None` przed pierwszą)."""
        with self._blokada:
            return self._lokalny

    # --- zbieranie -----------------------------------------------------------------------------

    def zacznij_liczyc_postep_od_teraz(self) -> None:
        """Start usługi: wiek bez postępu liczy się od tej chwili, a nie od utworzenia obiektu."""
        with self._blokada:
            self._ostatnia_probka = self._ostatni_postep = time.monotonic()

    def zglos_postep(self) -> None:
        """Zbieranie coś skończyło (polecenie albo sekcja próbki): watchdog systemd nie ma powodu restartować wolnej, ale żywej usługi."""
        with self._blokada:
            self._ostatni_postep = time.monotonic()

    def wiek_bez_postepu(self) -> float:
        """Sekundy od ostatniej gotowej próbki albo ostatniego postępu zbierania (zależnie od tego, co nowsze); od tego zależy watchdog systemd."""
        with self._blokada:
            return time.monotonic() - max(self._ostatnia_probka, self._ostatni_postep)

    def krok_zbierania(self) -> None:
        """Jeden obrót pętli zbierania."""
        # Zbudzenie zgłoszone w trakcie próbki zostaje: akcja wykonana podczas zbierania dostaje własną próbkę zaraz po tej.
        self.probka_teraz.clear()
        self.probka()

    def probka(self) -> None:
        w = self.wspolpracownicy
        with self._blokada_probki:
            k = w.kontekst_probki(self._ustawienia.aktualne(), self._poprzednia, self.zglos_postep)
            stan = modul_stanu.zbierz_serwer(k, w.trend)
            dyski_szczegoly.sprzatnij_okresowo(k)
            tresc = json.dumps(stan, ensure_ascii=False, separators=(",", ":"))
            zapisz_atomowo(self._ustawienia.aktualne().katalog_stanu / NAZWA_PLIKU_STANU, tresc, PRAWA_PLIKU_STANU)
            with self._blokada:
                self._lokalny, self._lokalny_json = stan, tresc.encode("utf-8")
                self._ostatnia_probka = time.monotonic()
                self._zbiorczy_json = self._html = None
            self.pierwsza_probka.set()
        w.wyniki_maszyn.sprzatnij()
        # Wątki żądań HTTP giną, a ich areny malloc zatrzymują wolną pamięć: bez oddawania jej usługa rosła do limitu jednostki.
        pamiec_procesu.zwolnij_nieuzywana()

    # --- odpowiedzi dla warstwy HTTP i strony --------------------------------------------------

    def stan_lokalny_json(self) -> bytes | None:
        with self._blokada:
            return self._lokalny_json

    def zbiorczy(self) -> dict[str, Any] | None:
        """Stan zbiorczy (ten serwer i sąsiedzi) albo `None` przed pierwszą próbką."""
        with self._blokada:
            lokalny = self._lokalny
        if lokalny is None:
            return None
        w = self.wspolpracownicy
        ustawienia = self._ustawienia.aktualne()
        mozliwe, powod, _ = w.uwierzytelnianie.dostepnosc()
        sasiedzi = {s.serwer: wpis for s in ustawienia.sasiedzi if (wpis := w.sasiedzi.stan(s.serwer)) is not None}
        return modul_stanu.zbiorczy(ustawienia, lokalny, sasiedzi, time.time(), mozliwe, powod)

    def stan_zbiorczy_json(self) -> bytes | None:
        with self._blokada:
            if self._zbiorczy_json is not None and time.monotonic() - self._zbiorczy_czas < WAZNOSC_PODRECZNEJ_ODPOWIEDZI_S:
                return self._zbiorczy_json
        stan = self.zbiorczy()
        if stan is None:
            return None
        tresc = json.dumps(stan, ensure_ascii=False).encode("utf-8")
        with self._blokada:
            self._zbiorczy_json, self._zbiorczy_czas = tresc, time.monotonic()
        return tresc

    def strona_html(self) -> bytes | None:
        with self._blokada:
            if self._html is not None and time.monotonic() - self._html_czas < WAZNOSC_PODRECZNEJ_ODPOWIEDZI_S:
                return self._html
        stan = self.zbiorczy()
        if stan is None:
            return None
        try:
            html = self.wspolpracownicy.strona.renderuj(stan).encode("utf-8")
        except Exception as blad:  # noqa: BLE001 — brak szablonu nie może wyłączyć API
            dziennik.blad_zrodla("strona", blad)
            return None
        with self._blokada:
            self._html, self._html_czas = html, time.monotonic()
        return html

    def zapisz_strone(self) -> None:
        """Jeden obrót pętli strony: `index.html` na dysk i sprawdzenie alarmów do powiadomień (tylko na serwerze, który wydaje polecenia)."""
        stan = self.zbiorczy()
        if stan is not None:
            w = self.wspolpracownicy
            w.strona.zapisz(stan)
            if self._ustawienia.aktualne().serwer_wydaje_polecenia:
                w.powiadomienia_alarmow.sprawdz(stan)

    # --- odświeżenie po zmianie ----------------------------------------------------------------

    def po_zmianie(self, serwer: str) -> None:
        """Odświeżenie stanu serwera, na którym wykonano akcję: lokalnego przez zbudzenie pętli zbierania (nowa próbka zaczyna się od razu,
        a odpowiedź na akcję nie czeka ani na bieżącą, ani na nową próbkę), sąsiada przez świeży odczyt jego stanu (on sam zebrał próbkę zaraz
        po wykonaniu). Bez tego widok pokazywałby stary stan do 10 s próbki plus 15 s odpytywania sąsiada."""
        ustawienia = self._ustawienia.aktualne()
        if serwer == ustawienia.serwer:
            self.probka_teraz.set()
            return
        sasiad = ustawienia.sasiad(serwer)
        if sasiad is not None and not sasiad.wylaczony:
            self.wspolpracownicy.sasiedzi.odswiez(sasiad)
            with self._blokada:
                self._zbiorczy_json = self._html = None

    def po_zmianie_kosza(self, serwer: str, czekaj: bool = True) -> None:
        """Przywrócenie, usunięcie z kosza, opróżnienie i usunięcie pliku do kosza idą przez eksplorator, nie przez akcje, a stan kosza mierzy się
        co kilkanaście minut: ta zmiana każe serwerowi z koszem zmierzyć go od razu i zebrać nową próbkę (innemu serwerowi Danaco poleceniem podpisanym).
        Pojedyncze usunięcie pliku (`czekaj` fałsz) nie wstrzymuje odpowiedzi: kosz jest tylko oznaczany jako nieaktualny."""
        w = self.wspolpracownicy
        ustawienia = self._ustawienia.aktualne()
        try:
            if serwer == ustawienia.serwer:
                w.akcje.odswiez_kosz(czekaj)
            elif ustawienia.sasiad(serwer) is not None:
                w.sasiedzi.wyslij_polecenie(serwer, {"akcja": "odswiez-stan-kosza", "cel": {}, "tryb": "wykonaj", "zrodlo_wlasciciela": None}, LIMIT_ODSWIEZENIA_KOSZA_S)
                self.po_zmianie(serwer)
        except Exception as blad:  # noqa: BLE001 — zmiana kosza już się udała; stan nadrobi próbka w tle
            dziennik.blad_zrodla("odswiezenie-kosza", blad)
