"""Wydania programu z panelu: stan, kontrola przed wydaniem, podgląd, postęp zadań i uruchamianie narzędzia wydań w osobnej jednostce systemd.

Przepływ: Kontrola → Przygotowanie → Podgląd → Wydanie → Po wydaniu; cofnięcie jednym przyciskiem; push `main` osobno.

Usługa panelu działa jako root, a `danaco-diagnostic-wydanie` odmawia jako root i w kroku instalacji restartuje usługę panelu. Dlatego wydanie idzie przez
`systemd-run --uid=<konto wydań> --unit=danaco-diagnostic-release-<id> --collect` z opakowaniem `danaco-diagnostic-release-job`: jednostka leży poza cgroupem
usługi, więc przeżywa jej restart, trzyma blokadę `flock` (jedno wydanie naraz, także względem terminala) i zapisuje stan zadania w
`releases/rollback/zadania/<id>.json` (katalog, który należy do konta wydań i nie jest wersją). Odpowiedź API jest asynchroniczna (`{id}`), a widok odpytuje
`postep`. Po restarcie usługi stan wraca z tych plików i z `releases/rollback/wydania.json`.

Moduł nie zna `Ustawienia`: wszystko liczy z katalogu projektu (`repository` i `environments/production/releases` w układzie
12.2.1, dawniej `repositories/worktrees/main` i `releases`; `environments/staging`), więc testy działają na
tymczasowym projekcie. Programy zewnętrzne (git, systemd-run, ssh, systemctl) uruchamia jedna funkcja `uruchom`, którą testy podmieniają.
"""

import fcntl
import json
import os
import re
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ...kontekst import iso, unix_z_iso
from ...pliki import zapisz_atomowo
from ...rdzen.bledy import BladAkcji

# Wartości wpisane na stałe (katalog projektu, serwery, konto wydań, PATH zadania): do przeniesienia do ustawień w następnej iteracji (D-56).
PROJEKT_DOMYSLNY = Path("/danaco-server/danaco-projects/danaco-diagnostic")
SERWER_PROJEKTU = "danaco-server"
SERWER_ZDALNY = "danaco-nexus"
KONTO_WYDAN = os.environ.get("DANACO_DIAGNOSTIC_KONTO_WYDAN", "danaco-official")
JEDNOSTKA_USLUGI = "danaco-diagnostic.service"
LIMIT_STRONY_B = 2_000_000
LIMIT_COMMITOW = 50
MIN_WOLNE_B = 512 * 1024 * 1024
PROG_PAMIECI = 0.95
SCIEZKI_WYSOKIEGO_RYZYKA = ("app/danaco_diagnostic/akcje.py", "app/danaco_diagnostic/uwierzytelnianie.py", "app/danaco_diagnostic/serwer.py")
# Trasy API, sesja, kody błędów i serwery HTTP leżą od podziału `serwer.py` w pakiecie `http/`.
PREFIKSY_WYSOKIEGO_RYZYKA = ("app/danaco_diagnostic/http/",)
PATH_ZADANIA = "/danaco-server/danaco-services/trash-fs/app/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
WZOR_ID_WYDANIA = re.compile(r"^[0-9]{8}T[0-9]{6}Z-[a-z]+(?:-[a-z]+){0,3}$")
WZOR_WERSJI = re.compile(r"^[0-9a-f]{7,40}$")
WZOR_ZRZUTU = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,78}\.png$")
WZOR_WERSJI_TESTU = re.compile(r"wersji ([0-9a-f]{7,40}):")
NAZWA_BLOKADY = ".release.lock"
MAKS_ROZMIAR_LOGU_B = 256 * 1024
MAKS_WIERSZY_OGONA = 12
STARE_ZADANIE_S = 3 * 3600
AKCJE_ZADAN = ("release-prepare", "release-run", "release-rollback", "push-main")
# Zapas dla zadań bez pola `procent` w pliku zadania (zapisuje je opakowanie `danaco-diagnostic-release-job`): etap rozpoznawany po wierszu dziennika
# narzędzia (fragment wiersza, postęp w %); najwyższy z trafionych wierszy to postęp zadania.
ETAPY = (
    ("Walidator interfejsu", 5), ("Testy jednostkowe", 12), ("Wersja ", 25), ("Testy przeglądarkowe w tle", 30), ("Staging:", 45),
    ("gotowa do wydania", 100), ("Produkcja: wersja", 55), ("Program wdrożony", 65), ("Kontrola produkcji", 75), ("Kontrola pamięci usług", 85),
    ("Pamięć ", 90), ("Kontrola pamięci:", 95), ("Powrót produkcji", 90), ("Produkcja wróciła", 100), ("na produkcji.", 100), ("Wypchnięto", 100),
)
WZOR_PAMIECI = re.compile(r"^-- Pamięć (\S+): (bez limitu|[0-9]+(?:\.[0-9]+)?) ?%? ?(?:limitu)? ?\(pomiar ([0-9]+)/([0-9]+)\)")


