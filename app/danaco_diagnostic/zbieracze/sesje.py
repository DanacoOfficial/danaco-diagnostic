"""Sesje Claude Code i agentów: procesy z tabeli procesów oraz katalogi sesji (ustawienie `sesje`, np. /danaco-nexus/danaco-users/sessions)."""

import json
import os
import pwd
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..kontekst import Kontekst, bezpiecznie, iso, zaokraglij
from ..opisy_uslug import nazwa_projektu, projekt_z_katalogu
from .procesy import Proces, do_slownika, zmienne_procesu

WZOR_WERSJI = re.compile(r"/(?:ccd-cli|claude-code|code-cli/wersje)/(\d+(?:\.\d+)+)")
WZOR_CODE_CLI = re.compile(r"^\S*/code-cli/")
WZOR_KOMENTARZA_HTML = re.compile(r"<!--.*?(?:-->|\Z)", re.DOTALL)
# Wiersz w całości w nawiasach to podpowiedź szablonu README sesji („(cel sesji - uzupełnia agent)”), nie treść.
WZOR_PODPOWIEDZI_SZABLONU = re.compile(r"^\(.*\)$")
POWLOKI_BEZ_LOGOWANIA = ("nologin", "false")
AKCJA_ZAKONCZENIA = "zakoncz-sesje-claude"
# Rodzaje sesji: właściciel w aplikacji Claude (połączenie z komputera) albo w terminalu, podagent sesji, asystent programu
# diagnostycznego, Code CLI aplikacji (Nexus i inne miejsca projektów) oraz pozostałe uruchomienia (programy, SDK).
KATEGORIE = ("wlasciciel-aplikacja", "wlasciciel-terminal", "podagent", "asystent", "aplikacja", "inne")
WZOR_IDENTYFIKATORA = re.compile(r"--resume[= ]([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})")
# Jedyna definicja „sesji aktywnej” w programie: ochrona procesu przed zakończeniem i stan grupy w porządku procesów. Sesja Claude bywa
# długo bez zapisu transkryptu (praca modelu, czekanie na narzędzie), więc krótszy próg uznawałby ją za bezczynną w trakcie pracy.
AKTYWNA_DO_S = 1800
NIEZNANA_UZNAWANA_ZA_AKTYWNA_DO_S = 3600
ODSWIEZANIE_KATALOGU_S = 30
MIN_CPU_AKTYWNEJ_PROC = 0.5
MAKS_ROZBIEZNOSC_STARTU_S = 180
# Czas „utworzono” w sesja.json jest obcięty do pełnej sekundy, a start procesu liczony z btime ma ułamek sekundy.
TOLERANCJA_STARTU_S = 2


def tekst_sekcji(tekst: str, tytul: str) -> str | None:
    """Treść sekcji `## <tytul>` README sesji bez komentarzy HTML, podpowiedzi szablonu i pustych wierszy; None, gdy nic nie zostaje."""
    tekst = WZOR_KOMENTARZA_HTML.sub("", tekst)
    wiersze = tekst.splitlines()
    szukany = "## " + tytul.lower()
    for i, wiersz in enumerate(wiersze):
        if wiersz.strip().lower() != szukany:
            continue
        tresc = []
        for nastepny in wiersze[i + 1:]:
            if nastepny.startswith("#"):
                break
            if nastepny.strip() and not WZOR_PODPOWIEDZI_SZABLONU.match(nastepny.strip()):
                tresc.append(nastepny.strip())
        return "\n".join(tresc) or None
    return None


ETAPY_APLIKACJI = {"staging": "staging", "production": "produkcja"}


def miejsce_aplikacji(sciezka: str | None) -> str | None:
    """Projekt, dla którego działa Code CLI aplikacji, z katalogu konfiguracji albo roboczego (np. „Nexus 1.0 (staging)” dla katalogu etapu `staging`)."""
    nazwa = nazwa_projektu(projekt_z_katalogu(sciezka))
    if nazwa is None or sciezka is None:
        return nazwa
    czesci = sciezka.split("/")
    for etap, opis in ETAPY_APLIKACJI.items():
        if etap in czesci:
            return f"{nazwa} ({opis})"
    return nazwa


def konto_z_logowaniem(konto: str) -> bool:
    """Czy konto ma powłokę logowania (konto człowieka), a nie jest kontem usługi."""
    try:
        powloka = pwd.getpwnam(konto).pw_shell
    except KeyError:
        return False
    return not powloka.endswith(POWLOKI_BEZ_LOGOWANIA)


