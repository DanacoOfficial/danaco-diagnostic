"""Opis sesji Code CLI z plików na dysku i przebieg rozmowy stronami: metadane transkryptu (katalog roboczy, wejście, pierwsze pytanie,
tytuł, czasy, przerwanie), opis do listy sesji (tytuł, cel i stan z README bez znaczników szablonu, projekt, czasy, rozmiar), README bez
komentarzy szablonu oraz czytanie transkryptu oknami w przód i wstecz z maskowaniem sekretów.

Moduł nie odnajduje sesji i niczego nie zmienia na dysku: gotowe sesje (`sesje_code_cli.Sesja`) dostaje od `sesje_code_cli`, które jest
jego jedynym użytkownikiem (odczyty `sesje-claude`, `sesja-opis`, `sesja-przebieg` i okno usunięcia sesji).
"""

from __future__ import annotations

import json
import os
import re
import stat
import threading
from collections import OrderedDict
from collections.abc import Iterator
from typing import TYPE_CHECKING, Any

from ... import sesje
from ...kontekst import bajty_tekst, iso
from ...oczyszczanie import maskuj_tekst, oczysc_tekst
from ...opisy_uslug import projekt_z_katalogu
from ...uwierzytelnianie import BladAkcji

if TYPE_CHECKING:
    from .sesje_code_cli import Sesja

WEJSCIA_APLIKACJI = {"claude-desktop": "wlasciciel-aplikacja", "cli": "wlasciciel-terminal"}
ODCZYT_KRANCA_B = 256 * 1024
MAKS_README_B = 64 * 1024
MAKS_TYTUL = 160
MAKS_CEL = 300
MAKS_STAN = 600
MAKS_WPISOW_ROZMIARU = 20000
WPISY_NA_STRONE = 60
MAKS_OKNO_B = 4 * 1024 * 1024
MAKS_OKIEN_NA_STRONE = 4
MAKS_TEKST_WPISU = 4000
MAKS_WYNIK_NARZEDZIA = 400
MAKS_OPIS_NARZEDZIA = 200
MAKS_ZDARZENIE = 200
ZAPAS_MASKOWANIA = 1024
MAKS_PAMIECI_TRANSKRYPTOW = 4000
MAKS_PYTANIA_W_PAMIECI = 4 * MAKS_TYTUL
POLA_OPISU_NARZEDZIA = ("description", "command", "file_path", "path", "pattern", "url", "query", "prompt", "skill", "polecenie", "nazwa")
NAZWY_PLIKOW_SESJI = ("sesja.json", "README.md", "transkrypt.jsonl")

_pamiec_transkryptow: OrderedDict[tuple[str, int, int], dict[str, Any]] = OrderedDict()
_blokada_pamieci = threading.Lock()


def katalog_bez_dowiazania(sciezka: str) -> bool:
    try:
        return stat.S_ISDIR(os.lstat(sciezka).st_mode)
    except OSError:
        return False


def plik_bez_dowiazania(sciezka: str) -> bool:
    try:
        return stat.S_ISREG(os.lstat(sciezka).st_mode)
    except OSError:
        return False



# --- opis sesji z plików -----------------------------------------------------------------------------------------------


def _wiersze_json(dane: bytes, od_poczatku: bool) -> Iterator[dict[str, Any]]:
    wiersze = dane.split(b"\n")
    if not od_poczatku:
        wiersze = wiersze[1:]
    for wiersz in wiersze:
        if not wiersz.strip():
            continue
        try:
            rekord = json.loads(wiersz)
        except ValueError:
            continue
        if isinstance(rekord, dict):
            yield rekord


def tekst_pytania(rekord: dict[str, Any]) -> str | None:
    """Treść pytania użytkownika z rekordu transkryptu (bez wpisów technicznych, wyników narzędzi i podagentów)."""
    if rekord.get("type") != "user" or rekord.get("isMeta") or rekord.get("isSidechain"):
        return None
    tresc = (rekord.get("message") or {}).get("content") if isinstance(rekord.get("message"), dict) else None
    if isinstance(tresc, list):
        teksty = [c["text"] for c in tresc if isinstance(c, dict) and c.get("type") == "text" and isinstance(c.get("text"), str)]
        tresc = "\n".join(teksty) if teksty else None
    if not isinstance(tresc, str) or not tresc.strip() or tresc.lstrip().startswith("<"):
        return None
    return tresc


