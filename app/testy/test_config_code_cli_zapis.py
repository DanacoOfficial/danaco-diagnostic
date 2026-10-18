"""Rejestr i zapis miejsc w nowym układzie `danaco-<projekt>-config/<miejsce>/` (dziewięć plików JSON): obraz miejsca z `pliki` i `uklad`,
pierwszeństwo nowego układu, zapis kilku plików jedną zmianą tą samą drogą co dotąd (podgląd, akcja, blokada, kandydat, złożenie z próbą, git),
wycofanie przy błędzie, znacznik wersji obejmujący wszystkie pliki i odmowa zapisu przez dowiązania.

Zmiany pozycji Code CLI nakłada `config_zmiany.zastosuj_code_cli(pliki, zmiany) -> (pliki, roznice)`; testy drogi zapisu używają tu jej
mocka (`mock_zastosuj_code_cli`), żeby sprawdzać zapis niezależnie od reguł katalogu Code CLI, które mają własne testy."""

import copy
import json
import os
import textwrap
from pathlib import Path
from typing import Any
from unittest import mock

from danaco_diagnostic import config_akcje, config_historia, config_rejestr, config_zapis as zapis, config_zmiany, pliki as modul_plikow
from danaco_diagnostic.kontekst import Kontekst
from danaco_diagnostic.ustawienia import Ustawienia, z_slownika
from danaco_diagnostic.uwierzytelnianie import BladAkcji

from .podstawa import PrzypadekZKatalogiem
from .test_config_api import PodstawaApiConfig
from .pomoce_config import KONTO_ASYSTENTA, MIEJSCE_ASYSTENT, git, wykonawca_lokalny, wywolania, zaufany_katalog_testu, zbuduj_magazyn, zbuduj_repozytorium

ID = "diagnostic/asystent"
SCIEZKA_NOWA = "danaco-code-cli-config/danaco-diagnostic-config/asystent"
SCIEZKA_DAWNA = "danaco-code-cli-config/danaco-diagnostic/asystent"
PLIKI_MIEJSCA = ("profile.json", "zmienne.json", "ustawienia.json", "flagi.json", "narzedzia.json", "hooki.json", "skille.json", "instrukcja.json", "polityka.json")

# Miejsce w nowym układzie: pięć plików, bez `zmienne.json`, `flagi.json`, `skille.json` i `polityka.json` (brak pliku = brak ustawień tej grupy).
PLIKI_NOWEGO_MIEJSCA: dict[str, dict[str, Any]] = {
    "profile.json": {
        "nazwa": "Asystent programu diagnostycznego", "serwery": ["danaco-nexus", "danaco-server"], "konto": KONTO_ASYSTENTA, "uruchomienie": "aplikacja",
        "wersja": "produkcja", "model": "claude-opus-5-5", "wysilek": "medium", "pamiec": {"dni": 30, "automatyczna": False},
    },
    "ustawienia.json": {"permissions": {"defaultMode": "bypassPermissions", "deny": []}},
    "narzedzia.json": {"wbudowane": ["Bash", "Read"], "mcp": [], "mcp_tylko_z_miejsca": True},
    "hooki.json": {"z_polityki_serwera": True, "pomijane": []},
    "instrukcja.json": {"sposob": "zastap", "przez": "flaga", "podstawa": "danaco-system-prompt-config/diagnostic/asystent/instrukcja.md", "bloki": [],
                        "dopisek_wlasciciela": "", "dla_podagentow": True},
}

MOCK_NOWEGO_UKLADU = '''#!/usr/bin/env python3
"""Mock danaco-code-cli dla miejsc w nowym układzie (danaco-<projekt>-config/<miejsce>/, dziewięć plików): render z próbą albo --no-trial."""
import hashlib, json, shutil, sys
from pathlib import Path

MAGAZYN = Path(__ARG_MAGAZYN__)
argumenty = sys.argv[1:]
repozytorium = Path(__ARG_REPOZYTORIUM__)
katalog = MAGAZYN
while argumenty and argumenty[0].startswith("--"):
    opcja, wartosc = argumenty.pop(0), argumenty.pop(0)
    if opcja == "--repository":
        repozytorium = Path(wartosc)
    elif opcja == "--store":
        katalog = Path(wartosc)
with open(MAGAZYN / "wywolania.txt", "a", encoding="utf-8") as plik:
    plik.write(" ".join(sys.argv[1:]) + "\\n")


def blad(tekst):
    print("danaco-code-cli: " + tekst, file=sys.stderr)
    sys.exit(1)


if argumenty[0] != "render":
    blad("nieznane polecenie")
projekt, nazwa = argumenty[1].split("/")
zrodlo = repozytorium / f"danaco-{projekt}-config" / nazwa
if not (zrodlo / "profile.json").is_file():
    # Układ kont: katalog konta (albo zastosowanie w jego podkatalogu) obok repozytorium, którego profile.json wskazuje to miejsce.
    konta = repozytorium.parent / "danaco-users-config"
    for kandydat in sorted(list(konta.glob("danaco-*-config/profile.json")) + list(konta.glob("danaco-*-config/*/profile.json"))):
        if kandydat.parent.name != "sources" and json.loads(kandydat.read_text(encoding="utf-8")).get("miejsce") == argumenty[1]:
            zrodlo = kandydat.parent
            break
if not (zrodlo / "profile.json").is_file():
    blad(f"brak miejsca w nowym układzie: {zrodlo}")
pliki = {}
for n in ("profile", "zmienne", "ustawienia", "flagi", "narzedzia", "hooki", "skille", "instrukcja"):
    p = zrodlo / f"{n}.json"
    pliki[n] = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
miejsce = pliki["profile"]
modele = {m["nazwa"] for m in json.loads((repozytorium / "opcje" / "modele.json").read_text(encoding="utf-8"))}
if miejsce.get("model") not in modele:
    blad(f"{argumenty[1]}: model {miejsce.get('model')!r} spoza katalogu opcji")
for nazwa_zmiennej, wartosc in pliki["zmienne"].get("ustaw", {}).items():
    if not isinstance(wartosc, str):
        blad(f"{argumenty[1]}: zmienne.json: wartość {nazwa_zmiennej} musi być tekstem")
for flaga in pliki["flagi"].get("ustaw", {}):
    if flaga in ("--model", "--effort", "--settings", "--tools"):
        blad(f"{argumenty[1]}: flagi.json: flagę {flaga} wylicza składanie")
if "hooks" in pliki["ustawienia"] or "env" in pliki["ustawienia"]:
    blad(f"{argumenty[1]}: ustawienia.json: hooks i env należą do hooki.json i zmienne.json")
cel = katalog / "profiles" / projekt / nazwa
zmienne = {**pliki["zmienne"].get("ustaw", {}), "DANACO_PROFILE": argumenty[1]}
wynik = {
    "ustawienia.json": json.dumps({**pliki["ustawienia"], "model": miejsce["model"]}, ensure_ascii=False, sort_keys=True) + "\\n",
    "zmienne.txt": "".join(f"{k}={v}\\n" for k, v in sorted(zmienne.items())),
    "polecenie.json": json.dumps({
        "miejsce": argumenty[1], "program": str(katalog / "bin" / f"claude-{miejsce['wersja']}"),
        "argumenty": ["-p", "--model", miejsce["model"], "--settings", str(cel / "ustawienia.json"), "--tools", ",".join(pliki["narzedzia"].get("wbudowane", []))]
        + [x for f, w in sorted(pliki["flagi"].get("ustaw", {}).items()) for x in ([f] if w is True else [f, w])],
        "zmienne": zmienne,
    }, ensure_ascii=False) + "\\n",
}
wynik["odcisk.json"] = json.dumps({"miejsce": argumenty[1], "rewizja": "", "wersja_claude": "2.1.296", "elementy": {"model": f"własny: {miejsce['model']}"},
    "do_uzupelnienia": [], "pliki": {n: hashlib.sha256(t.encode()).hexdigest() for n, t in sorted(wynik.items())}}, ensure_ascii=False) + "\\n"
if katalog == MAGAZYN and (MAGAZYN / "sterowanie" / "proba-niezgodna").exists():
    print(f"{argumenty[1]}: próba niezgodna, przywrócono poprzednią wersję", file=sys.stderr)
    sys.exit(1)
nowy = cel.parent / (nazwa + ".nowy")
if nowy.exists():
    shutil.rmtree(nowy)
for n, t in wynik.items():
    (nowy / n).parent.mkdir(parents=True, exist_ok=True)
    (nowy / n).write_text(t, encoding="utf-8")
if cel.exists():
    shutil.rmtree(cel)
nowy.rename(cel)
print(f"{argumenty[1]}: zastosowane ({cel})")
'''


