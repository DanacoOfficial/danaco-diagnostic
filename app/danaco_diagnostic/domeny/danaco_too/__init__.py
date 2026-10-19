"""Domena Danaco Too: stan rdzenia i usług, wydania klientów, kolejka kont modelu, urządzenia, dziennik i akcje przez API rdzenia; trasy HTTP
(`/api/danaco-too/*`) leżą w `http/trasy/danaco_too.py`."""

from http import HTTPStatus

# Kody odmów tej domeny (`kod` wyjątków) → status HTTP; `http/bledy.py` scala je z tabelami innych domen w `KODY_BLEDOW`.
# Kody bez wpisu (dostają status 500; nadanie statusu zmienia kontrakt `kody-bledow.json`, D-04): kod-niepoprawny, niepolaczony, pomiar-nieudany, pusta-wiadomosc, rdzen-niedostepny, za-dluga-wiadomosc.
KODY_BLEDOW: dict[str, HTTPStatus] = {
    "akcja-nieznana": HTTPStatus.BAD_REQUEST,
}
__all__ = ["danaco_too"]
