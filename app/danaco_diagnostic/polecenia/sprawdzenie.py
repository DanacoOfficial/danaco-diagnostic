"""Samokontrola instalacji (polecenie `sprawdz`): ustawienia, katalogi, prawa, klucz, hasło, katalog stanu, gniazdo Caddy, biblioteki
`cryptography` i PyYAML, konto usługi, nasłuch i asystent. Każda kontrola daje wiersz (`OK`, `UWAGA` albo `BŁĄD`); kod wyjścia polecenia zależy tylko od błędów."""

import grp
import importlib
import importlib.metadata
import os
import pwd
import re
import shlex
import shutil
import stat
import subprocess
import time
from pathlib import Path

from .. import NAZWA_USLUGI
from ..domeny.asystent.miejsce import BladMiejsca
from ..domeny.asystent.miejsce import wczytaj as wczytaj_polecenie_miejsca
from ..domeny.asystent.mowa_zdalna import brakujace_pliki, mowa_zdalna
from ..domeny.pliki import kosz_wpisy
from ..domeny.serwery.sasiedzi import ssh_do
from ..domeny.wlasciciel.uwierzytelnianie import Uwierzytelnianie
from ..interfejs.skladanie import zloz_szablon
from ..interfejs.strona import MIEJSCE_NA_STAN, NAZWA_SZABLONU
from ..rdzen.kontekst import SRODOWISKO_POLECEN, BladZrodla, Kontekst
from ..ustawienia import Ustawienia
from ..wspolne.tokeny_kont import nazwy_kont

MAKS_WIEK_STRONY_S = 180
LIMIT_SPRAWDZENIA_ZDALNEGO_S = 15.0
KATALOGI_Z_KODEM = ("app",)
SKRYPT_POMIARU = Path("pomiar") / "o.js"


def _niebezpieczne_prawa(katalog: Path) -> list[str]:
    """Pliki i katalogi w drzewie, które nie należą do roota albo są zapisywalne przez grupę lub innych."""
    zle = []
    for korzen, katalogi, pliki in os.walk(katalog):
        for nazwa in (*katalogi, *pliki):
            sciezka = os.path.join(korzen, nazwa)
            try:
                wlasciwosci = os.lstat(sciezka)
            except OSError:
                continue
            if stat.S_ISLNK(wlasciwosci.st_mode):
                continue
            if wlasciwosci.st_uid != 0 or wlasciwosci.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
                zle.append(sciezka)
    return zle


def _skrypt_pomiaru(ust: Ustawienia) -> tuple[str, str]:
    """Caddy każdego serwera podaje ten plik witrynom pod /_o.js jako własny użytkownik, więc musi być czytelny dla wszystkich."""
    plik = ust.katalog_aplikacji / SKRYPT_POMIARU
    try:
        tryb = plik.stat().st_mode
    except OSError:
        return ("BŁĄD", f"Brak skryptu pomiaru ({plik}); witryny dostają go od Caddy pod /_o.js.")
    if not tryb & stat.S_IROTH:
        return ("BŁĄD", f"Skrypt pomiaru ({plik}) nie jest czytelny dla innych, więc Caddy go nie poda.")
    return ("OK", "Skrypt pomiaru jest na miejscu i czytelny dla Caddy.")


def _korzen_dysku_danych(ust: Ustawienia) -> list[tuple[str, str]]:
    """Kopiowanie w eksploratorze, przywracanie i repozytorium konfiguracji wymagają, by katalog główny dysku danych nie był zapisywalny dla grupy
    ani innych kont. Wpis ACL z nazwanym kontem podnosi maskę (w trybie widać wtedy zapis grupy), więc też blokuje te funkcje."""
    korzen = kosz_wpisy.korzen_dysku_danych(str(ust.wyjscie))
    if korzen is None:
        return []
    try:
        wlasciwosci = os.stat(korzen)
    except OSError:
        return []
    if wlasciwosci.st_uid not in (0, os.geteuid()) or wlasciwosci.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
        return [("UWAGA", f"Katalog główny dysku danych {korzen} jest zapisywalny dla innych kont (prawa {stat.S_IMODE(wlasciwosci.st_mode):o}, także przez ACL): "
                          f"kopiowanie i przenoszenie w eksploratorze, przywracanie z kopii i repozytorium konfiguracji odmówią pracy. Usuń wpisy ACL: setfacl -b {korzen}.")]
    return [("OK", f"Katalog główny dysku danych {korzen} nie jest zapisywalny dla innych kont.")]


