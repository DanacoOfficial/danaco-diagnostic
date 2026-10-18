"""Porządek procesów: powiązanie z sesjami Claude Code, grupy (przeglądarki, procesy sesji, usługi, kontenery), bezczynność i pozostałości.

Proces należy do sesji, gdy wśród jego przodków jest proces Claude Code. Identyfikator sesji pochodzi z wiersza poleceń
(`--resume`, `--session-id`), ze zmiennych `CLAUDE_CODE_SESSION_ID` i `DANACO_SESSION` albo z otwartego katalogu zadań sesji
(`…/.claude/sesje/…/<identyfikator>/tasks`), a katalog sesji z `sesja.json`. Grupa jest pozostałością, gdy jej sesja się zakończyła
albo rodzicem jest połączenie SSH bez Claude, a grupa działa dłużej niż `MIN_WIEK_POZOSTALOSCI_S`. Żywa sesja nigdy nie jest pozostałością.
"""

import os
import re
import socket
import time
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

from . import kontenery as modul_kontenerow
from .. import opisy_uslug
from . import procesy, sesje
from ..kontekst import BladZrodla, Kontekst, czas_trwania, iso, zaokraglij
from ..oczyszczanie import oczysc_tekst
from .procesy import CLK_TCK, Proces

# Próg tylko wyświetlany w stanie (`progi.bezczynna_cpu_proc`, format stanu — decyzja D-21); o bezczynności nie decyduje. Decyzję podejmują
# `PRACA_W_PRZEDZIALE_PROC` (praca w przedziale migawki) i `BEZCZYNNA_OD_STARTU_PROC` (średnia od uruchomienia bez historii próbek) — A03-05.
BEZCZYNNA_CPU_PROC = 0.5
# Przedział migawki liczony jako „praca”, gdy grupa zużyła w nim ponad 2% rdzenia (minuta migawki to 60 s).
PRACA_W_PRZEDZIALE_PROC = 2.0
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
MAKS_PRZODKOW_ZMIENNYCH = 8
CZAS_WAZNOSCI_ODCZYTU_S = 30.0
# Uchwyt awarii Chrome (crashpad) niewskazany przez żaden proces należy do przeglądarki uruchomionej w tym samym czasie (co do sekund).
OKNO_STARTU_UCHWYTU_S = 5.0

STAN_AKTYWNA, STAN_BEZCZYNNA = "aktywna", "bezczynna"
# „ssh”: grupę uruchomiło połączenie SSH bez terminala (pomocnik sesji z innego serwera albo komputera) i to połączenie żyje;
# „nieznana”: nie ma dowodu ani życia, ani końca sesji. Pozostałością bywa tylko grupa o stanie „zakonczona”, czyli z dowodem końca.
STAN_ZAKONCZONA, STAN_SSH, STAN_NIEZNANA, STAN_RECZNA = "zakonczona", "ssh", "nieznana", "reczna"

WZOR_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
WZOR_ARGUMENTU_SESJI = re.compile(r"--(?:resume|session-id)[= ](" + WZOR_UUID.pattern + ")")
WZOR_KATALOGU_SESJI_W_FD = re.compile(r"/\.claude/[^\0]*?/(" + WZOR_UUID.pattern + r")(?:/|\.jsonl$|$)")
WZOR_POMOCNIKA_PRZEGLADARKI = re.compile(r"(^|/)playwright\s+mcp(\s|$)")
PROGRAMY_PRZEGLADAREK = {"chrome", "chromium", "chromium-browser", "headless_shell", "chrome-headless-shell"}
NAZWY_UCHWYTU_AWARII = "chrome_crashpad_handler"
PROGRAMY_KONTENEROW_BEZ_ROOTA = {"catatonit", "conmon", "podman"}


