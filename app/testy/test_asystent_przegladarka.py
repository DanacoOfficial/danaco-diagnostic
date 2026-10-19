"""Asystent AI w prawdziwej przeglądarce: panel, znaczek, strumień odpowiedzi, mowa (mikrofon i synteza z atrapami), 400 px i axe-core."""

from .pomoce import przegladarka


class TestAsystentaWPrzegladarce(przegladarka.PrzypadekPrzegladarkowy):
    scenariusz = "asystent.cjs"
