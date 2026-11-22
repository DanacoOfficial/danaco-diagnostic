# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Wczytanie i walidacja ustawień usługi (plik JSON) z wartościami domyślnymi."""

import fnmatch
import ipaddress
import json
import re
import socket
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from . import cloud_settings, git_settings, platforms_settings, printer_settings
from .sales_model import PLATFORMY_DOMYSLNE, Platforma
from .sales_stripe import WERSJA_API_DOMYSLNA


NAZWA_SERWERA = re.compile(r"^[a-z][a-z0-9-]{1,40}$")
NAZWA_INTERFEJSU = re.compile(r"^[A-Za-z0-9_.:-]{1,15}$")

PROGI_DOMYSLNE: dict[str, tuple[float, float]] = {
    "dysk_proc": (85, 95),
    "inody_proc": (85, 95),
    "pamiec_dostepna_proc": (10, 5),
    "swap_proc": (60, 85),
    "psi_cpu_some10": (25, 50),
    "psi_pamiec_full10": (1, 10),
    "psi_io_full10": (5, 20),
    "obciazenie_na_watek": (1.0, 2.0),
    "wymiana_strony_na_s": (500, 5000),
    "sasiad_brak_s": (60, 300),
    "wg_uzgodnienie_s": (180, 600),
}
# Serwery Danaco mają katalog główny nazwany jak serwer (/danaco-nexus, /danaco-server); pliki startowe podają kosz i
# sesje jawnie, a te wartości obowiązują tylko przy ich braku.
KATALOG_SERWERA = Path("/") / socket.gethostname().split(".")[0]
KOSZ_DOMYSLNY = KATALOG_SERWERA / "danaco-trash"
# Katalog użytkowników serwera: katalogi sesji leżą w domach kont (<dom>/sessions/danaco-<projekt>/…).
SESJE_DOMYSLNE = KATALOG_SERWERA / "danaco-users"
# Ustawienia, klucze i profil właściciela leżą w katalogu sekretów serwera (/etc/danaco/secrets/danaco-diagnostic, prawdziwy
# katalog, bez dowiązań); serwer bez katalogu sekretów Danaco (dodany ze strony) trzyma je w /etc/danaco/danaco-diagnostic.
# Katalog zakłada instalator, więc usługa i instalator wybierają to samo miejsce.
KATALOG_SEKRETOW_SERWERA = Path("/etc/danaco/secrets/danaco-diagnostic")
KATALOG_SEKRETOW = KATALOG_SEKRETOW_SERWERA if KATALOG_SEKRETOW_SERWERA.is_dir() else Path("/etc/danaco/danaco-diagnostic")
SCIEZKA_USTAWIEN = KATALOG_SEKRETOW / "settings.json"
# Katalogi konfiguracji Claude Code (z podkatalogiem `projects`) poza domami kont: profile Code CLI aplikacji w katalogach
# danych projektów, także ich podprofile kont. Wzorce glob, sprawdzane przy każdym odczycie listy sesji.
KONFIGURACJE_CLAUDE_DOMYSLNE = tuple(
    str(KATALOG_SERWERA / "danaco-projects" / uklad / "claude-profil" / podprofil)
    for uklad in ("*/environments/*/*/data", "*/*/*/*/dane") for podprofil in ("", "konta/*")
)
CO_ILE_DOMYSLNE = {"probka": 10, "strona": 60, "sasiedzi": 15, "kosz": 900}
WZORCE_ZAPOMNIANYCH_DOMYSLNE = (
    "node", "vite", "next-server", "npm", "pnpm", r"python3? -m http\.server", "uvicorn",
    r"chrome.*--headless", "chromium", "playwright", "pytest", "sleep",
)
USLUGI_RESTART_DOMYSLNE = ("danaco-*.service",)
NAZWY_PEEROW_DOMYSLNE = {"10.77.0.1": "danaco-server", "10.77.0.2": "danaco-nexus", "10.77.0.10": "komputer"}
AUTOR_GIT_NAZWA_DOMYSLNA = "Danaco Admin"
AUTOR_GIT_EMAIL_DOMYSLNY = "dnaharnowicz@naharnowicz.com.pl"
KONFIGURACJA_GIT_POLA = {"katalog", "autor_nazwa", "autor_email"}
POLA_NAJWYZSZEGO_POZIOMU = {
    "serwer", "wyjscie", "katalog_logow", "port", "nasluch", "serwer_akcji", "adresy_strony", "sasiedzi", "haslo_modul",
    "srodowiska_kod", "kosz", "sesje", "siec", "uslugi_restart", "zapomniane", "progi",
    "co_ile_s", "klucz_serwerow", "katalog_stanu", "port_caddy", "adres_publiczny", "email_wlasciciela", "poczta", "profil",
    "rm_kosz", "gniazdo_caddy", "grupa_caddy", "strony", "odwiedziny", "zarzadzanie_poczta", "asystent",
    "konfiguracje_claude", "danaco_config", "konfiguracja_git", "konto_dodawania_serwerow", "printer", "platforms", "git_repositories", "edytor_plikow", "pliki_wspolne", "repair_queue", "sales", "cloud",
    # Wycofane (reguły kosza czyta się z nakładki rm): przyjmowane bez znaczenia, instalator usuwa je z ustawień.
    "kosz_zakres", "kosz_wyjatki",
    # Wycofane 11.10.2026 (listy ochrony usług, kontenerów i zadań): nic już nie jest chronione przed zakończeniem, zatrzymaniem ani wyłączeniem,
    # a obiekty krytyczne rozpoznaje `critical.py`. Pola przyjmowane bez znaczenia, instalator usuwa je z ustawień.
    "uslugi_chronione", "uslugi_bez_zatrzymania", "uslugi_bez_uruchomienia", "kontenery_chronione", "zadania_chronione",
}
# Edytor plików: pliki, których zapis wymaga ponownego hasła (wzorce `fnmatch`, `*` obejmuje też `/`), i odstęp sprawdzania zmiany pliku na dysku.
EDYTOR_CHRONIONE_DOMYSLNE = ("/etc/*", "settings.json", "*/settings.json")
EDYTOR_PLIKOW_POLA = {"chronione", "sprawdzanie_zmian_s", "wazny_podglad_s"}
# Repozytorium plików (`#/pliki-wspolne`): katalogi wspólnego magazynu. Jedyne jednoznaczne miejsce w opisach serwera to skrzynka plików
# `danaco-server/danaco-cloud` (grupa `danaco-skrzynka`); kolejne katalogi dopisuje się w ustawieniach.
PLIKI_WSPOLNE_POLA = {"katalogi", "limit_wysylania_mb", "maks_ulubionych"}
KATALOG_WSPOLNY_POLA = {"id", "nazwa", "serwer", "sciezka"}
WZOR_ID_KATALOGU_WSPOLNEGO = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
# Przygotowawcy kolejki napraw z wartością startową włącznika; przełącznik z interfejsu zapisuje nadpisanie w danych kolejki.
# Kopia zapasowa Veeam i wdrożenie konfiguracji są domyślnie wyłączone: obciążają dyski albo zmieniają pliki systemowe,
# więc właściciel włącza je świadomie przełącznikiem w widoku. `config_render` nie ma jeszcze przygotowawcy.
# `caddy_reload`, `process_end` i `access_restore` przygotowują akcje `przeladuj-caddy`, `zakoncz-proces` i `przywroc-dostep` (nowe akcje napraw).
PRZYGOTOWAWCY_KOLEJKI: dict[str, bool] = {
    "service_start": True, "service_crashloop_stop": True, "task_retry": True, "ekancelaria_component_restart": True, "site_backend_restart": True,
    "tunnel_restart": True, "container_start": True, "container_unhealthy_restart": True, "container_loop_stop": True, "orphans_end": True,
    "security_updates_install": True, "reboot_after_update": True, "machine_stop": True, "timer_enable": True,
    "backup_job_start": False, "veeam_agent_restart": True, "disk_cleanup": True, "cache_cleanup": True, "zombie_reap": True, "io_throttle": True,
    "memory_consumer_action": True, "config_deploy": False, "config_render": True,
    "caddy_reload": True, "process_end": True, "access_restore": True,
}
# Opcje przygotowawców (poza `enabled`): nazwa → dozwolone opcje. Nieznana opcja przygotowawcy kończy się błędem ustawień.
OPCJE_PRZYGOTOWAWCOW_KOLEJKI: dict[str, tuple[str, ...]] = {
    "service_start": ("include_units", "exclude_units"), "task_retry": ("transient_only",), "disk_cleanup": ("trash_empty_min_gib",),
    "ekancelaria_component_restart": ("check_to_unit",),
}
GRUPY_STRON = ("witryny", "uslugi", "poczta", "testowe")
GRUPY_STRON_DOMYSLNE: dict[str, tuple[str, ...]] = {
    "testowe": ("test.*", "test-*", "*.test.*"),
    "poczta": ("mail.*", "mta-sts.*", "autoconfig.*", "autodiscover.*"),
    "uslugi": (),
}
PORTY_POCZTY_DOMYSLNE = {25: "smtp", 465: "smtps", 587: "smtp", 993: "imaps", 995: "pop3s", 143: "imap", 110: "pop3", 4190: "sieve"}
PORTY_POCZTY_OCZEKIWANE_DOMYSLNE = (25, 465, 587, 993)
RESOLWERY_DOMYSLNE = ("1.1.1.1", "8.8.8.8")
POZIOMY_NAJWYZSZE_STRON = ("krytyczny", "ostrzezenie", "informacja")
POLA_STRON = {
    "wlaczone", "co_ile_s", "limit_czasu_s", "rownolegle", "ponowienia", "odstep_ponowien_s", "potwierdzenia", "potwierdzenia_uwagi",
    "certyfikat_dni_ostrzezenie", "wolna_odpowiedz_ms", "prog_skupienia", "agent", "resolwery", "pliki_caddy", "odswiezanie_celow_s",
    "grupy", "wylaczone", "nadpisania", "dodatkowe", "poczta_porty_oczekiwane", "poczta_porty_dodatkowe", "dopuszczone_sieci_dns",
    "adresy_wlasne", "nazwa_ehlo", "odstep_poczty_s",
}
ODWIEDZINY_POLA = {
    "wlaczone", "katalog_danych", "katalogi_dziennikow", "konfiguracje_caddy", "witryny", "aliasy", "uslugi", "techniczne", "zaparkowane", "zmiany_zrodla",
    "testowe", "etapy_testowe", "przerwa_wizyty_min",
    "retencja_dni", "co_ile_s", "geolokalizacja", "search_console", "adresy_wewnetrzne", "pomijaj_adresy_logowania",
}
SEARCH_CONSOLE_POLA = {"klucz", "wlasciwosci", "uzupelnienie_dni", "opoznienie_dni"}
ASYSTENT_POLA = {"wlaczony", "uzytkownik", "code_cli", "miejsce", "tokeny", "katalog_roboczy", "program", "mowa"}
MOWA_POLA = {"wlaczona", "uzytkownik", "ukryte", "google_klucz", "glos_domyslny", "ffmpeg", "ffmpeg_serwer", "mowa_serwer", "python_rozpoznawania", "model_rozpoznawania", "piper", "glos", "limit_czasu_s"}
CODE_CLI_DOMYSLNY = Path("/usr/local/sbin/danaco-code-cli")
MIEJSCE_ASYSTENTA_DOMYSLNE = "danaco-official/asystent"
ETAPY_NEXUSA_1_0 = Path("/danaco-nexus/danaco-projects/danaco-nexus-1.0/environments")
KLUCZ_GOOGLE_DOMYSLNY = ETAPY_NEXUSA_1_0 / "production" / "nexus" / "config" / "google-api-key"
KATALOG_PROGRAMOW = Path("/danaco-nexus/danaco-programs")
TOKENY_ASYSTENTA_DOMYSLNE = ETAPY_NEXUSA_1_0 / "production" / "nexus" / "data" / "claude-profil" / "oauth-tokeny"
WYSILKI_ASYSTENTA = ("low", "medium", "high", "xhigh", "max")
DANACO_CONFIG_POLA = {
    "korzen", "magazyn", "program", "katalogi_kodu", "przechwytywanie", "co_ile_skanu_kodu_s", "retencja_dni", "poziom_alarmow",
    "znaczniki_prob", "publikacja",
}
PUBLIKACJA_POLA = {"wlaczona", "zdalne", "galaz", "gh_config_dir", "klucz_ssh"}
POZIOMY_ALARMOW_CONFIG = ("krytyczny", "ostrzezenie", "informacja", "wylaczone")
WZOR_NAZWY_GIT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,99}$")
WZOR_UZYTKOWNIKA = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")
WZOR_MIEJSCA_CODE_CLI = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}/[a-z0-9][a-z0-9-]{0,62}$")
WITRYNY_DOMYSLNE = ("www.danaco-group.pl", "e-kancelaria.app", "danaco-lex.pl", "danaco-nexus.pl", "nexus.danaco-nexus.pl")
# Przekierowania `www` i dawne domeny: ich ruch (gdy mają dziennik) jest doliczany do hosta docelowego.
ALIASY_DOMYSLNE = {
    "danaco-group.pl": "www.danaco-group.pl", "danacogroup.com.pl": "www.danaco-group.pl", "www.danacogroup.com.pl": "www.danaco-group.pl",
    "www.e-kancelaria.app": "e-kancelaria.app", "e-kancelaria.online": "e-kancelaria.app", "www.e-kancelaria.online": "e-kancelaria.app",
    "www.danaco-lex.pl": "danaco-lex.pl", "www.danaco-nexus.pl": "danaco-nexus.pl", "www.nexus.mail.pl": "nexus.mail.pl",
    "aio.danaco-group.pl": "admin.danaco-group.pl",
}
# Usługi, których domeny nadrzędnej nie widać w nazwie; pozostałe usługi trafiają pod stronę główną swojej domeny.
USLUGI_DOMYSLNE = {"nexus.mail.pl": "danaco-nexus.pl"}
TECHNICZNE_DOMYSLNE = ("autoconfig.*", "autodiscover.*", "mta-sts.*", "api.*", "mcp.*", "diagnostyka.*")
ZAPARKOWANE_DOMYSLNE = ("naharnowicz.*", "*.naharnowicz.*", "naharnowcz.*", "*.naharnowcz.*", "sip-lex.pl", "www.sip-lex.pl")
# Zmiany sposobu zbierania danych, które przesuwają porównania okresów: (witryna, od dnia, opis, bez zasobów). Od tego dnia witryna jest za Cloudflare:
# roboty blokowane na brzegu i pliki CSS i JS z jego pamięci podręcznej nie docierają do dziennika (stąd „bez zasobów”: brak plików strony nie dowodzi automatu).
ZMIANY_ZRODLA_DOMYSLNE = (
    ("e-kancelaria.app", "2026-10-07", "Od 7 października witryna jest za Cloudflare: roboty blokowane na brzegu i pliki z pamięci podręcznej nie docierają do dziennika, "
     "więc liczby robotów i dowodów przeglądarki sprzed i po tej dacie nie są wprost porównywalne.", True),
)
TESTOWE_DOMYSLNE = ("test.*", "test-*", "*.test.*", "www.test.*")
# „przedsionek” to dotychczasowy przyrostek nazw jednostek i hostów środowiska staging (np. `danaco-nexus-home-przedsionek`); po ich zmianie zostaje „staging”.
ETAPY_TESTOWE_DOMYSLNE = ("test", "przedsionek", "staging", "previews", "pipeline", "budowa")
# Publiczne adresy serwerów Danaco i sieć tunelu między nimi; zakresy prywatne i pętli zwrotnej są rozpoznawane zawsze.
# Adresy IPv4 danaco-system, danaco-web i danaco-data pochodzą z `~/.ssh/config` (HostName); ich adresów IPv6 nie udało się odczytać.
ADRESY_WEWNETRZNE_DOMYSLNE = (
    "10.77.0.0/24", "5.39.69.152", "193.70.46.37", "57.128.253.74", "137.74.41.149", "162.19.226.145",
    "2001:41d0:303:c25::/64", "2001:41d0:8:8798::/64", "2001:41d0:601:1100::/64",
)
EMAIL = re.compile(r"^[^@\s]{1,64}@[A-Za-z0-9.-]{1,190}\.[A-Za-z]{2,}$")


