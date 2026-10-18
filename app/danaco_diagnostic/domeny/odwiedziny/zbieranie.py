"""Zbieranie odwiedzin z dzienników Caddy tego serwera: czytanie przyrostowe, wizyty (sesje), odsłony, roboty i agregaty.

Wizyta to ten sam adres IP, ten sam User-Agent i ta sama witryna z przerwami krótszymi niż `przerwa_wizyty_min`.
Odsłona to żądanie GET dokumentu HTML zakończone sukcesem (2xx albo 304); zasoby statyczne, odpowiedzi API i
żądania pomiaru z witryn (ścieżka `/_o`) nie są odsłonami, ale z pomiaru liczy się rzeczywisty czas na stronie. Odpowiedzi 4xx i 5xx są liczone osobno jako błędy.
Wizyty bez odsłon (same błędy) tworzą skanery i błędne odnośniki; liczą się jako ruch robotów albo jako błędy.
"""

import hashlib
import json
import re
import sqlite3
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from ... import adresy_wlasciciela as modul_adresow
from . import agenci as modul_agentow
from . import dzienniki_caddy as dzienniki
from . import klasyfikacja
from . import zrodla_ruchu
from ...dziennik import dziennik
from .geolokalizacja import Geolokalizacja
from .hierarchia_domen import grupa_witryny, nadrzedna_witryny
from .baza import (
    Baza, dzien_z_czasu, nastepny_dzien, oznacz_do_przeliczenia, poczatek_dnia, przelicz_zalegle, skroc_wal, usun_stare_wizyty,
)
from ...ustawienia import Odwiedziny
from .weryfikacja_robotow import Rozwiazywacz, nazwa_w_domenie, rozwiaz_dns, rozwiaz_wiele

PORCJA_ODCZYTU_B = 4 * 1024 * 1024
PRZERWA_MIEDZY_PORCJAMI_S = 0.02
MAKS_DLUGOSC_SCIEZKI = 300
MAKS_WIERSZY_ODSLON_NA_WIZYTE = 60
MAKS_WIERSZY_BLEDOW_NA_WIZYTE = 20
MAKS_OTWARTYCH_WIZYT = 20000
MAKS_AGENTOW_W_PAMIECI = 20000
# Dzień z dziennika, w którym tylko mniejsza część odwiedzających (adres + nagłówek) zapisanych w bazie z tego dnia ma jakikolwiek wpis, uchodzi za niepełny.
PROG_KOMPLETNOSCI_DNIA = 0.95
PORCJA_WERYFIKACJI_DNS = 120
PORCJA_UZUPELNIANIA_GEO = 5000
PORCJA_PRZEKLASYFIKOWANIA = 5000
# Zmiana tej liczby powoduje jednorazowe przeliczenie wizyt dni, które są jeszcze w dziennikach: stare wizyty mogą mieć niezamaskowane
# ścieżki i dawny rodzaj ruchu. Dni, których dzienników już nie ma, zostają z dotychczasowymi wizytami i agregatami.
WERSJA_ZBIERANIA = "4"
WYBOR_DO_KLASYFIKACJI = (
    "SELECT w.id AS id, w.ip AS ip, w.asn AS asn, w.odslon AS odslon, w.zasoby AS zasoby, w.skaner AS skaner, w.poczatek AS poczatek, "
    "w.koniec AS koniec, w.aplikacja AS aplikacja, w.rotacja_przegladarek AS rotacja_przegladarek, w.nawigacja AS nawigacja, w.pomiar_n AS pomiar_n, "
    "w.kraj AS kraj, w.jezyk AS jezyk, w.zrodlo_typ AS zrodlo_typ, w.powrot AS powrot, w.klik_reklamy AS klik_reklamy, "
    "w.witryna AS witryna, w.robot AS robot, w.rodzaj_robota AS rodzaj_robota, a.robot AS robot_agenta, a.rodzaj_robota AS rodzaj_agenta "
    "FROM wizyty w JOIN agenci a ON a.id = w.agent_id"
)
ODSTEP_CZYSZCZENIA_S = 6 * 3600
WAZNOSC_DNS_S = 30 * 86400
# Ścieżka żądań pomiaru z witryn (skrypt `app/pomiar/o.js`): nie jest odsłoną ani błędem, niesie czas widoczności strony.
PREFIKS_POMIARU = "/_o"
WERSJA_FORMATU_POMIARU = "1"
IDENTYFIKATOR_ODSLONY = re.compile(r"[a-z0-9]{1,32}")
LICZBA_POMIARU = re.compile(r"[0-9]{1,12}")
MAKS_CZAS_ODSLONY_MS = 2 * 3600 * 1000
TOLERANCJA_POCZATKU_POMIARU_S = 60
# Pomiar czasu wizyty jednej strony nie może sięgać dalej niż kilka minut po jej żądaniu: dłuższą wizytę tworzą kolejne strony.
DOPUSZCZALNY_CZAS_PO_OSTATNIEJ_ODSLONIE_S = 300
# Aplikacja właściciela odpytuje ten adres o stan logowania; przeglądarka, która go odpytała, jest zalogowana, a nie jest przypadkowym gościem.
# Host i ścieżka są stałymi programu, bo plik ustawień nie ma jeszcze pola `odwiedziny.aplikacja` (zadłużenie P1 §8: nowe pole ustawień
# to zmiana kontraktu, odłożona do następnej iteracji); pozostałe nazwy witryn pochodzą z ustawień `odwiedziny`.
SCIEZKA_SESJI_APLIKACJI = "/api/auth/me"
HOST_APLIKACJI_WLASCICIELA = "danaco-nexus.pl"
OKNO_ROTACJI_PRZEGLADAREK_S = 3600
MAKS_PRZEGLADAREK_Z_ADRESU = 6
MAKS_PRZEGLADAREK_Z_ADRESU_MOBILNEGO = 20
# Znacznik czasu wpisu z przyszłości (lub sprzed ery internetu) jest błędem dziennika i nie może przesuwać stanu zbierania.
TOLERANCJA_CZASU_Z_PRZYSZLOSCI_S = 3600
NAJWCZESNIEJSZY_CZAS_WPISU = 946684800
PLIKI_INDEKSU = ("index.html", "index.htm")
# Przedrostki ścieżek zasobów aplikacji na witrynach (dane z adresów URL, nie teksty programu); `/silnik/` to katalog zasobów jednej z witryn.
PREFIKSY_NIE_DOKUMENTOW = ("/_next/", "/_nuxt/", "/api/", "/static/", "/assets/", "/.well-known/", "/silnik/", "/wp-json/")
ROZSZERZENIA_DOKUMENTOW = ("", ".html", ".htm", ".php", ".aspx")
# Pliki techniczne, o które proszą roboty i przeglądarki; aplikacja z odpowiedzią zastępczą oddaje na nie stronę HTML, ale to nie jest odsłona.
ROZSZERZENIA_PLIKOW_TECHNICZNYCH = (
    ".txt", ".xml", ".ico", ".json", ".env", ".yml", ".yaml", ".ini", ".conf", ".cfg", ".config", ".log", ".sql", ".bak", ".map", ".rss", ".atom",
    ".csv", ".md", ".toml", ".pem", ".key",
)
# Odpowiedź HTML na żądanie z takim celem (`Sec-Fetch-Dest`) to wywołanie z kodu strony albo osadzenie, a nie otwarcie strony przez człowieka.
CELE_DOKUMENTOW = ("document", "iframe")
TYPY_DOKUMENTOW = ("text/html", "application/xhtml")
TYPY_ZASOBOW_STRONY = ("text/css", "text/javascript", "application/javascript")
ROZSZERZENIA_ZASOBOW_STRONY = (".css", ".js", ".mjs")
TYPY_DOWODOW_PRZEGLADARKI = (*TYPY_ZASOBOW_STRONY, "image/", "font/", "application/font", "application/x-font", "application/manifest+json", "application/vnd.ms-fontobject")
ROZSZERZENIA_DOWODOW_PRZEGLADARKI = (
    *ROZSZERZENIA_ZASOBOW_STRONY, ".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif", ".svg", ".ico", ".bmp", ".woff", ".woff2", ".ttf", ".otf", ".webmanifest",
)
NAGLOWKI_NAWIGACJI_PRZEGLADARKI = "document|navigate"
SKANER = re.compile(
    r"^/(\.env|\.git|\.svn|\.aws|\.ssh|\.ds_store|wp-(admin|login|content|includes|json)|wordpress|xmlrpc\.php|phpmyadmin|pma/|myadmin|"
    r"cgi-bin|vendor/phpunit|boaform|actuator|solr/|manager/html|admin\.php|setup\.php|eval-stdin\.php|server-status|\.vscode|"
    r"config\.(php|json|yml|yaml)|backup|owa/|ecp/|hudson|jenkins)", re.IGNORECASE,
)


UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.IGNORECASE)
CIAG_SZESNASTKOWY = re.compile(r"[0-9a-f]{16,}", re.IGNORECASE)
CIAG_LOSOWY = re.compile(r"^[A-Za-z0-9_]{16,}$")
CIAG_BASE64 = re.compile(r"[A-Za-z0-9_-]{20,}")
PRZEJSCIE_ZNAKOW = re.compile(r"(?<=[a-z])(?=[A-Z0-9])|(?<=[A-Z])(?=[0-9])|(?<=[0-9])(?=[A-Za-z])")
MIN_PRZEJSC_W_TOKENIE = 3
TOKEN_JWT = re.compile(r"^eyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}$")
CIAG_ALFANUMERYCZNY = re.compile(r"[A-Za-z0-9]+")
MIN_DLUGOSC_MIESZANEGO_TOKENU = 12
# Segment po tych ścieżkach to zawsze klucz dostępu (udostępnienia Nextcloud: `/s/<token>`, `/index.php/s/<token>`, `/public.php/dav/files/<token>`).
ADRES_EMAIL = re.compile(r"[^@/\s]@[^@/\s]+\.[A-Za-z]{2,}")
ZNACZNIK_IDENTYFIKATORA = ":id"


