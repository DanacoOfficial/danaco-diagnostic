# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Profil właściciela: adres e-mail do kodów i resetu hasła, urządzenia z kluczem dostępu (Windows Hello) oraz
urządzenia z powiadomieniami push (subskrypcje przeglądarek).

Plik JSON tylko dla roota (0600). Zapis atomowy pod blokadą — usługa obsługuje żądania równolegle.
"""

import json
import threading
import time
from pathlib import Path
from typing import Any

from .context import iso
from .files import zapisz_atomowo

MAKS_URZADZEN = 20
MAKS_SUBSKRYPCJI = 10
MAKS_WYGASLYCH = 10
MAKS_DLUGOSC_NAZWY = 60


class Profil:
    def __init__(self, sciezka: Path, email_domyslny: str | None) -> None:
        self.sciezka = sciezka
        self.email_domyslny = email_domyslny
        self._blokada = threading.Lock()

    def _wczytaj(self) -> dict[str, Any]:
        try:
            dane = json.loads(self.sciezka.read_text(encoding="utf-8"))
        except FileNotFoundError:
            dane = {}
        if not isinstance(dane, dict):
            raise ValueError(f"Profil {self.sciezka} nie jest obiektem JSON.")
        dane.setdefault("email", self.email_domyslny)
        dane.setdefault("urzadzenia", [])
        dane.setdefault("powiadomienia", [])
        dane.setdefault("powiadomienia_wygasle", [])
        return dane

    def _zapisz(self, dane: dict[str, Any]) -> None:
        zapisz_atomowo(self.sciezka, json.dumps(dane, ensure_ascii=False, indent=2) + "\n", 0o600)

    def odczyt(self) -> dict[str, Any]:
        with self._blokada:
            return self._wczytaj()

    @property
    def email(self) -> str | None:
        return self.odczyt().get("email")

    def klucze(self) -> list[str]:
        return [u["id"] for u in self.odczyt()["urzadzenia"]]

    def urzadzenie(self, identyfikator: str) -> dict[str, Any] | None:
        return next((u for u in self.odczyt()["urzadzenia"] if u["id"] == identyfikator), None)

    def dodaj_urzadzenie(self, klucz: dict[str, Any], nazwa: str) -> dict[str, Any]:
        nazwa = " ".join(str(nazwa or "").split())[:MAKS_DLUGOSC_NAZWY] or "Urządzenie"
        with self._blokada:
            dane = self._wczytaj()
            if len(dane["urzadzenia"]) >= MAKS_URZADZEN:
                raise ValueError("limit-urzadzen")
            wpis = {**klucz, "nazwa": nazwa, "dodano": iso(time.time()), "ostatnio": None}
            dane["urzadzenia"] = [u for u in dane["urzadzenia"] if u["id"] != klucz["id"]] + [wpis]
            self._zapisz(dane)
            return wpis

    def ustaw_email(self, email: str) -> None:
        with self._blokada:
            dane = self._wczytaj()
            dane["email"] = email
            self._zapisz(dane)

    def usun_urzadzenie(self, identyfikator: Any) -> dict[str, Any] | None:
        with self._blokada:
            dane = self._wczytaj()
            wpis = next((u for u in dane["urzadzenia"] if u["id"] == identyfikator), None)
            if wpis is not None:
                dane["urzadzenia"] = [u for u in dane["urzadzenia"] if u["id"] != identyfikator]
                self._zapisz(dane)
            return wpis

    def subskrypcje(self) -> list[dict[str, Any]]:
        return self.odczyt()["powiadomienia"]

    def dodaj_subskrypcje(self, wpis: dict[str, Any]) -> dict[str, Any]:
        """Zapisuje subskrypcję push; ta sama (po identyfikatorze) zastępuje poprzednią, bo przeglądarka odnawia adres."""
        with self._blokada:
            dane = self._wczytaj()
            inne = [s for s in dane["powiadomienia"] if s["id"] != wpis["id"]]
            if len(inne) >= MAKS_SUBSKRYPCJI:
                raise ValueError("limit-subskrypcji")
            nowy = {**wpis, "dodano": iso(time.time()), "ostatnio": None}
            dane["powiadomienia"] = inne + [nowy]
            self._zapisz(dane)
            return nowy

    def usun_subskrypcje(self, identyfikator: Any) -> dict[str, Any] | None:
        with self._blokada:
            dane = self._wczytaj()
            wpis = next((s for s in dane["powiadomienia"] if s["id"] == identyfikator), None)
            if wpis is not None:
                dane["powiadomienia"] = [s for s in dane["powiadomienia"] if s["id"] != identyfikator]
                self._zapisz(dane)
            return wpis

    def wygasle(self) -> list[dict[str, Any]]:
        """Subskrypcje, które usługa push uznała za wygasłe (404/410): identyfikator, nazwa urządzenia, kiedy i kod."""
        return self.odczyt()["powiadomienia_wygasle"]

    def zapisz_wygasle(self, wpisy: list[dict[str, Any]]) -> None:
        """Dopisuje wygasłe subskrypcje (bez adresu i kluczy urządzenia); zostaje `MAKS_WYGASLYCH` najnowszych."""
        with self._blokada:
            dane = self._wczytaj()
            nowe = [{k: w.get(k) for k in ("id", "nazwa", "kiedy", "status")} for w in wpisy]
            identyfikatory = {w["id"] for w in nowe}
            dane["powiadomienia_wygasle"] = ([w for w in dane["powiadomienia_wygasle"] if w.get("id") not in identyfikatory] + nowe)[-MAKS_WYGASLYCH:]
            self._zapisz(dane)

    def usun_wygasle(self, identyfikator: str, nazwa: str) -> None:
        """Urządzenie odnowiło powiadomienia: znika z listy wygasłych (po identyfikatorze albo nazwie urządzenia)."""
        with self._blokada:
            dane = self._wczytaj()
            zostaja = [w for w in dane["powiadomienia_wygasle"] if w.get("id") != identyfikator and w.get("nazwa") != nazwa]
            if zostaja != dane["powiadomienia_wygasle"]:
                dane["powiadomienia_wygasle"] = zostaja
                self._zapisz(dane)

    def subskrypcja_dostarczona(self, identyfikator: str) -> None:
        with self._blokada:
            dane = self._wczytaj()
            for wpis in dane["powiadomienia"]:
                if wpis["id"] == identyfikator:
                    wpis["ostatnio"] = iso(time.time())
                    self._zapisz(dane)
                    return

    def uzyto(self, identyfikator: str, licznik: int) -> None:
        with self._blokada:
            dane = self._wczytaj()
            for wpis in dane["urzadzenia"]:
                if wpis["id"] == identyfikator:
                    wpis["licznik"] = licznik
                    wpis["ostatnio"] = iso(time.time())
            self._zapisz(dane)


def maska_email(email: str | None) -> str | None:
    """„d***z@danaco-group.pl” — na ekranie logowania, zanim właściciel się zaloguje."""
    if not email or "@" not in email:
        return None
    nazwa, domena = email.split("@", 1)
    return (nazwa[0] + "***" + (nazwa[-1] if len(nazwa) > 2 else "")) + "@" + domena