def _katalog_stanu(ust: Ustawienia) -> list[tuple[str, str]]:
    """Katalog stanu (`stan.json`, sesje, nonce poleceń): tworzy go usługa przy starcie; sąsiedzi czytają z niego stan przez SSH."""
    if not ust.katalog_stanu.is_dir():
        return [("BŁĄD", f"Brak katalogu stanu {ust.katalog_stanu} (usługa tworzy go przy starcie; sąsiedzi czytają z niego stan.json przez SSH).")]
    if not (ust.katalog_stanu / "stan.json").is_file():
        return [("UWAGA", f"Katalog stanu {ust.katalog_stanu} istnieje, ale nie ma w nim stan.json (usługa nie zebrała jeszcze próbki).")]
    return [("OK", f"Katalog stanu {ust.katalog_stanu} ma stan.json.")]


def _gniazdo_caddy(ust: Ustawienia) -> list[tuple[str, str]]:
    """Gniazdo uniksowe dla Caddy (`gniazdo_caddy`): usługa tworzy je przy starcie z prawami 0660 i grupą Caddy; od niego zależy strona publiczna."""
    if ust.gniazdo_caddy is None:
        return []
    try:
        wlasciwosci = os.stat(ust.gniazdo_caddy)
    except FileNotFoundError:
        return [("BŁĄD", f"Brak gniazda Caddy {ust.gniazdo_caddy} (usługa tworzy je przy starcie; bez niego Caddy nie poda strony).")]
    except OSError as blad:
        return [("UWAGA", f"Nie można sprawdzić gniazda Caddy {ust.gniazdo_caddy}: {blad.strerror}.")]
    if not stat.S_ISSOCK(wlasciwosci.st_mode):
        return [("BŁĄD", f"{ust.gniazdo_caddy} nie jest gniazdem uniksowym.")]
    try:
        grupa = grp.getgrgid(wlasciwosci.st_gid).gr_name
    except KeyError:
        grupa = str(wlasciwosci.st_gid)
    prawa = stat.S_IMODE(wlasciwosci.st_mode)
    if prawa != 0o660 or grupa != ust.grupa_caddy:
        return [("BŁĄD", f"Gniazdo Caddy {ust.gniazdo_caddy} ma prawa {prawa:04o} i grupę {grupa} (powinno mieć 0660 i grupę {ust.grupa_caddy}).")]
    return [("OK", f"Gniazdo Caddy {ust.gniazdo_caddy} ma prawa 0660 i grupę {grupa}.")]


# Moduły biblioteki `cryptography`, które ładuje program (podpisy kluczy dostępu i JWT, szyfrowanie powiadomień push): kontrola importuje je tak jak program.
MODULY_CRYPTOGRAPHY = (
    "cryptography.exceptions", "cryptography.hazmat.primitives.asymmetric.ec", "cryptography.hazmat.primitives.asymmetric.rsa",
    "cryptography.hazmat.primitives.ciphers.aead", "cryptography.hazmat.primitives.kdf.hkdf",
)


def _biblioteka_cryptography() -> tuple[str, str]:
    """Jedyna zależność spoza biblioteki standardowej (logowanie kluczem dostępu, powiadomienia push): brak albo uszkodzona instalacja to ostrzeżenie,
    nie błąd (decyzja D-12). Kontrola naprawdę importuje moduły, które ładuje program (A02-09), więc wykrywa też pakiet, który jest, ale nie działa."""
    try:
        for modul in MODULY_CRYPTOGRAPHY:
            importlib.import_module(modul)
    except ImportError:
        return ("UWAGA", "Nie można zaimportować biblioteki cryptography (brak pakietu systemowego python3-cryptography albo uszkodzona instalacja): "
                         "logowanie kluczem dostępu i powiadomienia push nie będą działać.")
    try:
        wersja = importlib.metadata.version("cryptography")
    except importlib.metadata.PackageNotFoundError:
        wersja = "nieznana"
    return ("OK", f"Biblioteka cryptography jest dostępna (wersja {wersja}).")


