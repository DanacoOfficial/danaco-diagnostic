# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Powiadomienia (e-mail i push) o przygotowanych naprawach z kolejki napraw i o naprawach nieudanych.

Działa na serwerze naprawczym po każdym odświeżeniu strony, na stanie zbiorczym obu serwerów (sekcje `repair_queue`), na wzór `powiadomienia_alarmow`. Nowe pozycje
`ready` z okna `digest_s` (domyślnie 120 s) idą jedną wiadomością (push: „Przygotowano naprawy: N na serwerze X”, e-mail: tabela z problemem, naprawą, poleceniem,
kontrolami skutku, cofnięciem i ryzykiem); pozycja powiązana z alarmem krytycznym idzie od razu. Niezatwierdzona pozycja przypomina się co `reminder_s` (24 h).
Pozycje wyciszonego alarmu nie powiadamiają. Pozycja `failed` daje jedną wiadomość na pozycję (push i e-mail) z kontrolą, która nie przeszła; pozycja `verified` — push tylko
przy `on_verified`. Pozycje wycofane (także wygasłe) nie powiadamiają: zostają w historii.

Każdy kanał ma własny plik z już wysłanymi pozycjami (0600, obok profilu właściciela), więc restart usługi nie wysyła ich ponownie, a awaria jednego kanału nie wstrzymuje
drugiego. Wiadomości nie zawierają linku zatwierdzającego: adres otwiera Centrum napraw, a zatwierdzenie wymaga zalogowanej sesji właściciela na serwerze naprawczym.
"""

import hashlib
import json
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import quote

from .log import dziennik
from .context import czas_lokalny, unix_z_iso
from .files import zapisz_atomowo
from .mail import Poczta
from .push_notifications import PowiadomieniaPush
from .repair_queue import READY
from .authentication import BladAkcji
from .messages import zbuduj

ADRES_STRONY = "https://diagnostyka.danaco-group.pl"
OBSZAR_CENTRUM = "centrum-napraw"
MAKS_TRESC_PUSH = 240
CZAS_ZYCIA_PUSH_S = 12 * 3600
MAKS_POZYCJI_W_WIADOMOSCI = 12
ZACHOWAJ_WPIS_S = 30 * 86400
KLUCZE_STANU = ("przygotowane", "nieudane", "zweryfikowane")
POKRYTA_ALARMEM = "_pokryta_alarmem"
# Alarm `naprawa-nieudana` powstaje w próbce stanu po porażce (do kilkunastu sekund); do tego czasu wiadomość o porażce czeka, żeby nie poszła dwa razy.
ZWLOKA_NA_ALARM_PORAZKI_S = 45.0
Pozycja = tuple[str, dict[str, Any], dict[str, Any] | None]


def _wczytaj(plik: Path) -> dict[str, dict[str, float]]:
    try:
        dane = json.loads(plik.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        dane = {}
    dane = dane if isinstance(dane, dict) else {}
    return {k: {i: float(t) for i, t in (dane.get(k) or {}).items() if isinstance(i, str) and isinstance(t, (int, float))} if isinstance(dane.get(k), dict) else {} for k in KLUCZE_STANU}


def _zapisz(plik: Path, dane: dict[str, dict[str, float]]) -> None:
    zapisz_atomowo(plik, json.dumps(dane), 0o600)


def adres_centrum(serwer: str) -> str:
    """Adres Centrum napraw serwera: otwiera widok, niczego nie zatwierdza."""
    return f"/#/serwer/{quote(serwer, safe='')}/{OBSZAR_CENTRUM}"


def krytyczna(pozycja: dict[str, Any], alarm: dict[str, Any] | None) -> bool:
    """Pozycja powiązana z alarmem krytycznym (poziom alarmu albo przyrostek jego identyfikatora)."""
    identyfikator = str(pozycja.get("alarm_id") or "")
    return bool(alarm and alarm.get("poziom") == "krytyczny") or identyfikator.endswith(":krytyczny")


def _tabela(serwer: str, p: dict[str, Any]) -> list[tuple[str, str]]:
    plan = p.get("plan") or {}
    kontrole = "; ".join(f"{k.get('name')}: {k.get('expected')}" for k in plan.get("verify", []) if isinstance(k, dict)) or "brak"
    cofniecie = (plan.get("undo") or {}).get("description") if isinstance(plan.get("undo"), dict) else None
    return [
        ("Serwer", serwer), ("Problem", str(p.get("problem") or "")), ("Naprawa", str(p.get("name") or "")), ("Polecenie", str(plan.get("command") or "")),
        ("Weryfikacja", kontrole), ("Cofnięcie", str(cofniecie or plan.get("undo_reason") or "brak")), ("Ryzyko", str(plan.get("risk") or "")),
    ]


class _Kanal:
    """Jeden sposób powiadamiania z własnym plikiem wysłanych pozycji."""

    def __init__(self, plik: Path, dostepny: Callable[[], bool], wlaczony: Callable[[], bool], nowe: Callable[[list[Pozycja], list[Pozycja], float], None],
                 nieudana: Callable[[Pozycja, float], None], zweryfikowana: Callable[[Pozycja, float], None] | None) -> None:
        self.plik, self.dostepny, self.wlaczony, self.nowe, self.nieudana, self.zweryfikowana = plik, dostepny, wlaczony, nowe, nieudana, zweryfikowana


class PowiadomieniaNapraw:
    def __init__(self, plik: Path, poczta: Poczta, email: Callable[[], str | None], ustawienia: Callable[[], Any], zegar: Callable[[], float] = time.time, *,
                 push: PowiadomieniaPush | None = None, plik_push: Path | None = None) -> None:
        self.poczta, self._email, self._ustawienia, self._zegar = poczta, email, ustawienia, zegar
        self._pierwszy_raz: dict[str, float] = {}
        ustaw = lambda: self._ustawienia().repair_queue.notify  # noqa: E731
        self._kanaly = [_Kanal(plik, lambda: bool(self._email()) and self.poczta.dostepna, lambda: ustaw().email, self._poczta_nowe, self._poczta_nieudana, None)]
        if push is not None:
            self.push = push
            self._kanaly.append(_Kanal(plik_push or plik.with_name(plik.stem + "-push" + plik.suffix), lambda: push.dostepne and bool(push.gotowe_urzadzenia()),
                                       lambda: ustaw().push, self._push_nowe, self._push_nieudana, self._push_zweryfikowana))

    # --- stan zbiorczy ----------------------------------------------------------------------------------------------------

    @staticmethod
    def _pozycje(zbiorczy: dict[str, Any], teraz: float) -> tuple[dict[str, Pozycja], dict[str, Pozycja], dict[str, Pozycja]]:
        """(gotowe, nieudane, zweryfikowane): identyfikator → (serwer, pozycja, alarm); pozycje wyciszonego alarmu i serwerów bez łączności są pomijane."""
        gotowe: dict[str, Pozycja] = {}
        nieudane: dict[str, Pozycja] = {}
        zweryfikowane: dict[str, Pozycja] = {}
        serwery = zbiorczy.get("serwery") if isinstance(zbiorczy.get("serwery"), dict) else {}
        for serwer, wpis in serwery.items():
            sekcja = wpis.get("repair_queue") if isinstance(wpis, dict) and wpis.get("osiagalny") is not False and not wpis.get("wylaczony") else None
            if not isinstance(sekcja, dict) or not sekcja.get("enabled"):
                continue
            alarmy = {a.get("id"): a for a in wpis.get("alarmy") or [] if isinstance(a, dict)}
            pozycje = [p for lista in (sekcja.get("ready"), sekcja.get("recent")) for p in (lista if isinstance(lista, list) else []) if isinstance(p, dict) and isinstance(p.get("id"), str)]
            for p in pozycje:
                alarm = alarmy.get(p.get("alarm_id"))
                wyciszony = isinstance(alarm, dict) and isinstance(alarm.get("wyciszony"), dict) and (unix_z_iso(alarm["wyciszony"].get("do")) or 0.0) > teraz
                grupa = {READY: gotowe, "failed": nieudane, "verified": zweryfikowane}.get(p.get("state"))
                # Porażkę naprawy zgłasza już alarm krytyczny `naprawa-nieudana` (e-mail i push od razu): druga wiadomość o tym samym byłaby powtórką. Gdy właściciel wyciszył
                # ten alarm, wiadomość o porażce naprawy zatwierdzonej przez niego dochodzi tak jak dotąd.
                alarm_porazki = alarmy.get(f"naprawa:{p.get('id')}:krytyczny")
                if p.get("state") == "failed" and isinstance(alarm_porazki, dict) and not isinstance(alarm_porazki.get("wyciszony"), dict):
                    p = {**p, POKRYTA_ALARMEM: True}
                elif p.get("state") == "failed" and teraz - (unix_z_iso(p.get("updated_at")) or 0.0) < ZWLOKA_NA_ALARM_PORAZKI_S:
                    continue  # alarm porażki pojawia się w następnej próbce stanu: chwila zwłoki, żeby nie wysłać tego samego dwa razy
                # Wyciszony alarm wycisza tylko zapowiedź naprawy; wynik naprawy zatwierdzonej przez właściciela (nieudana, zweryfikowana) dochodzi zawsze.
                if grupa is not None and not (wyciszony and p.get("state") == READY):
                    grupa[p["id"]] = (serwer, p, alarm)
        return gotowe, nieudane, zweryfikowane

    def sprawdz(self, zbiorczy: dict[str, Any]) -> dict[str, list[str]]:
        """Wysyła powiadomienia o nowych, przypomnianych i nieudanych naprawach; zwraca identyfikatory, o których powiadomiono (klucze `nowe`, `przypomnienia`, `nieudane`, `zweryfikowane`)."""
        teraz = self._zegar()
        gotowe, nieudane, zweryfikowane = self._pozycje(zbiorczy, teraz)
        self._pierwszy_raz = {i: self._pierwszy_raz.get(i, teraz) for i in gotowe}
        wynik: dict[str, list[str]] = {"nowe": [], "przypomnienia": [], "nieudane": [], "zweryfikowane": []}
        for kanal in self._kanaly:
            if not kanal.wlaczony():
                continue
            for klucz, lista in self._rozeslij(kanal, gotowe, nieudane, zweryfikowane, teraz).items():
                wynik[klucz] += [i for i in lista if i not in wynik[klucz]]
        return wynik

    # --- jeden kanał ----------------------------------------------------------------------------------------------------------

    def _rozeslij(self, kanal: _Kanal, gotowe: dict[str, Pozycja], nieudane: dict[str, Pozycja], zweryfikowane: dict[str, Pozycja], teraz: float) -> dict[str, list[str]]:
        notify = self._ustawienia().repair_queue.notify
        poprzednie = _wczytaj(kanal.plik)
        stan = {k: dict(v) for k, v in poprzednie.items()}
        stan["przygotowane"] = {i: t for i, t in stan["przygotowane"].items() if i in gotowe or teraz - t < ZACHOWAJ_WPIS_S}
        wyslane: dict[str, list[str]] = {"nowe": [], "przypomnienia": [], "nieudane": [], "zweryfikowane": []}
        nowe = [i for i in gotowe if i not in stan["przygotowane"]]
        przypomnienia = [i for i in gotowe if i in stan["przygotowane"] and teraz - stan["przygotowane"][i] >= notify.reminder_s]
        okno_od = min((self._pierwszy_raz.get(i, teraz) for i in nowe), default=teraz)
        pilne = any(krytyczna(gotowe[i][1], gotowe[i][2]) for i in nowe)
        if (nowe and (teraz - okno_od >= notify.digest_s or pilne) or przypomnienia) and kanal.dostepny():
            try:
                kanal.nowe([gotowe[i] for i in nowe], [gotowe[i] for i in przypomnienia], teraz)
            except BladAkcji as blad:
                dziennik.blad(f"zrodlo=powiadomienia-napraw opis={blad.komunikat}")
            else:
                for i in (*nowe, *przypomnienia):
                    stan["przygotowane"][i] = teraz
                wyslane["nowe"], wyslane["przypomnienia"] = nowe, przypomnienia
        for identyfikator, pozycja in nieudane.items():
            # Porażkę zgłosił alarm `naprawa-nieudana`: wpis „wysłano”, żeby po zniknięciu alarmu ta sama porażka nie poszła drugi raz jako spóźniona wiadomość.
            if pozycja[1].get(POKRYTA_ALARMEM) and identyfikator not in stan["nieudane"]:
                stan["nieudane"][identyfikator] = teraz
        if notify.on_failed and kanal.dostepny():
            for identyfikator, pozycja in nieudane.items():
                if identyfikator in stan["nieudane"]:
                    continue
                try:
                    kanal.nieudana(pozycja, teraz)
                except BladAkcji as blad:
                    dziennik.blad(f"zrodlo=powiadomienia-napraw opis={blad.komunikat}")
                    continue
                stan["nieudane"][identyfikator] = teraz
                wyslane["nieudane"].append(identyfikator)
        if notify.on_verified and kanal.zweryfikowana is not None and kanal.dostepny():
            for identyfikator, pozycja in zweryfikowane.items():
                if identyfikator in stan["zweryfikowane"]:
                    continue
                try:
                    kanal.zweryfikowana(pozycja, teraz)
                except BladAkcji as blad:
                    dziennik.blad(f"zrodlo=powiadomienia-napraw opis={blad.komunikat}")
                    continue
                stan["zweryfikowane"][identyfikator] = teraz
                wyslane["zweryfikowane"].append(identyfikator)
        for klucz in ("nieudane", "zweryfikowane"):
            stan[klucz] = {i: t for i, t in stan[klucz].items() if teraz - t < ZACHOWAJ_WPIS_S}
        if stan != poprzednie:
            try:
                _zapisz(kanal.plik, stan)
            except OSError as blad:
                dziennik.blad_zrodla("powiadomienia-napraw", blad)
        return wyslane

    # --- treść ----------------------------------------------------------------------------------------------------------------

    @staticmethod
    def _serwery(pozycje: list[Pozycja]) -> list[str]:
        return sorted({s for s, _, _ in pozycje})

    @staticmethod
    def _temat_nowych(nowe: list[Pozycja], przypomnienia: list[Pozycja]) -> str:
        wszystkie = [*nowe, *przypomnienia]
        serwery = PowiadomieniaNapraw._serwery(wszystkie)
        gdzie = f"na serwerze {serwery[0]}" if len(serwery) == 1 else f"na serwerach {', '.join(serwery)}"
        przedrostek = "Przypomnienie: niezatwierdzone naprawy" if not nowe else "Przygotowano naprawy"
        return f"{przedrostek}: {len(wszystkie)} {gdzie}"

    def _poczta_nowe(self, nowe: list[Pozycja], przypomnienia: list[Pozycja], teraz: float) -> None:
        wszystkie = [*nowe, *przypomnienia]
        widoczne = wszystkie[:MAKS_POZYCJI_W_WIADOMOSCI]
        serwery = self._serwery(wszystkie)
        akapity = ["System wykrył problemy i przygotował dla nich naprawy. Żadna naprawa nie ruszy sama: czeka na zatwierdzenie w Centrum napraw (jednym kliknięciem albo zbiorczo)."]
        if przypomnienia:
            akapity.append(f"Niezatwierdzone od ponad doby: {len(przypomnienia)}.")
        if len(wszystkie) > len(widoczne):
            akapity.append(f"Pokazano {len(widoczne)} z {len(wszystkie)} napraw; resztę zobaczysz w Centrum napraw.")
        kiedy = czas_lokalny(teraz, "%Y-%m-%d o %H:%M") or ""
        self.poczta.wyslij(self._email(), zbuduj(
            self._temat_nowych(nowe, przypomnienia), "Naprawy do zatwierdzenia", akapity, tabele=[_tabela(s, p) for s, p, _ in widoczne],
            przycisk=("Otwórz Centrum napraw", ADRES_STRONY + adres_centrum(serwery[0])), uwaga=f"Stan z {kiedy}. Wiadomość nie zatwierdza niczego: wymaga zalogowania w panelu.",
        ))

    def _poczta_nieudana(self, pozycja: Pozycja, teraz: float) -> None:
        serwer, p, _ = pozycja
        self.poczta.wyslij(self._email(), zbuduj(
            f"Naprawa nieudana: {p.get('name')} ({serwer})", "Naprawa się nie powiodła", [str(p.get("problem") or ""), self._powod_porazki(p)], tabele=[_tabela(serwer, p)],
            przycisk=("Otwórz Centrum napraw", ADRES_STRONY + adres_centrum(serwer)),
            uwaga=f"Stan z {czas_lokalny(teraz, '%Y-%m-%d o %H:%M') or ''}. Pozycja jest w sekcji „W toku i ostatnie”: tam możesz ją cofnąć, jeśli cofnięcie jest dostępne.",
        ))

    @staticmethod
    def _powod_porazki(p: dict[str, Any]) -> str:
        run = p.get("run") or {}
        niezgodne = [k for k in run.get("checks", []) if isinstance(k, dict) and not k.get("ok")]
        if niezgodne:
            return "Kontrola, która nie przeszła: " + "; ".join(f"{k.get('nazwa')}: oczekiwano „{k.get('oczekiwane')}”, jest „{k.get('zaobserwowane')}”" for k in niezgodne[:3]) + "."
        return str(run.get("failure") or run.get("message") or "Naprawa zakończyła się niepowodzeniem.")

    @staticmethod
    def _skroc(tresc: str) -> str:
        return tresc if len(tresc) <= MAKS_TRESC_PUSH else tresc[: MAKS_TRESC_PUSH - 1].rstrip() + "…"

    def _tresc_push_nowych(self, nowe: list[Pozycja], przypomnienia: list[Pozycja]) -> dict[str, str]:
        wszystkie = [*nowe, *przypomnienia]
        serwery = self._serwery(wszystkie)
        pierwsza = wszystkie[0][1]
        tytul = (f"Przygotowano naprawy: {len(wszystkie)} na serwerze {serwery[0]}" if nowe and len(serwery) == 1
                 else f"Przygotowano naprawy: {len(wszystkie)}" if nowe else f"Niezatwierdzone naprawy: {len(wszystkie)}")
        tresc = str(pierwsza.get("name") or "") + (f": {pierwsza.get('problem')}" if pierwsza.get("problem") else "")
        if len(wszystkie) > 1:
            tresc += f" (i {len(wszystkie) - 1} więcej)"
        znacznik = hashlib.sha256("\n".join(sorted(p["id"] for _, p, _ in wszystkie)).encode("utf-8")).hexdigest()[:12]
        return {"tytul": tytul, "tresc": self._skroc(tresc), "adres": adres_centrum(serwery[0]), "tag": "naprawa-" + znacznik}

    def _wyslij_push(self, tresc: dict[str, str]) -> None:
        wynik = self.push.wyslij(tresc, ttl_s=CZAS_ZYCIA_PUSH_S)
        if wynik["wyslano"] == 0 and wynik["bledy"]:
            raise BladAkcji("push-niedostepny", "Żadne urządzenie nie przyjęło powiadomienia push.")

    def _push_nowe(self, nowe: list[Pozycja], przypomnienia: list[Pozycja], teraz: float) -> None:
        self._wyslij_push(self._tresc_push_nowych(nowe, przypomnienia))

    def _push_nieudana(self, pozycja: Pozycja, teraz: float) -> None:
        serwer, p, _ = pozycja
        self._wyslij_push({
            "tytul": f"Naprawa nieudana: {p.get('name')} ({serwer})", "tresc": self._skroc(self._powod_porazki(p)), "adres": adres_centrum(serwer),
            "tag": "naprawa-nieudana-" + hashlib.sha256(str(p["id"]).encode("utf-8")).hexdigest()[:12],
        })

    def _push_zweryfikowana(self, pozycja: Pozycja, teraz: float) -> None:
        serwer, p, _ = pozycja
        self._wyslij_push({
            "tytul": f"Naprawa zweryfikowana: {p.get('name')} ({serwer})", "tresc": self._skroc(str(p.get("problem") or "Skutek naprawy został potwierdzony.")), "adres": adres_centrum(serwer),
            "tag": "naprawa-ok-" + hashlib.sha256(str(p["id"]).encode("utf-8")).hexdigest()[:12],
        })
