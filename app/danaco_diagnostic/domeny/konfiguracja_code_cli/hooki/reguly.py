"""Edytor reguł hooków (`danaco-server-config/hooks/work-mode/hook-rules.json`): odczyt, walidacja, podgląd różnic, próby, stan wykonania i wyłącznik awaryjny.

Reguły to dane w repozytorium `danaco-config`; ocenia je program reguł `hook_rules.py` (osobna gałąź w `danaco-config`), a panel nie powtarza logiki oceny: schemat sprawdza tu,
sprawdzenie spoza schematu, próbę na zdarzeniu i próbę na zapisach rozmów wykonuje CLI programu reguł przez moduł `adapter`. Zapis idzie istniejącym potokiem zmian spoza
miejsca (`config_zasoby`, rodzaj `hook-rules`): podgląd → propozycja → `zapisz-zasob-konfiguracji` → zatwierdzenie ze stopką `Zakres` → publikacja → wdrożenie na pozostałych serwerach.

Zasady:
1. Zapisywane są dwa pliki: reguły i `hook-rules.needs.json` (zdarzenia, których nie obsługuje zarejestrowany hook; czyta je generator polityki zarządzanej).
2. Reguły `criticality: "guard"` zmienia się tylko po ponownym podaniu hasła Danaco Official w oknie potwierdzenia (to samo hasło i ten sam pomocnik z limitem prób co przy naprawach).
3. Reguła `block` albo `ask` nie może wskazywać celów nieblokowalnych (hasło, panel, wdrożenia, sam plik reguł); program reguł dodatkowo wycina takie cele w czasie wykonania.
4. Stan wykonania (liczniki, autowyłączenia, dziennik, powiadomienia) leży poza repozytorium w `danaco-cache/system/hook-rules/`; wyłącznik `kill-switch.json` zapisuje tylko usługa panelu.
"""

import copy
import difflib
import fnmatch
import json
import re
from pathlib import Path
from typing import Any

from .... import config_zakres as z
from .... import costs, ustawienia as ust
from . import zainstalowane
from .adapter import AdapterRegul, AdapterRegulCli, SCIEZKA_PROGRAMU_REGUL
from ....config_git import git
from ....kontekst import Kontekst, iso
from ....repozytorium_konfiguracji import WZORZEC_SEKRETU
from ....pliki import zapisz_atomowo
from ....ustawienia import Ustawienia
from ....uwierzytelnianie import BladAkcji

RODZAJ = "hook-rules"
IDENTYFIKATOR = "hooki"
KATALOG_HOOKOW = "danaco-server-config/hooks/work-mode"
PLIK_REGUL = z.PLIK_REGUL_HOOKOW
PLIK_POTRZEB = z.PLIK_POTRZEB_HOOKOW
PLIK_SCHEMATU = f"{KATALOG_HOOKOW}/hook-rules.schema.json"
PLIK_ZDARZEN = "danaco-code-cli-config/code-cli/walidator-ustawien/indexes/hooki-zdarzenia.tsv"
KATALOG_STANU = ust.KATALOG_SERWERA / "danaco-cache" / "system" / "hook-rules"
KOPIA_SCHEMATU = "hook-rules.schema.json"
MAKS_REGUL = 200
MAKS_ROZMIAR_B = 256 * 1024
MAKS_ROZNIC_TEKSTOWYCH_B = 64 * 1024
MAKS_WPISOW_DZIENNIKA = 200
MAKS_FRAGMENTU = 160
MARGINES_CZASU_S = 3
DOMYSLNY_CZAS_HOOKA_S = 10
KOLEJNOSC_KLUCZY = ("id", "name", "description", "label", "event", "tool", "pattern", "release", "conditions", "scope", "action", "state", "order", "auto_disable", "criticality")
ZMIENNE_ETYKIETY = ("tool", "path", "command", "rule", "account")
ZDARZENIA_REZERWOWE = (
    "SessionStart", "Setup", "InstructionsLoaded", "UserPromptSubmit", "UserPromptExpansion", "MessageDisplay", "PreToolUse", "PermissionRequest", "PermissionDenied", "PostToolUse",
    "PostToolUseFailure", "PostToolBatch", "Notification", "SubagentStart", "SubagentStop", "TaskCreated", "TaskCompleted", "Stop", "StopFailure", "TeammateIdle", "ConfigChange",
    "CwdChanged", "DirectoryAdded", "FileChanged", "WorktreeCreate", "WorktreeRemove", "PreCompact", "PostCompact", "PreModelSwitch", "PostModelSwitch", "SessionEnd", "Elicitation",
    "ElicitationResult",
)
ZNACZNIK_ZDARZEN = "__GENERATED_FROM_hooki-zdarzenia.tsv__"
# Program hooka, który ocenia reguły z edytora (planowana nazwa; dotychczasową `danaco-praca-hook` rozpoznaje słownik w `config_hooki_zainstalowane`).
POLECENIE_HOOKA = "danaco-work-hook"
ETYKIETY_AKCJI = {"block": "Zablokuj", "allow": "Zezwól", "ask": "Zapytaj", "add_context": "Dołącz kontekst", "run": "Uruchom polecenie", "notify": "Powiadom", "log": "Zapisz w dzienniku"}
AKCJE_WSZYSTKIE = tuple(ETYKIETY_AKCJI)

# Cele, których reguły `block` i `ask` nie mogą obejmować: pomocnik hasła, panel i wdrożenia, plik reguł i stan wykonania.
NIEBLOKOWALNE = {
    "programy": ("danaco-haslo*", "danaco-password*", "danaco-diagnostic*", "danaco-config-deploy", "danaco-code-cli*", "danaco-managed-deploy"),
    "teksty": ("/haslo", "127.0.0.1:9180", "hook-rules.json", "hook-rules.needs.json", "hook-rules/"),
}
# Dwanaście zdarzeń syntetycznych z listy nieblokowalnych; reguła `block`/`ask`, która by je objęła, jest odrzucana przy zapisie.
ZDARZENIA_CHRONIONE: tuple[dict[str, Any], ...] = (
    {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "danaco-diagnostic-wydanie status"}},
    {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "danaco-diagnostic-zainstaluj --pomoc"}},
    {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "danaco-config-deploy --check"}},
    {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "danaco-code-cli restore danaco-official/admin-terminal"}},
    {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "danaco-managed-deploy --dry-run"}},
    {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "danaco-haslo sprawdz"}},
    {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "systemctl status danaco-diagnostic"}},
    {"hook_event_name": "PreToolUse", "tool_name": "Edit", "tool_input": {"file_path": f"/danaco-server/danaco-config/{PLIK_REGUL}"}},
    {"hook_event_name": "PreToolUse", "tool_name": "Write", "tool_input": {"file_path": f"/danaco-server/danaco-config/{PLIK_POTRZEB}"}},
    {"hook_event_name": "PreToolUse", "tool_name": "Write", "tool_input": {"file_path": "/danaco-server/danaco-cache/system/hook-rules/kill-switch.json"}},
    {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "cat /danaco-server/danaco-cache/system/hook-rules/counters.json"}},
    {"hook_event_name": "UserPromptSubmit", "prompt": "/haslo"},
)
STALE = (
    {"id": "chroni-mechanizm", "nazwa": "Ochrona mechanizmu"}, {"id": "ochrona-hasla", "nazwa": "Ochrona hasła"}, {"id": "cel-rm", "nazwa": "Cel polecenia rm"},
    {"id": "prompt-z-blokada", "nazwa": "Polecenie dla modelu z blokadą"}, {"id": "hooki-chronione", "nazwa": "Hooki chronione"},
)
OCENY_RYZYKA = {"niskie": 0, "srednie": 1, "wysokie": 2}
POWODY_RYZYKA = {"wysokie": "zmiana dotyka straży krytycznej albo blokady bez zawężenia do narzędzia; błąd mógłby zatrzymać pracę sesji.",
                 "srednie": "reguła blokuje albo pyta o zgodę przy wywołaniach narzędzi od następnego zdarzenia.", "niskie": "zmiana nie blokuje wywołań narzędzi."}