def _biblioteka_yaml() -> tuple[str, str]:
    """Kontrola składni plików YAML przed zapisem (`wspolne/kontrola_skladni.py`) działa tylko z pakietem systemowym python3-yaml; bez niego plik zapisuje
    się bez kontroli. To ostrzeżenie, nie błąd (decyzja D-12), a treść jest ta sama co w ostrzeżeniu instalatora (A02-09)."""
    try:
        importlib.import_module("yaml")
    except ImportError:
        return ("UWAGA", "Brak pakietu python3-yaml: pliki YAML będą zapisywane bez kontroli składni.")
    try:
        wersja = importlib.metadata.version("PyYAML")
    except importlib.metadata.PackageNotFoundError:
        wersja = "nieznana"
    return ("OK", f"Biblioteka PyYAML jest dostępna (wersja {wersja}).")


def _konto_uslugi(k: Kontekst) -> list[tuple[str, str]]:
    """Konto, na którym działa jednostka usługi: szablon jednostki w repozytorium nie ma `User=`, więc usługa z szablonu działa jako root;
    jednostka produkcyjna powinna mieć konto usługi z ograniczonymi uprawnieniami (ostrzeżenie, bo instalacja działa; uzgodnienie szablonu to A02-02)."""
    jednostka = f"{NAZWA_USLUGI}.service"
    try:
        kod, tekst = k.uruchom(["systemctl", "show", "--no-pager", "-p", "MainPID,User", jednostka], 5.0)
    except BladZrodla as blad:
        return [("UWAGA", f"Nie udało się sprawdzić konta usługi {jednostka}: {blad}")]
    pola = dict(w.split("=", 1) for w in tekst.splitlines() if "=" in w) if kod == 0 else {}
    if not pola.get("MainPID", "").isdigit() or pola["MainPID"] == "0":
        return [("UWAGA", f"Usługa {jednostka} nie działa (brak procesu głównego), więc nie można sprawdzić jej konta.")]
    konto = pola.get("User", "")
    if konto in ("", "root"):
        return [("UWAGA", f"Usługa {jednostka} działa jako root (jednostka bez User=); jednostka produkcyjna powinna mieć konto usługi z ograniczonymi uprawnieniami.")]
    return [("OK", f"Usługa {jednostka} działa na koncie {konto}.")]


def _nasluch(k: Kontekst, ust: Ustawienia) -> list[tuple[str, str]]:
    wyniki: list[tuple[str, str]] = []
    try:
        _, tekst = k.uruchom(["ss", "-ltnH"], 5.0)
    except BladZrodla as blad:
        return [("UWAGA", f"Nie udało się sprawdzić nasłuchu: {blad}")]
    adresy = set()
    for wiersz in tekst.splitlines():
        pola = wiersz.split()
        if len(pola) >= 4 and pola[3].rsplit(":", 1)[-1] == str(ust.port):
            adresy.add(pola[3].rsplit(":", 1)[0].strip("[]"))
    oczekiwane = set(ust.nasluch)
    if not adresy:
        return [("BŁĄD", f"Usługa nie nasłuchuje na porcie {ust.port}.")]
    if adresy <= oczekiwane:
        brakuje = oczekiwane - adresy
        wyniki.append(("OK", f"Nasłuch tylko na {', '.join(sorted(adresy))}:{ust.port}."))
        if brakuje:
            wyniki.append(("UWAGA", f"Brak nasłuchu na {', '.join(sorted(brakuje))}:{ust.port}."))
    else:
        wyniki.append(("BŁĄD", f"Nasłuch na adresach spoza ustawień: {', '.join(sorted(adresy - oczekiwane))} (port {ust.port})."))
    return wyniki


