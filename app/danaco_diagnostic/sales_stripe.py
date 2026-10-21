"""Klient Stripe tylko do odczytu dla strony „Sprzedaż”: klucz z pliku, rozpoznanie trybu (live/test) i rodzaju klucza, strony wyników, ponowienia.

Zasady:
- klucz czyta wyłącznie ten moduł, z pliku o prawach 0600 (domyślnie `<sekrety>/stripe-odczyt`); wartość nigdy nie trafia do dziennika, wyjątku ani odpowiedzi API
  (komunikaty błędów Stripe są oczyszczane z kształtu klucza);
- wysyłane są wyłącznie żądania GET (metodę wymusza `KlientStripe.pobierz`), więc nawet klucz pełny niczego na koncie nie zmieni;
- domyślnie przyjmowany jest tylko klucz ograniczony (`rk_…`); klucz pełny (`sk_…`) wymaga jawnej zgody w ustawieniach (`stripe.dopusc_klucz_pelny`);
- transport jest wymienny (testy używają atrapy, nic nie wychodzi do sieci).
"""

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ADRES_API = "https://api.stripe.com"
WERSJA_API_DOMYSLNA = "2024-06-20"
LIMIT_CZASU_S = 20.0
MAKS_ODPOWIEDZ_B = 8 * 1024 * 1024
MAKS_PONOWIEN = 3
WZORZEC_KLUCZA = re.compile(r"\b(?:sk|rk|pk)_(?:live|test)_[A-Za-z0-9_*]{4,}")
WZORZEC_KSZTALTU = re.compile(r"^(sk|rk)_(live|test)_[A-Za-z0-9]{16,}$")


class BladStripe(Exception):
    """Błąd warstwy Stripe z kodem maszynowym i zdaniem po polsku (bez wartości klucza)."""

    def __init__(self, kod: str, komunikat: str, **dodatkowe: Any) -> None:
        super().__init__(komunikat)
        self.kod = kod
        self.komunikat = komunikat
        self.dodatkowe = dodatkowe


def oczysc_tekst(tekst: str) -> str:
    """Usuwa z tekstu wszystko, co wygląda jak klucz Stripe."""
    return WZORZEC_KLUCZA.sub("[klucz]", tekst)


class KluczStripe:
    """Klucz API: wartość jest ukryta w `repr`, a tryb i rodzaj to jedyne, co wolno pokazać."""

    __slots__ = ("_wartosc", "tryb", "ograniczony")

    def __init__(self, wartosc: str, tryb: str, ograniczony: bool) -> None:
        self._wartosc = wartosc
        self.tryb = tryb
        self.ograniczony = ograniczony

    def __repr__(self) -> str:
        return f"KluczStripe(tryb={self.tryb!r}, ograniczony={self.ograniczony!r})"

    __str__ = __repr__

    def naglowek(self) -> str:
        return "Bearer " + self._wartosc


def wczytaj_klucz(sciezka: Path, dopusc_klucz_pelny: bool = False) -> KluczStripe:
    """Klucz z pliku. Błędy: `brak-klucza` (nie ma pliku), `klucz-niepoprawny`, `klucz-pelny` (klucz `sk_…` bez zgody w ustawieniach)."""
    try:
        zawartosc = Path(sciezka).read_text(encoding="utf-8")
    except FileNotFoundError as blad:
        raise BladStripe("stripe-brak-klucza", "Brak klucza Stripe tylko do odczytu na serwerze danaco-nexus (plik nie istnieje).") from blad
    except OSError as blad:
        raise BladStripe("stripe-brak-klucza", f"Nie można odczytać pliku z kluczem Stripe ({blad.strerror}).") from blad
    wartosc = zawartosc.strip().splitlines()[0].strip() if zawartosc.strip() else ""
    dopasowanie = WZORZEC_KSZTALTU.match(wartosc)
    if not dopasowanie:
        raise BladStripe("stripe-klucz-niepoprawny", "Plik z kluczem Stripe nie zawiera klucza w znanym kształcie (sk_… albo rk_…).")
    ograniczony = dopasowanie.group(1) == "rk"
    if not ograniczony and not dopusc_klucz_pelny:
        raise BladStripe("stripe-klucz-pelny", "Plik zawiera klucz pełny (sk_…) umożliwiający zapis na koncie Stripe. Strona wymaga klucza ograniczonego tylko do odczytu (rk_…).")
    return KluczStripe(wartosc, dopasowanie.group(2), ograniczony)


