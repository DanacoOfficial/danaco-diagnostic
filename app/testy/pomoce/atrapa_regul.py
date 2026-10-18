"""Atrapa programu reguł hooków dla testów panelu (zamiast `hook_rules.py` z `danaco-config`).

Spełnia protokół `hook_engine.AdapterRegul`: deterministyczna ocena wzorców `program` i `regex_text` bez parsera powłoki, sprawdzenie przez listę
zaprogramowanych błędów, próby 24 h z wynikiem w pamięci. Nie zastępuje programu reguł (nie zna zwolnień, zakresów ani warunków — zgłasza je jako
„niepewne”); służy do sprawdzenia przepływu panelu: wywołań, kształtu wyniku i błędów. Testy podają ją parametrem `adapter` funkcji `config_hooks`
albo podmieniają `config_hooks.adapter_cli`."""

import re
import secrets
from typing import Any

from danaco_diagnostic.domeny.konfiguracja_code_cli.hooki.adapter import WIEK_STARYCH_PROB_S
from danaco_diagnostic.uwierzytelnianie import BladAkcji


def _ocena_decyzji(typ: str) -> str:
    return {"block": "deny", "ask": "ask", "allow": "allow"}.get(typ, "none")


class AtrapaRegul:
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
