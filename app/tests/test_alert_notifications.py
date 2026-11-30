# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import json
from email.message import EmailMessage

from danaco_diagnostic.mail import Poczta
from danaco_diagnostic.alert_notifications import MAKS_TRESC_PUSH, PowiadomieniaAlarmow
from danaco_diagnostic.settings import Poczta as UstawieniaPoczty

from .base import FalszywyZegar, PrzypadekZKatalogiem
from .test_push_notifications import ADRES_FCM, ADRES_MOZILLA, PodstawaPush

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

    def test_awaria_nexusa_widziana_z_serwera_naprawczego_idzie_e_mailem(self) -> None:
        """Serwer naprawczy (danaco-server) wysyła e-mail także wtedy, gdy to danaco-nexus przestał odpowiadać."""
        stan = {"serwery": {
            "danaco-nexus": {"osiagalny": False, "powod": "Brak połączenia z serwerem danaco-nexus."},
            "danaco-server": {"osiagalny": True, "alarmy": []},
        }}
        self.assertEqual(self.p.sprawdz(stan), [])
        self.zegar.przesun(180)
        self.assertEqual(self.p.sprawdz(stan), ["danaco-nexus|brak-lacznosci"])
        self.assertEqual(len(self.wyslane), 1)
        self.assertEqual(self.wyslane[0]["To"], "wlasciciel@example.pl")
        self.assertIn("danaco-nexus: Brak połączenia z serwerem danaco-nexus.", self.wyslane[0].get_body(("plain",)).get_content())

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


