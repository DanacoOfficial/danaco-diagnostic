"""Edytory treści instrukcji miejsca i bloków wspólnych (`danaco-system-prompt-config`) oraz ich odczyt dla okna „Instrukcja”.

Instrukcja miejsca składa się z podstawy (plik Markdown w katalogu miejsca), bloków wspólnych i dopisku właściciela (`instrukcja.json`); składanie skleja je
w `instructions.txt`. Okno zmienia treść podstawy, dopisek, sposób i drogę podania oraz listę bloków. Blok wspólny ma jeden z dwóch rodzajów:
zwykły plik (zapis wprost) albo dowiązanie do pliku zasad serwera (zapis pliku docelowego; dowiązania panel nie usuwa i nie zastępuje). Bloki generowane z dwóch
źródeł nie istnieją: treść wspólna to jeden plik `danaco-system-prompt-config/common/danaco-system-prompt.md`, a podstawa profilu to `<projekt>/<profil>/system-prompt.md`.
"""

import posixpath
import re
from typing import Any

from . import config_git, config_registry as config_rejestr, config_scope as z
from .config_scope import KATALOG_CODE_CLI, KATALOG_PROMPT, SERWERY, Zmiana
from .context import Kontekst
from .settings import Ustawienia
from .authentication import BladAkcji

SPOSOBY = ("zastap", "dopisz")
DROGI = ("flaga", "hook")
PODSTAWA_WSPOLNA = f"{KATALOG_PROMPT}/common/danaco-system-prompt.md"
KATALOG_BLOKOW = f"{KATALOG_PROMPT}/common"
WZOR_BLOKU = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*\.md\Z")
MAKS_BLOKOW = 20


def _rozbierz(identyfikator: Any) -> tuple[str, str]:
    if not isinstance(identyfikator, str) or identyfikator.count("/") != 1:
        raise BladAkcji("zle-zadanie", "Miejsce trzeba wskazać w postaci projekt/miejsce.")
    projekt, miejsce = identyfikator.split("/")
    return z.sprawdz_nazwe(projekt, "Nazwa projektu"), z.sprawdz_nazwe(miejsce, "Nazwa miejsca")


def cel_podstawy(projekt: str, miejsce: str, aktualna: str) -> str:
    """Plik podstawy zapisywany przez okno: obecny, jeśli leży w katalogu instrukcji tego miejsca, inaczej własny `system-prompt.md` (podstawa wskazująca
    plik wspólny nie jest zmieniana w miejscu, bo zmiana dotknęłaby innych miejsc)."""
    wlasny = f"{KATALOG_PROMPT}/{projekt}/{miejsce}/"
    if aktualna.startswith(wlasny) and aktualna.endswith(".md") and "/" not in aktualna[len(wlasny):]:
        return aktualna
    return f"{wlasny}system-prompt.md"


def _rozwin(sciezka: str, serwery: tuple[str, ...] = SERWERY) -> list[str]:
    return [sciezka.replace("<serwer>", s) for s in serwery] if "<serwer>" in sciezka else [sciezka]


def _sprawdz_blok_w_liscie(u: Ustawienia, sciezka: Any) -> str:
    if not isinstance(sciezka, str) or not sciezka.endswith(".md"):
        raise BladAkcji("zle-zadanie", "Blok instrukcji to ścieżka pliku Markdown.")
    czysta = posixpath.normpath(sciezka)
    w_katalogu = sciezka.startswith(f"{KATALOG_PROMPT}/") or sciezka.startswith(f"{z.KATALOG_ZASAD_SERWERA}/")
    if czysta != sciezka or sciezka.startswith("/") or ".." in sciezka.split("/") or not w_katalogu:
        raise BladAkcji("zle-zadanie", f"Blok {sciezka} musi leżeć w katalogu instrukcji ({KATALOG_PROMPT}) albo zasad serwera ({z.KATALOG_ZASAD_SERWERA}).")
    for rozwinieta in _rozwin(sciezka):
        if z.czytaj_tekst(u, rozwinieta) is None:
            raise BladAkcji("zle-zadanie", f"Blok {rozwinieta} nie istnieje.")
    return sciezka


