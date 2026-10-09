"""Rozpoznawanie poleceń asystenta: czy zmieniają system, na którym serwerze działają i jak opisać krok słowami.

Rozpoznanie jest zachowawcze: polecenie, którego nie da się rozebrać albo które nie jest na liście odczytów, liczy się jako zmieniające,
bo ta klasyfikacja służy dziennikowi akcji (lepiej zapisać odczyt niż pominąć zmianę).
"""

import re
import shlex
from collections.abc import Iterable
from typing import Any

OPERATORY_ROZDZIELAJACE = {";", "&&", "||", "|", "&", "|&", "(", ")", ";;"}
PRZEKIEROWANIA = {">", ">>", ">|", "&>", "&>>"}
OPCJE_SSH_Z_WARTOSCIA = set("bcDEeFIiJLlmOopQRSWw")
OPAKOWANIA = {"sudo", "env", "timeout", "nice", "ionice", "time", "nohup", "stdbuf", "command", "builtin", "exec"}
OPCJE_OPAKOWAN_Z_WARTOSCIA = {"sudo": {"-u", "-g", "-h", "-p", "-C", "-D", "-R", "-T", "-U"}, "timeout": {"-s", "-k"}, "nice": {"-n"}, "ionice": {"-c", "-n", "-p"}}
PRZYPISANIE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
ODCZYT_PROSTY = frozenset({
    "journalctl", "df", "du", "free", "uptime", "uname", "ps", "ss", "ls", "stat", "wc", "head", "tail", "cat", "grep", "egrep", "fgrep", "rg", "jq",
    "date", "hostname", "id", "whoami", "lsblk", "findmnt", "lscpu", "lsmod", "lspci", "lsusb", "lsof", "dmesg", "top", "vmstat", "iostat", "mpstat",
    "sar", "netstat", "nslookup", "dig", "host", "ping", "traceroute", "tracepath", "mtr", "getent", "last", "lastlog", "w", "who", "file", "readlink",
    "realpath", "basename", "dirname", "echo", "printf", "true", "false", "test", "[", "sort", "uniq", "cut", "tr", "awk", "nproc", "which", "type",
    "printenv", "sensors", "smartctl", "blkid", "pgrep", "ethtool", "diff", "cmp", "md5sum", "sha256sum", "tree", "numfmt", "column", "nl", "tac", "rev",
    "less", "more", "zcat", "zgrep", "xxd", "hexdump", "strings", "od", "pidof", "pstree", "arch", "groups", "locale", "ldd", "cal", "cd", "pwd",
})
PODPOLECENIA_ODCZYTU: dict[str, frozenset[str]] = {
    "systemctl": frozenset({"status", "show", "list-units", "list-timers", "list-unit-files", "list-sockets", "list-dependencies", "is-active", "is-enabled", "is-failed", "cat", "help"}),
    "docker": frozenset({"ps", "logs", "inspect", "images", "stats", "info", "version", "top", "port", "diff", "history", "events", "ls"}),
    "ip": frozenset({"addr", "address", "a", "route", "r", "link", "l", "neigh", "n", "rule", "maddr"}),
    "apt": frozenset({"list", "show", "policy", "search"}),
    "dpkg": frozenset({"-l", "-L", "-s", "-S", "-p", "--list", "--status", "--listfiles", "--search", "--get-selections"}),
    "git": frozenset({"status", "log", "diff", "show", "branch", "remote", "rev-parse", "ls-files", "describe", "blame", "config"}),
    "caddy": frozenset({"validate", "version", "list-modules", "environ"}),
    "nginx": frozenset({"-t", "-T", "-v", "-V"}),
    "ufw": frozenset({"status"}),
    "wg": frozenset({"show"}),
    "nft": frozenset({"list"}),
    "timedatectl": frozenset({"status", "show", "list-timezones"}),
    "hostnamectl": frozenset({"status"}),
    "loginctl": frozenset({"list-sessions", "show-session", "list-users", "session-status", "user-status"}),
    "resolvectl": frozenset({"status", "query", "statistics"}),
    "zpool": frozenset({"status", "list", "iostat"}),
    "pip": frozenset({"list", "show", "freeze"}),
    "npm": frozenset({"ls", "list", "view", "outdated"}),
}
FLAGI_ZAPISU_CURL = {"-X", "--request", "-d", "--data", "--data-raw", "--data-binary", "--data-urlencode", "-F", "--form", "-T", "--upload-file", "-O", "-K", "--config"}
FLAGI_ZAPISU_FIND = {"-delete", "-exec", "-execdir", "-ok", "-okdir", "-fprint", "-fprint0", "-fprintf", "-fls"}
SLOWA_ZMIAN_IP = frozenset({"set", "add", "del", "delete", "flush", "change", "replace", "append", "prepend", "save", "restore", "exec", "monitor"})
FLAGI_HOSTNAME_ODCZYTU = frozenset({"-f", "--fqdn", "--long", "-i", "--ip-address", "-I", "--all-ip-addresses", "-s", "--short", "-d", "--domain", "-A", "--all-fqdns", "-a", "--alias", "-y", "--yp", "--nis"})
OPCJE_JOURNALCTL_ZMIAN = ("--vacuum", "--rotate", "--flush", "--sync", "--relinquish-var", "--smart-relinquish-var", "--setup-keys", "--update-catalog")
OPCJE_ETHTOOL_ODCZYTU = frozenset({"-i", "-S", "-k", "-g", "-a", "-c", "-l", "-n", "-x", "-e", "-m", "-T", "-h", "-P", "-u", "--version", "--help"})
LITERY_SMARTCTL_ZMIAN = frozenset("tsXCoS")
OPCJE_SMARTCTL_ZMIAN = ("--test", "--smart", "--abort", "--captive", "--offlineauto", "--saveauto", "--set")
OPCJE_GIT_CONFIG_ZMIAN = frozenset({"--unset", "--unset-all", "--add", "--replace-all", "--edit", "-e", "--rename-section", "--remove-section"})
OPCJE_GIT_CONFIG_ODCZYTU = frozenset({"--get", "--get-all", "--get-regexp", "--get-urlmatch", "-l", "--list"})
OPCJE_GIT_BRANCH_ZMIAN = frozenset({"-d", "-D", "--delete", "-m", "-M", "--move", "-c", "-C", "--copy", "-u", "--set-upstream-to", "--unset-upstream", "--edit-description", "-f", "--force"})
OPCJE_GIT_BRANCH_LISTY = frozenset({"-l", "--list", "--contains", "--no-contains", "--merged", "--no-merged", "--points-at", "--show-current"})
ZAPIS_AWK = re.compile(r"system\s*\(|getline|\|&?|\bprint[f]?\b[^;{}]*>|\bclose\s*\(|-i\s+inplace|\bENVIRON\b|@include|@load")
KONFIGURACJA = frozenset({"caddy", "nginx", "sed", "tee", "install", "cp", "mv", "ln", "chmod", "chown"})

