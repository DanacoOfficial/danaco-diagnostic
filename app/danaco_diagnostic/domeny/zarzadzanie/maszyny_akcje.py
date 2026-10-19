"""Akcje na maszynach wirtualnych środowisk kodu: zatrzymanie maszyny (`zatrzymaj-maszyne`) i uruchomienie czystej maszyny w strefie (`uruchom-maszyne`).

Moduł akcji w protokole `ModulAkcji` (`akcje/rejestr.py`). Stan stref i same polecenia na maszynach to zbieracz `zbieracze/maszyny.py`; ten moduł
sprawdza, czy akcja ma sens w chwili wykonania, opisuje skutki dla okna potwierdzenia i zleca zbieraczowi działanie. Start maszyny trwa od kilkunastu
sekund do kilku minut, więc idzie w tle (`StartyMaszyn` z kontekstu akcji pilnuje, żeby w jednej strefie trwał jeden start), a wynik trafia do dziennika
akcji z wątku w tle. `StartyMaszyn`, zapis do dziennika i fabrykę kontekstu wstrzykuje `Akcje` (`k.wspolpracownicy`, B.1 reguła 2).
"""

from functools import partial
from typing import Any

from ...rdzen.kontekst import BladZrodla, Kontekst, czas_trwania, zakoncz_zdanie
from ...rdzen.opis_akcji import OpisAkcji
from ...uwierzytelnianie import BladAkcji
from ...ustawienia import Ustawienia
from ...zbieracze import maszyny
from ...zbieracze.uslugi import ETYKIETY_STANU

ZATRZYMAJ = "zatrzymaj-maszyne"
URUCHOM = "uruchom-maszyne"
AKCJE = (ZATRZYMAJ, URUCHOM)
WZOR_STREFY = maszyny.WZOR_STREFY
# Nazwa roli w konfiguracji maszyn (spoza repozytorium), z której pochodzą limity pokazywane w oknie startu; to nie jest konto systemowe (P3, tabela 2).
ROLA_LIMITOW = "admin"


def _cel_maszyna(cel: Any) -> dict[str, Any]:
    if not isinstance(cel, dict) or set(cel) != {"strefa", "gniazdo"}:
        raise BladAkcji("zle-zadanie", "Maszynę trzeba wskazać strefą i numerem gniazda.")
    strefa, gniazdo = cel["strefa"], cel["gniazdo"]
    if not isinstance(strefa, str) or not WZOR_STREFY.fullmatch(strefa):
        raise BladAkcji("zle-zadanie", "Nazwa strefy maszyn jest niepoprawna.")
    if isinstance(gniazdo, bool) or not isinstance(gniazdo, int) or not 1 <= gniazdo <= maszyny.MAKS_NUMER_GNIAZDA:
        raise BladAkcji("zle-zadanie", "Numer gniazda maszyny jest niepoprawny.")
    return {"strefa": strefa, "gniazdo": gniazdo}


def _cel_strefa(cel: Any) -> dict[str, Any]:
    if not isinstance(cel, dict) or set(cel) != {"strefa"}:
        raise BladAkcji("zle-zadanie", "Strefę maszyn trzeba wskazać nazwą (strefa).")
    if not isinstance(cel["strefa"], str) or not WZOR_STREFY.fullmatch(cel["strefa"]):
        raise BladAkcji("zle-zadanie", "Nazwa strefy maszyn jest niepoprawna.")
    return {"strefa": cel["strefa"]}


def waliduj_cel(akcja: str, cel: Any) -> dict[str, Any]:
    return (_cel_maszyna if akcja == ZATRZYMAJ else _cel_strefa)(cel)


def _maszyna(k: Kontekst, u: Ustawienia, strefa: str, gniazdo: int) -> dict[str, Any]:
    if u.srodowiska_kod is None:
        raise BladAkcji("cel-niedozwolony", maszyny.BRAK_STREF)
    strefy = maszyny.odczytaj_strefy(k)
    opis = strefy.get(strefa)
    if opis is None:
        raise BladAkcji("cel-niedozwolony", f"Nie ma strefy maszyn o nazwie {strefa}.")
    if gniazdo > int(opis.get("gniazda") or 0):
        raise BladAkcji("cel-niedozwolony", f"Strefa {strefa} nie ma gniazda numer {gniazdo}.")
    wpis = maszyny.opisz_strefe(u, k.teraz_unix(), opis)["maszyny"][gniazdo - 1]
    if wpis["stan"] == "zatrzymana" and wpis["sesja"] is None:
        raise BladAkcji("cel-niedozwolony", "Ta maszyna już jest zatrzymana.")
    if ZATRZYMAJ not in wpis.get("akcje", []):
        raise BladAkcji("cel-niedozwolony", wpis.get("powod_podejrzenia") or "Tej maszyny nie da się zatrzymać z tej strony.")
    return wpis


