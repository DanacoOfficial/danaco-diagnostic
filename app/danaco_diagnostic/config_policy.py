# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Edytor polityki zarządzanej serwera (`danaco-code-cli-config/managed/<serwer>/managed-settings.json`) z blokadami i próbą przed zapisem.

Polityka obowiązuje w każdej sesji każdego konta na serwerze (`/etc/claude-code`), więc błędna blokuje także sesje, którymi by ją naprawiano. Zasady bezpieczeństwa:
1. Edytowalne są cztery klucze: `env`, `language`, `claudeMdExcludes` i `hooks`; innych kluczy panel nie dodaje (obecne zostają bez zmian).
2. Pozycje zabronione w katalogu Code CLI (zmienne, ustawienia i ich zakazane wartości) są odrzucane także w polityce; zmienne nie przyjmują wartości
   wyglądających na sekret.
3. Hooki: polecenie musi leżeć w `/usr/local/sbin` i mieć wiersz w manifeście `danaco-server-config`; hooki chronione (guardy, hooki sesji, języka, sekretów
   i pracy) nie mogą zniknąć ani zmienić zdarzenia, dopasowania lub polecenia. Lista chronionych programów jest daną (`managed/protected-hooks.json`), a bez niej
   obowiązuje lista wbudowana.
4. Przed zapisem kandydat przechodzi wdrożenie próbne `danaco-managed-deploy --dry-run` (kontrola składni, manifestu hooków, wartości tajnych w `env` i testy
   guardów) w kopii próbnej repozytorium oraz złożenie miejsc, które przejmują politykę serwera.
