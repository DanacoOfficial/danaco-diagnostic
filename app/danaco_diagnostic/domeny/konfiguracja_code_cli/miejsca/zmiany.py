"""Zmiany pól i treści miejsca: sprawdzenie wartości wobec katalogu opcji, nałożenie na plik miejsca i zapis plików w formacie repozytorium.

Moduł jest czysty (nie czyta ani nie zapisuje plików): dostaje pola miejsca, katalog z `config_katalog.zbuduj` i żądane zmiany,
a zwraca nowe pola z listą różnic. Ostateczną kontrolę poprawności wykonuje `danaco-code-cli render` na kandydacie (`config_nakladka`).
Pozycje Code CLI (`code-cli:<id>`) zmienia `zastosuj_code_cli` na obrazie dziewięciu plików miejsca (`pliki`), według katalogu Code CLI; pozycja z poziomem polityki jest w pliku podstawowym albo w `polityka.json`.
"""

import copy
import ipaddress
import json
import posixpath
import re
from typing import Any

from .config_katalog import (
    ADRESY_SYMBOLICZNE, MAKS_DLUGOSCI_WPISU, MAKS_WPISOW, TYP_ADRESY, TYP_SCIEZKI,
    MAKS_SEKCJI_ZNAKOW, OPISY_SEKCJI, PLIK_POLITYKI, PLIKI_MIEJSCA, POWOD_DAWNEGO_UKLADU, POZIOM_MIEJSCA, POZIOM_OBU, POZIOM_POLITYKI, PRZEDROSTEK_CODE_CLI,
    RODZAJE_ZMIENNYCH,
    SCIEZKA_CALEGO_PLIKU, SEKCJE_TRESCI, UKLAD_NOWY,
    czesci_sciezki, czesci_sciezki_polityki, poziom_pola_code_cli, sciezka_polityki_pozycji, wartosc_pola_code_cli, wartosc_podstawowa_code_cli,
    wartosc_polityki_code_cli,
)
from .config_rejestr import SERWERY_MIEJSC
from .uwierzytelnianie import BladAkcji

NAZWA_PLIKU_MIEJSCA = "profile.json"


def _zle(opis: str) -> BladAkcji:
    return BladAkcji("zle-zadanie", opis)


def pobierz(pola: dict[str, Any], sciezka: str) -> Any:
    biezacy: Any = pola
    for czesc in sciezka.split("."):
        if not isinstance(biezacy, dict) or czesc not in biezacy:
            return None
        biezacy = biezacy[czesc]
    return biezacy


def _ustaw(pola: dict[str, Any], sciezka: str, wartosc: Any) -> None:
    czesci = sciezka.split(".")
    biezacy = pola
    for czesc in czesci[:-1]:
        if not isinstance(biezacy.get(czesc), dict):
            biezacy[czesc] = {}
        biezacy = biezacy[czesc]
    biezacy[czesci[-1]] = wartosc


def _usun(pola: dict[str, Any], sciezka: str) -> None:
    czesci = sciezka.split(".")
    biezacy: Any = pola
    for czesc in czesci[:-1]:
        biezacy = biezacy.get(czesc) if isinstance(biezacy, dict) else None
    if isinstance(biezacy, dict):
        biezacy.pop(czesci[-1], None)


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
        raise _zle(f"Pole „{etykieta}” musi być listą wpisów tekstowych.")
    if len(wartosc) > MAKS_WPISOW:
        raise _zle(f"Pole „{etykieta}” może mieć najwyżej {MAKS_WPISOW} wpisów.")
    sprawdzenie = powod_zlej_sciezki if opis["typ"] == TYP_SCIEZKI else powod_zlego_adresu
    wynik: list[str] = []
    for surowy in wartosc:
        wpis = surowy.strip()
        if not wpis:
            raise _zle(f"Pole „{etykieta}”: wpis nie może być pusty.")
        if len(wpis) > MAKS_DLUGOSCI_WPISU:
            raise _zle(f"Pole „{etykieta}”: wpis może mieć najwyżej {MAKS_DLUGOSCI_WPISU} znaków.")
        powod = sprawdzenie(wpis)
        if powod:
            raise _zle(f"Pole „{etykieta}”, wpis „{wpis[:120]}”: {powod}")
        if wpis in wynik:
            raise _zle(f"Pole „{etykieta}”: wpis „{wpis[:120]}” jest na liście dwa razy.")
        wynik.append(wpis)
    return wynik