def _przygotuj_maszyne(k: Kontekst, u: Ustawienia, cel: dict[str, Any]) -> OpisAkcji:
    wpis = _maszyna(k, u, cel["strefa"], cel["gniazdo"])
    ostrzezenia = [
        (
            "Maszyna zostanie wyłączona, a jej sesja zakończona. Wszystko, co jest w maszynie (pliki, uruchomione programy), przepadnie — "
            "maszyny są jednorazowe."
        )
    ]
    if wpis["sesja"] is not None:
        ostrzezenia.append(zakoncz_zdanie(f"Sesja należy do konta {wpis['wlasciciel']} (zadanie {wpis['sesja']}) i trwa od {czas_trwania(wpis['trwa_s'] or 0)}"))
    ostrzezenia.append(
        "Wyniki pracy możesz jeszcze pobrać z karty maszyny (przycisk „Pobierz wyniki”). Po zatrzymaniu nie będzie to możliwe."
        if wpis["mozna_pobrac_wyniki"] else
        "Wyniki z tej maszyny może pobrać tylko właściciel jej sesji, poleceniem danaco-srodowisko "
        f"{cel['strefa']} pobierz <ścieżki> --do <katalog>. Zrób to przed zatrzymaniem."
    )
    szczegoly = [("Strefa", cel["strefa"]), ("Gniazdo", str(cel["gniazdo"])), ("Stan", ETYKIETY_STANU.get(wpis["stan"], wpis["stan"]))]
    if wpis["powod_podejrzenia"]:
        szczegoly.append(("Dlaczego na liście", wpis["powod_podejrzenia"]))
    if wpis["bezczynna_s"] is not None:
        szczegoly.append(("Bezczynna od", czas_trwania(wpis["bezczynna_s"])))
    ryzyko, powod = ("niskie", "maszyna wygląda na zawieszoną albo porzuconą.") if wpis["podejrzenie_zawieszenia"] else (
        "srednie", "ktoś może w tej maszynie właśnie pracować — jego praca zostanie przerwana.")
    return OpisAkcji(
        f"Zatrzymać maszynę wirtualną {cel['strefa']} (gniazdo {cel['gniazdo']}) na serwerze {u.serwer}?",
        ostrzezenia, ryzyko, powod, "nie",
        "Danych z maszyny nie da się odzyskać. Nową, czystą maszynę można uruchomić w dowolnej chwili.", szczegoly,
    )


def _zatrzymaj_maszyne(k: Kontekst, u: Ustawienia, cel: dict[str, Any]) -> dict[str, Any]:
    _maszyna(k, u, cel["strefa"], cel["gniazdo"])
    # Zgodność gniazda w odpowiedzi sprawdza `maszyny.zatrzymaj` (inne gniazdo to u niego błąd), więc tu nie ma drugiego sprawdzenia.
    maszyny.zatrzymaj(k, cel["strefa"], cel["gniazdo"])
    return {
        "komunikat": f"Maszyna {cel['strefa']} (gniazdo {cel['gniazdo']}) została zatrzymana, a jej sesja zakończona.",
        "szczegoly": {"strefa": cel["strefa"], "gniazdo": cel["gniazdo"]},
    }


def _strefa_do_startu(k: Kontekst, u: Ustawienia, strefa: str) -> dict[str, Any]:
    if u.srodowiska_kod is None:
        raise BladAkcji("cel-niedozwolony", maszyny.BRAK_STREF)
    opis = maszyny.odczytaj_strefy(k).get(strefa)
    if opis is None:
        raise BladAkcji("cel-niedozwolony", f"Nie ma strefy maszyn o nazwie {strefa}.")
    if k.wspolpracownicy.starty_maszyn.trwa(strefa):
        raise BladAkcji("cel-niedozwolony", f"Uruchamianie maszyny w strefie {strefa} już trwa. Poczekaj, aż się skończy.")
    wpis = maszyny.opisz_strefe(u, k.teraz_unix(), opis)
    if URUCHOM in wpis["akcje"]:
        return wpis
    wlasna = next((m for m in wpis["maszyny"] if m["uruchomiona_stad"]), None)
    if wlasna is not None:
        raise BladAkcji("cel-niedozwolony", f"W strefie {strefa} działa już maszyna uruchomiona z tej strony (gniazdo {wlasna['gniazdo']}). Użyj jej albo ją zatrzymaj.")
    raise BladAkcji("cel-niedozwolony", f"Wszystkie gniazda strefy {strefa} są zajęte (w kolejce: {len(opis.get('kolejka') or [])}). Poczekaj, aż któraś maszyna się zwolni.")


