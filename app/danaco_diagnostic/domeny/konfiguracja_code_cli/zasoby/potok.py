"""Potok zapisu zmian konfiguracji spoza katalogu jednego miejsca: instrukcje i bloki wspólne, narzędzia MCP i programy, polityka serwera, nowe miejsce.

Kolejność (każdy krok może zakończyć się odmową bez śladu w repozytorium):
1. podgląd (`przygotuj_propozycje`): edytor buduje zmianę (`z.Zmiana`), kandydat jest składany w kopii próbnej repozytorium dla każdego dotkniętego miejsca
   tego serwera (`proba`), a polityka serwera przechodzi wdrożenie próbne; propozycja (plik 0600, ważna 30 minut) niesie pliki, znacznik wersji i różnice;
2. zapis (`zapisz`): blokada zapisu, stan repozytorium, zgodność znacznika wersji, ponowna próba kandydata, zapis plików bez dowiązań, jedno zatwierdzenie
   ze stopką `Zakres: <rodzaj>/<identyfikator>`, złożenie dotkniętych miejsc po kolei; pierwsza odmowa składania cofa całe zatwierdzenie i składa ponownie miejsca
   złożone wcześniej, więc poprzednia działająca konfiguracja zostaje;
3. publikacja i kroki dla drugiego serwera tak jak przy zmianie miejsca (`zapis.publikuj`, akcja wdrożenia na drugim serwerze).
Cofnięcie (`cofnij`) przywraca pliki sprzed zmiany, jeśli nikt ich potem nie zmieniał, tą samą drogą. Historia (`historia`) czyta zatwierdzenia ze stopką `Zakres`.
"""

import contextlib
import os
import secrets
import stat
import time
from typing import Any

from .... import config_accounts, config_hooks, config_limits, eksplorator
from .. import git_zapis
from . import instrukcje, mcp, podagenci, polityka as polityka_serwera, proba, rejestr_rodzajow, zakres as z, zmienne_danaco
from ..miejsca import nowe_miejsce, nakladka, zapis
from ..git_zapis import (
    PREFIKS_TEMATU, STOPKA_COFNIETO, STOPKA_ZAKRES, WZOR_COMMITU, blokada_zapisu, git, git_lub_blad, sprawdz_stan_repozytorium,
)
from ..miejsca.nakladka import aktualne_zlozone, roznice_plikow
from ....kontekst import BladZrodla, Kontekst, iso
from ....pliki import zapisz_atomowo, zapisz_atomowo_w_katalogu
from ....poza_sandbox import uruchom as uruchom_poza_sandbox
from ....ustawienia import Ustawienia
from ....uwierzytelnianie import BladAkcji

# Alias do fali 3: dawna nazwa modułu zapisu miejsc; testy innych pakietów podmieniają przez nią funkcje (`mock.patch.object(config_zasoby.config_zapis, …)`).
config_zapis = zapis

ETYKIETY_RODZAJOW = {
    "instrukcja": "Instrukcja miejsca", "blok": "Blok wspólny instrukcji", "mcp": "Narzędzia MCP i programy", "polityka-serwera": "Polityka serwera",
    "nowe-miejsce": "Nowe miejsce", "podagenci": "Podagenci w tle", "hook-rules": "Reguły hooków", "limits": "Limity pracy",
    "model-accounts": "Konta modelu", "dostepy": "Dostępy", "zmienne-danaco": "Zmienne Danaco",
}
DOMYSLNY_LIMIT_HISTORII = 30
MAKS_LIMIT_HISTORII = 200
MAKS_ROZMIAR_ROZNIC_B = 64 * 1024
PREFIKS_COFNIECIA = f"{PREFIKS_TEMATU}cofnięcie"
ROZDZIELNIK_REKORDU = "\x1e"
ROZDZIELNIK_POLA = "\x1f"
FORMAT = ROZDZIELNIK_REKORDU + ROZDZIELNIK_POLA.join(("%H", "%aI", "%an", "%s", "%B")) + ROZDZIELNIK_POLA


def _buduj(k: Kontekst, u: Ustawienia, zadanie: dict[str, Any], programy: dict[str, Any] | None) -> z.Zmiana:
    rodzaj = zadanie.get("rodzaj")
    modul = rejestr_rodzajow.modul_rodzaju(rodzaj)
    if modul is not None:
        return modul.zbuduj_zmiane(k, u, zadanie)
    if rodzaj == "instrukcja":
        return instrukcje.zbuduj_instrukcje(k, u, zadanie)
    if rodzaj == "blok":
        return instrukcje.zbuduj_blok(k, u, zadanie)
    if rodzaj == "mcp":
        return mcp.zbuduj_mcp(k, u, zadanie, programy)
    if rodzaj == "polityka-serwera":
        return polityka_serwera.zbuduj_polityke(k, u, zadanie)
    if rodzaj == "nowe-miejsce":
        return nowe_miejsce.zbuduj_nowe_miejsce(k, u, zadanie)
    if rodzaj == "podagenci":
        return podagenci.zbuduj_podagentow(k, u, zadanie)
    if rodzaj == "limits":
        return config_limits.zbuduj_limity(k, u, zadanie)
    if rodzaj == "hook-rules":
        return config_hooks.build_hooks(k, u, zadanie)
    if rodzaj == "model-accounts":
        return config_accounts.build_accounts(k, u, zadanie)
    if rodzaj == zmienne_danaco.RODZAJ:
        return zmienne_danaco.zbuduj_zmiane(k, u, zadanie)
    if rodzaj == "dostepy":
        # Zapas do czasu, aż składanie usługi (`usluga/kompozycja.py`) zarejestruje rodzaj „dostepy” w `rejestr_rodzajow`: moduł dostępów importuje ten potok,
        # więc do tego czasu ładuje się go dopiero w chwili użycia.
        from .... import dostepy_akcje

        return dostepy_akcje.zbuduj_zmiane(k, u, zadanie)
    raise BladAkcji("zle-zadanie", f"Rodzaj zmiany to jeden z: {', '.join(z.RODZAJE)}.")