def uzycie_plikow(u: Ustawienia) -> dict[str, list[str]]:
    """Dla każdego pliku będącego wejściem składania: miejsca, które go czytają (według `config_rejestr.wejscia_skladania`)."""
    wynik: dict[str, list[str]] = {}
    for identyfikator, pliki in z.miejsca_nowego_ukladu(u).items():
        for sciezka in config_rejestr.wejscia_skladania(u, pliki):
            wynik.setdefault(sciezka, []).append(identyfikator)
    return wynik


def _tekst_zlozony(u: Ustawienia, projekt: str, miejsce: str) -> str | None:
    plik = config_rejestr.katalog_zlozony(u, projekt, miejsce) / "instructions.txt"
    try:
        if plik.stat().st_size <= z.MAKS_TRESCI_B * 2:
            return plik.read_text(encoding="utf-8")
    except OSError:
        return None
    return None


# --- odczyt ----------------------------------------------------------------------------------------------------------------


def odczytaj_instrukcje(u: Ustawienia, identyfikator: Any) -> dict[str, Any]:
    projekt, miejsce = _rozbierz(identyfikator)
    pliki = z.miejsca_nowego_ukladu(u).get(f"{projekt}/{miejsce}")
    if pliki is None:
        raise BladAkcji("cel-zmienil-sie", f"Miejsca {projekt}/{miejsce} nie ma w nowym układzie konfiguracji. Odśwież stronę.")
    sciezka_json = z.sciezka_miejsca(projekt, miejsce, "instrukcja.json")
    dane = pliki["instrukcja.json"]
    if config_git.katalog_konta(projekt, miejsce):
        return _read_account(u, projekt, miejsce, pliki, sciezka_json)
    podstawa = dane.get("podstawa") if isinstance(dane.get("podstawa"), str) else ""
    cel = cel_podstawy(projekt, miejsce, podstawa)
    bloki = []
    for wskazanie in dane.get("bloki") or []:
        if not isinstance(wskazanie, str):
            continue
        for sciezka in _rozwin(wskazanie):
            plik = u.danaco_config.korzen / sciezka
            bloki.append({"wskazanie": wskazanie, "sciezka": sciezka, "istnieje": plik.is_file(), "dowiazanie": plik.is_symlink()})
    return {
        "id": f"{projekt}/{miejsce}", "projekt": projekt, "miejsce": miejsce, "baza": z.wersja_plikow(u, [sciezka_json, cel]),
        "sposob": dane.get("sposob"), "przez": dane.get("przez"), "podstawa": podstawa, "podstawa_zapis": cel, "wspolna_podstawa": bool(podstawa) and podstawa != cel,
        "podstawa_tresc": z.czytaj_tekst(u, podstawa) if podstawa else "", "bloki": bloki, "dopisek": dane.get("dopisek_wlasciciela") or "",
        "dla_podagentow": dane.get("dla_podagentow"), "bloki_wskazane": [b for b in (dane.get("bloki") or []) if isinstance(b, str)], "bloki_dostepne": lista_blokow(u)["bloki"], "sposoby": list(SPOSOBY), "drogi": list(DROGI),
        "szablon_podstawy": z.czytaj_tekst(u, PODSTAWA_WSPOLNA), "zlozona": _tekst_zlozony(u, projekt, miejsce),
        "serwery": (pliki["profile.json"].get("serwery") or list(SERWERY)),
    }


def _account_sources(data: dict[str, Any]) -> list[str]:
    return [s for s in data.get("zrodlo") or [] if isinstance(s, str)]


