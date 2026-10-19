"""Wyjątki rdzenia: jedna hierarchia `BladProgramu` z komunikatem po polsku, kodem i polami dodatkowymi.

Źródła danych (zbieracze, polecenia) zgłaszają `BladZrodla` i jego podklasy; ustawienia — `BladUstawien`. Odmowa widoczna dla klienta
HTTP to `BladAkcji` z krótkim `kodem` (tabela kodów błędów strony) i `komunikatem` dla właściciela; dziedziczą z niej wyjątki domen
(`BladKosztow`, `BladZlecen`, `BladWydania`, `BladMiejsca`) oraz `BladPliku`, więc warstwa HTTP może tłumaczyć je jednym `except BladAkcji`
zamiast osobnej obsługi w każdej trasie. Szczegóły techniczne idą do dziennika (`dziennik.blad_zrodla`), nigdy do odpowiedzi.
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


class BladAkcji(BladProgramu):
    """Odmowa albo błąd akcji: `kod` z tabeli kodów błędów strony i `komunikat` z jednym zdaniem dla właściciela.

    Kolejność argumentów (`kod`, `komunikat`) jest taka sama jak w dotychczasowej klasie z modułu uwierzytelniania, więc wywołania
    `BladAkcji("zle-zadanie", "…")` działają bez zmian; pola dodatkowe odpowiedzi podaje się argumentami nazwanymi (`dodatkowe`)."""

    def __init__(self, kod: str, komunikat: str, **dodatkowe: Any) -> None:
        super().__init__(komunikat, kod, **dodatkowe)


class BladPliku(BladAkcji):
    """Odmowa operacji na plikach z kodem (np. `sciezka-niepoprawna`, `dowiazanie`, `usuwanie-nieudane`) i zdaniem po polsku."""
