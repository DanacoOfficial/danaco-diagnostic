"""Tabela procesów z /proc: pamięć (PSS), procesor, grupy cgroup, klasyfikacja i ocena możliwości zakończenia.

Klasyfikacja: zombie (stan Z), sieroty (reguły skryptu danaco-sieroty-ubij), wiszące (stan D w dwóch kolejnych
próbkach), zapomniane (bezczynne procesy prób), zatrzymane (stan T). Z environ procesu czytane są wyłącznie
kilka nazwanych zmiennych; pozostałe wartości są odrzucane od razu po dopasowaniu.
"""

import os
import pwd
import re
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .. import NAZWA_USLUGI, krytyczne
from ..kontekst import Kontekst, bajty_tekst, czas_trwania, iso, zaokraglij
from ..oczyszczanie import oczysc_polecenie
from ..uwierzytelnianie import BladAkcji

JEDNOSTKA_DIAGNOSTYKI = f"{NAZWA_USLUGI}.service"
CLK_TCK = os.sysconf("SC_CLK_TCK")
PF_KTHREAD = 0x00200000
ZMIENNE_SRODOWISKA = (
    b"CLAUDE_PID", b"CLAUDECODE", b"CLAUDE_CODE_SESSION_NAME", b"CLAUDE_CODE_SESSION_ID", b"DANACO_SESSION", b"DANACO_KEEP", b"SSH_CONNECTION",
    b"CLAUDE_CONFIG_DIR",
)
# Program sesji Claude Code: uruchamiacz aplikacji (`~/.claude/remote/ccd-cli/<wersja>`), instalacja `claude-code`, program `claude` albo Code CLI
# aplikacji z dowiązania `code-cli/bin/claude-<miejsce>` (np. claude-produkcja) lub z pliku wersji. Wzorzec dopasowuje `czy_claude` do jednego
# członu polecenia (program albo skrypt interpretera), nigdy do całego wiersza poleceń: `tail -f /var/log/claude` nie jest sesją (A03-04, D-51).
WZOR_PROGRAMU_CLAUDE = re.compile(r"(/\.claude/remote/ccd-cli/|/claude-code/|(^|/)claude$|^\S*/code-cli/(bin/claude-[a-z0-9-]+|wersje/[^/ ]+/claude)$)")
PROGRAM_SANDBOXU = "bwrap"
WZOR_KONTENERA = re.compile(r"docker-([0-9a-f]{64})\.scope")
WZOR_WERSJI = re.compile(r"^\d+(\.\d+)+(-[0-9a-f]+)?$")
INTERPRETERY = re.compile(r"^(python[0-9.]*|node|nodejs|bash|sh|dash|ruby|perl|php|java)$")
# Od najnowszej migawki: pierwsza sprzed co najmniej 9 minut daje okno blisko 10 minut (patrz `_srednie_cpu_10min`).
MIN_OKNO_SREDNIEJ_CPU_S = 540
PRZERWA_MIGAWEK_S = 55
# Migawek tików procesora co ok. minutę wystarcza na okno 10 minut z zapasem; każda to słownik wszystkich procesów.
LICZBA_MIGAWEK = 14
# Pliki /proc są małe; limit odczytu chroni przed nieoczekiwanie dużym plikiem (np. cmdline procesu z ogromnymi argumentami).
MAKS_ODCZYT_PROC_B = 1 << 16
LIMIT_NAJWIEKSZYCH = 30
LIMIT_NAJWIECEJ_CPU = 10
LIMIT_GRUP = 40
MAKS_POLECENIE_PELNE = 1000
MAKS_KATALOG_ROBOCZY = 4096
LIMIT_PROCESOW_GRUPY = 5


@dataclass(slots=True)
class Proces:
    pid: int
    ppid: int
    start: str
    stan: str
    uid: int
    uzytkownik: str
    comm: str
    argv: list[str]
    jadro: bool
    cgroup: str
    cwd: str | None
    watki: int
    ticki: int
    start_s: float
    ns_pid: int | None
    claude: bool = False
    pss_b: int = 0
    swap_b: int = 0
    cpu_proc: float | None = None
    cpu_10min: float | None = None
    rodzaj_grupy: str = "inne"
    klucz_grupy: str = ""
    nazwa_grupy: str = ""
    nazwa: str = ""
    polecenie: str = ""
    powody: dict[str, str] = field(default_factory=dict)


@dataclass
class Ocena:
    """Ocena zakończenia procesu: `niemozliwe` ma tylko to, czego sygnał nie dosięgnie (wątek jądra, proces zakończony); każdy inny proces
    wolno zakończyć. `krytycznosc` to rodzaj obiektu krytycznego dla serwera, a `skutek` zdanie o tym, co się stanie (do okna potwierdzenia)."""

    niemozliwe: str | None
    skutek: str | None
    ryzyko: str
    rodzaj_niemozliwosci: str | None = None
    krytycznosc: str | None = None

    @property
    def dozwolone(self) -> bool:
        return self.niemozliwe is None


class StanProcesow:
    """Pamięć między próbkami: liczniki procesora, migawki do średniej z 10 minut, stany D, zmienne środowiska.

    `migawki` to niezmienna krotka podmieniana w całości (`_migawka_procesora`): czyta ją także wątek akcji, a iteracja po kolekcji
    mutowanej przez próbkę kończyłaby się `RuntimeError` (A03-06)."""

    def __init__(self) -> None:
        self.ticki: dict[tuple[int, str], tuple[float, int]] = {}
        self.migawki: tuple[tuple[float, dict[tuple[int, str], int]], ...] = ()
        # Proces w stanie D: od kiedy trwa bez postępu (zegar monotoniczny) i licznik postępu z ostatniej próbki.
        self.stan_d: dict[tuple[int, str], tuple[float, int]] = {}
        self.zmienne: dict[tuple[int, str], dict[str, str]] = {}
        self.ostatnie_powody: dict[tuple[int, str], dict[str, str]] = {}
        self.ostatnie_cpu_10min: dict[tuple[int, str], float] = {}