ETYKIETY_POLECEN = (
    ("journalctl", "Sprawdzam dzienniki", "Sprawdzam dzienniki"),
    ("systemctl", "Sprawdzam usługi", "Sprawdzam stan usług"),
    ("docker", "Sprawdzam kontenery", "Sprawdzam kontenery"),
    ("caddy", "Sprawdzam Caddy", "Sprawdzam bramę Caddy"),
    ("nginx", "Sprawdzam serwer WWW", "Sprawdzam serwer WWW"),
    ("df", "Sprawdzam dyski", "Sprawdzam miejsce na dyskach"),
    ("du", "Sprawdzam dyski", "Sprawdzam miejsce na dyskach"),
    ("lsblk", "Sprawdzam dyski", "Sprawdzam dyski"),
    ("findmnt", "Sprawdzam montowania", "Sprawdzam montowanie dysków"),
    ("mount", "Sprawdzam montowania", "Sprawdzam montowanie dysków"),
    ("free", "Sprawdzam pamięć", "Sprawdzam pamięć"),
    ("uptime", "Sprawdzam obciążenie", "Sprawdzam obciążenie serwera"),
    ("top", "Sprawdzam procesy", "Sprawdzam procesy"),
    ("ps", "Sprawdzam procesy", "Sprawdzam procesy"),
    ("pgrep", "Sprawdzam procesy", "Sprawdzam procesy"),
    ("vmstat", "Sprawdzam obciążenie", "Sprawdzam obciążenie serwera"),
    ("iostat", "Sprawdzam dyski", "Sprawdzam obciążenie dysków"),
    ("ss", "Sprawdzam sieć", "Sprawdzam połączenia sieciowe"),
    ("ip", "Sprawdzam sieć", "Sprawdzam sieć"),
    ("ping", "Sprawdzam łączność", "Sprawdzam łączność"),
    ("dig", "Sprawdzam DNS", "Sprawdzam DNS"),
    ("nslookup", "Sprawdzam DNS", "Sprawdzam DNS"),
    ("curl", "Sprawdzam połączenie", "Sprawdzam połączenie"),
    ("wg", "Sprawdzam tunel", "Sprawdzam tunel między serwerami"),
    ("apt", "Sprawdzam pakiety", "Sprawdzam pakiety"),
    ("dpkg", "Sprawdzam pakiety", "Sprawdzam pakiety"),
    ("git", "Sprawdzam repozytorium", "Sprawdzam repozytorium"),
    ("jq", "Czytam stan serwerów", "Czytam stan serwerów"),
    ("veeamconfig", "Sprawdzam kopie", "Sprawdzam kopie zapasowe"),
)
CZASOWNIKI_ZMIANY = {
    "restart": "Uruchamiam ponownie", "reload": "Przeładowuję", "start": "Uruchamiam", "stop": "Zatrzymuję", "enable": "Włączam", "disable": "Wyłączam",
    "kill": "Kończę", "rm": "Usuwam", "up": "Uruchamiam", "down": "Zatrzymuję", "pull": "Pobieram", "rebuild": "Przebudowuję",
}


