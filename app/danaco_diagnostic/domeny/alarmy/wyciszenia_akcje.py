"""Akcje wyciszania alarmów na czas (`wycisz-alarm`, `zdejmij-wyciszenie-alarmu`): walidacja celu, opis dla okna potwierdzenia (`przygotuj`),
wykonanie (`wykonaj`) i zapis pliku wyciszeń.

Model, odczyt pliku i chwila końca wyciszenia są w zbieraczu `zbieracze.wyciszenia_alarmow` (ten moduł go importuje, nigdy odwrotnie).
Wyciszyć można tylko alarm krytyczny, bo tylko o takich idą wiadomości, i najdłużej na 24 godziny; akcja sprawdza na alarmach z ostatniego
zbierania stanu (`OstatnieAlarmy`), czy wskazany alarm jeszcze istnieje. Zapis pliku jest atomowy (plik tymczasowy, `fsync`, `os.replace`,
prawa 0600) i chroniony blokadą, bo akcje mogą przyjść z kilku wątków naraz.
"""

import json
import os
import secrets
import threading
from collections.abc import Callable
from typing import Any

from ...kontekst import Kontekst, czas_lokalny, iso, unix_z_iso
from ...opis_akcji import OpisAkcji
from ...ustawienia import Ustawienia
from ...uwierzytelnianie import BladAkcji
from ...zbieracze import wyciszenia_alarmow as model
from ...zbieracze.wyciszenia_alarmow import WYCISZ, ZDEJMIJ

AKCJE = (WYCISZ, ZDEJMIJ)
OPIS_ALARMU_BEZ_POMIARU = "Alarm, którego teraz nie ma na liście"
ETYKIETY_POZIOMOW = {"krytyczny": "krytyczny", "ostrzezenie": "ostrzeżenie", "informacja": "informacja"}
_BLOKADA_ZAPISU = threading.Lock()


def _zapisz(ustawienia: Ustawienia, wpisy: dict[str, dict[str, str]]) -> None:
    plik = model.plik(ustawienia)
    plik.parent.mkdir(parents=True, exist_ok=True)
    tymczasowy = plik.with_name(f".{plik.name}.{secrets.token_hex(6)}")
    deskryptor = os.open(tymczasowy, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(deskryptor, "w", encoding="utf-8") as cel:
            json.dump({"wersja": model.WERSJA_PLIKU, "wyciszenia": wpisy}, cel, ensure_ascii=False, separators=(",", ":"))
            cel.flush()
            os.fsync(cel.fileno())
        os.replace(tymczasowy, plik)
    except BaseException:
        tymczasowy.unlink(missing_ok=True)
        raise


def _zmien(ustawienia: Ustawienia, teraz_unix: float, zmiana: Callable[[dict[str, dict[str, str]]], object]) -> None:
    with _BLOKADA_ZAPISU:
        wpisy = model.aktywne(ustawienia, teraz_unix)
        zmiana(wpisy)
        try:
            _zapisz(ustawienia, wpisy)
        except OSError as blad:
            raise BladAkcji("blad-wykonania", "Nie udało się zapisać wyciszenia na serwerze.") from blad


def ustaw(ustawienia: Ustawienia, alarm: str, teraz_unix: float, do_unix: float) -> None:
    if not 0 < do_unix - teraz_unix <= model.MAKS_WYCISZENIA_S:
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
    if cel["na"] not in model.CZASY_WYCISZENIA:
        raise BladAkcji("zle-zadanie", "Czas wyciszenia jest niepoprawny.")
    return {"alarm": _identyfikator(cel["alarm"]), "na": cel["na"]}


def _identyfikator(alarm: Any) -> str:
    if not isinstance(alarm, str) or not model.WZOR_IDENTYFIKATORA.fullmatch(alarm):
        raise BladAkcji("zle-zadanie", "Identyfikator alarmu jest niepoprawny.")
    return alarm


def _alarm_z_ostatniej_probki(k: Kontekst, alarm: str) -> dict[str, Any] | None:
    """Alarm z ostatniego zbierania; None, gdy go tam nie ma albo usługa jeszcze nic nie zebrała."""
    ostatnie = k.pamiec(model.KLUCZ_PAMIECI, model.OstatnieAlarmy)
    return ostatnie.alarmy.get(alarm) if ostatnie.zebrano else None


def _wymagaj_krytycznego(alarm: str) -> None:
    if alarm.rsplit(":", 1)[1] != "krytyczny":
        raise BladAkcji("cel-niedozwolony", "Wyciszyć można tylko alarm krytyczny: wiadomości (e-mail i powiadomienie na telefon) idą wyłącznie o takich alarmach.")


def _wymagaj_istniejacego(k: Kontekst, alarm: str) -> dict[str, Any] | None:
    _wymagaj_krytycznego(alarm)
    wpis = _alarm_z_ostatniej_probki(k, alarm)
    if wpis is None and k.pamiec(model.KLUCZ_PAMIECI, model.OstatnieAlarmy).zebrano:
        raise BladAkcji("cel-zmienil-sie", "Ten alarm już nie występuje albo zmienił poziom. Odśwież stronę.")
    return wpis


def _koniec_tekstem(wpis: dict[str, str]) -> str:
    return czas_lokalny(unix_z_iso(wpis["do"]), "%Y-%m-%d o %H:%M") or wpis["do"]


def przygotuj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    teraz = k.teraz_unix()
    alarm = cel["alarm"]
    trwa = model.aktywne(ustawienia, teraz).get(alarm)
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
    do = model.koniec_wyciszenia(cel["na"], teraz)
    szczegoly.append(("Wyciszenie do", czas_lokalny(do, "%Y-%m-%d o %H:%M") or ""))
    if trwa is not None:
        szczegoly.append(("Dotychczasowe wyciszenie do", _koniec_tekstem(trwa)))
    return OpisAkcji(
        f"Wyciszyć alarm {model.opis_czasu_wyciszenia(cel['na'], teraz, do)} na serwerze {ustawienia.serwer}?",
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
        if alarm not in model.aktywne(ustawienia, teraz):
            raise BladAkcji("cel-zmienil-sie", "Ten alarm nie jest już wyciszony. Odśwież stronę.")
        zdejmij(ustawienia, alarm, teraz)
        return {"komunikat": "Wyciszenie zdjęte. Powiadomienia o tym alarmie wróciły."}
    wpis = _wymagaj_istniejacego(k, alarm)
    do = model.koniec_wyciszenia(cel["na"], teraz)
    ustaw(ustawienia, alarm, teraz, do)
    opis = f": {wpis['tekst']}" if wpis else "."
    return {"komunikat": f"Alarm wyciszony do {czas_lokalny(do, '%Y-%m-%d o %H:%M')}{opis}"}
