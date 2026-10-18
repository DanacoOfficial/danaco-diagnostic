"""Centrum zleceń agentów: odczyt stanu programu zespołu agentów (część A) i wywołania jego funkcji z panelu.

Źródła (tylko odczyt, usługa panelu czyta jako root; ACL grupy `danaco-official` daje ten sam dostęp kontom ludzi):
- agenci w tle: `<cache>/accounts/<danaco-official|danaco-agent|danaco-diagnostic-agent>/agenci-w-tle/<sesja>/<nr>/agent.json` (stan, tury, `koszt_usd`, `budget_usd`, `konto_modelu`,
  ostatni krok) i `przebieg.jsonl` (ogon podglądu, sekrety zredagowane);
- zlecenia zespołów: `<cache>/system/work-orders/*.json` (nazwa pliku `<konto>-<sesja8>.json`; format v1 czytany tolerancyjnie, klucze angielskie); gdy program zespołu jeszcze nie eksportuje
  zleceń, zespół to agenci jednej sesji (źródło `agenci`);
- sprawy „czeka na Danaco Official”: `<cache>/system/work-decisions/*.json` (wersja 1: panel tylko pokazuje; rozstrzygnięcie w oknie sesji).

Sterowanie nie powiela logiki programu zespołu: zatrzymanie, wiadomość, wstrzymanie i wznowienie to polecenia `background_agents.py` (`danaco-config/danaco-mcp-programs-config`) uruchamiane przez
`systemd-run --uid=<konto agenta>` (katalog agenta należy do konta sesji zlecającej). Start nowego zlecenia wymaga sesji Code CLI zlecającej (powiadomienie agenta głównego o wyniku,
tryby `/agent-…`), więc panel zapisuje go jako pozycję kolejki dla programu zespołu (`data/orders/queue/<id>.json`), a nie uruchamia podagenta sam. Moduł nie ma własnego stanu zlecenia.
Programy zewnętrzne uruchamia jedna funkcja `uruchom`, którą testy podmieniają.
"""

import json
import os
import re
import socket
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ...kontekst import iso, unix_z_iso
from ...pliki import zapisz_atomowo