def _read_account(u: Ustawienia, project: str, place: str, files: dict[str, dict[str, Any]], json_path: str) -> dict[str, Any]:
    """Instrukcja konta w obecnym układzie (`system-prompt.json`): `source` to pliki względem `danaco-system-prompt-config`, pierwszy jest podstawą,
    pozostałe blokami; `layer` zastępuje listę plików generowaną warstwą, więc jej treści panel nie edytuje. Pól `sposob`, `przez`, `dla_podagentow`
    i dopisku właściciela ten układ nie ma."""
    data = files["instrukcja.json"]
    sources = [f"{KATALOG_PROMPT}/{s}" for s in _account_sources(data)]
    base = sources[0] if sources else ""
    target = cel_podstawy(project, place, base)
    blocks = []
    for path in sources[1:]:
        file = u.danaco_config.korzen / path
        blocks.append({"wskazanie": path, "sciezka": path, "istnieje": file.is_file(), "dowiazanie": file.is_symlink()})
    return {
        "id": f"{project}/{place}", "projekt": project, "miejsce": place, "baza": z.wersja_plikow(u, [json_path, target]),
        "sposob": None, "przez": None, "podstawa": base, "podstawa_zapis": target, "wspolna_podstawa": bool(base) and base != target,
        "podstawa_tresc": z.czytaj_tekst(u, base) if base else "", "bloki": blocks, "dopisek": "", "dla_podagentow": None,
        "bloki_wskazane": sources[1:], "bloki_dostepne": lista_blokow(u)["bloki"], "sposoby": [], "drogi": [],
        "szablon_podstawy": z.czytaj_tekst(u, PODSTAWA_WSPOLNA), "zlozona": _tekst_zlozony(u, project, place),
        "serwery": (files["profile.json"].get("serwery") or list(SERWERY)), "warstwa": data.get("warstwa"),
    }


def _opis_bloku(u: Ustawienia, nazwa: str) -> dict[str, Any]:
    sciezka = f"{KATALOG_BLOKOW}/{nazwa}"
    plik = u.danaco_config.korzen / sciezka
    typ, cel = "zwykly", None
    if plik.is_symlink():
        try:
            cel = plik.resolve().relative_to(u.danaco_config.korzen.resolve()).as_posix()
        except (OSError, ValueError):
            cel = None
        typ = "dowiazanie" if cel in z.ZRODLA_BLOKOW else "tylko-odczyt"
    return {"nazwa": nazwa, "sciezka": sciezka, "typ": typ, "cel": cel}


def lista_blokow(u: Ustawienia) -> dict[str, Any]:
    uzycie = uzycie_plikow(u)
    wynik = []
    for plik in sorted((u.danaco_config.korzen / KATALOG_BLOKOW).glob("*.md")):
        if not WZOR_BLOKU.match(plik.name):
            continue
        opis = _opis_bloku(u, plik.name)
        miejsca = sorted(set(uzycie.get(opis["sciezka"], []) + uzycie.get(opis["cel"] or "", [])))
        try:
            rozmiar = plik.stat().st_size
        except OSError:
            rozmiar = 0
        wynik.append({**opis, "miejsca": miejsca, "rozmiar": rozmiar})
    return {"bloki": wynik}


def odczytaj_blok(u: Ustawienia, nazwa: Any) -> dict[str, Any]:
    if not isinstance(nazwa, str) or not WZOR_BLOKU.match(nazwa):
        raise BladAkcji("zle-zadanie", "Nazwa bloku to małe litery, cyfry, myślniki i rozszerzenie .md.")
    if not (u.danaco_config.korzen / KATALOG_BLOKOW / nazwa).exists():
        raise BladAkcji("cel-zmienil-sie", f"Bloku {nazwa} nie ma. Odśwież stronę.")
    opis = next(b for b in lista_blokow(u)["bloki"] if b["nazwa"] == nazwa)
    wynik: dict[str, Any] = {**opis, "tresc": z.czytaj_tekst(u, opis["sciezka"]), "baza": z.wersja_plikow(u, _pliki_bloku(opis))}
    return wynik


def _pliki_bloku(opis: dict[str, Any]) -> list[str]:
    """Pliki, które zapis bloku może zmienić (do znacznika wersji)."""
    if opis["typ"] == "dowiazanie":
        return [opis["cel"]]
    return [opis["sciezka"]]


