"""Zakres zmiany konfiguracji spoza katalogu jednego miejsca: typ wspólny edytorów (instrukcje i bloki, narzędzia MCP, polityka serwera, nowe miejsce, podagenci w tle, reguły hooków),
dozwolone ścieżki zapisu i odczyt plików repozytorium.

Każdy edytor buduje `Zmiana` (nowe pełne pliki względem korzenia `danaco-config`, miejsca do złożenia, różnice dla okna potwierdzenia); wspólny potok
(`potok`) sprawdza ją kopią próbną, zatwierdza w git i składa dotknięte miejsca. Dozwolone ścieżki to jawne wzorce na rodzaj zmiany, a nie
katalogi: panel nie zapisze pliku poza tą listą.
"""

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .. import git_zapis
from ..miejsca import rejestr
from ..git_zapis import PLIKI_NOWEGO_UKLADU, UKLAD_NOWY, czlon_katalogu, wersja_sciezki
from ....ustawienia import Ustawienia
from ....uwierzytelnianie import BladAkcji

RODZAJE = ("instrukcja", "blok", "mcp", "polityka-serwera", "nowe-miejsce", "podagenci", "hook-rules", "limits", "model-accounts", "dostepy", "zmienne-danaco")
KATALOG_PROMPT = "danaco-system-prompt-config"
KATALOG_CODE_CLI = "danaco-code-cli-config"
# Konfiguracja podagentów w tle (typy, modele, limity), którą serwer MCP danaco-agents czyta przy każdym uruchomieniu podagenta.
PLIK_PODAGENTOW = "danaco-server-config/hooks/work-mode/agenci.json"
# Limity pracy agentów (koszt, tury, doba); czyta je hook limitów pracy przy starcie sesji.
PLIK_LIMITOW = "danaco-server-config/hooks/work-mode/limits.json"
# Reguły hooków edytowane w panelu: plik reguł i plik potrzeb (zdarzenia, które muszą mieć zarejestrowany hook), oba zapisywane jedną zmianą.
PLIK_REGUL_HOOKOW = "danaco-server-config/hooks/work-mode/hook-rules.json"
PLIK_POTRZEB_HOOKOW = "danaco-server-config/hooks/work-mode/hook-rules.needs.json"
# Konta modelu (widok „Konta modelu”): kolejność, próg i interwały, reguły wyboru konta, etykiety kont.
PLIKI_KONT_MODELU = tuple(f"danaco-server-config/model-accounts/{p}" for p in ("config.json", "rules.json", "labels.json"))
# Rejestr zmiennych Danaco Code CLI i zasady wydań (zamrożenie wersji): edytor „Zmienne Danaco” (`zmienne_danaco`).
PLIK_ZMIENNYCH_DANACO = f"{KATALOG_CODE_CLI}/code-cli/danaco-code-cli-variables.json"
PLIK_ZASAD_WYDAN = f"{KATALOG_CODE_CLI}/code-cli/zasady-wydan.json"
# Serwery miejsc (polityka serwera, zmienne, hooki): lista z rejestru miejsc, nie własna kopia.
SERWERY = rejestr.SERWERY_MIEJSC
MAKS_TRESCI_B = 256 * 1024
MAKS_MIEJSC_W_ZAKRESIE = 12
NAZWA = r"[a-z0-9]+(?:-[a-z0-9]+)*"
WZOR_NAZWY = re.compile(rf"^{NAZWA}\Z")
# Katalog miejsca: układ projektów albo układ kont (`danaco-users-config/<konto>-config`).
KATALOG_MIEJSCA = rf"(?:{KATALOG_CODE_CLI}/danaco-{NAZWA}-config/{NAZWA}|danaco-users-config/danaco-{NAZWA}-config(?:/{NAZWA})?)"
KATALOG_INSTRUKCJI = rf"{KATALOG_PROMPT}/{NAZWA}/{NAZWA}"
# Zasady serwera jako blok instrukcji konta: `instrukcja.json` → `bloki` wskazuje `…/session-rules/<serwer>.md` (podstawia składanie) albo plik jednego serwera.
KATALOG_ZASAD_SERWERA = "danaco-server-config/rules/session-rules"

