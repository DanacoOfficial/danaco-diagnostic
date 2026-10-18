"""Google Search Console: dostęp kontem usługi (podpis JWT RS256 przez `cryptography`), pobieranie wyników wyszukiwania do bazy
i zestawienia dla strony.

Klucz konta usługi (JSON, własność konta usługi, prawa 0600) nigdy nie jest wypisywany ani logowany. Biblioteka `cryptography`
jest ładowana dopiero przy podpisywaniu (import leniwy, D-12): serwer bez Search Console nie potrzebuje jej do startu. Dane Search Console są opóźnione o 2–3 dni,
więc pobieranie kończy się na dniu `dziś − opoznienie_dni`, a kilka ostatnich dni jest odświeżanych przy każdym przebiegu,
bo Google je jeszcze koryguje.
"""

import base64
import json
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from ...dziennik import dziennik
from .kraje import nazwa_kraju_alfa3
from .baza import Baza, dni_zakresu, dzien_z_czasu
from ...ustawienia import SearchConsole
from ...uwierzytelnianie import BladAkcji

ZAKRES = "https://www.googleapis.com/auth/webmasters.readonly"
ADRES_API = "https://searchconsole.googleapis.com/webmasters/v3"
ADRES_TOKENU = "https://oauth2.googleapis.com/token"
WAZNOSC_TOKENU_S = 3600
ODSWIEZANIE_TOKENU_S = 120
LIMIT_ZAPYTANIA_S = 60
WIERSZY_NA_STRONE = 25000
MAKS_STRON_ZAPYTANIA = 40
DNI_W_PORCJI = 62
DNI_PONOWNEGO_POBRANIA = 7
ODSTEP_ODSWIEZANIA_S = 20 * 3600
PRZERWA_PO_BLEDZIE_S = 3600
WYMIARY: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("razem", ("date",)), ("zapytanie", ("date", "query")), ("strona", ("date", "page")),
    ("kraj", ("date", "country")), ("urzadzenie", ("date", "device")),
)
WIERSZY_NA_LISTE = 50
POLA_KLUCZA = ("client_email", "private_key", "token_uri")

Transport = Callable[[str, str, dict[str, str], bytes | None], tuple[int, bytes]]


class BladSearchConsole(Exception):
    """Błąd dostępu do Search Console; komunikat jest po polsku i bez danych tajnych."""

    def __init__(self, komunikat: str, brak_dostepu: bool = False) -> None:
        super().__init__(komunikat)
        self.brak_dostepu = brak_dostepu


def wyslij_http(metoda: str, adres: str, naglowki: dict[str, str], tresc: bytes | None) -> tuple[int, bytes]:
    zadanie = urllib.request.Request(adres, data=tresc, headers=naglowki, method=metoda)
    try:
        with urllib.request.urlopen(zadanie, timeout=LIMIT_ZAPYTANIA_S) as odpowiedz:
            return odpowiedz.status, odpowiedz.read()
    except urllib.error.HTTPError as blad:
        with blad:
            return blad.code, blad.read()
    except (urllib.error.URLError, OSError, TimeoutError) as blad:
        raise BladSearchConsole(f"Brak połączenia z Google ({blad}).") from blad


def _b64(dane: bytes) -> str:
    return base64.urlsafe_b64encode(dane).rstrip(b"=").decode("ascii")


