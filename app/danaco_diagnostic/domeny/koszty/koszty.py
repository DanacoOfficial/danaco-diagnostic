"""Koszty i limity: zużycie kont modelu per sesja, agent, projekt, konto i dzień, limity z `limits.json` i alarmy 80 % / 100 %.

Źródła (tylko odczyt): transkrypty Code CLI kont `danaco-official`, `danaco-agent`, `danaco-diagnostic-agent` (sesje główne, podagenci `subagents/agent-*.jsonl` i profile agentów
w tle), `agent.json` agentów w tle (`koszt_usd`, `budget_usd`), `danaco-cache/system/model-accounts/state.json` (konta modelu: zużycie w oknie 5 h i 7 dni, odnowienia)
oraz sprawy do rozstrzygnięcia z `danaco-cache/system/work-decisions/` (sprawa `l1` po przekroczeniu limitu). Koszt liczy się z `usage` każdej odpowiedzi modelu
dokładnie raz: wpisy asystenta o tym samym `message.id` to bloki jednej odpowiedzi (wpis z największym `output_tokens`); bez tego koszt rośnie o ok. 26 %.

Agregacja (`agreguj`, polecenie `danaco-diagnostic koszty`, timer co 5 minut albo przy odczycie starszym niż 5 minut) działa w osobnym procesie, strumieniowo i
przyrostowo po przesunięciach w plikach (≤ 40 MB pamięci); wynik to `data/costs/current.json` i `data/costs/day-<data>.json`. Cennik pochodzi z `cost-rates.json`
(własność części A: najpierw `danaco-config/danaco-server-config/hooks/work-mode/cost-rates.json`, potem kopia robocza `diagnostic-config/cost-rates.json`, na końcu
cennik wbudowany); zgodność z CLI do centa jest testem.

Panel tylko pokazuje zużycie wobec limitu i zgłasza alarmy (przez `data/kontrole/koszty.json`); jedyny skutek przekroczenia egzekwuje program hooków części A:
zatrzymanie pracy, `limit-raport.md` i sprawa `l1` w `/nadzor-decyzje`.
"""

import json
import re
import socket
import subprocess
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from ...kontekst import iso, unix_z_iso
from ...pliki import zapisz_atomowo
from ...rdzen.bledy import BladAkcji

# Wartości wpisane na stałe: korzeń serwera z nazwy hosta i konta z transkryptami Code CLI (katalog konta nazywa się tak jak użytkownik; asystent panelu to
# `danaco-diagnostic-agent`). Do przeniesienia do ustawień w następnej iteracji (D-56).
SERWER = socket.gethostname().split(".")[0]
KORZEN_SERWERA = Path("/") / SERWER
KONTA_TRANSKRYPTOW = ("danaco-official", "danaco-agent", "danaco-diagnostic-agent")
SCIEZKA_CENNIKA = "danaco-server-config/hooks/work-mode/cost-rates.json"
PROG_OSTRZEZENIA = 0.8
# Konto modelu z oknem 5 h albo 7 dni wykorzystanym w co najmniej 95 % nie liczy się jako wolne (brak zapasu na nową pracę).
PROG_KONTA_WOLNEGO = 0.95
WAZNOSC_AGREGACJI_S = 300
ZACHOWANIE_SESJI_DNI = 45
ZACHOWANIE_DNI = 60
MAKS_SESJI_W_WYNIKU = 300
MAKS_AGENTOW_W_WYNIKU = 150
MAKS_POZYCJI = 200
GRUPY = ("session", "day", "account", "model", "agent", "project")
WZOR_DATY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
# Katalogi sesji agentów w tle mają postać `RRRR-MM-DD-<skrót>`; skrót sesji pomija datę, żeby etykiety agentów, sesji i zespołów wskazywały tę samą sesję.
WZOR_DATY_W_NAZWIE = re.compile(r"^\d{4}-\d{2}-\d{2}-")
DLUGOSC_SKROTU_SESJI = 8
# Stawka cennika bez potwierdzenia dostawcy (`basis: assumption`): kwoty liczone nią są oznaczane jako szacunkowe.
PODSTAWA_SZACUNKOWA = "assumption"
ETYKIETY_ZNANE = ("sonnet-5-5", "opus-5-5", "opus-4-8", "haiku")
POLA_STAWKI = ("input", "output", "cache_read", "cache_write_5m", "cache_write_1h")
CENNIK_WBUDOWANY: dict[str, Any] = {
    "default_model": "sonnet-5-5",
    "models": {
        "sonnet-5-5": {"input": 2.0, "output": 10.0, "cache_read": 0.1, "cache_write_5m": 2.5, "cache_write_1h": 4.0, "basis": "regression"},
        "opus-5-5": {"input": 4.0, "output": 20.0, "cache_read": 0.2, "cache_write_5m": 5.0, "cache_write_1h": 8.0, "basis": "regression"},
        "opus-4-8": {"input": 4.0, "output": 20.0, "cache_read": 0.2, "cache_write_5m": 5.0, "cache_write_1h": 8.0, "basis": "assumption"},
        "haiku": {"input": 1.0, "output": 5.0, "cache_read": 0.05, "cache_write_5m": 1.25, "cache_write_1h": 2.0, "basis": "assumption"},
    },
}


class BladKosztow(BladAkcji):
    """Błąd odczytu kosztów (niepoprawny zakres dat albo grupa) z kodem odpowiedzi API i komunikatem po polsku; jak każdy `BladAkcji`."""


def teraz_iso(chwila: float | None = None) -> str:
    """Czas w zapisie „RRRR-MM-DDTGG:MM:SSZ” (UTC) — ten sam co w całym programie (`kontekst.iso`); doby kosztów liczą się w UTC (D-27)."""
    return str(iso(time.time() if chwila is None else chwila))