@dataclass
class StanPorzadku:
    """Pamięć między próbkami: migawki zużycia procesora, rozpoznane identyfikatory sesji i ostatni wynik dla strony.

    `migawki` to niezmienna krotka podmieniana w całości (`zapisz_migawke`): czyta ją także wątek akcji (`_cpu_okna` przy przygotowaniu
    `zakoncz-pozostalosci`), a iteracja po kolekcji mutowanej przez próbkę kończyłaby się `RuntimeError` i odpowiedzią 500 (A03-06)."""

    migawki: tuple[tuple[float, dict[tuple[int, str], int]], ...] = ()
    identyfikatory: dict[tuple[int, str], str] = field(default_factory=dict)
    cele: dict[str, tuple[float, str | None]] = field(default_factory=dict)
    szczegoly: dict[str, Any] | None = None
    czas_szczegolow: float = 0.0
    hosty: dict[str, str | None] = field(default_factory=dict)


def stan_porzadku(k: Kontekst) -> StanPorzadku:
    return k.pamiec("porzadek", StanPorzadku)


def zapisz_migawke(k: Kontekst, tabela: list[Proces]) -> None:
    """Zapamiętuje liczniki procesora wszystkich procesów najwyżej raz na minutę, żeby liczyć średnie z 10 i 30 minut."""
    stan = stan_porzadku(k)
    teraz = time.monotonic()
    if stan.migawki and teraz - stan.migawki[-1][0] < PRZERWA_MIGAWEK_S:
        return
    # Nowa krotka zamiast dopisania do wspólnej kolekcji: czytelnik widzi stare albo nowe migawki, nigdy pośrednie (A03-06).
    stan.migawki = (*stan.migawki[-(LICZBA_MIGAWEK - 1):], (teraz, {(p.pid, p.start): p.ticki for p in tabela if not p.jadro}))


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
        elif zmienne.get("DANACO_SESSION"):
            nazwa_katalogu = os.path.basename(zmienne["DANACO_SESSION"].rstrip("/"))
            znaleziony = next((r["identyfikator"] for r in rekordy if os.path.basename(r["katalog"]) == nazwa_katalogu and r["identyfikator"]), None)
    if znaleziony is None:
        znaleziony = _identyfikator_z_fd(k, p)
    if znaleziony is not None:
        stan.identyfikatory[klucz] = znaleziony
    return znaleziony


def _cel_sesji(k: Kontekst, katalog: str | None) -> str | None:
    """Pierwszy wiersz sekcji „Cel” z README.md katalogu sesji (bez komentarzy i podpowiedzi szablonu, z maskowaniem sekretów), zapamiętany do zmiany pliku."""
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
    try:
        with open(sciezka, encoding="utf-8", errors="replace") as plik:
            tresc = sesje.tekst_sekcji(plik.read(MAKS_ODCZYT_README_B), "Cel")
    except OSError:
        return None
    cel = oczysc_tekst(tresc.splitlines()[0].replace("`", ""), MAKS_CEL_SESJI) if tresc else None
    stan.cele[sciezka] = (zmiana, cel)
    return cel


def _ostatni_slad(rekord: dict[str, Any] | None) -> float | None:
    return sesje.ostatni_slad(rekord) if rekord is not None else None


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
        return STAN_AKTYWNA if teraz - ostatni < sesje.AKTYWNA_DO_S else STAN_BEZCZYNNA
    return STAN_AKTYWNA if teraz - proces.start_s < sesje.AKTYWNA_DO_S else STAN_BEZCZYNNA


@dataclass
class Wlasnosc:
    """Wynik oceny, do kogo należy grupa: sesja (jeśli znana), jej stan, dowód po polsku i serwer, z którego przyszło połączenie SSH."""

    sesja: dict[str, Any] | None
    stan: str
    dowod: str | None = None
    serwer: str | None = None


