# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import json
import threading
from typing import Any

from danaco_diagnostic.log import dziennik
from danaco_diagnostic.context import iso
from danaco_diagnostic.pages import MonitorStron
from danaco_diagnostic.page_targets import Cel
from danaco_diagnostic.page_probes import Wynik

from .base import FalszywyZegar, PrzypadekZKatalogiem, ustawienia_probne

CADDYFILE = """
a.test {
	reverse_proxy 127.0.0.1:3000
}
b.test {
	reverse_proxy 127.0.0.1:3001
}
test.c.test {
	respond 401
}
"""
DOBRY = Wynik(kod=200, czas_ms=80, certyfikat_dni=60, adres_ip="203.0.113.10")


class PustyResolwer:
    def rozwiaz(self, nazwa: str, typ: str) -> list:
        return []


class Scenariusz:
    """Zaprogramowane odpowiedzi sondy: host → kolejne wyniki (ostatni powtarzany); host bez wpisu odpowiada poprawnie."""

    def __init__(self) -> None:
        self.wyniki: dict[str, list[Wynik]] = {}
        self.wywolania: list[str] = []
        self.wyjatek_dla: set[str] = set()
        self.blokada = threading.Lock()

    def ustaw(self, host: str, *wyniki: Wynik) -> None:
        self.wyniki[host] = list(wyniki)

    def __call__(self, cel: Cel, resolwer: Any, ust: Any, ehlo: str) -> Wynik:
        with self.blokada:
            self.wywolania.append(cel.id)
            if cel.host in self.wyjatek_dla:
                raise RuntimeError("awaria sondy")
            kolejka = self.wyniki.get(cel.host)
            if not kolejka:
                return Wynik(kod=cel.kody[0], czas_ms=80, certyfikat_dni=60, adres_ip="203.0.113.10")
            return kolejka.pop(0) if len(kolejka) > 1 else kolejka[0]


