"""Porządek procesów: powiązanie z sesjami Claude Code, grupy (przeglądarki, procesy sesji, usługi, kontenery), bezczynność i pozostałości.

Proces należy do sesji, gdy wśród jego przodków jest proces Claude Code. Identyfikator sesji pochodzi z wiersza poleceń
(`--resume`, `--session-id`), ze zmiennych `CLAUDE_CODE_SESSION_ID` i `DANACO_SESJA` albo z otwartego katalogu zadań sesji
(`…/.claude/sesje/…/<identyfikator>/tasks`), a katalog sesji z `sesja.json`. Grupa jest pozostałością, gdy jej sesja się zakończyła
albo rodzicem jest połączenie SSH bez Claude, a grupa działa dłużej niż `MIN_WIEK_POZOSTALOSCI_S`. Żywa sesja nigdy nie jest pozostałością.
"""

import os
import re
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any

from . import kontenery as modul_kontenerow
from . import opisy_uslug, procesy, sesje
from .kontekst import Kontekst, czas_trwania, iso, zaokraglij
from .oczyszczanie import oczysc_tekst
from .procesy import CLK_TCK, Proces

# Sesja jest „aktywna”, gdy w ostatnich 10 minutach zapisała transkrypt albo jej proces zużywał procesor; dłuższa cisza oznacza,
# że czeka na użytkownika. Krótszy próg myliłby czekanie na odpowiedź modelu z bezczynnością.
SESJA_AKTYWNA_DO_S = 600
# Średnie zużycie procesora grupy poniżej tego progu (w procentach jednego rdzenia) uznajemy za bezczynność: pusta przeglądarka
# bez otwartej strony zużywa dziesiąte części procenta, a praca nad stroną co najmniej kilka procent.
BEZCZYNNA_CPU_PROC = 0.5
# Przedział migawki liczony jako „praca”, gdy grupa zużyła w nim ponad 2% rdzenia (minuta migawki to 60 s).
PRACA_W_PRZEDZIALE_PROC = 2.0
# Połączenie SSH bez terminala nie dowodzi, że sesja Claude się zakończyła: pomocnik może obsługiwać sesję uruchomioną na komputerze
# właściciela. Taką grupę uznajemy za pozostałość dopiero po 6 godzinach bezczynności (decyzja właściciela: „od kilkunastu godzin”).
MIN_WIEK_ROZLACZONEJ_S = 21600
# Bez co najmniej 10 minut obserwacji nie oceniamy bezczynności z historii próbek (po restarcie usługi historia jest pusta).
MIN_OBSERWACJA_S = 600
LICZBA_MIGAWEK = 32
PRZERWA_MIGAWEK_S = 55
# Świeżo osierocona grupa może jeszcze kończyć pracę; pozostałością staje się po kwadransie.
MIN_WIEK_POZOSTALOSCI_S = 900
# Bez historii próbek grupa starsza niż godzina i średnio poniżej tego zużycia od uruchomienia jest uznana za bezczynną.
BEZCZYNNA_OD_STARTU_PROC = 0.3
MIN_WIEK_BEZ_HISTORII_S = 3600
LIMIT_CZLONKOW_W_LISCIE = 12
LIMIT_CZLONKOW_RAZEM = 400
MAKS_CEL_SESJI = 160
MAKS_ODCZYT_README_B = 8192
MAKS_FD = 256
MAKS_DRZEWO = 5000
CZAS_WAZNOSCI_ODCZYTU_S = 30.0

STAN_AKTYWNA, STAN_BEZCZYNNA = "aktywna", "bezczynna"
STAN_ZAKONCZONA, STAN_ROZLACZONA, STAN_NIEZNANA, STAN_RECZNA = "zakonczona", "rozlaczona", "nieznana", "reczna"
STANY_POZOSTALOSCI = (STAN_ZAKONCZONA, STAN_ROZLACZONA)

WZOR_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
WZOR_ARGUMENTU_SESJI = re.compile(r"--(?:resume|session-id)[= ](" + WZOR_UUID.pattern + ")")
WZOR_KATALOGU_SESJI_W_FD = re.compile(r"/\.claude/[^\0]*?/(" + WZOR_UUID.pattern + r")(?:/|\.jsonl$|$)")
WZOR_POMOCNIKA_PRZEGLADARKI = re.compile(r"(^|/)playwright\s+mcp(\s|$)")
PROGRAMY_PRZEGLADAREK = {"chrome", "chromium", "chromium-browser", "headless_shell", "chrome-headless-shell"}
NAZWY_UCHWYTU_AWARII = "chrome_crashpad_handler"


@dataclass
class StanPorzadku:
    """Pamięć między próbkami: migawki zużycia procesora, rozpoznane identyfikatory sesji i ostatni wynik dla strony."""

    migawki: deque[tuple[float, dict[tuple[int, str], int]]] = field(default_factory=lambda: deque(maxlen=LICZBA_MIGAWEK))
    identyfikatory: dict[tuple[int, str], str] = field(default_factory=dict)
    cele: dict[str, tuple[float, str | None]] = field(default_factory=dict)
    szczegoly: dict[str, Any] | None = None
    czas_szczegolow: float = 0.0
    plany: dict[str, tuple[float, frozenset[tuple[int, str]]]] = field(default_factory=dict)


