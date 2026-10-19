"""Terminal w prawdziwej przeglądarce: otwarcie, samouczek, wpisywanie, kolory, schowek, rozmiar, błędy, wznowienie, wylogowanie, 400 px i axe-core."""

from .pomoce import przegladarka


class TestTerminalaWPrzegladarce(przegladarka.PrzypadekPrzegladarkowy):
    scenariusz = "terminal.cjs"