class BladUstawien(Exception):
    """Plik ustawień jest nieczytelny albo zawiera niedozwoloną wartość; komunikat jest po polsku."""


@dataclass(frozen=True)
class Sasiad:
    """Drugi serwer. `ssh_konto` to konto, którym panel łączy się z nim przez SSH (bez wartości domyślnej: wybiera je ekran Dostępy i zapisuje
    w ustawieniach). Z `ssh_konfiguracja` (plik ssh_config z kontem i kluczem połączenia) ssh działa na koncie usługi z `-F` tego pliku, bez zmiany
    konta; bez niego — dawna droga: ssh na koncie `ssh_konto` z jego `~/.ssh/config`."""

    serwer: str
    adresy: tuple[str, ...]
    ssh: str | None = None
    ssh_konto: str = ""
    # Serwer wyłączony celowo: zostaje na liście, ale nie jest odpytywany i nie daje alarmów.
    wylaczony: bool = False
    ssh_konfiguracja: str | None = None


@dataclass(frozen=True)
class Siec:
    publiczny: str | None = "enp6s0"
    vrack: str | None = "enp7s0"
    wireguard: str | None = "danaco-vrack"
    # Opcjonalny plik stanu zewnętrznego monitoringu sieci prywatnej; żaden program Danaco go nie tworzy, więc domyślnie nie ma ścieżki.
    monitoring_json: Path | None = None
    nazwy_peerow: dict[str, str] = field(default_factory=lambda: dict(NAZWY_PEEROW_DOMYSLNE))


@dataclass(frozen=True)
class KonfiguracjaGit:
    """Repozytorium konfiguracji serwera, które program pokazuje i zmienia (`katalog`; brak = `/<serwer>/danaco-config`), oraz autor jego zatwierdzeń."""

    katalog: Path | None = None
    autor_nazwa: str = AUTOR_GIT_NAZWA_DOMYSLNA
    autor_email: str = AUTOR_GIT_EMAIL_DOMYSLNY


@dataclass(frozen=True)
class Zapomniane:
    wiek_min_h: float = 6.0
    cpu_maks_proc: float = 1.0
    wzorce: tuple[str, ...] = WZORCE_ZAPOMNIANYCH_DOMYSLNE


@dataclass(frozen=True)
class PowiadomieniaKolejkiNapraw:
    """Powiadomienia o przygotowanych naprawach (push i e-mail): nowe pozycje grupowane w oknie `digest_s`, przypomnienie o niezatwierdzonych co `reminder_s`."""

    push: bool = True
    email: bool = True
    digest_s: int = 120
    reminder_s: int = 86400
    on_failed: bool = True
    on_verified: bool = False


@dataclass(frozen=True)
class OknoWeryfikacjiNapraw:
    settle_s: int = 60
    deadline_s: int = 180


@dataclass(frozen=True)
class PrzygotowawcaKolejkiNapraw:
    """Ustawienie jednego przygotowawcy: wartość startowa włącznika (przełącznik z interfejsu zapisuje nadpisanie w danych kolejki) i jego opcje."""

    enabled: bool = True
    opcje: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class KolejkaNaprawUstawienia:
    """Kolejka przygotowanych napraw (sekcja `repair_queue`). Kolejka tylko wykrywa problemy i przygotowuje naprawy; nic nie jest wykonywane bez zatwierdzenia
    właściciela, więc nie ma żadnego pola „wykonuj automatycznie”. Domyślnie wyłączona."""

    enabled: bool = False
    check_interval_s: int = 15
    expire_after_s: int = 86400
    reprepare_after_failure_s: int = 3600
    history_days: int = 30
    history_limit: int = 500
    condition_min_age_s: int = 180
    notify: PowiadomieniaKolejkiNapraw = field(default_factory=PowiadomieniaKolejkiNapraw)
    verify_defaults: OknoWeryfikacjiNapraw = field(default_factory=OknoWeryfikacjiNapraw)
    preparers: dict[str, PrzygotowawcaKolejkiNapraw] = field(default_factory=dict)

    def przygotowawca(self, identyfikator: str) -> PrzygotowawcaKolejkiNapraw:
        """Ustawienie przygotowawcy; bez wpisu obowiązuje wartość startowa z `PRZYGOTOWAWCY_KOLEJKI`."""
        wpis = self.preparers.get(identyfikator)
        return wpis if wpis is not None else PrzygotowawcaKolejkiNapraw(enabled=PRZYGOTOWAWCY_KOLEJKI.get(identyfikator, False))


@dataclass(frozen=True)
class Poczta:
    serwer: str
    port: int
    nadawca: str
    plik_hasla: Path


@dataclass(frozen=True)
class ZarzadzaniePoczta:
    """Serwer pocztowy Stalwart (API zarządzania tylko na pętli zwrotnej tego serwera) i token Cloudflare do przekazywania."""

    serwer: str
    adres_api: str = "http://127.0.0.1:2580"
    uzytkownik: str = "danaco-official"
    plik_hasla: Path = Path("/etc/danaco/secrets/danaco-mail/hotmail/admin.password")
    plik_tokenu_cloudflare: Path = KATALOG_SEKRETOW / "cloudflare-poczta.token"


@dataclass(frozen=True)
class NadpisanieCelu:
    """Wyjątek od ustalonego z konfiguracji Caddy oczekiwanego stanu strony (np. strona za logowaniem zwraca 401)."""
    host: str
    kody: tuple[int, ...] | None = None
    przekierowanie: str | None = None
    tresc: str | None = None
    grupa: str | None = None
    poziom_maks: str | None = None
    nazwa: str | None = None


@dataclass(frozen=True)
class CelDodatkowy:
    """Cel dopisany ręcznie: strona (`https`) albo port usługi (`tcp`, `poczta`), którego nie widać w konfiguracji Caddy."""
    typ: str
    nazwa: str
    host: str
    adres: str | None = None
    port: int | None = None
    protokol: str | None = None
    kody: tuple[int, ...] = (200,)
    przekierowanie: str | None = None
    tresc: str | None = None
    grupa: str = "witryny"


@dataclass(frozen=True)
class Strony:
    """Sprawdzanie stron i usług firmy z zewnątrz; bez pola `strony` w ustawieniach sprawdzanie jest wyłączone."""
    wlaczone: bool = False
    co_ile_s: int = 120
    limit_czasu_s: float = 10.0
    rownolegle: int = 6
    ponowienia: int = 2
    odstep_ponowien_s: float = 5.0
    potwierdzenia: int = 2
    potwierdzenia_uwagi: int = 3
    certyfikat_dni_ostrzezenie: int = 14
    wolna_odpowiedz_ms: int = 8000
    prog_skupienia: int = 4
    agent: str = "danaco-diagnostic"
    resolwery: tuple[str, ...] = RESOLWERY_DOMYSLNE
    pliki_caddy: tuple[Path, ...] = (Path("/etc/caddy/Caddyfile"),)
    odswiezanie_celow_s: int = 600
    grupy: dict[str, tuple[str, ...]] = field(default_factory=lambda: dict(GRUPY_STRON_DOMYSLNE))
    wylaczone: tuple[str, ...] = ()
    nadpisania: tuple[NadpisanieCelu, ...] = ()
    dodatkowe: tuple[CelDodatkowy, ...] = ()
    poczta_porty_oczekiwane: tuple[int, ...] = PORTY_POCZTY_OCZEKIWANE_DOMYSLNE
    poczta_porty_dodatkowe: dict[str, tuple[int, ...]] = field(default_factory=dict)
    dopuszczone_sieci_dns: tuple[str, ...] = ()
    # Publiczne adresy tego serwera; gdy puste, program odczytuje je z interfejsu `siec.publiczny`.
    adresy_wlasne: tuple[str, ...] = ()
    # Nazwa z kropką, którą sprawdzanie przedstawia serwerom poczty (Stalwart odrzuca nazwy bez kropki); bez niej: host adresu publicznego.
    nazwa_ehlo: str | None = None
    # Najkrótszy odstęp między połączeniami z jednym serwerem poczty: Stalwart przyjmuje z jednego adresu najwyżej 5 połączeń na sekundę.
    odstep_poczty_s: float = 0.3


@dataclass(frozen=True)
class SearchConsole:
    """Odczyt Google Search Console kontem usługi: plik klucza (JSON, 0600) i właściwości (puste = wszystkie dostępne dla konta)."""

    klucz: Path
    wlasciwosci: tuple[str, ...] = ()
    uzupelnienie_dni: int = 486
    opoznienie_dni: int = 3


@dataclass(frozen=True)
class Mowa:
    """Mowa asystenta jak w Nexusie: Google Cloud (klucz API z pliku), a zapasowo lokalnie faster-whisper i Piper.

    Programy lokalne działają w osobnych jednostkach na koncie `uzytkownik` (bez uprawnień administratora), z ukrytymi ścieżkami `ukryte`;
    przy ustawionym `mowa_serwer` uruchamia je przez SSH sąsiad (bez jednostki lokalnej), a serwer bez programów Danaco niczego nie instaluje."""

    wlaczona: bool = True
    uzytkownik: str = "danaco-nexus-agent"
    ukryte: tuple[Path, ...] = (ETAPY_NEXUSA_1_0 / "production" / "nexus", ETAPY_NEXUSA_1_0 / "staging" / "nexus", Path("/danaco-nexus/danaco-users"), Path("/root"))
    google_klucz: Path = KLUCZ_GOOGLE_DOMYSLNY
    glos_domyslny: str = ""
    ffmpeg: str = "ffmpeg"
    # Nazwa sąsiada (z `sasiedzi`, z kluczem `ssh`), na którym działa ffmpeg; pusta = ffmpeg lokalnie.
    ffmpeg_serwer: str = ""
    # Nazwa sąsiada (jak wyżej), na którym działa zapasowa mowa lokalna (rozpoznawanie i Piper); pusta = na tym serwerze.
    # Ścieżki `python_rozpoznawania`, `model_rozpoznawania`, `piper` i `glos` dotyczą wtedy sąsiada, nie tego serwera.
    mowa_serwer: str = ""
    python_rozpoznawania: Path = KATALOG_PROGRAMOW / "dzwiek" / "mowa" / "srodowisko" / "bin" / "python"
    model_rozpoznawania: Path = KATALOG_PROGRAMOW / "modele" / "whisper-large-v3-turbo"
    piper: Path = KATALOG_PROGRAMOW / "dzwiek" / "lektor" / "piper" / "program" / "piper"
    glos: Path = KATALOG_PROGRAMOW / "modele" / "piper" / "pl_PL-gosia-medium.onnx"
    limit_czasu_s: int = 90