def _ciag_tokenu(ciag: str) -> bool:
    """Ciąg base64url długi jak token: cyfry i wielkie litery wymieszane z małymi, a nie zwykłe słowa połączone myślnikami."""
    if not (any(z.isdigit() for z in ciag) and any(z.isupper() or z == "_" for z in ciag)):
        return False
    return sum(len(PRZEJSCIE_ZNAKOW.findall(kawalek)) for kawalek in re.split(r"[-_]", ciag)) >= MIN_PRZEJSC_W_TOKENIE


def _mieszany_token(ciag: str) -> bool:
    return len(ciag) >= MIN_DLUGOSC_MIESZANEGO_TOKENU and any(z.isupper() for z in ciag) and any(z.islower() for z in ciag) and any(z.isdigit() for z in ciag)


def _po_prefiksie_tokenu(segmenty: list[str], i: int) -> bool:
    """Czy segment `i` stoi tuż po prefiksie, po którym zawsze następuje klucz dostępu."""
    if i >= 1 and segmenty[i - 1] == "s" and (i == 1 or i == 2 and segmenty[0] == "" or segmenty[i - 2] in ("", "index.php")):
        return True
    return i >= 4 and segmenty[i - 3:i] == ["public.php", "dav", "files"]


def wyglada_na_identyfikator(segment: str) -> bool:
    """Segment ścieżki zawierający UUID, ciąg co najmniej 16 znaków szesnastkowych (także po przedrostku, np.
    `nexus-a4452b3a…`) albo ciąg co najmniej 20 znaków base64url wyglądający na losowy bywa kluczem dostępu; token JWT
    i adres e-mail (np. w linku wypisania z listy) to dane, których statystyki nie mogą przechowywać.

    Zwykłe słowa połączone myślnikami (`sklep-i-katalog-produktow`) zostają: o tokenie świadczy mieszanie wielkich i małych
    liter oraz cyfr, a nie sama długość.
    """
    ma_cyfre = any(z.isdigit() for z in segment)
    ma_litere = any(z.isalpha() for z in segment)
    return bool(
        UUID.match(segment) or CIAG_SZESNASTKOWY.search(segment)
        or (CIAG_LOSOWY.match(segment) and ma_cyfre and ma_litere)
        or any(_ciag_tokenu(ciag) for ciag in CIAG_BASE64.findall(segment))
        or any(_mieszany_token(ciag) for ciag in CIAG_ALFANUMERYCZNY.findall(segment))
        or TOKEN_JWT.match(segment) or ADRES_EMAIL.search(segment)
    )


def maskuj_nazwe_kampanii(nazwa: str | None) -> str | None:
    """Nazwa kampanii z adresu wejścia jest daną od osoby trzeciej: e-mail, token albo identyfikator w niej jest zastępowany znacznikiem jak w ścieżkach."""
    return ZNACZNIK_IDENTYFIKATORA if nazwa and wyglada_na_identyfikator(nazwa) else nazwa


def zrodlo_wizyty(odsylacz: str, uri: str, host: str) -> tuple[str, str]:
    typ, nazwa = zrodla_ruchu.zrodlo(odsylacz, uri, host)
    return (typ, maskuj_nazwe_kampanii(nazwa) or "") if typ == zrodla_ruchu.ZRODLO_KAMPANIA else (typ, nazwa)


def sciezka_zadania(uri: str) -> str:
    """Ścieżka bez zapytania (wartości parametrów mogą nieść dane osobowe i tokeny), z identyfikatorami zamienionymi na „:id”."""
    sciezka = uri.split("?", 1)[0].split("#", 1)[0]
    try:
        sciezka = unquote(sciezka, errors="replace")
    except ValueError:
        pass
    czesci = sciezka.split("/")
    segmenty = [ZNACZNIK_IDENTYFIKATORA if s and (wyglada_na_identyfikator(s) or _po_prefiksie_tokenu(czesci, i)) else s for i, s in enumerate(czesci)]
    if len(segmenty) > 1 and segmenty[-1].lower() in PLIKI_INDEKSU:
        # `/` i `/index.html` to ta sama strona, więc w zestawieniach mają być jedną pozycją.
        segmenty[-1] = ""
    return ("/".join(segmenty) or "/")[:MAKS_DLUGOSC_SCIEZKI]


def sciezka_ukryta(sciezka: str) -> bool:
    """Ścieżka z segmentem zaczynającym się od kropki (`/.env`, `/.git/config`): plik konfiguracyjny, nie strona."""
    return any(segment.startswith(".") for segment in sciezka.split("/") if segment)


def czy_plik_techniczny(sciezka: str) -> bool:
    if sciezka_ukryta(sciezka):
        return True
    koniec = sciezka.rsplit("/", 1)[-1].lower()
    return "." in koniec and "." + koniec.rsplit(".", 1)[1] in ROZSZERZENIA_PLIKOW_TECHNICZNYCH


def czy_wywolanie_z_kodu(sec_fetch: str, akceptuje: str) -> bool:
    """Żądanie `fetch()` albo XHR: nagłówek `Sec-Fetch-Dest` inny niż dokument i ramka albo `Accept` prosi o JSON, a nie o stronę."""
    cel = sec_fetch.split("|", 1)[0]
    if cel and cel not in CELE_DOKUMENTOW:
        return True
    return "application/json" in akceptuje and "text/html" not in akceptuje


def czy_dokument(sciezka: str, typ_tresci: str, sec_fetch: str = "", akceptuje: str = "") -> bool:
    """Odpowiedź z typem HTML to dokument, o ile nie jest plikiem technicznym ani wywołaniem z kodu strony;
    bez typu (np. 304) rozstrzyga ścieżka: bez rozszerzenia pliku i poza zasobami."""
    if sciezka.startswith(PREFIKSY_NIE_DOKUMENTOW) or czy_plik_techniczny(sciezka) or czy_wywolanie_z_kodu(sec_fetch, akceptuje):
        return False
    if typ_tresci:
        return typ_tresci.startswith(TYPY_DOKUMENTOW)
    koniec = sciezka.rsplit("/", 1)[-1]
    rozszerzenie = "." + koniec.rsplit(".", 1)[1].lower() if "." in koniec else ""
    return rozszerzenie in ROZSZERZENIA_DOKUMENTOW


def czy_sondowanie_odpowiedzia_zastepcza(sciezka: str, wpis: dzienniki.Wpis) -> bool:
    """Odpowiedź HTML na prośbę o ukryty plik (`/.env`, `/.git/config`) albo o ścieżkę ze wzorca skanerów, zadaną jak otwarcie strony."""
    if not wpis.typ_tresci.startswith(TYPY_DOKUMENTOW) or czy_wywolanie_z_kodu(wpis.sec_fetch, wpis.akceptuje):
        return False
    return sciezka_ukryta(sciezka) or bool(SKANER.match(sciezka))


def czy_zasob_strony(sciezka: str, typ_tresci: str) -> bool:
    """Plik CSS albo JS strony; bez typu odpowiedzi (np. 304) rozstrzyga rozszerzenie."""
    if typ_tresci:
        return typ_tresci.startswith(TYPY_ZASOBOW_STRONY)
    return sciezka.rsplit("/", 1)[-1].lower().endswith(ROZSZERZENIA_ZASOBOW_STRONY)


def czy_dowod_przegladarki(sciezka: str, typ_tresci: str) -> bool:
    """Plik, który pobiera przeglądarka ładująca stronę, a nie skrypt: CSS, JS, obraz, font albo manifest; bez typu odpowiedzi (np. 304) rozstrzyga rozszerzenie."""
    if typ_tresci:
        return typ_tresci.startswith(TYPY_DOWODOW_PRZEGLADARKI)
    return sciezka.rsplit("/", 1)[-1].lower().endswith(ROZSZERZENIA_DOWODOW_PRZEGLADARKI)


@dataclass
class Sesja:
    id: int
    witryna: str
    ip: str
    agent_id: int
    poczatek: int
    koniec: int
    zrodlo_ustawione: bool
    odslon: int = 0
    bledow: int = 0
    wejscie: str | None = None
    wyjscie: str | None = None
    pierwsza_odslona: int | None = None
    ostatnia_odslona: int | None = None
    wiersze_odslon: int = 0
    wiersze_bledow: int = 0
    robot: str | None = None
    rodzaj_robota: str | None = None
    robot_agenta: klasyfikacja.Ruch | None = None
    skaner: int = 0
    aplikacja: int = 0
    rotacja_przegladarek: int = 0
    asn: int | None = None
    zasoby: bool = False
    nawigacja: bool = False
    klik_reklamy: int = 0
    powrot: int = 0
    kraj: str | None = None
    jezyk: str = ""
    pomiary: dict[str, int] = field(default_factory=dict)
    pomiar_ms: int = 0
    pomiar_n: int = 0
    zrodlo_typ: str = ""
    zrodlo: str = ""
    kampania: str | None = None
    dzien_poczatku: str = ""


@dataclass
class Statystyki:
    pliki: int = 0
    wiersze: int = 0
    wpisy: int = 0
    odslony: int = 0
    bledy: int = 0
    nowe_wizyty: int = 0
    pominiete_wiersze: int = 0
    pominiete_hosty: int = 0
    bledne_wpisy: int = 0
    czas_s: float = 0.0
    zakonczono_wczytywanie: bool = False
    pierwsze_wczytywanie: bool = False

    def dodaj(self, inne: "Statystyki") -> None:
        for pole in ("pliki", "wiersze", "wpisy", "odslony", "bledy", "nowe_wizyty", "pominiete_wiersze", "pominiete_hosty", "bledne_wpisy"):
            setattr(self, pole, getattr(self, pole) + getattr(inne, pole))