class TestPushPrzyAlarmach(PodstawaPush):
    """Push idzie tym samym mechanizmem co e-mail, ale niezależnie od niego: błąd jednego kanału nie wstrzymuje drugiego."""

    def setUp(self) -> None:
        super().setUp()
        self.poczta_wyslane: list[EmailMessage] = []
        self.poczta = Poczta(UstawieniaPoczty("poczta.example.pl", 587, "noreply@example.pl", self.katalog / "h"), wyslij_smtp=self.poczta_wyslane.append)
        self.email: str | None = "wlasciciel@example.pl"
        self.plik = self.katalog / "powiadomienia-alarmow.json"
        self.plik_push = self.katalog / "powiadomienia-alarmow-push.json"
        self.p = self.nowe_powiadomienia()
        self.telefon = self.dodaj(ADRES_FCM, "Telefon")

    def nowe_powiadomienia(self) -> PowiadomieniaAlarmow:
        return PowiadomieniaAlarmow(self.plik, self.poczta, lambda: self.email, zegar=self.zegar, push=self.push, plik_push=self.plik_push)

    @staticmethod
    def stan(*alarmy, nieosiagalny=False) -> dict:
        return {"serwery": {
            "danaco-nexus": {"osiagalny": True, "alarmy": list(alarmy)},
            "danaco-server": {"osiagalny": not nieosiagalny, "powod": "Brak połączenia z serwerem danaco-server."},
        }}

    @staticmethod
    def alarm(identyfikator="kopie:brak:krytyczny", tekst="Serwer nie ma udanej kopii zapasowej.") -> dict:
        return {"id": identyfikator, "poziom": "krytyczny", "tekst": tekst, "rada": "Sprawdź zadanie kopii."}

    def sprawdz_po_czasie(self, stan: dict) -> list[str]:
        self.p.sprawdz(stan)
        self.zegar.przesun(180)
        return self.p.sprawdz(stan)

    def tresci_push(self) -> list[dict]:
        return [json.loads(self.telefon.odszyfruj(cialo)) for adres, _, cialo in self.wyslane if adres == ADRES_FCM]

    def test_jeden_alarm_idzie_pushem_i_e_mailem_z_adresem_alarmu(self) -> None:
        self.assertEqual(self.sprawdz_po_czasie(self.stan(self.alarm())), ["danaco-nexus|kopie:brak:krytyczny"])
        self.assertEqual(len(self.poczta_wyslane), 1)
        self.assertEqual(self.tresci_push(), [{
            "tytul": "Alarm krytyczny: danaco-nexus", "tresc": "Serwer nie ma udanej kopii zapasowej.",
            "adres": "/#/serwer/danaco-nexus/alarmy/kopie%3Abrak%3Akrytyczny", "tag": self.tresci_push()[0]["tag"],
        }])
        self.assertRegex(self.tresci_push()[0]["tag"], r"^alarm-[0-9a-f]{12}$")
        self.assertEqual({n["TTL"] for _, n, _ in self.wyslane}, {"43200"})

    def test_brak_lacznosci_otwiera_strone_serwera(self) -> None:
        self.sprawdz_po_czasie(self.stan(nieosiagalny=True))
        self.assertEqual(self.tresci_push()[0]["adres"], "/#/serwer/danaco-server")
        self.assertEqual(self.tresci_push()[0]["tytul"], "Alarm krytyczny: danaco-server")
        self.assertEqual(self.tresci_push()[0]["tresc"], "Brak połączenia z serwerem danaco-server.")

    def test_wiele_alarmow_z_roznych_serwerow_to_jedno_powiadomienie_na_pulpit(self) -> None:
        self.sprawdz_po_czasie(self.stan(self.alarm(), nieosiagalny=True))
        self.assertEqual(len(self.tresci_push()), 1)
        tresc = self.tresci_push()[0]
        self.assertEqual((tresc["tytul"], tresc["adres"]), ("Alarmy krytyczne: 2", "/#/"))
        self.assertIn("danaco-nexus: Serwer nie ma udanej kopii zapasowej.", tresc["tresc"])
        self.assertIn("danaco-server: Brak połączenia z serwerem danaco-server.", tresc["tresc"])

    def test_push_dziala_gdy_poczta_wlasciciela_jest_niedostepna(self) -> None:
        self.email = None
        self.assertEqual(self.sprawdz_po_czasie(self.stan(nieosiagalny=True)), ["danaco-server|brak-lacznosci"])
        self.assertEqual(len(self.tresci_push()), 1)
        self.assertEqual(self.poczta_wyslane, [])
        self.assertFalse(self.plik.exists())

    def test_blad_poczty_nie_blokuje_pusha_i_poczta_ponawia_sama(self) -> None:
        def awaria(_wiadomosc) -> None:
            raise OSError("brak połączenia")
        self.poczta._wyslij_smtp = awaria
        self.assertEqual(self.sprawdz_po_czasie(self.stan(self.alarm())), ["danaco-nexus|kopie:brak:krytyczny"])
        self.assertEqual(len(self.tresci_push()), 1)
        self.poczta._wyslij_smtp = self.poczta_wyslane.append
        self.zegar.przesun(60)
        self.p.sprawdz(self.stan(self.alarm()))
        self.assertEqual(len(self.poczta_wyslane), 1)
        self.assertEqual(len(self.tresci_push()), 1, "push o tym alarmie poszedł już raz")

    def test_blad_pusha_nie_blokuje_poczty_i_push_ponawia_sam(self) -> None:
        self.statusy[ADRES_FCM] = OSError("brak sieci")
        self.assertEqual(self.sprawdz_po_czasie(self.stan(self.alarm())), ["danaco-nexus|kopie:brak:krytyczny"])
        self.assertEqual(len(self.poczta_wyslane), 1)
        self.assertFalse(self.plik_push.exists())
        self.statusy.clear()
        self.zegar.przesun(60)
        self.p.sprawdz(self.stan(self.alarm()))
        self.assertEqual(len(self.poczta_wyslane), 1, "e-mail o tym alarmie poszedł już raz")
        self.assertEqual(len(self.tresci_push()), 2, "pierwsza próba nieudana, druga udana")
        self.assertEqual(self.plik_push.stat().st_mode & 0o777, 0o600)

    def test_bez_urzadzen_push_nie_oznacza_alarmu_jako_wyslanego(self) -> None:
        self.profil.usun_subskrypcje(identyfikator := self.profil.subskrypcje()[0]["id"])
        self.assertTrue(identyfikator)
        self.sprawdz_po_czasie(self.stan(self.alarm()))
        self.assertEqual(self.wyslane, [])
        self.assertFalse(self.plik_push.exists())
        self.dodaj(ADRES_MOZILLA, "Komputer")
        self.zegar.przesun(60)
        self.assertEqual(self.p.sprawdz(self.stan(self.alarm())), ["danaco-nexus|kopie:brak:krytyczny"])
        self.assertEqual(len(self.wyslane), 1, "alarm trwa, więc nowe urządzenie dostaje powiadomienie")

    def test_restart_i_przypomnienie_po_dobie(self) -> None:
        self.sprawdz_po_czasie(self.stan(self.alarm()))
        po_restarcie = self.nowe_powiadomienia()
        po_restarcie.sprawdz(self.stan(self.alarm()))
        self.zegar.przesun(200)
        po_restarcie.sprawdz(self.stan(self.alarm()))
        self.assertEqual(len(self.tresci_push()), 1)
        self.zegar.przesun(24 * 3600)
        po_restarcie.sprawdz(self.stan(self.alarm()))
        self.assertEqual(len(self.tresci_push()), 2)

    def test_wygasle_urzadzenie_jest_usuwane_a_alarm_nie_jest_ponawiany_bez_konca(self) -> None:
        self.statusy[ADRES_FCM] = 410
        self.sprawdz_po_czasie(self.stan(self.alarm()))
        self.assertEqual(self.profil.subskrypcje(), [])
        self.assertEqual(len(self.wyslane), 1)
        self.zegar.przesun(60)
        self.p.sprawdz(self.stan(self.alarm()))
        self.assertEqual(len(self.wyslane), 1)

    def test_dluga_tresc_jest_skracana_dla_telefonu(self) -> None:
        self.sprawdz_po_czasie(self.stan(self.alarm(tekst="Bardzo długi opis problemu. " * 40)))
        tresc = self.tresci_push()[0]["tresc"]
        self.assertEqual(len(tresc), MAKS_TRESC_PUSH)
        self.assertTrue(tresc.endswith("…"))