@dataclass(frozen=True)
class Asystent:
    """Asystent AI: Code CLI uruchamiany przez usługę według miejsca `miejsce` z danaco-config — program (przypięcie wersji), argumenty
    (model, wysiłek, narzędzia, MCP, limit kroków), zmienne i właściwości jednostki (konto, polityka, limit czasu) podaje polecenie
    `code_cli polecenie <miejsce>`. Konto miejsca musi być równe `uzytkownik` (ustawienie asystenta bez wartości domyślnej: wybiera je ekran Dostępy,
    także `root` dla Danaco Official; ścieżki domowe, klucze i `sudo` pochodzą z tego konta, więc zmiana konta to zmiana tego ustawienia, nie kodu).
    Katalog konfiguracji Claude Code (sesje rozmów) leży w `dane/asystent`.

    `tokeny` to katalog plików z tokenami kont Claude właściciela (po jednym na plik); usługa czyta tylko ich nazwy,
    a token przekazuje procesowi asystenta przez wejście, nie przez argumenty ani zmienne środowiska."""

    wlaczony: bool = False
    uzytkownik: str = ""
    code_cli: Path = CODE_CLI_DOMYSLNY
    miejsce: str = MIEJSCE_ASYSTENTA_DOMYSLNE
    tokeny: Path = TOKENY_ASYSTENTA_DOMYSLNE
    katalog_roboczy: Path = Path("/run/danaco-diagnostic/asystent")
    program: tuple[str, ...] = ("/usr/local/sbin/danaco-diagnostic",)
    mowa: Mowa = field(default_factory=Mowa)


@dataclass(frozen=True)
class Publikacja:
    """Wypychanie zatwierdzeń zmienionych w panelu do repozytorium zdalnego (GitHub), z którego drugi serwer pobiera konfigurację."""

    wlaczona: bool = False
    zdalne: str = "origin"
    galaz: str = "main"
    # Katalog konfiguracji `gh` z poświadczeniami konta, które może pisać do repozytorium (pomocnik `gh auth git-credential`).
    gh_config_dir: Path | None = None
    # Klucz SSH repozytorium zdalnego (klucz wdrożeniowy z zapisem), czytelny dla konta usługi: dla zdalnego adresu ssh (git@github.com:…).
    klucz_ssh: Path | None = None

    @property
    def poswiadczenia(self) -> bool:
        return self.gh_config_dir is not None or self.klucz_ssh is not None


@dataclass(frozen=True)
class DanacoConfig:
    """Zakładka Danaco Config: rejestr miejsc Code CLI, niezależne wychwytywanie uruchomień Claude i zapis konfiguracji miejsc."""

    korzen: Path = KATALOG_SERWERA / "danaco-config"
    magazyn: Path = KATALOG_SERWERA / "danaco-services" / "code-cli"
    program: Path = Path("/usr/local/sbin/danaco-code-cli")
    katalogi_kodu: tuple[Path, ...] = (KATALOG_SERWERA / "danaco-projects",)
    przechwytywanie: bool = True
    co_ile_skanu_kodu_s: int = 6 * 3600
    retencja_dni: int = 30
    poziom_alarmow: str = "ostrzezenie"
    # Przedrostki katalogów konfiguracji, w których `danaco-code-cli` uruchamia próby (tester wersji i próba miejsca): to nie są miejsca pracy.
    znaczniki_prob: tuple[str, ...] = ("danaco-tester.", "danaco-proba-miejsca.")
    publikacja: Publikacja = field(default_factory=Publikacja)

    @property
    def repozytorium(self) -> Path:
        return self.korzen / "danaco-code-cli-config"


@dataclass(frozen=True)
class EdytorPlikow:
    """Edytor plików: ochrona hasłem, odstęp sprawdzania zmiany pliku na dysku i czas ważności podglądu zapisu."""

    chronione: tuple[str, ...] = EDYTOR_CHRONIONE_DOMYSLNE
    sprawdzanie_zmian_s: int = 15
    wazny_podglad_s: int = 600


@dataclass(frozen=True)
class KatalogWspolny:
    id: str
    nazwa: str
    serwer: str
    sciezka: str


KATALOGI_WSPOLNE_DOMYSLNE = (KatalogWspolny("skrzynka-plikow", "Skrzynka plików", "danaco-server", "/danaco-server/danaco-cloud"),)


@dataclass(frozen=True)
class PlikiWspolne:
    """Repozytorium plików: katalogi wspólnego magazynu, limit wysyłanego pliku (MiB) i liczba ulubionych."""

    katalogi: tuple[KatalogWspolny, ...] = KATALOGI_WSPOLNE_DOMYSLNE
    limit_wysylania_mb: int = 200
    maks_ulubionych: int = 200


@dataclass(frozen=True)
class Odwiedziny:
    """Statystyki odwiedzin z dzienników Caddy tego serwera (wyłączone, dopóki ustawienia tego nie włączą)."""

    wlaczone: bool = False
    katalog_danych: Path | None = None
    katalogi_dziennikow: tuple[Path, ...] = (KATALOG_SERWERA / "danaco-services" / "logs",)
    konfiguracje_caddy: tuple[Path, ...] = (Path("/etc/caddy/Caddyfile"),)
    witryny: tuple[str, ...] = WITRYNY_DOMYSLNE
    aliasy: dict[str, str] = field(default_factory=lambda: dict(ALIASY_DOMYSLNE))
    uslugi: dict[str, str] = field(default_factory=lambda: dict(USLUGI_DOMYSLNE))
    techniczne: tuple[str, ...] = TECHNICZNE_DOMYSLNE
    zaparkowane: tuple[str, ...] = ZAPARKOWANE_DOMYSLNE
    testowe: tuple[str, ...] = TESTOWE_DOMYSLNE
    etapy_testowe: tuple[str, ...] = ETAPY_TESTOWE_DOMYSLNE
    zmiany_zrodla: tuple[tuple[str, str, str, bool], ...] = ZMIANY_ZRODLA_DOMYSLNE
    przerwa_wizyty_min: int = 30
    retencja_dni: int = 90
    co_ile_s: int = 120
    geolokalizacja: bool = True
    search_console: SearchConsole | None = None
    adresy_wewnetrzne: tuple[str, ...] = ADRESY_WEWNETRZNE_DOMYSLNE
    pomijaj_adresy_logowania: bool = True


SALES_FIELDS = {"enabled", "server", "stripe", "history_days", "ttl_s", "ekancelaria", "platforms"}
SALES_STRIPE_FIELDS = {"key_file", "api_version", "allow_full_key"}
SALES_EKANCELARIA_FIELDS = {"url", "secret_file", "server", "enabled"}
SALES_PLATFORM_FIELDS = {"id", "name", "hosts", "markers", "words"}
SALES_PLATFORM_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,29}$")
EKANCELARIA_URL_DEFAULT = "https://api.e-kancelaria.app"
EKANCELARIA_SECRET_DEFAULT = Path("/etc/danaco/secrets/e-kancelaria-app/worker-secret")
STRIPE_KEY_DEFAULT = Path("/etc/danaco/secrets/danaco-nexus-1.0/nexus-home/production/secrets/stripe-key")


@dataclass(frozen=True)
class SalesStripeSettings:
    """Klucz Stripe z pliku (0600 na serwerze zapytań; domyślnie istniejący klucz Nexus Home) i wersja API. Decyzja Danaco Official: klucz pełny jest dozwolony,
    a odczyt gwarantuje zapora w `sales_stripe` (tylko GET i lista ścieżek)."""

    key_file: Path = STRIPE_KEY_DEFAULT
    api_version: str = WERSJA_API_DOMYSLNA
    allow_full_key: bool = True


@dataclass(frozen=True)
class SalesEkancelariaSettings:
    """Zbiorcze statystyki Workera e-kancelaria.app (`GET /internal/statystyki`, bez danych osobowych) pod wspólnym sekretem Workera; zgoda Danaco Official z 21.10.2026
    wyłącznie na tę jedną ścieżkę i metodę GET. Sekret leży tylko na serwerze `server` (domyślnie danaco-server), inne instancje pytają go przez SSH."""

    url: str = EKANCELARIA_URL_DEFAULT
    secret_file: Path = EKANCELARIA_SECRET_DEFAULT
    server: str = "danaco-server"
    enabled: bool = True


@dataclass(frozen=True)
class SalesSettings:
    """Strona „Sprzedaż”: zapytania do Stripe wykonuje instancja na serwerze `server` (tam leży klucz), pozostałe instancje pytają ją przez SSH."""

    enabled: bool = True
    server: str = "danaco-nexus"
    stripe: SalesStripeSettings = field(default_factory=SalesStripeSettings)
    history_days: int = 70
    ttl_s: int = 150
    ekancelaria: SalesEkancelariaSettings | None = field(default_factory=SalesEkancelariaSettings)
    platforms: tuple[Platforma, ...] = PLATFORMY_DOMYSLNE


@dataclass(frozen=True)
class Ustawienia:
    serwer: str
    wyjscie: Path
    # Dziennik akcji naprawczych poza katalogiem programu (układ danaco-services: `<serwer>/danaco-services/logs/danaco-diagnostic/production`);
    # brak = `<wyjscie>/logs`.
    logi: Path | None = None
    port: int = 9180
    nasluch: tuple[str, ...] = ("127.0.0.1",)
    serwer_akcji: str = "danaco-nexus"
    adresy_strony: tuple[str, ...] = ("http://127.0.0.1:9180",)
    sasiedzi: tuple[Sasiad, ...] = ()
    haslo_modul: Path | None = None
    srodowiska_kod: Path | None = None
    kosz: Path = KOSZ_DOMYSLNY
    # Nakładka rm tego serwera, która przenosi do kosza (eksplorator plików usuwa tylko przez nią).
    rm_kosz: Path | None = None
    sesje: Path = SESJE_DOMYSLNE
    konfiguracje_claude: tuple[str, ...] = KONFIGURACJE_CLAUDE_DOMYSLNE
    siec: Siec = field(default_factory=Siec)
    uslugi_restart: tuple[str, ...] = USLUGI_RESTART_DOMYSLNE
    zapomniane: Zapomniane = field(default_factory=Zapomniane)
    progi: dict[str, tuple[float, float]] = field(default_factory=lambda: dict(PROGI_DOMYSLNE))
    co_ile_s: dict[str, int] = field(default_factory=lambda: dict(CO_ILE_DOMYSLNE))
    klucz_serwerow: Path = KATALOG_SEKRETOW / "servers-key"
    katalog_stanu: Path = Path("/run/danaco-diagnostic")
    # Wejście Caddy przez gniazdo uniksowe (tylko grupa Caddy może się połączyć).
    gniazdo_caddy: Path | None = None
    grupa_caddy: str = "caddy"
    adres_publiczny: str | None = None
    email_wlasciciela: str | None = None
    poczta: Poczta | None = None
    zarzadzanie_poczta: ZarzadzaniePoczta | None = None
    profil: Path = KATALOG_SEKRETOW / "wlasciciel.json"
    strony: Strony = field(default_factory=Strony)
    odwiedziny: Odwiedziny = field(default_factory=Odwiedziny)
    asystent: Asystent = field(default_factory=Asystent)
    danaco_config: DanacoConfig = field(default_factory=DanacoConfig)
    # Konto tego serwera, którym panel łączy się z dodawanym serwerem (instalacja zdalna); brak = dodawanie serwerów ze strony wyłączone.
    konto_dodawania_serwerow: str | None = None
    # Moduł „Drukarka” (sekcja `printer`); brak sekcji = moduł wyłączony na tym serwerze.
    printer: printer_settings.PrinterSettings | None = None
    # Moduł „Platformy” (pole `platforms`): przypisanie składników do platform firmy i progi oceny; brak pola = wykrycie domyślne z kodu.
    platforms: platforms_settings.PlatformsSettings = field(default_factory=platforms_settings.PlatformsSettings)
    # Strona „Git” (sekcja `git_repositories`): lokalne klony, konto właściciela klonów i klucze SSH; brak sekcji = wartości domyślne z `git_settings`.
    git_repositories: git_settings.GitSettings = field(default_factory=git_settings.GitSettings)
    edytor_plikow: EdytorPlikow = field(default_factory=EdytorPlikow)
    pliki_wspolne: PlikiWspolne = field(default_factory=PlikiWspolne)
    # Kolejka przygotowanych napraw (sekcja `repair_queue`); domyślnie wyłączona, a po włączeniu niczego sama nie wykonuje.
    repair_queue: KolejkaNaprawUstawienia = field(default_factory=KolejkaNaprawUstawienia)
    sales: SalesSettings = field(default_factory=SalesSettings)

    @property
    def sales_dir(self) -> Path:
        """Pamięć podręczna sprzedaży (zestaw z Stripe i kursy NBP, bez danych osobowych) leży poza `app/`, które instalator podmienia przy wydaniu."""
        return self.wyjscie / "data" / "sales"
    # Strona „Chmura” (sekcja `cloud`): wszystkie pola mają wartości domyślne, więc sekcja jest opcjonalna.
    cloud: cloud_settings.CloudSettings = field(default_factory=cloud_settings.CloudSettings)

    @property
    def katalog_danych_config(self) -> Path:
        """Uruchomienia Claude, wynik przeszukania kodu i blokada zapisu konfiguracji leżą poza `app/`, które instalator podmienia przy wydaniu."""
        return self.wyjscie / "data" / "danaco-config"

    konfiguracja_git: KonfiguracjaGit = field(default_factory=KonfiguracjaGit)

    @property
    def repozytorium_konfiguracji(self) -> Path:
        return self.konfiguracja_git.katalog or Path("/") / self.serwer / "danaco-config"

    @property
    def katalog_odwiedzin(self) -> Path:
        """Baza odwiedzin i pliki lokalizacji leżą poza `app/`, które instalator podmienia przy każdym wydaniu."""
        return self.odwiedziny.katalog_danych or self.wyjscie / "data" / "visits"

    @property
    def rp_id(self) -> str | None:
        """Identyfikator strony dla kluczy dostępu: nazwa hosta adresu publicznego."""
        return urlsplit(self.adres_publiczny).hostname if self.adres_publiczny else None

    @property
    def katalog_aplikacji(self) -> Path:
        return self.wyjscie / "app"

    @property
    def katalog_danych_asystenta(self) -> Path:
        """Dane asystenta (`konfiguracja/` Claude Code, instrukcja, ustawienia okna, rozmowy) leżą poza `app/`."""
        return self.wyjscie / "data" / "asystent"

    @property
    def katalog_logow(self) -> Path:
        return self.logi or self.wyjscie / "logs"

    @property
    def katalog_danych(self) -> Path:
        return self.wyjscie / "data"

    @property
    def katalog_edytora_duzego(self) -> Path:
        """Pliki tymczasowe sesji zapisu dużego pliku (treść łat wysyłana porcjami); usługa sprząta je przy starcie i po wygaśnięciu sesji."""
        return self.katalog_danych / "edytor-duzy"

    @property
    def serwer_wydaje_polecenia(self) -> bool:
        return self.serwer == self.serwer_akcji

    def sasiad(self, serwer: str) -> Sasiad | None:
        return next((s for s in self.sasiedzi if s.serwer == serwer), None)


