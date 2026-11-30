# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Stan zbiorczy w kształcie kontraktu, z przypadkami brzegowymi, do testów strony w przeglądarce (bez zbierania z systemu)."""

from datetime import datetime, timedelta, timezone
from typing import Any

from danaco_diagnostic import service_descriptions, disk_health

GIB = 1024 ** 3
MIB = 1024 ** 2


def _iso(czas: datetime) -> str:
    return czas.strftime("%Y-%m-%dT%H:%M:%SZ")


def _proces(pid: int, nazwa: str, grupa: str, teraz: datetime, *, pamiec_b: int = 50 * MIB, swap_b: int = 0, cpu: float = 0.5,
            wiek_s: int = 7200, akcje: tuple[str, ...] = ("zakoncz-proces",), powod: str | None = None, skutek: str | None = None,
            niemozliwe: str | None = None, ryzyko: str = "srednie", stan: str = "S", uzytkownik: str = "admin", rola: str = "zwykly",
            niemozliwe_rodzaj: str | None = None, polecenie: str | None = None, krytyczny_rodzaj: str | None = None) -> dict[str, Any]:
    pelne = polecenie or f"/usr/bin/{nazwa} --opcja wartosc"
    return {
        "pid": pid, "start": str(1000 + pid), "uzytkownik": uzytkownik, "nazwa": nazwa, "polecenie": pelne if len(pelne) <= 200 else pelne[:199] + "…", "stan": stan,
        "od": _iso(teraz - timedelta(seconds=wiek_s)), "wiek_s": wiek_s, "cpu_proc": cpu, "pamiec_b": pamiec_b, "swap_b": swap_b, "grupa": grupa,
        "powod": powod, "skutek": skutek, "akcje": list(akcje), "krytyczny": krytyczny_rodzaj is not None, "krytyczny_rodzaj": krytyczny_rodzaj, "niemozliwe": niemozliwe, "ryzyko": ryzyko,
        "niemozliwe_rodzaj": niemozliwe_rodzaj, "rola": rola, "polecenie_pelne": pelne, "katalog_roboczy": f"/danaco-nexus/danaco-projects/{nazwa}", "ppid": 1,
        "rodzic_nazwa": "systemd", "watki": 4, "potomne": 0, "cpu_10min_proc": cpu,
    }


def _dlugie_polecenie() -> str:
    """Polecenie dłuższe niż 900 znaków: w tabeli jedna linia, na stronie szczegółów całość z przenoszeniem."""
    opcje = " ".join(f"--parametr-numer-{i}=/danaco-nexus/danaco-projects/przyklad/katalog-{i}/plik.json" for i in range(16))
    return f"/usr/bin/node /danaco-nexus/danaco-projects/przyklad/serwer.js {opcje} --token=•••"


def _glowny_dlugiego_kontenera(i: int, teraz: datetime) -> dict[str, Any]:
    """Główny proces kontenera o długiej nazwie (jak na danaco-nexus): sprawdza, czy tabele mieszczą długie nazwy i plakietki ról."""
    kontener = f"nexus-one2-przedsionek-account-sync-{i}"
    return _proces(9000 + i, f"node sync-main-{i}.js", f"kontener {kontener}", teraz, pamiec_b=(60 - i) * MIB, swap_b=(40 - i % 40) * MIB, cpu=0.1 * i,
                   rola="glowny-kontenera", ryzyko="wysokie", skutek=f"To główny proces kontenera {kontener} — jego zakończenie zatrzyma cały kontener.",
                   polecenie=f"/usr/local/bin/node /app/dist/sync-main-{i}.js --config=/app/konfiguracja/przedsionek-{i}.json")


def _zwykle_procesy(teraz: datetime, ile: int) -> list[dict[str, Any]]:
    return [_glowny_dlugiego_kontenera(i, teraz) if i % 3 == 0 else
            _proces(9000 + i, f"praca-{i:02d}", f"danaco-praca-{i % 5}.service", teraz, pamiec_b=(60 - i) * MIB, cpu=0.1 * i, rola="czesc-uslugi",
                    skutek=f"Proces należy do usługi danaco-praca-{i % 5}.service — usługa może działać dalej bez niego albo przestać działać poprawnie.")
            for i in range(ile)]


def _grupowy(p: dict[str, Any]) -> dict[str, Any]:
    return {pole: p[pole] for pole in ("pid", "start", "nazwa", "pamiec_b", "swap_b", "cpu_proc")}


SKUTKI_PROBNE_SSH = {
    "zatrzymanie": "Zatrzymanie przerwie dostęp do serwera przez SSH: nie zalogujesz się do niego, dopóki usługa nie zostanie uruchomiona ponownie (na konsoli serwera albo z drugiego serwera).",
    "wylaczenie": "Po następnym uruchomieniu serwera nie dałoby się do niego wejść przez SSH.",
    "restart": "Gdyby po ponownym uruchomieniu SSH nie wystartowało (np. po błędzie w ustawieniach), dostęp do serwera przez SSH zostałby odcięty.",
}


def _akcje_i_blokady(wynik: dict[str, Any]) -> tuple[list[str], dict[str, str]]:
    """Działania usługi o danym stanie; żadna usługa nie jest zablokowana (usługa krytyczna ma tylko opis skutków)."""
    akcje: list[str] = []
    if wynik["stan"] == "dziala":
        akcje += ["zatrzymaj-usluge", "restart-uslugi"]
    elif wynik["stan"] in ("zatrzymana", "awaria"):
        akcje.append("uruchom-usluge")
    if wynik["autostart"] is True:
        akcje.append("wylacz-usluge-przy-starcie")
    elif wynik["autostart"] is False:
        akcje.append("wlacz-usluge-przy-starcie")
    return akcje, {}


def _usluga(jednostka: str, opis: str, stan: str, teraz: datetime, **pola: Any) -> dict[str, Any]:
    wynik = {
        "jednostka": jednostka, "opis": opis, "stan": stan, "pod_stan": "running" if stan == "dziala" else "dead", "od": _iso(teraz - timedelta(hours=4)),
        "pid": 100 if stan == "dziala" else None, "pamiec_b": 40 * MIB if stan == "dziala" else None, "restarty": 0, "restart_dozwolony": True, "autostart": True,
        "uwaga": None, "wynik": "success", "kod_wyjscia": None, "sygnal": None, "uruchomiono": _iso(teraz - timedelta(hours=4)), "zakonczono": None,
        "wyzwalacze": [], "typ": "simple", "restart_polityka": "on-failure", "dodatkowa": False, "niewczytana": False, "wlasna": jednostka.startswith("danaco-"), "zamaskowana": False,
        "sciezka_jednostki": f"/etc/systemd/system/{jednostka}", "katalog_roboczy": "/srv/dane" if jednostka.startswith("danaco-") else None,
    }
    opis_prosty = service_descriptions.opisz_usluge(jednostka, opis)
    wynik.update({"projekt": opis_prosty.projekt, "waznosc": opis_prosty.waznosc, "opis_prosty": opis_prosty.tekst})
    wynik.update(pola)
    wynik.setdefault("plik_jednostki", "enabled" if wynik["autostart"] else ("disabled" if wynik["autostart"] is False else None))
    akcje, blokady = _akcje_i_blokady(wynik)
    wynik.setdefault("akcje", akcje)
    wynik.setdefault("blokady", blokady)
    return wynik


def _zadanie(timer: str, opis: str, harmonogram: str, teraz: datetime, **pola: Any) -> dict[str, Any]:
    wynik = {
        "zadanie": timer, "usluga": timer.replace(".timer", ".service"), "opis": opis, "grupa": "danaco", "harmonogram": harmonogram, "okres_s": 86400, "wlaczone": True,
        "timer_awaria": False, "autostart": True, "zmiana_mozliwa": True, "krytyczne": False, "uruchomienie_grozne": False, "uruchom_mozliwe": True, "dziala_teraz": False,
        "ostatnie": _iso(teraz - timedelta(hours=2)), "nastepne": _iso(teraz + timedelta(hours=10)), "wynik": "sukces", "wynik_systemd": "success", "kod_wyjscia": None,
        "sygnal": None, "komunikat": None, "uruchomiono": _iso(teraz - timedelta(hours=2)), "zakonczono": _iso(teraz - timedelta(hours=2) + timedelta(seconds=8)),
        "czas_trwania_s": 8.0, "zalegle": False, "zalegle_od": None, "kopia": "kopia" in timer or "backup" in timer, "przejsciowe": False,
        "sciezka_timera": f"/etc/systemd/system/{timer}", "sciezka_uslugi": "/etc/systemd/system/" + timer.replace(".timer", ".service"),
    }
    wynik.update(pola)
    return wynik


