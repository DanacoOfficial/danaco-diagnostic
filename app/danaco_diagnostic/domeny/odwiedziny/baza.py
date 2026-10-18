"""Baza odwiedzin (SQLite): schemat, dzienne agregaty i czyszczenie po okresie przechowywania pełnych adresów IP.

Wizyty i odsłony z pełnym adresem IP żyją tyle, ile wynosi `retencja_dni` (domyślnie 90); wcześniej każdy dzień jest
przeliczany do agregatów (`agregaty`), które zostają bezterminowo. Agregat dnia zawiera sumy (odwiedziny, odsłony,
goście, odbicia, czas) oraz podziały po kraju, mieście, dostawcy, źródle, urządzeniu, stronie itd.
"""

import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import agenci

NAZWA_PLIKU = "odwiedziny.sqlite"
WERSJA_SCHEMATU = 1
STREFA = "Europe/Warsaw"
MAKS_WIERSZY_NA_WYMIAR = {
    "miasto": 300, "firma": 200, "zrodlo": 150, "jezyk": 40, "wejscie": 200, "wyjscie": 200, "robot": 100, "strona": 300,
    "blad404": 200, "kraj": 300, "system": 40, "przegladarka": 40, "proby_robot": 100,
}
PORCJA_USUWANIA = 20000
LIMIT_OCZEKIWANIA_NA_BAZE_S = 30

SCHEMAT = """
CREATE TABLE IF NOT EXISTS meta (klucz TEXT PRIMARY KEY, wartosc TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS pliki_dziennikow (
    odcisk TEXT PRIMARY KEY, sciezka TEXT NOT NULL, pozycja INTEGER NOT NULL, rozmiar INTEGER NOT NULL, zmieniono REAL NOT NULL
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS witryny (
    host TEXT PRIMARY KEY, grupa TEXT NOT NULL, etap TEXT, pierwszy INTEGER, ostatni INTEGER, nadrzedna TEXT
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS agenci (
    id INTEGER PRIMARY KEY, tekst TEXT NOT NULL UNIQUE, urzadzenie TEXT NOT NULL, system TEXT NOT NULL, przegladarka TEXT NOT NULL,
    robot TEXT, rodzaj_robota TEXT, domeny TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS wizyty (
    id INTEGER PRIMARY KEY, witryna TEXT NOT NULL, poczatek INTEGER NOT NULL, koniec INTEGER NOT NULL,
    ip TEXT NOT NULL, agent_id INTEGER NOT NULL, kraj TEXT, miasto TEXT, asn INTEGER, firma TEXT, geo INTEGER NOT NULL DEFAULT 0,
    jezyk TEXT, zrodlo_typ TEXT, zrodlo TEXT, wejscie TEXT, wyjscie TEXT,
    odslon INTEGER NOT NULL DEFAULT 0, bledow INTEGER NOT NULL DEFAULT 0, pierwsza_odslona INTEGER, ostatnia_odslona INTEGER,
    wiersze_odslon INTEGER NOT NULL DEFAULT 0, wiersze_bledow INTEGER NOT NULL DEFAULT 0,
    robot TEXT, rodzaj_robota TEXT, weryfikacja INTEGER, skaner INTEGER NOT NULL DEFAULT 0, zasoby INTEGER NOT NULL DEFAULT 0,
    pomiar_ms INTEGER NOT NULL DEFAULT 0, pomiar_n INTEGER NOT NULL DEFAULT 0,
    aplikacja INTEGER NOT NULL DEFAULT 0, rotacja_przegladarek INTEGER NOT NULL DEFAULT 0,
    nawigacja INTEGER NOT NULL DEFAULT 0, powrot INTEGER NOT NULL DEFAULT 0, kampania TEXT, klik_reklamy INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS wizyty_poczatek ON wizyty (poczatek);
CREATE INDEX IF NOT EXISTS wizyty_witryna_poczatek ON wizyty (witryna, poczatek);
CREATE INDEX IF NOT EXISTS wizyty_ip ON wizyty (ip);
CREATE INDEX IF NOT EXISTS wizyty_koniec ON wizyty (koniec);
CREATE INDEX IF NOT EXISTS wizyty_bez_geo ON wizyty (geo) WHERE geo = 0;
CREATE TABLE IF NOT EXISTS odslony (
    wizyta_id INTEGER NOT NULL, t INTEGER NOT NULL, sciezka TEXT NOT NULL, status INTEGER NOT NULL, blad INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS odslony_wizyta ON odslony (wizyta_id);
CREATE TABLE IF NOT EXISTS dns_roboty (
    ip TEXT PRIMARY KEY, nazwa_hosta TEXT NOT NULL, zgodny INTEGER NOT NULL, sprawdzono INTEGER NOT NULL
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS agregaty (
    dzien TEXT NOT NULL, witryna TEXT NOT NULL, ludzie INTEGER NOT NULL, wymiar TEXT NOT NULL, wartosc TEXT NOT NULL,
    wizyty INTEGER NOT NULL DEFAULT 0, odslony INTEGER NOT NULL DEFAULT 0, goscie INTEGER NOT NULL DEFAULT 0,
    odbicia INTEGER NOT NULL DEFAULT 0, czas_s INTEGER NOT NULL DEFAULT 0, czas_n INTEGER NOT NULL DEFAULT 0,
    bledy INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (dzien, witryna, ludzie, wymiar, wartosc)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS dni_do_przeliczenia (dzien TEXT NOT NULL, witryna TEXT NOT NULL, PRIMARY KEY (dzien, witryna)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS przebudowane_dni (dzien TEXT NOT NULL, witryna TEXT NOT NULL, PRIMARY KEY (dzien, witryna)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS gsc (
    dzien TEXT NOT NULL, wlasciwosc TEXT NOT NULL, wymiar TEXT NOT NULL, wartosc TEXT NOT NULL,
    klikniecia INTEGER NOT NULL, wyswietlenia INTEGER NOT NULL, pozycja_razy_wyswietlenia REAL NOT NULL,
    PRIMARY KEY (wlasciwosc, wymiar, dzien, wartosc)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS gsc_stan (
    wlasciwosc TEXT PRIMARY KEY, dostep INTEGER NOT NULL, od TEXT, do_dnia TEXT, sprawdzono INTEGER NOT NULL, blad TEXT
) WITHOUT ROWID;
"""