# Wartości wpisane na stałe: korzeń serwera z nazwy hosta, katalog pamięci podręcznej i konta z agentami w tle (katalog konta nazywa się tak jak użytkownik;
# asystent panelu to `danaco-diagnostic-agent`). Do przeniesienia do ustawień w następnej iteracji (D-56).
SERWER = socket.gethostname().split(".")[0]
CACHE = Path("/") / SERWER / "danaco-cache"
KONTA = ("danaco-official", "danaco-agent", "danaco-diagnostic-agent")
# Dawna nazwa konta asystenta panelu: identyfikatory agentów i nazwy plików zleceń zapisane pod nią są nadal odczytywane i tłumaczone na nową nazwę;
# nowe wpisy powstają pod nową (tymczasowo, do czasu zmiany nazw w danych programu zespołu).
DAWNE_NAZWY_KONT = {"danaco-diagnostic": "danaco-diagnostic-agent"}
LIMIT_AGENTOW_NA_SESJE = 8
MAKS_AGENTOW = 300
MAKS_ZLECEN = 60
MAKS_SPRAW = 100
MAKS_PLIKOW = 200
STANY_PRACY = ("uruchamianie", "pracuje")
STANY_KONCOWE = ("gotowy", "zakonczony", "blad", "zatrzymany")
STANY_NAZWY = {"uruchamianie": "Uruchamianie", "pracuje": "Pracuje", "wstrzymany": "Wstrzymany", "gotowy": "Gotowy (czeka na wiadomość)", "zakonczony": "Zakończony", "blad": "Błąd", "zatrzymany": "Zatrzymany"}
# Stan zlecenia w słowniku panelu; słownik programu zespołu (klucze angielskie) jest tłumaczony tolerancyjnie.
STANY_ZLECEN = {
    "running": "pracuje", "active": "pracuje", "working": "pracuje", "pracuje": "pracuje", "paused": "wstrzymane", "wstrzymane": "wstrzymane", "waiting": "czeka", "blocked": "czeka",
    "czeka": "czeka", "done": "zakonczone", "completed": "zakonczone", "finished": "zakonczone", "zakonczone": "zakonczone", "failed": "blad", "error": "blad", "blad": "blad",
    "stopped": "zatrzymane", "cancelled": "zatrzymane", "zatrzymane": "zatrzymane",
}
STANY_ZLECEN_NAZWY = {"pracuje": "Pracuje", "wstrzymane": "Wstrzymane", "czeka": "Czeka", "zakonczone": "Zakończone", "blad": "Błąd", "zatrzymane": "Zatrzymane", "nieznany": "Nieznany"}
STANY_SPRAW_ZAMKNIETE = ("resolved", "closed", "accepted", "rejected", "done", "rozstrzygnieta", "zamknieta")
TYPY_AGENTOW = ("ogolny", "rozpoznanie", "wykonawca", "planowanie", "weryfikator")
WYSILKI = ("low", "medium", "high")  # wartości pola `effort` zlecenia (klucze angielskie programu zespołu, kontrakt §8)
WZOR_AGENTA = re.compile(r"^(danaco-official|danaco-agent|danaco-diagnostic-agent|danaco-diagnostic):([A-Za-z0-9_.-]{1,120}):([0-9]{1,4})$")
WZOR_ZLECENIA = re.compile(r"^[A-Za-z0-9_.:-]{1,160}$")
WZOR_PLIKU_ZLECEN = re.compile(r"^(danaco-official|danaco-agent|danaco-diagnostic-agent|danaco-diagnostic)-([A-Za-z0-9_.]{1,40})$")
SEKRETY = (
    re.compile(r"sk-[A-Za-z0-9_-]{16,}"),
    re.compile(r"(?i)(bearer|token|password|passwd|hasło|haslo|secret|api[_-]?key|authorization)(\s*[=:]\s*|\s+)[^\s\"',;]{6,}"),
    re.compile(r"\b(?=[A-Za-z0-9+_-]*[0-9])(?=[A-Za-z0-9+_-]*[A-Z])(?=[A-Za-z0-9+_-]*[a-z])[A-Za-z0-9+_-]{40,}={0,2}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
)
WZOR_PODPISU = re.compile(r"\[?\s*Danaco\s+(?:Official\s+Agent|Admin\s+Official)\s*[—–-]\s*w\s+imieniu[^\].\n]*\]?", re.IGNORECASE)
MAKS_OGON_B = 256 * 1024
MAKS_WIERSZY_SLADU = 200
LIMIT_CZASU_POLECENIA_S = 30.0
LIMIT_CZASU_STOP_S = 25.0
CZAS_STOP_WSZYSTKICH_S = 20.0
POLECENIE_PRZEJECIA = "danaco-session-takeover --info"

# Odczytane `agent.json` według ścieżki: (czas zmiany, rozmiar, dane); czytane i zmieniane z wątków HTTP i nadzoru, więc pod blokadą.
_pamiec_agentow: dict[str, tuple[int, int, dict[str, Any]]] = {}
_blokada_pamieci = threading.Lock()


class BladZlecen(Exception):
    """Błąd operacji centrum zleceń z komunikatem po polsku i kodem odpowiedzi API."""

    def __init__(self, kod: str, komunikat: str) -> None:
        super().__init__(komunikat)
        self.kod = kod
        self.komunikat = komunikat


def uruchom(argv: list[str], czas_s: float = LIMIT_CZASU_POLECENIA_S) -> tuple[int, str, str]:
    """Jedyne miejsce uruchamiania programów zewnętrznych: kod wyjścia, stdout i stderr (124 po przekroczeniu czasu, 127 przy braku programu)."""
    try:
        wynik = subprocess.run(argv, capture_output=True, text=True, timeout=czas_s, stdin=subprocess.DEVNULL, check=False,
                               env={"PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C.UTF-8"})
    except subprocess.TimeoutExpired:
        return 124, "", f"przekroczono limit czasu {czas_s:g} s"
    except OSError as blad:
        return 127, "", str(blad)
    return wynik.returncode, wynik.stdout, wynik.stderr


def teraz_iso(chwila: float | None = None) -> str:
    """Czas w zapisie „RRRR-MM-DDTGG:MM:SSZ” (UTC) — ten sam co w całym programie (`kontekst.iso`)."""
    return str(iso(time.time() if chwila is None else chwila))


def sekundy(tekst: Any) -> float | None:
    """Sekundy od 1970 z czasu w zapisie programu; `None` dla pustej albo niepoprawnej wartości (`kontekst.unix_z_iso`)."""
    return unix_z_iso(tekst if isinstance(tekst, str) else None)


def czytaj_json(sciezka: Path) -> Any:
    try:
        return json.loads(sciezka.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def zapisz_json_atomowo(sciezka: Path, dane: Any, tryb: int = 0o644) -> None:
    """Zapis JSON (czytelny, z końcem wiersza) przez wspólny zapis atomowy programu (`pliki.zapisz_atomowo`)."""
    zapisz_atomowo(sciezka, json.dumps(dane, ensure_ascii=False, indent=2) + "\n", tryb)


def czysc(tekst: Any, limit: int) -> str:
    """Tekst z agenta do widoku: sekrety zredagowane, podpis nadzorcy usunięty (pliki wymiany nie są kanałem podpisu), białe znaki zwinięte, długość ograniczona."""
    wynik = WZOR_PODPISU.sub("[podpis usunięty]", str(tekst or ""))
    for wzor in SEKRETY:
        wynik = wzor.sub("[zredagowano]", wynik)
    wynik = " ".join(wynik.split())
    return wynik if len(wynik) <= limit else wynik[: max(limit - 1, 1)] + "…"


def proces_zyje(pid: Any) -> bool:
    try:
        os.kill(int(pid), 0)
    except (OSError, TypeError, ValueError):
        return False
    try:  # zombie nie jest żywym procesem
        with open(f"/proc/{int(pid)}/stat", encoding="utf-8") as plik:
            return plik.read().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return False


def liczba(wartosc: Any, domyslna: float = 0.0) -> float:
    return float(wartosc) if isinstance(wartosc, (int, float)) and not isinstance(wartosc, bool) else domyslna


def nazwa_konta(konto: str) -> str:
    """Aktualna nazwa katalogu konta: dawna nazwa konta asystenta panelu jest tłumaczona na nową, pozostałe wracają bez zmian."""
    return DAWNE_NAZWY_KONT.get(konto, konto)


def katalog_agentow(cache: Path, konto: str) -> Path:
    return cache / "accounts" / konto / "agenci-w-tle"


def id_agenta(konto: str, sesja: str, nr: int) -> str:
    return f"{konto}:{sesja}:{nr}"


def rozbierz_id_agenta(identyfikator: Any) -> tuple[str, str, int]:
    trafienie = WZOR_AGENTA.match(identyfikator) if isinstance(identyfikator, str) else None
    if trafienie is None or ".." in trafienie.group(2) or trafienie.group(2).startswith("."):
        raise BladZlecen("zle-zadanie", "Identyfikator agenta ma postać konto:sesja:numer.")
    return nazwa_konta(trafienie.group(1)), trafienie.group(2), int(trafienie.group(3))


def _agent(konto: str, sesja: str, nr: int, katalog: Path, teraz: float) -> dict[str, Any] | None:
    plik = katalog / "agent.json"
    try:
        info = plik.stat()
    except OSError:
        return None
    klucz = str(plik)
    with _blokada_pamieci:
        wpis = _pamiec_agentow.get(klucz)
    if wpis is not None and wpis[0] == info.st_mtime_ns and wpis[1] == info.st_size:
        dane = wpis[2]
    else:
        dane = czytaj_json(plik)
        if not isinstance(dane, dict):
            return None
        with _blokada_pamieci:
            _pamiec_agentow[klucz] = (info.st_mtime_ns, info.st_size, dane)
    stan = str(dane.get("stan") or "nieznany")
    blad = czysc(dane.get("blad"), 200)
    if stan in STANY_PRACY and not proces_zyje(dane.get("pid_runnera")):
        stan, blad = "blad", blad or "proces w tle zakończył się bez zapisu stanu"
    start = sekundy(dane.get("start"))
    koniec = sekundy(dane.get("koniec")) if stan in STANY_KONCOWE else None
    try:
        aktywnosc = (katalog / "przebieg.jsonl").stat().st_mtime
    except OSError:
        aktywnosc = info.st_mtime
    return {
        "id": id_agenta(konto, sesja, nr), "konto": konto, "sesja": sesja, "nr": nr, "typ": czysc(dane.get("typ"), 30), "model": czysc(dane.get("model"), 40),
        "opis": czysc(dane.get("opis"), 120), "stan": stan, "stan_nazwa": STANY_NAZWY.get(stan, stan), "start": dane.get("start") if start else None, "koniec": dane.get("koniec") if koniec else None,
        "czas_s": int(max((koniec or teraz) - start, 0)) if start else None, "tur": int(liczba(dane.get("tur"))), "max_tur": int(liczba(dane.get("max_turns"))) or None,
        "koszt_usd": round(liczba(dane.get("koszt_usd")), 4), "budzet_usd": liczba(dane.get("budget_usd")) or None, "konto_modelu": czysc(dane.get("konto_modelu"), 20) or None,
        "rola": czysc(dane.get("role") or dane.get("typ"), 40), "zlecenie": czysc(dane.get("order_id"), 80) or None, "ostatni_krok": czysc(dane.get("ostatni_krok"), 200), "blad": blad,
        "ostatnia_aktywnosc": teraz_iso(aktywnosc), "zadanie": czysc(dane.get("zadanie"), 400),
    }


def agenci(cache: Path, teraz: float | None = None) -> list[dict[str, Any]]:
    """Wszyscy agenci w tle trzech kont od najnowszych (≤ 300); stan „pracuje” bez żywego procesu to błąd, jak w programie zespołu."""
    teraz = time.time() if teraz is None else teraz
    wynik: list[dict[str, Any]] = []
    for konto in KONTA:
        baza = katalog_agentow(cache, konto)
        try:
            sesje = [s for s in os.scandir(baza) if s.is_dir() and not s.name.startswith(".") and s.name != "profil-cli"]
        except OSError:
            continue
        for sesja in sesje[:MAKS_PLIKOW]:
            try:
                numery = sorted(int(n.name) for n in os.scandir(sesja.path) if n.is_dir() and n.name.isdigit())
            except OSError:
                continue
            for nr in numery:
                a = _agent(konto, sesja.name, nr, Path(sesja.path) / f"{nr:03d}", teraz)
                if a is not None:
                    wynik.append(a)
    wynik.sort(key=lambda a: (a["start"] or "", a["id"]), reverse=True)
    return wynik[:MAKS_AGENTOW]


def _stan_zespolu(czlonkowie: list[dict[str, Any]]) -> str:
    stany = {a["stan"] for a in czlonkowie}
    if stany & set(STANY_PRACY):
        return "pracuje"
    if "wstrzymany" in stany:
        return "wstrzymane"
    if "gotowy" in stany:
        return "czeka"
    if "blad" in stany:
        return "blad"
    if stany == {"zatrzymany"}:
        return "zatrzymane"
    return "zakonczone"


def _zespol(identyfikator: str, tytul: str, konto: str, sesja: str, czlonkowie: list[dict[str, Any]], zrodlo: str, **dodatki: Any) -> dict[str, Any]:
    koszt = round(sum(a["koszt_usd"] for a in czlonkowie), 4)
    budzet = dodatki.pop("budzet_usd", None) or (round(sum(a["budzet_usd"] or 0 for a in czlonkowie), 4) or None)
    stan = dodatki.pop("stan", None) or _stan_zespolu(czlonkowie)
    start = min((a["start"] for a in czlonkowie if a["start"]), default=None)
    czas_s = int(max(time.time() - sekundy(start), 0)) if start and sekundy(start) is not None else None
    return {
        "id": identyfikator, "tytul": tytul, "konto": konto, "sesja": sesja, "zrodlo": zrodlo, "stan": stan, "stan_nazwa": STANY_ZLECEN_NAZWY.get(stan, stan), "start": start, "czas_s": czas_s,
        "agenci": [a["id"] for a in czlonkowie], "pracujacych": sum(1 for a in czlonkowie if a["stan"] in STANY_PRACY), "koszt_usd": dodatki.pop("koszt_usd", None) or koszt,
        "budzet_usd": budzet, "limit_minut": dodatki.pop("limit_minut", None), "zlecajacy": dodatki.pop("zlecajacy", None), "tury": sum(a["tur"] for a in czlonkowie),
        "role": dodatki.pop("role", None) or [{"rola": a["rola"] or a["typ"], "typ": a["typ"], "agent": a["id"], "stan": a["stan"]} for a in czlonkowie], **dodatki,
    }


def zlecenia(cache: Path, lista_agentow: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Zlecenia zespołów z eksportu `work-orders` (tolerancyjnie: plik z jednym zleceniem albo listą pod `orders`), uzupełnione agentami sesji; sesje bez eksportu to zespoły z samych agentów."""
    wynik: list[dict[str, Any]] = []
    uzyte: set[tuple[str, str]] = set()
    katalog = cache / "system" / "work-orders"
    try:
        pliki = sorted((p for p in katalog.glob("*.json") if p.is_file()), key=lambda p: p.stat().st_mtime, reverse=True)[:MAKS_PLIKOW]
    except OSError:
        pliki = []
    for plik in pliki:
        dane = czytaj_json(plik)
        pozycje = dane.get("orders") if isinstance(dane, dict) and isinstance(dane.get("orders"), list) else ([dane] if isinstance(dane, dict) else [])
        nazwa = WZOR_PLIKU_ZLECEN.match(plik.stem)
        for p in pozycje:
            if not isinstance(p, dict):
                continue
            konto = nazwa_konta(nazwa.group(1) if nazwa else str(p.get("account") or ""))
            sesja8 = nazwa.group(2) if nazwa else str(p.get("session") or "")[:8]
            czlonkowie = [a for a in lista_agentow if a["konto"] == konto and sesja8 and a["sesja"].startswith(sesja8)]
            if p.get("order_id") or p.get("id"):
                czlonkowie = [a for a in czlonkowie if not a["zlecenie"] or a["zlecenie"] == str(p.get("order_id") or p.get("id"))] or czlonkowie
            uzyte.add((konto, sesja8))
            stan = STANY_ZLECEN.get(str(p.get("state") or p.get("status") or "").lower())
            role = [{"rola": czysc(r.get("role") or r.get("rola"), 40), "typ": czysc(r.get("agent_type") or r.get("type") or r.get("typ"), 30), "zakres": czysc(r.get("write_scope"), 160),
                     "agent": next((a["id"] for a in czlonkowie if r.get("agent_nr") is not None and a["nr"] == r.get("agent_nr")), None), "stan": czysc(r.get("state"), 20)}
                    for r in (p.get("roles") if isinstance(p.get("roles"), list) else []) if isinstance(r, dict)][:LIMIT_AGENTOW_NA_SESJE]
            wynik.append(_zespol(
                f"{konto}-{sesja8}:{czysc(p.get('order_id') or p.get('id') or 'zespol', 60)}", czysc(p.get("title") or p.get("goal") or p.get("cel") or "Zlecenie zespołu", 160), konto, sesja8,
                czlonkowie, "work-orders", stan=stan or None, budzet_usd=liczba(p.get("budget_usd")) or None, koszt_usd=liczba(p.get("spent_usd") or p.get("cost_usd")) or None,
                limit_minut=int(liczba(p.get("max_minutes"))) or None, zlecajacy=czysc(p.get("requested_by") or p.get("owner"), 40) or None, role=role or None,
                warunki={"brak_postepu_tur": int(liczba(p.get("no_progress_turns"))) or None, "dowody": czysc(p.get("evidence"), 120) or None}))
    grupy: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for a in lista_agentow:
        grupy.setdefault((a["konto"], a["sesja"]), []).append(a)
    for (konto, sesja), czlonkowie in grupy.items():
        if any(konto == u[0] and sesja.startswith(u[1]) and u[1] for u in uzyte):
            continue
        wynik.append(_zespol(f"{konto}:{sesja}", f"Agenci sesji {sesja[:8]}", konto, sesja, czlonkowie, "agenci"))
    wynik.sort(key=lambda z: (z["stan"] != "pracuje", -(sekundy(z["start"]) or 0)))
    return wynik[:MAKS_ZLECEN]


def sprawy(cache: Path) -> list[dict[str, Any]]:
    """Sprawy do rozstrzygnięcia z `work-decisions` (format v1 czytany tolerancyjnie: lista pod `decisions` albo na górze pliku); otwarte pierwsze."""
    wynik: list[dict[str, Any]] = []
    katalog = cache / "system" / "work-decisions"
    try:
        pliki = sorted((p for p in katalog.glob("*.json") if p.is_file()))[:MAKS_PLIKOW]
    except OSError:
        return wynik
    for plik in pliki:
        dane = czytaj_json(plik)
        pozycje = dane.get("decisions") if isinstance(dane, dict) else dane
        nazwa = WZOR_PLIKU_ZLECEN.match(plik.stem)
        for p in pozycje if isinstance(pozycje, list) else []:
            if not isinstance(p, dict):
                continue
            stan = str(p.get("status") or p.get("state") or "otwarta").lower()
            utworzono = p.get("created_at") if isinstance(p.get("created_at"), (str, int, float)) else None
            wynik.append({
                "id": czysc(p.get("id"), 60) or plik.stem, "plik": plik.name[:80], "konto": nazwa_konta(nazwa.group(1)) if nazwa else None, "sesja": nazwa.group(2) if nazwa else czysc(p.get("session"), 40) or None,
                "tytul": czysc(p.get("title") or p.get("summary") or "Sprawa do rozstrzygnięcia", 200), "tresc": czysc(p.get("body") or p.get("question") or p.get("text"), 600),
                "rodzaj": czysc(p.get("kind") or p.get("type"), 30) or None, "agent": czysc(p.get("agent") or p.get("role"), 60) or None, "stan": czysc(stan, 30),
                "otwarta": stan not in STANY_SPRAW_ZAMKNIETE, "utworzono": utworzono,
            })
    wynik.sort(key=lambda s: (not s["otwarta"], str(s["utworzono"] or "")), reverse=False)
    return wynik[:MAKS_SPRAW]


def kolejka(katalog_danych: Path | None) -> list[dict[str, Any]]:
    """Zlecenia zapisane z panelu dla programu zespołu (jeszcze nie podjęte)."""
    if katalog_danych is None:
        return []
    wynik: list[dict[str, Any]] = []
    try:
        pliki = sorted((katalog_danych / "orders" / "queue").glob("*.json"), reverse=True)[:50]
    except OSError:
        return wynik
    for plik in pliki:
        dane = czytaj_json(plik)
        if isinstance(dane, dict):
            wynik.append({"id": czysc(dane.get("id"), 80), "cel": czysc(dane.get("goal"), 200), "utworzono": dane.get("created_at"), "budzet_usd": dane.get("budget_usd"), "role": dane.get("roles"), "stan": "w-kolejce"})
    return wynik


def dostepne(cache: Path) -> bool:
    return (cache / "accounts").is_dir()


def lista(cache: Path, katalog_danych: Path | None = None, teraz: float | None = None) -> dict[str, Any]:
    """Cały widok Centrum zleceń: zespoły, agenci, sprawy, kolejka panelu i statystyki."""
    teraz = time.time() if teraz is None else teraz
    if not dostepne(cache):
        return {"dostepne": False, "serwer": SERWER, "powod": "Na tym serwerze nie ma katalogu stanu agentów w tle."}
    wszyscy = agenci(cache, teraz)
    zespoly = zlecenia(cache, wszyscy)
    sprawy_dane = sprawy(cache)
    dzis = teraz_iso(teraz)[:10]
    return {
        "dostepne": True, "serwer": SERWER, "zmierzono": teraz_iso(teraz), "agenci": wszyscy, "zlecenia": zespoly, "sprawy": sprawy_dane, "kolejka": kolejka(katalog_danych),
        "silnik": program_zespolu() is not None,  # nazwa pola to kontrakt API (zadłużenie §8); w kodzie: program zespołu agentów
        "limit_agentow": LIMIT_AGENTOW_NA_SESJE,
        "statystyki": {
            "aktywne": sum(1 for z in zespoly if z["stan"] == "pracuje"), "wstrzymane": sum(1 for z in zespoly if z["stan"] == "wstrzymane"), "czeka_na_decyzje": sum(1 for s in sprawy_dane if s["otwarta"]),
            "agenci_pracujacy": sum(1 for a in wszyscy if a["stan"] in STANY_PRACY), "koszt_dzis_usd": round(sum(a["koszt_usd"] for a in wszyscy if (a["start"] or "")[:10] == dzis), 4),
            "koszt_aktywnych_usd": round(sum(a["koszt_usd"] for a in wszyscy if a["stan"] in STANY_PRACY), 4),
        },
    }


def szczegoly(cache: Path, identyfikator: str, katalog_danych: Path | None = None) -> dict[str, Any]:
    if not isinstance(identyfikator, str) or not WZOR_ZLECENIA.match(identyfikator):
        raise BladZlecen("zle-zadanie", "Identyfikator zlecenia jest niepoprawny.")
    wszyscy = agenci(cache)
    zespol = next((z for z in zlecenia(cache, wszyscy) if z["id"] == identyfikator), None)
    if zespol is None:
        raise BladZlecen("nie-znaleziono", "Nie ma takiego zlecenia (mogło zniknąć z eksportu programu zespołu).")
    return {"zlecenie": zespol, "agenci": [a for a in wszyscy if a["id"] in zespol["agenci"]], "sprawy": [s for s in sprawy(cache) if s["otwarta"] and s["sesja"] and zespol["sesja"].startswith(s["sesja"])]}


# --- przebieg agenta (ogon przebieg.jsonl) -------------------------------------------------------------------------------

def _zdarzenie(wiersz: dict[str, Any]) -> list[tuple[str, str]]:
    typ = wiersz.get("type")
    tresc = (wiersz.get("message") or {}).get("content") if isinstance(wiersz.get("message"), dict) else None
    wynik: list[tuple[str, str]] = []
    if typ == "assistant" and isinstance(tresc, list):
        for blok in tresc:
            if not isinstance(blok, dict):
                continue
            if blok.get("type") == "text" and str(blok.get("text") or "").strip():
                wynik.append(("Model", czysc(blok["text"], 300)))
            elif blok.get("type") == "tool_use":
                wejscie = blok.get("input") if isinstance(blok.get("input"), dict) else {}
                szczegol = wejscie.get("file_path") or wejscie.get("command") or wejscie.get("pattern") or wejscie.get("path") or wejscie.get("description") or ""
                wynik.append((czysc(blok.get("name"), 30) or "Narzędzie", czysc(szczegol, 240)))
    elif typ == "user" and wiersz.get("zrodlo") == "skrzynka":
        tekst = tresc[0].get("text") if isinstance(tresc, list) and tresc and isinstance(tresc[0], dict) else tresc
        wynik.append(("Wiadomość", czysc(tekst, 240)))
    elif typ == "result":
        wynik.append(("Wynik", czysc(wiersz.get("result"), 300)))
    return wynik


def slad(cache: Path, identyfikator_sesji: str, nr: Any, od: Any = None) -> dict[str, Any]:
    """Ogon `przebieg.jsonl` agenta (≤ 200 zdarzeń, sekrety zredagowane); `od` to przesunięcie w bajtach z poprzedniej odpowiedzi (przyrostowy odczyt)."""
    konto, _, sesja = (identyfikator_sesji or "").partition(":")
    try:
        numer = int(nr)
        konto, sesja, numer = rozbierz_id_agenta(f"{konto}:{sesja}:{numer}")
    except (TypeError, ValueError) as blad:
        raise BladZlecen("zle-zadanie", "Podaj zespół (konto:sesja) i numer agenta.") from blad
    plik = katalog_agentow(cache, konto) / sesja / f"{numer:03d}" / "przebieg.jsonl"
    try:
        with plik.open("rb") as strumien:
            strumien.seek(0, os.SEEK_END)
            rozmiar = strumien.tell()
            kontynuacja = od is not None and str(od).isdigit() and int(od) <= rozmiar
            start = max(int(od), rozmiar - MAKS_OGON_B) if kontynuacja else max(0, rozmiar - MAKS_OGON_B)
            poczatek_wiersza = (kontynuacja and start == int(od)) or start == 0
            strumien.seek(start)
            surowe = strumien.read()
    except OSError as blad:
        raise BladZlecen("nie-znaleziono", "Agent nie ma jeszcze przebiegu.") from blad
    wiersze = surowe.split(b"\n")
    if not poczatek_wiersza:
        wiersze = wiersze[1:]  # pierwszy wiersz ogona bywa ucięty
    zdarzenia: list[dict[str, str]] = []
    for surowy in wiersze:
        try:
            dane = json.loads(surowy.decode("utf-8", errors="replace"))
        except ValueError:
            continue
        if isinstance(dane, dict):
            zdarzenia.extend({"rodzaj": r, "tekst": t} for r, t in _zdarzenie(dane))
    return {"id": id_agenta(konto, sesja, numer), "zdarzenia": zdarzenia[-MAKS_WIERSZY_SLADU:], "przesuniecie": rozmiar}


# --- program zespołu agentów: wywołania funkcji background_agents ------------------------------------------------------------------------

SCIEZKA_PROGRAMU_ZESPOLU = Path(f"/{SERWER}/danaco-config/danaco-mcp-programs-config/background_agents.py")  # do ustawień — D-56
ZMIENNA_PROGRAMU_ZESPOLU = "DANACO_DIAGNOSTIC_PROGRAM_ZESPOLU"
ZMIENNA_PROGRAMU_ZESPOLU_DAWNA = "DANACO_DIAGNOSTIC_SILNIK_AGENTOW"  # dawna nazwa zmiennej środowiska, czytana zapasowo (D-09)


def program_zespolu() -> Path | None:
    """Plik programu zespołu agentów `background_agents.py` tego serwera (leży tam, gdzie `danaco-config`); `None`, gdy go nie ma.
    Ścieżkę nadpisuje zmienna środowiska `DANACO_DIAGNOSTIC_PROGRAM_ZESPOLU`, zapasowo dawna nazwa zmiennej."""
    sciezka = Path(os.environ.get(ZMIENNA_PROGRAMU_ZESPOLU) or os.environ.get(ZMIENNA_PROGRAMU_ZESPOLU_DAWNA) or SCIEZKA_PROGRAMU_ZESPOLU)
    return sciezka if sciezka.is_file() else None


def polecenie_programu_zespolu(konto: str, polecenie: str, sesja: str, nr: int, *argumenty: str, czas_s: float = LIMIT_CZASU_POLECENIA_S) -> str:
    """Funkcja programu zespołu (`lista|podglad|napisz|zatrzymaj|wstrzymaj|wznow`) na koncie agenta: `systemd-run --uid` daje te same prawa co sesja zlecająca, a jednostka jest jednorazowa."""
    plik = program_zespolu()
    if plik is None:
        raise BladZlecen("cel-niedozwolony", "Na tym serwerze nie działa zespół agentów w tle (brak programu background_agents.py).")
    argv = ["systemd-run", f"--uid={konto}", f"--gid={konto}", "--pipe", "--wait", "--collect", "--quiet", "--property=WorkingDirectory=/", "--setenv=PYTHONDONTWRITEBYTECODE=1",
            "/usr/bin/python3", "-I", str(plik), polecenie, sesja, str(nr), *argumenty]
    kod, wyjscie, blad = uruchom(argv, czas_s)
    if kod == 2 and polecenie in ("wstrzymaj", "wznow"):
        raise BladZlecen("niedostepne", "Program zespołu agentów nie ma jeszcze wstrzymywania agentów; zatrzymanie i wiadomości działają.")
    if kod != 0:
        raise BladZlecen("blad-wykonania", czysc(blad or wyjscie or f"kod {kod}", 240) or f"Program zespołu agentów zakończył się kodem {kod}.")
    return wyjscie


def zatrzymaj_agenta(identyfikator: str) -> str:
    konto, sesja, nr = rozbierz_id_agenta(identyfikator)
    return polecenie_programu_zespolu(konto, "zatrzymaj", sesja, nr, czas_s=LIMIT_CZASU_STOP_S)


def wyslij_wiadomosc(identyfikator: str, tekst: str) -> str:
    konto, sesja, nr = rozbierz_id_agenta(identyfikator)
    return polecenie_programu_zespolu(konto, "napisz", sesja, nr, tekst)


def wstrzymaj_agenta(identyfikator: str, wznow: bool = False) -> str:
    konto, sesja, nr = rozbierz_id_agenta(identyfikator)
    return polecenie_programu_zespolu(konto, "wznow" if wznow else "wstrzymaj", sesja, nr)


def zapisz_w_kolejce(katalog_danych: Path, zlecenie: dict[str, Any], teraz: float | None = None) -> dict[str, Any]:
    """Pozycja kolejki dla programu zespołu (wersja 1, klucze angielskie); panel nie uruchamia podagenta sam (brak sesji zlecającej)."""
    chwila = time.time() if teraz is None else teraz
    identyfikator = f"{datetime.fromtimestamp(chwila, timezone.utc):%Y%m%dT%H%M%SZ}-{os.urandom(3).hex()}"
    wpis = {"version": 1, "id": identyfikator, "created_at": teraz_iso(chwila), "requested_by": "panel", **zlecenie}
    zapisz_json_atomowo(katalog_danych / "orders" / "queue" / f"{identyfikator}.json", wpis)
    return wpis


def agenci_zespolu(cache: Path, identyfikator: str) -> list[dict[str, Any]]:
    """Agenci zlecenia z jego identyfikatora (zespół z `lista`)."""
    if not isinstance(identyfikator, str) or not WZOR_ZLECENIA.match(identyfikator):
        raise BladZlecen("zle-zadanie", "Identyfikator zlecenia jest niepoprawny.")
    wszyscy = agenci(cache)
    zespol = next((z for z in zlecenia(cache, wszyscy) if z["id"] == identyfikator), None)
    if zespol is None:
        raise BladZlecen("cel-zmienil-sie", "Tego zlecenia już nie ma na liście. Odśwież widok.")
    return [a for a in wszyscy if a["id"] in zespol["agenci"]]
