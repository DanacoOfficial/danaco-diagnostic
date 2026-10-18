"""Podgląd, historia, edycja i cofanie plików repozytorium konfiguracji (`/<serwer>/danaco-config`) z zatwierdzeniem w git.

Operacje `konfig-*` działają jak reszta eksploratora: `danaco-diagnostic pliki konfig-<operacja> -` jako root na serwerze, na którym
leży repozytorium (każdy serwer ma własne). Zapis i cofnięcie przechodzą ten sam potok: kontrola składni, ocena ryzyka (plik
dowiązany na żywo, plik krytyczny dla serwera, wzorce sekretów) z potwierdzeniem ścieżką, zapis pliku bez dowiązań, opcjonalne
testy katalogu, zatwierdzenie jednego pliku jako właściciel, opcjonalne wdrożenie narzędziem katalogu. Niepowodzenie testów albo
zatwierdzenia przywraca poprzednią treść pliku. Wyniki wymagające decyzji (`status`: `wymaga-potwierdzenia`, `testy-nieudane`)
wracają jako zwykła odpowiedź, a twarde odmowy jako `BladPliku`. Katalog `secrets/` i pliki ignorowane przez git są niedostępne.
Funkcje git są w module `git_repozytorium`.
"""

import contextlib
import os
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, BinaryIO

from . import eksplorator, git_repozytorium as git, kontrola_skladni, wdrozenie_konfiguracji
from .eksplorator import BladPliku, ZasadyKosza

PREFIKS_OPERACJI = "konfig-"
OPERACJE = tuple(PREFIKS_OPERACJI + nazwa for nazwa in ("stan", "pliki", "plik", "historia", "zmiana", "roznica", "sprawdz", "zapisz", "usun", "cofnij", "wdroz", "testy"))
ZAKAZANE_KATALOGI = frozenset({"secrets"})
KONTEKST_PODGLADU_ZMIANY = 3
WZORZEC_SEKRETU = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----|^[ \t]*PrivateKey[ \t]*=|^[ \t]*PresharedKey[ \t]*=|^[ \t]*requirepass[ \t]+\S|"
    r"(?:ghp|gho|ghs|github_pat)_[A-Za-z0-9_]{20,}|sk-ant-[A-Za-z0-9_-]{20,}|AKIA[0-9A-Z]{16}", re.M)


@dataclass(frozen=True)
class Konfiguracja:
    korzen: str
    autor: git.Autor
    serwer: str


def _sciezka(tekst: Any) -> str:
    return git.sciezka_repozytorium(tekst, ZAKAZANE_KATALOGI)


def _otworz(stos: contextlib.ExitStack, konfiguracja: Konfiguracja) -> git.Repozytorium:
    return git.otworz_repozytorium(stos, konfiguracja.korzen, konfiguracja.autor)


def _odmow_ignorowanego(repo: git.Repozytorium, sciezka: str) -> None:
    if git.czy_ignorowany(repo, sciezka):
        raise BladPliku("sciezka-chroniona", f"Plik {sciezka} jest wykluczony z repozytorium (wpis w .gitignore), więc nie podlega edycji ze strony.")


def _tekst(dane: bytes, sciezka: str) -> str:
    if not git.czy_tekst(dane):
        raise BladPliku("plik-binarny", f"{sciezka} nie jest plikiem tekstowym.")
    return dane.decode("utf-8")


def _rewizja_lub_robocza(repo: git.Repozytorium, tekst: Any, domyslna: str) -> str | None:
    """Pełny skrót rewizji albo None dla drzewa roboczego (`robocza`)."""
    wartosc = domyslna if tekst is None else tekst
    return None if wartosc == "robocza" else git.rozwiaz_rewizje(repo, wartosc)


def _tresc_wersji(repo: git.Repozytorium, skrot: str | None, sciezka: str) -> tuple[bytes | None, str | None]:
    """Treść pliku w rewizji albo roboczego (bajty, None gdy go nie ma) i wersja pliku roboczego."""
    if skrot is None:
        odczyt = git.odczytaj_roboczy(repo, sciezka)
        return (None, None) if odczyt is None else (odczyt.tresc, odczyt.wersja)
    return git.tresc_w_rewizji(repo, skrot, sciezka), None


# --- miejsca wdrożenia i ryzyko -------------------------------------------------------------------------------------

