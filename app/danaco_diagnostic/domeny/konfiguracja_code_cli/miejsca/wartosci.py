"""Sprawdzanie wartości wobec katalogu opcji: pola pliku miejsca (typ, lista wyboru, granice, wpisy terytorium) i pozycje Code CLI (typ pozycji,
hooki, listy skilli, wartości zakazane w katalogu, wartość startowa).

Moduł jest czysty (nie czyta ani nie zapisuje plików) i leży poniżej `zmiany` (nakładanie wartości na pliki miejsca) w kolejności zależności:
`katalog` → `wartosci` → `zmiany`. Dzięki temu katalog nie importuje zmian, a obie strony korzystają z tych samych reguł. Odmowa to `BladAkcji`
z opisem po polsku: `zle-zadanie` dla wartości niezgodnej z opisem pozycji, `cel-niedozwolony` dla wartości zakazanej albo polecenia spoza dozwolonych programów.
"""

import ipaddress
import json
import posixpath
import re
from typing import Any

from .katalog import ADRESY_SYMBOLICZNE, MAKS_DLUGOSCI_WPISU, MAKS_WPISOW, SCIEZKA_CALEGO_PLIKU, TYP_ADRESY, TYP_SCIEZKI
from .rejestr import SERWERY_MIEJSC
from ....uwierzytelnianie import BladAkcji


def zle_zadanie(opis: str) -> BladAkcji:
    return BladAkcji("zle-zadanie", opis)


def cel_niedozwolony(opis: str) -> BladAkcji:
    return BladAkcji("cel-niedozwolony", opis)


# ---------------------------------------------------------------- pola pliku miejsca

def _wartosci_opcji(opis: dict[str, Any]) -> list[str]:
    return [o["wartosc"] for o in opis.get("opcje", [])]


def powod_zlej_sciezki(sciezka: str) -> str | None:
    """Powód, dla którego wpis nie jest ścieżką terytorium, albo `None`: pełna (zaczyna się od „/”), bez „..” i spacji, bez powtórzonych ukośników, bez „.”,
    bez końcowego „/” i nie sam korzeń; te same reguły co `_sciezka_poprawna` walidatora składania."""
    if not sciezka.startswith("/"):
        return "Ścieżka musi być pełna, czyli zaczynać się od „/”."
    if ".." in sciezka.split("/"):
        return "Ścieżka nie może zawierać „..”."
    if re.search(r"[\s\x00-\x1f]", sciezka):
        return "Ścieżka nie może zawierać spacji ani znaków sterujących."
    if sciezka == "/":
        return "Sam katalog główny „/” nie jest dozwolony; wskaż konkretny katalog."
    if posixpath.normpath(sciezka) != sciezka:
        return "Ścieżka musi być zapisana w postaci prostej: bez „//”, bez „/./” i bez „/” na końcu."
    return None


def powod_zlego_adresu(adres: str) -> str | None:
    """Powód, dla którego wpis nie jest adresem sieciowym terytorium, albo `None`: adres IP, sieć CIDR albo nazwa symboliczna."""
    if adres in ADRESY_SYMBOLICZNE:
        return None
    try:
        ipaddress.ip_network(adres, strict=False)
    except ValueError:
        return f"To nie jest adres IP, sieć w zapisie CIDR ani jedna z nazw: {', '.join(ADRESY_SYMBOLICZNE)}."
    return None


def sprawdz_wpisy(opis: dict[str, Any], wartosc: Any) -> list[str]:
    """Lista wpisów terytorium (ścieżki albo adresy) po sprawdzeniu: tekst bez białych znaków na brzegach, poprawna postać wpisu, bez powtórzeń."""
    etykieta = opis["etykieta"]
    if not isinstance(wartosc, list) or not all(isinstance(w, str) for w in wartosc):
        raise zle_zadanie(f"Pole „{etykieta}” musi być listą wpisów tekstowych.")
    if len(wartosc) > MAKS_WPISOW:
        raise zle_zadanie(f"Pole „{etykieta}” może mieć najwyżej {MAKS_WPISOW} wpisów.")
    sprawdzenie = powod_zlej_sciezki if opis["typ"] == TYP_SCIEZKI else powod_zlego_adresu
    wynik: list[str] = []
    for surowy in wartosc:
        wpis = surowy.strip()
        if not wpis:
            raise zle_zadanie(f"Pole „{etykieta}”: wpis nie może być pusty.")
        if len(wpis) > MAKS_DLUGOSCI_WPISU:
            raise zle_zadanie(f"Pole „{etykieta}”: wpis może mieć najwyżej {MAKS_DLUGOSCI_WPISU} znaków.")
        powod = sprawdzenie(wpis)
        if powod:
            raise zle_zadanie(f"Pole „{etykieta}”, wpis „{wpis[:120]}”: {powod}")
        if wpis in wynik:
            raise zle_zadanie(f"Pole „{etykieta}”: wpis „{wpis[:120]}” jest na liście dwa razy.")
        wynik.append(wpis)
    return wynik


