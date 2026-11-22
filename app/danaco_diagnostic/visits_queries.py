# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Zapytania do bazy odwiedzin: przegląd (liczby, wykres, zestawienia), lista wizyt, szczegóły wizyty i lista witryn.

Każde zapytanie liczy się na jednym serwerze i zwraca wynik, który da się zsumować z wynikiem drugiego serwera
(`scal_*`): zestawienia to listy klucz–liczby, a wykres to punkty czasu. Okres i witryny rozstrzyga strona wywołująca
(serwer, który odpowiada przeglądarce), dzięki czemu oba serwery liczą dokładnie ten sam zakres dni.
"""

import re
import sqlite3
from collections import defaultdict
from datetime import date, timedelta
from typing import Any

from . import agents as agenci
from .countries import NAZWY_JEZYKOW, NAZWY_KRAJOW, NAZWY_MIAST_POLSKICH, nazwa_kraju, nazwa_miasta
from .visits_database import KLASA_LUDZIE, KLASA_NIEPEWNI, KLASA_ROBOTY, KLASA_UZYTKOWNICY, dni_zakresu, dzien_z_czasu, granica_szczegolow, poczatek_dnia
from .domain_visits import GRUPA_ALIASY, GRUPA_TECHNICZNE, GRUPA_TESTOWE, GRUPA_USLUGI, GRUPA_WITRYNY, GRUPA_ZAPARKOWANE
from .authentication import BladAkcji

OKRESY = ("dzis", "wczoraj", "7", "30", "90", "wlasny")
GRUPY_WIDOKU = ("witryny", "uslugi", "testowe", "techniczne", "zaparkowane", "wszystkie")
KTO = ("ludzie", "niepewni", "uzytkownicy", "roboty", "proby", "wszyscy")
# Grupy hostów objęte liczbami zbiorczymi wybranego zakresu: witryny razem z aliasami, a „wszystkie” to witryny i usługi (bez testowych i technicznych).
GRUPY_ZAKRESU = {
    "witryny": (GRUPA_WITRYNY, GRUPA_ALIASY), "uslugi": (GRUPA_USLUGI,), "testowe": (GRUPA_TESTOWE,), "techniczne": (GRUPA_TECHNICZNE,),
    "zaparkowane": (GRUPA_ZAPARKOWANE,), "wszystkie": (GRUPA_WITRYNY, GRUPA_ALIASY, GRUPA_USLUGI),
}
MAKS_ZAKRES_DNI = 3700
NA_STRONIE = (25, 50, 100)
MAKS_ODSUNIECIE = 5000
WIERSZY_NA_LISTE = 50
DATA = re.compile(r"^\d{4}-\d{2}-\d{2}$")
HOST = re.compile(r"^[a-z0-9.-]{1,253}$")
KRAJ_KOD = re.compile(r"^[A-Za-z]{2}$")
LIMIT_TEKSTU = 100

WYMIARY_LUDZI = (
    "kraj", "miasto", "firma", "zrodlo_typ", "zrodlo", "urzadzenie", "system", "przegladarka", "jezyk", "strona", "wejscie", "wyjscie",
    "blad404", "blad_status", "podejrzany", "kampania",
)
WYMIARY_ROBOTOW = ("robot", "rodzaj_robota", "kraj", "proby_robot", "blad404", "blad_status")
WYMIARY_NIEPEWNYCH = ("robot", "kraj", "zrodlo_typ")
LICZBY = ("wizyty", "odslony", "goscie", "odbicia", "czas_s", "czas_n", "bledy")
# Zestawienia, których strona pokazuje liczbę odsłon (albo razy), a nie odwiedzin, więc po niej się sortują.
WYMIARY_PO_ODSLONACH = ("strona", "blad404", "blad_status")
# Zestawienie prób robotów (wizyt bez odsłon) sortuje się po błędnych żądaniach.
WYMIAR_PROB = "proby_robot"
WYMIARY_ADRESOW = ("strona", "wejscie", "wyjscie", "blad404")
OKNO_TERAZ_S = 30 * 60
MAKS_WIZYT_TERAZ = 20


def _blad(komunikat: str) -> BladAkcji:
    return BladAkcji("dane-niepoprawne", komunikat)


def _tekst(dane: dict[str, Any], pole: str) -> str | None:
    wartosc = dane.get(pole)
    if wartosc is None or wartosc == "":
        return None
    if not isinstance(wartosc, str):
        raise _blad(f"Pole „{pole}” musi być tekstem.")
    return wartosc.strip()[:LIMIT_TEKSTU] or None


def okres_dni(okres: str, od: str | None, do: str | None, teraz: float) -> tuple[str, str]:
    """Pierwszy i ostatni dzień (czas polski, włącznie) dla nazwy okresu albo własnego zakresu."""
    dzis = date.fromisoformat(dzien_z_czasu(teraz))
    if okres == "dzis":
        return dzis.isoformat(), dzis.isoformat()
    if okres == "wczoraj":
        wczoraj = dzis - timedelta(days=1)
        return wczoraj.isoformat(), wczoraj.isoformat()
    if okres in ("7", "30", "90"):
        return (dzis - timedelta(days=int(okres) - 1)).isoformat(), dzis.isoformat()
    if okres == "wlasny":
        if not od or not do or not DATA.match(od) or not DATA.match(do):
            raise _blad("Podaj daty początku i końca w formacie RRRR-MM-DD.")
        try:
            poczatek, koniec = date.fromisoformat(od), date.fromisoformat(do)
        except ValueError as blad:
            raise _blad("Niepoprawna data.") from blad
        if poczatek > koniec:
            raise _blad("Data początku jest późniejsza niż data końca.")
        if (koniec - poczatek).days >= MAKS_ZAKRES_DNI:
            raise _blad("Zakres jest za długi.")
        return poczatek.isoformat(), koniec.isoformat()
    raise _blad("Nieznany okres.")


def normalizuj(dane: dict[str, Any], teraz: float) -> dict[str, Any]:
    """Sprawdza parametry zapytania i zamienia okres na konkretne dni; wynik idzie bez zmian także do drugiego serwera."""
    okres = _tekst(dane, "okres") or "7"
    if okres not in OKRESY:
        raise _blad("Nieznany okres.")
    od, do = okres_dni(okres, _tekst(dane, "od"), _tekst(dane, "do"), teraz)
    grupa = _tekst(dane, "grupa") or "witryny"
    if grupa not in GRUPY_WIDOKU:
        raise _blad("Nieznana grupa witryn.")
    witryna = _tekst(dane, "witryna")
    if witryna is not None and not HOST.match(witryna):
        raise _blad("Niepoprawna nazwa witryny.")
    kto = _tekst(dane, "kto") or "ludzie"
    if kto not in KTO:
        raise _blad("Nieznany rodzaj odwiedzających.")
    na_stronie = dane.get("na_stronie", 25)
    if isinstance(na_stronie, bool) or na_stronie not in NA_STRONIE:
        raise _blad("Niepoprawna liczba pozycji na stronie.")
    strona = dane.get("strona", 1)
    if isinstance(strona, bool) or not isinstance(strona, int) or strona < 1 or (strona - 1) * na_stronie > MAKS_ODSUNIECIE:
        raise _blad("Niepoprawny numer strony.")
    return {
        "okres": okres, "od": od, "do": do, "grupa": grupa, "witryna": witryna, "kto": kto, "strona": strona, "na_stronie": na_stronie,
        "kraj": _tekst(dane, "kraj"), "miasto": _tekst(dane, "miasto"), "ip": _tekst(dane, "ip"), "zrodlo": _tekst(dane, "zrodlo"),
        "sciezka": _tekst(dane, "sciezka"), "q": _tekst(dane, "q"), "id": _tekst(dane, "id"),
    }


def hosty(polaczenie: sqlite3.Connection, parametry: dict[str, Any]) -> list[str]:
    """Hosty objęte zapytaniem: wskazany razem z jego aliasami albo wszystkie z wybranej grupy (testowe tylko na wyraźne żądanie)."""
    if parametry.get("witryna"):
        aliasy = [w["host"] for w in polaczenie.execute("SELECT host FROM witryny WHERE grupa = ? AND nadrzedna = ? ORDER BY host", (GRUPA_ALIASY, parametry["witryna"]))]
        return [parametry["witryna"], *aliasy]
    grupy = GRUPY_ZAKRESU[parametry["grupa"]]
    return [w["host"] for w in polaczenie.execute(f"SELECT host FROM witryny WHERE grupa IN ({','.join('?' * len(grupy))}) ORDER BY host", grupy)]


def _znaki(liczba: int) -> str:
    return ",".join("?" * liczba)


def _suma(wiersz: sqlite3.Row | None) -> dict[str, int]:
    return {k: int((wiersz[k] if wiersz is not None else 0) or 0) for k in LICZBY}


def _sumy_razem(polaczenie: sqlite3.Connection, lista: list[str], od: str, do: str, ludzie: int) -> dict[str, int]:
    if not lista:
        return _suma(None)
    wiersz = polaczenie.execute(
        "SELECT " + ", ".join(f"SUM({k}) AS {k}" for k in LICZBY) + f" FROM agregaty WHERE wymiar = 'razem' AND ludzie = ? AND dzien BETWEEN ? AND ? "
        f"AND witryna IN ({_znaki(len(lista))})", (ludzie, od, do, *lista),
    ).fetchone()
    return _suma(wiersz)


def _unikalni_ludzie(polaczenie: sqlite3.Connection, lista: list[str], od: str, do: str, teraz: float, retencja_dni: int) -> int:
    """Goście z wizyt, które jeszcze mają pełny adres IP, a dla starszych dni suma dziennych liczb gości (zawyżona o powracających)."""
    if not lista:
        return 0
    granica = dzien_z_czasu(granica_szczegolow(teraz, retencja_dni))
    razem = 0
    if do >= granica:
        poczatek = max(od, granica)
        razem += polaczenie.execute(
            "SELECT COUNT(*) FROM (SELECT DISTINCT ip, agent_id FROM wizyty WHERE robot IS NULL AND odslon >= 1 AND poczatek >= ? AND poczatek < ? "
            f"AND witryna IN ({_znaki(len(lista))}))", (poczatek_dnia(poczatek), poczatek_dnia(_nastepny(do)), *lista),
        ).fetchone()[0]
    if od < granica:
        koniec_starych = min(do, (date.fromisoformat(granica) - timedelta(days=1)).isoformat())
        razem += int(polaczenie.execute(
            f"SELECT COALESCE(SUM(goscie), 0) FROM agregaty WHERE wymiar = 'razem' AND ludzie = 1 AND dzien BETWEEN ? AND ? AND witryna IN ({_znaki(len(lista))})",
            (od, koniec_starych, *lista),
        ).fetchone()[0])
    return int(razem)


def _nastepny(dzien: str) -> str:
    return (date.fromisoformat(dzien) + timedelta(days=1)).isoformat()


# Agregaty sprzed scalenia `/index.html` z `/` mają obie pozycje, więc zestawienia adresów łączą je przy odczycie.
_ADRES_BEZ_INDEKSU = (
    "CASE WHEN wartosc LIKE '%/index.html' THEN substr(wartosc, 1, length(wartosc) - 10) "
    "WHEN wartosc LIKE '%/index.htm' THEN substr(wartosc, 1, length(wartosc) - 9) ELSE wartosc END"
)


def klucz_sortowania(wymiar: str, pozycja: dict[str, Any]) -> tuple[int, int]:
    """Kolejność pozycji zestawienia: malejąco po liczbie pokazywanej na stronie (odsłony lub odwiedziny), potem po drugiej."""
    if wymiar == WYMIAR_PROB:
        return -pozycja.get("bledy", 0), -pozycja["wizyty"]
    if wymiar in WYMIARY_PO_ODSLONACH:
        return -pozycja["odslony"], -pozycja["wizyty"]
    return -pozycja["wizyty"], -pozycja["odslony"]


def _lista(polaczenie: sqlite3.Connection, lista: list[str], od: str, do: str, ludzie: int, wymiar: str, limit: int = WIERSZY_NA_LISTE) -> list[dict[str, Any]]:
    if not lista:
        return []
    klucz = _ADRES_BEZ_INDEKSU if wymiar in WYMIARY_ADRESOW else "wartosc"
    kolejnosc = "SUM(odslony) DESC, SUM(wizyty) DESC" if wymiar in WYMIARY_PO_ODSLONACH else "SUM(wizyty) DESC, SUM(odslony) DESC"
    if wymiar == WYMIAR_PROB:
        kolejnosc = "SUM(bledy) DESC, SUM(wizyty) DESC"
    wiersze = polaczenie.execute(
        f"SELECT {klucz} AS klucz, SUM(wizyty) AS wizyty, SUM(odslony) AS odslony, SUM(bledy) AS bledy FROM agregaty "
        f"WHERE wymiar = ? AND ludzie = ? AND dzien BETWEEN ? AND ? AND witryna IN ({_znaki(len(lista))}) GROUP BY klucz "
        f"ORDER BY {kolejnosc}, klucz LIMIT ?", (wymiar, ludzie, od, do, *lista, limit),
    ).fetchall()
    pola = ("wizyty", "odslony", "bledy") if wymiar == WYMIAR_PROB else ("wizyty", "odslony")
    return [{"klucz": w["klucz"], **{pole: int(w[pole]) for pole in pola}} for w in wiersze]


def szereg(polaczenie: sqlite3.Connection | None, lista: list[str], od: str, do: str) -> dict[str, Any]:
    """Wykres: godziny dla jednego dnia, dni dla dłuższego okresu; brakujące punkty mają zera."""
    godzinowy = od == do
    punkty: dict[str, dict[str, dict[str, int]]] = {}
    if godzinowy:
        for godzina in range(25):
            punkty[f"{od} {godzina:02d}"] = {"ludzie": {"wizyty": 0, "odslony": 0}, "roboty": {"wizyty": 0, "odslony": 0}}
    else:
        for dzien in dni_zakresu(od, do):
            punkty[dzien] = {"ludzie": {"wizyty": 0, "odslony": 0}, "roboty": {"wizyty": 0, "odslony": 0}}
    if lista and polaczenie is not None:
        zapytanie = (
            "SELECT dzien, wartosc, ludzie, SUM(wizyty) AS wizyty, SUM(odslony) AS odslony FROM agregaty "
            f"WHERE wymiar = ? AND dzien BETWEEN ? AND ? AND witryna IN ({_znaki(len(lista))}) GROUP BY dzien, wartosc, ludzie"
        )
        for w in polaczenie.execute(zapytanie, ("godzina" if godzinowy else "razem", od, do, *lista)).fetchall():
            klucz = f"{w['dzien']} {w['wartosc']}" if godzinowy else w["dzien"]
            if klucz in punkty:
                if w["ludzie"] in (KLASA_NIEPEWNI, KLASA_UZYTKOWNICY):
                    continue
                cel = punkty[klucz]["ludzie" if w["ludzie"] else "roboty"]
                cel["wizyty"] += int(w["wizyty"])
                cel["odslony"] += int(w["odslony"])
    if godzinowy and not any(p["ludzie"]["wizyty"] or p["roboty"]["wizyty"] for k, p in punkty.items() if k.endswith(" 24")):
        punkty.pop(f"{od} 24", None)
    return {"krok": "godzina" if godzinowy else "dzien", "punkty": [{"t": k, **v} for k, v in punkty.items()]}


def poprzedni_okres(od: str, do: str) -> tuple[str, str]:
    """Okres tej samej długości tuż przed `od`–`do` (dla jednego dnia: dzień wcześniej)."""
    dni = (date.fromisoformat(do) - date.fromisoformat(od)).days + 1
    koniec = date.fromisoformat(od) - timedelta(days=1)
    return (koniec - timedelta(days=dni - 1)).isoformat(), koniec.isoformat()


def _liczby_okresu(
    polaczenie: sqlite3.Connection, lista: list[str], od: str, do: str, teraz: float, retencja_dni: int,
) -> tuple[dict[str, int], dict[str, int], dict[str, int], dict[str, int]]:
    ludzie = _sumy_razem(polaczenie, lista, od, do, KLASA_LUDZIE)
    ludzie["goscie"] = _unikalni_ludzie(polaczenie, lista, od, do, teraz, retencja_dni)
    return ludzie, _sumy_razem(polaczenie, lista, od, do, KLASA_ROBOTY), _sumy_razem(polaczenie, lista, od, do, KLASA_NIEPEWNI), _sumy_razem(polaczenie, lista, od, do, KLASA_UZYTKOWNICY)


def _proby(polaczenie: sqlite3.Connection, lista: list[str], od: str, do: str) -> dict[str, int]:
    """Wizyty-próby (bez żadnej odsłony: same błędne adresy, skanowanie) robotów w okresie i ich błędne żądania."""
    if not lista:
        return {"wizyty": 0, "bledy": 0}
    wiersz = polaczenie.execute(
        "SELECT COALESCE(SUM(wizyty), 0) AS wizyty, COALESCE(SUM(bledy), 0) AS bledy FROM agregaty "
        f"WHERE wymiar = 'proby' AND ludzie = ? AND dzien BETWEEN ? AND ? AND witryna IN ({_znaki(len(lista))})", (KLASA_ROBOTY, od, do, *lista),
    ).fetchone()
    return {"wizyty": int(wiersz["wizyty"]), "bledy": int(wiersz["bledy"])}


def po_witrynach(polaczenie: sqlite3.Connection, lista: list[str], od: str, do: str, teraz: float, retencja_dni: int) -> list[dict[str, Any]]:
    """Odwiedziny, goście i odsłony ludzi każdego hosta z osobna (po jednym zapytaniu na rodzaj liczby, a nie na host).

    `ma_dane` mówi, czy w dziennikach Caddy pojawił się kiedykolwiek ten host. Goście liczą się jak w `_unikalni_ludzie`:
    z wizyt z pełnym adresem IP, a dla dni starszych niż okres przechowywania z sumy dziennych liczb. `niepewni` to wizyty niepewne,
    `grupa` i `nadrzedna` opisują miejsce hosta w hierarchii domen.
    """
    if not lista:
        return []
    znane = {w["host"]: w for w in polaczenie.execute("SELECT host, pierwszy, grupa, nadrzedna FROM witryny")}
    witryny_sql = _znaki(len(lista))
    ludzie = {w["witryna"]: w for w in polaczenie.execute(
        f"SELECT witryna, SUM(wizyty) AS wizyty, SUM(odslony) AS odslony FROM agregaty WHERE wymiar = 'razem' AND ludzie = 1 AND dzien BETWEEN ? AND ? AND witryna IN ({witryny_sql}) GROUP BY witryna",
        (od, do, *lista),
    )}
    pozostali: dict[tuple[str, int], int] = {(w["witryna"], w["ludzie"]): int(w["wizyty"]) for w in polaczenie.execute(
        f"SELECT witryna, ludzie, SUM(wizyty) AS wizyty FROM agregaty WHERE wymiar = 'razem' AND ludzie IN (0, 2) AND dzien BETWEEN ? AND ? AND witryna IN ({witryny_sql}) GROUP BY witryna, ludzie",
        (od, do, *lista),
    )}
    goscie: dict[str, int] = {}
    granica = dzien_z_czasu(granica_szczegolow(teraz, retencja_dni))
    if do >= granica:
        poczatek = max(od, granica)
        for w in polaczenie.execute(
            "SELECT witryna, COUNT(*) AS goscie FROM (SELECT DISTINCT witryna, ip, agent_id FROM wizyty WHERE robot IS NULL AND odslon >= 1 AND poczatek >= ? AND poczatek < ? "
            f"AND witryna IN ({witryny_sql})) GROUP BY witryna", (poczatek_dnia(poczatek), poczatek_dnia(_nastepny(do)), *lista),
        ):
            goscie[w["witryna"]] = int(w["goscie"])
    if od < granica:
        koniec_starych = min(do, (date.fromisoformat(granica) - timedelta(days=1)).isoformat())
        for w in polaczenie.execute(
            f"SELECT witryna, SUM(goscie) AS goscie FROM agregaty WHERE wymiar = 'razem' AND ludzie = 1 AND dzien BETWEEN ? AND ? AND witryna IN ({witryny_sql}) GROUP BY witryna",
            (od, koniec_starych, *lista),
        ):
            goscie[w["witryna"]] = goscie.get(w["witryna"], 0) + int(w["goscie"] or 0)
    wynik = [
        {
            "host": host, "wizyty": int(ludzie[host]["wizyty"]) if host in ludzie else 0, "goscie": goscie.get(host, 0),
            "odslony": int(ludzie[host]["odslony"]) if host in ludzie else 0, "roboty": pozostali.get((host, KLASA_ROBOTY), 0),
            "niepewni": pozostali.get((host, KLASA_NIEPEWNI), 0), "ma_dane": host in znane and znane[host]["pierwszy"] is not None,
            "grupa": znane[host]["grupa"] if host in znane else GRUPA_USLUGI, "nadrzedna": znane[host]["nadrzedna"] if host in znane else None,
        }
        for host in lista
    ]
    return sorted(wynik, key=lambda w: (-w["wizyty"], -w["odslony"], w["host"]))


POLA_LICZBOWE_WITRYNY = ("wizyty", "goscie", "odslony", "roboty", "niepewni")


def hierarchia(wiersze: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Wiersze hostów, w których aliasy (przekierowania i dawne domeny) są doliczone do hosta docelowego i nie mają własnego wiersza.

    Alias, którego hosta docelowego nie ma w wierszach, zostaje osobno. `dolaczone` wymienia aliasy, które miały dziennik.
    """
    po_hoscie = {w["host"]: {**w, "dolaczone": []} for w in wiersze}
    aliasy = {w["host"]: w["nadrzedna"] for w in wiersze if w["grupa"] == GRUPA_ALIASY}

    def cel_ostateczny(host: str) -> str | None:
        """Host, na który prowadzi łańcuch aliasów (a → b → c daje c), niezależnie od kolejności wierszy; None przy cyklu."""
        odwiedzone = {host}
        cel = aliasy.get(host)
        while cel in aliasy:
            if cel in odwiedzone:
                return None
            odwiedzone.add(cel)
            cel = aliasy[cel]
        return cel

    for w in wiersze:
        cel = po_hoscie.get(cel_ostateczny(w["host"])) if w["grupa"] == GRUPA_ALIASY else None
        if cel is None:
            continue
        for pole in POLA_LICZBOWE_WITRYNY:
            cel[pole] += w[pole]
        if w["ma_dane"]:
            cel["ma_dane"] = True
            cel["dolaczone"].append(w["host"])
        del po_hoscie[w["host"]]
    return sorted(po_hoscie.values(), key=lambda w: (-w["wizyty"], -w["odslony"], w["host"]))