def _blad(pole: str, opis: str) -> BladUstawien:
    return BladUstawien(f"Ustawienia: pole „{pole}” {opis}.")


def _tekst(dane: dict[str, Any], pole: str, domyslna: str | None = None) -> str:
    wartosc = dane.get(pole, domyslna)
    if not isinstance(wartosc, str) or not wartosc.strip():
        raise _blad(pole, "musi być niepustym tekstem")
    return wartosc.strip()


def _tekst_lub_nic(dane: dict[str, Any], pole: str, domyslna: str | None) -> str | None:
    wartosc = dane.get(pole, domyslna)
    if wartosc is None:
        return None
    if not isinstance(wartosc, str) or not wartosc.strip():
        raise _blad(pole, "musi być tekstem albo null")
    return wartosc.strip()


def _sciezka(dane: dict[str, Any], pole: str, domyslna: Path | None = None) -> Path:
    wartosc = dane.get(pole, str(domyslna) if domyslna is not None else None)
    if not isinstance(wartosc, str) or not wartosc.startswith("/"):
        raise _blad(pole, "musi być ścieżką bezwzględną")
    return Path(wartosc)


def _katalog_sesji(sciezka: Path) -> Path:
    """Ustawienie `sesje` z dawną wartością `…/danaco-user/sessions` albo `…/danaco-users/sessions` (przed przeniesieniem sesji do domów kont) wskazuje katalog
    użytkowników serwera."""
    return sciezka.parent if sciezka.name == "sessions" and sciezka.parent.name in ("danaco-user", "danaco-users") else sciezka


def _sciezka_lub_nic(dane: dict[str, Any], pole: str, domyslna: Path | None) -> Path | None:
    wartosc = dane.get(pole, str(domyslna) if domyslna is not None else None)
    if wartosc is None:
        return None
    if not isinstance(wartosc, str) or not wartosc.startswith("/"):
        raise _blad(pole, "musi być ścieżką bezwzględną albo null")
    return Path(wartosc)


def _lista_tekstow(dane: dict[str, Any], pole: str, domyslna: tuple[str, ...], sciezka: str | None = None) -> tuple[str, ...]:
    wartosc = dane.get(pole, list(domyslna))
    if not isinstance(wartosc, list) or not all(isinstance(x, str) and x.strip() for x in wartosc):
        raise _blad(sciezka or pole, "musi być listą niepustych tekstów")
    return tuple(x.strip() for x in wartosc)


def _wzorce_sciezek(dane: dict[str, Any], pole: str, domyslna: tuple[str, ...]) -> tuple[str, ...]:
    wartosci = _lista_tekstow(dane, pole, domyslna)
    if not all(w.startswith("/") for w in wartosci):
        raise _blad(pole, "musi być listą ścieżek bezwzględnych (wzorców glob)")
    return wartosci


def _slownik_hostow(dane: dict[str, Any], pole: str, domyslny: dict[str, str]) -> dict[str, str]:
    wartosc = dane.get(pole, domyslny)
    if not isinstance(wartosc, dict) or not all(isinstance(k, str) and k.strip() and isinstance(v, str) and v.strip() for k, v in wartosc.items()):
        raise _blad(f"odwiedziny.{pole}", "musi być obiektem, w którym nazwie hosta odpowiada niepusta nazwa domeny albo hosta")
    return {k.strip().lower(): v.strip().lower() for k, v in wartosc.items()}


def _zmiany_zrodla(dane: Any, domyslne: tuple[tuple[str, str, str, bool], ...], witryny: tuple[str, ...]) -> tuple[tuple[str, str, str, bool], ...]:
    """Lista zmian źródła danych: każda dotyczy witryny z listy `witryny`, ma istniejącą datę i opis; `bez_zasobow` (domyślnie fałsz) oznacza brak plików strony w dzienniku."""
    pole = "odwiedziny.zmiany_zrodla"
    if dane is None:
        return domyslne
    if not isinstance(dane, list):
        raise _blad(pole, "musi być listą obiektów z polami „witryna”, „od” (RRRR-MM-DD), „opis” i opcjonalnie „bez_zasobow”")
    wynik = []
    for i, wpis in enumerate(dane):
        miejsce = f"{pole}[{i}]"
        if not isinstance(wpis, dict) or not {"witryna", "od", "opis"} <= set(wpis) <= {"witryna", "od", "opis", "bez_zasobow"}:
            raise _blad(miejsce, "musi być obiektem z polami „witryna”, „od”, „opis” i opcjonalnie „bez_zasobow”")
        if not all(isinstance(wpis[k], str) and wpis[k].strip() for k in ("witryna", "od", "opis")) or not isinstance(wpis.get("bez_zasobow", False), bool):
            raise _blad(miejsce, "ma niepoprawny typ pola (teksty oraz wartość true albo false w „bez_zasobow”)")
        try:
            date.fromisoformat(wpis["od"].strip())
        except ValueError:
            raise _blad(f"{miejsce}.od", "musi być istniejącą datą w formacie RRRR-MM-DD") from None
        host = wpis["witryna"].strip().lower()
        if not any(fnmatch.fnmatchcase(host, wzor) for wzor in witryny):
            raise _blad(f"{miejsce}.witryna", f"({host}) nie występuje na liście odwiedziny.witryny")
        wynik.append((host, wpis["od"].strip(), wpis["opis"].strip(), bool(wpis.get("bez_zasobow", False))))
    return tuple(wynik)


def _aliasy(dane: dict[str, Any], domyslne: dict[str, str]) -> dict[str, str]:
    """Aliasy host → cel bez przekierowania na siebie i bez cykli (cykl uniemożliwiłby doliczenie aliasu do hosta docelowego)."""
    aliasy = _slownik_hostow(dane, "aliasy", domyslne)
    for alias, cel in aliasy.items():
        if alias == cel:
            raise _blad("odwiedziny.aliasy", f"zawiera alias {alias} prowadzący na samego siebie")
        odwiedzone = {alias}
        while cel in aliasy:
            if cel in odwiedzone:
                raise _blad("odwiedziny.aliasy", f"zawiera cykl przekierowań z udziałem {alias}")
            odwiedzone.add(cel)
            cel = aliasy[cel]
    return aliasy


def _adresy_sieci(dane: dict[str, Any], pole: str, domyslna: tuple[str, ...]) -> tuple[str, ...]:
    wartosci = _lista_tekstow(dane, pole, domyslna)
    for wartosc in wartosci:
        try:
            ipaddress.ip_network(wartosc, strict=False)
        except ValueError:
            raise _blad(f"odwiedziny.{pole}", f"zawiera niepoprawny adres albo sieć: {wartosc}") from None
    return wartosci


def _liczba(dane: dict[str, Any], pole: str, domyslna: float, minimum: float, maksimum: float) -> float:
    wartosc = dane.get(pole, domyslna)
    if isinstance(wartosc, bool) or not isinstance(wartosc, (int, float)) or not minimum <= wartosc <= maksimum:
        raise _blad(pole, f"musi być liczbą od {minimum:g} do {maksimum:g}")
    return wartosc


def _adres_url(pole: str, adres: Any) -> str:
    if not isinstance(adres, str):
        raise _blad(pole, "musi zawierać adresy w formacie http://adres:port")
    czesci = urlsplit(adres)
    if czesci.scheme not in ("http", "https") or not czesci.hostname or czesci.path not in ("", "/") or czesci.query:
        raise _blad(pole, f"zawiera niepoprawny adres „{adres}” (oczekiwano http://adres:port)")
    return f"{czesci.scheme}://{czesci.netloc}"


def _adres_ip(pole: str, adres: Any) -> str:
    try:
        return str(ipaddress.IPv4Address(adres))
    except (ValueError, TypeError) as blad:
        raise _blad(pole, f"zawiera niepoprawny adres IPv4 „{adres}”") from blad


def _wzorce(dane: dict[str, Any]) -> tuple[str, ...]:
    wzorce = _lista_tekstow(dane, "wzorce", WZORCE_ZAPOMNIANYCH_DOMYSLNE)
    for wzorzec in wzorce:
        try:
            re.compile(wzorzec)
        except re.error as blad:
            raise _blad("zapomniane.wzorce", f"zawiera niepoprawne wyrażenie „{wzorzec}” ({blad})") from blad
    return wzorce


def _siec(dane: Any) -> Siec:
    if dane is None:
        return Siec()
    if not isinstance(dane, dict):
        raise _blad("siec", "musi być obiektem")
    nieznane = set(dane) - {"publiczny", "vrack", "wireguard", "monitoring_json", "nazwy_peerow"}
    if nieznane:
        raise _blad("siec", f"zawiera nieznane pola: {', '.join(sorted(nieznane))}")
    domyslna = Siec()
    interfejsy = {}
    for pole in ("publiczny", "vrack", "wireguard"):
        nazwa = _tekst_lub_nic(dane, pole, getattr(domyslna, pole))
        if nazwa is not None and not NAZWA_INTERFEJSU.match(nazwa):
            raise _blad(f"siec.{pole}", "musi być poprawną nazwą interfejsu sieciowego")
        interfejsy[pole] = nazwa
    monitoring = _sciezka_lub_nic(dane, "monitoring_json", domyslna.monitoring_json)
    nazwy = dane.get("nazwy_peerow", NAZWY_PEEROW_DOMYSLNE)
    if not isinstance(nazwy, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in nazwy.items()):
        raise _blad("siec.nazwy_peerow", "musi być obiektem adres → nazwa")
    return Siec(monitoring_json=monitoring, nazwy_peerow=dict(nazwy), **interfejsy)


def _zapomniane(dane: Any) -> Zapomniane:
    if dane is None:
        return Zapomniane()
    if not isinstance(dane, dict):
        raise _blad("zapomniane", "musi być obiektem")
    nieznane = set(dane) - {"wiek_min_h", "cpu_maks_proc", "wzorce"}
    if nieznane:
        raise _blad("zapomniane", f"zawiera nieznane pola: {', '.join(sorted(nieznane))}")
    domyslne = Zapomniane()
    return Zapomniane(
        wiek_min_h=_liczba(dane, "wiek_min_h", domyslne.wiek_min_h, 0, 24 * 365),
        cpu_maks_proc=_liczba(dane, "cpu_maks_proc", domyslne.cpu_maks_proc, 0, 100),
        wzorce=_wzorce(dane),
    )


def _printer(dane: Any, katalog_danych: Path) -> printer_settings.PrinterSettings | None:
    try:
        return printer_settings.from_dict(dane, data_dir=katalog_danych)
    except printer_settings.PrinterSettingsError as blad:
        raise BladUstawien(f"Ustawienia: {blad}.") from blad