def kategoria_procesu(k: Kontekst, p: Proces, po_pid: dict[int, Proces]) -> tuple[str, str | None]:
    """Rodzaj sesji Claude i miejsce (projekt) dla Code CLI aplikacji."""
    if _rodzaj(p, po_pid) == "podagent":
        return "podagent", None
    konfiguracja = zmienne_procesu(k, p).get("CLAUDE_CONFIG_DIR")
    if konfiguracja and os.path.normpath(konfiguracja) == str(k.ustawienia.katalog_danych_asystenta / "konfiguracja"):
        return "asystent", None
    program = p.argv[0] if p.argv else ""
    # Aplikacja Claude uruchamia sesję przez interpreter (`python3 …/.claude/remote/ccd-cli/<wersja>`), więc ścieżkę sprawdza się też w pierwszym argumencie.
    if "/.claude/remote/" in " ".join(p.argv[:2]):
        return "wlasciciel-aplikacja", None
    if WZOR_CODE_CLI.search(program) or _rodzaj(p, po_pid) == "nexus":
        return "aplikacja", miejsce_aplikacji(konfiguracja or p.cwd)
    if konto_z_logowaniem(p.uzytkownik):
        return "wlasciciel-terminal", None
    return "inne", None


class StanSesji:
    def __init__(self) -> None:
        self.pobrano = 0.0
        self.rekordy: list[dict[str, Any]] = []