MIN_CZAS_STANU_D_S = 60.0


def _klucz(p: Proces) -> tuple[int, str]:
    return (p.pid, p.start)


def _odczytaj(sciezka: Path, limit: int = MAKS_ODCZYT_PROC_B) -> bytes | None:
    try:
        with open(sciezka, "rb") as plik:
            return plik.read(limit)
    except OSError:
        return None


def _rozbierz_stat(tekst: str) -> dict[str, Any] | None:
    otwarcie, zamkniecie = tekst.find("("), tekst.rfind(")")
    if otwarcie < 0 or zamkniecie < otwarcie:
        return None
    pola = tekst[zamkniecie + 2:].split()
    if len(pola) < 20:
        return None
    return {
        "comm": tekst[otwarcie + 1:zamkniecie], "stan": pola[0], "ppid": int(pola[1]), "flagi": int(pola[6]),
        "ticki": int(pola[11]) + int(pola[12]), "watki": int(pola[17]), "start": pola[19],
    }


def _rozbierz_status(tekst: str) -> tuple[int, int | None]:
    uid, ns_pid = 0, None
    for wiersz in tekst.splitlines():
        if wiersz.startswith("Uid:"):
            uid = int(wiersz.split()[1])
        elif wiersz.startswith("NSpid:"):
            ns_pid = int(wiersz.split()[-1])
    return uid, ns_pid


def _rozbierz_smaps(tekst: str) -> tuple[int, int]:
    pss = swap = 0
    for wiersz in tekst.splitlines():
        if wiersz.startswith("Pss:"):
            pss = int(wiersz.split()[1]) * 1024
        elif wiersz.startswith("SwapPss:"):
            swap = int(wiersz.split()[1]) * 1024
    return pss, swap


def _nazwa_uzytkownika(uid: int, pamiec: dict[int, str]) -> str:
    if uid not in pamiec:
        try:
            pamiec[uid] = pwd.getpwuid(uid).pw_name
        except KeyError:
            pamiec[uid] = str(uid)
    return pamiec[uid]


def _skrypt_interpretera(argv: list[str]) -> str | None:
    """Skrypt uruchamiany przez interpreter (`python3 skrypt.py`, `node /opt/x/cli.js`): pierwszy argument niebędący opcją."""
    return next((argument for argument in argv[1:] if not argument.startswith("-")), None)


def czy_claude(argv: list[str]) -> bool:
    """Czy polecenie uruchamia Claude Code: wzorzec `WZOR_PROGRAMU_CLAUDE` dopasowany do programu (`argv[0]`), a dla interpreterów do jego
    skryptu; ścieżka Claude w zwykłym argumencie innego programu (`tail -f /var/log/claude`) nie robi z niego sesji."""
    if not argv or not argv[0]:
        return False
    program = argv[0]
    if WZOR_PROGRAMU_CLAUDE.search(program):
        return True
    nazwa = program.rstrip("/").rsplit("/", 1)[-1]
    if nazwa == PROGRAM_SANDBOXU:
        # Sandbox (`bwrap ... -- claude ...`) jest częścią łańcucha sesji: polecenie uruchamiane pod nim to wszystko po `--`.
        return "--" in argv and czy_claude(argv[argv.index("--") + 1:])
    if INTERPRETERY.match(nazwa):
        skrypt = _skrypt_interpretera(argv)
        return skrypt is not None and WZOR_PROGRAMU_CLAUDE.search(skrypt) is not None
    return False


def nazwa_procesu(comm: str, argv: list[str]) -> str:
    """Czytelna nazwa: program z polecenia (comm bywa obcięte do 15 znaków), dla interpreterów ze skryptem."""
    if not argv or not argv[0]:
        return comm
    pierwszy = argv[0]
    if " " in pierwszy or ":" in pierwszy:
        slowo = re.split(r"[ :]", pierwszy, maxsplit=1)[0].rsplit("/", 1)[-1]
        return slowo or comm
    czesci = pierwszy.rstrip("/").rsplit("/", 2)
    program = czesci[-1]
    if WZOR_WERSJI.match(program) and len(czesci) >= 2:
        return f"{czesci[-2]}/{program}"
    if INTERPRETERY.match(program):
        argumenty = argv[1:]
        for i, argument in enumerate(argumenty):
            if argument == "-m" and i + 1 < len(argumenty):
                return f"{program} -m {argumenty[i + 1]}"
            if argument in ("-c", "-e"):
                return program
            if not argument.startswith("-"):
                skrypt = argument.rstrip("/").rsplit("/", 2)
                if len(skrypt) >= 2 and WZOR_WERSJI.match(skrypt[-1]):
                    return f"{skrypt[-2]}/{skrypt[-1]}"
                return f"{program} {argument.rsplit('/', 1)[-1]}"
    return program or comm