def sprawdz_wartosc(opis: dict[str, Any], wartosc: Any) -> Any:
    """Wartość pola zgodna z jego opisem (typ, lista wyboru, granice) albo `BladAkcji` z opisem po polsku."""
    pole, etykieta = opis["pole"], opis["etykieta"]
    if wartosc is None:
        if opis.get("pusty_dozwolony") or (opis["typ"] == "tekst" and pole != "nazwa"):
            return None
        raise _zle(f"Pole „{etykieta}” nie może być puste.")
    if opis["typ"] == "tekst":
        if not isinstance(wartosc, str):
            raise _zle(f"Pole „{etykieta}” musi być tekstem.")
        tekst = wartosc.replace("\r\n", "\n").strip() if opis.get("wielowierszowy") else " ".join(wartosc.split())
        if len(tekst) > opis.get("maks", 200):
            raise _zle(f"Pole „{etykieta}” może mieć najwyżej {opis.get('maks', 200)} znaków.")
        if not tekst and pole == "nazwa":
            raise _zle(f"Pole „{etykieta}” nie może być puste.")
        return tekst or None
    if opis["typ"] == "logiczny":
        if not isinstance(wartosc, bool):
            raise _zle(f"Pole „{etykieta}” przyjmuje wartość tak albo nie.")
        return wartosc
    if opis["typ"] == "liczba":
        if isinstance(wartosc, bool) or not isinstance(wartosc, int) or not opis["min"] <= wartosc <= opis["max"]:
            raise _zle(f"Pole „{etykieta}” musi być liczbą całkowitą od {opis['min']} do {opis['max']}.")
        return wartosc
    if opis["typ"] in (TYP_SCIEZKI, TYP_ADRESY):
        return sprawdz_wpisy(opis, wartosc)
    dozwolone = _wartosci_opcji(opis)
    if opis["typ"] == "wybor":
        if not isinstance(wartosc, str) or wartosc not in dozwolone:
            raise _zle(f"Pole „{etykieta}”: wybierz jedną z wartości z listy.")
        return wartosc
    if opis["typ"] == "wielokrotny":
        if not isinstance(wartosc, list) or not all(isinstance(w, str) for w in wartosc):
            raise _zle(f"Pole „{etykieta}” musi być listą wartości z katalogu.")
        if len(set(wartosc)) != len(wartosc):
            raise _zle(f"Pole „{etykieta}”: wartości nie mogą się powtarzać.")
        obce = [w for w in wartosc if w not in dozwolone]
        if obce:
            raise _zle(f"Pole „{etykieta}”: wartości spoza katalogu opcji: {', '.join(obce[:5])}.")
        if opis.get("wymagane") and not wartosc:
            raise _zle(f"Pole „{etykieta}” nie może być puste.")
        return wartosc if opis.get("kolejnosc") else sorted(wartosc, key=dozwolone.index)
    raise _zle(f"Pole „{etykieta}” ma nieobsługiwany typ.")