def sprawdz_instalacje(ust: Ustawienia) -> list[tuple[str, str]]:
    wyniki: list[tuple[str, str]] = [("OK", f"Ustawienia wczytane (serwer {ust.serwer}, wyjście {ust.wyjscie}).")]
    k = Kontekst(ust)
    for katalog in (ust.wyjscie / "app", ust.katalog_logow, ust.wyjscie / "data"):
        wyniki.append(("OK", f"Katalog {katalog} istnieje.") if katalog.is_dir() else ("BŁĄD", f"Brak katalogu {katalog}."))
    for nazwa in KATALOGI_Z_KODEM:
        if not (ust.wyjscie / nazwa).is_dir():
            continue
        zle = _niebezpieczne_prawa(ust.wyjscie / nazwa)
        if zle:
            wyniki.append(("BŁĄD", f"W {nazwa}/ są pliki nienależące do roota albo zapisywalne dla innych ({len(zle)}), np. {zle[0]}."))
        else:
            wyniki.append(("OK", f"Pliki w {nazwa}/ należą do roota i nie są zapisywalne dla innych."))
    szablon = ust.katalog_aplikacji / NAZWA_SZABLONU
    try:
        liczba = len(MIEJSCE_NA_STAN.findall(zloz_szablon(szablon)))
        wyniki.append(("OK", "Szablon strony ma miejsce na stan.") if liczba == 1 else ("BŁĄD", f"Szablon strony ma {liczba} miejsc na stan (powinno być jedno)."))
    except (OSError, ValueError):
        wyniki.append(("BŁĄD", f"Brak szablonu strony ({szablon})."))
    wyniki.append(_skrypt_pomiaru(ust))
    wyniki.extend(_korzen_dysku_danych(ust))
    strona = ust.wyjscie / "index.html"
    try:
        wiek = time.time() - strona.stat().st_mtime
        wyniki.append(("OK", f"index.html odświeżony {wiek:.0f} s temu.") if wiek <= _maks_wiek_strony_s(ust) else ("BŁĄD", f"index.html nie był odświeżany od {wiek:.0f} s."))
    except OSError:
        wyniki.append(("BŁĄD", f"Brak pliku {strona}."))
    wyniki.extend(_klucz(ust))
    if ust.serwer_wydaje_polecenia:
        wyniki.extend(_haslo(ust))
    wyniki.extend(_katalog_stanu(ust))
    wyniki.extend(_gniazdo_caddy(ust))
    wyniki.append(_biblioteka_cryptography())
    wyniki.append(_biblioteka_yaml())
    wyniki.extend(_konto_uslugi(k))
    if ust.srodowiska_kod is not None:
        wyniki.append(("OK", f"Kod brokera maszyn: {ust.srodowiska_kod}.") if ust.srodowiska_kod.is_dir() else ("BŁĄD", f"Brak katalogu {ust.srodowiska_kod}."))
    wyniki.extend(_nasluch(k, ust))
    if ust.asystent.wlaczony and ust.serwer_wydaje_polecenia:
        wyniki.extend(_asystent(ust))
    return wyniki


def _maks_wiek_strony_s(ust: Ustawienia) -> int:
    return max(MAKS_WIEK_STRONY_S, 3 * ust.co_ile_s["strona"])


def _klucz(ust: Ustawienia) -> list[tuple[str, str]]:
    try:
        wlasciwosci = ust.klucz_serwerow.stat()
    except FileNotFoundError:
        poziom = "BŁĄD" if ust.sasiedzi else "UWAGA"
        return [(poziom, f"Brak klucza serwerów {ust.klucz_serwerow} (potrzebny do poleceń między serwerami).")]
    except OSError as blad:
        return [("UWAGA", f"Nie można odczytać klucza serwerów: {blad.strerror}.")]
    if wlasciwosci.st_uid != 0:
        return [("BŁĄD", f"Klucz serwerów musi należeć do roota (należy do użytkownika o numerze {wlasciwosci.st_uid}).")]
    if stat.S_IMODE(wlasciwosci.st_mode) != 0o600:
        return [("BŁĄD", f"Klucz serwerów musi mieć prawa 0600 (ma {stat.S_IMODE(wlasciwosci.st_mode):o}).")]
    try:
        tresc = ust.klucz_serwerow.read_text(encoding="utf-8").strip()
    except OSError:
        return [("OK", "Klucz serwerów istnieje, ma prawa 0600 (treści nie można tu sprawdzić bez uprawnień roota).")]
    if not re.fullmatch(r"[0-9a-f]{64}", tresc):
        return [("BŁĄD", "Klucz serwerów ma niepoprawny format (oczekiwano 64 znaków szesnastkowych).")]
    return [("OK", "Klucz serwerów istnieje, ma prawa 0600 i poprawny format.")]


