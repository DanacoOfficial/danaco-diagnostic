# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Sprawdzanie stron i usług firmy z zewnątrz, krzyżowo między serwerami, z potwierdzaniem awarii, alarmami i historią dostępności.

Każdy serwer ustala własne cele z konfiguracji Caddy i rekordów MX (`strony_cele`) i publikuje je w swoim stanie. Sprawdza:
- cele drugiego serwera „z zewnątrz” (droga `zewnatrz`): przez publiczny DNS i publiczny adres, czyli tak jak klient z internetu —
  to ta droga decyduje o alarmach;
- własne cele „lokalnie” (droga `lokalnie`) przez ten sam publiczny adres, ale tylko te, których świeżego wyniku z zewnątrz
  nie ma (drugi serwer nie działa albo jego sprawdzanie utknęło): inaczej oba serwery podwajałyby ruch w dziennikach Caddy i poczty.
  Takie sprawdzenie nie daje alarmów, gdy drugi serwer widzi cel, a gdy go nie widzi, alarm opiera się na sprawdzeniu lokalnym.

Sekcja `strony` stanu serwera jest zwięzła (bez wykresu i przerw); szereg czasów odpowiedzi i przerwy każdego celu daje `szczegoly`
dla widoku szczegółów.

Alarm powstaje dopiero po potwierdzeniu: w każdym cyklu nieudane sprawdzenie jest powtarzane, a cel uznaje się za niedziałający po
kilku kolejnych nieudanych cyklach (`strony.potwierdzenia`). Alarm znika sam, gdy tylko cel znów odpowiada. E-mail o alarmie
krytycznym wysyła istniejący mechanizm na serwerze naprawczym (`powiadomienia_alarmow`), więc drugi serwer sam nie pisze o awarii
serwera naprawczego.
"""

import json
import os
import socket
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from . import caddy_read as caddy_odczyt, page_targets as strony_cele, page_probes as strony_sondy
from .public_dns import Resolwer
from .log import dziennik
from .context import BladZrodla, czas_trwania, iso, polecenie_systemowe, unix_z_iso, zakoncz_zdanie
from .page_targets import Cel
from .page_history import Historia
from .page_probes import Ocena, Wynik
from .settings import Strony, Ustawienia

NAZWA_PLIKU_HISTORII = "pages-history.json"
NAZWA_PLIKU_CELOW_SASIADOW = "neighbor-pages-targets.json"
KOLEJNOSC_POZIOMOW = {"krytyczny": 0, "ostrzezenie": 1, "informacja": 2}
RODZAJE_W_TEKSCIE = {
    "witryna": "Strona", "usluga": "Usługa", "testowa": "Strona testowa", "zaparkowana": "Domena zaparkowana", "poczta": "Poczta", "domena": "Domena",
}
MNOZNIK_NIESWIEZOSCI = 3
ILE_NAZW_W_ALARMIE_ZBIORCZYM = 5
ILE_PRZERW_W_STANIE = 5
OPOZNIENIE_PIERWSZEGO_CYKLU_S = 15.0

SekcjeSasiadow = dict[str, tuple[dict[str, Any] | None, float | None]]


def _slabszy_poziom(a: str, b: str) -> str:
    return a if KOLEJNOSC_POZIOMOW[a] >= KOLEJNOSC_POZIOMOW[b] else b


def _poziom_alarmu(stan: str, poziom_maks: str) -> str | None:
    podstawowy = {"blad": "krytyczny", "uwaga": "ostrzezenie"}.get(stan)
    return None if podstawowy is None else _slabszy_poziom(podstawowy, poziom_maks)


def nazwa_ehlo(ustawienia: Ustawienia) -> str:
    """Nazwa, którą sprawdzanie przedstawia się serwerom poczty (Stalwart odrzuca nazwy bez kropki)."""
    return ustawienia.strony.nazwa_ehlo or ustawienia.rp_id or socket.getfqdn()


class MonitorStron:
    def __init__(
        self, ustawienia: Callable[[], Ustawienia], sasiedzi: Callable[[], SekcjeSasiadow], zatrzymanie: threading.Event | None = None,
        wykonawca: Callable[[list[str], float], tuple[int, str]] = polecenie_systemowe, zegar: Callable[[], float] = time.time,
        sonda: Callable[[Cel, Resolwer, Strony, str], Wynik] = strony_sondy.sprawdz,
    ) -> None:
        self._ustawienia = ustawienia
        self._sasiedzi = sasiedzi
        self._zatrzymanie = zatrzymanie or threading.Event()
        self._wykonawca = wykonawca
        self._zegar = zegar
        self._sonda = sonda
        self._historia: Historia | None = None
        self._resolwer: tuple[tuple[str, ...], Resolwer] | None = None
        self._cele_wlasne: list[Cel] = []
        self._cele_odswiezono = 0.0
        self._adresy: tuple[str, ...] = ()
        self._ostrzezenia: list[str] = []
        self._blokada = threading.Lock()
        self._sekcja: dict[str, Any] = {"dostepne": False, "powod": "Pierwsze sprawdzenie stron jeszcze trwa."}
        self._szczegoly: dict[str, list[dict[str, Any]]] = {}

    # --- dane dla stanu serwera -----------------------------------------------------------------

    def sekcja(self) -> dict[str, Any]:
        """Ostatnio zbudowana sekcja `strony` stanu serwera (bez odpytywania sieci)."""
        with self._blokada:
            if not self._ustawienia().strony.wlaczone:
                return {"dostepne": False, "powod": "Sprawdzanie stron i usług jest wyłączone w ustawieniach tego serwera."}
            return self._sekcja

    def szczegoly(self, id_celu: str) -> list[dict[str, Any]]:
        """Szereg czasów odpowiedzi i ostatnie przerwy celu z ostatniego cyklu, osobno dla każdej drogi sprawdzania."""
        with self._blokada:
            return list(self._szczegoly.get(id_celu, []))

    # --- pomocnicze ---------------------------------------------------------------------------

    def _historia_dla(self, ustawienia: Ustawienia) -> Historia:
        if self._historia is None:
            self._historia = Historia(ustawienia.katalog_danych / NAZWA_PLIKU_HISTORII, self._zegar)
            self._historia.wczytaj()
        return self._historia

    def _resolwer_dla(self, ust: Strony) -> Resolwer:
        if self._resolwer is None or self._resolwer[0] != ust.resolwery:
            self._resolwer = (ust.resolwery, Resolwer(ust.resolwery))
        return self._resolwer[1]

    plik_hosts = "/etc/hosts"

    def _hosty_lokalne(self) -> frozenset[str]:
        """Nazwy kierowane przez plik hosts na pętlę zwrotną (tylko dla procesów tego serwera); błąd odczytu = żadnych (sprawdza się wszystko jak dotąd)."""
        try:
            with open(self.plik_hosts, encoding="utf-8", errors="replace") as plik:
                return strony_cele.hosty_petli(plik.read(1024 * 1024))
        except OSError as blad:
            dziennik.blad_zrodla("strony-hosts", blad)
            return frozenset()

    def _adresy_wlasne(self, ustawienia: Ustawienia) -> tuple[str, ...]:
        """Publiczne adresy tego serwera z ustawień albo z interfejsu publicznego (adresy IPv4 i globalne IPv6)."""
        ust = ustawienia.strony
        if ust.adresy_wlasne:
            return ust.adresy_wlasne
        interfejs = ustawienia.siec.publiczny
        if not interfejs:
            return ()
        try:
            kod, tekst = self._wykonawca(["ip", "-j", "addr", "show", "dev", interfejs], 5.0)
            if kod != 0:
                return ()
            wpisy = json.loads(tekst)
        except (BladZrodla, ValueError) as blad:
            dziennik.blad_zrodla("strony-adresy", blad)
            return ()
        return tuple(a["local"] for w in wpisy for a in w.get("addr_info", []) if a.get("scope") == "global" and a.get("family") in ("inet", "inet6") and a.get("local"))

    def _odswiez_cele_wlasne(self, ustawienia: Ustawienia, teraz: float) -> None:
        ust = ustawienia.strony
        if self._cele_wlasne and teraz - self._cele_odswiezono < ust.odswiezanie_celow_s:
            return
        self._cele_odswiezono = teraz
        ostrzezenia: list[str] = []
        adresy = self._adresy_wlasne(ustawienia)
        if not adresy:
            ostrzezenia.append("Nie udało się ustalić publicznych adresów tego serwera, więc nie sprawdzam zgodności DNS ani portów poczty.")
        konfiguracja = caddy_odczyt.wczytaj(list(ust.pliki_caddy))
        ostrzezenia.extend(f"Konfiguracja Caddy: {b}." for b in konfiguracja.bledy)
        cele = strony_cele.cele_z_caddy(konfiguracja, ustawienia.serwer, adresy, ust, self._hosty_lokalne())
        cele.extend(strony_cele.cele_dodatkowe(ustawienia.serwer, adresy, ust))
        if adresy:
            poczta, dns_ostrzezenia = strony_cele.cele_poczty_i_domen(
                self._resolwer_dla(ust), strony_cele.hosty_konfiguracji(konfiguracja), ustawienia.serwer, adresy, ust)
            cele.extend(poczta)
            ostrzezenia.extend(dns_ostrzezenia)
        unikalne = {c.id: c for c in cele}
        if not unikalne and self._cele_wlasne:
            ostrzezenia.append("Nie znaleziono żadnych celów w konfiguracji, więc zostaje poprzednia lista.")
            return
        self._cele_wlasne, self._adresy, self._ostrzezenia = list(unikalne.values()), adresy, ostrzezenia

    def _cele_sasiadow(self, ustawienia: Ustawienia, sekcje: SekcjeSasiadow) -> list[Cel]:
        """Cele drugich serwerów z ich stanu; gdy stanu nie ma (np. tuż po restarcie), ostatnia lista zapisana na dysku."""
        plik = ustawienia.katalog_danych / NAZWA_PLIKU_CELOW_SASIADOW
        try:
            zapisane = json.loads(plik.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            zapisane = {}
        if not isinstance(zapisane, dict):
            zapisane = {}
        zmiana = False
        for serwer in {s.serwer for s in ustawienia.sasiedzi if not s.wylaczony}:
            sekcja = sekcje.get(serwer, (None, None))[0]
            if not isinstance(sekcja, dict):
                continue
            cele = [c for x in sekcja.get("cele", []) if (c := Cel.z_slownika(x)) is not None and c.serwer == serwer] if sekcja.get("dostepne") is not False else []
            lista = [c.do_slownika() for c in cele]
            if zapisane.get(serwer) != lista:
                zapisane[serwer] = lista
                zmiana = True
        if zmiana:
            plik.parent.mkdir(parents=True, exist_ok=True)
            # Zapis przez plik tymczasowy i zamianę nazwy: przerwany zapis nie zostawia uciętej listy celów drugiego serwera.
            tymczasowy = plik.with_name(f".{plik.name}.{os.getpid()}.tmp")
            tymczasowy.write_text(json.dumps(zapisane, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            os.replace(tymczasowy, plik)
        wynik: list[Cel] = []
        dozwolone = {s.serwer for s in ustawienia.sasiedzi if not s.wylaczony}
        for serwer, lista in zapisane.items():
            if serwer in dozwolone and isinstance(lista, list):
                wynik.extend(c for x in lista if (c := Cel.z_slownika(x)) is not None and c.serwer == serwer)
        return wynik

    def _sprawdz_cel(self, cel: Cel, ust: Strony, resolwer: Resolwer, ehlo: str) -> tuple[Wynik, Ocena] | None:
        """Sprawdzenie z powtórkami po niepowodzeniu: jedna nieudana próba (zerwane połączenie, restart usługi) to jeszcze nie awaria."""
        proby = 0
        while True:
            proby += 1
            try:
                wynik = self._sonda(cel, resolwer, ust, ehlo)
                ocena = strony_sondy.ocen(cel, wynik, ust)
            except Exception as blad:  # noqa: BLE001 — błąd w sprawdzeniu jednego celu nie może zatrzymać pozostałych
                dziennik.blad_zrodla(f"strony-{cel.id}", blad)
                return None
            if ocena.stan != "blad" or proby > ust.ponowienia or self._zatrzymanie.wait(ust.odstep_ponowien_s):
                return wynik, ocena

    # --- jeden cykl ---------------------------------------------------------------------------

    def cykl(self) -> None:
        """Odświeża listę celów, sprawdza wszystkie cele, aktualizuje potwierdzanie i historię oraz buduje sekcję stanu."""
        ustawienia = self._ustawienia()
        ust = ustawienia.strony
        if not ust.wlaczone:
            return
        teraz = self._zegar()
        historia = self._historia_dla(ustawienia)
        self._odswiez_cele_wlasne(ustawienia, teraz)
        sekcje = self._sasiedzi()
        cele_sasiadow = self._cele_sasiadow(ustawienia, sekcje)
        widziane_z_zewnatrz = self._swieze_wyniki_z_zewnatrz(sekcje, teraz, ust)
        zadania = [(c, "lokalnie") for c in self._cele_wlasne if c.id not in widziane_z_zewnatrz] + [(c, "zewnatrz") for c in cele_sasiadow]
        resolwer = self._resolwer_dla(ust)
        ehlo = nazwa_ehlo(ustawienia)
        with ThreadPoolExecutor(max_workers=ust.rownolegle, thread_name_prefix="strony") as pula:
            rezultaty = list(pula.map(lambda z: self._sprawdz_cel(z[0], ust, resolwer, ehlo), zadania))
        wyniki: list[dict[str, Any]] = []
        szczegoly: dict[str, list[dict[str, Any]]] = {}
        for (cel, droga), rezultat in zip(zadania, rezultaty, strict=True):
            if rezultat is not None:
                wyniki.append(self._zapisz_wynik(historia, ust, cel, droga, rezultat[0], rezultat[1], teraz))
                szczegoly.setdefault(cel.id, []).append(self._szczegoly_wyniku(historia, cel, droga))
        cele = {c.id: c for c in [*self._cele_wlasne, *cele_sasiadow]}
        historia.usun_nieznane({f"lokalnie|{c.id}" for c in self._cele_wlasne} | {f"zewnatrz|{c.id}" for c in cele_sasiadow})
        historia.zapisz()
        alarmy = self._alarmy(ust, cele, wyniki, sekcje, teraz)
        sekcja = {
            "dostepne": True, "zmierzono": iso(teraz), "co_ile_s": ust.co_ile_s, "adresy_wlasne": list(self._adresy),
            "cele": [c.do_slownika() for c in cele.values()], "wyniki": wyniki, "alarmy": alarmy, "ostrzezenia": list(self._ostrzezenia),
        }
        with self._blokada:
            self._sekcja = sekcja
            self._szczegoly = szczegoly

    def _zapisz_wynik(self, historia: Historia, ust: Strony, cel: Cel, droga: str, wynik: Wynik, ocena: Ocena, teraz: float) -> dict[str, Any]:
        klucz = f"{droga}|{cel.id}"
        stan = dict(historia.wpis(klucz)["stan"])
        if ocena.stan != "nieznany":
            historia.dodaj_probe(klucz, ocena.stan != "blad", wynik.czas_ms)
            self._potwierdz(historia, klucz, stan, ocena, ust, teraz)
            historia.zapamietaj_stan(klucz, stan)
        potwierdzony = stan.get("stan", "nieznany")
        # Pierwsze nieudane sprawdzenie (jeszcze niepotwierdzone) pokazujemy jako uwagę, a alarm liczy się dopiero z potwierdzonego stanu.
        widoczny = potwierdzony if ocena.stan == "nieznany" else ("uwaga" if ocena.stan == "blad" and potwierdzony != "blad" else ocena.stan)
        wpis = {
            "id": cel.id, "droga": droga, "stan": widoczny, "potwierdzony": potwierdzony, "poziom_alarmu": _poziom_alarmu(potwierdzony, cel.poziom_maks),
            "kod": wynik.kod, "czas_ms": wynik.czas_ms, "certyfikat_dni": wynik.certyfikat_dni, "certyfikat_do": wynik.certyfikat_do, "dns_zgodny": wynik.dns_zgodny,
            "dns_adresy": wynik.dns_adresy, "powody": ocena.powody, "sprawdzono": iso(teraz), "od": iso(stan.get("od")),
            "nieudane_z_rzedu": stan.get("bledy", 0), "dostepnosc": historia.dostepnosc(klucz),
        }
        return wpis

    @staticmethod
    def _szczegoly_wyniku(historia: Historia, cel: Cel, droga: str) -> dict[str, Any]:
        klucz = f"{droga}|{cel.id}"
        return {
            "droga": droga, "szereg": historia.szereg(klucz),
            "przerwy": [{"od": iso(p["od"]), "do": iso(p["do"]), "powod": p.get("powod")} for p in historia.przerwy(klucz, ILE_PRZERW_W_STANIE)],
        }

    @staticmethod
    def _potwierdz(historia: Historia, klucz: str, stan: dict[str, Any], ocena: Ocena, ust: Strony, teraz: float) -> None:
        """Liczniki kolejnych niepowodzeń i uwag; stan `blad` albo `uwaga` dopiero po wymaganej liczbie kolejnych cykli."""
        if ocena.stan == "blad":
            stan["bledy"] = stan.get("bledy", 0) + 1
            stan["uwagi"] = 0
            if stan["bledy"] == 1:
                stan["pierwszy_blad"] = teraz
            nowy = "blad" if stan["bledy"] >= ust.potwierdzenia else stan.get("stan", "nieznany")
        elif ocena.stan == "uwaga":
            stan["bledy"] = 0
            stan["uwagi"] = stan.get("uwagi", 0) + 1
            if stan["uwagi"] == 1:
                stan["pierwsza_uwaga"] = teraz
            nowy = "uwaga" if stan["uwagi"] >= ust.potwierdzenia_uwagi else ("ok" if stan.get("stan") in (None, "blad") else stan["stan"])
        else:
            stan["bledy"] = stan["uwagi"] = 0
            nowy = "ok"
        poprzedni = stan.get("stan")
        if nowy == "blad":
            historia.otworz_przerwe(klucz, stan["pierwszy_blad"], ocena.powod)
        elif poprzedni == "blad":
            historia.zamknij_przerwe(klucz, teraz)
        if nowy != poprzedni:
            stan["od"] = {"blad": stan.get("pierwszy_blad"), "uwaga": stan.get("pierwsza_uwaga")}.get(nowy) or teraz
        stan["stan"] = nowy

    # --- alarmy -------------------------------------------------------------------------------

    @staticmethod
    def _swieze_wyniki_z_zewnatrz(sekcje: SekcjeSasiadow, teraz: float, ust: Strony) -> set[str]:
        """Identyfikatory celów tego serwera, które drugi serwer sprawdził z zewnątrz w ostatnich minutach.

        Liczy się czas pomiaru w sekcji drugiego serwera, a nie tylko czas jej pobrania: gdy sprawdzanie tam utknęło, jego stan
        nadal przychodzi świeży, ale wyniki są stare i nie mogą wyciszać alarmów z własnego sprawdzenia."""
        wynik: set[str] = set()
        for sekcja, pobrano in sekcje.values():
            if not isinstance(sekcja, dict) or sekcja.get("dostepne") is False or pobrano is None:
                continue
            zmierzono = unix_z_iso(sekcja.get("zmierzono"))
            if zmierzono is None or teraz - min(pobrano, zmierzono) > MNOZNIK_NIESWIEZOSCI * ust.co_ile_s:
                continue
            for w in sekcja.get("wyniki", []):
                if isinstance(w, dict) and w.get("droga") == "zewnatrz":
                    wynik.add(str(w.get("id")))
        return wynik

    def _alarmy(self, ust: Strony, cele: dict[str, Cel], wyniki: list[dict[str, Any]], sekcje: SekcjeSasiadow, teraz: float) -> list[dict[str, Any]]:
        widziane_z_zewnatrz = self._swieze_wyniki_z_zewnatrz(sekcje, teraz, ust)
        alarmy: list[dict[str, Any]] = []
        for w in wyniki:
            cel = cele[w["id"]]
            if w["poziom_alarmu"] is None:
                continue
            # Własny cel liczy się tylko wtedy, gdy drugi serwer nie ma świeżego wyniku z zewnątrz (np. nie działa).
            if w["droga"] == "lokalnie" and cel.id in widziane_z_zewnatrz:
                continue
            alarmy.append(self._alarm(cel, w, teraz))
        return self._zbiorcze(ust, alarmy)

    @staticmethod
    def _alarm(cel: Cel, w: dict[str, Any], teraz: float) -> dict[str, Any]:
        rodzaj = RODZAJE_W_TEKSCIE.get(cel.rodzaj, "Strona")
        od = unix_z_iso(w["od"]) or teraz
        opis_powodu = " ".join(zakoncz_zdanie(p) for p in w["powody"])
        skad = "z zewnątrz" if w["droga"] == "zewnatrz" else "z tego samego serwera"
        if w["potwierdzony"] == "blad":
            tekst = f"{rodzaj} {cel.nazwa} nie działa od {czas_trwania(teraz - od)} (sprawdzono {skad}). {opis_powodu}"
            rada = (f"Sprawdź usługę poczty na serwerze {cel.serwer}." if cel.typ == "poczta"
                    else f"Sprawdź, czy serwer {cel.serwer} działa oraz czy działa na nim Caddy i usługa tej strony.")
        else:
            tekst = f"{rodzaj} {cel.nazwa} wymaga uwagi (sprawdzono {skad}). {opis_powodu}"
            rada = ("Certyfikat powinien odnowić się sam. Jeśli ostrzeżenie nie znika, sprawdź Caddy na serwerze " + cel.serwer + "."
                    if w["certyfikat_dni"] is not None and w["certyfikat_dni"] < 30 else f"Sprawdź stronę na serwerze {cel.serwer}.")
        return {"poziom": w["poziom_alarmu"], "klucz": cel.id, "tekst": tekst.strip(), "cel": cel.id, "od": iso(od), "rada": rada, "serwer": cel.serwer, "nazwa": cel.nazwa}

    @staticmethod
    def _zbiorcze(ust: Strony, alarmy: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Gdy pada cały serwer, jeden alarm zamiast kilkudziesięciu: krytyczne alarmy jednego serwera, od progu `prog_skupienia`."""
        krytyczne: dict[str, list[dict[str, Any]]] = {}
        for a in alarmy:
            if a["poziom"] == "krytyczny":
                krytyczne.setdefault(a["serwer"], []).append(a)
        zbiorcze_serwery = {s for s, lista in krytyczne.items() if len(lista) >= ust.prog_skupienia}
        wynik = [a for a in alarmy if not (a["poziom"] == "krytyczny" and a["serwer"] in zbiorcze_serwery)]
        for serwer in sorted(zbiorcze_serwery):
            lista = sorted(krytyczne[serwer], key=lambda a: a["od"])
            nazwy = [a["nazwa"] for a in lista[:ILE_NAZW_W_ALARMIE_ZBIORCZYM]]
            reszta = len(lista) - len(nazwy)
            wynik.append({
                "poziom": "krytyczny", "klucz": f"serwer-{serwer}", "cel": serwer, "od": lista[0]["od"], "serwer": serwer, "nazwa": serwer,
                "tekst": f"Nie działają strony i usługi serwera {serwer} ({len(lista)}): {', '.join(nazwy)}" + (f" i jeszcze {reszta}." if reszta else "."),
                "rada": f"Sprawdź, czy serwer {serwer} działa i czy działają na nim Caddy oraz usługi stron.",
            })
        return wynik

    # --- pętla ------------------------------------------------------------------------------

    def petla(self) -> None:
        """Cykle co `strony.co_ile_s`; pierwszy po krótkiej zwłoce, żeby drugi serwer zdążył przekazać swoje cele."""
        if self._zatrzymanie.wait(OPOZNIENIE_PIERWSZEGO_CYKLU_S):
            return
        while not self._zatrzymanie.is_set():
            poczatek = time.monotonic()
            try:
                self.cykl()
            except Exception as blad:  # noqa: BLE001 — błąd jednego cyklu nie zatrzymuje sprawdzania
                dziennik.blad_zrodla("strony", blad)
            self._zatrzymanie.wait(max(5.0, self._ustawienia().strony.co_ile_s - (time.monotonic() - poczatek)))
        if self._historia is not None:
            self._historia.zapisz(wymus=True)