def strefa() -> ZoneInfo | None:
    try:
        return ZoneInfo(STREFA)
    except ZoneInfoNotFoundError:
        return None


_STREFA = strefa()


def dzien_z_czasu(t: float) -> str:
    """Data w czasie polskim (RRRR-MM-DD) dla chwili `t` (sekundy Unix)."""
    return datetime.fromtimestamp(t, _STREFA).strftime("%Y-%m-%d") if _STREFA else datetime.fromtimestamp(t).astimezone().strftime("%Y-%m-%d")


def poczatek_dnia(dzien: str) -> int:
    """Chwila (sekundy Unix) początku dnia w czasie polskim."""
    data = datetime.strptime(dzien, "%Y-%m-%d")
    return int((data.replace(tzinfo=_STREFA) if _STREFA else data.astimezone()).timestamp())


def nastepny_dzien(dzien: str) -> str:
    return (date.fromisoformat(dzien) + timedelta(days=1)).isoformat()


def granica_szczegolow(teraz: float, retencja_dni: int) -> int:
    """Początek najstarszego dnia z wizytami i pełnymi adresami IP; starsze dni mają tylko agregaty.

    Szczegóły znikają całymi dniami (czasu polskiego) i najpóźniej po `retencja_dni`; częściowo usunięty dzień dawałby
    zaniżone liczby gości i zaniżony agregat przy ponownym przeliczeniu.
    """
    return poczatek_dnia(nastepny_dzien(dzien_z_czasu(teraz - retencja_dni * 86400)))


