# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Usługa: wątki zbierania stanu, odpytywania drugiego serwera i generowania strony oraz serwery HTTP."""

import json
import os
import select
import signal
import socket
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

from . import compliance_checks, danaco_official_access_file, disk_details as dyski_szczegoly, orders, orders_supervision, process_memory as pamiec_procesu, backup_points as punkty_kopii, repair_queue, repair_verification
from . import state as modul_stanu
from .actions import Akcje
from .app import Aplikacja
from .assistant import Asystent
from .config_service import DanacoConfigUslugi
from .add_servers import DodawanieSerwerow
from .log import dziennik
from .context import Kontekst, niedostepne
from .login import Logowanie
from .visits import Odwiedziny
from .file_editor_chunked_service import ChunkedEditorService
from .file_editor_service import UslugaEdytora
from .server_files import PlikiSerwerow
from .shared_files import UslugaPlikowWspolnych
from .permissions_previews import PodgladyUprawnien
from .server_mail import PocztaSerwerow
from .files import zapisz_atomowo
from .mail import Poczta
from .printer_status import PrinterMonitor
from .alert_notifications import PowiadomieniaAlarmow
from .push_notifications import KluczeVapid, PowiadomieniaPush
from .repair_notifications import PowiadomieniaNapraw
from .profile import Profil
from .sales import Sales
from .neighbors import Sasiedzi
from .server import SerwerHTTP, SerwerHTTPGniazdo
from .page import Strona
from .pages import MonitorStron, SekcjeSasiadow
from . import connectivity_terminals
from .terminal import Terminale
from .trend import Trend
from .settings import SCIEZKA_USTAWIEN, Ustawienia
from .authentication import Uwierzytelnianie
from .verifier_token import VerifierTokenStore
from .vm_results import WynikiMaszyn
from .management_reads import OdczytySerwerow
from .task_details import ZadaniaSerwerow

NAZWA_PLIKU_STANU = "stan.json"
NAZWA_PLIKU_SESJI = "sesje.json"
MAKS_WIEK_PROBKI_DLA_WATCHDOGA_S = 120
PRZERWA_WATCHDOGA_S = 10
WAZNOSC_PODRECZNEJ_ODPOWIEDZI_S = 1.0
LIMIT_ODSWIEZENIA_KOSZA_S = 20.0
ODSTEP_ZAMYKANIA_SERWERA_S = 0.1
LIMIT_KONCZENIA_WATKOW_S = 5.0
# Odmontowanie punktu kopii po bezczynności sprawdza się co minutę: ma być dokładne co do minuty wobec kwadransa bezczynności.
CO_ILE_SPRAWDZAC_PUNKTY_KOPII_S = 60
CO_ILE_NADZOR_ZLECEN_S = 5
CO_ILE_SPRAWDZAC_ZGODNOSC_S = 60
# Odmontowanie przy zatrzymaniu mieści się w domyślnym TimeoutStopSec (90 s) razem z kończeniem wątków.
LIMIT_ODMONTOWANIA_PRZY_ZATRZYMANIU_S = 30.0


def powiadom_systemd(tekst: str) -> None:
    sciezka = os.environ.get("NOTIFY_SOCKET")
    if not sciezka:
        return
    if sciezka.startswith("@"):
        sciezka = "\0" + sciezka[1:]
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as gniazdo:
            gniazdo.connect(sciezka)
            gniazdo.sendall(tekst.encode("utf-8"))
    except OSError as blad:
        dziennik.blad_zrodla("systemd-powiadomienie", blad)


