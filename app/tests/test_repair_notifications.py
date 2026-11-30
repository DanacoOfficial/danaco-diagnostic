# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import json
from email.message import EmailMessage
from typing import Any

from danaco_diagnostic.mail import Poczta
from danaco_diagnostic.alert_notifications import PowiadomieniaAlarmow
from danaco_diagnostic.repair_notifications import PowiadomieniaNapraw, adres_centrum, krytyczna
from danaco_diagnostic.settings import Poczta as UstawieniaPoczty

from .base import ustawienia_probne
from .test_push_notifications import ADRES_FCM, PodstawaPush

TERAZ = 1_791_300_000.0


def pozycja(identyfikator: str = "rep-20261009224900-1a2b3c4d", stan: str = "ready", **pola: Any) -> dict[str, Any]:
    return {
        "id": identyfikator, "state": stan, "name": "Uruchom usługę", "problem": "Usługa danaco-x.service zatrzymała się z błędem.", "alarm_id": "usluga:danaco-x.service:ostrzezenie",
        "plan": {"command": "systemctl start danaco-x.service", "verify": [{"name": "ActiveState", "expected": "active"}], "undo": {"description": "Zatrzymanie usługi."}, "risk": "niskie"},
        "run": None, **pola,
    }


class PodstawaPowiadomienNapraw(PodstawaPush):
    def setUp(self) -> None:
        super().setUp()
        self.poczta_wyslane: list[EmailMessage] = []
        self.poczta = Poczta(UstawieniaPoczty("poczta.example.pl", 587, "noreply@example.pl", self.katalog / "h"), wyslij_smtp=self.poczta_wyslane.append)
        self.email: str | None = "wlasciciel@example.pl"
        self.ust = ustawienia_probne(self.katalog, repair_queue={"enabled": True, "notify": {"digest_s": 120, "reminder_s": 86400}})
        self.plik = self.katalog / "powiadomienia-napraw.json"
        self.plik_push = self.katalog / "powiadomienia-napraw-push.json"
        self.p = self.nowe()
        self.telefon = self.dodaj(ADRES_FCM, "Telefon")

    def nowe(self) -> PowiadomieniaNapraw:
        return PowiadomieniaNapraw(self.plik, self.poczta, lambda: self.email, lambda: self.ust, zegar=self.zegar, push=self.push, plik_push=self.plik_push)

    @staticmethod
    def stan(*pozycje: dict[str, Any], serwer: str = "danaco-nexus", recent: tuple[dict[str, Any], ...] = (), alarmy: tuple[dict[str, Any], ...] = (), wlaczona: bool = True) -> dict[str, Any]:
        return {"serwery": {
            serwer: {"osiagalny": True, "alarmy": list(alarmy), "repair_queue": {"enabled": wlaczona, "ready": list(pozycje), "running": [], "recent": list(recent)}},
            "danaco-server": {"osiagalny": True, "alarmy": [], "repair_queue": {"enabled": True, "ready": [], "running": [], "recent": []}},
        }}

    def tresci_push(self) -> list[dict[str, str]]:
        return [json.loads(self.telefon.odszyfruj(cialo)) for adres, _, cialo in self.wyslane if adres == ADRES_FCM]

    def po_oknie(self, stan: dict[str, Any], sekundy: float = 120) -> dict[str, list[str]]:
        """Pierwsze sprawdzenie tylko zauważa pozycję; wiadomość idzie po oknie grupowania."""
        self.p.sprawdz(stan)
        self.zegar.przesun(sekundy)
        return self.p.sprawdz(stan)


