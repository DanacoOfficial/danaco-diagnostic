"""Edytor zmiennych Danaco Code CLI: rejestr `danaco-code-cli-variables.json` (zmienne `DANACO_CODE_CLI_*` i `DANACO_CODE_SESSIONS_*`) i zamrożenie wersji
`DANACO_CODE_CLI_VERSION_FREEZE` w zasadach wydań.

Rejestr jest jedynym źródłem wartości, które programy Code CLI (`danaco-code-cli`, uruchamiacze, przestrzeń sesji, pośrednik kont modelu) czytały dotąd jako stałe w kodzie.
Każda zmienna ma w rejestrze `wartosc` (`null` = wartość domyślna programu), `domyslna`, `typ` (`liczba`, `tekst`, `lista`), program, opis i skutek zmiany.
Panel zmienia wyłącznie pole `wartosc` istniejących zmiennych (nowych zmiennych nie zakłada, bo bez obsługi w programie nic by nie zmieniły) i sprawdza typ
względem wartości domyślnej. Zapis idzie wspólnym potokiem `zapisz-zasob-konfiguracji` (rodzaj `zmienne-danaco`): podgląd „było → będzie”, okno skutków, commit,
publikacja. Programy czytają rejestr przy każdym uruchomieniu, a pośrednik kont modelu tylko przy starcie, więc krok `zastosuj-zmienne-danaco` na każdym serwerze pobiera zmianę
i uruchamia go ponownie, gdy rejestr jest nowszy niż jego proces.
"""

import json
import re
from datetime import datetime
from typing import Any

from . import config_zakres as z
from .config_git import blokada_zapisu
from .config_zakres import Zmiana
from .kontekst import BladZrodla, Kontekst
from .poza_sandbox import ostatni_wiersz, uruchom as uruchom_poza_sandbox
from .ustawienia import Ustawienia
from .uwierzytelnianie import BladAkcji

RODZAJ = "zmienne-danaco"
IDENTYFIKATOR = "code-cli"
PLIK_ZMIENNYCH = z.PLIK_ZMIENNYCH_DANACO
PLIK_ZASAD = z.PLIK_ZASAD_WYDAN
ZAMROZENIE = "DANACO_CODE_CLI_VERSION_FREEZE"
PROGRAM_POSREDNIKA = "danaco-code-cli-gateway"
USLUGA_POSREDNIKA = "danaco-code-cli-gateway.service"
WZOR_NAZWY = re.compile(r"^DANACO_CODE_(?:CLI|SESSIONS)_[A-Z0-9_]+\Z")
WZOR_WERSJI = re.compile(r"^\d{1,4}\.\d{1,4}\.\d{1,6}\Z")
TYPY = ("liczba", "tekst", "lista")
MAKS_TEKSTU = 2048
MAKS_LISTY = 200
LIMIT_POLECENIA_S = 60.0
OPIS_ZAMROZENIA = ("Jedyna dopuszczona wersja silnika Code CLI. Automat, kandydaci z aplikacji, pobieranie i przypinanie innych wersji są odrzucane (poza cofnięciem "
                   "awaryjnym produkcji). Puste pole = bez zamrożenia.")


def _rejestr(u: Ustawienia) -> dict[str, Any]:
    dane = z.czytaj_obiekt_json(u, PLIK_ZMIENNYCH)
    if not isinstance(dane.get("zmienne"), dict):
        raise BladAkcji("cel-niedozwolony", f"Rejestr zmiennych Danaco ({PLIK_ZMIENNYCH}) nie ma obiektu „zmienne”.")
    return dane


def _wpis(nazwa: str, opis: dict[str, Any]) -> dict[str, Any]:
    wartosc = opis.get("wartosc")
    return {"nazwa": nazwa, "plik": PLIK_ZMIENNYCH, "typ": opis.get("typ") if opis.get("typ") in TYPY else "tekst", "program": str(opis.get("program") or ""),
            "opis": str(opis.get("opis") or ""), "skutek": str(opis.get("skutek") or ""), "domyslna": opis.get("domyslna"), "wartosc": wartosc,
            "jawna": wartosc is not None, "efektywna": opis.get("domyslna") if wartosc is None else wartosc, "posrednik": PROGRAM_POSREDNIKA in str(opis.get("program") or "")}