def zakres(rodzaj: str, identyfikator: str) -> str:
    return f"{rodzaj}/{identyfikator}"


def _temat(rodzaj: str, identyfikator: str, roznice: list[dict[str, Any]]) -> str:
    etykiety = ", ".join(str(r["etykieta"]) for r in roznice[:3]) + (" i inne" if len(roznice) > 3 else "")
    return f"{PREFIKS_TEMATU}{ETYKIETY_RODZAJOW[rodzaj].lower()} {identyfikator} — {etykiety}"


def _brakujace_zrodla_kont(k: Kontekst, u: Ustawienia, pliki: dict[str, str], miejsca: list[str]) -> dict[str, str]:
    """Kopie w źródłach kont (`danaco-users-config/<konto>-config/sources/…`) plików, które składanie miejsc kont zacznie czytać po zmianie;
    brakujące i o innej treści niż plik w danaco-config (odświeżane, żeby zmiana doszła do sesji konta)."""
    wynik: dict[str, str] = {}
    for miejsce in miejsca:
        projekt, _, nazwa = miejsce.partition("/")
        konto = git_zapis.katalog_konta(projekt, nazwa)
        if not konto:
            continue
        with proba.kopia_repozytorium(u, pliki) as (kopia, _):
            for sciezka, tresc in nakladka.brakujace_zrodla(k, u, kopia / "danaco-code-cli-config", miejsce).items():
                wynik[f"{git_zapis.KATALOG_KONT}/{konto}/sources/{sciezka}"] = tresc
    for sciezka in wynik:
        z.sprawdz_sciezke("mcp", sciezka)
    return wynik


def _proba(k: Kontekst, u: Ustawienia, pliki: dict[str, str | None], kandydat: dict[str, str | None], miejsca: list[str], polityka: str | None) -> tuple[dict[str, dict[str, str]], str | None]:
    zlozone = proba.proba_miejsc(k, u, {**pliki, **kandydat}, z.lokalne(u, miejsca, {k_: v for k_, v in pliki.items() if v is not None}))
    return zlozone, (polityka_serwera.proba_wdrozenia(k, u, polityka, pliki) if polityka else None)


# --- podgląd -----------------------------------------------------------------------------------------------------------------


def przygotuj_propozycje(k: Kontekst, u: Ustawienia, zadanie: dict[str, Any], programy: dict[str, Any] | None = None, teraz: float | None = None) -> dict[str, Any]:
    teraz = teraz if teraz is not None else time.time()
    autor = zapis._autor(zadanie.get("autor"))
    zm = _buduj(k, u, zadanie, programy)
    pliki = {s: t for s, t in zm.pliki.items() if t is not None}
    if len(pliki) != len(zm.pliki):
        raise BladAkcji("cel-niedozwolony", "Panel nie usuwa plików w tej zmianie.")
    if not pliki:
        raise BladAkcji("zle-zadanie", "Zmiana niczego nie zmienia: wartości są takie same jak obecne.")
    for sciezka in pliki:
        z.sprawdz_sciezke(zm.rodzaj, sciezka)
    baza = z.wersja_plikow(u, sorted(pliki))
    lokalne = z.lokalne(u, zm.miejsca, pliki)
    dopisane = _brakujace_zrodla_kont(k, u, pliki, zm.miejsca)
    if dopisane:
        pliki.update(dopisane)
        baza = z.wersja_plikow(u, sorted(pliki))
    zlozone, wdrozenie = _proba(k, u, pliki, zm.kandydat, zm.miejsca, zm.polityka_serwera)
    identyfikator = secrets.token_hex(16)
    serwery = zm.serwery or z.serwery_miejsc(u, zm.miejsca, pliki)
    propozycja = {
        "id": identyfikator, "rodzaj": zm.rodzaj, "zakres_id": zm.identyfikator, "baza": baza, "autor": autor, "utworzono": iso(teraz), "wygasa": teraz + zapis.WAZNOSC_PROPOZYCJI_S,
        "pliki": pliki, "kandydat": {s: t for s, t in zm.kandydat.items() if t is not None}, "miejsca": zm.miejsca, "roznice": zm.roznice, "serwery": serwery,
        "polityka_serwera": zm.polityka_serwera, "temat": _temat(zm.rodzaj, zm.identyfikator, zm.roznice), "ryzyko": zm.ryzyko, "uwagi": zm.uwagi,
    }
    zapis._sprzatnij_propozycje(u, teraz)
    zapisz_atomowo(zapis._katalog_propozycji(u) / f"{identyfikator}.json", _json(propozycja), 0o600)
    roznice_zlozone = {}
    for miejsce, pliki_zlozone in zlozone.items():
        projekt, _, nazwa = miejsce.partition("/")
        roznice_zlozone[miejsce] = roznice_plikow(aktualne_zlozone(u, projekt, nazwa), pliki_zlozone)
    pierwsze = next(iter(zlozone.values()), {})
    return {
        "propozycja": identyfikator, "rodzaj": zm.rodzaj, "zakres": zm.identyfikator, "miejsca": zm.miejsca, "miejsca_sprawdzone": lokalne, "pliki_zmienione": sorted(pliki),
        "baza": baza, "autor": autor, "wygasa_s": zapis.WAZNOSC_PROPOZYCJI_S, "roznice": zm.roznice, "ryzyko": zm.ryzyko, "uwagi": zm.uwagi, "serwery": serwery,
        "roznice_zlozone": roznice_zlozone, "podglad_instrukcji": pierwsze.get("instrukcja.txt"), "wdrozenie_probne": wdrozenie,
    }


