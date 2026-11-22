# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Czytelny wykaz wszystkich zmiennych i ustawień Code CLI (kategorie → pozycje: opis, typ, wartości, domyślna,
zalecenie, obecne ustawienie) z pełnego wykazu `code-cli-config-index.json`. Wynik JSON na stdout.

Użycie: python3 -I buduj-czytelny-wykaz.py <code-cli-config-index.json> > <plik-wyjsciowy.json>
"""
import json
import sys
from pathlib import Path

RODZAJE = {
    "zmienna": "zmienna środowiskowa", "zmienna_ogolna": "zmienna środowiskowa (ogólna, nie Code CLI)", "ustawienie": "klucz ustawień",
    "flaga": "flaga wywołania", "zdarzenie_hooka": "zdarzenie hooka", "narzedzie": "narzędzie wbudowane",
    "pole_profilu": "pole profilu rodzaju", "pole_miejsca": "pole pliku miejsca",
}
DECYZJE = {
    "ustawic": "ustawić", "domyslna": "zostawić domyślną", "nie_dotyczy": "nie dotyczy Danaco",
    "ustawia_silnik": "ustawia sam Code CLI — nie ruszać", "zabronione": "zabronione — nie ustawiać", "do_decyzji": "do decyzji właściciela",
}
KATEGORIE = {
    "uwierzytelnianie-i-dostawcy": "Logowanie i dostawca modelu", "model-effort-i-myslenie": "Model, wysiłek i myślenie",
    "podagenci-zespoly-i-zadania-w-tle": "Podagenci, zespoły i zadania w tle", "telemetria-i-prywatnosc": "Telemetria i prywatność",
    "narzedzia-wbudowane": "Narzędzia wbudowane", "sesje-headless-i-osadzanie": "Sesje bez rozmowy i osadzanie w aplikacjach",
    "interfejs-terminala-i-ide": "Interfejs terminala i IDE", "siec-proxy-i-niezawodnosc": "Sieć, proxy i ponawianie",
    "skille-wtyczki-i-polecenia": "Skille, pluginy i polecenia", "mcp": "Serwery MCP", "cache-promptu": "Pamięć podręczna promptu",
    "kontekst-kompakcja-i-wyjscie": "Kontekst, skracanie i wyjście", "uprawnienia-i-tryby": "Uprawnienia i tryby",
    "pamiec-i-claude-md": "Pamięć i pliki CLAUDE.md", "aktualizacje-i-instalacja": "Aktualizacje i instalacja",
    "bezpieczenstwo-i-izolacja": "Bezpieczeństwo i izolacja", "instrukcja-i-tozsamosc": "Instrukcja systemowa i tożsamość",
    "diagnostyka-i-logi": "Diagnostyka i dzienniki", "ustawienia-i-zarzadzanie": "Ustawienia i zarządzanie", "hooki": "Hooki",
    "oznaczenia": "Oznaczenia i atrybucja", "kontekst_modelu": "Treść kontekstu modelu", "pamiec": "Pamięć",
    "narzedzia": "Narzędzia", "tryby_silnika": "Tryby Code CLI", "parametry_api": "Parametry zapytań API", "modele": "Modele",
    "opisy_narzedzi": "Opisy narzędzi i agentów", "sesja": "Sesja", "dostawca": "Dostawca modelu", "operacyjne": "Operacyjne",
    "spoza-indeksu": "Zmienne nieudokumentowane (czytane przez Code CLI)", "ogolne-srodowisko": "Zmienne ogólne środowiska",
    "Interface and terminal": "Ustawienia: interfejs i terminal", "Sandbox settings": "Ustawienia: sandbox",
    "Model and responses": "Ustawienia: model i odpowiedzi", "Plugins and skills": "Ustawienia: pluginy i skille",
    "Permission settings": "Ustawienia: uprawnienia", "Remote, desktop, and notifications": "Ustawienia: zdalne, aplikacja i powiadomienia",
    "Memory and context": "Ustawienia: pamięć i kontekst", "Global config settings": "Ustawienia: konfiguracja globalna",
    "Agents, sessions, and worktrees": "Ustawienia: agenci, sesje i drzewa robocze", "MCP": "Ustawienia: serwery MCP",
    "Authentication and providers": "Ustawienia: logowanie i dostawcy", "Hooks and automation": "Ustawienia: hooki i automatyzacja",
    "Enterprise and managed settings": "Ustawienia: zarządzane", "Git and attribution": "Ustawienia: git i atrybucja",
    "Privacy and telemetry": "Ustawienia: prywatność i telemetria", "Updates and versioning": "Ustawienia: aktualizacje i wersje",
    "Tools": "Ustawienia: narzędzia", "flagi-cli": "Flagi wywołania", "narzedzia-wbudowane-lista": "Narzędzia wbudowane (lista)",
    "profil-rodzaju": "Pola profilu rodzaju", "plik-miejsca": "Pola pliku miejsca",
}
BEZ_WARTOSCI = ("", "brak", "—", "-")


def obecne_ustawienie(obecnie: dict) -> dict:
    """{serwer: {wartość: [miejsca]}} — gdzie i z jaką wartością pozycja jest dziś ustawiona."""
    wynik = {}
    for serwer, miejsca in obecnie.items():
        grupy: dict[str, list[str]] = {}
        for miejsce, wartosc in miejsca.items():
            tekst = wartosc if isinstance(wartosc, str) else json.dumps(wartosc, ensure_ascii=False)
            if len(tekst) > 300:
                tekst = tekst[:300] + "…"
            grupy.setdefault(tekst, []).append(miejsce)
        wynik[serwer] = grupy
    return wynik


def pozycja_czytelna(p: dict) -> dict:
    z = p.get("zalecenie") or {}
    opis = p.get("opis_pl") or ""
    co_robi = p.get("zastosowanie_pl") if p["rodzaj"] != "ustawienie" else ""
    wpis = {
        "rodzaj": RODZAJE[p["rodzaj"]],
        "opis": opis or z.get("uzasadnienie", ""),
        "typ": p.get("typ") or "",
        "wartosci": z.get("zakres", ""),
        "domyslna": p.get("domyslna") or "",
        "w_wersji_2.1.296": p.get("w_binarce"),
        "decyzja": DECYZJE.get(z.get("decyzja", ""), "brak zalecenia"),
        "zalecana_sesje_wlasciciela": "" if z.get("wartosc") in BEZ_WARTOSCI else z.get("wartosc", ""),
        "zalecana_aplikacje": z.get("wartosc_aplikacji") or "(jak sesje właściciela)",
        "gdzie_ustawic": z.get("warstwa", ""),
        "uzasadnienie": z.get("uzasadnienie", ""),
    }
    if co_robi:
        wpis["uwagi_z_pomiarow"] = co_robi
    if p.get("rodzaj") == "ustawienie" and p.get("zastosowanie_pl"):
        wpis["zalecenie_dokumentacji"] = p["zastosowanie_pl"]
    if not opis and p.get("opis_en"):
        wpis["opis_dokumentacji_en"] = p["opis_en"]
    if p.get("obecnie"):
        wpis["obecnie_ustawione"] = obecne_ustawienie(p["obecnie"])
    return wpis


def main() -> None:
    wykaz = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    kategorie: dict[str, dict] = {}
    for p in wykaz["pozycje"]:
        kategoria = p["kategoria"] if p["rodzaj"] != "narzedzie" else "narzedzia-wbudowane-lista"
        nazwa_kategorii = KATEGORIE.get(kategoria, kategoria)
        klucz = p["nazwa"] if p["rodzaj"] not in ("pole_profilu", "pole_miejsca") else p["nazwa"]
        kategorie.setdefault(nazwa_kategorii, {})[klucz] = pozycja_czytelna(p)
    liczby = {k: len(v) for k, v in kategorie.items()}
    wynik = {
        "opis": "Wszystkie zmienne i ustawienia Code CLI 2.1.296 na serwerach Danaco. Przy każdej pozycji: co robi, typ, "
                "możliwe wartości, wartość domyślna Code CLI, zalecana wartość dla sesji właściciela i dla aplikacji, gdzie ją ustawić, "
                "uzasadnienie i gdzie jest dziś ustawiona. Służy do ustalenia docelowej konfiguracji.",
        "wersja_silnika": wykaz["wersja_silnika"],
        "jak_czytac": {
            "decyzja": list(DECYZJE.values()),
            "zalecana_sesje_wlasciciela": "wartość dla sesji właściciela (admin, agent, diagnostic); puste = nie ustawiać",
            "zalecana_aplikacje": "wartość dla miejsc aplikacji (e-kancelaria, pilot, lynx, console, nexus, diagnostic/asystent)",
            "gdzie_ustawic": "profil.zmienne / profil.ustawienia / miejsce.* / polityka_zarzadzana / flaga",
            "obecnie_ustawione": "{serwer: {wartość: [miejsca]}}; brak pola = nigdzie nieustawione",
        },
        "liczba_pozycji": sum(liczby.values()),
        "liczby_w_kategoriach": liczby,
        "kategorie": kategorie,
    }
    sys.stdout.write(json.dumps(wynik, ensure_ascii=False, indent=2) + "\n")
    print(f"{wynik['liczba_pozycji']} pozycji w {len(kategorie)} kategoriach", file=sys.stderr)


if __name__ == "__main__":
    main()