def _adres_aliasu_ssh(k: Kontekst, alias: str, konto: str) -> str | None:
    """Adres, pod który wskazuje alias SSH sąsiada: `ssh -G` z konfiguracją konta sąsiada (jak przy odpytywaniu), a gdy to nie wystarcza — DNS;
    wynik zapamiętany do końca życia usługi."""
    pamiec = stan_porzadku(k).hosty
    if alias not in pamiec:
        adres = None
        for polecenie in (["setpriv", "--reuid", konto, "--regid", konto, "--init-groups", "ssh", "-G", alias], ["ssh", "-G", alias]):
            try:
                kod, wyjscie = k.uruchom(polecenie, 3.0)
            except BladZrodla:
                continue
            adres = next((w.split()[1] for w in wyjscie.splitlines() if kod == 0 and w.startswith("hostname ")), None)
            if adres is not None:
                break
        if adres is None:
            try:
                adres = socket.gethostbyname(alias)
            except OSError:
                adres = None
        pamiec[alias] = adres
    return pamiec[alias]


def _nazwa_hosta(k: Kontekst, adres: str) -> str:
    """Nazwa serwera z ustawień dla adresu IP klienta SSH (adresy sąsiada, jego alias SSH po rozwiązaniu, nazwy peerów sieci prywatnej); gdy nieznana — sam adres."""
    for sasiad in k.ustawienia.sasiedzi:
        hosty = {urlsplit(a).hostname for a in sasiad.adresy}
        hosty |= set((k.sasiedzi.get(sasiad.serwer) or {}).get("adresy") or [])
        if sasiad.ssh:
            hosty |= {sasiad.ssh, _adres_aliasu_ssh(k, sasiad.ssh, sasiad.ssh_konto)}
        if adres in hosty:
            return sasiad.serwer
    return k.ustawienia.siec.nazwy_peerow.get(adres, adres)