def zapisz_mock_nowego_ukladu(sciezka: Path, magazyn: Path, repozytorium: Path) -> Path:
    tresc = MOCK_NOWEGO_UKLADU.replace("__ARG_MAGAZYN__", repr(str(magazyn))).replace("__ARG_REPOZYTORIUM__", repr(str(repozytorium)))
    sciezka.write_text(textwrap.dedent(tresc), encoding="utf-8")
    sciezka.chmod(0o755)
    return sciezka


def serializuj(dane: dict[str, Any]) -> str:
    return json.dumps(dane, ensure_ascii=False, indent=2) + "\n"


def zapisz_miejsce_nowe(repozytorium: Path, identyfikator: str, pliki: dict[str, dict[str, Any]]) -> Path:
    projekt, nazwa = identyfikator.split("/")
    katalog = repozytorium / f"danaco-{projekt}-config" / nazwa
    katalog.mkdir(parents=True, exist_ok=True)
    for plik, dane in pliki.items():
        (katalog / plik).write_text(serializuj(dane), encoding="utf-8")
    return katalog


def zbuduj_repozytorium_nowe(katalog: Path, nowe: dict[str, dict[str, dict[str, Any]]], dawne: dict[str, dict[str, Any]] | None = None) -> Path:
    """Próbne `danaco-config` z miejscami w nowym układzie (`nowe`: identyfikator → pliki) i opcjonalnie w dawnym (`dawne`: identyfikator → pola)."""
    tresc = {i: {"instrukcja": "Pracuj po polsku."} for i in (dawne or {})}
    korzen = zbuduj_repozytorium(katalog, dawne or {}, tresc)
    for identyfikator, pliki in nowe.items():
        zapisz_miejsce_nowe(korzen / "danaco-code-cli-config", identyfikator, pliki)
    git(korzen, "add", "-A")
    git(korzen, "commit", "--quiet", "-m", "Miejsca w nowym układzie")
    return korzen


def mock_zastosuj_code_cli(pliki: dict[str, dict[str, Any]], zmiany: dict[str, Any], code_cli: dict[str, Any] | None = None,
                           uklad: str = "nowy") -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """Mock `config_zmiany.zastosuj_code_cli` (pliki, zmiany `code-cli:<id>`, sekcja `code_cli` katalogu, układ → nowe pliki i różnice) dla kilku rodzajów
    pozycji: zmienna (`zmienne.json` `ustaw`, wartość tekstem), narzędzie (`narzedzia.json` `wbudowane`, alfabetycznie), ustawienie (ścieżka
    z kropkami w `ustawienia.json`), flaga (`flagi.json` `ustaw`; `--model` jest wyliczana, więc odrzucona)."""
    nowe = copy.deepcopy(pliki)
    roznice = []
    for adres, wartosc in zmiany.items():
        _, rodzaj, nazwa = adres.split(":", 2)
        if rodzaj == "zmienna":
            plik, ustaw = "zmienne.json", nowe["zmienne.json"].setdefault("ustaw", {})
            bylo = ustaw.get(nazwa)
            if wartosc is None:
                ustaw.pop(nazwa, None)
            else:
                ustaw[nazwa] = str(wartosc)
        elif rodzaj == "narzedzie":
            plik, lista = "narzedzia.json", nowe["narzedzia.json"].setdefault("wbudowane", [])
            bylo = nazwa in lista
            nowe["narzedzia.json"]["wbudowane"] = sorted(set(lista) | {nazwa}) if wartosc else [n for n in lista if n != nazwa]
        elif rodzaj == "ustawienie":
            plik, czesci, biezacy = "ustawienia.json", nazwa.split("."), nowe["ustawienia.json"]
            for czesc in czesci[:-1]:
                biezacy = biezacy.setdefault(czesc, {})
            bylo = biezacy.get(czesci[-1])
            biezacy[czesci[-1]] = wartosc
        elif rodzaj == "flaga":
            if nazwa == "--model":
                raise BladAkcji("cel-niedozwolony", "Pozycja „--model” jest wyliczana przy składaniu z pola model pliku miejsca.")
            plik, ustaw = "flagi.json", nowe["flagi.json"].setdefault("ustaw", {})
            bylo = ustaw.get(nazwa)
            ustaw[nazwa] = wartosc
        else:
            raise BladAkcji("zle-zadanie", f"Nie ma pozycji {adres}.")
        roznice.append({"pole": adres, "etykieta": nazwa, "plik": plik, "bylo": bylo, "jest": wartosc})
    return nowe, roznice


