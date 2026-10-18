"""Edytory treści instrukcji miejsca i bloków wspólnych (`danaco-system-prompt-config`) oraz ich odczyt dla okna „Instrukcja”.

Instrukcja miejsca składa się z podstawy (plik Markdown w katalogu miejsca), bloków wspólnych i dopisku właściciela (`instrukcja.json`); składanie skleja je
w `instrukcja.txt`. Okno zmienia treść podstawy, dopisek, sposób i drogę podania oraz listę bloków. Blok wspólny ma jeden z trzech rodzajów:
zwykły plik (zapis wprost), dowiązanie do pliku zasad serwera (zapis pliku docelowego; dowiązania panel nie usuwa i nie zastępuje) albo plik generowany
z dwóch źródeł (zapis źródeł i odtworzenie kopii generatorem `deploy/danaco-official-compose-instructions.py`, tak jak opisuje README bloków wspólnych).
"""

import posixpath
import re
from typing import Any

from . import config_rejestr, config_zakres as z
from .config_zakres import KATALOG_CODE_CLI, KATALOG_PROMPT, SERWERY, Zmiana
from .kontekst import BladZrodla, Kontekst
from .ustawienia import Ustawienia
from .uwierzytelnianie import BladAkcji

SPOSOBY = ("zastap", "dopisz")
DROGI = ("flaga", "hook")
PODSTAWA_WSPOLNA = f"{KATALOG_PROMPT}/common/danaco-official-session-base.md"
KATALOG_BLOKOW = f"{KATALOG_PROMPT}/common"
WZOR_BLOKU = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*\.md\Z")
MAKS_BLOKOW = 20
LIMIT_GENERATORA_S = 30.0
ZAKRESY_GENERATORA = "konta,admin,agent,diagnostic"
# Bloki odtwarzane generatorem z dwóch źródeł: nazwa pliku → źródła (zasady serwera z sekcjami i instrukcja właściciela). To kopie, więc zapis zmienia źródła
# i odtwarza kopię; lista odpowiada opisowi w `danaco-system-prompt-config/common/README.md`.
GENEROWANE = {
    "zasady-danaco-nexus.md": {
        "zasady": "danaco-server-config/rules/session-rules/danaco-nexus-source.md",
        "instrukcja": f"{KATALOG_CODE_CLI}/managed/danaco-nexus/danaco-official-instructions.md",
    },
}
GENERATOR = f"{KATALOG_CODE_CLI}/deploy/danaco-official-compose-instructions.py"


def _rozbierz(identyfikator: Any) -> tuple[str, str]:
    if not isinstance(identyfikator, str) or identyfikator.count("/") != 1:
        raise BladAkcji("zle-zadanie", "Miejsce trzeba wskazać w postaci projekt/miejsce.")
    projekt, miejsce = identyfikator.split("/")
    return z.sprawdz_nazwe(projekt, "Nazwa projektu"), z.sprawdz_nazwe(miejsce, "Nazwa miejsca")