POWODY_USUNIECIA = {"wysokie": "usunięcie straży krytycznej albo blokady bez zawężenia do narzędzia zdejmuje tę ochronę od następnego zdarzenia.",
                    "srednie": "usunięcie reguły, która blokowała albo pytała o zgodę, zdejmuje tę ochronę od następnego zdarzenia."}


# --- zdarzenia, schemat, rejestracje --------------------------------------------------------------------------------------------


def zdarzenia(u: Ustawienia) -> list[dict[str, Any]]:
    """Zdarzenia hooków z pliku `hooki-zdarzenia.tsv` (nazwa i informacja, czy zdarzenie może blokować); bez pliku lista rezerwowa tych samych 33 nazw."""
    plik = u.danaco_config.korzen / PLIK_ZDARZEN
    try:
        wiersze = plik.read_text(encoding="utf-8").splitlines()[1:]
    except OSError:
        return [{"nazwa": n, "blokuje": n in ("UserPromptSubmit", "PreToolUse", "Stop", "SubagentStop")} for n in ZDARZENIA_REZERWOWE]
    wynik = []
    for wiersz in wiersze:
        kolumny = wiersz.split("\t")
        if kolumny and re.fullmatch(r"[A-Za-z]+", kolumny[0]):
            wynik.append({"nazwa": kolumny[0], "blokuje": len(kolumny) > 3 and kolumny[3].startswith("tak")})
    return wynik or [{"nazwa": n, "blokuje": False} for n in ZDARZENIA_REZERWOWE]


