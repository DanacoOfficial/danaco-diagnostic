"""Akcje na całym serwerze: zwolnienie pamięci podręcznej plików (`zwolnij-pamiec-podreczna`) i ponowne uruchomienie serwera (`restart-serwera`).

Moduł akcji w protokole `ModulAkcji` (`akcje/rejestr.py`); obie akcje wykonuje się po jednej naraz (`POJEDYNCZO`). Zwolnienie pamięci zapisuje „3” do pliku
`drop_caches` jądra (ścieżkę, w testach podmienioną, wstrzykuje `Akcje` przez `k.wspolpracownicy`). Restart planuje jednostka `systemd-run` z opóźnieniem,
żeby odpowiedź na akcję zdążyła wrócić; nie rusza się, gdy trwa instalacja pakietów, bo zostawiłby niedokończoną konfigurację pakietów. Blokadę startu
instalacji współdzieli z akcjami aktualizacji (`domeny/aktualizacje/akcje.py`).
"""

import os
from typing import Any

from ...rdzen.kontekst import Kontekst, bajty_tekst, czas_lokalny, unix_z_iso
from ...rdzen.opis_akcji import OpisAkcji
from ...uwierzytelnianie import BladAkcji
from ...ustawienia import Ustawienia
from ...zbieracze import aktualizacje, kontenery, maszyny, procesy, sesje, zasoby

ZWOLNIJ_PAMIEC = "zwolnij-pamiec-podreczna"
RESTART = "restart-serwera"
AKCJE = (ZWOLNIJ_PAMIEC, RESTART)
POJEDYNCZO = AKCJE
SCIEZKA_ZRZUTU_PAMIECI = "/proc/sys/vm/drop_caches"
JEDNOSTKA_RESTARTU = "danaco-diagnostic-restart"
OPOZNIENIE_RESTARTU_S = 15


def _cel_pusty(cel: Any) -> dict[str, Any]:
    if cel not in ({}, None):
        raise BladAkcji("zle-zadanie", "Ta akcja nie przyjmuje żadnych parametrów.")
    return {}


def waliduj_cel(akcja: str, cel: Any) -> dict[str, Any]:
    return _cel_pusty(cel)


def _podreczna(liczniki: dict[str, int]) -> int:
    return liczniki.get("Buffers", 0) + liczniki.get("Cached", 0) + liczniki.get("SReclaimable", 0)


def _przygotuj_pamiec(k: Kontekst, u: Ustawienia) -> OpisAkcji:
    if k.wspolpracownicy.w_toku[ZWOLNIJ_PAMIEC].locked():
        raise BladAkcji("cel-niedozwolony", "Zwalnianie pamięci już trwa.")
    liczniki = zasoby.meminfo(k)
    podreczna = _podreczna(liczniki)
    return OpisAkcji(
        f"Zwolnić pamięć podręczną na serwerze {u.serwer}?",
        [
            (
                f"Zostanie opróżniona pamięć podręczna plików (teraz {bajty_tekst(podreczna)}). To nie jest pamięć zajęta przez programy — "
                "system i tak oddaje ją, gdy jest potrzebna."
            ),
            "Zwolnienie niczego nie przyspieszy: przez kilkanaście minut odczyty z dysku będą wolniejsze, bo system odbuduje pamięć podręczną od nowa.",
        ],
        "niskie", "nie zatrzymuje żadnych programów ani usług i nie usuwa danych.",
        "tak", "Pamięć podręczna odbuduje się sama podczas normalnej pracy serwera.",
        [("Pamięć dostępna", bajty_tekst(liczniki.get("MemAvailable", 0))), ("Pamięć podręczna", bajty_tekst(podreczna)),
         ("Pamięć zapasowa na dysku (swap) zajęta", bajty_tekst(liczniki.get("SwapTotal", 0) - liczniki.get("SwapFree", 0)))],
    )


def _zwolnij_pamiec(k: Kontekst) -> dict[str, Any]:
    przed = zasoby.meminfo(k)
    os.sync()
    try:
        with open(k.wspolpracownicy.sciezka_zrzutu_pamieci, "w", encoding="ascii") as plik:
            plik.write("3\n")
    except OSError as blad:
        raise BladAkcji("blad-wykonania", "Jądro nie pozwoliło zwolnić pamięci podręcznej.") from blad
    po = zasoby.meminfo(k)
    return {
        "komunikat": (
            f"Pamięć podręczna została zwolniona: było {bajty_tekst(_podreczna(przed))}, jest {bajty_tekst(_podreczna(po))}. "
            f"Pamięć dostępna: {bajty_tekst(przed.get('MemAvailable', 0))} → {bajty_tekst(po.get('MemAvailable', 0))}."
        ),
        "szczegoly": {
            "dostepne_przed_b": przed.get("MemAvailable"), "dostepne_po_b": po.get("MemAvailable"),
            "podreczna_przed_b": _podreczna(przed), "podreczna_po_b": _podreczna(po),
        },
    }