def miejsca_wdrozenia(repo: git.Repozytorium, sciezka: str, serwer: str) -> list[dict[str, str]]:
    """Gdzie na serwerze działa plik repozytorium według `deploy/manifest.tsv` jego katalogu: `dowiazanie` (zmiana działa od razu)
    albo `kopia` (po wdrożeniu). Wpis na katalog obejmuje pliki w nim zawarte."""
    katalog = wdrozenie_konfiguracji.katalog_pliku(sciezka)
    if katalog is None:
        return []
    try:
        manifest = git.odczytaj_roboczy(repo, f"{katalog}/deploy/manifest.tsv")
    except BladPliku:
        return []
    if manifest is None:
        return []
    wzgledna = sciezka[len(katalog) + 1:]
    nazwy = {"*", serwer, serwer.removeprefix("danaco-")}
    miejsca = []
    for wiersz in manifest.tresc.decode("utf-8", errors="replace").splitlines():
        pola = wiersz.split("\t")
        if wiersz.startswith("#") or len(pola) < 4 or pola[0] not in nazwy:
            continue
        zrodlo = pola[1].rstrip("/")
        if wzgledna == zrodlo:
            cel = pola[2]
        elif wzgledna.startswith(zrodlo + "/"):
            cel = pola[2].rstrip("/") + wzgledna[len(zrodlo):]
        else:
            continue
        miejsca.append({"plik_na_serwerze": cel, "tryb": pola[3]})
    return miejsca


def ryzyka_miejsc(miejsca: list[dict[str, str]]) -> list[dict[str, Any]]:
    ryzyka = []
    for miejsce in miejsca:
        cel = miejsce["plik_na_serwerze"]
        if miejsce["tryb"] == "dowiazanie":
            ryzyka.append({"rodzaj": "na-zywo", "wymaga_potwierdzenia": True,
                           "opis": f"Plik jest dowiązany na serwerze ({cel}), więc zmiana zacznie działać od razu po zapisie, bez wdrożenia."})
        rodzaj = eksplorator.rodzaj_pliku_krytycznego(cel)
        if rodzaj is not None:
            ryzyka.append({"rodzaj": "krytyczny", "wymaga_potwierdzenia": True, "cel": cel, "rodzaj_pliku": rodzaj,
                           "opis": f"Plik trafia na serwerze do {cel} (konfiguracja krytyczna: {rodzaj}). Przed zapisem przejdzie sprawdzenie programem narzędziowym."})
    return ryzyka


def _ryzyko_sekretu(nowa: str, stara: str) -> list[dict[str, Any]]:
    nowe = set(WZORZEC_SEKRETU.findall(nowa)) - set(WZORZEC_SEKRETU.findall(stara))
    if not nowe:
        return []
    return [{"rodzaj": "sekret", "wymaga_potwierdzenia": True,
             "opis": "Nowa treść wygląda na zawierającą klucz dostępu albo hasło. Repozytorium jest lustrem na GitHubie, a sekrety trzyma się w katalogu secrets/."}]


def _narzedzia_katalogu(katalog: str | None, korzen: str) -> dict[str, Any]:
    """Narzędzia katalogu i testy, które da się w nim teraz uruchomić (te, których pliki są w repozytorium `korzen`)."""
    if katalog is None or katalog not in wdrozenie_konfiguracji.NARZEDZIA:
        return {"katalog": None, "wdrozenie": False, "testy": []}
    return {"katalog": katalog, "wdrozenie": True, "testy": wdrozenie_konfiguracji.dostepne_testy(korzen, katalog)}


# --- odczyty --------------------------------------------------------------------------------------------------------

def stan(konfiguracja: Konfiguracja) -> dict[str, Any]:
    with contextlib.ExitStack() as stos:
        repo = _otworz(stos, konfiguracja)
        wynik = git.stan(repo)
        wynik["autor"] = {"nazwa": konfiguracja.autor.nazwa, "email": konfiguracja.autor.email}
        pliki = git.lista_plikow(repo, None)["pliki"]
        wynik["katalogi"] = [{"nazwa": nazwa, **{k: v for k, v in _narzedzia_katalogu(nazwa, repo.korzen).items() if k != "katalog"}}
                             for nazwa in sorted({p.split("/", 1)[0] for p in pliki if "/" in p} - ZAKAZANE_KATALOGI)]
        return wynik


def pliki(konfiguracja: Konfiguracja, parametry: dict[str, Any]) -> dict[str, Any]:
    with contextlib.ExitStack() as stos:
        repo = _otworz(stos, konfiguracja)
        prefiks = _sciezka(parametry["prefiks"]) if parametry.get("prefiks") is not None else None
        skrot = _rewizja_lub_robocza(repo, parametry.get("rewizja"), "robocza")
        wynik = git.lista_plikow(repo, skrot, prefiks)
        wynik["pliki"] = [p for p in wynik["pliki"] if p.split("/", 1)[0] not in ZAKAZANE_KATALOGI]
        return {"rewizja": skrot or "robocza", **wynik}


