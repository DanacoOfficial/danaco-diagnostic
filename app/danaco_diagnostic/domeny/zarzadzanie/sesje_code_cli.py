"""Pełny wykaz sesji Claude Code na serwerze, odczyty ich opisu i przebiegu oraz usuwanie do kosza i kończenie procesu sesji.

Sesje zapisane to katalogi sesji kont (`<sesje>/<konto>/<data>-<id>/`: README.md, sesja.json, transkrypt.jsonl, robocze/) i
transkrypty `<konfiguracja>/projects/<projekt>/<identyfikator>.jsonl` w katalogach konfiguracji Claude Code: domy kont, asystent
diagnostyki, profile Code CLI aplikacji (ustawienie `konfiguracje_claude`) i `CLAUDE_CONFIG_DIR` działających procesów. Odczyty
i akcje działają jako root (w usłudze albo przez `zarzadzanie-odczyt` na innym serwerze Danaco). Strona wskazuje sesję kluczem
(identyfikator sesji albo `konto/katalog`), a ścieżki zawsze pochodzą z odnalezionych tu korzeni. Procesy sesji są w stanie
serwera (`sesje.claude`), więc ten moduł opisuje tylko to, co leży na dysku; treść plików sesji (opis, metadane transkryptu, strony
przebiegu rozmowy, maskowanie) czyta `sesje_code_cli_przebieg`.
"""

import contextlib
import glob
import json
import os
import pwd
import re
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

from ... import eksplorator, kosz_wpisy, krytyczne, porzadek, procesy, sesje
from . import sesje_code_cli_przebieg as przebieg
from . import zakonczenie_grup
from ...kontekst import BladZrodla, Kontekst, bajty_tekst, czas_trwania, iso, liczba_z_nazwa
from ...opis_akcji import OpisAkcji
from ...opisy_uslug import projekt_z_katalogu
from ...procesy import Proces
from ...ustawienia import Ustawienia
from ...uwierzytelnianie import BladAkcji

USUN = "usun-sesje-claude"
ZAKONCZ = sesje.AKCJA_ZAKONCZENIA
AKCJE = (USUN, ZAKONCZ)
WZOR_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
WZOR_KONTA = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")
WZOR_KATALOGU_SESJI = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")
# Nazwa katalogu sesji, jaką nadaje hook sesji: `<RRRR-MM-DD>-<pierwsze 8 znaków identyfikatora>`. Inny katalog nie jest sesją,
# nawet gdy leży tam, gdzie sesje (domy kont, katalogi grup tożsamości, katalog kluczy konta).
WZOR_NAZWY_SESJI = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}-[0-9a-f]{8}$")
# Katalogi grup tożsamości w danaco-user (zakłada i kontroluje je danaco-account): grupują domy kont, nie są ani kontem, ani sesją.
GRUPY_TOZSAMOSCI = ("danaco-official", "danaco-code-cli", "danaco-vm-remote")
KATALOG_SESJI_KONTA = "sessions"
ETYKIETY_KATEGORII = {
    "wlasciciel-aplikacja": "aplikacja Claude", "wlasciciel-terminal": "terminal", "podagent": "podagent", "asystent": "asystent diagnostyki",
    "aplikacja": "Code CLI aplikacji", "inne": "inne uruchomienie",
}
MAKS_SESJI = 3000
MAKS_PROJEKTOW_W_KORZENIU = 2000
MAKS_PLIKOW_W_PROJEKCIE = 5000
MAKS_KORZENI_Z_WZORCA = 200
# Sesja, która zapisała coś na dysku w tym czasie, może jeszcze pracować (proces nierozpoznany albo na innym koncie).
CISZA_PRZED_USUNIECIEM_S = 120


@dataclass(frozen=True)
class Korzen:
    """Katalog konfiguracji Claude Code (z podkatalogiem `projects`), konto, do którego należy, i skąd go znamy."""

    katalog: str
    konto: str
    rodzaj: str


@dataclass
class Sesja:
    klucz: str
    konto: str
    identyfikator: str | None = None
    katalog_sesji: str | None = None
    dane_sesji: dict[str, Any] = field(default_factory=dict)
    # Ścieżka rzeczywista katalogu, w którym odnaleziono katalog sesji (dawny `<sesje>/<konto>` albo `<dom>/sessions/<projekt>[/<asystent>]`).
    rodzic_sesji: str | None = None
    korzen: Korzen | None = None
    # Sesja przejęta z innego konta ma transkrypt w katalogach konfiguracji obu kont.
    korzenie: list[Korzen] = field(default_factory=list)
    transkrypty: list[str] = field(default_factory=list)
    katalogi_transkryptow: list[str] = field(default_factory=list)

    @property
    def sciezki(self) -> list[str]:
        """Wszystko, co należy do sesji na dysku (do usunięcia i do liczenia rozmiaru)."""
        return [s for s in (self.katalog_sesji, *self.transkrypty, *self.katalogi_transkryptow) if s]