def _zadania(teraz: datetime) -> dict[str, Any]:
    lista = [
        _zadanie("danaco-aio-kopia.timer", "Danaco: kopia zapasowa AIO", "codziennie o 21:15 UTC (23:15 w Polsce)", teraz, wynik="blad", wynik_systemd="exit-code", kod_wyjscia=3,
                 komunikat="program zadania zakończył pracę z błędem (kod wyjścia 3)", krytyczne=True),
        _zadanie("danaco-wtyczki-synchronizacja.timer", "Danaco: synchronizacja pluginów", "codziennie o 04:45 UTC (06:45 w Polsce)", teraz, zalegle=True,
                 zalegle_od=_iso(teraz - timedelta(days=4)), ostatnie=_iso(teraz - timedelta(days=4))),
        _zadanie("danaco-nexus-seo-agregaty.timer", "Danaco Nexus: agregaty SEO", "co godzinę", teraz, wynik="trwa", dziala_teraz=True, uruchom_mozliwe=False,
                 zakonczono=None, czas_trwania_s=None, uruchomiono=_iso(teraz - timedelta(seconds=30))),
        _zadanie("danaco-kosz-czysc.timer", "Opróżnianie kosza z wpisów starszych niż doba", "codziennie o 21:45 UTC (23:45 w Polsce)", teraz, krytyczne=True),
        _zadanie("danaco-haslo-wyslij.timer", "Danaco: wysyłka haseł", "co 15 minut; pierwszy raz 2 minuty po uruchomieniu serwera", teraz, okres_s=900),
        _zadanie("danaco-nexus-raport-marzy.timer", "Danaco Nexus: raport tygodniowy", "w każdy poniedziałek o 07:00 w Polsce", teraz, wynik="brak", ostatnie=None,
                 uruchomiono=None, zakonczono=None, czas_trwania_s=None),
        _zadanie("danaco-nexus-2-releases-intake.timer", "Danaco Nexus 2: odbiór wydań", "co 15 minut", teraz, wlaczone=False, autostart=False, nastepne=None),
        _zadanie("danaco-diagnostic-proba-zadania.timer", "Próba tymczasowa", "jednorazowo, 30 sekund po włączeniu timera", teraz, zmiana_mozliwa=False, przejsciowe=True,
                 krytyczne=True),
        _zadanie("danaco-diagnostic-restart.timer", "Ponowne uruchomienie serwera", "jednorazowo, 15 sekund po włączeniu timera", teraz, uruchom_mozliwe=False, zmiana_mozliwa=False,
                 przejsciowe=True, krytyczne=True),
        _zadanie("apt-daily.timer", "Daily apt download activities", "codziennie o 06:00 i 18:00 UTC (08:00 i 20:00 w Polsce)", teraz, grupa="systemowe", krytyczne=True),
        _zadanie("logrotate.timer", "Daily rotation of log files", "codziennie o 00:00 UTC (02:00 w Polsce)", teraz, grupa="systemowe", krytyczne=True),
        _zadanie("man-db.timer", "Daily man-db regeneration", "codziennie o 00:00 UTC (02:00 w Polsce)", teraz, grupa="systemowe"),
        _zadanie("e2scrub_all.timer", "Periodic ext4 Online Metadata Check", "w każdą niedzielę o 03:10 UTC (05:10 w Polsce)", teraz, grupa="systemowe", okres_s=604800,
                 wynik="blad", wynik_systemd="signal", sygnal=9, komunikat="program zadania został nagle przerwany przez system albo inny program (sygnał) (sygnał 9, SIGKILL)"),
    ]
    return {"dostepne": True, "lista": lista, "zmierzono": _iso(teraz), "z_bledem": 2, "zalegle": 1}


def _trend(teraz: datetime) -> dict[str, Any]:
    punkty = []
    for i in range(60):
        skok = 25.0 if i in (20, 21, 45) else 0.0
        punkty.append({
            "t": _iso(teraz - timedelta(minutes=59 - i)), "cpu_proc": round(8 + (i % 7) + skok, 1), "pamiec_uzyta_proc": round(21.0 + i * 0.01, 1),
            "swap_uzyte_b": 9 * GIB, "obciazenie": round(2.0 + (i % 5) * 0.3, 2), "psi_cpu": 12.0 if skok else 0.0, "psi_pamiec": 0.0, "psi_io": 6.0 if i > 50 else 0.0,
        })
    return {"krok_s": 60, "punkty": punkty}


def _kontener(nazwa: str, obraz: str, stan: str, teraz: datetime, **pola: Any) -> dict[str, Any]:
    wynik = {
        "nazwa": nazwa, "obraz": obraz, "stan": stan, "zdrowie": None, "od": _iso(teraz - timedelta(hours=1)), "pamiec_b": None, "kod_wyjscia": None, "restarty": 0,
        "projekt": "nexus", "porty": [], "restart_polityka": "unless-stopped", "utworzono": _iso(teraz - timedelta(days=10)), "oom": False, "blad": None,
        "polecenie": f"/usr/local/bin/{nazwa.rsplit('-', 1)[0]} --tryb produkcja",
    }
    wynik.update(pola)
    return wynik


def _cel_strony(id_celu: str, nazwa: str, serwer: str, *, typ: str = "https", grupa: str = "witryny", rodzaj: str = "witryna", kody: tuple[int, ...] = (200,),
                port: int | None = None, protokol: str | None = None, poziom_maks: str = "krytyczny", uwaga: str | None = None, przekierowanie: str | None = None) -> dict[str, Any]:
    return {
        "id": id_celu, "nazwa": nazwa, "typ": typ, "grupa": grupa, "rodzaj": rodzaj, "host": nazwa.split(",")[0], "serwer": serwer, "sciezka": "/", "port": port, "protokol": protokol,
        "kody": list(kody), "przekierowanie": przekierowanie, "tresc": None, "poziom_maks": poziom_maks, "uwaga": uwaga, "adresy_oczekiwane": ["203.0.113.10"],
    }


def _wynik_strony(id_celu: str, droga: str, teraz: datetime, *, stan: str = "ok", potwierdzony: str | None = None, kod: int | None = 200, czas_ms: int | None = 80,
                  certyfikat_dni: int | None = 60, powody: list[str] | None = None, od_s: int = 86400, bledy: int = 0, dostepnosc: tuple[float | None, float | None, float | None] = (100.0, 100.0, 99.98),
                  przerwy: list[dict[str, Any]] | None = None, szereg: list[int | None] | None = None, poziom_alarmu: str | None = None) -> dict[str, Any]:
    return {
        "id": id_celu, "droga": droga, "stan": stan, "potwierdzony": potwierdzony or stan, "poziom_alarmu": poziom_alarmu, "kod": kod, "czas_ms": czas_ms,
        "certyfikat_dni": certyfikat_dni, "certyfikat_do": _iso(teraz + timedelta(days=certyfikat_dni)) if certyfikat_dni is not None else None, "dns_zgodny": True,
        "dns_adresy": ["203.0.113.10"], "powody": powody or [], "sprawdzono": _iso(teraz - timedelta(seconds=30)), "od": _iso(teraz - timedelta(seconds=od_s)),
        "nieudane_z_rzedu": bledy, "dostepnosc": {"h24": dostepnosc[0], "d7": dostepnosc[1], "d30": dostepnosc[2]}, "przerwy": przerwy or [],
        "szereg": szereg if szereg is not None else [70 + (i * 7) % 40 for i in range(60)],
    }


