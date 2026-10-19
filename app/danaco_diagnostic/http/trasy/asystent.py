"""Trasy asystenta (`/api/asystent/*`): pytanie z odpowiedzią jako strumień zdarzeń, historia i zarządzanie rozmowami, załączniki, rozpoznawanie
i synteza mowy, ustawienia właściciela oraz instrukcja systemowa. Zmiany ustawień, rozmów i instrukcji trafiają do dziennika akcji."""

from collections.abc import Callable
from http import HTTPStatus
from typing import Any

from ...domeny.asystent.usluga import WZOR_ROZMOWY, przygotuj_zapytanie
from ...rdzen.dziennik import dziennik
from .. import limity
from ..bledy import BladAkcji
from ..limity import MAKS_TRESC_ASYSTENTA_B, MAKS_TRESC_B
from ..rejestr_tras import Sesja, Tresc, trasa
from ..zadanie import Odpowiedz, Strumien, Zadanie, odpowiedz_json

# Odczyt wymaga sesji, ale jej nie przedłuża; zmiana i pytanie przedłużają. Zmiany z kontrolą źródła strony i treścią JSON.
ODCZYT = {"sesja": Sesja.WYMAGANA_BEZ_PRZEDLUZENIA}
ZMIANA = {"sesja": Sesja.WYMAGANA, "zrodlo_strony": True, "zdarzenie": "asystent", "maks_tresci_b": MAKS_TRESC_B}
# Pliki i nagrania czyta sama trasa (typ treści inny niż JSON), w granicach limitów; odmowy źródła nie trafiają do dziennika.
BAJTY = {"sesja": Sesja.WYMAGANA, "zrodlo_strony": True, "tresc": Tresc.SUROWA}
ZDARZENIE_BLEDU = {"typ": "blad", "kod": "blad-asystenta", "komunikat": "Wystąpił nieoczekiwany błąd asystenta."}


@trasa("GET", "/api/asystent/stan", dowody=True, **ODCZYT)
def _asystent_stan(z: Zadanie) -> Odpowiedz:
    return odpowiedz_json(z.usluga.asystent.widok_stanu())


@trasa("GET", "/api/asystent/diagnoza", **ODCZYT)
def _asystent_diagnoza(z: Zadanie) -> Odpowiedz:
    """Diagnoza toru rozmowy (stan „Głos”): kontrole serwera bez modelu, w tym próbny start jednostki asystenta."""
    return odpowiedz_json(z.usluga.asystent.diagnoza())


@trasa("POST", "/api/asystent/zapytanie", **{**ZMIANA, "maks_tresci_b": MAKS_TRESC_ASYSTENTA_B})
def _asystent_zapytanie(z: Zadanie) -> Odpowiedz:
    """Odpowiedź asystenta jako strumień zdarzeń (text/event-stream); kończy się zdarzeniem `koniec` albo `blad`."""
    przebieg = z.usluga.asystent.rozpocznij(przygotuj_zapytanie(z.json()))
    zdarzenia = przebieg.zdarzenia()

    def zakoncz() -> None:
        # Zamknięcie strumienia od razu (np. po zerwaniu połączenia) zapisuje przerwaną odpowiedź w historii rozmowy.
        zdarzenia.close()
        przebieg.zakoncz()

    return Odpowiedz(HTTPStatus.OK, Strumien(zdarzenia, zakoncz, zdarzenie_bledu=ZDARZENIE_BLEDU), "text/event-stream; charset=utf-8")


@trasa("GET", "/api/asystent/rozmowa", **ODCZYT)
def _asystent_rozmowa(z: Zadanie) -> Odpowiedz:
    """Historia rozmowy do odtworzenia panelu po przeładowaniu strony; nieznany, zapomniany albo przeterminowany identyfikator daje `rozmowa: null`."""
    identyfikator = z.parametr("id")
    if not WZOR_ROZMOWY.match(identyfikator):
        raise BladAkcji("zle-zadanie", "Identyfikator rozmowy jest niepoprawny.")
    wiadomosci = z.usluga.asystent.historia(identyfikator)
    return odpowiedz_json({"ok": True, "rozmowa": identyfikator if wiadomosci is not None else None, "wiadomosci": wiadomosci or []})


@trasa("POST", "/api/asystent/zatrzymaj", **ZMIANA)
def _asystent_zatrzymaj(z: Zadanie) -> Odpowiedz:
    return odpowiedz_json({"ok": True, "zatrzymano": z.usluga.asystent.zatrzymaj()})


