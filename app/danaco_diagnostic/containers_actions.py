# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Kontenery Docker: uruchomienie, zatrzymanie, restart, wstrzymanie i wznowienie, usunięcie kontenera (działający jest najpierw zatrzymywany) oraz podgląd dziennika i montowań.

Rozmowa z Dockerem idzie przez jego gniazdo, tak jak odczyt listy w module `kontenery`. Podman nie jest tu obsługiwany:
na serwerach nie działa jako usługa systemowa, a kontenery użytkowników nie są widoczne dla tej usługi.
"""

import json
import re
import struct
import time
from typing import Any
from urllib.parse import quote

from . import containers as kontenery, critical as krytyczne
from .context import Kontekst, iso
from .action_description import OpisAkcji
from .cleanup import oczysc_tekst
from .settings import Ustawienia
from .authentication import BladAkcji

URUCHOM = "uruchom-kontener"
ZATRZYMAJ = "zatrzymaj-kontener"
RESTART = "restartuj-kontener"
USUN = "usun-kontener"
WSTRZYMAJ = "wstrzymaj-kontener"
WZNOW = "wznow-kontener"
AKCJE = (URUCHOM, ZATRZYMAJ, RESTART, USUN, WSTRZYMAJ, WZNOW)
STANY_ZATRZYMANE = ("exited", "created", "dead")
STANY_DZIALAJACE = ("running", "restarting", "paused")
GNIAZDO_DOCKERA = kontenery.GNIAZDO_DOCKERA
WZOR_NAZWY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
CZAS_NA_ZAMKNIECIE_S = 10
LIMIT_ZAPYTANIA_S = 5.0
LIMIT_ZMIANY_S = 40.0
LIMIT_STANU_S = 20.0
ODSTEP_STANU_S = 0.5
# Oczekiwanie na wynik kontroli zdrowia po starcie i czas, który kontener bez kontroli zdrowia musi przetrwać bez restartu, żeby uznać start za udany.
LIMIT_ZDROWIA_S = 20.0
STABILNOSC_BEZ_KONTROLI_S = 5.0
DOMYSLNA_LICZBA_WIERSZY = 200
MAKS_WIERSZY = 1000
MAKS_WIERSZY_DO_SZUKANIA = 3000
MAKS_ODPOWIEDZ_B = 6 * 1024 * 1024
MAKS_DLUGOSC_WIERSZA = 600
MAKS_DLUGOSC_SZUKANIA = 100
OSTRZEZENIE_PRZERWANIA = "Połączenia z kontenerem zostaną przerwane, a procesy w nim dostaną prośbę o zakończenie."
SKUTEK_ZATRZYMANIA_KRYTYCZNEGO ="To kontener krytyczny (baza danych, poczta albo serwer HTTPS): inne usługi korzystają z niego i po zatrzymaniu stracą połączenie albo przestaną działać."
SKUTEK_RESTARTU_KRYTYCZNEGO = "To kontener krytyczny (baza danych, poczta albo serwer HTTPS): inne usługi korzystają z niego i na czas restartu stracą połączenie."
SKUTEK_USUNIECIA_KRYTYCZNEGO = (
    "To kontener krytyczny (baza danych, poczta albo serwer HTTPS): usunięcie odbierze innym usługom bazę, pocztę albo serwer HTTPS do czasu ponownego utworzenia kontenera."
)


def _zapytanie(metoda: str, sciezka: str, czas_s: float) -> tuple[int, bytes]:
    try:
        polaczenie = kontenery._PolaczenieUnixowe(GNIAZDO_DOCKERA, czas_s)
        try:
            polaczenie.request(metoda, sciezka)
            odpowiedz = polaczenie.getresponse()
            return odpowiedz.status, odpowiedz.read(MAKS_ODPOWIEDZ_B)
        finally:
            polaczenie.close()
    except OSError as blad:
        raise BladAkcji("blad-wykonania", "Docker nie odpowiada albo brak dostępu do jego gniazda.") from blad


def _inspekcja(nazwa: str) -> dict[str, Any]:
    status, tresc = _zapytanie("GET", f"/containers/{quote(nazwa, safe='')}/json", LIMIT_ZAPYTANIA_S)
    if status == 404:
        raise BladAkcji("cel-zmienil-sie", f"Kontenera {nazwa} już nie ma na tym serwerze. Odśwież stronę.")
    if status != 200:
        raise BladAkcji("blad-wykonania", f"Docker odpowiedział kodem {status} na pytanie o kontener {nazwa}.")
    return json.loads(tresc)


def _dziala(szczegoly: dict[str, Any]) -> bool:
    return bool((szczegoly.get("State") or {}).get("Running"))


def _rozbierz_strumien(tresc: bytes, z_tty: bool) -> list[tuple[str, str]]:
    if z_tty:
        return [("stdout", w) for w in tresc.decode("utf-8", errors="replace").splitlines()]
    wiersze: list[tuple[str, str]] = []
    pozycja = 0
    while pozycja + 8 <= len(tresc):
        rodzaj, rozmiar = tresc[pozycja], struct.unpack(">I", tresc[pozycja + 4:pozycja + 8])[0]
        pozycja += 8
        kawalek = tresc[pozycja:pozycja + rozmiar]
        pozycja += rozmiar
        strumien = "stderr" if rodzaj == 2 else "stdout"
        wiersze += [(strumien, w) for w in kawalek.decode("utf-8", errors="replace").splitlines()]
    return wiersze


def _wiersz_dziennika(strumien: str, surowy: str) -> dict[str, Any]:
    czas, _, tekst = surowy.partition(" ")
    if not re.match(r"^\d{4}-\d{2}-\d{2}T", czas):
        czas, tekst = "", surowy
    return {"czas": czas[:19] + "Z" if czas else None, "strumien": strumien, "tekst": oczysc_tekst(tekst, MAKS_DLUGOSC_WIERSZA)}


def odczytaj_dziennik(_: Kontekst, parametry: dict[str, Any] | None) -> dict[str, Any]:
    p = parametry or {}
    nazwa, ile, szukaj = p.get("kontener"), p.get("wiersze", DOMYSLNA_LICZBA_WIERSZY), p.get("szukaj") or ""
    if not isinstance(nazwa, str) or not WZOR_NAZWY.fullmatch(nazwa):
        raise BladAkcji("zle-zadanie", "Nazwa kontenera jest niepoprawna.")
    if isinstance(ile, bool) or not isinstance(ile, int) or not 1 <= ile <= MAKS_WIERSZY:
        raise BladAkcji("zle-zadanie", f"Liczba wierszy musi być od 1 do {MAKS_WIERSZY}.")
    if not isinstance(szukaj, str) or len(szukaj) > MAKS_DLUGOSC_SZUKANIA:
        raise BladAkcji("zle-zadanie", "Szukany tekst jest niepoprawny albo za długi.")
    szczegoly = _inspekcja(nazwa)
    pobierane = MAKS_WIERSZY_DO_SZUKANIA if szukaj else ile
    status, tresc = _zapytanie("GET", f"/containers/{quote(nazwa, safe='')}/logs?stdout=1&stderr=1&timestamps=1&tail={pobierane}", LIMIT_ZMIANY_S)
    if status != 200:
        raise BladAkcji("blad-wykonania", f"Docker nie wydał dziennika kontenera {nazwa} (kod {status}).")
    wiersze = [_wiersz_dziennika(s, w) for s, w in _rozbierz_strumien(tresc, bool((szczegoly.get("Config") or {}).get("Tty")))]
    if szukaj:
        wiersze = [w for w in wiersze if szukaj.lower() in w["tekst"].lower()]
    return {"kontener": nazwa, "wiersze": wiersze[-ile:], "pobrano": iso(time.time())}


def odczytaj_montowania(_: Kontekst, parametry: dict[str, Any] | None) -> dict[str, Any]:
    """Woluminy i katalogi serwera podłączone do każdego kontenera (osobny odczyt, bo lista kontenerów w stanie ich nie niesie)."""
    status, tresc = _zapytanie("GET", "/containers/json?all=1", LIMIT_ZAPYTANIA_S)
    if status != 200:
        raise BladAkcji("blad-wykonania", f"Docker odpowiedział kodem {status} na pytanie o listę kontenerów.")
    kontenery_z_montowaniami = []
    for wpis in json.loads(tresc):
        status, szczegoly = _zapytanie("GET", f"/containers/{quote(wpis['Id'], safe='')}/json", LIMIT_ZAPYTANIA_S)
        if status == 404:
            continue
        if status != 200:
            raise BladAkcji("blad-wykonania", f"Docker odpowiedział kodem {status} na pytanie o kontener {(wpis.get('Names') or [wpis['Id'][:12]])[0].lstrip('/')}.")
        nazwy = wpis.get("Names") or []
        kontenery_z_montowaniami.append({"nazwa": nazwy[0].lstrip("/") if nazwy else wpis["Id"][:12], "montowania": kontenery.montowania(json.loads(szczegoly))})
    return {"kontenery": kontenery_z_montowaniami, "pobrano": iso(time.time())}


def waliduj_cel(akcja: str, cel: Any) -> dict[str, Any]:
    if not isinstance(cel, dict) or set(cel) != {"kontener"}:
        raise BladAkcji("zle-zadanie", "Kontener trzeba wskazać nazwą (kontener).")
    if not isinstance(cel["kontener"], str) or not WZOR_NAZWY.fullmatch(cel["kontener"]):
        raise BladAkcji("zle-zadanie", "Nazwa kontenera jest niepoprawna.")
    return {"kontener": cel["kontener"]}


def _nazwa_kanoniczna(szczegoly: dict[str, Any]) -> str:
    return str(szczegoly.get("Name") or "").lstrip("/")


def _krytyczny(nazwa: str, szczegoly: dict[str, Any] | None = None) -> bool:
    """Kontener krytyczny (baza danych, poczta, serwer HTTPS) po nazwie z żądania i po nazwie z inspekcji: Docker rozwiązuje też pełny i krótki
    identyfikator oraz prefiks. Rozpoznanie służy tylko ostrzeżeniu w oknie potwierdzenia, niczego nie blokuje."""
    kanoniczna = _nazwa_kanoniczna(szczegoly) if szczegoly is not None else ""
    return kontenery.krytyczny(nazwa) or (bool(kanoniczna) and kontenery.krytyczny(kanoniczna))


def _status(szczegoly: dict[str, Any]) -> str | None:
    """Stan z inspekcji; bez pola `Status` kontener nie jest uznawany za zatrzymany ani za działający (akcje zmieniające stan zostają wstrzymane)."""
    status = (szczegoly.get("State") or {}).get("Status")
    return status if isinstance(status, str) else None


def _wstrzymany(szczegoly: dict[str, Any]) -> bool:
    return bool((szczegoly.get("State") or {}).get("Paused"))


def _sprawdz_stan(akcja: str, nazwa: str, szczegoly: dict[str, Any]) -> None:
    dziala, status = _dziala(szczegoly), _status(szczegoly)
    if akcja == URUCHOM and dziala:
        raise BladAkcji("cel-niedozwolony", f"Kontener {nazwa} jest wstrzymany. Użyj przycisku „Wznów”." if _wstrzymany(szczegoly) else f"Kontener {nazwa} już działa.")
    if akcja == USUN:
        if status in STANY_ZATRZYMANE + STANY_DZIALAJACE:
            return
        powod = "jest właśnie usuwany przez Dockera" if status == "removing" else "jest w stanie, w którym Docker go nie usunie"
        raise BladAkcji("cel-niedozwolony", f"Kontener {nazwa} {powod}.")
    if akcja == WSTRZYMAJ and status != "running":
        raise BladAkcji("cel-niedozwolony", f"Kontener {nazwa} jest już wstrzymany." if status == "paused" else f"Kontener {nazwa} nie działa, więc nie ma czego wstrzymywać.")
    if akcja == WZNOW and status != "paused":
        raise BladAkcji("cel-niedozwolony", f"Kontener {nazwa} nie jest wstrzymany, więc nie ma czego wznawiać.")
    if akcja in (ZATRZYMAJ, RESTART) and not dziala:
        raise BladAkcji("cel-niedozwolony", f"Kontener {nazwa} nie działa, więc nie ma czego {'zatrzymywać' if akcja == ZATRZYMAJ else 'uruchamiać ponownie'}.")


def _porty_wystawione(szczegoly: dict[str, Any]) -> list[str]:
    wynik = []
    for port, powiazania in ((szczegoly.get("NetworkSettings") or {}).get("Ports") or {}).items():
        for powiazanie in powiazania or []:
            wynik.append(f"{powiazanie.get('HostIp') or '0.0.0.0'}:{powiazanie.get('HostPort')}→{port}")
    return wynik


def _towarzysze(nazwa: str, szczegoly: dict[str, Any]) -> list[str]:
    projekt = ((szczegoly.get("Config") or {}).get("Labels") or {}).get("com.docker.compose.project")
    if not projekt:
        return []
    filtry = quote(json.dumps({"label": [f"com.docker.compose.project={projekt}"], "status": ["running"]}))
    status, tresc = _zapytanie("GET", f"/containers/json?filters={filtry}", LIMIT_ZAPYTANIA_S)
    if status != 200:
        return []
    nazwy = {(w.get("Names") or [""])[0].lstrip("/") for w in json.loads(tresc)}
    return sorted(n for n in nazwy if n and n != nazwa)


def _opis_usuniecia(ustawienia: Ustawienia, nazwa: str, szczegoly: dict[str, Any], fakty: list[tuple[str, str]], projekt: str | None, towarzysze: list[str]) -> OpisAkcji:
    stan = szczegoly.get("State") or {}
    status = _status(szczegoly)
    dziala = status in STANY_DZIALAJACE
    skutek_krytyczny = SKUTEK_USUNIECIA_KRYTYCZNEGO if _krytyczny(nazwa, szczegoly) else None
    montowania = [m for m in kontenery.montowania(szczegoly) if m["rodzaj"] in ("wolumin", "katalog")]
    opis_stanu = {"running": "działa", "restarting": "ciągle uruchamia się ponownie", "paused": "wstrzymany"}.get(status or "")
    fakty = [*fakty, ("Stan", opis_stanu or (f"zatrzymany, kod wyjścia {stan.get('ExitCode')}" if isinstance(stan.get("ExitCode"), int) else "zatrzymany"))]
    if montowania:
        opisy = [m["nazwa"] if m["rodzaj"] == "wolumin" and m["nazwa"] and len(m["nazwa"]) < 40 else (m["zrodlo"] or m["cel"]) for m in montowania]
        fakty.append(("Wolumeny i katalogi", ", ".join(opisy[:6]) + (f" i {len(opisy) - 6} innych" if len(opisy) > 6 else "")))
    ostrzezenia = []
    if dziala:
        zaczatek = "Kontener jest wstrzymany i zostanie najpierw wznowiony, a potem zatrzymany" if status == "paused" else "Kontener działa i zostanie najpierw zatrzymany"
        ostrzezenia.append(
            f"{zaczatek}: program w nim dostanie prośbę o zakończenie, a po {CZAS_NA_ZAMKNIECIE_S} sekundach zostanie zakończony siłą. "
            "Połączenia z kontenerem zostaną przerwane, a dane, których program nie zdążył zapisać, przepadną."
        )
    ostrzezenia.append("Kontener zniknie z Dockera razem z plikami zapisanymi wewnątrz niego (poza wolumenami i podłączonymi katalogami).")
    ostrzezenia.append(
        "Wolumeny i podłączone katalogi zostają na dysku serwera nietknięte."
        if montowania else "Kontener nie ma wolumenów ani podłączonych katalogów, więc nic poza nim samym nie jest usuwane."
    )
    if projekt:
        ostrzezenia.append(
            f"Kontener należy do projektu Docker Compose „{projekt}”. Kolejne wdrożenie albo `docker compose up` może utworzyć go od nowa z obrazu."
        )
    if dziala and towarzysze:
        ostrzezenia.append(f"W tym samym projekcie działają: {', '.join(towarzysze[:6])}{' i inne' if len(towarzysze) > 6 else ''}. Mogą zależeć od tego kontenera.")
    if skutek_krytyczny:
        ostrzezenia.insert(0, krytyczne.ostrzezenie(skutek_krytyczny))
    zatrzymanie = "usunięcie działającego kontenera przerywa pracę usługi w nim, a pliki zapisane tylko w nim przepadają."
    return OpisAkcji(
        f"Zatrzymać i usunąć działający kontener {nazwa} z serwera {ustawienia.serwer}?" if dziala else f"Usunąć zatrzymany kontener {nazwa} z serwera {ustawienia.serwer}?",
        ostrzezenia, "wysokie" if skutek_krytyczny or (dziala and towarzysze) else "srednie",
        skutek_krytyczny or (zatrzymanie if dziala else "usuniętego kontenera nie ma jak uruchomić, a pliki zapisane tylko w nim przepadają."), "czesciowo",
        "Kontener można utworzyć od nowa z jego obrazu (dla projektu Docker Compose poleceniem docker compose up), ale pliki zapisane wewnątrz niego przepadają. Wolumeny zostają.",
        fakty, skutek_krytyczny,
    )


def przygotuj(_: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    nazwa = cel["kontener"]
    szczegoly = _inspekcja(nazwa)
    _sprawdz_stan(akcja, nazwa, szczegoly)
    polityka = ((szczegoly.get("HostConfig") or {}).get("RestartPolicy") or {}).get("Name") or "brak"
    porty = _porty_wystawione(szczegoly)
    projekt = ((szczegoly.get("Config") or {}).get("Labels") or {}).get("com.docker.compose.project")
    fakty = [("Kontener", nazwa), ("Obraz", (szczegoly.get("Config") or {}).get("Image") or "nieznany"), ("Polityka restartu", polityka)]
    if porty:
        fakty.append(("Porty", ", ".join(porty)))
    if projekt:
        fakty.append(("Projekt", projekt))
    serwer = ustawienia.serwer
    if akcja == USUN:
        return _opis_usuniecia(ustawienia, nazwa, szczegoly, fakty, projekt, _towarzysze(nazwa, szczegoly) if _dziala(szczegoly) else [])
    if akcja == WZNOW:
        return OpisAkcji(f"Wznowić wstrzymany kontener {nazwa} na serwerze {serwer}?", ["Programy w kontenerze ruszą dokładnie od miejsca, w którym zostały wstrzymane."],
                         "niskie", "wznawia kontener wstrzymany wcześniej.", "tak", "Przycisk „Wstrzymaj” znów go wstrzyma.", fakty)
    if akcja == URUCHOM:
        return OpisAkcji(f"Uruchomić kontener {nazwa} na serwerze {serwer}?", ["Kontener ruszy z tą samą konfiguracją, z jaką został utworzony."],
                         "niskie", "uruchamia kontener zatrzymany wcześniej.", "tak", "Przycisk „Zatrzymaj” kończy jego pracę.", fakty)
    towarzysze = _towarzysze(nazwa, szczegoly)
    krytyczny = _krytyczny(nazwa, szczegoly)
    ostrzezenia = [OSTRZEZENIE_PRZERWANIA]
    if krytyczny:
        ostrzezenia.insert(0, krytyczne.ostrzezenie(SKUTEK_ZATRZYMANIA_KRYTYCZNEGO if akcja == ZATRZYMAJ else SKUTEK_RESTARTU_KRYTYCZNEGO))
    if porty:
        ostrzezenia.append("Usługi korzystające z wystawionych portów przestaną odpowiadać na czas przerwy.")
    if projekt:
        ostrzezenia.append(
            f"Kontener należy do projektu Docker Compose „{projekt}”. Ręczna zmiana jego stanu nie zmienia konfiguracji projektu: kolejne wdrożenie albo `docker compose up` może go uruchomić ponownie lub odtworzyć."
        )
    if towarzysze:
        ostrzezenia.append(f"W tym samym projekcie działają: {', '.join(towarzysze[:6])}{' i inne' if len(towarzysze) > 6 else ''}. Mogą zależeć od tego kontenera.")
    if akcja == WSTRZYMAJ:
        zamrozenie = "Programy w kontenerze zostaną zamrożone bez zamykania (zajęta pamięć zostaje), a połączenia z nim przestaną być obsługiwane do czasu wznowienia."
        ostrzezenia = [zamrozenie if w == OSTRZEZENIE_PRZERWANIA else w for w in ostrzezenia]
        return OpisAkcji(f"Wstrzymać kontener {nazwa} na serwerze {serwer}?", ostrzezenia,
                         "wysokie" if towarzysze or krytyczny else "srednie", SKUTEK_ZATRZYMANIA_KRYTYCZNEGO if krytyczny else "wstrzymanie zamraża pracę usługi w kontenerze.", "tak",
                         "Przycisk „Wznów” przywraca pracę kontenera dokładnie od miejsca wstrzymania.", fakty, SKUTEK_ZATRZYMANIA_KRYTYCZNEGO if krytyczny else None)
    if akcja == ZATRZYMAJ:
        return OpisAkcji(f"Zatrzymać kontener {nazwa} na serwerze {serwer}?", ostrzezenia + ["Po zatrzymaniu kontener nie wstanie sam, dopóki go nie uruchomisz."],
                         "wysokie" if towarzysze or krytyczny else "srednie", SKUTEK_ZATRZYMANIA_KRYTYCZNEGO if krytyczny else "zatrzymanie przerywa pracę usługi w kontenerze.", "tak",
                         "Przycisk „Uruchom” startuje kontener ponownie; dane w wolumenach zostają.", fakty, SKUTEK_ZATRZYMANIA_KRYTYCZNEGO if krytyczny else None)
    return OpisAkcji(f"Uruchomić ponownie kontener {nazwa} na serwerze {serwer}?", ostrzezenia,
                     "wysokie" if towarzysze or krytyczny else "srednie", SKUTEK_RESTARTU_KRYTYCZNEGO if krytyczny else "restart na chwilę przerywa pracę usługi w kontenerze.", "czesciowo",
                     "Kontener wraca do pracy sam po restarcie; przepada tylko to, co trzymał w pamięci.", fakty, SKUTEK_RESTARTU_KRYTYCZNEGO if krytyczny else None)


def _poczekaj(nazwa: str, gotowy: Any, limit_s: float = LIMIT_STANU_S) -> dict[str, Any]:
    koniec = time.monotonic() + limit_s
    szczegoly = _inspekcja(nazwa)
    while not gotowy(szczegoly) and time.monotonic() < koniec:
        time.sleep(ODSTEP_STANU_S)
        szczegoly = _inspekcja(nazwa)
    return szczegoly


def zdrowie(szczegoly: dict[str, Any]) -> str | None:
    """Wynik kontroli zdrowia kontenera (`healthy`, `unhealthy`, `starting`); None, gdy kontener nie ma zdefiniowanej kontroli zdrowia."""
    stan_zdrowia = (szczegoly.get("State") or {}).get("Health")
    status = stan_zdrowia.get("Status") if isinstance(stan_zdrowia, dict) else None
    return status if isinstance(status, str) and status != "none" else None


def liczba_restartow(szczegoly: dict[str, Any]) -> int:
    liczba = szczegoly.get("RestartCount")
    return liczba if isinstance(liczba, int) and not isinstance(liczba, bool) else 0


def ocen_start(nazwa: str, identyfikator: str, po: dict[str, Any], restartow_przed: int) -> tuple[dict[str, Any], str]:
    """Skutek uruchomienia albo restartu kontenera, który już działa: „działa” nie znaczy „zdrowy”.

    Z kontrolą zdrowia czeka do `LIMIT_ZDROWIA_S` na `healthy` (`unhealthy` to brak skutku, `starting` po czasie to skutek częściowy,
    a ostateczną ocenę wydaje weryfikacja odroczona). Bez kontroli zdrowia kontener musi przetrwać `STABILNOSC_BEZ_KONTROLI_S` sekund
    bez wzrostu licznika restartów. Zwraca (stan po ocenie, skutek)."""
    if zdrowie(po) is not None:
        po = _poczekaj(identyfikator, lambda s: not _dziala(s) or zdrowie(s) in ("healthy", "unhealthy"), LIMIT_ZDROWIA_S)
        if not _dziala(po):
            raise BladAkcji("blad-wykonania", f"Kontener {nazwa} wystartował, ale od razu się zatrzymał. Sprawdź jego dziennik.")
        return po, {"healthy": "ok", "unhealthy": "brak"}.get(zdrowie(po) or "", "czesciowo")
    time.sleep(STABILNOSC_BEZ_KONTROLI_S)
    po = _inspekcja(identyfikator)
    if not _dziala(po):
        raise BladAkcji("blad-wykonania", f"Kontener {nazwa} wystartował, ale od razu się zatrzymał. Sprawdź jego dziennik.")
    if _status(po) == "restarting" or liczba_restartow(po) > restartow_przed:
        return po, "brak"
    return po, "ok"


def _opis_zdrowia(po: dict[str, Any], skutek: str) -> str:
    status = zdrowie(po)
    if status is None:
        return "" if skutek == "ok" else " Kontener restartuje się ponownie, więc naprawa nie przyniosła skutku."
    return {
        "healthy": " Kontrola zdrowia przeszła.",
        "unhealthy": " Kontrola zdrowia zgłasza jednak stan „niezdrowy”, więc naprawa nie przyniosła skutku.",
    }.get(status, f" Kontrola zdrowia jeszcze trwa (kontener ma stan „{status}”); wynik pokaże weryfikacja.")


def _usun(nazwa: str, szczegoly: dict[str, Any]) -> dict[str, Any]:
    """Usuwa kontener bez wymuszenia i bez jego wolumenów: Docker odmawia, gdy kontener zdążył ruszyć. Adresem jest identyfikator
    z inspekcji, żeby usunięty był dokładnie sprawdzony kontener, a nie inny utworzony w międzyczasie pod tą samą nazwą."""
    identyfikator = szczegoly.get("Id")
    if not isinstance(identyfikator, str) or not re.fullmatch(r"[0-9a-f]{12,64}", identyfikator):
        raise BladAkcji("cel-niedozwolony", f"Docker nie podał identyfikatora kontenera {nazwa}. Usunięcie jest wstrzymane.")
    status, tresc = _zapytanie("DELETE", f"/containers/{identyfikator}?v=0&force=0&link=0", LIMIT_ZMIANY_S)
    if status == 404:
        raise BladAkcji("cel-zmienil-sie", f"Kontenera {nazwa} już nie ma na tym serwerze. Odśwież stronę.")
    if status != 204:
        przyczyna = oczysc_tekst(tresc.decode("utf-8", errors="replace"), 200)
        raise BladAkcji("blad-wykonania", f"Docker odmówił usunięcia kontenera {nazwa}. Odpowiedź: {przyczyna or 'brak opisu'}")
    if _zapytanie("GET", f"/containers/{identyfikator}/json", LIMIT_ZAPYTANIA_S)[0] != 404:
        raise BladAkcji("blad-wykonania", f"Docker przyjął polecenie, ale kontener {nazwa} nadal jest na liście. Odśwież stronę i sprawdź jego stan.")
    return {"komunikat": f"Kontener {nazwa} został usunięty. Jego wolumeny i podłączone katalogi zostały na dysku.", "szczegoly": {"kontener": nazwa}}


def _identyfikator(nazwa: str, szczegoly: dict[str, Any]) -> str:
    identyfikator = szczegoly.get("Id")
    if not isinstance(identyfikator, str) or not re.fullmatch(r"[0-9a-f]{12,64}", identyfikator):
        raise BladAkcji("cel-niedozwolony", f"Docker nie podał identyfikatora kontenera {nazwa}. Zmiana jest wstrzymana.")
    return identyfikator


def _polecenie_docker(adres: str, polecenie: str, nazwa: str | None = None) -> None:
    """Polecenie zmieniające stan kontenera (`pause`, `unpause`, `stop?t=…`); Docker odpowiada 204, a 304 oznacza, że stan już taki był."""
    status, tresc = _zapytanie("POST", f"/containers/{quote(adres, safe='')}/{polecenie}", LIMIT_ZMIANY_S)
    if status == 404:
        raise BladAkcji("cel-zmienil-sie", f"Kontenera {nazwa or adres} już nie ma na tym serwerze. Odśwież stronę.")
    if status not in (204, 304):
        przyczyna = oczysc_tekst(tresc.decode("utf-8", errors="replace"), 200)
        raise BladAkcji("blad-wykonania", f"Docker odmówił wykonania polecenia dla kontenera {nazwa or adres}. Odpowiedź: {przyczyna or 'brak opisu'}")


def _wstrzymaj_lub_wznow(nazwa: str, przed: dict[str, Any], wstrzymac: bool) -> dict[str, Any]:
    identyfikator = _identyfikator(nazwa, przed)
    _polecenie_docker(identyfikator, "pause" if wstrzymac else "unpause", nazwa)
    po = _poczekaj(identyfikator, lambda s: _wstrzymany(s) == wstrzymac)
    if _wstrzymany(po) != wstrzymac:
        raise BladAkcji("blad-wykonania", f"Kontener {nazwa} nie {'został wstrzymany' if wstrzymac else 'został wznowiony'} mimo polecenia. Sprawdź jego stan.")
    if wstrzymac:
        return {"komunikat": f"Kontener {nazwa} został wstrzymany. Przycisk „Wznów” przywróci jego pracę.", "szczegoly": {"kontener": nazwa, "stan": "paused"}}
    return {"komunikat": f"Kontener {nazwa} został wznowiony i działa.", "szczegoly": {"kontener": nazwa, "stan": "active"}}


def _usun_z_zatrzymaniem(nazwa: str, przed: dict[str, Any]) -> dict[str, Any]:
    """Usuwa kontener działający, wstrzymany albo ciągle restartowany: najpierw go zatrzymuje (wstrzymany po wznowieniu), a po upewnieniu się,
    że stoi, usuwa go jak zatrzymany, bez wolumenów. Kontener z automatycznym usuwaniem znika sam przy zatrzymaniu."""
    identyfikator = _identyfikator(nazwa, przed)
    if _wstrzymany(przed):
        _polecenie_docker(identyfikator, "unpause", nazwa)
    _polecenie_docker(identyfikator, f"stop?t={CZAS_NA_ZAMKNIECIE_S}", nazwa)
    koniec = time.monotonic() + LIMIT_STANU_S
    while True:
        status, tresc = _zapytanie("GET", f"/containers/{identyfikator}/json", LIMIT_ZAPYTANIA_S)
        if status == 404:
            return {"komunikat": f"Kontener {nazwa} został zatrzymany i zniknął sam (miał automatyczne usuwanie). Jego wolumeny i podłączone katalogi zostały na dysku.",
                    "szczegoly": {"kontener": nazwa}}
        if status != 200:
            raise BladAkcji("blad-wykonania", f"Docker odpowiedział kodem {status} na pytanie o kontener {nazwa}. Kontener mógł zostać zatrzymany, ale nie został usunięty.")
        po = json.loads(tresc)
        if not _dziala(po) and _status(po) != "restarting":
            break
        if time.monotonic() >= koniec:
            raise BladAkcji("blad-wykonania", f"Kontener {nazwa} nadal działa mimo polecenia zatrzymania, więc nie został usunięty.")
        time.sleep(ODSTEP_STANU_S)
    wynik = _usun(nazwa, po)
    return {**wynik, "komunikat": f"Kontener {nazwa} został zatrzymany i usunięty. Jego wolumeny i podłączone katalogi zostały na dysku."}


def wykonaj(_: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    nazwa = cel["kontener"]
    przed = _inspekcja(nazwa)
    _sprawdz_stan(akcja, nazwa, przed)
    if akcja == USUN:
        return _usun_z_zatrzymaniem(nazwa, przed) if _status(przed) in STANY_DZIALAJACE else _usun(nazwa, przed)
    if akcja in (WSTRZYMAJ, WZNOW):
        return _wstrzymaj_lub_wznow(nazwa, przed, akcja == WSTRZYMAJ)
    # Adresem jest identyfikator z inspekcji, jak przy usuwaniu i wstrzymaniu: nazwa mogłaby po czasie wskazywać inny kontener.
    identyfikator = _identyfikator(nazwa, przed)
    if _wstrzymany(przed):
        _polecenie_docker(identyfikator, "unpause", nazwa)
    polecenie = {URUCHOM: "start", ZATRZYMAJ: f"stop?t={CZAS_NA_ZAMKNIECIE_S}", RESTART: f"restart?t={CZAS_NA_ZAMKNIECIE_S}"}[akcja]
    _polecenie_docker(identyfikator, polecenie, nazwa)
    start_przed = (przed.get("State") or {}).get("StartedAt")
    if akcja == ZATRZYMAJ:
        po = _poczekaj(identyfikator, lambda s: not _dziala(s))
        if _dziala(po):
            raise BladAkcji("blad-wykonania", f"Kontener {nazwa} nadal działa mimo polecenia zatrzymania.")
        return {"komunikat": f"Kontener {nazwa} został zatrzymany.", "szczegoly": {"kontener": nazwa, "stan": "inactive"}}
    po = _poczekaj(identyfikator, lambda s: _dziala(s) and (akcja == URUCHOM or (s.get("State") or {}).get("StartedAt") != start_przed))
    if not _dziala(po) or (akcja == RESTART and (po.get("State") or {}).get("StartedAt") == start_przed):
        raise BladAkcji("blad-wykonania", f"Kontener {nazwa} nie wstał po poleceniu. Sprawdź jego dziennik.")
    po, skutek = ocen_start(nazwa, identyfikator, po, liczba_restartow(przed))
    slowo = "uruchomiony" if akcja == URUCHOM else "uruchomiony ponownie"
    return {
        "komunikat": f"Kontener {nazwa} został {slowo} i działa.{_opis_zdrowia(po, skutek)}",
        "szczegoly": {"kontener": nazwa, "stan": "active", "zdrowie": zdrowie(po)}, "skutek": skutek,
    }