def odczytaj(u: Ustawienia) -> dict[str, Any]:
    """Stan dla okna: zmienne rejestru (z wartością jawną albo domyślną), zamrożenie wersji z zasad wydań i znacznik wersji obu plików (`baza`)."""
    rejestr = _rejestr(u)
    zasady = z.czytaj_obiekt_json(u, PLIK_ZASAD)
    zmienne = [_wpis(n, o) for n, o in sorted(rejestr["zmienne"].items()) if isinstance(o, dict) and WZOR_NAZWY.match(n)]
    zamrozona = zasady.get(ZAMROZENIE)
    zmienne.insert(0, {"nazwa": ZAMROZENIE, "plik": PLIK_ZASAD, "typ": "wersja", "program": "danaco-code-cli", "opis": OPIS_ZAMROZENIA,
                       "skutek": "Działa od następnego wywołania danaco-code-cli (automat wydań, panel wersji); trwających sesji nie dotyka.",
                       "domyslna": None, "wartosc": zamrozona, "jawna": zamrozona is not None, "efektywna": zamrozona, "posrednik": False})
    return {"pliki": [PLIK_ZMIENNYCH, PLIK_ZASAD], "opis": str(rejestr.get("opis") or ""), "baza": z.wersja_plikow(u, [PLIK_ZMIENNYCH, PLIK_ZASAD]), "zmienne": zmienne}


def sprawdz_wartosc(nazwa: str, typ: str, domyslna: Any, wartosc: Any) -> Any:
    """Wartość zgodna z typem zmiennej (`None` = powrót do domyślnej); liczby nieujemne i całkowite, gdy domyślna jest całkowita; lista o elementach typu
    elementów domyślnej; tekst w jednym wierszu. Zamrożenie wersji to numer wersji `x.y.z` albo `None`."""
    if wartosc is None:
        return None
    if typ == "wersja":
        if not isinstance(wartosc, str) or not WZOR_WERSJI.match(wartosc.strip()):
            raise BladAkcji("zle-zadanie", f"{nazwa} to numer wersji w postaci 2.1.301 albo puste pole (bez zamrożenia).")
        return wartosc.strip()
    if typ == "liczba":
        if isinstance(wartosc, bool) or not isinstance(wartosc, (int, float)):
            raise BladAkcji("zle-zadanie", f"{nazwa} to liczba.")
        if isinstance(domyslna, int) and not isinstance(domyslna, bool) and not float(wartosc).is_integer():
            raise BladAkcji("zle-zadanie", f"{nazwa} to liczba całkowita.")
        if wartosc < 0:
            raise BladAkcji("zle-zadanie", f"{nazwa} nie może być ujemna.")
        if nazwa.endswith("_PORT") and not 1 <= wartosc <= 65535:
            raise BladAkcji("zle-zadanie", f"{nazwa} to numer portu od 1 do 65535.")
        return int(wartosc) if isinstance(domyslna, int) and not isinstance(domyslna, bool) else wartosc
    if typ == "lista":
        if not isinstance(wartosc, list) or len(wartosc) > MAKS_LISTY:
            raise BladAkcji("zle-zadanie", f"{nazwa} to lista (najwyżej {MAKS_LISTY} pozycji).")
        wzor = domyslna[0] if isinstance(domyslna, list) and domyslna else None
        for e in wartosc:
            if isinstance(wzor, int) and not isinstance(wzor, bool):
                if isinstance(e, bool) or not isinstance(e, int):
                    raise BladAkcji("zle-zadanie", f"{nazwa}: każda pozycja listy to liczba całkowita.")
            elif not isinstance(e, str) or not e.strip() or "\n" in e or len(e) > MAKS_TEKSTU:
                raise BladAkcji("zle-zadanie", f"{nazwa}: każda pozycja listy to niepusty tekst w jednym wierszu.")
        return [e.strip() if isinstance(e, str) else e for e in wartosc]
    if not isinstance(wartosc, str) or not wartosc.strip() or len(wartosc) > MAKS_TEKSTU or any(ord(c) < 32 for c in wartosc):
        raise BladAkcji("zle-zadanie", f"{nazwa} to niepusty tekst w jednym wierszu (najwyżej {MAKS_TEKSTU} znaków).")
    return wartosc.strip()