def _grupa(cgroup: str, jadro: bool, uzytkownik: str, nazwy_kontenerow: dict[str, str]) -> tuple[str, str, str]:
    """(rodzaj, klucz, nazwa) grupy pamięci wynikającej ze ścieżki cgroup procesu."""
    if jadro:
        return "jadro", "jadro", "wątki jądra"
    kontener = WZOR_KONTENERA.search(cgroup)
    if kontener:
        identyfikator = kontener.group(1)
        nazwa = nazwy_kontenerow.get(identyfikator)
        if nazwa is None:
            return "kontener", identyfikator, f"kontener {identyfikator[:12]}"
        rodzaj = "maszyna" if nazwa.startswith("srodowisko-") else "kontener"
        return rodzaj, identyfikator, f"{'maszyna' if rodzaj == 'maszyna' else 'kontener'} {nazwa}"
    skladniki = [s for s in cgroup.split("/") if s]
    if not skladniki:
        return "inne", "/", "korzeń cgroup"
    uzytkownika = next((i for i, s in enumerate(skladniki) if re.fullmatch(r"user@\d+\.service", s)), None)
    if uzytkownika is not None:
        dalej = [s for s in skladniki[uzytkownika + 1:] if s.endswith((".service", ".scope")) and s != "init.scope"]
        nazwa = dalej[-1] if dalej else skladniki[uzytkownika]
        return "uzytkownik", nazwa, f"{nazwa} ({uzytkownik})"
    sesja = next((s for s in skladniki if re.fullmatch(r"session-\w+\.scope", s)), None)
    if sesja:
        return "sesja", sesja, f"{sesja} ({uzytkownik})"
    uslugi = [s for s in skladniki if s.endswith(".service")]
    if uslugi:
        return "usluga", uslugi[-1], uslugi[-1]
    zakresy = [s for s in skladniki if s.endswith(".scope")]
    nazwa = zakresy[-1] if zakresy else skladniki[-1]
    return "inne", nazwa, nazwa


def jednostka_cgroup(cgroup: str) -> str | None:
    """Usługa (.service), do której należy proces: najgłębsza jednostka ścieżki cgroup, o ile jest usługą.

    Zakres (.scope) w menedżerze użytkownika, np. przeglądarka w app.slice, nie jest częścią user@UID.service;
    init.scope to sam menedżer, więc do niej należy.
    """
    jednostki = [s for s in cgroup.split("/") if s.endswith((".service", ".scope")) and s != "init.scope"]
    return jednostki[-1] if jednostki and jednostki[-1].endswith(".service") else None


def odczytaj_proces(k: Kontekst, pid: int, czas_rozruchu: float, uzytkownicy: dict[int, str], z_pamiecia: bool) -> Proces | None:
    katalog = k.proc / str(pid)
    surowy_stat = _odczytaj(katalog / "stat")
    if surowy_stat is None:
        return None
    stat = _rozbierz_stat(surowy_stat.decode("utf-8", errors="replace"))
    surowy_status = _odczytaj(katalog / "status")
    if stat is None or surowy_status is None:
        return None
    uid, ns_pid = _rozbierz_status(surowy_status.decode("utf-8", errors="replace"))
    jadro = bool(stat["flagi"] & PF_KTHREAD)
    surowe_polecenie = _odczytaj(katalog / "cmdline") or b""
    argv = [a.decode("utf-8", errors="replace") for a in surowe_polecenie.split(b"\0") if a]
    surowy_cgroup = _odczytaj(katalog / "cgroup", 4096)
    cgroup = ""
    if surowy_cgroup:
        cgroup = surowy_cgroup.decode("utf-8", errors="replace").strip().rpartition("::")[2].split("\n")[0]
    try:
        cwd = os.readlink(katalog / "cwd")
    except OSError:
        cwd = None
    proces = Proces(
        pid=pid, ppid=stat["ppid"], start=stat["start"], stan=stat["stan"], uid=uid,
        uzytkownik=_nazwa_uzytkownika(uid, uzytkownicy), comm=stat["comm"], argv=argv, jadro=jadro, cgroup=cgroup,
        cwd=cwd, watki=stat["watki"], ticki=stat["ticki"], start_s=czas_rozruchu + int(stat["start"]) / CLK_TCK,
        ns_pid=ns_pid,
    )
    if z_pamiecia and not jadro and proces.stan != "Z":
        smaps = _odczytaj(katalog / "smaps_rollup", 4096)
        if smaps:
            proces.pss_b, proces.swap_b = _rozbierz_smaps(smaps.decode("utf-8", errors="replace"))
    proces.claude = czy_claude(argv)
    proces.nazwa = nazwa_procesu(proces.comm, argv) if argv else proces.comm
    proces.polecenie = oczysc_polecenie(argv) if argv else f"[{proces.comm}]"
    return proces


def czas_rozruchu_s(k: Kontekst) -> float:
    for wiersz in (k.proc / "stat").read_text(encoding="utf-8").splitlines():
        if wiersz.startswith("btime "):
            return float(wiersz.split()[1])
    raise OSError("brak btime w /proc/stat")