class BladWydania(BladAkcji):
    """Błąd operacji wydań z komunikatem po polsku i kodem odpowiedzi API; jak każdy `BladAkcji`."""


def uruchom(argv: list[str], czas_s: float = 20.0, srodowisko: dict[str, str] | None = None) -> tuple[int, str, str]:
    """Jedyne miejsce uruchamiania programów zewnętrznych: kod wyjścia, stdout i stderr (kod 124 po przekroczeniu czasu, 127 przy braku programu)."""
    try:
        wynik = subprocess.run(argv, capture_output=True, text=True, timeout=czas_s, stdin=subprocess.DEVNULL, check=False,
                               env=srodowisko or {"PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C.UTF-8"})
    except subprocess.TimeoutExpired:
        return 124, "", f"przekroczono limit czasu {czas_s:g} s"
    except OSError as blad:
        return 127, "", str(blad)
    return wynik.returncode, wynik.stdout, wynik.stderr


def projekt() -> Path:
    return Path(os.environ.get("DANACO_DIAGNOSTIC_PROJEKT", str(PROJEKT_DOMYSLNY)))


def uklad_12_2_1(korzen: Path) -> bool:
    """Układ regulaminu 12.2.1: repository/ (drzewo wydań na main) i environments/production/releases (wersje)."""
    return (korzen / "repository").is_dir() and (korzen / "environments").is_dir()


def wersje(korzen: Path) -> Path:
    """Magazyn wersji: environments/production/releases (12.2.1) albo releases/ projektu (układ przejściowy)."""
    return korzen / "environments" / "production" / "releases" if uklad_12_2_1(korzen) else korzen / "releases"


def dostepny(korzen: Path) -> bool:
    """Projekt (repozytorium, wersje) istnieje tylko na danaco-server; na innym serwerze widok jest tylko informacją."""
    return uklad_12_2_1(korzen) or ((korzen / "repositories").is_dir() and (korzen / "releases").is_dir())


def drzewo(korzen: Path) -> Path:
    return korzen / "repository" if uklad_12_2_1(korzen) else korzen / "repositories" / "worktrees" / "main"


def narzedzie(korzen: Path) -> Path:
    return drzewo(korzen) / "app" / "danaco-diagnostic-wydanie"


def opakowanie(korzen: Path) -> Path:
    return drzewo(korzen) / "app" / "danaco-diagnostic-release-job"


def katalog_zadan(korzen: Path) -> Path:
    return wersje(korzen) / "rollback" / "zadania"


def plik_blokady(korzen: Path) -> Path:
    return wersje(korzen) / NAZWA_BLOKADY


def teraz_iso() -> str:
    """Czas w zapisie „RRRR-MM-DDTGG:MM:SSZ” (UTC) — ten sam co w całym programie (`kontekst.iso`)."""
    return str(iso(time.time()))


def _git(korzen: Path, *argumenty: str, czas_s: float = 30.0) -> tuple[int, str]:
    kod, wyjscie, _ = uruchom(["git", "-c", "safe.directory=*", "-C", str(drzewo(korzen)), *argumenty], czas_s)
    return kod, wyjscie.strip()


