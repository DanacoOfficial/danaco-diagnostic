"""Edytor przydziału serwerów MCP i programów miejsca (`narzedzia.json`) oraz odczyt list, z których wybiera właściciel.

Źródła list: serwery MCP z rejestru `servers.tsv` katalogu serwerów MCP (katalog ma nazwę docelową albo dotychczasową, więc jest wyszukiwany, nie wpisany na stałe)
i serwery hostowane przez aplikację (`mcp_aplikacji` miejsc); narzędzia serwera z polecenia `danaco-code-cli mcp-servers` (gdy program je zna), a inaczej z nazw
już użytych w miejscach; programy i dziedziny z katalogu programów, który leży na danaco-nexus (na pozostałych serwerach panel prosi o niego nexus przez
odczyt `config-programy`). Panel nie uruchamia serwerów MCP. Zapis dotyczy wyłącznie `narzedzia.json` jednego miejsca, a poprawność nazw narzędzi sprawdza
składanie kandydata (`bledy_przydzialu`).
"""

import json
import re
import threading
import time
from pathlib import Path
from typing import Any

from . import config_rejestr, config_zakres as z
from .config_zakres import Zmiana
from .kontekst import BladZrodla, Kontekst
from .ustawienia import KATALOG_PROGRAMOW, Ustawienia
from .uwierzytelnianie import BladAkcji

WZOR_NARZEDZIA_MCP = re.compile(r"^mcp__([A-Za-z0-9-]+)(?:__([A-Za-z0-9_-]+))?\Z")
WZOR_SERWERA = re.compile(r"^[A-Za-z0-9-]+\Z")
WZOR_PROGRAMU = re.compile(r"^[A-Za-z0-9._+-]{1,80}\Z")
# Serwer, na którym leży katalog programów (`KATALOG_PROGRAMOW`); pozostałe serwery proszą o niego odczytem `config-programy`. Nazwa jest stałą modułu
# (do ustawień w następnej iteracji, bo nowe pole ustawień zmienia kontrakt).
SERWER_KATALOGU_PROGRAMOW = "danaco-nexus"
MAKS_NARZEDZI = 300
MAKS_PROGRAMOW = 400
LIMIT_LISTY_NARZEDZI_S = 25.0
WAZNOSC_PAMIECI_S = 600.0
# Bufor listy narzędzi serwerów jest wspólny dla wątków obsługi żądań: wpisy czyta się i zapisuje pod blokadą (sam program może w tym czasie
# uruchomić się dwa razy — to tylko koszt, nie błąd).
_blokada_pamieci = threading.Lock()
_pamiec: dict[str, tuple[float, Any]] = {}


def _rejestr_serwerow(u: Ustawienia) -> list[dict[str, str]]:
    plik = config_rejestr.katalog_mcp(u) / config_rejestr.PLIK_REJESTRU_MCP
    try:
        wiersze = plik.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    wynik = []
    for wiersz in wiersze:
        if wiersz.strip() and not wiersz.startswith("#"):
            nazwa, _, program = wiersz.partition("\t")
            if WZOR_SERWERA.match(nazwa.strip()):
                wynik.append({"nazwa": nazwa.strip(), "program": program.strip()})
    return wynik


def _narzedzia_z_programu(k: Kontekst, u: Ustawienia) -> dict[str, list[str]] | None:
    """Narzędzia serwerów z polecenia `danaco-code-cli mcp-servers` (JSON `{"serwery": [{"nazwa", "narzedzia": [...]}]}`); `None`, gdy program tego nie umie."""
    teraz = time.monotonic()
    with _blokada_pamieci:
        wpis = _pamiec.get("narzedzia")
    if wpis is not None and teraz - wpis[0] < WAZNOSC_PAMIECI_S:
        return wpis[1]
    try:
        kod, wyjscie = k.uruchom([str(u.danaco_config.program), "--server", u.serwer, "mcp-servers"], LIMIT_LISTY_NARZEDZI_S)
        dane = json.loads(wyjscie) if kod == 0 else None
    except (BladZrodla, ValueError):
        dane = None
    wynik = None
    if isinstance(dane, dict) and isinstance(dane.get("serwery"), list):
        wynik = {s["nazwa"]: [n for n in s.get("narzedzia", []) if isinstance(n, str)] for s in dane["serwery"] if isinstance(s, dict) and isinstance(s.get("nazwa"), str)}
    with _blokada_pamieci:
        _pamiec["narzedzia"] = (teraz, wynik)
    return wynik