def sprawdz_tozsamosc(k: Kontekst, pid: int, start: str) -> None:
    """Czy numer `pid` nadal należy do procesu, który właściciel widział na liście (`start` to pole 22 z `/proc/<pid>/stat`, czyli tyknięcia
    od rozruchu, w tych samych jednostkach co w stanie). Odczyt jest świeży i dotyczy jednego numeru, a nie całej tabeli procesów, więc
    nie zależy od wieku stanu na stronie ani od tego, jak długo trwa zebranie wszystkich procesów. Dwa różne powody odmowy: procesu nie ma
    (zakończył się sam) albo numer dostał inny program (ten z listy już się zakończył)."""
    surowy = _odczytaj(k.proc / str(pid) / "stat")
    stat = _rozbierz_stat(surowy.decode("utf-8", errors="replace")) if surowy is not None else None
    if stat is None:
        raise BladAkcji("proces-zakonczony", f"Proces {pid} już nie istnieje: zakończył się sam, więc nie trzeba go kończyć. Lista procesów odświeży się teraz.")
    if stat["start"] != start:
        uruchomiony = czas_rozruchu_s(k) + int(stat["start"]) / CLK_TCK
        raise BladAkcji(
            "numer-przejety",
            f"Proces, który widziałeś na liście pod numerem {pid}, już się zakończył, a jego numer dostał inny program: {stat['comm']}, uruchomiony "
            f"{czas_trwania(max(k.teraz_unix() - uruchomiony, 0))} temu. Nic nie zostało zakończone. Lista procesów odświeży się teraz.",
        )


def odczytaj_tabele(k: Kontekst, z_pamiecia: bool = True) -> list[Proces]:
    """Wszystkie procesy widoczne w /proc; proces, który zniknął w trakcie odczytu, jest pomijany."""
    czas_rozruchu = czas_rozruchu_s(k)
    uzytkownicy: dict[int, str] = {}
    tabela = []
    for nazwa in os.listdir(k.proc):
        if not nazwa.isdigit():
            continue
        proces = odczytaj_proces(k, int(nazwa), czas_rozruchu, uzytkownicy, z_pamiecia)
        if proces is not None:
            tabela.append(proces)
    for proces in tabela:
        proces.rodzaj_grupy, proces.klucz_grupy, proces.nazwa_grupy = _grupa(
            proces.cgroup, proces.jadro, proces.uzytkownik, k.nazwy_kontenerow,
        )
    return tabela


def numer_z_tekstu(tekst: str | None) -> int | None:
    """PID z tekstu spod kontroli procesu (zmienna środowiska, argument): tylko cyfry ASCII, bo `isdigit()` przepuszcza też np. „²”, a `int()` ich nie zna."""
    return int(tekst) if tekst and tekst.isascii() and tekst.isdigit() and len(tekst) <= 10 else None


def zmienne_procesu(k: Kontekst, p: Proces) -> dict[str, str]:
    """Nazwane zmienne środowiska procesu (reszta environ jest odrzucana); wynik zapamiętany do końca procesu."""
    stan = k.pamiec("procesy", StanProcesow)
    klucz = _klucz(p)
    if klucz in stan.zmienne:
        return stan.zmienne[klucz]
    zmienne: dict[str, str] = {}
    surowe = _odczytaj(k.proc / str(p.pid) / "environ", 1 << 20)
    for wpis in (surowe or b"").split(b"\0"):
        nazwa, _, wartosc = wpis.partition(b"=")
        if nazwa in ZMIENNE_SRODOWISKA:
            zmienne[nazwa.decode()] = wartosc.decode("utf-8", errors="replace")[:200]
    stan.zmienne[klucz] = zmienne
    return zmienne


def _przestrzen_pid(k: Kontekst, pid: int) -> str | None:
    try:
        return os.readlink(k.proc / str(pid) / "ns" / "pid")
    except OSError:
        return None


def _przodek_claude(p: Proces, po_pid: dict[int, Proces]) -> bool:
    biezacy = po_pid.get(p.ppid)
    for _ in range(64):
        if biezacy is None or biezacy.pid <= 1:
            return False
        if biezacy.claude:
            return True
        biezacy = po_pid.get(biezacy.ppid)
    return False


def _znajdz_sieroty(k: Kontekst, tabela: list[Proces], po_pid: dict[int, Proces]) -> dict[int, str]:
    """Reguły danaco-sieroty-ubij: katalog roboczy usunięty albo w koszu; właściciel (sesja Claude) już nie działa."""
    przestrzen_hosta = _przestrzen_pid(k, 1)
    prefiks_kosza = str(k.ustawienia.kosz).rstrip("/") + "/"
    sieroty: dict[int, str] = {}
    for p in tabela:
        if p.jadro or p.stan == "Z" or ".service" in p.cgroup or ".scope" not in p.cgroup or p.cwd is None:
            continue
        if p.cwd.endswith(" (deleted)") or p.cwd.startswith(prefiks_kosza):
            sieroty[p.pid] = "Katalog roboczy procesu został usunięty albo przeniesiony do kosza."
            continue
        if przestrzen_hosta is None or _przestrzen_pid(k, p.pid) != przestrzen_hosta:
            continue
        zmienne = zmienne_procesu(k, p)
        if zmienne.get("DANACO_KEEP") == "1":
            continue
        numer = numer_z_tekstu(zmienne.get("CLAUDE_PID"))
        if numer is not None:
            if numer == p.pid:
                continue
            sesja = po_pid.get(numer)
            if sesja is not None and sesja.claude and int(sesja.start) <= int(p.start):
                continue
            sieroty[p.pid] = f"Sesja Claude Code, która uruchomiła ten proces (PID {numer}), już się zakończyła."
        elif zmienne.get("CLAUDECODE") == "1":
            if p.claude or _przodek_claude(p, po_pid):
                continue
            sieroty[p.pid] = "Proces uruchomiła sesja Claude Code, która już się zakończyła."
    return sieroty