# --- budowa zmian ------------------------------------------------------------------------------------------------------------


def _znaki(tekst: str | None) -> str:
    return f"{len((tekst or '').strip())} znaków"


def _check_account_block(u: Ustawienia, path: Any) -> str:
    """Blok instrukcji konta: plik Markdown w `danaco-system-prompt-config`; wynik to ścieżka względem tego katalogu (zapis w `source`)."""
    prefix = f"{KATALOG_PROMPT}/"
    if not isinstance(path, str) or not path.startswith(prefix) or not path.endswith(".md") or posixpath.normpath(path) != path or ".." in path.split("/"):
        raise BladAkcji("zle-zadanie", f"Blok {path} konta musi być plikiem Markdown w katalogu instrukcji ({KATALOG_PROMPT}).")
    if z.czytaj_tekst(u, path) is None:
        raise BladAkcji("zle-zadanie", f"Blok {path} nie istnieje.")
    return path.removeprefix(prefix)


def _build_account(u: Ustawienia, request: dict[str, Any], project: str, place: str, current: dict[str, Any]) -> Zmiana:
    """Zmiana instrukcji konta w obecnym układzie: podstawa (plik własny `<projekt>/<miejsce>/system-prompt.md`) i bloki to wpisy `source` w
    `system-prompt.json`. Ustawień, których ten układ nie ma, panel odmawia; konto z `layer` ma instrukcję z warstwy, więc jej nie zmienia."""
    missing = [name for name in ("sposob", "przez", "dla_podagentow") if request.get(name) is not None]
    if missing or (request.get("dopisek") or "").strip():
        raise BladAkcji("zle-zadanie", "Obecny układ konta nie ma ustawień „sposób podania”, „droga podania”, „dla podagentów” ani dopisku właściciela: "
                                       "instrukcję tworzą pliki z listy source.")
    old = z.read_place_file(u, project, place, "instrukcja.json")
    sources = _account_sources(old)
    base, blocks = sources[:1], sources[1:]
    files: dict[str, str | None] = {}
    differences: list[dict[str, Any]] = []
    blocks_changed = "bloki" in request and request["bloki"] != current["bloki_wskazane"]
    text_changed = request.get("podstawa_tresc") is not None and z.sprawdz_tresc(request["podstawa_tresc"], "Treść instrukcji").strip() != (current["podstawa_tresc"] or "").strip()
    if "warstwa" in old and (blocks_changed or text_changed):
        raise BladAkcji("cel-niedozwolony", f"Instrukcja tego konta pochodzi z warstwy {old['warstwa']}: panel nie zmienia jej treści ani listy bloków.")
    if blocks_changed:
        wanted = request["bloki"]
        if not isinstance(wanted, list) or len(wanted) > MAKS_BLOKOW or len(set(wanted)) != len(wanted):
            raise BladAkcji("zle-zadanie", f"Bloki to lista różnych ścieżek (najwyżej {MAKS_BLOKOW}).")
        blocks = [_check_account_block(u, b) for b in wanted]
        differences.append({"etykieta": "Bloki wspólne", "bylo": current["bloki_wskazane"], "jest": [f"{KATALOG_PROMPT}/{b}" for b in blocks]})
    if text_changed:
        text = z.sprawdz_tresc(request["podstawa_tresc"], "Treść instrukcji")
        files[current["podstawa_zapis"]] = text
        base = [current["podstawa_zapis"].removeprefix(f"{KATALOG_PROMPT}/")]
        differences.append({"etykieta": "Treść instrukcji (podstawa)", "bylo": _znaki(current["podstawa_tresc"]), "jest": _znaki(text)})
    if blocks and not base:
        raise BladAkcji("zle-zadanie", "Bloki dopisuje się po podstawie instrukcji: najpierw wpisz jej treść.")
    if base + blocks != sources:
        files[z.sciezka_miejsca(project, place, "instrukcja.json")] = z.serialize_place_file(project, place, "instrukcja.json", {**old, "zrodlo": base + blocks})
    for path in files:
        z.sprawdz_sciezke("instrukcja", path)
    risk = ({"poziom": "srednie", "powod": "zmiana dotyczy listy bloków wspólnych tego konta."} if blocks_changed
            else {"poziom": "niskie", "powod": "zmiana dotyczy tylko treści instrukcji tego konta."})
    return Zmiana("instrukcja", f"{project}/{place}", files, [f"{project}/{place}"], differences, risk)


