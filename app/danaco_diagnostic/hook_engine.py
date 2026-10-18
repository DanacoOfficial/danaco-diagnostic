"""Adapter programu reguł hooków (`hook_rules.py` w `danaco-config`): jeden interfejs dla panelu i wywołanie CLI programu; atrapa do testów leży w `testy/pomoce`.

Program reguł to osobny kod w `danaco-config` (`danaco-server-config/hooks/work-mode/scripts/hook_rules.py`); panel nie powtarza logiki oceny reguł, tylko woła jego CLI
(zasada „jedna implementacja”). Kontrakt wywołań, który ten adapter zakłada (lista dla gałęzi programu reguł w `danaco-config`):

* Polecenie: `python3 -I <korzen danaco-config>/danaco-server-config/hooks/work-mode/scripts/hook_rules.py <tryb> --input <plik.json>`; plik wejściowy jest zwykłym JSON
  (usługa nie przekazuje standardowego wejścia), wynik to jeden dokument JSON na standardowym wyjściu, kod wyjścia 0 = wynik poprawny, ≠ 0 = błąd programu.
* `validate`: wejście `{"document": <hook-rules.json>}`; wyjście `{"ok": bool, "errors": [{"rule": id|null, "path": tekst, "message": tekst}], "warnings": [tekst],
  "protected": {"events": 12, "blocked": 0}}` (sprawdzenie spoza schematu: unikalność `id`, wyrażenia regularne, macierz akcji dozwolonych dla zdarzenia, manifest programów, limit czasu,
  zmienne etykiety, test zdarzeń chronionych).
* `trial`: wejście `{"document": <hook-rules.json>|null, "rule": <reguła>|null, "rule_id": id|null, "event": {"hook_event_name": ..., "tool_name": ..., "tool_input": {...},
  "prompt": ..., "cwd": ..., "account": ..., "place": ..., "agent": "main"|"subagent"}}`; wyjście `{"matches": bool, "decision": "deny"|"ask"|"allow"|"none", "label": tekst,
  "context": tekst|null, "reasons": [{"condition": tekst, "matched": bool, "detail": tekst}], "uncertain": [tekst]}`.
* `replay`: wejście `{"rule": <reguła>, "hours": 24, "limits": {"files": 400, "bytes": 200000000, "seconds": 25, "hits": 200}}`; wyjście `{"files": n, "calls": n, "hits": n,
  "uncertain": n, "would_block": n, "truncated": bool, "items": [{"time": iso, "session": tekst, "account": tekst, "agent": tekst, "fragment": tekst}]}`; działa strumieniowo
  w osobnym procesie z `MemoryMax`.

Bez pliku `hook_rules.py` w `danaco-config` adapter zgłasza `walidator-niedostepny` (sprawdzenie reguł i próby czekają na wdrożenie programu); testy panelu używają atrapy.
"""

import json
import os
import re
import secrets
import time
from pathlib import Path
from typing import Any, Protocol

from .kontekst import BladZrodla, Kontekst
from .ustawienia import Ustawienia
from .uwierzytelnianie import BladAkcji

SCIEZKA_PROGRAMU_REGUL = "danaco-server-config/hooks/work-mode/scripts/hook_rules.py"
LIMIT_WALIDACJI_S = 8.0
LIMIT_PROBY_S = 5.0
LIMIT_PROBY_24H_S = 40
# Po limicie czasu jednostki (`RuntimeMaxSec`) z tym marginesem próba bez pliku wyniku jest uznana za nieudaną (jednostka padła albo przekroczyła limit).
MARGINES_PROBY_24H_S = 20
PAMIEC_PROBY_24H = "150M"
WIEK_STARYCH_PROB_S = 86400.0
WZOR_ID_PROBY = re.compile(r"^[0-9a-f]{16}\Z")


class RuleEngine(Protocol):
    """Operacje programu reguł, których panel potrzebuje; implementuje je wywołanie CLI (`CliHookEngine`) i atrapa (`FakeHookEngine`)."""

    def validate(self, dokument: dict[str, Any]) -> dict[str, Any]: ...

    def trial(self, dokument: dict[str, Any] | None, regula: dict[str, Any] | None, regula_id: str | None, zdarzenie: dict[str, Any]) -> dict[str, Any]: ...

    def trial_24h_start(self, regula: dict[str, Any]) -> str: ...

    def trial_24h_result(self, identyfikator: str) -> dict[str, Any]: ...

    def sprzatnij(self, starsze_niz_s: float = WIEK_STARYCH_PROB_S) -> int: ...