@trasa("POST", "/api/asystent/rozpoznaj", maks_tresci_b=limity.MAKS_NAGRANIA_ASYSTENTA_B, **BAJTY)
def _asystent_rozpoznaj(z: Zadanie) -> Odpowiedz:
    dlugosc = z.dlugosc_tresci()
    if dlugosc is None or not 0 < dlugosc <= limity.MAKS_NAGRANIA_ASYSTENTA_B:
        raise BladAkcji("zle-zadanie", "Nagranie jest puste albo za długie.")
    tekst, rozpoznawanie = z.usluga.asystent.mowa.rozpoznaj(z.czytaj_tresc(dlugosc))
    return odpowiedz_json({"ok": True, "tekst": tekst, "engine": rozpoznawanie})  # nazwa pola `engine` to kontrakt odpowiedzi (D-29)


@trasa("POST", "/api/asystent/plik", maks_tresci_b=limity.MAKS_ZALACZNIKA_ASYSTENTA_B, **BAJTY)
def _asystent_plik(z: Zadanie) -> Odpowiedz:
    """Plik dołączony do rozmowy (treść żądania to bajty pliku; nazwa i rozmowa w adresie): zapis w katalogu roboczym rozmowy."""
    dlugosc = z.dlugosc_tresci()
    if dlugosc is None or not 0 < dlugosc <= limity.MAKS_ZALACZNIKA_ASYSTENTA_B:
        za_duzy = dlugosc is not None and dlugosc > 0
        raise BladAkcji("zalacznik-za-duzy" if za_duzy else "zle-zadanie", "Plik jest pusty albo za duży.")
    nazwa, rozmowa = z.parametr("nazwa"), z.parametr("rozmowa") or None
    if not nazwa or (rozmowa is not None and not WZOR_ROZMOWY.match(rozmowa)):
        raise BladAkcji("zle-zadanie", "Brakuje nazwy pliku albo identyfikator rozmowy jest niepoprawny.")
    return odpowiedz_json({"ok": True, **z.usluga.asystent.dodaj_zalacznik(rozmowa, nazwa, z.czytaj_tresc(dlugosc))})


@trasa("POST", "/api/asystent/mowa", **{**ZMIANA, "maks_tresci_b": MAKS_TRESC_ASYSTENTA_B})
def _asystent_mowa(z: Zadanie) -> Odpowiedz:
    zadanie = z.json()
    # Bez tempa w żądaniu obowiązuje tempo z ustawień właściciela.
    tekst, glos, tempo = zadanie.get("tekst"), zadanie.get("glos", ""), zadanie.get("tempo")
    if not isinstance(tekst, str):
        raise BladAkcji("zle-zadanie", "Brakuje tekstu do przeczytania.")
    if not isinstance(glos, str) or (tempo is not None and (isinstance(tempo, bool) or not isinstance(tempo, (int, float)) or not 0.5 <= tempo <= 2.0)):
        raise BladAkcji("zle-zadanie", "Głos albo tempo mowy jest niepoprawne.")
    dzwiek, typ = z.usluga.asystent.mowa.syntezuj(tekst, glos, None if tempo is None else float(tempo))
    return Odpowiedz(HTTPStatus.OK, dzwiek, typ)


@trasa("GET", "/api/asystent/glosy", **ODCZYT)
def _asystent_glosy(z: Zadanie) -> Odpowiedz:
    return odpowiedz_json({"ok": True, **z.usluga.asystent.mowa.konfiguracja()})


# --- ustawienia asystenta: ustawienia właściciela, rozmowy i instrukcja systemowa ------------------------------------------------


def _dziennik_asystenta(z: Zadanie, akcja: str, cel: dict[str, Any], blad: BladAkcji | None) -> None:
    """Wpis o zmianie w oknie ustawień asystenta; instrukcja trafia do dziennika tylko jako skróty i rozmiar, rozmowy jako identyfikatory."""
    if blad is None:
        dziennik.akcja("info", akcja=akcja, cel=cel, zrodlo=z.zrodlo(), wynik="ok", zdarzenie="wykonanie")
    else:
        dziennik.akcja("ostrzezenie", akcja=akcja, cel=cel, zrodlo=z.zrodlo(), wynik="odmowa:" + blad.kod, zdarzenie="wykonanie", komunikat=blad.komunikat)


def _zmiana_asystenta(z: Zadanie, akcja: str, cel: dict[str, Any], dzialanie: Callable[[], Any]) -> Any:
    try:
        return dzialanie()
    except BladAkcji as blad:
        _dziennik_asystenta(z, akcja, cel, blad)
        raise


@trasa("GET", "/api/asystent/ustawienia", **ODCZYT)
def _asystent_ustawienia(z: Zadanie) -> Odpowiedz:
    return odpowiedz_json({"ok": True, **z.usluga.asystent.widok_ustawien()})


@trasa("POST", "/api/asystent/ustawienia", **{**ZMIANA, "zdarzenie": "asystent-ustawienia"})
def _asystent_ustawienia_zapisz(z: Zadanie) -> Odpowiedz:
    zmiany = z.json().get("ustawienia")
    cel = {"pola": sorted(str(k)[:40] for k in zmiany)[:20]} if isinstance(zmiany, dict) else {}
    nowe, roznice = _zmiana_asystenta(z, "asystent-ustawienia", cel, lambda: z.usluga.asystent.zmien_ustawienia(zmiany))
    if roznice:
        _dziennik_asystenta(z, "asystent-ustawienia", {"zmiany": roznice}, None)
    return odpowiedz_json({"ok": True, "ustawienia": nowe.slownik(), "zmienione": sorted(roznice)})