def zastosuj_pola(pola: dict[str, Any], zmiany: Any, opisy_pol: list[dict[str, Any]], modele: list[dict[str, Any]], uklad: str | None = None) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Nowe pola miejsca i lista różnic `{pole, etykieta, bylo, jest}`; zmiana pola nieedytowalnego albo spoza opisu jest odrzucana w całości.

    `uklad` (`nowy` albo `dawny`) zawęża pola do tych, które dotyczą miejsca w tym układzie (opis pola ma `uklady`); pole innego układu jest odrzucane
    z opisem po polsku. Bez `uklad` układ wynika z pól miejsca: `rodzaj` (dawny układ) albo `uruchomienie` bez `rodzaju` (nowy); gdy nie wynika, obowiązują
    wszystkie pola opisu."""
    if not isinstance(zmiany, dict):
        raise _zle("Zmiany pól muszą być zapisane jako lista „pole: wartość”.")
    if uklad is None and isinstance(pola, dict):
        uklad = "dawny" if "rodzaj" in pola else "nowy" if "uruchomienie" in pola else None
    opisy = {o["pole"]: o for o in opisy_pol}
    nowe = copy.deepcopy(pola)
    roznice: list[dict[str, Any]] = []
    for sciezka, surowa in zmiany.items():
        opis = opisy.get(sciezka)
        if opis is None:
            raise _zle(f"Pola „{sciezka}” nie ma w tym miejscu.")
        if uklad is not None and uklad not in opis.get("uklady", ("nowy", "dawny")):
            raise _odmowa(f"Pole „{opis['etykieta']}” nie dotyczy miejsca w tym układzie. Tę wartość ustawia się inaczej: poszukaj jej w sekcji Code CLI tego miejsca.")
        if not opis["edytowalne"]:
            raise odmowa_nieedytowalnego(opis)
        wartosc = sprawdz_wartosc(opis, surowa)
        bylo = pobierz(nowe, sciezka)
        if bylo == wartosc or (bylo is None and wartosc == [] and opis["typ"] in (TYP_SCIEZKI, TYP_ADRESY)):
            continue
        if wartosc is None:
            _usun(nowe, sciezka)
        else:
            _ustaw(nowe, sciezka, wartosc)
        roznice.append({"pole": sciezka, "etykieta": opis["etykieta"], "bylo": bylo, "jest": wartosc})
    terytorium = nowe.get("terytorium")
    if roznice and isinstance(terytorium, dict) and terytorium.get("zakres") == "serwer":
        # Walidator składania odrzuca przy zakresie „serwer” także samo pole `siec` (nawet puste), więc po opróżnieniu listy pole znika.
        if terytorium.get("siec") == []:
            del terytorium["siec"]
        # Walidator składania odrzuca wpisy terytorium przy zakresie „serwer”; tu ta sama odmowa pada przed podglądem.
        niepuste = [o["etykieta"] for o in opisy_pol if o["typ"] in (TYP_SCIEZKI, TYP_ADRESY) and pobierz(nowe, o["pole"])]
        if niepuste:
            raise _zle(f"Zakres terytorium „serwer” nie ma własnych wpisów: opróżnij pola ({', '.join(niepuste)}) albo wybierz zakres „projekt”.")
    if uklad == "nowy" and nowe.get("wysilek") and not nowe.get("model"):
        raise _zle("Wysiłek wymaga wybranego modelu: miejsce bez modelu dostaje model i wysiłek od aplikacji. Wybierz model albo wyczyść wysiłek.")
    model = next((m for m in modele if m["wartosc"] == nowe.get("model")), None)
    if model is not None and nowe.get("wysilek") and nowe["wysilek"] not in model["wysilki"]:
        raise _zle(f"Wysiłek „{nowe['wysilek']}” nie jest dostępny dla modelu {nowe['model']}.")
    return nowe, roznice


ZMIENNA_PODAGENTOW = "CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS"


def uzgodnij_pliki_z_polami(pliki: dict[str, dict[str, Any]], roznice_pol: list[dict[str, Any]]) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """Pliki miejsca w nowym układzie po zmianie pól formularza i różnice dodatkowych zmian, które składanie wymaga wprowadzić razem z polem.

    Składanie odrzuca (1) zmienną `CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS` w `zmienne.json` o wartości innej niż `limity.podagenci_rownolegle` oraz
    (2) `usun_z_aplikacji` w `flagi.json` w miejscu z polem `model` (takie miejsce uruchamia Code CLI samo, bez flag od aplikacji). Bez uzgodnienia
    pole „Podagenci równolegle” przyjmowało tylko wartość już wpisaną w zmiennej, a pole „Model” nie dawało się ustawić w miejscu z flagami od aplikacji."""
    nowe = copy.deepcopy(pliki)
    dodatkowe: list[dict[str, Any]] = []
    zmienione = {r["pole"]: r["jest"] for r in roznice_pol}
    podagenci = zmienione.get("limity.podagenci_rownolegle")
    ustaw = nowe.get("zmienne.json", {}).get("ustaw")
    if podagenci is not None and isinstance(ustaw, dict) and ZMIENNA_PODAGENTOW in ustaw and ustaw[ZMIENNA_PODAGENTOW] != str(podagenci):
        dodatkowe.append({"pole": f"zmienne.json:ustaw.{ZMIENNA_PODAGENTOW}", "etykieta": f"Zmienna {ZMIENNA_PODAGENTOW} (zmieniana razem z polem „Podagenci równolegle”)",
                          "bylo": ustaw[ZMIENNA_PODAGENTOW], "jest": str(podagenci)})
        ustaw[ZMIENNA_PODAGENTOW] = str(podagenci)
    flagi = nowe.get("flagi.json", {})
    if zmienione.get("model") and isinstance(flagi.get("usun_z_aplikacji"), dict) and flagi["usun_z_aplikacji"]:
        dodatkowe.append({"pole": "flagi.json:usun_z_aplikacji", "etykieta": "Flagi usuwane z wywołania aplikacji (miejsce z modelem uruchamia Code CLI samo)",
                          "bylo": flagi["usun_z_aplikacji"], "jest": {}})
        del flagi["usun_z_aplikacji"]
    return nowe, dodatkowe


def odmowa_nieedytowalnego(opis: dict[str, Any]) -> BladAkcji:
    return BladAkcji("cel-niedozwolony", f"Pole „{opis['etykieta']}” nie jest teraz edytowalne: {opis['powod']}")


def serializuj_miejsce(pola: dict[str, Any]) -> str:
    """Plik miejsca w układzie repozytorium: każde pole najwyższego poziomu w osobnym wierszu, wartości w jednej linii."""
    wiersze = [f"  {json.dumps(k, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False)}" for k, v in pola.items()]
    return "{\n" + ",\n".join(wiersze) + "\n}\n"


def sprawdz_tresc_sekcji(sekcja: str, tresc: Any) -> str:
    if sekcja not in SEKCJE_TRESCI:
        raise _zle(f"Nie ma sekcji „{sekcja}”. Sekcje: {', '.join(SEKCJE_TRESCI)}.")
    if not isinstance(tresc, str):
        raise _zle(f"Treść sekcji „{sekcja}” musi być tekstem.")
    tekst = tresc.replace("\r\n", "\n").replace("\r", "\n").strip()
    if "\0" in tekst:
        raise _zle(f"Treść sekcji „{sekcja}” zawiera niedozwolone znaki.")
    if len(tekst) > MAKS_SEKCJI_ZNAKOW:
        raise _zle(f"Sekcja „{OPISY_SEKCJI[sekcja][0]}” może mieć najwyżej {MAKS_SEKCJI_ZNAKOW} znaków.")
    for wiersz in tekst.splitlines():
        if wiersz.startswith("# ") or wiersz.startswith(">"):
            raise _zle(
                f"Sekcja „{OPISY_SEKCJI[sekcja][0]}”: wiersze zaczynające się od „# ” i od „>” są częścią szkieletu sekcji i nie trafiają do instrukcji modelu. "
                "Zmień ich początek (np. nagłówek poziomu drugiego „## ”)."
            )
    return tekst


def zloz_plik_sekcji(sekcja: str, istniejacy: str | None, tresc: str) -> str:
    """Plik `tresc/<sekcja>.md`: zachowany nagłówek i opis szkieletu, pod nimi treść właściciela."""
    naglowek: list[str] = []
    for wiersz in (istniejacy or "").splitlines():
        if wiersz.startswith("# ") or wiersz.startswith(">") or (not wiersz.strip() and naglowek):
            naglowek.append(wiersz)
        else:
            break
    if not any(w.startswith("# ") for w in naglowek):
        naglowek = [f"# {OPISY_SEKCJI[sekcja][0]}", "", f"> {OPISY_SEKCJI[sekcja][1]}"]
    while naglowek and not naglowek[-1].strip():
        naglowek.pop()
    return "\n".join(naglowek) + "\n" + (f"\n{tresc}\n" if tresc else "")


# ---------------------------------------------------------------- pozycje Code CLI (`code-cli:<id>`) na obrazie plików miejsca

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


def _odmowa(opis: str) -> BladAkcji:
    return BladAkcji("cel-niedozwolony", opis)


def rozdziel_zmiany(zmiany: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Zmiany pól pliku miejsca (`zastosuj_pola`) i zmiany pozycji Code CLI (`zastosuj_code_cli`)."""
    pola = {k: v for k, v in zmiany.items() if not str(k).startswith(PRZEDROSTEK_CODE_CLI)}
    return pola, {k: v for k, v in zmiany.items() if str(k).startswith(PRZEDROSTEK_CODE_CLI)}