class SerwerNowegoUkladu:
    """Serwer próbny z miejscem `diagnostic/asystent` w nowym układzie (opcjonalnie także w dawnym), magazynem i mockiem składania."""

    def __init__(self, katalog: Path, z_dawnym: bool = False) -> None:
        self.katalog = katalog
        self.magazyn = katalog / "code-cli"
        zbuduj_magazyn(self.magazyn)
        dawne = {ID: {**copy.deepcopy(MIEJSCE_ASYSTENT), "nazwa": "Dawny asystent", "tresc": {"zrodlo": "repozytorium"}}} if z_dawnym else None
        self.korzen = zbuduj_repozytorium_nowe(katalog, {ID: copy.deepcopy(PLIKI_NOWEGO_MIEJSCA)}, dawne)
        self.program = zapisz_mock_nowego_ukladu(katalog / "danaco-code-cli", self.magazyn, self.korzen / "danaco-code-cli-config")
        self.u: Ustawienia = z_slownika({
            "serwer": "danaco-nexus", "serwer_akcji": "danaco-nexus", "wyjscie": str(katalog / "wyjscie"), "sasiedzi": [], "email_wlasciciela": "wlasciciel@example.org",
            "danaco_config": {
                "korzen": str(self.korzen), "magazyn": str(self.magazyn), "program": str(self.program), "przechwytywanie": False,
                "publikacja": {"wlaczona": False, "zdalne": "origin", "galaz": "main"},
            },
        })
        self.k = Kontekst(self.u, wykonawca=wykonawca_lokalny)
        kod, wyjscie = wykonawca_lokalny([str(self.program), "render", ID], 30)
        assert kod == 0, wyjscie

    def katalog_miejsca(self) -> Path:
        return self.korzen / SCIEZKA_NOWA

    def plik(self, nazwa: str) -> str:
        return (self.katalog_miejsca() / nazwa).read_text(encoding="utf-8")

    def stan_plikow(self) -> dict[str, str | None]:
        return {n: (self.katalog_miejsca() / n).read_text(encoding="utf-8") if (self.katalog_miejsca() / n).exists() else None for n in PLIKI_MIEJSCA}

    def head(self) -> str:
        return git(self.korzen, "rev-parse", "HEAD").strip()

    def zlozony(self, nazwa: str) -> str:
        return (self.magazyn / "profiles" / "diagnostic" / "asystent" / nazwa).read_text(encoding="utf-8")


class PodstawaNowegoUkladu(PrzypadekZKatalogiem):
    Z_DAWNYM = False

    def setUp(self) -> None:
        super().setUp()
        zaufany_katalog_testu(self)
        mock_zmiany = mock.patch.object(config_zmiany, "zastosuj_code_cli", mock_zastosuj_code_cli, create=True)
        mock_zmiany.start()
        self.addCleanup(mock_zmiany.stop)
        self.s = SerwerNowegoUkladu(self.katalog, z_dawnym=self.Z_DAWNYM)

    def podglad(self, pola: dict[str, Any], **dodatkowe: Any) -> dict[str, Any]:
        return zapis.przygotuj_propozycje(self.s.k, self.s.u, {"miejsce": ID, "pola": pola, **dodatkowe})

    def zapisz(self, podglad: dict[str, Any]) -> dict[str, Any]:
        return config_akcje.wykonaj(self.s.k, self.s.u, config_akcje.ZAPISZ, {"miejsce": ID, "propozycja": podglad["propozycja"]})

    def odmowa(self, funkcja: Any, *argumenty: Any, **nazwane: Any) -> BladAkcji:
        with self.assertRaises(BladAkcji) as kontekst:
            funkcja(*argumenty, **nazwane)
        return kontekst.exception

    def pliki_zatwierdzenia(self, rewizja: str = "HEAD") -> list[str]:
        return sorted(p for p in git(self.s.korzen, "show", "--name-only", "--format=", rewizja).splitlines() if p)


ZMIANA_TRZECH_PLIKOW = {"nazwa": "Asystent diagnostyki", "code-cli:zmienna:DISABLE_TELEMETRY": 1, "code-cli:narzedzie:Grep": True}


class TestRejestruObuUkladow(PodstawaNowegoUkladu):
    Z_DAWNYM = True

    def test_miejsce_w_obu_ukladach_obowiazuje_nowe_z_plikami_i_ukladem(self) -> None:
        rejestr = config_rejestr.wczytaj_rejestr(self.s.u)
        self.assertEqual(list(rejestr.miejsca), [ID])
        miejsce = rejestr.miejsca[ID]
        self.assertEqual(miejsce["uklad"], "nowy")
        self.assertIsNone(miejsce["blad"])
        self.assertEqual(set(miejsce["pliki"]), set(PLIKI_MIEJSCA))
        self.assertEqual(miejsce["pola"], PLIKI_NOWEGO_MIEJSCA["profile.json"])
        self.assertIs(miejsce["pola"], miejsce["pliki"]["profile.json"])
        self.assertEqual(miejsce["pliki"]["narzedzia.json"], PLIKI_NOWEGO_MIEJSCA["narzedzia.json"])
        self.assertEqual(miejsce["pliki"]["zmienne.json"], {})
        self.assertEqual(miejsce["sekcje"], {})
        self.assertEqual(config_rejestr.uklad_miejsca(self.s.u, "diagnostic", "asystent"), "nowy")
        self.assertEqual(config_rejestr.katalog_miejsca(self.s.u, "diagnostic", "asystent"), self.s.katalog_miejsca())

    def test_dawne_miejsce_ma_obraz_z_samym_plikiem_miejsca(self) -> None:
        zbuduj_repozytorium(self.katalog / "dawne", {"lynx/obsluga": {**MIEJSCE_ASYSTENT, "tresc": {"zrodlo": "repozytorium"}}})
        u = z_slownika({"serwer": "danaco-nexus", "wyjscie": str(self.katalog / "wyjscie"), "danaco_config": {"korzen": str(self.katalog / "dawne" / "danaco-config"), "magazyn": str(self.s.magazyn)}})
        miejsce = config_rejestr.wczytaj_rejestr(u).miejsca["lynx/obsluga"]
        self.assertEqual(miejsce["uklad"], "dawny")
        self.assertEqual(miejsce["pliki"]["profile.json"]["model"], MIEJSCE_ASYSTENT["model"])
        self.assertTrue(all(miejsce["pliki"][n] == {} for n in PLIKI_MIEJSCA if n != "profile.json"))
        self.assertTrue(miejsce["sekcje"]["tozsamosc"]["istnieje"])

    def test_dawne_i_nowe_miejsca_razem_bez_katalogu_config_jako_projektu(self) -> None:
        zapisz_miejsce_nowe(self.s.korzen / "danaco-code-cli-config", "e-kancelaria/asystent-klienta", {"profile.json": {"nazwa": "Kancelaria", "model": "claude-opus-5-5"}})
        rejestr = config_rejestr.wczytaj_rejestr(self.s.u)
        self.assertEqual(sorted(rejestr.miejsca), ["diagnostic/asystent", "e-kancelaria/asystent-klienta"])
        self.assertEqual(rejestr.miejsca["e-kancelaria/asystent-klienta"]["projekt"], "e-kancelaria")
        self.assertFalse(any(i.split("/")[0].endswith("-config") for i in rejestr.miejsca))

    def test_uszkodzony_plik_i_dowiazanie_daja_blad_miejsca(self) -> None:
        (self.s.katalog_miejsca() / "hooki.json").write_text("{nie json", encoding="utf-8")
        (self.s.katalog_miejsca() / "flagi.json").symlink_to(self.katalog / "obcy.json")
        miejsce = config_rejestr.wczytaj_rejestr(self.s.u).miejsca[ID]
        self.assertIn("hooki.json", miejsce["blad"])
        self.assertIn("flagi.json: plik jest dowiązaniem", miejsce["blad"])
        self.assertEqual(miejsce["pola"]["nazwa"], "Asystent programu diagnostycznego")
        (self.s.katalog_miejsca() / "profile.json").write_text("[]", encoding="utf-8")
        self.assertIsNone(config_rejestr.wczytaj_rejestr(self.s.u).miejsca[ID]["pola"])

    def test_zapis_trafia_do_nowego_ukladu_a_dawny_zostaje(self) -> None:
        dawny = (self.s.korzen / SCIEZKA_DAWNA / "profile.json").read_text(encoding="utf-8")
        wynik = self.zapisz(self.podglad({"code-cli:zmienna:DISABLE_TELEMETRY": "1"}))
        self.assertIn("Zapisano", wynik["komunikat"])
        self.assertEqual(self.pliki_zatwierdzenia(), [f"{SCIEZKA_NOWA}/zmienne.json"])
        self.assertEqual((self.s.korzen / SCIEZKA_DAWNA / "profile.json").read_text(encoding="utf-8"), dawny)

    def test_zmiana_dawnego_katalogu_nie_uniewaznia_propozycji_nowego(self) -> None:
        podglad = self.podglad({"code-cli:zmienna:DISABLE_TELEMETRY": "1"})
        (self.s.korzen / SCIEZKA_DAWNA / "tresc" / "styl.md").write_text("# Styl\n\nInaczej.\n", encoding="utf-8")
        git(self.s.korzen, "commit", "--quiet", "-am", "Ręczna zmiana dawnego katalogu")
        dawna = git(self.s.korzen, "rev-parse", "HEAD").strip()
        self.assertIn("Zapisano", self.zapisz(podglad)["komunikat"])
        zmiany = {z["pelny"]: z for z in config_historia.historia(self.s.u, {"miejsce": ID, "limit": 10})["zmiany"]}
        self.assertEqual((zmiany[dawna]["mozna_cofnac"], zmiany[self.s.head()]["mozna_cofnac"]), (False, True))
        self.assertIn("dawnego układu", zmiany[dawna]["powod_blokady"])
        self.assertIn("dawnego układu", self.odmowa(zapis.cofnij, self.s.k, self.s.u, {"commit": dawna}).komunikat)