def _json(dane: Any) -> str:
    import json

    return json.dumps(dane, ensure_ascii=False)


def wczytaj_propozycje(u: Ustawienia, identyfikator: Any) -> dict[str, Any]:
    propozycja = zapis.wczytaj_propozycje(u, identyfikator)
    if propozycja.get("rodzaj") not in z.RODZAJE:
        raise BladAkcji("zle-zadanie", "To nie jest propozycja zmiany instrukcji, narzędzi, polityki ani nowego miejsca.")
    return propozycja


# --- zapis plików i zatwierdzenie ----------------------------------------------------------------------------------------------


def zapisz_pliki_repozytorium(u: Ustawienia, pliki: dict[str, str], zapisane: list[str], utworzone: list[str]) -> None:
    """Zapis plików względem korzenia `danaco-config` w katalogu otwartym raz, bez dowiązań: dowiązanie na drodze do pliku albo w miejscu pliku to odmowa.
    Brakujące katalogi są tworzone; `zapisane` i `utworzone` (ścieżki w repozytorium) rosną w trakcie, więc przy błędzie wiadomo, co wycofać."""
    with contextlib.ExitStack() as stos:
        try:
            korzen = eksplorator.otworz_katalog(stos, str(u.danaco_config.korzen), rozwin_dowiazania=False)
        except eksplorator.BladPliku as blad:
            raise BladAkcji("cel-niedozwolony", f"Repozytorium konfiguracji nie nadaje się do zapisu: {blad.komunikat}") from blad
        for sciezka, tresc in pliki.items():
            czesci = sciezka.split("/")
            deskryptor = korzen.fd
            for czlon in czesci[:-1]:
                deskryptor = zapis._otworz_podkatalog(stos, deskryptor, czlon, sciezka)
            try:
                st = os.stat(czesci[-1], dir_fd=deskryptor, follow_symlinks=False)
            except FileNotFoundError:
                st = None
            if st is not None and not stat.S_ISREG(st.st_mode):
                raise BladAkcji("cel-niedozwolony", f"Plik {sciezka} jest dowiązaniem, a nie zwykłym plikiem, więc panel go nie zmieni. Zmienia się plik, na który wskazuje.")
            zapisz_atomowo_w_katalogu(deskryptor, czesci[-1], tresc, stat.S_IMODE(st.st_mode) if st is not None else 0o644)
            zapisane.append(sciezka)
            if st is None:
                utworzone.append(sciezka)


def _zloz_miejsca(k: Kontekst, u: Ustawienia, miejsca: list[str]) -> tuple[list[str], str | None, str]:
    """Składa miejsca po kolei prawdziwym `render` (z próbą); zwraca złożone, pierwsze miejsce, które nie przeszło, i ostatnie wiersze jego wyjścia."""
    zlozone: list[str] = []
    for miejsce in miejsca:
        try:
            kod, wyjscie = uruchom_poza_sandbox(k, [str(u.danaco_config.program), "--server", u.serwer, "render", miejsce], zapis.LIMIT_ZLOZENIA_S)
        except BladZrodla as blad:
            kod, wyjscie = 1, str(blad)
        if kod != 0:
            return zlozone, miejsce, zapis.ostatnie_wiersze(wyjscie)
        zlozone.append(miejsce)
    return zlozone, None, ""


def zloz_miejsca(k: Kontekst, u: Ustawienia, miejsca: list[str]) -> tuple[list[str], str | None, str]:
    """Składa miejsca po kolei prawdziwym `render` z próbą (dla innych modułów, np. synchronizacji): (złożone, pierwsze miejsce z niepowodzeniem albo `None`, powód)."""
    return _zloz_miejsca(k, u, miejsca)


