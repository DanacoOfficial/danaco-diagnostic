"""Model ustawień: klasy niezmienne (dataclass frozen) sekcji pliku `ustawienia.json` z wartościami domyślnymi z `domyslne.py`.

Wartości wczytane z pliku składa `wczytanie.z_slownika`; klasy można też tworzyć wprost (testy, `dataclasses.replace`)."""

from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from .domyslne import (
    ADRESY_WEWNETRZNE_DOMYSLNE, ALIASY_DOMYSLNE, AUTOR_GIT_EMAIL_DOMYSLNY, AUTOR_GIT_NAZWA_DOMYSLNA, CODE_CLI_DOMYSLNY, CO_ILE_DOMYSLNE,
    ETAPY_NEXUSA_1_0, ETAPY_TESTOWE_DOMYSLNE, GRUPY_STRON_DOMYSLNE, KATALOG_PROGRAMOW, KATALOG_SEKRETOW, KATALOG_SERWERA, KLUCZ_GOOGLE_DOMYSLNY,
    KONFIGURACJE_CLAUDE_DOMYSLNE, KOSZ_DOMYSLNY, MIEJSCE_ASYSTENTA_DOMYSLNE, NAZWY_PEEROW_DOMYSLNE, PORTY_POCZTY_OCZEKIWANE_DOMYSLNE, PROGI_DOMYSLNE,
    RESOLWERY_DOMYSLNE, SESJE_DOMYSLNE, TECHNICZNE_DOMYSLNE, TESTOWE_DOMYSLNE, TOKENY_ASYSTENTA_DOMYSLNE, USLUGI_DOMYSLNE, USLUGI_RESTART_DOMYSLNE,
    WITRYNY_DOMYSLNE, WZORCE_ZAPOMNIANYCH_DOMYSLNE, ZAPARKOWANE_DOMYSLNE, ZMIANY_ZRODLA_DOMYSLNE,
)


@dataclass(frozen=True)
class Sasiad:
    """Inny serwer Danaco (sąsiad). `ssh_konto` to konto, którym panel łączy się z nim przez SSH (bez wartości domyślnej: wybiera je ekran Dostępy
    i zapisuje w ustawieniach). Z `ssh_konfiguracja` (plik ssh_config z kontem i kluczem połączenia) ssh działa na koncie usługi z `-F` tego pliku,
    bez zmiany konta; bez pliku `ssh_konfiguracja` — ssh na koncie `ssh_konto` z jego `~/.ssh/config`."""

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
    """Repozytorium konfiguracji serwera, które program pokazuje i zmienia (`katalog`; brak = `/<serwer>/danaco-config`), oraz autor jego zatwierdzeń
    (adres domyślnie z `email_wlasciciela` ustawień, zapasowo `AUTOR_GIT_EMAIL_DOMYSLNY`)."""

    katalog: Path | None = None
    autor_nazwa: str = AUTOR_GIT_NAZWA_DOMYSLNA
    autor_email: str = AUTOR_GIT_EMAIL_DOMYSLNY


@dataclass(frozen=True)
class Zapomniane:
    wiek_min_h: float = 6.0
    cpu_maks_proc: float = 1.0
    wzorce: tuple[str, ...] = WZORCE_ZAPOMNIANYCH_DOMYSLNE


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
    uzytkownik: str = "admin"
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
    `code_cli command <miejsce>`. Konto miejsca musi być równe `uzytkownik` (ustawienie asystenta bez wartości domyślnej: wybiera je ekran Dostępy,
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
    """Wysyłanie zatwierdzeń zmienionych w panelu do repozytorium zdalnego (GitHub), z którego pozostałe serwery pobierają konfigurację."""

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


@dataclass(frozen=True)
class Ustawienia:
    serwer: str
    wyjscie: Path
    # Dziennik akcji naprawczych poza katalogiem programu (układ danaco-services: `<serwer>/danaco-services/logs/danaco-diagnostic/production`),
    # klucz `katalog_logow` w pliku; brak = `<wyjscie>/logs` (właściwość `katalog_logow`).
    katalog_logow_ustawien: Path | None = None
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
    konfiguracja_git: KonfiguracjaGit = field(default_factory=KonfiguracjaGit)
    # Konto tego serwera, którym panel łączy się z dodawanym serwerem (instalacja zdalna); brak = dodawanie serwerów ze strony wyłączone.
    konto_dodawania_serwerow: str | None = None

    @property
    def katalog_danych_config(self) -> Path:
        """Uruchomienia Claude, wynik przeszukania kodu i blokada zapisu konfiguracji leżą poza `app/`, które instalator podmienia przy wydaniu."""
        return self.wyjscie / "data" / "danaco-config"

    @property
    def repozytorium_konfiguracji(self) -> Path:
        return self.konfiguracja_git.katalog or Path("/") / self.serwer / "danaco-config"

    @property
    def katalog_odwiedzin(self) -> Path:
        """Baza odwiedzin i pliki lokalizacji leżą poza `app/`, które instalator podmienia przy każdym wydaniu."""
        return self.odwiedziny.katalog_danych or self.wyjscie / "data" / "odwiedziny"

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
        return self.katalog_logow_ustawien or self.wyjscie / "logs"

    @property
    def katalog_danych(self) -> Path:
        return self.wyjscie / "data"

    @property
    def serwer_wydaje_polecenia(self) -> bool:
        return self.serwer == self.serwer_akcji

    def sasiad(self, serwer: str) -> Sasiad | None:
        return next((s for s in self.sasiedzi if s.serwer == serwer), None)