class Sesje:
    """Żywe sesje (procesy Claude najwyższego poziomu, także w usługach), zapisane sesje i ocena, do której sesji należy grupa."""

    def __init__(self, k: Kontekst, drzewo: Drzewo) -> None:
        self.k = k
        self.drzewo = drzewo
        self.rekordy = sesje.rekordy(k)
        po_id = {r["identyfikator"]: r for r in self.rekordy if r["identyfikator"]}
        self.po_id = po_id
        self.zywe: dict[int, dict[str, Any]] = {}
        self.po_uuid: dict[str, dict[str, Any]] = {}
        self._oceny: dict[int, Wlasnosc] = {}
        for p in drzewo.tabela:
            if not p.claude or p.stan == "Z" or self.najwyzszy_claude(p) is not p:
                continue
            uuid = _identyfikator_sesji(k, p, self.rekordy)
            rekord = po_id.get(uuid) if uuid else sesje.rekord_procesu(k, p)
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

    def _opis_zapisanej(self, uuid: str, stan: str) -> dict[str, Any]:
        return _opis_sesji(self.k, uuid, self.po_id.get(uuid), None, stan)

    def _zmienne_lancucha(self, korzen: Proces) -> dict[str, str]:
        """Nazwane zmienne środowiska korzenia grupy i jego przodków (bliższy przodek wygrywa); zmienne sesji bywają tylko u rodzica."""
        wynik: dict[str, str] = {}
        for p in [korzen, *self.drzewo.przodkowie(korzen)][:MAKS_PRZODKOW_ZMIENNYCH]:
            for nazwa, wartosc in procesy.zmienne_procesu(self.k, p).items():
                wynik.setdefault(nazwa, wartosc)
        return wynik

    def _z_przodkow(self, korzen: Proces, zmienne: dict[str, str]) -> Wlasnosc | None:
        """SSH bez terminala (żywe połączenie), uruchomienie ręczne albo None, gdy proces jest osierocony (rodzicem init, menedżer usług, serwer Claude)."""
        for przodek in self.drzewo.przodkowie(korzen):
            tekst = _tekst_polecenia(przodek)
            if przodek.nazwa == "sshd-session" or tekst.startswith("sshd-session:"):
                if "@pts" in tekst:
                    return Wlasnosc(None, STAN_RECZNA, "Uruchomiono z połączenia SSH z terminalem, więc to nie jest pozostałość po sesji Claude.")
                klient = zmienne.get("SSH_CONNECTION", "").split(" ")[0]
                serwer = _nazwa_hosta(self.k, klient) if klient else None
                skad = f"z serwera {serwer}" if serwer else "z innego serwera lub komputera"
                return Wlasnosc(None, STAN_SSH, f"Pomocnik sesji uruchomiony {skad} przez żywe połączenie SSH (PID {przodek.pid}); dopóki ono trwa, grupa nie jest pozostałością.", serwer)
            if _program(przodek) == "systemd" or przodek.comm == "systemd" or "/.claude/remote/" in tekst:
                continue
            # Żywy przodek: jego własna ocena przechodzi na proces (drzewo po zakończonej sesji ma jeden dowód; powłoka użytkownika — żaden).
            ocena = self.ocen(przodek)
            if ocena.stan in (STAN_ZAKONCZONA, STAN_AKTYWNA, STAN_BEZCZYNNA, STAN_SSH):
                return ocena
            return Wlasnosc(None, STAN_RECZNA, f"Uruchomiono z programu {przodek.nazwa} (PID {przodek.pid}), który działa; to nie jest pozostałość po sesji Claude.")
        return None

    def ocen(self, korzen: Proces) -> Wlasnosc:
        if korzen.pid not in self._oceny:
            self._oceny[korzen.pid] = self._ocen(korzen)
        return self._oceny[korzen.pid]

    def _ocen(self, korzen: Proces) -> Wlasnosc:
        """Do której sesji należy proces i czy jej koniec jest udowodniony.

        Dowód życia: Claude wśród przodków (także w usłudze), `CLAUDE_PID` żywego Claude z wcześniejszym czasem startu albo identyfikator żywej
        sesji. Dowód końca: `CLAUDE_PID` martwy albo użyty przez inny program, albo identyfikator sesji zapisanej jako zakończona. Bez
        żadnego z nich stan to „nieznana”, a grupy nie wolno kończyć.
        """
        najwyzszy = self.najwyzszy_claude(korzen)
        if najwyzszy is not None and najwyzszy.pid in self.zywe:
            zywa = self.zywe[najwyzszy.pid]
            return Wlasnosc(zywa, zywa["stan"])
        zmienne = self._zmienne_lancucha(korzen)
        if zmienne.get("DANACO_KEEP") == "1":
            return Wlasnosc(None, STAN_RECZNA, "Proces ma ustawione DANACO_KEEP=1, czyli właściciel kazał go zostawić.")
        uuid = zmienne.get("CLAUDE_CODE_SESSION_ID", "")
        if not WZOR_UUID.fullmatch(uuid) and zmienne.get("DANACO_SESSION"):
            nazwa_katalogu = os.path.basename(zmienne["DANACO_SESSION"].rstrip("/"))
            uuid = next((r["identyfikator"] for r in self.rekordy if os.path.basename(r["katalog"]) == nazwa_katalogu and r["identyfikator"]), "")
        uuid = uuid if WZOR_UUID.fullmatch(uuid) else ""
        wlasciciel = zmienne.get("CLAUDE_PID", "")
        numer = procesy.numer_z_tekstu(wlasciciel)
        proces_wlasciciela = self.drzewo.po_pid.get(numer) if numer is not None else None
        if proces_wlasciciela is not None and proces_wlasciciela.claude and proces_wlasciciela.stan != "Z" and int(proces_wlasciciela.start) <= int(korzen.start):
            glowny = self.najwyzszy_claude(proces_wlasciciela)
            if glowny is not None and glowny.pid in self.zywe:
                zywa = self.zywe[glowny.pid]
                return Wlasnosc(zywa, zywa["stan"])
        if uuid and uuid in self.po_uuid:
            zywa = self.po_uuid[uuid]
            return Wlasnosc(zywa, zywa["stan"])
        z_przodkow = self._z_przodkow(korzen, zmienne)
        if z_przodkow is not None:
            return z_przodkow
        dowody = []
        if numer is not None and proces_wlasciciela is None:
            dowody.append(f"Proces Claude (PID {numer}), który uruchomił te procesy, już nie działa.")
        elif numer is not None and proces_wlasciciela is not None and (not proces_wlasciciela.claude or int(proces_wlasciciela.start) > int(korzen.start)):
            dowody.append(f"PID {numer}, pod którym działał uruchamiający Claude, należy już do innego programu.")
        rekord = self.po_id.get(uuid) if uuid else None
        if rekord is not None and _zapisana_jako_zakonczona(rekord):
            dowody.append(f"Sesja Claude{' „' + rekord['nazwa'] + '”' if rekord.get('nazwa') else ''} jest zapisana jako zakończona.")
        if dowody:
            return Wlasnosc(self._opis_zapisanej(uuid, STAN_ZAKONCZONA) if uuid else None, STAN_ZAKONCZONA, " ".join(dowody))
        sesja = self._opis_zapisanej(uuid, STAN_NIEZNANA) if uuid else None
        return Wlasnosc(sesja, STAN_NIEZNANA, "Nie ma dowodu, że sesja się zakończyła (proces nie ma zmiennych sesji ani żywego rodzica), więc grupy nie można zakończyć.")


