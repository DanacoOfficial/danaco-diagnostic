# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Obiekty krytyczne dla serwera: opis skutku zakończenia, zatrzymania albo usunięcia pokazywany w oknie potwierdzenia.

Ten moduł niczego nie blokuje. Właściciel może zakończyć każdy proces, zatrzymać każdą usługę i kontener oraz usunąć każdy obiekt
(decyzja właściciela z 11.10.2026); rozpoznanie obiektu krytycznego służy wyłącznie temu, żeby okno potwierdzenia powiedziało wprost,
co się stanie (przerwane połączenia SSH, wyłączona strona diagnostyki, zatrzymane bazy), i oznaczyło ryzyko jako wysokie.
"""

from dataclasses import dataclass
from fnmatch import fnmatchcase

PREFIKS_OSTRZEZENIA = "Obiekt krytyczny dla serwera. "
SKUTEK_WPISU_PLIKOW = (
    "To katalog systemowy albo katalog usług Danaco: jego usunięcie, przeniesienie lub zmiana nazwy może uszkodzić system albo zatrzymać usługi, "
    "które z niego korzystają."
)


@dataclass(frozen=True)
class UslugaKrytyczna:
    """Usługa, której zatrzymanie albo zakończenie głównego procesu ma poważne skutki; teksty to zdania skutku po polsku.

    `proces_glowny` opisuje zakończenie głównego procesu usługi, `proces_czesc` zakończenie jej pozostałych procesów (None = zwykły
    skutek procesu usługi bez wyróżnienia)."""

    wzorce: tuple[str, ...]
    zatrzymanie: str
    wylaczenie: str
    restart: str
    proces_glowny: str
    proces_czesc: str | None = None


USLUGI_KRYTYCZNE: tuple[UslugaKrytyczna, ...] = (
    UslugaKrytyczna(
        ("ssh.service", "sshd.service", "ssh@*.service"),
        "Zatrzymanie przerwie dostęp do serwera przez SSH: nie zalogujesz się do niego, dopóki usługa nie zostanie uruchomiona ponownie (na konsoli serwera albo z drugiego serwera).",
        "Po następnym uruchomieniu serwera nie dałoby się do niego wejść przez SSH.",
        "Gdyby po ponownym uruchomieniu SSH nie wystartowało (np. po błędzie w ustawieniach), dostęp do serwera przez SSH zostałby odcięty.",
        "Zakończenie przerwie połączenia SSH: usługa przestanie przyjmować nowe połączenia i nie zalogujesz się do serwera, dopóki nie zostanie uruchomiona ponownie (na konsoli serwera albo z drugiego serwera). Połączenia już otwarte zwykle zostają.",
        "Zakończenie tego procesu przerwie połączenie SSH, które on obsługuje (z tego połączenia korzysta zalogowany użytkownik).",
    ),
    UslugaKrytyczna(
        ("docker.service", "containerd.service"),
        "Zatrzymanie wyłączy wszystkie kontenery na serwerze (bazy danych, pocztę, serwery HTTPS).",
        "Po następnym uruchomieniu serwera żaden kontener by nie wstał.",
        "Ponowne uruchomienie przerwie wszystkie kontenery na serwerze.",
        "Zakończenie głównego procesu Dockera zatrzyma wszystkie kontenery na serwerze (bazy danych, pocztę, serwery HTTPS), dopóki usługa nie zostanie uruchomiona ponownie.",
    ),
    UslugaKrytyczna(
        ("danaco-srodowiska.service", "danaco-vm-broker.service"),
        "Zatrzymanie wyłączy maszyny wirtualne i przerwie ich sesje; zawartość maszyn przepadnie.",
        "Po następnym uruchomieniu serwera maszyny wirtualne by nie wstały.",
        "Ponowne uruchomienie przerwie maszyny wirtualne i ich sesje.",
        "Zakończenie głównego procesu zatrzyma usługę maszyn wirtualnych i przerwie ich sesje; zawartość maszyn przepadnie.",
    ),
    UslugaKrytyczna(
        ("user@*.service", "user-runtime-dir@*.service"),
        "Zatrzymanie zamknie sesję zalogowanego użytkownika wraz z jego programami.",
        "Ta usługa nie ma ustawienia uruchamiania przy starcie.",
        "Ponowne uruchomienie przerwie sesję zalogowanego użytkownika.",
        "Zakończenie zamknie menedżera sesji zalogowanego użytkownika i wszystkie jego programy.",
    ),
    UslugaKrytyczna(
        ("danaco-caddy.service", "caddy.service"),
        "Zatrzymanie wyłączy wszystkie strony na tym serwerze, także stronę diagnostyki.",
        "Po następnym uruchomieniu serwera żadna strona by nie działała, także strona diagnostyki.",
        "Na kilka sekund przestaną działać wszystkie strony na tym serwerze, także strona diagnostyki; gdyby Caddy nie wystartował (np. po błędzie w ustawieniach), strony pozostałyby wyłączone.",
        "Zakończenie głównego procesu Caddy wyłączy wszystkie strony na tym serwerze, także stronę diagnostyki, dopóki usługa nie zostanie uruchomiona ponownie.",
    ),
    UslugaKrytyczna(
        ("danaco-diagnostic.service",),
        "Zatrzymanie wyłączy stronę diagnostyki tego serwera do ponownego uruchomienia usługi (z tej strony nie da się jej wtedy uruchomić; zrobisz to z diagnostyki drugiego serwera albo na konsoli).",
        "Po następnym uruchomieniu serwera strona diagnostyki tego serwera by nie wstała.",
        "Strona diagnostyki na kilka sekund przestanie odpowiadać i odświeży się sama.",
        "Zakończenie przerwie działanie strony diagnostyki tego serwera: przestanie ona działać do ponownego uruchomienia usługi.",
    ),
    UslugaKrytyczna(
        ("postgresql*.service", "mariadb*.service", "mysql*.service", "mysqld*.service", "valkey*.service", "redis*.service", "qdrant*.service", "meilisearch*.service"),
        "Zatrzymanie wyłączy bazę danych: aplikacje, które z niej korzystają, przestaną działać.",
        "Po następnym uruchomieniu serwera baza danych by nie wstała, a korzystające z niej aplikacje nie zadziałają.",
        "Na czas ponownego uruchomienia aplikacje korzystające z bazy danych stracą połączenie z nią.",
        "Zakończenie głównego procesu zatrzyma bazę danych: aplikacje, które z niej korzystają, przestaną działać, a niezatwierdzone zmiany przepadną.",
    ),
    UslugaKrytyczna(
        ("cron.service", "crond.service"),
        "Zatrzymanie wstrzyma wszystkie zadania wykonywane o stałych porach.",
        "Po następnym uruchomieniu serwera zadania wykonywane o stałych porach by nie ruszyły.",
        "Na chwilę wstrzyma zadania wykonywane o stałych porach.",
        "Zakończenie wstrzyma zadania wykonywane o stałych porach, dopóki usługa nie zostanie uruchomiona ponownie.",
    ),
    UslugaKrytyczna(
        ("unbound.service", "unbound-resolvconf.service"),
        "Zatrzymanie odetnie serwer od nazw domen (DNS): przestaną działać połączenia po nazwie.",
        "Po następnym uruchomieniu serwera nie działałyby nazwy domen (DNS).",
        "Na chwilę przestaną działać nazwy domen (DNS) i połączenia po nazwie.",
        "Zakończenie odetnie serwer od nazw domen (DNS): przestaną działać połączenia po nazwie, dopóki usługa nie zostanie uruchomiona ponownie.",
    ),
    UslugaKrytyczna(
        ("ufw.service", "danaco-zapora-docker.service"),
        "Zatrzymanie wyłączy zaporę sieciową i otworzy serwer na ruch z internetu.",
        "Po następnym uruchomieniu serwera zapora sieciowa by nie działała.",
        "Na chwilę zapora sieciowa przestanie chronić serwer.",
        "Zakończenie wyłączy zaporę sieciową i otworzy serwer na ruch z internetu.",
    ),
    UslugaKrytyczna(
        ("fail2ban.service",),
        "Zatrzymanie zdejmie blokady adresów, z których ktoś próbuje zgadywać hasła.",
        "Po następnym uruchomieniu serwera blokowanie prób zgadywania haseł by nie działało.",
        "Na chwilę zniknie blokowanie prób zgadywania haseł.",
        "Zakończenie zdejmie blokady adresów, z których ktoś próbuje zgadywać hasła.",
    ),
    UslugaKrytyczna(
        ("getty@*.service", "serial-getty@*.service"),
        "Zatrzymanie odbierze awaryjne logowanie z konsoli serwera, potrzebne, gdy SSH nie działa.",
        "Po następnym uruchomieniu serwera nie dałoby się zalogować z konsoli awaryjnej.",
        "Na chwilę zniknie logowanie z konsoli serwera.",
        "Zakończenie odbierze awaryjne logowanie z konsoli serwera, potrzebne, gdy SSH nie działa.",
    ),
    UslugaKrytyczna(
        ("veeamservice.service", "veeammaservice.service"),
        "Zatrzymanie wstrzyma kopie zapasowe serwera.",
        "Po następnym uruchomieniu serwera kopie zapasowe by się nie wykonywały.",
        "Na chwilę wstrzyma kopie zapasowe serwera.",
        "Zakończenie wstrzyma kopie zapasowe serwera.",
    ),
    UslugaKrytyczna(
        ("systemd-journald.service", "systemd-journald@*.service"),
        "Zatrzymanie wstrzyma zapis dzienników systemowych, więc przez ten czas nie zostanie po nich żaden ślad.",
        "Po następnym uruchomieniu serwera dzienniki systemowe by się nie zapisywały.",
        "Na chwilę wstrzyma zapis dzienników systemowych.",
        "Zakończenie wstrzyma zapis dzienników systemowych: przez ten czas nie zostanie po nich żaden ślad, dopóki usługa nie zostanie uruchomiona ponownie (systemd zwykle robi to sam).",
    ),
    UslugaKrytyczna(
        ("systemd-logind.service", "systemd-udevd.service"),
        "Zatrzymanie zakłóci logowanie użytkowników i obsługę urządzeń; zalogowani użytkownicy mogą stracić sesje.",
        "Ta usługa nie ma ustawienia uruchamiania przy starcie.",
        "Zalogowani użytkownicy mogą stracić sesje, a obsługa urządzeń zostanie na chwilę wstrzymana.",
        "Zakończenie zakłóci logowanie użytkowników i obsługę urządzeń; zalogowani użytkownicy mogą stracić sesje.",
    ),
    UslugaKrytyczna(
        ("systemd-networkd.service", "systemd-resolved.service", "systemd-timesyncd.service", "networkd-dispatcher.service", "NetworkManager.service", "networking.service",
         "wg-quick@*.service", "danaco-vrack*.service"),
        "Zatrzymanie może odciąć serwer od sieci, w tym od połączeń SSH i od sieci prywatnej serwerów.",
        "Po następnym uruchomieniu serwera sieć mogłaby nie wstać, a wraz z nią dostęp przez SSH.",
        "Ponowne uruchomienie przerwie połączenia sieciowe, w tym SSH i sieć prywatną serwerów; gdyby sieć nie wstała, dostęp do serwera zostałby odcięty.",
        "Zakończenie może odciąć serwer od sieci, w tym od połączeń SSH i od sieci prywatnej serwerów.",
    ),
    UslugaKrytyczna(
        ("dbus.service", "systemd-*.service"),
        "Zatrzymanie zakłóci pracę systemu: część usług może przestać działać albo serwer może wymagać ponownego uruchomienia.",
        "Po następnym uruchomieniu serwera system mógłby nie wstać poprawnie.",
        "Ponowne uruchomienie zakłóci pracę systemu na kilka sekund; gdyby usługa nie wstała, część usług przestałaby działać.",
        "Zakończenie zakłóci pracę systemu: część usług może przestać działać albo serwer może wymagać ponownego uruchomienia.",
    ),
)

# Usługi, których uruchomienie samo jest groźne: wyłączają serwer, otwierają powłokę bez logowania albo czyszczą moduł bezpieczeństwa.
USLUGI_GROZNE_PRZY_URUCHOMIENIU: tuple[tuple[tuple[str, ...], str], ...] = (
    (
        ("debug-shell.service", "breakpoint-pre-*.service"),
        "Ta usługa otwiera na konsoli serwera powłokę administratora bez logowania. Uruchomiona da pełną władzę nad serwerem każdemu, kto ma dostęp do konsoli.",
    ),
    (
        ("rescue.service", "emergency.service"),
        "To tryb ratunkowy systemu: uruchomiony przerwie normalną pracę serwera i będzie czekał na logowanie przy konsoli.",
    ),
    (
        ("systemd-poweroff.service", "systemd-reboot.service", "systemd-halt.service", "systemd-kexec.service", "systemd-soft-reboot.service",
         "systemd-suspend.service", "systemd-suspend-then-hibernate.service", "systemd-hibernate.service", "systemd-hybrid-sleep.service"),
        "Uruchomienie tej usługi wyłączy, uśpi albo uruchomi ponownie cały serwer od razu, bez dodatkowych sprawdzeń. Wszystkie połączenia, także z tą stroną, zostaną przerwane.",
    ),
    (
        ("systemd-factory-reset*.service", "systemd-tpm2-clear.service", "systemd-pcrlock-*.service"),
        "Uruchomienie tej usługi może wyczyścić moduł bezpieczeństwa (TPM) albo przywrócić ustawienia fabryczne, czego nie da się cofnąć.",
    ),
)
KONTENERY_KRYTYCZNE: tuple[str, ...] = ("*postgres*", "*mariadb*", "*mysql*", "*valkey*", "*redis*", "*stalwart*", "*caddy*", "*clamav*")
ZADANIA_KRYTYCZNE: tuple[str, ...] = (
    "danaco-kosz-czysc.timer", "danaco-kosze.timer", "danaco-trash-cleanup.timer", "danaco-trash-permissions.timer", "*kopia*", "*backup*", "veeam*", "*cert*",
    "logrotate.timer", "apt-daily*.timer", "systemd-*.timer", "fstrim.timer",
    "*kontrola*", "*-check*", "*monitor*", "*straznik*", "*pilnuj*", "danaco-sesje-czysc.timer", "danaco-sessions-cleanup.timer", "danaco-diagnostic*",
)
ZADANIA_GROZNE_PRZY_URUCHOMIENIU: tuple[str, ...] = ("danaco-diagnostic-restart*", "*reboot*", "*poweroff*", "*shutdown*", "*halt*", "*kexec*")


def _pasuje(nazwa: str, wzorce: tuple[str, ...]) -> bool:
    return any(fnmatchcase(nazwa, w) for w in wzorce)


def usluga(jednostka: str | None) -> UslugaKrytyczna | None:
    """Wpis krytycznej usługi dla jednostki (pierwszy pasujący, od najszczegółowszych); None dla zwykłej usługi."""
    if jednostka is None:
        return None
    return next((wpis for wpis in USLUGI_KRYTYCZNE if _pasuje(jednostka, wpis.wzorce)), None)


def groza_uruchomienia(jednostka: str) -> str | None:
    """Zdanie o skutku uruchomienia usługi, która sama w sobie jest groźna (wyłączenie serwera, powłoka bez logowania), albo None."""
    return next((tekst for wzorce, tekst in USLUGI_GROZNE_PRZY_URUCHOMIENIU if _pasuje(jednostka, wzorce)), None)


def kontener(nazwa: str) -> bool:
    return _pasuje(nazwa.lower(), KONTENERY_KRYTYCZNE)


def zadanie(timer: str) -> bool:
    return _pasuje(timer, ZADANIA_KRYTYCZNE)


def zadanie_grozne_przy_uruchomieniu(timer: str, usluga_zadania: str | None) -> bool:
    return _pasuje(timer, ZADANIA_GROZNE_PRZY_URUCHOMIENIU) or (usluga_zadania is not None and _pasuje(usluga_zadania, ZADANIA_GROZNE_PRZY_URUCHOMIENIU))


def ostrzezenie(skutek: str) -> str:
    return f"{PREFIKS_OSTRZEZENIA}{skutek}"