def _json_z_tekstu(etykieta: str, tekst: str) -> Any:
    """Tekst pozycji typu `json`: poprawny JSON daje wartość, tekst niewyglądający na JSON zostaje napisem, uszkodzony JSON jest błędem."""
    try:
        return json.loads(tekst)
    except RecursionError:
        raise _zle(f"Pozycja „{etykieta}”: wpisana wartość ma zbyt wiele poziomów zagnieżdżenia.") from None
    except ValueError as blad:
        if tekst.strip().startswith(POCZATKI_JSON):
            raise _zle(f"Pozycja „{etykieta}”: wpisana wartość ma błąd składni i nie da się jej odczytać ({blad}).") from None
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
        raise _zle(f"Reakcje na zdarzenie „{zdarzenie}” muszą być listą; każda ma pola: matcher (kiedy), polecenie i limit_s (limit czasu w sekundach).")
    wynik = []
    for numer, wpis in enumerate(lista, 1):
        if not isinstance(wpis, dict) or set(wpis) - set(KLUCZE_HOOKA):
            raise _zle(f"Reakcja {numer} na zdarzenie „{zdarzenie}” może mieć tylko pola: {', '.join(KLUCZE_HOOKA)}.")
        matcher, polecenie, limit = wpis.get("matcher", ""), wpis.get("polecenie"), wpis.get("limit_s")
        if not isinstance(matcher, str) or len(matcher) > 500:
            raise _zle(f"Reakcja {numer} na zdarzenie „{zdarzenie}”: warunek dopasowania (`matcher`, kiedy reakcja ma się uruchomić) to tekst do 500 znaków.")
        czesci = polecenie.split() if isinstance(polecenie, str) else []
        if not czesci or not PROGRAM_HOOKA.match(czesci[0]) or ".." in polecenie or not all(ARGUMENT_HOOKA.match(a) for a in czesci[1:]):
            raise _odmowa(
                f"Reakcja {numer} na zdarzenie „{zdarzenie}”: polecenie musi uruchamiać program z katalogu {KATALOG_POLECEN_HOOKOW} "
                "albo z katalogu danaco-server-config w repozytorium konfiguracji; argumenty bez znaków specjalnych powłoki."
            )
        normalny: dict[str, Any] = {"matcher": matcher, "polecenie": " ".join(czesci)}
        if limit is not None:
            if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAKS_LIMITU_HOOKA_S:
                raise _zle(f"Reakcja {numer} na zdarzenie „{zdarzenie}”: limit czasu (limit_s) to liczba całkowita sekund od 1 do {MAKS_LIMITU_HOOKA_S}.")
            normalny["limit_s"] = limit
        wynik.append(normalny)
    return wynik


def sprawdz_liste_skilli(opis: dict[str, Any], lista: Any) -> list[str]:
    """Pozycja `skille` albo `polecenia`: lista różnych nazw z katalogu skilli (`opcje` pozycji), w kolejności podanej przez właściciela."""
    etykieta = opis["etykieta"]
    if not isinstance(lista, list) or not all(isinstance(n, str) for n in lista):
        raise _zle(f"Pozycja „{etykieta}” musi być listą nazw wybranych z katalogu skilli.")
    if len(set(lista)) != len(lista):
        raise _zle(f"Pozycja „{etykieta}”: nazwy nie mogą się powtarzać.")
    znane = {o["wartosc"] for o in opis.get("opcje", [])}
    obce = [n for n in lista if n not in znane]
    if obce:
        raise _zle(f"Pozycja „{etykieta}”: nazwy spoza katalogu skilli: {', '.join(obce[:5])}.")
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
        raise _zle(f"Pozycja „{etykieta}” musi być liczbą.")
    if isinstance(wartosc, float) and wartosc.is_integer():
        wartosc = int(wartosc)
    if ("min" in opis and wartosc < opis["min"]) or ("max" in opis and wartosc > opis["max"]):
        raise _zle(f"Pozycja „{etykieta}” musi być liczbą od {opis.get('min', '-∞')} do {opis.get('max', '∞')}.")
    return wartosc


def sprawdz_wartosc_code_cli(opis: dict[str, Any], wartosc: Any) -> Any:
    """Wartość pozycji Code CLI zgodna z jej typem (`logiczny|wybor|liczba|tekst|json`) w postaci kontrolki; `None` = usunięcie klucza.

    Typ `json` przyjmuje wartość albo jej tekst JSON (tekst niewyglądający na JSON zostaje napisem); pozycje hooków są listą hooków."""
    etykieta, typ = opis["etykieta"], opis["typ"]
    if wartosc is None:
        return None
    if typ == "logiczny":
        if not isinstance(wartosc, bool):
            raise _zle(f"Pozycja „{etykieta}” przyjmuje wartość tak albo nie.")
        return wartosc
    if typ == "liczba":
        return _liczba(opis, wartosc)
    if typ == "wybor":
        tekst = ("true" if wartosc else "false") if isinstance(wartosc, bool) else str(wartosc) if isinstance(wartosc, (int, float)) else wartosc
        if not isinstance(tekst, str) or tekst not in [o["wartosc"] for o in opis.get("opcje", [])]:
            raise _zle(f"Pozycja „{etykieta}”: wybierz jedną z wartości z listy.")
        return tekst
    if typ == "tekst":
        if not isinstance(wartosc, str):
            raise _zle(f"Pozycja „{etykieta}” musi być tekstem.")
        tekst = wartosc.replace("\r\n", "\n")
        if "\0" in tekst or len(tekst) > MAKS_TEKSTU_CODE_CLI:
            raise _zle(f"Pozycja „{etykieta}” może mieć najwyżej {MAKS_TEKSTU_CODE_CLI} znaków bez znaku pustego.")
        return tekst
    if typ == "json":
        dane = _json_z_tekstu(etykieta, wartosc) if isinstance(wartosc, str) else wartosc
        if _glebokosc_json(dane) > MAKS_GLEBOKOSCI_JSON:
            raise _zle(f"Pozycja „{etykieta}”: JSON jest zagnieżdżony głębiej niż {MAKS_GLEBOKOSCI_JSON} poziomów.")
        try:
            if len(json.dumps(dane, ensure_ascii=False)) > MAKS_TEKSTU_CODE_CLI * 5:
                raise _zle(f"Pozycja „{etykieta}” jest za duża.")
        except (TypeError, ValueError):
            raise _zle(f"Pozycja „{etykieta}” nie jest wartością JSON.") from None
        if _jest_hookiem(opis):
            return sprawdz_hooki(opis["nazwa"], dane)
        if opis.get("lista_wyboru"):
            return sprawdz_liste_skilli(opis, dane)
        if opis["sciezka"] == SCIEZKA_CALEGO_PLIKU and not isinstance(dane, dict):
            raise _zle(f"Pozycja „{etykieta}” (cały plik {opis['plik']}) musi być obiektem JSON.")
        return dane
    raise _zle(f"Pozycja „{etykieta}” ma nieobsługiwany typ.")