class TestZapisuKilkuPlikow(PodstawaNowegoUkladu):
    def test_podglad_obejmuje_wszystkie_zmienione_pliki_i_niczego_nie_zapisuje(self) -> None:
        glowa, przed = self.s.head(), self.s.stan_plikow()
        wynik = self.podglad(ZMIANA_TRZECH_PLIKOW)
        self.assertEqual(wynik["uklad"], "nowy")
        self.assertEqual(wynik["pliki_zmienione"], ["narzedzia.json", "profile.json", "zmienne.json"])
        self.assertEqual([r["pole"] for r in wynik["roznice_pol"]], ["nazwa", "code-cli:zmienna:DISABLE_TELEMETRY", "code-cli:narzedzie:Grep"])
        self.assertEqual(wynik["ryzyko"]["poziom"], "srednie")
        self.assertIn("DISABLE_TELEMETRY=1", wynik["zlozone"]["zmienne.txt"])
        self.assertIn("Bash,Grep,Read", wynik["zlozone"]["polecenie.json"])
        self.assertEqual((self.s.head(), self.s.stan_plikow()), (glowa, przed))
        self.assertTrue(any("--no-trial" in w for w in wywolania(self.s.magazyn)))

    def test_zapis_jednym_zatwierdzeniem_w_formacie_repozytorium(self) -> None:
        wynik = self.zapisz(self.podglad(ZMIANA_TRZECH_PLIKOW, autor="agent"))
        self.assertTrue(wynik["szczegoly"]["zlozono"])
        self.assertEqual(self.pliki_zatwierdzenia(), [f"{SCIEZKA_NOWA}/{n}" for n in ("narzedzia.json", "profile.json", "zmienne.json")])
        self.assertEqual(self.s.plik("zmienne.json"), serializuj({"ustaw": {"DISABLE_TELEMETRY": "1"}}))
        self.assertEqual(self.s.plik("narzedzia.json"), serializuj({**PLIKI_NOWEGO_MIEJSCA["narzedzia.json"], "wbudowane": ["Bash", "Grep", "Read"]}))
        self.assertEqual(json.loads(self.s.plik("profile.json"))["nazwa"], "Asystent diagnostyki")
        self.assertTrue(self.s.plik("profile.json").startswith('{\n  "nazwa": "Asystent diagnostyki",\n  "serwery": [\n'))
        self.assertEqual(self.s.plik("hooki.json"), serializuj(PLIKI_NOWEGO_MIEJSCA["hooki.json"]))
        self.assertFalse((self.s.katalog_miejsca() / "flagi.json").exists())
        self.assertEqual(git(self.s.korzen, "status", "--porcelain"), "")
        komunikat = git(self.s.korzen, "log", "-1", "--format=%B")
        self.assertIn("code-cli:zmienna:DISABLE_TELEMETRY", komunikat)
        self.assertIn("Zmienil: agent", komunikat)
        self.assertIn("DISABLE_TELEMETRY=1", self.s.zlozony("zmienne.txt"))
        self.assertTrue(any(w.endswith(f"render {ID}") for w in wywolania(self.s.magazyn)))

    def test_okno_akcji_pokazuje_pozycje_code_cli(self) -> None:
        podglad = self.podglad(ZMIANA_TRZECH_PLIKOW)
        opis = config_akcje.przygotuj(self.s.k, self.s.u, config_akcje.ZAPISZ, {"miejsce": ID, "propozycja": podglad["propozycja"]})
        self.assertIn("DISABLE_TELEMETRY", str(opis))
        self.assertIn("srednie", str(opis))

    def test_nieudana_proba_code_cli_cofa_wszystkie_pliki(self) -> None:
        przed = self.s.stan_plikow()
        (self.s.magazyn / "sterowanie" / "proba-niezgodna").write_text("", encoding="utf-8")
        blad = self.odmowa(self.zapisz, self.podglad(ZMIANA_TRZECH_PLIKOW))
        self.assertEqual(blad.kod, "blad-wykonania")
        self.assertIn("została cofnięta", blad.komunikat)
        self.assertEqual(self.s.stan_plikow(), przed)
        self.assertEqual(git(self.s.korzen, "status", "--porcelain"), "")
        self.assertTrue(git(self.s.korzen, "log", "-1", "--format=%s").startswith("Danaco Config: cofnięcie zmiany"))
        self.assertIn("Cofnieto: ", git(self.s.korzen, "log", "-1", "--format=%B"))
        self.assertNotIn("DISABLE_TELEMETRY", self.s.zlozony("zmienne.txt"))

    def test_blad_w_polowie_zapisu_przywraca_pliki_i_usuwa_nowe(self) -> None:
        przed, glowa = self.s.stan_plikow(), self.s.head()
        oryginal = modul_plikow.zapisz_atomowo_w_katalogu
        licznik = {"n": 0}

        def zawodny(fd: int, nazwa: str, tresc: str, tryb: int = 0o644) -> None:
            licznik["n"] += 1
            if licznik["n"] == 3:
                raise OSError("brak miejsca na dysku")
            oryginal(fd, nazwa, tresc, tryb)

        podglad = self.podglad(ZMIANA_TRZECH_PLIKOW)
        with mock.patch.object(zapis, "zapisz_atomowo_w_katalogu", zawodny), self.assertRaises(OSError):
            self.zapisz(podglad)
        self.assertEqual(self.s.stan_plikow(), przed)
        self.assertEqual((self.s.head(), git(self.s.korzen, "status", "--porcelain")), (glowa, ""))

    def test_nieudane_zatwierdzenie_przywraca_pliki(self) -> None:
        przed, glowa = self.s.stan_plikow(), self.s.head()
        podglad = self.podglad(ZMIANA_TRZECH_PLIKOW)
        prawdziwy = zapis.git_lub_blad

        def bez_commita(u: Any, *argumenty: str, **nazwane: Any) -> str:
            if argumenty[0] == "commit":
                raise BladAkcji("blad-wykonania", "git commit: odmowa")
            return prawdziwy(u, *argumenty, **nazwane)

        with mock.patch.object(zapis, "git_lub_blad", bez_commita):
            self.assertEqual(self.odmowa(self.zapisz, podglad).kod, "blad-wykonania")
        self.assertEqual(self.s.stan_plikow(), przed)
        self.assertEqual((self.s.head(), git(self.s.korzen, "status", "--porcelain")), (glowa, ""))

    def test_kontrola_skladania_odrzuca_kandydata_bez_zmian_w_repozytorium(self) -> None:
        glowa = self.s.head()
        blad = self.odmowa(self.podglad, {"code-cli:flaga:--settings": "/tmp/x.json"})
        self.assertEqual(blad.kod, "cel-niedozwolony")
        self.assertIn("wylicza składanie", blad.komunikat)
        self.assertEqual(self.s.head(), glowa)
        self.assertFalse((self.s.katalog_miejsca() / "flagi.json").exists())

    def test_odmowa_funkcji_zmian_code_cli_przechodzi_bez_zapisu(self) -> None:
        blad = self.odmowa(self.podglad, {"code-cli:flaga:--model": "claude-sonnet-5-5"})
        self.assertEqual(blad.kod, "cel-niedozwolony")
        self.assertIn("wyliczana", blad.komunikat)

    def test_odmowa_funkcji_zmian_code_cli_przechodzi_do_podgladu(self) -> None:
        def odmawiaj(*_: Any, **__: Any) -> None:
            raise BladAkcji("blad-wykonania", "Katalog Code CLI jest nieczytelny.")

        with mock.patch.object(config_zmiany, "zastosuj_code_cli", odmawiaj):
            blad = self.odmowa(self.podglad, {"code-cli:zmienna:DISABLE_TELEMETRY": "1"})
        self.assertEqual((blad.kod, blad.komunikat), ("blad-wykonania", "Katalog Code CLI jest nieczytelny."))

    def test_odmowy_nowego_ukladu(self) -> None:
        self.assertEqual(self.odmowa(self.podglad, {"uprawnienia.tryb": "plan"}).kod, "zle-zadanie")
        self.assertEqual(self.odmowa(self.podglad, {}, tresc={"styl": "Krótko."}).kod, "zle-zadanie")
        self.assertEqual(self.odmowa(self.podglad, {"code-cli:narzedzie:Bash": True}).kod, "zle-zadanie")
        self.assertEqual(self.odmowa(self.podglad, {"code-cli:zmienna:X": "1"}, baza="zla").kod, "cel-zmienil-sie")

    def test_szczegoly_miejsca_nowego_ukladu(self) -> None:
        szczegoly = zapis.szczegoly_miejsca(self.s.u, ID)
        self.assertEqual(szczegoly["uklad"], "nowy")
        self.assertEqual(set(szczegoly["pliki"]), set(PLIKI_MIEJSCA))
        self.assertEqual(szczegoly["pliki"]["hooki.json"], PLIKI_NOWEGO_MIEJSCA["hooki.json"])
        self.assertEqual(szczegoly["pola"], PLIKI_NOWEGO_MIEJSCA["profile.json"])
        self.assertEqual((szczegoly["sekcje"], szczegoly["bledy_plikow"], szczegoly["powod_tylko_odczytu"]), ([], [], None))
        self.assertTrue(szczegoly["wersja"].startswith(self.s.head() + ":"))