# Źródła bloków generowanych i dowiązanych: jawna lista trzech plików poza `danaco-system-prompt-config` (zasady serwerów i instrukcja właściciela nexusa).
ZRODLA_BLOKOW = (
    "danaco-server-config/rules/session-rules/danaco-server.md",
    "danaco-server-config/rules/session-rules/danaco-nexus-source.md",
    f"{KATALOG_CODE_CLI}/managed/danaco-nexus/danaco-official-instructions.md",
)
# Kopie wejść składania w źródłach kont, dopisywane przez panel do zmiany miejsca konta (brakujące i o innej treści niż wzór); dozwolone przy każdym rodzaju zmiany.
WZOR_ZRODLA_KONTA = re.compile(rf"^danaco-users-config/danaco-{NAZWA}-config/(?:{NAZWA}/)?sources/(?:[A-Za-z0-9._-]+/)*[A-Za-z0-9._-]+\Z")
DOZWOLONE = {
    "instrukcja": (
        re.compile(rf"^{KATALOG_INSTRUKCJI}/[a-z0-9-]+\.md\Z"),
        re.compile(rf"^danaco-users-config/danaco-{NAZWA}-config/(?:{NAZWA}/)?sources/{KATALOG_PROMPT}/(?:{NAZWA}/)+{NAZWA}\.md\Z"),
        re.compile(rf"^danaco-users-config/danaco-{NAZWA}-config/(?:{NAZWA}/)?sources/danaco-server-config/rules/session-rules/{NAZWA}\.md\Z"),
        re.compile(rf"^{KATALOG_MIEJSCA}/instrukcja\.json\Z"),
    ),
    "blok": (
        re.compile(rf"^{KATALOG_PROMPT}/common/{NAZWA}\.md\Z"),
        *(re.compile("^" + re.escape(z) + r"\Z") for z in ZRODLA_BLOKOW),
    ),
    "mcp": (re.compile(rf"^{KATALOG_MIEJSCA}/narzedzia\.json\Z"),),
    "polityka-serwera": (re.compile(rf"^{KATALOG_CODE_CLI}/managed/(?:{'|'.join(SERWERY)})/managed-settings\.json\Z"),),
    "nowe-miejsce": (
        re.compile(rf"^{KATALOG_MIEJSCA}/(?:{'|'.join(re.escape(n) for n in PLIKI_NOWEGO_UKLADU)}|README\.md|agenci/{NAZWA}\.md)\Z"),
        re.compile(rf"^{KATALOG_PROMPT}/{NAZWA}/(?:{NAZWA}/)?(?:instrukcja|README)\.md\Z"),
        re.compile(rf"^{KATALOG_CODE_CLI}/danaco-{NAZWA}-config/README\.md\Z"),
    ),
    "podagenci": (re.compile("^" + re.escape(PLIK_PODAGENTOW) + r"\Z"),),
    "limits": (re.compile("^" + re.escape(PLIK_LIMITOW) + r"\Z"),),
    "hook-rules": tuple(re.compile("^" + re.escape(p) + r"\Z") for p in (PLIK_REGUL_HOOKOW, PLIK_POTRZEB_HOOKOW)),
    "model-accounts": tuple(re.compile("^" + re.escape(p) + r"\Z") for p in PLIKI_KONT_MODELU),
    "zmienne-danaco": tuple(re.compile("^" + re.escape(p) + r"\Z") for p in (PLIK_ZMIENNYCH_DANACO, PLIK_ZASAD_WYDAN)),
    # Ekran Dostępy (`dostepy_skutki`): model, ustawienia i ssh_config panelu, konta, rejestr i pliki kluczy, sudoers i dostęp SSH serwerów, manifest
    # wdrożenia, straże kont, programy i jednostki automatów oraz profil miejsca asystenta. Katalogu secrets/ żaden wzorzec nie obejmuje.
    "dostepy": tuple(re.compile(w) for w in (
        r"^danaco-server-config/diagnostic/dostepy\.json\Z",
        r"^danaco-server-config/diagnostic/[a-z0-9-]+/(?:ustawienia\.json|ssh_config(?:-[a-z0-9-]+)?)\Z",
        r"^danaco-server-config/accounts/accounts\.tsv\Z",
        # Rejestry kont i kluczy w układzie kont (`danaco-users-config`).
        r"^danaco-users-config/accounts\.tsv\Z",
        r"^danaco-users-config/ssh/(?:pc-access|networks|hosts|keys|authorized-keys)\.tsv\Z",
        r"^danaco-users-config/ssh/keys/[a-z0-9-]+\.pub\Z",
        r"^danaco-server-config/accounts/remote-commands\.tsv\Z",
        r"^danaco-server-config/accounts/ssh/pc-access\.tsv\Z",
        r"^danaco-server-config/accounts/ssh/(?:networks|hosts)\.tsv\Z",
        r"^danaco-server-config/accounts/ssh/(?:keys|authorized-keys)\.tsv\Z",
        r"^danaco-server-config/accounts/ssh/keys/[a-z0-9-]+\.pub\Z",
        r"^danaco-server-config/accounts/[a-z0-9-]+/sudoers\.d/[a-z0-9-]+\Z",
        r"^danaco-server-config/accounts/[a-z0-9-]+/ssh/sshd_config\.d/[0-9a-z-]+\.conf\Z",
        r"^danaco-server-config/deploy/manifest\.tsv\Z",
        r"^danaco-server-config/guards/accounts\.conf\Z",
        r"^danaco-server-config/bin/[a-z0-9-]+\Z",
        r"^danaco-server-config/systemd/[a-z0-9-]+/[a-z0-9-]+/[a-z0-9.-]+\.service\Z",
        rf"^{KATALOG_MIEJSCA}/profile\.json\Z",
    )),
}


