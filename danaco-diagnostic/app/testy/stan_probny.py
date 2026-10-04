"""Stan zbiorczy w kształcie kontraktu, z przypadkami brzegowymi, do testów strony w przeglądarce (bez zbierania z systemu)."""

from datetime import datetime, timedelta, timezone
from typing import Any

GIB = 1024 ** 3
MIB = 1024 ** 2


def _iso(czas: datetime) -> str:
    return czas.strftime("%Y-%m-%dT%H:%M:%SZ")


def _proces(pid: int, nazwa: str, grupa: str, teraz: datetime, *, pamiec_b: int = 50 * MIB, swap_b: int = 0, cpu: float = 0.5,
            wiek_s: int = 7200, akcje: tuple[str, ...] = ("zakoncz-proces",), powod: str | None = None, skutek: str | None = None,
            blokada: str | None = None, ryzyko: str = "srednie", stan: str = "S", uzytkownik: str = "admin") -> dict[str, Any]:
    return {
        "pid": pid, "start": str(1000 + pid), "uzytkownik": uzytkownik, "nazwa": nazwa, "polecenie": f"/usr/bin/{nazwa} --opcja wartosc", "stan": stan,
        "od": _iso(teraz - timedelta(seconds=wiek_s)), "wiek_s": wiek_s, "cpu_proc": cpu, "pamiec_b": pamiec_b, "swap_b": swap_b, "grupa": grupa,
        "powod": powod, "skutek": skutek, "akcje": list(akcje), "krytyczny": not akcje and stan != "Z", "blokada": blokada, "ryzyko": ryzyko,
    }


def _trend(teraz: datetime) -> dict[str, Any]:
    punkty = []
    for i in range(60):
        skok = 25.0 if i in (20, 21, 45) else 0.0
        punkty.append({
            "t": _iso(teraz - timedelta(minutes=59 - i)), "cpu_proc": round(8 + (i % 7) + skok, 1), "pamiec_uzyta_proc": round(21.0 + i * 0.01, 1),
            "swap_uzyte_b": 9 * GIB, "obciazenie": round(2.0 + (i % 5) * 0.3, 2), "psi_cpu": 12.0 if skok else 0.0, "psi_pamiec": 0.0, "psi_io": 6.0 if i > 50 else 0.0,
        })
    return {"krok_s": 60, "punkty": punkty}