class TestPotwierdzonychAlarmowIPowrotu(TestPushPrzyAlarmach):
    """Alarmy stron i kontroli monitorów są już potwierdzone u źródła: idą od razu, a po zniknięciu przychodzi „wraca do normy”."""

    STRONA = "strony:https:e-kancelaria.app:krytyczny"
    KONTROLA = "kontrola:e-kancelaria:proxy:krytyczny"

    def stan_serwera(self, *alarmy, nieosiagalny=False) -> dict:
        return {"serwery": {
            "danaco-nexus": {"osiagalny": True, "alarmy": []},
            "danaco-server": {"osiagalny": not nieosiagalny, "powod": "Brak połączenia z serwerem danaco-server.", "alarmy": list(alarmy)},
        }}

    def test_alarm_kontroli_idzie_od_razu_pushem_i_e_mailem(self) -> None:
        nowe = self.p.sprawdz(self.stan_serwera(self.alarm(self.KONTROLA, "e-kancelaria.app: Proxy analiz nie odpowiada.")))
        self.assertEqual(nowe, ["danaco-server|" + self.KONTROLA])
        self.assertEqual(len(self.poczta_wyslane), 1)
        self.assertEqual(self.tresci_push()[0]["tytul"], "Alarm krytyczny: danaco-server")
        self.assertEqual(self.tresci_push()[0]["tresc"], "e-kancelaria.app: Proxy analiz nie odpowiada.")

    def test_alarm_nieudanej_naprawy_idzie_od_razu_pushem_i_e_mailem_bez_karencji(self) -> None:
        naprawa = "naprawa:rep-20261009224905-eeeeeeee:krytyczny"
        nowe = self.p.sprawdz(self.stan_serwera(self.alarm(naprawa, "Naprawa „Uruchom usługę” na serwerze danaco-server nie powiodła się: kontrola nie przeszła.")))
        self.assertEqual(nowe, ["danaco-server|" + naprawa])
        self.assertEqual(len(self.poczta_wyslane), 1)
        self.assertEqual(self.tresci_push()[0]["tytul"], "Alarm krytyczny: danaco-server")
        self.assertIn("nie powiodła się", self.tresci_push()[0]["tresc"])
        # Ten sam alarm nie idzie drugi raz w karencji i nie ma „wraca do normy” (porażka naprawy nie „mija” sama).
        self.assertEqual(self.p.sprawdz(self.stan_serwera(self.alarm(naprawa, "x"))), [])
        self.zegar.przesun(600)
        self.p.sprawdz(self.stan_serwera())
        self.zegar.przesun(300)
        self.p.sprawdz(self.stan_serwera())
        self.assertFalse(any(t["tytul"].startswith("Wraca do normy") for t in self.tresci_push()))

    def test_inne_alarmy_nadal_czekaja_trzy_minuty(self) -> None:
        self.assertEqual(self.p.sprawdz(self.stan_serwera(self.alarm())), [])

    def test_po_naprawie_wraca_do_normy_po_karencji(self) -> None:
        self.p.sprawdz(self.stan(self.alarm(self.STRONA, "Usługa e-kancelaria.app nie działa od 2 min.")))
        self.zegar.przesun(60)
        self.p.sprawdz(self.stan())
        self.assertEqual(len(self.tresci_push()), 1)
        self.zegar.przesun(180)
        self.p.sprawdz(self.stan())
        tresci = self.tresci_push()
        self.assertEqual(len(tresci), 2)
        self.assertEqual(tresci[1]["tytul"], "Wraca do normy: danaco-nexus")
        self.assertEqual(tresci[1]["tresc"], "Minął alarm: Usługa e-kancelaria.app nie działa od 2 min.")
        self.assertRegex(tresci[1]["tag"], r"^norma-[0-9a-f]{12}$")
        self.assertEqual(len(self.poczta_wyslane), 2)
        self.assertIn("Wróciło do normy", self.poczta_wyslane[1]["Subject"])
        self.zegar.przesun(600)
        self.p.sprawdz(self.stan())
        self.assertEqual(len(self.tresci_push()), 2)

    def test_brak_lacznosci_nie_jest_powrotem_do_normy(self) -> None:
        self.p.sprawdz(self.stan_serwera(self.alarm(self.KONTROLA)))
        for _ in range(5):
            self.zegar.przesun(120)
            self.p.sprawdz(self.stan_serwera(nieosiagalny=True))
        self.assertFalse(any(t["tytul"].startswith("Wraca do normy: danaco-server") and "Minął alarm" in t["tresc"]
                             and "kopii" in t["tresc"] for t in self.tresci_push()))
        tytuly = [t["tytul"] for t in self.tresci_push()]
        self.assertEqual(tytuly, ["Alarm krytyczny: danaco-server", "Alarm krytyczny: danaco-server"])

    def test_nieswiezy_wynik_monitora_wstrzymuje_powrot_kontroli(self) -> None:
        brak = "kontrola:e-kancelaria:brak-wyniku:krytyczny"
        self.p.sprawdz(self.stan_serwera(self.alarm(self.KONTROLA)))
        for _ in range(3):
            self.zegar.przesun(120)
            self.p.sprawdz(self.stan_serwera(self.alarm(brak, "Monitor nie przysłał wyniku.")))
        self.assertEqual(len(self.tresci_push()), 2)
        self.assertFalse(any(t["tytul"].startswith("Wraca do normy") for t in self.tresci_push()))
        for _ in range(4):
            self.zegar.przesun(120)
            self.p.sprawdz(self.stan_serwera())
        powroty = "\n".join(t["tresc"] for t in self.tresci_push() if t["tytul"].startswith("Wraca do normy"))
        self.assertEqual(powroty.count("Minął alarm"), 2)
        self.assertIn("Monitor nie przysłał wyniku.", powroty)
        self.assertIn("Serwer nie ma udanej kopii zapasowej.", powroty)