def _zapisana_jako_zakonczona(rekord: dict[str, Any]) -> bool:
    return not rekord.get("aktywna")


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
    migawki = stan.migawki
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
    for migawka in (*migawki[1:], (teraz, {(p.pid, p.start): p.ticki for p in zywi})):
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
    projekt: str | None, waznosc: str | None, stan_sesji: str | None, powod: str | None = None, serwer_sesji: str | None = None,
) -> dict[str, Any]:
    zywi = [p for p in czlonkowie if p.stan != "Z"]
    wiek_s = max((k.teraz_unix() - p.start_s for p in zywi), default=0.0)
    cpu = _cpu_okna(k, czlonkowie)
    zuzycie = _stan_zuzycia(cpu, wiek_s)
    pozostalosc = stan_sesji == STAN_ZAKONCZONA and wiek_s >= MIN_WIEK_POZOSTALOSCI_S
    if pozostalosc:
        stan = "pozostalosc"
    elif stan_sesji == STAN_ZAKONCZONA:
        stan = "obserwowana"
    elif rodzaj == "sesja":
        stan = "pracuje" if stan_sesji == STAN_AKTYWNA else "bezczynna"
    elif rodzaj in ("usluga", "kontener"):
        stan = "pracuje"
    else:
        stan = zuzycie
    if pozostalosc and powod:
        powod = f"{powod} Procesy działają od {czas_trwania(wiek_s)}."
    najwieksze = sorted(zywi, key=lambda p: p.pss_b, reverse=True)
    return {
        "id": identyfikator, "rodzaj": rodzaj, "nazwa": nazwa, "opis": opis, "projekt": projekt,
        "waznosc": "pozostalosc" if pozostalosc else waznosc, "stan": stan, "stan_sesji": stan_sesji, "sesja": sesja,
        "od": iso(min((p.start_s for p in zywi), default=None)), "wiek_s": int(wiek_s), **_sumy(czlonkowie), **cpu,
        "pozostalosc": pozostalosc, "powod": powod, "serwer_sesji": serwer_sesji, "mozna_zakonczyc": False, "powod_pominiecia": None, "pominiete": 0,
        "czlonkowie": [_czlonek(p) for p in najwieksze[:LIMIT_CZLONKOW_W_LISCIE]],
        "czlonkowie_wszyscy": [[p.pid, p.start] for p in najwieksze[:LIMIT_CZLONKOW_RAZEM]],
        "_procesy": zywi,
    }


