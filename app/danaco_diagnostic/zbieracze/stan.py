"""Złożenie stanu serwera (`dokumentacja/kontrakt-api.md › Stan serwera`; kształt zamrożony w `testy/kontraktowe/kontrakt/stan-ksztalt.json`)
i stanu zbiorczego wszystkich serwerów (`GET /api/stan`)."""

import time
from typing import Any

from .. import WERSJA_KONTRAKTU, wersja_programu
from ..kontekst import Kontekst, bezpiecznie, czas_lokalny, iso, niedostepne
from ..sasiedzi import StanSasiada
from ..ustawienia import Ustawienia
from . import POLA_ZASOBOW, SEKCJE, Sekcja, alarmy, kontenery, porzadek, sesje
from .trend import KROK_S, Trend

# Listy procesów z sekcji `procesy`, które trafiają do sekcji `procesor` i `pamiec` (nazwa w sekcji procesów → pole w stanie).
LISTY_PROCESORA = {"najwiecej_cpu": "najwiecej"}
LISTY_PAMIECI = {"grupy": "grupy", "najwieksze": "najwieksze", "najwieksze_swap": "najwieksze_swap"}


def _po[T](k: Kontekst, sekcja: T) -> T:
    """Oddaje sekcję i zgłasza postęp zbierania (patrz `Kontekst.postep`); nazwa zostaje, bo sprawdza ją `test_usluga` (W04)."""
    k.postep()
    return sekcja


def zbierz_sekcje(k: Kontekst, sekcja: Sekcja) -> dict[str, Any]:
    """Jedna sekcja z tablicy `SEKCJE`: przez `bezpiecznie()` (błąd zbieracza daje sekcję `niedostepne`, nie przerwaną próbkę)
    i ze zgłoszeniem postępu dla watchdoga."""
    wynik = _po(k, bezpiecznie(sekcja.nazwa, sekcja.powod_niedostepnosci, lambda: sekcja.zbierz(k), sekcja.z_lista))
    return wynik if wynik is not None else niedostepne(sekcja.powod_niedostepnosci, sekcja.z_lista)


def _pola_zasobow(zasoby: dict[str, Any]) -> dict[str, Any]:
    """Sekcja `zasoby` rozłożona na pola stanu; gdy cały zbieracz zawiódł, procesor, pamięć i dyski są osobno `niedostepne`."""
    pola: dict[str, Any] = {}
    for pole in POLA_ZASOBOW:
        if pole in zasoby:
            pola[pole] = zasoby[pole]
        elif pole == "dyski":
            pola[pole] = niedostepne(zasoby.get("powod") or "Nie udało się odczytać listy dysków.", z_lista=True)
        elif pole in ("procesor", "pamiec"):
            pola[pole] = niedostepne(zasoby.get("powod") or f"Nie udało się odczytać sekcji {pole}.")
        else:
            pola[pole] = None
    return pola


def _dolacz_procesy(k: Kontekst, procesor: dict[str, Any], pamiec: dict[str, Any], wynik_procesow: dict[str, Any]) -> None:
    """Listy procesów (najwięcej procesora, grupy pamięci, największe) trafiają do sekcji procesora i pamięci; bez sekcji procesów są puste."""
    niedostepna = wynik_procesow.get("dostepne") is False
    if procesor.get("dostepne") is not False:
        for zrodlo, pole in LISTY_PROCESORA.items():
            procesor[pole] = [] if niedostepna else wynik_procesow[zrodlo]
    if pamiec.get("dostepne") is not False:
        for zrodlo, pole in LISTY_PAMIECI.items():
            pamiec[pole] = [] if niedostepna else wynik_procesow[zrodlo]
        pamiec["swap_procesow_b"] = sum(p.swap_b for p in k.tabela_procesow)