def _restart_juz_zaplanowany(k: Kontekst) -> bool:
    kod, tekst = k.uruchom(["systemctl", "is-active", f"{JEDNOSTKA_RESTARTU}.timer"], 5.0)
    return kod == 0 and tekst.strip() == "active"


def _odmow_gdy_trwa_instalacja(k: Kontekst) -> None:
    """Restart w trakcie instalacji pakietów zostawiłby system z niedokończoną konfiguracją pakietów."""
    if aktualizacje.zadanie_trwa(k):
        raise BladAkcji("cel-niedozwolony", "Trwa instalacja aktualizacji. Poczekaj, aż się skończy, i dopiero wtedy uruchom serwer ponownie.")
    if aktualizacje.apt_zajety(k)["zajety"]:
        raise BladAkcji("cel-niedozwolony", f"{aktualizacje.KOMUNIKAT_ZAJETEGO_APT} Ponowne uruchomienie serwera w trakcie instalacji pakietów jest niebezpieczne.")


def _przygotuj_restart_serwera(k: Kontekst, u: Ustawienia) -> OpisAkcji:
    if _restart_juz_zaplanowany(k):
        raise BladAkcji("cel-niedozwolony", "Ponowne uruchomienie serwera jest już zaplanowane.")
    _odmow_gdy_trwa_instalacja(k)
    sekcja = kontenery.zbierz(k)
    kontenery_dzialajace = sum(1 for c in sekcja["lista"] if c["stan"] == "dziala") if sekcja.get("dostepne") else 0
    k.tabela_procesow = procesy.odczytaj_tabele(k, z_pamiecia=False)
    sesje_claude = sesje.liczba_sesji(k)
    maszyny_z_sesja = sum(
        1 for strefa in maszyny.zbierz(k).get("strefy", []) for m in strefa["maszyny"] if m["sesja"] is not None or m["stan"] != "zatrzymana"
    )
    czeka = aktualizacje.restart(k)
    return OpisAkcji(
        f"Uruchomić ponownie cały serwer {u.serwer}?",
        [
            (
                f"Serwer zostanie wyłączony i włączony ponownie {OPOZNIENIE_RESTARTU_S} sekund po potwierdzeniu. Zwykle trwa to kilka minut, "
                "a w tym czasie nie będzie dostępny."
            ),
            (
                f"Zostaną przerwane: kontenery ({kontenery_dzialajace}), maszyny wirtualne z sesją ({maszyny_z_sesja}), "
                f"sesje Claude Code ({sesje_claude}), wszystkie usługi i połączenia."
            ),
            "Wszystko, co programy trzymały tylko w pamięci, przepadnie.",
        ],
        "wysokie", "przerywa pracę wszystkich usług, kontenerów, maszyn wirtualnych i sesji na tym serwerze.",
        "nie", f"Po potwierdzeniu nie da się już tego zatrzymać z tej strony (odliczanie trwa {OPOZNIENIE_RESTARTU_S} sekund).",
        [("Kontenery działające", str(kontenery_dzialajace)), ("Maszyny z sesją", str(maszyny_z_sesja)), ("Sesje Claude Code", str(sesje_claude)),
         ("Restart po aktualizacji", "czeka od " + (czas_lokalny(unix_z_iso(czeka["od"]), "%Y-%m-%d %H:%M") or "nieznanej chwili") if czeka["potrzebny"] else "nie jest potrzebny")],
    )


def _zaplanuj_restart(k: Kontekst) -> tuple[int, str]:
    return k.uruchom([
        "systemd-run", f"--unit={JEDNOSTKA_RESTARTU}", f"--on-active={OPOZNIENIE_RESTARTU_S}", "--collect", "/usr/bin/systemctl", "reboot",
    ], 10.0)


def _restart_serwera(k: Kontekst, u: Ustawienia) -> dict[str, Any]:
    if _restart_juz_zaplanowany(k):
        raise BladAkcji("cel-niedozwolony", "Ponowne uruchomienie serwera jest już zaplanowane.")
    with k.wspolpracownicy.blokada_aktualizacji:
        _odmow_gdy_trwa_instalacja(k)
        kod, _ = _zaplanuj_restart(k)
    if kod != 0:
        raise BladAkcji("blad-wykonania", "Nie udało się zaplanować ponownego uruchomienia serwera.")
    return {
        "komunikat": f"Serwer {u.serwer} uruchomi się ponownie za {OPOZNIENIE_RESTARTU_S} sekund i przez kilka minut będzie niedostępny.",
        "szczegoly": {"za_s": OPOZNIENIE_RESTARTU_S},
    }


def przygotuj(k: Kontekst, u: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    return _przygotuj_pamiec(k, u) if akcja == ZWOLNIJ_PAMIEC else _przygotuj_restart_serwera(k, u)


def wykonaj(k: Kontekst, u: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    return _zwolnij_pamiec(k) if akcja == ZWOLNIJ_PAMIEC else _restart_serwera(k, u)