class KontoUslugi:
    """Token dostępu z konta usługi Google; JWT podpisany kluczem prywatnym z pliku, wymieniany na token OAuth."""

    def __init__(self, sciezka: Path, transport: Transport = wyslij_http, zegar: Callable[[], float] = time.time) -> None:
        self.sciezka = sciezka
        self._transport = transport
        self._zegar = zegar
        self._token: str | None = None
        self._wygasa = 0.0

    def _klucz(self) -> dict[str, str]:
        try:
            dane = json.loads(self.sciezka.read_text(encoding="utf-8"))
        except (OSError, ValueError) as blad:
            raise BladSearchConsole("Nie można odczytać pliku klucza konta usługi Google.") from blad
        if not isinstance(dane, dict) or not all(isinstance(dane.get(p), str) and dane[p] for p in POLA_KLUCZA):
            raise BladSearchConsole("Plik klucza konta usługi Google nie ma wymaganych pól.")
        return {p: dane[p] for p in POLA_KLUCZA}

    def zlozony_jwt(self, teraz: float) -> str:
        klucz = self._klucz()
        try:
            from cryptography.hazmat.primitives import hashes, serialization
            from cryptography.hazmat.primitives.asymmetric import padding, rsa
        except ImportError as blad:
            raise BladSearchConsole("Brak biblioteki cryptography (pakiet systemowy python3-cryptography), więc nie można podpisać żądania do Google.") from blad
        naglowek = _b64(json.dumps({"alg": "RS256", "typ": "JWT"}, separators=(",", ":")).encode())
        roszczenia = _b64(json.dumps({
            "iss": klucz["client_email"], "scope": ZAKRES, "aud": klucz["token_uri"], "iat": int(teraz), "exp": int(teraz) + WAZNOSC_TOKENU_S,
        }, separators=(",", ":")).encode())
        try:
            prywatny = serialization.load_pem_private_key(klucz["private_key"].encode("ascii"), password=None)
        except (ValueError, TypeError) as blad:
            raise BladSearchConsole("Klucz prywatny konta usługi Google jest nieczytelny.") from blad
        if not isinstance(prywatny, rsa.RSAPrivateKey):
            raise BladSearchConsole("Klucz konta usługi Google nie jest kluczem RSA.")
        podpis = prywatny.sign(f"{naglowek}.{roszczenia}".encode("ascii"), padding.PKCS1v15(), hashes.SHA256())
        return f"{naglowek}.{roszczenia}.{_b64(podpis)}"

    def token(self) -> str:
        teraz = self._zegar()
        if self._token is not None and teraz < self._wygasa - ODSWIEZANIE_TOKENU_S:
            return self._token
        adres = self._klucz()["token_uri"]
        tresc = urllib.parse.urlencode({"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": self.zlozony_jwt(teraz)}).encode()
        status, odpowiedz = self._transport("POST", adres, {"Content-Type": "application/x-www-form-urlencoded"}, tresc)
        try:
            dane = json.loads(odpowiedz)
        except ValueError:
            dane = {}
        if status != 200 or not isinstance(dane, dict) or not isinstance(dane.get("access_token"), str):
            raise BladSearchConsole(f"Google odrzucił logowanie konta usługi (kod {status}).")
        self._token = dane["access_token"]
        self._wygasa = teraz + float(dane.get("expires_in", WAZNOSC_TOKENU_S))
        return self._token


class Klient:
    def __init__(self, konto: KontoUslugi, transport: Transport = wyslij_http) -> None:
        self._konto = konto
        self._transport = transport

    def _zadanie(self, metoda: str, sciezka: str, tresc: dict[str, Any] | None = None) -> Any:
        naglowki = {"Authorization": f"Bearer {self._konto.token()}", "Accept": "application/json"}
        dane = None
        if tresc is not None:
            naglowki["Content-Type"] = "application/json"
            dane = json.dumps(tresc).encode()
        status, odpowiedz = self._transport(metoda, ADRES_API + sciezka, naglowki, dane)
        if status in (401, 403, 404):
            raise BladSearchConsole(f"Konto usługi nie ma dostępu do tej właściwości (kod {status}).", brak_dostepu=True)
        if status != 200:
            raise BladSearchConsole(f"Search Console odpowiedziało kodem {status}.")
        try:
            return json.loads(odpowiedz)
        except ValueError as blad:
            raise BladSearchConsole("Search Console zwróciło niepoprawną odpowiedź.") from blad

    def witryny(self) -> list[str]:
        dane = self._zadanie("GET", "/sites")
        wpisy = dane.get("siteEntry", []) if isinstance(dane, dict) else []
        return [w["siteUrl"] for w in wpisy if isinstance(w, dict) and isinstance(w.get("siteUrl"), str) and w.get("permissionLevel") != "siteUnverifiedUser"]

    def wiersze(self, wlasciwosc: str, od: str, do: str, wymiary: tuple[str, ...]) -> list[dict[str, Any]]:
        wynik: list[dict[str, Any]] = []
        for numer in range(MAKS_STRON_ZAPYTANIA):
            dane = self._zadanie(
                "POST", f"/sites/{urllib.parse.quote(wlasciwosc, safe='')}/searchAnalytics/query",
                {"startDate": od, "endDate": do, "dimensions": list(wymiary), "rowLimit": WIERSZY_NA_STRONE, "startRow": numer * WIERSZY_NA_STRONE, "dataState": "final"},
            )
            wiersze = dane.get("rows", []) if isinstance(dane, dict) else []
            wynik.extend(w for w in wiersze if isinstance(w, dict))
            if len(wiersze) < WIERSZY_NA_STRONE:
                break
        return wynik