def _nazwa_przegladarki(stan_sesji: str, serwer: str | None) -> str:
    """Nazwa zgodna ze stanem: nie mówi o sesji Claude tam, gdzie jej nie ustalono."""
    if stan_sesji in (STAN_AKTYWNA, STAN_BEZCZYNNA):
        return "Przeglądarka sesji Claude"
    if stan_sesji == STAN_ZAKONCZONA:
        return "Przeglądarka zakończonej sesji Claude"
    if stan_sesji == STAN_SSH:
        return f"Pomocnik sesji z serwera {serwer}" if serwer else "Pomocnik sesji z innego serwera lub komputera"
    if stan_sesji == STAN_RECZNA:
        return "Przeglądarka uruchomiona ręcznie"
    return "Przeglądarka bez ustalonej sesji"


def _grupy_przegladarek(k: Kontekst, drzewo: Drzewo, sesje_: Sesje, zajete: set[int]) -> list[dict[str, Any]]:
    """Jedna pozycja na przeglądarkę: pomocnik `playwright mcp` (jeśli jest), drzewo Chrome i jego uchwyty zgłaszania awarii."""
    korzenie: list[Proces] = [p for p in drzewo.tabela if _pomocnik_przegladarki(p) and _poza_uslugami(p)]
    wzieci = set()
    for korzen in korzenie:
        wzieci.update(x.pid for x in drzewo.potomkowie(korzen))
    korzenie += [p for p in drzewo.tabela if _glowny_proces_przegladarki(p) and _poza_uslugami(p) and p.pid not in wzieci and not any(x.pid in wzieci for x in drzewo.przodkowie(p))]
    uchwyty = [p for p in drzewo.tabela if _uchwyt_awarii(p) and _poza_uslugami(p)]
    # Uchwyt wskazany w argumentach któregokolwiek procesu Chrome należy do tej przeglądarki; dołączamy tylko drugi, niewskazany przez nikogo.
    nazwane_uchwyty = {n for p in drzewo.tabela if (n := procesy.numer_z_tekstu(_argument(p, "--crashpad-handler-pid="))) is not None}
    grupy = []
    for korzen in korzenie:
        czlonkowie = [korzen, *drzewo.potomkowie(korzen)]
        numery_uchwytow = {n for p in czlonkowie if (n := procesy.numer_z_tekstu(_argument(p, "--crashpad-handler-pid="))) is not None}
        glowne = [p for p in uchwyty if p.pid in numery_uchwytow]
        for uchwyt in uchwyty:
            if uchwyt not in glowne and uchwyt.pid not in zajete and uchwyt.pid not in nazwane_uchwyty and any(abs(uchwyt.start_s - g.start_s) <= OKNO_STARTU_UCHWYTU_S for g in glowne):
                glowne.append(uchwyt)
        czlonkowie += [u for u in glowne if u not in czlonkowie]
        czlonkowie = [p for p in czlonkowie if p.pid not in zajete]
        if not czlonkowie:
            continue
        zajete.update(p.pid for p in czlonkowie)
        ocena = sesje_.ocen(korzen)
        opis = (
            "Przeglądarka bez okna (Chrome) uruchomiona przez narzędzie Playwright, którego Claude używa do sprawdzania stron. "
            "Każda sesja Claude ma własną; po zakończeniu sesji przeglądarka powinna zniknąć."
        )
        grupy.append(_grupa(
            k, f"przegladarka:{korzen.pid}:{korzen.start}", "przegladarka", _nazwa_przegladarki(ocena.stan, ocena.serwer), opis, czlonkowie, ocena.sesja, "claude",
            opisy_uslug.WAZNOSC_NARZEDZIE, ocena.stan, ocena.dowod, ocena.serwer,
        ))
    return grupy


