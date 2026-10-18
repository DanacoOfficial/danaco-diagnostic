"""Wyjątki rdzenia: jedna hierarchia `BladProgramu` z komunikatem po polsku, kodem i polami dodatkowymi.

Źródła danych (zbieracze, polecenia) zgłaszają `BladZrodla` i jego podklasy; ustawienia — `BladUstawien`. `BladAkcji` (odmowa
widoczna dla klienta HTTP) zostaje w fali 1 w `uwierzytelnianie.py` — pakiet W19 (fala 2) przenosi go tutaj jako podklasę
`BladProgramu` razem z `BladPliku` eksploratora, a dawne moduły zostawiają reeksport.
"""

from typing import Any


class BladProgramu(Exception):
    """Podstawa wyjątków programu: `komunikat` po polsku nadający się dla właściciela, krótki `kod` (identyfikator odmowy albo błędu;
    pusty, gdy wyjątek go nie potrzebuje) i `dodatkowe` pola do odpowiedzi albo dziennika."""

    def __init__(self, komunikat: str = "", kod: str = "", **dodatkowe: Any) -> None:
        super().__init__(komunikat)
        self.komunikat = komunikat
        self.kod = kod
        self.dodatkowe = dodatkowe


class BladZrodla(BladProgramu):
    """Źródło danych nie odpowiada; komunikat jest po polsku i nadaje się do pokazania właścicielowi."""


class BladPolecenia(BladZrodla):
    """Polecenie nie dało się uruchomić albo przekroczyło limit czasu."""


class BladLimituCzasu(BladPolecenia):
    """Polecenie uruchomiono, ale nie skończyło się w czasie (inaczej niż brak programu)."""


class BladUstawien(BladProgramu):
    """Plik ustawień jest nieczytelny albo zawiera niedozwoloną wartość; komunikat jest po polsku."""