def zbierz_serwer(k: Kontekst, trend: Trend | None = None) -> dict[str, Any]:
    """Pełna próbka lokalnego serwera: sekcje z tablicy `SEKCJE` w jej kolejności, potem pola pochodne (listy procesów w procesorze i pamięci,
    pamięć kontenerów, dysk kosza, porządek procesów), alarmy i trend. Kształt wyniku pilnuje `testy.kontraktowe.test_stan_ksztalt`."""
    poczatek = time.monotonic()
    sesje.podlacz(k)
    zebrane = {sekcja.nazwa: zbierz_sekcje(k, sekcja) for sekcja in SEKCJE}
    wynik_procesow = zebrane["procesy"]
    zasoby = _pola_zasobow(zebrane["zasoby"])
    _dolacz_procesy(k, zasoby["procesor"], zasoby["pamiec"], wynik_procesow)
    if zebrane["kontenery"].get("dostepne"):
        kontenery.uzupelnij_pamiec(k, zebrane["kontenery"])
    stan: dict[str, Any] = {
        "serwer": k.ustawienia.serwer,
        "osiagalny": True,
        "zebrano": iso(k.teraz_unix()),
        "czas_zbierania_ms": None,
        "rozruch": zasoby["rozruch"],
        "jadro": zasoby["jadro"],
        "system": zasoby["system"],
        "wersja_programu": wersja_programu(),
        "procesor": zasoby["procesor"],
        "pamiec": zasoby["pamiec"],
        "dyski": zasoby["dyski"],
        "uslugi": zebrane["uslugi"],
        "kontenery": zebrane["kontenery"],
        "procesy": wynik_procesow if wynik_procesow.get("dostepne") is False else wynik_procesow["procesy"],
        "maszyny": zebrane["maszyny"],
        "siec": zebrane["siec"],
        "sesje": zebrane["sesje"],
        "kosz": zebrane["kosz"],
        "kopie": zebrane["kopie"],
        "strony": zebrane["strony"],
        "zadania": zebrane["zadania"],
        "kontrole": zebrane["kontrole"],
        "aktualizacje": zebrane["aktualizacje"],
        "zdrowie_dyskow": zebrane["zdrowie_dyskow"],
        "danaco_config": zebrane["danaco_config"],
    }
    sekcja_kosza = stan["kosz"]
    if isinstance(sekcja_kosza, dict) and sekcja_kosza.get("dostepne") is not False:
        sekcja_kosza["dysk"] = alarmy.punkt_dysku_kosza(stan["dyski"], sekcja_kosza.get("sciezka") or str(k.ustawienia.kosz))
    bezpiecznie("porzadek", "Nie udało się powiązać procesów z sesjami.", lambda: porzadek.dolacz(k, stan))
    stan["alarmy"] = alarmy.zbierz(k, stan)
    if trend is not None:
        trend.dodaj_jesli_czas(stan)
        stan["trend"] = trend.do_slownika()
    else:
        stan["trend"] = {"krok_s": KROK_S, "punkty": []}
    stan["czas_zbierania_ms"] = int((time.monotonic() - poczatek) * 1000)
    return stan


def _stan_nieosiagalnego(serwer: str, wpis: StanSasiada) -> dict[str, Any]:
    if wpis.pobrano_unix is None:
        powod = f"Nie udało się jeszcze połączyć z serwerem {serwer} — nie odpowiada ani przez sieć prywatną, ani przez SSH."
    else:
        powod = f"Brak połączenia z serwerem {serwer} od {czas_lokalny(wpis.pobrano_unix)} — nie odpowiada ani przez sieć prywatną, ani przez SSH."
    return {"serwer": serwer, "osiagalny": False, "powod": powod, "ostatni_stan": wpis.stan}


def zbiorczy(
    ustawienia: Ustawienia, lokalny: dict[str, Any], sasiedzi: dict[str, StanSasiada], teraz_unix: float,
    akcje_mozliwe: bool, akcje_powod: str | None,
) -> dict[str, Any]:
    """Stan zbiorczy `GET /api/stan` i osadzony w `index.html`: lokalny serwer i ostatni znany stan sąsiadów."""
    granica_s = ustawienia.progi["sasiad_brak_s"][1]
    serwery: dict[str, Any] = {ustawienia.serwer: lokalny}
    for serwer, wpis in sasiedzi.items():
        sasiad = ustawienia.sasiad(serwer)
        if sasiad is not None and sasiad.wylaczony:
            serwery[serwer] = {"serwer": serwer, "osiagalny": False, "wylaczony": True, "powod": f"Serwer {serwer} jest wyłączony.",
                               "ostatni_stan": None}
            continue
        swiezy = wpis.stan is not None and wpis.pobrano_unix is not None and teraz_unix - wpis.pobrano_unix <= granica_s
        serwery[serwer] = wpis.stan if swiezy else _stan_nieosiagalnego(serwer, wpis)
    kolejnosc = [ustawienia.serwer_akcji] if ustawienia.serwer_akcji in serwery else []
    kolejnosc += sorted(s for s in serwery if s not in kolejnosc)
    return {
        "wersja_kontraktu": WERSJA_KONTRAKTU,
        "wygenerowano": iso(teraz_unix),
        "zrodlo": ustawienia.serwer,
        "kolejnosc": kolejnosc,
        "adresy_strony": list(ustawienia.adresy_strony),
        "serwer_akcji": ustawienia.serwer_akcji,
        "adres_publiczny": ustawienia.adres_publiczny,
        "akcje_mozliwe": akcje_mozliwe,
        "akcje_powod": akcje_powod,
        "progi": {nazwa: list(wartosci) for nazwa, wartosci in ustawienia.progi.items()},
        "serwery": serwery,
    }