def sprawdz_zakazane_wartosci(opis: dict[str, Any], wartosc: Any) -> None:
    """Odmowa (`cel-niedozwolony`) dla wartości zakazanej w katalogu: równej `rowna` albo JSON z kluczem `wzorzec_json_klucz` na wierzchu."""
    if wartosc is None:
        return
    for zakaz in opis.get("zakazane_wartosci") or []:
        opis_zakazu = zakaz.get("opis") or "wartość zakazana w katalogu Code CLI"
        if "rowna" in zakaz and str(wartosc if not isinstance(wartosc, bool) else int(wartosc)).strip() == str(zakaz["rowna"]):
            raise _odmowa(f"Pozycja „{opis['etykieta']}”: wartość {zakaz['rowna']} jest zakazana. {opis_zakazu}")
        if "wzorzec_json_klucz" in zakaz:
            dane = wartosc
            if isinstance(wartosc, str):
                try:
                    dane = json.loads(wartosc)
                except RecursionError:
                    # Code CLI czyta głębsze zagnieżdżenie bez trudu, więc tekstu, którego nie da się sprawdzić, nie przepuszcza się.
                    raise _odmowa(f"Pozycja „{opis['etykieta']}”: JSON jest zagnieżdżony zbyt głęboko, żeby go sprawdzić pod kątem zakazanych kluczy.") from None
                except ValueError:
                    dane = None
            if isinstance(dane, dict) and zakaz["wzorzec_json_klucz"].lower() in {str(k).lower() for k in dane}:
                raise _odmowa(f"Pozycja „{opis['etykieta']}”: klucz „{zakaz['wzorzec_json_klucz']}” jest zakazany. {opis_zakazu}")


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


def _do_pliku(opis: dict[str, Any], czesci: list[str], wartosc: Any) -> Any:
    """Wartość w postaci pliku: zmienne zawsze tekstem, flaga logiczna jako `true` albo brak klucza, `true`/`false` z wyboru jako JSON."""
    if wartosc is None:
        return None
    plik, typ = opis["plik"], opis["typ"]
    if plik == "zmienne.json" and len(czesci) == 2 and czesci[0] == "ustaw":
        if isinstance(wartosc, bool):
            return "1" if wartosc else "0"
        if isinstance(wartosc, (int, float)):
            return str(wartosc)
        return wartosc if isinstance(wartosc, str) else json.dumps(wartosc, ensure_ascii=False, separators=(",", ":"))
    if plik == "flagi.json" and len(czesci) == 2 and czesci[0] == "ustaw":
        if typ == "logiczny":
            return True if wartosc else None
        return str(wartosc) if isinstance(wartosc, (int, float)) and not isinstance(wartosc, bool) else wartosc
    if typ == "wybor" and wartosc in ("true", "false"):
        return wartosc == "true"
    return wartosc


def _wartosc_w(dane: Any, czesci: list[str]) -> Any:
    for czesc in czesci:
        if not isinstance(dane, dict) or czesc not in dane:
            return None
        dane = dane[czesc]
    return dane


def _ustaw_w_pliku(dane: dict[str, Any], czesci: list[str], wartosc: Any) -> None:
    """Ustawienie klucza (z brakującymi obiektami po drodze) albo, dla `None`, usunięcie bez zakładania pustych obiektów."""
    if wartosc is None:
        rodzic = _wartosc_w(dane, czesci[:-1]) if len(czesci) > 1 else dane
        if isinstance(rodzic, dict):
            rodzic.pop(czesci[-1], None)
        return
    biezacy = dane
    for czesc in czesci[:-1]:
        if not isinstance(biezacy.get(czesc), dict):
            biezacy[czesc] = {}
        biezacy = biezacy[czesc]
    biezacy[czesci[-1]] = wartosc


def _narzedzia_domyslne(code_cli: dict[str, Any]) -> list[str]:
    """Lista narzędzi wbudowanych, gdy plik jej nie ma (Code CLI daje wtedy wszystkie): edytowalne narzędzia katalogu istniejące w wersji
    (bez narzędzi z decyzją `ustawia_silnik`, które Code CLI dodaje sam i które nie należą do listy wybieranej przez właściciela)."""
    return sorted(o["nazwa"] for o in code_cli.get("pola", []) if o.get("rodzaj") == "narzedzie" and o["edytowalne"] and o.get("decyzja") != "ustawia_silnik" and o.get("istnieje_w_wersji") is not False)


