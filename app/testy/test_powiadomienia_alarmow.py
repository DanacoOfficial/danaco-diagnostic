from email.message import EmailMessage

from danaco_diagnostic.poczta import Poczta
from danaco_diagnostic.powiadomienia_alarmow import PowiadomieniaAlarmow
from danaco_diagnostic.ustawienia import Poczta as UstawieniaPoczty

from .podstawa import FalszywyZegar, PrzypadekZKatalogiem

TERAZ = 1_791_300_000.0


class TestPowiadomienAlarmow(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.wyslane: list[EmailMessage] = []
        poczta = Poczta(UstawieniaPoczty("poczta.example.pl", 587, "noreply@example.pl", self.katalog / "h"), wyslij_smtp=self.wyslane.append)
        self.zegar = FalszywyZegar(TERAZ)
        self.plik = self.katalog / "powiadomienia-alarmow.json"
        self.p = PowiadomieniaAlarmow(self.plik, poczta, lambda: "wlasciciel@example.pl", zegar=self.zegar)

    def stan(self, *alarmy, nieosiagalny=False, wylaczony=False) -> dict:
        return {"serwery": {
            "danaco-nexus": {"osiagalny": True, "alarmy": list(alarmy)},
            "danaco-server": {"osiagalny": not nieosiagalny and not wylaczony, "powod": "Brak połączenia z serwerem danaco-server.", **({"wylaczony": True} if wylaczony else {})},
        }}

    def alarm(self, poziom="krytyczny", identyfikator="kopie:brak:krytyczny") -> dict:
        return {"id": identyfikator, "poziom": poziom, "tekst": "Serwer nie ma udanej kopii zapasowej.", "rada": "Sprawdź zadanie kopii."}

    def sprawdz_po_czasie(self, stan: dict) -> list[str]:
        """Pierwsze sprawdzenie tylko zauważa alarm; poczta idzie, gdy alarm trwa trzy minuty."""
        self.p.sprawdz(stan)
        self.zegar.przesun(180)
        return self.p.sprawdz(stan)

    def test_nowy_alarm_krytyczny_raz_jedna_wiadomoscia(self) -> None:
        self.assertEqual(self.p.sprawdz(self.stan(self.alarm(), nieosiagalny=True)), [])
        self.zegar.przesun(180)
        nowe = self.p.sprawdz(self.stan(self.alarm(), nieosiagalny=True))
        self.assertEqual(sorted(nowe), ["danaco-nexus|kopie:brak:krytyczny", "danaco-server|brak-lacznosci"])
        self.assertEqual(len(self.wyslane), 1)
        wiadomosc = self.wyslane[0]
        self.assertIn("Alarmy krytyczne (2)", wiadomosc["Subject"])
        self.assertEqual(wiadomosc["To"], "wlasciciel@example.pl")
        tekst = wiadomosc.get_body(("plain",)).get_content()
        self.assertIn("danaco-nexus: Serwer nie ma udanej kopii zapasowej.", tekst)
        self.assertIn("Co zrobić: Sprawdź zadanie kopii.", tekst)
        self.assertIsNotNone(wiadomosc.get_body(("html",)))
        self.zegar.przesun(3600)
        self.assertEqual(self.p.sprawdz(self.stan(self.alarm(), nieosiagalny=True)), [])
        self.assertEqual(len(self.wyslane), 1)
        self.zegar.przesun(24 * 3600)
        self.assertEqual(len(self.p.sprawdz(self.stan(self.alarm(), nieosiagalny=True))), 2)
        self.assertEqual(self.plik.stat().st_mode & 0o777, 0o600)

    def test_pomija_ostrzezenia_swieze_alarmy_i_wylaczone_serwery(self) -> None:
        self.assertEqual(self.sprawdz_po_czasie(self.stan(self.alarm(poziom="ostrzezenie"), wylaczony=True)), [])
        self.assertEqual(self.wyslane, [])

    def test_alarm_ktory_minal_moze_wrocic(self) -> None:
        self.sprawdz_po_czasie(self.stan(self.alarm()))
        self.sprawdz_po_czasie(self.stan())  # alarmu nie ma przez cały czas karencji
        self.assertEqual(self.sprawdz_po_czasie(self.stan(self.alarm())), ["danaco-nexus|kopie:brak:krytyczny"])
        self.assertEqual(len(self.wyslane), 2)

    def test_blad_poczty_ponawia_przy_nastepnym_sprawdzeniu(self) -> None:
        def awaria(_wiadomosc) -> None:
            raise OSError("brak połączenia")
        self.p.poczta._wyslij_smtp = awaria
        self.assertEqual(self.sprawdz_po_czasie(self.stan(self.alarm())), [])
        self.p.poczta._wyslij_smtp = self.wyslane.append
        self.assertEqual(self.p.sprawdz(self.stan(self.alarm())), ["danaco-nexus|kopie:brak:krytyczny"])

    def test_restart_uslugi_nie_wysyla_poczty_ponownie(self) -> None:
        self.sprawdz_po_czasie(self.stan(self.alarm()))
        self.assertEqual(len(self.wyslane), 1)
        po_restarcie = PowiadomieniaAlarmow(self.plik, self.p.poczta, lambda: "wlasciciel@example.pl", zegar=self.zegar)
        self.zegar.przesun(60)
        po_restarcie.sprawdz({"serwery": {}})  # zaraz po starcie usługa nie zna jeszcze stanu serwerów
        self.zegar.przesun(60)
        po_restarcie.sprawdz(self.stan(self.alarm()))
        self.zegar.przesun(200)
        self.assertEqual(po_restarcie.sprawdz(self.stan(self.alarm())), [])
        self.assertEqual(len(self.wyslane), 1)
