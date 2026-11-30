# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Przygotowawcy kolejki napraw, etap 2: nowe akcje Veeam, sprzątania dysku, procesów, ograniczenia zapisu, wdrożenia konfiguracji oraz Caddy i dostępu.
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Przygotowawcy kolejki napraw dla nowych akcji: Veeam, sprzątania dysku, procesów, ograniczenia zapisu, wdrożenia konfiguracji oraz Caddy i dostępu.

Obejmuje naprawy wymagające nowych akcji (kopia Veeam i katalog pamięci różnicowej, agent Veeam, sprzątanie dysku i opróżnienie kosza, zombie,
ograniczenie zapisu, wybór procesu przy braku pamięci, wdrożenie obszaru Danaco Config, sprzątanie pamięci podręcznych) oraz przygotowawcy dla `przeladuj-caddy`,
`zakoncz-proces` i `przywroc-dostep`. Zasady te same co u przygotowawców istniejących akcji (`repair_preparers`): moduł tylko odczytuje stan, niczego nie wykonuje i nie importuje wykonania
(`akcje`, `repair_verification`); wykonanie następuje po zatwierdzeniu przez właściciela, a weryfikatory skutku są w `repair_actions` i `repair_verification_system`.

Przygotowawca zwraca `Propozycja` (naprawa do zatwierdzenia) albo `Decyzja` („Wymaga decyzji” z powodem), gdy bezpiecznej naprawy nie ma: brak procesu, który wolno
zakończyć, ta sama przyczyna po nieudanej naprawie, wdrożenie dotyczące innego serwera, brak uprawnień. Cofnięcie nowych napraw wskazuje zapis przebiegu, którego numer
znany jest dopiero po wykonaniu (`target_from_baseline` → pole `przebieg` odczytu bazowego, patrz `repair_queue_actions`).
"""

from __future__ import annotations

import os
import re
from typing import Any

from . import alerts as modul_alarmow
from . import critical, processes, repair_actions_config, repair_actions_disk, repair_actions_io, repair_actions_process, repair_actions_veeam, repair_preflight, repair_queue, caddy_sites
from .access import BladBrakuWzorca, Dostep
from .context import BladZrodla, bajty_tekst
from .repair_preparers import (
    AKCJA_RESTART_USLUGI, AKCJA_URUCHOM_USLUGE, AKCJA_ZATRZYMAJ_USLUGE, KONTROLE_BIZNESOWE, ZRODLO_KONTROLI_EKANCELARII, DOMYSLNA_MAPA_KONTROLI_EKANCELARII,
    _alarm_o_id, _alarmy, _cofniecie, _kontrola, _lista, _ostatnia_porazka_tego_celu, _plan, _polecenie_startu, _slownik, _ryzyko, przygotowawca,
)
from .repair_queue import Decyzja, Propozycja
from .authentication import BladAkcji

# Nazwy akcji nowych napraw (stałe modułów akcji; ten moduł niczego z nich nie wywołuje).
AKCJA_URUCHOM_KOPIE = repair_actions_veeam.START
AKCJA_ZALOZ_KATALOG_MIGAWEK = repair_actions_veeam.CREATE_STORAGE
AKCJA_USUN_KATALOG_MIGAWEK = repair_actions_veeam.REMOVE_STORAGE
AKCJA_ZOMBIE = repair_actions_process.REAP
AKCJA_OGRANICZ_ZAPIS = repair_actions_io.THROTTLE
AKCJA_COFNIJ_OGRANICZENIE = repair_actions_io.RESTORE
AKCJA_SPRZATANIE = repair_actions_disk.CLEANUP
AKCJA_COFNIJ_SPRZATANIE = repair_actions_disk.RESTORE
AKCJA_OPROZNIJ_KOSZ = repair_actions_disk.TRASH_EMPTY
AKCJA_WDROZ_OBSZAR = repair_actions_config.DEPLOY
AKCJA_COFNIJ_WDROZENIE = repair_actions_config.RESTORE
AKCJA_PRZELADUJ_CADDY = caddy_sites.PRZELADUJ
AKCJA_ZAKONCZ_PROCES = "zakoncz-proces"
AKCJA_PRZYWROC_DOSTEP = "przywroc-dostep"
AKCJA_PRZYWROC_KLUCZE = "przywroc-klucze-ssh"
# Akcje, które przygotowawcy nowych akcji proponują albo wskazują jako cofnięcie: każda musi mieć weryfikator skutku (test rejestru).
AKCJE_KOLEJKI = frozenset({
    AKCJA_URUCHOM_KOPIE, AKCJA_ZALOZ_KATALOG_MIGAWEK, AKCJA_USUN_KATALOG_MIGAWEK, AKCJA_ZOMBIE, AKCJA_OGRANICZ_ZAPIS, AKCJA_COFNIJ_OGRANICZENIE, AKCJA_SPRZATANIE,
    AKCJA_COFNIJ_SPRZATANIE, AKCJA_OPROZNIJ_KOSZ, AKCJA_WDROZ_OBSZAR, AKCJA_COFNIJ_WDROZENIE, AKCJA_PRZELADUJ_CADDY, AKCJA_ZAKONCZ_PROCES, AKCJA_PRZYWROC_DOSTEP,
    AKCJA_PRZYWROC_KLUCZE,
})

VEEAM_USLUGA = "veeamservice.service"
GIB = 1 << 30
WZOR_ALARMU_DYSKU = re.compile(r"^dysk:(/[^:]*):(ostrzezenie|krytyczny)$")
WZOR_ALARMU_PAMIECI_PODRECZNEJ = re.compile(r"^kontrola:zajetosc-dysku:pamiec-([a-z0-9-]+):(ostrzezenie|krytyczny)$")
WZOR_ALARMU_PAMIECI = re.compile(r"^pamiec:(dostepna|wymiana|psi-pamiec_full10):(ostrzezenie|krytyczny)$")
WZOR_ALARMU_ZOMBIE = re.compile(r"^proces:zombie-(\d+):")
WZOR_ALARMU_PROCESU = re.compile(r"^proces:(sieroty|zapomniane|zatrzymane)-(\d+):")
WZOR_ALARMU_KONFIGURACJI = re.compile(r"^kontrola:danaco-config:wdrozenie-(danaco-[a-z]+)-danaco-server-config:")
KLUCZE_PROCESOW = {"sieroty": "sieroty", "zapomniane": "zapomniane", "zatrzymane": "zatrzymane"}
WYBOR_IO_PROBA_CO_S = 60.0
WYBOR_IO_WAZNOSC_S = 300.0
OBSZARY_KONFIGURACJI_CO_S = 600.0
PLAN_DOSTEPU_CO_S = 60.0
MAKS_PROCESOW_NA_KROK = 10


def _cofniecie_z_przebiegu(akcja: str, opis: str, ryzyko: str, powod: str) -> dict[str, Any]:
    """Cofnięcie, którego cel (`przebieg`) powstaje przy wykonaniu: plan wskazuje tylko pole odczytu bazowego, z którego kolejka go weźmie."""
    return {**_cofniecie(akcja, {}, opis, ryzyko, powod), "target_from_baseline": "przebieg"}


def _decyzja(k: Any, preparer: str, problem: str, powod: str, **pola: Any) -> Decyzja:
    return Decyzja(preparer=preparer, server=k.ustawienia.serwer, problem=problem, reason=powod, **pola)


def _ta_sama_przyczyna_po_porazce(k: Any, akcja: str, cel: dict[str, Any], przyczyna: str) -> bool:
    """Czy ostatnia próba tej naprawy (ostatni tydzień) skończyła się niepowodzeniem z tą samą przyczyną: kolejna taka sama próba nie ma sensu."""
    ostatnia = _ostatnia_porazka_tego_celu(k, repair_queue.klucz_celu(k.ustawienia.serwer, akcja, cel))
    return ostatnia is not None and ostatnia.get("cause") == przyczyna


def _usluga_o_nazwie(stan: dict[str, Any], jednostka: str) -> dict[str, Any] | None:
    return next((u for u in _lista(stan.get("uslugi")) if u.get("jednostka") == jednostka), None)


# --- 4. kopia zapasowa Veeam -----------------------------------------------------------------------------------------------------


@przygotowawca("backup_job_start")
def backup_job_start(k: Any, stan: dict[str, Any], opcje: dict[str, Any]) -> list[Propozycja | Decyzja]:
    """Alarm kopii (`kopie:nieudana`, `kopie:brak`): uruchomienie zadania `veeamconfig job start`, a gdy ostatni błąd to „difference storage path … not found” i katalogu migawek
    z `/etc/veeam/veeam.ini` nie ma — najpierw jego założenie. Błąd „Snapshot overflow” (powtórzy się) i ta sama przyczyna po nieudanej próbie to „Wymaga decyzji”.
    Pomija serwer bez agenta, kopię w toku i brak zadań."""
    alarm = next((a for a in _alarmy(stan) if a.get("obszar") == "kopie" and str(a.get("id", "")).split(":")[1:2] in (["nieudana"], ["brak"])), None)
    kopie = _slownik(stan.get("kopie"))
    if alarm is None or not kopie or kopie.get("brak_agenta"):
        return []
    zadania = [z["nazwa"] for z in _lista(kopie.get("zadania")) if isinstance(z.get("nazwa"), str) and z["nazwa"]]
    sesje = [s for s in _lista(kopie.get("sesje")) if (s.get("rodzaj") or "backup").lower() == "backup"]
    if not zadania or any(s.get("stan") == "running" for s in sesje):
        return []
    ostatnia = next((s for s in sesje if s.get("stan") in repair_actions_veeam.FINISHED_STATES), None)
    blad = str(ostatnia.get("blad") or "") if ostatnia is not None and ostatnia.get("stan") == "failed" else ""
    zadanie = ostatnia["zadanie"] if ostatnia is not None and ostatnia.get("zadanie") in zadania else zadania[0]
    problem = str(alarm.get("tekst") or f"Kopia zapasowa zadania {zadanie} nie powstała.")
    if "snapshot overflow" in blad.lower():
        return [_decyzja(k, "backup_job_start", problem, "Ostatnia kopia przerwana błędem „Snapshot overflow” (zabrakło miejsca na migawkę dysku): ponowne uruchomienie powtórzy błąd. "
                         "Najpierw zwolnij miejsce albo zmniejsz zapisy na dysku w czasie kopii.", name="Uruchom kopię", kind="kopia", area="kopie", alarm_id=alarm["id"], cause="kopia-snapshot-overflow")]
    if modul_alarmow.WZOR_KATALOGU_ROZNICOWEGO.search(blad):
        lokalizacja = repair_actions_veeam._snapshot_location(k)  # noqa: SLF001 — odczyt pliku ustawień agenta, jak w oknie naprawy
        sciezka = os.path.normpath(lokalizacja) if lokalizacja else None
        if sciezka is None:
            return [_decyzja(k, "backup_job_start", problem, "Nie da się odczytać lokalizacji migawek z /etc/veeam/veeam.ini, więc nie wiadomo, który katalog założyć.",
                             name="Załóż katalog migawek", kind="kopia", area="kopie", alarm_id=alarm["id"], cause="kopia-brak-lokalizacji")]
        if repair_actions_veeam.DIRECTORY.fullmatch(sciezka) and ".." not in sciezka.split("/") and not repair_actions_veeam._directory_exists(k, sciezka):  # noqa: SLF001
            return [_zaloz_katalog_migawek(k, alarm, problem, sciezka)]
    cel = {"zadanie": zadanie}
    przyczyna = f"kopia:{zadanie}:{blad[:80]}"
    if _ta_sama_przyczyna_po_porazce(k, AKCJA_URUCHOM_KOPIE, cel, przyczyna):
        return [_decyzja(k, "backup_job_start", problem, "Poprzednie uruchomienie kopii skończyło się tak samo (ta sama przyczyna błędu): kolejna próba niczego nie zmieni. "
                         "Sprawdź dziennik sesji kopii i panel OVH Backup Agent.", name="Uruchom kopię", kind="kopia", area="kopie", alarm_id=alarm["id"], cause=f"{przyczyna}:eskalacja")]
    return [Propozycja(
        preparer="backup_job_start", server=k.ustawienia.serwer, action=AKCJA_URUCHOM_KOPIE, target=cel, name="Uruchom kopię", kind="kopia", area="kopie", problem=problem,
        alarm_id=alarm["id"], cause=przyczyna,
        plan=_plan(
            f"veeamconfig job start --name {zadanie}",
            ["agent kopii odpowiada", "żadna kopia nie trwa", "ostatni błąd to nie „Snapshot overflow”", "katalog pamięci różnicowej istnieje"],
            [_kontrola("Sesja kopii", "Success (kopia potrafi trwać do 2 godzin)", 0, int(repair_actions_veeam.VERIFY_DEADLINE_S))], None,
            "srednie", "kopia obciąża dyski i łącze, a w jej trakcie działa migawka dysku",
            powod_braku_cofniecia="Uruchomiona kopia daje nowy punkt przywracania; trwającą kopię można przerwać tylko w panelu OVH.",
        ),
    )]


def _zaloz_katalog_migawek(k: Any, alarm: dict[str, Any], problem: str, sciezka: str) -> Propozycja:
    cel = {"katalog": sciezka}
    return Propozycja(
        preparer="backup_job_start", server=k.ustawienia.serwer, action=AKCJA_ZALOZ_KATALOG_MIGAWEK, target=cel, name="Załóż katalog migawek", kind="kopia", area="kopie",
        problem=problem, alarm_id=alarm["id"], cause=f"katalog-migawek:{sciezka}",
        plan=_plan(
            f"install -d -m 0700 -o root -g root -- {sciezka}",
            [f"katalog {sciezka} nadal nie istnieje", "ścieżka jest lokalizacją migawek z /etc/veeam/veeam.ini", "katalog nadrzędny istnieje i nie jest dowiązaniem"],
            [_kontrola("Katalog migawek", "istnieje, prawa 0700, właściciel root", 0, 30)],
            _cofniecie_z_przebiegu(AKCJA_USUN_KATALOG_MIGAWEK, "Usunięcie tego katalogu poleceniem rmdir, ale tylko gdy jest pusty (agent nic w nim nie zapisał).", "niskie",
                                   "usuwany jest pusty katalog założony tą naprawą"),
            "niskie", "pusty katalog z prawami root 0700, jak w regule tmpfiles z danaco-config",
        ),
    )


@przygotowawca("veeam_agent_restart")
def veeam_agent_restart(k: Any, stan: dict[str, Any], opcje: dict[str, Any]) -> list[Propozycja | Decyzja]:
    """Alarm „agent kopii nie odpowiada” (`kopie:agent`): restart usługi `veeamservice.service` (start, gdy nie działa). Po naprawie agent ma odpowiedzieć na `veeamconfig job list`.
    To usługa krytyczna dla kopii, więc ryzyko wynika z jej oceny; bez usługi w stanie albo bez dozwolonego restartu powstaje „Wymaga decyzji”."""
    alarm = _alarm_o_id(stan, "kopie:agent:ostrzezenie")
    if alarm is None:
        return []
    problem = str(alarm.get("tekst") or "Agent kopii Veeam nie odpowiada.")
    u = _usluga_o_nazwie(stan, VEEAM_USLUGA)
    if u is None or not u.get("restart_dozwolony"):
        return [_decyzja(k, "veeam_agent_restart", problem, f"Usługa {VEEAM_USLUGA} nie jest dostępna do restartu z tej strony (brak w stanie usług albo restart niedozwolony). Sprawdź ją na serwerze.",
                         name="Uruchom agenta Veeam", kind="usluga", area="kopie", alarm_id=alarm["id"], cause="agent-bez-uslugi")]
    if critical.groza_uruchomienia(VEEAM_USLUGA) is not None:
        return []
    nie_dziala = u.get("stan") in ("awaria", "zatrzymana")
    cel = {"jednostka": VEEAM_USLUGA}
    krytyczna = bool(u.get("krytyczna"))
    return [Propozycja(
        preparer="veeam_agent_restart", server=k.ustawienia.serwer, action=AKCJA_URUCHOM_USLUGE if nie_dziala else AKCJA_RESTART_USLUGI, target=cel,
        name="Uruchom agenta Veeam" if nie_dziala else "Restart agenta Veeam", kind="usluga", area="kopie", problem=problem, alarm_id=alarm["id"], cause=f"agent:{u.get('stan')}",
        plan=_plan(
            _polecenie_startu(VEEAM_USLUGA, u.get("stan") == "awaria") if nie_dziala else f"systemctl restart {VEEAM_USLUGA}",
            [f"usługa {VEEAM_USLUGA} nie działa albo agent nie odpowiada na veeamconfig job list", "w tej chwili nie trwa kopia, której restart agenta by przerwał (sprawdź listę sesji)"],
            [_kontrola("ActiveState", "active", 60, 180), _kontrola("NRestarts", "bez wzrostu przez 60 s", 60, 180), _kontrola("Agent kopii Veeam", "veeamconfig job list zwraca listę zadań", 60, 180)],
            _cofniecie(AKCJA_ZATRZYMAJ_USLUGE, cel, "Zatrzymanie usługi tym samym przyciskiem.", "srednie", "bez agenta kopie nie powstają") if nie_dziala else None,
            _ryzyko("srednie", krytyczna), "to usługa krytyczna dla kopii zapasowych" if krytyczna else "restart agenta na chwilę przerywa jego pracę",
            powod_braku_cofniecia="Restart nie zmienia konfiguracji agenta, więc nie ma czego cofać.", verify_extra=[{"id": "veeam-job-list"}],
        ),
    )]


# --- 6. i 20. sprzątanie dysku, kosz i pamięci podręczne ----------------------------------------------------------------------------


def _plan_sprzatania(polecenie: str, warunki: list[str], ryzyko: str, powod: str) -> dict[str, Any]:
    return _plan(
        polecenie, warunki,
        [_kontrola("Kod wyjścia sprzątania", "0", 0, 120), _kontrola("Pozycje z planu", "zniknęły z dysku", 0, 120), _kontrola("Przyrost kosza", "wpisy z tego przebiegu w koszu", 0, 120)],
        _cofniecie_z_przebiegu(AKCJA_COFNIJ_SPRZATANIE, "Przywrócenie z kosza pozycji usuniętych tym sprzątaniem, do opróżnienia kosza (Docker i polecenia narzędzi nie wracają).", "niskie",
                               "przywracane są pliki pamięci podręcznych z kosza na ich dawne miejsce"),
        ryzyko, powod,
    )


@przygotowawca("disk_cleanup")
def disk_cleanup(k: Any, stan: dict[str, Any], opcje: dict[str, Any]) -> list[Propozycja | Decyzja]:
    """Alarm zapełnionego dysku (`dysk:<punkt>`): sprzątanie pamięci podręcznych przez istniejące zadanie `danaco-disk-usage cleanup` (przez kosz; plan z `--dry-run` pokazuje okno
    zatwierdzenia), a przy alarmie krytycznym dysku kosza i koszu większym niż `trash_empty_min_gib` (domyślnie 10 GiB) — osobna pozycja opróżnienia kosza (nieodwracalna)."""
    min_kosza_b = int(float(opcje.get("trash_empty_min_gib", 10)) * GIB)
    kosz = _slownik(stan.get("kosz"))
    wynik: list[Propozycja | Decyzja] = []
    for alarm in _alarmy(stan):
        dopasowanie = WZOR_ALARMU_DYSKU.match(str(alarm.get("id", "")))
        if not dopasowanie:
            continue
        punkt, poziom = dopasowanie.groups()
        problem = str(alarm.get("tekst") or f"Dysk {punkt} jest zapełniony.")
        cel = {"obszar": "wszystkie", "punkt": punkt}
        wynik.append(Propozycja(
            preparer="disk_cleanup", server=k.ustawienia.serwer, action=AKCJA_SPRZATANIE, target=cel, name="Sprzątaj dysk", kind="dysk", area="dyski", problem=problem,
            alarm_id=alarm["id"], cause=f"dysk:{punkt}",
            plan=_plan_sprzatania(
                f"danaco-disk-usage cleanup (wszystkie obszary; plan z --dry-run pokaże okno zatwierdzenia), dysk {punkt}",
                [f"dysk {punkt} nadal jest zapełniony powyżej progu ostrzeżenia", "zadanie sprzątania nie trwa", "plan sprzątania nie jest pusty (pliki młodsze niż okres ochrony zostają)"],
                "srednie", "usuwa tylko pliki starsze niż okres ochrony z reguł pamięci podręcznych; kasowanie idzie przez kosz, ale Docker i polecenia narzędzi są nieodwracalne",
            ),
        ))
        rozmiar_kosza = kosz.get("rozmiar_b")
        if poziom == "krytyczny" and isinstance(rozmiar_kosza, int) and rozmiar_kosza > min_kosza_b and kosz.get("dysk") == punkt:
            wynik.append(Propozycja(
                preparer="disk_cleanup", server=k.ustawienia.serwer, action=AKCJA_OPROZNIJ_KOSZ, target={}, name="Opróżnij kosz", kind="dysk", area="kosz", problem=problem,
                alarm_id=alarm["id"], cause=f"kosz:{punkt}",
                plan=_plan(
                    "kosz-oproznij (wszystkie wpisy kosza na stałe)",
                    [f"kosz ma {bajty_tekst(rozmiar_kosza)} (więcej niż {bajty_tekst(min_kosza_b)})", f"dysk {punkt} jest na progu krytycznym", "kosz nie opróżnił się sam (czyści się o 21:45 UTC)"],
                    [_kontrola("Wpisy kosza", "usunięte bez błędów", 0, 900), _kontrola("Zajętość dysku kosza", "poniżej progu krytycznego", 0, 900)], None,
                    "wysokie", "usunięcie na stałe: kosz jest jedyną drogą powrotu usuniętych plików",
                    powod_braku_cofniecia="Opróżnionego kosza nie da się przywrócić; pliki trzeba odtworzyć z kopii zapasowej.",
                ),
            ))
    return wynik


@przygotowawca("cache_cleanup")
def cache_cleanup(k: Any, stan: dict[str, Any], opcje: dict[str, Any]) -> list[Propozycja | Decyzja]:
    """Alarm zajętości pamięci podręcznej ponad limit (`kontrola:zajetosc-dysku:pamiec-<reguła>`): to samo zadanie sprzątania z filtrem na jedną regułę. Reguła, której zadanie
    nie czyści (tylko obserwuje), daje „Wymaga decyzji”."""
    wynik: list[Propozycja | Decyzja] = []
    try:
        czyszczone = set(repair_actions_disk.cleanable_areas(repair_actions_disk.load_config(k)))
    except BladAkcji:
        czyszczone = None
    for alarm in _alarmy(stan):
        dopasowanie = WZOR_ALARMU_PAMIECI_PODRECZNEJ.match(str(alarm.get("id", "")))
        if not dopasowanie:
            continue
        regula = dopasowanie.group(1)
        problem = str(alarm.get("tekst") or f"Pamięć podręczna {regula} przekracza limit.")
        if czyszczone is not None and regula not in czyszczone:
            wynik.append(_decyzja(k, "cache_cleanup", problem, f"Reguła „{regula}” w /etc/danaco/disk-usage.json tylko obserwuje tę pamięć i nie czyści jej (zadanie sprzątania jej nie obejmuje). "
                                  "Zdecyduj ręcznie, co usunąć, albo zmień regułę.", name="Sprzątaj pamięć podręczną", kind="dysk", area="dyski", alarm_id=alarm["id"], cause=f"pamiec-obserwowana:{regula}"))
            continue
        wynik.append(Propozycja(
            preparer="cache_cleanup", server=k.ustawienia.serwer, action=AKCJA_SPRZATANIE, target={"obszar": regula}, name="Sprzątaj pamięć podręczną", kind="dysk", area="dyski",
            problem=problem, alarm_id=alarm["id"], cause=f"pamiec:{regula}",
            plan=_plan_sprzatania(
                f"danaco-disk-usage cleanup (tylko reguła {regula}; plan z --dry-run pokaże okno zatwierdzenia)",
                [f"pamięć podręczna {regula} nadal przekracza limit", "zadanie sprzątania nie trwa", "plan sprzątania tej reguły nie jest pusty"],
                "niskie", "usuwa tylko pliki starsze niż okres ochrony z jednej pamięci podręcznej przez kosz; pamięć odbuduje się przy następnym użyciu",
            ),
        ))
    return wynik


# --- 7. procesy zombie i zakończenie procesu -----------------------------------------------------------------------------------------


def _zombie_z_rodzicem(stan: dict[str, Any], alarm: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]] | None:
    """(zombie, rodzic) dla alarmu `proces:zombie-<pid>` ze stanu procesów; None, gdy zombie zniknął albo rodzic nie jest do wskazania (brak czasu startu, PID 1, wątek jądra)."""
    dopasowanie = WZOR_ALARMU_ZOMBIE.match(str(alarm.get("id", "")))
    if not dopasowanie:
        return None
    pid = int(dopasowanie.group(1))
    zombie = next((z for z in _lista(_slownik(stan.get("procesy")).get("zombie")) if z.get("pid") == pid), None)
    rodzic = zombie.get("rodzic") if zombie is not None else None
    if not isinstance(rodzic, dict) or not isinstance(rodzic.get("pid"), int) or not isinstance(rodzic.get("start"), str) or rodzic["pid"] <= 1 or rodzic.get("niemozliwe"):
        return None
    return zombie, rodzic  # type: ignore[return-value]


@przygotowawca("zombie_reap")
def zombie_reap(k: Any, stan: dict[str, Any], opcje: dict[str, Any]) -> list[Propozycja | Decyzja]:
    """Proces zombie, o którym jest alarm (zombie od godziny): `SIGCHLD` do procesu nadrzędnego przez pidfd, po sprawdzeniu numeru i czasu startu. Gdy taka próba już się nie
    powiodła, kolejna nie jest przygotowywana — zakończenie programu nadrzędnego proponuje wtedy `process_end`."""
    wynik: list[Propozycja | Decyzja] = []
    for alarm in _alarmy(stan):
        wpis = _zombie_z_rodzicem(stan, alarm)
        if wpis is None or int(wpis[1]["pid"]) == os.getpid():
            continue
        zombie, rodzic = wpis
        cel = {"pid": zombie["pid"], "rodzic_pid": rodzic["pid"], "rodzic_start": rodzic["start"]}
        if _ostatnia_porazka_tego_celu(k, repair_queue.klucz_celu(k.ustawienia.serwer, AKCJA_ZOMBIE, cel)) is not None:
            continue
        wynik.append(Propozycja(
            preparer="zombie_reap", server=k.ustawienia.serwer, action=AKCJA_ZOMBIE, target=cel, name="Odbierz proces zombie", kind="proces", area="procesy",
            problem=str(alarm.get("tekst") or f"Proces {zombie.get('nazwa')} (PID {zombie['pid']}) jest zombie."), alarm_id=alarm["id"], cause=f"zombie:{zombie['pid']}",
            plan=_plan(
                f"SIGCHLD do procesu {rodzic.get('nazwa')} (PID {rodzic['pid']}) przez pidfd, po sprawdzeniu czasu startu {rodzic['start']}",
                ["zombie nadal istnieje i ma tego samego rodzica", "rodzic to ten sam proces (numer i czas startu)", "rodzic nie jest systemd (PID 1), wątkiem jądra ani samą usługą diagnostyki"],
                [_kontrola("Zombie na liście procesów", "zniknął w ciągu 10 s", 0, 10)], None, "niskie", "to zwykłe powiadomienie dla żyjącego programu; zombie nie zajmuje pamięci ani procesora",
                powod_braku_cofniecia="Zakończony proces i tak nie wróci, a SIGCHLD jest powiadomieniem, które system wysyła rodzicom stale.",
            ),
        ))
    return wynik


def _zakoncz_proces(k: Any, proces: dict[str, Any], alarm: dict[str, Any], problem: str, przyczyna: str, nazwa: str, uwagi: list[str] | None = None) -> Propozycja | Decyzja:
    if proces.get("krytyczny"):
        return _decyzja(k, "process_end", problem, f"To proces krytyczny dla serwera ({proces.get('krytyczny_rodzaj') or 'krytyczny'}): {proces.get('skutek') or 'jego zakończenie może zatrzymać usługi'} "
                        "Zakończenie wymaga Twojej decyzji na stronie procesu.", name=nazwa, kind="proces", area="procesy", alarm_id=alarm["id"], cause=f"{przyczyna}:krytyczny")
    ryzyko = proces.get("ryzyko") if proces.get("ryzyko") in ("niskie", "srednie", "wysokie") else "srednie"
    cel = {"pid": proces["pid"], "start": proces["start"]}
    return Propozycja(
        preparer="process_end", server=k.ustawienia.serwer, action=AKCJA_ZAKONCZ_PROCES, target=cel, name=nazwa, kind="proces", area="procesy", problem=problem, alarm_id=alarm["id"],
        cause=przyczyna,
        plan=_plan(
            f"SIGTERM do procesu {proces.get('nazwa')} (PID {proces['pid']}), po 10 s SIGKILL; przez pidfd, po sprawdzeniu czasu startu {proces['start']}",
            ["proces nadal żyje i ma ten sam czas startu", *(uwagi or []), "zakończenie nie grozi usłudze ani kontenerowi krytycznemu"],
            [_kontrola("Proces", "nie istnieje", 5, 30), _kontrola("Alarm procesu", "zniknął z listy alarmów", 5, 30)], None, ryzyko,
            str(proces.get("skutek") or "to proces bez pracy, na który nikt nie czeka"), powod_braku_cofniecia="Zakończonego procesu nie da się wznowić.",
        ),
    )


@przygotowawca("process_end")
def process_end(k: Any, stan: dict[str, Any], opcje: dict[str, Any]) -> list[Propozycja | Decyzja]:
    """`zakoncz-proces` dla procesów z alarmu (zapomniane, wstrzymane i — gdy nie ma pozostałości po sesjach — sieroty) oraz dla programu nadrzędnego zombie, którego odebranie
    przez SIGCHLD się nie powiodło. Proces krytyczny dla serwera daje „Wymaga decyzji” zamiast naprawy."""
    wynik: list[Propozycja | Decyzja] = []
    pojedyncze: list[tuple[int, Propozycja | Decyzja]] = []
    procesy_stan = _slownik(stan.get("procesy"))
    pozostalosci = int(((procesy_stan.get("porzadek") or {}).get("pozostalosci") or {}).get("grupy") or 0)
    for alarm in _alarmy(stan):
        id_alarmu = str(alarm.get("id", ""))
        dopasowanie = WZOR_ALARMU_PROCESU.match(id_alarmu)
        if dopasowanie:
            rodzaj, pid = dopasowanie.group(1), int(dopasowanie.group(2))
            proces = next((p for p in _lista(procesy_stan.get(KLUCZE_PROCESOW[rodzaj])) if p.get("pid") == pid), None)
            if proces is None or (rodzaj == "sieroty" and pozostalosci > 0) or "zakoncz-proces" not in (proces.get("akcje") or []) or not isinstance(proces.get("start"), str):
                continue
            nazwy = {"sieroty": "Zakończ proces sierotę", "zapomniane": "Zakończ zapomniany proces", "zatrzymane": "Zakończ wstrzymany proces"}
            pojedyncze.append((int(proces.get("pamiec_b") or 0), _zakoncz_proces(
                k, proces, alarm, str(alarm.get("tekst") or f"Proces {proces.get('nazwa')} (PID {pid}) nie jest potrzebny."), f"proces:{rodzaj}:{pid}", nazwy[rodzaj])))
            continue
        wpis = _zombie_z_rodzicem(stan, alarm)
        if wpis is None:
            continue
        zombie, rodzic = wpis
        cel_zombie = {"pid": zombie["pid"], "rodzic_pid": rodzic["pid"], "rodzic_start": rodzic["start"]}
        if "zakoncz-proces" not in (rodzic.get("akcje") or []) or _ostatnia_porazka_tego_celu(k, repair_queue.klucz_celu(k.ustawienia.serwer, AKCJA_ZOMBIE, cel_zombie)) is None:
            continue
        wynik.append(_zakoncz_proces(
            k, rodzic, alarm, f"Program nadrzędny {rodzic.get('nazwa')} (PID {rodzic['pid']}) nie odebrał zakończonego procesu {zombie['pid']} po sygnale SIGCHLD.",
            f"zombie-rodzic:{rodzic['pid']}", "Zakończ proces nadrzędny", [f"zombie {zombie['pid']} nadal jest na liście procesów"],
        ))
    # Wiele zapomnianych procesów naraz nie zalewa listy: najwięcej pamięci zajmują te, od których warto zacząć (reszta pojawi się, gdy te znikną).
    pojedyncze.sort(key=lambda wpis: -wpis[0])
    return [*(w for _, w in pojedyncze[:MAKS_PROCESOW_NA_KROK]), *wynik]


# --- 8. dysk nie nadąża -----------------------------------------------------------------------------------------------------------


class _WyborZapisu:
    """Wybór procesu do ograniczenia zapisu trzymany między krokami: wskazanie zmienia się z każdym pomiarem, a pozycja kolejki z innym celem co chwilę znikałaby i wracała."""

    def __init__(self) -> None:
        self.wynik: dict[str, Any] | None = None
        self.wybrano_o = 0.0
        self.proba_o = -1e9


@przygotowawca("io_throttle")
def io_throttle(k: Any, stan: dict[str, Any], opcje: dict[str, Any]) -> list[Propozycja | Decyzja]:
    """Alarm „dysk nie nadąża” (`dysk:psi-io_full10`): ograniczenie zapisu procesu z największym zapisem (dwa odczyty `/proc/<pid>/io`; klasa idle przy BFQ, inaczej limit cgroup
    jednostki), bez SSH, Dockera, baz danych, agenta kopii i procesów krytycznych. Wskazanie trzyma się przez pięć minut, a gdy procesu nie ma — „Wymaga decyzji”."""
    alarm = next((a for a in _alarmy(stan) if str(a.get("id", "")).startswith("dysk:psi-io_full10:")), None)
    if alarm is None:
        return []
    pamiec = k.pamiec("repair-io-wybor", _WyborZapisu)
    teraz = k.teraz_unix()
    problem = str(alarm.get("tekst") or "Dysk nie nadąża z odczytem i zapisem.")
    if teraz - pamiec.proba_o >= WYBOR_IO_PROBA_CO_S:
        # Wybór sprawdza się najwyżej co minutę (to dwa odczyty `/proc/<pid>/io` w odstępie 2 s) i trzyma, dopóki proces żyje, ale nie dłużej niż pięć minut.
        poprzedni = (pamiec.wynik or {}).get("wybrany")
        zyje = False
        if poprzedni is not None:
            try:
                processes.sprawdz_tozsamosc(k, poprzedni["propozycja"]["cel"]["pid"], poprzedni["propozycja"]["cel"]["start"])
                zyje = True
            except BladAkcji:
                zyje = False
        if not zyje or teraz - pamiec.wybrano_o > WYBOR_IO_WAZNOSC_S:
            pamiec.proba_o = teraz
            try:
                pamiec.wynik = repair_actions_io.select_io_writer(k, {"limit_mib": repair_actions_io.LIMIT_MIB_DEFAULT})
            except (BladAkcji, BladZrodla, OSError) as blad:
                pamiec.wynik = {"wybrany": None, "podsumowanie": f"Nie udało się wskazać procesu z największym zapisem: {getattr(blad, 'komunikat', blad)}"}
            pamiec.wybrano_o = teraz
    wybrany = (pamiec.wynik or {}).get("wybrany")
    if wybrany is None:
        powod = (pamiec.wynik or {}).get("podsumowanie") or "Nie ma procesu, którego zapis wolno ograniczyć."
        return [_decyzja(k, "io_throttle", problem, str(powod), name="Ogranicz zapis", kind="dysk", area="dyski", alarm_id=alarm["id"], cause="io-brak-procesu")]
    cel = wybrany["propozycja"]["cel"]
    prog = repair_actions_io.psi_threshold(k.ustawienia)
    if wybrany.get("mechanizm") == "ionice":
        polecenie = f"ionice -c 3 -p {cel['pid']}"
    else:
        polecenie = f"systemctl set-property --runtime {wybrany.get('jednostka')} IOWriteBandwidthMax={cel['urzadzenie']} {cel['limit_mib'] << 20}"
    return [Propozycja(
        preparer="io_throttle", server=k.ustawienia.serwer, action=AKCJA_OGRANICZ_ZAPIS, target=cel, name="Ogranicz zapis", kind="dysk", area="dyski", problem=problem,
        alarm_id=alarm["id"], cause=f"io:{cel['pid']}",
        plan=_plan(
            polecenie,
            [f"proces {wybrany['nazwa']} (PID {cel['pid']}) żyje (numer i czas startu)", "to nie SSH, Docker, kontener, baza danych, agent kopii ani proces krytyczny",
             f"mechanizm: {wybrany['mechanizm']}" + (" — limit dotyczy całej jednostki, nie jednego procesu" if wybrany.get("mechanizm") == "cgroup" else "")],
            [_kontrola("Ograniczenie zapisu", "ustawione", 60, 180), _kontrola("psi_io_full10", f"poniżej {prog:g}%", 60, 180)],
            _cofniecie_z_przebiegu(AKCJA_COFNIJ_OGRANICZENIE, "Przywrócenie poprzedniej klasy I/O procesu albo poprzednich limitów jednostki (zapisanych przed zmianą).", "niskie",
                                   "przywracane są wartości zapisane przed ograniczeniem"),
            "niskie", "ograniczenie spowalnia zapis wskazanego procesu, ale niczego nie zatrzymuje ani nie usuwa; jest odwracalne",
        ),
    )]


# --- 14. brak pamięci -------------------------------------------------------------------------------------------------------------------


@przygotowawca("memory_consumer_action")
def memory_consumer_action(k: Any, stan: dict[str, Any], opcje: dict[str, Any]) -> list[Propozycja | Decyzja]:
    """Przy alarmie braku pamięci (`pamiec:dostepna`, `pamiec:wymiana`, `pamiec:psi-pamiec_full10`): wybór największego i rosnącego procesu z próbek pamięci (tabela procesów
    tej samej próbki stanu) i naprawa `zakoncz-proces` (sierota, zapomniany, wstrzymany) albo `restart-uslugi` dla niekrytycznej usługi. Próbki pamięci dopisują się przy każdym
    kroku, żeby wzrost było widać, gdy alarm się pojawi. Brak bezpiecznego procesu to „Wymaga decyzji”; zwolnienie pamięci podręcznej nie jest propozycją (nie zwiększa pamięci dostępnej)."""
    if k.tabela_procesow:
        repair_actions_process.record_memory_sample(k, k.tabela_procesow)
    alarm = next((a for a in _alarmy(stan) if WZOR_ALARMU_PAMIECI.match(str(a.get("id", "")))), None)
    if alarm is None or not k.tabela_procesow:
        return []
    problem = str(alarm.get("tekst") or "Brakuje pamięci RAM.")
    odczyt = repair_actions_process.select_memory_consumer(k, None, k.tabela_procesow)
    wybrany = odczyt.get("wybrany")
    if wybrany is None:
        return [_decyzja(k, "memory_consumer_action", problem, str(odczyt.get("podsumowanie")), name="Zwolnij pamięć", kind="pamiec", area="pamiec", alarm_id=alarm["id"], cause="pamiec-brak-procesu")]
    propozycja = wybrany["propozycja"]
    dostepne = _slownik(stan.get("pamiec")).get("dostepne_b")
    rosnie = "rośnie" if wybrany.get("rosnie") else "jest największy"
    uslugi_stanu = _usluga_o_nazwie(stan, propozycja["cel"].get("jednostka", "")) if propozycja["akcja"] == AKCJA_RESTART_USLUGI else None
    if propozycja["akcja"] == AKCJA_RESTART_USLUGI and (uslugi_stanu is None or not uslugi_stanu.get("restart_dozwolony")):
        return [_decyzja(k, "memory_consumer_action", problem, f"{odczyt.get('podsumowanie')} Restart usługi {propozycja['cel'].get('jednostka')} nie jest dozwolony z tej strony.",
                         name="Zwolnij pamięć", kind="pamiec", area="pamiec", alarm_id=alarm["id"], cause="pamiec-restart-niedozwolony")]
    ma_dane = isinstance(dostepne, int)
    kontrole = [_kontrola("Proces" if propozycja["akcja"] == AKCJA_ZAKONCZ_PROCES else "ActiveState", "nie istnieje" if propozycja["akcja"] == AKCJA_ZAKONCZ_PROCES else "active", 60, 180)]
    if ma_dane:
        kontrole.append(_kontrola("Pamięć dostępna", "wzrost o co najmniej połowę pamięci procesu", 60, 180))
    kontrole.append(_kontrola("Alarm pamięci", "zniknął z listy alarmów", 60, 180))
    zakonczenie = propozycja["akcja"] == AKCJA_ZAKONCZ_PROCES
    polecenie = (f"SIGTERM do procesu {wybrany['nazwa']} (PID {wybrany['pid']}), po 10 s SIGKILL" if zakonczenie else f"systemctl restart {propozycja['cel']['jednostka']}")
    return [Propozycja(
        preparer="memory_consumer_action", server=k.ustawienia.serwer, action=propozycja["akcja"], target=propozycja["cel"], name="Zakończ proces" if zakonczenie else "Restart usługi",
        kind="pamiec", area="pamiec", problem=f"{problem} Proces {wybrany['nazwa']} (PID {wybrany['pid']}) {rosnie}: {bajty_tekst(wybrany['pamiec_b'])}.", alarm_id=alarm["id"],
        cause=f"pamiec:{wybrany['pid']}",
        plan=_plan(
            polecenie, ["proces nadal żyje i zajmuje co najmniej próg pamięci (256 MiB)", "to nie jest proces krytyczny, kontener ani maszyna", "usługa (przy restarcie) nie jest krytyczna dla serwera"],
            kontrole, None, propozycja.get("ryzyko") if propozycja.get("ryzyko") in ("niskie", "srednie", "wysokie") else "srednie",
            "zakończenie zwalnia pamięć procesu, ale przerywa jego pracę" if zakonczenie else "restart usługi na chwilę przerywa jej pracę i zwalnia jej pamięć",
            powod_braku_cofniecia="Zakończonego procesu nie da się wznowić." if zakonczenie else "Restart nie zmienia konfiguracji, więc nie ma czego cofać.",
            verify_extra=[{"id": "memory-release", "params": {"pamiec_procesu_b": int(wybrany["pamiec_b"]), "dostepne_przed_b": int(dostepne)}}] if ma_dane else [],
        ),
    )]


# --- 19. wdrożenie obszaru Danaco Config ---------------------------------------------------------------------------------------------------


class _ObszaryKonfiguracji:
    """Obszary repozytorium z różnicami (odczyt `danaco-config-deploy --check` jako root) trzymane przez kilka minut: polecenie jest kosztowne, a różnice zmieniają się rzadko."""

    def __init__(self) -> None:
        self.odczyt: dict[str, Any] | None = None
        self.blad: str | None = None
        self.odczytano_o = -1e9


@przygotowawca("config_deploy")
def config_deploy(k: Any, stan: dict[str, Any], opcje: dict[str, Any]) -> list[Propozycja | Decyzja]:
    """Alarm zgodności `kontrola:danaco-config:wdrozenie-<serwer>-danaco-server-config`: wdrożenie obszaru repozytorium konfiguracji (`danaco-config-deploy --deploy --area`) z kopią
    zmienianych plików, hasłem i cofnięciem z kopii; jedna pozycja na obszar z różnicami (odczyt co 10 minut). Monitor działa na jednym serwerze, więc alarm drugiego serwera daje
    tu „Wymaga decyzji” (naprawa należy do kolejki tamtego serwera). Różnice tylko w plikach poza wykazem też nie mają naprawy."""
    wynik: list[Propozycja | Decyzja] = []
    pamiec = k.pamiec("repair-config-obszary", _ObszaryKonfiguracji)
    for alarm in _alarmy(stan):
        dopasowanie = WZOR_ALARMU_KONFIGURACJI.match(str(alarm.get("id", "")))
        if not dopasowanie:
            continue
        serwer_alarmu = dopasowanie.group(1)
        problem = str(alarm.get("tekst") or f"Konfiguracja serwera {serwer_alarmu} różni się od repozytorium.")
        if serwer_alarmu != k.ustawienia.serwer:
            wynik.append(_decyzja(k, "config_deploy", problem, f"Alarm dotyczy serwera {serwer_alarmu}, a wdrożenie wykonuje się na tym serwerze. Otwórz Centrum napraw serwera {serwer_alarmu} "
                                  "albo użyj przycisku przygotowania naprawy w karcie alarmu (okno pokaże plan z --check).", name="Wdróż konfigurację", kind="konfiguracja", area="alarmy",
                                  alarm_id=alarm["id"], cause=f"konfiguracja-inny-serwer:{serwer_alarmu}"))
            continue
        teraz = k.teraz_unix()
        if pamiec.odczyt is None and pamiec.blad is None or teraz - pamiec.odczytano_o >= OBSZARY_KONFIGURACJI_CO_S:
            pamiec.odczytano_o = teraz
            try:
                pamiec.odczyt, pamiec.blad = repair_actions_config.deploy_areas(k), None
            except (BladAkcji, BladZrodla, OSError) as blad:
                pamiec.odczyt, pamiec.blad = None, str(getattr(blad, "komunikat", blad))
        if pamiec.odczyt is None:
            wynik.append(_decyzja(k, "config_deploy", problem, f"Nie udało się sprawdzić obszarów do wdrożenia: {pamiec.blad}", name="Wdróż konfigurację", kind="konfiguracja", area="alarmy",
                                  alarm_id=alarm["id"], cause="konfiguracja-bez-odczytu"))
            continue
        obszary = _lista(pamiec.odczyt.get("obszary"))
        if not obszary:
            wynik.append(_decyzja(k, "config_deploy", problem, "Różnice dotyczą plików poza wykazem wdrożenia albo kont (passwd, group): wdrożenie ich nie zmienia, to decyzja administratora.",
                                  name="Wdróż konfigurację", kind="konfiguracja", area="alarmy", alarm_id=alarm["id"], cause="konfiguracja-poza-wykazem"))
            continue
        for obszar in obszary:
            nazwa = str(obszar.get("obszar"))
            wynik.append(Propozycja(
                preparer="config_deploy", server=k.ustawienia.serwer, action=AKCJA_WDROZ_OBSZAR, target={"obszar": nazwa}, name=f"Wdróż obszar {nazwa}", kind="konfiguracja", area="alarmy",
                problem=problem, alarm_id=alarm["id"], cause=f"konfiguracja:{nazwa}:{obszar.get('plikow')}",
                plan=_plan(
                    f"danaco-config-deploy --deploy --area {nazwa} (po kopii każdego zmienianego pliku)",
                    [f"--check obszaru {nazwa} nadal kończy się kodem 1 ({obszar.get('plikow')} plików)", "repozytorium danaco-server-config nie ma zmian lokalnych", "do 200 plików w obszarze",
                     "wymaga ponownego hasła Danaco Official"],
                    [_kontrola("Zgodność obszaru", "--check kod 0", 0, 60), _kontrola("Kopie plików", "wszystkie istnieją", 0, 60)],
                    _cofniecie_z_przebiegu(AKCJA_COFNIJ_WDROZENIE, "Przywrócenie plików z kopii zapisanej przed wdrożeniem (pliki zmienione po wdrożeniu są pomijane); wymaga hasła.", "wysokie",
                                           "zmienia pliki systemowe z powrotem"),
                    "wysokie", "wdrożenie zmienia pliki systemowe, jednostki systemd, sudoers albo ustawienia ssh i fstab; błąd w nich może odciąć dostęp albo zatrzymać usługi",
                    needs_password=True, files=[str(p) for p in (obszar.get("przyklady") or [])[:5]],
                ),
            ))
    return wynik


# --- Caddy ------------------------------------------------------------------------------------------------------------------------------------


def _caddy_dziala(stan: dict[str, Any]) -> dict[str, Any] | None:
    return next((u for u in _lista(stan.get("uslugi")) if u.get("jednostka") in caddy_sites.JEDNOSTKI_CADDY and u.get("stan") == "dziala"), None)


@przygotowawca("caddy_reload")
def caddy_reload(k: Any, stan: dict[str, Any], opcje: dict[str, Any]) -> list[Propozycja | Decyzja]:
    """`przeladuj-caddy` (`caddy validate`, potem `systemctl reload`) przy awarii wielu witryn serwera naraz (zbiorczy alarm stron `strony:serwer-<serwer>`), gdy sama usługa Caddy działa,
    oraz gdy kontrola e-kancelaria.app zgłasza błąd, a wszystkie jednostki składników z mapy monitora działają. Gdy Caddy nie działa, jest to sprawa
    `service_start`; poprawność plików sprawdza okno zatwierdzenia (`caddy validate`)."""
    caddy = _caddy_dziala(stan)
    if caddy is None:
        return []
    alarm = next((a for a in _alarmy(stan) if a.get("id") == f"strony:serwer-{k.ustawienia.serwer}:krytyczny"), None)
    problem = str(alarm.get("tekst")) if alarm is not None and alarm.get("tekst") else None
    cause = "caddy:witryny-serwera"
    if alarm is None:
        alarm, problem, cause = _alarm_ekancelarii_bez_awarii_skladnikow(stan)
        if alarm is None:
            return []
    krytyczna = bool(caddy.get("krytyczna"))
    return [Propozycja(
        preparer="caddy_reload", server=k.ustawienia.serwer, action=AKCJA_PRZELADUJ_CADDY, target={}, name="Przeładuj Caddy", kind="usluga", area="witryny", problem=str(problem),
        alarm_id=alarm["id"], cause=cause,
        plan=_plan(
            f"caddy validate, potem systemctl reload {caddy.get('jednostka')}",
            ["usługa Caddy działa", "caddy validate przechodzi na plikach ustawień (sprawdza okno zatwierdzenia)", "alarm stron nadal trwa"],
            [_kontrola("Usługa Caddy", "active", 5, 60), _kontrola("Port 443", "odpowiada", 5, 60), _kontrola("Alarm", "zniknął z listy alarmów", 5, 60)], None,
            _ryzyko("niskie", krytyczna), "to usługa krytyczna dla serwera (HTTPS)" if krytyczna else "przeładowanie jest łagodne i nie przerywa połączeń, a pliki przechodzą sprawdzenie",
            powod_braku_cofniecia="Przeładowanie stosuje pliki z dysku; poprzednich ustawień nie przywróci żaden przycisk (popraw plik i przeładuj Caddy jeszcze raz).",
        ),
    )]


def _alarm_ekancelarii_bez_awarii_skladnikow(stan: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None, str]:
    """Kontrola monitora e-kancelaria.app w stanie `blad` (nie biznesowa), której składniki z mapy jednostek wszystkie działają: wtedy winny może być Caddy, a nie składnik."""
    uslugi = {u.get("jednostka"): u for u in _lista(stan.get("uslugi"))}
    for zrodlo in _lista(_slownik(stan.get("kontrole")).get("zrodla")):
        if zrodlo.get("zrodlo") != ZRODLO_KONTROLI_EKANCELARII or zrodlo.get("blad") or zrodlo.get("nieswieze"):
            continue
        for kontrola in _lista(zrodlo.get("kontrole")):
            klucz = kontrola.get("klucz")
            if kontrola.get("stan") != "blad" or not isinstance(klucz, str) or klucz in KONTROLE_BIZNESOWE:
                continue
            jednostka = DOMYSLNA_MAPA_KONTROLI_EKANCELARII.get(klucz)
            if jednostka is None or uslugi.get(jednostka, {}).get("stan") != "dziala":
                continue
            alarm = _alarm_o_id(stan, f"kontrola:{ZRODLO_KONTROLI_EKANCELARII}:{klucz}:krytyczny")
            if alarm is not None:
                return alarm, f"e-kancelaria.app: {kontrola.get('tekst') or kontrola.get('nazwa') or klucz} (jednostka {jednostka} działa)", f"caddy:kontrola:{klucz}"
    return None, None, ""


# --- dostęp ----------------------------------------------------------------------------------------------------------------------------------


class _PlanDostepu:
    """Plan przywracania dostępu (klucze, ustawienia sshd, tunel) odczytywany co minutę: porównanie z wzorcem czyta pliki kluczy i konfiguracji ssh."""

    def __init__(self) -> None:
        self.plan: dict[str, list[str]] | None = None
        self.odczytano_o = -1e9


def _dostep(k: Any) -> Dostep:
    return Dostep(k.ustawienia, k.wykonawca)


@przygotowawca("access_restore")
def access_restore(k: Any, stan: dict[str, Any], opcje: dict[str, Any]) -> list[Propozycja | Decyzja]:
    """Różnica dostępu ze wzorcem (`Dostep.plan`, bez alarmu: dostęp ma własną stronę): `przywroc-klucze-ssh`, gdy różnią się tylko klucze, inaczej `przywroc-dostep` (klucze, pliki
    `sshd_config.d`, tunel). Bez zapamiętanego wzorca nie ma co przywracać. Tunel wymaga uprawnienia polkit (preflight): sam tunel bez uprawnienia to „Wymaga decyzji”, a razem
    z kluczami naprawa ma w planie uwagę, że część „tunel” się nie powiedzie."""
    pamiec = k.pamiec("repair-dostep-plan", _PlanDostepu)
    teraz = k.teraz_unix()
    if teraz - pamiec.odczytano_o >= PLAN_DOSTEPU_CO_S:
        pamiec.odczytano_o = teraz
        try:
            pamiec.plan = _dostep(k).plan()
        except (BladBrakuWzorca, BladZrodla, OSError):
            pamiec.plan = None
    plan = pamiec.plan
    if not plan or not any(plan.values()):
        return []
    roznice = [*plan["klucze"], *plan["sshd"], *plan["tunel"]]
    problem = "Dostęp do serwera różni się od zapamiętanego wzorca: " + " ".join(roznice[:3]) + (f" (i {len(roznice) - 3} kolejnych)" if len(roznice) > 3 else "")
    tylko_klucze = not plan["sshd"] and not plan["tunel"]
    uwagi: list[str] = []
    if plan["tunel"]:
        kontrola = repair_preflight.przeladowanie_sieci(k)
        if not kontrola.ok:
            if not plan["klucze"] and not plan["sshd"]:
                return [_decyzja(k, "access_restore", problem, str(kontrola.powod), name="Przywróć dostęp", kind="dostep", area="dostep", cause="dostep-tunel-brak-uprawnien")]
            uwagi.append(f"część „tunel” się nie powiedzie: {kontrola.powod}")
    akcja = AKCJA_PRZYWROC_KLUCZE if tylko_klucze else AKCJA_PRZYWROC_DOSTEP
    kontrole = [_kontrola("Klucze logowania", "zgodne ze wzorcem", 0, 30)]
    if not tylko_klucze:
        kontrole += [_kontrola("Ustawienia SSH", "zgodne ze wzorcem", 0, 30), _kontrola("Tunel", "zgodny ze wzorcem", 0, 30)]
    kontrole.append(_kontrola("sshd -t", "ustawienia poprawne", 0, 30))
    zmienia_pliki = bool(plan["klucze"] or plan["sshd"])
    return [Propozycja(
        preparer="access_restore", server=k.ustawienia.serwer, action=akcja, target={}, name="Przywróć klucze SSH" if tylko_klucze else "Przywróć dostęp", kind="dostep", area="dostep",
        problem=problem, cause="dostep:" + "|".join(sorted(roznice))[:200],
        plan=_plan(
            "dopisanie brakujących kluczy SSH i poprawa praw plików authorized_keys do wzorca (obcych kluczy nie usuwa)" if tylko_klucze
            else "przywrócenie kluczy SSH, plików sshd_config.d i tunelu do zapamiętanego wzorca; nowe ustawienia sshd obowiązują dopiero po sshd -t",
            ["wzorzec dostępu jest zapamiętany", *roznice[:6], *uwagi], kontrole, None, "srednie" if zmienia_pliki else "niskie",
            "zmienia pliki kluczy logowania lub ustawień SSH, ale tylko do stanu uznanego wcześniej za poprawny" if zmienia_pliki else "restart tunelu przerywa połączenia przez tunel tylko na chwilę",
            powod_braku_cofniecia="Poprzednia treść plików wraca na miejsce tylko przy błędzie w trakcie zapisu; potem cofa się je ręcznie albo zapamiętując wzorzec od nowa.",
            changes=roznice[:12],
        ),
    )]