class TestNowychNapraw(PodstawaPowiadomienNapraw):
    def test_nowa_pozycja_idzie_po_oknie_grupowania_pushem_i_e_mailem(self) -> None:
        stan = self.stan(pozycja())
        self.assertEqual(self.p.sprawdz(stan), {"nowe": [], "przypomnienia": [], "nieudane": [], "zweryfikowane": []})
        self.zegar.przesun(119)
        self.assertEqual(self.p.sprawdz(stan)["nowe"], [])
        self.zegar.przesun(1)
        self.assertEqual(self.p.sprawdz(stan)["nowe"], ["rep-20261009224900-1a2b3c4d"])
        (push,) = self.tresci_push()
        self.assertEqual((push["tytul"], push["adres"]), ("Przygotowano naprawy: 1 na serwerze danaco-nexus", "/#/serwer/danaco-nexus/centrum-napraw"))
        self.assertIn("Uruchom usługę: Usługa danaco-x.service zatrzymała się z błędem.", push["tresc"])
        self.assertRegex(push["tag"], r"^naprawa-[0-9a-f]{12}$")
        (poczta,) = self.poczta_wyslane
        self.assertEqual((poczta["Subject"], poczta["To"]), ("Przygotowano naprawy: 1 na serwerze danaco-nexus", "wlasciciel@example.pl"))
        self.assertEqual(self.plik.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.plik_push.stat().st_mode & 0o777, 0o600)

    def test_email_ma_tabele_z_problemem_naprawa_poleceniem_weryfikacja_cofnieciem_i_ryzykiem_bez_linku_zatwierdzajacego(self) -> None:
        self.po_oknie(self.stan(pozycja()))
        tekst = self.poczta_wyslane[0].get_body(("plain",)).get_content()
        for fragment in ("Problem: Usługa danaco-x.service zatrzymała się z błędem.", "Naprawa: Uruchom usługę", "Polecenie: systemctl start danaco-x.service", "Weryfikacja: ActiveState: active",
                         "Cofnięcie: Zatrzymanie usługi.", "Ryzyko: niskie", "Serwer: danaco-nexus", "Otwórz Centrum napraw: https://diagnostyka.danaco-group.pl/#/serwer/danaco-nexus/centrum-napraw"):
            self.assertIn(fragment, tekst)
        html = self.poczta_wyslane[0].get_body(("html",)).get_content()
        self.assertIn("<table", html)
        self.assertIn("Otwórz Centrum napraw", html)
        for zakazane in ("zatwierdz?", "approve", "token=", "queue_id", "/api/"):
            self.assertNotIn(zakazane, tekst + html)
        self.assertIn("Wiadomość nie zatwierdza niczego", tekst)

    def test_kilka_nowych_pozycji_z_okna_to_jedna_wiadomosc(self) -> None:
        stan = self.stan(pozycja("rep-20261009224900-aaaaaaaa"), pozycja("rep-20261009224901-bbbbbbbb", name="Zatrzymaj kontener"))
        self.p.sprawdz(stan)
        self.zegar.przesun(60)
        stan = self.stan(pozycja("rep-20261009224900-aaaaaaaa"), pozycja("rep-20261009224901-bbbbbbbb", name="Zatrzymaj kontener"), pozycja("rep-20261009224902-cccccccc"))
        self.assertEqual(self.p.sprawdz(stan)["nowe"], [])
        self.zegar.przesun(60)
        nowe = self.p.sprawdz(stan)["nowe"]
        self.assertEqual(len(nowe), 3)
        self.assertEqual((len(self.poczta_wyslane), len(self.tresci_push())), (1, 1))
        self.assertEqual(self.tresci_push()[0]["tytul"], "Przygotowano naprawy: 3 na serwerze danaco-nexus")
        self.assertIn("(i 2 więcej)", self.tresci_push()[0]["tresc"])
        self.assertIn("Przygotowano naprawy: 3 na serwerze danaco-nexus", self.poczta_wyslane[0]["Subject"])

    def test_pozycje_z_obu_serwerow_w_jednej_wiadomosci(self) -> None:
        stan = self.stan(pozycja("rep-20261009224900-aaaaaaaa"))
        stan["serwery"]["danaco-server"]["repair_queue"]["ready"] = [pozycja("rep-20261009224901-bbbbbbbb")]
        self.po_oknie(stan)
        self.assertEqual(self.poczta_wyslane[0]["Subject"], "Przygotowano naprawy: 2 na serwerach danaco-nexus, danaco-server")
        self.assertEqual(self.tresci_push()[0]["tytul"], "Przygotowano naprawy: 2")

    def test_pozycja_powiazana_z_alarmem_krytycznym_idzie_od_razu(self) -> None:
        krytyczny = {"id": "usluga:danaco-x.service:krytyczny", "poziom": "krytyczny", "tekst": "x"}
        stan = self.stan(pozycja(alarm_id="usluga:danaco-x.service:krytyczny"), alarmy=(krytyczny,))
        self.assertEqual(self.p.sprawdz(stan)["nowe"], ["rep-20261009224900-1a2b3c4d"])
        self.assertEqual((len(self.poczta_wyslane), len(self.tresci_push())), (1, 1))
        self.assertTrue(krytyczna(pozycja(alarm_id="x:krytyczny"), None))
        self.assertTrue(krytyczna(pozycja(alarm_id="x:ostrzezenie"), {"poziom": "krytyczny"}))
        self.assertFalse(krytyczna(pozycja(), {"poziom": "ostrzezenie"}))

    def test_ta_sama_pozycja_nie_idzie_drugi_raz_a_restart_uslugi_jej_nie_powtarza(self) -> None:
        stan = self.stan(pozycja())
        self.po_oknie(stan)
        self.zegar.przesun(3600)
        self.assertEqual(self.p.sprawdz(stan)["nowe"], [])
        po_restarcie = self.nowe()
        self.zegar.przesun(300)
        po_restarcie.sprawdz(stan)
        self.zegar.przesun(300)
        self.assertEqual(po_restarcie.sprawdz(stan)["nowe"], [])
        self.assertEqual((len(self.poczta_wyslane), len(self.tresci_push())), (1, 1))

    def test_przypomnienie_o_niezatwierdzonej_co_24_godziny(self) -> None:
        stan = self.stan(pozycja())
        self.po_oknie(stan)
        self.zegar.przesun(86400 - 1)
        self.assertEqual(self.p.sprawdz(stan)["przypomnienia"], [])
        self.zegar.przesun(1)
        wynik = self.p.sprawdz(stan)
        self.assertEqual((wynik["nowe"], wynik["przypomnienia"]), ([], ["rep-20261009224900-1a2b3c4d"]))
        self.assertEqual(self.poczta_wyslane[1]["Subject"], "Przypomnienie: niezatwierdzone naprawy: 1 na serwerze danaco-nexus")
        self.assertEqual(self.tresci_push()[1]["tytul"], "Niezatwierdzone naprawy: 1")
        self.assertIn("Niezatwierdzone od ponad doby: 1.", self.poczta_wyslane[1].get_body(("plain",)).get_content())
        self.zegar.przesun(3600)
        self.assertEqual(self.p.sprawdz(stan)["przypomnienia"], [])

    def test_pozycje_wyciszonego_alarmu_nie_powiadamiaja(self) -> None:
        wyciszony = {"id": "usluga:danaco-x.service:ostrzezenie", "poziom": "ostrzezenie", "wyciszony": {"od": "2026-10-09T22:00:00Z", "do": "2099-01-01T00:00:00Z"}}
        self.assertEqual(self.po_oknie(self.stan(pozycja(), alarmy=(wyciszony,)))["nowe"], [])
        self.assertEqual((self.poczta_wyslane, self.wyslane), ([], []))
        wyciszenie_minelo = {**wyciszony, "wyciszony": {"od": "2020-01-01T00:00:00Z", "do": "2020-01-02T00:00:00Z"}}
        self.assertEqual(len(self.po_oknie(self.stan(pozycja(), alarmy=(wyciszenie_minelo,)))["nowe"]), 1)

    def test_pozycje_wycofane_wygasle_i_zatwierdzone_nie_powiadamiaja(self) -> None:
        recent = (pozycja("rep-20261009224901-bbbbbbbb", "withdrawn"), pozycja("rep-20261009224902-cccccccc", "reverted"))
        stan = self.stan(recent=recent)
        stan["serwery"]["danaco-nexus"]["repair_queue"]["running"] = [pozycja("rep-20261009224903-dddddddd", "approved")]
        self.assertEqual(self.po_oknie(stan), {"nowe": [], "przypomnienia": [], "nieudane": [], "zweryfikowane": []})
        self.assertEqual((self.poczta_wyslane, self.wyslane), ([], []))

    def test_kolejka_wylaczona_albo_serwer_bez_lacznosci_nie_powiadamiaja(self) -> None:
        self.assertEqual(self.po_oknie(self.stan(pozycja(), wlaczona=False))["nowe"], [])
        stan = self.stan(pozycja())
        stan["serwery"]["danaco-nexus"]["osiagalny"] = False
        self.assertEqual(self.po_oknie(stan)["nowe"], [])
        self.assertEqual(self.poczta_wyslane, [])