@dataclass
class Zmiana:
    """Wynik budowy zmiany przez edytor: pliki względem korzenia `danaco-config` (wartość `None` = usunięcie, tylko przy cofnięciu), miejsca do złożenia,
    różnice dla okna (`etykieta`, `bylo`, `jest`), ocena ryzyka i temat zatwierdzenia."""

    rodzaj: str
    identyfikator: str
    pliki: dict[str, str | None]
    miejsca: list[str] = field(default_factory=list)
    roznice: list[dict[str, Any]] = field(default_factory=list)
    ryzyko: dict[str, str] = field(default_factory=lambda: {"poziom": "niskie", "powod": "zmiana nie dotyka uprawnień ani terytorium miejsca."})
    temat: str = ""
    kandydat: dict[str, str | None] = field(default_factory=dict)
    serwery: list[str] = field(default_factory=list)
    uwagi: list[str] = field(default_factory=list)
    polityka_serwera: str | None = None


def sprawdz_nazwe(wartosc: Any, co: str) -> str:
    if not isinstance(wartosc, str) or not WZOR_NAZWY.match(wartosc):
        raise BladAkcji("zle-zadanie", f"{co} to małe litery, cyfry i myślniki.")
    return wartosc


def rozbierz_identyfikator(identyfikator: Any) -> tuple[str, str]:
    """Projekt i miejsce z identyfikatora `projekt/miejsce` (obie nazwy po sprawdzeniu); inaczej odmowa `zle-zadanie`."""
    if not isinstance(identyfikator, str) or identyfikator.count("/") != 1:
        raise BladAkcji("zle-zadanie", "Miejsce trzeba wskazać w postaci projekt/miejsce.")
    projekt, miejsce = identyfikator.split("/")
    return sprawdz_nazwe(projekt, "Nazwa projektu"), sprawdz_nazwe(miejsce, "Nazwa miejsca")


def sprawdz_sciezke(rodzaj: str, sciezka: str) -> None:
    """Odmowa, gdy plik nie należy do listy dozwolonych dla rodzaju zmiany (bez `..`, bez ścieżek bezwzględnych)."""
    czesci = sciezka.split("/")
    if sciezka.startswith("/") or ".." in czesci or "" in czesci or not any(w.match(sciezka) for w in (*DOZWOLONE.get(rodzaj, ()), WZOR_ZRODLA_KONTA)):
        raise BladAkcji("cel-niedozwolony", f"Panel nie zmienia pliku {sciezka} w tej zmianie.")