def _ocena_decyzji(typ: str) -> str:
    return {"block": "deny", "ask": "ask", "allow": "allow"}.get(typ, "none")


class FakeHookEngine:
    """Atrapa programu reguł do testów panelu: deterministyczna ocena wzorców `program` i `regex_text` bez parsera powłoki, sprawdzenie przez listę zaprogramowanych błędów.

    Nie zastępuje programu reguł: nie zna zwolnień, zakresów ani warunków (zgłasza je jako „niepewne”); służy do sprawdzenia przepływu panelu (wywołania, kształt wyniku, błędy)."""

    def __init__(self, bledy_walidacji: list[dict[str, Any]] | None = None, ostrzezenia: list[str] | None = None, nie_dziala: bool = False) -> None:
        self.bledy_walidacji = list(bledy_walidacji or [])
        self.ostrzezenia = list(ostrzezenia or [])
        self.nie_dziala = nie_dziala
        self.wywolania: list[tuple[str, Any]] = []
        self.wyniki_24h: dict[str, dict[str, Any]] = {}
        self.proby_24h: list[dict[str, Any]] = []

    def _sprawdz(self) -> None:
        if self.nie_dziala:
            raise BladAkcji("walidator-niedostepny", "Program reguł hooków nie odpowiada (atrapa wyłączona).")

    def validate(self, dokument: dict[str, Any]) -> dict[str, Any]:
        self._sprawdz()
        self.wywolania.append(("validate", dokument))
        return {"ok": not self.bledy_walidacji, "errors": list(self.bledy_walidacji), "warnings": list(self.ostrzezenia), "protected": {"events": 12, "blocked": 0}}

    def trial(self, dokument: dict[str, Any] | None, regula: dict[str, Any] | None, regula_id: str | None, zdarzenie: dict[str, Any]) -> dict[str, Any]:
        self._sprawdz()
        self.wywolania.append(("trial", {"rule": regula, "rule_id": regula_id, "event": zdarzenie}))
        if regula is None and dokument is not None:
            regula = next((r for r in dokument.get("rules", []) if r.get("id") == regula_id), None)
        if regula is None:
            raise BladAkcji("zle-zadanie", "Nie ma takiej reguły do sprawdzenia.")
        powody: list[dict[str, Any]] = []
        niepewne = [p for p in ("release", "conditions", "scope") if regula.get(p)]
        dopasowano = regula.get("event") == zdarzenie.get("hook_event_name")
        powody.append({"condition": "zdarzenie", "matched": dopasowano, "detail": f"{zdarzenie.get('hook_event_name')} / {regula.get('event')}"})
        narzedzie = regula.get("tool")
        if narzedzie:
            trafia = re.fullmatch(narzedzie, str(zdarzenie.get("tool_name") or "")) is not None
            powody.append({"condition": "narzędzie", "matched": trafia, "detail": str(zdarzenie.get("tool_name") or "")})
            dopasowano = dopasowano and trafia
        wzorzec = regula.get("pattern")
        if wzorzec:
            tekst = str((zdarzenie.get("tool_input") or {}).get("command") or zdarzenie.get("prompt") or "")
            if wzorzec.get("type") == "program":
                trafia = any(w in tekst.split() for w in wzorzec.get("values", []))
            elif wzorzec.get("type") == "regex_text":
                trafia = re.search(wzorzec.get("regex", ""), tekst) is not None
            else:
                trafia = False
                niepewne.append("pattern." + str(wzorzec.get("type")))
            if wzorzec.get("negate"):
                trafia = not trafia
            powody.append({"condition": "wzorzec", "matched": trafia, "detail": tekst[:160]})
            dopasowano = dopasowano and trafia
        typ = (regula.get("action") or {}).get("type", "log")
        etykieta = str(regula.get("label", "")).replace("{tool}", str(zdarzenie.get("tool_name") or "")).replace("{command}", str((zdarzenie.get("tool_input") or {}).get("command") or "")[:160])
        etykieta = etykieta.replace("{rule}", str(regula.get("id", "")))
        tylko_dziennik = regula.get("state") == "log_only"
        decyzja = _ocena_decyzji(typ) if dopasowano and not tylko_dziennik else "none"
        return {"matches": dopasowano, "decision": decyzja, "label": etykieta if dopasowano else "", "context": (regula["action"].get("text") if dopasowano and typ == "add_context" else None),
                "reasons": powody, "uncertain": niepewne}

    def trial_24h_start(self, regula: dict[str, Any]) -> str:
        self._sprawdz()
        identyfikator = secrets.token_hex(8)
        self.proby_24h.append(regula)
        self.wyniki_24h[identyfikator] = {"files": 3, "calls": 120, "hits": 0, "uncertain": 0, "would_block": 0, "truncated": False, "items": [], "done": True}
        return identyfikator

    def trial_24h_result(self, identyfikator: str) -> dict[str, Any]:
        self._sprawdz()
        if identyfikator not in self.wyniki_24h:
            raise BladAkcji("zadanie-nieznane", "Nie ma takiej próby na transkryptach.")
        return self.wyniki_24h[identyfikator]

    def sprzatnij(self, starsze_niz_s: float = WIEK_STARYCH_PROB_S) -> int:
        self.wywolania.append(("sprzatnij", starsze_niz_s))
        return 0