def stan_porzadku(k: Kontekst) -> StanPorzadku:
    return k.pamiec("porzadek", StanPorzadku)


def zapisz_migawke(k: Kontekst, tabela: list[Proces]) -> None:
    """Zapamiętuje liczniki procesora wszystkich procesów najwyżej raz na minutę, żeby liczyć średnie z 10 i 30 minut."""
    stan = stan_porzadku(k)
    teraz = time.monotonic()
    if stan.migawki and teraz - stan.migawki[-1][0] < PRZERWA_MIGAWEK_S:
        return
    stan.migawki.append((teraz, {(p.pid, p.start): p.ticki for p in tabela if not p.jadro}))


# --- drzewo procesów ------------------------------------------------------------------------------------------------------


@dataclass
class Drzewo:
    tabela: list[Proces]
    po_pid: dict[int, Proces]
    dzieci: dict[int, list[Proces]]

    @classmethod
    def z_tabeli(cls, tabela: list[Proces]) -> "Drzewo":
        dzieci: dict[int, list[Proces]] = {}
        for p in tabela:
            dzieci.setdefault(p.ppid, []).append(p)
        return cls(tabela, {p.pid: p for p in tabela}, dzieci)

    def przodkowie(self, p: Proces) -> list[Proces]:
        wynik: list[Proces] = []
        biezacy = self.po_pid.get(p.ppid)
        while biezacy is not None and biezacy.pid > 1 and len(wynik) < 64:
            wynik.append(biezacy)
            biezacy = self.po_pid.get(biezacy.ppid)
        return wynik

    def potomkowie(self, korzen: Proces) -> list[Proces]:
        wynik: list[Proces] = []
        do_przejrzenia = list(self.dzieci.get(korzen.pid, []))
        while do_przejrzenia and len(wynik) < MAKS_DRZEWO:
            biezacy = do_przejrzenia.pop()
            wynik.append(biezacy)
            do_przejrzenia.extend(self.dzieci.get(biezacy.pid, []))
        return wynik


def _tekst_polecenia(p: Proces) -> str:
    return " ".join(p.argv)


def _pomocnik_przegladarki(p: Proces) -> bool:
    return not p.jadro and p.stan != "Z" and WZOR_POMOCNIKA_PRZEGLADARKI.search(_tekst_polecenia(p)) is not None


def _program(p: Proces) -> str:
    return os.path.basename(p.argv[0].split(" ", 1)[0]) if p.argv else p.comm


def _glowny_proces_przegladarki(p: Proces) -> bool:
    return not p.jadro and p.stan != "Z" and bool(p.argv) and _program(p) in PROGRAMY_PRZEGLADAREK and not any(a.startswith("--type=") for a in p.argv)


def _uchwyt_awarii(p: Proces) -> bool:
    return not p.jadro and _program(p) == NAZWY_UCHWYTU_AWARII


def _argument(p: Proces, przedrostek: str) -> str | None:
    return next((a[len(przedrostek):] for a in p.argv if a.startswith(przedrostek)), None)


def _poza_uslugami(p: Proces) -> bool:
    """Proces nie należy do usługi systemd, kontenera ani maszyny: tylko takie grupy ocenia się pod kątem sesji."""
    return p.rodzaj_grupy not in ("kontener", "maszyna") and procesy.jednostka_cgroup(p.cgroup) is None


# --- sesje ----------------------------------------------------------------------------------------------------------------


def _identyfikator_z_fd(k: Kontekst, p: Proces) -> str | None:
    """Identyfikator sesji z otwartego katalogu zadań sesji; wymaga uprawnień do /proc/<pid>/fd (usługa działa jako root)."""
    katalog = k.proc / str(p.pid) / "fd"
    try:
        uchwyty = os.listdir(katalog)[:MAKS_FD]
    except OSError:
        return None
    for uchwyt in uchwyty:
        try:
            cel = os.readlink(katalog / uchwyt)
        except OSError:
            continue
        dopasowanie = WZOR_KATALOGU_SESJI_W_FD.search(cel)
        if dopasowanie:
            return dopasowanie.group(1)
    return None


def _identyfikator_sesji(k: Kontekst, p: Proces, rekordy: list[dict[str, Any]]) -> str | None:
    stan = stan_porzadku(k)
    klucz = (p.pid, p.start)
    if klucz in stan.identyfikatory:
        return stan.identyfikatory[klucz]
    znaleziony: str | None = None
    argument = WZOR_ARGUMENTU_SESJI.search(_tekst_polecenia(p))
    if argument:
        znaleziony = argument.group(1)
    if znaleziony is None:
        zmienne = procesy.zmienne_procesu(k, p)
        z_zmiennej = zmienne.get("CLAUDE_CODE_SESSION_ID", "")
        if WZOR_UUID.fullmatch(z_zmiennej):
            znaleziony = z_zmiennej
        elif zmienne.get("DANACO_SESJA"):
            nazwa_katalogu = os.path.basename(zmienne["DANACO_SESJA"].rstrip("/"))
            znaleziony = next((r["identyfikator"] for r in rekordy if os.path.basename(r["katalog"]) == nazwa_katalogu and r["identyfikator"]), None)
    if znaleziony is None:
        znaleziony = _identyfikator_z_fd(k, p)
    if znaleziony is not None:
        stan.identyfikatory[klucz] = znaleziony
    return znaleziony