def zatwierdz_i_zloz(k: Kontekst, u: Ustawienia, rodzaj: str, identyfikator: str, pliki: dict[str, str], miejsca: list[str], temat: str, autor: str,
                     stopki: dict[str, str], kontrola: Any = None) -> dict[str, Any]:
    """Zapis plików, zatwierdzenie i złożenie dotkniętych miejsc; błąd przed zatwierdzeniem przywraca pliki, a miejsce, które nie przeszło próby, cofa całe zatwierdzenie
    i składa ponownie miejsca złożone wcześniej."""
    tozsamosc = zapis._tozsamosc(u, autor)
    zapisane: list[str] = []
    utworzone: list[str] = []
    try:
        zapisz_pliki_repozytorium(u, pliki, zapisane, utworzone)
        if kontrola is not None:
            # Kontrola zapisanych plików przed zatwierdzeniem (np. testy rejestru kluczy); odmowa przywraca pliki.
            kontrola()
        git_lub_blad(u, "add", "--", *zapisane)
        git_lub_blad(u, "commit", "-m", zapis._komunikat_zatwierdzenia(temat, autor, {STOPKA_ZAKRES: zakres(rodzaj, identyfikator), **stopki}), "--", *zapisane, tozsamosc=tozsamosc)
    except Exception:
        zapis._wycofaj_zapis(u, zapisane, utworzone)
        raise
    pelny = git_lub_blad(u, "rev-parse", "HEAD").strip()
    zlozone, niepowodzenie, powod = _zloz_miejsca(k, u, miejsca)
    if niepowodzenie is not None:
        udane, opis = zapis.odwroc_zatwierdzenie(u, pelny, f"({ETYKIETY_RODZAJOW[rodzaj].lower()} {identyfikator})", tozsamosc)
        przywrocone, _, _ = _zloz_miejsca(k, u, zlozone) if udane else ([], None, "")
        cofniete = ("Zmiana została cofnięta, a poprzednia działająca konfiguracja zostaje." + (f" Ponownie złożono: {', '.join(przywrocone)}." if przywrocone else "")
                    if udane else f"Nie udało się automatycznie cofnąć zmiany ({opis}). Cofnij ją w historii zmian.")
        raise BladAkcji("blad-wykonania", f"Miejsce {niepowodzenie} nie przeszło próby uruchomienia Code CLI po tej zmianie. Powód: {powod}. {cofniete}")
    return {"commit": pelny[:7], "pelny": pelny, "zlozone_miejsca": zlozone, "zlozono": bool(zlozone)}


def _nastepne(u: Ustawienia, rodzaj: str, miejsca: list[str], serwery: list[str], identyfikator: str, opublikowano: bool, pliki: dict[str, str | None] | None = None) -> list[dict[str, Any]]:
    wynik: list[dict[str, Any]] = []
    if rodzaj == "polityka-serwera":
        if identyfikator == u.serwer:
            wynik.append({"akcja": "wdroz-polityke-serwera", "serwer": identyfikator, "cel": {"serwer": identyfikator}})
        if opublikowano and identyfikator != u.serwer and u.sasiad(identyfikator) is not None:
            wynik.append({"akcja": "wdroz-polityke-serwera", "serwer": identyfikator, "cel": {"serwer": identyfikator}})
        return wynik
    if rodzaj == "dostepy":
        # Skutki w systemie wdraża każdy serwer osobno: najpierw ten, drugi dopiero po publikacji (pobiera zmianę pierwszym krokiem wdrożenia).
        return [{"akcja": "wdroz-dostepy", "serwer": s, "cel": {}, "tekst": f"Wdróż dostępy na {s}"}
                for s in [u.serwer, *[x for x in serwery if x != u.serwer]] if s == u.serwer or (opublikowano and u.sasiad(s) is not None)]
    if rodzaj == zmienne_danaco.RODZAJ:
        # Krok na każdym serwerze (pobranie zmiany i danaco-code-cli apply-variables) rusza sam po zapisie (`_po_zapisie`); tu zostaje ponowienie, wysyłane
        # przez ten serwer (`przez`), który przekazuje je drugiemu kanałem panelu i zapisuje wynik (alarm braku połączenia).
        return [{"akcja": "zastosuj-zmienne-danaco", "serwer": s, "przez": u.serwer, "cel": {"serwer": s}, "tekst": f"Zastosuj zmienne na {s}"}
                for s in [u.serwer, *[x for x in serwery if x != u.serwer]] if s == u.serwer or (opublikowano and u.sasiad(s) is not None)]
    if not opublikowano:
        return wynik
    if rodzaj in ("podagenci", "hook-rules", "limits"):
        # Plik nie jest wejściem składania: drugi serwer pobiera zmianę akcją wdrożenia jednego miejsca podagenta (jego złożenie od pliku nie zależy).
        miejsce = podagenci.miejsce_pobrania(u)
        etykieta = {"hook-rules": "reguły hooków", "limits": "limity"}.get(rodzaj, "podagentów")
        return [{"akcja": "wdroz-konfiguracje-miejsca", "serwer": s, "cel": {"miejsce": miejsce}, "tekst": f"Pobierz {etykieta} na {s}"}
                for s in serwery if miejsce and s != u.serwer and u.sasiad(s) is not None]
    for serwer in serwery:
        if serwer == u.serwer or u.sasiad(serwer) is None:
            continue
        for miejsce in miejsca:
            if serwer in z.serwery_miejsc(u, [miejsce], pliki):
                wynik.append({"akcja": "wdroz-konfiguracje-miejsca", "serwer": serwer, "cel": {"miejsce": miejsce}})
    return wynik