def _czytaj_json(sciezka: Path) -> Any:
    try:
        return json.loads(sciezka.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def zapisz_json_atomowo(sciezka: Path, dane: Any) -> None:
    """Zapis JSON (czytelny, z końcem wiersza) przez wspólny zapis atomowy programu (`pliki.zapisz_atomowo`)."""
    zapisz_atomowo(sciezka, json.dumps(dane, ensure_ascii=False, indent=2) + "\n", 0o644)


# --- rejestr wydań (releases/rollback/wydania.json) -------------------------------------------------------------------

def rejestr(korzen: Path) -> list[dict[str, Any]]:
    dane = _czytaj_json(wersje(korzen) / "rollback" / "wydania.json")
    return [w for w in dane if isinstance(w, dict) and isinstance(w.get("wersja"), str)] if isinstance(dane, list) else []


def na_produkcji(wpisy: list[dict[str, Any]]) -> dict[str, Any] | None:
    return next((w for w in reversed(wpisy) if w.get("produkcja_od") and not w.get("produkcja_do")), None)


def ostatnia_gotowa(wpisy: list[dict[str, Any]]) -> dict[str, Any] | None:
    return next((w for w in reversed(wpisy) if w.get("gotowa")), None)


def poprzednia_wersja(wpisy: list[dict[str, Any]]) -> str | None:
    """Wersja, do której wraca „Cofnij”: ostatnia wersja z produkcji inna niż bieżąca."""
    biezaca = na_produkcji(wpisy)
    for wpis in reversed(wpisy):
        if wpis.get("produkcja_od") and (biezaca is None or wpis["wersja"] != biezaca["wersja"]):
            return wpis["wersja"]
    return None


def _sekundy(od: Any, do: Any) -> float | None:
    """Odstęp w sekundach między dwoma czasami w zapisie programu; `None`, gdy któregoś brakuje albo jest niepoprawny."""
    pocz, koniec = unix_z_iso(od if isinstance(od, str) else None), unix_z_iso(do if isinstance(do, str) else None)
    return None if pocz is None or koniec is None else koniec - pocz


def historia(wpisy: list[dict[str, Any]], limit: int = 20) -> list[dict[str, Any]]:
    """Wpisy z produkcji i nieudane próby, od najnowszych: wersja, czas na produkcji, wynik testu i kontroli, możliwość „Cofnij tu”."""
    wynik: list[dict[str, Any]] = []
    biezaca = na_produkcji(wpisy)
    for wpis in reversed(wpisy):
        if wpis.get("gotowa"):
            continue
        wynik.append({
            "wersja": wpis["wersja"], "od": wpis.get("produkcja_od") or wpis.get("czas"), "do": wpis.get("produkcja_do"), "test": wpis.get("test"),
            "kontrola_produkcji": wpis.get("kontrola_produkcji"), "kontrola_pamieci": wpis.get("kontrola_pamieci"), "cofniecie_z": wpis.get("cofniecie_z"),
            "na_produkcji": wpis is biezaca, "byla_na_produkcji": bool(wpis.get("produkcja_od")), "czas_s": _sekundy(wpis.get("produkcja_od"), wpis.get("produkcja_do")),
        })
        if len(wynik) >= limit:
            break
    return wynik


# --- blokada i zadania ----------------------------------------------------------------------------------------------------

def blokada_zajeta(korzen: Path) -> bool:
    """Czy narzędzie albo opakowanie trzyma blokadę wydań (próba nieblokującego `flock`; brak pliku = wolna)."""
    try:
        deskryptor = os.open(plik_blokady(korzen), os.O_RDONLY)
    except OSError:
        return False
    try:
        try:
            fcntl.flock(deskryptor, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except OSError:
            return True
        fcntl.flock(deskryptor, fcntl.LOCK_UN)
        return False
    finally:
        os.close(deskryptor)


def zadanie(korzen: Path, identyfikator: str) -> dict[str, Any] | None:
    if not WZOR_ID_WYDANIA.match(identyfikator):
        raise BladWydania("zle-zadanie", "Identyfikator zadania jest niepoprawny.")
    dane = _czytaj_json(katalog_zadan(korzen) / f"{identyfikator}.json")
    return dane if isinstance(dane, dict) else None


def ostatnie_zadanie(korzen: Path) -> dict[str, Any] | None:
    kat = katalog_zadan(korzen)
    try:
        pliki = sorted(p for p in kat.glob("*.json") if WZOR_ID_WYDANIA.match(p.stem))
    except OSError:
        return None
    return _czytaj_json(pliki[-1]) if pliki else None


def _ogon_logu(korzen: Path, identyfikator: str) -> list[str]:
    try:
        with (katalog_zadan(korzen) / f"{identyfikator}.log").open("rb") as plik:
            plik.seek(0, os.SEEK_END)
            rozmiar = plik.tell()
            plik.seek(max(0, rozmiar - MAKS_ROZMIAR_LOGU_B))
            tekst = plik.read().decode("utf-8", errors="replace")
    except OSError:
        return []
    return [w[:400] for w in tekst.splitlines() if w.strip()]


def postep_z_logu(wiersze: list[str]) -> int:
    procent = 0
    for wiersz in wiersze:
        for fragment, wartosc in ETAPY:
            if fragment in wiersz and (wiersz.startswith("--") or fragment == "Produkcja wróciła"):
                procent = max(procent, wartosc)
    return procent


def procent_z_zadania(stan: dict[str, Any]) -> int | None:
    """Postęp zapisany przez opakowanie w pliku zadania (`procent`, 0–100); `None`, gdy zadanie powstało bez tego pola (wtedy liczy się go z dziennika)."""
    procent = stan.get("procent")
    if isinstance(procent, bool) or not isinstance(procent, (int, float)) or not 0 <= procent <= 100:
        return None
    return int(procent)


def pamiec_z_logu(wiersze: list[str]) -> dict[str, float | None]:
    """Ostatni pomiar pamięci usługi na serwer (udział w limicie, `None` = bez limitu) z wierszy dziennika narzędzia."""
    wynik: dict[str, float | None] = {}
    for wiersz in wiersze:
        trafienie = WZOR_PAMIECI.match(wiersz)
        if trafienie:
            wynik[trafienie.group(1)] = None if trafienie.group(2) == "bez limitu" else round(float(trafienie.group(2)) / 100, 4)
    return wynik


def postep(korzen: Path, identyfikator: str) -> dict[str, Any]:
    """Stan zadania: stan (`w-toku`, `ok`, `blad`, `odrzucone`, `nieznane`), etap, postęp, ogon dziennika, pamięć i wpis rejestru po wydaniu.
    Etap i postęp pochodzą z pliku zadania (zapisuje je opakowanie); zadanie bez pola `procent` dostaje postęp rozpoznany z dziennika narzędzia."""
    stan = zadanie(korzen, identyfikator)
    if stan is None:
        return {"id": identyfikator, "stan": "nieznane", "etap": "Brak zapisu tego zadania.", "procent": 0, "ogon": []}
    wiersze = _ogon_logu(korzen, identyfikator)
    if stan.get("stan") == "w-toku" and (_sekundy(stan.get("start"), teraz_iso()) or 0) > STARE_ZADANIE_S and not blokada_zajeta(korzen):
        stan = {**stan, "stan": "blad", "etap": "Zadanie przerwane (brak procesu opakowania)."}
    procent = procent_z_zadania(stan)
    wynik = {**stan, "id": identyfikator, "ogon": wiersze[-MAKS_WIERSZY_OGONA:], "procent": 100 if stan.get("stan") == "ok" else (postep_z_logu(wiersze) if procent is None else procent),
             "pamiec": pamiec_z_logu(wiersze)}
    if stan.get("akcja") in ("release-run", "release-rollback") and stan.get("stan") in ("ok", "blad"):
        biezaca = na_produkcji(rejestr(korzen))
        wynik["rejestr"] = biezaca
    return wynik


def uruchom_zadanie(korzen: Path, akcja: str, polecenie_narzedzia: list[str], teraz: datetime | None = None) -> dict[str, Any]:
    """Uruchamia narzędzie wydań w osobnej jednostce systemd na koncie wydań; zwraca `{id, jednostka}`. Odmawia, gdy blokada wydań jest zajęta."""
    if akcja not in AKCJE_ZADAN:
        raise BladWydania("zle-zadanie", "Nieznane zadanie wydań.")
    if not dostepny(korzen):
        raise BladWydania("cel-niedozwolony", "Wydania uruchamia się tylko na serwerze, na którym leży projekt (danaco-server).")
    if blokada_zajeta(korzen):
        raise BladWydania("cel-niedozwolony", "Inne wydanie albo przygotowanie właśnie trwa (blokada wydań jest zajęta). Poczekaj na jego koniec.")
    for sciezka in (narzedzie(korzen), opakowanie(korzen)):
        if not sciezka.is_file():
            raise BladWydania("blad-wykonania", f"Brak programu {sciezka.name} w drzewie main.")
    chwila = teraz or datetime.now(timezone.utc)
    identyfikator = f"{chwila:%Y%m%dT%H%M%SZ}-{akcja}"
    jednostka = f"danaco-diagnostic-release-{identyfikator.lower()}"
    polecenie = [
        "systemd-run", f"--uid={KONTO_WYDAN}", f"--gid={KONTO_WYDAN}", f"--unit={jednostka}", "--collect", "--quiet", f"--property=WorkingDirectory={drzewo(korzen)}",
        f"--setenv=PATH={PATH_ZADANIA}", "--setenv=GIT_TERMINAL_PROMPT=0", "--setenv=PYTHONDONTWRITEBYTECODE=1",
        "/usr/bin/python3", str(opakowanie(korzen)), identyfikator, akcja, str(katalog_zadan(korzen)), str(plik_blokady(korzen)), "--",
        "/usr/bin/python3", str(narzedzie(korzen)), *polecenie_narzedzia,
    ]
    kod, _, blad = uruchom(polecenie, 30.0)
    if kod != 0:
        raise BladWydania("blad-wykonania", f"Nie udało się uruchomić zadania wydania ({blad.strip()[-200:] or 'brak szczegółów'}).")
    return {"id": identyfikator, "jednostka": jednostka}


# --- stan i podgląd ----------------------------------------------------------------------------------------------------

def przed_githubem(korzen: Path) -> int | None:
    kod, wyjscie = _git(korzen, "rev-list", "--count", "origin/main..main")
    return int(wyjscie) if kod == 0 and wyjscie.isdigit() else None


def _kroki(kontrola_ok: bool, gotowa: bool, aktywne: dict[str, Any] | None, po_wydaniu: bool) -> list[dict[str, str]]:
    nazwy = [("kontrola", "Kontrola"), ("przygotowanie", "Przygotowanie"), ("podglad", "Podgląd"), ("wydanie", "Wydanie"), ("po-wydaniu", "Po wydaniu")]
    if aktywne and aktywne.get("akcja") == "release-run":
        biezacy = 3
    elif po_wydaniu:
        biezacy = 4
    elif gotowa:
        biezacy = 2
    elif kontrola_ok:
        biezacy = 1
    else:
        biezacy = 0
    return [{"id": i, "etykieta": e, "stan": "gotowy" if n < biezacy else ("biezacy" if n == biezacy else "czeka")} for n, (i, e) in enumerate(nazwy)]


def stan(korzen: Path, dane: Path | None = None) -> dict[str, Any]:
    """Stan ekranu Wydania: produkcja, gotowa wersja, licznik „przed GitHubem”, kroki, blokada, ostatnie zadanie, historia i ostatnia kontrola."""
    if not dostepny(korzen):
        return {"dostepne": False, "powod": "Projekt wydań leży tylko na danaco-server; na tym serwerze widok jest tylko do odczytu."}
    wpisy = rejestr(korzen)
    produkcja = na_produkcji(wpisy)
    gotowa = ostatnia_gotowa(wpisy)
    ostatnie = ostatnie_zadanie(korzen)
    aktywne = ostatnie if ostatnie and ostatnie.get("stan") == "w-toku" else None
    kontrola_zapisana = _czytaj_json(dane / "releases" / "kontrola.json") if dane else None
    kontrola_ok = isinstance(kontrola_zapisana, dict) and not any(p.get("stan") == "blad" for p in kontrola_zapisana.get("pozycje", []))
    po_wydaniu = bool(ostatnie and ostatnie.get("akcja") == "release-run" and ostatnie.get("stan") == "ok" and not gotowa)
    return {
        "dostepne": True, "serwer": SERWER_PROJEKTU,
        "produkcja": {"wersja": produkcja["wersja"], "od": produkcja.get("produkcja_od"), "commit": produkcja.get("commit")} if produkcja else None,
        "gotowa": {k: gotowa.get(k) for k in ("wersja", "commit", "test", "czas")} if gotowa else None,
        "poprzednia": poprzednia_wersja(wpisy), "przed_githubem": przed_githubem(korzen), "blokada_zajeta": blokada_zajeta(korzen),
        "kroki": _kroki(kontrola_ok, gotowa is not None, aktywne, po_wydaniu), "zadanie": postep(korzen, ostatnie["id"]) if ostatnie and WZOR_ID_WYDANIA.match(str(ostatnie.get("id"))) else None,
        "historia": historia(wpisy), "kontrola": kontrola_zapisana, "limit_strony_b": LIMIT_STRONY_B,
    }


def _ryzyko(pliki: list[str], zmienione_wiersze: int) -> dict[str, str]:
    wysokie = [p for p in pliki if p in SCIEZKI_WYSOKIEGO_RYZYKA or p.startswith(PREFIKSY_WYSOKIEGO_RYZYKA)]
    if wysokie:
        return {"poziom": "wysokie", "powod": "zmiany dotykają " + ", ".join(Path(p).name for p in wysokie) + " (akcje, logowanie albo trasy usługi)."}
    if len(pliki) > 30 or zmienione_wiersze > 2000:
        return {"poziom": "srednie", "powod": f"duża zmiana: {len(pliki)} plików, {zmienione_wiersze} zmienionych wierszy."}
    return {"poziom": "niskie", "powod": "zmiany nie dotykają akcji, logowania ani tras usługi."}


def _staging(korzen: Path) -> dict[str, Any]:
    katalog = korzen / "environments" / "staging" / "ostatni-test"
    try:
        dziennik = (katalog / "dziennik.txt").read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return {"wersja": None, "udane": 0, "nieudane": 0, "ogon": [], "zrzuty": []}
    opis = ""
    try:
        opis = (katalog / "README.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        pass
    trafienie = WZOR_WERSJI_TESTU.search(opis)
    zrzuty = sorted(p.name for p in katalog.glob("*.png") if WZOR_ZRZUTU.match(p.name))
    return {
        "wersja": trafienie.group(1) if trafienie else None, "udane": sum(1 for w in dziennik if w.startswith("OK")), "nieudane": sum(1 for w in dziennik if w.startswith("BŁĄD")),
        "ogon": [w[:300] for w in dziennik[-8:]], "zrzuty": [{"nazwa": n, "podpis": re.sub(r"^e2e-", "", n[:-4]).replace("-", " ")} for n in zrzuty],
    }


def podglad(korzen: Path, wersja: str | None = None) -> dict[str, Any]:
    """Podgląd wersji (domyślnie gotowej albo HEAD): commity od produkcji, różnice, ryzyko oraz wynik i zrzuty ostatniego testu staging."""
    if not dostepny(korzen):
        raise BladWydania("cel-niedozwolony", "Projekt wydań leży tylko na danaco-server.")
    if wersja is not None and not WZOR_WERSJI.match(wersja):
        raise BladWydania("zle-zadanie", "Wersja to skrót zatwierdzenia (7–40 znaków szesnastkowych).")
    wpisy = rejestr(korzen)
    gotowa = ostatnia_gotowa(wpisy)
    if wersja is None:
        wersja = gotowa["wersja"] if gotowa else _git(korzen, "rev-parse", "--short", "HEAD")[1]
    wpis = next((w for w in reversed(wpisy) if w["wersja"] == wersja and w.get("commit")), None)
    kod, commit = _git(korzen, "rev-parse", "--verify", (wpis or {}).get("commit") or wersja)
    if kod != 0:
        raise BladWydania("cel-niedozwolony", f"Nie ma wersji {wersja} w repozytorium.")
    produkcja = na_produkcji(wpisy)
    baza = (produkcja or {}).get("commit") or (produkcja or {}).get("wersja")
    zakres = f"{baza}..{commit}" if baza else commit
    _, log = _git(korzen, "log", f"--max-count={LIMIT_COMMITOW}", "--format=%h%x09%s", zakres)
    commity = [{"sha": w.split("\t", 1)[0], "temat": w.split("\t", 1)[1] if "\t" in w else ""} for w in log.splitlines() if w]
    _, ile = _git(korzen, "rev-list", "--count", zakres)
    _, numstat = _git(korzen, "diff", "--numstat", baza, commit) if baza else (0, "")
    pliki, dodane, usuniete = [], 0, 0
    for wiersz in numstat.splitlines():
        czesci = wiersz.split("\t")
        if len(czesci) == 3:
            pliki.append(czesci[2])
            dodane += int(czesci[0]) if czesci[0].isdigit() else 0
            usuniete += int(czesci[1]) if czesci[1].isdigit() else 0
    staging = _staging(korzen)
    return {
        "wersja": wersja, "commit": commit, "produkcja": {"wersja": produkcja["wersja"], "commit": baza} if produkcja else None,
        "commity": commity, "liczba_commitow": int(ile) if ile.isdigit() else len(commity), "pliki": len(pliki), "dodane": dodane, "usuniete": usuniete,
        "ryzyko": _ryzyko(pliki, dodane + usuniete), "test": (wpis or {}).get("test"), "staging": {**staging, "zgodny": staging["wersja"] == wersja},
    }


def zrzut(korzen: Path, wersja: str, nazwa: str) -> bytes:
    """Zrzut ekranu z ostatniego testu staging, ale tylko tej wersji, której test to był (inaczej odmowa)."""
    if not WZOR_ZRZUTU.match(nazwa) or not WZOR_WERSJI.match(wersja):
        raise BladWydania("zle-zadanie", "Nazwa zrzutu albo wersja jest niepoprawna.")
    staging = _staging(korzen)
    if staging["wersja"] != wersja or nazwa not in {z["nazwa"] for z in staging["zrzuty"]}:
        raise BladWydania("cel-niedozwolony", "Nie ma takiego zrzutu dla tej wersji.")
    plik = korzen / "environments" / "staging" / "ostatni-test" / nazwa
    if plik.is_symlink():
        raise BladWydania("cel-niedozwolony", "Nie ma takiego zrzutu dla tej wersji.")
    return plik.read_bytes()


# --- kontrola przed wydaniem -------------------------------------------------------------------------------------------

def _pamiec_jednostki(argv_prefiks: list[str]) -> tuple[float | None, str | None]:
    kod, wyjscie, _ = uruchom([*argv_prefiks, "systemctl", "show", JEDNOSTKA_USLUGI, "-p", "MemoryCurrent", "-p", "MemoryMax"], 15.0)
    if kod != 0:
        return None, "brak odpowiedzi"
    pola = dict(w.split("=", 1) for w in wyjscie.splitlines() if "=" in w)
    obecna, limit = pola.get("MemoryCurrent", ""), pola.get("MemoryMax", "")
    if obecna.isdigit() and limit.isdigit() and int(limit) > 0 and int(limit) < 1 << 60:
        return int(obecna) / int(limit), None
    return None, "bez limitu"


def _rozmiar_strony(korzen: Path) -> int | None:
    """Próbne składanie strony z drzewa main (szablon z zasobami) i jej rozmiar w bajtach; None, gdy składanie się nie udało."""
    szablon = drzewo(korzen) / "app" / "szablon" / "index.html"
    try:
        from ... import strona  # ciężki import tylko przy kontroli
        return len(strona.wygeneruj({}, szablon).encode("utf-8"))
    except Exception:  # noqa: BLE001 — kontrola ma pokazać „nie zmierzono”, nie przerwać
        return None


def kontrola(korzen: Path, dane: Path | None = None, rozmiar_strony: int | None = None) -> dict[str, Any]:
    """Kontrola przed wydaniem (POST /api/releases/check): czyste drzewo, gałąź main, miejsce, blokada, nexus, rozmiar strony, pamięć usług i zakres zmian."""
    if not dostepny(korzen):
        raise BladWydania("cel-niedozwolony", "Projekt wydań leży tylko na danaco-server.")
    pozycje: list[dict[str, str]] = []

    def dodaj(klucz: str, nazwa: str, poziom: str, tekst: str) -> None:
        pozycje.append({"klucz": klucz, "nazwa": nazwa, "stan": poziom, "tekst": tekst})

    kod, status = _git(korzen, "status", "--porcelain")
    dodaj("drzewo", "Repozytorium czyste", "ok" if kod == 0 and not status else "blad", "bez niezatwierdzonych zmian" if kod == 0 and not status else (f"{len(status.splitlines())} niezatwierdzonych zmian" if kod == 0 else "nie udało się odczytać repozytorium"))
    _, galaz = _git(korzen, "rev-parse", "--abbrev-ref", "HEAD")
    dodaj("galaz", "Gałąź main", "ok" if galaz == "main" else "blad", "repozytorium stoi na gałęzi main" if galaz == "main" else ("repozytorium nie stoi na żadnej gałęzi" if galaz in ("", "HEAD") else f"repozytorium stoi na gałęzi {galaz}"))
    wolne = shutil.disk_usage(wersje(korzen) if wersje(korzen).is_dir() else korzen).free
    dodaj("miejsce", "Miejsce na wersje", "ok" if wolne >= MIN_WOLNE_B else "blad", f"wolne {wolne // (1024 * 1024)} MiB")
    dodaj("blokada", "Blokada wydania", "uwaga" if blokada_zajeta(korzen) else "ok", "zajęta: trwa inne wydanie" if blokada_zajeta(korzen) else "wolna")
    kod_ssh, _, _ = uruchom(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", SERWER_ZDALNY, "true"], 12.0)
    dodaj("nexus", "Nexus dostępny", "ok" if kod_ssh == 0 else "blad", f"połączenie z {SERWER_ZDALNY} działa" if kod_ssh == 0 else f"brak połączenia z {SERWER_ZDALNY}")
    rozmiar = rozmiar_strony if rozmiar_strony is not None else _rozmiar_strony(korzen)
    if rozmiar is None:
        dodaj("strona", "Rozmiar strony", "uwaga", "nie zmierzono (próbne składanie nie powiodło się)")
    else:
        dodaj("strona", "Rozmiar strony", "ok" if rozmiar <= LIMIT_STRONY_B else "blad", f"{rozmiar / 1e6:.2f} / {LIMIT_STRONY_B / 1e6:.2f} MB")
    for serwer, prefiks in ((SERWER_PROJEKTU, []), (SERWER_ZDALNY, ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", SERWER_ZDALNY])):
        udzial, uwaga = _pamiec_jednostki(prefiks)
        if udzial is None:
            dodaj(f"pamiec-{serwer}", f"Pamięć {serwer.removeprefix('danaco-')}", "uwaga", f"nie zmierzono ({uwaga})")
        else:
            dodaj(f"pamiec-{serwer}", f"Pamięć {serwer.removeprefix('danaco-')}", "blad" if udzial > PROG_PAMIECI else ("uwaga" if udzial > 0.85 else "ok"), f"{udzial * 100:.1f} % limitu usługi")
    try:
        zakres = podglad(korzen, None)
        dodaj("commity", "Zatwierdzenia od produkcji", "ok" if zakres["liczba_commitow"] <= LIMIT_COMMITOW else "uwaga", f"{zakres['liczba_commitow']} (limit podglądu {LIMIT_COMMITOW})")
        dodaj("ryzyko", "Ryzyko zmian", {"niskie": "ok", "srednie": "uwaga", "wysokie": "uwaga"}[zakres["ryzyko"]["poziom"]], f"{zakres['ryzyko']['poziom']}: {zakres['ryzyko']['powod']}")
    except BladWydania as blad:
        dodaj("commity", "Zatwierdzenia od produkcji", "uwaga", blad.komunikat)
    wynik = {"zmierzono": teraz_iso(), "ok": not any(p["stan"] == "blad" for p in pozycje), "pozycje": pozycje}
    if dane is not None:
        zapisz_json_atomowo(dane / "releases" / "kontrola.json", wynik)
    return wynik
