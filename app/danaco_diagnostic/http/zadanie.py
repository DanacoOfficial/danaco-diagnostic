"""Żądanie i odpowiedź w warstwie HTTP: `Zadanie` to widok jednego żądania dla trasy (adres, nagłówki, sesja, źródło, treść), `Odpowiedz`
to to, co trasa zwraca (status, treść albo `Strumien`, nagłówki). Trasy nie piszą do gniazda same: odpowiedź wysyła `Obsluga`.

Ten moduł nie zna domen (błędy przez `bledy.py`). Wymagania wobec żądania (sesja, źródło, limit treści) trasa deklaruje w `Trasa`
(`rejestr_tras.py`); `Obsluga` stosuje je przed wywołaniem trasy, używając metod niżej."""

import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from http import HTTPStatus
from typing import Any, BinaryIO, Protocol
from urllib.parse import parse_qs, urlsplit

from ..interfejs.aplikacja import Aplikacja
from ..rdzen.dziennik import dziennik
from ..rdzen.kontekst import bajty_tekst
from ..ustawienia import Ustawienia
from .bledy import BladAkcji, blad_json
from .limity import MAKS_TRESC_B

# Rola sesji konta próbnego (tak samo nazywa się `ROLA_DOWODY` w `uwierzytelnianie.py`; zgodność pilnuje `testy/test_http_rejestr.py`).
ROLA_KONTA_PROBNEGO = "dowody"
# Pliki aplikacji i pakiety, które strona otwarta z dysku wczytuje jako skrypty z innego pochodzenia, dostają ten nagłówek zamiast `same-origin`.
ZASOB_DLA_STRONY_Z_DYSKU = ("Cross-Origin-Resource-Policy", "cross-origin")
TYP_JSON = "application/json; charset=utf-8"


class Usluga(Protocol):
    """To, czego trasy HTTP potrzebują od usługi (`usluga.Usluga`; w testach atrapa o tym samym kształcie): współpracownicy obszarów
    i odczyty stanu. Konkretne typy współpracowników zna moduł `usluga`; tu wystarczy ich obecność."""

    ustawienia: Ustawienia
    uwierzytelnianie: Any
    aplikacja: Aplikacja
    akcje: Any
    logowanie: Any
    push: Any
    dodawanie: Any
    zadania_serwerow: Any
    odczyty: Any
    pliki: Any
    podglady_uprawnien: Any
    wyniki_maszyn: Any
    zarzadzanie_poczta: Any
    asystent: Any
    config: Any
    terminale: Any
    odwiedziny: Any
    monitor_stron: Any
    sasiedzi: Any

    def akcje_dostepne(self) -> tuple[bool, str | None]: ...

    def stan_lokalny_json(self) -> bytes | None: ...

    def stan_zbiorczy_json(self) -> bytes | None: ...

    def strona_html(self) -> bytes | None: ...

    def po_zmianie_kosza(self, serwer: str, czekaj: bool = True) -> None: ...


def dozwolone_zrodla(adresy_strony: tuple[str, ...]) -> set[str]:
    """Źródła (nagłówek Origin) przyjmowane przez API: plik otwarty z dysku (`null`) i adresy strony."""
    zrodla = {"null"}
    for adres in adresy_strony:
        czesci = urlsplit(adres)
        zrodla.add(f"{czesci.scheme}://{czesci.netloc}")
        if czesci.hostname == "127.0.0.1":
            zrodla.add(f"{czesci.scheme}://localhost:{czesci.port}" if czesci.port else f"{czesci.scheme}://localhost")
    return zrodla


def adresy_sasiadow(ustawienia: Ustawienia) -> set[str]:
    """Adresy, z których przychodzą polecenia i odczyty stanu między serwerami: pętla zwrotna i hosty z adresów sąsiadów."""
    adresy = {"127.0.0.1"}
    for sasiad in ustawienia.sasiedzi:
        for adres in sasiad.adresy:
            host = urlsplit(adres).hostname
            if host:
                adresy.add(host)
    return adresy


def liczba_ascii(tekst: str) -> bool:
    """Same cyfry 0–9; `str.isdigit` przepuszcza też cyfry Unicode (np. „²”), których `int()` nie przyjmuje."""
    return tekst.isascii() and tekst.isdigit()


@dataclass
class Strumien:
    """Treść odpowiedzi przesyłana kawałkami po wysłaniu nagłówków: bajty (plik), słownik (zdarzenie `text/event-stream`) albo `None`
    (sygnał życia strumienia zdarzeń). `zakoncz` wykonuje się zawsze na końcu (także po zerwaniu połączenia); `zdarzenie_bledu` to ostatnie
    zdarzenie wysyłane stronie, gdy strumień przerwie nieoczekiwany błąd po wysłaniu nagłówków."""

    kawalki: Iterable[bytes | dict[str, Any] | None]
    zakoncz: Callable[[], None] | None = None
    dlugosc: int | None = None
    zdarzenie_bledu: dict[str, Any] | None = None