def dni_zakresu(od: str, do: str) -> list[str]:
    poczatek, koniec = date.fromisoformat(od), date.fromisoformat(do)
    return [(poczatek + timedelta(days=i)).isoformat() for i in range((koniec - poczatek).days + 1)]


class Baza:
    """Połączenie zapisu (jedno, pod blokadą) i krótkotrwałe połączenia odczytu; plik SQLite w trybie WAL."""

    def __init__(self, katalog: Path) -> None:
        self.katalog = katalog
        self.sciezka = katalog / NAZWA_PLIKU
        self.blokada = threading.RLock()
        katalog.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.polaczenie = self._otworz(zapis=True)
        self.polaczenie.executescript(SCHEMAT)
        self._dodaj_brakujace_kolumny()
        self.polaczenie.execute("INSERT OR IGNORE INTO meta (klucz, wartosc) VALUES ('wersja_schematu', ?)", (str(WERSJA_SCHEMATU),))
        self.polaczenie.commit()

    def _dodaj_brakujace_kolumny(self) -> None:
        """Baza założona przed dodaniem kolumn `zasoby` (pobranie plików CSS i JS strony przez wizytę) oraz `pomiar_ms` i
        `pomiar_n` (czas na stronach zmierzony skryptem w przeglądarce) oraz `aplikacja` (sygnatura aplikacji właściciela) i `rotacja_przegladarek`
        (adres, z którego w ciągu godziny przyszło wiele różnych nagłówków przeglądarki), `nawigacja` (słaby dowód: sam nagłówek
        nawigacji albo 304 na dokument), `powrot` (ta sama przeglądarka wróciła) i `kampania` (nazwa kampanii) dostaje je przy otwarciu."""
        istniejace = {kolumna["name"] for kolumna in self.polaczenie.execute("PRAGMA table_info(wizyty)")}
        for nazwa in ("zasoby", "pomiar_ms", "pomiar_n", "aplikacja", "rotacja_przegladarek", "nawigacja", "powrot", "klik_reklamy"):
            if nazwa not in istniejace:
                self.polaczenie.execute(f"ALTER TABLE wizyty ADD COLUMN {nazwa} INTEGER NOT NULL DEFAULT 0")
        if "kampania" not in istniejace:
            self.polaczenie.execute("ALTER TABLE wizyty ADD COLUMN kampania TEXT")
        if "nadrzedna" not in {kolumna["name"] for kolumna in self.polaczenie.execute("PRAGMA table_info(witryny)")}:
            self.polaczenie.execute("ALTER TABLE witryny ADD COLUMN nadrzedna TEXT")

    def _otworz(self, zapis: bool) -> sqlite3.Connection:
        polaczenie = sqlite3.connect(self.sciezka if zapis else f"file:{self.sciezka}?mode=ro", uri=not zapis, timeout=LIMIT_OCZEKIWANIA_NA_BAZE_S, check_same_thread=False)
        polaczenie.row_factory = sqlite3.Row
        if zapis:
            # auto_vacuum działa tylko przy tworzeniu pliku; bez niego usunięte dane nie zmniejszałyby bazy.
            if polaczenie.execute("PRAGMA auto_vacuum").fetchone()[0] != 2 and not polaczenie.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
                polaczenie.execute("PRAGMA auto_vacuum = INCREMENTAL")
            polaczenie.execute("PRAGMA journal_mode = WAL")
            polaczenie.execute("PRAGMA synchronous = NORMAL")
            # Usunięte po okresie przechowywania adresy IP mają zniknąć z pliku, a nie zostać w wolnych stronach.
            polaczenie.execute("PRAGMA secure_delete = ON")
        _ustaw_pragmy_odczytu(polaczenie)
        return polaczenie

    @contextmanager
    def odczyt(self) -> Iterator[sqlite3.Connection]:
        """Osobne połączenie tylko do odczytu (odczyt nie czeka na zapis dzięki WAL)."""
        polaczenie = self._otworz(zapis=False)
        try:
            yield polaczenie
        finally:
            polaczenie.close()

    def zamknij(self) -> None:
        with self.blokada:
            self.polaczenie.close()