def zbuduj_instrukcje(k: Kontekst, u: Ustawienia, zadanie: dict[str, Any]) -> Zmiana:
    projekt, miejsce = _rozbierz(zadanie.get("miejsce"))
    biezaca = odczytaj_instrukcje(u, f"{projekt}/{miejsce}")
    if isinstance(zadanie.get("baza"), str) and zadanie["baza"] != biezaca["baza"]:
        raise BladAkcji("cel-zmienil-sie", "Instrukcja tego miejsca zmieniła się od chwili odczytu. Odśwież widok i powtórz zmianę.")
    sciezka_json = z.sciezka_miejsca(projekt, miejsce, "instrukcja.json")
    if config_git.katalog_konta(projekt, miejsce):
        return _build_account(u, zadanie, projekt, miejsce, biezaca)
    stare = z.czytaj_obiekt_json(u, sciezka_json)
    nowe = dict(stare)
    pliki: dict[str, str | None] = {}
    roznice: list[dict[str, Any]] = []
    zmiana_ustawien = False

    for pole, dozwolone, etykieta in (("sposob", SPOSOBY, "Sposób podania instrukcji"), ("przez", DROGI, "Droga podania instrukcji")):
        if pole in zadanie and zadanie[pole] != stare.get(pole):
            # `None` to wybór „(domyślny)” w oknie: klucz znika z pliku, a składanie użyje wartości domyślnej.
            if zadanie[pole] is not None and zadanie[pole] not in dozwolone:
                raise BladAkcji("zle-zadanie", f"{etykieta}: dozwolone wartości to {', '.join(dozwolone)}.")
            roznice.append({"etykieta": etykieta, "bylo": stare.get(pole), "jest": zadanie[pole] if zadanie[pole] is not None else "(domyślny)"})
            if zadanie[pole] is None:
                nowe.pop(pole, None)
            else:
                nowe[pole] = zadanie[pole]
            zmiana_ustawien = True
    if "dla_podagentow" in zadanie and zadanie["dla_podagentow"] != stare.get("dla_podagentow"):
        if not isinstance(zadanie["dla_podagentow"], bool):
            raise BladAkcji("zle-zadanie", "Pole „dla podagentów” to tak albo nie.")
        roznice.append({"etykieta": "Instrukcja także dla podagentów", "bylo": stare.get("dla_podagentow"), "jest": zadanie["dla_podagentow"]})
        nowe["dla_podagentow"] = zadanie["dla_podagentow"]
    if "bloki" in zadanie and zadanie["bloki"] != (stare.get("bloki") or []):
        lista = zadanie["bloki"]
        if not isinstance(lista, list) or len(lista) > MAKS_BLOKOW or len(set(lista)) != len(lista):
            raise BladAkcji("zle-zadanie", f"Bloki to lista różnych ścieżek (najwyżej {MAKS_BLOKOW}).")
        nowe["bloki"] = [_sprawdz_blok_w_liscie(u, b) for b in lista]
        roznice.append({"etykieta": "Bloki wspólne", "bylo": stare.get("bloki") or [], "jest": nowe["bloki"]})
        zmiana_ustawien = True
    if "dopisek" in zadanie and zadanie["dopisek"] is not None:
        dopisek = z.sprawdz_tresc(zadanie["dopisek"], "Dopisek właściciela").strip()
        if dopisek != (stare.get("dopisek_wlasciciela") or "").strip():
            nowe["dopisek_wlasciciela"] = dopisek
            roznice.append({"etykieta": "Dopisek właściciela", "bylo": _znaki(stare.get("dopisek_wlasciciela")), "jest": _znaki(dopisek)})
    if zadanie.get("podstawa_tresc") is not None:
        tekst = z.sprawdz_tresc(zadanie["podstawa_tresc"], "Treść instrukcji")
        cel = biezaca["podstawa_zapis"]
        if tekst.strip() != (biezaca["podstawa_tresc"] or "").strip():
            pliki[cel] = tekst
            if stare.get("podstawa") != cel:
                nowe["podstawa"] = cel
            roznice.append({"etykieta": "Treść instrukcji (podstawa)", "bylo": _znaki(biezaca["podstawa_tresc"]), "jest": _znaki(tekst)})
    if nowe != stare:
        pliki[sciezka_json] = z.serializuj(nowe)
    for sciezka in pliki:
        z.sprawdz_sciezke("instrukcja", sciezka)
    ryzyko = ({"poziom": "srednie", "powod": "zmiana dotyczy sposobu podania instrukcji albo listy bloków wspólnych tego miejsca."} if zmiana_ustawien
              else {"poziom": "niskie", "powod": "zmiana dotyczy tylko treści instrukcji tego miejsca."})
    return Zmiana("instrukcja", f"{projekt}/{miejsce}", pliki, [f"{projekt}/{miejsce}"], roznice, ryzyko)


