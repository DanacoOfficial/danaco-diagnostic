# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Opis usług, procesów i kontenerów prostym językiem: do czego służą, którego projektu dotyczą i jak ważne są.

Ważność ma cztery stopnie: „system” (nie ruszać), „projekt” (działa dla klientów), „narzędzie” (można zatrzymać)
i „pozostalosc” (można zakończyć). Źródła, od najpewniejszego: słownik znanych usług systemowych, wzorce nazw usług
Danaco, katalog z jednostki systemd (WorkingDirectory albo ścieżka programu w ExecStart), projekt compose kontenera.
"""

import re
from dataclasses import dataclass
from fnmatch import fnmatchcase

WAZNOSC_SYSTEM = "system"
WAZNOSC_PROJEKT = "projekt"
WAZNOSC_NARZEDZIE = "narzedzie"
WAZNOSC_POZOSTALOSC = "pozostalosc"
WAZNOSCI = {
    WAZNOSC_SYSTEM: "System — nie ruszać",
    WAZNOSC_PROJEKT: "Projekt — działa dla klientów",
    WAZNOSC_NARZEDZIE: "Narzędzie — można zatrzymać",
    WAZNOSC_POZOSTALOSC: "Pozostałość — można zakończyć",
}
PROJEKTY = {
    "system": "System",
    "infrastruktura": "Infrastruktura Danaco",
    "nexus-1.0": "Nexus 1.0",
    "nexus-2.0": "Nexus 2.0",
    "danaco-lex": "danaco-lex",
    "e-kancelaria": "e-kancelaria",
    "danaco-group": "danaco-group",
    "poczta": "Poczta",
    "diagnostyka": "Diagnostyka",
    "claude": "Claude Code",
}
MAKS_DLUGOSC_OPISU = 160
PREFIKSY_OPISU_SYSTEMD = re.compile(r"^(Danaco Nexus 2\.0|Danaco Nexus Home|Danaco Nexus|Nexus One|Danaco)\s*[—:-]\s*", re.IGNORECASE)
# Katalog główny serwera nazywa się jak serwer (/danaco-nexus, /danaco-server, także serwery dodane ze strony); „/danaco” to dawny alias.
WZOR_KATALOGU_PROJEKTU = re.compile(r"/danaco(?:-[a-z0-9]+)?/danaco-projects/([A-Za-z0-9._-]+)(?:/|$)")
WZOR_KATALOGU_USLUGI = re.compile(r"/danaco(?:-[a-z0-9]+)?/danaco-services/([A-Za-z0-9._-]+)(?:/|$)")


@dataclass(frozen=True, slots=True)
class Opis:
    projekt: str | None
    waznosc: str | None
    tekst: str | None


S, P, N = WAZNOSC_SYSTEM, WAZNOSC_PROJEKT, WAZNOSC_NARZEDZIE

# (wzorzec nazwy jednostki, projekt, ważność, opis). Pierwsze pasujące wygrywa, więc wzorce szczegółowe są przed ogólnymi.
USLUGI_SYSTEMOWE: tuple[tuple[str, str, str, str], ...] = (
    ("chrony.service", "system", S, "Synchronizacja zegara serwera z wzorcami czasu w internecie (NTP). To nie jest przeglądarka Chrome — nazwa jest tylko podobna."),
    ("cron.service", "system", S, "Uruchamia zadania zaplanowane w crontabie o ustalonych porach."),
    ("ssh.service", "system", S, "Zdalne logowanie na serwer (SSH). Bez niej nie da się wejść na serwer."),
    ("sshd.service", "system", S, "Zdalne logowanie na serwer (SSH). Bez niej nie da się wejść na serwer."),
    ("ssh@*.service", "system", S, "Jedno połączenie SSH obsługiwane przez system."),
    ("sshd-keygen.service", "system", S, "Tworzy klucze serwera SSH przy pierwszym uruchomieniu."),
    ("containerd.service", "system", S, "Program uruchamiający kontenery; korzysta z niego Docker."),
    ("docker.service", "system", S, "Docker: uruchamia kontenery z aplikacjami."),
    ("clamav-daemon.service", "system", S, "Skaner antywirusowy ClamAV: sprawdza pliki i pocztę."),
    ("clamav-freshclam.service", "system", S, "Pobiera aktualne bazy wirusów dla ClamAV."),
    ("clamav-milter.service", "system", S, "Podłącza ClamAV do serwera poczty, żeby skanować wiadomości."),
    ("dbus.service", "system", S, "Magistrala, przez którą programy systemu przekazują sobie komunikaty."),
    ("polkit.service", "system", S, "Sprawdza, czy program ma prawo wykonać czynność administracyjną."),
    ("rsyslog.service", "system", S, "Zapisuje komunikaty systemu do plików dziennika."),
    ("systemd-journald.service", "system", S, "Zbiera i przechowuje dzienniki systemu."),
    ("systemd-logind.service", "system", S, "Obsługuje logowania użytkowników i ich sesje."),
    ("systemd-networkd-wait-online.service", "system", S, "Przy starcie czeka, aż sieć będzie gotowa, żeby usługi zależne od sieci nie ruszyły za wcześnie."),
    ("systemd-networkd*.service", "system", S, "Ustawia sieć serwera."),
    ("systemd-resolved.service", "system", S, "Zamienia nazwy domen na adresy (DNS)."),
    ("systemd-udevd.service", "system", S, "Rozpoznaje urządzenia i dyski podłączone do serwera."),
    ("systemd-*.service", "system", S, "Składnik systemd, czyli menedżera usług systemu."),
    ("user@*.service", "system", S, "Menedżer usług jednego konta: uruchamia jego programy działające w tle."),
    ("user-runtime-dir@*.service", "system", S, "Katalog roboczy konta na czas jego sesji."),
    ("getty@*.service", "system", S, "Konsola logowania na ekranie serwera."),
    ("serial-getty@*.service", "system", S, "Konsola logowania na porcie szeregowym serwera."),
    ("smartmontools.service", "system", S, "Pilnuje stanu dysków (SMART) i ostrzega o zbliżającej się awarii."),
    ("mdmonitor.service", "system", S, "Pilnuje macierzy dyskowych RAID."),
    ("multipathd.service", "system", S, "Obsługa wielu ścieżek do jednego dysku."),
    ("udisks2.service", "system", S, "Zarządzanie dyskami i ich montowaniem."),
    ("ModemManager.service", "system", N, "Obsługa modemów mobilnych; na serwerze zwykle niepotrzebna."),
    ("fwupd.service", "system", N, "Aktualizacje oprogramowania sprzętowego urządzeń."),
    ("epmd.service", "system", S, "Rejestr portów węzłów Erlanga (Erlang Port Mapper Daemon); potrzebują go programy napisane w Erlangu, np. RabbitMQ."),
    ("unattended-upgrades.service", "system", S, "Wariant usługi działający przy zamykaniu serwera: dokańcza trwające aktualizacje przed wyłączeniem. Same aktualizacje uruchamia zegar systemu."),
    ("uuidd.service", "system", S, "Tworzy unikalne identyfikatory dla programów."),
    ("veeam*.service", "system", S, "Agent kopii zapasowych Veeam."),
    ("ufw.service", "system", S, "Zapora sieciowa serwera."),
    ("apparmor.service", "system", S, "Wczytuje profile bezpieczeństwa, które ograniczają programy."),
    ("snapd.apparmor.service", "system", S, "Wczytuje profile bezpieczeństwa pakietów snap."),
    ("snapd*.service", "system", N, "Obsługa pakietów snap."),
    ("sysstat.service", "system", N, "Znacznik resetu statystyk obciążenia przy starcie; same dane zbiera zegar (timer) sysstat."),
    ("cloud-*.service", "system", S, "Pierwsza konfiguracja serwera przy uruchomieniu (cloud-init)."),
    ("zfs-*.service", "system", S, "Obsługa systemu plików ZFS."),
    ("open-iscsi.service", "system", S, "Łączenie z dyskami w sieci (iSCSI)."),
    ("iscsid.service", "system", S, "Łączenie z dyskami w sieci (iSCSI)."),
    ("nvm*.service", "system", S, "Łączenie z dyskami NVMe w sieci."),
    ("netavark-*.service", "system", N, "Sieć kontenerów Podman."),
    ("networkd-dispatcher.service", "system", S, "Uruchamia skrypty przy zmianach w sieci."),
    ("NetworkManager.service", "system", S, "Ustawia sieć serwera."),
    ("networking.service", "system", S, "Ustawia sieć serwera przy starcie."),
    ("netplan-configure.service", "system", S, "Stosuje ustawienia sieci z plików netplan."),
    ("wg-quick@*.service", "system", S, "Tunel WireGuard łączący serwery."),
    ("unbound*.service", "system", S, "Lokalny serwer nazw domen (DNS)."),
    ("fail2ban.service", "system", S, "Blokuje adresy, z których ktoś próbuje odgadnąć hasła."),
    ("caddy.service", "infrastruktura", S, "Serwer HTTPS (Caddy): przyjmuje ruch z internetu i kieruje go do stron i usług."),
    ("console-setup.service", "system", S, "Ustawia czcionkę i układ klawiatury konsoli."),
    ("keyboard-setup.service", "system", S, "Ustawia układ klawiatury konsoli."),
    ("setvtrgb.service", "system", S, "Ustawia kolory konsoli."),
    ("dmesg.service", "system", S, "Zapisuje komunikaty jądra z początku uruchamiania."),
    ("e2scrub_reap.service", "system", S, "Sprząta po sprawdzaniu systemu plików ext4."),
    ("grub-initrd-fallback.service", "system", S, "Wykrywa nieudany rozruch serwera, żeby system mógł wrócić do poprzedniego jądra."),
    ("grub*.service", "system", S, "Zapisuje, że serwer uruchomił się poprawnie."),
    ("finalrd.service", "system", S, "Przygotowuje zamknięcie serwera."),
    ("blk-availability.service", "system", S, "Pilnuje dostępności dysków przy zamykaniu serwera."),
    ("lvm2-monitor.service", "system", S, "Pilnuje woluminów LVM."),
    ("secureboot-db.service", "system", S, "Aktualizuje bazę kluczy bezpiecznego rozruchu."),
    ("ubuntu-fan.service", "system", S, "Sieć nakładkowa Ubuntu Fan."),
    ("ua-reboot-cmds.service", "system", S, "Polecenia Ubuntu Pro po ponownym uruchomieniu."),
    ("ubuntu-advantage.service", "system", S, "Łączy serwer z usługą Ubuntu Pro."),
    ("vgauth.service", "system", N, "Uwierzytelnianie dla maszyn VMware."),
    ("open-vm-tools.service", "system", N, "Narzędzia dla maszyn VMware."),
    ("apport.service", "system", N, "Zbiera raporty o awariach programów."),
)

SKLADNIKI_NEXUSA: tuple[tuple[str, str, str], ...] = (
    ("api", P, "Główna część Nexusa: interfejs WWW i API."),
    ("home", P, "Nexus Home: konta, logowanie i płatności klientów."),
    ("worker", P, "Proces roboczy Nexusa: agent Claude Code i narzędzia."),
    ("postgres", P, "Baza danych PostgreSQL Nexusa."),
    ("qdrant", P, "Baza wiedzy Nexusa (Qdrant)."),
    ("valkey", P, "Pamięć podręczna i kolejka zdarzeń Nexusa (Valkey, zgodny z Redis)."),
    ("languagetool", P, "Sprawdzanie pisowni i gramatyki tekstów w Nexusie."),
    # Nazwy składników chmury: obecna (`cloud`) i dotychczasowa (`chmura`); cron jest przed chmurą, bo nazwa chmury jest jego początkiem.
    ("cloud-cron", N, "Zadania w tle chmury plików (Nextcloud)."),
    ("cloud", P, "Chmura plików Nexusa (Nextcloud)."),
    ("chmura-cron", N, "Zadania w tle chmury plików (Nextcloud)."),
    ("chmura", P, "Chmura plików Nexusa (Nextcloud)."),
    ("kontrola", N, "Cykliczna kontrola poprawności Nexusa."),
    ("raport-marzy", N, "Tygodniowy raport marży planów dla właściciela."),
    ("seo-agregaty", N, "Zestawienia odwiedzin stron na potrzeby pomiaru SEO."),
    ("build-safeguard", N, "Zabezpiecza pracę w toku budowy Nexusa 2.0 (zapisuje ją w repozytorium)."),
)

REGULY_DANACO: tuple[tuple[str, str, str, str | None], ...] = (
    ("danaco-diagnostic*", "diagnostyka", S, "Ta strona diagnostyczna: zbiera stan serwera i wykonuje naprawy."),
    ("danaco-caddy.service", "infrastruktura", S, "Serwer HTTPS (Caddy): przyjmuje ruch z internetu i kieruje go do stron i usług."),
    ("danaco-srodowiska.service", "infrastruktura", S, "Broker maszyn wirtualnych (stref środowisk): uruchamia i pilnuje ich sesji."),
    ("danaco-srodowiska-*", "infrastruktura", N, "Kontrola maszyn wirtualnych i ich obrazów dysków."),
    ("danaco-ekran.service", "infrastruktura", N, "Niewidoczny ekran, na którym działają programy wymagające okna."),
    ("danaco-vrack*", "infrastruktura", S, "Tunel prywatnej sieci łączącej serwery."),
    ("danaco-zapora-docker.service", "infrastruktura", S, "Zapora chroniąca porty kontenerów."),
    # Nazwy jednostek po zmianie nazw (angielskie) stoją obok dotychczasowych (polskich), bo na serwerach działają jedne i drugie.
    ("danaco-vm-broker.service", "infrastruktura", S, "Broker maszyn wirtualnych (stref środowisk): uruchamia i pilnuje ich sesji."),
    ("danaco-vm-check*", "infrastruktura", N, "Kontrola maszyn wirtualnych i ich obrazów dysków."),
    ("danaco-mail-server.service", "poczta", P, "Serwer poczty e-mail Danaco."),
    ("danaco-mail.service", "poczta", P, "Klient poczty IMAP (webmail) Danaco."),
    ("danaco-core-mail.service", "poczta", P, "Klient poczty IMAP (webmail) Danaco Core."),
    ("danaco-mail-cert*", "poczta", N, "Kopiuje certyfikat poczty z magazynu Caddy dla serwera poczty."),
    ("danaco-mail-logs-cleanup*", "poczta", N, "Sprząta dzienniki poczty starsze niż 30 dni."),
    ("danaco-mail-monitor*", "poczta", N, "Sprawdza serwer poczty: kolejkę, DNSSEC, certyfikaty i resolwer."),
    ("danaco-mail-*", "poczta", N, "Obsługa pomocnicza poczty."),
    ("danaco-notify@*", "infrastruktura", N, "Wysyła powiadomienie o awarii wskazanej usługi; uruchamia się tylko w razie awarii."),
    ("danaco-trash-cleanup*", "infrastruktura", N, "Opróżnia kosz serwera z wpisów starszych niż doba."),
    ("danaco-trash-permissions*", "infrastruktura", N, "Uzgadnia kosze serwera z katalogami projektów, żeby skasowane pliki trafiały do właściwego kosza."),
    ("danaco-sessions-cleanup*", "claude", N, "Sprząta zapisy zakończonych sesji Claude Code i Codex."),
    ("danaco-orphans-kill*", "claude", N, "Kończy procesy pozostawione po zamkniętych sesjach Claude Code."),
    ("danaco-backup-dumps*", "infrastruktura", S, "Zapisuje zrzuty baz danych przed nocną kopią poza serwer; bez nich kopia nie ma spójnych baz."),
    ("danaco-programs-write-check*", "infrastruktura", N, "Kontroluje zapis do katalogu programów."),
    ("danaco-programs-index*", "infrastruktura", N, "Odbudowuje indeks katalogu programów serwera."),
    ("danaco-rules*", "infrastruktura", N, "Składa plik zasad pracy na serwerze."),
    ("danaco-directory-check*", "infrastruktura", N, "Sprawdza porządek w katalogach: opisy, wykazy i nazwy."),
    ("danaco-disk-usage-*", "infrastruktura", N, "Raport zajętości dysku danych i czyszczenie pamięci podręcznych."),
    ("danaco-config-drift-check*", "infrastruktura", N, "Porównuje repozytoria konfiguracji obu serwerów i zgłasza rozjazdy."),
    ("danaco-password-sync*", "infrastruktura", N, "Rozsyła stan wspólnego hasła właściciela na pozostałe serwery."),
    ("danaco-secrets-index*", "infrastruktura", N, "Odświeża wykaz sekretów obu serwerów (bez wartości)."),
    ("danaco-code-cli-auto-update*", "claude", N, "Automat wersji Code CLI: pobiera najnowszą wersję, testuje ją na staging i po zaliczonym teście wdraża na produkcję."),
    ("danaco-code-cli-*", "claude", N, "Obsługa Code CLI na serwerze."),
    ("danaco-docker-firewall.service", "infrastruktura", S, "Zapora chroniąca porty kontenerów."),
    ("danaco-xvfb.service", "infrastruktura", N, "Niewidoczny ekran, na którym działają programy wymagające okna."),
    # Usługi aplikacji (nazwy z W-G): produkcyjne to projekt, podglądy, raporty i odświeżenia to narzędzie.
    ("danaco-console-preview.service", "infrastruktura", N, None),
    ("danaco-console*.service", "infrastruktura", P, None),
    ("danaco-instytucje-api.service", "infrastruktura", P, None),
    ("danaco-instytucje-search.service", "infrastruktura", P, None),
    # Bazy i aplikacje działające dla klientów, które bez reguły dostawały ważność „narzędzie” (można zatrzymać).
    ("danaco-postgresql-*.service", "danaco-lex", S, None),
    ("danaco-aio-backup*", "danaco-group", N, None),
    ("danaco-aio.service", "danaco-group", P, None),
    ("danaco-mcp.service", "danaco-lex", P, None),
    ("danaco-mcp-lex.service", "danaco-lex", P, None),
    ("danaco-hub.service", "infrastruktura", P, None),
    ("danaco-eadmin-core.service", "infrastruktura", P, None),
    ("danaco-lynx-ai.service", "infrastruktura", P, None),
    ("ekancelaria-silnik.service", "e-kancelaria", P, None),
    ("ekancelaria-most*.service", "e-kancelaria", P, None),
    ("ekancelaria-generator-pdf.service", "e-kancelaria", P, None),
    ("danaco-poczta.service", "poczta", P, "Serwer poczty e-mail Danaco."),
    ("danaco-poczta-cert.service", "poczta", N, "Kopiuje certyfikat poczty z magazynu Caddy dla serwera poczty."),
    ("danaco-poczta-logi.service", "poczta", N, "Sprząta dzienniki poczty starsze niż 30 dni."),
    ("danaco-poczta-*", "poczta", N, "Obsługa pomocnicza poczty."),
    ("danaco-claude-code-najnowsza.service", "claude", N, "Pobiera najnowsze wydanie Claude Code dla kont serwera (kanał „latest”)."),
    ("danaco-claude-code-pilnuj.service", "claude", N, "Pilnuje, żeby instalacja Claude Code na koncie danaco-official nie została uszkodzona ani podmieniona."),
    ("danaco-claude-code-*", "claude", N, "Obsługa instalacji Claude Code na kontach serwera."),
    ("danaco-sesje-*", "claude", N, "Sprząta zapisy zakończonych sesji Claude Code."),
    ("danaco-sieroty-*", "claude", N, "Kończy procesy pozostawione po zamkniętych sesjach Claude Code."),
    ("danaco-wtyczki-*", "claude", N, "Synchronizuje kopię pluginów Claude Code."),
    ("danaco-powiadom@*", "infrastruktura", N, "Wysyła powiadomienie o awarii wskazanej usługi; uruchamia się tylko w razie awarii."),
    ("danaco-kosz-czysc.service", "infrastruktura", N, "Opróżnia kosz serwera z wpisów starszych niż doba."),
    ("danaco-kosze.service", "infrastruktura", N, "Uzgadnia kosze serwera z katalogami projektów, żeby skasowane pliki trafiały do właściwego kosza."),
    ("danaco-kosz*", "infrastruktura", N, "Kosz serwera: porządkowanie wpisów."),
    ("danaco-kopia-zrzuty.service", "infrastruktura", S, "Zapisuje zrzuty baz danych przed nocną kopią poza serwer; bez nich kopia nie ma spójnych baz."),
    ("danaco-kopia*", "infrastruktura", N, "Kopie zapasowe przed nocnym zgraniem poza serwer."),
    ("danaco-porzadek-*", "infrastruktura", N, "Sprawdza porządek w katalogach: opisy, wykazy i nazwy."),
    ("danaco-programy-*", "infrastruktura", N, "Odbudowuje indeks katalogu programów serwera."),
    ("danaco-przeprowadzka-*", "infrastruktura", N, "Dokańcza przeniesienie katalogów serwera."),
    ("danaco-zasady*", "infrastruktura", N, "Składa plik zasad pracy na serwerze."),
    ("danaco-zapis-*", "infrastruktura", N, "Kontroluje zapis do katalogu programów."),
    ("danaco-haslo-*", "infrastruktura", N, "Rozsyła stan wspólnego hasła właściciela na pozostałe serwery."),
    ("danaco-lex-*", "danaco-lex", P, None),
    ("danaco-kancelaria-*", "e-kancelaria", P, None),
    ("e-kancelaria*", "e-kancelaria", P, None),
    ("danaco-group-*", "danaco-group", P, None),
)

OPISY_NEXUSA_2: dict[str, str] = {
    "indeks-python": "Lokalny indeks pakietów Pythona używany przy budowie Nexusa 2.0.",
    "languagetool": "Sprawdzanie pisowni i gramatyki tekstów w kontroli wydań Nexusa 2.0.",
    "postgres-ci": "Baza PostgreSQL do testów automatycznych (CI) Nexusa 2.0.",
    "postgres-staging": "Baza PostgreSQL środowiska testowego (staging) Nexusa 2.0.",
    "postgres-ci-cleanup": "Usuwa testowe bazy CI starsze niż 6 godzin.",
    "qdrant-staging": "Baza wiedzy Qdrant środowiska testowego Nexusa 2.0.",
    "runners-nft": "Reguły sieciowe, które odcinają wykonawców testów Nexusa od usług serwera.",
    "releases-intake-cleanup": "Sprząta porzucone przesyłki w skrzynce wydań Nexusa 2.0.",
}
# „przedsionek” to dotychczasowy przyrostek nazw jednostek środowiska staging; po zmianie nazw jednostek zostaje „staging”.
PRZYROSTKI_SRODOWISK_TESTOWYCH = ("przedsionek", "staging", "ci", "cleanup")
PRZYROSTKI_STAGING = ("-staging", "-przedsionek")


def _skroc(tekst: str) -> str:
    tekst = " ".join(tekst.split())
    return tekst if len(tekst) <= MAKS_DLUGOSC_OPISU else tekst[: MAKS_DLUGOSC_OPISU - 1] + "…"


def _z_opisu_systemd(opis: str | None) -> str | None:
    """Opis z jednostki systemd bez przedrostka z nazwą marki, z wielką literą i kropką na końcu."""
    if not opis:
        return None
    tekst = PREFIKSY_OPISU_SYSTEMD.sub("", opis).strip()
    if not tekst:
        return None
    tekst = _skroc(tekst[0].upper() + tekst[1:])
    return tekst if tekst.endswith((".", "!", "?")) else tekst + "."


def projekt_z_katalogu(katalog: str | None) -> str | None:
    """Projekt na podstawie ścieżki katalogu roboczego albo programu; nieznany katalog projektu daje jego nazwę."""
    if not katalog:
        return None
    dopasowanie = WZOR_KATALOGU_PROJEKTU.search(katalog)
    if dopasowanie:
        return projekt_z_nazwy(dopasowanie.group(1)) or dopasowanie.group(1)
    if WZOR_KATALOGU_USLUGI.search(katalog) or "/danaco-programs/" in katalog or "/danaco-config/" in katalog:
        return "infrastruktura"
    return None


def projekt_z_nazwy(nazwa: str) -> str | None:
    """Projekt wynikający z nazwy katalogu, projektu compose albo kontenera."""
    tekst = nazwa.lower()
    if "nexus-2" in tekst or "nexus2" in tekst:
        return "nexus-2.0"
    if "nexus" in tekst:
        return "nexus-1.0"
    if "lex" in tekst.split("-") or tekst.startswith("danaco-lex"):
        return "danaco-lex"
    if "kancelaria" in tekst:
        return "e-kancelaria"
    if tekst.startswith("danaco-group"):
        return "danaco-group"
    if "poczta" in tekst or "mail" in tekst:
        return "poczta"
    if "diagnostic" in tekst:
        return "diagnostyka"
    if "claude" in tekst:
        return "claude"
    return None


def nazwa_projektu(projekt: str | None) -> str | None:
    if projekt is None:
        return None
    return PROJEKTY.get(projekt, projekt)


def _nexus_1(nazwa: str, opis_systemd: str | None) -> Opis | None:
    reszta = nazwa.removeprefix("danaco-nexus-").removesuffix(".service")
    glowna_testowa = reszta in ("staging", "przedsionek")
    przyrostek = next((p for p in PRZYROSTKI_STAGING if reszta.endswith(p)), None)
    testowe = glowna_testowa or przyrostek is not None
    podstawa = "" if glowna_testowa else reszta.removesuffix(przyrostek) if przyrostek else reszta
    waznosc, tekst = None, None
    if glowna_testowa:
        return Opis("nexus-1.0", N, "Środowisko testowe Nexusa (test.danaco-nexus.pl), na którym sprawdza się zmiany przed publikacją.")
    for skladnik, waznosc_skladnika, opis in SKLADNIKI_NEXUSA:
        if podstawa == skladnik:
            waznosc, tekst = waznosc_skladnika, opis
            break
    if waznosc is None:
        waznosc, tekst = N, "Składnik Nexusa."
    if testowe:
        return Opis("nexus-1.0", N, f"Wersja testowa (staging): {tekst[0].lower() + tekst[1:]}")
    return Opis("nexus-1.0", waznosc, tekst)


def opisz_usluge(jednostka: str, opis_systemd: str | None = None, katalog: str | None = None, przejsciowa: bool = False) -> Opis:
    """Projekt, ważność i opis usługi. `katalog` to WorkingDirectory albo ścieżka programu z ExecStart."""
    for wzorzec, projekt, waznosc, tekst in USLUGI_SYSTEMOWE:
        if fnmatchcase(jednostka, wzorzec):
            return Opis(projekt, waznosc, tekst)
    if jednostka.startswith("nexus-one@"):
        testowa = jednostka.startswith(("nexus-one@staging", "nexus-one@przedsionek"))
        etap = "staging (testowy)" if testowa else "produkcji"
        return Opis("nexus-1.0", N if testowa else P, f"Usługi Nexus One etapu {etap}: konta, synchronizacja i aktualizacje aplikacji.")
    if jednostka.startswith("danaco-nexus-2-powiadom@"):
        return Opis("nexus-2.0", N, "Wysyła powiadomienie o awarii wskazanej usługi Nexusa 2.0; uruchamia się tylko w razie awarii.")
    if jednostka == "danaco-nexus-build-safeguard.service":
        return Opis("nexus-2.0", N, "Zabezpiecza pracę w toku nad Nexusem 2.0: zapisuje ją w repozytorium (commit i wysłanie gałęzi roboczej).")
    if jednostka.startswith("danaco-nexus-2-"):
        reszta = jednostka.removeprefix("danaco-nexus-2-").removesuffix(".service")
        testowa = any(reszta.endswith(p) or p in reszta.split("-") for p in PRZYROSTKI_SRODOWISK_TESTOWYCH)
        return Opis("nexus-2.0", N, OPISY_NEXUSA_2.get(reszta) or ("Środowisko testowe Nexusa 2.0." if testowa else "Składnik budowanego Nexusa 2.0."))
    for wzorzec, projekt, waznosc, tekst in REGULY_DANACO:
        if fnmatchcase(jednostka, wzorzec):
            return Opis(projekt, waznosc, tekst or _z_opisu_systemd(opis_systemd))
    if jednostka.startswith("danaco-nexus-"):
        wynik = _nexus_1(jednostka, opis_systemd)
        if wynik is not None:
            return wynik
    projekt_katalogu = projekt_z_katalogu(katalog)
    if przejsciowa:
        return Opis(projekt_katalogu, N, "Usługa tymczasowa, uruchomiona jednorazowo poleceniem systemd-run." + (f" {_z_opisu_systemd(opis_systemd)}" if opis_systemd else ""))
    if projekt_katalogu is not None:
        waznosc = N if projekt_katalogu in ("infrastruktura", "claude") else P
        return Opis(projekt_katalogu, waznosc, _z_opisu_systemd(opis_systemd))
    projekt_nazwy = projekt_z_nazwy(jednostka)
    if projekt_nazwy is not None:
        return Opis(projekt_nazwy, N, _z_opisu_systemd(opis_systemd))
    if jednostka.startswith("danaco-"):
        return Opis("infrastruktura", N, _z_opisu_systemd(opis_systemd))
    return Opis(None, None, _z_opisu_systemd(opis_systemd))


def opisz_kontener(nazwa: str, projekt_compose: str | None, obraz: str | None = None) -> Opis:
    """Kontener: projekt wynika z projektu compose, a gdy go nie ma, z nazwy kontenera."""
    projekt = projekt_z_nazwy(projekt_compose or "") or projekt_z_nazwy(nazwa) or projekt_compose
    etykieta = f"{nazwa} {projekt_compose or ''}".lower()
    testowy = any(czesc in etykieta for czesc in ("przedsionek", "staging", "test", "ci-"))
    waznosc = N if testowy else P
    return Opis(projekt, waznosc, f"Kontener Docker z obrazu {obraz}." if obraz else "Kontener Docker.")