def zmiany_zrodla_okresu(zmiany: tuple[tuple[str, ...], ...], lista: list[str], pod: str, do: str) -> list[dict[str, str]]:
    """Zmiany sposobu zbierania danych, które wypadają wewnątrz porównywanych okresów (od poprzedniego do bieżącego) dla hostów zapytania."""
    return [{"witryna": witryna, "od": od, "opis": opis} for witryna, od, opis, *_ in zmiany if witryna in lista and pod < od <= do]


def przeglad(polaczenie: sqlite3.Connection, parametry: dict[str, Any], teraz: float, retencja_dni: int, zmiany_zrodla: tuple[tuple[str, ...], ...] = ()) -> dict[str, Any]:
    lista = hosty(polaczenie, parametry)
    od, do = parametry["od"], parametry["do"]
    ludzie, roboty, niepewni, uzytkownicy = _liczby_okresu(polaczenie, lista, od, do, teraz, retencja_dni)
    roboty["proby"] = _proby(polaczenie, lista, od, do)
    pod, pdo = poprzedni_okres(od, do)
    poprzedni_ludzie, poprzednie_roboty, poprzedni_niepewni, poprzedni_uzytkownicy = _liczby_okresu(polaczenie, lista, pod, pdo, teraz, retencja_dni)
    wszystkie = po_witrynach(polaczenie, [w["host"] for w in polaczenie.execute("SELECT host FROM witryny ORDER BY host")], od, do, teraz, retencja_dni)
    w_zakresie = set(lista)
    return {
        "ok": True, "od": od, "do": do, "witryny": lista, "ludzie": ludzie, "roboty": roboty, "niepewni": niepewni, "uzytkownicy": uzytkownicy,
        "szereg": szereg(polaczenie, lista, od, do),
        "poprzedni": {
            "od": pod, "do": pdo, "ludzie": poprzedni_ludzie, "roboty": poprzednie_roboty, "niepewni": poprzedni_niepewni, "uzytkownicy": poprzedni_uzytkownicy,
            "szereg": szereg(polaczenie, lista, pod, pdo),
        },
        "po_witrynach": [w for w in wszystkie if w["host"] in w_zakresie],
        "hierarchia": hierarchia(wszystkie),
        "zmiany_zrodla": zmiany_zrodla_okresu(zmiany_zrodla, lista, pod, do),
        "listy": {w: _lista(polaczenie, lista, od, do, KLASA_LUDZIE, w) for w in WYMIARY_LUDZI},
        "listy_roboty": {w: _lista(polaczenie, lista, od, do, KLASA_ROBOTY, w) for w in WYMIARY_ROBOTOW},
        "listy_niepewni": {w: _lista(polaczenie, lista, od, do, KLASA_NIEPEWNI, w) for w in WYMIARY_NIEPEWNYCH},
    }


