# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Strefy środowisk (maszyny wirtualne): stan z brokera stref i zatrzymanie gniazda.

Rozmowa z brokerem idzie jego protokołem (`vm_broker.protocol.Connection`) przez gniazdo uniksowe; rolę
usługi (administrator) ustala broker z konta procesu, więc nie przekazujemy żadnych poświadczeń.
"""

import re
import sys
import threading
from collections.abc import Callable
from typing import Any, BinaryIO

from .context import BladZrodla, Kontekst, bezpiecznie, czas_trwania, iso, zakoncz_zdanie
from .settings import Ustawienia

BRAK_STREF = "Na tym serwerze nie ma maszyn wirtualnych (brak stref środowisk)."
MASZYNA_BEZ_SESJI = (
    "Maszyna działa, choć nie jest przypisana do żadnej sesji — prawdopodobnie została po nieudanym zamknięciu sesji. "
    "Przycisk na tej stronie jej nie zatrzyma, bo usługa maszyn wirtualnych kończy tylko sesje. Wyłączy ją ponowne "
    "uruchomienie usługi danaco-srodowiska (po zmianie nazw także danaco-vm-broker), które wykonuje administrator serwera."
)
IDENTYFIKATOR_ZADANIA = "danaco-diagnostic"
IDENTYFIKATOR_ZATRZYMANIA = "danaco-diagnostic-zatrzymanie"
WZOR_STREFY = re.compile(r"^[a-z][a-z0-9-]{0,30}$")
MAKS_NUMER_GNIAZDA = 99
LIMIT_STANU_S = 8.0
LIMIT_ZATRZYMANIA_S = 120.0
LIMIT_STARTU_S = 960.0
LIMIT_POBIERANIA_S = 3600.0
CZEKANIE_NA_GNIAZDO_S = 2
MAKS_SCIEZEK_WYNIKOW = 20
MAKS_DLUGOSC_SCIEZKI_WYNIKOW = 200
ZAKAZANE_ZNAKI_SCIEZKI = re.compile(r"[\x00-\x1f'\"`$\\;&|<>]")
MAKS_START_S = 900
DOMYSLNA_BEZCZYNNOSC_S = 1800
DOMYSLNA_SESJA_MAKS_S = 14400
ZAPAS_AUTOMATYCZNEGO_ZAMYKANIA_S = 120


class BladMaszyn(BladZrodla):
    """Broker stref odmówił albo nie odpowiada."""


def _moduly(ustawienia: Ustawienia) -> tuple[Any, Any]:
    kod = ustawienia.srodowiska_kod
    if kod is None:
        raise BladMaszyn(BRAK_STREF)
    if str(kod) not in sys.path:
        sys.path.insert(0, str(kod))
    try:
        from vm_broker.configuration import load
        from vm_broker.protocol import Connection
    except ImportError as blad:
        raise BladMaszyn("Nie udało się wczytać kodu usługi maszyn wirtualnych.") from blad
    return load(), Connection


def katalogi_stref(ustawienia: Ustawienia) -> dict[str, str]:
    """Katalog każdej strefy z konfiguracji usługi maszyn (wzorzec, sesje, migawki); pusty słownik, gdy konfiguracji nie da się wczytać."""
    try:
        konfiguracja, _ = _moduly(ustawienia)
    except (BladMaszyn, OSError, ValueError, KeyError):
        return {}
    return {str(nazwa): str(strefa.directory) for nazwa, strefa in getattr(konfiguracja, "pools", {}).items()}


def zapytaj(ustawienia: Ustawienia, naglowek: dict[str, Any], czas_s: float, cel: BinaryIO | None = None,
            zadanie: str = IDENTYFIKATOR_ZADANIA) -> Any:
    """Jedno żądanie do brokera; dane odpowiedzi (archiwum wyników) trafiają do `cel`."""
    konfiguracja, polaczenie_klasa = _moduly(ustawienia)
    try:
        polaczenie = polaczenie_klasa(str(konfiguracja.socket_path), czas_s)
    except FileNotFoundError as blad:
        raise BladMaszyn("Usługa maszyn wirtualnych (danaco-srodowiska albo danaco-vm-broker) nie działa.") from blad
    except PermissionError as blad:
        raise BladMaszyn("Brak dostępu do gniazda usługi maszyn wirtualnych.") from blad
    except (ConnectionRefusedError, TimeoutError, OSError) as blad:
        raise BladMaszyn("Usługa maszyn wirtualnych nie odpowiada.") from blad
    blad_protokolu = getattr(sys.modules.get(polaczenie_klasa.__module__), "ProtocolError", ())
    try:
        polaczenie.send({**naglowek, "zadanie": zadanie})
        for ramka in polaczenie.frames() if cel is None else polaczenie.frames(target=cel):
            if ramka.get("typ") == "koniec":
                if ramka.get("ok"):
                    return ramka.get("wynik")
                raise BladMaszyn(str(ramka.get("blad") or "Usługa maszyn wirtualnych odmówiła wykonania operacji."))
    except (TimeoutError, OSError, ValueError) as blad:
        raise BladMaszyn("Usługa maszyn wirtualnych nie odpowiedziała w wyznaczonym czasie.") from blad
    except blad_protokolu as blad:
        raise BladMaszyn("Usługa maszyn wirtualnych przerwała odpowiedź. Spróbuj jeszcze raz.") from blad
    finally:
        polaczenie.close()
    raise BladMaszyn("Połączenie z usługą maszyn wirtualnych zostało przerwane.")


def limity_roli(ustawienia: Ustawienia, rola: str | None) -> tuple[int, int]:
    try:
        konfiguracja, _ = _moduly(ustawienia)
        wpis = konfiguracja.role.get(rola or "")
        if wpis is not None:
            return wpis.idle_s, wpis.session_max_s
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
    limit_bezczynnosci, limit_sesji = limity_roli(ustawienia, sesja.get("rola"))
    if not sesja.get("gotowa"):
        if trwa > MAKS_START_S:
            return "uruchamia", f"Maszyna uruchamia się już {czas_trwania(trwa)}, choć zwykle trwa to kilkanaście sekund — mogła się zawiesić."
        return "uruchamia", None
    if not dziala:
        return "zatrzymana", "Sesja jest nadal otwarta, ale maszyna już nie działa. Zakończ sesję, żeby zwolnić gniazdo."
    if bezczynna > limit_bezczynnosci + ZAPAS_AUTOMATYCZNEGO_ZAMYKANIA_S:
        return "dziala", (
            f"Nikt nie korzysta z maszyny od {czas_trwania(bezczynna)}, a sesja powinna zostać zamknięta automatycznie po "
            f"{czas_trwania(limit_bezczynnosci)} bezczynności. Automatyczne zamykanie mogło nie zadziałać."
        )
    if trwa > limit_sesji + ZAPAS_AUTOMATYCZNEGO_ZAMYKANIA_S:
        return "dziala", (
            zakoncz_zdanie(f"Sesja trwa już {czas_trwania(trwa)}, a powinna zostać zamknięta automatycznie po {czas_trwania(limit_sesji)}")
            + " Automatyczne zamykanie mogło nie zadziałać."
        )
    return "dziala", None


def _uruchomiona_stad(sesja: dict[str, Any] | None) -> bool:
    """Sesję uruchomioną z tej strony rozpoznaje identyfikator zadania; tylko jej wyniki usługa może pobrać od brokera."""
    return sesja is not None and sesja.get("zadanie") == IDENTYFIKATOR_ZADANIA


def opisz_strefe(ustawienia: Ustawienia, teraz: float, opis: dict[str, Any]) -> dict[str, Any]:
    sesje = {int(s["gniazdo"]): s for s in opis.get("sesje") or []}
    maszyny = []
    zajete = 0
    for numer in range(1, int(opis.get("gniazda") or 0) + 1):
        sesja = sesje.get(numer)
        dziala = (opis.get("maszyny") or {}).get(str(numer)) == "działa"
        zajete += 1 if sesja is not None or dziala else 0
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
            "uruchomiona_stad": _uruchomiona_stad(sesja),
            "mozna_pobrac_wyniki": _uruchomiona_stad(sesja) and bool(sesja.get("gotowa")) and dziala,
        })
    wolne = max(0, int(opis.get("gniazda") or 0) - zajete)
    wlasna = any(_uruchomiona_stad(s) for s in sesje.values())
    return {
        "strefa": opis["strefa"], "gniazda": opis.get("gniazda"), "wolne_gb": opis.get("wolne_gb"),
        "kolejka": len(opis.get("kolejka") or []), "wolne_gniazda": wolne,
        "akcje": ["uruchom-maszyne"] if wolne and not wlasna else [], "maszyny": maszyny,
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

    Broker kończy wyłącznie sesje: dla gniazda bez sesji odpowiada `{"sesja": null}` i niczego nie zatrzymuje,
    więc taka odpowiedź jest błędem, a nie sukcesem. Gniazdo 0 broker rozumie jako „dowolne” i zakończyłby
    jedyną sesję strefy, nawet w innym gnieździe — dlatego numer musi być dodatni. Broker najpierw kończy sesję pytającego
    właściciela, bez względu na gniazdo, więc zatrzymanie idzie pod osobnym identyfikatorem zadania: inaczej prośba o cudze
    gniazdo zatrzymałaby maszynę uruchomioną z tej strony.
    """
    if gniazdo < 1:
        raise BladMaszyn("Numer gniazda maszyny musi być liczbą dodatnią.")
    odpowiedz = zapytaj(
        k.ustawienia, {"op": "koniec", "strefa": strefa, "wymus": True, "gniazdo": gniazdo}, LIMIT_ZATRZYMANIA_S, zadanie=IDENTYFIKATOR_ZATRZYMANIA,
    )
    if isinstance(odpowiedz, dict) and odpowiedz.get("zakonczono") and odpowiedz.get("gniazdo") == gniazdo:
        return odpowiedz
    if isinstance(odpowiedz, dict) and "sesja" in odpowiedz:
        raise BladMaszyn(
            f"W gnieździe {gniazdo} strefy {strefa} nie ma sesji, więc usługa maszyn wirtualnych niczego nie zatrzymała. "
            "Odśwież stronę i sprawdź stan maszyny."
        )
    raise BladMaszyn("Usługa maszyn wirtualnych nie potwierdziła zatrzymania maszyny. Odśwież stronę i sprawdź stan maszyny.")


