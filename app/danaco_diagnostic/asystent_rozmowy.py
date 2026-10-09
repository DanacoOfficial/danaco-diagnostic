"""Rozmowy asystenta zapamiętane na serwerze: mapa rozmowa → sesja Code CLI i historia wiadomości do odtworzenia panelu po przeładowaniu strony.

Plik `rozmowy.json` leży w katalogu danych asystenta (obok `konfiguracja/`, gdzie Code CLI trzyma sesje), więc rozmowa przetrwa wydanie
i restart serwera. Plik ma prawa 0600 (tylko root); treść wiadomości jest już zamaskowana tak jak wszystko, co asystent oddaje stronie.
"""

import contextlib
import json
import os
import re
import secrets
from collections import OrderedDict
from pathlib import Path
from typing import Any

from .dziennik import dziennik
from .oczyszczanie import maskuj_tekst

PLIK_ROZMOW = "rozmowy.json"
WIEK_ROZMOWY_S = 30 * 24 * 3600
MAKS_WIADOMOSCI_W_ROZMOWIE = 200
WZOR_SESJI = re.compile(r"^[0-9a-f-]{36}$")
KOMUNIKAT_ZATRZYMANIA = "Zatrzymano na Twoje polecenie."
KOMUNIKAT_PRZERWANIA = "Odpowiedź została przerwana, zanim się skończyła."


def _napisy(wartosc: Any) -> list[str]:
    return [w for w in wartosc if isinstance(w, str)] if isinstance(wartosc, list) else []


def oczysc_wiadomosc(dane: Any) -> dict[str, Any] | None:
    """Wiadomość w kształcie, który zna strona; inne pola i typy z pliku są odrzucane."""
    if not isinstance(dane, dict) or not isinstance(dane.get("tekst"), str):
        return None
    if dane.get("rola") == "uzytkownik":
        return {"rola": "uzytkownik", "tekst": dane["tekst"], "zalaczniki": _napisy(dane.get("zalaczniki"))}
    if dane.get("rola") != "asystent":
        return None
    propozycje = [p for p in dane.get("propozycje") or [] if isinstance(p, dict)] if isinstance(dane.get("propozycje"), list) else []
    return {
        "rola": "asystent", "tekst": dane["tekst"], "wtracenia": _napisy(dane.get("wtracenia")), "kroki": _napisy(dane.get("kroki")), "propozycje": propozycje,
        "blad": dane["blad"] if isinstance(dane.get("blad"), str) else None, "kod": dane["kod"] if isinstance(dane.get("kod"), str) else None,
    }


def _rozmowa_z_pliku(dane: Any, wzor_rozmowy: re.Pattern[str]) -> tuple[str, dict[str, Any]] | None:
    if not isinstance(dane, dict):
        return None
    identyfikator, sesja, zmieniona = dane.get("id"), dane.get("sesja"), dane.get("zmieniona")
    if not isinstance(identyfikator, str) or not wzor_rozmowy.match(identyfikator) or not isinstance(sesja, str) or not WZOR_SESJI.match(sesja):
        return None
    if not isinstance(dane.get("rozpoczeta"), bool) or isinstance(zmieniona, bool) or not isinstance(zmieniona, (int, float)):
        return None
    wiadomosci = [w for w in (oczysc_wiadomosc(d) for d in dane.get("wiadomosci") or []) if w is not None] if isinstance(dane.get("wiadomosci"), list) else []
    return identyfikator, {"sesja": sesja, "rozpoczeta": dane["rozpoczeta"], "zmieniona": float(zmieniona), "wiadomosci": wiadomosci[-MAKS_WIADOMOSCI_W_ROZMOWIE:]}


def przeterminowana(stan: dict[str, Any], teraz: float) -> bool:
    return teraz - stan.get("zmieniona", teraz) > WIEK_ROZMOWY_S