def _ustaw_pragmy_odczytu(polaczenie: sqlite3.Connection) -> None:
    """Pragmy wspólne dla każdego połączenia (także zapisującego): pamięć podręczna stron i tabele tymczasowe w pamięci."""
    polaczenie.execute("PRAGMA cache_size = -16000")
    polaczenie.execute("PRAGMA temp_store = MEMORY")


def polaczenie_odczytu(sciezka: Path) -> sqlite3.Connection:
    """Połączenie tylko do odczytu z bazą innego procesu; brak pliku to FileNotFoundError (serwer bez zebranych danych)."""
    if not sciezka.exists():
        raise FileNotFoundError(sciezka)
    polaczenie = sqlite3.connect(f"file:{sciezka}?mode=ro", uri=True, timeout=30)
    polaczenie.row_factory = sqlite3.Row
    _ustaw_pragmy_odczytu(polaczenie)
    return polaczenie


# --- agregaty dzienne --------------------------------------------------------------------------

# Wizyta bez żadnej odsłony (same błędy, skanowanie ukrytych plików) to próba: nie wchodzi do wizyt żadnej klasy, a jej żądania są
# w sumie błędów oraz w zestawieniu `proby` (liczba wizyt-prób i błędnych żądań) i `proby_robot` (to samo według nazwy programu).
# Klasy wizyt w agregatach (kolumna `ludzie`): 1 to ludzie (wizyty bez rozpoznanego robota), 2 to wizyty niepewne (osobna liczba, nigdy
# w sumie ludzi), 3 to zalogowani użytkownicy aplikacji (osobna liczba, nie roboty), 0 to roboty i reszta ruchu niebędącego ludźmi. Wizyta liczy się od pierwszej odsłony strony w każdej klasie:
# wizyta z samymi błędami (skaner, błędny odnośnik) to próba, a nie odwiedziny.
KLASA_ROBOTY, KLASA_LUDZIE, KLASA_NIEPEWNI, KLASA_UZYTKOWNICY = 0, 1, 2, 3
_FILTR_LUDZIE = {
    KLASA_LUDZIE: "w.robot IS NULL",
    KLASA_ROBOTY: f"w.robot IS NOT NULL AND COALESCE(w.rodzaj_robota, '') NOT IN ('{agenci.RODZAJ_NIEPEWNY}', '{agenci.RODZAJ_UZYTKOWNIK_APLIKACJI}')",
    KLASA_NIEPEWNI: f"w.rodzaj_robota = '{agenci.RODZAJ_NIEPEWNY}'",
    KLASA_UZYTKOWNICY: f"w.rodzaj_robota = '{agenci.RODZAJ_UZYTKOWNIK_APLIKACJI}'",
}
_GOSC = "COUNT(DISTINCT CASE WHEN w.odslon >= 1 THEN w.ip || '|' || w.agent_id END)"
_WIZYTY = "COALESCE(SUM(CASE WHEN w.odslon >= 1 THEN 1 ELSE 0 END), 0)"
# Czas wizyty to suma czasu widoczności stron zmierzona skryptem w przeglądarce, a bez pomiaru (i tylko dla wizyt z co najmniej
# dwiema stronami) odstęp między pierwszą a ostatnią odsłoną w dzienniku.
_CZAS_WIZYTY = (
    "CASE WHEN w.pomiar_n > 0 THEN (w.pomiar_ms + 500) / 1000 WHEN w.odslon >= 2 THEN w.ostatnia_odslona - w.pierwsza_odslona END"
)
_RESZTA_LICZB = (
    "COALESCE(SUM(w.odslon), 0) AS odslony, {gosc} AS goscie, "
    "COALESCE(SUM(CASE WHEN w.odslon = 1 THEN 1 ELSE 0 END), 0) AS odbicia, "
    f"COALESCE(SUM({_CZAS_WIZYTY}), 0) AS czas_s, "
    "COALESCE(SUM(CASE WHEN w.pomiar_n > 0 OR w.odslon >= 2 THEN 1 ELSE 0 END), 0) AS czas_n, COALESCE(SUM(w.bledow), 0) AS bledy"
)
# Kraje Polski i Unii Europejskiej: ruch spoza nich, bez odsyłacza i bez powrotu trafia do zestawienia „do sprawdzenia” (nie jest wykluczany).
KRAJE_UE = (
    "PL", "AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "GR", "HU", "IE", "IT", "LV", "LT", "LU", "MT", "NL", "PT", "RO", "SK", "SI", "ES", "SE",
)
_PODEJRZANY = (
    "CASE WHEN COALESCE(w.kraj, '') <> '' AND w.kraj NOT IN (" + ", ".join(f"'{k}'" for k in KRAJE_UE) + ") AND COALESCE(w.zrodlo_typ, '') = 'bezpośrednio' "
    "AND NOT EXISTS (SELECT 1 FROM wizyty z WHERE z.ip = w.ip AND z.agent_id = w.agent_id AND z.id <> w.id) THEN w.kraj END"
)
# wymiar → (wyrażenie wartości, czy potrzebne złączenie z tabelą agentów)
_WYMIARY_WIZYT: dict[str, tuple[str, bool]] = {
    "kraj": ("COALESCE(NULLIF(w.kraj, ''), '?')", False),
    "miasto": ("COALESCE(NULLIF(w.kraj, ''), '?') || '|' || COALESCE(NULLIF(w.miasto, ''), '?')", False),
    "firma": ("COALESCE(w.asn, 0) || '|' || COALESCE(w.firma, '')", False),
    "zrodlo_typ": ("COALESCE(w.zrodlo_typ, '')", False),
    "zrodlo": ("COALESCE(w.zrodlo_typ, '') || '|' || COALESCE(w.zrodlo, '')", False),
    "jezyk": ("COALESCE(NULLIF(w.jezyk, ''), '?')", False),
    "wejscie": ("w.wejscie", False),
    "wyjscie": ("w.wyjscie", False),
    "urzadzenie": ("a.urzadzenie", True),
    "system": ("a.system", True),
    "przegladarka": ("a.przegladarka", True),
    "robot": ("COALESCE(w.robot, '') || CASE WHEN w.weryfikacja = 0 THEN ' (niepotwierdzony)' ELSE '' END", False),
    "rodzaj_robota": ("COALESCE(w.rodzaj_robota, '')", False),
    "podejrzany": (_PODEJRZANY, False),
    "kampania": ("CASE WHEN COALESCE(w.kampania, '') <> '' THEN COALESCE(w.zrodlo, '') || '|' || w.kampania END", False),
}
_WYMIARY_LUDZI = ("kraj", "miasto", "firma", "zrodlo_typ", "zrodlo", "kampania", "jezyk", "wejscie", "wyjscie", "urzadzenie", "system", "przegladarka", "podejrzany")
_WYMIARY_ROBOTOW = ("kraj", "miasto", "firma", "robot", "rodzaj_robota")
_WYMIARY_NIEPEWNYCH = ("kraj", "miasto", "firma", "zrodlo_typ", "jezyk", "robot")
_WYMIARY_UZYTKOWNIKOW = ("kraj", "firma")