def sprawdz_wartosc(opis: dict[str, Any], wartosc: Any) -> Any:
    """Wartość pola zgodna z jego opisem (typ, lista wyboru, granice) albo `BladAkcji` z opisem po polsku."""
    pole, etykieta = opis["pole"], opis["etykieta"]
    if wartosc is None:
        if opis.get("pusty_dozwolony") or (opis["typ"] == "tekst" and pole != "nazwa"):
            return None
        raise zle_zadanie(f"Pole „{etykieta}” nie może być puste.")
    if opis["typ"] == "tekst":
        if not isinstance(wartosc, str):
            raise zle_zadanie(f"Pole „{etykieta}” musi być tekstem.")
        tekst = wartosc.replace("\r\n", "\n").strip() if opis.get("wielowierszowy") else " ".join(wartosc.split())
        if len(tekst) > opis.get("maks", 200):
            raise zle_zadanie(f"Pole „{etykieta}” może mieć najwyżej {opis.get('maks', 200)} znaków.")
        if not tekst and pole == "nazwa":
            raise zle_zadanie(f"Pole „{etykieta}” nie może być puste.")
        return tekst or None
    if opis["typ"] == "logiczny":
        if not isinstance(wartosc, bool):
            raise zle_zadanie(f"Pole „{etykieta}” przyjmuje wartość tak albo nie.")
        return wartosc
    if opis["typ"] == "liczba":
        if isinstance(wartosc, bool) or not isinstance(wartosc, int) or not opis["min"] <= wartosc <= opis["max"]:
            raise zle_zadanie(f"Pole „{etykieta}” musi być liczbą całkowitą od {opis['min']} do {opis['max']}.")
        return wartosc
    if opis["typ"] in (TYP_SCIEZKI, TYP_ADRESY):
        return sprawdz_wpisy(opis, wartosc)
    dozwolone = _wartosci_opcji(opis)
    if opis["typ"] == "wybor":
        if not isinstance(wartosc, str) or wartosc not in dozwolone:
            raise zle_zadanie(f"Pole „{etykieta}”: wybierz jedną z wartości z listy.")
        return wartosc
    if opis["typ"] == "wielokrotny":
        if not isinstance(wartosc, list) or not all(isinstance(w, str) for w in wartosc):
            raise zle_zadanie(f"Pole „{etykieta}” musi być listą wartości z katalogu.")
        if len(set(wartosc)) != len(wartosc):
            raise zle_zadanie(f"Pole „{etykieta}”: wartości nie mogą się powtarzać.")
        obce = [w for w in wartosc if w not in dozwolone]
        if obce:
            raise zle_zadanie(f"Pole „{etykieta}”: wartości spoza katalogu opcji: {', '.join(obce[:5])}.")
        if opis.get("wymagane") and not wartosc:
            raise zle_zadanie(f"Pole „{etykieta}” nie może być puste.")
        return wartosc if opis.get("kolejnosc") else sorted(wartosc, key=dozwolone.index)
    raise zle_zadanie(f"Pole „{etykieta}” ma nieobsługiwany typ.")


# ---------------------------------------------------------------- pozycje Code CLI (`code-cli:<id>`)