def _wynik(u: Ustawienia, rodzaj: str, identyfikator: str, zatwierdzenie: dict[str, Any], miejsca: list[str], serwery: list[str], roznice: list[dict[str, Any]],
           pliki: dict[str, str | None] | None = None) -> dict[str, Any]:
    publikacja = zapis.publikuj(u)
    etykieta = ETYKIETY_RODZAJOW[rodzaj].lower()
    komunikat = f"Zapisano zmianę ({etykieta} {identyfikator}, zatwierdzenie {zatwierdzenie['commit']})"
    if zatwierdzenie["zlozone_miejsca"]:
        komunikat += f" i sprawdzono ją próbą uruchomienia Code CLI w miejscach: {', '.join(zatwierdzenie['zlozone_miejsca'])}."
    elif rodzaj == "podagenci":
        komunikat += ". Serwer MCP danaco-agents czyta ją przy każdym uruchomieniu podagenta, więc działa od razu na tym serwerze."
    elif rodzaj == "limits":
        komunikat += ". Hook limitów pracy czyta limity przy starcie sesji, więc nowe wartości dostanie następna sesja."
    elif rodzaj == "hook-rules":
        komunikat += ". Program reguł hooków (hook_rules.py) czyta plik przy każdym zdarzeniu, więc zmiana działa od następnego zdarzenia na tym serwerze."
    elif rodzaj == zmienne_danaco.RODZAJ:
        komunikat += ". Programy Code CLI czytają zmienne przy każdym uruchomieniu, a skutki w systemie (jednostki, ponowne uruchomienia z pola „wykonanie”) wykonuje danaco-code-cli apply-variables."
    elif rodzaj == "dostepy":
        komunikat += ". Na serwerach nic się jeszcze nie zmieniło: skutki wdraża akcja „Wdróż dostępy”, osobno na każdym serwerze."
    else:
        komunikat += ". Żadne miejsce nie działa na tym serwerze, więc próba nastąpi przy wdrożeniu na drugim."
    if not publikacja["opublikowano"]:
        komunikat += f" Nie wysłano jej do repozytorium zdalnego, więc drugi serwer jej nie dostał: {publikacja['powod']}"
    nastepne = _nastepne(u, rodzaj, miejsca, serwery, identyfikator, publikacja["opublikowano"], pliki)
    return {"komunikat": komunikat, "szczegoly": {**zatwierdzenie, **publikacja, "roznice": roznice, "nastepne": nastepne}}


# --- zapis -------------------------------------------------------------------------------------------------------------------


def zapisz(k: Kontekst, u: Ustawienia, cel: dict[str, Any]) -> dict[str, Any]:
    propozycja = wczytaj_propozycje(u, cel["propozycja"])
    if zakres(propozycja["rodzaj"], propozycja["zakres_id"]) != cel["zakres"]:
        raise BladAkcji("zle-zadanie", "Propozycja dotyczy innej zmiany niż w żądaniu.")
    pliki: dict[str, str] = propozycja["pliki"]
    for sciezka in pliki:
        z.sprawdz_sciezke(propozycja["rodzaj"], sciezka)
    with blokada_zapisu(u):
        sprawdz_stan_repozytorium(u, "", sciezki=sorted(pliki))
        if z.wersja_plikow(u, sorted(pliki)) != propozycja["baza"]:
            raise BladAkcji("cel-zmienil-sie", "Pliki tej zmiany zmieniły się od przygotowania podglądu. Przygotuj podgląd ponownie.")
        lokalne = z.lokalne(u, propozycja["miejsca"], pliki)
        _proba(k, u, pliki, propozycja.get("kandydat") or {}, propozycja["miejsca"], propozycja.get("polityka_serwera"))
        zatwierdzenie = zatwierdz_i_zloz(k, u, propozycja["rodzaj"], propozycja["zakres_id"], pliki, lokalne, propozycja["temat"], propozycja["autor"], {})
        zapis.usun_propozycje(u, propozycja["id"])
        wynik = _wynik(u, propozycja["rodzaj"], propozycja["zakres_id"], zatwierdzenie, propozycja["miejsca"], propozycja["serwery"], propozycja["roznice"], pliki)
    # Poza blokadą zapisu: krok zastosowania na tym serwerze bierze ją sam (pobranie zmiany na drugim serwerze).
    return _po_zapisie(k, u, propozycja["rodzaj"], wynik)


def _po_zapisie(k: Kontekst, u: Ustawienia, rodzaj: str, wynik: dict[str, Any]) -> dict[str, Any]:
    """Zmienne Danaco (skutek wykonuje się sam, od razu na obu serwerach): po zatwierdzeniu i publikacji krok
    `zastosuj-zmienne-danaco` rusza bez osobnego kliknięcia — najpierw ten serwer, potem drugi kanałem panelu. Wynik każdego serwera trafia do okna
    (`wiersze`, `szczegoly.zastosowanie`), nieudany — do alarmu, a krok „następny” zostaje tylko dla serwerów, na których się nie udało."""
    if rodzaj != zmienne_danaco.RODZAJ:
        return wynik
    szczegoly = wynik["szczegoly"]
    wyniki = zmienne_danaco.zastosuj_na_serwerach(k, u, bool(szczegoly.get("opublikowano")))
    nieudane = sorted(w["serwer"] for w in wyniki if w["stan"] != "ok")
    szczegoly["zastosowanie"] = wyniki
    szczegoly["nastepne"] = [n for n in szczegoly.get("nastepne") or [] if n.get("akcja") != zmienne_danaco.AKCJA_ZASTOSOWANIA or n.get("serwer") in nieudane]
    opisy = {"ok": "zastosowano", "blad": "NIE zastosowano", "pominiety": "pominięto"}
    wynik["wiersze"] = ([f"{w['serwer']}: {opisy.get(w['stan'], w['stan'])} — {w['komunikat']}" for w in wyniki]
                        + [x for w in wyniki for x in w.get("wiersze") or []])[:60]
    wynik["komunikat"] += (" Zastosowano od razu na obu serwerach." if not nieudane else
                           f" Zastosowanie nie powiodło się albo zostało pominięte na: {', '.join(nieudane)} (alarm; ponów krokiem „Zastosuj zmienne”).")
    return wynik