class PrzypadekMonitora(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.zegar = FalszywyZegar(1_800_000_000.0)
        self.scenariusz = Scenariusz()
        (self.katalog / "Caddyfile").write_text(CADDYFILE, encoding="utf-8")
        self.sasiedzi: dict[str, tuple[dict | None, float | None]] = {}
        self.ust = self.ustawienia()
        self.monitor = self.nowy_monitor()

    def ustawienia(self, **strony: Any):
        pola = {
            "wlaczone": True, "adresy_wlasne": ["203.0.113.10"], "pliki_caddy": [str(self.katalog / "Caddyfile")], "ponowienia": 1,
            "odstep_ponowien_s": 0, "potwierdzenia": 2, "potwierdzenia_uwagi": 3, "co_ile_s": 120, "prog_skupienia": 3,
        }
        pola.update(strony)
        return ustawienia_probne(self.katalog, strony=pola, sasiedzi=[{"serwer": "danaco-server", "adresy": []}])

    def nowy_monitor(self) -> MonitorStron:
        monitor = MonitorStron(lambda: self.ust, lambda: self.sasiedzi, threading.Event(), zegar=self.zegar, sonda=self.scenariusz)
        monitor._resolwer = (self.ust.strony.resolwery, PustyResolwer())
        return monitor

    def cykl(self, ile: int = 1, odstep_s: float = 120.0) -> dict[str, Any]:
        for _ in range(ile):
            self.zegar.przesun(odstep_s)
            self.monitor.cykl()
        return self.monitor.sekcja()

    @staticmethod
    def wynik(sekcja: dict[str, Any], id_celu: str, droga: str = "lokalnie") -> dict[str, Any]:
        return next(w for w in sekcja["wyniki"] if w["id"] == id_celu and w["droga"] == droga)

    def szczegoly(self, id_celu: str, droga: str = "lokalnie") -> dict[str, Any]:
        return next(s for s in self.monitor.szczegoly(id_celu) if s["droga"] == droga)

    def sekcja_sasiada(self, cele: list[Cel], wyniki_zewnetrzne: list[str], zmierzono: float | None = None) -> dict[str, Any]:
        teraz = self.zegar.teraz if zmierzono is None else zmierzono
        return {"dostepne": True, "zmierzono": iso(teraz), "cele": [c.do_slownika() for c in cele],
                "wyniki": [{"id": i, "droga": "zewnatrz", "stan": "ok"} for i in wyniki_zewnetrzne]}


class TestCykluSprawdzania(PrzypadekMonitora):
    def test_cele_z_caddy_sa_sprawdzane_lokalnie_a_sekcja_je_publikuje(self) -> None:
        sekcja = self.cykl()
        self.assertTrue(sekcja["dostepne"])
        self.assertEqual([c["id"] for c in sekcja["cele"]], ["https:a.test", "https:b.test", "https:test.c.test"])
        self.assertEqual({w["droga"] for w in sekcja["wyniki"]}, {"lokalnie"})
        wynik = self.wynik(sekcja, "https:a.test")
        self.assertEqual((wynik["stan"], wynik["potwierdzony"], wynik["kod"], wynik["certyfikat_dni"]), ("ok", "ok", 200, 60))
        self.assertEqual(sekcja["adresy_wlasne"], ["203.0.113.10"])
        json.dumps(sekcja)

    def test_wylaczone_sprawdzanie_nic_nie_robi(self) -> None:
        self.ust = self.ustawienia(wlaczone=False)
        self.monitor = self.nowy_monitor()
        self.monitor.cykl()
        self.assertEqual(self.scenariusz.wywolania, [])
        self.assertFalse(self.monitor.sekcja()["dostepne"])

    def test_pierwsza_nieudana_proba_jest_powtorzona_a_alarm_dopiero_po_potwierdzeniu(self) -> None:
        self.scenariusz.ustaw("a.test", Wynik(blad="odmowa"))
        sekcja = self.cykl()
        self.assertEqual(self.scenariusz.wywolania.count("https:a.test"), 2)
        wynik = self.wynik(sekcja, "https:a.test")
        self.assertEqual((wynik["stan"], wynik["potwierdzony"], wynik["nieudane_z_rzedu"]), ("uwaga", "nieznany", 1))
        self.assertEqual(sekcja["alarmy"], [])
        sekcja = self.cykl()
        wynik = self.wynik(sekcja, "https:a.test")
        self.assertEqual((wynik["stan"], wynik["potwierdzony"], wynik["poziom_alarmu"]), ("blad", "blad", "krytyczny"))
        alarm = sekcja["alarmy"][0]
        self.assertEqual((alarm["poziom"], alarm["cel"]), ("krytyczny", "https:a.test"))
        self.assertIn("Strona a.test nie działa od", alarm["tekst"])
        self.assertIn("Serwer odmówił połączenia", alarm["tekst"])
        self.assertIn("danaco-nexus", alarm["rada"])

    def test_chwilowy_blad_ktory_ustapil_w_powtorce_nie_liczy_sie_jako_awaria(self) -> None:
        self.scenariusz.ustaw("a.test", Wynik(blad="polaczenie-zerwane"), DOBRY)
        sekcja = self.cykl()
        wynik = self.wynik(sekcja, "https:a.test")
        self.assertEqual((wynik["stan"], wynik["nieudane_z_rzedu"], wynik["dostepnosc"]["h24"]), ("ok", 0, 100.0))

    def test_alarm_znika_po_powrocie_a_przerwa_trafia_do_historii_z_czasem_trwania(self) -> None:
        self.scenariusz.ustaw("a.test", Wynik(blad="odmowa"))
        self.cykl(3)
        self.assertEqual(len(self.monitor.sekcja()["alarmy"]), 1)
        poczatek = self.zegar.teraz
        self.scenariusz.ustaw("a.test", DOBRY)
        sekcja = self.cykl()
        self.assertEqual(sekcja["alarmy"], [])
        wynik = self.wynik(sekcja, "https:a.test")
        self.assertEqual(wynik["stan"], "ok")
        przerwa = self.szczegoly("https:a.test")["przerwy"][0]
        self.assertIsNotNone(przerwa["do"])
        self.assertEqual(przerwa["powod"], "Serwer odmówił połączenia — usługa na tym porcie nie działa.")
        self.assertLess(przerwa["do"], iso(poczatek + 121))
        self.assertLess(wynik["dostepnosc"]["h24"], 100.0)

    def test_sprawdzenia_ktorych_nie_dalo_sie_wykonac_nie_zmieniaja_stanu(self) -> None:
        self.scenariusz.ustaw("a.test", Wynik(blad="dns-blad"))
        sekcja = self.cykl(3)
        wynik = self.wynik(sekcja, "https:a.test")
        self.assertEqual((wynik["stan"], wynik["potwierdzony"], wynik["dostepnosc"]["h24"]), ("nieznany", "nieznany", None))
        self.assertEqual(sekcja["alarmy"], [])

    def test_uwaga_wymaga_trzech_kolejnych_cykli_i_nie_jest_awaria(self) -> None:
        self.scenariusz.ustaw("a.test", Wynik(kod=200, czas_ms=80, certyfikat_dni=5))
        sekcja = self.cykl(2)
        self.assertEqual(sekcja["alarmy"], [])
        sekcja = self.cykl()
        alarm = sekcja["alarmy"][0]
        self.assertEqual(alarm["poziom"], "ostrzezenie")
        self.assertIn("Certyfikat wygasa za 5 dni.", alarm["tekst"])
        self.assertIn("odnowić się sam", alarm["rada"])
        self.assertEqual(self.wynik(sekcja, "https:a.test")["dostepnosc"]["h24"], 100.0)

    def test_cele_testowe_daja_alarmy_tylko_na_poziomie_informacji(self) -> None:
        self.scenariusz.ustaw("test.c.test", Wynik(blad="odmowa"))
        sekcja = self.cykl(2)
        self.assertEqual([(a["poziom"], a["cel"]) for a in sekcja["alarmy"]], [("informacja", "https:test.c.test")])

    def test_blad_sprawdzenia_jednego_celu_nie_zatrzymuje_pozostalych(self) -> None:
        wpisy: list[str] = []
        dziennik.ustaw_odbiorce(lambda _, tekst: wpisy.append(tekst))
        self.addCleanup(dziennik.ustaw_odbiorce, None)
        self.scenariusz.wyjatek_dla = {"a.test"}
        sekcja = self.cykl()
        self.assertEqual({w["id"] for w in sekcja["wyniki"]}, {"https:b.test", "https:test.c.test"})
        self.assertTrue(any("strony-https:a.test" in w for w in wpisy), wpisy)

    def test_wiele_awarii_jednego_serwera_to_jeden_alarm_zbiorczy(self) -> None:
        for host in ("a.test", "b.test", "test.c.test"):
            self.scenariusz.ustaw(host, Wynik(blad="limit-czasu"))
        self.ust = self.ustawienia(prog_skupienia=2, grupy={"testowe": [], "poczta": []})
        self.monitor = self.nowy_monitor()
        sekcja = self.cykl(2)
        self.assertEqual(len(sekcja["alarmy"]), 1)
        alarm = sekcja["alarmy"][0]
        self.assertEqual((alarm["poziom"], alarm["cel"]), ("krytyczny", "danaco-nexus"))
        self.assertEqual(alarm["tekst"], "Nie działają strony i usługi serwera danaco-nexus (3): a.test, b.test, test.c.test.")

    def test_historia_przechodzi_przez_restart_uslugi(self) -> None:
        self.scenariusz.ustaw("a.test", Wynik(blad="odmowa"))
        self.cykl(2)
        self.monitor = self.nowy_monitor()
        sekcja = self.cykl()
        wynik = self.wynik(sekcja, "https:a.test")
        self.assertEqual((wynik["potwierdzony"], wynik["nieudane_z_rzedu"]), ("blad", 3))
        przerwy = self.szczegoly("https:a.test")["przerwy"]
        self.assertEqual(len(przerwy), 1)
        self.assertEqual(sekcja["alarmy"][0]["od"], przerwy[0]["od"])

    def test_szereg_czasow_odpowiedzi_i_dostepnosc_sa_w_szczegolach_a_sekcja_ich_nie_niesie(self) -> None:
        self.scenariusz.ustaw("a.test", Wynik(kod=200, czas_ms=100), Wynik(kod=200, czas_ms=300), Wynik(blad="odmowa"), Wynik(blad="odmowa"), Wynik(blad="odmowa"), DOBRY)
        sekcja = self.cykl(4)
        wynik = self.wynik(sekcja, "https:a.test")
        self.assertEqual(self.szczegoly("https:a.test")["szereg"], [100, 300, None, 80])
        self.assertEqual(wynik["dostepnosc"]["d30"], 75.0)
        self.assertFalse({"szereg", "przerwy"} & wynik.keys())

    def test_szczegoly_nieznanego_celu_sa_puste(self) -> None:
        self.cykl()
        self.assertEqual(self.monitor.szczegoly("https:nie-ma.test"), [])

    def test_zapis_historii_jest_rzadki_ale_zmiana_stanu_zapisuje_od_razu(self) -> None:
        plik = self.ust.katalog_danych / "pages-history.json"
        self.cykl()
        zapis = plik.stat().st_mtime_ns
        self.cykl(2)
        self.assertEqual(plik.stat().st_mtime_ns, zapis)
        self.scenariusz.ustaw("a.test", Wynik(blad="odmowa"))
        self.cykl(2)
        zapisane = json.loads(plik.read_text(encoding="utf-8"))["cele"]["lokalnie|https:a.test"]
        self.assertEqual(zapisane["przerwy"][0]["do"], None)


class TestKrzyzowegoSprawdzania(PrzypadekMonitora):
    def cele_sasiada(self) -> list[Cel]:
        return [
            Cel(id=f"https:{h}", nazwa=h, typ="https", grupa="witryny", rodzaj="witryna", host=h, serwer="danaco-server", adresy_oczekiwane=("198.51.100.7",))
            for h in ("x.test", "y.test")
        ]

    def test_cele_drugiego_serwera_sa_sprawdzane_z_zewnatrz(self) -> None:
        self.sasiedzi["danaco-server"] = (self.sekcja_sasiada(self.cele_sasiada(), []), self.zegar.teraz)
        sekcja = self.cykl()
        zewnetrzne = [w["id"] for w in sekcja["wyniki"] if w["droga"] == "zewnatrz"]
        self.assertEqual(sorted(zewnetrzne), ["https:x.test", "https:y.test"])
        self.assertEqual(sorted(c["id"] for c in sekcja["cele"]), ["https:a.test", "https:b.test", "https:test.c.test", "https:x.test", "https:y.test"])

    def test_nie_sprawdzamy_celow_innego_serwera_niz_sasiad_ani_wylaczonego(self) -> None:
        obce = [Cel(id="https:obcy.test", nazwa="obcy.test", typ="https", grupa="witryny", rodzaj="witryna", host="obcy.test", serwer="danaco-nexus")]
        self.sasiedzi["danaco-server"] = (self.sekcja_sasiada(obce, []), self.zegar.teraz)
        sekcja = self.cykl()
        self.assertEqual([w for w in sekcja["wyniki"] if w["droga"] == "zewnatrz"], [])

    def test_alarm_o_celu_drugiego_serwera_powstaje_z_wyniku_z_zewnatrz(self) -> None:
        self.sasiedzi["danaco-server"] = (self.sekcja_sasiada(self.cele_sasiada(), []), self.zegar.teraz)
        self.scenariusz.ustaw("x.test", Wynik(blad="limit-czasu"))
        sekcja = self.cykl(2)
        alarm = sekcja["alarmy"][0]
        self.assertEqual((alarm["poziom"], alarm["cel"]), ("krytyczny", "https:x.test"))
        self.assertIn("sprawdzono z zewnątrz", alarm["tekst"])
        self.assertIn("danaco-server", alarm["rada"])

    def test_wlasny_cel_nie_daje_alarmu_gdy_drugi_serwer_widzi_go_z_zewnatrz(self) -> None:
        self.scenariusz.ustaw("a.test", Wynik(blad="odmowa"))
        self.sasiedzi["danaco-server"] = (self.sekcja_sasiada([], ["https:a.test", "https:b.test", "https:test.c.test"]), self.zegar.teraz)
        sekcja = self.cykl(3)
        self.assertEqual(sekcja["alarmy"], [])

    def test_wlasne_cele_nie_sa_sprawdzane_lokalnie_gdy_drugi_serwer_ma_swieze_wyniki_z_zewnatrz(self) -> None:
        self.sasiedzi["danaco-server"] = (self.sekcja_sasiada([], ["https:a.test", "https:b.test"]), self.zegar.teraz)
        sekcja = self.cykl()
        self.assertEqual(sorted(self.scenariusz.wywolania), ["https:test.c.test"])
        self.assertEqual([w["id"] for w in sekcja["wyniki"]], ["https:test.c.test"])
        self.assertEqual([c["id"] for c in sekcja["cele"]], ["https:a.test", "https:b.test", "https:test.c.test"])

    def test_wlasne_cele_wracaja_do_sprawdzania_lokalnego_gdy_wyniki_drugiego_serwera_sa_nieswieze(self) -> None:
        self.sasiedzi["danaco-server"] = (self.sekcja_sasiada([], ["https:a.test", "https:b.test", "https:test.c.test"]), self.zegar.teraz)
        self.cykl()
        self.assertEqual(self.scenariusz.wywolania, [])
        self.zegar.przesun(3600)
        sekcja = self.cykl()
        self.assertEqual(sorted(w["id"] for w in sekcja["wyniki"]), ["https:a.test", "https:b.test", "https:test.c.test"])

    def test_pominiecie_sprawdzania_lokalnego_nie_kasuje_historii_celu(self) -> None:
        self.cykl()
        self.sasiedzi["danaco-server"] = (self.sekcja_sasiada([], ["https:a.test"]), self.zegar.teraz)
        self.cykl()
        self.assertIn("lokalnie|https:a.test", self.monitor._historia._cele)

    def test_wlasny_cel_daje_alarm_gdy_wyniki_drugiego_serwera_sa_nieswieze_albo_ich_brak(self) -> None:
        self.scenariusz.ustaw("a.test", Wynik(blad="odmowa"))
        self.sasiedzi["danaco-server"] = (self.sekcja_sasiada([], ["https:a.test"], zmierzono=self.zegar.teraz - 3600), self.zegar.teraz - 3600)
        sekcja = self.cykl(3)
        self.assertEqual([a["cel"] for a in sekcja["alarmy"]], ["https:a.test"])
        self.assertIn("z tego samego serwera", sekcja["alarmy"][0]["tekst"])

    def test_wlasny_cel_daje_alarm_gdy_stan_sasiada_jest_swiezy_ale_jego_pomiar_stary(self) -> None:
        self.scenariusz.ustaw("a.test", Wynik(blad="odmowa"))
        self.sasiedzi["danaco-server"] = (self.sekcja_sasiada([], ["https:a.test"], zmierzono=self.zegar.teraz - 3600), self.zegar.teraz + 360)
        sekcja = self.cykl(3)
        self.assertEqual([a["cel"] for a in sekcja["alarmy"]], ["https:a.test"])

    def test_cele_sasiada_sa_zapisane_na_dysku_i_uzywane_po_restarcie_bez_jego_stanu(self) -> None:
        self.sasiedzi["danaco-server"] = (self.sekcja_sasiada(self.cele_sasiada(), []), self.zegar.teraz)
        self.cykl()
        self.sasiedzi.clear()
        self.monitor = self.nowy_monitor()
        sekcja = self.cykl()
        self.assertEqual(sorted(w["id"] for w in sekcja["wyniki"] if w["droga"] == "zewnatrz"), ["https:x.test", "https:y.test"])

    def test_gdy_sasiad_nie_publikuje_sprawdzania_jego_cele_znikaja(self) -> None:
        self.sasiedzi["danaco-server"] = (self.sekcja_sasiada(self.cele_sasiada(), []), self.zegar.teraz)
        self.cykl()
        self.sasiedzi["danaco-server"] = ({"dostepne": False, "powod": "wyłączone"}, self.zegar.teraz)
        sekcja = self.cykl()
        self.assertEqual([w for w in sekcja["wyniki"] if w["droga"] == "zewnatrz"], [])

    def test_awaria_calego_serwera_to_jeden_alarm_zbiorczy_z_nazwami(self) -> None:
        cele = [
            Cel(id=f"https:{h}.test", nazwa=f"{h}.test", typ="https", grupa="witryny", rodzaj="witryna", host=f"{h}.test", serwer="danaco-server")
            for h in ("p", "q", "r", "s", "t")
        ]
        self.sasiedzi["danaco-server"] = (self.sekcja_sasiada(cele, []), self.zegar.teraz)
        for c in cele:
            self.scenariusz.ustaw(c.host, Wynik(blad="limit-czasu"))
        sekcja = self.cykl(2)
        zbiorcze = [a for a in sekcja["alarmy"] if a["cel"] == "danaco-server"]
        self.assertEqual(len(zbiorcze), 1)
        self.assertEqual([a for a in sekcja["alarmy"] if a["cel"] != "danaco-server"], [])
        self.assertEqual(zbiorcze[0]["tekst"], "Nie działają strony i usługi serwera danaco-server (5): p.test, q.test, r.test, s.test, t.test.")