def cel_podstawy(projekt: str, miejsce: str, aktualna: str) -> str:
    """Plik podstawy zapisywany przez okno: obecny, jeśli leży w katalogu instrukcji tego miejsca, inaczej własny `instrukcja.md` (podstawa wskazująca
    plik wspólny nie jest zmieniana w miejscu, bo zmiana dotknęłaby innych miejsc)."""
    wlasny = f"{KATALOG_PROMPT}/{projekt}/{miejsce}/"
    if aktualna.startswith(wlasny) and aktualna.endswith(".md") and "/" not in aktualna[len(wlasny):]:
        return aktualna
    return f"{wlasny}instrukcja.md"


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
    plik = config_rejestr.katalog_zlozony(u, projekt, miejsce) / "instrukcja.txt"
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
    podstawa = dane.get("podstawa") if isinstance(dane.get("podstawa"), str) else ""
    cel = cel_podstawy(projekt, miejsce, podstawa)
    bloki = []
    for wskazanie in dane.get("bloki") or []:
        if not isinstance(wskazanie, str):
            continue
        for sciezka in _rozwin(wskazanie):
            plik = u.danaco_config.korzen / z.zrodlo_miejsca(projekt, miejsce, sciezka)
            bloki.append({"wskazanie": wskazanie, "sciezka": sciezka, "istnieje": plik.is_file(), "dowiazanie": plik.is_symlink()})
    return {
        "id": f"{projekt}/{miejsce}", "projekt": projekt, "miejsce": miejsce, "baza": z.wersja_plikow(u, [sciezka_json, z.zrodlo_miejsca(projekt, miejsce, cel)]),
        "zrodla_konta": z.zrodlo_miejsca(projekt, miejsce, "") or None,
        "sposob": dane.get("sposob"), "przez": dane.get("przez"), "podstawa": podstawa, "podstawa_zapis": cel, "wspolna_podstawa": bool(podstawa) and podstawa != cel,
        "podstawa_tresc": z.czytaj_tekst(u, z.zrodlo_miejsca(projekt, miejsce, podstawa)) if podstawa else "", "bloki": bloki, "dopisek": dane.get("dopisek_wlasciciela") or "",
        "dla_podagentow": dane.get("dla_podagentow"), "bloki_wskazane": [b for b in (dane.get("bloki") or []) if isinstance(b, str)], "bloki_dostepne": lista_blokow(u)["bloki"], "sposoby": list(SPOSOBY), "drogi": list(DROGI),
        "szablon_podstawy": z.czytaj_tekst(u, PODSTAWA_WSPOLNA), "zlozona": _tekst_zlozony(u, projekt, miejsce),
        "serwery": (pliki["profile.json"].get("serwery") or list(SERWERY)),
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
    elif nazwa in GENEROWANE:
        typ = "generowany"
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
    if opis["typ"] == "generowany":
        zrodla = GENEROWANE[nazwa]
        wynik["zrodla"] = {klucz: {"sciezka": s, "tresc": z.czytaj_tekst(u, s)} for klucz, s in zrodla.items()}
    return wynik


def _pliki_bloku(opis: dict[str, Any]) -> list[str]:
    """Pliki, które zapis bloku może zmienić (do znacznika wersji)."""
    if opis["typ"] == "dowiazanie":
        return [opis["cel"]]
    if opis["typ"] == "generowany":
        return [opis["sciezka"], *GENEROWANE[opis["nazwa"]].values()]
    return [opis["sciezka"]]


# --- budowa zmian ------------------------------------------------------------------------------------------------------------


def _znaki(tekst: str | None) -> str:
    return f"{len((tekst or '').strip())} znaków"


def zbuduj_instrukcje(k: Kontekst, u: Ustawienia, zadanie: dict[str, Any]) -> Zmiana:
    projekt, miejsce = _rozbierz(zadanie.get("miejsce"))
    biezaca = odczytaj_instrukcje(u, f"{projekt}/{miejsce}")
    if isinstance(zadanie.get("baza"), str) and zadanie["baza"] != biezaca["baza"]:
        raise BladAkcji("cel-zmienil-sie", "Instrukcja tego miejsca zmieniła się od chwili odczytu. Odśwież widok i powtórz zmianę.")
    sciezka_json = z.sciezka_miejsca(projekt, miejsce, "instrukcja.json")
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
        # Konto składa się wyłącznie ze swoich źródeł: blok dopisany z listy wspólnej trafia do konta jako kopia (bez późniejszego dociągania).
        for wskazanie in nowe["bloki"]:
            for sciezka in _rozwin(wskazanie):
                kopia = z.zrodlo_miejsca(projekt, miejsce, sciezka)
                if kopia != sciezka and z.czytaj_tekst(u, kopia) is None:
                    pliki[kopia] = z.czytaj_tekst(u, sciezka) or ""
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
            pliki[z.zrodlo_miejsca(projekt, miejsce, cel)] = tekst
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


def _generuj(k: Kontekst, u: Ustawienia, zasady: str, instrukcja: str) -> str:
    """Kopia bloku generowanego z dwóch źródeł generatorem repozytorium (źródła w plikach tymczasowych; wynik z wyjścia generatora)."""
    import tempfile
    from pathlib import Path

    katalog = u.katalog_danych_config / "tmp"
    katalog.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.TemporaryDirectory(prefix="generator.", dir=katalog) as kat:
        plik_zasad, plik_instrukcji = Path(kat) / "zasady.md", Path(kat) / "instrukcja.md"
        plik_zasad.write_text(zasady, encoding="utf-8")
        plik_instrukcji.write_text(instrukcja, encoding="utf-8")
        argv = ["/usr/bin/python3", "-I", str(u.danaco_config.korzen / GENERATOR), "--zasady", str(plik_zasad), "--instrukcja", str(plik_instrukcji),
                "--zakresy", ZAKRESY_GENERATORA]
        try:
            kod, wyjscie = k.uruchom(argv, LIMIT_GENERATORA_S)
        except BladZrodla as blad:
            raise BladAkcji("blad-wykonania", f"Nie udało się odtworzyć bloku z jego źródeł: {blad}") from blad
    if kod != 0 or not wyjscie.strip():
        raise BladAkcji("cel-niedozwolony", "Źródła bloku nie dają poprawnej kopii: plik zasad serwera musi mieć sekcje o zakresach konta, admin, agent albo diagnostic.")
    return wyjscie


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
    if typ in ("zwykly", "dowiazanie"):
        tekst = z.sprawdz_tresc(zadanie.get("tresc"), "Treść bloku")
        cel = biezacy["sciezka"] if typ == "zwykly" else biezacy["cel"]
        if tekst.strip() != (biezacy["tresc"] or "").strip():
            pliki[cel] = tekst
            roznice.append({"etykieta": f"Treść bloku {nazwa}" + (f" (zapis w pliku {cel})" if typ == "dowiazanie" else ""),
                            "bylo": _znaki(biezacy["tresc"]), "jest": _znaki(tekst)})
            if typ == "dowiazanie":
                kandydat[biezacy["sciezka"]] = tekst
    else:
        zrodla = zadanie.get("zrodla")
        if not isinstance(zrodla, dict) or not set(zrodla) <= set(GENEROWANE[nazwa]):
            raise BladAkcji("zle-zadanie", "Źródła bloku generowanego to „instrukcja” i „zasady”.")
        teksty = {}
        for klucz, sciezka in GENEROWANE[nazwa].items():
            obecny = biezacy["zrodla"][klucz]["tresc"] or ""
            teksty[klucz] = z.sprawdz_tresc(zrodla[klucz], f"Źródło „{klucz}”") if klucz in zrodla else obecny
            if teksty[klucz].strip() != obecny.strip():
                pliki[sciezka] = teksty[klucz]
                roznice.append({"etykieta": f"Źródło bloku: {sciezka}", "bylo": _znaki(obecny), "jest": _znaki(teksty[klucz])})
        if pliki:
            kopia = _generuj(k, u, teksty["zasady"], teksty["instrukcja"])
            pliki[biezacy["sciezka"]] = kopia
            roznice.append({"etykieta": f"Kopia bloku {nazwa} (odtworzona ze źródeł)", "bylo": _znaki(biezacy["tresc"]), "jest": _znaki(kopia)})
    for sciezka in pliki:
        z.sprawdz_sciezke("blok", sciezka)
    uzycie = uzycie_plikow(u)
    miejsca = z.ogranicz_miejsca(sorted(set(uzycie.get(biezacy["sciezka"], []) + uzycie.get(biezacy["cel"] or "", []))))
    wysokie = typ in ("dowiazanie", "generowany") or len(miejsca) > 1
    ryzyko = ({"poziom": "wysokie", "powod": f"zmiana zmieni instrukcję {len(miejsca)} miejsc" + (" i plik zasad serwera czytany także poza instrukcjami miejsc." if typ == "dowiazanie" else ".")}
              if wysokie else {"poziom": "srednie", "powod": "zmiana dotyczy bloku używanego przez jedno miejsce."})
    uwagi = [f"Blok czyta {len(miejsca)} miejsc: {', '.join(miejsca) or 'żadne'}."]
    return Zmiana("blok", nazwa, pliki, miejsca, roznice, ryzyko, kandydat=kandydat, uwagi=uwagi)