def zbuduj_zmiane(k: Kontekst, u: Ustawienia, zadanie: dict[str, Any]) -> Zmiana:
    """Zadanie okna: `zmienne` = {NAZWA: wartość albo `null` (wartość domyślna)}; pozostałe zmienne zostają bez zmian."""
    del k
    biezace = odczytaj(u)
    if isinstance(zadanie.get("baza"), str) and zadanie["baza"] != biezace["baza"]:
        raise BladAkcji("cel-zmienil-sie", "Zmienne Danaco zmieniły się od chwili odczytu. Odśwież widok i powtórz zmianę.")
    obce = [p for p in zadanie if p not in ("rodzaj", "baza", "autor", "zmienne")]
    zmienne = zadanie.get("zmienne")
    if obce or not isinstance(zmienne, dict):
        raise BladAkcji("zle-zadanie", "Zmianę zmiennych Danaco opisuje obiekt „zmienne” (nazwa → wartość albo null).")
    znane = {w["nazwa"]: w for w in biezace["zmienne"]}
    nieznane = [n for n in zmienne if n not in znane]
    if nieznane:
        raise BladAkcji("cel-niedozwolony", f"Panel nie zakłada nowych zmiennych: {nieznane[0]} nie ma w rejestrze (zmienną dodaje się razem z jej obsługą w programie).")
    rejestr = _rejestr(u)
    zasady = z.czytaj_obiekt_json(u, PLIK_ZASAD)
    roznice: list[dict[str, Any]] = []
    zmienione: set[str] = set()
    posrednik = False
    for nazwa in sorted(zmienne):
        wpis = znane[nazwa]
        wartosc = sprawdz_wartosc(nazwa, wpis["typ"], wpis["domyslna"], zmienne[nazwa])
        if wartosc == wpis["wartosc"]:
            continue
        if wpis["plik"] == PLIK_ZASAD:
            zasady[ZAMROZENIE] = wartosc
        else:
            rejestr["zmienne"][nazwa]["wartosc"] = wartosc
            posrednik = posrednik or wpis["posrednik"]
        zmienione.add(wpis["plik"])
        roznice.append({"etykieta": nazwa, "bylo": wpis["efektywna"] if wpis["jawna"] else f"domyślna ({_pokaz(wpis['domyslna'])})",
                        "jest": wartosc if wartosc is not None else f"domyślna ({_pokaz(wpis['domyslna'])})"})
    if not roznice:
        return Zmiana(RODZAJ, IDENTYFIKATOR, {}, [], [], serwery=list(z.SERWERY))
    pliki = {s: z.serializuj(rejestr if s == PLIK_ZMIENNYCH else zasady) for s in sorted(zmienione)}
    for sciezka in pliki:
        z.sprawdz_sciezke(RODZAJ, sciezka)
    zamrozenie = PLIK_ZASAD in pliki
    ryzyko = ({"poziom": "srednie", "powod": "zmienne pośrednika kont modelu dotyczą każdego zapytania do modelu ze wszystkich sesji; pośrednik zostanie uruchomiony ponownie."} if posrednik else
              {"poziom": "srednie", "powod": "zmiana działa w każdym następnym uruchomieniu programów Code CLI na obu serwerach."})
    uwagi = ["Programy Code CLI czytają rejestr przy każdym uruchomieniu: zmiana działa od następnego wywołania, trwających sesji nie zmienia.",
             *(["Pośrednik kont modelu czyta zmienne tylko przy starcie: krok „Zastosuj zmienne” uruchomi ją ponownie (zapytania w toku mogą zostać przerwane i sesja je ponowi)."] if posrednik else []),
             *(["Zamrożenie wersji działa od następnego wywołania danaco-code-cli (automat wydań i panel wersji)."] if zamrozenie else []),
             "Drugi serwer dostaje zmianę po publikacji, krokiem „Zastosuj zmienne”."]
    return Zmiana(RODZAJ, IDENTYFIKATOR, pliki, [], roznice, ryzyko, serwery=list(z.SERWERY), uwagi=uwagi)