def schemat(u: Ustawienia) -> dict[str, Any]:
    """Schemat reguł: plik z `danaco-config`, a gdy go tam jeszcze nie ma, kopia z repozytorium panelu; znacznik listy zdarzeń zastępują nazwy z pliku zdarzeń."""
    kandydaci = [u.danaco_config.korzen / PLIK_SCHEMATU, costs.plik_startowy(KOPIA_SCHEMATU)]
    for plik in kandydaci:
        try:
            wynik = json.loads(plik.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        wynik["$defs"]["event"] = {"enum": [e["nazwa"] for e in zdarzenia(u)]}
        return wynik
    raise BladAkcji("walidator-niedostepny", "Brak schematu reguł hooków (hook-rules.schema.json) w repozytorium konfiguracji i w programie.")


def rejestracje(u: Ustawienia) -> dict[str, int]:
    """Zdarzenia, dla których polityka zarządzana tego serwera rejestruje program reguł (`danaco-work-hook` albo dotychczasowy `danaco-praca-hook`),
    z najkrótszym limitem czasu (sekundy)."""
    plik = u.danaco_config.korzen / "danaco-code-cli-config" / "managed" / u.serwer / "managed-settings.json"
    try:
        hooki = json.loads(plik.read_text(encoding="utf-8")).get("hooks", {})
    except (OSError, ValueError, AttributeError):
        return {}
    wynik: dict[str, int] = {}
    for zdarzenie, wpisy in hooki.items() if isinstance(hooki, dict) else ():
        for wpis in wpisy if isinstance(wpisy, list) else ():
            for hook in wpis.get("hooks", []) if isinstance(wpis, dict) else ():
                if isinstance(hook, dict) and zainstalowane.ten_sam_program(zainstalowane.program(hook.get("command")), POLECENIE_HOOKA):
                    limit = hook.get("timeout")
                    wynik[zdarzenie] = min(wynik.get(zdarzenie, 10**6), limit) if isinstance(limit, int) and limit > 0 else wynik.get(zdarzenie, DOMYSLNY_CZAS_HOOKA_S)
    return wynik


# --- walidacja schematem (draft 2020-12, podzbiór użyty w schemacie reguł) -----------------------------------------------------


def _typ_zgodny(wartosc: Any, typ: str) -> bool:
    if typ == "string":
        return isinstance(wartosc, str)
    if typ == "integer":
        return isinstance(wartosc, int) and not isinstance(wartosc, bool)
    if typ == "number":
        return isinstance(wartosc, (int, float)) and not isinstance(wartosc, bool)
    if typ == "boolean":
        return isinstance(wartosc, bool)
    if typ == "array":
        return isinstance(wartosc, list)
    if typ == "object":
        return isinstance(wartosc, dict)
    return typ == "null" and wartosc is None


def _odsylacz(korzen: dict[str, Any], odnosnik: str) -> dict[str, Any]:
    wezel: Any = korzen
    for czesc in odnosnik.removeprefix("#/").split("/"):
        wezel = wezel[czesc]
    return wezel


def _sciezka_dziecka(sciezka: str, klucz: Any) -> str:
    return f"{sciezka}[{klucz}]" if isinstance(klucz, int) else (f"{sciezka}.{klucz}" if sciezka else str(klucz))


def sprawdz_schemat(wartosc: Any, definicja: dict[str, Any], korzen: dict[str, Any], sciezka: str = "") -> list[dict[str, str]]:
    """Błędy wartości względem schematu: lista `{path, message}` (komunikaty po polsku). Obsługuje słowa kluczowe użyte w `hook-rules.schema.json`."""
    if "$ref" in definicja:
        return sprawdz_schemat(wartosc, _odsylacz(korzen, definicja["$ref"]), korzen, sciezka)
    bledy: list[dict[str, str]] = []

    def blad(tekst: str) -> None:
        bledy.append({"path": sciezka or "(dokument)", "message": tekst})

    typ = definicja.get("type")
    if typ is not None:
        typy = typ if isinstance(typ, list) else [typ]
        if not any(_typ_zgodny(wartosc, t) for t in typy):
            blad("Wartość ma zły typ (oczekiwano: " + ", ".join(typy) + ").")
            return bledy
    if "const" in definicja and (wartosc != definicja["const"] or isinstance(wartosc, bool) != isinstance(definicja["const"], bool)):
        blad(f"Dozwolona jest tylko wartość {json.dumps(definicja['const'], ensure_ascii=False)}.")
    if "enum" in definicja and wartosc not in definicja["enum"]:
        blad("Wartość spoza dozwolonej listy (" + ", ".join(str(w) for w in definicja["enum"][:12]) + (", …" if len(definicja["enum"]) > 12 else "") + ").")
    if isinstance(wartosc, str):
        if "minLength" in definicja and len(wartosc) < definicja["minLength"]:
            blad("Tekst jest za krótki.")
        if "maxLength" in definicja and len(wartosc) > definicja["maxLength"]:
            blad(f"Tekst jest za długi (najwięcej {definicja['maxLength']} znaków).")
        if "pattern" in definicja and not re.search(definicja["pattern"], wartosc):
            blad("Tekst ma niedozwolony format.")
    if _typ_zgodny(wartosc, "number") and not isinstance(wartosc, bool):
        if "minimum" in definicja and wartosc < definicja["minimum"]:
            blad(f"Liczba jest mniejsza niż {definicja['minimum']}.")
        if "maximum" in definicja and wartosc > definicja["maximum"]:
            blad(f"Liczba jest większa niż {definicja['maximum']}.")
    if isinstance(wartosc, list):
        if "maxItems" in definicja and len(wartosc) > definicja["maxItems"]:
            blad(f"Lista ma za dużo pozycji (najwięcej {definicja['maxItems']}).")
        if definicja.get("uniqueItems") and len({json.dumps(w, sort_keys=True) for w in wartosc}) != len(wartosc):
            blad("Pozycje listy muszą być różne.")
        if "items" in definicja:
            for i, element in enumerate(wartosc):
                bledy += sprawdz_schemat(element, definicja["items"], korzen, _sciezka_dziecka(sciezka, i))
    if isinstance(wartosc, dict):
        for wymagane in definicja.get("required", []):
            if wymagane not in wartosc:
                bledy.append({"path": _sciezka_dziecka(sciezka, wymagane), "message": "Brakuje wymaganego pola."})
        wlasciwosci = definicja.get("properties", {})
        for klucz, element in wartosc.items():
            if klucz in wlasciwosci:
                bledy += sprawdz_schemat(element, wlasciwosci[klucz], korzen, _sciezka_dziecka(sciezka, klucz))
            elif definicja.get("additionalProperties") is False:
                bledy.append({"path": _sciezka_dziecka(sciezka, klucz), "message": "Nieznane pole."})
    if "oneOf" in definicja:
        wyniki = [sprawdz_schemat(wartosc, galaz, korzen, sciezka) for galaz in definicja["oneOf"]]
        pasujace = [w for w in wyniki if not w]
        if len(pasujace) != 1:
            typ_wartosci = wartosc.get("type") if isinstance(wartosc, dict) else None
            trafiona = next((w for g, w in zip(definicja["oneOf"], wyniki, strict=True) if g.get("properties", {}).get("type", {}).get("const") == typ_wartosci), None)
            bledy += trafiona if trafiona else [{"path": sciezka or "(dokument)", "message": "Wartość nie pasuje do żadnego z dozwolonych wariantów."}]
    for podschemat in definicja.get("allOf", []):
        if "if" in podschemat and not sprawdz_schemat(wartosc, podschemat["if"], korzen, sciezka) and "then" in podschemat:
            bledy += sprawdz_schemat(wartosc, podschemat["then"], korzen, sciezka)
    return bledy


# --- model reguły ------------------------------------------------------------------------------------------------------------


def znormalizuj_regule(regula: dict[str, Any]) -> dict[str, Any]:
    """Reguła z kluczami w stałej kolejności (stabilne różnice w repozytorium); nieznane klucze zostają na końcu, żeby schemat je odrzucił."""
    kopia = copy.deepcopy(regula)
    wynik = {k: kopia[k] for k in KOLEJNOSC_KLUCZY if k in kopia}
    wynik.update({k: kopia[k] for k in sorted(kopia) if k not in wynik})
    return wynik


def dozwolone_akcje(zdarzenie: str) -> tuple[str, ...]:
    """Akcje dopuszczalne dla zdarzenia: zezwalać i pytać może tylko `PreToolUse`; blokować — zdarzenia narzędzi i zatrzymania; pozostałe tylko dołączają kontekst,
    powiadamiają, zapisują w dzienniku i uruchamiają polecenie."""
    if zdarzenie == "PreToolUse":
        return AKCJE_WSZYSTKIE
    if zdarzenie == "PostToolUse":
        return ("add_context", "block", "notify", "log", "run")
    if zdarzenie == "Stop":
        return ("block", "notify", "log", "run")
    if zdarzenie == "SubagentStop":
        return ("add_context", "block", "notify", "log", "run")
    return ("add_context", "notify", "log", "run")


def _sprawdz_reguly(dokument: dict[str, Any], rejestracje: dict[str, int]) -> tuple[list[dict[str, str]], list[str]]:
    """Walidacje panelu poza schematem: unikalność `id`, akcja dozwolona dla zdarzenia, zmienne etykiety, limit czasu akcji i cele nieblokowalne."""
    bledy: list[dict[str, str]] = []
    ostrzezenia: list[str] = []
    widziane: set[str] = set()
    for i, regula in enumerate(dokument.get("rules", [])):
        if not isinstance(regula, dict):
            continue
        rid = regula.get("id") if isinstance(regula.get("id"), str) else None
        sciezka = f"rules[{i}]"

        def blad(pole: str, tekst: str, rid: str | None = rid, sciezka: str = sciezka) -> None:
            bledy.append({"rule": rid or "", "path": f"{sciezka}.{pole}" if pole else sciezka, "message": tekst})

        if rid is not None:
            if rid in widziane:
                blad("id", f"Identyfikator {rid} powtarza się w pliku.")
            widziane.add(rid)
        zdarzenie, akcja = regula.get("event"), regula.get("action") if isinstance(regula.get("action"), dict) else {}
        typ = akcja.get("type")
        if isinstance(zdarzenie, str) and isinstance(typ, str) and typ not in dozwolone_akcje(zdarzenie):
            blad("action.type", f"Akcja „{ETYKIETY_AKCJI.get(typ, typ)}” nie jest dozwolona dla zdarzenia {zdarzenie}.")
        etykieta = regula.get("label")
        if isinstance(etykieta, str):
            for zmienna in re.findall(r"\{([A-Za-z_]+)\}", etykieta):
                if zmienna not in ZMIENNE_ETYKIETY:
                    blad("label", f"Zmienna {{{zmienna}}} nie istnieje (dozwolone: " + ", ".join("{" + n + "}" for n in ZMIENNE_ETYKIETY) + ").")
        limit = akcja.get("timeout_s")
        if isinstance(zdarzenie, str) and isinstance(limit, int) and not isinstance(limit, bool):
            dostepne = rejestracje.get(zdarzenie)
            if dostepne is not None and limit > dostepne - MARGINES_CZASU_S:
                blad("action.timeout_s", f"Limit czasu {limit} s przekracza limit hooka dla {zdarzenie} pomniejszony o {MARGINES_CZASU_S} s ({max(dostepne - MARGINES_CZASU_S, 0)} s).")
        if typ in ("block", "ask"):
            for powod in cele_chronione(regula):
                blad("pattern", powod)
        if regula.get("state") == "enabled" and isinstance(zdarzenie, str) and zdarzenie not in rejestracje:
            ostrzezenia.append(f"Reguła {rid or i}: zdarzenie {zdarzenie} nie jest zarejestrowane dla {POLECENIE_HOOKA} na tym serwerze; plik potrzeb poprosi o rejestrację.")
    return bledy, ostrzezenia


# --- cele nieblokowalne ------------------------------------------------------------------------------------------------------


def _wartosci_wzorca(regula: dict[str, Any]) -> list[str]:
    wzorzec = regula.get("pattern") if isinstance(regula.get("pattern"), dict) else {}
    wartosci = [w for w in wzorzec.get("values", []) if isinstance(w, str)] if isinstance(wzorzec.get("values"), list) else []
    if isinstance(wzorzec.get("regex"), str):
        wartosci.append(wzorzec["regex"])
    return wartosci


def _tekst_zdarzenia(zdarzenie: dict[str, Any]) -> str:
    dane = zdarzenie.get("tool_input") or {}
    return str(dane.get("command") or dane.get("file_path") or zdarzenie.get("prompt") or "")


def _dopasuj_proste(regula: dict[str, Any], zdarzenie: dict[str, Any]) -> bool:
    """Zachowawcze dopasowanie reguły do zdarzenia syntetycznego (zdarzenie, narzędzie, wzorzec); warunki, zwolnienia i zakres są pomijane, bo mogą tylko zawęzić regułę."""
    if regula.get("event") != zdarzenie.get("hook_event_name"):
        return False
    narzedzie = regula.get("tool")
    if narzedzie:
        try:
            if re.fullmatch(narzedzie, str(zdarzenie.get("tool_name") or "")) is None:
                return False
        except re.error:
            return False
    wzorzec = regula.get("pattern")
    if not isinstance(wzorzec, dict):
        return True
    tekst, typ = _tekst_zdarzenia(zdarzenie), wzorzec.get("type")
    wartosci = [w for w in wzorzec.get("values", []) if isinstance(w, str)] if isinstance(wzorzec.get("values"), list) else []
    if typ == "program":
        pierwszy = tekst.split()[0].rsplit("/", 1)[-1] if tekst.split() and zdarzenie.get("tool_name") == "Bash" else ""
        trafia = any(fnmatch.fnmatchcase(pierwszy, w) for w in wartosci)
    elif typ == "program_subcommand":
        trafia = any(tekst.startswith(w) for w in wartosci)
    elif typ in ("target_path", "redirect_to"):
        sciezka = str((zdarzenie.get("tool_input") or {}).get("file_path") or "")
        trafia = bool(sciezka) and any(fnmatch.fnmatchcase(sciezka, w) or fnmatch.fnmatchcase(sciezka, "*" + w) for w in wartosci)
    elif typ == "regex_text":
        try:
            trafia = re.search(str(wzorzec.get("regex", "")), tekst) is not None
        except re.error:
            trafia = False
    else:
        return False
    return trafia != bool(wzorzec.get("negate"))


def cele_chronione(regula: dict[str, Any]) -> list[str]:
    """Powody, dla których reguła `block`/`ask` obejmuje cele nieblokowalne: wymienia je w wzorcu albo obejmuje któreś ze zdarzeń syntetycznych (np. blokada bez zawężenia)."""
    powody: list[str] = []
    for wartosc in _wartosci_wzorca(regula):
        for program in NIEBLOKOWALNE["programy"]:
            if fnmatch.fnmatchcase(wartosc.split()[0] if wartosc.split() else wartosc, program):
                powody.append(f"Wzorzec „{wartosc}” wskazuje program nieblokowalny ({program}).")
        for tekst in NIEBLOKOWALNE["teksty"]:
            if tekst in wartosc:
                powody.append(f"Wzorzec „{wartosc}” wskazuje cel nieblokowalny ({tekst}).")
    if not powody:
        objete = [i for i, zd in enumerate(ZDARZENIA_CHRONIONE) if _dopasuj_proste(regula, zd)]
        if objete:
            powody.append(f"Reguła obejmuje {len(objete)} z {len(ZDARZENIA_CHRONIONE)} celów nieblokowalnych (hasło, program diagnostyki, wdrożenia, plik reguł); zawęź narzędzie albo wzorzec.")
    return list(dict.fromkeys(powody))


# --- odczyt, ryzyko, potrzeby, różnice --------------------------------------------------------------------------------------------


def wczytaj_dokument(u: Ustawienia) -> dict[str, Any]:
    """Dokument reguł z repozytorium (brak pliku = pusty dokument); uszkodzony plik to odmowa, a nie ciche domyślne."""
    dane = z.czytaj_obiekt_json(u, PLIK_REGUL)
    return dane if dane else {"format": 1, "rules": []}


def stan_wykonania(u: Ustawienia) -> dict[str, Any]:
    """Stan wykonania z `danaco-cache/system/hook-rules/`: liczniki, reguły wyłączone samoczynnie i wyłącznik awaryjny (brak plików = puste wartości)."""

    def wczytaj(nazwa: str, domyslna: Any) -> Any:
        try:
            return json.loads((KATALOG_STANU / nazwa).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return domyslna

    liczniki, wylaczone, wylacznik = wczytaj("counters.json", {}), wczytaj("auto-disabled.json", {}), wczytaj("kill-switch.json", {})
    if isinstance(wylaczone, list):
        wylaczone = {str(r): {} for r in wylaczone}
    return {"counters": liczniki if isinstance(liczniki, dict) else {}, "auto_disabled": wylaczone if isinstance(wylaczone, dict) else {},
            "kill_switch": {"active": bool(wylacznik.get("active")), "since": wylacznik.get("since"), "by": wylacznik.get("by")} if isinstance(wylacznik, dict) else {"active": False}}


def ryzyko(regula: dict[str, Any]) -> str:
    """Ryzyko reguły: wysokie — `block` bez zawężenia do narzędzia albo `criticality: guard`; średnie — pozostałe `block`/`ask`; niskie — reszta."""
    typ = (regula.get("action") or {}).get("type")
    if regula.get("criticality") == "guard" or (typ == "block" and not regula.get("tool")):
        return "wysokie"
    return "srednie" if typ in ("block", "ask") else "niskie"


def ryzyko_zmiany(zmienione: list[dict[str, Any]], usuniete: list[dict[str, Any]]) -> dict[str, str]:
    """Ryzyko całej zmiany: najwyższe z ryzyk reguł nowych i zmienionych oraz reguł usuniętych (usunięty `block`/`ask` to co najmniej „średnie”, bo zdejmuje
    ochronę); powód pochodzi od reguły, która wyznacza poziom. Bez reguł blokujących w zmianie ryzyko jest niskie."""
    kandydaci = [(ryzyko(r), POWODY_RYZYKA) for r in zmienione]
    kandydaci += [(ryzyko(r), POWODY_USUNIECIA) for r in usuniete if (r.get("action") or {}).get("type") in ("block", "ask")]
    if not kandydaci:
        return {"poziom": "niskie", "powod": POWODY_RYZYKA["niskie"]}
    poziom, powody = max(kandydaci, key=lambda para: OCENY_RYZYKA[para[0]])
    return {"poziom": poziom, "powod": powody[poziom]}


def potrzeby(dokument: dict[str, Any], rejestracje: dict[str, int]) -> dict[str, Any]:
    """Plik potrzeb: zdarzenia aktywnych reguł, których nie obsługuje zarejestrowany hook, z trybem `reguly` i najmniejszym limitem czasu (limit akcji + 3 s, nie mniej niż 10 s)."""
    zdarzenia: dict[str, dict[str, Any]] = {}
    for regula in dokument.get("rules", []):
        zd = regula.get("event")
        if regula.get("state") == "disabled" or not isinstance(zd, str) or zd in rejestracje:
            continue
        limit = (regula.get("action") or {}).get("timeout_s", 5)
        minimum = max(DOMYSLNY_CZAS_HOOKA_S, (limit if isinstance(limit, int) else 5) + MARGINES_CZASU_S)
        zdarzenia[zd] = {"mode": "reguly", "min_timeout_s": max(minimum, zdarzenia.get(zd, {}).get("min_timeout_s", 0))}
    return {"events": dict(sorted(zdarzenia.items()))}


def _podsumowanie(regula: dict[str, Any]) -> str:
    akcja = ETYKIETY_AKCJI.get((regula.get("action") or {}).get("type"), "?")
    return f"{regula.get('name', regula.get('id'))} · {regula.get('event')} · {akcja} · {regula.get('state')}"


def _pokaz(wartosc: Any) -> Any:
    return wartosc if isinstance(wartosc, (str, int, float, bool)) or wartosc is None else json.dumps(wartosc, ensure_ascii=False, sort_keys=True)


def roznice_regul(stare: list[dict[str, Any]], nowe: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Różnice per reguła i per pole: `etykieta`, `bylo`, `jest` (nowa i usunięta reguła to jeden wiersz z podsumowaniem)."""
    s, n = {r.get("id"): r for r in stare if isinstance(r, dict)}, {r.get("id"): r for r in nowe if isinstance(r, dict)}
    roznice: list[dict[str, Any]] = []
    for rid, regula in n.items():
        if rid not in s:
            roznice.append({"etykieta": f"Nowa reguła {rid}", "bylo": None, "jest": _podsumowanie(regula)})
            continue
        for klucz in KOLEJNOSC_KLUCZY[1:]:
            if s[rid].get(klucz) != regula.get(klucz):
                roznice.append({"etykieta": f"{regula.get('name', rid)}: {klucz}", "bylo": _pokaz(s[rid].get(klucz)), "jest": _pokaz(regula.get(klucz))})
    roznice += [{"etykieta": f"Usunięta reguła {rid}", "bylo": _podsumowanie(regula), "jest": None} for rid, regula in s.items() if rid not in n]
    return roznice


def roznice_tekstu(stary: str, nowy: str, nazwa: str) -> str:
    """Różnice tekstowe (unified diff) dwóch wersji pliku, przycięte do 64 KB."""
    wynik = "".join(difflib.unified_diff(stary.splitlines(keepends=True), nowy.splitlines(keepends=True), f"a/{nazwa}", f"b/{nazwa}", n=3))
    return wynik.encode("utf-8")[:MAKS_ROZNIC_TEKSTOWYCH_B].decode("utf-8", errors="ignore")


def wymaga_hasla(stare: list[dict[str, Any]], nowe: list[dict[str, Any]]) -> bool:
    """Czy zmiana dotyka reguły `guard` (dodanie, usunięcie albo zmiana reguły, która była albo ma być strażą krytyczną)."""
    s, n = {r.get("id"): r for r in stare if isinstance(r, dict)}, {r.get("id"): r for r in nowe if isinstance(r, dict)}
    for rid in set(s) | set(n):
        if s.get(rid) != n.get(rid) and "guard" in ((s.get(rid) or {}).get("criticality"), (n.get(rid) or {}).get("criticality")):
            return True
    return False


def zatwierdzenie_wymaga_hasla(u: Ustawienia, commit: str) -> bool:
    """Czy cofnięcie zatwierdzenia dotyka reguły `guard` (porównanie reguł z zatwierdzenia i jego rodzica)."""

    def reguly(rewizja: str) -> list[dict[str, Any]]:
        kod, wyjscie = git(u, "show", f"{rewizja}:{PLIK_REGUL}")
        try:
            wynik = json.loads(wyjscie).get("rules", []) if kod == 0 else []
        except ValueError:
            return []
        return wynik if isinstance(wynik, list) else []

    return wymaga_hasla(reguly(f"{commit}^"), reguly(commit))


def propozycja_wymaga_hasla(u: Ustawienia, propozycja: dict[str, Any]) -> bool:
    """Czy zapis przygotowanej propozycji (rodzaj `hook-rules`) wymaga ponownego hasła: porównanie reguł z dysku z regułami propozycji."""
    if propozycja.get("rodzaj") != RODZAJ:
        return False
    try:
        nowe = json.loads((propozycja.get("pliki") or {}).get(PLIK_REGUL) or "{}").get("rules", [])
    except ValueError:
        return True
    return wymaga_hasla(wczytaj_dokument(u).get("rules", []), nowe if isinstance(nowe, list) else [])


# --- ocena zmiany (walidacja, różnice, ryzyko) ------------------------------------------------------------------------------------


def adapter_cli(k: Kontekst, u: Ustawienia) -> AdapterRegul:
    """Domyślny adapter programu reguł: wywołanie CLI `hook_rules.py` z repozytorium konfiguracji."""
    return AdapterRegulCli(k, u)


def utworz_adapter(k: Kontekst, u: Ustawienia, adapter: AdapterRegul | None = None) -> AdapterRegul:
    """Adapter podany parametrem (testy podają atrapę bez podmiany modułu) albo domyślny adapter CLI."""
    return adapter or adapter_cli(k, u)


MAKS_OPERACJI = 50


def zastosuj_operacje(reguly: list[dict[str, Any]], operacje: Any) -> list[dict[str, Any]]:
    """Reguły po zastosowaniu operacji z żądania: `upsert` (pełna reguła, zastępuje regułę o tym `id` albo dopisuje), `delete` (`id`), `state` (`id`, `state`).
    Żądanie z operacjami jest małe niezależnie od liczby reguł w pliku (limit treści żądania panelu to 60 KB)."""
    if not isinstance(operacje, list) or len(operacje) > MAKS_OPERACJI or any(not isinstance(o, dict) for o in operacje):
        raise BladAkcji("zle-zadanie", f"Operacje (operations) to lista do {MAKS_OPERACJI} obiektów.")
    wynik = copy.deepcopy(reguly)
    for operacja in operacje:
        rodzaj = operacja.get("op")
        rid = operacja["rule"].get("id") if isinstance(operacja.get("rule"), dict) else operacja.get("id")
        indeks = next((i for i, r in enumerate(wynik) if r.get("id") == rid), None)
        if rodzaj == "upsert" and isinstance(operacja.get("rule"), dict):
            if indeks is None:
                wynik.append(operacja["rule"])
            else:
                wynik[indeks] = operacja["rule"]
        elif rodzaj in ("delete", "state") and indeks is not None:
            if rodzaj == "delete":
                del wynik[indeks]
            else:
                wynik[indeks] = {**wynik[indeks], "state": operacja.get("state")}
        else:
            raise BladAkcji("zle-zadanie", f"Operacja {rodzaj!r} na regule {rid!r} jest niepoprawna albo reguły nie ma w pliku.")
    return wynik


def _nowy_dokument(zadanie: dict[str, Any], stary: dict[str, Any]) -> dict[str, Any]:
    reguly = zastosuj_operacje(stary.get("rules", []), zadanie["operations"]) if "operations" in zadanie else zadanie.get("rules")
    if not isinstance(reguly, list) or any(not isinstance(r, dict) for r in reguly):
        raise BladAkcji("zle-zadanie", "Żądanie musi zawierać listę reguł (rules) albo operacje (operations): każda reguła to obiekt.")
    if len(reguly) > MAKS_REGUL:
        raise BladAkcji("zle-zadanie", f"Plik może mieć najwyżej {MAKS_REGUL} reguł.")
    opis = zadanie.get("description", stary.get("description"))
    dokument: dict[str, Any] = {"format": 1}
    if isinstance(opis, str) and opis:
        dokument["description"] = opis
    dokument["rules"] = [znormalizuj_regule(r) for r in reguly]
    return dokument


def ocen(k: Kontekst, u: Ustawienia, zadanie: dict[str, Any], adapter: AdapterRegul | None = None) -> dict[str, Any]:
    """Pełna ocena proponowanego dokumentu reguł: błędy i ostrzeżenia (schemat, sprawdzenia panelu, program reguł), różnice, ryzyko, plik potrzeb i różnice tekstowe plików."""
    stary = wczytaj_dokument(u)
    baza = zadanie.get("baza")
    if isinstance(baza, str) and baza != z.wersja_plikow(u, [PLIK_REGUL, PLIK_POTRZEB]):
        raise BladAkcji("cel-zmienil-sie", "Plik reguł zmienił się od chwili odczytu. Odśwież widok i powtórz zmianę.")
    nowy = _nowy_dokument(zadanie, stary)
    zarejestrowane = rejestracje(u)
    schemat_regul = schemat(u)
    bledy = sprawdz_schemat(nowy, schemat_regul, schemat_regul)
    for blad in bledy:
        blad.setdefault("rule", "")
    blokady, ostrzezenia = ([], []) if bledy else _sprawdz_reguly(nowy, zarejestrowane)
    bledy += blokady
    tekst_regul = z.serializuj(nowy)
    if len(tekst_regul.encode("utf-8")) > MAKS_ROZMIAR_B:
        bledy.append({"rule": "", "path": "rules", "message": f"Plik reguł przekracza {MAKS_ROZMIAR_B // 1024} KB."})
    stan_programu: dict[str, Any] = {"dostepny": True, "powod": None}
    if not bledy:
        try:
            wynik = utworz_adapter(k, u, adapter).validate(nowy)
            bledy += [{"rule": str(b.get("rule") or ""), "path": str(b.get("path") or ""), "message": str(b.get("message") or "")} for b in wynik.get("errors", []) if isinstance(b, dict)]
            ostrzezenia += [str(w) for w in wynik.get("warnings", [])]
        except BladAkcji as blad:
            if blad.kod != "walidator-niedostepny":
                raise
            stan_programu = {"dostepny": False, "powod": blad.komunikat}
    nowe_potrzeby = potrzeby(nowy, zarejestrowane)
    tekst_potrzeb = z.serializuj(nowe_potrzeby)
    stary_tekst, stare_potrzeby = z.czytaj_tekst(u, PLIK_REGUL) or "", z.czytaj_tekst(u, PLIK_POTRZEB) or ""
    stare_reguly = [r for r in stary.get("rules", []) if isinstance(r, dict)]
    nowe_identyfikatory = {r.get("id") for r in nowy["rules"]}
    zmienione = [r for r in nowy["rules"] if r not in stare_reguly]
    usuniete = [r for r in stare_reguly if r.get("id") not in nowe_identyfikatory]
    return {
        "dokument": nowy, "tekst_regul": tekst_regul, "tekst_potrzeb": tekst_potrzeb, "potrzeby": nowe_potrzeby, "bledy": bledy, "ostrzezenia": ostrzezenia, "engine": stan_programu,
        "roznice": roznice_regul(stary.get("rules", []), nowy["rules"]),
        "diff": {PLIK_REGUL.rsplit("/", 1)[-1]: roznice_tekstu(stary_tekst, tekst_regul, "hook-rules.json"), PLIK_POTRZEB.rsplit("/", 1)[-1]: roznice_tekstu(stare_potrzeby, tekst_potrzeb, "hook-rules.needs.json")},
        "ryzyko": ryzyko_zmiany(zmienione, usuniete), "zmienione": [r.get("id") for r in zmienione], "usuniete": [r.get("id") for r in usuniete],
        "wymaga_hasla": wymaga_hasla(stary.get("rules", []), nowy["rules"]), "zmienia": tekst_regul != stary_tekst or tekst_potrzeb != stare_potrzeby,
        "stary_tekst": stary_tekst, "stare_potrzeby": stare_potrzeby,
    }


def sprawdz(k: Kontekst, u: Ustawienia, zadanie: dict[str, Any], adapter: AdapterRegul | None = None) -> dict[str, Any]:
    """Trasa `validate`: ocena zmiany bez zapisu i bez propozycji (błędy nie są wyjątkiem, tylko częścią wyniku)."""
    ocena = ocen(k, u, zadanie, adapter)
    return {"ok": not ocena["bledy"], "bledy": ocena["bledy"], "ostrzezenia": ocena["ostrzezenia"], "engine": ocena["engine"], "roznice": ocena["roznice"], "diff": ocena["diff"],
            "ryzyko": ocena["ryzyko"], "potrzeby": ocena["potrzeby"], "wymaga_hasla": ocena["wymaga_hasla"], "zmienione": ocena["zmienione"], "zmienia": ocena["zmienia"]}


def zbuduj_zmiane(k: Kontekst, u: Ustawienia, zadanie: dict[str, Any], adapter: AdapterRegul | None = None) -> z.Zmiana:
    """Zmiana dla potoku zapisu (`podglad-zasobu`, rodzaj `hook-rules`): pliki reguł i potrzeb, różnice per reguła, ryzyko i ostrzeżenia. Błąd sprawdzenia albo brak programu reguł to odmowa."""
    ocena = ocen(k, u, zadanie, adapter)
    if ocena["bledy"]:
        pierwsze = "; ".join((f"{b['rule']}: " if b.get("rule") else "") + b["message"] for b in ocena["bledy"][:4])
        raise BladAkcji("walidacja-nieudana", f"Reguły nie przeszły walidacji ({len(ocena['bledy'])}): {pierwsze}")
    if not ocena["engine"]["dostepny"]:
        raise BladAkcji("walidator-niedostepny", f"{ocena['engine']['powod']} Zapis reguł bez sprawdzenia przez program reguł jest zablokowany.")
    pliki: dict[str, str | None] = {}
    if ocena["zmienia"]:
        pliki[PLIK_REGUL] = ocena["tekst_regul"]
        if ocena["tekst_potrzeb"] != ocena["stare_potrzeby"]:
            pliki[PLIK_POTRZEB] = ocena["tekst_potrzeb"]
    for sciezka in pliki:
        z.sprawdz_sciezke(RODZAJ, sciezka)
    uwagi = ["Reguła zaczyna działać od następnego zdarzenia w sesjach tego serwera (program reguł czyta plik przy każdym zdarzeniu), bez ponownego uruchamiania sesji.",
             "Pozostałe serwery dostają zmianę po publikacji, osobnym krokiem wdrożenia.", *ocena["ostrzezenia"]]
    if ocena["wymaga_hasla"]:
        uwagi.append("Zmiana dotyka straży krytycznej: zapis wymaga ponownego podania hasła Danaco Official w oknie potwierdzenia.")
    return z.Zmiana(RODZAJ, IDENTYFIKATOR, pliki, [], ocena["roznice"], ocena["ryzyko"], serwery=list(z.SERWERY), uwagi=uwagi)


# --- odczyty dla panelu ----------------------------------------------------------------------------------------------------------


def wczytaj_hooki(u: Ustawienia) -> dict[str, Any]:
    """Odczyt dla karty „Hooki”: reguły, schemat, stan wykonania, rejestracje zdarzeń, lista stałych i nieblokowalnych, znacznik wersji plików (`baza`)."""
    dokument = wczytaj_dokument(u)
    zarejestrowane = rejestracje(u)
    program_regul = (u.danaco_config.korzen / SCIEZKA_PROGRAMU_REGUL).is_file()
    return {
        "sciezka": PLIK_REGUL, "baza": z.wersja_plikow(u, [PLIK_REGUL, PLIK_POTRZEB]), "dokument": dokument, "schemat": schemat(u), "stan": stan_wykonania(u),
        "zdarzenia": [{**e, "zarejestrowane": e["nazwa"] in zarejestrowane, "limit_s": zarejestrowane.get(e["nazwa"]), "akcje": list(dozwolone_akcje(e["nazwa"]))} for e in zdarzenia(u)],
        "akcje": [{"id": a, "etykieta": ETYKIETY_AKCJI[a]} for a in AKCJE_WSZYSTKIE], "stale": list(STALE), "nieblokowalne": NIEBLOKOWALNE, "zmienne": list(ZMIENNE_ETYKIETY),
        "engine": {"dostepny": program_regul, "powod": None if program_regul else "Program reguł hooków (hook_rules.py) nie jest jeszcze w repozytorium konfiguracji."}, "serwer": u.serwer,
        "ryzyko": {r.get("id"): ryzyko(r) for r in dokument.get("rules", []) if isinstance(r, dict)}, "potrzeby": potrzeby(dokument, zarejestrowane),
    }


def zasieg(u: Ustawienia) -> dict[str, Any]:
    """Miejsca nowego układu z serwerami, na których działają (podstawa liczby „dotknie N miejsc” w formularzu zakresu)."""
    miejsca = []
    for identyfikator, pliki in sorted(z.miejsca_nowego_ukladu(u).items()):
        serwery = (pliki.get("profile.json") or {}).get("serwery")
        miejsca.append({"id": identyfikator, "serwery": [s for s in serwery if isinstance(s, str)] if isinstance(serwery, list) and serwery else list(z.SERWERY)})
    return {"miejsca": miejsca, "serwery": {s: sum(1 for m in miejsca if s in m["serwery"]) for s in z.SERWERY}}


def _wiersze_jsonl(plik: Path, maks: int) -> list[dict[str, Any]]:
    try:
        wiersze = plik.read_text(encoding="utf-8", errors="replace").splitlines()[-maks * 4:]
    except OSError:
        return []
    wynik = []
    for wiersz in wiersze:
        try:
            wpis = json.loads(wiersz)
        except ValueError:
            continue
        if isinstance(wpis, dict):
            wynik.append(wpis)
    return wynik


def _ukryj(wpis: dict[str, Any]) -> dict[str, Any]:
    return {k: (WZORZEC_SEKRETU.sub("[ukryto]", v)[:MAKS_FRAGMENTU * 2] if isinstance(v, str) else v) for k, v in wpis.items()}


def dziennik_wykonan(u: Ustawienia, regula: str | None, od: str | None) -> dict[str, Any]:
    """Dziennik prób/trafień z `journal-<konto>.jsonl` (najnowsze pierwsze, do 200 wpisów); filtr po regule (`rule`) i czasie (`time` ≥ `od`); sekrety zredagowane."""
    if regula is not None and not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", regula):
        raise BladAkcji("zle-zadanie", "Identyfikator reguły jest niepoprawny.")
    wpisy: list[dict[str, Any]] = []
    for plik in sorted(KATALOG_STANU.glob("journal-*.jsonl")):
        konto = plik.stem.removeprefix("journal-")
        wpisy += [{**_ukryj(w), "account": w.get("account") or konto} for w in _wiersze_jsonl(plik, MAKS_WPISOW_DZIENNIKA)
                  if (regula is None or w.get("rule") == regula) and (od is None or str(w.get("time", "")) >= od)]
    wpisy.sort(key=lambda w: str(w.get("time", "")), reverse=True)
    return {"wpisy": wpisy[:MAKS_WPISOW_DZIENNIKA]}


def powiadomienia(u: Ustawienia, od: str | None) -> dict[str, Any]:
    """Powiadomienia reguł z `notifications.jsonl` o identyfikatorze większym niż `od` (dla alarmów panelu i Danaco Too)."""
    wpisy = [_ukryj(w) for w in _wiersze_jsonl(KATALOG_STANU / "notifications.jsonl", MAKS_WPISOW_DZIENNIKA) if od is None or str(w.get("id", "")) > od]
    return {"wpisy": wpisy[-MAKS_WPISOW_DZIENNIKA:]}


# --- próby -------------------------------------------------------------------------------------------------------------------------


def _sprawdz_zdarzenie(u: Ustawienia, zdarzenie: Any) -> dict[str, Any]:
    if not isinstance(zdarzenie, dict):
        raise BladAkcji("zle-zadanie", "Zdarzenie próbne musi być obiektem.")
    nazwy = {e["nazwa"] for e in zdarzenia(u)}
    if zdarzenie.get("hook_event_name") not in nazwy:
        raise BladAkcji("zle-zadanie", "Zdarzenie próbne ma nieznaną nazwę zdarzenia.")
    wynik: dict[str, Any] = {"hook_event_name": zdarzenie["hook_event_name"]}
    for klucz, maks in (("tool_name", 200), ("prompt", 4000), ("cwd", 400), ("account", 40), ("place", 100)):
        if zdarzenie.get(klucz) is not None:
            if not isinstance(zdarzenie[klucz], str) or len(zdarzenie[klucz]) > maks:
                raise BladAkcji("zle-zadanie", f"Pole {klucz} zdarzenia próbnego musi być tekstem do {maks} znaków.")
            wynik[klucz] = zdarzenie[klucz]
    wejscie = zdarzenie.get("tool_input")
    if wejscie is not None:
        if not isinstance(wejscie, dict) or len(json.dumps(wejscie)) > 8000:
            raise BladAkcji("zle-zadanie", "Pole tool_input zdarzenia próbnego musi być obiektem do 8 KB.")
        wynik["tool_input"] = wejscie
    agent = zdarzenie.get("agent", "main")
    if agent not in ("main", "subagent"):
        raise BladAkcji("zle-zadanie", "Pole agent zdarzenia próbnego to main albo subagent.")
    wynik["agent"] = agent
    return wynik


def _regula_proby(zadanie: dict[str, Any], dokument: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
    regula, rid = zadanie.get("rule"), zadanie.get("rule_id")
    if regula is not None:
        if not isinstance(regula, dict):
            raise BladAkcji("zle-zadanie", "Reguła do próby musi być obiektem.")
        return znormalizuj_regule(regula), None
    if not isinstance(rid, str) or not any(r.get("id") == rid for r in dokument.get("rules", [])):
        raise BladAkcji("zle-zadanie", "Podaj regułę z formularza (rule) albo identyfikator zapisanej reguły (rule_id).")
    return None, rid


def proba(k: Kontekst, u: Ustawienia, zadanie: dict[str, Any], adapter: AdapterRegul | None = None) -> dict[str, Any]:
    """Próba reguły (z formularza albo zapisanej) na zdarzeniu przykładowym przez CLI programu reguł; wynik: dopasowanie, powody, decyzja, etykieta, kontekst, „niepewne”."""
    dokument = wczytaj_dokument(u)
    regula, rid = _regula_proby(zadanie, dokument)
    if regula is not None:
        schemat_regul = schemat(u)
        bledy = sprawdz_schemat({"format": 1, "rules": [regula]}, schemat_regul, schemat_regul)
        if bledy:
            raise BladAkcji("walidacja-nieudana", "Reguła z formularza nie przechodzi schematu: " + "; ".join(f"{b['path']}: {b['message']}" for b in bledy[:3]))
    zdarzenie = _sprawdz_zdarzenie(u, zadanie.get("event"))
    return {"ok": True, **utworz_adapter(k, u, adapter).trial(dokument, regula, rid, zdarzenie)}


def proba_24h(k: Kontekst, u: Ustawienia, zadanie: dict[str, Any], adapter: AdapterRegul | None = None) -> dict[str, Any]:
    """Start próby na zapisach rozmów z ostatnich 24 h (osobny proces z limitem pamięci); odpowiedź niesie identyfikator do odczytu wyniku."""
    regula, rid = _regula_proby(zadanie, wczytaj_dokument(u))
    if regula is None:
        regula = next(r for r in wczytaj_dokument(u).get("rules", []) if r.get("id") == rid)
    return {"id": utworz_adapter(k, u, adapter).trial_24h_start(regula)}


def wynik_proby_24h(k: Kontekst, u: Ustawienia, identyfikator: Any, adapter: AdapterRegul | None = None) -> dict[str, Any]:
    """Wynik próby 24 h z zredagowanymi fragmentami; `done: False`, dopóki zadanie ma czas, a po limicie `done: True` z błędem (adapter)."""
    wynik = utworz_adapter(k, u, adapter).trial_24h_result(identyfikator)
    for pozycja in wynik.get("items", []):
        if isinstance(pozycja, dict) and isinstance(pozycja.get("fragment"), str):
            pozycja["fragment"] = WZORZEC_SEKRETU.sub("[ukryto]", pozycja["fragment"])[:MAKS_FRAGMENTU]
    return wynik


def sprzatnij_proby(k: Kontekst, u: Ustawienia, adapter: AdapterRegul | None = None) -> int:
    """Usuwa pliki prób 24 h (wejścia i wyniki) starsze niż doba; do wywołania z wątku okresowego usługi Danaco Config. Zwraca liczbę usuniętych plików."""
    return utworz_adapter(k, u, adapter).sprzatnij()


# --- wyłącznik awaryjny i wznowienie reguły ----------------------------------------------------------------------------------------


def wlacz_wylacznik_awaryjny(aktywny: bool, kto: str, teraz: float, katalog: Path | None = None) -> dict[str, Any]:
    """Włącza (`aktywny`) albo zwalnia wyłącznik awaryjny reguł zapisem `kill-switch.json`: dopóki jest aktywny, program reguł zwraca pusty wynik, a stałe zabezpieczenia
    działają dalej. Plik zapisuje tylko usługa panelu."""
    plik = (katalog or KATALOG_STANU) / "kill-switch.json"
    dane = {"active": aktywny, "since": iso(teraz), "by": kto}
    try:
        zapisz_atomowo(plik, json.dumps(dane, ensure_ascii=False, indent=2) + "\n", 0o644)
    except OSError as blad:
        raise BladAkcji("blad-wykonania", f"Nie udało się zapisać wyłącznika reguł: {blad.strerror or blad}") from blad
    return dane


def wznow_regule(regula: str, katalog: Path | None = None) -> bool:
    """Czyści wpis samoczynnego wyłączenia reguły (`auto-disabled.json`) bez commitu; zwraca, czy reguła była wyłączona samoczynnie."""
    plik = (katalog or KATALOG_STANU) / "auto-disabled.json"
    try:
        dane = json.loads(plik.read_text(encoding="utf-8"))
    except OSError:
        return False
    except ValueError as blad:
        raise BladAkcji("blad-wykonania", "Plik auto-disabled.json jest uszkodzony, więc program go nie zmieni.") from blad
    if isinstance(dane, list):
        dane = {str(r): {} for r in dane}
    if not isinstance(dane, dict) or regula not in dane:
        return False
    del dane[regula]
    zapisz_atomowo(plik, json.dumps(dane, ensure_ascii=False, indent=2) + "\n", 0o644)
    return True


# --- aliasy do fali 3: nazwy, których używają `config_usluga`, `config_akcje` i `config_zasoby` (pakiet W07) ------------------------------
read_hooks = wczytaj_hooki
validate = sprawdz
trial = proba
trial_24h = proba_24h
trial_24h_result = wynik_proby_24h
scope = zasieg
journal = dziennik_wykonan
notifications = powiadomienia
build_hooks = zbuduj_zmiane
commit_requires_password = zatwierdzenie_wymaga_hasla
proposal_requires_password = propozycja_wymaga_hasla