class CliHookEngine:
    """Wywołanie CLI programu reguł `hook_rules.py` z `danaco-config` (osobny proces; próba 24 h w jednostce przejściowej z limitem pamięci)."""

    def __init__(self, k: Kontekst, u: Ustawienia, katalog_prob: Path | None = None) -> None:
        self.k = k
        self.u = u
        self.program_regul = u.danaco_config.korzen / SCIEZKA_PROGRAMU_REGUL
        self.katalog_prob = katalog_prob or (u.katalog_danych_config / "hooki-proba")

    def _wymagaj_programu_regul(self) -> None:
        if not self.program_regul.is_file():
            raise BladAkcji("walidator-niedostepny", "Program reguł hooków (hook_rules.py) nie jest jeszcze w repozytorium konfiguracji. Sprawdzenie reguł i próby będą możliwe po jego wdrożeniu.")

    def _plik_wejscia(self, dane: dict[str, Any], identyfikator: str | None = None) -> Path:
        self.katalog_prob.mkdir(parents=True, exist_ok=True)
        os.chmod(self.katalog_prob, 0o700)
        plik = self.katalog_prob / f"wejscie-{identyfikator or secrets.token_hex(8)}.json"
        deskryptor = os.open(plik, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(deskryptor, "w", encoding="utf-8") as strumien:
            json.dump(dane, strumien, ensure_ascii=False)
        return plik

    def _wywolaj(self, tryb: str, dane: dict[str, Any], limit_s: float) -> dict[str, Any]:
        self._wymagaj_programu_regul()
        wejscie = self._plik_wejscia(dane)
        try:
            try:
                kod, wyjscie = self.k.uruchom(["python3", "-I", str(self.program_regul), tryb, "--input", str(wejscie)], limit_s)
            except BladZrodla as blad:
                raise BladAkcji("walidator-niedostepny", f"Program reguł nie odpowiedział: {blad}") from blad
        finally:
            wejscie.unlink(missing_ok=True)
        try:
            wynik = json.loads(wyjscie)
        except ValueError as blad:
            raise BladAkcji("blad-wykonania", f"Program reguł zwrócił odpowiedź, której nie da się odczytać (kod {kod}).") from blad
        if not isinstance(wynik, dict) or kod not in (0, 1):
            raise BladAkcji("blad-wykonania", f"Program reguł zakończył się błędem (kod {kod}).")
        return wynik

    def validate(self, dokument: dict[str, Any]) -> dict[str, Any]:
        return self._wywolaj("validate", {"document": dokument}, LIMIT_WALIDACJI_S)

    def trial(self, dokument: dict[str, Any] | None, regula: dict[str, Any] | None, regula_id: str | None, zdarzenie: dict[str, Any]) -> dict[str, Any]:
        return self._wywolaj("trial", {"document": dokument, "rule": regula, "rule_id": regula_id, "event": zdarzenie}, LIMIT_PROBY_S)

    def trial_24h_start(self, regula: dict[str, Any]) -> str:
        """Start próby na transkryptach 24 h w jednostce przejściowej (`MemoryMax`, limit czasu); wynik trafia do pliku `<id>.json` w katalogu prób."""
        self._wymagaj_programu_regul()
        identyfikator = secrets.token_hex(8)
        wejscie = self._plik_wejscia({"rule": regula, "hours": 24, "limits": {"files": 400, "bytes": 200_000_000, "seconds": 25, "hits": 200}}, identyfikator)
        wynik = self.katalog_prob / f"{identyfikator}.json"
        skrypt = 'python3 -I "$1" replay --input "$2" > "$3.tmp" && mv "$3.tmp" "$3"'
        argv = ["systemd-run", "--quiet", "--collect", "--service-type=exec", f"--unit=danaco-hook-proba-{identyfikator}", f"--property=MemoryMax={PAMIEC_PROBY_24H}",
                f"--property=RuntimeMaxSec={LIMIT_PROBY_24H_S}", "--description=danaco-diagnostic: proba reguly hookow", "sh", "-c", skrypt, "sh", str(self.program_regul), str(wejscie), str(wynik)]
        try:
            kod, wyjscie = self.k.uruchom(argv, 10.0)
        except BladZrodla as blad:
            raise BladAkcji("blad-wykonania", f"Nie udało się uruchomić próby na transkryptach: {blad}") from blad
        if kod != 0:
            raise BladAkcji("blad-wykonania", f"Nie udało się uruchomić próby na transkryptach (kod {kod}).")
        return identyfikator

    def trial_24h_result(self, identyfikator: str) -> dict[str, Any]:
        """Wynik próby 24 h: `done: False` dopóki jednostka ma jeszcze czas; po limicie czasu bez pliku wyniku `done: True` z błędem (strona przestaje odpytywać)."""
        if not isinstance(identyfikator, str) or not WZOR_ID_PROBY.match(identyfikator):
            raise BladAkcji("zle-zadanie", "Identyfikator próby jest niepoprawny.")
        plik = self.katalog_prob / f"{identyfikator}.json"
        wejscie = self.katalog_prob / f"wejscie-{identyfikator}.json"
        if not plik.is_file():
            return self._bez_wyniku(wejscie)
        wejscie.unlink(missing_ok=True)
        try:
            wynik = json.loads(plik.read_text(encoding="utf-8"))
        except (OSError, ValueError) as blad:
            raise BladAkcji("blad-wykonania", "Wynik próby na transkryptach jest nieczytelny.") from blad
        return {**wynik, "done": True} if isinstance(wynik, dict) else {"done": True, "items": []}

    def _bez_wyniku(self, wejscie: Path) -> dict[str, Any]:
        """Próba bez pliku wyniku: trwa, dopóki jej plik wejścia jest młodszy niż limit czasu jednostki z marginesem; starszy plik albo brak wejścia kończy odpytywanie."""
        try:
            wiek = time.time() - wejscie.stat().st_mtime
        except OSError:
            return {"done": True, "blad": "Nie ma zapisu tej próby: nie wystartowała albo jej pliki zostały już usunięte. Uruchom próbę jeszcze raz."}
        if wiek <= LIMIT_PROBY_24H_S + MARGINES_PROBY_24H_S:
            return {"done": False}
        wejscie.unlink(missing_ok=True)
        return {"done": True, "blad": f"Próba na zapisach rozmów nie dała wyniku w ciągu {LIMIT_PROBY_24H_S} s: zadanie przekroczyło limit czasu albo pamięci ({PAMIEC_PROBY_24H}). Zawęź regułę i spróbuj ponownie."}

    def sprzatnij(self, starsze_niz_s: float = WIEK_STARYCH_PROB_S) -> int:
        """Usuwa pliki prób (wyniki i wejścia) starsze niż doba; zwraca liczbę usuniętych plików. Woła go wątek okresowy usługi."""
        if not self.katalog_prob.is_dir():
            return 0
        granica, usuniete = time.time() - starsze_niz_s, 0
        for plik in self.katalog_prob.glob("*.json"):
            try:
                if plik.stat().st_mtime < granica:
                    plik.unlink(missing_ok=True)
                    usuniete += 1
            except OSError:
                continue
        return usuniete
