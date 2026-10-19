"""Element ścieżki, parametry adresu, terminal w zadanym katalogu i operacje na wielu zaznaczonych w prawdziwej przeglądarce."""

from .pomoce import przegladarka


class TestSciezekWPrzegladarce(przegladarka.PrzypadekPrzegladarkowy):
    scenariusz = "sciezki.cjs"
