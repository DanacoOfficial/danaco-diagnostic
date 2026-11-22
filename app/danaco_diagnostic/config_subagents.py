# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Edytor konfiguracji podagentów w tle (`danaco-server-config/hooks/work-mode/agenci.json`): modele i limity, które serwer MCP `danaco-agents`
czyta przy każdym uruchomieniu podagenta.

Zasady:
1. Edytowalne są modele (`model_domyslny`, `model_wymuszony`) i liczby (limity i czasy z `GRANICE`); wartości spoza granic, modele spoza listy `modele`
   i typy spoza `miejsca` to odmowa.
2. Konta, przyrostki i wzorce miejsc, lista modeli, polecenie Code CLI i katalog tokenów kont są tylko do odczytu: decydują, na którym koncie i z jakimi
   poświadczeniami działa proces podagenta, więc zmienia je administrator razem z miejscami podagentów.
3. Zmiana nie składa żadnego miejsca (plik nie jest wejściem składania); na drugi serwer trafia po publikacji akcją wdrożenia miejsca podagenta.
"""

from typing import Any

from . import config_scope as z
from .config_scope import Zmiana
from .context import Kontekst
from .settings import Ustawienia
from .authentication import BladAkcji

SCIEZKA = z.PLIK_PODAGENTOW
IDENTYFIKATOR = "agenci"
POLA_MODELI = ("model_domyslny", "model_wymuszony")
# Granice liczb (włącznie) i opisy dla okna; klucz spoza tej listy nie jest liczbą edytowalną.
GRANICE: dict[str, tuple[int, int]] = {
    "limit_jednoczesnych": (1, 32),
    "czas_pracy_s": (60, 86400),
    "wstrzymanie_limitu_s": (60, 86400),
    "wstrzymanie_uwierzytelnienia_s": (60, 172800),
    "zamkniecie_po_bezczynnosci_s": (0, 600),
    "dlugosc_powiadomienia": (100, 20000),
    "podglad_krokow": (1, 200),
}
OPISY = {
    "model_domyslny": "Model podagenta danego typu, gdy wywołanie nie wskazuje modelu.",
    "model_wymuszony": "Model, którego nie da się zmienić w wywołaniu (inny model to odmowa uruchomienia).",
    "limit_jednoczesnych": "Najwięcej podagentów pracujących naraz w jednej sesji.",
    "czas_pracy_s": "Najdłuższy czas pracy jednego podagenta (sekundy).",
    "wstrzymanie_limitu_s": "Jak długo konto modelu po wyczerpaniu limitu jest pomijane przy wyborze (sekundy).",
    "wstrzymanie_uwierzytelnienia_s": "Jak długo konto modelu z błędem uwierzytelnienia jest pomijane przy wyborze (sekundy).",
    "zamkniecie_po_bezczynnosci_s": "Po ilu sekundach bez wiadomości zakończony proces podagenta jest zamykany.",
    "dlugosc_powiadomienia": "Najwięcej znaków wyniku podagenta w powiadomieniu dla agenta głównego.",
    "podglad_krokow": "Ile ostatnich kroków podagenta pokazuje podgląd.",
}
TYLKO_DO_ODCZYTU = ("konta", "przyrostki_miejsc", "miejsca", "modele", "polecenie_code_cli", "katalog_tokenow_kont")
ETYKIETY_POL = {"model_domyslny": "Model domyślny", "model_wymuszony": "Model wymuszony"}


def _dane(u: Ustawienia) -> dict[str, Any]:
    dane = z.czytaj_obiekt_json(u, SCIEZKA)
    if not dane:
        raise BladAkcji("cel-niedozwolony", f"Brak pliku {SCIEZKA} w repozytorium konfiguracji albo jest pusty.")
    return dane


def _typy(dane: dict[str, Any]) -> list[str]:
    miejsca = dane.get("miejsca")
    return [t for t in miejsca if isinstance(t, str)] if isinstance(miejsca, dict) else []


def _modele(dane: dict[str, Any]) -> list[str]:
    modele = dane.get("modele")
    return [m for m in modele if isinstance(m, str)] if isinstance(modele, list) else []


def odczytaj_podagentow(u: Ustawienia) -> dict[str, Any]:
    """Stan pliku dla okna: wartości edytowalne, pola tylko do odczytu, typy, modele, granice liczb, opisy i znacznik wersji pliku (`baza`)."""
    dane = _dane(u)
    return {
        "sciezka": SCIEZKA, "baza": z.wersja_plikow(u, [SCIEZKA]), "typy": _typy(dane), "modele": _modele(dane),
        "model_domyslny": dict(dane.get("model_domyslny") or {}), "model_wymuszony": dict(dane.get("model_wymuszony") or {}),
        "liczby": {k: dane.get(k) for k in GRANICE if k in dane}, "granice": {k: list(v) for k, v in GRANICE.items()}, "opisy": OPISY,
        "tylko_do_odczytu": {k: dane[k] for k in TYLKO_DO_ODCZYTU if k in dane},
        "inne_klucze": sorted(k for k in dane if k not in GRANICE and k not in POLA_MODELI and k not in TYLKO_DO_ODCZYTU),
    }


def _sprawdz_modele(pole: str, wartosc: Any, typy: list[str], modele: list[str], wymagaj_wszystkich: bool) -> dict[str, str]:
    if not isinstance(wartosc, dict):
        raise BladAkcji("zle-zadanie", f"{ETYKIETY_POL[pole]} to obiekt: typ podagenta → model.")
    for typ, model in wartosc.items():
        if typ not in typy:
            raise BladAkcji("zle-zadanie", f"{ETYKIETY_POL[pole]}: nieznany typ podagenta {typ!r} (znane: {', '.join(typy)}).")
        if model not in modele:
            raise BladAkcji("zle-zadanie", f"{ETYKIETY_POL[pole]} typu {typ}: model spoza listy dozwolonych ({', '.join(modele)}).")
    if wymagaj_wszystkich and set(wartosc) != set(typy):
        raise BladAkcji("zle-zadanie", f"{ETYKIETY_POL[pole]} musi wskazywać model dla każdego typu: {', '.join(typy)}.")
    return {t: wartosc[t] for t in typy if t in wartosc}


def _sprawdz_liczbe(klucz: str, wartosc: Any) -> int:
    dolna, gorna = GRANICE[klucz]
    if isinstance(wartosc, bool) or not isinstance(wartosc, int) or not dolna <= wartosc <= gorna:
        raise BladAkcji("zle-zadanie", f"{klucz} to liczba całkowita od {dolna} do {gorna}.")
    return wartosc


def zbuduj_podagentow(k: Kontekst, u: Ustawienia, zadanie: dict[str, Any]) -> Zmiana:
    del k
    biezace = odczytaj_podagentow(u)
    if isinstance(zadanie.get("baza"), str) and zadanie["baza"] != biezace["baza"]:
        raise BladAkcji("cel-zmienil-sie", "Konfiguracja podagentów zmieniła się od chwili odczytu. Odśwież widok i powtórz zmianę.")
    for klucz in zadanie:
        if klucz in TYLKO_DO_ODCZYTU:
            raise BladAkcji("cel-niedozwolony", f"Pola {klucz} nie zmienia się w panelu: decyduje o koncie i poświadczeniach procesu podagenta.")
    stare = _dane(u)
    nowe = dict(stare)
    typy, modele = biezace["typy"], biezace["modele"]
    roznice: list[dict[str, Any]] = []
    for pole in POLA_MODELI:
        if pole not in zadanie:
            continue
        wartosc = _sprawdz_modele(pole, zadanie[pole], typy, modele, pole == "model_domyslny")
        poprzednie = dict(stare.get(pole) or {})
        if wartosc != poprzednie:
            roznice += [{"etykieta": f"{ETYKIETY_POL[pole]}: {t}", "bylo": poprzednie.get(t), "jest": wartosc.get(t)}
                        for t in typy if poprzednie.get(t) != wartosc.get(t)]
            nowe[pole] = wartosc
    for klucz in GRANICE:
        if klucz in zadanie and zadanie[klucz] != stare.get(klucz):
            nowe[klucz] = _sprawdz_liczbe(klucz, zadanie[klucz])
            roznice.append({"etykieta": OPISY[klucz].rstrip("."), "bylo": stare.get(klucz), "jest": nowe[klucz]})
    wymuszony, domyslny = nowe.get("model_wymuszony") or {}, nowe.get("model_domyslny") or {}
    for typ, model in wymuszony.items():
        if domyslny.get(typ) != model:
            raise BladAkcji("zle-zadanie", f"Typ {typ}: model domyślny ({domyslny.get(typ)}) musi być równy wymuszonemu ({model}), inaczej każde uruchomienie bez modelu zostałoby odrzucone.")
    pliki = {SCIEZKA: z.serializuj(nowe)} if nowe != stare else {}
    for s in pliki:
        z.sprawdz_sciezke("podagenci", s)
    ryzyko = {"poziom": "srednie", "powod": "modele i limity dotyczą każdego podagenta uruchamianego w tle na serwerze, od następnego uruchomienia."}
    uwagi = ["Serwer MCP danaco-agents czyta plik przy każdym uruchomieniu podagenta: zmiana działa od razu, bez składania miejsc.",
             "Drugi serwer dostaje zmianę po publikacji, osobnym krokiem wdrożenia."]
    return Zmiana("podagenci", IDENTYFIKATOR, pliki, [], roznice, ryzyko, serwery=list(z.SERWERY), uwagi=uwagi)


def miejsce_pobrania(u: Ustawienia) -> str | None:
    """Miejsce podagenta, którego akcja wdrożenia na drugim serwerze pobiera zmianę (akcja wdrożenia wymaga miejsca; jego złożenie nie zależy od tego pliku)."""
    try:
        dane = _dane(u)
    except BladAkcji:
        return None
    konta, wzorce = dane.get("konta") or [], dane.get("miejsca") or {}
    if not konta or not isinstance(wzorce, dict) or not wzorce:
        return None
    wzorzec = next(iter(wzorce.values()))
    konto = konta[0]
    return str(wzorzec).format(konto=(dane.get("przyrostki_miejsc") or {}).get(konto, konto))