# --- historia i cofanie -------------------------------------------------------------------------------------------------------


def miejsca_zakresu(u: Ustawienia, rodzaj: str, identyfikator: str) -> list[str]:
    """Miejsca składane po zmianie zakresu (do cofnięcia): miejsce zmiany, czytelnicy bloku albo miejsca przejmujące politykę serwera."""
    if rodzaj in ("instrukcja", "mcp"):
        return [identyfikator]
    if rodzaj == "blok":
        blok = next((b for b in instrukcje.lista_blokow(u)["bloki"] if b["nazwa"] == identyfikator), None)
        return list(blok["miejsca"]) if blok else []
    if rodzaj == "polityka-serwera":
        return polityka_serwera._miejsca_polityki(u, identyfikator) if identyfikator == u.serwer else []
    return []


def _stopki(tresc: str) -> dict[str, str]:
    import re

    return dict(re.findall(r"^([A-Za-z-]+): (.+)$", tresc, re.MULTILINE))


def _rekord(blok: str) -> dict[str, Any] | None:
    czesci = blok.split(ROZDZIELNIK_POLA)
    if len(czesci) < 6:
        return None
    pelny, czas, nazwa, temat, tresc, pliki = czesci[0].strip(), czesci[1], czesci[2], czesci[3], czesci[4], czesci[5]
    stopki = _stopki(tresc)
    zmienil = stopki.get("Zmienil")
    return {
        "commit": pelny[:7], "pelny": pelny, "czas": czas, "temat": temat, "nazwa_autora": nazwa, "autor": zmienil if zmienil in ("wlasciciel", "agent") else "poza-panelem",
        "zakres": stopki.get(STOPKA_ZAKRES), "pliki": [p for p in pliki.splitlines() if p.strip()], "z_panelu": temat.startswith(PREFIKS_TEMATU), "cofnieto_commit": stopki.get(STOPKA_COFNIETO),
    }


def historia(u: Ustawienia, parametry: dict[str, Any] | None) -> dict[str, Any]:
    """Zmiany zakresów spoza miejsc (zatwierdzenia panelu ze stopką `Zakres` oraz zmiany instrukcji i polityki zrobione poza panelem), najnowsze pierwsze."""
    parametry = parametry or {}
    limit = parametry.get("limit", DOMYSLNY_LIMIT_HISTORII)
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAKS_LIMIT_HISTORII:
        raise BladAkcji("zle-zadanie", f"Limit musi być liczbą od 1 do {MAKS_LIMIT_HISTORII}.")
    if not (u.danaco_config.korzen / ".git").exists():
        return {"zmiany": []}
    sciezki = [z.KATALOG_PROMPT, f"{z.KATALOG_CODE_CLI}/managed", z.rejestr.katalog_mcp(u).name]
    rekordy: dict[str, dict[str, Any]] = {}
    utworzone: dict[str, list[str]] = {}
    for argumenty, literalne in (
        (("--grep", f"^{STOPKA_ZAKRES}: ", "--", "."), False),
        (("--", *sciezki), True),
    ):
        wyjscie = git_lub_blad(u, "log", f"--max-count={limit}", f"--format={FORMAT}", "--name-only", *argumenty, wzorce_literalne=literalne)
        for blok in wyjscie.split(ROZDZIELNIK_REKORDU):
            rekord = _rekord(blok) if blok.strip() else None
            if rekord is not None:
                rekordy[rekord["pelny"]] = rekord
        # Pliki, które zatwierdzenia z tego zakresu utworzyły (nie tylko zmieniły): cofnięcie musiałoby je usunąć, a panel plików nie usuwa,
        # więc przycisk „Cofnij” ma być nieaktywny z tym samym powodem, z jakim odmawia `_sprawdz_cofalnosc`.
        wyjscie = git_lub_blad(u, "log", f"--max-count={limit}", "--diff-filter=A", f"--format={ROZDZIELNIK_REKORDU}%H", "--name-only", *argumenty, wzorce_literalne=literalne)
        for blok in wyjscie.split(ROZDZIELNIK_REKORDU):
            wiersze = [w.strip() for w in blok.splitlines() if w.strip()]
            if wiersze:
                utworzone[wiersze[0]] = wiersze[1:]
    lista = sorted(rekordy.values(), key=lambda r: r["czas"], reverse=True)[:limit]
    cofniete = _cofniete(u)
    for r in lista:
        r["cofniete"] = r["pelny"] in cofniete
        r["utworzone"] = utworzone.get(r["pelny"], [])
        r["mozna_cofnac"], r["powod_blokady"] = _mozna_cofnac(r)
    return {"zmiany": lista}


def _cofniete(u: Ustawienia) -> set[str]:
    import re

    wyjscie = git_lub_blad(u, "log", "--max-count=500", f"--grep=^{STOPKA_COFNIETO}: ", "--format=%B", "HEAD")
    return {m.group(1) for m in re.finditer(rf"^{STOPKA_COFNIETO}: ([0-9a-f]{{40}})$", wyjscie, re.MULTILINE)}