PREFIKS_MCP_PROGRAMOW = "mcp__danaco-programy__"
OPISY_PROGRAMOW = {
    "opis": ("Czytam opis programu", "Czytam opis programu"), "szukaj": ("Szukam programu w katalogu", "Szukam programu w katalogu"),
    "lista": ("Przeglądam katalog programów", "Przeglądam katalog programów"), "dzialy": ("Przeglądam katalog programów", "Przeglądam katalog programów"),
    "maszyny": ("Sprawdzam maszyny wirtualne", "Sprawdzam maszyny wirtualne"), "maszyna": ("Sprawdzam maszynę wirtualną", "Sprawdzam maszynę wirtualną"),
    "uruchom": ("Uruchamiam program Danaco", "Uruchamiam program"),
}


def _tokeny(polecenie: str) -> list[str] | None:
    lekser = shlex.shlex(polecenie.replace("\n", " ; "), posix=True, punctuation_chars=True)
    lekser.whitespace_split = True
    lekser.commenters = ""
    try:
        return list(lekser)
    except ValueError:
        return None


def _segmenty(tokeny: list[str]) -> list[list[str]]:
    segmenty: list[list[str]] = [[]]
    for token in tokeny:
        if token in OPERATORY_ROZDZIELAJACE:
            segmenty.append([])
        else:
            segmenty[-1].append(token)
    return [s for s in segmenty if s]


def _bez_opakowan(segment: list[str]) -> list[str]:
    i = 0
    while i < len(segment):
        token = segment[i]
        if PRZYPISANIE.match(token):
            i += 1
        elif token.rsplit("/", 1)[-1] in OPAKOWANIA:
            nazwa = token.rsplit("/", 1)[-1]
            i += 1
            while i < len(segment) and (segment[i].startswith("-") or PRZYPISANIE.match(segment[i]) or (nazwa == "timeout" and re.fullmatch(r"\d+[smhd]?", segment[i]))):
                zjada = segment[i] in OPCJE_OPAKOWAN_Z_WARTOSCIA.get(nazwa, ())
                i += 2 if zjada else 1
        else:
            break
    return segment[i:]