def plik(konfiguracja: Konfiguracja, parametry: dict[str, Any]) -> dict[str, Any]:
    sciezka = _sciezka(parametry.get("sciezka"))
    with contextlib.ExitStack() as stos:
        repo = _otworz(stos, konfiguracja)
        skrot = _rewizja_lub_robocza(repo, parametry.get("rewizja"), "robocza")
        if skrot is None:
            _odmow_ignorowanego(repo, sciezka)
        dane, wersja = _tresc_wersji(repo, skrot, sciezka)
        if dane is None:
            raise BladPliku("nie-ma", f"Nie ma pliku {sciezka}" + ("." if skrot is None else f" w wersji {skrot[:8]}."))
        miejsca = miejsca_wdrozenia(repo, sciezka, konfiguracja.serwer)
        wynik: dict[str, Any] = {
            "sciezka": sciezka, "rewizja": skrot or "robocza", "tresc": _tekst(dane, sciezka), "rozmiar": len(dane),
            "rodzaj_kontroli": kontrola_skladni.rodzaj_kontroli(sciezka, dane), "miejsca": miejsca, "ryzyka": ryzyka_miejsc(miejsca),
            **_narzedzia_katalogu(wdrozenie_konfiguracji.katalog_pliku(sciezka), repo.korzen),
        }
        if skrot is None:
            wynik["zmieniono_ns"] = wersja
            wynik["niezatwierdzony"] = any(z["sciezka"] == sciezka for z in git.zmiany_robocze(repo))
        return wynik


def historia(konfiguracja: Konfiguracja, parametry: dict[str, Any]) -> dict[str, Any]:
    sciezka = _sciezka(parametry["sciezka"]) if parametry.get("sciezka") is not None else None
    limit, pomin = parametry.get("limit", git.DOMYSLNY_LIMIT_HISTORII), parametry.get("pomin", 0)
    if not isinstance(limit, int) or not isinstance(pomin, int) or isinstance(limit, bool) or isinstance(pomin, bool):
        raise BladPliku("dane-niepoprawne", "Niepoprawny zakres historii.")
    with contextlib.ExitStack() as stos:
        repo = _otworz(stos, konfiguracja)
        return git.historia(repo, sciezka, limit, pomin)


def zmiana(konfiguracja: Konfiguracja, parametry: dict[str, Any]) -> dict[str, Any]:
    with contextlib.ExitStack() as stos:
        repo = _otworz(stos, konfiguracja)
        skrot = git.rozwiaz_rewizje(repo, parametry.get("rewizja"))
        wynik = git.szczegoly_rewizji(repo, skrot)
        wynik["pliki"] = [p for p in wynik["pliki"] if p["sciezka"].split("/", 1)[0] not in ZAKAZANE_KATALOGI]
        return wynik


def _kontekst(parametry: dict[str, Any]) -> int | None:
    kontekst = parametry.get("kontekst")
    if kontekst is None:
        return None
    if not isinstance(kontekst, int) or isinstance(kontekst, bool) or not 0 <= kontekst <= 1000:
        raise BladPliku("dane-niepoprawne", "Niepoprawna liczba wierszy kontekstu.")
    return kontekst


def roznica(konfiguracja: Konfiguracja, parametry: dict[str, Any]) -> dict[str, Any]:
    """Różnica pliku między dwiema wersjami (`od` domyślnie `HEAD`, `do` domyślnie `robocza`); po zmianie nazwy ścieżki sprzed
    zmiany podaje się w `od_sciezka` i `do_sciezka`. Wynik zawiera cały plik z wierszami dodanymi i usuniętymi."""
    sciezka = _sciezka(parametry.get("sciezka"))
    sciezka_od = _sciezka(parametry["od_sciezka"]) if parametry.get("od_sciezka") is not None else sciezka
    sciezka_do = _sciezka(parametry["do_sciezka"]) if parametry.get("do_sciezka") is not None else sciezka
    kontekst = _kontekst(parametry)
    with contextlib.ExitStack() as stos:
        repo = _otworz(stos, konfiguracja)
        od = _rewizja_lub_robocza(repo, parametry.get("od"), "HEAD")
        do = _rewizja_lub_robocza(repo, parametry.get("do"), "robocza")
        for skrot, s in ((od, sciezka_od), (do, sciezka_do)):
            if skrot is None:
                _odmow_ignorowanego(repo, s)
        lewa, _ = _tresc_wersji(repo, od, sciezka_od)
        prawa, wersja = _tresc_wersji(repo, do, sciezka_do)
        if lewa is None and prawa is None:
            raise BladPliku("nie-ma", f"Pliku {sciezka} nie ma w żadnej z porównywanych wersji.")
        wynik = git.roznica_tresci(lewa, prawa, kontekst)
        wynik.update({
            "sciezka": sciezka,
            "od": {"rewizja": od or "robocza", "sciezka": sciezka_od, "istnieje": lewa is not None},
            "do": {"rewizja": do or "robocza", "sciezka": sciezka_do, "istnieje": prawa is not None, **({"zmieniono_ns": wersja} if wersja else {})},
        })
        return wynik


