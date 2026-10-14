"""Zakładanie nowego miejsca Code CLI z szablonu (`danaco-code-cli-config/szablony/<szablon>/`) w panelu.

Miejsce założone z szablonu jest od razu samodzielne (bez dziedziczenia). Zmiana tworzy jednym zatwierdzeniem: osiem plików miejsca z szablonu (i dziewiąty,
`polityka.json`, gdy szablon go ma) z polami wymaganymi przez schemat uzupełnionymi z okna (nazwa, serwery, konto, wersja, terytorium, pamięć), własny plik
podstawy instrukcji w `danaco-system-prompt-config/<projekt>/<miejsce>/instrukcja.md` (do uzupełnienia w oknie „Instrukcja”), agentów szablonu oraz README
katalogów według standardu katalogów (nowy projekt dostaje README, istniejący — dopisany wiersz wykazu). Poprawność całości sprawdza złożenie kandydata przed zapisem.
Usuwania i cofania założenia miejsca ten moduł nie obejmuje (D-80, D-120).
"""

import pwd
import re
from typing import Any

from . import config_zakres as z
from . import etapy_code_cli
from .config_git import czlon_katalogu, PLIKI_NOWEGO_UKLADU
from .config_zakres import KATALOG_CODE_CLI, KATALOG_PROMPT, SERWERY, Zmiana
from .kontekst import Kontekst
from .ustawienia import Ustawienia
from .uwierzytelnianie import BladAkcji

KATALOG_SZABLONOW = f"{KATALOG_CODE_CLI}/szablony"
URUCHOMIENIA = ("aplikacja", "terminal", "usluga", "wsadowe")
# Etapy wersji w oknie założenia miejsca; do pliku miejsca trafia nazwa, którą przyjmuje składanie (`etapy_code_cli.NAZWA_ZAPISU`).
ETAPY = (etapy_code_cli.PRODUKCJA, etapy_code_cli.STAGING)
ZAKRESY = ("serwer", "projekt")
WZOR_KONTA = re.compile(r"^[a-z_][a-z0-9_-]{0,31}\Z")
MAKS_NAZWY = 80
MAKS_OPISU = 1000
DOMYSLNA_PAMIEC_DNI = 30
NIEZNANE = "NIEZNANE — do decyzji"
KOLEJNOSC_MIEJSCA = ("nazwa", "opis", "szablon", "serwery", "konto", "uruchomienie", "wersja")
ROLE_PLIKOW = {
    "miejsce.json": "tożsamość i uruchomienie miejsca", "zmienne.json": "zmienne środowiska Code CLI", "ustawienia.json": "ustawienia Code CLI",
    "flagi.json": "flagi wiersza poleceń", "narzedzia.json": "narzędzia wbudowane, MCP i programy", "hooki.json": "hooki", "skille.json": "skille, polecenia i agenci",
    "instrukcja.json": "instrukcja systemowa", "polityka.json": "polityka zarządzana miejsca",
}


def _szablony_katalog(u: Ustawienia):
    return u.danaco_config.korzen / KATALOG_SZABLONOW


