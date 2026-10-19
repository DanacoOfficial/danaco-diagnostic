"""Usługa (warstwa 7): fasada łącząca współpracowników (`kompozycja`), próbkowanie stanu (`probka`), wątki (`watki`) i serwery HTTP.

`Usluga.start()` i `Usluga.zatrzymaj()` to jawne listy kroków w kolejności, w jakiej coś od czegoś zależy; przy każdym kroku komentarz mówi, dlaczego stoi w tym
miejscu. Ścieżka `danaco_diagnostic.usluga.Usluga` jest stała: korzystają z niej polecenie `usluga`, testy i próbna usługa testów od początku do końca."""

from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

from ..domeny.pliki import punkty_kopii
from ..rdzen import pamiec_procesu
from ..rdzen.dziennik import dziennik
from ..serwer import SerwerHTTP, SerwerHTTPGniazdo
from ..ustawienia import SCIEZKA_USTAWIEN, Ustawienia
from ..ustawienia import wczytaj as wczytaj_ustawienia
from .kompozycja import NAZWA_PLIKU_SESJI, KontekstSkladania, sprzatnij_proby_hookow, zbuduj
from .probka import LIMIT_ODSWIEZENIA_KOSZA_S, NAZWA_PLIKU_STANU, WAZNOSC_PODRECZNEJ_ODPOWIEDZI_S
from .ustawienia_zywe import UstawieniaZywe
from .watchdog import (
    MAKS_BRAK_POSTEPU_DLA_WATCHDOGA_S,
    MAKS_WIEK_PROBKI_DLA_WATCHDOGA_S,
    PRZERWA_WATCHDOGA_S,
    NasluchSygnalow,
    czekaj_do_konca,
    powiadom_systemd,
)
from .watki import LIMIT_KONCZENIA_WATKOW_S, Petla, Watki

__all__ = [
    "CO_ILE_NADZOR_ZLECEN_S", "CO_ILE_SPRAWDZAC_PUNKTY_KOPII_S", "LIMIT_KONCZENIA_WATKOW_S", "LIMIT_ODMONTOWANIA_PRZY_ZATRZYMANIU_S", "LIMIT_ODSWIEZENIA_KOSZA_S",
    "LIMIT_PIERWSZEJ_PROBKI_S", "MAKS_BRAK_POSTEPU_DLA_WATCHDOGA_S", "MAKS_WIEK_PROBKI_DLA_WATCHDOGA_S", "NAZWA_PLIKU_SESJI", "NAZWA_PLIKU_STANU",
    "ODSTEP_ZAMYKANIA_SERWERA_S", "PRZERWA_SPRZATANIA_S", "PRZERWA_WATCHDOGA_S", "Usluga", "WAZNOSC_PODRECZNEJ_ODPOWIEDZI_S", "powiadom_systemd",
]

ODSTEP_ZAMYKANIA_SERWERA_S = 0.1
# Odmontowanie punktu kopii po bezczynności sprawdza się co minutę: ma być dokładne co do minuty wobec kwadransa bezczynności.
CO_ILE_SPRAWDZAC_PUNKTY_KOPII_S = 60
CO_ILE_NADZOR_ZLECEN_S = 5
# Pliki prób reguł hooków na zapisach rozmów starsze niż doba usuwa się raz na godzinę.
PRZERWA_SPRZATANIA_S = 3600.0
# Start czeka na pierwszą próbkę tak długo, żeby strona nie wyszła pusta, ale nie dłużej: wolny serwer ma wystartować mimo to.
LIMIT_PIERWSZEJ_PROBKI_S = 30.0
# Odmontowanie przy zatrzymaniu mieści się w domyślnym TimeoutStopSec (90 s) razem z kończeniem wątków.
LIMIT_ODMONTOWANIA_PRZY_ZATRZYMANIU_S = 30.0

Krok = tuple[str, Callable[[], object]]