def zbuduj_blok(k: Kontekst, u: Ustawienia, zadanie: dict[str, Any]) -> Zmiana:
    nazwa = zadanie.get("nazwa")
    biezacy = odczytaj_blok(u, nazwa)
    if isinstance(zadanie.get("baza"), str) and zadanie["baza"] != biezacy["baza"]:
        raise BladAkcji("cel-zmienil-sie", "Ten blok zmienił się od chwili odczytu. Odśwież widok i powtórz zmianę.")
    typ = biezacy["typ"]
    pliki: dict[str, str | None] = {}
    kandydat: dict[str, str | None] = {}
    roznice: list[dict[str, Any]] = []
    if typ == "tylko-odczyt":
        raise BladAkcji("cel-niedozwolony", f"Blok {nazwa} jest dowiązaniem do pliku, którego panel nie zmienia.")
    tekst = z.sprawdz_tresc(zadanie.get("tresc"), "Treść bloku")
    cel = biezacy["sciezka"] if typ == "zwykly" else biezacy["cel"]
    if tekst.strip() != (biezacy["tresc"] or "").strip():
        pliki[cel] = tekst
        roznice.append({"etykieta": f"Treść bloku {nazwa}" + (f" (zapis w pliku {cel})" if typ == "dowiazanie" else ""),
                        "bylo": _znaki(biezacy["tresc"]), "jest": _znaki(tekst)})
        if typ == "dowiazanie":
            kandydat[biezacy["sciezka"]] = tekst
    for sciezka in pliki:
        z.sprawdz_sciezke("blok", sciezka)
    uzycie = uzycie_plikow(u)
    miejsca = z.ogranicz_miejsca(sorted(set(uzycie.get(biezacy["sciezka"], []) + uzycie.get(biezacy["cel"] or "", []))))
    wysokie = typ == "dowiazanie" or len(miejsca) > 1
    ryzyko = ({"poziom": "wysokie", "powod": f"zmiana zmieni instrukcję {len(miejsca)} miejsc" + (" i plik zasad serwera czytany także poza instrukcjami miejsc." if typ == "dowiazanie" else ".")}
              if wysokie else {"poziom": "srednie", "powod": "zmiana dotyczy bloku używanego przez jedno miejsce."})
    uwagi = [f"Blok czyta {len(miejsca)} miejsc: {', '.join(miejsca) or 'żadne'}."]
    return Zmiana("blok", nazwa, pliki, miejsca, roznice, ryzyko, kandydat=kandydat, uwagi=uwagi)
