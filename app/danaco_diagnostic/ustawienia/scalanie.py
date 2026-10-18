"""Scalanie żywych ustawień serwera z wartościami startowymi przy instalacji (dawniej program Pythona w heredocu instalatora).

Instalator po skopiowaniu programu woła:
  python3 -s -m danaco_diagnostic.ustawienia.scalanie <plik> <wyjscie> <serwer> <szablon> <dawne_sekrety> <sekrety> <serwer_akcji_nowych> <logi>
`scal()` jest czystą funkcją na słownikach (bez plików), więc da się ją testować wprost; `main()` czyta i zapisuje pliki.
Zasady: pola dodane w nowej wersji trafiają z pliku startowego do żywych ustawień (istniejących nie zmienia; także w sekcjach
`asystent` i `asystent.mowa`), pola wycofane znikają, ścieżki w dawnym katalogu sekretów wskazują nowy, serwer naprawczy podany
instalatorowi obowiązuje tylko w świeżo utworzonych ustawieniach, `wyjscie`, `serwer` i `katalog_logow` odpowiadają instalacji,
a interfejs publiczny `siec.publiczny` ustawiony na null jest wykrywany z trasy domyślnej.
"""

import copy
import json
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..rdzen.pliki import zapisz_atomowo
from .domyslne import POLA_WYCOFANE, POLA_WYCOFANE_ASYSTENTA

SEKCJE_UZUPELNIANE = (("asystent",), ("asystent", "mowa"))
PLIK_TRAS = Path("/proc/net/route")


@dataclass
class WynikScalania:
    dane: dict[str, Any]
    zmieniono: bool = False
    brakujace: dict[str, Any] = field(default_factory=dict)
    wycofane: list[str] = field(default_factory=list)
    przeniesione: list[str] = field(default_factory=list)


def interfejs_trasy_domyslnej(plik: Path = PLIK_TRAS) -> str | None:
    """Interfejs trasy domyślnej (`/proc/net/route`: cel 00000000) to wyjście do internetu."""
    with plik.open(encoding="ascii") as trasy:
        return next((w.split()[0] for w in list(trasy)[1:] if w.split()[1] == "00000000"), None)


def dopisz_brakujace(dane: dict[str, Any], startowe: dict[str, Any]) -> dict[str, Any]:
    """Pola z pliku startowego, których nie ma w żywych ustawieniach (najwyższy poziom i sekcje z `SEKCJE_UZUPELNIANE`)."""
    brakujace = {k: v for k, v in startowe.items() if k not in dane}
    dane.update(brakujace)
    for sciezka_sekcji in SEKCJE_UZUPELNIANE:
        cel: Any = dane
        wzor: Any = startowe
        for nazwa_sekcji in sciezka_sekcji:
            cel = cel.get(nazwa_sekcji) if isinstance(cel, dict) else None
            wzor = wzor.get(nazwa_sekcji) if isinstance(wzor, dict) else None
        if isinstance(cel, dict) and isinstance(wzor, dict):
            for klucz, wartosc in wzor.items():
                if klucz not in cel:
                    cel[klucz] = wartosc
                    brakujace[".".join(sciezka_sekcji) + "." + klucz] = wartosc
    return brakujace


def usun_wycofane(dane: dict[str, Any]) -> list[str]:
    wycofane = [k for k in POLA_WYCOFANE if k in dane]
    for klucz in wycofane:
        del dane[klucz]
    asystent = dane.get("asystent") if isinstance(dane.get("asystent"), dict) else {}
    for klucz in [k for k in POLA_WYCOFANE_ASYSTENTA if k in asystent]:
        del asystent[klucz]
        wycofane.append(f"asystent.{klucz}")
    return wycofane


def przepnij_sciezki(wartosc: Any, dawne_sekrety: str, sekrety: str, sciezka: str = "", przeniesione: list[str] | None = None) -> tuple[Any, list[str]]:
    """Ścieżki plików w dawnym katalogu sekretów (hasło poczty, klucz Search Console, token Cloudflare) wskazują nowy katalog."""
    przeniesione = [] if przeniesione is None else przeniesione
    if isinstance(wartosc, dict):
        return {k: przepnij_sciezki(v, dawne_sekrety, sekrety, sciezka + k + ".", przeniesione)[0] for k, v in wartosc.items()}, przeniesione
    if isinstance(wartosc, list):
        return [przepnij_sciezki(v, dawne_sekrety, sekrety, sciezka, przeniesione)[0] for v in wartosc], przeniesione
    if dawne_sekrety != sekrety and isinstance(wartosc, str) and wartosc.startswith(dawne_sekrety + "/"):
        przeniesione.append(sciezka.rstrip("."))
        return sekrety + wartosc[len(dawne_sekrety):], przeniesione
    return wartosc, przeniesione


def scal(zywe: dict[str, Any], startowe: dict[str, Any], *, wyjscie: str, serwer: str, dawne_sekrety: str, sekrety: str,
         serwer_akcji_nowych: str = "", logi: str = "", wykryj_interfejs: Callable[[], str | None] = interfejs_trasy_domyslnej) -> WynikScalania:
    """Żywe ustawienia po scaleniu; `zmieniono` mówi, czy plik wymaga zapisu (przy braku zmian wynik to `zywe` bez kopii)."""
    dane = copy.deepcopy(zywe)
    brakujace = dopisz_brakujace(dane, startowe)
    wycofane = usun_wycofane(dane)
    dane, przeniesione = przepnij_sciezki(dane, dawne_sekrety, sekrety)
    zmiana_akcji = bool(serwer_akcji_nowych) and dane.get("serwer_akcji") != serwer_akcji_nowych
    if zmiana_akcji:
        dane["serwer_akcji"] = serwer_akcji_nowych
    siec = dane.get("siec")
    publiczny = wykryj_interfejs() if isinstance(siec, dict) and "publiczny" in siec and siec["publiczny"] is None else None
    zmiana_logow = dane.get("katalog_logow", "") != logi
    bez_zmian = (dane.get("wyjscie") == wyjscie and dane.get("serwer") == serwer and not zmiana_logow and publiczny is None
                 and not brakujace and not wycofane and not przeniesione and not zmiana_akcji)
    if bez_zmian:
        return WynikScalania(zywe)
    dane["wyjscie"], dane["serwer"] = wyjscie, serwer
    if logi:
        dane["katalog_logow"] = logi
    else:
        dane.pop("katalog_logow", None)
    if publiczny:
        siec["publiczny"] = publiczny
    return WynikScalania(dane, True, brakujace, wycofane, przeniesione)


def main(argv: list[str]) -> int:
    if len(argv) != 9:
        print(__doc__, file=sys.stderr)
        return 2
    plik, wyjscie, serwer, szablon, dawne_sekrety, sekrety, serwer_akcji_nowych, logi = argv[1:9]
    with open(plik, encoding="utf-8") as zrodlo:
        zywe = json.load(zrodlo)
    with open(szablon, encoding="utf-8") as zrodlo:
        startowe = json.load(zrodlo)
    wynik = scal(zywe, startowe, wyjscie=wyjscie, serwer=serwer, dawne_sekrety=dawne_sekrety, sekrety=sekrety, serwer_akcji_nowych=serwer_akcji_nowych, logi=logi)
    if wynik.zmieniono:
        zapisz_atomowo(Path(plik), json.dumps(wynik.dane, indent=2, ensure_ascii=False) + "\n", 0o600)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