def alarm_strony(teraz: datetime) -> dict[str, Any]:
    """Alarm krytyczny o stronie drugiego serwera, w kształcie z `alerts.py` (obszar `strony`, cel to identyfikator strony)."""
    return {
        "id": "strony:https:e-kancelaria.app:krytyczny", "poziom": "krytyczny", "obszar": "strony", "od": _iso(teraz - timedelta(minutes=14)), "cel": "https:e-kancelaria.app",
        "tekst": "Strona e-kancelaria.app nie działa od 14 min (sprawdzono z zewnątrz). Serwer odmówił połączenia — usługa na tym porcie nie działa.",
        "rada": "Sprawdź, czy serwer danaco-server działa oraz czy działa na nim Caddy i usługa tej strony.",
    }


POLA_SZCZEGOLOW_STRON = ("szereg", "przerwy")


def sekcja_stron(teraz: datetime, serwer: str) -> dict[str, Any]:
    """Zwięzła sekcja `strony` stanu serwera, taka jak w `/api/stan`: bez szeregu czasów odpowiedzi i przerw."""
    sekcja = _sekcja_stron_pelna(teraz, serwer)
    sekcja["wyniki"] = [{k: v for k, v in w.items() if k not in POLA_SZCZEGOLOW_STRON} for w in sekcja["wyniki"]]
    return sekcja


def szczegoly_stron(teraz: datetime) -> dict[str, dict[str, list[dict[str, Any]]]]:
    """Szczegóły z trasy `/api/strony/szczegoly`: identyfikator celu → serwer sprawdzający → szereg i przerwy każdej drogi."""
    wynik: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for serwer in ("danaco-nexus", "danaco-server"):
        for w in _sekcja_stron_pelna(teraz, serwer)["wyniki"]:
            wynik.setdefault(w["id"], {}).setdefault(serwer, []).append({"droga": w["droga"], **{k: w[k] for k in POLA_SZCZEGOLOW_STRON}})
    return wynik


def _sekcja_stron_pelna(teraz: datetime, serwer: str) -> dict[str, Any]:
    """Sekcja `strony` stanu serwera: własne cele (sprawdzane lokalnie) i cele drugiego serwera (sprawdzane z zewnątrz), z jedną awarią i kilkoma uwagami."""
    inny = "danaco-server" if serwer == "danaco-nexus" else "danaco-nexus"
    nexus = [
        _cel_strony("https:nexus.danaco-nexus.pl", "nexus.danaco-nexus.pl", "danaco-nexus", grupa="uslugi", rodzaj="usluga"),
        _cel_strony("https:danaco-nexus.pl", "danaco-nexus.pl", "danaco-nexus"),
        _cel_strony("https:www.danaco-nexus.pl", "www.danaco-nexus.pl", "danaco-nexus", kody=(301,), przekierowanie="https://danaco-nexus.pl/"),
        _cel_strony("https:test.danaco-nexus.pl", "test.danaco-nexus.pl", "danaco-nexus", grupa="testowe", rodzaj="testowa", kody=(401,), poziom_maks="informacja"),
        _cel_strony("poczta:mail.danaco-nexus.pl:587", "mail.danaco-nexus.pl, port 587 (wysyłanie)", "danaco-nexus", typ="poczta", grupa="poczta", rodzaj="poczta", port=587, protokol="smtp"),
        _cel_strony("poczta:mail.danaco-nexus.pl:993", "mail.danaco-nexus.pl, port 993 (odbieranie IMAP przez TLS)", "danaco-nexus", typ="poczta", grupa="poczta", rodzaj="poczta", port=993, protokol="imaps"),
    ]
    server = [
        _cel_strony("https:danaco-lex.pl", "danaco-lex.pl", "danaco-server"),
        _cel_strony("https:e-kancelaria.app", "e-kancelaria.app", "danaco-server"),
        _cel_strony("https:mcp.danaco-core.pl", "mcp.danaco-core.pl", "danaco-server", grupa="uslugi", rodzaj="usluga", kody=(401,)),
        _cel_strony("https:naharnowicz.com.pl", "naharnowicz.com.pl", "danaco-server", grupa="testowe", rodzaj="zaparkowana", kody=(404,), poziom_maks="informacja"),
        _cel_strony("https:danaco-core.pl", "danaco-core.pl", "danaco-server", rodzaj="domena", poziom_maks="informacja",
                    uwaga="Domena wskazuje na ten serwer, ale konfiguracja Caddy nie ma dla niej witryny, więc strona pod tym adresem się nie otworzy."),
        _cel_strony("poczta:mail.danaco-group.pl:25", "mail.danaco-group.pl, port 25 (poczta przychodząca)", "danaco-server", typ="poczta", grupa="poczta", rodzaj="poczta", port=25, protokol="smtp"),
        _cel_strony("poczta:mail.danaco-group.pl:465", "mail.danaco-group.pl, port 465 (wysyłanie przez TLS)", "danaco-server", typ="poczta", grupa="poczta", rodzaj="poczta", port=465, protokol="smtps"),
    ]
    przerwa_trwa = [{"od": _iso(teraz - timedelta(minutes=14)), "do": None, "powod": "Serwer odmówił połączenia — usługa na tym porcie nie działa."},
                    {"od": _iso(teraz - timedelta(days=3, hours=2)), "do": _iso(teraz - timedelta(days=3, hours=2) + timedelta(minutes=9)), "powod": "Certyfikat wygasł."}]
    awaria_szereg = [70 + (i * 5) % 30 for i in range(46)] + [None] * 7 + [None, None, None, None, None, None, None]
    wlasne = nexus if serwer == "danaco-nexus" else server
    cudze = server if serwer == "danaco-nexus" else nexus
    wyniki = []
    for c in wlasne:
        wyniki.append(_wynik_strony(c["id"], "lokalnie", teraz, kod=None if c["typ"] == "poczta" else c["kody"][0],
                                    stan="ok" if c["id"] not in ("https:e-kancelaria.app", "https:danaco-core.pl") else "blad",
                                    potwierdzony="blad" if c["id"] in ("https:e-kancelaria.app", "https:danaco-core.pl") else None))
    for c in cudze:
        zwykly = {"stan": "ok", "kod": None if c["typ"] == "poczta" else c["kody"][0]}
        if c["id"] == "https:e-kancelaria.app":
            wynik = _wynik_strony(c["id"], "zewnatrz", teraz, stan="blad", kod=None, czas_ms=None, certyfikat_dni=None, powody=["Serwer odmówił połączenia — usługa na tym porcie nie działa."],
                                  od_s=14 * 60, bledy=7, dostepnosc=(98.3, 99.7, 99.8), przerwy=przerwa_trwa, szereg=awaria_szereg, poziom_alarmu="krytyczny")
        elif c["id"] == "https:danaco-lex.pl":
            wynik = _wynik_strony(c["id"], "zewnatrz", teraz, stan="uwaga", certyfikat_dni=9, powody=["Certyfikat wygasa za 9 dni."], od_s=3600, bledy=3, poziom_alarmu="ostrzezenie")
        elif c["id"] == "https:danaco-core.pl":
            wynik = _wynik_strony(c["id"], "zewnatrz", teraz, stan="blad", kod=None, czas_ms=None, certyfikat_dni=None, od_s=7200, bledy=60, dostepnosc=(0.0, 0.0, 0.0),
                                  powody=[c["uwaga"], "Nie udało się nawiązać bezpiecznego połączenia (TLS)."], poziom_alarmu="informacja")
        elif c["typ"] == "poczta":
            wynik = _wynik_strony(c["id"], "zewnatrz", teraz, kod=None, czas_ms=4 + len(c["id"]) % 5)
        else:
            wynik = _wynik_strony(c["id"], "zewnatrz", teraz, **zwykly)
        wyniki.append(wynik)
    alarmy = [] if serwer == "danaco-server" else [{
        "poziom": "krytyczny", "klucz": "https:e-kancelaria.app", "cel": "https:e-kancelaria.app", "od": _iso(teraz - timedelta(minutes=14)), "serwer": inny, "nazwa": "e-kancelaria.app",
        "tekst": "Strona e-kancelaria.app nie działa od 14 min (sprawdzono z zewnątrz). Serwer odmówił połączenia — usługa na tym porcie nie działa.",
        "rada": "Sprawdź, czy serwer danaco-server działa oraz czy działa na nim Caddy i usługa tej strony."}]
    return {"dostepne": True, "zmierzono": _iso(teraz - timedelta(seconds=30)), "co_ile_s": 120, "adresy_wlasne": ["203.0.113.10"], "cele": [*wlasne, *cudze], "wyniki": wyniki,
            "alarmy": alarmy, "ostrzezenia": []}