def _platforms(dane: Any) -> platforms_settings.PlatformsSettings:
    try:
        return platforms_settings.from_dict(dane)
    except platforms_settings.PlatformsSettingsError as blad:
        raise BladUstawien(str(blad)) from blad
def _git_repositories(dane: Any) -> git_settings.GitSettings:
    try:
        return git_settings.from_dict(dane)
    except git_settings.GitSettingsError as blad:
        raise BladUstawien(f"{blad}.") from blad
def _edytor_plikow(dane: Any) -> EdytorPlikow:
    if dane is None:
        return EdytorPlikow()
    if not isinstance(dane, dict) or set(dane) - EDYTOR_PLIKOW_POLA:
        raise _blad("edytor_plikow", "musi być obiektem ze znanymi polami (chronione, sprawdzanie_zmian_s, wazny_podglad_s)")
    domyslne = EdytorPlikow()
    chronione = _lista_tekstow(dane, "chronione", domyslne.chronione, "edytor_plikow.chronione")
    if len(chronione) > 100 or any(len(w) > 300 for w in chronione):
        raise _blad("edytor_plikow.chronione", "może mieć do 100 wzorców po najwyżej 300 znaków")
    return EdytorPlikow(
        chronione=chronione,
        sprawdzanie_zmian_s=int(_liczba(dane, "sprawdzanie_zmian_s", domyslne.sprawdzanie_zmian_s, 5, 600)),
        wazny_podglad_s=int(_liczba(dane, "wazny_podglad_s", domyslne.wazny_podglad_s, 60, 3600)),
    )


def _katalog_wspolny(wpis: Any) -> KatalogWspolny:
    if not isinstance(wpis, dict) or set(wpis) - KATALOG_WSPOLNY_POLA:
        raise _blad("pliki_wspolne.katalogi", "ma niepoprawny wpis (dozwolone: id, nazwa, serwer, sciezka)")
    id_katalogu = _tekst(wpis, "id")
    if not WZOR_ID_KATALOGU_WSPOLNEGO.match(id_katalogu):
        raise _blad("pliki_wspolne.katalogi.id", "musi być identyfikatorem z małych liter, cyfr i myślników")
    serwer = _tekst(wpis, "serwer")
    if not NAZWA_SERWERA.match(serwer):
        raise _blad("pliki_wspolne.katalogi.serwer", f"zawiera niepoprawną nazwę „{serwer}”")
    sciezka = _tekst(wpis, "sciezka")
    if not sciezka.startswith("/") or "\x00" in sciezka or len(sciezka) > 4096 or sciezka.rstrip("/") == "" or ".." in sciezka.split("/"):
        raise _blad("pliki_wspolne.katalogi.sciezka", "musi być ścieżką bezwzględną bez „..” i nie może być katalogiem głównym")
    nazwa = _tekst(wpis, "nazwa", id_katalogu)
    if len(nazwa) > 80:
        raise _blad("pliki_wspolne.katalogi.nazwa", "może mieć najwyżej 80 znaków")
    return KatalogWspolny(id_katalogu, nazwa, serwer, "/" + sciezka.strip("/"))


def _pliki_wspolne(dane: Any) -> PlikiWspolne:
    if dane is None:
        return PlikiWspolne()
    if not isinstance(dane, dict) or set(dane) - PLIKI_WSPOLNE_POLA:
        raise _blad("pliki_wspolne", "musi być obiektem ze znanymi polami (katalogi, limit_wysylania_mb, maks_ulubionych)")
    domyslne = PlikiWspolne()
    katalogi = domyslne.katalogi
    if "katalogi" in dane:
        if not isinstance(dane["katalogi"], list) or len(dane["katalogi"]) > 50:
            raise _blad("pliki_wspolne.katalogi", "musi być listą najwyżej 50 katalogów")
        katalogi = tuple(_katalog_wspolny(w) for w in dane["katalogi"])
        if len({k.id for k in katalogi}) != len(katalogi):
            raise _blad("pliki_wspolne.katalogi", "ma powtórzony identyfikator")
    return PlikiWspolne(
        katalogi=katalogi,
        limit_wysylania_mb=int(_liczba(dane, "limit_wysylania_mb", domyslne.limit_wysylania_mb, 1, 4000)),
        maks_ulubionych=int(_liczba(dane, "maks_ulubionych", domyslne.maks_ulubionych, 1, 2000)),
    )
def _cloud(dane: Any) -> cloud_settings.CloudSettings:
    try:
        return cloud_settings.from_dict(dane)
    except cloud_settings.CloudSettingsError as blad:
        raise BladUstawien(f"Ustawienia: {blad}.") from blad


def _konfiguracja_git(dane: Any) -> KonfiguracjaGit:
    if dane is None:
        return KonfiguracjaGit()
    if not isinstance(dane, dict):
        raise _blad("konfiguracja_git", "musi być obiektem")
    nieznane = set(dane) - KONFIGURACJA_GIT_POLA
    if nieznane:
        raise _blad("konfiguracja_git", f"zawiera nieznane pola: {', '.join(sorted(nieznane))}")
    email = _tekst(dane, "autor_email", AUTOR_GIT_EMAIL_DOMYSLNY)
    if not EMAIL.match(email):
        raise _blad("konfiguracja_git.autor_email", "musi być adresem e-mail")
    nazwa = _tekst(dane, "autor_nazwa", AUTOR_GIT_NAZWA_DOMYSLNA)
    if len(nazwa) > 100 or any(znak in nazwa for znak in "<>\n\r\x00"):
        raise _blad("konfiguracja_git.autor_nazwa", "musi być krótką nazwą bez znaków <, > i nowego wiersza")
    return KonfiguracjaGit(katalog=_sciezka_lub_nic(dane, "katalog", None), autor_nazwa=nazwa, autor_email=email)


def _progi(dane: Any) -> dict[str, tuple[float, float]]:
    progi = dict(PROGI_DOMYSLNE)
    if dane is None:
        return progi
    if not isinstance(dane, dict):
        raise _blad("progi", "musi być obiektem")
    for nazwa, wartosc in dane.items():
        if nazwa not in PROGI_DOMYSLNE:
            raise _blad("progi", f"zawiera nieznany próg „{nazwa}”")
        poprawna = (
            isinstance(wartosc, list) and len(wartosc) == 2
            and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in wartosc)
        )
        if not poprawna:
            raise _blad(f"progi.{nazwa}", "musi być parą liczb [ostrzeżenie, krytyczny]")
        progi[nazwa] = (wartosc[0], wartosc[1])
    return progi


def _co_ile(dane: Any) -> dict[str, int]:
    wynik = dict(CO_ILE_DOMYSLNE)
    if dane is None:
        return wynik
    if not isinstance(dane, dict):
        raise _blad("co_ile_s", "musi być obiektem")
    for nazwa, wartosc in dane.items():
        if nazwa not in CO_ILE_DOMYSLNE:
            raise _blad("co_ile_s", f"zawiera nieznany klucz „{nazwa}”")
        if isinstance(wartosc, bool) or not isinstance(wartosc, int) or not 1 <= wartosc <= 86400:
            raise _blad(f"co_ile_s.{nazwa}", "musi być liczbą całkowitą sekund od 1 do 86400")
        wynik[nazwa] = wartosc
    return wynik


def _sasiedzi(dane: Any) -> tuple[Sasiad, ...]:
    if dane is None:
        return ()
    if not isinstance(dane, list):
        raise _blad("sasiedzi", "musi być listą")
    wynik = []
    for wpis in dane:
        if not isinstance(wpis, dict) or set(wpis) - {"serwer", "adresy", "ssh", "ssh_konto", "ssh_konfiguracja", "wylaczony"}:
            raise _blad("sasiedzi", "ma niepoprawny wpis (dozwolone: serwer, adresy, ssh, ssh_konto, ssh_konfiguracja, wylaczony)")
        if not isinstance(wpis.get("wylaczony", False), bool):
            raise _blad("sasiedzi.wylaczony", "musi być wartością true albo false")
        serwer = _tekst(wpis, "serwer")
        if not NAZWA_SERWERA.match(serwer):
            raise _blad("sasiedzi.serwer", f"zawiera niepoprawną nazwę „{serwer}”")
        adresy = wpis.get("adresy", [])
        if not isinstance(adresy, list):
            raise _blad("sasiedzi.adresy", "musi być listą adresów")
        ssh = _tekst_lub_nic(wpis, "ssh", None)
        # Konto połączenia nie ma wartości domyślnej: sąsiad z aliasem ssh musi je podać (ekran Dostępy), sąsiad bez ssh go nie potrzebuje.
        ssh_konto = _tekst(wpis, "ssh_konto") if ssh is not None else (_tekst_lub_nic(wpis, "ssh_konto", None) or "")
        if ssh_konto and not WZOR_UZYTKOWNIKA.match(ssh_konto):
            raise _blad("sasiedzi.ssh_konto", f"zawiera niepoprawną nazwę konta „{ssh_konto}”")
        wynik.append(Sasiad(
            serwer=serwer,
            adresy=tuple(_adres_url("sasiedzi.adresy", a) for a in adresy),
            ssh=ssh,
            ssh_konto=ssh_konto,
            ssh_konfiguracja=str(_sciezka_lub_nic(wpis, "ssh_konfiguracja", None)) if wpis.get("ssh_konfiguracja") is not None else None,
            wylaczony=wpis.get("wylaczony", False),
        ))
    return tuple(wynik)


def _poczta(dane: Any) -> Poczta | None:
    if dane is None:
        return None
    if not isinstance(dane, dict) or set(dane) - {"serwer", "port", "nadawca", "plik_hasla"}:
        raise _blad("poczta", "musi być obiektem z polami serwer, port, nadawca, plik_hasla")
    nadawca = _tekst(dane, "nadawca")
    if not EMAIL.match(nadawca):
        raise _blad("poczta.nadawca", "musi być adresem e-mail")
    return Poczta(
        serwer=_tekst(dane, "serwer"),
        port=int(_liczba(dane, "port", 587, 1, 65535)),
        nadawca=nadawca,
        plik_hasla=_sciezka(dane, "plik_hasla"),
    )


def _zarzadzanie_poczta(dane: Any) -> ZarzadzaniePoczta | None:
    if dane is None:
        return None
    try:
        return _zarzadzanie_poczta_pola(dane)
    except BladUstawien as blad:
        raise BladUstawien(f"{str(blad).rstrip('.')} (sekcja zarzadzanie_poczta).") from blad


def _zarzadzanie_poczta_pola(dane: Any) -> ZarzadzaniePoczta:
    pola = {"serwer", "adres_api", "uzytkownik", "plik_hasla", "plik_tokenu_cloudflare"}
    if not isinstance(dane, dict) or set(dane) - pola:
        raise _blad("zarzadzanie_poczta", f"musi być obiektem z polami: {', '.join(sorted(pola))}")
    serwer = _tekst(dane, "serwer")
    if not NAZWA_SERWERA.match(serwer):
        raise _blad("zarzadzanie_poczta.serwer", "musi być nazwą małymi literami, cyframi i myślnikami")
    domyslne = ZarzadzaniePoczta(serwer)
    adres = _adres_url("zarzadzanie_poczta.adres_api", dane.get("adres_api", domyslne.adres_api))
    if urlsplit(adres).hostname not in ("127.0.0.1", "localhost", "::1"):
        raise _blad("zarzadzanie_poczta.adres_api", "musi wskazywać pętlę zwrotną (127.0.0.1)")
    return ZarzadzaniePoczta(
        serwer=serwer,
        adres_api=adres,
        uzytkownik=_tekst(dane, "uzytkownik", domyslne.uzytkownik),
        plik_hasla=_sciezka(dane, "plik_hasla", domyslne.plik_hasla),
        plik_tokenu_cloudflare=_sciezka(dane, "plik_tokenu_cloudflare", domyslne.plik_tokenu_cloudflare),
    )


def _kody_http(pole: str, wartosc: Any) -> tuple[int, ...]:
    if not isinstance(wartosc, list) or not wartosc or not all(isinstance(k, int) and not isinstance(k, bool) and 100 <= k <= 599 for k in wartosc):
        raise _blad(pole, "musi być niepustą listą kodów odpowiedzi HTTP (100–599)")
    return tuple(wartosc)


def _nadpisanie_celu(wpis: Any) -> NadpisanieCelu:
    dozwolone = {"host", "kody", "przekierowanie", "tresc", "grupa", "poziom_maks", "nazwa"}
    if not isinstance(wpis, dict) or set(wpis) - dozwolone or not isinstance(wpis.get("host"), str) or not wpis["host"].strip():
        raise _blad("strony.nadpisania", f"ma niepoprawny wpis (dozwolone: {', '.join(sorted(dozwolone))}; host jest wymagany)")
    grupa = wpis.get("grupa")
    if grupa is not None and grupa not in GRUPY_STRON:
        raise _blad("strony.nadpisania.grupa", f"musi być jedną z: {', '.join(GRUPY_STRON)}")
    poziom = wpis.get("poziom_maks")
    if poziom is not None and poziom not in POZIOMY_NAJWYZSZE_STRON:
        raise _blad("strony.nadpisania.poziom_maks", f"musi być jednym z: {', '.join(POZIOMY_NAJWYZSZE_STRON)}")
    for pole in ("przekierowanie", "tresc", "nazwa"):
        if wpis.get(pole) is not None and not isinstance(wpis[pole], str):
            raise _blad(f"strony.nadpisania.{pole}", "musi być tekstem")
    return NadpisanieCelu(
        host=wpis["host"].strip().lower(), kody=_kody_http("strony.nadpisania.kody", wpis["kody"]) if "kody" in wpis else None,
        przekierowanie=wpis.get("przekierowanie"), tresc=wpis.get("tresc"), grupa=grupa, poziom_maks=poziom, nazwa=wpis.get("nazwa"),
    )