def _czytaj_metadane(sciezka: str, rozmiar: int) -> dict[str, Any]:
    wynik: dict[str, Any] = {"cwd": None, "wejscie": None, "wersja": None, "pierwsze_pytanie": None, "tytul": None, "poczatek": None, "koniec": None, "przerwanie": None}
    with open(sciezka, "rb") as plik:
        poczatek = plik.read(ODCZYT_KRANCA_B)
        if rozmiar > 2 * ODCZYT_KRANCA_B:
            plik.seek(rozmiar - ODCZYT_KRANCA_B)
            koniec, caly = plik.read(ODCZYT_KRANCA_B), False
        else:
            koniec, caly = poczatek + plik.read(), True
    for rekord in _wiersze_json(poczatek, True):
        for pole, klucz in (("cwd", "cwd"), ("wejscie", "entrypoint"), ("wersja", "version"), ("poczatek", "timestamp")):
            if wynik[pole] is None and isinstance(rekord.get(klucz), str):
                wynik[pole] = rekord[klucz]
        if wynik["pierwsze_pytanie"] is None:
            # Pytanie służy tylko za tytuł (do `MAKS_TYTUL` znaków), a wynik zostaje w pamięci dla tysięcy transkryptów, więc długi pierwszy wpis nie jest trzymany w całości.
            pytanie = tekst_pytania(rekord)
            wynik["pierwsze_pytanie"] = pytanie[:MAKS_PYTANIA_W_PAMIECI] if pytanie else pytanie
    for rekord in _wiersze_json(koniec, caly):
        if rekord.get("type") == "custom-title" and isinstance(rekord.get("customTitle"), str) and rekord["customTitle"].strip():
            wynik["tytul"] = rekord["customTitle"]
        if isinstance(rekord.get("timestamp"), str):
            wynik["koniec"] = rekord["timestamp"]
        if rekord.get("type") == "assistant" and not rekord.get("isSidechain"):
            wynik["przerwanie"] = przerwanie_rekordu(rekord)
    return wynik


def przerwanie_rekordu(rekord: dict[str, Any]) -> dict[str, Any] | None:
    """Ostatnia odpowiedź rozmowy jako błąd interfejsu modelu: limit konta (429 albo komunikat o limicie), odrzucone uwierzytelnienie
    (401/403) albo inny błąd. Sesja z takim końcem urwała się nie z woli użytkownika i można ją wznowić albo przejąć innym kontem."""
    if not rekord.get("isApiErrorMessage"):
        return None
    status = rekord.get("apiErrorStatus") if isinstance(rekord.get("apiErrorStatus"), int) else None
    kod = rekord.get("apiErrorCode") if isinstance(rekord.get("apiErrorCode"), str) else None
    tekst = json.dumps(rekord.get("message"), ensure_ascii=False)[:2000].lower()
    if status == 429 or any(w in tekst for w in ("usage limit", "rate limit", "session limit", "weekly limit", "limit reached")):
        rodzaj = "limit"
    elif status in (401, 403):
        rodzaj = "uwierzytelnienie"
    else:
        rodzaj = "blad-api"
    return {"rodzaj": rodzaj, "status": status, "kod": oczysc_tekst(kod, 80) if kod else None,
            "czas": rekord.get("timestamp") if isinstance(rekord.get("timestamp"), str) else None}


def metadane_transkryptu(sciezka: str) -> dict[str, Any]:
    """Katalog roboczy, wejście (aplikacja, terminal), pierwsze pytanie, tytuł i czasy z początku i końca transkryptu; pamiętane do zmiany pliku."""
    try:
        st = os.stat(sciezka)
    except OSError:
        return {}
    klucz = (sciezka, st.st_mtime_ns, st.st_size)
    with _blokada_pamieci:
        if klucz in _pamiec_transkryptow:
            _pamiec_transkryptow.move_to_end(klucz)
            return _pamiec_transkryptow[klucz]
    try:
        wynik = _czytaj_metadane(sciezka, st.st_size)
    except OSError:
        return {}
    wynik["zmieniono"] = st.st_mtime
    with _blokada_pamieci:
        _pamiec_transkryptow[klucz] = wynik
        while len(_pamiec_transkryptow) > MAKS_PAMIECI_TRANSKRYPTOW:
            _pamiec_transkryptow.popitem(last=False)
    return wynik