def _porcje_dni(od: str, do: str) -> list[tuple[str, str]]:
    dni = dni_zakresu(od, do)
    return [(dni[i], dni[min(i + DNI_W_PORCJI, len(dni)) - 1]) for i in range(0, len(dni), DNI_W_PORCJI)]


class Pobieranie:
    """Codzienne pobranie wyników dla właściwości, do których konto usługi ma dostęp; pierwszy raz sięga wstecz do 16 miesięcy."""

    def __init__(self, baza: Baza, ustawienia: SearchConsole, klient: Klient | None = None, zegar: Callable[[], float] = time.time) -> None:
        self.baza = baza
        self.ustawienia = ustawienia
        self._zegar = zegar
        self._klient = klient or Klient(KontoUslugi(ustawienia.klucz, zegar=zegar))
        self._ostatnia_proba = 0.0

    def potrzebne(self) -> bool:
        """Odświeżenie raz na dobę; właściwości z błędem są ponawiane co godzinę, a bez właściwości w bazie — od razu."""
        teraz = self._zegar()
        if teraz - self._ostatnia_proba < PRZERWA_PO_BLEDZIE_S:
            return False
        with self.baza.blokada:
            wiersz = self.baza.polaczenie.execute(
                "SELECT COUNT(*) AS wszystkie, COALESCE(SUM((blad IS NULL AND ? - sprawdzono >= ?) OR (blad IS NOT NULL AND ? - sprawdzono >= ?)), 0) AS do_odswiezenia "
                "FROM gsc_stan", (teraz, ODSTEP_ODSWIEZANIA_S, teraz, PRZERWA_PO_BLEDZIE_S),
            ).fetchone()
        return wiersz["wszystkie"] == 0 or wiersz["do_odswiezenia"] > 0

    def odswiez(self) -> int:
        """Pobiera brakujące dni wszystkich właściwości; zwraca liczbę zapisanych wierszy. Błąd jednej właściwości nie zatrzymuje reszty."""
        self._ostatnia_proba = self._zegar()
        try:
            dostepne = self._klient.witryny()
        except BladSearchConsole as blad:
            dziennik.blad_zrodla("search-console", blad)
            self._zapisz_blad_ogolny(str(blad))
            return 0
        wlasciwosci = [w for w in dostepne if not self.ustawienia.wlasciwosci or w in self.ustawienia.wlasciwosci]
        razem = 0
        for wlasciwosc in wlasciwosci:
            try:
                razem += self._pobierz_wlasciwosc(wlasciwosc)
            except BladSearchConsole as blad:
                dziennik.blad_zrodla(f"search-console:{wlasciwosc}", blad)
                self._zapisz_stan(wlasciwosc, 0 if blad.brak_dostepu else 1, None, None, str(blad))
        return razem

    def _zakres(self, wlasciwosc: str) -> tuple[str, str] | None:
        dzis = date.fromisoformat(dzien_z_czasu(self._zegar()))
        do = dzis - timedelta(days=self.ustawienia.opoznienie_dni)
        with self.baza.blokada:
            wiersz = self.baza.polaczenie.execute("SELECT do_dnia FROM gsc_stan WHERE wlasciwosc = ?", (wlasciwosc,)).fetchone()
        if wiersz is not None and wiersz["do_dnia"]:
            od = max(date.fromisoformat(wiersz["do_dnia"]) - timedelta(days=DNI_PONOWNEGO_POBRANIA), dzis - timedelta(days=self.ustawienia.uzupelnienie_dni))
        else:
            od = dzis - timedelta(days=self.ustawienia.uzupelnienie_dni)
        return None if od > do else (od.isoformat(), do.isoformat())

    def _pobierz_wlasciwosc(self, wlasciwosc: str) -> int:
        zakres = self._zakres(wlasciwosc)
        if zakres is None:
            return 0
        razem = 0
        for od, do in _porcje_dni(*zakres):
            for wymiar, klucze in WYMIARY:
                wiersze = self._klient.wiersze(wlasciwosc, od, do, klucze)
                razem += self._zapisz_wiersze(wlasciwosc, wymiar, od, do, wiersze)
        self._zapisz_stan(wlasciwosc, 1, zakres[0], zakres[1], None)
        dziennik.info(f"search-console: {wlasciwosc} {zakres[0]}..{zakres[1]}, zapisano {razem} wierszy")
        return razem

    def _zapisz_wiersze(self, wlasciwosc: str, wymiar: str, od: str, do: str, wiersze: list[dict[str, Any]]) -> int:
        rekordy = []
        for w in wiersze:
            klucze = w.get("keys")
            if not isinstance(klucze, list) or not klucze or not all(isinstance(k, str) for k in klucze):
                continue
            wyswietlenia = int(w.get("impressions") or 0)
            rekordy.append((klucze[0], wlasciwosc, wymiar, klucze[1][:500] if len(klucze) > 1 else "", int(w.get("clicks") or 0), wyswietlenia,
                            float(w.get("position") or 0.0) * wyswietlenia))
        with self.baza.blokada:
            polaczenie = self.baza.polaczenie
            polaczenie.execute("DELETE FROM gsc WHERE wlasciwosc = ? AND wymiar = ? AND dzien BETWEEN ? AND ?", (wlasciwosc, wymiar, od, do))
            polaczenie.executemany(
                "INSERT OR REPLACE INTO gsc (dzien, wlasciwosc, wymiar, wartosc, klikniecia, wyswietlenia, pozycja_razy_wyswietlenia) VALUES (?, ?, ?, ?, ?, ?, ?)",
                rekordy,
            )
            polaczenie.commit()
        return len(rekordy)

    def _zapisz_stan(self, wlasciwosc: str, dostep: int, od: str | None, do: str | None, blad: str | None) -> None:
        with self.baza.blokada:
            polaczenie = self.baza.polaczenie
            polaczenie.execute(
                "INSERT INTO gsc_stan (wlasciwosc, dostep, od, do_dnia, sprawdzono, blad) VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (wlasciwosc) DO UPDATE SET "
                "dostep = excluded.dostep, od = COALESCE(gsc_stan.od, excluded.od), do_dnia = COALESCE(excluded.do_dnia, gsc_stan.do_dnia), "
                "sprawdzono = excluded.sprawdzono, blad = excluded.blad",
                (wlasciwosc, dostep, od, do, int(self._zegar()), blad),
            )
            polaczenie.commit()

    def _zapisz_blad_ogolny(self, blad: str) -> None:
        with self.baza.blokada:
            self.baza.polaczenie.execute("INSERT OR REPLACE INTO meta (klucz, wartosc) VALUES ('gsc_blad', ?)", (blad,))
            self.baza.polaczenie.commit()