def _haslo(ust: Ustawienia) -> list[tuple[str, str]]:
    mozliwe, powod, _ = Uwierzytelnianie(ust).dostepnosc()
    if mozliwe:
        return [("OK", "Moduł hasła działa i hasło właściciela jest ustawione.")]
    return [("UWAGA", f"Akcje z hasłem są wyłączone: {powod}")]


def _asystent(ust: Ustawienia) -> list[tuple[str, str]]:
    """Asystent AI: konto właściciela z SSH, miejsce Code CLI, konta Claude, mowa Google i programy mowy lokalnej."""
    a = ust.asystent
    wyniki: list[tuple[str, str]] = []
    try:
        konto = pwd.getpwnam(a.uzytkownik)
        wyniki.append(("BŁĄD", f"Konto asystenta {a.uzytkownik} to root (asystent ma pracować na koncie właściciela, nie jako root).") if konto.pw_uid == 0 else ("OK", f"Konto asystenta {a.uzytkownik} istnieje."))
        konfiguracja_ssh = Path(konto.pw_dir) / ".ssh" / "config"
        wyniki.append(("OK", f"Konto asystenta ma konfigurację SSH ({konfiguracja_ssh}).") if konfiguracja_ssh.is_file() else ("UWAGA", f"Konto asystenta nie ma {konfiguracja_ssh}; polecenia na pozostałych serwerach przez SSH mogą nie działać."))
    except KeyError:
        wyniki.append(("BŁĄD", f"Brak konta asystenta {a.uzytkownik} (asystent uruchamia Claude Code na tym koncie)."))
    for opis, plik, poziom in (("Polecenie miejsc Code CLI", a.code_cli, "BŁĄD"), ("Nakładka asystenta", Path(a.program[0]), "BŁĄD")):
        wyniki.append(("OK", f"{opis}: {plik}.") if os.access(plik, os.X_OK) else (poziom, f"{opis} ({plik}) nie istnieje albo nie jest wykonywalny."))
    try:
        miejsce = wczytaj_polecenie_miejsca(a.code_cli, a.miejsce)
        wyniki.append(("OK", f"Miejsce Code CLI {a.miejsce}: program {miejsce.program}, model {miejsce.model or 'domyślny'}, konto {miejsce.konto}.")
                      if miejsce.konto == a.uzytkownik else ("BŁĄD", f"Miejsce Code CLI {a.miejsce} wskazuje konto {miejsce.konto}, a asystent.uzytkownik to {a.uzytkownik}."))
    except BladMiejsca as blad:
        wyniki.append(("BŁĄD", blad.komunikat))
    wyniki.append(("OK", "Jest polecenie systemd-run (jednostki asystenta).") if shutil.which("systemd-run") else ("BŁĄD", "Brak polecenia systemd-run, więc asystent nie uruchomi Claude Code."))
    konta = nazwy_kont(a.tokeny)
    wyniki.append(("OK", f"Konta Claude asystenta: {len(konta)}.") if konta else ("BŁĄD", f"Brak kont Claude w katalogu {a.tokeny} (plik z tokenem na konto)."))
    if a.mowa.wlaczona:
        wyniki.append(("OK", "Klucz Google Cloud do mowy jest czytelny.") if _plik_niepusty(a.mowa.google_klucz) else ("UWAGA", f"Brak klucza Google Cloud ({a.mowa.google_klucz}); mowa działa tylko lokalnie (gorszy głos)."))
        wyniki.append(_ffmpeg(ust))
        wyniki.extend(_programy_mowy(ust))
    return wyniki