def _nalozenie(nowe: dict[str, dict[str, Any]], opis: dict[str, Any], wartosc: Any, code_cli: dict[str, Any], poziom: str | None = None) -> None:
    plik, sciezka = opis["plik"], opis["sciezka"]
    dane = nowe.setdefault(plik, {})
    if opis.get("rodzaj") == "narzedzie" and plik == "narzedzia.json":
        lista = dane.get(sciezka)
        if wartosc is None and not isinstance(lista, list):
            return
        nazwy = set(lista if isinstance(lista, list) else _narzedzia_domyslne(code_cli))
        if wartosc:
            nazwy.add(opis["nazwa"])
        else:
            nazwy.discard(opis["nazwa"])
        dane[sciezka] = sorted(n for n in nazwy if isinstance(n, str))
        return
    if sciezka == SCIEZKA_CALEGO_PLIKU:
        nowe[plik] = copy.deepcopy(wartosc) if wartosc is not None else {}
        return
    if opis.get("sciezka_polityki"):
        _nalozenie_z_poziomem(nowe, opis, wartosc, poziom)
        return
    czesci = czesci_sciezki(plik, sciezka)
    _ustaw_w_pliku(dane, czesci, copy.deepcopy(_do_pliku(opis, czesci, wartosc)))


def _usun_z_polityki(nowe: dict[str, dict[str, Any]], czesci: list[str]) -> None:
    """Usunięcie klucza z `polityka.json`; puste obiekty po drodze (np. `env` bez zmiennych) znikają razem z ostatnim kluczem."""
    polityka = nowe.get(PLIK_POLITYKI)
    if not isinstance(polityka, dict):
        return
    _ustaw_w_pliku(polityka, czesci, None)
    for glebokosc in range(len(czesci) - 1, 0, -1):
        rodzic = _wartosc_w(polityka, czesci[:glebokosc])
        if not (isinstance(rodzic, dict) and not rodzic):
            break
        _ustaw_w_pliku(polityka, czesci[:glebokosc], None)


def _nalozenie_z_poziomem(nowe: dict[str, dict[str, Any]], opis: dict[str, Any], wartosc: Any, poziom: str | None) -> None:
    """Pozycja z poziomem polityki: wartość trafia do pliku podstawowego (`miejsce`) albo do `polityka.json` (`polityka`) i znika z drugiego pliku, więc
    nigdy nie jest w obu naraz. Bez wskazanego poziomu zostaje na bieżącym (domyślnie w pliku podstawowym); `None` usuwa klucz z obu plików."""
    czesci = czesci_sciezki(opis["plik"], opis["sciezka"])
    czesci_polityki = czesci_sciezki_polityki(opis["sciezka_polityki"])
    docelowy = poziom or (POZIOM_POLITYKI if poziom_pola_code_cli(opis, nowe) == POZIOM_POLITYKI else POZIOM_MIEJSCA)
    if wartosc is None or docelowy == POZIOM_MIEJSCA:
        _ustaw_w_pliku(nowe.setdefault(opis["plik"], {}), czesci, copy.deepcopy(_do_pliku(opis, czesci, wartosc)))
        _usun_z_polityki(nowe, czesci_polityki)
        return
    _ustaw_w_pliku(nowe.setdefault(PLIK_POLITYKI, {}), czesci_polityki, copy.deepcopy(_do_pliku(opis, czesci, wartosc)))
    _ustaw_w_pliku(nowe.setdefault(opis["plik"], {}), czesci, None)


def _miejsce_surowe(opis: dict[str, Any]) -> tuple[str, list[str]] | None:
    """Miejsce, w którym pozycja zablokowana pojawiłaby się wpisana wprost (zmienna w `ustaw`, flaga w `ustaw`, klucz ustawień)."""
    rodzaj, nazwa = opis.get("rodzaj"), opis["nazwa"]
    if rodzaj in ("zmienna", "zmienna_ogolna"):
        return "zmienne.json", ["ustaw", nazwa]
    if rodzaj == "flaga":
        return "flagi.json", ["ustaw", nazwa]
    if rodzaj == "ustawienie":
        return "ustawienia.json", nazwa.split(".")
    if opis.get("zabronione") and opis["plik"] in PLIKI_MIEJSCA and not opis["sciezka"].startswith("("):
        return opis["plik"], czesci_sciezki(opis["plik"], opis["sciezka"])
    return None


def _miejsce_surowe_polityki(opis: dict[str, Any]) -> tuple[str, list[str]] | None:
    """Miejsce w `polityka.json`, w którym pozycja zablokowana pojawiłaby się wpisana wprost: klucz ustawienia albo zmienna w `env`.
    Sam obiekt `env` jest w polityce zwykłym pojemnikiem zmiennych (każda zmienna ma własną pozycję i własne blokady), więc nie jest tu blokowany."""
    if opis.get("rodzaj") == "ustawienie" and opis["nazwa"] == "env":
        return None
    sciezka_polityki = sciezka_polityki_pozycji(opis.get("rodzaj"), opis["nazwa"])
    return (PLIK_POLITYKI, czesci_sciezki_polityki(sciezka_polityki)) if sciezka_polityki else None