# --- odnajdywanie ------------------------------------------------------------------------------------------------------


def _konta_systemu() -> list[tuple[str, str]]:
    return [(w.pw_name, w.pw_dir) for w in pwd.getpwall()]


def _wlasciciel(sciezka: str) -> str:
    try:
        uid = os.stat(sciezka).st_uid
    except OSError:
        return "nieznane"
    try:
        return pwd.getpwuid(uid).pw_name
    except KeyError:
        return str(uid)


def _procesy_claude(k: Kontekst, tabela: list[Proces] | None) -> list[Proces]:
    if tabela is None:
        try:
            tabela = procesy.odczytaj_tabele(k, z_pamiecia=False)
        except OSError:
            return []
    return [p for p in tabela if p.claude and p.stan != "Z"]


def korzenie_konfiguracji(k: Kontekst, tabela: list[Proces] | None = None) -> list[Korzen]:
    """Katalogi konfiguracji Claude Code na tym serwerze bez powtórzeń: po tożsamości katalogu, bo ten sam dysk bywa zamontowany
    pod dwiema ścieżkami (`/danaco` i `/danaco-nexus`), których `realpath` nie łączy."""
    wynik: dict[tuple[int, int], Korzen] = {}

    def dodaj(katalog: str, konto: str | None, rodzaj: str) -> None:
        rzeczywisty = os.path.realpath(katalog)
        if not przebieg.katalog_bez_dowiazania(os.path.join(rzeczywisty, "projects")):
            return
        try:
            st = os.stat(rzeczywisty)
        except OSError:
            return
        wynik.setdefault((st.st_dev, st.st_ino), Korzen(rzeczywisty, konto or _wlasciciel(rzeczywisty), rodzaj))

    u = k.ustawienia
    dodaj(str(u.katalog_danych_asystenta / "konfiguracja"), u.asystent.uzytkownik, "asystent")
    for wzor in u.konfiguracje_claude:
        for katalog in sorted(glob.glob(wzor))[:MAKS_KORZENI_Z_WZORCA]:
            dodaj(katalog, None, "aplikacja")
    for konto, dom in _konta_systemu():
        if dom not in ("", "/") and dom.startswith("/"):
            dodaj(os.path.join(dom, ".claude"), konto, "dom")
    for p in _procesy_claude(k, tabela):
        konfiguracja = procesy.zmienne_procesu(k, p).get("CLAUDE_CONFIG_DIR")
        if konfiguracja and konfiguracja.startswith("/"):
            dodaj(konfiguracja, p.uzytkownik, "proces")
    return sorted(wynik.values(), key=lambda r: (r.konto, r.katalog))


def _wczytaj_json(sciezka: str) -> dict[str, Any]:
    if not przebieg.plik_bez_dowiazania(sciezka):
        return {}
    try:
        with open(sciezka, encoding="utf-8") as plik:
            dane = json.load(plik)
    except (OSError, ValueError):
        return {}
    return dane if isinstance(dane, dict) else {}


def _wpisy(katalog: str, limit: int) -> list[os.DirEntry[str]]:
    try:
        with os.scandir(katalog) as iterator:
            wpisy = []
            for wpis in iterator:
                wpisy.append(wpis)
                if len(wpisy) >= limit:
                    break
            return sorted(wpisy, key=lambda w: w.name)
    except OSError:
        return []


def domy_kont(konta: list[tuple[str, str]]) -> dict[str, str]:
    """Ścieżki rzeczywiste katalogów chronionych → konto: domy z `getent passwd` i katalogi asystentów w katalogach grup tożsamości
    (`danaco-code-cli/danaco-lex` bez wpisu w passwd); wszystkie zakłada i kontroluje danaco-account."""
    domy: dict[str, str] = {}
    for konto, dom in konta:
        if dom.startswith("/") and dom != "/" and os.path.isdir(dom):
            domy.setdefault(os.path.realpath(dom), konto)
    for grupa in sorted({os.path.dirname(d) for d in domy if os.path.basename(os.path.dirname(d)) in GRUPY_TOZSAMOSCI}):
        for wpis in _wpisy(grupa, MAKS_SESJI):
            if wpis.is_dir(follow_symlinks=False) and WZOR_KONTA.fullmatch(wpis.name):
                domy.setdefault(os.path.realpath(wpis.path), wpis.name)
    return domy


