"""Generator strony index.html: osadza stan w szablonie i zapisuje plik atomowo."""

import base64
import hashlib
import json
import math
import re
from pathlib import Path
from typing import Any

from .. import wersja_programu
from ..pliki import zapisz_atomowo
from ..ustawienia import Ustawienia
from .skladanie import zloz_szablon

NAZWA_SZABLONU = Path("szablon") / "index.html"
NAZWA_PLIKU = "index.html"

MIEJSCE_NA_STAN = re.compile(r'(<script id="stan-poczatkowy" type="application/json">)(.*?)(</script>)', re.DOTALL)
WZORZEC_PROGRAMU = re.compile(r'<script id="program">(.*?)</script>', re.DOTALL)
WZORZEC_STYLU = re.compile(r"<style>(.*?)</style>", re.DOTALL)
WZORZEC_POLITYKI = re.compile(r'(<meta http-equiv="Content-Security-Policy" id="polityka-tresci" content=")([^"]*)(">)')
WZORZEC_POLITYKI_BAJTY = re.compile(WZORZEC_POLITYKI.pattern.encode("ascii"))
WZORZEC_ADRESU = re.compile(r"^https?://([A-Za-z0-9.\-]+|\[[0-9A-Fa-f:]+\])(:[0-9]{1,5})?$")
ZNACZNIK_WERSJI = "{{WERSJA}}"
WZORZEC_WERSJI = re.compile(r"[A-Za-z0-9._-]{1,64}")
WZORZEC_ZASOBU = re.compile(r"zasob:([a-z0-9-]+\.(woff2|png))")
KATALOG_ZASOBOW = "zasoby"
NAZWA_PAKIETU_EDYTORA = Path("edytor") / "edytor.js"
NAZWA_PAKIETU_TERMINALA = Path("terminal") / "terminal.js"
TYPY_ZASOBOW = {"woff2": "font/woff2", "png": "image/png"}
ZRODLO_MODULU_DZWIEKU = "blob:"
_pamiec_zasobow: dict[tuple[str, int, int], str] = {}

ZAMIANY_ZNAKOW = {
    "<": "\\u003c",
    ">": "\\u003e",
    "&": "\\u0026",
    "\u2028": "\\u2028",
    "\u2029": "\\u2029",
}


def _bez_liczb_nieskonczonych(wartosc: Any) -> Any:
    """Zastępuje NaN i nieskończoność wartością null, bo JSON ich nie zna."""
    if isinstance(wartosc, float) and not math.isfinite(wartosc):
        return None
    if isinstance(wartosc, dict):
        return {klucz: _bez_liczb_nieskonczonych(v) for klucz, v in wartosc.items()}
    if isinstance(wartosc, (list, tuple)):
        return [_bez_liczb_nieskonczonych(v) for v in wartosc]
    return wartosc


