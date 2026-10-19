"""Podgląd i edycja repozytorium konfiguracji w prawdziwej przeglądarce: stan i drzewo plików, plik z różnicami gita, historia i cofanie, edycja z zatwierdzeniem,
testami i wdrożeniem, potwierdzenie ryzyka, wdrożenie i testy katalogu, stany błędu, telefon i axe-core. Odpowiedzi API pochodzą z prawdziwego repozytorium git (`dane_config.py`)."""

from .pomoce import przegladarka


class TestRepozytoriumKonfiguracjiWPrzegladarce(przegladarka.PrzypadekZDanymiDanacoConfig):
    scenariusz = "repozytorium-konfiguracji.cjs"