class TestZnacznikaWersji(PodstawaNowegoUkladu):
    def test_znacznik_zmienia_kazdy_plik_takze_niezatwierdzony_i_nowy(self) -> None:
        wersje = {zapis.wersja_miejsca(self.s.u, "diagnostic", "asystent")}
        for nazwa, tresc in (("skille.json", '{"skille": []}\n'), ("hooki.json", '{"z_polityki_serwera": false}\n'), ("instrukcja.json", "{}\n")):
            (self.s.katalog_miejsca() / nazwa).write_text(tresc, encoding="utf-8")
            wersje.add(zapis.wersja_miejsca(self.s.u, "diagnostic", "asystent"))
        self.assertEqual(len(wersje), 4)
        git(self.s.korzen, "add", "-A")
        git(self.s.korzen, "commit", "--quiet", "-m", "Ręczna zmiana")
        self.assertTrue(zapis.wersja_miejsca(self.s.u, "diagnostic", "asystent").startswith(self.s.head() + ":"))

    def test_zmiana_innego_pliku_miejsca_po_podgladzie_blokuje_zapis(self) -> None:
        podglad = self.podglad({"code-cli:zmienna:DISABLE_TELEMETRY": "1"})
        (self.s.katalog_miejsca() / "skille.json").write_text('{"skille": ["standardy-nazewnictwa"]}\n', encoding="utf-8")
        git(self.s.korzen, "add", "-A")
        git(self.s.korzen, "commit", "--quiet", "-m", "Skille dopisane ręcznie")
        przygotowanie = self.odmowa(config_akcje.przygotuj, self.s.k, self.s.u, config_akcje.ZAPISZ, {"miejsce": ID, "propozycja": podglad["propozycja"]})
        self.assertEqual(przygotowanie.kod, "cel-zmienil-sie")
        self.assertEqual(self.odmowa(self.zapisz, podglad).kod, "cel-zmienil-sie")
        self.assertFalse((self.s.katalog_miejsca() / "zmienne.json").exists())

    def test_reczna_niezatwierdzona_zmiana_blokuje_zapis(self) -> None:
        podglad = self.podglad({"code-cli:zmienna:DISABLE_TELEMETRY": "1"})
        (self.s.katalog_miejsca() / "hooki.json").write_text("{}\n", encoding="utf-8")
        self.assertEqual(self.odmowa(self.zapisz, podglad).kod, "cel-niedozwolony")

    def test_zmiana_ukladu_miejsca_po_podgladzie_blokuje_zapis(self) -> None:
        propozycja = zapis.przygotuj_propozycje(self.s.k, self.s.u, {"miejsce": ID, "pola": {"code-cli:zmienna:A": "1"}})
        zapisana = zapis.wczytaj_propozycje(self.s.u, propozycja["propozycja"])
        self.assertEqual(zapisana["uklad"], "nowy")
        zapisana["uklad"] = "dawny"
        (self.s.u.katalog_danych_config / "propozycje" / f"{propozycja['propozycja']}.json").write_text(json.dumps(zapisana), encoding="utf-8")
        self.assertEqual(self.odmowa(self.zapisz, propozycja).kod, "cel-zmienil-sie")


