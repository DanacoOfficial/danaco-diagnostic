# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import json
import time
import unittest
from datetime import datetime, timedelta, timezone

from danaco_diagnostic import alerts as alarmy, alert_history
from danaco_diagnostic.context import czas_trwania, iso, zakoncz_zdanie

from .base import PrzypadekZKatalogiem

GIB = 1024**3


def stan_zdrowy() -> dict:
    return {
        "procesor": {"watki": 8, "uzycie_proc": 5.0, "obciazenie": [0.5, 0.4, 0.3], "psi": {"cpu_some10": 0.0, "pamiec_full10": 0.0, "io_full10": 0.0}},
        "pamiec": {"razem_b": 100 * GIB, "dostepne_b": 60 * GIB, "swap_razem_b": 16 * GIB, "swap_uzyte_b": 0, "wymiana_we_na_s": 0.0, "wymiana_wy_na_s": 0.0, "oom_od_rozruchu": 0},
        "dyski": [{"punkt": "/", "uzycie_proc": 50.0, "inody_proc": 10.0, "wolne_b": 10 * GIB}],
        "uslugi": [], "kontenery": {"dostepne": True, "lista": []},
        "procesy": {"zombie": [], "sieroty": [], "zapomniane": [], "wiszace": [], "zatrzymane": []},
        "maszyny": {"dostepne": True, "strefy": []},
        "siec": {"interfejsy": [], "wireguard": {"jest": True, "peery": []}, "sasiedzi": [], "monitoring_sieci": None},
        "kosz": {"dostepne": True, "rozmiar_b": 0, "wpisy": 0, "nastepne_czyszczenie": None},
    }


class TestCzasuTrwania(unittest.TestCase):
    def test_skroty_jak_na_stronie(self):
        self.assertEqual(czas_trwania(40), "40 s")
        self.assertEqual(czas_trwania(5 * 60), "5 min")
        self.assertEqual(czas_trwania(2 * 3600), "2 godz.")
        self.assertEqual(czas_trwania(2 * 3600 + 15 * 60), "2 godz. 15 min")
        self.assertEqual(czas_trwania(86400), "1 dzień")
        self.assertEqual(czas_trwania(3 * 86400 + 4 * 3600), "3 dni 4 godz.")

    def test_jedna_kropka_po_skrocie(self):
        self.assertEqual(zakoncz_zdanie(f"Trwa od {czas_trwania(7200)}"), "Trwa od 2 godz.")
        self.assertEqual(zakoncz_zdanie(f"Trwa od {czas_trwania(300)}"), "Trwa od 5 min.")