def _mozna_cofnac(rekord: dict[str, Any]) -> tuple[bool, str | None]:
    if not rekord["zakres"]:
        return False, "zmiana została zrobiona poza panelem"
    if rekord["cofniete"]:
        return False, "zmiana została już cofnięta"
    if rekord["cofnieto_commit"]:
        return False, "to zatwierdzenie samo cofa inną zmianę"
    if rekord["zakres"].startswith("nowe-miejsce/"):
        return False, "założenia miejsca panel nie cofa (usuwanie wymaga osobnej zgody)"
    if rekord.get("utworzone"):
        return False, _powod_utworzonych(rekord["utworzone"])
    return True, None


def _powod_utworzonych(utworzone: list[str]) -> str:
    """Powód, dla którego zmiany tworzącej plik panel nie cofa (ten sam w historii i w odmowie cofnięcia)."""
    return f"zmiana utworzyła plik {', '.join(p.rsplit('/', 1)[-1] for p in utworzone)}, a panel nie usuwa plików (poprzednią treść wprowadź ręcznie w oknie edycji)"


def zmiana(u: Ustawienia, commit: Any) -> dict[str, Any]:
    """Jedno zatwierdzenie zakresu z różnicami plików (tekst unified diff przycięty do 64 KB)."""
    if not isinstance(commit, str) or not WZOR_COMMITU.match(commit):
        raise BladAkcji("zle-zadanie", "Zatwierdzenie trzeba wskazać skrótem (7–40 znaków szesnastkowych).")
    wyjscie = git_lub_blad(u, "show", "--no-color", "--no-ext-diff", "--no-textconv", f"--format={FORMAT}", "--name-only", commit, wzorce_literalne=False)
    rekord = _rekord(wyjscie.split(ROZDZIELNIK_REKORDU)[-1])
    if rekord is None or not rekord["pliki"]:
        raise BladAkcji("cel-zmienil-sie", "To zatwierdzenie nie zmienia plików albo nie istnieje.")
    roznice = git_lub_blad(u, "show", "--no-color", "--no-ext-diff", "--no-textconv", "--format=", "--patch", rekord["pelny"], "--", *rekord["pliki"])
    przyciete = len(roznice.encode("utf-8")) > MAKS_ROZMIAR_ROZNIC_B
    return {**rekord, "roznice": roznice.encode("utf-8")[:MAKS_ROZMIAR_ROZNIC_B].decode("utf-8", errors="ignore"), "przyciete": przyciete}


def zakres_zatwierdzenia(u: Ustawienia, commit: Any) -> str | None:
    """Zakres (`rodzaj/identyfikator`) zatwierdzenia ze stopką `Zakres`; `None`, gdy to zatwierdzenie zmiany miejsca albo spoza panelu."""
    if not isinstance(commit, str) or not WZOR_COMMITU.match(commit):
        return None
    kod, wyjscie = git(u, "log", "-1", "--format=%B", commit)
    return _stopki(wyjscie).get(STOPKA_ZAKRES) if kod == 0 else None


def _sprawdz_cofalnosc(u: Ustawienia, commit: str) -> tuple[str, str, str, list[str], str]:
    zakres_pelny = zakres_zatwierdzenia(u, commit)
    if zakres_pelny is None:
        raise BladAkcji("cel-niedozwolony", "To zatwierdzenie nie jest zmianą zakresu z panelu.")
    rodzaj, _, identyfikator = zakres_pelny.partition("/")
    if rodzaj not in z.RODZAJE:
        raise BladAkcji("cel-niedozwolony", "Nieznany rodzaj zmiany w tym zatwierdzeniu.")
    pelny = git_lub_blad(u, "rev-parse", "--verify", "--quiet", f"{commit}^{{commit}}").strip()
    if git(u, "merge-base", "--is-ancestor", pelny, "HEAD")[0] != 0:
        raise BladAkcji("cel-niedozwolony", "To zatwierdzenie nie należy do bieżącej gałęzi konfiguracji.")
    rodzice = git_lub_blad(u, "rev-list", "--parents", "-n", "1", pelny).split()
    if len(rodzice) != 2:
        raise BladAkcji("cel-niedozwolony", "Cofnąć można tylko zwykłe zatwierdzenie (nie scalenie i nie pierwsze w historii).")
    temat = git_lub_blad(u, "log", "-1", "--format=%s", pelny).strip()
    if rodzaj == "nowe-miejsce":
        raise BladAkcji("cel-niedozwolony", "Założenia miejsca panel nie cofa: usuwanie plików wymaga osobnej zgody właściciela.")
    if temat.startswith(PREFIKS_COFNIECIA):
        raise BladAkcji("cel-niedozwolony", "To zatwierdzenie samo cofa inną zmianę. Aby ją przywrócić, zapisz zmianę ponownie.")
    if git_lub_blad(u, "log", "--format=%H", f"--grep=^{STOPKA_COFNIETO}: {pelny}", "HEAD").split():
        raise BladAkcji("cel-niedozwolony", "Ta zmiana została już cofnięta.")
    pliki = [p for p in git_lub_blad(u, "diff-tree", "--no-commit-id", "--name-only", "-r", pelny).splitlines() if p]
    utworzone = [p for p in git_lub_blad(u, "diff-tree", "--no-commit-id", "--name-only", "-r", "--diff-filter=A", pelny).splitlines() if p]
    if utworzone:
        raise BladAkcji("cel-niedozwolony", f"Ta {_powod_utworzonych(utworzone)}.")
    for sciezka in pliki:
        z.sprawdz_sciezke(rodzaj, sciezka)
    pozniej = git_lub_blad(u, "diff", "--name-only", pelny, "HEAD", "--", *pliki).split()
    if pozniej:
        raise BladAkcji("cel-niedozwolony", f"Po tej zmianie ktoś zmienił te same pliki ({', '.join(p.rsplit('/', 1)[-1] for p in pozniej[:3])}), więc nie da się jej cofnąć bez utraty późniejszych zmian.")
    return pelny, rodzaj, identyfikator, pliki, temat


