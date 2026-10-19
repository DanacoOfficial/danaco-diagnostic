"""Zapora (blokada adresu, Fail2ban, porty Dockera), Dostęp (klucze i pliki SSH), Konta (usunięcie i hasło) oraz blokada adresu z karty wizyty w prawdziwej przeglądarce."""

from .pomoce import przegladarka


class TestBezpieczenstwaWPrzegladarce(przegladarka.PrzypadekPrzegladarkowy):
    scenariusz = "bezpieczenstwo.cjs"
