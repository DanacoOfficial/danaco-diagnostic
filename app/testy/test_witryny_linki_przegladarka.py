"""Przejścia Witryn Caddy, sprawdzenie ustawień Caddy, „Sprawdź teraz” celu strony i przejścia z karty wizyty w prawdziwej przeglądarce."""

from .pomoce import przegladarka


class TestPrzejscWitrynWPrzegladarce(przegladarka.PrzypadekPrzegladarkowy):
    scenariusz = "witryny-linki.cjs"