def serwer_naprawczy(teraz: datetime) -> dict[str, Any]:
    krytyczny = _proces(1, "systemd", "init.scope", teraz, akcje=(), blokada="To pierwszy proces systemu (systemd). Jego zakończenie zatrzymałoby cały serwer.", ryzyko="wysokie", uzytkownik="root")
    glowny_kontenera = _proces(544015, "minio", "kontener nexus-minio-1", teraz, pamiec_b=215 * MIB, skutek="To główny proces kontenera nexus-minio-1 — jego zakończenie zatrzyma cały kontener.", ryzyko="wysokie")
    sirota = _proces(7001, "node", "session-12.scope (admin)", teraz, pamiec_b=190 * MIB, powod="Katalog roboczy procesu został usunięty albo przeniesiony do kosza.", ryzyko="niskie")
    zapomniany = _proces(7002, "python3", "session-12.scope (admin)", teraz, pamiec_b=80 * MIB, cpu=0.0, wiek_s=86400, powod="Działa od 1 dzień 0 h i prawie nie używa procesora (0,0% przez ostatnie 10 minut) — wygląda na pozostałość po próbach.", ryzyko="niskie")
    wiszacy = _proces(7003, "tar", "session-13.scope (admin)", teraz, stan="D", powod="Proces od co najmniej 10 sekund czeka na dysk lub urządzenie (stan D). Dopóki czeka, system nie pozwala go zakończyć.", akcje=(),
                      blokada="Proces czeka na dysk lub urządzenie (stan D) i dopóki czeka, system nie pozwala go zakończyć. Trzeba usunąć przyczynę: sprawdzić dysk albo udział sieciowy.")
    zatrzymany = _proces(7004, "vim", "session-13.scope (admin)", teraz, stan="T", powod="Proces został wstrzymany (stan T) i nic nie robi, dopóki ktoś go nie wznowi.", ryzyko="niskie")
    sesja_chroniona = {**_proces(7100, "ccd-cli/2.1.286", "session-12.scope (admin)", teraz, pamiec_b=350 * MIB, akcje=(), ryzyko="wysokie",
                                 blokada="To sesja Claude Code, w której ostatnio trwała praca. Jej zakończenie przerwałoby tę pracę — zakończ ją w aplikacji Claude."),
                       "konto": "admin", "katalog_roboczy": "/danaco/nexus/nexus-ai", "wersja": "2.1.286", "podprocesy": 5, "rodzaj": "sesja", "ostatnia_aktywnosc": _iso(teraz)}
    sesja_stara = {**_proces(7101, "ccd-cli/2.1.284", "session-12.scope (admin)", teraz, pamiec_b=120 * MIB, ryzyko="srednie"),
                   "konto": "admin", "katalog_roboczy": "/danaco/nexus/stara-sesja", "wersja": "2.1.284", "podprocesy": 0, "rodzaj": "sesja", "ostatnia_aktywnosc": None}
    podagent = {**_proces(7102, "ccd-cli", "session-12.scope (admin)", teraz, pamiec_b=60 * MIB), "konto": "admin", "nazwa": None, "katalog_roboczy": "/danaco/cache/tmp/projekt",
                "wersja": None, "podprocesy": 1, "rodzaj": "podagent", "ostatnia_aktywnosc": None}
    return {
        "serwer": "danaco-nexus", "osiagalny": True, "zebrano": _iso(teraz), "czas_zbierania_ms": 420, "rozruch": _iso(teraz - timedelta(days=5, hours=3)), "jadro": "7.0.0-34-generic",
        "system": "Ubuntu 26.04.1 LTS", "wersja_programu": "probna",
        "procesor": {"watki": 32, "uzycie_proc": 28.3, "obciazenie": [3.1, 2.4, 1.8],
                     "psi": {"cpu_some10": 0.1, "cpu_some60": 0.1, "pamiec_some10": 0.0, "pamiec_full10": 0.0, "io_some10": 14.0, "io_full10": 12.0},
                     "najwiecej": [_proces(8001, "rg", "session-12.scope (root)", teraz, pamiec_b=1500 * MIB, cpu=469.2, wiek_s=86), _proces(8002, "node", "session-12.scope (admin)", teraz, cpu=88.0)]},
        "pamiec": {"razem_b": 128 * GIB, "dostepne_b": 100 * GIB, "uzyte_b": 20 * GIB, "podreczna_b": 80 * GIB, "wolne_b": 28 * GIB, "swap_razem_b": 16 * GIB, "swap_uzyte_b": 10 * GIB,
                   "swap_procesow_b": 9 * GIB, "wymiana_we_na_s": 3, "wymiana_wy_na_s": 0, "oom_od_rozruchu": 2,
                   "grupy": [{"nazwa": "session-12.scope (admin)", "rodzaj": "sesja", "pamiec_b": 4 * GIB, "swap_b": 3 * GIB, "procesy": 90, "uwaga": "Większość danych tej grupy (3,0 GiB) system przeniósł z pamięci RAM na dysk (do swapu), bo dawno ich nie używała."},
                             {"nazwa": "danaco-nexus-api.service", "rodzaj": "usluga", "pamiec_b": 1 * GIB, "swap_b": 0, "procesy": 1, "uwaga": None},
                             {"nazwa": "kontener nexus-minio-1", "rodzaj": "kontener", "pamiec_b": 215 * MIB, "swap_b": 15 * MIB, "procesy": 2, "uwaga": "Procesy do przejrzenia — zakończone, nieodebrane (zombie): 1."},
                             {"nazwa": "session-5.scope (agent)", "rodzaj": "uzytkownik", "pamiec_b": 30 * MIB, "swap_b": 0, "procesy": 4, "uwaga": None},
                             {"nazwa": "Jądro systemu", "rodzaj": "jadro", "pamiec_b": 0, "swap_b": 0, "procesy": 380, "uwaga": None}],
                   "najwieksze": [glowny_kontenera, sesja_chroniona, krytyczny, zapomniany],
                   "najwieksze_swap": [_proces(5260, "clamd", "kontener nexus-clamav-1", teraz, pamiec_b=250 * MIB, swap_b=700 * MIB, skutek="Proces działa w kontenerze nexus-clamav-1 — program w środku może przestać działać poprawnie.")]},
        "dyski": [{"punkt": "/", "urzadzenie": "/dev/md3", "system_plikow": "ext4", "razem_b": 30 * GIB, "wolne_b": 18 * GIB, "uzycie_proc": 40.0, "inody_proc": 17.7},
                  {"punkt": "/danaco", "urzadzenie": "/dev/md5", "system_plikow": "ext4", "razem_b": 1800 * GIB, "wolne_b": 216 * GIB, "uzycie_proc": 88.0, "inody_proc": 14.4},
                  {"punkt": "/boot/efi", "urzadzenie": "/dev/md1", "system_plikow": "vfat", "razem_b": 511 * MIB, "wolne_b": 508 * MIB, "uzycie_proc": 0.6, "inody_proc": None}],
        "uslugi": [
            {"jednostka": "danaco-nexus-api.service", "opis": "Danaco Nexus — API", "stan": "dziala", "pod_stan": "running", "od": _iso(teraz - timedelta(hours=4)), "pid": 100, "pamiec_b": 1 * GIB, "restarty": 0, "restart_dozwolony": True, "autostart": True, "uwaga": None},
            {"jednostka": "ssh.service", "opis": "OpenBSD Secure Shell server", "stan": "dziala", "pod_stan": "running", "od": _iso(teraz - timedelta(days=5)), "pid": 101, "pamiec_b": 8 * MIB, "restarty": 0, "restart_dozwolony": False, "autostart": True, "uwaga": None},
            {"jednostka": "danaco-zapis-kontrola.service", "opis": "Danaco: kontrola zapisu programów", "stan": "awaria", "pod_stan": "failed", "od": _iso(teraz - timedelta(hours=10)), "pid": None, "pamiec_b": None, "restarty": 0, "restart_dozwolony": True, "autostart": False, "uwaga": "Przyczyna: program usługi zakończył pracę z błędem (kod wyjścia różny od 0). Od tego czasu usługa nie działa — sprawdź jej dziennik albo uruchom ją ponownie."},
            {"jednostka": "danaco-kosz-czysc.service", "opis": "Czyszczenie kosza", "stan": "zatrzymana", "pod_stan": "dead", "od": _iso(teraz - timedelta(hours=2)), "pid": None, "pamiec_b": None, "restarty": 0, "restart_dozwolony": True, "autostart": False, "uwaga": None},
            {"jednostka": "danaco-poczta.service", "opis": "Danaco: poczta", "stan": "uruchamia", "pod_stan": "start", "od": _iso(teraz - timedelta(seconds=5)), "pid": None, "pamiec_b": None, "restarty": 4, "restart_dozwolony": True, "autostart": True, "uwaga": None},
        ],
        "kontenery": {"dostepne": True, "powod": None, "lista": [
            {"nazwa": "nexus-api-1", "obraz": "nexus-api:latest", "stan": "dziala", "zdrowie": "zdrowy", "od": _iso(teraz - timedelta(days=2)), "pamiec_b": 120 * MIB, "kod_wyjscia": None, "restarty": 0, "projekt": "nexus"},
            {"nazwa": "nexus-minio-1", "obraz": "minio/minio:latest", "stan": "dziala", "zdrowie": "chory", "od": _iso(teraz - timedelta(days=3)), "pamiec_b": 215 * MIB, "kod_wyjscia": None, "restarty": 1, "projekt": "nexus"},
            {"nazwa": "nexus-migracja-1", "obraz": "nexus-api:latest", "stan": "zatrzymany", "zdrowie": None, "od": _iso(teraz - timedelta(days=2)), "pamiec_b": None, "kod_wyjscia": 0, "restarty": 0, "projekt": "nexus"},
            {"nazwa": "nexus-test-1", "obraz": "nexus-test:latest", "stan": "zatrzymany", "zdrowie": None, "od": _iso(teraz - timedelta(hours=9)), "pamiec_b": None, "kod_wyjscia": 137, "restarty": 0, "projekt": None},
            {"nazwa": "nexus-worker-1", "obraz": "nexus-worker:latest", "stan": "restartuje", "zdrowie": None, "od": _iso(teraz - timedelta(minutes=1)), "pamiec_b": None, "kod_wyjscia": None, "restarty": 12, "projekt": "nexus"},
        ]},
        "procesy": {"liczba": 300, "watki": 3300,
                    "zombie": [{"pid": 544240, "nazwa": "setup.sh", "od": _iso(teraz - timedelta(days=3, hours=12)), "rodzic": glowny_kontenera}],
                    "sieroty": [sirota], "zapomniane": [zapomniany], "wiszace": [wiszacy], "zatrzymane": [zatrzymany]},
        "maszyny": {"dostepne": True, "powod": None, "strefy": [
            {"strefa": "windows", "gniazda": 2, "wolne_gb": 85.3, "kolejka": 1, "maszyny": [
                {"gniazdo": 1, "stan": "dziala", "sesja": "admin-cli", "wlasciciel": "admin", "rola": "budowa aplikacji", "od": _iso(teraz - timedelta(minutes=40)), "podejrzenie_zawieszenia": False,
                 "powod_podejrzenia": None, "trwa_s": 2400, "bezczynna_s": 30, "akcje": ["zatrzymaj-maszyne"]},
                {"gniazdo": 2, "stan": "zatrzymana", "sesja": None, "wlasciciel": None, "rola": None, "od": None, "podejrzenie_zawieszenia": False, "powod_podejrzenia": None, "trwa_s": None, "bezczynna_s": None, "akcje": []}]},
            {"strefa": "linux", "gniazda": 2, "wolne_gb": 26.4, "kolejka": 0, "maszyny": [
                {"gniazdo": 1, "stan": "dziala", "sesja": "agent-cli", "wlasciciel": "agent", "rola": None, "od": _iso(teraz - timedelta(hours=3)), "podejrzenie_zawieszenia": True,
                 "powod_podejrzenia": "Bezczynna od ponad godziny, ale sesja trwa.", "trwa_s": 10800, "bezczynna_s": 4000, "akcje": ["zatrzymaj-maszyne"]},
                {"gniazdo": 2, "stan": "zatrzymana", "sesja": None, "wlasciciel": None, "rola": None, "od": None, "podejrzenie_zawieszenia": False, "powod_podejrzenia": None, "trwa_s": None, "bezczynna_s": None, "akcje": []}]}]},
        "siec": {"interfejsy": [{"nazwa": "enp6s0", "rola": "publiczny", "stan": "dziala", "adresy": ["5.39.69.152/24"], "mtu": 1500},
                                {"nazwa": "enp7s0", "rola": "vrack", "stan": "dziala", "adresy": ["10.10.0.2/24"], "mtu": 9000},
                                {"nazwa": "danaco-vrack", "rola": "wireguard", "stan": "dziala", "adresy": ["10.77.0.2/24"], "mtu": 1420},
                                {"nazwa": "docker0", "rola": "kontenery", "stan": "dziala", "adresy": ["172.17.0.1/16"], "mtu": 1500}],
                 "wireguard": {"jest": True, "port": 51820, "peery": [
                     {"nazwa": "danaco-server", "adres": "10.77.0.1/32", "ostatnie_uzgodnienie": _iso(teraz - timedelta(seconds=20)), "odebrano_b": 5 * GIB, "wyslano_b": 3 * GIB},
                     {"nazwa": "komputer", "adres": "10.77.0.10/32", "ostatnie_uzgodnienie": None, "odebrano_b": 0, "wyslano_b": 0}]},
                 "sasiedzi": [{"serwer": "danaco-server", "droga": "wireguard", "osiagalny": True, "opoznienie_ms": 2.1, "ostatni_kontakt": _iso(teraz), "powod": None}],
                 "monitoring_sieci": {"dostepne": True, "powod": None, "wygenerowano": _iso(teraz), "sprawdzenia": [
                     {"nazwa": "vRack: ping drugiego serwera", "stan": "ok", "szczegoly": "0,4 ms"}, {"nazwa": "WireGuard: komputer właściciela", "stan": "uwaga", "szczegoly": "brak uzgodnienia"}]}},
        "sesje": {"claude": [sesja_chroniona, sesja_stara, podagent],
                  "katalogi": [{"konto": "admin", "aktywne": 3, "razem": 61, "ostatnia_aktywnosc": _iso(teraz)}, {"konto": "agent", "aktywne": 0, "razem": 2, "ostatnia_aktywnosc": _iso(teraz - timedelta(days=1))}]},
        "kosz": {"dostepne": True, "rozmiar_b": 41 * GIB, "wpisy": 218, "najstarszy": _iso(teraz - timedelta(hours=20)), "nastepne_czyszczenie": _iso(teraz + timedelta(hours=9)), "zmierzono": _iso(teraz)},
        "alarmy": [
            {"poziom": "krytyczny", "obszar": "dysk", "tekst": "Programy stoją, bo dysk nie nadąża z odczytem i zapisem (37% czasu w ostatnich 10 sekundach). Serwer zwalnia.", "od": _iso(teraz - timedelta(minutes=1)), "cel": None},
            {"poziom": "ostrzezenie", "obszar": "usluga", "tekst": "Usługa danaco-zapis-kontrola.service zatrzymała się z błędem. Przyczyna: program usługi zakończył pracę z błędem (kod wyjścia różny od 0). Od tego czasu usługa nie działa — sprawdź jej dziennik albo uruchom ją ponownie.", "od": _iso(teraz - timedelta(hours=10)), "cel": "danaco-zapis-kontrola.service"},
            {"poziom": "informacja", "obszar": "proces", "tekst": "Proces setup.sh (PID 544240) zakończył pracę, ale od 3 dni 12 h pozostaje na liście procesów (zombie), bo program nadrzędny minio nie odebrał informacji o jego końcu. Nie zajmuje pamięci; zniknie po zakończeniu programu nadrzędnego.", "od": _iso(teraz - timedelta(days=3)), "cel": 544240}],
        "trend": _trend(teraz),
    }