class TestBezDowiazan(PodstawaNowegoUkladu):
    def test_plik_miejsca_bedacy_dowiazaniem_nie_jest_zapisywany(self) -> None:
        obcy = self.katalog / "obcy.json"
        obcy.write_text('{"ustaw": {}}\n', encoding="utf-8")
        (self.s.katalog_miejsca() / "zmienne.json").symlink_to(obcy)
        self.assertEqual(self.odmowa(self.podglad, {"code-cli:zmienna:DISABLE_TELEMETRY": "1"}).kod, "cel-niedozwolony")
        blad = self.odmowa(zapis._zapisz_pliki, self.s.u, "diagnostic", "asystent", {"zmienne.json": '{"ustaw": {"A": "1"}}\n'})
        self.assertEqual(blad.kod, "cel-niedozwolony")
        self.assertEqual(obcy.read_text(encoding="utf-8"), '{"ustaw": {}}\n')

    def test_katalog_miejsca_bedacy_dowiazaniem_nie_jest_zapisywany(self) -> None:
        prawdziwy = self.katalog / "prawdziwy-katalog"
        os.rename(self.s.katalog_miejsca(), prawdziwy)
        self.s.katalog_miejsca().symlink_to(prawdziwy)
        przed = (prawdziwy / "narzedzia.json").read_text(encoding="utf-8")
        blad = self.odmowa(zapis._zapisz_pliki, self.s.u, "diagnostic", "asystent", {"narzedzia.json": "{}\n"})
        self.assertEqual(blad.kod, "cel-niedozwolony")
        self.assertEqual((prawdziwy / "narzedzia.json").read_text(encoding="utf-8"), przed)

    def test_tylko_dziewiec_plikow_nowego_ukladu(self) -> None:
        for sciezka in ("README.md", "tresc/styl.md", "../danaco-diagnostic/asystent/profile.json", "agenci/wykonawca.md", "polityka.json.nowy", "polityka/polityka.json"):
            self.assertEqual(self.odmowa(zapis._zapisz_pliki, self.s.u, "diagnostic", "asystent", {sciezka: "x"}).kod, "cel-niedozwolony", sciezka)


class TestHistoriiICofniecia(PodstawaNowegoUkladu):
    def test_historia_i_cofniecie_zmiany_istniejacych_plikow(self) -> None:
        przed = self.s.stan_plikow()
        self.zapisz(self.podglad({"nazwa": "Asystent diagnostyki", "code-cli:narzedzie:Grep": True, "code-cli:ustawienie:permissions.defaultMode": "plan"}))
        zmiana = config_historia.historia(self.s.u, {"miejsce": ID, "limit": 5})["zmiany"][0]
        self.assertEqual((zmiana["miejsca"], zmiana["mozna_cofnac"]), ([ID], True))
        self.assertEqual(len(zmiana["pliki"]), 3)
        wynik = config_akcje.wykonaj(self.s.k, self.s.u, config_akcje.COFNIJ, {"commit": zmiana["commit"]})
        self.assertIn("Cofnięto", wynik["komunikat"])
        self.assertEqual(self.s.stan_plikow(), przed)
        self.assertFalse(config_historia.historia(self.s.u, {"miejsce": ID, "limit": 5})["zmiany"][1]["mozna_cofnac"])

    def test_zmiana_tworzaca_plik_jest_cofana_usunieciem_pliku(self) -> None:
        """Szczegółowe scenariusze cofnięcia utworzenia pliku (polityka.json, odmowy, nieudana próba): `test_config_code_cli_cofniecie`."""
        przed = self.s.stan_plikow()
        self.zapisz(self.podglad({"code-cli:zmienna:DISABLE_TELEMETRY": "1"}))
        self.assertTrue((self.s.katalog_miejsca() / "zmienne.json").exists())
        wynik = zapis.cofnij(self.s.k, self.s.u, {"commit": self.s.head()})
        self.assertIn("usunięto plik zmienne.json", wynik["komunikat"])
        self.assertEqual(self.s.stan_plikow(), przed)


class TestDawnegoUkladu(PrzypadekZKatalogiem):
    def test_pozycje_code_cli_dawnego_miejsca_sa_tylko_do_odczytu(self) -> None:
        zaufany_katalog_testu(self)
        from .test_config_zapis import Serwer

        s = Serwer(self.katalog, "danaco-nexus")
        with self.assertRaises(BladAkcji) as kontekst:
            zapis.przygotuj_propozycje(s.k, s.u, {"miejsce": ID, "pola": {"code-cli:zmienna:DISABLE_TELEMETRY": "1"}})
        self.assertEqual(kontekst.exception.kod, "cel-niedozwolony")
        self.assertIn(zapis.POWOD_DAWNEGO_UKLADU, kontekst.exception.komunikat)
        szczegoly = zapis.szczegoly_miejsca(s.u, ID)
        self.assertEqual((szczegoly["uklad"], szczegoly["powod_tylko_odczytu"]), ("dawny", zapis.POWOD_DAWNEGO_UKLADU))
        self.assertEqual(szczegoly["pliki"]["profile.json"], szczegoly["pola"])
        self.assertEqual(szczegoly["pliki"]["zmienne.json"], {})
        self.assertNotIn(":", szczegoly["wersja"])


def pozycja_code_cli(identyfikator: str, plik: str, sciezka: str, typ: str, **reszta: Any) -> dict[str, Any]:
    rodzaj, nazwa = identyfikator.split(":", 1)
    return {
        "id": identyfikator, "rodzaj": rodzaj, "nazwa": nazwa, "plik": plik, "sciezka": sciezka, "wyliczana": False, "zabronione": False, "powod": "",
        "zakazane_wartosci": [], "edytowalna": True, "grupa": "proba", "decyzja": "ustawic", "co_robi": "Opis.", "polecam": "Zalecenie.", "dlaczego": "Powód.",
        "typ": typ, "domyslna_silnika": "", "istnieje_w_wersji": True, "start": {"wlasciciel": None, "aplikacje": None},
        "zrodlo_startu": {"wlasciciel": "zalecenie", "aplikacje": "zalecenie"}, **reszta,
    }


