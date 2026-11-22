# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Potok zapisu zmian konfiguracji spoza katalogu jednego miejsca: instrukcje i bloki wspólne, narzędzia MCP i programy, polityka serwera, nowe miejsce.

Kolejność (każdy krok może zakończyć się odmową bez śladu w repozytorium):
1. podgląd (`przygotuj_propozycje`): edytor buduje zmianę (`config_zakres.Zmiana`), kandydat jest składany w kopii próbnej repozytorium dla każdego dotkniętego miejsca
   tego serwera (`config_proba`), a polityka serwera przechodzi wdrożenie próbne; propozycja (plik 0600, ważna 30 minut) niesie pliki, znacznik wersji i różnice;
2. zapis (`zapisz`): blokada zapisu, stan repozytorium, zgodność znacznika wersji, ponowna próba kandydata, zapis plików bez dowiązań, jedno zatwierdzenie
   ze stopką `Zakres: <rodzaj>/<identyfikator>`, złożenie dotkniętych miejsc po kolei; pierwsza odmowa składania cofa całe zatwierdzenie i składa ponownie miejsca
   złożone wcześniej, więc poprzednia działająca konfiguracja zostaje;
3. publikacja i kroki dla drugiego serwera tak jak przy zmianie miejsca (`config_zapis.publikuj`, akcja wdrożenia na drugim serwerze).
Cofnięcie (`cofnij`) przywraca pliki sprzed zmiany, jeśli nikt ich potem nie zmieniał, tą samą drogą. Historia (`historia`) czyta zatwierdzenia ze stopką `Zakres`.
"""

import contextlib
import os
import secrets
import stat
import time
from typing import Any

from . import config_account_write, config_accounts, config_git, config_hooks, config_layer_blocks, config_system_prompts as config_instrukcje, config_limits, config_mcp, config_new_profile as config_nowe_miejsce, config_subagents as config_podagenci, config_policy as config_polityka, config_trial_repository as config_proba, config_scope as z, config_write as config_zapis, config_danaco_variables as config_zmienne_danaco, explorer as eksplorator
from .config_git import (
    PREFIKS_TEMATU, STOPKA_COFNIETO, STOPKA_ZAKRES, WZOR_COMMITU, blokada_zapisu, git, git_lub_blad, sprawdz_stan_repozytorium,
)
from .config_overlay import aktualne_zlozone, roznice_plikow
from .context import BladZrodla, Kontekst, iso
from .files import zapisz_atomowo, zapisz_atomowo_w_katalogu
from .outside_sandbox import uruchom as uruchom_poza_sandbox
from .settings import Ustawienia
from .authentication import BladAkcji

ETYKIETY_RODZAJOW = {
    "instrukcja": "Instrukcja miejsca", "blok": "Blok wspólny instrukcji", "blok-warstwy": "Blok warstwy konta", "mcp": "Narzędzia MCP i programy", "polityka-serwera": "Polityka serwera",
    "nowe-miejsce": "Nowe miejsce", "podagenci": "Podagenci w tle", "hook-rules": "Reguły hooków", "limits": "Limity pracy",
    "timeout-accounts": "Konta modelu", "dostepy": "Dostępy", "zmienne-danaco": "Zmienne Danaco",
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
    if rodzaj == "instrukcja":
        return config_instrukcje.zbuduj_instrukcje(k, u, zadanie)
    if rodzaj == "blok":
        return config_instrukcje.zbuduj_blok(k, u, zadanie)
    if rodzaj == config_layer_blocks.KIND:
        return config_layer_blocks.zbuduj_blok_warstwy(k, u, zadanie)
    if rodzaj == "mcp":
        return config_mcp.zbuduj_mcp(k, u, zadanie, programy)
    if rodzaj == "polityka-serwera":
        return config_polityka.zbuduj_polityke(k, u, zadanie)
    if rodzaj == "nowe-miejsce":
        return config_nowe_miejsce.zbuduj_nowe_miejsce(k, u, zadanie)
    if rodzaj == "podagenci":
        return config_podagenci.zbuduj_podagentow(k, u, zadanie)
    if rodzaj == "limits":
        return config_limits.zbuduj_limity(k, u, zadanie)
    if rodzaj == "hook-rules":
        return config_hooks.build_hooks(k, u, zadanie)
    if rodzaj == "timeout-accounts":
        return config_accounts.build_accounts(k, u, zadanie)
    if rodzaj == config_zmienne_danaco.RODZAJ:
        return config_zmienne_danaco.zbuduj_zmiane(k, u, zadanie)
    if rodzaj == "dostepy":
        from . import accesses_actions as dostepy_akcje  # dostepy_akcje korzysta z potoku tego modułu

        return dostepy_akcje.zbuduj_zmiane(k, u, zadanie)
    raise BladAkcji("zle-zadanie", f"Rodzaj zmiany to jeden z: {', '.join(z.RODZAJE)}.")


def zakres(rodzaj: str, identyfikator: str) -> str:
    return f"{rodzaj}/{identyfikator}"


def _temat(rodzaj: str, identyfikator: str, roznice: list[dict[str, Any]]) -> str:
    etykiety = ", ".join(str(r["etykieta"]) for r in roznice[:3]) + (" i inne" if len(roznice) > 3 else "")
    return f"{PREFIKS_TEMATU}{ETYKIETY_RODZAJOW[rodzaj].lower()} {identyfikator} — {etykiety}"


def _account_places(u: Ustawienia, places: list[str], candidate_files: dict[str, str | None]) -> dict[str, str]:
    """Miejsca z listy leżące w obecnym układzie kont: identyfikator → katalog konta względem `danaco-users-config`. Miejsce zakładane tą zmianą
    wskazuje jego `account.json` w `candidate_files`."""
    config_git.odswiez_konta(u.danaco_config.korzen)
    result = {}
    for place in places:
        project, _, name = place.partition("/")
        directory = config_account_write.account_directory(u, project, name) or z.candidate_directory(candidate_files, place)
        if directory:
            result[place] = directory
    return result


def _proba(k: Kontekst, u: Ustawienia, pliki: dict[str, str | None], kandydat: dict[str, str | None], miejsca: list[str], polityka: str | None) -> tuple[dict[str, dict[str, str]], str | None]:
    """Próba kandydata: konta w obecnym układzie przechodzą walidator źródeł na kopii próbnej (`check_scope`), miejsca dawnego układu składanie w kopii
    repozytorium. Wynik: pliki do porównania z obecnymi (konto: pliki kandydata konta względem jego katalogu) i wiersz wdrożenia próbnego polityki."""
    candidates = {**pliki, **kandydat}
    lokalne = z.lokalne(u, miejsca, {k_: v for k_, v in pliki.items() if v is not None})
    accounts = _account_places(u, lokalne, candidates)
    zlozone = config_proba.proba_miejsc(k, u, candidates, [m for m in lokalne if m not in accounts])
    config_account_write.check_scope(k, u, sorted(set(accounts.values())), candidates)
    for place, directory in accounts.items():
        prefix = f"{config_git.KATALOG_KONT}/{directory}/"
        zlozone[place] = {p.removeprefix(prefix): t for p, t in candidates.items() if p.startswith(prefix) and t is not None}
    return zlozone, (config_polityka.proba_wdrozenia(k, u, polityka, pliki) if polityka else None)


# --- podgląd -----------------------------------------------------------------------------------------------------------------


def przygotuj_propozycje(k: Kontekst, u: Ustawienia, zadanie: dict[str, Any], programy: dict[str, Any] | None = None, teraz: float | None = None) -> dict[str, Any]:
    teraz = teraz if teraz is not None else time.time()
    autor = config_zapis._autor(zadanie.get("autor"))
    zm = _buduj(k, u, zadanie, programy)
    if zm.rodzaj == config_layer_blocks.KIND:
        pliki = dict(zm.pliki)  # zachowaj None (usunięcia) dla przełącznika wariantu bloku warstwy; ścieżki sprawdza `sprawdz_sciezke` niżej
    else:
        pliki = {s: t for s, t in zm.pliki.items() if t is not None}
        if len(pliki) != len(zm.pliki):
            raise BladAkcji("cel-niedozwolony", "Panel nie usuwa plików w tej zmianie.")
    if not pliki:
        raise BladAkcji("zle-zadanie", "Zmiana niczego nie zmienia: wartości są takie same jak obecne.")
    for sciezka in pliki:
        z.sprawdz_sciezke(zm.rodzaj, sciezka)
    baza = z.wersja_plikow(u, sorted(pliki))
    lokalne = z.lokalne(u, zm.miejsca, pliki)
    zlozone, wdrozenie = _proba(k, u, pliki, zm.kandydat, zm.miejsca, zm.polityka_serwera)
    identyfikator = secrets.token_hex(16)
    serwery = zm.serwery or z.serwery_miejsc(u, zm.miejsca, pliki)
    propozycja = {
        "id": identyfikator, "rodzaj": zm.rodzaj, "zakres_id": zm.identyfikator, "baza": baza, "autor": autor, "utworzono": iso(teraz), "wygasa": teraz + config_zapis.WAZNOSC_PROPOZYCJI_S,
        "pliki": pliki, "kandydat": {s: t for s, t in zm.kandydat.items() if t is not None}, "miejsca": zm.miejsca, "roznice": zm.roznice, "serwery": serwery,
        "polityka_serwera": zm.polityka_serwera, "temat": _temat(zm.rodzaj, zm.identyfikator, zm.roznice), "ryzyko": zm.ryzyko, "uwagi": zm.uwagi,
    }
    config_zapis._sprzatnij_propozycje(u, teraz)
    zapisz_atomowo(config_zapis._katalog_propozycji(u) / f"{identyfikator}.json", _json(propozycja), 0o600)
    roznice_zlozone = {}
    accounts = _account_places(u, list(zlozone), {**pliki, **zm.kandydat})
    for miejsce, pliki_zlozone in zlozone.items():
        projekt, _, nazwa = miejsce.partition("/")
        obecne = config_account_write.current_files(u, accounts[miejsce], sorted(pliki_zlozone)) if miejsce in accounts else aktualne_zlozone(u, projekt, nazwa)
        roznice_zlozone[miejsce] = roznice_plikow(obecne, pliki_zlozone)
    pierwsze = next(iter(zlozone.values()), {})
    if accounts and zm.rodzaj == "instrukcja":
        # Konto nie ma złożonego pliku instrukcji bez renderu: podgląd pokazuje nową treść pliku podstawy.
        pierwsze = {"instructions.txt": next((t for p, t in pliki.items() if p.startswith(f"{z.KATALOG_PROMPT}/") and p.endswith(".md")), None)}
    return {
        "propozycja": identyfikator, "rodzaj": zm.rodzaj, "zakres": zm.identyfikator, "miejsca": zm.miejsca, "miejsca_sprawdzone": lokalne, "pliki_zmienione": sorted(pliki),
        "baza": baza, "autor": autor, "wygasa_s": config_zapis.WAZNOSC_PROPOZYCJI_S, "roznice": zm.roznice, "ryzyko": zm.ryzyko, "uwagi": zm.uwagi, "serwery": serwery,
        "roznice_zlozone": roznice_zlozone, "podglad_instrukcji": pierwsze.get("instructions.txt"), "wdrozenie_probne": wdrozenie,
    }


def _json(dane: Any) -> str:
    import json

    return json.dumps(dane, ensure_ascii=False)


def wczytaj_propozycje(u: Ustawienia, identyfikator: Any) -> dict[str, Any]:
    propozycja = config_zapis.wczytaj_propozycje(u, identyfikator)
    if propozycja.get("rodzaj") not in z.RODZAJE:
        raise BladAkcji("zle-zadanie", "To nie jest propozycja zmiany instrukcji, narzędzi, polityki ani nowego miejsca.")
    return propozycja


# --- zapis plików i zatwierdzenie ----------------------------------------------------------------------------------------------


def zapisz_pliki_repozytorium(u: Ustawienia, pliki: dict[str, str | None], zapisane: list[str], utworzone: list[str]) -> None:
    """Zapis plików względem korzenia `danaco-config` w katalogu otwartym raz, bez dowiązań: dowiązanie na drodze do pliku albo w miejscu pliku to odmowa.
    Brakujące katalogi są tworzone; `zapisane` i `utworzone` (ścieżki w repozytorium) rosną w trakcie, więc przy błędzie wiadomo, co wycofać.
    Treść `None` usuwa istniejący zwykły plik (tylko przełącznik wariantu bloku warstwy; rodzaj sprawdza `przygotuj_propozycje` i `zapisz`): usunięty plik trafia do
    `zapisane`, nie do `utworzone`, więc `_wycofaj_zapis` przywraca go z ostatniego zatwierdzenia."""
    with contextlib.ExitStack() as stos:
        try:
            korzen = eksplorator.otworz_katalog(stos, str(u.danaco_config.korzen), rozwin_dowiazania=False)
        except eksplorator.BladPliku as blad:
            raise BladAkcji("cel-niedozwolony", f"Repozytorium konfiguracji nie nadaje się do zapisu: {blad.komunikat}") from blad
        for sciezka, tresc in pliki.items():
            czesci = sciezka.split("/")
            deskryptor = korzen.fd
            for czlon in czesci[:-1]:
                deskryptor = config_zapis._otworz_podkatalog(stos, deskryptor, czlon, sciezka)
            try:
                st = os.stat(czesci[-1], dir_fd=deskryptor, follow_symlinks=False)
            except FileNotFoundError:
                st = None
            if st is not None and not stat.S_ISREG(st.st_mode):
                raise BladAkcji("cel-niedozwolony", f"Plik {sciezka} jest dowiązaniem, a nie zwykłym plikiem, więc panel go nie zmieni. Zmienia się plik, na który wskazuje.")
            if tresc is None:
                if st is not None:
                    os.unlink(czesci[-1], dir_fd=deskryptor)
                    zapisane.append(sciezka)
                continue
            zapisz_atomowo_w_katalogu(deskryptor, czesci[-1], tresc, stat.S_IMODE(st.st_mode) if st is not None else 0o644)
            zapisane.append(sciezka)
            if st is None:
                utworzone.append(sciezka)


def _zloz_miejsca(k: Kontekst, u: Ustawienia, miejsca: list[str]) -> tuple[list[str], str | None, str]:
    """Składa miejsca po kolei prawdziwym `render` (z próbą); zwraca złożone, pierwsze miejsce, które nie przeszło, i ostatnie wiersze jego wyjścia."""
    zlozone: list[str] = []
    accounts = _account_places(u, miejsca, {})
    for miejsce in miejsca:
        if miejsce in accounts:
            kod, wyjscie = config_account_write.render_profile(k, u, miejsce)
        else:
            try:
                kod, wyjscie = uruchom_poza_sandbox(k, [str(u.danaco_config.program), "--server", u.serwer, "render", miejsce], config_zapis.LIMIT_ZLOZENIA_S)
            except BladZrodla as blad:
                kod, wyjscie = 1, str(blad)
        if kod != 0:
            return zlozone, miejsce, config_zapis.ostatnie_wiersze(wyjscie)
        zlozone.append(miejsce)
    return zlozone, None, ""


def zatwierdz_i_zloz(k: Kontekst, u: Ustawienia, rodzaj: str, identyfikator: str, pliki: dict[str, str | None], miejsca: list[str], temat: str, autor: str,
                     stopki: dict[str, str], kontrola: Any = None) -> dict[str, Any]:
    """Zapis plików, zatwierdzenie i złożenie dotkniętych miejsc; błąd przed zatwierdzeniem przywraca pliki, a miejsce, które nie przeszło próby, cofa całe zatwierdzenie
    i składa ponownie miejsca złożone wcześniej."""
    tozsamosc = config_zapis._tozsamosc(u, autor)
    zapisane: list[str] = []
    utworzone: list[str] = []
    try:
        zapisz_pliki_repozytorium(u, pliki, zapisane, utworzone)
        if kontrola is not None:
            # Kontrola zapisanych plików przed zatwierdzeniem (np. testy rejestru kluczy); odmowa przywraca pliki.
            kontrola()
        git_lub_blad(u, "add", "--", *zapisane)
        git_lub_blad(u, "commit", "-m", config_zapis._komunikat_zatwierdzenia(temat, autor, {STOPKA_ZAKRES: zakres(rodzaj, identyfikator), **stopki}), "--", *zapisane, tozsamosc=tozsamosc)
    except BaseException:
        config_zapis._wycofaj_zapis(u, zapisane, utworzone)
        raise
    pelny = git_lub_blad(u, "rev-parse", "HEAD").strip()
    zlozone, niepowodzenie, powod = _zloz_miejsca(k, u, miejsca)
    if niepowodzenie is not None:
        udane, opis = config_zapis.odwroc_zatwierdzenie(u, pelny, f"({ETYKIETY_RODZAJOW[rodzaj].lower()} {identyfikator})", tozsamosc)
        przywrocone, _, _ = _zloz_miejsca(k, u, zlozone) if udane else ([], None, "")
        cofniete = ("Zmiana została cofnięta, a poprzednia działająca konfiguracja zostaje." + (f" Ponownie złożono: {', '.join(przywrocone)}." if przywrocone else "")
                    if udane else f"Nie udało się automatycznie cofnąć zmiany ({opis}). Cofnij ją w historii zmian.")
        raise BladAkcji("blad-wykonania", f"Miejsce {niepowodzenie} nie przeszło próby uruchomienia Code CLI po tej zmianie. Powód: {powod}. {cofniete}")
    wynik = {"commit": pelny[:7], "pelny": pelny, "zlozone_miejsca": zlozone, "zlozono": bool(zlozone)}
    if _account_places(u, zlozone, {}):
        wynik["kontrola_bramy"] = config_account_write.gate_check(k, u)
    return wynik


def _nastepne(u: Ustawienia, rodzaj: str, miejsca: list[str], serwery: list[str], identyfikator: str, opublikowano: bool, pliki: dict[str, str | None] | None = None) -> list[dict[str, Any]]:
    wynik: list[dict[str, Any]] = []
    if rodzaj == "polityka-serwera":
        wynik.append({"akcja": "wdroz-polityke-serwera", "serwer": identyfikator, "cel": {"serwer": identyfikator}} if identyfikator == u.serwer else None)
        wynik = [w for w in wynik if w]
        if opublikowano and identyfikator != u.serwer and u.sasiad(identyfikator) is not None:
            wynik.append({"akcja": "wdroz-polityke-serwera", "serwer": identyfikator, "cel": {"serwer": identyfikator}})
        return wynik
    if rodzaj == "dostepy":
        # Skutki w systemie wdraża każdy serwer osobno: najpierw ten, drugi dopiero po publikacji (pobiera zmianę pierwszym krokiem wdrożenia).
        return [{"akcja": "wdroz-dostepy", "serwer": s, "cel": {}, "tekst": f"Wdróż dostępy na {s}"}
                for s in [u.serwer, *[x for x in serwery if x != u.serwer]] if s == u.serwer or (opublikowano and u.sasiad(s) is not None)]
    if rodzaj == config_zmienne_danaco.RODZAJ:
        # Krok na każdym serwerze (pobranie zmiany i danaco-code-cli apply-variables) rusza sam po zapisie (`_po_zapisie`); tu zostaje ponowienie, wysyłane
        # przez ten serwer (`przez`), który przekazuje je drugiemu kanałem panelu i zapisuje wynik (alarm braku połączenia).
        return [{"akcja": "zastosuj-zmienne-danaco", "serwer": s, "przez": u.serwer, "cel": {"serwer": s}, "tekst": f"Zastosuj zmienne na {s}"}
                for s in [u.serwer, *[x for x in serwery if x != u.serwer]] if s == u.serwer or (opublikowano and u.sasiad(s) is not None)]
    if not opublikowano:
        return wynik
    if rodzaj in ("podagenci", "hook-rules", "limits"):
        # Plik nie jest wejściem składania: drugi serwer pobiera zmianę akcją wdrożenia jednego miejsca podagenta (jego złożenie od pliku nie zależy).
        miejsce = config_podagenci.miejsce_pobrania(u)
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
    publikacja = config_zapis.publikuj(u)
    etykieta = ETYKIETY_RODZAJOW[rodzaj].lower()
    komunikat = f"Zapisano zmianę ({etykieta} {identyfikator}, zatwierdzenie {zatwierdzenie['commit']})"
    if zatwierdzenie["zlozone_miejsca"]:
        komunikat += f" i sprawdzono ją próbą uruchomienia Code CLI w miejscach: {', '.join(zatwierdzenie['zlozone_miejsca'])}."
    elif rodzaj == "podagenci":
        komunikat += ". Serwer MCP danaco-agents czyta ją przy każdym uruchomieniu podagenta, więc działa od razu na tym serwerze."
    elif rodzaj == "limits":
        komunikat += ". Silnik czyta limity przy starcie sesji, więc nowe wartości dostanie następna sesja."
    elif rodzaj == "hook-rules":
        komunikat += ". Silnik reguł czyta plik przy każdym zdarzeniu, więc zmiana działa od następnego zdarzenia na tym serwerze."
    elif rodzaj == config_zmienne_danaco.RODZAJ:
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
    pliki: dict[str, str | None] = propozycja["pliki"]
    for sciezka, tresc in pliki.items():
        z.sprawdz_sciezke(propozycja["rodzaj"], sciezka)
        if tresc is None and propozycja["rodzaj"] != config_layer_blocks.KIND:
            # Druga zapora (plik propozycji jest danymi): usunięcia przechodzą tylko dla bloku warstwy, tak jak w `przygotuj_propozycje`.
            raise BladAkcji("cel-niedozwolony", "Panel nie usuwa plików w tej zmianie.")
    with blokada_zapisu(u):
        sprawdz_stan_repozytorium(u, "", sciezki=sorted(pliki))
        if z.wersja_plikow(u, sorted(pliki)) != propozycja["baza"]:
            raise BladAkcji("cel-zmienil-sie", "Pliki tej zmiany zmieniły się od przygotowania podglądu. Przygotuj podgląd ponownie.")
        lokalne = z.lokalne(u, propozycja["miejsca"], pliki)
        _proba(k, u, pliki, propozycja.get("kandydat") or {}, propozycja["miejsca"], propozycja.get("polityka_serwera"))
        zatwierdzenie = zatwierdz_i_zloz(k, u, propozycja["rodzaj"], propozycja["zakres_id"], pliki, lokalne, propozycja["temat"], propozycja["autor"], {})
        config_zapis.usun_propozycje(u, propozycja["id"])
        wynik = _wynik(u, propozycja["rodzaj"], propozycja["zakres_id"], zatwierdzenie, propozycja["miejsca"], propozycja["serwery"], propozycja["roznice"], pliki)
    # Poza blokadą zapisu: krok zastosowania na tym serwerze bierze ją sam (pobranie zmiany na drugim serwerze).
    return _po_zapisie(k, u, propozycja["rodzaj"], wynik)


def _po_zapisie(k: Kontekst, u: Ustawienia, rodzaj: str, wynik: dict[str, Any]) -> dict[str, Any]:
    """Zmienne Danaco (decyzja Danaco Official 17.10.2026: skutek wykonuje się sam, od razu na obu serwerach): po zatwierdzeniu i publikacji krok
    `zastosuj-zmienne-danaco` rusza bez osobnego kliknięcia — najpierw ten serwer, potem drugi kanałem panelu. Wynik każdego serwera trafia do okna
    (`wiersze`, `szczegoly.zastosowanie`), nieudany — do alarmu, a krok „następny” zostaje tylko dla serwerów, na których się nie udało."""
    if rodzaj != config_zmienne_danaco.RODZAJ:
        return wynik
    szczegoly = wynik["szczegoly"]
    wyniki = config_zmienne_danaco.zastosuj_na_serwerach(k, u, bool(szczegoly.get("opublikowano")))
    nieudane = sorted(w["serwer"] for w in wyniki if w["stan"] != "ok")
    szczegoly["zastosowanie"] = wyniki
    szczegoly["nastepne"] = [n for n in szczegoly.get("nastepne") or [] if n.get("akcja") != config_zmienne_danaco.AKCJA_ZASTOSOWANIA or n.get("serwer") in nieudane]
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
        blok = next((b for b in config_instrukcje.lista_blokow(u)["bloki"] if b["nazwa"] == identyfikator), None)
        return list(blok["miejsca"]) if blok else []
    if rodzaj == config_layer_blocks.KIND:
        return config_layer_blocks.layer_places(u, identyfikator)
    if rodzaj == "polityka-serwera":
        return config_polityka._miejsca_polityki(u, identyfikator) if identyfikator == u.serwer else []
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
        "commit": pelny[:7], "pelny": pelny, "czas": czas, "temat": temat, "nazwa_autora": nazwa, "autor": zmienil if zmienil in ("danaco_official", "agent") else "poza-panelem",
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
    sciezki = [z.KATALOG_PROMPT, f"{z.KATALOG_CODE_CLI}/managed", z.config_rejestr.katalog_mcp(u).name]
    rekordy: dict[str, dict[str, Any]] = {}
    for argumenty, literalne in (
        (("--grep", f"^{STOPKA_ZAKRES}: ", "--", "."), False),
        (("--", *sciezki), True),
    ):
        wyjscie = git_lub_blad(u, "log", f"--max-count={limit}", f"--format={FORMAT}", "--name-only", *argumenty, wzorce_literalne=literalne)
        for blok in wyjscie.split(ROZDZIELNIK_REKORDU):
            rekord = _rekord(blok) if blok.strip() else None
            if rekord is not None:
                rekordy[rekord["pelny"]] = rekord
    lista = sorted(rekordy.values(), key=lambda r: r["czas"], reverse=True)[:limit]
    cofniete = _cofniete(u)
    for r in lista:
        r["cofniete"] = r["pelny"] in cofniete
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
    return True, None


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
        raise BladAkcji("cel-niedozwolony", f"Ta zmiana utworzyła plik {', '.join(p.rsplit('/', 1)[-1] for p in utworzone)}, a panel nie usuwa plików. Wprowadź poprzednią treść ręcznie w oknie edycji.")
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
            for b in config_instrukcje.lista_blokow(u)["bloki"]:
                if b["nazwa"] == identyfikator and b["typ"] == "dowiazanie" and b["cel"] in nowe:
                    kandydat[b["sciezka"]] = nowe[b["cel"]]
        _proba(k, u, nowe, kandydat, miejsca, identyfikator if rodzaj == "polityka-serwera" else None)
        tytul = f"{PREFIKS_COFNIECIA} zmiany {pelny[:7]} ({ETYKIETY_RODZAJOW[rodzaj].lower()} {identyfikator})"
        zatwierdzenie = zatwierdz_i_zloz(k, u, rodzaj, identyfikator, nowe, lokalne, tytul, "danaco_official", {STOPKA_COFNIETO: pelny})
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
    cudze = config_zapis._cudze_niewyslane(u)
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
