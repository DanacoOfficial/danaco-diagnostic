# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Wykaz konfiguracji Code CLI: wszystkie zmienne środowiskowe, klucze ustawień, flagi, zdarzenia hooków,
narzędzia oraz pola profilu i miejsca, z faktami o każdej pozycji i obecnymi wartościami na obu serwerach.

Etap `fakty`: składa pozycje i zapisuje paczki do opracowania zaleceń (`paczki/<nazwa>.tsv`).
Etap `scal`: dokłada zalecenia z `zalecenia/<nazwa>.tsv` i zapisuje wykaz JSON do pliku docelowego.

Użycie: python3 -I buduj-wykaz.py fakty <napisy-binarki.txt>   (napisy: strings -n 6 <binarka>)
        python3 -I buduj-wykaz.py scal <plik-wyjsciowy.json>
"""
import csv
import json
import re
import sys
from pathlib import Path

KATALOG = Path(__file__).resolve().parent
INDEKSY = Path("/danaco-server/danaco-config/danaco-code-cli-config/code-cli/walidator-ustawien/indexes")
SPECYFIKACJA = Path("/danaco-server/danaco-projects/danaco-diagnostic/repositories/danaco-diagnostic/diagnostic-config/code-cli-config-variables.json")
NAPISY_BINARKI = Path(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[1] == "fakty" else None
WERSJA = "2.1.301"
SERWERY = ("danaco-server", "danaco-nexus")
KATALOG_PACZEK = KATALOG / "paczki"
KATALOG_ZALECEN = KATALOG / "zalecenia"
POLA_ZALECENIA = ("nazwa", "decyzja", "wartosc", "wartosc_aplikacji", "warstwa", "zakres", "uzasadnienie")
DECYZJE = ("ustawic", "domyslna", "nie_dotyczy", "ustawia_silnik", "zabronione", "do_decyzji")
PREFIKS_CODE_CLI = re.compile(r"^(CLAUDE|ANTHROPIC)_")

POLA_PROFILU = {
    "sklada": "rodzaj składania profilu (prosty albo pełny katalog opcji)",
    "dziedziczy": "profil nadrzędny, z którego pola są dziedziczone",
    "skille": "skille wiedzy dołączane jako plugin miejsca",
    "polecenia": "polecenia właściciela widoczne tylko po ukośniku",
    "bez_skilli": "skille, których Code CLI nie może zgłosić",
    "narzedzia_mcp": "narzędzia MCP dopuszczone w miejscu",
    "mcp_aplikacji": "serwery MCP podawane przez aplikację, dopuszczone dla modelu",
    "mcp_tylko_z_miejsca": "flaga --strict-mcp-config",
    "laczniki_claudeai": "łączniki claude.ai (ENABLE_CLAUDEAI_MCP_SERVERS, disableClaudeAiConnectors)",
    "narzedzia_wbudowane": "lista narzędzi wbudowanych (--tools)",
    "instrukcja_systemowa": "zastąpienie albo dopisanie instrukcji systemowej",
    "instrukcja_przez": "instrukcja przez flagę albo przez hook",
    "podstawa_instrukcji": "plik podstawy instrukcji systemowej",
    "zrodla_ustawien": "źródła ustawień (--setting-sources)",
    "skille_wbudowane": "skille wbudowane w Code CLI",
    "wtyczki_aplikacji": "pluginy dokładane przez aplikację",
    "hooki_pomijane": "hooki serwera pomijane w miejscu",
    "zasady_dla_podagentow": "zasady serwera podawane podagentom",
    "z_polityki_serwera": "klucze przejmowane z polityki zarządzanej serwera",
    "zasady_serwera": "zasady serwera w instrukcji miejsca",
    "ustawienia": "klucze ustawień Code CLI z profilu",
    "zmienne": "zmienne środowiskowe Code CLI z profilu",
    "argumenty": "dodatkowe flagi wywołania",
    "agenci": "agenci Danaco dołączani do pluginu miejsca",
    "agenci_katalog": "katalog definicji agentów",
    "programy": "programy dopuszczone w serwerze danaco-programs",
    "polityka": "polityka zarządzana miejsca",
    "nakladka": "składanie jako nakładka na wywołanie aplikacji",
}
POLA_MIEJSCA = {
    "nazwa": "nazwa miejsca", "rodzaj": "profil rodzaju miejsca", "serwery": "serwery, na których miejsce działa",
    "konto": "konto systemowe sesji", "uruchomienie": "sposób uruchomienia", "wersja": "etap wersji Code CLI (produkcja albo staging; w danych dotychczasowa nazwa przedsionek)",
    "terytorium": "katalogi i jednostki aplikacji miejsca", "konta": "kolejność kont modelu", "pamiec": "pamięć i czas przechowywania sesji",
    "polityka": "polityka zarządzana miejsca", "model": "model główny", "model_zapasowy": "model zapasowy (--fallback-model)",
    "wysilek": "poziom wysiłku", "wysilek_maks": "najwyższy dopuszczalny wysiłek", "limity": "limity tur i kosztu",
    "uprawnienia": "tryb uprawnień", "narzedzia": "narzędzia wbudowane miejsca", "agenci": "podagenci miejsca",
    "reguly": "reguły uprawnień zezwol i zabron", "narzedzia_mcp": "narzędzia MCP miejsca", "maszyny": "dostęp do maszyn wirtualnych",
    "programy": "programy dopuszczone w miejscu", "strumien": "tryb strumieniowy", "tresc": "części instrukcji i dopiski",
    "jednostka_aplikacji": "jednostki systemd aplikacji", "ustawienia": "klucze ustawień miejsca", "zmienne": "zmienne środowiskowe miejsca",
    "wyjatek": "zatwierdzony przez właściciela wyjątek od zasady Code CLI, z powodem (docs/konfiguracja-code-cli.md, rozdz. 13)",
}


def tsv(plik: Path) -> list[dict]:
    with plik.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def napisy_binarki() -> str:
    return NAPISY_BINARKI.read_text(encoding="utf-8", errors="replace") if NAPISY_BINARKI else ""


def stan_serwerow() -> dict:
    return {s: json.loads((KATALOG / f"stan-{s}.json").read_text(encoding="utf-8")) for s in SERWERY}


BRAK = object()


def klucz_kropkowy(dane: dict, nazwa: str):
    """Wartość klucza ustawień, także zagnieżdżonego zapisanego z kropką (`permissions.allow`); BRAK, gdy nie ma."""
    if nazwa in dane:
        return dane[nazwa]
    biezace = dane
    for czesc in nazwa.split("."):
        if not isinstance(biezace, dict) or czesc not in biezace:
            return BRAK
        biezace = biezace[czesc]
    return biezace


def obecne(stan: dict, rodzaj: str, nazwa: str) -> dict:
    """Wartości pozycji w złożonych miejscach i polityce każdego serwera (tylko tam, gdzie pozycja jest ustawiona)."""
    wynik = {}
    for serwer, dane in stan.items():
        wartosci = {}
        polityka = dane["polityka_zarzadzana"]
        if rodzaj == "zmienna" and nazwa in (polityka.get("env") or {}):
            wartosci["polityka_zarzadzana"] = polityka["env"][nazwa]
        if rodzaj == "ustawienie" and klucz_kropkowy(polityka, nazwa) is not BRAK:
            wartosci["polityka_zarzadzana"] = klucz_kropkowy(polityka, nazwa)
        for miejsce, m in dane["miejsca"].items():
            if rodzaj == "zmienna":
                if nazwa in m["zmienne"]:
                    wartosci[miejsce] = m["zmienne"][nazwa]
                elif nazwa in (m["ustawienia"].get("env") or {}):
                    wartosci[miejsce] = m["ustawienia"]["env"][nazwa]
            elif rodzaj == "ustawienie" and klucz_kropkowy(m["ustawienia"], nazwa) is not BRAK:
                wartosci[miejsce] = klucz_kropkowy(m["ustawienia"], nazwa)
            elif rodzaj == "flaga":
                if nazwa in m["flagi"]:
                    wartosci[miejsce] = m["flagi"][nazwa]
                elif nazwa in m["flagi_wymuszone_aplikacji"]:
                    wartosci[miejsce] = m["flagi_wymuszone_aplikacji"][nazwa]
        if wartosci:
            wynik[serwer] = wartosci
    return wynik


def fakty() -> list[dict]:
    napisy = napisy_binarki()
    stan = stan_serwerow()
    specyfikacja = json.loads(SPECYFIKACJA.read_text(encoding="utf-8"))
    ze_specyfikacji = {n: {**z, "kategoria_spec": k}
                       for k, kat in specyfikacja["kategorie"].items() for n, z in kat["zmienne"].items()}
    pozycje: list[dict] = []

    zmienne_indeksu = {w["zmienna"]: w for w in tsv(INDEKSY / "zmienne.tsv")}
    process_env = set(re.findall(r"process\.env\.([A-Z][A-Z0-9_]{3,})", napisy))
    wszystkie = sorted(set(zmienne_indeksu) | set(ze_specyfikacji) | process_env)
    for nazwa in wszystkie:
        wiersz, spec = zmienne_indeksu.get(nazwa, {}), ze_specyfikacji.get(nazwa, {})
        zmienna_code_cli = bool(wiersz or spec or PREFIKS_CODE_CLI.match(nazwa))
        pozycje.append({
            "rodzaj": "zmienna" if zmienna_code_cli else "zmienna_ogolna", "nazwa": nazwa,
            "kategoria": wiersz.get("kategoria") or spec.get("kategoria_spec") or ("spoza-indeksu" if zmienna_code_cli else "ogolne-srodowisko"),
            "typ": spec.get("typ", ""), "domyslna": spec.get("domyslna", ""),
            "w_binarce": nazwa in napisy, "opis_pl": spec.get("opis", ""), "zastosowanie_pl": spec.get("zastosowanie", ""),
            "opis_en": wiersz.get("opis_en", ""), "wersja_w_opisie": wiersz.get("wersja_w_opisie", ""),
            "obecnie": obecne(stan, "zmienna", nazwa),
        })

    for w in tsv(INDEKSY / "ustawienia.tsv"):
        pozycje.append({
            "rodzaj": "ustawienie", "nazwa": w["klucz"], "kategoria": w["kategoria"], "typ": w["typ"], "domyslna": w["domyslnie"],
            "zasieg": w["zasieg"], "min_wersja": w["min_wersja"], "usuniety_w": w["usuniety_w"],
            "w_binarce": w["klucz"] in napisy, "opis_pl": w["co_robi_pl"], "zastosowanie_pl": w["uwaga_pl"],
            "opis_en": w["opis_en"], "nadpisania": w["nadpisania"], "obecnie": obecne(stan, "ustawienie", w["klucz"]),
        })

    for w in tsv(INDEKSY / "flagi-cli.tsv"):
        nazwa = w["flaga"].split()[0].rstrip(",")
        pozycje.append({
            "rodzaj": "flaga", "nazwa": nazwa, "postac": w["flaga"], "kategoria": "flagi-cli", "tylko_p": w["tylko_p"],
            "w_binarce": nazwa in napisy, "opis_en": w["opis_en"], "obecnie": obecne(stan, "flaga", nazwa),
        })

    for w in tsv(INDEKSY / "hooki-zdarzenia.tsv"):
        pozycje.append({"rodzaj": "zdarzenie_hooka", "nazwa": w["zdarzenie"], "kategoria": "hooki", "w_binarce": w["zdarzenie"] in napisy,
                        "opis_pl": w["kiedy"], "zastosowanie_pl": w["uwagi"], "matcher": w["matcher_filtruje"],
                        "blokuje_exit2": w["blokuje_exit2"], "obecnie": {}})
    for w in tsv(INDEKSY / "narzedzia.tsv"):
        pozycje.append({"rodzaj": "narzedzie", "nazwa": w["narzedzie"], "kategoria": "narzedzia-wbudowane", "w_binarce": w["narzedzie"] in napisy,
                        "wymaga_zgody": w["wymaga_zgody"], "opis_en": w["opis_en"], "obecnie": {}})
    for nazwa, opis in POLA_PROFILU.items():
        pozycje.append({"rodzaj": "pole_profilu", "nazwa": nazwa, "kategoria": "profil-rodzaju", "w_binarce": None, "opis_pl": opis, "obecnie": {}})
    for nazwa, opis in POLA_MIEJSCA.items():
        pozycje.append({"rodzaj": "pole_miejsca", "nazwa": nazwa, "kategoria": "plik-miejsca", "w_binarce": None, "opis_pl": opis, "obecnie": {}})
    return pozycje


def paczka_dla(p: dict) -> str:
    """Podział na paczki do opracowania zaleceń (każda paczka to jeden podagent)."""
    if p["rodzaj"] == "zmienna_ogolna":
        return "zmienne-ogolne"
    if p["rodzaj"] == "zmienna":
        k = p["kategoria"]
        if k in ("uwierzytelnianie-i-dostawcy", "telemetria-i-prywatnosc", "siec-proxy-i-niezawodnosc", "aktualizacje-i-instalacja",
                 "diagnostyka-i-logi", "bezpieczenstwo-i-izolacja", "ustawienia-i-zarzadzanie"):
            return "zmienne-dostawcy-siec-telemetria"
        if k in ("model-effort-i-myslenie", "cache-promptu", "kontekst-kompakcja-i-wyjscie", "pamiec-i-claude-md",
                 "instrukcja-i-tozsamosc", "uprawnienia-i-tryby", "hooki", "parametry_api", "modele", "kontekst_modelu",
                 "pamiec", "oznaczenia", "tryby_silnika"):
            return "zmienne-model-kontekst-pamiec"
        if k == "spoza-indeksu":
            return "zmienne-spoza-indeksu"
        return "zmienne-narzedzia-agenci-sesje"
    if p["rodzaj"] == "ustawienie":
        return "ustawienia"
    return "flagi-hooki-narzedzia-pola"


def zapisz_paczki(pozycje: list[dict]) -> None:
    KATALOG_PACZEK.mkdir(exist_ok=True)
    paczki: dict[str, list[dict]] = {}
    for p in pozycje:
        paczki.setdefault(paczka_dla(p), []).append(p)
    for nazwa, lista in paczki.items():
        (KATALOG_PACZEK / f"{nazwa}.json").write_text(json.dumps(lista, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{nazwa}: {len(lista)}")


def wczytaj_zalecenia() -> tuple[dict, list[str]]:
    """Zalecenia z plików TSV: klucz (paczka, nazwa) → lista wierszy w kolejności pliku. Ta sama nazwa może wystąpić
    w paczce kilka razy (np. `zmienne` jako pole profilu i pole miejsca); wtedy n-ty wiersz pliku odpowiada n-tej pozycji
    paczki o tej nazwie, bo pliki zaleceń zachowują kolejność paczek."""
    zalecenia: dict[tuple[str, str], list[dict]] = {}
    bledy: list[str] = []
    for plik in sorted(KATALOG_ZALECEN.glob("*.tsv")):
        for numer, w in enumerate(tsv(plik), start=2):
            if w.get("decyzja") not in DECYZJE:
                bledy.append(f"{plik.name}:{numer} {w.get('nazwa')}: nieznana decyzja {w.get('decyzja')!r}")
            zalecenia.setdefault((plik.stem, w["nazwa"]), []).append(
                {k: (w.get(k) or "").strip() for k in POLA_ZALECENIA if k != "nazwa"})
    return zalecenia, bledy


def scal(cel: Path) -> None:
    pozycje = [p for nazwa in sorted(KATALOG_PACZEK.glob("*.json")) for p in json.loads(nazwa.read_text(encoding="utf-8"))]
    zalecenia, bledy = wczytaj_zalecenia()
    brak = []
    for p in pozycje:
        kolejka = zalecenia.get((paczka_dla(p), p["nazwa"])) or []
        z = kolejka.pop(0) if kolejka else None
        if z is None:
            brak.append(f"{paczka_dla(p)}: {p['rodzaj']} {p['nazwa']}")
        p["zalecenie"] = z
    for (paczka, nazwa), reszta in zalecenia.items():
        bledy += [f"{paczka}: nadmiarowy wiersz zalecenia {nazwa}" for _ in reszta]
    liczby: dict[str, int] = {}
    for p in pozycje:
        liczby[p["rodzaj"]] = liczby.get(p["rodzaj"], 0) + 1
    decyzje: dict[str, int] = {}
    for p in pozycje:
        d = (p["zalecenie"] or {}).get("decyzja", "brak")
        decyzje[d] = decyzje.get(d, 0) + 1
    wykaz = {
        "opis": "Pełny wykaz konfiguracji Code CLI dla serwerów Danaco: zmienne środowiskowe, klucze ustawień, flagi, "
                "zdarzenia hooków, narzędzia oraz pola profilu i miejsca. Każda pozycja ma fakty z indeksów walidatora i binarki, "
                "obecne wartości na obu serwerach i zalecenie Danaco.",
        "wersja_silnika": WERSJA,
        "serwery": list(SERWERY),
        "decyzje": {
            "ustawic": "ustawić wartość z pola wartosc w podanej warstwie",
            "domyslna": "zostawić domyślną wartość Code CLI (nie ustawiać)",
            "nie_dotyczy": "nie dotyczy serwerów Danaco (inny dostawca, inna platforma, CI)",
            "ustawia_silnik": "ustawia Code CLI albo launcher w czasie działania; nie ustawiać ręcznie",
            "zabronione": "nie wolno ustawiać (psuje sesje albo bezpieczeństwo)",
            "do_decyzji": "wymaga decyzji właściciela",
        },
        "liczby": {"rodzaje": liczby, "decyzje": decyzje},
        "pozycje": pozycje,
    }
    cel.write_text(json.dumps(wykaz, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"zapisano {cel}: {len(pozycje)} pozycji; rodzaje {liczby}; decyzje {decyzje}")
    for b in bledy + [f"brak zalecenia: {x}" for x in brak]:
        print(b, file=sys.stderr)


if __name__ == "__main__":
    if sys.argv[1] == "fakty":
        zapisz_paczki(fakty())
    elif sys.argv[1] == "scal":
        scal(Path(sys.argv[2]))
