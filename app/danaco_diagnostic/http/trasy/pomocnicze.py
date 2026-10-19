"""Części wspólne tras, z których korzysta kilka modułów: serwer docelowy z treści żądania, zmiana pliku z wpisem w dzienniku akcji
(pliki, kopie) i pobranie linkiem jednorazowym (pliki, poczta). Nie rejestruje tras."""

from functools import partial
from http import HTTPStatus
from typing import Any
from urllib.parse import quote

from ...domeny.pliki.serwerow import LIMIT_OPERACJI_S, zamknij_wyjscia
from ...rdzen.dziennik import dziennik
from ..bledy import BladAkcji
from ..limity import MAKS_NAZW_W_DZIENNIKU
from ..zadanie import Odpowiedz, Strumien, Zadanie

KAWALEK_POBRANIA_B = 1024 * 1024


def serwer_z_tresci(z: Zadanie) -> str:
    """Serwer docelowy operacji ze zwykłego żądania JSON (pole `serwer`); brak albo zły typ to odmowa `serwer-nieznany`."""
    serwer = z.json().get("serwer")
    if not isinstance(serwer, str):
        raise BladAkcji("serwer-nieznany", "Nie wskazano serwera.")
    return serwer


def zmiana_pliku(z: Zadanie, operacja: str, parametry: dict[str, Any], serwer: str, wejscie: bytes | None = None, czas_s: float = LIMIT_OPERACJI_S) -> dict[str, Any]:
    """Operacja zmieniająca pliki: wynik albo odmowa trafia do dziennika akcji. Konflikt nazwy (`status: konflikt`) niczego nie
    zmienia, więc nie jest zapisywany; miejsce po zmianie (`cel` w wyniku) trafia do dziennika jako `do`."""
    cel = {k: v for k, v in parametry.items() if k in ("sciezka", "katalog", "nazwa", "nowa", "trwale", "konflikt")}
    if isinstance(parametry.get("nazwy"), list):
        cel["nazwy"] = parametry["nazwy"][:MAKS_NAZW_W_DZIENNIKU]
        cel["liczba"] = len(parametry["nazwy"])
    try:
        wynik = z.usluga.pliki.json(serwer, operacja, parametry, wejscie, czas_s=czas_s)
    except BladAkcji as blad:
        # Usunięcie poza koszem bez `trwale` to pytanie, a nie odmowa: strona pokazuje ostrzeżenie z przyciskiem „Usuń trwale”
        # i dopiero to usunięcie trafia do dziennika, więc pytanie nie zapisuje się jako błąd.
        if not (operacja == "usun" and blad.kod == "bez-kosza" and not parametry.get("trwale")):
            dziennik.akcja("ostrzezenie", akcja="pliki-" + operacja, serwer=serwer, cel=cel, zrodlo=z.zrodlo(),
                           wynik="blad:" + blad.kod, zdarzenie="wykonanie", komunikat=blad.komunikat)
        raise
    if wynik.get("status") == "konflikt":
        return wynik
    if isinstance(wynik.get("cel"), str):
        cel["do"] = wynik["cel"]
    if isinstance(wynik.get("punkt"), dict):
        cel["punkt"] = {k: wynik["punkt"].get(k) for k in ("id", "utworzono")}
    dziennik.akcja("info", akcja="pliki-" + operacja, serwer=serwer, cel=cel, zrodlo=z.zrodlo(), wynik="ok", zdarzenie="wykonanie")
    if operacja == "usun" and not parametry.get("trwale"):
        z.usluga.po_zmianie_kosza(serwer, czekaj=False)
    return wynik


def przeslij_pobranie(z: Zadanie, pobrania: Any, akcja: str) -> Odpowiedz:
    """Pobranie pliku linkiem z jednorazowym tokenem (przeglądarka otwiera go bez nagłówka Authorization): odpowiedź przesyła wyjście
    procesu odczytu kawałkami; proces jest zabijany i zamykany po wysłaniu albo zerwaniu połączenia."""
    pobranie = pobrania.odbierz_pobranie(z.parametr("t"), z.zrodlo())
    proces, naglowek = pobrania.otworz_pobranie(pobranie)
    dziennik.akcja("info", akcja=akcja, serwer=pobranie.serwer, cel={"sciezka": pobranie.sciezka}, zrodlo=z.zrodlo(), wynik="ok", zdarzenie="wykonanie")
    nazwa = naglowek["nazwa"]
    typ = naglowek.get("typ") if pobranie.podglad else None
    zastepcza = "".join(znak if znak.isascii() and znak.isprintable() and znak not in '"\\' else "_" for znak in nazwa) or "plik"
    sposob = "inline" if typ else "attachment"

    def zakoncz() -> None:
        proces.kill()
        proces.wait()
        zamknij_wyjscia(proces)

    # Podgląd obrazu strona pobiera przez fetch (zamienia go na adres data:), więc odpowiedź niesie nagłówki CORS.
    strumien = Strumien(iter(partial(proces.stdout.read, KAWALEK_POBRANIA_B), b""), zakoncz, naglowek["rozmiar"])
    disposition = f"{sposob}; filename=\"{zastepcza}\"; filename*=UTF-8''{quote(nazwa, safe='')}"
    return Odpowiedz(HTTPStatus.OK, strumien, typ or "application/octet-stream", [("Content-Disposition", disposition)])