# --- zestawienia dla strony ----------------------------------------------------------------------


def _rozwin(wiersz: sqlite3.Row) -> dict[str, Any]:
    wyswietlenia = int(wiersz["wyswietlenia"] or 0)
    klikniecia = int(wiersz["klikniecia"] or 0)
    return {
        "klucz": wiersz["wartosc"] if "wartosc" in wiersz.keys() else "", "klikniecia": klikniecia, "wyswietlenia": wyswietlenia,
        "ctr": klikniecia / wyswietlenia if wyswietlenia else 0.0,
        "pozycja": (wiersz["pozycja"] / wyswietlenia) if wyswietlenia else None,
    }


NAZWY_URZADZEN_GOOGLE = {"MOBILE": "Telefon", "DESKTOP": "Komputer", "TABLET": "Tablet"}


def _nazwa_pozycji(wymiar: str, klucz: str) -> str:
    if wymiar == "kraj":
        return nazwa_kraju_alfa3(klucz)
    if wymiar == "urzadzenie":
        return NAZWY_URZADZEN_GOOGLE.get(klucz.upper(), klucz)
    if wymiar == "strona":
        return klucz.removeprefix("https://").removeprefix("http://")
    return klucz


def zestawienie(polaczenie: sqlite3.Connection, parametry: dict[str, Any]) -> dict[str, Any]:
    """Wyniki wyszukiwania Google dla okresu: sumy, wykres po dniach, zapytania, strony, kraje i urządzenia."""
    meta = {m["klucz"]: m["wartosc"] for m in polaczenie.execute("SELECT klucz, wartosc FROM meta WHERE klucz = 'gsc_blad'")}
    stany = [dict(s) for s in polaczenie.execute("SELECT wlasciwosc, dostep, od, do_dnia, sprawdzono, blad FROM gsc_stan ORDER BY wlasciwosc")]
    wybrana = parametry.get("wlasciwosc")
    wlasciwosci = [wybrana] if wybrana else [s["wlasciwosc"] for s in stany if s["dostep"]]
    wynik: dict[str, Any] = {
        "ok": True, "wlasciwosci": [{"wlasciwosc": s["wlasciwosc"], "dostep": bool(s["dostep"]), "od": s["od"], "do": s["do_dnia"], "blad": s["blad"]} for s in stany],
        "blad": meta.get("gsc_blad"), "od": parametry["od"], "do": parametry["do"], "razem": None, "szereg": [], "listy": {},
    }
    if not wlasciwosci:
        return wynik
    znaki = ",".join("?" * len(wlasciwosci))
    podstawa = f"FROM gsc WHERE dzien BETWEEN ? AND ? AND wlasciwosc IN ({znaki})"
    argumenty = (parametry["od"], parametry["do"], *wlasciwosci)
    suma = polaczenie.execute(
        f"SELECT SUM(klikniecia) AS klikniecia, SUM(wyswietlenia) AS wyswietlenia, SUM(pozycja_razy_wyswietlenia) AS pozycja {podstawa} AND wymiar = 'razem'", argumenty,
    ).fetchone()
    wynik["razem"] = _rozwin(suma)
    punkty = {}
    for w in polaczenie.execute(
        f"SELECT dzien, SUM(klikniecia) AS klikniecia, SUM(wyswietlenia) AS wyswietlenia, SUM(pozycja_razy_wyswietlenia) AS pozycja {podstawa} AND wymiar = 'razem' GROUP BY dzien",
        argumenty,
    ):
        punkty[w["dzien"]] = {"dzien": w["dzien"], **{k: v for k, v in _rozwin(w).items() if k != "klucz"}}
    wynik["szereg"] = [punkty.get(d, {"dzien": d, "klikniecia": 0, "wyswietlenia": 0, "ctr": 0.0, "pozycja": None}) for d in dni_zakresu(parametry["od"], parametry["do"])]
    for wymiar in ("zapytanie", "strona", "kraj", "urzadzenie"):
        wiersze = polaczenie.execute(
            f"SELECT wartosc, SUM(klikniecia) AS klikniecia, SUM(wyswietlenia) AS wyswietlenia, SUM(pozycja_razy_wyswietlenia) AS pozycja {podstawa} AND wymiar = ? "
            "GROUP BY wartosc ORDER BY SUM(klikniecia) DESC, SUM(wyswietlenia) DESC LIMIT ?", (*argumenty, wymiar, WIERSZY_NA_LISTE),
        ).fetchall()
        wynik["listy"][wymiar] = [{**_rozwin(w), "nazwa": _nazwa_pozycji(wymiar, w["wartosc"])} for w in wiersze]
    return wynik


def sprawdz_parametry(dane: dict[str, Any]) -> dict[str, Any]:
    wlasciwosc = dane.get("wlasciwosc")
    if wlasciwosc is not None and (not isinstance(wlasciwosc, str) or len(wlasciwosc) > 200):
        raise BladAkcji("dane-niepoprawne", "Niepoprawna właściwość.")
    return {**dane, "wlasciwosc": wlasciwosc or None}
