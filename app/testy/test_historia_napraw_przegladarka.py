"""Historia napraw w prawdziwej przeglądarce: nazwy akcji, cel z przejściem do elementu, seria kosza, filtry, eksport i Pulpit."""

from .pomoce import przegladarka


class TestHistoriiNaprawWPrzegladarce(przegladarka.PrzypadekPrzegladarkowy):
    scenariusz = "historia-napraw.cjs"