def _cel_dodatkowy(wpis: Any) -> CelDodatkowy:
    dozwolone = {"typ", "nazwa", "adres", "host", "port", "protokol", "kody", "przekierowanie", "tresc", "grupa"}
    if not isinstance(wpis, dict) or set(wpis) - dozwolone or wpis.get("typ") not in ("https", "tcp", "poczta"):
        raise _blad("strony.dodatkowe", f"ma niepoprawny wpis (dozwolone: {', '.join(sorted(dozwolone))}; typ: https, tcp albo poczta)")
    grupa = wpis.get("grupa", "poczta" if wpis["typ"] != "https" else "witryny")
    if grupa not in GRUPY_STRON:
        raise _blad("strony.dodatkowe.grupa", f"musi być jedną z: {', '.join(GRUPY_STRON)}")
    adres, host, port = wpis.get("adres"), wpis.get("host"), wpis.get("port")
    if wpis["typ"] == "https":
        czesci = urlsplit(adres) if isinstance(adres, str) else None
        if czesci is None or czesci.scheme != "https" or not czesci.hostname:
            raise _blad("strony.dodatkowe.adres", "musi być adresem https://nazwa/ścieżka")
        host = czesci.hostname.lower()
    else:
        if not isinstance(host, str) or not host.strip():
            raise _blad("strony.dodatkowe.host", "jest wymagany dla celu tcp i poczta")
        if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
            raise _blad("strony.dodatkowe.port", "musi być numerem portu 1–65535")
        host = host.strip().lower()
    protokol = wpis.get("protokol")
    if protokol is not None and protokol not in set(PORTY_POCZTY_DOMYSLNE.values()):
        raise _blad("strony.dodatkowe.protokol", f"musi być jednym z: {', '.join(sorted(set(PORTY_POCZTY_DOMYSLNE.values())))}")
    nazwa = wpis.get("nazwa")
    if nazwa is not None and not isinstance(nazwa, str):
        raise _blad("strony.dodatkowe.nazwa", "musi być tekstem")
    return CelDodatkowy(
        typ=wpis["typ"], nazwa=nazwa or (host if wpis["typ"] == "https" else f"{host}, port {port}"), host=host, adres=adres, port=port, protokol=protokol,
        kody=_kody_http("strony.dodatkowe.kody", wpis["kody"]) if "kody" in wpis else (200,), przekierowanie=wpis.get("przekierowanie"),
        tresc=wpis.get("tresc"), grupa=grupa,
    )


def _grupy_stron(dane: Any) -> dict[str, tuple[str, ...]]:
    grupy = dict(GRUPY_STRON_DOMYSLNE)
    if dane is None:
        return grupy
    if not isinstance(dane, dict) or set(dane) - set(GRUPY_STRON_DOMYSLNE):
        raise _blad("strony.grupy", f"musi być obiektem z polami: {', '.join(GRUPY_STRON_DOMYSLNE)}")
    for nazwa, wzorce in dane.items():
        if not isinstance(wzorce, list) or not all(isinstance(w, str) and w.strip() for w in wzorce):
            raise _blad(f"strony.grupy.{nazwa}", "musi być listą wzorców nazw (np. test.*)")
        grupy[nazwa] = tuple(w.strip().lower() for w in wzorce)
    return grupy


def _porty_poczty(pole: str, wartosc: Any) -> tuple[int, ...]:
    if not isinstance(wartosc, list) or not all(isinstance(p, int) and not isinstance(p, bool) and p in PORTY_POCZTY_DOMYSLNE for p in wartosc):
        raise _blad(pole, f"musi być listą portów spośród: {', '.join(str(p) for p in PORTY_POCZTY_DOMYSLNE)}")
    return tuple(wartosc)


def _strony(dane: Any) -> Strony:
    if dane is None:
        return Strony()
    if not isinstance(dane, dict) or set(dane) - POLA_STRON:
        raise _blad("strony", f"musi być obiektem z polami spośród: {', '.join(sorted(POLA_STRON))}")
    domyslne = Strony()
    if not isinstance(dane.get("wlaczone", False), bool):
        raise _blad("strony.wlaczone", "musi być wartością true albo false")
    resolwery = _lista_tekstow(dane, "resolwery", domyslne.resolwery)
    for adres in resolwery:
        try:
            ipaddress.ip_address(adres)
        except ValueError as blad:
            raise _blad("strony.resolwery", f"zawiera niepoprawny adres IP „{adres}”") from blad
    sieci = _lista_tekstow(dane, "dopuszczone_sieci_dns", domyslne.dopuszczone_sieci_dns)
    for siec in sieci:
        try:
            ipaddress.ip_network(siec)
        except ValueError as blad:
            raise _blad("strony.dopuszczone_sieci_dns", f"zawiera niepoprawną sieć „{siec}”") from blad
    adresy_wlasne = _lista_tekstow(dane, "adresy_wlasne", ())
    for adres in adresy_wlasne:
        try:
            ipaddress.ip_address(adres)
        except ValueError as blad:
            raise _blad("strony.adresy_wlasne", f"zawiera niepoprawny adres IP „{adres}”") from blad
    nadpisania = dane.get("nadpisania", [])
    dodatkowe = dane.get("dodatkowe", [])
    dodatkowe_porty = dane.get("poczta_porty_dodatkowe", {})
    if not isinstance(nadpisania, list) or not isinstance(dodatkowe, list):
        raise _blad("strony", "pola nadpisania i dodatkowe muszą być listami")
    if not isinstance(dodatkowe_porty, dict):
        raise _blad("strony.poczta_porty_dodatkowe", "musi być obiektem wzorzec nazwy → lista portów")
    return Strony(
        wlaczone=dane.get("wlaczone", False),
        co_ile_s=int(_liczba(dane, "co_ile_s", domyslne.co_ile_s, 30, 3600)),
        limit_czasu_s=float(_liczba(dane, "limit_czasu_s", domyslne.limit_czasu_s, 1, 60)),
        rownolegle=int(_liczba(dane, "rownolegle", domyslne.rownolegle, 1, 16)),
        ponowienia=int(_liczba(dane, "ponowienia", domyslne.ponowienia, 0, 5)),
        odstep_ponowien_s=float(_liczba(dane, "odstep_ponowien_s", domyslne.odstep_ponowien_s, 0, 60)),
        potwierdzenia=int(_liczba(dane, "potwierdzenia", domyslne.potwierdzenia, 1, 10)),
        potwierdzenia_uwagi=int(_liczba(dane, "potwierdzenia_uwagi", domyslne.potwierdzenia_uwagi, 1, 20)),
        certyfikat_dni_ostrzezenie=int(_liczba(dane, "certyfikat_dni_ostrzezenie", domyslne.certyfikat_dni_ostrzezenie, 1, 90)),
        wolna_odpowiedz_ms=int(_liczba(dane, "wolna_odpowiedz_ms", domyslne.wolna_odpowiedz_ms, 500, 120000)),
        prog_skupienia=int(_liczba(dane, "prog_skupienia", domyslne.prog_skupienia, 2, 1000)),
        agent=_tekst(dane, "agent", domyslne.agent),
        resolwery=resolwery,
        pliki_caddy=tuple(_sciezka({"p": p}, "p") for p in _lista_tekstow(dane, "pliki_caddy", tuple(str(p) for p in domyslne.pliki_caddy))),
        odswiezanie_celow_s=int(_liczba(dane, "odswiezanie_celow_s", domyslne.odswiezanie_celow_s, 30, 86400)),
        grupy=_grupy_stron(dane.get("grupy")),
        wylaczone=tuple(w.lower() for w in _lista_tekstow(dane, "wylaczone", ())),
        nadpisania=tuple(_nadpisanie_celu(w) for w in nadpisania),
        dodatkowe=tuple(_cel_dodatkowy(w) for w in dodatkowe),
        poczta_porty_oczekiwane=_porty_poczty("strony.poczta_porty_oczekiwane", dane.get("poczta_porty_oczekiwane", list(PORTY_POCZTY_OCZEKIWANE_DOMYSLNE))),
        poczta_porty_dodatkowe={str(w).lower(): _porty_poczty("strony.poczta_porty_dodatkowe", p) for w, p in dodatkowe_porty.items()},
        dopuszczone_sieci_dns=sieci,
        adresy_wlasne=adresy_wlasne,
        nazwa_ehlo=_tekst_lub_nic(dane, "nazwa_ehlo", None),
        odstep_poczty_s=float(_liczba(dane, "odstep_poczty_s", domyslne.odstep_poczty_s, 0, 5)),
    )


def _sciezki(dane: dict[str, Any], pole: str, domyslne: tuple[Path, ...], nazwa: str) -> tuple[Path, ...]:
    wartosc = dane.get(pole, [str(s) for s in domyslne])
    if not isinstance(wartosc, list) or not all(isinstance(x, str) and x.startswith("/") for x in wartosc):
        raise _blad(f"{nazwa}.{pole}", "musi być listą ścieżek bezwzględnych")
    return tuple(Path(x) for x in wartosc)


def _search_console(dane: Any) -> SearchConsole | None:
    if dane is None:
        return None
    if not isinstance(dane, dict) or set(dane) - SEARCH_CONSOLE_POLA:
        raise _blad("odwiedziny.search_console", "musi być obiektem z polami klucz, wlasciwosci, uzupelnienie_dni, opoznienie_dni")
    return SearchConsole(
        klucz=_sciezka(dane, "klucz"),
        wlasciwosci=_lista_tekstow(dane, "wlasciwosci", ()),
        uzupelnienie_dni=int(_liczba(dane, "uzupelnienie_dni", 486, 1, 487)),
        opoznienie_dni=int(_liczba(dane, "opoznienie_dni", 3, 0, 30)),
    )


def _odwiedziny(dane: Any) -> Odwiedziny:
    if dane is None:
        return Odwiedziny()
    if not isinstance(dane, dict) or set(dane) - ODWIEDZINY_POLA:
        nieznane = ", ".join(sorted(set(dane) - ODWIEDZINY_POLA)) if isinstance(dane, dict) else ""
        raise _blad("odwiedziny", "musi być obiektem ze znanymi polami" + (f" (nieznane: {nieznane})" if nieznane else ""))
    domyslne = Odwiedziny()
    for pole in ("wlaczone", "geolokalizacja", "pomijaj_adresy_logowania"):
        if not isinstance(dane.get(pole, True), bool):
            raise _blad(f"odwiedziny.{pole}", "musi być wartością true albo false")
    witryny = _lista_tekstow(dane, "witryny", domyslne.witryny, "odwiedziny.witryny")
    return Odwiedziny(
        wlaczone=dane.get("wlaczone", domyslne.wlaczone),
        katalog_danych=_sciezka_lub_nic(dane, "katalog_danych", None),
        katalogi_dziennikow=_sciezki(dane, "katalogi_dziennikow", domyslne.katalogi_dziennikow, "odwiedziny"),
        konfiguracje_caddy=_sciezki(dane, "konfiguracje_caddy", domyslne.konfiguracje_caddy, "odwiedziny"),
        witryny=witryny,
        aliasy=_aliasy(dane, domyslne.aliasy),
        uslugi=_slownik_hostow(dane, "uslugi", domyslne.uslugi),
        techniczne=_lista_tekstow(dane, "techniczne", domyslne.techniczne, "odwiedziny.techniczne"),
        zaparkowane=_lista_tekstow(dane, "zaparkowane", domyslne.zaparkowane, "odwiedziny.zaparkowane"),
        zmiany_zrodla=_zmiany_zrodla(dane.get("zmiany_zrodla"), domyslne.zmiany_zrodla, witryny),
        testowe=_lista_tekstow(dane, "testowe", domyslne.testowe, "odwiedziny.testowe"),
        etapy_testowe=_lista_tekstow(dane, "etapy_testowe", domyslne.etapy_testowe, "odwiedziny.etapy_testowe"),
        przerwa_wizyty_min=int(_liczba(dane, "przerwa_wizyty_min", domyslne.przerwa_wizyty_min, 1, 240)),
        retencja_dni=int(_liczba(dane, "retencja_dni", domyslne.retencja_dni, 1, 3650)),
        co_ile_s=int(_liczba(dane, "co_ile_s", domyslne.co_ile_s, 10, 86400)),
        geolokalizacja=dane.get("geolokalizacja", domyslne.geolokalizacja),
        search_console=_search_console(dane.get("search_console")),
        adresy_wewnetrzne=_adresy_sieci(dane, "adresy_wewnetrzne", domyslne.adresy_wewnetrzne),
        pomijaj_adresy_logowania=dane.get("pomijaj_adresy_logowania", domyslne.pomijaj_adresy_logowania),
    )


