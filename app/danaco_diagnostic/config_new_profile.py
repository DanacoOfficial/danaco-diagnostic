# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Zakładanie nowego miejsca Code CLI z szablonu (`danaco-code-cli-config/szablony/<szablon>/`) w panelu.

Miejsce założone z szablonu jest od razu samodzielne (bez dziedziczenia). Zmiana tworzy jednym zatwierdzeniem: osiem plików miejsca z szablonu (i dziewiąty,
`polityka.json`, gdy szablon go ma) z polami wymaganymi przez schemat uzupełnionymi z okna (nazwa, serwery, konto, wersja, terytorium, pamięć), własny plik
podstawy instrukcji w `danaco-system-prompt-config/<projekt>/<miejsce>/system-prompt.md` (do uzupełnienia w oknie „Instrukcja”), agentów szablonu oraz README
katalogów według standardu katalogów (nowy projekt dostaje README, istniejący — dopisany wiersz wykazu). Poprawność całości sprawdza złożenie kandydata przed zapisem.
Usuwania i cofania założenia miejsca ten moduł nie obejmuje.
"""

import json
import pwd
import re
from pathlib import Path
from typing import Any

from . import config_account_files, config_git, config_scope as z
from . import code_cli_stages as etapy_code_cli
from .config_git import czlon_katalogu, PLIKI_NOWEGO_UKLADU
from .config_scope import KATALOG_CODE_CLI, KATALOG_PROMPT, SERWERY, Zmiana
from .context import Kontekst
from .settings import Ustawienia
from .authentication import BladAkcji

KATALOG_SZABLONOW = f"{KATALOG_CODE_CLI}/templates"
# Etapy wersji w oknie założenia miejsca; do pliku miejsca trafia nazwa, którą przyjmuje składanie (`etapy_code_cli.NAZWA_ZAPISU`).
ETAPY = (etapy_code_cli.PRODUKCJA, etapy_code_cli.STAGING)
ZAKRESY = ("serwer", "projekt")
WZOR_KONTA = re.compile(r"^[a-z_][a-z0-9_-]{0,31}\Z")
WARIANT_PODPROFIL = "podprofil"
WARIANT_KONTO = "konto"
WARIANTY = (WARIANT_PODPROFIL, WARIANT_KONTO)
MAKS_NAZWY = 80
MAKS_OPISU = 1000
DOMYSLNA_PAMIEC_DNI = 30
NIEZNANE = "NIEZNANE — do decyzji"
KOLEJNOSC_MIEJSCA = ("nazwa", "opis", "szablon", "serwery", "konto", "wersja")
ROLE_PLIKOW = {
    "profile.json": "tożsamość miejsca", "zmienne.json": "zmienne środowiska Code CLI", "ustawienia.json": "ustawienia Code CLI",
    "flagi.json": "flagi wiersza poleceń", "narzedzia.json": "narzędzia wbudowane, MCP i programy", "hooki.json": "hooki", "skille.json": "skille, polecenia i agenci",
    "instrukcja.json": "instrukcja systemowa", "polityka.json": "polityka zarządzana miejsca",
}
SCOPE_LEVELS = {"serwer": "server", "projekt": "project"}
ROLES_BY_ACTUAL_FILE = {config_account_files.ACTUAL_FILE[name]: role for name, role in ROLE_PLIKOW.items()}


def _szablony_katalog(u: Ustawienia):
    return u.danaco_config.korzen / KATALOG_SZABLONOW


def _template_marker(directory: Path) -> str | None:
    """Plik profilu szablonu: `account.json` (obecny układ kont) albo `profile.json` (dawne miejsca); `None`, gdy katalog nie jest szablonem."""
    return next((n for n in (config_account_files.ACCOUNT_FILE, "profile.json") if (directory / n).is_file()), None)


def lista_szablonow(u: Ustawienia) -> dict[str, Any]:
    wynik = []
    for katalog in sorted(_szablony_katalog(u).glob("*/")):
        marker = _template_marker(katalog)
        if katalog.is_symlink() or not katalog.is_dir() or not z.WZOR_NAZWY.match(katalog.name) or marker is None:
            continue
        dane = z.czytaj_obiekt_json(u, f"{KATALOG_SZABLONOW}/{katalog.name}/{marker}")
        policy = "managed-settings.json" if marker == config_account_files.ACCOUNT_FILE else "polityka.json"
        agents = katalog / ("agents" if marker == config_account_files.ACCOUNT_FILE else "agenci")
        wynik.append({
            "nazwa": katalog.name, "tytul": dane.get("nazwa") or dane.get("name") or katalog.name, "opis": dane.get("opis") or dane.get("description") or "",
            "konta": marker == config_account_files.ACCOUNT_FILE, "polityka": (katalog / policy).is_file(), "agenci": sorted(p.stem for p in agents.glob("*.md")) if agents.is_dir() else [],
        })
    return {"szablony": wynik, "etapy": list(ETAPY), "zakresy": list(ZAKRESY), "serwery": list(SERWERY),
            "projekty": sorted({i.split("/")[0] for i in z.miejsca_nowego_ukladu(u)}), "pamiec_dni": DOMYSLNA_PAMIEC_DNI}


def _tekst_pola(zadanie: dict[str, Any], pole: str, etykieta: str, maks: int, wymagane: bool = True) -> str:
    wartosc = zadanie.get(pole)
    if wartosc is None or (isinstance(wartosc, str) and not wartosc.strip()):
        if wymagane:
            raise BladAkcji("zle-zadanie", f"Pole „{etykieta}” jest wymagane.")
        return ""
    if not isinstance(wartosc, str) or len(wartosc.strip()) > maks or "\n" in wartosc:
        raise BladAkcji("zle-zadanie", f"Pole „{etykieta}” to jednowierszowy tekst do {maks} znaków.")
    return wartosc.strip()


def _wiersz_tabeli(sciezka: str, rola: str) -> str:
    return f"| `{sciezka}` | {rola} | panel Danaco Diagnostic | tak |"


def _dopisz_wiersz(tekst: str, wiersz: str) -> str | None:
    """Tekst README z wierszem dopisanym na końcu tabeli sekcji „Wykaz”; `None`, gdy README nie ma takiej tabeli."""
    linie = tekst.splitlines()
    try:
        start = next(i for i, l in enumerate(linie) if l.strip() == "## Wykaz")
    except StopIteration:
        return None
    ostatni = None
    for i in range(start + 1, len(linie)):
        if linie[i].startswith("## "):
            break
        if linie[i].startswith("|"):
            ostatni = i
    if ostatni is None:
        return None
    linie.insert(ostatni + 1, wiersz)
    return "\n".join(linie) + "\n"


def _readme_projektu(naglowek: str, cel: str, kto: str, wiersze: list[str]) -> str:
    return "\n".join([
        f"# {naglowek}", "", "## Cel", cel, "", "## Kto korzysta", kto, "", "## Wykaz", "| Plik/katalog | Rola | Kto tworzy | Trwały |", "|---|---|---|---|", *wiersze, "",
        "## Sprzątanie", "Nic nie przyrasta; zmiany zatwierdza panel Danaco Diagnostic w historii repozytorium konfiguracji.", "",
    ])


def _build_account_place(u: Ustawienia, form: dict[str, Any], template: str, project: str, place: str, template_dir: Path) -> Zmiana:
    """Nowy profil z szablonu w obecnym układzie kont: dziewięć plików w `danaco-users-config/<konto>/<profil>/` (podprofil istniejącego konta) albo, dla
    wariantu `form["top_level"]`, w `danaco-users-config/<konto>/` (nowe konto najwyższego poziomu z własnym `account.json`, bez rodzica). Pola wymagane
    przez schemat uzupełnia formularz, reszta pochodzi z szablonu; własna podstawa instrukcji leży w
    `danaco-system-prompt-config/<projekt>/<profil>/system-prompt.md` (tylko dla `source`). Dochodzą agenci szablonu i README katalogów. Pole `profile`
    to w obu wariantach `<projekt>/<profil>` (tak jak w kontach `danaco-console-agent`: `console/kanal-glowny` i `danaco-lynx-agent`: `lynx/ai`), a `account`
    to nazwa katalogu konta. Kontrolę kandydata robi walidator źródeł (`config_account_write.check_scope`)."""
    identifier, account, top_level = f"{project}/{place}", form["account"], bool(form.get("top_level"))
    directory = f"{config_git.KATALOG_KONT}/{account}" + ("" if top_level else f"/{place}")
    root = u.danaco_config.korzen
    template_path = f"{KATALOG_SZABLONOW}/{template}"
    account_file, prompt_file = config_account_files.ACCOUNT_FILE, config_account_files.ACTUAL_FILE["instrukcja.json"]
    if (root / directory).exists():
        raise BladAkcji("cel-zmienil-sie", f"{'Konto ' + account if top_level else 'Miejsce ' + identifier} już istnieje. Wybierz inną nazwę.")
    document = {"name": form["name"], "description": form["description"], "template": template, "servers": form["servers"], "profile": identifier,
                "account": account, "stage": form["stage"]}
    document.update({key: value for key, value in z.czytaj_obiekt_json(u, f"{template_path}/{account_file}").items() if key not in document})
    if form.get("sudo") is not None:
        document["sudo"] = form["sudo"]
    document.setdefault("sudo", "none")
    scope = dict(document.get("scope") or {})
    if not scope.get("level") or form["scope_given"]:
        scope["level"] = form["scope"]
    document["scope"] = scope
    document.setdefault("setting_sources", [])
    if not isinstance(document.get("memory"), dict):
        document["memory"] = {"days": form["days"], "automatic": False}
    elif form["days_given"]:
        document["memory"] = {**document["memory"], "days": form["days"]}
    if isinstance(document.get("unit"), dict):
        document["unit"] = {**document["unit"], "install": False}
    if place.startswith("subagent-"):
        document.setdefault("mode", "full")
    texts = {name: text for name in config_account_files.ACTUAL_FILES if name != account_file and (text := z.czytaj_tekst(u, f"{template_path}/{name}")) is not None}
    own_prompt, own_text = f"{project}/{place}/system-prompt.md", None
    if prompt_file in texts:
        prompt = json.loads(texts[prompt_file])
        sources = [s for s in prompt.get("source") or [] if isinstance(s, str)]
        if "source" in prompt:
            own_text = (z.czytaj_tekst(u, f"{KATALOG_PROMPT}/{sources[0]}") if sources else "") or ""
            texts[prompt_file] = z.serializuj({**prompt, "source": [own_prompt, *sources[1:]]})
    files: dict[str, str | None] = {f"{directory}/{account_file}": z.serializuj(document), **{f"{directory}/{n}": t for n, t in texts.items()}}
    agents = template_dir / "agents"
    for agent in sorted(agents.glob("*.md")) if agents.is_dir() and not agents.is_symlink() else []:
        if z.WZOR_NAZWY.match(agent.stem) and not agent.is_symlink():
            files[f"{directory}/agents/{agent.name}"] = z.czytaj_tekst(u, f"{template_path}/agents/{agent.name}") or ""
    if own_text is not None:
        files[f"{KATALOG_PROMPT}/{own_prompt}"] = own_text
    rows = [_wiersz_tabeli(s[len(directory) + 1:], ROLES_BY_ACTUAL_FILE.get(s.rsplit("/", 1)[-1], "agent profilu")) for s in sorted(files) if s.startswith(directory + "/")]
    files[f"{directory}/README.md"] = _readme_projektu(
        f"{directory} — {form['name']}", f"{form['description'] or NIEZNANE}. Profil Code CLI założony w panelu Danaco Diagnostic z szablonu `{template}`.",
        f"Konto {account} na serwerach: {', '.join(form['servers'])}; render profilu `{identifier}`; panel Danaco Diagnostic (zakładka Danaco Config).",
        [_wiersz_tabeli("README.md", "ten opis"), *rows])
    notes = []
    # Konto najwyższego poziomu nie ma katalogu wykazu profili: jego README to README profilu (zapisane wyżej).
    catalogs = [] if top_level else [(f"{config_git.KATALOG_KONT}/{account}", (f"{config_git.KATALOG_KONT}/{account} — profile konta {account}", "Źródła profili konta; każdy profil we własnym katalogu."),
                                      _wiersz_tabeli(f"{place}/", f"profil {form['name']}"))]
    if top_level:
        notes.append(f"Wykaz kont w {config_git.KATALOG_KONT}/README.md nie jest zmieniany przez panel; dopisz wiersz konta {account} ręcznie.")
    if own_text is not None:
        files[f"{KATALOG_PROMPT}/{project}/{place}/README.md"] = _readme_projektu(
            f"danaco-system-prompt-config/{project}/{place} — instrukcja profilu {identifier}",
            "Treść instrukcji profilu; wpisuje ją właściciel w oknie „Instrukcja” panelu Danaco Diagnostic.",
            f"Render profilu {identifier} (`system-prompt.json` → `source`); panel Danaco Diagnostic.",
            [_wiersz_tabeli("README.md", "ten opis"), _wiersz_tabeli("system-prompt.md", "podstawa instrukcji profilu (do uzupełnienia przez właściciela)")])
        catalogs.append((f"{KATALOG_PROMPT}/{project}", (f"danaco-system-prompt-config/{project} — instrukcje profili projektu {project}", "Treść instrukcji profili projektu."),
                         _wiersz_tabeli(f"{place}/", f"instrukcja profilu {form['name']}")))
    for catalog, skeleton, row in catalogs:
        current = z.czytaj_tekst(u, f"{catalog}/README.md")
        if current is None:
            files[f"{catalog}/README.md"] = _readme_projektu(skeleton[0], skeleton[1], "Render profili; panel Danaco Diagnostic.", [_wiersz_tabeli("README.md", "ten opis"), row])
        elif (appended := _dopisz_wiersz(current, row)) is None:
            notes.append(f"README katalogu {catalog} nie ma tabeli „Wykaz”; dopisz wiersz profilu ręcznie.")
        else:
            files[f"{catalog}/README.md"] = appended
    for path in files:
        z.sprawdz_sciezke("nowe-miejsce", path)
    local = u.serwer in form["servers"]
    if not local:
        notes.append(f"Miejsce działa tylko na serwerze {', '.join(form['servers'])}: render nastąpi przy wdrożeniu tam.")
    if own_text is not None:
        notes.append("Instrukcja profilu jest pusta, jeśli szablon jej nie miał: uzupełnij ją w oknie „Instrukcja”.")
    differences = [{"etykieta": "Nowe miejsce", "bylo": "brak", "jest": f"{identifier} ({form['name']})"}, {"etykieta": "Szablon", "bylo": "", "jest": template},
                   {"etykieta": "Układ", "bylo": "", "jest": f"nowe konto najwyższego poziomu {account}" if top_level else f"podprofil konta {account}"},
                   {"etykieta": "Konto i serwery", "bylo": "", "jest": f"{account} na {', '.join(form['servers'])}"}, {"etykieta": "sudo", "bylo": "", "jest": document["sudo"]},
                   {"etykieta": "Pliki do utworzenia", "bylo": "0", "jest": str(len(files))}]
    risk = {"poziom": "srednie", "powod": f"nowy {'profil konta najwyższego poziomu' if top_level else 'profil'} będzie działać na koncie {account} z terytorium „{scope['level']}” "
                                          f"i sudo „{document['sudo']}”; pozostałe wartości pochodzą z szablonu {template}."}
    if document["sudo"] == "full":
        risk = {"poziom": "wysokie", "powod": risk["powod"] + " Sudo „full” daje profilowi pełne uprawnienia administratora."}
    return Zmiana("nowe-miejsce", identifier, files, [identifier] if local else [], differences, risk, serwery=form["servers"], uwagi=notes)


def zbuduj_nowe_miejsce(k: Kontekst, u: Ustawienia, zadanie: dict[str, Any]) -> Zmiana:
    szablon = z.sprawdz_nazwe(zadanie.get("szablon"), "Nazwa szablonu")
    projekt = z.sprawdz_nazwe(zadanie.get("projekt"), "Nazwa projektu")
    miejsce = z.sprawdz_nazwe(zadanie.get("miejsce"), "Nazwa miejsca")
    identyfikator = f"{projekt}/{miejsce}"
    korzen = u.danaco_config.korzen
    kat_szablonu = _szablony_katalog(u) / szablon
    if kat_szablonu.is_symlink() or _template_marker(kat_szablonu) is None:
        raise BladAkcji("zle-zadanie", f"Szablonu „{szablon}” nie ma.")
    account_template = _template_marker(kat_szablonu) == config_account_files.ACCOUNT_FILE
    wariant = zadanie.get("wariant", WARIANT_PODPROFIL)
    if wariant not in WARIANTY or (wariant == WARIANT_KONTO and not account_template):
        raise BladAkcji("zle-zadanie", f"Wariant to „{WARIANT_PODPROFIL}” albo „{WARIANT_KONTO}” (nowe konto tylko z szablonu w układzie kont).")
    sudo = zadanie.get("sudo")
    if sudo is not None and not isinstance(sudo, bool):
        raise BladAkcji("zle-zadanie", "Pole „sudo” to tak albo nie (sudo „full” albo „none”).")
    if (korzen / KATALOG_CODE_CLI / f"danaco-{czlon_katalogu(projekt)}-config" / miejsce).exists() or (korzen / KATALOG_CODE_CLI / f"danaco-{projekt}" / miejsce).exists() \
            or (korzen / KATALOG_PROMPT / projekt / miejsce).exists() or config_git.katalog_konta(projekt, miejsce):
        raise BladAkcji("cel-zmienil-sie", f"Miejsce {identyfikator} już istnieje. Wybierz inną nazwę.")
    nazwa = _tekst_pola(zadanie, "nazwa", "Nazwa miejsca", MAKS_NAZWY)
    opis = _tekst_pola(zadanie, "opis", "Opis", MAKS_OPISU, wymagane=False)
    serwery = zadanie.get("serwery")
    if not isinstance(serwery, list) or not serwery or len(set(serwery)) != len(serwery) or not set(serwery) <= set(SERWERY):
        raise BladAkcji("zle-zadanie", f"Serwery to niepusta lista spośród: {', '.join(SERWERY)}.")
    konto = zadanie.get("konto")
    if not isinstance(konto, str) or not (z.WZOR_NAZWY if account_template else WZOR_KONTA).match(konto):
        raise BladAkcji("zle-zadanie", "Konto to nazwa konta systemowego (małe litery, cyfry, myślniki).")
    if u.serwer in serwery:
        try:
            pwd.getpwnam(konto)
        except KeyError as blad:
            raise BladAkcji("zle-zadanie", f"Konta „{konto}” nie ma na serwerze {u.serwer}.") from blad
    etap = etapy_code_cli.kanoniczny(zadanie.get("wersja", etapy_code_cli.PRODUKCJA))
    zakres = zadanie.get("zakres", "projekt")
    dni = zadanie.get("pamiec_dni", DOMYSLNA_PAMIEC_DNI)
    if etap is None or zakres not in ZAKRESY or isinstance(dni, bool) or not isinstance(dni, int) or not 1 <= dni <= 365:
        raise BladAkcji("zle-zadanie", "Wersja to produkcja albo staging, zakres to serwer albo projekt, pamięć to liczba dni od 1 do 365.")
    wersja = etapy_code_cli.NAZWA_ZAPISU[etap]
    if account_template:
        form = {"name": nazwa, "description": opis, "servers": serwery, "account": konto, "stage": etapy_code_cli.NAZWY_ETAPU[etap][0], "scope": SCOPE_LEVELS[zakres],
                "days": dni, "days_given": "pamiec_dni" in zadanie, "scope_given": "zakres" in zadanie, "top_level": wariant == WARIANT_KONTO,
                "sudo": None if sudo is None else ("full" if sudo else "none")}
        return _build_account_place(u, form, szablon, projekt, miejsce, kat_szablonu)

    szablon_pliki = {n: z.czytaj_obiekt_json(u, f"{KATALOG_SZABLONOW}/{szablon}/{n}") for n in PLIKI_NOWEGO_UKLADU
                     if z.czytaj_tekst(u, f"{KATALOG_SZABLONOW}/{szablon}/{n}") is not None}
    if isinstance((szablon_pliki.get("hooki.json") or {}).get("z_polityki_serwera"), dict):
        raise BladAkcji("cel-niedozwolony", f"Szablon „{szablon}” ma hooki w przestarzałej formie (własna polityka w hooki.json). Popraw szablon przed założeniem miejsca.")

    pierwotne = dict(szablon_pliki["profile.json"])
    nowe_miejsce = {"nazwa": nazwa, "opis": opis, "szablon": szablon, "serwery": serwery, "konto": konto, "wersja": wersja}
    for klucz, wartosc in pierwotne.items():
        if klucz not in KOLEJNOSC_MIEJSCA:
            nowe_miejsce[klucz] = wartosc
    terytorium = dict(nowe_miejsce.get("terytorium") or {})
    terytorium["zakres"] = zakres if not terytorium.get("zakres") or "zakres" in zadanie else terytorium["zakres"]
    nowe_miejsce["terytorium"] = terytorium
    if not isinstance(nowe_miejsce.get("pamiec"), dict):
        nowe_miejsce["pamiec"] = {"dni": dni, "automatyczna": False}
    elif "pamiec_dni" in zadanie:
        nowe_miejsce["pamiec"] = {**nowe_miejsce["pamiec"], "dni": dni}
    if isinstance(nowe_miejsce.get("jednostka"), dict):
        nowe_miejsce["jednostka"] = {**nowe_miejsce["jednostka"], "zainstaluj": False}

    podstawa_sciezka = f"{KATALOG_PROMPT}/{projekt}/{miejsce}/system-prompt.md"
    instrukcja = dict(szablon_pliki.get("instrukcja.json") or {})
    tresc_podstawy = ""
    if isinstance(instrukcja.get("podstawa"), str) and instrukcja["podstawa"]:
        tresc_podstawy = z.czytaj_tekst(u, instrukcja["podstawa"]) or ""
    instrukcja["podstawa"] = podstawa_sciezka
    instrukcja.setdefault("sposob", "dopisz")
    szablon_pliki["instrukcja.json"] = instrukcja
    szablon_pliki["profile.json"] = nowe_miejsce

    katalog_miejsca = f"{KATALOG_CODE_CLI}/danaco-{czlon_katalogu(projekt)}-config/{miejsce}"
    pliki: dict[str, str | None] = {f"{katalog_miejsca}/{n}": z.serializuj(d) for n, d in szablon_pliki.items()}
    agenci_dir = kat_szablonu / "agenci"
    for plik in sorted(agenci_dir.glob("*.md")) if agenci_dir.is_dir() and not agenci_dir.is_symlink() else []:
        if z.WZOR_NAZWY.match(plik.stem) and not plik.is_symlink():
            pliki[f"{katalog_miejsca}/agenci/{plik.name}"] = z.czytaj_tekst(u, f"{KATALOG_SZABLONOW}/{szablon}/agenci/{plik.name}") or ""
    pliki[podstawa_sciezka] = tresc_podstawy

    wiersze_miejsca = [_wiersz_tabeli(s[len(katalog_miejsca) + 1:], ROLE_PLIKOW.get(s.rsplit("/", 1)[-1], "agent miejsca"))
                       for s in sorted(pliki) if s.startswith(katalog_miejsca + "/")]
    pliki[f"{katalog_miejsca}/README.md"] = _readme_projektu(
        f"danaco-{czlon_katalogu(projekt)}-config/{miejsce} — {nazwa}",
        f"{opis or NIEZNANE}. Miejsce Code CLI założone w panelu Danaco Diagnostic z szablonu `{szablon}`.",
        f"Konto {konto} na serwerach: {', '.join(serwery)}; składanie `danaco-code-cli render {identyfikator}`; panel Danaco Diagnostic (zakładka Danaco Config).",
        [_wiersz_tabeli("README.md", "ten opis"), *wiersze_miejsca])
    pliki[f"{KATALOG_PROMPT}/{projekt}/{miejsce}/README.md"] = _readme_projektu(
        f"danaco-system-prompt-config/{projekt}/{miejsce} — instrukcja miejsca {identyfikator}",
        "Treść instrukcji systemowej miejsca; wpisuje ją właściciel w oknie „Instrukcja” panelu Danaco Diagnostic.",
        f"Składanie miejsca {identyfikator} (`instrukcja.json` → `podstawa`); panel Danaco Diagnostic.",
        [_wiersz_tabeli("README.md", "ten opis"), _wiersz_tabeli("system-prompt.md", "podstawa instrukcji miejsca (do uzupełnienia przez właściciela)")])

    uwagi = []
    for katalog, szkielet, wiersz in (
        (f"{KATALOG_CODE_CLI}/danaco-{czlon_katalogu(projekt)}-config", (f"danaco-{czlon_katalogu(projekt)}-config — miejsca Code CLI projektu {projekt}", "Miejsca Code CLI projektu; każde we własnym katalogu."),
         _wiersz_tabeli(f"{miejsce}/", f"miejsce {nazwa}")),
        (f"{KATALOG_PROMPT}/{projekt}", (f"danaco-system-prompt-config/{projekt} — instrukcje miejsc projektu {projekt}", "Treść instrukcji miejsc projektu."),
         _wiersz_tabeli(f"{miejsce}/", f"instrukcja miejsca {nazwa}")),
    ):
        obecny = z.czytaj_tekst(u, f"{katalog}/README.md")
        if obecny is None:
            pliki[f"{katalog}/README.md"] = _readme_projektu(szkielet[0], szkielet[1], "Składanie miejsc; panel Danaco Diagnostic.", [_wiersz_tabeli("README.md", "ten opis"), wiersz])
        else:
            dopisany = _dopisz_wiersz(obecny, wiersz)
            if dopisany is None:
                uwagi.append(f"README katalogu {katalog} nie ma tabeli „Wykaz”; dopisz wiersz miejsca ręcznie.")
            else:
                pliki[f"{katalog}/README.md"] = dopisany
    for sciezka in pliki:
        z.sprawdz_sciezke("nowe-miejsce", sciezka)

    w_tym_serwerze = u.serwer in serwery
    if not w_tym_serwerze:
        uwagi.append(f"Miejsce działa tylko na serwerze {', '.join(serwery)}: próba uruchomienia nastąpi przy wdrożeniu tam.")
    uwagi.append("Instrukcja miejsca jest pusta, jeśli szablon jej nie miał: uzupełnij ją w oknie „Instrukcja”.")
    roznice = [{"etykieta": "Nowe miejsce", "bylo": "brak", "jest": f"{identyfikator} ({nazwa})"}, {"etykieta": "Szablon", "bylo": "", "jest": szablon},
               {"etykieta": "Konto i serwery", "bylo": "", "jest": f"{konto} na {', '.join(serwery)}"}, {"etykieta": "Pliki do utworzenia", "bylo": "0", "jest": str(len(pliki))}]
    ryzyko = {"poziom": "srednie", "powod": f"nowe miejsce będzie działać na koncie {konto} z terytorium „{terytorium.get('zakres')}”; wartości pochodzą z szablonu {szablon}."}
    return Zmiana("nowe-miejsce", identyfikator, pliki, [identyfikator] if w_tym_serwerze else [], roznice, ryzyko, serwery=serwery, uwagi=uwagi)