def _chroniony_przez_srodowisko(p: Proces) -> bool:
    """Proces menedżera kontenerów (catatonit, conmon, podman) albo usługi konta użytkownika (`user@*.service`): nigdy pozostałość."""
    return _program(p) in PROGRAMY_KONTENEROW_BEZ_ROOTA or "/user@" in p.cgroup


def _grupy_sieroty(k: Kontekst, drzewo: Drzewo, sesje_: Sesje, zajete: set[int]) -> list[dict[str, Any]]:
    """Procesy rozpoznane jako pozostawione po sesjach, każdy oceniany osobno; grupa powstaje dla jednego klucza (`CLAUDE_PID`,
    identyfikator sesji albo „nieznany”) i jednego stanu, więc członek z dowodem końca nie trafia razem z członkiem bez dowodu."""
    zbiory: dict[tuple[str, str], list[tuple[Proces, Wlasnosc]]] = {}
    for p in drzewo.tabela:
        if "sierota" not in p.powody or p.pid in zajete or _chroniony_przez_srodowisko(p):
            continue
        ocena = sesje_.ocen(p)
        if ocena.stan in (STAN_AKTYWNA, STAN_BEZCZYNNA):
            continue
        zmienne = procesy.zmienne_procesu(k, p)
        klucz = zmienne.get("CLAUDE_PID", "")
        if not klucz.isdigit():
            klucz = (ocena.sesja or {}).get("id") or zmienne.get("CLAUDE_CODE_SESSION_ID") or os.path.basename(zmienne.get("DANACO_SESSION", "").rstrip("/")) or "nieznany"
        zbiory.setdefault((str(klucz), ocena.stan), []).append((p, ocena))
    grupy = []
    for (klucz, stan), wpisy in sorted(zbiory.items()):
        czlonkowie = [p for p, _ in wpisy]
        ocena = wpisy[0][1]
        zajete.update(p.pid for p in czlonkowie)
        opis = "Programy uruchomione przez sesję Claude Code (serwery prób, powłoki, narzędzia), której koniec ustala się po zmiennych procesu."
        nazwa = "Procesy zakończonej sesji" if stan == STAN_ZAKONCZONA else "Procesy bez ustalonej sesji"
        identyfikator = f"sieroty:{klucz}" if stan == STAN_ZAKONCZONA else f"sieroty:{klucz}:{stan}"
        grupy.append(_grupa(
            k, identyfikator, "procesy-sesji", nazwa, opis, czlonkowie, ocena.sesja, "claude", opisy_uslug.WAZNOSC_NARZEDZIE, stan, ocena.dowod, ocena.serwer,
        ))
    return grupy


def _grupy_sesji(k: Kontekst, drzewo: Drzewo, sesje_: Sesje, zajete: set[int]) -> list[dict[str, Any]]:
    grupy = []
    for pid, sesja in sesje_.zywe.items():
        korzen = drzewo.po_pid[pid]
        if not _poza_uslugami(korzen):
            continue
        czlonkowie = [x for x in (korzen, *drzewo.potomkowie(korzen)) if x.pid not in zajete and x.stan != "Z"]
        if not czlonkowie:
            continue
        zajete.update(x.pid for x in czlonkowie)
        nazwa = f"Sesja Claude „{sesja['nazwa']}”" if sesja.get("nazwa") else "Sesja Claude"
        opis = "Rozmowa z asystentem Claude Code: sam program, jego narzędzia i uruchomione przez niego podprocesy."
        grupy.append(_grupa(k, f"sesja:{korzen.pid}:{korzen.start}", "sesja", nazwa, opis, czlonkowie, sesja, "claude", opisy_uslug.WAZNOSC_NARZEDZIE, sesja["stan"], "Rozmowa z Claude Code żyje: proces działa."))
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


