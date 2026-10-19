"""Trasy zarządzania serwerem: odczyty na żądanie (konta, zapora, dzienniki, witryny, dyski), szczegóły zadań zaplanowanych, porządek procesów
i sprawdzenie dostępu do serwera."""

from ...rdzen.dziennik import dziennik
from ..bledy import BladAkcji
from ..limity import MAKS_TRESC_B
from ..rejestr_tras import Sesja, trasa
from ..zadanie import Odpowiedz, Zadanie, odpowiedz_json
from .pomocnicze import serwer_z_tresci

# Odczyty: ważna sesja, ale odczyt jej nie przedłuża.
ODCZYT = {"sesja": Sesja.WYMAGANA_BEZ_PRZEDLUZENIA, "zrodlo_strony": True, "maks_tresci_b": MAKS_TRESC_B}


@trasa("POST", "/api/zadania/szczegoly", zdarzenie="zadania", **ODCZYT)
def _zadania_szczegoly(z: Zadanie) -> Odpowiedz:
    """Historia przebiegów i dziennik zadania na wskazanym serwerze; sam odczyt, więc nie przedłuża sesji."""
    zadanie = z.json()
    serwer, nazwa_zadania = zadanie.get("serwer"), zadanie.get("zadanie")
    if not isinstance(serwer, str) or not isinstance(nazwa_zadania, str):
        raise BladAkcji("zle-zadanie", "Żądanie musi zawierać serwer i zadanie.")
    return odpowiedz_json({"ok": True, **z.usluga.zadania_serwerow.szczegoly(serwer, nazwa_zadania)})


@trasa("POST", "/api/zarzadzanie/odczyt", zdarzenie="zarzadzanie", **ODCZYT)
def _zarzadzanie_odczyt(z: Zadanie) -> Odpowiedz:
    """Konta, zapora, dziennik systemowy, dziennik kontenera, witryny i dyski: odczyt wymaga sesji, ale jej nie przedłuża."""
    zadanie = z.json()
    serwer, odczyt, parametry = zadanie.get("serwer"), zadanie.get("odczyt"), zadanie.get("parametry")
    wynik = z.usluga.odczyty.odczytaj(serwer, odczyt, parametry)
    if odczyt == "pomiar-start":
        dziennik.akcja("info", akcja="pomiar-katalogu", serwer=serwer, cel={"sciezka": wynik.get("sciezka")}, zrodlo=z.zrodlo(), wynik="ok", zdarzenie="wykonanie")
    return odpowiedz_json({"ok": True, **wynik})


@trasa("POST", "/api/dostep/sprawdz", sesja=Sesja.WYMAGANA, zrodlo_strony=True, maks_tresci_b=MAKS_TRESC_B, zdarzenie="dostep")
def _dostep_sprawdz(z: Zadanie) -> Odpowiedz:
    serwer = serwer_z_tresci(z)
    return odpowiedz_json({"ok": True, "serwer": serwer, "dostep": z.usluga.akcje.sprawdz_dostep(serwer)})


@trasa("POST", "/api/procesy/porzadek", zdarzenie="porzadek", **ODCZYT)
def _porzadek_procesow(z: Zadanie) -> Odpowiedz:
    """Grupy procesów z powiązaniem z sesjami wskazanego serwera; sam odczyt, więc nie przedłuża sesji logowania."""
    return odpowiedz_json({"ok": True, **z.usluga.akcje.porzadek_serwera(serwer_z_tresci(z))})
