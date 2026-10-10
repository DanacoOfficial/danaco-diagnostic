"""Strefy środowisk (maszyny wirtualne): stan z pośrednika stref i zatrzymanie gniazda.

Rozmowa z pośrednikiem idzie jego protokołem (`srodowiska.protokol.Polaczenie`) przez gniazdo uniksowe; rolę
usługi (administrator) ustala pośrednik z konta procesu, więc nie przekazujemy żadnych poświadczeń.
"""

import sys
from typing import Any

from .kontekst import BladZrodla, Kontekst, bezpiecznie, czas_trwania, iso, zakoncz_zdanie
from .ustawienia import Ustawienia

BRAK_STREF = "Na tym serwerze nie ma maszyn wirtualnych (brak stref środowisk)."
MASZYNA_BEZ_SESJI = (
    "Maszyna działa, choć nie jest przypisana do żadnej sesji — prawdopodobnie została po nieudanym zamknięciu sesji. "
    "Przycisk na tej stronie jej nie zatrzyma, bo usługa maszyn wirtualnych kończy tylko sesje. Wyłączy ją ponowne "
    "uruchomienie usługi danaco-srodowiska, które wykonuje administrator serwera."
)
IDENTYFIKATOR_ZADANIA = "danaco-diagnostic"
LIMIT_STANU_S = 8.0
LIMIT_ZATRZYMANIA_S = 120.0
MAKS_START_S = 900
DOMYSLNA_BEZCZYNNOSC_S = 1800
DOMYSLNA_SESJA_MAKS_S = 14400
ZAPAS_STRAZNIKA_S = 120


class BladMaszyn(BladZrodla):
    """Pośrednik stref odmówił albo nie odpowiada."""


def _moduly(ustawienia: Ustawienia) -> tuple[Any, Any]:
    kod = ustawienia.srodowiska_kod
    if kod is None:
        raise BladMaszyn(BRAK_STREF)
    if str(kod) not in sys.path:
        sys.path.insert(0, str(kod))
    try:
        from srodowiska.konfiguracja import wczytaj
        from srodowiska.protokol import Polaczenie
    except ImportError as blad:
        raise BladMaszyn("Nie udało się wczytać kodu usługi maszyn wirtualnych.") from blad
    return wczytaj(), Polaczenie


def katalogi_stref(ustawienia: Ustawienia) -> dict[str, str]:
    """Katalog każdej strefy z konfiguracji usługi maszyn (wzorzec, sesje, migawki); pusty słownik, gdy konfiguracji nie da się wczytać."""
    try:
        konfiguracja, _ = _moduly(ustawienia)
    except (BladMaszyn, OSError, ValueError, KeyError):
        return {}
    return {str(nazwa): str(strefa.katalog) for nazwa, strefa in getattr(konfiguracja, "strefy", {}).items()}


def zapytaj(ustawienia: Ustawienia, naglowek: dict[str, Any], czas_s: float) -> Any:
    konfiguracja, polaczenie_klasa = _moduly(ustawienia)
    try:
        polaczenie = polaczenie_klasa(str(konfiguracja.gniazdo), czas_s)
    except FileNotFoundError as blad:
        raise BladMaszyn("Usługa maszyn wirtualnych (danaco-srodowiska) nie działa.") from blad
    except PermissionError as blad:
        raise BladMaszyn("Brak dostępu do gniazda usługi maszyn wirtualnych.") from blad
    except (ConnectionRefusedError, TimeoutError, OSError) as blad:
        raise BladMaszyn("Usługa maszyn wirtualnych nie odpowiada.") from blad
    try:
        polaczenie.wyslij({**naglowek, "zadanie": IDENTYFIKATOR_ZADANIA})
        for ramka in polaczenie.ramki():
            if ramka.get("typ") == "koniec":
                if ramka.get("ok"):
                    return ramka.get("wynik")
                raise BladMaszyn(str(ramka.get("blad") or "Usługa maszyn wirtualnych odmówiła wykonania operacji."))
    except (TimeoutError, OSError, ValueError) as blad:
        raise BladMaszyn("Usługa maszyn wirtualnych nie odpowiedziała w wyznaczonym czasie.") from blad
    finally:
        polaczenie.zamknij()
    raise BladMaszyn("Połączenie z usługą maszyn wirtualnych zostało przerwane.")


def _limity_roli(ustawienia: Ustawienia, rola: str | None) -> tuple[int, int]:
    try:
        konfiguracja, _ = _moduly(ustawienia)
        wpis = konfiguracja.role.get(rola or "")
        if wpis is not None:
            return wpis.bezczynnosc_s, wpis.sesja_maks_s
    except (BladMaszyn, OSError, ValueError):
        pass
    return DOMYSLNA_BEZCZYNNOSC_S, DOMYSLNA_SESJA_MAKS_S