def _cel_ssh(argumenty: list[str]) -> tuple[str | None, list[str]]:
    """Host i polecenie zdalne z argumentów `ssh` (po słowie `ssh`)."""
    i = 0
    while i < len(argumenty):
        token = argumenty[i]
        if token.startswith("-") and len(token) > 1:
            i += 2 if len(token) == 2 and token[1] in OPCJE_SSH_Z_WARTOSCIA else 1
        else:
            return token.rsplit("@", 1)[-1], argumenty[i + 1:]
    return None, []


def _przekierowanie_do_pliku(segment: list[str]) -> bool:
    for i, token in enumerate(segment):
        if token in PRZEKIEROWANIA or re.fullmatch(r"\d?>>?", token):
            cel = segment[i + 1] if i + 1 < len(segment) else ""
            if cel != "/dev/null":
                return True
    return False


def _date_zmienia(argumenty: list[str]) -> bool:
    """`date` ustawia zegar po `-s`, `--set` i po gołym argumencie czasu; `-d`, `-r`, `-f` biorą wartość, a `+format` jest odczytem."""
    i = 0
    while i < len(argumenty):
        a = argumenty[i]
        if a.startswith("--set") or (a.startswith("-") and not a.startswith("--") and "s" in a[1:]):
            return True
        if a in ("-d", "-r", "-f", "--date", "--reference", "--file"):
            i += 2
            continue
        if not a.startswith(("-", "+")):
            return True
        i += 1
    return False


def _git_config_zmienia(argumenty: list[str]) -> bool:
    opcje = [a for a in argumenty if a.startswith("-")]
    if OPCJE_GIT_CONFIG_ZMIAN.intersection(opcje):
        return True
    pozycyjne = [a for a in argumenty if not a.startswith("-")]
    if OPCJE_GIT_CONFIG_ODCZYTU.intersection(opcje):
        return False
    return len(pozycyjne) > 1


def _git_branch_zmienia(argumenty: list[str]) -> bool:
    if OPCJE_GIT_BRANCH_ZMIAN.intersection(argumenty) or any(a.startswith(("--set-upstream-to=", "--delete=")) for a in argumenty):
        return True
    return any(not a.startswith("-") for a in argumenty) and not OPCJE_GIT_BRANCH_LISTY.intersection(a.split("=", 1)[0] for a in argumenty)


def _zmiana_poleceniem_odczytu(nazwa: str, argumenty: list[str]) -> bool:
    """Polecenia z listy odczytów, które z niektórymi opcjami zmieniają system albo wykonują cudze polecenia."""
    if nazwa == "ip":
        return bool(SLOWA_ZMIAN_IP.intersection(argumenty))
    if nazwa == "hostname":
        return any(a not in FLAGI_HOSTNAME_ODCZYTU for a in argumenty)
    if nazwa == "date":
        return _date_zmienia(argumenty)
    if nazwa == "journalctl":
        return any(a.startswith(OPCJE_JOURNALCTL_ZMIAN) for a in argumenty)
    if nazwa == "dmesg":
        return any(a in ("--clear", "--read-clear", "--console-on", "--console-off", "--console-level") or (a.startswith("-") and not a.startswith("--") and set(a[1:]) & set("cCDEn")) for a in argumenty)
    if nazwa == "ethtool":
        return any(a.startswith("-") and a not in OPCJE_ETHTOOL_ODCZYTU and not a.startswith("--show-") for a in argumenty)
    if nazwa == "smartctl":
        return any((a.startswith("-") and not a.startswith("--") and LITERY_SMARTCTL_ZMIAN.intersection(a[1:])) or a.startswith(OPCJE_SMARTCTL_ZMIAN) for a in argumenty)
    if nazwa == "sort":
        return any(a in ("-o", "--output") or a.startswith(("--output=", "--compress-program")) or (a.startswith("-o") and not a.startswith("--")) for a in argumenty)
    if nazwa == "awk" or nazwa in ("gawk", "mawk"):
        return any(a == "-f" or a.startswith(("-f", "--file")) for a in argumenty) or bool(ZAPIS_AWK.search(" ".join(argumenty)))
    if nazwa == "git":
        podpolecenie = next((a for a in argumenty if not a.startswith("-")), None)
        reszta = argumenty[argumenty.index(podpolecenie) + 1:] if podpolecenie else []
        if podpolecenie == "config":
            return _git_config_zmienia(reszta)
        if podpolecenie == "branch":
            return _git_branch_zmienia(reszta)
    return False