def _cel_sesji(k: Kontekst, katalog: str | None) -> str | None:
    """Pierwszy wiersz sekcji „Cel” z README.md katalogu sesji (z maskowaniem sekretów), zapamiętany do zmiany pliku."""
    if not katalog:
        return None
    sciezka = os.path.join(katalog, "README.md")
    try:
        zmiana = os.stat(sciezka).st_mtime
    except OSError:
        return None
    stan = stan_porzadku(k)
    zapamietany = stan.cele.get(sciezka)
    if zapamietany is not None and zapamietany[0] == zmiana:
        return zapamietany[1]
    cel: str | None = None
    try:
        with open(sciezka, encoding="utf-8", errors="replace") as plik:
            wiersze = plik.read(MAKS_ODCZYT_README_B).splitlines()
    except OSError:
        return None
    for i, wiersz in enumerate(wiersze):
        if wiersz.strip().lower() == "## cel":
            cel = next((w.strip() for w in wiersze[i + 1:] if w.strip() and not w.startswith("#")), None)
            break
    cel = oczysc_tekst(cel.replace("`", ""), MAKS_CEL_SESJI) if cel else None
    stan.cele[sciezka] = (zmiana, cel)
    return cel


def _ostatni_slad(rekord: dict[str, Any] | None) -> float | None:
    return sesje._ostatni_slad(rekord) if rekord is not None else None


def _opis_sesji(k: Kontekst, uuid: str | None, rekord: dict[str, Any] | None, proces: Proces | None, stan: str, nazwa: str | None = None) -> dict[str, Any]:
    teraz = k.teraz_unix()
    ostatni = _ostatni_slad(rekord)
    bezczynna_od: int | None = None
    if stan == STAN_BEZCZYNNA and ostatni is not None:
        bezczynna_od = int(max(teraz - ostatni, 0))
    return {
        "id": uuid or (rekord or {}).get("identyfikator"),
        "nazwa": (rekord or {}).get("nazwa") or nazwa,
        "cel": _cel_sesji(k, (rekord or {}).get("katalog")),
        "konto": (rekord or {}).get("konto") or (proces.uzytkownik if proces is not None else None),
        "katalog": (rekord or {}).get("katalog"),
        "stan": stan,
        "ostatnia_aktywnosc": iso(ostatni),
        "bezczynna_od_s": bezczynna_od,
        "pid": proces.pid if proces is not None else None,
        "start": proces.start if proces is not None else None,
    }


def stan_zywej_sesji(k: Kontekst, proces: Proces, rekord: dict[str, Any] | None) -> str:
    """„aktywna” albo „bezczynna” dla procesu Claude, który żyje."""
    if proces.cpu_10min is not None and proces.cpu_10min > sesje.MIN_CPU_AKTYWNEJ_PROC:
        return STAN_AKTYWNA
    ostatni = _ostatni_slad(rekord)
    teraz = k.teraz_unix()
    if ostatni is not None:
        return STAN_AKTYWNA if teraz - ostatni < SESJA_AKTYWNA_DO_S else STAN_BEZCZYNNA
    return STAN_AKTYWNA if teraz - proces.start_s < SESJA_AKTYWNA_DO_S else STAN_BEZCZYNNA


class Sesje:
    """Rozpoznane żywe sesje (proces Claude najwyższego poziomu poza usługami) i rekordy zapisanych sesji."""

    def __init__(self, k: Kontekst, drzewo: Drzewo) -> None:
        self.k = k
        self.drzewo = drzewo
        self.rekordy = sesje._rekordy(k)
        po_id = {r["identyfikator"]: r for r in self.rekordy if r["identyfikator"]}
        self.po_id = po_id
        self.zywe: dict[int, dict[str, Any]] = {}
        self.po_uuid: dict[str, dict[str, Any]] = {}
        for p in drzewo.tabela:
            if not p.claude or p.stan == "Z" or not _poza_uslugami(p) or self.najwyzszy_claude(p) is not p:
                continue
            uuid = _identyfikator_sesji(k, p, self.rekordy)
            rekord = po_id.get(uuid) if uuid else sesje._rekord_procesu(k, p)
            if uuid is None and rekord is not None:
                uuid = rekord["identyfikator"]
            opis = _opis_sesji(k, uuid, rekord, p, stan_zywej_sesji(k, p, rekord), nazwa=procesy.zmienne_procesu(k, p).get("CLAUDE_CODE_SESSION_NAME"))
            self.zywe[p.pid] = opis
            if uuid:
                self.po_uuid[uuid] = opis

    def najwyzszy_claude(self, p: Proces) -> Proces | None:
        najwyzszy = p if p.claude else None
        for przodek in self.drzewo.przodkowie(p):
            if przodek.claude:
                najwyzszy = przodek
        return najwyzszy

    def zakonczona(self, uuid: str) -> dict[str, Any]:
        rekord = self.po_id.get(uuid)
        return _opis_sesji(self.k, uuid, rekord, None, STAN_ZAKONCZONA)

    def wlasciciel(self, korzen: Proces) -> dict[str, Any] | None:
        """Sesja, do której należy proces: żywa (Claude wśród przodków albo identyfikator z zmiennych) albo zakończona; None gdy nieznana."""
        najwyzszy = self.najwyzszy_claude(korzen)
        if najwyzszy is not None and najwyzszy.pid in self.zywe:
            return self.zywe[najwyzszy.pid]
        zmienne = procesy.zmienne_procesu(self.k, korzen)
        uuid = zmienne.get("CLAUDE_CODE_SESSION_ID", "")
        if not WZOR_UUID.fullmatch(uuid) and zmienne.get("DANACO_SESJA"):
            nazwa_katalogu = os.path.basename(zmienne["DANACO_SESJA"].rstrip("/"))
            uuid = next((r["identyfikator"] for r in self.rekordy if os.path.basename(r["katalog"]) == nazwa_katalogu and r["identyfikator"]), "")
        if WZOR_UUID.fullmatch(uuid):
            return self.po_uuid.get(uuid) or self.zakonczona(uuid)
        return None