def serwer_drugi(teraz: datetime) -> dict[str, Any]:
    stan = serwer_naprawczy(teraz)
    stan.update({"serwer": "danaco-server", "system": "Ubuntu 26.04.1 LTS", "alarmy": []})
    stan["maszyny"] = {"dostepne": True, "powod": None, "strefy": []}
    stan["siec"]["wireguard"] = {"jest": False, "port": None, "peery": []}
    stan["siec"]["monitoring_sieci"] = None
    stan["siec"]["sasiedzi"] = [{"serwer": "danaco-nexus", "droga": "ssh", "osiagalny": True, "opoznienie_ms": 2.6, "ostatni_kontakt": _iso(teraz), "powod": None}]
    stan["procesy"] = {"liczba": 120, "watki": 700, "zombie": [], "sieroty": [], "zapomniane": [], "wiszace": [], "zatrzymane": []}
    stan["sesje"] = {"claude": [], "katalogi": []}
    return stan


def stan_zbiorczy(adresy_strony: list[str], teraz: datetime | None = None) -> dict[str, Any]:
    teraz = teraz or datetime.now(timezone.utc)
    return {
        "wersja_kontraktu": 1, "wygenerowano": _iso(teraz), "zrodlo": "danaco-nexus", "kolejnosc": ["danaco-nexus", "danaco-server"], "adresy_strony": adresy_strony,
        "serwer_akcji": "danaco-nexus", "akcje_mozliwe": True, "akcje_powod": None,
        "serwery": {"danaco-nexus": serwer_naprawczy(teraz), "danaco-server": serwer_drugi(teraz)},
    }