def _czas_sesji(tekst: Any) -> float | None:
    if not isinstance(tekst, str):
        return None
    try:
        return datetime.strptime(tekst.removesuffix(" UTC"), "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp()
    except ValueError:
        return None


def _zmiana_transkryptu(katalog: Path, dane: dict[str, Any]) -> float | None:
    """Czas ostatniego zapisu transkryptu sesji. Claude Code dopisuje do niego każdą wiadomość i wynik narzędzia, a
    sesja.json zmienia się tylko przy zdarzeniach sesji (polecenie, koniec odpowiedzi, start podagenta)."""
    sciezki = [katalog / "transkrypt.jsonl"]
    zrodla = dane.get("transkrypt_zrodla")
    if isinstance(zrodla, dict):
        sciezki += [Path(s) for s in zrodla.values() if isinstance(s, str) and s.startswith("/")]
    czasy = []
    for sciezka in sciezki:
        try:
            czasy.append(sciezka.stat().st_mtime)
        except OSError:
            continue
    return max(czasy, default=None)


def rekordy(k: Kontekst) -> list[dict[str, Any]]:
    """Dane techniczne sesji z katalogów sesji (sesja.json), odświeżane najwyżej co 30 s. Interfejs dla `porzadek` (A03-24)."""
    stan = k.pamiec("sesje", StanSesji)
    teraz = time.monotonic()
    if stan.pobrano and teraz - stan.pobrano < ODSWIEZANIE_KATALOGU_S:
        return stan.rekordy
    wpisy: list[dict[str, Any]] = []
    try:
        konta = sorted(w for w in k.ustawienia.sesje.iterdir() if w.is_dir())
    except OSError:
        konta = []
    for konto in konta:
        try:
            katalogi = sorted(w for w in konto.iterdir() if w.is_dir())
        except OSError:
            continue
        for katalog in katalogi:
            try:
                dane = json.loads((katalog / "sesja.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                dane = {}
            if not isinstance(dane, dict):
                dane = {}
            wpisy.append({
                "konto": konto.name,
                "katalog": str(katalog),
                "identyfikator": dane.get("session_id"),
                "nazwa": dane.get("nazwa"),
                "cwd": dane.get("cwd"),
                "aktywna": isinstance(dane.get("stan"), str) and dane["stan"].startswith("aktywna"),
                "ostatnia_aktywnosc": _czas_sesji(dane.get("ostatnia_aktywnosc")),
                "utworzono": _czas_sesji(dane.get("utworzono")),
                "zmiana_transkryptu": _zmiana_transkryptu(katalog, dane),
            })
    stan.pobrano, stan.rekordy = teraz, wpisy
    return wpisy


def rekord_procesu(k: Kontekst, p: Proces) -> dict[str, Any] | None:
    """Rekord sesji pasujący do procesu Claude Code: po identyfikatorze z polecenia, nazwie sesji ze środowiska albo czasie startu. Interfejs dla `porzadek`."""
    zapisane = rekordy(k)
    dopasowanie = WZOR_IDENTYFIKATORA.search(" ".join(p.argv))
    if dopasowanie:
        return next((r for r in zapisane if r["identyfikator"] == dopasowanie.group(1)), None)
    nazwa = zmienne_procesu(k, p).get("CLAUDE_CODE_SESSION_NAME")
    if nazwa:
        kandydaci = [r for r in zapisane if r["nazwa"] == nazwa and r["konto"] == p.uzytkownik and r["aktywna"]]
        if kandydaci:
            return max(kandydaci, key=lambda r: r["ostatnia_aktywnosc"] or 0.0)
    zalozone = [
        r for r in zapisane
        if r["konto"] == p.uzytkownik and r["utworzono"] is not None
        and -TOLERANCJA_STARTU_S <= r["utworzono"] - p.start_s <= MAKS_ROZBIEZNOSC_STARTU_S
        and (r["cwd"] is None or r["cwd"] == p.cwd)
    ]
    return min(zalozone, key=lambda r: abs(r["utworzono"] - p.start_s)) if zalozone else None


def ostatni_slad(rekord: dict[str, Any]) -> float | None:
    """Ostatnia znana praca w sesji: zdarzenie zapisane w sesja.json albo zapis transkryptu, co nastąpiło później. Interfejs dla `porzadek`."""
    return max((c for c in (rekord["ostatnia_aktywnosc"], rekord["zmiana_transkryptu"]) if c is not None), default=None)


# Dawne nazwy prywatne używane przez `porzadek` i testy — aliasy do fali 3 (A03-24).
_rekordy = rekordy
_rekord_procesu = rekord_procesu
_ostatni_slad = ostatni_slad


def czy_aktywna(k: Kontekst, p: Proces) -> bool:
    """Czy w sesji Claude Code trwa albo niedawno trwała praca. Sesja jest nieaktywna dopiero wtedy, gdy wiadomo, że
    przez 10 minut prawie nie używała procesora, a od 30 minut nie zapisała transkryptu ani zdarzenia niezakończonej
    sesji (sesja.json); sesja bez zapisu na dysku — gdy przy tym działa dłużej niż godzinę."""
    if p.cpu_10min is None or p.cpu_10min > MIN_CPU_AKTYWNEJ_PROC:
        return True
    rekord = rekord_procesu(k, p)
    teraz = k.teraz_unix()
    if rekord is not None and (rekord["ostatnia_aktywnosc"] is not None or rekord["zmiana_transkryptu"] is not None):
        slady = [rekord["zmiana_transkryptu"], rekord["ostatnia_aktywnosc"] if rekord["aktywna"] else None]
        ostatni = max((s for s in slady if s is not None), default=None)
        return ostatni is not None and teraz - ostatni < AKTYWNA_DO_S
    return teraz - p.start_s < NIEZNANA_UZNAWANA_ZA_AKTYWNA_DO_S


def _potomkowie(korzen: Proces, dzieci: dict[int, list[Proces]]) -> list[Proces]:
    wynik: list[Proces] = []
    do_przejrzenia = list(dzieci.get(korzen.pid, []))
    while do_przejrzenia and len(wynik) < 5000:
        biezacy = do_przejrzenia.pop()
        wynik.append(biezacy)
        do_przejrzenia.extend(dzieci.get(biezacy.pid, []))
    return wynik


def _rodzaj(p: Proces, po_pid: dict[int, Proces]) -> str:
    if p.uzytkownik == "danaco-nexus-agent" or "danaco-nexus" in p.cgroup:
        return "nexus"
    biezacy = po_pid.get(p.ppid)
    for _ in range(64):
        if biezacy is None or biezacy.pid <= 1:
            return "sesja"
        if biezacy.claude:
            return "podagent"
        biezacy = po_pid.get(biezacy.ppid)
    return "sesja"


def osierocona(p: Proces, po_pid: dict[int, Proces], kategoria: str) -> bool:
    """Sesja właściciela (terminal albo aplikacja), której proces stracił rodzica: połączenie SSH albo terminal się zerwał, a proces przejął
    init albo menedżer usług konta. Taka sesja nikomu nie odpowiada — można ją zamknąć albo przejąć (wznowić) z innego terminala."""
    if kategoria not in ("wlasciciel-terminal", "wlasciciel-aplikacja"):
        return False
    rodzic = po_pid.get(p.ppid)
    return rodzic is None or rodzic.pid <= 1 or _program(rodzic) in ("systemd", "init")


def _program(p: Proces) -> str:
    return os.path.basename(p.argv[0].split(" ", 1)[0]) if p.argv else p.comm


def czesc_uruchamiacza(p: Proces, po_pid: dict[int, Proces]) -> bool:
    """Aplikacja Claude uruchamia Code CLI w sandboxie: program → `bwrap` → Code CLI. Sandbox i Code CLI pod nim to ta sama sesja co program
    na górze, a nie podagenci: bez tego każda sesja miałaby na liście dwa dodatkowe wiersze „podagent”."""
    if not p.claude:
        return False
    if _program(p) == "bwrap":
        return True
    rodzic = po_pid.get(p.ppid)
    return rodzic is not None and rodzic.claude and _program(rodzic) == "bwrap"


def _claude(k: Kontekst) -> list[dict[str, Any]]:
    tabela: list[Proces] = k.tabela_procesow
    po_pid = {p.pid: p for p in tabela}
    dzieci: dict[int, list[Proces]] = {}
    for p in tabela:
        dzieci.setdefault(p.ppid, []).append(p)
    wynik = []
    for p in tabela:
        if not p.claude or p.stan == "Z" or czesc_uruchamiacza(p, po_pid):
            continue
        potomkowie = _potomkowie(p, dzieci)
        rekord = rekord_procesu(k, p)
        wersja = WZOR_WERSJI.search(" ".join(p.argv))
        nazwa = (rekord or {}).get("nazwa") or zmienne_procesu(k, p).get("CLAUDE_CODE_SESSION_NAME")
        cpu = [x.cpu_proc for x in (p, *potomkowie) if x.cpu_proc is not None]
        opis = do_slownika(k, p, po_pid)
        kategoria, miejsce = kategoria_procesu(k, p, po_pid)
        # Każdą sesję, także w użyciu i będącą usługą tej strony, właściciel może zakończyć osobną akcją z wyraźnym opisem skutku w oknie potwierdzenia.
        akcje = [*opis["akcje"], AKCJA_ZAKONCZENIA] if p.stan != "Z" else opis["akcje"]
        wynik.append({
            **{pole: opis[pole] for pole in ("pid", "start", "niemozliwe", "niemozliwe_rodzaj", "skutek", "ryzyko", "krytyczny", "krytyczny_rodzaj")},
            "w_uzyciu": bool(k.czy_sesja_aktywna(p)),
            "akcje": akcje,
            "kategoria": kategoria,
            "miejsce": miejsce,
            "konto": p.uzytkownik,
            "nazwa": nazwa,
            "katalog_roboczy": p.cwd,
            "od": iso(p.start_s),
            "pamiec_b": sum(x.pss_b for x in (p, *potomkowie)),
            "cpu_proc": zaokraglij(sum(cpu)) if cpu else None,
            "wersja": wersja.group(1) if wersja else None,
            "podprocesy": len(potomkowie),
            "rodzaj": _rodzaj(p, po_pid),
            "osierocona": osierocona(p, po_pid, kategoria),
            "ostatnia_aktywnosc": iso(ostatni_slad(rekord)) if rekord else None,
        })
    wynik.sort(key=lambda s: (s["od"] or "", s["pid"]))
    return wynik


def liczba_sesji(k: Kontekst) -> int:
    """Ile jest sesji Claude Code (bez podagentów i agentów Nexusa) w tabeli procesów z kontekstu."""
    po_pid = {p.pid: p for p in k.tabela_procesow}
    return sum(1 for p in k.tabela_procesow if p.claude and p.stan != "Z" and _rodzaj(p, po_pid) == "sesja" and not czesc_uruchamiacza(p, po_pid))


def _katalogi(k: Kontekst) -> list[dict[str, Any]]:
    po_koncie: dict[str, dict[str, Any]] = {}
    for rekord in rekordy(k):
        wpis = po_koncie.setdefault(rekord["konto"], {"konto": rekord["konto"], "aktywne": 0, "razem": 0, "ostatnia_aktywnosc": None})
        wpis["razem"] += 1
        wpis["aktywne"] += 1 if rekord["aktywna"] else 0
        if rekord["ostatnia_aktywnosc"] and (wpis["ostatnia_aktywnosc"] or 0) < rekord["ostatnia_aktywnosc"]:
            wpis["ostatnia_aktywnosc"] = rekord["ostatnia_aktywnosc"]
    for wpis in po_koncie.values():
        wpis["ostatnia_aktywnosc"] = iso(wpis["ostatnia_aktywnosc"])
    return sorted(po_koncie.values(), key=lambda w: w["konto"])


def zbierz(k: Kontekst) -> dict[str, Any]:
    return {
        "claude": bezpiecznie("sesje.claude", "Nie udało się ustalić sesji Claude Code z listy procesów.", lambda: _claude(k), z_lista=True),
        "katalogi": bezpiecznie("sesje.katalogi", "Nie udało się odczytać katalogów sesji.", lambda: _katalogi(k), z_lista=True),
    }


def podlacz(k: Kontekst) -> None:
    """Ustawia w kontekście ocenę aktywności sesji używaną przy ocenie możliwości zakończenia procesu."""
    k.czy_sesja_aktywna = lambda proces: czy_aktywna(k, proces)

