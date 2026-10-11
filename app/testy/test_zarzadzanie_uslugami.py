import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from danaco_diagnostic import akcje as modul_akcji
from danaco_diagnostic import zarzadzanie_uslugami as zu
from danaco_diagnostic.uwierzytelnianie import BladAkcji

from .podstawa import PrzypadekZKatalogiem, ustawienia_probne
from .test_akcje import PodstawaAkcji

CADDY_ARGV = "/danaco-nexus/danaco-services/caddy/app/caddy run --environ --config /etc/caddy/Caddyfile"


def jednostka(nazwa: str, **pola: str) -> dict[str, str]:
    wartosci = {
        "Id": nazwa, "Description": f"Opis {nazwa}", "LoadState": "loaded", "ActiveState": "active", "SubState": "running",
        "UnitFileState": "enabled", "InvocationID": "aaa", "Result": "success", "TriggeredBy": "", "ControlGroup": "", "ExecStart": "",
        "ActiveEnterTimestamp": "", "InactiveEnterTimestamp": "", "MainPID": "10",
    }
    wartosci.update(pola)
    return wartosci


def dla(**pola: str) -> dict[str, str]:
    return jednostka("danaco-x.service", **pola)


class TestOcenyAkcji(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.u = ustawienia_probne(self.katalog)

    def ocena(self, **pola: str) -> tuple[list[str], dict[str, str]]:
        return zu.ocen_akcje(self.u, dla(**pola))

    def test_dzialajaca_zwykla_usluga_wlaczona_przy_starcie(self) -> None:
        akcje, blokady = self.ocena()
        self.assertEqual(akcje, [zu.ZATRZYMAJ, zu.RESTART, zu.WYLACZ])
        self.assertEqual(blokady, {})

    def test_zatrzymana_wylaczona_przy_starcie(self) -> None:
        akcje, _ = self.ocena(ActiveState="inactive", SubState="dead", UnitFileState="disabled")
        self.assertEqual(akcje, [zu.URUCHOM, zu.WLACZ])

    def test_zatrzymana_z_bledem_ma_tylko_uruchomienie_i_wylaczenie(self) -> None:
        akcje, _ = self.ocena(ActiveState="failed", SubState="failed")
        self.assertEqual(akcje, [zu.URUCHOM, zu.WYLACZ])

    def test_usluga_w_przejsciu_nie_ma_uruchomienia(self) -> None:
        akcje, _ = self.ocena(ActiveState="deactivating", SubState="stop-sigterm")
        self.assertEqual(akcje, [zu.WYLACZ])

    def test_wbudowana_statyczna_ma_uruchomienie_i_zablokowane_wlaczanie_z_powodem(self) -> None:
        akcje, blokady = self.ocena(ActiveState="inactive", SubState="dead", UnitFileState="static")
        self.assertEqual(akcje, [zu.URUCHOM])
        self.assertIn("wbudowana", blokady[zu.WLACZ])

    def test_powody_dla_pozostalych_rodzajow_pliku(self) -> None:
        for rodzaj in ("indirect", "generated", "transient", "alias", "linked"):
            with self.subTest(rodzaj=rodzaj):
                _, blokady = self.ocena(UnitFileState=rodzaj)
                self.assertIn(zu.WLACZ, blokady)
                self.assertTrue(blokady[zu.WLACZ].endswith("."))
        _, blokady = self.ocena(UnitFileState="nieznany-rodzaj")
        self.assertIn("nie da się zmienić", blokady[zu.WLACZ])

    def test_zamaskowana_nie_ma_zadnej_akcji_a_uruchomienie_i_wlaczanie_maja_powod(self) -> None:
        akcje, blokady = self.ocena(LoadState="masked", ActiveState="inactive", SubState="dead", UnitFileState="masked")
        self.assertEqual(akcje, [])
        self.assertEqual(set(blokady), {zu.URUCHOM, zu.WLACZ})
        self.assertIn("zamaskowana", blokady[zu.URUCHOM])

    def test_nieistniejaca_i_szablon_nie_maja_akcji(self) -> None:
        self.assertEqual(self.ocena(LoadState="not-found"), ([], {}))
        self.assertEqual(zu.ocen_akcje(self.u, jednostka("getty@.service")), ([], {}))
        self.assertEqual(zu.ocen_akcje(self.u, jednostka("x; reboot.service")), ([], {}))

    def test_instancja_szablonu_jest_zwykla_usluga(self) -> None:
        akcje, _ = zu.ocen_akcje(self.u, jednostka("nexus-one@produkcja.service"))
        self.assertEqual(akcje, [zu.ZATRZYMAJ, zu.RESTART, zu.WYLACZ])

    def test_ssh_dziala_ma_zablokowane_zatrzymanie_restart_i_wylaczenie(self) -> None:
        akcje, blokady = zu.ocen_akcje(self.u, jednostka("ssh.service"))
        self.assertEqual(akcje, [])
        self.assertEqual(set(blokady), {zu.ZATRZYMAJ, zu.RESTART, zu.WYLACZ})
        self.assertEqual(blokady[zu.ZATRZYMAJ], "Zatrzymanie odcięłoby dostęp do serwera (SSH).")
        for powod in blokady.values():
            self.assertTrue(powod.endswith("."))

    def test_chroniona_zatrzymana_moze_byc_uruchomiona(self) -> None:
        akcje, blokady = zu.ocen_akcje(self.u, jednostka("ssh.service", ActiveState="inactive", SubState="dead"))
        self.assertEqual(akcje, [zu.URUCHOM])
        self.assertEqual(set(blokady), {zu.WYLACZ})

    def test_caddy_mozna_uruchomic_ponownie_ale_nie_zatrzymac_ani_wylaczyc(self) -> None:
        akcje, blokady = zu.ocen_akcje(self.u, jednostka("danaco-caddy.service"))
        self.assertEqual(akcje, [zu.RESTART])
        self.assertIn("wszystkie strony", blokady[zu.ZATRZYMAJ])
        self.assertIn(zu.WYLACZ, blokady)
        self.assertNotIn(zu.RESTART, blokady)

    def test_wszystkie_nazwane_w_zleceniu_uslugi_sa_chronione(self) -> None:
        for nazwa in (
            "ssh.service", "sshd.service", "danaco-caddy.service", "caddy.service", "danaco-diagnostic.service", "systemd-networkd.service",
            "systemd-resolved.service", "systemd-journald.service", "dbus.service", "cron.service", "wg-quick@danaco-vrack.service",
            "danaco-vrack.service", "docker.service", "unbound.service", "unbound-resolvconf.service", "ufw.service",
            "danaco-zapora-docker.service", "fail2ban.service", "getty@tty1.service", "serial-getty@ttyS1.service",
            "veeamservice.service", "user-runtime-dir@1001.service",
        ):
            with self.subTest(nazwa=nazwa):
                self.assertIsNotNone(zu.klasa_ochrony(self.u, nazwa))
                akcje, _ = zu.ocen_akcje(self.u, jednostka(nazwa))
                self.assertNotIn(zu.ZATRZYMAJ, akcje)
                self.assertNotIn(zu.WYLACZ, akcje)

    def test_probna_instancja_diagnostyki_nie_jest_chroniona(self) -> None:
        self.assertIsNone(zu.klasa_ochrony(self.u, "danaco-diagnostic-proba.service"))

    def test_ustawienia_moga_rozszerzyc_ochrone_ale_nie_skrocic_ponizej_minimum(self) -> None:
        u = ustawienia_probne(self.katalog, uslugi_chronione=["wlasna-baza.service"], uslugi_bez_zatrzymania=["wlasny-proxy.service"])
        self.assertEqual(zu.klasa_ochrony(u, "wlasna-baza.service"), zu.KLASA_PELNA)
        self.assertEqual(zu.klasa_ochrony(u, "wlasny-proxy.service"), zu.KLASA_BEZ_ZATRZYMANIA)
        self.assertEqual(zu.klasa_ochrony(u, "ssh.service"), zu.KLASA_PELNA)
        self.assertEqual(zu.klasa_ochrony(u, "danaco-caddy.service"), zu.KLASA_BEZ_ZATRZYMANIA)
        pusta = ustawienia_probne(self.katalog, uslugi_chronione=[], uslugi_bez_zatrzymania=[])
        self.assertEqual(zu.klasa_ochrony(pusta, "sshd.service"), zu.KLASA_PELNA)
        self.assertEqual(zu.klasa_ochrony(pusta, "cron.service"), zu.KLASA_BEZ_ZATRZYMANIA)

    def test_powloka_bez_logowania_nie_da_sie_uruchomic_ani_wlaczyc(self) -> None:
        akcje, blokady = zu.ocen_akcje(self.u, jednostka("debug-shell.service", ActiveState="inactive", SubState="dead", UnitFileState="disabled"))
        self.assertEqual(akcje, [])
        self.assertEqual(set(blokady), {zu.URUCHOM, zu.WLACZ})
        self.assertIn("powłokę administratora bez logowania", blokady[zu.URUCHOM])
        self.assertFalse(zu.restart_dozwolony(self.u, "debug-shell.service"))

    def test_dzialajaca_powloke_bez_logowania_mozna_zatrzymac_i_wylaczyc(self) -> None:
        akcje, blokady = zu.ocen_akcje(self.u, jednostka("debug-shell.service"))
        self.assertEqual(akcje, [zu.ZATRZYMAJ, zu.WYLACZ])
        self.assertEqual(set(blokady), {zu.RESTART})

    def test_tryby_ratunkowe_wylaczenie_serwera_i_tpm_nie_daja_sie_uruchomic(self) -> None:
        for nazwa, plik, fragment in (
            ("rescue.service", "static", "tryb ratunkowy"), ("emergency.service", "static", "tryb ratunkowy"),
            ("breakpoint-pre-basic.service", "static", "powłokę administratora"), ("systemd-poweroff.service", "static", "wyłączyłoby"),
            ("systemd-reboot.service", "static", "wyłączyłoby"), ("systemd-soft-reboot.service", "static", "wyłączyłoby"),
            ("systemd-suspend.service", "static", "uśpiło"), ("systemd-tpm2-clear.service", "disabled", "TPM"),
            ("systemd-pcrlock-make-policy.service", "disabled", "TPM"), ("systemd-factory-reset-request.service", "static", "fabryczne"),
        ):
            with self.subTest(nazwa=nazwa):
                akcje, blokady = zu.ocen_akcje(self.u, jednostka(nazwa, ActiveState="inactive", SubState="dead", UnitFileState=plik))
                self.assertNotIn(zu.URUCHOM, akcje)
                self.assertNotIn(zu.WLACZ, akcje)
                self.assertIn(fragment, blokady[zu.URUCHOM])
                self.assertFalse(zu.restart_dozwolony(self.u, nazwa))

    def test_konsola_z_logowaniem_dalej_daje_sie_uruchomic(self) -> None:
        for nazwa in ("console-getty.service", "getty@tty2.service", "serial-getty@ttyS0.service"):
            with self.subTest(nazwa=nazwa):
                akcje, _ = zu.ocen_akcje(self.u, jednostka(nazwa, ActiveState="inactive", SubState="dead", UnitFileState="disabled"))
                self.assertIn(zu.URUCHOM, akcje)

    def test_ustawienia_moga_rozszerzyc_liste_bez_uruchomienia_ale_nie_skrocic(self) -> None:
        u = ustawienia_probne(self.katalog, uslugi_bez_uruchomienia=["wlasna-konsola.service"])
        self.assertTrue(zu.bez_uruchomienia(u, "wlasna-konsola.service"))
        self.assertTrue(zu.bez_uruchomienia(u, "debug-shell.service"))
        pusta = ustawienia_probne(self.katalog, uslugi_bez_uruchomienia=[])
        self.assertTrue(zu.bez_uruchomienia(pusta, "debug-shell.service"))
        self.assertFalse(zu.bez_uruchomienia(pusta, "danaco-x.service"))

    def test_restart_dozwolony(self) -> None:
        self.assertTrue(zu.restart_dozwolony(self.u, "obca-usluga.service"))
        self.assertTrue(zu.restart_dozwolony(self.u, "danaco-caddy.service"))
        self.assertFalse(zu.restart_dozwolony(self.u, "ssh.service"))
        self.assertFalse(zu.restart_dozwolony(self.u, "getty@.service"))
        self.assertFalse(zu.restart_dozwolony(self.u, "danaco-x.timer"))
        self.assertFalse(zu.restart_dozwolony(self.u, "danaco-x.service; rm -rf /"))


class TestPortowJednostki(PrzypadekZKatalogiem):
    def test_porty_nasluchujace_procesow_z_grupy_jednostki(self) -> None:
        cgroup = self.katalog / "sys" / "fs" / "cgroup" / "system.slice" / "danaco-api.service"
        cgroup.mkdir(parents=True)
        (cgroup / "cgroup.procs").write_text("501\n502\n", encoding="ascii")
        ss = (
            'LISTEN 0 4096 127.0.0.1:9300 0.0.0.0:* users:(("api",pid=501,fd=3))\n'
            'LISTEN 0 4096 [::]:9301 [::]:* users:(("api",pid=502,fd=4))\n'
            'LISTEN 0 128 0.0.0.0:22 0.0.0.0:* users:(("sshd",pid=9,fd=3))\n'
        )
        k = self.kontekst(sys=self.katalog / "sys", wykonawca=lambda argv, czas_s: (0, ss))
        self.assertEqual(zu._porty_jednostki(k, {"ControlGroup": "/system.slice/danaco-api.service"}), {9300, 9301})
        self.assertEqual(zu._porty_jednostki(k, {"ControlGroup": ""}), set())
        self.assertEqual(zu._porty_jednostki(k, {"ControlGroup": "/system.slice/brak.service"}), set())


class TestWitrynCaddy(unittest.TestCase):
    def test_witryny_kierujace_ruch_na_port(self) -> None:
        with tempfile.TemporaryDirectory() as katalog:
            plik = Path(katalog) / "a.caddy"
            plik.write_text(
                "(wspolne) {\n\theader -Server\n}\n"
                "https://panel.example.pl {\n\timport wspolne\n\treverse_proxy 127.0.0.1:9100\n}\n"
                "inna.example.pl, www.inna.example.pl {\n\thandle /api/* {\n\t\treverse_proxy localhost:9100 {\n\t\t}\n\t}\n}\n"
                "trzecia.example.pl {\n\treverse_proxy 127.0.0.1:91000\n}\n"
                "czwarta.example.pl {\n\treverse_proxy 127.0.0.1:9200\n}\n",
                encoding="utf-8",
            )
            wynik = zu.witryny_caddy({9100}, (str(plik),))
            self.assertEqual(wynik, ["https://panel.example.pl", "inna.example.pl, www.inna.example.pl"])
            self.assertEqual(zu.witryny_caddy(set(), (str(plik),)), [])
            self.assertEqual(zu.witryny_caddy({9100}, (str(Path(katalog) / "brak-*.caddy"),)), [])

    def test_proxy_z_fragmentu_i_adres_z_schematem_oraz_komentarz_z_portem(self) -> None:
        with tempfile.TemporaryDirectory() as katalog:
            plik = Path(katalog) / "b.caddy"
            plik.write_text(
                "(do_api) {\n\treverse_proxy http://127.0.0.1:9100\n}\n"
                "z-fragmentu.example.pl {\n\timport do_api\n}\n"
                "komentarz.example.pl {\n\t# reverse_proxy 127.0.0.1:9100\n\trespond \"ok\"\n}\n",
                encoding="utf-8",
            )
            self.assertEqual(zu.witryny_caddy({9100}, (str(plik),)), ["z-fragmentu.example.pl"])


class FalszywySystemd:
    """Tabela jednostek i polecenia systemctl, journalctl, ss i caddy z zapisem wywołań; zmiany stanu są jawne w testach."""

    def __init__(self) -> None:
        self.jednostki: dict[str, dict[str, str]] = {}
        self.polecenia: list[list[str]] = []
        self.odwrotne: dict[str, list[str]] = {}
        self.pola_zaleznosci: dict[str, dict[str, str]] = {}
        self.dziennik = ""
        self.po_starcie: dict[str, str] = {"ActiveState": "active", "SubState": "running"}
        self.po_restarcie: dict[str, str] = {"InvocationID": "bbb", "ActiveState": "active", "SubState": "running"}
        self.kod_stop = 0
        self.kod_start = 0
        self.kod_enable = 0
        self.walidacja_caddy = (0, "Valid configuration")
        self.walidacje: list[list[str]] = []
        self.aliasy: dict[str, str] = {}
        self.ss = ""

    def dodaj(self, nazwa: str, **pola: str) -> None:
        self.jednostki[nazwa] = jednostka(nazwa, **pola)

    def __call__(self, argv: list[str], czas_s: float) -> tuple[int, str]:
        self.polecenia.append(argv)
        if argv[0] == "systemctl":
            return self._systemctl(argv[1:])
        if argv[0] == "journalctl":
            return 0, self.dziennik
        if argv[0] == "ss":
            return 0, self.ss
        if argv[:4] == ["sh", "-c", 'exec "$@" 2>&1', "sh"]:
            self.walidacje.append(argv[4:])
            return self.walidacja_caddy
        if argv[0] == "systemd-run":
            return 0, ""
        raise AssertionError(argv)

    def _systemctl(self, a: list[str]) -> tuple[int, str]:
        if a[0] == "show":
            pola = a[a.index("-p") + 1].split(",")
            nazwy = [self.aliasy.get(n, n) for n in a[a.index("-p") + 2:]]
            if "RequiredBy" in pola:
                return 0, "\n".join(f"{p}={w}" for p, w in self.pola_zaleznosci.get(nazwy[0], {}).items()) + "\n"
            bloki = []
            for nazwa in nazwy:
                w = self.jednostki.get(nazwa) or jednostka(nazwa, LoadState="not-found", ActiveState="inactive")
                bloki.append("\n".join(f"{p}={w.get(p, '')}" for p in pola))
            return 0, "\n\n".join(bloki) + "\n"
        if a[0] == "list-dependencies":
            nazwa = a[-1]
            return 0, "\n".join([nazwa, *(f"  {n}" for n in self.odwrotne.get(nazwa, []))]) + "\n"
        nazwa = self.aliasy.get(a[-1], a[-1])
        if a[0] == "stop":
            if self.kod_stop == 0:
                self.jednostki[nazwa].update(ActiveState="inactive", SubState="dead")
            return self.kod_stop, ""
        if a[0] == "start":
            if self.kod_start == 0:
                self.jednostki[nazwa].update(self.po_starcie)
            return self.kod_start, ""
        if a[0] == "restart":
            self.jednostki[nazwa].update(self.po_restarcie)
            return 0, ""
        if a[0] in ("enable", "disable"):
            if self.kod_enable == 0:
                self.jednostki[nazwa]["UnitFileState"] = "enabled" if a[0] == "enable" else "disabled"
            return self.kod_enable, ""
        raise AssertionError(a)


class PodstawaUslug(PodstawaAkcji):
    def setUp(self) -> None:
        self.systemd = FalszywySystemd()
        super().setUp()
        self.systemd.dodaj("danaco-x.service")
        self.polecenia = self.systemd.polecenia

    def wykonawca(self, argv: list[str], czas_s: float) -> tuple[int, str]:
        return self.systemd(argv, czas_s)

    def wykonaj_akcje(self, akcja: str, nazwa: str = "danaco-x.service", **potwierdzenie: Any) -> dict[str, Any]:
        token = self.przygotuj(akcja, {"jednostka": nazwa})["token"]
        return self.wykonaj(token, **potwierdzenie)


class TestZatrzymania(PodstawaUslug):
    def test_zatrzymanie_dzialajacej_uslugi(self) -> None:
        przygotowanie = self.przygotuj(zu.ZATRZYMAJ, {"jednostka": "danaco-x.service"})
        self.assertEqual(przygotowanie["opis"], "Zatrzymać usługę danaco-x.service na serwerze danaco-nexus?")
        self.assertEqual((przygotowanie["ryzyko"], przygotowanie["odwracalne"]), ("srednie", "czesciowo"))
        self.assertIsNone(przygotowanie["potwierdzenie_dodatkowe"])
        wynik = self.wykonaj(przygotowanie["token"])
        self.assertEqual(wynik["komunikat"], "Usługa danaco-x.service została zatrzymana.")
        self.assertIn(["systemctl", "stop", "danaco-x.service"], self.polecenia)
        self.assertEqual(self.systemd.jednostki["danaco-x.service"]["ActiveState"], "inactive")

    def test_okno_pokazuje_zalezne_uslugi_i_witryny(self) -> None:
        self.systemd.dodaj("danaco-api.service", ControlGroup="/system.slice/danaco-api.service")
        self.systemd.dodaj("danaco-worker.service")
        self.systemd.dodaj("danaco-raport.service")
        self.systemd.dodaj("danaco-wylaczona.service", ActiveState="inactive", SubState="dead")
        self.systemd.pola_zaleznosci["danaco-api.service"] = {
            "RequiredBy": "danaco-worker.service danaco-wylaczona.service danaco-api.target", "BoundBy": "", "ConsistsOf": "",
        }
        self.systemd.odwrotne["danaco-api.service"] = ["danaco-worker.service", "danaco-raport.service", "danaco-wylaczona.service", "danaco-api.target", "multi-user.target"]
        witryny = self.katalog / "witryny.caddy"
        witryny.write_text("panel.example.pl {\n\treverse_proxy 127.0.0.1:9300\n}\n", encoding="utf-8")
        with mock.patch("danaco_diagnostic.zarzadzanie_uslugami.SCIEZKI_CADDY", (str(witryny),)), \
                mock.patch("danaco_diagnostic.zarzadzanie_uslugami._porty_jednostki", return_value={9300}):
            przygotowanie = self.przygotuj(zu.ZATRZYMAJ, {"jednostka": "danaco-api.service"})
        szczegoly = {s["etykieta"]: s["wartosc"] for s in przygotowanie["szczegoly"]}
        self.assertEqual(szczegoly["Zatrzymają się razem z nią"], "danaco-worker.service")
        self.assertEqual(szczegoly["Korzystają z niej"], "danaco-raport.service")
        self.assertEqual(szczegoly["Witryny kierujące do niej ruch"], "panel.example.pl")
        self.assertEqual(przygotowanie["ryzyko"], "wysokie")
        self.assertTrue(any("danaco-worker.service" in o for o in przygotowanie["ostrzezenia"]))
        self.assertTrue(any("panel.example.pl" in o for o in przygotowanie["ostrzezenia"]))

    def test_brak_zaleznosci_i_wyzwalacz_w_ostrzezeniach(self) -> None:
        self.systemd.jednostki["danaco-x.service"]["TriggeredBy"] = "danaco-x.socket"
        przygotowanie = self.przygotuj(zu.ZATRZYMAJ, {"jednostka": "danaco-x.service"})
        self.assertEqual(przygotowanie["ryzyko"], "srednie")
        self.assertTrue(any("danaco-x.socket" in o for o in przygotowanie["ostrzezenia"]))
        self.assertTrue(any("wystartuje sama" in o for o in przygotowanie["ostrzezenia"]))

    def test_nieudany_odczyt_zaleznosci_jest_pokazany_w_ostrzezeniu(self) -> None:
        def zepsuty(argv: list[str], czas_s: float) -> tuple[int, str]:
            if argv[:2] == ["systemctl", "list-dependencies"]:
                return 1, ""
            return self.systemd(argv, czas_s)
        self.akcje.wykonawca = zepsuty
        przygotowanie = self.przygotuj(zu.ZATRZYMAJ, {"jednostka": "danaco-x.service"})
        self.assertTrue(any("Nie udało się sprawdzić, co zależy" in o for o in przygotowanie["ostrzezenia"]))

    def test_nieudane_zatrzymanie_zwraca_dziennik_z_zamaskowanym_haslem(self) -> None:
        self.systemd.kod_stop = 1
        self.systemd.dziennik = "2026-10-07T10:00:00+0000 host x[1]: start --password=tajne123 ok\n2026-10-07T10:00:01+0000 host x[1]: koniec\n"
        token = self.przygotuj(zu.ZATRZYMAJ, {"jednostka": "danaco-x.service"})["token"]
        with self.assertRaises(BladAkcji) as kontekst:
            self.wykonaj(token)
        self.assertEqual(kontekst.exception.kod, "blad-wykonania")
        wiersze = kontekst.exception.dodatkowe["dziennik"]
        self.assertEqual(len(wiersze), 2)
        self.assertNotIn("tajne123", " ".join(wiersze))
        self.assertIn("•••", wiersze[0])

    def test_usluga_ktora_nie_zatrzymala_sie(self) -> None:
        def nie_zatrzymuje(argv: list[str], czas_s: float) -> tuple[int, str]:
            if argv[:2] == ["systemctl", "stop"]:
                return 0, ""
            return self.systemd(argv, czas_s)
        self.akcje.wykonawca = nie_zatrzymuje
        token = self.przygotuj(zu.ZATRZYMAJ, {"jednostka": "danaco-x.service"})["token"]
        with self.assertRaises(BladAkcji) as kontekst:
            self.wykonaj(token)
        self.assertIn("nie zatrzymała się", kontekst.exception.komunikat)

    def test_zatrzymana_usluga_nie_przechodzi_przygotowania(self) -> None:
        self.systemd.jednostki["danaco-x.service"].update(ActiveState="inactive", SubState="dead")
        self.assertEqual(self.kod_bledu(self.przygotuj, zu.ZATRZYMAJ, {"jednostka": "danaco-x.service"}), "cel-zmienil-sie")

    def test_stan_zmienia_sie_miedzy_przygotowaniem_a_wykonaniem(self) -> None:
        token = self.przygotuj(zu.ZATRZYMAJ, {"jednostka": "danaco-x.service"})["token"]
        self.systemd.jednostki["danaco-x.service"].update(ActiveState="inactive", SubState="dead")
        self.assertEqual(self.kod_bledu(self.wykonaj, token), "cel-zmienil-sie")
        self.assertNotIn(["systemctl", "stop", "danaco-x.service"], self.polecenia)


class TestOdmow(PodstawaUslug):
    def test_chronione_uslugi_nie_przechodza_nawet_przy_poprawnym_celu(self) -> None:
        for nazwa in ("ssh.service", "systemd-networkd.service", "dbus.service", "danaco-caddy.service", "danaco-diagnostic.service", "cron.service"):
            self.systemd.dodaj(nazwa)
            for akcja in (zu.ZATRZYMAJ, zu.WYLACZ):
                with self.subTest(nazwa=nazwa, akcja=akcja):
                    with self.assertRaises(BladAkcji) as kontekst:
                        self.przygotuj(akcja, {"jednostka": nazwa})
                    self.assertEqual(kontekst.exception.kod, "cel-niedozwolony")
                    self.assertTrue(kontekst.exception.komunikat.endswith("."))
        self.assertEqual(self.systemd.polecenia and [p for p in self.systemd.polecenia if p[1] in ("stop", "disable")], [])

    def test_powloki_bez_logowania_nie_da_sie_uruchomic_wlaczyc_ani_zrestartowac_takze_przez_inna_nazwe(self) -> None:
        self.systemd.dodaj("debug-shell.service", ActiveState="inactive", SubState="dead", UnitFileState="disabled")
        self.systemd.aliasy["powloka.service"] = "debug-shell.service"
        for nazwa in ("debug-shell.service", "powloka.service"):
            for akcja in (zu.URUCHOM, zu.WLACZ, zu.RESTART):
                with self.subTest(nazwa=nazwa, akcja=akcja):
                    with self.assertRaises(BladAkcji) as kontekst:
                        self.przygotuj(akcja, {"jednostka": nazwa})
                    self.assertEqual(kontekst.exception.kod, "cel-niedozwolony")
                    self.assertIn("powłokę administratora", kontekst.exception.komunikat)
        self.assertEqual([p for p in self.polecenia if p[1] in ("start", "enable", "restart")], [])

    def test_uslugi_wylaczenia_serwera_nie_da_sie_uruchomic(self) -> None:
        self.systemd.dodaj("systemd-poweroff.service", ActiveState="inactive", SubState="dead", UnitFileState="static")
        self.assertEqual(self.kod_bledu(self.przygotuj, zu.URUCHOM, {"jednostka": "systemd-poweroff.service"}), "cel-niedozwolony")
        self.assertEqual(self.kod_bledu(self.przygotuj, zu.RESTART, {"jednostka": "systemd-poweroff.service"}), "cel-niedozwolony")
        self.assertEqual([p for p in self.polecenia if p[1] in ("start", "restart")], [])

    def test_dzialajaca_powloke_bez_logowania_mozna_zatrzymac(self) -> None:
        self.systemd.dodaj("debug-shell.service")
        wynik = self.wykonaj_akcje(zu.ZATRZYMAJ, "debug-shell.service")
        self.assertIn("została zatrzymana", wynik["komunikat"])

    def test_komunikat_odmowy_zatrzymania_ssh_jest_prosty(self) -> None:
        self.systemd.dodaj("ssh.service")
        with self.assertRaises(BladAkcji) as kontekst:
            self.przygotuj(zu.ZATRZYMAJ, {"jednostka": "ssh.service"})
        self.assertEqual(kontekst.exception.komunikat, "Zatrzymanie odcięłoby dostęp do serwera (SSH).")

    def test_restart_ssh_zablokowany_a_caddy_dozwolony(self) -> None:
        self.systemd.dodaj("ssh.service")
        self.assertEqual(self.kod_bledu(self.przygotuj, zu.RESTART, {"jednostka": "ssh.service"}), "cel-niedozwolony")

    def test_zle_nazwy_i_cele(self) -> None:
        for akcja in zu.AKCJE_USLUG:
            for cel in ({"jednostka": "danaco-x.service; reboot"}, {"jednostka": "danaco-x.timer"}, {"jednostka": "../x.service"}, {"jednostka": 5}, {}, {"jednostka": "a.service", "x": 1}):
                with self.subTest(akcja=akcja, cel=cel):
                    self.assertEqual(self.kod_bledu(self.przygotuj, akcja, cel), "zle-zadanie")

    def test_nazwa_od_myslnika_nie_trafia_do_systemctl_jako_opcja(self) -> None:
        for nazwa in ("-H.service", "--now.service", "-t.service"):
            with self.subTest(nazwa=nazwa):
                self.assertEqual(self.kod_bledu(self.przygotuj, zu.ZATRZYMAJ, {"jednostka": nazwa}), "zle-zadanie")
        self.assertFalse(zu.nazwa_poprawna("-x.service"))
        self.assertEqual(self.polecenia, [])

    def test_inna_nazwa_chronionej_uslugi_nie_omija_ochrony_ani_potwierdzenia(self) -> None:
        self.systemd.dodaj("ssh.service")
        self.systemd.aliasy["sshd.service"] = "ssh.service"
        self.systemd.dodaj("danaco-caddy.service")
        self.systemd.aliasy["brama.service"] = "danaco-caddy.service"
        self.assertEqual(self.kod_bledu(self.przygotuj, zu.ZATRZYMAJ, {"jednostka": "sshd.service"}), "cel-niedozwolony")
        self.assertEqual(self.kod_bledu(self.przygotuj, zu.ZATRZYMAJ, {"jednostka": "brama.service"}), "cel-niedozwolony")
        przygotowanie = self.przygotuj(zu.RESTART, {"jednostka": "brama.service"})
        self.assertEqual(przygotowanie["potwierdzenie_dodatkowe"]["wpisz"], "danaco-caddy.service")
        self.assertEqual(przygotowanie["ryzyko"], "wysokie")
        self.wykonaj(przygotowanie["token"], potwierdzenie="danaco-caddy.service")
        polecenie = next(p for p in self.polecenia if p[0] == "systemd-run")
        self.assertEqual(polecenie[-1], "danaco-caddy.service")

    def test_szablon_zamaskowana_i_nieistniejaca(self) -> None:
        self.systemd.dodaj("getty@.service")
        self.assertEqual(self.kod_bledu(self.przygotuj, zu.URUCHOM, {"jednostka": "getty@.service"}), "cel-niedozwolony")
        self.systemd.dodaj("zablokowana.service", LoadState="masked", ActiveState="inactive", SubState="dead", UnitFileState="masked")
        for akcja in (zu.URUCHOM, zu.WLACZ):
            with self.assertRaises(BladAkcji) as kontekst:
                self.przygotuj(akcja, {"jednostka": "zablokowana.service"})
            self.assertIn("zamaskowana", kontekst.exception.komunikat)
        self.assertEqual(self.kod_bledu(self.przygotuj, zu.URUCHOM, {"jednostka": "nie-ma.service"}), "cel-niedozwolony")

    def test_szablon_odrzucony_z_powodem_bez_pytania_systemd(self) -> None:
        with self.assertRaises(BladAkcji) as kontekst:
            self.przygotuj(zu.URUCHOM, {"jednostka": "nieznany@.service"})
        self.assertIn("szablon", kontekst.exception.komunikat)
        self.assertEqual(self.polecenia, [])

    def test_blad_odczytu_stanu_po_zmianie_jest_bledem_akcji_w_dzienniku(self) -> None:
        token = self.przygotuj(zu.ZATRZYMAJ, {"jednostka": "danaco-x.service"})["token"]
        oryginal = self.systemd._systemctl

        def zepsuty_odczyt_po_zatrzymaniu(a: list[str]) -> tuple[int, str]:
            if a[0] == "show" and self.systemd.jednostki["danaco-x.service"]["ActiveState"] == "inactive":
                return 1, ""
            return oryginal(a)

        with mock.patch.object(self.systemd, "_systemctl", side_effect=zepsuty_odczyt_po_zatrzymaniu), self.assertRaises(BladAkcji) as kontekst:
            self.wykonaj(token)
        self.assertEqual(kontekst.exception.kod, "blad-wykonania")
        self.assertIn("Sprawdź stan usługi danaco-x.service", kontekst.exception.komunikat)
        self.assertEqual(self.akcje._uslugi_w_toku, set())

    def test_wlaczanie_statycznej_jest_odrzucone_z_powodem(self) -> None:
        self.systemd.dodaj("danaco-zadanie.service", ActiveState="inactive", SubState="dead", UnitFileState="static")
        with self.assertRaises(BladAkcji) as kontekst:
            self.przygotuj(zu.WLACZ, {"jednostka": "danaco-zadanie.service"})
        self.assertIn("wbudowana", kontekst.exception.komunikat)

    def test_dwie_akcje_naraz_na_tej_samej_usludze(self) -> None:
        token = self.przygotuj(zu.ZATRZYMAJ, {"jednostka": "danaco-x.service"})["token"]
        self.akcje._uslugi_w_toku.add("danaco-x.service")
        self.assertEqual(self.kod_bledu(self.wykonaj, token), "cel-niedozwolony")
        self.akcje._uslugi_w_toku.clear()

    def test_blokada_znika_po_bledzie(self) -> None:
        self.systemd.kod_stop = 1
        token = self.przygotuj(zu.ZATRZYMAJ, {"jednostka": "danaco-x.service"})["token"]
        self.assertEqual(self.kod_bledu(self.wykonaj, token), "blad-wykonania")
        self.assertEqual(self.akcje._uslugi_w_toku, set())


class TestUruchomienia(PodstawaUslug):
    def setUp(self) -> None:
        super().setUp()
        self.systemd.jednostki["danaco-x.service"].update(ActiveState="inactive", SubState="dead")

    def test_uruchomienie_zatrzymanej(self) -> None:
        przygotowanie = self.przygotuj(zu.URUCHOM, {"jednostka": "danaco-x.service"})
        self.assertEqual((przygotowanie["ryzyko"], przygotowanie["odwracalne"]), ("niskie", "tak"))
        wynik = self.wykonaj(przygotowanie["token"])
        self.assertEqual(wynik["komunikat"], "Usługa danaco-x.service została uruchomiona i działa.")
        self.assertIn(["systemctl", "start", "--no-block", "danaco-x.service"], self.polecenia)

    def test_uruchomienie_jednorazowej_konczy_sie_sukcesem(self) -> None:
        self.systemd.po_starcie = {"ActiveState": "inactive", "SubState": "dead", "Result": "success"}
        wynik = self.wykonaj_akcje(zu.URUCHOM)
        self.assertIn("wykonała swoje zadanie", wynik["komunikat"])

    def test_okno_uruchomienia_jednorazowej_ostrzega_o_szybkim_zakonczeniu(self) -> None:
        self.systemd.jednostki["danaco-x.service"]["Type"] = "oneshot"
        przygotowanie = self.przygotuj(zu.URUCHOM, {"jednostka": "danaco-x.service"})
        self.assertTrue(any("jednorazowa" in o for o in przygotowanie["ostrzezenia"]))

    def test_dziennik_maskuje_sekrety_zapisane_jako_nazwa_i_wartosc(self) -> None:
        self.systemd.kod_start = 1
        self.systemd.dziennik = (
            "2026-10-07T10:00:00+0000 host x[1]: password: tajne1\n"
            '2026-10-07T10:00:01+0000 host x[1]: {"token": "tajne2", "haslo": "tajne3"}\n'
            "2026-10-07T10:00:02+0000 host x[1]: klucz=tajne4, nasluch na porcie 8080\n"
            r'2026-10-07T10:00:03+0000 host systemd[1]: Started x - /bin/sh -c "echo \"{\\\"haslo\\\": \\\"tajne5\\\"}\""' "\n"
        )
        with self.assertRaises(BladAkcji) as kontekst:
            self.wykonaj_akcje(zu.URUCHOM)
        wiersze = " ".join(kontekst.exception.dodatkowe["dziennik"])
        for sekret in ("tajne1", "tajne2", "tajne3", "tajne4", "tajne5"):
            self.assertNotIn(sekret, wiersze)
        self.assertIn("nasluch na porcie 8080", wiersze)

    def test_blad_startu_pokazuje_ostatnie_wiersze_dziennika(self) -> None:
        self.systemd.po_starcie = {"ActiveState": "failed", "SubState": "failed", "Result": "exit-code"}
        self.systemd.dziennik = "wiersz 1\nTOKEN=abcdef123456 wiersz 2\n\nwiersz 3\n"
        with self.assertRaises(BladAkcji) as kontekst:
            self.wykonaj_akcje(zu.URUCHOM)
        self.assertEqual(kontekst.exception.kod, "blad-wykonania")
        self.assertIn("start zakończył się błędem", kontekst.exception.komunikat)
        wiersze = kontekst.exception.dodatkowe["dziennik"]
        self.assertEqual([w for w in wiersze if w.startswith("wiersz")], ["wiersz 1", "wiersz 3"])
        self.assertNotIn("abcdef123456", " ".join(wiersze))
        self.assertIn(["journalctl", "-u", "danaco-x.service", "-n", "12", "--no-pager", "-o", "short-iso", "-q"], self.polecenia)

    def test_usluga_ktora_nie_wystartowala_w_limicie(self) -> None:
        self.systemd.po_starcie = {"ActiveState": "activating", "SubState": "start"}
        token = self.przygotuj(zu.URUCHOM, {"jednostka": "danaco-x.service"})["token"]
        with mock.patch("danaco_diagnostic.zarzadzanie_uslugami.LIMIT_ZMIANY_STANU_S", 3):
            with self.assertRaises(BladAkcji) as kontekst:
                self.wykonaj(token)
        self.assertIn("nie wystartowała w ciągu", kontekst.exception.komunikat)
        self.assertIn("uruchamia się", kontekst.exception.komunikat)

    def test_dzialajaca_nie_przechodzi_uruchomienia(self) -> None:
        self.systemd.jednostki["danaco-x.service"].update(ActiveState="active", SubState="running")
        self.assertEqual(self.kod_bledu(self.przygotuj, zu.URUCHOM, {"jednostka": "danaco-x.service"}), "cel-zmienil-sie")

    def test_dziennik_niedostepny_nie_psuje_komunikatu_bledu(self) -> None:
        self.systemd.kod_start = 1
        with self.assertRaises(BladAkcji) as kontekst:
            self.wykonaj_akcje(zu.URUCHOM)
        self.assertEqual(kontekst.exception.dodatkowe["dziennik"], [])


class TestStartuPrzyStarcieSerwera(PodstawaUslug):
    def test_wlaczenie(self) -> None:
        self.systemd.jednostki["danaco-x.service"].update(UnitFileState="disabled", ActiveState="inactive", SubState="dead")
        przygotowanie = self.przygotuj(zu.WLACZ, {"jednostka": "danaco-x.service"})
        self.assertEqual((przygotowanie["ryzyko"], przygotowanie["odwracalne"]), ("niskie", "tak"))
        self.assertTrue(any("nadal pozostanie zatrzymana" in o for o in przygotowanie["ostrzezenia"]))
        wynik = self.wykonaj(przygotowanie["token"])
        self.assertEqual(wynik["komunikat"], "Usługa danaco-x.service będzie uruchamiać się przy starcie serwera. Teraz nadal jest zatrzymana.")
        self.assertIn(["systemctl", "enable", "danaco-x.service"], self.polecenia)

    def test_wylaczenie_dzialajacej(self) -> None:
        przygotowanie = self.przygotuj(zu.WYLACZ, {"jednostka": "danaco-x.service"})
        self.assertEqual(przygotowanie["ryzyko"], "srednie")
        wynik = self.wykonaj(przygotowanie["token"])
        self.assertEqual(wynik["komunikat"], "Usługa danaco-x.service nie będzie uruchamiać się przy starcie serwera. Teraz nadal działa.")
        self.assertIn(["systemctl", "disable", "danaco-x.service"], self.polecenia)

    def test_wylaczenie_zatrzymanej_ma_niskie_ryzyko(self) -> None:
        self.systemd.jednostki["danaco-x.service"].update(ActiveState="inactive", SubState="dead")
        self.assertEqual(self.przygotuj(zu.WYLACZ, {"jednostka": "danaco-x.service"})["ryzyko"], "niskie")

    def test_wylaczenie_runtime_dodaje_flage(self) -> None:
        self.systemd.jednostki["danaco-x.service"]["UnitFileState"] = "enabled-runtime"
        self.wykonaj_akcje(zu.WYLACZ)
        self.assertIn(["systemctl", "disable", "--runtime", "danaco-x.service"], self.polecenia)

    def test_polecenie_przyjete_ale_ustawienie_sie_nie_zmienilo(self) -> None:
        def bez_zmiany(argv: list[str], czas_s: float) -> tuple[int, str]:
            if argv[:2] == ["systemctl", "disable"]:
                return 0, ""
            return self.systemd(argv, czas_s)
        self.akcje.wykonawca = bez_zmiany
        token = self.przygotuj(zu.WYLACZ, {"jednostka": "danaco-x.service"})["token"]
        with self.assertRaises(BladAkcji) as kontekst:
            self.wykonaj(token)
        self.assertIn("ustawienie usługi danaco-x.service się nie zmieniło", kontekst.exception.komunikat)

    def test_blad_polecenia_enable(self) -> None:
        self.systemd.jednostki["danaco-x.service"].update(UnitFileState="disabled")
        self.systemd.kod_enable = 1
        with self.assertRaises(BladAkcji) as kontekst:
            self.wykonaj_akcje(zu.WLACZ)
        self.assertIn("Nie udało się włączyć", kontekst.exception.komunikat)

    def test_juz_wlaczona_nie_przechodzi_wlaczenia(self) -> None:
        self.assertEqual(self.kod_bledu(self.przygotuj, zu.WLACZ, {"jednostka": "danaco-x.service"}), "cel-zmienil-sie")


class TestRestartuUsługChronionychZOstrzezeniem(PodstawaUslug):
    def setUp(self) -> None:
        super().setUp()
        self.systemd.dodaj("danaco-caddy.service", ExecStart=f"{{ path=/danaco-nexus/danaco-services/caddy/app/caddy ; argv[]={CADDY_ARGV} ; ignore_errors=no ; }}")

    def test_restart_caddy_wymaga_wpisania_nazwy_i_idzie_przez_zaplanowanie(self) -> None:
        przygotowanie = self.przygotuj(zu.RESTART, {"jednostka": "danaco-caddy.service"})
        self.assertEqual(przygotowanie["ryzyko"], "wysokie")
        self.assertEqual(przygotowanie["potwierdzenie_dodatkowe"]["wpisz"], "danaco-caddy.service")
        self.assertTrue(any("wszystkie strony" in o and "Gdyby usługa nie wstała" in o for o in przygotowanie["ostrzezenia"]))
        self.assertIn(["/danaco-nexus/danaco-services/caddy/app/caddy", "validate", "--config", "/etc/caddy/Caddyfile"], self.systemd.walidacje)
        self.assertEqual(self.kod_bledu(self.wykonaj, przygotowanie["token"], potwierdzenie="inna"), "potwierdzenie-niezgodne")
        token = self.przygotuj(zu.RESTART, {"jednostka": "danaco-caddy.service"})["token"]
        wynik = self.wykonaj(token, potwierdzenie="danaco-caddy.service")
        self.assertIn("uruchomi się ponownie za chwilę", wynik["komunikat"])
        polecenie = next(p for p in self.polecenia if p[0] == "systemd-run")
        self.assertIn("--on-active=2", polecenie)
        self.assertEqual(polecenie[-3:], ["/usr/bin/systemctl", "restart", "danaco-caddy.service"])
        self.assertNotIn(["systemctl", "restart", "--no-block", "danaco-caddy.service"], self.polecenia)

    def test_sprawdzenie_ustawien_idzie_na_koncie_uslugi(self) -> None:
        self.systemd.jednostki["danaco-caddy.service"]["User"] = "caddy"
        self.przygotuj(zu.RESTART, {"jednostka": "danaco-caddy.service"})
        self.assertIn(
            ["setpriv", "--reuid", "caddy", "--regid", "caddy", "--init-groups", "/danaco-nexus/danaco-services/caddy/app/caddy", "validate", "--config", "/etc/caddy/Caddyfile"],
            self.systemd.walidacje,
        )

    def test_zly_plik_ustawien_caddy_blokuje_restart_z_powodem(self) -> None:
        self.systemd.walidacja_caddy = (1, "Error: adapting config: Caddyfile:12: unrecognized directive: reverse_prox\n")
        with self.assertRaises(BladAkcji) as kontekst:
            self.przygotuj(zu.RESTART, {"jednostka": "danaco-caddy.service"})
        self.assertEqual(kontekst.exception.kod, "cel-niedozwolony")
        self.assertIn("strony przestałyby działać", kontekst.exception.komunikat)
        self.assertIn("unrecognized directive", kontekst.exception.komunikat)
        self.assertEqual(self.systemd.walidacje[-1][-4:], ["/danaco-nexus/danaco-services/caddy/app/caddy", "validate", "--config", "/etc/caddy/Caddyfile"])

    def test_blad_ustawien_caddy_wskazuje_plik_i_wiersz_po_polsku(self) -> None:
        self.systemd.walidacja_caddy = (1, "Error: adapting config using caddyfile: /etc/caddy/witryny/a.caddy:5: unrecognized directive: reverse_prox\n")
        with self.assertRaises(BladAkcji) as kontekst:
            self.przygotuj(zu.RESTART, {"jednostka": "danaco-caddy.service"})
        self.assertIn("Plik /etc/caddy/witryny/a.caddy, wiersz 5: nieznana dyrektywa „reverse_prox”. Komunikat Caddy: ", kontekst.exception.komunikat)

    def test_zla_walidacja_miedzy_przygotowaniem_a_wykonaniem(self) -> None:
        token = self.przygotuj(zu.RESTART, {"jednostka": "danaco-caddy.service"})["token"]
        self.systemd.walidacja_caddy = (1, "Error: zepsute")
        self.assertEqual(self.kod_bledu(self.wykonaj, token, potwierdzenie="danaco-caddy.service"), "cel-niedozwolony")
        self.assertFalse(any(p[0] == "systemd-run" for p in self.polecenia))

    def test_restart_cron_idzie_bez_sprawdzania_caddy(self) -> None:
        self.systemd.dodaj("cron.service")
        przygotowanie = self.przygotuj(zu.RESTART, {"jednostka": "cron.service"})
        self.assertEqual(przygotowanie["ryzyko"], "wysokie")
        self.assertEqual(self.systemd.walidacje, [])
        wynik = self.wykonaj(przygotowanie["token"], potwierdzenie="cron.service")
        self.assertIn("została uruchomiona ponownie i działa", wynik["komunikat"])

    def test_restart_diagnostyki_bez_wpisywania_nazwy(self) -> None:
        self.systemd.dodaj("danaco-diagnostic.service")
        przygotowanie = self.przygotuj(zu.RESTART, {"jednostka": "danaco-diagnostic.service"})
        self.assertEqual(przygotowanie["ryzyko"], "niskie")
        self.assertIsNone(przygotowanie["potwierdzenie_dodatkowe"])


class TestSpisuAkcji(unittest.TestCase):
    def test_wszystkie_akcje_uslug_sa_na_zamknietej_liscie(self) -> None:
        for akcja in ("zatrzymaj-usluge", "uruchom-usluge", "wlacz-usluge-przy-starcie", "wylacz-usluge-przy-starcie", "restart-uslugi"):
            self.assertIn(akcja, modul_akcji.AKCJE)
            self.assertIn(akcja, modul_akcji.WALIDATORY_CELU)


class TestAkcjiUslugNaDrugimSerwerze(PodstawaUslug):
    def test_zatrzymanie_zdalne_przekazuje_dziennik_bledu(self) -> None:
        opis = {
            "ok": True, "opis": "Zatrzymać usługę danaco-x.service na serwerze danaco-server?", "skutek": "x", "ostrzezenia": ["x"], "ryzyko": "srednie",
            "ryzyko_opis": "Średnie ryzyko — x", "odwracalne": "czesciowo", "cofniecie": "x", "szczegoly": [], "potwierdzenie_dodatkowe": None,
        }
        self.sasiedzi.odpowiedzi = [opis, {"ok": False, "kod": "blad-wykonania", "komunikat": "Nie udało się.", "dziennik": ["wiersz"]}]
        token = self.przygotuj(zu.ZATRZYMAJ, {"jednostka": "danaco-x.service"}, serwer="danaco-server")["token"]
        self.assertEqual(self.sasiedzi.wyslane[0][1], {"akcja": zu.ZATRZYMAJ, "cel": {"jednostka": "danaco-x.service"}, "tryb": "przygotuj", "zrodlo_wlasciciela": "10.0.0.1"})
        with self.assertRaises(BladAkcji) as kontekst:
            self.wykonaj(token)
        self.assertEqual(kontekst.exception.dodatkowe, {"dziennik": ["wiersz"]})


if __name__ == "__main__":
    unittest.main()