# --- zapis i cofnięcie ----------------------------------------------------------------------------------------------

def _tresc_z_wejscia(wejscie: BinaryIO) -> bytes:
    dane = wejscie.read(eksplorator.MAKS_TEKST_B + 1)
    if len(dane) > eksplorator.MAKS_TEKST_B:
        raise BladPliku("za-duzy", "Tekst jest za duży (limit 2 MiB).")
    return dane


def _opis_ryzyk(ryzyka: list[dict[str, Any]]) -> str:
    return " ".join(r["opis"] for r in ryzyka if r["wymaga_potwierdzenia"])


def ocen_zapis(repo: git.Repozytorium, konfiguracja: Konfiguracja, sciezka: str, tresc: bytes) -> dict[str, Any]:
    """Kontrola składni, miejsca wdrożenia, ryzyka i podgląd zmiany względem pliku roboczego, bez zmiany czegokolwiek."""
    _odmow_ignorowanego(repo, sciezka)
    obecny = git.odczytaj_roboczy(repo, sciezka)
    kontrola = kontrola_skladni.sprawdz(sciezka, tresc)
    miejsca = miejsca_wdrozenia(repo, sciezka, konfiguracja.serwer)
    ryzyka = ryzyka_miejsc(miejsca)
    ryzyka += _ryzyko_sekretu(tresc.decode("utf-8", errors="replace"), obecny.tresc.decode("utf-8", errors="replace") if obecny else "")
    if obecny is not None and any(z["sciezka"] == sciezka for z in git.zmiany_robocze(repo)):
        ryzyka.append({"rodzaj": "niezatwierdzone", "wymaga_potwierdzenia": False,
                       "opis": "Plik ma niezatwierdzone zmiany; zapis zatwierdzi razem z nimi całą jego nową treść."})
    return {
        "sciezka": sciezka, "kontrola": kontrola, "miejsca": miejsca, "ryzyka": ryzyka,
        "wymaga_potwierdzenia": any(r["wymaga_potwierdzenia"] for r in ryzyka),
        "roznica": git.roznica_tresci(obecny.tresc if obecny else None, tresc, KONTEKST_PODGLADU_ZMIANY) if git.czy_tekst(tresc) else None,
        **_narzedzia_katalogu(wdrozenie_konfiguracji.katalog_pliku(sciezka), repo.korzen),
    }


def sprawdz_zapis(konfiguracja: Konfiguracja, parametry: dict[str, Any], wejscie: BinaryIO) -> dict[str, Any]:
    sciezka = _sciezka(parametry.get("sciezka"))
    tresc = _tresc_z_wejscia(wejscie)
    with contextlib.ExitStack() as stos:
        return ocen_zapis(_otworz(stos, konfiguracja), konfiguracja, sciezka, tresc)


def _flaga(parametry: dict[str, Any], pole: str) -> bool:
    wartosc = parametry.get(pole, False)
    if not isinstance(wartosc, bool):
        raise BladPliku("dane-niepoprawne", f"Pole {pole} musi być wartością logiczną.")
    return wartosc


def _nazwy_testow(parametry: dict[str, Any]) -> tuple[bool, list[str] | None]:
    """`testy` to `true` (zestaw domyślny), `false` albo lista nazw testów katalogu."""
    wartosc = parametry.get("testy", False)
    if isinstance(wartosc, bool):
        return wartosc, None
    if isinstance(wartosc, list):
        return True, wartosc
    raise BladPliku("dane-niepoprawne", "Pole testy musi być wartością logiczną albo listą nazw testów.")


def _wynik_testow_nieudanych(testy: dict[str, Any]) -> dict[str, Any]:
    return {"status": "testy-nieudane", "zapisano": False, "testy": testy}


def _przywroc_po_nieudanym_zapisie(repo: git.Repozytorium, sciezka: str, poprzedni: git.OdczytRoboczy | None, wersja: str, zasady: ZasadyKosza) -> None:
    """Pierwsze zdejmuje plik z indeksu, potem przywraca poprzednią treść (albo usuwa nowo utworzony plik)."""
    try:
        git.cofnij_zatwierdzenie_pliku(repo, sciezka)
        if poprzedni is None:
            git.usun_roboczy(repo, sciezka, zasady)
        else:
            git.zapisz_roboczy(repo, sciezka, poprzedni.tresc, wersja, zasady)
    except BladPliku as blad:
        raise BladPliku("przywrocenie-nieudane", f"Zapis nie powiódł się, a poprzednia treść pliku {sciezka} nie została przywrócona: {blad.komunikat}") from blad