def sciezka_miejsca(projekt: str, miejsce: str, plik: str) -> str:
    konto = git_zapis.katalog_konta(projekt, miejsce)
    if konto:
        return f"{git_zapis.KATALOG_KONT}/{konto}/{plik}"
    return f"{KATALOG_CODE_CLI}/danaco-{czlon_katalogu(projekt)}-config/{miejsce}/{plik}"


def zrodlo_miejsca(projekt: str, miejsce: str, sciezka: str) -> str:
    """Plik wejścia składania wskazany ścieżką `danaco-config` (podstawa instrukcji, blok): dla miejsca w układzie kont kopia w źródłach konta
    (`danaco-users-config/<konto>-config/sources/<ścieżka>`), bo konto składa się wyłącznie z nich; inaczej ta sama ścieżka."""
    konto = git_zapis.katalog_konta(projekt, miejsce)
    return f"{git_zapis.KATALOG_KONT}/{konto}/sources/{sciezka}" if konto else sciezka


def czytaj_tekst(u: Ustawienia, sciezka: str) -> str | None:
    """Zawartość pliku tekstowego repozytorium (także dowiązanego do pliku w repozytorium) albo `None`, gdy go nie ma."""
    plik = u.danaco_config.korzen / sciezka
    try:
        if plik.stat().st_size > MAKS_TRESCI_B * 2:
            raise BladAkcji("cel-niedozwolony", f"Plik {sciezka} jest za duży do edycji w panelu.")
        return plik.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError) as blad:
        raise BladAkcji("cel-niedozwolony", f"Plik {sciezka} jest nieczytelny: {blad}") from blad


def czytaj_obiekt_json(u: Ustawienia, sciezka: str) -> dict[str, Any]:
    """Plik JSON będący obiektem (brak pliku = `{}`); nieczytelny albo inny niż obiekt to odmowa."""
    tekst = czytaj_tekst(u, sciezka)
    if tekst is None:
        return {}
    try:
        dane = json.loads(tekst)
    except ValueError as blad:
        raise BladAkcji("cel-niedozwolony", f"Plik {sciezka} nie jest poprawnym JSON: {blad}") from blad
    if not isinstance(dane, dict):
        raise BladAkcji("cel-niedozwolony", f"Plik {sciezka} nie jest obiektem JSON.")
    return dane


def serializuj(dane: Any) -> str:
    return json.dumps(dane, ensure_ascii=False, indent=2) + "\n"


def sprawdz_tresc(tresc: Any, co: str) -> str:
    """Treść z okna: tekst bez znaków sterujących (poza nową linią i tabulacją), w limicie rozmiaru; kończy się jedną nową linią."""
    if not isinstance(tresc, str):
        raise BladAkcji("zle-zadanie", f"{co} musi być tekstem.")
    if len(tresc.encode("utf-8")) > MAKS_TRESCI_B:
        raise BladAkcji("zle-zadanie", f"{co} jest za długie (limit {MAKS_TRESCI_B // 1024} KB).")
    if any(ord(z) < 32 and z not in "\n\t\r" for z in tresc) or "\0" in tresc:
        raise BladAkcji("zle-zadanie", f"{co} zawiera znaki sterujące, których nie da się zapisać.")
    return tresc.replace("\r\n", "\n").rstrip("\n") + "\n" if tresc.strip() else ""


def miejsca_nowego_ukladu(u: Ustawienia) -> dict[str, dict[str, dict[str, Any]]]:
    """Miejsca nowego układu: `{projekt/miejsce: pliki}` (dziewięć plików JSON, brak pliku = `{}`); miejsca z nieczytelnymi plikami są pomijane.
    Lista miejsc i ich identyfikatory pochodzą z rejestru (`rejestr.katalogi_miejsc_nowego_ukladu`), więc projekt `danaco-official`
    ma tu ten sam identyfikator co w rejestrze i w `danaco-code-cli render`."""
    wynik: dict[str, dict[str, dict[str, Any]]] = {}
    for identyfikator, (katalog, _) in rejestr.katalogi_miejsc_nowego_ukladu(u).items():
        pliki, bledy = rejestr.wczytaj_pliki_miejsca(katalog, UKLAD_NOWY)
        if not bledy:
            wynik[identyfikator] = pliki
    return wynik