def _srednie_cpu_10min(p: Proces, teraz: float, stan: StanProcesow) -> float | None:
    # Od najnowszej: pierwsza migawka sprzed co najmniej 9 minut daje okno blisko 10 minut (od najstarszej wychodziłoby do 13 minut, co rozmywałoby
    # krótką pracę procesu, a od tej średniej zależy uznanie sesji Claude za bezczynną).
    for czas, ticki in reversed(stan.migawki):
        if teraz - czas >= MIN_OKNO_SREDNIEJ_CPU_S:
            poprzednie = ticki.get(_klucz(p))
            if poprzednie is None or teraz <= czas:
                return None
            return 100.0 * (p.ticki - poprzednie) / (CLK_TCK * (teraz - czas))
    return None


def _znajdz_zapomniane(k: Kontekst, tabela: list[Proces], po_pid: dict[int, Proces], wykluczone: set[int]) -> dict[int, str]:
    ustawienia = k.ustawienia.zapomniane
    wzorce = [re.compile(rf"(?<![\w.-])(?:{w})(?![\w-])") for w in ustawienia.wzorce]
    zapomniane: dict[int, str] = {}
    for p in tabela:
        if p.jadro or p.stan == "Z" or p.pid in wykluczone or ".service" in p.cgroup or ".scope" not in p.cgroup:
            continue
        # Kontenery i maszyny też mają cgroup .scope, ale prowadzi je Docker albo broker stref;
        # ich bezczynny proces nie jest pozostałością po próbie.
        if p.rodzaj_grupy in ("kontener", "maszyna"):
            continue
        wiek = k.teraz_unix() - p.start_s
        if wiek < ustawienia.wiek_min_h * 3600 or p.cpu_10min is None or p.cpu_10min > ustawienia.cpu_maks_proc:
            continue
        rodzic = po_pid.get(p.ppid)
        if p.claude or (rodzic is not None and rodzic.claude) or "mcp" in p.polecenie.lower():
            continue
        tekst = f"{p.comm} {' '.join(p.argv)}"
        if any(w.search(tekst) for w in wzorce):
            procesor = f"{p.cpu_10min:.1f}".replace(".", ",")
            zapomniane[p.pid] = (
                f"Działa od {czas_trwania(wiek)} i prawie nie używa procesora ({procesor}% przez ostatnie 10 minut) "
                "— wygląda na pozostałość po próbach."
            )
    return zapomniane


def _migawka_procesora(tabela: list[Proces], stan: StanProcesow) -> None:
    """Liczy procesor z różnicy tików i co minutę zapisuje migawkę do średniej z 10 minut."""
    teraz = time.monotonic()
    nowe: dict[tuple[int, str], tuple[float, int]] = {}
    for p in tabela:
        klucz = _klucz(p)
        poprzedni = stan.ticki.get(klucz)
        if poprzedni is not None and teraz > poprzedni[0]:
            p.cpu_proc = 100.0 * (p.ticki - poprzedni[1]) / (CLK_TCK * (teraz - poprzedni[0]))
        nowe[klucz] = (teraz, p.ticki)
    stan.ticki = nowe
    for p in tabela:
        p.cpu_10min = _srednie_cpu_10min(p, teraz, stan)
    if not stan.migawki or teraz - stan.migawki[-1][0] >= PRZERWA_MIGAWEK_S:
        # Nowa krotka zamiast dopisania do wspólnej kolekcji: wątek akcji czyta `migawki` bez blokady (A03-06).
        stan.migawki = (*stan.migawki[-(LICZBA_MIGAWEK - 1):], (teraz, {klucz: ticki for klucz, (_, ticki) in nowe.items()}))


def czy_wlasna_usluga(p: Proces, po_pid: dict[int, Proces], wlasny_pid: int) -> bool:
    """Czy proces jest tą usługą albo jej przodkiem (np. systemd-run, powłoka): zakończenie takiego procesu wyłącza usługę. Potomek usługi
    (terminal, program uruchomiony przez stronę) nią nie jest: jego zakończenie niczego nie wyłącza."""
    if p.pid == wlasny_pid:
        return True
    wlasny = po_pid.get(wlasny_pid)
    for _ in range(64):
        if wlasny is None or wlasny.pid <= 1:
            break
        if wlasny.pid == p.pid:
            return True
        wlasny = po_pid.get(wlasny.ppid)
    return False


def _krytycznosc_procesu(k: Kontekst, p: Proces, po_pid: dict[int, Proces], jednostka: str | None) -> tuple[str, str] | None:
    """(rodzaj, zdanie skutku) dla procesu, którego zakończenie ma poważne skutki dla serwera, albo None dla zwykłego procesu."""
    if p.pid == 1:
        return "pierwszy-proces", (
            "To systemd (PID 1), menedżer całego systemu. System może zignorować sygnał zakończenia albo uruchomić menedżera od nowa, "
            "a przy błędzie zatrzyma zarządzanie wszystkimi usługami i wymusi ponowne uruchomienie serwera."
        )
    if czy_wlasna_usluga(p, po_pid, os.getpid()) or (jednostka == JEDNOSTKA_DIAGNOSTYKI and rola_procesu(p, po_pid) == "glowny-uslugi"):
        return "diagnostyka", (
            "To usługa diagnostyki albo proces, od którego ona zależy. Strona diagnostyki tego serwera przestanie działać do ponownego uruchomienia usługi "
            "(z tej strony nie da się jej wtedy uruchomić; zrobisz to z diagnostyki innego serwera Danaco albo na konsoli)."
        )
    if p.nazwa == "sshd" or p.comm == "sshd":
        wpis = krytyczne.usluga("ssh.service")
        if wpis is not None:
            return "ssh", (wpis.proces_czesc or wpis.proces_glowny) if p.ppid != 1 else wpis.proces_glowny
    wpis = krytyczne.usluga(jednostka)
    if wpis is not None:
        rola = rola_procesu(p, po_pid)
        if rola == "glowny-uslugi":
            return "usluga-krytyczna", wpis.proces_glowny
        if wpis.proces_czesc is not None:
            return "usluga-krytyczna", wpis.proces_czesc
    if p.claude and k.czy_sesja_aktywna(p):
        return "sesja-aktywna", (
            "To sesja Claude Code, w której ostatnio trwała praca. Zakończenie przerwie tę pracę (odpowiedź i polecenia, które sesja wykonuje); "
            "rozmowa zostaje zapisana na dysku i można ją wznowić."
        )
    return None