MDSTAT_PROBNY = """Personalities : [raid0] [raid1] [raid4] [raid5] [raid6] [raid10] [linear]
md2 : active raid0 nvme1n1p2[1] nvme0n1p2[0]
      1044480 blocks super 1.2 512k chunks

md5 : active raid0 nvme1n1p5[1] nvme0n1p5[0]
      1824784384 blocks super 1.2 512k chunks

md3 : active raid0 nvme0n1p3[0] nvme1n1p3[1]
      31438848 blocks super 1.2 512k chunks

md1 : active raid1 nvme0n1p1[0] nvme1n1p1[1]
      523200 blocks [2/2] [UU]
      bitmap: 0/1 pages [0KB], 65536KB chunk

unused devices: <none>
"""


def odczyt_dysku_nvme_probny(urzadzenie: str = "/dev/nvme0", **zdrowie: Any) -> dict[str, Any]:
    """Odpowiedź `smartctl -j -a` dla dysku NVMe w kształcie z prawdziwego programu (pola dysku zmieniane argumentami nazwanymi)."""
    log = {
        "critical_warning": 0, "temperature": 41, "available_spare": 100, "available_spare_threshold": 10, "percentage_used": 0, "media_errors": 0,
        "num_err_log_entries": 0, "power_on_hours": 1281, "unsafe_shutdowns": 59, "warning_temp_time": 0, "critical_comp_time": 0,
    }
    log.update(zdrowie)
    return {
        "smartctl": {"exit_status": 0}, "device": {"name": urzadzenie, "type": "nvme", "protocol": "NVMe"}, "model_name": "SAMSUNG MZQL2960HCJR-00A07",
        "firmware_version": "GDC5A02Q", "nvme_total_capacity": 960197124096, "smart_status": {"passed": True},
        "nvme_smart_health_information_log": log, "temperature": {"current": log["temperature"], "op_limit_max": 80, "critical_limit_max": 83},
        "power_on_time": {"hours": log["power_on_hours"]},
    }


def zdrowie_dyskow_probne(teraz: datetime) -> dict[str, Any]:
    """Sekcja `zdrowie_dyskow` zbudowana prawdziwym kodem z próbnego `/proc/mdstat` i odczytu dysków."""
    dyski = [disk_health.dysk_z_odczytu(odczyt_dysku_nvme_probny(f"/dev/nvme{i}", power_on_hours=godziny, temperature=temperatura))
             for i, (godziny, temperatura) in enumerate(((1281, 41), (9096, 42)))]
    return {
        "macierze": {"dostepne": True, "powod": None, "lista": disk_health.rozbierz_mdstat(MDSTAT_PROBNY)},
        "dyski": {"dostepne": True, "powod": None, "lista": dyski, "odczytano": _iso(teraz)},
    }


SKUTEK_PROBNY_SYSTEMD = (
    "To systemd (PID 1), menedżer całego systemu. System może zignorować sygnał zakończenia albo uruchomić menedżera od nowa, "
    "a przy błędzie zatrzyma zarządzanie wszystkimi usługami i wymusi ponowne uruchomienie serwera."
)