def opis_cofniecia(u: Ustawienia, commit: Any) -> dict[str, Any]:
    pelny, rodzaj, identyfikator, pliki, temat = _sprawdz_cofalnosc(u, commit)
    return {"commit": pelny[:7], "pelny": pelny, "rodzaj": rodzaj, "zakres": identyfikator, "pliki": pliki, "temat": temat, "miejsca": miejsca_zakresu(u, rodzaj, identyfikator)}


def cofnij(k: Kontekst, u: Ustawienia, cel: dict[str, Any]) -> dict[str, Any]:
    with blokada_zapisu(u):
        pelny, rodzaj, identyfikator, pliki, temat = _sprawdz_cofalnosc(u, cel["commit"])
        sprawdz_stan_repozytorium(u, "", sciezki=pliki)
        nowe: dict[str, str] = {}
        for sciezka in pliki:
            kod, wyjscie = git(u, "show", f"{pelny}^:{sciezka}")
            if kod != 0:
                raise BladAkcji("cel-niedozwolony", f"Nie udało się odczytać poprzedniej treści pliku {sciezka}.")
            nowe[sciezka] = wyjscie
        miejsca = miejsca_zakresu(u, rodzaj, identyfikator)
        lokalne = z.lokalne(u, miejsca, nowe)
        kandydat: dict[str, str | None] = {}
        if rodzaj == "blok":
            for b in instrukcje.lista_blokow(u)["bloki"]:
                if b["nazwa"] == identyfikator and b["typ"] == "dowiazanie" and b["cel"] in nowe:
                    kandydat[b["sciezka"]] = nowe[b["cel"]]
        _proba(k, u, nowe, kandydat, miejsca, identyfikator if rodzaj == "polityka-serwera" else None)
        tytul = f"{PREFIKS_COFNIECIA} zmiany {pelny[:7]} ({ETYKIETY_RODZAJOW[rodzaj].lower()} {identyfikator})"
        zatwierdzenie = zatwierdz_i_zloz(k, u, rodzaj, identyfikator, nowe, lokalne, tytul, "wlasciciel", {STOPKA_COFNIETO: pelny})
        wynik = _wynik(u, rodzaj, identyfikator, zatwierdzenie, miejsca, z.serwery_miejsc(u, miejsca) if rodzaj != "polityka-serwera" else [identyfikator], [], nowe)
        wynik["komunikat"] = f"Cofnięto zmianę {pelny[:7]} ({temat}). " + wynik["komunikat"]
    return _po_zapisie(k, u, rodzaj, wynik)


# --- stan publikacji -----------------------------------------------------------------------------------------------------------


def _liczba_zatwierdzen(u: Ustawienia, zakres_git: str) -> int | None:
    try:
        kod, wyjscie = git(u, "rev-list", "--count", zakres_git)
    except BladZrodla:
        return None
    return int(wyjscie.strip()) if kod == 0 and wyjscie.strip().isdigit() else None


def stan_publikacji(u: Ustawienia) -> dict[str, Any]:
    """Czy zmiany z panelu mogą dotrzeć na drugi serwer: ustawienia publikacji, zgodność tego klonu z repozytorium zdalnym (zatwierdzenia przed i za) oraz
    niewysłane zatwierdzenia spoza panelu. Powody są po polsku i opisują, co blokuje wysłanie (bez poleceń do terminala)."""
    publikacja = u.danaco_config.publikacja
    zdalna = f"{publikacja.zdalne}/{publikacja.galaz}"
    przed, za = _liczba_zatwierdzen(u, f"{zdalna}..HEAD"), _liczba_zatwierdzen(u, f"HEAD..{zdalna}")
    cudze = zapis._cudze_niewyslane(u)
    powody = []
    if not publikacja.wlaczona:
        powody.append("Publikacja jest wyłączona w ustawieniach usługi.")
    elif not publikacja.poswiadczenia:
        powody.append("Brak poświadczeń do wysyłania zmian (ustawienie klucz_ssh albo gh_config_dir).")
    if za:
        powody.append(f"Repozytorium zdalne ma {za} nowszych zatwierdzeń niż ten serwer, więc wysłanie zostałoby odrzucone.")
    if cudze:
        powody.append(f"Wśród niewysłanych zatwierdzeń jest {len(cudze)} spoza panelu, których panel nie wysyła.")
    if przed is None or za is None:
        powody.append("Nie da się porównać tego serwera z repozytorium zdalnym (brak lokalnej kopii gałęzi zdalnej).")
    return {
        "serwer": u.serwer, "serwer_zapisu": u.serwer_akcji, "ten_serwer_zapisuje": u.serwer_wydaje_polecenia, "wlaczona": publikacja.wlaczona, "zdalne": publikacja.zdalne,
        "galaz": publikacja.galaz, "poswiadczenia": publikacja.poswiadczenia, "przed": przed, "za": za, "cudze_niewyslane": len(cudze), "powody": powody,
        "gotowa": publikacja.wlaczona and publikacja.poswiadczenia and not za and not cudze and przed is not None,
    }