def _stan_bez_sesji(drzewo: Drzewo, korzen: Proces, zywe: dict[int, dict[str, Any]]) -> str:
    """Stan grupy, której nie da się przypisać do żadnej sesji, na podstawie przodków.

    Rozłączona: rodzicem jest połączenie SSH bez terminala i bez Claude. Zakończona: proces został osierocony (rodzicem jest init
    albo menedżer usług konta). Ręczna: ktoś uruchomił go z powłoki albo z SSH z terminalem, więc nie jest pozostałością.
    """
    for przodek in drzewo.przodkowie(korzen):
        tekst = _tekst_polecenia(przodek)
        if przodek.nazwa == "sshd-session" or tekst.startswith("sshd-session:"):
            if "@pts" in tekst:
                return STAN_RECZNA
            if any(d.claude and d.pid in zywe for d in drzewo.potomkowie(przodek)):
                return STAN_NIEZNANA
            return STAN_ROZLACZONA
        if _program(przodek) == "systemd" or przodek.comm == "systemd" or "/.claude/remote/" in tekst:
            continue
        return STAN_RECZNA
    return STAN_ZAKONCZONA


# --- grupy ----------------------------------------------------------------------------------------------------------------


def _sumy(czlonkowie: list[Proces]) -> dict[str, Any]:
    zywi = [p for p in czlonkowie if p.stan != "Z"]
    return {"procesy": len(zywi), "pamiec_b": sum(p.pss_b for p in zywi), "swap_b": sum(p.swap_b for p in zywi)}


def _cpu_okna(k: Kontekst, czlonkowie: list[Proces]) -> dict[str, Any]:
    """Średnie zużycie procesora grupy w oknie historii próbek i czas od ostatniego przedziału z pracą (minuta migawki)."""
    stan = stan_porzadku(k)
    zywi = [p for p in czlonkowie if p.stan != "Z"]
    wiek_s = max((k.teraz_unix() - p.start_s for p in zywi), default=0.0)
    ticki_razem = sum(p.ticki for p in zywi)
    od_startu = 100.0 * ticki_razem / (CLK_TCK * wiek_s) if wiek_s > 1 else None
    wynik: dict[str, Any] = {"cpu_proc": None, "okno_s": None, "bezczynna_od_s": None, "bezczynna_co_najmniej": False, "cpu_od_startu_proc": zaokraglij(od_startu, 2)}
    teraz = time.monotonic()
    migawki = list(stan.migawki)
    if not migawki:
        return wynik
    klucze = [(p.pid, p.start) for p in zywi]
    najstarsza = migawki[0]
    okno = teraz - najstarsza[0]
    if okno < PRZERWA_MIGAWEK_S / 3:
        return wynik
    wynik["okno_s"] = int(okno)
    wynik["cpu_proc"] = zaokraglij(100.0 * (ticki_razem - sum(najstarsza[1].get(klucz, 0) for klucz in klucze)) / (CLK_TCK * okno), 2)
    ostatnia_praca: float | None = None
    poprzednia = najstarsza
    for migawka in migawki[1:] + [(teraz, {(p.pid, p.start): p.ticki for p in zywi})]:
        dt = migawka[0] - poprzednia[0]
        if dt >= PRZERWA_MIGAWEK_S / 3:
            przyrost = sum(migawka[1].get(klucz, 0) - poprzednia[1].get(klucz, 0) for klucz in klucze)
            if 100.0 * przyrost / (CLK_TCK * dt) > PRACA_W_PRZEDZIALE_PROC:
                ostatnia_praca = migawka[0]
        poprzednia = migawka
    if ostatnia_praca is not None:
        wynik["bezczynna_od_s"] = int(teraz - ostatnia_praca)
    else:
        wynik["bezczynna_od_s"] = int(min(okno, wiek_s))
        wynik["bezczynna_co_najmniej"] = True
    return wynik