def lista_serwerow(k: Kontekst, u: Ustawienia) -> list[dict[str, Any]]:
    """Serwery do wyboru: rejestrowe (z narzędziami z programu albo z nazw użytych w miejscach) i hostowane przez aplikację."""
    uzyte: dict[str, set[str]] = {}
    aplikacji: set[str] = set()
    for pliki in z.miejsca_nowego_ukladu(u).values():
        narzedzia = pliki["narzedzia.json"]
        for nazwa in narzedzia.get("mcp") or []:
            dopasowanie = WZOR_NARZEDZIA_MCP.match(nazwa) if isinstance(nazwa, str) else None
            if dopasowanie:
                uzyte.setdefault(dopasowanie.group(1), set())
                if dopasowanie.group(2):
                    uzyte[dopasowanie.group(1)].add(dopasowanie.group(2))
        aplikacji |= {s for s in narzedzia.get("mcp_aplikacji") or [] if isinstance(s, str)}
    z_programu = _narzedzia_z_programu(k, u) or {}
    wynik = []
    for wpis in _rejestr_serwerow(u):
        nazwa = wpis["nazwa"]
        narzedzia = z_programu.get(nazwa)
        wynik.append({"nazwa": nazwa, "zrodlo": "rejestr", "narzedzia": sorted(narzedzia if narzedzia is not None else uzyte.get(nazwa, set())),
                      "pelna_lista": narzedzia is not None})
    for nazwa in sorted(aplikacji - {w["nazwa"] for w in wynik}):
        wynik.append({"nazwa": nazwa, "zrodlo": "aplikacja", "narzedzia": sorted(uzyte.get(nazwa, set())), "pelna_lista": False})
    return wynik


def odczytaj_mcp(k: Kontekst, u: Ustawienia, identyfikator: Any) -> dict[str, Any]:
    projekt, miejsce = _rozbierz(identyfikator)
    pliki = z.miejsca_nowego_ukladu(u).get(f"{projekt}/{miejsce}")
    if pliki is None:
        raise BladAkcji("cel-zmienil-sie", f"Miejsca {projekt}/{miejsce} nie ma w nowym układzie konfiguracji. Odśwież stronę.")
    narzedzia = pliki["narzedzia.json"]
    sciezka = z.sciezka_miejsca(projekt, miejsce, "narzedzia.json")
    return {
        "id": f"{projekt}/{miejsce}", "baza": z.wersja_plikow(u, [sciezka]), "mcp": list(narzedzia.get("mcp") or []),
        "mcp_tylko_z_miejsca": narzedzia.get("mcp_tylko_z_miejsca"), "mcp_aplikacji": list(narzedzia.get("mcp_aplikacji") or []),
        "programy": narzedzia.get("programy"), "serwery": lista_serwerow(k, u),
    }


def _rozbierz(identyfikator: Any) -> tuple[str, str]:
    if not isinstance(identyfikator, str) or identyfikator.count("/") != 1:
        raise BladAkcji("zle-zadanie", "Miejsce trzeba wskazać w postaci projekt/miejsce.")
    projekt, miejsce = identyfikator.split("/")
    return z.sprawdz_nazwe(projekt, "Nazwa projektu"), z.sprawdz_nazwe(miejsce, "Nazwa miejsca")


# --- katalog programów -------------------------------------------------------------------------------------------------------