def ocen_zakonczenie(k: Kontekst, p: Proces, po_pid: dict[int, Proces]) -> Ocena:
    """Co się stanie po zakończeniu procesu i jakie to ryzyko (niskie/średnie/wysokie). Wolno zakończyć każdy proces, któremu sygnał
    w ogóle coś zrobi; proces krytyczny dla serwera dostaje opis skutku, który okno potwierdzenia pokazuje przed zakończeniem."""
    if p.jadro or p.pid == 2:
        return Ocena("To wątek jądra systemu, a nie zwykły program — sygnał go nie dosięgnie, więc nie da się go zakończyć.", None, "wysokie", "watek-jadra")
    if p.stan == "Z":
        return Ocena(
            "Ten proces już zakończył pracę (zombie), więc nie ma czego zamykać. Wpis zniknie z listy po zakończeniu "
            "programu nadrzędnego, który go uruchomił.",
            None, "niskie", "zombie",
        )
    jednostka = jednostka_cgroup(p.cgroup)
    # Ocena bywa liczona poza procesem usługi (polecenie `stan`, akcja zlecona przez SSH),
    # dlatego usługę rozpoznaje także jej jednostka.
    krytyczny = _krytycznosc_procesu(k, p, po_pid, jednostka)
    if krytyczny is not None:
        return Ocena(None, krytyczny[1], "wysokie", krytycznosc=krytyczny[0])
    skutek, ryzyko = _skutek_i_ryzyko(p, po_pid, jednostka)
    if p.stan == "D" or "wiszacy" in p.powody:
        skutek = (skutek + " " if skutek else "") + (
            "Proces czeka na dysk lub urządzenie (stan D): sygnał zadziała dopiero wtedy, gdy oczekiwanie się skończy, więc zakończenie może potrwać."
        )
        ryzyko = "srednie" if ryzyko == "niskie" else ryzyko
    return Ocena(None, skutek, ryzyko)


def rola_procesu(p: Proces, po_pid: dict[int, Proces]) -> str:
    """Rola procesu w swojej grupie: główny proces usługi, kontenera lub maszyny, ich część, sesja Claude, proces zbędny."""
    if p.rodzaj_grupy in ("kontener", "maszyna") and p.ns_pid == 1:
        return "glowny-maszyny" if p.rodzaj_grupy == "maszyna" else "glowny-kontenera"
    if jednostka_cgroup(p.cgroup) is not None:
        rodzic = po_pid.get(p.ppid)
        return "glowny-uslugi" if rodzic is not None and rodzic.pid == 1 else "czesc-uslugi"
    if p.rodzaj_grupy in ("kontener", "maszyna"):
        return "w-maszynie" if p.rodzaj_grupy == "maszyna" else "w-kontenerze"
    if p.claude:
        return "sesja-claude"
    if "sierota" in p.powody or "zapomniany" in p.powody or "zatrzymany" in p.powody:
        return "zbedny"
    return "zwykly"


def _skutek_i_ryzyko(p: Proces, po_pid: dict[int, Proces], jednostka: str | None) -> tuple[str | None, str]:
    rola = rola_procesu(p, po_pid)
    if rola in ("glowny-kontenera", "glowny-maszyny"):
        nazwa = p.nazwa_grupy.split(" ", 1)[-1]
        if rola == "glowny-maszyny":
            return f"To główny proces maszyny wirtualnej {nazwa} — jego zakończenie zatrzyma maszynę wraz z jej sesją.", "wysokie"
        return f"To główny proces kontenera {nazwa} — jego zakończenie zatrzyma cały kontener.", "wysokie"
    if jednostka is not None:
        if rola == "glowny-uslugi":
            return (
                (
                    f"To główny proces usługi {jednostka} — po jego zakończeniu usługa przestanie działać. System uruchomi ją "
                    "ponownie sam tylko wtedy, gdy ma to ustawione."
                ),
                "wysokie",
            )
        return f"Proces należy do usługi {jednostka} — usługa może działać dalej bez niego albo przestać działać poprawnie.", "srednie"
    if p.rodzaj_grupy in ("kontener", "maszyna"):
        nazwa = p.nazwa_grupy.split(" ", 1)[-1]
        gdzie = f"kontenerze {nazwa}" if p.rodzaj_grupy == "kontener" else f"maszynie wirtualnej {nazwa}"
        return f"Proces działa w {gdzie} — program w środku może przestać działać poprawnie.", "srednie"
    if p.claude:
        return "To sesja Claude Code, w której od dawna nic się nie dzieje — rozmowę można później wznowić z zapisu.", "srednie"
    if "sierota" in p.powody or "zapomniany" in p.powody or "zatrzymany" in p.powody:
        return None, "niskie"
    return None, "srednie"


def zakoncz_dozwolone(ocena: Ocena, _: Proces) -> list[str]:
    """Akcje procesu na stronie: zakończenie, gdy ocena na nie pozwala (proces nie wpływa na listę, zostaje w sygnaturze dla wywołań)."""
    return ["zakoncz-proces"] if ocena.dozwolone else []