def _segment_odczytuje(segment: list[str]) -> bool:
    if _przekierowanie_do_pliku(segment):
        return False
    rdzen = _bez_opakowan([t for t in segment if t not in PRZEKIEROWANIA])
    if not rdzen:
        return True
    nazwa, argumenty = rdzen[0].rsplit("/", 1)[-1], rdzen[1:]
    if nazwa == "ssh":
        _, zdalne = _cel_ssh(argumenty)
        return not zdalne or not polecenie_zmienia(" ".join(zdalne))
    if nazwa == "tee":
        return False
    if nazwa == "sed":
        return not any(a == "-i" or a.startswith(("-i", "--in-place")) or (a.startswith("-") and not a.startswith("--") and "i" in a[1:]) for a in argumenty)
    if nazwa == "find":
        return not FLAGI_ZAPISU_FIND.intersection(argumenty)
    if nazwa == "curl":
        zapis_do_pliku = any(a in ("-o", "--output") and dalej != "/dev/null" for a, dalej in zip(argumenty, argumenty[1:] + [""], strict=True))
        return not FLAGI_ZAPISU_CURL.intersection(argumenty) and not zapis_do_pliku
    if nazwa == "mount":
        return not argumenty
    if nazwa == "docker-compose" or (nazwa == "docker" and argumenty[:1] == ["compose"]):
        zlozone = argumenty if nazwa == "docker-compose" else argumenty[1:]
        return bool(zlozone) and zlozone[0] in {"ps", "logs", "config", "ls", "images", "top"}
    if nazwa == "git" and "-C" in argumenty[:-1]:
        i = argumenty.index("-C")
        argumenty = argumenty[:i] + argumenty[i + 2:]
    if _zmiana_poleceniem_odczytu(nazwa, argumenty):
        return False
    if nazwa in PODPOLECENIA_ODCZYTU:
        pierwszy = next((a for a in argumenty if not a.startswith("-") or nazwa in ("dpkg", "nginx")), None)
        return pierwszy in PODPOLECENIA_ODCZYTU[nazwa]
    if nazwa == "iptables":
        return bool(argumenty) and argumenty[0] in {"-L", "-S", "-n", "-nL", "-t", "--list", "-nvL", "-vnL"} and not {"-A", "-I", "-D", "-F", "-X", "-P", "-N"}.intersection(argumenty)
    return nazwa in ODCZYT_PROSTY


def polecenie_zmienia(polecenie: str) -> bool:
    """Czy polecenie powłoki może zmieniać system (zapis, usługi, pakiety, nieznane polecenie); odczyty stanu nie."""
    if "`" in polecenie or "$(" in polecenie or "<(" in polecenie or ">(" in polecenie:
        return True
    tokeny = _tokeny(polecenie)
    if tokeny is None or not tokeny:
        return True
    return not all(_segment_odczytuje(segment) for segment in _segmenty(tokeny))


def serwer_polecenia(polecenie: str, znane: Iterable[str] = ()) -> str | None:
    """Nazwa serwera z pierwszego `ssh <serwer>` w poleceniu; None, gdy polecenie działa lokalnie."""
    tokeny = _tokeny(polecenie)
    if not tokeny:
        return None
    for segment in _segmenty(tokeny):
        rdzen = _bez_opakowan(segment)
        if rdzen and rdzen[0].rsplit("/", 1)[-1] == "ssh":
            host, _ = _cel_ssh(rdzen[1:])
            if host:
                return next((n for n in znane if n == host), host)
    return None