def _wdroz_po_zmianie(repo: git.Repozytorium, sciezki: list[str]) -> list[dict[str, Any]]:
    """Wdrożenie każdego katalogu dotkniętego zmianą jego narzędziem; pliki spoza katalogów z narzędziami są pomijane."""
    wyniki = []
    for katalog in sorted({k for k in (wdrozenie_konfiguracji.katalog_pliku(s) for s in sciezki) if k}):
        obszary = [s[len(katalog) + 1:] for s in sciezki if wdrozenie_konfiguracji.katalog_pliku(s) == katalog]
        wyniki.append(wdrozenie_konfiguracji.wdroz(repo.korzen, katalog, "wdroz", obszary))
    return wyniki


def _sprawdz_krytyczne(ryzyka: list[dict[str, Any]], tresc: bytes) -> None:
    for ryzyko in ryzyka:
        if ryzyko["rodzaj"] == "krytyczny":
            eksplorator._sprawdz_krytyczny(ryzyko["rodzaj_pliku"], ryzyko["cel"], tresc)


def _sprawdz_wynik_cofniecia(repo: git.Repozytorium, konfiguracja: Konfiguracja, sciezki: list[str]) -> None:
    """Pliki po cofnięciu przechodzą tę samą kontrolę składni i sprawdzenie pliku krytycznego co przy zapisie; odmowa wycofuje cofnięcie."""
    for sciezka in sciezki:
        try:
            odczyt = git.odczytaj_roboczy(repo, sciezka)
        except BladPliku as blad:
            if blad.kod in ("dowiazanie", "nie-plik", "za-duzy"):
                continue
            raise
        if odczyt is None or not git.czy_tekst(odczyt.tresc):
            continue
        kontrola = kontrola_skladni.sprawdz(sciezka, odczyt.tresc)
        if not kontrola["ok"]:
            gdzie = f" (wiersz {kontrola['wiersz']})" if kontrola.get("wiersz") else ""
            raise BladPliku("walidacja-nieudana", f"Po cofnięciu plik {sciezka} miałby błąd składni{gdzie}: {kontrola.get('komunikat', 'niepoprawna treść')}")
        _sprawdz_krytyczne(ryzyka_miejsc(miejsca_wdrozenia(repo, sciezka, konfiguracja.serwer)), odczyt.tresc)


def zapisz(konfiguracja: Konfiguracja, parametry: dict[str, Any], wejscie: BinaryIO, zasady: ZasadyKosza) -> dict[str, Any]:
    """Zapis nowej treści pliku i zatwierdzenie jej w git; parametry: `sciezka`, `komunikat`, `zmieniono_ns` (brak dla nowego pliku),
    `testy`, `wdroz`, `potwierdzam` (ścieżka pliku, gdy zapis wiąże się z ryzykiem), `pomin_kontrole` (wymaga `potwierdzam`)."""
    sciezka = _sciezka(parametry.get("sciezka"))
    komunikat = git.komunikat_zatwierdzenia(parametry.get("komunikat"))
    zmieniono_ns = parametry.get("zmieniono_ns")
    if zmieniono_ns is not None and not (isinstance(zmieniono_ns, str) and eksplorator.WZORZEC_WERSJI.match(zmieniono_ns)):
        raise BladPliku("dane-niepoprawne", "Niepoprawna wersja pliku.")
    uruchom_testy, nazwy_testow = _nazwy_testow(parametry)
    wdrozyc = _flaga(parametry, "wdroz")
    pomin_kontrole = _flaga(parametry, "pomin_kontrole")
    potwierdzono = parametry.get("potwierdzam") == sciezka
    tresc = _tresc_z_wejscia(wejscie)
    with contextlib.ExitStack() as stos:
        repo = _otworz(stos, konfiguracja)
        ocena = ocen_zapis(repo, konfiguracja, sciezka, tresc)
        kontrola = ocena["kontrola"]
        ryzyka = ocena["ryzyka"]
        if not kontrola["ok"]:
            if not pomin_kontrole:
                gdzie = f" (wiersz {kontrola['wiersz']})" if kontrola.get("wiersz") else ""
                raise BladPliku("walidacja-nieudana", f"Kontrola składni odrzuciła plik{gdzie}: {kontrola.get('komunikat', 'niepoprawna treść')}")
            ryzyka.append({"rodzaj": "kontrola-pominieta", "wymaga_potwierdzenia": True, "opis": "Zapis mimo błędu składni może zepsuć konfigurację."})
        if (uruchom_testy or wdrozyc) and ocena["katalog"] is None:
            raise BladPliku("dane-niepoprawne", "Plik leży poza katalogami z narzędziami wdrożenia i testów, więc nie da się go wdrożyć ani przetestować.")
        if any(r["wymaga_potwierdzenia"] for r in ryzyka) and not potwierdzono:
            return {"status": "wymaga-potwierdzenia", "zapisano": False, "ryzyka": ryzyka, "kontrola": kontrola, "komunikat": _opis_ryzyk(ryzyka)}
        _sprawdz_krytyczne(ryzyka, tresc)
        with git.blokada(repo):
            galaz = git.wymagaj_gotowosci_do_zapisu(repo)
            poprzedni = git.odczytaj_roboczy(repo, sciezka)
            wersja = git.zapisz_roboczy(repo, sciezka, tresc, zmieniono_ns, zasady)
            wynik_testow = None
            try:
                if uruchom_testy:
                    wynik_testow = wdrozenie_konfiguracji.testy(repo.korzen, ocena["katalog"], nazwy_testow)
                if wynik_testow is None or wynik_testow["ok"]:
                    rewizja = git.zatwierdz_plik(repo, sciezka, komunikat)
            except BaseException:
                _przywroc_po_nieudanym_zapisie(repo, sciezka, poprzedni, wersja, zasady)
                raise
            if wynik_testow is not None and not wynik_testow["ok"]:
                _przywroc_po_nieudanym_zapisie(repo, sciezka, poprzedni, wersja, zasady)
                return _wynik_testow_nieudanych(wynik_testow)
            return {
                "status": "zapisano", "zapisano": True, "sciezka": sciezka, "sciezka_bezwzgledna": os.path.join(repo.korzen, sciezka), "rewizja": rewizja, "galaz": galaz, "kontrola": kontrola,
                "ryzyka": ryzyka, "zmieniono_ns": wersja, "testy": wynik_testow, "wdrozenie": _wdroz_po_zmianie(repo, [sciezka]) if wdrozyc else None,
            }