def osadz_json(dane: Any) -> str:
    """Serializuje dane do JSON bezpiecznego wewnątrz elementu script."""
    tekst = json.dumps(_bez_liczb_nieskonczonych(dane), ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    for znak, zamiennik in ZAMIANY_ZNAKOW.items():
        tekst = tekst.replace(znak, zamiennik)
    return tekst


def _skrot_sha256(tekst: str) -> str:
    return "'sha256-" + base64.b64encode(hashlib.sha256(tekst.encode("utf-8")).digest()).decode("ascii") + "'"


def _adres_zasobu(katalog: Path, nazwa: str, rozszerzenie: str) -> str:
    """Treść pliku zasobu jako adres data:; odczytana raz na proces (klucz: ścieżka, rozmiar i czas zmiany pliku)."""
    sciezka = katalog / nazwa
    try:
        opis = sciezka.stat()
    except FileNotFoundError:
        raise ValueError(f"Szablon strony jest uszkodzony: brak zasobu {nazwa}.") from None
    klucz = (str(sciezka), opis.st_size, opis.st_mtime_ns)
    if klucz not in _pamiec_zasobow:
        _pamiec_zasobow[klucz] = f"data:{TYPY_ZASOBOW[rozszerzenie]};base64," + base64.b64encode(sciezka.read_bytes()).decode("ascii")
    return _pamiec_zasobow[klucz]


def wstaw_zasoby(tekst: str, katalog: Path) -> str:
    """Zamienia każde odwołanie zasob:<plik> szablonu na adres data: z treścią pliku z katalogu zasobów."""
    return WZORZEC_ZASOBU.sub(lambda m: _adres_zasobu(katalog, m.group(1), m.group(2)), tekst)


def zbuduj_polityke(adresy: list[Any], skrot_skryptu: str, skrot_stylu: str, skrot_edytora: str | None = None, skrot_terminala: str | None = None) -> str:
    """Składa politykę treści strony: skrypt i styl tylko ze skrótem (skrypty edytora i terminala też, gdy pakiety są w wydaniu),
    połączenia tylko z adresami usługi.

    Skrypty z adresu blob: są dopuszczone z dwu powodów: pakiety na żądanie (`wspolne/pakiet-na-zadanie.js` pobiera kod widoków
    z `GET /api/pakiet` i uruchamia go jako skrypt z adresu blob:, bo skrót pakietu nie jest znany przy generowaniu strony) oraz moduł
    pomiaru mikrofonu w wątku dźwięku (AudioWorklet asystenta, który nie może być skryptem ze skrótem). Adres blob: tworzy wyłącznie
    skrypt już działający na stronie z jej pochodzenia, więc wstrzyknięty znacznik nie dostaje nowej drogi do wykonania kodu;
    `'strict-dynamic'` zamiast blob: zmieniłoby sposób ładowania pakietów i jest odłożone (decyzja D-18). Ta sama polityka idzie
    w nagłówku HTTP odpowiedzi `GET /` (`polityka_strony`)."""
    zrodla = ["'self'"] + [adres for adres in adresy if isinstance(adres, str) and WZORZEC_ADRESU.match(adres)]
    skrypty = " ".join(s for s in (skrot_skryptu, skrot_edytora, skrot_terminala, ZRODLO_MODULU_DZWIEKU) if s)
    return "; ".join([
        "default-src 'none'",
        f"script-src {skrypty}",
        f"style-src {skrot_stylu}",
        "img-src 'self' data:",
        "font-src data:",
        "media-src blob:",
        "connect-src " + " ".join(dict.fromkeys(zrodla)),
        "manifest-src 'self'",
        "worker-src 'self'",
        "base-uri 'none'",
        "form-action 'none'",
    ])


_pamiec_pakietow: dict[str, tuple[tuple[int, int], str]] = {}


def skrot_pakietu(katalog_szablonu: Path, nazwa_pakietu: Path) -> str | None:
    """Skrót SHA-256 pakietu skryptu (jako źródło CSP) albo None, gdy pakietu nie ma; liczony raz na zmianę pliku."""
    sciezka = katalog_szablonu / nazwa_pakietu
    try:
        opis = sciezka.stat()
    except FileNotFoundError:
        return None
    klucz = (opis.st_size, opis.st_mtime_ns)
    wpis = _pamiec_pakietow.get(str(sciezka))
    if wpis is None or wpis[0] != klucz:
        wpis = (klucz, _skrot_sha256(sciezka.read_bytes().decode("utf-8")))
        _pamiec_pakietow[str(sciezka)] = wpis
    return wpis[1]


def skrot_edytora(katalog_szablonu: Path) -> str | None:
    return skrot_pakietu(katalog_szablonu, NAZWA_PAKIETU_EDYTORA)


def skrot_terminala(katalog_szablonu: Path) -> str | None:
    return skrot_pakietu(katalog_szablonu, NAZWA_PAKIETU_TERMINALA)


def _jedno_dopasowanie(wzorzec: re.Pattern[str], tekst: str, opis: str) -> re.Match[str]:
    dopasowania = list(wzorzec.finditer(tekst))
    if len(dopasowania) != 1:
        raise ValueError(f"Szablon strony jest uszkodzony: {opis} występuje {len(dopasowania)} razy zamiast raz.")
    return dopasowania[0]


def _wersja_do_skryptu(wersja: str) -> str:
    """Wersja trafia do tekstu w cudzysłowie w skrypcie strony, więc tylko znaki skrótu wydania; inaczej „nieznana”."""
    return wersja if WZORZEC_WERSJI.fullmatch(wersja) else "nieznana"


def wygeneruj(stan: Any, sciezka_szablonu: Path | str, wersja: str | None = None) -> str:
    """Zwraca treść index.html: szablon z zasobami jako data:, osadzonym stanem zbiorczym, wersją programu i polityką treści.

    Zasoby i wersja są wstawiane przed liczeniem skrótów skryptu i stylu, bo leżą w skrypcie i w arkuszu stylów."""
    sciezka = Path(sciezka_szablonu)
    tekst = wstaw_zasoby(zloz_szablon(sciezka), sciezka.parent / KATALOG_ZASOBOW)
    tekst = tekst.replace(ZNACZNIK_WERSJI, _wersja_do_skryptu(wersja_programu() if wersja is None else wersja))
    miejsce = _jedno_dopasowanie(MIEJSCE_NA_STAN, tekst, "element ze stanem początkowym")
    program = _jedno_dopasowanie(WZORZEC_PROGRAMU, tekst, "skrypt programu")
    styl = _jedno_dopasowanie(WZORZEC_STYLU, tekst, "arkusz stylów")
    polityka = _jedno_dopasowanie(WZORZEC_POLITYKI, tekst, "polityka treści")
    adresy = stan.get("adresy_strony", []) if isinstance(stan, dict) else []
    nowa_polityka = zbuduj_polityke(adresy, _skrot_sha256(program.group(1)), _skrot_sha256(styl.group(1)), skrot_edytora(sciezka.parent), skrot_terminala(sciezka.parent))
    zamiany = sorted([
        (miejsce.start(2), miejsce.end(2), osadz_json(stan)),
        (polityka.start(2), polityka.end(2), nowa_polityka),
    ], reverse=True)
    for poczatek, koniec, tresc in zamiany:
        tekst = tekst[:poczatek] + tresc + tekst[koniec:]
    return tekst


def polityka_strony(tresc: bytes) -> str | None:
    """Polityka treści wygenerowanej strony (zawartość `<meta http-equiv="Content-Security-Policy">`), żeby serwer HTTP mógł wysłać ją
    także w nagłówku odpowiedzi; None, gdy treść nie jest stroną z tego generatora."""
    dopasowanie = WZORZEC_POLITYKI_BAJTY.search(tresc)
    return dopasowanie.group(2).decode("ascii") if dopasowanie else None


POLA_BEZ_LOGOWANIA = ("wersja_kontraktu", "wygenerowano", "zrodlo", "kolejnosc", "adresy_strony", "serwer_akcji", "adres_publiczny")


def bez_danych(stan: Any) -> Any:
    """Stan do osadzenia w stronie: tylko adresy usługi i nazwy serwerów — dane serwerów są widoczne dopiero po zalogowaniu."""
    if not isinstance(stan, dict):
        return stan
    return {**{pole: stan[pole] for pole in POLA_BEZ_LOGOWANIA if pole in stan}, "serwery": {}}


class Strona:
    """Strona logowania i podglądu: szablon z katalogu aplikacji, plik w katalogu wyjścia; dane serwerów nie są osadzane."""

    def __init__(self, ustawienia: Ustawienia) -> None:
        self.ustawienia = ustawienia

    @property
    def szablon(self) -> Path:
        return self.ustawienia.katalog_aplikacji / NAZWA_SZABLONU

    def renderuj(self, stan: Any) -> str:
        return wygeneruj(bez_danych(stan), self.szablon)

    def zapisz(self, stan: Any) -> Path:
        cel = self.ustawienia.wyjscie / NAZWA_PLIKU
        zapisz_atomowo(cel, self.renderuj(stan))
        return cel
