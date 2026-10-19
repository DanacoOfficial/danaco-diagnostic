"""Żywe ustawienia usługi: jedno źródło bieżących `Ustawienia` dla wszystkich współpracowników (projekt architektury, rozdz. B.8).

Ustawienia zmieniają się w trakcie działania usługi (serwer dodany albo usunięty ze strony), więc współpracownicy nie trzymają jednej wartości:
dostają ten obiekt, który wywołany bez argumentów oddaje bieżące `Ustawienia`. Pasuje więc wszędzie tam, gdzie konstruktor czeka na
`Callable[[], Ustawienia]`, a w miejsce lambd odczytujących jedno pole służy `functools.partial(zywe.wartosc, "adres_publiczny")`."""

import threading
from collections.abc import Callable
from functools import partial
from typing import Any

from ..ustawienia import Ustawienia


class UstawieniaZywe:
    """Bieżące `Ustawienia` usługi: odczyt (`aktualne`, `sekcja`, `wartosc`), podmiana (`podmien`, `przeladuj`) i powiadomienie tych, którzy trzymają własną kopię."""

    def __init__(self, ustawienia: Ustawienia, wczytaj: Callable[[], Ustawienia] | None = None) -> None:
        """`wczytaj` czyta ustawienia od nowa (z pliku); bez niego `przeladuj` nie ma skąd ich wziąć."""
        self._ustawienia = ustawienia
        self._wczytaj = wczytaj
        self._blokada = threading.Lock()
        self._odbiorcy: list[Callable[[Ustawienia], None]] = []

    def aktualne(self) -> Ustawienia:
        return self._ustawienia

    def __call__(self) -> Ustawienia:
        """To samo co `aktualne`: obiekt zastępuje dawne lambdy czytające ustawienia z usługi w konstruktorach współpracowników."""
        return self._ustawienia

    def sekcja(self, nazwa: str) -> Any:
        """Pole najwyższego poziomu bieżących ustawień (np. `strony`, `asystent`, `co_ile_s`)."""
        ustawienia = self._ustawienia
        try:
            return getattr(ustawienia, nazwa)
        except AttributeError:
            raise KeyError(f"Ustawienia nie mają sekcji „{nazwa}”.") from None

    def wartosc(self, sciezka: str) -> Any:
        """Wartość spod ścieżki z kropkami, np. `adres_publiczny`, `asystent.mowa.wlaczona` albo `co_ile_s.probka` (słowniki po kluczu, reszta po polu)."""
        wartosc: Any = self._ustawienia
        for czlon in sciezka.split("."):
            try:
                wartosc = wartosc[czlon] if isinstance(wartosc, dict) else getattr(wartosc, czlon)
            except (AttributeError, KeyError):
                raise KeyError(f"Ustawienia nie mają wartości „{sciezka}”.") from None
        return wartosc

    def obserwuj(self, odbiorca: Callable[[Ustawienia], None]) -> None:
        """Rejestruje funkcję wołaną z nowymi ustawieniami po każdej podmianie, w kolejności rejestracji."""
        with self._blokada:
            self._odbiorcy.append(odbiorca)

    def przypisuj_do(self, *obiekty: object) -> None:
        """Obiekty z własnym polem `ustawienia` (stare współpracownice, które nie przyjmują wywołania) dostają po każdej podmianie jego nową wartość."""
        for obiekt in obiekty:
            self.obserwuj(partial(setattr, obiekt, "ustawienia"))

    def podmien(self, nowe: Ustawienia) -> None:
        """Od teraz wszyscy widzą `nowe`; obserwujący dostają je w tym samym wywołaniu. Błąd obserwującego trafia do wołającego (wartość już jest podmieniona)."""
        with self._blokada:
            self._ustawienia = nowe
            odbiorcy = list(self._odbiorcy)
        for odbiorca in odbiorcy:
            odbiorca(nowe)

    def przeladuj(self) -> Ustawienia:
        """Czyta ustawienia od nowa (np. z pliku) i podmienia je; zwraca nowe. Nieczytelny plik zostawia dotychczasowe ustawienia."""
        if self._wczytaj is None:
            raise RuntimeError("Żywe ustawienia nie wiedzą, skąd je przeładować (brak funkcji wczytującej).")
        nowe = self._wczytaj()
        self.podmien(nowe)
        return nowe