def godzina_scienna(t: float) -> str:
    """Godzina zegara w czasie polskim (`00`–`23`) dla chwili `t`; w dniu zmiany czasu wskazuje zegar, a nie liczbę godzin od północy
    (po przejściu na czas letni pierwsza godzina po 02:00 to `03`, po powrocie do zimowego godzina 02:00 liczy się raz, z obu przebiegów zegara)."""
    return datetime.fromtimestamp(t, _STREFA).strftime("%H") if _STREFA else datetime.fromtimestamp(t).astimezone().strftime("%H")


def przelicz_dzien(polaczenie: sqlite3.Connection, dzien: str, witryna: str) -> None:
    """Przelicza od zera agregaty jednego dnia jednej witryny z wizyt, które zaczęły się tego dnia (czasu polskiego)."""
    polaczenie.create_function("godzina_scienna", 1, godzina_scienna, deterministic=True)
    od, do = poczatek_dnia(dzien), poczatek_dnia(nastepny_dzien(dzien))
    if polaczenie.execute("SELECT 1 FROM wizyty WHERE witryna = ? AND poczatek >= ? AND poczatek < ? LIMIT 1", (witryna, od, do)).fetchone() is None:
        # Wizyty dnia usunięto po okresie przechowywania (innej drogi usuwania nie ma): agregat jest już jedynym zapisem tego dnia.
        return
    polaczenie.execute("DELETE FROM agregaty WHERE dzien = ? AND witryna = ?", (dzien, witryna))
    parametry = {"od": od, "do": do, "witryna": witryna}
    for ludzie in (KLASA_LUDZIE, KLASA_ROBOTY, KLASA_NIEPEWNI, KLASA_UZYTKOWNICY):
        filtr = f"w.witryna = :witryna AND w.poczatek >= :od AND w.poczatek < :do AND {_FILTR_LUDZIE[ludzie]}"
        liczby = f"{_WIZYTY} AS wizyty, " + _RESZTA_LICZB.format(gosc=_GOSC)
        liczby_wymiaru = "COUNT(*) AS wizyty, " + _RESZTA_LICZB.format(gosc=_GOSC)
        wiersz = polaczenie.execute(f"SELECT {liczby} FROM wizyty w WHERE {filtr}", parametry).fetchone()
        if not (wiersz["wizyty"] or wiersz["bledy"]):
            continue
        _wstaw(polaczenie, (dzien, witryna, ludzie, "razem", ""), wiersz)
        for godzina in polaczenie.execute(
            f"SELECT godzina_scienna(w.poczatek) AS wartosc, {liczby} FROM wizyty w WHERE {filtr} GROUP BY wartosc", parametry,
        ).fetchall():
            _wstaw(polaczenie, (dzien, witryna, ludzie, "godzina", godzina["wartosc"]), godzina)
        filtr_wymiarow = filtr + " AND w.odslon >= 1"
        proby = polaczenie.execute(f"SELECT COUNT(*) AS wizyty, COALESCE(SUM(w.bledow), 0) AS bledy FROM wizyty w WHERE {filtr} AND w.odslon = 0", parametry).fetchone()
        if proby["wizyty"]:
            _wstaw(polaczenie, (dzien, witryna, ludzie, "proby", ""), proby)
            for w in polaczenie.execute(
                "SELECT COALESCE(w.robot, '') AS wartosc, COUNT(*) AS wizyty, COALESCE(SUM(w.bledow), 0) AS bledy "
                f"FROM wizyty w WHERE {filtr} AND w.odslon = 0 GROUP BY wartosc ORDER BY bledy DESC LIMIT {MAKS_WIERSZY_NA_WYMIAR['proby_robot']}", parametry,
            ).fetchall():
                _wstaw(polaczenie, (dzien, witryna, ludzie, "proby_robot", w["wartosc"]), w)
        for wymiar in {KLASA_LUDZIE: _WYMIARY_LUDZI, KLASA_ROBOTY: _WYMIARY_ROBOTOW, KLASA_NIEPEWNI: _WYMIARY_NIEPEWNYCH, KLASA_UZYTKOWNICY: _WYMIARY_UZYTKOWNIKOW}[ludzie]:
            wyrazenie, z_agentem = _WYMIARY_WIZYT[wymiar]
            zlaczenie = "JOIN agenci a ON a.id = w.agent_id" if z_agentem else ""
            niepuste = f" AND {wyrazenie} IS NOT NULL" if wymiar in ("wejscie", "wyjscie", "podejrzany", "kampania") else ""
            for w in polaczenie.execute(
                f"SELECT {wyrazenie} AS wartosc, {liczby_wymiaru} FROM wizyty w {zlaczenie} WHERE {filtr_wymiarow}{niepuste} "
                f"GROUP BY wartosc ORDER BY wizyty DESC, odslony DESC LIMIT {MAKS_WIERSZY_NA_WYMIAR.get(wymiar, 100)}", parametry,
            ).fetchall():
                _wstaw(polaczenie, (dzien, witryna, ludzie, wymiar, w["wartosc"]), w)
        _strony(polaczenie, (dzien, witryna, ludzie), filtr, parametry)


