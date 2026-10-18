"""Wartości domyślne ustawień, zbiory znanych pól każdej sekcji (kontrakt pliku `ustawienia.json`) i katalogi serwera.

Katalogi zależne od maszyny (katalog główny serwera, katalog sekretów) liczą funkcje `domyslny_katalog_serwera()` i
`domyslny_katalog_sekretow()` w chwili wczytywania ustawień; stałe `KATALOG_SERWERA`, `KATALOG_SEKRETOW` i pochodne zostają dla
dawnych importów (ta sama wartość policzona raz przy imporcie).
"""

import re
import socket
from pathlib import Path

NAZWA_SERWERA = re.compile(r"^[a-z][a-z0-9-]{1,40}$")
NAZWA_INTERFEJSU = re.compile(r"^[A-Za-z0-9_.:-]{1,15}$")
EMAIL = re.compile(r"^[^@\s]{1,64}@[A-Za-z0-9.-]{1,190}\.[A-Za-z]{2,}$")
WZOR_NAZWY_GIT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,99}$")
WZOR_UZYTKOWNIKA = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")
WZOR_MIEJSCA_CODE_CLI = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}/[a-z0-9][a-z0-9-]{0,62}$")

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


def domyslny_katalog_serwera() -> Path:
    """Serwery Danaco mają katalog główny nazwany jak serwer (/danaco-nexus, /danaco-server); pliki startowe podają kosz i sesje
    jawnie, a wartości liczone z tego katalogu obowiązują tylko przy ich braku."""
    return Path("/") / socket.gethostname().split(".")[0]


# Ustawienia, klucze i profil właściciela leżą w katalogu sekretów serwera (/etc/danaco/secrets/danaco-diagnostic, prawdziwy
# katalog, bez dowiązań); serwer bez katalogu sekretów Danaco (dodany ze strony) trzyma je w /etc/danaco/danaco-diagnostic.
# Katalog zakłada instalator, więc usługa i instalator wybierają to samo miejsce.
KATALOG_SEKRETOW_SERWERA = Path("/etc/danaco/secrets/danaco-diagnostic")
KATALOG_SEKRETOW_DAWNY = Path("/etc/danaco/danaco-diagnostic")


def domyslny_katalog_sekretow() -> Path:
    return KATALOG_SEKRETOW_SERWERA if KATALOG_SEKRETOW_SERWERA.is_dir() else KATALOG_SEKRETOW_DAWNY


# Plik żywych ustawień: `ustawienia.json` (tworzy go instalator), a zapasowo `settings.json` z wcześniejszych instalacji — obie nazwy
# są czytane w obu katalogach sekretów, dopóki stan plików na serwerach nie zostanie potwierdzony (decyzja D-11). Tę samą regułę
# ma funkcja powłoki `plik_ustawien` instalatora i `WYBOR_USTAWIEN` narzędzia wydań.
NAZWY_PLIKU_USTAWIEN = ("ustawienia.json", "settings.json")


def sciezka_ustawien(katalog: Path | None = None) -> Path:
    """Pierwszy istniejący plik ustawień (nazwy z `NAZWY_PLIKU_USTAWIEN`) w katalogu `katalog`, a bez niego — w katalogu sekretów
    serwera, potem w dawnym; gdy żaden nie istnieje: `ustawienia.json` w katalogu `katalog` albo w bieżącym katalogu sekretów."""
    katalogi = (katalog,) if katalog is not None else (KATALOG_SEKRETOW_SERWERA, KATALOG_SEKRETOW_DAWNY)
    for kandydat in katalogi:
        for nazwa in NAZWY_PLIKU_USTAWIEN:
            if (kandydat / nazwa).is_file():
                return kandydat / nazwa
    return (katalog if katalog is not None else domyslny_katalog_sekretow()) / NAZWY_PLIKU_USTAWIEN[0]


def konfiguracje_claude_domyslne(katalog_serwera: Path) -> tuple[str, ...]:
    """Katalogi konfiguracji Claude Code (z podkatalogiem `projects`) poza domami kont: profile Code CLI aplikacji w katalogach
    danych projektów, także ich podprofile kont. Wzorce glob, sprawdzane przy każdym odczycie listy sesji."""
    return tuple(
        str(katalog_serwera / "danaco-projects" / uklad / "claude-profil" / podprofil)
        for uklad in ("*/environments/*/*/data", "*/*/*/*/dane") for podprofil in ("", "konta/*")
    )