def miejsca_z_wejsciem(u: Ustawienia, sciezki: set[str]) -> list[str]:
    """Miejsca nowego układu, których składanie czyta którykolwiek z plików `sciezki` (według `rejestr.wejscia_skladania`)."""
    wynik = []
    for identyfikator, pliki in miejsca_nowego_ukladu(u).items():
        projekt, _, miejsce = identyfikator.partition("/")
        # Konto czyta wejścia ze swoich źródeł: zmiana pliku wspólnego go nie dotyczy, zmiana kopii w źródłach — tak.
        wejscia = {zrodlo_miejsca(projekt, miejsce, s) for s in rejestr.wejscia_skladania(u, pliki)}
        if sciezki & wejscia:
            wynik.append(identyfikator)
    return wynik


def _serwery_miejsca(miejsca: dict[str, dict[str, dict[str, Any]]], identyfikator: str, kandydat: dict[str, str | None] | None) -> list[str]:
    """Pole `serwery` miejsca: z pliku kandydata (miejsce zakładane albo zmieniane tą zmianą), inaczej z repozytorium; brak pola = oba serwery."""
    projekt, _, miejsce = identyfikator.partition("/")
    tekst = (kandydat or {}).get(sciezka_miejsca(projekt, miejsce, "profile.json"))
    if tekst:
        try:
            serwery = json.loads(tekst).get("serwery")
        except (ValueError, AttributeError):
            serwery = None
    else:
        serwery = (miejsca.get(identyfikator, {}).get("profile.json") or {}).get("serwery")
    return [s for s in serwery if isinstance(s, str)] if isinstance(serwery, list) and serwery else list(SERWERY)


def lokalne(u: Ustawienia, identyfikatory: list[str], kandydat: dict[str, str | None] | None = None) -> list[str]:
    """Miejsca z listy, które są przeznaczone dla tego serwera (pole `serwery`; brak pola = każdy serwer)."""
    miejsca = miejsca_nowego_ukladu(u)
    return [i for i in identyfikatory if u.serwer in _serwery_miejsca(miejsca, i, kandydat)]


def serwery_miejsc(u: Ustawienia, identyfikatory: list[str], kandydat: dict[str, str | None] | None = None) -> list[str]:
    miejsca = miejsca_nowego_ukladu(u)
    wynik: list[str] = []
    for i in identyfikatory:
        for s in _serwery_miejsca(miejsca, i, kandydat):
            if s not in wynik:
                wynik.append(s)
    return wynik


def ogranicz_miejsca(identyfikatory: list[str]) -> list[str]:
    if len(identyfikatory) > MAKS_MIEJSC_W_ZAKRESIE:
        raise BladAkcji("cel-niedozwolony", f"Ta zmiana dotknęłaby {len(identyfikatory)} miejsc (limit {MAKS_MIEJSC_W_ZAKRESIE}), więc panel jej nie sprawdzi w jednym kroku.")
    return identyfikatory


def katalog_repozytorium(u: Ustawienia) -> Path:
    return u.danaco_config.korzen


def wersja_plikow(u: Ustawienia, sciezki: list[str]) -> str:
    """Znacznik wersji zbioru plików do kontroli równoczesnej zmiany: skrót ostatniego zatwierdzenia i skrót treści każdego pliku (brak pliku też się liczy),
    więc zmiana któregokolwiek pliku, także niezatwierdzona, zmienia znacznik."""
    suma = hashlib.sha256()
    for sciezka in sorted(set(sciezki)):
        try:
            tresc = (u.danaco_config.korzen / sciezka).read_bytes()
        except OSError:
            tresc = b"brak"
        suma.update(sciezka.encode("utf-8") + b"\0" + (wersja_sciezki(u, sciezka) or "brak").encode("ascii") + b"\0" + hashlib.sha256(tresc).digest())
    return suma.hexdigest()[:24]