def serwer_naprawczy(teraz: datetime) -> dict[str, Any]:
    krytyczny = _proces(1, "systemd", "init.scope", teraz, skutek=SKUTEK_PROBNY_SYSTEMD, ryzyko="wysokie", uzytkownik="root",
                        krytyczny_rodzaj="pierwszy-proces", polecenie="/sbin/init")
    glowny_kontenera = _proces(544015, "minio", "kontener nexus-minio-1", teraz, pamiec_b=215 * MIB, skutek="To główny proces kontenera nexus-minio-1 — jego zakończenie zatrzyma cały kontener.", ryzyko="wysokie",
                               rola="glowny-kontenera")
    sirota = _proces(7001, "node", "session-12.scope (admin)", teraz, pamiec_b=190 * MIB, powod="Katalog roboczy procesu został usunięty albo przeniesiony do kosza.", ryzyko="niskie", rola="zbedny")
    sirota["porzadek"] = {"id": "sieroty:9999", "nazwa": "Procesy zakończonej sesji", "stan": "pozostalosc", "stan_sesji": "zakonczona", "sesja": "Stara próba logowania"}
    zapomniany_porzadek = {"id": "sesja:7101:1", "nazwa": "Sesja Claude „stara-sesja”", "stan": "bezczynna", "stan_sesji": "bezczynna", "sesja": "stara-sesja"}
    zapomniany = _proces(7002, "python3", "session-12.scope (admin)", teraz, pamiec_b=80 * MIB, cpu=0.0, wiek_s=86400, powod="Działa od 1 dzień i prawie nie używa procesora (0,0% przez ostatnie 10 minut) — wygląda na pozostałość po próbach.", ryzyko="niskie",
                         rola="zbedny", polecenie=_dlugie_polecenie())
    zapomniany["porzadek"] = zapomniany_porzadek
    wiszacy = _proces(7003, "tar", "session-13.scope (admin)", teraz, stan="D", powod="Proces od ponad minuty czeka na dysk lub urządzenie bez żadnego postępu (stan D). Dopóki czeka, system nie pozwala go zakończyć.",
                      skutek="Proces czeka na dysk lub urządzenie (stan D): sygnał zadziała dopiero wtedy, gdy oczekiwanie się skończy, więc zakończenie może potrwać.")
    zatrzymany = _proces(7004, "vim", "session-13.scope (admin)", teraz, stan="T", powod="Proces został wstrzymany (stan T) i nic nie robi, dopóki ktoś go nie wznowi.", ryzyko="niskie", rola="zbedny")
    sesja_chroniona = {**_proces(7100, "ccd-cli/2.1.286", "session-12.scope (admin)", teraz, pamiec_b=350 * MIB, akcje=("zakoncz-sesje-claude",), ryzyko="wysokie", rola="sesja-claude", krytyczny_rodzaj="sesja-aktywna",
                                 skutek="To sesja Claude Code, w której ostatnio trwała praca. Zakończenie przerwie tę pracę (odpowiedź i polecenia, które sesja wykonuje); rozmowa zostaje zapisana na dysku i można ją wznowić."),
                       "w_uzyciu": True, "konto": "admin", "katalog_roboczy": "/danaco-nexus/danaco-projects/nexus-ai", "wersja": "2.1.286", "podprocesy": 5, "rodzaj": "sesja", "ostatnia_aktywnosc": _iso(teraz),
                       "stan_sesji": "aktywna", "bezczynna_od_s": None, "cel": "Rozbudowa asystenta w Nexusie", "identyfikator": "6d66cf5f-fcac-4c65-9af2-1215149d8b26",
                       "kategoria": "wlasciciel-aplikacja", "miejsce": None}
    sesja_stara = {**_proces(7101, "ccd-cli/2.1.284", "session-12.scope (admin)", teraz, pamiec_b=120 * MIB, akcje=("zakoncz-proces", "zakoncz-sesje-claude"), ryzyko="srednie", rola="sesja-claude"),
                   "konto": "admin", "katalog_roboczy": "/danaco-nexus/danaco-projects/stara-sesja", "wersja": "2.1.284", "podprocesy": 0, "rodzaj": "sesja", "ostatnia_aktywnosc": None,
                   "stan_sesji": "bezczynna", "bezczynna_od_s": 3 * 3600 + 120, "cel": None, "identyfikator": "aaaaaaaa-1111-4222-8333-444444444444",
                   "kategoria": "wlasciciel-terminal", "miejsce": None}
    podagent = {**_proces(7102, "ccd-cli", "session-12.scope (admin)", teraz, pamiec_b=60 * MIB, akcje=("zakoncz-proces", "zakoncz-sesje-claude"), rola="sesja-claude"), "konto": "admin", "nazwa": None,
                "katalog_roboczy": "/danaco-nexus/danaco-cache/accounts/admin/tmp/projekt", "wersja": None, "podprocesy": 1, "rodzaj": "podagent", "ostatnia_aktywnosc": None, "kategoria": "podagent", "miejsce": None}
    return {
        "serwer": "danaco-nexus", "osiagalny": True, "zebrano": _iso(teraz), "czas_zbierania_ms": 420, "rozruch": _iso(teraz - timedelta(days=5, hours=3)), "jadro": "7.0.0-34-generic",
        "system": "Ubuntu 26.04.1 LTS", "wersja_programu": "probna",
        "procesor": {"watki": 32, "uzycie_proc": 28.3, "obciazenie": [3.1, 2.4, 1.8],
                     "psi": {"cpu_some10": 0.1, "cpu_some60": 0.1, "pamiec_some10": 0.0, "pamiec_full10": 0.0, "io_some10": 14.0, "io_full10": 12.0},
                     "najwiecej": [_proces(8001, "rg", "session-12.scope (root)", teraz, pamiec_b=1500 * MIB, cpu=469.2, wiek_s=86), _proces(8002, "node", "session-12.scope (admin)", teraz, cpu=88.0)]},
        "pamiec": {"razem_b": 128 * GIB, "dostepne_b": 100 * GIB, "uzyte_b": 20 * GIB, "podreczna_b": 80 * GIB, "wolne_b": 28 * GIB, "swap_razem_b": 16 * GIB, "swap_uzyte_b": 10 * GIB,
                   "swap_procesow_b": 9 * GIB, "wymiana_we_na_s": 3, "wymiana_wy_na_s": 0, "oom_od_rozruchu": 2,
                   "grupy": [{"nazwa": "session-12.scope (admin)", "rodzaj": "sesja", "pamiec_b": 4 * GIB, "swap_b": 3 * GIB, "procesy": 90, "uwaga": "Większość danych tej grupy (3,0 GiB) system przeniósł z pamięci RAM na dysk (do swapu), bo dawno ich nie używała.",
                              "procesy_lista": [_grupowy(sesja_chroniona), _grupowy(sirota), _grupowy(zapomniany)]},
                             {"nazwa": "danaco-nexus-api.service", "rodzaj": "usluga", "pamiec_b": 1 * GIB, "swap_b": 0, "procesy": 1, "uwaga": None,
                              "procesy_lista": [{"pid": 100, "start": "1100", "nazwa": "nexus-api", "pamiec_b": 1 * GIB, "swap_b": 0, "cpu_proc": 1.5}]},
                             {"nazwa": "kontener nexus-minio-1", "rodzaj": "kontener", "pamiec_b": 215 * MIB, "swap_b": 15 * MIB, "procesy": 2, "uwaga": "Procesy do przejrzenia — zakończone, nieodebrane (zombie): 1.",
                              "procesy_lista": [_grupowy(glowny_kontenera)]},
                             {"nazwa": "session-5.scope (agent)", "rodzaj": "uzytkownik", "pamiec_b": 30 * MIB, "swap_b": 0, "procesy": 4, "uwaga": None, "procesy_lista": []},
                             {"nazwa": "Jądro systemu", "rodzaj": "jadro", "pamiec_b": 0, "swap_b": 0, "procesy": 380, "uwaga": None, "procesy_lista": []}],
                   "najwieksze": [glowny_kontenera, sesja_chroniona, krytyczny, zapomniany, *_zwykle_procesy(teraz, 41)],
                   "najwieksze_swap": [_proces(5260, "clamd", "kontener nexus-clamav-1", teraz, pamiec_b=250 * MIB, swap_b=700 * MIB, skutek="Proces działa w kontenerze nexus-clamav-1 — program w środku może przestać działać poprawnie."),
                                       *[p for p in _zwykle_procesy(teraz, 41) if p["swap_b"]]]},
        "dyski": [{"punkt": "/", "urzadzenie": "/dev/md3", "system_plikow": "ext4", "razem_b": 30 * GIB, "wolne_b": 18 * GIB, "uzycie_proc": 40.0, "inody_proc": 17.7},
                  {"punkt": "/danaco-nexus", "urzadzenie": "/dev/md5", "system_plikow": "ext4", "razem_b": 1800 * GIB, "wolne_b": 216 * GIB, "uzycie_proc": 88.0, "inody_proc": 14.4},
                  {"punkt": "/boot/efi", "urzadzenie": "/dev/md1", "system_plikow": "vfat", "razem_b": 511 * MIB, "wolne_b": 508 * MIB, "uzycie_proc": 0.6, "inody_proc": None}],
        "uslugi": [
            _usluga("danaco-nexus-api.service", "Danaco Nexus — API", "dziala", teraz, pamiec_b=1 * GIB),
            _usluga("ssh.service", "OpenBSD Secure Shell server", "dziala", teraz, od=_iso(teraz - timedelta(days=5)), pid=101, pamiec_b=8 * MIB, krytyczna=True, skutki_krytyczne=SKUTKI_PROBNE_SSH),
            _usluga("danaco-zapis-kontrola.service", "Danaco: kontrola zapisu programów", "awaria", teraz, pod_stan="failed", od=_iso(teraz - timedelta(hours=10)), autostart=False,
                    uwaga="Przyczyna przy ostatnim uruchomieniu: program usługi zakończył pracę z błędem. Usługa nie musi działać stale — uruchamia ją harmonogram danaco-zapis-kontrola.timer. Sprawdź jej dziennik, żeby błąd nie powtórzył się przy następnym uruchomieniu.",
                    wynik="exit-code", kod_wyjscia=2, uruchomiono=_iso(teraz - timedelta(hours=10, seconds=40)), zakonczono=_iso(teraz - timedelta(hours=10)),
                    wyzwalacze=["danaco-zapis-kontrola.timer"], typ="oneshot", restart_polityka="no"),
            _usluga("danaco-kosz-czysc.service", "Czyszczenie kosza", "zatrzymana", teraz, od=_iso(teraz - timedelta(hours=2)), autostart=False,
                    zakonczono=_iso(teraz - timedelta(hours=2)), kod_wyjscia=0, wyzwalacze=["danaco-kosz-czysc.timer"], typ="oneshot", restart_polityka="no"),
            _usluga("danaco-poczta.service", "Danaco: poczta", "uruchamia", teraz, pod_stan="start", od=_iso(teraz - timedelta(seconds=5)), restarty=4),
            _usluga("danaco-caddy.service", "Serwer HTTPS (Caddy)", "dziala", teraz, pamiec_b=90 * MIB, krytyczna=True,
                    skutki_krytyczne={"zatrzymanie": "Zatrzymanie wyłączy wszystkie strony na tym serwerze, także stronę diagnostyki.",
                                      "wylaczenie": "Po następnym uruchomieniu serwera żadna strona by nie działała, także strona diagnostyki.",
                                      "restart": "Na kilka sekund przestaną działać wszystkie strony na tym serwerze, także strona diagnostyki."}),
            *[_usluga(f"danaco-praca-{i}.service", f"Danaco: zadania w tle numer {i}", "dziala", teraz) for i in range(20)],
            _usluga("danaco-wylaczona-probna.service", "Danaco: usługa wyłączona przy starcie", "zatrzymana", teraz, autostart=False, dodatkowa=True),
            _usluga("danaco-zadanie-statyczne.service", "Danaco: zadanie bez ustawienia startu", "zatrzymana", teraz, autostart=None, dodatkowa=True, plik_jednostki="static",
                    akcje=["uruchom-usluge"], blokady={"wlacz-usluge-przy-starcie": "To usługa wbudowana, bez ustawienia uruchamiania przy starcie: uruchamia ją system albo inna usługa, więc nie da się jej włączyć ani wyłączyć."}),
            *[_usluga(jednostka, opis, "zatrzymana", teraz, autostart=wlaczona, dodatkowa=True, niewczytana=True, pod_stan="dead", od=None, uruchomiono=None, wynik=None,
                      sciezka_jednostki=sciezka, katalog_roboczy=None)
              for jednostka, opis, wlaczona, sciezka in (
                  ("mariadb.service", "MariaDB 11.8.3 database server", False, "/usr/lib/systemd/system/mariadb.service"),
                  ("danaco-nexus-valkey-przedsionek.service", "Danaco Nexus: Valkey staging", False, "/etc/systemd/system/danaco-nexus-valkey-przedsionek.service"),
                  ("netavark-firewalld-reload.service", "Listen for the firewalld reload event and reapply all netavark firewall rules.", True, "/usr/lib/systemd/system/netavark-firewalld-reload.service"),
              )],
            _usluga("zablokowana-probna.service", "Usługa zamaskowana", "zatrzymana", teraz, autostart=False, dodatkowa=True, zamaskowana=True, plik_jednostki="masked", akcje=[],
                    blokady={"uruchom-usluge": "Usługa jest zamaskowana, czyli celowo zablokowana w systemie: nie da się jej uruchomić ani włączyć przy starcie. Odblokowanie wymaga zmiany w systemie poza tą stroną."}),
        ],
        "kontenery": {"dostepne": True, "powod": None, "lista": [
            _kontener("nexus-api-1", "nexus-api:latest", "dziala", teraz, zdrowie="zdrowy", od=_iso(teraz - timedelta(days=2)), pamiec_b=120 * MIB, porty=["127.0.0.1:8100→8000/tcp"], krytyczny=True),
            _kontener("nexus-minio-1", "minio/minio:latest", "dziala", teraz, zdrowie="chory", od=_iso(teraz - timedelta(days=3)), pamiec_b=215 * MIB, restarty=1,
                      porty=["127.0.0.1:9000→9000/tcp", "9001/tcp"], polecenie="/usr/bin/docker-entrypoint.sh minio server /data --console-address :9001"),
            _kontener("nexus-migracja-1", "nexus-api:latest", "zatrzymany", teraz, od=_iso(teraz - timedelta(days=2)), kod_wyjscia=0, restart_polityka="no"),
            _kontener("nexus-test-1", "nexus-test:latest", "zatrzymany", teraz, od=_iso(teraz - timedelta(hours=9)), kod_wyjscia=137, projekt=None, oom=True, restart_polityka="no"),
            _kontener("nexus-worker-1", "nexus-worker:latest", "restartuje", teraz, od=_iso(teraz - timedelta(minutes=1)), restarty=12, blad="exec: \"worker\": executable file not found in $PATH"),
        ]},
        "procesy": {"liczba": 300, "watki": 3300,
                    "zombie": [{"pid": 544240, "nazwa": "setup.sh", "od": _iso(teraz - timedelta(days=3, hours=12)), "rodzic": glowny_kontenera}],
                    "sieroty": [sirota], "zapomniane": [zapomniany], "wiszace": [wiszacy], "zatrzymane": [zatrzymany],
                    "porzadek": {"grupy": 14, "pozostalosci": {"grupy": 4, "procesy": 24, "pamiec_b": 788 * MIB}, "bezczynne": 3}},
        "maszyny": {"dostepne": True, "powod": None, "strefy": [
            {"strefa": "windows", "gniazda": 2, "wolne_gb": 85.3, "kolejka": 1, "katalog": "/srv/dane/projekt", "wolne_gniazda": 1, "akcje": ["uruchom-maszyne"], "maszyny": [
                {"gniazdo": 1, "stan": "dziala", "sesja": "admin-cli", "wlasciciel": "admin", "rola": "budowa aplikacji", "od": _iso(teraz - timedelta(minutes=40)), "podejrzenie_zawieszenia": False,
                 "powod_podejrzenia": None, "trwa_s": 2400, "bezczynna_s": 30, "akcje": ["zatrzymaj-maszyne"], "uruchomiona_stad": False, "mozna_pobrac_wyniki": False},
                {"gniazdo": 2, "stan": "zatrzymana", "sesja": None, "wlasciciel": None, "rola": None, "od": None, "podejrzenie_zawieszenia": False, "powod_podejrzenia": None, "trwa_s": None, "bezczynna_s": None, "akcje": [], "uruchomiona_stad": False, "mozna_pobrac_wyniki": False}]},
            {"strefa": "linux", "gniazda": 2, "wolne_gb": 26.4, "kolejka": 0, "katalog": None, "wolne_gniazda": 1, "akcje": ["uruchom-maszyne"], "maszyny": [
                {"gniazdo": 1, "stan": "dziala", "sesja": "agent-cli", "wlasciciel": "agent", "rola": None, "od": _iso(teraz - timedelta(hours=3)), "podejrzenie_zawieszenia": True,
                 "powod_podejrzenia": "Bezczynna od ponad godziny, ale sesja trwa.", "trwa_s": 10800, "bezczynna_s": 4000, "akcje": ["zatrzymaj-maszyne"], "uruchomiona_stad": False, "mozna_pobrac_wyniki": False},
                {"gniazdo": 2, "stan": "zatrzymana", "sesja": None, "wlasciciel": None, "rola": None, "od": None, "podejrzenie_zawieszenia": False, "powod_podejrzenia": None, "trwa_s": None, "bezczynna_s": None, "akcje": [], "uruchomiona_stad": False, "mozna_pobrac_wyniki": False}]}]},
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
        "kosz": {"dostepne": True, "sciezka": "/danaco-nexus/danaco-trash", "rozmiar_b": 41 * GIB, "wpisy": 218, "najstarszy": _iso(teraz - timedelta(hours=20)), "nastepne_czyszczenie": _iso(teraz + timedelta(hours=9)), "zmierzono": _iso(teraz)},
        "kopie": {"dostepne": True, "zadania": [{"nazwa": "vspc-danaco-nexus-14d_retention", "harmonogram": "codziennie o 22:00", "automatycznie": True, "retencja_dni": 14}],
                  "punkty": [{"id": "f90b2d6b-9679-4a79-938e-2e8b3bc149fc", "kopia": "b4fa9aed-5ae7-4157-963d-43d8603ce3c8", "zadanie": "vspc-danaco-nexus-14d_retention",
                              "utworzono": _iso(teraz - timedelta(hours=20)), "rodzaj": "full", "uszkodzony": False}], "punkty_odczytane": True,
                  "sesje": [{"id": "{s2}", "zadanie": "vspc-danaco-nexus-14d_retention", "rodzaj": "Backup", "stan": "failed", "rozpoczeto": _iso(teraz - timedelta(hours=3)), "zakonczono": _iso(teraz - timedelta(hours=2)), "blad": "Snapshot overflow"},
                            {"id": "{s1}", "zadanie": "vspc-danaco-nexus-14d_retention", "rodzaj": "Backup", "stan": "success", "rozpoczeto": _iso(teraz - timedelta(hours=27)), "zakonczono": _iso(teraz - timedelta(hours=26)), "blad": None}],
                  "ostatnia_udana": _iso(teraz - timedelta(hours=26)), "zmierzono": _iso(teraz)},
        "zadania": _zadania(teraz),
        "aktualizacje": {
            "dostepne": True, "zmierzono": _iso(teraz - timedelta(minutes=12)), "obcieto": False,
            "liczby": {"wszystkie": 6, "bezpieczenstwa": 3, "wstrzymane": 1}, "wstrzymane_recznie": ["nginx"], "wstrzymane_odczytane": True, "pierwsza_poprawka_od": _iso(teraz - timedelta(days=4)),
            "pakiety": [
                {"nazwa": "libsoup-3.0-0", "obecna": "3.6.6-1", "nowa": "3.6.6-1ubuntu0.1", "archiwum": "resolute-security", "bezpieczenstwa": True, "nowy": False, "wstrzymany": False, "powod_wstrzymania": None, "reczne": False},
                {"nazwa": "librsvg2-2", "obecna": "2.61.3+dfsg-3", "nowa": "2.61.3+dfsg-3ubuntu0.1", "archiwum": "resolute-security", "bezpieczenstwa": True, "nowy": False, "wstrzymany": False, "powod_wstrzymania": None, "reczne": False},
                {"nazwa": "linux-image-7.0.0-38-generic", "obecna": None, "nowa": "7.0.0-38.38", "archiwum": "resolute-security", "bezpieczenstwa": True, "nowy": True, "wstrzymany": False, "powod_wstrzymania": None, "reczne": False},
                {"nazwa": "linux-headers-7.0.0-38", "obecna": None, "nowa": "7.0.0-38.38", "archiwum": "resolute-updates", "bezpieczenstwa": False, "nowy": True, "wstrzymany": False, "powod_wstrzymania": None, "reczne": False},
                {"nazwa": "alsa-ucm-conf", "obecna": "1.2.15.3-1ubuntu1.5", "nowa": "1.2.15.3-1ubuntu1.7", "archiwum": "resolute-updates", "bezpieczenstwa": False, "nowy": False, "wstrzymany": False, "powod_wstrzymania": None, "reczne": False},
                {"nazwa": "python3-distupgrade", "obecna": "1:26.04.23", "nowa": "1:26.04.25", "archiwum": "resolute-updates", "bezpieczenstwa": False, "nowy": False, "wstrzymany": False, "powod_wstrzymania": None, "reczne": False},
                {"nazwa": "openssh-server", "obecna": "1:10.2p1-2ubuntu3.6", "nowa": "1:10.2p1-2ubuntu3.7", "archiwum": "resolute-updates", "bezpieczenstwa": False, "nowy": False, "wstrzymany": True, "powod_wstrzymania": "etapowe", "reczne": False},
            ],
            "restart": {"potrzebny": True, "od": _iso(teraz - timedelta(hours=5)), "pakiety": ["linux-base", "linux-image-7.0.0-38-generic"]},
            "apt": {"zajety": False, "proces": None},
            "zadanie": {"stan": "brak", "rodzaj": None, "start": None, "koniec": None, "przyczyna": None, "wiersze": []},
            "automatyczne": {"ostatni_przebieg": _iso(teraz - timedelta(hours=4)), "wynik": "zainstalowano", "pakietow": 12, "blad": None,
                             "ostatnia_instalacja": _iso(teraz - timedelta(hours=4)), "ostatnia_instalacja_pakietow": 12},
            "listy_sprawdzono": _iso(teraz - timedelta(hours=1)),
        },
        "alarmy": [
            {"id": "zadanie:danaco-aio-kopia.timer:blad:krytyczny", "poziom": "krytyczny", "obszar": "zadanie",
             "tekst": "Kopia zapasowa nie została wykonana. Zadanie danaco-aio-kopia zakończyło się błędem 2 godz. temu: program zadania zakończył pracę z błędem (kod wyjścia 3).",
             "od": _iso(teraz - timedelta(hours=2)), "cel": "danaco-aio-kopia.timer",
             "rada": "Kopia zapasowa nie powstała. Sprawdź dziennik zadania na jego stronie i uruchom je ponownie przyciskiem „Uruchom teraz”."},
            {"id": "dysk:psi-io_full10:krytyczny", "poziom": "krytyczny", "obszar": "dysk", "tekst": "Programy stoją, bo dysk nie nadąża z odczytem i zapisem (37% czasu w ostatnich 10 sekundach). Serwer zwalnia.",
             "od": _iso(teraz - timedelta(minutes=1)), "cel": None, "rada": "Sprawdź, czy trwa duże kopiowanie albo kopia zapasowa. Jeśli nie, przejrzyj procesy czekające na dysk."},
            alarm_strony(teraz),
            {"id": "dysk:/mnt/kopie_zapasowe/udzial_sieciowy_ovh_serwera_danaco:ostrzezenie", "poziom": "ostrzezenie", "obszar": "dysk",
             "tekst": "Dysk /mnt/kopie_zapasowe/udzial_sieciowy_ovh_serwera_danaco jest zapełniony w 91% (zostało 9 GiB). Gdy miejsce się skończy, programy nie zapiszą danych — usuń zbędne pliki.",
             "od": _iso(teraz - timedelta(minutes=30)), "cel": "/mnt/kopie_zapasowe/udzial_sieciowy_ovh_serwera_danaco",
             "rada": "Zwolnij miejsce: usuń zbędne pliki w obszarze Pliki. Usunięte pliki zajmują miejsce w koszu do najbliższego czyszczenia."},
            {"id": "usluga:danaco-zapis-kontrola.service:ostrzezenie", "poziom": "ostrzezenie", "obszar": "usluga",
             "tekst": "Usługa danaco-zapis-kontrola.service zatrzymała się z błędem. Przyczyna przy ostatnim uruchomieniu: program usługi zakończył pracę z błędem.",
             "od": _iso(teraz - timedelta(hours=10)), "cel": "danaco-zapis-kontrola.service",
             "rada": "Nie trzeba jej uruchamiać ręcznie, bo nie musi działać stale. Jeśli błąd się powtarza, przyczynę pokaże dziennik usługi (jest na stronie usługi)."},
            {"id": "proces:zombie-544240:informacja", "poziom": "informacja", "obszar": "proces", "tekst": "Proces setup.sh (PID 544240) zakończył pracę, ale od 3 dni 12 godz. pozostaje na liście procesów (zombie), bo program nadrzędny minio nie odebrał informacji o jego końcu. Nie zajmuje pamięci; zniknie po zakończeniu programu nadrzędnego.",
             "od": _iso(teraz - timedelta(days=3)), "cel": 544240, "rada": "Zwykle nic nie trzeba robić: wpis nie zajmuje zasobów i zniknie po zakończeniu programu nadrzędnego."}],
        "trend": _trend(teraz),
        "strony": sekcja_stron(teraz, "danaco-nexus"),
        "zdrowie_dyskow": zdrowie_dyskow_probne(teraz),
    }