def _stan_zuzycia(cpu: dict[str, Any], wiek_s: float) -> str:
    """„bezczynna”, „pracuje” albo „obserwowana” (za mało historii, by ocenić)."""
    if cpu["okno_s"] is not None and cpu["okno_s"] >= MIN_OBSERWACJA_S:
        return "bezczynna" if cpu["bezczynna_od_s"] is not None and cpu["bezczynna_od_s"] >= MIN_OBSERWACJA_S else "pracuje"
    od_startu = cpu["cpu_od_startu_proc"]
    if wiek_s >= MIN_WIEK_BEZ_HISTORII_S and od_startu is not None and od_startu <= BEZCZYNNA_OD_STARTU_PROC:
        return "bezczynna"
    return "obserwowana"


def _czlonek(p: Proces) -> dict[str, Any]:
    return {"pid": p.pid, "start": p.start, "nazwa": p.nazwa, "pamiec_b": p.pss_b}


def _grupa(
    k: Kontekst, identyfikator: str, rodzaj: str, nazwa: str, opis: str, czlonkowie: list[Proces], sesja: dict[str, Any] | None,
    projekt: str | None, waznosc: str | None, stan_sesji: str | None,
) -> dict[str, Any]:
    zywi = [p for p in czlonkowie if p.stan != "Z"]
    wiek_s = max((k.teraz_unix() - p.start_s for p in zywi), default=0.0)
    cpu = _cpu_okna(k, czlonkowie)
    zuzycie = _stan_zuzycia(cpu, wiek_s)
    if stan_sesji == STAN_ROZLACZONA:
        pozostalosc = wiek_s >= MIN_WIEK_ROZLACZONEJ_S and zuzycie == "bezczynna"
    else:
        pozostalosc = stan_sesji == STAN_ZAKONCZONA and wiek_s >= MIN_WIEK_POZOSTALOSCI_S
    if pozostalosc:
        stan = "pozostalosc"
    elif stan_sesji in STANY_POZOSTALOSCI:
        stan = "obserwowana"
    elif rodzaj == "sesja":
        stan = "pracuje" if stan_sesji == STAN_AKTYWNA else "bezczynna"
    else:
        stan = zuzycie
    najwieksze = sorted(zywi, key=lambda p: p.pss_b, reverse=True)
    return {
        "id": identyfikator, "rodzaj": rodzaj, "nazwa": nazwa, "opis": opis, "projekt": projekt,
        "waznosc": "pozostalosc" if pozostalosc else waznosc, "stan": stan, "stan_sesji": stan_sesji, "sesja": sesja,
        "od": iso(min((p.start_s for p in zywi), default=None)), "wiek_s": int(wiek_s), **_sumy(czlonkowie), **cpu,
        "pozostalosc": pozostalosc, "powod": None, "mozna_zakonczyc": False, "blokada": None, "pominiete": 0,
        "czlonkowie": [_czlonek(p) for p in najwieksze[:LIMIT_CZLONKOW_W_LISCIE]],
        "czlonkowie_wszyscy": [[p.pid, p.start] for p in najwieksze[:LIMIT_CZLONKOW_RAZEM]],
        "_procesy": zywi,
    }


def _powod_pozostalosci(grupa: dict[str, Any]) -> str:
    wiek = czas_trwania(grupa["wiek_s"])
    sesja = grupa["sesja"]
    nazwa = f"„{sesja['nazwa']}”" if sesja and sesja.get("nazwa") else None
    if grupa["stan_sesji"] == STAN_ROZLACZONA:
        return (
            f"Uruchomiło ją połączenie SSH bez programu Claude, w którym od {wiek} nic się nie dzieje. "
            "Sesja, do której należała, najpewniej się zakończyła."
        )
    if nazwa:
        return f"Sesja Claude {nazwa}, do której to należało, już się zakończyła. Procesy działają od {wiek}."
    return f"Sesja Claude, do której to należało, już się zakończyła. Procesy działają od {wiek}."