class TestAlarmow(PrzypadekZKatalogiem):
    def alarmy(self, stan: dict, k=None) -> list[dict]:
        k = k or self.kontekst(wykonawca=lambda argv, czas_s: (0, ""))
        return alarmy.zbierz(k, stan)

    def test_zdrowy_serwer_nie_ma_alarmow(self) -> None:
        self.assertEqual(self.alarmy(stan_zdrowy()), [])

    def test_dysk_i_inody(self) -> None:
        stan = stan_zdrowy()
        stan["dyski"] = [
            {"punkt": "/danaco-nexus", "uzycie_proc": 96.0, "inody_proc": 91.0, "wolne_b": 3 * GIB},
            {"punkt": "/boot", "uzycie_proc": 88.0, "inody_proc": None, "wolne_b": GIB},
        ]
        wynik = self.alarmy(stan)
        poziomy = {(a["cel"], a["poziom"]) for a in wynik}
        self.assertEqual(poziomy, {("/danaco-nexus", "krytyczny"), ("/boot", "ostrzezenie"), ("/danaco-nexus", "ostrzezenie")})
        self.assertIn("Dysk /danaco-nexus jest zapełniony w 96%", next(a["tekst"] for a in wynik if a["poziom"] == "krytyczny"))
        self.assertEqual(wynik[0]["poziom"], "krytyczny")

    def test_pamiec_dostepna_swap_i_oom(self) -> None:
        stan = stan_zdrowy()
        stan["pamiec"].update({"dostepne_b": 4 * GIB, "swap_uzyte_b": 12 * GIB, "oom_od_rozruchu": 4})
        wynik = [(a["obszar"], a["poziom"], a["tekst"]) for a in self.alarmy(stan)]
        krytyczne = [t for _, poziom, t in wynik if poziom == "krytyczny"]
        self.assertEqual(len(krytyczne), 1)
        self.assertIn("4,0%", krytyczne[0])
        informacje = [t for _, poziom, t in wynik if poziom == "informacja"]
        self.assertTrue(any("(swap) jest zajęta w 75%" in t for t in informacje))
        self.assertTrue(any("musiał zamknąć 4 procesy" in t for t in informacje))

    def test_intensywna_wymiana_strony(self) -> None:
        stan = stan_zdrowy()
        stan["pamiec"].update({"swap_uzyte_b": 12 * GIB, "wymiana_we_na_s": 3000.0, "wymiana_wy_na_s": 2500.0})
        wynik = self.alarmy(stan)
        self.assertEqual([(a["poziom"], "przenosi dane między pamięcią a dyskiem" in a["tekst"]) for a in wynik if a["obszar"] == "pamiec"], [("krytyczny", True)])

    def test_obciazenie_i_psi(self) -> None:
        stan = stan_zdrowy()
        stan["procesor"].update({"obciazenie": [20.0, 10.0, 5.0]})
        stan["procesor"]["psi"] = {"cpu_some10": 30.0, "pamiec_full10": 2.0, "io_full10": 48.0}
        wynik = {(a["obszar"], a["poziom"]) for a in self.alarmy(stan)}
        self.assertEqual(wynik, {("procesor", "krytyczny"), ("procesor", "ostrzezenie"), ("pamiec", "ostrzezenie"), ("dysk", "krytyczny")})

    def test_uslugi_kontenery_procesy(self) -> None:
        stan = stan_zdrowy()
        stan["uslugi"] = [
            {"jednostka": "danaco-a.service", "stan": "awaria", "uwaga": "Przyczyna: program usługi zakończył pracę z błędem.", "od": "2026-10-03T05:00:00Z"},
            {"jednostka": "danaco-b.service", "stan": "uruchamia", "pod_stan": "auto-restart"},
            {"jednostka": "danaco-e.service", "stan": "uruchamia", "pod_stan": "auto-restart", "restarty": 2},
            {"jednostka": "danaco-f.service", "stan": "uruchamia", "pod_stan": "auto-restart", "restarty": 7},
            {"jednostka": "danaco-c.service", "stan": "zatrzymana", "od": None},
            {"jednostka": "danaco-d.service", "stan": "dziala"},
            {"jednostka": "danaco-g.service", "stan": "zatrzymana", "dodatkowa": True},
            {"jednostka": "danaco-h.service", "stan": "awaria", "dodatkowa": True},
        ]
        stan["kontenery"]["lista"] = [
            {"nazwa": "k1", "stan": "restartuje", "zdrowie": None, "kod_wyjscia": 1, "od": None},
            {"nazwa": "k2", "stan": "dziala", "zdrowie": "chory", "kod_wyjscia": None, "od": None},
            {"nazwa": "k3", "stan": "zatrzymany", "zdrowie": None, "kod_wyjscia": 0, "od": None},
            {"nazwa": "k4", "stan": "zatrzymany", "zdrowie": None, "kod_wyjscia": 1, "od": "2026-10-03T00:00:00Z"},
            {"nazwa": "k5", "stan": "zatrzymany", "zdrowie": None, "kod_wyjscia": 143, "od": None},
            {"nazwa": "k6", "stan": "zatrzymany", "zdrowie": None, "kod_wyjscia": 137, "oom": True, "od": None},
        ]
        stare = iso(time.time() - 3 * 86400)
        stan["procesy"] = {
            "zombie": [{"pid": 5, "nazwa": "setup.sh", "od": stare, "rodzic": {"nazwa": "minio"}}, {"pid": 6, "nazwa": "swiezy", "od": iso(time.time()), "rodzic": None}],
            "sieroty": [{"pid": 7, "nazwa": "node", "pamiec_b": 2 * GIB}, {"pid": 11, "nazwa": "valkey-server", "pamiec_b": 4 * 1024**2}], "zapomniane": [{"pid": 8, "nazwa": "vite", "pamiec_b": GIB}],
            "wiszace": [{"pid": 9, "nazwa": "rsync", "pamiec_b": 0}], "zatrzymane": [{"pid": 10, "nazwa": "vim", "pamiec_b": 0}],
        }
        wynik = self.alarmy(stan)
        cele = {(a["obszar"], a["cel"]): a["poziom"] for a in wynik}
        self.assertEqual(cele[("usluga", "danaco-a.service")], "ostrzezenie")
        # Pętla restartów (auto-restart) to przerwa w działaniu: alarm krytyczny, który idzie e-mailem i pushem.
        self.assertEqual(cele[("usluga", "danaco-b.service")], "krytyczny")
        self.assertNotIn(("usluga", "danaco-e.service"), cele)
        self.assertEqual(cele[("usluga", "danaco-f.service")], "krytyczny")
        self.assertIn("próbowała już 7 razy", next(a["tekst"] for a in wynik if a["cel"] == "danaco-f.service"))
        self.assertEqual(cele[("usluga", "danaco-c.service")], "ostrzezenie")
        self.assertNotIn(("usluga", "danaco-d.service"), cele)
        self.assertNotIn(("usluga", "danaco-g.service"), cele)
        self.assertNotIn(("usluga", "danaco-h.service"), cele)
        self.assertEqual({c for (o, c) in cele if o == "kontener"}, {"k1", "k2", "k4", "k6"})
        self.assertEqual((cele[("kontener", "k1")], cele[("kontener", "k2")]), ("krytyczny", "ostrzezenie"))
        self.assertEqual(cele[("proces", 5)], "informacja")
        self.assertNotIn(("proces", 6), cele)
        self.assertEqual({cele[("proces", p)] for p in (7, 9)}, {"ostrzezenie"})
        self.assertEqual({cele[("proces", p)] for p in (8, 10, 11)}, {"informacja"})
        zombie = next(a for a in wynik if a["cel"] == 5)
        self.assertIn("3 dni", zombie["tekst"])
        self.assertIn("minio", zombie["tekst"])
        awaria = next(a for a in wynik if a["cel"] == "danaco-a.service")
        self.assertEqual(awaria["od"], "2026-10-03T05:00:00Z")
        self.assertEqual(awaria["tekst"], "Usługa danaco-a.service zatrzymała się z błędem. Przyczyna: program usługi zakończył pracę z błędem.")

    def test_siec_wireguard_sasiad_maszyny(self) -> None:
        stan = stan_zdrowy()
        teraz = time.time()
        stan["siec"] = {
            "interfejsy": [
                {"nazwa": "enp7s0", "rola": "vrack", "stan": "wylaczony"}, {"nazwa": "danaco-vrack", "rola": "wireguard", "stan": "brak"},
                {"nazwa": "enp6s0", "rola": "publiczny", "stan": "dziala"},
            ],
            "wireguard": {"jest": True, "peery": [
                {"nazwa": "danaco-server", "ostatnie_uzgodnienie": iso(teraz - 700)},
                {"nazwa": "komputer", "ostatnie_uzgodnienie": iso(teraz - 700)},
                {"nazwa": "nowy", "ostatnie_uzgodnienie": None},
                {"nazwa": "swiezy", "ostatnie_uzgodnienie": iso(teraz - 30)},
            ]},
            "sasiedzi": [{"serwer": "danaco-server", "osiagalny": False, "ostatni_kontakt": iso(teraz - 400), "powod": "Brak połączenia."}],
            "monitoring_sieci": {"dostepne": True, "wiek_s": 900, "sprawdzenia": [{"nazwa": "ping", "stan": "brak", "szczegoly": "timeout"}, {"nazwa": "ok", "stan": "dziala"}]},
        }
        stan["maszyny"]["strefy"] = [{"strefa": "linux", "maszyny": [
            {"gniazdo": 1, "podejrzenie_zawieszenia": True, "powod_podejrzenia": "Start trwa zbyt długo."},
            {"gniazdo": 2, "podejrzenie_zawieszenia": False, "powod_podejrzenia": None}]}]
        wynik = self.alarmy(stan)
        po_celu = {(a["obszar"], json.dumps(a["cel"], sort_keys=True)): a["poziom"] for a in wynik}
        self.assertEqual(po_celu[("siec", '"enp7s0"')], "ostrzezenie")
        self.assertEqual(po_celu[("siec", '"danaco-vrack"')], "ostrzezenie")
        self.assertNotIn(("siec", '"enp6s0"'), po_celu)
        self.assertEqual(po_celu[("siec", '"danaco-server"')], "krytyczny")
        self.assertEqual(po_celu[("siec", '"komputer"')], "informacja")
        self.assertEqual(po_celu[("siec", '"nowy"')], "informacja")
        self.assertNotIn(("siec", '"swiezy"'), po_celu)
        self.assertEqual(po_celu[("sasiad", '"danaco-server"')], "krytyczny")
        self.assertEqual(po_celu[("maszyna", json.dumps({"gniazdo": 1, "strefa": "linux"}, sort_keys=True))], "ostrzezenie")
        self.assertEqual(po_celu[("siec", '"ping"')], "ostrzezenie")
        self.assertTrue(any("Monitoring sieci nie odświeżył wyników od 15 min" in a["tekst"] for a in wynik))
        teksty = {a["cel"]: a["tekst"] for a in wynik if a["obszar"] == "siec"}
        self.assertIn("sieć prywatna serwerów i komputera właściciela", teksty["danaco-vrack"])
        self.assertIn("ostatnie połączenie z serwerem danaco-server było 11 min temu", teksty["danaco-server"])
        self.assertIn("komputer nie łączył się od 11 min — to normalne", teksty["komputer"])

    def test_wireguard_serwer_bez_polaczenia_to_ostrzezenie(self) -> None:
        stan = stan_zdrowy()
        stan["siec"]["wireguard"]["peery"] = [{"nazwa": "danaco-server", "ostatnie_uzgodnienie": None}, {"nazwa": "danaco-nexus", "ostatnie_uzgodnienie": iso(time.time() - 200)}]
        wynik = {a["cel"]: (a["poziom"], a["tekst"]) for a in self.alarmy(stan)}
        self.assertEqual(wynik["danaco-server"], ("ostrzezenie", "Tunel danaco-vrack: serwer danaco-server jeszcze ani razu nie połączył się przez sieć prywatną."))
        self.assertEqual(wynik["danaco-nexus"][0], "ostrzezenie")

    def test_sasiad_alarm_dopiero_po_progu_bez_kontaktu(self) -> None:
        k = self.kontekst(wykonawca=lambda argv, czas_s: (0, ""))
        stan = stan_zdrowy()

        def alarmy_sasiada(kontakt_s_temu: float | None) -> list[dict]:
            kontakt = None if kontakt_s_temu is None else iso(k.teraz_unix() - kontakt_s_temu)
            stan["siec"]["sasiedzi"] = [{
                "serwer": "danaco-server", "osiagalny": False, "ostatni_kontakt": kontakt,
                "powod": "Brak połączenia z serwerem danaco-server (sieć prywatna i SSH nie odpowiadają).",
            }]
            return [a for a in alarmy.zbierz(k, stan) if a["obszar"] == "sasiad"]

        self.assertEqual(alarmy_sasiada(30), [])
        self.assertEqual(
            [(a["poziom"], a["tekst"]) for a in alarmy_sasiada(90)],
            [("ostrzezenie", "Brak połączenia z serwerem danaco-server od 1 min (sieć prywatna i SSH nie odpowiadają).")],
        )
        self.assertEqual([a["poziom"] for a in alarmy_sasiada(400)], ["krytyczny"])

    def test_sasiad_bez_kontaktu_od_startu_uslugi(self) -> None:
        k = self.kontekst(wykonawca=lambda argv, czas_s: (0, ""))
        stan = stan_zdrowy()
        oczekuje = {"serwer": "danaco-server", "osiagalny": False, "ostatni_kontakt": None, "powod": "Pierwsze sprawdzenie jeszcze trwa."}
        stan["siec"]["sasiedzi"] = [oczekuje]
        start = k.teraz

        def po(sekundach: int) -> list[str]:
            k.teraz = start + timedelta(seconds=sekundach)
            return [a["poziom"] for a in alarmy.zbierz(k, stan) if a["obszar"] == "sasiad"]

        self.assertEqual(po(0), [])
        self.assertEqual(po(45), [])
        self.assertEqual(po(70), ["ostrzezenie"])
        self.assertEqual(po(310), ["krytyczny"])
        stan["siec"]["sasiedzi"] = [{**oczekuje, "osiagalny": True, "ostatni_kontakt": iso(k.teraz_unix())}]
        self.assertEqual(po(320), [])
        stan["siec"]["sasiedzi"] = [oczekuje]
        self.assertEqual(po(330), [])
        self.assertEqual(po(400), ["ostrzezenie"])

    def test_kosz_tylko_przy_pelnym_dysku(self) -> None:
        stan = stan_zdrowy()
        stan["kosz"] = {"dostepne": True, "sciezka": "/danaco-nexus/danaco-trash", "rozmiar_b": 40 * GIB, "nastepne_czyszczenie": "2026-10-04T00:00:00Z"}
        self.assertEqual(self.alarmy(stan), [])
        stan["dyski"] = [{"punkt": "/danaco-nexus", "uzycie_proc": 82.0, "inody_proc": 5.0, "wolne_b": 100 * GIB}]
        wynik = self.alarmy(stan)
        self.assertEqual(len(wynik), 1)
        self.assertIn("Kosz zajmuje 40,0 GiB", wynik[0]["tekst"])
        self.assertIn("Kosz opróżni się sam 2026-10-04 o 02:00.", wynik[0]["tekst"])

    def test_dysk_kosza_bez_zmierzonego_zapelnienia_nie_przerywa_reguly(self) -> None:
        """Dysk bez zapełnienia (`uzycie_proc` równe null, np. system plików bez bloków) nie może kończyć reguły kosza wyjątkiem porównania z None."""
        stan = stan_zdrowy()
        stan["kosz"] = {"dostepne": True, "sciezka": "/danaco-nexus/danaco-trash", "rozmiar_b": 40 * GIB, "nastepne_czyszczenie": None}
        stan["dyski"] = [{"punkt": "/danaco-nexus", "uzycie_proc": None, "inody_proc": None, "wolne_b": 0}]
        zbieracz = alarmy.Zbieracz(self.kontekst(wykonawca=lambda argv, czas_s: (0, "")), stan)
        zbieracz.kosz()
        self.assertEqual(zbieracz.alarmy, [])

    def test_dysk_kosza_to_najblizszy_punkt_montowania_a_nie_katalog_glowny(self) -> None:
        """Katalog główny „/” jest nadrzędny wobec każdej ścieżki; kosz na dysku danych nie może być oceniany według zapełnienia dysku systemowego."""
        dyski = [
            {"punkt": "/", "uzycie_proc": 56.0, "inody_proc": 5.0, "wolne_b": 100 * GIB},
            {"punkt": "/boot", "uzycie_proc": 30.0, "inody_proc": 1.0, "wolne_b": GIB},
            {"punkt": "/danaco-nexus", "uzycie_proc": 85.0, "inody_proc": 14.0, "wolne_b": 250 * GIB},
            {"punkt": "/danaco-nexus/danaco-vm-linux", "uzycie_proc": 10.0, "inody_proc": 0.0, "wolne_b": 28 * GIB},
        ]
        sciezka = "/danaco-nexus/danaco-trash"
        self.assertEqual(alarmy.punkt_dysku_kosza(dyski, sciezka), "/danaco-nexus")
        self.assertEqual(alarmy.punkt_dysku_kosza(dyski[::-1], sciezka), "/danaco-nexus")
        self.assertEqual(alarmy.punkt_dysku_kosza(dyski[:2], sciezka), "/")
        stan = stan_zdrowy()
        stan["kosz"] = {"dostepne": True, "sciezka": sciezka, "rozmiar_b": 40 * GIB, "nastepne_czyszczenie": None}
        stan["dyski"] = dyski
        wynik = [a for a in self.alarmy(stan) if a["obszar"] == "kosz"]
        self.assertEqual(len(wynik), 1)
        self.assertIn("dysk /danaco-nexus jest zapełniony w 85", wynik[0]["tekst"])

    def test_od_jest_stale_miedzy_probkami(self) -> None:
        k = self.kontekst(wykonawca=lambda argv, czas_s: (0, ""))
        stan = stan_zdrowy()
        stan["dyski"] = [{"punkt": "/", "uzycie_proc": 96.0, "inody_proc": 1.0, "wolne_b": GIB}]
        pierwszy = alarmy.zbierz(k, stan)[0]["od"]
        k.teraz = k.teraz.replace(year=2027)
        drugi = alarmy.zbierz(k, stan)[0]["od"]
        self.assertEqual(pierwszy, drugi)
        stan["dyski"][0]["uzycie_proc"] = 10.0
        self.assertEqual(alarmy.zbierz(k, stan), [])
        # Historia uznaje alarm za miniony dopiero po karencji (chwilowy brak odczytu go nie zamyka, a po restarcie usługi początek wraca z pliku historii),
        # więc nowy początek ma alarm, którego nie było dłużej niż karencja.
        k.teraz = k.teraz + timedelta(seconds=alert_history.KARENCJA_ZAKONCZENIA_S + 60)
        self.assertEqual(alarmy.zbierz(k, stan), [])
        stan["dyski"][0]["uzycie_proc"] = 96.0
        self.assertNotEqual(alarmy.zbierz(k, stan)[0]["od"], pierwszy)

    def test_poczatek_trwajacego_alarmu_wraca_z_historii_po_restarcie_uslugi(self) -> None:
        stan = stan_zdrowy()
        stan["dyski"] = [{"punkt": "/", "uzycie_proc": 96.0, "inody_proc": 1.0, "wolne_b": GIB}]
        k = self.kontekst(wykonawca=lambda argv, czas_s: (0, ""))
        pierwszy = alarmy.zbierz(k, stan)[0]["od"]
        po_restarcie = self.kontekst(wykonawca=lambda argv, czas_s: (0, ""))
        po_restarcie.teraz = k.teraz + timedelta(hours=3)
        self.assertEqual(alarmy.zbierz(po_restarcie, stan)[0]["od"], pierwszy)

    def test_powiadomienia_z_dziennika(self) -> None:
        wiersze = [
            {"MESSAGE": "awaria: danaco-a.service (wynik: exit-code); stan: systemctl status x", "__REALTIME_TIMESTAMP": "1790000000000000"},
            {"MESSAGE": "zwykla linia dziennika", "__REALTIME_TIMESTAMP": "1790000001000000"},
            {"MESSAGE": "awaria: danaco-a.service (wynik: timeout); stan", "__REALTIME_TIMESTAMP": "1790000100000000"},
        ]
        wywolania = []

        def wykonawca(argv, czas_s):
            wywolania.append(argv)
            return 0, "\n".join(json.dumps(w) for w in wiersze) + "\nnie-json\n"

        k = self.kontekst(wykonawca=wykonawca)
        wynik = alarmy.zbierz(k, stan_zdrowy())
        self.assertEqual(len(wynik), 1)
        self.assertEqual(wynik[0]["obszar"], "powiadomienie")
        self.assertEqual(
            wynik[0]["tekst"],
            "W ostatniej dobie usługa danaco-a.service przestała działać. Przyczyna: uruchomienie albo zatrzymanie trwało dłużej, "
            "niż pozwala limit czasu.",
        )
        alarmy.zbierz(k, stan_zdrowy())
        self.assertEqual(len(wywolania), 1)
        # Dziennik czytany pod nową (`danaco-notify`) i dotychczasową (`danaco-powiadom`) nazwą skryptu powiadomień.
        self.assertEqual([wywolania[0][i + 1] for i, a in enumerate(wywolania[0]) if a == "-t"], ["danaco-notify", "danaco-powiadom"])

    def test_powiadomienie_o_usludze_juz_uruchomionej_ponownie(self) -> None:
        wiersz = {"MESSAGE": "awaria: danaco-b.service (wynik: success); stan: systemctl status danaco-b.service", "__REALTIME_TIMESTAMP": "1790000000000000"}
        k = self.kontekst(wykonawca=lambda argv, czas_s: (0, json.dumps(wiersz)))
        wynik = alarmy.zbierz(k, stan_zdrowy())
        self.assertEqual(
            [(a["poziom"], a["tekst"]) for a in wynik],
            [(
                "ostrzezenie",
                "W ostatniej dobie usługa danaco-b.service na chwilę przestała działać, ale system od razu uruchomił ją ponownie. "
                "Jeśli to się powtarza, sprawdź jej dziennik.",
            )],
        )

    def _wiersz_awarii(self, jednostka: str, wynik: str, kiedy: float) -> str:
        return json.dumps({"MESSAGE": f"awaria: {jednostka} (wynik: {wynik}); stan: systemctl status {jednostka}",
                           "__REALTIME_TIMESTAMP": str(int(kiedy * 1_000_000))})

    def test_awaria_uslugi_z_dziennika_jest_krytyczna_przez_godzine_potem_ostrzezeniem(self) -> None:
        """Wpis danaco-notify o awarii usługi produkcyjnej to alarm krytyczny (e-mail i push z panelu), nie informacja."""
        teraz = datetime(2026, 10, 19, 14, 0, tzinfo=timezone.utc)
        wiersz = self._wiersz_awarii("e-kancelaria.service", "exit-code", teraz.timestamp() - 600)
        poprzednia: dict = {}
        k = self.kontekst(wykonawca=lambda argv, czas_s: (0, wiersz), teraz=teraz, poprzednia=poprzednia)
        wynik = alarmy.zbierz(k, stan_zdrowy())
        self.assertEqual([(a["id"], a["poziom"]) for a in wynik], [("powiadomienie:e-kancelaria.service:krytyczny", "krytyczny")])
        pozniej = self.kontekst(wykonawca=lambda argv, czas_s: (0, wiersz), teraz=teraz + timedelta(hours=2), poprzednia=poprzednia)
        self.assertEqual([a["poziom"] for a in alarmy.zbierz(pozniej, stan_zdrowy())], ["ostrzezenie"])

    def test_jednostka_probna_drogi_powiadomien_to_tylko_informacja(self) -> None:
        teraz = datetime(2026, 10, 19, 14, 0, tzinfo=timezone.utc)
        wiersz = self._wiersz_awarii("danaco-proba-onfailure-server-1.service", "exit-code", teraz.timestamp() - 60)
        wynik = alarmy.zbierz(self.kontekst(wykonawca=lambda argv, czas_s: (0, wiersz), teraz=teraz), stan_zdrowy())
        self.assertEqual([a["poziom"] for a in wynik], ["informacja"])
        self.assertIn("Próba powiadomień", wynik[0]["tekst"])

    def test_petla_restartow_z_przyrostu_licznika_mimo_stanu_dziala(self) -> None:
        """Pętla, w której usługa po starcie chwilę działa (danaco-mcp, 36 h), ma stały alarm krytyczny z przyrostu NRestarts."""
        start = datetime(2026, 10, 19, 12, 0, tzinfo=timezone.utc)
        poprzednia: dict = {}

        def probka(minuty: int, restarty: int, stan: str = "dziala", pod_stan: str = "running") -> list[dict]:
            s = stan_zdrowy()
            s["uslugi"] = [{"jednostka": "danaco-mcp.service", "stan": stan, "pod_stan": pod_stan, "restarty": restarty}]
            k = self.kontekst(teraz=start + timedelta(minutes=minuty), poprzednia=poprzednia, wykonawca=lambda argv, czas_s: (0, ""))
            return [a for a in alarmy.zbierz(k, s) if a["obszar"] == "usluga"]

        self.assertEqual(probka(0, 100), [])
        self.assertEqual(probka(5, 103), [])
        wynik = probka(10, 106)
        self.assertEqual([(a["id"], a["poziom"]) for a in wynik], [("usluga:danaco-mcp.service:restarty:krytyczny", "krytyczny")])
        self.assertIn("6 automatycznych restartów w ciągu ostatnich 10 min (razem 106)", wynik[0]["tekst"])
        # Próbka trafiona w stanie auto-restart nie zmienia identyfikatora alarmu (inaczej alarm migałby i nie doczekał powiadomienia).
        self.assertEqual([a["id"] for a in probka(12, 107, "uruchamia", "auto-restart")], ["usluga:danaco-mcp.service:restarty:krytyczny"])
        self.assertEqual(probka(13, 0), [], "licznik wyzerowany ręcznym restartem: okno od nowa")
        self.assertEqual(probka(14, 2), [])
        self.assertEqual(probka(120, 4), [], "po godzinie bez przyrostu ponad próg alarm znika")

    def test_awaria_jednej_reguly_nie_gasi_pozostalych(self) -> None:
        stan = stan_zdrowy()
        stan["uslugi"] = [{"stan": "awaria"}]
        stan["dyski"] = [{"punkt": "/", "uzycie_proc": 96.0, "inody_proc": 1.0, "wolne_b": GIB}]
        wynik = self.alarmy(stan)
        self.assertEqual([a["obszar"] for a in wynik], ["dysk"])


    def test_identyfikator_i_rada(self) -> None:
        stan = stan_zdrowy()
        stan["dyski"] = [{"punkt": "/danaco-nexus", "uzycie_proc": 96.0, "inody_proc": 1.0, "wolne_b": GIB}]
        stan["uslugi"] = [
            {"jednostka": "danaco-a.service", "stan": "awaria", "uwaga": None, "wyzwalacze": [], "typ": "simple"},
            {"jednostka": "danaco-b.service", "stan": "awaria", "uwaga": None, "wyzwalacze": ["danaco-b.timer"], "typ": "oneshot"},
        ]
        wynik = self.alarmy(stan)
        po_celu = {a["cel"]: a for a in wynik}
        self.assertEqual(po_celu["/danaco-nexus"]["id"], "dysk:/danaco-nexus:krytyczny")
        self.assertIn("Zwolnij miejsce", po_celu["/danaco-nexus"]["rada"])
        self.assertIn("Uruchom usługę ponownie", po_celu["danaco-a.service"]["rada"])
        self.assertIn("dziennik usługi", po_celu["danaco-a.service"]["rada"])
        self.assertIn("nie musi działać stale", po_celu["danaco-b.service"]["rada"])
        self.assertEqual(len({a["id"] for a in wynik}), len(wynik))
        self.assertTrue(all(a["rada"] for a in wynik))

    def test_alarmy_sprawdzania_stron_trafiaja_na_liste_z_adresem_celu(self) -> None:
        stan = stan_zdrowy()
        stan["strony"] = {"dostepne": True, "alarmy": [
            {"poziom": "krytyczny", "klucz": "https:a.test", "tekst": "Strona a.test nie działa od 5 min.", "cel": "https:a.test", "od": "2026-10-07T08:00:00Z", "rada": "Sprawdź serwer."},
            {"poziom": "informacja", "klucz": "https:test.a.test", "tekst": "Strona testowa wymaga uwagi.", "cel": "https:test.a.test", "od": "2026-10-07T08:05:00Z", "rada": None},
        ]}
        wynik = {a["cel"]: a for a in self.alarmy(stan)}
        self.assertEqual(wynik["https:a.test"]["id"], "strony:https:a.test:krytyczny")
        self.assertEqual((wynik["https:a.test"]["obszar"], wynik["https:a.test"]["od"], wynik["https:a.test"]["rada"]), ("strony", "2026-10-07T08:00:00Z", "Sprawdź serwer."))
        self.assertEqual(wynik["https:test.a.test"]["poziom"], "informacja")

    def test_wylaczone_albo_niedostepne_sprawdzanie_stron_nie_daje_alarmow(self) -> None:
        for sekcja in ({"dostepne": False, "powod": "wyłączone"}, None, "uszkodzona"):
            stan = stan_zdrowy()
            stan["strony"] = sekcja
            self.assertEqual(self.alarmy(stan), [], sekcja)


if __name__ == "__main__":
    unittest.main()