class TestKanalow(PodstawaPowiadomienNapraw):
    def test_wylaczone_kanaly_w_ustawieniach(self) -> None:
        self.ust = ustawienia_probne(self.katalog, repair_queue={"enabled": True, "notify": {"push": False}})
        self.po_oknie(self.stan(pozycja()))
        self.assertEqual((len(self.poczta_wyslane), self.wyslane), (1, []))
        self.ust = ustawienia_probne(self.katalog, repair_queue={"enabled": True, "notify": {"email": False}})
        self.po_oknie(self.stan(pozycja("rep-20261009224901-bbbbbbbb")))
        self.assertEqual((len(self.poczta_wyslane), len(self.tresci_push())), (1, 1))

    def test_blad_poczty_nie_blokuje_pusha_i_poczta_ponawia_sama(self) -> None:
        def awaria(_wiadomosc: EmailMessage) -> None:
            raise OSError("brak połączenia")
        self.poczta._wyslij_smtp = awaria
        stan = self.stan(pozycja())
        self.assertEqual(self.po_oknie(stan)["nowe"], ["rep-20261009224900-1a2b3c4d"])
        self.assertEqual(len(self.tresci_push()), 1)
        self.assertFalse(self.plik.exists())
        self.poczta._wyslij_smtp = self.poczta_wyslane.append
        self.zegar.przesun(60)
        self.p.sprawdz(stan)
        self.assertEqual((len(self.poczta_wyslane), len(self.tresci_push())), (1, 1))

    def test_blad_pusha_nie_blokuje_poczty_i_push_ponawia_sam(self) -> None:
        self.statusy[ADRES_FCM] = OSError("brak sieci")
        stan = self.stan(pozycja())
        self.po_oknie(stan)
        self.assertEqual(len(self.poczta_wyslane), 1)
        self.assertFalse(self.plik_push.exists())
        self.statusy.clear()
        self.zegar.przesun(60)
        self.p.sprawdz(stan)
        self.assertEqual((len(self.poczta_wyslane), len(self.tresci_push())), (1, 2))

    def test_bez_adresu_poczty_dziala_sam_push(self) -> None:
        self.email = None
        self.po_oknie(self.stan(pozycja()))
        self.assertEqual((self.poczta_wyslane, len(self.tresci_push())), ([], 1))
        self.assertFalse(self.plik.exists())

    def test_bez_urzadzen_push_nie_oznacza_pozycji_jako_wyslanej(self) -> None:
        self.profil.usun_subskrypcje(self.profil.subskrypcje()[0]["id"])
        stan = self.stan(pozycja())
        self.po_oknie(stan)
        self.assertEqual(self.wyslane, [])
        self.assertFalse(self.plik_push.exists())
        self.dodaj("https://updates.push.services.mozilla.com/wpush/v2/inny", "Komputer")
        self.zegar.przesun(60)
        self.p.sprawdz(stan)
        self.assertEqual(len(self.wyslane), 1)

    def test_adres_centrum_nie_zatwierdza_niczego(self) -> None:
        self.assertEqual(adres_centrum("danaco-server"), "/#/serwer/danaco-server/centrum-napraw")
        self.assertEqual(adres_centrum("a b"), "/#/serwer/a%20b/centrum-napraw")


