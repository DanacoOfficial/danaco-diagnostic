# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Raport miejsc Code CLI jednego serwera: rejestr, stan faktyczny z dziennika uruchomień, zgodność z rozbiciem na elementy, wersje i kod.

`raport_serwera` działa wyłącznie na danych z dysku (rejestr w repozytorium, konfiguracja złożona i stan automatu w magazynie,
dziennik uruchomień, wynik przeszukania kodu), więc ten sam kod działa w procesie usługi i w poleceniu `zarzadzanie-odczyt` na drugim
serwerze. `sekcja_stanu` daje z niego krótką sekcję stanu (`danaco_config`), z której `alerts.py` robi alarmy, a `polacz` składa
raporty obu serwerów w kontrakt dla ekranu.
"""

import json
import threading
import time
from typing import Any

from . import api_direct_switch, config_code as config_kod, config_versions as config_wersje, config_danaco_variables as config_zmienne_danaco, code_cli_stages as etapy_code_cli
from .config_registry import Rejestr, czytaj_json, nieaktualne_zlozenie, stan_automatu, stan_zlozony, wczytaj_rejestr
from .config_launches import RejestrUruchomien
from .config_compliance import ELEMENTY, STATUSY_ALARMOWE, ZNACZNIK_USTALA_APLIKACJA, ocen_uruchomienie, pola_oceny
from .context import Kontekst, iso, unix_z_iso
from .files import zapisz_atomowo
from .settings import Ustawienia

OKNO_OCENY_S = 7 * 86400
OKNO_ALARMU_S = 86400
OKNO_BIEZACE_S = 86400
ODSWIEZANIE_SEKCJI_S = 60
NAZWA_STATYSTYK = "capture.json"
WAZNOSC_STATYSTYK_S = 120
POZIOMY = {"krytyczny": 0, "ostrzezenie": 1, "informacja": 2}
ETYKIETY_KATEGORII = {
    "wlasciciel-aplikacja": "Sesja właściciela z aplikacji Claude", "wlasciciel-terminal": "Sesja właściciela z terminala", "asystent": "Asystent programu diagnostycznego",
    "miejsce": "Miejsce z rejestru", "aplikacja": "Claude uruchamiany przez aplikację lub usługę", "inne": "Inne uruchomienie",
}
KATEGORIE_POMIJANE = ("proba", "informacyjne", "podagent")
MAKS_PRZYKLADOW_W_ALARMIE = 3


_CZYTNIKI: dict[Any, tuple[RejestrUruchomien, list[Ustawienia]]] = {}
_BLOKADA_CZYTNIKOW = threading.Lock()


def czytnik_uruchomien(u: Ustawienia) -> RejestrUruchomien:
    """Jeden czytnik dziennika uruchomień na katalog danych: jego pamięć (pozycja w pliku doby, rekordy) przeżywa kolejne raporty, więc
    raport co minutę czyta tylko to, co dopisano od poprzedniego, a nie wszystkie dzienniki od początku."""
    katalog = u.katalog_danych_config
    with _BLOKADA_CZYTNIKOW:
        wpis = _CZYTNIKI.get(katalog)
        if wpis is None:
            biezace: list[Ustawienia] = [u]
            wpis = (RejestrUruchomien(lambda: biezace[0].katalog_danych_config, lambda: biezace[0].danaco_config.retencja_dni), biezace)
            _CZYTNIKI[katalog] = wpis
        wpis[1][0] = u
        return wpis[0]


def statystyki_przechwytywania(u: Ustawienia) -> dict[str, Any]:
    dane = czytaj_json(u.katalog_danych_config / NAZWA_STATYSTYK)
    if not isinstance(dane, dict):
        return {"tryb": "nieznany", "powod": "Usługa nie zapisała jeszcze statystyk przechwytywania.", "krotkie_procesy_pewne": False}
    return dane


def klucze_dzialajacych(u: Ustawienia, teraz: float) -> set[str]:
    """Klucze uruchomień, które według ostatniego przeglądu `/proc` jeszcze działają; zapis starszy niż dwie minuty (usługa nie działa) nie jest brany pod uwagę."""
    dane = statystyki_przechwytywania(u)
    zapisano = unix_z_iso(dane.get("zapisano"))
    if zapisano is None or teraz - zapisano > WAZNOSC_STATYSTYK_S:
        return set()
    return {k for k in dane.get("zywe") or [] if isinstance(k, str)}


def zapisz_statystyki(u: Ustawienia, statystyki: dict[str, Any], teraz: float) -> None:
    zapisz_atomowo(u.katalog_danych_config / NAZWA_STATYSTYK, json.dumps({**statystyki, "zapisano": iso(teraz)}, ensure_ascii=False), 0o600)


def _element_bez_uruchomienia(element: str, zlozone: dict[str, Any] | None) -> dict[str, str]:
    """Element miejsca, które nie było uruchamiane: opis z odcisku; element wybierany przez aplikację to „nie dotyczy”, a nie „nieweryfikowalny”."""
    opis = (zlozone or {}).get("elementy", {}).get(element, "brak uruchomienia do porównania")
    if str(opis).startswith(ZNACZNIK_USTALA_APLIKACJA):
        return {"element": element, "wynik": "nie_dotyczy", "powod": "wybiera aplikacja, a nie profil miejsca"}
    return {"element": element, "wynik": "nieweryfikowalny", "powod": opis}


def _funkcja(u: dict[str, Any], rejestr: Rejestr) -> str:
    miejsce = rejestr.miejsca.get(u["miejsce"]["id"] or "")
    if miejsce and miejsce.get("pola"):
        return str(miejsce["pola"].get("nazwa") or miejsce["id"])
    etykieta = ETYKIETY_KATEGORII.get(u["kategoria"], "Inne uruchomienie")
    if u["kategoria"] == "aplikacja" and u.get("jednostka"):
        return f"{etykieta} ({u['jednostka']})"
    return etykieta


def _klucz_grupy(u: dict[str, Any]) -> str:
    return "|".join((u["kategoria"], u.get("projekt") or "?", u.get("jednostka") or "-", u["konto"], u["binarka"]["rodzaj"]))


def _wiersz_uruchomien(grupa: list[tuple[dict[str, Any], dict[str, Any]]], teraz: float, zywe: set[str]) -> dict[str, Any]:
    ostatnie = max(grupa, key=lambda para: para[0]["start"])
    trwajace = sum(1 for u, _ in grupa if u["klucz"] in zywe)
    return {
        "razem": len(grupa), "doba": sum(1 for u, _ in grupa if teraz - u["start"] <= OKNO_BIEZACE_S), "trwajace": trwajace,
        "niezgodne": sum(1 for _, o in grupa if o["status"] in STATUSY_ALARMOWE),
        # Miejsce, w którym działa proces, jest używane teraz, choćby proces wystartował dawno.
        "ostatnie": iso(teraz if trwajace else ostatnie[0]["start"]), "ostatnie_uruchomienie": ostatnie,
    }


def _opis_binarki(u: dict[str, Any]) -> dict[str, Any]:
    b = u["binarka"]
    return {"sciezka": b["sciezka"], "rodzaj": b["rodzaj"], "wersja": b["wersja"], "etap": b.get("etap")}


def _uruchomienie_do_raportu(u: dict[str, Any], ocena: dict[str, Any]) -> dict[str, Any]:
    return {
        "klucz": u["klucz"], "start": iso(u["start"]), "koniec": iso(u["koniec"]) if u.get("koniec") else None, "pid": u["pid"], "konto": u["konto"],
        "kategoria": u["kategoria"], "tryb": u["tryb"], "model": u["model"], "wysilek": u["wysilek"], "binarka": _opis_binarki(u), "projekt": u.get("projekt_nazwa") or u.get("projekt"),
        "jednostka": u.get("jednostka"), "katalog_roboczy": u.get("katalog_roboczy"), "polecenie": u["polecenie"], "zrodlo": u.get("zrodlo"), "status": ocena["status"],
    }


def _wiersz_rejestru(
    u: Ustawienia, miejsce: dict[str, Any], grupa: list[tuple[dict[str, Any], dict[str, Any]]], teraz: float, stan: dict[str, Any] | None, z_git: bool, zywe: set[str],
) -> dict[str, Any]:
    # Pola obu układów w jednej postaci (nowy układ: konta z `konta_modelu`, polityka z izolacji i `polityka.json`).
    pola = pola_oceny(miejsce)
    izolacja = (miejsce["pola"] or {}).get("izolacja") or {}
    projekt, nazwa = miejsce["projekt"], miejsce["miejsce"]
    zlozone = stan_zlozony(u, projekt, nazwa)
    wyjatek = pola.get("wyjatek") if isinstance(pola.get("wyjatek"), dict) else None
    etap = etapy_code_cli.kanoniczny(pola.get("wersja")) or pola.get("wersja")
    wiersz: dict[str, Any] = {
        "id": miejsce["id"], "zrodlo": "rejestr", "projekt": projekt, "funkcja": pola.get("nazwa") or miejsce["id"], "serwer": u.serwer, "konto": pola.get("konto"),
        "rodzaj": pola.get("rodzaj"), "binarka": {
            "etap": etap, "wersja_przypieta": (etapy_code_cli.odczyt(stan, etap) or {}).get("wersja") if etap else None, "wersja_zlozona": (zlozone or {}).get("wersja_claude"),
            "program": ((zlozone or {}).get("polecenie") or {}).get("program"),
        },
        "model": pola.get("model"), "wysilek": pola.get("wysilek"), "konta_claude": pola.get("konta") or [], "serwery": pola.get("serwery") or [],
        "uklad": miejsce.get("uklad"), "polityka": pola.get("polityka"), "ukryj_polityke_anthropic": bool(izolacja.get("ukryj_polityke_anthropic")),
        "tresc_zrodlo": (pola.get("tresc") or {}).get("zrodlo", "repozytorium"), "wyjatek": wyjatek, "blad_pliku": miejsce.get("blad"),
        "sekcje": {s: {"wypelniona": v["wypelniona"], "znaki": v["znaki"]} for s, v in miejsce.get("sekcje", {}).items()},
        "zlozone": None if zlozone is None else {
            "rewizja": zlozone["rewizja"], "wersja_claude": zlozone["wersja_claude"], "do_uzupelnienia": zlozone["do_uzupelnienia"], "zmienione_pliki": zlozone["zmienione_pliki"],
            "nieaktualne": nieaktualne_zlozenie(u, miejsce, zlozone) if z_git else None,
        },
    }
    if not grupa:
        wiersz["zgodnosc"] = {
            "status": "bez-uruchomien", "powody": ["Miejsce nie było uruchamiane w okresie przechwytywania." if zlozone else "Miejsce nie ma konfiguracji złożonej na tym serwerze."],
            "elementy": [_element_bez_uruchomienia(e, zlozone) for e in ELEMENTY],
            "binarka": None, "ocenione_uruchomienie": None,
        }
        wiersz["ostatnie_uzycie"], wiersz["uruchomienia"] = None, {"razem": 0, "doba": 0, "trwajace": 0, "niezgodne": 0}
        return wiersz
    zestaw = _wiersz_uruchomien(grupa, teraz, zywe)
    uru, ocena = zestaw.pop("ostatnie_uruchomienie")
    wiersz["zgodnosc"] = {
        "status": ocena["status"], "powody": ocena["powody"], "elementy": ocena["elementy"], "binarka": ocena["binarka"], "wyjatek": ocena["wyjatek"],
        "ocenione_uruchomienie": _uruchomienie_do_raportu(uru, ocena),
    }
    wiersz["ostatnie_uzycie"] = zestaw.pop("ostatnie")
    wiersz["uruchomienia"] = zestaw
    return wiersz


def _wiersz_faktyczny(grupa: list[tuple[dict[str, Any], dict[str, Any]]], rejestr: Rejestr, serwer: str, teraz: float, zywe: set[str]) -> dict[str, Any]:
    zestaw = _wiersz_uruchomien(grupa, teraz, zywe)
    uru, ocena = zestaw.pop("ostatnie_uruchomienie")
    return {
        "id": None, "zrodlo": "przechwycone", "projekt": uru.get("projekt_nazwa") or uru.get("projekt") or "nieznany", "funkcja": _funkcja(uru, rejestr), "serwer": serwer,
        "konto": uru["konto"], "rodzaj": uru["kategoria"], "binarka": {**_opis_binarki(uru), "wersja_przypieta": None, "wersja_zlozona": None, "program": None, "etap": uru["binarka"].get("etap")},
        "model": uru["model"], "wysilek": uru["wysilek"], "konta_claude": [], "serwery": [serwer], "tresc_zrodlo": None, "wyjatek": ocena["wyjatek"], "blad_pliku": None, "sekcje": {}, "zlozone": None,
        "zgodnosc": {"status": ocena["status"], "powody": ocena["powody"], "elementy": [], "binarka": ocena["binarka"], "wyjatek": ocena["wyjatek"], "ocenione_uruchomienie": _uruchomienie_do_raportu(uru, ocena)},
        "ostatnie_uzycie": zestaw.pop("ostatnie"), "uruchomienia": zestaw, "klucz_grupy": _klucz_grupy(uru),
    }


def _naruszenia_uruchomien(u: Ustawienia, wiersze: list[dict[str, Any]], teraz: float) -> list[dict[str, Any]]:
    poziom = u.danaco_config.poziom_alarmow
    if poziom == "wylaczone":
        return []
    wynik: list[dict[str, Any]] = []

    def swieze(w: dict[str, Any]) -> bool:
        ostatnie = unix_z_iso(w["ostatnie_uzycie"])
        return w["uruchomienia"].get("trwajace", 0) > 0 or (ostatnie is not None and teraz - ostatnie <= OKNO_ALARMU_S)

    for w in wiersze:
        if w["id"] and w["zgodnosc"]["status"] == "niezgodne" and swieze(w):
            wynik.append({
                "klucz": f"inaczej:{w['id']}", "rodzaj": "inaczej", "poziom": poziom, "od": w["ostatnie_uzycie"], "liczba": w["uruchomienia"]["niezgodne"], "miejsce": w["id"],
                "tekst": f"Miejsce {w['id']} ({w['funkcja']}) działa inaczej niż jego konfiguracja: " + "; ".join(w["zgodnosc"]["powody"][:3]) + ".",
                "rada": "Sprawdź w zakładce Danaco Config › Raport (nazwa miejsca), które elementy się różnią; popraw uruchomienie albo złóż konfigurację (danaco-code-cli render).",
            })
    poza = [w for w in wiersze if w["zgodnosc"]["status"] == "poza-rejestrem" and swieze(w)]
    if poza:
        liczba = sum(w["uruchomienia"]["doba"] for w in poza)
        przyklady = "; ".join(f"{w['funkcja']} ({w['konto']})" for w in poza[:MAKS_PRZYKLADOW_W_ALARMIE])
        wynik.append({
            "klucz": "poza-rejestrem", "rodzaj": "poza-rejestrem", "poziom": poziom, "od": min(w["ostatnie_uzycie"] for w in poza), "liczba": liczba,
            "tekst": f"Claude uruchamiany poza rejestrem miejsc: {len(poza)} {_liczba_miejsc(len(poza))}, {liczba} uruchomień w ostatniej dobie (np. {przyklady}).",
            "rada": "Dodaj miejsce do rejestru (danaco-code-cli-config) i uruchamiaj je przez danaco-code-cli. Pełna lista jest w zakładce Danaco Config › Uruchomienia.",
        })
    binarka = [w for w in wiersze if swieze(w) and w["zgodnosc"]["status"] in ("poza-rejestrem", "niezgodne", "zgodne") and (w["zgodnosc"]["binarka"] or {}).get("zgodna") is False]
    if binarka:
        przyklady = "; ".join(f"{w['funkcja']} ({w['zgodnosc']['binarka']['rodzaj']})" for w in binarka[:MAKS_PRZYKLADOW_W_ALARMIE])
        wynik.append({
            "klucz": "binarka-spoza-code-cli", "rodzaj": "binarka", "poziom": poziom, "od": min(w["ostatnie_uzycie"] for w in binarka), "liczba": len(binarka),
            "tekst": f"Claude uruchamiany binarką spoza Code CLI: {len(binarka)} {_liczba_miejsc(len(binarka))} (np. {przyklady}).",
            "rada": "Uruchamiaj Claude przez danaco-code-cli (przypięta wersja z magazynu), nie standardową instalacją ani plikiem wgranym przez aplikację.",
        })
    return wynik


def _liczba_miejsc(n: int) -> str:
    return "miejsce" if n == 1 else "miejsca" if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else "miejsc"


def _naruszenia_kodu(u: Ustawienia, kod: dict[str, Any]) -> list[dict[str, Any]]:
    poziom = u.danaco_config.poziom_alarmow
    if poziom == "wylaczone" or not kod.get("dostepne"):
        return []
    wynik = []
    if kod["tresc"]:
        projekty = ", ".join(f"{p['projekt']} ({p['liczba']})" for p in kod["tresc"][:MAKS_PRZYKLADOW_W_ALARMIE])
        wynik.append({
            "klucz": "kod-tresc", "rodzaj": "kod-tresc", "poziom": poziom, "od": kod.get("zakonczono"), "liczba": sum(p["liczba"] for p in kod["tresc"]),
            "tekst": f"W kodzie projektów jest instrukcja albo model zapisane w kodzie zamiast w plikach miejsca: {projekty}.",
            "rada": "Przenieś treść do pliku miejsca (danaco-code-cli-config) i pobieraj wiersz polecenia z danaco-code-cli. Przykłady są w zakładce Danaco Config › Alarmy, w bloku „Kod w projektach”.",
        })
    wywolania = [p for p in kod["wywolania"] if not p["w_rejestrze"]]
    if wywolania:
        projekty = ", ".join(f"{p['projekt']} ({p['liczba']})" for p in wywolania[:MAKS_PRZYKLADOW_W_ALARMIE])
        wynik.append({
            "klucz": "kod-wywolania", "rodzaj": "kod-wywolania", "poziom": "informacja" if poziom != "krytyczny" else poziom, "od": kod.get("zakonczono"), "liczba": sum(p["liczba"] for p in wywolania),
            "tekst": f"Kod projektów wywołuje Claude (CLI, SDK albo API) bez danaco-code-cli i bez miejsca w rejestrze: {projekty}.",
            "rada": "Dodaj miejsce w rejestrze i przepnij wywołanie na danaco-code-cli albo zatwierdź wyjątek (Nexus 2.0 jest wyjątkiem z decyzji właściciela).",
        })
    return wynik


def _naruszenia_przechwytywania(przechwytywanie: dict[str, Any]) -> list[dict[str, Any]]:
    tryb = przechwytywanie.get("tryb")
    wynik: list[dict[str, Any]] = []
    if tryb in ("skan", "przerwane"):
        wynik.append({
            "klucz": "przechwytywanie", "rodzaj": "przechwytywanie", "poziom": "ostrzezenie" if tryb == "przerwane" else "informacja", "od": przechwytywanie.get("od") and iso(przechwytywanie["od"]),
            "liczba": 1, "tekst": f"Przechwytywanie uruchomień Claude działa ograniczenie ({tryb}): {przechwytywanie.get('powod')}.",
            "rada": "Bez zdarzeń jądra krótkie uruchomienia mogą umknąć. Sprawdź dziennik usługi danaco-diagnostic (config-przechwytywanie).",
        })
    odrzucone = przechwytywanie.get("odrzucone_przez_limit")
    if isinstance(odrzucone, int) and not isinstance(odrzucone, bool) and odrzucone > 0:
        wynik.append({
            "klucz": "dziennik-uruchomien-limit", "rodzaj": "przechwytywanie", "poziom": "ostrzezenie", "od": przechwytywanie.get("od") and iso(przechwytywanie["od"]),
            "liczba": odrzucone, "tekst": f"Dziennik uruchomień Claude osiągnął limit rozmiaru pliku doby: {odrzucone} uruchomień nie zapisano (od startu usługi).",
            "rada": "Sprawdź, co zapełnia dziennik (zakładka Danaco Config › Uruchomienia, plik doby w data/danaco-config/launches); limit ustawia MAKS_ROZMIAR_DOBY_B.",
        })
    return wynik


def raport_serwera(u: Ustawienia, teraz: float | None = None, z_git: bool = False) -> dict[str, Any]:
    """Pełny raport tego serwera; `z_git` dokłada kontrolę, czy konfiguracja złożona nadąża za repozytorium (jedno wywołanie git na miejsce)."""
    teraz = teraz if teraz is not None else time.time()
    rejestr = wczytaj_rejestr(u)
    stan = stan_automatu(u)
    magazyn = str(u.danaco_config.magazyn)
    dziennik_uruchomien = czytnik_uruchomien(u)
    uruchomienia = dziennik_uruchomien.rekordy(teraz=teraz)
    zywe = klucze_dzialajacych(u, teraz)
    zlozone: dict[str, dict[str, Any] | None] = {}
    oceny: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for uru in uruchomienia:
        identyfikator = uru["miejsce"]["id"]
        if identyfikator and identyfikator not in zlozone:
            projekt, _, nazwa = identyfikator.partition("/")
            zlozone[identyfikator] = stan_zlozony(u, projekt, nazwa)
        if teraz - uru["start"] > OKNO_OCENY_S:
            ocena = {"status": "nieoceniane", "powody": ["poza oknem oceny"], "elementy": [], "binarka": None, "wyjatek": None}
        else:
            ocena = ocen_uruchomienie(uru, rejestr.miejsca, rejestr.wyjatki, zlozone.get(identyfikator or ""), magazyn, stan, u.serwer)
        oceny.append((uru, ocena))
    po_miejscu: dict[str, list[tuple[dict[str, Any], dict[str, Any]]]] = {}
    faktyczne: dict[str, list[tuple[dict[str, Any], dict[str, Any]]]] = {}
    for para in oceny:
        uru, ocena = para
        if uru["kategoria"] in KATEGORIE_POMIJANE:
            continue
        if uru["miejsce"]["id"] in rejestr.miejsca and ocena["status"] != "poza-rejestrem":
            po_miejscu.setdefault(uru["miejsce"]["id"], []).append(para)
        else:
            faktyczne.setdefault(_klucz_grupy(uru), []).append(para)
    wiersze = [
        _wiersz_rejestru(u, m, po_miejscu.get(m["id"], []), teraz, stan, z_git, zywe)
        for m in rejestr.miejsca.values() if m["pola"] is not None and (u.serwer in (m["pola"].get("serwery") or []) or m["id"] in po_miejscu)
    ]
    wiersze += [_wiersz_faktyczny(grupa, rejestr, u.serwer, teraz, zywe) for grupa in faktyczne.values()]
    wiersze.sort(key=lambda w: (w["id"] is None, w["projekt"], w["funkcja"]))
    wersje = config_wersje.widok(u, teraz)
    brama_api = api_direct_switch.widok(teraz)
    kod = config_kod.naruszenia_kodu(config_kod.SkanerKodu(lambda: u, lambda: rejestr.wyjatki).odczytaj(), {m["projekt"] for m in rejestr.miejsca.values()})
    przechwytywanie = {k: v for k, v in statystyki_przechwytywania(u).items() if k != "zywe"}
    naruszenia = _naruszenia_uruchomien(u, wiersze, teraz) + _naruszenia_kodu(u, kod) + _naruszenia_przechwytywania(przechwytywanie)
    naruszenia += [{**n, "klucz": f"wersje:{n['klucz']}", "rodzaj": "wersje", "liczba": 1} for n in config_wersje.naruszenia(u, teraz)]
    naruszenia += config_zmienne_danaco.naruszenia(u)
    naruszenia += [{**n, "klucz": f"brama:{n['klucz']}", "rodzaj": "brama", "liczba": 1} for n in api_direct_switch.naruszenia(teraz)]
    naruszenia.sort(key=lambda n: (POZIOMY[n["poziom"]], n["klucz"]))
    return {
        "serwer": u.serwer, "zebrano": iso(teraz), "rejestr": {"miejsc": len(rejestr.miejsca), "blad": rejestr.blad, "wyjatki": rejestr.wyjatki},
        "miejsca": wiersze, "wersje": wersje, "brama_api": brama_api, "kod": kod, "przechwytywanie": przechwytywanie, "naruszenia": naruszenia,
        "uruchomienia": {
            "okno_dni": u.danaco_config.retencja_dni, "ograniczone": dziennik_uruchomien.odczyt_ograniczony, "razem": len(uruchomienia), "doba": sum(1 for x in uruchomienia if teraz - x["start"] <= OKNO_BIEZACE_S),
            "trwajace": sum(1 for x in uruchomienia if x["klucz"] in zywe),
            "pomijane": {kategoria: sum(1 for x in uruchomienia if x["kategoria"] == kategoria) for kategoria in KATEGORIE_POMIJANE},
        },
        "wersja_formatu": 1,
    }


def odczytaj(k: Kontekst, parametry: dict[str, Any] | None) -> dict[str, Any]:
    """Odczyt `config-raport` (na tym serwerze albo przez SSH): pełny raport tego serwera z kontrolą aktualności konfiguracji złożonej."""
    return raport_serwera(k.ustawienia, k.teraz_unix(), z_git=True)


class PamiecSekcji:
    def __init__(self) -> None:
        self.pobrano = 0.0
        self.sekcja: dict[str, Any] | None = None


def sekcja_stanu(k: Kontekst) -> dict[str, Any]:
    """Sekcja `danaco_config` stanu serwera: naruszenia do alarmów, krótkie wersje i statystyki przechwytywania; odświeżana najwyżej co minutę."""
    pamiec = k.pamiec("danaco_config", PamiecSekcji)
    teraz = time.monotonic()
    if pamiec.sekcja is not None and teraz - pamiec.pobrano < ODSWIEZANIE_SEKCJI_S:
        return pamiec.sekcja
    rap = raport_serwera(k.ustawienia, k.teraz_unix())
    wersje = rap["wersje"]
    pamiec.sekcja = {
        "dostepne": True, "zebrano": rap["zebrano"], "rejestr": {"miejsc": rap["rejestr"]["miejsc"], "blad": rap["rejestr"]["blad"]},
        "przechwytywanie": rap["przechwytywanie"], "uruchomienia": rap["uruchomienia"], "naruszenia": rap["naruszenia"],
        "wersje": {"dostepne": wersje["dostepne"], "produkcja": (wersje.get("produkcja") or {}).get("wersja"), "staging": (wersje.get("staging") or {}).get("wersja"),
                   "aktualizacja": wersje.get("aktualizacja")} if wersje["dostepne"] else {"dostepne": False, "powod": wersje["powod"]},
    }
    pamiec.pobrano = teraz
    return pamiec.sekcja


def polacz(raporty: dict[str, dict[str, Any] | None], bledy: dict[str, str]) -> dict[str, Any]:
    """Raporty serwerów w jeden kontrakt dla ekranu: wiersze wszystkich miejsc, wersje na serwerach, kod i naruszenia z oznaczeniem serwera."""
    miejsca, naruszenia, wersje, kod, przechwytywanie, brama_api = [], [], {}, {}, {}, {}
    wyjatki: dict[str, dict[str, Any]] = {}
    for serwer, raport in raporty.items():
        if raport is None:
            continue
        miejsca += raport["miejsca"]
        naruszenia += [{**n, "serwer": serwer} for n in raport["naruszenia"]]
        wersje[serwer], kod[serwer], przechwytywanie[serwer] = raport["wersje"], raport["kod"], raport["przechwytywanie"]
        brama_api[serwer] = raport.get("brama_api")
        for wyjatek in raport["rejestr"]["wyjatki"]:
            wyjatki[wyjatek["nazwa"]] = wyjatek
    naruszenia.sort(key=lambda n: (POZIOMY[n["poziom"]], n["serwer"], n["klucz"]))
    zgodne = sum(1 for m in miejsca if m["zgodnosc"]["status"] in ("zgodne", "wyjatek"))
    return {
        "serwery": {s: (None if r is None else {"zebrano": r["zebrano"], "uruchomienia": r["uruchomienia"], "rejestr": r["rejestr"]["miejsc"]}) for s, r in raporty.items()},
        "niedostepne": bledy, "miejsca": miejsca, "podsumowanie": {
            "miejsc": len(miejsca), "zgodnych": zgodne, "niezgodnych": sum(1 for m in miejsca if m["zgodnosc"]["status"] == "niezgodne"),
            "poza_rejestrem": sum(1 for m in miejsca if m["zgodnosc"]["status"] == "poza-rejestrem"), "wyjatkow": len(wyjatki),
        },
        "wersje": wersje, "brama_api": brama_api, "kod": kod, "przechwytywanie": przechwytywanie, "wyjatki": list(wyjatki.values()), "naruszenia": naruszenia, "wersja_formatu": 1,
    }
