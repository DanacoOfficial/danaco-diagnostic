"""Wyciszenia alarmów na czas — model i odczyt: wyciszony alarm nie wysyła e-maila ani powiadomienia na telefon, ale zostaje na liście
z dopiskiem i czasem końca, a wyciszenie można zdjąć w każdej chwili.

Wyciszenia leżą w pliku JSON w katalogu danych serwera, na którym alarm powstaje (`NAZWA_PLIKU`, zapis atomowy, prawa 0600). Alarm jest
częścią stanu tego serwera, więc `alarmy.py` dokłada do niego pole `wyciszony` (`aktywne`), a pozostałe serwery i serwer wysyłający
powiadomienia widzą to samo z jego stanu. Wyciszenie dotyczy jednego alarmu, czyli jego identyfikatora z poziomem: gdy problem zmieni
poziom, powstaje nowy alarm, którego wyciszenie nie obejmuje. Wygasłe wpisy są pomijane przy odczycie i usuwane przy kolejnym zapisie.
Zapis, walidację i akcje `wycisz-alarm` oraz `zdejmij-wyciszenie-alarmu` wykonuje domena `domeny.alarmy.wyciszenia_akcje`; akcja na alarmie
innego serwera Danaco idzie tą samą drogą co inne akcje zarządzania na sąsiedzie (polecenie podpisane przez serwer naprawczy) i zapisuje się
na serwerze alarmu. Ten moduł trzyma też pamięć ostatnich alarmów (`OstatnieAlarmy`), na której akcja sprawdza, czy alarm jeszcze istnieje.
"""

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from ..dziennik import dziennik
from ..kontekst import STREFA_WYSWIETLANIA, unix_z_iso
from ..ustawienia import Ustawienia

# Nazwy akcji strony; same akcje (`AKCJE`, `waliduj_cel`, `przygotuj`, `wykonaj`, zapis) są w `domeny.alarmy.wyciszenia_akcje`.
WYCISZ = "wycisz-alarm"
ZDEJMIJ = "zdejmij-wyciszenie-alarmu"
NAZWA_PLIKU = "wyciszenia-alarmow.json"
WERSJA_PLIKU = 1
GODZINA_RANA = 8
MAKS_WYCISZENIA_S = 24 * 3600
MIN_ODSTEP_DO_RANA_S = 3600
CZASY_WYCISZENIA = {
    "1h": (3600, "1 godzinę"),
    "4h": (4 * 3600, "4 godziny"),
    "24h": (24 * 3600, "24 godziny"),
    "rano": (None, "do rana"),
}
KLUCZ_PAMIECI = "alarmy-ostatnie"
WZOR_IDENTYFIKATORA = re.compile(r"^[a-z][a-z-]{0,30}:[^\x00-\x1f]{1,400}:(?:krytyczny|ostrzezenie|informacja)$")
# Nazwy, które do fali 2 są dostępne także z tego modułu (alias `danaco_diagnostic.wyciszenia_alarmow` wskazuje zbieracz): rejestr
# `akcje_zarzadzania.MODULY` i testy czytają je stąd, W13 przepina rejestr na `domeny.alarmy.wyciszenia_akcje`.
NAZWY_Z_DOMENY = ("AKCJE", "OPIS_ALARMU_BEZ_POMIARU", "ETYKIETY_POZIOMOW", "ustaw", "zdejmij", "waliduj_cel", "przygotuj", "wykonaj")


@dataclass
class OstatnieAlarmy:
    """Alarmy z ostatniego zbierania stanu (pamięć między próbkami): akcja sprawdza na nich, czy wskazany alarm jeszcze istnieje."""

    zebrano: bool = False
    alarmy: dict[str, dict[str, Any]] = field(default_factory=dict)