Transport = Callable[[str, dict[str, str], float], tuple[int, bytes]]


def transport_http(adres: str, naglowki: dict[str, str], limit_s: float) -> tuple[int, bytes]:
    """Domyślny transport: GET przez urllib; kody 4xx/5xx wracają jako zwykła odpowiedź."""
    zadanie = urllib.request.Request(adres, headers=naglowki, method="GET")
    try:
        with urllib.request.urlopen(zadanie, timeout=limit_s) as odpowiedz:  # noqa: S310 — adres zbudowany z ADRES_API
            return odpowiedz.status, odpowiedz.read(MAKS_ODPOWIEDZ_B)
    except urllib.error.HTTPError as blad:
        return blad.code, blad.read(MAKS_ODPOWIEDZ_B)
    except (urllib.error.URLError, TimeoutError, OSError) as blad:
        raise BladStripe("stripe-brak-polaczenia", "Nie udało się połączyć z api.stripe.com.") from blad


class KlientStripe:
    """Odczyt list z API Stripe: `pobierz` (jedna odpowiedź) i `lista` (strony `starting_after`)."""

    def __init__(
        self, klucz: KluczStripe, transport: Transport | None = None, wersja_api: str = WERSJA_API_DOMYSLNA, limit_s: float = LIMIT_CZASU_S,
        uspij: Callable[[float], None] = time.sleep, zegar: Callable[[], float] = time.monotonic,
    ) -> None:
        self._klucz = klucz
        self._transport = transport or transport_http
        self._wersja = wersja_api
        self._limit_s = limit_s
        self._uspij = uspij
        self._zegar = zegar
        self.liczba_zapytan = 0

    @property
    def tryb(self) -> str:
        return self._klucz.tryb

    def pobierz(self, sciezka: str, parametry: dict[str, Any] | None = None) -> dict[str, Any]:
        """GET `sciezka` z parametrami (listy jako `expand[]=…`); ponawia 429 i błędy serwera, a resztę zamienia na `BladStripe`."""
        adres = ADRES_API + sciezka + ("?" + _zapytanie(parametry) if parametry else "")
        naglowki = {"Authorization": self._klucz.naglowek(), "Stripe-Version": self._wersja, "Accept": "application/json", "User-Agent": "danaco-diagnostic-sprzedaz/1"}
        for proba in range(MAKS_PONOWIEN + 1):
            self.liczba_zapytan += 1
            status, tresc = self._transport(adres, naglowki, self._limit_s)
            if status in (429, 500, 502, 503, 504) and proba < MAKS_PONOWIEN:
                self._uspij(min(8.0, 0.5 * (2 ** proba)))
                continue
            return self._odpowiedz(status, tresc)
        raise BladStripe("stripe-blad", "Stripe nie odpowiada poprawnie.")

    @staticmethod
    def _odpowiedz(status: int, tresc: bytes) -> dict[str, Any]:
        try:
            dane = json.loads(tresc.decode("utf-8", errors="replace"))
        except ValueError as blad:
            raise BladStripe("stripe-blad", f"Stripe zwrócił odpowiedź, której nie da się odczytać (HTTP {status}).") from blad
        if not isinstance(dane, dict):
            raise BladStripe("stripe-blad", f"Stripe zwrócił nieoczekiwany kształt odpowiedzi (HTTP {status}).")
        if status == 200:
            return dane
        blad = dane.get("error") if isinstance(dane.get("error"), dict) else {}
        opis = oczysc_tekst(str(blad.get("message") or "")).strip()[:200]
        if status in (401, 403):
            kod = "stripe-odmowa"
            komunikat = "Stripe odmówił dostępu temu kluczowi" + (f": {opis}" if opis else ".")
        elif status == 429:
            kod, komunikat = "stripe-limit", "Stripe ograniczył liczbę zapytań; spróbuj za chwilę."
        else:
            kod, komunikat = "stripe-blad", f"Stripe zwrócił błąd HTTP {status}" + (f": {opis}" if opis else ".")
        raise BladStripe(kod, komunikat, status=status)

    def lista(
        self, sciezka: str, parametry: dict[str, Any] | None = None, *, maks_stron: int = 15, budzet_s: float | None = None,
    ) -> tuple[list[dict[str, Any]], bool]:
        """Wszystkie wiersze listy (limit 100 na stronę) do `maks_stron` stron albo do upływu budżetu czasu; drugi element: `True`, gdy lista została obcięta."""
        wiersze: list[dict[str, Any]] = []
        zapytanie = dict(parametry or {})
        zapytanie.setdefault("limit", 100)
        start = self._zegar()
        for numer in range(maks_stron):
            odpowiedz = self.pobierz(sciezka, zapytanie)
            dane = odpowiedz.get("data")
            if not isinstance(dane, list):
                raise BladStripe("stripe-blad", "Stripe zwrócił listę w nieoczekiwanym kształcie.")
            wiersze.extend(w for w in dane if isinstance(w, dict))
            if not odpowiedz.get("has_more") or not dane:
                return wiersze, False
            ostatni = dane[-1].get("id") if isinstance(dane[-1], dict) else None
            if not isinstance(ostatni, str):
                return wiersze, True
            zapytanie["starting_after"] = ostatni
            if budzet_s is not None and self._zegar() - start > budzet_s and numer + 1 < maks_stron:
                return wiersze, True
        return wiersze, True


