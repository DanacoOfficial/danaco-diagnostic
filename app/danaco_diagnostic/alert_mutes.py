# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Wyciszenia alarmów na czas: wyciszony alarm nie wysyła e-maila ani powiadomienia na telefon, ale zostaje na liście
z dopiskiem i czasem końca, a wyciszenie można zdjąć w każdej chwili.

Wyciszenia leżą w pliku JSON w katalogu danych serwera, na którym alarm powstaje (zapis atomowy, prawa 0600). Akcja na alarmie
drugiego serwera idzie tą samą drogą co inne akcje zarządzania na sąsiedzie, czyli poleceniem podpisanym przez serwer naprawczy, i
zapisuje się na serwerze alarmu. Alarm jest częścią stanu tego serwera, więc `alerts.py` dokłada do niego pole `wyciszony`, a oba
serwery i serwer wysyłający powiadomienia widzą to samo z jego stanu. Wyciszyć można tylko alarm krytyczny, bo tylko o takich idą
wiadomości, i najdłużej na 24 godziny. Wyciszenie dotyczy jednego alarmu, czyli jego identyfikatora z poziomem: gdy problem zmieni
poziom, powstaje nowy alarm, którego wyciszenie nie obejmuje. Wygasłe wpisy są pomijane przy odczycie i usuwane przy kolejnym zapisie.
"""

import json
import os
import re
import secrets
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .log import dziennik
from .context import STREFA_WYSWIETLANIA, Kontekst, czas_lokalny, iso, unix_z_iso
from .action_description import OpisAkcji
from .settings import Ustawienia
from .authentication import BladAkcji

WYCISZ = "wycisz-alarm"
ZDEJMIJ = "zdejmij-wyciszenie-alarmu"
AKCJE = (WYCISZ, ZDEJMIJ)
NAZWA_PLIKU = "alert-mutes.json"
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
OPIS_ALARMU_BEZ_POMIARU = "Alarm, którego teraz nie ma na liście"
WZOR_IDENTYFIKATORA = re.compile(r"^[a-z][a-z-]{0,30}:[^\x00-\x1f]{1,400}:(?:krytyczny|ostrzezenie|informacja)$")
ETYKIETY_POZIOMOW = {"krytyczny": "krytyczny", "ostrzezenie": "ostrzeżenie", "informacja": "informacja"}
_BLOKADA_ZAPISU = threading.Lock()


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
    """Czas wyciszenia słowami zgodny z faktycznym końcem: „do rana” kończy się dziś po północy, a po siódmej doba kończy wyciszenie
    przed ósmą następnego dnia, więc samo „do jutra rana” bywało nieprawdziwe."""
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


def _plik(ustawienia: Ustawienia) -> Path:
    return ustawienia.katalog_danych / NAZWA_PLIKU


def _czas_wpisu_poprawny(od: Any, do: Any) -> bool:
    poczatek, koniec = unix_z_iso(od), unix_z_iso(do)
    return poczatek is not None and koniec is not None and 0 < koniec - poczatek <= MAKS_WYCISZENIA_S


def _wpisy(ustawienia: Ustawienia) -> dict[str, dict[str, str]]:
    try:
        dane = json.loads(_plik(ustawienia).read_text(encoding="utf-8"))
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


def _zapisz(ustawienia: Ustawienia, wpisy: dict[str, dict[str, str]]) -> None:
    plik = _plik(ustawienia)
    plik.parent.mkdir(parents=True, exist_ok=True)
    tymczasowy = plik.with_name(f".{plik.name}.{secrets.token_hex(6)}")
    deskryptor = os.open(tymczasowy, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(deskryptor, "w", encoding="utf-8") as cel:
            json.dump({"wersja": WERSJA_PLIKU, "wyciszenia": wpisy}, cel, ensure_ascii=False, separators=(",", ":"))
            cel.flush()
            os.fsync(cel.fileno())
        os.replace(tymczasowy, plik)
    except BaseException:
        tymczasowy.unlink(missing_ok=True)
        raise


def _zmien(ustawienia: Ustawienia, teraz_unix: float, zmiana: Callable[[dict[str, dict[str, str]]], object]) -> None:
    with _BLOKADA_ZAPISU:
        wpisy = aktywne(ustawienia, teraz_unix)
        zmiana(wpisy)
        try:
            _zapisz(ustawienia, wpisy)
        except OSError as blad:
            raise BladAkcji("blad-wykonania", "Nie udało się zapisać wyciszenia na serwerze.") from blad


def ustaw(ustawienia: Ustawienia, alarm: str, teraz_unix: float, do_unix: float) -> None:
    if not 0 < do_unix - teraz_unix <= MAKS_WYCISZENIA_S:
        raise BladAkcji("zle-zadanie", "Wyciszenie musi kończyć się w przyszłości i najpóźniej za 24 godziny.")
    _zmien(ustawienia, teraz_unix, lambda wpisy: wpisy.__setitem__(alarm, {"od": iso(teraz_unix) or "", "do": iso(do_unix) or ""}))


def zdejmij(ustawienia: Ustawienia, alarm: str, teraz_unix: float) -> None:
    _zmien(ustawienia, teraz_unix, lambda wpisy: wpisy.pop(alarm, None))


def waliduj_cel(akcja: str, cel: Any) -> dict[str, Any]:
    if akcja == ZDEJMIJ:
        if not isinstance(cel, dict) or set(cel) != {"alarm"}:
            raise BladAkcji("zle-zadanie", "Alarm trzeba wskazać identyfikatorem (alarm).")
        return {"alarm": _identyfikator(cel["alarm"])}
    if not isinstance(cel, dict) or set(cel) != {"alarm", "na"}:
        raise BladAkcji("zle-zadanie", "Wyciszenie trzeba opisać alarmem (alarm) i czasem (na).")
    if cel["na"] not in CZASY_WYCISZENIA:
        raise BladAkcji("zle-zadanie", "Czas wyciszenia jest niepoprawny.")
    return {"alarm": _identyfikator(cel["alarm"]), "na": cel["na"]}


def _identyfikator(alarm: Any) -> str:
    if not isinstance(alarm, str) or not WZOR_IDENTYFIKATORA.fullmatch(alarm):
        raise BladAkcji("zle-zadanie", "Identyfikator alarmu jest niepoprawny.")
    return alarm


def _alarm_z_ostatniej_probki(k: Kontekst, alarm: str) -> dict[str, Any] | None:
    """Alarm z ostatniego zbierania; None, gdy go tam nie ma albo usługa jeszcze nic nie zebrała."""
    ostatnie = k.pamiec(KLUCZ_PAMIECI, OstatnieAlarmy)
    return ostatnie.alarmy.get(alarm) if ostatnie.zebrano else None


def _wymagaj_krytycznego(alarm: str) -> None:
    if alarm.rsplit(":", 1)[1] != "krytyczny":
        raise BladAkcji("cel-niedozwolony", "Wyciszyć można tylko alarm krytyczny: wiadomości (e-mail i powiadomienie na telefon) idą wyłącznie o takich alarmach.")


def _wymagaj_istniejacego(k: Kontekst, alarm: str) -> dict[str, Any] | None:
    _wymagaj_krytycznego(alarm)
    wpis = _alarm_z_ostatniej_probki(k, alarm)
    if wpis is None and k.pamiec(KLUCZ_PAMIECI, OstatnieAlarmy).zebrano:
        raise BladAkcji("cel-zmienil-sie", "Ten alarm już nie występuje albo zmienił poziom. Odśwież stronę.")
    return wpis


def _koniec_tekstem(wpis: dict[str, str]) -> str:
    return czas_lokalny(unix_z_iso(wpis["do"]), "%Y-%m-%d o %H:%M") or wpis["do"]


def przygotuj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    teraz = k.teraz_unix()
    alarm = cel["alarm"]
    trwa = aktywne(ustawienia, teraz).get(alarm)
    wpis = _wymagaj_istniejacego(k, alarm) if akcja == WYCISZ else _alarm_z_ostatniej_probki(k, alarm)
    poziom = alarm.rsplit(":", 1)[1]
    szczegoly = [("Alarm", wpis["tekst"] if wpis else OPIS_ALARMU_BEZ_POMIARU), ("Poziom", ETYKIETY_POZIOMOW[poziom])]
    if akcja == ZDEJMIJ:
        if trwa is None:
            raise BladAkcji("cel-zmienil-sie", "Ten alarm nie jest już wyciszony. Odśwież stronę.")
        szczegoly.append(("Wyciszony do", _koniec_tekstem(trwa)))
        return OpisAkcji(
            f"Zdjąć wyciszenie alarmu na serwerze {ustawienia.serwer}?",
            ["Jeśli problem nadal trwa, diagnostyka znów wyśle o nim e-mail i powiadomienie na telefon."],
            "niskie", "zdjęcie wyciszenia niczego nie zmienia w samym problemie, a przywraca powiadomienia.", "tak",
            "Alarm można wyciszyć jeszcze raz.", szczegoly,
        )
    do = koniec_wyciszenia(cel["na"], teraz)
    szczegoly.append(("Wyciszenie do", czas_lokalny(do, "%Y-%m-%d o %H:%M") or ""))
    if trwa is not None:
        szczegoly.append(("Dotychczasowe wyciszenie do", _koniec_tekstem(trwa)))
    return OpisAkcji(
        f"Wyciszyć alarm {opis_czasu_wyciszenia(cel['na'], teraz, do)} na serwerze {ustawienia.serwer}?",
        [
            "Przez ten czas diagnostyka nie wyśle o tym alarmie ani e-maila, ani powiadomienia na telefon. Alarm zostanie na liście i na pulpicie z dopiskiem „wyciszony” i czasem końca.",
            "Gdy problem zmieni poziom, powstanie nowy alarm i wyciszenie go nie obejmie. Po upływie czasu wyciszenie wygasa samo, a jeśli problem trwa, powiadomienia wracają.",
        ],
        "srednie", "o krytycznym problemie nie dostaniesz wiadomości, dopóki wyciszenie trwa.",
        "tak", "Wyciszenie można zdjąć w każdej chwili przy alarmie, a samo wygasa o podanej godzinie.", szczegoly,
    )


def wykonaj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    teraz = k.teraz_unix()
    alarm = cel["alarm"]
    if akcja == ZDEJMIJ:
        if alarm not in aktywne(ustawienia, teraz):
            raise BladAkcji("cel-zmienil-sie", "Ten alarm nie jest już wyciszony. Odśwież stronę.")
        zdejmij(ustawienia, alarm, teraz)
        return {"komunikat": "Wyciszenie zdjęte. Powiadomienia o tym alarmie wróciły."}
    wpis = _wymagaj_istniejacego(k, alarm)
    do = koniec_wyciszenia(cel["na"], teraz)
    ustaw(ustawienia, alarm, teraz, do)
    opis = f": {wpis['tekst']}" if wpis else "."
    return {"komunikat": f"Alarm wyciszony do {czas_lokalny(do, '%Y-%m-%d o %H:%M')}{opis}"}