KATALOG_CODE_CLI_PROBNY = {"format": 1, "wersja_silnika": "2.1.296", "pozycje": [
    pozycja_code_cli("zmienna:DISABLE_TELEMETRY", "zmienne.json", "ustaw.DISABLE_TELEMETRY", "tekst", plik_polityki="polityka.json", sciezka_polityki="env.DISABLE_TELEMETRY"),
    pozycja_code_cli("narzedzie:Grep", "narzedzia.json", "wbudowane", "logiczny", znaczenie={"true": "dostępne", "false": "wyłączone"}),
    pozycja_code_cli("ustawienie:autoCompactWindow", "ustawienia.json", "autoCompactWindow", "liczba", min=100000, max=1000000,
                     plik_polityki="polityka.json", sciezka_polityki="autoCompactWindow"),
    pozycja_code_cli("flaga:--model", "flagi.json", "ustaw.--model", "tekst", wyliczana=True, edytowalna=False,
                    powod="Flagę wylicza składanie z pola model pliku miejsca."),
]}


class TestZPrawdziwaFunkcjaZmian(PrzypadekZKatalogiem):
    """Ta sama droga zapisu z `config_zmiany.zastosuj_code_cli` i katalogiem Code CLI z `config_katalog.zbuduj` (bez mocka)."""

    def setUp(self) -> None:
        super().setUp()
        zaufany_katalog_testu(self)
        self.s = SerwerNowegoUkladu(self.katalog)
        plik = self.s.korzen / "danaco-code-cli-config" / "opcje" / "code-cli.json"
        plik.write_text(serializuj(KATALOG_CODE_CLI_PROBNY), encoding="utf-8")
        git(self.s.korzen, "add", "-A")
        git(self.s.korzen, "commit", "--quiet", "-m", "Katalog Code CLI")

    def test_zapis_dwoch_plikow_przez_katalog_code_cli(self) -> None:
        podglad = zapis.przygotuj_propozycje(self.s.k, self.s.u, {"miejsce": ID, "pola": {"code-cli:zmienna:DISABLE_TELEMETRY": "1", "code-cli:narzedzie:Grep": True}})
        self.assertEqual(podglad["pliki_zmienione"], ["narzedzia.json", "zmienne.json"])
        config_akcje.wykonaj(self.s.k, self.s.u, config_akcje.ZAPISZ, {"miejsce": ID, "propozycja": podglad["propozycja"]})
        self.assertEqual(self.s.plik("zmienne.json"), serializuj({"ustaw": {"DISABLE_TELEMETRY": "1"}}))
        self.assertEqual(json.loads(self.s.plik("narzedzia.json"))["wbudowane"], ["Bash", "Grep", "Read"])
        self.assertIn("DISABLE_TELEMETRY=1", self.s.zlozony("zmienne.txt"))
        with self.assertRaises(BladAkcji) as kontekst:
            zapis.przygotuj_propozycje(self.s.k, self.s.u, {"miejsce": ID, "pola": {"code-cli:flaga:--model": "claude-sonnet-5-5"}})
        self.assertEqual(kontekst.exception.kod, "cel-niedozwolony")


    def test_ryzyko_pozycji_code_cli_w_polach_bezpieczenstwa_miejsca(self) -> None:
        def roznica(plik: str, sciezka: str) -> dict[str, Any]:
            return {"pole": f"code-cli:pole_miejsca:{sciezka}", "etykieta": sciezka, "plik": plik, "sciezka": sciezka, "bylo": None, "jest": "x"}

        for sciezka in ("terytorium", "terytorium.zakres", "konto", "izolacja", "szablon", "wyjatek"):
            self.assertEqual(zapis.ryzyko_zmiany([roznica("profile.json", sciezka)])["poziom"], "srednie", sciezka)
        for sciezka in ("nazwa", "limity", "pamiec"):
            self.assertEqual(zapis.ryzyko_zmiany([roznica("profile.json", sciezka)])["poziom"], "niskie", sciezka)
        self.assertEqual(zapis.ryzyko_zmiany([roznica("ustawienia.json", "autoCompactWindow")])["poziom"], "srednie")
        self.assertEqual(zapis.ryzyko_zmiany([roznica("zmienne.json", "ustaw.DISABLE_TELEMETRY")])["poziom"], "niskie")

    def zatwierdz_plik_miejsca(self, nazwa: str, dane: dict[str, Any]) -> None:
        (self.s.katalog_miejsca() / nazwa).write_text(serializuj(dane), encoding="utf-8")
        git(self.s.korzen, "add", "-A")
        git(self.s.korzen, "commit", "--quiet", "-m", f"Plik {nazwa} w miejscu")

    def test_przeniesienie_pozycji_do_polityki_jednym_zatwierdzeniem(self) -> None:
        ustawienia = {**json.loads(self.s.plik("ustawienia.json")), "autoCompactWindow": 400000}
        self.zatwierdz_plik_miejsca("ustawienia.json", ustawienia)
        poziom = {"code-cli:ustawienie:autoCompactWindow": "polityka"}
        podglad = zapis.przygotuj_propozycje(self.s.k, self.s.u, {"miejsce": ID, "pola": {"code-cli:ustawienie:autoCompactWindow": 500000}, "poziomy": poziom})
        self.assertEqual(podglad["pliki_zmienione"], ["polityka.json", "ustawienia.json"])
        roznica = podglad["roznice_pol"][0]
        self.assertEqual((roznica["bylo"], roznica["jest"], roznica["poziom_bylo"], roznica["poziom_jest"], roznica["plik"], roznica["plik_bylo"]),
                         (400000, 500000, "miejsce", "polityka", "polityka.json", "ustawienia.json"))
        self.assertEqual(podglad["ryzyko"]["poziom"], "srednie")
        okno = config_akcje.przygotuj(self.s.k, self.s.u, config_akcje.ZAPISZ, {"miejsce": ID, "propozycja": podglad["propozycja"]})
        self.assertIn("400000 (poziom: miejsce) → 500000 (poziom: polityka)", str(okno), "okno potwierdzenia wymienia zmianę poziomu")
        config_akcje.wykonaj(self.s.k, self.s.u, config_akcje.ZAPISZ, {"miejsce": ID, "propozycja": podglad["propozycja"]})
        self.assertEqual(json.loads(self.s.plik("polityka.json")), {"autoCompactWindow": 500000})
        self.assertNotIn("autoCompactWindow", json.loads(self.s.plik("ustawienia.json")))
        self.assertEqual(sorted(p for p in git(self.s.korzen, "show", "--name-only", "--format=", "HEAD").splitlines() if p),
                         [f"{SCIEZKA_NOWA}/polityka.json", f"{SCIEZKA_NOWA}/ustawienia.json"])
        odczyt = zapis.szczegoly_miejsca(self.s.u, ID)
        self.assertEqual(odczyt["pliki"]["polityka.json"], {"autoCompactWindow": 500000})
        self.assertIn(":", odczyt["wersja"])

    def test_zmiana_wartosci_zostaje_w_polityce_a_powrot_przenosi_z_powrotem(self) -> None:
        self.zatwierdz_plik_miejsca("polityka.json", {"env": {"DISABLE_TELEMETRY": "1"}, "language": "polski"})
        podglad = zapis.przygotuj_propozycje(self.s.k, self.s.u, {"miejsce": ID, "pola": {"code-cli:zmienna:DISABLE_TELEMETRY": "0"}})
        self.assertEqual(podglad["pliki_zmienione"], ["polityka.json"], "bez wskazanego poziomu pozycja zostaje tam, gdzie jest")
        self.assertEqual(json.loads(zapis.wczytaj_propozycje(self.s.u, podglad["propozycja"])["pliki"]["polityka.json"]), {"env": {"DISABLE_TELEMETRY": "0"}, "language": "polski"})
        powrot = zapis.przygotuj_propozycje(self.s.k, self.s.u, {"miejsce": ID, "poziomy": {"code-cli:zmienna:DISABLE_TELEMETRY": "miejsce"}})
        self.assertEqual(powrot["pliki_zmienione"], ["polityka.json", "zmienne.json"], "poziom bez nowej wartości przenosi bieżącą wartość")
        pliki = zapis.wczytaj_propozycje(self.s.u, powrot["propozycja"])["pliki"]
        self.assertEqual(json.loads(pliki["zmienne.json"]), {"ustaw": {"DISABLE_TELEMETRY": "1"}})
        self.assertEqual(json.loads(pliki["polityka.json"]), {"language": "polski"}, "pusty `env` znika razem z ostatnią zmienną")

    def test_poziomy_odmowy(self) -> None:
        def odmowa(zadanie: dict[str, Any]) -> BladAkcji:
            with self.assertRaises(BladAkcji) as kontekst:
                zapis.przygotuj_propozycje(self.s.k, self.s.u, {"miejsce": ID, **zadanie})
            return kontekst.exception

        self.assertEqual(odmowa({"pola": {"code-cli:narzedzie:Grep": True}, "poziomy": {"code-cli:narzedzie:Grep": "polityka"}}).kod, "cel-niedozwolony")
        self.assertEqual(odmowa({"pola": {"code-cli:zmienna:DISABLE_TELEMETRY": "1"}, "poziomy": {"code-cli:zmienna:DISABLE_TELEMETRY": "inny"}}).kod, "zle-zadanie")
        self.assertEqual(odmowa({"poziomy": {"nazwa": "polityka"}}).kod, "zle-zadanie")
        self.assertEqual(odmowa({"poziomy": ["code-cli:zmienna:DISABLE_TELEMETRY"]}).kod, "zle-zadanie")
        self.assertEqual(odmowa({"pola": {"code-cli:flaga:--model": "x"}, "poziomy": {"code-cli:flaga:--model": "polityka"}}).kod, "cel-niedozwolony")

    def test_podglad_pokazuje_wartosc_z_pliku_jako_bylo(self) -> None:
        plik = self.s.katalog_miejsca() / "ustawienia.json"
        plik.write_text(serializuj({**json.loads(plik.read_text(encoding="utf-8")), "autoCompactWindow": 400000}), encoding="utf-8")
        git(self.s.korzen, "add", "-A")
        git(self.s.korzen, "commit", "--quiet", "-m", "Okno skracania w pliku miejsca")
        podglad = zapis.przygotuj_propozycje(self.s.k, self.s.u, {"miejsce": ID, "pola": {"code-cli:ustawienie:autoCompactWindow": 500000}})
        self.assertEqual([(r["pole"], r["bylo"], r["jest"]) for r in podglad["roznice_pol"]], [("code-cli:ustawienie:autoCompactWindow", 400000, 500000)])


