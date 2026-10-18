"""Sekcja `asystent` (z podsekcją `mowa`): konto, miejsce Code CLI, tokeny, katalog roboczy, program i mowa asystenta."""

from typing import Any

from .domyslne import ASYSTENT_POLA, MOWA_POLA, NAZWA_SERWERA, WZOR_MIEJSCA_CODE_CLI, WZOR_UZYTKOWNIKA
from .model import Asystent, Mowa, Sasiad
from .wartosci import _blad, _calkowita, _lista_tekstow, _przelacznik, _sciezka, _sciezki, _tekst, _tekst_lub_nic


def _nazwa_sasiada(dane: dict[str, Any], pole: str, domyslna: str, opis_pustego: str) -> str:
    nazwa = dane.get(pole, domyslna)
    if not isinstance(nazwa, str) or (nazwa and not NAZWA_SERWERA.match(nazwa)):
        raise _blad(f"asystent.mowa.{pole}", f"musi być nazwą serwera z listy sąsiadów albo pustym tekstem ({opis_pustego})")
    return nazwa


def _mowa(dane: Any) -> Mowa:
    if dane is None:
        return Mowa()
    if not isinstance(dane, dict) or set(dane) - MOWA_POLA:
        raise _blad("asystent.mowa", "musi być obiektem ze znanymi polami")
    domyslna = Mowa()
    uzytkownik = _tekst(dane, "uzytkownik", domyslna.uzytkownik)
    if not WZOR_UZYTKOWNIKA.match(uzytkownik) or uzytkownik == "root":
        raise _blad("asystent.mowa.uzytkownik", "musi być nazwą konta bez uprawnień administratora (nie root)")
    glos_domyslny = dane.get("glos_domyslny", domyslna.glos_domyslny)
    if not isinstance(glos_domyslny, str) or len(glos_domyslny) > 80:
        raise _blad("asystent.mowa.glos_domyslny", "musi być tekstem (identyfikatorem głosu) albo pustym tekstem")
    return Mowa(
        wlaczona=_przelacznik(dane, "wlaczona", domyslna.wlaczona, "asystent.mowa.wlaczona"),
        uzytkownik=uzytkownik,
        ukryte=_sciezki(dane, "ukryte", domyslna.ukryte, "asystent.mowa"),
        google_klucz=_sciezka(dane, "google_klucz", domyslna.google_klucz),
        glos_domyslny=glos_domyslny,
        ffmpeg=_tekst(dane, "ffmpeg", domyslna.ffmpeg),
        ffmpeg_serwer=_nazwa_sasiada(dane, "ffmpeg_serwer", domyslna.ffmpeg_serwer, "ffmpeg lokalnie"),
        mowa_serwer=_nazwa_sasiada(dane, "mowa_serwer", domyslna.mowa_serwer, "mowa lokalna na tym serwerze"),
        python_rozpoznawania=_sciezka(dane, "python_rozpoznawania", domyslna.python_rozpoznawania),
        model_rozpoznawania=_sciezka(dane, "model_rozpoznawania", domyslna.model_rozpoznawania),
        piper=_sciezka(dane, "piper", domyslna.piper),
        glos=_sciezka(dane, "glos", domyslna.glos),
        limit_czasu_s=_calkowita(dane, "limit_czasu_s", domyslna.limit_czasu_s, 10, 600),
    )


def _asystent(dane: Any, sasiedzi: tuple[Sasiad, ...] = ()) -> Asystent:
    """Sekcja asystenta; serwery mowy (`ffmpeg_serwer`, `mowa_serwer`) muszą być sąsiadami z kluczem ssh, niewyłączonymi."""
    if dane is None:
        asystent = Asystent()
    else:
        if not isinstance(dane, dict) or set(dane) - ASYSTENT_POLA:
            nieznane = ", ".join(sorted(set(dane) - ASYSTENT_POLA)) if isinstance(dane, dict) else ""
            raise _blad("asystent", "musi być obiektem ze znanymi polami" + (f" (nieznane: {nieznane})" if nieznane else ""))
        domyslny = Asystent()
        wlaczony = _przelacznik(dane, "wlaczony", False, "asystent.wlaczony")
        uzytkownik = _tekst_lub_nic(dane, "uzytkownik", None) or ""
        if uzytkownik and not WZOR_UZYTKOWNIKA.match(uzytkownik):
            raise _blad("asystent.uzytkownik", "musi być nazwą konta, na którym działa asystent")
        if wlaczony and not uzytkownik:
            raise _blad("asystent.uzytkownik", "musi wskazać konto włączonego asystenta (ustawia je ekran Dostępy)")
        miejsce = _tekst(dane, "miejsce", domyslny.miejsce)
        if not WZOR_MIEJSCA_CODE_CLI.match(miejsce):
            raise _blad("asystent.miejsce", "musi być nazwą miejsca Code CLI w postaci projekt/miejsce")
        asystent = Asystent(
            wlaczony=wlaczony,
            uzytkownik=uzytkownik,
            code_cli=_sciezka(dane, "code_cli", domyslny.code_cli),
            miejsce=miejsce,
            tokeny=_sciezka(dane, "tokeny", domyslny.tokeny),
            katalog_roboczy=_sciezka(dane, "katalog_roboczy", domyslny.katalog_roboczy),
            program=_lista_tekstow(dane, "program", domyslny.program),
            mowa=_mowa(dane.get("mowa")),
        )
    for pole, serwer_mowy in (("ffmpeg_serwer", asystent.mowa.ffmpeg_serwer), ("mowa_serwer", asystent.mowa.mowa_serwer)):
        if serwer_mowy and not any(s.serwer == serwer_mowy and s.ssh and not s.wylaczony for s in sasiedzi):
            raise _blad(f"asystent.mowa.{pole}", f"wskazuje serwer „{serwer_mowy}”, którego nie ma na liście sąsiadów z kluczem ssh albo jest wyłączony")
    return asystent