MAKS_TEKSTU_CODE_CLI = 20_000
MAKS_LIMITU_HOOKA_S = 3600
KATALOG_POLECEN_HOOKOW = "/usr/local/sbin/"
KLUCZE_HOOKA = ("matcher", "polecenie", "limit_s")
# Polecenie hooka: program z /usr/local/sbin albo z repozytorium danaco-server-config w korzeniu jednego z serwerów miejsc (jak w walidatorze składania,
# `HOOKI_KATALOGI`); nazwy serwerów pochodzą z rejestru miejsc, nie z własnej listy.
KORZENIE_SERWEROW_W_SCIEZCE = "|".join(re.escape(serwer) for serwer in SERWERY_MIEJSC)
PROGRAM_HOOKA = re.compile(r"^(?:/usr/local/sbin/[A-Za-z0-9][A-Za-z0-9._-]*|/(?:" + KORZENIE_SERWEROW_W_SCIEZCE + r")/danaco-config/danaco-server-config/(?:[A-Za-z0-9][A-Za-z0-9._-]*/)*[A-Za-z0-9][A-Za-z0-9._-]*)$")
ARGUMENT_HOOKA = re.compile(r"^[A-Za-z0-9._:=,/@+%-]+$")
POCZATKI_JSON = ("{", "[", '"')
MAKS_GLEBOKOSCI_JSON = 32


def _json_z_tekstu(etykieta: str, tekst: str) -> Any:
    """Tekst pozycji typu `json`: poprawny JSON daje wartość, tekst niewyglądający na JSON zostaje napisem, uszkodzony JSON jest błędem."""
    try:
        return json.loads(tekst)
    except RecursionError:
        raise zle_zadanie(f"Pozycja „{etykieta}”: wpisana wartość ma zbyt wiele poziomów zagnieżdżenia.") from None
    except ValueError as blad:
        if tekst.strip().startswith(POCZATKI_JSON):
            raise zle_zadanie(f"Pozycja „{etykieta}”: wpisana wartość ma błąd składni i nie da się jej odczytać ({blad}).") from None
        return tekst


def _glebokosc_json(dane: Any) -> int:
    """Głębokość zagnieżdżenia obiektów i list wartości (bez rekurencji, więc nie przepełnia stosu); wartość prosta ma głębokość 0."""
    najwieksza, stos = 0, [(dane, 0)]
    while stos:
        biezacy, poziom = stos.pop()
        if isinstance(biezacy, (dict, list)):
            poziom += 1
            najwieksza = max(najwieksza, poziom)
            if poziom > MAKS_GLEBOKOSCI_JSON:
                return poziom
            stos.extend((w, poziom) for w in (biezacy.values() if isinstance(biezacy, dict) else biezacy))
    return najwieksza


def _jest_hookiem(opis: dict[str, Any]) -> bool:
    return opis["plik"] == "hooki.json" and opis["sciezka"].startswith("dodatkowe.")


def sprawdz_hooki(zdarzenie: str, lista: Any) -> list[dict[str, Any]]:
    """Lista hooków zdarzenia `[{matcher, polecenie, limit_s}]` po sprawdzeniu; polecenie wyłącznie programem z /usr/local/sbin/ z prostymi argumentami."""
    if not isinstance(lista, list):
        raise zle_zadanie(f"Reakcje na zdarzenie „{zdarzenie}” muszą być listą; każda ma pola: matcher (kiedy), polecenie i limit_s (limit czasu w sekundach).")
    wynik = []
    for numer, wpis in enumerate(lista, 1):
        if not isinstance(wpis, dict) or set(wpis) - set(KLUCZE_HOOKA):
            raise zle_zadanie(f"Reakcja {numer} na zdarzenie „{zdarzenie}” może mieć tylko pola: {', '.join(KLUCZE_HOOKA)}.")
        matcher, polecenie, limit = wpis.get("matcher", ""), wpis.get("polecenie"), wpis.get("limit_s")
        if not isinstance(matcher, str) or len(matcher) > 500:
            raise zle_zadanie(f"Reakcja {numer} na zdarzenie „{zdarzenie}”: warunek dopasowania (`matcher`, kiedy reakcja ma się uruchomić) to tekst do 500 znaków.")
        czesci = polecenie.split() if isinstance(polecenie, str) else []
        if not czesci or not PROGRAM_HOOKA.match(czesci[0]) or ".." in polecenie or not all(ARGUMENT_HOOKA.match(a) for a in czesci[1:]):
            raise cel_niedozwolony(
                f"Reakcja {numer} na zdarzenie „{zdarzenie}”: polecenie musi uruchamiać program z katalogu {KATALOG_POLECEN_HOOKOW} "
                "albo z katalogu danaco-server-config w repozytorium konfiguracji; argumenty bez znaków specjalnych powłoki."
            )
        normalny: dict[str, Any] = {"matcher": matcher, "polecenie": " ".join(czesci)}
        if limit is not None:
            if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAKS_LIMITU_HOOKA_S:
                raise zle_zadanie(f"Reakcja {numer} na zdarzenie „{zdarzenie}”: limit czasu (limit_s) to liczba całkowita sekund od 1 do {MAKS_LIMITU_HOOKA_S}.")
            normalny["limit_s"] = limit
        wynik.append(normalny)
    return wynik