def powod_ochrony(sciezka: str, domy: dict[str, str]) -> str | None:
    """Dlaczego wpisu nie wolno usunąć jako części sesji: to katalog grupy tożsamości albo dom konta (katalog asystentów), zawiera taki
    katalog albo leży bezpośrednio w nim (`klucze`, `sessions`, `node_modules` domu). Sprawdzane po ścieżce rzeczywistej."""
    rzeczywista = os.path.realpath(sciezka)
    if os.path.basename(rzeczywista) in GRUPY_TOZSAMOSCI:
        return f"{sciezka} to katalog grupy tożsamości (zarządza nim danaco-account), a nie sesja."
    # Drzewo sesji (`sessions/`, `sessions/<projekt>/`, `sessions/<projekt>/<asystent>/`, dawne `sessions/<konto>/`) zostaje: do kosza idą
    # wyłącznie katalogi pojedynczych sesji w nim, żeby kolejne sesje miały gdzie się zapisać.
    czlony = rzeczywista.split("/")
    if KATALOG_SESJI_KONTA in czlony[-3:] and not WZOR_NAZWY_SESJI.fullmatch(czlony[-1]):
        return f"{sciezka} to katalog drzewa sesji (sessions/ albo jego podkatalog projektu), a nie pojedyncza sesja."
    for dom, konto in domy.items():
        if rzeczywista == dom:
            return f"{sciezka} to katalog domowy konta {konto} (zarządza nim danaco-account), a nie sesja."
        if dom.startswith(rzeczywista.rstrip("/") + "/"):
            return f"{sciezka} zawiera katalog domowy konta {konto}, więc nie jest sesją."
        if os.path.dirname(rzeczywista) == dom:
            return f"{sciezka} leży bezpośrednio w katalogu domowym konta {konto} (konfiguracja konta), a nie w katalogu sesji."
    return None


def powod_odrzucenia_katalogu(sciezka: str, domy: dict[str, str]) -> str | None:
    """Katalog sesji ma nazwę nadaną przez hook sesji i nie jest katalogiem chronionym."""
    if not WZOR_NAZWY_SESJI.fullmatch(os.path.basename(sciezka)):
        return f"{sciezka} nie ma nazwy katalogu sesji (<RRRR-MM-DD>-<identyfikator>), więc nie jest sesją."
    return powod_ochrony(sciezka, domy)


def _katalogi_sesji(u: Ustawienia, domy: dict[str, str]) -> tuple[list[Sesja], list[dict[str, str]]]:
    """Katalogi sesji z dawnego wspólnego katalogu `<sesje>/<konto>/<data>-<id>/` i z układu sesji w domu konta
    `<dom>/sessions/<projekt>/[<asystent>/]<data>-<id>/` (jak `katalogi_sesji` hooka sesji; podagenci leżą w katalogu rodzica).
    Drugi wynik to katalogi odrzucone z powodem (pokazuje je tryb próbny)."""
    wynik: list[Sesja] = []
    odrzucone: list[dict[str, str]] = []
    widziane: set[str] = set()

    def dodaj(katalog: os.DirEntry[str], konto: str) -> None:
        powod = powod_odrzucenia_katalogu(katalog.path, domy)
        if powod:
            odrzucone.append({"sciezka": katalog.path, "konto": konto, "powod": powod})
            return
        rzeczywista = os.path.realpath(katalog.path)
        if rzeczywista in widziane:
            return
        widziane.add(rzeczywista)
        dane = _wczytaj_json(os.path.join(katalog.path, "sesja.json"))
        identyfikator = dane.get("session_id") if isinstance(dane.get("session_id"), str) and WZOR_UUID.fullmatch(dane["session_id"]) else None
        wynik.append(Sesja(identyfikator or f"{konto}/{katalog.name}", konto, identyfikator, katalog.path, dane,
                           rodzic_sesji=os.path.dirname(rzeczywista)))

    for konto in _wpisy(str(u.sesje), MAKS_SESJI):
        if not konto.is_dir(follow_symlinks=False) or not WZOR_KONTA.fullmatch(konto.name):
            continue
        for katalog in _wpisy(konto.path, MAKS_SESJI):
            if katalog.is_dir(follow_symlinks=False):
                dodaj(katalog, konto.name)
    for dom, konto in sorted(domy.items()):
        for projekt in _wpisy(os.path.join(dom, KATALOG_SESJI_KONTA), MAKS_SESJI):
            if not projekt.is_dir(follow_symlinks=False) or not WZOR_KATALOGU_SESJI.fullmatch(projekt.name):
                continue
            for wpis in _wpisy(projekt.path, MAKS_SESJI):
                if not wpis.is_dir(follow_symlinks=False):
                    continue
                if WZOR_NAZWY_SESJI.fullmatch(wpis.name):
                    dodaj(wpis, konto)
                elif WZOR_KATALOGU_SESJI.fullmatch(wpis.name):
                    for katalog in _wpisy(wpis.path, MAKS_SESJI):
                        if katalog.is_dir(follow_symlinks=False) and WZOR_NAZWY_SESJI.fullmatch(katalog.name):
                            dodaj(katalog, konto)
    return wynik, odrzucone