class Usluga:
    def __init__(self, ustawienia: Ustawienia, plik_ustawien: Path = SCIEZKA_USTAWIEN) -> None:
        self.ustawienia_zywe = UstawieniaZywe(ustawienia, partial(wczytaj_ustawienia, plik_ustawien))
        self.watki = Watki()
        self._zatrzymaj = self.watki.zdarzenie_stop
        self.poprzednia: dict[str, Any] = {}
        w = zbuduj(KontekstSkladania(plik_ustawien, self._zatrzymaj, self.zmien_ustawienia, self._katalog_terminala, self.poprzednia), self.ustawienia_zywe)
        # Atrybuty, po które sięga warstwa HTTP i testy: nazwy te same co przed rozbiciem usługi.
        self.wspolpracownicy = w
        self.probkowanie = w.probkowanie
        self.trend = w.trend
        self.uwierzytelnianie = w.uwierzytelnianie
        self.plik_sesji = w.plik_sesji
        self.sasiedzi = w.sasiedzi
        self.akcje = w.akcje
        self.logowanie = w.logowanie
        self.strona = w.strona
        self.pliki = w.pliki
        self.odwiedziny = w.odwiedziny
        self.asystent = w.asystent
        self.podglady_uprawnien = w.podglady_uprawnien
        self.terminale = w.terminale
        self.zarzadzanie_poczta = w.poczta_serwerow
        self.zadania_serwerow = w.zadania_serwerow
        self.odczyty = w.odczyty
        self.wyniki_maszyn = w.wyniki_maszyn
        self.config = w.konfiguracja_code_cli
        self.aplikacja = w.aplikacja
        self.push = w.push
        self.powiadomienia_alarmow = w.powiadomienia_alarmow
        self.dodawanie = w.dodawanie
        self.monitor_stron = w.monitor_stron
        self._serwery: list[SerwerHTTP | SerwerHTTPGniazdo] = []
        self.petle = self._zbuduj_petle()

    @property
    def ustawienia(self) -> Ustawienia:
        return self.ustawienia_zywe.aktualne()

    @ustawienia.setter
    def ustawienia(self, nowe: Ustawienia) -> None:
        self.ustawienia_zywe.podmien(nowe)

    def zmien_ustawienia(self, ustawienia: Ustawienia) -> None:
        """Ustawienia po dodaniu albo usunięciu serwera ze strony, bez ponownego uruchomienia usługi."""
        self.ustawienia_zywe.podmien(ustawienia)

    # --- dane dla warstwy HTTP -----------------------------------------------------------------

    def akcje_dostepne(self) -> tuple[bool, str | None]:
        mozliwe, powod, _ = self.uwierzytelnianie.dostepnosc()
        return mozliwe, powod

    def stan_lokalny_json(self) -> bytes | None:
        return self.probkowanie.stan_lokalny_json()

    def stan_zbiorczy_json(self) -> bytes | None:
        return self.probkowanie.stan_zbiorczy_json()

    def strona_html(self) -> bytes | None:
        return self.probkowanie.strona_html()

    def po_zmianie_kosza(self, serwer: str, czekaj: bool = True) -> None:
        self.probkowanie.po_zmianie_kosza(serwer, czekaj)

    def wiek_bez_postepu(self) -> float:
        return self.probkowanie.wiek_bez_postepu()

    # --- logika domen, która jeszcze leży w usłudze --------------------------------------------
    # Katalog startowy terminala i odmontowanie punktu kopii wołają operacje eksploratora na tym serwerze; przejdą do domen `terminal` i `pliki` (razem z testami
    # `test_terminal_api` i `test_punkty_kopii`, które wołają te metody wprost).

    def _katalog_terminala(self, serwer: str, sciezka: str, konto: str) -> str:
        """Katalog startowy terminala sprawdzony operacją eksploratora na serwerze terminala; wynik to ścieżka rzeczywista."""
        return str(self.pliki.json(serwer, "katalog-terminala", {"sciezka": sciezka, "konto": konto}).get("sciezka"))

    def _sprzatnij_punkty_kopii(self) -> None:
        """Odmontowuje punkt kopii po bezczynności (i po przerwanym montowaniu); odmontowanie trafia do dziennika akcji."""
        if not punkty_kopii.wymaga_sprzatania(self.ustawienia):
            return
        wynik = self.pliki.json(self.ustawienia.serwer, "punkt-sprzatnij", {})
        if wynik.get("odmontowano"):
            self._zapisz_odmontowanie(wynik.get("punkt"), wynik.get("utworzono"), wynik.get("powod"))

    def _zapisz_odmontowanie(self, punkt: str | None, utworzono: str | None, powod: str | None) -> None:
        dziennik.akcja("info", akcja="kopie-punkt-odmontuj", serwer=self.ustawienia.serwer, cel={"punkt": punkt, "utworzono": utworzono, "powod": powod},
                       zrodlo="automat", wynik="ok", zdarzenie="wykonanie")

    def _odmontuj_punkt_kopii(self) -> None:
        """Przy zatrzymaniu usługi punkt kopii jest odmontowywany: bez usługi nikt nie pilnowałby odmontowania po bezczynności."""
        if not punkty_kopii.wymaga_sprzatania(self.ustawienia):
            return
        try:
            wynik = self.pliki.json(self.ustawienia.serwer, "punkt-odmontuj", {}, czas_s=LIMIT_ODMONTOWANIA_PRZY_ZATRZYMANIU_S)
        except Exception as blad:  # noqa: BLE001 — zatrzymanie usługi trwa dalej; ślad zostaje dla pętli po ponownym starcie
            dziennik.blad_zrodla("punkty-kopii", blad)
            return
        if wynik.get("status") == "odmontowano":
            self._zapisz_odmontowanie(wynik.get("punkt"), wynik.get("utworzono"), "zatrzymanie-uslugi")

    def _petla_punktow_kopii(self) -> None:
        """Wątek sprzątania punktów kopii: co minutę po zakończeniu poprzedniego przebiegu. Pętlę składa się tu, a nie w `_zbuduj_petle`, bo wraz z logiką
        odmontowania przejdzie do domeny `pliki`."""
        Petla("punkty-kopii", CO_ILE_SPRAWDZAC_PUNKTY_KOPII_S, self._sprzatnij_punkty_kopii, dziennik, zatrzymanie=self._zatrzymaj, od_poczatku=False).wykonaj()

    # --- pętle okresowe ------------------------------------------------------------------------

    def _zbuduj_petle(self) -> dict[str, Petla]:
        """Pętle okresowe usługi (jeden szablon `Petla`): okres czytany z żywych ustawień przy każdym obrocie, błąd kroku trafia do dziennika pod nazwą źródła."""
        zywe, w = self.ustawienia_zywe, self.wspolpracownicy
        petle = (
            # Pętla zbierania czeka na własny budzik: akcja wykonana na tym serwerze zleca nową próbkę od razu (`Probkowanie.po_zmianie`).
            self.watki.petla("zbieranie", partial(zywe.wartosc, "co_ile_s.probka"), self.probkowanie.krok_zbierania, dziennik, budzik=self.probkowanie.probka_teraz, minimum_s=0.5),
            self.watki.petla("sasiedzi", partial(zywe.wartosc, "co_ile_s.sasiedzi"), self.sasiedzi.odswiez_wszystkich, dziennik, minimum_s=1.0),
            self.watki.petla("strona", partial(zywe.wartosc, "co_ile_s.strona"), self.probkowanie.zapisz_strone, dziennik, minimum_s=1.0),
            # Centrum zleceń: nadzór co 5 s — odczyt stanu agentów po odciskach plików i plik alarmów `kontrole/zlecenia.json`; nie podejmuje decyzji o zespole.
            self.watki.petla("zlecenia-nadzor", CO_ILE_NADZOR_ZLECEN_S, w.nadzor_zlecen.krok, dziennik, od_poczatku=False),
            # Próby reguł hooków na zapisach rozmów zostawiają pliki wyników; sprzątanie usuwa te starsze niż doba.
            self.watki.petla("sprzatanie-prob", PRZERWA_SPRZATANIA_S, partial(sprzatnij_proby_hookow, zywe), dziennik, od_poczatku=False, zrodlo_bledu="sprzatanie-prob-hookow"),
        )
        return {petla.nazwa: petla for petla in petle}

    # --- uruchomienie i zatrzymanie ------------------------------------------------------------

    def _kroki_startu(self) -> list[Krok]:
        return [
            # Dziennik pierwszy: każdy następny krok może już pisać wpisy.
            ("dziennik", self._otworz_dziennik),
            # Zegar braku postępu dla watchdoga rusza od startu, nie od utworzenia obiektu.
            ("licznik postępu", self.probkowanie.zacznij_liczyc_postep_od_teraz),
            # Przed pierwszym żądaniem HTTP: klucz powiadomień istnieje, a terminale po poprzednim uruchomieniu usługi są zakończone.
            ("powiadomienia i terminale", self._przygotuj_powiadomienia_i_terminale),
            # Serwery HTTP przed pętlami: strona i sąsiedzi mogą pytać o stan od razu (do pierwszej próbki dostają „jeszcze nie ma”).
            ("serwery HTTP", self._uruchom_serwery_http),
            # Zbieranie przed resztą pętli: wszystko inne (strona, alarmy, sąsiedzi pytający o stan) żyje z próbki.
            ("zbieranie", partial(self.watki.uruchom_petle, self.petle["zbieranie"])),
            # Odpytywanie sąsiadów niezależnie od zbierania: stan zbiorczy składa się z obu źródeł.
            ("sąsiedzi", partial(self.watki.uruchom_petle, self.petle["sasiedzi"])),
            # Sprzątanie punktów kopii ma własny wątek, bo odmontowanie wywołuje systemd-run i może potrwać.
            ("punkty kopii", partial(self.watki.uruchom, "punkty-kopii", self._petla_punktow_kopii)),
            # Nadzór zleceń czyta tylko pliki agentów, więc nie czeka na żadną inną pętlę.
            ("nadzór zleceń", partial(self.watki.uruchom_petle, self.petle["zlecenia-nadzor"])),
            # Sprawdzanie stron ma własną pętlę w domenie `strony` (pierwszy cykl po zwłoce, żeby sąsiedzi zdążyli podać swoje cele).
            ("sprawdzanie stron", partial(self.watki.uruchom, "strony-sprawdzanie", self.monitor_stron.petla)),
            # Sprzątanie prób hooków: niezależne od reszty, rzadkie (raz na godzinę).
            ("sprzątanie prób", partial(self.watki.uruchom_petle, self.petle["sprzatanie-prob"])),
            # Domeny z własnymi wątkami po pętlach usługi: ich praca opiera się na stanie, który zbieranie już odświeża.
            ("odwiedziny", self.odwiedziny.uruchom),
            ("Danaco Config", self.config.uruchom),
            # Strona powstaje z pierwszej próbki: bez niej zapisałaby pusty stan, a start nie czeka dłużej niż `LIMIT_PIERWSZEJ_PROBKI_S`.
            ("pierwsza próbka", self._czekaj_na_pierwsza_probke),
            # Pętla strony na końcu: pierwszy zapis `index.html` już ma stan do pokazania.
            ("strona", partial(self.watki.uruchom_petle, self.petle["strona"])),
        ]

    def _kroki_zatrzymania(self) -> list[Krok]:
        return [
            # Sygnał zatrzymania pierwszy: pętle nie zaczną nowej pracy, a czekające na budzik (zbieranie) wstają od razu.
            ("sygnał zatrzymania", self.watki.zglos_zatrzymanie),
            # Start, który jeszcze czeka na pierwszą próbkę, przestaje czekać.
            ("próbkowanie", self.probkowanie.zglos_zatrzymanie),
            # Procesy i wątki domen, zanim zamkną się serwery: asystent, terminale i przechwytywanie Danaco Config mogą jeszcze używać sieci.
            ("terminale", self.terminale.zatrzymaj),
            ("asystent", self.asystent.zatrzymaj),
            ("odwiedziny", self.odwiedziny.zatrzymaj),
            ("Danaco Config", self.config.zatrzymaj),
            # Serwery HTTP przed zapisem sesji: po zamknięciu nikt już nie loguje się ani nie wylogowuje.
            ("serwery HTTP", self._zamknij_serwery_http),
            # Sesje logowania na dysk po serwerach HTTP: po restarcie właściciel zostaje zalogowany.
            ("sesje logowania", self._zapisz_sesje),
            # Połączenia z sąsiadami po serwerach HTTP: żądanie w toku mogło jeszcze z nich korzystać.
            ("połączenia z sąsiadami", self.sasiedzi.zamknij),
            # Wątki na końcu pracy domen i serwerów; rozpoczęta praca ma się skończyć, zanim zapisy stanu i strony przestaną być możliwe.
            ("wątki", self.watki.poczekaj_na_koniec),
            # Odmontowanie punktu kopii na samym końcu: ma własny limit (mieści się w `TimeoutStopSec`), a bez usługi nikt nie pilnowałby go później.
            ("punkt kopii", self._odmontuj_punkt_kopii),
        ]

    def start(self) -> None:
        """Otwiera dziennik, wiąże serwery HTTP i uruchamia wątki; wraca po pierwszej próbce stanu (albo po `LIMIT_PIERWSZEJ_PROBKI_S`)."""
        for _, krok in self._kroki_startu():
            krok()

    def zatrzymaj(self) -> None:
        """Zatrzymuje wątki, serwery i połączenia z sąsiadami; czeka (do `LIMIT_KONCZENIA_WATKOW_S`), aż wątki skończą rozpoczętą pracę, żeby po powrocie
        nie zapisywały już plików stanu ani strony. Można wołać wielokrotnie, także dla usługi, która nie wystartowała."""
        for _, krok in self._kroki_zatrzymania():
            krok()

    def _otworz_dziennik(self) -> None:
        dziennik.otworz()
        dziennik.ustaw_katalog_akcji(self.ustawienia.katalog_logow)
        dziennik.usun_stare_pliki_akcji()

    def _przygotuj_powiadomienia_i_terminale(self) -> None:
        if self.ustawienia.serwer_wydaje_polecenia:
            self.push.przygotuj()
            if (pozostalosci := self.terminale.zakoncz_pozostalosci()):
                dziennik.info(f"zatrzymane terminale po poprzednim uruchomieniu usługi: {pozostalosci}")

    def _uruchom_serwery_http(self) -> None:
        # Nasłuch TCP tylko dla strony i sąsiadów; ruch z Caddy wchodzi osobną klasą przez gniazdo uniksowe.
        ustawienia = self.ustawienia
        for adres in ustawienia.nasluch:
            serwer = SerwerHTTP((adres, ustawienia.port), self)
            self._serwery.append(serwer)
            self.watki.uruchom(f"http-{adres}:{ustawienia.port}", partial(serwer.serve_forever, poll_interval=ODSTEP_ZAMYKANIA_SERWERA_S))
        if ustawienia.gniazdo_caddy:
            gniazdo = SerwerHTTPGniazdo(ustawienia.gniazdo_caddy, self, ustawienia.grupa_caddy)
            self._serwery.append(gniazdo)
            self.watki.uruchom("http-caddy-gniazdo", partial(gniazdo.serve_forever, poll_interval=ODSTEP_ZAMYKANIA_SERWERA_S))

    def _zamknij_serwery_http(self) -> None:
        for serwer in self._serwery:
            serwer.shutdown()
            serwer.server_close()
        self._serwery.clear()

    def _zapisz_sesje(self) -> None:
        try:
            self.uwierzytelnianie.zapisz_sesje(self.plik_sesji)
        except OSError as blad:
            dziennik.blad_zrodla("sesje-po-restarcie", blad)

    def _czekaj_na_pierwsza_probke(self) -> None:
        self.probkowanie.pierwsza_probka.wait(LIMIT_PIERWSZEJ_PROBKI_S)

    def uruchom(self) -> int:
        """Proces usługi: nasłuch sygnałów końca (przed startem, żeby sygnał z pierwszych sekund nie przepadł), start, pętla główna z watchdogiem, zatrzymanie."""
        nasluch = NasluchSygnalow().zainstaluj()
        pamiec_procesu.ogranicz_areny()
        self.start()
        powiadom_systemd(f"READY=1\nSTATUS=Nasłuch: {', '.join(self.ustawienia.nasluch)}:{self.ustawienia.port}")
        dziennik.info(f"start serwer={self.ustawienia.serwer} nasluch={','.join(self.ustawienia.nasluch)}:{self.ustawienia.port} wyjscie={self.ustawienia.wyjscie}")
        czekaj_do_konca(nasluch, self.wiek_bez_postepu)
        powiadom_systemd("STOPPING=1")
        self.zatrzymaj()
        dziennik.info("zatrzymanie")
        return 0