def _sprawdz_pliki(stare: dict[str, Any], nowe: dict[str, dict[str, Any]], code_cli: dict[str, Any]) -> None:
    """Reguły plików po wszystkich zmianach (także zmian całych obiektów): blokady, wartości zakazane, zmienne tekstem, narzędzia, hooki."""
    for opis in code_cli.get("pola", []):
        if opis["edytowalne"]:
            continue
        if opis.get("rodzaj") == "narzedzie" and opis["plik"] == "narzedzia.json":
            if wartosc_pola_code_cli(opis, nowe) and not wartosc_pola_code_cli(opis, stare):
                raise _odmowa(f"Narzędzia „{opis['nazwa']}” nie można włączyć: {opis['powod']}")
            continue
        # Zablokowana pozycja nie może się pojawić wpisana wprost w żadnym z plików: w podstawowym ani w polityce zarządzanej.
        miejsca = [m for m in (_miejsce_surowe(opis), _miejsce_surowe_polityki(opis)) if m is not None]
        for plik, czesci in miejsca:
            bylo, jest = _wartosc_w(stare.get(plik), czesci), _wartosc_w(nowe.get(plik), czesci)
            if jest is not None and jest != bylo:
                raise _odmowa(f"Pozycji „{opis['etykieta']}” nie wolno wpisać wprost do pliku {plik}. {opis['powod']}")
    for opis in code_cli.get("pola", []):
        if opis.get("zakazane_wartosci") and opis["plik"] in PLIKI_MIEJSCA:
            for odczyt in (wartosc_podstawowa_code_cli, wartosc_polityki_code_cli):
                jest = odczyt(opis, nowe)
                if jest != odczyt(opis, stare):
                    sprawdz_zakazane_wartosci(opis, jest)
        if opis.get("sciezka_polityki") and poziom_pola_code_cli(opis, nowe) == POZIOM_OBU and poziom_pola_code_cli(opis, stare) != POZIOM_OBU:
            raise _zle(f"Pozycja „{opis['etykieta']}” byłaby jednocześnie w dwóch miejscach: w ustawieniach miejsca i w zasadach nadrzędnych miejsca. Wybierz jedno z nich.")
    zmienne, zmienne_stare = nowe.get("zmienne.json") or {}, stare.get("zmienne.json") or {}
    if zmienne.get("ustaw") != zmienne_stare.get("ustaw"):
        ustaw = zmienne.get("ustaw", {})
        if not isinstance(ustaw, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in ustaw.items()):
            raise _zle("Zmienne miejsca muszą mieć postać „NAZWA: tekst”; wartością zmiennej jest zawsze tekst.")
    srodowisko_polityki, srodowisko_polityki_stare = (nowe.get(PLIK_POLITYKI) or {}).get("env"), (stare.get(PLIK_POLITYKI) or {}).get("env")
    if srodowisko_polityki != srodowisko_polityki_stare and srodowisko_polityki is not None:
        if not isinstance(srodowisko_polityki, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in srodowisko_polityki.items()):
            raise _zle("Zmienne w zasadach nadrzędnych miejsca muszą mieć postać „NAZWA: tekst”; wartością zmiennej jest zawsze tekst.")
    narzedzia, narzedzia_stare = nowe.get("narzedzia.json") or {}, stare.get("narzedzia.json") or {}
    if narzedzia.get("wbudowane") != narzedzia_stare.get("wbudowane") and "wbudowane" in narzedzia:
        lista = narzedzia["wbudowane"]
        if not isinstance(lista, list) or not all(isinstance(n, str) and n for n in lista) or len(set(lista)) != len(lista):
            raise _zle("Narzędzia wbudowane muszą być listą różnych nazw narzędzi.")
        narzedzia["wbudowane"] = sorted(lista)
    hooki, hooki_stare = nowe.get("hooki.json") or {}, stare.get("hooki.json") or {}
    if hooki.get("dodatkowe") != hooki_stare.get("dodatkowe") and "dodatkowe" in hooki:
        dodatkowe = hooki["dodatkowe"]
        if not isinstance(dodatkowe, dict):
            raise _zle("Dodatkowe reakcje na zdarzenia muszą mieć postać „Zdarzenie: lista reakcji”.")
        zdarzenia = {o["nazwa"] for o in code_cli.get("pola", []) if o.get("rodzaj") == "zdarzenie_hooka"}
        for zdarzenie, lista in dodatkowe.items():
            if lista != (hooki_stare.get("dodatkowe") or {}).get(zdarzenie):
                if zdarzenia and zdarzenie not in zdarzenia:
                    raise _zle(f"Code CLI nie zna zdarzenia „{zdarzenie}”.")
                dodatkowe[zdarzenie] = sprawdz_hooki(zdarzenie, lista)