def serwer_drugi(teraz: datetime) -> dict[str, Any]:
    stan = serwer_naprawczy(teraz)
    stan.update({"serwer": "danaco-server", "system": "Ubuntu 26.04.1 LTS", "alarmy": []})
    stan["maszyny"] = {"dostepne": True, "powod": None, "strefy": []}
    stan["siec"]["wireguard"] = {"jest": False, "port": None, "peery": []}
    stan["siec"]["monitoring_sieci"] = None
    stan["siec"]["sasiedzi"] = [{"serwer": "danaco-nexus", "droga": "ssh", "osiagalny": True, "opoznienie_ms": 2.6, "ostatni_kontakt": _iso(teraz), "powod": None}]
    stan["procesy"] = {"liczba": 120, "watki": 700, "zombie": [], "sieroty": [], "zapomniane": [], "wiszace": [], "zatrzymane": [],
                       "porzadek": {"grupy": 2, "pozostalosci": {"grupy": 0, "procesy": 0, "pamiec_b": 0}, "bezczynne": 0}}
    stan["sesje"] = {"claude": [], "katalogi": []}
    stan["strony"] = sekcja_stron(teraz, "danaco-server")
    return stan


def stan_zbiorczy(adresy_strony: list[str], teraz: datetime | None = None) -> dict[str, Any]:
    teraz = teraz or datetime.now(timezone.utc)
    return {
        "wersja_kontraktu": 1, "wygenerowano": _iso(teraz), "zrodlo": "danaco-nexus", "kolejnosc": ["danaco-nexus", "danaco-server"], "adresy_strony": adresy_strony,
        "serwer_akcji": "danaco-nexus", "akcje_mozliwe": True, "akcje_powod": None,
        "serwery": {"danaco-nexus": serwer_naprawczy(teraz), "danaco-server": serwer_drugi(teraz)},
    }