def sprawdz_liste_skilli(opis: dict[str, Any], lista: Any) -> list[str]:
    """Pozycja `skille` albo `polecenia`: lista różnych nazw z katalogu skilli (`opcje` pozycji), w kolejności podanej przez właściciela."""
    etykieta = opis["etykieta"]
    if not isinstance(lista, list) or not all(isinstance(n, str) for n in lista):
        raise zle_zadanie(f"Pozycja „{etykieta}” musi być listą nazw wybranych z katalogu skilli.")
    if len(set(lista)) != len(lista):
        raise zle_zadanie(f"Pozycja „{etykieta}”: nazwy nie mogą się powtarzać.")
    znane = {o["wartosc"] for o in opis.get("opcje", [])}
    obce = [n for n in lista if n not in znane]
    if obce:
        raise zle_zadanie(f"Pozycja „{etykieta}”: nazwy spoza katalogu skilli: {', '.join(obce[:5])}.")
    return list(lista)


def _liczba(opis: dict[str, Any], wartosc: Any) -> int | float:
    etykieta = opis["etykieta"]
    if isinstance(wartosc, str):
        for zamiana in (int, float):
            try:
                wartosc = zamiana(wartosc.strip())
                break
            except ValueError:
                continue
    if isinstance(wartosc, bool) or not isinstance(wartosc, (int, float)) or wartosc != wartosc:
        raise zle_zadanie(f"Pozycja „{etykieta}” musi być liczbą.")
    if isinstance(wartosc, float) and wartosc.is_integer():
        wartosc = int(wartosc)
    if ("min" in opis and wartosc < opis["min"]) or ("max" in opis and wartosc > opis["max"]):
        raise zle_zadanie(f"Pozycja „{etykieta}” musi być liczbą od {opis.get('min', '-∞')} do {opis.get('max', '∞')}.")
    return wartosc


def sprawdz_wartosc_code_cli(opis: dict[str, Any], wartosc: Any) -> Any:
    """Wartość pozycji Code CLI zgodna z jej typem (`logiczny|wybor|liczba|tekst|json`) w postaci kontrolki; `None` = usunięcie klucza.

    Typ `json` przyjmuje wartość albo jej tekst JSON (tekst niewyglądający na JSON zostaje napisem); pozycje hooków są listą hooków."""
    etykieta, typ = opis["etykieta"], opis["typ"]
    if wartosc is None:
        return None
    if typ == "logiczny":
        if not isinstance(wartosc, bool):
            raise zle_zadanie(f"Pozycja „{etykieta}” przyjmuje wartość tak albo nie.")
        return wartosc
    if typ == "liczba":
        return _liczba(opis, wartosc)
    if typ == "wybor":
        tekst = ("true" if wartosc else "false") if isinstance(wartosc, bool) else str(wartosc) if isinstance(wartosc, (int, float)) else wartosc
        if not isinstance(tekst, str) or tekst not in [o["wartosc"] for o in opis.get("opcje", [])]:
            raise zle_zadanie(f"Pozycja „{etykieta}”: wybierz jedną z wartości z listy.")
        return tekst
    if typ == "tekst":
        if not isinstance(wartosc, str):
            raise zle_zadanie(f"Pozycja „{etykieta}” musi być tekstem.")
        tekst = wartosc.replace("\r\n", "\n")
        if "\0" in tekst or len(tekst) > MAKS_TEKSTU_CODE_CLI:
            raise zle_zadanie(f"Pozycja „{etykieta}” może mieć najwyżej {MAKS_TEKSTU_CODE_CLI} znaków bez znaku pustego.")
        return tekst
    if typ == "json":
        dane = _json_z_tekstu(etykieta, wartosc) if isinstance(wartosc, str) else wartosc
        if _glebokosc_json(dane) > MAKS_GLEBOKOSCI_JSON:
            raise zle_zadanie(f"Pozycja „{etykieta}”: JSON jest zagnieżdżony głębiej niż {MAKS_GLEBOKOSCI_JSON} poziomów.")
        try:
            if len(json.dumps(dane, ensure_ascii=False)) > MAKS_TEKSTU_CODE_CLI * 5:
                raise zle_zadanie(f"Pozycja „{etykieta}” jest za duża.")
        except (TypeError, ValueError):
            raise zle_zadanie(f"Pozycja „{etykieta}” nie jest wartością JSON.") from None
        if _jest_hookiem(opis):
            return sprawdz_hooki(opis["nazwa"], dane)
        if opis.get("lista_wyboru"):
            return sprawdz_liste_skilli(opis, dane)
        if opis["sciezka"] == SCIEZKA_CALEGO_PLIKU and not isinstance(dane, dict):
            raise zle_zadanie(f"Pozycja „{etykieta}” (cały plik {opis['plik']}) musi być obiektem JSON.")
        return dane
    raise zle_zadanie(f"Pozycja „{etykieta}” ma nieobsługiwany typ.")