class TestWygaslegoPushIWstrzymania(TestPushPrzyAlarmach):
    """Wygasła subskrypcja daje e-mail z instrukcją odnowienia; wstrzymane urządzenie nie jest odpytywane co odświeżenie."""

    def test_e_mail_o_wygaslych_powiadomieniach_z_instrukcja(self) -> None:
        self.p.push_wygasl([{"id": "a", "nazwa": "Komputer z Windows", "kiedy": None, "status": 410}], 0)
        self.assertEqual(len(self.poczta_wyslane), 1)
        wiadomosc = self.poczta_wyslane[0]
        self.assertEqual(wiadomosc["Subject"], "Powiadomienia push wygasły: „Komputer z Windows”")
        tekst = wiadomosc.get_body(("plain",)).get_content()
        self.assertIn("kod 410", tekst)
        self.assertIn("żadne urządzenie nie dostaje powiadomień push", tekst)
        self.assertIn("Włącz powiadomienia na tym urządzeniu", tekst)
        self.assertIn("/#/profil", tekst)

    def test_bez_adresu_albo_poczty_nic_nie_wychodzi(self) -> None:
        self.email = None
        self.p.push_wygasl([{"id": "a", "nazwa": "X", "kiedy": None, "status": 404}], 1)
        self.assertEqual(self.poczta_wyslane, [])

    def test_wstrzymane_urzadzenie_nie_jest_odpytywane_a_alarm_idzie_po_wstrzymaniu(self) -> None:
        self.statusy[ADRES_FCM] = 429
        self.sprawdz_po_czasie(self.stan(self.alarm()))
        self.assertEqual(len(self.wyslane), 1, "pierwsza próba: 429")
        self.zegar.przesun(30)
        self.p.sprawdz(self.stan(self.alarm()))
        self.assertEqual(len(self.wyslane), 1, "w czasie wstrzymania kanał push czeka bez żądań")
        self.statusy.clear()
        self.zegar.przesun(31)
        self.assertEqual(self.p.sprawdz(self.stan(self.alarm())), ["danaco-nexus|kopie:brak:krytyczny"])
        self.assertEqual(len(self.tresci_push()), 2)