def usun(konfiguracja: Konfiguracja, parametry: dict[str, Any], zasady: ZasadyKosza) -> dict[str, Any]:
    """Usunięcie pliku z repozytorium i zatwierdzenie usunięcia w git; parametry: `sciezka`, `komunikat`, `zmieniono_ns` (wersja pliku z odczytu),
    `potwierdzam` (ścieżka pliku, gdy usunięcie wiąże się z ryzykiem: plik dowiązany na żywo albo krytyczny). Plik idzie do kosza serwera, a gdy
    nakładka kosza go nie obejmuje (repozytorium leży poza jej zakresem), znika z dysku — jego treść zostaje wtedy w historii git, skąd wraca
    cofnięciem zmiany. Plik z niezatwierdzonymi zmianami nie jest usuwany, bo ich treść przepadłaby. Niepowodzenie zatwierdzenia przywraca plik."""
    sciezka = _sciezka(parametry.get("sciezka"))
    komunikat = git.komunikat_zatwierdzenia(parametry.get("komunikat"))
    zmieniono_ns = parametry.get("zmieniono_ns")
    if not (isinstance(zmieniono_ns, str) and eksplorator.WZORZEC_WERSJI.match(zmieniono_ns)):
        raise BladPliku("dane-niepoprawne", "Niepoprawna wersja pliku.")
    potwierdzono = parametry.get("potwierdzam") == sciezka
    with contextlib.ExitStack() as stos:
        repo = _otworz(stos, konfiguracja)
        _odmow_ignorowanego(repo, sciezka)
        obecny = git.odczytaj_roboczy(repo, sciezka)
        if obecny is None:
            raise BladPliku("nie-ma", f"Nie ma pliku {sciezka}.")
        if obecny.wersja != zmieniono_ns:
            raise BladPliku("plik-zmieniony", "Plik zmienił się po otwarciu. Otwórz go ponownie, żeby nie usunąć nowszej wersji.")
        if any(z["sciezka"] == sciezka for z in git.zmiany_robocze(repo)):
            raise BladPliku("robocze-zmiany", f"Plik {sciezka} ma niezatwierdzone zmiany, które przepadłyby razem z plikiem. Zatwierdź je albo odrzuć, zanim go usuniesz.")
        if git.tresc_w_rewizji(repo, "HEAD", sciezka) is None:
            raise BladPliku("robocze-zmiany", f"Plik {sciezka} nie jest zatwierdzony w repozytorium, więc po usunięciu nie dałoby się go odzyskać z historii.")
        ryzyka = ryzyka_miejsc(miejsca_wdrozenia(repo, sciezka, konfiguracja.serwer))
        if any(r["wymaga_potwierdzenia"] for r in ryzyka) and not potwierdzono:
            return {"status": "wymaga-potwierdzenia", "zapisano": False, "ryzyka": ryzyka, "komunikat": _opis_ryzyk(ryzyka)}
        with git.blokada(repo):
            galaz = git.wymagaj_gotowosci_do_zapisu(repo)
            w_koszu = git.usun_roboczy(repo, sciezka, zasady, kosz_najpierw=True)
            try:
                rewizja = git.zatwierdz_plik(repo, sciezka, komunikat)
            except BaseException:
                git.przywroc_z_glowy(repo, sciezka)
                raise
            return {"status": "usunieto", "zapisano": True, "sciezka": sciezka, "sciezka_bezwzgledna": os.path.join(repo.korzen, sciezka), "rewizja": rewizja, "galaz": galaz,
                    "w_koszu": w_koszu, "ryzyka": ryzyka}