def skrot_sesji(nazwa: Any) -> str:
    """Krótki identyfikator sesji wspólny dla sesji, agentów i zespołów: pierwsze 8 znaków identyfikatora po pominięciu daty z nazwy katalogu agenta."""
    return WZOR_DATY_W_NAZWIE.sub("", str(nazwa or ""))[:DLUGOSC_SKROTU_SESJI]


def modele_szacunkowe(cennik: dict[str, Any] | None) -> set[str]:
    """Etykiety modeli, których stawki w cenniku są szacunkowe (`basis: assumption`); także dla cennika z `current.json` (`podstawa`)."""
    if not isinstance(cennik, dict):
        return set()
    modele = cennik.get("models") if isinstance(cennik.get("models"), dict) else {}
    podstawa = cennik.get("podstawa") if isinstance(cennik.get("podstawa"), dict) else {}
    return {m for m, s in modele.items() if isinstance(s, dict) and s.get("basis") == PODSTAWA_SZACUNKOWA} | {m for m, b in podstawa.items() if b == PODSTAWA_SZACUNKOWA}


def _czytaj_json(sciezka: Path) -> Any:
    try:
        return json.loads(sciezka.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def zapisz_json(sciezka: Path, dane: Any, tryb: int = 0o644) -> None:
    """Zapis JSON (zwarty) przez wspólny zapis atomowy programu (`pliki.zapisz_atomowo`)."""
    zapisz_atomowo(sciezka, json.dumps(dane, ensure_ascii=False, separators=(",", ":")), tryb)


# --- cennik -------------------------------------------------------------------------------------------------------------

def _cennik_poprawny(dane: Any) -> bool:
    if not isinstance(dane, dict) or not isinstance(dane.get("models"), dict) or dane.get("default_model") not in dane["models"]:
        return False
    return all(isinstance(m, dict) and all(isinstance(m.get(p), (int, float)) and not isinstance(m.get(p), bool) and m[p] >= 0 for p in POLA_STAWKI) for m in dane["models"].values())


def _cennik_z_kontraktu_a(dane: Any) -> Any:
    """Cennik w kształcie kontraktu części A (`cost-rates.json`: `unknown_model_rates`, stawki `cache_creation` = zapis 1 h i `cache_creation_5m`) → kształt wewnętrzny
    (`default_model`, `cache_write_1h`, `cache_write_5m`). Inny kształt wraca bez zmian (kopia robocza, cennik wbudowany)."""
    if not isinstance(dane, dict) or "default_model" in dane or not isinstance(dane.get("models"), dict):
        return dane
    modele = {}
    for nazwa, m in dane["models"].items():
        if not isinstance(m, dict):
            return None
        modele[nazwa] = {"input": m.get("input"), "output": m.get("output"), "cache_read": m.get("cache_read"), "cache_write_5m": m.get("cache_creation_5m"), "cache_write_1h": m.get("cache_creation")}
    return {**dane, "default_model": dane.get("unknown_model_rates"), "models": modele}


KATALOG_PLIKOW_STARTOWYCH = "diagnostic-config"


def katalog_pakietu() -> Path:
    """Katalog pakietu `danaco_diagnostic` niezależnie od głębokości tego modułu w pakiecie (po przeniesieniu do `domeny/` wynik jest ten sam)."""
    katalog = Path(__file__).resolve().parent
    while katalog.name != "danaco_diagnostic" and katalog.parent != katalog:
        katalog = katalog.parent
    return katalog


def plik_startowy(nazwa: str) -> Path:
    """Plik startowy z `diagnostic-config/` (kopie schematów i cennika, z którymi program rusza bez repozytorium konfiguracji): w zainstalowanym programie
    katalog leży obok pakietu (`app/diagnostic-config`), w repozytorium w jego korzeniu. Jedno miejsce wyszukiwania dla kosztów, limitów i hooków."""
    pakiet = katalog_pakietu()
    for korzen in (pakiet.parent, pakiet.parent.parent):
        if (korzen / KATALOG_PLIKOW_STARTOWYCH / nazwa).is_file():
            return korzen / KATALOG_PLIKOW_STARTOWYCH / nazwa
    return pakiet.parent.parent / KATALOG_PLIKOW_STARTOWYCH / nazwa


def plik_startowy_cennika() -> Path:
    return plik_startowy("cost-rates.json")


def wczytaj_cennik(korzen_config: Path | None = None, kopia: Path | None = None) -> dict[str, Any]:
    """Cennik z pierwszego poprawnego źródła: danaco-config (część A), kopia robocza części B, cennik wbudowany; `zrodlo` mówi, skąd."""
    kandydaci = []
    if korzen_config is not None:
        kandydaci.append(("danaco-config", korzen_config / SCIEZKA_CENNIKA))
    kandydaci.append(("kopia-robocza", kopia or plik_startowy_cennika()))
    for zrodlo, sciezka in kandydaci:
        dane = _cennik_z_kontraktu_a(_czytaj_json(sciezka))
        if _cennik_poprawny(dane):
            return {"default_model": dane["default_model"], "models": dane["models"], "zrodlo": zrodlo}
    return {**CENNIK_WBUDOWANY, "zrodlo": "wbudowany"}


def etykieta_modelu(model: Any, cennik: dict[str, Any]) -> str | None:
    """Etykieta cennikowa modelu; `inny:<nazwa>` dla modelu spoza cennika (liczony stawkami modelu domyślnego); None dla wpisów syntetycznych."""
    m = (model or "").lower() if isinstance(model, str) else ""
    if not m or m.startswith("<"):
        return None
    for nazwa in cennik["models"]:
        if nazwa in m:
            return nazwa
    return "inny:" + re.sub(r"^[a-z]+-", "", m)[:40]


def koszt_odpowiedzi(etykieta: str, usage: dict[str, Any], cennik: dict[str, Any]) -> float:
    """Koszt jednej odpowiedzi modelu (USD) z jej `usage`; zapis cache bez rozbicia 5 min / 1 h liczy się jako 5 min."""
    stawki = cennik["models"].get(etykieta) or cennik["models"][cennik["default_model"]]
    cc = usage.get("cache_creation") if isinstance(usage.get("cache_creation"), dict) else {}
    w1 = cc.get("ephemeral_1h_input_tokens", 0) or 0
    w5 = cc.get("ephemeral_5m_input_tokens", 0) or 0
    razem = usage.get("cache_creation_input_tokens", 0) or 0
    if w1 + w5 < razem:
        w5 += razem - (w1 + w5)
    return ((usage.get("input_tokens", 0) or 0) * stawki["input"] + (usage.get("output_tokens", 0) or 0) * stawki["output"]
            + (usage.get("cache_read_input_tokens", 0) or 0) * stawki["cache_read"] + w5 * stawki["cache_write_5m"] + w1 * stawki["cache_write_1h"]) / 1e6


# --- transkrypty ---------------------------------------------------------------------------------------------------------

def katalogi_projektow(korzen: Path = KORZEN_SERWERA, konta: tuple[str, ...] = KONTA_TRANSKRYPTOW) -> list[tuple[str, str, Path]]:
    """Katalogi `projects` z transkryptami: (konto, rodzaj źródła, katalog) dla sesji kont i profili agentów w tle."""
    wynik: list[tuple[str, str, Path]] = []
    for konto in konta:
        wynik.append((konto, "sesja", korzen / "danaco-users" / konto / ".claude" / "projects"))
        profile = korzen / "danaco-cache" / "accounts" / konto / "agenci-w-tle"
        try:
            wynik += [(konto, "agent", p / "profil-cli" / "projects") for p in sorted(profile.glob("*")) if (p / "profil-cli" / "projects").is_dir()]
        except OSError:
            pass
    return [w for w in wynik if w[2].is_dir()]


def transkrypty(katalog: Path) -> list[tuple[Path, str, bool]]:
    """Pliki transkryptów katalogu `projects`: (plik, identyfikator sesji, czy to podagent). Sesja główna: `<projekt>/<id>.jsonl`; podagenci: `<projekt>/<id>/subagents/agent-*.jsonl`."""
    wynik: list[tuple[Path, str, bool]] = []
    try:
        for projekt in sorted(p for p in katalog.iterdir() if p.is_dir()):
            wynik += [(p, p.stem, False) for p in sorted(projekt.glob("*.jsonl"))]
            wynik += [(p, p.parent.parent.name, True) for p in sorted(projekt.glob("*/subagents/agent-*.jsonl"))]
    except OSError:
        return wynik
    return wynik


def _kompaktowe_usage(usage: dict[str, Any]) -> dict[str, Any]:
    cc = usage.get("cache_creation") if isinstance(usage.get("cache_creation"), dict) else {}
    return {"i": usage.get("input_tokens", 0) or 0, "o": usage.get("output_tokens", 0) or 0, "cr": usage.get("cache_read_input_tokens", 0) or 0,
            "cw": usage.get("cache_creation_input_tokens", 0) or 0, "w5": cc.get("ephemeral_5m_input_tokens", 0) or 0, "w1": cc.get("ephemeral_1h_input_tokens", 0) or 0}


def _rozwin_usage(k: dict[str, Any]) -> dict[str, Any]:
    return {"input_tokens": k["i"], "output_tokens": k["o"], "cache_read_input_tokens": k["cr"], "cache_creation_input_tokens": k["cw"],
            "cache_creation": {"ephemeral_5m_input_tokens": k["w5"], "ephemeral_1h_input_tokens": k["w1"]}}


def _pusta_sesja(konto: str, zrodlo: str, projekt: str) -> dict[str, Any]:
    return {"konto": konto, "zrodlo": zrodlo, "projekt": projekt, "pierwszy": None, "ostatni": None, "tury": 0, "usd": 0.0, "sub_usd": 0.0, "sub_tury": 0,
            "tokeny": {"i": 0, "o": 0, "cr": 0, "cw": 0}, "modele": {}}


def _pusty_dzien() -> dict[str, Any]:
    return {"usd": 0.0, "tury": 0, "wg_modelu": {}, "wg_konta": {}, "sesje": {}}


class Agregator:
    """Stan agregacji: przesunięcia w plikach, otwarta (jeszcze nie zamknięta) odpowiedź każdego pliku, sumy sesji i dób."""

    def __init__(self, cennik: dict[str, Any], stan: dict[str, Any] | None = None) -> None:
        self.cennik = cennik
        stan = stan if isinstance(stan, dict) else {}
        self.pliki: dict[str, dict[str, Any]] = stan.get("pliki") if isinstance(stan.get("pliki"), dict) else {}
        self.sesje: dict[str, dict[str, Any]] = stan.get("sesje") if isinstance(stan.get("sesje"), dict) else {}
        self.dni: dict[str, dict[str, Any]] = stan.get("dni") if isinstance(stan.get("dni"), dict) else {}
        self.zmienione_dni: set[str] = set()
        # Ustawiane, gdy któryś transkrypt został zastąpiony krótszym plikiem: sum sesji z jego poprzedniej treści nie da się odjąć przyrostowo,
        # więc `agreguj` przelicza wszystko od zera w tym samym przebiegu (świeży stan zamiast podwójnego liczenia wierszy).
        self.wymaga_przebudowy = False

    def stan(self) -> dict[str, Any]:
        return {"wersja": 1, "pliki": self.pliki, "sesje": self.sesje, "dni": self.dni}

    def _dodaj(self, sesje: dict[str, dict[str, Any]], dni: dict[str, dict[str, Any]], opis: dict[str, Any], odpowiedz: dict[str, Any], zapamietaj: bool) -> None:
        etykieta = etykieta_modelu(odpowiedz["m"], self.cennik)
        if etykieta is None:
            return
        usage = _rozwin_usage(odpowiedz["u"])
        usd = koszt_odpowiedzi(etykieta, usage, self.cennik)
        klucz = f"{opis['konto']}/{opis['sesja']}"
        s = sesje.setdefault(klucz, _pusta_sesja(opis["konto"], opis["zrodlo"], opis["projekt"]))
        s["usd"] += usd
        s["tury"] += 1
        if opis["podagent"]:
            s["sub_usd"] += usd
            s["sub_tury"] += 1
        for pole, skrot in (("i", "i"), ("o", "o"), ("cr", "cr"), ("cw", "cw")):
            s["tokeny"][pole] += odpowiedz["u"][skrot]
        s["modele"][etykieta] = s["modele"].get(etykieta, 0.0) + usd
        czas = odpowiedz["t"]
        if czas:
            s["pierwszy"] = czas if not s["pierwszy"] or czas < s["pierwszy"] else s["pierwszy"]
            s["ostatni"] = czas if not s["ostatni"] or czas > s["ostatni"] else s["ostatni"]
        data = (czas or "")[:10]
        if WZOR_DATY.match(data):
            d = dni.setdefault(data, _pusty_dzien())
            d["usd"] += usd
            d["tury"] += 1
            d["wg_modelu"][etykieta] = d["wg_modelu"].get(etykieta, 0.0) + usd
            d["wg_konta"][opis["konto"]] = d["wg_konta"].get(opis["konto"], 0.0) + usd
            d["sesje"][klucz] = d["sesje"].get(klucz, 0.0) + usd
            if zapamietaj:
                self.zmienione_dni.add(data)

    def przetworz_plik(self, sciezka: Path, opis: dict[str, Any]) -> None:
        """Czyta nowe, kompletne wiersze pliku od zapamiętanego przesunięcia; odpowiedzi o tym samym `message.id` (kolejne wiersze) zlicza raz (wpis o największym `output_tokens`)."""
        try:
            rozmiar = sciezka.stat().st_size
        except OSError:
            return
        wpis = self.pliki.setdefault(str(sciezka), {"offset": 0, "otwarta": None})
        if rozmiar < wpis["offset"]:
            # Plik został zastąpiony krótszym: czytamy go od początku, a `agreguj` przelicza cały stan od zera (`wymaga_przebudowy`), bo sumy
            # z poprzedniej treści pliku zostały już dodane do sesji i dób.
            wpis.update({"offset": 0, "otwarta": None})
            self.wymaga_przebudowy = True
        otwarta = wpis["otwarta"]
        with sciezka.open("rb") as plik:
            plik.seek(wpis["offset"])
            while True:
                wiersz = plik.readline()
                if not wiersz or not wiersz.endswith(b"\n"):
                    break
                wpis["offset"] += len(wiersz)
                if b'"assistant"' not in wiersz:
                    continue
                try:
                    rekord = json.loads(wiersz)
                except ValueError:
                    continue
                if not isinstance(rekord, dict) or rekord.get("type") != "assistant":
                    continue
                wiadomosc = rekord.get("message") if isinstance(rekord.get("message"), dict) else {}
                usage = wiadomosc.get("usage") if isinstance(wiadomosc.get("usage"), dict) else {}
                if not usage:
                    continue
                identyfikator = wiadomosc.get("id") or rekord.get("uuid")
                nowa = {"id": identyfikator, "m": wiadomosc.get("model"), "u": _kompaktowe_usage(usage), "t": rekord.get("timestamp") if isinstance(rekord.get("timestamp"), str) else None}
                if otwarta is not None and otwarta["id"] == identyfikator:
                    if nowa["u"]["o"] >= otwarta["u"]["o"]:
                        otwarta = nowa
                    continue
                if otwarta is not None:
                    self._dodaj(self.sesje, self.dni, opis, otwarta, True)
                otwarta = nowa
        wpis["otwarta"] = otwarta
        wpis["opis"] = opis

    def migawka(self) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
        """Sumy z odpowiedziami otwartymi (jeszcze nie zamkniętymi nową odpowiedzią), żeby ostatnia odpowiedź też liczyła się do kosztu."""
        sesje = json.loads(json.dumps(self.sesje))
        dni = json.loads(json.dumps(self.dni))
        for wpis in self.pliki.values():
            if wpis.get("otwarta") is not None and wpis.get("opis"):
                self._dodaj(sesje, dni, wpis["opis"], wpis["otwarta"], False)
        return sesje, dni

    def przytnij(self, teraz: float) -> None:
        granica_sesji = teraz_iso(teraz - ZACHOWANIE_SESJI_DNI * 86400)
        for klucz in [k for k, s in self.sesje.items() if (s.get("ostatni") or "") < granica_sesji]:
            del self.sesje[klucz]
        granica_dni = teraz_iso(teraz - ZACHOWANIE_DNI * 86400)[:10]
        for data in [d for d in self.dni if d < granica_dni]:
            del self.dni[data]
        for sciezka in [p for p in self.pliki if not Path(p).exists()]:
            del self.pliki[sciezka]


# --- agenci w tle, konta modelu, sprawy ---------------------------------------------------------------------------------

def agenci_w_tle(korzen: Path = KORZEN_SERWERA, konta: tuple[str, ...] = KONTA_TRANSKRYPTOW, teraz: float | None = None) -> list[dict[str, Any]]:
    """Agenci w tle z `agent.json` (koszt ostatniego wyniku Code CLI, budżet, stan); tylko zmienieni w ciągu ostatnich 30 dni."""
    od = (time.time() if teraz is None else teraz) - 30 * 86400
    wynik: list[dict[str, Any]] = []
    for konto in konta:
        for plik in sorted((korzen / "danaco-cache" / "accounts" / konto / "agenci-w-tle").glob("*/*/agent.json")):
            try:
                if plik.stat().st_mtime < od:
                    continue
            except OSError:
                continue
            dane = _czytaj_json(plik)
            if not isinstance(dane, dict):
                continue
            koszt = dane.get("koszt_usd")
            wynik.append({
                "id": f"{konto}/{skrot_sesji(plik.parent.parent.name)}/{plik.parent.name}", "konto": konto, "sesja": plik.parent.parent.name, "nr": dane.get("nr"), "typ": str(dane.get("typ") or "")[:40],
                "opis": str(dane.get("opis") or "")[:100], "stan": str(dane.get("stan") or "")[:30], "model": str(dane.get("model") or "")[:60], "konto_modelu": dane.get("konto_modelu"),
                "usd": float(koszt) if isinstance(koszt, (int, float)) and not isinstance(koszt, bool) else 0.0, "tury": dane.get("tur") if isinstance(dane.get("tur"), int) else None,
                "budzet_usd": float(dane["budget_usd"]) if isinstance(dane.get("budget_usd"), (int, float)) and not isinstance(dane.get("budget_usd"), bool) else None,
            })
    wynik.sort(key=lambda a: a["usd"], reverse=True)
    return wynik[:MAKS_AGENTOW_W_WYNIKU]


def sciezka_stanu_kont(korzen: Path = KORZEN_SERWERA) -> Path:
    return korzen / "danaco-cache" / "system" / "model-accounts" / "state.json"


def konta_modelu(sciezka: Path, teraz: float | None = None) -> dict[str, Any]:
    """Karty kont modelu ze `state.json` (te same procenty co `danaco-model-accounts status`) i alarm `costs:last-account`, gdy zostaje jedno konto albo żadne."""
    teraz = time.time() if teraz is None else teraz
    dane = _czytaj_json(sciezka)
    if not isinstance(dane, dict) or not isinstance(dane.get("accounts"), dict):
        return {"dostepne": False, "powod": "Brak odczytu stanu kont modelu (state.json).", "konta": [], "alarmy": []}
    konta = []
    for nazwa, k in sorted(dane["accounts"].items()):
        if not isinstance(k, dict):
            continue
        u5, u7 = k.get("util_5h"), k.get("util_7d")
        wolne = k.get("state") == "ok" and isinstance(u5, (int, float)) and isinstance(u7, (int, float)) and u5 < PROG_KONTA_WOLNEGO and u7 < PROG_KONTA_WOLNEGO
        konta.append({
            "id": str(nazwa)[:40], "stan": str(k.get("state"))[:20], "wolne": bool(wolne), "util_5h": u5, "util_7d": u7, "limit": k.get("claim"), "http": k.get("http"),
            "reset_5h": teraz_iso(k["reset_5h"]) if isinstance(k.get("reset_5h"), (int, float)) else None, "reset_7d": teraz_iso(k["reset_7d"]) if isinstance(k.get("reset_7d"), (int, float)) else None,
            "sprawdzono": teraz_iso(k["checked_at"]) if isinstance(k.get("checked_at"), (int, float)) else None,
        })
    dostepne = sum(1 for k in konta if k["wolne"])
    alarmy = []
    if konta and dostepne <= 1:
        alarmy.append({"id": "costs:last-account", "poziom": "krytyczne" if dostepne == 0 else "uwaga",
                       "tekst": "Wszystkie konta modelu są na limicie." if dostepne == 0 else "Zostało tylko jedno dostępne konto modelu."})
    odswiezono = dane.get("updated_at")
    return {"dostepne": True, "konta": konta, "dostepne_konta": dostepne, "alarmy": alarmy, "host": dane.get("host"),
            "zaktualizowano": teraz_iso(odswiezono) if isinstance(odswiezono, (int, float)) else None,
            "stare": isinstance(odswiezono, (int, float)) and teraz - odswiezono > 1800}


def sprawy_limitow(katalog: Path) -> list[dict[str, Any]]:
    """Sprawy `l1` (przekroczony limit) z eksportu `work-decisions` części A; format v1 czytany tolerancyjnie (lista pod `decisions` albo na górze pliku)."""
    wynik: list[dict[str, Any]] = []
    try:
        pliki = sorted(katalog.glob("*.json"))[:200]
    except OSError:
        return wynik
    for plik in pliki:
        dane = _czytaj_json(plik)
        pozycje = dane.get("decisions") if isinstance(dane, dict) else dane
        for p in pozycje if isinstance(pozycje, list) else []:
            if isinstance(p, dict) and (p.get("id") == "l1" or p.get("type") == "limit" or p.get("kind") == "limit"):
                wynik.append({"plik": plik.name[:80], "id": str(p.get("id"))[:40], "tytul": str(p.get("title") or p.get("summary") or "Przekroczony limit")[:200],
                              "stan": str(p.get("status") or "otwarta")[:30], "utworzono": p.get("created_at") if isinstance(p.get("created_at"), (str, int, float)) else None})
    return wynik


# --- limity wobec zużycia ------------------------------------------------------------------------------------------------

def poziom_limitu(udzial: float, ostrzezenie: float = PROG_OSTRZEZENIA) -> str:
    return "krytyczne" if udzial >= 1 else ("uwaga" if udzial >= ostrzezenie else "ok")


def zuzycie_wobec_limitow(wartosci: dict[str, Any], sesje: dict[str, dict[str, Any]], agenci: list[dict[str, Any]], teraz: float, cennik: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Pozycje „zużycie vs limit” dla sesji z ostatniej doby, zespołów ról i agentów w tle; tylko od połowy limitu. Klucze `wartosci` to pola kontraktu części A
    (`limits.json`): `defaults.usd` (limit kosztu jednej pracy — sesji i agenta bez własnego budżetu), `team.usd` (budżet zespołu ról jednej sesji), `warn_at` (próg ostrzeżenia).
    Pozycja liczona stawką szacunkową cennika (`basis: assumption`) ma `szacunkowa: True`."""
    ostrzezenie = float(wartosci.get("warn_at") or PROG_OSTRZEZENIA)
    szacunkowe = modele_szacunkowe(cennik)
    pozycje: list[dict[str, Any]] = []

    def dodaj(zakres: str, identyfikator: str, etykieta: str, zuzycie: float, limit: Any, alarm: bool = False, szacunkowa: bool = False) -> None:
        # `alarm`: limit obowiązuje tę pozycję naprawdę (własny budżet agenta). Wartości domyślne `praca-limit-on` i budżet zespołu dotyczą tylko prac uruchomionych z limitem,
        # a transkrypty nie mówią, które to były — pokazujemy je w widoku jako odniesienie, bez alarmów (inaczej każda długa sesja byłaby „przekroczeniem”).
        if not isinstance(limit, (int, float)) or isinstance(limit, bool) or limit <= 0:
            return
        udzial = zuzycie / limit
        if udzial >= 0.5:
            pozycje.append({"id": f"{zakres}:{identyfikator}", "zakres": zakres, "etykieta": etykieta, "zuzycie_usd": round(zuzycie, 4), "limit_usd": limit, "udzial": round(udzial, 4),
                            "poziom": poziom_limitu(udzial, ostrzezenie), "alarm": alarm, "szacunkowa": szacunkowa})

    doba_wstecz = teraz_iso(teraz - 86400)
    for klucz, s in sesje.items():
        if (s.get("ostatni") or "") >= doba_wstecz:
            dodaj("session", klucz, f"Sesja {skrot_sesji(klucz.split('/', 1)[1])} ({s['konto']})", s["usd"], wartosci.get("defaults.usd"),
                  szacunkowa=any(m in szacunkowe for m in (s.get("modele") or {})))
    zespoly: dict[str, tuple[float, bool]] = {}
    for a in agenci:
        limit = a["budzet_usd"] if a.get("budzet_usd") else wartosci.get("defaults.usd")
        szacunkowa = etykieta_modelu(a.get("model"), cennik) in szacunkowe if cennik and isinstance(cennik.get("models"), dict) else False
        dodaj("agent", a["id"], f"Agent {a['nr']} ({a['typ']})", a["usd"], limit, alarm=bool(a.get("budzet_usd")), szacunkowa=szacunkowa)
        klucz = f"{a['konto']}/{skrot_sesji(a.get('sesja'))}"
        suma, szacunkowy = zespoly.get(klucz, (0.0, False))
        zespoly[klucz] = (suma + a["usd"], szacunkowy or szacunkowa)
    for klucz, (suma, szacunkowa) in zespoly.items():
        dodaj("team", klucz, f"Zespół sesji {klucz.split('/', 1)[1]} ({klucz.split('/', 1)[0]})", suma, wartosci.get("team.usd"), szacunkowa=szacunkowa)
    pozycje.sort(key=lambda p: p["udzial"], reverse=True)
    return pozycje[:MAKS_POZYCJI]


def kontrole_alarmow(pozycje: list[dict[str, Any]], konta: dict[str, Any], teraz: float) -> dict[str, Any]:
    """Plik monitora aplikacji `koszty` (format wersji 1 z `kontrole_zewnetrzne`): alarm krytyczny przy 100 % limitu, ostrzeżenie od progu (80 %), alarm ostatniego konta."""
    kontrole: list[dict[str, Any]] = []
    for p in pozycje:
        if p["poziom"] == "ok" or not p.get("alarm"):
            continue
        klucz = re.sub(r"[^a-z0-9._-]+", "-", f"costs-limit-{p['zakres']}-{p['id'].split(':', 1)[1][:24]}".lower()).strip("-")[:62]
        kontrole.append({"klucz": klucz, "nazwa": f"Limit kosztu: {p['etykieta']}", "stan": "blad" if p["poziom"] == "krytyczne" else "uwaga",
                         "tekst": f"Zużycie {p['zuzycie_usd']:.2f} z {p['limit_usd']:.2f} USD ({p['udzial'] * 100:.0f} %)." + (" Kwota liczona stawką szacunkową." if p.get("szacunkowa") else ""),
                         "rada": "Program hooków zatrzymuje pracę po przekroczeniu limitu i zapisuje limit-raport.md oraz sprawę l1; rozstrzygnij ją w oknie sesji." if p["poziom"] == "krytyczne"
                         else "Zbliża się limit; zmień go w Koszty → Limity albo zakończ zbędne zlecenia.", "od": teraz_iso(teraz)})
    for a in konta.get("alarmy", []):
        kontrole.append({"klucz": "costs-last-account", "nazwa": "Konta modelu", "stan": "blad" if a["poziom"] == "krytyczne" else "uwaga", "tekst": a["tekst"],
                         "rada": "Poczekaj na odnowienie okna kont (Koszty → Konta) albo ogranicz zlecenia.", "od": teraz_iso(teraz)})
    if not kontrole:
        kontrole.append({"klucz": "costs", "nazwa": "Koszty i limity", "stan": "ok", "tekst": "Zużycie poniżej progów, konta modelu dostępne.", "rada": "", "od": teraz_iso(teraz)})
    return {"wersja": 1, "zrodlo": "koszty", "nazwa": "Koszty i limity", "zmierzono": teraz_iso(teraz), "waznosc_s": 1800, "kontrole": kontrole[:50]}


# --- agregacja i wynik ----------------------------------------------------------------------------------------------------

def _przetworz_transkrypty(agregator: Agregator, korzen: Path, konta: tuple[str, ...]) -> None:
    """Nowe wiersze wszystkich transkryptów (sesje kont, podagenci, profile agentów w tle) do stanu agregatora."""
    for konto, rodzaj, projekty in katalogi_projektow(korzen, konta):
        for plik, sesja, podagent in transkrypty(projekty):
            agregator.przetworz_plik(plik, {"konto": konto, "zrodlo": rodzaj, "sesja": sesja, "podagent": podagent, "projekt": plik.relative_to(projekty).parts[0]})


def agreguj(dane: Path, cennik: dict[str, Any], korzen: Path = KORZEN_SERWERA, konta: tuple[str, ...] = KONTA_TRANSKRYPTOW, teraz: float | None = None,
            wartosci_limitow: dict[str, Any] | None = None) -> dict[str, Any]:
    """Jedno przejście agregacji: nowe wiersze transkryptów → `stan-agregacji.json`, `current.json`, `day-<data>.json` i plik alarmów `kontrole/koszty.json`."""
    teraz = time.time() if teraz is None else teraz
    katalog = dane / "costs"
    stan = _czytaj_json(katalog / "stan-agregacji.json")
    agregator = Agregator(cennik, stan if isinstance(stan, dict) and stan.get("wersja") == 1 else None)
    if agregator.pliki and _czytaj_json(katalog / "current.json") and (_czytaj_json(katalog / "current.json") or {}).get("cennik", {}).get("zrodlo") != cennik["zrodlo"]:
        agregator = Agregator(cennik)
    _przetworz_transkrypty(agregator, korzen, konta)
    if agregator.wymaga_przebudowy:
        # Któryś transkrypt został zastąpiony krótszym plikiem: stan przyrostowy zawiera sumy z jego poprzedniej treści, więc liczymy wszystko od zera.
        agregator = Agregator(cennik)
        _przetworz_transkrypty(agregator, korzen, konta)
    agregator.przytnij(teraz)
    sesje, dni = agregator.migawka()
    agenci = agenci_w_tle(korzen, konta, teraz)
    lista = sorted(({"id": k, **{p: v for p, v in s.items()}} for k, s in sesje.items()), key=lambda s: s.get("ostatni") or "", reverse=True)[:MAKS_SESJI_W_WYNIKU]
    for s in lista:
        s["usd"], s["sub_usd"] = round(s["usd"], 4), round(s["sub_usd"], 4)
        s["modele"] = {m: round(v, 4) for m, v in s["modele"].items()}
    dni_wynik = {d: {"usd": round(v["usd"], 4), "tury": v["tury"], "wg_modelu": {m: round(x, 4) for m, x in v["wg_modelu"].items()}, "wg_konta": {m: round(x, 4) for m, x in v["wg_konta"].items()}}
                 for d, v in sorted(dni.items())}
    wynik = {"wersja": 1, "zaktualizowano": teraz_iso(teraz), "cennik": {"zrodlo": cennik["zrodlo"], "podstawa": {m: s.get("basis") for m, s in cennik["models"].items()}},
             "razem_usd": round(sum(v["usd"] for v in dni.values()), 4), "sesje": lista, "dni": dni_wynik, "agenci": agenci}
    zapisz_json(katalog / "stan-agregacji.json", agregator.stan(), 0o600)
    zapisz_json(katalog / "current.json", wynik)
    for data, dzien in sorted(dni.items()):
        tresc = {"wersja": 1, "data": data, "usd": round(dzien["usd"], 4), "tury": dzien["tury"], "sesje": {k: round(v, 4) for k, v in dzien["sesje"].items()}}
        if _czytaj_json(katalog / f"day-{data}.json") != tresc:
            zapisz_json(katalog / f"day-{data}.json", tresc)
    wartosci = wartosci_limitow or {}
    pozycje = zuzycie_wobec_limitow(wartosci, sesje, agenci, teraz, cennik) if wartosci else []
    konta_modelu_wynik = konta_modelu(sciezka_stanu_kont(korzen), teraz)
    zapisz_json(dane / "kontrole" / "koszty.json", kontrole_alarmow(pozycje, konta_modelu_wynik, teraz))
    return wynik


def odswiez_w_tle() -> None:
    """Prośba o nową agregację (odczyt starszy niż 5 minut): start jednostki `danaco-diagnostic-costs.service` bez czekania; brak jednostki nie jest błędem."""
    try:
        subprocess.run(["systemctl", "start", "--no-block", "danaco-diagnostic-costs.service"], capture_output=True, timeout=10, check=False)
    except (OSError, subprocess.TimeoutExpired):
        pass


def _aktualny(dane: Path, teraz: float | None = None) -> dict[str, Any]:
    wynik = _czytaj_json(dane / "costs" / "current.json")
    if not isinstance(wynik, dict):
        odswiez_w_tle()
        return {}
    chwila = time.time() if teraz is None else teraz
    zaktualizowano = unix_z_iso(wynik.get("zaktualizowano") if isinstance(wynik.get("zaktualizowano"), str) else None) or 0
    if chwila - zaktualizowano > WAZNOSC_AGREGACJI_S:
        odswiez_w_tle()
        wynik["stare"] = True
    return wynik


# --- odczyty dla API --------------------------------------------------------------------------------------------------------

def konta(dane: Path, korzen: Path = KORZEN_SERWERA) -> dict[str, Any]:
    wynik = konta_modelu(sciezka_stanu_kont(korzen))
    if wynik["dostepne"]:
        przypisane: dict[str, float] = {}
        for a in (_aktualny(dane).get("agenci") or []):
            if a.get("konto_modelu"):
                przypisane[str(a["konto_modelu"])] = przypisane.get(str(a["konto_modelu"]), 0.0) + a["usd"]
        for k in wynik["konta"]:
            k["agenci_usd"] = round(przypisane.get(k["id"], 0.0), 4)
    return wynik


def _zakres_dat(od: str | None, do: str | None, teraz: float) -> tuple[str, str]:
    dzis = teraz_iso(teraz)[:10]
    do_data = do if do else dzis
    od_data = od if od else (datetime.strptime(do_data, "%Y-%m-%d") - timedelta(days=6)).strftime("%Y-%m-%d")
    for wartosc in (od_data, do_data):
        if not WZOR_DATY.match(wartosc):
            raise BladKosztow("zle-zadanie", "Daty to RRRR-MM-DD.")
        try:
            datetime.strptime(wartosc, "%Y-%m-%d")
        except ValueError as blad:
            raise BladKosztow("zle-zadanie", "Data jest niepoprawna.") from blad
    if od_data > do_data:
        raise BladKosztow("zle-zadanie", "Początek zakresu jest późniejszy niż koniec.")
    return od_data, do_data


def zuzycie(dane: Path, grupa: str = "session", od: str | None = None, do: str | None = None, teraz: float | None = None) -> dict[str, Any]:
    """Zużycie w zakresie dat: `session` (największe sesje), `day`, `account` (konto systemowe), `model`, `agent` (agenci w tle), `project` (katalog projektu Code CLI)."""
    if grupa not in GRUPY:
        raise BladKosztow("zle-zadanie", f"Grupa to jedna z: {', '.join(GRUPY)}.")
    chwila = time.time() if teraz is None else teraz
    od_data, do_data = _zakres_dat(od, do, chwila)
    aktualny = _aktualny(dane, chwila)
    if not aktualny:
        return {"grupa": grupa, "od": od_data, "do": do_data, "pozycje": [], "razem_usd": 0.0, "brak_danych": True, "zaktualizowano": None, "stare": True}
    dni = {d: v for d, v in (aktualny.get("dni") or {}).items() if od_data <= d <= do_data}
    szacunkowe = modele_szacunkowe(aktualny.get("cennik"))
    pozycje: list[dict[str, Any]] = []
    if grupa == "day":
        pozycje = [{"id": d, "etykieta": d, "usd": v["usd"], "tury": v["tury"], "szacunkowa": any(m in szacunkowe for m in v.get("wg_modelu") or {})} for d, v in sorted(dni.items(), reverse=True)]
    elif grupa in ("account", "model"):
        suma: dict[str, float] = {}
        for v in dni.values():
            for nazwa, usd in v["wg_konta" if grupa == "account" else "wg_modelu"].items():
                suma[nazwa] = suma.get(nazwa, 0.0) + usd
        pozycje = [{"id": n, "etykieta": n, "usd": round(u, 4), "szacunkowa": grupa == "model" and n in szacunkowe} for n, u in sorted(suma.items(), key=lambda x: x[1], reverse=True)]
    elif grupa == "agent":
        pozycje = [{"id": a["id"], "etykieta": f"{a['typ']} · {a['opis']}"[:100], "usd": a["usd"], "tury": a["tury"], "stan": a["stan"], "konto_modelu": a["konto_modelu"],
                    "szacunkowa": etykieta_modelu(a.get("model"), {"models": dict.fromkeys(szacunkowe), "default_model": None}) in szacunkowe if szacunkowe else False} for a in aktualny.get("agenci", [])]
    else:
        sesje = [s for s in aktualny.get("sesje", []) if od_data <= (s.get("ostatni") or "")[:10] <= do_data or od_data <= (s.get("pierwszy") or "")[:10] <= do_data]
        if grupa == "session":
            pozycje = [{"id": s["id"], "etykieta": skrot_sesji(s["id"].split("/", 1)[1]) + " · " + s["konto"], "usd": s["usd"], "tury": s["tury"], "sub_usd": s["sub_usd"], "projekt": s["projekt"],
                        "od": s["pierwszy"], "do": s["ostatni"], "zrodlo": s["zrodlo"], "szacunkowa": any(m in szacunkowe for m in s.get("modele") or {})} for s in sorted(sesje, key=lambda s: s["usd"], reverse=True)]
        else:
            suma = {}
            for s in sesje:
                suma[s["projekt"]] = suma.get(s["projekt"], 0.0) + s["usd"]
            pozycje = [{"id": n, "etykieta": n, "usd": round(u, 4)} for n, u in sorted(suma.items(), key=lambda x: x[1], reverse=True)]
    return {"grupa": grupa, "od": od_data, "do": do_data, "pozycje": pozycje[:MAKS_POZYCJI], "razem_usd": round(sum(v["usd"] for v in dni.values()), 4), "zaktualizowano": aktualny.get("zaktualizowano"),
            "stare": bool(aktualny.get("stare")), "cennik": aktualny.get("cennik")}


def limity(dane: Path, konfiguracja: dict[str, Any] | None, korzen: Path = KORZEN_SERWERA, teraz: float | None = None) -> dict[str, Any]:
    """Zużycie wobec limitów (z `config_limits`), sprawy `l1` i konta modelu; panel nie egzekwuje limitów, tylko pokazuje i alarmuje."""
    chwila = time.time() if teraz is None else teraz
    aktualny = _aktualny(dane, chwila)
    wartosci = (konfiguracja or {}).get("wartosci") or {}
    sesje = {s["id"]: s for s in aktualny.get("sesje", [])}
    pozycje = zuzycie_wobec_limitow(wartosci, sesje, aktualny.get("agenci", []), chwila, aktualny.get("cennik")) if wartosci else []
    konta_wynik = konta_modelu(sciezka_stanu_kont(korzen), chwila)
    return {"konfiguracja": konfiguracja, "pozycje": pozycje, "alarmy": [*konta_wynik["alarmy"], *({"id": "costs:limit:" + p["id"], "poziom": p["poziom"], "tekst": f"{p['etykieta']}: {p['udzial'] * 100:.0f} % limitu"}
                                                                                              for p in pozycje if p["poziom"] != "ok" and p.get("alarm"))],
            "sprawy": sprawy_limitow(korzen / "danaco-cache" / "system" / "work-decisions"), "zaktualizowano": aktualny.get("zaktualizowano"), "stare": bool(aktualny.get("stare", not aktualny))}