def _grupa_porzadku(identyfikator: str, rodzaj: str, nazwa: str, stan: str, teraz: datetime, **pola: Any) -> dict[str, Any]:
    wynik = {
        "id": identyfikator, "rodzaj": rodzaj, "nazwa": nazwa, "opis": "Przeglądarka bez okna (Chrome) uruchomiona przez narzędzie Playwright, którego Claude używa do sprawdzania stron.",
        "projekt": "claude", "waznosc": "narzedzie", "stan": stan, "stan_sesji": None, "sesja": None, "od": _iso(teraz - timedelta(hours=2)), "wiek_s": 7200, "procesy": 10,
        "pamiec_b": 220 * MIB, "swap_b": 0, "cpu_proc": 0.0, "okno_s": 1800, "bezczynna_od_s": 1800, "bezczynna_co_najmniej": True, "cpu_od_startu_proc": 0.02,
        "pozostalosc": False, "powod": None, "serwer_sesji": None, "mozna_zakonczyc": False, "powod_pominiecia": None, "pominiete": 0,
        "czlonkowie": [{"pid": 4000, "start": "1", "nazwa": "chrome", "pamiec_b": 90 * MIB}], "czlonkowie_wszyscy": [[4000, "1"]],
    }
    wynik.update(pola)
    return wynik