def _rozmiar(sciezki: list[str]) -> tuple[int, bool]:
    """Suma rozmiarów plików (twarde dowiązania liczone raz) i czy policzono wszystko w limicie wpisów."""
    widziane: set[tuple[int, int]] = set()
    razem, wpisy = 0, 0

    def dolicz(st: os.stat_result) -> None:
        nonlocal razem
        if stat.S_ISREG(st.st_mode) and (st.st_dev, st.st_ino) not in widziane:
            widziane.add((st.st_dev, st.st_ino))
            razem += st.st_size

    for sciezka in sciezki:
        try:
            st = os.lstat(sciezka)
        except OSError:
            continue
        if not stat.S_ISDIR(st.st_mode):
            dolicz(st)
            continue
        for katalog, _, pliki in os.walk(sciezka, onerror=lambda _blad: None):
            for nazwa in pliki:
                wpisy += 1
                if wpisy > MAKS_WPISOW_ROZMIARU:
                    return razem, False
                try:
                    dolicz(os.lstat(os.path.join(katalog, nazwa)))
                except OSError:
                    continue
    return razem, True


def _readme(sesja: Sesja) -> str | None:
    if not sesja.katalog_sesji:
        return None
    sciezka = os.path.join(sesja.katalog_sesji, "README.md")
    if not plik_bez_dowiazania(sciezka):
        return None
    try:
        with open(sciezka, encoding="utf-8", errors="replace") as plik:
            return plik.read(MAKS_README_B)
    except OSError:
        return None


def czasy_plikow(sesja: Sesja) -> list[float]:
    sciezki = [*sesja.transkrypty]
    if sesja.katalog_sesji:
        sciezki += [sesja.katalog_sesji, *(os.path.join(sesja.katalog_sesji, n) for n in NAZWY_PLIKOW_SESJI)]
    czasy = []
    for sciezka in sciezki:
        try:
            czasy.append(os.lstat(sciezka).st_mtime)
        except OSError:
            continue
    return czasy


def _kategoria(sesja: Sesja, wejscie: str | None) -> tuple[str, str | None]:
    rodzaj = sesja.korzen.rodzaj if sesja.korzen else None
    if rodzaj == "asystent":
        return "asystent", None
    if rodzaj == "aplikacja" or (rodzaj == "proces" and projekt_z_katalogu(sesja.korzen.katalog if sesja.korzen else None)):
        return "aplikacja", sesje.miejsce_aplikacji(sesja.korzen.katalog if sesja.korzen else None)
    return WEJSCIA_APLIKACJI.get(wejscie or "", "inne"), None


def _jedna_linia(tekst: str | None, maks: int) -> str | None:
    return oczysc_tekst(tekst.replace("`", ""), maks) or None if tekst else None


def opisz(sesja: Sesja) -> dict[str, Any]:
    """Wpis listy sesji dla strony: tytuł, cel i stan z README (bez znaczników szablonu), projekt, czasy, rozmiar, ścieżki."""
    metadane = [m for m in (metadane_transkryptu(s) for s in sesja.transkrypty) if m]
    najnowsze = max(metadane, key=lambda m: m.get("zmieniono") or 0.0, default={})
    readme = _readme(sesja)
    cel_sekcji = sesje.tekst_sekcji(readme, "Cel") if readme else None
    stan_sekcji = sesje.tekst_sekcji(readme, "Stan") if readme else None
    cel = _jedna_linia(cel_sekcji.splitlines()[0] if cel_sekcji else None, MAKS_CEL)
    nazwa = sesja.dane_sesji.get("nazwa") if isinstance(sesja.dane_sesji.get("nazwa"), str) else None
    pytanie = next((m["pierwsze_pytanie"] for m in metadane if m.get("pierwsze_pytanie")), None)
    tytul, zrodlo = None, "brak"
    for kandydat, nazwa_zrodla in ((najnowsze.get("tytul"), "tytul"), (nazwa, "nazwa"), (cel, "cel"), (pytanie, "pytanie")):
        tytul = _jedna_linia(kandydat, MAKS_TYTUL)
        if tytul:
            zrodlo = nazwa_zrodla
            break
    cwd = sesja.dane_sesji.get("cwd") if isinstance(sesja.dane_sesji.get("cwd"), str) else next((m["cwd"] for m in metadane if m.get("cwd")), None)
    wejscie = next((m["wejscie"] for m in metadane if m.get("wejscie")), None)
    kategoria, miejsce = _kategoria(sesja, wejscie)
    czasy = czasy_plikow(sesja)
    utworzono = sesje._czas_sesji(sesja.dane_sesji.get("utworzono"))
    poczatki = sorted(m["poczatek"] for m in metadane if isinstance(m.get("poczatek"), str))
    rozmiar, pelny = _rozmiar(sesja.sciezki)
    stan_zapisu = sesja.dane_sesji.get("stan")
    return {
        "klucz": sesja.klucz,
        "identyfikator": sesja.identyfikator,
        "konto": sesja.konto,
        "tytul": tytul,
        "tytul_zrodlo": zrodlo,
        "cel": cel,
        "stan_opis": oczysc_tekst(" ".join(stan_sekcji.splitlines()), MAKS_STAN) if stan_sekcji else None,
        "kategoria": kategoria,
        "miejsce": miejsce,
        "wejscie": wejscie,
        "wersja": najnowsze.get("wersja"),
        "katalog_sesji": sesja.katalog_sesji,
        "katalog_projektu": cwd,
        "projekt": projekt_z_katalogu(cwd),
        "konfiguracja": sesja.korzen.katalog if sesja.korzen else None,
        "transkrypty": sesja.transkrypty,
        "katalogi_transkryptow": sesja.katalogi_transkryptow,
        "utworzono": iso(utworzono) if utworzono is not None else (poczatki[0] if poczatki else None),
        "ostatnia_aktywnosc": iso(max(czasy)) if czasy else None,
        "rozmiar_b": rozmiar,
        "rozmiar_pelny": pelny,
        "zapis_aktywnej": isinstance(stan_zapisu, str) and stan_zapisu.startswith("aktywna"),
        "przerwanie": najnowsze.get("przerwanie"),
    }