def _programy_mowy(ust: Ustawienia) -> list[tuple[str, str]]:
    """Programy zapasowej mowy lokalnej: na tym serwerze albo, przy `asystent.mowa.mowa_serwer`, na sąsiedzie (jedno krótkie połączenie SSH)."""
    m = ust.asystent.mowa
    pozycje = (("Środowisko rozpoznawania mowy", m.python_rozpoznawania), ("Model rozpoznawania mowy", m.model_rozpoznawania),
               ("Program syntezy mowy (Piper)", m.piper), ("Głos syntezy", m.glos))
    if not m.mowa_serwer:
        return [("OK", f"{opis}: {sciezka}.") if sciezka.exists() else ("UWAGA", f"{opis} ({sciezka}) nie istnieje; zapasowa mowa lokalna nie będzie działać.")
                for opis, sciezka in pozycje]
    zdalna = mowa_zdalna(ust)
    if zdalna is None:
        return [("UWAGA", f"Serwer mowy {m.mowa_serwer} nie ma na liście sąsiadów klucza ssh; zapasowa mowa lokalna nie będzie działać.")]
    brakuje = brakujace_pliki(zdalna, [sciezka for _, sciezka in pozycje])
    if brakuje is None:
        return [("UWAGA", f"Nie udało się sprawdzić programów mowy na serwerze {zdalna.serwer} (brak połączenia SSH); zapasowa mowa lokalna może nie działać.")]
    return [("UWAGA", f"{opis} ({sciezka}) nie istnieje na serwerze {zdalna.serwer}; zapasowa mowa lokalna nie będzie działać.") if sciezka in brakuje
            else ("OK", f"{opis} na serwerze {zdalna.serwer}: {sciezka}.") for opis, sciezka in pozycje]


def _ffmpeg(ust: Ustawienia) -> tuple[str, str]:
    """Obecność ffmpeg tam, gdzie zamienia nagrania: na sąsiedzie z `asystent.mowa.ffmpeg_serwer` (krótkie `command -v` przez SSH) albo lokalnie."""
    m = ust.asystent.mowa
    if not m.ffmpeg_serwer:
        return ("OK", "Jest ffmpeg (nagrania do Google).") if shutil.which(m.ffmpeg) else ("UWAGA", f"Brak programu {m.ffmpeg}; rozpoznawanie przez Google nie zadziała.")
    sasiad = ust.sasiad(m.ffmpeg_serwer)
    if sasiad is None or not sasiad.ssh:
        return "UWAGA", f"Serwer ffmpeg {m.ffmpeg_serwer} nie ma na liście sąsiadów klucza ssh; rozpoznawanie przez Google nie zadziała."
    polecenie = ssh_do(sasiad, "command -v " + shlex.quote(m.ffmpeg))
    try:
        wynik = subprocess.run(polecenie, capture_output=True, timeout=LIMIT_SPRAWDZENIA_ZDALNEGO_S, env=SRODOWISKO_POLECEN, stdin=subprocess.DEVNULL, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return "UWAGA", f"Nie udało się sprawdzić ffmpeg na serwerze {m.ffmpeg_serwer} (brak połączenia SSH); rozpoznawanie przez Google może nie działać."
    if wynik.returncode == 0:
        return "OK", f"Jest ffmpeg na serwerze {m.ffmpeg_serwer} (nagrania do Google)."
    if wynik.returncode == 255:
        return "UWAGA", f"Nie udało się sprawdzić ffmpeg na serwerze {m.ffmpeg_serwer} (brak połączenia SSH); rozpoznawanie przez Google może nie działać."
    return "UWAGA", f"Brak programu {m.ffmpeg} na serwerze {m.ffmpeg_serwer}; rozpoznawanie przez Google nie zadziała."


def _plik_niepusty(sciezka: Path) -> bool:
    try:
        return bool(sciezka.read_text(encoding="utf-8").strip())
    except OSError:
        return False