def _strony(polaczenie: sqlite3.Connection, klucz: tuple[str, str, int], filtr: str, parametry: dict[str, object]) -> None:
    """Najczęściej oglądane strony, adresy z błędem 404 i podział błędów po kodzie; dla robotów z zapisanych odsłon (próbki)."""
    wspolne = (
        "COUNT(DISTINCT w.id) AS wizyty, COUNT(*) AS odslony, COUNT(DISTINCT w.ip || '|' || w.agent_id) AS goscie "
        f"FROM odslony o JOIN wizyty w ON w.id = o.wizyta_id WHERE {filtr}"
    )
    for wymiar, warunek in (("strona", "o.blad = 0"), ("blad404", "o.blad = 1 AND o.status = 404")):
        for w in polaczenie.execute(
            f"SELECT o.sciezka AS wartosc, {wspolne} AND {warunek} GROUP BY o.sciezka ORDER BY odslony DESC LIMIT {MAKS_WIERSZY_NA_WYMIAR[wymiar]}",
            parametry,
        ).fetchall():
            _wstaw(polaczenie, (*klucz, wymiar, w["wartosc"]), w)
    for w in polaczenie.execute(f"SELECT CAST(o.status AS TEXT) AS wartosc, {wspolne} AND o.blad = 1 GROUP BY o.status", parametry).fetchall():
        _wstaw(polaczenie, (*klucz, "blad_status", w["wartosc"]), w)