@dataclass
class StanPlikow:
    """Podpis (czas zmiany, rozmiar) każdego pliku po ostatnim pełnym przetworzeniu, żeby nie otwierać niezmienionych."""

    podpisy: dict[Path, tuple[int, int]] = field(default_factory=dict)


class Zbieracz:
    def __init__(self, baza: Baza, ustawienia: Odwiedziny, geolokalizacja: Geolokalizacja | None = None,
                 zegar: Callable[[], float] = time.time, rozwiaz: Rozwiazywacz = rozwiaz_dns, katalog_logow: Path | None = None) -> None:
        self.baza = baza
        self.ustawienia = ustawienia
        self.geolokalizacja = geolokalizacja
        self._zegar = zegar
        self._rozwiaz = rozwiaz
        self._katalog_logow = katalog_logow
        self._wlasna = klasyfikacja.SiecWlasna.z_ustawien(ustawienia.adresy_wewnetrzne)
        self._adresy_wlasciciela: dict[str, list[float]] = {}
        self._wal_do_skrocenia = False
        self.przerwa_s = ustawienia.przerwa_wizyty_min * 60
        self.otwarte: dict[tuple[str, str, int], Sesja] = {}
        self._agenci: dict[str, int] = {}
        self._zalogowane: dict[tuple[str, str, int], int] = {}
        self._dns: dict[str, tuple[str, bool]] = {}
        self._do_weryfikacji: set[str] = set()
        self._znane_witryny: set[str] = set()
        self._etapy: dict[str, str] = {}
        self._zmienione: dict[int, Sesja] = {}
        self._nowe_wiersze: list[tuple[int, int, str, int, int]] = []
        self._dni: set[tuple[str, str]] = set()
        self._widziane_witryny: dict[str, list[int]] = {}
        self._stan_plikow = StanPlikow()
        self.ostatnie_czyszczenie = 0.0
        self._maks_t = 0.0
        self._przebudowa = False
        # Witryny, w których pliki strony nie docierają do dziennika (np. za pamięcią podręczną CDN), z początkiem doby, od której to obowiązuje.
        self._bez_zasobow = [(host, poczatek_dnia(od)) for host, od, _, bez_zasobow in ustawienia.zmiany_zrodla if bez_zasobow]
        self._przebudowane: set[tuple[str, str]] = set()
        self._pominiete_dni: set[tuple[str, str]] = set()
        self._pierwsze_wpisy: dict[str, float] = {}
        self._pary_dni: dict[tuple[str, str], set[int]] = {}
        self._konce_starych_wizyt: dict[tuple[str, str, str], float | None] = {}

    # --- cykl ----------------------------------------------------------------------------------

    def cykl(self) -> Statystyki:
        """Jeden przebieg: nowe wpisy z dzienników, weryfikacja robotów, dopełnienie lokalizacji, agregaty i czyszczenie."""
        poczatek = time.monotonic()
        wynik = Statystyki()
        self._znane_witryny = dzienniki.witryny_z_konfiguracji(self.ustawienia.konfiguracje_caddy)
        self._zbierz_od_zera_po_zmianie_wersji()
        pierwsze = self._meta("historia_wczytana") is None
        wynik.pierwsze_wczytywanie = pierwsze
        self._przebudowa = self._meta("przebudowa") is not None
        self._pominiete_dni.clear()
        self._konce_starych_wizyt.clear()
        self._pierwsze_wpisy, self._pary_dni = self._przeskanuj_dzienniki() if self._przebudowa else ({}, {})
        self._przeklasyfikuj_po_zmianie_regul()
        self._odswiez_adresy_wlasciciela()
        pliki = self._pliki_do_przetworzenia()
        for _, sciezka, odcisk in pliki:
            wynik.dodaj(self._przetworz_plik(sciezka, odcisk))
            wynik.pliki += 1
        self._zakoncz_przebudowe(pliki)
        self._zapisz_witryny()
        if self.geolokalizacja is not None:
            self.geolokalizacja.otworz()
            self._uzupelnij_lokalizacje()
        self._weryfikuj_roboty()
        with self.baza.blokada:
            przelicz_zalegle(self.baza.polaczenie)
            if self._zegar() - self.ostatnie_czyszczenie >= ODSTEP_CZYSZCZENIA_S:
                usunieto = usun_stare_wizyty(self.baza.polaczenie, self._zegar(), self.ustawienia.retencja_dni)
                self.ostatnie_czyszczenie = self._zegar()
                # Agenci bez wizyt zniknęli z bazy, a zapamiętany identyfikator wskazywałby nieistniejący wiersz.
                self._agenci.clear()
                if usunieto:
                    self._wal_do_skrocenia = True
                    dziennik.info(f"odwiedziny: usunięto {usunieto} wizyt starszych niż {self.ustawienia.retencja_dni} dni (agregaty zostają)")
            if self._wal_do_skrocenia:
                # Czytnik trzymający bazę blokuje skrócenie, więc próba wraca w kolejnych przebiegach, aż się uda.
                self._wal_do_skrocenia = not skroc_wal(self.baza.polaczenie)
            if pierwsze:
                self._ustaw_meta("historia_wczytana", str(int(self._zegar())))
                wynik.zakonczono_wczytywanie = True
        wynik.czas_s = time.monotonic() - poczatek
        self._zapisz_stan_zbierania(wynik)
        return wynik

    def _pliki_do_przetworzenia(self) -> list[tuple[float, Path, str]]:
        """Pliki zmienione od ostatniego przebiegu, od najstarszego (wg pierwszego wpisu), żeby wizyty łączyły się chronologicznie."""
        kandydaci = []
        for sciezka in dzienniki.znajdz_pliki(self.ustawienia.katalogi_dziennikow):
            try:
                stan = sciezka.stat()
            except OSError:
                continue
            podpis = (stan.st_mtime_ns, stan.st_size)
            if self._stan_plikow.podpisy.get(sciezka) == podpis:
                continue
            odcisk = dzienniki.odcisk_pliku(sciezka)
            if odcisk is None:
                continue
            kandydaci.append((odcisk[1] if odcisk[1] is not None else float("inf"), sciezka, odcisk[0]))
        return sorted(kandydaci)

    # --- plik ----------------------------------------------------------------------------------

    def _przetworz_plik(self, sciezka: Path, odcisk: str) -> Statystyki:
        wynik = Statystyki()
        try:
            stan = sciezka.stat()
            rozmiar = dzienniki.rozmiar_tresci(sciezka)
        except OSError:
            return wynik
        wiersz = self.baza.polaczenie.execute("SELECT pozycja FROM pliki_dziennikow WHERE odcisk = ?", (odcisk,)).fetchone()
        pozycja = int(wiersz["pozycja"]) if wiersz is not None else 0
        if pozycja > rozmiar:
            dziennik.blad(f"odwiedziny: plik {sciezka} jest krótszy niż zapamiętana pozycja ({pozycja} > {rozmiar}); czytam od początku")
            pozycja = 0
        etap = sciezka.parent.parent.name
        try:
            czytnik = dzienniki.CzytnikWierszy(sciezka)
        except OSError as blad:
            dziennik.blad_zrodla("odwiedziny-odczyt", blad)
            return wynik
        with czytnik:
            pozycja = self._czytaj_porcje(czytnik, sciezka, odcisk, etap, pozycja, rozmiar, wynik)
        if pozycja is not None and pozycja >= rozmiar:
            self._stan_plikow.podpisy[sciezka] = (stan.st_mtime_ns, stan.st_size)
        return wynik

    def _czytaj_porcje(self, czytnik: dzienniki.CzytnikWierszy, sciezka: Path, odcisk: str, etap: str, pozycja: int, rozmiar: int, wynik: Statystyki) -> int | None:
        """Przetwarza kolejne porcje od `pozycja` do końca treści i zwraca pozycję, na której skończono.

        Błąd odczytu pliku trafia do dziennika i kończy przetwarzanie tego pliku (zwraca None); błąd przy obróbce wizyt
        wychodzi wyżej po wycofaniu porcji, żeby nie został po nim częściowy zapis.
        """
        while pozycja < rozmiar:
            try:
                wiersze, nowa = czytnik.czytaj(pozycja, PORCJA_ODCZYTU_B)
            except OSError as blad:
                dziennik.blad_zrodla("odwiedziny-odczyt", blad)
                return None
            if nowa == pozycja:
                break
            with self.baza.blokada:
                try:
                    wynik.dodaj(self._wpisy(wiersze, etap))
                    self._zapisz_zmiany()
                    self.baza.polaczenie.execute(
                        "INSERT INTO pliki_dziennikow (odcisk, sciezka, pozycja, rozmiar, zmieniono) VALUES (?, ?, ?, ?, ?) "
                        "ON CONFLICT (odcisk) DO UPDATE SET sciezka = excluded.sciezka, pozycja = excluded.pozycja, rozmiar = excluded.rozmiar, zmieniono = excluded.zmieniono",
                        (odcisk, str(sciezka), nowa, rozmiar, self._zegar()),
                    )
                    self.baza.polaczenie.commit()
                except BaseException:
                    self._wycofaj_porcje()
                    raise
            pozycja = nowa
            time.sleep(PRZERWA_MIEDZY_PORCJAMI_S)
        return pozycja

    def _wycofaj_porcje(self) -> None:
        """Porcja bez zapisanej pozycji przyjdzie ponownie w następnym przebiegu, więc jej częściowe wizyty nie mogą zostać w bazie.

        Otwarte wizyty i pamięć agentów mogą wskazywać wiersze wycofanej transakcji, dlatego zaczynają się od nowa.
        """
        self.baza.polaczenie.rollback()
        self.otwarte.clear()
        self._agenci.clear()
        self._zalogowane.clear()
        self._zmienione.clear()
        self._nowe_wiersze.clear()
        self._dni.clear()
        self._do_weryfikacji.clear()
        self._przebudowane.clear()

    def _wpisy(self, wiersze: list[bytes], etap: str) -> Statystyki:
        wynik = Statystyki()
        for surowy in wiersze:
            if not surowy.strip():
                continue
            wynik.wiersze += 1
            wpis = dzienniki.parsuj_wiersz(surowy)
            if wpis is None:
                wynik.pominiete_wiersze += 1
                continue
            if self._znane_witryny and wpis.host not in self._znane_witryny:
                wynik.pominiete_hosty += 1
                continue
            if not NAJWCZESNIEJSZY_CZAS_WPISU <= wpis.t <= self._zegar() + TOLERANCJA_CZASU_Z_PRZYSZLOSCI_S:
                wynik.pominiete_wiersze += 1
                continue
            wynik.wpisy += 1
            if self._przebudowa and (not self._dzien_do_przebudowy(wpis.host, wpis.t) or self._kontynuuje_stara_wizyte(wpis)):
                continue
            self._maks_t = max(self._maks_t, wpis.t)
            self._etapy[wpis.host] = etap
            try:
                self._przetworz_wpis(wpis, wynik)
            except (sqlite3.Error, OSError):
                raise
            except Exception as blad:  # noqa: BLE001 — jeden niepoprawny wpis nie może zatrzymać zbierania na zawsze
                wynik.bledne_wpisy += 1
                dziennik.blad_zrodla("odwiedziny-wpis", blad)
        if len(self.otwarte) > MAKS_OTWARTYCH_WIZYT:
            granica = self._maks_t - self.przerwa_s
            self.otwarte = {k: s for k, s in self.otwarte.items() if s.koniec >= granica}
        return wynik

    # --- wpis → wizyta -------------------------------------------------------------------------

    def _przetworz_wpis(self, wpis: dzienniki.Wpis, wynik: Statystyki) -> None:
        sciezka = sciezka_zadania(wpis.uri)
        if sciezka == PREFIKS_POMIARU or sciezka.startswith(PREFIKS_POMIARU + "/"):
            self._zanotuj_pomiar(wpis)
            return
        if sciezka == SCIEZKA_SESJI_APLIKACJI and (wpis.host == HOST_APLIKACJI_WLASCICIELA or wpis.host.endswith("." + HOST_APLIKACJI_WLASCICIELA)):
            # Strona pyta o stan logowania u każdego gościa; zalogowanego wskazuje dopiero odpowiedź udana (bez sesji jest 401).
            if 200 <= wpis.status < 300:
                self._zanotuj_sprawdzenie_logowania(wpis)
            return
        udane_pobranie = wpis.metoda == "GET" and (200 <= wpis.status < 300 or wpis.status == 304)
        if wpis.status >= 400 and wpis.metoda != "OPTIONS":
            blad = True
        elif udane_pobranie and czy_dokument(sciezka, wpis.typ_tresci, wpis.sec_fetch, wpis.akceptuje):
            blad = False
        elif udane_pobranie and czy_sondowanie_odpowiedzia_zastepcza(sciezka, wpis):
            # Aplikacja oddaje stronę HTML także na `/.env` czy `/.git/config`: to błędny adres ukryty pod kodem 200, nie odsłona.
            blad = True
        else:
            if udane_pobranie and czy_dowod_przegladarki(sciezka, wpis.typ_tresci):
                self._zanotuj_zasob_strony(wpis, int(wpis.t))
            return
        agent = modul_agentow.rozpoznaj(wpis.agent)
        agent_id = self._id_agenta(wpis.agent, agent)
        t = int(wpis.t)
        sesja = self.otwarte.get((wpis.host, wpis.ip, agent_id))
        if sesja is not None and not (sesja.poczatek - self.przerwa_s <= t <= sesja.koniec + self.przerwa_s):
            sesja = None
        if sesja is None:
            sesja = self._nowa_sesja(wpis, agent, agent_id, t)
            wynik.nowe_wizyty += 1
        self._zmienione[sesja.id] = sesja
        sesja.koniec = max(sesja.koniec, t)
        sesja.poczatek = min(sesja.poczatek, t)
        if not sesja.aplikacja and self._sprawdzono_logowanie(wpis.host, wpis.ip, agent_id, t):
            sesja.aplikacja = 1
            self._ustal_rodzaj(sesja)
        if SKANER.match(sciezka) and not sesja.skaner:
            # Aplikacja z odpowiedzią zastępczą oddaje 200 także dla `/.env`, więc skanera poznaje się po ścieżce, a nie po statusie.
            sesja.skaner = 1
            self._ustal_rodzaj(sesja)
        if not sesja.nawigacja and not blad and (wpis.status == 304 or wpis.sec_fetch == NAGLOWKI_NAWIGACJI_PRZEGLADARKI):
            # Sam nagłówek nawigacji i odpowiedź 304 na dokument wpisują także narzędzia pobierające strony, więc to dowód słaby.
            sesja.nawigacja = True
            self._ustal_rodzaj(sesja)
        if blad:
            sesja.bledow += 1
            wynik.bledy += 1
            if sesja.wiersze_bledow < MAKS_WIERSZY_BLEDOW_NA_WIZYTE:
                sesja.wiersze_bledow += 1
                self._nowe_wiersze.append((sesja.id, t, sciezka, wpis.status, 1))
            return
        wynik.odslony += 1
        if sesja.odslon == 0 and not sesja.zrodlo_ustawione:
            sesja.zrodlo_typ, sesja.zrodlo = zrodlo_wizyty(wpis.odsylacz, wpis.uri, wpis.host)
            sesja.kampania = maskuj_nazwe_kampanii(zrodla_ruchu.nazwa_kampanii(wpis.uri))
            sesja.klik_reklamy = int(sesja.klik_reklamy or zrodla_ruchu.klik_reklamy(wpis.uri))
            sesja.zrodlo_ustawione = True
        sesja.odslon += 1
        if sesja.wejscie is None:
            sesja.wejscie = sciezka
        sesja.wyjscie = sciezka
        sesja.pierwsza_odslona = t if sesja.pierwsza_odslona is None else min(sesja.pierwsza_odslona, t)
        sesja.ostatnia_odslona = t if sesja.ostatnia_odslona is None else max(sesja.ostatnia_odslona, t)
        self._ustal_rodzaj(sesja)
        if sesja.wiersze_odslon < MAKS_WIERSZY_ODSLON_NA_WIZYTE:
            sesja.wiersze_odslon += 1
            self._nowe_wiersze.append((sesja.id, t, sciezka, wpis.status, 0))

    def _ustal_rodzaj(self, sesja: Sesja) -> None:
        """Rodzaj ruchu otwartej wizyty (robot, ruch własny, centrum danych, przeglądarka bez zasobów) po każdej jej zmianie."""
        ruch = klasyfikacja.ustal_robota(
            ip=sesja.ip, asn=sesja.asn, odslon=sesja.odslon, zasoby=sesja.zasoby, skaner=bool(sesja.skaner), robot_agenta=sesja.robot_agenta,
            wlasna=self._wlasna, adresy_wlasciciela=self._adresy_wlasciciela, poczatek=sesja.poczatek, koniec=sesja.koniec,
            aplikacja=bool(sesja.aplikacja), rotacja_przegladarek=bool(sesja.rotacja_przegladarek), nawigacja=sesja.nawigacja,
            pomiar=sesja.pomiar_n > 0, kraj=sesja.kraj, jezyk=sesja.jezyk, zrodlo_typ=sesja.zrodlo_typ, powrot=bool(sesja.powrot),
            dowod_posredni=self._dowod_posredni(sesja.witryna, sesja.poczatek, bool(sesja.klik_reklamy), sesja.kraj, sesja.jezyk),
        )
        sesja.robot, sesja.rodzaj_robota = ruch if ruch is not None else (None, None)

    def _dowod_posredni(self, host: str, poczatek: float, klik_reklamy: bool, kraj: str | None, jezyk: str | None) -> bool:
        """Kliknięcie reklamy, polski kraj i polski język na witrynie, której pliki strony nie trafiają do dziennika, zastępują mocny dowód przeglądarki.

        Poza centrami danych (te klasyfikacja rozstrzyga wcześniej) taki odwiedzający jest prawdziwą osobą: robot nie klika reklamy z polskiej sieci
        z polskim językiem, a brak plików CSS i JS w dzienniku wynika z pamięci podręcznej, a nie z automatu.
        """
        if not (klik_reklamy and kraj == klasyfikacja.KRAJ_WITRYN and jezyk == klasyfikacja.JEZYK_WITRYN):
            return False
        cel = self.ustawienia.aliasy.get(host, host)
        return any(cel == witryna and poczatek >= od for witryna, od in self._bez_zasobow)

    def _otwarta_sesja(self, wpis: dzienniki.Wpis) -> Sesja | None:
        tekst = wpis.agent[:500]
        agent_id = self._agenci.get(tekst)
        if agent_id is None:
            # Pamięć agentów jest czyszczona po usunięciu starych wizyt, a otwarta wizyta może należeć do agenta spoza niej.
            wiersz = self.baza.polaczenie.execute("SELECT id FROM agenci WHERE tekst = ?", (tekst,)).fetchone()
            if wiersz is None:
                return None
            agent_id = self._agenci[tekst] = int(wiersz["id"])
        return self.otwarte.get((wpis.host, wpis.ip, agent_id))

    def _zanotuj_zasob_strony(self, wpis: dzienniki.Wpis, t: int) -> None:
        """Przeglądarka, która pobrała też pliki CSS i JS strony, wczytała ją naprawdę; z sieci centrum danych to możliwy człowiek przez VPN.

        Zasoby nie zakładają wizyt ani nie wydłużają ich: liczy się tylko pobranie w obrębie wizyty, którą otworzył dokument.
        """
        sesja = self._otwarta_sesja(wpis)
        if sesja is None or sesja.zasoby or not (sesja.poczatek - self.przerwa_s <= t <= sesja.koniec + self.przerwa_s):
            return
        self._oznacz_zasoby(sesja)

    def _oznacz_zasoby(self, sesja: Sesja) -> None:
        sesja.zasoby = True
        self._zmienione[sesja.id] = sesja
        self._ustal_rodzaj(sesja)

    def _zanotuj_pomiar(self, wpis: dzienniki.Wpis) -> None:
        """Żądanie `/_o` ze skryptu pomiaru: największy zmierzony czas każdej odsłony (identyfikator `i`) dolicza się do wizyty.

        Pomiar zakłada się tylko dla wpisu zgodnego z formatem i wiarygodnego wobec wizyty, którą otworzył dokument: nie dłuższego
        niż wizyta (z przerwą), nie liczniejszego niż jej strony i nie przychodzącego długo po jej końcu. Samo wejście `e=w` z czasem 0
        niczego nie dowodzi, więc nie zmienia rodzaju wizyty; dowodem przeglądarki jest dopiero pomiar z czasem większym od zera.
        """
        if not 200 <= wpis.status < 300:
            return
        parametry = parse_qs(urlsplit(wpis.uri).query)

        def pole(nazwa: str) -> str:
            return (parametry.get(nazwa) or [""])[0]

        identyfikator, czas_tekst = pole("i"), pole("c")
        if pole("v") != WERSJA_FORMATU_POMIARU or not IDENTYFIKATOR_ODSLONY.fullmatch(identyfikator) or not LICZBA_POMIARU.fullmatch(czas_tekst):
            return
        czas_ms = min(int(czas_tekst), MAKS_CZAS_ODSLONY_MS)
        sesja = self._otwarta_sesja(wpis)
        if sesja is None:
            return
        zapas_s = self._zapas_pomiaru_s(sesja)
        if wpis.t > sesja.koniec + zapas_s or wpis.t - czas_ms / 1000 < sesja.poczatek - TOLERANCJA_POCZATKU_POMIARU_S:
            return
        if czas_ms == 0 and pole("e") != "k":
            return
        if identyfikator not in sesja.pomiary and len(sesja.pomiary) >= max(sesja.odslon, 1) + 3:
            return
        poprzedni = sesja.pomiary.get(identyfikator, 0)
        if czas_ms <= poprzedni:
            return
        if sesja.pomiar_ms - poprzedni + czas_ms > (sesja.koniec - sesja.poczatek + zapas_s) * 1000:
            return
        sesja.pomiary[identyfikator] = czas_ms
        sesja.pomiar_ms, sesja.pomiar_n = sum(sesja.pomiary.values()), len(sesja.pomiary)
        self._oznacz_zasoby(sesja)

    def _zapas_pomiaru_s(self, sesja: Sesja) -> int:
        """Czas, o jaki pomiar może wyprzedzić ostatnie żądanie wizyty: wizyta jednej strony ma tylko kilka minut, wizyta wielu stron przerwę wizyty."""
        return min(self.przerwa_s, DOPUSZCZALNY_CZAS_PO_OSTATNIEJ_ODSLONIE_S) if sesja.odslon <= 1 else self.przerwa_s

    def _zanotuj_sprawdzenie_logowania(self, wpis: dzienniki.Wpis) -> None:
        """Zapytanie o stan logowania nie jest odsłoną ani błędem; wizyta, w której padło, jest ruchem zalogowanego użytkownika aplikacji.

        Adres nie trafia do pliku adresów właściciela: odpowiedź na `/api/auth/me` nie mówi, kto jest zalogowany, a po uruchomieniu
        Nexusa dla klientów zalogowany to także klient. Właściciela wskazują wyłącznie jego pełne logowania do diagnostyki.
        """
        agent_id = self._id_agenta(wpis.agent, modul_agentow.rozpoznaj(wpis.agent))
        t = int(wpis.t)
        klucz = (wpis.host, wpis.ip, agent_id)
        if len(self._zalogowane) >= MAKS_OTWARTYCH_WIZYT:
            self._zalogowane.clear()
        self._zalogowane[klucz] = t
        sesja = self.otwarte.get(klucz)
        if sesja is not None and not sesja.aplikacja and sesja.poczatek - self.przerwa_s <= t <= sesja.koniec + self.przerwa_s:
            sesja.aplikacja = 1
            self._zmienione[sesja.id] = sesja
            self._ustal_rodzaj(sesja)

    def _sprawdzono_logowanie(self, host: str, ip: str, agent_id: int, t: int) -> bool:
        zapamietane = self._zalogowane.get((host, ip, agent_id))
        return zapamietane is not None and abs(t - zapamietane) <= self.przerwa_s

    def _sprawdz_rotacje_przegladarek(self, sesja: Sesja, t: int) -> None:
        """Adres, z którego w ciągu godziny przyszło wiele różnych nagłówków przeglądarki, to jeden automat, a nie wielu ludzi."""
        polaczenie = self.baza.polaczenie
        wiersze = polaczenie.execute(
            "SELECT w.id AS id, w.agent_id AS agent_id, w.rotacja_przegladarek AS znacznik FROM wizyty w JOIN agenci a ON a.id = w.agent_id "
            "WHERE w.ip = ? AND w.poczatek BETWEEN ? AND ? AND a.robot IS NULL", (sesja.ip, t - OKNO_ROTACJI_PRZEGLADAREK_S, t + OKNO_ROTACJI_PRZEGLADAREK_S),
        ).fetchall()
        prog = MAKS_PRZEGLADAREK_Z_ADRESU_MOBILNEGO if sesja.asn in klasyfikacja.ASN_MOBILNE else MAKS_PRZEGLADAREK_Z_ADRESU
        if len({w["agent_id"] for w in wiersze}) <= prog:
            return
        self._ustaw_znacznik(wiersze, "rotacja_przegladarek")

    def _ustaw_znacznik(self, wiersze: list[sqlite3.Row], kolumna: str) -> None:
        """Ustawia znacznik wizyty (`rotacja_przegladarek` albo `powrot`) wizytom z wierszy `id` i `znacznik` i ponownie ustala ich rodzaj ruchu.

        Wizyty otwarte lub zmienione w tej porcji są poprawiane w pamięci, a reszta w bazie razem z dniami do przeliczenia agregatów.
        """
        polaczenie = self.baza.polaczenie
        w_pamieci = {s.id: s for s in (*self.otwarte.values(), *self._zmienione.values())}
        w_bazie = []
        for wiersz in wiersze:
            otwarta = w_pamieci.get(wiersz["id"])
            if otwarta is not None:
                if not getattr(otwarta, kolumna):
                    setattr(otwarta, kolumna, 1)
                    self._zmienione[otwarta.id] = otwarta
                    self._ustal_rodzaj(otwarta)
            elif not wiersz["znacznik"]:
                w_bazie.append(wiersz["id"])
        dni = set()
        for poczatek in range(0, len(w_bazie), 500):
            porcja = w_bazie[poczatek:poczatek + 500]
            znaki = ",".join("?" * len(porcja))
            polaczenie.execute(f"UPDATE wizyty SET {kolumna} = 1 WHERE id IN ({znaki})", porcja)
            for wiersz in polaczenie.execute(f"{WYBOR_DO_KLASYFIKACJI} WHERE w.id IN ({znaki})", porcja).fetchall():
                if self._zapisz_rodzaj(wiersz, wiersz["asn"]):
                    dni.add((dzien_z_czasu(wiersz["poczatek"]), wiersz["witryna"]))
        oznacz_do_przeliczenia(polaczenie, dni)

    def _sprawdz_powrot(self, sesja: Sesja) -> None:
        """Przeglądarka (ten sam adres i nagłówek), która wróciła, jest bardziej wiarygodna niż jednorazowe wejście: oba jej wizyty dostają znacznik powrotu."""
        poprzednie = self.baza.polaczenie.execute(
            "SELECT id, powrot AS znacznik FROM wizyty WHERE ip = ? AND agent_id = ? AND id <> ?", (sesja.ip, sesja.agent_id, sesja.id),
        ).fetchall()
        if not poprzednie:
            return
        sesja.powrot = 1
        self._ustal_rodzaj(sesja)
        self._ustaw_znacznik(poprzednie, "powrot")

    def _nowa_sesja(self, wpis: dzienniki.Wpis, agent: modul_agentow.Agent, agent_id: int, t: int) -> Sesja:
        lokalizacja = self.geolokalizacja.szukaj(wpis.ip) if self.geolokalizacja is not None and self.geolokalizacja.dostepna else None
        typ_zrodla, zrodlo = zrodlo_wizyty(wpis.odsylacz, wpis.uri, wpis.host)
        robot = agent.robot
        weryfikacja = self._weryfikacja_z_pamieci(wpis.ip, robot.domeny) if robot is not None and robot.domeny else None
        sesja = Sesja(
            id=0, witryna=wpis.host, ip=wpis.ip, agent_id=agent_id, poczatek=t, koniec=t, zrodlo_ustawione=False,
            robot_agenta=(robot.nazwa, robot.rodzaj) if robot else None, asn=lokalizacja.asn if lokalizacja else None,
            zrodlo_typ=typ_zrodla, zrodlo=zrodlo, dzien_poczatku=dzien_z_czasu(t), kraj=lokalizacja.kraj if lokalizacja else None,
            jezyk=zrodla_ruchu.jezyk(wpis.jezyk), kampania=maskuj_nazwe_kampanii(zrodla_ruchu.nazwa_kampanii(wpis.uri)), klik_reklamy=int(zrodla_ruchu.klik_reklamy(wpis.uri)),
        )
        # Pobrania CSS i JS przychodzą po dokumencie, więc wizyta zaczyna jako ruch bez zasobów, a `_oznacz_zasoby` to poprawia.
        self._ustal_rodzaj(sesja)
        kolumny = (
            wpis.host, t, t, wpis.ip, agent_id,
            lokalizacja.kraj if lokalizacja else None, lokalizacja.miasto if lokalizacja else None,
            lokalizacja.asn if lokalizacja else None, lokalizacja.firma if lokalizacja else None, 1 if lokalizacja else 0,
            sesja.jezyk, typ_zrodla, zrodlo,
            sesja.robot, sesja.rodzaj_robota, weryfikacja, sesja.kampania, sesja.klik_reklamy,
        )
        kursor = self.baza.polaczenie.execute(
            "INSERT INTO wizyty (witryna, poczatek, koniec, ip, agent_id, kraj, miasto, asn, firma, geo, jezyk, zrodlo_typ, zrodlo, robot, rodzaj_robota, weryfikacja, kampania, klik_reklamy) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", kolumny,
        )
        sesja.id = int(kursor.lastrowid or 0)
        self.otwarte[(wpis.host, wpis.ip, agent_id)] = sesja
        if robot is not None and robot.domeny and weryfikacja is None:
            self._do_weryfikacji.add(wpis.ip)
        if robot is None:
            self._sprawdz_rotacje_przegladarek(sesja, t)
            self._sprawdz_powrot(sesja)
        return sesja

    def _id_agenta(self, tekst: str, agent: modul_agentow.Agent) -> int:
        tekst = tekst[:500]
        znany = self._agenci.get(tekst)
        if znany is not None:
            return znany
        robot = agent.robot
        polaczenie = self.baza.polaczenie
        polaczenie.execute(
            "INSERT OR IGNORE INTO agenci (tekst, urzadzenie, system, przegladarka, robot, rodzaj_robota, domeny) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (tekst, agent.urzadzenie, agent.system, agent.przegladarka, robot.nazwa if robot else None, robot.rodzaj if robot else None,
             " ".join(robot.domeny) if robot else ""),
        )
        identyfikator = int(polaczenie.execute("SELECT id FROM agenci WHERE tekst = ?", (tekst,)).fetchone()["id"])
        if len(self._agenci) >= MAKS_AGENTOW_W_PAMIECI:
            self._agenci.clear()
        self._agenci[tekst] = identyfikator
        return identyfikator

    # --- zapis ---------------------------------------------------------------------------------

    def _zapisz_zmiany(self) -> None:
        polaczenie = self.baza.polaczenie
        if self._nowe_wiersze:
            polaczenie.executemany("INSERT INTO odslony (wizyta_id, t, sciezka, status, blad) VALUES (?, ?, ?, ?, ?)", self._nowe_wiersze)
            self._nowe_wiersze.clear()
        if self._zmienione:
            polaczenie.executemany(
                "UPDATE wizyty SET poczatek = ?, koniec = ?, odslon = ?, bledow = ?, wejscie = ?, wyjscie = ?, pierwsza_odslona = ?, ostatnia_odslona = ?, "
                "wiersze_odslon = ?, wiersze_bledow = ?, robot = ?, rodzaj_robota = ?, skaner = ?, zasoby = ?, zrodlo_typ = ?, zrodlo = ?, "
                "pomiar_ms = ?, pomiar_n = ?, aplikacja = ?, rotacja_przegladarek = ?, nawigacja = ?, powrot = ?, kampania = ?, klik_reklamy = ? WHERE id = ?",
                [(s.poczatek, s.koniec, s.odslon, s.bledow, s.wejscie, s.wyjscie, s.pierwsza_odslona, s.ostatnia_odslona, s.wiersze_odslon,
                  s.wiersze_bledow, s.robot, s.rodzaj_robota, s.skaner, int(s.zasoby), s.zrodlo_typ, s.zrodlo, s.pomiar_ms, s.pomiar_n, s.aplikacja, s.rotacja_przegladarek,
                  int(s.nawigacja), s.powrot, s.kampania, s.klik_reklamy, s.id)
                 for s in self._zmienione.values()],
            )
            for s in self._zmienione.values():
                self._dni.add((dzien_z_czasu(s.poczatek), s.witryna))
                self._dni.add((s.dzien_poczatku, s.witryna))
                s.dzien_poczatku = dzien_z_czasu(s.poczatek)
                self._widziane_witryny.setdefault(s.witryna, [s.poczatek, s.koniec])
                widziane = self._widziane_witryny[s.witryna]
                widziane[0], widziane[1] = min(widziane[0], s.poczatek), max(widziane[1], s.koniec)
            self._zmienione.clear()
        if self._dni:
            oznacz_do_przeliczenia(polaczenie, self._dni)
            self._dni.clear()

    def _zapisz_witryny(self) -> None:
        """Lista hostów z konfiguracji i z dzienników z grupą i domeną nadrzędną; hosty bez ruchu zostają na liście z pustymi datami.

        Grupa jest liczona od nowa dla wszystkich zapisanych hostów, więc zmiana list w ustawieniach działa bez ponownego zbierania danych.
        """
        with self.baza.blokada:
            polaczenie = self.baza.polaczenie
            zapisane = {w["host"]: w["etap"] for w in polaczenie.execute("SELECT host, etap FROM witryny")}
            hosty = self._znane_witryny | set(self._widziane_witryny) | set(zapisane)
            for host in sorted(hosty):
                grupa = grupa_witryny(host, self._etapy.get(host) or zapisane.get(host), self.ustawienia)
                zakres = self._widziane_witryny.get(host)
                polaczenie.execute(
                    "INSERT INTO witryny (host, grupa, etap, pierwszy, ostatni, nadrzedna) VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (host) DO UPDATE SET "
                    "grupa = excluded.grupa, nadrzedna = excluded.nadrzedna, etap = COALESCE(excluded.etap, etap), "
                    "pierwszy = CASE WHEN excluded.pierwszy IS NULL THEN pierwszy ELSE MIN(COALESCE(pierwszy, excluded.pierwszy), excluded.pierwszy) END, "
                    "ostatni = CASE WHEN excluded.ostatni IS NULL THEN ostatni ELSE MAX(COALESCE(ostatni, excluded.ostatni), excluded.ostatni) END",
                    (host, grupa, self._etapy.get(host), zakres[0] if zakres else None, zakres[1] if zakres else None,
                     nadrzedna_witryny(host, grupa, self.ustawienia)),
                )
            self._widziane_witryny.clear()
            polaczenie.commit()

    # --- roboty, lokalizacja -------------------------------------------------------------------

    def _weryfikacja_z_pamieci(self, ip: str, domeny: tuple[str, ...]) -> int | None:
        wpis = self._dns.get(ip)
        if wpis is None:
            wiersz = self.baza.polaczenie.execute("SELECT nazwa_hosta, zgodny, sprawdzono FROM dns_roboty WHERE ip = ?", (ip,)).fetchone()
            if wiersz is None or self._zegar() - wiersz["sprawdzono"] > WAZNOSC_DNS_S:
                return None
            wpis = self._dns[ip] = (wiersz["nazwa_hosta"], bool(wiersz["zgodny"]))
        return 1 if wpis[1] and nazwa_w_domenie(wpis[0], domeny) else 0

    def _weryfikuj_roboty(self) -> None:
        """Sprawdza odwrotnym DNS adresy robotów wyszukiwarek, które czekają na potwierdzenie (porcja na przebieg)."""
        with self.baza.blokada:
            polaczenie = self.baza.polaczenie
            czekajace = {w["ip"] for w in polaczenie.execute(
                "SELECT DISTINCT w.ip AS ip FROM wizyty w JOIN agenci a ON a.id = w.agent_id WHERE w.weryfikacja IS NULL AND a.domeny != '' LIMIT ?",
                (PORCJA_WERYFIKACJI_DNS,),
            ).fetchall()} | set(list(self._do_weryfikacji)[:PORCJA_WERYFIKACJI_DNS])
        wyniki = rozwiaz_wiele(sorted(czekajace)[:PORCJA_WERYFIKACJI_DNS], self._rozwiaz)
        with self.baza.blokada:
            polaczenie = self.baza.polaczenie
            teraz = int(self._zegar())
            for ip, rozwiazanie in wyniki.items():
                self._do_weryfikacji.discard(ip)
                if rozwiazanie is None:
                    continue
                self._dns[ip] = rozwiazanie
                polaczenie.execute(
                    "INSERT OR REPLACE INTO dns_roboty (ip, nazwa_hosta, zgodny, sprawdzono) VALUES (?, ?, ?, ?)",
                    (ip, rozwiazanie[0], int(rozwiazanie[1]), teraz),
                )
                dni = set()
                for wiersz in polaczenie.execute(
                    "SELECT w.id AS id, w.poczatek AS poczatek, w.witryna AS witryna, a.domeny AS domeny FROM wizyty w JOIN agenci a ON a.id = w.agent_id "
                    "WHERE w.ip = ? AND w.weryfikacja IS NULL AND a.domeny != ''", (ip,),
                ).fetchall():
                    zgodna = rozwiazanie[1] and nazwa_w_domenie(rozwiazanie[0], wiersz["domeny"].split())
                    polaczenie.execute("UPDATE wizyty SET weryfikacja = ? WHERE id = ?", (1 if zgodna else 0, wiersz["id"]))
                    dni.add((dzien_z_czasu(wiersz["poczatek"]), wiersz["witryna"]))
                oznacz_do_przeliczenia(polaczenie, dni)
            polaczenie.commit()

    def _uzupelnij_lokalizacje(self) -> None:
        """Wizyty zapisane, zanim baza lokalizacji była dostępna, dostają kraj, miasto i dostawcę po jej pobraniu."""
        geo = self.geolokalizacja
        if geo is None or not geo.dostepna:
            return
        with self.baza.blokada:
            polaczenie = self.baza.polaczenie
            wiersze = polaczenie.execute(
                f"{WYBOR_DO_KLASYFIKACJI} WHERE w.geo = 0 LIMIT ?", (PORCJA_UZUPELNIANIA_GEO,),
            ).fetchall()
            dni = set()
            asn_wizyt: dict[int, tuple[int | None, str | None]] = {}
            for wiersz in wiersze:
                lokalizacja = geo.szukaj(wiersz["ip"])
                if lokalizacja is None:
                    continue
                polaczenie.execute(
                    "UPDATE wizyty SET kraj = ?, miasto = ?, asn = ?, firma = ?, geo = 1 WHERE id = ?",
                    (lokalizacja.kraj, lokalizacja.miasto, lokalizacja.asn, lokalizacja.firma, wiersz["id"]),
                )
                asn_wizyt[wiersz["id"]] = (lokalizacja.asn, lokalizacja.kraj)
                self._zapisz_rodzaj(wiersz, lokalizacja.asn, lokalizacja.kraj)
                dni.add((dzien_z_czasu(wiersz["poczatek"]), wiersz["witryna"]))
            oznacz_do_przeliczenia(polaczenie, dni)
            polaczenie.commit()
            for sesja in self.otwarte.values():
                if sesja.id in asn_wizyt:
                    sesja.asn, sesja.kraj = asn_wizyt[sesja.id]

    # --- rodzaj ruchu zapisanych wizyt ---------------------------------------------------------

    def _zapisz_rodzaj(self, wiersz: sqlite3.Row, asn: int | None, kraj: str | None = None) -> bool:
        """Ustala rodzaj ruchu zapisanej wizyty i zapisuje go, gdy się zmienił; True, gdy wizyta zmieniła rodzaj.

        `kraj` podaje się, gdy wiersz został wybrany przed uzupełnieniem lokalizacji.
        """
        agent = (wiersz["robot_agenta"], wiersz["rodzaj_agenta"]) if wiersz["robot_agenta"] is not None else None
        ruch = klasyfikacja.ustal_robota(
            ip=wiersz["ip"], asn=asn, odslon=wiersz["odslon"], zasoby=bool(wiersz["zasoby"]), skaner=bool(wiersz["skaner"]), robot_agenta=agent,
            wlasna=self._wlasna, adresy_wlasciciela=self._adresy_wlasciciela, poczatek=wiersz["poczatek"], koniec=wiersz["koniec"],
            aplikacja=bool(wiersz["aplikacja"]), rotacja_przegladarek=bool(wiersz["rotacja_przegladarek"]), nawigacja=bool(wiersz["nawigacja"]),
            pomiar=wiersz["pomiar_n"] > 0, kraj=kraj or wiersz["kraj"], jezyk=wiersz["jezyk"], zrodlo_typ=wiersz["zrodlo_typ"], powrot=bool(wiersz["powrot"]),
            dowod_posredni=self._dowod_posredni(wiersz["witryna"], wiersz["poczatek"], bool(wiersz["klik_reklamy"]), kraj or wiersz["kraj"], wiersz["jezyk"]),
        )
        nowy = ruch if ruch is not None else (None, None)
        if nowy == (wiersz["robot"], wiersz["rodzaj_robota"]):
            return False
        self.baza.polaczenie.execute("UPDATE wizyty SET robot = ?, rodzaj_robota = ? WHERE id = ?", (*nowy, wiersz["id"]))
        return True

    def _przeklasyfikuj(self, warunek: str, argumenty: tuple[object, ...]) -> int:
        """Ponownie ustala rodzaj ruchu wizyt spełniających warunek, partiami; dni zmienionych wizyt idą do przeliczenia agregatów."""
        zmieniono = 0
        ostatni_id = 0
        while True:
            with self.baza.blokada:
                polaczenie = self.baza.polaczenie
                wiersze = polaczenie.execute(
                    f"{WYBOR_DO_KLASYFIKACJI} WHERE w.id > ? AND ({warunek}) ORDER BY w.id LIMIT ?", (ostatni_id, *argumenty, PORCJA_PRZEKLASYFIKOWANIA),
                ).fetchall()
                if not wiersze:
                    return zmieniono
                dni = set()
                for wiersz in wiersze:
                    if self._zapisz_rodzaj(wiersz, wiersz["asn"]):
                        zmieniono += 1
                        dni.add((dzien_z_czasu(wiersz["poczatek"]), wiersz["witryna"]))
                oznacz_do_przeliczenia(polaczenie, dni)
                polaczenie.commit()
            ostatni_id = wiersze[-1]["id"]

    def _zbierz_od_zera_po_zmianie_wersji(self) -> None:
        """Po zmianie wersji zbierania wizyty i odsłony dni, które są jeszcze w dziennikach Caddy, powstają od nowa; pozostałe dni zostają.

        Wizyty zapisane starszą wersją mogą mieć niezamaskowane ścieżki i dawny rodzaj ruchu, a dzienniki Caddy są pełniejszym źródłem niż baza.
        Dzienniki rotują, więc baza bywa jedynym zapisem starszych dni: nic nie jest kasowane z góry. Dzień danej witryny jest czyszczony
        (wizyty, odsłony i agregaty sprzed zmiany wersji), dopiero gdy w dzienniku pojawi się jego pierwszy wpis, i od razu zastępowany
        przeliczeniem. Pierwszy dzień dziennika bywa niepełny (rotacja usuwa najstarsze pliki), więc jest przeliczany z tego, co zostało.
        """
        with self.baza.blokada:
            if self._meta("wersja_zbierania") == WERSJA_ZBIERANIA:
                return
            polaczenie = self.baza.polaczenie
            polaczenie.execute("DELETE FROM pliki_dziennikow")
            polaczenie.execute("DELETE FROM przebudowane_dni")
            polaczenie.execute("DELETE FROM meta WHERE klucz IN ('historia_wczytana', 'klasyfikacja', 'ostatni_cykl', 'przebudowa')")
            polaczenie.commit()
            if polaczenie.execute("SELECT 1 FROM wizyty LIMIT 1").fetchone() is not None:
                self._ustaw_meta("przebudowa", "1")
                self._odswiez_agentow()
            self._ustaw_meta("wersja_zbierania", WERSJA_ZBIERANIA)
        self.otwarte.clear()
        self._agenci.clear()
        self._zalogowane.clear()
        self._dns.clear()
        self._do_weryfikacji.clear()
        self._zmienione.clear()
        self._nowe_wiersze.clear()
        self._dni.clear()
        self._widziane_witryny.clear()
        self._stan_plikow.podpisy.clear()
        self._przebudowane.clear()
        self._wal_do_skrocenia = True
        dziennik.info("odwiedziny: nowa wersja zbierania, wizyty dni z dzienników Caddy są przeliczane od nowa (dni bez dziennika zostają)")

    def _odswiez_agentow(self) -> None:
        """Rodzaj programu zapisany przy agencie pochodzi z tabeli rozpoznań, która mogła się zmienić razem z wersją zbierania."""
        polaczenie = self.baza.polaczenie
        for wiersz in polaczenie.execute("SELECT id, tekst FROM agenci").fetchall():
            agent = modul_agentow.rozpoznaj(wiersz["tekst"])
            robot = agent.robot
            polaczenie.execute(
                "UPDATE agenci SET urzadzenie = ?, system = ?, przegladarka = ?, robot = ?, rodzaj_robota = ?, domeny = ? WHERE id = ?",
                (agent.urzadzenie, agent.system, agent.przegladarka, robot.nazwa if robot else None, robot.rodzaj if robot else None, " ".join(robot.domeny) if robot else "", wiersz["id"]),
            )
        polaczenie.commit()

    def _przeskanuj_dzienniki(self) -> tuple[dict[str, float], dict[tuple[str, str], set[int]]]:
        """Czas najstarszego wpisu każdego hosta w dziennikach, które są jeszcze na dysku (rotacja usuwa najstarsze pliki), i pary adres + nagłówek każdego dnia hosta.

        Pary liczą się ze wszystkich wpisów, więc miara nie zależy od reguł odsłon, które zmieniają się między wersjami.
        """
        najwczesniej: dict[str, float] = {}
        pary: dict[tuple[str, str], set[int]] = {}
        for sciezka in dzienniki.znajdz_pliki(self.ustawienia.katalogi_dziennikow):
            try:
                rozmiar = dzienniki.rozmiar_tresci(sciezka)
                with dzienniki.CzytnikWierszy(sciezka) as czytnik:
                    pozycja = 0
                    while pozycja < rozmiar:
                        wiersze, nowa = czytnik.czytaj(pozycja, PORCJA_ODCZYTU_B)
                        if nowa == pozycja:
                            break
                        pozycja = nowa
                        for surowy in wiersze:
                            wpis = dzienniki.parsuj_wiersz(surowy) if surowy.strip() else None
                            if wpis is not None and NAJWCZESNIEJSZY_CZAS_WPISU <= wpis.t <= self._zegar() + TOLERANCJA_CZASU_Z_PRZYSZLOSCI_S:
                                najwczesniej[wpis.host] = min(najwczesniej.get(wpis.host, wpis.t), wpis.t)
                                pary.setdefault((dzien_z_czasu(wpis.t), wpis.host), set()).add(hash((wpis.ip, wpis.agent[:500])))
            except OSError as blad:
                dziennik.blad_zrodla("odwiedziny-odczyt", blad)
        return najwczesniej, pary

    def _dzien_do_przebudowy(self, host: str, t: float) -> bool:
        """Czy dzień wpisu ma być przebudowany z dziennika; False, gdy dziennik hosta zaczyna się w środku dnia, a baza ma ten dzień.

        Rotacja Caddy usuwa najstarsze pliki, więc pierwszy dzień dziennika bywa niepełny; przebudowa zastąpiłaby pełne dane z bazy
        okrojonymi. Taki dzień zostaje ze starymi wizytami i agregatami (są tylko przeklasyfikowane z zapisanych pól), a jego wpisy są pomijane.
        Dzień bez danych w bazie przebudowuje się zawsze, bo nie ma czego stracić. Decyzję o przebudowie zapisuje `_oczysc_dzien_przebudowy`.
        """
        dzien = dzien_z_czasu(t)
        if (dzien, host) in self._przebudowane:
            return True
        if (dzien, host) in self._pominiete_dni:
            return False
        polaczenie = self.baza.polaczenie
        if polaczenie.execute("SELECT 1 FROM przebudowane_dni WHERE dzien = ? AND witryna = ?", (dzien, host)).fetchone() is not None:
            self._przebudowane.add((dzien, host))
            return True
        od, do = poczatek_dnia(dzien), poczatek_dnia(nastepny_dzien(dzien))
        zapisane = polaczenie.execute(
            "SELECT w.ip AS ip, a.tekst AS agent FROM wizyty w JOIN agenci a ON a.id = w.agent_id WHERE w.witryna = ? AND w.poczatek >= ? AND w.poczatek < ?", (host, od, do),
        ).fetchall()
        ma_dane = bool(zapisane) or polaczenie.execute("SELECT 1 FROM agregaty WHERE witryna = ? AND dzien = ? LIMIT 1", (host, dzien)).fetchone() is not None
        # Dziennik zaczyna się w środku dnia albo ma dziurę (brak pliku): wśród odwiedzających zapisanych w bazie z tego dnia (adres + nagłówek)
        # wyraźnie za mało ma jakikolwiek wpis w dzienniku. Pełny dzień ma wpisy każdego z nich, niezależnie od tego, jak reguły liczą odsłony.
        pary_dziennika = self._pary_dni.get((dzien, host), set())
        zapisane_pary = {hash((w["ip"], w["agent"])) for w in zapisane}
        niepelny = self._pierwsze_wpisy.get(host, 0.0) > od or len(zapisane_pary & pary_dziennika) < PROG_KOMPLETNOSCI_DNIA * len(zapisane_pary)
        if niepelny and ma_dane:
            self._pominiete_dni.add((dzien, host))
            return False
        self._oczysc_dzien_przebudowy(host, dzien, od, do)
        return True

    def _kontynuuje_stara_wizyte(self, wpis: dzienniki.Wpis) -> bool:
        """Wpis, który przypada przed końcem (powiększonym o przerwę wizyty) starej wizyty z pominiętego dnia poprzedniego: ten sam host, adres i nagłówek.

        Wizyta z pominiętego dnia zostaje w bazie z końcem policzonym z pełnego dziennika, więc jej ciąg dalszy po północy, choćby trwał godzinami,
        nie może zakładać drugiej wizyty w następnym dniu. Koniec starej wizyty ustala się raz na odwiedzającego i zapamiętuje.
        """
        if not self._pominiete_dni:
            return False
        klucz = (wpis.host, wpis.ip, wpis.agent[:500])
        if klucz not in self._konce_starych_wizyt:
            od = poczatek_dnia(dzien_z_czasu(wpis.t))
            if (dzien_z_czasu(od - 1), wpis.host) not in self._pominiete_dni:
                return False
            self._konce_starych_wizyt[klucz] = self.baza.polaczenie.execute(
                "SELECT MAX(w.koniec) FROM wizyty w JOIN agenci a ON a.id = w.agent_id WHERE w.witryna = ? AND w.ip = ? AND a.tekst = ? AND w.poczatek < ? AND w.koniec >= ?",
                (wpis.host, wpis.ip, wpis.agent[:500], od, wpis.t - self.przerwa_s),
            ).fetchone()[0]
        koniec = self._konce_starych_wizyt[klucz]
        return koniec is not None and wpis.t <= koniec + self.przerwa_s

    def _oczysc_dzien_przebudowy(self, host: str, dzien: str, od: int, do: int) -> None:
        """Czyści dzień witryny wracający z dziennika (wizyty, odsłony i agregaty sprzed zmiany wersji) w transakcji porcji i zapisuje to w `przebudowane_dni`."""
        polaczenie = self.baza.polaczenie
        stare = "SELECT id FROM wizyty WHERE witryna = ? AND poczatek >= ? AND poczatek < ?"
        argumenty = (host, od, do)
        polaczenie.execute(f"DELETE FROM odslony WHERE wizyta_id IN ({stare})", argumenty)
        polaczenie.execute(f"DELETE FROM wizyty WHERE id IN ({stare})", argumenty)
        polaczenie.execute("DELETE FROM agregaty WHERE dzien = ? AND witryna = ?", (dzien, host))
        polaczenie.execute("INSERT INTO przebudowane_dni (dzien, witryna) VALUES (?, ?)", (dzien, host))
        self._przebudowane.add((dzien, host))

    def _zakoncz_przebudowe(self, pliki: list[tuple[float, Path, str]]) -> None:
        """Przebudowa kończy się po przetworzeniu wszystkich plików; do tego czasu każdy przebieg dalej czyści dni wracające z dzienników."""
        if not self._przebudowa or not all(sciezka in self._stan_plikow.podpisy for _, sciezka, _ in pliki):
            return
        with self.baza.blokada:
            self.baza.polaczenie.execute("DELETE FROM przebudowane_dni")
            self.baza.polaczenie.execute("DELETE FROM meta WHERE klucz = 'przebudowa'")
            self.baza.polaczenie.commit()
        self._przebudowa = False
        self._przebudowane.clear()
        self._pominiete_dni.clear()
        self._konce_starych_wizyt.clear()

    def _przeklasyfikuj_po_zmianie_regul(self) -> None:
        """Wizyty zapisane według dawnych reguł (albo dawnej listy adresów własnych) dostają nowy rodzaj ruchu raz po zmianie reguł."""
        ustawienia = self.ustawienia
        odcisk = hashlib.sha256(json.dumps([ustawienia.adresy_wewnetrzne, ustawienia.pomijaj_adresy_logowania], sort_keys=True).encode()).hexdigest()[:16]
        podpis = f"{klasyfikacja.WERSJA_REGUL}:{odcisk}"
        with self.baza.blokada:
            if self._meta("klasyfikacja") == podpis:
                return
        zmieniono = self._przeklasyfikuj("1=1", ())
        with self.baza.blokada:
            self._ustaw_meta("klasyfikacja", podpis)
        if zmieniono:
            dziennik.info(f"odwiedziny: zmieniono rodzaj ruchu {zmieniono} zapisanych wizyt według aktualnych reguł")

    def _odswiez_adresy_wlasciciela(self) -> None:
        """Adresy, z których właściciel loguje się do diagnostyki, są ruchem własnym; zapisane wcześniej wizyty z nowych adresów też."""
        if not self.ustawienia.pomijaj_adresy_logowania:
            nowe: dict[str, list[float]] = {}
        else:
            try:
                modul_adresow.importuj_historie(self.baza.katalog, self._katalog_logow)
                nowe = modul_adresow.wczytaj(self.baza.katalog)
            except OSError as blad:
                dziennik.blad_zrodla("odwiedziny-adresy-wlasciciela", blad)
                return
        if nowe == self._adresy_wlasciciela:
            return
        zmienione = sorted({ip for ip in nowe.keys() | self._adresy_wlasciciela.keys() if nowe.get(ip) != self._adresy_wlasciciela.get(ip)})
        self._adresy_wlasciciela = nowe
        for sesja in self.otwarte.values():
            if sesja.ip in zmienione:
                self._ustal_rodzaj(sesja)
        for poczatek in range(0, len(zmienione), 100):
            porcja = zmienione[poczatek:poczatek + 100]
            self._przeklasyfikuj(f"w.ip IN ({','.join('?' * len(porcja))})", tuple(porcja))

    # --- stan ----------------------------------------------------------------------------------

    def _meta(self, klucz: str) -> str | None:
        wiersz = self.baza.polaczenie.execute("SELECT wartosc FROM meta WHERE klucz = ?", (klucz,)).fetchone()
        return wiersz["wartosc"] if wiersz is not None else None

    def _ustaw_meta(self, klucz: str, wartosc: str) -> None:
        self.baza.polaczenie.execute("INSERT OR REPLACE INTO meta (klucz, wartosc) VALUES (?, ?)", (klucz, wartosc))
        self.baza.polaczenie.commit()

    def _zapisz_stan_zbierania(self, wynik: Statystyki) -> None:
        with self.baza.blokada:
            self._ustaw_meta("ostatni_cykl", json.dumps({
                "czas": int(self._zegar()), "wpisy": wynik.wpisy, "odslony": wynik.odslony, "wizyty": wynik.nowe_wizyty,
                "czas_s": round(wynik.czas_s, 2), "pominiete_hosty": wynik.pominiete_hosty,
            }))