def opis_z_readme(sesja: Sesja) -> dict[str, Any]:
    """README.md katalogu sesji bez komentarzy i podpowiedzi szablonu („(cel sesji - uzupełnia agent)”), z zasłoniętymi sekretami: ścieżka,
    tekst (None, gdy sesja nie ma katalogu albo pliku) i czy plik został przycięty do `MAKS_README_B`."""
    if not sesja.katalog_sesji:
        return {"sciezka": None, "tekst": None, "przyciety": False}
    sciezka = os.path.join(sesja.katalog_sesji, "README.md")
    surowy = _readme(sesja)
    if surowy is None:
        return {"sciezka": sciezka, "tekst": None, "przyciety": False}
    wiersze = sesje.WZOR_KOMENTARZA_HTML.sub("", surowy).split("\n")
    tekst = "\n".join(w for w in wiersze if not sesje.WZOR_PODPOWIEDZI_SZABLONU.match(w.strip()))
    tekst = re.sub(r"\n{3,}", "\n\n", tekst).strip()
    return {"sciezka": sciezka, "tekst": maskuj_tekst(tekst) or None, "przyciety": len(surowy) >= MAKS_README_B}


ETYKIETY_SCIEZEK = (("katalog_sesji", "Katalog sesji"), ("transkrypty", "Transkrypt"), ("katalogi_transkryptow", "Pliki transkryptu"))


def wiersze_sciezek(opis: dict[str, Any]) -> list[tuple[str, str]]:
    """Wiersze (etykieta, ścieżka) okna potwierdzenia z opisu sesji (`opisz`): katalog sesji, transkrypty i ich katalogi."""
    wiersze = []
    for pole, etykieta in ETYKIETY_SCIEZEK:
        wartosci = opis[pole] if isinstance(opis[pole], list) else [opis[pole]]
        wiersze += [(etykieta, w) for w in wartosci if w]
    return wiersze


# --- przebieg rozmowy --------------------------------------------------------------------------------------------------


def _tekst_bloku(tresc: Any) -> str:
    if isinstance(tresc, str):
        return tresc
    if isinstance(tresc, list):
        return "\n".join(c["text"] for c in tresc if isinstance(c, dict) and isinstance(c.get("text"), str))
    return ""


def _dlugi_tekst(tekst: str, maks: int) -> tuple[str, bool]:
    # Zasłaniam przed skróceniem: sekret przecięty granicą skrótu nie pasowałby już do wzorca i jego początek byłby widoczny.
    skrocono = len(tekst) > maks
    return maskuj_tekst(tekst[:maks + ZAPAS_MASKOWANIA])[:maks].strip() + ("…" if skrocono else ""), skrocono


def _opis_wywolania(wejscie: Any) -> str:
    if isinstance(wejscie, dict):
        for pole in POLA_OPISU_NARZEDZIA:
            if isinstance(wejscie.get(pole), str) and wejscie[pole].strip():
                return oczysc_tekst(wejscie[pole], MAKS_OPIS_NARZEDZIA)
        return oczysc_tekst(", ".join(str(k) for k in wejscie), MAKS_OPIS_NARZEDZIA)
    return ""