def _przygotuj_start_maszyny(k: Kontekst, u: Ustawienia, cel: dict[str, Any]) -> OpisAkcji:
    strefa = cel["strefa"]
    wpis = _strefa_do_startu(k, u, strefa)
    bezczynnosc_s, sesja_s = maszyny.limity_roli(u, ROLA_LIMITOW)
    szczegoly = [
        ("Strefa", strefa), ("Wolne gniazda", f"{wpis['wolne_gniazda']} z {wpis['gniazda']}"), ("Maszyna", "czysta, ze wzorca strefy"),
        ("Sesja trwa najwyżej", czas_trwania(sesja_s)), ("Zamknięcie po bezczynności", czas_trwania(bezczynnosc_s)),
    ]
    return OpisAkcji(
        f"Uruchomić maszynę wirtualną w strefie {strefa} na serwerze {u.serwer}?",
        [
            "Maszyna ruszy z czystego wzorca strefy i zajmie jedno gniazdo oraz część pamięci i procesora serwera, dopóki jej nie zatrzymasz.",
            "Start trwa od kilkunastu sekund do kilku minut. Stan maszyny zobaczysz na liście maszyn.",
            "Maszyny są jednorazowe: po zatrzymaniu albo automatycznym zamknięciu wszystko, co w nich zostało, przepada. Wyniki pracy pobierz przed zatrzymaniem.",
        ],
        "srednie", "maszyna zajmuje zasoby serwera i gniazdo, z którego mogłyby korzystać inne zadania.",
        "tak", "Przycisk „Zatrzymaj maszynę” kończy sesję i zwalnia gniazdo; pliki utworzone w maszynie przepadają.", szczegoly,
    )


def _uruchom_maszyne(k: Kontekst, u: Ustawienia, cel: dict[str, Any]) -> dict[str, Any]:
    strefa = cel["strefa"]
    _strefa_do_startu(k, u, strefa)
    wsp = k.wspolpracownicy
    try:
        wsp.starty_maszyn.rozpocznij(strefa, partial(_start_maszyny_w_tle, wsp, u, strefa))
    except maszyny.BladMaszyn as blad:
        raise BladAkcji("cel-niedozwolony", str(blad)) from blad
    return {
        "komunikat": f"Uruchamianie maszyny w strefie {strefa} ruszyło. Maszyna pojawi się na liście jako „Działa”, gdy będzie gotowa.",
        "szczegoly": {"strefa": strefa},
    }


def _start_maszyny_w_tle(wsp: Any, u: Ustawienia, strefa: str) -> None:
    cel = {"strefa": strefa}
    try:
        odpowiedz = maszyny.uruchom(wsp.nowy_kontekst(), strefa)
    except (BladZrodla, BladAkcji) as blad:
        komunikat = blad.komunikat if isinstance(blad, BladAkcji) else str(blad)
        wsp.zapisz("ostrzezenie", "wykonanie", URUCHOM, u.serwer, cel, "usluga", "blad:blad-wykonania", f"Maszyna w strefie {strefa} nie wystartowała: {komunikat}")
        return
    gniazdo = odpowiedz["sesja"]["gniazdo"]
    wsp.zapisz("info", "maszyna-gotowa", URUCHOM, u.serwer, {**cel, "gniazdo": gniazdo}, "usluga", "ok", f"Maszyna w strefie {strefa} (gniazdo {gniazdo}) jest gotowa.")


def przygotuj(k: Kontekst, u: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    return (_przygotuj_maszyne if akcja == ZATRZYMAJ else _przygotuj_start_maszyny)(k, u, cel)


def wykonaj(k: Kontekst, u: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    return (_zatrzymaj_maszyne if akcja == ZATRZYMAJ else _uruchom_maszyne)(k, u, cel)
