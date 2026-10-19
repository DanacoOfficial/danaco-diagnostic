"""Narzędzia napraw w prawdziwej przeglądarce na serwerze próbnym API: obszar Połączenia (test na żywo, „Napraw wszystkie” przez okno skutków z fokusem
na tytule, dziennik kroków, ponowny test, stan błędu, odpowiedź bez komunikatu z tekstem zapasowym okna), Uwierzytelnienia (pomiar kont przez okno skutków), Dostępy (karty z odczytu, podgląd liczony sam,
polecenia kont technicznych, przełącznik kont do komputera, jedno okno z hasłem), Automatyzacje (wyłączenie harmonogramu, synchronizacja z planem),
paleta poleceń i okno skrótów, widok na telefonie, tryb ciemny i audyt dostępności (axe)."""

from .pomoce import przegladarka


class TestNarzedziNaprawWPrzegladarce(przegladarka.PrzypadekPrzegladarkowy):
    scenariusz = "narzedzia-napraw.cjs"
