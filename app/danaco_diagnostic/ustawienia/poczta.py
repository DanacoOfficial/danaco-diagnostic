"""Sekcja `zarzadzanie_poczta`: serwer pocztowy Stalwart (API na pętli zwrotnej) i plik tokenu Cloudflare."""

from pathlib import Path
from typing import Any

from ..rdzen.bledy import BladUstawien
from .domyslne import NAZWA_SERWERA, ZARZADZANIE_POCZTA_POLA, domyslny_katalog_sekretow
from .model import ZarzadzaniePoczta
from .podstawa import _host_api_na_petli
from .wartosci import _adres_url, _blad, _sciezka, _tekst


def _zarzadzanie_poczta(dane: Any) -> ZarzadzaniePoczta | None:
    if dane is None:
        return None
    try:
        return _zarzadzanie_poczta_pola(dane)
    except BladUstawien as blad:
        raise BladUstawien(f"{str(blad).rstrip('.')} (sekcja zarzadzanie_poczta).") from blad


def _zarzadzanie_poczta_pola(dane: Any, katalog_sekretow: Path | None = None) -> ZarzadzaniePoczta:
    if not isinstance(dane, dict) or set(dane) - ZARZADZANIE_POCZTA_POLA:
        raise _blad("zarzadzanie_poczta", f"musi być obiektem z polami: {', '.join(sorted(ZARZADZANIE_POCZTA_POLA))}")
    serwer = _tekst(dane, "serwer")
    if not NAZWA_SERWERA.match(serwer):
        raise _blad("zarzadzanie_poczta.serwer", "musi być nazwą małymi literami, cyframi i myślnikami")
    domyslne = ZarzadzaniePoczta(serwer)
    adres = _adres_url("zarzadzanie_poczta.adres_api", dane.get("adres_api", domyslne.adres_api))
    if not _host_api_na_petli(adres):
        raise _blad("zarzadzanie_poczta.adres_api", "musi wskazywać pętlę zwrotną (127.0.0.1)")
    plik_tokenu = (katalog_sekretow or domyslny_katalog_sekretow()) / "cloudflare-poczta.token"
    return ZarzadzaniePoczta(
        serwer=serwer,
        adres_api=adres,
        uzytkownik=_tekst(dane, "uzytkownik", domyslne.uzytkownik),
        plik_hasla=_sciezka(dane, "plik_hasla", domyslne.plik_hasla),
        plik_tokenu_cloudflare=_sciezka(dane, "plik_tokenu_cloudflare", plik_tokenu),
    )