def _wstaw(polaczenie: sqlite3.Connection, klucz: tuple[str, str, int, str, str], wiersz: sqlite3.Row) -> None:
    kolumny = set(wiersz.keys())
    liczby = [(wiersz[k] or 0) if k in kolumny else 0 for k in ("wizyty", "odslony", "goscie", "odbicia", "czas_s", "czas_n", "bledy")]
    dzien, witryna, ludzie, wymiar, wartosc = klucz
    polaczenie.execute(
        "INSERT OR REPLACE INTO agregaty (dzien, witryna, ludzie, wymiar, wartosc, wizyty, odslony, goscie, odbicia, czas_s, czas_n, bledy) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (dzien, witryna, ludzie, wymiar, "" if wartosc is None else str(wartosc), *liczby),
    )


def przelicz_zalegle(polaczenie: sqlite3.Connection, limit: int | None = None) -> int:
    """Przelicza dni oznaczone jako zmienione (nowe wizyty, poprawione dane) i zdejmuje oznaczenia; zwraca liczbę par dzień–witryna."""
    wiersze = polaczenie.execute("SELECT dzien, witryna FROM dni_do_przeliczenia ORDER BY dzien DESC" + (f" LIMIT {int(limit)}" if limit else "")).fetchall()
    for wiersz in wiersze:
        przelicz_dzien(polaczenie, wiersz["dzien"], wiersz["witryna"])
        polaczenie.execute("DELETE FROM dni_do_przeliczenia WHERE dzien = ? AND witryna = ?", (wiersz["dzien"], wiersz["witryna"]))
        polaczenie.commit()
    return len(wiersze)