def _grupy_przegladarek(k: Kontekst, drzewo: Drzewo, sesje_: Sesje, zajete: set[int]) -> list[dict[str, Any]]:
    """Jedna pozycja na przeglądarkę: pomocnik `playwright mcp` (jeśli jest), drzewo Chrome i jego uchwyty zgłaszania awarii."""
    korzenie: list[Proces] = [p for p in drzewo.tabela if _pomocnik_przegladarki(p) and _poza_uslugami(p)]
    wzieci = set()
    for korzen in korzenie:
        wzieci.update(x.pid for x in drzewo.potomkowie(korzen))
    korzenie += [p for p in drzewo.tabela if _glowny_proces_przegladarki(p) and _poza_uslugami(p) and p.pid not in wzieci and not any(x.pid in wzieci for x in drzewo.przodkowie(p))]
    uchwyty = [p for p in drzewo.tabela if _uchwyt_awarii(p) and _poza_uslugami(p)]
    grupy = []
    for korzen in korzenie:
        czlonkowie = [korzen, *drzewo.potomkowie(korzen)]
        numery_uchwytow = {int(w) for p in czlonkowie if (w := _argument(p, "--crashpad-handler-pid=")) and w.isdigit()}
        glowne = [p for p in uchwyty if p.pid in numery_uchwytow]
        for uchwyt in uchwyty:
            if uchwyt not in glowne and uchwyt.pid not in zajete and any(abs(uchwyt.start_s - g.start_s) <= 5 for g in glowne):
                glowne.append(uchwyt)
        czlonkowie += [u for u in glowne if u not in czlonkowie]
        czlonkowie = [p for p in czlonkowie if p.pid not in zajete]
        if not czlonkowie:
            continue
        zajete.update(p.pid for p in czlonkowie)
        wlasciciel = sesje_.wlasciciel(korzen)
        stan_sesji = wlasciciel["stan"] if wlasciciel is not None else _stan_bez_sesji(drzewo, korzen, sesje_.zywe)
        powiazana = wlasciciel is not None or stan_sesji in STANY_POZOSTALOSCI
        nazwa = "Przeglądarka sesji Claude" if powiazana else "Przeglądarka bez okna"
        opis = (
            "Przeglądarka bez okna (Chrome) uruchomiona przez narzędzie Playwright, którego Claude używa do sprawdzania stron. "
            "Każda sesja Claude ma własną; po zakończeniu sesji przeglądarka powinna zniknąć."
        )
        grupy.append(_grupa(k, f"przegladarka:{korzen.pid}:{korzen.start}", "przegladarka", nazwa, opis, czlonkowie, wlasciciel, "claude", opisy_uslug.WAZNOSC_NARZEDZIE, stan_sesji))
    return grupy


def _grupy_sieroty(k: Kontekst, drzewo: Drzewo, sesje_: Sesje, zajete: set[int]) -> list[dict[str, Any]]:
    """Procesy rozpoznane jako pozostawione po sesjach (zmienne CLAUDE_PID, CLAUDECODE), po jednej grupie na zakończoną sesję."""
    zbiory: dict[str, list[Proces]] = {}
    for p in drzewo.tabela:
        if "sierota" not in p.powody or p.pid in zajete:
            continue
        wlasciciel = procesy.zmienne_procesu(k, p).get("CLAUDE_PID", "")
        zbiory.setdefault(wlasciciel if wlasciciel.isdigit() else "nieznany", []).append(p)
    grupy = []
    for wlasciciel, czlonkowie in sorted(zbiory.items()):
        sesja = sesje_.wlasciciel(czlonkowie[0])
        if sesja is not None and sesja["stan"] in (STAN_AKTYWNA, STAN_BEZCZYNNA):
            continue
        zajete.update(p.pid for p in czlonkowie)
        opis = "Programy uruchomione przez sesję Claude Code, której już nie ma (serwery prób, powłoki, narzędzia). Nikt na nie nie czeka."
        grupy.append(_grupa(k, f"sieroty:{wlasciciel}", "procesy-sesji", "Procesy zakończonej sesji", opis, czlonkowie, sesja, "claude", opisy_uslug.WAZNOSC_NARZEDZIE, STAN_ZAKONCZONA))
    return grupy


def _grupy_sesji(k: Kontekst, drzewo: Drzewo, sesje_: Sesje, zajete: set[int]) -> list[dict[str, Any]]:
    grupy = []
    for pid, sesja in sesje_.zywe.items():
        korzen = drzewo.po_pid[pid]
        czlonkowie = [x for x in (korzen, *drzewo.potomkowie(korzen)) if x.pid not in zajete and x.stan != "Z"]
        if not czlonkowie:
            continue
        zajete.update(x.pid for x in czlonkowie)
        nazwa = f"Sesja Claude „{sesja['nazwa']}”" if sesja.get("nazwa") else "Sesja Claude"
        opis = "Rozmowa z asystentem Claude Code: sam program, jego narzędzia i uruchomione przez niego podprocesy."
        grupy.append(_grupa(k, f"sesja:{korzen.pid}:{korzen.start}", "sesja", nazwa, opis, czlonkowie, sesja, "claude", opisy_uslug.WAZNOSC_NARZEDZIE, sesja["stan"]))
    return grupy


def _grupy_uslug(k: Kontekst, drzewo: Drzewo, uslugi: dict[str, dict[str, Any]], zajete: set[int]) -> list[dict[str, Any]]:
    zbiory: dict[str, list[Proces]] = {}
    for p in drzewo.tabela:
        if p.rodzaj_grupy == "usluga" and p.pid not in zajete and not p.jadro and p.stan != "Z":
            zbiory.setdefault(p.klucz_grupy, []).append(p)
    grupy = []
    for jednostka, czlonkowie in zbiory.items():
        if len(czlonkowie) < 2:
            continue
        fakty = uslugi.get(jednostka)
        opis = fakty["opis_prosty"] if fakty and fakty.get("opis_prosty") else opisy_uslug.opisz_usluge(jednostka).tekst
        projekt = fakty["projekt"] if fakty else opisy_uslug.opisz_usluge(jednostka).projekt
        waznosc = fakty["waznosc"] if fakty else opisy_uslug.opisz_usluge(jednostka).waznosc
        grupy.append(_grupa(k, f"usluga:{jednostka}", "usluga", jednostka, opis or "Usługa systemowa.", czlonkowie, None, projekt, waznosc, None))
    return grupy