def _katalog_roboczy(cwd: str | None) -> str | None:
    if cwd is None:
        return None
    return cwd if len(cwd) <= MAKS_KATALOG_ROBOCZY else cwd[: MAKS_KATALOG_ROBOCZY - 1] + "…"


def do_slownika(k: Kontekst, p: Proces, po_pid: dict[int, Proces]) -> dict[str, Any]:
    ocena = ocen_zakonczenie(k, p, po_pid)
    if not k.potomne and po_pid:
        k.potomne = dict(Counter(x.ppid for x in po_pid.values()))
    rodzic = po_pid.get(p.ppid)
    return {
        "pid": p.pid, "start": p.start, "uzytkownik": p.uzytkownik, "nazwa": p.nazwa, "polecenie": p.polecenie,
        "stan": p.stan, "od": iso(p.start_s), "wiek_s": int(max(k.teraz_unix() - p.start_s, 0)),
        "cpu_proc": zaokraglij(p.cpu_proc), "pamiec_b": p.pss_b, "swap_b": p.swap_b, "grupa": p.nazwa_grupy,
        "powod": next(iter(p.powody.values()), None), "skutek": ocena.skutek, "akcje": zakoncz_dozwolone(ocena, p),
        "krytyczny": ocena.krytycznosc is not None, "krytyczny_rodzaj": ocena.krytycznosc, "niemozliwe": ocena.niemozliwe, "ryzyko": ocena.ryzyko,
        "niemozliwe_rodzaj": ocena.rodzaj_niemozliwosci, "rola": "zwykly" if p.jadro else rola_procesu(p, po_pid),
        "polecenie_pelne": oczysc_polecenie(p.argv, MAKS_POLECENIE_PELNE) if p.argv else p.polecenie,
        "katalog_roboczy": _katalog_roboczy(p.cwd), "ppid": p.ppid, "rodzic_nazwa": rodzic.nazwa if rodzic is not None else None,
        "watki": p.watki, "potomne": k.potomne.get(p.pid, 0), "cpu_10min_proc": zaokraglij(p.cpu_10min),
    }


def _procesy_grupy(czlonkowie: list[Proces]) -> list[dict[str, Any]]:
    """Do pięciu największych procesów grupy pamięci (bez zakończonych), do strony szczegółów grupy."""
    zywi = sorted((p for p in czlonkowie if p.stan != "Z"), key=lambda p: p.pss_b + p.swap_b, reverse=True)
    return [
        {"pid": p.pid, "start": p.start, "nazwa": p.nazwa, "pamiec_b": p.pss_b, "swap_b": p.swap_b, "cpu_proc": zaokraglij(p.cpu_proc)}
        for p in zywi[:LIMIT_PROCESOW_GRUPY]
    ]


def _uwaga_grupy(czlonkowie: list[Proces]) -> str | None:
    uwagi = []
    for kategoria, opis in (("sierota", "pozostawione po sesjach"), ("zapomniany", "bezczynne po próbach"), ("zatrzymany", "wstrzymane")):
        wybrane = [p for p in czlonkowie if kategoria in p.powody]
        if wybrane:
            uwagi.append(f"{opis}: {len(wybrane)} ({bajty_tekst(sum(p.pss_b for p in wybrane))})")
    zombie = sum(1 for p in czlonkowie if p.stan == "Z")
    if zombie:
        uwagi.append(f"zakończone, nieodebrane (zombie): {zombie}")
    wynik = ("Procesy do przejrzenia — " + "; ".join(uwagi) + ".") if uwagi else ""
    swap = sum(p.swap_b for p in czlonkowie)
    if swap >= 1 << 30 and swap > sum(p.pss_b for p in czlonkowie):
        wynik = (wynik + " " if wynik else "") + (
            f"Większość danych tej grupy ({bajty_tekst(swap)}) system przeniósł z pamięci RAM na dysk (do swapu), "
            "bo dawno ich nie używała."
        )
    return wynik or None


def _grupy(k: Kontekst, tabela: list[Proces]) -> list[dict[str, Any]]:
    zbiory: dict[tuple[str, str], list[Proces]] = {}
    for p in tabela:
        zbiory.setdefault((p.rodzaj_grupy, p.klucz_grupy), []).append(p)
    grupy: list[dict[str, Any]] = []
    k.pamiec_grup = {}
    for (rodzaj, klucz), czlonkowie in zbiory.items():
        pamiec = sum(p.pss_b for p in czlonkowie)
        swap = sum(p.swap_b for p in czlonkowie)
        k.pamiec_grup[(rodzaj, klucz)] = {"pamiec_b": pamiec, "swap_b": swap, "procesy": len(czlonkowie)}
        if rodzaj == "jadro":
            continue
        grupy.append({
            "nazwa": czlonkowie[0].nazwa_grupy, "rodzaj": rodzaj, "pamiec_b": pamiec, "swap_b": swap,
            "procesy": len(czlonkowie), "uwaga": _uwaga_grupy(czlonkowie), "procesy_lista": _procesy_grupy(czlonkowie),
        })
    grupy.sort(key=lambda g: g["pamiec_b"] + g["swap_b"], reverse=True)
    return grupy[:LIMIT_GRUP]


def klasyfikuj_podstawowo(k: Kontekst, tabela: list[Proces], po_pid: dict[int, Proces]) -> None:
    """Zatrzymane (stan T) i sieroty: klasyfikacja niewymagająca historii próbek."""
    for p in tabela:
        if p.stan == "T":
            p.powody["zatrzymany"] = "Proces został wstrzymany (stan T) i nic nie robi, dopóki ktoś go nie wznowi."
    for pid, powod in _znajdz_sieroty(k, tabela, po_pid).items():
        po_pid[pid].powody["sierota"] = powod