def _slownik_pol(dane: Any, pole: str, znane: set[str]) -> dict[str, Any]:
    if not isinstance(dane, dict) or set(dane) - znane:
        nieznane = ", ".join(sorted(set(dane) - znane)) if isinstance(dane, dict) else ""
        raise _blad(pole, "musi być obiektem ze znanymi polami" + (f" (nieznane: {nieznane})" if nieznane else ""))
    return dane


def _sales_platform(wpis: Any, numer: int) -> Platforma:
    pole = f"sales.platforms[{numer}]"
    dane = _slownik_pol(wpis, pole, SALES_PLATFORM_FIELDS)
    identyfikator = dane.get("id")
    if not isinstance(identyfikator, str) or not SALES_PLATFORM_ID.match(identyfikator) or identyfikator == "inne":
        raise _blad(pole + ".id", "musi być identyfikatorem małymi literami, cyframi i myślnikami (innym niż „inne”)")
    nazwa = _tekst(dane, "name", identyfikator)
    hosty = _lista_tekstow(dane, "hosts", (), pole + ".hosts")
    slowa = tuple(s.lower() for s in _lista_tekstow(dane, "words", (), pole + ".words"))
    znaczniki = dane.get("markers", {})
    if not isinstance(znaczniki, dict) or not all(isinstance(k, str) and k.strip() and isinstance(v, str) and v.strip() for k, v in znaczniki.items()):
        raise _blad(pole + ".markers", "musi być obiektem, w którym kluczowi metadanych Stripe odpowiada wartość albo „*”")
    return Platforma(identyfikator, nazwa, hosty, tuple((k.strip(), v.strip()) for k, v in znaczniki.items()), slowa)


def _sales(dane: Any) -> SalesSettings:
    if dane is None:
        return SalesSettings()
    dane = _slownik_pol(dane, "sales", SALES_FIELDS)
    domyslne = SalesSettings()
    if not isinstance(dane.get("enabled", True), bool):
        raise _blad("sales.enabled", "musi być wartością true albo false")
    serwer = _tekst(dane, "server", domyslne.server)
    if not NAZWA_SERWERA.match(serwer):
        raise _blad("sales.server", "musi być nazwą małymi literami, cyframi i myślnikami")
    stripe_dane = _slownik_pol(dane.get("stripe", {}), "sales.stripe", SALES_STRIPE_FIELDS)
    if not isinstance(stripe_dane.get("allow_full_key", True), bool):
        raise _blad("sales.stripe.allow_full_key", "musi być wartością true albo false")
    stripe = SalesStripeSettings(
        key_file=_sciezka(stripe_dane, "key_file", domyslne.stripe.key_file), api_version=_tekst(stripe_dane, "api_version", domyslne.stripe.api_version),
        allow_full_key=stripe_dane.get("allow_full_key", True),
    )
    ekancelaria: SalesEkancelariaSettings | None = SalesEkancelariaSettings()
    if "ekancelaria" in dane:
        if dane["ekancelaria"] is None:
            ekancelaria = None
        else:
            e = _slownik_pol(dane["ekancelaria"], "sales.ekancelaria", SALES_EKANCELARIA_FIELDS)
            if not isinstance(e.get("enabled", True), bool):
                raise _blad("sales.ekancelaria.enabled", "musi być wartością true albo false")
            e_serwer = _tekst(e, "server", "danaco-server")
            if not NAZWA_SERWERA.match(e_serwer):
                raise _blad("sales.ekancelaria.server", "musi być nazwą małymi literami, cyframi i myślnikami")
            adres = _adres_url("sales.ekancelaria.url", e.get("url", EKANCELARIA_URL_DEFAULT))
            ekancelaria = SalesEkancelariaSettings(url=adres, secret_file=_sciezka(e, "secret_file", EKANCELARIA_SECRET_DEFAULT), server=e_serwer, enabled=e.get("enabled", True))
    platformy = domyslne.platforms
    if "platforms" in dane:
        if not isinstance(dane["platforms"], list) or not dane["platforms"]:
            raise _blad("sales.platforms", "musi być niepustą listą platform")
        platformy = tuple(_sales_platform(w, i) for i, w in enumerate(dane["platforms"]))
        if len({p.id for p in platformy}) != len(platformy):
            raise _blad("sales.platforms", "ma powtórzony identyfikator platformy")
    return SalesSettings(
        enabled=dane.get("enabled", True), server=serwer, stripe=stripe, history_days=int(_liczba(dane, "history_days", domyslne.history_days, 65, 370)),
        ttl_s=int(_liczba(dane, "ttl_s", domyslne.ttl_s, 30, 3600)), ekancelaria=ekancelaria, platforms=platformy,
    )


def _mowa(dane: Any) -> Mowa:
    if dane is None:
        return Mowa()
    if not isinstance(dane, dict) or set(dane) - MOWA_POLA:
        raise _blad("asystent.mowa", "musi być obiektem ze znanymi polami")
    domyslna = Mowa()
    if not isinstance(dane.get("wlaczona", True), bool):
        raise _blad("asystent.mowa.wlaczona", "musi być wartością true albo false")
    uzytkownik = _tekst(dane, "uzytkownik", domyslna.uzytkownik)
    if not WZOR_UZYTKOWNIKA.match(uzytkownik) or uzytkownik == "root":
        raise _blad("asystent.mowa.uzytkownik", "musi być nazwą konta bez uprawnień administratora (nie root)")
    glos_domyslny = dane.get("glos_domyslny", domyslna.glos_domyslny)
    if not isinstance(glos_domyslny, str) or len(glos_domyslny) > 80:
        raise _blad("asystent.mowa.glos_domyslny", "musi być tekstem (identyfikatorem głosu) albo pustym tekstem")
    ffmpeg_serwer = dane.get("ffmpeg_serwer", domyslna.ffmpeg_serwer)
    if not isinstance(ffmpeg_serwer, str) or (ffmpeg_serwer and not NAZWA_SERWERA.match(ffmpeg_serwer)):
        raise _blad("asystent.mowa.ffmpeg_serwer", "musi być nazwą serwera z listy sąsiadów albo pustym tekstem (ffmpeg lokalnie)")
    mowa_serwer = dane.get("mowa_serwer", domyslna.mowa_serwer)
    if not isinstance(mowa_serwer, str) or (mowa_serwer and not NAZWA_SERWERA.match(mowa_serwer)):
        raise _blad("asystent.mowa.mowa_serwer", "musi być nazwą serwera z listy sąsiadów albo pustym tekstem (mowa lokalna na tym serwerze)")
    return Mowa(
        wlaczona=dane.get("wlaczona", domyslna.wlaczona),
        uzytkownik=uzytkownik,
        ukryte=_sciezki(dane, "ukryte", domyslna.ukryte, "asystent.mowa"),
        google_klucz=_sciezka(dane, "google_klucz", domyslna.google_klucz),
        glos_domyslny=glos_domyslny,
        ffmpeg=_tekst(dane, "ffmpeg", domyslna.ffmpeg),
        ffmpeg_serwer=ffmpeg_serwer,
        mowa_serwer=mowa_serwer,
        python_rozpoznawania=_sciezka(dane, "python_rozpoznawania", domyslna.python_rozpoznawania),
        model_rozpoznawania=_sciezka(dane, "model_rozpoznawania", domyslna.model_rozpoznawania),
        piper=_sciezka(dane, "piper", domyslna.piper),
        glos=_sciezka(dane, "glos", domyslna.glos),
        limit_czasu_s=int(_liczba(dane, "limit_czasu_s", domyslna.limit_czasu_s, 10, 600)),
    )


def _asystent(dane: Any) -> Asystent:
    if dane is None:
        return Asystent()
    if not isinstance(dane, dict) or set(dane) - ASYSTENT_POLA:
        nieznane = ", ".join(sorted(set(dane) - ASYSTENT_POLA)) if isinstance(dane, dict) else ""
        raise _blad("asystent", "musi być obiektem ze znanymi polami" + (f" (nieznane: {nieznane})" if nieznane else ""))
    domyslny = Asystent()
    if not isinstance(dane.get("wlaczony", False), bool):
        raise _blad("asystent.wlaczony", "musi być wartością true albo false")
    uzytkownik = _tekst_lub_nic(dane, "uzytkownik", None) or ""
    if uzytkownik and not WZOR_UZYTKOWNIKA.match(uzytkownik):
        raise _blad("asystent.uzytkownik", "musi być nazwą konta, na którym działa asystent")
    if dane.get("wlaczony", False) and not uzytkownik:
        raise _blad("asystent.uzytkownik", "musi wskazać konto włączonego asystenta (ustawia je ekran Dostępy)")
    miejsce = _tekst(dane, "miejsce", domyslny.miejsce)
    if not WZOR_MIEJSCA_CODE_CLI.match(miejsce):
        raise _blad("asystent.miejsce", "musi być nazwą miejsca Code CLI w postaci projekt/miejsce")
    program = _lista_tekstow(dane, "program", domyslny.program)
    return Asystent(
        wlaczony=dane.get("wlaczony", domyslny.wlaczony),
        uzytkownik=uzytkownik,
        code_cli=_sciezka(dane, "code_cli", domyslny.code_cli),
        miejsce=miejsce,
        tokeny=_sciezka(dane, "tokeny", domyslny.tokeny),
        katalog_roboczy=_sciezka(dane, "katalog_roboczy", domyslny.katalog_roboczy),
        program=program,
        mowa=_mowa(dane.get("mowa")),
    )


def _publikacja(dane: Any) -> Publikacja:
    if dane is None:
        return Publikacja()
    if not isinstance(dane, dict) or set(dane) - PUBLIKACJA_POLA:
        raise _blad("danaco_config.publikacja", "musi być obiektem ze znanymi polami")
    domyslna = Publikacja()
    if not isinstance(dane.get("wlaczona", False), bool):
        raise _blad("danaco_config.publikacja.wlaczona", "musi być wartością true albo false")
    for pole in ("zdalne", "galaz"):
        if not WZOR_NAZWY_GIT.match(_tekst(dane, pole, getattr(domyslna, pole))):
            raise _blad(f"danaco_config.publikacja.{pole}", "musi być nazwą zdalnego repozytorium albo gałęzi git")
    return Publikacja(
        wlaczona=dane.get("wlaczona", False), zdalne=_tekst(dane, "zdalne", domyslna.zdalne), galaz=_tekst(dane, "galaz", domyslna.galaz),
        gh_config_dir=_sciezka_lub_nic(dane, "gh_config_dir", None), klucz_ssh=_sciezka_lub_nic(dane, "klucz_ssh", None),
    )


def _danaco_config(dane: Any) -> DanacoConfig:
    if dane is None:
        return DanacoConfig()
    if not isinstance(dane, dict) or set(dane) - DANACO_CONFIG_POLA:
        nieznane = ", ".join(sorted(set(dane) - DANACO_CONFIG_POLA)) if isinstance(dane, dict) else ""
        raise _blad("danaco_config", "musi być obiektem ze znanymi polami" + (f" (nieznane: {nieznane})" if nieznane else ""))
    domyslne = DanacoConfig()
    if not isinstance(dane.get("przechwytywanie", True), bool):
        raise _blad("danaco_config.przechwytywanie", "musi być wartością true albo false")
    poziom = _tekst(dane, "poziom_alarmow", domyslne.poziom_alarmow)
    if poziom not in POZIOMY_ALARMOW_CONFIG:
        raise _blad("danaco_config.poziom_alarmow", f"musi być jedną z wartości: {', '.join(POZIOMY_ALARMOW_CONFIG)}")
    katalogi = _lista_tekstow(dane, "katalogi_kodu", tuple(str(k) for k in domyslne.katalogi_kodu), "danaco_config.katalogi_kodu")
    if not all(k.startswith("/") for k in katalogi):
        raise _blad("danaco_config.katalogi_kodu", "musi być listą ścieżek bezwzględnych")
    return DanacoConfig(
        korzen=_sciezka(dane, "korzen", domyslne.korzen),
        magazyn=_sciezka(dane, "magazyn", domyslne.magazyn),
        program=_sciezka(dane, "program", domyslne.program),
        katalogi_kodu=tuple(Path(k) for k in katalogi),
        przechwytywanie=dane.get("przechwytywanie", True),
        co_ile_skanu_kodu_s=int(_liczba(dane, "co_ile_skanu_kodu_s", domyslne.co_ile_skanu_kodu_s, 600, 7 * 86400)),
        retencja_dni=int(_liczba(dane, "retencja_dni", domyslne.retencja_dni, 1, 365)),
        poziom_alarmow=poziom,
        znaczniki_prob=_lista_tekstow(dane, "znaczniki_prob", domyslne.znaczniki_prob, "danaco_config.znaczniki_prob"),
        publikacja=_publikacja(dane.get("publikacja")),
    )


def _wartosc_logiczna(dane: dict[str, Any], pole: str, domyslna: bool, sciezka: str) -> bool:
    wartosc = dane.get(pole, domyslna)
    if not isinstance(wartosc, bool):
        raise _blad(f"{sciezka}.{pole}", "musi być wartością true albo false")
    return wartosc