def _transkrypty(korzen: Korzen) -> Iterator[tuple[str, str]]:
    """Pary (identyfikator, ścieżka) transkryptów sesji z `projects/*/<identyfikator>.jsonl`; transkrypty podagentów leżą głębiej."""
    for projekt in _wpisy(os.path.join(korzen.katalog, "projects"), MAKS_PROJEKTOW_W_KORZENIU):
        if not projekt.is_dir(follow_symlinks=False):
            continue
        for plik in _wpisy(projekt.path, MAKS_PLIKOW_W_PROJEKCIE):
            identyfikator = plik.name.removesuffix(".jsonl")
            if plik.name.endswith(".jsonl") and WZOR_UUID.fullmatch(identyfikator) and plik.is_file(follow_symlinks=False):
                yield identyfikator, plik.path


def zbierz_sesje(k: Kontekst, tabela: list[Proces] | None = None) -> tuple[list[Sesja], list[Korzen]]:
    """Sesje zapisane: katalog sesji i transkrypty o tym samym identyfikatorze to jedna sesja."""
    sesje_, korzenie, _ = _zbierz(k, domy_kont(_konta_systemu()), tabela)
    return sesje_, korzenie


def _zbierz(k: Kontekst, domy: dict[str, str], tabela: list[Proces] | None) -> tuple[list[Sesja], list[Korzen], list[dict[str, str]]]:
    katalogi, odrzucone = _katalogi_sesji(k.ustawienia, domy)
    po_kluczu: dict[str, Sesja] = {}
    for s in katalogi:
        po_kluczu.setdefault(s.klucz, s)
    korzenie = korzenie_konfiguracji(k, tabela)
    for korzen in korzenie:
        for identyfikator, sciezka in _transkrypty(korzen):
            sesja = po_kluczu.get(identyfikator)
            if sesja is None:
                if len(po_kluczu) >= MAKS_SESJI:
                    continue
                sesja = po_kluczu[identyfikator] = Sesja(identyfikator, korzen.konto, identyfikator)
            sesja.korzen = sesja.korzen or korzen
            if korzen not in sesja.korzenie:
                sesja.korzenie.append(korzen)
            sesja.transkrypty.append(sciezka)
            obok = sciezka.removesuffix(".jsonl")
            if przebieg.katalog_bez_dowiazania(obok):
                sesja.katalogi_transkryptow.append(obok)
    return list(po_kluczu.values()), korzenie, odrzucone


def klucz_sesji(wartosc: Any) -> str:
    """Klucz sesji z żądania: identyfikator sesji albo `konto/katalog` katalogu sesji bez identyfikatora."""
    if isinstance(wartosc, str) and WZOR_UUID.fullmatch(wartosc):
        return wartosc
    if isinstance(wartosc, str) and wartosc.count("/") == 1:
        konto, katalog = wartosc.split("/")
        if WZOR_KONTA.fullmatch(konto) and WZOR_NAZWY_SESJI.fullmatch(katalog):
            return wartosc
    raise BladAkcji("zle-zadanie", "Sesję trzeba wskazać identyfikatorem albo katalogiem sesji (konto/katalog).")


def znajdz(k: Kontekst, klucz: str) -> Sesja:
    sesja = next((s for s in zbierz_sesje(k)[0] if s.klucz == klucz), None)
    if sesja is None:
        raise BladAkcji("cel-zmienil-sie", "Tej sesji nie ma już na serwerze. Odśwież listę sesji.")
    return sesja


# --- odczyty -------------------------------------------------------------------------------------------------------


def odczytaj_liste(k: Kontekst, parametry: dict[str, Any] | None) -> dict[str, Any]:
    if parametry:
        raise BladAkcji("zle-zadanie", "Lista sesji nie przyjmuje parametrów.")
    lista, korzenie = zbierz_sesje(k)
    opisy = sorted((przebieg.opisz(s) for s in lista), key=lambda o: o["ostatnia_aktywnosc"] or "", reverse=True)
    konta: dict[str, dict[str, Any]] = {}
    for o in opisy:
        wpis = konta.setdefault(o["konto"], {"konto": o["konto"], "sesje": 0, "rozmiar_b": 0, "ostatnia_aktywnosc": None})
        wpis["sesje"] += 1
        wpis["rozmiar_b"] += o["rozmiar_b"]
        wpis["ostatnia_aktywnosc"] = max(filter(None, (wpis["ostatnia_aktywnosc"], o["ostatnia_aktywnosc"])), default=None)
    return {
        "serwer": k.ustawienia.serwer,
        "zebrano": iso(time.time()),
        "sesje": opisy,
        "konta": sorted(konta.values(), key=lambda w: w["konto"]),
        "korzenie": [{"katalog": r.katalog, "konto": r.konto, "rodzaj": r.rodzaj} for r in korzenie],
        "przyciete": len(lista) >= MAKS_SESJI,
    }


def odczytaj_opis(k: Kontekst, parametry: dict[str, Any] | None) -> dict[str, Any]:
    """README.md katalogu sesji bez komentarzy i podpowiedzi szablonu, z zasłoniętymi sekretami (treść czyta `sesje_code_cli_przebieg`)."""
    sesja = znajdz(k, klucz_sesji((parametry or {}).get("sesja")))
    return {"klucz": sesja.klucz, **przebieg.opis_z_readme(sesja)}