def odczytaj_strefy(k: Kontekst) -> dict[str, Any]:
    """Surowy opis stref z brokera (walidacja akcji); BladMaszyn, gdy usługa nie odpowiada."""
    return zapytaj(k.ustawienia, {"op": "strefy"}, LIMIT_STANU_S)


def uruchom(k: Kontekst, strefa: str) -> dict[str, Any]:
    """Zakłada sesję w wolnym gnieździe strefy (maszyna startuje z czystego wzorca) i czeka, aż będzie gotowa.

    Broker nie dopuszcza kolejki dłuższej niż `CZEKANIE_NA_GNIAZDO_S`: gdy strefa jest zajęta, odpowiada odmową zamiast czekać.
    """
    odpowiedz = zapytaj(
        k.ustawienia, {"op": "start", "strefa": strefa, "tryb": "praca", "czekaj_s": CZEKANIE_NA_GNIAZDO_S}, LIMIT_STARTU_S,
    )
    sesja = odpowiedz.get("sesja") if isinstance(odpowiedz, dict) else None
    if isinstance(sesja, dict) and sesja.get("gotowa") and isinstance(sesja.get("gniazdo"), int):
        return odpowiedz
    raise BladMaszyn("Usługa maszyn wirtualnych nie potwierdziła, że maszyna jest gotowa. Odśwież stronę i sprawdź stan maszyn.")