def _porzuc_cofniecie(repo: git.Repozytorium) -> None:
    """Sprząta po cofnięciu, które nie doszło do zatwierdzenia: zdejmuje nałożone zmiany z indeksu i drzewa oraz kończy stan cofania
    (`REVERT_HEAD`), który `git revert --no-commit` zostawia także wtedy, gdy nie dał żadnych zmian — bez tego każdy następny zapis
    dostawałby odmowę „trwa operacja git”. Błąd sprzątania nie zasłania przyczyny przerwania."""
    with contextlib.suppress(BladPliku):
        git.odrzuc_indeks(repo)
        porzuc = getattr(git, "porzuc_cofniecie", None)
        if porzuc is not None:
            porzuc(repo)
        else:
            # Zapas do czasu, gdy `git_repozytorium` dostanie własne `porzuc_cofniecie` (`git revert --quit`).
            git.uruchom(repo, ["revert", "--quit"], zapis=True, kody=(0, 1, 128))


def cofnij(konfiguracja: Konfiguracja, parametry: dict[str, Any]) -> dict[str, Any]:
    """Cofnięcie rewizji commitem odwracającym (`git revert`); parametry: `rewizja`, `komunikat` (opcjonalny), `testy`, `wdroz`,
    `potwierdzam` (pełny skrót cofanej rewizji, gdy cofnięcie wiąże się z ryzykiem)."""
    uruchom_testy, nazwy_testow = _nazwy_testow(parametry)
    wdrozyc = _flaga(parametry, "wdroz")
    with contextlib.ExitStack() as stos:
        repo = _otworz(stos, konfiguracja)
        with git.blokada(repo):
            galaz = git.wymagaj_gotowosci_do_zapisu(repo)
            skrot = git.rozwiaz_rewizje(repo, parametry.get("rewizja"))
            szczegoly = git.szczegoly_rewizji(repo, skrot)
            pliki_zmiany = git.sprawdz_mozliwosc_cofniecia(repo, skrot)
            sciezki = sorted({p["sciezka"] for p in pliki_zmiany} | {p["poprzednia_sciezka"] for p in pliki_zmiany if "poprzednia_sciezka" in p})
            if any(s.split("/", 1)[0] in ZAKAZANE_KATALOGI for s in sciezki):
                raise BladPliku("sciezka-chroniona", "Ta zmiana dotyka plików, które nie podlegają edycji ze strony.")
            ryzyka = [r for s in sciezki for r in ryzyka_miejsc(miejsca_wdrozenia(repo, s, konfiguracja.serwer))]
            if any(r["wymaga_potwierdzenia"] for r in ryzyka) and parametry.get("potwierdzam") != skrot:
                return {"status": "wymaga-potwierdzenia", "zapisano": False, "rewizja": skrot, "ryzyka": ryzyka, "komunikat": _opis_ryzyk(ryzyka)}
            if (uruchom_testy or wdrozyc) and not any(wdrozenie_konfiguracji.katalog_pliku(s) for s in sciezki):
                raise BladPliku("dane-niepoprawne", "Zmienione pliki leżą poza katalogami z narzędziami wdrożenia i testów.")
            if wdrozyc:
                for katalog in {k for k in (wdrozenie_konfiguracji.katalog_pliku(s) for s in sciezki) if k}:
                    wdrozenie_konfiguracji.wymagaj_liczby_obszarow(sum(1 for s in sciezki if wdrozenie_konfiguracji.katalog_pliku(s) == katalog))
            git.zastosuj_cofniecie(repo, skrot)
            try:
                _sprawdz_wynik_cofniecia(repo, konfiguracja, sciezki)
                if not git.indeks_ma_zmiany(repo):
                    raise BladPliku("brak-zmian", "Skutki tej zmiany są już cofnięte, więc nie ma czego zatwierdzać.")
                wynik_testow = None
                if uruchom_testy:
                    wyniki = [wdrozenie_konfiguracji.testy(repo.korzen, k, nazwy_testow) for k in sorted({wdrozenie_konfiguracji.katalog_pliku(s) for s in sciezki} - {None})]
                    wynik_testow = {"ok": all(w["ok"] for w in wyniki), "katalogi": wyniki}
                    if not wynik_testow["ok"]:
                        _porzuc_cofniecie(repo)
                        return _wynik_testow_nieudanych(wynik_testow)
                opis = parametry.get("komunikat")
                tekst = git.komunikat_zatwierdzenia(opis) if opis is not None else f"Cofnięcie rewizji {skrot[:8]}: {szczegoly['temat']}\n"
                rewizja = git.zatwierdz_indeks(repo, tekst.rstrip("\n") + f"\n\nCofnięta rewizja: {skrot}\n")
            except BaseException:
                _porzuc_cofniecie(repo)
                raise
            wdrozenie = _wdroz_po_zmianie(repo, sciezki) if wdrozyc else None
        return {"status": "cofnieto", "zapisano": True, "rewizja": rewizja, "cofnieta": skrot, "galaz": galaz, "pliki": sciezki, "ryzyka": ryzyka,
                "testy": wynik_testow, "wdrozenie": wdrozenie}