def odczytaj_przebieg(k: Kontekst, parametry: dict[str, Any] | None) -> dict[str, Any]:
    """Strona przebiegu rozmowy wskazanej sesji: od pozycji `od` dalej albo wstecz (bez `od` wstecz: najnowsze wpisy); strony czyta
    i maskuje `sesje_code_cli_przebieg`."""
    p = parametry or {}
    sesja = znajdz(k, klucz_sesji(p.get("sesja")))
    od, kierunek = p.get("od"), p.get("kierunek", "dalej")
    if kierunek not in ("dalej", "wstecz"):
        raise BladAkcji("zle-zadanie", "Kierunek musi być „dalej” albo „wstecz”.")
    if od is not None and (isinstance(od, bool) or not isinstance(od, int) or od < 0):
        raise BladAkcji("zle-zadanie", "Pozycja w przebiegu musi być liczbą nieujemną.")
    sciezka = przebieg.transkrypt_do_czytania(sesja, p.get("transkrypt", 0))
    return {"klucz": sesja.klucz, "transkrypty": len(sesja.transkrypty) or 1, **przebieg.strona_przebiegu(sciezka, od, kierunek)}


# --- akcje: usunięcie sesji do kosza i zakończenie procesu sesji ----------------------------------------------------------


def waliduj_cel(akcja: str, cel: Any) -> dict[str, Any]:
    if akcja == USUN:
        if not isinstance(cel, dict) or set(cel) != {"sesja"}:
            raise BladAkcji("zle-zadanie", "Sesję trzeba wskazać kluczem (sesja).")
        return {"sesja": klucz_sesji(cel["sesja"])}
    if not isinstance(cel, dict) or set(cel) != {"pid", "start"}:
        raise BladAkcji("zle-zadanie", "Proces sesji trzeba wskazać numerem (pid) i czasem startu (start).")
    pid, start = cel["pid"], cel["start"]
    if isinstance(pid, bool) or not isinstance(pid, int) or not 1 <= pid <= 4194304:
        raise BladAkcji("zle-zadanie", "Numer procesu jest niepoprawny.")
    if not isinstance(start, str) or not (start.isascii() and start.isdigit()) or len(start) > 20:
        raise BladAkcji("zle-zadanie", "Czas startu procesu jest niepoprawny.")
    return {"pid": pid, "start": start}


def zasady_kosza(ustawienia: Ustawienia) -> eksplorator.ZasadyKosza:
    """Reguły nakładki rm razem z tożsamościami koszy: bez nich usuwanie z katalogu, który mogą zmieniać inne konta, nie sprawdzi,
    czy wpis naprawdę trafił do kosza."""
    return kosz_wpisy.zasady_serwera(ustawienia.rm_kosz, ustawienia.kosz)


def _w_korzeniach(sciezka: str, sesja: Sesja, ustawienia: Ustawienia, rodzic: str | None = None) -> bool:
    """Katalog sesji leży bezpośrednio w katalogu, w którym go odnaleziono (dawny katalog sesji konta albo katalog projektu w `sessions`
    domu konta), a transkrypt i jego katalog — w katalogu projektu w `projects` jednego z katalogów konfiguracji, w których znaleziono
    sesję (sprawdzane po ścieżce rzeczywistej katalogu nadrzędnego; przy usuwaniu to ścieżka otwartego katalogu `rodzic`, żeby
    sprawdzenie dotyczyło tego samego katalogu, na którym idzie operacja; podmiana członu na dowiązanie po planie zmienia tę ścieżkę)."""
    rodzic = rodzic or os.path.realpath(os.path.dirname(sciezka))
    if sciezka == sesja.katalog_sesji:
        return sesja.rodzic_sesji is not None and rodzic == sesja.rodzic_sesji
    return any(os.path.dirname(rodzic) == os.path.join(r.katalog, "projects") for r in sesja.korzenie)


def powod_odmowy_sciezki(sciezka: str, sesja: Sesja, domy: dict[str, str]) -> str | None:
    """Ostatnia zapora przed koszem niezależna od tego, skąd wzięła się sesja: katalog sesji musi mieć nazwę katalogu sesji, a żadna ścieżka
    nie może być domem konta, katalogiem grupy tożsamości ani wpisem leżącym bezpośrednio w domu konta."""
    if sciezka == sesja.katalog_sesji:
        return powod_odrzucenia_katalogu(sciezka, domy)
    return powod_ochrony(sciezka, domy)


def _zywe_sesje(k: Kontekst, tabela: list[Proces] | None = None) -> dict[Any, dict[str, Any]]:
    tabela = procesy.odczytaj_tabele(k, z_pamiecia=False) if tabela is None else tabela
    return porzadek.Sesje(k, porzadek.Drzewo.z_tabeli(tabela)).zywe