def wpisy_rekordu(rekord: dict[str, Any]) -> list[dict[str, Any]]:
    """Wpisy przebiegu z jednego rekordu transkryptu: pytanie, odpowiedź, wywołanie narzędzia (skrótowo), wynik narzędzia, zdarzenie."""
    typ = rekord.get("type")
    wspolne = {"czas": rekord["timestamp"] if isinstance(rekord.get("timestamp"), str) and len(rekord["timestamp"]) <= 40 else None, "podagent": bool(rekord.get("isSidechain"))}
    wiadomosc = rekord.get("message") if isinstance(rekord.get("message"), dict) else {}
    tresc = wiadomosc.get("content")
    wynik: list[dict[str, Any]] = []
    if typ == "user" and not rekord.get("isMeta"):
        if isinstance(tresc, str):
            tresc = [{"type": "text", "text": tresc}]
        for blok in tresc if isinstance(tresc, list) else []:
            if not isinstance(blok, dict):
                continue
            if blok.get("type") == "text" and isinstance(blok.get("text"), str) and blok["text"].strip():
                if blok["text"].lstrip().startswith("<"):
                    wynik.append({**wspolne, "rola": "zdarzenie", "tekst": oczysc_tekst(blok["text"], MAKS_ZDARZENIE), "skrocono": len(blok["text"]) > MAKS_ZDARZENIE})
                else:
                    tekst, skrocono = _dlugi_tekst(blok["text"], MAKS_TEKST_WPISU)
                    wynik.append({**wspolne, "rola": "pytanie", "tekst": tekst, "skrocono": skrocono})
            elif blok.get("type") == "tool_result":
                surowy = _tekst_bloku(blok.get("content"))
                tekst, skrocono = _dlugi_tekst(surowy, MAKS_WYNIK_NARZEDZIA)
                wynik.append({**wspolne, "rola": "wynik", "tekst": tekst, "skrocono": skrocono, "blad": bool(blok.get("is_error"))})
            elif blok.get("type") == "image":
                wynik.append({**wspolne, "rola": "zdarzenie", "tekst": "Załączony obraz.", "skrocono": False})
    elif typ == "assistant":
        for blok in tresc if isinstance(tresc, list) else []:
            if not isinstance(blok, dict):
                continue
            if blok.get("type") == "text" and isinstance(blok.get("text"), str) and blok["text"].strip():
                tekst, skrocono = _dlugi_tekst(blok["text"], MAKS_TEKST_WPISU)
                wynik.append({**wspolne, "rola": "odpowiedz", "tekst": tekst, "skrocono": skrocono})
            elif blok.get("type") == "tool_use":
                nazwa = oczysc_tekst(str(blok.get("name") or "narzędzie"), 80)
                wynik.append({**wspolne, "rola": "narzedzie", "nazwa": nazwa, "tekst": _opis_wywolania(blok.get("input")), "skrocono": False})
    elif typ == "system" and rekord.get("subtype") == "compact_boundary":
        wynik.append({**wspolne, "rola": "zdarzenie", "tekst": "Rozmowa została streszczona, żeby zmieścić się w pamięci modelu.", "skrocono": False})
    return wynik


def _pominiety(czas: str | None = None) -> dict[str, Any]:
    return {"czas": czas, "podagent": False, "rola": "zdarzenie", "tekst": f"Pominięto bardzo duży wpis (ponad {bajty_tekst(MAKS_OKNO_B)}).", "skrocono": False}


def _strona_dalej(plik: Any, od: int, rozmiar: int) -> tuple[list[dict[str, Any]], int, int]:
    if od > 0:
        plik.seek(od - 1)
        if plik.read(1) != b"\n":
            plik.readline()
    poczatek = plik.tell()
    wpisy: list[dict[str, Any]] = []
    przeczytano = 0
    while len(wpisy) < WPISY_NA_STRONE and przeczytano < MAKS_OKNO_B and plik.tell() < rozmiar:
        wiersz = plik.readline(MAKS_OKNO_B)
        if not wiersz:
            break
        przeczytano += len(wiersz)
        if not wiersz.endswith(b"\n") and plik.tell() < rozmiar:
            while (reszta := plik.readline(MAKS_OKNO_B)) and not reszta.endswith(b"\n"):
                continue
            wpisy.append(_pominiety())
            continue
        try:
            rekord = json.loads(wiersz)
        except ValueError:
            continue
        if isinstance(rekord, dict):
            wpisy.extend(wpisy_rekordu(rekord))
    return wpisy, poczatek, plik.tell()