def zastosuj_code_cli(pliki: dict[str, Any], zmiany: Any, code_cli: dict[str, Any] | None = None, uklad: str = UKLAD_NOWY,
                      poziomy: Any = None) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """Nowy obraz plików miejsca po zmianach `{"code-cli:<id>": wartość}` (`None` = usuń klucz) i różnice `{pole, etykieta, plik, sciezka, bylo, jest}`.

    `code_cli` to sekcja `code_cli` z `config_katalog.zbuduj`. Pozycja zablokowana, w miejscu dawnego układu albo z wartością zakazaną daje
    `cel-niedozwolony` z powodem; zła wartość daje `zle-zadanie`. Odrzucenie jednej zmiany odrzuca całość, a wejście nie jest zmieniane.

    `poziomy` (`{"code-cli:<id>": "miejsce" | "polityka"}`) wskazuje, w którym pliku ma być pozycja z poziomem polityki: w podstawowym (`miejsce`) albo
    w `polityka.json` (`polityka`). Pozycja bez wskazania zostaje tam, gdzie jest (domyślnie w podstawowym), a przeniesienie usuwa ją z drugiego pliku w tej samej
    zmianie; pozycja o wskazanym poziomie bez nowej wartości jest przenoszona z bieżącą wartością. Różnica pozycji z poziomem polityki niesie dodatkowo
    `poziom_bylo` i `poziom_jest`, a `plik` to plik, w którym pozycja jest po zmianie (`plik_bylo` — przed zmianą)."""
    if not isinstance(zmiany, dict):
        raise _zle("Zmiany pozycji Code CLI muszą być listą w postaci „code-cli:<id>: wartość”.")
    if poziomy is not None and not isinstance(poziomy, dict):
        raise _zle("Miejsce zapisu pozycji trzeba podać w postaci „code-cli:<id>: miejsce” albo „code-cli:<id>: polityka”.")
    poziomy = poziomy or {}
    if code_cli is None or not code_cli.get("dostepny"):
        raise _odmowa(f"Pozycji Code CLI nie można teraz zmienić: {(code_cli or {}).get('powod') or 'brak katalogu Code CLI.'}")
    if uklad != UKLAD_NOWY:
        raise _odmowa(f"Pozycje Code CLI są w tym miejscu tylko do odczytu: {POWOD_DAWNEGO_UKLADU}")
    opisy = {o["pole"]: o for o in code_cli.get("pola", [])}
    stare = {nazwa: copy.deepcopy(dane) if isinstance(dane, dict) else {} for nazwa, dane in (pliki or {}).items()}
    nowe = copy.deepcopy(stare)
    roznice: list[dict[str, Any]] = []
    for adres in [*zmiany, *(a for a in poziomy if a not in zmiany)]:
        opis = opisy.get(adres)
        if opis is None:
            raise _zle(f"Pozycja „{adres}” nie istnieje w katalogu Code CLI.")
        if not opis["edytowalne"]:
            raise _odmowa(f"Pozycja „{opis['etykieta']}” nie jest edytowalna: {opis['powod']}")
        poziom = poziomy.get(adres)
        if poziom not in (None, POZIOM_MIEJSCA, POZIOM_POLITYKI):
            raise _zle(f"Pozycja „{opis['etykieta']}”: wybierz zapis w ustawieniach miejsca („{POZIOM_MIEJSCA}”) albo w zasadach nadrzędnych miejsca („{POZIOM_POLITYKI}”).")
        if poziom == POZIOM_POLITYKI and not opis.get("sciezka_polityki"):
            raise _odmowa(f"Pozycja „{opis['etykieta']}” nie może być w zasadach nadrzędnych miejsca: ustawia się ją tylko w ustawieniach miejsca.")
        if poziom == POZIOM_POLITYKI and opis["nazwa"] in (code_cli.get("zmienne_wspolne") or {}) and opis.get("rodzaj") in ("zmienna", "zmienna_ogolna"):
            raise _odmowa(f"Zmienna „{opis['nazwa']}” jest ustawiona dla wszystkich miejsc (profile/zmienne-wspolne.json), więc nie może być zasadą nadrzędną miejsca: byłaby w dwóch plikach naraz. Zostaw ją w ustawieniach miejsca (wyłącz „Jako zasada nadrzędna miejsca”).")
        z_polityka = bool(opis.get("sciezka_polityki"))
        bylo, poziom_bylo = wartosc_pola_code_cli(opis, nowe), poziom_pola_code_cli(opis, nowe)
        if adres in zmiany:
            wartosc = sprawdz_wartosc_code_cli(opis, zmiany[adres])
            sprawdz_zakazane_wartosci(opis, wartosc)
        elif bylo is None:
            continue  # poziom wskazany dla pozycji nieustawionej: nie ma czego przenosić
        else:
            wartosc = sprawdz_wartosc_code_cli(opis, bylo)
        _nalozenie(nowe, opis, wartosc, code_cli, poziom)
        jest, poziom_jest = wartosc_pola_code_cli(opis, nowe), poziom_pola_code_cli(opis, nowe)
        if bylo != jest or (z_polityka and poziom_bylo != poziom_jest):
            roznica = {"pole": adres, "etykieta": opis["etykieta"], "plik": opis["plik"], "sciezka": opis["sciezka"], "bylo": bylo, "jest": jest}
            if z_polityka:
                roznica.update(
                    plik=PLIK_POLITYKI if poziom_jest == POZIOM_POLITYKI else opis["plik"], plik_bylo=PLIK_POLITYKI if poziom_bylo in (POZIOM_POLITYKI, POZIOM_OBU) else opis["plik"],
                    poziom_bylo=poziom_bylo, poziom_jest=poziom_jest,
                )
            roznice.append(roznica)
    _sprawdz_pliki(stare, nowe, code_cli)
    return nowe, roznice


def sprawdz_polityke_serwera(ustawienia: Any, code_cli: dict[str, Any] | None, stare: Any = None) -> None:
    """Sprawdza zasady zarządzane serwera (`managed/<serwer>/managed-settings.json`) tymi samymi blokadami z katalogu Code CLI, co zasady miejsca.

    `ustawienia` to cały obiekt zasad (klucze ustawień i `env` ze zmiennymi), `stare` — ta sama treść przed zmianą. Odmowa (`cel-niedozwolony`) dotyczy
    tylko tego, co się zmienia: wpisu zabronionego w katalogu albo wartości zakazanej; wpisy zablokowane z innego powodu (np. wyliczane dla miejsc,
    jak hooki) są w zasadach serwera dozwolone, a wpis niezmieniony nie jest sprawdzany ponownie."""
    if code_cli is None or not code_cli.get("dostepny"):
        raise _odmowa(f"Zasad serwera nie można teraz sprawdzić: {(code_cli or {}).get('powod') or 'brak katalogu Code CLI.'}")
    if not isinstance(ustawienia, dict):
        raise _zle("Zasady serwera muszą być obiektem z ustawieniami.")
    stare = stare if isinstance(stare, dict) else {}
    pola = code_cli.get("pola", [])
    ustawienia_katalogu = {o["nazwa"]: o for o in pola if o.get("rodzaj") == "ustawienie"}
    zmienne_katalogu = {o["nazwa"]: o for o in pola if o.get("rodzaj") in RODZAJE_ZMIENNYCH}
    wpisy = [(ustawienia_katalogu.get(k), w, stare.get(k)) for k, w in ustawienia.items() if k != "env"]
    srodowisko, srodowisko_stare = ustawienia.get("env"), stare.get("env")
    if isinstance(srodowisko, dict):
        wpisy += [(zmienne_katalogu.get(k), w, (srodowisko_stare or {}).get(k) if isinstance(srodowisko_stare, dict) else None) for k, w in srodowisko.items()]
    for opis, wartosc, bylo in wpisy:
        if opis is None or wartosc == bylo:
            continue
        if opis.get("zabronione"):
            raise _odmowa(f"Pozycji „{opis['etykieta']}” nie wolno ustawiać w zasadach serwera. {opis.get('powod') or ''}".strip())
        sprawdz_zakazane_wartosci(opis, wartosc)