class TestNieudanychNapraw(PodstawaPowiadomienNapraw):
    def nieudana(self, **pola: Any) -> dict[str, Any]:
        run = {"message": "Usługa uruchomiona.", "failure": "ActiveState: oczekiwano „active”, jest „failed/failed”",
               "checks": [{"nazwa": "ActiveState", "oczekiwane": "active", "zaobserwowane": "failed/failed", "ok": False}, {"nazwa": "NRestarts", "oczekiwane": "≤ 2", "zaobserwowane": "2", "ok": True}]}
        return pozycja("rep-20261009224905-eeeeeeee", "failed", run=run, **pola)

    def test_nieudana_naprawa_od_razu_pushem_i_e_mailem_z_kontrola_ktora_nie_przeszla(self) -> None:
        stan = self.stan(recent=(self.nieudana(),))
        self.assertEqual(self.p.sprawdz(stan)["nieudane"], ["rep-20261009224905-eeeeeeee"])
        (push,) = self.tresci_push()
        self.assertEqual(push["tytul"], "Naprawa nieudana: Uruchom usługę (danaco-nexus)")
        self.assertIn("ActiveState: oczekiwano „active”, jest „failed/failed”", push["tresc"])
        self.assertNotIn("NRestarts", push["tresc"])
        (poczta,) = self.poczta_wyslane
        self.assertEqual(poczta["Subject"], "Naprawa nieudana: Uruchom usługę (danaco-nexus)")
        tekst = poczta.get_body(("plain",)).get_content()
        self.assertIn("Kontrola, która nie przeszła: ActiveState", tekst)
        self.assertIn("Otwórz Centrum napraw", tekst)

    def test_jedna_wiadomosc_na_pozycje_i_bez_powtorzen(self) -> None:
        druga = pozycja("rep-20261009224906-ffffffff", "failed", name="Zatrzymaj kontener", run={"failure": "Kontener nadal działa."})
        stan = self.stan(recent=(self.nieudana(), druga))
        self.assertEqual(len(self.p.sprawdz(stan)["nieudane"]), 2)
        self.assertEqual((len(self.poczta_wyslane), len(self.tresci_push())), (2, 2))
        self.assertEqual(self.p.sprawdz(stan)["nieudane"], [])
        self.zegar.przesun(7200)
        self.assertEqual(self.p.sprawdz(stan)["nieudane"], [])
        self.assertEqual(len(self.poczta_wyslane), 2)

    def test_wylaczone_powiadomienia_o_nieudanych(self) -> None:
        self.ust = ustawienia_probne(self.katalog, repair_queue={"enabled": True, "notify": {"on_failed": False}})
        self.assertEqual(self.p.sprawdz(self.stan(recent=(self.nieudana(),)))["nieudane"], [])
        self.assertEqual((self.poczta_wyslane, self.wyslane), ([], []))

    def test_nieudana_naprawa_powiadamia_takze_przy_wyciszonym_alarmie(self) -> None:
        wyciszony = {"id": "usluga:danaco-x.service:ostrzezenie", "poziom": "ostrzezenie", "wyciszony": {"od": "2026-10-09T22:00:00Z", "do": "2099-01-01T00:00:00Z"}}
        self.assertEqual(len(self.p.sprawdz(self.stan(recent=(self.nieudana(),), alarmy=(wyciszony,)))["nieudane"]), 1)

    def test_porazke_zglasza_alarm_naprawa_nieudana_wiec_ta_wiadomosc_nie_idzie_drugi_raz(self) -> None:
        alarm = {"id": "naprawa:rep-20261009224905-eeeeeeee:krytyczny", "poziom": "krytyczny", "obszar": "naprawa", "tekst": "Naprawa nie powiodła się."}
        stan = self.stan(recent=(self.nieudana(),), alarmy=(alarm,))
        self.assertEqual(self.p.sprawdz(stan)["nieudane"], [])
        self.assertEqual((self.poczta_wyslane, self.wyslane), ([], []))
        # Po zniknięciu alarmu ta sama porażka nie wraca jako spóźniona wiadomość.
        self.zegar.przesun(7200)
        self.assertEqual(self.p.sprawdz(self.stan(recent=(self.nieudana(),)))["nieudane"], [])
        self.assertEqual((self.poczta_wyslane, self.wyslane), ([], []))

    def test_porazka_z_wyciszonym_alarmem_naprawy_idzie_wiadomoscia_naprawy(self) -> None:
        alarm = {"id": "naprawa:rep-20261009224905-eeeeeeee:krytyczny", "poziom": "krytyczny", "obszar": "naprawa", "tekst": "x",
                 "wyciszony": {"od": "2026-10-09T22:00:00Z", "do": "2099-01-01T00:00:00Z"}}
        self.assertEqual(len(self.p.sprawdz(self.stan(recent=(self.nieudana(),), alarmy=(alarm,)))["nieudane"]), 1)

    def test_swieza_porazka_bez_alarmu_czeka_chwile_na_alarm_a_potem_idzie_sama(self) -> None:
        from danaco_diagnostic.context import iso

        stan = self.stan(recent=(self.nieudana(updated_at=iso(self.zegar())),))
        self.assertEqual(self.p.sprawdz(stan)["nieudane"], [])
        self.zegar.przesun(30)
        self.assertEqual(self.p.sprawdz(stan)["nieudane"], [])
        self.zegar.przesun(20)
        self.assertEqual(self.p.sprawdz(stan)["nieudane"], ["rep-20261009224905-eeeeeeee"])

    def test_zweryfikowana_naprawa_tylko_pushem_i_tylko_gdy_wlaczone(self) -> None:
        zweryfikowana = pozycja("rep-20261009224907-aaaabbbb", "verified")
        stan = self.stan(recent=(zweryfikowana,))
        self.assertEqual(self.p.sprawdz(stan)["zweryfikowane"], [])
        self.ust = ustawienia_probne(self.katalog, repair_queue={"enabled": True, "notify": {"on_verified": True}})
        self.assertEqual(self.p.sprawdz(stan)["zweryfikowane"], ["rep-20261009224907-aaaabbbb"])
        self.assertEqual(self.poczta_wyslane, [])
        (push,) = self.tresci_push()
        self.assertEqual(push["tytul"], "Naprawa zweryfikowana: Uruchom usługę (danaco-nexus)")
        self.assertEqual(self.p.sprawdz(stan)["zweryfikowane"], [])