"""

import re
import tempfile
from pathlib import Path
from typing import Any

from . import config_directory as config_katalog, config_trial_repository as config_proba, config_scope as z, config_changes as config_zmiany
from .config_git import uruchom_polaczone
from .config_scope import KATALOG_CODE_CLI, SERWERY, Zmiana
from .context import BladZrodla, Kontekst
from .outside_sandbox import uruchom as uruchom_poza_sandbox
from .configuration_repository import WZORZEC_SEKRETU
from .settings import Ustawienia
from .authentication import BladAkcji

KLUCZE_EDYTOWALNE = ("env", "language", "claudeMdExcludes", "hooks")
# Nazwy programów hooków w `/usr/local/sbin`; `danaco-straze-hook` to dotychczasowa nazwa hooka polityki (guard), którą zmienia dopiero etap hooków planu zmiany nazw.
CHRONIONE_DOMYSLNE = (
    "danaco-straze-hook", "danaco-praca-hook", "danaco-sesja-hook", "danaco-jezyk-hook", "danaco-secrets-hook", "danaco-po-zapisie-hook",
    "danaco-programs-hook", "danaco-jednokrotne-testy-hook",
)
PLIK_CHRONIONYCH = f"{KATALOG_CODE_CLI}/managed/protected-hooks.json"
WDROZENIE = f"{KATALOG_CODE_CLI}/deploy/danaco-managed-deploy"
MANIFEST_SERWERA = "danaco-server-config/deploy/manifest.tsv"
WZOR_ZMIENNEJ = re.compile(r"^[A-Z][A-Z0-9_]{0,99}\Z")
WZOR_POLECENIA = re.compile(r"^(/usr/local/sbin/[a-z0-9][a-z0-9-]*)((?: [A-Za-z0-9._:=/@,+-]{1,120}){0,6})\Z")
WZOR_JEZYKA = re.compile(r"^[A-Za-z][A-Za-z -]{1,30}\Z")
MAKS_WARTOSCI_ZMIENNEJ = 4000
MAKS_WYKLUCZEN = 50
MAKS_HOOKOW = 80
LIMIT_WDROZENIA_PROBNEGO_S = 240.0
LIMIT_WDROZENIA_S = 300.0
SKROT_SERWERA = {"danaco-server": "server", "danaco-nexus": "nexus"}


def sciezka_polityki(serwer: str) -> str:
    if serwer not in SERWERY:
        raise BladAkcji("zle-zadanie", "Serwer polityki to danaco-server albo danaco-nexus.")
    return f"{KATALOG_CODE_CLI}/managed/{serwer}/managed-settings.json"


def _chronione_programy(u: Ustawienia) -> set[str]:
    dane = z.czytaj_obiekt_json(u, PLIK_CHRONIONYCH) if z.czytaj_tekst(u, PLIK_CHRONIONYCH) is not None else {}
    return set(CHRONIONE_DOMYSLNE) | {p for p in dane.get("programy", []) if isinstance(p, str)}


def _hooki_plaskie(hooki: Any) -> list[dict[str, Any]]:
    wynik = []
    for zdarzenie, grupy in (hooki or {}).items() if isinstance(hooki, dict) else []:
        for grupa in grupy if isinstance(grupy, list) else []:
            for hook in grupa.get("hooks", []) if isinstance(grupa, dict) else []:
                wynik.append({"zdarzenie": zdarzenie, "matcher": grupa.get("matcher", ""), "polecenie": hook.get("command", ""), "limit": hook.get("timeout"),
                              "typ": hook.get("type")})
    return wynik


def _program(polecenie: str) -> str:
    return polecenie.split(" ", 1)[0].rsplit("/", 1)[-1]


def _wiersze_manifestu(u: Ustawienia, serwer: str) -> set[str]:
    tekst = z.czytaj_tekst(u, MANIFEST_SERWERA) or ""
    wynik = set()
    for wiersz in tekst.splitlines():
        kolumny = wiersz.split("\t")
        if len(kolumny) >= 3 and not wiersz.startswith("#") and kolumny[0] in (SKROT_SERWERA[serwer], "*"):
            wynik.add(kolumny[2])
    return wynik


def _zabronione(u: Ustawienia) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """Zabronione zmienne i ustawienia z katalogu Code CLI (nazwa → pozycja) oraz pozycje z zakazanymi wartościami."""
    pozycje, _, _ = config_katalog.czytaj_katalog_code_cli(u.danaco_config.repozytorium)
    zabronione, z_wartosciami = {}, {}
    for p in pozycje:
        if p.get("rodzaj") in ("zmienna", "zmienna_ogolna", "ustawienie") and isinstance(p.get("nazwa"), str):
            if p.get("zabronione"):
                zabronione[p["nazwa"]] = p
            if p.get("zakazane_wartosci"):
                z_wartosciami[p["nazwa"]] = p
    return zabronione, z_wartosciami


def _zdarzenia_hookow(u: Ustawienia) -> list[str]:
    pozycje, _, _ = config_katalog.czytaj_katalog_code_cli(u.danaco_config.repozytorium)
    return sorted(p["nazwa"] for p in pozycje if p.get("rodzaj") == "zdarzenie_hooka" and isinstance(p.get("nazwa"), str))


def _miejsca_polityki(u: Ustawienia, serwer: str) -> list[str]:
    return [i for i, pliki in z.miejsca_nowego_ukladu(u).items()
            if (pliki["hooki.json"] or {}).get("z_polityki_serwera") is True and serwer in ((pliki["profile.json"] or {}).get("serwery") or SERWERY)]


def odczytaj_polityke(u: Ustawienia, serwer: Any) -> dict[str, Any]:
    sciezka = sciezka_polityki(serwer)
    dane = z.czytaj_obiekt_json(u, sciezka)
    chronione = _chronione_programy(u)
    manifest = _wiersze_manifestu(u, serwer)
    hooki = [{**h, "chroniony": _program(h["polecenie"]) in chronione, "w_manifescie": h["polecenie"].split(" ", 1)[0] in manifest} for h in _hooki_plaskie(dane.get("hooks"))]
    zabronione, _ = _zabronione(u)
    return {
        "serwer": serwer, "sciezka": sciezka, "baza": z.wersja_plikow(u, [sciezka]), "env": dane.get("env") or {}, "language": dane.get("language"),
        "claudeMdExcludes": dane.get("claudeMdExcludes") or [], "hooks": dane.get("hooks") or {}, "hooki": hooki, "zdarzenia": _zdarzenia_hookow(u),
        "chronione_programy": sorted(chronione), "inne_klucze": sorted(set(dane) - set(KLUCZE_EDYTOWALNE)), "zabronione_nazwy": sorted(zabronione),
        "miejsca": _miejsca_polityki(u, serwer), "dostepne_polecenia": sorted(manifest), "lokalny": serwer == u.serwer,
    }


def _zakazana_wartosc(pozycja: dict[str, Any], wartosc: str) -> str | None:
    for regula in pozycja.get("zakazane_wartosci") or []:
        if not isinstance(regula, dict):
            continue
        if "rowna" in regula and wartosc == str(regula["rowna"]):
            return regula.get("opis") or "wartość zakazana"
        klucz = regula.get("wzorzec_json_klucz")
        if klucz and re.search(rf'"{re.escape(str(klucz))}"\s*:', wartosc):
            return regula.get("opis") or "wartość zakazana"
    return None


def _sprawdz_env(u: Ustawienia, env: Any) -> dict[str, str]:
    if not isinstance(env, dict) or len(env) > 200:
        raise BladAkcji("zle-zadanie", "Zmienne polityki to obiekt nazwa → tekst.")
    zabronione, z_wartosciami = _zabronione(u)
    for nazwa, wartosc in env.items():
        if not isinstance(nazwa, str) or not WZOR_ZMIENNEJ.match(nazwa) or not isinstance(wartosc, str) or len(wartosc) > MAKS_WARTOSCI_ZMIENNEJ or "\n" in wartosc:
            raise BladAkcji("zle-zadanie", f"Zmienna {nazwa}: nazwa ma wielkie litery, cyfry i podkreślenia, a wartość jest jednowierszowym tekstem.")
        if nazwa in zabronione:
            raise BladAkcji("cel-niedozwolony", f"Zmiennej {nazwa} nie wolno ustawiać: {zabronione[nazwa].get('powod') or 'blokada w katalogu Code CLI'}")
        if nazwa in z_wartosciami and (powod := _zakazana_wartosc(z_wartosciami[nazwa], wartosc)):
            raise BladAkcji("cel-niedozwolony", f"Wartość zmiennej {nazwa} jest zakazana: {powod}")
        if WZORZEC_SEKRETU.search(f"{nazwa}={wartosc}") or re.search(r"(?i)(token|secret|haslo|password|api_?key)", nazwa):
            raise BladAkcji("cel-niedozwolony", f"Zmienna {nazwa} wygląda na sekret. Sekretów nie wpisuje się do polityki (są w /etc/danaco/secrets).")
    return dict(env)


def _sprawdz_hooki(u: Ustawienia, serwer: str, hooki: Any, obecne: Any) -> dict[str, Any]:
    if not isinstance(hooki, dict) or len(hooki) > 40:
        raise BladAkcji("zle-zadanie", "Hooki polityki to obiekt zdarzenie → lista grup.")
    zdarzenia, manifest = set(_zdarzenia_hookow(u)) | set((obecne or {})), _wiersze_manifestu(u, serwer)
    laczna = 0
    for zdarzenie, grupy in hooki.items():
        if zdarzenie not in zdarzenia or not isinstance(grupy, list):
            raise BladAkcji("zle-zadanie", f"Zdarzenie hooka „{zdarzenie}” nie jest znane.")
        for grupa in grupy:
            if not isinstance(grupa, dict) or set(grupa) - {"matcher", "hooks"} or not isinstance(grupa.get("hooks"), list):
                raise BladAkcji("zle-zadanie", f"Hooki zdarzenia {zdarzenie}: każda grupa ma pola matcher i hooks.")
            if "matcher" in grupa and not isinstance(grupa["matcher"], str):
                raise BladAkcji("zle-zadanie", f"Hooki zdarzenia {zdarzenie}: dopasowanie (matcher) to tekst.")
            for hook in grupa["hooks"]:
                laczna += 1
                if not isinstance(hook, dict) or hook.get("type") != "command" or set(hook) - {"type", "command", "timeout"}:
                    raise BladAkcji("zle-zadanie", f"Hooki zdarzenia {zdarzenie}: dozwolone są polecenia z polami type, command i timeout.")
                dopasowanie = WZOR_POLECENIA.match(hook.get("command") if isinstance(hook.get("command"), str) else "")
                if dopasowanie is None:
                    raise BladAkcji("cel-niedozwolony", f"Hook zdarzenia {zdarzenie}: polecenie musi być programem z /usr/local/sbin z kilkoma prostymi argumentami.")
                if dopasowanie.group(1) not in manifest:
                    raise BladAkcji("cel-niedozwolony", f"Program {dopasowanie.group(1)} nie ma wiersza w manifeście serwera, więc wdrożenie by go odrzuciło.")
                limit = hook.get("timeout")
                if limit is not None and (isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 600):
                    raise BladAkcji("zle-zadanie", f"Hook zdarzenia {zdarzenie}: limit czasu to liczba sekund od 1 do 600.")
    if laczna > MAKS_HOOKOW:
        raise BladAkcji("zle-zadanie", f"Hooków jest za dużo (najwyżej {MAKS_HOOKOW}).")
    chronione = _chronione_programy(u)
    nowe = {(h["zdarzenie"], h["matcher"], h["polecenie"]) for h in _hooki_plaskie(hooki)}
    for h in _hooki_plaskie(obecne):
        if _program(h["polecenie"]) in chronione and (h["zdarzenie"], h["matcher"], h["polecenie"]) not in nowe:
            raise BladAkcji("cel-niedozwolony", f"Hooka {_program(h['polecenie'])} (zdarzenie {h['zdarzenie']}) nie można usunąć ani zmienić: to guard albo hook sesji serwera.")
    return hooki


def zbuduj_polityke(k: Kontekst, u: Ustawienia, zadanie: dict[str, Any]) -> Zmiana:
    serwer = zadanie.get("serwer")
    biezaca = odczytaj_polityke(u, serwer)
    if isinstance(zadanie.get("baza"), str) and zadanie["baza"] != biezaca["baza"]:
        raise BladAkcji("cel-zmienil-sie", "Polityka tego serwera zmieniła się od chwili odczytu. Odśwież widok i powtórz zmianę.")
    sciezka = biezaca["sciezka"]
    stare = z.czytaj_obiekt_json(u, sciezka)
    nowe = dict(stare)
    zabronione, _ = _zabronione(u)
    roznice: list[dict[str, Any]] = []
    for klucz in zadanie:
        if klucz in zabronione or (klucz not in KLUCZE_EDYTOWALNE and klucz in ("disableAllHooks", "apiKeyHelper", "permissions")):
            raise BladAkcji("cel-niedozwolony", f"Ustawienia {klucz} nie wolno zmieniać w polityce serwera.")
    if "env" in zadanie:
        env = _sprawdz_env(u, zadanie["env"])
        if env != (stare.get("env") or {}):
            roznice += [{"etykieta": f"Zmienna {n}", "bylo": (stare.get("env") or {}).get(n), "jest": env.get(n)} for n in sorted(set(env) | set(stare.get("env") or {})) if env.get(n) != (stare.get("env") or {}).get(n)]
            nowe["env"] = env
    if "language" in zadanie and zadanie["language"] != stare.get("language"):
        if not isinstance(zadanie["language"], str) or not WZOR_JEZYKA.match(zadanie["language"]):
            raise BladAkcji("zle-zadanie", "Język odpowiedzi to krótka nazwa (litery).")
        roznice.append({"etykieta": "Język odpowiedzi", "bylo": stare.get("language"), "jest": zadanie["language"]})
        nowe["language"] = zadanie["language"]
    if "claudeMdExcludes" in zadanie and zadanie["claudeMdExcludes"] != (stare.get("claudeMdExcludes") or []):
        lista = zadanie["claudeMdExcludes"]
        if not isinstance(lista, list) or len(lista) > MAKS_WYKLUCZEN or not all(isinstance(w, str) and 0 < len(w) <= 300 and "\n" not in w for w in lista):
            raise BladAkcji("zle-zadanie", f"Wykluczenia CLAUDE.md to lista wzorców (najwyżej {MAKS_WYKLUCZEN}).")
        roznice.append({"etykieta": "Wykluczenia plików CLAUDE.md", "bylo": stare.get("claudeMdExcludes") or [], "jest": lista})
        nowe["claudeMdExcludes"] = lista
    if "hooks" in zadanie and zadanie["hooks"] != (stare.get("hooks") or {}):
        hooki = _sprawdz_hooki(u, serwer, zadanie["hooks"], stare.get("hooks"))
        przed, po = {(h["zdarzenie"], h["matcher"], h["polecenie"]) for h in _hooki_plaskie(stare.get("hooks"))}, {(h["zdarzenie"], h["matcher"], h["polecenie"]) for h in _hooki_plaskie(hooki)}
        roznice += [{"etykieta": f"Hook {_program(p)} ({zd})", "bylo": "jest", "jest": "usunięty"} for zd, _, p in sorted(przed - po)]
        roznice += [{"etykieta": f"Hook {_program(p)} ({zd})", "bylo": "brak", "jest": "dodany"} for zd, _, p in sorted(po - przed)]
        nowe["hooks"] = hooki
    if nowe != stare:
        # Blokady katalogu Code CLI (pozycje zabronione i wartości zakazane) tą samą funkcją co zasady miejsca; sprawdza tylko to, co się zmienia.
        config_zmiany.sprawdz_polityke_serwera(nowe, config_katalog.opis_code_cli(u.danaco_config.repozytorium), stare)
    pliki = {sciezka: z.serializuj(nowe)} if nowe != stare else {}
    for s in pliki:
        z.sprawdz_sciezke("polityka-serwera", s)
    miejsca = z.ogranicz_miejsca(biezaca["miejsca"]) if serwer == u.serwer else []
    ryzyko = {"poziom": "wysokie", "powod": f"polityka obowiązuje w każdej sesji każdego konta na serwerze {serwer}; błąd mógłby zablokować także sesje naprawcze."}
    uwagi = ["Zmiana działa w sesjach dopiero po osobnym wdrożeniu polityki do /etc/claude-code (następny krok).", f"Miejsca przejmujące politykę: {', '.join(biezaca['miejsca']) or 'brak'}."]
    return Zmiana("polityka-serwera", serwer, pliki, miejsca, roznice, ryzyko, serwery=[serwer], uwagi=uwagi, polityka_serwera=serwer)


# --- próba wdrożenia ----------------------------------------------------------------------------------------------------------


def proba_wdrozenia(k: Kontekst, u: Ustawienia, serwer: str, pliki: dict[str, str | None]) -> str:
    """Wdrożenie próbne `danaco-managed-deploy --dry-run` z kandydatem w kopii próbnej repozytorium (skrypt jest w niej prawdziwym plikiem, więc czyta
    kandydata, a nie repozytorium); bez roota i bez zmian w /etc. Zwraca ostatni wiersz wyjścia albo zgłasza odmowę z powodem."""
    skrypt = z.czytaj_tekst(u, WDROZENIE)
    if skrypt is None:
        raise BladAkcji("blad-wykonania", "Brak skryptu wdrożenia polityki w repozytorium konfiguracji.")
    with config_proba.kopia_repozytorium(u, {**pliki, WDROZENIE: skrypt}) as (kopia, _):
        (kopia / WDROZENIE).chmod(0o755)
        with tempfile.TemporaryDirectory(prefix="proba.", dir=kopia.parent) as katalog_proby:
            try:
                kod, wyjscie = uruchom_polaczone(k, ["/bin/bash", str(kopia / WDROZENIE), "--server", serwer, "--dry-run", katalog_proby], LIMIT_WDROZENIA_PROBNEGO_S)
            except BladZrodla as blad:
                raise BladAkcji("blad-wykonania", f"Nie udało się wykonać wdrożenia próbnego polityki: {blad}") from blad
    if kod != 0:
        powod = " ".join(w.strip() for w in wyjscie.splitlines() if w.strip())[-500:]
        raise BladAkcji("cel-niedozwolony", f"Wdrożenie próbne polityki serwera {serwer} nie przeszło kontroli: {powod or 'skrypt zakończył się błędem'}")
    wiersze = [w.strip() for w in wyjscie.splitlines() if w.strip()]
    return wiersze[-1] if wiersze else "wdrożenie próbne przeszło"


# --- wdrożenie do /etc/claude-code ---------------------------------------------------------------------------------------------


def wdroz_polityke(k: Kontekst, u: Ustawienia, serwer: str) -> dict[str, Any]:
    """Wdraża zatwierdzoną politykę serwera do `/etc/claude-code` (skrypt repozytorium jako root poza sandboxem usługi), a potem sprawdza zgodność
    (`--sprawdz`, 0 różnic). Dotyczy serwera, na którym działa usługa."""
    if serwer != u.serwer:
        raise BladAkcji("cel-niedozwolony", f"Politykę serwera {serwer} wdraża usługa działająca na tym serwerze.")
    skrypt = str(u.danaco_config.korzen / WDROZENIE)
    try:
        kod, wyjscie = uruchom_poza_sandbox(k, ["/bin/bash", skrypt, "--server", serwer], LIMIT_WDROZENIA_S)
    except BladZrodla as blad:
        raise BladAkcji("blad-wykonania", f"Nie udało się wdrożyć polityki: {blad}") from blad
    if kod != 0:
        powod = " ".join(w.strip() for w in wyjscie.splitlines() if w.strip())[-500:]
        raise BladAkcji("blad-wykonania", f"Wdrożenie polityki nie powiodło się, poprzednia polityka zostaje (skrypt sprawdza zmianę przed zapisem). Powód: {powod}")
    try:
        kod, wyjscie = uruchom_poza_sandbox(k, ["/bin/bash", skrypt, "--server", serwer, "--check"], LIMIT_WDROZENIA_PROBNEGO_S)
    except BladZrodla as blad:
        raise BladAkcji("blad-wykonania", f"Polityka wdrożona, ale nie udało się jej sprawdzić: {blad}") from blad
    if kod != 0:
        raise BladAkcji("blad-wykonania", "Polityka została wdrożona, ale kontrola zgodności z repozytorium wykazała różnice. Sprawdź ją w historii zmian i wdróż ponownie.")
    return {"komunikat": f"Wdrożono politykę serwera {serwer} do /etc/claude-code; kontrola zgodności bez różnic. Działa w sesjach uruchomionych od teraz.", "szczegoly": {"serwer": serwer}}


def sciezka_skryptu(u: Ustawienia) -> Path:
    return u.danaco_config.korzen / WDROZENIE