def _grupy_kontenerow(k: Kontekst, drzewo: Drzewo, kontenery: dict[str, dict[str, Any]], zajete: set[int]) -> list[dict[str, Any]]:
    zbiory: dict[str, list[Proces]] = {}
    for p in drzewo.tabela:
        if p.rodzaj_grupy == "kontener" and p.pid not in zajete and not p.jadro and p.stan != "Z":
            zbiory.setdefault(p.nazwa_grupy.removeprefix("kontener "), []).append(p)
    grupy = []
    for nazwa, czlonkowie in zbiory.items():
        fakty = kontenery.get(nazwa, {})
        opis = opisy_uslug.opisz_kontener(nazwa, fakty.get("projekt"), fakty.get("obraz"))
        grupy.append(_grupa(k, f"kontener:{nazwa}", "kontener", f"Kontener {nazwa}", opis.tekst or "Kontener Docker.", czlonkowie, None, opis.projekt, opis.waznosc, None))
    return grupy


def _oznacz_zakonczalnosc(k: Kontekst, grupa: dict[str, Any], drzewo: Drzewo) -> None:
    """Dla pozostałości: które procesy wolno zakończyć ze strony (te same reguły co przy pojedynczym procesie) i dlaczego grupa jest pozostałością."""
    grupa["powod"] = _powod_pozostalosci(grupa) if grupa["stan_sesji"] in STANY_POZOSTALOSCI else None
    if not grupa["pozostalosc"]:
        return
    dozwolone, zablokowane = [], []
    for p in grupa["_procesy"]:
        ocena = procesy.ocen_zakonczenie(k, p, drzewo.po_pid)
        (dozwolone if ocena.dozwolone and not p.claude else zablokowane).append((p, ocena))
    grupa["mozna_zakonczyc"] = bool(dozwolone)
    grupa["blokada"] = next((o.blokada for _, o in zablokowane if o.blokada), None) if zablokowane and not dozwolone else None
    grupa["pominiete"] = len(zablokowane)
    grupa["_do_zakonczenia"] = [p for p, _ in dozwolone]