def koniec_wyciszenia(na: str, teraz_unix: float) -> float:
    """Chwila końca wyciszenia: stała liczba godzin albo najbliższa ósma rano w Polsce (gdy do niej zostało mniej niż godzina, następna),
    nigdy później niż za `MAKS_WYCISZENIA_S`."""
    sekundy = CZASY_WYCISZENIA[na][0]
    if sekundy is not None:
        return teraz_unix + sekundy
    try:
        strefa: Any = ZoneInfo(STREFA_WYSWIETLANIA)
    except ZoneInfoNotFoundError:
        strefa = timezone.utc
    teraz = datetime.fromtimestamp(teraz_unix, strefa)
    ranek = teraz.replace(hour=GODZINA_RANA, minute=0, second=0, microsecond=0)
    while ranek.timestamp() - teraz_unix < MIN_ODSTEP_DO_RANA_S:
        ranek += timedelta(days=1)
    return min(ranek.timestamp(), teraz_unix + MAKS_WYCISZENIA_S)


def opis_czasu_wyciszenia(na: str, teraz_unix: float, do_unix: float) -> str:
    """Czas wyciszenia słowami zgodny z faktycznym końcem (`koniec_wyciszenia`): „do rana” po północy znaczy „do dzisiejszego rana”, a po
    siódmej rano wyciszenie kończy doba, czyli przed ósmą następnego dnia — wtedy opis mówi „na 24 godziny”."""
    if CZASY_WYCISZENIA[na][0] is not None:
        return CZASY_WYCISZENIA[na][1]
    if do_unix - teraz_unix >= MAKS_WYCISZENIA_S:
        return "na 24 godziny"
    try:
        strefa: Any = ZoneInfo(STREFA_WYSWIETLANIA)
    except ZoneInfoNotFoundError:
        strefa = timezone.utc
    dzis = datetime.fromtimestamp(teraz_unix, strefa).date()
    return f"do {'dzisiejszego' if datetime.fromtimestamp(do_unix, strefa).date() == dzis else 'jutra'} rana (godz. {GODZINA_RANA}:00)"


def plik(ustawienia: Ustawienia) -> Path:
    """Plik wyciszeń serwera (czyta go ten moduł, zapisuje domena)."""
    return ustawienia.katalog_danych / NAZWA_PLIKU


def _czas_wpisu_poprawny(od: Any, do: Any) -> bool:
    poczatek, koniec = unix_z_iso(od), unix_z_iso(do)
    return poczatek is not None and koniec is not None and 0 < koniec - poczatek <= MAKS_WYCISZENIA_S


def _wpisy(ustawienia: Ustawienia) -> dict[str, dict[str, str]]:
    try:
        dane = json.loads(plik(ustawienia).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as blad:
        dziennik.blad_zrodla("wyciszenia-alarmow", blad)
        return {}
    wyciszenia = dane.get("wyciszenia") if isinstance(dane, dict) and dane.get("wersja") == WERSJA_PLIKU else None
    if not isinstance(wyciszenia, dict):
        return {}
    return {
        klucz: {"od": wpis["od"], "do": wpis["do"]} for klucz, wpis in wyciszenia.items()
        if isinstance(klucz, str) and WZOR_IDENTYFIKATORA.fullmatch(klucz) and isinstance(wpis, dict)
        and _czas_wpisu_poprawny(wpis.get("od"), wpis.get("do"))
    }


def aktywne(ustawienia: Ustawienia, teraz_unix: float) -> dict[str, dict[str, str]]:
    """Identyfikator alarmu → {od, do} dla wyciszeń, które jeszcze trwają."""
    return {klucz: wpis for klucz, wpis in _wpisy(ustawienia).items() if (unix_z_iso(wpis["do"]) or 0.0) > teraz_unix}


def __getattr__(nazwa: str) -> Any:
    """Reeksport API akcji z `domeny.alarmy.wyciszenia_akcje` (do fali 2; W13 przepina rejestr `akcje_zarzadzania.MODULY`).
    Import jest leniwy, bo domena importuje ten zbieracz: eksport w chwili importu tworzyłby cykl."""
    if nazwa in NAZWY_Z_DOMENY:
        from ..domeny.alarmy import wyciszenia_akcje

        return getattr(wyciszenia_akcje, nazwa)
    raise AttributeError(f"module {__name__!r} has no attribute {nazwa!r}")