def _strona_wstecz(plik: Any, do: int) -> tuple[list[dict[str, Any]], int, int]:
    start = max(0, do - MAKS_OKNO_B)
    plik.seek(start)
    dane = plik.read(do - start)
    przesuniecie = start
    if start > 0:
        nowa_linia = dane.find(b"\n")
        if nowa_linia < 0:
            return [_pominiety()], start, do
        przesuniecie += nowa_linia + 1
        dane = dane[nowa_linia + 1:]
    pierwsza = przesuniecie
    wiersze: list[tuple[int, list[dict[str, Any]]]] = []
    for wiersz in dane.split(b"\n"):
        pozycja = przesuniecie
        przesuniecie += len(wiersz) + 1
        if not wiersz.strip():
            continue
        try:
            rekord = json.loads(wiersz)
        except ValueError:
            continue
        if isinstance(rekord, dict) and (wpisy := wpisy_rekordu(rekord)):
            wiersze.append((pozycja, wpisy))
    zebrane: list[dict[str, Any]] = []
    poczatek = pierwsza
    pelna = False
    for pozycja, wpisy in reversed(wiersze):
        if len(zebrane) >= WPISY_NA_STRONE:
            pelna = True
            break
        zebrane[:0] = wpisy
        poczatek = pozycja
    # Przed pierwszym pokazanym wpisem okna zaczynającego się od początku pliku są tylko rekordy techniczne: strona sięga początku.
    return zebrane, 0 if start == 0 and not pelna else poczatek, do


def transkrypt_do_czytania(sesja: Sesja, numer: Any) -> str:
    kandydaci = sorted(sesja.transkrypty, key=lambda s: os.path.getmtime(s) if os.path.exists(s) else 0.0, reverse=True)
    if not kandydaci and sesja.katalog_sesji and plik_bez_dowiazania(os.path.join(sesja.katalog_sesji, "transkrypt.jsonl")):
        kandydaci = [os.path.join(sesja.katalog_sesji, "transkrypt.jsonl")]
    if not kandydaci:
        raise BladAkcji("nie-ma", "Ta sesja nie ma zapisanego przebiegu rozmowy.")
    if isinstance(numer, bool) or not isinstance(numer, int) or not 0 <= numer < len(kandydaci):
        raise BladAkcji("zle-zadanie", "Niepoprawny numer transkryptu.")
    return kandydaci[numer]


def strona_przebiegu(sciezka: str, od: int | None, kierunek: str) -> dict[str, Any]:
    """Strona wpisów transkryptu `sciezka`: od pozycji `od` dalej albo wstecz (bez `od` wstecz: najnowsze wpisy). Fragment bez wpisów do pokazania
    (same rekordy techniczne) nie kończy strony: czytane są kolejne okna, najwyżej `MAKS_OKIEN_NA_STRONE`."""
    if not plik_bez_dowiazania(sciezka):
        raise BladAkcji("cel-zmienil-sie", "Transkryptu tej sesji już nie ma. Odśwież listę sesji.")
    try:
        with open(sciezka, "rb") as plik:
            rozmiar = os.fstat(plik.fileno()).st_size
            pozycja = min(od if od is not None else (rozmiar if kierunek == "wstecz" else 0), rozmiar)
            granica: int | None = None
            for _ in range(MAKS_OKIEN_NA_STRONE):
                if kierunek == "wstecz":
                    wpisy, poczatek, koniec = _strona_wstecz(plik, pozycja)
                    granica = koniec if granica is None else granica
                    if wpisy or poczatek == 0:
                        break
                    pozycja = poczatek
                else:
                    wpisy, poczatek, koniec = _strona_dalej(plik, pozycja, rozmiar)
                    granica = poczatek if granica is None else granica
                    if wpisy or koniec >= rozmiar:
                        break
                    pozycja = koniec
            if kierunek == "wstecz":
                koniec = granica if granica is not None else koniec
            else:
                poczatek = granica if granica is not None else poczatek
    except OSError as blad:
        raise BladAkcji("blad-wykonania", "Nie udało się odczytać transkryptu sesji.") from blad
    return {"sciezka": sciezka, "rozmiar_b": rozmiar, "wpisy": wpisy, "poczatek": poczatek, "koniec": koniec, "jest_wczesniej": poczatek > 0, "jest_dalej": koniec < rozmiar}