KATALOG_SERWERA = domyslny_katalog_serwera()
KATALOG_SEKRETOW = domyslny_katalog_sekretow()
SCIEZKA_USTAWIEN = sciezka_ustawien()
KOSZ_DOMYSLNY = KATALOG_SERWERA / "danaco-trash"
SESJE_DOMYSLNE = KATALOG_SERWERA / "danaco-users" / "sessions"
KONFIGURACJE_CLAUDE_DOMYSLNE = konfiguracje_claude_domyslne(KATALOG_SERWERA)
CO_ILE_DOMYSLNE = {"probka": 10, "strona": 60, "sasiedzi": 15, "kosz": 900}
WZORCE_ZAPOMNIANYCH_DOMYSLNE = (
    "node", "vite", "next-server", "npm", "pnpm", r"python3? -m http\.server", "uvicorn",
    r"chrome.*--headless", "chromium", "playwright", "pytest", "sleep",
)
USLUGI_RESTART_DOMYSLNE = ("danaco-*.service",)
NAZWY_PEEROW_DOMYSLNE = {"10.77.0.1": "danaco-server", "10.77.0.2": "danaco-nexus", "10.77.0.10": "komputer"}
AUTOR_GIT_NAZWA_DOMYSLNA = "Danaco Admin"
# Autor zatwierdzeń w repozytorium konfiguracji: adres właściciela z ustawień (`email_wlasciciela`), a bez niego adres bez skrzynki.
AUTOR_GIT_EMAIL_DOMYSLNY = "noreply@danaco-group.pl"
KONFIGURACJA_GIT_POLA = {"katalog", "autor_nazwa", "autor_email"}
SIEC_POLA = {"publiczny", "vrack", "wireguard", "monitoring_json", "nazwy_peerow"}
ZAPOMNIANE_POLA = {"wiek_min_h", "cpu_maks_proc", "wzorce"}
SASIAD_POLA = {"serwer", "adresy", "ssh", "ssh_konto", "ssh_konfiguracja", "wylaczony"}
POCZTA_POLA = {"serwer", "port", "nadawca", "plik_hasla"}
ZARZADZANIE_POCZTA_POLA = {"serwer", "adres_api", "uzytkownik", "plik_hasla", "plik_tokenu_cloudflare"}
POLA_NAJWYZSZEGO_POZIOMU = {
    "serwer", "wyjscie", "katalog_logow", "port", "nasluch", "serwer_akcji", "adresy_strony", "sasiedzi", "haslo_modul",
    "srodowiska_kod", "kosz", "sesje", "siec", "uslugi_restart", "zapomniane", "progi",
    "co_ile_s", "klucz_serwerow", "katalog_stanu", "port_caddy", "adres_publiczny", "email_wlasciciela", "poczta", "profil",
    "rm_kosz", "gniazdo_caddy", "grupa_caddy", "strony", "odwiedziny", "zarzadzanie_poczta", "asystent",
    "konfiguracje_claude", "danaco_config", "konfiguracja_git", "konto_dodawania_serwerow",
}
# Pola wycofane: przyjmowane w pliku bez znaczenia (żywe ustawienia sprzed zmiany nie blokują startu usługi), a instalator usuwa je
# przy wdrożeniu (`scalanie.py`). Reguły kosza program czyta z nakładki rm; listy ochrony usług, kontenerów i zadań nie istnieją —
# nic nie jest chronione przed zakończeniem, zatrzymaniem ani wyłączeniem, a obiekty krytyczne rozpoznaje `krytyczne.py`.
POLA_WYCOFANE = (
    "kosz_zakres", "kosz_wyjatki", "uslugi_chronione", "uslugi_bez_zatrzymania", "uslugi_bez_uruchomienia", "kontenery_chronione",
    "zadania_chronione",
)
# Pola sekcji `asystent` wycofane: program, model, wysiłek, limity i MCP podaje miejsce Code CLI (`danaco-code-cli command danaco-official/asystent`).
POLA_WYCOFANE_ASYSTENTA = ("claude", "mcp_programy", "model", "wysilek", "limit_czasu_s", "maks_krokow")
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
NADPISANIE_CELU_POLA = {"host", "kody", "przekierowanie", "tresc", "grupa", "poziom_maks", "nazwa"}
CEL_DODATKOWY_POLA = {"typ", "nazwa", "adres", "host", "port", "protokol", "kody", "przekierowanie", "tresc", "grupa"}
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