class TestDopiskuDoAlarmu(PodstawaPowiadomienNapraw):
    """Wiadomość o alarmie krytycznym z gotową naprawą ma dodatkowy wiersz zamiast drugiej, niezależnej wiadomości."""

    def test_alarm_z_gotowa_naprawa_dostaje_wiersz_o_naprawie_bez_linku_zatwierdzajacego(self) -> None:
        alarm = {"id": "usluga:danaco-x.service:krytyczny", "poziom": "krytyczny", "tekst": "Usługa danaco-x.service restartuje się w kółko.", "rada": "Sprawdź dziennik.",
                 "naprawa": {"id": "rep-20261009224900-1a2b3c4d", "state": "ready", "name": "Zatrzymaj usługę"}}
        stan = {"serwery": {"danaco-nexus": {"osiagalny": True, "alarmy": [alarm]}}}
        p = PowiadomieniaAlarmow(self.katalog / "alarmy.json", self.poczta, lambda: self.email, zegar=self.zegar, push=self.push, plik_push=self.katalog / "alarmy-push.json")
        p.sprawdz(stan)
        self.zegar.przesun(180)
        self.assertEqual(p.sprawdz(stan), ["danaco-nexus|usluga:danaco-x.service:krytyczny"])
        tekst = self.poczta_wyslane[0].get_body(("plain",)).get_content()
        self.assertIn("Naprawa przygotowana: Zatrzymaj usługę — zatwierdź w Centrum napraw.", tekst)
        self.assertNotIn("http", tekst.split("Naprawa przygotowana")[1].split("\n")[0])
        self.assertIn("Naprawa przygotowana: Zatrzymaj usługę", self.tresci_push()[0]["tresc"])

    def test_alarm_bez_naprawy_albo_z_naprawa_w_innym_stanie_nie_ma_wiersza(self) -> None:
        for naprawa in (None, {"id": "x", "state": "approved", "name": "Zatrzymaj usługę"}, {"id": "x", "state": "ready"}):
            with self.subTest(naprawa=naprawa):
                alarm = {"id": "a:b:krytyczny", "poziom": "krytyczny", "tekst": "Tekst alarmu."}
                if naprawa is not None:
                    alarm["naprawa"] = naprawa
                (_, tekst, _), = PowiadomieniaAlarmow._aktualne({"serwery": {"s": {"osiagalny": True, "alarmy": [alarm]}}}).values()
                self.assertEqual(tekst, "Tekst alarmu.")


if __name__ == "__main__":
    import unittest

    unittest.main()