def _pokaz(w: Any) -> str:
    if w is None:
        return "brak"
    return ", ".join(map(str, w)) if isinstance(w, list) else str(w)


# --- zastosowanie na serwerze -------------------------------------------------------------------------------------------------


def _start_posrednika(k: Kontekst) -> float | None:
    """Czas startu procesu pośrednika kont modelu (sekundy epoki) albo `None`, gdy pośrednik nie działa."""
    try:
        kod, wyjscie = uruchom_poza_sandbox(k, ["systemctl", "show", "--timestamp=unix", "-p", "ExecMainStartTimestamp", "--value", USLUGA_POSREDNIKA], LIMIT_POLECENIA_S)
    except BladZrodla:
        return None
    tekst = wyjscie.strip().lstrip("@")
    try:
        return float(tekst) if kod == 0 and tekst else None
    except ValueError:
        return None


def zastosuj(k: Kontekst, u: Ustawienia) -> dict[str, Any]:
    """Pobiera zmiany konfiguracji (`git pull --ff-only`) i uruchamia ponownie pośrednika kont modelu, gdy rejestr zmiennych jest nowszy niż jego proces; reszta programów czyta
    rejestr sama przy następnym uruchomieniu."""
    from . import config_zapis  # config_zapis importuje moduły edytorów

    with blokada_zapisu(u):
        if not u.serwer_wydaje_polecenia:
            config_zapis.pobierz_konfiguracje(u)
    try:
        zmieniony = (u.danaco_config.korzen / PLIK_ZMIENNYCH).stat().st_mtime
    except OSError as blad:
        raise BladAkcji("blad-wykonania", f"Brak rejestru zmiennych Danaco na serwerze {u.serwer}: {blad}") from blad
    start = _start_posrednika(k)
    if start is None:
        return {"komunikat": f"Pobrano zmienne Danaco na serwerze {u.serwer}. Pośrednik kont modelu nie działa, więc nie było czego uruchamiać ponownie; programy czytają rejestr przy uruchomieniu.",
                "szczegoly": {"serwer": u.serwer, "posrednik": "nie dziala"}}
    if start >= zmieniony:
        return {"komunikat": f"Zmienne Danaco są na serwerze {u.serwer} aktualne; pośrednik kont modelu działa od chwili po ostatniej zmianie rejestru, więc nie wymaga ponownego uruchomienia.",
                "szczegoly": {"serwer": u.serwer, "posrednik": "aktualny"}}
    try:
        kod, wyjscie = uruchom_poza_sandbox(k, ["systemctl", "try-restart", USLUGA_POSREDNIKA], LIMIT_POLECENIA_S)
        if kod == 0:
            kod, wyjscie = uruchom_poza_sandbox(k, ["systemctl", "is-active", USLUGA_POSREDNIKA], LIMIT_POLECENIA_S)
    except BladZrodla as blad:
        raise BladAkcji("blad-wykonania", f"Nie udało się uruchomić ponownie pośrednika kont modelu: {blad}") from blad
    if kod != 0:
        raise BladAkcji("blad-wykonania", f"Pośrednik kont modelu nie działa po ponownym uruchomieniu ({ostatni_wiersz(wyjscie)}). Cofnij zmianę zmiennych w historii i zastosuj ją ponownie.")
    return {"komunikat": f"Pobrano zmienne Danaco i uruchomiono ponownie pośrednika kont modelu na serwerze {u.serwer} ({datetime.now().strftime('%H:%M:%S')}); pośrednik działa.",
            "szczegoly": {"serwer": u.serwer, "posrednik": "uruchomiony ponownie"}}