def powod_aktywnosci(k: Kontekst, sesja: Sesja, zywe: dict[Any, dict[str, Any]] | None = None) -> str | None:
    """Dlaczego sesji nie wolno teraz usunąć: działa jej proces Claude albo przed chwilą coś zapisała."""
    zywe = _zywe_sesje(k) if zywe is None else zywe
    for opis in zywe.values():
        if (sesja.identyfikator and opis["id"] == sesja.identyfikator) or (sesja.katalog_sesji and opis["katalog"] == sesja.katalog_sesji):
            return f"Sesja działa (proces Claude PID {opis['pid']}). Najpierw ją zakończ, a potem usuń."
    czasy = przebieg.czasy_plikow(sesja)
    if czasy and k.teraz_unix() - max(czasy) < CISZA_PRZED_USUNIECIEM_S:
        return "Sesja zapisała coś na dysku przed chwilą, więc może jeszcze pracować. Spróbuj ponownie za kilka minut."
    return None


def _sprawdz_sciezki(sesja: Sesja, ustawienia: Ustawienia, domy: dict[str, str], kosz: eksplorator.ZasadyKosza) -> list[str]:
    sciezki = sesja.sciezki
    if not sciezki:
        raise BladAkcji("cel-zmienil-sie", "Ta sesja nie ma już plików na dysku. Odśwież listę sesji.")
    ma_kosz = kosz.program is not None and os.access(kosz.program, os.X_OK)
    for sciezka in sciezki:
        powod = powod_odmowy_sciezki(sciezka, sesja, domy)
        if powod:
            raise BladAkcji("cel-niedozwolony", f"{powod} Ta strona go nie usunie.")
        if not _w_korzeniach(sciezka, sesja, ustawienia):
            raise BladAkcji("cel-niedozwolony", f"{sciezka} leży poza katalogami sesji i konfiguracji Claude, więc ta strona go nie usunie.")
        if not (ma_kosz and kosz.do_kosza(sciezka)):
            raise BladAkcji("cel-niedozwolony", f"{sciezka} nie trafiłby do kosza na serwerze {ustawienia.serwer}, a ta strona usuwa sesje tylko do kosza.")
    return sciezki


def _plan_usuniecia(k: Kontekst, ustawienia: Ustawienia, klucz: str) -> tuple[Sesja, dict[str, Any], list[str]]:
    sesja = znajdz(k, klucz)
    powod = powod_aktywnosci(k, sesja)
    if powod:
        raise BladAkcji("cel-niedozwolony", powod)
    sciezki = _sprawdz_sciezki(sesja, ustawienia, domy_kont(_konta_systemu()), zasady_kosza(ustawienia))
    return sesja, przebieg.opisz(sesja), sciezki


def proba_usuniecia(k: Kontekst) -> dict[str, Any]:
    """Tryb próbny akcji `usun-sesje-claude` dla wszystkich sesji naraz: które sesje strona pozwoliłaby usunąć i jakie ścieżki trafiłyby
    do kosza, których teraz nie (z powodem), oraz katalogi odrzucone jako niebędące sesją. Niczego nie usuwa ani nie zmienia."""
    u = k.ustawienia
    tabela = procesy.odczytaj_tabele(k, z_pamiecia=False)
    domy = domy_kont(_konta_systemu())
    lista, korzenie, odrzucone = _zbierz(k, domy, tabela)
    zywe = _zywe_sesje(k, tabela)
    kosz = zasady_kosza(u)
    do_usuniecia, zablokowane = [], []
    for sesja in sorted(lista, key=lambda s: (s.konto, s.klucz)):
        wpis = {"klucz": sesja.klucz, "konto": sesja.konto, "katalog_sesji": sesja.katalog_sesji, "sciezki": sesja.sciezki}
        try:
            powod = powod_aktywnosci(k, sesja, zywe)
            if powod:
                raise BladAkcji("cel-niedozwolony", powod)
            _sprawdz_sciezki(sesja, u, domy, kosz)
        except BladAkcji as blad:
            zablokowane.append({**wpis, "powod": blad.komunikat})
            continue
        do_usuniecia.append(wpis)
    return {
        "serwer": u.serwer, "zebrano": iso(time.time()), "katalog_sesji_ustawien": str(u.sesje),
        "chronione": [{"sciezka": d, "konto": n} for d, n in sorted(domy.items())],
        "korzenie": [{"katalog": r.katalog, "konto": r.konto, "rodzaj": r.rodzaj} for r in korzenie],
        "do_usuniecia": do_usuniecia, "zablokowane": zablokowane, "odrzucone": odrzucone,
    }


