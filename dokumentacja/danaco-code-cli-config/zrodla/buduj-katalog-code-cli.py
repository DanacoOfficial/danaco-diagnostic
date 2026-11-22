# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Katalog Code CLI dla panelu Danaco Config i walidatora składania: `danaco-code-cli-config/opcje/code-cli.json`.

Każda pozycja wykazu dostaje: plik konfiguracji miejsca i ścieżkę w nim (schemat `schemat-konfiguracji-miejsca.md`), typ i
dopuszczalne wartości dla panelu, prosty opis, blokadę pozycji zabronionych i wartości startowe dla miejsc właściciela
i aplikacji. Wartości startowe: wybór właściciela (plik wyborów ze strony), a gdy go nie ma — zalecenie z wykazu.
Nazw pól `id`, `rodzaj`, `nazwa`, `plik`, `sciezka`, `zabronione`, `zakazane_wartosci` używa walidator składania (sesja 2e61e2b8):
zmiana tylko po uzgodnieniu. Wynik JSON na stdout.

Dodatkowe wejścia (w tym katalogu): `powody-blokad.tsv` (powody blokad prostym językiem; nadpisują uzasadnienie zalecenia)
oraz stałe `POZYCJE_DANACO`, `HOOKI_STARTOWE` w tym pliku (pozycje i wartości startowe Danaco, których nie ma w wykazie).