def sciezki_wynikow(surowe: Any) -> list[str]:
    """Ścieżki wyników z żądania strony: lista niepustych tekstów bez `..` i znaków powłoki. Ścieżki bezwzględne przechodzą, bo strefa
    Android przyjmuje je w dozwolonych katalogach urządzenia; resztę zasad (katalog pracy, prefiksy) sprawdza broker strefy."""
    if not isinstance(surowe, list) or not 1 <= len(surowe) <= MAKS_SCIEZEK_WYNIKOW:
        raise BladMaszyn(f"Podaj od 1 do {MAKS_SCIEZEK_WYNIKOW} ścieżek, po jednej w wierszu.")
    wynik: list[str] = []
    for tekst in surowe:
        sciezka = tekst.strip() if isinstance(tekst, str) else ""
        if not sciezka or len(sciezka) > MAKS_DLUGOSC_SCIEZKI_WYNIKOW or ZAKAZANE_ZNAKI_SCIEZKI.search(sciezka) or ".." in sciezka.split("/"):
            raise BladMaszyn(f"Ścieżka „{sciezka[:60]}” jest niepoprawna: nie może być pusta, zawierać znaków specjalnych ani wychodzić poza katalog pracy.")
        if sciezka not in wynik:
            wynik.append(sciezka)
    return wynik


def pobierz_wyniki(k: Kontekst, strefa: str, sciezki: list[str], archiwum: BinaryIO) -> dict[str, Any]:
    """Pobiera wskazane ścieżki z maszyny uruchomionej z tej strony do archiwum tar.gz zapisanego w `archiwum`."""
    odpowiedz = zapytaj(k.ustawienia, {"op": "pobierz", "strefa": strefa, "sciezki": sciezki}, LIMIT_POBIERANIA_S, cel=archiwum)
    if not isinstance(odpowiedz, dict) or not isinstance(odpowiedz.get("bajtow"), int):
        raise BladMaszyn("Usługa maszyn wirtualnych nie potwierdziła pobrania wyników. Sprawdź stan maszyny i spróbuj jeszcze raz.")
    return odpowiedz


class StartyMaszyn:
    """Uruchomienia maszyn w tle, po jednym naraz na strefę.

    Start trwa od kilkunastu sekund do kilku minut (Windows ponad pięć), więc odpowiedź strony nie czeka na jego koniec: postęp widać
    na liście maszyn jako stan „uruchamia się”, a wynik zapisuje praca wykonana w tle.
    """

    def __init__(self) -> None:
        self._blokada = threading.Lock()
        self._watki: dict[str, threading.Thread] = {}

    def trwa(self, strefa: str) -> bool:
        with self._blokada:
            watek = self._watki.get(strefa)
            return watek is not None and watek.is_alive()

    def rozpocznij(self, strefa: str, praca: Callable[[], None]) -> threading.Thread:
        with self._blokada:
            watek = self._watki.get(strefa)
            if watek is not None and watek.is_alive():
                raise BladMaszyn(f"Uruchamianie maszyny w strefie {strefa} już trwa. Poczekaj, aż się skończy.")
            watek = threading.Thread(target=praca, name=f"start-maszyny-{strefa}", daemon=True)
            self._watki[strefa] = watek
            watek.start()
            return watek