def _proces_sesji(k: Kontekst, pid: int, start: str) -> tuple[Proces, procesy.Ocena, dict[int, Proces]]:
    procesy.sprawdz_tozsamosc(k, pid, start)
    tabela = procesy.odczytaj_tabele(k, z_pamiecia=False)
    po_pid = {p.pid: p for p in tabela}
    proces = po_pid.get(pid)
    if proces is None or proces.start != start:
        procesy.sprawdz_tozsamosc(k, pid, start)
        raise BladAkcji("proces-zakonczony", f"Proces {pid} już nie istnieje: zakończył się sam, więc nie trzeba go kończyć. Lista procesów odświeży się teraz.")
    if not proces.claude or proces.stan == "Z":
        raise BladAkcji("cel-niedozwolony", "To nie jest działający proces sesji Claude.")
    procesy.klasyfikuj_podstawowo(k, tabela, po_pid)
    procesy.zastosuj_ostatnie_powody(k, tabela)
    k.tabela_procesow = tabela
    ocena = procesy.ocen_zakonczenie(k, proces, po_pid)
    if not ocena.dozwolone:
        raise BladAkcji("cel-niedozwolony", ocena.niemozliwe or "Tego procesu nie da się zakończyć.")
    return proces, ocena, po_pid


def _przygotuj_zakonczenie(k: Kontekst, ustawienia: Ustawienia, cel: dict[str, Any]) -> OpisAkcji:
    proces, ocena, po_pid = _proces_sesji(k, cel["pid"], cel["start"])
    w_uzyciu = bool(k.czy_sesja_aktywna(proces))
    kategoria, miejsce = sesje.kategoria_procesu(k, proces, po_pid)
    nazwa = procesy.zmienne_procesu(k, proces).get("CLAUDE_CODE_SESSION_NAME")
    opis_sesji = f"sesję Claude „{nazwa}”" if nazwa else f"sesję Claude (PID {proces.pid})"
    ostrzezenia = []
    if ocena.krytycznosc not in (None, "sesja-aktywna"):
        ostrzezenia.append(krytyczne.ostrzezenie(ocena.skutek or ""))
    if w_uzyciu:
        ostrzezenia.append(
            "Sesja jest w użyciu: w ostatnich minutach trwała w niej praca. Zakończenie przerwie bieżącą odpowiedź i polecenia, które sesja "
            "właśnie wykonuje; zmiany w plikach mogą zostać w połowie."
        )
    if projekt_z_katalogu(proces.cwd) == "diagnostyka":
        ostrzezenia.append("Sesja pracuje w projekcie programu diagnostycznego — to może być sesja koordynatora prac nad tą stroną.")
    if kategoria == "asystent":
        ostrzezenia.append("To asystent tej strony: jego bieżąca odpowiedź zostanie przerwana.")
    if kategoria == "podagent":
        ostrzezenia.append("To podagent innej sesji: sesja główna dostanie błąd zamiast jego wyniku.")
    ostrzezenia += [
        "Proces sesji dostanie prośbę o zakończenie, a jeśli nie zareaguje w ciągu 10 sekund, zostanie zakończony siłą.",
        "Rozmowa zostaje zapisana na dysku: można ją wznowić albo przejąć z innego konta. Programy uruchomione przez sesję, które zostaną, "
        "pokażą się w porządku procesów jako pozostałości.",
    ]
    rodzaj = ETYKIETY_KATEGORII[kategoria] + (f" ({miejsce})" if miejsce else "")
    szczegoly = [
        ("Proces", f"{proces.nazwa} (PID {proces.pid})"), ("Konto", proces.uzytkownik), ("Rodzaj", rodzaj),
        ("Katalog roboczy", proces.cwd or "nieznany"), ("Działa od", czas_trwania(k.teraz_unix() - proces.start_s)),
        ("Stan", "w użyciu" if w_uzyciu else "bezczynna"),
    ]
    return OpisAkcji(
        f"Zakończyć {opis_sesji} na serwerze {ustawienia.serwer}?", ostrzezenia,
        "wysokie" if w_uzyciu else "srednie",
        "przerywa pracę, która właśnie trwa w sesji." if w_uzyciu else "sesja czeka na użytkownika; zakończenie przerwie tylko jej oczekiwanie.",
        "czesciowo", "Proces się zakończy, ale rozmowa zostaje na dysku: można ją wznowić poleceniem claude --resume.", szczegoly,
        ocena.skutek if ocena.krytycznosc not in (None, "sesja-aktywna") else None,
    )


def _zakoncz(k: Kontekst, cel: dict[str, Any]) -> dict[str, Any]:
    proces, _, _ = _proces_sesji(k, cel["pid"], cel["start"])
    wynik = zakonczenie_grup.zakoncz_zestaw(k, [proces])
    nazwa = f"{proces.nazwa} (PID {proces.pid})"
    if wynik.odmowa:
        raise BladAkcji("blad-wykonania", f"System nie pozwolił zakończyć procesu sesji {nazwa}.")
    if wynik.nadal_dzialaja:
        raise BladAkcji("blad-wykonania", f"Proces sesji {nazwa} nie odpowiada nawet na zakończenie siłą (czeka na dysk lub urządzenie).")
    if wynik.silowo:
        komunikat = f"Sesja {nazwa} nie reagowała na prośbę, więc została zakończona siłą."
    elif wynik.po_prosbie:
        komunikat = f"Sesja {nazwa} została zakończona. Rozmowa zostaje zapisana na dysku."
    else:
        komunikat = f"Proces sesji {nazwa} zdążył zakończyć się sam."
    return {"komunikat": komunikat, "szczegoly": {"pid": proces.pid, "silowo": bool(wynik.silowo)}}