class TestTrasHttp(PodstawaApiConfig):
    """Droga właściciela: sesja, odczyt miejsca, podgląd i zapis przez okno akcji na serwerze HTTP usługi, dla miejsca w nowym układzie."""

    def setUp(self) -> None:
        super().setUp()
        mock_zmiany = mock.patch.object(config_zmiany, "zastosuj_code_cli", mock_zastosuj_code_cli, create=True)
        mock_zmiany.start()
        self.addCleanup(mock_zmiany.stop)
        zapisz_miejsce_nowe(self.korzen / "danaco-code-cli-config", ID, copy.deepcopy(PLIKI_NOWEGO_MIEJSCA))
        git(self.korzen, "add", "-A")
        git(self.korzen, "commit", "--quiet", "-m", "Miejsce w nowym układzie")
        zapisz_mock_nowego_ukladu(self.katalog / "danaco-code-cli", self.magazyn, self.korzen / "danaco-code-cli-config")

    def test_odczyt_podglad_i_zapis_przez_okno_akcji(self) -> None:
        status, miejsce = self.get(f"/api/danaco-config/miejsce?id={ID}")
        self.assertEqual(status, 200, miejsce)
        self.assertEqual((miejsce["uklad"], miejsce["pliki"]["narzedzia.json"]["wbudowane"]), ("nowy", ["Bash", "Read"]))
        status, podglad = self.post("/api/danaco-config/podglad", {"miejsce": ID, "pola": ZMIANA_TRZECH_PLIKOW, "baza": miejsce["wersja"]})
        self.assertEqual(status, 200, podglad)
        self.assertEqual(podglad["pliki_zmienione"], ["narzedzia.json", "profile.json", "zmienne.json"])
        status, opis = self.post("/api/akcje/przygotuj", {"serwer": self.u.serwer, "akcja": config_akcje.ZAPISZ, "cel": {"miejsce": ID, "propozycja": podglad["propozycja"]}})
        self.assertEqual(status, 200, opis)
        status, wynik = self.post("/api/akcje/wykonaj", {"token": opis["token"]})
        self.assertEqual(status, 200, wynik)
        katalog = self.korzen / SCIEZKA_NOWA
        self.assertEqual((katalog / "zmienne.json").read_text(encoding="utf-8"), serializuj({"ustaw": {"DISABLE_TELEMETRY": "1"}}))
        self.assertEqual(json.loads((katalog / "narzedzia.json").read_text(encoding="utf-8"))["wbudowane"], ["Bash", "Grep", "Read"])
        self.assertEqual(git(self.korzen, "status", "--porcelain"), "")
        status, po_zapisie = self.get(f"/api/danaco-config/miejsce?id={ID}")
        self.assertNotEqual(po_zapisie["wersja"], miejsce["wersja"])
        self.assertEqual(po_zapisie["historia"][0]["miejsca"], [ID])


class TestDanychProbnych(PrzypadekZKatalogiem):
    def test_dane_code_cli_dla_interfejsu(self) -> None:
        from . import dane_config

        dane = dane_config.dane_code_cli(self.katalog / "dane", 1_800_000_000.0)
        self.assertEqual((dane["miejsce"]["uklad"], dane["miejsce_dawne"]["uklad"]), ("nowy", "dawny"))
        self.assertEqual(dane["podglad"]["odpowiedz"]["pliki_zmienione"], ["narzedzia.json", "profile.json", "zmienne.json"])
        self.assertTrue(dane["wynik"]["szczegoly"]["zlozono"])
        self.assertEqual(dane["miejsce_po_zapisie"]["pliki"]["zmienne.json"], {"ustaw": {"DISABLE_TELEMETRY": "1"}})
        self.assertNotIn(str(self.katalog), json.dumps(dane, ensure_ascii=False))
        self.assertEqual(dane, dane_config.dane_code_cli(self.katalog / "dane-2", 1_800_000_000.0))
