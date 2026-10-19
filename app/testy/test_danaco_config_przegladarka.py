"""Zakładka Danaco Config w prawdziwej przeglądarce: uruchomienia, alarmy i kod, raport, wersje Code CLI, strona miejsca, historia zmian, zmiana konfiguracji
z podglądem i zapisem, stany błędu, telefon i axe-core. Odpowiedzi API pochodzą z prawdziwego kodu zaplecza uruchomionego na próbnych serwerach (`dane_config.py`)."""

from .pomoce import przegladarka


class TestDanacoConfigWPrzegladarce(przegladarka.PrzypadekZDanymiDanacoConfig):
    scenariusz = "danaco-config.cjs"
