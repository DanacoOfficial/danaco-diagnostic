# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Złożenie stanu serwera (kontrakt, rozdz. 4.2) i stanu zbiorczego obu serwerów (rozdz. 4.1)."""
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Złożenie stanu serwera i stanu zbiorczego obu serwerów (README, „Stan serwera”)."""

import time
from typing import Any

from . import WERSJA_KONTRAKTU, updates as aktualizacje, alerts as alarmy, config_report as config_raport, containers as kontenery, external_checks as kontrole_zewnetrzne, backups as kopie, trash as kosz, vms as maszyny, platforms_collect, directory_check as porzadek, processes as procesy, session_processes as sesje, network as siec, system, services as uslugi, wersja_programu, tasks as zadania, disk_health as zdrowie_dyskow
from .context import Kontekst, bezpiecznie, czas_lokalny, iso, niedostepne
from .neighbors import StanSasiada
from .trend import KROK_S, Trend
from .settings import Ustawienia

def _po[T](k: Kontekst, sekcja: T) -> T:
    """Oddaje sekcję i zgłasza postęp zbierania (patrz `Kontekst.postep`)."""
    k.postep()
    return sekcja


def zbierz_serwer(k: Kontekst, trend: Trend | None = None) -> dict[str, Any]:
    """Pełna próbka lokalnego serwera: wszystkie sekcje kontraktu 4.2 z alarmami i trendem."""
    poczatek = time.monotonic()
    sesje.podlacz(k)
    sekcja_kontenerow = _po(k, kontenery.zbierz(k))
    wynik_procesow = _po(k, bezpiecznie("procesy", "Nie udało się odczytać listy procesów (/proc).", lambda: procesy.zbierz(k)))
    sekcja_procesow_niedostepna = wynik_procesow.get("dostepne") is False
    sekcja_uslug = _po(k, uslugi.zbierz(k))
    if sekcja_kontenerow.get("dostepne"):
        kontenery.uzupelnij_pamiec(k, sekcja_kontenerow)
    podstawa = _po(k, system.zbierz(k))
    procesor, pamiec = podstawa["procesor"], podstawa["pamiec"]
    if procesor.get("dostepne") is not False:
        procesor["najwiecej"] = [] if sekcja_procesow_niedostepna else wynik_procesow["najwiecej_cpu"]
    if pamiec.get("dostepne") is not False:
        pamiec["grupy"] = [] if sekcja_procesow_niedostepna else wynik_procesow["grupy"]
        pamiec["najwieksze"] = [] if sekcja_procesow_niedostepna else wynik_procesow["najwieksze"]
        pamiec["najwieksze_swap"] = [] if sekcja_procesow_niedostepna else wynik_procesow["najwieksze_swap"]
        pamiec["swap_procesow_b"] = sum(p.swap_b for p in k.tabela_procesow)
    stan: dict[str, Any] = {
        "serwer": k.ustawienia.serwer,
        "osiagalny": True,
        "zebrano": iso(k.teraz_unix()),
        "czas_zbierania_ms": None,
        "rozruch": podstawa["rozruch"],
        "jadro": podstawa["jadro"],
        "system": podstawa["system"],
        "wersja_programu": wersja_programu(),
        "procesor": procesor,
        "pamiec": pamiec,
        "dyski": podstawa["dyski"],
        "uslugi": sekcja_uslug,
        "kontenery": sekcja_kontenerow,
        "procesy": wynik_procesow if sekcja_procesow_niedostepna else wynik_procesow["procesy"],
        "maszyny": _po(k, maszyny.zbierz(k)),
        "siec": _po(k, siec.zbierz(k)),
        "sesje": _po(k, sesje.zbierz(k)),
        "kosz": _po(k, kosz.zbierz(k)),
        "kopie": _po(k, kopie.zbierz(k)),
        "strony": k.sekcja_stron() if k.sekcja_stron is not None else niedostepne("Sprawdzanie stron i usług nie jest uruchomione."),
        "zadania": _po(k, zadania.zbierz(k)),
        "kontrole": _po(k, kontrole_zewnetrzne.zbierz(k)),
        "aktualizacje": _po(k, bezpiecznie("aktualizacje", "Nie udało się odczytać stanu aktualizacji systemu.", lambda: aktualizacje.zbierz(k))),
        "zdrowie_dyskow": _po(k, zdrowie_dyskow.zbierz(k)),
        "danaco_config": _po(k, bezpiecznie("danaco_config", "Nie udało się ustalić stanu konfiguracji Code CLI.", lambda: config_raport.sekcja_stanu(k))),
        # Rejestr wydań projektów i rozmiary katalogów baz (moduł „Platformy”): strona składa z nich widok platform ze stanu obu serwerów.
        "platformy": _po(k, platforms_collect.collect(k)),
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