def wczytaj_rozmowy(plik: Path, teraz: float, maks: int, wzor_rozmowy: re.Pattern[str]) -> "OrderedDict[str, dict[str, Any]]":
    """Rozmowy z pliku od najstarszej do najnowszej, bez przeterminowanych i ponad limit; brak pliku albo plik uszkodzony to pusta mapa."""
    rozmowy: OrderedDict[str, dict[str, Any]] = OrderedDict()
    try:
        dane = json.loads(plik.read_bytes())
    except FileNotFoundError:
        return rozmowy
    except (OSError, ValueError) as blad:
        dziennik.ostrzezenie(f"asystent: plik rozmów {plik} jest nieczytelny ({type(blad).__name__}), rozmowy zaczynają się od nowa")
        return rozmowy
    if not isinstance(dane, dict) or not isinstance(dane.get("rozmowy"), list):
        dziennik.ostrzezenie(f"asystent: plik rozmów {plik} ma niepoprawny układ, rozmowy zaczynają się od nowa")
        return rozmowy
    for wpis in dane["rozmowy"]:
        rozmowa = _rozmowa_z_pliku(wpis, wzor_rozmowy)
        if rozmowa is not None and not przeterminowana(rozmowa[1], teraz):
            rozmowy.pop(rozmowa[0], None)
            rozmowy[rozmowa[0]] = rozmowa[1]
    while len(rozmowy) > maks:
        rozmowy.popitem(last=False)
    return rozmowy


def zapisz_rozmowy(plik: Path, tresc: bytes) -> None:
    """Zapis atomowy: plik tymczasowy 0600 w tym samym katalogu, `fsync` i zamiana nazwy, więc przerwany zapis nie psuje poprzedniej wersji."""
    plik.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
    tymczasowy = plik.with_name(f".{plik.name}.{secrets.token_hex(6)}")
    deskryptor = os.open(tymczasowy, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(deskryptor, "wb") as cel:
            cel.write(tresc)
            cel.flush()
            os.fsync(cel.fileno())
        os.replace(tymczasowy, plik)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tymczasowy)
        raise
    katalog = os.open(plik.parent, os.O_RDONLY)
    try:
        os.fsync(katalog)
    finally:
        os.close(katalog)


def tresc_pliku(rozmowy: "OrderedDict[str, dict[str, Any]]") -> bytes:
    return json.dumps({"rozmowy": [{"id": identyfikator, **stan} for identyfikator, stan in rozmowy.items()]}, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def wiadomosc_pytania(pytanie: str, zalaczniki: list[str]) -> dict[str, Any]:
    return {"rola": "uzytkownik", "tekst": pytanie, "zalaczniki": list(zalaczniki)}


class ZapisOdpowiedzi:
    """Odpowiedź asystenta złożona ze zdarzeń strumienia tak samo jak na stronie: tekst sprzed narzędzia to wtrącenie, potem kroki, propozycje i błąd."""

    def __init__(self) -> None:
        self.tekst = ""
        self.wtracenia: list[str] = []
        self.kroki: list[str] = []
        self.propozycje: list[dict[str, Any]] = []
        self.blad: str | None = None
        self.kod: str | None = None
        self.zakonczona = False

    def dodaj(self, zdarzenie: dict[str, Any]) -> None:
        typ = zdarzenie.get("typ")
        if typ == "tekst":
            self.tekst += str(zdarzenie.get("t") or "")
        elif typ == "narzedzie":
            if self.tekst.strip():
                self.wtracenia.append(self.tekst.strip())
            self.tekst = ""
            self.kroki.append(str(zdarzenie.get("opis") or ""))
        elif typ == "nowa-sesja":
            self.tekst, self.wtracenia = "", []
        elif typ == "koniec":
            self.tekst, self.propozycje, self.zakonczona = str(zdarzenie.get("tekst") or ""), list(zdarzenie.get("propozycje") or []), True
        elif typ == "blad":
            self.blad, self.kod, self.zakonczona = str(zdarzenie.get("komunikat") or ""), zdarzenie.get("kod"), True

    def wiadomosc(self, przerwana: bool) -> dict[str, Any]:
        """Wiadomość do historii; odpowiedź bez zdarzenia końcowego dostaje opis przerwania jak na stronie (zatrzymanie z tekstem — bez opisu)."""
        blad, kod = self.blad, self.kod
        if not self.zakonczona:
            blad = (None if self.tekst.strip() else KOMUNIKAT_ZATRZYMANIA) if przerwana else KOMUNIKAT_PRZERWANIA
        return {"rola": "asystent", "tekst": maskuj_tekst(self.tekst), "wtracenia": [maskuj_tekst(t) for t in self.wtracenia], "kroki": list(self.kroki),
                "propozycje": self.propozycje, "blad": blad, "kod": kod}