def _powod_pominiecia_czlonka(p: Proces, grupa: dict[str, Any], sesje_: Sesje) -> str | None:
    """Dlaczego członek grupy-pozostałości nie wchodzi do zbiorczego zakończenia mimo oceny grupy; ocena sesji liczona osobno dla każdego procesu."""
    if _chroniony_przez_srodowisko(p):
        return "Proces menedżera kontenerów albo usługi konta użytkownika (user@*.service) nigdy nie jest pozostałością."
    stan = sesje_.ocen(p).stan
    if stan in (STAN_AKTYWNA, STAN_BEZCZYNNA, STAN_SSH, STAN_RECZNA):
        return "Ten proces należy do żywej sesji albo został uruchomiony ręcznie, więc nie jest pozostałością."
    if grupa["rodzaj"] == "procesy-sesji" and stan != STAN_ZAKONCZONA:
        return "Dla tego procesu nie ma dowodu, że jego sesja się zakończyła."
    return None


def _oznacz_zakonczalnosc(k: Kontekst, grupa: dict[str, Any], drzewo: Drzewo, sesje_: Sesje) -> None:
    """Dla pozostałości: które procesy obejmie zbiorcze zakończenie. To selekcja pozostałości, a nie blokada: każdy proces można zakończyć osobno
    przyciskiem przy nim. Zbiorcze zakończenie pomija proces żywej sesji i proces bez dowodu końca sesji (osobna ocena każdego PID), proces
    z DANACO_KEEP=1, proces, któremu sygnał nic nie zrobi, oraz proces krytyczny dla serwera (jego skutki opisuje dopiero okno osobnego zakończenia)."""
    if not grupa["pozostalosc"]:
        return
    dozwolone: list[Proces] = []
    pominiete: list[tuple[str | None, str | None]] = []
    for p in grupa["_procesy"]:
        ocena = procesy.ocen_zakonczenie(k, p, drzewo.po_pid)
        powod, rodzaj = _powod_pominiecia_czlonka(p, grupa, sesje_), "sesja"
        if powod is None and procesy.zmienne_procesu(k, p).get("DANACO_KEEP") == "1":
            powod, rodzaj = "Proces ma ustawione DANACO_KEEP=1, czyli właściciel kazał go zostawić.", "zostaw"
        elif powod is None and not ocena.dozwolone:
            powod, rodzaj = ocena.niemozliwe, ocena.rodzaj_niemozliwosci
        elif powod is None and ocena.krytycznosc not in (None, "sesja-aktywna"):
            powod, rodzaj = f"{ocena.skutek} Zakończ ten proces osobno, przyciskiem przy nim.", "krytyczny"
        if powod is None and not p.claude:
            dozwolone.append(p)
        else:
            pominiete.append((powod, rodzaj if powod is not None else None))
    grupa["mozna_zakonczyc"] = bool(dozwolone)
    grupa["powod_pominiecia"] = next((powod for powod, _ in pominiete if powod), None) if pominiete and not dozwolone else None
    grupa["pominiete"] = len(pominiete)
    grupa["_do_zakonczenia"] = dozwolone
    if not dozwolone and all(rodzaj in ("sesja", "zostaw") for _, rodzaj in pominiete):
        grupa.update({"pozostalosc": False, "stan": "obserwowana", "waznosc": opisy_uslug.WAZNOSC_NARZEDZIE, "powod_pominiecia": None, "mozna_zakonczyc": False})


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
        _oznacz_zakonczalnosc(k, grupa, drzewo, sesje_)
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
            "sesja_aktywna_s": sesje.AKTYWNA_DO_S, "min_obserwacja_s": MIN_OBSERWACJA_S, "min_wiek_pozostalosci_s": MIN_WIEK_POZOSTALOSCI_S,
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
    procesy.zastosuj_ostatnie_powody(k, tabela)
    lista = sekcja_kontenerow.get("lista", []) if isinstance(sekcja_kontenerow, dict) else []
    return szczegoly_dla_strony(k, oblicz(k, tabela, kontenery=lista), k.ustawienia.serwer)