def _obiekt_z_polami(dane: Any, sciezka: str, pola: set[str]) -> dict[str, Any]:
    if dane is None:
        return {}
    if not isinstance(dane, dict):
        raise _blad(sciezka, "musi być obiektem")
    nieznane = set(dane) - pola
    if nieznane:
        raise _blad(sciezka, f"zawiera nieznane pola: {', '.join(sorted(nieznane))}")
    return dane


def _opcje_przygotowawcy(identyfikator: str, dane: dict[str, Any]) -> dict[str, Any]:
    sciezka = f"repair_queue.preparers.{identyfikator}"
    opcje = {pole: wartosc for pole, wartosc in dane.items() if pole != "enabled"}
    nieznane = set(opcje) - set(OPCJE_PRZYGOTOWAWCOW_KOLEJKI.get(identyfikator, ()))
    if nieznane:
        raise _blad(sciezka, f"zawiera nieznane pola: {', '.join(sorted(nieznane))}")
    for pole in ("include_units", "exclude_units"):
        if pole in opcje:
            opcje[pole] = list(_lista_tekstow(opcje, pole, (), f"{sciezka}.{pole}"))
    if "transient_only" in opcje:
        opcje["transient_only"] = _wartosc_logiczna(opcje, "transient_only", True, sciezka)
    if "trash_empty_min_gib" in opcje:
        opcje["trash_empty_min_gib"] = _liczba(opcje, "trash_empty_min_gib", 10, 0, 100000)
    if "check_to_unit" in opcje:
        mapa = opcje["check_to_unit"]
        if not isinstance(mapa, dict) or not all(isinstance(k, str) and k.strip() and isinstance(v, str) and v.strip() for k, v in mapa.items()):
            raise _blad(f"{sciezka}.check_to_unit", "musi być obiektem, w którym nazwie kontroli odpowiada nazwa jednostki")
        opcje["check_to_unit"] = {k.strip(): v.strip() for k, v in mapa.items()}
    return opcje


def _repair_queue(dane: Any) -> KolejkaNaprawUstawienia:
    """Sekcja `repair_queue`: wartości domyślne w kodzie, nieznane pola i niepoprawne wartości kończą się błędem ustawień. Brak pola „wykonuj automatycznie” jest zamierzony."""
    pole = "repair_queue"
    if dane is None:
        return KolejkaNaprawUstawienia()
    dane = _obiekt_z_polami(dane, pole, {
        "enabled", "check_interval_s", "expire_after_s", "reprepare_after_failure_s", "history_days", "history_limit", "condition_min_age_s",
        "notify", "verify_defaults", "preparers",
    })
    domyslne = KolejkaNaprawUstawienia()
    powiadomienia = _obiekt_z_polami(dane.get("notify"), f"{pole}.notify", {"push", "email", "digest_s", "reminder_s", "on_failed", "on_verified"})
    domyslne_powiadomien = PowiadomieniaKolejkiNapraw()
    okno = _obiekt_z_polami(dane.get("verify_defaults"), f"{pole}.verify_defaults", {"settle_s", "deadline_s"})
    domyslne_okno = OknoWeryfikacjiNapraw()
    settle, deadline = int(_liczba(okno, "settle_s", domyslne_okno.settle_s, 0, 3600)), int(_liczba(okno, "deadline_s", domyslne_okno.deadline_s, 1, 86400))
    if deadline < settle:
        raise _blad(f"{pole}.verify_defaults.deadline_s", "nie może być krótszy niż settle_s")
    przygotowawcy_dane = dane.get("preparers")
    if przygotowawcy_dane is not None and not isinstance(przygotowawcy_dane, dict):
        raise _blad(f"{pole}.preparers", "musi być obiektem")
    przygotowawcy: dict[str, PrzygotowawcaKolejkiNapraw] = {}
    for identyfikator, wpis in (przygotowawcy_dane or {}).items():
        if identyfikator not in PRZYGOTOWAWCY_KOLEJKI:
            raise _blad(f"{pole}.preparers", f"zawiera nieznanego przygotowawcę: {identyfikator}")
        if not isinstance(wpis, dict):
            raise _blad(f"{pole}.preparers.{identyfikator}", "musi być obiektem")
        przygotowawcy[identyfikator] = PrzygotowawcaKolejkiNapraw(
            enabled=_wartosc_logiczna(wpis, "enabled", PRZYGOTOWAWCY_KOLEJKI[identyfikator], f"{pole}.preparers.{identyfikator}"),
            opcje=_opcje_przygotowawcy(identyfikator, wpis),
        )
    return KolejkaNaprawUstawienia(
        enabled=_wartosc_logiczna(dane, "enabled", domyslne.enabled, pole),
        check_interval_s=int(_liczba(dane, "check_interval_s", domyslne.check_interval_s, 5, 3600)),
        expire_after_s=int(_liczba(dane, "expire_after_s", domyslne.expire_after_s, 600, 30 * 86400)),
        reprepare_after_failure_s=int(_liczba(dane, "reprepare_after_failure_s", domyslne.reprepare_after_failure_s, 0, 30 * 86400)),
        history_days=int(_liczba(dane, "history_days", domyslne.history_days, 1, 365)),
        history_limit=int(_liczba(dane, "history_limit", domyslne.history_limit, 50, 5000)),
        condition_min_age_s=int(_liczba(dane, "condition_min_age_s", domyslne.condition_min_age_s, 0, 86400)),
        notify=PowiadomieniaKolejkiNapraw(
            push=_wartosc_logiczna(powiadomienia, "push", domyslne_powiadomien.push, f"{pole}.notify"),
            email=_wartosc_logiczna(powiadomienia, "email", domyslne_powiadomien.email, f"{pole}.notify"),
            digest_s=int(_liczba(powiadomienia, "digest_s", domyslne_powiadomien.digest_s, 0, 3600)),
            reminder_s=int(_liczba(powiadomienia, "reminder_s", domyslne_powiadomien.reminder_s, 3600, 30 * 86400)),
            on_failed=_wartosc_logiczna(powiadomienia, "on_failed", domyslne_powiadomien.on_failed, f"{pole}.notify"),
            on_verified=_wartosc_logiczna(powiadomienia, "on_verified", domyslne_powiadomien.on_verified, f"{pole}.notify"),
        ),
        verify_defaults=OknoWeryfikacjiNapraw(settle_s=settle, deadline_s=deadline),
        preparers=przygotowawcy,
    )


def z_slownika(dane: Any) -> Ustawienia:
    if not isinstance(dane, dict):
        raise BladUstawien("Ustawienia: plik musi zawierać obiekt JSON.")
    nieznane = set(dane) - POLA_NAJWYZSZEGO_POZIOMU
    if nieznane:
        raise BladUstawien(f"Ustawienia: nieznane pola: {', '.join(sorted(nieznane))}.")
    serwer = _tekst(dane, "serwer", socket.gethostname().split(".")[0])
    if not NAZWA_SERWERA.match(serwer):
        raise _blad("serwer", "musi być nazwą małymi literami, cyframi i myślnikami")
    serwer_akcji = _tekst(dane, "serwer_akcji", serwer)
    if not NAZWA_SERWERA.match(serwer_akcji):
        raise _blad("serwer_akcji", "musi być nazwą małymi literami, cyframi i myślnikami")
    port = int(_liczba(dane, "port", 9180, 1, 65535))
    nasluch = _lista_tekstow(dane, "nasluch", ("127.0.0.1",))
    adresy_strony = _lista_tekstow(dane, "adresy_strony", (f"http://127.0.0.1:{port}",))
    wyjscie = _sciezka(dane, "wyjscie")
    if dane.get("port_caddy") is not None:
        # Wycofane 07.10.2026: nasłuch dla Caddy na porcie TCP przyjmował X-Forwarded-For od każdego procesu lokalnego.
        raise _blad("port_caddy", "jest wycofany; połączenie z Caddy ustawia się polem gniazdo_caddy")
    adres_publiczny = _tekst_lub_nic(dane, "adres_publiczny", None)
    if adres_publiczny is not None:
        adres_publiczny = _adres_url("adres_publiczny", adres_publiczny)
        if not adres_publiczny.startswith("https://"):
            raise _blad("adres_publiczny", "musi zaczynać się od https://")
    email = _tekst_lub_nic(dane, "email_wlasciciela", None)
    if email is not None and not EMAIL.match(email):
        raise _blad("email_wlasciciela", "musi być adresem e-mail")
    sasiedzi = _sasiedzi(dane.get("sasiedzi"))
    asystent = _asystent(dane.get("asystent"))
    konto_dodawania = _tekst_lub_nic(dane, "konto_dodawania_serwerow", None)
    if konto_dodawania is not None and not WZOR_UZYTKOWNIKA.match(konto_dodawania):
        raise _blad("konto_dodawania_serwerow", "musi być nazwą konta albo null")
    for pole, serwer_mowy in (("ffmpeg_serwer", asystent.mowa.ffmpeg_serwer), ("mowa_serwer", asystent.mowa.mowa_serwer)):
        if serwer_mowy and not any(s.serwer == serwer_mowy and s.ssh and not s.wylaczony for s in sasiedzi):
            raise _blad(f"asystent.mowa.{pole}", f"wskazuje serwer „{serwer_mowy}”, którego nie ma na liście sąsiadów z kluczem ssh albo jest wyłączony")
    return Ustawienia(
        gniazdo_caddy=_sciezka_lub_nic(dane, "gniazdo_caddy", None),
        grupa_caddy=_tekst(dane, "grupa_caddy", "caddy"),
        adres_publiczny=adres_publiczny,
        email_wlasciciela=email,
        poczta=_poczta(dane.get("poczta")),
        zarzadzanie_poczta=_zarzadzanie_poczta(dane.get("zarzadzanie_poczta")),
        profil=_sciezka(dane, "profil", KATALOG_SEKRETOW / "wlasciciel.json"),
        strony=_strony(dane.get("strony")),
        serwer=serwer,
        wyjscie=wyjscie,
        logi=_sciezka_lub_nic(dane, "katalog_logow", None),
        port=port,
        nasluch=tuple(_adres_ip("nasluch", a) for a in nasluch),
        serwer_akcji=serwer_akcji,
        adresy_strony=tuple(_adres_url("adresy_strony", a) for a in adresy_strony),
        sasiedzi=sasiedzi,
        haslo_modul=_sciezka_lub_nic(dane, "haslo_modul", None),
        srodowiska_kod=_sciezka_lub_nic(dane, "srodowiska_kod", None),
        kosz=_sciezka(dane, "kosz", KOSZ_DOMYSLNY),
        rm_kosz=_sciezka_lub_nic(dane, "rm_kosz", None),
        sesje=_katalog_sesji(_sciezka(dane, "sesje", SESJE_DOMYSLNE)),
        konfiguracje_claude=_wzorce_sciezek(dane, "konfiguracje_claude", KONFIGURACJE_CLAUDE_DOMYSLNE),
        siec=_siec(dane.get("siec")),
        uslugi_restart=_lista_tekstow(dane, "uslugi_restart", USLUGI_RESTART_DOMYSLNE),
        zapomniane=_zapomniane(dane.get("zapomniane")),
        progi=_progi(dane.get("progi")),
        co_ile_s=_co_ile(dane.get("co_ile_s")),
        klucz_serwerow=_sciezka(dane, "klucz_serwerow", KATALOG_SEKRETOW / "servers-key"),
        katalog_stanu=_sciezka(dane, "katalog_stanu", Path("/run/danaco-diagnostic")),
        odwiedziny=_odwiedziny(dane.get("odwiedziny")),
        asystent=asystent,
        danaco_config=_danaco_config(dane.get("danaco_config")),
        konfiguracja_git=_konfiguracja_git(dane.get("konfiguracja_git")),
        konto_dodawania_serwerow=konto_dodawania,
        printer=_printer(dane.get("printer"), wyjscie / "data"),
        platforms=_platforms(dane.get("platforms")),
        git_repositories=_git_repositories(dane.get("git_repositories")),
        edytor_plikow=_edytor_plikow(dane.get("edytor_plikow")),
        pliki_wspolne=_pliki_wspolne(dane.get("pliki_wspolne")),
        repair_queue=_repair_queue(dane.get("repair_queue")),
        sales=_sales(dane.get("sales")),
        cloud=_cloud(dane.get("cloud")),
    )


def wczytaj(sciezka: Path | str = SCIEZKA_USTAWIEN) -> Ustawienia:
    try:
        tekst = Path(sciezka).read_text(encoding="utf-8")
    except OSError as blad:
        raise BladUstawien(f"Ustawienia: nie można odczytać pliku {sciezka} ({blad.strerror}).") from blad
    except UnicodeDecodeError as blad:
        raise BladUstawien(f"Ustawienia: plik {sciezka} nie jest tekstem UTF-8 (bajt {blad.start}).") from blad
    try:
        dane = json.loads(tekst)
    except json.JSONDecodeError as blad:
        raise BladUstawien(f"Ustawienia: plik {sciezka} nie jest poprawnym JSON (wiersz {blad.lineno}: {blad.msg}).") from blad
    return z_slownika(dane)