def oznacz_do_przeliczenia(polaczenie: sqlite3.Connection, dni_witryny: set[tuple[str, str]]) -> None:
    polaczenie.executemany("INSERT OR IGNORE INTO dni_do_przeliczenia (dzien, witryna) VALUES (?, ?)", sorted(dni_witryny))


# --- czyszczenie -------------------------------------------------------------------------------


def usun_stare_wizyty(polaczenie: sqlite3.Connection, teraz: float, retencja_dni: int) -> int:
    """Usuwa wizyty i odsłony (a z nimi pełne adresy IP) starsze niż `retencja_dni`; ich dni muszą mieć już agregaty.

    Zwraca liczbę usuniętych wizyt. Dni, które jeszcze czekają na przeliczenie, są najpierw przeliczane, żeby nic nie przepadło.
    """
    granica = granica_szczegolow(teraz, retencja_dni)
    przelicz_dni_przed_granica(polaczenie, granica)
    usunieto = 0
    while True:
        identyfikatory = [w[0] for w in polaczenie.execute("SELECT id FROM wizyty WHERE poczatek < ? LIMIT ?", (granica, PORCJA_USUWANIA)).fetchall()]
        if not identyfikatory:
            break
        polaczenie.executemany("DELETE FROM odslony WHERE wizyta_id = ?", [(i,) for i in identyfikatory])
        polaczenie.executemany("DELETE FROM wizyty WHERE id = ?", [(i,) for i in identyfikatory])
        polaczenie.commit()
        usunieto += len(identyfikatory)
    polaczenie.execute("DELETE FROM dns_roboty WHERE sprawdzono < ?", (granica,))
    polaczenie.execute("DELETE FROM agenci WHERE id NOT IN (SELECT DISTINCT agent_id FROM wizyty)")
    polaczenie.commit()
    if usunieto:
        # Instrukcja zwalnia strony dopiero po odczytaniu wszystkich wierszy wyniku.
        polaczenie.execute("PRAGMA incremental_vacuum").fetchall()
        polaczenie.commit()
    return usunieto


def skroc_wal(polaczenie: sqlite3.Connection) -> bool:
    """Skraca plik WAL do zera; False, gdy czytnik trzyma bazę i skracanie trzeba powtórzyć.

    Plik WAL nie maleje sam i zachowuje stare kopie stron z usuniętymi adresami IP aż do nadpisania.
    """
    # Czekanie na czytnika wstrzymałoby zbieranie (zapis trzyma blokadę bazy), a próba i tak wraca w następnym przebiegu.
    polaczenie.execute("PRAGMA busy_timeout = 0")
    try:
        zajety = polaczenie.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]
    finally:
        polaczenie.execute(f"PRAGMA busy_timeout = {LIMIT_OCZEKIWANIA_NA_BAZE_S * 1000}")
    return not zajety


def przelicz_dni_przed_granica(polaczenie: sqlite3.Connection, granica: int) -> None:
    """Dni z wizytami przed granicą, które nie mają jeszcze agregatu, są przeliczane przed usunięciem szczegółów."""
    dzien_graniczny = dzien_z_czasu(granica)
    wiersze = polaczenie.execute(
        "SELECT DISTINCT w.witryna AS witryna, w.poczatek AS poczatek FROM wizyty w WHERE w.poczatek < ?", (granica,),
    ).fetchall()
    para = {(dzien_z_czasu(w["poczatek"]), w["witryna"]) for w in wiersze if dzien_z_czasu(w["poczatek"]) <= dzien_graniczny}
    brakujace = [
        (dzien, witryna) for dzien, witryna in sorted(para)
        if polaczenie.execute("SELECT 1 FROM agregaty WHERE dzien = ? AND witryna = ? LIMIT 1", (dzien, witryna)).fetchone() is None
    ]
    for dzien, witryna in brakujace:
        przelicz_dzien(polaczenie, dzien, witryna)
    polaczenie.commit()
