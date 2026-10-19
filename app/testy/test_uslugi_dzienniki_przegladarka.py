"""Usługi niewczytane, dziennik usługi w karcie, przejścia usługa ↔ zadanie i filtr jednostki w adresie Dzienników w prawdziwej przeglądarce."""

from .pomoce import przegladarka


class TestUslugIDziennikowWPrzegladarce(przegladarka.PrzypadekPrzegladarkowy):
    scenariusz = "uslugi-dzienniki.cjs"