def przygotuj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    if akcja == ZAKONCZ:
        return _przygotuj_zakonczenie(k, ustawienia, cel)
    _, opis, sciezki = _plan_usuniecia(k, ustawienia, cel["sesja"])
    tytul = opis["tytul"] or "bez nazwy"
    szczegoly = [("Sesja", tytul), ("Konto", opis["konto"]), ("Identyfikator", opis["identyfikator"] or opis["klucz"]),
                 ("Ostatnia aktywność", opis["ostatnia_aktywnosc"] or "nieznana"), ("Rozmiar", bajty_tekst(opis["rozmiar_b"])), *przebieg.wiersze_sciezek(opis)]
    return OpisAkcji(
        f"Usunąć sesję „{tytul}” konta {opis['konto']} do kosza na serwerze {ustawienia.serwer}?",
        [
            f"Do kosza trafi {liczba_z_nazwa(len(sciezki), 'wpis', 'wpisy', 'wpisów')}: katalog sesji (opis, notatki robocze) i transkrypt "
            "rozmowy w katalogu konfiguracji Claude.",
            "Po usunięciu sesji nie da się wznowić ani przejąć, dopóki nie wróci z kosza.",
            "Kosz opróżnia się sam: wpisy starsze niż doba znikają przy najbliższym czyszczeniu.",
        ],
        "niskie", "sesja nie działa, a wszystko trafia do kosza, z którego można to przywrócić.",
        "tak", "Wpisy można przywrócić w eksploratorze plików (Kosz) przed najbliższym czyszczeniem kosza.", szczegoly,
    )


def _usun_do_kosza(sciezka: str, sesja: Sesja, ustawienia: Ustawienia, kosz: eksplorator.ZasadyKosza, domy: dict[str, str]) -> None:
    """Katalog nadrzędny jest otwierany raz: sprawdzenie, że leży w katalogach sesji i konfiguracji Claude, i przeniesienie wpisu do kosza
    dotyczą tego samego katalogu, więc zamiana jego członu na dowiązanie po planie nie skieruje usunięcia do cudzego katalogu."""
    with contextlib.ExitStack() as stos:
        try:
            rodzic = eksplorator.otworz_katalog(stos, os.path.dirname(sciezka))
        except eksplorator.BladPliku as blad:
            if blad.kod in ("nie-ma", "nie-katalog"):
                raise BladAkcji("cel-zmienil-sie", f"{sciezka} już nie istnieje. Odśwież listę sesji.") from blad
            raise
        if not _w_korzeniach(sciezka, sesja, ustawienia, rodzic.rzeczywista):
            raise BladAkcji("cel-zmienil-sie", f"{sciezka} leży teraz poza katalogami sesji i konfiguracji Claude, więc ta strona go nie usunie.")
        if powod := powod_ochrony(os.path.join(rodzic.rzeczywista, os.path.basename(sciezka)), domy):
            raise BladAkcji("cel-niedozwolony", f"{powod} Ta strona go nie usunie.")
        eksplorator.usun_wpis(rodzic, os.path.basename(sciezka), kosz, sciezka=sciezka)


def wykonaj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    if akcja == ZAKONCZ:
        return _zakoncz(k, cel)
    sesja, opis, sciezki = _plan_usuniecia(k, ustawienia, cel["sesja"])
    kosz = zasady_kosza(ustawienia)
    domy = domy_kont(_konta_systemu())
    usuniete = []
    for sciezka in sciezki:
        try:
            _usun_do_kosza(sciezka, sesja, ustawienia, kosz, domy)
        except eksplorator.BladPliku as blad:
            juz = f" Do kosza trafiły już: {', '.join(usuniete)}." if usuniete else ""
            raise BladAkcji("blad-wykonania", f"Nie udało się przenieść {sciezka} do kosza: {blad.komunikat}{juz}") from blad
        except BladZrodla as blad:
            raise BladAkcji("blad-wykonania", str(blad)) from blad
        usuniete.append(sciezka)
    return {
        "komunikat": f"Sesja „{opis['tytul'] or 'bez nazwy'}” trafiła do kosza ({bajty_tekst(opis['rozmiar_b'])}). Można ją przywrócić z kosza przed jego najbliższym czyszczeniem.",
        "szczegoly": {"sciezki": usuniete, "rozmiar_b": opis["rozmiar_b"]},
    }