def sprawdz_zakazane_wartosci(opis: dict[str, Any], wartosc: Any) -> None:
    """Odmowa (`cel-niedozwolony`) dla wartości zakazanej w katalogu: równej `rowna` albo JSON z kluczem `wzorzec_json_klucz` na wierzchu."""
    if wartosc is None:
        return
    for zakaz in opis.get("zakazane_wartosci") or []:
        opis_zakazu = zakaz.get("opis") or "wartość zakazana w katalogu Code CLI"
        if "rowna" in zakaz and str(wartosc if not isinstance(wartosc, bool) else int(wartosc)).strip() == str(zakaz["rowna"]):
            raise cel_niedozwolony(f"Pozycja „{opis['etykieta']}”: wartość {zakaz['rowna']} jest zakazana. {opis_zakazu}")
        if "wzorzec_json_klucz" in zakaz:
            dane = wartosc
            if isinstance(wartosc, str):
                try:
                    dane = json.loads(wartosc)
                except RecursionError:
                    # Code CLI czyta głębsze zagnieżdżenie bez trudu, więc tekstu, którego nie da się sprawdzić, nie przepuszcza się.
                    raise cel_niedozwolony(f"Pozycja „{opis['etykieta']}”: JSON jest zagnieżdżony zbyt głęboko, żeby go sprawdzić pod kątem zakazanych kluczy.") from None
                except ValueError:
                    dane = None
            if isinstance(dane, dict) and zakaz["wzorzec_json_klucz"].lower() in {str(k).lower() for k in dane}:
                raise cel_niedozwolony(f"Pozycja „{opis['etykieta']}”: klucz „{zakaz['wzorzec_json_klucz']}” jest zakazany. {opis_zakazu}")


def wartosc_startowa(opis: dict[str, Any], surowa: Any) -> tuple[Any, str | None]:
    """Wartość startowa z katalogu w postaci kontrolki, sprawdzona jak zmiana; niepasująca daje `(None, uwaga)`."""
    if surowa is None:
        return None, None
    wartosc = surowa
    if opis["typ"] == "logiczny" and isinstance(surowa, str):
        wartosc = {"1": True, "true": True, "tak": True, "0": False, "false": False, "nie": False}.get(surowa.strip().lower(), surowa)
    try:
        wartosc = sprawdz_wartosc_code_cli(opis, wartosc)
        sprawdz_zakazane_wartosci(opis, wartosc)
    except BladAkcji as blad:
        tekst = surowa if isinstance(surowa, str) else json.dumps(surowa, ensure_ascii=False)
        return None, f"Wartość startowa z katalogu („{tekst[:120]}”) nie pasuje do pozycji: {blad.komunikat}"
    return wartosc, None
