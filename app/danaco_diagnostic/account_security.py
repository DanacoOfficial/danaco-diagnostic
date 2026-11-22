# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Usunięcie konta użytkownika (katalog domowy trafia do kosza) i ustawienie jego hasła.

Usuwanie: konto znika z /etc/passwd i /etc/group (`userdel` bez `-r`), a katalog domowy przenosi nakładka rm serwera do kosza, więc plików
konta nie kasuje się nigdy. Konta właściciela i usług Danaco, konta systemowe (identyfikator poniżej 1000) oraz konto,
na którym działa usługa diagnostyki nie są chronione: okno potwierdzenia opisuje skutek (decyzja właściciela z 11.10.2026). Hasło przychodzi poza `cel` akcji (jako sekret żądania), więc nie trafia do dziennika ani do odpowiedzi;
do systemu idzie plikiem o prawach 0600 w katalogu stanu usługi (`chpasswd` czyta go z wejścia), nigdy argumentem polecenia.
"""

import contextlib
import os
import stat
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import explorer as eksplorator, server_accounts as konta_serwera, trash_entries as kosz_wpisy, critical as krytyczne, outside_sandbox as poza_sandbox
from .context import Kontekst
from .action_description import OpisAkcji
from .settings import Ustawienia
from .authentication import BladAkcji

USUN = "usun-konto"
USTAW_HASLO = "ustaw-haslo-konta"
AKCJE = (USUN, USTAW_HASLO)
KATALOGI_NIEDOTYKALNE = frozenset({"/", "/root", "/home", "/usr", "/var", "/etc", "/bin", "/sbin", "/lib", "/opt", "/srv", "/nonexistent", "/dev", "/proc", "/run"})
MIN_DLUGOSC_HASLA = 12
MAKS_DLUGOSC_HASLA = 128
LIMIT_POLECENIA_S = 30.0
_BLOKADA_ZMIAN = threading.Lock()


@dataclass(frozen=True)
class KatalogDomowy:
    """Katalog domowy do kosza: `rodzic` otwarty bez dowiązań, `nazwa` i `st` (`lstat` z deskryptora) sprawdzonego wpisu."""

    dom: str
    rodzic: eksplorator.Katalog
    nazwa: str
    st: os.stat_result


def zasady_kosza(ustawienia: Ustawienia) -> eksplorator.ZasadyKosza:
    return kosz_wpisy.zasady_serwera(ustawienia.rm_kosz, ustawienia.kosz)


def _znajdz_konto(k: Kontekst, nazwa: str) -> konta_serwera.KontoSerwera:
    for konto in konta_serwera.wszystkie_konta(k):
        if konto.nazwa == nazwa:
            return konto
    raise BladAkcji("cel-zmienil-sie", f"Konta {nazwa} nie ma już na tym serwerze. Odśwież stronę.")


def waliduj_cel(akcja: str, cel: Any) -> dict[str, Any]:
    if not isinstance(cel, dict) or set(cel) != {"konto"}:
        raise BladAkcji("zle-zadanie", "Konto trzeba wskazać nazwą (konto).")
    return {"konto": konta_serwera._nazwa_konta(cel["konto"])}


def waliduj_sekret(cel: dict[str, Any], sekret: Any) -> str:
    """Nowe hasło z żądania: długość, znaki drukowalne i brak nazwy konta; komunikaty nie powtarzają hasła."""
    if not isinstance(sekret, str):
        raise BladAkcji("zle-zadanie", "Brakuje nowego hasła.")
    if not MIN_DLUGOSC_HASLA <= len(sekret) <= MAKS_DLUGOSC_HASLA:
        raise BladAkcji("zle-zadanie", f"Hasło musi mieć od {MIN_DLUGOSC_HASLA} do {MAKS_DLUGOSC_HASLA} znaków.")
    if not sekret.isprintable() or sekret != sekret.strip():
        raise BladAkcji("zle-zadanie", "Hasło nie może zawierać znaków sterujących ani spacji na początku i na końcu.")
    if cel["konto"].lower() in sekret.lower():
        raise BladAkcji("zle-zadanie", "Hasło nie może zawierać nazwy konta.")
    return sekret


def _procesy_konta(k: Kontekst, uid: int) -> int:
    liczba = 0
    try:
        wpisy = [p for p in k.proc.iterdir() if p.name.isdigit()]
    except OSError:
        return 0
    for wpis in wpisy:
        try:
            for wiersz in (wpis / "status").read_text(encoding="utf-8", errors="replace").splitlines():
                if wiersz.startswith("Uid:"):
                    liczba += 1 if wiersz.split()[1:2] == [str(uid)] else 0
                    break
        except OSError:
            continue
    return liczba


def _wlasciciel(rodzic: eksplorator.Katalog, nazwa: str) -> int:
    return os.stat(nazwa, dir_fd=rodzic.fd, follow_symlinks=False).st_uid


def _w_katalogu(sciezka: str, katalog: str) -> bool:
    sciezka, katalog = os.path.normpath(sciezka or "/"), os.path.normpath(katalog)
    return sciezka == katalog or sciezka.startswith(katalog.rstrip("/") + "/")


def _katalog_do_kosza(k: Kontekst, ustawienia: Ustawienia, konto: konta_serwera.KontoSerwera, stos: contextlib.ExitStack) -> KatalogDomowy | None:
    """Katalog domowy konta, który trafi do kosza; None, gdy konto go nie ma. Odmowa, gdy katalog nie jest bezpiecznie przenoszalny.
    Katalog nadrzędny jest otwierany bez dowiązań (zamykany ze `stos`), a wszystkie sprawdzenia i późniejsze przeniesienie idą na nim."""
    dom = konto.dom
    if not dom.startswith("/") or dom.rstrip("/") in KATALOGI_NIEDOTYKALNE or dom.count("/") < 2:
        return None
    sciezka = str(k.korzen / dom.lstrip("/"))
    nazwa = os.path.basename(sciezka)
    try:
        rodzic = eksplorator.otworz_katalog(stos, os.path.dirname(sciezka), rozwin_dowiazania=False)
        st = os.stat(nazwa, dir_fd=rodzic.fd, follow_symlinks=False)
    except eksplorator.BladPliku as blad:
        if blad.kod in ("nie-ma", "nie-katalog"):
            return None
        if blad.kod == "dowiazanie":
            raise BladAkcji("cel-niedozwolony", f"Droga do katalogu domowego {dom} prowadzi przez dowiązanie symboliczne, więc ta strona go nie przeniesie do kosza.") from blad
        raise BladAkcji("blad-wykonania", blad.komunikat) from blad
    except FileNotFoundError:
        return None
    if not stat.S_ISDIR(st.st_mode):
        raise BladAkcji("cel-niedozwolony", f"Katalog domowy {dom} nie jest zwykłym katalogiem (jest dowiązaniem albo plikiem), więc ta strona go nie przeniesie do kosza.")
    if _wlasciciel(rodzic, nazwa) != konto.uid_liczba:
        raise BladAkcji("cel-niedozwolony", f"Katalog domowy {dom} należy do innego konta, więc ta strona go nie przeniesie do kosza.")
    zagniezdzone = [c.nazwa for c in konta_serwera.wszystkie_konta(k) if c.nazwa != konto.nazwa and _w_katalogu(c.dom, dom)]
    if zagniezdzone:
        raise BladAkcji("cel-niedozwolony", f"Katalog domowy {dom} jest też katalogiem domowym konta {zagniezdzone[0]} albo go zawiera, więc ta strona go nie przeniesie do kosza.")
    kosz = zasady_kosza(ustawienia)
    if not (kosz.program is not None and os.access(kosz.program, os.X_OK) and kosz.do_kosza(rodzic.opis(nazwa))):
        raise BladAkcji("cel-niedozwolony", f"Katalog domowy {dom} nie trafiłby do kosza na serwerze {ustawienia.serwer}, a ta strona nie usuwa kont bez kosza.")
    return KatalogDomowy(dom, rodzic, nazwa, st)


def _sprawdz_usuniecie(k: Kontekst, ustawienia: Ustawienia, nazwa: str, stos: contextlib.ExitStack) -> tuple[konta_serwera.KontoSerwera, KatalogDomowy | None]:
    konto = _znajdz_konto(k, nazwa)
    procesy = _procesy_konta(k, konto.uid_liczba)
    if procesy:
        raise BladAkcji("cel-niedozwolony", f"Konto {nazwa} ma uruchomione procesy ({procesy}). Zakończ je, zanim usuniesz konto.")
    return konto, _katalog_do_kosza(k, ustawienia, konto, stos)


def _sprawdz_haslo(k: Kontekst, ustawienia: Ustawienia, nazwa: str) -> konta_serwera.KontoSerwera:
    """Konto, któremu ustawia się hasło. Konto krytyczne albo systemowe nie jest odrzucane: skutek opisuje okno potwierdzenia."""
    return _znajdz_konto(k, nazwa)


def przygotuj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    nazwa, serwer = cel["konto"], ustawienia.serwer
    if akcja == USTAW_HASLO:
        konto = _sprawdz_haslo(k, ustawienia, nazwa)
        skutek = konta_serwera.skutek_krytycznego_konta(ustawienia, nazwa, konto.uid_liczba)
        if skutek is None and not konta_serwera.konto_uzytkownika(konto.uid_liczba):
            skutek = "To konto systemowe (identyfikator poniżej 1000 albo od 65534, np. nobody): programy systemu mogą go potrzebować do pracy bez hasła."
        return OpisAkcji(
            f"Ustawić nowe hasło konta {nazwa} na serwerze {serwer}?",
            [*([krytyczne.ostrzezenie(skutek)] if skutek else []),
             "Dotychczasowe hasło konta przestanie działać. Trwające sesje nie są kończone, a klucze SSH konta zostają bez zmian.",
             "Hasło trafia do systemu jednorazowo i nie jest zapisywane w dzienniku ani nigdzie wyświetlane."],
            "wysokie", "każdy, kto zna nowe hasło, może zalogować się na to konto.", "nie", "Hasła nie da się odczytać ani przywrócić. Kolejne hasło ustawia się tym samym przyciskiem.",
            [("Konto", nazwa), ("Powłoka", konto.powloka or "brak")],
            skutek,
        )
    with contextlib.ExitStack() as stos:
        konto, katalog_domowy = _sprawdz_usuniecie(k, ustawienia, nazwa, stos)
    dom = katalog_domowy.dom if katalog_domowy else None
    skutek = konta_serwera.skutek_usuniecia_konta(ustawienia, konto)
    ostrzezenia = [
        *([krytyczne.ostrzezenie(skutek)] if skutek else []),
        "Konto zniknie z systemu: nie zaloguje się już ani hasłem, ani kluczem SSH.",
        f"Katalog domowy {dom} trafi do kosza i będzie można go przywrócić przed najbliższym czyszczeniem kosza (raz na dobę)." if dom
        else "Konto nie ma katalogu domowego, więc do kosza nic nie trafi.",
    ]
    return OpisAkcji(
        f"Usunąć konto {nazwa} z serwera {serwer}?", ostrzezenia,
        "wysokie", skutek or "konto i jego uprawnienia przestaną istnieć, a pliki konta zostają tylko w koszu.", "czesciowo",
        "Katalog domowy można przywrócić z kosza w eksploratorze plików, ale samo konto trzeba założyć od nowa.",
        [("Konto", nazwa), ("Numer konta (UID)", str(konto.uid_liczba)), ("Katalog domowy", dom or "brak")],
        skutek,
    )


def _ukryj(tekst: str, sekret: str | None) -> str:
    return tekst.replace(sekret, "***") if sekret else tekst


def _ustaw_haslo(k: Kontekst, ustawienia: Ustawienia, nazwa: str) -> dict[str, Any]:
    sekret = k.sekret_zadania
    if sekret is None:
        raise BladAkcji("zle-zadanie", "Brakuje nowego hasła.")
    _sprawdz_haslo(k, ustawienia, nazwa)
    przed = konta_serwera._shadow(k).get(nazwa, [None, None])[1]
    katalog = Path(ustawienia.katalog_stanu)
    katalog.mkdir(mode=0o700, parents=True, exist_ok=True)
    deskryptor, sciezka = tempfile.mkstemp(dir=katalog, prefix=".haslo-")
    try:
        with os.fdopen(deskryptor, "w", encoding="utf-8") as plik:
            plik.write(f"{nazwa}:{sekret}\n")
        kod, tekst = poza_sandbox.uruchom(k, ["sh", "-c", 'exec chpasswd < "$1"', "sh", sciezka], LIMIT_POLECENIA_S)
    finally:
        try:
            with open(sciezka, "r+b") as plik:
                plik.write(b"\0" * (len(nazwa) + len(sekret.encode("utf-8")) + 2))
        except OSError:
            pass
        Path(sciezka).unlink(missing_ok=True)
    if kod != 0:
        raise BladAkcji("blad-wykonania", f"Nie udało się ustawić hasła konta {nazwa}. System odpowiedział: {_ukryj(poza_sandbox.ostatni_wiersz(tekst), sekret)}")
    if konta_serwera._shadow(k).get(nazwa, [None, None])[1] == przed:
        raise BladAkcji("blad-wykonania", f"System przyjął polecenie, ale hasło konta {nazwa} się nie zmieniło.")
    return {"komunikat": f"Hasło konta {nazwa} zostało ustawione.", "szczegoly": {"konto": nazwa}}


def _usun_konto(k: Kontekst, ustawienia: Ustawienia, nazwa: str) -> dict[str, Any]:
    with contextlib.ExitStack() as stos:
        _, katalog_domowy = _sprawdz_usuniecie(k, ustawienia, nazwa, stos)
        return _usun_konto_i_dom(k, ustawienia, nazwa, katalog_domowy)


def _usun_konto_i_dom(k: Kontekst, ustawienia: Ustawienia, nazwa: str, katalog_domowy: KatalogDomowy | None) -> dict[str, Any]:
    kod, tekst = poza_sandbox.uruchom(k, ["userdel", nazwa], LIMIT_POLECENIA_S)
    if kod != 0:
        raise BladAkcji("blad-wykonania", f"Nie udało się usunąć konta {nazwa}. System odpowiedział: {poza_sandbox.ostatni_wiersz(tekst)}")
    if any(c.nazwa == nazwa for c in konta_serwera.wszystkie_konta(k)):
        raise BladAkcji("blad-wykonania", f"System przyjął polecenie, ale konto {nazwa} nadal istnieje.")
    szczegoly = {"konto": nazwa, "katalog_domowy": katalog_domowy.dom if katalog_domowy else "brak"}
    if katalog_domowy is None:
        return {"komunikat": f"Konto {nazwa} zostało usunięte. Nie miało katalogu domowego.", "szczegoly": szczegoly}
    dom = katalog_domowy.dom
    try:
        # Przeniesienie z katalogu otwartego przy sprawdzeniu i tylko wpisu sprawdzonego wtedy (po `userdel` nie ma ponownego rozwiązania ścieżki).
        if not os.path.samestat(os.stat(katalog_domowy.nazwa, dir_fd=katalog_domowy.rodzic.fd, follow_symlinks=False), katalog_domowy.st):
            raise eksplorator.BladPliku("plik-zmieniony", f"katalog {dom} zmienił się w trakcie operacji")
        eksplorator.usun_wpis(katalog_domowy.rodzic, katalog_domowy.nazwa, zasady_kosza(ustawienia))
    except FileNotFoundError as blad:
        raise BladAkcji("blad-wykonania", f"Konto {nazwa} zostało usunięte, ale jego katalogu domowego {dom} już nie ma na miejscu.") from blad
    except eksplorator.BladPliku as blad:
        raise BladAkcji("blad-wykonania", f"Konto {nazwa} zostało usunięte, ale jego katalog domowy {dom} nie trafił do kosza: {blad.komunikat}. Przenieś go ręcznie.") from blad
    return {"komunikat": f"Konto {nazwa} zostało usunięte, a jego katalog domowy {dom} trafił do kosza.", "szczegoly": szczegoly}


def wykonaj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    with _BLOKADA_ZMIAN:
        return _ustaw_haslo(k, ustawienia, cel["konto"]) if akcja == USTAW_HASLO else _usun_konto(k, ustawienia, cel["konto"])