def _pierwsze_polecenie(polecenie: str) -> tuple[str, list[str]]:
    """Nazwa i argumenty pierwszego znaczącego polecenia (po `ssh <serwer>` i opakowaniach `sudo`, `timeout`)."""
    tokeny = _tokeny(polecenie)
    for segment in _segmenty(tokeny or []):
        rdzen = _bez_opakowan(segment)
        if not rdzen:
            continue
        if rdzen[0].rsplit("/", 1)[-1] == "ssh":
            _, zdalne = _cel_ssh(rdzen[1:])
            if zdalne:
                return _pierwsze_polecenie(" ".join(zdalne))
            continue
        return rdzen[0].rsplit("/", 1)[-1], rdzen[1:]
    return "", []


def etykiety_kroku(polecenie: str, znane: Iterable[str] = ()) -> tuple[str, str]:
    """Para (opis dla panelu, krótkie zdanie do powiedzenia) dla polecenia powłoki, np. „Sprawdzam dzienniki”."""
    nazwa, argumenty = _pierwsze_polecenie(polecenie)
    zmienia = polecenie_zmienia(polecenie)
    serwer = serwer_polecenia(polecenie, znane)
    pierwszy = next((a for a in argumenty if not a.startswith("-")), "")
    if zmienia:
        czasownik = CZASOWNIKI_ZMIANY.get(pierwszy)
        if czasownik and nazwa == "systemctl":
            etykieta = f"{czasownik} usługę"
        elif czasownik and nazwa == "docker":
            etykieta = f"{czasownik} kontener"
        else:
            etykieta = "Zmieniam konfigurację" if nazwa in KONFIGURACJA else "Wprowadzam zmianę w systemie"
        mowa = etykieta
    else:
        etykieta, mowa = next(((e, m) for n, e, m in ETYKIETY_POLECEN if n == nazwa), ("Sprawdzam w systemie", "Sprawdzam w systemie"))
    if serwer:
        mowa = f"{mowa} na serwerze {serwer}"
    return etykieta, mowa


def opis_kroku(nazwa: str, wejscie: Any, znane: Iterable[str] = ()) -> tuple[str, str, str]:
    """(opis dla panelu, zdanie do powiedzenia, szczegół) dla wywołania narzędzia Claude Code."""
    dane = wejscie if isinstance(wejscie, dict) else {}
    szczegol = str(dane.get("command") or dane.get("file_path") or dane.get("notebook_path") or dane.get("pattern") or dane.get("path") or dane.get("query") or "")
    if nazwa == "Bash":
        etykieta, mowa = etykiety_kroku(szczegol, znane)
    elif nazwa in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
        etykieta, mowa = "Zapisuję plik", "Zmieniam plik"
    elif nazwa == "Read":
        etykieta, mowa = "Czytam plik", "Czytam pliki"
    elif nazwa in ("Grep", "Glob"):
        etykieta, mowa = ("Przeszukuję pliki", "Przeszukuję pliki") if nazwa == "Grep" else ("Szukam plików", "Szukam plików")
    elif nazwa == "WebSearch":
        etykieta, mowa = "Szukam w internecie", "Szukam informacji w internecie"
    elif nazwa == "ToolSearch":
        etykieta, mowa, szczegol = "Ładuję narzędzia", "", ""
    elif nazwa.startswith(PREFIKS_MCP_PROGRAMOW):
        etykieta, mowa = OPISY_PROGRAMOW.get(nazwa.removeprefix(PREFIKS_MCP_PROGRAMOW), ("Korzystam z katalogu programów", "Korzystam z katalogu programów"))
        szczegol = str(dane.get("polecenie") or dane.get("nazwa") or dane.get("zapytanie") or dane.get("dzial") or dane.get("strefa") or "")
    else:
        etykieta, mowa = "Sprawdzam", "Sprawdzam"
    return etykieta, mowa, szczegol