def oblicz(k: Kontekst, tabela: list[Proces] | None = None, uslugi: list[dict[str, Any]] | None = None, kontenery: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Grupy procesów z powiązaniem z sesjami; pola zaczynające się od „_” (listy procesów) służą wewnętrznie i nie trafiają do JSON."""
    drzewo = Drzewo.z_tabeli(tabela if tabela is not None else k.tabela_procesow)
    sesje_ = Sesje(k, drzewo)
    zajete: set[int] = set()
    uslugi_po_nazwie = {u["jednostka"]: u for u in uslugi or [] if isinstance(u, dict) and "jednostka" in u}
    kontenery_po_nazwie = {c["nazwa"]: c for c in kontenery or [] if isinstance(c, dict) and "nazwa" in c}
    grupy = _grupy_przegladarek(k, drzewo, sesje_, zajete)
    grupy += _grupy_sieroty(k, drzewo, sesje_, zajete)
    grupy += _grupy_sesji(k, drzewo, sesje_, zajete)
    grupy += _grupy_uslug(k, drzewo, uslugi_po_nazwie, zajete)
    grupy += _grupy_kontenerow(k, drzewo, kontenery_po_nazwie, zajete)
    for grupa in grupy:
        _oznacz_zakonczalnosc(k, grupa, drzewo)
    grupy.sort(key=lambda g: (not g["pozostalosc"], -(g["pamiec_b"] + g["swap_b"])))
    return {"grupy": grupy, "sesje": list(sesje_.zywe.values()), "drzewo": drzewo}


def podsumowanie(grupy: list[dict[str, Any]]) -> dict[str, Any]:
    pozostalosci = [g for g in grupy if g["pozostalosc"]]
    return {
        "grupy": len(grupy),
        "pozostalosci": {
            "grupy": len(pozostalosci), "procesy": sum(g["procesy"] for g in pozostalosci), "pamiec_b": sum(g["pamiec_b"] for g in pozostalosci),
        },
        "bezczynne": sum(1 for g in grupy if g["stan"] == "bezczynna" and not g["pozostalosc"] and g["rodzaj"] in ("przegladarka", "sesja")),
    }


def dla_strony(grupa: dict[str, Any]) -> dict[str, Any]:
    return {pole: wartosc for pole, wartosc in grupa.items() if not pole.startswith("_")}


def szczegoly_dla_strony(k: Kontekst, wynik: dict[str, Any], serwer: str) -> dict[str, Any]:
    grupy = [dla_strony(g) for g in wynik["grupy"]]
    projekty: dict[str, int] = {}
    for g in grupy:
        projekty[g["projekt"] or ""] = projekty.get(g["projekt"] or "", 0) + 1
    return {
        "serwer": serwer, "zebrano": iso(k.teraz_unix()), "grupy": grupy, "sesje": wynik["sesje"],
        "podsumowanie": podsumowanie(grupy),
        "progi": {
            "sesja_aktywna_s": SESJA_AKTYWNA_DO_S, "min_obserwacja_s": MIN_OBSERWACJA_S, "min_wiek_pozostalosci_s": MIN_WIEK_POZOSTALOSCI_S, "min_wiek_rozlaczonej_s": MIN_WIEK_ROZLACZONEJ_S,
            "bezczynna_cpu_proc": BEZCZYNNA_CPU_PROC,
        },
        "projekty": [{"id": projekt or None, "liczba": liczba} for projekt, liczba in projekty.items()],
    }


RODZAJE_GRUP_ZNACZNIKA = ("przegladarka", "sesja", "procesy-sesji")


def _oznacz_procesy_w_stanie(stan: dict[str, Any], grupy: list[dict[str, Any]]) -> None:
    """Procesy z list stanu (największe, najbardziej zajęte, do przejrzenia) dostają krótki znacznik grupy i stanu jej sesji."""
    znaczniki: dict[tuple[int, str], dict[str, Any]] = {}
    for grupa in grupy:
        if grupa["rodzaj"] not in RODZAJE_GRUP_ZNACZNIKA:
            continue
        znacznik = {"id": grupa["id"], "nazwa": grupa["nazwa"], "stan": grupa["stan"], "stan_sesji": grupa["stan_sesji"], "sesja": (grupa["sesja"] or {}).get("nazwa")}
        for pid, start in grupa["czlonkowie_wszyscy"]:
            znaczniki[(pid, start)] = znacznik
    miejsca: list[Any] = [
        (stan.get("pamiec") or {}).get("najwieksze"), (stan.get("pamiec") or {}).get("najwieksze_swap"), (stan.get("procesor") or {}).get("najwiecej"),
        *((stan.get("procesy") or {}).get(kategoria) for kategoria in ("sieroty", "zapomniane", "wiszace", "zatrzymane")),
        [z.get("rodzic") for z in (stan.get("procesy") or {}).get("zombie", []) if isinstance(z, dict)],
    ]
    for lista in miejsca:
        for wpis in lista if isinstance(lista, list) else []:
            znacznik = znaczniki.get((wpis.get("pid"), wpis.get("start"))) if isinstance(wpis, dict) else None
            if znacznik is not None:
                wpis["porzadek"] = znacznik


def dolacz(k: Kontekst, stan: dict[str, Any]) -> None:
    """Dopisuje do stanu serwera krótkie podsumowanie (liczba pozostałości) i stan sesji Claude, a pełne szczegóły zapamiętuje dla strony."""
    uslugi = stan["uslugi"] if isinstance(stan.get("uslugi"), list) else []
    kontenery = stan["kontenery"].get("lista", []) if isinstance(stan.get("kontenery"), dict) else []
    zapisz_migawke(k, k.tabela_procesow)
    wynik = oblicz(k, uslugi=uslugi, kontenery=kontenery)
    szczegoly = szczegoly_dla_strony(k, wynik, k.ustawienia.serwer)
    pamiec = stan_porzadku(k)
    pamiec.szczegoly, pamiec.czas_szczegolow = szczegoly, time.monotonic()
    if isinstance(stan.get("procesy"), dict) and stan["procesy"].get("dostepne") is not False:
        stan["procesy"]["porzadek"] = szczegoly["podsumowanie"]
    _oznacz_procesy_w_stanie(stan, szczegoly["grupy"])
    lista = stan["sesje"].get("claude") if isinstance(stan.get("sesje"), dict) else None
    if isinstance(lista, list):
        po_pid = {s["pid"]: s for s in wynik["sesje"]}
        for wpis in lista:
            sesja = po_pid.get(wpis["pid"])
            if sesja is not None:
                wpis.update({"stan_sesji": sesja["stan"], "bezczynna_od_s": sesja["bezczynna_od_s"], "cel": sesja["cel"], "identyfikator": sesja["id"]})


def szczegoly(k: Kontekst) -> dict[str, Any]:
    """Szczegóły dla strony: ostatni wynik próbkowania, a gdy go nie ma albo jest stary (np. polecenie wywołane osobnym procesem), świeże obliczenie."""
    stan = stan_porzadku(k)
    if stan.szczegoly is not None and time.monotonic() - stan.czas_szczegolow < CZAS_WAZNOSCI_ODCZYTU_S:
        return stan.szczegoly
    sekcja_kontenerow = modul_kontenerow.zbierz(k)
    tabela = procesy.odczytaj_tabele(k)
    k.tabela_procesow = tabela
    po_pid = {p.pid: p for p in tabela}
    procesy.klasyfikuj_podstawowo(k, tabela, po_pid)
    lista = sekcja_kontenerow.get("lista", []) if isinstance(sekcja_kontenerow, dict) else []
    return szczegoly_dla_strony(k, oblicz(k, tabela, kontenery=lista), k.ustawienia.serwer)