Użycie: python3 -I buduj-katalog-code-cli.py <wykaz.json> <wybory-wlasciciela.json> [<release-rules.json>] > code-cli.json
Pola `plik` i `sciezka` wskazują pliki obecnego układu kont, a wersja (`code_cli_version`) pochodzi ze zmiennej DANACO_CODE_CLI_VERSION_FREEZE.
"""
import csv
import importlib.util
import json
import re
import sys
from pathlib import Path

KATALOG = Path(__file__).resolve().parent
sys.path.insert(0, str(KATALOG.parents[2] / "app"))
from danaco_diagnostic import config_account_files as PLIKI_KONT  # noqa: E402
# Jedyne źródło wersji Code CLI: funkcja `code_cli_version` programu `build_variables.py` repozytorium danaco-config (czyta zmienną
# DANACO_CODE_CLI_VERSION_FREEZE z zasad wydań; trzeci argument generatora wskazuje inny plik zasad wydań).
BUILD_VARIABLES = tuple(Path(f"/{s}/danaco-config/danaco-code-cli-config/variables/build_variables.py") for s in ("danaco-nexus", "danaco-server"))


def code_cli_version(plik: Path | None = None) -> str:
    """Wersja Code CLI z `build_variables.code_cli_version`; brak pliku, null albo wartość spoza X.Y.Z kończy generator błędem."""
    source = next((p for p in BUILD_VARIABLES if p.is_file()), BUILD_VARIABLES[0])
    spec = importlib.util.spec_from_file_location("build_variables", source)
    if spec is None or spec.loader is None:
        raise SystemExit(f"{source}: nie można wczytać programu wykazu zmiennych")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    try:
        return module.code_cli_version(plik)
    except module.VersionError as error:
        raise SystemExit(str(error)) from None
FORMAT = 1
BEZ_WARTOSCI = ("", "brak", "—", "-", "(nie ustawiać)")

# Pozycje wyliczane przez składanie z innych plików (uzgodnione z sesją 2e61e2b8, schemat-konfiguracji-miejsca.md).
WYLICZANE = {
    ("zmienna", "ENABLE_CLAUDEAI_MCP_SERVERS"): ("narzedzia.json", "laczniki_claudeai"),
    ("zmienna", "CLAUDE_CODE_DISABLE_BUNDLED_SKILLS"): ("skille.json", "skille_wbudowane"),
    ("zmienna", "DANACO_SKIPPED_HOOKS"): ("hooki.json", "pomijane"),
    ("zmienna", "DANACO_PROFILE"): ("profile.json", "(identyfikator miejsca)"),
    ("zmienna", "ANTHROPIC_MODEL"): ("profile.json", "model"),
    ("zmienna", "CLAUDE_CODE_EFFORT_LEVEL"): ("profile.json", "wysilek"),
    ("ustawienie", "model"): ("profile.json", "model"),
    ("ustawienie", "effortLevel"): ("profile.json", "wysilek"),
    ("ustawienie", "cleanupPeriodDays"): ("profile.json", "pamiec.dni"),
    ("ustawienie", "autoMemoryEnabled"): ("profile.json", "pamiec.automatyczna"),
    ("ustawienie", "disableBundledSkills"): ("skille.json", "skille_wbudowane"),
    ("ustawienie", "disableClaudeAiConnectors"): ("narzedzia.json", "laczniki_claudeai"),
    ("ustawienie", "enabledPlugins"): ("skille.json", "skille"),
    ("ustawienie", "hooks"): ("hooki.json", "dodatkowe"),
    ("ustawienie", "env"): ("zmienne.json", "ustaw"),
    ("flaga", "--model"): ("profile.json", "model"),
    ("flaga", "--effort"): ("profile.json", "wysilek"),
    ("flaga", "--max-turns"): ("profile.json", "limity.tury"),
    ("flaga", "--system-prompt-file"): ("instrukcja.json", "podstawa"),
    ("flaga", "--append-system-prompt-file"): ("instrukcja.json", "podstawa"),
    ("flaga", "--system-prompt"): ("instrukcja.json", "podstawa"),
    ("flaga", "--append-system-prompt"): ("instrukcja.json", "dopisek_wlasciciela"),
    ("flaga", "--append-subagent-system-prompt"): ("instrukcja.json", "dla_podagentow"),
    ("flaga", "--append-subagent-system-prompt-file"): ("instrukcja.json", "dla_podagentow"),
    ("flaga", "--settings"): ("ustawienia.json", "(cały plik)"),
    ("flaga", "--mcp-config"): ("narzedzia.json", "mcp"),
    ("flaga", "--strict-mcp-config"): ("narzedzia.json", "mcp_tylko_z_miejsca"),
    ("flaga", "--plugin-dir"): ("skille.json", "skille"),
    ("flaga", "--add-dir"): ("skille.json", "polecenia"),
    ("flaga", "--agents"): ("skille.json", "agenci"),
    ("flaga", "--tools"): ("narzedzia.json", "wbudowane"),
    ("flaga", "--allowedTools"): ("narzedzia.json", "wbudowane"),
    ("flaga", "--disallowedTools"): ("narzedzia.json", "wbudowane"),
    ("flaga", "--setting-sources"): ("profile.json", "zrodla_ustawien"),
    ("flaga", "--permission-mode"): ("ustawienia.json", "permissions.defaultMode"),
    ("flaga", "--dangerously-skip-permissions"): ("ustawienia.json", "permissions.defaultMode"),
    ("flaga", "--allow-dangerously-skip-permissions"): ("ustawienia.json", "permissions.defaultMode"),
}
POLA_MIEJSCA = {
    "nazwa": ("profile.json", "nazwa"), "rodzaj": ("profile.json", "szablon"), "serwery": ("profile.json", "serwery"),
    "konto": ("profile.json", "konto"), "uruchomienie": ("profile.json", "uruchomienie"), "wersja": ("profile.json", "wersja"),
    "terytorium": ("profile.json", "terytorium"), "konta": ("profile.json", "konta_modelu"), "pamiec": ("profile.json", "pamiec"),
    "polityka": ("hooki.json", "z_polityki_serwera"), "model": ("profile.json", "model"), "model_zapasowy": ("flagi.json", "ustaw.--fallback-model"),
    "wysilek": ("profile.json", "wysilek"), "wysilek_maks": ("ustawienia.json", "maxEffortLevel"), "limity": ("profile.json", "limity"),
    "uprawnienia": ("ustawienia.json", "permissions.defaultMode"), "narzedzia": ("narzedzia.json", "wbudowane"),
    "agenci": ("skille.json", "agenci"), "reguly": ("ustawienia.json", "permissions"), "narzedzia_mcp": ("narzedzia.json", "mcp"),
    "maszyny": ("profile.json", "terytorium"), "programy": ("narzedzia.json", "programy"), "strumien": ("flagi.json", "ustaw"),
    "tresc": ("instrukcja.json", "podstawa"), "jednostka_aplikacji": ("profile.json", "jednostka"),
    "ustawienia": ("ustawienia.json", "(cały plik)"), "zmienne": ("zmienne.json", "ustaw"), "wyjatek": ("profile.json", "wyjatek"),
}
POLA_PROFILU = {
    "sklada": ("-", "(szablon)"), "dziedziczy": ("-", "(szablon)"), "skille": ("skille.json", "skille"), "polecenia": ("skille.json", "polecenia"),
    "bez_skilli": ("skille.json", "bez_skilli"), "narzedzia_mcp": ("narzedzia.json", "mcp"), "mcp_aplikacji": ("narzedzia.json", "mcp_aplikacji"),
    "mcp_tylko_z_miejsca": ("narzedzia.json", "mcp_tylko_z_miejsca"), "laczniki_claudeai": ("narzedzia.json", "laczniki_claudeai"),
    "narzedzia_wbudowane": ("narzedzia.json", "wbudowane"), "instrukcja_systemowa": ("instrukcja.json", "sposob"),
    "instrukcja_przez": ("instrukcja.json", "przez"), "podstawa_instrukcji": ("instrukcja.json", "podstawa"),
    "zrodla_ustawien": ("profile.json", "zrodla_ustawien"), "skille_wbudowane": ("skille.json", "skille_wbudowane"),
    "wtyczki_aplikacji": ("skille.json", "wtyczki_aplikacji"), "hooki_pomijane": ("hooki.json", "pomijane"),
    "zasady_dla_podagentow": ("instrukcja.json", "dla_podagentow"), "z_polityki_serwera": ("hooki.json", "z_polityki_serwera"),
    "zasady_serwera": ("instrukcja.json", "bloki"), "ustawienia": ("ustawienia.json", "(cały plik)"), "zmienne": ("zmienne.json", "ustaw"),
    "argumenty": ("flagi.json", "ustaw"), "agenci": ("skille.json", "agenci"), "agenci_katalog": ("skille.json", "agenci"),
    "programy": ("narzedzia.json", "programy"), "polityka": ("hooki.json", "z_polityki_serwera"), "nakladka": ("-", "(szablon)"),
}
OPISOWE = re.compile(r"ustawiane wyborem|różne|rozne|dla roznych|dla różnych", re.IGNORECASE)
# Uwaga właściciela opisująca zamiar („domyślnie: …”), a nie wartość pozycji.
OPIS_ZAMIARU = re.compile(r"^\s*(domyslnie|domyślnie|automatycznie)\b", re.IGNORECASE)
GRUPA_DANACO = "pola-danaco"
TYTULY_GRUP = {"tryby_silnika": "Tryby Code CLI", GRUPA_DANACO: "Pola i zmienne Danaco"}
# Wartości startowe zdarzeń hooków (K-05, D-56, D-60): dotyczą wyłącznie sesji właściciela; reszta hooków przychodzi z polityki serwera.
HOOKI_STARTOWE = {
    "PermissionRequest": [{"matcher": "", "polecenie": "/usr/local/sbin/danaco-zgoda-hook", "limit_s": 5}],
    "CwdChanged": [{"matcher": "", "polecenie": "/usr/local/sbin/danaco-katalog-hook", "limit_s": 5}],
    "PostToolUseFailure": [{"matcher": "^Bash$", "polecenie": "/usr/local/sbin/danaco-jednokrotne-testy-hook po-bledzie", "limit_s": 15}],
}
# Pozycje ustawialne, których nie ma w wykazie Code CLI, a występują w plikach miejsc (zmienne i pola Danaco).
# (rodzaj, nazwa, plik, ścieżka, wyliczana, typ, co robi, polecam, dlaczego, start sesji właściciela, start aplikacji)
POZYCJE_DANACO = (
    ("zmienna", "DANACO_WORK_DEFAULT_LOCKS", "zmienne.json", "ustaw.DANACO_WORK_DEFAULT_LOCKS", False, {"typ": "tekst"},
     "Wybiera, które blokady pracy masowej guard serwera włącza na początku sesji: czekanie (sleep), kopie zapasowe (kopie) i zmiany wielu plików jednym poleceniem (masowe).",
     "Zostawić: sleep,kopie,masowe", "Taki jest standard serwerów. Blokady można w sesji zdjąć poleceniem właściciela.", "sleep,kopie,masowe", "sleep,kopie,masowe"),
    ("zmienna", "DANACO_WORK_NO_CONTEXT", "zmienne.json", "ustaw.DANACO_WORK_NO_CONTEXT", False, {"typ": "wybor", "wartosci": ["0", "1"]},
     "Gdy ustawiona na 1, guard trybów pracy nie dopisuje na początku sesji opisu włączonych trybów.",
     "W sesjach właściciela i w aplikacjach z własną instrukcją: 1", "Opis trybów jest potrzebny tylko tam, gdzie model ma go znać; aplikacje i sesje właściciela mają własne zasady.", "1", None),
    ("zmienna", "DANACO_NO_MANAGED_POLICY", "zmienne.json", "ustaw.DANACO_NO_MANAGED_POLICY", False, {"typ": "wybor", "wartosci": ["0", "1"]},
     "Gdy ustawiona na 1, sesja właściciela startuje z ukrytą polityką zarządzaną dostawcy modelu z katalogu /etc/claude-code; obowiązuje wtedy polityka miejsca.",
     "W sesjach właściciela: 1", "Sesje właściciela mają własne guardy i ustawienia z miejsca, więc polityka dostawcy nie jest im potrzebna.", "1", None),
    ("zmienna", "DANACO_SKIPPED_HOOKS", "hooki.json", "pomijane", True, {"typ": "tekst"},
     "Lista guardów serwera, które w tym miejscu są pominięte.", "Nie ruszać — wylicza ją składanie z pola „pomijane”", "Wartość tworzy składanie miejsca.", None, None),
    ("zmienna", "DANACO_PROFILE", "profile.json", "(identyfikator miejsca)", True, {"typ": "tekst"},
     "Nazwa miejsca (projekt/miejsce), którą guardy serwera czytają ze środowiska sesji.", "Nie ruszać — nadaje ją składanie", "Wartość tworzy składanie miejsca.", None, None),
    ("pole_miejsca", "opis", "profile.json", "opis", False, {"typ": "tekst"},
     "Krótki opis miejsca pokazywany w panelu.", "Opisać w jednym–dwóch zdaniach, do czego służy miejsce", "Opis pomaga odróżnić miejsca; nie wpływa na działanie sesji.", None, None),
    ("pole_miejsca", "izolacja_bwrap", "profile.json", "izolacja.bwrap", False, {"typ": "logiczny"},
     "Uruchamia Code CLI w sandboxie systemu (bwrap) z własnymi zasadami widoczności katalogów.",
     "W aplikacjach i usługach: wyłączone; w sesjach właściciela: według izolacji miejsca", "Sandbox ogranicza sesję, ale w usługach izolację zapewnia jednostka systemowa.", None, None),
    ("pole_miejsca", "izolacja_ukryj_polityke_anthropic", "profile.json", "izolacja.ukryj_polityke_anthropic", False, {"typ": "logiczny"},
     "Ukrywa przed sesją politykę zarządzaną dostawcy modelu z katalogu /etc/claude-code, żeby obowiązywały tylko ustawienia miejsca.",
     "W sesjach właściciela i usługach z własną polityką: włączone", "Zmiana tego pola zmienia, jakie zasady widzi sesja. Wyłączenie jest operacją o wysokim ryzyku.", "true", "true"),
    ("pole_miejsca", "limity_tury", "profile.json", "limity.tury", False, {"typ": "liczba", "min": 1, "max": 100000},
     "Największa liczba tur (kroków modelu) w jednym wywołaniu.", "Sesje właściciela: 1000; aplikacje: 100", "Limit chroni przed pętlą bez końca. W miejscach, gdzie aplikacja sama podaje flagi, wartość nie ma skutku.", "1000", "100"),
    ("pole_miejsca", "limity_czas_s", "profile.json", "limity.czas_s", False, {"typ": "liczba", "min": 0, "max": 86400},
     "Najdłuższy dozwolony czas jednego wywołania w sekundach.", "Ustawić według potrzeb miejsca; 0 = bez limitu", "Limit zabezpiecza przed zawieszonym wywołaniem.", None, None),
    ("pole_miejsca", "limity_podagenci_rownolegle", "profile.json", "limity.podagenci_rownolegle", False, {"typ": "liczba", "min": 0, "max": 100},
     "Ile pomocników (podagentów) może pracować równocześnie w jednej sesji.", "Zostawić domyślną wartość miejsca", "Zbyt wiele równoległych pomocników szybko zużywa limit konta.", None, None),
    ("pole_miejsca", "flagi_usun_z_aplikacji", "flagi.json", "usun_z_aplikacji", False, {"typ": "json", "opis_wartosci": "obiekt: flaga → przedrostek wartości do wycięcia albo true"},
     "Lista flag, które dokłada aplikacja, a nakładka ma je wyciąć z wywołania.", "Wpisywać tylko flagi, które aplikacja dokłada wbrew ustawieniom miejsca", "Dzięki temu ustawienia miejsca wygrywają z domyślnymi flagami aplikacji.", None, None),
    ("pole_miejsca", "zmienne_usun", "zmienne.json", "usun", False, {"typ": "json", "opis_wartosci": "lista nazw zmiennych do usunięcia ze środowiska"},
     "Lista zmiennych odziedziczonych ze środowiska procesu, które nakładka ma usunąć przed startem Code CLI.", "Wpisywać tylko zmienne, które aplikacja lub usługa podaje niepotrzebnie", "Chroni sesję przed przypadkowymi ustawieniami z zewnątrz.", None, None),
    ("pole_miejsca", "agenci_wbudowani", "skille.json", "agenci_wbudowani", False, {"typ": "logiczny"},
     "Włącza albo wyłącza wbudowanych agentów dostawcy modelu w tym miejscu.", "Wyłączyć tam, gdzie mają działać wyłącznie agenci Danaco", "Wbudowani agenci mają własne zasady, spoza Danaco.", None, None),
    ("pole_miejsca", "dopisek_wlasciciela", "instrukcja.json", "dopisek_wlasciciela", False, {"typ": "tekst", "wielowierszowy": True},
     "Własny fragment instrukcji dopisywany przez właściciela na końcu instrukcji miejsca.", "Wpisać tylko to, co ma dotyczyć wyłącznie tego miejsca", "Dopisek jest częścią instrukcji składanej dla miejsca; treść zatwierdza właściciel.", None, None),
)
MODELE = ["claude-opus-5-5", "claude-opus-4-8", "claude-sonnet-5-5", "claude-sonnet-5", "claude-haiku-5-5"]
# Pozycje z listą dozwolonych wartości w panelu (wybór z listy zamiast wpisywania tekstu).
TYPY_WYBORU = {
    "pole_miejsca:uruchomienie": ["aplikacja", "terminal", "usluga", "wsadowe", "sesja-wlasciciela", "aplikacja-cli"],
    "pole_miejsca:wersja": ["produkcja", "przedsionek"],
    "pole_miejsca:wysilek": ["low", "medium", "high", "max"],
    "pole_miejsca:model": MODELE,
    "zmienna:CLAUDE_CODE_SUBAGENT_MODEL": ["inherit", "sonnet", "opus", "haiku", *MODELE],
}
DOPISKI_OPISU = {
    "ustawienie:attribution": " To jedyne miejsce, w którym ustawiasz nazwę i adres e-mail podpisu Danaco; nie są wpisane w kodzie składania ani nakładki (D-35).",
    "zmienna:CLAUDE_CONFIG_DIR": " Znacznik <katalog konfiguracji miejsca> w pliku miejsca oznacza, że katalog podaje aplikacja przy uruchomieniu.",
    "zmienna:CLAUDE_CODE_PROJECT_DIR_NAME": " Nazwę katalogu projektu wylicza składanie miejsca z nazwy projektu i miejsca.",
}
ZAMIANY_POJEC = (
    (re.compile(r"(?<!zdalnym )\buruchamiaczu\b"), "nakładce Code CLI"),
    (re.compile(r"\buruchamiacza\b"), "nakładki Code CLI"),
    (re.compile(r"(?<!zdalnym )\b[Uu]ruchamiacz\b"), "nakładka Code CLI"),
    (re.compile(r"skrypty strażników"), "skrypty guardów serwera"),
)


def modul_wykazu():
    spec = importlib.util.spec_from_file_location("buduj_wykaz", KATALOG / "buduj-wykaz.py")
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


NAZWA_CODE_CLI = re.compile(r"\b(?:[Ss]ilnik(?:a|owi|iem|u)?|[Pp]rogram(?:u|owi|em|ie)?)\b")


def po_imieniu(tekst: str) -> str:
    """Polecenie właściciela z 11.10.2026: w tekstach widocznych dla właściciela zamiast dawnej nazwy i słowa „program” w liczbie
    pojedynczej (czyli Code CLI) ma stać „Code CLI”.
    Liczba mnoga („programy”, „programów”) to programy Danaco i zostaje. Dawny uruchamiacz (do usunięcia, D-13/D-19) to dziś
    nakładka Code CLI; „zdalny uruchamiacz” dostawcy modelu zostaje."""
    tekst = NAZWA_CODE_CLI.sub("Code CLI", tekst or "")
    for wzor, zamiennik in ZAMIANY_POJEC:
        tekst = wzor.sub(zamiennik, tekst)
    return tekst


def powody_blokad() -> dict:
    """Powody blokad prostym językiem (`powody-blokad.tsv`: id, powod); nadpisują uzasadnienie zalecenia."""
    plik = KATALOG / "powody-blokad.tsv"
    if not plik.is_file():
        return {}
    with plik.open(encoding="utf-8", newline="") as f:
        return {w["id"]: w["powod"].strip() for w in csv.DictReader(f, delimiter="\t") if w.get("id") and w.get("powod")}


def powod_nieedytowalnej(pozycja: dict) -> str:
    """Prosty powód dla pozycji, której nie ustawia się w pliku miejsca (wyliczana, ustawiana przez Code CLI, dawny szablon)."""
    if pozycja["wyliczana"]:
        return f"Tej wartości nie ustawiasz tutaj: wylicza ją składanie miejsca z pola „{pozycja['sciezka']}” (plik {pozycja['plik']})."
    if pozycja["decyzja"] == "ustawia_silnik":
        return "Code CLI ustawia to sam w czasie pracy; nie wpisuje się tego w miejscu."
    return "To pole dawnego szablonu profilu; w układzie miejsc nie ma dla niego osobnego pliku."


def tekst_wartosci(wartosc):
    """Wartość startowa flagi logicznej: słowne „tak”/„nie” jako true/false."""
    if isinstance(wartosc, str) and wartosc.strip().lower() in ("tak", "true"):
        return True
    if isinstance(wartosc, str) and wartosc.strip().lower() in ("nie", "false"):
        return False
    return wartosc


def tytuly_grup() -> dict:
    """Polskie tytuły grup (te same co na stronie wyboru właściciela)."""
    spec = importlib.util.spec_from_file_location("buduj_strone_wyboru", KATALOG / "buduj-strone-wyboru.py")
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul.KATEGORIE


def proste_opisy() -> dict:
    opisy: dict = {}
    for plik in sorted((KATALOG / "proste-opisy").glob("*.tsv")):
        with plik.open(encoding="utf-8", newline="") as f:
            for w in csv.DictReader(f, delimiter="\t"):
                opisy.setdefault((plik.stem, w["nazwa"]), []).append(w)
    return opisy


def plik_i_sciezka(p: dict) -> tuple[str, str, bool]:
    """(plik, ścieżka, wyliczana) — gdzie pozycja żyje w konfiguracji miejsca."""
    klucz = ("zmienna" if p["rodzaj"] == "zmienna_ogolna" else p["rodzaj"], p["nazwa"])
    if klucz in WYLICZANE:
        plik, sciezka = WYLICZANE[klucz]
        return plik, sciezka, True
    if p["rodzaj"] in ("zmienna", "zmienna_ogolna"):
        return "zmienne.json", f"ustaw.{p['nazwa']}", False
    if p["rodzaj"] == "ustawienie":
        return "ustawienia.json", p["nazwa"], False
    if p["rodzaj"] == "flaga":
        return "flagi.json", f"ustaw.{p['nazwa']}", False
    if p["rodzaj"] == "narzedzie":
        return "narzedzia.json", "wbudowane", False
    if p["rodzaj"] == "zdarzenie_hooka":
        return "hooki.json", f"dodatkowe.{p['nazwa']}", False
    if p["rodzaj"] == "pole_miejsca":
        plik, sciezka = POLA_MIEJSCA.get(p["nazwa"], ("profile.json", p["nazwa"]))
        return plik, sciezka, False
    plik, sciezka = POLA_PROFILU.get(p["nazwa"], ("-", "(szablon)"))
    return plik, sciezka, False


def typ_i_wartosci(p: dict, zakres: str) -> dict:
    """Typ pola w panelu i lista wartości albo granice; zmienne zawsze zapisuje się tekstem."""
    if p["rodzaj"] == "narzedzie":
        return {"typ": "logiczny", "znaczenie": {"true": "dostępne", "false": "wyłączone"}}
    if p["rodzaj"] == "zdarzenie_hooka":
        return {"typ": "json", "opis_wartosci": "lista {matcher, polecenie, limit_s}; polecenia z /usr/local/sbin albo z repozytorium danaco-server-config"}
    if p["rodzaj"] in ("pole_miejsca", "pole_profilu"):
        return {"typ": "json"}
    goly = zakres.strip().strip("`")
    wybor = re.fullmatch(r"[A-Za-z0-9_.:/@-]+(\|[A-Za-z0-9_.:/@-]+)+", goly)
    if wybor:
        return {"typ": "wybor", "wartosci": goly.split("|")}
    liczby = [int(x.replace(" ", "")) for x in re.findall(r"\d[\d ]*\d|\d", goly)]
    if re.search(r"liczb|ms\b|sekund|minut|bajt|tokenów|znaków", goly, re.IGNORECASE) and len(liczby) >= 2:
        return {"typ": "liczba", "min": min(liczby), "max": max(liczby)}
    if p["rodzaj"] == "ustawienie":
        typ = (p.get("typ") or "").lower()
        if typ.startswith("boolean") or goly in ("true|false", "false|true"):
            return {"typ": "logiczny"}
        if typ.startswith(("number", "integer")):
            return {"typ": "liczba", "min": 0, "max": 10**9}
        if typ.startswith(("object", "array")) or "json" in goly.lower():
            return {"typ": "json"}
        return {"typ": "tekst"}
    if p["rodzaj"] == "flaga":
        return {"typ": "logiczny"} if goly.lower() in ("", "brak wartości", "flaga bez wartości", "tak|nie") else {"typ": "tekst"}
    return {"typ": "tekst"}


def wartosc_startowa(rodzaj: str, z: dict, wybor: dict | None, wlasciciela: bool) -> tuple[object, str]:
    """(wartość, źródło) — wybór właściciela, a bez niego (albo przy opisowym „ustawiane w panelu”) zalecenie z wykazu."""
    if wybor and wybor.get("wybor") == "domyslna":
        return None, "wybor_wlasciciela"
    if wybor and wybor.get("wybor") == "wlasna":
        wlasna = (wybor.get("wartosc_wlasciciela") if wlasciciela else (wybor.get("wartosc_aplikacji") or wybor.get("wartosc_wlasciciela"))) or ""
        if not wlasna and wybor.get("uwagi", "").strip().lower() in ("dodac", "dodać", "dodać ta funkcje", "dodać tę funkcję", "dodac ta funkcje", "ustawic", "ustawić"):
            wlasna = "dodac"
        if wlasna and not OPISOWE.search(wlasna):
            if rodzaj == "narzedzie":
                return wlasna.strip().lower() in ("tak", "true", "1", "dostępne"), "wybor_wlasciciela"
            if wlasna.strip().lower() in ("dodac", "dodać", "tak", "wlaczyc", "włączyć"):
                # Słowne „dodać/tak” przy przełączniku oznacza włączenie; dla flag — flaga obecna.
                return (True if rodzaj == "flaga" else "1"), "wybor_wlasciciela"
            return wlasna.strip(), "wybor_wlasciciela"
    zrodlo = "wybor_wlasciciela" if wybor and wybor.get("wybor") == "zgoda" else "zalecenie"
    if z.get("decyzja") not in ("ustawic", "do_decyzji"):
        if rodzaj == "narzedzie":
            return z.get("decyzja") != "zabronione", zrodlo
        return None, zrodlo
    wartosc = z.get("wartosc", "")
    aplikacji = z.get("wartosc_aplikacji", "")
    if not wlasciciela:
        if aplikacji == "(nie ustawiać)":
            return None, zrodlo
        if aplikacji not in BEZ_WARTOSCI:
            wartosc = aplikacji
    if wartosc in BEZ_WARTOSCI or wartosc.startswith("wg ") or " (" in wartosc:
        return None, zrodlo
    if rodzaj == "narzedzie":
        return wartosc.lower() not in ("niedostępne", "nie", "false"), zrodlo
    return wartosc, zrodlo


def zakazane_wartosci(p: dict) -> list[dict]:
    if p["nazwa"] == "CLAUDE_CODE_EXTRA_BODY":
        return [{"opis": "Pole „system” zastępuje blok tożsamości; API odrzuca wtedy zapytania (429) i sesje nie startują.",
                 "wzorzec_json_klucz": "system"}]
    if p["nazwa"] == "NODE_TLS_REJECT_UNAUTHORIZED":
        return [{"opis": "Wartość 0 wyłącza weryfikację TLS połączenia z hasłem logowania.", "rowna": "0"}]
    return []


def main() -> None:
    wykaz = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    wybory = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))["wybory"]
    modul = modul_wykazu()
    zalecenia, _ = modul.wczytaj_zalecenia()
    opisy = proste_opisy()
    POWODY = powody_blokad()
    pozycje = []
    for p in wykaz["pozycje"]:
        klucz = (modul.paczka_dla(p), p["nazwa"])
        kolejka = zalecenia.get(klucz) or []
        z = kolejka.pop(0) if kolejka else (p.get("zalecenie") or {})
        kolejka_opisu = opisy.get(klucz) or []
        opis = kolejka_opisu.pop(0) if kolejka_opisu else {}
        identyfikator = f"{p['rodzaj']}:{p['nazwa']}"
        wybor = wybory.get(identyfikator)
        plik, sciezka, wyliczana = plik_i_sciezka(p)
        start_wl, zrodlo_wl = wartosc_startowa(p["rodzaj"], z, wybor, True)
        start_apl, zrodlo_apl = wartosc_startowa(p["rodzaj"], z, wybor, False)
        if p["nazwa"] == "PATH":
            # PATH prowadzą pliki kont (konta/<konto>/ustawienia-<serwer>.json); zalecenie zawierało dawne claude-code/bin.
            start_wl = start_apl = None
            zrodlo_wl = zrodlo_apl = "zalecenie"
        if z.get("decyzja") == "do_decyzji":
            # Pozycja czeka na decyzję właściciela: bez jego wyboru nie dostaje wartości startowej.
            if zrodlo_wl != "wybor_wlasciciela":
                start_wl = None
            if zrodlo_apl != "wybor_wlasciciela":
                start_apl = None
        if p["nazwa"] == "CLAUDE_CODE_ENABLE_TASKS":
            # Właściciel włączył narzędzia Task* (TaskCreate, TaskList…); wartość 0 przełączałaby na TodoWrite i je wyłączała.
            start_wl = start_apl = None
            zrodlo_wl = zrodlo_apl = "wybor_wlasciciela"
        if p["nazwa"] == "CLAUDE_CODE_COORDINATOR_EXTRA_TOOLS":
            # Uwaga właściciela „dodać tę funkcję” to zamiar, nie wartość: zmienna przyjmuje listę JSON narzędzi.
            start_wl = start_apl = None
        if z.get("decyzja") == "ustawia_silnik":
            # Code CLI ustawia to sam (np. narzędzia ListMcpResourcesTool i SubagentHandback dokłada sam; wpisane na listę
            # --tools psują próbę złożenia miejsca) — bez wartości startowej, także przy wyborze właściciela.
            start_wl = start_apl = None
        if p["rodzaj"] in ("zdarzenie_hooka", "pole_profilu", "pole_miejsca"):
            # Hooki Danaco przychodzą z polityki serwera (hooki.json z_polityki_serwera), a pola profilu i miejsca są
            # strukturą plików — ich wartości startowe wyznaczają pozycje szczegółowe, nie całe pole.
            start_wl = start_apl = None
        if p["rodzaj"] == "zdarzenie_hooka" and p["nazwa"] in HOOKI_STARTOWE:
            # Hooki z punktu I-12 dodaje sesjom właściciela `hooki.json` (dodatkowe); start jest listą w zapisie JSON.
            start_wl = json.dumps(HOOKI_STARTOWE[p["nazwa"]], ensure_ascii=False, separators=(",", ":"))
        if p["rodzaj"] == "ustawienie" and p["nazwa"] in ("permissions", "permissions.allow"):
            # Reguły serwerów MCP (`mcp__…`) wylicza składanie z narzedzia.json (pole mcp), a walidator składania odrzuca je
            # w ustawienia.json; start z takimi regułami kończyłby zapis z panelu odmową, więc pozycja zostaje bez startu.
            start_wl = None if isinstance(start_wl, str) and "mcp__" in start_wl else start_wl
            start_apl = None if isinstance(start_apl, str) and "mcp__" in start_apl else start_apl
        for kierunek in ("wlasciciel", "aplikacje"):
            # Uwaga właściciela opisująca zamiar (np. „domyslnie: nazwa sesji ma byc numerem id sesji”) nie jest wartością.
            wartosc = start_wl if kierunek == "wlasciciel" else start_apl
            if isinstance(wartosc, str) and (OPIS_ZAMIARU.match(wartosc) or (wyliczana and wartosc.lstrip().startswith("<"))):
                wartosc = None
            if p["nazwa"] in ("CLAUDE_CONFIG_DIR", "CLAUDE_CODE_PROJECT_DIR_NAME"):
                wartosc = None  # katalog podaje aplikacja przy uruchomieniu, nazwę projektu wylicza składanie
            if kierunek == "wlasciciel":
                start_wl = wartosc
            else:
                start_apl = wartosc
        for wartosc in (start_wl, start_apl):
            if isinstance(wartosc, str) and wartosc.strip().lower() in ("dodac", "dodać"):
                raise SystemExit(f"{p['nazwa']}: start „{wartosc}” nie jest wartością")
        zabronione = z.get("decyzja") == "zabronione"
        pozycja = {
            "id": identyfikator, "rodzaj": p["rodzaj"], "nazwa": p["nazwa"], "plik": plik, "sciezka": sciezka,
            "wyliczana": wyliczana, "zabronione": zabronione,
            "powod": POWODY.get(identyfikator) or po_imieniu(z.get("uzasadnienie", "")) if zabronione else "",
            "zakazane_wartosci": zakazane_wartosci(p),
            "edytowalna": not zabronione and not wyliczana and z.get("decyzja") != "ustawia_silnik" and plik != "-",
            "grupa": p["kategoria"], "decyzja": z.get("decyzja", ""),
            "co_robi": po_imieniu(opis.get("co_robi", "")), "polecam": po_imieniu(opis.get("polecam", "")),
            "dlaczego": po_imieniu(opis.get("dlaczego", "")) + DOPISKI_OPISU.get(identyfikator, ""),
            **typ_i_wartosci(p, z.get("zakres", "")),
            "domyslna_silnika": p.get("domyslna") or "", "istnieje_w_wersji": p.get("w_binarce"),
            "start": {"wlasciciel": start_wl, "aplikacje": start_apl},
            "zrodlo_startu": {"wlasciciel": zrodlo_wl, "aplikacje": zrodlo_apl},
        }
        if pozycja["typ"] == "logiczny" and p["rodzaj"] == "flaga":
            pozycja["start"] = {k: tekst_wartosci(v) for k, v in pozycja["start"].items()}
        if not pozycja["edytowalna"] and not pozycja["powod"]:
            pozycja["powod"] = powod_nieedytowalnej(pozycja)
        if not wyliczana and plik in ("ustawienia.json", "zmienne.json") and not zabronione:
            # Dziewiąty, opcjonalny plik miejsca (schemat 11.10): ta sama pozycja może zamiast tego żyć w polityce zarządzanej
            # miejsca; walidator odrzuca ją podaną w obu plikach naraz.
            pozycja["plik_polityki"] = "polityka.json"
            pozycja["sciezka_polityki"] = p["nazwa"] if plik == "ustawienia.json" else f"env.{p['nazwa']}"
        if pozycja["typ"] == "liczba":
            # Zakres odczytany z opisu bywa węższy niż działająca wartość (np. limit bloków hooka Stop = 1000000):
            # granice obejmują wartości startowe, żeby start nie był odrzucany przez kontrolę panelu.
            for wartosc in (start_wl, start_apl):
                if isinstance(wartosc, str) and wartosc.strip().isdigit():
                    pozycja["max"] = max(pozycja["max"], int(wartosc))
                    pozycja["min"] = min(pozycja["min"], int(wartosc))
        if wybor and wybor.get("uwagi"):
            pozycja["uwagi_wlasciciela"] = wybor["uwagi"]
        pozycje.append(pozycja)
    istniejace = {p["id"] for p in pozycje}
    for rodzaj, nazwa, plik, sciezka, wyliczana, typ, co_robi, polecam, dlaczego, start_wl, start_apl in POZYCJE_DANACO:
        identyfikator = f"{rodzaj}:{nazwa}"
        if identyfikator in istniejace:
            raise SystemExit(f"{identyfikator}: pozycja Danaco duplikuje pozycję wykazu")
        pozycja = {
            "id": identyfikator, "rodzaj": rodzaj, "nazwa": nazwa, "plik": plik, "sciezka": sciezka,
            "wyliczana": wyliczana, "zabronione": False, "powod": "", "zakazane_wartosci": [],
            "edytowalna": not wyliczana, "grupa": GRUPA_DANACO, "decyzja": "ustawia_silnik" if wyliczana else "ustawic",
            "co_robi": co_robi, "polecam": polecam, "dlaczego": dlaczego, **typ,
            "domyslna_silnika": "", "istnieje_w_wersji": True,
            "start": {"wlasciciel": start_wl, "aplikacje": start_apl},
            "zrodlo_startu": {"wlasciciel": "zalecenie", "aplikacje": "zalecenie"},
        }
        if wyliczana:
            pozycja["powod"] = powod_nieedytowalnej(pozycja)
        pozycje.append(pozycja)
    for p in pozycje:
        if p["id"] in TYPY_WYBORU:
            for zbedne in ("min", "max", "opis_wartosci"):
                p.pop(zbedne, None)
            p["typ"], p["wartosci"] = "wybor", TYPY_WYBORU[p["id"]]
    # Pliki i ścieżki obecnego układu kont (render_inputs.SOURCE_FILES w danaco-code-cli-config): nazwy wewnętrzne panelu tłumaczy
    # app/danaco_diagnostic/config_account_files.py (ta sama mapa co rules/rename-map.tsv); klucz bez odpowiednika daje plik „-”.
    for p in pozycje:
        p["plik"], p["sciezka"] = PLIKI_KONT.path_to_actual(p["plik"], p.get("sciezka"))
        if p["plik"] == "-":
            p["edytowalna"] = False
            p["powod"] = p.get("powod") or "Pole nie ma odpowiednika w plikach profilu czytanych przez render."
        if p.get("plik_polityki") == "polityka.json":
            p["plik_polityki"] = "managed-settings.json"
    liczby: dict = {}
    for p in pozycje:
        for k in (f"plik:{p['plik']}", f"zabronione:{p['zabronione']}", f"edytowalna:{p['edytowalna']}", f"typ:{p['typ']}"):
            liczby[k] = liczby.get(k, 0) + 1
    wynik = {
        "format": FORMAT, "code_cli_version": code_cli_version(Path(sys.argv[3]) if len(sys.argv) > 3 else None),
        "opis": "Katalog Code CLI dla panelu Danaco Config i walidatora składania: każda pozycja z plikiem i ścieżką w konfiguracji "
                "miejsca, typem, prostym opisem, blokadą i wartościami startowymi (wybory właściciela z 11.10.2026, reszta z zaleceń).",
        "miejsca_wlasciciela": "projekt wlasciciel (danaco-wlasciciel-config); pozostałe projekty to miejsca aplikacji",
        "liczby": dict(sorted(liczby.items())),
        "grupy": {g: TYTULY_GRUP.get(g) or tytuly_grup().get(g, g) for g in sorted({p["grupa"] for p in pozycje})},
        "pozycje": pozycje,
    }
    sys.stdout.write(json.dumps(wynik, ensure_ascii=False, indent=1) + "\n")


if __name__ == "__main__":
    main()