def _zapytanie(parametry: dict[str, Any]) -> str:
    """Kodowanie zapytania Stripe: `expand[]` i `created[gte]` jak w dokumentacji."""
    czesci: list[tuple[str, str]] = []
    for nazwa, wartosc in parametry.items():
        if wartosc is None:
            continue
        if isinstance(wartosc, (list, tuple)):
            czesci.extend((f"{nazwa}[]", str(w)) for w in wartosc)
        elif isinstance(wartosc, dict):
            czesci.extend((f"{nazwa}[{k}]", str(w)) for k, w in wartosc.items())
        elif isinstance(wartosc, bool):
            czesci.append((nazwa, "true" if wartosc else "false"))
        else:
            czesci.append((nazwa, str(wartosc)))
    return urllib.parse.urlencode(czesci, safe="[]")


@dataclass(frozen=True)
class OdczytStripe:
    """Wynik pobrania danych do pamięci podręcznej: surowe obiekty Stripe (jeszcze bez normalizacji) i ostrzeżenia."""

    oplaty: list[dict[str, Any]]
    zwroty: list[dict[str, Any]]
    subskrypcje: list[dict[str, Any]]
    produkty: dict[str, str]
    obciete: dict[str, bool]
    bledy: list[str]


def pobierz_dane(klient: KlientStripe, od_ts: int, maks_stron: int = 15, budzet_s: float = 40.0) -> OdczytStripe:
    """Opłaty, zwroty, subskrypcje i nazwy produktów od `od_ts`. Brak uprawnienia klucza do jednego zasobu daje ostrzeżenie, a nie przerwanie reszty."""
    bledy: list[str] = []
    obciete: dict[str, bool] = {}

    def lista(nazwa: str, sciezka: str, parametry: dict[str, Any]) -> list[dict[str, Any]]:
        try:
            wiersze, ucieto = klient.lista(sciezka, parametry, maks_stron=maks_stron, budzet_s=budzet_s)
        except BladStripe as blad:
            if blad.kod in ("stripe-odmowa", "stripe-brak-polaczenia", "stripe-limit") and nazwa != "oplaty":
                bledy.append(f"{nazwa}: {blad.komunikat}")
                obciete[nazwa] = True
                return []
            raise
        obciete[nazwa] = ucieto
        return wiersze

    oplaty = lista("oplaty", "/v1/charges", {"created": {"gte": od_ts}, "expand": ["data.invoice", "data.customer"]})
    zwroty = lista("zwroty", "/v1/refunds", {"created": {"gte": od_ts}, "expand": ["data.charge"]})
    subskrypcje = lista("subskrypcje", "/v1/subscriptions", {"status": "all", "expand": ["data.customer"]})
    produkty_wiersze = lista("produkty", "/v1/products", {})
    produkty = {str(p["id"]): str(p.get("name") or "") for p in produkty_wiersze if isinstance(p.get("id"), str)}
    return OdczytStripe(oplaty, zwroty, subskrypcje, produkty, obciete, bledy)
