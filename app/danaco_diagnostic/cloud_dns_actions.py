# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Akcje edycji DNS w Cloudflare (decyzja Danaco Official: „za zgodą”): dodanie, zmiana, usunięcie rekordu i przełączenie proxy.

Każda zmiana przechodzi przez okno potwierdzenia (`akcje/przygotuj` → `akcje/wykonaj`) z porównaniem przed/po (typ, nazwa, wartość, TTL, proxy), ostrzeżeniem o skutkach
dla rekordów krytycznych (MX, SPF/DKIM/DMARC, hosty witryn Caddy i poczty z danych stanu → ryzyko wysokie) i **zawsze z hasłem Danaco Official**, także w zalogowanej sesji.
Po zapisie usługa odczytuje rekord z API i porównuje go z oczekiwanym stanem; opcjonalnie pyta publiczny resolwer (A, AAAA, MX). Poprzedni stan rekordu trafia do historii
(`DnsHistory`), skąd `inverse` buduje akcję odwrotną (cofnięcie przechodzi tym samym oknem i hasłem). Token bez prawa edycji DNS dostaje odmowę już przy przygotowaniu.
"""

from __future__ import annotations

from typing import Any

from .cloud_cloudflare import CloudflareClient
from .cloud_dns import (ACTION_CREATE, ACTION_DELETE, ACTION_PROXY, ACTION_UPDATE, EDITABLE, HEX16, HEX32, PROXIABLE, TYPES, api_payload, changed_fields, clean_fields,
                        critical_reasons, diff_rows, fields_from_record, lookup_check, mail_proxy_warning, shown)
from .cloud_http import CloudError
from .cloud_service import CloudService, service_for
from .context import Kontekst
from .action_description import OpisAkcji
from .settings import Ustawienia
from .authentication import BladAkcji

AKCJE = (ACTION_CREATE, ACTION_UPDATE, ACTION_DELETE, ACTION_PROXY)
# Hasło sprawdza tylko serwer strony: te akcje nie przechodzą kanałem podpisanym do drugiego serwera (`akcje_zarzadzania.TYLKO_LOKALNIE`).
LOKALNE = AKCJE
VERBS = {ACTION_CREATE: "Dodać rekord", ACTION_UPDATE: "Zmienić rekord", ACTION_DELETE: "Usunąć rekord", ACTION_PROXY: "Przełączyć proxy rekordu"}
COMMON = {"strefa_id", "sprawdz_dns", "cofniecie_wpisu"}
SHAPES: dict[str, tuple[set[str], set[str]]] = {
    ACTION_CREATE: ({"typ", "nazwa", "wartosc"}, {"ttl", "proxy", "priorytet", "komentarz"}),
    ACTION_UPDATE: ({"rekord_id"}, set(EDITABLE)),
    ACTION_DELETE: ({"rekord_id"}, set()),
    ACTION_PROXY: ({"rekord_id", "proxy"}, set()),
}


def waliduj_cel(akcja: str, cel: Any) -> dict[str, Any]:
    required, optional = SHAPES[akcja]
    if not isinstance(cel, dict) or not ({"strefa_id"} | required) <= set(cel) <= (COMMON | required | optional):
        raise BladAkcji("zle-zadanie", "Rekord DNS trzeba wskazać strefą (strefa_id)" + (", identyfikatorem rekordu (rekord_id)" if "rekord_id" in required else "") + " i polami zmiany.")
    result: dict[str, Any] = dict(cel)
    if not isinstance(cel["strefa_id"], str) or not HEX32.fullmatch(cel["strefa_id"]):
        raise BladAkcji("zle-zadanie", "Identyfikator strefy jest niepoprawny.")
    if "rekord_id" in cel and (not isinstance(cel["rekord_id"], str) or not HEX32.fullmatch(cel["rekord_id"])):
        raise BladAkcji("zle-zadanie", "Identyfikator rekordu jest niepoprawny.")
    if "cofniecie_wpisu" in cel and (not isinstance(cel["cofniecie_wpisu"], str) or not HEX16.fullmatch(cel["cofniecie_wpisu"])):
        raise BladAkcji("zle-zadanie", "Identyfikator wpisu historii jest niepoprawny.")
    if not isinstance(cel.get("sprawdz_dns", True), bool):
        raise BladAkcji("zle-zadanie", "Pole „sprawdz_dns” musi być wartością logiczną.")
    result["sprawdz_dns"] = bool(cel.get("sprawdz_dns", True))
    if akcja == ACTION_CREATE and cel["typ"] not in TYPES:
        raise BladAkcji("zle-zadanie", "Dodawać można rekordy typów " + ", ".join(TYPES) + ".")
    if akcja == ACTION_PROXY and not isinstance(cel["proxy"], bool):
        raise BladAkcji("zle-zadanie", "Pole „proxy” musi być wartością logiczną.")
    for key in ("nazwa", "wartosc", "komentarz", "typ"):
        if key in cel and cel[key] is not None and not isinstance(cel[key], str):
            raise BladAkcji("zle-zadanie", f"Pole „{key}” musi być tekstem.")
    return result


def wymaga_hasla(ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> bool:
    """Każda zmiana DNS wymaga ponownego hasła Danaco Official."""
    return True


def _service(ustawienia: Ustawienia) -> CloudService:
    service = service_for(ustawienia)
    if not service.settings.enabled:
        raise BladAkcji("akcje-niedostepne", "Strona „Chmura” jest wyłączona w ustawieniach usługi.")
    if not service.settings.dns_edit:
        raise BladAkcji("akcje-niedostepne", "Edycja DNS jest wyłączona w ustawieniach usługi (cloud.dns_edit).")
    return service


def _plan(client: CloudflareClient, zone: str, akcja: str, cel: dict[str, Any]) -> tuple[dict[str, Any] | None, dict[str, Any] | None, str | None]:
    """(stan przed, stan po, identyfikator rekordu) z aktualnego odczytu rekordu; nic nie zapisuje."""
    if akcja == ACTION_CREATE:
        raw = {k: cel.get(k) for k in ("nazwa", "wartosc", "ttl", "proxy", "priorytet", "komentarz") if k in cel}
        return None, clean_fields(raw, zone, cel["typ"]), None
    record = client.dns_record_get(cel["strefa_id"], cel["rekord_id"])
    before = fields_from_record(record)
    if before["typ"] not in TYPES:
        raise BladAkcji("cel-niedozwolony", f"Rekordów typu {before['typ']} ta strona nie edytuje (obsługiwane: {', '.join(TYPES)}).")
    if akcja == ACTION_DELETE:
        return before, None, record["id"]
    if akcja == ACTION_PROXY:
        if before["typ"] not in PROXIABLE:
            raise BladAkcji("cel-niedozwolony", "Proxy Cloudflare dotyczy tylko rekordów A, AAAA i CNAME.")
        after = clean_fields({**before, "proxy": cel["proxy"]}, zone, before["typ"])
    else:
        after = clean_fields({**before, **{k: cel[k] for k in EDITABLE if k in cel}}, zone, before["typ"])
    if not changed_fields(before, after):
        raise BladAkcji("brak-zmian", "Rekord ma już takie wartości — nie ma czego zmieniać.")
    return before, after, record["id"]


def _risk(akcja: str, reasons: list[str]) -> tuple[str, str]:
    if reasons:
        return "wysokie", "rekord krytyczny: błąd w nim może zatrzymać pocztę albo witrynę firmy."
    if akcja == ACTION_DELETE:
        return "wysokie", "usunięty rekord przestaje działać w internecie od razu po wygaśnięciu pamięci resolwerów."
    return "srednie", "zmiana DNS działa na wszystkich użytkowników domeny po wygaśnięciu pamięci resolwerów (TTL)."


def przygotuj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    service = _service(ustawienia)
    capability = service.dns_capability()
    if capability["stan"] == "nie":
        raise CloudError("chmura-odmowa", capability.get("powod") or "Token bez prawa edycji DNS.", http=403)
    client = service.cloudflare_actions()
    zone = client.zone_name(cel["strefa_id"])
    before, after, record_id = _plan(client, zone, akcja, cel)
    protected = service.protected_hosts()
    reasons: list[str] = []
    for state in (before, after):
        if state:
            for reason in critical_reasons(state, zone, protected):
                if reason not in reasons:
                    reasons.append(reason)
    target = after or before or {}
    warnings = [f"Zmiana zadziała w internecie po wygaśnięciu pamięci resolwerów (TTL rekordu: {shown('ttl', (before or after or {}).get('ttl'))})."]
    warnings += [f"Rekord krytyczny — {reason}." for reason in reasons]
    proxy_note = mail_proxy_warning(after or {}, protected) if akcja in (ACTION_PROXY, ACTION_UPDATE, ACTION_CREATE) else None
    if proxy_note:
        warnings.append(proxy_note)
    if akcja == ACTION_DELETE:
        warnings.append("Usunięty rekord przestaje odpowiadać; stan sprzed usunięcia zostaje w historii zmian DNS i można go odtworzyć (nowy identyfikator).")
    revert_id = cel.get("cofniecie_wpisu")
    if revert_id:
        entry = service.dns_history.get(revert_id)
        if entry is None or entry.get("cofnieto_w"):
            raise BladAkcji("cel-zmienil-sie", "Tego wpisu historii nie da się już cofnąć (nie istnieje albo został cofnięty).")
        if before is not None and isinstance(entry.get("po"), dict) and any(before.get(k) != entry["po"].get(k) for k in EDITABLE):
            warnings.append("Rekord zmienił się od zmiany, którą cofasz — cofnięcie nadpisze także późniejsze zmiany tego rekordu.")
    risk, why = _risk(akcja, reasons)
    details = [("Strefa", zone), ("Rekord", record_id or "nowy (identyfikator nada Cloudflare)")] + diff_rows(before, after)
    details.append(("Sprawdzenie w DNS", f"tak ({', '.join(service.settings.dns_resolvers)})" if cel["sprawdz_dns"] else "nie"))
    if reasons:
        details.append(("Rekord krytyczny", "tak: " + "; ".join(reasons)))
    undo = "Tak: poprzedni stan rekordu zapisujemy w historii zmian DNS; przycisk „Cofnij” otwiera to samo okno (z hasłem) z akcją odwrotną."
    return OpisAkcji(f"{VERBS[akcja]} {target.get('typ')} {target.get('nazwa')}?", warnings, risk, why, "tak", undo, details,
                     krytyczne=("Rekord krytyczny: " + "; ".join(reasons) + ".") if reasons else None, wymaga_hasla=True)


def _same(expected: dict[str, Any], got: dict[str, Any]) -> list[str]:
    """Pola, które po zapisie różnią się od oczekiwanych (wartość TXT bez cudzysłowów i spacji brzegowych, nazwy hostów małymi literami)."""
    def norm(key: str, value: Any) -> Any:
        if key == "wartosc":
            text = str(value or "").strip()
            if len(text) >= 2 and text[0] == text[-1] == '"':
                text = text[1:-1]
            return text if expected.get("typ") in ("TXT",) else text.lower().rstrip(".")
        return value
    return [key for key in ("typ", "nazwa", "wartosc", "ttl", "proxy", "priorytet") if norm(key, expected.get(key)) != norm(key, got.get(key))]


def wykonaj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    service = _service(ustawienia)
    client = service.cloudflare_actions()
    zone_id = cel["strefa_id"]
    zone = client.zone_name(zone_id)
    before, after, record_id = _plan(client, zone, akcja, cel)
    try:
        if akcja == ACTION_CREATE:
            result = client.dns_record_add(zone_id, api_payload(after or {}))
            record_id = str(result.get("id") or "")
        elif akcja == ACTION_DELETE:
            client.dns_record_remove(zone_id, record_id or "")
        else:
            only = changed_fields(before or {}, after or {})
            client.dns_record_change(zone_id, record_id or "", api_payload(after or {}, only))
    except CloudError as error:
        if error.kod == "chmura-odmowa":
            service.refresh_dns_capability()
        raise
    # Weryfikacja skutku: odczyt rekordu z API po zapisie.
    actual: dict[str, Any] | None = None
    problems: list[str] = []
    if akcja == ACTION_DELETE:
        try:
            client.dns_record_get(zone_id, record_id or "")
            problems.append("rekord nadal istnieje w Cloudflare")
        except CloudError as error:
            if error.kod != "chmura-nie-ma":
                problems.append("nie udało się odczytać rekordu po usunięciu: " + error.komunikat)
    else:
        try:
            raw = client.dns_record_get(zone_id, record_id or "")
            actual = fields_from_record(raw)
            problems = ["pole " + key for key in _same(after or {}, actual)]
        except CloudError as error:
            problems.append("nie udało się odczytać rekordu po zapisie: " + error.komunikat)
    dns_check = lookup_check(service.lookup, ", ".join(service.settings.dns_resolvers), actual or before or {}, akcja == ACTION_DELETE) if cel["sprawdz_dns"] and not problems else None
    history_id = service.dns_history.add({
        "akcja": akcja, "strefa_id": zone_id, "strefa": zone, "rekord_id": record_id,
        "przed": ({**before, "id": record_id} if before else None), "po": ({**(actual or after or {}), "id": record_id} if akcja != ACTION_DELETE else None),
        "weryfikacja": {"api": not problems, "uwagi": problems, "dns": dns_check}, "cofniecie_wpisu": cel.get("cofniecie_wpisu"),
    })
    if cel.get("cofniecie_wpisu"):
        service.dns_history.mark_reverted(cel["cofniecie_wpisu"], history_id)
    service.cache.invalidate("cloudflare:")
    if problems:
        raise BladAkcji("blad-wykonania", "Zmiana została wysłana do Cloudflare, ale odczyt rekordu nie potwierdza oczekiwanego stanu (" + "; ".join(problems)
                        + "). Sprawdź rekord w Cloudflare; stan sprzed zmiany jest w historii zmian DNS.")
    target = after or before or {}
    done = {ACTION_CREATE: "dodany", ACTION_UPDATE: "zmieniony", ACTION_DELETE: "usunięty", ACTION_PROXY: "przełączony (proxy)"}[akcja]
    lines = [dns_check["uwaga"]] if dns_check and dns_check.get("uwaga") else []
    return {"komunikat": f"Rekord {target.get('typ')} {target.get('nazwa')} został {done}; odczyt z API Cloudflare potwierdza stan po zmianie.", "wiersze": lines,
            "szczegoly": {"strefa": zone, "rekord": record_id, "wpis_historii": history_id, "sprawdzenie_api": "zgodne",
                          "sprawdzenie_dns": ("zgodne" if dns_check["zgodne"] else "jeszcze niezgodne") if dns_check and dns_check.get("sprawdzono") else "pominięte"}}