# --- wdrożenie i testy na żądanie -----------------------------------------------------------------------------------

def wdroz(konfiguracja: Konfiguracja, parametry: dict[str, Any]) -> dict[str, Any]:
    """Sprawdzenie zgodności (`tryb: sprawdz`) albo wdrożenie (`tryb: wdroz`) katalogu jego narzędziem; `obszary` ogranicza je do plików."""
    katalog, tryb, obszary = parametry.get("katalog"), parametry.get("tryb"), parametry.get("obszary")
    if obszary is not None and not (isinstance(obszary, list) and all(isinstance(o, str) for o in obszary)):
        raise BladPliku("dane-niepoprawne", "Obszary wdrożenia muszą być listą ścieżek.")
    with contextlib.ExitStack() as stos:
        repo = _otworz(stos, konfiguracja)
        if tryb == "wdroz":
            with git.blokada(repo):
                wynik = wdrozenie_konfiguracji.wdroz(repo.korzen, katalog, tryb, obszary)
        else:
            wynik = wdrozenie_konfiguracji.wdroz(repo.korzen, katalog, tryb, obszary)
        wynik["niezatwierdzone"] = len(git.zmiany_robocze(repo))
        return wynik


def testy(konfiguracja: Konfiguracja, parametry: dict[str, Any]) -> dict[str, Any]:
    with contextlib.ExitStack() as stos:
        repo = _otworz(stos, konfiguracja)
        return wdrozenie_konfiguracji.testy(repo.korzen, parametry.get("katalog"), parametry.get("nazwy"))


def wykonawca(dalej: Callable[..., dict[str, Any] | None], konfiguracja: Konfiguracja) -> Callable[..., dict[str, Any] | None]:
    """Obsługa operacji `konfig-*`; pozostałe operacje eksploratora idą do `dalej`."""

    def wykonaj(operacja: str, parametry: Any, zasady: ZasadyKosza, wejscie: BinaryIO, wyjscie: BinaryIO) -> dict[str, Any] | None:
        if not operacja.startswith(PREFIKS_OPERACJI):
            return dalej(operacja, parametry, zasady, wejscie, wyjscie)
        if not isinstance(parametry, dict):
            raise BladPliku("dane-niepoprawne", "Niepoprawne parametry.")
        nazwa = operacja[len(PREFIKS_OPERACJI):]
        operacje: dict[str, Callable[[], dict[str, Any]]] = {
            "stan": lambda: stan(konfiguracja), "pliki": lambda: pliki(konfiguracja, parametry), "plik": lambda: plik(konfiguracja, parametry),
            "historia": lambda: historia(konfiguracja, parametry), "zmiana": lambda: zmiana(konfiguracja, parametry),
            "roznica": lambda: roznica(konfiguracja, parametry), "sprawdz": lambda: sprawdz_zapis(konfiguracja, parametry, wejscie),
            "zapisz": lambda: zapisz(konfiguracja, parametry, wejscie, zasady), "usun": lambda: usun(konfiguracja, parametry, zasady), "cofnij": lambda: cofnij(konfiguracja, parametry),
            "wdroz": lambda: wdroz(konfiguracja, parametry), "testy": lambda: testy(konfiguracja, parametry),
        }
        if operacja not in OPERACJE:
            raise BladPliku("operacja-nieznana", f"Nieznana operacja: {operacja}.")
        return operacje[nazwa]()

    return wykonaj