@dataclass
class Odpowiedz:
    status: HTTPStatus
    tresc: bytes | Strumien
    typ: str = TYP_JSON
    naglowki: list[tuple[str, str]] = field(default_factory=list)  # dodatkowe; zastępują nagłówki stałe o tej samej nazwie
    cors: bool = True


def odpowiedz_json(dane: Any, status: HTTPStatus = HTTPStatus.OK, cors: bool = True) -> Odpowiedz:
    return Odpowiedz(status, json.dumps(dane, ensure_ascii=False).encode("utf-8"), cors=cors)


def odpowiedz_blad(kod: str, komunikat: str, cors: bool = True, **dodatkowe: Any) -> Odpowiedz:
    """Odpowiedź błędu ze statusem z tablicy kodów (`bledy.py`); odmowy wynikające z wyjątku `BladAkcji` idą tą samą drogą."""
    status, tresc = blad_json(kod, komunikat, **dodatkowe)
    return Odpowiedz(status, tresc, cors=cors)


class Zadanie:
    """Jedno żądanie widziane przez trasę. Tworzy je `Obsluga`; trasa dostaje je jako jedyny argument i zwraca `Odpowiedz`."""

    def __init__(self, obsluga: Any) -> None:
        self._obsluga = obsluga
        self.metoda: str = obsluga.command
        self.sciezka: str = urlsplit(obsluga.path).path
        self.zdarzenie: str | None = None  # nazwa zdarzenia w dzienniku akcji dla odmów źródła i treści (z `Trasa.zdarzenie`)
        self.maks_tresci_b: int | None = None  # limit treści JSON (z `Trasa.maks_tresci_b`)
        self.zalogowany = False  # sesja była ważna (False dla narzędzia lokalnego bez sesji, gdy trasa na to pozwala)
        self.tresc_odczytana = False  # treść żądania została (w całości albo częściowo) odebrana; inaczej `Obsluga` ją porzuci po odmowie
        self._dane: dict[str, Any] | None = None

    # --- żądanie -----------------------------------------------------------------------------------------------------------------

    @property
    def usluga(self) -> Usluga:
        return self._obsluga.server.usluga

    @property
    def przez_caddy(self) -> bool:
        """Żądanie przyszło przez Caddy z internetu — bez wyjątków dla narzędzi lokalnych."""
        return bool(getattr(self._obsluga.server, "przez_caddy", False))

    def naglowek(self, nazwa: str, domyslny: str | None = None) -> str | None:
        return self._obsluga.headers.get(nazwa, domyslny)

    @property
    def pochodzenie(self) -> str | None:
        """Nagłówek Origin żądania (None, gdy go nie ma)."""
        return self.naglowek("Origin")

    def zrodlo(self) -> str:
        """Adres klienta; przez Caddy z jego nagłówka X-Forwarded-For (Caddy zastępuje wpis od klienta własnym adresem połączenia)."""
        if self.przez_caddy:
            pierwszy = (self.naglowek("X-Forwarded-For") or "").split(",")[0].strip()
            return pierwszy or "nieznany"
        return str(self._obsluga.client_address[0])

    @property
    def klucz_sesji(self) -> str | None:
        rodzaj, _, klucz = (self.naglowek("Authorization") or "").partition(" ")
        return klucz.strip() if rodzaj == "Bearer" and klucz.strip() else None

    def zapytanie(self) -> dict[str, list[str]]:
        """Parametry adresu (po znaku `?`) z wszystkimi wartościami."""
        return parse_qs(urlsplit(self._obsluga.path).query)

    def parametry(self) -> dict[str, str]:
        """Parametry adresu z pierwszą wartością każdego."""
        return {k: v[0] for k, v in self.zapytanie().items()}

    def parametr(self, nazwa: str) -> str:
        """Pierwsza wartość parametru adresu albo pusty tekst."""
        return (self.zapytanie().get(nazwa) or [""])[0]

    # --- źródło, sesja, adresy sąsiadów ------------------------------------------------------------------------------------------

    def zrodla_strony(self) -> set[str]:
        ustawienia = self.usluga.ustawienia
        return dozwolone_zrodla(tuple(ustawienia.adresy_strony) + ((ustawienia.adres_publiczny,) if ustawienia.adres_publiczny else ()))

    def naglowki_cors(self) -> list[tuple[str, str]]:
        pochodzenie = self.pochodzenie
        if pochodzenie is None or pochodzenie not in self.zrodla_strony():
            return []
        return [
            ("Access-Control-Allow-Origin", pochodzenie),
            ("Vary", "Origin"),
            ("Access-Control-Allow-Methods", "GET, POST, OPTIONS"),
            ("Access-Control-Allow-Headers", "Content-Type, Authorization"),
            ("Access-Control-Allow-Private-Network", "true"),
            ("Access-Control-Max-Age", "600"),
        ]

    def sprawdz_zrodlo(self) -> None:
        """POST z przeglądarki wymaga dozwolonego Origin; bez Origin wolno tylko z 127.0.0.1 (curl, testy). Odmowa trafia do dziennika akcji."""
        pochodzenie = self.pochodzenie
        try:
            if pochodzenie is None:
                if self.przez_caddy or self.zrodlo() != "127.0.0.1":
                    raise BladAkcji("zrodlo-niedozwolone", "To żądanie nie pochodzi ze strony diagnostyki.")
            elif pochodzenie not in self.zrodla_strony() or (self.przez_caddy and pochodzenie == "null"):
                # „null” wysyła plik otwarty z dysku, ale też obca strona w ramce z sandbox — przez Caddy go nie przyjmujemy.
                raise BladAkcji("zrodlo-niedozwolone", "To żądanie pochodzi z niedozwolonej strony.")
        except BladAkcji as blad:
            self.odmowa_do_dziennika(blad)
            raise

    def sprawdz_sesje(self, aktywnosc: bool) -> bool:
        """True przy ważnej sesji; False tylko dla narzędzi lokalnych (127.0.0.1 bez Origin i bez sesji, nie przez Caddy).
        Każde inne żądanie bez ważnej sesji kończy się odmową `sesja-wygasla`. `aktywnosc` przedłuża ważność sesji."""
        klucz = self.klucz_sesji
        if not self.przez_caddy and klucz is None and self.pochodzenie is None and self.zrodlo() == "127.0.0.1":
            return False
        ustawienia = self.usluga.ustawienia
        if not ustawienia.serwer_wydaje_polecenia:
            raise BladAkcji("zrodlo-niedozwolone", f"Logowanie i podgląd stanu działają przez serwer {ustawienia.serwer_akcji}.")
        self.usluga.uwierzytelnianie.sprawdz_sesje(klucz, self.zrodlo(), aktywnosc)
        return True

    def tylko_sasiedzi(self, komunikat: str) -> None:
        """Trasa tylko dla innych serwerów Danaco: nie przez Caddy, bez Origin, z adresu z listy sąsiadów. Odmowa trafia do dziennika akcji."""
        if self.przez_caddy or self.pochodzenie is not None or self.zrodlo() not in adresy_sasiadow(self.usluga.ustawienia):
            blad = BladAkcji("zrodlo-niedozwolone", komunikat)
            self.odmowa_do_dziennika(blad)
            raise blad

    def odmowa_do_dziennika(self, blad: BladAkcji) -> None:
        """Odmowa źródła albo treści jako ostrzeżenie w dzienniku akcji (tylko trasy z nazwą zdarzenia; odmowa sesji nie jest wpisem)."""
        if self.zdarzenie is not None:
            dziennik.akcja("ostrzezenie", zdarzenie=self.zdarzenie, zrodlo=self.zrodlo(), wynik=f"odmowa:{blad.kod}", komunikat=blad.komunikat)

    # --- treść -------------------------------------------------------------------------------------------------------------------

    def dlugosc_tresci(self) -> int | None:
        """Długość treści z nagłówka Content-Length (None, gdy brakuje albo nie jest liczbą z cyfr ASCII)."""
        dlugosc = self.naglowek("Content-Length", "") or ""
        return int(dlugosc) if liczba_ascii(dlugosc) else None

    def czytaj_tresc(self, dlugosc: int) -> bytes:
        """Jedyne miejsce odczytu treści żądania do pamięci: zapamiętuje, że treść została odebrana (inaczej `Obsluga` porzuci ją po odmowie)."""
        self.tresc_odczytana = True
        return self._obsluga.rfile.read(dlugosc)

    def strumien_tresci(self) -> BinaryIO:
        """Treść żądania jako strumień do przekazania dalej bez buforowania w usłudze (wysyłanie plików)."""
        self.tresc_odczytana = True
        return self._obsluga.rfile

    def tresc(self, maks_b: int) -> bytes:
        """Treść żądania o typie `application/json` i długości do `maks_b` bajtów; czytana dopiero po sprawdzeniu nagłówków."""
        typ = (self.naglowek("Content-Type") or "").split(";")[0].strip().lower()
        if typ != "application/json":
            raise BladAkcji("zle-zadanie", "Żądanie musi mieć typ application/json.")
        dlugosc = self.dlugosc_tresci()
        if dlugosc is None:
            raise BladAkcji("zle-zadanie", "Żądanie nie ma długości treści.")
        if dlugosc > maks_b:
            raise BladAkcji("zle-zadanie", f"Treść żądania jest za duża (limit {bajty_tekst(maks_b)}).")
        return self.czytaj_tresc(dlugosc)

    def json(self) -> dict[str, Any]:
        """Treść żądania jako obiekt JSON (limit z deklaracji trasy); czytana raz. Odmowa formatu trafia do dziennika akcji."""
        if self._dane is None:
            try:
                try:
                    dane = json.loads(self.tresc(self.maks_tresci_b if self.maks_tresci_b is not None else MAKS_TRESC_B))
                except ValueError as blad:
                    raise BladAkcji("zle-zadanie", "Treść żądania nie jest poprawnym JSON.") from blad
                if not isinstance(dane, dict):
                    raise BladAkcji("zle-zadanie", "Treść żądania musi być obiektem JSON.")
            except BladAkcji as blad:
                self.odmowa_do_dziennika(blad)
                raise
            self._dane = dane
        return self._dane
