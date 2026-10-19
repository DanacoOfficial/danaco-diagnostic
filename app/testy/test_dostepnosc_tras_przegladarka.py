"""Audyt dostępności axe-core wszystkich widoków panelu w prawdziwej przeglądarce (jasny i ciemny motyw, komputer i telefon)."""

from .pomoce import przegladarka


class TestDostepnosciTrasWPrzegladarce(przegladarka.PrzypadekPrzegladarkowy):
    scenariusz = "dostepnosc-tras.cjs"