def zastosuj_ostatnie_powody(k: Kontekst, tabela: list[Proces]) -> None:
    """Dopisuje procesom wyniki ostatniej pełnej próbki, których nie da się policzyć od zera: klasyfikacje (np.
    „zapomniany”) i średnie użycie procesora z 10 minut, od którego zależy ocena aktywności sesji Claude Code."""
    stan = k.pamiec("procesy", StanProcesow)
    for p in tabela:
        klucz = _klucz(p)
        for kategoria, powod in stan.ostatnie_powody.get(klucz, {}).items():
            p.powody.setdefault(kategoria, powod)
        if p.cpu_10min is None:
            p.cpu_10min = stan.ostatnie_cpu_10min.get(klucz)


def _licznik_postepu(k: Kontekst, p: Proces) -> int:
    """Czas procesora i bajty odczytane oraz zapisane przez proces (`/proc/<pid>/io`): suma rośnie, dopóki proces coś robi, nawet gdy w chwili
    próbki stoi w stanie D (np. `grep` czytający duży katalog). Bez dostępu do `io` liczy się sam czas procesora."""
    surowe = _odczytaj(k.proc / str(p.pid) / "io", 4096)
    razem = p.ticki
    for wiersz in (surowe or b"").decode("ascii", errors="replace").splitlines():
        nazwa, _, wartosc = wiersz.partition(":")
        if nazwa in ("rchar", "wchar") and wartosc.strip().isdigit():
            razem += int(wartosc)
    return razem


def zbierz(k: Kontekst) -> dict[str, Any]:
    """Sekcje `procesy`, `grupy`, `najwieksze`, `najwiecej_cpu`, `najwieksze_swap` oraz tabela w kontekście."""
    stan = k.pamiec("procesy", StanProcesow)
    tabela = odczytaj_tabele(k)
    k.tabela_procesow = tabela
    po_pid = {p.pid: p for p in tabela}
    k.potomne = dict(Counter(p.ppid for p in tabela))
    _migawka_procesora(tabela, stan)
    klasyfikuj_podstawowo(k, tabela, po_pid)
    zywe = {_klucz(p) for p in tabela}
    stan.zmienne = {klucz: v for klucz, v in stan.zmienne.items() if klucz in zywe}
    wykluczone = {p.pid for p in tabela if "sierota" in p.powody}
    for pid, powod in _znajdz_zapomniane(k, tabela, po_pid, wykluczone).items():
        po_pid[pid].powody["zapomniany"] = powod
    teraz = time.monotonic()
    stan_d: dict[tuple[int, str], tuple[float, int]] = {}
    for p in tabela:
        # Wątki jądra (jbd2, kworker) stoją w stanie D przy zwykłej pracy dysku, więc nie są „wiszące”.
        if p.stan != "D" or p.jadro:
            continue
        licznik = _licznik_postepu(k, p)
        poprzedni = stan.stan_d.get(_klucz(p))
        od = poprzedni[0] if poprzedni is not None and poprzedni[1] == licznik else teraz
        stan_d[_klucz(p)] = (od, licznik)
        if teraz - od >= MIN_CZAS_STANU_D_S:
            p.powody["wiszacy"] = "Proces od ponad minuty czeka na dysk lub urządzenie bez żadnego postępu (stan D). Dopóki czeka, system nie pozwala go zakończyć."
    stan.stan_d = stan_d

    def lista(kategoria: str) -> list[dict[str, Any]]:
        return [do_slownika(k, p, po_pid) for p in tabela if kategoria in p.powody]

    zombie = []
    for p in tabela:
        if p.stan != "Z":
            continue
        rodzic = po_pid.get(p.ppid)
        zombie.append({
            "pid": p.pid, "nazwa": p.nazwa, "od": iso(p.start_s),
            "rodzic": do_slownika(k, rodzic, po_pid) if rodzic is not None else None,
        })
    stan.ostatnie_powody = {_klucz(p): dict(p.powody) for p in tabela if p.powody}
    stan.ostatnie_cpu_10min = {_klucz(p): p.cpu_10min for p in tabela if p.cpu_10min is not None}
    zywe_procesy = [p for p in tabela if not p.jadro and p.stan != "Z"]
    return {
        "procesy": {
            "liczba": len(tabela), "watki": sum(p.watki for p in tabela), "zombie": zombie,
            "sieroty": lista("sierota"), "zapomniane": lista("zapomniany"), "wiszace": lista("wiszacy"),
            "zatrzymane": lista("zatrzymany"),
        },
        "grupy": _grupy(k, tabela),
        "najwieksze": [do_slownika(k, p, po_pid) for p in sorted(zywe_procesy, key=lambda x: x.pss_b, reverse=True)[:LIMIT_NAJWIEKSZYCH]],
        "najwiecej_cpu": [
            do_slownika(k, p, po_pid)
            for p in sorted((x for x in zywe_procesy if x.cpu_proc), key=lambda x: x.cpu_proc or 0.0, reverse=True)[:LIMIT_NAJWIECEJ_CPU]
        ],
        "najwieksze_swap": [
            do_slownika(k, p, po_pid)
            for p in sorted((x for x in zywe_procesy if x.swap_b > 0), key=lambda x: x.swap_b, reverse=True)[:LIMIT_NAJWIECEJ_CPU]
        ],
    }