def _ocen_maszyne(ustawienia: Ustawienia, dziala: bool, sesja: dict[str, Any] | None) -> tuple[str, str | None]:
    """(stan, powód podejrzenia zawieszenia) z działania maszyny i danych sesji."""
    if sesja is None:
        if dziala:
            return "dziala", MASZYNA_BEZ_SESJI
        return "zatrzymana", None
    trwa, bezczynna = int(sesja.get("trwa_s") or 0), int(sesja.get("bezczynna_s") or 0)
    limit_bezczynnosci, limit_sesji = _limity_roli(ustawienia, sesja.get("rola"))
    if not sesja.get("gotowa"):
        if trwa > MAKS_START_S:
            return "uruchamia", f"Maszyna uruchamia się już {czas_trwania(trwa)}, choć zwykle trwa to kilkanaście sekund — mogła się zawiesić."
        return "uruchamia", None
    if not dziala:
        return "zatrzymana", "Sesja jest nadal otwarta, ale maszyna już nie działa. Zakończ sesję, żeby zwolnić gniazdo."
    if bezczynna > limit_bezczynnosci + ZAPAS_STRAZNIKA_S:
        return "dziala", (
            f"Nikt nie korzysta z maszyny od {czas_trwania(bezczynna)}, a sesja powinna zostać zamknięta automatycznie po "
            f"{czas_trwania(limit_bezczynnosci)} bezczynności. Automatyczne zamykanie mogło nie zadziałać."
        )
    if trwa > limit_sesji + ZAPAS_STRAZNIKA_S:
        return "dziala", (
            zakoncz_zdanie(f"Sesja trwa już {czas_trwania(trwa)}, a powinna zostać zamknięta automatycznie po {czas_trwania(limit_sesji)}")
            + " Automatyczne zamykanie mogło nie zadziałać."
        )
    return "dziala", None


def opisz_strefe(ustawienia: Ustawienia, teraz: float, opis: dict[str, Any]) -> dict[str, Any]:
    sesje = {int(s["gniazdo"]): s for s in opis.get("sesje") or []}
    maszyny = []
    for numer in range(1, int(opis.get("gniazda") or 0) + 1):
        sesja = sesje.get(numer)
        dziala = (opis.get("maszyny") or {}).get(str(numer)) == "działa"
        stan, podejrzenie = _ocen_maszyne(ustawienia, dziala, sesja)
        maszyny.append({
            "gniazdo": numer,
            "stan": stan,
            "sesja": sesja.get("zadanie") if sesja else None,
            "wlasciciel": sesja.get("konto") if sesja else None,
            "rola": sesja.get("rola") if sesja else None,
            "od": iso(teraz - int(sesja["trwa_s"])) if sesja and sesja.get("trwa_s") is not None else None,
            "podejrzenie_zawieszenia": podejrzenie is not None,
            "powod_podejrzenia": podejrzenie,
            "trwa_s": sesja.get("trwa_s") if sesja else None,
            "bezczynna_s": sesja.get("bezczynna_s") if sesja else None,
            "akcje": ["zatrzymaj-maszyne"] if sesja is not None else [],
        })
    return {
        "strefa": opis["strefa"], "gniazda": opis.get("gniazda"), "wolne_gb": opis.get("wolne_gb"),
        "kolejka": len(opis.get("kolejka") or []), "maszyny": maszyny,
    }


def zbierz(k: Kontekst) -> dict[str, Any]:
    if k.ustawienia.srodowiska_kod is None:
        return {"dostepne": True, "powod": None, "strefy": []}

    def odczyt() -> dict[str, Any]:
        strefy = zapytaj(k.ustawienia, {"op": "strefy"}, LIMIT_STANU_S)
        teraz = k.teraz_unix()
        katalogi = katalogi_stref(k.ustawienia)
        return {
            "dostepne": True, "powod": None,
            "strefy": [{**opisz_strefe(k.ustawienia, teraz, opis), "katalog": katalogi.get(nazwa)} for nazwa, opis in sorted(strefy.items())],
        }

    wynik = bezpiecznie("maszyny", "Nie udało się odczytać stanu maszyn wirtualnych.", odczyt)
    if wynik.get("dostepne") is False:
        wynik["strefy"] = []
    return wynik


def zatrzymaj(k: Kontekst, strefa: str, gniazdo: int) -> dict[str, Any]:
    """Wymusza koniec sesji w gnieździe strefy (zatrzymanie maszyny i usunięcie jej warstwy).

    Pośrednik kończy wyłącznie sesje: dla gniazda bez sesji odpowiada `{"sesja": null}` i niczego nie zatrzymuje,
    więc taka odpowiedź jest błędem, a nie sukcesem. Gniazdo 0 pośrednik rozumie jako „dowolne” i zakończyłby
    jedyną sesję strefy, nawet w innym gnieździe — dlatego numer musi być dodatni.
    """
    if gniazdo < 1:
        raise BladMaszyn("Numer gniazda maszyny musi być liczbą dodatnią.")
    odpowiedz = zapytaj(
        k.ustawienia, {"op": "koniec", "strefa": strefa, "wymus": True, "gniazdo": gniazdo}, LIMIT_ZATRZYMANIA_S,
    )
    if isinstance(odpowiedz, dict) and odpowiedz.get("zakonczono"):
        return odpowiedz
    if isinstance(odpowiedz, dict) and "sesja" in odpowiedz:
        raise BladMaszyn(
            f"W gnieździe {gniazdo} strefy {strefa} nie ma sesji, więc usługa maszyn wirtualnych niczego nie zatrzymała. "
            "Odśwież stronę i sprawdź stan maszyny."
        )
    raise BladMaszyn("Usługa maszyn wirtualnych nie potwierdziła zatrzymania maszyny. Odśwież stronę i sprawdź stan maszyny.")


def odczytaj_strefy(k: Kontekst) -> dict[str, Any]:
    """Surowy opis stref z pośrednika (walidacja akcji); BladMaszyn, gdy usługa nie odpowiada."""
    return zapytaj(k.ustawienia, {"op": "strefy"}, LIMIT_STANU_S)