def lista_szablonow(u: Ustawienia) -> dict[str, Any]:
    wynik = []
    for katalog in sorted(_szablony_katalog(u).glob("*/")):
        if katalog.is_symlink() or not katalog.is_dir() or not z.WZOR_NAZWY.match(katalog.name) or not (katalog / "miejsce.json").is_file():
            continue
        dane = z.czytaj_obiekt_json(u, f"{KATALOG_SZABLONOW}/{katalog.name}/miejsce.json")
        wynik.append({
            "nazwa": katalog.name, "tytul": dane.get("nazwa") or katalog.name, "opis": dane.get("opis") or "", "uruchomienie": dane.get("uruchomienie"),
            "polityka": (katalog / "polityka.json").is_file(), "agenci": sorted(p.stem for p in (katalog / "agenci").glob("*.md")) if (katalog / "agenci").is_dir() else [],
        })
    return {"szablony": wynik, "uruchomienia": list(URUCHOMIENIA), "etapy": list(ETAPY), "zakresy": list(ZAKRESY), "serwery": list(SERWERY),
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


def zbuduj_nowe_miejsce(k: Kontekst, u: Ustawienia, zadanie: dict[str, Any]) -> Zmiana:
    szablon = z.sprawdz_nazwe(zadanie.get("szablon"), "Nazwa szablonu")
    projekt = z.sprawdz_nazwe(zadanie.get("projekt"), "Nazwa projektu")
    miejsce = z.sprawdz_nazwe(zadanie.get("miejsce"), "Nazwa miejsca")
    identyfikator = f"{projekt}/{miejsce}"
    korzen = u.danaco_config.korzen
    kat_szablonu = _szablony_katalog(u) / szablon
    if kat_szablonu.is_symlink() or not (kat_szablonu / "miejsce.json").is_file():
        raise BladAkcji("zle-zadanie", f"Szablonu „{szablon}” nie ma.")
    if (korzen / KATALOG_CODE_CLI / f"danaco-{czlon_katalogu(projekt)}-config" / miejsce).exists() or (korzen / KATALOG_CODE_CLI / f"danaco-{projekt}" / miejsce).exists() \
            or (korzen / KATALOG_PROMPT / projekt / miejsce).exists():
        raise BladAkcji("cel-zmienil-sie", f"Miejsce {identyfikator} już istnieje. Wybierz inną nazwę.")
    nazwa = _tekst_pola(zadanie, "nazwa", "Nazwa miejsca", MAKS_NAZWY)
    opis = _tekst_pola(zadanie, "opis", "Opis", MAKS_OPISU, wymagane=False)
    serwery = zadanie.get("serwery")
    if not isinstance(serwery, list) or not serwery or len(set(serwery)) != len(serwery) or not set(serwery) <= set(SERWERY):
        raise BladAkcji("zle-zadanie", f"Serwery to niepusta lista spośród: {', '.join(SERWERY)}.")
    konto = zadanie.get("konto")
    if not isinstance(konto, str) or not WZOR_KONTA.match(konto):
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

    szablon_pliki = {n: z.czytaj_obiekt_json(u, f"{KATALOG_SZABLONOW}/{szablon}/{n}") for n in PLIKI_NOWEGO_UKLADU
                     if z.czytaj_tekst(u, f"{KATALOG_SZABLONOW}/{szablon}/{n}") is not None}
    if isinstance((szablon_pliki.get("hooki.json") or {}).get("z_polityki_serwera"), dict):
        raise BladAkcji("cel-niedozwolony", f"Szablon „{szablon}” ma hooki w przestarzałej formie (własna polityka w hooki.json). Popraw szablon przed założeniem miejsca.")
    uruchomienie = zadanie.get("uruchomienie") or szablon_pliki["miejsce.json"].get("uruchomienie")
    if not isinstance(uruchomienie, str) or not z.WZOR_NAZWY.match(uruchomienie):
        raise BladAkcji("zle-zadanie", "Wybierz sposób uruchomienia miejsca.")
    if zadanie.get("uruchomienie") and uruchomienie not in URUCHOMIENIA:
        raise BladAkcji("zle-zadanie", f"Sposób uruchomienia to jeden z: {', '.join(URUCHOMIENIA)}.")

    pierwotne = dict(szablon_pliki["miejsce.json"])
    nowe_miejsce = {"nazwa": nazwa, "opis": opis, "szablon": szablon, "serwery": serwery, "konto": konto, "uruchomienie": uruchomienie, "wersja": wersja}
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

    podstawa_sciezka = f"{KATALOG_PROMPT}/{projekt}/{miejsce}/instrukcja.md"
    instrukcja = dict(szablon_pliki.get("instrukcja.json") or {})
    tresc_podstawy = ""
    if isinstance(instrukcja.get("podstawa"), str) and instrukcja["podstawa"]:
        tresc_podstawy = z.czytaj_tekst(u, instrukcja["podstawa"]) or ""
    instrukcja["podstawa"] = podstawa_sciezka
    instrukcja.setdefault("sposob", "dopisz")
    szablon_pliki["instrukcja.json"] = instrukcja
    szablon_pliki["miejsce.json"] = nowe_miejsce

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
        [_wiersz_tabeli("README.md", "ten opis"), _wiersz_tabeli("instrukcja.md", "podstawa instrukcji miejsca (do uzupełnienia przez właściciela)")])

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