@trasa("GET", "/api/asystent/rozmowy", **ODCZYT)
def _asystent_rozmowy(z: Zadanie) -> Odpowiedz:
    return odpowiedz_json({"ok": True, "rozmowy": z.usluga.asystent.lista_rozmow()})


@trasa("POST", "/api/asystent/rozmowy/usun", **{**ZMIANA, "zdarzenie": "asystent-rozmowy"})
def _asystent_rozmowy_usun(z: Zadanie) -> Odpowiedz:
    """Usunięcie jednej rozmowy (`id`) albo wszystkich (`wszystkie: true`) razem z sesjami Code CLI i załącznikami."""
    zadanie = z.json()
    identyfikator, wszystkie = zadanie.get("id"), zadanie.get("wszystkie")
    if wszystkie is True and identyfikator is None:
        liczba = _zmiana_asystenta(z, "asystent-rozmowy-usun", {"wszystkie": True}, z.usluga.asystent.usun_wszystkie_rozmowy)
        _dziennik_asystenta(z, "asystent-rozmowy-usun", {"wszystkie": True, "liczba": liczba}, None)
        return odpowiedz_json({"ok": True, "usuniete": liczba})
    if wszystkie is not None or not isinstance(identyfikator, str) or not WZOR_ROZMOWY.match(identyfikator):
        raise BladAkcji("zle-zadanie", "Podaj identyfikator jednej rozmowy albo wybierz usunięcie wszystkich.")
    _zmiana_asystenta(z, "asystent-rozmowa-usun", {"rozmowa": identyfikator}, lambda: z.usluga.asystent.usun_rozmowe(identyfikator))
    _dziennik_asystenta(z, "asystent-rozmowa-usun", {"rozmowa": identyfikator}, None)
    return odpowiedz_json({"ok": True, "usuniete": 1})


@trasa("GET", "/api/asystent/instrukcja", **ODCZYT)
def _asystent_instrukcja(z: Zadanie) -> Odpowiedz:
    return odpowiedz_json({"ok": True, **z.usluga.asystent.instrukcja_wlasciciela.odczyt()})


@trasa("GET", "/api/asystent/instrukcja/wersja", **ODCZYT)
def _asystent_instrukcja_wersja(z: Zadanie) -> Odpowiedz:
    identyfikator = z.parametr("id")
    return odpowiedz_json({"ok": True, "id": identyfikator, "tekst": z.usluga.asystent.instrukcja_wlasciciela.tekst_wersji(identyfikator)})


@trasa("POST", "/api/asystent/instrukcja", **{**ZMIANA, "zdarzenie": "asystent-instrukcja", "maks_tresci_b": MAKS_TRESC_ASYSTENTA_B})
def _asystent_instrukcja_zapisz(z: Zadanie) -> Odpowiedz:
    """Nowa instrukcja systemowa asystenta (model z pełnymi uprawnieniami): sesja z aktywnością, źródło strony, pełna walidacja i zgodność wersji."""
    zadanie = z.json()
    instrukcja = z.usluga.asystent.instrukcja_wlasciciela
    odczyt, zmiana = _zmiana_asystenta(z, "asystent-instrukcja", {"wersja": str(zadanie.get("wersja"))[:16]}, lambda: instrukcja.zapisz(zadanie.get("tekst"), zadanie.get("wersja")))
    _dziennik_asystenta(z, "asystent-instrukcja", zmiana, None)
    return odpowiedz_json({"ok": True, **odczyt})


@trasa("POST", "/api/asystent/instrukcja/przywroc", **{**ZMIANA, "zdarzenie": "asystent-instrukcja"})
def _asystent_instrukcja_przywroc(z: Zadanie) -> Odpowiedz:
    """Przywrócenie poprzedniej wersji albo domyślnej (`id`: identyfikator wersji albo „domyslna”); obecna trafia do historii jak przy zapisie."""
    zadanie = z.json()
    instrukcja = z.usluga.asystent.instrukcja_wlasciciela
    identyfikator = zadanie.get("id")
    cel = {"przywroc": str(identyfikator)[:40]}
    odczyt, zmiana = _zmiana_asystenta(z, "asystent-instrukcja-przywroc", cel,
                                       lambda: instrukcja.zapisz(instrukcja.tekst_wersji(identyfikator if isinstance(identyfikator, str) else ""), zadanie.get("wersja")))
    _dziennik_asystenta(z, "asystent-instrukcja-przywroc", {**cel, **zmiana}, None)
    return odpowiedz_json({"ok": True, **odczyt})