class Usluga:
    def __init__(self, ustawienia: Ustawienia, plik_ustawien: Path = SCIEZKA_USTAWIEN, plik_dostepu_komputera: Path | None = None) -> None:
        self.ustawienia = ustawienia
        # Plik pochodny dla pomocnika połączenia z komputerem właściciela; `None` = nie zapisuj (testy i usługa próbna nie dotykają /etc).
        self.plik_dostepu_komputera = plik_dostepu_komputera
        self.poprzednia: dict[str, Any] = {}
        self.trend = Trend(ustawienia.katalog_stanu)
        self.uwierzytelnianie = Uwierzytelnianie(ustawienia)
        # Token weryfikatora (sesja tylko do odczytu, wydawana wyłącznie poleceniem `danaco-diagnostic verifier-token`): usługa czyta tylko skróty z katalogu stanu.
        self.weryfikator = VerifierTokenStore(ustawienia.katalog_stanu)
        self.plik_sesji = ustawienia.katalog_stanu / NAZWA_PLIKU_SESJI
        if (wczytane := self.uwierzytelnianie.wczytaj_sesje(self.plik_sesji)):
            dziennik.info(f"sesje logowania przeniesione po ponownym uruchomieniu: {wczytane}")
        self.sasiedzi = Sasiedzi(ustawienia, self.uwierzytelnianie, polaczenia_trwale=True)
        self.akcje = Akcje(ustawienia, self.uwierzytelnianie, self.sasiedzi, self.poprzednia)
        self.akcje.po_zmianie = self._po_zmianie
        self.przygotowanie_napraw = repair_queue.PrzygotowanieNapraw()
        self.logowanie = Logowanie(ustawienia, self.uwierzytelnianie, Profil(ustawienia.profil, ustawienia.email_wlasciciela), Poczta(ustawienia.poczta, logo=ustawienia.katalog_aplikacji / "template" / "resources" / "logo-light-theme.png"))
        self.strona = Strona(ustawienia)
        self.pliki = PlikiSerwerow(lambda: self.ustawienia, self.sasiedzi)
        self.edytor_plikow = UslugaEdytora(lambda: self.ustawienia, self.pliki, self.uwierzytelnianie)
        self.edytor_porcjowy = ChunkedEditorService(lambda: self.ustawienia, self.pliki, self.uwierzytelnianie)
        self.pliki_wspolne = UslugaPlikowWspolnych(lambda: self.ustawienia, self.pliki)
        self.odwiedziny = Odwiedziny(lambda: self.ustawienia)
        self.sales = Sales(lambda: self.ustawienia, odwiedziny=lambda nazwa, parametry: self.odwiedziny.wykonaj(nazwa, parametry))
        self.asystent = Asystent(lambda: self.ustawienia, self.stan_zbiorczy_json)
        self.podglady_uprawnien = PodgladyUprawnien()
        self.terminale = Terminale(lambda: self.ustawienia, self.uwierzytelnianie, sprawdz_katalog=self._katalog_terminala)
        connectivity_terminals.zarejestruj(self.terminale)
        self.zarzadzanie_poczta = PocztaSerwerow(lambda: self.ustawienia, self.sasiedzi)
        self.zadania_serwerow = ZadaniaSerwerow(lambda: self.ustawienia)
        self.odczyty = OdczytySerwerow(lambda: self.ustawienia)
        self.wyniki_maszyn = WynikiMaszyn(lambda: self.ustawienia)
        self.config = DanacoConfigUslugi(lambda: self.ustawienia, self.odczyty, lambda: self.asystent.widok_stanu()["konta"])
        self.aplikacja = Aplikacja(ustawienia.katalog_aplikacji)
        # Wygasła subskrypcja (404/410) daje e-mail do właściciela: bez niego powiadomienia na urządzeniu cicho przestają działać.
        self.push = PowiadomieniaPush(self.logowanie.profil, KluczeVapid(ustawienia.profil.parent / "vapid.key"), lambda: self.ustawienia.adres_publiczny,
                                      po_wygasnieciu=lambda wygasle, zostalo: self.powiadomienia_alarmow.push_wygasl(wygasle, zostalo))
        self.powiadomienia_alarmow = PowiadomieniaAlarmow(ustawienia.profil.parent / "powiadomienia-alarmow.json", self.logowanie.poczta,
                                                          lambda: self.logowanie.profil.email, push=self.push)
        self.powiadomienia_napraw = PowiadomieniaNapraw(ustawienia.profil.parent / "powiadomienia-napraw.json", self.logowanie.poczta, lambda: self.logowanie.profil.email,
                                                        lambda: self.ustawienia, push=self.push)
        self.dodawanie = DodawanieSerwerow(lambda: self.ustawienia, self.zmien_ustawienia, plik_ustawien,
                                           ustawienia.katalog_aplikacji / "danaco-diagnostic-install", konto_ssh=lambda: self.ustawienia.konto_dodawania_serwerow)
        self._zatrzymaj = threading.Event()
        self.weryfikacja_napraw = repair_verification.WatekWeryfikacji(lambda: self.ustawienia, self.akcje._kontekst, self._zatrzymaj)
        self.monitor_stron = MonitorStron(lambda: self.ustawienia, self._sekcje_stron_sasiadow, self._zatrzymaj)
        self.printer = PrinterMonitor(lambda: self.ustawienia.printer, self._zatrzymaj)
        self._blokada = threading.Lock()
        self._blokada_probki = threading.Lock()
        self._blokada_strony = threading.Lock()
        self._lokalny: dict[str, Any] | None = None
        self._lokalny_json: bytes | None = None
        self._zbiorczy_json: bytes | None = None
        self._zbiorczy_czas = 0.0
        self._html: bytes | None = None
        self._html_czas = 0.0
        self._ostatnia_probka = 0.0
        self._ostatni_postep = 0.0
        self._serwery: list[SerwerHTTP | SerwerHTTPGniazdo] = []
        self._watki: list[threading.Thread] = []

    # --- dane dla warstwy HTTP -----------------------------------------------------------------

    def akcje_dostepne(self) -> tuple[bool, str | None]:
        mozliwe, powod, _ = self.uwierzytelnianie.dostepnosc()
        return mozliwe, powod

    def stan_lokalny_json(self) -> bytes | None:
        with self._blokada:
            return self._lokalny_json

    def _zbiorczy(self) -> dict[str, Any] | None:
        with self._blokada:
            lokalny = self._lokalny
        if lokalny is None:
            return None
        mozliwe, powod = self.akcje_dostepne()
        sasiedzi = {s.serwer: w for s in self.ustawienia.sasiedzi if (w := self.sasiedzi.stan(s.serwer)) is not None}
        return modul_stanu.zbiorczy(self.ustawienia, lokalny, sasiedzi, time.time(), mozliwe, powod)

    def _katalog_terminala(self, serwer: str, sciezka: str, konto: str) -> str:
        """Katalog startowy terminala sprawdzony operacją eksploratora na serwerze terminala; wynik to ścieżka rzeczywista."""
        return str(self.pliki.json(serwer, "katalog-terminala", {"sciezka": sciezka, "konto": konto}).get("sciezka"))

    def stan_zbiorczy_json(self) -> bytes | None:
        with self._blokada:
            if self._zbiorczy_json is not None and time.monotonic() - self._zbiorczy_czas < WAZNOSC_PODRECZNEJ_ODPOWIEDZI_S:
                return self._zbiorczy_json
        stan = self._zbiorczy()
        if stan is None:
            return None
        tresc = json.dumps(stan, ensure_ascii=False).encode("utf-8")
        with self._blokada:
            self._zbiorczy_json, self._zbiorczy_czas = tresc, time.monotonic()
        return tresc

    def _swieza_strona(self) -> bytes | None:
        with self._blokada:
            if self._html is not None and time.monotonic() - self._html_czas < WAZNOSC_PODRECZNEJ_ODPOWIEDZI_S:
                return self._html
        return None

    def strona_html(self) -> bytes | None:
        html = self._swieza_strona()
        if html is not None:
            return html
        # Jedno generowanie naraz: żądania przychodzące w trakcie czekają na jego wynik zamiast liczyć stronę od początku (przy zimnej pamięci składania
        # każde takie żądanie zajmowało procesor tak długo, że wątki wzajemnie opóźniały się i strona nie była gotowa przez minuty).
        with self._blokada_strony:
            html = self._swieza_strona()
            if html is not None:
                return html
            stan = self._zbiorczy()
            if stan is None:
                return None
            try:
                html = self.strona.renderuj(stan).encode("utf-8")
            except Exception as blad:  # noqa: BLE001 — brak szablonu nie może wyłączyć API
                dziennik.blad_zrodla("strona", blad)
                return None
            with self._blokada:
                self._html, self._html_czas = html, time.monotonic()
            return html

    def _sekcje_stron_sasiadow(self) -> SekcjeSasiadow:
        """Sekcja `strony` ostatniego znanego stanu każdego niewyłączonego sąsiada i czas jej pobrania."""
        wynik: SekcjeSasiadow = {}
        for sasiad in self.ustawienia.sasiedzi:
            wpis = None if sasiad.wylaczony else self.sasiedzi.stan(sasiad.serwer)
            if wpis is not None and wpis.stan is not None:
                sekcja = wpis.stan.get("strony")
                wynik[sasiad.serwer] = (sekcja if isinstance(sekcja, dict) else None, wpis.pobrano_unix)
        return wynik

    # --- wątki ---------------------------------------------------------------------------------

    def _zglos_postep(self) -> None:
        """Zbieranie coś skończyło (polecenie albo sekcja próbki): watchdog systemd nie ma powodu restartować wolnej, ale żywej usługi."""
        with self._blokada:
            self._ostatni_postep = time.monotonic()

    def wiek_bez_postepu(self) -> float:
        """Sekundy od ostatniej gotowej próbki albo ostatniego postępu zbierania (zależnie od tego, co nowsze); od tego zależy watchdog systemd."""
        with self._blokada:
            return time.monotonic() - max(self._ostatnia_probka, self._ostatni_postep)

    def _probka(self) -> None:
        with self._blokada_probki:
            k = Kontekst(self.ustawienia, self.poprzednia)
            k.sasiedzi = self.sasiedzi.informacje()
            k.sekcja_stron = self.monitor_stron.sekcja
            k.postep = self._zglos_postep
            stan = modul_stanu.zbierz_serwer(k, self.trend)
            self._przygotuj_naprawy(k, stan)
            dyski_szczegoly.sprzatnij_okresowo(k)
            tresc = json.dumps(stan, ensure_ascii=False, separators=(",", ":"))
            zapisz_atomowo(self.ustawienia.katalog_stanu / NAZWA_PLIKU_STANU, tresc, 0o644)
            with self._blokada:
                self._lokalny, self._lokalny_json = stan, tresc.encode("utf-8")
                self._ostatnia_probka = time.monotonic()
                self._zbiorczy_json = self._html = None
        self.wyniki_maszyn.sprzatnij()
        # Wątki żądań HTTP giną, a ich areny malloc zatrzymują wolną pamięć: bez oddawania jej usługa rosła do limitu jednostki.
        pamiec_procesu.zwolnij_nieuzywana()

    def pozycje_kolejki(self) -> dict[str, dict[str, Any]]:
        """Pozycje kolejki napraw obu serwerów (identyfikator → pozycja) z ostatniego stanu zbiorczego; historia napraw uzupełnia nimi wiersze naprawy
        zatwierdzonej z kolejki (stan pozycji drugiego serwera zna tylko jego stan)."""
        stan = self._zbiorczy()
        wynik: dict[str, dict[str, Any]] = {}
        for serwer in (stan or {}).get("serwery", {}).values():
            sekcja = serwer.get("repair_queue") if isinstance(serwer, dict) else None
            for lista in ("ready", "running", "recent"):
                for pozycja in (sekcja or {}).get(lista, []) if isinstance(sekcja, dict) else []:
                    if isinstance(pozycja, dict) and isinstance(pozycja.get("id"), str):
                        wynik[pozycja["id"]] = pozycja
        return wynik

    def _przygotuj_naprawy(self, k: Kontekst, stan: dict[str, Any]) -> None:
        """Krok kolejki napraw po próbce stanu: przygotowawcy (tylko odczyt) uzgadniają swoje propozycje z pozycjami, a sekcja `repair_queue` i pole `naprawa`
        alarmów trafiają do stanu serwera. Kolejka niczego nie wykonuje; błąd tego kroku nie psuje próbki stanu."""
        try:
            self.przygotowanie_napraw.krok(k, stan)
            sekcja = repair_queue.sekcja_stanu(self.ustawienia, k.teraz_unix())
            repair_queue.polacz_z_alarmami(stan.get("alarmy"), sekcja)
        except Exception as blad:  # noqa: BLE001 — błąd kolejki nie może zatrzymać zbierania stanu
            dziennik.blad_zrodla("kolejka-napraw", blad)
            sekcja = niedostepne("Nie udało się odczytać kolejki napraw.")
        stan["repair_queue"] = sekcja

    def po_zmianie_kosza(self, serwer: str, czekaj: bool = True) -> None:
        """Przywrócenie, usunięcie z kosza, opróżnienie i usunięcie pliku do kosza idą przez eksplorator, nie przez akcje, a stan kosza mierzy się
        co kilkanaście minut: ta zmiana każe serwerowi z koszem zmierzyć go od razu i zebrać nową próbkę (drugiemu serwerowi poleceniem podpisanym).
        Pojedyncze usunięcie pliku (`czekaj` fałsz) nie wstrzymuje odpowiedzi: kosz jest tylko oznaczany jako nieaktualny."""
        try:
            if serwer == self.ustawienia.serwer:
                self.akcje.odswiez_kosz(czekaj)
            elif self.ustawienia.sasiad(serwer) is not None:
                # Serwer akcji nie przyjmuje poleceń, a serwer bez akcji ich nie wydaje: wtedy jego kosz mierzy własna próbka, a tu tylko odświeżenie stanu.
                if self.sasiedzi.przyjmuje_polecenia(serwer):
                    self.sasiedzi.wyslij_polecenie(serwer, {"akcja": "odswiez-stan-kosza", "cel": {}, "tryb": "wykonaj", "zrodlo_wlasciciela": None}, LIMIT_ODSWIEZENIA_KOSZA_S)
                self._po_zmianie(serwer)
        except Exception as blad:  # noqa: BLE001 — zmiana kosza już się udała; stan nadrobi próbka w tle
            dziennik.blad_zrodla("odswiezenie-kosza", blad)

    def _po_zmianie(self, serwer: str) -> None:
        """Natychmiastowe odświeżenie stanu serwera, na którym wykonano akcję: lokalnego przez nową próbkę, drugiego przez świeży odczyt jego stanu
        (on sam zebrał próbkę zaraz po wykonaniu). Bez tego widok pokazywałby stary stan do 10 s próbki plus 15 s odpytywania sąsiada."""
        if serwer == self.ustawienia.serwer:
            self._probka()
            return
        sasiad = self.ustawienia.sasiad(serwer)
        if sasiad is not None and not sasiad.wylaczony:
            self.sasiedzi.odswiez(sasiad)
            with self._blokada:
                self._zbiorczy_json = self._html = None

    def _petla_zbierania(self) -> None:
        while not self._zatrzymaj.is_set():
            poczatek = time.monotonic()
            try:
                self._probka()
            except Exception as blad:  # noqa: BLE001 — błąd jednej próbki nie zatrzymuje zbierania
                dziennik.blad_zrodla("zbieranie", blad)
            self._zatrzymaj.wait(max(0.5, self.ustawienia.co_ile_s["probka"] - (time.monotonic() - poczatek)))

    def _petla_sasiadow(self) -> None:
        while not self._zatrzymaj.is_set():
            poczatek = time.monotonic()
            self.sasiedzi.odswiez_wszystkich()
            self._zatrzymaj.wait(max(1.0, self.ustawienia.co_ile_s["sasiedzi"] - (time.monotonic() - poczatek)))

    def _zapisz_strone(self) -> None:
        stan = self._zbiorczy()
        if stan is not None:
            self.strona.zapisz(stan)
            if self.ustawienia.serwer_wydaje_polecenia:
                self.powiadomienia_alarmow.sprawdz(stan)
                try:
                    self.powiadomienia_napraw.sprawdz(stan)
                except Exception as blad:  # noqa: BLE001 — awaria powiadomień o naprawach nie może wstrzymać strony ani powiadomień o alarmach
                    dziennik.blad_zrodla("powiadomienia-napraw", blad)

    def _petla_strony(self) -> None:
        while not self._zatrzymaj.is_set():
            poczatek = time.monotonic()
            try:
                self._zapisz_strone()
            except Exception as blad:  # noqa: BLE001
                dziennik.blad_zrodla("strona", blad)
            self._zatrzymaj.wait(max(1.0, self.ustawienia.co_ile_s["strona"] - (time.monotonic() - poczatek)))

    def _sprzatnij_punkty_kopii(self) -> None:
        """Odmontowuje punkt kopii po bezczynności (i po przerwanym montowaniu); odmontowanie trafia do dziennika akcji."""
        if not punkty_kopii.wymaga_sprzatania(self.ustawienia):
            return
        wynik = self.pliki.json(self.ustawienia.serwer, "punkt-sprzatnij", {})
        if wynik.get("odmontowano"):
            self._zapisz_odmontowanie(wynik.get("punkt"), wynik.get("utworzono"), wynik.get("powod"))

    def _zapisz_odmontowanie(self, punkt: Any, utworzono: Any, powod: Any) -> None:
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
        while not self._zatrzymaj.is_set():
            try:
                self._sprzatnij_punkty_kopii()
            except Exception as blad:  # noqa: BLE001 — błąd jednego przebiegu nie zatrzymuje sprzątania
                dziennik.blad_zrodla("punkty-kopii", blad)
            self._zatrzymaj.wait(CO_ILE_SPRAWDZAC_PUNKTY_KOPII_S)

    def _petla_nadzoru_zlecen(self) -> None:
        """Centrum zleceń: co 5 s odczyt stanu agentów po odciskach plików i plik alarmów `checks/orders.json`; nie podejmuje decyzji o zespole."""
        nadzor = orders_supervision.Nadzor(orders.CACHE, self.ustawienia.katalog_danych)
        while not self._zatrzymaj.is_set():
            try:
                nadzor.krok()
            except Exception as blad:  # noqa: BLE001 — błąd jednego przebiegu nie zatrzymuje nadzoru
                dziennik.blad_zrodla("zlecenia-nadzor", blad)
            self._zatrzymaj.wait(CO_ILE_NADZOR_ZLECEN_S)

    def _petla_zgodnosci_konfiguracji(self) -> None:
        """Pozycje panelu o zgodności konfiguracji (nazwy, izolacja, wykaz zmiennych, odciski `launch.json`): przebieg co pół godziny, plik `checks/danaco-config-rules.json`."""
        monitor = compliance_checks.Monitor(self.ustawienia, lambda: Kontekst(self.ustawienia, self.poprzednia))
        while not self._zatrzymaj.is_set():
            try:
                monitor.step()
            except Exception as blad:  # noqa: BLE001 — błąd jednego przebiegu nie zatrzymuje kontroli
                dziennik.blad_zrodla("zgodnosc-konfiguracji", blad)
            self._zatrzymaj.wait(CO_ILE_SPRAWDZAC_ZGODNOSC_S)

    def _uruchom_watek(self, cel: Any, nazwa: str) -> threading.Thread:
        watek = threading.Thread(target=cel, name=nazwa, daemon=True)
        watek.start()
        self._watki.append(watek)
        return watek

    # --- uruchomienie --------------------------------------------------------------------------

    def _zapisz_plik_dostepu_komputera(self) -> None:
        """Przy starcie odtwarza niewrażliwy plik pochodny dla pomocnika połączenia z komputerem; błąd zapisu nie zatrzymuje usługi
        (pomocnik wtedy odmawia połączenia, a powód widać w jego komunikacie i w tym dzienniku)."""
        if self.plik_dostepu_komputera is None:
            return
        try:
            if danaco_official_access_file.zapisz(self.ustawienia, self.plik_dostepu_komputera):
                dziennik.info(f"zapisano plik pochodny pomocnika połączenia z komputerem: {self.plik_dostepu_komputera}")
        except FileNotFoundError:
            dziennik.info(f"brak katalogu pliku pochodnego pomocnika połączenia z komputerem ({self.plik_dostepu_komputera.parent}) — pomijam")
        except OSError as blad:
            dziennik.blad_zrodla("danaco-official-access-file", blad)
        try:
            if danaco_official_access_file.usun_dawny(self.plik_dostepu_komputera, self.ustawienia.rm_kosz):
                dziennik.info(f"usunięto do kosza dawny plik pochodny {danaco_official_access_file.NAZWA_DAWNEGO_PLIKU} z {self.plik_dostepu_komputera.parent}")
        except (OSError, subprocess.SubprocessError) as blad:
            dziennik.blad_zrodla("danaco-official-access-dawny-plik", blad)

    def start(self) -> None:
        """Otwiera dziennik, wiąże serwery HTTP i uruchamia wątki; wraca po pierwszej próbce stanu (albo po 30 s)."""
        dziennik.otworz()
        dziennik.ustaw_katalog_akcji(self.ustawienia.katalog_logow)
        dziennik.usun_stare_pliki_akcji()
        self._zapisz_plik_dostepu_komputera()
        if self.ustawienia.serwer_wydaje_polecenia:
            self.push.przygotuj()
            if (pozostalosci := self.terminale.zakoncz_pozostalosci()):
                dziennik.info(f"zatrzymane terminale po poprzednim uruchomieniu usługi: {pozostalosci}")
        nasluchy = [(adres, self.ustawienia.port, False) for adres in self.ustawienia.nasluch]
        for adres, port, przez_caddy in nasluchy:
            serwer = SerwerHTTP((adres, port), self, przez_caddy=przez_caddy)
            self._serwery.append(serwer)
            self._uruchom_watek(lambda serwer=serwer: serwer.serve_forever(poll_interval=ODSTEP_ZAMYKANIA_SERWERA_S), f"http-{adres}:{port}")
        if self.ustawienia.gniazdo_caddy:
            gniazdo = SerwerHTTPGniazdo(self.ustawienia.gniazdo_caddy, self, self.ustawienia.grupa_caddy)
            self._serwery.append(gniazdo)
            self._uruchom_watek(lambda: gniazdo.serve_forever(poll_interval=ODSTEP_ZAMYKANIA_SERWERA_S), "http-caddy-gniazdo")
        self._uruchom_watek(self._petla_zbierania, "zbieranie")
        self._uruchom_watek(self._petla_sasiadow, "sasiedzi")
        self._uruchom_watek(self._petla_punktow_kopii, "punkty-kopii")
        self._uruchom_watek(self._petla_nadzoru_zlecen, "zlecenia-nadzor")
        self._uruchom_watek(self._petla_zgodnosci_konfiguracji, "zgodnosc-konfiguracji")
        self._uruchom_watek(self.weryfikacja_napraw.petla, "weryfikacja-napraw")
        self._uruchom_watek(self.monitor_stron.petla, "strony-sprawdzanie")
        if self.printer.enabled():
            self._uruchom_watek(self.printer.loop, "printer-status")
        self.odwiedziny.uruchom()
        self.config.uruchom()
        self._czekaj_na_pierwsza_probke()
        self._uruchom_watek(self._petla_strony, "strona")

    def zmien_ustawienia(self, ustawienia: Ustawienia) -> None:
        """Ustawienia po dodaniu albo usunięciu serwera ze strony, bez ponownego uruchomienia usługi."""
        self.sasiedzi.aktualizuj(ustawienia)
        for czesc in (self, self.akcje, self.logowanie, self.strona, self.uwierzytelnianie):
            czesc.ustawienia = ustawienia

    def zatrzymaj(self) -> None:
        """Zatrzymuje serwery, połączenia z sąsiadami i wątki; czeka (do 5 s), aż wątki skończą rozpoczętą pracę,
        żeby po powrocie nie zapisywały już plików stanu ani strony."""
        self._zatrzymaj.set()
        self.terminale.zatrzymaj()
        self.asystent.zatrzymaj()
        self.odwiedziny.zatrzymaj()
        self.config.zatrzymaj()
        for serwer in self._serwery:
            serwer.shutdown()
            serwer.server_close()
        self._serwery.clear()
        try:
            self.uwierzytelnianie.zapisz_sesje(self.plik_sesji)
        except OSError as blad:
            dziennik.blad_zrodla("sesje-po-restarcie", blad)
        self.sasiedzi.zamknij()
        koniec = time.monotonic() + LIMIT_KONCZENIA_WATKOW_S
        for watek in self._watki:
            if watek is not threading.current_thread():
                watek.join(max(0.0, koniec - time.monotonic()))
        self._watki.clear()
        self._odmontuj_punkt_kopii()

    def uruchom(self) -> int:
        # Sygnał budzi pętlę przez gniazdo (set_wakeup_fd), a nie przez obsługę w Pythonie, która ustawiałaby zdarzenie
        # `threading.Event`: ta obsługa może wywołać się w chwili, gdy wątek główny trzyma blokadę zdarzenia, i zawiesić usługę.
        budzik_odczyt, budzik_zapis = socket.socketpair()
        budzik_odczyt.setblocking(False)
        budzik_zapis.setblocking(False)
        signal.set_wakeup_fd(budzik_zapis.fileno(), warn_on_full_buffer=False)
        for sygnal in (signal.SIGTERM, signal.SIGINT):
            signal.signal(sygnal, lambda *_: None)
        pamiec_procesu.ogranicz_areny()
        self.start()
        powiadom_systemd(f"READY=1\nSTATUS=Nasłuch: {', '.join(self.ustawienia.nasluch)}:{self.ustawienia.port}")
        dziennik.info(f"start serwer={self.ustawienia.serwer} nasluch={','.join(self.ustawienia.nasluch)}:{self.ustawienia.port} wyjscie={self.ustawienia.wyjscie}")
        while not select.select([budzik_odczyt], [], [], PRZERWA_WATCHDOGA_S)[0]:
            wiek = self.wiek_bez_postepu()
            if wiek < MAKS_WIEK_PROBKI_DLA_WATCHDOGA_S:
                powiadom_systemd("WATCHDOG=1")
            else:
                dziennik.blad(f"zbieranie nie robi postępu od {wiek:.0f} s (żadne polecenie ani sekcja próbki się nie skończyły) — usługa nie zgłasza się do watchdoga systemd")
        powiadom_systemd("STOPPING=1")
        self.zatrzymaj()
        dziennik.info("zatrzymanie")
        return 0

    def _czekaj_na_pierwsza_probke(self) -> None:
        koniec = time.monotonic() + 30
        while time.monotonic() < koniec and not self._zatrzymaj.is_set():
            with self._blokada:
                if self._lokalny is not None:
                    return
            time.sleep(0.2)