def porzadek_probny(teraz: datetime | None = None) -> dict[str, Any]:
    """Odpowiedź trasy porządku procesów w kształcie z `porzadek.szczegoly_dla_strony`, z przypadkami brzegowymi dla strony."""
    teraz = teraz or datetime.now(timezone.utc)
    sesja_zywa = {"id": "6d66cf5f-fcac-4c65-9af2-1215149d8b26", "nazwa": "Rozbudowa asystenta", "cel": "Rozbudowa asystenta w Nexusie", "konto": "admin", "katalog": "/danaco-nexus/danaco-users/sessions/admin/2026-10-07-6d66cf5f",
                  "stan": "aktywna", "ostatnia_aktywnosc": _iso(teraz), "bezczynna_od_s": None, "pid": 7100, "start": "8100"}
    sesja_bezczynna = {**sesja_zywa, "id": "aaaaaaaa-1111-4222-8333-444444444444", "nazwa": "stara-sesja", "cel": None, "stan": "bezczynna", "bezczynna_od_s": 3 * 3600 + 120, "pid": 7101, "start": "8101"}
    sesja_martwa = {**sesja_zywa, "id": "cccccccc-1111-4222-8333-555555555555", "nazwa": "Przejęcie sesji danaco-server", "cel": "Przejęcie urwanej sesji", "stan": "zakonczona",
                    "ostatnia_aktywnosc": _iso(teraz - timedelta(hours=20)), "pid": None, "start": None}
    grupy = [
        _grupa_porzadku("przegladarka:4100:1", "przegladarka", "Przeglądarka zakończonej sesji Claude", "pozostalosc", teraz, stan_sesji="zakonczona", sesja=sesja_martwa, pozostalosc=True, waznosc="pozostalosc",
                        wiek_s=16 * 3600, procesy=10, pamiec_b=230 * MIB, mozna_zakonczyc=True,
                        powod="Sesja Claude „Przejęcie sesji danaco-server” jest zapisana jako zakończona. Procesy działają od 16 godz."),
        _grupa_porzadku("przegladarka:4200:1", "przegladarka", "Przeglądarka zakończonej sesji Claude", "pozostalosc", teraz, stan_sesji="zakonczona", sesja=None, pozostalosc=True, waznosc="pozostalosc",
                        wiek_s=16 * 3600, procesy=1, pamiec_b=70 * MIB, mozna_zakonczyc=True,
                        powod="Proces Claude (PID 4000000), który uruchomił te procesy, już nie działa. Procesy działają od 16 godz."),
        _grupa_porzadku("sieroty:9999", "procesy-sesji", "Procesy zakończonej sesji", "pozostalosc", teraz, stan_sesji="zakonczona", sesja=None, pozostalosc=True, waznosc="pozostalosc",
                        opis="Programy uruchomione przez sesję Claude Code, której już nie ma (serwery prób, powłoki, narzędzia). Nikt na nie nie czeka.", wiek_s=5 * 3600, procesy=3, pamiec_b=240 * MIB,
                        mozna_zakonczyc=False, powod_pominiecia="To usługa diagnostyki albo proces, od którego ona zależy. Zakończ ten proces osobno, przyciskiem przy nim.", powod="Sesja Claude, do której to należało, już się zakończyła."),
        _grupa_porzadku("przegladarka:4300:1", "przegladarka", "Przeglądarka sesji Claude", "bezczynna", teraz, stan_sesji="aktywna", sesja=sesja_zywa, procesy=10, bezczynna_od_s=2 * 3600, bezczynna_co_najmniej=True),
        _grupa_porzadku("przegladarka:4400:1", "przegladarka", "Pomocnik sesji z serwera danaco-server", "obserwowana", teraz, stan_sesji="ssh", sesja=None, serwer_sesji="danaco-server", wiek_s=11 * 3600, procesy=10,
                        pamiec_b=340 * MIB, cpu_proc=None, okno_s=None, bezczynna_od_s=None,
                        powod="Pomocnik sesji uruchomiony z serwera danaco-server przez żywe połączenie SSH (PID 2387696); dopóki ono trwa, grupa nie jest pozostałością."),
        _grupa_porzadku("przegladarka:4500:1", "przegladarka", "Przeglądarka uruchomiona ręcznie", "pracuje", teraz, stan_sesji="reczna", sesja=None, procesy=5, cpu_proc=14.0, bezczynna_od_s=60, bezczynna_co_najmniej=False),
        _grupa_porzadku("sesja:7100:8100", "sesja", "Sesja Claude „Rozbudowa asystenta”", "pracuje", teraz, stan_sesji="aktywna", sesja=sesja_zywa, procesy=5, pamiec_b=350 * MIB,
                        opis="Rozmowa z asystentem Claude Code: sam program, jego narzędzia i uruchomione przez niego podprocesy."),
        _grupa_porzadku("sesja:7101:8101", "sesja", "Sesja Claude „stara-sesja”", "bezczynna", teraz, stan_sesji="bezczynna", sesja=sesja_bezczynna, procesy=2, pamiec_b=120 * MIB,
                        opis="Rozmowa z asystentem Claude Code: sam program, jego narzędzia i uruchomione przez niego podprocesy."),
        _grupa_porzadku("usluga:danaco-nexus-api.service", "usluga", "danaco-nexus-api.service", "pracuje", teraz, projekt="nexus-1.0", waznosc="projekt", opis="Główna część Nexusa: interfejs WWW i API.",
                        procesy=6, pamiec_b=1 * GIB, cpu_proc=3.5, bezczynna_od_s=0, bezczynna_co_najmniej=False),
        _grupa_porzadku("usluga:ssh.service", "usluga", "ssh.service", "bezczynna", teraz, projekt="system", waznosc="system", opis="Zdalne logowanie na serwer (SSH). Bez niej nie da się wejść na serwer.", procesy=3, pamiec_b=12 * MIB),
        _grupa_porzadku("kontener:nexus-minio-1", "kontener", "Kontener nexus-minio-1", "pracuje", teraz, projekt="nexus-1.0", waznosc="projekt", opis="Kontener Docker z obrazu minio/minio:latest.",
                        procesy=2, pamiec_b=215 * MIB, cpu_proc=1.2),
        _grupa_porzadku("usluga:" + "danaco-bardzo-dluga-nazwa-uslugi-do-sprawdzenia-ukladu-na-waskim-ekranie-" * 2 + ".service", "usluga",
                        "danaco-bardzo-dluga-nazwa-uslugi-do-sprawdzenia-ukladu-na-waskim-ekranie-" * 2 + ".service", "pracuje", teraz, projekt=None, waznosc=None,
                        opis="Usługa bez przypisanego projektu i oceny ważności, z bardzo długą nazwą.", procesy=2),
    ]
    projekty: dict[str, int] = {}
    for g in grupy:
        projekty[g["projekt"] or ""] = projekty.get(g["projekt"] or "", 0) + 1
    pozostalosci = [g for g in grupy if g["pozostalosc"]]
    return {
        "serwer": "danaco-nexus", "zebrano": _iso(teraz), "grupy": grupy, "sesje": [sesja_zywa, sesja_bezczynna],
        "podsumowanie": {"grupy": len(grupy), "pozostalosci": {"grupy": len(pozostalosci), "procesy": sum(g["procesy"] for g in pozostalosci), "pamiec_b": sum(g["pamiec_b"] for g in pozostalosci)}, "bezczynne": 3},
        "progi": {"sesja_aktywna_s": 1800, "min_obserwacja_s": 600, "min_wiek_pozostalosci_s": 900, "min_wiek_rozlaczonej_s": 21600, "bezczynna_cpu_proc": 0.5},
        "projekty": [{"id": p or None, "liczba": n} for p, n in projekty.items()],
    }