def teraz_na_stronach(polaczenie: sqlite3.Connection, parametry: dict[str, Any], teraz: float, serwer: str) -> dict[str, Any]:
    """Ludzie, których wizyta trwała jeszcze w ostatnich 30 minutach: liczba, goście i najświeższe wizyty."""
    lista = hosty(polaczenie, parametry)
    puste = {"ok": True, "okno_min": OKNO_TERAZ_S // 60, "razem": 0, "goscie": 0, "wizyty": []}
    if not lista:
        return puste
    warunek = f"w.witryna IN ({_znaki(len(lista))}) AND w.koniec >= ? AND w.robot IS NULL AND w.odslon >= 1"
    argumenty = (*lista, int(teraz) - OKNO_TERAZ_S)
    sumy = polaczenie.execute(f"SELECT COUNT(*) AS razem, COUNT(DISTINCT w.ip || '|' || w.agent_id) AS goscie FROM wizyty w WHERE {warunek}", argumenty).fetchone()
    wiersze = polaczenie.execute(
        f"SELECT {POLA_WIZYTY} FROM wizyty w JOIN agenci a ON a.id = w.agent_id WHERE {warunek} ORDER BY w.koniec DESC, w.id DESC LIMIT ?",
        (*argumenty, MAKS_WIZYT_TERAZ),
    ).fetchall()
    return {**puste, "razem": int(sumy["razem"]), "goscie": int(sumy["goscie"]), "wizyty": [_wiersz_wizyty(w, serwer) for w in wiersze]}


def scal_teraz(wyniki: list[dict[str, Any]]) -> dict[str, Any]:
    wizyty = sorted((w for wynik in wyniki for w in wynik["wizyty"]), key=lambda w: (-w["koniec"], w["id"]))
    return {
        "ok": True, "okno_min": OKNO_TERAZ_S // 60, "razem": sum(w["razem"] for w in wyniki), "goscie": sum(w["goscie"] for w in wyniki),
        "wizyty": wizyty[:MAKS_WIZYT_TERAZ], "powody": [w["powod"] for w in wyniki if w.get("powod")],
    }


NAZWY_TYPOW_ZRODEL = {
    "bezpośrednio": "Wejście bezpośrednie", "wyszukiwarka": "Wyszukiwarki", "serwis społecznościowy": "Serwisy społecznościowe", "kampania": "Kampanie", "inna strona": "Inne strony",
}
NAZWY_URZADZEN = {"komputer": "Komputer", "telefon": "Telefon", "tablet": "Tablet", "inne": "Inne"}
OPISY_KODOW_HTTP = {
    "200": "ukryty plik z odpowiedzią zastępczą", "400": "złe żądanie", "401": "brak logowania", "403": "brak dostępu", "404": "nie znaleziono", "405": "niedozwolona metoda", "408": "przekroczony czas żądania",
    "410": "usunięte", "413": "za duże żądanie", "429": "za dużo żądań", "500": "błąd serwera", "502": "błąd serwera pośredniczącego", "503": "usługa niedostępna", "504": "serwer pośredniczący bez odpowiedzi",
}


def nazwa_pozycji(wymiar: str, klucz: str) -> str:
    """Nazwa pozycji zestawienia do pokazania na stronie (po polsku) z klucza zapisanego w agregatach."""
    if wymiar in ("kraj", "podejrzany"):
        return nazwa_kraju(None if klucz == "?" else klucz)
    if wymiar == "miasto":
        kraj, _, miasto = klucz.partition("|")
        if kraj == "?" and miasto == "?":
            return "Nieznane miejsce"
        return f"{nazwa_miasta(None if miasto == '?' else miasto)}, {nazwa_kraju(None if kraj == '?' else kraj)}"
    if wymiar == "kampania":
        zrodlo, _, kampania = klucz.partition("|")
        return f"{kampania} ({zrodlo})" if zrodlo else kampania
    if wymiar in ("rodzaj_robota", "robot"):
        return agenci.ZASTAPIONE_RODZAJE.get(klucz, klucz)
    if wymiar == "proby_robot":
        return klucz or "Program bez nazwy"
    if wymiar == "firma":
        numer, _, nazwa = klucz.partition("|")
        if not nazwa:
            return "Nieznany dostawca"
        return f"{nazwa} (AS{numer})" if numer not in ("", "0") else nazwa
    if wymiar == "zrodlo_typ":
        return NAZWY_TYPOW_ZRODEL.get(klucz, klucz or "Nieznane")
    if wymiar == "zrodlo":
        typ, _, nazwa = klucz.partition("|")
        if typ == "bezpośrednio" or not nazwa:
            return NAZWY_TYPOW_ZRODEL.get(typ, typ or "Nieznane")
        return f"{nazwa} ({typ})"
    if wymiar == "urzadzenie":
        return NAZWY_URZADZEN.get(klucz, klucz)
    if wymiar == "jezyk":
        return "Nieznany" if klucz == "?" else NAZWY_JEZYKOW.get(klucz, klucz)
    if wymiar == "blad_status":
        opis = OPISY_KODOW_HTTP.get(klucz)
        return f"{klucz} — {opis}" if opis else klucz
    return klucz


def dodaj_nazwy(wynik: dict[str, Any]) -> None:
    for nazwa_listy in ("listy", "listy_roboty", "listy_niepewni"):
        for wymiar, pozycje in wynik[nazwa_listy].items():
            for pozycja in pozycje:
                pozycja["nazwa"] = nazwa_pozycji(wymiar, pozycja["klucz"])


def _suma_liczb(wyniki: list[dict[str, Any]], grupa: str) -> dict[str, int]:
    return {k: sum(w.get(grupa, {}).get(k, 0) for w in wyniki) for k in LICZBY}


def _suma_prob(wyniki: list[dict[str, Any]]) -> dict[str, int]:
    return {k: sum(w["roboty"].get("proby", {}).get(k, 0) for w in wyniki) for k in ("wizyty", "bledy")}


def _scal_szereg(wyniki: list[dict[str, Any]]) -> dict[str, Any]:
    punkty: dict[str, dict[str, dict[str, int]]] = {}
    for w in wyniki:
        for p in w["szereg"]["punkty"]:
            cel = punkty.setdefault(p["t"], {"ludzie": {"wizyty": 0, "odslony": 0}, "roboty": {"wizyty": 0, "odslony": 0}})
            for grupa in ("ludzie", "roboty"):
                cel[grupa]["wizyty"] += p[grupa]["wizyty"]
                cel[grupa]["odslony"] += p[grupa]["odslony"]
    return {"krok": wyniki[0]["szereg"]["krok"], "punkty": [{"t": k, **v} for k, v in sorted(punkty.items())]}


def _scal_poprzedni(wyniki: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not wyniki:
        return None
    pierwszy = wyniki[0]
    roboty = _suma_liczb(wyniki, "roboty")
    roboty["proby"] = _suma_prob(wyniki)
    return {
        "od": pierwszy["od"], "do": pierwszy["do"], "ludzie": _suma_liczb(wyniki, "ludzie"), "roboty": roboty,
        "niepewni": _suma_liczb(wyniki, "niepewni"), "uzytkownicy": _suma_liczb(wyniki, "uzytkownicy"), "szereg": _scal_szereg(wyniki),
    }


def _scal_po_witrynach(wiersze: list[dict[str, Any]]) -> list[dict[str, Any]]:
    suma: dict[str, dict[str, Any]] = {}
    for w in wiersze:
        cel = suma.setdefault(w["host"], {
            "host": w["host"], "wizyty": 0, "goscie": 0, "odslony": 0, "roboty": 0, "niepewni": 0, "ma_dane": False,
            "grupa": w.get("grupa", GRUPA_USLUGI), "nadrzedna": w.get("nadrzedna"), "dolaczone": [],
        })
        for pole in POLA_LICZBOWE_WITRYNY:
            cel[pole] += w.get(pole, 0)
        cel["ma_dane"] = cel["ma_dane"] or w["ma_dane"]
        cel["dolaczone"] = sorted({*cel["dolaczone"], *w.get("dolaczone", [])})
    return sorted(suma.values(), key=lambda w: (-w["wizyty"], -w["odslony"], w["host"]))


def scal_przeglad(wyniki: list[dict[str, Any]]) -> dict[str, Any]:
    """Sumuje przeglądy z kilku serwerów; goście z różnych serwerów są różnymi gośćmi (witryna leży na jednym serwerze)."""
    pierwszy = wyniki[0]
    scalone: dict[str, Any] = {"ok": True, "od": pierwszy["od"], "do": pierwszy["do"], "witryny": sorted({h for w in wyniki for h in w["witryny"]})}
    for grupa in ("ludzie", "roboty", "niepewni", "uzytkownicy"):
        scalone[grupa] = _suma_liczb(wyniki, grupa)
    scalone["roboty"]["proby"] = _suma_prob(wyniki)
    scalone["szereg"] = _scal_szereg(wyniki)
    scalone["poprzedni"] = _scal_poprzedni([w["poprzedni"] for w in wyniki if w.get("poprzedni")])
    scalone["po_witrynach"] = _scal_po_witrynach([w for wynik in wyniki for w in wynik.get("po_witrynach", [])])
    scalone["hierarchia"] = _scal_po_witrynach([w for wynik in wyniki for w in wynik.get("hierarchia", [])])
    scalone["zmiany_zrodla"] = [z for wynik in wyniki for z in wynik.get("zmiany_zrodla", [])]
    # Serwer ze starszą wersją programu nie zna części zestawień (np. wizyt niepewnych), więc brakujące traktujemy jak puste.
    for nazwa_listy, wymiary in (("listy", WYMIARY_LUDZI), ("listy_roboty", WYMIARY_ROBOTOW), ("listy_niepewni", WYMIARY_NIEPEWNYCH)):
        scalone[nazwa_listy] = {}
        for wymiar in wymiary:
            suma: dict[str, dict[str, int]] = defaultdict(lambda: {"wizyty": 0, "odslony": 0, "bledy": 0})
            for w in wyniki:
                for pozycja in w.get(nazwa_listy, {}).get(wymiar, []):
                    for pole in ("wizyty", "odslony", "bledy"):
                        suma[pozycja["klucz"]][pole] += pozycja.get(pole, 0)
            posortowane = sorted(suma.items(), key=lambda x: (*klucz_sortowania(wymiar, x[1]), x[0]))[:WIERSZY_NA_LISTE]
            pola = ("wizyty", "odslony", "bledy") if wymiar == WYMIAR_PROB else ("wizyty", "odslony")
            scalone[nazwa_listy][wymiar] = [{"klucz": k, **{pole: v[pole] for pole in pola}} for k, v in posortowane]
    scalone["powody"] = [w["powod"] for w in wyniki if w.get("powod")]
    dodaj_nazwy(scalone)
    return scalone


# --- lista wizyt ---------------------------------------------------------------------------------


def _kody_krajow(tekst: str) -> list[str]:
    szukany = tekst.strip().lower()
    if KRAJ_KOD.match(tekst.strip()):
        return [tekst.strip().upper()]
    return [kod for kod, nazwa in NAZWY_KRAJOW.items() if szukany in nazwa.lower()]


def _nazwy_miasta(tekst: str) -> list[str]:
    szukany = tekst.strip().lower()
    return [tekst.strip(), *[angielska for angielska, polska in NAZWY_MIAST_POLSKICH.items() if szukany in polska.lower() and angielska.lower() != szukany]]


def _like(tekst: str) -> str:
    return "%" + tekst.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _warunki_wizyt(lista: list[str], parametry: dict[str, Any]) -> tuple[str, list[Any]]:
    warunki = [f"w.witryna IN ({_znaki(len(lista))})", "w.poczatek >= ?", "w.poczatek < ?"]
    argumenty: list[Any] = [*lista, poczatek_dnia(parametry["od"]), poczatek_dnia(_nastepny(parametry["do"]))]
    warunki.append({
        "ludzie": "w.robot IS NULL AND w.odslon >= 1", "niepewni": f"w.rodzaj_robota = '{agenci.RODZAJ_NIEPEWNY}' AND w.odslon >= 1",
        "uzytkownicy": f"w.rodzaj_robota = '{agenci.RODZAJ_UZYTKOWNIK_APLIKACJI}' AND w.odslon >= 1",
        "roboty": f"w.robot IS NOT NULL AND COALESCE(w.rodzaj_robota, '') NOT IN ('{agenci.RODZAJ_NIEPEWNY}', '{agenci.RODZAJ_UZYTKOWNIK_APLIKACJI}') AND w.odslon >= 1",
        "proby": "w.robot IS NOT NULL AND w.odslon = 0", "wszyscy": "(w.robot IS NOT NULL OR w.odslon >= 1)",
    }[parametry["kto"]])
    if parametry.get("kraj"):
        kody = _kody_krajow(parametry["kraj"]) or ["?"]
        warunki.append(f"w.kraj IN ({_znaki(len(kody))})")
        argumenty += kody
    if parametry.get("miasto"):
        nazwy = _nazwy_miasta(parametry["miasto"])
        warunki.append("(" + " OR ".join("w.miasto LIKE ? ESCAPE '\\'" for _ in nazwy) + ")")
        argumenty += [_like(n) for n in nazwy]
    if parametry.get("ip"):
        warunki.append("w.ip LIKE ? ESCAPE '\\'")
        argumenty.append(_like(parametry["ip"]).removeprefix("%"))
    if parametry.get("zrodlo"):
        warunki.append("(w.zrodlo LIKE ? ESCAPE '\\' OR w.zrodlo_typ LIKE ? ESCAPE '\\')")
        argumenty += [_like(parametry["zrodlo"])] * 2
    if parametry.get("sciezka"):
        warunki.append("EXISTS (SELECT 1 FROM odslony o WHERE o.wizyta_id = w.id AND o.blad = 0 AND o.sciezka LIKE ? ESCAPE '\\')")
        argumenty.append(_like(parametry["sciezka"]))
    if parametry.get("q"):
        q = parametry["q"]
        alternatywy = [
            "w.ip LIKE ? ESCAPE '\\'", "w.firma LIKE ? ESCAPE '\\'", "w.zrodlo LIKE ? ESCAPE '\\'", "w.wejscie LIKE ? ESCAPE '\\'",
            "w.robot LIKE ? ESCAPE '\\'", "w.witryna LIKE ? ESCAPE '\\'",
        ]
        argumenty += [_like(q).removeprefix("%"), *[_like(q)] * 5]
        nazwy = _nazwy_miasta(q)
        alternatywy += ["w.miasto LIKE ? ESCAPE '\\'"] * len(nazwy)
        argumenty += [_like(n) for n in nazwy]
        kody = _kody_krajow(q)
        if kody:
            alternatywy.append(f"w.kraj IN ({_znaki(len(kody))})")
            argumenty += kody
        warunki.append("(" + " OR ".join(alternatywy) + ")")
    return " AND ".join(warunki), argumenty


def _wiersz_wizyty(w: sqlite3.Row, serwer: str) -> dict[str, Any]:
    zmierzony = int(w["pomiar_n"]) > 0
    if zmierzony:
        czas = round(int(w["pomiar_ms"]) / 1000)
    else:
        czas = int(w["ostatnia_odslona"] - w["pierwsza_odslona"]) if w["odslon"] >= 2 and w["ostatnia_odslona"] is not None else None
    return {
        "id": f"{serwer}:{w['id']}", "serwer": serwer, "poczatek": int(w["poczatek"]), "koniec": int(w["koniec"]), "witryna": w["witryna"], "ip": w["ip"],
        "kraj": w["kraj"] or "", "kraj_nazwa": nazwa_kraju(w["kraj"]) if w["kraj"] else "", "miasto": w["miasto"] or "",
        "miasto_nazwa": nazwa_miasta(w["miasto"]) if w["miasto"] else "", "firma": w["firma"] or "", "zrodlo_typ": w["zrodlo_typ"] or "", "zrodlo": w["zrodlo"] or "",
        "odslon": int(w["odslon"]), "bledow": int(w["bledow"]), "czas_s": czas, "czas_zmierzony": zmierzony, "wejscie": w["wejscie"], "wyjscie": w["wyjscie"], "jezyk": w["jezyk"] or "",
        "jezyk_nazwa": NAZWY_JEZYKOW.get(w["jezyk"], w["jezyk"]) if w["jezyk"] else "",
        "urzadzenie": w["urzadzenie"], "system": w["system"], "przegladarka": w["przegladarka"], "robot": w["robot"], "rodzaj_robota": w["rodzaj_robota"],
        "robot_potwierdzony": None if w["weryfikacja"] is None else bool(w["weryfikacja"]),
    }


POLA_WIZYTY = (
    "w.id, w.witryna, w.poczatek, w.koniec, w.ip, w.kraj, w.miasto, w.firma, w.asn, w.zrodlo_typ, w.zrodlo, w.odslon, w.bledow, w.pierwsza_odslona, "
    "w.ostatnia_odslona, w.wejscie, w.wyjscie, w.jezyk, w.robot, w.rodzaj_robota, w.weryfikacja, w.pomiar_ms, w.pomiar_n, a.urzadzenie, a.system, a.przegladarka, a.tekst"
)


def wizyty(polaczenie: sqlite3.Connection, parametry: dict[str, Any], serwer: str) -> dict[str, Any]:
    """Jedna strona listy wizyt od najnowszej; pierwsze `strona * na_stronie` pozycji, żeby serwery dało się scalić."""
    lista = hosty(polaczenie, parametry)
    if not lista:
        return {"ok": True, "razem": 0, "wizyty": []}
    warunek, argumenty = _warunki_wizyt(lista, parametry)
    razem = int(polaczenie.execute(f"SELECT COUNT(*) FROM wizyty w WHERE {warunek}", argumenty).fetchone()[0])
    wiersze = polaczenie.execute(
        f"SELECT {POLA_WIZYTY} FROM wizyty w JOIN agenci a ON a.id = w.agent_id WHERE {warunek} ORDER BY w.poczatek DESC, w.id DESC LIMIT ?",
        (*argumenty, parametry["strona"] * parametry["na_stronie"]),
    ).fetchall()
    return {"ok": True, "razem": razem, "wizyty": [_wiersz_wizyty(w, serwer) for w in wiersze]}


def scal_wizyty(wyniki: list[dict[str, Any]], strona: int, na_stronie: int) -> dict[str, Any]:
    wszystkie = sorted((w for wynik in wyniki for w in wynik["wizyty"]), key=lambda w: (-w["poczatek"], w["id"]))
    poczatek = (strona - 1) * na_stronie
    return {"ok": True, "razem": sum(w["razem"] for w in wyniki), "strona": strona, "na_stronie": na_stronie, "wizyty": wszystkie[poczatek:poczatek + na_stronie]}


def wizyta(polaczenie: sqlite3.Connection, numer: int, serwer: str) -> dict[str, Any]:
    wiersz = polaczenie.execute(f"SELECT {POLA_WIZYTY} FROM wizyty w JOIN agenci a ON a.id = w.agent_id WHERE w.id = ?", (numer,)).fetchone()
    if wiersz is None:
        raise BladAkcji("nie-ma", "Tej wizyty nie ma już w bazie (szczegóły są przechowywane ograniczony czas).")
    odslony = polaczenie.execute("SELECT t, sciezka, status, blad FROM odslony WHERE wizyta_id = ? ORDER BY t, rowid", (numer,)).fetchall()
    opis = _wiersz_wizyty(wiersz, serwer)
    opis.update({
        "asn": wiersz["asn"], "agent": wiersz["tekst"],
        "odslony": [{"t": int(o["t"]), "sciezka": o["sciezka"], "status": int(o["status"]), "blad": bool(o["blad"])} for o in odslony],
        "ucieto": len(odslony) < int(wiersz["odslon"]) + int(wiersz["bledow"]),
    })
    return {"ok": True, "wizyta": opis}


# --- witryny i stan ------------------------------------------------------------------------------


def witryny(polaczenie: sqlite3.Connection, serwer: str) -> dict[str, Any]:
    wiersze = polaczenie.execute(
        "SELECT w.host, w.grupa, w.nadrzedna, w.etap, w.pierwszy, w.ostatni, "
        "(SELECT COALESCE(SUM(a.wizyty), 0) FROM agregaty a WHERE a.witryna = w.host AND a.wymiar = 'razem' AND a.ludzie = 1) AS wizyty "
        "FROM witryny w ORDER BY w.host",
    ).fetchall()
    meta = {m["klucz"]: m["wartosc"] for m in polaczenie.execute("SELECT klucz, wartosc FROM meta")}
    return {
        "ok": True, "serwer": serwer, "historia_wczytana": "historia_wczytana" in meta, "ostatni_cykl": meta.get("ostatni_cykl"),
        "witryny": [
            {"host": w["host"], "grupa": w["grupa"], "nadrzedna": w["nadrzedna"], "serwer": serwer, "pierwszy": w["pierwszy"], "ostatni": w["ostatni"], "ma_dane": w["pierwszy"] is not None}
            for w in wiersze
        ],
    }


def scal_witryny(wyniki: list[dict[str, Any]]) -> dict[str, Any]:
    wszystkie: dict[str, dict[str, Any]] = {}
    for wynik in wyniki:
        for w in wynik["witryny"]:
            obecna = wszystkie.get(w["host"])
            if obecna is None or (w["ma_dane"] and not obecna["ma_dane"]):
                wszystkie[w["host"]] = w
    return {
        "ok": True, "witryny": sorted(wszystkie.values(), key=lambda w: w["host"]),
        "historia_wczytana": all(w["historia_wczytana"] for w in wyniki),
        "serwery": [{"serwer": w["serwer"], "historia_wczytana": w["historia_wczytana"], "ostatni_cykl": w["ostatni_cykl"]} for w in wyniki],
    }


# --- wyniki serwera bez danych ---------------------------------------------------------------------


def pusty_przeglad(od: str, do: str, powod: str) -> dict[str, Any]:
    """Przegląd serwera, który nie zbiera odwiedzin albo jeszcze nie ma bazy: same zera w tym samym kształcie."""
    return {
        "ok": True, "od": od, "do": do, "witryny": [], "ludzie": dict.fromkeys(LICZBY, 0),
        "roboty": {**dict.fromkeys(LICZBY, 0), "proby": {"wizyty": 0, "bledy": 0}}, "niepewni": dict.fromkeys(LICZBY, 0), "uzytkownicy": dict.fromkeys(LICZBY, 0),
        "szereg": szereg(None, [], od, do), "listy": {w: [] for w in WYMIARY_LUDZI}, "listy_roboty": {w: [] for w in WYMIARY_ROBOTOW},
        "listy_niepewni": {w: [] for w in WYMIARY_NIEPEWNYCH}, "poprzedni": None, "po_witrynach": [], "hierarchia": [], "zmiany_zrodla": [], "powod": powod,
    }


def puste_teraz(powod: str) -> dict[str, Any]:
    return {"ok": True, "okno_min": OKNO_TERAZ_S // 60, "razem": 0, "goscie": 0, "wizyty": [], "powod": powod}


def puste_wizyty(powod: str) -> dict[str, Any]:
    return {"ok": True, "razem": 0, "wizyty": [], "powod": powod}


def puste_witryny(serwer: str, powod: str) -> dict[str, Any]:
    return {"ok": True, "serwer": serwer, "witryny": [], "historia_wczytana": False, "ostatni_cykl": None, "powod": powod}
