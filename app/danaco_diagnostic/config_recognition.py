# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Rozpoznanie uruchomienia Claude z danych procesu: binarka, wersja, flagi, konto, projekt, model, wysiłek i miejsce z rejestru.

Moduł nie czyta systemu: dostaje surowe dane procesu (`DaneProcesu`), które zbiera `config_przechwytywanie`, więc te same reguły
obowiązują dla zdarzenia uruchomienia i dla próbki procesów. Argumenty zostają z pustymi wartościami (`--setting-sources ""`),
bo właśnie brak flagi albo jej pusta wartość decyduje o zgodności z profilem miejsca.
"""

import re
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any

from . import code_cli_stages as etapy_code_cli
from .cleanup import maskuj_tekst, oczysc_polecenie
from .service_descriptions import nazwa_projektu, projekt_z_katalogu
from .processes import jednostka_cgroup

# Zmienne środowiska procesu zapisywane w rekordzie (nazwy z tych przedrostków, bez nazw wyglądających na sekret): wystarczają do
# porównania z `zmienne.txt` miejsca, a wartości sekretów nie opuszczają procesu.
PRZEDROSTKI_ZMIENNYCH = (b"CLAUDE", b"ANTHROPIC_", b"DANACO_", b"DISABLE_", b"MCP_")
WZOR_SEKRETNEJ_ZMIENNEJ = re.compile(rb"TOKEN|KEY|SECRET|PASSWORD|PASSWD|PASSPHRASE|CREDENTIAL|HEADER|BEARER|COOKIE|PRIVATE", re.IGNORECASE)
NARZEDZIA_WBUDOWANE = frozenset({"rg", "ugrep", "bfs"})
# Profile miejsc mają po ok. 80 zmiennych z tych przedrostków (14.10.2026: sesja admin-desktop 80); przy limicie 60 rekord gubił
# `DANACO_PROFILE` (63. w środowisku) i ocena zgłaszała „brak zmiennej”. Zmienne rozpoznania miejsca są zapisywane zawsze, poza limitem.
MAKS_ZMIENNYCH = 160
ZMIENNE_ZAWSZE_ZAPISYWANE = frozenset({"DANACO_PROFILE", "DANACO_MIEJSCE", "CLAUDE_CONFIG_DIR", "CLAUDE_CODE_ENTRYPOINT", "ANTHROPIC_MODEL"})
MAKS_WARTOSCI_ZMIENNEJ = 200
WZOR_WERSJI = re.compile(r"/(?:ccd-cli|claude-code(?:/versions)?|code-cli/wersje|wersje)/(\d+\.\d+\.\d+)")
WZOR_BIN_ETAPU = re.compile(r"/bin/" + re.escape(etapy_code_cli.PRZEDROSTEK_PROGRAMU) + r"(" + "|".join(nazwy[0] for nazwy in etapy_code_cli.NAZWY_ETAPU.values()) + r")$")
WZOR_MIEJSCA_W_SCIEZCE = re.compile(r"/profiles/([a-z0-9]+(?:-[a-z0-9]+)*)/([a-z0-9]+(?:-[a-z0-9]+)*)/[^/]+$")
WZOR_IDENTYFIKATORA_MIEJSCA = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*/[a-z0-9]+(?:-[a-z0-9]+)*$")
SUBPOLECENIA_BEZ_MODELU = {"doctor", "mcp", "update", "install", "config", "plugin", "plugins", "setup-token", "auth", "migrate-installer", "agents"}
FLAGI_BEZ_MODELU = {"--version", "-v", "-V", "--help", "-h"}
FLAGI_Z_WARTOSCIA = {
    "--model", "--effort", "--permission-mode", "--tools", "--setting-sources", "--settings", "--system-prompt", "--system-prompt-file",
    "--append-system-prompt", "--append-system-prompt-file", "--max-turns", "--output-format", "--input-format", "--resume", "-r", "--session-id",
    "--allowedTools", "--allowed-tools", "--disallowedTools", "--disallowed-tools", "--permission-prompts", "--permission-prompt-tool",
    "--system-prompt-snapshot", "--plugin-dir", "--add-dir", "--fallback-model", "--agents", "--max-budget-usd", "--name", "-n",
}
FLAGI_WIELOKROTNE = {"--mcp-config"}
FLAGI_Z_TRESCIA = {"--system-prompt", "--append-system-prompt", "--agents"}
MAKS_DLUGOSC_ARGUMENTU_POZYCYJNEGO = 60
MAKS_POLECENIA = 600
ZASTEPNIK_TRESCI = "(treść)"


@dataclass
class DaneProcesu:
    """Odczyt jednego procesu z /proc w chwili uruchomienia albo próbki."""

    pid: int
    ppid: int
    start: str
    start_s: float
    uid: int
    konto: str
    exe: str | None
    argv: list[str]
    cwd: str | None
    cgroup: str
    zmienne: dict[str, str] = field(default_factory=dict)
    uwierzytelnienie: str = "nieznane"
    managed_settings_digest: str | None = None
    przodek_claude: bool = False
    konto_z_logowaniem: bool = False


def zmienna_widoczna(nazwa: str) -> bool:
    """Czy zmienną o tej nazwie zapisuje rekord uruchomienia (przedrostek z listy i nazwa niewyglądająca na sekret): porównanie z profilem
    miejsca obejmuje tylko takie zmienne, bo pozostałych nie da się zobaczyć w rekordzie (np. `ENABLE_CLAUDEAI_MCP_SERVERS`, `CLAUDE_CODE_ATTRIBUTION_HEADER`)."""
    surowa = nazwa.encode("utf-8", errors="replace")
    return surowa.startswith(PRZEDROSTKI_ZMIENNYCH) and not WZOR_SEKRETNEJ_ZMIENNEJ.search(surowa)


def wartosc_zmiennej_w_rekordzie(wartosc: str) -> str:
    """Wartość zmiennej tak, jak trafia do rekordu uruchomienia (ucięta i zamaskowana): oczekiwanie z profilu porównuje się z taką samą postacią."""
    return maskuj_tekst(wartosc[:MAKS_WARTOSCI_ZMIENNEJ])


def zmienne_z_environ(surowe: bytes) -> tuple[dict[str, str], str]:
    """Zmienne istotne dla profilu i sposób uwierzytelnienia ustalony po samych nazwach (wartości tokenów i kluczy nigdy nie są czytane dalej)."""
    zmienne: dict[str, str] = {}
    nazwy: set[bytes] = set()
    for wpis in surowe.split(b"\0"):
        nazwa, _, wartosc = wpis.partition(b"=")
        if not nazwa.startswith(PRZEDROSTKI_ZMIENNYCH):
            continue
        nazwy.add(nazwa)
        tekst = nazwa.decode("utf-8", errors="replace")
        if WZOR_SEKRETNEJ_ZMIENNEJ.search(nazwa) or (len(zmienne) >= MAKS_ZMIENNYCH and tekst not in ZMIENNE_ZAWSZE_ZAPISYWANE):
            continue
        zmienne[tekst] = wartosc_zmiennej_w_rekordzie(wartosc.decode("utf-8", errors="replace"))
    if b"ANTHROPIC_API_KEY" in nazwy or b"ANTHROPIC_AUTH_TOKEN" in nazwy:
        return zmienne, "klucz-api"
    if any(n.startswith(b"CLAUDE_CODE_OAUTH_TOKEN") for n in nazwy):
        return zmienne, "token-oauth"
    return zmienne, "nieznane"


def _bez_usunietego(sciezka: str | None) -> str | None:
    return sciezka.removesuffix(" (deleted)") if sciezka else sciezka


def narzedzie_wbudowane(program: str | None) -> bool:
    """Czy polecenie to narzędzie wyszukiwania wbudowane w plik Claude (`rg`, `ugrep`, `bfs`): Code CLI uruchamia sam siebie pod tymi nazwami
    (argv[0]), więc `/proc/<pid>/exe` wskazuje plik Claude, ale to nie jest uruchomienie Claude. W dzienniku danaco-nexus było ich 70% wpisów."""
    return bool(program) and PurePosixPath(str(program).split(" ", 1)[0]).name in NARZEDZIA_WBUDOWANE


def rodzaj_binarki(exe: str | None, argv: list[str], magazyn: str) -> str | None:
    """Rodzaj programu Claude albo `None`, gdy proces nie jest uruchomieniem Claude."""
    exe = _bez_usunietego(exe) or ""
    program = argv[0] if argv else ""
    kandydaci = [c for c in (exe, program) if c]
    if not kandydaci or narzedzie_wbudowane(program):
        return None
    for sciezka in kandydaci:
        if "/.claude/remote/ccd-cli/" in sciezka:
            return "aplikacja-claude"
    nazwa_exe = PurePosixPath(exe).name if exe else ""
    nazwa_programu = PurePosixPath(program).name if program else ""
    # Interpretery uruchamiają Claude jako skrypt: `node …/@anthropic-ai/claude-code/cli.js`.
    if nazwa_exe in ("node", "nodejs", "bun") and len(argv) > 1 and "@anthropic-ai/claude-code" in argv[1]:
        return "npm"
    if nazwa_exe in ("node", "nodejs", "bun") and len(argv) > 1 and "@anthropic-ai/claude-agent-sdk" in argv[1]:
        return "sdk"
    if nazwa_exe != "claude" and not etapy_code_cli.WZOR_PROGRAMU_ETAPU.fullmatch(nazwa_programu) and nazwa_programu != "claude":
        return None
    sciezka = exe or program
    if magazyn and (sciezka.startswith(magazyn.rstrip("/") + "/")):
        return "code-cli"
    if "claude-agent-sdk" in sciezka:
        return "sdk"
    if "/claude-code/" in sciezka:
        return "standardowa"
    return "inna"


def wersja_binarki(exe: str | None, argv: list[str]) -> str | None:
    for sciezka in (_bez_usunietego(exe), argv[0] if argv else None):
        if sciezka and (dopasowanie := WZOR_WERSJI.search(sciezka)):
            return dopasowanie.group(1)
    return None


def etap_binarki(argv: list[str]) -> str | None:
    """Etap przypięcia, jeśli program wywołano przez dowiązanie `bin/danaco-official-engine-<etap>` (po exe widać już tylko wersję)."""
    dopasowanie = WZOR_BIN_ETAPU.search(argv[0]) if argv else None
    return etapy_code_cli.kanoniczny(dopasowanie.group(1)) if dopasowanie else None


def _plik_albo_tresc(wartosc: str) -> str:
    """Wartość flagi z plikiem konfiguracji: ścieżka zostaje, treść JSON podana wprost (może zawierać nagłówki z tokenami) jest zastąpiona opisem."""
    return wartosc if wartosc.startswith("/") else "(treść JSON)"


def polecenie_bez_tresci(argv: list[str]) -> list[str]:
    """Argumenty do zapisu w dzienniku: treść pytania (argument pozycyjny z odstępami albo długi) i wartości flag z instrukcją lub agentami
    są zastąpione opisem, bo dziennik ma pokazywać konfigurację uruchomienia, a nie rozmowę."""
    wynik = argv[:1]
    i = 1
    while i < len(argv):
        arg = argv[i]
        i += 1
        nazwa, rownosc, _ = arg.partition("=")
        if arg in FLAGI_Z_TRESCIA and i < len(argv):
            wynik += [arg, ZASTEPNIK_TRESCI]
            i += 1
        elif rownosc and nazwa in FLAGI_Z_TRESCIA:
            wynik.append(f"{nazwa}={ZASTEPNIK_TRESCI}")
        elif arg in FLAGI_Z_WARTOSCIA and i < len(argv):
            wynik += [arg, argv[i]]
            i += 1
        elif not arg.startswith("-") and (len(arg) > MAKS_DLUGOSC_ARGUMENTU_POZYCYJNEGO or any(znak.isspace() for znak in arg)):
            wynik.append(ZASTEPNIK_TRESCI)
        else:
            wynik.append(arg)
    return wynik


def parsuj_flagi(argv: list[str]) -> dict[str, Any]:
    """Znaczące flagi wiersza polecenia Claude (bez treści pytania); nieznane flagi są pomijane."""
    flagi: dict[str, Any] = {"tryb": "interaktywny", "mcp_config": [], "strict_mcp": False}
    wartosci: dict[str, str] = {}
    i = 1
    while i < len(argv):
        arg = argv[i]
        i += 1
        if arg in ("-p", "--print"):
            flagi["tryb"] = "print"
        elif arg == "--strict-mcp-config":
            flagi["strict_mcp"] = True
        elif arg in FLAGI_BEZ_MODELU:
            flagi["bez_modelu"] = True
        elif arg in FLAGI_WIELOKROTNE:
            while i < len(argv) and not argv[i].startswith("--"):
                flagi["mcp_config"].append(_plik_albo_tresc(argv[i]))
                i += 1
        elif arg in FLAGI_Z_WARTOSCIA:
            if i < len(argv) and (not argv[i].startswith("--") or argv[i] == ""):
                wartosci[arg] = argv[i]
                i += 1
            else:
                wartosci[arg] = ""
        elif arg.startswith("--") and "=" in arg:
            nazwa, _, wartosc = arg.partition("=")
            if nazwa in FLAGI_Z_WARTOSCIA:
                wartosci[nazwa] = wartosc
            elif nazwa in FLAGI_WIELOKROTNE:
                flagi["mcp_config"].append(_plik_albo_tresc(wartosc))
    if len(argv) > 1 and argv[1] in SUBPOLECENIA_BEZ_MODELU:
        flagi["bez_modelu"] = True
    flagi["model"] = wartosci.get("--model") or None
    flagi["wysilek"] = wartosci.get("--effort") or None
    flagi["tryb_uprawnien"] = wartosci.get("--permission-mode") or None
    flagi["setting_sources"] = wartosci.get("--setting-sources")
    ustawienia = wartosci.get("--settings")
    flagi["ustawienia"] = _plik_albo_tresc(ustawienia) if ustawienia else None
    narzedzia = wartosci.get("--tools", wartosci.get("--allowedTools"))
    flagi["narzedzia"] = None if narzedzia is None else sorted(n for n in re.split(r"[,\s]+", narzedzia) if n)
    flagi["narzedzia_flaga"] = "--tools" if "--tools" in wartosci else ("--allowedTools" if "--allowedTools" in wartosci else None)
    if "--system-prompt-file" in wartosci:
        flagi["instrukcja"] = {"rodzaj": "plik", "sciezka": wartosci["--system-prompt-file"]}
    elif "--system-prompt" in wartosci:
        flagi["instrukcja"] = {"rodzaj": "tekst", "sciezka": None}
    elif "--append-system-prompt-file" in wartosci or "--append-system-prompt" in wartosci:
        flagi["instrukcja"] = {"rodzaj": "dopisana", "sciezka": wartosci.get("--append-system-prompt-file")}
    else:
        flagi["instrukcja"] = None
    flagi["wznowienie"] = "--resume" in wartosci or "-r" in wartosci
    kroki = wartosci.get("--max-turns")
    flagi["limit_krokow"] = int(kroki) if kroki and kroki.isdigit() else None
    return flagi


def miejsce_z_uruchomienia(flagi: dict[str, Any], zmienne: dict[str, str], argv: list[str]) -> dict[str, Any]:
    """Miejsce z rejestru, do którego uruchomienie się przyznaje: ze ścieżek plików złożonych (mocniejsze) i ze zmiennej `DANACO_PROFILE`."""
    sciezki = [flagi.get("ustawienia"), *flagi.get("mcp_config", []), (flagi.get("instrukcja") or {}).get("sciezka")]
    z_plikow = None
    for sciezka in sciezki:
        if isinstance(sciezka, str) and (dopasowanie := WZOR_MIEJSCA_W_SCIEZCE.search(sciezka)):
            z_plikow = f"{dopasowanie.group(1)}/{dopasowanie.group(2)}"
            break
    zmienna = zmienne.get("DANACO_PROFILE")
    if zmienna is not None and not WZOR_IDENTYFIKATORA_MIEJSCA.match(zmienna):
        zmienna = None
    return {"id": z_plikow or zmienna, "z_plikow": z_plikow, "ze_zmiennej": zmienna, "sprzeczne": bool(z_plikow and zmienna and z_plikow != zmienna)}


def _zawiera_znacznik(katalog: str | None, znaczniki: tuple[str, ...]) -> bool:
    return bool(katalog) and any(czesc.startswith(z) for czesc in (katalog or "").split("/") for z in znaczniki)


def kategoria(dane: DaneProcesu, rodzaj: str, flagi: dict[str, Any], miejsce: dict[str, Any], znaczniki_prob: tuple[str, ...], katalog_asystenta: str) -> str:
    konfiguracja = dane.zmienne.get("CLAUDE_CONFIG_DIR")
    if flagi.get("bez_modelu"):
        return "informacyjne"
    if _zawiera_znacznik(konfiguracja, znaczniki_prob):
        return "proba"
    if dane.przodek_claude:
        return "podagent"
    if konfiguracja and konfiguracja.rstrip("/") == katalog_asystenta.rstrip("/"):
        return "asystent"
    if rodzaj == "aplikacja-claude" or dane.zmienne.get("CLAUDE_CODE_ENTRYPOINT") == "claude-desktop":
        return "wlasciciel-aplikacja"
    if miejsce["id"]:
        return "miejsce"
    if dane.konto_z_logowaniem and flagi["tryb"] == "interaktywny":
        return "wlasciciel-terminal"
    if jednostka_cgroup(dane.cgroup) or dane.zmienne.get("CLAUDE_CODE_ENTRYPOINT", "").startswith("sdk"):
        return "aplikacja"
    return "inne"


def rozpoznaj(dane: DaneProcesu, serwer: str, magazyn: str, znaczniki_prob: tuple[str, ...], katalog_asystenta: str, boot_id: str) -> dict[str, Any] | None:
    """Rekord uruchomienia Claude albo `None`, gdy proces nie jest Claude."""
    rodzaj = rodzaj_binarki(dane.exe, dane.argv, magazyn)
    if rodzaj is None:
        return None
    flagi = parsuj_flagi(dane.argv)
    miejsce = miejsce_z_uruchomienia(flagi, dane.zmienne, dane.argv)
    konfiguracja = dane.zmienne.get("CLAUDE_CONFIG_DIR")
    projekt = projekt_z_katalogu(konfiguracja) or projekt_z_katalogu(dane.cwd) or projekt_z_katalogu(dane.exe)
    wersja = wersja_binarki(dane.exe, dane.argv)
    model = flagi["model"] or dane.zmienne.get("ANTHROPIC_MODEL")
    return {
        "klucz": f"{boot_id}:{dane.pid}:{dane.start}",
        "serwer": serwer,
        "pid": dane.pid,
        "ppid": dane.ppid,
        "start": dane.start_s,
        "konto": dane.konto,
        "uid": dane.uid,
        "binarka": {"sciezka": _bez_usunietego(dane.exe) or (dane.argv[0] if dane.argv else None), "rodzaj": rodzaj, "wersja": wersja, "etap": etap_binarki(dane.argv)},
        "kategoria": kategoria(dane, rodzaj, flagi, miejsce, znaczniki_prob, katalog_asystenta),
        "tryb": flagi["tryb"],
        "model": model,
        "wysilek": flagi["wysilek"],
        "flagi": {k: v for k, v in flagi.items() if k not in ("model", "wysilek", "tryb", "bez_modelu")},
        "bez_modelu": bool(flagi.get("bez_modelu")),
        "polecenie": oczysc_polecenie(polecenie_bez_tresci(dane.argv), MAKS_POLECENIA),
        "katalog_roboczy": dane.cwd,
        "jednostka": jednostka_cgroup(dane.cgroup),
        "projekt": projekt,
        "projekt_nazwa": nazwa_projektu(projekt),
        "miejsce": miejsce,
        "zmienne": dane.zmienne,
        "wejscie": dane.zmienne.get("CLAUDE_CODE_ENTRYPOINT"),
        "uwierzytelnienie": dane.uwierzytelnienie,
        "managed_settings_digest": dane.managed_settings_digest,
    }