def odczytaj_programy(k: Kontekst, parametry: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dziedziny i programy katalogu programów (odczyt lokalny, tam gdzie leży katalog: danaco-nexus). Brak katalogu to `BladZrodla`."""
    katalog = KATALOG_PROGRAMOW / "katalog"
    try:
        dzialy = json.loads((katalog / "dzialy.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as blad:
        raise BladZrodla("Katalog programów leży na danaco-nexus i nie jest dostępny na tym serwerze.") from blad
    dziedziny = []
    for nazwa, opis in sorted(dzialy.items()) if isinstance(dzialy, dict) else []:
        programy: list[str] = []
        try:
            wpis = json.loads((katalog / "rejestr" / f"{nazwa}.json").read_text(encoding="utf-8"))
            programy = sorted({p["polecenie"] for p in wpis.get("narzedzia", []) if isinstance(p, dict) and isinstance(p.get("polecenie"), str)})
        except (OSError, ValueError, AttributeError):
            pass
        dziedziny.append({"nazwa": nazwa, "opis": (opis.split(". ")[0] + ".") if isinstance(opis, str) else "", "liczba": len(programy), "programy": programy})
    return {"dziedziny": dziedziny}


def _znane_programy(dane: dict[str, Any] | None) -> tuple[set[str], set[str]] | None:
    if not dane:
        return None
    return ({d["nazwa"] for d in dane["dziedziny"]}, {p for d in dane["dziedziny"] for p in d["programy"]})


# --- budowa zmiany -----------------------------------------------------------------------------------------------------------


def zbuduj_mcp(k: Kontekst, u: Ustawienia, zadanie: dict[str, Any], programy_katalogu: dict[str, Any] | None = None) -> Zmiana:
    projekt, miejsce = _rozbierz(zadanie.get("miejsce"))
    biezace = odczytaj_mcp(k, u, f"{projekt}/{miejsce}")
    if isinstance(zadanie.get("baza"), str) and zadanie["baza"] != biezace["baza"]:
        raise BladAkcji("cel-zmienil-sie", "Narzędzia tego miejsca zmieniły się od chwili odczytu. Odśwież widok i powtórz zmianę.")
    sciezka = z.sciezka_miejsca(projekt, miejsce, "narzedzia.json")
    stare = z.czytaj_obiekt_json(u, sciezka)
    nowe = dict(stare)
    roznice: list[dict[str, Any]] = []

    if "mcp_aplikacji" in zadanie:
        lista = zadanie["mcp_aplikacji"]
        if not isinstance(lista, list) or not all(isinstance(s, str) and WZOR_SERWERA.match(s) for s in lista) or len(set(lista)) != len(lista):
            raise BladAkcji("zle-zadanie", "Serwery hostowane przez aplikację to lista różnych nazw (litery, cyfry, myślniki).")
        if lista != (stare.get("mcp_aplikacji") or []):
            nowe["mcp_aplikacji"] = lista
            roznice.append({"etykieta": "Serwery MCP hostowane przez aplikację", "bylo": stare.get("mcp_aplikacji") or [], "jest": lista})
    if "mcp" in zadanie:
        lista = zadanie["mcp"]
        if not isinstance(lista, list) or len(lista) > MAKS_NARZEDZI or len(set(lista)) != len(lista):
            raise BladAkcji("zle-zadanie", f"Narzędzia MCP to lista różnych nazw (najwyżej {MAKS_NARZEDZI}).")
        znane = {s["nazwa"] for s in biezace["serwery"]} | set(nowe.get("mcp_aplikacji") or [])
        for nazwa in lista:
            dopasowanie = WZOR_NARZEDZIA_MCP.match(nazwa) if isinstance(nazwa, str) else None
            if dopasowanie is None:
                raise BladAkcji("zle-zadanie", f"„{nazwa}” nie jest nazwą narzędzia MCP (mcp__serwer__narzędzie albo mcp__serwer dla całego serwera).")
            if dopasowanie.group(1) not in znane:
                raise BladAkcji("zle-zadanie", f"Serwer MCP „{dopasowanie.group(1)}” nie jest na liście serwerów ani serwerów aplikacji.")
        if lista != (stare.get("mcp") or []):
            nowe["mcp"] = lista
            roznice.append({"etykieta": "Narzędzia MCP", "bylo": stare.get("mcp") or [], "jest": lista})
    if "mcp_tylko_z_miejsca" in zadanie:
        if not isinstance(zadanie["mcp_tylko_z_miejsca"], bool):
            raise BladAkcji("zle-zadanie", "Pole „tylko serwery z miejsca” to tak albo nie.")
        if zadanie["mcp_tylko_z_miejsca"] != stare.get("mcp_tylko_z_miejsca"):
            nowe["mcp_tylko_z_miejsca"] = zadanie["mcp_tylko_z_miejsca"]
            roznice.append({"etykieta": "Tylko serwery MCP z miejsca", "bylo": stare.get("mcp_tylko_z_miejsca"), "jest": zadanie["mcp_tylko_z_miejsca"]})
    wszystkie_wlaczone = False
    if "programy" in zadanie:
        p = zadanie["programy"]
        if not isinstance(p, dict) or set(p) - {"wszystkie", "dziedziny", "programy"}:
            raise BladAkcji("zle-zadanie", "Przydział programów to obiekt z polami wszystkie, dziedziny i programy.")
        wszystkie = p.get("wszystkie", False)
        dziedziny, programy = p.get("dziedziny", []), p.get("programy", [])
        if not isinstance(wszystkie, bool) or not all(isinstance(lista, list) and len(lista) <= MAKS_PROGRAMOW and len(set(lista)) == len(lista) for lista in (dziedziny, programy)):
            raise BladAkcji("zle-zadanie", "Przydział programów: „wszystkie” to tak albo nie, dziedziny i programy to listy różnych nazw.")
        if not all(isinstance(n, str) and WZOR_PROGRAMU.match(n) for n in [*dziedziny, *programy]):
            raise BladAkcji("zle-zadanie", "Nazwy dziedzin i programów mają tylko litery, cyfry oraz znaki . _ + -.")
        znane = _znane_programy(programy_katalogu)
        if znane is not None:
            nieznane = sorted({n for n in dziedziny if n not in znane[0]} | {n for n in programy if n not in znane[1]})
            if nieznane:
                raise BladAkcji("zle-zadanie", f"Tych dziedzin lub programów nie ma w katalogu: {', '.join(nieznane[:8])}.")
        if wszystkie:
            dziedziny, programy = [], []
        nowy_przydzial = {"wszystkie": wszystkie, "dziedziny": dziedziny, "programy": programy}
        if nowy_przydzial != stare.get("programy"):
            nowe["programy"] = nowy_przydzial
            roznice.append({"etykieta": "Przydział programów", "bylo": _opis_przydzialu(stare.get("programy")), "jest": _opis_przydzialu(nowy_przydzial)})
            wszystkie_wlaczone = wszystkie and not (stare.get("programy") or {}).get("wszystkie", False)
    pliki = {sciezka: z.serializuj(nowe)} if nowe != stare else {}
    for s in pliki:
        z.sprawdz_sciezke("mcp", s)
    ryzyko = ({"poziom": "wysokie", "powod": "zmiana otwiera miejscu cały katalog programów."} if wszystkie_wlaczone
              else {"poziom": "srednie", "powod": "zmiana dotyczy narzędzi MCP albo programów dostępnych w sesji tego miejsca."})
    return Zmiana("mcp", f"{projekt}/{miejsce}", pliki, [f"{projekt}/{miejsce}"], roznice, ryzyko)


def _opis_przydzialu(p: Any) -> str:
    if p is None:
        return "cały katalog (brak ograniczeń)"
    if p.get("wszystkie"):
        return "cały katalog"
    return f"{len(p.get('dziedziny') or [])} dziedzin i {len(p.get('programy') or [])} programów"


def sciezka_katalogu() -> Path:
    return KATALOG_PROGRAMOW / "katalog"
